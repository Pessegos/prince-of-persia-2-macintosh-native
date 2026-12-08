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


# Cels for stone brushed loose against the vertical face. The dull underside
# stays attached to the lit pixel until the fleck breaks up.
WALL_BRUSH = (
    (0, -1, ("2", "11")),
    (0, -1, ("21", " 11")),
    (1,  0, (" 2", "11")),
    (1,  2, (" 1", "  1")),
    (1,  4, (" 1",)),
    (2,  6, ()),
    (2,  8, ()),
)

BOOT_BURST = (
    (0, -1, ("21", "221", "1")),
    (0, -2, (" 2", "2321", " 211")),
    (1, -2, (" 21", "  221", "   11")),
    (2, -1, ("   2", "  11", "     1")),
    (3,  1, ("    11",)),
    (3,  3, ("     1",)),
    (4,  5, ()),
    (4,  8, ()),
)

# The cloth pulls a thin edge down; the heavier boot pushes a little wedge
# outwards. A few dark crumbs carry the movement between the two strokes.
CLOTH_FLAKE = (
    (0, -1, ("1", "21", " 1")),
    (0, -1, ("11", " 21", " 121", "   1")),
    (1,  0, (" 1", " 21", "  11", "    1")),
    (1,  2, (" 1", " 11", "   1")),
    (2,  5, (" 1", "   1")),
)
LEG_SCUFF = (
    (0, -1, ("11", "121", " 11")),
    (0, -1, (" 11", "1221", " 121", "   11", "     1")),
    (1,  0, ("  1", " 121", "  1211", "    11", "      1")),
    (1,  2, ("  1", "  21", "    11", "      1")),
    (2,  4, ("   1", "     1")),
)
WALL_CRUMB = (
    (0, 0, ("1", "11")),
    (0, 1, ("11", " 1")),
    (1, 3, ("1", " 1")),
    (1, 5, (" 1",)),
)


@dataclass
class WallDust:
    x: int
    y: int
    side: int
    age: int = 0
    brush_from: tuple[int, int] | None = field(default=None, kw_only=True)

    def advance(self):
        self.age += 1
        return self if self.age < len(self.frames) else None

    def cel_pixels(self, x, y, cel):
        dx, dy, drawing = cel
        for row, line in enumerate(drawing):
            for column, shade in enumerate(line):
                if shade != ' ':
                    yield x + (dx + column) * self.side, y + dy + row, int(shade)

    def pixels(self):
        yield from self.cel_pixels(self.x, self.y, self.frames[self.age])
        if self.brush_from is None:
            return
        start_x, start_y = self.brush_from
        if start_y >= self.y:
            return
        for along, outward, delay, cels in self.brush:
            tick = self.age - delay
            if 0 <= tick < len(cels):
                x = start_x + round((self.x - start_x) * along) + self.side * outward
                y = start_y + round((self.y - start_y) * along)
                yield from self.cel_pixels(x, y, cels[tick])


@dataclass
class WallScuff(WallDust):
    frames = WALL_BRUSH
    brush = ((.42, -1, 1, CLOTH_FLAKE), (.63, 0, 2, WALL_CRUMB))
    # Position of the toe before his legs swing in, consumed on the first swing.
    catch_toe_x: int | None = None


class BootStrike(WallDust):
    frames = BOOT_BURST
    brush = ((.39, -1, 0, LEG_SCUFF), (.53, 1, 1, WALL_CRUMB), (.76, 0, 2, CLOTH_FLAKE))

    def pixels(self):
        yield from super().pixels()
        # One angular chip carries the kick beyond the toe as the leg recoils.
        # Its longer edge turns away from the light before it drops.
        t = self.age
        if t < 7:
            x = self.x + self.side * (2 + round(1.7 * t))
            y = self.y - 1 + round(t * (.40 * t - 1.65))
            yield x, y, 2 if t < 4 else 1
            if t < 3:
                yield x - self.side, y + 1, 1
