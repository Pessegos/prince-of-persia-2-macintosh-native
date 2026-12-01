"""Compare the palace fireball's contact with original CODE 9:24ee.

Runs 9:24ee, GetMobTypeItem and DecLifePts on the Macintosh CPU. The
working actor, its horizontal bounds and the fire object's list entry
are supplied. SetSeq, AnimChar and AddSound are counted endpoints.
FrameAdv, object creation, drawing and sound playback are outside the probe.
"""

import argparse
from collections import Counter
from itertools import product
import json
from pathlib import Path
import struct

from pop2.final_magic import BURN_SEQUENCE, BURN_SOUND, Fireball, fireball_hits
from pop2.mac_resources import parse_resource_fork
from pop2.terrain import LevelMap
from tools.probe_level7_rules import NativeRules


ORIGIN = 207
LEFT, RIGHT = 238, 267  # port sprite bounds, both edges inclusive


class NativeContact(NativeRules):
    MOB = 0xb0000
    VIEW_REQUEST = -0x4fc4
    LIFE_DELTA = -0x5034
    RANGES = {4: ((0x34f2, 0x3596),), 5: ((0x293c, 0x2994),), 9: ((0x24ee, 0x25e2),)}
    SUPPLIED = {(6, 0x0006): 'set_sequence', (4, 0x2c0c): 'anim_char', (5, 0x4d84): 'sound'}

    def dispatch(self, cpu, address, size, user):
        service = self.SUPPLIED.get(divmod(address - self.CODE_BASE, 0x10000))
        if service in ('set_sequence', 'sound'):
            stack = cpu.reg_read(self.registers['a7'])
            argument, = struct.unpack('>h', cpu.mem_read(stack + 4, 2))
            self.arguments.append((service, argument))
        super().dispatch(cpu, address, size, user)

    def contact(self, level, target_room, view, row, ball, *, actor=6, alive=-1, selected=2):
        self.reset(level)
        self.arguments = []
        for offset, value in ((-0x504e, actor), (-0x503a, alive), (-0x502e, selected),
                              (-0x5048, row), (-0x5040, target_room), (-0x5038, 3),
                              (self.LIFE_DELTA, 0), (self.VIEW_REQUEST, view),
                              (-0x3564, LEFT + ORIGIN), (-0x3566, RIGHT + ORIGIN + 1),
                              (-0x4490, int(ball.active))):
            self.put_word(offset, value)
        self.cpu.mem_write(self.A5 - 0x4496, struct.pack('>I', self.MOB))
        self.cpu.mem_write(self.MOB, struct.pack('>8h', ball.x, ball.y, ball.room + 1, 0,
                                                 ball.speed, 12, ball.row, 8 if ball.burst else 1))
        self.call(9, 0x24ee)
        x, _, room, _, _, _, _, state = struct.unpack('>8h', self.cpu.mem_read(self.MOB, 16))
        return (self.word(self.LIFE_DELTA), self.word(self.VIEW_REQUEST), x, room, state,
                self.arguments, self.services['anim_char'])


def run_probe(recovery):
    forks = Path(recovery) / 'resource_forks'
    program = parse_resource_fork((forks / 'Prince of Persia 2.bin').read_bytes())
    prince = parse_resource_fork((forks / 'Prince.rsrc.bin').read_bytes())
    level = prince['LEVL'][2013]['data']
    if struct.unpack_from('>HHH', level, 0x2186) != (6, 5, 14):
        raise ValueError('Unexpected LEVL 2013 header')
    terrain = LevelMap(level)
    if (terrain.neighbor(6, 'right'), terrain.neighbor(7, 'left')) != (7, 6):
        raise ValueError('Unexpected palace links')
    machine = NativeContact(program)
    results = {}
    for source, target in product((7, 8), repeat=2):
        shift = 510 * (source - target)
        counts = Counter()
        for row, speed, center in product(
                range(3), (-27, -12, 12, 27),
                (LEFT - 18, LEFT - 17, LEFT - 16, LEFT, RIGHT, RIGHT + 17, RIGHT + 18)):
            x = center - speed - shift
            ball = Fireball(source - 1, x, 51 + row * 120, row, speed)
            for mode in ('live', 'wrong_row', 'burst', 'absent', 'wrong_actor', 'dead', 'burning'):
                ball.active, ball.burst = mode != 'absent', mode == 'burst'
                args = dict(actor=2 if mode == 'wrong_actor' else 6,
                            alive=0 if mode == 'dead' else -1,
                            selected=BURN_SEQUENCE if mode == 'burning' else 2)
                target_row = (row + 1) % 3 if mode == 'wrong_row' else row
                got = machine.contact(level, target, source, target_row, ball, **args)
                hit = mode not in ('wrong_actor', 'dead', 'burning') and fireball_hits(
                    ball, target_row, LEFT, RIGHT, shift)
                want = (-3, target, LEFT + 8 if speed > 0 else RIGHT - 7, source, 8,
                        [('set_sequence', BURN_SEQUENCE), ('sound', BURN_SOUND)], 1) if hit else (
                            0, source, x, source, 8 if ball.burst else 1, [], 0)
                if got != want:
                    raise AssertionError((source, target, row, speed, center, mode, got, want))
                counts['hit' if hit else mode if mode != 'live' else 'miss'] += 1
                if hit and source != target:
                    counts['native_view_requests'] += 1
        results[f'{source}->{target}'] = dict(counts)
    return results


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recovery', default='../PoP2-Mac-Code-Recovery')
    print(json.dumps(run_probe(parser.parse_args().recovery), indent=2))
