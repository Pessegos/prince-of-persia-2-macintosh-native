"""Cross-room effects in the ruins. Only visual observations cross the file boundary."""

from array import array
from bisect import bisect_left, bisect_right
from dataclasses import dataclass


@dataclass(slots=True)
class Exposure:
    """A continuous visit. Count real advances, never trust an elapsed tick as a loop bound."""
    room: int
    wind: int
    updates: int = 0


class WindHistory:
    def __init__(self):
        self.starts = array('I')
        self.visits = []
        self.seed = None
        self.tick = None

    def append(self, index, groups):
        room, wind, _ = groups['ruins_air'][0]
        seed, tick = groups['air'][0]
        # A retry may have a held picture before the new wind exists.
        # Compare with the last wind sample, even in the same room.
        reset = seed != self.seed
        if reset or self.visits[-1].room != room:
            self.starts.append(index)
            self.visits.append(Exposure(room, wind))
        if tick and (reset or self.tick != tick):
            self.visits[-1].updates += 1
        self.seed, self.tick = seed, tick

    def entry(self, start, index):
        i = bisect_right(self.starts, index)
        return max(start, self.starts[i - 1]) if i else start

    def restore(self, renderer, terrain, start, entry):
        """Advance only the wind between visits, without loading the rooms behind us."""
        from pop2.ruins_ambience import RuinsWind

        i = bisect_left(self.starts, start)
        j = bisect_left(self.starts, entry)
        for k in range(i, j):
            visit = self.visits[k]
            if not visit.wind:
                continue
            if renderer.ruins_wind is None:
                renderer.ruins_wind = RuinsWind(rng=renderer.effect_rng('wind'))
                renderer.ruins_wind.prime()
            wind = renderer.ruins_wind
            wind.open = visit.wind == 2
            for _ in range(visit.updates):
                wind.advance()
            wind.went(visit.room, self.visits[k + 1].room, terrain.neighbor)


def observe_ruins(groups, renderer):
    from pop2.ruins_ambience import BAT_KINDS, FLYING, HANGING, STIRRING

    cave = renderer.ambience
    if cave is None:
        return
    wind = 0 if renderer.ruins_wind is None else 1 + int(cave.air.windy)
    groups['ruins_air'] = [(cave.room, wind, renderer.desert_wind is not None)]
    if cave.grain_hits:
        groups['grains'] = sorted(set(cave.grain_hits))
    # A bat can come from the next room before the Prince has seen it.
    # Record its displayed pose instead of replaying every earlier roost.
    sprites = (HANGING, STIRRING, *FLYING)
    rows = [(round(b.x), round(b.y), 0, sprites.index(b.sprite())) for b in cave.roost_bats]
    rows.extend((round(b.x), round(b.y), 1 + BAT_KINDS.index(b.kind), b.flap) for b in cave.bats)
    if rows:
        groups['wings'] = rows


def poses(rows, sky):
    from pop2.ruins_ambience import BAT_KINDS, FLYING, Bat, RoostBat

    far, near = [], []
    for x, y, kind, frame in rows:
        if not kind:
            if frame < 2:
                near.append(RoostBat((), x, y, stir=frame))
            elif frame - 2 < len(FLYING):
                near.append(RoostBat((), x, y, state='flying', flap=frame - 2))
        elif sky and kind <= len(BAT_KINDS):
            flight = BAT_KINDS[kind - 1]
            if frame < len(flight.frames):
                far.append(Bat(flight, x, y, 1, y, 0, flap=frame))
    return far, near
