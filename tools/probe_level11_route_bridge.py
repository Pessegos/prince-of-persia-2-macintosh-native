"""Replay continuous human and mixed-form routes through Macintosh level 11."""

import argparse
import json
from pathlib import Path
import struct

from tools.probe_crossing_frame import KID, SLOTS, Snapshot, bank_records, opponents
from tools.probe_level11_shadow_route import APPROACH, EXIT_APPROACH, play, settle
from tools.probe_temple_player_shadow import expect, turn
from tools.probe_temple_shadow_continuous import InputReplay, transform
from tools.probe_temple_shadow_followup import foreground


def start(program, banks):
    replay = InputReplay.from_level(program, banks, 11, 12, 12)
    turn(replay.sim, replay.level, alternate=False)
    play(replay, *APPROACH)
    expect(replay.mark(), frame=1437, room=18, row=2, x=409, life=11)
    first_approach = play(replay, 'hopcatchR', 'leapcatchL5')
    expect(first_approach, frame=1553, room=13, row=1, x=263, actor=0, life=11)
    return replay


def shadow_hits(replay, life, third_start):
    if replay.word(SLOTS + 30) != 3:
        raise AssertionError('Expected the original Birdhead with three life points')

    hits = []
    for remaining in (2, 1, 0):
        if remaining == 0:
            replay.advance('rd', 2)
            replay.advance('', 12)
            settle(replay)
            expect(play(replay, 'stepL'), x=third_start, actor=1, pose=15)
        for i in range(10):
            replay.advance('a' if i % 3 == 0 else '')
        struck = replay.mark()
        expect(struck, room=23, actor=1, life=life, pose=154, sequence=75)
        if replay.word(SLOTS + 30) != remaining:
            raise AssertionError(('Wrong Birdhead life after a Shadow strike', struck, remaining))
        guard = opponents(replay.sim, replay.level, 23)[0]
        expect(guard, actor=2)
        hits.append(dict(kid=struck, birdhead=guard, birdhead_life=remaining))
        replay.advance('d', 40)
        replay.advance('', 20)
        settle(replay)
    return hits


def shadow_birdhead(replay):
    transform(replay)
    play(replay, 'runL20')
    replay.advance('l', 9)
    replay.advance('', 12)
    opening = replay.mark()
    expect(opening, frame=1671, room=23, row=1, x=353, actor=1, life=3, opponents=1)
    hits = shadow_hits(replay, 3, 300)
    for _ in range(65):
        replay.advance('r')
        kid = replay.mark()
        if kid['room'] == 13 and kid['x'] >= 194:
            break
    replay.advance('', 12)
    returned = replay.mark()
    expect(returned, room=13, x=263, life=3, actor=1, body={'x': 261, 'pose': 185})
    replay.advance('d', 35)
    reunited = replay.mark()
    expect(reunited, frame=2006, room=13, x=274, actor=0, life=3, capacity=4, body=None, sequence=231)
    return dict(opening=opening, hits=hits, returned=returned, reunited=reunited)


def live_birdheads(replay, kid):
    sim = replay.sim
    guards = []
    for slot, _ in enumerate(bank_records(sim, replay.level, kid['room'])):
        data = sim.cpu.mem_read(sim.A5 + SLOTS + slot * 62, 62)
        actor = struct.unpack('>31h', data)
        if actor[4] == 2 and actor[14] < 0 and actor[15] > 0 and actor[7] == kid['row']:
            guards.append((actor[2] - 207 - kid['x'], actor[5]))
    return guards


def fight(replay, room, cadence, duration):
    for i in range(duration):
        kid = replay.mark()
        expect(kid, room=room, row=1, actor=0)
        if not kid['life']:
            raise AssertionError('The Prince died in a route fight')
        guards = live_birdheads(replay, kid)
        if not guards:
            if room == 26:
                break
            keys = 'l' if kid['x'] > 240 else 'd'
        else:
            distance, _ = min(guards, key=lambda actor: abs(actor[0]))
            direction = 'l' if distance < 0 else 'r'
            facing_left = replay.word(KID + 2) == -1
            last_parry_pose = 153 if room == 23 else 154
            if not replay.word(KID + 26):
                keys = 'a' if kid['pose'] in (15, 207) else direction
            elif any(152 <= pose <= last_parry_pose and abs(dx) < 90 for dx, pose in guards):
                keys = 'u'
            elif abs(distance) > 70 or (distance < 0) != facing_left:
                keys = direction
            else:
                keys = 'a' if i % cadence == 0 else ''
        replay.advance(keys)
    settled = replay.mark()
    if live_birdheads(replay, settled):
        raise AssertionError(('A Birdhead remained in the Prince\'s row', settled))
    return settled


def mixed_route(replay):
    gate = foreground(replay.level, 13, 13)
    replay.advance('l', 8)
    replay.advance('', 12)
    expect(settle(replay), frame=1573, room=13, row=1, x=134, actor=0, life=11)
    if replay.sim.word(gate) != 143:
        raise AssertionError('Expected the closing gate behind the Prince')
    transform(replay)
    body = replay.mark()
    expect(body, room=13, x=134, actor=1, life=3, body={'x': 144, 'pose': 185})
    if replay.sim.word(gate):
        raise AssertionError('Expected the gate to shut behind the Shadow')
    replay.advance('s', 45)
    drank = settle(replay)
    expect(drank, room=13, x=111, actor=1, life=4, capacity=4)
    replay.advance('l', 20)
    replay.advance('', 12)
    first_guard = settle(replay)
    expect(first_guard, frame=1715, room=23, x=355, actor=1, life=4, opponents=1)
    hits = shadow_hits(replay, 4, 302)
    replay.advance('r', 32)
    replay.advance('', 12)
    settle(replay)
    replay.advance('d', 35)
    reunited = replay.mark()
    expect(reunited, frame=2037, room=13, x=157, actor=0, life=4, capacity=4, body=None)
    replay.advance('l', 16)
    replay.advance('', 12)
    returned = settle(replay)
    expect(returned, room=23, x=484, actor=0, life=4, opponents=0)
    fought = fight(replay, 23, cadence=2, duration=320)
    expect(fought, frame=2385, room=23, x=291, actor=0, life=3, capacity=4)
    suffix = finish_route(replay, ('stepL', 'tapL'), 4)
    expect(suffix['fought26'], frame=3047, x=426)
    expect(suffix['finished'], frame=5196, capacity=4)
    return dict(body=body, drank=drank, hits=hits, reunited=reunited,
                returned=returned, fought23=fought, **suffix)


def human_route(replay):
    play(replay, 'runL20')
    fought23 = fight(replay, 23, cadence=3, duration=320)
    expect(fought23, frame=1905, room=23, x=302, life=6)
    suffix = finish_route(replay, ('stepL',), 7)
    expect(suffix['fought26'], frame=2556, x=425)
    expect(suffix['finished'], frame=4705, capacity=12)
    return dict(fought23=fought23, **suffix)


def finish_route(replay, align_climb, life):
    replay.advance('d', 40)
    replay.advance('', 8)
    climbed24 = play(replay, *align_climb, 'hopcatchR', 'climb', 'climb', 'hopcatchR',
                     'climb', 'climb', 'climb')
    expect(climbed24, room=24, row=2, x=189, actor=0, life=life)
    entered26 = play(replay, 'stepR', 'runR20', 'leapcatchL20', 'leapL5')
    expect(entered26, room=26, row=1, x=395, life=life)
    fought26 = fight(replay, 26, cadence=2, duration=260)
    expect(fought26, room=26, row=1, life=life)
    replay.advance('d', 40)
    replay.advance('', 8)
    settle(replay)
    blade = play(replay, 'leapcatchL11', 'climb', 'climb', 'hopcatchR')
    expect(blade, room=28, row=2, x=241, life=life)
    replay.advance('rd', 60)
    settle(replay)
    crossed_blade = play(replay, 'hopR')
    expect(crossed_blade, room=27, row=2, x=1, life=life)
    replay.advance('r', 5)
    replay.advance('', 12)
    settle(replay)
    reach22 = play(replay, 'hopcatchR', 'climb', 'hopcatchR', 'climb', 'climb')
    expect(reach22, room=22, row=2, x=342, life=life)
    approach29 = play(replay, 'leapR11', 'runR20', 'climb', 'leapcatchR5')
    expect(approach29, room=29, row=0, x=309, life=life - 1)
    return_blade = play(replay, *EXIT_APPROACH)
    life -= 2
    expect(return_blade, room=28, row=2, x=475, life=life)
    gate = foreground(replay.level, 26, 19)
    door = foreground(replay.level, 24, 25)
    if replay.sim.word(door) != 79:
        raise AssertionError('The real exit from the continuous route should be open')
    replay.advance('ld', 80)
    expect(settle(replay), room=28, row=2, x=234, life=life)
    replay.advance('lds', 15)
    hanging = replay.mark()
    expect(hanging, room=26, row=1, x=172, pose=91, life=life)
    replay.advance('d', 15)
    expect(settle(replay), room=26, row=1, x=191, pose=15, life=life)
    runway = play(replay, 'hopR', 'stepR')
    expect(runway, room=26, row=1, x=403, life=life)
    if replay.sim.word(gate) != 255:
        raise AssertionError('The closing plate was pressed before the jump')
    expect(play(replay, 'hopR'), room=24, row=1, x=58, life=life)
    finished = play(replay, 'hopcatchR')
    expect(finished, room=24, row=2, x=321, actor=0, life=life, sequence=70)
    if replay.word(-0x4f92) != 12 or replay.sim.word(gate) != 255:
        raise AssertionError('The stairs did not request level 12 with the gate still open')
    return dict(climbed24=climbed24, fought26=fought26, crossed_blade=crossed_blade,
                reach22=reach22, approach29=approach29, return_blade=return_blade, hanging=hanging,
                runway=runway, finished=finished, exit_phase=79, gate_phase=255, next_level=12,
                views=replay.views.copy())


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    replay = start(program, banks)
    split = Snapshot(replay.sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    shadow = shadow_birdhead(replay)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views.copy()
    human = human_route(replay)
    split.restore(replay.sim)
    replay.frame, replay.views = split_frame, split_views
    return dict(shadow=shadow, human=human, mixed=mixed_route(replay))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
