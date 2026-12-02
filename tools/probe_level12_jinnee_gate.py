"""Replay the level-12 Jinnee flask, gate cycle and voluntary Shadow return."""

import argparse
import json
from pathlib import Path

from tools.probe_crossing_frame import Snapshot, opponents, place_kid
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


def native_manual_gate(program, banks):
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    sim, level = replay.sim, replay.level
    gate = foreground(level, 18, 19)
    barrier = foreground(level, 23, 28)
    plate = foreground(level, 23, 29)
    flask = level + 22 * 60 + 24 * 2
    place_kid(sim, 23, 2, 438, 0)
    turn(sim, level)
    replay.advance('s', 50)
    start = replay.mark()
    expect(start, room=23, row=2, x=239, actor=1, life=4, opponents=0)
    if (sim.word(flask), replay.word(-0x346e)) != (1, 6):
        raise AssertionError('Expected the consumed flask without its effect')

    split = Snapshot(sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    replay.advance('d', 15)
    expect(replay.mark(), room=23, x=208, actor=0, life=4, body=None)
    replay.advance('r', 45)
    blocked = replay.mark()
    expect(blocked, room=23, x=462, actor=0, life=4, sequence=34)
    if (sim.word(gate), sim.word(barrier), sim.word(plate)) != (0, 0, 169):
        raise AssertionError('Human pressed the plate beyond the shut gate')

    split.restore(sim)
    replay.frame, replay.views = split_frame, split_views
    replay.advance('r', 24)
    if (sim.word(gate), sim.word(barrier), sim.word(plate)) != (0, 0, 169):
        raise AssertionError('Expected the plate to be untouched before the Shadow reaches it')
    replay.advance('r')
    pressed = replay.mark()
    expect(pressed, frame=174, room=23, x=496, actor=1, life=4, opponents=0)
    if (sim.word(gate), sim.word(barrier), sim.word(plate)) != (0, 0, 8361):
        raise AssertionError('The Shadow failed to press the plate beyond the gate')
    replay.advance('r', 2)
    across = replay.mark()
    expect(across, room=25, x=11, actor=1, life=4, body={'x': -289, 'pose': 185})
    if (sim.word(gate), sim.word(barrier)) != (8, 0):
        raise AssertionError('The wrong gate moved after the Shadow pressed the plate')

    replay.advance('l', 40)
    expect(replay.mark(), room=23, x=250, actor=1, life=4)
    replay.advance('d', 35)
    reunited = replay.mark()
    expect(reunited, frame=251, room=23, x=208, actor=0, life=4, body=None, opponents=0)
    if (sim.word(gate), sim.word(barrier), sim.word(flask)) != (206, 0, 1):
        raise AssertionError('Return gate should still be partly open after reunion')
    return dict(blocked=blocked, pressed=pressed, across=across, reunited=reunited,
                gate_after_reunion=206)


def native_closed_return(program, banks):
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    sim, level = replay.sim, replay.level
    gate = foreground(level, 18, 19)
    plate = foreground(level, 23, 29)
    flask = level + 22 * 60 + 24 * 2
    place_kid(sim, 18, 1, 653, 0)
    turn(sim, level)
    start = replay.mark()
    expect(start, room=18, row=1, x=471, actor=1, life=4, body={'x': 461, 'pose': 185})

    def move(*inputs):
        for keys, frames in inputs:
            for _ in range(frames):
                replay.advance(keys)
                if sim.word(gate) or sim.word(plate) != 169:
                    raise AssertionError('The return gate moved or its opening plate was pressed')
        return replay.mark()

    approach = move(('r', 79), ('', 12))
    expect(approach, room=23, row=2, x=207, actor=1, life=4)
    drank = move(('s', 50))
    expect(drank, room=23, x=226, actor=1, life=4, opponents=0)
    if (sim.word(flask), replay.word(-0x346e)) != (1, 6):
        raise AssertionError('Expected the consumed flask without its effect')
    wall = move(('l', 75), ('', 12))
    expect(wall, room=24, row=2, x=29, actor=1, life=4)
    climb = move(('u', 36), ('', 16))
    expect(climb, room=24, row=1, x=-6, actor=1, life=4)
    crossed = move(('ls', 12), ('', 1))
    expect(crossed, room=18, row=1, x=466, actor=1, life=4)
    reunited = move(('d', 35))
    expect(reunited, frame=427, room=18, row=1, x=448, actor=0, life=4, body=None, opponents=0)
    return dict(start=start, drank=drank, wall=wall, climb=climb, crossed=crossed,
                reunited=reunited, gate_phase=0, views=replay.views)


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


def windows_manual_gate(kind):
    from tools.audit_temple_routes import Harness, press, settle

    harness = Harness(12, draw=False, peaceful=False)
    try:
        harness.number = 12
        settle(harness, 300)
        scene = harness.scene
        scene.jump_to_room(22, 2, 239, 1, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 4
        scene.sequence_state.actor_type = kind
        press(harness, 'R', True)
        gate, first_press, first_move = 0, None, None
        for update in range(60):
            harness.tick()
            gate = scene.level_map.tile(17, 9, 1).foreground
            barrier = scene.level_map.tile(22, 8, 2).foreground
            plate = scene.level_map.tile(22, 9, 2).foreground
            if barrier:
                raise AssertionError('Local gate opened during the Windows comparison')
            if plate & 0x2000 and first_press is None:
                first_press = update
            if gate and first_move is None:
                first_move = update
        finish = harness.player()
        finish['room'] += 1
        expect(finish, room=25 if kind else 23, life=4)
        if kind != int(first_press is not None) or kind != int(first_move is not None):
            raise AssertionError('Unexpected Windows admission to the eastern plate')
        return dict(first_press=first_press, first_move=first_move, gate_at_end=gate, final=finish)
    finally:
        harness.close()


def run(source, compare_windows):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead', 'Jinnee')}
    human, native_human = native_trial(program, banks, False)
    shadow, native_shadow = native_trial(program, banks, True)
    report = dict(native_human=human, native_shadow=shadow, observed_updates=FRAMES,
                  native_manual=native_manual_gate(program, banks),
                  native_closed_return=native_closed_return(program, banks))
    if compare_windows:
        windows_human = windows_trial(False)
        windows_shadow = windows_trial(True)
        windows = describe(windows_human)
        aligned_port = windows_human[windows['released']:]
        aligned_native = native_human[human['released']:][:len(aligned_port)]
        if aligned_port != aligned_native or windows_shadow != native_shadow:
            raise AssertionError('Windows and native plate, gate or Jinnee state diverged')
        report['windows'] = dict(human=windows, aligned_updates=len(aligned_port),
                                 supplied_shadow_updates=FRAMES,
                                 manual_human=windows_manual_gate(0), manual_shadow=windows_manual_gate(1))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    parser.add_argument('--compare-windows', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.compare_windows), indent=2))
