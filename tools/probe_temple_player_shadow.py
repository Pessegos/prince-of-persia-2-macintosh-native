"""Probe voluntary Shadow Man in the preserved Macintosh temple via FrameAdv.

Uses the original initial placement, floor cells, sequences and opponent banks.
Supplies HP/capacity, QuickDraw random seed 1 and keyboard axes. Inherited
NativeFall device shims supply drawing, sound, resource handles, seeded RNG,
and the checkpoint checksum. No Macintosh window or full campaign replay.
Open-door, trapdoor and altar cases relocate the actor to isolate one rule.
"""

import argparse
import json
from pathlib import Path
import struct

from tools.probe_crossing_frame import KID, SLOTS, bank_records, place_kid, start_level
from tools.probe_final_room3_duel import install_sword_shapes
from tools.probe_final_shadow_fall import NativeFall, sample


TEMPLE = {
    # Level: (start room, start cell), (exit room, cell), (trapdoor room, cell).
    10: ((22, 23), (19, 15), (25, 21)),
    11: ((5, 25), (24, 25), (26, 14)),
    12: ((19, 22), (7, 23), (10, 21)),
    13: ((3, 14), (32, 12), (20, 3)),
}


class NativeTempleShadow(NativeFall):
    down = False

    def hook(self, cpu, address, size, user):
        super().hook(cpu, address, size, user)
        if self.down and address == 0x255d2:  # ReadKeyboard's vertical axis.
            self.write_word(-0x3496, 1)

    def advance(self, frame, horizontal=0, keys=()):
        self.write_word(-0x4fc4, 0)  # Normally cleared by ReadKeyboard.
        self.tick(frame, keys, horizontal=horizontal)


def setup(program, banks, number, life, capacity, *, simulation=NativeTempleShadow):
    opponent, scenery = ('Birdhead', 'Temple') if number in TEMPLE else ('Guard', 'Final')
    sim = simulation(program, dict(Prince=banks['Prince'], Kid=banks['Kid'],
                                   Skeleton=banks[opponent], Caverns=banks[scenery]))
    level = start_level(sim, number)
    install_sword_shapes(sim)
    header = tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x2198, 0x219a, 0x21a4))
    expected = ((2, number, *TEMPLE[number][0], 7) if number in TEMPLE else (6, 14, 1, 14, 0))
    if sim.failure or header != expected or sample(sim)['room'] != header[2]:
        raise ValueError((number, header, sim.failure, sample(sim)))
    for offset, value in ((-0x4ffe, 0), (-0x43b6, 0), (-0x4f92, number), (-0x4fd2, number)):
        sim.write_word(offset, value)
    sim.write_long(-0x18fc, 1)
    sim.put(KID, 15, life)
    sim.put(KID, 16, capacity)
    return sim, level


def read_actor(sim, level):
    snapshot = sample(sim)
    snapshot['sequence'] = sim.word(sim.A5 + KID + 40)
    snapshot['turns'] = sim.word(sim.A5 - 0x5004)
    snapshot['body'] = None
    bank = bank_records(sim, level, snapshot['room'])
    for index, record in enumerate(bank):
        slot = SLOTS + 62 * index
        # LeaveBody at 4:2302 stores tag 10 for the type-0 body. Birdhead
        # records can share the tag but load with actor type 2.
        if record[12] == 10 and sim.word(sim.A5 + slot + 8) == 0:
            snapshot['body'] = dict(x=sim.word(sim.A5 + slot + 4) - 207,
                                    pose=sim.word(sim.A5 + slot + 10))
    snapshot['opponents'] = len(bank) - int(snapshot['body'] is not None)
    return snapshot


def expect(snapshot, **fields):
    if any(snapshot[key] != value for key, value in fields.items()):
        raise AssertionError((fields, snapshot))


def turn(sim, level, *, alternate=True):
    frames = {}
    standing_frame = None
    for frame in range(100):
        if standing_frame is None and sample(sim)['pose'] == 15:
            standing_frame = frame
            opposite = 1 if sim.word(sim.A5 + KID + 2) == -1 else -1
        turn_frame = frame - standing_frame if standing_frame is not None else -1
        axis = 0
        if alternate and 2 <= turn_frame <= 44:
            axis = opposite if ((turn_frame + 3) // 6) % 2 == 0 else -opposite
        sim.advance(frame, axis)
        if turn_frame in (2, 20, 38, 44, 47):
            frames[turn_frame] = read_actor(sim, level)
    frames[99] = read_actor(sim, level)
    return frames


def rejoin(sim, level, life, capacity):
    sim.down = True
    for frame in range(100, 107):
        sim.advance(frame)
    snapshot = read_actor(sim, level)
    expect(snapshot, actor=0, sequence=231, life=life, capacity=capacity, body=None)
    return snapshot


def cross(sim, level, shadow):
    snapshots = {}
    for frame in range(100, 158):
        direction = 1 if not shadow or frame <= 133 else -1
        sim.advance(frame, direction)
        if frame in (128, 134, 157):
            snapshots[frame] = read_actor(sim, level)
    expect(snapshots[128], room=11, actor=int(shadow))
    expect(snapshots[134], room=11, opponents=int(not shadow))
    if shadow:
        expect(snapshots[128], body=dict(x=-297, pose=185))
        expect(snapshots[157], room=22, actor=1, body=dict(x=213, pose=185))
        for frame in range(158, 194):
            sim.down = frame >= 187
            sim.advance(frame, -1 if frame < 177 else 0)
        snapshots[193] = read_actor(sim, level)
        expect(snapshots[193], room=22, actor=0, sequence=231, life=4, capacity=4, body=None)
    return snapshots


def interact(program, banks, number, actor, feature):
    sim, level = setup(program, banks, number, 12, 12)
    turn(sim, level)
    _, door, trapdoor = TEMPLE[number]
    room, cell = door if feature == 'exit' else trapdoor if feature == 'trapdoor' else (4, 11)
    row, col = divmod(cell, 10)
    x = 335 if feature == 'altar' else 207 + col * 51 + 24 + (3 if feature == 'trapdoor' else 0)
    place_kid(sim, room, row, x, 0)
    sim.put(KID, 4, actor)
    terrain = level + (room - 1) * 60 + cell * 2
    foreground = level + 0x780 + (room - 1) * 120 + cell * 4
    tile = {'exit': 17, 'trapdoor': 26, 'altar': 43}[feature]
    if sim.word(terrain) != tile:
        raise ValueError((number, room, cell, sim.word(terrain), tile))
    if feature == 'exit':
        sim.cpu.mem_write(foreground, struct.pack('>H', (sim.word(foreground) & 0xff00) | 79))
    for frame in range(100, 105 if feature == 'trapdoor' else 101):
        sim.advance(frame, keys=('up',) if feature == 'exit' else ())
    snapshot = read_actor(sim, level)
    snapshot.update(tile=sim.word(terrain), foreground=sim.word(foreground))
    if feature == 'exit':
        expect(snapshot, actor=actor, sequence=28 if actor else 70)
    elif feature == 'trapdoor':
        expect(snapshot, actor=actor, tile=26 if actor else 0)
    else:
        expect(snapshot, actor=actor, sequence=230, method=16, life=0, foreground=0x85)
    return snapshot


def run(source):
    source = source / 'resource_forks'
    program = (source / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (source / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Birdhead', 'Temple', 'Guard', 'Final')}
    report = {}
    for number in TEMPLE:
        for life, capacity in ((8, 12), (9, 9), (9, 12), (12, 12)):
            sim, level = setup(program, banks, number, life, capacity)
            trace = turn(sim, level)
            expect(trace[20], actor=0, turns=4, life=life - 1, capacity=capacity - 1)
            if life == 8:
                expect(trace[44], actor=0, pose=179, life=0, body=None)
                expect(trace[99], actor=0, pose=185, life=0, capacity=7, body=None)
            else:
                expect(trace[44], actor=1, life=life - 5, capacity=capacity - 5)
                expect(trace[99], actor=1, life=life - 8, capacity=capacity - 8)
                if trace[99]['body']['pose'] != 185:
                    raise AssertionError(trace[99])
                trace['rejoin'] = rejoin(sim, level, life - 8, capacity - 8)
            report[f'{number}: {life}/{capacity}'] = trace
        report[f'{number}: isolated features'] = {
            name: [interact(program, banks, number, actor, name) for actor in (0, 1)]
            for name in (('exit', 'trapdoor', 'altar') if number == 13 else ('exit', 'trapdoor'))}
    sim, level = setup(program, banks, 10, 4, 12)
    report['10: 4/12'] = turn(sim, level)
    expect(report['10: 4/12'][38], actor=0, pose=179, life=0, capacity=9, method=13)
    for shadow in (False, True):
        sim, level = setup(program, banks, 10, 12, 12)
        turn(sim, level, alternate=shadow)
        report[f'10: crossing as type {int(shadow)}'] = cross(sim, level, shadow)
    sim, level = setup(program, banks, 14, 12, 12)
    report['14: entry control'] = turn(sim, level)
    expect(report['14: entry control'][99], room=1, actor=0, life=12, capacity=12, turns=0)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
