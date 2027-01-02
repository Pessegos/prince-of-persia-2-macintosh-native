"""The Controls page of the game menu: what each key and button does.

Port-only. The overview draws the keyboard or the controller with each
action's keys lit; the remap view lists keys or buttons per action. It edits the
window's live Bindings, so a change works at once; the window keeps it.
"""

import colorsys
from collections import deque
import functools
import math
import sys

from PIL import Image, ImageColor, ImageDraw

from pop2.bitmap_labels import label_text
from pop2 import menu_theme
from pop2.menu_theme import c
from pop2.controls_art import (DPAD_ARMS, INK, KEY_TRAVEL, LINE_GAP, MOVE_SIDES, PAD_HEIGHT, PAD_WIDTH, PS_COLORS, REST,
                               SHOULDERS, STICK_TRAVEL, XBOX_COLORS, PadView, button_icon, draw_leds, key_top,
                               keyboard_case, keycap, legend_ink, pad_art, pad_live, pad_shell, part_order,
                               part_sprite, stop_short, tone, trigger_depth, trigger_rows, windows_flag)
from pop2.game_ui import DevelopmentMenu, centered_panel
from pop2.input_bindings import ACTION_BY_NAME, DOWN_DIAGONALS, JUMP_ACTIONS, key_name, key_token, pad_name
from pop2.menu_animation import drag_resistance, edge_impulse, scroll_step

GOLD, WHITE, MUTED, ERROR = '#f4d873', '#eeeeee', '#999999', '#ff9b9b'
# Jump, Crouch, Sword and Time left take the Xbox colours of their default
# buttons (A, B, X, Y); Move takes the friezes' turquoise.
# A pressed button that does nothing in the game lights in the menus' gold;
# the guide button white, as the real one lights.
NEUTRAL_GLOW = (244, 216, 115)
GUIDE_GLOW = (250, 244, 224)
ACTION_COLORS = {
    'left': (82, 181, 189), 'right': (82, 181, 189), 'up': XBOX_COLORS['a'], 'down': XBOX_COLORS['b'],
    'grab': (232, 128, 52), 'sword': XBOX_COLORS['x'], 'time': XBOX_COLORS['y'], 'pause': (156, 118, 214),
    'menu': (214, 128, 176),
    'jump_forward': XBOX_COLORS['a'], 'jump_left': (75, 186, 139), 'jump_right': (176, 199, 81),
    'down_left': (230, 93, 105), 'down_right': (244, 145, 105),
}
# The D-pad lights as one control, in Move's colour.
DPAD_ACTIONS = {'dpup': 'up', 'dpdown': 'down', 'dpleft': 'left', 'dpright': 'right'}
# The shoulders light in pairs, the same on both sides, whatever they do: the
# triggers in gold, which stands out on their dark mauve, the bumpers in Grab's
# orange, which stands out on their ivory.
SHOULDER_GLOW = {'lefttrigger': NEUTRAL_GLOW, 'righttrigger': NEUTRAL_GLOW,
                 'leftshoulder': ACTION_COLORS['grab'], 'rightshoulder': ACTION_COLORS['grab']}
# The face buttons' path from the line's corner round the diamond to each one
# (indices into PadArt.frame: right, bottom, left, top, right again).
FACE_ROUTES = {'b': (), 'a': (0, 1), 'y': (4, 3), 'x': (4, 3, 2)}
# What lights a callout's line part of the way: the triggers pulled, the sticks pushed out.
REACHES = ('lefttrigger', 'righttrigger', 'leftstick', 'rightstick')
STICK_DIRECTIONS = frozenset(('stickleft', 'stickright', 'stickup', 'stickdown'))
# The controls the drawing lights while pressed (the triggers fill instead).
LIT_CONTROLS = frozenset(('a', 'b', 'x', 'y', 'back', 'start', 'guide', 'misc1', 'touchpad', 'leftstick',
                          'rightstick', 'leftshoulder', 'rightshoulder', *DPAD_ACTIONS))
LEGEND = (('Move', ('left', 'right')), ('Up / Jump', ('up',)), ('Down / Crouch', ('down',)),
          ('Grab / Step', ('grab',)), ('Sword / Strike', ('sword',)), ('Time left', ('time',)),
          ('Pause', ('pause',)), ('Game menu', ('menu',)),
          ('Jump Left', ('jump_left',)), ('Jump Right', ('jump_right',)),
          ('Down Left', ('down_left',)), ('Down Right', ('down_right',)),
          ('Jump Forward', ('jump_forward',)))

# 3x5 pixel letters for keycaps and small button labels (NFNT is too tall).
MINI = {
    'A': '.#.|#.#|###|#.#|#.#', 'B': '##.|#.#|##.|#.#|##.', 'C': '.##|#..|#..|#..|.##',
    'D': '##.|#.#|#.#|#.#|##.', 'E': '###|#..|##.|#..|###', 'F': '###|#..|##.|#..|#..',
    'G': '.##|#..|#.#|#.#|.##', 'H': '#.#|#.#|###|#.#|#.#', 'I': '###|.#.|.#.|.#.|###',
    'J': '..#|..#|..#|#.#|.#.', 'K': '#.#|#.#|##.|#.#|#.#', 'L': '#..|#..|#..|#..|###',
    'M': '#.#|###|###|#.#|#.#', 'N': '#..#|##.#|#.##|#..#|#..#',
    'O': '.#.|#.#|#.#|#.#|.#.', 'P': '##.|#.#|##.|#..|#..', 'Q': '.#.|#.#|#.#|##.|.##',
    'R': '##.|#.#|##.|#.#|#.#', 'S': '.##|#..|.#.|..#|##.', 'T': '###|.#.|.#.|.#.|.#.',
    'U': '#.#|#.#|#.#|#.#|###', 'V': '#.#|#.#|#.#|#.#|.#.', 'W': '#.#|#.#|#.#|###|#.#',
    'X': '#.#|#.#|.#.|#.#|#.#', 'Y': '#.#|#.#|.#.|.#.|.#.', 'Z': '###|..#|.#.|#..|###',
    '0': '###|#.#|#.#|#.#|###', '1': '.#.|##.|.#.|.#.|###', '2': '##.|..#|.#.|#..|###',
    '3': '##.|..#|.#.|..#|##.', '4': '#.#|#.#|###|..#|..#', '5': '###|#..|##.|..#|##.',
    '6': '.##|#..|###|#.#|###', '7': '###|..#|.#.|.#.|.#.', '8': '###|#.#|###|#.#|###',
    '9': '###|#.#|###|..#|##.', '-': '...|...|###|...|...', '=': '...|###|...|###|...',
    '[': '##|#.|#.|#.|##', ']': '##|.#|.#|.#|##', '\\': '#..|#..|.#.|..#|..#',
    ';': '..|.#|..|.#|#.', "'": '#|#|.|.|.', ',': '..|..|..|.#|#.', '.': '.|.|.|.|#',
    '/': '..#|..#|.#.|#..|#..', '`': '#.|.#|..|..|..', '+': '...|.#.|###|.#.|...',
    '*': '...|#.#|.#.|#.#|...',
    ' ': '..|..|..|..|..',
}


def mini_width(text):
    widths = [len(MINI[char].split('|')[0]) for char in text.upper() if char in MINI]
    return sum(widths) + len(widths) - 1


def mini_text(draw, x, y, text, fill, align='left'):
    glyphs = [MINI[char] for char in text.upper() if char in MINI]
    width = sum(len(shape.split('|')[0]) + 1 for shape in glyphs) - 1
    if align == 'center':
        x -= width // 2
    elif align == 'right':
        x -= width
    for shape in glyphs:
        rows = shape.split('|')
        for row, line in enumerate(rows):
            for column, cell in enumerate(line):
                if cell == '#':
                    draw.point((x + column, y + row), fill=fill)
        x += len(rows[0]) + 1
    return width


# -- keyboard drawing ---------------------------------------------------
def _letters(text):
    return [(char, char.upper(), 1) for char in text]


KEYBOARD_ROWS = (
    [('Escape', 'ESC', 1), (None, '', 1)] + [(f'F{n}', f'F{n}', 1) for n in range(1, 5)]
    + [(None, '', .5)] + [(f'F{n}', f'F{n}', 1) for n in range(5, 9)] + [(None, '', .5)]
    + [(f'F{n}', f'F{n}', 1) for n in range(9, 13)],
    [('grave', '`', 1)] + _letters('1234567890') + [('minus', '-', 1), ('equal', '=', 1),
                                                    ('BackSpace', 'BACK', 2)],
    [('Tab', 'TAB', 1.5)] + _letters('qwertyuiop') + [('bracketleft', '[', 1),
                                                     ('bracketright', ']', 1), ('backslash', '\\', 1.5)],
    [('Caps_Lock', 'CAPS', 1.75)] + _letters('asdfghjkl') + [('semicolon', ';', 1),
                                                            ('apostrophe', "'", 1), ('Return', 'ENTER', 2.25)],
    [('Shift', 'SHIFT', 2.25)] + _letters('zxcvbnm') + [('comma', ',', 1), ('period', '.', 1),
                                                       ('slash', '/', 1), ('Shift', 'SHIFT', 2.75)],
    [('Control', 'CTRL', 1.25), ('Win_L', 'WIN', 1.25), ('Alt_L', 'ALT', 1.25), ('space', '', 6.25),
     ('Alt_R', 'ALT', 1.25), ('Win_R', 'WIN', 1.25), ('App', 'MENU', 1.25), ('Control', 'CTRL', 1.25)],
)
# '|' starts a second line of legend.
NAV_ROWS = ((('Print', 'PRT|SCR'), ('Scroll_Lock', 'SCR|LCK'), ('Pause', 'PAU|BRK')),
            (('Insert', 'INS'), ('Home', 'HOME'), ('Prior', 'PG|UP')),
            (('Delete', 'DEL'), ('End', 'END'), ('Next', 'PG|DN')), (),
            ((None, ''), ('Up', '^'), (None, '')), (('Left', '<'), ('Down', 'v'), ('Right', '>')))
# The numeric keypad: (token, label, column, row, width, height) in keys.
KEYPAD = (('Num_Lock', 'NUM', 0, 1, 1, 1), ('KP_Divide', '/', 1, 1, 1, 1),
          ('KP_Multiply', '*', 2, 1, 1, 1), ('KP_Subtract', '-', 3, 1, 1, 1),
          ('KP_7', '7', 0, 2, 1, 1), ('KP_8', '8', 1, 2, 1, 1), ('KP_9', '9', 2, 2, 1, 1),
          ('KP_Add', '+', 3, 2, 1, 2), ('KP_4', '4', 0, 3, 1, 1), ('KP_5', '5', 1, 3, 1, 1),
          ('KP_6', '6', 2, 3, 1, 1), ('KP_1', '1', 0, 4, 1, 1), ('KP_2', '2', 1, 4, 1, 1),
          ('KP_3', '3', 2, 4, 1, 1), ('KP_Enter', 'ENT', 3, 4, 1, 2), ('KP_0', '0', 0, 5, 2, 1),
          ('KP_Decimal', '.', 2, 5, 1, 1))
NAV_X, KEYPAD_X = 15.25, 18.5  # where the two right-hand blocks start, in keys
# Light keys, as on the office keyboards of the 1990s; the rest are darker.
LIGHT_KEYS = frozenset([*'abcdefghijklmnopqrstuvwxyz0123456789', 'grave', 'minus', 'equal',
                        'bracketleft', 'bracketright', 'backslash', 'semicolon', 'apostrophe',
                        'comma', 'period', 'slash', 'space', 'KP_Decimal',
                        *(f'F{n}' for n in range(1, 13)), *(f'KP_{n}' for n in range(10))])
# Keys that sit where a US key is drawn on common European layouts.
POSITION_ALIASES = {'ccedilla': 'semicolon', 'ntilde': 'semicolon', 'odiaeresis': 'semicolon',
                    'masculine': 'grave'}
# Fit the split alternatives at native size. The bitmap font has blank
# glyphs for the grave accent and underscore.
SLOT_KEY_NAMES = {'BackSpace': 'Bksp', 'Prior': 'Pg Up', 'Next': 'Pg Dn', 'KP_Enter': 'Num Ent',
                  'KP_Add': 'Num add', 'bracketleft': 'L Brack', 'bracketright': 'R Brack',
                  'backslash': 'Bkslash', 'less': 'Less', 'grave': 'Grave', 'quoteleft': 'Grave',
                  'underscore': 'Low line'}


# Keys sit a pixel apart, as on the old office keyboards; the function keys
# stand a little apart from the rest.
KEY_HEIGHT, KEY_PITCH, FUNCTION_GAP = 16, 17, 5


def keyboard_keys(origin, unit):
    """(token, label, rect) for every drawn key."""
    left, top = origin

    def rect(x, row, width=1, height=1):
        y = top + row * KEY_PITCH + (FUNCTION_GAP if row else 0)
        return (left + round(x * unit), y,
                left + round((x + width) * unit) - 2, y + (height - 1) * KEY_PITCH + KEY_HEIGHT - 1)

    keys = []
    for row, entries in enumerate(KEYBOARD_ROWS):
        units = 0.0
        for token, label, width in entries:
            if token is not None:
                keys.append((token, label, rect(units, row, width)))
            units += width
        for column, (token, label) in enumerate(NAV_ROWS[row]):
            if token is not None:
                keys.append((token, label, rect(NAV_X + column, row)))
    for token, label, column, row, width, height in KEYPAD:
        keys.append((token, label, rect(KEYPAD_X + column, row, width, height)))
    return keys


def led_rect(origin, unit):
    """Where the lock lights sit: above the keypad."""
    left, top = origin
    return (left + round(KEYPAD_X * unit), top, left + round((KEYPAD_X + 4) * unit) - 2,
            top + KEY_HEIGHT - 1)


def draw_arrow(draw, cx, cy, direction, fill):
    points = {'^': ((cx, cy - 2), (cx - 3, cy + 1), (cx + 3, cy + 1)),
              'v': ((cx, cy + 2), (cx - 3, cy - 1), (cx + 3, cy - 1)),
              '<': ((cx - 2, cy), (cx + 1, cy - 3), (cx + 1, cy + 3)),
              '>': ((cx + 2, cy), (cx - 1, cy - 3), (cx - 1, cy + 3))}[direction]
    draw.polygon(points, fill=fill)


def draw_keycap(image, rect, token, label, color=None, sunk=0):
    left, top, right, bottom = rect
    dark = token not in LIGHT_KEYS
    image.alpha_composite(keycap(right - left + 1, bottom - top + 1, color, dark, sunk), (left, top))
    draw = ImageDraw.Draw(image)
    ink = legend_ink(color, dark)
    top += sunk   # the legend goes down with the key
    bottom += sunk
    centre = ((left + right) // 2, (top + bottom - 4) // 2)
    if label in ('^', 'v', '<', '>'):
        draw_arrow(draw, *centre, label, ink)
    elif label == 'WIN':
        windows_flag(image, centre, ink, key_top(color, dark))
    else:
        # Legends sit at the top left, as printed on those keyboards; one
        # too wide for that margin is centred instead.
        lines = label.split('|') if label else []
        for line, text in enumerate(lines):
            inset = 3 if mini_width(text) + 3 <= right - left - 1 else 1
            mini_text(draw, left + inset, top + (1 if len(lines) > 1 else 2) + 6 * line, text, ink)


# The case's border round the keys: left, top, right and a deeper bottom.
KEYBOARD_MARGIN = (9, 9, 9, 12)


def keyboard_bounds(origin, unit):
    rects = [rect for _token, _label, rect in keyboard_keys(origin, unit)]
    left, top, right, bottom = KEYBOARD_MARGIN
    return (min(rect[0] for rect in rects) - left, min(rect[1] for rect in rects) - top,
            max(rect[2] for rect in rects) + right, max(rect[3] for rect in rects) + bottom)


# The lock lights and the Windows virtual keys whose toggle they show.
LOCK_KEYS = (('NUM', 0x90), ('CAPS', 0x14), ('SCRL', 0x91))


def lock_lights():
    """The lock lights the real keyboard shows now, or None where they
    cannot be read (then the drawing keeps Num Lock alone lit)."""
    try:
        if sys.platform == 'linux':
            from pop2 import x11_desktop
            return x11_desktop.lock_lights()
        if sys.platform == 'darwin':
            from pop2 import mac_desktop
            return mac_desktop.lock_lights()
        if sys.platform != 'win32':
            return None
        import ctypes

        state = ctypes.windll.user32.GetKeyState
        return frozenset(name for name, code in LOCK_KEYS if state(code) & 1)
    except (AttributeError, OSError):
        return None


# The two Shift and Ctrl keys are told apart while held (their tokens are shared).
SIDED_KEYS = ('Shift', 'Control')


@functools.lru_cache(maxsize=4)
def keyboard_ids(origin, unit):
    """{key id: (token, label, rect)} of every drawn key; the left Shift and Ctrl are
    'Shift_L' and 'Control_L', the right ones '_R', as their keysyms."""
    ids, seen = {}, {}
    for token, label, rect in keyboard_keys(origin, unit):
        key = token
        if token in SIDED_KEYS:
            key = token + ('_R' if seen.get(token) else '_L')
            seen[token] = True
        ids[key] = token, label, rect
    return ids


# Shifted symbols of a US layout, for the key they are typed on.
SHIFTED = {'exclam': '1', 'at': '2', 'numbersign': '3', 'dollar': '4', 'percent': '5', 'asciicircum': '6',
           'ampersand': '7', 'asterisk': '8', 'parenleft': '9', 'parenright': '0', 'underscore': 'minus',
           'plus': 'equal', 'braceleft': 'bracketleft', 'braceright': 'bracketright', 'bar': 'backslash',
           'colon': 'semicolon', 'quotedbl': 'apostrophe', 'less': 'comma', 'greater': 'period',
           'question': 'slash', 'asciitilde': 'grave'}
DRAWN_IDS = frozenset(keyboard_ids((0, 0), 18))


def held_key(keysym, keycode=None):
    """The drawn key (keyboard_ids) a real key held down is, or None: by the symbol it
    types (Shift's too, and a layout's own on a US key, POSITION_ALIASES); on Windows a
    letter or digit not drawn by its symbol is found by its virtual key code."""
    if keysym in ('Shift_L', 'Shift_R', 'Control_L', 'Control_R'):
        return keysym
    token = key_token(keysym)
    token = SHIFTED.get(token, POSITION_ALIASES.get(token, token))
    if token not in DRAWN_IDS and sys.platform == 'win32' and isinstance(keycode, int) and (
            0x30 <= keycode <= 0x39 or 0x41 <= keycode <= 0x5A):
        token = chr(keycode).lower()
    return token if token in DRAWN_IDS else None


def held_color(color):
    """A held key's colour: its action's, brighter; a key that does nothing the menus' gold."""
    return NEUTRAL_GLOW if color is None else tone(color, 1, 50)


def draw_keyboard(image, origin, unit, token_colors, lit=('NUM',)):
    left, top, _right, _bottom = keyboard_bounds(origin, unit)
    colors = tuple(sorted(token_colors.items()))
    image.alpha_composite(keyboard_picture(origin, unit, colors, frozenset(lit)), (left, top))


@functools.lru_cache(maxsize=8)
def keyboard_picture(origin, unit, token_colors, lit):
    """The whole keyboard on its own, its case with the keys and the lights on it. Laid over a
    page at once, it looks as the case and each key laid there in turn: the keys are opaque
    but for their corners, which show the case. Drawn key by key, it took most of the
    controls page's time, for each option the pointer reached."""
    left, top, right, bottom = keyboard_bounds(origin, unit)
    keys = keyboard_keys(origin, unit)
    holes = tuple((x0 - left, y0 - top, x1 - left, y1 - top) for _token, _label, (x0, y0, x1, y1) in keys)
    picture = keyboard_case(right - left + 1, bottom - top + 1, holes).copy()
    colors = dict(token_colors)
    for (token, label, _rect), hole in zip(keys, holes):
        draw_keycap(picture, hole, token, label, colors.get(token))
    lights = led_rect(origin, unit)
    draw_leds(picture, (lights[0] - left, lights[1] - top, lights[2] - left, lights[3] - top), lit)
    return picture


# -- controller drawing -------------------------------------------------
SHORT_LABELS = {'left': 'Move', 'right': 'Move', 'up': 'Jump up', 'down': 'Crouch', 'grab': 'Grab',
                'jump_forward': 'Jump', 'jump_left': 'Jump L', 'jump_right': 'Jump R',
                'sword': 'Sword', 'time': 'Time left', 'pause': 'Pause', 'menu': 'Menu'}
LINE = (132, 130, 128)  # over the panel; over a light shell the finish's ink
BRACKET_TICK = 6   # how far a bracket reaches past its first and last rows
# Where each side's brackets stand, from the pad's left edge, and how wide
# a label may be beside its icon.
BRACKET_X = {'left': -6, 'right': PAD_WIDTH + 5}
LABEL_WIDTH = 82


def line_pixels(points):
    """Every pixel of a polyline, in order (one per step, no doubles)."""
    pixels = []
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        x0, y0, x1, y1 = round(x0), round(y0), round(x1), round(y1)
        steps = max(abs(x1 - x0), abs(y1 - y0), 1)
        for step in range(steps + 1):
            pixel = (round(x0 + (x1 - x0) * step / steps), round(y0 + (y1 - y0) * step / steps))
            if not pixels or pixels[-1] != pixel:
                pixels.append(pixel)
    return pixels


def draw_callout(image, points, art, origin, lit=None):
    """A one-pixel leader line, dark where it crosses a light shell; given
    `lit`, in that colour over the panel (its button is held)."""
    pixels = image.load()
    width, height = image.size
    over_panel = (*LINE, 255)
    lit = None if lit is None else (*lit, 255)
    for x, y, colour in callout_pixels(tuple(points), art, origin):
        if 0 <= x < width and 0 <= y < height:
            pixels[x, y] = lit if lit is not None and colour == over_panel else colour


_callouts = {}


def callout_pixels(points, art, origin):
    """The pixels of a leader line and the colour of each, which the pad under it decides:
    worked out pixel by pixel, they took most of the controller page's drawing."""
    key = points, id(art), origin
    kept = _callouts.get(key)
    if kept is None or kept[0] is not art:
        pad = art.image
        line = []
        for x, y in line_pixels(points):
            px, py = x - origin[0], y - origin[1]
            over = (0 <= px < pad.width and 0 <= py < pad.height) and pad.getpixel((px, py))
            light = over and over[3] and sum(over[:3]) > 330
            line.append((x, y, (*(INK if light else LINE), 255)))
        if len(_callouts) > 64:
            _callouts.clear()
        kept = _callouts[key] = art, tuple(line)
    return kept[1]


def label_glow(color):
    """A held button's label and its way to the button over the panel: its colour, lighter,
    to read on the dark panel."""
    return tuple(round(channel + (255 - channel) * .3) for channel in color)


def shell_glow(color):
    """A held button's way where it crosses the light shell: its colour deep and strong (as
    saturated as 0.9, at 0.62 of full value), so it reads on the ivory as plainly as the
    dark line it replaces. A darker shade of the colour alone (0.55 of it) was so muddy it
    passed for that dark line."""
    hue, saturation, _value = colorsys.rgb_to_hsv(*(channel / 255 for channel in color))
    return tuple(round(channel * 255) for channel in colorsys.hsv_to_rgb(hue, max(saturation, .9), .62))


SHARES = 64   # a label lights in sixty-fourths, as its line does


def mixed(rest, lit, share):
    """A colour ``share`` sixty-fourths of the way from ``rest`` to ``lit``."""
    return tuple(round(a + (b - a) * share / SHARES) for a, b in zip(rest, lit))


@functools.lru_cache(maxsize=1024)
def faded_icon(token, style, color, share, parts=None):
    """A callout icon lit ``share`` sixty-fourths of the way (a trigger part pulled, a stick
    part pushed): the lit picture (only its ``parts``, as button_icon) laid over the one at
    rest at that opacity."""
    rest = button_icon(token, style)
    if rest is None or share <= 0:
        return rest
    lit = button_icon(token, style, color, parts)
    return lit if share >= SHARES else Image.blend(rest, lit, share / SHARES)


# Every way the D-pad's arms can be held together.
DPAD_HOLDS = tuple(frozenset(arm for bit, arm in enumerate(DPAD_ARMS) if mask >> bit & 1) for mask in range(1, 16))
MOVE_HOLDS = (frozenset(), *(frozenset((side,)) for side in MOVE_SIDES))


class PadFollower:
    """The sticks' and triggers' positions in whole pixels of the drawing.

    A value moves the drawing only once it is past the middle between two
    pixels by SLACK more, so a stick held still never flickers between two;
    a small dead zone round the centre keeps a stick at rest upright.
    """

    DEADZONE = 0.12
    SLACK = 0.2
    TRIGGER_FLOOR = 0.04

    REACH_STEPS = SHARES   # a line lights in sixty-fourths of its length

    def __init__(self):
        self.leans = [(0, 0), (0, 0)]
        self.rows = [0, 0]
        self.reaches = {}

    @classmethod
    def step(cls, previous, target):
        return previous if abs(target - previous) < 0.5 + cls.SLACK else round(target)

    def lean(self, index, x, y):
        magnitude = math.hypot(x, y)
        if magnitude < self.DEADZONE:
            x = y = 0.0
        else:
            scale = min(1.0, (magnitude - self.DEADZONE) / (1 - self.DEADZONE)) * STICK_TRAVEL / magnitude
            x, y = x * scale, y * scale
        lean = [self.step(previous, target) for previous, target in zip(self.leans[index], (x, y))]
        # Within the well: a full lean on the diagonal is three pixels each way.
        while lean[0] ** 2 + lean[1] ** 2 > (STICK_TRAVEL + .3) ** 2:
            far = 0 if abs(lean[0]) >= abs(lean[1]) else 1
            lean[far] -= 1 if lean[far] > 0 else -1
        self.leans[index] = tuple(lean)
        return self.leans[index]

    def fill(self, index, value, rows):
        target = 0.0 if value < self.TRIGGER_FLOOR else min(1.0, value) * rows
        self.rows[index] = min(rows, self.step(self.rows[index], target))
        return self.rows[index]

    def reach(self, name, value):
        """How far along its callout line a trigger or stick has lit it (0 to 1): as far
        as the trigger is pulled, or the stick pushed out past its dead zone."""
        if name.endswith('stick'):
            value = max(0.0, (value - self.DEADZONE) / (1 - self.DEADZONE))
        elif value < self.TRIGGER_FLOOR:
            value = 0.0
        steps = self.REACH_STEPS
        reached = self.step(self.reaches.get(name, 0), min(1.0, value) * steps)
        self.reaches[name] = reached
        return reached / steps


def strongest(pads, axis):
    """An axis as the pads hold it: the one pushed furthest, when several are connected."""
    return max((pad.axes.get(axis, 0.0) for pad in pads), key=abs, default=0.0)


def hashable(entry):
    name, side, line_y, points, rows = entry
    return name, side, line_y, tuple(points), tuple(tuple(row) for row in rows)


@functools.lru_cache(maxsize=128)
def row_lead(style, origin, entry, row):
    """The line a callout row's button is reached by: its group's, or for a bumper listed
    below its trigger a level line of its own from the bracket at its row, stopping short of
    the bumper (when the bumper is the first control that line meets)."""
    _name, side, line_y, points, _rows = entry
    button, _label, _action, y = row
    if button not in ('leftshoulder', 'rightshoulder') or y == line_y:
        return points
    art = pad_art(style)
    x0, y0 = origin
    row_y = y - y0
    bumpers = pad_shell(style).bumpers
    if not 0 <= row_y < bumpers.shape[0]:
        return points
    start, middle = (BRACKET_X[side], row_y), (PAD_WIDTH // 2, row_y)
    end = stop_short(start, middle, art.controls)
    inward = 1 if side == 'left' else -1
    met = end[0] + (LINE_GAP + 1) * inward   # the first control pixel on the way
    if end == middle or not bumpers[row_y, met]:
        return points
    return (x0 + start[0], y), (x0 + end[0], y)


@functools.lru_cache(maxsize=128)
def row_path(style, origin, entry, row):
    """The pixels from a callout row's button to its place on the bracket, in that order, each
    with its unlit colour: round the face buttons' diamond to the button (FACE_ROUTES), the
    row's line, the bracket from where that line meets it to the row, then the bracket's
    tick round the row, as long as a lone row's whole bracket (BRACKET_TICK each way, nearest
    first, both ways at once)."""
    art = pad_art(style)
    x0, y0 = origin
    button, _label, _action, y = row
    lead = row_lead(style, origin, entry, row)
    path = []
    route = FACE_ROUTES.get(button) if entry[0] == 'face' else None
    if route:
        corners = tuple((x0 + art.frame[index][0], y0 + art.frame[index][1]) for index in route)
        path += reversed(callout_pixels(corners, art, origin))
    path += reversed(callout_pixels(tuple(lead), art, origin))
    bracket, start = lead[0]
    step = 1 if y >= start else -1
    run = range(start + step, y + step, step)
    path += [(bracket, row_y, (*LINE, 255)) for row_y in run]
    reached = {start, *run}
    tick = sorted((row_y for row_y in range(y - BRACKET_TICK, y + BRACKET_TICK + 1) if row_y not in reached),
                  key=lambda row_y: (abs(row_y - y), row_y < y))
    path += [(bracket, row_y, (*LINE, 255)) for row_y in tick]
    return tuple(path)


class ControlsPage:
    PANEL = centered_panel(470, 350)
    TABS = ((150, 38, 252, 60), (260, 38, 362, 60))
    # Wide enough for "Change buttons..." at its own width: a squeezed label loses columns.
    BUTTONS = ((74, 318, 250, 344), (262, 318, 438, 344))
    # Its label is centred under the status line; the check box stands to the left of it.
    TOGGLE = (169, 296, 325, 313)
    RESTORE = (64, 293, 302, 312)
    CANCEL = (310, 293, 448, 312)
    KEY_SLOTS = ((202, 290), (298, 458))
    KEY_ALTERNATIVES = ((298, 376), (380, 458))
    FIXED_KEY_HINT = 'Fixed key. Use Other keys'
    KEY_ROWS = 10
    KEY_LIST = (34, 57, 478, 284)
    KEY_TRACK = (468, 70, 472, 270)
    PAD_SLOTS = ((232, 344), (352, 464))
    KEYBOARD_ORIGIN = (54, 83)   # the free height is shared: tabs, keyboard, legend, buttons
    KEYBOARD_UNIT = 18
    LEGEND_X = (103, 291)
    LEGEND_TOP = 210
    LEGEND_BOTTOM = BUTTONS[0][1] - 10
    PAD_ORIGIN = (256 - PAD_WIDTH // 2, 89)

    def __init__(self, keyboard, controller, pads=(), controller_enabled=True,
                 controller_available=True, return_to_menu=True):
        self.keyboard = keyboard
        self.controller = controller
        self.pads = tuple(pads)
        self.controller_enabled = controller_enabled
        self.controller_available = controller_available
        self.return_to_menu = return_to_menu
        self.device = 'keyboard'
        self.view = 'overview'
        self._focus = 0
        self.scroll = 0  # destination in rows, independent of the current frame
        self.scroll_position = 0.0  # native pixels
        self.scroll_velocity = 0.0
        self.edge_target = 0
        self.scroll_grab = None
        self.key_strip = None
        self.listening = None
        self.message = ''
        self.message_error = False
        self.history = {kind: deque(maxlen=32) for kind in ('keyboard', 'controller')}
        self.input_device = 'keyboard'
        self.locks = frozenset(('NUM',))
        # The pads as they are held now, drawn on the controller overview.
        self.pad_view = REST
        self.pad_held = frozenset()
        self.pad_reach = dict.fromkeys(REACHES, 0.0)
        self.follower = PadFollower()
        # The keys held on the real keyboard (keyboard_ids), drawn lit on the keyboard tab.
        self.keys_held = frozenset()
        self.keys_drawn = frozenset()

    @property
    def keys_shown(self):
        """The keyboard overview, whose drawing follows the real keyboard."""
        return self.view == 'overview' and self.device == 'keyboard'

    def follow_keys(self, held):
        """Draw the keyboard as it is held now: ``held`` the drawn keys (held_key) held down;
        True when the drawing shown changed."""
        held = frozenset(held)
        changed = held != self.keys_held
        self.keys_held = held
        return changed and self.keys_shown

    def refresh_locks(self, read=None):
        """Follow the real keyboard's lock lights; True if they changed."""
        locks = (read or lock_lights)()
        if locks is None or locks == self.locks:
            return False
        self.locks = locks
        return True

    # -- the pad held now -------------------------------------------------
    @property
    def pad_shown(self):
        """The controller overview, whose drawing follows the real pad."""
        return self.view == 'overview' and self.device == 'controller'

    def control_color(self, control):
        """The colour a control lights in: that of what it does in the game (the D-pad
        Move's, the shoulders their pair's, the DualSense's face buttons their symbols')."""
        if control == 'guide':
            return GUIDE_GLOW
        if self.style == 'playstation' and control in PS_COLORS:
            return PS_COLORS[control]
        if control in DPAD_ACTIONS or control in ('move', 'dpad'):
            return ACTION_COLORS['left']
        if control in SHOULDER_GLOW:
            return SHOULDER_GLOW[control]
        action = self.controller.action_for(control)
        return ACTION_COLORS[action] if action is not None else NEUTRAL_GLOW

    def follow_pads(self, pads, held):
        """Draw the pads as they are held now: their buttons ``held`` (PadReader's inputs, the
        sticks' directions too) and their sticks and triggers; True when the drawing changed."""
        pads = tuple(pads)
        follower = self.follower
        sticks = tuple(follower.lean(index, strongest(pads, side + 'x'), strongest(pads, side + 'y'))
                       for index, side in enumerate(('left', 'right')))
        rows = trigger_rows(self.style)
        filled = (follower.fill(index, max(0.0, strongest(pads, name)), rows[index])
                  for index, name in enumerate(('lefttrigger', 'righttrigger')))
        triggers = tuple((count, self.control_color(name) if count else None)
                         for count, name in zip(filled, ('lefttrigger', 'righttrigger')))
        held = frozenset(held)
        lit = tuple(sorted((control, self.control_color(control)) for control in held & LIT_CONTROLS))
        view = PadView(lit, sticks, triggers)
        reach = {name: follower.reach(name, value) for name, value in (
            ('lefttrigger', max(0.0, strongest(pads, 'lefttrigger'))),
            ('righttrigger', max(0.0, strongest(pads, 'righttrigger'))),
            ('leftstick', math.hypot(strongest(pads, 'leftx'), strongest(pads, 'lefty'))),
            ('rightstick', math.hypot(strongest(pads, 'rightx'), strongest(pads, 'righty'))))}
        changed = view != self.pad_view or held != self.pad_held or reach != self.pad_reach
        self.pad_view, self.pad_held, self.pad_reach = view, held, reach
        return changed and self.pad_shown

    def reached(self, button):
        """How far along a callout row's path its button lights it, from the button (0 to 1):
        a trigger as far as it is pulled, the stick's movement as far as it is pushed out (its
        click and the right stick's, pushed or clicked), any other button whole while held."""
        held, reach = self.pad_held, self.pad_reach
        if button == 'move':
            return reach.get('leftstick', 0.0)
        if button in ('lefttrigger', 'righttrigger'):
            return reach.get(button, 0.0)
        if button == 'rightstick':
            return 1.0 if button in held else reach.get('rightstick', 0.0)
        return 1.0 if self.active(button) else 0.0

    def pad_warmup(self, font=None):
        """Prepare, a picture at a time (yielding after each), what drawing the pad as held
        may need: each control at rest and lit in its colour, the lit callout icons and (given
        the page's font) their labels. Made
        at the first press instead, the first lean of a stick took some 30 ms."""
        style = self.style
        for name, pressed_only in part_order(style):
            if not pressed_only:
                part_sprite(style, name)
                yield
            if name not in ('leftstick', 'rightstick', 'dpad'):
                color = self.control_color({'leftcap': 'leftstick', 'rightcap': 'rightstick'}.get(name, name))
                part_sprite(style, name, color)
                yield
        for name in SHOULDERS:
            part_sprite(style, name, self.control_color(name))
            if name.endswith('trigger'):
                trigger_depth(style, name)
            yield
        for entry in self.callouts():
            for row in entry[4]:
                button, label, _action, _y = row
                color = self.control_color(button)
                for parts in {'dpad': DPAD_HOLDS, 'move': MOVE_HOLDS}.get(button, (None,)):
                    faded_icon(button, style, color, SHARES, parts)
                    yield
                self.row_path(entry, row)
                if font is not None:
                    label_text(font, label, label_glow(color))
                    label_text(font, 'H', label_glow(color))
                yield

    def icon_parts(self, button):
        """What a callout row's icon lights of itself (button_icon's parts): the D-pad its
        arms held, Move its stick and the arrow on the side the stick leans to; others all."""
        if button == 'dpad':
            return frozenset(arm for arm in DPAD_ARMS if arm in self.pad_held)
        if button == 'move':
            lean = self.pad_view.sticks[0][0]
            return frozenset(() if lean == 0 else ('left' if lean < 0 else 'right',))
        return None

    def active(self, button):
        """Whether a callout row's button is held now."""
        held = self.pad_held
        if button == 'move':
            return bool(held & STICK_DIRECTIONS)
        if button == 'dpad':
            return bool(held & DPAD_ACTIONS.keys())
        return button in held

    # -- model ----------------------------------------------------------
    @property
    def bindings(self):
        return self.keyboard if self.device == 'keyboard' else self.controller

    @property
    def style(self):
        return self.pads[0].style if self.pads else 'xbox'

    def controls(self):
        """Focusable controls of the current view, in Tab order."""
        if self.view == 'overview':
            return ['tab_keyboard', 'tab_controller'] + (
                ['toggle'] if self.device == 'controller' else []) + ['change', 'back']
        return [('slot', action, slot) for action in self.bindings.actions
                for slot in range(self.bindings.slot_count)] + ['defaults', 'back']

    @property
    def key_list_shown(self):
        return self.view == 'remap' and self.device == 'keyboard'

    @property
    def focus(self):
        return self._focus

    @focus.setter
    def focus(self, index):
        # Tab, the D-pad and undo all use the same full list, including
        # empty alternate slots. The two fixed buttons never move the list.
        self._focus = index
        if not self.key_list_shown:
            self.scroll = 0
            self.scroll_position = self.scroll_velocity = 0.0
            self.edge_target = 0
            self.scroll_grab = None
            return
        row = index // self.keyboard.slot_count
        if row < len(self.keyboard.actions):
            target = max(row - self.KEY_ROWS + 1, min(self.scroll, row))
            if target != self.scroll:
                self.edge_target = 0
            self.scroll = target

    @property
    def focused(self):
        controls = self.controls()
        return controls[min(self.focus, len(controls) - 1)]

    def name(self, token):
        return key_name(token) if self.device == 'keyboard' else pad_name(token, self.style)

    def action_label(self, action):
        if self.device == 'keyboard' and action == 'grab':
            return 'Grab / Step'
        return ACTION_BY_NAME[action].label

    def switch_device(self, device):
        if device == self.device:
            return 'changed'
        self.device = device
        self.listening = None
        self.message = ''
        controls = self.controls()
        if self.view == 'overview':
            self.focus = controls.index('tab_' + device)
        else:
            self.focus = min(self.focus, len(controls) - 1)
        return 'changed'

    def say(self, message, error=False):
        self.message, self.message_error = message, error

    def saved(self, before, message=''):
        # A swap or a full reset is a single edit. Keep the live Bindings
        # object shared with the window when undoing it.
        if before != self.bindings.slots:
            self.history[self.device].append((before, self.focus))
        self.say(message)
        return 'controls_saved'

    def undo(self):
        history = self.history[self.device]
        if not history:
            self.say('Nothing to undo')
            return 'changed'
        self.bindings.slots, self.focus = history.pop()
        self.say('Change undone')
        return 'controls_saved'

    def restore_slot(self):
        if self.listening is not None:
            action, slot = self.listening
            self.listening = None
        elif isinstance(self.focused, tuple):
            _, action, slot = self.focused
        else:
            return 'changed'
        before = self.bindings.to_saved()
        if not self.bindings.restore(action, slot):
            return self.activate()  # Explain a locked slot.
        return self.assignment_saved(before, action, 'Default restored')

    # -- input ----------------------------------------------------------
    def activate(self):
        self.scroll_grab = None
        self.edge_target = 0
        control = self.focused
        if control in ('tab_keyboard', 'tab_controller'):
            return self.switch_device(control[4:])
        if control == 'toggle':
            self.controller_enabled = not self.controller_enabled
            return 'controller_toggle'
        if control == 'change':
            self.view = 'remap'
            self.focus = 0
            self.message = ''
            return 'changed'
        if control == 'back':
            return self.back()
        if control == 'defaults':
            before = self.bindings.to_saved()
            restored = type(self.bindings).defaults(self.bindings.kind)
            self.bindings.slots = restored.slots
            return self.saved(before, 'Default keys restored' if self.device == 'keyboard'
                              else 'Default buttons restored')
        _kind, action, slot = control
        if self.bindings.slot_locked(action, slot):
            if self.device == 'keyboard':
                self.say(self.FIXED_KEY_HINT)
            else:
                self.say(f'{self.name(self.bindings.locked[action])} always opens this menu')
            return 'changed'
        self.listening = (action, slot)
        self.message = ''
        return 'changed'

    def back(self):
        self.listening = None
        if self.view == 'remap':
            self.view = 'overview'
            self.message = ''
            self.focus = self.controls().index('change')
            return 'changed'
        return 'controls_back'

    def key(self, key, backwards=False, char='', control=False):
        if self.view == 'remap' and control and key.lower() == 'z':
            return self.undo()
        if key == 'Escape':
            return self.back()
        if key in ('Prior', 'Next'):
            return self.switch_device('keyboard' if key == 'Prior' else 'controller')
        if key == 'Tab':
            self.message = ''
            self.focus = (self.focus + (-1 if backwards else 1)) % len(self.controls())
            return 'changed'
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate()
        if self.view == 'overview':
            return self.overview_key(key)
        return self.remap_key(key)

    def overview_key(self, key):
        controls = self.controls()
        control = self.focused
        if key in ('Left', 'Right') and control in ('tab_keyboard', 'tab_controller'):
            return self.switch_device('keyboard' if key == 'Left' else 'controller')
        if key in ('Left', 'Right') and control in ('change', 'back'):
            self.focus = controls.index('change' if key == 'Left' else 'back')
        elif key in ('Up', 'Down'):
            rows = [['tab_keyboard', 'tab_controller']] + (
                [['toggle']] if 'toggle' in controls else []) + [['change', 'back']]
            row = next(i for i, items in enumerate(rows) if control in items)
            column = rows[row].index(control)
            row = (row + (-1 if key == 'Up' else 1)) % len(rows)
            if rows[row] == ['tab_keyboard', 'tab_controller']:
                target = 'tab_' + self.device
            else:
                target = rows[row][min(column, len(rows[row]) - 1)]
            self.focus = controls.index(target)
        return 'changed'

    def remap_key(self, key):
        controls = self.controls()
        control = self.focused
        actions = self.bindings.actions
        if key == 'F6':
            return self.restore_slot()
        if key in ('Delete', 'BackSpace') and isinstance(control, tuple):
            _kind, action, slot = control
            before = self.bindings.to_saved()
            if self.bindings.clear(action, slot):
                return self.saved(before)
            return self.activate()
        if isinstance(control, tuple):
            _kind, action, slot = control
            row = actions.index(action)
        else:
            row, slot = len(actions), 0 if control == 'defaults' else 1
        if key in ('Left', 'Right'):
            count = self.bindings.slot_count if row < len(actions) else 2
            slot = max(0, min(count - 1, slot + (-1 if key == 'Left' else 1)))
        elif key in ('Up', 'Down'):
            row = (row + (-1 if key == 'Up' else 1)) % (len(actions) + 1)
        else:
            return 'changed'
        self.message = ''
        self.focus = (controls.index(('slot', actions[row], slot)) if row < len(actions)
                      else controls.index('defaults' if slot == 0 else 'back'))
        return 'changed'

    def capture_key(self, keysym):
        """The key pressed while a keyboard slot waits for one."""
        if self.listening is None:
            return 'changed'
        if keysym == 'F6' and self.device == 'keyboard':
            return self.restore_slot()
        action, slot = self.listening
        self.listening = None
        if keysym == 'Escape':
            self.message = ''
            return 'changed'
        return self.capture(action, slot, key_token(keysym))

    def capture_pad(self, token):
        if self.listening is None:
            return 'changed'
        action, slot = self.listening
        self.listening = None
        if self.device != 'controller' or token == 'start':
            self.message = ''
            return 'changed'
        return self.capture(action, slot, token)

    def capture(self, action, slot, token):
        bindings = self.bindings
        before = bindings.to_saved()
        if not bindings.assign(action, slot, token):
            self.say(f'{self.name(token) or "That key"} is kept for the window'
                     if self.device == 'keyboard' else f'{self.name(token)} cannot be used', True)
            return 'changed'
        return self.assignment_saved(before, action)

    def assignment_saved(self, before, action, message=''):
        moved = [name for name, slots in self.bindings.slots.items()
                 if name != action and slots != before[name]]
        if moved:
            message = f'Swapped with {self.action_label(moved[0])}'
        return self.saved(before, message)

    # -- keyboard list --------------------------------------------------
    @property
    def max_scroll(self):
        return max(0, len(self.keyboard.actions) - self.KEY_ROWS)

    @property
    def scrolling(self):
        return (self.key_list_shown and self.scroll_grab is None and
                (self.scroll_position != self.scroll * self.row_height or self.scroll_velocity != 0
                 or self.edge_target != 0))

    def advance_scroll(self, seconds):
        """Only the displayed position can go past an end, never the focused slot."""
        if not self.scrolling:
            return False
        self.scroll_position, self.scroll_velocity, self.edge_target = scroll_step(
            self.scroll_position, self.scroll_velocity, self.scroll * self.row_height,
            self.edge_target, seconds, maximum=self.max_scroll * self.row_height)
        return self.scrolling

    def scroll_to(self, position):
        if not self.key_list_shown or self.listening is not None:
            return False
        self.edge_target = 0
        position = max(0, min(self.max_scroll, position))
        if position == self.scroll:
            return False
        self.scroll = position
        self.message = ''
        if isinstance(self.focused, tuple):
            count = self.keyboard.slot_count
            row, slot = divmod(self.focus, count)
            row = max(math.ceil(position), min(row, math.floor(position) + self.KEY_ROWS - 1))
            self.focus = row * count + slot
        return True

    def wheel(self, steps):
        if (not steps or self.scroll_grab is not None or not self.key_list_shown
                or self.listening is not None or not self.max_scroll):
            return False
        desired = self.scroll + steps
        changed = self.scroll_to(desired)
        if desired != self.scroll:
            self.edge_target, self.scroll_velocity = edge_impulse(
                self.scroll_position, self.scroll_velocity, self.scroll * self.row_height, steps)
            return True
        return changed

    def scroll_thumb(self):
        left, top, right, bottom = self.KEY_TRACK
        height = bottom - top + 1
        size = round(height * self.KEY_ROWS / len(self.keyboard.actions))
        maximum = self.max_scroll * self.row_height
        position = max(0, min(maximum, round(self.scroll_position)))
        y = top + round((height - size) * position / maximum)
        return left, y, right, y + size - 1

    def drag_scroll(self, y):
        thumb = self.scroll_thumb()
        travel = self.KEY_TRACK[3] - self.KEY_TRACK[1] - (thumb[3] - thumb[1])
        position = (y - self.scroll_grab - self.KEY_TRACK[1]) * self.max_scroll / travel
        before = self.scroll_position
        changed = self.scroll_to(position)
        excess = (position - self.scroll) * self.row_height
        self.scroll_position = self.scroll * self.row_height + drag_resistance(excess)
        return changed or round(before) != round(self.scroll_position)

    def release_scroll(self):
        self.scroll_grab = None
        # Follow the pointer exactly during the drag, then settle on a full row.
        return self.scroll_to(round(self.scroll)) or self.scrolling

    # -- pointer --------------------------------------------------------
    @property
    def row_height(self):
        return 23 if self.device == 'keyboard' else 19

    @property
    def slot_columns(self):
        return self.KEY_SLOTS if self.device == 'keyboard' else self.PAD_SLOTS

    def row_top(self):
        return self.KEY_LIST[1] if self.device == 'keyboard' else 71

    def control_rect(self, control):
        if control in ('tab_keyboard', 'tab_controller'):
            return self.TABS[0 if control == 'tab_keyboard' else 1]
        if control == 'toggle':
            return self.TOGGLE
        if control == 'change':
            return self.BUTTONS[0]
        if control == 'defaults':
            return self.BUTTONS[0]
        if control == 'back':
            return self.BUTTONS[1]
        _kind, action, slot = control
        row = self.bindings.actions.index(action)
        top = self.row_top() + row * self.row_height - round(self.scroll_position)
        if self.key_list_shown and (top + self.row_height - 4 < self.KEY_LIST[1] or top >= self.KEY_LIST[3]):
            return None
        return self.slot_rect(action, slot, row, top)

    def slot_rect(self, action, slot, row, top):
        if self.device == 'controller':
            left, right = self.PAD_SLOTS[slot]
            return left, top, right, top + self.row_height - 3
        # Expand Other keys only for an existing third key or while
        # choosing an alternative. The empty third slot stays assignable.
        focused_row, focused_slot = divmod(self.focus, self.keyboard.slot_count)
        if slot and (self.keyboard.slots[action][2] is not None or (row == focused_row and focused_slot)):
            left, right = self.KEY_ALTERNATIVES[slot - 1]
        elif slot == 2:
            return None
        else:
            left, right = self.KEY_SLOTS[slot]
        return left, top, right, top + self.row_height - 4

    def hit(self, x, y):
        if self.listening is not None and self.device == 'keyboard':
            if DevelopmentMenu.contains(self.RESTORE, x, y):
                return 'restore'
            if DevelopmentMenu.contains(self.CANCEL, x, y):
                return 'cancel'
            return None
        if (self.key_list_shown and self.max_scroll and x > self.KEY_SLOTS[1][1]
                and DevelopmentMenu.contains(self.KEY_LIST, x, y)):
            if y < self.KEY_TRACK[1]:
                return 'up'
            if y > self.KEY_TRACK[3]:
                return 'down'
            return 'track'
        for index, control in enumerate(self.controls()):
            if self.key_list_shown and isinstance(control, tuple) and not self.KEY_LIST[1] <= y < self.KEY_LIST[3]:
                continue
            rect = self.control_rect(control)
            if rect is None:
                continue
            # Keep the centre of a wide key clickable when it opens up.
            if self.key_list_shown and rect[2] == self.KEY_ALTERNATIVES[0][1]:
                rect = rect[0], rect[1], self.KEY_ALTERNATIVES[1][0], rect[3]
            if DevelopmentMenu.contains(rect, x, y):
                return index
        return None

    def hover(self, x, y):
        index = self.hit(x, y)
        if not isinstance(index, int) or index == self.focus or self.listening is not None:
            return False
        # A passing row must not pull the wheel back towards the pointer.
        if self.scrolling and isinstance(self.controls()[index], tuple):
            row = index // self.keyboard.slot_count
            if not self.scroll <= row <= self.scroll + self.KEY_ROWS - 1:
                return False
        # A wide alternative expands under the pointer. Highlight the
        # same half that the next click at these coordinates will edit.
        if self.key_list_shown and x >= self.KEY_ALTERNATIVES[1][0]:
            control = self.controls()[index]
            if isinstance(control, tuple) and control[2] == 1:
                index += 1
        self.message = ''
        self.focus = index
        return True

    def click(self, x, y):
        index = self.hit(x, y)
        if self.listening is not None:
            if index == 'restore':
                return self.restore_slot()
            self.listening = None
            return 'changed'
        if index is None:
            return 'changed'
        if index in ('up', 'down'):
            self.wheel(-1 if index == 'up' else 1)
            return 'changed'
        if index == 'track':
            _, top, _, bottom = self.scroll_thumb()
            if top <= y <= bottom:
                self.scroll_to(self.scroll_position / self.row_height)
                self.scroll_velocity = 0
                self.scroll_grab = y - top
            else:
                self.scroll_to(0 if y < top else self.max_scroll)
            return 'changed'
        self.focus = index
        return self.activate()

    # -- drawing --------------------------------------------------------
    def draw(self, viewport, font):
        image = menu_theme.ground(viewport, self.PANEL, clear_sides=True)  # labels reach the panel's sides
        draw = ImageDraw.Draw(image)

        def text(value, x, y, color=c(WHITE), align='left', max_width=None, *, target=image):
            glyphs = label_text(font, value, color)
            if max_width is not None and glyphs.width > max_width:
                glyphs = glyphs.resize((max_width, glyphs.height), Image.Resampling.NEAREST)
            ink = glyphs.getbbox()
            if align == 'center':
                x -= glyphs.width // 2
            elif align == 'right':
                x -= glyphs.width
            # y is where capitals start, whatever the first ink (l and ? stand taller).
            reference = label_text(font, 'H', color)
            capitals = reference.getbbox()
            # A label drawn letter by letter (accents) has its own margins: keep its ink top then.
            top = (capitals[1] if capitals and reference.height == glyphs.height
                   else ink[1] if ink else 0)
            if target is image:
                image.paste(glyphs, (x, y - top), glyphs)
            else:
                target.alpha_composite(glyphs, (x, y - top))

        def button(rect, label, selected, color=c(WHITE)):
            draw.rectangle(rect, fill=c('#303030') if selected else c('#222222'),
                           outline=c(GOLD) if selected else c('#626262'))
            text(label, (rect[0] + rect[2]) // 2, rect[1] + (rect[3] - rect[1]) // 2 - 4,
                 color, 'center', rect[2] - rect[0] - 12)

        focused = self.focused
        if self.view == 'overview':
            text('Controls', 256, self.PANEL[1] + 12, c(GOLD), 'center')
            for rect, device, label in zip(self.TABS, ('keyboard', 'controller'),
                                           ('Keyboard', 'Controller')):
                chosen = device == self.device
                draw.rectangle(rect, fill=c('#303030') if chosen else c('#1c1c1c'),
                               outline=c(GOLD) if focused == 'tab_' + device else
                               c('#8a8a8a') if chosen else c('#4a4a4a'))
                text(label, (rect[0] + rect[2]) // 2, rect[1] + 7,
                     c(GOLD) if chosen else c(MUTED), 'center')
            if self.device == 'keyboard':
                self.draw_keyboard_overview(image, draw, text)
                button(self.BUTTONS[0], 'Change keys...', focused == 'change')
            else:
                self.draw_controller_overview(image, draw, text)
                left, top, right, bottom = self.TOGGLE
                selected = focused == 'toggle'
                draw.rectangle(self.TOGGLE, fill=c('#303030') if selected else c('#181818'),
                               outline=c(GOLD) if selected else c('#181818'))
                draw.rectangle((left + 6, top + 4, left + 16, top + 14), fill=c('#121212'), outline=c(MUTED))
                if self.controller_enabled:
                    draw.line(((left + 8, top + 9), (left + 10, top + 12), (left + 14, top + 6)),
                              fill=c(GOLD), width=2)
                text('Use controller', (left + right) // 2 + 9, top + 5, align='center')
                button(self.BUTTONS[0], 'Change buttons...', focused == 'change')
            button(self.BUTTONS[1], 'Back' if self.return_to_menu else 'Close', focused == 'back')
        else:
            self.draw_remap(image, draw, text, button, lambda value: label_text(font, value, c(WHITE)).width, font)
        menu_theme.watermark(image, self.PANEL)
        return image

    def keyboard_colors(self):
        colors = {}
        for action in self.keyboard.actions:
            for token in self.keyboard.keys(action):
                colors[POSITION_ALIASES.get(token, token)] = ACTION_COLORS[action]
        return colors

    def draw_keyboard_overview(self, image, draw, text):
        colors = self.keyboard_colors()
        origin, unit = self.KEYBOARD_ORIGIN, self.KEYBOARD_UNIT
        draw_keyboard(image, origin, unit, colors, self.locks)
        # The keys held now, lit over the keyboard at rest (its picture is kept).
        ids = keyboard_ids(origin, unit)
        held = set()
        for key in sorted(self.keys_held & ids.keys()):
            token, label, rect = ids[key]
            draw_keycap(image, rect, token, label, held_color(colors.get(token)), KEY_TRAVEL)
            held.add(token)
        self.keys_drawn = self.keys_held
        drawn = {token for token, _label, _rect in keyboard_keys(origin, unit)}
        legend = [(label, actions) for label, actions in LEGEND
                  if actions[0] not in JUMP_ACTIONS + DOWN_DIAGONALS
                  or any(self.keyboard.keys(action) for action in actions)]
        # Centre up to seven rows between the keyboard and the buttons.
        rows = (len(legend) + 1) // 2
        span = self.LEGEND_BOTTOM - self.LEGEND_TOP - 12  # height of the last swatch
        spacing = min(18, span // (rows - 1))
        top = self.LEGEND_TOP + (span - (rows - 1) * spacing) // 2
        for index, (label, actions) in enumerate(legend):
            column, row = index % 2, index // 2
            x, y = self.LEGEND_X[column], top + row * spacing
            color = ACTION_COLORS[actions[0]]
            # Its row lights while one of its keys is held, as a held button's on the pad.
            lit = any(POSITION_ALIASES.get(token, token) in held
                      for action in actions for token in self.keyboard.keys(action))
            image.alpha_composite(keycap(13, 12, held_color(color) if lit else color), (x, y))
            hidden = [key_name(token) for action in actions for token in self.keyboard.keys(action)
                      if POSITION_ALIASES.get(token, token) not in drawn]
            missing = not any(self.keyboard.keys(action) for action in actions)
            value = label + (f' ({", ".join(hidden)})' if hidden else '') + (' (none)' if missing else '')
            ink = c(ERROR) if missing else label_glow(color) if lit else c(WHITE)
            text(value, x + 19, y + 2, ink, max_width=158)

    def callouts(self):
        """(group, side, line row, line points, rows) for each drawn group;
        rows are (button, label, action, y), one per bound button."""
        art = pad_art(self.style)
        x0, y0 = self.PAD_ORIGIN
        bound = {token: action for action in self.controller.actions
                 for token in self.controller.keys(action)}
        entries = []
        for name, (side, first, line, buttons, path) in art.groups.items():
            rows = []
            for button in buttons:
                # The left stick and the D-pad always move.
                action = 'left' if button in ('move', 'dpad') else bound.get(button)
                if action is not None:
                    rows.append((button, SHORT_LABELS[action], action, y0 + first + 18 * len(rows)))
            if not rows:
                continue
            start = x0 + BRACKET_X[side]
            points = [(start, y0 + line)] + [(x0 + x, y0 + y) for x, y in path]
            entries.append((name, side, y0 + line, points, rows))
        return entries

    def row_lead(self, entry, row):
        """The line a callout row's button is reached by (row_lead below)."""
        return row_lead(self.style, self.PAD_ORIGIN, hashable(entry), tuple(row))

    def row_path(self, entry, row):
        """The pixels from a callout row's button to its place on the bracket (row_path below)."""
        return row_path(self.style, self.PAD_ORIGIN, hashable(entry), tuple(row))

    def draw_controller_overview(self, image, draw, text):
        art = pad_art(self.style)
        x0, y0 = self.PAD_ORIGIN
        image.alpha_composite(pad_live(self.style, self.pad_view), (x0, y0))
        callouts = self.callouts()
        if any(name == 'face' for name, *_rest in callouts):
            draw_callout(image, [(x0 + x, y0 + y) for x, y in art.frame], art, (x0, y0))
        pixels = image.load()
        for entry in callouts:
            _name, side, line_y, points, rows = entry
            draw_callout(image, points, art, (x0, y0))
            for row in rows:
                lead = self.row_lead(entry, row)
                if lead is not points:
                    draw_callout(image, lead, art, (x0, y0))
            bracket = points[0][0]
            ys = [y for *_entry, y in rows] + [line_y]
            draw.line(((bracket, min(ys) - BRACKET_TICK), (bracket, max(ys) + BRACKET_TICK)), fill=LINE)
            # A held button lights the way from it to its row and its row, in its colour, pale
            # over the panel and deep over the shell: a trigger or a stick as far along it, and
            # its row as strongly, as they are pulled or pushed.
            for button, label, action, y in rows:
                row = button, label, action, y
                share = round(self.reached(button) * SHARES)
                color = self.control_color(button)
                if share > 0:
                    over_panel, over_shell = (*label_glow(color), 255), (*shell_glow(color), 255)
                    path = self.row_path(entry, row)
                    for x, py, unlit in path[:round(share * len(path) / SHARES)]:
                        pixels[x, py] = over_panel if unlit == (*LINE, 255) else over_shell
                icon = faded_icon(button, self.style, color, share, self.icon_parts(button))
                left = bracket - 21 if side == 'left' else bracket + 4
                if icon is not None:
                    image.alpha_composite(icon, (left, y - 6))
                ink = c(WHITE) if share <= 0 else mixed(ImageColor.getrgb(c(WHITE))[:3], label_glow(color), share)
                if side == 'left':
                    text(label, left - 3, y - 5, ink, 'right', LABEL_WIDTH)
                else:
                    text(label, left + 20, y - 5, ink, 'left', LABEL_WIDTH)
        status_y = y0 + PAD_HEIGHT + 7
        if not self.controller_available:
            text('Controller support is unavailable here', 256, status_y, c(MUTED), 'center', 420)
        elif not self.controller_enabled:
            text('Controller input is switched off', 256, status_y, c(MUTED), 'center', 420)
        elif self.pads:
            names = ', '.join(pad.name for pad in self.pads)
            text(names, 256, status_y, c(GOLD), 'center', 420)
        else:
            text('No controller connected', 256, status_y, c(MUTED), 'center', 420)
        left, right = (pad_name(stick, self.style) for stick in ('leftstick', 'rightstick'))
        text(f'Hold {left} and {right} to restart level', 256, 281, c(MUTED), 'center', 420)

    def undo_hint(self):
        return 'Ctrl-Z: undo' if self.input_device == 'keyboard' and self.history[self.device] else ''

    def fixed_key_selected(self):
        control = self.focused
        return self.key_list_shown and isinstance(control, tuple) and self.keyboard.slot_locked(*control[1:])

    def hints(self):
        if self.fixed_key_selected():
            keys = self.FIXED_KEY_HINT
        elif self.input_device == 'pad':
            confirm, clear, default, back = (pad_name(button, self.style) for button in ('a', 'x', 'y', 'b'))
            return f'{confirm}: change   {clear}: clear   {default}: default   {back}: back'
        else:
            keys = 'Enter: edit    Del: clear' if isinstance(self.focused, tuple) else 'Enter: select'
        return '    '.join(filter(None, (keys, self.undo_hint())))

    def draw_capture(self, text, button):
        if self.device == 'keyboard':
            token = self.bindings.default_token(*self.listening)
            label = f'Restore {key_name(token)}' if token else 'Default (empty)'
            button(self.RESTORE, f'F6  {label}', False, c(GOLD))
            button(self.CANCEL, 'Esc  Cancel', False)
        else:
            cancel = pad_name('start', self.style)
            text(f'Press a button    {cancel}: cancel', 256, 300, c(GOLD), 'center', 420)

    def draw_key_scrollbar(self, draw):
        x = (self.KEY_TRACK[0] + self.KEY_TRACK[2]) // 2
        top, bottom = self.KEY_LIST[1] + 1, self.KEY_LIST[3] - 2
        draw.polygon(((x - 4, top + 5), (x + 4, top + 5), (x, top)),
                     fill=c(GOLD) if self.scroll else c('#404040'))
        draw.polygon(((x - 4, bottom - 5), (x + 4, bottom - 5), (x, bottom)),
                     fill=c(GOLD) if self.scroll < self.max_scroll else c('#404040'))
        draw.rectangle(self.KEY_TRACK, fill=c('#222222'))
        draw.rectangle(self.scroll_thumb(), fill=c(MUTED))

    def draw_binding_rows(self, image, draw, text, measure, row_top):
        bindings = self.bindings
        focused = self.focused
        keyboard = self.device == 'keyboard'
        for row, action in enumerate(bindings.actions):
            top = row_top + row * self.row_height
            optional = action in JUMP_ACTIONS + DOWN_DIAGONALS or action == 'time' or (
                not keyboard and action in ('up', 'down'))
            unbound = not bindings.keys(action) and not optional
            color = ACTION_COLORS[action]
            swatch = top + (7 if keyboard else 6)
            draw.rectangle((38, swatch, 43, swatch + 5), fill=color)
            text(self.action_label(action), 50, top + 4, c(ERROR) if unbound else c(WHITE),
                 max_width=self.slot_columns[0][0] - 56)
            for slot in range(bindings.slot_count):
                rect = self.slot_rect(action, slot, row, top)
                if rect is None:
                    continue
                selected = focused == ('slot', action, slot)
                listening = self.listening == (action, slot)
                locked = bindings.slot_locked(action, slot)
                token = bindings.slots[action][slot]
                if selected or listening or token or not keyboard:
                    fill = c('#3a3320') if listening else c('#303030') if selected else c('#222222')
                    outline = c(GOLD) if selected or listening else None if keyboard else c('#404040')
                    draw.rectangle(rect, fill=fill, outline=outline)
                cx = (rect[0] + rect[2]) // 2
                if listening:
                    text('Press...', cx, top + 4, c(GOLD), 'center', rect[2] - rect[0] - 4)
                elif token is None:
                    text('-', cx, top + (4 if keyboard else 8), c('#5a5a5a'), 'center')
                elif keyboard:
                    name = SLOT_KEY_NAMES.get(token, self.name(token))
                    text(name, cx, top + 4, c(MUTED) if locked else c(WHITE), 'center',
                         rect[2] - rect[0] - 4)
                else:
                    name = self.name(token)
                    icon = button_icon(token, self.style)
                    gap = 5 if icon is not None else 0
                    width = (icon.width if icon is not None else 0) + gap + min(measure(name), 80)
                    x = cx - width // 2
                    if icon is not None:
                        image.alpha_composite(icon, (x, rect[1] + 2))
                        x += icon.width + gap
                    text(name, x, rect[1] + 4, c(MUTED) if locked else c(WHITE), max_width=80)

    def draw_key_list(self, image, text, measure, font):
        # Move a single bitmap by whole native pixels. The heading, buttons
        # and hints stay outside the clip even when both end rows are partial.
        left, top, _, bottom = self.KEY_LIST
        right = self.KEY_SLOTS[-1][1] + 1
        key = (font, menu_theme.current(), self.focus, self.listening,
               tuple(tuple(values) for values in self.keyboard.slots.values()))
        if self.key_strip is None or self.key_strip[0] != key:
            strip = Image.new('RGBA', (right, len(self.keyboard.actions) * self.row_height))
            self.draw_binding_rows(strip, ImageDraw.Draw(strip), functools.partial(text, target=strip), measure, 0)
            self.key_strip = key, strip
        strip = self.key_strip[1]
        y = round(self.scroll_position)
        first, end = max(0, y), min(strip.height, y + bottom - top)
        image.alpha_composite(strip, (left, top + first - y), (left, first, right, end))

    def draw_remap(self, image, draw, text, button, measure, font):
        keyboard = self.device == 'keyboard'
        focused = self.focused
        text('Keyboard keys' if keyboard else 'Controller buttons', 256, self.PANEL[1] + 12, c(GOLD), 'center')
        headings = ('Main key', 'Other keys') if keyboard else ('Button 1', 'Button 2')
        heading_y = 38 if keyboard else self.row_top() - 15
        text('Action', 50, heading_y, c(MUTED))
        for heading, (left, right) in zip(headings, self.slot_columns):
            text(heading, (left + right) // 2, heading_y, c(MUTED), 'center')
        if keyboard:
            self.draw_key_list(image, text, measure, font)
            if self.max_scroll:
                self.draw_key_scrollbar(draw)
        else:
            self.draw_binding_rows(image, draw, text, measure, self.row_top())
        button(self.BUTTONS[0], 'Defaults', focused == 'defaults')
        button(self.BUTTONS[1], 'Back', focused == 'back')
        hints_y = self.BUTTONS[0][1] - 18
        if self.listening is not None:
            self.draw_capture(text, button)
            return
        # A swap or reset replaces the keyboard tips. Keep undo visible
        # beside the confirmation, when it is most useful.
        if keyboard and self.message and not self.message_error and (undo := self.undo_hint()):
            width = measure(self.message)
            x = 256 - (width + 24 + measure(undo)) // 2
            text(self.message, x, hints_y, c(GOLD))
            text(undo, x + width + 24, hints_y, c(MUTED))
            return
        if self.message:
            text(self.message, 256, hints_y if keyboard else hints_y - 17,
                 c(ERROR) if self.message_error else c(GOLD), 'center', 420)
        elif not keyboard:
            text('D-pad and left stick always move and jump', 256, hints_y - 17, c(MUTED), 'center', 420)
        if not (keyboard and self.message):
            if self.input_device == 'pad' and self.style == 'playstation' and not self.fixed_key_selected():
                # The four PlayStation names would squeeze the bitmap lettering.
                for x, token, label in ((60, 'a', 'Change'), (171, 'x', 'Clear'),
                                        (267, 'y', 'Default'), (383, 'b', 'Back')):
                    image.alpha_composite(button_icon(token, self.style), (x, hints_y - 2))
                    text(label, x + 20, hints_y, c(MUTED))
            else:
                text(self.hints(), 256, hints_y, c(MUTED), 'center', 434)
