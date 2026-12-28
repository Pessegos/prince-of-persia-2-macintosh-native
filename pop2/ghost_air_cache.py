"""Small, reader-private seek cache. No Python state is ever read from a replay."""

from collections import OrderedDict
from copy import copy, deepcopy


# All mutable state here belongs to the projection. No scene, combat,
# game timer, sound queue, UI, control or shared recording is copied.
FIELDS = ('effect_tick', 'effect_seed', 'ambience', 'ambience_input', 'ruins_wind',
          'ruins_bats', 'sky_bats', 'horse_star_seen', 'horse_star', 'desert_wind')
OUTDOORS = ('rooftop_world', 'rooftop_seed', 'rooftop_attempt', 'dove_take',
            'beach_world', 'beach_seed', 'effect_joins')
OUTDOOR_INTERVAL = 120


def outdoor_readings(data):
    """Artwork and masks are shared within a reader. Flocks, wind and plants move."""
    if roof := data['rooftop_world']:
        yield from roof.flock.perches.values()
        for room in roof.rooms.values():
            yield room.sky
            yield room.air.window
            yield room.air.harbor_rgb
            if room.sea is not None:
                yield room.harbor_sky_mask
                yield room.sea.coast
                yield room.sea.field
                yield room.rigging
    if beach := data['beach_world']:
        for room in beach.rooms.values():
            # The plants are part of this breeze. All other fields are
            # readings of the painting, including a lazy colour table.
            for name, value in vars(room.air).items():
                if name != 'plants':
                    yield value
            yield from room.air.shores
            yield room.glints.chances
            yield room.fish.xs
            yield room.fish.ys


def outdoor_streams(data):
    """Independent RNGs whose entire state is a tuple of numbers."""
    if roof := data['rooftop_world']:
        for room in roof.rooms.values():
            yield from (room.rng, room.plaster_rng, room.guard_rng)
    if beach := data['beach_world']:
        for room in beach.rooms.values():
            for system in (room, room.glints, room.crabs, room.fish, room.lizard, room.footprints, *room.surf):
                yield system.rng


def duplicate(renderer, terrain, data):
    # Keep one copy of the static room readings, artwork and dunes. The
    # bat callbacks remain bound to this reader's own renderer and map.
    shared = [renderer, terrain, *renderer.ambience_air.values()]
    if 'rooftop_world' in data:
        shared.extend(outdoor_readings(data))
    cave, wind = data['ambience'], data['desert_wind']
    if cave is not None:
        for name in ('art', 'before_actors', 'impact_foreground', 'grit_floor', 'prince_mask'):
            item = getattr(cave, name, None)
            if item is not None:
                shared.append(item)
    if wind is not None:
        shared.extend((wind.dunes, wind.rocks_by_column))
    memo = {id(value): value for value in shared}
    if 'rooftop_world' in data:
        # Random.__reduce__ returns an immutable state tuple. Copying it
        # directly avoids walking 625 integers per stream in every room.
        memo.update((id(rng), copy(rng)) for rng in outdoor_streams(data))
    return deepcopy(data, memo)


class AirCache:
    """Keyed by the last update included, so the next picture always paints normally."""

    def __init__(self):
        self.points = OrderedDict()

    def remember(self, index, renderer, terrain):
        if index in self.points or not renderer.measured or not 1 <= renderer.level.number <= 9:
            return
        outside = renderer.level.number in (1, 2)
        if outside:
            # Roof and beach checkpoints hold several connected rooms.
            if not index or index % OUTDOOR_INTERVAL:
                return
        elif index % (120 if renderer.desert_wind is not None else 48):
            return
        fields = FIELDS + OUTDOORS if outside else FIELDS
        data = {field: getattr(renderer, field) for field in fields}
        self.points[index] = duplicate(renderer, terrain, data)
        if len(self.points) > (8 if outside else 24):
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
