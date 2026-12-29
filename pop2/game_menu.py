"""In-game commands and confirmation pages, drawn at the native resolution."""

from dataclasses import dataclass, field

from PIL import Image, ImageColor, ImageDraw

from pop2.game_ui import DevelopmentMenu, PLAYFIELD_VIEWPORT, VISIBLE_SIZE, centered_panel
from pop2 import build_info, hall_view, menu_theme
from pop2.dropdown import Dropdown, selector_arrow
from pop2.menu_theme import c
from pop2.paths import PORTABLE
from pop2.preferences import DEFAULT_DISCORD_PRESENCE, DISCORD_MODES, DISPLAY_FILTERS, POTION_COLORS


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
    discord_presence: str = DEFAULT_DISCORD_PRESENCE
    discord_status: str = ''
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
    practicing: bool = False
    display_filter: str = "original"
    integer_scaling: bool = False
    display_size: str = ""
    display_scale: float = 0.0
    filter_unavailable: bool = False
    preview_filter: str = ""
    preview_integer: bool = False
    # Only the Windows playtest opts in. Names are session keys, never
    # additions to the four built-in preference values.
    shader_enabled: bool = False
    shader_shortcuts: tuple = ("shader_aperture", "shader_royale")
    shader_picker: bool = False
    shader_names: dict = field(default_factory=dict)
    shader_loading: str = ""
    shader_error: tuple = ()
    shader_selected: str = ""
    shader_filename: str = ""
    timer_ghost: bool = False
    timer_ghost_status: str = "Off"
    # Saves and settings are in the `portable` folder beside the game (pop2.paths).
    portable: bool = PORTABLE

    ROW_HEIGHT = 22
    VISIBLE_ROWS = 11
    # The command list fits without scrolling; settings live on the Options page.
    PANEL = centered_panel(384, 36 + VISIBLE_ROWS * ROW_HEIGHT + 14)
    # Pages with a vertical list of commands or settings.
    SETTING_PAGES = ("options", "sound", "display")
    LIST_PAGES = ("menu", *SETTING_PAGES)
    # Each heading opens a group. Back sits a little apart from the list.
    OPTION_HEADINGS = {0: "Sound", 2: "Display", 6: "Misc"}
    SOUND_HEADINGS = {0: "Volume", 4: "Playback"}
    HEADING_HEIGHT = 24
    BACK_GAP = 10
    # Leave space for the maze's narrow beams above and below all ten rows.
    OPTIONS_HEADER = 28
    OPTIONS_PANEL = centered_panel(384, OPTIONS_HEADER + 3 * HEADING_HEIGHT + 10 * ROW_HEIGHT + BACK_GAP + 14)
    HELP_HEIGHT = 44
    # Two profiles sit over the lower settings. Leave room for the other two
    # above the filter's help, without moving the field or Back when opening it.
    FILTER_SPACE = 40
    DISPLAY_PANEL = centered_panel(384, 36 + HEADING_HEIGHT + 4 * ROW_HEIGHT
                                   + FILTER_SPACE + HELP_HEIGHT + BACK_GAP + 18)
    SHADER_PANEL = centered_panel(384, 36 + HEADING_HEIGHT + 5 * ROW_HEIGHT
                                  + FILTER_SPACE + HELP_HEIGHT + BACK_GAP + 18)
    FILTER_HELP = {
        "original": ("Shows the original pixel edges", "without smoothing or glow."),
        "sharp": ("Softens uneven pixel edges", "while keeping fine details sharp."),
        "crt_mac": ("Fine scanlines and a subtle glow", "around bright details."),
        "crt_arcade": ("Bolder scanlines, richer colors", "and a stronger glow."),
    }
    PREVIEW_TOP = 364
    PREVIEW_CONTROLS = ((88, "Left"), (176, "Right"), (282, "Up"), (408, "Return"), (511, "Escape"))
    SOUND_PANEL = centered_panel(384, 36 + 2 * HEADING_HEIGHT + 8 * ROW_HEIGHT + BACK_GAP + 14)
    MUSIC_SOURCE_LABELS = {'mac': 'Macintosh', 'dos-sb': 'Sound Blaster', 'dos-mt32': 'Roland MT-32',
                           'dos-speaker': 'PC Speaker'}
    CHOICES = {'music_source': MUSIC_SOURCE_LABELS, 'potion_colors': POTION_COLORS,
               'discord_presence': DISCORD_MODES, 'display_filter': DISPLAY_FILTERS}
    # The longest value in NFNT 23331 plus the arrow and its margins. The
    # same room below the value holds the tick and the unsqueezed labels.
    FIELD_WIDTHS = {'music_source': 151, 'potion_colors': 116, 'discord_presence': 104, 'display_filter': 154}
    DISCORD_HINTS = {'off': 'No sharing', 'basic': 'Game and session time',
                     'detailed': 'Also level and activity'}
    DOS_CHOICES = {'dos_folder': 'Choose folder...', 'dos_file': 'Choose file...', 'dos_back': 'Back'}
    STATUS_COLORS = {'busy': "#999999", 'ready': "#f4d873", 'error': "#ff9b9b"}
    # Beside Playback while the Soundtrack row is chosen, as the Volume heading names
    # its keys ('-' for '+', which the game's font draws as a trademark sign).
    SOUNDTRACK_HINT = "Alt-Shift-M to cycle"
    FILTER_HINT = "Alt-Shift-F to cycle"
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
    HALL_PANEL = hall_view.PANEL
    HALL_BUTTON = hall_view.CONTINUE
    ABOUT_DIALOG = centered_panel(352, 184)
    BUTTONS = ((100, DIALOG[1] + 120, 242, DIALOG[1] + 150),
               (254, DIALOG[1] + 120, 412, DIALOG[1] + 150))
    ABOUT_BUTTON = (190, ABOUT_DIALOG[1] + 120, 322, ABOUT_DIALOG[1] + 150)
    ROW_TOP = PANEL[1] + 36
    OPTIONS_TOP = OPTIONS_PANEL[1] + OPTIONS_HEADER
    SOUND_TOP = SOUND_PANEL[1] + 36
    DISPLAY_TOP = DISPLAY_PANEL[1] + 36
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
            (MenuItem("end_practice", "End practice", "Alt+N") if self.practicing else
             MenuItem("confirm_new", "New game", "Alt+N")),
            MenuItem("restart", "Restart practice" if self.practicing else "Restart level", "Alt+R"),
            MenuItem("save", "Save game", "Alt+S", self.save_available),
            MenuItem("open", "Load game", "Alt+O", not self.practicing),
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
            MenuItem("display_page", "Display settings", ""),
            MenuItem("fullscreen", "Fullscreen", "Alt+Enter", checked=self.fullscreen),
            MenuItem("copy_protection", "Copy protection", "", checked=self.copy_protection),
            MenuItem("discord_presence", "Discord Rich Presence", DISCORD_MODES[self.discord_presence]),
            MenuItem("timer_ghost", "Timer & Ghost", "Alt+G", checked=self.timer_ghost),
            MenuItem("options_back", "Back" if self.return_to_menu else "Close", ""),
        )

    @property
    def display_choices(self):
        return DISPLAY_FILTERS | self.shader_names if self.shader_names else DISPLAY_FILTERS

    @property
    def display_items(self):
        if self.shader_picker:
            aperture = "shader_aperture" in self.shader_shortcuts
            royale = "shader_royale" in self.shader_shortcuts
            return (
                MenuItem("shader_aperture", "CRT Aperture", "Fine mask" if aperture else "Missing", enabled=aperture),
                MenuItem("shader_royale", "CRT Royale", "Soft glow" if royale else "Missing", enabled=royale),
                MenuItem("shader_file", "Choose file...", ".slangp"),
                MenuItem("shader_back", "Cancel" if self.shader_loading else "Back", ""),
            )
        extra = (MenuItem("shader_page", "External shader", ""),) if self.shader_enabled else ()
        return (
            MenuItem("display_filter", "Filter", self.display_choices[self.display_filter]),
            MenuItem("integer_scaling", "Integer scaling", self.display_size, checked=self.integer_scaling),
            MenuItem("display_preview", "Preview", ""),
            *extra,
            MenuItem("display_back", "Cancel" if self.shader_loading else "Back", ""),
        )

    def set_display_size(self, size):
        """Report the actual picture, excluding the borders. On a fractional
        fit the limiting dimension is exact and the other is rounded down."""
        if size is None:
            self.display_size, self.display_scale = "", 0.0
            return
        self.display_size = f"{size[0]} x {size[1]}"
        self.display_scale = max(length / native for length, native in zip(size, VISIBLE_SIZE))

    @property
    def scale_label(self):
        scale = self.display_scale
        if not scale:
            return ""
        if scale.is_integer():
            return f"{int(scale)}x"
        # A window one pixel short of 2x must not claim to be exactly 2x.
        decimals = 3 if round(scale, 2).is_integer() else 2
        return f"{scale:.{decimals}f}x"

    def display_help(self):
        action = self.display_items[self.focus].action
        if self.shader_loading:
            hint = "Press Esc to cancel." if self.shader_picker else "Press Esc to turn it off."
            return ("Loading " + self.shader_loading + "...", hint)
        if self.shader_error and not self.dropdown:
            return self.shader_error
        if action == "shader_page":
            return ("Preview a local Slang preset.", "Only use files you trust.")
        if action in ("shader_aperture", "shader_royale") and action not in self.shader_shortcuts:
            return ("Preset missing from collection.", "Use Choose file to browse.")
        if action == "shader_aperture":
            return ("Clear outlines in a single pass.", "Uses your local CRT Aperture.")
        if action == "shader_royale":
            return ("A detailed RGB grille and bloom.", "Interlacing is off for this game.")
        if action == "shader_file":
            return ("Choose a trusted .slangp file.", "Some presets are unsupported.")
        if action == "shader_back":
            return ("Return to Display settings.",)
        if action == "display_filter":
            profile = tuple(self.display_choices)[self.option_index] if self.dropdown else self.display_filter
            if profile in self.shader_names:
                return (self.shader_filename or "External shader active.", "Choose a built-in filter to stop it.")
            if self.filter_unavailable and profile != "original":
                return ("This filter needs OpenGL 3.3.", "Using Original for now.")
            if profile == "sharp" and self.display_scale and self.display_scale.is_integer():
                return ("Softens uneven pixel edges.", "Looks like Original at this size.")
            return self.FILTER_HELP[profile]
        if action == "integer_scaling":
            return ("Keeps every pixel the same size.", "May leave larger black borders.")
        if action == "display_preview":
            return ("Switch filters with Left and Right.", "Up or Down changes the scale.")
        return ("Changes are saved automatically.",)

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
        if self.page == "display":
            return self.display_items
        if self.page == "sound":
            return self.sound_items
        return self.option_items if self.page == "options" else self.menu_items

    @property
    def headings(self):
        """The list page's group headings, by the row each opens."""
        return {"options": self.OPTION_HEADINGS, "sound": self.SOUND_HEADINGS,
                "display": {0: "Local presets" if self.shader_picker else "Picture"}}.get(self.page, {})

    def stop_route_viewer(self):
        speed = getattr(self.hall_page, 'speed', None)
        if getattr(speed, 'ultimate', None):
            speed.ultimate.cancel()
        ghost = getattr(speed, 'ghost', None)
        if ghost is not None and ghost.viewer is not None:
            ghost.viewer.close()

    def show_page(self, page):
        if self.page == 'hall' and page != 'hall':
            # Direct shortcuts to saves, controls and cutscenes bypass Back.
            self.stop_route_viewer()
            self.hall_page = None
        self.preview_filter = ""
        self.shader_picker = False
        self.shader_loading = ""
        self.shader_error = ()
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
        if self.preview_filter:
            self.preview_filter = ""
            return "shader_cancel" if self.shader_picker else "changed"
        if self.shader_loading:
            return "shader_cancel"
        if self.shader_picker:
            self.shader_picker = False
            self.shader_error = ()
            self.focus = 3
            return "changed"
        if self.page in ("sound", "display"):
            # To the options, as they were opened (their return_to_menu kept), on the row that led here.
            action = self.page + "_page"
            self.page = "options"
            self.focus = next(i for i, item in enumerate(self.option_items) if item.action == action)
            return "changed"
        if not self.return_to_menu:
            return "close"
        self.page = "menu"
        self.focus = 0
        self.menu_scroll = 0
        self.dropdown = False
        return "changed"

    def activate(self):
        if self.preview_filter:
            self.display_filter, self.integer_scaling = self.preview_filter, self.preview_integer
            self.preview_filter = ""
            if self.shader_picker:
                self.shader_picker = False
                self.focus = 3
            return "display_apply"
        if self.page == 'hall' and self.hall_page is not None:
            return self.hall_page.activate()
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
        if item.action in ("options_back", "sound_back", "display_back", "shader_back"):
            return self.back()
        if item.action == "shader_page":
            self.shader_picker = True
            choices = [(i, row.action) for i, row in enumerate(self.display_items) if row.enabled]
            self.focus = next((i for i, action in choices if action == self.shader_selected), choices[0][0])
            self.shader_error = ()
            return "changed"
        if item.action == "display_preview":
            self.preview_filter, self.preview_integer = self.display_filter, self.integer_scaling
            return "changed"
        if item.action in ("sound_page", "display_page"):
            # Not show_page: Back on the options must still lead where it led.
            self.page = item.action.removesuffix("_page")
            self.focus = 0
            return "changed"
        if item.volume:   # a volume and nothing else: Left and Right set it
            return "changed"
        if item.action in self.CHOICES:
            if self.dropdown:
                return self.choose_option()
            self.dos_request = ''
            self.dropdown = True
            choices = tuple(self.dropdown_choices)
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
            return 'Find ROMs...'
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
        action = self.items[self.focus].action
        return self.display_choices if action == 'display_filter' else self.CHOICES[action]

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
        value = tuple(self.dropdown_choices)[self.option_index]
        if value == getattr(self, action):
            # Confirming a built-in also clears a saved external choice,
            # even if its runtime is missing and we already show this fallback.
            if action == 'display_filter' and value in DISPLAY_FILTERS:
                return action
            return 'changed'
        setattr(self, action, value)
        return action

    def dropdown_layout(self):
        if self.page == 'screenshots':
            return Dropdown(self.CAPTURE_CONTROLS[0], len(self.CAPTURE_SIZES), height=19)
        left, top, right, bottom = self.row_rect(self.focus)
        action = self.items[self.focus].action
        field = (right - self.FIELD_WIDTHS[action], top, right, bottom)
        count = len(self.dropdown_choices)
        if self.dos_request:
            return Dropdown(field, count + 1, list_left=left)
        if action == 'discord_presence':
            # Cover whole rows above Misc and keep all three descriptions.
            return Dropdown(field, count, height=self.ROW_HEIGHT, upwards=True, list_left=left)
        if action == 'music_source' and self.dos_progress is not None:
            # Frame the whole progress bar without moving the choices under the pointer.
            return Dropdown((self.VALUE_LEFT - 10, top, right, bottom), count, list_left=field[0])
        return Dropdown(field, count)

    def dropdown_row(self, index):
        return self.dropdown_layout().row(index)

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
        if self.shader_loading:
            return self.back() if key == "Escape" else "changed"
        if self.shader_error:
            self.shader_error = ()
        if self.preview_filter:
            if key in ("Return", "KP_Enter", "space"):
                return self.activate()
            if key == "Escape":
                return self.back()
            if key in ("Left", "Right"):
                choices = tuple(self.display_choices)
                step = -1 if key == "Left" else 1
                self.preview_filter = choices[(choices.index(self.preview_filter) + step) % len(choices)]
            if key in ("Up", "Down"):
                self.preview_integer = not self.preview_integer
            return "changed"
        if self.page == 'hall' and self.hall_page is not None:
            return self.hall_page.key(key, '' if control else char, backwards)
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
        if self.page in self.SETTING_PAGES and self.dropdown:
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
            elif key in ("Home", "End") and self.page in self.SETTING_PAGES:
                item = self.items[self.focus]
                if item.volume:
                    return self.set_volume(item.volume, 0 if key == "Home" else self.VOLUME_LEVELS)
            elif key in ("Left", "Right") and self.page in self.SETTING_PAGES:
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
        if self.page in self.SETTING_PAGES:
            display_top = self.SHADER_PANEL[1] + 36 if self.shader_enabled and not self.shader_picker else self.DISPLAY_TOP
            top = ({"options": self.OPTIONS_TOP, "sound": self.SOUND_TOP, "display": display_top}[self.page]
                   + index * self.ROW_HEIGHT
                   + self.HEADING_HEIGHT * sum(1 for first in self.headings if first <= index))
            if index == len(self.items) - 1:
                top += self.BACK_GAP
                if self.page == "display":
                    top += self.FILTER_SPACE + self.HELP_HEIGHT
                return (190, top, 322, top + self.ROW_HEIGHT + 2)
            return (80, top, 432, top + self.ROW_HEIGHT - 2)
        top = self.ROW_TOP + (index - self.menu_scroll) * self.ROW_HEIGHT
        return (80, top, 432, top + self.ROW_HEIGHT - 2)

    def visible_indices(self):
        if self.page in self.SETTING_PAGES:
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
        if self.shader_loading:
            cancel = len(self.display_items) - 1
            return cancel if DevelopmentMenu.contains(self.row_rect(cancel), x, y) else None
        if self.preview_filter:
            if y < self.PREVIEW_TOP:
                return None
            return next((key for edge, key in self.PREVIEW_CONTROLS if x < edge), None)
        if self.page == 'hall' and self.hall_page is not None:
            return hall_view.hit(self.hall_page, self.BUTTONS, x, y)
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.hit(x, y)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.hit(x, y)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.hit(x, y)
        if self.page == 'saves':
            return self.save_browser.hit(x, y)
        if self.dropdown and self.page in ("screenshots", *self.SETTING_PAGES):
            index = self.dropdown_layout().hit(x, y)
            if self.dos_request and self.page == "sound":
                return index - 1 if index else None  # the first row is a heading
            return index
        if self.page == "screenshots":
            return next((i for i, rect in enumerate(self.CAPTURE_CONTROLS)
                         if DevelopmentMenu.contains(rect, x, y)), None)
        if self.page in self.LIST_PAGES:
            return next((i for i in self.visible_indices()
                         if DevelopmentMenu.contains(self.row_rect(i), x, y)), None)
        rects = self.BUTTONS if self.page == "confirm" else (self.ABOUT_BUTTON,)
        return next((i for i, rect in enumerate(rects)
                     if DevelopmentMenu.contains(rect, x, y)), None)

    def hover(self, x, y):
        if self.preview_filter or self.shader_loading:
            return False
        if self.page == 'hall' and self.hall_page is not None:
            return self.hall_page.hover(self.hit(x, y), x=x, y=y)
        if self.page == 'controls' and self.controls_page is not None:
            return self.controls_page.hover(x, y)
        if self.page == 'cutscenes':
            return self.cutscene_viewer.hover(x, y)
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.hover(x, y)
        if self.page == 'saves':
            return self.save_browser.hover(x, y)
        index = self.hit(x, y)
        field = "option_index" if self.dropdown and self.page in ("screenshots", *self.SETTING_PAGES) else "focus"
        if index is None or index == getattr(self, field):
            return False
        self.shader_error = ()
        setattr(self, field, index)
        return True

    def click(self, x, y, *, font=None, double=False):
        if self.shader_loading:
            return self.back() if self.hit(x, y) is not None else "changed"
        self.shader_error = ()
        if self.preview_filter:
            return self.key(self.hit(x, y))
        if self.page == 'hall' and self.hall_page is not None:
            target = self.hit(x, y)
            caret = hall_view.caret_at(self.hall_page, font, x) if target == 'name' and font else None
            return self.hall_page.click(target, caret=caret, double=double, x=x, y=y)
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
        if self.page in self.SETTING_PAGES and self.dropdown:
            if index is None:
                self.dropdown = False
                return "changed"
            self.option_index = index
            return self.choose_option()
        if index is None:
            return "changed"
        self.focus = index
        item = self.items[index] if self.page in self.SETTING_PAGES else None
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
        if self.page == 'hall' and self.hall_page is not None:
            return hall_view.draw_hall(self, viewport, font)
        if self.page == 'cutscenes':
            # This responsive page is composed at the window's UI resolution
            # by present_cutscene_gallery, independently of the game buffer.
            return viewport
        if self.page == 'screenshots' and self.screenshot_gallery is not None:
            return self.screenshot_gallery.draw(viewport, font, in_place=in_place)
        if self.page == 'saves':
            return self.save_browser.draw(viewport, font, in_place=in_place)
        panel = {"screenshots": self.SCREENSHOT_PANEL, "menu": self.PANEL, "options": self.OPTIONS_PANEL,
                 "display": self.DISPLAY_PANEL, "sound": self.SOUND_PANEL, "about": self.ABOUT_DIALOG,
                 "hall": self.HALL_PANEL}.get(self.page, self.DIALOG)
        if self.page == "display" and self.shader_enabled and not self.shader_picker:
            panel = self.SHADER_PANEL
        # All command lists share the same side margins inside the frame.
        image = viewport.copy() if self.preview_filter else menu_theme.ground(
            viewport, panel, clear_sides=self.page in self.LIST_PAGES)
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

        if self.preview_filter:
            draw.rectangle((1, self.PREVIEW_TOP, 510, 383), fill=c("#181818"))
            for x, _ in self.PREVIEW_CONTROLS[1:-1]:
                draw.line((x, 366, x, 381), fill=c("#626262"))
            arrow(10, 368, -1, gold)
            arrow(166, 368, 1, gold)
            name = self.display_choices[self.preview_filter]
            if self.filter_unavailable and self.preview_filter not in self.shader_names and self.preview_filter != "original":
                name = "OpenGL unavailable"
            # Use one capital line for the strip. A descender in "Royale"
            # or "Sharp" must not move the label as the selection changes.
            text(name, 88, 368, gold, "center", 138)
            draw.polygon(((185, 373), (189, 368), (193, 373)), fill=gold)
            draw.polygon(((185, 375), (189, 380), (193, 375)), fill=gold)
            text("Integer" if self.preview_integer else "Fit", 235, 368, gold, "center")
            text("Enter  Apply", 345, 368, white, "center", 112)
            text("Esc  Back", 459, 368, white, "center", 89)
            return image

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
            selected = index == self.focus and not self.dropdown and not self.shader_loading
            draw.rectangle(rect, fill=c("#303030") if selected else c("#222222"),
                           outline=gold if selected else c("#404040"))
            color = white if item.enabled and not self.shader_loading else muted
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
            if item.action in self.CHOICES:
                value = item.shortcut
                if item.action == "music_source" and self.dos_progress is not None:
                    # Being prepared: a volume's groove, inlaid as far as it has gone.
                    fraction = max(0.0, min(1.0, self.dos_progress))
                    groove(index, self.volume_x(round(fraction * self.VOLUME_LEVELS)), gold)
                    value = f"{int(fraction * 100)}%"
                text(value, right - 11, y, color, "right")
                selector_arrow(draw, rect, selected, self.dropdown and index == self.focus,
                               upwards=item.action == 'discord_presence')
                return
            if item.action in ("sound_page", "display_page", "display_preview"):
                arrow(right, y, 1, gold if selected else white)
                return
            if item.action == "shader_page":
                if not self.dropdown:
                    arrow(right, y, 1, gold if selected else white)
                return
            if self.shader_picker:
                text(item.shortcut, right, y, gold if selected else muted, "right")
                return
            if item.action == "integer_scaling" and self.dropdown:
                return  # The open filter list would cut the scale in half.
            if item.action == "integer_scaling" and self.display_scale:
                # The Macintosh font has no middle dot. Draw the separator
                # between the scale and resolution in the current theme.
                divider = right - font.text(item.shortcut, color).width - 9
                text(item.shortcut, right, y, color, "right")
                draw.rectangle((divider - 1, y + 4, divider + 1, y + 6), fill=muted)
                text(self.scale_label, divider - 9, y, gold, "right", divider - label_end - 17)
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
            draw.rectangle((left, top, right, bottom),
                           fill=c("#303030") if self.focus == 0 and not self.dropdown else c("#222222"),
                           outline=gold if self.focus == 0 else c("#626262"))
            text(self.CAPTURE_SIZES[self.screenshot_scale - 1], left + 10, top + 9, max_width=right - left - 34)
            selector_arrow(draw, self.CAPTURE_CONTROLS[0], self.focus == 0, self.dropdown)
            if not self.dropdown:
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
        elif self.page == "confirm":
            text("New game?", 256, panel_top + 20, gold, "center")
            text("Restart the game?", 256, panel_top + 57, align="center")
            text("Unsaved progress will be lost.", 256, panel_top + 79, muted, "center", 312)
            for i, (rect, label) in enumerate(zip(self.BUTTONS, ("Cancel", "New game"))):
                button(rect, label, i == self.focus)
        elif self.page == "about":
            text("Prince of Persia 2", 256, panel_top + 20, gold, "center", 312)
            text("Macintosh Native", 256, panel_top + 46, align="center")
            text(build_info.about_label(), 256, panel_top + 78, muted, "center", 312)
            button(self.ABOUT_BUTTON, "Back" if self.return_to_menu else "Close", True)
            # Clear of the frame's inner edge (the frame stands a few units inside the panel).
            # The peach takes the credit's old right edge; the name moves left of it.
            text("by Pessegos", 395, panel_top + 159, muted, "right")
        elif self.page in self.SETTING_PAGES:
            text("External shader" if self.shader_picker else self.page.title(), 256, panel_top + 14, gold, "center")
            items = self.items
            selected = items[self.focus]
            for i, item in enumerate(items[:-1]):
                row(i, item)
            # Headings last: descenders (p, y) must not be covered by the row below.
            for i, heading in self.headings.items():
                # The extra room goes above the heading; its gap to its own rows stays.
                heading_y = self.row_rect(i)[1] - 18
                text(heading, 82, heading_y, gold)
                if self.page == "display" and self.filter_unavailable:
                    text("OpenGL unavailable", self.VALUE_RIGHT, heading_y, c("#ff9b9b"), "right")
                elif self.page == "display" and not self.dropdown and not self.shader_picker:
                    text(self.FILTER_HINT, self.VALUE_RIGHT, heading_y, muted, "right")
                if i == 0 and selected.volume:
                    hint = "Left/Right 5%   Shift 1%" if self.sound else "Muted   Alt-T for sound"
                    text(hint, self.VALUE_RIGHT, heading_y, muted, "right")
                if heading == "Misc":
                    # The chosen row's own status comes before the portable mode's.
                    status = "Portable mode" if self.portable else ""
                    if selected.action == "discord_presence" and self.discord_status:
                        status = self.discord_status
                    elif selected.action == "timer_ghost":
                        context = "Practice" if self.practicing else "Campaign"
                        status = f"{context}   {self.timer_ghost_status}"
                    if status:
                        text(status, self.VALUE_RIGHT, heading_y, muted, "right")
                if self.page == "sound" and heading == "Playback":
                    # The long setup instructions fit beside Playback, clear of the compact list.
                    need = ""
                    if self.dropdown and not self.dos_request:
                        need = self.music_source_need(tuple(self.MUSIC_SOURCE_LABELS)[self.option_index])
                    if need:
                        text(need, self.VALUE_RIGHT, heading_y, gold, "right")
                    elif self.soundtrack_status:
                        kind, status = self.soundtrack_status
                        text(status, self.VALUE_RIGHT, heading_y, c(self.STATUS_COLORS.get(kind, "#999999")), "right")
                    elif selected.action == "music_source" and len(self.music_sources) > 1:
                        text(self.SOUNDTRACK_HINT, self.VALUE_RIGHT, heading_y, muted, "right")
            back_rect = self.row_rect(len(items) - 1)
            if self.page == "display":
                lines = self.display_help()
                center = back_rect[1] - (self.HELP_HEIGHT + self.BACK_GAP) // 2
                if not self.dropdown:
                    center -= self.FILTER_SPACE // 2
                hint_color = (c("#ff9b9b") if self.shader_error else gold if self.shader_loading
                              else mix(muted, white, 0.3))
                for line, value in enumerate(lines):
                    y = center + 18 * line - 9 * (len(lines) - 1)
                    text(value, 256, y, hint_color, "center", center_y=True)
            button(back_rect, items[-1].label, self.focus == len(items) - 1 or bool(self.shader_loading))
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
            selected = self.items[self.focus]
            if not selected.enabled:
                hint = "Save unavailable right now" if selected.action == "save" else "Unavailable right now"
                if self.practicing:
                    hint = {"save": "Saving is disabled during practice",
                            "open": "Loading is disabled during practice"}.get(selected.action, hint)
                # The frame extends past the panel by a different amount in each theme.
                frame = menu_theme.frame_rect(panel, clear_sides=True)
                center = (frame[3] + PLAYFIELD_VIEWPORT[3]) // 2
                text(hint, 256, center, muted, "center", center_y=True)
        menu_theme.watermark(image, panel)
        if self.dropdown and self.page in ("screenshots", *self.SETTING_PAGES):
            self.draw_dropdown(image, draw, text)
        if self.page == "about":
            # After the theme's sign, which only recolours bare panel pixels.
            image.alpha_composite(peach_mark(), (400, panel_top + 155))
        return image

    def draw_dropdown(self, image, draw, text):
        """Draw above the page and its watermark so the list reads as a separate layer."""
        popup = self.dropdown_layout()
        if self.page == "screenshots":
            popup.draw(draw, self.option_index, self.screenshot_scale - 1)
            for i, label in enumerate(self.CAPTURE_SIZES):
                text(label, *popup.label_position(i))
            return

        items = self.items
        for i in range(len(items)):
            if i != self.focus:
                popup.dim(image, self.row_rect(i))
        gold, white, muted = c("#f4d873"), c("#eeeeee"), c("#999999")
        left, _, right, _ = popup.box
        choices = self.dropdown_choices
        if self.dos_request:
            # These are commands, so the first row is a heading and there is no tick.
            popup.draw(draw, self.option_index + 1)
            y = popup.row(0)[1] + 5
            text("Choose DOS game", left + 10, y, gold)
            text(self.MUSIC_SOURCE_LABELS[self.dos_request], right - 10, y, white, "right")
            hints = {'dos_folder': 'Installed game', 'dos_file': 'ZIP, ISO or game file'}
            for i, (source, label) in enumerate(choices.items()):
                y = popup.row(i + 1)[1] + 5
                text(label, left + 10, y)
                if source in hints:
                    text(hints[source], right - 10, y, white if i == self.option_index else muted, "right")
            return

        action = items[self.focus].action
        saved = getattr(self, action)
        popup.draw(draw, self.option_index, tuple(choices).index(saved) if saved in choices else None)
        for i, (source, label) in enumerate(choices.items()):
            x, y = popup.label_position(i)
            active = i == self.option_index
            color = white
            if action == "music_source" and source not in self.music_sources:
                color = mix(muted, white, 0.6) if active else muted
            text(label, x, y, color)
            if action == "discord_presence":
                text(self.DISCORD_HINTS[source], right - 10, y, white if active else muted, "right")
