"""Short pixel animations for sandstone dislodged by the mechanisms in the ruins."""

from dataclasses import dataclass

from pop2.cavern_ambience import GATE_FOOT, SLAM_PUFF, TILE_FOOT, TILE_PUFF
from pop2.cavern_stone_dust import DustStroke, StoneChip
from pop2.terrain import TILE_WIDTH, floor_y


# The sand squeezes out as a low wedge. The light edge outlasts the body
# by a frame, then splits into short streaks on the paving.
SAND_FAN = (
    (0, ("   22", " 22232221", "12222211211", " 11111  11")),
    (1, ("    22", "   2232211", " 22221222211", "11111   112111")),
    (2, ("      2", "    222221", "  121122222 11", "  11    1111  1")),
    (4, ("       22", "    211 2211", "    11    111  1")),
    (5, ("      11   2", "     1   1211")),
    (6, ("       1   11",)),
    (7, ("            1",)),
)
# A little sand scraped by iron. The slow close only stirs this much.
SIFT = (
    (0, ("  22", "122211")),
    (1, ("   22", " 112211")),
    (2, ("    21", "  11  1")),
    (3, ("     1",)),
)
# A flat fold seen almost end-on. The entrance throws it towards the
# viewer. At a break it creeps from under the middle of the debris.
FOLD = (
    (0, ("  22", " 222221", "11221111")),
    (0, ("   222", " 22222221", "111221111")),
    (1, ("   221", " 122122211", " 11   1111")),
    (1, ("    21", "   211  211", "   1     11")),
    (2, ("     1    11",)),
)
# The lower shelf splits along a longer, uneven edge than a door sill.
BREAK = (
    (0, ("     22", "  2223222 22", "12222211222211", " 1111    11111")),
    (0, ("      222", "   2223221   22", " 122211122222211", "111      1112111")),
    (1, ("      22", "   222122    22", "  1211 121112221", "  11      111 11")),
    (2, ("       2", "     2111    221", "   111      1211")),
    (3, ("      11      21", "     1      111")),
    (4, ("       1       1",)),
)


@dataclass(frozen=True)
class JointGrain:
    x: int
    y: int
    side: int
    delay: int

    def pixels(self, age):
        t = age - self.delay
        if 0 <= t < 5:
            x = self.x + self.side * (t // 2)
            y = self.y + t * (t + 1) // 2
            yield x, y, 2 if t < 3 else 1
            if t == 0:
                yield x + self.side, y, 1


@dataclass
class SandImpact:
    sources: tuple
    life: int
    age: int = 0

    def pixels(self):
        for source in self.sources:
            yield from source.pixels(self.age - 1)


def mechanism_dust(thud, rng):
    """Places on the ruins artwork relative to the contact reported by the game."""
    hard = thud.kind == SLAM_PUFF
    if thud.forward:
        # The panel closes inside the arched jambs, six pixels behind the sill.
        left, right, y = thud.left - 16, thud.right - 3, thud.left_floor - 6
        return SandImpact((
            DustStroke(left + 3, y + 1, 1, SIFT),
            DustStroke(left + 12, y + 1, 1, FOLD, forward=True),
            DustStroke(left + 30, y, 1, FOLD, delay=1, forward=True),
            DustStroke(right - 3, y + 1, -1, SAND_FAN if hard else SIFT, forward=True),
        ), 7)
    if thud.slab:
        # The iron lattice sits beyond its near column. Its foot recedes
        # 32 pixels to the right and 19 up across the paving.
        x = thud.left - GATE_FOOT[0] + TILE_WIDTH
        y = thud.left_floor + 1
        strokes = [DustStroke(x + 1, y + 1, 1, SAND_FAN if hard else SIFT),
                   DustStroke(x + 32, y - 18, 1, SIFT)]
        if hard:
            strokes.append(DustStroke(x + 15, y - 8, 1, FOLD, delay=1, forward=True))
        return SandImpact(tuple(strokes), 7 if hard else 4)
    if thud.kind == TILE_PUFF:
        # The near piece is broad and flat. The narrow end strikes farther
        # back. Chip trajectories vary without changing the ambient grit clock.
        x, y = thud.left - TILE_FOOT[0], thud.left_floor
        return SandImpact((
            DustStroke(x + 4, y + 11, -1, SAND_FAN),
            DustStroke(x + 47, y + 10, 1, BREAK, delay=1, forward=True),
            DustStroke(x + 80, y - 6, 1, FOLD),
            StoneChip(x + 5, y + 9, -rng.uniform(1.3, 1.8), 3.1, 0),
            StoneChip(x + 63, y + 1, rng.uniform(.9, 1.5), 2.4, 1),
        ), 8)
    raise ValueError('Expected a closing door, gate or landing slab')


def opening_joint(column, row):
    x, y = column * TILE_WIDTH, floor_y(row)
    return SandImpact((
        JointGrain(x + 3, y + 13, 1, 1),
        JointGrain(x + 7, y + 12, 1, 3),
        JointGrain(x + 50, y + 14, -1, 2),
    ), 8)
