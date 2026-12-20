"""Short gusts through the hanging goods and textiles in the level-one market."""

from functools import lru_cache

import numpy
from PIL import Image


# A puff comes in from the harbour, reaches the lighter awning a few
# ticks later and leaves both edges at rest. The second puff is weaker.
# Values are sideways travel at the very end of a tassel, in scene pixels.
GUST = (0, 1, 1, 2, 2, 2, 1, 1, 0, -1, -1, 0)
PUFF = (0, 1, 1, 1, 0, 0, -1, 0)
CYCLE = 83


def breeze(tick):
    for start, poses in ((4, GUST), (36, PUFF), (52, GUST)):
        if start <= tick < start + len(poses):
            return poses[tick - start]
    return 0


@lru_cache(maxsize=CYCLE)
def market_strokes(phase):
    """Destination and source pixels for one pose of the fringe and scallops."""
    moves = []
    # The red rug is heavy. Keep its woven border fixed and group
    # the threads in small uneven bunches.
    for left, right, delay in ((275, 286, 0), (286, 300, 1), (300, 310, 2),
                               (310, 326, 3), (326, 337, 4), (337, 350, 5)):
        angle = breeze(phase - delay)
        if not angle:
            continue
        for y in range(314, 323):
            dx = round(angle * (y - 313) / 9)
            if dx:
                for x in range(left, right):
                    source = min(349, max(275, x - dx))
                    moves.append((x, y, source, y + int(y >= 319 and angle == 2)))

    # Each striped point hangs at its own height. Keep the seam fixed
    # and curl the tips up a little as they swing into the shade.
    for left, right, tip, bottom, delay in ((471, 483, 477, 221, 9),
                                            (483, 497, 489, 225, 11),
                                            (497, 510, 502, 227, 12)):
        angle = breeze(phase - delay)
        if not angle:
            continue
        for x in range(left, right):
            edge = bottom - abs(x - tip)
            for y in range(bottom - 11, edge + 2):
                depth = (y - bottom + 12) / 12
                dx = round(angle * depth * .75)
                up = round(max(0, angle) * depth ** 2)
                if dx or up:
                    moves.append((x, y, min(509, x - dx), y + up))
    if moves:
        return numpy.asarray(moves, dtype=numpy.int16).T
    return None


# Hanging from the low rope. Each item starts below its knot and keeps
# its full silhouette below the neck. The fourth hangs beside a separate
# loop of cord. Its narrow neck must leave that loop in place.
STALL = (248, 173, 303, 196)
# Left, top, right, bottom (exclusive), neck length, and response to a
# gust from the harbour. The longer strings take longer to swing back.
HANGINGS = (
    (249, 173, 258, 184, 2, (0, 1, 1, 1, 0, 0, -1, -1, 0)),
    (260, 177, 270, 189, 3, (0, 0, 1, 1, 2, 1, 1, 0, -1, -1, -1, 0)),
    (275, 179, 287, 194, 4, (0, 0, 0, 1, 1, 1, 2, 2, 2, 1, 1, 0, 0, -1, -1, -1, 0)),
    (291, 179, 302, 196, 5, (0, 0, 0, 0, 0, 1, 1, 1, 1, 1, 0, 0, -1, -1, -1, -1, 0)),
)


def swing(tick):
    phase = tick % CYCLE
    # The small puff only catches two of the shorter, lighter objects.
    if 36 <= phase < 52:
        t = phase - 36
        return (int(1 <= t <= 3), int(4 <= t <= 7), 0, 0)
    t = phase - (52 if phase >= 52 else 4)
    if t < 0:
        return (0, 0, 0, 0)
    offsets = tuple(path[t] if t < len(path) else 0 for *_, path in HANGINGS)
    if phase >= 52:
        # The last gust reaches the long strings with less force.
        return tuple(min(1, dx) for dx in offsets)
    return offsets


class MarketStall:
    """The market painting has separate wall and foreground layers."""

    def __init__(self, art):
        self.wall = numpy.asarray(art.background.crop(STALL).convert('RGB'))
        foreground = art.foreground.crop(STALL)
        self.front = numpy.asarray(foreground)
        self.still_cover = foreground.getchannel('A')
        self.poses = {}

    def pose(self, tick):
        offsets = swing(tick)
        if not any(offsets):
            return None
        if offsets not in self.poses:
            self.poses[offsets] = self._swing(offsets)
        return self.poses[offsets]

    def _swing(self, offsets):
        left, top = STALL[:2]
        front = self.front.copy()
        for (x0, y0, x1, y1, neck, _), dx in zip(HANGINGS, offsets):
            if not dx:
                continue
            y, x = numpy.nonzero(self.front[y0-top:y1-top, x0-left:x1-left, 3])
            if x0 == 291:  # Loose loop to the right of the last neck.
                keep = (y > neck) | (x + x0 < 298)
                y, x = y[keep], x[keep]
            shift = numpy.rint(dx * numpy.minimum(y, neck) / neck).astype(int)
            y, x = y + y0 - top, x + x0 - left
            front[y, x] = 0
            front[y, x + shift] = self.front[y, x]

        # The same pose uncovers wall behind the cord and masks a runner
        # behind it. Never write into the cached room or its actor masks.
        y, x = numpy.nonzero((front != self.front).any(axis=2))
        ink = numpy.where(front[y, x, 3:] != 0, front[y, x, :3], self.wall[y, x])
        return (x + left, y + top, ink), Image.fromarray(front[:, :, 3])


def market_breeze(rgb, frame, tick):
    pose = market_strokes(tick % CYCLE)
    if pose is None:
        return None
    x, y, sx, sy = pose
    clear = numpy.all(numpy.asarray(frame)[y, x, :3] == rgb[y, x], axis=1)
    return x[clear], y[clear], rgb[sy[clear], sx[clear]]
