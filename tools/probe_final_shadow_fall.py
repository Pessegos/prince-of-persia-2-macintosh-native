"""Replay the preserved Macintosh Shadow's falls from both chess rooms.

Uses NativeDuel's program and resource setup and supplied keyboard axes.
Starts after the spell, with the Kid standing in native room 4 and holding
12 life points. Calls the rebirth save directly with slot 2. Transformation,
the room 5 entry, fall, body return, and bedroom run in FrameAdv. Calls the
world restore and SetKidDefaults directly to read the retry's room and life.
With --landing, replay a leftward drop from room 4 to the floor in room 3,
then execute the loose-floor impact damage rule with supplied actor state.
The meter erase and QuickDraw EraseRect are supplied in addition to the base
probe's display, input and sound endpoints. No pixels or playback timing.
"""

import argparse
from itertools import groupby
import json
from pathlib import Path
import struct

from pop2.mac_resources import parse_resource_fork
from tools.probe_crossing_frame import KID, place_kid, start_level
from tools.probe_final_room3_duel import NativeDuel, install_sword_shapes
from tools.probe_level7_rules import NativeRules


class NativeFall(NativeDuel):
    DEVICE_CALLS = NativeDuel.DEVICE_CALLS | {(3, 0x4902)}  # EraseKidMeter

    def trap(self, cpu, number, user):
        a7, _, pc = self.registers
        address = cpu.reg_read(pc)
        if number == 10 and self.word(address) & 0xffff == 0xa8a3:  # EraseRect
            cpu.reg_write(a7, cpu.reg_read(a7) + 4)
            cpu.reg_write(pc, address + 2)
            return
        super().trap(cpu, number, user)


def sample(sim):
    kid = struct.unpack('>31h', sim.cpu.mem_read(sim.A5 + KID, 62))
    return dict(view=sim.word(sim.A5 - 0x4fc2), view_request=sim.word(sim.A5 - 0x4fc4),
                room=kid[11], row=kid[7], x=kid[2] - 207, y=kid[3], actor=kid[4],
                pose=kid[5], alive=kid[14], life=kid[15], capacity=kid[16],
                method=sim.word(sim.A5 - 0x500e))


def setup(source, native_x):
    program = (source / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (source / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks.update(Skeleton=banks['Guard'], Caverns=banks['Final'])
    sim = NativeFall(program, banks)
    level = start_level(sim, 14)
    install_sword_shapes(sim)
    header = tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x21a4, 0x39aa, 0x39ac))
    links = tuple(sim.word(level + 0x2086 + (room - 1) * 8) for room in (4, 5))
    if header != (6, 14, 0, 4, 14) or links != (3, 9):
        raise ValueError('Expected the preserved level-14 header, checkpoint and down links')
    room_nine = struct.unpack('>30H', sim.cpu.mem_read(level + 8 * 60, 60))
    if room_nine != ((20,) + (0,) * 9) * 3:
        raise ValueError('Expected native room 9 to have a left wall and no floor')
    for offset, value in ((-0x4ffe, 0), (-0x43b6, 0), (-0x4f92, 14), (-0x4fd2, 14)):
        sim.write_word(offset, value)
    place_kid(sim, 4, 1, native_x, 0)
    sim.put(KID, 15, 12)
    sim.put(KID, 16, 12)
    return sim


def advance_chessboard_fall(sim, frame):
    horizontal = 0
    if 2 <= frame <= 44:
        horizontal = (-1, 1)[((frame + 3) // 6) % 2]
    elif 53 <= frame < 58 or frame >= 68:
        horizontal = 1
    keys = ('up',) if 68 <= frame < 71 else ()
    sim.write_word(-0x4fc4, 0)  # Normally cleared by ReadKeyboard.
    sim.tick(frame, keys, horizontal=horizontal)


def save_chessboard_checkpoint(sim):
    sim.call(2, 0x1674, struct.pack('>h', 2))
    checkpoint = sim.long(sim.A5 - 0x5018)
    if sim.failure or not checkpoint or sim.word(checkpoint + 0x44) != 12:
        raise AssertionError(('native save', sim.failure, checkpoint))
    sim.write_long(-0x18fc, 1)
    return checkpoint


def run_probe(source):
    sim = setup(source, 433)
    trace = []
    for frame in range(150):
        advance_chessboard_fall(sim, frame)
        if frame == 0:
            checkpoint = save_chessboard_checkpoint(sim)
        if (sim.long(sim.A5 - 0x5018), sim.word(checkpoint + 0x44)) != (checkpoint, 12):
            raise AssertionError(('checkpoint changed', frame))
        trace.append(dict(frame=frame, **sample(sim)))

    rooms = [room for room, _ in groupby(trace, key=lambda actor: actor['view'])]
    if rooms != [4, 5, 4, 11]:
        raise AssertionError(rooms)
    for index, expected in {
        47: dict(actor=1, life=4, capacity=4),
        140: dict(room=5, row=11, y=1341, actor=1, life=4),
        141: dict(room=4, row=1, actor=0, pose=185, life=0, capacity=4, method=3),
        149: dict(room=11, row=2, actor=0, pose=185, life=0, capacity=4),
    }.items():
        if any(trace[index][key] != value for key, value in expected.items()):
            raise AssertionError((expected, trace[index]))

    sim.call(2, 0x1922)
    sim.call(2, 0x5cf4)
    retry = sample(sim)
    if (retry['room'], retry['view_request'], retry['row'], retry['actor'],
            retry['life'], retry['capacity']) != (4, 4, 1, 0, 12, 12):
        raise AssertionError(retry)
    return dict(frames=[trace[i] for i in (0, 47, 91, 124, 140, 141, 148, 149)], retry=retry)


class NativeSlabImpact(NativeRules):
    RANGES = {4: ((0x34f2, 0x3596),), 6: ((0x0214, 0x0246),)}
    SUPPLIED = {}

    def impact(self, level, slot, actor, speed):
        self.reset(level)
        working = dict(slot=-0x5056, actor=-0x504e, velocity=-0x5042,
                       alive=-0x503a, life=-0x5038, life_delta=-0x5034)
        for field, value in dict(slot=slot, actor=actor, velocity=speed,
                                 alive=-1, life=4, life_delta=0).items():
            self.put_word(working[field], value)
        self.call(6, 0x0214, stop=(6, 0x0248))
        return self.word(working['life_delta']), self.word(working['velocity'])


def slab_impacts(source):
    program = parse_resource_fork((source / 'Prince of Persia 2.bin').read_bytes())
    prince = parse_resource_fork((source / 'Prince.rsrc.bin').read_bytes())
    level = prince['LEVL'][2013]['data']
    sim = NativeSlabImpact(program)
    trace = []
    for actor, slot, deltas in ((0, 10, (0, 0, -4)), (1, 10, (0, 0, 0)), (2, 0, (-4, -4, -4))):
        for speed, want_delta in zip((49, 62, 63), deltas):
            life_delta, velocity = sim.impact(level, slot, actor, speed)
            report = dict(actor=actor, slot=slot, speed=speed, life_delta=life_delta, velocity=velocity)
            if (life_delta, velocity) != (want_delta, speed // 2):
                raise AssertionError(report)
            trace.append(report)
    return trace


def run_landing_probe(source):
    sim = setup(source, 484)
    sim.write_long(-0x18fc, 1)
    trace = []
    for frame in range(81):
        horizontal = 0
        if 2 <= frame <= 44:
            horizontal = (-1, 1)[((frame + 3) // 6) % 2]
        elif frame >= 53:
            horizontal = -1
        sim.write_word(-0x4fc4, 0)
        sim.tick(frame, (), horizontal=horizontal)
        trace.append(dict(frame=frame, **sample(sim), velocity=sim.word(sim.A5 + KID + 20),
                          sequence=sim.word(sim.A5 + KID + 40), sounds=list(sim.sounds)))
    if [room for room, _ in groupby(trace, key=lambda actor: actor['view'])] != [4, 3]:
        raise AssertionError('The drop must cross directly from room 4 to room 3')
    for frame, expected in {
        69: dict(room=4, pose=102, actor=1, life=4),
        76: dict(room=3, view=3, row=0, y=102, velocity=54),
        79: dict(room=3, row=2, x=121, y=288, velocity=63),
        80: dict(room=3, row=2, x=116, y=346, actor=1, alive=-1, pose=107, sequence=17,
                 velocity=0, life=4, capacity=4, method=0),
    }.items():
        if any(trace[frame][key] != value for key, value in expected.items()):
            raise AssertionError((expected, trace[frame]))
    if ['sound', 296, 0] not in trace[-1]['sounds']:
        raise AssertionError(('expected safe landing cue', trace[-1]))
    return dict(frames=trace[69:], slab_impacts=slab_impacts(source))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--landing', action='store_true', help='Replay the drop onto the spider room floor')
    args = parser.parse_args()
    run = run_landing_probe if args.landing else run_probe
    print(json.dumps(run(args.source), indent=2))


if __name__ == '__main__':
    main()
