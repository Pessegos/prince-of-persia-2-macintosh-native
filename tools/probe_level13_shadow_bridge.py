"""Replay a mixed Shadow Man completion of native level 13."""

import argparse
import json
from pathlib import Path
import struct

from tools.probe_crossing_frame import KID, Snapshot, place_kid
from tools.probe_level11_route_bridge import live_birdheads
from tools.probe_level11_shadow_route import play, settle
from tools.probe_temple_player_shadow import expect, turn
from tools.probe_temple_shadow_continuous import InputReplay, level13_blade_approach, transform
from tools.probe_temple_shadow_followup import admit_altar_message, foreground


def reunion(replay):
    level13_blade_approach(replay)
    transform(replay)
    expect(replay.mark(), room=20, row=1, x=423, actor=1, life=4)
    for keys, frames in (('l', 20), ('lu', 3), ('l', 14)):
        replay.advance(keys, frames)
    crossed = replay.mark()
    expect(crossed, frame=398, room=9, row=1, x=427, actor=1, life=4)
    for keys, frames in (('r', 53), ('', 15), ('d', 35)):
        replay.advance(keys, frames)
    rejoined = replay.mark()
    expect(rejoined, frame=501, room=20, row=1, x=446, actor=0, life=4, body=None)
    return dict(crossed=crossed, rejoined=rejoined)


def middle_route(replay):
    replay.advance('ld', 100)
    crawled = settle(replay)
    expect(crawled, frame=609, room=20, row=1, x=145, actor=0, life=4, sequence=124)
    play(replay, 'hopcatchL', 'stepL')
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    replay.advance('l', 13)
    replay.advance(count=20)
    missed = replay.mark()
    expect(missed, room=16, row=1, life=0, method=3)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views

    replay.advance('lds', 12)
    hanging = replay.mark()
    expect(hanging, frame=685, room=9, row=2, x=325, pose=91, life=4, body=None, opponents=1)
    replay.advance('d', 15)
    landed = settle(replay)
    expect(landed, frame=728, room=16, row=1, x=338, life=3)
    room1 = play(replay, 'hopcatchR')
    expect(room1, frame=781, room=1, row=0, x=467, life=2)

    climb7 = play(replay, 'runL5', 'descendhangL', 'jump', 'crawlL', 'runL20',
                  'leapL5', 'climb', 'climb')
    expect(climb7, frame=1327, room=7, row=0, x=147, life=1)
    climb10 = play(replay, 'hopL', 'hopcatchL', 'leapcatchR5', 'climb', 'hopcatchR',
                   'climb', 'climb')
    expect(climb10, frame=1667, room=10, row=1, x=202, life=1)
    reach11 = play(replay, 'hopcatchL', 'tapL')
    expect(reach11, frame=1733, room=11, row=1, x=489, life=1)
    split11 = Snapshot(replay.sim)
    frame11, views11 = replay.frame, replay.views.copy()
    play(replay, 'leapL5', 'hopcatchL')
    gate = foreground(replay.level, 19, 11)
    if replay.sim.word(gate) != 175:
        raise AssertionError('Expected the timed gate to be closing before the leap')
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    below_shelf = play(replay, 'leapcatchL8')
    expect(below_shelf, frame=1877, room=19, row=2, x=161, life=1)
    if replay.sim.word(gate):
        raise AssertionError('Expected the timed gate to be closed by the end of the leap')
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views.copy()
    gate_climb = timed_gate_climb(replay, gate)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views
    reach19 = play(replay, 'stepL')
    expect(reach19, frame=1832, room=19, row=0, x=482, life=1)
    split11.restore(replay.sim)
    replay.frame, replay.views = frame11, views11
    fast = fast_gate_climb(replay, gate)
    return dict(crawled=crawled, missed=missed, hanging=hanging, landed=landed, room1=room1,
                climb7=climb7, climb10=climb10, reach11=reach11, reach19=reach19,
                below_shelf=below_shelf, gate_before_leap=175, gate_after_leap=0,
                gate_climb=gate_climb, fast_gate_climb=fast)


def timed_gate_climb(replay, gate):
    for keys, frames in (('l', 9), ('lus', 3), ('ls', 14), ('s', 3)):
        replay.advance(keys, frames)
    ledge = replay.mark()
    expect(ledge, frame=1848, room=19, row=2, x=121, pose=91, life=1)
    if replay.sim.word(gate) != 59:
        raise AssertionError('Expected the gate to be closing as the Prince catches the ledge')
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    replay.advance('us', 37)
    blocked = settle(replay)
    expect(blocked, room=19, row=2, x=123, pose=91, life=1)

    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views
    replay.sim.cpu.mem_write(gate, struct.pack('>h', 114))
    replay.advance('us', 37)
    climbed = settle(replay)
    expect(climbed, room=19, row=1, x=52, pose=15, life=1)
    return dict(ledge=ledge, blocked=blocked, climbed=climbed,
                original_phase=59, supplied_phase=114)


def fast_gate_climb(replay, gate):
    for keys, frames in (('l', 20), ('lu', 3), ('l', 14), ('', 1)):
        replay.advance(keys, frames)
    expect(replay.mark(), frame=1771, room=11, row=1, x=44, pose=15, life=1)
    for _ in range(51):
        kid = replay.mark()
        if kid['room'] == 11 and kid['row'] == 0 and kid['pose'] == 15:
            break
        replay.advance('us' if kid['row'] else '')
    upper = replay.mark()
    expect(upper, frame=1804, room=11, row=0, x=10, pose=15, life=1)
    if replay.sim.word(gate) != 195:
        raise AssertionError('Expected the timed gate to retain phase 195')
    for keys, frames in (('l', 9), ('lus', 3), ('ls', 14), ('s', 2)):
        replay.advance(keys, frames)
    caught = replay.mark()
    expect(caught, frame=1832, room=19, row=2, x=117, pose=80, life=1)
    if replay.sim.word(gate) != 119:
        raise AssertionError('Expected enough time left to climb before the gate shuts')
    replay.advance('us', 37)
    climbed = settle(replay)
    expect(climbed, frame=1883, room=19, row=1, x=52, actor=0, pose=15, life=1)
    if replay.sim.word(gate):
        raise AssertionError('The gate should be shut behind the Prince')
    return dict(upper=upper, caught=caught, phase_at_catch=119, climbed=climbed)


def birdhead_control(replay, kid, guards, tick):
    distance, _ = min(guards, key=lambda actor: abs(actor[0]))
    direction = 'l' if distance < 0 else 'r'
    if not replay.word(KID + 26):
        return 'a' if kid['pose'] in (15, 207) else ''
    if any(152 <= pose <= 153 and abs(dx) < 90 for dx, pose in guards):
        return 'u'
    if (distance < 0) != (replay.word(KID + 2) == -1):
        return direction
    return 'a' if abs(distance) <= 78 and tick % 2 == 0 else ''


def west_of_gate(replay):
    entry = play(replay, 'runL5')
    expect(entry, frame=1899, room=32, x=482, life=1)
    quiet = 0
    for tick in range(320):
        kid = replay.mark()
        expect(kid, room=32, actor=0, life=1)
        guards = live_birdheads(replay, kid)
        quiet = 0 if guards else quiet + 1
        if quiet == 4:
            break
        replay.advance(birdhead_control(replay, kid, guards, tick) if guards else 'd')
    fought = replay.mark()
    expect(fought, frame=2134, room=32, x=470, pose=238, life=1)
    replay.advance('d', 40)
    replay.advance('', 8)
    settle(replay)
    replay.advance('l', 44)
    room2 = replay.mark()
    expect(room2, frame=2226, room=2, x=493, pose=12, life=1)
    return dict(entry=entry, fought=fought, room2=room2)


def reach_altar(replay):
    replay.advance(count=12)
    settle(replay)
    for tick in range(1000):
        kid = replay.mark()
        expect(kid, room=2, actor=0, life=1)
        guards = live_birdheads(replay, kid)
        replay.advance(birdhead_control(replay, kid, guards, tick) if guards else 'l')
    fought = replay.mark()
    expect(fought, frame=3238, room=2, x=317, pose=171, life=1)
    if live_birdheads(replay, fought):
        raise AssertionError('A reinforcement survived on the Prince\'s row')

    replay.advance('d')
    replay.advance('l', 51)
    passage = replay.mark()
    expect(passage, frame=3290, room=28, x=484, pose=7, life=1)
    replay.advance('l', 43)
    expect(replay.mark(), frame=3333, room=13, x=498, pose=10, life=1)
    for keys, frames in (('l', 13), ('lu', 3), ('l', 18)):
        replay.advance(keys, frames)
    gap = replay.mark()
    expect(gap, frame=3367, room=29, x=497, pose=8, life=1)
    for keys, frames in (('l', 1), ('lu', 3), ('l', 32)):
        replay.advance(keys, frames)
    altar = replay.mark()
    expect(altar, frame=3403, room=4, x=498, pose=14, life=1)
    return dict(fought=fought, passage=passage, gap=gap, altar=altar)


def take_flame(replay, program):
    replay.advance('l', 4)
    # FrameAdv omits the host clock that admits the original death prompt.
    replay.sim.write_word(-0x4fce, 1)
    replay.advance(count=26)
    death = replay.mark()
    expect(death, frame=3433, room=4, row=1, x=394, actor=0, pose=185, life=0)
    if replay.word(-0x4fcc) != 600:
        raise AssertionError('The original death prompt was not requested')
    admit_altar_message(program, replay.sim)
    replay.advance(count=136)
    revived = replay.mark()
    expect(revived, frame=3569, room=4, row=1, x=405, actor=0, pose=15, life=4, capacity=4)
    if (replay.word(KID + 52), replay.sim.word(foreground(replay.level, 32, 12))) != (13, 79):
        raise AssertionError('The original revival did not deliver the Flame and open the exit')
    return dict(death=death, revived=revived, mode=13, stairs_phase=79)


def leave_with_flame(replay):
    for keys, frames in (('r', 14), ('ru', 3), ('r', 14), ('', 12)):
        replay.advance(keys, frames)
    room29 = replay.mark()
    expect(room29, frame=3612, room=29, x=345, pose=15, life=4)

    # Catch the east edge of the chasm, pull up, and release Up at the top.
    for keys, frames in (('r', 23), ('rus', 3), ('rs', 12), ('us', 18)):
        replay.advance(keys, frames)
    expect(replay.mark(), frame=3668, room=13, row=1, x=355, pose=141, life=4)
    across_gap = settle(replay)
    expect(across_gap, frame=3679, room=13, row=1, x=343, pose=15, life=4)
    replay.advance('r', 67)
    room2 = replay.mark()
    expect(room2, frame=3746, room=2, x=70, pose=11, life=4)

    for keys, frames in (('r', 20), ('rus', 3), ('rs', 14), ('s', 4), ('us', 24), ('', 4)):
        replay.advance(keys, frames)
    stairs = replay.mark()
    expect(stairs, frame=3815, room=32, row=1, x=168, actor=0, pose=0, life=4, capacity=4)
    if (replay.word(KID + 52), replay.word(-0x4f92)) != (13, 14):
        raise AssertionError('The original stairs did not request level 14 with the Flame')
    return dict(room29=room29, across_gap=across_gap, room2=room2, stairs=stairs,
                next_level=14, mode=13)


def start_body_plate(program, banks, local_x):
    replay = InputReplay.from_level(program, banks, 13, 12, 12)
    sim, level = replay.sim, replay.level
    gate = foreground(level, 19, 11)
    plate = foreground(level, 10, 10)
    turn(sim, level, alternate=False)
    place_kid(sim, 10, 1, 207 + local_x, 0)
    replay.advance(count=8)
    transform(replay)
    body = replay.mark()
    body_x = local_x - 35
    expect(body, room=10, row=1, actor=1, life=4, body={'x': body_x, 'pose': 185})
    if (sim.word(gate), sim.word(plate)) != (237, 8299):
        raise AssertionError('Expected the plate to be depressed during transformation')
    return replay


def body_plate(program, banks, local_x):
    replay = start_body_plate(program, banks, local_x)
    gate = foreground(replay.level, 19, 11)
    plate = foreground(replay.level, 10, 10)
    body = replay.mark()
    replay.advance('l', 14)
    replay.advance(count=150)
    away = settle(replay)
    expect(away, frame=336, room=11, row=1, actor=1, life=4,
           body={'x': body['body']['x'] + 510, 'pose': 185})
    end = dict(gate=replay.sim.word(gate), plate=replay.sim.word(plate))
    expect(end, gate=237 if local_x == 56 else 0, plate=8299 if local_x == 56 else 107)
    return dict(body=body, away=away, **end)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    replay = InputReplay.from_level(program, banks, 13, 12, 12)
    return dict(reunion=reunion(replay), onward=middle_route(replay), west=west_of_gate(replay),
                approach=reach_altar(replay), flame=take_flame(replay, program),
                exit=leave_with_flame(replay),
                views=replay.views,
                body_plate=[body_plate(program, banks, x) for x in (53, 56)])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
