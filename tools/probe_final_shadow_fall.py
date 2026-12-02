"""Replay the preserved Macintosh Shadow's fall from the second chess room.

Uses NativeDuel's program and resource setup and supplied keyboard axes.
Starts after the spell, with the Kid standing in native room 4 and holding
12 life points. Calls the rebirth save directly with slot 2. Transformation,
the room 5 entry, fall, body return, and bedroom run in FrameAdv. Calls the
world restore and SetKidDefaults directly to read the retry's room and life.
The meter erase and QuickDraw EraseRect are supplied in addition to the base
probe's display, input and sound endpoints. No pixels or playback timing.
"""

import argparse
from itertools import groupby
import json
from pathlib import Path
import struct

from tools.probe_crossing_frame import KID, place_kid, start_level
from tools.probe_final_room3_duel import NativeDuel, install_sword_shapes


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


def run_probe(source):
    program = (source / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (source / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks.update(Skeleton=banks['Guard'], Caverns=banks['Final'])
    sim = NativeFall(program, banks)
    level = start_level(sim, 14)
    install_sword_shapes(sim)
    header = tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x21a4, 0x39aa, 0x39ac))
    if header != (6, 14, 0, 4, 14) or sim.word(level + 0x20a6) != 9:
        raise ValueError('Expected the preserved level-14 header, checkpoint and room-5 down link')
    for offset, value in ((-0x4ffe, 0), (-0x43b6, 0), (-0x4f92, 14), (-0x4fd2, 14)):
        sim.write_word(offset, value)
    place_kid(sim, 4, 1, 433, 0)
    sim.put(KID, 15, 12)
    sim.put(KID, 16, 12)
    trace = []
    for frame in range(150):
        horizontal = 0
        if 2 <= frame <= 44:
            horizontal = (-1, 1)[((frame + 3) // 6) % 2]
        elif 53 <= frame < 58 or frame >= 68:
            horizontal = 1
        keys = ('up',) if 68 <= frame < 71 else ()
        sim.write_word(-0x4fc4, 0)  # Normally cleared by ReadKeyboard.
        sim.tick(frame, keys, horizontal=horizontal)
        if frame == 0:
            sim.call(2, 0x1674, struct.pack('>h', 2))
            checkpoint = sim.long(sim.A5 - 0x5018)
            if sim.failure or not checkpoint or sim.word(checkpoint + 0x44) != 12:
                raise AssertionError(('native save', sim.failure, checkpoint))
            sim.write_long(-0x18fc, 1)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    print(json.dumps(run_probe(args.source), indent=2))


if __name__ == '__main__':
    main()
