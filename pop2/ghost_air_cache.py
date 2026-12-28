"""Small, reader-private seek cache. No Python state is ever read from a replay."""

from collections import OrderedDict
from copy import deepcopy


# All mutable state here belongs to the projection. No scene, combat,
# game timer, sound queue, UI, control or shared recording is copied.
FIELDS = ('effect_tick', 'effect_seed', 'ambience', 'ambience_input', 'ruins_wind',
          'ruins_bats', 'sky_bats', 'horse_star_seen', 'horse_star', 'desert_wind')


def duplicate(renderer, terrain, data):
    # Keep one copy of the static room readings, artwork and dunes. The
    # bat callbacks remain bound to this reader's own renderer and map.
    shared = [renderer, terrain, *renderer.ambience_air.values()]
    cave, wind = data['ambience'], data['desert_wind']
    if cave is not None:
        for name in ('art', 'before_actors', 'impact_foreground', 'grit_floor', 'prince_mask'):
            item = getattr(cave, name, None)
            if item is not None:
                shared.append(item)
    if wind is not None:
        shared.extend((wind.dunes, wind.rocks_by_column))
    return deepcopy(data, {id(value): value for value in shared})


class AirCache:
    """Keyed by the last update included, so the next picture always paints normally."""

    def __init__(self):
        self.points = OrderedDict()

    def remember(self, index, renderer, terrain):
        if index in self.points or not renderer.measured or not 3 <= renderer.level.number <= 9:
            return
        stride = 120 if renderer.desert_wind is not None else 48
        if index % stride:
            return
        data = {field: getattr(renderer, field) for field in FIELDS}
        self.points[index] = duplicate(renderer, terrain, data)
        if len(self.points) > 24:
            self.points.popitem(last=False)

    def restore(self, start, stop, renderer, terrain):
        point = max((i for i in self.points if start <= i < stop), default=None)
        if point is None:
            return None
        self.points.move_to_end(point)
        renderer.restart_ambience()
        renderer.measured = True
        for field, value in duplicate(renderer, terrain, self.points[point]).items():
            setattr(renderer, field, value)
        return point + 1
