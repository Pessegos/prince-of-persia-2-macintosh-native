"""Compare supplied human/Shadow mechanism fixtures in Macintosh and Windows."""

import argparse
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.probe_crossing_frame import KID, place_kid
from tools.probe_temple_player_shadow import TEMPLE, expect, read_actor, setup, turn
from tools.probe_temple_shadow_continuous import potion_cases
from tools.probe_temple_shadow_followup import foreground, loose_floor, timed_gate


def native_door(program, banks, number, room, cell, kind, scenario):
    sim, level = setup(program, banks, number, 12, 12)
    turn(sim, level, alternate=False)
    row, col = divmod(cell, 10)
    stairs = scenario == 'stairs'
    place_kid(sim, room, row, 207 + 51 * col + (24 if stairs else 27), 0)
    sim.put(KID, 4, kind)
    tile = level + (room - 1) * 60 + cell * 2
    phase = foreground(level, room, cell)
    expect(dict(tile=sim.word(tile)), tile=17 if stairs else 26)
    if stairs:
        sim.cpu.mem_write(phase, struct.pack('>H', (sim.word(phase) & 0xff00) | 79))
    elif scenario == 'impact':
        # Pose 106 in the original fall loop after the first SEQS 12 update.
        # Supply the same contact speed and height as the Windows fixture.
        for field, value in ((3, 86 + 120 * row), (5, 106), (6, col), (8, 4), (9, 0),
                             (10, 63), (18, 4), (19, 12), (20, 7)):
            sim.put(KID, field, value)
    for frame in range(100, 105 if scenario == 'standing' else 101):
        sim.advance(frame, keys=('up',) if stairs else ())
    return dict(read_actor(sim, level), tile=sim.word(tile), foreground=sim.word(phase),
                fall_speed=sim.word(sim.A5 + KID + 20))


def windows_setup(harness, number, room, cell, kind, anchor=27, life=12, capacity=12):
    harness.number = number
    row, col = divmod(cell, 10)
    scene = harness.scene
    scene.jump_to_room(room - 1, row, 51 * col + anchor, 1, redraw=False)
    scene.sequence_state.actor_type = kind
    scene.combat.player.life, scene.combat.player.max_life = life, capacity
    return scene, row, col


def windows_door(number, room, cell, kind, scenario):
    from pop2.terrain import floor_y
    from tools.audit_temple_routes import Harness, press

    harness = Harness(number, peaceful=False)
    try:
        stairs = scenario == 'stairs'
        scene, row, col = windows_setup(harness, number, room, cell, kind, 24 if stairs else 27)
        terrain = scene.level_map
        state = scene.sequence_state
        tile = terrain.tile(room - 1, col, row)
        expect(dict(tile=tile.kind), tile=17 if stairs else 26)
        if stairs:
            scene.game.caverns.plates.foreground[(room - 1, cell)] = (tile.foreground & 0xff00) | 79
            press(harness, 'up', True)
            harness.tick()
            press(harness, 'up', False)
        elif scenario == 'standing':
            harness.tick(5)
        else:
            state.select(12)
            state.selected_sequence_id, state.cursor = 7, 4
            scene.action = state.action = 106
            state.animation_state, state.current_y = 4, -20
            state.horizontal_velocity, state.vertical_velocity = 0, 63
            scene.terrain_motion.falling = True
            harness.tick()
        tile = terrain.tile(room - 1, col, row)
        player = scene.combat.player
        return dict(room=scene.room_id + 1, row=scene.terrain_motion.row, x=scene.player_x,
                    y=floor_y(scene.terrain_motion.row) + state.current_y, actor=state.actor_type,
                    pose=scene.action, life=player.life, capacity=player.max_life,
                    sequence=state.source_sequence_id, method=scene.death.method,
                    tile=tile.kind, foreground=tile.foreground, fall_speed=state.vertical_velocity)
    finally:
        harness.close()


def door_cases(program, banks):
    rows = []
    for number, (_, stairs, trapdoor) in TEMPLE.items():
        for scenario, (room, cell) in (('stairs', stairs), ('standing', trapdoor), ('impact', trapdoor)):
            for kind in (0, 1):
                native = native_door(program, banks, number, room, cell, kind, scenario)
                windows = windows_door(number, room, cell, kind, scenario)
                for trace in (native, windows):
                    expect(trace, room=room, actor=kind, capacity=12)
                    if scenario == 'stairs':
                        expect(trace, tile=17, foreground=79, sequence=28 if kind else 70)
                    elif scenario == 'standing':
                        expect(trace, tile=26 if kind else 0, foreground=0 if kind else 129,
                               life=12)
                        if kind:
                            expect(trace, pose=15)
                    else:
                        expect(trace, tile=0, foreground=129, life=12 if kind else 0,
                               fall_speed=31 if number in (10, 12) else 0)
                if scenario == 'impact':
                    if kind or number in (11, 13):
                        common = ('room', 'row', 'x', 'y', 'pose', 'sequence')
                        expect(windows, **{key: native[key] for key in common})
                    else:
                        expect(native, pose=106, sequence=7)
                        expect(windows, pose=185, sequence=22)
                rows.append(dict(level=number, room=room, cell=cell, actor=kind, scenario=scenario,
                                 native=native, windows=windows))
    return rows


def windows_timed_gate(kind):
    from tools.audit_temple_routes import Harness, press

    harness = Harness(11, peaceful=False)
    try:
        scene, row, col = windows_setup(harness, 11, 12, 4, kind)
        trace = []
        for frame in range(151):
            if frame in (4, 13):
                press(harness, 'R', frame == 4)
            harness.tick()
            trace.append((scene.level_map.tile(11, col, row).foreground,
                          scene.level_map.tile(5, 9, 1).foreground))
        return trace
    finally:
        harness.close()


def timed_gate_cases(program, banks):
    native = [timed_gate(program, banks, kind) for kind in (0, 1)]
    windows = [windows_timed_gate(kind) for kind in (0, 1)]
    if native[0] != native[1] or windows[0] != windows[1]:
        raise AssertionError('The actor type changes a timed plate trajectory')
    if windows[0][:3] != native[0][:3] or windows[0][-1] != native[0][-1]:
        raise AssertionError('The Windows gate did not start or end like the native gate')
    differences = [i for i, (a, b) in enumerate(zip(native[0], windows[0])) if a != b]
    if not differences:
        raise AssertionError('Expected to observe the existing frame difference')
    return dict(native=native[0], windows=windows[0], differences=differences)


def windows_loose_floor(kind):
    from tools.audit_temple_routes import Harness

    harness = Harness(10, peaceful=False)
    try:
        scene, row, col = windows_setup(harness, 10, 12, 21, kind)
        trace = {}
        for frame in range(100, 202):
            harness.tick()
            if frame in (100, 112, 121, 122, 200):
                trace[frame] = dict(room=scene.room_id + 1, life=scene.combat.player.life,
                                    slab=scene.level_map.tile(11, col, row).kind,
                                    door=scene.level_map.tile(18, 5, 1).foreground & 255)
        expect(trace[100], room=12, life=12, slab=11, door=0)
        expect(trace[200], room=19, life=12 if kind else 0, slab=0, door=79)
        return trace
    finally:
        harness.close()


def loose_floor_cases(program, banks):
    native = [loose_floor(program, banks, kind) for kind in (0, 1)]
    windows = [windows_loose_floor(kind) for kind in (0, 1)]
    if native[0] != windows[0]:
        raise AssertionError('The human loose-floor control differs at a sampled update')
    return dict(native=native, windows=windows)


def windows_potion(fixture):
    from tools.audit_temple_routes import Harness, press

    number, room, cell, actor = (fixture[key] for key in ('level', 'room', 'cell', 'actor'))
    harness = Harness(number, peaceful=False)
    try:
        scene, row, col = windows_setup(harness, number, room, cell, actor, life=2, capacity=4)
        potions = scene.game.caverns.potions
        trace = {}
        press(harness, 'shift', True)
        for frame in range(100, 150):
            harness.tick()
            if frame in fixture['trace']:
                player = scene.combat.player
                trace[frame] = dict(tile=scene.level_map.tile(room - 1, col, row).kind,
                                    life=player.life, capacity=player.max_life,
                                    holding=potions.held_kind, floating=potions.float_timer,
                                    jinnee=scene.game.caverns.jinnee is not None,
                                    sequence=scene.sequence_state.source_sequence_id)
        press(harness, 'shift', False)
        return trace
    finally:
        harness.close()


def compare_potions(program, banks):
    rows = []
    for fixture in potion_cases(program, banks):
        kind, actor = fixture['kind'], fixture['actor']
        native = fixture['trace']
        windows = windows_potion(fixture)
        expect(windows[103], holding=kind, tile=1)
        expect(windows[149], tile=native[149]['tile'], life=native[149]['state']['life'],
               capacity=native[149]['state']['capacity'], holding=0, jinnee=kind == 6 and not actor)
        if bool(windows[149]['floating']) != bool(native[149]['floating']):
            raise AssertionError('The slow-fall effect differs')
        rows.append(dict(fixture, windows=windows))
    return rows


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    with TemporaryDirectory(prefix='pop2-shadow-mechanisms-') as user_data:
        with patch.dict(os.environ, POP2_USER_DATA=user_data, POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy'):
            return dict(doors=door_cases(program, banks), timed_gate=timed_gate_cases(program, banks),
                        loose_floor=loose_floor_cases(program, banks),
                        potions=compare_potions(program, banks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
