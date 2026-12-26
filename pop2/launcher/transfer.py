"""Disk, folder and live import progress controls."""

from math import sin, pi
import numpy as np
from . import widgets as ui
from pop2.asset_import import STAGES, stage_progress


I = ui.I
X, R = ui.X0, ui.X1
TICK = 80
CYCLE = 20
DONE = len(STAGES)
LABELS = dict(
    (key, label.replace("the music", "music").replace("the demo", "demo"))
    for key, label, _ in STAGES
)
# This row covers both the source image and a repeat import's file checks.
LABELS["image"] = "Checking game files"


def transfer(frame, p):
    """The metal shutter slides aside, a file leaves, the folder takes it."""
    c = np.full((42, 168), I["face"], np.uint8)
    done = frame == CYCLE

    def rect(l, t, r, b, key):
        c[t : b + 1, l : r + 1] = p[key] if key in p else I[key]

    def paper(x, y, mark):
        # Folded corner and two blue lines on a cream sheet.
        rect(x, y, x + 10, y + 13, "k")
        rect(x + 1, y + 1, x + 9, y + 12, "w")
        for j in range(4):
            rect(x + 7 + j, y + j, x + 10, y + j, "k")
            rect(x + 8 + j, y + j, x + 10, y + j, "face")
        rect(x + 7, y + 1, x + 7, y + 3, "m")
        rect(x + 8, y + 2, x + 8, y + 3, "m")
        rect(x + 2, y + 5, x + 6, y + 5, mark)
        rect(x + 2, y + 7, x + 8, y + 7, "m")
        rect(x + 2, y + 9, x + 7, y + 9, "m")

    # The disk stays recognisable while its shutter moves across the slot.
    x = 9
    y = 7 - (1 if 3 <= frame <= 8 else 0)
    rect(x + 2, 37, x + 29, 37, "rule")
    rect(x, y, x + 28, y + 28, "k")
    rect(x + 1, y + 1, x + 27, y + 27, "b")
    rect(x + 1, y + 1, x + 1, y + 26, "c")
    rect(x + 1, y + 1, x + 5, y + 1, "c")
    for j in range(3):
        rect(x + 26 + j, y + j, x + 28, y + j, "k")
        rect(x + 27 + j, y + j, x + 28, y + j, "face")
    rect(x + 5, y, x + 23, y + 11, "k")
    rect(x + 6, y + 1, x + 22, y + 10, "s")
    rect(x + 17, y + 1, x + 20, y + 9, "k")
    rect(x + 18, y + 3, x + 19, y + 8, "m")
    shift = (0, 1, 3, 5, 5, 5, 5, 5, 4, 2, 1)[frame] if frame < 11 else 0
    v = x + 9 - shift
    rect(v, y + 1, v + 12, y + 10, "m")
    rect(v + 1, y + 1, v + 11, y + 9, "l")
    rect(v + 1, y + 1, v + 1, y + 9, "w")
    rect(v + 8, y + 1, v + 10, y + 7, "k")
    if shift:
        rect(x + 18, y + 6, x + 19, y + 6, "w")
    rect(x + 4, y + 14, x + 24, y + 28, "k")
    rect(x + 5, y + 15, x + 23, y + 27, "w")
    rect(x + 5, y + 15, x + 23, y + 16, "c")
    for j, length in enumerate((14, 14, 9)):
        rect(x + 7, y + 19 + 3 * j, x + 6 + length, y + 19 + 3 * j, "m")
    rect(x + 1, y + 24, x + 2, y + 25, "k")
    rect(x + 26, y + 24, x + 27, y + 25, "k")

    # A quiet, dotted baseline makes the trajectory legible at 1x.
    for u in range(47, 124, 5):
        rect(u, 24, u, 24, "edge")

    # The back, contents and folded lip are drawn separately so the
    # travelling document actually goes into the folder.
    x = 127
    rect(x + 2, 37, x + 32, 37, "rule")
    rect(x, 12, x + 11, 34, "k")
    rect(x, 15, x + 30, 35, "k")
    rect(x + 1, 13, x + 10, 16, "p")
    rect(x + 1, 16, x + 29, 33, "o")
    rect(x + 2, 17, x + 28, 31, "a")
    rect(x + 4, 15, x + 24, 29, "k")
    rect(x + 5, 16, x + 23, 28, "l")
    rect(x + 7, 17, x + 26, 29, "k")
    rect(x + 8, 18, x + 25, 28, "w")
    if not done and 1 <= frame <= 18:
        u = (frame - 1) / 17
        left = round(27 + 111 * (0.5 - 0.5 * np.cos(pi * u)))
        top = round(16 + 6 * u - 14 * sin(pi * u))
        source = c[:, :38].copy()
        if 6 <= frame <= 14:
            rect(left - 6, top + 6, left - 3, top + 6, "edge")
            rect(left - 4, top + 9, left - 2, top + 9, "stripe")
        paper(left, top, "c")
        c[:, :38] = source
    lip = 20 + (frame in (15, 16, 17)) - (frame in (18, 19))
    for j in range(lip, 36):
        left = x + 1 + (35 - j) // 5
        rect(left, j, left + 29, j, "k")
        if lip < j < 35:
            rect(
                left + 1,
                j,
                left + 28,
                j,
                "p" if j == lip + 1 else "o" if j >= 33 else "y",
            )
            rect(left + 1, j, left + 1, j, "p")
    if done:
        ui.sprite(
            c,
            139,
            23,
            [
                "         #",
                "        ##",
                "       ## ",
                "      ##  ",
                "#    ##   ",
                "##  ##    ",
                " ####     ",
                "  ##      ",
            ],
            {"#": "prim_text"},
        )
    else:
        # A tiny arched entry in the gold folder.
        ui.sprite(
            c,
            140,
            lip + 4,
            (
                "   #   ",
                "  ###  ",
                " ##### ",
                "#######",
                "#  #  #",
                "  ###  ",
                "  # #  ",
            ),
            {"#": "prim_lo"},
        )
    return c


def window(c, expanded):
    bottom = 245 if expanded else 156
    ui.window(c, bottom, "Preparing Game Files")
    ui.well(c, (X, 111, R, 123))
    glyph = (
        ("#######", " ##### ", "  ###  ", "   #   ")
        if expanded
        else ("#   ", "##  ", "### ", "####", "### ", "##  ", "#   ")
    )
    ui.sprite(c, X + 1, 136 + 2 * expanded, glyph, {"#": "accent"})
    ui.text(c, X + 12, 136, "Details", "text")
    if expanded:
        c[154, X : R + 1] = I["rule"]
    return (ui.D0, ui.T0, ui.D1, bottom)


def label(i):
    c = np.full((11, 165), I["face"], np.uint8)
    value = "Game files ready" if i == DONE else LABELS[STAGES[i][0]]
    ui.text(c, 0, 2, value, "text", bold=True)
    return c


def meter(pct):
    c = np.full((11, 191), I["well"], np.uint8)
    end = round(189 * pct / 100)
    if end:
        c[1:10, 1 : 1 + end] = I["prim"]
        c[1, 1 : 1 + end] = I["prim_hi"]
        c[9, 1 : 1 + end] = I["prim_lo"]
        c[2:9, end] = I["prim_lo"]
    return c


def number(pct):
    c = np.full((11, 27), I["face"], np.uint8)
    ui.text(c, 26, 2, str(pct) + "%", "accent", anchor="r")
    return c


def states(stages):
    """Workers overlap. An earlier row can still be active after a later one finishes."""
    result = []
    for key, _, _ in STAGES:
        done, total = stage_progress(stages, key)
        result.append("pending" if not total else "done" if done >= total else "active")
    return tuple(result)


def details(rows):
    c = np.full((80, 199), I["face"], np.uint8)
    for j, (key, _, _) in enumerate(STAGES):
        y = 2 + j * 13
        active = rows[j] == "active"
        done = rows[j] == "done"
        if active:
            c[y - 1 : y + 11] = I["sel"]
        ink = "accent" if done else "text" if active else "dim"
        ui.sprite(c, 3, y, ui.ICONS[key], {"#": ink})
        ui.text(c, 19, y + 1, LABELS[key], "text" if done or active else "dim")
        if done:
            ui.sprite(
                c,
                182,
                y,
                (
                    "       #",
                    "      ##",
                    "     ## ",
                    "    ##  ",
                    "#  ##   ",
                    "####    ",
                    " ##     ",
                ),
                {"#": "accent"},
            )
        elif active:
            ui.text(c, 186, y, "…", "text", anchor="c", bold=True)
    return c
