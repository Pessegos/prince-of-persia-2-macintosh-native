"""Launcher pages and their logical hit rectangles."""

import sys

import numpy as np
from pop2.import_advice import PROBLEMS
from . import widgets as ui
from . import transfer

I = ui.I
BLANK = 255
LEFT = 247
TOP = 43
RIGHT = 468
BOTTOM = 159
MID = 357
PLAY = (264, 70, 451, 91)
TOOLS = (
    ("files", "Game Files", 282),
    ("settings", "Settings", 335),
    ("saves", "Saves", 378),
    ("shots", "Screenshots", 429),
)
MENUS = {
    "File": [
        ("Play Game", "play", "Enter"),
        ("Game Files…", "files", ""),
        ("Settings…", "settings", ""),
        None,
        ("Open Saves Folder", "saves", ""),
        ("Open Screenshots Folder", "shots", ""),
        None,
        ("Quit", "quit", ""),
    ],
    "Help": [
        ("Keyboard Shortcuts", "keys", ""),
        None,
        ("About Prince of Persia 2…", "about", ""),
    ],
    "dome": [("About Prince of Persia 2…", "about", "")],
}
PEN = {
    "k": 200,
    "s": 201,
    "m": 202,
    "l": 203,
    "w": 204,
    "b": 205,
    "c": 206,
    "i": 207,
    "a": 208,
    "o": 209,
    "y": 210,
    "p": 211,
    "r": 212,
    "v": 213,
    "t": 214,
    "u": 215,
    "h": 216,
    "f": 217,
}


def icon(c, name, x, y):
    p = PEN

    def rect(left, top, right, bottom, ink):
        c[y + top : y + bottom + 1, x + left : x + right + 1] = p[ink]

    if name == "files":
        ui.sprite(c, x, y, ui.FLOPPY, ui.FLOPPY_INKS)
        rect(1, 1, 1, 7, "c")
        rect(2, 1, 4, 1, "c")
        rect(15, 1, 16, 1, "c")
    elif name == "settings":
        rect(1, 0, 18, 19, "k")
        rect(0, 1, 19, 18, "k")
        rect(1, 1, 18, 18, "l")
        rect(2, 1, 17, 1, "w")
        rect(1, 2, 1, 17, "w")
        rect(2, 18, 17, 18, "m")
        rect(18, 2, 18, 17, "m")
        for row, col, knob, glint in [
            (5, 11, "c", "i"),
            (10, 5, "o", "p"),
            (15, 9, "c", "i"),
        ]:
            rect(3, row, 16, row + 1, "w")
            rect(3, row - 1, 16, row, "s")
            rect(3, row, 16, row, "k")
            rect(col, row - 2, col + 4, row + 1, "k")
            rect(col + 1, row - 1, col + 3, row, knob)
            rect(col + 1, row - 1, col + 3, row - 1, glint)
    elif name == "saves":
        rect(0, 3, 19, 18, "k")
        rect(0, 1, 7, 3, "k")
        rect(1, 2, 6, 3, "p")
        rect(1, 4, 18, 17, "o")
        rect(4, 2, 16, 9, "a")
        rect(4, 2, 16, 2, "k")
        rect(5, 3, 15, 8, "w")
        rect(7, 5, 13, 5, "m")
        rect(1, 7, 18, 17, "a")
        rect(1, 8, 18, 16, "y")
        rect(1, 8, 18, 8, "p")
        rect(1, 9, 1, 16, "p")
        rect(2, 16, 18, 16, "o")
        rect(13, 8, 16, 14, "r")
        rect(14, 14, 15, 14, "y")
    elif name == "shots":
        rect(2, 1, 20, 16, "k")
        rect(3, 2, 19, 15, "m")
        rect(4, 3, 18, 14, "w")
        rect(-1, 4, 17, 19, "k")
        rect(0, 5, 16, 18, "w")
        rect(1, 6, 15, 16, "s")
        rect(2, 7, 14, 15, "c")
        rect(2, 9, 14, 12, "i")
        rect(2, 12, 14, 14, "f")
        rect(10, 8, 12, 10, "y")
        rect(11, 8, 11, 9, "w")
        for col, height in enumerate([2, 3, 4, 5, 4, 3, 2, 2, 1, 2, 3, 4, 3]):
            rect(2 + col, 15 - height, 2 + col, 14, "h" if col < 8 else "u")
        rect(2, 15, 14, 15, "b")
        rect(8, 15, 10, 15, "p")


def play(c, active=False):
    ui.button(c, PLAY, "", "default", pressed=active)
    width = ui.pf.width(ui.pf.SMALL, "Play Game", bold=True)
    x = MID - (width + 14) // 2
    y = (PLAY[1] + PLAY[3]) // 2
    for i in range(-4, 5):
        c[y + i, x : x + 7 - abs(i) * 3 // 2] = I["prim_text"]
    ui.text(c, x + 14, y - 3, "Play Game", "prim_text", bold=True)


def home(c, lit=None):
    ui.window(c, BOTTOM, "Launcher", box=(LEFT, TOP, RIGHT))
    play(c, lit == "play")
    c[105, LEFT + 12 : RIGHT - 11] = I["rule"]
    c[106, LEFT + 12 : RIGHT - 11] = I["bevel_hi"]
    for name, label, cx in TOOLS:
        width = ui.pf.width(ui.pf.SMALL, label)
        if lit == name:
            c[139:150, cx - width // 2 - 2 : cx - width // 2 + width + 2] = I["gold"]
        icon(c, name, cx - 10, 115 - (lit == name))
        ui.text(c, cx, 141, label, "prim_text" if lit == name else "text", anchor="c")


def about(c, portrait, version, lit):
    silhouette = portrait != BLANK
    ui.well(c, (260, 66, 300, 106))
    c[70:102, 265:297][silhouette] = portrait[silhouette]
    ui.text(c, 309, 68, "Prince of Persia 2", "text", bold=True)
    ui.text(c, 309, 81, "The Shadow and the Flame", "accent")
    ui.text(c, 309, 96, "Macintosh native port", "muted")
    c[116, 260:456] = I["rule"]
    c[116, MID - 5 : MID + 6] = I["face"]
    for j in range(-2, 3):
        c[116 + j, MID - 2 + abs(j) : MID + 3 - abs(j)] = I["accent"]
    ui.text(c, 260, 126, "Original game", "muted")
    ui.text(c, 455, 126, "Jordan Mechner", "text", anchor="r")
    platform = {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")
    ui.text(c, 260, 140, f"{platform} port", "muted")
    link = "Pessegos"
    x = 456 - ui.pf.width(ui.pf.SMALL, link)
    if lit:
        c[138:150, x - 2 : 458] = I["gold"]
    ui.text(c, x, 140, link, "ink" if lit else "accent")
    c[148, x:456] = I["ink" if lit else "accent_lo"]
    ui.text(c, 260, 165, version, "muted")
    return x - 2, 137, 458, 151


def fit(value, width, tail=False):
    """Keep long filenames within the well, including their extension."""
    value = value[:240] if not tail else value[-240:]
    if ui.pf.width(ui.pf.SMALL, value) <= width:
        return value
    while value:
        value = value[1:] if tail else value[:-1]
        short = "…" + value if tail else value + "…"
        if ui.pf.width(ui.pf.SMALL, short) <= width:
            return short
    return ""


def choose(c, image, update, selected):
    ui.window(c, 234, "Game Files")
    x, r = ui.X0, ui.X1
    title = "Update your game files" if update else "Choose your game image"
    ui.text(c, x, 58, title, "text", bold=True)
    intro = (
        "This version needs a fresh import. Select your Macintosh disk image again."
        if update
        else ui.INTRO
    )
    ui.paragraph(c, x, 73, intro, "muted", r - x)
    ui.well(c, (x, 112, r, 158))
    if image:
        ui.sprite(c, x + 14, 119, ui.FLOPPY, ui.FLOPPY_INKS)
        name = fit(image.name, 46, True)
        width = ui.pf.width(ui.pf.SMALL, name)
        left = x + 24 - width // 2
        c[142:152, left - 2 : left + width + 2] = I["gold"]
        ui.text(c, left, 143, name, "ink")
        long_name = name != image.name
        ui.text(c, x + 56, 121, "Selected image" if selected else "Last used", "dim")
        ui.text(
            c,
            x + 56,
            133,
            fit(image.name if long_name else str(image.parent), 132),
            "muted",
        )
        ui.text(
            c, x + 56, 144, fit(image.suffix[1:].upper() + " disk image", 132), "dim"
        )
    else:
        ui.sprite(c, x + 14, 125, ui.FLOPPY, ui.GHOST)
        ui.text(c, x + 46, 126, "No image chosen yet", "muted")
        ui.text(c, x + 46, 138, "Choose one to begin.", "dim")
    ui.text(c, x, 168, ui.IMAGES, "dim")
    end = ui.text(c, x, 181, "Where to find the game image", "accent")
    c[189, x : end - 1] = I["accent_lo"]
    return (ui.D0, ui.T0, ui.D1, 234)


def progress_activity(c, stage, pct, tick):
    frame = transfer.CYCLE if stage == transfer.DONE else tick
    c[52:94, 276:444] = transfer.transfer(frame, PEN)
    c[96:107, 430:457] = transfer.number(pct)
    c[112:123, ui.X0 + 1 : ui.X0 + 192] = transfer.meter(pct)


def progress(c, expanded, stage, pct, tick, stopping, rows):
    box = transfer.window(c, expanded)
    if tick is not None:
        progress_activity(c, stage, pct, tick)
    if stopping:
        ui.text(c, ui.X0, 98, "Stopping import…", "text", bold=True)
    else:
        c[96:107, ui.X0 : ui.X0 + 165] = transfer.label(stage)
    if expanded:
        c[159:239, ui.X0 - 3 : ui.X0 + 196] = transfer.details(rows)
    return box


MUSIC_RECT = (260, 176, 455, 199)
KNOB = 6

# The two wave fronts close into a small cross, which opens to full size.
# Every mark is centred on the same row beside the stationary speaker.
MUSIC_MARKS = (
    ("  #", "   #", "#   #", " #  #", " #  #", " #  #", "#   #", "   #", "  #"),
    ("  #", "#  #", " #  #", " #  #", " #  #", "#  #", "  #"),
    ("  #", "#  #", " # #", "#  #", "  #"),
    ("#   #", " # #", "#   #"),
    (" # #", "  #", " # #"),
    ("#   #", " # #", "  #", " # #", "#   #"),
)


def music_button(c, muted, steps_left):
    """Keep the bar plain and show the music state beside the orbit icon."""
    ink = {"#": "accent"}
    speaker = ("     #", "    ##", "   ###", "######", "######",
               "######", "   ###", "    ##", "     #")
    mark = MUSIC_MARKS[-1 - steps_left if muted else steps_left]
    ui.sprite(c, 433, 5, speaker, ink)
    ui.sprite(c, 440, 9 - len(mark) // 2, mark, ink)
    return 428, 0, 449, ui.BAR - 1


def music_x(box, percent):
    return box[0] + KNOB + round((box[2] - box[0] - 2 * KNOB) * percent / 100)


def music_level(box, x):
    width = box[2] - box[0] - 2 * KNOB
    return max(0, min(100, round((x - box[0] - KNOB) * 100 / width)))


def music_slider(c, music, pressed):
    x = music_x(MUSIC_RECT, music)
    label = f"{music}%" if music else "Off"
    ui.text(c, 455, 165, label, "accent" if music else "muted", bold=True, anchor="r")
    ui.well(c, (264, 182, 451, 188))
    c[184:187, 265:x] = I["prim"]
    c[184, 265:x] = I["prim_hi"]
    for pct in range(0, 101, 10):
        mark = music_x(MUSIC_RECT, pct)
        c[194 : 196 + (pct % 50 == 0), mark] = I["dim"]
    ui.rounded(c, (x - 6, 178, x + 6, 192), 2, "edge")
    ui.rounded(c, (x - 5, 179, x + 5, 191), 1, "prim_hi" if pressed else "prim")
    c[179, x - 4 : x + 5] = I["prim_hi"]
    c[180:191, x - 5] = I["prim_hi"]
    c[191, x - 4 : x + 5] = I["prim_lo"]
    c[180:191, x + 5] = I["prim_lo"]
    for offset in (-2, 0, 2):
        c[182:189, x + offset] = I["prim_lo"]
        c[182:189, x + offset + 1] = I["prim_hi"]


def sheet(
    page,
    portrait,
    version,
    *,
    lit=None,
    sounds=True,
    music=None,
    night=False,
    installed=False,
    image=None,
    selected=False,
    update=False,
    expanded=True,
    stage=0,
    rows=(),
    pct=0,
    tick=0,
    stopping=False,
    error=None,
    log=False,
):
    """Render a page and return the active controls in the same coordinates."""
    c = np.full((ui.H, ui.W), BLANK, np.uint8)
    hits = {}
    default = "close"

    def button(action, label, box, kind="normal"):
        ui.button(c, box, label, kind, lit == action)
        r = 4 if kind == "default" else 1
        x, y, X, Y = box
        hits[action] = (x - r, y - r, X + r, Y + r)

    def window(title, bottom=BOTTOM):
        ui.window(c, bottom, title, box=(LEFT, TOP, RIGHT))
        return (LEFT, TOP, RIGHT, bottom)

    if page == "home":
        home(c, lit)
        panel = (LEFT, TOP, RIGHT, BOTTOM)
        default = "play"
        hits["play"] = (260, 66, 455, 95)
        for i, (name, _, _) in enumerate(TOOLS):
            a, b = (254, 311, 360, 397, 462)[i : i + 2]
            hits[name] = (a, 110, b - 1, 152)
    elif page == "setup":
        panel = choose(c, image, update, selected)
        hits["help"] = (ui.X0, 178, 415, 193)
        button(
            "close" if installed else "quit",
            "Back" if installed else "Quit",
            (264, 209, 304, 225),
        )
        default = "use" if image else "choose"
        if image:
            button("choose", "Choose…", (310, 209, 370, 225))
            button("use", "Use Image", (382, 209, 452, 225), "default")
        else:
            button("choose", "Choose Image…", (348, 209, 452, 225), "default")
    elif page == "progress":
        panel = progress(c, expanded, stage, pct, tick, stopping, rows)
        default = None
        if stage == transfer.DONE:
            button("ready", "OK", (397, 131, 455, 147))
            default = "ready"
        elif not stopping and stage < transfer.DONE - 1:
            button("stop", "Stop", (397, 131, 455, 147))
        else:
            ui.text(c, 455, 136, "Please wait", "muted", anchor="r")
        hits["disclose"] = (ui.X0 - 1, 130, 320, 147)
    elif page == "error":
        lines = ui.wrap(error.title, 192, True)
        advice = ui.wrap(error.advice, 192)
        y = 66 + 11 * len(lines) + 9
        by = max(137, y + 11 * len(advice) + 12)
        panel = window("Game Files", by + 28)
        ui.paragraph(c, 260, 66, error.title, "text", 192, bold=True)
        ui.paragraph(c, 260, y, error.advice, "muted", 192)
        button("close", "Back", (260, by, 300, by + 16))
        if log:
            button("log", "Log…", (308, by, 351, by + 16))
        if error == PROBLEMS["restore"]:
            default, label = "quit", "Quit"
        elif error.retry:
            default, label = "retry", "Try Again"
        else:
            default, label = "choose", "Choose…"
        button(
            default,
            label,
            (363, by, 451, by + 16),
            "default",
        )
    elif page == "help":
        panel = window("Game Image", 207)
        ui.text(c, 260, 66, "Macintosh disk image", "text", bold=True)
        ui.paragraph(
            c,
            260,
            83,
            "Choose an image of your original Macintosh disk or hybrid CD with the installed game and its resource files.",
            "muted",
            193,
        )
        ui.paragraph(
            c,
            260,
            139,
            "Extract ZIP archives first. DMG files must be uncompressed.",
            "text",
            193,
        )
        button("close", "OK", (399, 179, 451, 195), "default")
    elif page == "files":
        panel = window("Game Files", 169)
        ui.well(c, (260, 66, 455, 105))
        icon(c, "files", 270, 76)
        ui.text(c, 299, 76, "Macintosh version", "text", bold=True)
        ui.text(c, 299, 89, "Installed and ready to play", "muted")
        ui.text(c, 260, 115, "Use a different disk image to", "text")
        ui.text(c, 260, 126, "replace the installed game files.", "text")
        button("close", "Back", (260, 142, 307, 158))
        button("choose", "Choose Image…", (349, 142, 451, 158), "default")
        default = "choose"
    elif page == "settings":
        panel = window("Launcher Settings", 235 if music is not None else 194)
        ui.text(c, 260, 66, "Appearance", "text", bold=True)
        for action, label, x in [("day", "Day", 260), ("night", "Night", 362)]:
            button(action, label, (x, 81, x + 93, 99))
            if (action == "night") == night:
                # The inset gold square from the original Settings panel.
                c[87:93, x + 9 : x + 15] = PEN["k"]
                c[88:92, x + 10 : x + 14] = I["prim"]
        button("system", "Use System Theme", (260, 106, 455, 124))
        c[134, 260:456] = I["rule"]
        ui.well(c, (260, 144, 270, 154))
        if sounds:
            for dx, dy in enumerate((5, 6, 7, 6, 5, 4, 3)):
                c[144 + dy : 146 + dy, 262 + dx] = I["text"]
        ui.text(c, 277, 146, "Interface sounds", "text")
        hits["sounds"] = (258, 140, 369, 158)
        bottom = 167
        if music is not None:
            ui.text(c, 260, 165, "Background music", "text", bold=True)
            music_slider(c, music, lit == "volume")
            hits["volume"] = MUSIC_RECT
            bottom += 41
        ui.text(c, 260, bottom + 4, "Settings are saved.", "muted")
        button("close", "Done", (391, bottom, 451, bottom + 16), "default")
    elif page == "keys":
        panel = window("Keyboard Shortcuts", 206)
        for i, (key, what) in enumerate(
            [
                ("Enter/Space", "Activate selection"),
                ("Tab", "Next control"),
                ("Shift+Tab", "Previous control"),
                ("Arrows", "Move through menus"),
                ("T", "Switch theme"),
                ("F11", "Toggle scenery"),
                ("Esc", "Back or roll up window"),
            ]
        ):
            ui.text(c, 263, 67 + 15 * i, key, "accent", bold=True)
            ui.text(c, 342, 67 + 15 * i, what, "text")
        button("close", "OK", (399, 178, 451, 194), "default")
    elif page == "about":
        panel = window("About", 188)
        hits["github"] = about(c, portrait, fit(version, 123), lit == "github")
        button("close", "OK", (399, 160, 451, 176), "default")
    else:
        raise ValueError(page)
    return c, panel, hits, default


def desktop(menu, lit, installed, busy):
    c = np.full((ui.H, ui.W), BLANK, np.uint8)
    ui.lettering(c)
    places = ui.menu_bar(c, menu)
    hits = {
        key: (x, 0, {"dome": 25, "File": places["Help"] - 1, "Help": 102}[key], 17)
        for key, x in places.items()
    }
    hits["theme"] = (450, 0, 479, 18)
    drop = None
    if menu:
        rows = MENUS[menu]
        if menu == "File" and not installed:
            rows = [
                ("Choose Image…", "choose", ""),
                ("Settings…", "settings", ""),
                None,
                ("Quit", "quit", ""),
            ]
        if menu == "Help":
            rows = [("Where to find the game image", "help", ""), *rows]
        disabled = {"play", "choose", "files"} if busy else set()
        title = next((row[0] for row in rows if row and row[1] == lit), None)
        x = places[menu]
        right = ui.dropdown(
            c,
            x,
            [None if not r else (r[0], r[2]) for r in rows],
            title,
            disabled={row[0] for row in rows if row and row[1] in disabled},
        )
        y = ui.BAR + 2
        for row in rows:
            if row and row[1] not in disabled:
                hits[row[1]] = (x + 1, y, right - 1, y + ui.ITEM - 1)
            y += ui.ITEM if row else ui.RULE
        drop = (x, ui.BAR, right + 1, y + 3)
    return c, hits, drop
