"""Pixel cels for the optional cavern door, gate and loose-floor dust."""

from dataclasses import dataclass


# Bottom-aligned, drawn from the impact out. A bright broken crest rolls out
# over a denser shadow. The tail loses whole clusters as the stone settles.
STONE_ROLL = (
    (0, ("    222", "  22332221", " 222222222211", "12211222112111", "11111  111  11")),
    (1, ("     222", "   2232221", " 222222221121", "112211122221111", " 111    1111  1")),
    (3, ("      22", "    222221", "   221122221", " 1211   122211", " 11       1111")),
    (5, ("      21", "    221 221", "   211   12211", "  11       111")),
    (7, ("        2", "     211  21", "   11      111")),
    (8, ("       11", "     1     11")),
    (9, ("            1",)),
)
LOW_RIM = (
    (0, ("  2222", " 22232221", "1112221111")),
    (1, ("    222", "  2222221", "11211 1211")),
    (3, ("     22", "   221 221", "  11    111")),
    (5, ("      21", "    11   11")),
    (6, ("      1   1",)),
)
FINE_RIM = (
    (0, (" 22", "11221")),
    (1, ("  22", " 11 11")),
    (2, ("   21", " 1   1")),
    (3, ("     1",)),
)
# The fracture under the middle of a slab opens in two uneven tongues.
# The dust line breaks up sideways while the two heavier chips skip past.
FRACTURE = (
    (0, ("    22", "   2222122", "12222112221", " 111    111")),
    (0, ("    222", "   223221 22", "1122111222221", " 11      1111")),
    (1, ("     22     2", "   22221   222", " 1111221  11221", "      11     11")),
    (2, ("      2", "    2211    21", "   111     1211")),
    (3, ("     11      2", "    1       11")),
    (4, ("      1       1",)),
)
# The sill drives a flat tongue towards the viewer. Keep one side attached
# past the crest so it never reads as a row of little rings.
SILL = (
    (0, ("  222", "12222221", " 112111")),
    (0, ("   222", " 22222211", " 112211 11")),
    (0, ("    22", "   22211", " 11 1211 1")),
    (1, ("     21", "   1 111  1")),
    (1, ("      11  1",)),
)


@dataclass(frozen=True)
class DustStroke:
    x: int
    y: int
    side: int
    frames: tuple
    delay: int = 0
    forward: bool = False

    def pixels(self, age):
        tick = age - self.delay
        if not 0 <= tick < len(self.frames):
            return
        offset, drawing = self.frames[tick]
        floor = self.y + (tick if self.forward else 0)
        for v, line in enumerate(drawing, 1 - len(drawing)):
            for u, ink in enumerate(line):
                if ink != ' ':
                    yield self.x + self.side * (u + offset), floor + v, int(ink)


@dataclass(frozen=True)
class StoneChip:
    x: int
    y: int
    dx: float
    lift: float
    delay: int

    def pixels(self, age):
        t = age - self.delay
        if t < 0:
            return
        fall = t * (.45 * t - self.lift)
        if fall > 2:
            return
        x, y = self.x + round(self.dx * t), self.y + round(min(0, fall))
        yield x, y, 3 if t < 2 else 2 if fall < -1 else 1
        if t < 3:
            yield x - (1 if self.dx > 0 else -1), y + 1, 1


class StoneImpact:
    """The near and far feet follow the actual painted stone in perspective."""

    def __init__(self, thud, hard, rng):
        self.kind = thud.kind
        self.age = 0
        chips = ()
        left, right = thud.left, thud.right
        near, far = thud.left_floor, thud.right_floor
        if thud.forward:
            # The panel closes inside the doorframe, four pixels back from
            # the threshold. In front the powder comes between the two jambs.
            left, right, sill = left - 10, right - 8, near - 4
            rim = LOW_RIM if hard else FINE_RIM
            strokes = (
                DustStroke(left, sill + 1, -1, rim),
                DustStroke(right, sill, 1, FINE_RIM),
                DustStroke(left + 9, sill + 1, 1, SILL, forward=True),
                DustStroke(right - 4, sill + 1, -1, SILL, delay=1, forward=True),
            )
            if hard:
                strokes += (DustStroke(left + 23, sill + 1, 1, LOW_RIM, forward=True),)
        elif thud.slab:
            # The front of the upright slab meets the near floor lower than
            # its narrow rear corner. Both strokes travel out of the silhouette.
            strokes = (
                DustStroke(left, near + 3, -1, STONE_ROLL if hard else FINE_RIM),
                DustStroke(right - 5, far - 3, 1, LOW_RIM if hard else FINE_RIM),
            )
        else:
            # The largest piece of rubble sits towards the viewer on the left,
            # with a broken, receding ridge on the right. Two chips skip free.
            strokes = (
                DustStroke(left, near + 7, -1, STONE_ROLL),
                DustStroke(right - 4, far - 7, 1, LOW_RIM),
                DustStroke(left + 46, near + 1, 1, FRACTURE, delay=1, forward=True),
            )
            chips = (
                StoneChip(left + 1, near + 6, -rng.uniform(1.7, 2.2), 3.2, 0),
                StoneChip(right - 5, far - 7, rng.uniform(1.2, 1.8), 2.4, 1),
            )
        self.sources = strokes + chips
        self.left = min(s.x for s in strokes) - 25
        self.right = max(s.x for s in strokes) + 26
        self.top = min(s.y for s in strokes) - 10
        self.bottom = max(s.y for s in strokes) + 7
        self.life = max(s.delay + len(s.frames) for s in strokes)
        if chips:
            self.life = max(self.life, 9)

    def advance(self):
        self.age += 1

    @property
    def alive(self):
        return self.age <= self.life


# Local positions of grains on the newly exposed lip, with drift and delay.
SLAB_SEAM = ((3, 10, 1, 1), (6, 8, 1, 2), (52, 4, -1, 2), (50, 5, -1, 4))
# Two stone sockets beneath the horizontal grille of the carpet chamber.
BAR_SOCKETS = ((0, 0, 1, 0), (2, 1, 1, 2), (85, 4, -1, 1))


@dataclass
class SeamGrit:
    x: int
    y: int
    grains: tuple
    age: int = 0

    def pixels(self):
        for u, v, side, delay in self.grains:
            tick = self.age - delay
            if 0 <= tick < 5:
                x = self.x + u + side * (tick // 2)
                y = self.y + v + (tick * (tick + 1)) // 2
                yield x, y, 2 if tick < 3 else 1
                if tick < 2 and delay != 2:
                    yield x + side, y + 1, 1
