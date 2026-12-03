"""Trace the abandoned body holding level 13's timed gate several rooms away."""

import argparse
import json
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE

from tools.probe_crossing_frame import Snapshot
from tools.probe_level11_shadow_route import play, settle
from tools.probe_level13_shadow_bridge import start_body_plate
from tools.probe_temple_player_shadow import expect
from tools.probe_temple_shadow_body_physics import body_slot, native_state
from tools.probe_temple_shadow_followup import foreground


def pressure(replay):
    return dict(plate=replay.sim.word(foreground(replay.level, 10, 10)),
                gate=replay.sim.word(foreground(replay.level, 19, 11)))


def held(replay, frame, room, x, body_x, row=1):
    state = dict(replay.mark(), **pressure(replay))
    expect(state, frame=frame, room=room, view=room, row=row, x=x, actor=1, life=4, capacity=4,
           body={'x': body_x, 'pose': 185}, gate=237, plate=8299)
    return state


def west(replay):
    start = held(replay, 172, 10, 31, 21)
    replay.advance('l', 14)
    settle(replay)
    near = held(replay, 196, 11, 402, 531)
    for keys, frames in (('l', 17), ('lu', 3), ('l', 14), ('', 1)):
        replay.advance(keys, frames)
    held(replay, 231, 11, 29, 531)
    for _ in range(51):
        state = replay.mark()
        if state['row'] == 0 and state['pose'] == 15:
            break
        replay.advance('us' if state['row'] else '')
    held(replay, 264, 11, 10, 531, row=0)
    for keys, frames in (('l', 9), ('lus', 3), ('ls', 14), ('s', 2), ('us', 37)):
        replay.advance(keys, frames)
    settle(replay)
    through_gate = held(replay, 340, 19, 94, 1041)
    replay.advance(count=150)
    held(replay, 490, 19, 94, 1041)
    play(replay, 'runL5')
    held(replay, 506, 19, 14, 1041)
    replay.advance(count=150)

    far = []
    for run, frame, room, x, body_x in ((5, 811, 32, 444, 1551), (43, 1004, 2, 453, 2061),
                                         (43, 1197, 28, 462, 2571)):
        replay.advance('l', run)
        replay.advance(count=150)
        far.append(held(replay, frame, room, x, body_x))
    return dict(start=start, near=near, through_gate=through_gate, far=far)


def release_control(replay, shifted):
    sim, level = replay.sim, replay.level
    index, slot = body_slot(sim, level, 28)
    if shifted:
        native_x = replay.word(slot + 4) - 3
        sim.put(slot, 2, native_x)
        record_x = level + 0x20e8 + 28 * 0xc0 + index * 38 + 2
        sim.cpu.mem_write(record_x, struct.pack('>h', native_x))

    presses = []

    def trace(_cpu, _address, _size, _user):
        if (replay.word(-0x504e), replay.word(-0x504c)) == (0, 185):
            presses.append(replay.word(-0x5052) - 207)

    hook = sim.cpu.hook_add(UC_HOOK_CODE, trace, begin=0x5139e, end=0x5139e)
    phases = {0: pressure(replay)}
    try:
        for update in range(1, 151):
            replay.advance()
            if update in (1, 16, 30, 60, 90, 120, 150):
                phases[update] = pressure(replay)
    finally:
        sim.cpu.hook_del(hook)
    end = replay.mark()
    expect(end, frame=1347, room=28, x=462, actor=1, life=4,
           body={'x': 2568 if shifted else 2571, 'pose': 185})
    expect(phases[150], plate=107 if shifted else 8299, gate=0 if shifted else 237)
    if presses != ([] if shifted else [2571] * 150):
        raise AssertionError(('Wrong number of native timed plate presses', len(presses)))
    return dict(end=end, phases=phases, body_presses=len(presses))


def lower_return(replay):
    for run, frame, room, x, body_x in ((11, 1217, 2, 42, 2061), (44, 1273, 32, 77, 1551),
                                         (41, 1325, 19, 68, 1041)):
        replay.advance('r', run)
        replay.advance(count=8)
        settle(replay)
        held(replay, frame, room, x, body_x)
    play(replay, 'hopR')
    held(replay, 1379, 25, 401, 1041, row=2)
    replay.advance(count=150)
    state = held(replay, 1529, 25, 401, 1041, row=2)
    body = native_state(replay.sim, replay.level)['body']
    expect(body, room=25, row=-11, x=1041, y=-1214, pose=185, life=4)
    if replay.views[-5:] != [19, 22, 27, 30, 25]:
        raise AssertionError('Expected four original downward cuts after room 19')
    return dict(state, projected_body=body, views=replay.views)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    replay = start_body_plate(program, banks, 56)
    excursion = west(replay)
    split = Snapshot(replay.sim)
    frame, views = replay.frame, replay.views.copy()
    results = {}
    for shifted in (False, True):
        results['shifted' if shifted else 'unmoved'] = release_control(replay, shifted)
        split.restore(replay.sim)
        replay.frame, replay.views = frame, views.copy()
    return dict(west=excursion, release_control=results, lower=lower_return(replay))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
