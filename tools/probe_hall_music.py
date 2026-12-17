"""Bound the Macintosh Hall callers and their direct music requests.

Supply a Hall table, UI, name acceptance, file and playback endpoints.
No Macintosh window, sound conversion, mixer or resource writes are involved.
"""

import argparse
from itertools import product
from pathlib import Path
import struct

from pop2.mac_resources import parse_resource_fork
from tools.probe_level7_rules import NativeRules


class NativeHall(NativeRules):
    RANGES = {
        2: ((0x1f2c, 0x2090), (0x28c2, 0x29ca), (0x4734, 0x473a)),
        5: ((0x5252, 0x527e),),
    }
    SUPPLIED = {
        (2, 0x275c): 'init', (2, 0x0ab4): 'prepare', (2, 0x3968): 'window',
        (2, 0x20f4): 'draw', (2, 0x0746): 'show', (2, 0x2220): 'name',
        (2, 0x20a6): 'row', (2, 0x0546): 'text', (2, 0x29de): 'write',
        (2, 0x07da): 'hide', (2, 0x0852): 'close', (2, 0x38d2): 'restore',
        (17, 0x4cf4): 'begin', (17, 0x6dd6): 'fill', (17, 0x4d4a): 'end',
        (17, 0x4fe4): 'copy', (17, 0x31f2): 'wait', (17, 0x321e): 'input',
        (16, 0x201e): 'play', (16, 0x2200): 'reset_slot',
    }
    # Toolbox traps supplied by consuming their stack arguments.
    TRAPS = {0xa939: 6, 0xa93a: 6, 0xa938: 2, 0xa01f: 0, 0xa8a9: 8}
    TABLE = 0xb0000

    def dispatch(self, cpu, address, size, user):
        target = divmod(address - self.CODE_BASE, 0x10000)
        service = self.SUPPLIED.get(target)
        if target == (5, 0x5252):
            service = 'reset'
        sp = cpu.reg_read(self.registers['a7'])
        if service:
            args = cpu.mem_read(sp + 4, 8)
            if service == 'init':
                minutes, position = struct.unpack_from('>hI', args)
                cpu.mem_write(position, b'\x00\x00')
                self.events.append(('init', minutes))
            elif service == 'play':
                self.events.append(('play', *struct.unpack('>hhI', args)))
            elif service == 'wait':
                self.events.append(('wait', *struct.unpack_from('>hh', args)))
            elif service in ('reset', 'reset_slot'):
                self.events.append((service, struct.unpack_from('>h', args)[0]))
            elif service in ('draw', 'name', 'write', 'input'):
                self.events.append((service,))
        elif target[0] == 2 and any(lo <= target[1] <= hi for lo, hi in self.RANGES[2]):
            trap = struct.unpack('>H', cpu.mem_read(address, 2))[0]
            if trap in self.TRAPS:
                cpu.reg_write(self.registers['a7'], sp + self.TRAPS[trap])
                cpu.reg_write(self.registers['pc'], address + 2)
                return
        super().dispatch(cpu, address, size, user)
        if service == 'init' and self.count is not None:
            cpu.reg_write(self.registers['d0'], self.TABLE)
        elif service == 'name':
            cpu.reg_write(self.registers['d0'], int(self.accept))

    def observe(self, victory, option, count, slot):
        """Option supplies name acceptance on victory or the ShowHallOfFame flag."""
        self.reset(bytes(2))
        self.events = []
        self.count, self.accept = count, option
        self.cpu.mem_write(self.TABLE, struct.pack('>H', count or 0) + bytes(150))
        self.put_word(-0x524a, 0)
        self.put_word(-0x5326, 0)
        self.put_word(-0x40a0 + 8 * 180 + 4, slot)
        if victory:
            self.call(2, 0x1f2c, (40,))
        elif option:
            self.call(2, 0x28c2, (1,))
        else:
            # Also exercise a real ShowHallOfFame(0) call site.
            self.call(2, 0x4734, stop=(2, 0x473c))
        return self.events


def run_probe(recovery):
    path = Path(recovery) / 'resource_forks' / 'Prince of Persia 2.bin'
    machine = NativeHall(parse_resource_fork(path.read_bytes()))
    checked = 0
    for victory, option, slot in product((False, True), (0, 1), (-1, 0, 23)):
        for count in ((None, 1, 5) if victory else (None, 0, 1, 5)):
            expected = [('init', 40 if victory else 0)]
            if count is not None and (victory or count or option):
                if victory:
                    expected.extend([('draw',), ('name',)])
                    if option:
                        expected.extend([('write',), ('wait', 0, 900)])
                else:
                    expected.extend([('play', -1, 9932, 0), ('draw',),
                                     ('input',) if option else ('wait', 0, 900)])
                expected.append(('reset', 180))
                if slot > 0:
                    expected.append(('reset_slot', slot))
            observed = machine.observe(victory, option, count, slot)
            if observed != expected:
                raise AssertionError((victory, option, count, slot, expected, observed))
            checked += 1
    return checked


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--recovery', default='../PoP2-Mac-Code-Recovery')
    args = parser.parse_args()
    print(f'{run_probe(args.recovery)} original Hall music and wait cases agree')
