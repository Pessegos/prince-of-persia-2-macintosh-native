"""Light wind in the level-one ship's furled canvas and rigging.

The sail, spars and ropes share one drawing. Read only the flexible spans
of SHAP 3622 and pose them in ship coordinates before the actors are drawn.
"""

import numpy


# Departure step, fold tension, loop pose and bow of the taut line.
# The loose loop follows the first pull, without swinging past rest.
WIND = (
    (0, 0, 0, 0),
    (3, .35, 0, .35),
    (6, .85, 1, .7),
    (9, 1, 2, .8),
    (13, .8, 3, .55),
    (17, .4, 2, .2),
    (22, 0, 1, 0),
    (26, 0, 0, 0),
    (31, 0, 1, 0),
    (37, 0, 0, 0),
)

# Vertical offsets for columns 64 through 84. Keep both knots pinned.
SWING = numpy.array((
    (0,) * 21,
    (0, -1, -1, -1, -1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
    (0, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, -1, 0, 0, 0),
))


def breeze(step):
    for a, b in zip(WIND, WIND[1:]):
        if a[0] <= step < b[0]:
            t = (step - a[0]) / (b[0] - a[0])
            return tuple(u + (v - u) * t for u, v in zip(a[1:], b[1:]))
    return 0, 0, 0


def arch(position, start, end):
    fraction = (position - start) / (end - start)
    return numpy.maximum(0, 4 * fraction * (1 - fraction))


class ShipRigging:
    def __init__(self, sprite):
        self.rest = numpy.asarray(sprite)[:117, :88]
        ink = self.rest[:, :, 3] != 0
        y, x = numpy.indices(ink.shape)
        # Separate the loop from the shadow on the cloth and its end knot.
        loop = ink & (y >= 44) & (y < 60) & (x >= 60) & (x <= 86) & ((x <= y + 19) | (y >= 55))
        self.loop = numpy.where(loop & (x >= 64) & (x <= 84))
        self.stay = numpy.where(ink & (y >= 76) & (y < 117) & (x < 47) & (x >= y - 81))
        # Two visible spans of a rolled sail, above and beyond the spar.
        self.canvas = []
        for start, end, stop in ((8, 35, 27), (65, 83, 53)):
            xs = numpy.arange(start, end)
            mask = (ink & ~loop)[:stop, start:end]
            bottom = stop - 1 - mask[::-1].argmax(axis=0)
            self.canvas.append((xs, bottom, arch(xs, start, end - 1)))

    def pose(self, step):
        dest = self.rest.copy()
        _, swing, bow = breeze(step)
        # The sail is lashed to the spar. Only the shaded lip can tuck
        # under by one pixel. Its upper edge and lit folds stay put.
        for span, (xs, bottom, weight) in enumerate(self.canvas):
            lead = breeze(step - 2 * span)[0]
            trail = breeze(step - 2 * span - 3)[0]
            lifted = numpy.linspace(lead, trail, len(xs)) * weight > .5
            cols, hem = xs[lifted], bottom[lifted]
            dest[hem, cols, 3] = 0
            rows = hem - numpy.arange(1, 4)[:, None]
            dest[rows, cols] = self.rest[rows + 1, cols]

        y, x = self.loop
        dest[y, x, 3] = 0
        dest[y + SWING[round(swing), x - 64], x] = self.rest[y, x]

        y, x = self.stay
        dest[y, x, 3] = 0
        dest[y, x + numpy.rint(arch(y, 76, 116) * bow).astype(int)] = self.rest[y, x]
        return dest

    def pixels(self, frame, background, step):
        left = step * 2
        if not step or left >= self.rest.shape[1]:
            return None
        before = self.rest[:, left:]
        after = self.pose(step)[:, left:]
        y, x = numpy.where(numpy.any(before != after, axis=2))
        if not len(x):
            return None
        # Vacated pixels reveal the sky at the current screen position.
        sky = background[y, x]
        old = numpy.where(before[y, x, 3:4] != 0, before[y, x, :3], sky)
        new = numpy.where(after[y, x, 3:4] != 0, after[y, x, :3], sky)
        view = numpy.asarray(frame.crop((0, 0, before.shape[1], before.shape[0])))
        clear = numpy.all(view[y, x, :3] == old, axis=1)
        return x[clear], y[clear], new[clear]
