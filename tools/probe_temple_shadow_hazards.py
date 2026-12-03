"""Compare Temple Shadow encounters and trap contact across the two engines."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch

from tools.probe_crossing_frame import KID, place_kid
from tools.probe_temple_player_shadow import TEMPLE, cross, expect, interact, setup, turn
from tools.probe_temple_shadow_continuous import InputReplay, weapon_controls
from tools.probe_temple_shadow_followup import armed_birdhead, flaming_sword, foreground
from tools.probe_temple_shadow_mechanisms import windows_setup


@contextmanager
def hidden_scene(number):
    from tools.audit_temple_routes import Harness

    harness = Harness(number, peaceful=False)
    try:
        harness.number = number
        yield harness
    finally:
        harness.close()


def windows_state(harness):
    scene = harness.scene
    player = harness.player()
    pose = player.pop('action')
    return dict(player, room=player['room'] + 1, pose=pose, actor=scene.sequence_state.actor_type,
                method=scene.death.method, capacity=scene.combat.player.max_life)


def windows_birdhead(kind, supplied_before_generation):
    from tools.audit_temple_routes import press, settle

    with hidden_scene(10) as harness:
        scene = harness.scene
        if not settle(harness, 300):
            raise AssertionError('The level-10 entry did not settle')
        scene.combat.player.life = scene.combat.player.max_life = 12
        press(harness, 'R', True)
        if supplied_before_generation:
            scene.sequence_state.actor_type = kind
            harness.tick(58)
            result = windows_state(harness)
            expect(result, room=11, actor=kind)
            birds = sum(guard.state.actor_type == 2 for guard in scene.combat.guards)
            if birds != int(kind == 0):
                raise AssertionError(('Wrong number of generated Birdheads', birds))
            return dict(player=result, birdheads=birds)

        for _ in range(110):
            harness.tick()
            if scene.combat.guards and scene.combat.guards[0].state.action == 153:
                break
        guard, = scene.combat.guards
        before = windows_state(harness)
        expect(before, room=11, actor=0, life=12)
        if (guard.state.actor_type, guard.state.action, guard.sword_drawn) != (2, 153, True):
            raise AssertionError('Expected an armed Birdhead one update before contact')
        scene.sequence_state.actor_type = kind
        harness.tick()
        after = windows_state(harness)
        expect(after, room=11, actor=kind, life=12 if kind else 11)
        if guard.state.action != 154:
            raise AssertionError('The Birdhead did not take its contact step')
        return dict(before=before, after=after, birdhead_x=guard.state.target_x,
                    contact_pose=guard.state.action)


def birdheads(program, banks):
    result = []
    for kind in (0, 1):
        sim, level = setup(program, banks, 10, 12, 12)
        turn(sim, level, alternate=bool(kind))
        arrival = cross(sim, level, bool(kind))[134]
        result.append(dict(actor=kind, native_generation=arrival,
                           windows_generation=windows_birdhead(kind, True),
                           native_contact=armed_birdhead(program, banks, kind),
                           windows_contact=windows_birdhead(kind, False)))
    return result


def windows_resting_sword(kind):
    from tools.audit_temple_routes import settle

    with hidden_scene(12) as harness:
        if not settle(harness, 300):
            raise AssertionError('The level-12 entry did not settle')
        scene, _, _ = windows_setup(harness, 12, 7, 5, kind, anchor=30)
        sword, = scene.combat.guards
        trace = {}
        for frame in range(39):
            harness.tick()
            if frame in (0, 1, 24, 38):
                trace[frame] = dict(pose=sword.state.action, life=sword.life,
                                    kid_life=scene.combat.player.life)
        if kind:
            for state in trace.values():
                expect(state, pose=213, life=0, kid_life=12)
        else:
            expect(trace[0], pose=215, life=6, kid_life=12)
            expect(trace[38], life=6, kid_life=10)
        return trace


def blade(program, banks, kind):
    replay = InputReplay.from_level(program, banks, 13, 4, 4)
    sim, level = replay.sim, replay.level
    place_kid(sim, 20, 1, 630, 0)
    replay.advance(count=65)
    place_kid(sim, 20, 1, 441, 0)
    sim.put(KID, 4, kind)
    for cell in (13, 14):
        address = foreground(level, 20, cell)
        sim.cpu.mem_write(address, struct.pack('>H', (sim.word(address) & ~31) | 2))
    replay.advance()
    native = replay.mark()
    with hidden_scene(13) as harness:
        scene, _, _ = windows_setup(harness, 13, 20, 14, kind, anchor=30, life=4, capacity=4)
        for cell in (13, 14):
            scene.game.caverns.scythes.foreground[(19, cell)] = 2
        harness.tick()
        windows = windows_state(harness)
    for result in (native, windows):
        expect(result, room=20, row=1, x=234, actor=kind, life=4 if kind else 0,
               pose=15 if kind else 267, method=0 if kind else 5)
    return dict(native=native, windows=windows)


def spikes(program, banks, kind):
    from tools.audit_temple_routes import press

    replay = InputReplay.from_level(program, banks, 10, 4, 4)
    sim, level = replay.sim, replay.level
    place_kid(sim, 13, 2, 630, -1)
    replay.advance(count=65)
    sim.put(KID, 4, kind)
    phase = foreground(level, 13, 26)
    sim.cpu.mem_write(phase, bytes(2))
    replay.advance('l', 5)
    native = dict(replay.mark(), phase=sim.word(phase))
    with hidden_scene(10) as harness:
        scene = harness.scene
        scene.jump_to_room(12, 2, 423, 0, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 4
        scene.sequence_state.actor_type = kind
        scene.game.caverns.spikes.foreground[(12, 26)] = 0
        press(harness, 'L', True)
        harness.tick(5)
        press(harness, 'L', False)
        windows = dict(windows_state(harness), phase=scene.level_map.tile(12, 6, 2).foreground)
    for result in (native, windows):
        expect(result, room=13, row=2, actor=kind, life=4 if kind else 0, method=0 if kind else 4)
    expect(native, phase=1 if kind else 240)
    expect(windows, phase=2 if kind else 240)
    return dict(native=native, windows=windows)


def altar(program, banks, kind):
    native = interact(program, banks, 13, kind, 'altar')
    with hidden_scene(13) as harness:
        scene, _, _ = windows_setup(harness, 13, 4, 12, kind, anchor=26)
        harness.tick()
        windows = dict(windows_state(harness), foreground=scene.game.caverns.flame)
    for result in (native, windows):
        expect(result, room=4, x=128, actor=kind, life=0, sequence=230, method=16, foreground=0x85)
    return dict(native=native, windows=windows)


def ordinary_swords(program, banks):
    from tools.audit_temple_routes import press, settle

    results = {}
    for number in TEMPLE:
        replay = InputReplay.from_level(program, banks, number, 12, 12)
        turn(replay.sim, replay.level)
        native = weapon_controls(replay)
        with hidden_scene(number) as harness:
            scene = harness.scene
            if not settle(harness, 300):
                raise AssertionError('The Temple entry did not settle before the draw')
            scene.sequence_state.actor_type = 1
            scene.combat.player.life = scene.combat.player.max_life = 4
            press(harness, 'ctrl', True)
            harness.tick(12)
            press(harness, 'ctrl', False)
            drawn = dict(windows_state(harness), armed=scene.sword_drawn)
            expect(drawn, actor=1, sequence=55, armed=True, life=4)
            press(harness, 'down', True)
            harness.tick(40)
            press(harness, 'down', False)
            sheathed = dict(windows_state(harness), armed=scene.sword_drawn)
            expect(sheathed, actor=1, armed=False, life=4)
        results[number] = dict(native=native, windows=dict(drawn=drawn, sheathed=sheathed))
    return results


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead', 'FlameSword')}
    with TemporaryDirectory(prefix='pop2-shadow-hazards-') as user_data:
        with patch.dict(os.environ, POP2_USER_DATA=user_data, POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy'):
            return dict(birdheads=birdheads(program, banks), ordinary_sword=ordinary_swords(program, banks),
                        resting_sword=[dict(native=flaming_sword(program, banks, kind),
                                            windows=windows_resting_sword(kind)) for kind in (0, 1)],
                        blade=[blade(program, banks, kind) for kind in (0, 1)],
                        spikes=[spikes(program, banks, kind) for kind in (0, 1)],
                        altar=[altar(program, banks, kind) for kind in (0, 1)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
