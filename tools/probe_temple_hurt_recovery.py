"""Probe original GenCtrl, SwordCtrl and OnAlert at the end of SEQS 94."""

import argparse
from itertools import product
import json
from pathlib import Path
import struct

from pop2.mac_resources import parse_resource_fork
from tools.probe_armed_consumption import NativeArmedBodies
from tools.probe_sword_ctrl import NativeSwordCtrl
from tools.reference_input_bank import InputBank


class NativeHurtRecovery(NativeSwordCtrl):
    RANGES = {**NativeArmedBodies.RANGES,
              6: NativeArmedBodies.RANGES[6] + ((0x2164, 0x2390),)}
    SUPPLIED = {**NativeArmedBodies.SUPPLIED, **NativeSwordCtrl.SUPPLIED}
    del SUPPLIED[6, 0x24bc]
    del SUPPLIED[6, 0x2592]


def run_probe(source):
    forks = source / 'resource_forks'
    program = parse_resource_fork((forks / 'Prince of Persia 2.bin').read_bytes())
    level = parse_resource_fork((forks / 'Prince.rsrc.bin').read_bytes())['LEVL'][2010]['data']
    if tuple(struct.unpack_from('>H', level, offset)[0]
             for offset in (0x2186, 0x218a, 0x21a4)) != (2, 11, 7):
        raise ValueError('The fixture requires the level-eleven Temple header')
    machine = NativeHurtRecovery(program)
    results = []
    for pose, mode, modifier in product((156, 157, 158, 174), (1, 4, 5, 9), (-2, 0)):
        machine.fixture(level, InputBank(modifier=modifier), pose, mode=mode, sequence=94, sword=1)
        for offset, value in ((-0x5040, 23), (-0x5048, 1), (-0x5052, 614), (-0x5050, 226),
                              (-0x5038, 8), (-0x5036, 12), (-0x5062, 2), (-0x508c, 2),
                              (-0x508a, 171), (-0x5082, 1), (-0x5076, 1),
                              (-0x5010, 1), (-0x501c, 0)):
            machine.put_word(offset, value)
        machine.results = {'cell': 9, 'distance': 75, 'target': 0}
        machine.call(6, 0x0560)
        sequences = [event[1] for event in machine.events if event[0] == 'sequence']
        expected = [75] if pose in (157, 158) and mode == 1 and modifier == -2 else []
        if sequences != expected:
            raise AssertionError((pose, mode, modifier, sequences, expected, machine.events))
        results.append(dict(pose=pose, mode=mode, ctrl=modifier, sequences=sequences,
                            controls=machine.bank().words(), services=dict(machine.services)))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    results = run_probe(args.source)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(results, indent=2) + '\n', encoding='ascii')
    print(f'{len(results)} original GenCtrl, SwordCtrl and OnAlert cases agree')


if __name__ == '__main__':
    main()
