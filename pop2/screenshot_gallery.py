"""In-game PNG library and folder picker; filesystem reads stay off Tk's thread."""

from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
import math
import os
import random
from pathlib import Path
from queue import Empty, PriorityQueue, Queue
from threading import Thread
import subprocess
import sys
from typing import NamedTuple

import numpy
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps

from pop2.bitmap_labels import crisp, label_text
from pop2 import menu_theme
from pop2.game_ui import VISIBLE_SIZE
from pop2.menu_theme import c
from pop2.save_slots import remember
from pop2.screenshots import ScreenshotSettings


@dataclass(frozen=True)
class Capture:
    path: Path
    modified: int
    size: int

    @property
    def date(self):
        try:
            return datetime.fromtimestamp(self.modified / 1e9).strftime('%d %b  %H:%M')
        except (OSError, ValueError, OverflowError):
            return 'Unknown date'


@dataclass
class ReadResult:
    value: object = None
    error: str = ''


def scan_captures(folder):
    if not folder.exists():
        return ()
    entries = []
    with os.scandir(folder) as directory:
        for entry in directory:
            if entry.name.lower().endswith('.png') and entry.is_file():
                try:
                    stat = entry.stat()
                    entries.append(Capture(Path(entry.path), stat.st_mtime_ns, stat.st_size))
                except OSError:
                    continue
    return tuple(sorted(entries, key=lambda entry: (-entry.modified, entry.path.name.casefold())))


def read_capture(entry, bounds=(2040, 1536)):
    if entry.size > 128 * 1024 * 1024:
        raise ValueError('Image is too large')
    with Image.open(entry.path) as image:
        if image.format != 'PNG' or image.width * image.height > 32_000_000:
            raise ValueError('Unsupported image')
        original_size = image.size
        # A 3x capture can have one red, green and blue stripe per native
        # pixel. Nearest at 1/3 picks *only* the green column. Mix colours
        # before discarding samples, including for indexed PNGs.
        if image.mode in ('1', 'P'):
            image = image.convert('RGB')
        image.thumbnail(bounds, Image.Resampling.LANCZOS)
        return image.convert('RGB'), original_size


def grille_radius(image):
    """Radius to average one repeat of a strong RGB grille, or zero."""
    # Measure chroma, not light/dark detail such as windows or columns.
    # A two-column repeat needs weights 1:2:1, a triad needs 1:1:1.
    columns = numpy.asarray(image.resize((image.width, 1), Image.Resampling.BOX))[0]
    for period in (2, 3):
        stripes = columns[:image.width // period * period].reshape(-1, period, 3).mean(axis=0)
        chroma = stripes - stripes.mean(axis=1, keepdims=True)
        if numpy.ptp(chroma, axis=0).max() > 10:
            return (period - 1) / 2
    return 0


def clean_enlargement(image):
    """Only clean F8 shots consist entirely of repeated native pixels."""
    factor = image.height // VISIBLE_SIZE[1]
    if not (1 < factor <= 4 and image.size == tuple(v * factor for v in VISIBLE_SIZE)):
        return False
    # One row usually rules out an effect. Only the full comparison can
    # accept the picture, even when the middle happens to be empty.
    y = (VISIBLE_SIZE[1] // 2) * factor
    for sample in (image.crop((0, y, image.width, y + factor)), image):
        native = sample.resize((VISIBLE_SIZE[0], sample.height // factor), Image.Resampling.NEAREST)
        if ImageChops.difference(sample, native.resize(sample.size, Image.Resampling.NEAREST)).getbbox():
            return False
    return True


def fit_capture(image, bounds, *, clean=None):
    """Fit the photo independently of the filter now used by the gallery."""
    scale = min(bounds[0] / image.width, bounds[1] / image.height)
    if scale.is_integer() or (clean if clean is not None else clean_enlargement(image)):
        return ImageOps.contain(image, bounds, Image.Resampling.NEAREST)
    # Near 1:1 even a high quality resize can beat against a stationary
    # grille. Suppress that carrier only on a fractional, visibly striped
    # copy. Keep the decoded original available for an exact 1:1 view.
    if scale > .45 and image.width >= VISIBLE_SIZE[0]:
        radius = grille_radius(image)
        if radius:
            image = image.filter(ImageFilter.BoxBlur((radius, radius)))
            return ImageOps.contain(image, bounds, Image.Resampling.BICUBIC)
    return ImageOps.contain(image, bounds, Image.Resampling.LANCZOS if scale < 1 else Image.Resampling.NEAREST)


class GalleryPicture(NamedTuple):
    image: Image.Image
    dimensions: tuple
    fitted: dict


def read_preview(entry, bounds, *, thumb=False):
    # The native page requests the PNG first. Fit both it and the visible
    # window on the worker, leaving the original available for future resizes.
    limit = VISIBLE_SIZE if thumb else (2040, 1536)
    image, dimensions = read_capture(entry, limit)
    sizes = {ScreenshotGallery.NATIVE_THUMB if thumb else ScreenshotGallery.NATIVE_PREVIEW}
    if bounds is not None and bounds[0] <= limit[0] and bounds[1] <= limit[1]:
        sizes.add(bounds)
    clean = clean_enlargement(image)
    return GalleryPicture(image, dimensions, {size: fit_capture(image, size, clean=clean) for size in sizes})


def scan_folders(folder):
    if not folder.exists():
        return ()
    with os.scandir(folder) as directory:
        return tuple(sorted((Path(entry.path) for entry in directory if entry.is_dir()),
                            key=lambda path: path.name.casefold()))


# The rim's shades as parts of the page's own background: all a little darker than it.
# The rim is the page's own background lit by the lava: its top takes some of
# the lava's orange, its front face falls away a little darker than the page.
LAVA_LIGHT = (238, 124, 32)
RIM_SHADES = (('lit', 0.34), ('lit', 0.2), ('dark', 0.85), ('dark', 0.72))   # lit top, top, front, crevice


def rim_shades(background):
    """The rim's four shades for a page whose panel is ``background`` ('#rrggbb')."""
    rgb = tuple(int(background[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(tuple(round(value + (light - value) * share) for value, light in zip(rgb, LAVA_LIGHT))
                 if kind == 'lit' else tuple(round(value * share) for value in rgb)
                 for kind, share in RIM_SHADES)


ROCK = rim_shades('#181818')   # the neutral page's


def lava_rock(liquid, shades=ROCK):
    """A rim of rock for the lava to sit in, as large as ``liquid`` (the pool's mask).

    The rock is the page's background lit by the lava (``rim_shades``), so the
    pool sits in the page rather than on it: a few hard shades and a lumpy
    edge, no outline, the lit top of the rim, its darker front face below, and
    a dark line where the far rim drops to the lava.
    """
    ROCK = shades
    rng = random.Random(1993)
    pool = liquid.point(lambda value: 255 if value else 0)
    top = pool.filter(ImageFilter.MaxFilter(7))
    # Lumps: small blocks pushed out of the rim, more of them along the front.
    edge = ImageChops.subtract(top, top.filter(ImageFilter.MinFilter(3)))
    points = [(x, y) for y in range(edge.height) for x in range(edge.width) if edge.getpixel((x, y))]
    lumps = ImageDraw.Draw(top)
    for x, y in rng.sample(points, len(points) // 5):
        lumps.rectangle((x - rng.randint(0, 2), y - rng.randint(0, 1), x + rng.randint(0, 2), y + 1), fill=255)
    front = ImageChops.subtract(ImageChops.offset(top, 0, 3), top)       # the face under the rim
    front = ImageChops.lighter(front, ImageChops.subtract(ImageChops.offset(top, 0, 2), top))
    wall = ImageChops.subtract(ImageChops.offset(pool, 0, -1), pool)   # the row above the lava's far edge
    picture = Image.new('RGBA', liquid.size)
    picture.paste((*ROCK[1], 255), mask=top)
    lit = ImageChops.subtract(top, ImageChops.offset(top, 0, 1))        # the rim's upper edge catches light
    picture.paste((*ROCK[0], 255), mask=lit)
    draw = ImageDraw.Draw(picture)
    inside = [(x, y) for y in range(top.height) for x in range(top.width)
              if top.getpixel((x, y)) and not pool.getpixel((x, y))]
    for x, y in rng.sample(inside, len(inside) // 9):                   # lumps of light and shade on the top
        shade = ROCK[0] if rng.random() < 0.5 else ROCK[2]
        draw.rectangle((x, y, x + rng.randint(0, 2), y), fill=(*shade, 255))
    picture.paste((*ROCK[1], 255), mask=ImageChops.multiply(lit, ImageChops.offset(lit, 3, 0)))
    picture.paste((*ROCK[0], 255), mask=lit)
    picture.paste((*ROCK[2], 255), mask=front)
    low = ImageChops.subtract(front, ImageChops.offset(front, 0, -1))   # the face's foot, darkest
    picture.paste((*ROCK[3], 255), mask=low)
    picture.paste((*ROCK[3], 255), mask=ImageChops.multiply(wall, top))
    return picture


@lru_cache(maxsize=8)
def lava_delete_frames(theme='caverns'):
    from pop2.caverns import cavern_assets, split_lava_bubble
    from pop2.lava import LavaPool
    from pop2.render_opening import decode_shap

    program, resources, palette, _shapes = cavern_assets()
    with Image.open(Path(__file__).with_name('screenshot_lava.png')) as image:
        edited = image.convert('RGBA')
    # The edited PNG trims (22, 3) from the native 140 x 33 surface.
    base = Image.new('RGBA', (140, 68))   # room below the pool for its rock rim
    base.paste(edited, (22, 30))
    liquid = base.getchannel('A')
    pool = LavaPool(program['lava'], enhanced=True)
    pool.initialize(0)
    for _ in range(44):
        pool.advance()
    rock = lava_rock(liquid, rim_shades(menu_theme.THEMES.get(theme, menu_theme.NEUTRAL).colour('panel')))
    frames, shapes = [], {}
    for _ in range(22):
        pool.advance()
        frame = Image.alpha_composite(rock, base)
        raised = []
        for shape, x, bottom, _mirrored in pool.drawings():
            if shape == 3614:
                continue
            if shape not in shapes:
                shapes[shape] = split_lava_bubble(decode_shap(resources['SHAP'][shape]['data'], palette), shape)
            surface, airborne = shapes[shape]
            y = bottom - surface.height + 60
            clipped = surface.copy()
            clipped.putalpha(ImageChops.multiply(surface.getchannel('A'),
                liquid.crop((x, y, x + surface.width, y + surface.height))))
            frame.alpha_composite(clipped, (x, y))
            raised.append((airborne, (x, y)))
        for airborne, position in raised:
            frame.alpha_composite(airborne, position)
        frames.append(frame)
    bounds = frames[0].getbbox()
    for frame in frames[1:]:
        left, top, right, bottom = frame.getbbox()
        bounds = min(bounds[0], left), min(bounds[1], top), max(bounds[2], right), max(bounds[3], bottom)
    return tuple(frame.crop(bounds) for frame in frames)


EMBER = ((255, 222, 96), (238, 124, 32), (64, 34, 24))   # the burning edge, the glow above it, char


def burn(sprite, burnt, step, block):
    """``sprite`` with the lowest ``burnt`` part of it burnt away, and the sparks above it.

    The burning edge is ragged, in blocks of ``block`` pixels: a bright row,
    an orange row, then charred picture. Nothing is blended. The sparks are
    (x, y, colour) in the sprite's own pixels and change with each ``step``.
    """
    if burnt <= 0:
        return sprite, ()
    pixels = numpy.array(sprite)
    height, width = pixels.shape[:2]
    ragged = random.Random(31)
    notch = numpy.repeat([ragged.randint(0, 3) for _ in range(width // block + 1)], block)[:width]
    drift = random.Random(step)
    notch = notch + numpy.repeat([drift.randint(0, 1) for _ in range(width // block + 1)], block)[:width]
    edge = numpy.round((height + 4 * block) * (1 - burnt) / block).astype(int) * block - notch * block
    rows = numpy.arange(height)[:, None]
    char = max(block, height // 4)
    pixels[..., :3][(rows >= edge - 2 * block - char) & (rows < edge - 2 * block)] //= 3
    charred = (rows >= edge - 2 * block - char // 2) & (rows < edge - 2 * block)
    pixels[..., :3][charred] = EMBER[2]
    pixels[..., :3][(rows >= edge - 2 * block) & (rows < edge - block)] = EMBER[1]
    pixels[..., :3][(rows >= edge - block) & (rows < edge)] = EMBER[0]
    pixels[..., 3][rows >= numpy.broadcast_to(edge, (height, width))] = 0
    top = int(max(0, edge.min()))
    sparks = tuple((drift.randrange(max(1, width // block)) * block,
                    top - drift.randint(3, 9) * block, EMBER[drift.randint(0, 1)])
                   for _ in range(4 if burnt < 1 else 2))
    return Image.fromarray(pixels), sparks


def open_capture_folder(folder):
    if not folder.is_dir():
        raise NotADirectoryError(str(folder))
    if sys.platform == 'win32':
        os.startfile(str(folder))
    else:
        subprocess.Popen(['open' if sys.platform == 'darwin' else 'xdg-open', str(folder)],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


# Pictures already read stay for the next time the page opens, so that it opens
# with its thumbnails instead of reading every PNG again. A key names the file's
# path, time and size, so a changed file is read afresh. Quotas per kind.
SHARED_QUOTAS = {'thumb': 32, 'image': 2, 'icon': 8}
SHARED_READS = {}
THUMB_WORKERS = 3
# The last listing of each folder: the page opens with it while the folder is read again.
LAST_SCANS = {}


class GalleryReads:
    def __init__(self, shared=None):
        self.jobs, self.results = PriorityQueue(), Queue()
        self.pending, self.cache = set(), {}
        self.shared = shared   # a dict kept between pages (SHARED_READS), or None
        self.closed, self.serial, self.thread = False, 0, None
        self.wanted = None
        self.arrived = set()
        # The page's thumbnails are read by a few workers of their own: PNG
        # decoding leaves Python's lock, so the page fills a few times sooner.
        self.thumbs, self.thumb_threads = PriorityQueue(), []

    def request(self, key, function, priority=0):
        if key in self.cache:
            result = self.cache.pop(key)
            self.cache[key] = result
            return result
        if self.shared is not None and key in self.shared and not self.closed:
            self.store(key, self.shared[key])
            return self.cache[key]
        if not self.closed and key not in self.pending and (
                key[0] not in ('image', 'thumb') or priority < 0 or len(self.pending) < 12):
            self.pending.add(key)
            self.serial += 1
            if key[0] == 'thumb' and self.shared is not None:
                self.thumbs.put((priority, self.serial, key, function))
                if len(self.thumb_threads) < THUMB_WORKERS:
                    thread = Thread(target=self.work, args=(self.thumbs,), daemon=True, name='PNG thumbnail reads')
                    self.thumb_threads.append(thread)
                    thread.start()
                return None
            self.jobs.put((priority, self.serial, key, function))
            if self.thread is None:
                self.thread = Thread(target=self.work, daemon=True, name='PNG gallery reads')
                self.thread.start()
        return None

    def peek(self, key):
        """A result already read, kept as recently used as request keeps it, or None:
        it starts no read."""
        result = self.cache.pop(key, None)
        if result is not None:
            self.cache[key] = result
        return result

    def work(self, jobs=None):
        jobs = self.jobs if jobs is None else jobs
        while not self.closed:
            _priority, _serial, key, function = jobs.get()
            if self.closed or function is None:
                return
            if key[0] in ('image', 'thumb') and self.wanted is not None and key not in self.wanted:
                self.results.put((key, None))
                continue
            try:
                result = ReadResult(function())
            except (OSError, ValueError, SyntaxError, OverflowError, MemoryError, Image.DecompressionBombError):
                result = ReadResult(error='Unavailable')
            if not self.closed:
                self.results.put((key, result))

    def poll(self):
        changed = False
        self.arrived = set()   # the keys this poll brought
        while True:
            try:
                key, result = self.results.get_nowait()
            except Empty:
                return changed
            self.arrived.add(key)
            self.pending.discard(key)
            if result is None:
                changed = True
                continue
            self.store(key, result)
            if self.shared is not None and key[0] in SHARED_QUOTAS and not result.error:
                self.shared.pop(key, None)
                category = [item for item in self.shared if item[0] == key[0]]
                if len(category) >= SHARED_QUOTAS[key[0]]:
                    del self.shared[category[0]]
                self.shared[key] = result
            changed = True

    def store(self, key, result):
        kind = key[0]
        quota = 3 if kind == 'image' else 64 if kind == 'thumb' else 8
        category = [item for item in self.cache if item[0] == kind]
        if len(category) >= quota:
            del self.cache[category[0]]
        remember(self.cache, key, result, 96)

    def close(self):
        self.closed = True
        self.jobs.put((-100, 0, None, None))
        for _thread in self.thumb_threads:
            self.thumbs.put((-100, 0, None, None))
        self.pending.clear()
        self.cache.clear()


class ScreenshotGallery:
    PANEL = (20, 12, 492, 328)
    LIST = (36, 84, 188, 296)
    PREVIEW = (202, 84, 474, 272)
    NATIVE_PREVIEW = PREVIEW[2] - PREVIEW[0] - 2, PREVIEW[3] - PREVIEW[1] - 2
    NATIVE_THUMB = 68, 48  # the 70x50 picture in each list cell, inside its border
    SCALES = tuple((70 + i * 33, 48, 101 + i * 33, 70) for i in range(4))
    INCLUDE_UI = (278, 48, 376, 70)
    INCLUDE_FILTER = (382, 48, 474, 70)
    FOOTER = ((36, 301, 100, 320), (108, 301, 216, 320), (366, 301, 474, 320))
    OPEN_FOLDER = (250, 301, 358, 320)
    PATH = (64, 88, 448, 116)
    FOLDER_LIST = (64, 156, 448, 280)
    FOLDER_TOOLS = ((64, 124, 156, 148), (164, 124, 252, 148), (260, 124, 348, 148), (356, 124, 448, 148))
    FOLDER_BUTTONS = ((64, 296, 242, 324), (254, 296, 448, 324))
    CONFIRM_BUTTONS = ((100, 220, 246, 256), (258, 220, 412, 256))
    DELETE = (432, 274, 474, 298)
    REFRESH = (386, 24, 474, 44)
    COLUMNS = 2
    ROW_HEIGHT = 64
    BURN_SECONDS = 1.0   # a dropped picture's fall into the lava and its burning
    BURN_LANDING = 0.35  # the share of it spent falling to the lava
    BURN_SINK = 0.6      # how much of its height sinks under the lava while it burns
    BURN_ENTRY = 10      # the line, from the lava button's top, where the picture enters the lava
    BURN_LEAD = 6 / 60   # the fire sound starts six video frames (60 fps) before the picture alights
    # The burning picture's frames a second: three to each of the game's steps. In those steps
    # alone its fall was five places; at the window's rate (60) it was too fluid beside the game.
    BURN_FPS = 36
    WIDE_COLUMNS = 4   # thumbnails across on the wide page
    WIDE_DROP = 28     # how much taller the wide page is

    @staticmethod
    def wide_layout(width, height, basis=510):
        """(spread, shift) for a picture of this size; (0, 0) keeps the classic page."""
        return menu_theme.wide_layout(width, height, basis)

    def lay_out(self, spread=0, shift=0.0):
        """Place the page's pieces for a page ``spread`` units wider than the classic one.

        The wide page is the classic one made larger: four columns of
        thumbnails instead of two, a larger picture with its name, details
        and the delete button under it as before, and a panel ``WIDE_DROP``
        units taller. The right-hand controls move to its right edge and the
        dialogs stay centred on it. A wider window centres the page ``shift``
        units in.
        """
        self.spread, self.shift = spread, shift
        cls, right = type(self), 474 + spread
        drop = cls.WIDE_DROP if spread else 0
        self.right = right
        self.COLUMNS = cls.WIDE_COLUMNS if spread else cls.COLUMNS
        grown = (self.COLUMNS - cls.COLUMNS) * 76
        self.PANEL = cls.PANEL[:2] + (cls.PANEL[2] + spread, cls.PANEL[3] + drop)
        self.LIST = cls.LIST[:2] + (cls.LIST[2] + grown, cls.LIST[3] + drop)
        self.PREVIEW = (cls.PREVIEW[0] + grown, cls.PREVIEW[1], right, cls.PREVIEW[3] + drop)
        self.DELETE = (right - 42, cls.DELETE[1] + drop, right, cls.DELETE[3] + drop)
        self.INCLUDE_UI = (right - 196, 48, right - 98, 70)
        self.INCLUDE_FILTER = (right - 92, 48, right, 70)
        self.REFRESH = (right - 88, 24, right, 44)
        self.FOOTER = tuple((left + offset, top + drop, end + offset, bottom + drop)
                            for (left, top, end, bottom), offset in zip(cls.FOOTER, (0, 0, spread)))
        left, top, end, bottom = cls.OPEN_FOLDER
        self.OPEN_FOLDER = (left + spread, top + drop, end + spread, bottom + drop)
        self.dialog_shift = spread // 2

    def pixel_rect(self, rect, size):
        """A rectangle of the page in the pixels of a visible picture of this size, as draw places it."""
        sy = size[1] / 384
        sx = sy if self.spread else size[0] / 510
        return (round((rect[0] - 1 + self.shift) * sx), round(rect[1] * sy),
                round((rect[2] - 1 + self.shift) * sx), round(rect[3] * sy))

    def prepare_preview_size(self, size):
        layout = self.wide_layout(*size)
        if layout != (self.spread, self.shift):
            self.lay_out(*layout)
        x, y, r, b = self.PREVIEW
        x, y, r, b = self.pixel_rect((x + 1, y + 1, r - 1, b - 1), size)
        self.preview_bounds = max(1, r - x), max(1, b - y)
        # Rounding at fractional zoom can differ by one pixel in other
        # columns. The drawing code always checks the exact fit before use.
        left, top, right, _ = self.row_rect(0)
        x, y, r, b = self.pixel_rect((left + 1, top + 1, right - 1, top + 49), size)
        self.thumb_bounds = max(1, r - x), max(1, b - y)

    def request_picture(self, entry, thumb=False):
        key = self.image_key(entry, thumb)
        bounds = self.thumb_bounds if thumb else self.preview_bounds
        return self.reads.request(key, lambda: read_preview(entry, bounds, thumb=thumb), 0 if thumb else -5)

    def request_lava(self):
        theme = menu_theme.current().name
        return self.reads.request(self.lava_key, lambda: lava_delete_frames(theme), -5)

    def request_opening_pictures(self):
        """Queue the same reads as the first visible page, without painting it."""
        self.request_lava()
        if self.entry:
            self.request_picture(self.entry)
        for index in self.visible_indices:
            self.request_picture(self.entries[index], thumb=True)

    def framed(self, size):
        """The framed panel on top, as draw lays it on a visible picture of this size (a
        dialog's while one is open, centred on a wide page): (its rectangle, the page's
        point to the picture's pixel, how far its frame may reach), for
        menu_theme.scaled_frame."""
        sy = size[1] / 384
        sx = sy if self.spread else size[0] / 510
        modal = self.choosing or self.deleting
        shift = self.shift + (self.dialog_shift if modal else 0)

        def point(x, y):
            return round((x - 1 + shift) * sx), round(y * sy)

        wide = None
        if self.spread:
            dialog = self.dialog_shift if modal else 0
            wide = (math.ceil(1 - self.shift) - dialog, 0, math.floor(510 + self.spread + self.shift) - dialog, 383)
        rect = (48, 44, 464, 338) if self.choosing else (80, 121, 432, 270) if self.deleting else self.PANEL
        return rect, point, wide

    @classmethod
    def from_settings(cls, settings):
        return cls(settings.folder, settings.scale, settings.include_ui, settings.include_filter)

    def __init__(self, folder, scale=3, include_ui=False, include_filter=False):
        self.lay_out()
        self.preview_bounds = self.thumb_bounds = None
        self.folder, self.scale, self.include_ui = Path(folder), scale, include_ui
        self.include_filter = include_filter
        self.entries, self.selected, self.focus = (), 0, 12
        self.error = self.status = ''
        self.scroll = self.scroll_target = self.velocity = 0.0
        self.choosing = self.deleting = False
        self.delete_target = None
        self.delete_from_drop, self.delete_art = False, None
        self.following = None    # the picture a confirmed deletion will show
        self.drag_target = self.drag_origin = self.drag_point = None
        self.dragging = False
        self.burn_seconds, self.burn_image = None, None
        self.burn_target = None
        self.burn_clock = None   # 'waiting' for the burn's first frame, 'drawn' once it is
        self.burn_cue = False
        self.held_rect = None
        self.held_cache = None   # the dragged picture as held_overlay last framed it
        self.list_drawn = None   # list_state of the last visible page: the window compares the list only when it changes
        self.modal_drawn = None  # what the last visible dialog was drawn over: the window then compares only the dialog
        self.hovered = None
        self.keyboard_navigation = False
        self.draft, self.caret, self.anchor = '', 0, 0
        self.browsing, self.folders, self.folder_selected, self.folder_offset = self.folder, (), 0, 0
        self.folder_error, self.revision = '', 0
        self.reads = GalleryReads(SHARED_READS)
        self.text_cache, self.image_cache = {}, {}
        self.burn_fits = {}   # the burning picture at its last sizes
        self.modal_cache, self.art_revision = {}, 0
        self.surface_cache = {}
        # The last page drawn in place (see draw), visible or not: (surface_key, page, what
        # it shows that the surface does not); and the parts the last drawing changed in it.
        self.kept_pages, self.redrawn = {}, None
        # The same for a dialog: (what it shows but what the pointer and the keys light, the
        # page, what they lit).
        self.kept_dialogs = {}
        self.backdrops = {}   # id of a picture under the page -> (it, it darkened)
        self.icon_cache = {}
        self.icon_seconds = 0.0
        self.icon_frame = 0
        self.scan_key = self.folder_key = None
        self.applied_scan = self.applied_folder = None
        self.commit_key = self.delete_key = None
        self.open_key = None
        self.committed_folder = None
        self.refresh()
        self.entries = LAST_SCANS.get(self.folder, ())   # until the folder's new listing arrives
        self.ensure_visible(immediate=True)

    @property
    def lava_key(self):
        return 'icon', 'lava', menu_theme.current().name

    @staticmethod
    def contains(rect, x, y):
        return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]

    @property
    def entry(self):
        return self.entries[self.selected] if self.entries else None

    @property
    def max_scroll(self):
        rows = math.ceil(len(self.entries) / self.COLUMNS)
        return max(0, rows * self.row_height - (self.LIST[3] - self.LIST[1]))

    @property
    def row_height(self):
        return self.ROW_HEIGHT

    @staticmethod
    def image_key(entry, thumb=False):
        return 'thumb' if thumb else 'image', entry.path, entry.modified, entry.size

    @property
    def visible_indices(self):
        start = max(0, int(self.scroll // self.row_height)) * self.COLUMNS
        end = (math.ceil((self.scroll + self.LIST[3] - self.LIST[1]) / self.row_height) + 1) * self.COLUMNS
        return range(start, min(len(self.entries), end))

    @property
    def surface_state(self):
        main_image = self.reads.cache.get(self.image_key(self.entry)) if self.entry else None
        # Not the focus: a frame drawn over the surface lights its controls itself (see lit_button).
        page = (self.folder, id(self.entries), self.scale, self.include_ui, self.include_filter, self.error, self.status,
                not self.entries and self.applied_scan == self.scan_key, self.choosing, self.deleting,
                self.focus == 13 and self.keyboard_navigation, id(self.reads.cache.get(self.lava_key)))
        # A new selection (or its completed read) affects only the cells
        # and the preview with its caption. The rest of the page can stay.
        return page, (self.selected, id(main_image))

    def preview_region(self, size):
        x, y, right, bottom = self.PREVIEW
        # Allow for the picture's border and the name and details below it.
        left, top, r, b = self.pixel_rect((x - 2, y - 2, right + 2, bottom + 30), size)
        return max(0, left), max(0, top), min(size[0], r), min(size[1], b)

    def list_state(self, viewport, visible, font):
        """All that the thumbnail list's pixels depend on, or None while a thumbnail in
        sight is still to be read: drawing the list is what asks for it."""
        results = []
        for index in self.visible_indices:
            result = self.reads.peek(self.image_key(self.entries[index], True))
            if result is None:
                return None
            results.append(id(result))
        return (viewport.size, visible, id(font), menu_theme.current().name, self.spread, self.shift,
                id(self.entries), self.scroll, self.selected, self.focus, tuple(results))

    @property
    def dialog_rect(self):
        """The open dialog's panel, where it is drawn on the page (in page units), or None."""
        rect = (48, 44, 464, 338) if self.choosing else (80, 121, 432, 270) if self.deleting else None
        return None if rect is None else (rect[0] + self.dialog_shift, rect[1], rect[2] + self.dialog_shift, rect[3])

    def backdrop(self, viewport):
        """The picture under the page, darkened, as every drawing from scratch starts."""
        kept = self.backdrops.get(id(viewport))
        if kept is None or kept[0] is not viewport:
            kept = viewport, menu_theme.page_ground(viewport, 150)
            remember(self.backdrops, id(viewport), kept, 3)
        return kept[1]

    def list_changes(self, before):
        """Where the list last drawn for the window (list_drawn) can differ from one drawn
        for the list_state ``before``: when only focus or selection moved, the cells they left and
        reached (page units); None for anywhere in the list."""
        moved = self.focus_moves(before, self.list_drawn)
        return None if moved is None else [self.cell_rect(index) for index in moved]

    @staticmethod
    def focus_moves(before, after):
        """Which pictures changed outline or date colour, or None for a new list."""
        if (not isinstance(before, tuple) or not isinstance(after, tuple) or len(before) != len(after)
                or before[:8] != after[:8] or before[10:] != after[10:]):
            return None
        changed = {focus - 100 for focus in (before[9], after[9]) if isinstance(focus, int) and focus >= 100}
        if before[8] != after[8]:
            changed.update((before[8], after[8]))
        return sorted(changed)

    def cell_rect(self, index):
        """A picture's cell in the list, its date included, cut to the list (page units):
        a unit around its slot, which is three units from the next one's."""
        left, top, right, bottom = self.row_rect(index)
        return (max(self.LIST[0], left - 1), max(self.LIST[1], top - 1),
                min(self.LIST[2], right + 1), min(self.LIST[3], bottom + 1))

    @property
    def lit_rects(self):
        """The controls that light up with the focus, drawn over the page's surface (lit_button)."""
        return (self.REFRESH, *self.SCALES, self.INCLUDE_UI, self.INCLUDE_FILTER, *self.FOOTER, self.OPEN_FOLDER)

    @property
    def hint_rect(self):
        """The delete button's hover label, in page units. It is drawn on every frame,
        not kept in the page's cached surface, so reaching the lava redraws no page."""
        return self.DELETE[2] - 124, self.DELETE[1] - 18, self.DELETE[2], self.DELETE[1] - 3

    def refresh(self, selected_path=None):
        self.cancel_drag()
        self.revision += 1
        self.preferred_path = selected_path or (self.entry.path if self.entry else None)
        self.scan_key = ('scan', self.folder, self.revision)
        folder = self.folder
        self.reads.request(self.scan_key, lambda: scan_captures(folder), -10)

    def poll(self):
        changed = self.reads.poll()
        following = self.image_key(self.following) if self.deleting and self.following is not None else None
        if changed and not self.reads.arrived <= {following}:
            # Not for the picture read ahead of a deletion: the page under the dialog does not show it.
            self.art_revision += 1
        result = self.reads.cache.get(self.commit_key)
        if result is not None:
            self.commit_key = None
            if result.error:
                self.folder_error = 'Could not use this folder. Check the path and permissions.'
            else:
                self.folder = self.committed_folder = result.value
                self.error = self.status = ''
                self.choosing, self.focus = False, 11
                self.scroll = self.scroll_target = self.velocity = 0
                self.entries, self.selected = (), 0
                self.refresh()
        result = self.reads.cache.get(self.delete_key)
        if result is not None:
            target = self.delete_target
            self.delete_key, self.deleting = None, False
            self.delete_target = None
            self.error = 'Could not delete this PNG. It may have changed.' if result.error else ''
            self.status = ''   # the picture leaves the list (and burns, when dropped): no message needed
            if not result.error and self.delete_from_drop:
                self.burn_seconds, self.burn_image = 0.0, self.delete_art
                self.burn_target = target
                self.burn_clock = 'waiting'   # for its first frame: see animate
            self.delete_from_drop, self.delete_art = False, None
            if not result.error and target is not None:
                # As the folder's next listing will show it, so that the page is drawn again once,
                # not twice while the picture burns.
                self.apply_listing(tuple(item for item in self.entries if item != target),
                                   self.entry.path if self.entry and self.entry != target else None)
            self.refresh()
        result = self.reads.cache.get(self.open_key)
        if result is not None:
            self.open_key = None
            self.error = 'Could not open this folder. Capture a PNG first if it does not exist.' if result.error else ''
            self.status = '' if result.error else 'Folder opened'
        result = self.reads.cache.get(self.scan_key)
        if result is not None and self.applied_scan != self.scan_key:
            self.applied_scan = self.scan_key
            self.apply_listing(result.value or (), self.preferred_path)
            if not result.error:
                LAST_SCANS.pop(self.folder, None)
                if len(LAST_SCANS) >= 4:
                    del LAST_SCANS[next(iter(LAST_SCANS))]
                LAST_SCANS[self.folder] = self.entries
            if result.error:
                self.error = 'Could not read this folder.'
        result = self.reads.cache.get(self.folder_key)
        if result is not None and self.applied_folder != self.folder_key:
            self.applied_folder = self.folder_key
            self.folders = result.value or ()
            if result.error:
                self.folder_error = 'Could not read this folder.'
        return changed

    def apply_listing(self, entries, preferred_path):
        """Show a listing of the folder, keeping the selected picture where it is still there."""
        if tuple(entries) != self.entries:
            self.entries = tuple(entries)   # an equal listing keeps the page's cached surface
        self.selected = next((i for i, item in enumerate(self.entries) if item.path == preferred_path), 0)
        self.scroll = self.scroll_target = self.velocity = 0
        self.ensure_visible(immediate=True)

    def browse(self, folder):
        self.hovered = None
        self.browsing = Path(folder).expanduser().absolute()
        self.draft = str(self.browsing)
        self.caret, self.anchor = len(self.draft), len(self.draft)
        self.folders, self.folder_offset, self.folder_selected = (), 0, 0
        self.folder_error = ''
        self.revision += 1
        self.folder_key = ('folders', self.browsing, self.revision)
        path = self.browsing
        self.reads.request(self.folder_key, lambda: scan_folders(path), -10)

    def choose_folder(self):
        self.cancel_drag()
        self.choosing, self.focus = True, 40
        self.browse(self.folder)

    def commit_folder(self):
        if self.commit_key is not None:
            return
        self.revision += 1
        # Snapshot all four options before the worker validates the new folder.
        settings = ScreenshotSettings(self.path_value(), self.scale, self.include_ui, self.include_filter)

        def commit():
            settings.folder = settings.folder.resolve()
            settings.folder.mkdir(parents=True, exist_ok=True)
            settings.save()
            return settings.folder

        self.commit_key = ('commit', self.revision)
        self.reads.request(self.commit_key, commit, -20)

    def delete_capture(self):
        entry = self.delete_target or self.entry
        if entry is None or self.delete_key is not None:
            return
        def delete():
            stat = entry.path.stat()
            if (stat.st_mtime_ns, stat.st_size) != (entry.modified, entry.size):
                raise ValueError('File changed')
            entry.path.unlink()
        self.revision += 1
        self.delete_key = ('delete', self.revision)
        self.reads.request(self.delete_key, delete, -20)

    def confirm_delete(self, entry=None, *, dropped=False):
        entry = entry or self.entry
        if entry is not None:
            self.delete_target = entry
            self.delete_from_drop = dropped
            result = self.reads.cache.get(self.image_key(entry, True))
            self.delete_art = result.value[0] if result is not None and not result.error else None
            self.deleting, self.focus = True, 60
            survivors = [item for item in self.entries if item != entry]
            following = self.following = (self.entry if self.entry is not None and self.entry != entry
                                          else survivors[0] if survivors else None)
            if following is not None:   # the large picture after the deletion, read before it is shown
                key = self.image_key(following)
                if self.reads.wanted is not None:
                    self.reads.wanted = self.reads.wanted | {key}
                self.request_picture(following)

    def begin_drag(self, x, y):
        self.cancel_drag()
        if self.choosing or self.deleting or self.commit_key is not None or self.delete_key is not None:
            return False
        index = self.hit(x, y)
        if index is None or not 100 <= index < 100 + len(self.entries):
            return False
        self.drag_target = self.entries[index - 100]
        self.drag_origin = self.drag_point = (x, y)
        self.dragging = False
        return True

    def move_drag(self, x, y):
        if self.drag_target is None:
            return False
        if not self.dragging and math.dist(self.drag_origin, (x, y)) < 4:
            return False
        self.dragging = True
        self.drag_point = (x, y)
        self.scroll_target, self.velocity = self.scroll, 0
        self.hovered = 13 if self.contains(self.DELETE, x, y) else None
        return True

    def cancel_drag(self):
        active = self.dragging
        self.drag_target = self.drag_origin = self.drag_point = None
        self.dragging = False
        if active:
            self.hovered = None

    def release_drag(self, x, y):
        target = self.drag_target
        dropped = self.dragging and self.contains(self.DELETE, x, y)
        self.cancel_drag()
        if dropped and target is not None:
            self.confirm_delete(target, dropped=True)
        return 'changed'

    @property
    def overlay_active(self):
        return self.dragging or self.burn_seconds is not None

    def close(self):
        self.cancel_drag()
        self.burn_seconds, self.burn_image = None, None
        self.burn_target, self.burn_clock = None, None
        self.reads.close()
        self.text_cache.clear()
        self.image_cache.clear()
        self.burn_fits.clear()
        self.modal_cache.clear()
        self.surface_cache.clear()
        self.kept_pages.clear()
        self.kept_dialogs.clear()
        self.backdrops.clear()
        self.icon_cache.clear()

    @property
    def animation_running(self):
        icon = self.reads.cache.get(self.lava_key)
        return bool(not (self.choosing or self.deleting)
                    and icon is not None and not icon.error and len(icon.value) > 1)

    @property
    def scrolling(self):
        return abs(self.scroll_target - self.scroll) >= 0.025 or abs(self.velocity) >= 0.1

    def burn_landed(self, seconds):
        """Whether the falling picture has met the lava by then, in the game's steps, as draw shows it."""
        step = math.floor(seconds * 12 + 1e-9)
        return min(1, step / 12 / self.BURN_SECONDS) >= self.BURN_LANDING

    @property
    def burn_cue_seconds(self):
        """When the fire sound starts: BURN_LEAD before the step the picture meets
        the lava and starts to burn, as the user timed it on a recording."""
        return math.ceil(self.BURN_LANDING * self.BURN_SECONDS * 12 - 1e-9) / 12 - self.BURN_LEAD

    def burn_heard(self, seconds):
        """Whether the fire sound has started by then."""
        return seconds + 1e-9 >= self.burn_cue_seconds

    def ensure_visible(self, immediate=False):
        row = self.selected // self.COLUMNS
        top, bottom = row * self.row_height, (row + 1) * self.row_height
        height = self.LIST[3] - self.LIST[1]
        self.scroll_target = max(0, min(self.max_scroll,
            top if top < self.scroll_target else bottom - height if bottom > self.scroll_target + height
            else self.scroll_target))
        if immediate:
            self.scroll, self.velocity = self.scroll_target, 0

    def next_change(self):
        """Seconds until the lava's next frame or the burn's, whichever comes first; None when
        neither runs. The window waits that long. The burn's frames (BURN_FPS) hold the fire's
        steps, and its sound has a wait of its own: caught by ticks of their own, the steps took
        70 or 88 ms in turn rather than 83."""
        waits = []
        if self.burn_seconds is not None and not (self.choosing or self.deleting):
            if self.burn_clock == 'waiting':
                return 0
            fps = self.BURN_FPS
            waits.append((math.floor(self.burn_seconds * fps + 1e-9) + 1) / fps - self.burn_seconds)
            if not self.burn_heard(self.burn_seconds):
                waits.append(self.burn_cue_seconds - self.burn_seconds)
        if self.animation_running:
            waits.append((math.floor(self.icon_seconds * 12 + 1e-9) + 1) / 12 - self.icon_seconds)
        return max(0, min(waits)) if waits else None

    def animate(self, seconds):
        if self.choosing or self.deleting:
            return False
        icon_changed = False
        if self.burn_seconds is not None:
            heard = self.burn_heard(self.burn_seconds)
            frame = math.floor(self.burn_seconds * self.BURN_FPS + 1e-9)
            burning = max(0, seconds)
            if self.burn_clock == 'waiting':
                # Its clock starts with its first frame. The one that closes the confirmation
                # is the page's costliest (about 75 ms at 3440x1440 until Tk shows it), and
                # counting that time cut the picture's first place above the lava to a glimpse.
                burning = 0
            elif self.burn_clock == 'drawn':
                burning, self.burn_clock = min(burning, 1 / 60), None
            self.burn_seconds += burning
            if not heard and self.burn_heard(self.burn_seconds):
                self.burn_cue = True   # the scene plays the fire's sound and clears it
            if self.burn_seconds >= self.BURN_SECONDS:
                self.burn_seconds, self.burn_image = None, None
                self.burn_target, self.burn_clock = None, None
                self.burn_fits.clear()
                icon_changed = True
            else:   # drawn on its BURN_FPS frames, which hold the fire's steps (see draw_held_image)
                icon_changed = (self.burn_clock == 'waiting'
                                or math.floor(self.burn_seconds * self.BURN_FPS + 1e-9) != frame)
        if self.animation_running:
            self.icon_seconds += max(0, seconds)
            frame = math.floor(self.icon_seconds * 12 + 1e-9) % len(self.reads.cache[self.lava_key].value)
            icon_changed = icon_changed or frame != self.icon_frame
            self.icon_frame = frame
        distance = self.scroll_target - self.scroll
        if abs(distance) < 0.025 and abs(self.velocity) < 0.1:
            self.scroll, self.velocity = self.scroll_target, 0
            return icon_changed
        seconds = max(0, seconds)
        decay = math.exp(-24 * seconds)
        change = (self.velocity - 24 * distance) * seconds
        self.scroll = max(0, min(self.max_scroll, self.scroll_target + (-distance + change) * decay))
        self.velocity = (self.velocity - 24 * change) * decay
        return True

    def wheel(self, steps):
        if self.deleting:
            return False
        if self.choosing:
            self.folder_offset = max(0, min(max(0, len(self.folders) - 6), self.folder_offset + round(steps * 3)))
            return True
        self.scroll_target = max(0, min(self.max_scroll, self.scroll_target + steps * self.row_height))
        return True

    def row_rect(self, index):
        top = self.LIST[1] + (index // self.COLUMNS) * self.row_height - self.scroll
        left = self.LIST[0] + (index % self.COLUMNS) * 76
        return left, top, left + 70, top + self.row_height - 3

    def hit(self, x, y):
        if self.deleting or self.choosing:
            x -= self.dialog_shift   # the dialogs are laid out on the classic page, then centred
        if self.deleting:
            return next((60 + i for i, rect in enumerate(self.CONFIRM_BUTTONS) if self.contains(rect, x, y)), None)
        if self.choosing:
            controls = {40: self.PATH, **dict(enumerate(self.FOLDER_TOOLS, 41)),
                        45: self.FOLDER_BUTTONS[0], 46: self.FOLDER_BUTTONS[1]}
            if self.contains(self.FOLDER_LIST, x, y):
                if x >= 440 and len(self.folders) > 6:
                    return 47
                index = self.folder_offset + int((y - self.FOLDER_LIST[1]) // 20)
                return 1000 + index if index < len(self.folders) else None
        else:
            controls = {**dict(enumerate(self.SCALES)), 4: self.INCLUDE_UI, 5: self.INCLUDE_FILTER,
                        **dict(enumerate(self.FOOTER, 10)), 13: self.DELETE, 15: self.REFRESH,
                        18: self.OPEN_FOLDER}
            if self.contains(self.LIST, x, y):
                if x >= self.LIST[2] - 3 and self.max_scroll:
                    return 14
                row = int((y - self.LIST[1] + self.scroll) // self.row_height)
                column = int((x - self.LIST[0]) // 76)
                index = row * self.COLUMNS + column
                return 100 + index if index < len(self.entries) and column < self.COLUMNS and self.contains(
                    self.row_rect(index), x, y) else None
        return next((i for i, rect in controls.items() if self.contains(rect, x, y)), None)

    def hover(self, x, y):
        index = self.hit(x, y)
        changed = index != self.hovered or self.keyboard_navigation and self.focus == 13
        self.keyboard_navigation = False
        self.hovered = index
        if self.choosing:
            return changed
        if index is None or index == self.focus:
            return changed
        self.focus = index
        return True

    def activate(self):
        if self.commit_key is not None or self.delete_key is not None:
            return 'changed'
        if self.deleting:
            if self.focus == 61:
                return 'gallery_delete'
            self.deleting, self.focus = False, 13
            self.delete_target = None
            self.delete_from_drop, self.delete_art = False, None
        elif self.choosing:
            if self.focus == 40:
                self.browse(self.path_value())
            elif self.focus >= 1000 and self.focus - 1000 < len(self.folders):
                self.browse(self.folders[self.focus - 1000])
            elif self.focus in (41, 42, 43):
                self.browse(ScreenshotSettings().folder if self.focus == 41 else
                            Path.home() if self.focus == 42 else self.browsing.parent)
            elif self.focus == 44:
                if os.name == 'nt':
                    self.revision += 1
                    self.folder_key = ('drives', self.revision)
                    self.reads.request(self.folder_key, lambda: tuple(Path(f'{letter}:/')
                        for letter in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ' if os.path.isdir(f'{letter}:/')), -10)
                    self.folders = ()
                    self.folder_offset, self.folder_selected = 0, 0
                else:
                    self.browse(Path('/'))
            elif self.focus == 45:
                self.choosing, self.focus = False, 11
            elif self.focus == 46:
                return 'gallery_folder'
        elif self.focus in range(4):
            self.scale = self.focus + 1
            return 'gallery_scale'
        elif self.focus == 4:
            self.include_ui = not self.include_ui
            return 'gallery_options'
        elif self.focus == 5:
            self.include_filter = not self.include_filter
            return 'gallery_options'
        elif self.focus == 10:
            return 'gallery_back'
        elif self.focus == 11:
            self.choose_folder()
        elif self.focus == 12:
            return 'gallery_capture'
        elif self.focus == 13 and self.entry is not None:
            self.confirm_delete()
        elif self.focus == 15:
            self.error = self.status = ''
            self.refresh()
        elif self.focus == 18:
            if self.open_key is None:
                self.revision += 1
                self.open_key = ('open', self.revision)
                folder = self.folder
                self.reads.request(self.open_key, lambda: open_capture_folder(folder), -20)
        elif 100 <= self.focus < 100 + len(self.entries):
            self.selected = self.focus - 100
            self.ensure_visible()
        return 'changed'

    def path_value(self):
        value = Path(self.draft.strip()).expanduser()
        return value if value.is_absolute() else self.browsing / value

    def click(self, x, y):
        self.keyboard_navigation = False
        if self.commit_key is not None or self.delete_key is not None:
            return 'changed'
        index = self.hit(x, y)
        if index is None:
            return 'changed'
        self.focus = index
        if index == 47:
            self.folder_offset = max(0, min(len(self.folders) - 6,
                round((len(self.folders) - 6) * (y - 156) / 124)))
        elif index == 14:
            self.scroll_target = self.max_scroll * (y - self.LIST[1]) / (self.LIST[3] - self.LIST[1])
        else:
            return self.activate() if index != 40 else 'changed'
        return 'changed'

    def edit_text(self, key, char='', control=False, backwards=False):
        start, end = sorted((self.caret, self.anchor))
        if control and key.lower() == 'a':
            self.anchor, self.caret = 0, len(self.draft)
        elif key in ('Left', 'Right', 'Home', 'End'):
            self.caret = (0 if key == 'Home' else len(self.draft) if key == 'End' else
                          max(0, self.caret - 1) if key == 'Left' else min(len(self.draft), self.caret + 1))
            if not backwards:
                self.anchor = self.caret
        elif key in ('BackSpace', 'Delete') or char:
            if start == end and not char:
                start, end = (max(0, start - 1), end) if key == 'BackSpace' else (start, min(len(self.draft), end + 1))
            char = ''.join(c for c in char if c.isprintable())[:2048 - len(self.draft) + end - start]
            self.draft = self.draft[:start] + char + self.draft[end:]
            self.caret = self.anchor = start + len(char)

    def key(self, key, backwards=False, char='', control=False):
        if self.drag_target is not None:
            self.cancel_drag()
            if key == 'Escape':
                return 'changed'
        self.keyboard_navigation = True
        if self.commit_key is not None or self.delete_key is not None:
            return 'changed'
        if key == 'Escape':
            if self.deleting:
                self.deleting, self.focus = False, 13
                self.delete_target = None
                self.delete_from_drop, self.delete_art = False, None
            elif self.choosing:
                self.choosing, self.focus = False, 11
            else:
                return 'gallery_back'
        elif self.choosing and self.focus == 40 and key not in ('Tab', 'Return', 'KP_Enter'):
            self.edit_text(key, char, control, backwards)
        elif key in ('Return', 'KP_Enter', 'space'):
            return self.activate()
        elif self.deleting:
            if key in ('Left', 'Right', 'Tab'):
                self.focus = 61 if self.focus == 60 else 60
        elif key == 'Tab':
            controls = ((40, 41, 42, 43, 44, 1000 + self.folder_selected, 45, 46) if self.choosing else
                        (15, 0, 1, 2, 3, 4, 5, 100 + self.selected, 13, 10, 11, 18, 12))
            index = controls.index(self.focus) if self.focus in controls else -1
            self.focus = controls[(index + (-1 if backwards else 1)) % len(controls)]
        elif self.choosing and key in ('Up', 'Down') and self.folders:
            self.folder_selected = max(0, min(len(self.folders) - 1,
                                            self.folder_selected + (-1 if key == 'Up' else 1)))
            self.folder_offset = max(0, min(self.folder_selected, max(self.folder_offset, self.folder_selected - 5)))
            self.focus = 1000 + self.folder_selected
        elif not self.choosing and key in ('Up', 'Down', 'Prior', 'Next', 'Left', 'Right') and self.entries:
            step = (-self.COLUMNS if key == 'Up' else self.COLUMNS if key == 'Down' else
                    -1 if key == 'Left' else -3 * self.COLUMNS if key == 'Prior' else
                    3 * self.COLUMNS if key == 'Next' else 1)
            self.selected = max(0, min(len(self.entries) - 1, self.selected + step))
            self.focus = 100 + self.selected
            self.ensure_visible()
        elif not self.choosing and key == 'Delete' and self.entry:
            self.confirm_delete()
        return 'changed'

    def fitted_held(self, raw, entry, size, cache=None):
        """A held or burning picture at its size on the page; grey while it is still being read.
        A falling picture changes size on each frame: it keeps its own few, not the thumbnails'."""
        cache, limit = (self.image_cache, 48) if cache is None else (cache, 2)
        fit_key = 'held', entry, size
        if fit_key not in cache:
            sprite = (fit_capture(raw, size).convert('RGBA') if raw is not None
                      else Image.new('RGBA', size, c('#999999')))
            remember(cache, fit_key, sprite, limit)
        return cache[fit_key]

    def held_sprite(self, sx, sy, point):
        """The picture being dragged, fitted to its box, and its top left corner in pixels."""
        entry = self.drag_target
        result = self.request_picture(entry, thumb=True)
        raw = result.value[0] if result is not None and not result.error else None
        x, y = self.drag_point
        x, y = max(30, min(self.PANEL[2] - 12, x)), max(24, min(358, y - 12))
        sprite = self.fitted_held(raw, entry, (max(1, round(56 * sx)), max(1, round(42 * sy))))
        left, top = point(x, y)
        return sprite, left - sprite.width // 2, top - sprite.height // 2

    def held_overlay(self, size, *, visible=True, coverage=False):
        """The picture being dragged, framed as draw puts it over the page, for a presenter
        that moves it by itself: (picture, (left, top)) in the pixels of a page of this
        size, or None. Redrawing the whole page for each step of the pointer was what
        made dragging slow in a large window."""
        if not self.dragging or self.choosing or self.deleting:
            return None
        layout = self.wide_layout(*size, 510 if visible else 512)
        if layout != (self.spread, self.shift):
            self.lay_out(*layout)
        sx, sy = size[0] / (510 if visible else 512), size[1] / 384
        if self.spread:
            sx = sy

        def point(x, y):
            return round((x - int(visible) + self.shift) * sx), round(y * sy)

        sprite, left, top = self.held_sprite(sx, sy, point)
        outline = max(1, round(sx))
        if (self.held_cache is None or self.held_cache[0] is not sprite
                or self.held_cache[1] != (outline, coverage)):
            # The picture is opaque, and its gold frame covers the pixel around it.
            picture = Image.new('RGB', (sprite.width + 2, sprite.height + 2))
            picture.paste(sprite, (1, 1), sprite)
            if coverage:
                picture.putalpha(0)  # only the gold outline takes the filter
            ImageDraw.Draw(picture).rectangle((0, 0, sprite.width + 1, sprite.height + 1), outline=c('#f4d873'),
                                              width=outline)
            self.held_cache = sprite, (outline, coverage), picture
        return self.held_cache[2], (left - 1, top - 1)

    def draw(self, viewport, font, *, visible=False, background_key=None, held_picture=True, in_place=False):
        """The page. held_picture False leaves out the picture being dragged, for a
        presenter that shows it with held_overlay.

        ``in_place`` is for a caller that shows each page before it asks for the next (the
        window): while no picture is held or burning, a page drawn over the same surface as
        the last one drawn so is that same picture, drawn over again where the focus, the
        list, the delete button or its label changed, and ``redrawn`` lists those parts as
        (box in pixels, the pixels it had or None where all of it changed). It is None when
        the page is a new picture. Copying the window-sized surface for each control or
        picture the pointer reached took about 2.5 ms at 3440x1440.
        """
        modal = self.choosing or self.deleting
        if visible:
            self.prepare_preview_size(viewport.size)
        else:
            layout = self.wide_layout(*viewport.size, 512)
            if layout != (self.spread, self.shift):
                self.lay_out(*layout)
        right = self.right
        # How far the wide page's frame may reach, in the page's own units.
        wide = (math.ceil(int(visible) - self.shift), 0,
                math.floor(int(visible) + 509 + self.spread + self.shift), 383) if self.spread else None
        wanted = {self.image_key(self.entries[i], True) for i in self.visible_indices}
        if self.drag_target is not None:
            wanted.add(self.image_key(self.drag_target, True))
        if self.entry:
            wanted.add(self.image_key(self.entry))
        if self.deleting and self.following is not None:
            wanted.add(self.image_key(self.following))
        self.reads.wanted = frozenset(wanted)
        surface_key = (viewport.size, visible, id(font), background_key or id(viewport), self.surface_state,
                       menu_theme.current().name)
        surface = self.surface_cache.get(surface_key) if not modal else None
        list_state = None if modal else self.list_state(viewport, visible, font)
        key = (viewport.size, visible, id(font), background_key or id(viewport), id(self.entries),
               self.selected, self.scroll, self.scale, self.include_ui, self.include_filter, self.error, self.status,
               self.art_revision, self.choosing, self.deleting, self.icon_frame,
               menu_theme.current().name)
        cached = self.modal_cache.get(key) if modal else None
        if not modal:
            self.modal_cache.clear()
            self.kept_dialogs.clear()
        # A dialog changes with the pointer and the keys only in its buttons and the folders
        # it lists: the page last drawn in place with it is drawn over again in those. Copying
        # the darkened page and laying the dialog over it again took about 5 ms at 3440x1440,
        # the folder chooser's about 10.
        target = self.delete_target or self.entry
        if self.choosing:
            dialog_key = (key, self.draft, self.caret, self.anchor, self.focus == 40, tuple(self.folders),
                          self.folder_offset, self.folder_error, self.applied_folder == self.folder_key,
                          self.commit_key is not None)
        else:
            dialog_key = (key, target.path if target is not None else None) if self.deleting else None
        kept_dialog = self.kept_dialogs.get(visible) if in_place and dialog_key is not None else None
        if kept_dialog is not None and kept_dialog[0] != dialog_key:
            kept_dialog = None
        dialog_in_place = in_place and dialog_key is not None
        # Drawn in place only over its own surface, with every picture in sight read.
        in_place = in_place and not modal and not self.overlay_active and list_state is not None
        kept = self.kept_pages.get(visible) if in_place and surface is not None else None
        if kept is not None and kept[0] != surface_key:
            kept = None
        self.redrawn = None
        image = (kept[1] if kept is not None else kept_dialog[1] if kept_dialog is not None
                 else cached.copy() if cached is not None
                 else surface[0].copy() if surface is not None else self.backdrop(viewport).copy())
        draw = ImageDraw.Draw(image)
        sx, sy = viewport.width / (510 if visible else 512), viewport.height / 384
        if self.spread:
            sx = sy   # the wide page is not stretched: it has more units across
        origin = (0, 0)
        dialog = 0    # the dialogs' own offset: they are centred on the wide page
        gold, white, muted, cyan = c('#f4d873'), c('#eeeeee'), c('#999999'), c('#77c9dc')

        def point(x, y):
            return (round((x - int(visible) + self.shift + dialog) * sx) - origin[0],
                    round(y * sy) - origin[1])

        def box(rect, fill=c('#222222'), outline=c('#626262')):
            draw.rectangle((*point(*rect[:2]), *point(*rect[2:])), fill=fill, outline=outline,
                           width=max(1, round(min(sx, sy))))

        def glyph(value, color=white):
            key = id(font), str(value), color
            if key not in self.text_cache:
                remember(self.text_cache, key, label_text(font, value, color))
            return self.text_cache[key]

        def text(value, x, y, width=200, color=white, scale=0.7, right=False, tail=False, flush=False, center=False):
            if not value:
                return
            value = str(value)
            if glyph(value, color).width * scale > width:
                suffix = '...'
                low, high = 0, len(value)
                while low < high:
                    count = (low + high + 1) // 2
                    candidate = value[-count:] if tail else value[:count]
                    if glyph((suffix + candidate) if tail else (candidate + suffix), color).width * scale <= width:
                        low = count
                    else:
                        high = count - 1
                value = value[-low:] if tail and low else value[:low]
                value = suffix + value if tail else value + suffix
            raw = glyph(value, color)
            # Whole window pixels per font pixel where that is near (crisp).
            scale_x = crisp(scale, sx, width / max(1, raw.width))
            scale_y = crisp(scale, sy) if scale_x != scale else scale
            ink = raw.getbbox()
            if ink:
                # Centre the ink itself; flush labels keep only the trailing bearing.
                raw = raw.crop((ink[0] if flush or center else 0, ink[1], ink[2] if center else raw.width, ink[3]))
                if not center:
                    # The taller and shorter glyphs on a line share the capitals' baseline.
                    y += (ink[1] - cap_top()) * scale_y
            key = ('fit', id(font), value, color, scale, sx, sy, flush, center)
            if key not in self.text_cache:
                remember(self.text_cache, key, raw.resize((max(1, round(raw.width * scale_x * sx)),
                    max(1, round(raw.height * scale_y * sy))), Image.Resampling.NEAREST))
            raw = self.text_cache[key]
            x, y = point(x, y)
            if center:
                x, y = x - raw.width // 2, y - raw.height // 2
            image.paste(raw, (x - raw.width if right else x, y), raw)

        def cap_top():
            ink = glyph('H').getbbox()
            return ink[1] if ink else 0

        def button(rect, label, index, enabled=True, active=False, scale=0.7, centered=False, inset=8):
            highlighted = self.focus == index or self.choosing and self.hovered == index
            box(rect, c('#303030') if highlighted else c('#222222'),
                gold if highlighted else cyan if active else c('#626262'))
            x, y = rect[0] + inset, rect[1] + 7
            if centered:
                raw = glyph(label)
                capitals = glyph('H').getbbox()
                x = (rect[0] + rect[2] - raw.width * scale) / 2
                # Centre the capitals, so every label in a row shares one baseline.
                y = (rect[1] + rect[3] - ((capitals[3] - capitals[1]) if capitals else raw.height) * scale) / 2
            text(label, x, y, rect[2] - rect[0] - 2 * inset, white if enabled else muted, scale)

        shown = []   # where pictures are, in pixels: the theme's sign keeps out of them
        framed_left = [None]   # the large picture's left frame edge, in page units, once drawn

        def keep_clear(left, top, right, bottom):
            shown.append((left + origin[0], top + origin[1], right + origin[0], bottom + origin[1]))

        coverage = viewport.info.get('filter_coverage', False)

        def picture(entry, rect, thumb=False, outline=c('#626262')):
            key = self.image_key(entry, thumb)
            left, top = point(rect[0] + 1, rect[1] + 1)
            right, bottom = point(rect[2] - 1, rect[3] - 1)
            size = max(1, right - left), max(1, bottom - top)
            result = self.request_picture(entry, thumb)
            if result is None:
                keep_clear(*point(*rect[:2]), *point(*rect[2:]))   # a slot still waiting for its picture
                box(rect, c('#222222'), outline)
                text('...', (rect[0] + rect[2]) / 2 - 6, (rect[1] + rect[3]) / 2, 30, muted)
                return None
            if result.error:
                box(rect, c('#222222'), outline)
                text('Unavailable', rect[0] + 8, (rect[1] + rect[3]) / 2, rect[2] - rect[0] - 16, muted)
                return None
            fit_key = key, size, coverage
            if fit_key not in self.image_cache:
                saved = result.value
                photo = saved.fitted.get(size)
                if photo is None:
                    photo = fit_capture(saved[0], size)
                fitted = photo.convert('RGBA')
                if coverage:
                    # The exact pasted pixels bypass the CRT. Clipping, scrolling
                    # and drawing a label or dialog over them work as usual.
                    fitted.putalpha(0)
                remember(self.image_cache, fit_key, fitted, 48)
            fitted = self.image_cache[fit_key]
            pos = left + (size[0] - fitted.width) // 2, top + (size[1] - fitted.height) // 2
            image.paste(fitted, pos)
            keep_clear(*pos, pos[0] + fitted.width - 1, pos[1] + fitted.height - 1)
            border = max(1, round(min(sx, sy)))
            draw.rectangle((pos[0] - border, pos[1] - border,
                            pos[0] + fitted.width + border - 1, pos[1] + fitted.height + border - 1),
                           outline=outline, width=border)
            if rect == self.PREVIEW:
                # The picture keeps its own shape inside the preview: remember where its frame
                # starts, in page units, so the details under it line up with that edge.
                framed_left[0] = (pos[0] - border + origin[0]) / sx + int(visible) - self.shift - dialog
            return result.value[1]

        def list_cells(clip, indices):
            """Draw these pictures and their dates, cut to ``clip`` (pixels), over the list's ground."""
            nonlocal image, draw, origin
            base, base_draw = image, draw
            origin = clip[:2]
            image = Image.new('RGBA', (clip[2] - clip[0], clip[3] - clip[1]), c('#181818'))
            draw = ImageDraw.Draw(image)
            first = len(shown)
            for index in indices:
                entry = self.entries[index]
                rect = self.row_rect(index)
                height = 50
                outline = gold if self.focus == 100 + index and not modal else cyan if self.selected == index else c('#626262')
                picture(entry, (rect[0], rect[1], rect[2], rect[1] + height), True, outline)
                text(entry.date.replace('  ', ' '), rect[0] + 2, rect[1] + height + 5,
                     rect[2] - rect[0] - 4, cyan if self.selected == index else muted,
                     0.4)
            # Thumbnails scrolled partly out of the list are cut off at its edge.
            shown[first:] = [(max(left, clip[0]), max(top, clip[1]), min(right, clip[2] - 1), min(bottom, clip[3] - 1))
                             for left, top, right, bottom in shown[first:]]
            base.paste(image, clip[:2])
            image, draw, origin = base, base_draw, (0, 0)

        def draw_list():
            box(self.LIST, c('#181818'), None)
            list_cells((*point(*self.LIST[:2]), *point(*self.LIST[2:])), self.visible_indices)
            if self.max_scroll:
                height = self.LIST[3] - self.LIST[1]
                thumb = max(16, height * height / (math.ceil(len(self.entries) / self.COLUMNS) * self.row_height))
                top = self.LIST[1] + (height - thumb) * self.scroll / self.max_scroll
                bar = self.LIST[2] - 3
                box((bar, self.LIST[1], bar + 2, self.LIST[3]), c('#303030'), None)
                box((bar, top, bar + 2, top + thumb), c('#858585'), None)

        def delete_ground():
            highlighted = self.hovered == 13 or self.focus == 13 and self.keyboard_navigation
            return (c('#422622') if self.deleting or self.dragging and self.hovered == 13 else
                    c('#2b1d1b') if highlighted else c('#181818'))

        def draw_delete(clear=True):
            if clear:
                box(self.DELETE, delete_ground(), None)
            theme = menu_theme.current().name
            icon = self.request_lava()
            if icon is not None and not icon.error:
                icon_key = sx, sy, theme
                if icon_key not in self.icon_cache:
                    size = max(1, round(40 * sx)), max(1, round(20 * sy))
                    remember(self.icon_cache, icon_key, tuple(ImageOps.contain(frame, size,
                        Image.Resampling.NEAREST) for frame in icon.value), 3)
                frames = self.icon_cache[icon_key]
                sprite = frames[self.icon_frame % len(frames)]
                x, y = point(self.DELETE[0] + 21, self.DELETE[1] + 12)
                image.paste(sprite, (x - sprite.width // 2, y - sprite.height // 2), sprite)
            else:
                text('Del', self.DELETE[0] + 8, self.DELETE[1] + 8, 30, white, 0.6)

        def draw_hint():
            if modal or self.hovered != 13:
                return False
            hint = self.hint_rect
            box(hint, c('#303030'), c('#858585'))
            text('Delete screenshot', hint[0] + 6, hint[1] + 4, 112, white, 0.6)
            return True

        held = []   # where the held or burning picture is drawn, in pixels

        def draw_held_image():
            if modal or not self.overlay_active:
                return
            if self.dragging:
                if not held_picture:
                    return   # the presenter shows it by itself: see held_overlay
                sprite, left, top = self.held_sprite(sx, sy, point)
                if coverage:
                    sprite = sprite.copy()
                    sprite.putalpha(0)
                image.paste(sprite, (left, top), None if coverage else sprite)
                outline = max(1, round(sx))
                draw.rectangle((left - 1, top - 1, left + sprite.width, top + sprite.height), outline=gold,
                               width=outline)
                held.append((left - 1 - outline, top - 1 - outline,
                             left + sprite.width + outline + 1, top + sprite.height + outline + 1))
                return
            raw = self.burn_image
            if self.burn_clock == 'waiting':
                self.burn_clock = 'drawn'   # its clock starts now: see animate
            # The picture falls to the lava and burns away from its foot. It moves on its
            # BURN_FPS frames; its fire flickers and sparks in the game's steps.
            step = math.floor(self.burn_seconds * 12 + 1e-9)
            progress = min(1, step / 12 / self.BURN_SECONDS)
            moved = min(1, math.floor(self.burn_seconds * self.BURN_FPS + 1e-9) / self.BURN_FPS / self.BURN_SECONDS)
            fall = min(1, moved / self.BURN_LANDING)
            sinking = max(0, moved - self.BURN_LANDING) / (1 - self.BURN_LANDING)
            scale = 1 - 0.45 * fall
            width, height = 56 * scale, 42 * scale
            x = self.DELETE[0] + 21
            # It falls until its foot meets the pool's middle, then sinks into it as it burns.
            y = (self.DELETE[1] - 24 + (24 + self.BURN_ENTRY - height / 2) * fall * fall
                 + self.BURN_SINK * height * sinking)
            sprite = self.fitted_held(raw, self.burn_target, (max(1, round(width * sx)), max(1, round(height * sy))),
                                      self.burn_fits)
            left, top = point(x, y)
            left, top = left - sprite.width // 2, top - sprite.height // 2
            block = max(1, round(min(sx, sy)))
            # Alight once it meets the lava: the fire stays a little above the lava's
            # line as it sinks, and the last of it burns as it goes under.
            burnt = 0 if progress < self.BURN_LANDING else min(1, 0.12 + 0.88 * sinking)
            original = sprite
            sprite, sparks = burn(sprite, burnt, step, block)
            # Where it enters the lava: in front of the pool's far half, the near half
            # stays in front of it.
            lava = point(0, self.DELETE[1] + self.BURN_ENTRY)[1]
            sprite = sprite.crop((0, 0, sprite.width, max(0, min(sprite.height, lava - top))))
            rise = min((spark_y for _x, spark_y, _colour in sparks), default=0)
            held.append((left - block, top + min(0, rise) - block,
                              left + sprite.width + 2 * block, max(top + sprite.height, lava) + block))
            for spark_x, spark_y, colour in sparks:
                if top + spark_y < lava:
                    draw.rectangle((left + spark_x, top + spark_y,
                                    left + spark_x + block - 1, top + spark_y + block - 1), fill=colour)
            if sprite.height:
                if coverage:
                    # Keep the surviving thumbnail clean as it sinks. Only
                    # charred pixels and flames belong to the animation.
                    opaque = sprite.getchannel('A')
                    if burnt:
                        changed = numpy.any(numpy.asarray(sprite) != numpy.asarray(original)[:sprite.height], axis=2)
                        sprite.putalpha(Image.fromarray(changed).convert('L'))
                    else:
                        sprite.putalpha(0)
                    image.paste(sprite, (left, top), opaque)
                else:
                    image.paste(sprite, (left, top), sprite)

        def drawn_box(rect):   # the pixels that box covers for rect
            return (*point(*rect[:2]), *(edge + 1 for edge in point(*rect[2:])))

        def hint_and_sign():
            # The label lies over the large picture: the theme's sign shows in it all the same.
            if draw_hint():
                menu_theme.watermark(image, self.PANEL, point, (), drawn_box(self.hint_rect))

        footer_buttons = {
            10: (self.FOOTER[0], 'Close'),
            11: (self.FOOTER[1], 'Change folder'),
            18: (self.OPEN_FOLDER, 'Open folder'),
            12: (self.FOOTER[2], 'Capture PNG'),
        }

        def lit_button(index):
            """Draw the control that lights up when ``index`` has the focus; its rectangle,
            or None for a focus that lights none of them."""
            if index == 15:
                button(self.REFRESH, 'Refresh', 15)
                return self.REFRESH
            if index is not None and 0 <= index < len(self.SCALES):
                button(self.SCALES[index], f'{index + 1}x', index, active=self.scale == index + 1,
                       centered=True, inset=6)
                return self.SCALES[index]
            if index in (4, 5):
                rect, label, checked = ((self.INCLUDE_UI, 'With menus', self.include_ui) if index == 4 else
                                        (self.INCLUDE_FILTER, 'With filter', self.include_filter))
                check = rect[0] + 5
                box(rect, c('#222222'), gold if self.focus == index else c('#626262'))
                box((check, 55, check + 8, 63), cyan if checked else c('#181818'))
                if checked:
                    draw.line([point(check + 1, 59), point(check + 3, 61), point(check + 7, 56)],
                              fill=c('#181818'), width=max(1, round(sx)))
                text(label, check + 14, 55, rect[2] - check - 18)
                return rect
            if index in footer_buttons:
                rect, label = footer_buttons[index]
                focused, primary = self.focus == index, index == 12
                highlight = c('#303030') if primary else c('#454545')
                box(rect, highlight if focused else c('#222222'),
                    gold if focused else cyan if primary else c('#626262'))
                left, top, end, bottom = rect
                # Close has no descenders, so its ink needs less downward adjustment.
                offset = 0.5 if index == 10 else 1
                text(label, (left + end) / 2, (top + bottom) / 2 + offset, end - left - 8, scale=0.75, center=True)
                return rect
            return None

        def lit_rect(index):
            """The rectangle lit_button draws for ``index``, or None."""
            if index in footer_buttons:
                return footer_buttons[index][0]
            return {15: self.REFRESH, **dict(enumerate(self.SCALES)), 4: self.INCLUDE_UI, 5: self.INCLUDE_FILTER}.get(index)

        def keep():
            # What the page shows over its surface: the list, the control lit, the delete
            # button's label and its ground and lava.
            if in_place:
                self.kept_pages[visible] = surface_key, image, (
                    list_state, self.focus, self.hovered == 13, (delete_ground(), self.icon_frame))
            return image

        if kept is not None:
            # The page last drawn in place over this surface, drawn over again where what it
            # shows changed, each part with the theme's sign as the page has it.
            parts = self.redrawn = []

            def again(place, paint, *args, sign=True, avoid=(), compare=True):
                place = (max(0, place[0]), max(0, place[1]), min(image.width, place[2]), min(image.height, place[3]))
                if place[0] < place[2] and place[1] < place[3]:
                    before = image.crop(place) if compare else None
                    paint(*args)
                    if sign:
                        menu_theme.watermark(image, self.PANEL, point, avoid, place)
                    parts.append((place, before))

            drawn_list, lit_focus, hinted, ground = kept[2]
            if list_state != drawn_list:
                listed = (*point(*self.LIST[:2]), *point(*self.LIST[2:]))   # where the pictures are drawn
                moved = None if self.scrolling else self.focus_moves(drawn_list, list_state)
                cut = []
                for index in (moved or ()):
                    cell = drawn_box(self.cell_rect(index))
                    cell = (max(cell[0], listed[0]), max(cell[1], listed[1]),
                            min(cell[2], listed[2]), min(cell[3], listed[3]))
                    if index in self.visible_indices and cell[0] < cell[2] and cell[1] < cell[3]:
                        again(cell, list_cells, cell, (index,), avoid=shown)
                        cut.append(cell)
                if moved is None:
                    # A list that moves changes all over: sent without comparing.
                    again(drawn_box(self.LIST), draw_list, avoid=shown, compare=not self.scrolling)
                    cut = [drawn_box(self.LIST)]
                if not self.scrolling:
                    # The surface takes the list as it is now, as the surface path below does.
                    for part in (cut if surface[1] == drawn_list else [drawn_box(self.LIST)]):
                        surface[0].paste(image.crop(part), part[:2])
                    self.surface_cache[surface_key] = surface[0], list_state, surface[2]
            if self.focus != lit_focus:
                for index in (lit_focus, self.focus):
                    if lit_rect(index) is not None:
                        again(drawn_box(lit_rect(index)), lit_button, index)
            if (self.hovered == 13) != hinted:
                label = drawn_box(self.hint_rect)
                if hinted:   # the surface is kept without it
                    again(label, lambda: image.paste(surface[0].crop(label), label[:2]), sign=False)
                else:
                    again(label, draw_hint)
            if (delete_ground(), self.icon_frame) != ground:
                again(drawn_box(self.DELETE), draw_delete, sign=False)   # drawn over the sign
            if visible:   # the window compares only around it
                self.held_rect = None
                self.list_drawn = list_state
                self.modal_drawn = None
            return keep()

        if surface is not None:
            # The surface has the list as it was drawn for its list_state, the theme's sign
            # included: on the whole panel the sign took most of a frame's time at 3440x1440.
            if list_state is None or list_state != surface[1]:
                draw_list()
                listed = drawn_box(self.LIST)
                menu_theme.watermark(image, self.PANEL, point, shown, listed)
                if list_state is not None and not self.scrolling:
                    # The surface takes the list as it is now (nothing else is drawn over it),
                    # so that the next frames, a dragged picture's included, need not draw it.
                    surface[0].paste(image.crop(listed), listed[:2])
                    self.surface_cache[surface_key] = surface[0], list_state, surface[2]
            if self.focus != surface[2]:
                # The surface keeps the controls lit as they were when it was drawn: the one
                # lit then and the one lit now are drawn again, with the sign over them.
                for index in (surface[2], self.focus):
                    rect = lit_button(index)
                    if rect is not None:
                        menu_theme.watermark(image, self.PANEL, point, (), drawn_box(rect))
            hint_and_sign()
            draw_delete()
            draw_held_image()
            if visible:   # the window compares only around it
                self.held_rect = held[0] if held else None
                self.list_drawn = list_state if list_state is not None else object()
                self.modal_drawn = None
            return keep()

        def confirm_button(index):
            button(self.CONFIRM_BUTTONS[index - 60], ('Cancel', 'Delete')[index - 60], index, scale=1, centered=True)

        def folder_button(index):
            if index < 45:
                button(self.FOLDER_TOOLS[index - 41], ('Default', 'Home', 'Up', 'Drives')[index - 41], index,
                       centered=True)
            else:
                button(self.FOLDER_BUTTONS[index - 45], ('Cancel', 'Working...' if self.commit_key is not None
                       else 'Use folder')[index - 45], index, active=index == 46, centered=True)

        def dialog_button(index):   # its rectangle
            return (self.CONFIRM_BUTTONS[index - 60] if index >= 60 else
                    self.FOLDER_TOOLS[index - 41] if index < 45 else self.FOLDER_BUTTONS[index - 45])

        def folder_row(index):   # the box a listed folder's row covers, in page units
            y = 156 + (index - self.folder_offset) * 20
            return 65, y + 1, 447, y + 19

        def folder_list():
            box(self.FOLDER_LIST, c('#0c0c0c'))
            for i in range(self.folder_offset, min(len(self.folders), self.folder_offset + 6)):
                y = 156 + (i - self.folder_offset) * 20
                if self.focus == 1000 + i or self.hovered == 1000 + i:
                    box(folder_row(i), c('#253033'), None)
                box((72, y + 7, 80, y + 14), c('#999999'), None)
                box((72, y + 5, 76, y + 7), c('#999999'), None)
                text(self.folders[i].name or str(self.folders[i]).replace('\\', '/'), 86, y + 6, 354)
            if not self.folders:
                text('Unavailable' if self.folder_error else ('Reading folders...' if self.applied_folder != self.folder_key
                     else 'No subfolders'), 78, 202, 356, muted)
            if len(self.folders) > 6:
                height = max(6, 122 * 6 / len(self.folders))
                top = 157 + (122 - height) * self.folder_offset / (len(self.folders) - 6)
                box((444, 157, 447, 279), c('#303030'), None)
                box((444, top, 447, top + height), c('#858585'), None)

        def dialog_lit():
            '''What the pointer and the keys light in the dialog: its buttons, and the folders listed.'''
            if self.choosing:
                return (frozenset(index for index in range(41, 47) if self.focus == index or self.hovered == index),
                        frozenset(i for i in range(self.folder_offset, min(len(self.folders), self.folder_offset + 6))
                                  if self.focus == 1000 + i or self.hovered == 1000 + i))
            return frozenset(index for index in (60, 61) if self.focus == index), frozenset()

        if kept_dialog is not None:
            # The dialog last drawn in place: the buttons the pointer or the keys lit or left
            # drawn again over themselves (a button covers its box), and the folder list again
            # where its rows changed.
            dialog = self.dialog_shift
            parts = self.redrawn = []

            def clipped(place):
                place = (max(0, place[0]), max(0, place[1]), min(image.width, place[2]), min(image.height, place[3]))
                return place if place[0] < place[2] and place[1] < place[3] else None

            buttons_lit, rows_lit = lit = dialog_lit()
            rows = [clipped(drawn_box(folder_row(i))) for i in sorted(rows_lit ^ kept_dialog[2][1])]
            rows = [place for place in rows if place is not None]
            if rows:
                befores = [image.crop(place) for place in rows]
                folder_list()
                parts += zip(rows, befores)
            for index in sorted(buttons_lit ^ kept_dialog[2][0]):
                place = clipped(drawn_box(dialog_button(index)))
                if place is not None:
                    before = image.crop(place)
                    (confirm_button if index >= 60 else folder_button)(index)
                    parts.append((place, before))
            self.kept_dialogs[visible] = dialog_key, image, lit
            if visible:
                self.held_rect = None
                self.list_drawn = object()
                self.modal_drawn = key
            return image

        if cached is None:
            if not menu_theme.panel_scaled(image, self.PANEL, point, wide):
                box(self.PANEL, c('#181818'), c('#858585'))
            text('Screenshots', 36, 26, 250, gold, 1)
            text(f'{len(self.entries)} PNG', self.REFRESH[0] - 12, 29, 70, muted, right=True)
            lit_button(15)
            text('Size', 36, 55, 29, muted)
            for i in range(len(self.SCALES)):
                lit_button(i)
            text(f'{510 * self.scale} x {384 * self.scale}', 239, 59, 66, muted, 0.6, center=True)
            lit_button(4)
            lit_button(5)
            text(str(self.folder).replace('\\', '/'), 36, 75, right - 36, muted, 0.45, tail=True)
            draw_list()
            message = self.error or self.status
            message_color = c('#ff9b9b') if self.error else gold
            if self.entry:
                dimensions = picture(self.entry, self.PREVIEW)
                name = self.entry.path.name.replace('_', ' ')
                kilobytes = f'{self.entry.size / 1024:.0f} KB'
                under = (self.PREVIEW[0] if framed_left[0] is None else framed_left[0]), self.PREVIEW[3]
                text(name, under[0], under[1] + 5, self.DELETE[0] - 8 - under[0], gold, 0.55, flush=True)
                # Size and weight read together under the name, not at opposite ends of the line.
                details = f'{dimensions[0]} x {dimensions[1]}   {kilobytes}' if dimensions else kilobytes
                text(details, under[0], under[1] + 18, self.DELETE[0] - 8 - under[0], muted, 0.55, flush=True)
            else:
                box(self.PREVIEW, c('#0c0c0c'))
                text('Reading folder...' if self.applied_scan != self.scan_key else 'No screenshots yet',
                     (self.PREVIEW[0] + self.PREVIEW[2]) / 2 - 118, (self.PREVIEW[1] + self.PREVIEW[3]) / 2 - 4,
                     240, muted)
            draw_delete()
            for index in footer_buttons:
                lit_button(index)
            if message:
                # In the place of the details line, starting where the picture's name does.
                under = (self.PREVIEW[0] if framed_left[0] is None else framed_left[0]), self.PREVIEW[3]
                box((under[0], under[1] + 14, self.DELETE[0] - 6, under[1] + 26), c('#181818'), None)
                text(message, under[0], under[1] + 18, self.DELETE[0] - 8 - under[0], message_color, 0.55, flush=True)
            menu_theme.watermark(image, self.PANEL, point, shown)
            # Over the sign, as every later frame draws it: the spider's fur showed on the
            # button's ground in this first frame only, for the twelfth of a second until the lava moved.
            draw_delete()
            if modal:
                image = menu_theme.dimmed(image, 150)
                draw = ImageDraw.Draw(image)
                remember(self.modal_cache, key, image.copy(), 3)
            else:
                remember(self.surface_cache, surface_key, (image.copy(), list_state, self.focus), 2)
                hint_and_sign()   # the surface is kept without it
        dialog = self.dialog_shift if modal else 0
        if wide is not None:
            wide = (wide[0] - dialog, 0, wide[2] - dialog, 383)
        if self.choosing:
            if not menu_theme.panel_scaled(image, (48, 44, 464, 338), point, wide):
                box((48, 44, 464, 338), c('#181818'), c('#858585'))
            text('Screenshot folder', 64, 62, 384, gold, 1)
            box(self.PATH, c('#0c0c0c'), cyan if self.focus == 40 else c('#626262'))
            display_path = self.draft.replace('\\', '/')
            raw = glyph(display_path)
            path_x, path_y = crisp(0.7, sx), crisp(0.7, sy)
            offset = max(0, glyph(display_path[:self.caret]).width * path_x - 364)
            start, end = sorted((self.caret, self.anchor))
            if start != end:
                a = max(70, 70 + glyph(display_path[:start]).width * path_x - offset)
                b = min(442, 70 + glyph(display_path[:end]).width * path_x - offset)
                if b > a:
                    box((a, 95, b, 109), c('#385462'), None)
            raw = raw.resize((max(1, round(raw.width * path_x * sx)), max(1, round(raw.height * path_y * sy))),
                             Image.Resampling.NEAREST)
            raw = raw.crop((round(offset * sx), 0, min(raw.width, round((offset + 372) * sx)), raw.height))
            image.paste(raw, point(70, 95), raw)
            if self.focus == 40:
                x = 70 + glyph(display_path[:self.caret]).width * path_x - offset
                draw.line([point(x, 94), point(x, 109)], fill=cyan, width=max(1, round(sx)))
            for index in range(41, 45):
                folder_button(index)
            folder_list()
            text(self.folder_error, 64, 283, 384, c('#ff9b9b'), 0.6)
            for index in (45, 46):
                folder_button(index)
            if dialog_in_place:
                self.kept_dialogs[visible] = dialog_key, image, dialog_lit()
        elif self.deleting:
            if not menu_theme.panel_scaled(image, (80, 121, 432, 270), point, wide):
                box((80, 121, 432, 270), c('#181818'), c('#858585'))
            text('Delete this screenshot?', 100, 142, 312, gold, 1)
            target = self.delete_target or self.entry
            text(target.path.name.replace('_', ' ') if target is not None else 'Unavailable', 100, 174, 312)
            text('This cannot be undone.', 100, 197, 312, muted)
            for index in (60, 61):
                confirm_button(index)
            if dialog_in_place:
                self.kept_dialogs[visible] = dialog_key, image, dialog_lit()
        draw_held_image()
        if visible:
            self.held_rect = held[0] if held else None
            self.list_drawn = list_state if list_state is not None else object()
            self.modal_drawn = key if modal else None
        return keep()
