"""The look of the port's menus: one colour table and frame per environment.

The menus are an addition of the port, not original behaviour. Every menu
page writes its colours as the neutral (grey and gold) values and passes
them through ``c``; the current theme maps each neutral colour to its own.
The neutral theme maps every colour to itself, so pages look exactly as
they did before themes existed.

The frames are drawn here from a few hard shades that follow the colours of
the level art. Two of level 14's also show the level's own pictures, read
from the imported level when they are first drawn (nothing of them is in the
code): the gargoyle in the maze's top beam and the stars that twinkle on the
crystal band. Without imported resources those frames are drawn without them.
The parts of a frame that move (frame_motion) are shown over the page by
pop2.frame_motion_view.
"""

import math
import os
import random
import struct
from dataclasses import dataclass, field, replace
from typing import NamedTuple

import numpy
from PIL import Image, ImageDraw

# Role -> the neutral colour that pages write.
NEUTRAL_ROLES = {
    'accent': '#f4d873', 'text': '#eeeeee', 'muted': '#999999', 'muted_light': '#b9b9b9',
    'dim_text': '#777777', 'faint': '#5a5a5a',
    'panel': '#181818', 'panel_edge': '#858585', 'backdrop': '#101010', 'rule': '#383838',
    'row': '#222222', 'row_dark': '#1c1c1c', 'row_edge': '#626262', 'row_edge_soft': '#404040',
    'row_edge_dark': '#4a4a4a', 'row_edge_lit': '#8a8a8a',
    'selected': '#303030', 'hover': '#454545', 'listening': '#3a3320',
    'well': '#121212', 'well_dark': '#0c0c0c',
    'active': '#77c9dc', 'active_map': '#63c8e5', 'active_fill': '#253033',
    'active_field': '#202a2d', 'text_selection': '#385462',
    'error': '#ff9b9b', 'danger': '#422622', 'danger_soft': '#2b1d1b',
    # The Cutscene Viewer's own neutral colours.
    'card': '#252525', 'card_selected': '#493c25', 'card_hover': '#c6b58c', 'viewer_edge': '#8c7954',
    'track': '#282828', 'track_thumb': '#999076', 'off': '#505050',
}
# A theme that does not name one of these roles uses its colour for another.
_ROLE_FALLBACK = {
    'card': 'row', 'card_selected': 'selected', 'card_hover': 'row_edge_lit', 'viewer_edge': 'panel_edge',
    'track': 'row_dark', 'track_thumb': 'row_edge_lit', 'off': 'faint',
}


@dataclass(frozen=True)
class MenuTheme:
    name: str
    roles: dict = field(default_factory=dict)
    dim: int = 100            # black veil over the room behind the F1 menu, 0-255
    # 'rock', 'bands', 'sand', 'studs', 'columns', 'chess', 'spider' or None for a plain outline
    frame: str | None = None
    grow: tuple = (0, 0, 0)   # how far the frame reaches beyond a panel: sides, top, bottom
    # 'bands': the moulding's rows from the outside inwards; a row of several
    # colours is speckled with them, and a _Weave row is laid in its order.
    bands: tuple = ()
    # 'rock': the stone's grain as (colour, how often), then the extra shades
    # that lit and shadowed edges may use. None of them is black, so a frame
    # never shows a hole that is not really there.
    grain: tuple = ()
    shades: tuple = ()
    # A sign left faintly on the page, given as the colour it leans towards.
    mark: str | None = None

    @property
    def frame_width(self):
        """How far the frame reaches inwards from its outer edge."""
        if self.frame == 'bands':
            return len(self.bands)
        return 0 if self.frame is None else _THICKNESS[self.frame][0]

    def __post_init__(self):
        unknown = set(self.roles) - set(NEUTRAL_ROLES)
        if unknown:
            raise ValueError(f'unknown menu colour roles: {sorted(unknown)}')
        object.__setattr__(self, 'colours', {
            neutral: self.roles.get(role, self.roles.get(_ROLE_FALLBACK.get(role), neutral))
            for role, neutral in NEUTRAL_ROLES.items()})

    def colour(self, role):
        return self.colours[NEUTRAL_ROLES[role]]


NEUTRAL = MenuTheme('neutral')


class _Weave(tuple):
    """A moulding row laid along each side in this order, over and over, rather than speckled."""


# One stone of the cream cornice in level 1's first room, which the wall repeats
# every 51 pixels (rows 81-86 of the room's picture). Its pearls are a regular
# weave of three creams in two rows, and the stone ends in a joint: a paler
# pixel under the pearls and two like mauves together where the next one
# starts. The turquoise trim with the wall's darker turquoise dots runs under the
# same wall's frieze, in stones of the same length (row 117).
_PALACE_STONE_COLOURS = {'a': '#f7e3b0', 'l': '#f0d6ae', 'm': '#f7f7ad', 'n': '#e5e3c6', 'k': '#e7cead',
                         'h': '#cebea7', 'o': '#d6c6a5', 'c': '#8c6d87', 'd': '#876e77',
                         't': '#52b5bd', 'b': '#4993b5'}


def _palace_stone(letters):
    return _Weave(_PALACE_STONE_COLOURS[letter] for letter in letters)


# Level 1: the palace's dark blue frieze, cream cornice and red wall band.
PALACE = MenuTheme('palace', {
    'accent': '#fdae61', 'text': '#ffffd6', 'muted': '#6f8ca8', 'muted_light': '#9fb6c9',
    'dim_text': '#56728c', 'faint': '#3f5a75',
    'panel': '#001831', 'panel_edge': '#cebea7', 'backdrop': '#00101f', 'rule': '#215284',
    'row': '#183152', 'row_dark': '#10284a', 'row_edge': '#215284', 'row_edge_soft': '#215284',
    'row_edge_dark': '#1b4470', 'row_edge_lit': '#4993b5',
    'selected': '#9c1042', 'hover': '#2a4a78', 'listening': '#5a2a3a',
    'well': '#001831', 'well_dark': '#000f22',
    'active': '#52b5bd', 'active_map': '#52b5bd', 'active_fill': '#1d4a66',
    'active_field': '#153a55', 'text_selection': '#347d95',
    'danger': '#5a1030', 'danger_soft': '#3a1030',
}, dim=100, frame='bands', grow=(1, 6, 7), bands=(
    # The room's cream cornice with the light on its outer edge and its pearls,
    # stone by stone, then the wall's turquoise and orange trim lines. The
    # outline round it is a dark mauve-grey, softer on the room than black.
    ('#4a3a4a',), ('#ffffd6',), ('#e5e3c6',),
    _palace_stone('mlamalmalmalamlamlamanmalmalamlamlamalmalmalamlamla'),
    _palace_stone('alaamlamlamllaalalaaalamlamllaalalaamlamlamllaalala'),
    _palace_stone('klkkkkkkkkklkkkkklkkklkkkkklkkkkklkkkkkkkkklkkkkklk'),
    _palace_stone('ohhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhhh'),
    ('#ae9594',),
    _palace_stone('cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdc'),
    ('#000010',),
    _palace_stone('tttbbtttbttttbtttbbtttbbtttbbtttbttttbtttbbtttbbttt'),
    ('#fdae61',),
))

# Level 2: sandstone around the dark sea, with the sun's yellow.
DESERT = MenuTheme('desert', {
    'accent': '#ffd75a', 'text': '#fff3d6', 'muted': '#6fa3a8', 'muted_light': '#a5c9c8',
    'dim_text': '#4f8088', 'faint': '#2f6068',
    'panel': '#012a33', 'panel_edge': '#d8ab71', 'backdrop': '#011d24', 'rule': '#0b5a66',
    'row': '#063c47', 'row_dark': '#04323c', 'row_edge': '#0b5a66', 'row_edge_soft': '#0b5a66',
    'row_edge_dark': '#084650', 'row_edge_lit': '#01929c',
    'selected': '#0b6f7a', 'hover': '#0b5a66', 'listening': '#5a4a18',
    'well': '#012a33', 'well_dark': '#011d24',
    'active': '#fedea5', 'active_map': '#fedea5', 'active_fill': '#3a4a3a',
    'active_field': '#063c47', 'text_selection': '#01929c',
    'danger': '#5a2010', 'danger_soft': '#3a2018',
}, dim=115, frame='sand', grow=(2, 5, 7))

# Levels 3-5: cavern rock, bone-coloured text and torch flame.
CAVERNS = MenuTheme('caverns', {
    'accent': '#f7b54a', 'text': '#f0dcc8', 'muted': '#8c6b5a', 'muted_light': '#b59a88',
    'dim_text': '#735242', 'faint': '#5a3929',
    'panel': '#180808', 'panel_edge': '#7b5a4a', 'backdrop': '#100404', 'rule': '#4a3129',
    'row': '#291008', 'row_dark': '#210c06', 'row_edge': '#4a3129', 'row_edge_soft': '#4a3129',
    'row_edge_dark': '#392118', 'row_edge_lit': '#8c6b5a',
    'selected': '#523931', 'hover': '#634a42', 'listening': '#5a3a18',
    'well': '#180808', 'well_dark': '#0c0202',
    'active': '#a8c8b8', 'active_map': '#a8c8b8', 'active_fill': '#2a2a22',
    'active_field': '#2a2420', 'text_selection': '#5a4a30',
    'danger': '#4a1410', 'danger_soft': '#32100c',
}, dim=140, frame='rock', grow=(2, 5, 7), grain=(
    ('#523931', 211), ('#5a4239', 140), ('#634231', 135), ('#634a42', 74), ('#6b4a39', 61),
    ('#735242', 38), ('#524a39', 23), ('#523121', 22), ('#5a3929', 21), ('#423131', 20),
    ('#633931', 17), ('#524242', 14), ('#734a31', 12), ('#4a2929', 10), ('#4a2921', 9),
    ('#7b5a4a', 8), ('#4a3129', 8), ('#4a1818', 7), ('#6b524a', 6), ('#7b5242', 5),
), shades=('#8c6b5a', '#9c6b5a', '#a57b63', '#392118', '#312121', '#291008', '#291818'))

# Levels 6-9: the ruins' violet stone over indigo shadow, with the sand's gold.
RUINS = MenuTheme('ruins', {
    'accent': '#f7bd84', 'text': '#ece6f5', 'muted': '#7c749c', 'muted_light': '#a59fc0',
    'dim_text': '#5c5485', 'faint': '#413871',
    'panel': '#100839', 'panel_edge': '#736b96', 'backdrop': '#0a0528', 'rule': '#332a67',
    'row': '#1c1650', 'row_dark': '#150f45', 'row_edge': '#332a67', 'row_edge_soft': '#332a67',
    'row_edge_dark': '#251c5d', 'row_edge_lit': '#736b96',
    'selected': '#413871', 'hover': '#372f6a', 'listening': '#5a3a28',
    'well': '#100839', 'well_dark': '#0a0528',
    'active': '#9fd0c8', 'active_map': '#9fd0c8', 'active_fill': '#1f2a55',
    'active_field': '#1a1f4c', 'text_selection': '#534b7e',
    'danger': '#522118', 'danger_soft': '#3a1830',
}, dim=120, frame='studs', grow=(2, 5, 7), mark='#04011c')

# Levels 10-13: the temple's carved red stone and candle flame.
TEMPLE = MenuTheme('temple', {
    'accent': '#ffd97a', 'text': '#f6e7cf', 'muted': '#a05a4c', 'muted_light': '#c89080',
    'dim_text': '#7a3a30', 'faint': '#5a1810',
    'panel': '#180000', 'panel_edge': '#a1251e', 'backdrop': '#100000', 'rule': '#631810',
    'row': '#330404', 'row_dark': '#290202', 'row_edge': '#631810', 'row_edge_soft': '#5a1008',
    'row_edge_dark': '#450a0a', 'row_edge_lit': '#a1251e',
    'selected': '#781313', 'hover': '#520808', 'listening': '#5a3a10',
    'well': '#180000', 'well_dark': '#0c0000',
    'active': '#b9b4cc', 'active_map': '#b9b4cc', 'active_fill': '#3a2a30',
    'active_field': '#33202a', 'text_selection': '#6c2107',
    'danger': '#6b1808', 'danger_soft': '#450a0a',
}, dim=140, frame='columns', grow=(2, 5, 7))

# Level 14, native rooms 4-5: the chessboard's violet and pearl squares, the
# bronze pieces' gold.
CHESS = MenuTheme('chess', {
    'accent': '#f2b86b', 'text': '#f5f4f1', 'muted': '#928a8e', 'muted_light': '#b6b5b6',
    'dim_text': '#6c516e', 'faint': '#553c59',
    'panel': '#120814', 'panel_edge': '#aba4a7', 'backdrop': '#0a040c', 'rule': '#341f39',
    'row': '#221127', 'row_dark': '#1a0c1e', 'row_edge': '#442643', 'row_edge_soft': '#341f39',
    'row_edge_dark': '#300838', 'row_edge_lit': '#6c516e',
    'selected': '#501858', 'hover': '#341f39', 'listening': '#5a3a28',
    'well': '#120814', 'well_dark': '#0a040c',
    'active': '#99c8c2', 'active_map': '#99c8c2', 'active_fill': '#2e3a44',
    'active_field': '#242030', 'text_selection': '#553c59',
    'danger': '#5a1830', 'danger_soft': '#3a1028',
}, dim=130, frame='chess', grow=(2, 5, 8))

# Level 14, native rooms 3 and 9: the giant spider's hairy browns over the
# void, its lit orange, and the mauve of the rocks round it.
SPIDER = MenuTheme('spider', {
    'accent': '#d48e54', 'text': '#f2e2d4', 'muted': '#a67a70', 'muted_light': '#c79487',
    'dim_text': '#8a5c51', 'faint': '#6a3434',
    'panel': '#120604', 'panel_edge': '#8c5230', 'backdrop': '#0a0302', 'rule': '#322114',
    'row': '#22100a', 'row_dark': '#1a0a06', 'row_edge': '#502f25', 'row_edge_soft': '#3a1c12',
    'row_edge_dark': '#2b0f06', 'row_edge_lit': '#8a5c51',
    'selected': '#5b1f2d', 'hover': '#3a1a14', 'listening': '#5a3a18',
    'well': '#120604', 'well_dark': '#0a0302',
    'active': '#c9a8c0', 'active_map': '#c9a8c0', 'active_fill': '#2e1e24',
    'active_field': '#24141a', 'text_selection': '#642f42',
    'danger': '#5a1810', 'danger_soft': '#3a100c',
}, dim=135, frame='spider', grow=(7, 11, 13), mark='#030100')

# Level 14, native room 6: the crystals' cool greys over a slate panel, with
# the peach and the pale cyan of their iridescent faces.
CRYSTAL = MenuTheme('crystal', {
    'accent': '#f0d0b0', 'text': '#f4f6f2', 'muted': '#8c98a0', 'muted_light': '#b4c0c4',
    'dim_text': '#68747c', 'faint': '#505860',
    'panel': '#14181e', 'panel_edge': '#c8c0c0', 'backdrop': '#0c0f14', 'rule': '#303840',
    'row': '#1e242c', 'row_dark': '#181d24', 'row_edge': '#3c4650', 'row_edge_soft': '#2c343e',
    'row_edge_dark': '#262c36', 'row_edge_lit': '#788890',
    'selected': '#384850', 'hover': '#2c3640', 'listening': '#5a4a30',
    'well': '#14181e', 'well_dark': '#0c0f14',
    'active': '#b8f0e8', 'active_map': '#b8f0e8', 'active_fill': '#283c40',
    'active_field': '#202a30', 'text_selection': '#506068',
    'danger': '#5a1830', 'danger_soft': '#3a1424',
}, dim=130, frame='crystal', grow=(2, 5, 7))

# Level 14, native rooms 7, 8 and 10: the impossible maze's sandstone beams
# over their deep shadows, with the blue of the glyphs on their faces.
ESCHER = MenuTheme('escher', {
    'accent': '#f0b880', 'text': '#fff0dc', 'muted': '#a08060', 'muted_light': '#c8a880',
    'dim_text': '#806040', 'faint': '#604028',
    'panel': '#1a0e04', 'panel_edge': '#d0a069', 'backdrop': '#100802', 'rule': '#402008',
    'row': '#281808', 'row_dark': '#22140a', 'row_edge': '#503008', 'row_edge_soft': '#3a2210',
    'row_edge_dark': '#311c0a', 'row_edge_lit': '#906840',
    'selected': '#204058', 'hover': '#3a2614', 'listening': '#5a3a18',
    'well': '#1a0e04', 'well_dark': '#100802',
    'active': '#58a8e0', 'active_map': '#58a8e0', 'active_fill': '#183040',
    'active_field': '#201c1c', 'text_selection': '#305060',
    'danger': '#5a1808', 'danger_soft': '#3a1006',
}, dim=130, frame='escher', grow=(7, 23, 13))

THEMES = {theme.name: theme for theme in (NEUTRAL, PALACE, DESERT, CAVERNS, RUINS, TEMPLE, CHESS, SPIDER, CRYSTAL,
                                          ESCHER)}
# Where a page's panel leaves too little room round it for a theme's frame, the
# narrower frame drawn instead, by theme (see fitted).
_NARROW_THEMES = {'escher': replace(ESCHER, name='escher-narrow', frame='escher-narrow', grow=(2, 5, 7))}
_VARIANTS = {theme.name: theme for theme in _NARROW_THEMES.values()}

# Level 14 (environment 6) changes look from room to room, so its menus take
# the theme of the room the Prince is in. Port (zero-based) rooms: 0-1 the
# tower over the city, which brings back the palace; 2 and 8 the spider;
# 3-4 the chessboard; 5 the crystals; 6, 7 and 9 the impossible maze; 10
# the princess's room, seen only in the ending, is the palace as well.
_FINAL_ROOM_THEMES = {0: PALACE, 1: PALACE, 2: SPIDER, 3: CHESS, 4: CHESS, 5: CRYSTAL, 6: ESCHER, 7: ESCHER,
                      8: SPIDER, 9: ESCHER, 10: PALACE}

_current = NEUTRAL


def current():
    return _current


def use(theme):
    """Select the theme that the menu pages draw with from now on."""
    global _current
    _current = theme if theme is not None else NEUTRAL
    return _current


def c(neutral):
    """The current theme's colour for a neutral menu colour."""
    key = neutral.lower()
    themed = _current.colours.get(key, key)
    return neutral if themed == key else themed


def theme_for(game):
    """The menu theme of the level being played; neutral where none is drawn.

    POP2_MENU_THEME names one theme to use everywhere instead ("neutral" turns
    the level themes off); the test suite sets it so that layout tests keep
    checking the neutral look whatever level their scene loads.
    """
    forced = THEMES.get(os.environ.get('POP2_MENU_THEME', '').strip().lower())
    if forced is not None:
        return forced
    if game is None:
        return NEUTRAL
    if getattr(game, 'caverns', None) is not None:
        # Ruins, temple and the last level (kind 6) share the cavern state object.
        if getattr(game.level, 'kind', None) == 6:
            return _FINAL_ROOM_THEMES.get(getattr(game, 'room_id', None), NEUTRAL)
        return {3: CAVERNS, 4: RUINS, 2: TEMPLE}.get(getattr(game.level, 'kind', None), NEUTRAL)
    if getattr(game, 'desert', None) is not None:
        return DESERT
    if getattr(game, 'harbor', None) is not None:
        return PALACE
    return NEUTRAL


_ROCK_THICKNESS = 9
# The area menus may cover: the room, above the health strip.
_LIMIT = (1, 0, 510, 364)
# Pages drawn at the window's resolution cover the health strip as well.
_SCREEN = (1, 0, 510, 383)


def frame_rect(rect, theme=None, clear_sides=False, limit=_LIMIT):
    """Where a panel's frame is drawn: the panel grown by the theme's margins.

    A page whose content reaches the panel's sides asks for clear sides: the
    frame then stands wholly outside the panel there.
    """
    return _grown(rect, fitted(rect, clear_sides, limit, theme), clear_sides, limit)


def fitted(rect, clear_sides=False, limit=_LIMIT, theme=None):
    """The theme whose frame is drawn round a panel at ``rect``: ``theme`` (the
    current one by default), or its narrower variant where its own frame would
    reach past ``limit`` and it has one: the maze's narrow beams, where a page's
    panel nearly fills the screen and leaves no room for the arch over the
    gargoyle. Its colours are the same."""
    theme = theme or _current
    narrow = _NARROW_THEMES.get(theme.name)
    if narrow is not None and _grown(rect, theme, clear_sides, limit) != _grown(rect, theme, clear_sides):
        return narrow
    return theme


def _grown(rect, theme, clear_sides, limit=None):
    """``rect`` grown by ``theme``'s margins, kept inside ``limit`` (when given)."""
    side, top, bottom = theme.grow
    if clear_sides:
        side = max(side, theme.frame_width)
    grown = rect[0] - side, rect[1] - top, rect[2] + side, rect[3] + bottom
    if limit is None:
        return grown
    return (max(limit[0], grown[0]), max(limit[1], grown[1]), min(limit[2], grown[2]), min(limit[3], grown[3]))


WIDE_FROM = 136     # units past the classic page's 510 from which a window gets the wide pages
WIDE_SPREAD = 172   # how much wider a 16:9 window's page is


def wide_layout(width, height, basis=510, limit=WIDE_SPREAD):
    """(spread, shift) of a wide menu page in a picture of this size; (0, 0) keeps the classic page.

    The page is 384 units tall and one unit is as wide as it is tall. A window
    wide enough (about 16:9) gets a page ``spread`` units wider than the
    classic one; a wider window centres that page, ``shift`` units in from
    each side, instead of stretching it.
    """
    extra = width * 384 / max(1, height) - basis
    if extra < WIDE_FROM:
        return 0, 0.0
    spread = int(min(extra, limit))
    return spread, (extra - spread) / 2


# A frame's loose outer pixels: hairs standing out over the room.
_LOOSE = {'spider': 11}


def _frame_place(rect, theme, clear_sides, limit):
    """Where a panel's frame picture lies, and the part of it that is shown, for
    the frame drawn in ``theme``'s place (fitted).

    A frame that would cross the area it may cover is drawn smaller, except
    for its loose outer pixels (the spider's hairs): those are cut off at the
    edge instead, so that the band stays in its place round the page.
    """
    theme = fitted(rect, clear_sides, limit, theme)
    shown = _grown(rect, theme, clear_sides, limit)
    loose = _LOOSE.get(theme.frame, 0)
    if not loose:
        return shown, shown
    wider = (limit[0] - loose, limit[1] - loose, limit[2] + loose, limit[3] + loose)
    return _grown(rect, theme, clear_sides, wider), shown


def panel(image, rect, clear_sides=False, limit=_LIMIT):
    """Draw a menu panel: its fill and the current theme's frame, in place.

    A page drawn on a picture wider than the game's gives its own ``limit``.
    """
    theme = _current
    if theme.frame is None:
        ImageDraw.Draw(image).rectangle(rect, fill=c('#181818'), outline=c('#858585'))
        return
    theme = fitted(rect, clear_sides, limit, theme)
    whole, shown = _frame_place(rect, theme, clear_sides, limit)
    picture = _frame_picture(theme.name, (whole[2] - whole[0] + 1, whole[3] - whole[1] + 1))
    if shown != whole:
        picture = picture.crop((shown[0] - whole[0], shown[1] - whole[1],
                                shown[2] - whole[0] + 1, shown[3] - whole[1] + 1))
    image.paste(picture, shown[:2], picture)
    _note_drawn(rect, clear_sides, limit)


_drawn = None       # the frame laid last at the game's resolution (drawn_frame)


def _note_drawn(rect, clear_sides, limit):
    global _drawn
    if rect is None or _current.frame is None:
        _drawn = None
        return
    theme = fitted(rect, clear_sides, limit)
    whole, _shown = _frame_place(rect, theme, clear_sides, limit)
    _drawn = theme.name, (whole[2] - whole[0] + 1, whole[3] - whole[1] + 1), whole, limit


def drawn_frame():
    """The frame that panel or ground laid last, at the game's resolution: (the theme
    that drew it, its picture's size, the picture's place on the page, the area it may
    cover), or None after a page without one. The window shows that frame's moving
    parts (frame_motion) over a page drawn at the game's resolution."""
    return _drawn


def forget_drawn_frame():
    """Forget the frame laid last, before the pages are drawn again."""
    global _drawn
    _drawn = None


_dim_levels = {}     # alpha -> the level each channel takes under black at that alpha


def dimmed(image, alpha):
    """Black at ``alpha`` over a picture, as Image.alpha_composite lays it: the game's
    picture under a page drawn at the window's resolution, and a page under its dialog.
    An opaque picture goes through a table of the very levels compositing gives, two to
    three times sooner (about 10 ms instead of 25 at 3440x1440)."""
    if image.mode != 'RGBA' or image.getchannel('A').getextrema()[0] < 255:
        return Image.alpha_composite(image, Image.new('RGBA', image.size, (0, 0, 0, alpha)))
    levels = _dim_levels.get(alpha)
    if levels is None:
        ramp = Image.frombytes('RGBA', (256, 1), bytes(v for level in range(256) for v in (level,) * 3 + (255,)))
        shade = Image.alpha_composite(ramp, Image.new('RGBA', ramp.size, (0, 0, 0, alpha))).getchannel('R')
        levels = _dim_levels[alpha] = list(shade.tobytes()) * 3 + list(range(256))
    return image.point(levels)


_held = None        # the picture that menus are drawn over again while it stays as it is
_grounds = {}       # its page grounds, by theme, panel and frame


def hold(picture):
    """Declare ``picture`` the one the open menu is drawn over again, unchanged, until another
    (or None) is held: ``ground`` then keeps the pages' grounds over it."""
    global _held
    if picture is not _held:
        _held = picture
        _grounds.clear()


def ground(viewport, rect=None, clear_sides=False, limit=_LIMIT):
    """A page's ground: ``viewport`` under the theme's veil, with the panel at ``rect`` (none
    without one), as a new picture to draw the page on.

    Over the held picture it is drawn once for each panel: darkening the whole picture and
    laying the frame took about half of a menu's drawing, again for each option the pointer
    reached.
    """
    theme = _current
    key = theme.name, rect, clear_sides, limit
    kept = _grounds.get(key) if viewport is _held else None
    if kept is None or kept[0] is not theme:
        drawn = Image.alpha_composite(viewport, Image.new('RGBA', viewport.size, (0, 0, 0, theme.dim)))
        if rect is not None:
            panel(drawn, rect, clear_sides, limit)
        _note_drawn(rect, clear_sides, limit)
        if viewport is not _held:
            return drawn
        if len(_grounds) >= 8:
            _grounds.clear()
        kept = _grounds[key] = theme, drawn
    _note_drawn(rect, clear_sides, limit)
    return kept[1].copy()


def panel_scaled(image, rect, point, limit=None):
    """Draw a framed panel on a page drawn at the window's resolution.

    ``point`` maps the page's 512x384 coordinates to the image's pixels. The
    frame is drawn at the game's resolution and enlarged without smoothing,
    like the rest of the page. Returns False for a theme without a frame, and
    the page then draws its own plain rectangle. A page laid out wider than
    the game's picture gives its own ``limit``, the area its frame may cover.
    """
    theme = _current
    if theme.frame is None:
        return False
    theme = fitted(rect, True, limit or _SCREEN, theme)
    whole, shown = _frame_place(rect, theme, True, limit or _SCREEN)
    size = (whole[2] - whole[0] + 1, whole[3] - whole[1] + 1)
    left, top = point(whole[0], whole[1])
    right, bottom = point(whole[2] + 1, whole[3] + 1)
    scaled = max(1, right - left), max(1, bottom - top)
    key = theme.name, size, scaled
    if key not in _frames:
        if len(_frames) > 24:
            _frames.clear()
        _frames[key] = _scaled_parts(_frame_picture(theme.name, size), scaled)
    box = (0, 0, *scaled)
    if shown != whole:
        cut_left, cut_top = point(shown[0], shown[1])
        cut_right, cut_bottom = point(shown[2] + 1, shown[3] + 1)
        box = (cut_left - left, cut_top - top, cut_right - left, cut_bottom - top)
        left, top = cut_left, cut_top
    for x, y, part, clear in _frames[key]:
        inside = (max(box[0], x), max(box[1], y), min(box[2], x + part.width), min(box[3], y + part.height))
        if inside[0] >= inside[2] or inside[1] >= inside[3]:
            continue
        if inside != (x, y, x + part.width, y + part.height):
            part = part.crop((inside[0] - x, inside[1] - y, inside[2] - x, inside[3] - y))
        image.paste(part, (left + inside[0] - box[0], top + inside[1] - box[1]), part if clear else None)
    return True


_frames = {}


def scaled_frame(rect, point, limit=None):
    """Where panel_scaled lays the current theme's frame round a panel at ``rect`` on a
    page drawn at the window's resolution: (the theme that draws it, the frame picture's
    size, its first pixel on the page, its enlarged size, the page's pixels it may cover
    as (left, top, right, bottom)); None for a theme without a frame."""
    if _current.frame is None:
        return None
    limit = limit or _SCREEN
    theme = fitted(rect, True, limit)
    whole, _shown = _frame_place(rect, theme, True, limit)
    left, top = point(whole[0], whole[1])
    right, bottom = point(whole[2] + 1, whole[3] + 1)
    cover = (*point(limit[0], limit[1]), *point(limit[2] + 1, limit[3] + 1))
    return (theme.name, (whole[2] - whole[0] + 1, whole[3] - whole[1] + 1), (left, top),
            (max(1, right - left), max(1, bottom - top)), cover)


def _scaled_parts(native, scaled):
    """The frame picture ``native`` enlarged to ``scaled`` without smoothing, in parts laid
    into the page: (x, y, picture, laid by its transparency). The box inside that only
    opaque pixels fill (the panel's fill, with the frame's opaque parts) goes in as it is;
    only the four bands round it are laid by their transparency. Laying all of a
    window-wide panel by its transparency took about 12 ms at 3440x1440, copying it 0.3."""
    picture = native.resize(scaled, Image.Resampling.NEAREST)
    alpha = numpy.asarray(native.getchannel('A'))
    height, width = alpha.shape
    # The smallest inset from every side inside which the native picture is opaque.
    low, high = 0, (min(width, height) + 1) // 2
    while low < high:
        inset = (low + high) // 2
        if alpha[inset:height - inset, inset:width - inset].min() == 255:
            high = inset
        else:
            low = inset + 1
    # The enlarged pixels that show that box, one fewer on each side for rounding.
    across, down = (int(low * picture.width / width) + 1, int(low * picture.height / height) + 1) if low else (0, 0)
    solid = (across, down, picture.width - across, picture.height - down)
    if (solid[0] >= solid[2] or solid[1] >= solid[3]
            or numpy.asarray(picture.getchannel('A').crop(solid)).min() != 255):
        return ((0, 0, picture, True),)
    parts = [(solid[0], solid[1], picture.crop(solid), False)]
    for band in ((0, 0, picture.width, solid[1]), (0, solid[3], picture.width, picture.height),
                 (0, solid[1], solid[0], solid[3]), (solid[2], solid[1], picture.width, solid[3])):
        if band[0] < band[2] and band[1] < band[3]:
            parts.append((band[0], band[1], picture.crop(band), True))
    return tuple(parts)


def _edge_columns(width, height, y, margin):
    """The columns of row ``y`` that lie within ``margin`` of the picture's edge.

    The painters only visit these: a frame is a thin band, and visiting every
    pixel of the panel inside it made a menu hesitate the first time it opened.
    """
    if y < margin or y >= height - margin or width <= 2 * margin:
        return range(width)
    return (*range(margin), *range(width - margin, width))


def _fill_inside(picture, margin, colour):
    if picture.width > 2 * margin and picture.height > 2 * margin:
        picture.paste(colour, (margin, margin, picture.width - margin, picture.height - margin))


def _frame_picture(name, size):
    key = name, size
    if key not in _frames:
        theme = THEMES.get(name) or _VARIANTS[name]
        fill = _rgb(theme.colour('panel'))
        _frames[key] = _PAINTERS[theme.frame](theme, size, fill)
    return _frames[key]


def _rgb(colour):
    return tuple(int(colour[i:i + 2], 16) for i in (1, 3, 5))


def _band_frame(theme, size, fill):
    """A straight moulding: the same rows on every side, mitred at the corners."""
    width, height = size
    picture = Image.new('RGBA', size, fill + (255,))
    pixels = picture.load()
    rng = random.Random(0xC0)
    bands = [[_rgb(colour) + (255,) for colour in band] for band in theme.bands]
    woven = [isinstance(band, _Weave) for band in theme.bands]
    for y in range(height):
        for x in _edge_columns(width, height, y, len(bands)):
            vertical, horizontal = min(y, height - 1 - y), min(x, width - 1 - x)
            depth = min(vertical, horizontal)
            if depth < len(bands):
                band = bands[depth]
                if woven[depth]:
                    # Along the top and the foot from the left, down the sides from the top.
                    pixels[x, y] = band[(x if vertical <= horizontal else y) % len(band)]
                else:
                    pixels[x, y] = band[0] if len(band) == 1 else rng.choice(band)
    return picture


# --- A strip of rough stone with a worn edge and no outline.
_ROCK_RUNS = (1,) * 47 + (2,) * 9 + (3,) * 3 + (4, 5)


def _worn(length, rng, corner):
    """An edge that steps in and out by a pixel, with a shallow bite now and then."""
    edge = []
    while len(edge) < length:
        edge += [rng.choice((0, 0, 0, 1, 1))] * rng.randint(4, 12)
    edge = edge[:length]
    position = rng.randint(10, 30)
    while position < length - 12:
        for index, depth in enumerate(rng.choice(((1, 2, 2, 1), (2, 2, 2), (1, 2, 2, 2, 1)))):
            edge[position + index] = max(edge[position + index], depth)
        position += rng.randint(40, 90)
    for index, depth in enumerate(corner):
        if index < length:
            edge[index] = max(edge[index], depth)
            edge[length - 1 - index] = max(edge[length - 1 - index], depth)
    return edge


def _rock_frame(theme, size, fill):
    """Speckled stone with a worn edge, as whole arrays (it was painted pixel by pixel: 50 ms)."""
    width, height = size
    thickness = _ROCK_THICKNESS
    rng = random.Random(width * 1000 + height)
    corner = (3, 2, 1)
    top_out, bottom_out = _worn(width, rng, corner), _worn(width, rng, corner)
    left_out, right_out = _worn(height, rng, corner), _worn(height, rng, corner)
    top_in, bottom_in = _worn(width, rng, ()), _worn(width, rng, ())
    left_in, right_in = _worn(height, rng, ()), _worn(height, rng, ())
    grain_rng = random.Random(0x60C)
    shades = [_rgb(colour) for colour, _count in theme.grain]
    weights = [count for _colour, count in theme.grain]
    every_shade = tuple(shades) + tuple(_rgb(colour) for colour in theme.shades)
    period = 240
    grain = []
    for _row in range(thickness + 4):
        row = []
        while len(row) < period:
            row += [grain_rng.choices(shades, weights)[0]] * grain_rng.choice(_ROCK_RUNS)
        grain.append(row[:period])

    y, x = numpy.mgrid[0:height, 0:width]
    a = numpy.asarray
    top_out, bottom_out, top_in, bottom_in = (a(v)[x] for v in (top_out, bottom_out, top_in, bottom_in))
    left_out, right_out, left_in, right_in = (a(v)[y] for v in (left_out, right_out, left_in, right_in))
    solid = ((top_out <= y) & (y <= height - 1 - bottom_out)
             & (left_out <= x) & (x <= width - 1 - right_out))
    hole = ((thickness + top_in <= y) & (y <= height - 1 - thickness - bottom_in)
            & (thickness + left_in <= x) & (x <= width - 1 - thickness - right_in))
    rock = numpy.pad(solid & ~hole, 1)      # outside the picture is not rock

    def near(dx, dy):
        return rock[1 + dy:1 + dy + height, 1 + dx:1 + dx + width]

    vertical, horizontal = numpy.minimum(y, height - 1 - y), numpy.minimum(x, width - 1 - x)
    depth = numpy.minimum(numpy.minimum(vertical, horizontal), len(grain) - 1)
    along = numpy.where(vertical <= horizontal, x, y) % period
    palette = sorted(set(colour for row in grain for colour in row))
    index = {colour: i for i, colour in enumerate(palette)}
    grain_index = a([[index[colour] for colour in row] for row in grain])[depth, along]
    # Lighting, as the painter applies it: the last edge that applies wins.
    factors = (1.0, 1.15, 0.7, 1.3, 0.6)
    lighting = numpy.zeros((height, width), numpy.intp)
    for number, (dx, dy) in enumerate(((-1, 0), (1, 0), (0, -1), (0, 1)), 1):
        lighting[~near(dx, dy)] = number
    table = numpy.zeros((len(factors), len(palette), 4), numpy.uint8)
    for f, shade in enumerate(factors):
        for i, colour in enumerate(palette):
            if shade == 1.0:
                result = colour
            else:
                lit = tuple(channel * shade for channel in colour)
                result = min(every_shade, key=lambda s: sum((p - q) ** 2 for p, q in zip(s, lit)))
            table[f, i] = (*result, 255)
    pixels = numpy.zeros((height, width, 4), numpy.uint8)
    body = solid & ~hole
    pixels[body] = table[lighting, grain_index][body]
    shadow = hole & (near(0, -1) | near(-1, 0))
    pixels[hole] = (*fill, 255)
    pixels[shadow] = (0, 0, 0, 255)
    margin = thickness + 4
    if width > 2 * margin and height > 2 * margin:
        pixels[margin:height - margin, margin:width - margin] = (*fill, 255)
    return Image.fromarray(pixels, 'RGBA')


# --- Shared helpers for the drawn frames.
_THICKNESS = {'rock': (9, 9, 9), 'sand': (11, 11, 11), 'studs': (9, 9, 9), 'columns': (13, 12, 12),
              'chess': (10, 10, 13), 'spider': (18, 18, 18), 'crystal': (12, 12, 12),
              # The maze's top: the arch over the gargoyle, then the wider top beam and its shadow.
              'escher': (18, 30, 18), 'escher-narrow': (12, 12, 12)}


def _stepped(length, rng, values, runs=(5, 14)):
    line = []
    while len(line) < length:
        line += [rng.choice(values)] * rng.randint(*runs)
    return line[:length]


def _stamp(pixels, left, top, rows, colours, mirror=False):
    """Draw a small picture given as rows of letters; '.' leaves the pixel alone."""
    for j, row in enumerate(rows):
        for i, letter in enumerate(reversed(row) if mirror else row):
            if letter != '.':
                pixels[left + i, top + j] = colours[letter]


# --- The desert: a band of sand with wind ripples, wet where it meets the sea panel.
_STARFISH = ('...s...', '...s...', 'sssssss', '.sstss.', '..sss..', '.ss.ss.', '.s...s.')


def _sand_frame(theme, size, fill):
    width, height = size
    thickness, radius = _THICKNESS['sand'][0], 14
    rng = random.Random(width * 1000 + height)
    longest = max(width, height)
    damp = {side: _stepped(longest, rng, (0, 0, 1), (8, 20)) for side in range(4)}
    edge, crest, sand, ripple, shade, wet, wetter = (_rgb(colour) + (255,) for colour in (
        '#d5a056', '#fedea5', '#f2cd8d', '#ecbc86', '#d8ab71', '#b78742', '#91622b'))
    grains = [sand] * 40 + [ripple] * 7 + [crest] * 4 + [shade] * 2
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    _fill_inside(picture, radius, fill + (255,))
    pixels = picture.load()
    for y in range(height):
        for x in _edge_columns(width, height, y, radius):
            dx, dy = min(x, width - 1 - x), min(y, height - 1 - y)
            if dx < radius and dy < radius:
                depth = radius - ((radius - dx - 0.5) ** 2 + (radius - dy - 0.5) ** 2) ** 0.5
            else:
                depth = min(dx, dy)
            if depth < 0:
                continue
            depth = int(depth)
            if dy <= dx:
                side, along = (0 if y < height // 2 else 1), x
            else:
                side, along = (2 if x < width // 2 else 3), y
            if depth == 0:
                colour = edge
            elif depth == 1:
                colour = crest
            elif depth >= thickness:
                colour = fill + (255,)
            elif depth == thickness - 1:
                colour = wetter
            elif depth == thickness - 2 or (depth == thickness - 3 and damp[side][along]):
                colour = wet
            else:
                colour = rng.choice(grains)
            pixels[x, y] = colour

    def place(side, along, depth):
        return ((along, depth), (along, height - 1 - depth), (depth, along), (width - 1 - depth, along))[side]

    # What the wind leaves on sand, no two alike: dunes, hollows, streaks, pebbles.
    pebble = _rgb('#b78742') + (255,)
    for side in range(4):
        along = radius + 3
        end = (width if side < 2 else height) - radius - 3
        while along < end - 14:
            kind = rng.choice(('dune', 'dune', 'hollow', 'streak', 'streak', 'streak', 'pebble', 'pair'))
            depth = rng.randint(3, 6)
            length = 2
            if kind in ('dune', 'hollow'):
                length = rng.randint(4, 11)
                tips = rng.randint(1, max(1, length // 3))
                for index in range(length):
                    tip = index < tips or index >= length - rng.randint(1, tips)
                    row = depth + ((1 if kind == 'dune' else -1) if tip else 0)
                    pixels[place(side, along + index, row)] = shade
                    if not tip and rng.random() < 0.8:
                        pixels[place(side, along + index, row + (-1 if kind == 'dune' else 1))] = (
                            crest if kind == 'dune' else ripple)
            elif kind == 'streak':
                length = rng.randint(5, 15)
                row = depth
                for index in range(length):
                    if rng.random() < 0.22:
                        row = min(6, max(3, row + rng.choice((-1, 1))))
                    pixels[place(side, along + index, row)] = shade if rng.random() < 0.8 else ripple
                    if index < length // 2 and rng.random() < 0.6:
                        pixels[place(side, along + index, row - 1)] = crest
            elif kind == 'pebble':
                pixels[place(side, along, depth)] = pebble
                pixels[place(side, along + 1, depth)] = pebble if rng.random() < 0.6 else shade
                pixels[place(side, along, depth - 1)] = crest
            else:
                length = rng.randint(5, 8)
                for index in range(length):
                    if index < length - 2:
                        pixels[place(side, along + index, depth - 1)] = shade
                    if index > 1:
                        pixels[place(side, along + index, depth + 1)] = shade
            along += length + rng.randint(4, 18)
    _stamp(pixels, 17, height - 9, _STARFISH, {'s': _rgb('#d26a14') + (255,), 't': _rgb('#8e4106') + (255,)})
    return picture


# --- The ruins: the palace wall's band of square sockets, in straight dressed
# stone that has started to fall apart. Every damaged place is different: a
# piece broken out, a flake off the surface, a nick, a crack. A carved ring
# marks each corner, as on the wall's arches.
_RING = (
    '.........',
    '..dddd...',
    '.d...ll..',
    '.d.dd.l..',
    '.d.d..l..',
    '.d...ll..',
    '..llll...',
    '.........',
    '.........',
)
# The kinds of damage, and how often each turns up along a side. Small panels
# get only the lighter kinds.
_DAMAGE = ('break', 'flake', 'nick', 'crack', 'split', 'inside', 'socket', 'socket', 'nick', 'crack')
_LIGHT_DAMAGE = ('nick', 'crack', 'inside', 'socket')


def _broken_edge(rng, length, deepest):
    """How deep a broken-out piece reaches at each step: ragged and lopsided."""
    peak = rng.randint(length // 4, length * 3 // 4)
    edge = []
    for index in range(length):
        share = index / peak if index < peak else (length - 1 - index) / max(1, length - 1 - peak)
        depth = 1 + round((deepest - 1) * share) + rng.choice((-1, 0, 0, 0, 1))
        edge.append(min(deepest, max(1, depth)))
    return edge


def _studs_frame(theme, size, fill):
    width, height = size
    thickness = _THICKNESS['studs'][0]
    lit, face, dark, deep, sunk = (_rgb(colour) + (255,) for colour in (
        '#9a93b5', '#736b96', '#332a67', '#251c5d', '#413871'))
    marble = [_rgb('#5c5485')] * 5 + [_rgb('#534b7e')] * 3 + [_rgb('#4e467b')]
    stain = {_rgb('#5c5485'): _rgb('#4a4178'), _rgb('#534b7e'): _rgb('#413871'), _rgb('#4e467b'): _rgb('#3c336e')}
    rng = random.Random(0x5D)
    wear = random.Random(width * 1000 + height)
    longest = max(width, height)
    stained = [_stepped(longest, wear, (0, 0, 0, 1), (10, 34)) for _side in range(4)]
    opaque_fill = fill + (255,)
    picture = Image.new('RGBA', size, opaque_fill)
    pixels = picture.load()

    def place(side, along, depth):
        return ((along, depth), (along, height - 1 - depth), (depth, along), (width - 1 - depth, along))[side]

    # Walk along each side and damage it here and there, never twice the same way running.
    gone = [[0] * longest for _side in range(4)]      # broken out of the outer edge
    eaten = [[0] * longest for _side in range(4)]     # broken out of the inner edge
    cracks, crumbled = [], []
    for side in range(4):
        length = width if side < 2 else height
        kinds = _DAMAGE if length >= 150 else _LIGHT_DAMAGE
        along = thickness + wear.randint(6, 22)
        last = None
        while along < length - thickness - 30:
            kind = wear.choice([kind for kind in kinds if kind != last])
            last = kind
            span = 0
            if kind == 'break':
                edge = _broken_edge(wear, wear.randint(10, 19), wear.randint(3, 5))
                if wear.random() < 0.6:
                    cracks.append((side, along + edge.index(max(edge)), max(edge) + 1, thickness - 1))
            elif kind == 'flake':
                edge = [wear.choice((1, 1, 2)) for _step in range(wear.randint(12, 30))]
                edge[0] = edge[-1] = 1
            elif kind == 'nick':
                edge = _broken_edge(wear, wear.randint(3, 7), wear.randint(1, 3))
            else:
                edge = []
            if kind == 'inside':
                bite = _broken_edge(wear, wear.randint(4, 11), wear.randint(1, 3))
                for index, depth in enumerate(bite):
                    eaten[side][along + index] = depth
                span = len(bite)
            elif kind == 'crack':
                cracks.append((side, along, 1, wear.randint(4, 7)))
            elif kind == 'split':
                # A crack right through the band, with a second one branching off it.
                cracks.append((side, along, 0, thickness))
                cracks.append((side, along + 1, wear.randint(3, 5), thickness - 1))
            elif kind == 'socket':
                crumbled.append((side, along))
            for index, depth in enumerate(edge):
                gone[side][along + index] = depth
            along += max(span, len(edge)) + wear.randint(14, 46)

    # One corner has come away altogether.
    lost = wear.randrange(4) if min(width, height) >= 150 else None
    ragged = [wear.choice((6, 7, 7, 8, 9)) for _step in range(2 * thickness + 8)]

    for y in range(height):
        run, colour = 0, marble[0]
        for x in _edge_columns(width, height, y, thickness):
            dx, dy = min(x, width - 1 - x), min(y, height - 1 - y)
            depth = min(dx, dy)
            if depth >= thickness:
                continue
            if run == 0:
                run, colour = rng.choice(_ROCK_RUNS) + 1, rng.choice(marble)
            run -= 1
            if dy <= dx:
                side, along = (0 if y < height // 2 else 1), x
            else:
                side, along = (2 if x < width // 2 else 3), y
            upper = side in (0, 2)
            missing, bitten = gone[side][along], eaten[side][along]
            if depth < missing:
                pixels[x, y] = (0, 0, 0, 0)
            elif missing and depth == missing:
                pixels[x, y] = deep        # the broken face
            elif depth >= thickness - bitten:
                continue                   # the panel shows where the inner edge is gone
            elif bitten and depth == thickness - 1 - bitten:
                pixels[x, y] = dark
            elif depth == 0:
                pixels[x, y] = lit if upper else dark
            elif depth == thickness - 1:
                pixels[x, y] = deep if upper else face
            else:
                pixels[x, y] = (stain[colour] if stained[side][along] else colour) + (255,)

    # The sockets: sunk squares, dark under their upper and left rims.
    solid = set(marble) | set(stain.values())
    for side in range(4):
        length = width if side < 2 else height
        room = length - 2 * thickness - 2
        count = (room + 3) // 8
        start = thickness + 1 + (room - (count * 8 - 3)) // 2
        for index in range(count):
            for i in range(5):
                for j in range(5):
                    x, y = place(side, start + index * 8 + i, 2 + j)
                    if pixels[x, y][:3] not in solid:
                        continue           # broken away here
                    dx, dy = (i, j) if side < 2 else (j, i)
                    if side == 1:
                        dy = 4 - dy
                    if side == 3:
                        dx = 4 - dx
                    pixels[x, y] = deep if dy == 0 or dx == 0 else face if dy == 4 or dx == 4 else sunk
        # A socket whose rim has crumbled: the hollow has spread unevenly around it.
        for crumbled_side, along in crumbled:
            if crumbled_side != side:
                continue
            first = start + max(0, min(count - 1, (along - start) // 8)) * 8
            for _grain in range(wear.randint(5, 9)):
                i, j = wear.choice(((-1, wear.randint(0, 4)), (5, wear.randint(0, 4)),
                                    (wear.randint(0, 4), -1), (wear.randint(0, 4), 5),
                                    (wear.randint(1, 3), 4), (4, wear.randint(1, 3))))
                x, y = place(side, first + i, 2 + j)
                if pixels[x, y][3]:
                    pixels[x, y] = sunk if wear.random() < 0.6 else deep
    for corner, (left, top) in enumerate(((0, 0), (width - thickness, 0), (0, height - thickness),
                                          (width - thickness, height - thickness))):
        _stamp(pixels, left, top, _RING, {'d': deep, 'l': lit})
        if corner != lost:
            continue
        for j in range(thickness + 3):
            for i in range(thickness + 3):
                x = i if corner in (0, 2) else width - 1 - i
                y = j if corner in (0, 1) else height - 1 - j
                reach = ragged[i - j + thickness + 3]
                if i + j < reach:
                    pixels[x, y] = (0, 0, 0, 0)
                elif i + j == reach and pixels[x, y][3] and min(i, j) < thickness:
                    pixels[x, y] = deep
    for side, along, first, last in cracks:
        for depth in range(first, last):
            x, y = place(side, along, depth)
            if pixels[x, y][3]:
                pixels[x, y] = deep
            along += wear.choice((-1, 0, 0, 1, 1))
    return picture


# The invaders' serpent sign, large, drawn after the one daubed on the palace
# walls: an uneven brush line, not a neat curve. The head curls back inside the
# upper loop; the neck runs down into a wide, flattened coil that thins to its
# tail. Each point is the middle of the line and half its thickness there.
_SERPENT = (
    (31.0, 13.0, 0.8), (33.0, 11.5, 1.6), (34.0, 9.0, 2.2), (34.5, 6.5, 3.2), (33.0, 4.0, 2.6),
    (30.0, 2.3, 2.0), (25.0, 1.8, 2.0), (20.5, 3.0, 2.3), (18.5, 6.0, 2.8), (19.5, 10.0, 2.8),
    (21.5, 14.0, 2.5), (24.0, 17.5, 2.3), (28.5, 20.5, 2.2), (33.0, 23.5, 2.3), (36.0, 27.5, 2.6),
    (36.5, 32.5, 2.2), (34.0, 37.5, 2.4), (29.0, 42.0, 2.3), (22.0, 44.8, 2.0), (14.0, 45.0, 2.2),
    (7.5, 42.0, 2.6), (3.5, 37.0, 2.8), (3.0, 31.0, 2.8), (5.5, 26.0, 2.6), (11.0, 23.0, 2.2),
    (18.0, 22.8, 2.0), (23.0, 25.0, 2.3), (25.5, 29.5, 2.2), (25.5, 34.0, 2.0), (22.5, 37.3, 1.9),
    (17.0, 38.0, 1.8), (13.0, 36.0, 1.9), (12.0, 33.0, 1.8), (14.0, 30.8, 1.5), (17.5, 30.5, 1.1),
    (19.5, 31.5, 0.6),
)


def _serpent_mask(height):
    scale = height / 48.0
    image = Image.new('L', (round(40 * scale), height), 0)
    draw = ImageDraw.Draw(image)
    rng = random.Random(0x5E)
    points = (_SERPENT[0],) + _SERPENT + (_SERPENT[-1],)
    wobble = 1.0
    for index in range(1, len(points) - 2):
        before, start, end, after = points[index - 1:index + 3]
        for step in range(16):
            t = step / 16.0
            # A curve through the points (Catmull-Rom), so the line has no corners.
            x, y, half = (0.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                 + (3 * b - a - 3 * c + d) * t ** 3)
                          for a, b, c, d in zip(before, start, end, after))
            if step % 4 == 0:
                wobble = rng.uniform(0.88, 1.12)       # the brush pressed unevenly
            half = max(0.5, half * wobble) * scale
            draw.ellipse((x * scale - half, y * scale - half, x * scale + half, y * scale + half), fill=255)
    return image


# How far a theme's sign takes the background toward its mark colour.
_MARK_STRENGTH = {'spider': 0.3}


def _spider_pattern(width, height):
    """The spider's fur, for the panel: its texture, not its shape.

    The shadowed side of each lobe and the crevice under it are a scatter
    of specks, thick in the crevice and thinning out across the lobe, as the
    room's art dithers them, with a few pores on the lit parts. Drawn once
    per panel size, always the same.
    """
    shade, rng = _spider_shade(width, height)
    marks = rng.random((height, width)) < 0.012 + 0.42 * shade
    return Image.fromarray(numpy.where(marks, 255, 0).astype(numpy.uint8))


def _spider_shade(width, height, cell=15.0, margin=None, reach=2.5):
    """How shadowed each pixel is among the spider's lobes, 0 to 1, and the
    random sequence that drew them (the panel's specks follow from it).

    Rounded lobes packed together, a little stretched and bent, each lit
    from the upper left: the shadowed side of each lobe and the crevice
    under it are dark. Each lobe is only looked for near its centre: some
    twenty lie that near any pixel. A pixel whose nearest two are not both
    that near (hardly ever) is then compared with every lobe, so the field
    is exactly the one that comparing every lobe with every pixel gives.
    With ``margin``, only the strip that far in from each edge is wanted (a
    frame's band); lobes that cannot reach it are skipped, and the shade
    inside the strip means nothing.
    """
    rng = numpy.random.default_rng(0x7A2C)
    count = int(width * height / (cell * cell)) + 1
    points = numpy.column_stack((rng.uniform(-cell, width + cell, count), rng.uniform(-cell, height + cell, count)))
    stretch = rng.uniform(0.7, 1.35, count)
    y, x = numpy.mgrid[0:height, 0:width].astype(float)
    wx = x + 2.5 * numpy.sin(y / 9.0 + 0.7) + 1.8 * numpy.sin((x + y) / 13.0)
    wy = y + 2.5 * numpy.sin(x / 10.0 + 1.9) + 1.8 * numpy.sin((x - y) / 15.0)
    first = numpy.full((height, width), numpy.inf)
    second = numpy.full((height, width), numpy.inf)
    near_x = numpy.zeros((height, width))
    near_y = numpy.zeros((height, width))
    reach, bend = reach * cell, 4.3     # how far a lobe is looked for (in cells); the most the bending moves a pixel
    for (px, py), squash in zip(points, stretch):
        across, down = reach / squash + bend, reach * squash + bend
        left, right = max(0, int(px - across)), min(width, int(px + across) + 2)
        top, bottom = max(0, int(py - down)), min(height, int(py + down) + 2)
        if left >= right or top >= bottom:
            continue
        if margin is not None and (margin <= left and right <= width - margin
                                   and margin <= top and bottom <= height - margin):
            continue                    # wholly inside the strip: it cannot reach it
        window = slice(top, bottom), slice(left, right)
        dx = wx[window] - px
        dx *= squash
        dy = wy[window] - py
        dy /= squash
        distance = numpy.hypot(dx, dy)
        nearest, runner_up = first[window], second[window]      # views, changed in place
        closer = distance < nearest
        numpy.minimum(runner_up, distance, out=runner_up)
        numpy.copyto(runner_up, nearest, where=closer)
        numpy.copyto(nearest, distance, where=closer)
        numpy.copyto(near_x[window], dx, where=closer)
        numpy.copyto(near_y[window], dy, where=closer)
    # Beyond the reach a nearer lobe may have been missed: every lobe, in the
    # same order (the first of two equally near is the nearest, as above).
    missed = second > reach
    if margin is not None:
        missed[margin:height - margin, margin:width - margin] = False
    rows, columns = numpy.nonzero(missed)
    for start in range(0, len(rows), 512):
        ys, xs = rows[start:start + 512], columns[start:start + 512]
        dx = (wx[ys, xs][:, None] - points[:, 0]) * stretch
        dy = (wy[ys, xs][:, None] - points[:, 1]) / stretch
        distance = numpy.hypot(dx, dy)
        nearest = distance.argmin(axis=1)
        picked = numpy.arange(len(ys)), nearest
        first[ys, xs] = distance[picked]
        second[ys, xs] = numpy.partition(distance, 1, axis=1)[:, 1] if len(points) > 1 else numpy.inf
        near_x[ys, xs], near_y[ys, xs] = dx[picked], dy[picked]
    with numpy.errstate(invalid='ignore'):      # unreached pixels inside a strip
        radius = numpy.maximum(1.0, (first + second) / 2)
        away = numpy.clip((near_x + near_y) / (1.41 * radius), 0, 1)
        crevice = numpy.clip(1 - (second - first) / 4.0, 0, 1)
        shade = numpy.clip(0.65 * away ** 1.6 + 0.8 * crevice ** 1.5, 0, 1)
    return shade, rng


_marks = {}
_spots = {}     # where each sign has its pixels


def watermark(image, rect, point=None, avoid=(), within=None):
    """Leave the theme's sign on a finished page, faintly, behind its text.

    Only the page's own background colours change, each to a slightly darker
    shade, so text, outlines and pictures stay as they are. ``point`` is given
    by pages drawn at the window's resolution: the sign is then drawn at the
    game's resolution and enlarged without smoothing. ``avoid`` lists the
    rectangles where pictures go, in the image's own pixels: a slot still waiting for its picture has a
    background colour, and the sign must not show there and then vanish.
    ``within``, a box in the image's pixels, limits the sign to the part of a
    page that was drawn again over a page that already had it: the sign's
    darker shades are not background colours, so the rest would not change.
    """
    theme = _current
    if theme.mark is None:
        return
    if theme.frame == 'spider':
        # The spider's fur over the whole panel rather than one sign.
        size = (rect[2] - rect[0] + 1, rect[3] - rect[1] + 1)
        key = 'spider', size
        if key not in _marks:
            _marks[key] = _spider_pattern(*size)
        mask = _marks[key]
        box = (rect[0], rect[1], rect[0] + mask.width, rect[1] + mask.height)
        height = key
    else:
        height = (rect[3] - rect[1]) * 3 // 5
        if height < 60:
            return
        if height not in _marks:
            _marks[height] = _serpent_mask(height)
        mask = _marks[height]
        left = (rect[0] + rect[2] + 1 - mask.width) // 2
        top = (rect[1] + rect[3] + 1 - mask.height) // 2 + 6
        box = (left, top, left + mask.width, top + mask.height)
    key = height
    if point is not None:
        box = (*point(box[0], box[1]), *point(box[2], box[3]))
        key = height, box[2] - box[0], box[3] - box[1]
        if key not in _marks:
            if len(_marks) > 24:        # each window size has its own: keep only the recent ones
                _marks.clear()
            _marks[key] = mask.resize(key[1:], Image.Resampling.NEAREST)
        mask = _marks[key]
    width = mask.width
    if within is not None:
        part = (max(box[0], within[0]), max(box[1], within[1]), min(box[2], within[2]), min(box[3], within[3]))
        if part[0] >= part[2] or part[1] >= part[3]:
            return
        # The same sign, cut to the part: its spots are counted from the part's corner.
        key = key, part[0] - box[0], part[1] - box[1], part[2] - box[0], part[3] - box[1]
        if key not in _spots:
            if len(_spots) > 24:
                _spots.clear()
            _spots[key] = numpy.flatnonzero(numpy.asarray(mask)[key[2]:key[4], key[1]:key[3]]).astype(numpy.int32)
        box, width = part, part[2] - part[0]
    # Only the sign's own pixels are looked at: these pages are redrawn on every key.
    if key not in _spots:
        if len(_spots) > 24:
            _spots.clear()
        _spots[key] = numpy.flatnonzero(numpy.asarray(mask)).astype(numpy.int32)
    spots = _spots[key]
    if avoid:
        rows, columns = numpy.divmod(spots, width)
        keep = numpy.ones(len(spots), dtype=bool)
        for left, top, right, bottom in avoid:
            keep &= ~((rows >= top - box[1]) & (rows <= bottom - box[1])
                      & (columns >= left - box[0]) & (columns <= right - box[0]))
        spots = spots[keep]
    part = image.crop(box)
    pixels = numpy.array(part if part.mode == 'RGBA' else part.convert('RGBA'))
    # Each pixel as one number, red in its lowest byte, compared without its alpha.
    flat = pixels.view('<u4').reshape(-1)
    under = flat[spots] & 0xFFFFFF
    toward = _rgb(theme.mark)
    changed = False
    for colour in {_rgb(theme.colour(role)) for role in ('panel', 'row', 'row_dark', 'selected', 'hover')}:
        same = spots[under == (colour[0] | colour[1] << 8 | colour[2] << 16)]
        if len(same):
            red, green, blue = (round(a + (b - a) * _MARK_STRENGTH.get(theme.name, 0.4))
                                for a, b in zip(colour, toward))
            flat[same] = red | green << 8 | blue << 16 | 0xFF000000
            changed = True
    if changed:
        image.paste(Image.fromarray(pixels, 'RGBA'), box)


# --- The temple: carved red stone. Two columns with leaf capitals carry a lintel
# with a frieze of rosettes between leaves; a moulded base runs below.
_FRIEZE = (
    '........................',
    '....hh...hhh...hh.......',
    '...hoo..hoooo..ooh..hh..',
    '..hood..ooooo..dooh.od..',
    '..ood...ooood...doo.dd..',
    '..dd.....ddd.....dd.....',
    '........................',
)
_CAPITAL = (
    'ddddddddddddd',
    'hhhhhhhhhhhho',
    'ooooooooooood',
    'ddddddddddddd',
    'dhoodhoodhood',
    'dhoodhoodhood',
    'ddhoddhoddhod',
    '.ddddddddddd.',
    '.ohhhbhhoood.',
    '.ddddddddddd.',
)
_PLINTH = (
    '.ddddddddddd.',
    '.ohhhbhhoood.',
    'ddddddddddddd',
    'hhhhhhhhhhhho',
    'hoooooooooood',
    'hoddddddddhod',
    'hodooooooohod',
    'hodhhhhhhhhod',
    'hoooooooooood',
    'ddddddddddddd',
)
_CORNER_ROSETTE = (
    'd...........d',
    'd.h..hhh..h.d',
    'd...hoooo...d',
    'd...ooooo...d',
    'd...ooood...d',
    'd.h..ddd..h.d',
    'd...........d',
)
_BEAD = ('hh', 'od', 'dd')


def _columns_frame(theme, size, fill):
    width, height = size
    side, top, bottom = _THICKNESS['columns']
    colours = {letter: _rgb(colour) + (255,) for letter, colour in (
        ('.', '#520808'), ('o', '#731100'), ('h', '#a1251e'), ('b', '#c8402a'), ('d', '#210000'))}
    shaft = [_rgb(colour) + (255,) for colour in (
        '#210000', '#390800', '#520808', '#631810', '#7b2108', '#a1251e', '#8a2414', '#731100', '#631810',
        '#520808', '#210000')]
    shadow = _rgb(theme.colour('well_dark')) + (255,)
    lit, face, low, dark = (_rgb(colour) + (255,) for colour in ('#7b2910', '#731100', '#631810', '#210000'))
    opaque_fill = fill + (255,)
    picture = Image.new('RGBA', size, opaque_fill)
    pixels = picture.load()
    under = height - bottom

    # The same carved band above and below; its fillet is on the panel's side.
    for start, edge_rows, frieze_top in ((0, ((0, lit), (1, face), (9, dark), (10, low), (11, dark)), 2),
                                         (under, ((0, dark), (1, low), (2, dark), (10, face), (11, dark)), 3)):
        for x in range(width):
            for row, colour in edge_rows:
                pixels[x, start + row] = colour
            for row in range(7):
                pixels[x, start + frieze_top + row] = colours['.']
        # Whole motifs only, spread evenly between the two corner blocks.
        room = width - 2 * side
        count = max(1, round(room / 24))
        for index in range(count):
            left = side + round((index + 0.5) * room / count - 8.5)
            _stamp(pixels, left, start + frieze_top, [row[2:19] for row in _FRIEZE], colours)
            if index:
                _stamp(pixels, side + round(index * room / count) - 1, start + frieze_top + 2, _BEAD, colours)
        for left in (0, width - side):
            _stamp(pixels, left, start + frieze_top, _CORNER_ROSETTE, colours)
    for x in range(side, width - side):
        pixels[x, top] = shadow

    for left in (0, width - side):
        outside = 0 if left == 0 else side - 1
        for y in range(top, under):
            below, above = y - top, under - 1 - y
            if below < len(_CAPITAL):
                letters = _CAPITAL[below]
            elif above < len(_PLINTH):
                letters = _PLINTH[len(_PLINTH) - 1 - above]
            else:
                letters = None
            for across in range(side):
                x = left + across
                if letters is None:
                    if across in (0, side - 1):
                        # The shaft is slimmer: the room shows outside it, the panel inside.
                        if across == outside:
                            pixels[x, y] = (0, 0, 0, 0)
                        continue
                    # Joints between the drums: a dark line that sags, with light under it.
                    joint = (below - len(_CAPITAL)) % 44
                    sag = 1 if 2 < across < side - 3 else 0
                    if joint == 30 + sag:
                        pixels[x, y] = shaft[0]
                    elif joint == 31 + sag and sag:
                        pixels[x, y] = colours['b']
                    else:
                        pixels[x, y] = shaft[across - 1]
                elif letters[across] == '.' and across in (0, side - 1):
                    pixels[x, y] = (0, 0, 0, 0) if across == outside else opaque_fill
                else:
                    pixels[x, y] = colours[letters[across]]
    for y in range(top + 1, under):
        if pixels[side, y] == opaque_fill:
            pixels[side, y] = shadow
    return picture


# --- Level 14's chessboard: one row of the board's squares, violet and pearl
# in turn, each lit on its upper edge and shaded on its lower and right edges
# like the room's tiles, its face polished like the board's (a lighter upper
# left half over the plain face below the diagonal, two hard shades of the
# room); under the lower row, the board's dark front face.
_CHESS_SQUARES = (
    # (upper edge, polished half, face, lower and right edges) for the violet and the pearl squares
    ('#553c59', '#442643', '#300838', '#221127'),
    ('#f5f4f1', '#e6e7e5', '#cfcfd0', '#aba4a7'),
)
_CHESS_FACE = ('#341f39', '#221127', '#1a0c1e')


def _chess_runs(length, size):
    """Split ``length`` into an odd number of near-square runs, so that the
    squares alternate from one violet corner to the next."""
    count = max(1, round(length / size))
    if count % 2 == 0:
        count += 1 if length / size > count else -1
    edges = [round(index * length / count) for index in range(count + 1)]
    return list(zip(edges, edges[1:]))


def _chess_frame(theme, size, fill):
    width, height = size
    band, _, bottom = _THICKNESS['chess']
    face_rows = bottom - band
    picture = Image.new('RGBA', size, fill + (255,))
    pixels = picture.load()
    squares = [[_rgb(colour) + (255,) for colour in shades] for shades in _CHESS_SQUARES]
    board = height - face_rows      # the squares end here and the front face follows

    def square(left, top, right, low, kind):
        upper, polish, face, lower = squares[kind]
        half = ((right - left) + (low - top)) // 2      # the polished half ends at this diagonal
        for y in range(top, low):
            for x in range(left, right):
                if y == top:
                    colour = upper
                elif y == low - 1 or x == right - 1:
                    colour = lower
                else:
                    colour = polish if (x - left) + (y - top) < half else face
                pixels[x, y] = colour

    for top in (0, board - band):
        square(0, top, band, top + band, 0)
        square(width - band, top, width, top + band, 0)
        for index, (start, end) in enumerate(_chess_runs(width - 2 * band, band)):
            square(band + start, top, band + end, top + band, 1 - index % 2)
    for left in (0, width - band):
        for index, (start, end) in enumerate(_chess_runs(board - 2 * band, band)):
            square(left, band + start, left + band, band + end, 1 - index % 2)
    for row, colour in enumerate(_CHESS_FACE[:face_rows]):
        for x in range(width):
            pixels[x, board + row] = _rgb(colour) + (255,)
    return picture


# --- Level 14's spider: a tarantula's coat round the panel. A velvet band
# of dark browns carries the same lobes as the panel's fur, smaller, like the
# ribs of its legs (deep crevices, shaded sides, lit tops with a glint, a few
# pores); fuzz in two layers stands out of it, long bristles in tufts at
# their own angles (now and then two or three from one root, splaying apart,
# a third of them catching the light), and here and there, where the coat is
# thin, one long guard hair on its own. Nothing is combed one way.
_SPIDER_VELVET = (
    ('#2b0f06', '#322114'), ('#502f25', '#322114', '#502f25'), ('#6f3723', '#502f25', '#6f3723', '#734a2b'),
    ('#8c5230', '#6f3723', '#9d542e', '#6f3723'), ('#6f3723', '#502f25', '#734a2b'), ('#502f25', '#322114'),
    ('#2b0f06',),
)
# Each band row one tone darker in the lobes' crevices, one lighter on them.
_SPIDER_VELVET_SHADOW = ('#1a0a06', '#2b0f06', '#322114', '#502f25', '#322114', '#2b0f06', '#2b0f06')
_SPIDER_VELVET_LIT = ('#322114', '#6f3723', '#8c5230', '#ab6436', '#8c5230', '#502f25', '#2b0f06')
_SPIDER_GLINT = '#bf713c'
_SPIDER_PORES = ('#1a0a06', '#2b0f06', '#47172a')
_SPIDER_FUZZ = ('#6f3723', '#502f25', '#734a2b', '#8c5230')
_SPIDER_BRISTLE = ('#9d542e', '#8c5230', '#6f3723', '#502f25', '#3a2218')
_SPIDER_PALE = ('#d48e54', '#bf713c', '#ab6436', '#8c5230', '#502f25')
_SPIDER_FUR_LOBE = 9.0      # the band's lobes, across; the panel's are 15


def _spider_frame(theme, size, fill):
    width, height = size
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    pixels = picture.load()
    # Three random sequences of their own, so that each layer stays as it is
    # whatever the others do: the coat, the band's lobes and the guard hairs.
    rng = random.Random(0x7A2A)
    pattern = random.Random(0x10BE)
    zone = _THICKNESS['spider'][0]
    velvet = [[_rgb(colour) + (255,) for colour in row] for row in _SPIDER_VELVET]
    shadowed = [_rgb(colour) + (255,) for colour in _SPIDER_VELVET_SHADOW]
    lit = [_rgb(colour) + (255,) for colour in _SPIDER_VELVET_LIT]
    glint = _rgb(_SPIDER_GLINT) + (255,)
    band_pores = [_rgb(colour) + (255,) for colour in _SPIDER_PORES]
    outside = zone - len(velvet)    # the outer pixels, where only hairs reach
    opaque = fill + (255,)
    lobes = _spider_shade(width, height, _SPIDER_FUR_LOBE, zone)[0].tolist()    # plain floats: quicker to read one by one
    choose, roll_next = rng.choice, pattern.random
    # Only the band's own pixels, row by row (the inside is filled below).
    for y in range(outside, height - outside):
        row = lobes[y]
        if y < zone or y >= height - zone or width <= 2 * zone:
            columns = range(outside, width - outside)
        else:
            columns = (*range(outside, zone), *range(width - zone, width - outside))
        for x in columns:
            depth = min(x, y, width - 1 - x, height - 1 - y) - outside
            if depth >= len(velvet):
                continue
            colour = choose(velvet[depth])
            shade, roll = row[x], roll_next()
            if shade > 0.6 and roll < 0.75:
                colour = shadowed[depth]
            elif shade > 0.3 and roll < 0.5:
                colour = shadowed[depth] if roll < 0.2 else velvet[depth][-1]
            elif shade < 0.2:
                if depth in (2, 3, 4) and shade < 0.08 and roll < 0.35:
                    colour = glint
                elif roll < 0.55:
                    colour = lit[depth]
                elif roll > 0.96:
                    colour = pattern.choice(band_pores)
            pixels[x, y] = colour
    _fill_inside(picture, zone, opaque)
    fuzz = [_rgb(colour) + (255,) for colour in _SPIDER_FUZZ]
    dark = [_rgb(colour) + (255,) for colour in _SPIDER_BRISTLE]
    pale = [_rgb(colour) + (255,) for colour in _SPIDER_PALE]
    pores = [_rgb(colour) + (255,) for colour in ('#2b0f06', '#1a0a06', '#47172a')]

    def put(x, y, colour):
        if 0 <= x < width and 0 <= y < height:
            depth = min(x, y, width - 1 - x, height - 1 - y) - outside
            if depth < len(velvet) - 2:        # the inner edge stays clean
                pixels[x, y] = colour

    def bristle(x, y, out, lean, length, slope, bend, shades):
        """A fine hair: outward, drifting sideways by `slope` a step and
        curving a little more by `bend` as it goes, darkening to its tip."""
        drift = 0.0
        for step in range(length):
            drift += slope + bend * step
            colour = shades[min(len(shades) - 1, step * len(shades) // length)]
            put(x + out[0] * step + lean[0] * round(drift), y + out[1] * step + lean[1] * round(drift), colour)

    # Each side: the positions along it, where a point at a depth into the
    # band lies, which way is out, and which way is along.
    sides = (
        (range(outside, width - outside), lambda a, d: (a, outside + d), (0, -1), (1, 0)),
        (range(outside, height - outside), lambda a, d: (width - 1 - outside - d, a), (1, 0), (0, 1)),
        (range(outside, width - outside), lambda a, d: (a, height - 1 - outside - d), (0, 1), (-1, 0)),
        (range(outside, height - outside), lambda a, d: (outside + d, a), (-1, 0), (0, -1)),
    )
    for span, place, out, lean in sides:
        tuft = 0.6                    # how thick the coat is here; it wanders along the side
        for along in span:
            tuft = min(1.0, max(0.2, tuft + rng.uniform(-0.15, 0.15)))
            # Fuzz: the inner layer short and dense, the outer one patchier.
            x, y = place(along, 0)
            for step in range(1, rng.choice((1, 2, 2, 3)) + 1):
                put(x + out[0] * step, y + out[1] * step, rng.choice(fuzz))
            if rng.random() < 0.55 * tuft:
                drift = rng.choice((-1, 0, 1))
                for step in range(2, rng.choice((3, 4, 4, 5)) + 1):
                    put(x + out[0] * step + lean[0] * drift * (step // 3),
                        y + out[1] * step + lean[1] * drift * (step // 3), rng.choice(dark[1:]))
            # Fur on the band: short strokes in every direction, and pores.
            for _stroke in range(2):
                if rng.random() < 0.45:
                    x, y = place(along, rng.choice((1, 2, 3, 4)))
                    bristle(x, y, out, lean, rng.choice((2, 2, 3)), rng.choice((-1, -0.5, 0, 0.5, 1)), 0,
                            (rng.choice(fuzz), rng.choice(dark)))
            if rng.random() < 0.06:
                put(*place(along, rng.choice((2, 3, 4))), rng.choice(pores))
            # The long bristles, in tufts.
            if rng.random() < 0.55 * tuft + 0.06:
                x, y = place(along, rng.choice((0, 1, 2, 3)))
                shades = pale if rng.random() < 0.3 else dark
                length = rng.choice((5, 6, 6, 7, 8, 8, 9, 10, 11))
                slope = rng.gauss(0, 0.36)
                for _hair in range(rng.choice((1, 1, 1, 2, 2, 3))):
                    bristle(x, y, out, lean, length, slope, rng.uniform(-0.03, 0.03), shades)
                    slope += rng.choice((-1, 1)) * rng.uniform(0.15, 0.35)
                    length = max(4, length + rng.choice((-2, -1, 0, 1)))
    # The guard hairs: now and then, only where the coat is thin round about,
    # one hair out to the frame's edge, standing on its own.
    guard = random.Random(0x6A2D)
    for span, place, out, lean in sides:
        last = -99
        for along in span:
            if along - last < 9 or guard.random() > 0.08:
                continue
            x, y = place(along, 0)
            hairs = 0
            for side_step in range(-3, 4):
                for step in range(4, 9):
                    px = x + out[0] * step + lean[0] * side_step
                    py = y + out[1] * step + lean[1] * side_step
                    if 0 <= px < width and 0 <= py < height and pixels[px, py][3]:
                        hairs += 1
            if hairs > 3:
                continue
            last = along
            bristle(x, y, out, lean, outside + guard.choice((0, 1, 1)), guard.gauss(0, 0.22),
                    guard.uniform(-0.02, 0.02), pale if guard.random() < 0.5 else dark)
    return picture


# --- Level 14's crystals: a band of cut glass round the panel, seen through
# like the room's crystals. A white line runs along its outer edge where the
# light falls (top and left) and a grey one where it does not; inside it the
# outer facet, tinted nearly opaque, then a ridge, then the table, tinted
# half through and cut into long irregular trapezoids by facet lines that
# lean one way and the other in turn; about one facet in three carries one of
# the room's iridescent tints, and a facet next to a line catches a little
# more light. A dark seam meets the panel. The corners are mitred.
_CRYSTAL_GREYS = ('#303830', '#505858', '#707070', '#919090', '#b8c0c0', '#d8d8d8', '#e4e6e0')
_CRYSTAL_EDGE = '#f4f6f2'
_CRYSTAL_TINTS = ('#f0d0b0', '#b8f0e8', '#c0a8b8', '#f0f0b0')
# Per side (top, right, bottom, left): the outer edge (a grey, or None for the
# white line), the outer facet as (grey, opacity), the ridge, the table as
# (grey, opacity) and the line next to the seam.
_CRYSTAL_SIDES = (
    (None, (5, 200), None, (4, 120), 2),
    (3, (2, 170), 4, (3, 110), None),
    (3, (1, 180), 4, (3, 110), None),
    (None, (5, 185), None, (4, 120), 2),
)
_CRYSTAL_MITRE = (None, 4, 2, 4)        # the diagonal at the top left, top right, bottom right and bottom left
_CRYSTAL_TABLE = range(5, 10)           # the table's depths into the band


def _band_pixels(width, height, band):
    """(x, y, side, along, depth, diagonal) for every pixel of a frame's band.

    Sides: 0 top (along = x), 1 right (along = y), 2 bottom (along = x), 3
    left (along = y). A pixel belongs to the side it is nearest; on a corner's
    diagonal two are as near, ``diagonal`` is true and the first clockwise
    from the top is given.
    """
    for y in range(height):
        for x in _edge_columns(width, height, y, band):
            distances = (y, width - 1 - x, height - 1 - y, x)
            depth = min(distances)
            if depth >= band:
                continue
            side = distances.index(depth)
            yield x, y, side, (x, y, x, y)[side], depth, distances.count(depth) > 1


def _corner_of(side, along, width, height):
    """Which corner a diagonal pixel of ``side`` lies on: 0 top left, 1 top right,
    2 bottom right, 3 bottom left."""
    first_half = along < (width, height)[side % 2] / 2
    return {(0, True): 0, (0, False): 1, (1, True): 1, (1, False): 2,
            (2, True): 3, (2, False): 2, (3, True): 0, (3, False): 3}[side, first_half]


def _crystal_frame(theme, size, fill):
    width, height = size
    band = _THICKNESS['crystal'][0]
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    picture.paste(fill + (255,), (band, band, width - band, height - band))
    pixels = picture.load()
    greys = [_rgb(colour) + (255,) for colour in _CRYSTAL_GREYS]
    edge = _rgb(_CRYSTAL_EDGE) + (255,)
    tints = [_rgb(colour) + (255,) for colour in _CRYSTAL_TINTS]
    rng = random.Random(0xC8A)
    sides = []
    for length in (width, height, width, height):
        # (where a facet line crosses the table's middle, its lean, the facet's
        # extra opacity, its tint or None), along the side.
        lines, along, lean = [], -rng.randint(0, 20), 1
        while along < length + 20:
            along += rng.randint(14, 44)
            lean = -lean
            lines.append((along, lean, rng.choice((-30, -15, 0, 15, 30, 45)),
                          rng.choice(tints) if rng.random() < 0.33 else None))
        sides.append(lines)
    middle = (_CRYSTAL_TABLE[0] + _CRYSTAL_TABLE[-1]) / 2

    def colour(spec):
        return edge if spec is None else greys[spec]

    for x, y, side, along, depth, diagonal in _band_pixels(width, height, band):
        outer, outer_face, ridge, table, inner = _CRYSTAL_SIDES[side]
        if depth == band - 1:
            pixels[x, y] = greys[0]                     # the seam on the panel
        elif diagonal:
            pixels[x, y] = colour(_CRYSTAL_MITRE[_corner_of(side, along, width, height)])
        elif depth == 0:
            pixels[x, y] = colour(outer)
        elif depth == 4:
            pixels[x, y] = colour(ridge)
        elif depth == band - 2:
            pixels[x, y] = colour(inner)
        elif depth < 4:
            shade, opacity = outer_face
            pixels[x, y] = greys[shade][:3] + (opacity,)
        else:
            pixels[x, y] = _crystal_table(sides[side], along, depth - middle, side in (0, 3), greys, edge, table)
    return picture


def _crystal_table(lines, along, offset, lit, greys, edge, table):
    """A pixel of the crystal band's table, ``offset`` across it from its middle."""
    shade, opacity = table
    previous = None
    for cut, lean, extra, tint in lines:
        here = cut + round(offset * lean)
        if along == here:
            return edge if lit else greys[4]           # a facet line
        if along < here:
            near = previous is not None and along - previous <= 1
            alpha = max(60, min(230, opacity + extra + (40 if near else 0)))
            return (tint if tint is not None else greys[shade])[:3] + (alpha,)
        previous = here
    return (0, 0, 0, 0)


# --- Level 14's maze: four sandstone beams round the panel, each lying over
# the next at one corner and under the previous one at the other, a loop no
# real frame could make. They are drawn as the room draws its beams, lit from
# the upper left: a top of rounded cobbles (each stone lit on its upper left,
# a shade darker at its foot, dark joints round it), the row of pale lumps
# along the front edge with their shadow under it, and on the top and bottom
# beams the front face carrying the room's blue script; the upright beams show
# their shaded side instead. A beam on top reaches a little past the one under
# it, and the top and left beams cast their shadows on the panel.
#
# In the middle of the top beam sits the gargoyle of native room 7 with its
# folded wings: the room's own drawing, read from the imported level when the
# frame is first drawn (nothing of it is in the code), cut to the figure and
# lightened a few steps up the room's browns into the beam's light. It sits
# in the frieze as in the room: the beam's top (its lit line, two pixels
# thick, the cobbles, the lip and the under-lip) swells up over it in an
# arch, so the frieze grows as tall as the gargoyle, and the script stops
# either side of it at a ringed dot the same distance away. Now and then it
# opens its mouth as in the room (frame_motion). Without the imported level
# the beam runs on plain under the room the arch would have covered.
_ESCHER_BEAM, _ESCHER_REACH = 15, 2     # a beam's width; how far one on top reaches past the one under it
_ESCHER_DEEPER = 3                      # the top beam is wider: its frieze is as tall as the gargoyle
_ESCHER_UP, _ESCHER_RAMP, _ESCHER_LINE = 8, 20, 2   # the arch: its rise, its slopes' length, its lit line's rows
_ESCHER_LIFT = _ESCHER_UP + _ESCHER_LINE - 1        # how far the arch rises above the beams
_ESCHER_TOP_BAND = 8                    # the beam's rows that the arch lifts: lit edge, cobbles, lip, under-lip
_ESCHER_SCRIPT_ROWS = range(10, 15)     # the top beam's script
_ESCHER_COBBLES = ('#f0c090', '#e4a46c', '#f0b880', '#d0a069', '#e0b081', '#c89058')
_ESCHER_COBBLE_LIT = ('#f0d0b0', '#efdfd1', '#f0e0c0')
_ESCHER_COBBLE_FOOT = ('#c09068', '#b08048', '#bc8654')
_ESCHER_JOINT = ('#906840', '#805838', '#a07a50')
_ESCHER_LIP, _ESCHER_LIP_GAP = ('#f0d0b0', '#efdfd1', '#f0e0c0'), '#e4a46c'
_ESCHER_UNDER, _ESCHER_UNDER_LUMP = ('#805028', '#704820'), '#a07a50'
_ESCHER_FACE_TOP, _ESCHER_FACE_FOOT = ('#b08048', '#a07a50'), '#683818'
_ESCHER_GROUND, _ESCHER_GROUND_LOW = ('#886850', '#886850', '#a07a50', '#805838'), '#705840'
_ESCHER_STROKE_LIT, _ESCHER_STROKE, _ESCHER_STROKE_DARK = '#58a8e0', '#305060', '#083860'
_ESCHER_SIDE, _ESCHER_SIDE_FOOT = ('#a07038', '#906030', '#805028', '#704820', '#704820', '#603008'), '#503008'
_ESCHER_SHADOW = '#281808'
_ESCHER_END_LIT, _ESCHER_END_DARK = '#f0d0b0', '#683818'
_ESCHER_GLYPHS = (
    ('.##.', '#..#', '###.', '#...', '.###'),          # e
    ('.###', '#...', '.##.', '...#', '###.'),          # S
    ('#.', '#.', '#.', '#.', '.#'),                    # l
    ('###.', '#..#', '###.', '#.#.', '#..#'),          # R
    ('.###', '#..#', '.###', '...#', '.##.'),          # g
    ('.##', '#..', '###', '#..', '#..'),               # f
    ('.###.', '#...#', '#.#.#', '#...#', '.###.'),     # a ringed dot
)
# The room's browns, darkest first: the gargoyle is lightened up this ramp.
_ESCHER_BROWNS = ('#000000', '#101810', '#281808', '#312110', '#402008', '#503018', '#604028', '#704820',
                  '#805838', '#906840', '#a07a50', '#b08048', '#c09068', '#d0a069', '#e4a46c', '#f0c090',
                  '#f0d0b0')
_ESCHER_FACE_STEPS, _ESCHER_WING_STEPS = 4, 3
# The gargoyle: its rows (of the room's 25) that the figure keeps, brow to chin,
# and each wing column's first and last row; columns count from the face's left
# edge (the face is 22 wide). Its jaw ends where the room's light floor begins
# (this bright and up), cut alike on both sides.
_ESCHER_FACE_ROWS = (3, 20)
_ESCHER_WINGS = {-9: (12, 14), -8: (10, 15), -7: (7, 15), -6: (6, 16), -5: (5, 17), -4: (4, 16), -3: (4, 16),
                 -2: (4, 17), -1: (4, 16),
                 22: (4, 15), 23: (4, 15), 24: (4, 16), 25: (4, 16), 26: (5, 15), 27: (6, 15), 28: (7, 16),
                 29: (8, 14), 30: (10, 15), 31: (12, 16)}
_ESCHER_FLOOR = 77
_ESCHER_GAP = 2                         # between a wing and the ringed dot beside it
# The gargoyle is a pixel wider on its right than a mirror would be: the
# script's right half stands a pixel further out, as far from it as the left.
_ESCHER_SHIFT = 1
# AnimFinlGargoyle's records (a5-0x2946 + 2) and how many ticks each is held
# on the frame, a little slower than the room's one each.
_ESCHER_MOUTH = (4, 3, 4, 5, 3, 4, 2)
_ESCHER_HOLDS = (1, 2, 1, 2, 2, 1, 1)


def _escher_colours(names):
    return [_rgb(colour) + (255,) for colour in names]


def _escher_glyph_columns(length):
    """The script's columns from its start, ``length`` of them: each the five rows' strokes."""
    columns = []
    while len(columns) < length:
        for glyph in _ESCHER_GLYPHS:
            for column in range(len(glyph[0])):
                columns.append(tuple(glyph[row][column] == '#' for row in range(5)))
            columns.append((False,) * 5)
        columns.append((False,) * 5)
    return columns[:length]


def _escher_cobbles(rng, length):
    """The two courses of a beam's cobbles, three rows and two: rounded stones,
    each lit on its upper left, a shade darker along its foot, its corners
    rounded off into the dark joints round it."""
    cobbles, lit = _escher_colours(_ESCHER_COBBLES), _escher_colours(_ESCHER_COBBLE_LIT)
    feet, joints = _escher_colours(_ESCHER_COBBLE_FOOT), _escher_colours(_ESCHER_JOINT)
    rows = []
    for height in (3, 2):
        course = [[None] * length for _ in range(height)]
        along = -rng.randint(0, 4)
        while along < length:
            size = rng.randint(4, 6)
            colour, foot, joint = rng.choice(cobbles), rng.choice(feet), rng.choice(joints)
            for step in range(size):
                x = along + step
                if not 0 <= x < length:
                    continue
                last = step == size - 1
                for row in range(height):
                    bottom = row == height - 1
                    if last or bottom and step == 0:
                        course[row][x] = joint
                    elif bottom:
                        course[row][x] = foot
                    elif row == 0 and (step in (1, 2) or step == 0 and height == 3):
                        course[row][x] = lit[(step + row) % len(lit)]
                    else:
                        course[row][x] = colour
            along += size
        rows += course
    return rows


def _escher_profile(rng, length, horizontal):
    """A beam's rows across it from its upper (or left) edge, each ``length``
    long: the cobbled top's lit edge, the cobbles, the lip and the shadow under
    it, then the front face with its script or the upright's shaded side."""
    cobbles, lit = _escher_colours(_ESCHER_COBBLES), _escher_colours(_ESCHER_COBBLE_LIT)
    lips, lip_gap = _escher_colours(_ESCHER_LIP), _rgb(_ESCHER_LIP_GAP) + (255,)
    unders, lump = _escher_colours(_ESCHER_UNDER), _rgb(_ESCHER_UNDER_LUMP) + (255,)
    rows = [[rng.choice(lit) if rng.random() < 0.6 else rng.choice(cobbles) for _ in range(length)]]
    rows += _escher_cobbles(rng, length)
    lip, under, along = [], [], 0
    while along < length:
        size = rng.choice((2, 3, 3))
        for step in range(size + 1):
            gap = step == size
            lip.append(lip_gap if gap else rng.choice(lips))
            under.append(rng.choice(unders) if gap or rng.random() < 0.4 else lump)
        along += size + 1
    rows += [lip[:length], under[:length]]
    if horizontal:
        ground, low = _escher_colours(_ESCHER_GROUND), _rgb(_ESCHER_GROUND_LOW) + (255,)
        stroke, stroke_lit, stroke_dark = _escher_colours((_ESCHER_STROKE, _ESCHER_STROKE_LIT, _ESCHER_STROKE_DARK))
        tops = _escher_colours(_ESCHER_FACE_TOP)
        rows.append([rng.choice(tops) for _ in range(length)])
        script = _escher_glyph_columns(length)
        for row in range(5):
            line = []
            for x in range(length):
                if script[x][row]:
                    line.append(stroke if row and script[x][row - 1] else stroke_lit)
                elif row and x and script[x - 1][row - 1]:
                    line.append(stroke_dark if rng.random() < 0.5 else low)
                else:
                    line.append(low if row == 4 else rng.choice(ground))
            rows.append(line)
        rows.append([_rgb(_ESCHER_FACE_FOOT) + (255,)] * length)
    else:
        sides = _escher_colours(_ESCHER_SIDE)
        for shade in sides:
            rows.append([shade if rng.random() < 0.85 else rng.choice(sides) for _ in range(length)])
        rows.append([_rgb(_ESCHER_SIDE_FOOT) + (255,)] * length)
    return rows


def _escher_top_profile(rng, length):
    """The top beam's rows: a ground row more above the script, and the script's
    shadow and a darker row under it, before the face's foot."""
    rows = _escher_profile(rng, length, True)
    extra = random.Random(0xE5D1)
    grounds, low = _escher_colours(_ESCHER_GROUND), _rgb(_ESCHER_GROUND_LOW) + (255,)
    strokes = _escher_colours((_ESCHER_STROKE, _ESCHER_STROKE_LIT))
    stroke_dark = _rgb(_ESCHER_STROKE_DARK) + (255,)
    head, script, foot = rows[:9], rows[9:14], rows[14]
    script[4] = [extra.choice(grounds) if colour == low else colour for colour in script[4]]
    stroked = [colour in strokes for colour in script[4]]
    shadow = [stroke_dark if x and stroked[x - 1] and extra.random() < 0.5 else extra.choice(grounds)
              for x in range(length)]
    return head + [[extra.choice(grounds) for _ in range(length)]] + script + [shadow, [low] * length, foot]


def _escher_beams(size, fill):
    """The four beams round the panel, without the arch."""
    width, height = size
    beam, reach, deeper = _ESCHER_BEAM, _ESCHER_REACH, _ESCHER_DEEPER
    side, top = reach + beam + 1, reach + beam + deeper + 1      # the band at the sides and foot, at the top
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    picture.paste(fill + (255,), (side - 1, top - 1, width - side + 1, height - side + 1))
    pixels = picture.load()
    rng = random.Random(0xE5C6)
    shadow = _rgb(_ESCHER_SHADOW) + (255,)
    end_lit, end_dark = _rgb(_ESCHER_END_LIT) + (255,), _rgb(_ESCHER_END_DARK) + (255,)
    inner_right, inner_bottom = width - reach - beam, height - reach - beam
    # (horizontal, the beam's first row or column, where it runs from and to,
    # its lit or dark ends, shaded at its start by the beam over it, the rows
    # it gives up at its start to the wider top beam). The top beam lies
    # under the left one and over the right one, out to the picture's edge.
    plan = ((True, reach, reach + beam, width, (None, end_dark), True, 0),
            (False, inner_right, reach + beam, height, (None, end_dark), True, deeper),     # right, over the bottom
            (True, inner_bottom, 0, inner_right, (end_lit, None), False, 0),               # bottom, over the left
            (False, reach, 0, inner_bottom, (end_lit, None), False, 0))                    # left, over the top
    for number, (horizontal, first, start, stop, ends, shaded, dropped) in enumerate(plan):
        rows = _escher_top_profile(rng, stop - start) if number == 0 else _escher_profile(rng, stop - start,
                                                                                          horizontal)
        start += dropped
        for across, row in enumerate(rows):
            row = row[dropped:]
            for index, colour in enumerate(row):
                if shaded and index < 2:
                    # The beam over it, up or left of it, casts its shadow here.
                    colour = shadow if index == 0 else _darker(colour)
                elif index == 0 and ends[0] is not None:
                    colour = ends[0]
                elif index == len(row) - 1 and ends[1] is not None:
                    colour = ends[1]
                along = start + index
                pixels[(along, first + across) if horizontal else (first + across, along)] = colour
    # The top and left beams' shadows on the panel.
    for x in range(reach + beam, inner_right):
        pixels[x, top - 1] = shadow
    for y in range(top, inner_bottom):
        pixels[reach + beam, y] = shadow
    return picture


def _escher_frame(theme, size, fill):
    width, height = size
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    picture.paste(_escher_beams((width, height - _ESCHER_LIFT), fill), (0, _ESCHER_LIFT))
    art = _escher_art() if _escher_fits(width) else None
    if art is not None:
        _escher_carve(picture, art)
    return picture


def _escher_fits(width):
    """Whether a top beam this long has room for the gargoyle, its wings, the
    arch's slopes and a dot either side, clear of the upright beams."""
    figure = max(_ESCHER_WINGS) - min(_ESCHER_WINGS) + 1
    return width >= 2 * (_ESCHER_REACH + _ESCHER_BEAM + _ESCHER_RAMP + 1) + figure


def _escher_carve(picture, art):
    """Lay the top beam's script out again either side of the gargoyle, swell
    the beam's top over it and set the figure in the frieze."""
    width = picture.width
    pixels = picture.load()
    reach, beam, blank = _ESCHER_REACH, _ESCHER_BEAM, (False,) * 5
    top = _ESCHER_LIFT + reach                  # the top beam's first row
    face_left = (width - 22) // 2
    rng = random.Random(0x5E12)
    grounds = _escher_colours(_ESCHER_GROUND)
    stroke, stroke_lit, stroke_dark = _escher_colours((_ESCHER_STROKE, _ESCHER_STROKE_LIT, _ESCHER_STROKE_DARK))
    script_rows = [top + row for row in _ESCHER_SCRIPT_ROWS]
    shadow_row = script_rows[-1] + 1
    first_x, last_x = reach + beam + 3, width - reach - beam - 1
    # The beam's own script goes, its stones' ground staying ground.
    for y in script_rows + [shadow_row]:
        for x in range(first_x, last_x):
            if pixels[x, y] in (stroke, stroke_lit, stroke_dark):
                pixels[x, y] = rng.choice(grounds)
    # Laid out again from the gargoyle outwards: a ringed dot beyond each wing,
    # the left half the mirror of the right.
    dot = _ESCHER_GLYPHS[-1]
    right_dot = face_left + max(_ESCHER_WINGS) + 1 + _ESCHER_GAP
    right_half = {right_dot + column: tuple(dot[row][column] == '#' for row in range(5))
                  for column in range(len(dot[0]))}
    start = right_dot + len(dot[0]) + 1
    for index, column in enumerate(_escher_glyph_columns(last_x - start)):
        right_half[start + index] = column
    axis = 2 * face_left + 21                   # x and axis - x mirror each other about the face
    layout = {axis - x: column for x, column in right_half.items() if first_x <= axis - x}
    layout.update({x + _ESCHER_SHIFT: column for x, column in right_half.items() if x + _ESCHER_SHIFT < last_x})
    for x in range(first_x, last_x):
        column, before = layout.get(x), layout.get(x - 1, blank)
        if column is None and not any(before):
            continue
        column = column or blank
        for row, y in enumerate(script_rows):
            if column[row]:
                pixels[x, y] = stroke if row and column[row - 1] else stroke_lit
            elif row and before[row - 1] and rng.random() < 0.5:
                pixels[x, y] = stroke_dark
        if before[4] and not column[4] and rng.random() < 0.5:
            pixels[x, shadow_row] = stroke_dark
    # The arch: over the figure the beam's top stands _ESCHER_UP rows higher,
    # easing back down either side over _ESCHER_RAMP columns; the frieze's
    # ground fills the rows it leaves, and its lit line runs along its top.
    figure, offset = art.figure
    left = face_left + offset
    right = left + figure.width
    plain = picture.copy().load()
    edge = _escher_colours(_ESCHER_COBBLE_LIT)
    up, ramp, band = _ESCHER_UP, _ESCHER_RAMP, _ESCHER_TOP_BAND
    for x in range(left - ramp - 1, right + ramp + 1):
        if left <= x < right:
            rise = up
        else:
            away = left - x if x < left else x - right + 1
            rise = 0 if away > ramp else round(up * (1 + math.cos(math.pi * away / ramp)) / 2)
        if not rise:
            continue
        for row in range(band + 1):
            pixels[x, top + row - rise] = plain[x, top + row]
        for row in range(band - rise + 1, band + 1):
            pixels[x, top + row] = rng.choice(grounds)
        for row in range(_ESCHER_LINE):
            pixels[x, top - rise - row] = edge[(x + row) % len(edge)]
    picture.alpha_composite(figure, (left, top))


# The maze's narrow beams, where a page's panel leaves too little room round
# it for the arch over the gargoyle (Controls, the saves, screenshots and the
# Cutscene Viewer, whose panels nearly fill the screen): the same loop of four
# beams, each nine pixels wide, its cobbled top's lit edge, two courses of
# lumpy cobbles and the lit lip over a smooth front face (or the upright's
# shaded side), as the first maze frame drew them.
_NARROW_COBBLES = ('#f0c090', '#e4a46c', '#f0b880', '#d0a069', '#e4a46c')
_NARROW_COBBLE_LIT = ('#f0d0b0', '#efdfd1', '#f0c090')
_NARROW_JOINT = ('#a07a50', '#906840')
_NARROW_LIP = ('#f0d0b0', '#efdfd1', '#f0d0b0', '#f0c090')
_NARROW_FRONT = ('#a07038', '#805028', '#683818')
_NARROW_SIDE = ('#906030', '#704820', '#603008')
_NARROW_END_LIT, _NARROW_END_DARK = '#f0d0b0', '#683818'
_NARROW_SHADOW = '#281808'
_NARROW_BEAM, _NARROW_REACH = 9, 2      # a beam's width; how far one on top reaches past the one below


def _narrow_profile(rng, length, face):
    """A beam lying along x, as rows across it from its upper (or left)
    edge: the cobbled top's lit edge, two courses of lumpy cobbles, the lit
    lip, then ``face``."""
    cobbles = [_rgb(colour) + (255,) for colour in _NARROW_COBBLES]
    lit = [_rgb(colour) + (255,) for colour in _NARROW_COBBLE_LIT]
    joints = [_rgb(colour) + (255,) for colour in _NARROW_JOINT]
    rows = [[rng.choice(lit) if rng.random() < 0.7 else rng.choice(cobbles) for _along in range(length)]]
    offset = 0
    for _course in range(2):
        course = [[], []]
        along = -offset
        while len(course[0]) < length + offset:
            size, colour = rng.randint(3, 6), rng.choice(cobbles)
            for step in range(size):
                last = step == size - 1
                course[0].append(rng.choice(joints) if last and rng.random() < 0.6
                                 else rng.choice(lit) if step and rng.random() < 0.5 else colour)
                course[1].append(rng.choice(joints) if last or rng.random() < 0.35 else colour)
            along += size
        rows += [row[offset:offset + length] for row in course]
        offset = rng.randint(1, 3)
    rows.append([_rgb(rng.choice(_NARROW_LIP)) + (255,) for _along in range(length)])
    rows += [[_rgb(colour) + (255,)] * length for colour in face]
    return rows


def _narrow_escher_frame(theme, size, fill):
    width, height = size
    beam, reach = _NARROW_BEAM, _NARROW_REACH
    band = _THICKNESS['escher-narrow'][0]       # reach + beam + the shadow row
    picture = Image.new('RGBA', size, (0, 0, 0, 0))
    pixels = picture.load()
    _fill_inside(picture, band - 1, fill + (255,))
    rng = random.Random(0xE5C4)
    shadow = _rgb(_NARROW_SHADOW) + (255,)
    end_lit, end_dark = _rgb(_NARROW_END_LIT) + (255,), _rgb(_NARROW_END_DARK) + (255,)
    inner_right, inner_bottom = width - reach - beam, height - reach - beam
    # (horizontal, the beam's first row or column, where it runs from and to,
    # its lit or dark ends, rows darkened by the beam over it at its start)
    # Top: under the left beam, over the right one, out to the picture's edge.
    beams = ((True, reach, reach + beam, width, (None, end_dark), True),
             (False, inner_right, reach + beam, height, (None, end_dark), True),     # right, over the bottom
             (True, inner_bottom, 0, inner_right, (end_lit, None), False),           # bottom, over the left
             (False, reach, 0, inner_bottom, (end_lit, None), False))                # left, over the top
    for horizontal, first, start, stop, ends, shaded in beams:
        rows = _narrow_profile(rng, stop - start, _NARROW_FRONT if horizontal else _NARROW_SIDE)
        for across, row in enumerate(rows):
            for index, colour in enumerate(row):
                if shaded and index < 2:
                    # The beam over it, up or left of it, casts its shadow here.
                    colour = shadow if index == 0 else _darker(colour)
                elif index == 0 and ends[0] is not None:
                    colour = ends[0]
                elif index == len(row) - 1 and ends[1] is not None:
                    colour = ends[1]
                along = start + index
                pixels[(along, first + across) if horizontal else (first + across, along)] = colour
    # The top and left beams' shadows on the panel.
    for x in range(reach + beam, inner_right):
        pixels[x, reach + beam] = shadow
    for y in range(reach + beam + 1, inner_bottom):
        pixels[reach + beam, y] = shadow
    return picture


class _EscherArt(NamedTuple):
    figure: tuple       # (the gargoyle with its wings, cut and lightened; its left edge from the face's)
    mouth: dict         # record -> the face of that record, cut and lightened like the figure's


_escher_art_kept = []


def _escher_art():
    """The gargoyle of native room 7 as the frame draws it (_EscherArt), read from
    the imported level the first time; None without it."""
    if not _escher_art_kept:
        try:
            _escher_art_kept.append(_read_escher_art())
        except (OSError, KeyError, ValueError, IndexError, struct.error):
            _escher_art_kept.append(None)
    return _escher_art_kept[0]


def _custom_sprites(room, resource, records):
    """Records of a CUST resource of a level 14 room (the port's numbering), drawn
    as the room draws them: record -> (picture, its bottom, its x)."""
    from pop2.caverns import cavern_command_sprite, room_assets

    _program, resources, palette, shapes = room_assets(14, room)
    data = resources['CUST'][resource]['data']
    first = struct.unpack_from('>H', data, 2)[0]
    sprites = {}
    for record in records:
        shape, bottom, x, _pass, mode = struct.unpack_from('>5h', data, 30 + record * 32)
        sprite = cavern_command_sprite(['back', first + shape, 0, 0, mode, 0, [], 4], resources, palette, shapes)
        sprites[record] = sprite.convert('RGBA'), bottom, x
    return sprites


def _read_escher_art():
    from pop2.final_scenery import GARGOYLE_POSITIONS

    # Record 0 is the room's back picture, with the gargoyle's face at rest
    # and its wings; records 2-5 are its face's frames (CUST 4150, room 7).
    sprites = _custom_sprites(6, 4150, (0, 2, 3, 4, 5))
    back, bottom, x = sprites[0]
    gargoyle_bottom, gargoyle_x = GARGOYLE_POSITIONS[0]
    left, top = x + gargoyle_x, gargoyle_bottom - 24 - (bottom - back.height)
    source = back.load()
    first, last = _ESCHER_FACE_ROWS
    browns = [_rgb(colour) for colour in _ESCHER_BROWNS]

    def lighter(colour, steps):
        red, green, blue, alpha = colour
        if blue > red + 20:                     # leave anything bluish alone
            return colour
        near = min(range(len(browns)), key=lambda i: sum((a - b) ** 2 for a, b in zip(browns[i], colour)))
        return browns[min(len(browns) - 1, near + steps)] + (alpha,)

    def light(colour):
        return (colour[0] * 3 + colour[1] * 6 + colour[2]) // 10

    # The jaw ends where the room's light floor under it begins, column by
    # column from the foot up (so no holes), and alike on both sides.
    bottoms = []
    for column in range(22):
        row = last - 1
        while row >= first and light(source[left + column, top + row]) >= _ESCHER_FLOOR:
            row -= 1
        bottoms.append(row)
    face = {(column, row) for column in range(22) for row in range(first, max(bottoms[column], bottoms[21 - column]) + 1)}
    offset = min(_ESCHER_WINGS)
    figure = Image.new('RGBA', (max(_ESCHER_WINGS) - offset + 1, last - first), (0, 0, 0, 0))
    pixels = figure.load()
    for column, (top_row, bottom_row) in _ESCHER_WINGS.items():
        for row in range(top_row, bottom_row + 1):
            pixels[column - offset, row - first] = lighter(source[left + column, top + row], _ESCHER_WING_STEPS)
    for column, row in face:
        pixels[column - offset, row - first] = lighter(source[left + column, top + row], _ESCHER_FACE_STEPS)
    mouth = {}
    for record in set(_ESCHER_MOUTH):
        frame = sprites[record][0].load()
        shown = Image.new('RGBA', (22, last - first), (0, 0, 0, 0))
        drawn = shown.load()
        for column, row in face:
            drawn[column, row - first] = lighter(frame[column, row], _ESCHER_FACE_STEPS)
        mouth[record] = shown
    return _EscherArt((figure, offset), mouth)


def _darker(colour):
    return tuple(value * 3 // 5 for value in colour[:3]) + (255,)


_PAINTERS = {'rock': _rock_frame, 'bands': _band_frame, 'sand': _sand_frame,
             'studs': _studs_frame, 'columns': _columns_frame, 'chess': _chess_frame,
             'spider': _spider_frame, 'crystal': _crystal_frame, 'escher': _escher_frame,
             'escher-narrow': _narrow_escher_frame}


# --- Frames that move. Now and then a part of a frame changes as the room it
# comes from does, at the game's rate of twelve ticks a second: the crystals
# catch the light in a few places along the band, each place on its own, with
# the room's own glints growing and shrinking over five ticks, then waiting 40
# to 79 as AnimFinlCrystal waits (the room's fourth glint, 28 pixels across, is
# left out: it would cover the menu's text); the maze's gargoyle opens its mouth
# with AnimFinlGargoyle's frames, held a little longer than in the room, then
# waits 40 to 80 ticks. Like the gargoyle, the glints are read from the imported
# level. The window shows these parts over the page, each in a small item of its
# own (pop2.frame_motion_view): the page is not drawn again for them.
TICK = 1 / 12
_CRYSTAL_GLINTS = (8, 9, 10, 9, 8)      # CUST 4125 records of native room 6, one a tick


class _Cycle:
    """A part of a frame shown now and then: its frames (dx, dy, picture, ticks) in
    turn from (x, y), then nothing for ``waits`` ticks (fewest, most), then again."""

    def __init__(self, x, y, frames, first_wait, waits, rng):
        self.x, self.y, self.frames, self.waits, self.rng = x, y, tuple(frames), waits, rng
        self.frame = None                   # the frame shown; None while the part waits
        self.left = max(1, first_wait)      # ticks until it changes

    def step(self):
        self.left -= 1
        if self.left > 0:
            return False
        if self.frame is not None and self.frame + 1 == len(self.frames):
            self.frame, self.left = None, self.rng.randint(*self.waits)
        else:
            self.frame = 0 if self.frame is None else self.frame + 1
            self.left = self.frames[self.frame][3]
        return True

    def shown(self):
        if self.frame is None:
            return None
        dx, dy, picture, _ticks = self.frames[self.frame]
        return self.x + dx, self.y + dy, picture


class FrameMotion:
    """The moving parts of one frame picture. ``step`` moves them on by a tick and
    tells whether any of them changed; ``parts`` gives each part's (x, y, picture) in
    the frame picture's pixels while it shows, and None while it does not."""

    def __init__(self, cycles):
        self.cycles = tuple(cycles)

    def step(self):
        changed = [cycle.step() for cycle in self.cycles]
        return any(changed)

    def parts(self):
        return [cycle.shown() for cycle in self.cycles]


_motions = {}


def frame_motion(name, size):
    """The moving parts (FrameMotion) of the frame picture of ``size`` that theme
    ``name`` draws (as drawn_frame and scaled_frame name it), or None when it has
    none. The same parts are given while that frame stays in use, so a page drawn
    again goes on with them where they were."""
    theme = THEMES.get(name) or _VARIANTS.get(name)
    maker = _MOTIONS.get(theme.frame) if theme is not None else None
    if maker is None:
        return None
    key = name, size
    if key not in _motions:
        if len(_motions) >= 8:
            _motions.clear()
        _motions[key] = maker(size)
    return _motions[key]


_glints_kept = []


def _crystal_glints():
    """The crystal room's glints by record, read from the imported level the first
    time; None without it."""
    if not _glints_kept:
        try:
            sprites = _custom_sprites(5, 4125, sorted(set(_CRYSTAL_GLINTS)))
            _glints_kept.append({record: sprite for record, (sprite, _bottom, _x) in sprites.items()})
        except (OSError, KeyError, ValueError, IndexError, struct.error):
            _glints_kept.append(None)
    return _glints_kept[0]


def _crystal_motion(size):
    width, height = size
    glints = _crystal_glints() if width > 60 and height > 80 else None
    if glints is None:
        return None
    # Three places along the top, one on each upright, two along the foot.
    rng = random.Random(0x9117)
    places = ([(rng.randint(30, width - 31), 4) for _ in range(3)] + [(4, rng.randint(40, height - 41))]
              + [(rng.randint(30, width - 31), height - 11) for _ in range(2)]
              + [(width - 11, rng.randint(40, height - 41))])
    frames = [(-(glints[record].width // 2), -(glints[record].height // 2), glints[record], 1)
              for record in _CRYSTAL_GLINTS]
    return FrameMotion([_Cycle(x, y, frames, rng.randint(0, 45) + 1, (40, 79), rng) for x, y in places])


def _escher_motion(size):
    width = size[0]
    art = _escher_art() if _escher_fits(width) else None
    if art is None:
        return None
    frames = [(0, 0, art.mouth[record], ticks) for record, ticks in zip(_ESCHER_MOUTH, _ESCHER_HOLDS)]
    return FrameMotion([_Cycle((width - 22) // 2, _ESCHER_LIFT + _ESCHER_REACH, frames, 12, (40, 80),
                               random.Random(0x6A26))])


_MOTIONS = {'crystal': _crystal_motion, 'escher': _escher_motion}
