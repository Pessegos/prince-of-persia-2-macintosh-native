"""Tk window controls and modal input for the scene host."""

import functools
import math
from pathlib import Path
import sys
import time
import tkinter as tk
from types import SimpleNamespace
from typing import NamedTuple

import numpy
from PIL import Image, ImageChops, ImageTk

from pop2 import menu_theme
from pop2.audio import (DOS_MUSIC_SOURCES, DOS_MT32_MUSIC, DOS_SPEAKER_MUSIC, MUSIC_SOURCES,
                        VOLUME_KINDS, VOLUME_LEVELS)
from pop2.app_window import create_root
from pop2.desktop_files import file_filter
from pop2.display_filters import DisplayRenderer, TUBES, screen_filter
from pop2.frame_motion_view import FrameMotionView, native_axes, scaled_axes
from pop2.game_menu import GameMenu
from pop2.input_routing import InputRouting, physical_keysym
from pop2.game_ui import (DevelopmentMenu, VISIBLE_SIZE, VISIBLE_VIEWPORT, fit_viewport,
                          viewport_point, fit_menu_viewport, menu_viewport_point)
from pop2.preferences import DEFAULT_DISCORD_PRESENCE, DISPLAY_FILTERS, load_preferences, remember
from pop2.screenshots import PendingPNG, ScreenshotSettings, save_screenshot
from pop2.slang import installation as shader_installation
from pop2.tk_photo import put_pixels
from pop2.tk_pointer import refresh_pointer


MODIFIER_KEYS = {'shift': ('Shift_L', 'Shift_R'), 'ctrl': ('Control_L', 'Control_R')}
PAUSE_GAMEPLAY_KEYS = frozenset({
    "Left", "Right", "Up", "Down", "Shift_L", "Shift_R", "Control_L", "Control_R",
})
RESUME_COMMAND_KEYS = frozenset({
    'Control_L', 'Control_R', 'Alt_L', 'Alt_R', 'Meta_L', 'Meta_R',
    'Super_L', 'Super_R', 'Win_L', 'Win_R',
})
EXTERNAL_CAPTURE_KEYS = frozenset({'F9', 'F10'})
# The page each Alt shortcut opens. Pressed again while its page is on show, the
# shortcut closes the menu, as F1, F2 and F3 close theirs.
SHORTCUT_PAGES = {'confirm_new': 'confirm', 'save': 'saves', 'open': 'saves', 'options': 'options',
                  'controls': 'controls', 'cutscenes': 'cutscenes', 'hall': 'hall', 'about': 'about'}


def game_display(scene, *, background=False):
    """Only the game uses integer scaling under separately laid out pages."""
    menu = getattr(scene, 'game_menu', None)
    if not background and getattr(menu, 'preview_filter', ''):
        profile, integer = menu.preview_filter, menu.preview_integer
    else:
        profile = getattr(scene, 'display_filter', 'original')
        integer = getattr(scene, 'integer_scaling', False)
        active = getattr(getattr(scene, 'shaders', None), 'active', None)
        if active:
            profile = active.key
    if not profile.startswith('slang:') and getattr(getattr(scene, 'display_renderer', None), 'unavailable', False):
        profile = 'original'
    if not background and (getattr(scene, 'dev_menu', None) is not None
            or (getattr(menu, 'page', None) in ('screenshots', 'saves', 'cutscenes')
                and getattr(scene, 'cutscene_replay', None) is None)):
        integer = False
    return profile, integer


def display_frame(scene, source, size, profile, *, dib=False):
    preview = getattr(getattr(scene, 'game_menu', None), 'preview_filter', '')
    if preview and source.size == VISIBLE_SIZE:
        # Compare the same complete game raster, including the pixels behind
        # the controls. A different beam or curvature must not move or tint
        # the controls, or spread their light into the picture above.
        underlay = scene.kept_menu_underlay()
        if underlay is None:
            underlay = scene.screenshot_viewport
        frame = render_filter(scene, underlay.crop(VISIBLE_VIEWPORT), size, profile, dib=dib)
        top = round(GameMenu.PREVIEW_TOP * size[1] / VISIBLE_SIZE[1])
        if top >= size[1]:
            return frame
        bar = source.crop((0, GameMenu.PREVIEW_TOP, *VISIBLE_SIZE))
        bar = bar.resize((size[0], size[1] - top), Image.Resampling.NEAREST)
        if dib:
            from pop2.bitmap_presenter import DibFrame
            if isinstance(frame, DibFrame):
                # Bottom-up rows, including padding. Never overwrite bytes
                # borrowed from the worker or depend on a second draw.
                stride = (size[0] * 3 + 3) & ~3
                rows = bar.convert('RGB').tobytes('raw', 'BGR', stride, -1)
                return DibFrame(size, rows + memoryview(frame.pixels)[len(rows):])
        frame.paste(bar, (0, top))
        return frame
    return render_filter(scene, source, size, profile, dib=dib)


def render_filter(scene, source, size, profile, *, dib=False):
    if profile.startswith('slang:'):
        # A preset operates on the composed native raster. It cannot safely
        # process a wide map, a replay inset or an independently scaled mask.
        if source.size != VISIBLE_SIZE:
            return source.resize(size, Image.Resampling.NEAREST)
        frame = scene.shaders.render(source, size, profile, dib=dib)
        if frame is None:
            active = scene.shaders.active
            fallback = active.key if active else scene.display_filter
            return render_filter(scene, source, size, fallback, dib=dib)
        return frame
    if profile == 'original':
        return source.resize(size, Image.Resampling.NEAREST)
    if getattr(scene, 'display_renderer', None) is None:
        scene.display_renderer = DisplayRenderer()
    return scene.display_renderer.render(source, size, profile, dib=dib)


def page_renderer(scene, profile):
    if profile.startswith('slang:'):
        return scene.shaders
    if getattr(scene, 'display_renderer', None) is None:
        scene.display_renderer = DisplayRenderer()
    return scene.display_renderer


def display_page(scene, image, origin=(0, 0), height=None):
    """Apply the screen pattern once, after drawing a full-resolution UI."""
    profile, _ = game_display(scene, background=True)
    if not screen_filter(profile) and not image.info.get('filter_coverage'):
        return image
    return page_renderer(scene, profile).interface(image, profile, origin, height or image.height)


def display_tools(scene, overlay, background, profile):
    """F3 uses the native raster, with its own scale over the paused game."""
    layer = display_frame(scene, overlay, background.size, profile)
    return composite_tools(overlay, layer, background, profile)


def composite_tools(overlay, layer, background, profile):
    if profile != 'original':
        layer.putalpha(overlay.getchannel('A').resize(background.size, Image.Resampling.NEAREST))
    return Image.alpha_composite(background, layer)


@functools.lru_cache(maxsize=8)
def nearest_axes(source_size, size):
    """For each column and row of a picture of ``source_size`` enlarged to ``size``
    (Image.resize, NEAREST), the source column and row it shows. Enlarging only a part
    with a source box rounds differently, but these give the whole enlargement's pixels."""
    def axis(count, length):
        ramp = Image.frombytes('I', (count, 1), numpy.arange(count, dtype='<i4').tobytes())
        return numpy.asarray(ramp.resize((length, 1), Image.Resampling.NEAREST)).reshape(-1)

    return axis(source_size[0], size[0]), axis(source_size[1], size[1])


def nearest_box(columns, rows, left, top, right, bottom):
    """The output pixels covered by a native rectangle, including fractional scales."""
    left, right = (int(edge) for edge in numpy.searchsorted(columns, (left, right)))
    top, bottom = (int(edge) for edge in numpy.searchsorted(rows, (top, bottom)))
    return left, top, right, bottom


def shader_menu_frame(scene, profile):
    """Keep glints and moving faces attached to a curved native menu."""
    if profile.startswith('slang:') and (getattr(scene, 'game_menu', None) is not None
            or getattr(scene, 'dev_menu', None) is not None and not scene.dev_menu.map_enabled):
        return getattr(scene, 'menu_frame', None)


def bitmap_filter_menu(scene, profile, size):
    """Can a built-in filter present this menu just like a game frame?"""
    menu = getattr(scene, 'game_menu', None)
    if menu is None or getattr(menu, 'preview_filter', ''):
        return False
    # Original and whole-pixel Sharp can patch just the changed buttons.
    if profile not in TUBES and profile != 'sharp':
        return False
    if profile == 'sharp' and size[0] % VISIBLE_SIZE[0] == size[1] % VISIBLE_SIZE[1] == 0:
        return False
    # Animated frames use separate Tk items over the page with these filters.
    drawn = getattr(scene, 'menu_frame', None)
    return drawn is None or menu_theme.frame_motion(*drawn[:2]) is None


def viewport_source(viewport, visible, *, animated=None):
    source = viewport.crop(visible)
    fade = source.info.get('replay_preview_fade')
    if fade is not None:
        # Scale the film under the inset once with the rest of the picture.
        # The full-resolution preview will blend over it at display size.
        source.paste(fade[1], source.info['replay_preview'][0])
    if animated is not None:
        name, size, whole, limit = animated
        motion = menu_theme.frame_motion(name, size)
        if motion is None:
            return source
        for part in motion.parts():
            if part is None:
                continue
            dx, dy, image = part
            x, y = whole[0] + dx, whole[1] + dy
            left, top = max(x, limit[0], visible[0]), max(y, limit[1], visible[1])
            right = min(x + image.width, limit[2] + 1, visible[2])
            bottom = min(y + image.height, limit[3] + 1, visible[3])
            if left < right and top < bottom:
                source.alpha_composite(image, (left - visible[0], top - visible[1]),
                                       (left - x, top - y, right - x, bottom - y))
    return source


def replay_patch(scene, source, size, previous=None, *, second=False, frame=None):
    """Fit the recorded room directly inside the scaled border. Keep only the
    displayed patch at window resolution while the replay plays underneath."""
    key = 'replay_preview_end' if second else 'replay_preview'
    detail = source.info.get(key)
    if detail is None:
        return None
    old = previous.source.info.get(key) if previous is not None else None
    fade = source.info.get(key + '_fade')
    if fade or (old and key + '_fade' in previous.source.info):
        old = None  # The same thumbnail can now cover a different film frame.
    cached = (previous.end_preview if second else previous.preview) if old else None
    if detail == old:
        return cached
    box, picture = detail
    columns, rows = nearest_axes(source.size, size)
    x, y, right, bottom = nearest_box(columns, rows, *box)
    if right <= x or bottom <= y:
        return None
    target = right - x, bottom - y
    # A slow read can leave the same picture following the pointer for several
    # frames. Only a CRT pattern depends on its position within the window.
    if (old and old[1] is picture and cached is not None
            and not screen_filter(previous.profile) and cached[0].size == target):
        return cached[0], x, y
    patch = display_page(scene, picture.fit(target), (x, y), size[1])
    if fade:
        opacity, under = fade
        if frame is None:
            # Original with partial photo updates has no full-sized frame.
            # Match the whole window's nearest neighbours at fractional zoom.
            base = numpy.asarray(under).take(rows[y:bottom] - box[1], 0).take(columns[x:right] - box[0], 1)
            background = Image.fromarray(base)
        else:
            background = frame.crop((x, y, right, bottom))
        patch = Image.blend(background.convert('RGB'), patch.convert('RGB'), opacity)
    return patch, x, y


def paste_replay_previews(scene, source, frame):
    preview = replay_patch(scene, source, frame.size, frame=frame)
    end = replay_patch(scene, source, frame.size, second=True)
    for patch in (preview, end):
        if patch is not None:
            frame.paste(patch[0], patch[1:])
    return preview, end


def packed_pixels(image):
    """An RGBA picture's pixels as one 32-bit number each, by rows and columns: compared
    and gathered several times faster than their four channels."""
    return numpy.asarray(image).view(numpy.uint32)[..., 0]


def nearest_patch(pixels, columns, rows, left, top, right, bottom):
    """Gather just this output rectangle with the whole frame's nearest neighbours."""
    # Columns first, so that the second take copies whole rows.
    xs, ys = columns[left:right], rows[top:bottom]
    part = pixels[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]
    part = part.take(xs - xs[0], 1).take(ys - ys[0], 0)
    return part.view(numpy.uint8).reshape(*part.shape, 4)


def changed_bands(before, after, gap=8):
    """The boxes (left, top, right, bottom) around what changed between two pictures of
    the same size (arrays, packed or by channel), one for each band of rows that changed,
    bands closer than ``gap`` rows joined: an option the pointer left and the one it
    reached, far apart, are two small boxes rather than one over everything between them."""
    changed = before != after
    if changed.ndim == 3:
        changed = changed.any(axis=2)
    return mask_bands(changed, gap)


def mask_bands(changed, gap=8):
    """changed_bands for a mask of the pixels that changed."""
    rows = numpy.flatnonzero(changed.any(axis=1))
    if not rows.size:
        return []
    breaks = numpy.flatnonzero(numpy.diff(rows) > gap)
    bands = []
    for first, last in zip(numpy.concatenate(([rows[0]], rows[breaks + 1])), numpy.concatenate((rows[breaks], [rows[-1]]))):
        columns = numpy.flatnonzero(changed[first:last + 1].any(axis=0))
        bands.append((int(columns[0]), int(first), int(columns[-1]) + 1, int(last) + 1))
    return bands


def changed_boxes(before, after, gap=8, *, restore=None):
    """changed_bands, each band cut where more than ``gap`` columns change nothing, each piece
    fitted to its own rows: what changes at once far apart in the same rows (the Controls
    page's pad held: a stick on the left, a lit label on the right) is then a few small boxes
    rather than one across the page, which took most of a step at 3440x1440."""
    changed = before != after
    if changed.ndim == 3:
        changed = changed.any(axis=2)
    if restore is not None:
        left, top, right, bottom = restore
        changed[top:bottom, left:right] = True
    boxes = []
    for left, top, right, bottom in mask_bands(changed, gap):
        band = changed[top:bottom, left:right]
        columns = numpy.flatnonzero(band.any(axis=0))
        breaks = numpy.flatnonzero(numpy.diff(columns) > gap)
        for first, last in zip(numpy.concatenate(([columns[0]], columns[breaks + 1])),
                               numpy.concatenate((columns[breaks], [columns[-1]]))):
            rows = numpy.flatnonzero(band[:, first:last + 1].any(axis=1))
            boxes.append((left + int(first), top + int(rows[0]), left + int(last) + 1, top + int(rows[-1]) + 1))
    return boxes


def outside_box(boxes, cover):
    """Keep the parts of each update that are visible around an opaque picture."""
    x0, y0, x1, y1 = cover
    for left, top, right, bottom in boxes:
        first, last = max(top, y0), min(bottom, y1)
        if first >= last or left >= x1 or right <= x0:
            yield left, top, right, bottom
            continue
        if top < first:
            yield left, top, right, first
        if bottom > last:
            yield left, last, right, bottom
        if left < x0:
            yield left, first, x0, last
        if right > x1:
            yield x1, first, right, last


def changed_parts(before, after, gap=8):
    """Boxes (left, top, right, bottom) that hold every pixel that differs between two
    pictures of the same size (packed arrays): the bands of changed_bands, each cut into
    its two sides, ``gap`` columns wide, and the bands of rows that change between them.
    An outline that changed colour, as around a save or a picture the focus left or
    reached, is then its four sides rather than all it encloses: at 3440x1440 about a
    fifteenth of the pixels."""
    changed = before != after
    parts = []
    for left, top, right, bottom in mask_bands(changed, gap):
        band = changed[top:bottom, left:right]
        width = right - left
        if width <= 4 * gap or bottom - top <= 4 * gap:
            parts.append((left, top, right, bottom))
            continue
        cut = []
        for start in (0, width - gap):
            side = band[:, start:start + gap]
            rows, columns = numpy.flatnonzero(side.any(axis=1)), numpy.flatnonzero(side.any(axis=0))
            if rows.size:
                cut.append((left + start + int(columns[0]), top + int(rows[0]),
                            left + start + int(columns[-1]) + 1, top + int(rows[-1]) + 1))
        cut += [(left + gap + first, top + upper, left + gap + last, top + lower)
                for first, upper, last, lower in mask_bands(band[:, gap:width - gap], gap)]
        # Pieces that cover most of the band anyway cost more calls than pixels saved.
        area = sum((part[2] - part[0]) * (part[3] - part[1]) for part in cut)
        parts += cut if area * 3 < width * (bottom - top) * 2 else [(left, top, right, bottom)]
    return parts


def page_damage(redrawn, frame):
    """The boxes of ``frame`` (pixels) that differ from what the window showed in the parts
    a page drawn in place over the one shown says it drew again: (box, its pixels before,
    or None to send all of it)."""
    boxes = []
    for box, before in redrawn:
        if before is None:
            boxes.append(box)
            continue
        boxes += [(left + box[0], top + box[1], right + box[0], bottom + box[1]) for left, top, right, bottom
                  in changed_parts(packed_pixels(before), packed_pixels(frame.crop(box)))]
    return boxes


def photo_holder(master, photo):
    """A label never placed, so never shown, that keeps the pixels Tk prepared to show
    ``photo`` while no item shows it: Tk lets them go at its next idle moment otherwise,
    and showing the photo again then prepared all of them again (about 30 ms at 3440x1440).
    Destroy it once the photo is shown again or no longer needed."""
    return tk.Label(master, image=photo)


class NativePageShown(NamedTuple):
    photo: object
    source: Image.Image
    size: tuple[int, int]
    profile: str
    pixels: numpy.ndarray | None = None
    background: Image.Image | None = None
    preview: tuple[Image.Image, int, int] | None = None
    end_preview: tuple[Image.Image, int, int] | None = None


class SavePageShown(NamedTuple):
    """What a photo kept (spare_photos) shows of a saves page: the picture ``frame`` that
    ``browser`` drew for ``menu`` in place, with what present_viewport remembers of it
    (``state``, ``listing``). Kept by F1's warm-up, and by a saves page left for F1."""
    photo: object
    menu: object
    browser: object
    frame: object
    state: tuple
    listing: tuple


def same_save_page(kept, browser):
    """Whether the browser ``kept`` shows the page that ``browser``, just made, would: the
    same saves (the same ones read), the same game to save and the same state. The game
    to save is compared but for the moment it was captured (created_at, to the second),
    which the page does not show: saving captures it again."""
    def game(slot):
        return {key: value for key, value in slot.document.items() if key != 'created_at'}

    return (len(kept.slots) == len(browser.slots) and all(a is b for a, b in zip(kept.slots, browser.slots))
            and kept == browser and (browser.current is None or game(kept.current) == game(browser.current)))


def put_patch(photo, image, x, y):
    """Write an opaque ``image`` (a picture, or an array of rows of RGB or RGBA bytes, alpha
    ignored) into the Tk ``photo`` at (x, y), by Tk's own function (pop2.tk_photo): about
    five times faster than the data below, at least twice as fast as the copy. Without it,
    copied from another photo, a part makes Tk look over the alpha of all of ``photo``
    (about 2 ms at 3440x1440); given as data with no alpha it spares that, but Tk reads
    such data about twice as slowly, so only the smaller patches go as data."""
    if put_pixels(photo, image, x, y):
        return
    if isinstance(image, numpy.ndarray):
        image = Image.fromarray(image)
    rgb = image if image.mode == 'RGB' else image.convert('RGB')
    if rgb.width * rgb.height * 20 < photo.width() * photo.height():
        photo.tk.call(str(photo), 'put', b'P6 %d %d 255 ' % rgb.size + rgb.tobytes(), '-format', 'ppm',
                      '-to', x, y)
    else:
        patch = ImageTk.PhotoImage(rgb)
        photo.tk.call(str(photo), 'copy', str(patch), '-to', x, y, '-compositingrule', 'set')


def window_is_foreground(root):
    """Native menu/capture activation can clear Tk focus without leaving us."""
    if sys.platform != 'win32':
        return False
    try:
        handle = root.winfo_id()
        if not isinstance(handle, int):
            return False
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32
        user32.GetForegroundWindow.restype = wintypes.HWND
        user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
        user32.GetAncestor.restype = wintypes.HWND
        return user32.GetAncestor(handle, 2) == user32.GetForegroundWindow()
    except (tk.TclError, OSError):
        return False


SHIFT_KEYS = (('Shift_L', 0xA0), ('Shift_R', 0xA1))   # VK_LSHIFT, VK_RSHIFT


def shifts_down(now=False):
    """The Shift keys down ('Shift_L', 'Shift_R') as Windows has them with the key event
    being handled, or with ``now`` as the keyboard has them this instant; None where they
    cannot be read."""
    if sys.platform != 'win32':
        return None
    try:
        import ctypes

        user32 = ctypes.windll.user32
        state = user32.GetAsyncKeyState if now else user32.GetKeyState
        state.restype = ctypes.c_short
        return frozenset(side for side, code in SHIFT_KEYS if state(code) & 0x8000)
    except (AttributeError, OSError):
        return None


def altgr_follows(time):
    """True when the next key message waiting for the window is the right Alt pressed at
    ``time``: the left Ctrl being handled was then sent by Windows for AltGr, the right Alt
    of many layouts, which reaches a window as a left Ctrl and the right Alt with one time.
    (Tk handles one message at a time, so the right Alt still waits in the queue; the
    event's time is its message's.)"""
    if sys.platform != 'win32' or not isinstance(time, int):
        return False
    try:
        import ctypes
        from ctypes import wintypes

        peek = ctypes.windll.user32.PeekMessageW
        peek.argtypes = (ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT,
                         wintypes.UINT)
        peek.restype = wintypes.BOOL
        message = wintypes.MSG()
        if not peek(ctypes.byref(message), None, 0x100, 0x109, 0):   # key messages, PM_NOREMOVE
            return False
    except (AttributeError, OSError):
        return False
    return (message.message in (0x100, 0x104) and message.wParam == 0x12   # WM_(SYS)KEYDOWN, VK_MENU
            and bool(message.lParam & (1 << 24))                            # the right one
            and message.time & 0xFFFFFFFF == time & 0xFFFFFFFF)


def alt_pressed(event, held_keys=()):
    # Tk's Mod1 (0x8) is Num Lock on Windows, but Alt on X11.
    mask = (0x10 | 0x20000) if sys.platform == "win32" else (0x8 | 0x20000)
    return bool(event.state & mask or {"Alt_L", "Alt_R"}.intersection(held_keys))


def centered_window_geometry(root, width, height, *, from_launcher=False):
    """The first windowed position, whether shown now or after fullscreen."""
    if from_launcher or sys.platform in ('linux', 'darwin'):
        from pop2.launcher.display import work_area

        # Direct startup must also leave room for the desktop and title bar
        # on small screens. Preserve the usual centered position when it fits.
        fitted, geometry = work_area(root).fit(width, height)
        if from_launcher or fitted != (width, height):
            if fitted[0] < VISIBLE_SIZE[0] or fitted[1] < VISIBLE_SIZE[1]:
                root.minsize(*fitted)
            return geometry
    x = max(0, (root.winfo_screenwidth() - width) // 2)
    y = max(0, (root.winfo_screenheight() - height) // 2)
    return f"{width}x{height}+{x}+{y}"


def is_resume_key(event, held_keys=()):
    command_keys = RESUME_COMMAND_KEYS
    if (alt_pressed(event, held_keys) or event.state & (0x4 | 0x40)
            or command_keys.intersection(held_keys)):
        return False
    key = event.keysym
    if (key in command_keys or key in {
            "Shift_L", "Shift_R", "Caps_Lock", "Num_Lock", "Scroll_Lock",
            "Pause", "Print", "Sys_Req", "Menu", "Insert", "Delete",
            "Home", "End", "Prior", "Next", "KP_Insert", "KP_Delete",
            "KP_Home", "KP_End", "KP_Prior", "KP_Next", "??", "NoSymbol",
            "VoidSymbol"}
            or key.startswith("XF86") or key.startswith("F") and key[1:].isdigit()):
        return False
    # Windows multimedia events need not carry a reliable Tk keysym/character.
    code = getattr(event, "keycode", None)
    if sys.platform == "win32" and isinstance(code, int) and (
            code in {0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E}
            or 0xA6 <= code <= 0xB7):
        return False
    char = getattr(event, "char", "")
    return (bool(char) and char.isprintable() or len(key) == 1 and key.isprintable()
            or key in {"space", "Return", "Tab", "BackSpace",
                       "Left", "Right", "Up", "Down",
                       "KP_Enter", "KP_Space", "KP_Tab", "KP_Add", "KP_Subtract",
                       "KP_Multiply", "KP_Divide", "KP_Decimal", "KP_Equal"}
            or key.startswith("KP_") and key[3:].isdigit())


class WindowControls(InputRouting):
    """Window callbacks shared by the rooftop scene and animation preview."""

    career = None
    pending_png = None
    png_after_id = None
    video_toast_job = None

    def create_window(self, title, scale=2, root=None):
        from pop2.video_jobs import Exports

        self.video_exports = Exports()
        self.video_timer = None
        self.screenshot_settings = ScreenshotSettings.load()
        self.screenshot_viewport = None
        self.screenshot_toast = None
        self.screenshot_toast_after_id = None
        self.audio_notice_text = None
        self.audio_notice_after_id = None
        self.ghost_after_id = None
        self.screenshot_dialog_active = False
        # The Sound page's DOS music: what it can prepare, a preparation under
        # way, and the line beside the Playback heading (GameMenu.soundtrack_status).
        self.dos_music_offers = None
        self.dos_music_update_offers = None
        self.dos_preparation = None
        self.dos_follow_id = None
        self.soundtrack_status = ()
        audio = getattr(self, "audio", None)
        self.sound_enabled = audio.sound_enabled if audio is not None else True
        self.music_enabled = audio.music_enabled if audio is not None else True
        self.root = create_root() if root is None else root
        self._root_bindings = []
        self._original_bindtags = self.root.bindtags()
        self._existing_timers = self._pending_timers()
        self.root.title(title)
        if not all(self.root.resizable()):
            self.root.resizable(True, True)
        self.root.minsize(*VISIBLE_SIZE)
        self.canvas = tk.Canvas(
            self.root,
            width=VISIBLE_SIZE[0] * scale,
            height=VISIBLE_SIZE[1] * scale,
            highlightthickness=0,
            bg="#000000",
        )
        self.canvas.pack(fill="both", expand=True)
        self.bitmap_presenter = None
        self.shader_installation = shader_installation()
        if self.shader_installation:
            from pop2.slang.session import prepare_display
            prepare_display(self)
        self.canvas.bind("<Configure>", self.resize_viewport)
        self.canvas.bind("<Expose>", self.expose_viewport)
        self.canvas.bind("<Button-1>", self.dev_click)
        self.canvas.bind("<Double-Button-1>", self.dev_double_click)
        self.canvas.bind("<Button-2>", self.dev_click)
        self.canvas.bind("<Button-3>", self.dev_click)
        self.canvas.bind("<ButtonRelease-1>", self.dev_release)
        self.canvas.bind("<Motion>", self.dev_hover)
        self.canvas.bind("<B1-Motion>", self.dev_hover)
        self.canvas.bind("<Leave>", self.dev_pointer_leave)
        self.canvas.bind("<MouseWheel>", self.dev_scroll)
        self.canvas.bind("<Button-4>", self.dev_scroll)
        self.canvas.bind("<Button-5>", self.dev_scroll)
        # Menu input runs before gameplay bindings, without a second window.
        for widget in (self.root, self.canvas):
            widget.bindtags(("DevelopmentInput", *widget.bindtags()))
        self._input_bindings = {
            key: self.root.bind_class("DevelopmentInput", key, callback)
            for key, callback in (("<KeyPress>", self.dev_key_press),
                                  ("<KeyRelease>", self.dev_key_release))
        }
        self.image_ref = None
        self.copy_pointer_held = False
        self.status = tk.StringVar(value="Window escape")
        self.status_label = tk.Label(
            self.root, textvariable=self.status, anchor="w", padx=6
        )
        self.debug_status = False

        for keysym in ("Left", "Right", "Up", "Down", "Shift_L", "Shift_R",
                       "Control_L", "Control_R"):
            for pressed, kind in ((True, "KeyPress"), (False, "KeyRelease")):
                self._bind_game(f"<{kind}-{keysym}>", lambda event, key=keysym, down=pressed:
                               self.run_key_binding(key, down, event))
        self.focus_pause_after_id = None
        self._bind_game("<FocusOut>", self.focus_out)
        self._bind_game("<Destroy>", self.cancel_focus_pause)
        self._bind_game("<Destroy>", self.stop_route_viewer, add="+")
        self._bind_game("<Destroy>", self.cancel_audio_notice, add="+")
        self._bind_game("<Destroy>", self.cancel_toast, add="+")
        self._bind_game("<Destroy>", self.cancel_ghost_poll, add="+")
        self._bind_game("<Destroy>", self.destroy_screenshot_gallery, add="+")
        if hasattr(self, 'destroy_cutscene_viewer'):
            self._bind_game("<Destroy>", self.destroy_cutscene_viewer, add="+")
        self._bind_game("<Destroy>", self.close_bitmap_presenter, add="+")
        self._bind_game("<Destroy>", self.cancel_dos_preparation, add="+")
        self._bind_game("<Destroy>", self.stop_video_exports, add="+")
        self._bind_game("<KeyPress-Escape>", lambda event: self.run_key_binding("Escape", True, event))
        self._bind_game("<KeyRelease-Escape>", lambda event: self.run_key_binding("Escape", False, event))
        self._bind_game("<Alt-Return>", self.toggle_fullscreen)
        self._bind_game("<F2>", self.toggle_screenshot_menu)
        self._bind_game("<F3>", self.open_dev_mode)
        from pop2.window_aspect import constrain_window
        self.window_aspect = constrain_window(
            self.root, self.canvas, self.window_aspect_locked)

    def _bind_game(self, sequence, callback, add=None):
        token = self.root.bind(sequence, callback, add)
        if hasattr(self, '_root_bindings'):
            self._root_bindings.append((sequence, token, callback if sequence == '<Destroy>' else None))

    def _pending_timers(self):
        return set(self.root.tk.splitlist(self.root.tk.call('after', 'info')))

    def exit_game(self):
        queue = getattr(self, 'video_exports', None)
        if queue and queue.pending:
            from tkinter import messagebox

            if getattr(self, 'replay_dialog_active', False):
                return
            self.replay_dialog_active = True
            try:
                keep = messagebox.askyesnocancel(
                    'Video export', 'Finish your video exports after leaving the game?',
                    detail='Yes resumes and completes all exports. No cancels them. Cancel returns to the game.',
                    parent=self.root)
            finally:
                self.replay_dialog_active = False
                self.pause_resume_keys.update(self.window_keys_down)
            if keep is None:
                return
            queue.close(keep=keep)
        if getattr(self, 'return_to_launcher', False):
            self.root.quit()
        else:
            self.root.destroy()

    def run_from_launcher(self):
        """Return the borrowed window to the harbour when the game ends."""
        self.return_to_launcher = True
        self.root.protocol('WM_DELETE_WINDOW', self.exit_game)
        command = self.root.protocol('WM_DELETE_WINDOW')
        try:
            self.run()
        finally:
            self.root.protocol('WM_DELETE_WINDOW', '')
            self.root.deletecommand(command)
            self._detach_game()

    def _detach_game(self):
        root = self.root
        # Run the game's own teardown hooks without destroying the top level
        # or delivering a synthetic Destroy event to the rest of Tk.
        closing = SimpleNamespace(widget=root)
        for sequence, token, teardown in self._root_bindings:
            root.unbind(sequence, token)
            if teardown is not None:
                teardown(closing)
        self._root_bindings.clear()
        root.bindtags(self._original_bindtags)
        for sequence, token in self._input_bindings.items():
            root.unbind_class('DevelopmentInput', sequence)
            root.deletecommand(token)
        if self.window_aspect is not None:
            self.window_aspect.close()
        # Pending animation, polling and menu callbacks belong to this
        # session. Leave timers already present at handoff alone.
        for timer in self._pending_timers() - self._existing_timers:
            root.after_cancel(timer)
        root.configure(cursor='', bg='black')
        self.canvas.destroy()
        self.status_label.destroy()
        root.aspect('', '', '', '')
        root.minsize(1, 1)
        if self.fullscreen:
            root.attributes('-fullscreen', False)
        if root.state() == 'zoomed':
            root.state('normal')

    def window_aspect_locked(self):
        gallery = self.active_cutscene_gallery() if hasattr(self, 'active_cutscene_gallery') else None
        return not getattr(self, 'fullscreen', False) and gallery is None

    def focus_out(self, event):
        self.clear_keys(event)
        self.forget_held_keys()
        self.forget_routed_keys()
        self.copy_pointer_held = False
        challenge = getattr(self, "copy_challenge", None)
        if challenge is not None and challenge.focus is not None:
            challenge.focus = None
            self.render()
        if self.focus_pause_after_id is None:
            # Let Tk finish an internal focus transfer before checking its owner.
            self.focus_pause_after_id = self.root.after_idle(self.pause_if_unfocused)

    def pause_if_unfocused(self):
        self.focus_pause_after_id = None
        if (getattr(self, "screenshot_dialog_active", False) or getattr(self, 'replay_dialog_active', False)
                or getattr(getattr(self, 'shaders', None), 'choosing', False)):
            return
        if (getattr(self, "copy_challenge", None) is not None
                and getattr(self, 'cutscene_replay', None) is None
                and getattr(getattr(self, 'game_menu', None), 'page', None) != 'cutscenes'):
            return
        try:
            focused = self.root.focus_get()
        except tk.TclError:
            return
        if focused is None and window_is_foreground(self.root):
            return
        if focused is None or focused.winfo_toplevel() is not self.root:
            menu = getattr(self, 'game_menu', None)
            if menu is not None and menu.page == 'cutscenes':
                menu.cutscene_viewer.drag = None
                menu.cutscene_viewer.dragged = False
                menu.cutscene_viewer.last_clicked = None
            self.release_replay_seek(pause=True)
            if getattr(self, 'cutscene_replay', None) is not None:
                self.pause_cutscene_replay(True)
            if getattr(self, "game_menu", None) is not None:
                self.game_was_paused = True
            if getattr(self, "dev_menu", None) is not None:
                self.dev_was_paused = True
            self.set_paused(True)

    def cancel_focus_pause(self, event):
        if event.widget is self.root and self.focus_pause_after_id is not None:
            self.root.after_cancel(self.focus_pause_after_id)
            self.focus_pause_after_id = None

    def escape_key(self, _event=None):
        if getattr(self, 'pending_save_load', None) is not None:
            return "break"
        if not self.escape_held:
            self.escape_held = True
            if self.game_menu is not None:
                self.play_menu_sound('click')
                self.apply_game_action(self.game_menu.key("Escape"))
            elif self.dev_menu is not None:
                self.play_menu_sound('click')
                self.apply_dev_action(self.dev_menu.key("Escape"))
            else:
                self.set_paused(not self.paused)
        return "break"

    def escape_release(self, _event=None):
        self.escape_held = False
        return "break"

    def gameplay_controls_available(self):
        return (getattr(self, "game_menu", None) is None
                and getattr(self, "dev_menu", None) is None
                and getattr(self, "intro", None) is None
                and getattr(self, "demo", None) is None
                and getattr(self, "copy_challenge", None) is None
                and not getattr(self, "level_complete", False)
                and getattr(getattr(self, "death", None), "counter", -1) < 0)

    def record_paused_key(self, event, pressed):
        if event.keysym in ("Left", "Right"):
            self.horizontal_key(event, -1 if event.keysym == "Left" else 1, pressed)
        elif event.keysym in PAUSE_GAMEPLAY_KEYS:
            key = event.keysym.lower().split('_')[0]
            key = "ctrl" if key == "control" else key
            if key in MODIFIER_KEYS:
                pressed = not self.window_keys_down.isdisjoint(MODIFIER_KEYS[key])
            self.set_key_state(key, pressed)

    def restore_held_gameplay_controls(self, keys):
        self.pause_resume_keys.difference_update(keys)
        # Restore modifiers before directions so chords reach the normal
        # controller rather than replaying an old buffered command.
        for key in ("Shift_L", "Shift_R", "Control_L", "Control_R", "Up", "Down", "Left", "Right"):
            if key in keys:
                self.record_paused_key(SimpleNamespace(keysym=key), True)

    def set_paused(self, paused, render=True, *, resume_controls=True):
        if self.paused == paused:
            return
        now = time.perf_counter()
        self.paused = paused
        if hasattr(self, 'pause_gate_presentation'):
            self.pause_gate_presentation(paused, now)
        audio = getattr(self, "audio", None)
        if audio is not None:
            audio.pause(paused)
        if not paused and getattr(getattr(self, 'intro', None), 'pending_soundtrack', False):
            self.intro.change_soundtrack()
        if paused:
            if self.career is not None:
                self.career.flush()
            self.cancel_pad_restart()
            self.pause_started_at = now
            if self.animation_after_id is not None:
                self.root.after_cancel(self.animation_after_id)
                self.animation_after_id = None
            # Ordinary pause freezes controls as well as animation. Menus and
            # focus loss still explicitly clear input rather than restoring it.
            if not self.gameplay_controls_available():
                self.clear_keys(None)
            self.pause_resume_keys.update(self.window_keys_down)
        else:
            elapsed = now - self.pause_started_at
            if getattr(self, "intro", None) is not None:
                self.last_intro_at = now
            if getattr(self, "demo", None) is not None:
                self.last_demo_at = now
            if getattr(self, 'copy_challenge', None) is not None:
                self.last_copy_at = now
            if self.combat is not None and self.combat.last_guard_at is not None:
                self.combat.last_guard_at += elapsed
            self.pause_started_at = None
            self.next_animation_at = now
            if resume_controls and self.gameplay_controls_available():
                self.resume_pause_controls()
                self.pause_resume_keys.difference_update(PAUSE_GAMEPLAY_KEYS)
                # Keep the normal Up+direction chord window before the next tick.
                self.next_animation_at += self.current_animation_interval_ms() / 1000
            self.schedule_next_animation()
        if render:
            self.render()

    def toggle_fullscreen(self, _event=None, *, windowed_geometry=None, windowed_state=None):
        if not self.fullscreen:
            self.windowed_geometry = windowed_geometry or self.root.geometry()
            self.windowed_state = windowed_state or self.root.state()
            self.status_label.pack_forget()
            self.present_before_fullscreen()
            self.root.attributes("-fullscreen", True)
            self.fullscreen = True
            self.update_cursor_visibility()
        else:
            self.root.attributes("-fullscreen", False)
            self.fullscreen = False
            self.update_cursor_visibility()
            if self.windowed_state == "normal":
                self.root.geometry(self.windowed_geometry)
            self.root.state(self.windowed_state)
            self.update_status_visibility()
        self.root.after_idle(self.present_viewport)
        remember(fullscreen=self.fullscreen)
        return "break"

    def present_before_fullscreen(self):
        """Draw a still picture (paused, a menu) for the fullscreen window before it grows.

        Until the canvas paints again, Windows shows the grown window's old pixels at its
        top-left corner. The running game is painted again within a few milliseconds (by
        CanvasBitmap), but a still picture was drawn anew at the monitor's size first, tens
        of milliseconds at 3440x1440 (twice when paused), so the small picture was seen in
        the corner. Drawn beforehand, the drawing after the resize finds it done and only
        Tk's painting remains."""
        if (sys.platform != 'win32' or getattr(self, 'native_viewport', None) is None
                or not (getattr(self, 'paused', False) or getattr(self, 'game_menu', None) is not None
                        or getattr(self, 'dev_menu', None) is not None
                        or getattr(self, 'copy_challenge', None) is not None)):
            return
        from pop2.display_refresh import window_monitor_size

        size = window_monitor_size(self.root)
        if size is not None:
            self.present_viewport(canvas_size=size)

    def open_dev_mode(self, _event=None):
        if not self.development_available():
            return "break"
        if _event is not None:
            if self.dev_toggle_held:
                return "break"
            self.dev_toggle_held = True
        if self.dev_menu is not None:
            self.close_dev_mode()
            return "break"
        if self.level_map is None:
            return "break"
        if self.game_menu is not None and self.game_menu.page == "confirm":
            return "break"
        already_paused = self.paused
        level_options = self.development_levels() if self.level_navigation_available() else ()
        if level_options:
            level_index = next((i for i, option in enumerate(level_options)
                                if option[0] == self.game.level.number), 0)
            screens = level_options[level_index][2]
            current = self.screen_label(self.room_id)
            screen_index = screens.index(current) if current in screens else 0
        else:
            entries = self.dev_screens()
            if not entries:
                return "break"
            current = self.screen_label(self.room_id)
            screens = tuple(entries)
            screen_index = screens.index(current) if current in entries else 0
        was_paused = self.game_was_paused if self.game_menu is not None else self.paused
        if hasattr(self, 'cancel_cutscene_gallery_tick'):
            self.cancel_cutscene_gallery_tick()
            self.dispose_cutscene_strip()
        self.dispose_screenshot_gallery()
        self.stop_route_viewer()
        if getattr(self, 'shaders', None):
            self.shaders.leave()
        self.game_menu = None
        self.ui_hover_target = None
        if (self.level_navigation_available() and self.combat is not None
                and not self.combat.player.alive):
            self.remember_development_room()
        self.dev_menu = DevelopmentMenu(
            screens, screen_index, self.peaceful,
            level_available=self.level_navigation_available(),
            level_options=level_options, level_index=level_index if level_options else 0,
            map_provider=self.development_map if level_options else None,
            return_screens=dict(getattr(self, 'development_return_screens', {})),
            current_level=self.game.level.number, current_screen=self.screen_label(self.room_id),
            god_mode=getattr(self, 'god_mode', False),
            room_numbers=getattr(self, 'map_room_numbers', False),
        )
        if self.dev_menu.map_available:
            self.dev_menu.campaign = self.game.campaign
            self.dev_menu.focus = 4
            self.warm_dev_maps((0, 1, -1))
        elif self.attract_stage in ('intro', 'demo', 'credits') and self.last_victory is not None:
            self.dev_menu.campaign = self.last_victory.campaign
        from pop2.menu_warmup import schedule_dev_warmup

        schedule_dev_warmup(self)   # the covers and cards of their Cutscene Viewer
        self.dev_was_paused = was_paused
        self.set_paused(True)
        self.clear_keys(None)
        self.pause_resume_keys.update(self.window_keys_down)
        self.update_cursor_visibility()
        if already_paused:
            self.render()
        return "break"

    def close_dev_mode(self):
        if self.dev_menu is None:
            return
        self.dev_menu = None
        self.ui_hover_target = None
        self.dev_map_frame = None
        self.warm_dev_maps(())
        if getattr(self, 'dev_warmup_after_id', None) is not None:
            from pop2.menu_warmup import cancel_dev_warmup

            cancel_dev_warmup(self)
        self.clear_keys(None)
        self.update_cursor_visibility()
        # Drawn once, below: set_paused drew the game too, then this drew it again (about
        # 30 ms more at 3440x1440 for each closing that resumes the game).
        self.set_paused(self.dev_was_paused, render=False)
        self.pause_resume_keys.update(self.window_keys_down)
        self.render()

    def apply_dev_action(self, action):
        if self.dev_menu is None:
            return
        if action == 'room_numbers':
            self.map_room_numbers = self.dev_menu.room_numbers
            remember(map_room_numbers=self.map_room_numbers)
            action = 'changed'
        if action == "resume":
            self.close_dev_mode()
        elif action == 'cutscenes':
            self.open_cutscene_viewer(developer=True)
        elif action in ('go', 'return_room') and self.level_navigation_available():
            destination = self.dev_menu.return_screen if action == 'return_room' else self.dev_menu.screen
            if destination is None:
                return
            try:
                if self.dev_menu.level_number != self.game.level.number:
                    self.load_level(self.dev_menu.level_number)
                    self.game.campaign.assisted = True
                # Scenes played after a warp still count: the player saw them.
                self.jump_to_screen(destination)
                self.game.campaign.assisted = True
                if self.career is not None:
                    self.career.warped(self)
            except ValueError as exc:
                self.dev_menu.error = str(exc)
                self.render()
                return
            self.close_dev_mode()
        elif action == "peaceful" and self.level_navigation_available():
            self.set_peaceful(self.dev_menu.peaceful)
        elif action == 'god_mode' and self.level_navigation_available():
            self.set_god_mode(self.dev_menu.god_mode)
        else:
            self.update_cursor_visibility()
            if self.dev_menu.map_enabled and getattr(self, 'screenshot_viewport', None) is not None:
                # F3 froze the world: the map page only redraws the menu over it.
                self.redraw_dev_menu()
                if getattr(self, 'dev_maps_warmed', None) != self.dev_menu.level_index:
                    self.warm_dev_maps((1, -1))
            elif action == 'changed':
                self.redraw_menu()
            else:
                self.render()

    def warm_dev_maps(self, offsets):
        """Load the maps the ◀ ▶ buttons lead to while the player looks at this one.

        Read and scale one cached map at a time off Tk. Generating missing
        maps belongs to the launch helper, or the click that needs the map.
        """
        from pop2.development_map import read_map_details
        from pop2.menu_warmup import PREVIEWS

        pending = getattr(self, 'dev_maps_warm_id', None)
        if pending is not None:
            try:
                self.root.after_cancel(pending)
            except tk.TclError:
                pass
        self.dev_maps_warm_id = None
        loading = getattr(self, 'dev_map_loading', None)
        if loading is not None:
            loading.cancel()
            self.dev_map_loading = None
        menu = self.dev_menu
        if menu is None or not offsets or menu.map_provider is None or not menu.level_options:
            self.dev_maps_warmed = None
            return
        self.dev_maps_warmed = menu.level_index
        count = len(menu.level_options)
        numbers = list(dict.fromkeys(menu.level_options[(menu.level_index + offset) % count][0]
                                     for offset in offsets))

        def step():
            self.dev_maps_warm_id = None
            if self.dev_menu is not menu or not numbers:
                return
            try:
                number = numbers[0]
                cache = getattr(self, 'development_maps', {})
                pending = getattr(self, 'dev_map_loading', None)
                if pending is None and number not in cache:
                    width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
                    if width <= 1 or height <= 1:
                        width, height = VISIBLE_SIZE[0] * 2, VISIBLE_SIZE[1] * 2
                    units, frame, _position = self.dev_map_placement(width, height)
                    rect = menu.map_area(units)
                    left, top, right, bottom = menu.projected_rect(rect, frame, units)
                    sizes = (rect[2] - rect[0], rect[3] - rect[1]), (right - left, bottom - top)
                    pending = self.dev_map_loading = PREVIEWS.submit(
                        read_map_details, number, sizes, getattr(self, 'development_preview_fingerprint', None))
                if pending is not None:
                    if not pending.done():
                        self.dev_maps_warm_id = self.root.after(12, step)
                        return
                    self.dev_map_loading = None
                    fingerprint, atlas = pending.result()
                    if getattr(self, 'development_preview_fingerprint', fingerprint) == fingerprint:
                        self.development_preview_fingerprint = fingerprint
                        if atlas is not None:
                            cache.setdefault(number, atlas)  # a click may have loaded it first
                            self.development_maps = cache
                numbers.pop(0)
            except Exception:  # noqa: BLE001 - best effort; the click loads it as before
                return
            if numbers:
                self.dev_maps_warm_id = self.root.after(40, step)

        self.dev_maps_warm_id = self.root.after(40, step)

    def choose_screenshot_folder(self):
        if self.game_menu.screenshot_gallery is None:
            self.install_screenshot_gallery()
        self.game_menu.screenshot_gallery.choose_folder()
        self.pause_resume_keys.update(self.window_keys_down)
        self.redraw_screenshot_gallery()
        self.schedule_screenshot_gallery()

    def install_screenshot_gallery(self):
        from pop2.screenshot_gallery import ScreenshotGallery

        self.dispose_screenshot_gallery()
        gallery = self.game_menu.screenshot_gallery = ScreenshotGallery.from_settings(self.screenshot_settings)
        if getattr(self, 'canvas', None) is not None:
            size, _ = self.screenshot_gallery_placement(gallery, self.canvas.winfo_width(), self.canvas.winfo_height())
            gallery.prepare_preview_size(size)
        self.schedule_screenshot_gallery()

    def dispose_screenshot_gallery(self):
        self.screenshot_scroll_dragging = False
        self.hide_screenshot_held()
        self.hide_screenshot_lava()
        gallery = getattr(getattr(self, 'game_menu', None), 'screenshot_gallery', None)
        if gallery is not None:
            gallery.close()
            try:
                self.set_window_cursor('')
            except tk.TclError:
                pass
            self.game_menu.screenshot_gallery = None
        pending = getattr(self, 'screenshot_gallery_after_id', None)
        if pending is not None:
            try:
                self.root.after_cancel(pending)
            except tk.TclError:
                pass
            self.screenshot_gallery_after_id = None

    def destroy_screenshot_gallery(self, event):
        if event.widget is self.root:
            self.finish_pending_png(closing=True)
            self.dispose_screenshot_gallery()

    def schedule_screenshot_gallery(self):
        menu = getattr(self, 'game_menu', None)
        gallery = getattr(menu, 'screenshot_gallery', None)
        if gallery is None or menu.page != 'screenshots' or getattr(self, 'screenshot_gallery_after_id', None) is not None:
            return
        previous = time.perf_counter()
        def tick():
            nonlocal previous
            self.screenshot_gallery_after_id = None
            if self.game_menu is not menu or menu.page != 'screenshots' or menu.screenshot_gallery is not gallery:
                return
            now = time.perf_counter()
            changed = gallery.poll()
            moving = gallery.animate(now - previous)
            previous = now
            if gallery.burn_cue:
                gallery.burn_cue = False
                self.play_menu_sound('burn')
            if gallery.committed_folder is not None:
                self.screenshot_settings.folder = gallery.committed_folder
                menu.screenshot_folder = str(gallery.committed_folder)
                gallery.committed_folder = None
            if changed or moving:
                self.redraw_screenshot_gallery()
            if gallery.reads.pending or gallery.scrolling or gallery.animation_running or gallery.burn_seconds is not None:
                # Otherwise at the lava's next frame or the burn's (see next_change): ticks of
                # their own caught the burn's steps after 70 or 88 ms, not each after 83.
                wait = None if gallery.scrolling else gallery.next_change()
                if gallery.scrolling:
                    delay = max(1, round(1000 / 120 - (time.perf_counter() - now) * 1000))
                elif gallery.reads.pending and (wait is None or wait > 0.012):
                    delay = 12
                else:
                    delay = max(1, math.ceil((wait - (time.perf_counter() - now)) * 1000))
                self.screenshot_gallery_after_id = self.root.after(delay, tick)
        self.screenshot_gallery_after_id = self.root.after(12, tick)

    def redraw_screenshot_gallery(self):
        if self.game_menu.screenshot_gallery.drag_target is None:
            self.set_window_cursor('')
        # At the game's resolution, drawn over in place: the window draws the page it shows
        # by itself (present_viewport), and a capture with menus draws its own.
        self.native_viewport = self.draw_screenshot_notice(
            self.game_menu.draw(self.screenshot_viewport, self.ui_font, in_place=True))
        self.present_viewport()

    def apply_gallery_action(self, action):
        gallery = self.game_menu.screenshot_gallery
        if action == 'gallery_back':
            self.dispose_screenshot_gallery()
            if self.game_menu.back() == 'close':
                self.close_game_menu()
            else:
                self.render()
            return
        if action == 'gallery_capture':
            self.capture_screenshot(from_gallery=True)
            return
        if action == 'gallery_folder':
            gallery.commit_folder()
        elif action == 'gallery_delete':
            gallery.delete_capture()
        elif action in ('gallery_scale', 'gallery_options'):
            settings = self.screenshot_settings
            previous_scale = settings.scale
            settings.scale = gallery.scale
            settings.include_ui = gallery.include_ui
            settings.include_filter = gallery.include_filter
            try:
                settings.save()
                self.game_menu.screenshot_scale = settings.scale
                gallery.error = ''
            except OSError:
                if action == 'gallery_scale':
                    gallery.scale = settings.scale = previous_scale
                    gallery.error = 'Could not remember PNG size.'
                else:
                    gallery.error = 'PNG options for this session only.'
        self.redraw_screenshot_gallery()
        self.schedule_screenshot_gallery()

    def capture_menu_background(self, scale, profile):
        """The galleries expect the composition buffer's two padding columns.
        Sample the game at PNG resolution before putting the interface over it."""
        size = (512 * scale, 384 * scale)
        if profile == 'original':
            return self.screenshot_viewport.resize(size, Image.Resampling.NEAREST)
        return self.menu_backdrop(self.screenshot_viewport, size, (510 * scale, 384 * scale),
                                  (scale, 0), profile)

    def capture_screenshot(self, *, include_ui=False, from_gallery=False, defer=False):
        menu = self.game_menu if self.game_menu is not None and self.game_menu.page == "screenshots" else None
        # F8 and Shift+F8 are fixed presets, even with F2 open. Only the
        # gallery's Capture PNG button uses the two independent checkboxes.
        include_filter = include_ui
        if from_gallery:
            include_ui = menu.screenshot_gallery.include_ui
            include_filter = menu.screenshot_gallery.include_filter
        profile = game_display(self)[0] if include_filter else 'original'
        framed_ui = False
        try:
            viewport = getattr(self, "native_viewport" if include_ui else "screenshot_viewport", None)
            if viewport is None:
                raise ValueError("No game frame is available yet")
            if include_ui and self.game_menu is not None and self.game_menu.page == 'saves':
                scale = self.screenshot_settings.scale
                source = self.capture_menu_background(scale, profile)
                viewport = self.draw_screenshot_notice(self.game_menu.save_browser.draw(
                    source, self.ui_font, background_key=self.menu_picture_key()))
                viewport = display_page(self, viewport, (-scale, 0))
            elif (include_ui and self.game_menu is not None and self.game_menu.page == 'cutscenes'
                    and getattr(self, 'cutscene_replay', None) is None):
                scale = self.screenshot_settings.scale
                size, _ = fit_menu_viewport(self.canvas.winfo_width(), self.canvas.winfo_height())
                size = round(size[0] * 384 * scale / size[1]), 384 * scale
                viewport = self.cutscene_gallery_frame(size, capture=True)
                framed_ui = True
            elif include_ui and menu is not None and menu.screenshot_gallery is not None:
                scale = self.screenshot_settings.scale
                source = self.capture_menu_background(scale, profile)
                viewport = self.draw_screenshot_notice(menu.screenshot_gallery.draw(source, self.ui_font))
                if include_filter:
                    viewport = display_page(self, viewport, (-scale, 0))
            elif include_ui and self.dev_menu is not None and self.dev_menu.preview_enabled:
                # The map page as the window shows it: a wide window's page is as wide (map_width).
                scale = self.screenshot_settings.scale
                width = self.dev_menu.map_width
                source = viewport.resize(((width + 2) * scale, 384 * scale), Image.Resampling.NEAREST)
                visible = source.crop((scale, 0, (width + 1) * scale, 384 * scale))
                viewport = display_page(self, self.dev_menu.present_map(visible, self.ui_font))
                framed_ui = True
            elif include_ui and self.dev_menu is not None and getattr(self, 'dev_layered', False):
                scale = self.screenshot_settings.scale
                size = (510 * scale, 384 * scale)
                background = display_frame(self, self.screenshot_viewport.crop(VISIBLE_VIEWPORT), size, profile)
                viewport = display_tools(self, viewport.crop(VISIBLE_VIEWPORT), background, profile)
                framed_ui = True
            elif profile != 'original' or (include_ui and 'replay_preview' in viewport.info):
                # F8 keeps the clean pixels. Shift+F8 samples the effect at the
                # requested PNG resolution, independent of the window and bars.
                size = tuple(v * self.screenshot_settings.scale for v in VISIBLE_SIZE)
                source = viewport_source(viewport, VISIBLE_VIEWPORT,
                                         animated=shader_menu_frame(self, profile) if include_ui else None)
                viewport = display_frame(self, source, size, profile)
                paste_replay_previews(self, source, viewport)
                framed_ui = True
            # Keep at most one frame outstanding, even if F8 immediately
            # follows Shift+F8. Same-second names stay in capture order.
            if self.pending_png is not None:
                self.finish_pending_png()
            if defer and framed_ui:
                self.pending_png = PendingPNG(viewport, self.screenshot_settings)
                self.png_after_id = self.root.after(16, self.poll_pending_png)
                return None
            path = (save_screenshot(viewport, self.screenshot_settings, framed_ui=True) if framed_ui
                    else save_screenshot(viewport, self.screenshot_settings))
        except (OSError, ValueError) as exc:
            self.screenshot_result(menu, error=exc)
            return None
        self.screenshot_result(menu, path=path)
        return path

    def poll_pending_png(self):
        self.png_after_id = None
        if self.pending_png.ready():
            self.finish_pending_png()
        else:
            self.png_after_id = self.root.after(16, self.poll_pending_png)

    def finish_pending_png(self, *, closing=False):
        pending = self.pending_png
        if pending is None:
            return
        if self.png_after_id is not None:
            self.root.after_cancel(self.png_after_id)
            self.png_after_id = None
        self.pending_png = None
        menu = self.game_menu
        gallery = getattr(menu, 'screenshot_gallery', None)
        if (gallery is None or menu.page != 'screenshots' or gallery.folder != pending.folder
                or gallery.choosing or gallery.deleting or gallery.drag_target is not None):
            menu = None
        try:
            path = pending.save()
        except (OSError, ValueError) as exc:
            if closing:
                print(f'Could not finish saving PNG: {exc}', file=sys.stderr)
            else:
                self.screenshot_result(menu, error=exc)
        else:
            if not closing:
                self.screenshot_result(menu, path=path)

    def screenshot_result(self, menu, *, path=None, error=None):
        if error is not None:
            message = "Could not save PNG. Check the screenshot folder."
            if menu is not None:
                if menu.screenshot_gallery is not None:
                    menu.screenshot_gallery.error = message
                else:
                    menu.error = message
                self.render()
            else:
                self.status.set(str(error))
                self.show_screenshot_toast(message, error=True)
            return
        self.status.set(f"Screenshot saved: {path}")
        if menu is not None:
            menu.error = ""
            menu.screenshot_status = "PNG saved"
            if menu.screenshot_gallery is not None:
                menu.screenshot_gallery.error = ''
                menu.screenshot_gallery.status = 'PNG saved'
                menu.screenshot_gallery.refresh(path)
                self.schedule_screenshot_gallery()
        self.show_screenshot_toast(path.name)

    def show_screenshot_toast(self, filename, *, error=False):
        # The interface font has no underscore: the file's name is shown as the
        # Screenshots page shows it, with spaces ("PoP2 2026-11-17 18.15.37.png").
        # F2 shows its own status on the pending refresh. Keep the toast
        # for a return to the game without rendering the hidden message.
        self.show_toast(filename if error else f"Saved screenshot as {filename.replace('_', ' ')}",
                        redraw=not self.gallery_hides_toast())

    def gallery_hides_toast(self):
        menu = getattr(self, 'game_menu', None)
        return getattr(menu, 'page', None) == 'screenshots' and menu.screenshot_gallery is not None

    def cancel_toast(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        after_id = getattr(self, "screenshot_toast_after_id", None)
        if after_id is not None:
            try:
                self.root.after_cancel(after_id)
            except tk.TclError:
                pass
        self.screenshot_toast_after_id = None
        self.screenshot_toast = None
        self.video_toast_job = None

    def show_toast(self, message, *, milliseconds=4000, redraw=True, video_job=None):
        self.cancel_toast()
        self.screenshot_toast = message
        self.video_toast_job = video_job
        self.screenshot_toast_after_id = self.root.after(milliseconds, self.clear_screenshot_toast)
        if redraw:
            self.render()

    def clear_screenshot_toast(self):
        self.cancel_toast()
        if not self.gallery_hides_toast():
            self.render()

    def show_audio_notice(self, action, enabled):
        self.cutscene_notice = None
        label = {"sound": "Sounds", "music": "Ambient Music", "ambience": "Ambient Effects"}[action]
        message = f"{label} {'On' if enabled else 'Off'}"
        text = self.ui_font.text(message, self.hud_text_color)
        alternate = self.ui_font.text(f"{label} {'Off' if enabled else 'On'}", self.hud_text_color)
        self.audio_notice_text = Image.new("RGBA", (max(text.width, alternate.width), text.height))
        self.audio_notice_text.paste(text, (0, 0))
        after_id = self.audio_notice_after_id
        if after_id is not None:
            self.root.after_cancel(after_id)
        self.audio_notice_after_id = self.root.after(2000, self.clear_audio_notice)
        self.render()

    def apply_menu_volume(self, kind, *, keyboard=False, dragging=False):
        level = getattr(self.game_menu, f'{kind}_volume')
        audio = getattr(self, 'audio', None)
        if hasattr(audio, 'set_volume_level'):
            audio.set_volume_level(kind, level)
        remember(**{f'{kind}_percent': level})
        if dragging and kind in ('music', 'sound'):
            # Only a new press can start another sample once this one ends.
            if hasattr(audio, 'adjust_volume_sample'):
                audio.adjust_volume_sample(kind)
        elif keyboard and kind == 'sound':
            self.stop_volume_sample()  # One effect on key release.
        else:
            self.play_volume_sample(kind)

    def play_volume_sample(self, kind):
        audio = getattr(self, 'audio', None)
        if getattr(self, 'menu_sounds_enabled', True) and hasattr(audio, 'play_volume_sample'):
            audio.play_volume_sample(kind)

    def stop_volume_sample(self):
        audio = getattr(self, 'audio', None)
        if hasattr(audio, 'stop_volume_sample'):
            audio.stop_volume_sample()

    def soundtrack_audio(self):
        replay = getattr(self, 'cutscene_replay', None)
        return replay.audio if replay is not None else getattr(self, 'audio', None)

    def show_soundtrack(self, source):
        label = GameMenu.MUSIC_SOURCE_LABELS.get(source)
        if label:
            replay = getattr(self, 'cutscene_replay', None)
            player = replay.player if replay else getattr(self, 'intro', None)
            waiting = getattr(player, 'next_sounds', None) is not None
            prefix = 'Next music' if waiting else 'Music'
            self.show_hud_notice(f"{prefix}: {label}", seconds=2 if player else 2.5, cutscene=player is not None)

    def change_music_source(self, source=None, step=1):
        """The Soundtrack row: the source chosen there (by default the next
        prepared one, as Alt+Shift+M, or with `step` -1 the one before, as
        Alt+Ctrl+Shift+M), kept. True when it changed."""
        audio = self.soundtrack_audio()
        if audio is None:
            return False
        sources = [source for source in MUSIC_SOURCES if audio.music_source_available(source)]
        if len(sources) < 2:
            return False
        if source is None:
            source = sources[(sources.index(audio.music_source) + step) % len(sources)]
        if source in sources and source != audio.music_source and audio.set_music_source(source):
            replay = getattr(self, 'cutscene_replay', None)
            player = replay.player if replay else getattr(self, 'intro', None)
            if hasattr(player, 'change_soundtrack'):
                paused = (replay.paused or replay.dragging) if replay else self.paused
                last = replay.last_at if replay else self.last_intro_at
                player.change_soundtrack(paused, max(0, time.perf_counter() - last))
            remember(music_source=source)
            self.show_soundtrack(source)
            return True
        return False

    def next_music_source(self, step=1):
        """Alt+Shift+M: the next prepared soundtrack (Macintosh, Sound
        Blaster, Roland MT-32, PC Speaker), with Ctrl too (step -1) the one
        before, or the one playing named when it is alone."""
        audio = self.soundtrack_audio()
        if audio is not None and not self.change_music_source(step=step):
            self.show_soundtrack(getattr(audio, 'music_source', None))

    def next_display_filter(self, step=1):
        """Cycle the available filters without opening or compiling a preset."""
        menu, shaders = self.game_menu, getattr(self, 'shaders', None)
        if shaders and (shaders.choosing or shaders.loading):
            return
        if menu and menu.preview_filter:
            self.apply_game_action(menu.key('Left' if step < 0 else 'Right'))
            return
        if menu and menu.dropdown:
            return
        unavailable = getattr(getattr(self, 'display_renderer', None), 'unavailable', False)
        modes = ['original'] if unavailable else list(DISPLAY_FILTERS)
        if shaders:
            modes.extend(item.key for item in shaders.prepared)
        if len(modes) == 1:
            return
        current, _ = game_display(self)
        key = modes[(modes.index(current) + step) % len(modes)]
        if shaders:
            label = shaders.select_ready(key)
            if not label:
                return
        else:
            self.display_filter = key
            remember(display_filter=key, external_shader={})
            label = DISPLAY_FILTERS[key]
        if menu and menu.page in ('display', 'screenshots'):
            menu.shader_error = ()
            self.redraw_menu()
        else:
            self.show_toast(f'Filter: {label}', milliseconds=1500)

    def dos_music_options(self):
        """(the MT-32 music can be made from the kept DOS files, the versions a
        chosen DOS game would give), worked out once."""
        if getattr(self, 'dos_music_offers', None) is None:
            from pop2.dos_music_preparation import dos_game_versions, mt32_preparable

            directory = getattr(getattr(self, 'audio', None), 'directory', None)
            self.dos_music_offers = ((False, ()) if directory is None else
                                     (mt32_preparable(directory), dos_game_versions()))
        return self.dos_music_offers

    def dos_music_updates(self):
        """{DOS version an older port prepared: the Sound page's action that
        prepares it again} (GameMenu.dos_updates), worked out once."""
        if getattr(self, 'dos_music_update_offers', None) is None:
            from pop2.dos_music_preparation import outdated_versions, updatable_versions

            directory = getattr(getattr(self, 'audio', None), 'directory', None)
            outdated = () if directory is None else outdated_versions(directory)
            updates = {}
            if outdated:
                preparable, choosable = self.dos_music_options()
                updatable = updatable_versions(directory)
                for version in outdated:
                    if version in updatable:
                        updates[version] = 'dos_update'
                    elif version == DOS_MT32_MUSIC and preparable:
                        updates[version] = 'mt32_roms'    # the kept files, but no ROMs where they were
                    elif version in choosable:
                        updates[version] = 'dos_game'     # prepared before the import kept the files
            self.dos_music_update_offers = updates
        return self.dos_music_update_offers

    def update_dos_music(self):
        """Prepare again, while the game goes on, the DOS music an older port
        prepared, where that needs nothing of the player: from the kept DOS
        files, the MT-32's with its ROMs found. The game's start asks for it;
        so does the Sound page's "Update"."""
        from pop2.dos_music_preparation import DosMusicPreparation, updatable_versions

        audio = getattr(self, 'audio', None)
        if audio is None or getattr(self, 'dos_preparation', None) is not None:
            return
        if updatable_versions(audio.directory):
            self.start_dos_preparation(DosMusicPreparation.update(audio.directory), None,
                                       'Updating DOS music...', 'DOS music not updated')
        if self.game_menu is not None:
            self.redraw_menu()

    def choose_mt32_roms(self):
        """Recheck the usual ROM folders in case the player added the ROMs
        after importing the DOS files. Ask for a folder only if still needed."""
        from pop2 import mt32
        from pop2.dos_music_preparation import DosMusicPreparation

        audio = getattr(self, 'audio', None)
        if audio is None or getattr(self, 'dos_preparation', None) is not None or not self.dos_music_options()[0]:
            return
        found = mt32.find_roms(*mt32.rom_folders()) is not None
        folder = None if found else self.ask_rom_folder()
        if folder is not None and mt32.find_roms(folder) is None:
            self.soundtrack_status = ('error', 'No MT-32 ROMs there')
        elif found or folder is not None:
            if folder is not None:
                remember(mt32_roms=str(folder))
            self.start_dos_preparation(DosMusicPreparation.mt32_from_kept_files(audio.directory, folder),
                                       DOS_MT32_MUSIC, 'Preparing MT-32 music...', 'MT-32 music not prepared')
        if self.game_menu is not None:
            self.redraw_menu()

    def ask_rom_folder(self):
        """The folder the player picks for the MT-32 ROMs, or None."""
        from tkinter import filedialog
        from pop2 import mt32

        initial = next((folder for folder in mt32.rom_folders() if folder.is_dir()), Path.home())
        folder = filedialog.askdirectory(parent=self.root, title='Choose the folder with your MT-32 ROMs',
                                         initialdir=str(initial), mustexist=True)
        self.pause_resume_keys.update(self.window_keys_down)
        return Path(folder) if folder else None

    def choose_dos_game(self, wanted, *, folder=False):
        """The Sound page's "Choose DOS game...": the player's DOS game (a folder,
        a ZIP, a CD image or a file in its folder), then its music in the versions it
        gives, while the game goes on. For the MT-32 the ROMs are asked for
        when they are not where they are looked for."""
        from tkinter import filedialog
        from pop2 import dos_audio, mt32
        from pop2.dos_music_preparation import DosMusicPreparation

        audio = getattr(self, 'audio', None)
        if audio is None or getattr(self, 'dos_preparation', None) is not None or not self.dos_music_options()[1]:
            return
        # Beside the Macintosh game last imported: often where the DOS one is.
        last = load_preferences().game_image
        initial = Path(last).parent if last and Path(last).parent.is_dir() else Path.home()
        if folder:
            chosen = filedialog.askdirectory(parent=self.root, title='Choose the DOS Prince of Persia 2 folder',
                                             initialdir=str(initial), mustexist=True)
        else:
            chosen = filedialog.askopenfilename(
                parent=self.root, title='Choose the DOS Prince of Persia 2: a ZIP, a CD image or a file in its folder',
                initialdir=str(initial),
                filetypes=[file_filter('DOS game, ZIP or CD image', '*.zip *.iso *.exe *.dat'), ('All files', '*')])
        self.pause_resume_keys.update(self.window_keys_down)
        if chosen:
            try:
                dos_audio.open_dos_game(chosen)
            except (OSError, ValueError):
                message = 'No DOS music in that folder' if folder else 'No DOS music in that file'
                self.soundtrack_status = ('error', message)
            else:
                roms, self.dos_rom_note = None, None
                if (wanted == DOS_MT32_MUSIC and DOS_MT32_MUSIC in self.dos_music_options()[1]
                        and mt32.find_roms(*mt32.rom_folders()) is None):
                    roms = self.ask_rom_folder()
                    if roms is not None and mt32.find_roms(roms) is None:
                        roms, self.dos_rom_note = None, 'No MT-32 ROMs there'
                    elif roms is not None:
                        remember(mt32_roms=str(roms))
                self.start_dos_preparation(DosMusicPreparation.from_dos_game(audio.directory, chosen, roms),
                                           wanted, 'Preparing DOS music...', 'DOS music not prepared')
        if self.game_menu is not None:
            self.redraw_menu()

    def start_dos_preparation(self, preparation, wanted, message, failure):
        """Run `preparation` for the soundtrack `wanted`, saying `message`
        meanwhile and `failure` if nothing comes of it."""
        self.dos_preparation, self.dos_wanted, self.dos_failure = preparation.start(), wanted, failure
        self.soundtrack_status = ('busy', message)
        self.follow_dos_preparation()

    def follow_dos_preparation(self):
        """Four times a second while DOS music is prepared: its progress on the
        Sound page; at its end, the soundtrack asked for, chosen."""
        self.dos_follow_id = None
        preparation = self.dos_preparation
        if preparation is None:
            return
        if not preparation.finished:
            self.dos_follow_id = self.root.after(250, self.follow_dos_preparation)
        else:
            self.dos_preparation, self.dos_music_offers = None, None   # the kept files may have come
            self.dos_music_update_offers = None
            audio, wanted = getattr(self, 'audio', None), getattr(self, 'dos_wanted', DOS_MT32_MUSIC)
            note, self.dos_rom_note = getattr(self, 'dos_rom_note', None), None
            made = [source for source in DOS_MUSIC_SOURCES
                    if audio is not None and source in preparation.prepared and audio.read_dos_music(source)]
            if preparation.error is not None or not made:
                print(f'The DOS music was not prepared: {preparation.error or "no songs"}', file=sys.stderr)
                self.soundtrack_status = ('error', getattr(self, 'dos_failure', 'DOS music not prepared'))
            elif wanted is None:
                # Prepared again (update_dos_music): read_dos_music put the
                # new songs in place of the old.
                self.soundtrack_status = ('ready', 'DOS music updated')
            else:
                if wanted in made and audio.set_music_source(wanted):
                    remember(music_source=wanted)
                if wanted not in made:
                    # The other version came: the MT-32's lacked its ROMs, the
                    # game the driver of the one asked for, or its songs failed.
                    why = getattr(preparation, 'skipped', {}).get(wanted, '')
                    mt32_wanted = wanted == DOS_MT32_MUSIC
                    if 'ROMs' in why:
                        status = note or 'No MT-32 ROMs found'
                    elif 'driver' in why:
                        status = 'No MT-32 driver' if mt32_wanted else 'No Sound Blaster driver'
                    elif wanted == DOS_SPEAKER_MUSIC and 'IBMSND' in why:
                        status = 'No PC speaker sounds'
                    else:
                        print(f'The {wanted} music was not prepared: {why or "no songs"}', file=sys.stderr)
                        status = {DOS_MT32_MUSIC: 'MT-32 music not prepared',
                                  DOS_SPEAKER_MUSIC: 'PC Speaker not prepared'}.get(wanted, 'Sound Blaster not prepared')
                    self.soundtrack_status = ('error', status)
                else:
                    self.soundtrack_status = ('ready', f"{GameMenu.MUSIC_SOURCE_LABELS[wanted]} music ready"
                                              if len(made) == 1 else 'DOS music ready')
                    if self.game_menu is None:
                        self.show_hud_notice(f"Music: {GameMenu.MUSIC_SOURCE_LABELS[wanted]}")
        if self.game_menu is not None and self.game_menu.page == 'sound':
            self.redraw_menu()

    def cancel_dos_preparation(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        preparation, self.dos_preparation = getattr(self, 'dos_preparation', None), None
        if preparation is not None:
            preparation.cancel()
        if getattr(self, 'dos_follow_id', None) is not None:
            try:
                self.root.after_cancel(self.dos_follow_id)
            except tk.TclError:
                pass
            self.dos_follow_id = None

    def show_hud_notice(self, message, seconds=2.5, *, cutscene=False):
        """A short status-strip message, like the sound on/off notice."""
        font = self.ui_font
        message = ''.join(char if (code := char.encode('mac_roman', 'replace')[0]) in font.glyphs
                          and code != 0x2B else ' ' for char in message)
        text = font.text(' '.join(message.split()), self.hud_text_color)
        self.audio_notice_text = None if cutscene else text
        self.cutscene_notice = text if cutscene else None
        after_id = self.audio_notice_after_id
        if after_id is not None:
            self.root.after_cancel(after_id)
        self.audio_notice_after_id = self.root.after(round(seconds * 1000), self.clear_audio_notice)
        self.render()

    # -- controllers ----------------------------------------------------
    PAD_POLL_MS = 16
    # While the Controls page draws the pad as it is held, it is read more often, so the
    # drawing follows the real one without a lag the eye could catch: the thread reads the
    # pads every 2 ms, the window looks every 2 ms (16 and 8 at other times).
    PAD_LIVE_POLL_MS = 2
    PAD_LIVE_INTERVAL = 0.002

    def pad_drawing_shown(self):
        page = self.controls_page()
        return page is not None and page.pad_shown

    def start_gamepads(self):
        from pop2.gamepad import PadReader, SdlGamepads, gamepads_disabled

        if gamepads_disabled() or getattr(self, 'gamepads', None) is not None:
            return
        self.pad_reader = PadReader()
        self.gamepads = SdlGamepads()
        self.pad_poll_after_id = self.root.after(self.PAD_POLL_MS, self.poll_gamepads)
        self._bind_game('<Destroy>', self.stop_gamepads_on_destroy, add='+')

    def stop_gamepads(self):
        after_id = getattr(self, 'pad_poll_after_id', None)
        if after_id is not None:
            try:
                self.root.after_cancel(after_id)
            except tk.TclError:
                pass
        self.pad_poll_after_id = None
        gamepads, self.gamepads = getattr(self, 'gamepads', None), None
        if gamepads is not None:
            gamepads.close()
        self.release_all_pad_inputs()
        self.update_gamepads(())

    def stop_gamepads_on_destroy(self, event):
        if event.widget is self.root and getattr(self, 'gamepads', None) is not None:
            self.pad_poll_after_id = None
            self.gamepads.close()
            self.gamepads = None

    def poll_gamepads(self):
        self.pad_poll_after_id = None
        gamepads = getattr(self, 'gamepads', None)
        if gamepads is None:
            return
        try:
            self.update_gamepads(gamepads.snapshot)
        finally:
            gamepads = getattr(self, 'gamepads', None)
            if gamepads is not None:
                live = self.pad_drawing_shown()
                gamepads.interval = self.PAD_LIVE_INTERVAL if live else gamepads.INTERVAL
                self.pad_poll_after_id = self.root.after(self.PAD_LIVE_POLL_MS if live else self.PAD_POLL_MS,
                                                         self.poll_gamepads)

    def window_has_focus(self):
        if window_is_foreground(self.root):
            return True
        try:
            return self.root.focus_get() is not None
        except (tk.TclError, KeyError):
            return False

    def update_gamepads(self, pads, now=None, foreground=None):
        """One snapshot: connection notices, then button edges as keys."""
        if not getattr(self, 'controller_enabled', True):
            pads = ()
        known = getattr(self, 'pad_known', {})
        current = {pad.instance: pad for pad in pads}
        added = [pad for instance, pad in current.items() if instance not in known]
        removed = [pad for instance, pad in known.items() if instance not in current]
        self.pad_known = current
        if foreground is None:
            foreground = bool(current) and self.window_has_focus()
        reader = getattr(self, 'pad_reader', None)
        if reader is None:
            from pop2.gamepad import PadReader

            reader = self.pad_reader = PadReader()
        before = set(self.key_router.pad_sources())
        held = reader.inputs(current.values())
        # The Controls page follows the pads first, so a page a press draws shows them as held.
        page = self.controls_page()
        if page is not None:
            if added or removed:
                page.pads = tuple(current.values())
            moved = page.follow_pads(tuple(current.values()) if foreground else (),
                                     held if foreground else frozenset())
        drawn = self.__dict__.get('native_viewport')
        self.process_pad_input(held, now, foreground, pads=current.values())
        if set(self.key_router.pad_sources()) - before:
            self.pad_used = True
        if not (added or removed):
            if (page is not None and moved and self.controls_page() is page and page.pad_shown
                    and self.__dict__.get('native_viewport') is drawn):
                self.redraw_menu()
            return
        page = self.controls_page()
        if page is not None:
            page.pads = tuple(current.values())
        if removed and not current:
            hall = getattr(getattr(self, 'game_menu', None), 'hall_page', None)
            if hall is not None and hall.details_key is not None:
                hall.details_key = 'Enter'
            if (getattr(self, 'pad_used', False) and not self.paused
                    and self.gameplay_controls_available()):
                self.set_paused(True)
            self.pad_used = False
            self.show_hud_notice('Controller disconnected')
        elif added:
            self.show_hud_notice(f'{added[0].name} connected')
        elif page is not None:
            self.render()

    def clear_audio_notice(self):
        self.audio_notice_text = None
        self.cutscene_notice = None
        self.audio_notice_after_id = None
        self.render()

    def cancel_audio_notice(self, event):
        if event.widget is self.root and self.audio_notice_after_id is not None:
            self.root.after_cancel(self.audio_notice_after_id)
            self.audio_notice_after_id = None

    def dismiss_hud_notice(self):
        if self.audio_notice_after_id is not None:
            self.root.after_cancel(self.audio_notice_after_id)
        self.audio_notice_after_id = self.audio_notice_text = self.cutscene_notice = None

    def modal_open(self):
        return (self.dev_menu is not None or self.game_menu is not None
                or getattr(self, "copy_challenge", None) is not None)

    def update_cursor_visibility(self):
        visible = not self.fullscreen or self.modal_open() or self.retry_replay_visible
        self.set_window_cursor("" if visible else "none")

    def set_retry_replay_bounds(self, bounds):
        was_visible = self.retry_replay_visible
        self.retry_replay_bounds = bounds
        if self.retry_replay_visible != was_visible:
            self.retry_replay_hovered = False
            self.update_cursor_visibility()

    def hit_retry_replay(self, event):
        if not self.retry_replay_visible:
            return False
        point = self.dev_pointer(event)
        return point is not None and DevelopmentMenu.contains(self.retry_replay_bounds, *point)

    def watch_last_death(self):
        """A direct visit to the viewer. Back returns to the pending retry."""
        from pop2.current_run import death_clip
        from pop2.hall_of_fame import HallOfFamePage

        if (not self.retry_replay_visible or self.paused or self.modal_open()
                or not self.death.prompt_visible or not self.recording.dying):
            return
        clip = death_clip(self.recording, self.recording.dying)
        self.open_game_menu('hall', render=False)
        page = self.game_menu.hall_page = HallOfFamePage(direct_replay=True)
        page.library.videos.queue = self.video_exports
        page.speed.ghost.resources = self.resources
        page.speed.ghost.settings = self.ghost
        page.speed.clock = self.speedrun
        page.speed.log = self.practice_log
        self.apply_game_action(page.speed.ghost.watch(page.speed, clip, ending='death', direct=True))

    def development_available(self):
        return self.level_map is not None and getattr(self, "copy_challenge", None) is None

    def level_navigation_available(self):
        return (self.development_available() and getattr(self, "intro", None) is None
                and getattr(self, "demo", None) is None and getattr(self, 'practice', None) is None)

    def update_status_visibility(self):
        if self.debug_status and not self.fullscreen:
            self.status_label.pack(fill="x")
        else:
            self.status_label.pack_forget()

    def refresh_game_menu(self):
        if self.game_menu is not None:
            if self.video_toast_job is not None:
                _, history = self.video_export_controls()
                if history and history.job is self.video_toast_job:
                    self.cancel_toast()
            self.game_menu.practicing = getattr(self, 'practice', None) is not None
            if self.game_menu.page == 'options' and hasattr(self, 'speedrun'):
                menu = self.game_menu
                menu.timer_ghost = self.ghost.displays_enabled(self.speedrun, practicing=menu.practicing)
                timer = self.speedrun.practice_timer if menu.practicing else self.speedrun.enabled
                mode = self.ghost.practice if menu.practicing else self.ghost.mode
                if self.ghost.loading and mode not in ('off', 'best', 'personal'):
                    menu.timer_ghost_status = 'Loading ghost'
                elif self.ghost.available(self):
                    menu.timer_ghost_status = 'Both on' if timer else 'Ghost only'
                elif timer:
                    menu.timer_ghost_status = 'Timer only'
                else:
                    menu.timer_ghost_status = 'No replay' if menu.timer_ghost else 'Off'
            self.game_menu.save_available = self.can_save_game() if hasattr(self, 'can_save_game') else False
            if self.game_menu.save_browser is not None:
                self.game_menu.save_browser.save_available = self.game_menu.save_available
            self.game_menu.sound = self.sound_enabled
            self.game_menu.music = self.music_enabled
            self.game_menu.cave_ambience = getattr(self, 'cave_ambience_enabled', False)
            self.game_menu.menu_sounds = getattr(self, 'menu_sounds_enabled', True)
            audio = getattr(self, 'audio', None)
            self.game_menu.music_source = getattr(audio, 'music_source', 'mac')
            self.game_menu.music_sources = tuple(source for source in MUSIC_SOURCES
                                                 if audio is not None and audio.music_source_available(source))
            preparation = getattr(self, 'dos_preparation', None)
            # Asked of the disk only while a DOS version is missing.
            missing = tuple(source for source in DOS_MUSIC_SOURCES
                            if source not in self.game_menu.music_sources)
            preparable, choosable = self.dos_music_options() if missing else (False, ())
            self.game_menu.mt32_preparable = DOS_MT32_MUSIC in missing and preparable
            self.game_menu.dos_choosable = tuple(source for source in choosable if source in missing)
            # Asked of the disk only while a DOS version plays: its update is
            # offered beside it.
            self.game_menu.dos_updates = (dict(self.dos_music_updates()) if self.game_menu.music_source
                                          in DOS_MUSIC_SOURCES else {})
            self.game_menu.dos_progress = preparation.fraction if preparation is not None else None
            self.game_menu.soundtrack_status = getattr(self, 'soundtrack_status', ())
            levels = getattr(audio, 'volume_levels', None)
            if isinstance(levels, dict):
                for kind in VOLUME_KINDS:
                    setattr(self.game_menu, f'{kind}_volume', levels.get(kind, VOLUME_LEVELS))
            self.game_menu.fullscreen = self.fullscreen
            self.game_menu.copy_protection = getattr(self, "copy_protection_enabled", True)
            self.game_menu.potion_colors = getattr(self, 'potion_colors', 'mac')
            self.game_menu.display_filter = getattr(self, 'display_filter', 'original')
            self.game_menu.integer_scaling = getattr(self, 'integer_scaling', False)
            if getattr(self, 'shaders', None):
                self.shaders.sync(self.game_menu)
            if self.game_menu.page == 'display':
                renderer = getattr(self, 'display_renderer', None)
                self.game_menu.filter_unavailable = renderer is not None and renderer.unavailable
                w, h = self.canvas.winfo_width(), self.canvas.winfo_height()
                size, _ = fit_viewport(w, h, integer=self.game_menu.integer_scaling)
                self.game_menu.set_display_size(size if min(w, h) > 1 else None)
            self.game_menu.discord_presence = getattr(self, 'discord_presence', DEFAULT_DISCORD_PRESENCE)
            self.game_menu.discord_status = getattr(getattr(self, 'presence', None), 'status', '')

    def open_game_menu(self, page="menu", render=True):
        # render=False: the caller opens another page at once and draws only that one.
        if self.game_menu is not None:
            if self.game_menu.page == 'hall':
                self.stop_route_viewer()
                self.game_menu.hall_page = None
            if self.game_menu.page != "confirm":
                if page == "menu":
                    if self.game_menu.page in ("screenshots", "saves", 'cutscenes', 'controls', 'options', 'sound',
                                               'display', 'hall'):
                        self.dispose_screenshot_gallery()
                        self.game_menu.show_page("menu")
                        self.pause_resume_keys.update(self.window_keys_down)
                        self.redraw_menu()
                    else:
                        self.close_game_menu()
                else:
                    self.dispose_screenshot_gallery()
                    self.game_menu.show_page(page)
                    if page == "screenshots":
                        self.game_menu.return_to_menu = False
                        self.install_screenshot_gallery()
                    self.pause_resume_keys.update(self.window_keys_down)
                    if render:
                        self.redraw_menu()
            return
        already_paused = self.paused
        self.game_was_paused = self.dev_was_paused if self.dev_menu is not None else self.paused
        self.dev_menu = None
        self.ui_hover_target = None
        self.game_menu = GameMenu(page=page, return_to_menu=page == "menu",
                                  screenshot_scale=self.screenshot_settings.scale,
                                  screenshot_folder=str(self.screenshot_settings.folder))
        if not isinstance(getattr(getattr(self, 'audio', None), 'volume_levels', None), dict):
            saved = load_preferences()
            for kind in VOLUME_KINDS:
                level = getattr(saved, f'{kind}_percent')
                setattr(self.game_menu, f'{kind}_volume', max(0, min(VOLUME_LEVELS, level)))
        if page == 'screenshots':
            self.install_screenshot_gallery()
        if render:
            self.set_paused(True)
        else:
            self.set_paused(True, render=False)
        self.clear_keys(None)
        self.pause_resume_keys.update(self.window_keys_down)
        self.update_cursor_visibility()
        if already_paused and render:
            self.render()
        if page == 'menu' and render:
            from pop2.menu_warmup import schedule_menu_warmup

            schedule_menu_warmup(self)   # the pages F1 leads to, while F1 is shown

    def toggle_screenshot_menu(self, _event=None):
        if self.game_menu is not None and self.game_menu.page == "confirm":
            return "break"
        if self.game_menu is not None and self.game_menu.page == "screenshots":
            self.close_game_menu()
        else:
            self.open_game_menu("screenshots")
        return "break"

    def shortcut_page_shown(self, command):
        """Whether the page the Alt shortcut ``command`` opens is on show (Alt+S the
        saves page saving, Alt+O and Alt+L the same page loading)."""
        menu = getattr(self, 'game_menu', None)
        if menu is None:
            return False
        page = 'options' if menu.page in GameMenu.SETTING_PAGES else menu.page
        if page != SHORTCUT_PAGES.get(command):
            return False
        if menu.page == 'saves':
            browser = menu.save_browser
            return browser is not None and browser.mode == ('load' if command == 'open' else 'save')
        return True

    def close_shortcut_page(self):
        """The shortcut of the page on show closes the menu, wherever the page was
        opened from, as F2 closes the screenshots page."""
        menu = self.game_menu
        if menu.page == 'hall':
            # Its own Close: after a victory, the presentation waiting for it starts.
            menu.return_to_menu = False
            self.close_hall_of_fame()
        else:
            self.close_game_menu()

    def close_game_menu(self, resume=False, *, render=True):
        if self.game_menu is None:
            return
        self.stop_route_viewer()
        self.stop_volume_sample()
        if getattr(self, 'menu_warmup_after_id', None) is not None:
            from pop2.menu_warmup import cancel_menu_warmup

            cancel_menu_warmup(self)
        if getattr(self, 'cutscene_replay', None) is not None:
            self.stop_cutscene_replay(render=False)
        if hasattr(self, 'cancel_cutscene_gallery_tick'):
            self.cancel_cutscene_gallery_tick()
            # Here, not left to the next drawing: in fullscreen the running game is drawn by
            # CanvasBitmap, and the strip (a canvas of its own) stayed over it.
            self.release_cutscene_gallery()
        self.dispose_screenshot_gallery()
        if getattr(self, 'shaders', None):
            self.shaders.leave()
        self.game_menu = None
        if getattr(self, 'dos_preparation', None) is None:
            self.soundtrack_status = ()   # what came of it has been seen
        self.save_scroll_dragging = False
        self.ui_hover_target = None
        self.clear_keys(None)
        self.update_cursor_visibility()
        # Drawn once, below (see close_dev_mode).
        self.set_paused(False if resume else self.game_was_paused, render=False)
        self.pause_resume_keys.update(self.window_keys_down)
        if render:
            self.render()

    def toggle_timer_ghost(self):
        from pop2.hall_of_fame import HALL_PATH

        clock, ghost = self.speedrun, self.ghost
        practicing = self.practice is not None
        enabled = ghost.toggle(clock, practicing=practicing)
        # Retain an already decoded route while hidden. A session best is
        # supplied by practice itself and never needs the campaign history.
        if enabled and (not practicing or ghost.practice == 'run'):
            clock.ensure_target()
            ghost.bind(clock, self.resources, HALL_PATH, background=not self.paused)
        remember(**clock.choices(), **ghost.choices())
        if self.game_menu is not None:
            # A quick change in Options supersedes the last shortcut notice.
            self.dismiss_hud_notice()
            self.follow_pending_ghost()
            self.redraw_menu()
        elif enabled and ghost.loading:
            self.show_hud_notice('Timer on', seconds=1.5)
            self.cancel_ghost_poll()
            self.follow_ghost(self.audio_notice_text)
        elif enabled and not ghost.available(self):
            self.show_hud_notice('Timer only - no replay', seconds=2)
        else:
            self.show_hud_notice('Timer & Ghost ' + ('On' if enabled else 'Off'), seconds=1.5)

    def cancel_ghost_poll(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        if self.ghost_after_id is not None:
            self.root.after_cancel(self.ghost_after_id)
            self.ghost_after_id = None
        if event is not None and getattr(self, 'ghost', None) and self.ghost.loading:
            self.ghost.loading.cancel()

    def follow_pending_ghost(self):
        """Restore a chosen composite in the background without an Alt-G notice."""
        if self.ghost.loading and self.ghost_after_id is None:
            self.follow_ghost(None)

    def follow_ghost(self, notice):
        self.ghost_after_id = None
        if not self.ghost.loading:
            return
        if not self.ghost.poll(self.speedrun):
            self.ghost_after_id = self.root.after(25, lambda: self.follow_ghost(notice))
        elif self.game_menu is not None and self.game_menu.page in ('options', 'hall'):
            hall = self.game_menu.hall_page
            if hall and hall.speed.view == 'ghost' and hall.speed.ghost.waiting:
                hall.speed.ghost.open(hall.speed)
            self.redraw_menu()
        elif notice is not None and self.audio_notice_text is notice and self.gameplay_controls_available():
            # A second press, a restart or another notice takes priority.
            message = 'Timer & Ghost On' if self.ghost.available(self) else 'Timer only - no replay'
            self.show_hud_notice(message, seconds=1.5)

    def apply_game_action(self, action, *, preserve_controls=False):
        menu = self.game_menu
        if (action == 'ambience' and menu and menu.page == 'hall' and menu.hall_page
                and menu.hall_page.speed.view == 'watch'):
            menu.hall_page.speed.ghost.viewer.cycle_ambience()
            action = 'changed'
        trial = getattr(self, 'practice', None)
        if trial is not None:
            if action in ('confirm_new', 'new_game', 'end_practice'):
                self.leave_practice()
                return
            if action in ('save', 'open'):
                self.show_hud_notice('End practice to use saves')
                return
            if action == 'restart':
                self.set_paused(True, render=False)
                self.start_practice(trial.options, point=getattr(trial, 'point', None))
                return
        if action in ('practice_here', 'practice_exact'):
            self.start_practice(point=menu.hall_page.speed.ghost.viewer.practice_point,
                                play_now=action == 'practice_here')
            return
        if action == 'start_practice':
            speed = menu.hall_page.speed
            point = speed.result.point if speed.view == 'result' else None
            self.start_practice(speed.options, point=point)
            return
        if action == 'timer_ghost':
            self.toggle_timer_ghost()
            return
        if action == 'cutscenes':
            self.open_cutscene_viewer()
            return
        if action in ('controls', 'controls_back', 'controls_saved', 'controller_toggle'):
            self.apply_controls_action(action)
            return
        if action == 'cutscene_play':
            self.start_cutscene_replay()
            return
        if action == 'cutscene_back':
            self.cancel_cutscene_gallery_tick()
            self.game_menu.show_page('menu')
            self.pause_resume_keys.update(self.window_keys_down)
            self.redraw_menu()
            return
        if menu is not None and menu.page == 'cutscenes' and action == 'changed':
            self.redraw_cutscene_gallery()
            return
        if (menu is not None and menu.page == 'screenshots' and menu.screenshot_gallery is not None
                and (action.startswith('gallery_') or action == 'changed')):
            self.apply_gallery_action(action)
            return
        if menu is not None and menu.page == "screenshots" and menu.screenshot_scale != self.screenshot_settings.scale:
            self.screenshot_settings.scale = menu.screenshot_scale
            try:
                self.screenshot_settings.save()
            except OSError:
                menu.error = "Could not remember screenshot settings."
        if action in ("close", "resume"):
            self.close_game_menu(resume=action == "resume")
        elif action == "quit":
            self.exit_game()
        elif action in ("confirm_new", "about", "options"):
            self.open_game_menu("confirm" if action == "confirm_new" else action)
        elif action == "menu_sounds":
            self.menu_sounds_enabled = not getattr(self, 'menu_sounds_enabled', True)
            if not self.menu_sounds_enabled:
                self.stop_volume_sample()
            remember(menu_sounds=self.menu_sounds_enabled)
            self.play_menu_sound('click')
            self.render()
        elif action == "screenshot_folder":
            self.choose_screenshot_folder()
        elif action == "screenshot":
            self.capture_screenshot()
        elif action in ("new_game", "restart"):
            held_controls = ((self.window_keys_down - self.pause_resume_keys) & PAUSE_GAMEPLAY_KEYS
                             if action == "restart" and preserve_controls else set())
            self.set_paused(True)
            (getattr(self, "new_game", self.restart_opening) if action == "new_game" else self.restart_level)()
            if self.game_menu is not None:
                self.close_game_menu(resume=True)
            else:
                if self.dev_menu is not None:
                    self.dev_was_paused = False
                    self.close_dev_mode()
                self.set_paused(False)
            self.pause_resume_keys.update(self.window_keys_down)
            self.restore_held_gameplay_controls(held_controls)
        elif action in ("sound", "music"):
            name = action + "_enabled"
            enabled = not getattr(self, name)
            setattr(self, name, enabled)
            if self.audio is not None:
                getattr(self.audio, "set_" + name)(enabled)
            self.show_audio_notice(action, enabled)
        elif action == "music_source":
            self.change_music_source(getattr(menu, 'music_source', None))
        elif action == "mt32_roms":
            self.choose_mt32_roms()
        elif action == "dos_game":
            menu.open_dos_picker()
            self.redraw_menu()
        elif action in ("dos_folder", "dos_file"):
            self.choose_dos_game(menu.dos_request, folder=action == "dos_folder")
        elif action == "dos_update":
            self.update_dos_music()
        elif action == "volume":
            self.apply_menu_volume(menu.items[menu.focus].volume)
            self.redraw_menu()
        elif action == "ambience":
            self.cave_ambience_enabled = not getattr(self, 'cave_ambience_enabled', False)
            remember(cave_ambience=self.cave_ambience_enabled)
            self.show_audio_notice(action, self.cave_ambience_enabled)
        elif action == "fullscreen":
            self.toggle_fullscreen()
            self.render()
        elif action in ('shader_aperture', 'shader_royale', 'shader_file', 'shader_cancel'):
            self.shaders.choose(action)
        elif action in ("display_filter", "integer_scaling", "display_apply"):
            integer = not menu.integer_scaling if action == "integer_scaling" else menu.integer_scaling
            if getattr(self, 'shaders', None):
                self.shaders.apply(menu.display_filter, integer, scale_only=action == 'integer_scaling')
            else:
                self.integer_scaling = integer
                self.display_filter = menu.display_filter
                if action == 'integer_scaling':
                    remember(integer_scaling=integer)
                else:
                    remember(display_filter=self.display_filter, integer_scaling=integer, external_shader={})
            self.redraw_menu()
        elif action == "potion_colors":
            self.potion_colors = menu.potion_colors
            remember(potion_colors=self.potion_colors)
            self.save_preview_cache = {}
            self.render()
        elif action == "discord_presence":
            self.discord_presence = menu.discord_presence
            self.presence.configure()
            remember(discord_presence=self.discord_presence)
            self.redraw_menu()
        elif action == "copy_protection":
            self.copy_protection_enabled = not getattr(self, "copy_protection_enabled", True)
            remember(copy_protection=self.copy_protection_enabled)
            if not self.copy_protection_enabled:
                self.copy_challenge = None
                self.copy_pointer_held = False
                self.clear_keys(None)
            self.render()
        elif action in ("save", "open"):
            self.open_save_browser(load=action == 'open')
        elif action == 'save_back':
            if menu.back() == 'close':
                self.close_game_menu()
            else:
                self.redraw_menu()
        elif action in ('slot_save', 'slot_load', 'slot_delete', 'slot_create', 'slot_rename'):
            self.apply_save_action(action)
        elif action == 'slot_move':
            self.apply_save_move()
        elif action == "hall":
            self.open_hall_of_fame()
        elif action == 'hall_saved':
            self.save_hall_of_fame()
        elif action == 'hall_close':
            self.close_hall_of_fame()
        elif action == 'read_statistics':
            # Give a fast read one frame before showing the wait message.
            stats = menu.hall_page.stats
            self.root.after(16, self.poll_statistics, stats, True, stats.pending)
        elif action == 'read_ultimate':
            panel = menu.hall_page.speed.ultimate
            self.root.after(16, self.poll_ultimate, panel, panel.pending)
        elif action == 'video_settings':
            from pop2.video_menu import VideoMenu

            viewer = menu.hall_page.speed.ghost.viewer
            viewer.panel = VideoMenu(menu.hall_page, getattr(self, 'shaders', None))
            self.redraw_menu()
        elif action == 'save_video':
            self.export_replay_clip(menu.hall_page.speed)
        elif action in ('replay_import', 'replay_export'):
            self.share_hall_replay(menu.hall_page, exporting=action == 'replay_export')
        elif action == 'livesplit_update':
            remember(livesplit=self.livesplit.enabled)
            self.redraw_menu()
        elif action in ('speedrun_update', 'ghost_retry', 'refresh_ultimate'):
            speed = menu.hall_page.speed
            clock = speed.clock
            ghost = speed.ghost
            ghost.settings.bind(clock, ghost.resources, ghost.path, inspecting=speed.view in ('home', 'ghost'))
            self.follow_pending_ghost()
            if action != 'refresh_ultimate':
                remember(**clock.choices(), **ghost.settings.choices())
            if action == 'ghost_retry':
                self.start_practice(speed.options)
            else:
                self.redraw_menu()
        elif action == 'watch_route' or (action == 'changed' and menu and menu.page == 'hall'
                                         and menu.hall_page and menu.hall_page.speed.view == 'watch'):
            viewer = menu.hall_page.speed.ghost.viewer
            if action == 'watch_route':
                viewer.prepare_death(getattr(self, 'level_renderer', None))
                viewer.listen(getattr(self, 'audio', None))
            self.redraw_menu()
            self.schedule_route_viewer(viewer)
        else:
            self.schedule_save_scroll()
            if self.game_menu is not None and self.game_menu.page == 'saves':
                self.redraw_save_menu()
            elif action == 'changed':
                self.redraw_menu()
            else:
                self.render()

    def poll_ultimate(self, panel, request, shown=None):
        hall = getattr(self.game_menu, 'hall_page', None)
        if (hall is None or hall.speed.view != 'ultimate' or hall.speed.ultimate is not panel
                or panel.pending is not request):
            return
        if request.done():
            self.apply_game_action(panel.ready(hall.speed))
        else:
            checked = getattr(request, 'checked', 0)
            if checked != shown:
                self.redraw_menu()
            self.root.after(50, self.poll_ultimate, panel, request, checked)

    def poll_statistics(self, stats, show_wait=False, request=None):
        """Only paint a result if the player is still looking at that page."""
        hall = getattr(self.game_menu, 'hall_page', None)
        if (hall is None or hall.stats is not stats or stats.pending is None
                or request is not None and stats.pending is not request):
            return
        if stats.ready():
            self.redraw_menu()
        else:
            if show_wait:
                self.redraw_menu()
            self.root.after(50, self.poll_statistics, stats, False, stats.pending)

    def export_replay_clip(self, page):
        from tkinter import filedialog

        viewer = page.ghost.viewer
        panel = viewer.panel
        if getattr(self, 'replay_dialog_active', False):
            return
        self.replay_dialog_active = True
        try:
            extension = '.mp4' if panel.mp4 else '.avi'
            types = [('MP4 video', '*.mp4')] if panel.mp4 else [('AVI video', '*.avi')]
            directory = getattr(self, 'clip_folder', Path.home() / 'Videos')
            level = viewer.track.section_at(panel.start).number
            name = 'PoP2 - Full run' if panel.full else f'PoP2 - Level {level} - {panel.start // 60}s'
            chosen = filedialog.asksaveasfilename(
                title='Export video', parent=self.root, initialfile=name, defaultextension=extension,
                initialdir=str(directory if directory.is_dir() else Path.home()), filetypes=types)
            if chosen and viewer.panel is panel:
                path = Path(chosen)
                if path.suffix.lower() != extension:
                    panel.message = f'Choose a file ending in {extension}'
                elif panel.export(page, path):
                    self.clip_folder = path.parent
                    if self.video_timer is None:
                        self.video_timer = self.root.after(200, self.poll_video_exports)
        except (OSError, tk.TclError):
            panel.message = 'Cannot open the file picker.'
        finally:
            self.replay_dialog_active = False
            self.pause_resume_keys.update(self.window_keys_down)
        if viewer.panel is panel:
            self.redraw_menu()
            self.schedule_route_viewer(viewer)

    def stop_video_exports(self, event):
        if event.widget is self.root:
            if self.video_timer is not None:
                self.root.after_cancel(self.video_timer)
                self.video_timer = None
            self.video_exports.close()

    def video_export_controls(self):
        """Return the page showing export progress and its open result panel, if any."""
        menu = self.game_menu
        hall = menu.hall_page if menu is not None and menu.page == 'hall' else None
        if hall and not hall.stats:
            speed = hall.speed
            panel = speed.ghost.viewer.panel if speed.view == 'watch' else None
            if getattr(panel, 'section', None) in ('exports', 'options'):
                return speed, panel.videos if panel.section == 'exports' else None
            if not speed.view and hall.library.view in ('list', 'exports'):
                return hall, hall.library.videos if hall.library.view == 'exports' else None
        return None, None

    def poll_video_exports(self):
        self.video_timer = None
        queue = self.video_exports
        playing = self.game_menu is None and self.dev_menu is None and not self.paused
        completed = queue.poll(playing=playing)
        if queue.pending:
            self.video_timer = self.root.after(250, self.poll_video_exports)
        page, history = self.video_export_controls()
        if history:
            history.refresh(page)
            completed = [job for job in completed if job is not history.job]
        if completed:
            notices = {'saved': 'Video saved', 'partial': 'Video saved with incomplete audio',
                       'shader_changed': 'Video shader changed or missing',
                       'filter_size': 'Video filter too large', 'filter_failed': 'Video filter unavailable',
                       'story_failed': 'Video cutscene unavailable',
                       'space': 'Not enough space for video',
                       'failed': 'Video export failed', 'conflict': 'Video destination changed',
                       'cancelled': 'Video export cancelled'}
            self.show_toast(notices[completed[-1].status], video_job=completed[-1])
        elif page is not None:
            self.redraw_menu()

    def share_hall_replay(self, hall, *, exporting):
        """Use a native picker. Focus transfer must not pause the game on return."""
        from tkinter import filedialog
        from pop2.replay_files import suggested_name

        if getattr(self, 'replay_dialog_active', False):
            return
        library = hall.library
        directory = getattr(self, 'replay_folder', Path.home() / 'Downloads')
        options = dict(parent=self.root, defaultextension='.p2r',
                       initialdir=str(directory if directory.is_dir() else Path.home()),
                       filetypes=[file_filter('PoP2 replay', '*.p2r')])
        self.replay_dialog_active = True
        try:
            if exporting:
                name = suggested_name(library.selected or hall.detail)
                chosen = filedialog.asksaveasfilename(title='Export replay', initialfile=name, **options)
            else:
                chosen = filedialog.askopenfilename(title='Import replay', **options)
            if chosen and getattr(self.game_menu, 'hall_page', None) is hall:
                self.replay_folder = Path(chosen).parent
                library.message('Exporting replay...' if exporting else 'Checking replay...')
                self.redraw_menu()
                self.root.update_idletasks()
                if exporting:
                    library.send(hall, chosen)
                elif library.receive(hall, chosen) == 'refresh_ultimate':
                    self.apply_game_action('refresh_ultimate')
        except (OSError, tk.TclError):
            library.message('Cannot open the file picker.', failed=True)
        finally:
            self.replay_dialog_active = False
            self.pause_resume_keys.update(self.window_keys_down)
        if getattr(self.game_menu, 'hall_page', None) is hall:
            self.redraw_menu()

    def stop_route_viewer(self, event=None):
        if event is not None and event.widget is not self.root:
            return
        menu = getattr(self, 'game_menu', None)
        if isinstance(menu, GameMenu):
            menu.stop_route_viewer()

    def schedule_route_viewer(self, viewer):
        """One timer for playback and hover, including previews while paused."""
        preview = viewer.preview
        tool = getattr(viewer.panel, 'waiting', False)
        if viewer.pending or (viewer.dragging and not tool) or not (
                viewer.playing or preview.waiting or preview.dirty or viewer.notice or tool):
            return
        if viewer.playing and viewer.last is None:
            viewer.advance(time.perf_counter())

        def next_picture():
            viewer.pending = None
            page = getattr(self.game_menu, 'hall_page', None)
            if (page is None or self.game_menu.page != 'hall' or page.speed.view != 'watch'
                    or page.speed.ghost.viewer is not viewer or (viewer.dragging and viewer.panel is None)):
                return
            preview.poll()
            tool_changed = getattr(viewer.panel, 'waiting', False) and viewer.panel.poll(page.speed)
            playing = viewer.playing
            if playing:
                chapter = viewer.advance(time.perf_counter())
                if chapter is not None:
                    self.play_chapter(chapter, route=viewer)
                    return
            expired = viewer.expire_notice()
            if playing or preview.dirty or expired or tool_changed:
                self.redraw_menu()
            self.schedule_route_viewer(viewer)

        # A bookmark made while paused needs just one final redraw. Keep
        # the same timer responsive to a new preview or a return to play.
        delay = 33 if viewer.playing or tool else 16 if preview.waiting or preview.dirty else 66
        timer = self.root.after(delay, next_picture)
        viewer.pending = functools.partial(self.root.after_cancel, timer)

    def hall_details_key(self):
        if getattr(self, 'last_input_device', None) != 'pad':
            return 'Enter'
        return self.pad_label('a')

    def pad_label(self, button):
        from pop2.input_bindings import pad_name

        # Prefer the controller being used if several are connected.
        def activity(pad):
            return bool(pad.buttons), max(abs(pad.axes.get(axis, 0)) for axis in ('leftx', 'lefty'))

        active = max(getattr(self, 'pad_known', {}).values(), key=activity, default=None)
        return pad_name(button, active.style if active else 'xbox')

    def open_hall_of_fame(self, minutes=None, *, practice_result=None):
        """The menu's Hall of Fame (ShowHallOfFame 2:28c2), or, with the
        minutes left when Jaffar fell, the row to name (HallOfFameDialog)."""
        from pop2.hall_of_fame import HallOfFamePage

        if self.game_menu is None or self.game_menu.page != 'hall':
            # Drawn once, below: the page shown before its rows were read was drawn too.
            self.open_game_menu('hall', render=False)
        menu = self.game_menu
        if menu.page != 'hall':
            return
        self.stop_route_viewer()
        if minutes is None:
            menu.hall_page = HallOfFamePage.browse()
        else:
            menu.return_to_menu = False
            menu.hall_page = HallOfFamePage.after_victory(minutes, victory=self.last_victory)
            if (getattr(self, 'last_input_device', None) == 'pad'
                    and menu.hall_page.editing and not menu.hall_page.draft):
                menu.hall_page.open_keyboard()
        menu.hall_page.details_key = self.hall_details_key()
        menu.hall_page.library.videos.queue = self.video_exports
        if self.career is not None:
            menu.hall_page.career_store = self.career.store
        speed = menu.hall_page.speed
        if hasattr(self, 'speedrun'):
            speed.clock = self.speedrun
            if getattr(self, 'livesplit', None):
                speed.livesplit = self.livesplit
            speed.ghost.resources = self.resources
            speed.ghost.settings = self.ghost
            speed.log = self.practice_log
            speed.practicing = self.practice is not None
            speed.level = self.game.level.number
            speed.entry = self.game.ruins_entry
        last = getattr(self, 'last_victory', None)
        if last and (minutes is not None or getattr(self, 'attract_stage', None) in ('intro', 'demo', 'credits')):
            speed.run, speed.through = last.campaign, 14
            speed.finish_target = getattr(self, 'last_target', None)
        elif getattr(self, 'game', None) is not None:
            speed.run = self.game.campaign
            speed.through = self.game.level.number - 1 + int(self.game.complete)
            if (minutes is None and getattr(self, 'demo', None) is None
                    and getattr(self, 'attract_stage', None) not in ('intro', 'demo', 'credits')):
                from pop2.current_run import CurrentRun

                menu.hall_page.library.current = CurrentRun.paused(
                    getattr(self, 'recording', None), speed.run, speed.through, practice=speed.practicing)
        if practice_result:
            speed.open(menu.hall_page.history)
            speed.result, speed.options = practice_result, practice_result.options
            speed.view, speed.focus = 'result', 'retry'
            self.render()  # The paused campaign just replaced the practice viewport.
        else:
            self.redraw_menu()

    def save_hall_of_fame(self):
        page = getattr(self.game_menu, 'hall_page', None)
        if page is None or not page.saved or page.detail is not None:
            return
        if not page.save():
            self.status.set('Could not save the Hall of Fame')
        elif page.detail:
            from pop2.ghost_files import save_finish

            recording = getattr(self, 'last_recording', None)
            ghost = page.speed.ghost
            if (recording is not None and (recording.count or recording.stopped)
                    and page.detail.victory == page.victory and page.victory is self.last_victory
                    and not page.has_recording):
                if save_finish(page.detail, recording, self.resources, page.path):
                    ghost.ids.add(page.detail.victory.id)
                else:
                    ghost.save_error = True
            page.speed.clock.refresh(page.history, ghost.path)
            ghost.settings.bind(page.speed.clock, ghost.resources, ghost.path)
            self.follow_pending_ghost()
        # The Macintosh waits up to 900 ticks (2:2034-203a). Here the
        # introduction stays paused until the player leaves the result.
        self.redraw_menu()

    def close_hall_of_fame(self):
        menu = self.game_menu
        if menu is None:
            return
        self.stop_route_viewer()
        victory = menu.hall_page is not None and menu.hall_page.from_victory
        menu.hall_page = None
        if victory or menu.back() == 'close':
            # After a victory the presentation, already waiting, starts now.
            self.close_game_menu(resume=victory)
        else:
            self.redraw_menu()

    def gamepads_available(self):
        gamepads = getattr(self, 'gamepads', None)
        return gamepads is not None and gamepads.error is None

    def open_controls_page(self):
        from pop2.controls_page import ControlsPage

        if self.game_menu is None:
            self.open_game_menu('controls', render=False)   # drawn once, below
        elif self.game_menu.page != 'controls':
            self.dispose_screenshot_gallery()
            self.game_menu.show_page('controls')
            self.pause_resume_keys.update(self.window_keys_down)
        menu = self.game_menu
        if menu is None:
            return
        menu.controls_page = ControlsPage(
            self.keyboard_bindings, self.controller_bindings,
            pads=tuple(getattr(self, 'pad_known', {}).values()),
            controller_enabled=getattr(self, 'controller_enabled', True),
            controller_available=self.gamepads_available(),
            return_to_menu=menu.return_to_menu)
        menu.controls_page.input_device = getattr(self, 'last_input_device', 'keyboard')
        menu.controls_page.follow_keys(self.held_keys().values())
        menu.controls_page.refresh_locks()
        self.watch_lock_lights()
        self.redraw_menu()
        self.warm_pad_drawing()

    # -- the keyboard as it is held ------------------------------------------
    # The Controls page's keyboard lights the keys held on the real one. They are followed
    # from the window's own key events (so only while it has the focus), by the physical
    # key: its key code, and for Shift, Ctrl and Alt its side (both sides share a code).
    SIDED_KEYSYMS = frozenset(('Shift_L', 'Shift_R', 'Control_L', 'Control_R', 'Alt_L', 'Alt_R'))

    def held_keys(self):
        """{physical key: drawn key (controls_page.held_key)} of the keys held down now."""
        return self.__dict__.setdefault('physical_keys_held', {})

    def follow_held_key(self, event, pressed):
        from pop2.controls_page import held_key
        from pop2.input_bindings import KEYPAD_KEYS, key_token

        keysym = physical_keysym(event)
        code = getattr(event, 'keycode', None)
        when = getattr(event, 'time', None)
        coded = isinstance(code, int) and code
        if keysym in ('Shift_L', 'Shift_R') and coded:
            # Tk tells the right Shift from the left only as it is pressed, by asking Windows
            # whether the right one is down: let go, it no longer is, so it reads Shift_L (and
            # the left pressed while the right is held reads Shift_R). Both are read instead.
            down = shifts_down()
            if down is not None:
                self.follow_shifts(code, down)
                return
        token = key_token(keysym)
        if not coded or token in KEYPAD_KEYS:
            physical = ('keysym', token)
        else:
            physical = ('code', code, keysym if keysym in self.SIDED_KEYSYMS else '')
        held = self.held_keys()
        changed = False
        if pressed:
            if keysym == 'Alt_R':
                changed = self.forget_altgr_control(when)
            key = held_key(keysym, code)
            if key is not None and held.get(physical) != key:   # drawn, and not the key repeating
                held[physical] = key
                self.last_held_press = physical, when
                changed = True
        else:
            changed = held.pop(physical, None) is not None
        if changed:
            self.show_held_keys()

    def follow_shifts(self, code, down):
        """Both Shift keys as they are now (``down``, shifts_down)."""
        held = self.held_keys()
        changed = False
        for side in ('Shift_L', 'Shift_R'):
            physical = ('code', code, side)
            if side in down and physical not in held:
                held[physical] = side
                changed = True
            elif side not in down and held.pop(physical, None) is not None:
                changed = True
        if changed:
            self.show_held_keys()
        if len(down) == 2:
            self.watch_shifts()

    # With both Shifts held, Windows sends no release for the first one let go, only one
    # for both once the second goes (SDL works round it the same way): while both are held
    # they are watched on the keyboard itself, as often as the pad is while it is drawn.
    SHIFT_WATCH_MS = 2

    def watch_shifts(self):
        if getattr(self, 'shift_watch_after_id', None) is None:
            self.shift_watch_after_id = self.root.after(self.SHIFT_WATCH_MS, self.check_shifts)

    def check_shifts(self):
        self.shift_watch_after_id = None
        held = self.held_keys()
        shifts = [physical for physical in held
                  if physical[0] == 'code' and physical[-1] in ('Shift_L', 'Shift_R')]
        if len(shifts) < 2:
            return
        down = shifts_down(now=True)
        if down is None:
            return
        gone = [physical for physical in shifts if physical[-1] not in down]
        for physical in gone:
            del held[physical]
        if gone:
            self.show_held_keys()
        else:
            self.watch_shifts()

    def forget_altgr_control(self, when):
        """AltGr, the right Alt of many layouts (Portuguese among them), reaches the window as
        a left Ctrl and the right Alt: Windows sends the Ctrl first, with the very same time
        (Tk's event time is the message's). That Ctrl was never pressed: True when one went.
        The router swallows it first (altgr_control); this is for a peek that missed."""
        physical, pressed_at = getattr(self, 'last_held_press', (None, None))
        if when is None or pressed_at != when or physical is None or physical[-1] != 'Control_L':
            return False
        return self.held_keys().pop(physical, None) is not None

    def forget_held_keys(self):
        """Nothing is held once the window loses the focus: its releases go elsewhere."""
        held = self.held_keys()
        if held:
            held.clear()
            self.show_held_keys()

    def show_held_keys(self):
        page = self.controls_page()
        if page is None or not page.follow_keys(self.held_keys().values()):
            return
        # Drawn once the key's own work is done (it may have drawn the page already).
        if getattr(self, 'held_keys_after_id', None) is None:
            self.held_keys_after_id = self.root.after_idle(self.redraw_held_keys)

    def redraw_held_keys(self):
        self.held_keys_after_id = None
        page = self.controls_page()
        if page is not None and page.keys_shown and page.keys_drawn != page.keys_held:
            self.redraw_menu()

    PAD_WARMUP_BUDGET = 0.003

    def warm_pad_drawing(self):
        """While the Controls page is open, prepare its live pad's pictures in short steps
        between the window's own work (ControlsPage.pad_warmup)."""
        after_id = getattr(self, 'pad_warmup_after_id', None)
        if after_id is not None:
            try:
                self.root.after_cancel(after_id)
            except tk.TclError:
                pass
        self.pad_warmup_after_id = None
        page = self.controls_page()
        if page is None:
            return
        steps = page.pad_warmup(getattr(self, 'ui_font', None))

        def step():
            self.pad_warmup_after_id = None
            if self.controls_page() is not page:
                return
            end = time.perf_counter() + self.PAD_WARMUP_BUDGET
            for _ in steps:
                if time.perf_counter() >= end:
                    self.pad_warmup_after_id = self.root.after(1, step)
                    return

        self.pad_warmup_after_id = self.root.after(1, step)

    LOCK_POLL_MS = 150

    def watch_lock_lights(self):
        """While the Controls page is open, its keyboard's lock lights
        follow the real ones, even when they change outside the game."""
        after_id = getattr(self, 'lock_poll_after_id', None)
        if after_id is not None:
            try:
                self.root.after_cancel(after_id)
            except tk.TclError:
                pass
        self.lock_poll_after_id = None
        page = self.controls_page()
        if page is None:
            return
        if page.refresh_locks() and page.device == 'keyboard' and page.view == 'overview':
            self.render()
        self.lock_poll_after_id = self.root.after(self.LOCK_POLL_MS, self.watch_lock_lights)

    def apply_controls_action(self, action):
        menu = self.game_menu
        page = getattr(menu, 'controls_page', None)
        if action == 'controls':
            self.open_controls_page()
            return
        if page is None:
            return
        if action == 'controls_back':
            if menu.back() == 'close':
                self.close_game_menu()
                return
            menu.focus = next(index for index, item in enumerate(menu.items) if item.action == 'controls')
            menu.controls_page = None
        elif action == 'controls_saved':
            remember(keyboard_bindings=self.keyboard_bindings.to_saved(),
                     controller_bindings=self.controller_bindings.to_saved())
            self.warm_pad_drawing()   # the buttons moved light in their new colours
        elif action == 'controller_toggle':
            self.controller_enabled = page.controller_enabled
            remember(controller_enabled=self.controller_enabled)
            if not self.controller_enabled:
                self.release_all_pad_inputs()
        self.redraw_menu()   # the game stays as it was under the menu

    def redraw_save_menu(self):
        self.refresh_game_menu()
        # Drawn over in place, as redraw_screenshot_gallery draws its page.
        self.native_viewport = self.draw_screenshot_notice(
            self.game_menu.draw(self.screenshot_viewport, self.ui_font, in_place=True))
        self.present_viewport()

    def open_save_browser(self, load=False):
        direct = self.game_menu is None
        if self.game_menu is None:
            self.open_game_menu(render=False)
        parent = self.game_menu.return_to_menu if self.game_menu.page == 'saves' else self.game_menu.page == 'menu'
        self.dispose_screenshot_gallery()
        self.game_menu.show_page('saves')
        self.game_menu.return_to_menu = parent and not direct
        browser = self.new_save_browser(load)
        # The page a kept photo shows already, when it is this one (SavePageShown): it then
        # opens on that photo, drawn and written already. Writing all of it into the photo
        # took about 25 ms at 3440x1440, drawing it 15.
        self.game_menu.save_browser = next(
            (shown.browser for _, _, shown in self.spare_photos().values()
             if isinstance(shown, SavePageShown) and shown.menu is self.game_menu
             and same_save_page(shown.browser, browser)), browser)
        self.pause_resume_keys.update(self.window_keys_down)
        # From F1 the game is not drawn again under the page (as a page reached from F1).
        self.redraw_menu()

    def new_save_browser(self, load, *, slots=None):
        """The saves page's browser as it opens now, saving or loading (``load``)."""
        from pop2.save_slots import SAVE_DIRECTORY, SaveBrowser, SaveSlot, list_slots

        if slots is None:
            try:
                slots = list_slots(SAVE_DIRECTORY)
            except OSError:
                slots = ()
        if load:
            selected = max((i for i, slot in enumerate(slots) if slot.exists and not slot.error),
                           key=lambda i: slots[i].modified, default=0)
        else:
            selected = 0
        active_path = getattr(self, 'active_save_path', None)
        active_index = next((i for i, slot in enumerate(slots)
                             if slot.path == active_path and not slot.error), None)
        if active_index is not None:
            selected = active_index
        current = None
        if self.can_save_game():
            from pop2.save_game import capture

            document = capture(self.game)
            progress = document['resume']
            current = SaveSlot(SAVE_DIRECTORY, 'New save', level=self.game.level.number,
                               resume='Checkpoint' if progress['checkpoint'] else 'Level start',
                               capacity=progress['max_life'], document=document)
        browser = SaveBrowser(slots, 'load' if load else 'save', selected,
                              focus=100 + selected if load or active_index is not None else 29,
                              save_available=self.can_save_game(), current=current, active_path=active_path,
                              preview_provider=self.save_slot_preview, ground_cache=self.save_page_grounds())
        browser.ensure_visible(immediate=True)
        return browser

    def apply_save_action(self, action):
        from pop2.save_slots import SAVE_DIRECTORY, list_slots
        from pop2.save_game import read_document, save_name, write_save
        from uuid import uuid4

        browser = self.game_menu.save_browser
        if action == 'slot_save' and not browser.entry.exists:
            browser.edit_name('create')
            self.render()
            return
        if action in ('slot_load', 'slot_delete', 'slot_rename') and not browser.entry.exists:
            return
        path = browser.entry.path
        try:
            if action == 'slot_load':
                self.load_game_from(path, verify_copy=True)
                self.close_game_menu(resume=True)
                return
            if action == 'slot_delete':
                from pop2.ghost_files import forget_slot

                path.unlink()
                forget_slot(path)
                if path == getattr(self, 'active_save_path', None):
                    self.active_save_path = None
                browser.status = 'Save deleted'
            elif action == 'slot_rename':
                document = read_document(path)
                document['name'] = save_name(browser.draft)
                write_save(path, document)
                browser.status = 'Save renamed'
            else:
                if action == 'slot_create':
                    path = SAVE_DIRECTORY / (uuid4().hex + '.pop2save')
                self.save_game_to(path, save_name(browser.draft) if action == 'slot_create' else browser.entry.name)
                browser.status = 'Game saved'
            browser.slots = list_slots(SAVE_DIRECTORY)
            browser.active_path = getattr(self, 'active_save_path', None)
            browser.selected = next((i for i, slot in enumerate(browser.slots) if slot.path == path),
                                    max(0, min(browser.selected, len(browser.items) - 1)))
            browser.ensure_visible(immediate=True)
            browser.error = ''
            browser.editing = None
        except (OSError, ValueError) as error:
            browser.error = 'Could not ' + action[5:] + ' this save.'
            self.status.set(str(error))
        browser.confirmation = None
        browser.focus = 32 if browser.editing else 27
        self.pause_resume_keys.update(self.window_keys_down)
        self.render()

    def apply_save_move(self):
        """Keep the order the saves page shows now, after the player moved a save on it."""
        from pop2.save_slots import SAVE_DIRECTORY, list_slots, write_order

        browser = self.game_menu.save_browser
        path = browser.entry.path
        try:
            write_order(browser.slots, SAVE_DIRECTORY)
            browser.slots = list_slots(SAVE_DIRECTORY)
            browser.selected = next((i for i, slot in enumerate(browser.slots) if slot.path == path),
                                    max(0, min(browser.selected, len(browser.items) - 1)))
            browser.focus = 100 + browser.selected
            browser.ensure_visible()
        except OSError as error:
            browser.error = 'Could not keep this order.'
            self.status.set(str(error))
        self.redraw_save_menu()
        self.schedule_save_scroll()

    def play_menu_sound(self, kind):
        audio = getattr(self, 'audio', None)
        # Navigation ends a slider audition, even when returning to the paused menu.
        self.stop_volume_sample()
        if audio is not None and getattr(self, 'menu_sounds_enabled', True):
            audio.play_ui(kind)

    def menu_sound_target(self, menu, point=None):
        if menu.page == 'hall' and menu.hall_page is not None:
            hall = menu.hall_page
            if hall.stats:
                stats = hall.stats
                target = stats.focus if point is None else menu.hit(*point)
                if target is not None:
                    return id(menu), menu.page, stats.tab, stats.detail, stats.level, target
                return None
            if hall.speed.view:
                target = hall.speed.focus if point is None else menu.hit(*point)
                if target is None:
                    return None
                return id(menu), menu.page, hall.speed.view, hall.speed.page, target
            target = hall.focus if point is None else menu.hit(*point)
            if target is None:
                return None
            return (id(menu), menu.page, hall.tab, hall.page, hall.confirming, hall.keyboard,
                    hall.library.view, hall.library.tab, hall.library.page, target)
        page = getattr(menu, 'controls_page', None) if menu.page == 'controls' else None
        if page is not None:
            index = page.focus if point is None else page.hit(*point)
            if (index is None or index == 'up' and page.scroll == 0
                    or index == 'down' and page.scroll == page.max_scroll):
                return None
            return id(menu), menu.page, page.view, page.device, page.listening, index
        viewer = getattr(menu, 'cutscene_viewer', None) if menu.page == 'cutscenes' else None
        if viewer is not None:
            index = viewer.focus if point is None else viewer.hit(*point)
            if (index is None or index in (0, 1) and not viewer.unlocked
                    or index == 3 and viewer.scroll_target == 0
                    or index == 4 and viewer.scroll_target == viewer.max_scroll):
                return None
            return id(menu), menu.page, viewer.index, index
        gallery = getattr(menu, 'screenshot_gallery', None) if menu.page == 'screenshots' else None
        if gallery is not None:
            index = gallery.focus if point is None else gallery.hit(*point)
            if index is None or index == 13 and gallery.entry is None:
                return None
            return id(menu), menu.page, gallery.choosing, gallery.deleting, index
        browser = getattr(menu, 'save_browser', None) if menu.page == 'saves' else None
        index = ((browser.focus if browser is not None else menu.option_index if menu.dropdown else menu.focus)
                 if point is None else menu.hit(*point))
        if index is None:
            return None
        context = id(menu), menu.page, menu.dropdown
        if browser is not None:
            if index == 29 and not browser.save_available:
                return None
            if index >= 100 and (index >= 100 + len(browser.items)
                                 or not browser.items[index - 100].exists and not browser.save_available):
                return None
            if index == 27 and not browser.primary_enabled or index == 26 and not browser.entry.exists:
                return None
            return (*context, browser.selected, browser.confirmation, browser.editing, index)
        if menu.dropdown:
            return (*context, 'option', getattr(menu, 'dropdown_control', 0), index)
        if isinstance(menu, GameMenu) and menu.page == 'menu' and not menu.items[index].enabled:
            return None
        if isinstance(menu, DevelopmentMenu) and index not in menu.controls:
            return None
        if isinstance(menu, DevelopmentMenu) and menu.map_enabled and index == 4:
            room = menu.screen if point is None else menu.map_hit(*point)
            return (*context, 'room', menu.level_number, room) if room is not None else None
        return (*context, 'control', index)

    def menu_key_action(self, menu, event):
        fields = ('page', 'focus', 'dropdown', 'option_index', 'level_index', 'screen_index',
                  'screenshot_scale', 'music_source', 'potion_colors', 'discord_presence',
                  'display_filter', 'integer_scaling', 'preview_filter', 'preview_integer', 'shader_picker',
                  *(f'{kind}_volume' for kind in VOLUME_KINDS))
        def state():
            if menu.page == 'hall' and menu.hall_page is not None:
                return self.menu_sound_target(menu)
            browser = getattr(menu, 'save_browser', None)
            viewer = getattr(menu, 'cutscene_viewer', None) if menu.page == 'cutscenes' else None
            page = getattr(menu, 'controls_page', None) if menu.page == 'controls' else None
            return tuple(getattr(menu, name, None) for name in fields) + (
                (browser.selected, browser.focus, browser.mode, browser.confirmation) if browser else ()) + (
                (viewer.index, viewer.focus) if viewer else ()) + (
                (page.focus, page.view, page.device, page.listening) if page else ())

        before = state()
        if event.keysym in ('Return', 'KP_Enter', 'space') and self.menu_sound_target(menu) is not None:
            self.play_menu_sound('click')
        if isinstance(menu, GameMenu):
            if menu.page == 'hall' and menu.hall_page is not None:
                menu.hall_page.details_key = self.hall_details_key()
            action = menu.key(event.keysym, backwards=bool(event.state & 1),
                              char=getattr(event, 'char', ''), control=bool(event.state & 4))
        else:
            action = menu.key(event.keysym, backwards=bool(event.state & 1))
        if action == 'volume':
            kind = menu.items[menu.focus].volume
            self.apply_menu_volume(kind, keyboard=True)
            if kind == 'sound':
                menu.effect_preview_key = event.keysym
            return 'changed'
        if (event.keysym in ('Up', 'Down', 'Left', 'Right', 'Tab')
                and before != state()
                and self.menu_sound_target(menu) is not None):
            self.play_menu_sound('hover')
        return action

    def key_press_unrouted(self, event):
        alt = alt_pressed(event, self.window_keys_down)
        # Closing the host window must bypass intro, pause and menu filters.
        if event.keysym == "F4" and alt:
            self.exit_game()
            return "break"
        if event.keysym in EXTERNAL_CAPTURE_KEYS:
            # Windows Tk binds F10 to WinMenuKey even without a menu bar.
            # Stop that local menu action, not the OS/recorder's global hotkey.
            return "break"
        repeated = event.keysym in self.window_keys_down or (
            len(event.keysym) == 1 and event.keysym.swapcase() in self.window_keys_down)
        self.window_keys_down.add(event.keysym)
        if event.keysym == 'WatchDeath':
            if not repeated:
                self.watch_last_death()
            return 'break'
        if getattr(self, 'pending_save_load', None) is not None:
            if event.keysym not in self.pause_resume_keys and (
                    not repeated or event.keysym in ('Left', 'Right', 'Up', 'Down')):
                self.copy_challenge_key(self.copy_challenge, event.keysym)
            return 'break'
        if event.keysym == "F8":
            if not repeated and not alt and not event.state & (0x4 | 0x40):
                if (event.state & 0x1 and not self.paused and self.game_menu is None and self.dev_menu is None
                        and game_display(self)[0] != 'original'):
                    self.capture_screenshot(include_ui=True, defer=True)
                elif event.state & 0x1:
                    self.capture_screenshot(include_ui=True)
                else:
                    self.capture_screenshot()
            return "break"
        cycle_key = alt and event.state & 0x1 and not event.state & 0x40
        soundtrack_key = cycle_key and event.keysym.lower() == 'm'
        filter_key = cycle_key and event.keysym.lower() == 'f'
        if (getattr(self, 'cutscene_replay', None) is not None and not (soundtrack_key or filter_key)
                and self.cutscene_replay_key(event, repeated, alt)):
            return 'break'
        gallery = getattr(getattr(self, 'game_menu', None), 'screenshot_gallery', None)
        if self.game_menu is not None and self.game_menu.page == 'screenshots' and gallery is not None and gallery.choosing:
            if repeated and event.keysym in ('Return', 'KP_Enter', 'space') and gallery.focus != 40:
                return 'break'
            if repeated and event.keysym in ('Return', 'KP_Enter'):
                return 'break'
            if gallery.commit_key is not None:
                return 'break'
            if event.keysym == 'F2' and not repeated:
                self.toggle_screenshot_menu(event)
                return 'break'
            if alt:
                return 'break'
            key, control = event.keysym.lower(), bool(event.state & 4)
            if gallery.focus == 40 and control and key in ('c', 'x', 'v'):
                start, end = sorted((gallery.caret, gallery.anchor))
                try:
                    if key == 'v':
                        gallery.edit_text('', self.root.clipboard_get())
                    elif start != end:
                        self.root.clipboard_clear()
                        self.root.clipboard_append(gallery.draft[start:end])
                        if key == 'x':
                            gallery.edit_text('Delete')
                except tk.TclError:
                    pass
                action = 'changed'
            else:
                action = self.game_menu.key(event.keysym, bool(event.state & 1),
                                            getattr(event, 'char', ''), control)
            self.apply_game_action(action)
            if event.keysym == 'Escape':
                self.pause_resume_keys.add('Escape')
            return 'break'
        hall = getattr(self.game_menu, 'hall_page', None) if self.game_menu is not None else None
        if hall is not None and self.game_menu.page == 'hall' and (hall.editing or hall.confirming):
            # Typing the name: letters are text, not commands (GetHallOfFameName 2:2220).
            if alt or repeated and event.keysym in ('Return', 'KP_Enter', 'space', 'Escape'):
                return 'break'
            control = bool(event.state & 4)
            if event.keysym in ('Return', 'KP_Enter', 'space', 'Escape'):
                self.play_menu_sound('click')
            if hall.editing and control and event.keysym.lower() in ('a', 'v'):
                if not hall.keyboard:
                    hall.focus = 'name'
                if event.keysym.lower() == 'a':
                    hall.selected_name = bool(hall.draft)
                else:
                    try:
                        hall.edit_text('', self.root.clipboard_get())
                    except tk.TclError:
                        pass
                self.redraw_menu()
                return 'break'
            self.apply_game_action(self.game_menu.key(
                event.keysym, bool(event.state & 1), getattr(event, 'char', ''), control))
            if event.keysym == 'Escape':
                self.pause_resume_keys.add('Escape')
            return 'break'
        if (self.game_menu is not None and self.game_menu.page == 'saves'
                and self.game_menu.save_browser.editing):
            browser = self.game_menu.save_browser
            if alt:
                return 'break'
            char = getattr(event, 'char', '')
            control = bool(event.state & 4)
            key = event.keysym.lower()
            if control and key in ('c', 'x', 'v'):
                start, end = sorted((browser.anchor, browser.caret))
                try:
                    if key == 'v':
                        browser.edit_text('', self.root.clipboard_get())
                    elif start != end:
                        self.root.clipboard_clear()
                        self.root.clipboard_append(browser.draft[start:end])
                        if key == 'x':
                            browser.edit_text('Delete')
                except tk.TclError:
                    pass
                action = 'changed'
            else:
                action = self.game_menu.key(event.keysym, bool(event.state & 1),
                                            '' if control else char, control)
            self.apply_game_action(action)
            return 'break'
        if event.keysym == "F2":
            if not repeated:
                self.toggle_screenshot_menu(event)
                self.play_menu_sound('click')
            return "break"
        if event.keysym == "F5" or event.keysym == "F3" and not self.development_available():
            return "break"
        if event.keysym == "F3":
            if not repeated:
                self.open_dev_mode(event)
                self.play_menu_sound('click')
            return "break"
        if (self.paused and self.gameplay_controls_available()
                and event.keysym in PAUSE_GAMEPLAY_KEYS
                and (repeated or not is_resume_key(event, self.window_keys_down))):
            self.record_paused_key(event, True)
        if event.keysym in self.pause_resume_keys:
            return "break"
        fullscreen_key = event.keysym == "Return" and alt
        if fullscreen_key:
            if repeated:
                return "break"
            self.pause_resume_keys.add(event.keysym)
            return None
        if event.keysym == "F1":
            if not repeated:
                self.open_game_menu()
                self.play_menu_sound('click')
            return "break"
        if (event.keysym.lower() == 't' and alt and event.state & 0x1
                and not event.state & (0x4 | 0x40)):
            if (not repeated and getattr(self, 'god_mode', False) and not self.paused
                    and self.game_menu is None and self.dev_menu is None
                    and self.gameplay_controls_available()):
                self.god_mode_add_health()
            return 'break'
        if filter_key:
            if not repeated:
                self.next_display_filter(-1 if event.state & 0x4 else 1)
            return 'break'
        if soundtrack_key:
            if not repeated:
                # With Ctrl too, the one before. The menus drawn again show it too.
                self.next_music_source(-1 if event.state & 0x4 else 1)
            return 'break'
        command = {"n": "confirm_new", "r": "restart", "t": "sound", "m": "music", "g": "timer_ghost",
                   "a": "ambience", "s": "save", "o": "open", "l": "open", "h": "hall", "v": "about",
                   "c": "cutscenes", "k": "controls", "p": "options", "q": "quit"}.get(
                       event.keysym.lower()) if alt and not event.state & (0x4 | 0x40) else None
        if command is not None:
            if (command == 'timer_ghost' and not self.gameplay_controls_available()
                    and not (self.game_menu is not None and self.game_menu.page == 'options')):
                return 'break'
            confirming_save = (self.game_menu is not None and self.game_menu.page == 'saves'
                               and self.game_menu.save_browser.confirmation is not None)
            if not repeated and not confirming_save and self.shortcut_page_shown(command):
                self.close_shortcut_page()
                self.pause_resume_keys.add(event.keysym)
            elif not repeated and not confirming_save and (self.game_menu is None or self.game_menu.page != "confirm"):
                if command == "restart" and self.gameplay_controls_available():
                    self.apply_game_action(command, preserve_controls=True)
                else:
                    self.apply_game_action(command)
                self.pause_resume_keys.add(event.keysym)
            return "break"
        if self.game_menu is not None:
            if event.keysym == "Escape":
                return self.escape_key(event)
            if alt or event.state & (0x4 | 0x40):
                return "break"
            # Holding C to dismiss a film must not switch it back on when
            # the keyboard focus returns to the underlying replay.
            if repeated and (event.keysym in ("Return", "KP_Enter", "space")
                             or hall is not None and not hall.speed.view and event.keysym.lower() in ('e', 'f', 'n')
                             or hall is not None and hall.speed.view == 'watch' and event.keysym.lower() == 'c'):
                return "break"
            page = self.game_menu.page
            self.apply_game_action(self.menu_key_action(self.game_menu, event))
            if self.game_menu is None or self.game_menu.page != page:
                self.pause_resume_keys.update(self.window_keys_down)
            return "break"
        if self.dev_menu is None:
            challenge = getattr(self, "copy_challenge", None)
            if challenge is not None:
                if not repeated or event.keysym in ('Left', 'Right', 'Up', 'Down'):
                    self.copy_challenge_key(challenge, event.keysym)
                return "break"
            if self.paused and event.keysym not in ("Escape", "F2", "F3") and not fullscreen_key:
                if is_resume_key(event, self.window_keys_down):
                    self.set_paused(False)
                    gameplay = self.gameplay_controls_available()
                    self.pause_resume_keys.update(
                        self.window_keys_down - PAUSE_GAMEPLAY_KEYS if gameplay else self.window_keys_down)
                    if gameplay and event.keysym in PAUSE_GAMEPLAY_KEYS:
                        return None
                return "break"
            if getattr(self, "intro", None) is not None:
                if event.keysym == "Escape":
                    return None
                if (not repeated and not alt and not event.state & (0x4 | 0x40)
                        and (event.keysym == "space" or (getattr(self, "attract_stage", None) == "credits"
                             and is_resume_key(event, self.window_keys_down)))):
                    self.finish_intro()
                return "break"
            if getattr(self, "demo", None) is not None:
                if event.keysym == "Escape":
                    return None
                if not repeated and not alt and is_resume_key(event, self.window_keys_down):
                    self.finish_intro()
                return "break"
            if (not self.paused and self.death.counter >= 0
                    and event.keysym not in ("F2", "F3", "Alt_L", "Alt_R")
                    and not fullscreen_key):
                if not repeated and (event.keysym == 'Escape'
                                     or is_resume_key(event, self.window_keys_down)):
                    self.restart_after_death(preserve_controls=True)
                return "break"
            if (event.keysym == 'space' and not alt and not event.state & (0x4 | 0x40)
                    and self.gameplay_controls_available()
                    and (show_time := getattr(self, 'show_remaining_time', None)) is not None):
                if not repeated:
                    show_time()
                return 'break'
            minute_delta = (1 if event.keysym in ('plus', 'KP_Add')
                            or getattr(event, 'char', '') == '+' else
                            -1 if event.keysym in ('minus', 'KP_Subtract')
                            or getattr(event, 'char', '') == '-' else None)
            if (minute_delta is not None and getattr(self, 'god_mode', False)
                    and not alt and not event.state & (0x4 | 0x40)
                    and self.gameplay_controls_available() and self.combat is not None
                    and self.combat.player.alive):
                # Let Tk's ordinary held-key repeat adjust the clock rapidly.
                self.god_mode_adjust_minutes(minute_delta)
                return 'break'
            if (event.keysym.lower() == 'k' and getattr(self, 'god_mode', False)
                    and not self.paused and self.gameplay_controls_available()
                    and self.combat is not None and self.combat.player.alive
                    and not alt and not event.state & (0x1 | 0x4 | 0x40)):
                if not repeated:
                    self.combat.kill_room_enemies(self.room_id)
                    self.render()
                return 'break'
            return None
        if event.keysym == "Escape":
            return self.escape_key(event)
        if repeated and event.keysym in ("Return", "KP_Enter", "space"):
            return "break"
        self.apply_dev_action(self.menu_key_action(self.dev_menu, event))
        if self.dev_menu is None:
            self.pause_resume_keys.add(event.keysym)
        return "break"

    def key_release_unrouted(self, event):
        if event.keysym in EXTERNAL_CAPTURE_KEYS:
            return "break"
        self.window_keys_down.discard(event.keysym)
        menu = getattr(self, 'game_menu', None)
        if event.keysym == getattr(menu, 'effect_preview_key', None):
            menu.effect_preview_key = None
            if menu.page == 'sound' and menu.items[menu.focus].volume == 'sound':
                self.play_volume_sample('sound')
        released = {event.keysym}
        if len(event.keysym) == 1:
            released.add(event.keysym.swapcase())
            self.window_keys_down.discard(event.keysym.swapcase())
        if self.paused and self.gameplay_controls_available() and event.keysym in PAUSE_GAMEPLAY_KEYS:
            self.record_paused_key(event, False)
            self.pause_resume_keys.difference_update(released)
            return "break"
        if event.keysym == "F3":
            self.dev_toggle_held = False
        elif event.keysym == "Escape":
            self.escape_release(event)
        if released.intersection(self.pause_resume_keys):
            self.pause_resume_keys.difference_update(released)
            return "break"
        # A keypad modifier is delivered as the left key. Let the right
        # Shift or Ctrl keep the same action held, and vice versa.
        if any(event.keysym in pair and not self.window_keys_down.isdisjoint(pair)
               for pair in MODIFIER_KEYS.values()):
            return "break"
        if self.modal_open():
            return "break"
        if getattr(self, "intro", None) is not None or getattr(self, "demo", None) is not None:
            return "break"
        return None

    def copy_challenge_key(self, challenge, key):
        """Port extension: arrows/Enter (and a controller) pick a symbol too."""
        if self.paused or not getattr(challenge, 'input_ready', True):
            return
        if key in ('Left', 'Right', 'Up', 'Down'):
            if challenge.focus is None:
                challenge.focus = 0
            else:
                column, row = challenge.focus % 5, challenge.focus // 5
                column = (column + {'Left': -1, 'Right': 1}.get(key, 0)) % 5
                row = (row + {'Up': -1, 'Down': 1}.get(key, 0)) % 2
                challenge.focus = row * 5 + column
            self.render()
        elif key in ('Return', 'KP_Enter', 'space') and challenge.focus is not None:
            challenge.choose(challenge.focus)
            self.last_copy_at = time.perf_counter()
            self.resolve_copy_challenge()
            self.render()

    @staticmethod
    def dev_map_placement(width, height):
        """(units across, size, position) of the F3 map page in a window of this size.

        A window wider than 4:3 gets a page as wide as itself, one unit as wide
        as it is tall, so that the map grows into the width; a narrower one
        keeps the classic 510-unit page fitted as the game is.
        """
        width, height = max(1, width), max(1, height)
        if width * 384 <= height * 510:
            return (510, *fit_viewport(width, height))
        units = max(510, int(width * 384 / height))
        size = (min(width, round(units * height / 384)), height)
        return units, size, ((width - size[0]) // 2, 0)

    def dev_pointer(self, event):
        if hasattr(self, 'active_cutscene_gallery') and self.active_cutscene_gallery() is not None:
            return menu_viewport_point(
                event.x, event.y, self.canvas.winfo_width(), self.canvas.winfo_height())
        menu = getattr(self, 'game_menu', None)
        page = getattr(menu, 'page', None)
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        wide = (menu.save_browser if page == 'saves' else
                getattr(menu, 'screenshot_gallery', None) if page == 'screenshots' else None)
        if wide is not None:
            spread, shift = wide.wide_layout(width, height)
            if spread:   # the wide page uses the whole window; its panel starts `shift` units in
                point = menu_viewport_point(event.x, event.y, width, height)
                return None if point is None else (point[0] - shift, point[1])
        dev = getattr(self, 'dev_menu', None)
        if dev is not None and dev.map_enabled and dev.map_width != 510:
            _units, size, (left, top) = self.dev_map_placement(width, height)
            if not (left <= event.x < left + size[0] and top <= event.y < top + size[1]):
                return None
            return (1 + (event.x - left) * dev.map_width / size[0],
                    (event.y - top) * VISIBLE_SIZE[1] / size[1])
        return viewport_point(event.x, event.y, width, height, integer=game_display(self)[1])

    def dev_click(self, event, *, double=False):
        if (self.retry_replay_visible and getattr(event, 'num', 1) == 1
                and self.hit_retry_replay(event)):
            self.watch_last_death()
            return 'break'
        if getattr(self, 'cutscene_replay', None) is not None:
            # One click on a card starts its film. The second press of a
            # double click made out of habit must not pause it at once.
            fresh = time.perf_counter() - self.cutscene_replay.started_at < 0.5
            if getattr(event, 'num', 1) == 1 and not fresh:
                point = self.dev_pointer(event)
                if point is not None and not self.begin_cutscene_seek(point):
                    self.pause_cutscene_replay(not self.cutscene_replay.paused)
            return 'break'
        if not self.modal_open():
            return "break" if self.paused else None
        button = getattr(event, "num", 1)
        if button != 1:
            menu = self.game_menu
            if button == 3 and menu is not None and menu.page == 'hall' and menu.hall_page is not None:
                point = self.dev_pointer(event)
                if point is not None:
                    active = menu.hall_page.stats or menu.hall_page.speed
                    action = active.reverse_cycle(menu.hit(*point))
                    if action is not None:
                        self.play_menu_sound('click')
                        self.apply_game_action(action)
                        self.pause_resume_keys.update(self.window_keys_down)
            return "break"
        point = self.dev_pointer(event)
        if point is not None:
            if self.game_menu is not None:
                if (self.game_menu.page == 'cutscenes'
                        and self.game_menu.cutscene_viewer.begin_drag(*point)):
                    return 'break'
                gallery = self.game_menu.screenshot_gallery if self.game_menu.page == 'screenshots' else None
                if gallery is not None:
                    gallery.begin_drag(*point)
                self.save_scroll_dragging = (self.game_menu.page == 'saves'
                    and self.game_menu.save_browser.hit(*point) == 24)
                if self.game_menu.page == 'saves':
                    self.game_menu.save_browser.begin_move(*point, double=double)
                self.screenshot_scroll_dragging = (self.game_menu.page == 'screenshots'
                    and self.game_menu.screenshot_gallery is not None
                    and self.game_menu.screenshot_gallery.hit(*point) == 14)
                click_target = self.menu_sound_target(self.game_menu, point)
                if self.game_menu.page == 'hall':
                    action = self.game_menu.click(*point, font=self.ui_font, double=double)
                else:
                    action = self.game_menu.click(*point)
                slider = self.game_menu.volume_drag
                if slider in ('music', 'sound'):
                    # Restart on each press, but let drag updates keep the sample playing.
                    self.stop_volume_sample()
                    if action == 'changed':  # A new level gets its preview in apply_menu_volume.
                        self.play_volume_sample(slider)
                if click_target is not None and self.game_menu.volume_drag is None:
                    self.play_menu_sound('click')
                self.apply_game_action(action)
                self.pause_resume_keys.update(self.window_keys_down)
            elif getattr(self, "copy_challenge", None) is not None:
                if not self.paused and getattr(self.copy_challenge, 'input_ready', True):
                    # The original tracks GetMouse while StillDown is true.
                    self.copy_pointer_held = True
                    focus = self.copy_challenge.hit(*point)
                    if self.copy_challenge.focus != focus:
                        self.copy_challenge.focus = focus
                        self.render()
            else:
                if self.menu_sound_target(self.dev_menu, point) is not None:
                    self.play_menu_sound('click')
                self.apply_dev_action(self.dev_menu.click(*point))
        return "break"

    def dev_double_click(self, event):
        viewer = self.active_cutscene_gallery() if hasattr(self, 'active_cutscene_gallery') else None
        if viewer is None:
            return self.dev_click(event, double=True)
        point = self.dev_pointer(event)
        if point is not None:
            action = viewer.double_click(*point)
            if action == 'cutscene_play':
                self.play_menu_sound('click')
            self.apply_game_action(action)
            self.pause_resume_keys.update(self.window_keys_down)
        return 'break'

    def cutscene_pointer(self, event):
        point = self.dev_pointer(event)
        if point is None and self.cutscene_replay.dragging:
            # A drag started on the track can end in a side gutter or outside
            # the canvas. Keep its horizontal coordinate until release.
            size, origin = fit_viewport(self.canvas.winfo_width(), self.canvas.winfo_height(),
                                        integer=game_display(self)[1])
            return 1 + (event.x - origin[0]) * VISIBLE_SIZE[0] / size[0], -1
        return point

    def dev_release(self, event):
        film = getattr(self, 'cutscene_replay', None)
        if film is not None and film.bar is not None:
            if film.dragging and getattr(event, 'num', 1) == 1:
                self.release_cutscene_seek(self.cutscene_pointer(event))
            return 'break'
        if getattr(event, 'num', 1) == 1 and self.release_replay_seek(event):
            return 'break'
        page = self.controls_page()
        if page is not None and page.scroll_grab is not None and getattr(event, 'num', 1) == 1:
            if page.release_scroll():
                self.redraw_menu()
            return 'break'
        viewer = self.active_cutscene_gallery() if hasattr(self, 'active_cutscene_gallery') else None
        if viewer is not None and viewer.drag is not None and getattr(event, 'num', 1) == 1:
            point = self.dev_pointer(event)
            action = viewer.end_drag(*(point if point is not None else (-1, -1)))
            if action == 'cutscene_play':
                self.play_menu_sound('click')
            self.apply_game_action(action)
            self.set_window_cursor('')
            return 'break'
        gallery = getattr(getattr(self, 'game_menu', None), 'screenshot_gallery', None)
        if gallery is not None and gallery.drag_target is not None and getattr(event, 'num', 1) == 1:
            point = self.dev_pointer(event)
            self.apply_game_action(gallery.release_drag(*(point if point is not None else (-1, -1))))
            self.set_window_cursor('')
            return 'break'
        if getattr(self, 'screenshot_scroll_dragging', False):
            self.screenshot_scroll_dragging = False
            return 'break'
        if getattr(self, 'save_scroll_dragging', False):
            self.save_scroll_dragging = False
            return 'break'
        if getattr(getattr(self, 'game_menu', None), 'volume_drag', None) is not None:
            if getattr(event, 'num', 1) != 1:
                return 'break'
            self.game_menu.volume_drag = None
            return 'break'
        browser = getattr(getattr(self, 'game_menu', None), 'save_browser', None)
        if browser is not None and browser.held is not None and getattr(event, 'num', 1) == 1:
            moved = browser.moving
            action = browser.end_move(self.dev_pointer(event))
            if action == 'slot_load':
                self.apply_game_action(action)
                return 'break'
            if moved:
                self.set_window_cursor('')
                if action == 'slot_move':
                    self.apply_save_move()
                else:
                    self.redraw_save_menu()
                return 'break'
        challenge = getattr(self, "copy_challenge", None)
        if challenge is None:
            self.copy_pointer_held = False
            return None
        if getattr(event, "num", 1) != 1:
            return "break"
        if not self.copy_pointer_held:
            return "break"
        self.copy_pointer_held = False
        point = self.dev_pointer(event)
        symbol = challenge.hit(*point) if point is not None else None
        if not self.paused and symbol is not None and getattr(challenge, 'input_ready', True):
            challenge.choose(symbol)
            self.last_copy_at = time.perf_counter()
            self.resolve_copy_challenge()
            self.render()
        elif challenge.focus is not None:
            challenge.focus = None
            self.render()
        return "break"

    def release_replay_seek(self, event=None, *, pause=False):
        hall = getattr(getattr(self, 'game_menu', None), 'hall_page', None)
        if hall and hall.speed.view == 'watch' and hall.speed.ghost.viewer.dragging:
            viewer = hall.speed.ghost.viewer
            if pause and viewer.panel is not None:
                return False
            point = None
            if viewer.panel is None and hasattr(event, 'x') and hasattr(event, 'y'):
                point = self.dev_pointer(event)
            before = viewer.position, viewer.playing
            viewer.end_seek(point[0] if point else None, pause=pause)
            if before != (viewer.position, viewer.playing):
                self.redraw_menu()
            self.schedule_route_viewer(viewer)
            return True
        return False

    def dev_hover(self, event):
        if self.retry_replay_visible:
            hovered = self.hit_retry_replay(event)
            if self.retry_replay_hovered != hovered:
                self.retry_replay_hovered = hovered
                self.set_window_cursor('hand2' if hovered else '')
                self.render()
            return 'break'
        page = self.controls_page()
        if page is not None and page.scroll_grab is not None:
            if not getattr(event, 'state', 0x100) & 0x100:
                if page.release_scroll():
                    self.redraw_menu()
            else:
                point = self.dev_pointer(event)
                if point is not None and page.drag_scroll(point[1]):
                    self.redraw_menu()
                return 'break'
        viewer = self.active_cutscene_gallery() if hasattr(self, 'active_cutscene_gallery') else None
        if viewer is not None and viewer.drag is not None:
            point = self.dev_pointer(event)
            if point is not None and viewer.move_drag(point[0]):
                self.set_window_cursor('fleur')
                self.redraw_cutscene_gallery()
            return 'break'
        if getattr(self, 'cutscene_replay', None) is not None:
            if self.cutscene_replay.bar is not None:
                self.move_cutscene_pointer(self.cutscene_pointer(event), getattr(event, 'state', 0x100) & 0x100)
            return 'break'
        gallery = getattr(getattr(self, 'game_menu', None), 'screenshot_gallery', None)
        if gallery is not None and gallery.drag_target is not None:
            point = self.dev_pointer(event)
            before = gallery.dragging, gallery.hovered
            if gallery.move_drag(*(point if point is not None else (-1, -1))):
                self.set_window_cursor('hand2' if gallery.hovered == 13 else 'fleur')
                # A step that only carries the picture moves its own canvas item;
                # starting, or reaching or leaving the delete button, redraws the page.
                if before != (True, gallery.hovered) or not self.move_screenshot_held(gallery):
                    self.redraw_screenshot_gallery()
                self.schedule_screenshot_gallery()
            return 'break'
        if getattr(self, 'screenshot_scroll_dragging', False) and self.game_menu is not None:
            gallery = self.game_menu.screenshot_gallery
            point = self.dev_pointer(event)
            if gallery is not None and point is not None and not gallery.choosing and not gallery.deleting:
                gallery.scroll_target = max(0, min(gallery.max_scroll, gallery.max_scroll *
                    (point[1] - gallery.LIST[1]) / (gallery.LIST[3] - gallery.LIST[1])))
                self.redraw_screenshot_gallery()
                self.schedule_screenshot_gallery()
            return 'break'
        menu = getattr(self, 'game_menu', None)
        hall = getattr(menu, 'hall_page', None)
        if hall and hall.speed.view == 'watch' and hall.speed.ghost.viewer.dragging:
            if not getattr(event, 'state', 0x100) & 0x100:
                self.release_replay_seek()
            else:
                point = self.dev_pointer(event)
                if point:
                    viewer = hall.speed.ghost.viewer
                    if hasattr(viewer.panel, 'drag'):
                        viewer.panel.drag(point[0])
                        # A trim read can finish after the pointer stops but
                        # before the mouse button comes up.
                        self.schedule_route_viewer(viewer)
                    else:
                        viewer.drag_to(self.root, point[0])
                    self.redraw_menu()
            return 'break'
        if getattr(menu, 'volume_drag', None) is not None and not getattr(event, 'state', 0x100) & 0x100:
            menu.volume_drag = None   # let go where its release did not reach the window
        if getattr(menu, 'volume_drag', None) is not None:
            # A slider's knob held: it follows the pointer, heard at its new volume.
            point = self.dev_pointer(event)
            if point is not None and menu.drag_volume(point[0]) == 'volume':
                self.apply_menu_volume(menu.volume_drag, dragging=True)
                self.redraw_menu()
            return 'break'
        browser = getattr(getattr(self, 'game_menu', None), 'save_browser', None)
        if browser is not None and browser.held is not None and self.game_menu.page == 'saves':
            point = self.dev_pointer(event)
            if point is not None and browser.move_held(*point):
                self.set_window_cursor('fleur')
                self.redraw_save_menu()
                self.schedule_save_scroll()   # held at the list's top or foot, it scrolls
            return 'break'
        if (getattr(self, 'save_scroll_dragging', False) and self.game_menu is not None
                and self.game_menu.page == 'saves'):
            point = self.dev_pointer(event)
            if point is not None:
                browser = self.game_menu.save_browser
                browser.scroll_target = max(0, min(browser.max_scroll, browser.max_scroll *
                    (point[1] - browser.LIST[1]) / (browser.LIST[3] - browser.LIST[1])))
                self.schedule_save_scroll()
            return 'break'
        challenge = getattr(self, "copy_challenge", None)
        if challenge is not None and not (self.game_menu is not None and self.game_menu.page == 'cutscenes'):
            if not self.copy_pointer_held or self.paused:
                return
            point = self.dev_pointer(event)
            focus = challenge.hit(*point) if point is not None else None
            if challenge.focus != focus:
                challenge.focus = focus
                self.render()
            return
        menu = self.game_menu or self.dev_menu
        if menu is not None:
            point = self.dev_pointer(event)
            target = self.menu_sound_target(menu, point if point is not None else (-1, -1))
            if target is not None and target != getattr(self, 'ui_hover_target', None):
                self.play_menu_sound('hover')
            self.ui_hover_target = target
            if menu.hover(*(point if point is not None else (-1, -1))):
                if menu is self.dev_menu:
                    self.redraw_dev_menu()
                elif hall and hall.speed.view == 'watch' and hall.speed.ghost.viewer.preview.target:
                    # Coalesce mouse motion with playback rather than redrawing for every pixel.
                    self.schedule_route_viewer(hall.speed.ghost.viewer)
                elif menu.page == 'saves':
                    self.redraw_save_menu()
                elif menu.page == 'screenshots' and menu.screenshot_gallery is not None:
                    self.redraw_screenshot_gallery()
                elif menu.page == 'cutscenes':
                    self.redraw_cutscene_gallery()
                else:
                    self.redraw_menu()
            if menu is self.game_menu and menu.page == 'cutscenes':
                self.set_window_cursor('hand2' if target is not None else '')
            if menu is self.dev_menu:
                hovered = menu.hovered_screen if menu.map_enabled else None
                self.set_window_cursor('hand2' if hovered is not None and not menu.dropdown else '')
            elif menu.page == 'saves':
                self.set_window_cursor('hand2' if menu.save_browser.hovered == 25 else '')

    def set_window_cursor(self, cursor):
        """Show the pointer as ``cursor`` over the window ('' the arrow, 'none' hidden).
        It is the toplevel's cursor, which the canvas and the windows over it show, having
        none of their own: configuring the canvas, even with the cursor it had, made Tk
        paint all of it again, about 8 ms at 3440x1440 (at times 30-70) for each option
        the pointer reached or left where the cursor changes."""
        root = self.root
        if str(root.cget('cursor')) != cursor:
            root.configure(cursor=cursor)
            refresh_pointer(root)   # on the screen now, not when the pointer next moves

    def screenshot_gallery_placement(self, gallery, width, height):
        """The page fits the window independently of the picture behind it."""
        if gallery.wide_layout(width, height)[0]:
            return fit_menu_viewport(width, height)
        return fit_viewport(width, height)

    def show_screenshot_held(self, gallery, size, position):
        """Show the picture being dragged in a canvas item of its own over the page,
        or take it away when nothing is dragged."""
        profile = game_display(self)[0]
        held = gallery.held_overlay(size, coverage=screen_filter(profile)) if gallery is not None else None
        if held is None:
            self.hide_screenshot_held()
            return
        picture, (x, y) = held
        place = float(position[0] + x), float(position[1] + y)
        shown = getattr(self, 'screenshot_held', None)
        phase = (profile, x, y, size[1]) if screen_filter(profile) else None
        if shown is None or shown[2] is not picture:
            photo = ImageTk.PhotoImage(display_page(self, picture, (x, y), size[1]), master=self.canvas)
            if shown is None:
                item = self.canvas.create_image(*place, image=photo, anchor='nw')
            else:
                item = shown[0]
                self.canvas.itemconfigure(item, image=photo)
            self.screenshot_held = item, photo, picture, phase
        elif shown[3] != phase:
            shown[1].paste(display_page(self, picture, (x, y), size[1]))
            self.screenshot_held = *shown[:3], phase
        item = self.screenshot_held[0]
        if tuple(self.canvas.coords(item)) != place:
            self.canvas.coords(item, *place)

    def hide_screenshot_held(self):
        shown = getattr(self, 'screenshot_held', None)
        self.screenshot_held = None
        if shown is not None:
            try:
                self.canvas.delete(shown[0])
            except tk.TclError:
                pass

    @staticmethod
    def screenshot_lava_region(gallery, size):
        """The delete button, its hover label and where a dropped picture falls into the
        lava and burns, in the pixels of the page's picture."""
        delete = gallery.DELETE
        fall = (delete[0] - 8, delete[1] - 48, delete[2] + 8, delete[3] + 2)
        rects = [gallery.pixel_rect(rect, size) for rect in (delete, gallery.hint_rect, fall)]
        return (max(0, min(rect[0] for rect in rects)), max(0, min(rect[1] for rect in rects)),
                min(size[0], max(rect[2] for rect in rects) + 1), min(size[1], max(rect[3] for rect in rects) + 1))

    def show_screenshot_lava(self, frame, region, position, refresh):
        """Show the page's delete button and its label in a small canvas item of their own,
        just over the page. The lava changes twelve times a second and the label comes and
        goes with the pointer: each copy into the page's photo made Tk look over all of
        that photo again (2 ms at 3440x1440); in this one it looks over only these pixels.
        ``refresh`` is true to show all of the region again, or the boxes of the page that
        changed in it."""
        shown = getattr(self, 'screenshot_lava', None)
        if region[0] >= region[2] or region[1] >= region[3]:
            self.hide_screenshot_lava()
            return
        place = float(position[0] + region[0]), float(position[1] + region[1])
        if shown is None or shown[2] != region:
            pixels = display_page(self, frame.crop(region), region[:2], frame.height)
            photo = ImageTk.PhotoImage(pixels.convert('RGB'), master=self.canvas)
            if shown is None:
                item = self.canvas.create_image(*place, image=photo, anchor='nw')
                self.canvas.tag_raise(item, self.canvas.find_all()[0])   # under the held picture
            else:
                item = shown[0]
                self.canvas.itemconfigure(item, image=photo)
            self.screenshot_lava = item, photo, region
        elif refresh:
            for box in ([region] if refresh is True else refresh):
                box = (max(box[0], region[0]), max(box[1], region[1]), min(box[2], region[2]), min(box[3], region[3]))
                if box[0] < box[2] and box[1] < box[3]:
                    pixels = display_page(self, frame.crop(box), box[:2], frame.height)
                    put_patch(shown[1], pixels, box[0] - region[0], box[1] - region[1])
        item = self.screenshot_lava[0]
        if tuple(self.canvas.coords(item)) != place:
            self.canvas.coords(item, *place)

    def hide_screenshot_lava(self):
        shown = getattr(self, 'screenshot_lava', None)
        self.screenshot_lava = None
        if shown is not None:
            try:
                self.canvas.delete(shown[0])
            except tk.TclError:
                pass

    def move_screenshot_held(self, gallery):
        """Carry the dragged picture to the pointer without redrawing the page under it;
        false when the page on screen is not the one it was shown over."""
        presented = getattr(self, 'screenshot_gallery_frame', None)
        if presented is None or presented[0] is not gallery or getattr(self, 'screenshot_held', None) is None:
            return False
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if width <= 1 or height <= 1:
            width, height = VISIBLE_SIZE[0] * 2, VISIBLE_SIZE[1] * 2
        size, position = self.screenshot_gallery_placement(gallery, width, height)
        if (size, position) != presented[5]:
            return False
        self.show_screenshot_held(gallery, size, position)
        return True

    def draw_dev_page(self, viewport):
        # The map fills its page. Only the tools panel lets the game show
        # through, including the translucent veil and edges of its frame.
        profile, integer = game_display(self, background=True)
        # A preset may warp both layers. At the same scale the opaque
        # composite can go through the chain once, just like F1.
        self.dev_layered = (not self.dev_menu.map_enabled
                            and (integer or profile != 'original' and not profile.startswith('slang:')))
        if self.dev_layered:
            viewport = Image.new('RGBA', viewport.size)
        return self.dev_menu.draw(viewport, self.ui_font)

    def redraw_dev_menu(self):
        # F3 pauses the world; pointer changes only need the frozen picture under the menu.
        self.menu_redrawn_at = time.perf_counter()
        underlay = self.kept_menu_underlay()
        menu_theme.forget_drawn_frame()
        self.native_viewport = self.draw_screenshot_notice(
            self.draw_dev_page(self.screenshot_viewport if underlay is None else underlay))
        self.menu_frame = menu_theme.drawn_frame()
        self.present_viewport()

    def kept_menu_underlay(self):
        """The game's picture under the open menu as the last render() drew it, while it still
        holds: the game is paused, so its world has not moved, and no other picture was shown
        since. Unlike the captures' picture (screenshot_viewport), it has no prompt to restart."""
        kept = getattr(self, 'menu_underlay', None)
        if (kept is None or not getattr(self, 'paused', False) or kept[1] is not self.screenshot_viewport
                or (getattr(self, 'dev_menu', None) is None and getattr(self, 'game_menu', None) is None)
                or getattr(self, 'cutscene_replay', None) is not None):
            return None
        return kept[0]

    def redraw_menu(self):
        """Show again a menu of which only the focus or the page changed (the pointer or the
        keys moved over it, a page led to another): over the game's picture kept under it.
        Drawing the game again took 2-4 ms of each step, whatever the window's size."""
        self.menu_redrawn_at = time.perf_counter()
        page = self.controls_page()
        if page is not None and page.scrolling:
            self.schedule_key_scroll(page)
        underlay = self.kept_menu_underlay()
        if underlay is None:
            self.render()
            return
        self.native_viewport = self.draw_menus(underlay)
        self.present_viewport()

    def dev_pointer_leave(self, _event):
        film = getattr(self, 'cutscene_replay', None)
        if film is not None and film.bar is not None:
            self.move_cutscene_pointer(None, getattr(_event, 'state', 0) & 0x100)
            return
        if self.retry_replay_hovered:
            self.retry_replay_hovered = False
            self.update_cursor_visibility()
            self.render()
        self.release_replay_seek()
        hall = getattr(self.game_menu, 'hall_page', None)
        if hall and hall.speed.view == 'watch' and hall.hover(None):
            self.redraw_menu()
        page = self.controls_page()
        if page is not None and page.scroll_grab is not None and page.release_scroll():
            self.redraw_menu()
        viewer = self.active_cutscene_gallery() if hasattr(self, 'active_cutscene_gallery') else None
        if viewer is not None:
            viewer.drag = None
            viewer.dragged = False
            viewer.last_clicked = None
            viewer.hovered = None
            self.set_window_cursor('')
            self.redraw_cutscene_gallery()
        self.ui_hover_target = None
        if self.game_menu is not None and self.game_menu.page == 'saves':
            if self.game_menu.hover(-1, -1):
                self.redraw_save_menu()
            self.set_window_cursor('')
        gallery = getattr(getattr(self, 'game_menu', None), 'screenshot_gallery', None)
        if gallery is not None and gallery.drag_target is not None:
            gallery.cancel_drag()
            self.set_window_cursor('')
            self.redraw_screenshot_gallery()
        menu = self.dev_menu
        if menu is not None and menu.preview_enabled:
            if menu.hover(-1, -1):
                self.redraw_dev_menu()
            self.set_window_cursor('')

    def dev_scroll(self, event):
        if getattr(self, 'cutscene_replay', None) is not None:
            return 'break'
        menu = getattr(self, 'game_menu', None)
        if menu is not None and menu.page == 'hall' and menu.hall_page is not None:
            point = self.dev_pointer(event)
            if point is not None and DevelopmentMenu.contains(menu.HALL_PANEL, *point):
                delta = getattr(event, 'delta', 0)
                previous = delta > 0 if delta else getattr(event, 'num', None) == 4
                if menu.hall_page.turn_page(-1 if previous else 1):
                    menu.hall_page.details_key = None
                    self.redraw_menu()
            return 'break'
        page = self.controls_page()
        if menu is not None and (menu.page == 'menu' or page is not None and page.key_list_shown):
            target, bounds = (page, page.KEY_LIST) if page is not None else (menu, menu.PANEL)
            point = self.dev_pointer(event)
            if point is not None and DevelopmentMenu.contains(bounds, *point):
                delta = getattr(event, 'delta', 0)
                steps = -delta / 120 if delta else -1 if getattr(event, 'num', None) == 4 else 1
                if target.wheel(steps):
                    self.redraw_menu()
            return 'break'
        if menu is not None and menu.page == 'cutscenes':
            if getattr(self, 'cutscene_replay', None) is None:
                delta = getattr(event, 'delta', 0)
                steps = -delta / 120 if delta else (-1 if getattr(event, 'num', None) == 4 else 1)
                menu.cutscene_viewer.wheel(steps)
                self.redraw_cutscene_gallery()
            return 'break'
        if menu is not None and menu.page == 'screenshots' and menu.screenshot_gallery is not None:
            gallery = menu.screenshot_gallery
            point = self.dev_pointer(event)
            rect = gallery.FOLDER_LIST if gallery.choosing else gallery.LIST
            if point is not None and gallery.contains(rect, *point):
                delta = getattr(event, 'delta', 0)
                steps = -delta / 120 if delta else -1 if getattr(event, 'num', None) == 4 else 1
                gallery.wheel(steps)
                self.redraw_screenshot_gallery()
                self.schedule_screenshot_gallery()
            return 'break'
        if getattr(self, 'game_menu', None) is not None and self.game_menu.page == 'saves':
            browser = self.game_menu.save_browser
            point = self.dev_pointer(event)
            if point is not None and browser.contains(browser.LIST, *point):
                delta = getattr(event, 'delta', 0)
                steps = -delta / 120 if delta else -1 if getattr(event, 'num', None) == 4 else 1
                if browser.wheel(steps):
                    self.schedule_save_scroll()
            return 'break'
        if self.dev_menu is None:
            return None
        if not self.dev_menu.dropdown:
            return None
        point = self.dev_pointer(event)
        if point is not None and self.dev_menu.hit(*point) is not None:
            delta = getattr(event, "delta", 0)
            if delta:
                # A touchpad sends many small deltas: one row per whole notch (120).
                rest = getattr(self, 'dev_wheel_rest', 0)
                rest = (rest if rest * delta <= 0 else 0) - delta
                steps = int(rest / 120)
                self.dev_wheel_rest = rest - steps * 120
            else:
                steps = -1 if getattr(event, "num", None) == 4 else 1
            previous = self.dev_menu.option_index
            if steps and self.dev_menu.scroll(steps, point):
                if self.dev_menu.option_index != previous:
                    self.play_menu_sound('hover')
                # F3 froze the world: only the list's rows change.
                self.redraw_dev_menu()
        return "break"

    def schedule_key_scroll(self, page):
        """Pace a moving key list independently of the paused game's clock."""
        from pop2.display_refresh import window_refresh_rate
        from pop2.menu_animation import MenuFrameClock

        if getattr(self, 'key_scroll_page', None) is page:
            return
        self.key_scroll_page = page
        previous = time.perf_counter()
        clock = MenuFrameClock(previous, refresh_hz=window_refresh_rate(self.root))

        def active():
            if self.key_scroll_page is not page:
                return False
            if self.controls_page() is page and page.scrolling:
                return True
            self.key_scroll_page = None
            return False

        def tick():
            nonlocal previous
            if not active():
                return
            now = time.perf_counter()
            before = round(page.scroll_position)
            page.advance_scroll(now - previous)
            previous = now
            if round(page.scroll_position) != before:
                self.redraw_menu()
            if active():
                # Include Tk's pending paint work in the next frame budget.
                self.root.after_idle(painted)

        def painted():
            if active():
                now = time.perf_counter()
                self.root.after(clock.delay(now, now - previous), tick)

        self.root.after(clock.delay(previous), tick)

    def schedule_save_scroll(self):
        menu = getattr(self, 'game_menu', None)
        pending = getattr(self, 'save_scroll_after_id', None)
        if pending is not None and getattr(self, 'save_scroll_menu', None) is not menu:
            self.root.after_cancel(pending)
            self.save_scroll_after_id = None
        if (menu is None or menu.page != 'saves'
                or menu.save_browser.editing or menu.save_browser.confirmation
                or abs(menu.save_browser.scroll - menu.save_browser.scroll_target) < 0.1
                and not menu.save_browser.edge_pull
                or getattr(self, 'save_scroll_after_id', None) is not None):
            return
        browser = menu.save_browser
        self.save_scroll_menu = menu
        previous = time.perf_counter()

        def animate():
            nonlocal previous
            self.save_scroll_after_id = None
            if self.game_menu is not menu or menu.page != 'saves' or menu.save_browser is not browser:
                return
            now = time.perf_counter()
            moving = browser.animate(now - previous)
            previous = now
            self.redraw_save_menu()
            if moving:
                delay = max(1, round(1000 / 120 - (time.perf_counter() - now) * 1000))
                self.save_scroll_after_id = self.root.after(delay, animate)

        self.save_scroll_after_id = self.root.after(8, animate)

    def set_peaceful(self, peaceful):
        self.peaceful = peaceful
        if peaceful:
            self.game.campaign.assisted = True
        if self.dev_menu is not None:
            self.dev_menu.peaceful = peaceful
        self.clear_keys(None)
        if self.combat is not None:
            self.combat.last_guard_at = time.perf_counter()
        self.render()

    def set_god_mode(self, enabled):
        self.god_mode = bool(enabled)
        if self.god_mode:
            self.game.campaign.assisted = True
        if self.dev_menu is not None:
            self.dev_menu.god_mode = self.god_mode
        if self.combat is not None:
            self.combat.god_mode = self.god_mode
        self.render()

    @staticmethod
    def dev_map_damage(menu, previous, native, entry, size):
        """Regions of the enlarged map page that may differ from the shown frame.

        Outside the map the frame is the native menu enlarged, so a small native
        comparison finds the change; inside it the HD map picture names its own
        highlights. Anything unknown compares the whole frame.
        """
        whole = [(0, 0, *size)]
        if len(previous) < 5 or previous[3].shape != native.shape or not menu.map_enabled:
            return whole
        layer = DevelopmentMenu.map_layer_damage(previous[4], entry)
        if layer is None:
            return whole
        # A move from the level selector to the bottom buttons leaves the
        # map between them untouched. Keep their damage separate before the
        # output-sized comparisons, screen pattern and Tk uploads.
        rects = [menu.projected_rect(box, size) for box in changed_boxes(previous[3], native)]
        if layer:
            left, top, _right, _bottom = menu.projected_rect(menu.control_rect(4), size)
            rects += [(x1 + left, y1 + top, x2 + left, y2 + top) for x1, y1, x2, y2 in layer]
        pad = max(2, round(size[1] / 384))  # nearest-neighbour edges of a native pixel
        rects = [(max(0, x1 - pad), max(0, y1 - pad), min(size[0], x2 + pad), min(size[1], y2 + pad))
                 for x1, y1, x2, y2 in rects]
        return [rect for rect in rects if rect[0] < rect[2] and rect[1] < rect[3]]

    def patch_map_controls(self, menu, source, size, position, profile, native):
        """Skip both scaling the page and pasting the HD map for button changes."""
        previous = getattr(self, 'dev_map_frame', None)
        if (previous is None or previous[0] is not menu or previous[1].size != size
                or previous[2] is not self.image_ref or previous[4] is None or previous[5] != profile):
            return False
        x1, y1, x2, y2 = menu.projected_rect(menu.control_rect(4), size)
        if menu.map_layer(self.ui_font, (x2 - x1, y2 - y1)) is not previous[4][2]:
            return False
        boxes = self.dev_map_damage(menu, previous, native, previous[4], size)
        if any(l < x2 and t < y2 and r > x1 and b > y1 for l, t, r, b in boxes):
            return False  # a tooltip, popup or other change over the map
        columns, rows = nearest_axes(source.size, size)
        shown = previous[1]
        for box in boxes:
            pixels = nearest_patch(native[:, 1:-1], columns, rows, *box)
            part = Image.fromarray(pixels).convert('RGB')
            shown.paste(part, box[:2])
            put_patch(self.image_ref, display_page(self, part, box[:2], size[1]), *box[:2])
        self.dev_map_frame = menu, shown, self.image_ref, native, previous[4], profile
        self.keep_photo_at(position)
        return True

    def present_viewport(self, canvas_size=None):
        """Show the picture in the window. ``canvas_size``: drawn for a canvas of that
        size instead of the canvas's own (see present_before_fullscreen). The moving
        parts of the frame of the page shown (a glint, the gargoyle's mouth) go over it
        in items of their own (show_frame_motion)."""
        self.frame_place = None
        self.present_page(canvas_size)
        self.show_frame_motion()

    def show_frame_motion(self):
        """Show the moving parts of the frame of the page just shown over it, or take
        them away; ``frame_place`` tells where that page went (present_page)."""
        place = getattr(self, 'frame_place', None)
        motion = axes = None
        if place is not None and place[0] == 'native':
            drawn = getattr(self, 'menu_frame', None)
            motion = menu_theme.frame_motion(*drawn[:2]) if drawn is not None else None
            if motion is not None:
                _kind, size, position, visible = place
                columns, rows = nearest_axes((visible[2] - visible[0], visible[3] - visible[1]), size)
                axes = native_axes(drawn, size, position, visible, columns, rows)
        elif place is not None and place[1] is not None:
            _kind, framed, position, page_size = place
            placed = menu_theme.scaled_frame(*framed)
            motion = menu_theme.frame_motion(*placed[:2]) if placed is not None else None
            if motion is not None:
                axes = scaled_axes(placed, position, page_size, *nearest_axes(placed[1], placed[3]))
        view = getattr(self, 'frame_motion_view', None)
        if motion is None:
            if view is not None:
                view.hide()
            return
        if view is None:
            view = self.frame_motion_view = FrameMotionView(self.root, self.canvas)
        profile = game_display(self)[0]
        display = None
        if place[0] == 'native' and shader_menu_frame(self, profile) is not None:
            # A local preset may warp coordinates or sample across the page.
            # The parts are already in the image sent to the shader.
            view.show(motion, axes, repaint=self.present_viewport)
            return
        if screen_filter(profile):
            height = size[1] if place[0] == 'native' else page_size[1]
            display = page_renderer(self, profile), profile, position, height
        view.show(motion, axes, display)

    def resize_viewport(self, _event):
        if getattr(getattr(self, 'game_menu', None), 'page', None) == 'display':
            self.redraw_menu()  # refresh the dimensions beside Integer scaling
        else:
            self.present_viewport()

    def present_page(self, canvas_size=None):
        if self.native_viewport is None:
            return
        width, height = canvas_size or (self.canvas.winfo_width(), self.canvas.winfo_height())
        if width <= 1 or height <= 1:
            width, height = VISIBLE_SIZE[0] * 2, VISIBLE_SIZE[1] * 2
        profile, integer = game_display(self)
        size, position = fit_viewport(width, height, integer=integer)
        dev = getattr(self, 'dev_menu', None)
        background = None
        visible = VISIBLE_VIEWPORT
        if dev is None or dev.map_enabled:
            self.dev_menu_source = None
        if dev is not None and dev.map_enabled:
            units, map_size, map_position = self.dev_map_placement(width, height)
            if dev.page_width != units:
                # The window became wider or narrower: the map page is drawn for its new width.
                dev.page_width = units
                underlay = self.kept_menu_underlay()
                menu_theme.forget_drawn_frame()
                self.native_viewport = self.draw_screenshot_notice(
                    self.draw_dev_page(self.screenshot_viewport if underlay is None else underlay))
                self.menu_frame = menu_theme.drawn_frame()
            if dev.map_width != 510:
                size, position = map_size, map_position
                visible = (1, 0, 1 + dev.map_width, VISIBLE_SIZE[1])
        elif dev is not None and getattr(self, 'dev_layered', False):
            background = self.menu_picture('dev_menu_source', size, position, (width, height),
                                           viewport=self.kept_menu_underlay())
        # Kept only while the window shows menus drawn at the game's resolution (see patch_native_menu).
        native_menu, self.native_menu_frame = getattr(self, 'native_menu_frame', None), None
        # What the photo shown holds, should another take its place (show_photo keeps it).
        self.leaving_menu_frame = native_menu
        saves = getattr(self, 'save_menu_frame', None)
        if native_menu is None and saves is not None and saves[2] is getattr(self, 'image_ref', None):
            self.leaving_menu_frame = SavePageShown(saves[2], saves[0], saves[5], saves[1], saves[3], saves[4])
        # External chains have no bounded damage radius. A whole native page
        # can use the worker's padded bitmap rows, including its animation.
        # Keep Tk for the independent, full-resolution overlays and patches.
        game_menu = getattr(self, 'game_menu', None)
        running = (not getattr(self, 'paused', False) and game_menu is None and dev is None
                   and getattr(self, 'copy_challenge', None) is None)
        # A filtered native menu already renders every output pixel. The same
        # bitmap path as gameplay avoids a second full-size upload to Tk.
        builtin = sys.platform == 'win32' and bitmap_filter_menu(self, profile, size)
        live_shaders = getattr(self, 'shaders', None) is not None
        direct = ((builtin or profile.startswith('slang:') or getattr(game_menu, 'preview_filter', ''))
                  and getattr(game_menu, 'page', None) not in ('screenshots', 'saves', 'cutscenes')
                  and not (dev and (dev.map_enabled or background is not None))
                  and 'replay_preview' not in self.native_viewport.info
                  and 'replay_preview_end' not in self.native_viewport.info)
        if sys.platform == "win32" and (running and getattr(self, "fullscreen", False)
                                        or (builtin or live_shaders) and (running or direct)
                                        and self.canvas.winfo_ismapped()):
            from pop2.bitmap_presenter import CanvasBitmap

            if not running:
                self.frame_place = 'native', size, position, visible
                if getattr(self, '_cutscene_gallery_frame', None) is not None:
                    self.park_cutscene_gallery()
                self.save_menu_frame = None
            if getattr(self, "bitmap_presenter", None) is None:
                self.bitmap_presenter = CanvasBitmap(self.canvas)
                # The game's own picture needs no photo. The one shown last, of the game's size
                # (a menu's, or the paused game's), is kept with the pixels Tk prepared for it
                # and what it shows: the next menu over the game writes into it only what
                # changed. A new photo took about 22 ms at 3440x1440, writing all of one 15.
                photo = getattr(self, 'image_ref', None)
                if (photo is not None and getattr(self, 'image_ref_size', None) == size
                        and self.canvas.find_all()):
                    self.keep_photo(photo, size, native_menu if native_menu is not None
                                    and native_menu[0] is photo else None)
                self.drop_spare_photos(keep=size)
                for item in self.canvas.find_all():
                    self.canvas.itemconfigure(item, image="")
                self.image_ref = None
            source = (self.native_viewport.crop(VISIBLE_VIEWPORT) if running else
                      viewport_source(self.native_viewport, visible, animated=shader_menu_frame(self, profile)))
            if profile == 'original':
                source = source.convert("RGB")
            frame = display_frame(self, source, size, profile, dib=True)
            if builtin and self.display_renderer.unavailable and game_menu.page == 'display':
                self.redraw_menu()  # show the driver warning on this first failed draw
                return
            self.bitmap_presenter.present(frame, position)
            return
        if getattr(self, "bitmap_presenter", None) is not None:
            self.bitmap_presenter.close(next_viewport=(size, position))
            self.bitmap_presenter = None
        if (hasattr(self, 'present_cutscene_gallery')
                and self.present_cutscene_gallery(*fit_menu_viewport(width, height))):
            return
        gallery = getattr(game_menu, 'screenshot_gallery', None) if getattr(game_menu, 'page', None) == 'screenshots' else None
        if gallery is not None:
            size, position = self.screenshot_gallery_placement(gallery, width, height)
            spread, shift = gallery.wide_layout(width, height)
            source = self.menu_picture('screenshot_gallery_source', size, position, (width, height))
            # A dragged picture is shown over the page by itself (show_screenshot_held). The page
            # stays RGBA: Tk is given only the parts that changed, their alpha ignored. It is
            # drawn in place: the page shown, drawn over again where it changed.
            page = gallery.draw(source, self.ui_font, visible=True, held_picture=False, in_place=True)
            redrawn = gallery.redrawn
            frame = self.draw_screenshot_notice(page, visible=True, uniform=bool(spread), inset=shift)
            previous = getattr(self, 'screenshot_gallery_frame', None)
            page_state, selection = gallery.surface_state
            state = self.menu_picture_key(), id(self.ui_font), gallery.overlay_active, page_state, selection
            lava = self.screenshot_lava_region(gallery, size)
            refresh_lava = True
            if previous is not None and previous[0] is gallery and previous[1].size == size and previous[2] is self.image_ref:
                refresh_lava = False
                dialog = gallery.dialog_rect
                if previous[3][0] != state[0]:
                    damages = [(0, 0, *frame.size)]
                elif previous[1] is frame:
                    # The page shown was drawn over again: it changed only in the parts it
                    # lists, compared with the pixels they had, and only where they differ.
                    damages = (page_damage(redrawn, frame) if redrawn is not None and previous[3] == state
                               else [(0, 0, *frame.size)])
                elif dialog is None and (previous[3] == state or
                                         not gallery.overlay_active and previous[3][:-1] == state[:-1]):
                    # Send the selected picture with its caption separately.
                    # A bounding box spanning the old and new list cells
                    # and the preview would include most of a wide page.
                    damages = [] if previous[3] == state else [gallery.preview_region(size)]
                    regions = [(*region[:2], region[2] + 1, region[3] + 1)
                               for region in (gallery.pixel_rect(rect, size) for rect in
                                              (gallery.LIST, gallery.DELETE, gallery.hint_rect, *gallery.lit_rects))]
                    regions += [rect for rect in (previous[4], gallery.held_rect) if rect is not None]
                    for index, region in enumerate(regions):
                        region = (max(0, region[0]), max(0, region[1]),
                                  min(frame.width, region[2]), min(frame.height, region[3]))
                        if region[0] >= region[2] or region[1] >= region[3]:
                            continue
                        if index == 0 and previous[6] == gallery.list_drawn:
                            continue   # drawn from the same thumbnails, scroll and selection
                        cells = gallery.list_changes(previous[6]) if index == 0 and not gallery.scrolling else None
                        if cells is not None:
                            # Compare just the cells that changed focus or selection.
                            for cell in cells:
                                cell = gallery.pixel_rect(cell, size)
                                cell = (max(region[0], cell[0]), max(region[1], cell[1]),
                                        min(region[2], cell[2] + 1), min(region[3], cell[3] + 1))
                                if cell[0] >= cell[2] or cell[1] >= cell[3]:
                                    continue
                                local = ImageChops.difference(previous[1].crop(cell),
                                                              frame.crop(cell)).getbbox(alpha_only=False)
                                if local:
                                    damages.append((local[0] + cell[0], local[1] + cell[1],
                                                    local[2] + cell[0], local[3] + cell[1]))
                            continue
                        if index == 0 and gallery.scrolling:
                            # A moving list changes all over: send it without comparing.
                            local = (0, 0, min(region[2], frame.width) - region[0],
                                     min(region[3], frame.height) - region[1])
                        else:
                            # alpha_only: the page is opaque, so a difference's alpha is zero everywhere.
                            local = ImageChops.difference(previous[1].crop(region),
                                                          frame.crop(region)).getbbox(alpha_only=False)
                        if local:
                            damages.append((local[0] + region[0], local[1] + region[1],
                                            local[2] + region[0], local[3] + region[1]))
                elif previous[3] == state and previous[7] is not None and previous[7] == gallery.modal_drawn:
                    # The dialog is drawn again over the same darkened page: only it can change.
                    region = gallery.pixel_rect((dialog[0] - 2, dialog[1] - 2, dialog[2] + 2, dialog[3] + 2), size)
                    region = (max(0, region[0]), max(0, region[1]), min(frame.width, region[2] + 1),
                              min(frame.height, region[3] + 1))
                    local = ImageChops.difference(previous[1].crop(region), frame.crop(region)).getbbox(alpha_only=False)
                    damages = [(local[0] + region[0], local[1] + region[1], local[2] + region[0],
                                local[3] + region[1])] if local else []
                elif (previous[7] is None) != (dialog is None):
                    # A dialog opening or closing darkens or lightens all of the page: no need to compare.
                    damages = [(0, 0, *frame.size)]
                else:
                    damage = ImageChops.difference(previous[1], frame).getbbox(alpha_only=False)
                    damages = [damage] if damage else []
                if damages and (damages[0][2] - damages[0][0]) * (damages[0][3] - damages[0][1]) * 3 >= frame.width * frame.height * 2:
                    # Most of the page: put it into the photo directly. A patch of it would be copied
                    # in twice, and Tk prepares the shown photo's pixels each time (32 ms in all
                    # at 3440x1440, instead of 48).
                    self.image_ref.paste(display_page(self, frame))
                    damages, refresh_lava = [], True
                lava_damages = []
                for damage in damages:
                    if damage[0] < lava[2] and lava[0] < damage[2] and damage[1] < lava[3] and lava[1] < damage[3]:
                        lava_damages.append(damage)
                        if (lava[0] <= damage[0] and lava[1] <= damage[1] and damage[2] <= lava[2]
                                and damage[3] <= lava[3] and getattr(self, 'screenshot_lava', None) is not None):
                            continue   # only the lava's own item shows it
                    patch = display_page(self, frame.crop(damage), damage[:2], frame.height)
                    put_patch(self.image_ref, patch, *damage[:2])
                refresh_lava = refresh_lava or lava_damages
                self.keep_photo_at(position)
            else:
                self.show_photo(display_page(self, frame).convert('RGB'), position)
            self.screenshot_gallery_frame = (gallery, frame, self.image_ref, state, gallery.held_rect, (size, position),
                                             gallery.list_drawn, gallery.modal_drawn)
            self.show_screenshot_lava(frame, lava, position, refresh_lava)
            self.show_screenshot_held(gallery, size, position)
            self.frame_place = 'scaled', gallery.framed(frame.size), position, frame.size
            return
        self.hide_screenshot_held()
        self.hide_screenshot_lava()
        self.screenshot_gallery_frame = self.screenshot_gallery_source = None
        if getattr(game_menu, 'page', None) == 'saves':
            browser = game_menu.save_browser
            size, position, source, page, frame, state, listing = self.save_page_frame(browser, width, height)
            self.frame_place = 'scaled', browser.framed(frame.size), position, frame.size
            redrawn = browser.redrawn
            modal = browser.editing or browser.confirmation
            previous = getattr(self, 'save_menu_frame', None)
            if previous is None or previous[2] is not self.image_ref:
                # The page opens on a photo kept that shows it already (by F1's warm-up).
                previous = self.save_photo_back(game_menu, browser, frame, state, position) or previous
            if (previous is not None and previous[0] is game_menu and previous[1].size == frame.size
                    and previous[2] is self.image_ref):
                damages = []
                if previous[1] is page and redrawn is not None:
                    # The page shown was drawn over again: it changed only in the parts it
                    # lists, compared with the pixels they had, and only where they differ.
                    damages = page_damage(redrawn, frame)
                shown = previous[1] is frame and redrawn is not None
                rects = [] if shown else [(0, 0, *frame.size)]
                if previous[3][0] != state[0] or (
                        not shown and bool(previous[3][9] or previous[3][10]) != bool(modal)):
                    # A change of profile or a dialog opening or closing affects the
                    # whole page, even where the underlying RGB pixels are identical.
                    rects = []
                    self.image_ref.paste(display_page(self, frame))
                elif not shown and previous[3] == state:
                    # Only what the pointer or the keys light up: the dialog, or the tabs, the
                    # footer and the list (compared alone, not the whole window). A list that did
                    # not scroll changed only in the rows the focus left and reached.
                    parts = [browser.DIALOG] if modal else [*browser.TABS, *browser.footer_rects]
                    if not modal and previous[4][2:] != listing[2:]:
                        parts.append(browser.NAME_AREA)
                    if not modal and previous[4][1] != browser.scroll:
                        parts.append(browser.LIST)
                    elif not modal:
                        listed = browser.LIST
                        for focus in {previous[4][0], browser.focus} if previous[4][0] != browser.focus else ():
                            if isinstance(focus, int) and focus >= 100:
                                row = browser.row_rect(focus - 100)
                                parts.append((row[0], max(listed[1], row[1]), row[2], min(listed[3], row[3])))
                    rects = [browser.pixel_rect((*rect[:2], rect[2] + 1, rect[3] + 1), size) for rect in parts
                             if rect[1] < rect[3]]
                for rect in rects:
                    rect = (max(0, rect[0]), max(0, rect[1]), min(frame.width, rect[2]), min(frame.height, rect[3]))
                    if rect[0] >= rect[2] or rect[1] >= rect[3]:
                        continue
                    # alpha_only: the page is opaque, so a difference's alpha is zero everywhere.
                    damage = ImageChops.difference(previous[1].crop(rect), frame.crop(rect)).getbbox(alpha_only=False)
                    if damage is not None:
                        damages.append((damage[0] + rect[0], damage[1] + rect[1],
                                        damage[2] + rect[0], damage[3] + rect[1]))
                for damage in damages:
                    patch = display_page(self, frame.crop(damage), damage[:2], frame.height)
                    put_patch(self.image_ref, patch, *damage[:2])
                self.save_menu_frame = (game_menu, frame, self.image_ref, state, listing, browser)
                self.keep_photo_at(position)
                return
        else:
            self.save_menu_frame = None
            if game_menu is None:
                self.save_menu_source = self.save_grounds = None   # kept while the menu is open
            menu = getattr(self, 'dev_menu', None)
            source = viewport_source(self.native_viewport, visible, animated=shader_menu_frame(self, profile))
            filtered = None
            # The preview strip has its own rounding at fractional scales.
            # Keep its controls fixed when cycling through Original on Tk too.
            if profile == 'original' and getattr(game_menu, 'preview_filter', ''):
                filtered = display_frame(self, source, size, profile)
            elif profile != 'original' and not (menu is not None and menu.preview_enabled
                                                and screen_filter(profile)):
                filtered = display_frame(self, source, size, profile)
                if (not profile.startswith('slang:') and self.display_renderer.unavailable
                        and getattr(game_menu, 'page', None) == 'display'):
                    # The driver failed for the first time on this draw. Show the
                    # warning immediately, with subsequent draws using Original.
                    self.redraw_menu()
                    return
            if menu is not None and menu.preview_enabled:
                # Compare the native controls as one packed value per pixel.
                native = packed_pixels(self.native_viewport)
                if filtered is None and self.patch_map_controls(menu, source, size, position, profile, native):
                    return
                source = source.convert('RGB')  # cheaper here than on the enlarged frame
            elif (game_menu is not None or menu is not None or getattr(self, 'copy_challenge', None) is not None
                  or getattr(self, 'paused', False)):
                self.frame_place = 'native', size, position, visible
                if native_menu is None:
                    native_menu = self.menu_photo_back(size, position, profile)
                if self.patch_native_menu(native_menu, source, size, position, profile, filtered, background):
                    return
                native_menu = source   # remembered below, with the photo made from it
            frame = filtered if filtered is not None else source.resize(size, Image.Resampling.NEAREST)
            if background is not None:
                frame = composite_tools(source, frame, background, profile)
        menu = getattr(self, 'dev_menu', None)
        if menu is not None and menu.preview_enabled:
            frame = menu.present_map(frame, self.ui_font)
            if frame.mode != 'RGB':
                frame = frame.convert('RGB')
            entry = menu.map_layer_entry(frame.size)
            previous = getattr(self, 'dev_map_frame', None)
            if (previous is not None and previous[0] is menu and previous[1].size == frame.size
                    and previous[2] is self.image_ref and previous[5] == profile):
                # Upload only changed rooms/labels instead of a full 1440p Tk photo.
                shown = previous[1]
                for rect in self.dev_map_damage(menu, previous, native, entry, frame.size):
                    damage = ImageChops.difference(shown.crop(rect), frame.crop(rect)).getbbox()
                    if damage is None:
                        continue
                    damage = (damage[0] + rect[0], damage[1] + rect[1],
                              damage[2] + rect[0], damage[3] + rect[1])
                    patch = frame.crop(damage)
                    # The remembered frame stays exactly what the window shows.
                    shown.paste(patch, damage[:2])
                    put_patch(self.image_ref, display_page(self, patch, damage[:2], frame.height), *damage[:2])
                self.dev_map_frame = (menu, shown, self.image_ref, native, entry, profile)
                self.keep_photo_at(position)
                return
        else:
            self.dev_map_frame = None
        if native_menu is source:
            preview, end_preview = paste_replay_previews(self, source, frame)
        if getattr(game_menu, 'page', None) == 'saves' or menu is not None and menu.preview_enabled:
            self.show_photo(display_page(self, frame), position)
        else:
            self.show_photo(frame, position)
        if native_menu is source:
            self.native_menu_frame = NativePageShown(self.image_ref, source, size, profile,
                                                      background=background, preview=preview, end_preview=end_preview)
        if getattr(game_menu, 'page', None) == 'saves':
            self.save_menu_frame = (game_menu, frame, self.image_ref, state, listing, browser)
        if menu is not None and menu.preview_enabled:
            self.dev_map_frame = (menu, frame, self.image_ref, native, entry, profile)

    def spare_photos(self):
        """The photos kept, by size, while the window shows another, each with the label
        that keeps Tk's pixels prepared for the display and what it shows: a menu drawn at
        the game's resolution (as native_menu_frame), or None."""
        spares = getattr(self, 'kept_photos', None)
        if spares is None:
            spares = self.kept_photos = {}
        return spares

    def drop_spare_photos(self, keep=None):
        """Let go of the photos kept, but for the one of the size ``keep``."""
        spares = self.spare_photos()
        for size in [size for size in spares if size != keep]:
            spares.pop(size)[1].destroy()

    def keep_photo(self, photo, size, shown=None):
        """Keep the window's photo of ``size``, about to give way to another, with Tk's pixels
        prepared for it; ``shown`` is what it shows (see spare_photos). One of each size is
        kept, two sizes at most."""
        spares = self.spare_photos()
        previous = spares.pop(size, None)
        if previous is not None:
            previous[1].destroy()
        spares[size] = photo, photo_holder(self.canvas, photo), shown
        while len(spares) > 2:
            spares.pop(next(iter(spares)))[1].destroy()

    def place_photo(self, photo, size, position):
        """Show ``photo``, of ``size``, at ``position``; the photo it replaces is kept
        (keep_photo)."""
        items = self.canvas.find_all()
        old = (getattr(self, 'image_ref', None), getattr(self, 'image_ref_size', None)) if items else (None, None)
        if items:
            self.canvas.itemconfigure(items[0], image=photo)
            self.canvas.coords(items[0], *position)
        else:
            self.canvas.create_image(*position, image=photo, anchor='nw')
        self.image_ref, self.image_ref_size = photo, size
        if old[0] is not None and old[0] is not photo and old[1] is not None:
            leaving = getattr(self, 'leaving_menu_frame', None)
            self.keep_photo(*old, leaving if leaving is not None and leaving[0] is old[0] else None)

    def show_photo(self, frame, position, hidden=None):
        """Show all of ``frame`` as the window's photo at ``position``; but for ``hidden``, a
        box of it that a widget over the window hides (the Cutscene Viewer's shelf), which is
        not written, and in a new photo stays blank: Tk prepares only the pixels written for
        the display (about 5 ns each), and the photo is shown before they are.

        Tk prepares a photo's pixels for the display again for each new photo shown, about
        7 ms more than writing them into one it shows at 1920x1440, 12 at 3440x1440. The
        photo shown before is kept, prepared (keep_photo), and takes the next picture of its
        size: a wide page (saves, screenshots, the Cutscene Viewer) and F1 under it each keep
        theirs, and the running game in a window has two in turn."""
        spare = self.spare_photos().pop(frame.size, None)
        photo, holder = spare[:2] if spare is not None else (None, None)
        if hidden is None:
            if photo is None:
                photo = ImageTk.PhotoImage(frame)
            else:
                photo.paste(frame)
            self.place_photo(photo, frame.size, position)
        else:
            if photo is None:
                photo = ImageTk.PhotoImage('RGB', frame.size)
            self.place_photo(photo, frame.size, position)
            left, top, right, bottom = hidden
            width, height = frame.size
            for box in ((0, 0, width, top), (0, bottom, width, height), (0, top, left, bottom),
                        (right, top, width, bottom)):
                if box[0] < box[2] and box[1] < box[3]:
                    put_patch(photo, frame.crop(box), *box[:2])
        if holder is not None:
            holder.destroy()   # the window's own item keeps the pixels prepared now
        if getattr(self, 'game_menu', None) is None and getattr(self, 'dev_menu', None) is None:
            self.drop_spare_photos(keep=frame.size)   # the running game needs no other size

    def menu_photo_back(self, size, position, profile):
        """Show again the kept photo of ``size`` of a menu drawn at the game's resolution, as
        it was when a wide page took its place: what it shows (native_menu_frame), for only
        what changed since to be written into it, or None when no such photo is kept.
        Writing all of it, in a new photo, took about 35 ms at 3440x1440."""
        spares = self.spare_photos()
        spare = spares.get(size)
        if (spare is None or not isinstance(spare[2], NativePageShown) or spare[2].profile != profile
                or not self.canvas.find_all()):
            return None
        photo, holder, shown = spares.pop(size)
        self.place_photo(photo, size, position)
        holder.destroy()
        return shown

    def save_page_source(self, width, height):
        """The classic and actual page sizes, placement and frozen game picture.
        The saves pages and F1's warm-up draw over the same picture."""
        from pop2.save_slots import SaveBrowser

        fitted, position = fit_viewport(width, height)
        size = fitted
        if SaveBrowser.wide_layout(width, height)[0]:
            # The wide page fills the window; the game's picture stays centred behind it.
            size, position = fit_menu_viewport(width, height)
        source = self.menu_picture('save_menu_source', size, position, (width, height))
        return fitted, size, position, source

    def save_page_grounds(self):
        """The saves pages' grounds over the picture under the menu (SaveBrowser.ground_cache),
        kept while the menu is open and shows that picture."""
        kept = getattr(self, 'save_grounds', None)
        if kept is None or kept[0] is not self.screenshot_viewport:
            kept = self.save_grounds = self.screenshot_viewport, {}
        return kept[1]

    def save_page_frame(self, browser, width, height):
        """The saves page that ``browser`` draws in place for a window of this size, as
        present_viewport shows it: (its size, its place, the picture it is drawn over, the
        page, the picture shown, what is remembered of it: its state, and what the pointer
        and the keys light up)."""
        fitted, size, position, source = self.save_page_source(width, height)
        # The page stays RGBA: Tk is given only the parts that changed, their alpha ignored.
        # Drawn in place: the page shown, drawn over again where the focus or the scroll moved.
        picture_key = self.menu_picture_key()
        page = browser.draw(source, self.ui_font, visible=True, background_key=picture_key, in_place=True)
        frame = self.draw_screenshot_notice(page, visible=True, uniform=size != fitted)
        state = (picture_key, id(self.ui_font), browser.mode, browser.selected,
                 id(browser.slots), id(browser.current), browser.error, browser.status,
                 browser.save_available, browser.editing, browser.confirmation,
                 getattr(self, 'screenshot_toast', None), browser.active_path)
        # The Rename highlight and its tip change only the name's part (NAME_AREA).
        listing = browser.focus, browser.scroll, browser.focus == 25, browser.hovered == 25
        return size, position, source, page, frame, state, listing

    def prepare_save_page(self, width, height, *, slots=None):
        """The saves page that F1's Save game opens now (Load game, when the game cannot be
        saved), drawn in place over this pause's picture, with what present_viewport
        remembers of it: a SavePageShown without its photo, for prepare_page_photo. None
        while a capture's toast is shown over the pages."""
        if self.game_menu is None or getattr(self, 'screenshot_toast', None) is not None:
            return None
        browser = self.new_save_browser(not self.can_save_game(), slots=slots)
        _, _, _, page, frame, state, listing = self.save_page_frame(browser, width, height)
        return SavePageShown(None, self.game_menu, browser, frame, state, listing) if frame is page else None

    def save_photo_back(self, menu, browser, frame, state, position):
        """Show the kept photo of the saves page ``frame``, as ``browser`` drew it in place
        for ``menu`` with the same ``state`` (SavePageShown): what present_viewport remembers
        of it (save_menu_frame), for only what changed since to be written into it; or None
        when no such photo is kept."""
        spares = self.spare_photos()
        spare = spares.get(frame.size)
        shown = spare[2] if spare is not None else None
        if (not isinstance(shown, SavePageShown) or shown.menu is not menu or shown.browser is not browser
                or shown.frame is not frame or shown.state != state or not self.canvas.find_all()):
            return None
        spares.pop(frame.size)
        self.place_photo(spare[0], frame.size, position)
        spare[1].destroy()
        return menu, frame, spare[0], state, shown.listing, browser

    def prepare_page_photo(self, picture, shown=None):
        """Keep a photo of ``picture``'s size, the pixels Tk prepares for the window
        already made, for the next page of that size (a wide page opened from F1: the
        saves, the screenshots, the Cutscene Viewer), which then only writes into it
        (show_photo): its first opening made a new photo, about 12 ms more at 3440x1440.

        ``shown``: ``picture`` is that saves page (SavePageShown, prepare_save_page), which
        is written into the photo and opens on it as it is. A photo of that size kept
        already takes it, unless it shows a menu shown again from it (menu_photo_back)."""
        spares = self.spare_photos()
        spare = spares.get(picture.size)
        if not self.canvas.find_all() or spare is not None and (
                shown is None or spare[2] is not None and not isinstance(spare[2], SavePageShown)):
            return
        if spare is None:
            # Blank, shown to Tk by its holder first: Tk prepares its pixels once, as they are written.
            self.keep_photo(ImageTk.PhotoImage('RGB', picture.size), picture.size)
            spare = spares[picture.size]
        elif spare[2] is not None:
            spare = spares[picture.size] = spare[0], spare[1], None

        # A single 3440x1440 upload could block input for 80 ms. A partial
        # photo has no saved page identity, so opening early overwrites it.
        key = self.menu_picture_key()
        rows = max(1, 512 * 1024 // picture.width)
        for top in range(0, picture.height, rows):
            if top:
                yield
                if spares.get(picture.size) is not spare or key != self.menu_picture_key():
                    return
            strip = picture.crop((0, top, picture.width, min(picture.height, top + rows)))
            if shown is not None:
                strip = display_page(self, strip, (0, top), picture.height)
            put_patch(spare[0], strip, 0, top)
        if shown is not None:
            spares[picture.size] = spare[0], spare[1], shown._replace(photo=spare[0])

    def patch_native_menu(self, previous, source, size, position, profile, filtered, background):
        """Show again a menu drawn at the game's resolution (the game menu, its options
        and controls, the tools): only the pixels that changed go into the window's photo,
        enlarged as the whole page is. A new photo of the whole window for each option the
        pointer passed, which Tk then painted again in full, took about 30 ms at 3440x1440."""
        # External passes may mix arbitrarily distant pixels. No fixed damage
        # radius can safely patch just the changed buttons or text.
        if (profile.startswith('slang:') or previous is None or previous.photo is not self.image_ref or previous.size != size
                or previous.profile != profile or previous.source.size != source.size
                or previous.background is not background
                or previous.source.mode != 'RGBA' or source.mode != 'RGBA'):
            return False
        # The shown page's packed pixels, kept once they were needed: compared as one number
        # each, the whole page takes a fifth of the time of finding its changed box.
        before = packed_pixels(previous.source) if previous.pixels is None else previous.pixels
        pixels = packed_pixels(source)
        old = previous.source.info.get('replay_preview')
        current = source.info.get('replay_preview')
        # Even identical small pixels can hide different full-size detail.
        restore = old[0] if old and (not current or old[0] != current[0]) else None
        bands = changed_boxes(before, pixels, restore=restore)
        preview = replay_patch(self, source, size, previous, frame=filtered)
        old_end = previous.source.info.get('replay_preview_end')
        current_end = source.info.get('replay_preview_end')
        end_preview = replay_patch(self, source, size, previous, second=True)
        if old_end and (not current_end or old_end[0] != current_end[0]):
            bands.append(old_end[0])
        if bands:
            columns, rows = nearest_axes(source.size, size)
            if filtered is not None:
                # Sample the finished image so the grille phase never shifts.
                # Four scatter passes reach 1+1+2+4, the beam two more.
                reach = 1 if profile == 'sharp' else 10
                bands = [(left - reach, top - reach, right + reach, bottom + reach)
                         for left, top, right, bottom in bands]
            if preview is not None:
                bands = outside_box(bands, current[0])
            if end_preview is not None:
                bands = outside_box(bands, current_end[0])
            for left, top, right, bottom in bands:
                # The window's columns and rows that show the changed ones.
                left, top, right, bottom = nearest_box(columns, rows, left, top, right, bottom)
                if left >= right or top >= bottom:
                    continue
                box = left, top, right, bottom
                if filtered is None:
                    patch = nearest_patch(pixels, columns, rows, *box)
                else:
                    patch = filtered.crop(box)
                if background is not None:
                    # The game's picture didn't change. Composite just the
                    # affected parts of F3, using the same nearest alpha as
                    # the full page and captures, even at fractional zoom.
                    region = (columns[left], rows[top], columns[right - 1] + 1, rows[bottom - 1] + 1)
                    if source.crop(region).getchannel('A').getextrema()[0] == 255:
                        put_patch(self.image_ref, patch, left, top)
                        continue
                    if filtered is not None:
                        alpha = nearest_patch(pixels, columns, rows, *box)[:, :, 3]
                        patch.putalpha(Image.fromarray(alpha))
                    else:
                        patch = Image.fromarray(patch)
                    patch = Image.alpha_composite(background.crop(box), patch)
                put_patch(self.image_ref, patch, left, top)
        if preview is not None and preview is not previous.preview:
            put_patch(self.image_ref, *preview)
        if end_preview is not None and end_preview is not previous.end_preview:
            put_patch(self.image_ref, *end_preview)
        self.native_menu_frame = NativePageShown(self.image_ref, source, size, profile, pixels,
                                                  background, preview, end_preview)
        self.keep_photo_at(position)
        return True

    def keep_photo_at(self, position):
        """Place the window's photo, whose pixels were patched, at ``position``. Even the same
        coordinates make Tk paint all of it again (about 6 ms at 3440x1440), so it moves
        only when its place changed."""
        item = self.canvas.find_all()[0]
        if tuple(self.canvas.coords(item)) != tuple(map(float, position)):
            self.canvas.coords(item, *position)

    def menu_picture_key(self):
        # F1 can prepare a page before the player changes the display settings.
        profile, integer = game_display(self, background=True)
        # With integer scaling, a one-pixel resize can move the game inside
        # the same size page because the two are centred independently.
        window = (self.canvas.winfo_width(), self.canvas.winfo_height()) if integer else None
        return id(self.screenshot_viewport), profile, integer, window

    def menu_picture(self, slot, size, position, window, *, viewport=None, keep=True):
        """Cache the frozen game at its own scale, in the coordinates of the UI."""
        if viewport is None:
            viewport = self.screenshot_viewport
        profile, integer = game_display(self, background=True)
        fitted, origin = fit_viewport(*window, integer=integer)
        offset = origin[0] - position[0], origin[1] - position[1]
        key = profile, fitted, offset
        cached = getattr(self, slot, None)
        if cached is not None and cached[0] is viewport and cached[1] == size and cached[3] == key:
            return cached[2]
        picture = self.menu_backdrop(viewport, size, fitted, offset, profile)
        if keep:
            setattr(self, slot, (viewport, size, picture, key))
        return picture

    def menu_backdrop(self, viewport, size, fitted, offset, profile):
        picture = display_frame(self, viewport.crop(VISIBLE_VIEWPORT), fitted, profile)
        background = picture
        if size != fitted:
            background = Image.new('RGBA', size, '#080808')
            background.paste(picture, offset)
        if profile.startswith('slang:') or profile in TUBES and not self.display_renderer.unavailable:
            background.info['filter_coverage'] = True
        return background

    def expose_viewport(self, _event=None):
        if self.bitmap_presenter is not None:
            self.bitmap_presenter.redraw()

    def close_bitmap_presenter(self, event):
        if event.widget is not self.root:
            return
        if getattr(self, 'shaders', None):
            self.shaders.close()
            self.shaders = None
        if getattr(self, 'display_renderer', None) is not None:
            self.display_renderer.close()
            self.display_renderer = None
        if self.bitmap_presenter is not None:
            self.bitmap_presenter.close()
            self.bitmap_presenter = None

    def run(self):
        # Hidden replays and artwork exports also construct scenes, but never run the game.
        from pop2.career import Career

        if getattr(self, 'shader_installation', None):
            from pop2.slang.session import enable
            enable(self, load_preferences().external_shader)
        self.presence.configure()
        if not getattr(self, 'return_to_launcher', False):
            self.root.protocol('WM_DELETE_WINDOW', self.exit_game)
        self.career = Career() if getattr(self, 'terrain_enabled', False) else None
        try:
            self.root.mainloop()
        finally:
            if self.career is not None:
                self.career.close()
                self.career = None
