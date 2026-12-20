"""Level one's optional ambience (a port addition): the palace and the white rooftops.

The original rooftops have no birds, clouds or dust. This draws them while Ambient
effects (Options page, under Display; Alt+A) is on, the switch the caves', the ruins'
and the beach's ambience share. It reads each room from its own drawing. The clouds
mix the painted sky with the pale stone colour. The effects advance once per game
tick and have a private random generator.

The palace has the escape's white doves, a moving curtain, a guard at the
window and glints on broken glass. Clouds drift over the open roofs. Exposed
ledges shed plaster and boots dislodge grit on the market pavement or
splinters on the docks. Other flocks and circling kites are disabled.
See docs/ROOFTOP_AMBIENCE.md for the individual effects.
"""

import math
import random
from dataclasses import dataclass, field, replace
from functools import cache
from pathlib import Path

import numpy
from PIL import Image

from pop2 import market_cat, palace_doves
from pop2.control_mapping import RUN_CYCLE_SEQUENCE
from pop2.harbor import DOCK_ROW, SHIP_ROOM
from pop2.market_breeze import STALL, MarketStall, market_breeze
from pop2.render_opening import ROOF_GLASS_FRAMES
from pop2.terrain import TILE_HEIGHT, TILE_WIDTH, floor_y

ROOFTOP_LEVELS = frozenset({1})
WIDTH, HEIGHT = 10 * TILE_WIDTH, 3 * TILE_HEIGHT + 5
# Rooms above and below one another overlap by the five rows of the top margin.
ROOM_TALL = 3 * TILE_HEIGHT

# The painted sky of the rooftops: eight blues, darkest at the top, dithered between
# bands. Only these are sky; the palace's tiles and the lattices have blues of their own.
SKY_RAMP = ((68, 104, 255), (75, 114, 255), (82, 124, 255), (88, 134, 255), (95, 144, 255),
            (102, 154, 255), (109, 164, 255), (116, 174, 255))


def sprite(inks, *rows):
    """((dx, dy, rgb), ...) of a picture drawn as rows of letters ('.' is clear): dx from
    its middle column, dy up from its last row (its feet, or its belly flying)."""
    middle, foot = len(rows[0]) // 2, len(rows) - 1
    return tuple((x - middle, y - foot, inks[letter]) for y, row in enumerate(rows) for x, letter in enumerate(row)
                 if letter != '.')


def mirrored(picture):
    """The picture facing the other way, about its middle column."""
    return tuple((-dx, dy, rgb) for dx, dy, rgb in picture)


# Draw the birds in profile facing right, then mirror them for leftward flight.
# White plumage stands out against the sky even at the smaller dove scale.
PIGEON_INKS = dict(K=(22, 18, 20), B=(56, 51, 54), D=(56, 51, 54), S=(99, 86, 104), N=(52, 125, 149),
                   G=(132, 123, 123), L=(167, 156, 170), U=(167, 156, 170), W=(181, 181, 189), P=(183, 82, 97))
DOVE_INKS = dict(M=(120, 102, 117), E=(132, 123, 123),
                 K=(22, 18, 20), B=(206, 166, 165), D=(167, 156, 170), S=(247, 244, 234), N=(247, 244, 234),
                 G=(235, 231, 218), L=(247, 244, 234), U=(181, 181, 189), W=(255, 255, 231), P=(183, 82, 97))
KITE_INKS = dict(D=(66, 50, 49), d=(107, 90, 83))

# Flying, a bird is as big as it is standing (the beach's gull looked a thin stick in the
# air): the same plump body, four rows deep, and a wing as long as the bird.
BIRD_POSES = dict(
    stand=('..........SSS..',
           '.........SSKSB.',
           '.........SNSS..',
           '........SNNN...',
           '...GGGGGNNNW...',
           '.GGGGGGGGLLWW..',
           'DDDGDGDGLLLWW..',
           '.DDDGDGDLLLLW..',
           '....GGUUUUUU...',
           '......P..P.....'),
    sit=('..........SSS..',
         '.........SSKSB.',
         '.........SNSS..',
         '...GGGGGSNNN...',
         '.GGGGGGGGLLWW..',
         'DDDGDGDGLLLWW..',
         '.DDDGDGDLLLLW..',
         '....GGUUUUUU...'),
    peck=('...............',
          '...............',
          '...GGGGG.......',
          '.GGGGGGGLLW....',
          'DDDGDGDGLLLW...',
          '.DDDGDGDLLLSS..',
          '....GGUUUUUNS..',
          '...........SSK.',
          '......P..P..B..'),
    look=('.........SSS...',
          '........BKSSS..',
          '.........SSNS..',
          '........SNNN...',
          '...GGGGGNNNW...',
          '.GGGGGGGGLLWW..',
          'DDDGDGDGLLLWW..',
          '.DDDGDGDLLLLW..',
          '....GGUUUUUU...',
          '......P..P.....'),
    up=('......DDD........',
        '.....DGGGD.......',
        '.....GGGGG.......',
        '......GGGGG......',
        '.......GGGG..SSS.',
        '...DGGGGGGGGSSSKB',
        'DDDGGGGLLLLLWNS..',
        '.DDDGLLLLLLLW....',
        '....GUUUUUUU.....'),
    level=('.....DGGGGGG.....',
           '...DGGGGGGGGG.SSS',
           'DDDGGGGGLLLLWSSKB',
           '.DDDGLLLLLLLWNS..',
           '....GUUUUUUUW....'),
    down=('.............SSS.',
          '...DGGGGGGGGGSSKB',
          'DDDGGGGLLLLLWNS..',
          '.DDDGLLLLLLLW....',
          '....GUUGGGGU.....',
          '.......GGGG......',
          '......GGGGG......',
          '.....DGGGD.......',
          '......DDD........'),
    glide=('.....DGG.........',
           '....DGGGGG.......',
           '...DGGGGGGGG.SSS.',
           'DDDGGGGGLLLLWSSKB',
           '.DDDGLLLLLLLWNS..',
           '....GUUUUUUUW....'),
    flare=('..DGG..........',
           '..DGGG.........',
           '...DGGG...SSS..',
           '...DGGGG.SSKSB.',
           '....DGGGGSNSS..',
           '....DGGLLLNNW..',
           '...DDGGLLLLLW..',
           '..DDD.GLLLLW...',
           '..DD...UUUU....',
           '.......P..P....'),
)
DOVE_POSES = dict(
    sit=('.......SS..',
         '......SKSB.',
         '...GGGNSS..',
         'DDGGLLLLW..',
         '..DUUUUUW..'),
    peck=('...GGGG....',
          'DDGGLLLLW..',
          '..DUUUUNSS.',
          '.....P.PSKB'),
    look=('......SS...',
          '.....BSKS..',
          '......NSS..',
          '...GGGNNW..',
          'DDGGLLLLW..',
          '..DUUUUUW..',
          '.....P.P...'),
    up=('....DGG......',
        '....DGGG.....',
        '.....GGGG.SS.',
        '..DGGGGGLSKSB',
        'DDGLLLLLWN...',
        '...DUUUUW....'),
    level=('....DGGGG..SS',
           '..DGGGLLLWSKB',
           'DDGLLLLLLWN..',
           '...DUUUUW....'),
    down=('...........SS',
          '..DGGGLLLWSKB',
          'DDGLLLLLLWN..',
          '...DUUGGGW...',
          '.....GGG.....',
          '.....DG......'),
    glide=('....DGG......',
           '...DGGGGG..SS',
           '..DGGGLLLWSKB',
           'DDGLLLLLLWN..',
           '...DUUUUW....'),
    flare=('.DG.......',
           '.DGG..SS..',
           '..DGGSKSB.',
           '..DGLLNS..',
           '.DDGLLLW..',
           '....UUU...',
           '....P.P...'),
)
KITE_POSES = dict(
    soar=('dD.......Dd',
          '..DDd.dDD..',
          '....DDD....',
          '....D.D....'),
    bank=('Dd.........',
          '.DDd.......',
          '...DDDdDDd.',
          '....D.D..Dd'),
)


def bird_poses(inks, drawings=BIRD_POSES):
    """{(pose, facing): picture} of a bird in its inks; facing 1 is right."""
    poses = {}
    for name, rows in drawings.items():
        right = sprite(inks, *rows)
        poses[name, 1] = right
        poses[name, 0] = mirrored(right)
    return poses


PIGEON = bird_poses(PIGEON_INKS)
DOVE = bird_poses(DOVE_INKS, DOVE_POSES)
DOVE.update(bird_poses(DOVE_INKS, palace_doves.POSES))
KITE = {(name, facing): (sprite(KITE_INKS, *rows) if facing else mirrored(sprite(KITE_INKS, *rows)))
        for name, rows in KITE_POSES.items() for facing in (0, 1)}


# Reading a room
#
# A bird stands on a lit flat top with nothing nearer above it: the near rails of the
# roofs and the palace's parapet (the top edge of the scenery drawn in front of the
# characters), the tips of the merlons' finials, and tops of further walls and towers
# with the open sky over them. The walks themselves are behind the rails, out of sight.
CLEAR_ABOVE = 12            # rows of nothing nearer over a perch
SHORTEST_LEDGE = 9          # columns of a flat top a bird stands on
LEDGE_END = 4               # columns kept clear at each end of it
LIGHT_TOP = 170             # luminance of a lit top
TIP_RISE = 3                # a finial's tip stands this far over the columns beside it
TIP_WIDTH = 3               # columns at most
TIP_SIDE = 3                # columns out from the tip the lower sides are looked for
TOP_MARGIN = 14             # rows at the top of a room: a top there is the room above's
BIRDS_APART = 13            # columns between two birds on one ledge
# The palace, where the birds are white doves: its rooms (port numbering) and, in the
# room where the palace ends, the columns it covers.
DOVE_SPANS = {3: (0, 510), 1: (0, 510), 4: (0, 510), 2: (250, 510)}
# The street and harbour have a separate sky palette and no rooftop perches.
STREET_AND_HARBOR = frozenset({14, 15, 18})


def luminance(rgb):
    return rgb[..., 0] * 0.3 + rgb[..., 1] * 0.59 + rgb[..., 2] * 0.11


def pack(rgb):
    rgb = numpy.asarray(rgb, dtype=numpy.int32)
    return (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]


SKY_KEYS = pack(numpy.array(SKY_RAMP))


def sky_steps(rgb, keys=SKY_KEYS):
    """[y, x] the place of each pixel of the painted sky on its ramp (0 the darkest, at
    the top), -1 where something else is painted."""
    pixels = pack(rgb)
    steps = numpy.full(pixels.shape, -1, dtype=numpy.int8)
    for place, key in enumerate(keys):
        steps[pixels == key] = place
    return steps


@dataclass(frozen=True)
class Perch:
    """Where birds stand: columns x0 to x1 of a flat top whose surface is row y (their
    feet on the row above it). row is the floor row its scenery stands in front of the
    characters on (a bird on it is drawn over a character on that floor or a higher one),
    -1 behind them all. A tip holds one bird, on x0."""

    x0: int
    x1: int
    y: int
    row: int = -1
    tip: bool = False

    def spots(self):
        """The columns a bird can stand on, BIRDS_APART apart."""
        if self.tip:
            return (self.x0,)
        count = (self.x1 - self.x0) // BIRDS_APART + 1
        if count == 1:
            return ((self.x0 + self.x1) // 2,)
        step = (self.x1 - self.x0) / (count - 1)
        return tuple(round(self.x0 + step * index) for index in range(count))


def runs_above(mask):
    """[y, x] how many rows straight above each pixel are in mask (not counting it)."""
    runs = numpy.zeros(mask.shape, dtype=numpy.int32)
    for y in range(1, mask.shape[0]):
        runs[y] = numpy.where(mask[y - 1], runs[y - 1] + 1, 0)
    return runs


def find_perches(rgb, steps, front, covered):
    """(Perch, ...) of a room: rgb its drawing, steps its sky (sky_steps), front where its
    scenery in front of the characters is, covered {row: what of it is in front of a
    character on that floor}."""
    sky = steps >= 0
    lit = luminance(rgb.astype(numpy.float32)) >= LIGHT_TOP
    front_top = numpy.zeros_like(front)
    front_top[1:] = front[1:] & ~front[:-1]
    front_top &= runs_above(~front) >= CLEAR_ABOVE
    far_top = ~front & ~sky & (runs_above(sky) >= CLEAR_ABOVE)
    tops = (front_top | far_top) & lit
    tops[:TOP_MARGIN] = False
    perches = []

    def row_of(x, y):
        rows = [row for row, mask in covered.items() if 0 <= row <= 2 and mask[y, x]]
        return max(rows) if rows else -1

    height, width = tops.shape
    for y in range(TOP_MARGIN, height):
        columns = numpy.flatnonzero(tops[y])
        if not len(columns):
            continue
        breaks = numpy.flatnonzero(numpy.diff(columns) > 1)
        for start, end in zip(numpy.r_[0, breaks + 1], numpy.r_[breaks, len(columns) - 1]):
            x0, x1 = int(columns[start]), int(columns[end])
            if x1 - x0 + 1 >= SHORTEST_LEDGE:
                middle = (x0 + x1) // 2
                if x1 - x0 + 1 - 2 * LEDGE_END >= 1:
                    perches.append(Perch(x0 + LEDGE_END, x1 - LEDGE_END, y, row_of(middle, y)))
            elif x1 - x0 + 1 <= TIP_WIDTH and front_top[y, x0]:
                middle = (x0 + x1) // 2
                sides = (x0 - TIP_SIDE, x1 + TIP_SIDE)
                if all(0 <= side < width and front[y + TIP_RISE:y + TIP_RISE + 30, side].any()
                       and not front[y:y + TIP_RISE, side].any() for side in sides):
                    perches.append(Perch(middle, middle, y, row_of(middle, y), tip=True))
    return tuple(perches)


@dataclass(eq=False)
class Window:
    """The start room's window, the one the Prince crashes out of: its opening ([y, x]
    in the box left, top, right, bottom: the dark of the room behind and the curtain
    hanging in it), its sill (the row under the opening), the middle column of it, the
    resting curtain stirred on the wind ({(columns its hem gathers in, tick of it): picture}) and drawn aside
    by the guard ({tick of it: picture}), the dark of the room alone and the resting
    curtain alone ([y, x] in the box) and the colour of the dark on each row of the box."""

    box: tuple
    inside: numpy.ndarray
    sill: int
    middle: int = 0
    stirs: dict = field(default_factory=dict)
    asides: dict = field(default_factory=dict)
    dark: numpy.ndarray | None = None
    drape: numpy.ndarray | None = None
    dark_rows: numpy.ndarray | None = None

    def jamb(self, row):
        """The first column of the opening on a row of the room (its left side)."""
        left, top, _right, _bottom = self.box
        columns = numpy.flatnonzero(self.inside[min(max(row - top, 0), len(self.inside) - 1)])
        return left + int(columns[0]) if len(columns) else left

    def far(self, row):
        """The last column of the opening on a row of the room (its right side)."""
        left, top, right, _bottom = self.box
        columns = numpy.flatnonzero(self.inside[min(max(row - top, 0), len(self.inside) - 1)])
        return left + int(columns[-1]) if len(columns) else right - 1

    def drawn_edge(self, row):
        """The first column of the curtain drawn aside by the guard on a row of the room
        (its left edge), or the column after the opening's right side."""
        picture = self.asides.get(CURTAIN_STEPS - 1)
        if picture is not None:
            alpha = numpy.asarray(picture.getchannel('A'))
            y = row - (CURTAIN_AT[1] - picture.height)
            columns = numpy.flatnonzero(alpha[y]) if 0 <= y < len(alpha) else ()
            if len(columns):
                return CURTAIN_AT[0] + int(columns[0])
        return self.far(row) + 1


# The window of level one's opening (native room 4, port room 3): the curtain the game
# draws there hangs from tile column 5 of the top row (pop2.render_opening's curtain).
WINDOW_ROOM = 3
WINDOW_BOX = (258, 28, 298, 118)
WINDOW_DARK = 48            # luminance of the room seen through it
# The surviving bars attach to the arch, the left jamb and the sill.
# Leave the curtain and guard's face clear. Bar endpoints and pane
# pixels use room coordinates.
LATTICE_MIDDLE = (273, 37, 273, 46)             # its middle bar, red as the other windows' middle bars
LATTICE_BARS = (
    (270, 39, 272, 43), (272, 39, 270, 43),     # an X left of it,
    (270, 44, 273, 46),                         # the cross bar under them, broken off at it
    (264, 57, 268, 60),                         # a corner by the side: a cross bar from it,
    (264, 53, 266, 57), (266, 53, 264, 56),     # an X on it, hanging from the side
    (267, 101, 267, 96), (271, 103, 271, 100),  # bars standing up from the sill
    (264, 97, 268, 100),                        # and a cross bar's stub
)
LATTICE_PANES = (
    (271, 39, 'e'), (271, 40, 'g'), (272, 40, 'g'), (270, 41, 'd'), (272, 41, 'd'), (270, 42, 'd'),   # in the X
    (269, 46, 'd'), (270, 46, 'g'), (271, 46, 'g'), (270, 47, 'd'),   # hanging from the cross bar
    (265, 53, 'e'), (264, 54, 'd'), (264, 55, 'e'), (266, 54, 'g'), (266, 55, 'd'),   # in the corner's X,
    (265, 56, 'e'), (265, 57, 'g'),                                   # between its feet,
    (264, 58, 'g'), (266, 58, 'g'), (267, 58, 'd'), (264, 59, 'd'), (265, 59, 'g'), (264, 60, 'd'),   # below it
    (264, 95, 'e'), (264, 96, 'd'), (265, 96, 'e'), (265, 97, 'g'), (265, 99, 'e'), (266, 100, 'g'),  # by the sill's
)
# One dove per column along the sloping right edge of the balcony.
EDGE_SPOTS = palace_doves.EDGE_SPOTS
EDGE_BELOW = 150            # the edge is the first thing painted under the sky below this row


def edge_perches(steps, row_below=EDGE_BELOW):
    """(Perch, ...) of one bird each on the balcony's sloping edge: its top at EDGE_SPOTS."""
    perches = []
    for x in EDGE_SPOTS:
        painted = numpy.flatnonzero(steps[row_below:, x] < 0)
        if len(painted):
            perches.append(Perch(x, x, row_below + int(painted[0]), -1, True))
    return tuple(perches)


# Only the changed pixels relative to draw_opening_curtain at each game tick.
# Index 0 keeps the native drawing, 1 exposes the room, the rest paint cloth.
# Each row holds four 78 x 72 edits starting at tick 1. The extra column on
# the left lets the returning hem reach past the native redraw rectangle.
CURTAIN_EDIT_BOX = (264, 40, 342, 112)


@cache
def curtain_edits():
    left, top, right, bottom = CURTAIN_EDIT_BOX
    width, height = right - left, bottom - top
    edits = {}
    with Image.open(Path(__file__).with_name('rooftop_curtain.png')) as sheet:
        for y in range(0, sheet.height, height):
            for x in range(0, sheet.width, width):
                cel = sheet.crop((x, y, x + width, y + height))
                changed = cel.point([0] + [255] * 255, 'L')
                cel.info['transparency'] = 1
                edits[len(edits) + 1] = cel.convert('RGBA'), changed
    return edits


def escape_curtain_tick(opening, scene):
    """Continue the hem on the window clock after the escape stops at tick 20."""
    if opening.active:
        # Frame zero still shows the hanging drape behind the impact.
        return opening.tick or None
    if (scene is not None and scene.crash_at is not None and not scene.guard_done
            and scene.curtain_stir() is None):
        return scene.now - scene.crash_at
    return None


@cache
def near_glass():
    """Two chips crossing the trailing arm and the tip of the vest at the crash."""
    colours = {'b': (116, 174, 255), 'g': (218, 206, 163), 'w': (255, 255, 231)}
    chips = Image.new('RGBA', (15, 18))
    for x, y, rows in (
        (7, 0, ('..bgbg', '.bgwgb', '...bgbg', '....bgwb', '.....bgb', '......bg', '.......b')),
        (0, 13, ('.bgbg', '..bwgb', '..bgbgb', '....gbb', '......b')),
    ):
        for j, row in enumerate(rows):
            for i, ink in enumerate(row):
                if ink != '.':
                    chips.putpixel((x + i, y + j), (*colours[ink], 255))
    return chips


# The curtain at rest in it (SHAP 3596, as the scene places it: pop2.render_opening's
# ROOF_GLASS_OFFSETS from tile column 5 of the top row).
CURTAIN_SHAPE = 3596
CURTAIN_AT = (5 * TILE_WIDTH + 11, TILE_HEIGHT + 5 - 18)


def resting_curtain_picture():
    """The resting curtain's picture (RGBA), or None without it."""
    try:
        from pop2.render_opening import decode_ctbl, decode_shap, load_resource_file

        roof = load_resource_file('Rooftops.rsrc')
        return decode_shap(roof['SHAP'][CURTAIN_SHAPE]['data'], decode_ctbl(roof['CTBL'][3500]['data']))
    except (FileNotFoundError, KeyError, OSError):
        return None


def resting_curtain():
    """[y, x] of the window box the resting curtain covers, or None without it."""
    image = resting_curtain_picture()
    if image is None:
        return None
    left, top, right, bottom = WINDOW_BOX
    layer = Image.new('RGBA', (WIDTH, HEIGHT))
    layer.paste(image, (CURTAIN_AT[0], CURTAIN_AT[1] - image.height), image)
    return numpy.asarray(layer.getchannel('A'))[top:bottom, left:right] > 0


def read_window(background):
    rgb = numpy.asarray(background.convert('RGB'), dtype=numpy.int32)
    left, top, right, bottom = WINDOW_BOX
    dark = luminance(rgb[top:bottom, left:right].astype(numpy.float32)) < WINDOW_DARK
    curtain = resting_curtain()
    inside = dark | curtain if curtain is not None else dark
    rows = numpy.flatnonzero(dark.any(axis=1))
    sill = top + int(rows[-1]) + 1 if len(rows) else bottom
    # The middle of the opening a little above the sill, where a man's chest would be.
    columns = numpy.flatnonzero(inside[max(0, sill - top - 30)])
    middle = left + (int(columns[0] + columns[-1]) // 2 if len(columns) else (right - left) // 2)
    # The dark of each row, for what the curtain stirred or drawn aside shows of the room.
    box = rgb[top:bottom, left:right]
    shades = [numpy.median(box[row][dark[row]], axis=0) if dark[row].any() else None for row in range(len(box))]
    known = [row for row, shade in enumerate(shades) if shade is not None]
    dark_rows = numpy.array([shades[min(known, key=lambda other: abs(other - row))] if known else (0, 0, 0)
                             for row in range(len(box))], dtype=numpy.uint8)
    picture = resting_curtain_picture()
    stirs = {}
    if picture is not None:
        rows = numpy.clip(CURTAIN_AT[1] - picture.height - top + numpy.arange(picture.height), 0, len(box) - 1)
        # The room of the opening left of each row's cloth, for it to swing out into.
        alpha = numpy.asarray(picture.getchannel('A'))
        room = numpy.zeros(picture.height, dtype=int)
        for y, row in enumerate(rows):
            x0 = cloth_span(alpha[y])[0]
            opening = numpy.flatnonzero(dark[row])
            if x0 is not None and len(opening):
                room[y] = max(0, CURTAIN_AT[0] + x0 - (left + int(opening[0])))
        # Not a row out further than those beside it, nor more than a column further than
        # the row under it: the hem on the sill stays, the cloth above it bellies out.
        room = numpy.array([room[max(0, y - 1):y + 2].min() for y in range(len(room))])
        for y in range(len(room) - 2, -1, -1):
            room[y] = min(room[y], room[y + 1] + 1)
        stirs = {(pixels, step): stirred_curtain(picture, dark_rows[rows], room, stir_shifts(picture.height, pixels, step))
                 for pixels in CURTAIN_STIRS for step in range(CURTAIN_STIR_STEPS)}
    asides = {} if picture is None else {step: curtain_pushed_aside(picture, curtain_shares(picture.height, step))
                                         for step in range(CURTAIN_STEPS)}
    return Window(WINDOW_BOX, inside, sill, middle, stirs, asides, dark,
                  curtain if curtain is not None else numpy.zeros_like(dark), dark_rows)


def curtain_shares(height, step):
    """The share of the way (0 to 1, a little more as the hem swings past) each of the
    curtain's rows (height of them) is drawn aside on this tick (step) of the guard
    drawing it: the row his hand holds first, the rows away from it after, the hem last."""
    held = round(CURTAIN_HELD * (height - 1))
    rows = numpy.arange(height)
    above, below = numpy.minimum(rows, held), numpy.maximum(rows, held)
    depth = (below - held) / max(1, height - 1 - held)
    lag = CURTAIN_LAG[0] * (held - above) / max(1, held) + CURTAIN_LAG[1] * depth
    way = numpy.clip((step + 1 - lag) / CURTAIN_DRAW, 0, 1)
    # Yanked: quickest at first, slowing as it gathers; the lower rows swing past near the
    # end (most three quarters of the way along) and come back.
    swing = CURTAIN_SWING * depth * way ** 3 * (1 - way) * 256 / 27
    return 1 - (1 - way) ** 2 + swing


def curtain_pushed_aside(picture, shares):
    """The resting curtain drawn aside by the guard, each row shares (one for each, or
    one for all) of the way, 0 to 1: gathered against its own right end, at 1 into
    CURTAIN_BUNCH of its width (at least CURTAIN_BUNCH_LEAST pixels), its folds squeezed
    together."""
    rgba = numpy.asarray(picture.convert('RGBA'))
    out = numpy.zeros_like(rgba)
    shares = numpy.broadcast_to(numpy.asarray(shares, dtype=float), rgba.shape[:1])
    for y in range(rgba.shape[0]):
        opaque = numpy.flatnonzero(rgba[y, :, 3])
        if not len(opaque):
            continue
        x0, x1 = int(opaque[0]), int(opaque[-1])
        span = x1 - x0 + 1
        least = min(span, max(CURTAIN_BUNCH_LEAST, round(span * CURTAIN_BUNCH)))
        kept = max(1, round(span - shares[y] * (span - least)))
        # Both ends of the row are kept: its right edge where it was, its left gathered to it.
        row = rgba[y, x0 + (numpy.arange(kept) * (span - 1) + (kept - 1) // 2) // max(1, kept - 1)]
        # A gap in the cloth would show the room's dark: the cloth beside it instead.
        for x in range(1, kept):
            if not row[x, 3]:
                row[x] = row[x - 1]
        out[y, x1 - kept + 1:x1 + 1] = row
    return Image.fromarray(out, 'RGBA')


def stir_way(tick):
    """The share of its gathering in a row of the curtain is at, tick ticks into its stir
    (CURTAIN_GUST, eased between: slow at each turn)."""
    for (start, share), (end, after) in zip(CURTAIN_GUST, CURTAIN_GUST[1:]):
        if start <= tick < end:
            way = (tick - start) / (end - start)
            return share + (after - share) * (1 - math.cos(math.pi * way)) / 2
    return 0.0


def stir_shifts(height, pixels, step):
    """The columns each of the curtain's rows (height of them) is gathered in by on this
    tick (step) of a stir that gathers its hem in by pixels, less than none as it swings
    back out past where it hangs: the top hanging still, a row the more and the later the
    nearer the hem, so that the stir runs down it."""
    still = int(height * CURTAIN_STILL)
    depth = numpy.clip((numpy.arange(height) - still) / max(1, height - 1 - still), 0, 1)
    ways = numpy.array([stir_way(step + 1 - CURTAIN_RIPPLE * row) for row in depth])
    return numpy.rint(pixels * depth ** 1.5 * ways).astype(int)


def resampled_row(row, kept):
    """A row of the curtain's cloth (RGBA, opaque end to end) squeezed or spread into kept
    columns, both its ends kept, its folds bunched or spread the most by its free left end
    and hardly at all by its right; a gap in the cloth filled with the cloth beside it."""
    span = len(row)
    if kept == span:
        return row.copy()
    # Columns from the right end: the further left, the more they are drawn together.
    back = numpy.arange(kept)[::-1]
    reach = back + (span - kept) * (back / max(1, kept - 1)) ** 2
    out = row[span - 1 - numpy.rint(reach).astype(int)].copy()
    for x in range(1, kept):
        if not out[x, 3]:
            out[x] = out[x - 1]
    return out


def cloth_span(alpha):
    """The first and last columns of a row of the curtain's cloth (alpha, the row's), a
    pixel's gap in it kept, (None, None) for none: a pixel apart beyond a wider gap is the
    window's, not the cloth's."""
    opaque = numpy.flatnonzero(alpha)
    if not len(opaque):
        return None, None
    ends = numpy.flatnonzero(numpy.diff(opaque) > 2)
    return int(opaque[0]), int(opaque[ends[0]] if len(ends) else opaque[-1])


def stirred_curtain(picture, dark, room, shifts):
    """The resting curtain (picture) with each row gathered in against the right end of its
    cloth by its shifts, or let out to the left when less than none, no further than the
    room of the opening beside it (room: columns of it left of each row's cloth), as a
    picture reaching CURTAIN_MARGIN columns further left than the game's; where its left
    edge leaves the painting behind, the room's dark (dark: that of each of the picture's
    rows)."""
    rgba = numpy.asarray(picture.convert('RGBA'))
    height, width = rgba.shape[:2]
    out = numpy.zeros((height, width + CURTAIN_MARGIN, 4), dtype=numpy.uint8)
    out[:, CURTAIN_MARGIN:] = rgba
    for y in range(height):
        x0, x1 = cloth_span(rgba[y, :, 3])
        if x0 is None:
            continue
        span = x1 - x0 + 1
        kept = max(1, span - max(int(shifts[y]), -int(room[y]), -CURTAIN_MARGIN))
        if kept == span:
            continue
        x0, x1 = x0 + CURTAIN_MARGIN, x1 + CURTAIN_MARGIN
        out[y, x1 - kept + 1:x1 + 1] = resampled_row(rgba[y, x0 - CURTAIN_MARGIN:x1 - CURTAIN_MARGIN + 1], kept)
        if kept < span:
            out[y, x0:x1 - kept + 1, :3] = dark[y]
            out[y, x0:x1 - kept + 1, 3] = 255
    return Image.fromarray(out, 'RGBA')


@dataclass(frozen=True)
class PlasterLip:
    x: int
    y: int
    row: int
    outward: int


def plaster_lips(room, art, covered):
    """Exposed corners where the walking plane meets the painted side of the roof."""
    from pop2.render_opening import roof_ledge_width

    if room in DUSTY_FLOORS:
        # The market shop's raised cornice belongs to a single CUST painting.
        return (PlasterLip(225, 104, 0, -1),)
    if room in WOODEN_FLOORS:
        return ()
    lips = []
    for ledge in art.ledges:
        col = roof_ledge_width(room, ledge.row, ledge.row, floor_y(ledge.row))
        if col >= ledge.alpha.width:
            continue
        crest = ledge.alpha.crop((col, 0, col + 1, ledge.alpha.height)).getbbox()
        if crest is None:
            continue
        x, y = ledge.x + col, ledge.y + crest[1]
        if 0 <= x < WIDTH and 0 <= y < HEIGHT and not covered[ledge.row][y, x]:
            lips.append(PlasterLip(x, y, ledge.row, 1))
    return tuple(lips)


@dataclass(eq=False)
class RooftopAir:
    """A room read for the ambience."""

    room: int
    steps: numpy.ndarray                # the painted sky's ramp place, -1 off the sky
    perches: tuple = ()
    covered: dict = field(default_factory=dict)  # {row: [y, x] scenery in front of that floor}
    window: Window | None = None
    shards: tuple = ()
    doves: tuple | None = None          # the columns of the palace's white doves
    edge: tuple = ()                    # the perches of the escape's doves, the only birds of the room
    fall: tuple | None = None           # (glass_frames(), glass_ground()) where the crash's glass comes down
    lips: tuple = ()                    # exposed plaster corners at the Prince's depth
    harbor_rgb: numpy.ndarray | None = None
    stall: MarketStall | None = None

    @property
    def sky(self):
        return self.steps >= 0

    def dove_at(self, x):
        return self.doves is not None and self.doves[0] <= x < self.doves[1]


def rooftop_air(level_number, room, art, terrain=None, raised=None):
    """A room of the rooftops read from its drawing (art: its RooftopRoom)."""
    covered = {row: numpy.asarray(mask) > 0 for row, mask in art.actor_occlusion.items()}
    lips = plaster_lips(room, art, covered)
    rgb = numpy.asarray(art.flattened().convert('RGB'))
    if room in STREET_AND_HARBOR:
        return RooftopAir(room, numpy.full((HEIGHT, WIDTH), -1, dtype=numpy.int8), (), covered,
                          lips=lips, harbor_rgb=rgb,
                          stall=MarketStall(art) if room == market_cat.MARKET else None)
    steps = sky_steps(rgb)
    front = numpy.asarray(art.foreground.getchannel('A')) > 0
    window = read_window(art.background) if (level_number, room) == (1, WINDOW_ROOM) else None
    fall = None
    if window is not None:
        frames, ground = glass_frames(), glass_ground(steps)
        fall = (frames, ground) if frames is not None and ground is not None else None
    return RooftopAir(room, steps, find_perches(rgb, steps, front, covered), covered, window,
                      window_glass(window) if window is not None else (), DOVE_SPANS.get(room),
                      edge_perches(steps) if window is not None else (), fall, lips)


# The birds
#
# Each room's perches have a few birds from the start (white doves at the palace, grey
# pigeons on the rooftops), always the same for a level begun with the same seed. Perched,
# a bird stands, pecks at the stone, turns its head, shuffles along, turns about and now
# and then sits down. The Prince running near (not walking carefully), coming right up
# to it, landing hard nearby or a sword fight near frighten it: within a few ticks of
# each other the birds near go up together, wings beating, and fly off, most on to a
# perch in a room next door, away from him, some off over the roofs for good. A room the
# birds have left stays empty when he comes back.
PIGEONS_A_ROOM = (2, 5)
DOVES_A_ROOM = (2, 4)
# Keep the additional room flocks disabled. The escape has its own flock.
ROOM_BIRDS = False
SITTING = 0.2               # the share of birds sitting when he first comes
RUNNING = 4                 # pixels a tick he moves running
FLEE_RUNNING = 72           # columns: him running this near frightens a bird
FLEE_NEAR = 28              # columns: him this near at all
FLEE_ROWS = 110             # rows: no further above or below
FLEE_LANDING = 120          # columns from a hard landing of his
FLEE_FIGHT = 150            # columns from a sword fight
FLEE_GUARD = 56             # columns from a guard running
CAREFUL_NEAR = 16           # walking carefully, only this near
FLOCK_NEAR = (48, 30)       # columns and rows: a bird this near one going up goes too
REACT = (0, 3)              # ticks before a frightened bird is up
SITTING_REACT = 2           # more for a sitting bird
AWAY = 0.3                  # the share of frightened pigeons that leave the roofs
DOVES_AWAY = 0.75           # of doves, the palace's
REFUGE_APART = 160          # columns from him at least, landing in his own room
SPEED = dict(pigeon=(7.0, 8.6), dove=(6.0, 7.4))   # pixels a tick: across a room in five seconds
RISE = (5, 8)               # ticks climbing off the perch, beating hard
CLIMB = (2.6, 3.4)          # pixels a tick up as it leaves
BEATS = (2, 5)              # wing beats in a burst
GLIDES = (4, 12)            # ticks gliding between bursts
FLARE = 4                   # ticks coming down, wings up and legs down
TURNING = 0.25              # how quickly a flying bird turns to where it is going
OFF = 80                    # pixels past the world, or over it, a bird leaving is gone
WINGBEAT = ('up', 'level', 'down', 'level')
BIRD_ROOM = (11, 7)         # columns and rows flying birds keep between them
# Its doings perched: (act, weight, ticks).
ACTS = (('stand', 0.34, (18, 60)), ('peck', 0.24, (2, 5)), ('look', 0.18, (8, 30)),
        ('turn', 0.1, (4, 8)), ('shuffle', 0.1, (3, 7)), ('sit', 0.04, (72, 200)))


@dataclass(eq=False)
class Bird:
    kind: str                       # 'pigeon' or 'dove'
    x: float                        # world place of its feet (its belly flying)
    y: float
    facing: int = 1
    state: str = 'perched'          # perched, rising, flying, landing, gone
    perch: tuple | None = None      # (room, perch index, spot index) it is on or going to
    front: int = -1                 # the floor row its perch is in front of, -1 behind
    pose: str = 'stand'
    acts: list = field(default_factory=list)   # [(pose, ticks, step)] still to do
    vx: float = 0.0
    vy: float = 0.0
    speed: float = 4.5
    target: tuple | None = None     # (x, y) it flies to
    beat: int = 0
    flaps: int = 0
    glide: int = 0
    timer: int = 0
    fright: int | None = None       # ticks before it is up, once frightened
    away: bool = False
    attached: int = 0               # ticks it is still by its perch, drawn whole
    refuge: int | None = None       # the room it is to land in, once frightened
    threat: float = 0.0             # where what frightened it was
    near: bool = False              # flying by the near scenery, drawn over it, not only on the sky
    heading: float | None = None    # bolting: radians over the level it flies off at, None steering to its target
    flight: palace_doves.Flight | None = None

    @property
    def flying(self):
        return self.state in ('rising', 'flying', 'landing')


def bird_pictures(kind):
    return DOVE if kind == 'dove' else PIGEON


class Flock:
    """The birds of the whole level, in world places (room k at its layout origin)."""

    def __init__(self, rng, layout):
        self.rng = rng
        self.layout = layout
        self.birds = []
        self.perches = {}           # {room: (Perch, ...)}
        self.taken = set()          # (room, perch index, spot index)
        xs = [x for x, _y in layout.values()]
        ys = [y for _x, y in layout.values()]
        self.bounds = (min(xs) - OFF, min(ys) - OFF, max(xs) + WIDTH + OFF, max(ys) + HEIGHT + OFF)

    def spot_place(self, room, perch_index, spot_index):
        ox, oy = self.layout[room]
        perch = self.perches[room][perch_index]
        return ox + perch.spots()[spot_index], oy + perch.y - 1

    def join(self, room, air, rng, doves=DOVES_A_ROOM, pigeons_a_room=PIGEONS_A_ROOM):
        """The room's perches, and its birds from the start."""
        perches = self.perches[room] = air.perches + air.edge
        spots = [(index, spot) for index, perch in enumerate(perches) for spot in range(len(perch.spots()))]
        if not spots:
            return
        rng.shuffle(spots)
        if air.edge:
            # The escape's doves on the edge, and no other birds.
            white, pigeons = [item for item in spots if item[0] >= len(air.perches)], []
        else:
            white = [item for item in spots if air.dove_at(perches[item[0]].spots()[item[1]])]
            pigeons = [item for item in spots if item not in white]
        for kind, free, count in (('dove', white, doves), ('pigeon', pigeons, pigeons_a_room)):
            if not free:
                continue
            # A few together: the first where it lands, the rest on spots near it.
            first = free[0]
            near = sorted(free, key=lambda item: abs(perches[item[0]].spots()[item[1]]
                                                     - perches[first[0]].spots()[first[1]]))
            for index, spot in near[:rng.randint(*count)]:
                key = (room, index, spot)
                x, y = self.spot_place(*key)
                bird = Bird(kind, float(x), float(y), rng.choice((0, 1)), perch=key,
                            front=perches[index].row, speed=rng.uniform(*SPEED[kind]))
                if rng.random() < SITTING:
                    bird.acts = [('sit', rng.randint(*ACTS[-1][2]), 0)]
                self.taken.add(key)
                self.birds.append(bird)

    # Perched

    def next_act(self, bird):
        rng = self.rng
        roll, total = rng.random(), 0.0
        for act, weight, ticks in ACTS:
            total += weight
            if roll < total:
                break
        if act == 'peck':
            for _ in range(rng.randint(*ticks)):
                bird.acts += [('peck', rng.randint(2, 3), 0), ('stand', rng.randint(2, 4), 0)]
        elif act == 'turn':
            bird.facing = 1 - bird.facing
            bird.acts.append(('stand', rng.randint(*ticks), 0))
        elif act == 'shuffle':
            way = 1 if bird.facing else -1
            room, index, _spot = bird.perch
            perch = self.perches[room][index]
            ox, _oy = self.layout[room]
            reach = rng.randint(*ticks)
            room_x = int(bird.x) - ox
            if perch.tip or not perch.x0 <= room_x + way * reach <= perch.x1:
                way, reach = -way, reach if not perch.tip else 0
                bird.facing = 1 if way > 0 else 0
            if perch.tip or not perch.x0 <= room_x + way * reach <= perch.x1:
                reach = 0
            bird.acts += [('stand', 1, way)] * reach + [('stand', rng.randint(4, 12), 0)]
        else:
            bird.acts.append((act, rng.randint(*ticks), 0))

    def idle(self, bird):
        if bird.flight is not None:
            bird.flight.gather(bird)
            return
        if not bird.acts:
            self.next_act(bird)
        pose, ticks, step = bird.acts[0]
        bird.pose = pose
        bird.x += step
        if ticks <= 1:
            bird.acts.pop(0)
        else:
            bird.acts[0] = (pose, ticks - 1, step)

    # Frights

    def frightened_by(self, bird, threats):
        """Whether any threat ((x, y, reach), ...) is near enough to the bird."""
        return any(abs(bird.x - x) <= reach and abs(bird.y - y) <= FLEE_ROWS for x, y, reach in threats)

    def frighten(self, birds, threat_x, room):
        """These perched birds go up within a few ticks of each other, for a refuge
        chosen once for all of them."""
        rng = self.rng
        refuge = self.refuge(room, threat_x)
        for bird in birds:
            bird.fright = rng.randint(*REACT) + (SITTING_REACT if bird.pose == 'sit' else 0)
            bird.away = rng.random() < (DOVES_AWAY if bird.kind == 'dove' else AWAY) or refuge is None
            bird.refuge = refuge
            bird.threat = threat_x

    def refuge(self, room, threat_x):
        """A room for frightened birds to land in: one next door, away from the threat
        (or towards it, over its head, if there is none the other way), or the far end
        of their own; None for none."""
        ox, _oy = self.layout[room]
        here = [room] if any(abs(ox + spot - threat_x) >= REFUGE_APART
                             for perch in self.perches.get(room, ()) for spot in perch.spots()) else []
        sides = sorted((other for other in self.perches if other != room and self.layout[other][1] == self.layout[room][1]
                        and abs(self.layout[other][0] - ox) == WIDTH),
                       key=lambda other: -abs(self.layout[other][0] + WIDTH / 2 - threat_x))
        choices = sides + here
        return choices[0] if choices else None

    def landing_spot(self, bird, refuge, threat_x):
        """A free spot in the refuge room, far from the threat, near its flockmates'."""
        spots = [(refuge, index, spot) for index, perch in enumerate(self.perches.get(refuge, ()))
                 for spot in range(len(perch.spots())) if (refuge, index, spot) not in self.taken]
        spots = [key for key in spots if abs(self.spot_place(*key)[0] - threat_x) >= REFUGE_APART]
        if not spots:
            return None
        self.rng.shuffle(spots)
        return min(spots[:6], key=lambda key: abs(self.spot_place(*key)[0] - bird.x) * 0.3
                   + abs(self.spot_place(*key)[1] - bird.y))

    def take_off(self, bird):
        rng = self.rng
        if bird.perch is not None:
            self.taken.discard(bird.perch)
        threat = bird.threat
        way = 1 if bird.x >= threat else -1
        bird.facing = 1 if way > 0 else 0
        bird.state = 'rising'
        bird.timer = rng.randint(*RISE)
        bird.vx = way * rng.uniform(1.5, 2.5)
        bird.vy = -rng.uniform(*CLIMB)
        bird.beat = rng.randrange(2)
        bird.attached = 6
        refuge, bird.refuge = bird.refuge, None
        bird.target = None
        if bird.flight is not None:
            bird.state, bird.away, bird.near, bird.perch, bird.front = 'flying', True, True, None, -1
            return
        # Off a near rail it flies by the near scenery, in front of the far roofs.
        bird.near = bird.front >= 0
        if not bird.away and refuge is not None:
            key = self.landing_spot(bird, refuge, threat)
            if key is not None:
                self.taken.add(key)
                bird.perch = key
                bird.target = self.spot_place(*key)
                bird.front = self.perches[key[0]][key[1]].row
                bird.near = bird.near or bird.front >= 0
                return
        # Off over the roofs: up and away from him, out of the world.
        bird.away = True
        bird.perch = None
        bird.front = -1
        left, top, right, _bottom = self.bounds
        bird.target = (right if way > 0 else left, top - rng.uniform(0, 120))

    # Flying

    def wing(self, bird):
        rng = self.rng
        if bird.glide > 0:
            bird.glide -= 1
            bird.pose = 'glide'
            if bird.glide == 0:
                bird.flaps = rng.randint(*BEATS) * 4
            return
        bird.pose = WINGBEAT[bird.beat % 4]
        bird.beat += 1
        if bird.state == 'flying':
            bird.flaps -= 1
            if bird.flaps <= 0:
                bird.glide = rng.randint(*GLIDES)

    def fly(self, bird):
        if bird.attached:
            bird.attached -= 1
        if bird.state == 'rising':
            self.wing(bird)
            bird.x += bird.vx
            bird.y += bird.vy
            bird.vy *= 0.9
            bird.timer -= 1
            if bird.timer <= 0:
                bird.state = 'flying'
                bird.flaps = self.rng.randint(*BEATS) * 4
            return
        if bird.flight is not None:
            bird.flight.advance(bird)
            left, top, right, bottom = self.bounds
            if not (left <= bird.x <= right and top <= bird.y <= bottom):
                bird.state = 'gone'
            return
        if bird.state == 'landing':
            tx, ty = bird.target
            share = 1 / max(1, bird.timer)
            bird.x += (tx - bird.x) * share
            bird.y += (ty - bird.y) * share
            bird.pose = 'flare'
            bird.timer -= 1
            bird.attached = 6
            if bird.timer <= 0:
                bird.x, bird.y = float(tx), float(ty)
                bird.state, bird.pose, bird.acts, bird.target = 'perched', 'stand', [], None
            return
        tx, ty = bird.target
        desired_x, desired_y = tx - bird.x, ty - bird.y
        distance = math.hypot(desired_x, desired_y)
        speed = bird.speed
        if not bird.away:
            if distance <= speed * FLARE + 1:
                bird.state, bird.timer = 'landing', FLARE
                bird.facing = 1 if tx >= bird.x else 0
                return
            # It slows as it comes down to its perch.
            speed = max(2.0, min(speed, distance / 6))
        if distance:
            bird.vx += (desired_x / distance * speed - bird.vx) * TURNING
            bird.vy += (desired_y / distance * speed - bird.vy) * TURNING
        self.wing(bird)
        bird.x += bird.vx
        bird.y += bird.vy
        if abs(bird.vx) > 0.4:
            bird.facing = 1 if bird.vx > 0 else 0
        left, top, right, bottom = self.bounds
        if bird.away and not (left <= bird.x <= right and top <= bird.y <= bottom):
            bird.state = 'gone'

    def advance(self, room, threats, noise_x):
        """One tick: threats ((x, y, reach), ...) in world places, from the Prince's room;
        noise_x where the nearest of them is, for the way the birds go."""
        startled = [bird for bird in self.birds if bird.state == 'perched' and bird.fright is None
                    and self.frightened_by(bird, threats)]
        if startled:
            # One going up takes those by it up with it: a flock bursts up together.
            startled += [bird for bird in self.birds if bird.state == 'perched' and bird.fright is None
                         and bird not in startled and any(other.perch[0] == bird.perch[0]
                                                          and abs(other.x - bird.x) <= FLOCK_NEAR[0]
                                                          and abs(other.y - bird.y) <= FLOCK_NEAR[1]
                                                          for other in startled)]
            self.frighten(startled, noise_x, room)
        for bird in self.birds:
            if bird.state == 'perched':
                if bird.fright is not None:
                    bird.fright -= 1
                    if bird.fright < 0:
                        bird.fright = None
                        self.take_off(bird)
                        self.fly(bird)
                        continue
                self.idle(bird)
            elif bird.flying:
                self.fly(bird)
        self.birds = [bird for bird in self.birds if bird.state != 'gone']
        self.keep_apart()

    def keep_apart(self):
        """Flying birds too close edge apart, a pixel a tick, rather than fly through one
        another as a white lump."""
        flying = [bird for bird in self.birds if bird.state in ('rising', 'flying')]
        for index, bird in enumerate(flying):
            for other in flying[index + 1:]:
                dx, dy = other.x - bird.x, other.y - bird.y
                if abs(dx) < BIRD_ROOM[0] and abs(dy) < BIRD_ROOM[1]:
                    if abs(dy) * BIRD_ROOM[0] >= abs(dx) * BIRD_ROOM[1]:
                        way = 0.5 if dy >= 0 else -0.5
                        bird.y -= way
                        other.y += way
                    else:
                        way = 0.5 if dx > 0 else -0.5
                        bird.x -= way
                        other.x += way
        palace_doves.separate([bird for bird in flying if bird.flight is not None])

    def pictures(self, origin, sky, front_floor):
        """(behind, in front) [(xs, ys, colours)] of the birds over the room at origin:
        flying far ones only on its sky, those by a perch in front of the Prince's
        floor (row front_floor) drawn again over him."""
        ox, oy = origin
        behind, ahead = [], []
        for bird in self.birds:
            x, y = int(round(bird.x)) - ox, int(round(bird.y)) - oy
            if not (-16 <= x < WIDTH + 16 and -16 <= y < HEIGHT + 16):
                continue
            picture = bird_pictures(bird.kind)[bird.pose, bird.facing]
            xs = numpy.array([x + dx for dx, _dy, _rgb in picture])
            ys = numpy.array([y + dy for _dx, dy, _rgb in picture])
            colours = numpy.array([rgb for _dx, _dy, rgb in picture], dtype=numpy.uint8)
            inside = (xs >= 0) & (xs < WIDTH) & (ys >= 0) & (ys < HEIGHT)
            xs, ys, colours = xs[inside], ys[inside], colours[inside]
            whole = bird.state == 'perched' or bird.attached
            if not whole and not bird.near:
                keep = sky[ys, xs]
                xs, ys, colours = xs[keep], ys[keep], colours[keep]
            part = (xs, ys, colours)
            if whole and bird.front >= 0 and front_floor is not None and front_floor <= bird.front:
                ahead.append(part)
            behind.append(part)
        return behind, ahead


# Kites
#
# Two black kites circle high over the city, specks nine pixels across, wings held out
# and now and then banked as they turn. Each circles a while on a rising draught (a
# circle seen from the side, so a flat ellipse), then glides on to another somewhere
# else over the roofs, so that from any room one may come into sight. Only on the sky.
KITES = 0                   # keep the white roofs clear
KITE_ROWS = (18, 72)        # rows of the top rooms they circle in
KITE_RADIUS = (26, 54)
KITE_LAP = (200, 340)       # ticks a circle
KITE_CIRCLING = (300, 720)  # ticks circling before gliding on
KITE_GLIDE = (0.9, 1.3)     # pixels a tick gliding on
KITE_FLAT = 0.35            # how flat a circle looks from the side
KITE_BANKED = 0.82          # turning (banked) where its circle is this far round to a side
KITE_REACH = 320            # pixels round the rooftops they keep to
KITE_NEAR = 380             # they glide on to circle within this of the Prince, so that he sees them
KITE_TRIES = 8              # places tried for one over the open sky


@dataclass(eq=False)
class Kite:
    cx: float
    cy: float
    radius: float
    angle: float
    turn: float
    timer: int
    speed: float = 1.1
    gliding: tuple | None = None    # (x, y) it glides to
    x: float = 0.0
    y: float = 0.0
    facing: int = 1
    pose: str = 'soar'


class Kites:
    def __init__(self, rng, layout, sky_at=None, count=None):
        self.rng = rng
        # Whether a world place is on the open sky: True, False, or None in a room not read.
        self.sky_at = sky_at or (lambda x, y: None)
        top = min(y for _x, y in layout.values())
        xs = [x for x, y in layout.values() if y == top]
        self.area = (min(xs) - KITE_REACH, top + KITE_ROWS[0], max(xs) + WIDTH + KITE_REACH, top + KITE_ROWS[1])
        self.kites = [self.new_kite() for _ in range(KITES if count is None else count)]
        for kite in self.kites:
            self.place(kite)

    def new_kite(self):
        rng = self.rng
        left, top, right, bottom = self.area
        return Kite(rng.uniform(left, right), rng.uniform(top, bottom), rng.uniform(*KITE_RADIUS),
                    rng.uniform(0, 2 * math.pi), rng.choice((-1, 1)) * 2 * math.pi / rng.randint(*KITE_LAP),
                    rng.randint(*KITE_CIRCLING), rng.uniform(*KITE_GLIDE))

    def open_place(self, near_x=None):
        """A place to circle over, near near_x if given, on the open sky if one of a few
        tries is: circling behind a wall the whole time no one would see it."""
        rng = self.rng
        left, top, right, bottom = self.area
        places = []
        for _try in range(KITE_TRIES):
            x = rng.uniform(left, right) if near_x is None else near_x + rng.uniform(-KITE_NEAR, KITE_NEAR)
            places.append((min(right, max(left, x)), rng.uniform(top, bottom)))
        seen = [self.sky_at(*place) for place in places]
        # The sky seen open first, then a room not read yet, then any.
        for wanted in (True, None):
            if wanted in seen:
                return places[seen.index(wanted)]
        return places[0]

    def settle(self, near_x):
        """Each kite circling somewhere near near_x over the open sky, from the start."""
        for kite in self.kites:
            kite.cx, kite.cy = self.open_place(near_x)
            self.place(kite)

    def place(self, kite):
        kite.x = kite.cx + kite.radius * math.cos(kite.angle)
        kite.y = kite.cy + kite.radius * KITE_FLAT * math.sin(kite.angle)

    def advance(self, near_x=None):
        """One tick; near_x the world column the Prince is at, if he is about."""
        rng = self.rng
        left, top, right, bottom = self.area
        for kite in self.kites:
            if kite.gliding is None:
                kite.angle += kite.turn
                was = kite.x
                self.place(kite)
                if abs(kite.x - was) > 0.05:
                    kite.facing = 1 if kite.x > was else 0
                kite.pose = 'bank' if abs(math.cos(kite.angle)) > KITE_BANKED else 'soar'
                kite.timer -= 1
                if kite.timer <= 0:
                    kite.gliding = self.open_place(near_x)
                continue
            tx, ty = kite.gliding
            dx, dy = tx - kite.x, ty - kite.y
            distance = math.hypot(dx, dy)
            kite.pose = 'soar'
            if distance <= kite.speed:
                # Circling again from where it is, without a jump.
                kite.gliding = None
                kite.timer = rng.randint(*KITE_CIRCLING)
                kite.cx = kite.x - kite.radius * math.cos(kite.angle)
                kite.cy = kite.y - kite.radius * KITE_FLAT * math.sin(kite.angle)
                continue
            kite.x += dx / distance * kite.speed
            kite.y += dy / distance * kite.speed
            kite.facing = 1 if dx > 0 else 0

    def pictures(self, origin, sky):
        ox, oy = origin
        parts = []
        for kite in self.kites:
            x, y = int(round(kite.x)) - ox, int(round(kite.y)) - oy
            if not (-8 <= x < WIDTH + 8 and -8 <= y < HEIGHT + 8):
                continue
            parts.append(on_sky(KITE[kite.pose, kite.facing], x, y, sky))
        return parts


def on_sky(picture, x, y, sky):
    """(xs, ys, colours) of a picture at x, y, only where the room's sky shows."""
    xs = numpy.array([x + dx for dx, _dy, _rgb in picture])
    ys = numpy.array([y + dy for _dx, dy, _rgb in picture])
    colours = numpy.array([rgb for _dx, _dy, rgb in picture], dtype=numpy.uint8)
    keep = (xs >= 0) & (xs < WIDTH) & (ys >= 0) & (ys < HEIGHT)
    keep[keep] = sky[ys[keep], xs[keep]]
    return xs[keep], ys[keep], colours[keep]


# Seven original pixel drawings. Four high, sunlit clouds and three smaller banks
# low in the sky. Each 32-row cell of the sheet holds one drawing at display size.
@cache
def cloud_drawings():
    drawings = []
    with Image.open(Path(__file__).with_name('rooftop_clouds.png')) as sheet:
        for top in range(0, sheet.height, 32):
            cell = sheet.crop((0, top, sheet.width, top + 32))
            ink = numpy.asarray(cell.crop(cell.getbbox()))
            ys, xs = numpy.nonzero(ink)
            drawings.append((xs, ys, ink[ys, xs], ink.shape[1], ink.shape[0]))
    return tuple(drawings)


# A single lookup for each painted sky blue and each tone in the drawing. The
# foot of a cloud takes more colour from the sky than its sunlit crest.
CLOUD_LIGHT = (235, 231, 218)  # sunlit plaster, Rooftops CTBL 3500


def cloud_colours(ramp=SKY_RAMP, cover=(0, 0.13, 0.27, 0.44, 0.60, 0.76, 0.90)):
    sky = numpy.array(ramp)[:, None, :]
    cover = numpy.array(cover)[:, None]
    return numpy.rint(sky + cover * (CLOUD_LIGHT - sky)).astype(numpy.uint8)


CLOUD_COLOURS = cloud_colours()


@dataclass(frozen=True)
class SkyCloud:
    x: int
    y: int
    drawing: int
    ticks_per_pixel: int


class Clouds:
    def __init__(self, rng, layout):
        top = min(y for x, y in layout.values())
        xs = [x for x, y in layout.values() if y == top]
        # Wrap out of view, a room beyond the last accessible sky on each side.
        self.left = min(xs) - WIDTH
        self.span = max(xs) + 2 * WIDTH - self.left
        self.tick = 0
        self.clouds = []
        # The open sky beside the escape window starts near world column 350.
        # The other clusters are spaced across the continuous skyline. The
        # lower banks travel more slowly and never catch the high clouds.
        for drawings, spacing, anchor, row, spread, speed in (
                ((4, 5, 6), 735, 132, 139, 23, 10),
                ((0, 1, 2, 3), 650, 395, 62, 25, 4)):
            count = max(1, round(self.span / spacing))
            step = self.span / count
            order = rng.sample(drawings, len(drawings))
            for i in range(count):
                jitter = 15 if i == 0 else int(step * 0.18)
                x = round(anchor + i * step) + rng.randint(-jitter, jitter)
                y = top + row + rng.randint(-spread, spread)
                self.clouds.append(SkyCloud(x, y, order[i % len(order)], speed))

    def advance(self):
        self.tick += 1

    def pictures(self, origin, steps):
        ox, oy = origin
        parts = []
        drawings = cloud_drawings()
        for cloud in self.clouds:
            dx, dy, tones, width, height = drawings[cloud.drawing]
            travel = self.tick // cloud.ticks_per_pixel
            x = self.left + (cloud.x + travel - self.left) % self.span - ox
            y = cloud.y - oy
            if x + width <= 0 or x >= WIDTH or y + height <= 0 or y >= HEIGHT:
                continue
            xs, ys = x + dx, y + dy
            inside = (xs >= 0) & (xs < WIDTH) & (ys >= 0) & (ys < HEIGHT)
            xs, ys, inks = xs[inside], ys[inside], tones[inside]
            sky = steps[ys, xs]
            seen = sky >= 0
            if seen.any():
                parts.append((xs[seen], ys[seen], CLOUD_COLOURS[sky[seen], inks[seen]]))
        return parts


# Small banks in the sea haze. Positions start at the ship room and run
# across the pier and into the gap above the market cliffs.
HARBOR_CLOUDS = (
    SkyCloud(16, 49, 5, 14),
    SkyCloud(238, 83, 6, 18),
    SkyCloud(WIDTH + 17, 81, 4, 18),
    SkyCloud(WIDTH + 227, 35, 2, 14),
    SkyCloud(2 * WIDTH - 13, 61, 5, 18),
    SkyCloud(2 * WIDTH + 250, 36, 4, 14),
)
HARBOR_BLUES = ((112, 176, 240), (128, 176, 240), (144, 192, 240))
HARBOR_SKY_KEYS = pack(HARBOR_BLUES)
HORIZON = 125
# The original sky repeats the same 51 columns of high-contrast dots.
# Keep the colours at the zenith and horizon, with smaller steps in between.
HARBOR_RAMP = ((112, 176, 240), (118, 176, 240), (124, 176, 240), (128, 177, 240),
               (132, 180, 240), (136, 184, 240), (140, 188, 240), (144, 192, 240))
HARBOR_COLOURS = cloud_colours(HARBOR_RAMP, (0, 0.08, 0.17, 0.27, 0.42, 0.48, 0.54))


@cache
def harbor_haze(offset):
    """Fixed pixel grain for each stretch of sky. Only the clouds move."""
    rows = (4, 18, 29, 44, 59, 74, 89, 109)
    level = numpy.interp(numpy.arange(HORIZON), rows, numpy.arange(len(HARBOR_RAMP)))
    rng = numpy.random.default_rng(3501 + offset % (3 * WIDTH))
    grain = rng.uniform(-0.5, 0.5, (HORIZON, WIDTH))
    steps = numpy.rint(level[:, None] + grain).clip(0, len(HARBOR_RAMP) - 1).astype(numpy.uint8)
    return steps, numpy.array(HARBOR_RAMP, dtype=numpy.uint8)[steps]


def harbor_sky(offset, tick):
    steps, clear = harbor_haze(offset)
    sky = clear.copy()
    for cloud in HARBOR_CLOUDS:
        dx, dy, tones, width, _ = cloud_drawings()[cloud.drawing]
        # Wrap only once the trailing edge has crossed the room boundary.
        travel = tick // cloud.ticks_per_pixel
        x = (cloud.x + travel - offset + width) % (3 * WIDTH) - width
        if x >= WIDTH:
            continue
        xs, ys = x + dx, cloud.y + dy
        inside = (xs >= 0) & (xs < WIDTH)
        xs, ys = xs[inside], ys[inside]
        sky[ys, xs] = HARBOR_COLOURS[steps[ys, xs], tones[inside]]
    return sky


# What his landings and his hands knock loose
#
# Where he comes down hard (out of a fall, or a jump between roofs) and his feet are seen,
# the floor answers: on the harbour's wooden docks a few small splinters of the boards
# jump from under his feet, turn over, skip once, slide and are gone; in the street a
# small kick of dust rises at his feet and goes. On the palace's roofs nothing: his feet
# are always behind a rail or the roof's edge there, and the palace is swept. Where his
# hands take hold of a ledge, a few grains of plaster come away and fall down the wall.
#
from pop2.cavern_ambience import CAREFUL_STEP_SEQUENCES  # noqa: E402

JUMP_LANDING = 6            # pixels high a jump must have been for its landing to count
LANDING_HARDNESS = (12, 33) # his falling speeds for the gentlest landing and for the hardest
MOST_LANDING_STRIDE = 40    # pixels he can move in the tick he lands
WOODEN_FLOORS = frozenset({15, 18})   # the harbour's docks (pop2.harbor's rooms)
DUSTY_FLOORS = frozenset({14})        # the street
FEET_APART = 5              # columns each side of the foot he lands on to his feet's outer edges
MOST_KNOCKED = 4            # landings' splinters or dust in a room at once
STRIDE_CHANCE = 0.25        # once per eight-pose running cycle, at the flat heel
STRIDE_GAP = 16             # leave the next running cycle quiet, even through a room cut
GUARD_SCUFF_GAP = 12        # ticks between light scrapes from the whole group
GUARD_JUMP_PEAK = 23        # pose 210 of the guard's running jump
SPLINTERS = (2, 6)          # a quiet hop through to a hard fall
SPLINTER_PULL = 0.80        # pixels per tick squared
SPLINTER_BOUNCE = 0.46
SPLINTER_SKIP = 1.55        # minimum downward speed for a long chip to bounce
SPLINTER_FRICTION = 0.52
SPLINTER_LIFE = (8, 14)     # maximum ticks for flakes and long chips respectively
# Weathered wood, with one lighter cut face from the harbour palette.
SPLINTER_INKS = ((116, 100, 83), (133, 116, 100), (141, 125, 108), (168, 149, 133))
SPLINTER_EDGE = (75, 67, 59)
# The tip and heel relative to the centre. The bevel trails the tip as
# the shard turns, with a narrow edge-on drawing between its two faces.
SPLINTER_TURNS = ((1, 0, -1, 0), (1, -1, -1, 0), (0, -1, 0, 1), (-1, -1, 1, 0))
# Tonal clusters on the cobbles, dark to light (Rooftops CTBL 3501).
KICK_INKS = ((141, 116, 92), (159, 133, 108), (184, 168, 133), (202, 176, 141))


def dust_frames(*frames):
    """Outward and vertical offsets and palette indices for each drawing.
    Its bottom scanline sits one pixel above the anchor."""
    return tuple(tuple((start + x, y - len(rows), int(ink)) for y, row in enumerate(rows)
                       for x, ink in enumerate(row) if ink != '.')
                 for start, *rows in frames)


# The thin scrape from a moving sole. A few grains lead its broken outer edge.
DUST_SCUFF = dust_frames(
    (2, '...1', '011.0'),
    (3, '.....2', '..121.1', '0110.0'),
    (4, '......21', '...1221..0', '01.10.0'),
    (6, '.....1.1', '.11.20....1', '..0'),
    (8, '....1..0', '.0....1'),
)

# One short roll of powder following a heavy impact. It first presses along
# the stone, lifts at the outer lip, then tears open from underneath.
DUST_ROLL = dust_frames(
    (1, '....1', '..1221..1', '011100.0'),
    (2, '......21', '....12221', '..1221121.1', '01111000.0'),
    (3, '........21', '......12321', '....12221211..1', '.1122110111.01', '01110.00.0'),
    (5, '.........2.1', '.......12321', '...1.12211211.1', '.121221.011.0', '0101.0..0'),
    (7, '.........21', '.....1.1221.1', '...121211.111..0', '..1101..0.1', '0...0', '.'),
    (9, '........1.1', '....1.1211..1', '..11..110.0', '0...0', '.'),
    (11, '.......1..0', '...0..11..0', '.0..0', '.', '.'),
    (13, '.....0..1', '..0', '.', '.'),
)
KICK_TICKS = len(DUST_ROLL)

# Shadow, broken face and light of the stone, from Rooftops CTBL 3500 and
# the market's CTBL 3501. The chip rolls from the pale outer coat onto
# its darker underside. Beside his sleeve the two faces remain distinct.
PLASTER_INKS = ((119, 90, 107), (198, 181, 156), (231, 206, 173))
MARKET_PLASTER = ((116, 100, 83), (202, 176, 141), (237, 220, 184))
PLASTER_TURNS = dust_frames(
    (-1, '21', '.0'),
    (-1, '.21', '210', '00.'),
    (-1, '.2', '.1', '00'),
    (-1, '21.', '.10', '..0'),
    (-1, '.1', '00'),
    (0, '1'),
)

PLASTER_SLIVER = dust_frames(
    (-1, '21', '.0'),
    (-1, '2210', '.00.'),
    (-1, '..2', '.10', '00.'),
    (0, '2', '1', '0'),
    (-1, '.1', '00'),
    (0, '1'),
)
PLASTER_CRUMB = dust_frames(
    (0, '1', '0'),
    (-1, '21', '10'),
    (-1, '.2', '10', '.0'),
    (-1, '11', '.0'),
    (0, '1', '0'),
    (0, '0'),
)
# (Release tick, outward speed, upward speed, drawings) for each piece.
# The fines have empty drawings. Every piece comes from the same contact.
PLASTER_BREAKS = {
    'flake': ((0, 1.65, 0.75, PLASTER_TURNS), (1, 0.9, 0.6, ()), (3, 1.2, 0.6, ())),
    'split': ((0, 1.65, 1.55, PLASTER_SLIVER), (2, 0.95, 0.45, PLASTER_CRUMB), (3, 1.2, 0.65, ())),
    'trickle': ((0, 1.35, 0.45, ()), (1, 0.9, 0.35, ()), (4, 1.15, 0.45, PLASTER_CRUMB)),
}


# Separate phases on the four white roofs. Each gust uses one flat stretch
# between finials. Keep the movement on the world clock across room cuts.
GUST_START = {0: 78, 9: 12, 10: 60, 11: 4}
# Delay, then (travel, lift) in pixels. The first grain rolls, skips and
# runs out of lift. The two lighter flecks break free a little later.
GUST_GRAINS = (
    (0, ((0, 0), (1, 0), (2, 1), (4, 3), (6, 4), (9, 5), (12, 4), (14, 2),
         (16, 0), (18, 1), (20, 2), (21, 1), (22, 0), (23, 0), (24, 0))),
    (2, ((9, 0), (10, 0), (12, 1), (14, 2), (17, 2), (19, 1), (21, 0), (22, 1), (23, 0))),
    (5, ((1, 0), (2, 1), (4, 3), (6, 3), (8, 2), (11, 0), (13, 1), (15, 0), (16, 0))),
)


def cornice_gust(air, tick, seed):
    """A few loose grains blowing with the clouds, independent of footfalls."""
    if air.room not in GUST_START:
        return
    cycle, age = divmod(tick - GUST_START[air.room] - int(seed * 24), 204)
    second = age >= 76
    if second:
        age -= 76
    if age >= len(GUST_GRAINS[0][1]):
        return
    ledges = [p for p in air.perches if p.row == 1 and p.x1 - p.x0 >= 24
              and (air.steps[p.y - 1, p.x0:p.x1 + 1] >= 0).all()]
    if not ledges:
        return
    turn = cycle * 2 + int(second)
    ledge = ledges[(turn + int(seed * len(ledges))) % len(ledges)]
    # The last roof has a long, uninterrupted rim. Let the wind carry
    # the grains farther there, starting on a different tile each time.
    travel = min(42, ledge.x1 - ledge.x0)
    slack = ledge.x1 - ledge.x0 - travel
    start = ledge.x0 + (turn * TILE_WIDTH + int(seed * slack)) % (slack + 1)
    for index, (delay, path) in enumerate(GUST_GRAINS):
        t = age - delay
        if not 0 <= t < len(path) or (index == 2 and not second):
            continue
        dx, lift = path[t]
        if not second and index == 0:
            lift = round(lift * 0.7)  # the weaker gust stays close to the rim
        x = start + round(dx * travel / 24)
        y = ledge.y - 1 - lift
        if air.steps[y, x] >= 0:
            yield x, y, PLASTER_INKS[2 if lift else 1]
            if lift and index == 0 and air.steps[y + 1, x] >= 0:
                yield x, y + 1, PLASTER_INKS[0]
            elif lift and index == 1 and air.steps[y + 1, x - 1] >= 0:
                yield x - 1, y + 1, PLASTER_INKS[1]


def hard_landing(last, footing, peak):
    """How hard he came down this tick, 0 to 1, or None if he did not: down out of a
    fall, or out of a jump that went at least JUMP_LANDING high (peak, since he left the
    floor); 0 for the gentlest that raises dust, 1 for the hardest, by how fast he was
    coming down."""
    if last is None or footing is None or not footing.on_floor or last.grounded:
        return None
    if not last.falling and peak < JUMP_LANDING:
        return None
    if abs(footing.x - last.x) > MOST_LANDING_STRIDE:
        return None     # Put somewhere else (a restart, a jump to another room), not landed.
    return impact_from_speed(last.speed)


def impact_from_speed(speed):
    least, most = LANDING_HARDNESS
    return min(1.0, max(0.0, (speed - least) / (most - least)))


class Splinters:
    """A few lifting chips and smaller flakes from the planks at his foot."""

    def __init__(self, foot, floor, hardness, rng, stride=0, left=0, *, scuff=False):
        self.foot = foot
        self.left = left
        moving = abs(stride) >= 4
        count = round(SPLINTERS[0] + (SPLINTERS[1] - SPLINTERS[0]) * hardness)
        if scuff:
            count = 1
        elif moving:
            count = max(3, count)
        # One loose end kicks forward. More of the split trails a running
        # heel, including the longest chip. A vertical hop lifts one per side.
        index = numpy.arange(count)
        if moving:
            sides = numpy.where(index % 3 == 1, 1, -1) * (1 if stride > 0 else -1)
        else:
            sides = numpy.where(index % 2, 1, -1) * rng.choice((-1, 1))
        self.long = index % 3 == 0
        # The outer chip clears the shoe and travels further than the
        # inner flakes, so their silhouettes separate even at pixel scale.
        reach = [rng.uniform(3, 4)] + [rng.uniform(0, 2) for _ in range(count - 1)]
        self.x = foot + sides * (FEET_APART + numpy.array(reach))
        self.rest = floor - 1.0 - numpy.array([rng.choice((0, 0, 1)) for _ in index])
        self.y = self.rest.copy()
        speed = [rng.uniform(1.30, 1.55)] + [rng.uniform(0.55, 1.15) for _ in range(count - 1)]
        lift = [rng.uniform(1.80, 2.00)] + [rng.uniform(1.05, 1.50) for _ in range(count - 1)]
        self.dx = sides * (numpy.array(speed) + 0.7 * hardness)
        self.dy = -numpy.array(lift) - 0.9 * hardness
        self.turn = numpy.zeros(count, dtype=int)
        self.spin = numpy.array([rng.choice((-1, 1)) for _ in index])
        self.can_skip = self.long.copy()
        self.life = numpy.where(self.long, SPLINTER_LIFE[1], SPLINTER_LIFE[0])
        self.ink = numpy.array([rng.choice(SPLINTER_INKS[:-1]) for _ in index], dtype=numpy.uint8)

    def __len__(self):
        return len(self.x)

    def advance(self):
        aloft = (self.y < self.rest) | (self.dy < 0)
        self.x += self.dx
        self.y[aloft] += self.dy[aloft] + 0.5 * SPLINTER_PULL
        self.dy[aloft] += SPLINTER_PULL
        down = self.y >= self.rest
        skip = down & self.can_skip & (self.dy > SPLINTER_SKIP)
        self.can_skip[down] = False
        settled = down & ~skip
        self.y[down] = self.rest[down]
        self.dx[down] *= SPLINTER_FRICTION
        self.dy[skip] *= -SPLINTER_BOUNCE
        self.dy[settled] = 0
        self.turn = numpy.where(down, 0, (self.turn + self.spin) % len(SPLINTER_TURNS))
        # Slide briefly after the bounce. Don't leave stationary marks.
        self.life -= 1
        self.life[settled] = numpy.minimum(self.life[settled], 2)
        keep = (self.life > 0) & (self.left <= self.x) & (self.x < WIDTH)
        for name in ('x', 'y', 'dx', 'dy', 'rest', 'life', 'turn', 'spin', 'long', 'can_skip', 'ink'):
            setattr(self, name, getattr(self, name)[keep])

    def pixels(self, hidden=None):
        """One pixel of grit or a turning sliver. Keep its lower tip above the boards."""
        xs, ys = numpy.rint(self.x).astype(int), numpy.rint(self.y).astype(int)
        long = self.long
        tip_x, tip_y, heel_x, heel_y = numpy.array(SPLINTER_TURNS)[self.turn[long]].T
        side = numpy.sign(self.dx[long]).astype(int)
        xs = numpy.concatenate((xs, xs[long] + side * tip_x, xs[long] + side * heel_x))
        ys = numpy.concatenate((ys, ys[long] + tip_y, numpy.minimum(ys[long] + heel_y, self.rest[long].astype(int))))
        face = self.ink[long].copy()
        face[self.y[long] < self.rest[long]] = SPLINTER_INKS[-1]
        edge = numpy.full_like(face, SPLINTER_EDGE)
        colours = numpy.concatenate((self.ink, face, edge))
        shown = (self.left <= xs) & (xs < WIDTH) & (0 <= ys) & (ys < HEIGHT)
        if hidden is not None:
            shown[shown] &= ~hidden[ys[shown], xs[shown]]
        return xs[shown], ys[shown], colours[shown]


class Kick:
    """Loose dust dislodged from the market cobbles. All coordinates stay at
    the point of contact after the Prince moves on."""

    def __init__(self, foot, floor, hardness, rng, stride=0, *, trailing=False):
        self.foot, self.floor = foot, floor
        self.age = -1  # the room advances new effects on the contact tick
        # The back of the shoe leaves the longest trail. For a vertical fall
        # either edge can give first.
        if abs(stride) >= 3:
            self.side = -1 if stride > 0 else 1
        else:
            self.side = rng.choice((-1, 1))
        self.frames = ()
        if hardness >= 0.55:
            self.frames = DUST_ROLL
        elif hardness >= 0.15:
            self.frames = DUST_SCUFF
        self.offset = rng.randrange(3)
        self.grit = []
        for i in range(3 + round(2 * hardness)):
            side = self.side if trailing or i % 2 == 0 else -self.side
            distance = rng.randint(3, 5) + i + (2 if trailing else 0)
            speed = rng.uniform(0.7, 1.4) * (1 + hardness)
            life = rng.randint(3, 4)
            self.grit.append((side, distance, speed, life))
        # A soft landing first presses the grains under the sole. They become
        # visible one tick later as the vertical jump's foot settles flat.
        self.delay = int(not self.frames)
        self.life = max(len(self.frames), max(g[3] for g in self.grit) + self.delay)

    def __len__(self):
        return int(self.age < self.life)

    def advance(self):
        self.age += 1

    def pixels(self, hidden=None):
        points = []
        t = self.age
        if 0 <= t < len(self.frames):
            points.extend((self.foot + self.side * (x + self.offset), self.floor + y, ink)
                          for x, y, ink in self.frames[t])
        if self.frames is DUST_ROLL and 1 <= t <= len(DUST_SCUFF):
            points.extend((self.foot - self.side * x, self.floor + y, ink)
                          for x, y, ink in DUST_SCUFF[t - 1])
        flight = t - self.delay
        for i, (side, distance, speed, life) in enumerate(self.grit):
            if 0 <= flight < life:
                x = self.foot + side * (distance + round(speed * flight))
                # A shallow arc, then a last dark pixel as the grit settles.
                lift = round(0.5 * flight * (life - flight - 1))
                y = self.floor - 1 - lift
                points.append((x, y, 2 if flight < life - 1 else 0))
                if i == 0 and flight < life - 1:
                    points.append((x - side, y, 1))
        pixels = [(x, y, KICK_INKS[ink]) for x, y, ink in points
                  if 0 <= x < WIDTH and 0 <= y < HEIGHT and (hidden is None or not hidden[y, x])]
        if not pixels:
            return numpy.empty(0, int), numpy.empty(0, int), numpy.empty((0, 3), numpy.uint8)
        xs, ys, colours = zip(*pixels)
        return numpy.asarray(xs), numpy.asarray(ys), numpy.array(colours, dtype=numpy.uint8)


@dataclass(frozen=True)
class PlasterContact:
    kind: str       # catch, push, land, or a guard's run or fall
    row: int
    left: int
    top: int
    mask: Image.Image   # the curled fingers or the bottom three rows of the soles
    outward: int = 0    # hands face into the wall; either boot can touch a lip

    def touches(self, lip, hidden=None):
        if self.row != lip.row or self.outward not in (0, lip.outward):
            return False
        # The shop's painted rim sits two pixels above the standing baseline.
        columns = range(max(0, self.left, lip.x - 2), min(WIDTH, self.left + self.mask.width, lip.x + 3))
        rows = range(max(0, self.top, lip.y - 2), min(HEIGHT, self.top + self.mask.height, lip.y + 3))
        return any((hidden is None or not hidden[y, x]) and self.mask.getpixel((x - self.left, y - self.top))
                   for y in rows for x in columns)


@dataclass
class Grain:
    x: int
    y: int
    row: int
    outward: int
    drift: float
    lift: float
    life: int
    age: int
    turns: tuple

    def pixels(self, inks):
        if self.age < 0:
            return
        t = self.age
        x = self.x + self.outward * round(self.drift * (t - 0.5 * max(0, t - 4)))
        y = self.y + round(0.20 * t * t - self.lift * t)
        if self.turns:
            # One contact tick, then three ticks per face as it tumbles.
            turn = self.turns[min((t + 2) // 3, len(self.turns) - 1)]
            for dx, dy, shade in turn:
                yield x + self.outward * dx, y + 2 + dy, inks[shade]
        else:
            yield x, y, inks[1 if t < self.life - 2 else 0]
            if t < self.life - 3:
                yield x - self.outward, y + int(t < 4), inks[0]


# The resting curtain uses SHAP 3596. Anchor the top and the right edge.
# A gust gathers the free folds, then lets the hem swing past its resting
# position. Delaying the lower rows carries the ripple down the cloth.
CURTAIN_STIRRING = True
CURTAIN_REST = 8
CURTAIN_STIRS = (4, 2)                      # columns the hem gathers in: a gust, a breath
# The hem's way through a stir, (tick, share of its gathering in), eased between: in, back
# out past where it hangs, in a little, still.
CURTAIN_GUST = ((0, 0.0), (4, 1.0), (11, -0.5), (17, 0.2), (22, 0.0))
CURTAIN_RIPPLE = 5                          # ticks the hem goes after the first row that moves
CURTAIN_STIR_STEPS = CURTAIN_GUST[-1][0] + CURTAIN_RIPPLE
CURTAIN_MARGIN = math.ceil(-min(share for _tick, share in CURTAIN_GUST) * max(CURTAIN_STIRS))
CURTAIN_BREATHS = 0.4                       # the share of the stirs that are the smaller one
CURTAIN_STILL = 0.4                         # the share of it, from the top, that hangs still
CURTAIN_FIRST = (12, 30)                    # ticks after he is up
CURTAIN_EVERY = (36, 66)                    # ticks from one stir to the next (it was 50 to 130)
# One guard runs in behind the left jamb and takes the cloth before
# stopping. The rows near his hand move first and the hem follows.
# He stays behind the sill until the Prince leaves.
GUARD_AFTER = (26, 34)      # six to fourteen ticks after he gets up on tick 20
ESCAPE_CURTAIN_RESTS = len(ROOF_GLASS_FRAMES)
GUARD_COME = (3, 10)        # ticks he takes to run in from behind the window's left side, and columns
GUARD_RUN = 1.25            # how much he slows as he gets there (1: not at all)
GUARD_REACH = 2             # ticks before he is there that his hand takes the curtain
CURTAIN_DRAW = 4            # ticks his hand takes to draw the curtain aside
CURTAIN_LAG = (1, 2)        # ticks its top and its hem come after his hand, at most
CURTAIN_HELD = 0.72         # the row his hand holds it by, its share of the way down the curtain
CURTAIN_SWING = 0.4         # of the way past its hem swings at most (a pixel: it tapers to the hem)
CURTAIN_STEPS = CURTAIN_DRAW + CURTAIN_LAG[1]
GUARD_SINK = 31             # his feet this far below the sill
GUARD_SHADE = 0.8           # how bright he is in the window
GUARD_SIZE = 0.85           # of the game's picture (losing the rows and columns most like the next)
GUARD_TURN = 20             # columns the Prince must be past the window's middle for him to turn that way
# Move the head across the opening in steps, turning partway through.
GUARD_REACT = 3             # ticks the Prince is past before he turns
GUARD_TURNING = (1 / 3, 2 / 3, 1.0)     # share of the way his head goes over, on each tick of turning
GUARD_FLIP = 1              # the tick of turning his picture turns round on
# The guard lowers his gaze as the Prince approaches the foot of the window.
GUARD_LOOK_RANGES = (96, 48)    # one pixel nearer the window, two right underneath
GUARD_LOOK_MARGIN = 8          # stay looking down until he is clearly moving away
CURTAIN_BUNCH = 0.72        # of each row of the curtain's width, drawn aside
CURTAIN_BUNCH_LEAST = 4     # pixels
# The guard's pictures (Guard.rsrc FRAM 750, by frame index: action - 149) and palette:
# reaching forward with his arm up (172), drawing the curtain by its edge; standing, the
# same head on the upright body of his standing picture (200), its shoulder down and its
# arm hanging (GUARD_BODY: that picture, the first row of its body, under his head, and
# (rows, columns) further on to set it under the head).
GUARD_PICTURES = dict(draw=23, stand=23)
GUARD_BODY = (51, 13, (0, 12))
GUARD_HEAD = 13                 # rows of his head, in all of his pictures
# Where the front of his face is, on his face's row: columns in from the opening's left
# side facing left, and short of the curtain's edge, drawn aside, facing right; drawing
# the curtain, where it will be as he stands.
GUARD_FACE = (2, 1)
GUARD_PALETTE = 1
# Lighten the brown lattice where the room behind it is dark.
# Each glint has a single white frame. Its pale arms extend one
# pixel over the glass or the room, stopping at any bar.
LATTICE_BAR = (74, 33, 16)
LATTICE_LIT = (107, 41, 33)
LATTICE_DARK = 180          # r + g + b behind a bar under which it is lit
GLASS_SHADES = {'g': (206, 190, 167), 'd': (172, 157, 123), 'e': (229, 227, 198)}
SHARD_SPARK = (255, 255, 231)
SHARD_PALE = (255, 255, 214)
SHARD_GLINTS = ((271, 39), (265, 59), (265, 96))    # the corners that catch the sun
SHARD_GLINT = (40, 100)     # ticks between twinkles of a corner
SHARD_TWINKLE = ((SHARD_PALE, None), (SHARD_SPARK, GLASS_SHADES['e']), (SHARD_PALE, None))
# Blend the glass with the room or guard behind it. Keep the glint solid.
GLASS_OPACITY = 0.6


def line(x0, y0, x1, y1):
    """The pixels of a straight line from end to end."""
    points, dx, dy = [], abs(x1 - x0), -abs(y1 - y0)
    step_x, step_y, error = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1), dx + dy
    while True:
        points.append((x0, y0))
        if (x0, y0) == (x1, y1):
            return points
        double = 2 * error
        if double >= dy:
            error += dy
            x0 += step_x
        if double <= dx:
            error += dx
            y0 += step_y


def window_glass(window):
    """(bars, glass) left in the window's frame, read against its opening: bars ([ys], [xs],
    kinds, crossed), kind 1 the middle bar (always lit), 2 a bar in front of glass (never
    lit), 0 lit over the dark, crossed where two bars cross (the other shade); glass (xs,
    ys, colours), none where a bar is in front of it."""
    left, top, _right, _bottom = window.box
    inside = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
    inside[top:top + window.inside.shape[0], left:left + window.inside.shape[1]] = window.inside
    panes = {(x, y): GLASS_SHADES[shade] for x, y, shade in LATTICE_PANES if inside[y, x]}
    bars, crossed = {}, set()
    for ends in (LATTICE_MIDDLE, *LATTICE_BARS):
        for x, y in line(*ends):
            if not inside[y, x]:
                continue
            if (x, y) in bars and bars[(x, y)] != 1:
                crossed.add((x, y))
            bars.setdefault((x, y), 1 if ends == LATTICE_MIDDLE else 2 if (x, y) in panes else 0)
    glass = [(x, y, colour) for (x, y), colour in panes.items() if (x, y) not in bars]
    return ((numpy.array([y for _x, y in bars], dtype=int), numpy.array([x for x, _y in bars], dtype=int),
             numpy.array(list(bars.values()), dtype=int), numpy.array([point in crossed for point in bars], dtype=bool)),
            (numpy.array([x for x, _y, _c in glass], dtype=int), numpy.array([y for _x, y, _c in glass], dtype=int),
             numpy.array([c for _x, _y, c in glass], dtype=numpy.uint8).reshape(-1, 3)))


def clear_glass(frame, glass):
    """(xs, ys, colours) of the glass over frame: each pixel its shade and what is behind it
    mixed (GLASS_OPACITY the glass's share) and put on the palette, but at the corners
    where the sun twinkles, left as they are."""
    xs, ys, colours = glass
    if not len(xs):
        return glass
    behind = numpy.asarray(frame)[ys, xs, :3].astype(numpy.int32)
    mixed = (GLASS_OPACITY * colours + (1 - GLASS_OPACITY) * behind).round().astype(numpy.int32)
    flat = rooftop_colours().cube_colours[(mixed[:, 0] >> 3) << 10 | (mixed[:, 1] >> 3) << 5 | mixed[:, 2] >> 3]
    solid = numpy.array([point in SHARD_GLINTS for point in zip(xs.tolist(), ys.tolist())], dtype=bool)
    return xs, ys, numpy.where(solid[:, None], colours, flat).astype(numpy.uint8)


def lattice_pixels(frame, lattice):
    """[(xs, ys, colours)] of the window's glass and of its lattice's bars over frame, the
    glass clear (clear_glass), each bar lit where the room's dark is behind it
    (window_glass)."""
    (ys, xs, kinds, crossed), glass = lattice
    glass = clear_glass(frame, glass)
    if not len(xs):
        return [glass]
    left, top = int(xs.min()), int(ys.min())
    behind = numpy.asarray(frame.crop((left, top, int(xs.max()) + 1, int(ys.max()) + 1)))[ys - top, xs - left, :3]
    lit = (kinds == 1) | ((kinds == 0) & (behind.astype(numpy.int32).sum(axis=1) < LATTICE_DARK))
    lit ^= crossed
    colours = numpy.where(lit[:, None], numpy.array(LATTICE_LIT, dtype=numpy.uint8),
                          numpy.array(LATTICE_BAR, dtype=numpy.uint8))
    return [glass, (xs, ys, colours)]


# From frames 4 to 5 the large glass pieces travel 30 pixels right
# and 62 down. The native shapes end above the balcony. Continue the
# flight to the painted floor, flash briefly at impact and let smaller
# fragments skip. The near slope hides pieces beyond the corner.
GLASS_SHAPE = 3597          # the first of the game's twelve glass frames
FALL_FINE = 4               # last source frame of the fine glass
FALL_FINE_MOST = 3          # pixels in a speck of it
FALL_FINE_SPAN = (345, 112)     # its farthest column and its top row, below the window
FALL_FLY = (30, 62)         # how far the game's shards fly a tick
FALL_GROUND_TOP = 195       # the balcony's floor and its edge: the first thing under the sky below this row
FALL_CREAM = (218, 206, 163)
FALL_BLUE = (116, 174, 255)
FALL_GLASSY = {SHARD_SPARK, FALL_CREAM, FALL_BLUE}
FALL_TICKS = 60


# A last tongue of glass hangs from the broken rail while the curtain
# swings. Four views of the same sliver as it turns in the sunlight.
CHIP_RELEASE = 14
# While it hangs, use the same transparent glass as the pane above it.
# In flight a sliver of shadow keeps the turning edge visible against the stone.
CHIP_INKS = {**GLASS_SHADES, 's': (107, 90, 83), 'w': SHARD_SPARK}
CHIP_HANGING = (
    sprite(GLASS_SHADES, '.gd', '.ed', '.g.', '.e.'),
    sprite(GLASS_SHADES, '..gd', '.ge.', 'e...'),
)
CHIP_FACES = (
    sprite(CHIP_INKS, '.es', '.ws', '.g.', '.e.'),
    sprite(CHIP_INKS, '..gs', '.eg.', 'w...'),
    sprite(CHIP_INKS, '.gwe', 'ss..'),
    sprite(CHIP_INKS, 's..', 'sg.', '.ew'),
)


def last_chip(frame, age, floor):
    """The loose tip on the left. Release as the cloth settles, bounce once."""
    if age < 0 or age >= FALL_TICKS:
        return None
    t = age - CHIP_RELEASE
    # The two poses share a pivot just under the pane at (265, 59).
    if t < 0:
        edge = t in (-5, -2, -1)
        x, y = (265, 62) if edge else (265, 63)
        face = CHIP_HANGING[edge]
    else:
        # The point drops from the rail and accelerates down the wall.
        height = floor - 1 - 64
        contact = math.ceil(math.sqrt(height / 1.15))
        x = 266 + 3 * min(t, contact)
        if t < contact:
            y = 64 + round(1.15 * t * t)
            face = CHIP_FACES[t % len(CHIP_FACES)]
        else:
            after = t - contact
            if after == 0:
                face = ((0, 0, SHARD_SPARK), (0, -1, SHARD_PALE),
                        (-1, 0, FALL_CREAM), (1, 0, SHARD_PALE))
                y = floor - 1
            elif after <= 4:
                x += 2 * after
                y = floor - 1 - (4, 5, 4, 0)[after - 1]
                face = ((0, 0, SHARD_SPARK if after in (1, 4) else FALL_CREAM),)
            else:
                return None
    xs, ys, colours = zip(*((x + dx, y + dy, ink) for dx, dy, ink in face))
    pixels = numpy.array(xs), numpy.array(ys), numpy.array(colours, dtype=numpy.uint8)
    return clear_glass(frame, pixels) if t < 0 else pixels


def glass_ground(steps):
    """(floor, corner, edge) of the start room: the row of the balcony's floor line, its
    last column, and past it the top row of the balcony's sloped edge in each column."""
    sky = steps >= 0
    tops = {}
    for x in range(WIDTH):
        below = numpy.flatnonzero(~sky[FALL_GROUND_TOP:, x])
        if sky[FALL_GROUND_TOP, x] and len(below):
            tops[x] = FALL_GROUND_TOP + int(below[0])
    if not tops:
        return None
    rows = list(tops.values())
    floor = max(set(rows), key=rows.count)
    corner = max(x for x, row in tops.items() if row == floor)
    return floor, corner, {x: row for x, row in tops.items() if x > corner}


# The big pieces turn in the original SHAPs. The next shape's clip
# sometimes cuts through them or drops them for a tick. Recover only
# these pieces from the current sprite, still below the actors and rail.
# Each entry is (room box before clipping, new top left). The little pane
# takes the high arc, the long pane drops by the corner, and the wooden
# bar keeps going out over the doves. The two floor chips on 5 lead
# straight into their flashes on 6.
FLYING_GLASS = {
    4: (((314, 23, 327, 38), (314, 23)),
        ((384, 53, 412, 72), (395, 53))),
    5: (((324, 31, 339, 44), (329, 26)),
        ((376, 109, 385, 129), (379, 105)),
        ((404, 84, 429, 104), (426, 76)),
        ((482, 190, 495, 205), (473, 161)),
        ((373, 202, 391, 208), (373, 202))),
    6: (((359, 40, 372, 55), (346, 37)),
        ((406, 130, 415, 150), (396, 128)),
        ((442, 117, 470, 136), (453, 107))),
    7: (((377, 59, 392, 72), (362, 58)),
        ((431, 172, 451, 181), (403, 164)),
        ((452, 155, 477, 175), (484, 145))),
    8: (((398, 84, 411, 99), (380, 86)),
        ((458, 216, 467, 236), (418, 211)),
        ((462, 196, 490, 215), None)),
    9: (((415, 123, 430, 136), (396, 123)),),
    10: (((431, 168, 444, 183), (415, 168)),),
    11: (((445, 219, 460, 232), (431, 219)),),
}


def flying_glass(layer, index, sprite, left, top):
    """Continue the tumbling pieces without changing the source or its clock."""
    for box, target in FLYING_GLASS.get(index, ()):
        x0, y0, x1, y1 = box
        layer.paste(0, box)
        if target is not None:  # The bar has left the screen by frame 8.
            piece = sprite.crop((x0 - left, y0 - top, x1 - left, y1 - top))
            layer.paste(piece, target, piece)


_glass_frames = {}


def glass_frames():
    """{frame: {(x, y): colour}} of the game's glass frames whose bits come down, placed as
    the scene places them; None without them."""
    if not _glass_frames:
        try:
            from pop2.opening_animation import GLASS_POSITIONS
            from pop2.render_opening import decode_ctbl, decode_shap, load_resource_file

            roof = load_resource_file('Rooftops.rsrc')
            palette = decode_ctbl(roof['CTBL'][3500]['data'])
            for index in (4, 5):
                sprite = decode_shap(roof['SHAP'][GLASS_SHAPE + index]['data'], palette)
                alpha = numpy.asarray(sprite.convert('RGBA'))
                left, top = GLASS_POSITIONS[index][0], GLASS_POSITIONS[index][1] - sprite.height + 1
                ys, xs = numpy.nonzero(alpha[..., 3] > 0)
                _glass_frames[index] = {(int(x) + left, int(y) + top): tuple(int(v) for v in alpha[y, x, :3])
                                        for y, x in zip(ys, xs)}
        except (FileNotFoundError, KeyError, OSError):
            return None
    return _glass_frames


def glass_pieces(pixels):
    """[{(x, y): colour}, ...] of each piece of a glass frame, its pixels touching."""
    left, pieces = set(pixels), []
    while left:
        start = left.pop()
        stack, piece = [start], [start]
        while stack:
            x, y = stack.pop()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    near = (x + dx, y + dy)
                    if near in left:
                        left.remove(near)
                        stack.append(near)
                        piece.append(near)
        pieces.append({point: pixels[point] for point in piece})
    return pieces


@dataclass
class GlassBit:
    """A speck of falling glass: its pixels {(dx, dy): colour}, dy 0 its bottom row, about
    (x, y), y its bottom; it is out of sight when seen runs out, skips hops times on
    striking the floor, flashing white if flash."""

    x: float
    y: float
    vx: float
    vy: float
    pixels: dict
    gravity: float = 1.0
    drag: float = 1.0
    seen: int = 99
    hops: int = 0
    flash: bool = False


def bit_pixels(bit, colour=None):
    x, y = round(bit.x), round(bit.y)
    bottom = max(dy for _dx, dy in bit.pixels)
    return [(x + dx, y - bottom + dy, colour or own) for (dx, dy), own in bit.pixels.items()]


def fall_bits(start, bits, ground, rng, shown):
    """Into shown {tick: [(x, y, colour), ...]}, the bits from the tick after start: on
    the floor each skips (flashing) or lands and is gone; past the corner it drops
    behind the balcony's edge."""
    floor, corner, edge = ground
    for tick in range(start + 1, FALL_TICKS):
        out = shown.setdefault(tick, [])
        going = []
        for bit in bits:
            bit.vy += bit.gravity
            bit.vx *= bit.drag
            bit.x += bit.vx
            bit.y += bit.vy
            bit.seen -= 1
            x = round(bit.x)
            stop = floor if x <= corner else edge.get(x, HEIGHT)
            if bit.y >= stop - 1 and bit.vy > 0:
                if x > corner:
                    continue
                bit.y = stop - 1
                if bit.hops > 0 and bit.vy > 1.2:
                    bit.hops -= 1
                    bit.vy = -min(2.6, 0.32 * bit.vy) - rng.uniform(0, 0.4)
                    bit.vx = bit.vx * 0.5 + rng.uniform(-0.8, 0.8)
                    out += bit_pixels(bit, SHARD_SPARK if bit.flash else None)
                    going.append(bit)
                else:
                    out += bit_pixels(bit, SHARD_SPARK if bit.flash and rng.random() < 0.5 else None)
                continue
            if bit.seen <= 0:
                continue
            out += bit_pixels(bit)
            going.append(bit)
        bits = going


def strike_pixels(piece, at_x, floor):
    """The tick a shard strikes the floor at column at_x: a flash, white with arms in the
    glass's lightest shade, no arm down, a big shard's a step wider."""
    y, pale = floor - 1, GLASS_SHADES['e']
    flash = [(at_x, y, SHARD_SPARK), (at_x - 1, y, pale), (at_x + 1, y, pale), (at_x, y - 1, pale)]
    if len(piece) > 10:
        flash += [(at_x - 2, y, pale), (at_x + 2, y, pale), (at_x, y - 2, pale)]
    return flash


def shatter(at_x, floor, rng, count):
    """The bits skipping from a shard struck at column at_x, mostly the way it flew."""
    return [GlassBit(at_x + rng.uniform(-2, 2), floor - 1, rng.uniform(-1.6, 3.4), -rng.uniform(1.4, 3.6),
                     {(0, 0): SHARD_SPARK if index % 2 == 0 else FALL_CREAM}, hops=1 if rng.random() < 0.5 else 0,
                     flash=True)
            for index in range(count)]


def falling_glass(frames, ground, rng):
    """{opening tick: (xs, ys, colours)} of the game's glass coming down onto the balcony
    after its own frames leave it: frames glass_frames(), ground glass_ground()."""
    floor, corner, _edge = ground
    shown = {}
    fine = []
    right, top = FALL_FINE_SPAN
    for piece in glass_pieces(frames[FALL_FINE]):
        xs, ys = [x for x, _y in piece], [y for _x, y in piece]
        if len(piece) <= FALL_FINE_MOST and max(xs) <= right and min(ys) >= top:
            bottom, left = max(ys), min(xs)
            glassy = any(colour in FALL_GLASSY for colour in piece.values())
            fine.append(GlassBit(left, bottom, rng.uniform(1.5, 3.0), rng.uniform(2.5, 4.0),
                                 {(x - left, y - bottom): colour for (x, y), colour in piece.items()}, drag=0.86,
                                 seen=rng.randint(2, 10) if glassy else rng.randint(3, 12),
                                 hops=1 if glassy and rng.random() < 0.3 else 0, flash=glassy))
    # OpeningEscape draws glass frame zero before the first update. Each
    # continuation starts one tick after the source frame, including the flashes.
    fall_bits(FALL_FINE, fine, ground, rng, shown)
    strikes = [(4, piece) for piece in glass_pieces(frames[4]) if len(piece) >= 20
               and 140 <= min(y for _x, y in piece) and max(y for _x, y in piece) < 160
               and max(x for x, _y in piece) < 335]
    strikes += [(5, piece) for piece in glass_pieces(frames[5])
                if len(piece) >= 5 and max(y for _x, y in piece) >= 200]
    for source_frame, piece in strikes:
        tick = source_frame + 1
        bottom = max(y for _x, y in piece)
        at_x = round(sum(x for x, _y in piece) / len(piece) + (floor - 1 - bottom) / FALL_FLY[1] * FALL_FLY[0])
        # Beyond the corner there is only sky at floor height.
        if at_x > corner:
            continue
        shown.setdefault(tick, []).extend(strike_pixels(piece, at_x, floor))
        fall_bits(tick, shatter(at_x, floor, rng, 6 if len(piece) > 10 else 2), ground, rng, shown)
    falling = {}
    for tick, pixels in shown.items():
        pixels = [(x, y, colour) for x, y, colour in pixels if 0 <= x < WIDTH and 0 <= y < HEIGHT]
        if pixels:
            xs, ys, colours = zip(*pixels)
            falling[tick] = (numpy.array(xs), numpy.array(ys), numpy.array(colours, dtype=numpy.uint8))
    return falling


_guard_cache = {}


def guard_picture(name, facing):
    """(RGBA image, anchor x, bottom offset) of the window guard's picture, facing right
    when facing is 1; None without the guard's resources."""
    key = (name, facing)
    if key in _guard_cache:
        return _guard_cache[key]
    try:
        from PIL import ImageOps
        from pop2.animation_data import parse_frame_records, shape_id_for_action
        from pop2.render_opening import decode_ctbl, decode_shap, load_resource_file

        resource = load_resource_file('Guard.rsrc')
        frames = parse_frame_records(resource['FRAM'][750]['data'])
        base = int.from_bytes(resource['SHPL'][750]['data'][:2], 'big')
        palette = decode_ctbl(resource['CTBL'][749 + GUARD_PALETTE]['data'])
        def picture(index):
            return numpy.asarray(decode_shap(resource['SHAP'][shape_id_for_action(frames, base, index)]['data'],
                                             palette).convert('RGBA'))

        index = GUARD_PICTURES[name]
        rgba = picture(index)
        body = picture(GUARD_BODY[0]) if name == 'stand' else None
        record = frames[index]
    except (FileNotFoundError, KeyError, OSError):
        _guard_cache[key] = None
        return None
    anchor, bottom_offset = record.offset_x, record.offset_y
    lines = rgba
    if body is not None:
        rgba = under_head(rgba, body)
    if GUARD_SIZE != 1:
        # The rows and columns lost are those of the picture as drawn, the same for all
        # that are made from it.
        rows = kept_lines(lines, round(rgba.shape[0] * GUARD_SIZE))
        columns = kept_lines(lines.transpose(1, 0, 2), round(rgba.shape[1] * GUARD_SIZE))
        rgba = rgba[rows][:, columns]
        anchor, bottom_offset = int((columns < anchor).sum()), round(bottom_offset * GUARD_SIZE)
    image = Image.fromarray(numpy.ascontiguousarray(rgba), 'RGBA')
    if facing:
        image = ImageOps.mirror(image)
        anchor = image.width - anchor
    _guard_cache[key] = (image, anchor, bottom_offset)
    return _guard_cache[key]


def under_head(rgba, body):
    """The guard's picture rgba ([y, x] RGBA, facing left as drawn) with his head kept
    and the body of another picture of his (body) put under it: GUARD_BODY."""
    _picture, first, (down, along) = GUARD_BODY
    out = numpy.zeros_like(rgba)
    out[:first] = rgba[:first]
    part = body[first:]
    rows = min(len(part), len(out) - first - down)
    columns = min(part.shape[1], out.shape[1] - along)
    out[first + down:first + down + rows, along:along + columns] = part[:rows, :columns]
    return out


def kept_lines(rgba, keep):
    """The indices of the rows of rgba ([y, x] RGBA) to keep, keep of them: of each of
    as many even stretches as rows to lose, all but the row most like the one above it,
    so that what is lost is what is drawn twice over (an outline, an eye, a belt stays)."""
    count = rgba.shape[0]
    lose = count - keep
    if lose <= 0:
        return numpy.arange(count)
    like = numpy.full(count, numpy.inf)
    like[1:] = numpy.abs(rgba[1:].astype(numpy.int32) - rgba[:-1]).sum(axis=(1, 2))
    bounds = numpy.linspace(0, count, lose + 1).round().astype(int)
    lost = [start + int(numpy.argmin(like[start:end])) for start, end in zip(bounds, bounds[1:])]
    return numpy.setdiff1d(numpy.arange(count), lost)


def lowered_head(image, facing, dip):
    """Two poses cut from the same standing sprite. Keep the shoulder still.
    Work facing right, then mirror the whole pose for the other direction."""
    pixels = numpy.asarray(image)
    if not facing:
        pixels = pixels[:, ::-1]
    # At the window's scale the turban ends on row 9. Below that only
    # the chin projects beyond the collar, four columns back from the nose.
    nose = face_column('stand', 1)
    y, x = numpy.nonzero(pixels[:14, :, 3])
    head = (y < 10) | (x >= nose - 4)
    y, x = y[head], x[head]
    result = pixels.copy()
    result[y, x] = 0
    # Tip the front first. At the lower angle move the crown too.
    down = (x >= nose - 5).astype(int)
    if dip == 2:
        down += x >= nose - 11
    result[y + down, x] = pixels[y, x]
    if dip == 2:
        # The jaw tucks back over the collar. Copy it last so that the
        # cheek always covers the neck where their columns overlap.
        jaw = (y >= 8) & (x >= nose - 4)
        result[y[jaw] + 2, x[jaw]] = 0
        result[y[jaw] + 2, x[jaw] - 1] = pixels[y[jaw], x[jaw]]
    return Image.fromarray(result if facing else result[:, ::-1])


def guard_shade(name, facing, bright, dip=0):
    """The guard's picture (guard_picture) with its colours this bright (1 his own), each
    darker one the nearest of the rooftops' palette: a few hard shades, as he comes out of
    the dark of the room."""
    key = (name, facing, bright, dip)
    if key not in _guard_cache:
        found = guard_picture(name, facing)
        if found is not None and dip:
            image, anchor, bottom_offset = found
            found = lowered_head(image, facing, dip), anchor, bottom_offset
        if found is None or bright >= 1:
            _guard_cache[key] = found
        else:
            image, anchor, bottom_offset = found
            rgba = numpy.asarray(image.convert('RGBA')).copy()
            wanted = (rgba[..., :3].astype(numpy.float32) * bright).astype(numpy.int32)
            rgba[..., :3] = rooftop_colours().cube_colours[(wanted[..., 0] >> 3) << 10 | (wanted[..., 1] >> 3) << 5
                                                           | wanted[..., 2] >> 3]
            _guard_cache[key] = (Image.fromarray(rgba, 'RGBA'), anchor, bottom_offset)
    return _guard_cache[key]


def face_column(name, facing):
    """The column of the guard's picture his face's front is in: its furthest out in the
    rows of his head, the way he faces (not his arm reaching out under it)."""
    found = guard_picture(name, facing)
    if found is None:
        return 0
    alpha = numpy.asarray(found[0].getchannel('A'))[:round(GUARD_HEAD * GUARD_SIZE)] > 0
    columns = numpy.flatnonzero(alpha.any(axis=0))
    return int(columns[-1] if facing else columns[0]) if len(columns) else 0


def head_middle(facing):
    """The middle column of his head in his standing picture facing that way."""
    found = guard_picture('stand', facing)
    if found is None:
        return 0
    alpha = numpy.asarray(found[0].getchannel('A'))[:round(GUARD_HEAD * GUARD_SIZE)] > 0
    columns = numpy.flatnonzero(alpha.any(axis=0))
    return (columns[0] + columns[-1]) / 2 if len(columns) else 0


@dataclass(eq=False)
class WindowScene:
    """The curtain, the guard and the glass of the start room's window."""

    rng: random.Random
    window: Window | None = None
    shards: tuple = ()
    seen_escape: bool = False       # the world saw the game's window escape
    up_at: int | None = None        # the tick he was up from it
    stir: tuple | None = None       # (columns its hem gathers in, tick of it) of the curtain's stir
    next_stir: int | None = None
    aside: int | None = None        # the tick of the guard drawing the curtain aside it is at
    guard: str | None = None        # coming in, drawing the curtain aside (sweep), watching
    guard_shift: int = 0            # columns he is short of where he stands, coming in
    guard_tick: int = 0
    guard_facing: int = 1
    guard_pose: str = 'stand'
    guard_dip: int = 0              # how far down he looks, in pixels at the clasp
    guard_done: bool = False
    turn_to: int | None = None      # the way he is turning to, while turning
    turn_tick: int = 0              # the tick he began turning
    turn_seen: int | None = None    # the tick the Prince was first past the way he faces
    guard_at: int = 0               # the tick he comes to the window (set at the crash)
    glints: list = field(default_factory=list)    # tick of each corner's next twinkle
    now: int = 0
    fall: tuple | None = None       # (glass_frames(), glass_ground()) of the room, to bring its glass down
    fall_rng: random.Random | None = None
    falling: dict = field(default_factory=dict)   # {opening tick: pixels} of the glass coming down
    crash_at: int | None = None     # the tick the escape began

    def advance(self, tick, opening, opening_tick, prince_x, here=True):
        """opening: the game's window escape's phase this tick (None without one);
        prince_x: his column in the window's room; here: whether he is in it."""
        rng = self.rng
        self.now = tick
        if opening is not None and opening != 'done':
            if not self.seen_escape:
                # He comes running some ticks after the crash, just after the Prince is up.
                self.guard_at = tick - opening_tick + rng.randint(*GUARD_AFTER)
                self.crash_at = tick - opening_tick
                if self.fall is not None:
                    self.falling = falling_glass(*self.fall, self.fall_rng or random.Random())
            self.seen_escape = True
        if opening is None:
            return
        if opening == 'done' and self.up_at is None:
            self.up_at = tick
            self.next_stir = tick + rng.randint(*CURTAIN_FIRST)
            self.glints = [tick + rng.randint(0, SHARD_GLINT[1]) for _ in SHARD_GLINTS] if self.shards else []
        if self.guard is not None and not here:
            # He has watched the Prince go: the window is as it was when he comes back.
            self.guard, self.aside, self.guard_shift = None, None, 0
            self.guard_dip = 0
            self.turn_to = self.turn_seen = None
        # Not before the game's own curtain hangs at rest, the picture he draws aside.
        rests = opening == 'done' or opening_tick >= ESCAPE_CURTAIN_RESTS
        if self.seen_escape and rests and here and not self.guard_done and self.guard is None \
                and self.window is not None and self.window.drape is not None and self.window.drape.any() \
                and tick >= self.guard_at:
            self.guard, self.guard_tick, self.guard_done = 'come', tick, True
            self.guard_pose, self.guard_facing, self.aside = 'stand', 1, None
            self.turn_to = self.turn_seen = None
        if self.guard is not None:
            self.advance_guard(tick, prince_x)
        if self.up_at is not None:
            self.advance_curtain(tick)

    def facing_to(self, prince_x):
        """The way to face the Prince from the window, kept while he is near its middle."""
        if prince_x > self.window.middle + GUARD_TURN:
            return 1
        if prince_x < self.window.middle - GUARD_TURN:
            return 0
        return self.guard_facing

    def advance_guard(self, tick, prince_x):
        ticks, columns = GUARD_COME
        if self.guard == 'watch':
            # Standing back in the room watching him go.
            self.guard_pose = 'stand'
            self.advance_turn(tick, prince_x)
            self.follow_below(prince_x)
            return
        # Running in from behind the wall to the curtain, slowing a little as he gets
        # there; his hand takes the curtain before he is there and draws it as he comes.
        age = tick - self.guard_tick
        self.guard_shift = -round(columns * max(0, 1 - (age + 1) / ticks) ** GUARD_RUN)
        step = age - (ticks - GUARD_REACH)
        if step < 0:
            return
        if step < CURTAIN_STEPS:
            # His hand drawing it, then letting go as its hem settles.
            self.guard = 'sweep'
            self.aside, self.guard_pose = step, 'draw' if step < CURTAIN_DRAW else 'stand'
            return
        self.guard = 'watch'
        self.advance_guard(tick, prince_x)

    def follow_below(self, prince_x):
        """Follow the Prince across the balcony, including as the curtain opens."""
        target = 0
        distance = abs(prince_x - self.window.middle)
        # Keep looking down if he is already below the window. Allow some
        # movement at each boundary so a change of footing can't cause a nod.
        for depth, limit in enumerate(GUARD_LOOK_RANGES, 1):
            if self.guard_dip >= depth:
                limit += GUARD_LOOK_MARGIN
            if distance <= limit:
                target = depth
        if self.guard_dip < target:
            self.guard_dip += 1
        elif self.guard_dip > target:
            self.guard_dip -= 1

    def advance_turn(self, tick, prince_x):
        """Turning to keep the Prince in sight, a little after he goes past: stepping over
        to the other side of the window, his picture turning round on the way."""
        if self.turn_to is not None:
            step = tick - self.turn_tick
            if step < len(GUARD_TURNING):
                self.guard_facing = self.turn_to if step >= GUARD_FLIP else 1 - self.turn_to
                self.guard_shift = self.turn_shift(1 - self.turn_to, self.turn_to, GUARD_TURNING[step])
                return
            self.guard_facing, self.turn_to, self.guard_shift = self.turn_to, None, 0
        want = self.facing_to(prince_x)
        if want == self.guard_facing:
            self.turn_seen = None
            return
        if self.turn_seen is None:
            self.turn_seen = tick
        if tick - self.turn_seen >= GUARD_REACT:
            self.turn_to, self.turn_tick, self.turn_seen = want, tick, None
            self.advance_turn(tick, prince_x)

    def head_x(self):
        """The middle column of his head in the room, as he is drawn."""
        return self.place(self.guard_facing) + self.guard_shift + head_middle(self.guard_facing)

    def place(self, facing):
        """The column his picture facing that way is drawn from, standing that way."""
        return self.face_x(facing) - face_column('stand', facing)

    def turn_shift(self, old, new, share):
        """guard_shift for his picture as it faces now, his head this share of the way from
        where it was standing facing old to where it will be standing facing new."""
        start = self.place(old) + head_middle(old)
        end = self.place(new) + head_middle(new)
        return round(start + share * (end - start) - head_middle(self.guard_facing)) - self.place(self.guard_facing)

    def face_row(self):
        """The row of the room his face is on, standing."""
        found = guard_picture('stand', self.guard_facing)
        height = found[0].height if found is not None else 68
        return self.window.sill + GUARD_SINK - height + round(10 * GUARD_SIZE)

    def face_x(self, facing=None):
        """The column of the front of his face, by the side of the opening he faces (or
        facing) or the curtain's edge drawn aside."""
        row = self.face_row()
        if (self.guard_facing if facing is None else facing):
            return self.window.drawn_edge(row) - GUARD_FACE[1]
        return self.window.jamb(row) + GUARD_FACE[0]

    def advance_curtain(self, tick):
        rng = self.rng
        if self.guard is not None:
            self.stir = None
            return
        self.aside = None
        if not CURTAIN_STIRRING:
            self.stir = None
            return
        if self.stir is not None:
            pixels, step = self.stir
            self.stir = (pixels, step + 1) if step + 1 < CURTAIN_STIR_STEPS else None
            if self.stir is not None:
                return
        if self.next_stir is not None and tick >= self.next_stir:
            self.stir = (CURTAIN_STIRS[1] if rng.random() < CURTAIN_BREATHS else CURTAIN_STIRS[0], 0)
            self.next_stir = tick + rng.randint(*CURTAIN_EVERY)

    def curtain_stir(self):
        """The resting curtain's stir on the wind this tick, (columns its hem gathers
        in, tick of it), or None while it hangs still (and until he is up)."""
        return None if self.up_at is None else self.stir

    def curtain_aside(self):
        """The tick of the guard drawing the curtain aside it is at (its last once drawn),
        or None while it hangs."""
        return self.aside if self.guard is not None else None

    def draw_guard(self, frame):
        """frame with the guard in the window, inside its frame, to be drawn before the
        curtain: the room's dark where the curtain pushed aside leaves the painting's own
        curtain, and him behind it."""
        if self.guard is None or self.window is None:
            return frame
        window = self.window
        left, top, right, bottom = window.box
        frame = frame.convert('RGBA')
        pixels = numpy.asarray(frame).copy()
        behind = window.drape & ~window.dark
        rows = numpy.broadcast_to(window.dark_rows[:, None, :], behind.shape + (3,))
        part = pixels[top:bottom, left:right]
        part[..., :3] = numpy.where(behind[..., None], rows, part[..., :3])
        frame = Image.fromarray(pixels, 'RGBA')
        found = guard_shade(self.guard_pose, self.guard_facing, GUARD_SHADE, self.guard_dip)
        if found is None:
            return frame
        image, _anchor, bottom_offset = found
        x = self.face_x() - face_column(self.guard_pose, self.guard_facing) + self.guard_shift
        y = window.sill + GUARD_SINK + bottom_offset - image.height
        layer = Image.new('RGBA', frame.size)
        layer.paste(image, (x, y), image)
        opening = numpy.zeros((frame.height, frame.width), dtype=numpy.uint8)
        opening[top:bottom, left:right] = window.inside * 255
        layer.putalpha(Image.fromarray(numpy.minimum(numpy.asarray(layer.getchannel('A')), opening)))
        return Image.alpha_composite(frame, layer)

    def glint_pixels(self, tick):
        """(xs, ys, colours) of the sun's twinkle on a corner of the window's glass, now and
        then once he is up, or None."""
        twinkle = []
        for index, (x, y) in enumerate(SHARD_GLINTS):
            if index >= len(self.glints):
                break
            age = tick - self.glints[index]
            if age >= len(SHARD_TWINKLE):
                self.glints[index] = tick + self.rng.randint(*SHARD_GLINT)
            elif age >= 0:
                corner, arms = SHARD_TWINKLE[age]
                twinkle.append((x, y, corner))
                if arms is not None:
                    (bar_ys, bar_xs, _kinds, _crossed), _glass = self.shards
                    bars = set(zip(bar_xs.tolist(), bar_ys.tolist()))
                    twinkle += [(x + dx, y + dy, arms) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))
                                if (x + dx, y + dy) not in bars]
        if not twinkle:
            return None
        xs, ys, colours = zip(*twinkle)
        return numpy.array(xs), numpy.array(ys), numpy.array(colours, dtype=numpy.uint8)

    def falling_pixels(self, tick):
        """(xs, ys, colours) of the crash's glass coming down this tick, or None."""
        return None if self.crash_at is None else self.falling.get(tick - self.crash_at)




# The level as one place
#
# The rooms read so far are one RooftopWorld, kept by the renderer for the level, each
# in its place on the level's map (layout: {room: (x, y)} of its top left corner, the
# start room at 0, 0). Birds, kites and clouds have world places and go from a room into
# the next; a room keeps its birds as they were left. A restart makes the world again
# from the seed it began with.

@dataclass(frozen=True)
class GuardStep:
    """One visible guard in room coordinates, with his painted floor depth."""
    key: int
    x: int
    floor: int
    pose: tuple[int, int]
    fall_speed: int | None
    contact: PlasterContact | None
    watching: bool = False


@dataclass(frozen=True)
class RooftopEvents:
    """What the ambience is told of the game this tick, read and never written back."""

    opening: str | None = None      # the window escape's phase (pop2.opening_animation), None without one
    opening_tick: int = 0
    prince: tuple | None = None     # (x, y) of him in his room, kept while he has no footing
    contact: PlasterContact | None = None
    guards: tuple = ()              # (x, floor) of each guard about in his room
    fighting: bool = False          # a sword fight is on
    steps: tuple[GuardStep, ...] = ()


OPENING_DOVES = (5, 6)


class RooftopWorld:
    def __init__(self, layout, rng=None, room_birds=ROOM_BIRDS, *, attempt=0, dove_take=0):
        rng = rng or random.Random()
        self.layout = dict(layout)
        self.room_birds = room_birds    # the rooms' own doves and pigeons, not only the escape's
        self.seed = rng.random()
        self.stride_rng = random.Random(f'{self.seed}:strides:{attempt}')
        self.next_stride = 0
        self.rooms = {}
        self.flock = Flock(random.Random(rng.random()), self.layout)
        self.kites = Kites(random.Random(rng.random()), self.layout, self.sky_at)
        self.clouds = Clouds(random.Random(rng.random()), self.layout)
        self.window = WindowScene(random.Random(rng.random()))
        self.window.fall_rng = random.Random(rng.random())
        self.window_room = None
        self.tick = 0
        self.last = None            # (room, footing) last tick
        self.guards = ()            # (room, ((x, floor), ...)) last tick
        self.burst = False
        self.dove_take = dove_take
        self.takeoff = None
        self.running_jump = False
        self.plaster_breaks_left = []
        self.last_plaster_break = None

    def next_plaster_break(self, rng):
        """Use all three breaks before refilling, even across a room cut."""
        if not self.plaster_breaks_left:
            self.plaster_breaks_left = list(PLASTER_BREAKS)
        choices = [name for name in self.plaster_breaks_left if name != self.last_plaster_break]
        name = rng.choice(choices)
        self.plaster_breaks_left.remove(name)
        self.last_plaster_break = name
        return PLASTER_BREAKS[name]

    def origin(self, room):
        return self.layout.get(room, (0, 0))

    def sky_at(self, x, y):
        """Whether the world place x, y is on the open sky of a room read: None in a room
        not read yet."""
        for room, ambience in self.rooms.items():
            ox, oy = self.origin(room)
            if ox <= x < ox + WIDTH and oy <= y < oy + HEIGHT:
                return bool(ambience.sky[int(y - oy), int(x - ox)])
        return None

    def enter(self, room, air):
        """The room's ambience as he left it, or, the first time, a new one read from air."""
        if room not in self.rooms:
            RooftopAmbience(room, air, random.Random(f'{self.seed}:{room}:own'), self)
        return self.rooms[room]

    def join(self, ambience):
        room, air = ambience.room, ambience.air
        self.rooms[room] = ambience
        if room not in self.layout:
            self.layout[room] = (0, 0)
        if air.window is not None:
            birds = (OPENING_DOVES, PIGEONS_A_ROOM)
        else:
            birds = (DOVES_A_ROOM, PIGEONS_A_ROOM) if self.room_birds else ((0, 0), (0, 0))
        self.flock.join(room, air, random.Random(f'{self.seed}:{room}'), *birds)
        if air.window is not None:
            self.window.window, self.window.shards, self.window_room = air.window, air.shards, room
            self.window.fall = air.fall
        if self.tick == 0 and len(self.rooms) == 1:
            # The kites over the room the level begins in.
            self.kites.settle(self.origin(room)[0] + WIDTH / 2)

    def advance(self, room, footing, events=None):
        """One tick of every room read (only his own seeing him), and of the birds, kites,
        clouds and the window over them all."""
        self.tick += 1
        events = events or RooftopEvents()
        for ambience in self.rooms.values():
            mine = ambience.room == room
            ambience.step(footing if mine else None, events if mine else None)
        # SEQS 4 can turn into an ordinary fall before the hands catch.
        # Remember the flight across camera cuts, consume it on contact.
        self.running_jump = footing is not None and (
            footing.sequence == 4 and 40 <= footing.action <= 43 or self.running_jump and footing.falling)
        threats, noise = self.threats(room, footing, events)
        self.opening_burst(events)
        self.flock.advance(room, threats, noise)
        prince_x = footing.x if footing is not None else events.prince[0] if events.prince is not None else None
        world_x = None if prince_x is None else self.origin(room)[0] + prince_x
        self.kites.advance(world_x)
        self.clouds.advance()
        window_x = (WIDTH / 2 if world_x is None else world_x - self.origin(self.window_room)[0])
        self.window.advance(self.tick, events.opening, events.opening_tick, window_x, room == self.window_room)

    def threats(self, room, footing, events):
        """((x, y, reach), ...) in world places of what frightens the birds this tick,
        and where the first of them is."""
        ox, oy = self.origin(room)
        last, self.last = self.last, (room, footing)
        threats, noise = [], None
        here = self.rooms.get(room)
        prince = None
        if footing is not None:
            prince = (ox + footing.x, oy + footing.floor - 30)
            careful = footing.sequence in CAREFUL_STEP_SEQUENCES
            moved = footing.x - last[1].x if last is not None and last[0] == room and last[1] is not None else 0
            # Stepping carefully, or standing still, he can come close.
            calm = careful or (moved == 0 and footing.on_floor)
            threats.append((*prince, CAREFUL_NEAR if calm else FLEE_NEAR))
            if not careful and (abs(moved) >= RUNNING or not footing.grounded):
                threats.append((*prince, FLEE_RUNNING))
        elif events.prince is not None:
            prince = (ox + events.prince[0], oy + events.prince[1])
            threats.append((*prince, FLEE_NEAR))
        if prince is not None:
            noise = prince[0]
            if here is not None and here.landed:
                threats.append((*prince, FLEE_LANDING))
            if events.fighting:
                threats.append((*prince, FLEE_FIGHT))
        before = dict(enumerate(self.guards[1])) if self.guards and self.guards[0] == room else {}
        for index, (x, floor) in enumerate(events.guards):
            if index in before and abs(x - before[index][0]) >= RUNNING:
                threats.append((ox + x, oy + floor - 30, FLEE_GUARD))
                noise = ox + x if noise is None else noise
        self.guards = (room, tuple(events.guards))
        return threats, noise if noise is not None else ox + WIDTH / 2

    def opening_burst(self, events):
        """At the window escape the start room's doves go up and fly off for good."""
        if self.burst or events.opening in (None, 'done') or self.window_room is None:
            return
        self.burst = True
        ox, _oy = self.origin(self.window_room)
        window_x = ox + (WINDOW_BOX[0] + WINDOW_BOX[2]) / 2
        flock = [bird for bird in self.flock.birds if bird.state == 'perched' and bird.perch is not None
                 and bird.perch[0] == self.window_room and round(bird.x - ox) in EDGE_SPOTS]
        if flock:
            self.takeoff = palace_doves.launch_flock(flock, ox, window_x, self.seed, self.dove_take)


@dataclass(eq=False)
class RooftopAmbience:
    """One room of the rooftops: its own dust and grit, and the world it is part of, whose
    birds, kites, clouds and window go from room to room."""

    room: int
    air: RooftopAir
    rng: random.Random = field(default_factory=random.Random)
    world: 'RooftopWorld | None' = None
    knocked: list = field(default_factory=list)    # [(Splinters or Kick, his floor row)]
    grains: list = field(default_factory=list)
    tick: int = 0
    last: object = None             # his footing last tick here
    peak: int = 0                   # how high he has been since he left the floor
    landed: bool = False            # he came down hard this tick
    floor_row: int | None = None    # his floor row when he was last here
    front: list = field(default_factory=list)      # drawn again over the characters
    sounds: list = field(default_factory=list)

    def __post_init__(self):
        self.sky = self.air.sky
        if self.world is None:
            self.world = RooftopWorld({self.room: (0, 0)}, random.Random(self.rng.random()))
        self.plaster_rng = random.Random(f'{self.world.seed}:{self.room}:plaster')
        self.guard_rng = random.Random(f'{self.world.seed}:{self.room}:boots')
        self.guard_last = {}
        self.watch_ticks = {}
        self.next_scuff = 0
        self.world.join(self)
        self.sea = None
        self.rigging = None
        self.stall_cover = None
        self.market_cat = None
        self.wildlife = None
        if self.room == market_cat.MARKET:
            self.market_cat = market_cat.Cat(market_cat.choose(self.world.seed, self.world.dove_take))
        self.near_wash = ()
        self.ship_frame = None
        if self.air.harbor_rgb is not None:
            from pop2.harbor_water import HarborWater, SternReflection
            from pop2.harbor_wildlife import PIER, PierWildlife

            if self.room == PIER:
                self.wildlife = PierWildlife(self.world.seed, self.world.dove_take)
            self.harbor_sky_mask = sky_steps(self.air.harbor_rgb[:HORIZON], HARBOR_SKY_KEYS) >= 0
            self.sea = HarborWater(self.room, self.air.harbor_rgb, self.origin[0], self.world.seed,
                                   cover=self.air.covered.get(1))
            if self.room == SHIP_ROOM:
                from pop2.harbor_rigging import ShipRigging
                from pop2.render_opening import rooftop_scene_data

                _, shapes, pieces = rooftop_scene_data()
                self.sea.stern = SternReflection(shapes, pieces)
                self.rigging = ShipRigging(shapes[3622])

    @property
    def origin(self):
        return self.world.origin(self.room)

    def see_gates(self, art):
        """Nothing on the rooftops watches gates."""

    def advance(self, terrain=None, footing=None, thuds=(), shakes=(), events=None):
        """One game tick of the whole level, the Prince in this room."""
        self.world.advance(self.room, footing, events)

    def step(self, footing, events):
        """One tick of the room's own effects; footing and events None while he is elsewhere."""
        self.tick += 1
        self.landed = False
        if footing is not None:
            self.floor_row = max(0, min(2, footing.floor // TILE_HEIGHT))
            if self.room in WOODEN_FLOORS:
                # The landing drawing and the physics flag disagree on two
                # jumps. Only the local splinter clock follows the drawing.
                if (footing.sequence, footing.action) == (11, 81):
                    footing = replace(footing, grounded=False)
                elif (footing.sequence, footing.action) == (3, 26):
                    footing = replace(footing, grounded=True)
            if self.last is None and (self.room in DUSTY_FLOORS or self.room in WOODEN_FLOORS):
                # A cut or a ledge grab interrupts our view of the jump.
                self.peak = 0
            if not footing.grounded:
                self.peak = max(self.peak, footing.height)
            hardness = hard_landing(self.last, footing, self.peak)
            if hardness is not None:
                self.land(int(footing.foot), footing.floor, hardness, footing.x - self.last.x,
                          self.floor_row, self.peak, self.rng)
                self.landed = True
            if footing.on_floor:
                self.peak = 0
        for grain in self.grains:
            grain.age += 1
        self.grains = [grain for grain in self.grains if grain.age < grain.life]
        if events is not None and events.contact is not None:
            self.loosen_plaster(events.contact, footing)
        if self.guard_last or (events is not None and events.steps):
            self.pursuit(events.steps if events is not None else ())
        if footing is not None and (footing.sequence, footing.action) == (RUN_CYCLE_SEQUENCE, 10):
            self.running_heel(footing)
        if self.wildlife is not None and events is not None:
            last = self.world.last
            self.wildlife.arrive(self.world.tick, from_market=last is not None and last[0] == market_cat.MARKET)
        if self.market_cat is not None:
            self.market_cat.advance(self.world.tick, footing, self.landed)
        self.last = footing
        for loose, _row in self.knocked:
            loose.advance()
        self.knocked = [(loose, row) for loose, row in self.knocked if len(loose)]

    def running_heel(self, footing):
        """On 9 to 10 the sole comes down flat while the body passes over it."""
        last, world = self.last, self.world
        if self.room not in DUSTY_FLOORS and self.room not in WOODEN_FLOORS:
            return
        if (last is None or (last.sequence, last.action) != (RUN_CYCLE_SEQUENCE, 9)
                or not last.on_floor or not footing.on_floor or not footing.down
                or last.floor != footing.floor or self.floor_row != 1
                or world.tick < world.next_stride):
            return
        stride = footing.x - last.x
        if not RUNNING <= abs(stride) <= MOST_LANDING_STRIDE or abs(footing.foot - last.foot) > 2:
            return
        # The centre of the painted sole is two pixels behind its support.
        foot = int(footing.foot) + (2 if stride < 0 else -2)
        if not self.scuff_clear(foot) or world.stride_rng.random() >= STRIDE_CHANCE:
            return
        if self.land(foot, footing.floor, 0, stride, self.floor_row, 0, world.stride_rng, scuff=True):
            world.next_stride = world.tick + STRIDE_GAP

    def scuff_clear(self, foot):
        # The pursuer may be on the far side of the street. Avoid stacking
        # effects at the same feet or starting halfway through a screen cut.
        return (24 <= foot < WIDTH - 24 and len(self.knocked) < MOST_KNOCKED // 2
                and all(abs(foot - loose.foot) >= TILE_WIDTH for loose, _ in self.knocked))

    def pursuit(self, steps):
        """One observation per guard. A cut, disappearance or spawn breaks the stride."""
        for step in steps:
            last = self.guard_last.get(step.key)
            contact = step.contact
            if last is None or contact is None:
                continue
            stride = step.x - last.x
            if abs(stride) > MOST_LANDING_STRIDE:
                continue
            kind = contact.kind
            if kind == 'fall':
                if last.fall_speed is None:
                    continue
                hardness = impact_from_speed(last.fall_speed)
            else:
                sequence, action = step.pose
                if last.pose != (sequence, action - 1) or last.floor != step.floor:
                    continue
                hardness = 0.0
            if kind != 'run':
                self.break_lip(contact, guard=True)
                if kind == 'push':
                    continue
            if self.room not in WOODEN_FLOORS and self.room not in DUSTY_FLOORS:
                continue
            sole = contact.mask.getbbox()
            if sole is None:
                continue
            foot = contact.left + (sole[0] + sole[2] - 1) // 2
            # Leave half the budget for the Prince. Keep routine scuffs
            # clear of other impacts, partly visible entrances and stops.
            scuff = kind == 'run'
            if not 0 <= foot < WIDTH or len(self.knocked) >= MOST_KNOCKED // 2:
                continue
            if scuff:
                if self.tick < self.next_scuff or abs(stride) < RUNNING or not self.scuff_clear(foot):
                    continue
                if self.room in DUSTY_FLOORS:
                    hardness = 0.15
            peak = GUARD_JUMP_PEAK if kind == 'land' else 0
            if self.land(foot, step.floor, hardness, stride, contact.row, peak, self.guard_rng, scuff=scuff):
                self.next_scuff = self.tick + GUARD_SCUFF_GAP
        if self.room == SHIP_ROOM:
            # One clock per stopped guard. Forget a runner when he moves,
            # leaves the room or is no longer visible.
            self.watch_ticks = {
                (s.key, s.x): self.watch_ticks.get((s.key, s.x), -1) + 1
                for s in steps if s.watching
            }
        self.guard_last = {step.key: step for step in steps}

    def land(self, foot, floor, hardness, stride, row, peak, rng, *, scuff=False):
        """Emit only at a visible boot, on the painted floor at its own depth."""
        room = self.air.room
        if room not in WOODEN_FLOORS and room not in DUSTY_FLOORS or len(self.knocked) >= MOST_KNOCKED:
            return False
        hidden = self.air.covered.get(row)
        if hidden is not None and 0 <= foot < WIDTH and 0 <= floor - 3 < HEIGHT and hidden[floor - 3, foot]:
            return False
        if room in WOODEN_FLOORS:
            # The ship room has water to the left of the five dock tiles.
            left = 5 * TILE_WIDTH if room == SHIP_ROOM else 0
            if row != DOCK_ROW or foot < left:
                return False
            # Scripted jumps report zero fall speed. The upright hop
            # rises 11 pixels, a running leap 28. Ignore the crouch's small
            # sideways shift as the upright landing settles.
            impact = max(hardness, min(1.0, (peak - 11) / 34))
            if peak <= 11 and not hardness and not scuff:
                stride = 0
            loose = Splinters(foot, floor, impact, rng, stride, left, scuff=scuff)
        elif row == 1:  # the market pavement, below its raised masonry
            jump_impact = min(1.0, (peak - 12) / 80)
            loose = Kick(foot, floor, max(hardness, jump_impact), rng, stride, trailing=scuff and not hardness)
        else:
            return False
        self.knocked.append((loose, row))
        return True

    def loosen_plaster(self, contact, footing):
        if contact.kind == 'catch':
            last = self.world.last
            if last is None or last[1] is None or last[1].on_floor:
                return
        else:
            last = self.last
            if last is None or footing is None or abs(footing.x - last.x) > MOST_LANDING_STRIDE:
                return
            # A scripted jump has one final toe pose and one first landing
            # pose. A free fall goes straight to the grounded recovery pose.
            if footing.sequence in (17, 20, 63):
                if not last.falling or not footing.on_floor:
                    return
            elif last.sequence != footing.sequence or last.action + 1 != footing.action:
                return
        self.break_lip(contact)

    def break_lip(self, contact, *, guard=False):
        for lip in self.air.lips:
            if contact.touches(lip, self.air.covered.get(lip.row)):
                if guard and any(g.x == lip.x and g.row == lip.row and g.age < 4 for g in self.grains):
                    return
                kind = 'land' if contact.kind == 'fall' else contact.kind
                self.crumble(lip, kind, self.guard_rng if guard else self.plaster_rng)
                break

    def crumble(self, lip, kind, rng):
        heavy = kind == 'catch' and self.world.running_jump
        if heavy:
            pieces = list(self.world.next_plaster_break(rng))
            for _ in range(rng.randint(1, 2)):
                pieces.append((rng.randint(2, 5), rng.uniform(0.7, 1.4), 0.65, ()))
        elif kind == 'land':
            # The heel knocks a crumb over the rim. It rolls close to the face.
            pieces = [(0, 0.90, 0.30, PLASTER_CRUMB), (2, 0.65, 0.20, ())]
        else:
            # The toe peeling away, or hands catching after a shorter fall.
            pieces = [(0, 0.85, 0.45, ()), (2, 0.60, 0.20, ())]
        for delay, speed, lift, turns in pieces:
            drift = speed * rng.uniform(0.9, 1.1) * (1.25 if heavy else 1)
            if heavy:
                life = rng.randint(13, 15) if turns else rng.randint(9, 12)
            else:
                life = rng.randint(8, 10)
            wait = delay + rng.randrange(2) if delay else 0
            self.grains.append(Grain(lip.x, lip.y + int(delay > 0), lip.row, lip.outward, drift,
                                     lift * rng.uniform(0.8, 1.2), life, -wait, turns))

    def plaster_pixels(self):
        inks = MARKET_PLASTER if self.room in DUSTY_FLOORS else PLASTER_INKS
        for grain in self.grains:
            hidden = self.air.covered.get(grain.row)
            for x, y, ink in grain.pixels(inks):
                if 0 <= x < WIDTH and 0 <= y < HEIGHT and (hidden is None or not hidden[y, x]):
                    yield x, y, ink

    # Drawing

    def draw(self, frame):
        world, origin, air = self.world, self.origin, self.air
        parts = world.clouds.pictures(origin, air.steps)
        parts += world.kites.pictures(origin, self.sky)
        behind, ahead = world.flock.pictures(origin, self.sky, self.floor_row)
        parts += behind
        if self.sea is not None:
            water, self.near_wash = self.sea.pixels(frame, world.tick, self.ship_frame)
            parts += water
            if self.room == market_cat.MARKET:
                cloth = market_breeze(air.harbor_rgb, frame, world.tick)
                if cloth is not None:
                    parts.append(cloth)
                pose = air.stall.pose(world.tick) if air.stall is not None else None
                self.stall_cover = None
                if pose is not None:
                    goods, self.stall_cover = pose
                    parts.append(goods)
            if self.rigging is not None and self.ship_frame is not None:
                rig = self.rigging.pixels(frame, air.harbor_rgb, self.ship_frame)
                if rig is not None:
                    parts.append(rig)
        self.front = list(ahead)
        if air.window is not None and world.window.shards:
            # In front of the curtain and the guard, already drawn (the frame is nearer
            # than the room), behind the Prince.
            parts += lattice_pixels(frame, world.window.shards)
            if air.fall is not None and world.window.crash_at is not None:
                chip = last_chip(frame, world.tick - world.window.crash_at, air.fall[1][0])
                if chip is not None:
                    parts.append(chip)
            glints = world.window.glint_pixels(world.tick)
            if glints is not None:
                parts.append(glints)
        if self.sea is None:
            frame = painted(frame, parts)
        else:
            # Sample after the rigging moves so the sky reaches right up to
            # each rope, including the pixels it has just uncovered.
            pixels = painted_pixels(frame, parts)
            view = pixels[:HORIZON, :, :3]
            # Four highlights on the sail use the horizon blue high in the sky.
            visible = self.harbor_sky_mask & (view == air.harbor_rgb[:HORIZON]).all(axis=2)
            offset = origin[0] - world.origin(SHIP_ROOM)[0]
            numpy.copyto(view, harbor_sky(offset, world.tick), where=visible[:, :, None])
            if self.wildlife is not None:
                for x, y, colour in self.wildlife.pixels(world.tick):
                    if 0 <= x < WIDTH and (visible[y, x] if y < HORIZON else self.sea.allowed[y, x]):
                        pixels[y, x, :3] = colour
            frame = Image.fromarray(pixels, frame.mode)
        loose = [knocked.pixels(self.air.covered.get(row)) for knocked, row in self.knocked]
        if loose:
            frame = painted(frame, loose)
        falling = list(self.plaster_pixels())
        falling.extend(cornice_gust(air, world.tick, world.seed))
        if falling:
            xs, ys, colours = zip(*falling)
            frame = painted(frame, [(numpy.array(xs), numpy.array(ys), numpy.array(colours, dtype=numpy.uint8))])
        if air.window is not None:
            glass = world.window.falling_pixels(world.tick)
            if glass is not None:
                frame = painted(frame, [glass])
        return frame

    def market_mask(self, mask):
        # CUST 4350 draws the entire stall as one piece. Leave the mask
        # alone if this actor passes in front (including a tumbling guard).
        if self.stall_cover is None or mask.crop(STALL) != self.air.stall.still_cover:
            return mask
        mask = mask.copy()
        mask.paste(self.stall_cover, STALL)
        return mask

    def over_actors(self, frame, player_bounds=None):
        """What is nearer than the Prince, drawn over the characters (once a draw): the
        birds by a perch in front of his floor."""
        front, self.front = self.front, []
        frame = painted(frame, front)
        if self.market_cat is not None:
            frame = self.market_cat.draw(frame, self.world.tick)
        return frame

    def curtain(self, index, picture):
        """The window's curtain picture: the game's own (index of its nine, picture), once
        he is out stirring on the wind, or pushed aside by the guard; and how many columns
        further left than the game's it reaches."""
        window = self.air.window
        if window is None or index != CURTAIN_REST:
            return picture, 0
        scene = self.world.window
        if scene.curtain_aside() is not None:
            return window.asides.get(scene.curtain_aside(), picture), 0
        stirred = window.stirs.get(scene.curtain_stir())
        return (picture, 0) if stirred is None else (stirred, CURTAIN_MARGIN)

    def draw_guard(self, frame):
        """frame with the guard who comes to the window, inside the window's frame, drawn
        before its curtain: WindowScene.draw_guard."""
        return frame if self.air.window is None else self.world.window.draw_guard(frame)


def painted_pixels(frame, parts):
    pixels = numpy.array(frame)
    for xs, ys, colours in parts:
        if len(xs):
            pixels[ys, xs, :3] = colours
    return pixels


def painted(frame, parts):
    """frame with parts ((xs, ys, colours), ...) put in."""
    parts = list(parts)
    if not any(len(xs) for xs, _, _ in parts):
        return frame
    return Image.fromarray(painted_pixels(frame, parts), frame.mode)


_colours = []


def rooftop_colours():
    """The rooftops' palette (CTBL 3500) and its tables, made once."""
    if not _colours:
        from pop2.cavern_ambience import Colours
        try:
            from pop2.render_opening import decode_ctbl, load_resource_file

            palette = decode_ctbl(load_resource_file('Rooftops.rsrc')['CTBL'][3500]['data'])
        except (FileNotFoundError, KeyError, OSError):
            colours = (*SKY_RAMP, (180, 166, 139), (154, 131, 138), (132, 123, 123),
                       (0, 0, 0), (255, 255, 255))
            palette = {index: (*colour, 255) for index, colour in enumerate(colours)}
        _colours.append(Colours(palette))
    return _colours[0]


def level_layout(terrain, start, rooms):
    """{room: (x, y)} of the rooms (those given), each in its place on the level's map
    from the start room at 0, 0, found through the rooms' links."""
    layout, queue = {start: (0, 0)}, [start]
    steps = dict(left=(-WIDTH, 0), right=(WIDTH, 0), up=(0, -ROOM_TALL), down=(0, ROOM_TALL))
    while queue:
        room = queue.pop(0)
        x, y = layout[room]
        for side, (dx, dy) in steps.items():
            near = terrain.neighbor(room, side)
            if near is not None and near in rooms and near not in layout:
                layout[near] = (x + dx, y + dy)
                queue.append(near)
    return layout
