"""Replay the preserved Macintosh level-12 eastern and western Shadow circuit."""

import argparse
import json
from pathlib import Path

from tools.probe_crossing_frame import KID
from tools.probe_level11_route_bridge import live_birdheads
from tools.probe_level11_shadow_route import play, settle
from tools.probe_temple_player_shadow import expect, turn
from tools.probe_temple_shadow_continuous import InputReplay, transform
from tools.probe_temple_shadow_followup import foreground


def human_west(replay):
    turn(replay.sim, replay.level, alternate=False)
    entered6 = play(replay, 'tapR', 'runR20', 'leapL11', 'leapcatchL5',
                    'tapR', 'runR5', 'tapR', 'leapL5')
    expect(entered6, frame=341, room=6, row=2, x=502, life=11)
    replay.advance('ld', 55)
    for update in range(260):
        kid = replay.mark()
        expect(kid, room=6, row=2)
        if not kid['life']:
            raise AssertionError('The Prince died in the room-6 duel')
        targets = live_birdheads(replay, kid)
        if not targets:
            break
        distance, pose = targets[0]
        facing_left = replay.word(KID + 2) == -1
        if not replay.word(KID + 26):
            keys = 'a' if kid['pose'] in (15, 207) else ''
        elif 152 <= pose <= 153 and abs(distance) < 90:
            keys = 'u'
        elif abs(distance) > 70 or (distance < 0) != facing_left:
            keys = 'l' if distance < 0 else 'r'
        else:
            keys = 'a' if update % 2 == 0 else ''
        replay.advance(keys)
    else:
        raise AssertionError('The room-6 Birdhead is still alive')
    fought = replay.mark()
    expect(fought, frame=435, room=6, x=276, life=10)
    replay.advance('d', 40)
    replay.advance(count=8)
    settle(replay)
    replay.advance('ld', 95)
    replay.advance(count=12)
    before_shadow = settle(replay)
    expect(before_shadow, frame=594, room=17, row=2, x=467, actor=0, life=10)
    return dict(entered6=entered6, fought=fought, before_shadow=before_shadow)


def shadow_circuit(replay):
    sim, level = replay.sim, replay.level
    door = foreground(level, 7, 23)
    eastern_gate = foreground(level, 18, 19)
    transform(replay)
    shadow = replay.mark()
    expect(shadow, frame=659, actor=1, life=2, capacity=4, body={'x': 477, 'pose': 185})
    replay.advance('r', 76)
    replay.advance(count=12)
    settle(replay)
    expect(play(replay, 'tapL'), frame=756, room=16, row=2, x=321, life=2)
    near_plate = play(replay, 'runR20', 'leapcatchR11', 'leapL20', 'leapR11',
                      'descendhangR', 'descendhangR', 'leapcatchR20', 'climb',
                      'tapR', 'leapcatchR20', 'hopR', 'leapR20')
    expect(near_plate, frame=1332, room=18, row=1, x=466, actor=1, life=2)
    if sim.word(door):
        raise AssertionError('The exit opened before the eastern plate')
    replay.advance('r', 35)
    pressed_exit = settle(replay)
    expect(pressed_exit, frame=1379, room=24, row=2, x=208, actor=1, life=2)
    if sim.word(door) != 8:
        raise AssertionError('The Shadow failed to open the stairs')

    replay.advance('l', 31)
    replay.advance(count=12)
    expect(settle(replay), frame=1422, room=24, row=2, x=29, actor=1, life=2)
    replay.advance('u', 36)
    expect(settle(replay), frame=1474, room=24, row=1, x=-6, actor=1, life=2)
    crossed = play(replay, 'stepL')
    expect(crossed, frame=1487, room=18, row=1, x=466, actor=1, life=2)
    if (sim.word(eastern_gate), sim.word(door)) != (0, 79):
        raise AssertionError('Expected the shut return gate and the fully open stairs')

    play(replay, 'leapcatchL14', 'climb', 'leapcatchL11')
    expect(replay.mark(), frame=1667, room=18, row=2, x=49, actor=1, life=2)
    replay.advance('l', 228)
    expect(replay.mark(), frame=1895, room=17, row=2, x=486, body={'x': 477, 'pose': 185})
    replay.advance('d', 35)
    expect(settle(replay), x=453, actor=1)
    play(replay, 'tapR')
    replay.advance('d', 35)
    reunited = settle(replay)
    expect(reunited, frame=1985, room=17, row=2, x=490, actor=0, life=2, body=None)
    if sim.word(level + 22 * 60 + 24 * 2) != 10:
        raise AssertionError('The circuit must leave the Jinnee flask in place')
    return dict(shadow=shadow, pressed_exit=pressed_exit, crossed=crossed, reunited=reunited)


def human_return(replay):
    upper8 = play(replay, 'leapL5', 'hopcatchR', 'climb', 'climb', 'climb',
                  'leapcatchR11', 'climb', 'leapcatchR11')
    expect(upper8, frame=2395, room=8, row=0, x=231, actor=0, life=2)
    sim, level = replay.sim, replay.level
    slab = level + 26 * 2
    close_plate = level + 7 * 60 + 26 * 2
    gate = foreground(level, 8, 29)
    if (sim.word(slab), sim.word(close_plate)) != (11, 6):
        raise AssertionError('Expected the intact slab and closing plate')
    play(replay, 'stepR', 'stepR', 'hopcatchR', 'hopcatchR')
    replay.advance(count=60)
    rubble = settle(replay)
    expect(rubble, frame=2588, room=8, row=0, x=464, life=2)
    if (sim.word(slab), sim.word(close_plate), sim.word(gate)) != (0, 14, 0):
        raise AssertionError('Expected the slab to replace the closing plate with rubble')
    reopened = play(replay, 'stepL', 'hopcatchL', 'tapL', 'stepL', 'stepL')
    expect(reopened, frame=2692, room=8, row=0, x=237, life=2)
    if sim.word(gate) != 76:
        raise AssertionError('The upper plate did not reopen the east gate')
    dropped = play(replay, 'runR20')
    expect(dropped, frame=2750, room=8, row=2, x=407, life=1)
    crossed = play(replay, 'runR20')
    expect(crossed, frame=2782, room=19, row=2, x=163, life=1)
    stairs = play(replay, 'runR20', 'runR20')
    expect(stairs, frame=2846, room=7, row=2, x=185, actor=0, life=1)
    if sim.word(foreground(level, 7, 23)) != 79:
        raise AssertionError('Expected the stairs opened by the Shadow')
    for _ in range(45):
        replay.advance('u')
        if replay.word(-0x4f92) == 13:
            break
    else:
        raise AssertionError('The stairs did not request level 13')
    finished = replay.mark()
    expect(finished, frame=2869, room=7, row=2, x=219, actor=0, life=1, capacity=4, sequence=70)
    return dict(upper8=upper8, rubble=rubble, reopened=reopened, dropped=dropped,
                crossed=crossed, stairs=stairs, finished=finished, next_level=13)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    return dict(human=human_west(replay), shadow=shadow_circuit(replay),
                onward=human_return(replay), views=replay.views)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
