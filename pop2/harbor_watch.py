"""Small, one-shot gestures by the three guards who watch the ship leave."""

import numpy
from PIL import Image


# Ages from the first still frame after braking. Each guard reacts in his
# own time. Hold the last drawing while the ship leaves the screen.
LOWER = ((5, 1), (7, 2), (9, 3), (12, 4), (21, 3))
LEAN = ((6, 1), (8, 2), (10, 3), (13, 4), (23, 3), (27, 2))
BREATH = ((3, 1), (5, 2), (8, 1), (10, 0), (12, -1), (15, 0),
          (18, 1), (22, 0), (25, -1), (29, 0), (33, 1), (36, 0))


def gesture(lane, age):
    return next((pose for start, pose in reversed((LOWER, LEAN, BREATH)[lane]) if age >= start), 0)


def shoulders(body, lift=0, lean=0):
    """Keep the turban and profile intact. The tunic takes up the
    movement in the rows between the shoulders and the belt."""
    if not lift and not lean:
        return body
    pixels = numpy.array(body)
    # The sleeve steps out at these four rows. Bend at those steps to
    # keep the outline continuous, with the cuff still above the elbow.
    for seam in (24, 20, 29, 18)[:lean]:
        pixels[:seam, :-1] = pixels[:seam, 1:]
        pixels[:seam, -1] = 0
    if lift > 0:
        folds = [22, 26][:lift]
        pixels = numpy.insert(pixels, folds, pixels[folds], axis=0)
    elif lift < 0:
        pixels = numpy.delete(pixels, 26, axis=0)
    return Image.fromarray(pixels)


def lower_hand(body, drop):
    """Pivot the bracer at the sleeve. The fist and hilt travel together."""
    pixels = numpy.array(body)
    original = numpy.asarray(body)
    # Right edge of the arm in pose 166, from the cuff to the knuckles.
    seam = (10, 13, 14, 14, 14, 13, 13, 12, 11, 10, 9, 8, 7, 7, 7, 6, 5)
    for y, stop in enumerate(seam, 32):
        pixels[y, :stop] = 0
    for y in range(32, 49 + drop):
        # Extend the forearm in the solid gold rows. Bring the wrist
        # back towards the hip at the two steps in the bracer edge.
        row = y - int(y >= 35) - int(drop == 2 and y >= 39)
        dx = int(y >= 37) + int(drop == 2 and y >= 42)
        stop = seam[row - 32]
        pixels[y, dx:dx + stop] = original[row, :stop]
    return Image.fromarray(pixels)


def draw_watcher(layer, art, guard, bounds, lane, age):
    """Draw the original left-facing stance with one gesture, or defer to
    the normal renderer. Return the inclusive bounds of the painted sword."""
    pose = gesture(lane, age)
    if not pose:
        return None
    state = guard.state
    body = art.body(state, guard.palette_variant)
    if body is None or body.size != (31, 79):
        return None
    # Guard FRAM 17 normally carries blade 30 at (-26, -18). Blade 29
    # angles the tip down three more pixels without stretching the blade.
    blade, dx, dy, lift = 30, 0, 0, 0
    if lane == 0:
        drop = 1 if pose < 3 else 2
        body = lower_hand(body, drop)
        if pose == 4:
            lift = -1
        if pose == 1:
            dx = dy = drop
        else:
            blade, dx, dy = 29, drop - 1, drop + 2
    elif lane == 1:
        lift = -int(pose >= 3)
    else:
        lift = pose
    body = shoulders(body, lift=lift, lean=pose if lane == 1 else 0)
    layer.paste(body, (bounds[0], bounds[1] - lift), body)
    return art.draw_sword(layer, state, bounds, (1, blade, 26 - dx, -18 + dy))
