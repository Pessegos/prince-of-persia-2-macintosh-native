"""Optional level-one sea, in whole Macintosh scene pixels and game ticks.

Small travelling crests share a world grid. At each pair of piles a larger
swell catches the timber and leaves a broken arc across the reflection.
The return wave shifts small bands of reflected timber below each foot.
"""

import math
import random
from functools import cache

import numpy

from pop2.harbor import SHIP_ROOM
from pop2.market_cliff import market_cliff
from pop2.terrain import TILE_WIDTH


# The painted sea runs from blue at the horizon to green in the foreground.
# The same inks occur on the carpet and mountains, so colour alone is unsafe.
SEA_INKS = ((32, 96, 160), (32, 96, 144), (0, 96, 128), (0, 96, 112),
            (0, 96, 96), (0, 96, 80), (0, 80, 96), (0, 112, 112), (0, 64, 96))
# Trough, shoulder, reflected sky, crest, a fleck of air.
FAR = ((32, 96, 144), (50, 109, 167), (81, 135, 186), (105, 156, 196))
MIDDLE = ((0, 78, 118), (15, 114, 147), (52, 141, 171), (96, 173, 203))
NEAR = ((0, 64, 96), (0, 116, 124), (40, 146, 155), (85, 177, 186), (160, 210, 221))
# Small print shapes, growing and then folding over to the right.
FLECKS = (
    ('11',),
    ('1121',),
    ('..21..', '11..01'),
    ('..1221...', '11..001.1'),
    ('...12221.....', '111..000111.1'),
    ('....112221.......', '1111...002211..11', '..........00.....'),
    ('.....1122221.........', '11111...00012211...11', '..00.........000.11..'),
    ('......111222221...........', '111111....0001122211...111', '...00...........000.11....'),
    ('.......1112222221..............', '.111111...110000122211......11.', '11...00..........0001111.111..1'),
)
# Depth, horizontal spacing, largest drawing, lateral ticks per pixel,
# ticks per vertical pixel. Rows are staggered and jittered within each band.
SWELLS = ((131, 56, 2, 6, 22), (137, 64, 3, 5, 20), (145, 73, 4, 5, 18),
          (155, 72, 5, 4, 15), (167, 80, 5, 4, 12), (181, 74, 6, 3, 11),
          (195, 91, 6, 3, 10), (209, 98, 6, 3, 9), (226, 95, 6, 3, 8),
          (247, 86, 6, 2, 7), (259, 103, 8, 2, 7), (275, 97, 7, 2, 6),
          (293, 99, 8, 2, 6), (311, 109, 8, 2, 5), (329, 112, 8, 2, 5),
          (349, 101, 8, 2, 5), (361, 127, 7, 2, 5))


def open_water(room, rgb):
    """Eligible pixels in the undisturbed room, including the distant blue."""
    r, g, b = rgb.astype(numpy.int32).transpose(2, 0, 1)
    codes = (r << 16) | (g << 8) | b
    allowed = numpy.isin(codes, [(r << 16) | (g << 8) | b for r, g, b in SEA_INKS], kind='sort')
    y, x = numpy.ogrid[:rgb.shape[0], :rgb.shape[1]]
    if room == 14:
        # The market panorama is a single painting. The sea has two
        # openings, above the quay beside the boat and below its left edge.
        allowed &= ((x < 99) & (y >= 137) & (y < 218)) | ((x < 12) & (y >= 241))
    elif room == 15:
        allowed &= y >= 125 + numpy.maximum(0, x - 292) // 7
    else:
        allowed &= y >= 125
    return allowed


@cache
def fleck(size, mirrored, shine):
    dots = []
    for y, row in enumerate(FLECKS[size]):
        for i, ink in enumerate(row):
            if ink == '.':
                continue
            x = i - len(row) // 2
            lit = ink == '2' and shine is not None and x in (shine, shine + 1)
            shade = 3 if lit else int(ink)
            dots.append((-x if mirrored else x, y, shade))
    return tuple(dots)


def wave_field(origin, width, seed):
    """Permanent cells on both sides of each room seam, including trailing tips."""
    for band, spacing, size, drift, sink in SWELLS:
        inks = FAR if band < 165 else MIDDLE if band < 240 else NEAR
        for cell in range((origin - 64) // spacing, (origin + width + 64) // spacing + 1):
            rng = random.Random(f'{seed}:sea:{band}:{cell}')
            x = cell * spacing - origin + rng.randrange(spacing)
            y = band + rng.randint(-3, 3)
            period = rng.randint(39, 68)
            yield (x, y, size - rng.randrange(2), drift, sink, period,
                   rng.randrange(period), rng.randrange(2) == 0, inks)


def crests(field, tick):
    for x, y, size, drift, sink, period, start, light, inks in field:
        # Shift the next crest only while this patch is flat. Hold its
        # centre on the pixel grid as the reflection runs along the lip.
        cycle, age = divmod(tick + start, period)
        beat = (start + cycle * 5) % 13
        length = period * (8 if beat < 8 else 7) // 10
        if age >= length:
            continue
        peak = length * (4 + beat % 3) // 10
        rise = min(age / peak, (length - age) / (length - peak))
        height = size - (beat in (1, 3, 5, 6, 9))
        index = min(height, round((height + 1) * (1 - (1 - rise) ** 2)))
        cx = x + age // drift + beat - 6
        cy = y + age // sink + beat % 3 - 1
        shine = (age - peak) // 3 - 1 if light and beat % 3 and rise > .7 else None
        for dx, dy, shade in fleck(index, beat % 2, shine):
            yield cx + dx, cy + dy, inks[shade]


# Top of the water against a 28-pixel post, relative to the low point at
# the front. The sides meet the water higher than the middle of the foot.
RIM = (-5, -4, -4, -3, -3, -2, -2, -2, -1, -1, -1, 0, 0, 0,
       0, 0, 0, -1, -1, -1, -2, -2, -2, -3, -3, -4, -4, -5)


# A windward tuft folds against the grain, opens at the middle and
# breaks into two patches. Offsets are relative to the foot of the pile.
FOAM = (
    (-17, -8, ('..44', '34433')),
    (-18, -10, ('..44', '.45444', '3433443', '...3.33')),
    (-19, -11, ('.34..44', '34544554', '.44333444', '33..33..343')),
    (-20, -11, ('...44', '.34454.454', '34333444334', '.3..33..33443', '..........333')),
    (-20, -10, ('..344...44', '.443.344554', '33..33.43344', '......33..3443', '............33')),
    (-21, -8, ('..443....344', '343..3.344.44', '........33..344', '..............33')),
    (-21, -7, ('.343..3..34', '33......33..433', '............33443')),
)
WASH_INKS = NEAR + ((210, 235, 222),)


# After the sixth splash the last jets fall back into the water. Keep
# their cold blues for the few frames before they join the greener sea.
SPRAY = ((0, 67, 108), (32, 96, 144), (75, 116, 168), (112, 176, 240),
         (144, 192, 240), (246, 237, 194))
# Fragments of the crown at the left shoulder, centre and high right jet.
FALLBACK = (
    ('.3...42..', '..43.32.2', '.34233231', '2343454332', '1243332241', '1122131010'),
    ('...2.3...', '.23432.3.', '1234332232', '.112231110'),
    ('..2..', '.33322.2', '11232121'),
    ('.2321.2', '101112'),
    ('122.1',),
)


def entry_ripples(room, water):
    """Each impact keeps its own centre and depth, including simultaneous falls."""
    for entry in water.values():
        if entry.room != room or not 4 <= entry.age < 20:
            continue
        surface = 352 if entry.tumble else 325
        for dx, dy, colour in entry_wash(entry.age):
            yield entry.x + dx, surface + dy, entry.tumble, colour


@cache
def entry_wash(age):
    """The broken rim spreads out around the final splash, then disperses."""
    dots = {}
    t = age - 4
    for ring in range(2):
        a = t - ring * 3
        if not 0 <= a < 16 - 4 * ring:
            continue
        radius = 30 - ring * 12 + 4 * a - a * a // 10
        depth = 7 - ring * 3 + a // 2
        for x in range(-radius, radius + 1):
            h = round(depth * math.sqrt(1 - (x / radius) ** 2))
            for side in (-1, 1):
                # Longer glints on the near lip, less on the shadowed back.
                # Carry gaps outward with the lip, in a different
                # rhythm on each arc. Narrow the lit edges as they fade.
                span = 26 if side > 0 else 19
                shift = (a + 1) // 2 if x < 0 else -(a * 2 // 3)
                gap = (x + 5 * side + 9 * ring + shift) % span
                if gap < 4 + a + 3 * ring or (side < 0 and gap < 8 + a):
                    continue
                y = side * h + int(x > 10)
                lit = 11 <= gap <= 17 and a < 8
                ink = max(1, 3 - (a + 2 * ring) // 5 + lit - (side < 0))
                if a < 8:
                    dots[x, y + 1] = NEAR[0]
                dots[x, y] = NEAR[ink]
    # The outer drops touch down a little later, beyond the first ring.
    for x, y, lag in ((-59, 2, 0), (58, 4, 0), (-37, -2, 1), (44, -3, 2)):
        a = age - 6 - lag
        if 0 <= a < 4:
            for i in range(-2 - a, 3 + a):
                if abs(i) < a:
                    continue
                dots[x + i, y + int(abs(i) < 2)] = SPRAY[3 - min(a, 2)]
    # Three last flecks, one following the high spray on the right.
    for x, y, drift in ((-31, -6, -2), (13, -11, 1), (29, -7, 2)):
        a = age - 6
        if a in (0, 1):
            dots[x + a * drift, y + 5 * a] = SPRAY[5 - 2 * a]
            dots[x + a * drift, y + 5 * a + 1] = SPRAY[2]
    for x, y, lag in ((-21, 4, 0), (-11, 1, 1), (-4, -1, 0), (5, 0, 1),
                      (12, -3, 0), (19, 3, 0)):
        a = age - 6
        if 0 <= a < len(FALLBACK):
            cel = FALLBACK[min(a + lag, len(FALLBACK) - 1)]
            for j, row in enumerate(cel):
                for i, pixel in enumerate(row):
                    if pixel != '.':
                        dx = x - 4 + i + (a if x > 0 else -a)
                        dots[dx, y + j - len(cel)] = SPRAY[int(pixel)]
    return tuple((x, y, ink) for (x, y), ink in dots.items())


def foam(age, offset, put):
    if 1 <= age <= len(FOAM):
        x, y, rows = FOAM[age - 1]
        for j, row in enumerate(rows):
            for i, ink in enumerate(row):
                if ink != '.':
                    put(x + i + offset, y + j, int(ink))
    elif 8 <= age <= 18:
        # The upstream patch eddies left. The longer one follows the
        # receding water across the front of the reflection.
        t = age - 8
        for i in range(5 - t // 2):
            if i != 2:
                put(-21 - t // 2 + i + offset, -6 + t // 2, 3 if t < 4 else 2)
        for i in range(9 - t // 2):
            if i == 3 or (t > 4 and i % 3 == 1):
                continue
            x = -11 + i + t + offset
            y = RIM[x + 14] + t // 2 - 1
            put(x, y, 4 if t < 3 and i in (0, 4, 5) else 3 if t < 6 else 2)


@cache
def receding_arc(t, strength, variation):
    """The surface line and its reflection share one expanding arc."""
    radius = 15 + t * (3 + strength) // 4
    drift = t // (3 + variation)
    arc = []
    for x in range(-radius, radius + 1):
        q = x / radius
        if x > 2 * t - 6 or abs(q) > .96:
            continue
        y = round(1 + (.47 + .06 * strength) * t - (5 + .18 * t) * (1 - math.sqrt(1 - q * q)))
        arc.append((x, x + drift, y))
    return tuple(arc)


@cache
def wash(age, strength, variation=0):
    """Contact at tick 0. The left shoulder runs up, then wraps round
    the foot. A lower, wider return wave takes the last flecks away."""
    dots = {}

    def put(x, y, ink):
        dots[x, y] = ink

    if -12 <= age <= 6:
        # Short crest approaching from the left. Its leading tip touches
        # the timber before the thicker part arrives.
        end = min(-14, -14 + age * 2)
        length = min(14 + 4 * strength, (age + 13) * 2, (7 - age) * 3)
        for i in range(length):
            if i in (4 + variation, 15):
                continue
            y = -5 + min(0, age) // 3 + (i // 7)
            put(end - i, y, 2 if 2 < i < length - 2 else 1)
            if 6 <= i < 13:
                put(end - i, y + 1, 0)
                if i < 10 and strength and -7 <= age <= 3:
                    put(end - i, y - 1, 3)
    if 0 <= age < 23:
        # Successive portions of the rim lift and drain at different times.
        for i, base in enumerate(RIM):
            x = i - 14
            t = age - i // (4 + variation)
            if not 0 <= t < 14:
                continue
            h = (1, 2, 3, 3, 2, 2, 1, 1, 0, 0, 0, 0, 0, 0)[t]
            if strength == 0 and i > 18 + variation * 3:
                continue
            h = max(0, h + strength - 1 - i // (11 + variation))
            y = base - h + max(0, t - 7) // 2
            if t > 7 and (i * 7 % 13) < t - 7:
                continue
            if t < 8:
                for j in range(1, h + 2):
                    put(x, y + j, 1 if (i + j) % 4 else 0)
            bright = strength and t < 6 and (i + variation) % 9 not in (0, 1)
            put(x, y, 3 if bright else 2 if t < 10 else 1)
            if strength and t in (2, 3) and i < 11 and i % 5 in (1, 2, 3):
                put(x, y, 4)
                put(x, y + 1, 3)
        if strength and age < 7:
            # A folded lip on the windward side, with a couple of beads
            # only on a stronger pulse.
            for i in range(6):
                top = -5 - (1, 3, 4, 5, 4, 2, 1)[age] + i // 2
                put(-14 - i, top, 3 if i < 4 else 2)
                for j in range(top + 1, -4):
                    put(-14 - i, j, 1 if (i + j) % 3 else 2)
            if strength == 2 and 2 <= age <= 6:
                put(-15 - age, -10 - (1, 2, 2, 1, -1)[age - 2], 4)
                put(-11 + age // 2, -9 - (1, 3, 3, 2, 0)[age - 2], 3)
    # A short tongue peels off the far side after the rim has filled.
    peel = 27 // (4 + variation) + 1
    if strength and peel <= age < peel + 11:
        t = age - peel
        for i in range(min(t + 2, 12 - t) + strength):
            if i != 3:
                put(14 + t - i, -5 + t // 3 + i // 3, 2 if t < 6 else 1)
    # A shallow arc widens under the post. Its two arms detach and
    # dwindle at different times, never closing into a perfect circle.
    if 3 <= age < 30:
        t = age - 3
        for x, column, y in receding_arc(t, strength, variation):
            if (x + 2 * t // 3) % 17 in (7, 8) or abs(x + 4 + variation * 3) < (t - 7 - strength * 2) * 2:
                continue
            if t > 16 and (x + t // 3) % 9 < t - 16:
                continue
            put(column, y, 2 if t < 11 + strength * 3 and (x + 1) % 13 < 7 else 1)
            if t < 10 and x % 9 < 5:
                put(column, y + 1, 0)
    if strength == 2:
        foam(age, variation, put)
    return tuple((x, y, WASH_INKS[v]) for (x, y), v in dots.items())


# Contact tick, strength at the rear and near feet, adjustment to
# the ten-tick crossing. A crest can break on one pile and lap at the other.
SETS = ((0, 1, 1, 0), (47, 0, 0, 2), (90, 1, 2, -1),
        (145, 1, 0, 1), (197, 2, 1, -1), (243, 0, 1, 2),
        (290, 1, 0, 0), (335, 2, 2, -2), (389, 0, 1, 1))


def swell(tick, phase, near):
    # Include the 12 approach drawings before each impact. The first
    # arrival is always at zero, including on the nearer support.
    t = (tick + phase + 12) % 435
    for hit, rear_power, near_power, delay in reversed(SETS):
        arrival = hit + (delay if near else 0)
        if t >= arrival:
            variation = (hit + phase) % 3 - 1
            return t - arrival - 12, near_power if near else rear_power, variation


def swash(tick, phase, near=False):
    return wash(*swell(tick, phase, near))


@cache
def reflection_ripple(age, strength, variation):
    """Column samples from the current drawing, relative to the foot.
    A negative sample lets the painted sea show through the reflection."""
    t = age - 3
    if not 2 <= t <= 25:
        return None
    shift = min(1 + strength, (t + 1) // 3, (28 - t) // 3)
    samples = []
    for x, dx, depth in receding_arc(t, strength, variation):
        if not -14 <= dx < 14:
            continue
        # The opening crosses from left to right, then pinches shut
        # from the ends. Breakers pull a wider piece of sky into it.
        distance = abs(dx - 2 * variation - (t - 13) // 3)
        if distance > 14 - max(0, t - 15):
            continue
        gap = 1 + (shift >= 2 and distance < 11) + (shift == 3 and abs(x + 3) < 6)
        col = dx + 14
        # Opposite slopes on either side of the crest. Leave the first
        # four rows in the shadow of the foot out of the return wave.
        for offset in range(-2, gap + 3):
            y = depth + offset
            if y < 5:
                continue
            if offset < 0:
                src = col + (shift if offset == -1 else 1)
            elif offset >= gap:
                src = col - (1 if offset == gap + 2 else shift)
            else:
                src = -1
            samples.append((y, col, src if 0 <= src < 28 else -1))
    if samples:
        return numpy.asarray(samples, dtype=numpy.intp).T


# A small crest breaks away from the very tip of the stern. Positions
# are relative to the moving start of the wake, in game ticks.
WAKE_FOAM = (
    (0, 0, ('3432', '22')),
    (0, -1, ('..34', '34443', '22.23')),
    (0, -1, ('..3443', '4454433', '233.324')),
    (0, -2, ('....34', '..44543', '35443443', '23.32.233')),
    (0, -2, ('....343', '..454443', '344334543', '2.32..3433')),
    (0, -1, ('..443..34', '3433434543', '223..33.3443', '..........23')),
    (1, -1, ('..34...343', '343.234433.43', '..3...32..343')),
    (2, 0, ('33..34..443.3', '..23..332.344', '..........2.23')),
    (4, 0, ('3..33...343', '.....23...343.3', '............2')),
    (6, 1, ('23....33..33', '.......2..3.23')),
    (8, 1, ('3.....3..23', '..........2..2')),
    (10, 2, ('..2....23',)),
)


def wake_foam(step, stern):
    for begin, small in ((2, False), (15, True), (30, False)):
        age = step - begin
        if not 0 <= age < len(WAKE_FOAM):
            continue
        ox, oy, rows = WAKE_FOAM[age]
        for j, row in enumerate(rows):
            if small and j == 0 and 1 < age <= 6:
                continue
            for i, ink in enumerate(row):
                if ink == '.':
                    continue
                shade = int(ink)
                if small and shade > 3:
                    shade -= 1
                yield stern + ox + i, 314 + oy + j, WASH_INKS[shade]
        if 5 <= age <= 9 and not small:
            y = 314 + (-2, -2, -1, 0, 1)[age - 5]
            yield stern + 2 * age, y, NEAR[4 if age <= 7 else 3]
        if age >= 7:
            yield stern + 2 * age - 5, 314 + age // 2, NEAR[3 if age < 10 else 2]


def wake(ship_frame):
    """Short, spreading traces left behind the departing stern.

    Its last pixel at the waterline is (87, 313) at rest. Each pair of
    columns was under the hull one ship step before the previous pair.
    """
    stern = 88 - 2 * ship_frame
    for age in range(min(ship_frame, 36)):
        x = stern + 2 * age
        if x < 0:
            continue
        # A patch of turbulence stays in the water as the hull pulls
        # away. The leading lip brightens briefly, then splits in two.
        ripple = (ship_frame - age) % 17
        curl = 3 <= ripple <= 6 or 12 <= ripple <= 13
        y = 314 + age // 3 + (ripple > 9)
        if age < 6:
            yield x, y, NEAR[4 if curl and age < 3 else 3]
            yield x + 1, y, NEAR[3 if curl else 2]
            yield x, y + 1, NEAR[2 if curl else 1]
            if curl:
                yield x + 1, y + 1, NEAR[2]
        elif ripple not in (0, 9, 15) and (age < 22 or curl):
            ink = 3 if curl and age < 11 else 2 if age < 22 else 1
            yield x, y, NEAR[ink]
            if ripple % 4:
                yield x + 1, y, NEAR[ink]
            if curl and age < 17:
                yield x, y + 1, NEAR[0]
        if 3 < age < 29 and ripple in (1, 2, 3, 5, 6, 11, 12, 13):
            upper = 314 - age // 7 - (ripple < 4)
            yield x, upper, NEAR[2 if age < 17 else 1]
            yield x + 1, upper, NEAR[1]
        if 4 < age < 24 and curl:
            yield x + 1, y + 2 + age // 4, NEAR[2 if age < 13 else 1]
    yield from wake_foam(ship_frame, stern)


# The two accessible SHAP drawings contain part of the hull above the
# broken stripes. Keep the solid timber attached to the ship. Only the
# water below it moves on the room clock.
STERN_INKS = numpy.array(((14, 21, 43), (25, 30, 59), (26, 42, 78),
                           (13, 54, 84), (5, 68, 92), (0, 80, 96),
                           (0, 96, 96), (10, 121, 127)), dtype=numpy.uint8)


# A low crest rolls along the side, opens up and leaves two pieces
# drifting in the shadow. Each column hugs the local waterline.
SIDE_FOAM = (
    (0, 0, ('1221',)),
    (0, 0, ('223321', '.11')),
    (-1, 0, ('123343221', '..1221..1')),
    (-1, -1, ('...233', '12344432321', '.122..22')),
    (-2, -1, ('...2343..23', '1234543344321', '.121.221.21..1')),
    (-2, -1, ('...3443...23', '12344532344321', '..221.12.221.11')),
    (-2, -1, ('...233....33', '1234342.2344321', '.12211.12..22..1')),
    (-3, 0, ('12333.213443.21', '.122.11.231.211')),
    (-3, 0, ('1223..1..34322.1', '..112...122.12')),
    (-4, 0, ('.12.2.....233..2', '11..12..12..21.1')),
    (-4, 1, ('12..22...1232..1', '...1.......11')),
    (-4, 1, ('1..12.....122.1',)),
    (-5, 2, ('..12.....12.2',)),
    (-5, 2, ('.11.......12',)),
    (-5, 3, ('........11',)),
)


def side_foam(patch, clear, line, edge, step):
    # The hull passes the wave. Its crest slips aft and fades before
    # reaching the brighter wake beyond the tip.
    for begin, start, small in ((1, 34, True), (5, 4, False), (18, 2, True)):
        age = step - begin
        if not 0 <= age < len(SIDE_FOAM):
            continue
        ox, oy, rows = SIDE_FOAM[age]
        for j, row in enumerate(rows):
            for i, ink in enumerate(row):
                x = start + age + ox + i
                if ink == '.' or not 0 <= x < len(edge) or edge[x] < 5:
                    continue
                y = line[x] + oy + j
                if clear[y, x]:
                    shade = int(ink)
                    if small and shade > 2:
                        shade -= 1
                    patch[y, x] = WASH_INKS[shade]


# A brief reflection low on the timber. Keep the dark grain in shadow.
BOUNCE = numpy.array(((0, 0, 0), (3, 7, 8), (6, 13, 15), (9, 20, 23)), dtype=numpy.uint8)


@cache
def post_light(age, power, variation):
    """Two small patches follow the incoming wash around the foot."""
    if not -4 <= age <= 19:
        return None
    h, x = numpy.ogrid[3:16, -13:13]
    t = age - (x + 14) / (4 + variation)
    rise = numpy.maximum(0, 1 - abs(t - 3) / 9)
    # The smaller patch leads the swell, closer to the waterline.
    front = x + 9 - (age - 2) * .94 + variation
    reach = h - 5 - rise * (2 + power)
    first = 2.65 + .46 * power - (front / 6.7) ** 2 - (reach / 2.9) ** 2
    second = 2 + .35 * power - ((front - 10) / 4.3) ** 2 - ((reach + 2) / 2.1) ** 2
    strength = numpy.clip(numpy.rint(numpy.maximum(first, second) * rise), 0, 3).astype(numpy.uint8)
    row, col = numpy.nonzero(strength)
    if len(col):
        return col - 13, numpy.asarray(RIM)[col + 1] - row - 3, strength[row, col]


class SternReflection:
    def __init__(self, shapes, pieces):
        self.pictures = tuple(numpy.asarray(shapes[i]) for i in (3624, 3626))
        still = self.pictures[0]
        self.top = 125 + pieces[48][9] - len(still)
        # Keep the contiguous runs from the top left. The detached
        # blue strokes below and beside the wood belong to the water.
        solid = numpy.logical_and.accumulate(still[:, :, 3] != 0, axis=1)
        self.edge = numpy.logical_and.accumulate(solid, axis=0).sum(axis=0)

    def paint(self, current, background, tick, ship_frame):
        """Repaint the stern in a private frame buffer, returning just its strip."""
        left = ship_frame * 2
        width = len(self.edge) - left
        if width <= 0:
            return None
        height = int(self.edge.max()) + 17
        box = numpy.s_[self.top:self.top + height, :width, :3]
        sea = background[box]
        patch = current[box]
        # Clear only the selected strip's own pixels, preserving any
        # other scenery drawn over it and the sea in its openings.
        old = self.pictures[ship_frame % 2][:, left:]
        area = patch[:len(old)]
        painted = (old[:, :, 3] != 0) & numpy.all(area == old[:, :, :3], axis=2)
        if not painted.any():
            return None
        area[painted] = sea[:len(old)][painted]
        clear = numpy.all(patch == sea, axis=2)
        y, x = numpy.ogrid[:height, :width]
        edge = self.edge[left:]
        wood = (y[:len(old)] < edge) & clear[:len(old)]
        area[wood] = self.pictures[0][:, left:, :3][wood]

        # A low swell runs up the curved waterline. The dark core stays
        # on the hull. Shorter bands farther out travel with the water.
        # The last four rows of the foot are already in the water.
        waterline = edge - numpy.maximum(0, edge - 10) // 2
        tide = (x - tick + 21) % 51
        lip = (tide < 23).astype(int) + ((tide >= 3) & (tide < 13))
        waterline = waterline - numpy.minimum(lip[0], edge // 5)
        depth = y - waterline
        along = x + (y // 3) * 17 - tick // 2
        side = along % 37
        ripple = (y * 3 - tick + x // 9 + (along % 23 < 7)) % 17
        tone = 1 + depth // 4 + (side < 9)
        tone += (ripple < 6) * 2 - (ripple >= 12)
        tone = numpy.where(depth < 2, (tide < 12).astype(int), tone)
        # A wave cuts two staggered notches in the dark outline. A few
        # blue-green accents turn over and give way to the shadow again.
        turn = (depth == 1) & (edge > 5)
        tone[turn & (tide < 22)] = 3
        tone[turn & (tide < 10)] = 5
        tone[turn & (tide >= 4) & (tide < 8)] = 7
        tone[(depth == 2) & (tide < 8) & (edge > 5)] = 4
        tone[(depth == 0) & (tide >= 4) & (tide < 7) & (edge > 5)] = 4
        # Shorten the reflection towards the rising tip of the stern.
        reach = numpy.minimum(17, (89 - x - left) // 2)
        mask = clear & (depth >= 0) & (depth < reach)
        mask &= (depth < 4) | ((ripple >= 3) & (side > depth - 4))
        mask &= (depth < 10) | ((side < 32) & (ripple > depth - 6))
        patch[mask] = STERN_INKS[tone[mask]]
        side_foam(patch, clear, waterline, edge, ship_frame)
        return patch


# Three rows of growth follow the curve, from two pixels above it to
# the waterline. Each pair of posts has its own gaps in the grain.
MOSS = {
    1: ('.....31..............2.....',
        '..243231....1.......12321..',
        '1221.11...1.....2..1.132211'),
    5: ('.....2..........1....2.....',
        '..12341.1..1...32...231.12.',
        '1211.211........11.13221.21'),
    7: ('....1....1..........2...1..',
        '..1243.1221.....1..132.131.',
        '21221.11........122.11.1211'),
}
MOSS_INKS = ((23, 40, 26), (41, 62, 31), (58, 78, 35), (73, 93, 44))


def wet_rim(rgb, cx, cy, column, near):
    """The last five rows of painted timber include two pale grey corners."""
    # The near post projects one pixel beyond its reflection on the right.
    dry = rgb[cy - 4:cy + 1, cx - 14:cx + 15]
    y, x = numpy.ogrid[-4:1, :29]
    depth = y - numpy.asarray(RIM + (RIM[-1],))
    # Keep the grain under the wave. Darken the wood at the contact
    # line, shifting it towards the blue shadow just below.
    grain = numpy.minimum(dry, (54, 45, 43))
    shade = numpy.where((depth > 0)[:, :, None], (0, 47, 65), (13, 11, 12))
    rim = (grain + shade) // 2

    # Short, broken strokes wrap around the sides. Leave gaps across
    # the centre so the edge reads as water even between waves.
    rim[-4, 1:3] = (16, 38, 53)
    rim[-3, 3:5] = (10, 56, 69)
    rim[-3, 23:27] = (5, 68, 92)
    rim[-2, 6:8] = (5, 68, 92)
    rim[-2, 10] = (16, 38, 53)
    rim[-2, 22:25] = (10, 56, 69)
    rim[-1, 7:9] = rim[-1, 17:20] = (10, 56, 69)
    rim[-1, 10] = rim[-1, 20:22] = (16, 38, 53)
    rim[-1, 12:16] = (0, 64, 96)
    rim[-1, 1:3] = rim[-1, 26:28] = (5, 68, 92)
    rim[1:3, 28] = (5, 68, 92)
    # The strip begins a pixel to the left of the post.
    timber = (dry[:, :, 0] > 0) | (dry[:, :, 1] == 0)
    wet = (x > 0) & (depth >= 0) & timber
    rim = numpy.where(wet[:, :, None], rim, dry).astype(numpy.uint8)
    # The rear post is shaded. Reverse its clusters and lower the
    # highlights. The moss stays put while the wash crosses it.
    for offset, row in enumerate(MOSS[column], -2):
        for i, ink in enumerate(row if near else row[::-1], 1):
            j = 4 + RIM[i] + offset
            if ink == '.' or j < 0 or not timber[j, i]:
                continue
            tone = int(ink) - 1
            if not near and tone >= 2:
                tone -= 1
            rim[j, i] = MOSS_INKS[tone]
    return rim


# Mirror the dry painting once, before the wash, moving actors or any
# of the four original reflection drawings have been composited.
def mirror_post(rgb, cx, cy, painted_rim=None):
    y, x = numpy.ogrid[1:len(rgb) - cy, :28]
    # The contact line rises around the sides of each post. Each reflected
    # pixel is as far below that line as its source is above it.
    rim = numpy.asarray(RIM)
    source = 2 * rim - y
    wood = rgb[cy + source, cx - 14 + x].astype(numpy.int16)
    if painted_rim is not None:
        # Only the first ripples can pick up moss on the dry side.
        rows, cols = numpy.nonzero(source >= -4)
        wood[rows, cols] = painted_rim[4 + source[rows, cols], cols]
    depth = y - rim
    # The grain keeps its own highlights at the rim. Lift the deepest
    # outlines into the same blue shadow as the stern, then let the
    # colour of open water take over in steps.
    tint = (depth > 4).astype(int) + (depth > 20) + 2 * (depth > 30)
    # The darkest two wood inks are black and deep red (27, 3, 0).
    shade = wood[:, :, 0]
    tint = numpy.maximum(tint, 2 * (shade <= 27) + (shade == 0))
    sea = numpy.where((depth <= 20)[:, :, None], STERN_INKS[3], STERN_INKS[5])
    return (wood + ((sea - wood) * tint[:, :, None] + 4) // 8).astype(numpy.uint8)


POST_TROUGHS = numpy.array(((13, 54, 84), (0, 64, 96), (5, 68, 92), (0, 80, 96)), dtype=numpy.uint8)
# The slopes above and below each little wave face opposite ways.
POST_SWAY = numpy.array((0, 0, 1, 1, 1, 2, 2, 1, 1, 0, 0, -1, -1, -2, -2, -1, -1, 0))


def reflected_post(water, tick, mirror):
    """Draw the grain through short moving strips of water below a post."""
    y, x = numpy.ogrid[1:len(water) + 1, :28]
    # The centre is still in shadow where the sides already reflect sky.
    depth = y + numpy.maximum(0, abs(x - 14) - 7) // 2
    band = (depth > 4).astype(int) + (depth > 14) + (depth > 30)
    tilt = POST_SWAY[((tick + y % 3) // 3 - y * 4 + y // 4) % len(POST_SWAY)]
    tilt = numpy.where(y < 3, 0, tilt)
    col = x - tilt
    # A trough under each warm strip, interrupted by smaller wavelets
    # crossing to the right. Break up both ends as the water deepens.
    along = x + 11 * (y // 2) - (tick + y % 3) // 2
    roll = (4 * y - tick + x // 8 + (along % 21 < 9)) % 19
    edge = numpy.minimum(col, 27 - col)
    holes = (along - 3 * (y % 2) + y // 4) % 19
    crest = (x + (y // 3) * 7 - (tick + y // 3) // 3) % 23
    visible = edge >= numpy.maximum(0, depth // 11 + (holes < 10))
    visible &= (depth <= 1) | ((holes > 1 + depth // 9) & (crest > 1))
    visible &= (depth < 3) | (roll > 2 + band) | (crest < 10)
    visible &= (depth < 32) | (roll > 3 + (depth - 32) // 2)
    # The original strip starts one pixel to the left of the wood.
    visible &= col > 0
    trough = visible & (roll < 5 + band) & (depth >= 3) & (crest >= 8)
    picture = water.copy()
    rows, cols = numpy.nonzero(visible)
    picture[rows, cols] = mirror[rows, col[rows, cols]]
    picture[trough] = POST_TROUGHS[band[trough]]
    # Under the foot, gaps opening straight onto bright sea made the
    # edge flicker. Keep the grain in the contact shadow and let the
    # moving bands come through in steps over the first five rows.
    shade = numpy.clip(6 - depth[:5, 1:], 0, 4)[:, :, None]
    lip = picture[:5, 1:]
    lip[:] = (lip * (4 - shade) + mirror[:5, 1:] * shade + 2) // 4
    return picture


# First water row under the two overlapping headlands in SHAP 3621.
# At the tip, water in the inlet is visible above the nearer rocks.
FAR_SHORE = ((140, 125), (271, 126), (277, 125), (300, 126), (396, 127), (399, 128),
             (404, 127), (406, 128))
NEAR_SHORE = ((399, 136), (400, 135), (415, 134), (418, 135), (426, 134),
              (447, 135), (462, 134), (485, 137), (488, 136), (491, 138),
              (493, 140), (496, 138), (498, 140), (506, 139))
# First water row and the left edge of the barrels and quay in the
# market painting (SHAP 4351). The border is indexed by scene row.
MARKET_SHORE = ((0, 135), (11, 136), (12, 135), (22, 136), (24, 135),
                (41, 136), (53, 135), (70, 136), (71, 135), (81, 136),
                (83, 135), (96, 136), (97, 135))
MARKET_BORDER = ((135, 98), (138, 99), (150, 98), (155, 99), (156, 98), (157, 97))
# Dark cleft, shade, sunlit stone and the palest ridges. Each successive
# row loses contrast towards the colour of the open water.
COAST_INKS = numpy.array((
    ((18, 54, 94), (55, 75, 110), (122, 114, 125), (194, 161, 119)),
    ((23, 68, 113), (45, 82, 132), (91, 112, 149), (159, 146, 139)),
    ((24, 76, 134), (39, 91, 147), (70, 111, 163), (125, 146, 171)),
    ((32, 90, 146), (32, 96, 144), (50, 109, 167), (81, 135, 186)),
), dtype=numpy.uint8)


def shore_rows(steps, x):
    columns, rows = numpy.asarray(steps).T
    index = numpy.searchsorted(columns, x, side='right') - 1
    return rows[index.clip(min=0)]


class DistantCoast:
    """Short bands of reflected rock across the pier and market rooms."""

    def __init__(self, rgb, market_cover=None):
        if market_cover is None:
            line = self._pier(rgb)
            left, right = 140, 509
        else:
            line = self._market(rgb, market_cover)
            left, right = 0, 97
        self.original = rgb[self.y, self.x]
        keep = numpy.all(self.original[:, :2] == SEA_INKS[0][:2], axis=1)
        self.sea[keep] = self.original[keep]
        # Read the reflected light and shadow of each facet, in pairs of
        # pixels. The water shifts them sideways by whole scene pixels.
        source = line - 1 - self.depth
        samples = []
        for offset in range(-2, 3):
            sx = numpy.clip(self.x + offset, left, right)
            tones = rgb[source, sx].astype(int) + rgb[source - 1, sx].astype(int)
            samples.append(numpy.searchsorted((53, 117, 174), tones.sum(axis=1) // 6))
        self.tones = numpy.stack(samples, axis=1)

    def _pier(self, rgb):
        x = numpy.arange(140, 510)
        # Truncate the reflection on the far side of the inlet where
        # the near point cuts across it. Keep the two waterlines separate.
        far = shore_rows(FAR_SHORE, x)
        limit = shore_rows(((140, 136), (399, 134), (401, 133), (402, 132),
                            (405, 131), (406, 130), (408, 125)), x)
        near = shore_rows(NEAR_SHORE, x)
        y = numpy.arange(125, 157)[:, None]
        above = (y >= far) & (y < limit)
        below = (x >= NEAR_SHORE[0][0]) & (y >= near)
        # The old strokes extend beyond some of the new reflections.
        # Clear the strip to the end of the old drawing on those rows.
        reach = numpy.interp(x, (140, 264, 325, 399, 440, 510), (2, 4, 7, 12, 16, 18))
        row, col = numpy.nonzero((above & (y < far + reach)) | (below & (y < near + 21)))
        self.x, self.y = x[col], row + 125
        front = below[row, col]
        line = numpy.where(front, near[col], far[col])
        self.depth = self.y - line
        # Follow the slope of the point in the first few rows of water.
        # The last few fragments drift back towards the main cliff.
        self.tip = numpy.flatnonzero(front & (self.x < 418))
        self.edge = numpy.interp(self.y[self.tip], (135, 136, 138, 141, 146),
                                 (399, 400, 403, 408, 414)).astype(int)
        self.inlet = (~front) & (self.x >= 399) & (self.y >= 128)
        self.reach = reach[col].astype(int)
        self.fade = numpy.where(front, 0, numpy.where(self.x < 260, 2, 1))
        # Restore the tiled blue under the old streaks from a clear
        # tile at the left of the picture, keeping any exposed sea.
        self.sea = rgb[self.y, self.x % TILE_WIDTH]
        self.along = self.x
        return line

    def _market(self, rgb, cover):
        x = numpy.arange(99)
        y = numpy.arange(135, 158)[:, None]
        shore = shore_rows(MARKET_SHORE, x)
        # Keep the leaning post in front of the water. Its sides move by
        # several pixels between the cliffs and the near edge of this strip.
        water = (y >= shore) & (x < shore_rows(MARKET_BORDER, y))
        row, self.x = numpy.nonzero(water & ~cover[135:158, :99])
        self.y = row + 135
        line = shore[self.x]
        self.depth = self.y - line
        self.reach = 18
        # The broad sunlit face beyond the post otherwise makes a solid
        # ochre block. Keep the warm rim and let short glints through.
        self.fade = ((self.x >= 40) & (self.x < 54) & (self.depth > 0)).astype(int)
        self.tip = None
        # The market is a single painting. A clear patch to the left of
        # the post supplies the two dithered blues behind the old streaks.
        self.sea = rgb[154 + self.y % 4, self.x % 29]
        self.along = self.x + rgb.shape[1]
        return line

    def pixels(self, frame, tick):
        # Use the same wave coordinates on either side of the room cut.
        x, y, d = self.along, self.y, self.depth
        # The shallow ripples travel slowly and break up at the tips.
        phase = (tick + 3 * d + x // 23) // 5
        shear = POST_SWAY[(phase + 4 * d + x // 19) % len(POST_SWAY)]
        shift = numpy.where(d == 0, 0, shear)
        tone = self.tones[numpy.arange(len(x)), 2 + shift]
        along = (x + 13 * d - phase) % 29
        cross = (x // 2 - 7 * d - (tick + d) // 9) % 17
        fade = numpy.minimum(3, self.fade + (d + (cross < 7)) // 3)
        visible = (along > d + 2) & (cross > d // 2) & (d < self.reach - 1)
        visible = numpy.where(d == 0, (self.fade < 2) | (along > 6), visible)
        # A few broken ochre and silver marks below the sunlit slopes.
        glint = (d > 0) & (tone == 3) & (cross >= 7) & (along >= 17) & (along < 24)
        fade[glint] = numpy.maximum(0, fade[glint] - 1)
        if self.tip is not None:
            # Behind the point there is just a narrow sliver of shaded water.
            fade[self.inlet] = numpy.maximum(2, fade[self.inlet])
            # Taper the ochre stroke into the blue on the exposed side.
            i = self.tip
            gap = x[i] + numpy.clip(shift[i], -1, 1) - self.edge
            visible[i] &= gap >= 0
            fade[i] = numpy.minimum(3, fade[i] + (gap < 5) + (x[i] < 409))
            # A thin streak under the sunlit lip. Let the moving water
            # break it up, just as on the longer bands farther right.
            lip = i[(d[i] == 1) & (gap > 0) & (gap < 10) & (along[i] >= 13) & (along[i] < 17)]
            fade[lip] = 1
            tone[lip] = 3
        picture = self.sea.copy()
        picture[visible] = COAST_INKS[fade[visible], tone[visible]]
        clear = numpy.all(frame[y, self.x, :3] == self.original, axis=1)
        return self.x[clear], y[clear], picture[clear]


class HarborWater:
    def __init__(self, room, rgb, origin, seed, *, cover=None):
        self.room = room
        self.stern = None
        self.rgb = rgb
        self.allowed = open_water(room, rgb)
        self.field = tuple(wave_field(origin, self.rgb.shape[1], seed))
        self.cliff = None
        self.coast = None
        if room == 15:
            self.coast = DistantCoast(rgb)
        elif room == 14 and cover is not None:
            self.cliff = market_cliff(cover)
            x, y, ink = self.cliff
            # Sample the same facets for the water without changing the
            # shared room drawing used when ambience is switched off.
            painted = rgb.copy()
            painted[y, x] = ink
            self.coast = DistantCoast(painted, cover)
        self.posts = []
        self.mirrors = {}
        self.near_rims = {}
        self.rim_pixels = []
        # The same two anchor offsets as the rear and front reflection
        # strips in draw_harbor, on the three pairs of pier supports.
        columns = {15: (1, 7), 18: (5,)}.get(room, ())
        for column in columns:
            x = column * TILE_WIDTH
            phase = random.Random(f'{seed}:pier:{origin + x}').randrange(145)
            for dx, bottom, delay, near in ((52, 314, 0, False), (13, 342, 10, True)):
                cx = x + dx + 14
                self.posts.append((cx, bottom, phase - delay, near))
                rim = wet_rim(rgb, cx, bottom, column, near)
                self.mirrors[cx] = mirror_post(rgb, cx, bottom, rim)
                # The last row of the near foot goes on with the front
                # strip. All other strokes sit under the incoming wash.
                if near:
                    self.near_rims[cx] = rim[-1:, :28]
                    rim = rim[:-1]
                dry = rgb[bottom - 4:bottom - 4 + len(rim), cx - 14:cx + 15]
                rows, cols = numpy.nonzero((rim != dry).any(axis=2))
                if len(rows):
                    self.rim_pixels.append((cx - 14 + cols, bottom - 4 + rows, rim[rows, cols]))
                self.allowed[bottom - 1:, x + dx:x + dx + 28] = False

    def reflections(self, tick, near):
        # Both reflection strips are opaque and run to the bottom of the
        # screen. The front and rear SHAP drawings start one row apart
        # relative to the foot.
        for cx, cy, phase, front in self.posts:
            if front != near:
                continue
            left, top = cx - 14, cy + 1
            water = self.rgb[top:, left:left + 28]
            area = reflected_post(water, tick + phase, self.mirrors[cx])
            samples = reflection_ripple(*swell(tick, phase, near))
            if samples is not None:
                rows, cols, src = samples
                y = rows - 1
                moved = src >= 0
                area[y[moved], cols[moved]] = area[y[moved], src[moved]]
                area[y[~moved], cols[~moved]] = water[y[~moved], cols[~moved]]
            if near:
                # The first row of SHAP 3617..3620 overlaps the last
                # row of the near post. Cover the cycling pixels with
                # its painted rim before the wash and splash go on top.
                area = numpy.concatenate((self.near_rims[cx], area))
                top = cy
            yield left, top, area

    def reflected_light(self, frame, tick):
        for cx, cy, phase, near in self.posts:
            light = post_light(*swell(tick, phase, near))
            if light is None:
                continue
            dx, dy, strength = light
            x, y = cx + dx, cy + dy
            paint = self.rgb[y, x]
            # Leave black cuts, open water and anything covering the wood alone.
            wood = (paint[:, 0] > 0) & (paint <= 108).all(axis=1) & ~self.allowed[y, x]
            strength = numpy.where(paint[:, 1] < 8, strength // 2, strength)
            lit = wood & (strength > 0) & numpy.all(frame[y, x, :3] == paint, axis=1)
            if lit.any():
                yield x[lit], y[lit], paint[lit] + BOUNCE[strength[lit]]

    def pixels(self, frame, tick, ship_frame=None):
        height, width = self.allowed.shape
        water = list(crests(self.field, tick))
        if self.room == SHIP_ROOM and ship_frame:
            water.extend(wake(ship_frame))
        posts, front = [], []
        for cx, cy, phase, near in self.posts:
            for dx, dy, colour in swash(tick, phase, near):
                x, y = cx + dx, cy + dy
                if not (0 <= x < width and 0 <= y < height):
                    continue
                if -14 <= dx < 14:
                    if near and dy >= 0:
                        front.append((x, y, colour))
                    else:
                        posts.append((x, y, colour))
                else:
                    water.append((x, y, colour))
        parts = []
        if self.posts:
            frame = numpy.asarray(frame)
            for x, y, ink in self.rim_pixels:
                clear = numpy.all(frame[y, x, :3] == self.rgb[y, x], axis=1)
                parts.append((x[clear], y[clear], ink[clear]))
            parts.extend(self.reflected_light(frame, tick))
        if self.stern is not None and ship_frame is not None and 2 * ship_frame < len(self.stern.edge):
            # Let the travelling crests see the new edge and the open
            # water between the strips. Leave the scenery cache untouched.
            frame = numpy.array(frame)
            patch = self.stern.paint(frame, self.rgb, tick, ship_frame)
            if patch is not None:
                rows, columns = numpy.ogrid[:patch.shape[0], :patch.shape[1]]
                parts.append((columns, rows + self.stern.top, patch))
        if self.cliff is not None or self.coast is not None:
            frame = numpy.asarray(frame)
        if self.cliff is not None:
            x, y, ink = self.cliff
            clear = numpy.all(frame[y, x, :3] == self.rgb[y, x], axis=1)
            parts.append((x[clear], y[clear], ink[clear]))
        if self.coast is not None:
            parts.append(self.coast.pixels(frame, tick))
        if water:
            parts.append(self.visible_water(frame, water))
        for left, top, patch in self.reflections(tick, near=False):
            rows, columns = numpy.ogrid[:patch.shape[0], :patch.shape[1]]
            parts.append((columns + left, rows + top, patch))
        if posts:
            x, y, ink = zip(*posts)
            parts.append((numpy.array(x), numpy.array(y), numpy.asarray(ink, dtype=numpy.uint8)))
        return parts, front

    def visible_water(self, frame, water):
        height, width = self.allowed.shape
        x, y, ink = zip(*water)
        xs, ys = numpy.array(x), numpy.array(y)
        inside = (xs >= 0) & (xs < width) & (ys >= 0) & (ys < height)
        xs, ys = xs[inside], ys[inside]
        colours = numpy.asarray(ink, dtype=numpy.uint8)[inside]
        # Compare only the candidate pixels. The moving ship can hide
        # water that was open when we read the room.
        current = numpy.asarray(frame)[ys, xs, :3]
        keep = self.allowed[ys, xs] & numpy.all(current == self.rgb[ys, xs], axis=1)
        return xs[keep], ys[keep], colours[keep]
