"""Run original Temple round trips, checkpoint, hazard and altar comparisons.

Uses the FrameAdv harness of probe_temple_player_shadow. Only the round trips
start at the level entry without repositioning. The paired encounters supply
position and actor type. The level-13 fall starts with a supplied human
position, then uses native controls and actual room links through body return.
The scripted altar run calls the native KeepTime admission block separately
at the death-message boundary. No graphics, audio playback, main-loop restart
or complete campaign route is compared.
"""

import argparse
import json
from pathlib import Path
import struct

from unicorn import UC_HOOK_CODE

from pop2.mac_resources import parse_resource_fork
from tools.probe_crossing_frame import KID, SLOTS, bank_records, place_kid
from tools.probe_final_shadow_fall import sample
from tools.probe_level7_rules import NativeRules
from tools.probe_temple_player_shadow import TEMPLE, cross, expect, read_actor, setup, turn


CHECKPOINTS = {11: ((2, 6, 17),), 12: ((1, 11, 10), (2, 2, 9)), 13: ((1, 32, 19),)}
ROUND_TRIPS = {11: (1, 133, 175, 197), 12: (8, 119, 147, 169), 13: (20, 129, 167, 189)}


def foreground(level, room, cell):
    return level + 0x780 + (room - 1) * 120 + cell * 4


def placed_actor(sim, room, cell, kind):
    row, col = divmod(cell, 10)
    place_kid(sim, room, row, 207 + 51 * col + 27, 0)
    sim.put(KID, 4, kind)


def stairs(sim, level, number, first, *, supply_open_door):
    _, (room, cell), _ = TEMPLE[number]
    placed_actor(sim, room, cell, 0)
    door = foreground(level, room, cell)
    if supply_open_door:
        sim.cpu.mem_write(door, struct.pack('>H', (sim.word(door) & 0xff00) | 79))
    if sim.word(door) & 255 != 79:
        raise AssertionError('The exit door must already be open')
    trace = {}
    songs = []
    for frame in range(first, first + 45):
        sim.down = False
        sim.advance(frame, keys=('up',) if frame == first else ())
        songs.extend(cue for kind, cue, _ in sim.sounds if kind == 'song')
        next_level = sim.word(sim.A5 - 0x4f92)
        if frame == first or next_level == number + 1:
            trace[frame] = read_actor(sim, level)
        if next_level == number + 1:
            break
    else:
        raise AssertionError('Stairs did not request the next level')
    expect(trace[first], sequence=70, pose=217, actor=0)
    if 187 not in songs:
        raise AssertionError(songs)
    return dict(next_level=next_level, trace=trace, songs=songs, mode=sim.word(sim.A5 + KID + 52))


def round_trip(program, banks, number, neighbor, reverse, brake, merge):
    sim, level = setup(program, banks, number, 12, 12)
    initial = turn(sim, level)[99]
    home = initial['room']
    trace = {'start': initial}
    for frame in range(100, merge + 1):
        axis = -1 if frame < reverse else 1 if frame <= brake else 0
        sim.down = frame >= brake + 16
        sim.advance(frame, axis)
        if frame in (reverse - 1, brake, merge):
            trace[frame] = read_actor(sim, level)
    expect(trace[reverse - 1], room=neighbor, actor=1,
           body={'x': initial['body']['x'] + 510, 'pose': 185})
    expect(trace[brake], room=home, actor=1, body=initial['body'])
    expect(trace[merge], room=home, actor=0, sequence=231, life=4, capacity=4, body=None)
    trace['staged_exit'] = stairs(sim, level, number, merge + 1, supply_open_door=True)
    return trace


def vertical_cut(program, banks):
    sim, level = setup(program, banks, 12, 12, 12)
    turn(sim, level)
    trace = {}
    for frame in range(100, 153):
        sim.advance(frame, -1)
        if frame in (114, 151, 152):
            trace[frame] = read_actor(sim, level)
    expect(trace[114], room=8, actor=1)
    expect(trace[151], room=16, row=0, y=92, pose=106, actor=1)
    expect(trace[152], room=16, row=0, y=106, pose=107, actor=1, life=4, capacity=4,
           body={'x': 635, 'pose': 185})
    if ['sound', 296, 0] not in sim.sounds:
        raise AssertionError(sim.sounds)
    return trace


def checkpoint_matrix(program, banks):
    cases = []
    for number, points in CHECKPOINTS.items():
        for slot, room, cell in points:
            for kind in (0, 1):
                sim, level = setup(program, banks, number, 12, 12)
                record = level + 0x39a6 + 4 * (slot - 1)
                if (sim.word(record), sim.word(record + 2)) != (room, cell):
                    raise AssertionError((number, slot, room, cell))
                placed_actor(sim, room, cell, kind)
                sim.advance(100)
                foot_cell = sim.word(sim.A5 + KID + 12) + 10 * sim.word(sim.A5 + KID + 14)
                pointer = sim.long(sim.A5 - 0x5018)
                saved_slot = sim.word(pointer + 4) if pointer else None
                if foot_cell != cell or saved_slot != (None if kind else slot):
                    raise AssertionError((number, room, cell, kind, foot_cell, saved_slot))
                cases.append(dict(level=number, room=room, cell=cell, actor=kind, saved_slot=saved_slot))
    return cases


def armed_birdhead(program, banks, kind):
    sim, level = setup(program, banks, 10, 12, 12)
    turn(sim, level, alternate=False)
    for frame in range(100, 158):
        sim.advance(frame, 1)
    expect(read_actor(sim, level), room=11, life=12, opponents=1)
    guard = sim.A5 + SLOTS
    if (sim.word(guard + 8), sim.word(guard + 10), sim.word(guard + 26)) != (2, 153, 1):
        raise AssertionError('Expected an armed Birdhead on the pose before contact')
    sim.put(KID, 4, kind)  # Keep the same pending strike and change only the target type.
    sim.advance(158, 1)
    result = read_actor(sim, level)
    expect(result, actor=kind, life=12 if kind else 11)
    if sim.word(guard + 10) != 154:
        raise AssertionError('Expected the Birdhead to reach its contact pose')
    return result


def loose_floor(program, banks, kind):
    sim, level = setup(program, banks, 10, 12, 12)
    placed_actor(sim, 12, 21, kind)
    trace = {}
    for frame in range(100, 202):
        sim.advance(frame)
        if frame in (100, 112, 121, 122, 200):
            actor = read_actor(sim, level)
            trace[frame] = dict(room=actor['room'], life=actor['life'],
                                slab=sim.word(level + 11 * 60 + 21 * 2),
                                door=sim.word(foreground(level, 19, 15)) & 255)
    expect(trace[100], room=12, life=12, slab=11, door=0)
    expect(trace[200], **(dict(room=12, life=12, slab=11, door=0) if kind else
                          dict(room=19, life=0, slab=0, door=79)))
    return trace


def timed_gate(program, banks, kind):
    sim, level = setup(program, banks, 11, 12, 12)
    plate = foreground(level, 12, 4)
    gate = foreground(level, 6, 19)
    if sim.word(plate) != 0x3b or sim.word(gate) != 0:
        raise AssertionError('Expected the original linked plate and gate')
    placed_actor(sim, 12, 4, kind)
    trace = []
    for frame in range(100, 251):
        sim.advance(frame, 1 if 104 <= frame <= 112 else 0)
        trace.append((sim.word(plate) & 65535, sim.word(gate) & 65535))
    if trace[:3] != [(0x203b, 0), (0x203b, 4), (0x203b, 8)] or trace[-1] != (0x3b, 0):
        raise AssertionError((trace[:3], trace[-1]))
    return trace


def install_fixture_opponent_bank(sim, bank, bank_data):
    """Supply the original alternate art bank in place of its device service."""
    sim.banks[bank] = parse_resource_fork(bank_data)
    for offset, resource in ((-0x347a, 'FRAM'), (-0x347e, 'AFRM')):
        sim.write_long(offset, sim.resource(resource, 750, bank))
    first, count = struct.unpack('>2H', sim.banks[bank]['SHPL'][750]['data'])
    table = bytearray(8 + (count + 1) * 10)
    for index in range(count):
        struct.pack_into('>I', table, 14 + index * 10, sim.resource('SHAP', first + index, bank))
    sim.write_long(-0x4a98 + 12, sim.allocate(table))
    sim.write_word(-0x46dc, 1)


def flaming_sword(program, banks, kind):
    sim, level = setup(program, banks, 12, 12, 12)
    install_fixture_opponent_bank(sim, 'FlameSword', banks['FlameSword'])
    place_kid(sim, 7, 0, 492, 0)
    sim.put(KID, 4, kind)
    trace = {}
    for frame in range(100, 139):
        sim.advance(frame)
        if frame in (100, 101, 125, 138):
            sword = sim.A5 + SLOTS
            trace[frame] = dict(actor=sim.word(sword + 8), pose=sim.word(sword + 10),
                                life=sim.word(sword + 30), kid_life=sample(sim)['life'])
    expect(trace[100], actor=10, pose=213, life=0, kid_life=12)
    if kind:
        expect(trace[138], actor=10, pose=213, life=0, kid_life=12)
    else:
        expect(trace[101], actor=10, pose=215, life=6, kid_life=12)
        expect(trace[125], actor=10, pose=224, life=6, kid_life=11)
    return trace


def altar_fall(program, banks, start_x, save_checkpoint):
    sim, level = setup(program, banks, 13, 12, 12)
    sim.write_word(-0x4f98, 12)  # Entry capacity read by SetKidDefaults.
    if save_checkpoint:
        placed_actor(sim, 32, 19, 0)
        sim.advance(0)
    pointer = sim.long(sim.A5 - 0x5018)
    if bool(pointer) != save_checkpoint or pointer and sim.word(pointer + 0x44) != 12:
        raise AssertionError((save_checkpoint, pointer))
    place_kid(sim, 29, 1, start_x, 0)
    first = turn(sim, level)[99]
    body_x = first['body']['x'] + 207
    expect(first, room=29, actor=1, life=4, capacity=4)
    entered, dead = None, None
    events = []

    def watch(_cpu, address, _size, _user):
        kid = sample(sim)
        events.append(dict(code=f'{address >> 16}:{address & 0xffff:04x}',
                           view=kid['view'], room=kid['room'], actor=kid['actor'],
                           native_x=kid['x'] + 207, method=kid['method'],
                           sequence=sim.word(sim.A5 + KID + 40),
                           flame=sim.word(foreground(level, 4, 11))))

    for address in (0x42338, 0xa2a62, 0xa2ab4, 0x2532c, 0x262de):
        sim.cpu.hook_add(UC_HOOK_CODE, watch, begin=address, end=address)
    for frame in range(100, 175):
        events.clear()
        sim.advance(frame, -1)
        actor = read_actor(sim, level)
        if entered is None and actor['room'] == 4:
            entered = actor
        if dead is None and actor['room'] == 0:
            dead = actor
        if actor['actor'] == 0:
            break
    else:
        raise AssertionError('No return to the body')
    expect(entered, room=4, view=4, actor=1, life=4)
    expect(dead, room=0, view=4, actor=1, life=0, method=3)
    burn = body_x == 347
    expect(actor, room=29, view=29, actor=0, life=0, capacity=4, method=16 if burn else 3,
           sequence=230 if burn else 213, x=(335 if burn else body_x) - 207)
    expected_order = ['4:2338', '10:2a62', *(['10:2ab4'] if burn else []), '2:532c', '2:62de']
    if [event['code'] for event in events] != expected_order or sim.long(sim.A5 - 0x5018) != pointer:
        raise AssertionError((events, actor))
    expect(events[0], view=4, room=0, actor=1, method=3)
    expect(events[1], view=4, room=29, actor=0, native_x=body_x, method=3, sequence=213)
    for event, view in zip(events[-2:], (4, 29)):
        expect(event, view=view, room=29, actor=0, native_x=335 if burn else body_x,
               method=16 if burn else 3, sequence=230 if burn else 213,
               flame=0x85 if burn else events[1]['flame'])
    sim.call(2, 0x1922)
    sim.call(2, 0x5cf4)
    retry = sample(sim)
    room = 32 if save_checkpoint else 3
    expect(retry, room=room, view_request=room, actor=0, life=12, capacity=12)
    if sim.word(sim.A5 - 0x5004) or save_checkpoint and sim.word(foreground(level, 4, 11)) != 0:
        raise AssertionError('Initial state did not restore')
    return dict(body_native_x=body_x, entered=entered, dead=dead, returned=actor,
                return_events=events, retry_placement=retry, checkpoint=save_checkpoint)


class AltarMessageAdmission(NativeRules):
    RANGES = {2: ((0x6838, 0x6862),)}
    SUPPLIED = {}


def admit_altar_message(program, sim):
    admission = AltarMessageAdmission(parse_resource_fork(program))
    admission.reset(sim.banks['Prince']['LEVL'][2012]['data'])
    for offset in (-0x4fc2, -0x4fcc, -0x4fd4):
        admission.put_word(offset, sim.word(sim.A5 + offset))
    admission.call(2, 0x6838, stop=(2, 0x6862))
    flag = admission.word(-0x4fd4)
    if flag != 1:
        raise AssertionError('Native death message did not admit the altar')
    sim.write_word(-0x4fd4, flag)


def revive_at_altar(program, banks):
    sim, level = setup(program, banks, 13, 1, 12)
    place_kid(sim, 4, 1, 625, -1)
    sim.write_word(-0x4fce, 1)  # Let the original death prompt be requested.
    trace = {}
    for frame in range(170):
        sim.advance(frame, -1 if frame <= 5 else 0)
        if frame == 31:
            admit_altar_message(program, sim)
        if frame in (18, 31, 32, 120, 146):
            trace[frame] = dict(kid=read_actor(sim, level), mode=sim.word(sim.A5 + KID + 52),
                                door=sim.word(foreground(level, 32, 12)),
                                opponents=[sim.word(sim.A5 + SLOTS + index * 62 + 8)
                                           for index, _ in enumerate(bank_records(sim, level, 4))])
    expect(trace[32]['kid'], actor=0, life=0)
    if trace[32]['opponents'] != [2, 1] or (trace[146]['mode'], trace[146]['door']) != (13, 79):
        raise AssertionError(trace)
    expect(trace[146]['kid'], actor=0, alive=-1, life=12, capacity=12)
    return sim, level, trace


def scripted_altar(program, banks):
    sim, level, trace = revive_at_altar(program, banks)
    trace['staged_exit'] = stairs(sim, level, 13, 170, supply_open_door=False)
    expect(trace['staged_exit'], next_level=14, mode=13)
    return trace


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead', 'FlameSword')}
    gates = [timed_gate(program, banks, kind) for kind in (0, 1)]
    if gates[0] != gates[1]:
        raise AssertionError('Human and Shadow gate phase traces differ')
    sim, level = setup(program, banks, 10, 12, 12)
    turn(sim, level)
    first_round_trip = cross(sim, level, shadow=True)
    first_round_trip['staged_exit'] = stairs(sim, level, 10, 194, supply_open_door=True)
    rounds = {10: first_round_trip}
    rounds.update({number: round_trip(program, banks, number, *route)
                   for number, route in ROUND_TRIPS.items()})
    return dict(round_trips=rounds,
                vertical_cut=vertical_cut(program, banks),
                checkpoints=checkpoint_matrix(program, banks),
                armed_birdhead=[armed_birdhead(program, banks, kind) for kind in (0, 1)],
                loose_floor=[loose_floor(program, banks, kind) for kind in (0, 1)],
                timed_gate=gates[0],
                sword=[flaming_sword(program, banks, kind) for kind in (0, 1)],
                altar_fall=[altar_fall(program, banks, x, checkpoint)
                            for x in (357, 358) for checkpoint in (False, True)],
                scripted_altar=scripted_altar(program, banks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
