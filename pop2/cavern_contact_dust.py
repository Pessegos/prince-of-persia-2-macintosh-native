"""Hand-drawn contact dust for the optional cavern atmosphere, in scene pixels."""

from dataclasses import dataclass, field

import numpy


# Read from the shoe outwards. The lowest row sits on the walking line.
# 1 is the broken shadow of the rim, 2 the body, 3 a lit facet.
HEEL = (
    ("   32", " 223221", "1122111"),
    ("     32", "   22221", " 1121  11"),
    ("       2", "    21 21", "  11    1"),
    ("         1", "     1   1"),
)
SLIDE = (
    ("     32", " 22232221", "1112211111"),
    ("        32", "   2221 222", "  11 11  111"),
    ("          22", "     21    21", "   11       1"),
    ("             1", "       1     1"),
)
FALL = (
    ("     32", "   22322", "  23322221", " 222112221", "11122111111"),
    ("        32", "      23222", "    22212221", "  2211  221221", " 111    211111"),
    ("          32", "        22221", "      221  221", "   121     1221", "   11       111"),
    ("             2", "         22   21", "      121     221", "     11        11"),
    ("               2", "           21   1", "       1        11"),
    ("            1     1",),
)


class ShoeDust:
    """A low directional scuff and individual chips that arc back onto the shelf."""

    def __init__(self, thud, rng):
        self.kind = thud.kind
        style = self.kind.contact
        self.sides = (thud.only,) if thud.only else (-1, 1)
        self.origins = [(thud.left if side < 0 else thud.right,
                         thud.left_floor if side < 0 else thud.right_floor) for side in self.sides]
        # On a heavy impact the rim opens over two ticks, while the flying
        # grit keeps moving on every tick.
        self.frames = {'heel': HEEL, 'slide': SLIDE, 'fall': FALL, 'tap': ()}[style]
        self.phases = (0, 1, 1, 2, 2, 3, 4, 5) if style == 'fall' else tuple(range(len(self.frames)))
        self.age = 0
        # The two fans of a heavy impact break apart at different distances.
        self.offset = rng.randrange(2)
        self.leading_rim = rng.randrange(len(self.sides)) if style == 'fall' else 0
        sides = numpy.repeat(self.sides, self.kind.lobes)
        self.x = numpy.repeat([x for x, _ in self.origins], self.kind.lobes).astype(float)
        self.x += sides * [rng.uniform(0, 3) for _ in sides]
        self.floor = numpy.repeat([y for _, y in self.origins], self.kind.lobes)
        self.y = self.floor + numpy.array([rng.uniform(-1, 0) for _ in sides])
        force = {'heel': 0.75, 'slide': 1.15, 'fall': 0.85 + (self.kind.lobes - 4) * 0.24, 'tap': 0.45}[style]
        self.dx = sides * [force * rng.uniform(.7, 2.0) for _ in sides]
        self.dy = -numpy.array([force * rng.uniform(.9, 2.5) for _ in sides])
        self.life = numpy.array([rng.randint(4, 7) for _ in sides])
        self.left = min(x for x, _ in self.origins) - 24
        self.right = max(x for x, _ in self.origins) + 24
        self.top = min(self.floor) - 12
        self.bottom = max(self.floor) + 2

    def advance(self):
        self.age += 1
        self.x += self.dx
        self.y = numpy.minimum(self.floor, self.y + self.dy)
        self.dx *= .83
        self.dy += .65

    @property
    def alive(self):
        return self.age < max(len(self.phases) + 1, self.life.max())

    def pixels(self):
        tick = max(0, self.age - 1)
        if tick < len(self.phases):
            phase = self.phases[tick]
            for i, (side, (x, y)) in enumerate(zip(self.sides, self.origins)):
                frames = SLIDE if self.kind.contact == 'fall' and i != self.leading_rim else self.frames
                if phase >= len(frames):
                    continue
                drawing = frames[phase]
                advance = (self.offset + i) % 2 if phase else 0
                if self.kind.contact == 'fall':
                    advance += min(5, tick)
                for v, line in enumerate(drawing, 1 - len(drawing)):
                    for u, ink in enumerate(line):
                        if ink != ' ':
                            yield x + side * (u + advance), y + v, int(ink)
        for i, (x, y, life) in enumerate(zip(self.x, self.y, self.life)):
            if self.age < life:
                shade = 2 if self.age < life - 2 else 1
                if self.age <= 2 and i % 3 == 0:
                    shade = 3
                yield round(x), round(y), shade


@dataclass
class EdgeGrit:
    """Three fragments flake off once, into the free space on the Prince's side."""
    x: int
    y: int
    side: int
    age: int = 0

    def pixels(self):
        for offset, speed, delay, life in ((3, 2.45, 0, 8), (1, 1.65, 1, 6), (5, 2.05, 2, 6)):
            t = self.age - delay
            if 0 <= t < life:
                x = self.x + self.side * (offset + round(speed * t))
                y = self.y + round(.58 * t * t - .35 * t)
                shade = 2 if t < life - 2 else 1
                yield x, y, 3 if t < 2 else shade
                if delay != 1 and t < 5:
                    yield x - self.side, y + 1, 2


# The tunic brushes a short vertical strip of stone. The powder sticks to
# the face for a beat, spreads into the opening, then separates and drops.
# Each frame gives the outward and downward offsets of its upper inside pixel.
WALL_BRUSH = (
    (0, -2, ("2", "21", "1")),
    (0, -3, (" 1", "22", " 21", "  1")),
    (0, -2, (" 1", " 22", "  21", "", " 1")),
    (1,  0, (" 1", "  21", "    1")),
    (2,  3, ("   1", "    1")),
    (3,  7, ("    1",)),
    (4, 12, ()),
)

BOOT_BURST = (
    (0, -2, ("2", "232", "2211", "1")),
    (0, -2, (" 21", "2221", " 23221", "  121")),
    (1, -2, ("  2", " 221 1", "  12221", "     11")),
    (2, -1, ("   1", "   21  1", "       21")),
    (3,  1, ("   1", "        1")),
    (4,  4, ("        1",)),
    (5,  8, ()),
    (6, 12, ()),
)


@dataclass
class WallDust:
    x: int
    y: int
    side: int
    age: int = 0
    brush_from: tuple[int, int] | None = field(default=None, kw_only=True)

    def powder(self, width, height):
        """A veil released along the brushed face, at room resolution."""
        if self.age == 0 or self.brush_from is None:
            return None
        start_x, start_y = self.brush_from
        span = self.y - start_y
        if span <= 0:
            return None
        left = max(0, min(start_x, self.x) - 32)
        right = min(width, max(start_x, self.x) + 33)
        top = max(0, start_y - 12)
        bottom = min(height, self.y + 33)
        if left >= right or top >= bottom:
            return None
        rows, columns = numpy.ogrid[top:bottom, left:right]
        density = numpy.zeros((bottom - top, right - left))
        # Each pocket follows a different part of the rock. The upper dust
        # releases first; the folds widen, sag and lose their edges in the air.
        for along, outward, radius, length, weight in self.pockets:
            t = self.age - .85 * along
            if t < 0:
                continue
            strength = numpy.interp(t, (0, 1, 2, 3, 5, 7), (.23, .79, 1, .9, .45, 0))
            drift = t * (.35 + .10 * radius + .22 * outward)
            cx = start_x + along * (self.x - start_x) + self.side * (outward + drift)
            cy = start_y + along * span + (.21 + .12 * along) * t * t
            dy = rows - cy
            # A fold curls away from a projecting facet; its tail stays closer
            # to the wall. The ripple moves with the powder as it settles.
            curl = .95 * numpy.sin(dy * .54 + along * 9) + .55 * numpy.sin(dy * .97)
            across = (columns - cx) * self.side - .22 * dy - curl
            r2 = (across / (radius + .38 * t)) ** 2 + (dy / (length * span + .3 * t)) ** 2
            density += weight * strength * numpy.maximum(0, 1 - r2) ** 2
        return (left, top, right, bottom), numpy.minimum(density, .56)

    def advance(self):
        self.age += 1
        return self if self.age < len(self.frames) else None

    def pixels(self):
        dx, dy, drawing = self.frames[self.age]
        for row, line in enumerate(drawing):
            for column, shade in enumerate(line):
                if shade != ' ':
                    yield self.x + (dx + column) * self.side, self.y + dy + row, int(shade)


@dataclass
class WallScuff(WallDust):
    frames = WALL_BRUSH
    # Fraction down the face, offset towards the opening, half-width, relative
    # half-height, opacity. Narrow gaps leave the rock showing between folds.
    pockets = ((.12, -1, 2.6, .16, .25), (.29, 0, 3.7, .24, .33),
               (.52, -2.6, 4.2, .24, .33), (.70, -.5, 4.5, .22, .37), (.94, 2.4, 6.8, .26, .44))
    # Position of the toe before his legs swing in, consumed on the first swing.
    catch_toe_x: int | None = None


class BootStrike(WallDust):
    frames = BOOT_BURST
    pockets = ((.06, 1.5, 5.2, .19, .39), (.23, -1.6, 4.2, .22, .37),
               (.44, 1.3, 5.8, .23, .35), (.57, 4.7, 6.1, .20, .36),
               (.74, 3.3, 5.4, .23, .32), (.90, 0, 5.9, .18, .45), (.99, 3.8, 8.1, .16, .48))

    def pixels(self):
        yield from super().pixels()
        for start_y, speed, lift, gravity, life in ((-1, 2.55, 2.35, .43, 8), (2, 1.12, .70, .52, 7)):
            if self.age >= life:
                continue
            t = self.age
            x = self.x + self.side * (2 + round(t * speed))
            y = self.y + start_y + round(t * (gravity * t - lift))
            shade = 3 if t < 3 else 2
            yield x, y, shade if t < life - 2 else 1
            if t < 5:
                yield x - self.side, y + 1, 2
