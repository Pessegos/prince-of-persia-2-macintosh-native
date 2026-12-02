"""Level two's beach, as part of the optional ambient effects (a port addition: the
original draws none of it). Read from each room's own painting, drawn in the palette's
own colours, moved once a game tick. Its random numbers come from a private generator,
so turning it on cannot change the game.

The surf: along every edge of the water on the sand, waves come in and run up the sand a
few pixels and back. Each shows first as a broken line of shallow water running in over
the lagoon, then as a film of water up the sand with a line of foam at its front; going
back, it leaves a broken lace of foam where it reached, for a few ticks, and the sand it
covered wet and darker, the wet edge then going back towards the water a pixel at a time.
Waves run further up the sand near the foot of the screen than at the horizon.

Glints: the sun glinting on the open water, short dashes that brighten and go in a
few ticks, longer near the foot of the screen, paler on the deep sea.
"""

from dataclasses import dataclass, field
import colorsys
import math
import random

import numpy
from PIL import Image

BEACH_LEVELS = frozenset({2})
WIDTH, HEIGHT = 510, 365

# -- reading a painting -------------------------------------------------------------------
# An edge of the water: this many pixels of sand on one side of it and of water on the
# other, down a column.
EDGE_RUN = 3
EDGE_GAP = 2           # pixels of the painted edge between them, at most
# Columns whose edges are this many rows apart, or less, belong to one shore.
SHORE_JOIN = 3
SHORE_GAP = 2          # columns an edge may miss and stay one shore
SHORTEST_SHORE = 12    # columns
# How far up the sand a wave may run, by how far down the picture its edge lies: a
# pixel at the horizon, NEAR_REACH at the foot of the screen.
HORIZON_Y, NEAR_Y = 110, 360
FAR_REACH, NEAR_REACH = 1.0, 7.0
# Pixels clear of the native animations (the planks and the rock in the water).
ANIMATION_MARGIN = 3

# -- the waves ------------------------------------------------------------------------------
TICKS_BETWEEN_WAVES = (34, 76)
FIRST_WAVE = (2, 30)
WAVE_STRENGTH = (0.55, 1.0)
# A wave's ticks: coming in over the water, running up the sand (longer for a longer
# reach), at its top, and back.
SWELL_TICKS = (6, 9)
RISE_TICKS = (7, 12)
HOLD_TICKS = (1, 3)
FALL_TICKS = (14, 22)
# The front's lobes along the shore: two waves of these lengths (columns) mixed.
LOBE_LENGTHS = ((24, 44), (60, 110))
LOBE_DEPTH = 0.45
# A wave meets the shore at a slant: it comes to one end first and runs along the
# shore this many columns a tick, a few ticks more or less in places.
SLANT_SPEED = (18, 45)
SLANT_WOBBLE = 3
# Coming in: a broken line of shallow water, at first this many reaches out from the
# edge; only where a wave runs up at least SWELL_REACH pixels.
SWELL_OUT = 2.0
SWELL_REACH = 3.0
SWELL_DASHES = (4, 14)     # columns of a piece of it
SWELL_BREAKS = (1, 4)      # columns between two pieces
# He finds the sand wet in places, up to this share of what a wave may cover, drying.
WET_START = 0.7

# Shallow water: the film of a wave over the sand, and its line coming in.
SHALLOW = (1, 168, 172)
# A wave shows on the sand, a pixel at least, while this high.
SHOWS_FROM = 0.25
# Foam: the crest is white with a few pale pixels, two deep where the waves are big; as
# the wave goes back its front keeps only some, pale; where it reached, a broken lace
# stays a few ticks.
FOAM = (253, 253, 253)
FOAM_PALE = (124, 208, 191)
FOAM_FADED = (103, 201, 195)
CREST_PALE = 0.22
THICK_REACH = 4.5          # pixels a full wave runs up, for foam two pixels deep
THICK_FOAM = 0.5           # share of its columns
BACK_FOAM = 0.35
LACE_PIECES = (1, 6)       # columns of a piece of lace
LACE_BREAKS = (2, 7)       # columns between two pieces
LACE_TICKS = (4, 12)       # a piece, a tick more or less a column
LACE_PALE = 6              # last ticks of a lace pixel, pale foam, the last LACE_FADES faded
LACE_FADES = 3
# Wet sand: as dark as the wave left it for a while, then its edge goes back towards
# the water a pixel at a time, the edge pixel a shade lighter. The ticks change slowly
# along the shore (columns), a tick or two more or less a wave.
WET_DARKER = 0.12
DRYING_DARKER = 0.06
WET_TURN = 6               # degrees of hue a wet shade may differ from the dry sand
WET_HOLD = (10, 24)
DRY_STEP = (6, 12)         # ticks a pixel
DRY_LENGTHS = ((8, 20), (30, 60))
WET_JITTER = 2

# -- glints of the sun on the water ---------------------------------------------------------
# Open water: water this many rows above and below, and a pixel either side.
OPEN_ROWS = 2
GLINT_RATE = 0.25          # new glints a tick, for every thousand pixels of open water
DEEP_GLINTS = 2.0          # times as many on the deep sea (each pixel is more sea, far off)
# A glint: a short dash along the water, a pixel at the horizon and up to GLINT_LONGEST
# near the foot of the screen, brightening and dimming over its ticks.
GLINT_LONGEST = 3
GLINT_STEPS = ((0, 2, 0), (0, 1, 2, 0), (0, 1, 2, 1, 0), (1, 2, 0))   # 0 dim, 1 bright, 2 its middle at its brightest
# Its colours (dim, bright, brightest) on the turquoise lagoon and on the deep sea.
LAGOON_GLINT = ((3, 175, 172), (69, 214, 214), FOAM)
DEEP_GLINT = ((1, 125, 140), (79, 192, 199), (124, 208, 191))
DEEP_GREEN = 120           # water at most this green is the deep sea


def water_mask(rgb):
    """[y, x] of the painting's sea and lagoon (deep blue to turquoise; not the sky)."""
    r, g, b = (rgb[..., channel].astype(int) for channel in range(3))
    return (r <= 50) & (b >= g - 6) & (b >= 60) & (b <= 200) & (g <= 230)


def sand_mask(rgb):
    """[y, x] of the painting's sand, lit and in shadow."""
    r, g, b = (rgb[..., channel].astype(int) for channel in range(3))
    return (r >= 200) & (g >= 150) & (b >= 80) & (r - b >= 55) & (r > g)


def reach_at(y):
    """How many pixels a full wave runs up the sand at an edge on row y."""
    share = min(1.0, max(0.0, (y - HORIZON_Y) / (NEAR_Y - HORIZON_Y)))
    return FAR_REACH + (NEAR_REACH - FAR_REACH) * share


def darker(behind, amount, colours):
    """The colour of colours ([n, RGB]) nearest behind made amount darker: of its hue,
    near enough, about as saturated (wet sand is not more orange), and darker than it."""
    hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255 for channel in behind))
    best, best_score = tuple(behind), None
    for colour in colours.tolist():
        if sum(colour) >= sum(behind):
            continue
        h, s, v = colorsys.rgb_to_hsv(*(channel / 255 for channel in colour))
        turn = min(abs(h - hue), 1 - abs(h - hue)) * 360
        if turn > WET_TURN or s < saturation * 0.9:
            continue
        score = ((v - value * (1 - amount)) / 0.03) ** 2 + (turn / 4) ** 2 + ((s - saturation) / 0.05) ** 2
        if best_score is None or score < best_score:
            best, best_score = tuple(colour), score
    return best


@dataclass(frozen=True, eq=False)
class Shore:
    """One edge of the water on the sand. For each of its columns: the sand pixel that
    touches the water (y), and how many pixels of sand follow it away from the water
    (room, at most what a wave there can reach). step: +1 when the sand lies below the
    water, -1 above it."""

    xs: numpy.ndarray
    ys: numpy.ndarray
    step: int
    reach: numpy.ndarray       # float: a full wave's run up the sand
    room: numpy.ndarray        # int: sand pixels it may cover
    gap: numpy.ndarray         # int: pixels of painted edge between the sand and the water
    film: numpy.ndarray        # [column, RGB] of a wave's water over the sand
    sea: numpy.ndarray         # [column, d] open water d pixels out beyond the edge
    sand: numpy.ndarray        # [column, k, RGB] of the sand k pixels from the edge
    wet: numpy.ndarray         # [column, k, RGB] of that sand wet
    drying: numpy.ndarray      # [column, k, RGB] of that sand drying

    @property
    def depth(self):
        return self.sand.shape[1]

    def pixel_rows(self):
        """[column, k] of the row of the sand pixel k from the edge."""
        return self.ys[:, None] + self.step * numpy.arange(self.depth)[None, :]

    def sea_rows(self):
        """[column, d] of the row of the water d pixels out beyond the edge."""
        return self.ys[:, None] - self.step * (self.gap[:, None] + 1 + numpy.arange(self.sea.shape[1])[None, :])


def edge_points(sand, water):
    """(x, y, step, gap) of every edge of the water on the sand, down the columns: y the
    sand pixel nearest the water, gap the pixels between them (the painter often drew the
    edge itself in a shade of its own)."""
    height = sand.shape[0]
    run, found = EDGE_RUN, {}
    for gap in range(EDGE_GAP + 1):
        span = height - 2 * run - gap + 1
        if span <= 0:
            continue
        # Sand above, water below (step -1: away from the water is up), and the other way.
        sand_above = numpy.ones((span, sand.shape[1]), dtype=bool)
        water_above = numpy.ones_like(sand_above)
        for offset in range(run):
            far = run + gap + offset
            sand_above &= sand[offset:offset + span] & water[far:far + span]
            water_above &= water[offset:offset + span] & sand[far:far + span]
        # The painted edge between them is neither (or a gap of one would also be found
        # a pixel up the sand of a direct edge).
        for offset in range(gap):
            between = ~sand[run + offset:run + offset + span] & ~water[run + offset:run + offset + span]
            sand_above &= between
            water_above &= between
        for y, x in zip(*numpy.nonzero(sand_above)):
            found.setdefault((int(x), int(y) + run - 1, -1), gap)
        for y, x in zip(*numpy.nonzero(water_above)):
            found.setdefault((int(x), int(y) + run + gap, 1), gap)
    return [(x, y, step, gap) for (x, y, step), gap in found.items()]


def join_shores(points):
    """The points along one shore each, left to right: (step, [(x, y, gap)])."""
    shores = []
    for step in (-1, 1):
        open_shores = []
        for x, y, gap in sorted((x, y, gap) for x, y, kind, gap in points if kind == step):
            near = [shore for shore in open_shores
                    if 0 <= x - shore[-1][0] <= SHORE_GAP + 1 and abs(y - shore[-1][1]) <= SHORE_JOIN]
            if any(shore[-1][0] == x for shore in near):
                continue   # one edge a column a shore
            if near:
                min(near, key=lambda shore: abs(y - shore[-1][1])).append((x, y, gap))
            else:
                open_shores.append([(x, y, gap)])
        shores.extend((step, shore) for shore in open_shores if len(shore) >= SHORTEST_SHORE)
    return shores


def read_shores(rgb, keep_out=None):
    """The shores of a painting ([y, x, RGB]), clear of keep_out ([y, x], or None)."""
    sand, water = sand_mask(rgb), water_mask(rgb)
    if keep_out is not None:
        sand &= ~keep_out
        water &= ~keep_out
    # Wet sand in the painting's own sand colours.
    packed = numpy.unique(rgb[sand].astype(numpy.int64) @ numpy.array([1 << 16, 1 << 8, 1]))
    colours = numpy.stack([packed >> 16, (packed >> 8) & 255, packed & 255], axis=1)
    shades = {}

    def shade(colour, amount):
        key = colour, amount
        if key not in shades:
            shades[key] = darker(colour, amount, colours)
        return shades[key]

    height = rgb.shape[0]
    shores = []
    for step, points in join_shores(edge_points(sand, water)):
        xs = numpy.array([x for x, _y, _gap in points])
        ys = numpy.array([y for _x, y, _gap in points])
        gaps = numpy.array([gap for _x, _y, gap in points])
        reach = numpy.array([reach_at(y) for y in ys])
        depth = int(math.ceil(reach.max()))
        rows = ys[:, None] + step * numpy.arange(depth)[None, :]
        inside = (rows >= 0) & (rows < height)
        clipped = rows.clip(0, height - 1)
        on_sand = sand[clipped, xs[:, None]] & inside
        # Only as far as the sand goes on unbroken from the edge (a plank stops a wave).
        room = numpy.minimum(numpy.cumprod(on_sand, axis=1).sum(axis=1), numpy.ceil(reach).astype(int))
        # The water out beyond the edge, as far as a wave's line comes in from.
        out = int(math.ceil(SWELL_OUT * reach.max())) + 1
        sea_rows = ys[:, None] - step * (gaps[:, None] + 1 + numpy.arange(out)[None, :])
        sea = (sea_rows >= 0) & (sea_rows < height) & water[sea_rows.clip(0, height - 1), xs[:, None]]
        painted = rgb[clipped, xs[:, None]].astype(int)
        wet = numpy.array([[shade(tuple(colour), WET_DARKER) for colour in column] for column in painted.tolist()])
        drying = numpy.array([[shade(tuple(colour), DRYING_DARKER) for colour in column]
                              for column in painted.tolist()])
        # A wave's water over the sand: where the painter drew the water's edge in a pale
        # shade of its own (towards the horizon), that shade, as if the edge came up the
        # sand; elsewhere shallow water.
        edge = rgb[(ys - step).clip(0, height - 1), xs].astype(int)
        film = numpy.where((gaps > 0)[:, None], edge, numpy.array(SHALLOW))
        shores.append(Shore(xs, ys, step, reach, room, gaps, film, sea, painted, wet, drying))
    return tuple(shores)


def animation_boxes(scene):
    """[y, x] of where the room's native animations draw (the planks and the rock in the
    water), with a margin: no wave there."""
    keep_out = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
    if scene is None:
        return keep_out
    first = scene.first_shape
    for record in scene.records:
        index, bottom, x, draw_pass = record[:4]
        if draw_pass != 11 or scene.kind == 6:
            continue
        sprite = scene.shapes.get(first + index)
        if sprite is None:
            continue
        left, top = x - ANIMATION_MARGIN, bottom - sprite.height - ANIMATION_MARGIN
        right, foot = x + sprite.width + ANIMATION_MARGIN, bottom + ANIMATION_MARGIN
        keep_out[max(0, top):max(0, foot), max(0, left):max(0, right)] = True
    return keep_out


@dataclass(frozen=True, eq=False)
class BeachAir:
    """What the effects need to know about one room of the beach."""

    shores: tuple = ()
    open_water: numpy.ndarray | None = None   # [y, x] where a glint may be
    deep: numpy.ndarray | None = None         # [y, x] the deep sea, not the lagoon

    @property
    def glint_points(self):
        """(ys, xs) of the open water."""
        if self.open_water is None:
            return numpy.zeros(0, dtype=int), numpy.zeros(0, dtype=int)
        return numpy.nonzero(self.open_water)


def open_water(rgb, keep_out=None):
    """[y, x] of water with water around it: OPEN_ROWS rows above and below, a pixel
    either side, clear of keep_out."""
    water = water_mask(rgb)
    if keep_out is not None:
        water &= ~keep_out
    inside = water.copy()
    for shift in range(1, OPEN_ROWS + 1):
        inside[shift:] &= water[:-shift]
        inside[:-shift] &= water[shift:]
        inside[:shift] = inside[-shift:] = False
    inside[:, 1:] &= water[:, :-1]
    inside[:, :-1] &= water[:, 1:]
    return inside


def beach_air(level_number, room, art, terrain=None, raised=None, scene=None):
    """Read one room: art is its drawing (background and foreground), scene its
    DesertScene for where the native animations draw."""
    picture = Image.alpha_composite(art.background, art.foreground).convert('RGB')
    rgb = numpy.asarray(picture)
    keep_out = animation_boxes(scene)
    return BeachAir(read_shores(rgb, keep_out), open_water(rgb, keep_out), rgb[..., 1] <= DEEP_GREEN)


def wander(count, rng, lengths):
    """[column] 0 to 1, changing smoothly along a shore: waves of these lengths mixed."""
    position = numpy.arange(count)
    mix = numpy.zeros(count)
    for low, high in lengths:
        mix += numpy.sin(position * 2 * math.pi / rng.uniform(low, high) + rng.uniform(0, 2 * math.pi))
    return (mix / len(lengths) + 1) / 2


def broken_line(count, rng, pieces, breaks):
    """[column] the piece of a broken line there (0, 1, ...), or -1 between pieces."""
    line = numpy.full(count, -1)
    x, piece = -rng.randint(0, pieces[1]), 0
    while x < count:
        length = rng.randint(*pieces)
        line[max(0, x):max(0, x + length)] = piece
        x += length + rng.randint(*breaks)
        piece += 1
    return line


@dataclass(eq=False)
class Wave:
    born: int                   # its first tick coming in, where it comes first
    swell: int
    rise: int
    hold: int
    fall: int
    strength: float
    delay: numpy.ndarray        # [column] ticks it comes there after born
    lobes: numpy.ndarray        # [column] share of the reach, 1 - LOBE_DEPTH to 1
    swell_line: numpy.ndarray   # [column] whether its line coming in is drawn there
    crest_pale: numpy.ndarray   # [column] whether its crest pixel there is pale
    thick: numpy.ndarray        # [column] whether its foam there is two pixels deep
    back_foam: numpy.ndarray    # [column] whether foam stays at its front going back
    lace: numpy.ndarray         # [column] ticks its lace stays there once it goes back, or 0
    jitter: numpy.ndarray       # [column] ticks more or less the sand it wets stays wet

    @property
    def end(self):
        return self.born + int(self.delay.max()) + self.swell + self.rise + self.hold + self.fall

    def on_sand(self, tick):
        """[column] its ticks on the sand there (negative: still coming in)."""
        return tick - self.born - self.delay - self.swell

    def coming(self, tick):
        """[column] how far it has come in over the water, 0 to 1, or NaN."""
        age = self.on_sand(tick) + self.swell
        inside = (age >= 0) & (age < self.swell)
        return numpy.where(inside, (age + 1) / max(1, self.swell), numpy.nan)

    def height(self, tick):
        """[column] how far up the sand it is, 0 to 1."""
        age = self.on_sand(tick)
        top = self.rise + self.hold
        up = numpy.sin(numpy.pi / 2 * (age + 1) / self.rise)
        down = numpy.cos(numpy.pi / 2 * (age - top + 1) / self.fall)
        height = numpy.where(age < self.rise, up, numpy.where(age < top, 1.0, down))
        return numpy.where((age >= 0) & (age < top + self.fall), height, 0.0)

    def going_back(self, tick):
        """[column] whether it is going back there."""
        return self.on_sand(tick) >= self.rise + self.hold

    def peaked(self, tick):
        """[column] whether this is its first tick going back there."""
        return self.on_sand(tick) == self.rise + self.hold


def new_wave(shore, born, rng, noise):
    count = len(shore.xs)
    swell = rng.randint(*SWELL_TICKS) if shore.reach.max() >= SWELL_REACH else 0
    lobes = 1 - LOBE_DEPTH * (1 - wander(count, rng, LOBE_LENGTHS))
    # From one end or the other, a little unevenly.
    along = numpy.arange(count) if rng.random() < 0.5 else numpy.arange(count)[::-1]
    delay = along / rng.uniform(*SLANT_SPEED) + SLANT_WOBBLE * wander(count, rng, LOBE_LENGTHS)
    delay = numpy.rint(delay - delay.min()).astype(int)
    chance = noise.random((3, count))
    pieces = broken_line(count, rng, LACE_PIECES, LACE_BREAKS)
    ticks = noise.integers(LACE_TICKS[0], LACE_TICKS[1] + 1, pieces.max() + 2)[pieces + 1]
    lace = numpy.where(pieces >= 0, ticks + noise.integers(-1, 2, count), 0)
    jitter = noise.integers(-WET_JITTER, WET_JITTER + 1, count)
    return Wave(born, swell, rng.randint(*RISE_TICKS), rng.randint(*HOLD_TICKS), rng.randint(*FALL_TICKS),
                rng.uniform(*WAVE_STRENGTH), delay, lobes,
                broken_line(count, rng, SWELL_DASHES, SWELL_BREAKS) >= 0,
                chance[0] < CREST_PALE, (chance[2] < THICK_FOAM) & (shore.reach >= THICK_REACH),
                chance[1] < BACK_FOAM, lace, jitter)


@dataclass(eq=False)
class Surf:
    """The waves of one shore, and the sand they left wet."""

    shore: Shore
    rng: random.Random
    waves: list = field(default_factory=list)
    wait: int = 0
    covered: numpy.ndarray | None = None   # [column] sand pixels the water covers now
    leader: numpy.ndarray | None = None    # [column] index in waves of the wave there, or -1
    wet: numpy.ndarray | None = None       # [column] sand pixels from the edge still wet
    dry_next: numpy.ndarray | None = None  # [column] tick the wet edge goes back a pixel
    drying: numpy.ndarray | None = None    # [column] whether the wet edge is going back
    # [column, k] tick a lace pixel goes (0: none).
    lace_until: numpy.ndarray | None = None

    def __post_init__(self):
        count, depth = len(self.shore.xs), self.shore.depth
        self.noise = numpy.random.default_rng(self.rng.getrandbits(32))
        self.covered = numpy.zeros(count, dtype=int)
        self.leader = numpy.full(count, -1)
        self.wet = numpy.zeros(count, dtype=int)
        self.dry_next = numpy.zeros(count, dtype=int)
        self.drying = numpy.zeros(count, dtype=bool)
        self.lace_until = numpy.zeros((count, depth), dtype=int)
        low, high = WET_HOLD
        self.hold = numpy.rint(low + (high - low) * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        low, high = DRY_STEP
        self.dry_step = numpy.rint(low + (high - low) * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        self.jitter = numpy.zeros(count, dtype=int)
        self.wait = self.rng.randint(*FIRST_WAVE)
        # As the last waves left it.
        start = numpy.rint(WET_START * self.shore.room * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        self.wet = numpy.minimum(start, self.shore.room)
        self.drying = self.wet > 0
        self.dry_next = self.noise.integers(1, DRY_STEP[1] + 1, count)

    def advance(self, tick):
        shore = self.shore
        self.wait -= 1
        if self.wait <= 0:
            self.waves.append(new_wave(shore, tick, self.rng, self.noise))
            self.wait = self.rng.randint(*TICKS_BETWEEN_WAVES)
        self.waves = [wave for wave in self.waves if wave.end > tick]
        count = len(shore.xs)
        covered, leader = numpy.zeros(count, dtype=int), numpy.full(count, -1)
        rising = numpy.zeros(count, dtype=bool)
        for index, wave in enumerate(self.waves):
            height = wave.height(tick)
            up = numpy.rint(shore.reach * wave.strength * wave.lobes * height).astype(int)
            up = numpy.minimum(numpy.where(height >= SHOWS_FROM, numpy.maximum(up, 1), up), shore.room)
            ahead = up > covered
            covered[ahead], leader[ahead] = up[ahead], index
            rising[ahead] = ~wave.going_back(tick)[ahead]
            # Its lace, where it reached.
            peak = numpy.minimum(numpy.rint(shore.reach * wave.strength * wave.lobes).astype(int), shore.room)
            columns = numpy.nonzero(wave.peaked(tick) & (peak > 1) & (wave.lace > 0))[0]
            self.lace_until[columns, peak[columns] - 1] = tick + wave.lace[columns]
            if wave.born == tick:
                self.jitter = wave.jitter
        self.covered, self.leader = covered, leader
        # The sand under the water is wet, and stays so a while after; then its wet edge
        # goes back towards the water.
        under = covered >= self.wet
        self.wet[under] = covered[under]
        self.dry_next[under] = tick + numpy.maximum(1, self.hold[under] + self.jitter[under])
        self.drying[under] = False
        going = ~under & (tick >= self.dry_next)
        self.wet[going] -= 1
        self.dry_next[going] = tick + self.dry_step[going]
        self.drying[going] = True
        # A wave coming up the sand takes the lace of the last.
        self.lace_until[(numpy.arange(shore.depth)[None, :] < covered[:, None]) & rising[:, None]] = 0

    def pixels(self, tick):
        """(xs, ys, [n, RGB]) of what to draw, in order."""
        shore = self.shore
        rows = shore.pixel_rows()
        xs = numpy.broadcast_to(shore.xs[:, None], rows.shape)
        k = numpy.arange(shore.depth)[None, :]
        covered = self.covered[:, None]
        parts = []
        # Wet sand, its edge a shade lighter while it goes back.
        wet = (k >= covered) & (k < self.wet[:, None])
        if wet.any():
            edge = (k == self.wet[:, None] - 1) & self.drying[:, None]
            colours = numpy.where(edge[..., None], shore.drying, shore.wet)
            parts.append((xs[wet], rows[wet], colours[wet]))
        # The water's film over the sand, foam at its front.
        film = k < covered
        if film.any():
            colours = numpy.empty((*film.shape, 3), dtype=int)
            colours[:] = shore.film[:, None, :]
            self.paint_foam(tick, colours)
            parts.append((xs[film], rows[film], colours[film]))
        # Lace where a wave reached, left on the sand as the water goes back.
        lace = self.lace_until > tick
        if lace.any():
            left = (self.lace_until - tick)[..., None]
            colours = numpy.where(left <= LACE_FADES, FOAM_FADED, numpy.where(left <= LACE_PALE, FOAM_PALE, FOAM))
            parts.append((xs[lace], rows[lace], colours[lace]))
        # Waves coming in over the water.
        sea_rows = None
        for wave in self.waves:
            share = wave.coming(tick)
            coming = ~numpy.isnan(share)
            if not coming.any():
                continue
            if sea_rows is None:
                sea_rows = shore.sea_rows()
            out = SWELL_OUT * shore.reach * wave.strength * wave.lobes * (1 - numpy.nan_to_num(share))
            out = numpy.rint(out).astype(int).clip(0, shore.sea.shape[1] - 1)
            columns = numpy.arange(len(shore.xs))
            drawn = coming & wave.swell_line & (shore.reach >= SWELL_REACH) & shore.sea[columns, out]
            if drawn.any():
                parts.append((shore.xs[drawn], sea_rows[columns[drawn], out[drawn]],
                              numpy.broadcast_to(numpy.array(SHALLOW), (int(drawn.sum()), 3))))
        return parts

    def paint_foam(self, tick, colours):
        """The foam at the front of each column's water, into colours ([column, k, RGB])."""
        columns = numpy.nonzero(self.covered > 0)[0]
        for index, wave in enumerate(self.waves):
            mine = columns[self.leader[columns] == index]
            if not len(mine):
                continue
            back = wave.going_back(tick)[mine]
            kept = mine[back & wave.back_foam[mine]]
            colours[kept, self.covered[kept] - 1] = numpy.where(wave.crest_pale[kept, None], FOAM_FADED, FOAM_PALE)
            up = mine[~back]
            colours[up, self.covered[up] - 1] = numpy.where(wave.crest_pale[up, None], FOAM_PALE, FOAM)
            deep = up[wave.thick[up] & (self.covered[up] >= 3)]
            colours[deep, self.covered[deep] - 2] = FOAM_PALE


@dataclass(frozen=True)
class Glint:
    x: int
    y: int
    length: int
    born: int
    steps: tuple
    colours: tuple

    @property
    def end(self):
        return self.born + len(self.steps)

    def pixels(self, tick, open_water):
        """[(x, y, colour)] of it on a tick, on open water only."""
        step = self.steps[tick - self.born]
        middle = self.x + (self.length - 1) // 2
        drawn = []
        for x in range(self.x, self.x + self.length):
            if 0 <= x < WIDTH and open_water[self.y, x]:
                shade = step if x == middle else min(step, 1)
                drawn.append((x, self.y, self.colours[shade]))
        return drawn


@dataclass(eq=False)
class Glints:
    """The sun glinting on a room's water."""

    air: BeachAir
    rng: random.Random
    glints: list = field(default_factory=list)

    def __post_init__(self):
        self.noise = numpy.random.default_rng(self.rng.getrandbits(32))
        self.ys, self.xs = self.air.glint_points
        # Each pixel's chance, the deep sea's DEEP_GLINTS times the lagoon's.
        weight = numpy.where(self.air.deep[self.ys, self.xs], DEEP_GLINTS, 1.0) if len(self.xs) else numpy.ones(0)
        self.rate = GLINT_RATE * weight.sum() / 1000
        self.chances = numpy.cumsum(weight) / weight.sum() if len(self.xs) else weight

    def advance(self, tick):
        self.glints = [glint for glint in self.glints if glint.end > tick]
        if not len(self.xs):
            return
        for _ in range(self.noise.poisson(self.rate)):
            index = min(int(numpy.searchsorted(self.chances, self.noise.random())), len(self.xs) - 1)
            y, x = int(self.ys[index]), int(self.xs[index])
            share = min(1.0, max(0.0, (y - HORIZON_Y) / (NEAR_Y - HORIZON_Y)))
            length = 1 + int(self.noise.random() * GLINT_LONGEST * share)
            colours = DEEP_GLINT if self.air.deep[y, x] else LAGOON_GLINT
            self.glints.append(Glint(x - (length - 1) // 2, y, min(length, GLINT_LONGEST), tick,
                                     GLINT_STEPS[int(self.noise.integers(len(GLINT_STEPS)))], colours))

    def pixels(self, tick):
        drawn = [pixel for glint in self.glints if glint.born <= tick < glint.end
                 for pixel in glint.pixels(tick, self.air.open_water)]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


@dataclass(eq=False)
class BeachAmbience:
    room: int
    air: BeachAir
    rng: random.Random = field(default_factory=random.Random)
    surf: list = field(default_factory=list)
    glints: Glints | None = None
    sounds: list = field(default_factory=list)
    tick: int = 0

    def __post_init__(self):
        self.surf = [Surf(shore, random.Random(self.rng.random())) for shore in self.air.shores]
        self.glints = Glints(self.air, random.Random(self.rng.random()))

    def see_gates(self, art):
        """Nothing on the beach watches the gates."""

    def advance(self, terrain=None, footing=None, thuds=(), shakes=()):
        """One game tick."""
        self.tick += 1
        for surf in self.surf:
            surf.advance(self.tick)
        self.glints.advance(self.tick)

    def draw(self, frame):
        parts = [part for surf in self.surf for part in surf.pixels(self.tick)]
        parts += self.glints.pixels(self.tick)
        if not parts:
            return frame
        pixels = numpy.array(frame)
        for xs, ys, colours in parts:
            pixels[ys, xs, :3] = colours
        return Image.fromarray(pixels, frame.mode)
