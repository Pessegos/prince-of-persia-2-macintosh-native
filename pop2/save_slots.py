"""Local save slots and their resolution-aware in-game browser."""

from dataclasses import dataclass, field
from datetime import datetime
from functools import lru_cache
import json
import math
import os
import stat
import tempfile
from pathlib import Path
from threading import Lock

from PIL import Image, ImageDraw

from pop2.bitmap_labels import crisp
from pop2.save_game import SAVE_DIRECTORY, decode_preview, read_document, save_name
from pop2 import menu_theme
from pop2.menu_theme import c


@lru_cache(maxsize=1)
def rename_quill():
    with Image.open(Path(__file__).with_name('save_quill.png')) as source:
        feather = source.convert('RGBA')
    feather.putalpha(feather.getchannel('A').point(lambda value: 255 if value >= 128 else 0))
    return feather.crop(feather.getbbox())


def remember(cache, key, value, limit=256):
    if len(cache) >= limit:
        del cache[next(iter(cache))]
    cache[key] = value
    return value


@dataclass(frozen=True)
class SaveSlot:
    path: Path
    name: str
    exists: bool = False
    level: int | None = None
    resume: str = ""
    capacity: int | None = None
    date: str = ""
    preview: object = None
    error: str = ""
    modified: float = 0.0
    document: dict | None = field(default=None, repr=False, compare=False)


def read_slot(path, name):
    if not path.exists():
        return SaveSlot(path, name)
    try:
        document = read_document(path)
        name = save_name(document['name']) if 'name' in document else name
        legacy = document['version'] == 1
        progress = document.get('resume', {})
        if not legacy and (not isinstance(progress, dict)
                           or set(progress) != {'checkpoint', 'max_life'}
                           or type(progress['max_life']) is not int
                           or not 1 <= progress['max_life'] <= 12):
            raise ValueError('Invalid save progress')
        date = (datetime.fromisoformat(document['created_at']).astimezone()
                if 'created_at' in document else datetime.fromtimestamp(path.stat().st_mtime))
        return SaveSlot(path, name, True, document['level'],
                        'Legacy save' if legacy else 'Checkpoint' if progress['checkpoint'] else 'Level start',
                        progress.get('max_life'), date.strftime('%d %b %Y  %H:%M'),
                        decode_preview(document.get('preview')) if document.get('preview_at_resume')
                        and document.get('preview_version') == 2 else None,
                        modified=path.stat().st_mtime, document=document)
    except (OSError, ValueError, TypeError, KeyError, OverflowError):
        return SaveSlot(path, name, True, error='Save unavailable')


# Saves already read, by path: kept while the file's time and size stay the same,
# so that opening the page does not decode every save's preview again.
_READ_SLOTS = {}
_SLOT_LOCK = Lock()


def list_slots(directory=SAVE_DIRECTORY):
    directory = Path(directory)
    entries = []
    for path in directory.glob('*.pop2save'):
        try:
            status = path.stat()
        except OSError:
            continue
        if not stat.S_ISREG(status.st_mode):
            continue
        version = status.st_mtime_ns, status.st_size
        with _SLOT_LOCK:
            cached = _READ_SLOTS.get(path)
        if cached is not None and cached[0] == version:
            entries.append(cached[1])
            continue
        # A click can overtake F1's speculative read. Never hold the cache
        # lock for disk access, or let a late read evict the click's result.
        slot = read_slot(path, path.stem)
        with _SLOT_LOCK:
            if _READ_SLOTS.get(path) is cached:
                _READ_SLOTS.pop(path, None)
                remember(_READ_SLOTS, path, (version, slot), 128)
        entries.append(slot)
    # The order the player gave by dragging (read_order); saves it does not name yet, the
    # ones made since, come first, the newest at the top, as with no order at all.
    order = {name: index for index, name in enumerate(read_order(directory))}
    return tuple(sorted(entries, key=lambda slot: (
        slot.path.name in order, order.get(slot.path.name, 0), -slot.modified, slot.path.name.casefold())))


# The saves' order, as the player arranged them on the page: their file names, top first.
ORDER_FILE = 'order.json'


def read_order(directory=SAVE_DIRECTORY):
    """The file names in the order the player gave them, or none: a missing or damaged
    order file only loses the arrangement, never a save."""
    try:
        with (Path(directory) / ORDER_FILE).open('rb') as stream:
            names = json.loads(stream.read(1 << 20))
    except (OSError, ValueError):
        return []
    if not isinstance(names, list):
        return []
    return [name for name in names if isinstance(name, str) and name.endswith('.pop2save')
            and Path(name).name == name]


def write_order(slots, directory=SAVE_DIRECTORY):
    """Keep these saves' order (top first) for the next listing, written whole or not at all."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    payload = (json.dumps([slot.path.name for slot in slots]) + '\n').encode('utf-8')
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=directory, prefix='.pop2-order-', delete=False) as output:
            temporary = Path(output.name)
            output.write(payload)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, directory / ORDER_FILE)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()


def same_preview(shown, other):
    """Whether two saves' previews look the same: (picture or None, words shown instead)
    as SaveBrowser.draw's preview_shown gives them. Saves at the same level's start or
    checkpoint show the same picture, each its own copy."""
    if shown[0] is None or other[0] is None:
        return shown[0] is other[0] and shown[1] == other[1]
    return shown[0] is other[0] or (shown[0].mode == other[0].mode and shown[0].size == other[0].size
                                    and shown[0].tobytes() == other[0].tobytes())


@dataclass
class SaveBrowser:
    slots: tuple
    mode: str = 'load'
    selected: int = 0
    focus: int = 100
    save_available: bool = True
    confirmation: str | None = None
    error: str = ''
    status: str = ''
    current: SaveSlot | None = None
    active_path: Path | None = None
    preview_provider: object = field(default=None, repr=False)
    scroll: float = 0.0
    scroll_target: float = 0.0
    scroll_velocity: float = 0.0
    editing: str | None = None
    draft: str = ''
    caret: int = 0
    anchor: int = 0
    hovered: int | None = None
    row_chosen: bool = False
    glyph_cache: dict = field(default_factory=dict, repr=False, compare=False)
    text_cache: dict = field(default_factory=dict, repr=False, compare=False)
    preview_cache: dict = field(default_factory=dict, repr=False, compare=False)
    modal_cache: dict = field(default_factory=dict, repr=False, compare=False)
    list_base_cache: dict = field(default_factory=dict, repr=False, compare=False)
    icon_cache: dict = field(default_factory=dict, repr=False, compare=False)
    # The last page drawn in place (see draw) for each kind of picture, visible or not:
    # (list_key, page, focus, scroll); and the parts the last drawing changed in it.
    kept_pages: dict = field(default_factory=dict, repr=False, compare=False)
    # The same for a dialog: (what it shows but its buttons, the page, which buttons were lit).
    kept_dialogs: dict = field(default_factory=dict, repr=False, compare=False)
    # The page's grounds (the picture darkened, the panel framed over it), given by the
    # window: shared by the pages it opens, and F1's warm-up, over the same picture, which
    # draw's background_key names (the window gives a new one for another picture).
    # Darkening a picture of the window's size took about 10 ms at 3440x1440. None: each
    # ground is drawn.
    ground_cache: dict | None = field(default=None, repr=False, compare=False)
    redrawn: list | None = field(default=None, repr=False, compare=False)
    # The wide layout, set by draw from the picture it is given: how many
    # units wider than the classic page the panel is, and where it starts.
    spread: int = field(default=0, compare=False)
    shift: float = field(default=0.0, compare=False)
    name_rows: int = field(default=1, compare=False)   # lines the selected save's name took when last drawn
    # Moving a save by dragging it: the row pressed (None: none), the pointer's height at
    # the press, how far down its row it held it, and where the pointer is now; ``moving``
    # once it went far enough (MOVE_FROM) for the row to follow it.
    held: int | None = field(default=None, compare=False)
    held_from: float = field(default=0.0, compare=False)
    grip: float = field(default=0.0, compare=False)
    held_y: float = field(default=0.0, compare=False)
    moving: bool = field(default=False, compare=False)
    clicked_save: Path | None = field(default=None, init=False, repr=False, compare=False)
    double_pressed: bool = field(default=False, init=False, repr=False, compare=False)

    TABS = ((40, 53, 144, 79), (150, 53, 254, 79))
    ROW_HEIGHT = 42
    WIDE_FROM = menu_theme.WIDE_FROM       # narrower windows keep the classic page, centred
    # The wide page reaches WIDE_PAD units further out on each side than the
    # shared wide layout: in 16:9 its panel is then exactly as wide as the
    # screenshots page's, and the preview can be as tall as the list's first five rows.
    WIDE_PAD = 8
    WIDE_PREVIEW = menu_theme.WIDE_SPREAD + 2 * WIDE_PAD   # a 16:9 window: up to here the extra width enlarges the preview
    DETAIL_GAP = 49      # wide page: the details never climb above name (22) + Rename tip (4 + 17) + 6
    WIDE_LIMIT = 222     # wider windows give the list a little more room for long names, then stop (before the pad)
    MOVE_FROM = 4        # how far the pointer goes, pressed on a save, before the save moves with it
    EDGE = 16            # a save held this near the list's top or foot scrolls it
    EDGE_SPEED = 260     # units a second, the pointer at the edge or past it

    def __post_init__(self):
        if self.mode == 'save' and not self.slots and self.focus == 100:
            self.focus = 29

    @classmethod
    def wide_layout(cls, width, height, basis=510):
        """(spread, shift) for a picture of this size; (0, 0) for the classic page.

        The page is 384 units tall. A window wide enough gets a wider panel:
        a larger preview with the save's details beside it. Wider than 16:9,
        the list grows a little so that long names fit; beyond that the panel
        is centred instead of being stretched. The saves page then reaches
        WIDE_PAD units further out on each side.
        """
        spread, shift = menu_theme.wide_layout(width, height, basis, cls.WIDE_LIMIT)
        if not spread:
            return 0, 0.0
        return spread + 2 * cls.WIDE_PAD, shift - cls.WIDE_PAD

    def pixel_rect(self, rect, size):
        """A rectangle of the page in the pixels of a visible picture of this size, as draw places it."""
        sy = size[1] / 384
        sx = sy if self.spread else size[0] / 510
        return (round((rect[0] - 1 + self.shift) * sx), round(rect[1] * sy),
                round((rect[2] - 1 + self.shift) * sx), round(rect[3] * sy))

    def framed(self, size):
        """The framed panel on top, as draw lays it on a visible picture of this size (the
        dialog's while one is open): (its rectangle, the page's point to the picture's
        pixel, how far its frame may reach), for menu_theme.scaled_frame."""
        sy = size[1] / 384
        sx = sy if self.spread else size[0] / 510
        shift = self.shift

        def point(x, y):
            return round((x - 1 + shift) * sx), round(y * sy)

        wide = (math.ceil(1 - shift), 0, math.floor(510 + self.spread + shift), 383) if self.spread else None
        return (self.DIALOG if self.confirmation or self.editing else self.PANEL), point, wide

    @property
    def list_growth(self):
        return max(0, self.spread - self.WIDE_PREVIEW)

    @property
    def right(self):
        return 472 + self.spread

    @property
    def PANEL(self):
        return 28, 16, 484 + self.spread, 368

    @property
    def LIST(self):
        return 40, 99, 228 + self.list_growth, 321

    @property
    def PREVIEW(self):
        if not self.spread:
            return 238, 99, 472, 267
        left = 238 + self.list_growth
        # In 16:9 and wider its foot is level with the fifth row's (306).
        width = 288 - max(0, self.WIDE_PREVIEW - self.spread)
        return left, 99, left + width, 99 + round((width - 2) * 365 / 510) + 2   # a save picture's own shape

    @property
    def DETAILS(self):
        """Where the save's name and details start: (x, y)."""
        return (self.PREVIEW[2] + 10, 99) if self.spread else (238, 270)

    @property
    def RENAME(self):
        # A long name takes two lines; the highlight then covers both (draw sets name_rows).
        x, y = self.DETAILS
        # The box is only as tall as the quill (22).
        return x, y, self.right, y + 22 + (self.name_rows - 1) * (11 if self.spread else 2)

    @property
    def NAME_AREA(self):
        """All that the Rename highlight and its tip change: the name's lines, their
        underline, the highlight and the tip (above the name under the preview, below it
        on the wide page), for the name as last drawn."""
        x, y = self.DETAILS
        extra = 11 * (self.name_rows - 1)
        bottom = max(self.RENAME[3], y + 19 + extra)   # the last line's underline is at y + 16 + extra
        if self.spread:
            return x, y, self.right, max(bottom, y + 43 + extra)
        return x, y - 19, self.right, bottom

    @property
    def FOOTER(self):
        # The wide page keeps the buttons' sizes and moves the two actions to its right edge.
        return ((40, 328, 108, 356), (116, 328, 196, 356),
                (204 + self.spread, 328, 324 + self.spread, 356), (332 + self.spread, 328, self.right, 356))

    @property
    def DETAIL_AREA(self):
        """All that another selected save changes right of the list: its preview, and its
        name and details with their highlight, tip and message, however many lines its name
        takes; down to just above the footer, which it never reaches."""
        return self.PREVIEW[0], self.PREVIEW[1], self.right, self.FOOTER[0][1] - 1

    @property
    def DIALOG(self):
        half = self.spread // 2
        return 80 + half, 121, 432 + half, 270

    @property
    def NAME_FIELD(self):
        half = self.spread // 2
        return 100 + half, 166, 412 + half, 199

    @property
    def CONFIRM(self):
        half = self.spread // 2
        return (100 + half, 222, 246 + half, 252), (258 + half, 222, 412 + half, 252)

    @property
    def items(self):
        return self.slots

    @property
    def footer_rects(self):
        # Loading has one action: it stands alone at the page's right edge, as wide as New save.
        return self.FOOTER if self.mode == 'save' else (*self.FOOTER[:2], self.FOOTER[3])

    @property
    def entry(self):
        return self.items[self.selected] if self.items else SaveSlot(Path(), 'No saved games')

    @property
    def detail(self):
        return self.current if self.mode == 'save' and self.current and (
            not self.entry.exists or self.editing == 'create') else self.entry

    @property
    def max_scroll(self):
        return max(0, len(self.items) * self.ROW_HEIGHT - (self.LIST[3] - self.LIST[1]))

    def ensure_visible(self, immediate=False):
        top, bottom = self.selected * self.ROW_HEIGHT, (self.selected + 1) * self.ROW_HEIGHT
        height = self.LIST[3] - self.LIST[1]
        self.scroll_target = max(0, min(self.max_scroll,
            top if top < self.scroll_target else bottom - height if bottom > self.scroll_target + height
            else self.scroll_target))
        if immediate:
            self.scroll = self.scroll_target
            self.scroll_velocity = 0

    def wheel(self, steps):
        if self.confirmation or self.editing:
            return False
        target = max(0, min(self.max_scroll, self.scroll_target + steps * self.ROW_HEIGHT))
        changed = target != self.scroll_target
        self.scroll_target = target
        return changed

    def animate(self, seconds):
        if self.editing or self.confirmation:
            return False
        pull = self.edge_pull
        if pull:
            # The held save stays under the pointer: the list itself moves, at once.
            self.scroll = self.scroll_target = max(0, min(self.max_scroll,
                self.scroll + pull * self.EDGE_SPEED * min(0.05, max(0, seconds))))
            self.scroll_velocity = 0
            return True
        distance = self.scroll_target - self.scroll
        if abs(distance) < 0.025 and abs(self.scroll_velocity) < 0.1:
            self.scroll = self.scroll_target
            self.scroll_velocity = 0
            return False
        # Exact critically damped motion keeps both position and velocity
        # continuous when the wheel changes direction or frame rate varies.
        seconds = max(0, seconds)
        decay = math.exp(-24 * seconds)
        offset = -distance
        change = (self.scroll_velocity + 24 * offset) * seconds
        self.scroll = self.scroll_target + (offset + change) * decay
        self.scroll_velocity = (self.scroll_velocity - 24 * change) * decay
        if self.scroll < 0 or self.scroll > self.max_scroll:
            self.scroll = max(0, min(self.max_scroll, self.scroll))
            self.scroll_velocity = 0
        return True

    @property
    def primary_enabled(self):
        return self.entry.exists and (self.save_available if self.mode == 'save' else not self.entry.error)

    @staticmethod
    def contains(rect, x, y):
        return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]

    def row_rect(self, row):
        top = self.LIST[1] + row * self.ROW_HEIGHT - self.scroll
        return 40, top, 222 + self.list_growth, top + self.ROW_HEIGHT - 3

    def hit(self, x, y):
        if self.confirmation or self.editing:
            if self.editing and self.contains(self.NAME_FIELD, x, y):
                return 32
            return next((30 + index for index, rect in enumerate(self.CONFIRM)
                         if self.contains(rect, x, y)), None)
        controls = dict(enumerate(self.TABS))
        if self.contains(self.LIST, x, y):
            if x >= 223 + self.list_growth and self.max_scroll:
                return 24
            return next((100 + row for row in range(len(self.items))
                         if self.contains(self.row_rect(row), x, y)), None)
        if self.entry.exists and not self.entry.error:
            controls[25] = self.RENAME
        controls.update(zip((28, 26, 27, 29), self.footer_rects))
        return next((index for index, rect in controls.items() if self.contains(rect, x, y)), None)

    def hover(self, x, y):
        index = self.hit(x, y)
        changed = (index == 25) != (self.hovered == 25)
        if self.editing:
            changed = index != self.hovered
            self.hovered = index
            return changed
        self.hovered = index
        if index is None or index == self.focus:
            return changed
        self.focus = index
        return True

    def begin_move(self, x, y, *, double=False):
        """Track a row press until it becomes a drag or a completed click."""
        clicked_save, self.clicked_save = self.clicked_save, None
        self.held, self.moving, self.double_pressed = None, False, False
        if len(self.items) < 2 and self.mode != 'load':
            return False
        index = self.hit(x, y)
        if index is None or not 100 <= index < 100 + len(self.items):
            return False
        self.held, self.held_from, self.held_y = index - 100, y, y
        self.grip = y - self.row_rect(self.held)[1]
        self.double_pressed = double and self.items[self.held].path == clicked_save
        return True

    @property
    def held_top(self):
        """Where the save being moved is, its row's top in the list's own units (row 0 at 0)."""
        top = self.held_y - self.grip - self.LIST[1] + self.scroll
        return max(0, min((len(self.items) - 1) * self.ROW_HEIGHT, top))

    @property
    def drop(self):
        """The place the save being moved would take: the row nearest to it."""
        return max(0, min(len(self.items) - 1, round(self.held_top / self.ROW_HEIGHT)))

    def shown(self, place):
        """The save drawn at this place in the list: while one is moved, the others close up
        around the place it would take (drop)."""
        if not self.moving or self.held is None:
            return place
        drop, held = self.drop, self.held
        if place == drop:
            return held
        others = place if place < drop else place - 1   # its place among the saves not moved
        return others if others < held else others + 1

    def move_held(self, x, y):
        """The pointer, still pressed, at (x, y): whether the page changed."""
        if self.held is None or self.confirmation or self.editing:
            self.held, self.moving = None, False
            return False
        if not self.moving and abs(y - self.held_from) < self.MOVE_FROM:
            return False
        if len(self.items) < 2:
            self.held = None
            return False
        before = self.moving, self.drop, self.held_top
        self.moving, self.held_y = True, y
        self.hovered = None
        return (self.moving, self.drop, self.held_top) != before

    @property
    def edge_pull(self):
        """How fast the list scrolls under a save held at its top or foot (-1 to 1 of EDGE_SPEED)."""
        if not self.moving or self.held is None:
            return 0
        top, bottom = self.LIST[1] + self.EDGE - self.held_y, self.held_y - (self.LIST[3] - self.EDGE)
        if top > 0 and self.scroll > 0:
            return -min(1, max(0.25, top / self.EDGE))
        if bottom > 0 and self.scroll < self.max_scroll:
            return min(1, max(0.25, bottom / self.EDGE))
        return 0

    def end_move(self, point=None):
        """Finish a row drag or load after a double-click on the same save."""
        if self.held is None:
            return None
        moving, held, drop = self.moving, self.held, self.drop
        self.held, self.moving = None, False
        if not moving:
            if (self.mode == 'load' and self.primary_enabled and held == self.selected
                    and point is not None and abs(point[1] - self.held_from) < self.MOVE_FROM
                    and self.hit(*point) == 100 + held):
                if self.double_pressed:
                    return 'slot_load'
                self.clicked_save = self.entry.path
            return None
        if drop == held:
            return 'changed'
        return self.move_slot(held, drop)

    def move_slot(self, start, end):
        slots = list(self.slots)
        slots.insert(end, slots.pop(start))
        self.slots = tuple(slots)
        self.selected, self.focus = end, 100 + end
        self.error = self.status = ''
        self.ensure_visible()
        return 'slot_move'

    def switch(self, mode):
        self.mode = mode
        self.selected = 0
        if mode == 'load' and self.slots:
            self.selected = max((index for index, slot in enumerate(self.slots)
                                 if slot.exists and not slot.error),
                                key=lambda index: self.slots[index].modified, default=self.selected)
        self.selected = next((i for i, slot in enumerate(self.slots)
                              if slot.path == self.active_path and not slot.error), self.selected)
        self.error = self.status = ''
        self.scroll = self.scroll_target = 0
        self.scroll_velocity = 0
        self.ensure_visible(immediate=True)

    def edit_name(self, mode):
        self.editing = mode
        self.hovered = None
        self.draft = self.entry.name if mode == 'rename' else (
            f'Level {self.current.level} - {"Checkpoint" if self.current.resume == "Checkpoint" else "Start"}'
            if self.current else 'Saved game')
        self.caret, self.anchor, self.focus = len(self.draft), 0, 32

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
            if key in ('BackSpace', 'Delete'):
                char = ''  # Tk supplies control characters for these keys on Windows.
            if start == end and not char:
                start, end = (max(0, start - 1), end) if key == 'BackSpace' else (start, min(len(self.draft), end + 1))
            char = ''.join(c for c in char if c.isprintable())[:48 - len(self.draft) + end - start]
            self.draft = self.draft[:start] + char + self.draft[end:]
            self.caret = self.anchor = start + len(char)

    def activate(self):
        self.row_chosen = False
        if self.editing:
            if self.focus == 31:
                if self.draft.strip():
                    return 'slot_create' if self.editing == 'create' else 'slot_rename'
                self.focus = 32
            if self.focus == 30:
                self.editing, self.focus = None, 27
            return 'changed'
        if not self.confirmation and 100 <= self.focus < 100 + len(self.items):
            self.selected = self.focus - 100
        if self.confirmation:
            if self.focus == 31:
                return 'slot_' + self.confirmation
            self.confirmation = None
            self.focus = 27
        elif self.focus in (0, 1):
            self.switch('save' if self.focus == 0 else 'load')
        elif self.focus == 28:
            return 'save_back'
        elif self.focus == 29 and self.mode == 'save' and self.save_available:
            self.edit_name('create')
        elif self.focus == 25 and self.entry.exists and not self.entry.error:
            self.edit_name('rename')
        elif self.focus == 26 and self.entry.exists:
            self.confirmation, self.focus = 'delete', 30
        elif (self.focus == 27 or self.focus >= 100) and self.primary_enabled:
            if self.mode == 'load' or self.entry.exists:
                self.confirmation, self.focus = self.mode, 30
            else:
                self.edit_name('create')
        return 'changed'

    def click(self, x, y):
        index = self.hit(x, y)
        if index is None:
            return 'changed'
        self.focus = index
        self.row_chosen = False
        if index == 24:
            self.scroll_target = self.max_scroll * (y - self.LIST[1]) / (self.LIST[3] - self.LIST[1])
            return 'changed'
        if not self.confirmation and not self.editing and index >= 100:
            self.row_chosen = True
            self.selected = index - 100
            self.error = self.status = ''
            if not self.entry.exists and self.save_available:
                self.edit_name('create')
            return 'changed'
        return self.activate()

    def key(self, key, backwards=False, char='', control=False):
        self.held, self.moving = None, False
        self.clicked_save = None
        if self.editing:
            if key == 'Escape':
                self.editing, self.focus = None, 27
            elif key in ('Return', 'KP_Enter') or key == 'space' and self.focus in (30, 31):
                if self.focus == 32:
                    self.focus = 31
                return self.activate()
            elif key == 'Tab':
                controls = (32, 30, 31)
                self.focus = controls[(controls.index(self.focus) + (-1 if backwards else 1)) % 3]
            elif self.focus == 32:
                self.edit_text(key, char, control, backwards)
            return 'changed'
        if key == 'Escape':
            if self.confirmation:
                self.confirmation, self.focus = None, 27
                return 'changed'
            return 'save_back'
        if key in ('Return', 'KP_Enter', 'space'):
            # Pointer motion changes the highlight, but Enter acts on the chosen row.
            if self.row_chosen and not self.confirmation and key != 'space':
                self.focus = 100 + self.selected
            return self.activate()
        if self.confirmation:
            if key in ('Left', 'Right', 'Up', 'Down', 'Tab'):
                self.focus = 31 if self.focus == 30 else 30
        elif key in ('Up', 'Down') and control:
            # Ctrl with an arrow moves the selected save, as dragging it does.
            end = self.selected + (-1 if key == 'Up' else 1)
            if self.entry.exists and 0 <= end < len(self.items):
                return self.move_slot(self.selected, end)
        elif key in ('Up', 'Down'):
            self.selected = max(0, min(len(self.items) - 1, self.selected + (-1 if key == 'Up' else 1)))
            self.focus = 100 + self.selected
            self.ensure_visible()
            self.error = self.status = ''
        elif key in ('Prior', 'Next'):
            self.selected = max(0, min(len(self.items) - 1, self.selected + (-5 if key == 'Prior' else 5)))
            self.focus = 100 + self.selected
            self.ensure_visible()
        elif key == 'Tab':
            self.row_chosen = False
            controls = (0, 1, 100 + self.selected) + (
                (25,) if self.entry.exists and not self.entry.error else ()) + (
                28, 26, 27) + ((29,) if self.mode == 'save' else ())
            position = controls.index(self.focus) if self.focus in controls else 2
            self.focus = controls[(position + (-1 if backwards else 1)) % len(controls)]
        elif key == 'Delete' and self.entry.exists:
            self.row_chosen = False
            self.confirmation, self.focus = 'delete', 30
        return 'changed'

    def draw(self, viewport, font, *, visible=False, background_key=None, in_place=False):
        """The page over ``viewport``, as a picture of its size.

        ``in_place`` is for a caller that shows each page before it asks for the next (the
        window): a page that differs from the last one drawn so only in the focus, the
        scroll or the save selected (over a ground kept, background_key) is that same
        picture, drawn over again where they changed, and ``redrawn``
        lists those parts as (box in pixels, the pixels it had or None where all of it
        changed). It is None when the page is a new picture. Copying the window-sized page
        for each button or save the pointer reached took about 2.5 ms at 3440x1440.
        """
        modal = self.confirmation or self.editing
        self.spread, self.shift = self.wide_layout(*viewport.size, 510 if visible else 512)
        grown, right, half = self.list_growth, self.right, self.spread // 2
        # How far the wide page's frame may reach, in the page's own units.
        wide = (math.ceil(int(visible) - self.shift), 0,
                math.floor(int(visible) + 509 + self.spread + self.shift), 383) if self.spread else None
        key = (viewport.size, visible, id(font), background_key if background_key is not None else id(viewport),
               self.mode, self.selected, id(self.slots), id(self.current), self.scroll,
               self.error, self.status, self.save_available, self.editing, self.active_path,
               menu_theme.current().name)
        cached = self.modal_cache.get(key) if modal else None
        # A dialog changes with the pointer and the keys only in its buttons: the page last
        # drawn in place with it is drawn over again in those. Copying the darkened page and
        # laying the dialog over it again took about 5 ms a step at 3440x1440.
        dialog_key = (key, self.confirmation, self.editing, self.entry.name, self.draft, self.caret,
                      self.anchor, self.focus == 32) if modal else None
        lit_buttons = tuple(self.focus == index or bool(self.editing) and self.hovered == index
                            for index in (30, 31)) if modal else None
        kept_dialog = self.kept_dialogs.get(visible) if in_place and modal else None
        if kept_dialog is not None and kept_dialog[0] != dialog_key:
            kept_dialog = None
        # Not the focus: the list, the tabs, the footer and the save's name with its Rename
        # highlight and tip are drawn on every frame. The highlight was the page's own: the
        # window's page and the game's resolution's, each with and without it, outgrew the
        # three pages kept, and each pass over the name drew both pages again (70-85 ms at
        # 3440x1440).
        list_key = key[:8] + key[9:]
        # A dialog opens over the page as it was, darkened: the one kept under the list for
        # no dialog (list_key without what is edited). Drawing that page again from the
        # game's picture took about 40 ms at 3440x1440.
        list_base = (self.list_base_cache.get(list_key) if not modal else
                     self.list_base_cache.get(list_key[:11] + (None,) + list_key[12:])
                     if cached is None and kept_dialog is None else None)
        # The ground: the picture darkened, the panel framed over it; kept (ground_cache)
        # for a picture that background_key names.
        grounds = self.ground_cache if background_key is not None else None
        ground_key = (viewport.size, visible, background_key, self.spread, self.shift, key[-1])
        ground = grounds.get(ground_key) if grounds is not None else None
        named = self.focus == 25, self.hovered == 25   # what the name part shows of the pointer and keys
        # The page last drawn in place is drawn over again where it changed. Another save
        # selected (the arrows held) changes it only in two rows, the preview with the
        # details and the footer, drawn again over the ground: a new page took about 40 ms
        # a step at 3440x1440, with the window's comparing it whole.
        kept = (self.kept_pages.get(visible) if in_place and not modal
                and (list_base is not None or ground is not None) else None)
        if kept is not None and kept[0] != list_key and (
                ground is None or kept[0][:5] + kept[0][6:] != list_key[:5] + list_key[6:]):
            kept = None
        self.redrawn = None
        if not modal:
            self.modal_cache.clear()
            self.kept_dialogs.clear()
        image = (kept[1] if kept is not None else kept_dialog[1] if kept_dialog is not None else
                 cached.copy() if cached is not None else
                 list_base.copy() if list_base is not None else None)
        gold, white, muted, cyan = c('#f4d873'), c('#eeeeee'), c('#999999'), c('#77c9dc')
        sx, sy = viewport.width / (510 if visible else 512), viewport.height / 384
        if self.spread:
            sx = sy   # the wide page is not stretched: it has more units across
        origin = (0, 0)

        def point(x, y):
            return round((x - int(visible) + self.shift) * sx) - origin[0], round(y * sy) - origin[1]

        def rectangle(rect, **colors):
            draw.rectangle((*point(*rect[:2]), *point(*rect[2:])),
                           width=max(1, round(min(sx, sy))), **colors)

        if image is None:
            if ground is not None:
                image = ground.copy()
            else:
                image = menu_theme.page_ground(viewport, 150)
                draw = ImageDraw.Draw(image)
                if not menu_theme.panel_scaled(image, self.PANEL, point, wide):
                    rectangle(self.PANEL, fill=c('#181818'), outline=c('#858585'))
                if grounds is not None:
                    if len(grounds) >= 4:
                        grounds.clear()
                    grounds[ground_key] = image.copy()
        draw = ImageDraw.Draw(image)

        def line(points, color, width=1):
            draw.line([point(x, y) for x, y in points], fill=color,
                      width=max(1, round(width * min(sx, sy))))

        def glyphs(value, color):
            encoded = str(value).encode('mac_roman', errors='replace')
            value = bytes(code if code in font.glyphs else 63 for code in encoded).decode('mac_roman')
            key = id(font), value, color
            if key not in self.glyph_cache:
                remember(self.glyph_cache, key, font.text(value, color))
            return self.glyph_cache[key]

        def text(value, x, y, color=white, width=190, small=False, ellipsize=False, align='left'):
            if not value:
                return
            key = id(font), str(value), color, width, small, ellipsize, sx, sy
            cached = self.text_cache.get(key)
            glyph, drop = cached if cached is not None else (None, 0)
            if glyph is None:
                if ellipsize and glyphs(value, color).width * 0.7 > width:
                    while value and glyphs(value + '...', color).width * 0.7 > width:
                        value = value[:-1]
                    value += '...'
                glyph = glyphs(value, color)
                ink = glyph.getbbox()
                if ink:
                    glyph = glyph.crop((0, ink[1], glyph.width, ink[3]))
                fit = width / max(1, glyph.width)
                scale = min(0.7 if small else 1, fit)
                # Whole window pixels per font pixel where that is near (crisp).
                scale_x = crisp(scale, sx, fit)
                scale_y = crisp(scale, sy) if scale_x != scale else scale
                size = (max(1, round(glyph.width * scale_x * sx)),
                        max(1, round(glyph.height * scale_y * sy)))
                if glyph.size != size:
                    glyph = glyph.resize(size, Image.Resampling.NEAREST)
                # y is where capitals start: a taller letter (l, ?) or a lower first ink
                # (only small letters) must not move the line's baseline.
                drop = ((ink[1] if ink else 0) - cap_top()) * scale_y
                remember(self.text_cache, key, (glyph, drop))
            x, y = point(x, y + drop)
            x -= glyph.width if align == 'right' else glyph.width // 2 if align == 'center' else 0
            image.paste(glyph, (x, y), glyph)

        def cap_top():
            ink = glyphs('H', white).getbbox()
            return ink[1] if ink else 0

        def button(rect, label, index, enabled=True, active=False, centered=False):
            highlighted = self.focus == index or self.editing and self.hovered == index
            rectangle(rect, fill=c('#303030') if highlighted else c('#222222'),
                      outline=gold if highlighted else cyan if active else c('#626262'))
            if centered:   # dialog buttons, like the other menus' dialogs: the label in the middle
                text(label, (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2 - 5,
                     white if enabled else muted, rect[2] - rect[0] - 20, align='center')
            else:
                text(label, rect[0] + 10, rect[1] + 7, white if enabled else muted, rect[2] - rect[0] - 20)

        # The tabs and the footer by their focus: rectangle and label. Loading has no New
        # save, which the zip leaves out.
        buttons = {0: (self.TABS[0], 'Save'), 1: (self.TABS[1], 'Load'), **dict(zip((28, 26, 27, 29), zip(
            self.footer_rects, ('Back', 'Delete', 'Overwrite' if self.mode == 'save' else 'Load game', 'New save'))))}

        def lit(index):
            rect, label = buttons[index]
            if index in (0, 1):
                button(rect, label, index, active=self.mode == label.lower())
                return
            enabled = (self.entry.exists if index == 26 else self.primary_enabled if index == 27
                       else self.save_available if index == 29 else True)
            button(rect, label, index, enabled, active=index == 29 and enabled)

        def draw_buttons():
            # The tabs and the footer light up with the pointer: drawn on every frame, over a
            # page kept whatever has the focus, so that passing over them draws no page again.
            for index in buttons:
                lit(index)

        def drawn(rect):   # the pixels rectangle covers for rect
            return (*point(*rect[:2]), *(edge + 1 for edge in point(*rect[2:])))

        def list_rows(clip, rows):
            """Draw these rows, cut to ``clip`` (pixels), over the list's ground."""
            nonlocal image, draw, origin
            # Allocate only the clipped part, not another full-window layer. It starts with
            # the list's own ground, which the rows cover, so it is pasted rather than
            # composited (about 2 ms a frame at 3440x1440).
            background = image
            origin = clip[:2]
            image = Image.new('RGBA', (clip[2] - clip[0], clip[3] - clip[1]), c('#181818'))
            draw = ImageDraw.Draw(image)
            moving = self.moving and self.held is not None

            def row_at(index, rect, lifted=False):
                slot = self.items[index]
                selected = self.selected == index
                current = slot.path == self.active_path
                rectangle(rect, fill=c('#253033') if selected else c('#222222'),
                          outline=gold if lifted or self.focus == 100 + index and not moving
                          else cyan if selected else c('#404040'))
                text(slot.name, rect[0] + 8, rect[1] + 7, cyan if selected else white, 100 + grown, True, True)
                text(f'Level {slot.level}' if slot.level else '---', rect[2] - 8, rect[1] + 7,
                     muted, 59, True, align='right')
                if current:
                    line(((rect[0] + 2, rect[1] + 3), (rect[0] + 2, rect[3] - 3)), cyan)
                    text('Current', rect[0] + 8, rect[1] + 25, cyan, 42, True)
                text(slot.error or slot.date, rect[2] - 8, rect[1] + 25,
                     muted, (120 if current else 164) + grown, True, align='right')

            for row in rows:
                rect = self.row_rect(row)
                if rect[3] <= self.LIST[1] or rect[1] >= self.LIST[3]:
                    continue
                if moving and row == self.drop:
                    # The place the save being moved would take, left open for it.
                    rectangle(rect, fill=c('#181818'), outline=c('#303030'))
                else:
                    row_at(self.shown(row), rect)
            if moving:
                # The save being moved, over the others, under the pointer.
                left, _, right_edge, _ = self.row_rect(0)
                top = self.LIST[1] + self.held_top - self.scroll
                row_at(self.held, (left, top, right_edge, top + self.ROW_HEIGHT - 3), lifted=True)
            background.paste(image, origin)
            image, origin = background, (0, 0)
            draw = ImageDraw.Draw(image)

        def draw_list():
            rectangle(self.LIST, fill=c('#181818'))
            list_rows((*point(*self.LIST[:2]), *point(*self.LIST[2:])), range(len(self.items)))
            if not self.items:
                text('No saved games', 50, 181, muted, 168 + grown, True)
            if self.max_scroll:
                height = self.LIST[3] - self.LIST[1]
                thumb = max(16, height * height / (len(self.items) * self.ROW_HEIGHT))
                top = self.LIST[1] + (height - thumb) * self.scroll / self.max_scroll
                rectangle((225 + grown, self.LIST[1], 227 + grown, self.LIST[3]), fill=c('#303030'))
                rectangle((225 + grown, top, 227 + grown, top + thumb), fill=c('#858585'))

        slot = self.detail
        can_rename = self.entry.exists and not self.entry.error
        column, top = self.DETAILS
        name_x, name_width = (column + 24, right - column - 24) if can_rename else (column, right - column)
        lines_key = 'name lines', id(font), slot.name, name_width
        name_lines = self.text_cache.get(lines_key)
        if name_lines is None:
            name_lines = [slot.name]
            if glyphs(slot.name, gold).width * 0.7 > name_width:
                positions = range(1, len(slot.name))
                word_breaks = [i for i in positions if slot.name[i].isspace()]
                candidates = word_breaks or positions
                split = min(candidates, key=lambda i: max(
                    glyphs(slot.name[:i].rstrip(), gold).width,
                    glyphs(slot.name[i:].lstrip(), gold).width))
                name_lines = [slot.name[:split].rstrip(), slot.name[split:].lstrip()]
            remember(self.text_cache, lines_key, name_lines)
        self.name_rows = len(name_lines)   # before RENAME and NAME_AREA are read
        extra = 11 * (len(name_lines) - 1)   # how much lower the name's block ends

        def name_part():
            """The save's name with its Rename highlight and tip, then its details."""
            highlighted = can_rename and self.focus == 25 and not modal
            name_color = cyan if highlighted else gold
            if highlighted:
                rectangle(self.RENAME, fill=c('#202a2d'))
            if can_rename:
                feather = rename_quill()
                # Fit the detailed source directly to the output pixels, not a
                # tiny intermediate icon that loses detail before upscaling.
                scale = min(16 / feather.width, 20 / feather.height)
                size = max(1, round(feather.width * scale * sx)), max(1, round(feather.height * scale * sy))
                if size not in self.icon_cache:
                    remember(self.icon_cache, size, feather.resize(size, Image.Resampling.NEAREST), 8)
                # Level with the middle of the name, one line or two.
                image.paste(self.icon_cache[size], point(column + 1, top + 1 + extra / 2), self.icon_cache[size])
            for index, value in enumerate(name_lines):
                y = top + 6 + index * 11
                text(value, name_x, y, name_color, name_width, True)
                if highlighted:
                    width = min(name_width, glyphs(value, name_color).width * crisp(0.7, sx))
                    line(((name_x, y + 10), (name_x + width, y + 10)), cyan)
            if can_rename and self.hovered == 25 and not modal:
                # Wide page: under the name, in the room kept above the details (DETAIL_GAP).
                tip = top + 26 + extra if self.spread else top - 19
                rectangle((right - 110, tip, right, tip + 17), fill=c('#303030'))
                text('Rename save', right - 102, tip + 5, white, 94, True)
            resume = {'Level start': 'Resumes at level start',
                      'Checkpoint': 'Resumes at checkpoint'}.get(slot.resume, slot.resume)
            message = self.error or self.status
            message_color = c('#ff9b9b') if self.error else muted
            if self.spread:
                # Beside the preview: one detail on each line; messages go under the preview.
                # The details sit in the column's lower corner, the last line's foot level with the preview's,
                # clear of the name and of the Rename tip under it, so hovering moves nothing.
                below = max(top + extra + self.DETAIL_GAP, self.PREVIEW[3] - 37)
                text(slot.resume, column, below, muted, right - column, True)
                text(slot.date, column, below + 14, muted, right - column, True)
                if slot.capacity is not None:
                    text(f'Life {slot.capacity}', column, below + 28, muted, right - column, True)
                text(message, self.PREVIEW[0], self.PREVIEW[3] + 5, message_color,
                     right - self.PREVIEW[0], True)
            else:
                text(resume, name_x, 295, muted, name_width, True)
                if slot.capacity is not None:
                    text(f'Life {slot.capacity}', 472, 309, muted, 64, True, align='right')
                text(message or slot.date, name_x, 309, message_color,
                     name_width - 70 if slot.capacity is not None else name_width, True)

        def preview_shown():
            """What the preview shows of the selected save: (the key its picture is kept by,
            the picture or None, the words shown instead)."""
            source_key = ('source', slot.path, slot.modified, id(slot.document), id(slot.preview), id(self.preview_provider))
            if source_key not in self.preview_cache:
                try:
                    preview = (self.preview_provider(slot) if slot.document is not None
                        and self.preview_provider is not None and slot.preview is None else slot.preview)
                except (OSError, ValueError):
                    preview = None
                remember(self.preview_cache, source_key, preview, 8)
            preview = self.preview_cache[source_key]
            return source_key, preview, None if preview is not None else (
                slot.error or ('No preview' if self.items else 'No saved games'))

        def preview_part():
            """The selected save's picture in its frame, which it covers."""
            source_key, preview, words = preview_shown()
            shown_left, shown_top, shown_right, shown_bottom = self.PREVIEW
            rectangle(self.PREVIEW, fill=c('#0c0c0c'), outline=c('#626262'))
            if preview is not None:
                pos = point(shown_left + 1, shown_top + 1)
                edge = point(shown_right - 1, shown_bottom - 1)
                size = max(1, edge[0] - pos[0]), max(1, edge[1] - pos[1])
                # Kept in the page's mode: pasting the window's picture into it converted it
                # each time (about 0.5 ms at 3440x1440).
                fit_key = ('fit', source_key, size, image.mode)
                if fit_key not in self.preview_cache:
                    remember(self.preview_cache, fit_key,
                             preview.resize(size, Image.Resampling.NEAREST).convert(image.mode), 8)
                image.paste(self.preview_cache[fit_key], pos)
            else:
                text(words, shown_left + 28, shown_top + 74, muted, shown_right - shown_left - 50)

        def name_over(clip):
            """The name part drawn again over the page kept under it, cut to ``clip`` (pixels):
            the page kept under the list and the buttons (list_base), or else the ground with
            the preview, the only other part of the page right of the list and above the
            footer (DETAIL_AREA)."""
            nonlocal image, draw, origin
            pictured = drawn(self.PREVIEW)
            background, origin = image, clip[:2]
            image = list_base.crop(clip) if list_base is not None else ground.crop(clip)
            draw = ImageDraw.Draw(image)
            if list_base is None and (pictured[0] < clip[2] and clip[0] < pictured[2]
                                      and pictured[1] < clip[3] and clip[1] < pictured[3]):
                preview_part()
            name_part()
            background.paste(image, origin)
            image, origin = background, (0, 0)
            draw = ImageDraw.Draw(image)

        moved = (self.drop, self.held_top) if self.moving and self.held is not None else None

        def keep(shows=None):
            # Kept with what its preview shows (preview_shown, but its key), ``shows`` if known.
            if in_place:
                self.kept_pages[visible] = (list_key, image, self.focus, self.scroll, named, moved,
                                            preview_shown()[1:] if shows is None else shows)
            return image

        if kept is not None:
            # The page last drawn in place, drawn over again where the focus or the scroll
            # changed, each part with the theme's sign over it.
            parts = self.redrawn = []

            def again(box, paint, *args, compare=True):
                box = (max(0, box[0]), max(0, box[1]), min(image.width, box[2]), min(image.height, box[3]))
                if box[0] < box[2] and box[1] < box[3]:
                    before = image.crop(box) if compare else None
                    paint(*args)
                    menu_theme.watermark(image, self.PANEL, point, within=box)
                    parts.append((box, before))

            was_key, _, focus, scroll, shown, was_moved, shows = kept
            listed = (*point(*self.LIST[:2]), *point(*self.LIST[2:]))   # where the rows are drawn
            # Another save selected: its preview, unless it shows the same, which covers its
            # frame; its name and details right of the preview and under it, over the ground
            # (or the page kept under the list for it); the footer's buttons, which cover all
            # that DETAIL_AREA might reach of them; and the rows it left and reached.
            selected = was_key[5] if was_key != list_key else None
            if selected is not None:
                was_shown, shows = shows, preview_shown()[1:]
                pictured = drawn(self.PREVIEW)
                if not same_preview(was_shown, shows):
                    again(pictured, preview_part, compare=False)   # another picture changes all over
                area, name_box = drawn(self.DETAIL_AREA), drawn(self.NAME_AREA)
                # Under the classic page's preview, from the Rename tip over its foot.
                below = pictured[3] if name_box[0] >= pictured[2] else min(pictured[3], name_box[1])
                boxes = (pictured[2], area[1], area[2], area[3]), (area[0], below, pictured[2], area[3])
            else:
                boxes = (drawn(self.NAME_AREA),) if shown != named else ()
            for area in boxes:
                area = (max(0, area[0]), max(0, area[1]), min(image.width, area[2]), min(image.height, area[3]))
                again(area, name_over, area)
            lit_again = {index for index in (focus, self.focus) if focus != self.focus and index in buttons}
            if selected is not None:
                lit_again.update(index for index in buttons if index not in (0, 1))
            for index in sorted(lit_again):
                again(drawn(buttons[index][0]), lit, index)
            rows = {index - 100 for index in ((focus, self.focus) if focus != self.focus else ())
                    if isinstance(index, int) and 100 <= index < 100 + len(self.items)}
            if selected is not None:
                rows.update(row for row in (selected, self.selected) if 0 <= row < len(self.items))
            if scroll != self.scroll or was_moved != moved:
                again(drawn(self.LIST), draw_list, compare=False)   # a list that moved changes all over
            elif moved is None and was_moved is None:
                for row in sorted(rows):
                    # The row by itself, cut to the list: its neighbours are 3 units away.
                    box = drawn(self.row_rect(row))
                    clip = (max(box[0], listed[0]), max(box[1], listed[1]),
                            min(box[2], listed[2]), min(box[3], listed[3]))
                    if clip[0] < clip[2] and clip[1] < clip[3]:
                        again(clip, list_rows, clip, (row,))
            return keep(shows)

        if list_base is not None:
            draw_buttons()
            draw_list()
            name_part()
            if not modal:
                menu_theme.watermark(image, self.PANEL, point)   # the list was repainted over it
                return keep()

        def dialog_button(index):
            label = ('Cancel', ('Save' if self.editing == 'create' else 'Rename') if self.editing else
                     {'save': 'Replace', 'load': 'Load', 'delete': 'Delete'}[self.confirmation])[index]
            button(self.CONFIRM[index], label, 30 + index, index == 0 or not self.editing or bool(self.draft.strip()),
                   centered=True)

        if kept_dialog is not None:
            # The dialog last drawn in place, its buttons that the pointer or the keys lit or
            # left drawn again over themselves (a button covers its box).
            parts = self.redrawn = []
            for index, (was, now) in enumerate(zip(kept_dialog[2], lit_buttons)):
                box = drawn(self.CONFIRM[index])
                box = (max(0, box[0]), max(0, box[1]), min(image.width, box[2]), min(image.height, box[3]))
                if was != now and box[0] < box[2] and box[1] < box[3]:
                    before = image.crop(box)
                    dialog_button(index)
                    parts.append((box, before))
            self.kept_dialogs[visible] = dialog_key, image, lit_buttons
            return image

        if cached is None and list_base is None:
            text('Saved Games', 40, 29, gold)   # over the ground, which has the panel
            text(f'{len(self.slots)} {"save" if len(self.slots) == 1 else "saves"}', right, 32,
                 muted, 82, True, align='right')
            line(((40, 88), (right, 88)), c('#404040'))
            draw_list()
            preview_part()
            draw_buttons()
            if not modal:
                # Kept without the name part, which is drawn over it (it does not reach the buttons).
                remember(self.list_base_cache, list_key, image.copy(), 3)
            name_part()
        if self.confirmation or self.editing:
            if cached is None:
                menu_theme.watermark(image, self.PANEL, point)   # on the page, under the dialog
                image = menu_theme.dimmed(image, 140)
                remember(self.modal_cache, key, image.copy(), 3)
            draw = ImageDraw.Draw(image)
            if not menu_theme.panel_scaled(image, self.DIALOG, point, wide):
                rectangle(self.DIALOG, fill=c('#181818'), outline=c('#858585'))
            edge = 100 + half
            title =('New save' if self.editing == 'create' else 'Rename save') if self.editing else {
                'save': 'Replace this save?', 'load': 'Load this game?', 'delete': 'Delete this save?'}[self.confirmation]
            text(title, edge, 142, gold, 312)
            if self.editing:
                rectangle(self.NAME_FIELD, fill=c('#0c0c0c'), outline=cyan if self.focus == 32 else c('#626262'))
                glyph = glyphs(self.draft, white)
                ink = glyph.getbbox()
                if ink:
                    glyph = glyph.crop((0, ink[1], glyph.width, ink[3]))
                cursor = glyphs(self.draft[:self.caret], white).width
                offset = max(0, cursor - 292)
                start, end = sorted((self.anchor, self.caret))
                if start != end:
                    a = max(edge + 6, edge + 6 + glyphs(self.draft[:start], white).width - offset)
                    b = min(edge + 306, edge + 6 + glyphs(self.draft[:end], white).width - offset)
                    rectangle((a, 172, b, 192), fill=c('#385462'))
                glyph = glyph.crop((offset, 0, min(glyph.width, offset + 300), glyph.height))
                if glyph.width:
                    glyph = glyph.resize((max(1, round(glyph.width * sx)), max(1, round(glyph.height * sy))), Image.Resampling.NEAREST)
                    image.paste(glyph, point(edge + 6, 174), glyph)
                if self.focus == 32:
                    line(((edge + 6 + cursor - offset, 172), (edge + 6 + cursor - offset, 192)), cyan)
                text(self.error, edge, 205, c('#ff9b9b'), 312, True)
            else:
                text(self.entry.name, edge, 171, white, 312, ellipsize=True)
                text('Current progress will be lost.' if self.confirmation == 'load' else
                     'This cannot be undone.', edge, 195, muted, 312, True)
            for index in range(len(self.CONFIRM)):
                dialog_button(index)
            if in_place:
                self.kept_dialogs[visible] = dialog_key, image, lit_buttons
            return image
        menu_theme.watermark(image, self.PANEL, point)
        return keep()
