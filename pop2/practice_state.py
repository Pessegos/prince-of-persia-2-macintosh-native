"""Private, resource-free practice states built from the validated world codec."""

import json

from pop2 import save_game
from pop2.enemy_profiles import QuickDrawRandom
from pop2.save_game import SaveGameError
from pop2.sequence_runtime import SequenceState


# No device state, user bindings, held input, menu flags, saves or achievements.
_SCALARS = ('action', 'player_x', 'loaded_sword_type', 'bridge_last_room', 'turn_jump_direction',
            'scythe_catch_column', 'controls_flipped', 'waiting_step_direction', 'fall_pending_up')
_TRIPLES = ('pending_potion_pickup', 'final_saved_prince')
_COMBAT = ('automatic_turn', 'rooftop_escape', '_flame_wake_frame', 'ruins_meter_entry_frame')
_RUINS = ('tension_level', 'tension', 'remainder', 'alerts_ready', 'room_two_song')
ERRORS = (ValueError, KeyError, TypeError, IndexError, AttributeError, OverflowError, RecursionError)


def _actors(combat):
    for room, (actors, _) in combat.room_encounters.items():
        for i, actor in enumerate(actors):
            yield (0, room, i), actor
    if combat.ruins:
        for room, actors in combat.ruins.rooms.items():
            for i, actor in enumerate(actors):
                yield (1, room, i), actor


def _capture(scene):
    game, combat = scene.game, scene.combat
    if (game.death.counter >= 0 or game.complete or not combat.player.alive
            or not isinstance(combat.rng, QuickDrawRandom)):
        return None
    controls = {key: getattr(scene, key) for key in save_game.CONTROL_FIELDS if hasattr(scene, key)}
    doc = save_game.capture_snapshot(game, controls, practice=True)
    story = game.story
    doc['story'] = dict(minutes=story.minutes, frames_remaining=story.frames_remaining, tree_stage=story.tree_stage)
    doc['footsteps'] = game.runtime.footsteps.count
    doc['motion'] = save_game._pack({key: getattr(scene, key) for key in (*_SCALARS, *_TRIPLES, 'jump_descent_frame')
                                     if hasattr(scene, key)})
    doc['combat'] = {key: getattr(combat, key) for key in _COMBAT}
    slots = {id(actor): slot for slot, actor in _actors(combat)}
    doc['targets'] = [slots.get(id(actor)) for actor in (combat.guard, combat.target_cache)]
    ruins = combat.ruins
    if ruins:
        doc['ruins'] = {key: getattr(ruins, key) for key in _RUINS}
        doc['rooms'] = save_game._pack(ruins.rooms, compact=True)
        doc['targets'].extend(slots.get(id(actor)) for actor in (ruins.banked, ruins.cut_meter_head))
        doc['drawn'] = ruins.prince_drawn
    return json.dumps(doc, separators=(',', ':'), allow_nan=False).encode()


def capture_point(scene):
    try:
        return _capture(scene)
    except ERRORS:
        # A custom level or fixture with unsupported state remains watchable.
        return None


def _numbers(values, keys):
    if (not isinstance(values, dict) or set(values) - set(keys)
            or any(v is not None and (type(v) not in (int, bool) or abs(v) > 2**32) for v in values.values())):
        raise SaveGameError('Invalid practice state')
    return values


def _tuple(value, length):
    if value is not None:
        if (not isinstance(value, (tuple, list)) or len(value) != length
                or any(type(v) is not int or abs(v) > 65536 for v in value)):
            raise SaveGameError('Invalid practice coordinates')
        return tuple(value)


def _expand(obj):
    if '@' not in obj:
        return obj
    name, signature, *values = obj['@']
    if name == 'Fighter':
        from pop2.combat import Fighter
        cls = Fighter
    else:
        cls = save_game.CLASSES[name]
    fields, expected = save_game.record_fields(cls)
    if expected != signature or len(fields) != len(values) or len(obj) != 1:
        raise SaveGameError('Incompatible practice record')
    return {'record': name, 'fields': dict(zip(fields, values))}


def restore_point(point, resources):
    """Build fresh, detached objects every retry. Never mutate the campaign."""
    doc = json.loads(point.raw, object_hook=_expand)
    game, saved = save_game.restore_snapshot(doc, resources, practice=True)
    combat = game.combat
    if ((game.level.number, game.room_id, combat.world_frame) != (point.number, point.room, point.frame)
            or game.death.counter >= 0 or type(doc['footsteps']) is not int
            or not 0 <= doc['footsteps'] <= 2**32):
        raise SaveGameError('Mismatched practice frame')
    game.story = save_game._story(doc['story'])
    game.runtime.footsteps.count = doc['footsteps']
    motion = save_game._unpack(doc['motion'], resources, None)
    if not isinstance(motion, dict):
        raise SaveGameError('Invalid practice movement')
    for key in _TRIPLES:
        if key in motion:
            motion[key] = _tuple(motion[key], 3)
    descent = motion.pop('jump_descent_frame', None)
    if descent is not None and (not isinstance(descent, SequenceState)
                                or not 0 <= descent.action < len(resources.frames)):
        raise SaveGameError('Invalid practice drawing')
    _numbers({k: v for k, v in motion.items() if k not in _TRIPLES}, _SCALARS)
    if not 0 <= motion['action'] < len(resources.frames) or abs(motion['player_x']) > 10000:
        raise SaveGameError('Invalid practice pose')
    motion['jump_descent_frame'] = descent
    motion.update(saved['controls'])
    for key, value in _numbers(doc['combat'], _COMBAT).items():
        setattr(combat, key, value)
    ruins = combat.ruins
    if ruins:
        rooms = save_game._unpack(doc['rooms'], resources, None)
        save_game._ruins_rooms_valid(rooms, resources)
        ruins.rooms = rooms
        for key, value in _numbers(doc['ruins'], _RUINS).items():
            setattr(ruins, key, value)
        ruins.prince_drawn = _tuple(doc['drawn'], 5)
    combat.bind_opponent_footsteps()
    slots = dict(_actors(combat))
    refs = [slots[_tuple(slot, 3)] if slot is not None else None for slot in doc['targets']]
    if ruins:
        combat.guard, combat.target_cache, ruins.banked, ruins.cut_meter_head = refs
    else:
        combat.guard, combat.target_cache = refs
    return game, motion
