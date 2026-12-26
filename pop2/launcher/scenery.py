"""Reversible scenery mode within the launcher's existing window."""

from PIL import Image, ImageDraw

from . import widgets
from .harbour import TICK, ease

LENGTH = 24  # 480 ms, both ways
TARGET = (410, 7, 416, 11)  # four corners in the bar
INK = (255, 245, 214)
BOUNDS = (401, 0, 425, widgets.BAR - 1)
HOVER_STEP = 0.026

# (horizontal radius, vertical radius, arm, centre mark).
# A tiny press, then a short opening to receive the three shrinking outlines.
POSES = {
    -5: (5, 3, 3, 0),
    -4: (7, 5, 4, 0),
    -3: (7, 5, 4, 0),
    -2: (7, 4, 4, 0),
    -1: (6, 4, 4, 0),
    1: (6, 4, 4, 0),
    2: (7, 5, 4, 0),
    3: (8, 6, 4, 0),
    4: (8, 6, 4, 0),
    5: (8, 6, 4, 0),
    6: (8, 6, 4, 0),
    7: (8, 6, 4, 1),
    8: (7, 5, 4, 1),
    9: (6, 5, 3, 2),
    10: (5, 4, 3, 2),
    11: (4, 3, 2, 3),
    12: (3, 3, 1, 4),
    13: (0, 0, 0, 5),
    14: (0, 0, 0, 5),
    15: (0, 0, 0, 4),
    16: (0, 0, 0, 3),
    17: (0, 0, 0, 2),
    18: (0, 0, 0, 1),
}


def button(c, k):
    if k == 0:
        edge = ("####    ####", "##        ##", "#          #")
        widgets.sprite(c, 407, 5, edge + ("",) * 3 + edge[::-1], {"#": "accent"})
        return
    if k not in POSES:
        return
    w, h, n, mark = POSES[k]
    ink = widgets.I
    cx, cy = 413, 9
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = cx + sx * w, cy + sy * h
            for j in range(n):
                c[y, x - j * sx] = ink["accent"]
            for j in range(min(n, 3)):
                c[y - j * sy, x] = ink["accent"]
            if n > 2:
                c[y - sy, x - sx] = ink["accent"]
    if k in (-2, -3):
        for sx in (-1, 1):
            for sy in (-1, 1):
                c[cy + h * sy, cx + sx * (w + 2 + k)] = ink["accent_lo"]
    if mark:
        # The little ornament has the same diamond as the title.
        r = min(2, mark - 1)
        for v in range(-r, r + 1):
            half = r - abs(v)
            c[cy + v, cx - half : cx + half + 1] = ink["accent"]
        if mark >= 3:
            c[cy, cx] = ink["gold_hi"]
        if mark >= 4:
            for a in range(3, mark):
                for sign in (-1, 1):
                    c[cy, cx + a * sign] = c[cy + a * sign, cx] = ink["accent_lo"]


def zoom(frame, source, tick, cutoff):
    # Three outlines retrace the same path in both directions. The last
    # outline meets the four corners before the bar slides away.
    if tick >= 13:
        return
    glass = Image.new("RGBA", frame.size)
    draw = ImageDraw.Draw(glass)
    for lag, weight in ((3, 0.26), (1.5, 0.57), (0, 1.0)):
        p = (tick - 1 - lag) / 11
        if not 0 <= p <= 1:
            continue
        v = 1 - (1 - p) ** 1.35
        u = v * (1.55 - 0.55 * v)
        x, y, r, b = [
            round(a + (z - a) * (v if j % 2 else u))
            for j, (a, z) in enumerate(zip(source, TARGET))
        ]
        rect = (2 * x, 2 * y, 2 * r + 1, 2 * b + 1)
        alpha = round(255 * weight * ease(tick, 0, 2) * (1 - ease(tick, 9, 13)))
        if not alpha:
            continue
        # A fine dark edge keeps the warm outlines visible on daylight clouds.
        draw.rectangle(
            (rect[0] + 1, rect[1] + 1, rect[2] + 1, rect[3] + 1),
            outline=(7, 12, 28, round(alpha * 0.56)),
            width=2,
        )
        draw.rectangle(rect, outline=(*INK, alpha), width=2)
    # The window retreats behind the menu bar, leaving the glyph clear.
    glass.paste((0, 0, 0, 0), (0, 0, frame.width, cutoff))
    frame.alpha_composite(glass)


class Scenery:
    """Independent clocks for the four corners and the desktop transition."""

    def __init__(self):
        self.active = False
        self.source = None
        self.started = 0.0
        self.origin = 0.0
        self.hovered = False
        self.hover_origin = 0.0
        self.hover_start = 0.0

    def hover_phase(self, now):
        elapsed = max(0.0, (now - self.hover_start) / HOVER_STEP)
        if self.hovered:
            return min(4.0, self.hover_origin + elapsed)
        return max(0.0, self.hover_origin - elapsed)

    def hover(self, active, now):
        if self.hovered == active:
            return False
        self.hover_origin = self.hover_phase(now)
        self.hover_start = now
        self.hovered = active
        return True

    def phase(self, now):
        elapsed = max(0.0, (now - self.started) / TICK)
        if self.active:
            return min(LENGTH, self.origin + elapsed)
        return max(0.0, self.origin - elapsed)

    def moving(self, now):
        return self.phase(now) != (LENGTH if self.active else 0)

    def toggle(self, now, source):
        self.origin = self.phase(now)
        if not self.origin:
            self.source = source
        self.started = now
        self.hovered = False
        self.hover_origin = 0.0
        self.active = not self.active

    def deadline(self, now, other):
        phase = self.phase(now)
        if phase != (LENGTH if self.active else 0):
            direction = 1 if self.active else -1
            return min(other, now + abs(round(phase) + direction - phase) * TICK)
        step = self.hover_phase(now)
        if step != (4.0 if self.hovered else 0.0):
            direction = 1 if self.hovered else -1
            return min(other, now + abs(round(step) + direction - step) * HOVER_STEP)
        return other

    def draw(self, scene, layer, tick, window, inks):
        """Reveal the unaltered animated harbour under the desktop."""

        def band(box, weight):
            if weight <= 0:
                return
            ink = layer.crop(box)
            if weight < 1:
                ink = Image.blend(scene.crop(box), ink, weight)
            scene.paste(ink, box)

        # The bar, title, subtitle and footer leave at different rates.
        # Keep the moving ornament on the two-pixel grid.
        slide = 2 * round(19 * ease(tick, 12, LENGTH))
        if slide < 38:
            scene.paste(layer.crop((0, slide, 960, 38)), (0, 0))
        band((0, 108, 480, 144), 1 - ease(tick, 3, 18))
        band((0, 146, 480, 176), 1 - ease(tick, 1, 14))
        band((0, 558, 480, 600), 1 - ease(tick, 1, 15))
        span = 2 * round(6 + 28 * (1 - ease(tick, 2, 15)))
        band((248 - span, 178, 250 + span, 194), 1 - ease(tick, 15, 21))
        if window is not None:
            initial = scene.copy()
            window.draw(initial, *inks)
            scene = Image.blend(initial, scene, ease(tick, 0, 3))
        zoom(scene, self.source, tick, 38 - slide)
        return scene
