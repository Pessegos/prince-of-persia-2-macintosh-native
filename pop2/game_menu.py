"""In-game commands and confirmation pages, drawn at the native resolution."""

from dataclasses import dataclass, field

from PIL import Image, ImageColor, ImageDraw

from pop2.game_ui import DevelopmentMenu, VISIBLE_SIZE, centered_panel
from pop2 import menu_theme
from pop2.menu_theme import c
from pop2.preferences import POTION_COLORS


# The author's peach beside the About credit: their own pixel art, in the
# colours of their pessego.svg (leaf with a faint midrib pixel, stem, the red
# back, its shaded crease and the light front lobe), at half opacity.
PEACH = (
    ".LLLLLLS.........",
    "..LLLdLSS........",
    "..LLLLLLS........",
    "...LLLLLPPPPP....",
    "..rrrrrPPPPPPP...",
    ".RRRrrPPPPPPPPP..",
    ".RRRrPPPPPPPPPP..",
    "RRRRrPPPPPPPPPPP.",
    "RRRRrPPPPPPPPPPP.",
    "RRRRrPPPPPPPPPPP.",
    "RRRRrPPPPPPPPPPP.",
    "RRRRrPPPPPPPPPPP.",
    ".RRRrPPPPPPPPPPP.",
    ".RRRRPPPPPPPPPP..",
    "..RRRrPPPPPPPP...",
    "...RRRPPPPPPP....",
    ".....RRPPPPP.....",
)
PEACH_COLOURS = {"L": (76, 176, 80), "d": (72, 166, 75), "S": (121, 85, 71),
                 "R": (255, 83, 83), "r": (229, 57, 53), "P": (255, 158, 129)}
_peach = None


def peach_mark():
    global _peach
    if _peach is None:
        _peach = Image.new("RGBA", (len(PEACH[0]), len(PEACH)), (0, 0, 0, 0))
        for y, line in enumerate(PEACH):
            for x, key in enumerate(line):
                if key in PEACH_COLOURS:
                    _peach.putpixel((x, y), (*PEACH_COLOURS[key], 128))
    return _peach


def mix(colour, other, amount):
    """`colour` moved `amount` (0 to 1) of the way to `other`, as RGB."""
    first, second = (ImageColor.getrgb(value)[:3] if isinstance(value, str) else tuple(value)[:3]
                     for value in (colour, other))
    return tuple(round(a + (b - a) * amount) for a, b in zip(first, second))


@dataclass(frozen=True)
class MenuItem:
    action: str
    label: str
    shortcut: str
    enabled: bool = True
    checked: bool | None = None
    # A volume row: its kind (pop2.audio.VOLUME_KINDS) and level, shown as a bar.
    volume: str | None = None
    level: int = 0
    # The shortcut (or value) in the muted colour: a value that cannot change.
    shortcut_enabled: bool = True


@dataclass
class GameMenu:
    sound: bool = True
    music: bool = True
    fullscreen: bool = False
    focus: int = 0
    page: str = "menu"
    return_to_menu: bool = True
    copy_protection: bool = True
    cave_ambience: bool = False
    menu_sounds: bool = True
    potion_colors: str = 'mac'
    # The music's source (pop2.audio.MUSIC_SOURCES) and those prepared.
    music_source: str = 'mac'
    music_sources: tuple = ('mac',)
    # The DOS music this page can prepare (pop2.dos_music_preparation): the
    # MT-32's from the kept DOS files, and the versions a DOS game the player
    # chooses would give. How far a preparation has gone, 0 to 1 (None when
    # none is under way), and the version asked for by "Choose DOS game...".
    # A line beside the Playback heading: (kind, text), kind 'busy', 'ready'
    # or 'error'. The versions an older port prepared, each with the action
    # that prepares it again: 'dos_update' (from the kept DOS files),
    # 'mt32_roms' or 'dos_game'.
    mt32_preparable: bool = False
    dos_choosable: tuple = ()
    dos_updates: dict = field(default_factory=dict)
    dos_progress: float | None = None
    dos_request: str = ''
    soundtrack_status: tuple = ()
    # Volume levels, 0 to VOLUME_LEVELS (pop2.audio.VOLUME_KINDS), and the
    # volume whose bar the pointer holds.
    master_volume: int = 100
    music_volume: int = 100
    sound_volume: int = 100
    volume_drag: str | None = None
    effect_preview_key: str | None = None
    screenshot_scale: int = 3
    screenshot_folder: str = ""
    screenshot_status: str = ""
    error: str = ""
    dropdown: bool = False
    option_index: int = 0
    menu_scroll: int = 0
    save_available: bool = True
    save_browser: object = None
    screenshot_gallery: object = None
    cutscene_viewer: object = None
    controls_page: object = None
    hall_page: object = None

    ROW_HEIGHT = 22
    VISIBLE_ROWS = 11
    # The command list fits without scrolling; settings live on the Options page.
    PANEL = centered_panel(384, 36 + VISIBLE_ROWS * ROW_HEIGHT + 14)
    # Pages with a vertical list of commands or settings.
    LIST_PAGES = ("menu", "options", "sound")
    # Each heading opens a group. Back sits a little apart from the list.
    OPTION_HEADINGS = {0: "Sound", 2: "Display", 5: "Game"}
    SOUND_HEADINGS = {0: "Volume", 4: "Playback"}
    HEADING_HEIGHT = 24
    BACK_GAP = 10
    OPTIONS_PANEL = centered_panel(384, 36 + 3 * HEADING_HEIGHT + 7 * ROW_HEIGHT + BACK_GAP + 14)
    SOUND_PANEL = centered_panel(384, 36 + 2 * HEADING_HEIGHT + 8 * ROW_HEIGHT + BACK_GAP + 14)
    MUSIC_SOURCE_LABELS = {'mac': 'Macintosh', 'dos-sb': 'Sound Blaster', 'dos-mt32': 'Roland MT-32',
                           'dos-speaker': 'PC Speaker'}
    CHOICES = {'music_source': MUSIC_SOURCE_LABELS, 'potion_colors': POTION_COLORS}
    DOS_CHOICES = {'dos_folder': 'Choose folder...', 'dos_file': 'Choose file...', 'dos_back': 'Back'}
    STATUS_COLORS = {'busy': "#999999", 'ready': "#f4d873", 'error': "#ff9b9b"}
    # Beside Playback while the Soundtrack row is chosen, as the Volume heading names
    # its keys ('-' for '+', which the game's font draws as a trademark sign).
    SOUNDTRACK_HINT = "Alt-Shift-M to cycle"
    # Slider and soundtrack values stand in one column, 15 pixels after
    # the longest label ("Game sounds" ends at x 201) and up to the rows' right
    # margin: each volume's slider, then its percentage ("100%" is 42 wide),
    # and the music's source between its arrows. A slider's knob, a jewel
    # 2 * KNOB_HALF + 1 across, runs TRACK_LENGTH pixels from silence (its left
    # tip at VALUE_LEFT) to VOLUME_LEVELS percent. Left and Right move it to the
    # next multiple of VOLUME_KEY_STEP, a single percent with Shift.
    VOLUME_LEVELS = 100
    VOLUME_KEY_STEP = 5
    VALUE_LEFT, VALUE_RIGHT = 216, 422
    TRACK_LENGTH, KNOB_HALF = 140, 6
    DIALOG = centered_panel(352, 166)
    # Hall of Fame: a heading row and five names (ComputeHallPlayerRect 2:20a6).
    HALL_PANEL = centered_panel(384, 300)
    HALL_TOP = HALL_PANEL[1] + 82
    HALL_ROW = 32
    HALL_BUTTON = (190, HALL_PANEL[3] - 44, 322, HALL_PANEL[3] - 14)
    ABOUT_DIALOG = centered_panel(352, 184)
    BUTTONS = ((100, DIALOG[1] + 120, 242, DIALOG[1] + 150),
               (254, DIALOG[1] + 120, 412, DIALOG[1] + 150))
    ABOUT_BUTTON = (190, ABOUT_DIALOG[1] + 120, 322, ABOUT_DIALOG[1] + 150)
    ROW_TOP = PANEL[1] + 36
    OPTIONS_TOP = OPTIONS_PANEL[1] + 36
    SOUND_TOP = SOUND_PANEL[1] + 36
    SCREENSHOT_PANEL = centered_panel(352, 230)
    CAPTURE_CONTROLS = ((212, SCREENSHOT_PANEL[1] + 44, 412, SCREENSHOT_PANEL[1] + 72),
                        (100, SCREENSHOT_PANEL[1] + 88, 412, SCREENSHOT_PANEL[1] + 116),
                        (100, SCREENSHOT_PANEL[1] + 158, 250, SCREENSHOT_PANEL[1] + 190),
                        (264, SCREENSHOT_PANEL[1] + 158, 412, SCREENSHOT_PANEL[1] + 190))
    CAPTURE_SIZES = tuple(f"{scale}x ({VISIBLE_SIZE[0] * scale} x {VISIBLE_SIZE[1] * scale})"
                          for scale in range(1, 5))

    @property
    def menu_items(self):
        return (
            MenuItem("resume", "Resume", "F1"),
            MenuItem("confirm_new", "New game", "Alt+N"),
            MenuItem("restart", "Restart level", "Alt+R"),
            MenuItem("save", "Save game", "Alt+S", self.save_available),
            MenuItem("open", "Load game", "Alt+O"),
            MenuItem("options", "Options", "Alt+P"),
            MenuItem("controls", "Controls", "Alt+K"),
            MenuItem("cutscenes", "Cutscene Viewer", "Alt+C"),
            MenuItem("hall", "Hall of Fame", "Alt+H"),
            MenuItem("about", "About", "Alt+V"),
            MenuItem("quit", "Quit to Desktop", "Alt+Q"),
        )

    @property
    def option_items(self):
        return (
            MenuItem("master_volume", "Volume", "", volume='master', level=self.master_volume),
            MenuItem("sound_page", "Sound settings", ""),
            MenuItem("ambience", "Ambient effects", "Alt+A", checked=self.cave_ambience),
            MenuItem("potion_colors", "Potion colors", POTION_COLORS[self.potion_colors]),
            MenuItem("fullscreen", "Fullscreen", "Alt+Enter", checked=self.fullscreen),
            MenuItem("copy_protection", "Copy protection", "", checked=self.copy_protection),
            MenuItem("options_back", "Back" if self.return_to_menu else "Close", ""),
        )

    @property
    def sound_items(self):
        return (
            # Volume: Left and Right set a volume, as a click or a drag on its slider.
            # Mute all keeps the levels and greys the sliders.
            MenuItem("master_volume", "Master", "", volume='master', level=self.master_volume),
            MenuItem("music_volume", "Music", "", volume='music', level=self.music_volume),
            MenuItem("sound_volume", "Game sounds", "", volume='sound', level=self.sound_volume),
            MenuItem("sound", "Mute all", "Alt+T", checked=not self.sound),
            # The soundtrack row opens the list of sources.
            MenuItem("music_source", "Soundtrack",
                     self.MUSIC_SOURCE_LABELS.get(self.music_source, self.MUSIC_SOURCE_LABELS['mac']),
                     shortcut_enabled=len(self.music_sources) > 1),
            MenuItem("music", "Ambient music", "Alt+M", checked=self.music),
            MenuItem("menu_sounds", "Menu sounds", "", checked=self.menu_sounds),
            MenuItem("sound_back", "Back", ""),
        )

    @property
    def items(self):
        """Rows in menu order for the current list page."""
        return {"options": self.option_items, "sound": self.sound_items}.get(self.page, self.menu_items)

    @property
    def headings(self):
        """The list page's group headings, by the row each opens."""
        return {"options": self.OPTION_HEADINGS, "sound": self.SOUND_HEADINGS}.get(self.page, {})

    def show_page(self, page):
        self.return_to_menu = self.page == "menu"
        self.page = page
        self.focus = 0
        self.menu_scroll = 0
        self.dropdown = False
        self.volume_drag = None
        self.effect_preview_key = None
        self.error = self.screenshot_status = ""

    def back(self):
        self.volume_drag = None
        self.effect_preview_key = None
        if self.page == "sound":
            # To the options, as they were opened (their return_to_menu kept), on the row that led here.
            self.page = "options"
            self.focus = next(i for i, item in enumerate(self.option_items) if item.action == "sound_page")
            return "changed"
        if not self.return_to_menu:
            return "close"
        self.page = "menu"
        self.focus = 0
        self.menu_scroll = 0
        self.dropdown = False
        return "changed"

    def activate(self):
        if self.page == 'hall' and self.hall_page is not None:
            return self.hall_page.activate() if self.hall_page.confirming else self.hall_page.key('Return')
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.activate()
        if self.page == 'cutscenes':
            return self.cutscene_viewer.activate()
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.activate()
        if self.page == 'saves':
            return self.save_browser.activate()
        if self.page == "screenshots":
            if self.focus == 0:
                self.dropdown = True
                self.option_index = self.screenshot_scale - 1
                return "changed"
            return self.back() if self.focus == 3 else {1: "screenshot_folder", 2: "screenshot"}[self.focus]
        if self.page == "confirm":
            return "new_game" if self.focus == 1 else self.back()
        if self.page == "about":
            return self.back()
        item = self.items[self.focus]
        if item.action in ("options_back", "sound_back"):
            return self.back()
        if item.action == "sound_page":
            # Not show_page: Back on the options must still lead where it led.
            self.page = "sound"
            self.focus = 0
            return "changed"
        if item.volume:   # a volume and nothing else: Left and Right set it
            return "changed"
        if item.action in self.CHOICES:
            if self.dropdown:
                return self.choose_option()
            self.dos_request = ''
            self.dropdown = True
            choices = tuple(self.CHOICES[item.action])
            value = getattr(self, item.action)
            self.option_index = choices.index(value) if value in choices else 0
            return "changed"
        return item.action if item.enabled else "changed"

    def set_volume(self, kind, level):
        """Set a volume row's level; "volume" when it changed, else "changed"."""
        name = f"{kind}_volume"
        level = max(0, min(self.VOLUME_LEVELS, level))
        if level == getattr(self, name):
            return "changed"
        setattr(self, name, level)
        return "volume"

    def music_source_need(self, source):
        """What a soundtrack that is not prepared needs, shown beside it in the
        list: what choosing it does, when this page can prepare it. Beside the
        one playing, when an older port prepared it: its update ('' when there
        is nothing to say)."""
        if source in self.music_sources:
            if self.dos_progress is not None or source != self.music_source or source not in self.dos_updates:
                return ''
            return 'Update' if self.dos_updates[source] == 'dos_update' else 'Update...'
        if self.dos_progress is not None:
            return 'Preparing...'
        if source == 'dos-mt32' and self.mt32_preparable:
            return 'Choose ROM folder...'
        if source in self.dos_choosable:
            return 'Choose DOS game...'
        return 'Needs the MT-32 emulator' if source == 'dos-mt32' else 'Needs the OPL emulator'

    def choose_music_source(self):
        source = tuple(self.MUSIC_SOURCE_LABELS)[self.option_index]
        if self.music_source_need(source).startswith('Update'):
            self.dropdown = False
            self.dos_request = source
            return self.dos_updates[source]
        if source not in self.music_sources:
            if self.dos_progress is not None:
                return "changed"
            if source == 'dos-mt32' and self.mt32_preparable:
                self.dropdown = False
                return "mt32_roms"
            if source in self.dos_choosable:
                self.dropdown = False
                self.dos_request = source
                return "dos_game"
            return "changed"
        self.dropdown = False
        if source == self.music_source:
            return "changed"
        self.music_source = source
        return "music_source"

    def open_dos_picker(self):
        """Replace the soundtrack list with the two system picker choices."""
        self.dropdown = True
        self.option_index = 0

    def back_to_soundtracks(self):
        self.option_index = tuple(self.MUSIC_SOURCE_LABELS).index(self.dos_request)
        self.dos_request = ''
        return "changed"

    @property
    def dropdown_choices(self):
        if self.dos_request:
            return self.DOS_CHOICES
        return self.CHOICES[self.items[self.focus].action]

    def choose_option(self):
        if self.dos_request:
            choice = tuple(self.DOS_CHOICES)[self.option_index]
            if choice == 'dos_back':
                return self.back_to_soundtracks()
            self.dropdown = False
            return choice
        action = self.items[self.focus].action
        if action == 'music_source':
            return self.choose_music_source()
        self.dropdown = False
        value = tuple(self.CHOICES[action])[self.option_index]
        if value == getattr(self, action):
            return 'changed'
        setattr(self, action, value)
        return action

    def dropdown_row(self, index):
        left, _, right, bottom = self.row_rect(self.focus)
        top = bottom + 1 + index * self.ROW_HEIGHT
        return (left, top, right, top + self.ROW_HEIGHT - 1)

    def option_rect(self, index):
        # The DOS picker uses the first row for its title and requested soundtrack.
        return self.dropdown_row(index + 1 if self.dos_request else index)

    soundtrack_option_rect = dropdown_row

    def volume_x(self, level):
        """The middle of a slider's knob at `level`."""
        return self.VALUE_LEFT + self.KNOB_HALF + round(level * self.TRACK_LENGTH / self.VOLUME_LEVELS)

    def volume_track(self, index):
        """The groove of the slider on row `index`, from silence to the loudest; its
        knob is centred on the groove's bottom row of the middle two (top + 3)."""
        middle = self.row_rect(index)[1] + 10
        return self.volume_x(0), middle - 3, self.volume_x(self.VOLUME_LEVELS), middle + 2

    def volume_level_at(self, x, *, anywhere=False):
        """The level nearest `x` on a slider; None off the slider, unless `anywhere`."""
        reach = self.KNOB_HALF + 3
        if not anywhere and not self.volume_x(0) - reach <= x <= self.volume_x(self.VOLUME_LEVELS) + reach:
            return None
        level = round((x - self.volume_x(0)) * self.VOLUME_LEVELS / self.TRACK_LENGTH)
        return max(0, min(self.VOLUME_LEVELS, level))

    def volume_step(self, level, step, fine=False):
        """The level Left (`step` -1) or Right (1) moves to from `level`: the next
        multiple of VOLUME_KEY_STEP that way, or with `fine` the next percent."""
        if fine:
            return level + step
        unit = self.VOLUME_KEY_STEP
        return (level // unit + 1) * unit if step > 0 else ((level + unit - 1) // unit - 1) * unit

    def drag_volume(self, x):
        """The pointer holding a slider moved to `x`: left of it is silence, past it the loudest."""
        if self.volume_drag is None:
            return "changed"
        return self.set_volume(self.volume_drag, self.volume_level_at(x, anywhere=True))

    def key(self, key, backwards=False, char='', control=False):
        if self.page == 'hall' and self.hall_page is not None:
            return self.hall_page.key(key, '' if control else char)
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.key(key, backwards, char, control)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.key(key, backwards, char, control)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.key(key, backwards, char, control)
        if self.page == 'saves':
            return self.save_browser.key(key, backwards, char, control)
        if self.page == "screenshots":
            if key == "Escape":
                if self.dropdown:
                    self.dropdown = False
                    return "changed"
                return self.back()
            if key == "Tab":
                self.dropdown = False
                self.focus = (self.focus + (-1 if backwards else 1)) % 4
                return "changed"
            if self.dropdown:
                if key in ("Up", "Down", "Left", "Right"):
                    self.option_index = (self.option_index + (-1 if key in ("Up", "Left") else 1)) % 4
                elif key in ("Return", "KP_Enter", "space"):
                    self.screenshot_scale = self.option_index + 1
                    self.dropdown = False
            elif key in ("Up", "Down"):
                delta = -1 if key == "Up" else 1
                self.focus = (self.focus + delta) % 4
            elif key in ("Left", "Right") and self.focus == 0:
                self.screenshot_scale = (self.screenshot_scale - 1 + (-1 if key == "Left" else 1)) % 4 + 1
            elif key in ("Left", "Right") and self.focus in (2, 3):
                self.focus = 2 if key == "Left" else 3
            elif key in ("Return", "KP_Enter", "space"):
                return self.activate()
            return "changed"
        if self.page in ("sound", "options") and self.dropdown:
            if key in ("Return", "KP_Enter", "space"):
                return self.choose_option()
            if key in ("Up", "Down"):
                step = -1 if key == "Up" else 1
                self.option_index = (self.option_index + step) % len(self.dropdown_choices)
            elif key == "Escape" and self.dos_request:
                return self.back_to_soundtracks()
            elif key in ("Escape", "Tab"):
                self.dropdown = False
            if key != "Tab":
                return "changed"
        if key == "Escape":
            return "close" if self.page == "menu" else self.back()
        if key in ("Return", "KP_Enter", "space"):
            return self.activate()
        if self.page in self.LIST_PAGES:
            if key in ("Up", "Down", "Tab"):
                delta = -1 if key == "Up" or key == "Tab" and backwards else 1
                self.focus = (self.focus + delta) % len(self.items)
                self.scroll_to_focus()
            elif key in ("Home", "End") and self.page in ("options", "sound"):
                item = self.items[self.focus]
                if item.volume:
                    return self.set_volume(item.volume, 0 if key == "Home" else self.VOLUME_LEVELS)
            elif key in ("Left", "Right") and self.page in ("options", "sound"):
                item, step = self.items[self.focus], -1 if key == "Left" else 1
                if item.volume:
                    # Shift (`backwards`, which Tab reads too) moves a single percent.
                    return self.set_volume(item.volume, self.volume_step(item.level, step, backwards))
        elif self.page == "confirm":
            if key in ("Left", "Right"):
                self.focus = 0 if key == "Left" else 1
            elif key in ("Up", "Down", "Tab"):
                self.focus = 1 - self.focus
        return "changed"

    def row_rect(self, index):
        if self.page in ("options", "sound"):
            top = ((self.OPTIONS_TOP if self.page == "options" else self.SOUND_TOP) + index * self.ROW_HEIGHT
                   + self.HEADING_HEIGHT * sum(1 for first in self.headings if first <= index))
            if index == len(self.items) - 1:
                top += self.BACK_GAP
                return (190, top, 322, top + self.ROW_HEIGHT + 2)
            return (80, top, 432, top + self.ROW_HEIGHT - 2)
        top = self.ROW_TOP + (index - self.menu_scroll) * self.ROW_HEIGHT
        return (80, top, 432, top + self.ROW_HEIGHT - 2)

    def visible_indices(self):
        if self.page in ("options", "sound"):
            return range(len(self.items))
        return range(self.menu_scroll, min(len(self.items), self.menu_scroll + self.VISIBLE_ROWS))

    def scroll_to_focus(self):
        if self.focus < self.menu_scroll:
            self.menu_scroll = self.focus
        elif self.focus >= self.menu_scroll + self.VISIBLE_ROWS:
            self.menu_scroll = self.focus - self.VISIBLE_ROWS + 1

    def wheel(self, steps):
        limit = max(0, len(self.items) - self.VISIBLE_ROWS)
        position = max(0, min(limit, self.menu_scroll + (1 if steps > 0 else -1)))
        if position == self.menu_scroll or not steps:
            return False
        self.menu_scroll = position
        self.focus = max(position, min(self.focus, position + self.VISIBLE_ROWS - 1))
        return True

    def hit(self, x, y):
        if self.page == 'hall' and self.hall_page is not None:
            if self.hall_page.confirming:
                return next((i for i, rect in enumerate(self.BUTTONS)
                             if DevelopmentMenu.contains(rect, x, y)), None)
            return 0 if not self.hall_page.editing and DevelopmentMenu.contains(self.HALL_BUTTON, x, y) else None
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.hit(x, y)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.hit(x, y)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.hit(x, y)
        if self.page == 'saves':
            return self.save_browser.hit(x, y)
        if self.page == "screenshots":
            if self.dropdown:
                left, _top, right, bottom = self.CAPTURE_CONTROLS[0]
                if left <= x < right and bottom <= y < bottom + 4 * self.ROW_HEIGHT:
                    return int((y - bottom) // self.ROW_HEIGHT)
                return None
            return next((i for i, rect in enumerate(self.CAPTURE_CONTROLS)
                         if DevelopmentMenu.contains(rect, x, y)), None)
        if self.page in ("sound", "options") and self.dropdown:
            return next((i for i in range(len(self.dropdown_choices))
                         if DevelopmentMenu.contains(self.option_rect(i), x, y)), None)
        if self.page in self.LIST_PAGES:
            return next((i for i in self.visible_indices()
                         if DevelopmentMenu.contains(self.row_rect(i), x, y)), None)
        rects = self.BUTTONS if self.page == "confirm" else (self.ABOUT_BUTTON,)
        return next((i for i, rect in enumerate(rects)
                     if DevelopmentMenu.contains(rect, x, y)), None)

    def hover(self, x, y):
        if self.page == 'hall' and self.hall_page is not None:
            index = self.hit(x, y)
            if index is None or not self.hall_page.confirming or index == self.hall_page.focus:
                return False
            self.hall_page.focus = index
            return True
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.hover(x, y)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.hover(x, y)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.hover(x, y)
        if self.page == 'saves':
            return self.save_browser.hover(x, y)
        index = self.hit(x, y)
        field = "option_index" if self.dropdown and self.page in ("screenshots", "sound", "options") else "focus"
        if index is None or index == getattr(self, field):
            return False
        setattr(self, field, index)
        return True

    def click(self, x, y):
        if self.page == 'hall' and self.hall_page is not None:
            index = self.hit(x, y)
            if index is None:
                return 'changed'
            if self.hall_page.confirming:
                self.hall_page.focus = index
                return self.hall_page.activate()
            return 'hall_close'
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.click(x, y)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.click(x, y)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.click(x, y)
        if self.page == 'saves':
            return self.save_browser.click(x, y)
        if self.page == 'menu' and 434 <= x < 446:
            if self.menu_scroll and self.ROW_TOP <= y < self.ROW_TOP + self.ROW_HEIGHT:
                self.wheel(-1)
            elif (self.menu_scroll + self.VISIBLE_ROWS < len(self.items)
                  and self.ROW_TOP + (self.VISIBLE_ROWS - 1) * self.ROW_HEIGHT <= y
                  < self.ROW_TOP + self.VISIBLE_ROWS * self.ROW_HEIGHT):
                self.wheel(1)
            return "changed"
        index = self.hit(x, y)
        if self.page == "screenshots" and self.dropdown:
            if index is not None:
                self.screenshot_scale = index + 1
            self.dropdown = False
            return "changed"
        if self.page in ("sound", "options") and self.dropdown:
            if index is None:
                self.dropdown = False
                return "changed"
            self.option_index = index
            return self.choose_option()
        if index is None:
            return "changed"
        self.focus = index
        item = self.items[index] if self.page in ("options", "sound") else None
        if item is not None and item.volume:
            level = self.volume_level_at(x)
            if level is None:
                return "changed"
            # The knob jumps to the nearest stop; held, it follows the pointer (drag_volume).
            self.volume_drag = item.volume
            return self.set_volume(item.volume, level)
        return self.activate()

    def draw(self, viewport, font, *, in_place=False):
        """The open page over ``viewport``. ``in_place``: the saves and screenshots pages may
        give the picture they gave last, drawn over where it changed (see SaveBrowser.draw)."""
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.draw(viewport, font)
        if self.page == 'cutscenes':
            # This responsive page is composed at the window's UI resolution
            # by present_cutscene_gallery, independently of the game buffer.
            return viewport
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.draw(viewport, font, in_place=in_place)
        if self.page == 'saves':
            return self.save_browser.draw(viewport, font, in_place=in_place)
        panel = {"screenshots": self.SCREENSHOT_PANEL, "menu": self.PANEL, "options": self.OPTIONS_PANEL,
                 "sound": self.SOUND_PANEL, "about": self.ABOUT_DIALOG,
                 "hall": self.HALL_PANEL}.get(self.page, self.DIALOG)
        # All three command lists share the same side margins inside the frame.
        image = menu_theme.ground(viewport, panel, clear_sides=self.page in self.LIST_PAGES)
        draw = ImageDraw.Draw(image)
        gold, white, muted = c("#f4d873"), c("#eeeeee"), c("#999999")

        def text(value, x, y, color=white, align="left", max_width=None, *, center_y=False):
            glyphs = font.text(value, color)
            if max_width is not None and glyphs.width > max_width:
                glyphs = glyphs.resize((max_width, glyphs.height), Image.Resampling.NEAREST)
            ink = glyphs.getbbox()
            if align == "center":
                x -= glyphs.width // 2
            elif align == "right":
                x -= glyphs.width
            if center_y:
                # Centre the visible pixels, including any ascenders or descenders.
                origin_y = y - (ink[1] + ink[3] - 1) // 2 if ink else y
            else:
                # Rows align on the capitals even when some glyphs stand taller.
                capitals = font.text("H", color).getbbox()
                origin_y = y - (capitals[1] if capitals else ink[1] if ink else 0)
            image.paste(glyphs, (x, origin_y), glyphs)
            return x + glyphs.width

        def button(rect, label, selected):
            draw.rectangle(rect, fill=c("#303030") if selected else c("#222222"),
                           outline=gold if selected else c("#626262"))
            text(label, (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2, align="center",
                 max_width=rect[2] - rect[0] - 12, center_y=True)

        def arrow(x, y, direction, color):
            """A 6 by 11 triangle pointing left (-1) or right (1) from its tip at `x`,
            centred on y + 5: cut like the sliders' jewels, its upper facet lit."""
            back = x - 5 * direction
            draw.polygon(((back, y), (back, y + 10), (x, y + 5)), fill=color, outline=c("#0c0c0c"))
            draw.polygon(((back + direction, y + 2), (back + direction, y + 5), (x - direction, y + 5)),
                         fill=mix(color, white, 0.45))

        def groove(index, reach, inlay):
            """A slider's groove on row `index`, inlaid up to x `reach`."""
            left, top, end, bottom = self.volume_track(index)
            draw.rectangle((left, top, end, bottom), fill=c("#0c0c0c"))
            draw.line(((left, bottom), (end, bottom)), fill=c("#8a8a8a"))
            draw.line(((end, top), (end, bottom)), fill=c("#8a8a8a"))
            if reach > left + 1:
                draw.rectangle((left + 1, top + 1, reach, bottom - 1), fill=inlay)
                draw.line(((left + 1, top + 1), (reach, top + 1)), fill=mix(inlay, white, 0.55))
                draw.line(((left + 1, bottom - 1), (reach, bottom - 1)), fill=mix(inlay, (0, 0, 0), 0.35))

        def slider(index, level, selected, heard):
            """A groove cut in the row, lit on its lower lip, inlaid in gold up to a
            faceted jewel: the colours of the page's theme (light from the top left)."""
            left, top, end, bottom = self.volume_track(index)
            knob, middle, deep = self.volume_x(level), top + 3, c("#0c0c0c")
            groove(index, knob, gold if heard else muted)
            # The jewel: gold on the chosen row, else the theme's light grey.
            face, size = (gold if selected else c("#b9b9b9")) if heard else muted, self.KNOB_HALF
            draw.polygon(((knob, middle - size), (knob + size, middle), (knob, middle + size),
                          (knob - size, middle)), fill=face, outline=deep)
            draw.polygon(((knob, middle - size + 1), (knob - size + 1, middle), (knob, middle)),
                         fill=mix(face, white, 0.45))
            draw.polygon(((knob, middle + size - 1), (knob + size - 1, middle), (knob, middle)),
                         fill=mix(face, (0, 0, 0), 0.35))
            draw.point((knob - 2, middle - 2), fill=mix(white, (255, 255, 255), 0.6))

        def row(index, item):
            rect = self.row_rect(index)
            selected = index == self.focus and not self.dropdown
            draw.rectangle(rect, fill=c("#303030") if selected else c("#222222"),
                           outline=gold if selected else c("#404040"))
            color = white if item.enabled else muted
            x, y = rect[0] + 10, rect[1] + 5
            right = rect[2] - 10
            if item.checked is not None:
                draw.rectangle((x, y, x + 10, y + 10), fill=c("#121212"), outline=muted)
                if item.checked:
                    draw.line(((x + 2, y + 5), (x + 4, y + 8), (x + 8, y + 2)),
                              fill=gold, width=2)
                x += 20
            in_column = item.volume or item.action == "music_source"
            label_end = text(item.label, x, y, color,
                             max_width=self.VALUE_LEFT - 8 - x if in_column else 204)
            if item.volume:
                # Grey, with its percentage, while the volume is not heard.
                heard = self.sound and (item.volume == 'master' or self.master_volume)
                slider(index, item.level, selected, heard)
                text(f"{item.level * 100 // self.VOLUME_LEVELS}%", right, y, white if heard else muted, "right")
                return
            if item.action == "music_source" and self.dos_progress is not None:
                # Being prepared: a volume's groove, inlaid as far as it has gone.
                fraction = max(0.0, min(1.0, self.dos_progress))
                groove(index, self.volume_x(round(fraction * self.VOLUME_LEVELS)), gold)
                text(f"{int(fraction * 100)}%", right - 18, y, color, "right")
                draw.polygon(((right - 9, y + 3), (right + 1, y + 3), (right - 4, y + 9)),
                             fill=gold if selected else white, outline=c("#0c0c0c"))
                return
            if item.action in self.CHOICES:
                text(item.shortcut, right - 18, y, color, "right")
                draw.polygon(((right - 9, y + 3), (right + 1, y + 3), (right - 4, y + 9)),
                             fill=gold if selected else white, outline=c("#0c0c0c"))
                return
            if item.action == "sound_page":
                arrow(right, y, 1, gold if selected else white)
                return
            # The game's NFNT replaces '+' with a trademark glyph. The shortcut
            # has the room the label leaves: squeezed, a glyph loses columns.
            text(item.shortcut.replace("+", "-"), right, y, color if item.shortcut_enabled else muted,
                 "right", right - label_end - 12)

        panel_top = panel[1]
        if self.page == "screenshots":
            text("Screenshots", 256, panel_top + 18, gold, "center")
            text("PNG size", 100, panel_top + 52)
            left, top, right, bottom = self.CAPTURE_CONTROLS[0]
            draw.rectangle((left, top, right, bottom), fill=c("#303030") if self.focus == 0 else c("#222222"),
                           outline=gold if self.focus == 0 else c("#626262"))
            text(self.CAPTURE_SIZES[self.screenshot_scale - 1], left + 10, top + 9, max_width=right - left - 34)
            draw.polygon(((right - 15, top + 12), (right - 7, top + 12),
                          (right - 11, top + 16)), fill=white)
            button(self.CAPTURE_CONTROLS[1], "Choose folder...", self.focus == 1)
            encoded = self.screenshot_folder.replace("\\", "/").encode("mac_roman", errors="replace")
            encoded = bytes(code if code in font.glyphs else 63 for code in encoded)
            widths = [font.glyphs[code][2] for code in encoded]
            width, start = sum(widths), 0
            if width > 312:
                limit = 312 - font.text("...").width
                while width > limit and start < len(widths):
                    width -= widths[start]
                    start += 1
            text(("..." if start else "") + encoded[start:].decode("mac_roman"), 100, panel_top + 126, muted)
            button(self.CAPTURE_CONTROLS[2], "Save PNG", self.focus == 2)
            button(self.CAPTURE_CONTROLS[3], "Back" if self.return_to_menu else "Close", self.focus == 3)
            if self.error or self.screenshot_status:
                text(self.error or self.screenshot_status, 100, panel_top + 202,
                     c("#ff9b9b") if self.error else gold, max_width=312)
            if self.dropdown:
                left, _top, right, bottom = self.CAPTURE_CONTROLS[0]
                draw.rectangle((left, bottom, right, bottom + 4 * self.ROW_HEIGHT),
                               fill=c("#222222"), outline=gold)
                for index, label in enumerate(self.CAPTURE_SIZES):
                    y = bottom + index * self.ROW_HEIGHT
                    if index == self.option_index:
                        draw.rectangle((left + 1, y + 1, right - 1, y + self.ROW_HEIGHT - 1), fill=c("#454545"))
                    text(label, left + 8, y + 6,
                         gold if index == self.screenshot_scale - 1 else white, max_width=right - left - 16)
        elif self.page == "confirm":
            text("New game?", 256, panel_top + 20, gold, "center")
            text("Restart the game?", 256, panel_top + 57, align="center")
            text("Unsaved progress will be lost.", 256, panel_top + 79, muted, "center", 312)
            for i, (rect, label) in enumerate(zip(self.BUTTONS, ("Cancel", "New game"))):
                button(rect, label, i == self.focus)
        elif self.page == "hall" and self.hall_page is not None:
            self.draw_hall(image, draw, text, button, font, gold, white, muted)
            return image
        elif self.page == "about":
            text("Prince of Persia 2", 256, panel_top + 20, gold, "center", 312)
            text("Macintosh Native", 256, panel_top + 46, align="center")
            text("Work in progress", 256, panel_top + 78, muted, "center")
            button(self.ABOUT_BUTTON, "Back" if self.return_to_menu else "Close", True)
            # Clear of the frame's inner edge (the frame stands a few units inside the panel).
            # The peach takes the credit's old right edge; the name moves left of it.
            text("by Pessegos", 395, panel_top + 159, muted, "right")
        elif self.page in ("options", "sound"):
            text("Options" if self.page == "options" else "Sound", 256, panel_top + 14, gold, "center")
            items = self.items
            selected = items[self.focus]
            for i, item in enumerate(items[:-1]):
                row(i, item)
            # Headings last: descenders (p, y) must not be covered by the row below.
            for i, heading in self.headings.items():
                # The extra room goes above the heading; its gap to its own rows stays.
                heading_y = self.row_rect(i)[1] - 18
                text(heading, 82, heading_y, gold)
                if i == 0 and selected.volume:
                    hint = "Left/Right 5%   Shift 1%" if self.sound else "Muted   Alt-T for sound"
                    text(hint, self.VALUE_RIGHT, heading_y, muted, "right")
                if self.page == "sound" and heading == "Playback" and self.soundtrack_status:
                    kind, status = self.soundtrack_status
                    text(status, self.VALUE_RIGHT, heading_y, c(self.STATUS_COLORS.get(kind, "#999999")), "right")
                elif (self.page == "sound" and heading == "Playback" and selected.action == "music_source"
                        and len(self.music_sources) > 1):
                    # The port's key for the same choice, heard anywhere (WindowControls.next_music_source).
                    text(self.SOUNDTRACK_HINT, self.VALUE_RIGHT, heading_y, muted, "right")
            back_rect = self.row_rect(len(items) - 1)
            button(back_rect, items[-1].label, self.focus == len(items) - 1)
            if self.dropdown:
                action = selected.action
                if self.dos_request:
                    rect = self.dropdown_row(0)
                    draw.rectangle(rect, fill=c("#181818"), outline=c("#404040"))
                    text("Choose DOS game", rect[0] + 10, rect[1] + 5, gold)
                    text(self.MUSIC_SOURCE_LABELS[self.dos_request], rect[2] - 10, rect[1] + 5, white, "right")
                for i, (source, label) in enumerate(self.dropdown_choices.items()):
                    rect = self.option_rect(i)
                    active = i == self.option_index
                    draw.rectangle(rect, fill=c("#303030") if active else c("#222222"),
                                   outline=gold if active else c("#404040"))
                    if self.dos_request:
                        text(label, rect[0] + 10, rect[1] + 5, white)
                        if source == 'dos_folder':
                            text("Installed game", rect[2] - 10, rect[1] + 5, muted, "right")
                        elif source == 'dos_file':
                            text("ZIP, ISO or game file", rect[2] - 10, rect[1] + 5, muted, "right")
                        continue
                    color = gold if source == getattr(self, action) else white
                    if action == "music_source" and source not in self.music_sources:
                        color = muted
                    text(label, rect[0] + 10, rect[1] + 5, color)
                    need = (self.music_source_need(source) if action == "music_source" and active
                            else '')
                    if need:
                        text(need, rect[2] - 10, rect[1] + 5, muted, "right")
        else:
            text("Game Menu", 256, panel_top + 14, gold, "center")
            for i in self.visible_indices():
                row(i, self.items[i])
            if self.menu_scroll:
                draw.polygon(((437, self.ROW_TOP + 8), (443, self.ROW_TOP + 8),
                              (440, self.ROW_TOP + 4)), fill=gold)
            if self.menu_scroll + self.VISIBLE_ROWS < len(self.items):
                bottom = self.ROW_TOP + (self.VISIBLE_ROWS - 1) * self.ROW_HEIGHT
                draw.polygon(((437, bottom + 6), (443, bottom + 6),
                              (440, bottom + 10)), fill=gold)
            if not self.items[self.focus].enabled:
                text("Save unavailable right now" if self.items[self.focus].action == 'save'
                     else "Not implemented yet", 256, panel[3] + 5, muted, "center")
        menu_theme.watermark(image, panel)
        if self.page == "about":
            # After the theme's sign, which only recolours bare panel pixels.
            image.alpha_composite(peach_mark(), (400, panel_top + 155))
        return image

    def draw_hall(self, image, draw, text, button, font, gold, white, muted):
        """DrawHallOfFameDialog 2:20f4: the title, Name and Time, then each
        name with its minutes; the row being named is an edit field."""
        page = self.hall_page
        left, top, right, _bottom = self.HALL_PANEL
        name_x, time_x = left + 40, right - 40
        text("Hall of Fame", 256, top + 16, gold, "center")
        text("Name", name_x, top + 50, gold)
        text("Time", time_x, top + 50, gold, "right")
        draw.line(((name_x - 6, top + 68), (time_x + 6, top + 68)), fill=c("#626262"))
        rows = page.rows()
        if not rows:
            text("No names yet", 256, self.HALL_TOP + 2 * self.HALL_ROW, muted, "center")
        for index, (name, minutes, named) in enumerate(rows):
            y = self.HALL_TOP + index * self.HALL_ROW
            if named:
                field = (name_x - 6, y - 6, time_x - 60, y + 18)
                draw.rectangle(field, fill=c("#303030"), outline=gold)
                text(name, name_x, y, white, max_width=field[2] - field[0] - 12)
                if page.editing:
                    cursor = name_x + (font.text(name[:page.caret], white).width if page.caret else 0)
                    draw.line(((cursor, y - 3), (cursor, y + 14)), fill=gold)
            else:
                text(name, name_x, y, white, max_width=time_x - name_x - 70)
            text(str(minutes), time_x, y, gold if named else white, "right")
        if page.confirming:
            image.alpha_composite(Image.new("RGBA", image.size, (0, 0, 0, 140)))
            menu_theme.panel(image, self.DIALOG)
            dialog_top = self.DIALOG[1]
            text("Hall of Fame", 256, dialog_top + 20, gold, "center")
            # The question of GetHallOfFameName's alert (2:235e-237e).
            text(f'Put "{page.draft.strip()}"', 256, dialog_top + 57, align="center", max_width=312)
            text("in the Hall of Fame?", 256, dialog_top + 79, align="center", max_width=312)
            for i, (rect, label) in enumerate(zip(self.BUTTONS, ("No", "Yes"))):
                button(rect, label, i == page.focus)
        elif page.editing:
            text("Type your name, then press Enter", 256, self.HALL_BUTTON[1] + 10, muted, "center", 312)
        else:
            button(self.HALL_BUTTON, "Continue" if page.position is not None else
                   "Back" if self.return_to_menu else "Close", True)
        menu_theme.watermark(image, self.HALL_PANEL)
