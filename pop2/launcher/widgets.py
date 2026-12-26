"""Indexed controls on a 480 by 300 logical desktop."""

import numpy as np
from . import font as pf

MENUS = ("File", "Help")
I = {
    "gold_hi": 31,
    "gold": 32,
    "gold_lo": 33,
    "ink": 34,
    "sub": 35,
    "sub_shadow": 36,
    "foot": 37,
    "accent": 38,
    "accent_lo": 39,
    "wtitle": 40,
    "tb": 41,
    "stripe": 42,
    "edge": 43,
    "face": 44,
    "bevel_hi": 45,
    "well": 46,
    "sel": 47,
    "rule": 48,
    "text": 49,
    "muted": 50,
    "dim": 51,
    "btn": 52,
    "btn_hi": 53,
    "btn_lo": 54,
    "prim": 55,
    "prim_hi": 56,
    "prim_lo": 57,
    "prim_text": 58,
    "flop": 59,
    "flop_dk": 60,
    "shut": 61,
    "label": 62,
    "label_ln": 63,
    "balloon": 64,
    "balloon_ink": 65,
    "white": 66,
}
W = 480
H = 300
HORIZON = 232
D0 = 252
D1 = 468
T0 = 34
BAR = 18
CX = 124
X0 = 264
X1 = 456
ITEM = 14
RULE = 7
FLOPPY = [
    "##################  ",
    "#bbbb#ssss..ss#bbb# ",
    "#bbbb#ssss..ss#bbbb#",
    "#bbbb#ssss..ss#bbbb#",
    "#bbbb#ssss..ss#bbbb#",
    "#bbbb#ssssssss#bbbb#",
    "#bbbb#ssssssss#bbbb#",
    "#bbbb##########bbbb#",
    "#bbbbbbbbbbbbbbbbbb#",
    "#bb##############bb#",
    "#bb#llllllllllll#bb#",
    "#bb#lwwwwwwwwwwl#bb#",
    "#bb#llllllllllll#bb#",
    "#bb#lwwwwwwwwwwl#bb#",
    "#bb#llllllllllll#bb#",
    "#bb#lwwwwwwwllll#bb#",
    "#bb#llllllllllll#bb#",
    "#bb#llllllllllll#bb#",
    "#bb#llllllllllll#bb#",
    "####################",
]
FLOPPY_INKS = {
    "#": "flop_dk",
    "b": "flop",
    "s": "shut",
    ".": "flop_dk",
    "l": "label",
    "w": "label_ln",
}
GHOST = {"#": "dim"}
DOME = [
    "    #    ",
    "   ###   ",
    "  #####  ",
    " ####### ",
    " ####### ",
    "  #####  ",
    "#########",
    "# # # # #",
    "#########",
]
ICONS = {
    "image": [
        "#########",
        "# ##### #",
        "# ## ## #",
        "# ##### #",
        "#       #",
        "# ##### #",
        "# #   # #",
        "# #   # #",
        "#########",
    ],
    "scenery": [
        "#########",
        "#       #",
        "#    ## #",
        "#    ## #",
        "#  #    #",
        "# ### # #",
        "#########",
    ],
    "music": [
        "    ###  ",
        "    # ## ",
        "    #  # ",
        "    #    ",
        "    #    ",
        "  ###    ",
        " ####    ",
        "  ##     ",
    ],
    "scenes": [
        "#########",
        "# # # # #",
        "#########",
        "#       #",
        "#       #",
        "#########",
        "# # # # #",
        "#########",
    ],
    "demo": [
        "#########",
        "#       #",
        "#  #    #",
        "#  ##   #",
        "#  ###  #",
        "#  ##   #",
        "#  #    #",
        "#       #",
        "#########",
    ],
    "install": [
        " ###     ",
        "#   #### ",
        "#########",
        "#       #",
        "#       #",
        "#       #",
        "#       #",
        "#########",
    ],
}
INTRO = (
    "Select the disk image of the Macintosh version. You only need to prepare it once."
)
IMAGES = "Disk images: .iso .hfs .hfv .dsk .img .dmg"


def sprite(c, x, y, rows, inks):
    for r, row in enumerate(rows):
        for k, cell in enumerate(row):
            if cell in inks:
                c[y + r, x + k] = I[inks[cell]]


def text(c, x, y, value, ink, bold=False, anchor="l", spacing=1):
    w = pf.width(pf.SMALL, value, spacing, bold)
    x = {"l": x, "c": x - w // 2, "r": x - w + 1}[anchor]
    return pf.draw(c, x, y, value, pf.SMALL, I[ink], spacing, bold)


def wrap(value, width, bold=False):
    lines, line = [], ""
    for word in value.split():
        trial = f"{line} {word}".strip()
        if pf.width(pf.SMALL, trial, bold=bold) > width and line:
            lines.append(line)
            line = word
        else:
            line = trial
    return lines + [line]


def paragraph(c, x, y, value, ink, width, leading=11, bold=False):
    for line in wrap(value, width, bold):
        text(c, x, y, line, ink, bold=bold)
        y += leading
    return y - leading


def rounded_mask(box, radius):
    x0, y0, x1, y1 = box
    yy, xx = np.mgrid[y0 : y1 + 1, x0 : x1 + 1]
    dx = np.maximum(np.maximum(x0 + radius - xx, 0), xx - (x1 - radius))
    dy = np.maximum(np.maximum(y0 + radius - yy, 0), yy - (y1 - radius))
    return dx * dx + dy * dy <= radius * radius + radius * 0.6


def rounded(c, box, radius, ink, thickness=None):
    x0, y0, x1, y1 = box
    shape = rounded_mask(box, radius)
    if thickness:
        t = thickness
        inner = np.zeros_like(shape)
        inner[t:-t, t:-t] = rounded_mask(
            (x0 + t, y0 + t, x1 - t, y1 - t), max(0, radius - t)
        )
        shape &= ~inner
    c[y0 : y1 + 1, x0 : x1 + 1][shape] = I[ink]


def button(c, box, label, kind="normal", pressed=False):
    """kind: normal, default (the ring, gold) or quiet (no fill, for Quit)."""
    x0, y0, x1, y1 = box
    if kind == "default":
        rounded(c, (x0 - 4, y0 - 4, x1 + 4, y1 + 4), 7, "gold_lo", thickness=3)
        rounded(c, box, 3, "prim_lo")
        rounded(
            c, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), 2, "prim_hi" if pressed else "prim"
        )
        if not pressed:
            c[y0 + 1, x0 + 3 : x1 - 2] = I["prim_hi"]
            c[y1 - 1, x0 + 3 : x1 - 2] = I["gold_lo"]
        ink = "prim_text"
    else:
        rounded(c, box, 3, "edge")
        rounded(c, (x0 + 1, y0 + 1, x1 - 1, y1 - 1), 2, "sel" if pressed else "btn")
        c[y0 + 1, x0 + 3 : x1 - 2] = I["btn_hi"]
        ink = "text"
    w = pf.width(pf.SMALL, label, bold=True)
    pf.draw(
        c,
        (x0 + x1 + 1) // 2 - w // 2,
        (y0 + y1) // 2 - 3,
        label,
        pf.SMALL,
        I[ink],
        bold=True,
    )


def window(c, bottom, title=None, box=None):
    """A System 7 window by night: a pinstriped title bar with a close box, a
    bevelled face and a one-pixel shadow. Without a title, an alert's frame.
    `box` (left, top, right) places it elsewhere than the dialog."""
    x0, y0, x1 = box or (D0, T0, D1)
    y1 = bottom
    # The shadow: solid, then a dithered pixel beyond it.
    c[y0 + 1 : y1 + 2, x1 + 1] = I["ink"]
    c[y1 + 1, x0 + 1 : x1 + 2] = I["ink"]
    for y in range(y0 + 2, y1 + 3):
        if (x1 + 2 + y) % 2 == 0:
            c[y, x1 + 2] = I["ink"]
    for x in range(x0 + 2, x1 + 3):
        if (x + y1 + 2) % 2 == 0:
            c[y1 + 2, x] = I["ink"]
    c[y0 : y1 + 1, x0 : x1 + 1] = I["ink"]
    if title is None:
        # An alert: a double frame, no title bar.
        c[y0 + 1 : y1, x0 + 1 : x1] = I["stripe"]
        c[y0 + 3 : y1 - 2, x0 + 3 : x1 - 2] = I["ink"]
        face = (x0 + 4, y0 + 4, x1 - 4, y1 - 4)
    else:
        c[y0 + 1 : y0 + 12, x0 + 1 : x1] = I["tb"]
        mid = (x0 + x1) // 2
        w = pf.width(pf.SMALL, title, bold=True)
        gap = (mid - w // 2 - 6, mid + w // 2 + 7)
        for y in range(y0 + 3, y0 + 11, 2):
            c[y, x0 + 3 : x1 - 2] = I["stripe"]
            c[y, gap[0] : gap[1]] = I["tb"]
            c[y, x0 + 6 : x0 + 20] = I["tb"]
        # The close box, a square cleared of stripes.
        bx, by = x0 + 9, y0 + 2
        c[by : by + 9, bx : bx + 9] = I["edge"]
        c[by + 1 : by + 8, bx + 1 : bx + 8] = I["tb"]
        text(c, mid, y0 + 3, title, "wtitle", bold=True, anchor="c")
        face = (x0 + 1, y0 + 13, x1 - 1, y1 - 1)
    fx0, fy0, fx1, fy1 = face
    c[fy0 : fy1 + 1, fx0 : fx1 + 1] = I["face"]
    c[fy0, fx0 : fx1 + 1] = I["bevel_hi"]
    c[fy0 : fy1 + 1, fx0] = I["bevel_hi"]
    c[fy1, fx0 + 1 : fx1 + 1] = I["btn_lo"]
    c[fy0 + 1 : fy1 + 1, fx1] = I["btn_lo"]


def well(c, box):
    """A recess in the window's face, lit from the top left."""
    x0, y0, x1, y1 = box
    c[y0 : y1 + 1, x0 : x1 + 1] = I["well"]
    c[y0, x0:x1] = I["btn_lo"]
    c[y0:y1, x0] = I["btn_lo"]
    c[y1, x0 : x1 + 1] = I["bevel_hi"]
    c[y0 : y1 + 1, x1] = I["bevel_hi"]


def lettering(c):
    name = "PRINCE OF PERSIA"
    x = CX - pf.width(pf.TITLE, name, spacing=2) // 2
    shades = lambda r: I["gold_hi"] if r < 3 else I["gold"] if r < 9 else I["gold_lo"]  # noqa: E731
    pf.draw(c, x + 1, 57, name, pf.TITLE, I["ink"], spacing=2)
    pf.draw(c, x, 56, name, pf.TITLE, 0, spacing=2, shades=shades)
    sub = "The Shadow and the Flame"
    sx = CX - pf.width(pf.SMALL, sub) // 2
    pf.draw(c, sx + 1, 76, sub, pf.SMALL, I["sub_shadow"])
    pf.draw(c, sx, 75, sub, pf.SMALL, I["sub"])
    y = 92
    c[y, CX - 34 : CX - 5] = I["gold_lo"]
    c[y, CX + 6 : CX + 35] = I["gold_lo"]
    for dy, half in ((-2, 0), (-1, 1), (0, 2), (1, 1), (2, 0)):
        c[y + dy, CX - half : CX + half + 1] = I["gold"]
    # The footer, centred on the floor's band like an inscription between two
    # small diamonds.
    foot = "MACINTOSH  ·  NATIVE PORT"
    floor = HORIZON + 46
    fy = floor + (H - floor - 7 + 1) // 2
    w = pf.width(pf.SMALL, foot, spacing=2)
    pf.draw(c, CX - w // 2, fy, foot, pf.SMALL, I["foot"], spacing=2)
    for dx in (-w // 2 - 9, w // 2 + 8):
        for dy, half in ((-1, 0), (0, 1), (1, 0)):
            c[fy + 3 + dy, CX + dx - half : CX + dx + half + 1] = I["foot"]


def menu_bar(c, open_menu=None):
    """The bar: the dome's menu, then the titles. Returns each menu's left edge."""
    c[0:BAR, :] = I["tb"]
    c[BAR, :] = I["ink"]
    places = {"dome": 4}
    if open_menu == "dome":
        c[0:BAR, 4:25] = I["gold"]
    sprite(c, 10, 5, DOME, {"#": "ink" if open_menu == "dome" else "accent"})
    x = 36
    for item in MENUS:
        w = pf.width(pf.SMALL, item, bold=True)
        places[item] = x - 7
        if item == open_menu:
            c[0:BAR, x - 7 : x + w + 7] = I["gold"]
        x = text(c, x, 6, item, "ink" if item == open_menu else "text", bold=True) + 16
    return places


def dropdown(c, left, items, lit=None, disabled=()):
    """A menu pulled down from the bar. Each item is a label or (label,
    shortcut); None is a dotted rule. Every item is the same height with its
    capitals centred, and every rule sits midway between its neighbours'
    capitals."""
    items = [(i, "") if isinstance(i, str) else i for i in items]
    width = (
        max(
            pf.width(pf.SMALL, label) + (pf.width(pf.SMALL, key) + 18 if key else 0)
            for label, key in (i for i in items if i)
        )
        + 30
    )
    height = sum(ITEM if i else RULE for i in items) + 4
    x0, y0, x1, y1 = left, BAR, left + width, BAR + height
    c[y0 + 1 : y1 + 2, x1 + 1] = I["ink"]
    c[y1 + 1, x0 + 1 : x1 + 2] = I["ink"]
    c[y0 : y1 + 1, x0 : x1 + 1] = I["ink"]
    c[y0 + 1 : y1, x0 + 1 : x1] = I["tb"]
    y = y0 + 2
    for item in items:
        if item is None:
            for x in range(x0 + 2, x1 - 1, 2):
                c[y + RULE // 2, x] = I["dim"]
            y += RULE
            continue
        label, key = item
        on = label == lit and label not in disabled
        if on:
            c[y : y + ITEM, x0 + 1 : x1] = I["gold"]
        top = y + (ITEM - 7) // 2
        ink = "dim" if label in disabled else "ink" if on else "text"
        text(c, x0 + 15, top, label, ink)
        if key:
            shortcut_ink = "dim" if label in disabled else "prim_lo" if on else "muted"
            text(c, x1 - 10, top, key, shortcut_ink, anchor="r")
        y += ITEM
    return x1
