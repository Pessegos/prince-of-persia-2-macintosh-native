"""One passing gull and the occasional silver fish at the open pier."""

import math
import random
from functools import cache

from pop2.harbor_water import NEAR


PIER = 15
PERIOD = 444
FLIGHT = 134
LEAPS = (150, 308)

# Dark primaries, shaded wing, sunlit feathers and a warm tip to the bill.
GULL = ((43, 62, 92), (70, 99, 145), (140, 164, 190),
        (195, 207, 212), (246, 240, 218), (217, 153, 66))
# Each pair of wings is pinned to the same point on the back. The
# far wing leads the near one on the upstroke. Fold at the wrist on
# recovery, then open into a long shallow glide.
WINGS = (
    ((-11, -4, ('01', '.12332', '...23332', '......232', '........22')),
     (-1, -3, ('......344443210', '...344443321', '.3444321', '3421', '21'))),
    ((-10, -6, ('0', '.1', '..232', '...3332', '.....332', '.......22', '.........2')),
     (-1, -6, ('.........10', '.......341', '.....34432', '....44432', '..34431', '.34421', '3421', '21'))),
    ((-7, -9, ('0', '01', '.1', '.22', '..32', '...32', '...332', '....332', '.....22', '......2')),
     (-1, -10, ('.......0', '......01', '.....132', '....2332', '...3443', '...4432',
                '..4442', '..4431', '.3432', '.3421', '332', '21'))),
    ((-10, -2, ('01122332', '....122332', '........22')),
     (-1, -1, ('...3444433321', '344443333221100', '332221', '21'))),
    ((-9, 0, ('......222', '...23332', '.1221', '01')),
     (-1, 0, ('34432', '23444332', '..12333321', '.....1222110', '..........10'))),
    ((-7, 0, ('.....22', '...233', '..232', '.12', '.1', '0')),
     (-1, 0, ('3442', '23443', '.23443', '..12332', '....1221', '......210', '........0'))),
    ((-8, -2, ('..232', '.212332', '01..1222')),
     (-1, -1, ('..34432', '344433221', '2321..2210', '.........10'))),
    ((-10, -5, ('01', '.122', '...233', '.....332', '......232', '........22')),
     (-1, -2, ('.....344433221', '..344433321100', '344321', '221'))),
)
BEAT = (1, 2, 2, 1, 3, 4, 5, 5, 4, 6, 1, 0)
CLIMB_BEATS = (85, 98)


def stamp(dots, x, y, rows, inks):
    for j, row in enumerate(rows):
        for i, key in enumerate(row):
            if key != '.':
                dots[x + i, y + j] = inks[int(key)]


@cache
def gull_pose(index):
    back, front = WINGS[index]
    dots = {}
    stamp(dots, *back, GULL)
    stamp(dots, -7, -1, ('...44', '55140444433344', '...3444433211', '.....2211'), GULL)
    stamp(dots, *front, GULL)
    return tuple((x, y, ink) for (x, y), ink in dots.items())


def flight(age, height):
    """Descend over the open water, take two strokes and climb away."""
    # Stay clear of the high cliffs on the right. The lowest point of
    # the glide is out over the water, with a shorter climb afterwards.
    x = 522 - age * 4
    phase = (age - 91) / (91 if age < 91 else 57)
    y = height + round(24 * (1 + math.cos(phase * math.pi)))
    pose = 7 if 36 <= age < 68 else 0
    for start in (17, *CLIMB_BEATS):
        t = age - start
        if 0 <= t < len(BEAT):
            pose = BEAT[t]
            y += (0, 1, 1, 0, 0, -1, -1, -1, 0, 0, 0, 0)[t]
    for dx, dy, ink in gull_pose(pose):
        yield x + dx, y + dy, ink


# A blue back, a quick silver flash along the flank and a forked tail.
# Draw the descent separately so the belly stays underneath.
SCALES = ((12, 46, 74), (31, 82, 116), (79, 138, 158), (146, 191, 199),
          (207, 222, 209), (247, 235, 192))
FISH = (
    ('.....11', '....203', '...1344', '...2343', '..1234', '..1342', '..231', '2.22', '231', '.232', '...2'),
    ('.......11', '.....1203', '....12344', '...12343', '..12342', '1.2311', '2322', '.231', '..22'),
    ('.....1..', '....1112101', '1..12344443', '2122334331', '.233311', '.221', '...2'),
    ('.....11', '2...11121101', '221233444443', '.3344443311', '232.221', '1'),
    ('......11', '2...112211101', '1322334555443', '.32323444431', '23....121', '1'),
    ('22...11', '.231112111', '.323334443101', '23.123344443', '.....123331', '.......1'),
    ('..2', '1.22..11', '2322112111', '...233342301', '....12344443', '......11233'),
    ('...2', '1222', '..232.1', '....1211', '....23311', '.....234201', '......13443', '........13'),
    ('...2', '.122', '...32', '..2221', '....2311', '....1231', '.....2341', '.....13401', '......1343', '........1'),
)
TURN = (0, 0, 1, 1, 2, 3, 4, 5, 6, 7, 7, 8, 8)


@cache
def fish_pose(index):
    rows = FISH[index]
    dots = {}
    stamp(dots, -(max(map(len, rows)) // 2), -(len(rows) // 2), rows, SCALES)
    return tuple((x, y, ink) for (x, y), ink in dots.items())


@cache
def splash(age, landing):
    """The small launch ring and a broader broken lip on re-entry."""
    dots = {}
    radius = 3 + age + age // 2
    for dx in range(-radius, radius + 1):
        height = round((1 + age / 5) * math.sqrt(1 - (dx / radius) ** 2))
        for side in (-1, 1):
            if (dx - age // 2 + side * 4) % 13 < age // 2 + 2 + (side < 0):
                continue
            tone = max(1, 3 - age // 5 - (side < 0) - (not landing))
            if side > 0 and age < 8:
                dots[dx, height + 1] = NEAR[0]
            dots[dx, height * side] = NEAR[tone]
    if age < 4:
        rim = (('3....4', '.43233', '1234321'), ('4.....3', '32..342', '.22321'),
               ('.3...2', '..2321'), ('..121',))[age]
        stamp(dots, -3, 1 - len(rim), rim, NEAR)
    for vx, lift in ((-1, 5), (2, 6), (1, 3)) if landing else ((-1, 4), (1, 2)):
        if 0 < age < lift:
            x = vx * age
            y = -round(0.7 * age * (lift - age))
            dots[x, y] = NEAR[4 if age <= 2 else 3]
            if age < 3:
                dots[x, y + 1] = NEAR[2]
    return tuple((x, y, ink) for (x, y), ink in dots.items())


def leap(age, centre, surface, direction):
    """A low arc between the piles. Clip the snout and tail at the waterline."""
    if age < len(TURN):
        x = centre + direction * (age - 6) * 5
        lift = round(0.64 * age * (12 - age))
        # A broken sliver of reflected shade under the airborne fish.
        for dx in (-3, -2, -1, 1, 2):
            yield x + dx, surface + 2 + lift // 4 + int(dx > 0), NEAR[0]
        for dx, dy, ink in fish_pose(TURN[age]):
            if dy <= lift:
                yield x + direction * dx, surface - lift + dy, ink
    for t, offset, landing in ((age, -30, False), (age - 12, 30, True)):
        if 0 <= t < (16 if landing else 10):
            for dx, dy, ink in splash(t, landing):
                yield centre + direction * (offset + dx), surface + dy, ink


class PierWildlife:
    """One clock for the whole crossing, including time spent off screen."""

    def __init__(self, seed, attempt):
        rng = random.Random(f'{seed}:pier-life:{attempt}')
        self.phase = rng.randrange(PERIOD)
        self.height = rng.randrange(39, 50)
        self.centre = rng.randrange(195, 310)
        self.surface = rng.randrange(303, 331)
        self.direction = rng.choice((-1, 1))
        self.glide = rng.randrange(64, 78)
        self.gull_phase = None

    def arrive(self, tick, from_market):
        """Frame the first crossing once, independently of room preloading."""
        if self.gull_phase is not None:
            return
        self.gull_phase = self.phase
        if not from_market:
            return

        # The chase crosses the pier in about 44 ticks. Start in mid-glide
        # and place the wingbeats either side of any airborne fish.
        glide = self.glide
        phase = (tick + self.phase) % PERIOD
        for start in LEAPS:
            until = start - phase
            if -len(TURN) < until < 20:
                glide = min(glide, CLIMB_BEATS[0] - until - len(TURN))
            elif until >= 20:
                glide = max(glide, CLIMB_BEATS[-1] + len(BEAT) - until)
        self.gull_phase = (glide - tick) % PERIOD

    def pixels(self, tick):
        cycle, age = divmod(tick + self.phase, PERIOD)
        bird = age if self.gull_phase is None else (tick + self.gull_phase) % PERIOD
        if bird < FLIGHT:
            yield from flight(bird, self.height)
        for i, start in enumerate(LEAPS):
            t = age - start
            if 0 <= t < 28:
                centre = 195 + (self.centre - 195 + 43 * cycle + 61 * i) % 115
                surface = 303 + (self.surface - 303 + 11 * cycle + 16 * i) % 28
                direction = self.direction if (cycle + i) % 2 else -self.direction
                yield from leap(t, centre, surface, direction)
