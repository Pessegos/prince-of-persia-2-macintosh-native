"""Compare Temple turn, room-cut, checkpoint and retry behavior with Windows."""

import argparse
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from tools.probe_crossing_frame import KID
from tools.probe_final_shadow_fall import (
    advance_chessboard_fall, sample, save_chessboard_checkpoint, setup as setup_chessboard,
)
from tools.probe_temple_player_shadow import TEMPLE, cross, expect, setup, turn
from tools.probe_temple_shadow_body_loss import windows_chessboard_approach
from tools.probe_temple_shadow_followup import ROUND_TRIPS, checkpoint_matrix, round_trip
from tools.probe_temple_shadow_mechanisms import windows_setup


def windows_state(scene):
    player, state = scene.combat.player, scene.sequence_state
    point = scene.checkpoint
    return dict(room=scene.room_id + 1, row=scene.terrain_motion.row, x=scene.player_x,
                actor=state.actor_type, pose=scene.action, life=player.life, capacity=player.max_life,
                checkpoint=point.checkpoint.slot if point else None,
                checkpoint_capacity=point.max_life if point else None)


def windows_turns(number):
    from tools.audit_temple_routes import Harness, settle

    harness = Harness(number, peaceful=False)
    try:
        harness.number = number
        scene = harness.scene
        if not settle(harness, 300):
            raise AssertionError('The Windows level entrance did not settle')
        scene.combat.player.life = scene.combat.player.max_life = 12
        start = windows_state(scene)
        opposite = -1 if scene.sequence_state.facing else 1
        changes = 0
        for frame in range(65):
            facing = scene.sequence_state.facing
            axis = opposite * (-1) ** ((frame + 3) // 6) if 2 <= frame <= 44 else 0
            scene.held_directions[:] = [axis] if axis else []
            harness.tick()
            changes += facing != scene.sequence_state.facing
        end = windows_state(scene)
        expect(start, room=TEMPLE[number][0][0], actor=0, life=12, capacity=12)
        expect(end, room=start['room'], actor=0, pose=15, life=12, capacity=12)
        if changes != 8:
            raise AssertionError(('Wrong number of standing turns', changes))
        return dict(start=start, end=end, facing_changes=changes)
    finally:
        harness.close()


def windows_crossing(number, start, facing, away, key, out_updates, back_updates):
    from tools.audit_temple_routes import Harness, press

    harness = Harness(number, peaceful=False)
    try:
        harness.number = number
        scene = harness.scene
        scene.jump_to_room(start['room'] - 1, start['row'], start['x'], facing, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 4
        scene.sequence_state.actor_type = 1
        press(harness, key, True)
        harness.tick(out_updates)
        press(harness, key, False)
        departed = windows_state(scene)
        back_key = 'L' if key == 'R' else 'R'
        press(harness, back_key, True)
        harness.tick(back_updates)
        press(harness, back_key, False)
        returned = windows_state(scene)
        expect(departed, room=away, actor=1, life=4, capacity=4)
        expect(returned, room=start['room'], actor=1, life=4, capacity=4)
        return dict(departed=departed, returned=returned)
    finally:
        harness.close()


def transformation_cases(program, banks):
    cases = {}
    for number in TEMPLE:
        sim, level = setup(program, banks, number, 12, 12)
        turns = turn(sim, level)
        begin = turns[99]
        facing = int(sim.word(sim.A5 + KID + 2) == 0)
        expect(begin, room=TEMPLE[number][0][0], actor=1, life=4, capacity=4)
        if number == 10:
            native_trip = cross(sim, level, True)
            depart, returned, merged = (native_trip[i] for i in (128, 157, 193))
            away, key, out_updates, back_updates = 11, 'R', 34, 43
        else:
            away, reverse, brake, merge = ROUND_TRIPS[number]
            native_trip = round_trip(program, banks, number, away, reverse, brake, merge)
            depart, returned, merged = (native_trip[i] for i in (reverse - 1, brake, merge))
            key, out_updates, back_updates = 'L', reverse - 100, brake - reverse + 1
        expect(merged, actor=0, life=4, capacity=4, sequence=231, body=None)
        cases[number] = dict(native_turns=turns, windows_turns=windows_turns(number),
                             native_crossing=dict(departed=depart, returned=returned, merged=merged),
                             windows_crossing=windows_crossing(number, begin, facing, away, key,
                                                               out_updates, back_updates))
    return cases


def saved_progress(scene, path):
    from pop2.save_game import capture, read_save, write_save

    document = capture(scene.game)
    write_save(path, document)
    restored, _controls = read_save(path, scene.resources)
    player = restored.combat.player
    checkpoint = restored.checkpoint
    return dict(version=document['version'], saved_capacity=document['resume']['max_life'],
                room=player.room + 1, actor=player.state.actor_type, life=player.life,
                capacity=player.max_life, checkpoint=checkpoint.checkpoint.slot if checkpoint else None)


def legacy_snapshot(scene, path):
    from pop2.save_game import SaveGameError, capture_snapshot, read_save, write_save

    document = capture_snapshot(scene.game)
    write_save(path, document)
    try:
        read_save(path, scene.resources)
    except SaveGameError as error:
        if 'Saved actor is out of range' in str(error):
            return dict(version=document['version'], error=str(error))
        raise
    raise AssertionError('The legacy decoder unexpectedly accepted type 1')


def windows_checkpoint(case, path):
    from tools.audit_temple_routes import Harness

    number, room, cell, kind = (case[key] for key in ('level', 'room', 'cell', 'actor'))
    harness = Harness(number, peaceful=False)
    try:
        scene, row, col = windows_setup(harness, number, room, cell, kind)
        scene.checkpoint = None  # Start the admission case with a fresh point.
        harness.tick()
        point = scene.checkpoint.checkpoint
        expect(dict(room=point.room + 1, cell=point.tile), room=room, cell=row * 10 + col)
        admitted = windows_state(scene)
        saved = saved_progress(scene, path)
        expect(saved, version=2, room=room, actor=0, life=12, capacity=12, checkpoint=point.slot)
        return dict(admitted=admitted, save=saved)
    finally:
        harness.close()


def compare_checkpoints(program, banks, path):
    comparisons = []
    for native in checkpoint_matrix(program, banks):
        windows = windows_checkpoint(native, path)
        expected_slot = native['saved_slot']
        if native['actor']:
            expected_slot = next(case['native']['saved_slot'] for case in comparisons
                                 if case['native']['level'] == native['level']
                                 and case['native']['room'] == native['room'])
        expect(windows['admitted'], actor=native['actor'], checkpoint=expected_slot)
        comparisons.append(dict(native=native, windows=windows))
    return comparisons


def native_retry(directory, with_checkpoint, x):
    sim = setup_chessboard(directory, 207 + x)
    sim.write_word(-0x4f98, 12)
    sim.write_long(-0x18fc, 1)
    trace = {}
    body_death = None
    for frame in range(150):
        advance_chessboard_fall(sim, frame)
        if frame == 0 and with_checkpoint:
            save_chessboard_checkpoint(sim)
        if bool(sim.long(sim.A5 - 0x5018)) != with_checkpoint:
            raise AssertionError('The original checkpoint condition changed during the fall')
        state = sample(sim)
        if body_death is None and (state['actor'], state['life'], state['room']) == (0, 0, 4):
            body_death = dict(frame=frame, **state)
        if frame in (0, 47, 100, 149):
            trace[frame] = state
    expect(trace[47], actor=1, life=4, capacity=4)
    expect(trace[100], room=5, actor=1, life=4)
    expect(body_death, x=241 if with_checkpoint else 277, pose=185, life=0, capacity=4, method=3)
    expect(trace[149], room=11 if with_checkpoint else 4, actor=0, life=0, capacity=4, method=3)
    sim.call(2, 0x1922)
    sim.call(2, 0x5cf4)
    retry = sample(sim)
    room = 4 if with_checkpoint else 1
    expect(retry, room=room, view_request=room, actor=0, life=12, capacity=12)
    return dict(trace=trace, body_death=body_death, retry=retry)


def windows_retry(with_checkpoint, x, path):
    from tools.audit_temple_routes import Harness, press

    harness = Harness(14, peaceful=False)
    try:
        harness.number = 14
        scene = harness.scene
        scene.jump_to_room(3, row=1, x=x, facing=1, redraw=False)
        player = scene.combat.player
        player.life = player.max_life = 12
        if with_checkpoint:
            scene.capture_rebirth_checkpoint(scene.checkpoints[0])
        windows_chessboard_approach(harness)
        shadow = windows_state(scene)
        expected_life = 12 if with_checkpoint else 4
        slot = 2 if with_checkpoint else None
        expect(shadow, room=5, actor=1, life=4, capacity=4, checkpoint=slot)
        saved = saved_progress(scene, path)
        saved_room = 4 if with_checkpoint else 1
        expect(saved, version=2, room=saved_room, actor=0, life=expected_life,
               capacity=expected_life, saved_capacity=expected_life, checkpoint=slot)
        legacy = legacy_snapshot(scene, path)

        press(harness, 'R', True)
        for _ in range(90):
            harness.tick()
            if not player.alive:
                break
        press(harness, 'R', False)
        died = windows_state(scene)
        expect(died, room=4, actor=0, life=0, capacity=4, checkpoint=slot)
        for _ in range(90):
            if scene.death.can_restart and (not with_checkpoint or scene.room_id == 10):
                break
            harness.tick()
        if not scene.death.can_restart:
            raise AssertionError('The Windows retry prompt did not admit input')
        before_retry = windows_state(scene)
        expect(before_retry, room=11 if with_checkpoint else 4, life=0, checkpoint=slot)
        event = SimpleNamespace(keysym='space', state=0, char=' ')
        scene.dev_key_press(event)
        scene.dev_key_release(event)
        retry = windows_state(scene)
        expect(retry, room=saved_room, actor=0, life=expected_life, capacity=expected_life,
               checkpoint=slot)
        return dict(shadow=shadow, save=saved, legacy=legacy, death=died,
                    before_retry=before_retry, retry=retry)
    finally:
        harness.close()


def windows_checkpoint_during_transformation():
    from tools.audit_temple_routes import Harness

    harness = Harness(14, peaceful=False)
    try:
        harness.number = 14
        scene = harness.scene
        scene.jump_to_room(3, row=1, x=226, facing=1, redraw=False)
        player = scene.combat.player
        player.life = player.max_life = 12
        original_capture = scene.capture_rebirth_checkpoint
        trace = []

        def capture(point):
            trace.append(dict(update=harness.ticks, slot=point.slot,
                              actor=scene.sequence_state.actor_type, capacity=player.max_life))
            return original_capture(point)

        with patch.object(scene, 'capture_rebirth_checkpoint', side_effect=capture):
            windows_chessboard_approach(harness)
        admitted, = trace
        expect(admitted, update=43, slot=2, actor=1, capacity=7)
        end = windows_state(scene)
        expect(end, room=5, actor=1, life=4, checkpoint=2, checkpoint_capacity=7)
        return dict(capture=admitted, reached_chessboard=end)
    finally:
        harness.close()


def native_checkpoint_during_transformation(directory):
    sim = setup_chessboard(directory, 433)
    sim.write_long(-0x18fc, 1)
    for frame in range(48):
        advance_chessboard_fall(sim, frame)
        if sim.long(sim.A5 - 0x5018):
            raise AssertionError('The original admitted a checkpoint during this transformation')
    end = sample(sim)
    expect(end, room=4, actor=1, life=4, capacity=4)
    return dict(capture=None, settled=end)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    with TemporaryDirectory(prefix='pop2-shadow-rebirth-') as user_data:
        path = Path(user_data) / 'probe.json'
        with patch.dict(os.environ, POP2_USER_DATA=user_data, POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy'):
            return dict(transform=transformation_cases(program, banks),
                        checkpoints=compare_checkpoints(program, banks, path),
                        checkpoint_during_transform=dict(native=native_checkpoint_during_transformation(directory),
                                                            windows=windows_checkpoint_during_transformation()),
                        retry={label: dict(native=native_retry(directory, keep, x),
                                           windows=windows_retry(keep, x, path))
                               for label, keep, x in (('checkpoint', True, 226), ('entry', False, 287))})


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
