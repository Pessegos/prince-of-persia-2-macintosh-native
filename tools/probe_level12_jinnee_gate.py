"""Replay the level-12 Jinnee flask and timed return gate in both forms."""

import argparse
import json
from pathlib import Path

from tools.probe_crossing_frame import opponents, place_kid
from tools.probe_temple_player_shadow import expect, turn
from tools.probe_temple_shadow_continuous import InputReplay
from tools.probe_temple_shadow_followup import foreground, install_fixture_opponent_bank


FRAMES = 260
PRESS_DRINK, RELEASE_DRINK = 0, 50
PRESS_CROUCH, RELEASE_CROUCH = 50, 65


def describe(timeline):
    released = next(i for i, (_, _, present) in enumerate(timeline) if present)
    pressed = next(i for i, (_, plate, _) in enumerate(timeline) if plate & 0x2000)
    opened = next(i for i, (gate, _, _) in enumerate(timeline) if gate)
    full_open = next(i for i, (gate, _, _) in enumerate(timeline) if gate == 237)
    removed = next(i for i in range(released + 1, len(timeline)) if not timeline[i][2])
    closed = next(i for i in range(opened + 1, len(timeline)) if not timeline[i][0])
    return dict(released=released, pressed=pressed, opened=opened,
                full_open=full_open, removed=removed, closed=closed)


def native_trial(program, banks, shadow):
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    sim, level = replay.sim, replay.level
    install_fixture_opponent_bank(sim, 'Jinnee', banks['Jinnee'])
    place_kid(sim, 23, 2, 438, 0)
    turn(sim, level, alternate=shadow)
    gate = foreground(level, 18, 19)
    local_gate = foreground(level, 23, 28)
    plate = foreground(level, 23, 29)
    flask = level + 22 * 60 + 24 * 2
    start = replay.mark()
    expect(start, room=23, row=2, x=231, pose=15, opponents=0, actor=int(shadow))
    if (sim.word(gate), sim.word(local_gate), sim.word(plate), sim.word(flask)) != (0, 0, 169, 10):
        raise AssertionError('Expected the original closed gates, plate and flask')

    timeline = []
    for i in range(FRAMES):
        keys = 's' if i < RELEASE_DRINK else 'd' if i < RELEASE_CROUCH else ''
        replay.advance(keys)
        present = replay.mark()['opponents'] != 0
        if present and (not timeline or not timeline[-1][2]):
            (runner,) = opponents(sim, level, 23)
            expect(runner, actor=12)
        if sim.word(local_gate):
            raise AssertionError('The Jinnee gate in room 23 opened')
        timeline.append((sim.word(gate), sim.word(plate), present))

    final = replay.mark()
    expect(final, actor=0, room=23, opponents=0, body=None, life=4 if shadow else 12)
    if sim.word(flask) != 1:
        raise AssertionError('The flask was not consumed')
    if shadow:
        if timeline != [(0, 169, False)] * FRAMES or replay.word(-0x346e) != 6:
            raise AssertionError('The discarded flask affected the gate after reunion')
        summary = dict(opened=None, end=final, held_kind=6)
    else:
        summary = describe(timeline)
        expect(summary, released=16, pressed=62, opened=63, full_open=108, removed=80, closed=208)
    return summary, timeline


def windows_trial(shadow):
    from tools.audit_temple_routes import Harness, press, settle

    harness = Harness(12, draw=False)
    try:
        harness.number = 12
        settle(harness, 300)
        scene = harness.scene
        scene.jump_to_room(22, 2, 231, 1, redraw=False)
        harness.tick(20)
        scene.sequence_state.actor_type = int(shadow)
        timeline = []
        for i in range(FRAMES):
            if i in (PRESS_DRINK, RELEASE_DRINK):
                press(harness, 'shift', i == PRESS_DRINK)
            if i in (PRESS_CROUCH, RELEASE_CROUCH):
                press(harness, 'down', i == PRESS_CROUCH)
            harness.tick()
            gate = scene.level_map.tile(17, 9, 1).foreground
            plate = scene.level_map.tile(22, 9, 2).foreground
            timeline.append((gate, plate, scene.game.caverns.jinnee is not None))
        if scene.level_map.tile(22, 4, 2).kind != 1:
            raise AssertionError('The Windows flask was not consumed')
        return timeline
    finally:
        harness.close()


def run(source, compare_windows):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead', 'Jinnee')}
    human, native_human = native_trial(program, banks, False)
    shadow, native_shadow = native_trial(program, banks, True)
    report = dict(native_human=human, native_shadow=shadow, observed_updates=FRAMES)
    if compare_windows:
        windows_human = windows_trial(False)
        windows_shadow = windows_trial(True)
        windows = describe(windows_human)
        aligned_port = windows_human[windows['released']:]
        aligned_native = native_human[human['released']:][:len(aligned_port)]
        if aligned_port != aligned_native or windows_shadow != native_shadow:
            raise AssertionError('Windows and native plate, gate or Jinnee state diverged')
        report['windows'] = dict(human=windows, aligned_updates=len(aligned_port),
                                 supplied_shadow_updates=FRAMES)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    parser.add_argument('--compare-windows', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.compare_windows), indent=2))
