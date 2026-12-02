"""Replay the preserved Macintosh level-11 Birdhead route in both forms."""

import argparse
import json
from pathlib import Path

from unicorn import UC_HOOK_CODE

from tools.audit_temple_routes import MACROS
from tools.probe_crossing_frame import KID, SLOTS, Snapshot, opponents, place_kid
from tools.probe_temple_player_shadow import expect, turn
from tools.probe_temple_shadow_continuous import InputReplay, transform
from tools.probe_temple_shadow_followup import foreground


APPROACH = (
    'runL20', 'leapcatchL5', 'hopcatchL', 'hopcatchL', 'hopcatchL', 'descendL', 'tapR',
    'climb', 'tapL', 'jump', 'tapR', 'climb', 'hopL', 'leapcatchR5', 'leapcatchR11',
    'climb', 'climb', 'hopcatchR', 'leapcatchL14', 'climb', 'climb', 'climb', 'tapL',
    'stepL', 'leapR5', 'rushcatchL', 'hopcatchL', 'tapL', 'tapR', 'climb', 'climb',
    'climb', 'climb',
)
ROOM_23 = ('runL20', 'runL20', 'hopcatchR', 'climb', 'climb')
RETURN = (
    'climb', 'climb', 'stepR', 'runR20', 'leapcatchL20', 'leapL14', 'climb',
    'crawlL', 'descendhangR',
)
EXIT_APPROACH = (
    'tapR', 'tapL', 'tapL', 'stepL', 'crawlL', 'creepL8', 'creepL8', 'creepL8',
    'creepL8', 'creepL8', 'creepL8', 'leapcatchL11', 'leapcatchL20', 'leapcatchL8',
    'crawlL', 'tapL',
)
AXIS = {'L': 'l', 'R': 'r', 'up': 'u', 'down': 'd', 'shift': 's', 'ctrl': 'a'}


def settle(replay):
    number = replay.word(-0x4fd2)
    for _ in range(120):
        kid = replay.mark()
        pose = kid['pose']
        if (not kid['life'] or pose in (15, 91, 178, 185) or 150 <= pose <= 171
                or replay.word(-0x4f92) > number):
            break
        replay.advance()
    return replay.mark()


def play(replay, *names):
    for name in names:
        held = set()
        for pressed, released, frames in MACROS[name]:
            held.difference_update(released)
            held.update(pressed)
            replay.advance(''.join(AXIS[key] for key in held), frames)
        settle(replay)
    return replay.mark()


def room18_slab(replay):
    sim, level = replay.sim, replay.level
    tile = level + 23 * 60 + 22 * 2
    front = foreground(level, 24, 22)
    replay.advance('s', 45)
    stance = play(replay, 'leapcatchR5', 'climb', 'climb', 'climb')
    expect(stance, frame=2066, room=18, row=0, x=215, actor=1, life=4)
    if (sim.word(tile), sim.word(front)) != (11, 32):
        raise AssertionError('Expected the intact slab after two native warnings')

    split = Snapshot(sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    shadow = play(replay, 'climb')
    expect(shadow, frame=2114, room=18, row=0, x=203, actor=1)
    shadow_phase = sim.word(front)
    if (sim.word(tile), shadow_phase) != (11, 67):
        raise AssertionError('The Shadow failed to produce a warning on the slab')
    second_warning = play(replay, 'climb')
    expect(second_warning, room=18, row=0, x=215, actor=1)
    if (sim.word(tile), sim.word(front)) != (11, 32):
        raise AssertionError('The Shadow opened the passage on a repeat attempt')

    split.restore(sim)
    replay.frame, replay.views = split_frame, split_views
    sim.put(KID, 4, 0)  # Matched actor-type control. The original body record is left in place.
    human = play(replay, 'climb')
    expect(human, frame=2114, room=18, row=0, x=203, actor=0)
    human_phase = sim.word(front)
    if (sim.word(tile), human_phase) != (0, 3):
        raise AssertionError('The human failed to release the slab on the same input')
    crossed = play(replay, 'climb')
    expect(crossed, frame=2170, room=24, row=2, x=202, actor=0, life=4)
    return dict(stance=stance, shadow=shadow, shadow_phase=shadow_phase,
                human=human, human_phase=human_phase, crossed=crossed)


def room23_route(program, banks, shadow):
    replay = InputReplay.from_level(program, banks, 11, 12, 12)
    turn(replay.sim, replay.level, alternate=False)
    timed_gate = play(replay, *APPROACH[:29])
    expect(timed_gate, room=6, life=11, actor=0)
    early_climb = play(replay, *APPROACH[29:])
    expect(early_climb, frame=1437, room=18, row=2, x=409, life=11)
    # Macintosh is already in room 18. The port script has another climb here.
    before_room = play(replay, 'hopcatchR', 'leapcatchL5')
    expect(before_room, frame=1553, room=13, row=1, x=263, life=11, actor=0)
    report = dict(timed_gate=timed_gate, early_climb=early_climb, before_room=before_room)
    if shadow:
        transform(replay)
        report['transformed'] = replay.mark()
        expect(report['transformed'], actor=1, life=3, capacity=4, body={'x': 261, 'pose': 185})

    report['entry'] = play(replay, ROOM_23[0])
    expect(report['entry'], room=23, row=1, life=3 if shadow else 11, opponents=1)
    report['crossing'] = play(replay, ROOM_23[1])
    expect(report['crossing'], room=23, row=1, life=3 if shadow else 9, opponents=1 if shadow else 2)
    if not shadow:
        report['stopped'] = play(replay, *ROOM_23[2:])
        expect(report['stopped'], room=13, life=0, method=10, actor=0)
        return report

    report['guard_and_body'] = opponents(replay.sim, replay.level, 23)
    guard, body = report['guard_and_body']
    expect(guard, actor=2, x=458, y=226, pose=166)
    expect(body, actor=0, x=978, y=226, pose=185)
    report['climbed'] = play(replay, *ROOM_23[2:])
    expect(report['climbed'], room=25, row=1, x=460, life=3, actor=1)
    slab_route = Snapshot(replay.sim)
    slab_frame, slab_views = replay.frame, replay.views.copy()
    tile = replay.level + 24 * 60 + 19 * 2
    front = foreground(replay.level, 25, 19)
    if (replay.sim.word(tile), replay.sim.word(front)) != (10, 52):
        raise AssertionError('Expected the original small flask in room 25')
    report['flask_and_ledge'] = play(replay, 'hopcatchR', 'climb')
    expect(report['flask_and_ledge'], room=18, row=0, x=204, life=4, actor=1)
    if (replay.sim.word(tile), replay.sim.word(front)) != (1, 0):
        raise AssertionError('The Shadow did not consume the small flask')
    report['returned'] = play(replay, *RETURN)
    expect(report['returned'], room=13, row=1, x=40, life=4, body={'x': 261, 'pose': 185})
    for keys, frames in (('r', 16), ('', 12), ('d', 35)):
        replay.advance(keys, frames)
    report['rejoined'] = replay.mark()
    expect(report['rejoined'], frame=2367, room=13, row=1, x=274, actor=0,
           life=4, capacity=4, body=None, sequence=231)
    report['views'] = replay.views.copy()
    slab_route.restore(replay.sim)
    replay.frame, replay.views = slab_frame, slab_views
    report['overhead_slab'] = room18_slab(replay)
    return report


def fight_at_gate(replay, cadence):
    for tick in range(260):
        kid = replay.mark()
        expect(kid, room=26, actor=0)
        if not replay.word(SLOTS + 30):
            return
        if not kid['life']:
            raise AssertionError('The Prince died in the room-26 fight')
        distance = replay.word(SLOTS + 4) - 207 - kid['x']
        toward_guard = 'r' if distance > 0 else 'l'
        if not replay.word(KID + 26):
            keys = 'a' if kid['pose'] == 15 and abs(distance) < 120 else toward_guard
        elif replay.word(SLOTS + 10) == 152:
            keys = 'u'
        elif abs(distance) > 70:
            keys = toward_guard
        else:
            keys = 'a' if tick % cadence == 0 else ''
        replay.advance(keys)
    raise AssertionError('The room-26 Birdhead is still alive')


def exit_approach(program, banks):
    replay = InputReplay.from_level(program, banks, 11, 12, 12)
    sim, level = replay.sim, replay.level
    gate = foreground(level, 26, 19)
    door = foreground(level, 24, 25)
    opener = level + 25 * 60 + 13 * 2
    opener_link = foreground(level, 26, 13)
    plate_requests = {}

    def record_pressure(cpu, _address, _size, _user):
        if replay.word(-0x34aa) != 26:
            return
        cell = replay.word(-0x34ac)
        if cell in (13, 18) and cell not in plate_requests:
            stack = cpu.reg_read(sim.registers[0])
            caller = int.from_bytes(cpu.mem_read(stack, 4), 'big')
            plate_requests[cell] = dict(frame=replay.frame, caller=f'{caller:x}',
                                        actor=replay.word(-0x504e), pose=replay.word(-0x504c),
                                        native_x=replay.word(-0x5052))

    sim.cpu.hook_add(UC_HOOK_CODE, record_pressure, begin=0x5240c, end=0x5240c)
    turn(sim, level, alternate=False)
    place_kid(sim, 29, 0, 529, 0)
    replay.advance('', 8)
    if (sim.word(door), sim.word(gate), sim.word(opener), sim.word(opener_link)) != (0, 0, 5, 80):
        raise AssertionError('Expected the original closed exit and gate and the intact opener')

    before_blade = play(replay, *EXIT_APPROACH)
    expect(before_blade, room=28, row=2, x=475, life=11)
    if sim.word(door) != 79:
        raise AssertionError('Plate 29:25 did not open the exit')
    replay.advance('ld', 100)
    before_drop = settle(replay)
    expect(before_drop, room=28, row=2, x=165, life=11)
    if (sim.word(opener), sim.word(opener_link)) != (5, 80):
        raise AssertionError('Expected the room-26 opener just before the slab impact')

    replay.advance('du', 65)
    landed = settle(replay)
    expect(landed, room=26, row=1, x=191, life=11)
    if (sim.word(gate), sim.word(opener), sim.word(opener_link)) != (255, 14, 0):
        raise AssertionError('Expected the open gate and rubble after the slab')
    expect(plate_requests[13], frame=1238, caller='52d10')

    play(replay, 'hopR')
    split = Snapshot(sim)
    split_frame, split_views = replay.frame, replay.views.copy()
    before_fight_requests = plate_requests.copy()
    fight_at_gate(replay, cadence=2)
    struck = replay.mark()
    (guard,) = opponents(sim, level, 26)
    expect(struck, frame=1465, room=26, x=421, life=10, pose=154)
    expect(guard, actor=2, x=674, pose=179)
    expect(plate_requests[18], frame=1380, caller='513a2', actor=2, pose=158)
    replay.advance('d', 40)
    replay.advance('', 8)
    stopped = play(replay, 'leapL5', 'tapR', 'stepR', 'hopR', 'hopR', 'hopcatchR')
    expect(stopped, room=26, row=1, x=501, life=10)
    if (sim.word(gate), sim.word(opener), sim.word(opener_link), sim.word(door)) != (0, 14, 0, 79):
        raise AssertionError('Expected the shut gate and the open exit at the end of the approach')
    blocked = dict(struck=struck, guard=guard, stopped=stopped, gate=0,
                   plate_requests=plate_requests.copy())

    split.restore(sim)
    replay.frame, replay.views = split_frame, split_views
    plate_requests = before_fight_requests
    fight_at_gate(replay, cadence=3)
    replay.advance('d', 40)
    replay.advance('', 24)
    sheathed = settle(replay)
    expect(sheathed, frame=1449, room=26, x=330, life=9, opponents=0)
    runway = play(replay, 'runR5')
    expect(runway, room=26, x=420, life=9)
    balcony = play(replay, 'hopR')
    expect(balcony, room=24, row=2, x=124, life=9)
    finished = play(replay, 'hopcatchR')
    expect(finished, frame=1557, room=24, x=321, life=9, capacity=12, sequence=70)
    if replay.word(-0x4f92) != 12 or sim.word(gate) != 255 or 18 in plate_requests:
        raise AssertionError('Expected the level-12 request without a close-plate press')
    cleared = dict(runway=runway, balcony=balcony, finished=finished, gate=255,
                   next_level=12, plate_requests=plate_requests)
    return dict(before_blade=before_blade, before_drop=before_drop, landed=landed,
                opener='rubble', exit_phase=79, blocked=blocked, cleared=cleared)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    return dict(human=room23_route(program, banks, False), shadow=room23_route(program, banks, True),
                staged_exit_approach=exit_approach(program, banks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
