"""Execute final InitOpps typing/sequence and LoadFrame bank selection.

CheckLoadedOppSet, palette loading, Rnd and the room-11 sound are supplied endpoints.
FRAM/AFRM handles are supplied from preserved Kid/Guard resources. AnimChar,
Resource Manager loading, AI, combat and the full room-entry cycle are excluded.

With --swords, run the opponent sword branch on attack, sheathe and control
poses with the original Kid metadata and the ordinary sword SHAP dimensions.
Supply AddCharObj, MarkBufsForRect, SHAP size lookup and SectRect. Capture
the sword object request before AddCharObj. Native rasterization is excluded.
"""

import argparse
from itertools import product
from pathlib import Path
import struct

from PIL import Image

from pop2.animation_data import parse_frame_records
from pop2.combat_art import FinalCloneArtwork, GuardArtwork, sword_palette_for_level
from pop2.mac_resources import parse_resource_fork
from pop2.render_opening import decode_ctbl
from pop2.sequence_runtime import SequenceState
from tools.probe_level7_rules import NativeRules
from tools.probe_temple_sprite_bounds import LIBRARY, NativeTempleSpriteBounds


class NativeCloneFrames(NativeRules):
    RANGES = {6: ((0x2bca, 0x2c1c), (0x2d64, 0x2da0), (0x3972, 0x39f6)),
              4: ((0x2a8e, 0x2bac),)}
    SUPPLIED = {(3, 0x5278): 'check_loaded_opp_set', (5, 0x4d84): 'sound',
                (3, 0x508a): 'palette', (17, 0x6e06): 'rnd'}

    def dispatch(self, cpu, address, size, user):
        if address == self.address(3, 0x508a):
            stack = cpu.reg_read(self.registers['a7'])
            self.palettes.append(struct.unpack('>2h', cpu.mem_read(stack + 4, 4)))
        super().dispatch(cpu, address, size, user)


def run_probe(recovery):
    from unicorn.m68k_const import UC_M68K_REG_A3

    directory = Path(recovery) / 'resource_forks'
    program = parse_resource_fork((directory / 'Prince of Persia 2.bin').read_bytes())
    level = parse_resource_fork((directory / 'Prince.rsrc.bin').read_bytes())['LEVL'][2013]['data']
    kid = parse_resource_fork((directory / 'Kid.rsrc.bin').read_bytes())
    guard = parse_resource_fork((directory / 'Guard.rsrc.bin').read_bytes())
    if (len(level), struct.unpack_from('>h', level, 0x2186)[0],
            struct.unpack_from('>h', level, 0x21a4)[0]) != (18890, 6, 0):
        raise ValueError('Unexpected final LEVL header')
    machine = NativeCloneFrames(program)
    checked = 0
    for room, count, actor_type, sequence, pose in ((6, 4, 6, 2, 15),
                                                   (10, 1, 2, 77, 166),
                                                   (11, 1, 6, 197, 297)):
        offset = 0x20e6 + room * 0xc0
        if struct.unpack_from('>h', level, offset)[0] != count:
            raise ValueError('Unexpected final opponent bank count')
        for slot in range(count):
            machine.reset(level)
            machine.palettes = []
            record = machine.LEVEL + offset + 2 + slot * 38
            machine.cpu.reg_write(UC_M68K_REG_A3, record)
            machine.put_word(-0x4fc2, room)
            machine.call(6, 0x2bca, stop=(6, 0x2c1c))
            if machine.word(-0x504e) != actor_type:
                raise AssertionError((room, slot, 'actor', machine.word(-0x504e)))
            machine.call(6, 0x2d64, stop=(6, 0x2da0))
            selected = struct.unpack('>h', machine.cpu.mem_read(record + 8, 2))[0]
            if selected != sequence:
                raise AssertionError((room, slot, 'sequence', selected))
            data_address = 0xb1000
            for index, (global_offset, resource, kind, resource_id) in enumerate((
                    (-0x3472, kid, 'FRAM', 25001), (-0x3476, kid, 'AFRM', 25001),
                    (-0x347a, guard, 'FRAM', 750), (-0x347e, guard, 'AFRM', 750))):
                handle = 0xb0000 + index * 4
                data = resource[kind][resource_id]['data']
                machine.cpu.mem_write(machine.A5 + global_offset, struct.pack('>I', handle))
                machine.cpu.mem_write(handle, struct.pack('>I', data_address))
                machine.cpu.mem_write(data_address, data)
                data_address += len(data) + 16
            machine.put_word(-0x504c, pose)
            machine.call(4, 0x2a8e)
            source, resource_id, index = ((kid, 25001, pose) if actor_type == 6
                                         else (guard, 750, pose - 149))
            frame = source['FRAM'][resource_id]['data'][index * 10:(index + 1) * 10]
            attachment = struct.unpack_from('>h', frame, 2)[0]
            aframe = source['AFRM'][resource_id]['data'][attachment * 8:(attachment + 1) * 8]
            if (bytes(machine.cpu.mem_read(machine.A5 - 0x5212, 10)) != frame
                    or bytes(machine.cpu.mem_read(machine.A5 - 0x521a, 8)) != aframe):
                raise AssertionError((room, slot, 'frame bank'))
            if actor_type == 6:
                machine.call(6, 0x3972)
                if machine.palettes[-1] != (25008, 32):
                    raise AssertionError(('copy palette', machine.palettes))
            checked += 1
    return checked


class NativeCloneSword(NativeTempleSpriteBounds):
    RANGES = {
        **NativeTempleSpriteBounds.RANGES,
        3: (*NativeTempleSpriteBounds.RANGES[3], (0x09d2, 0x0a36), (0x0e14, 0x0e8c)),
        4: (*NativeTempleSpriteBounds.RANGES[4], (0x2bda, 0x2bfc), (0x4432, 0x4500)),
    }
    SUPPLIED = {(5, 0x19f8): 'mark_redraw'}

    def dispatch(self, cpu, address, size, user):
        if address != self.address(3, 0x0130):
            return super().dispatch(cpu, address, size, user)
        stack = cpu.reg_read(self.registers['a7'])
        destination, kind = struct.unpack('>Ih', cpu.mem_read(stack, 6))
        top, left, bottom, right = struct.unpack('>4h', cpu.mem_read(self.A5 - 0x34bc, 8))
        # 4:448a pads the rectangle one row above the first drawn pixel.
        bounds = left, top + 1, right - 1, bottom - 1
        self.sword = (kind, self.word(-0x34be), self.word(-0x34c0), bounds)
        cpu.reg_write(self.registers['a7'], stack + 4)
        cpu.reg_write(self.registers['pc'], destination)


def run_sword_probe(recovery):
    directory = Path(recovery) / 'resource_forks'
    program = parse_resource_fork((directory / 'Prince of Persia 2.bin').read_bytes())
    prince = parse_resource_fork((directory / 'Prince.rsrc.bin').read_bytes())
    kid = parse_resource_fork((directory / 'Kid.rsrc.bin').read_bytes())
    guard = parse_resource_fork((directory / 'Guard.rsrc.bin').read_bytes())
    level = prince['LEVL'][2013]['data']
    assert struct.unpack_from('>H', level, 0x2186) == (6,)
    assert struct.unpack_from('>H', level, 0x218a) == (14,)
    base, count = struct.unpack('>2H', prince['SHPL'][1000]['data'][:4])
    shapes = prince['SHAP']
    sizes = {i: struct.unpack_from('>hH', shapes[base + i]['data'], 4) for i in range(count)}
    frames, attachments = kid['FRAM'][25001]['data'], kid['AFRM'][25001]['data']
    swords = GuardArtwork(guard, shapes, base, sword_palette_for_level(prince, 6))
    art = FinalCloneArtwork(kid, parse_frame_records(frames),
                            struct.unpack_from('>H', kid['SHPL'][25001]['data'])[0],
                            decode_ctbl(kid['CTBL'][25008]['data']), swords)
    native = NativeCloneSword(program, frames, attachments, sizes)
    poses = (15, *range(151, 159), 170, 171, *range(233, 241), 133, 134, 48, 52, 297, 301)
    cases = drawn = 0
    for pose, facing, mode, armed in product(poses, (0, 1), (0, 5), (0, 1)):
        native.reset(level)
        native.sword = None
        native.cpu.mem_write(native.A5 - 0x4a98, struct.pack('>I', LIBRARY))
        native.cpu.reg_write(native.registers['a2'], 0xd8000)
        for offset, value in {0x504e: 6, 0x504c: pose, 0x5054: facing - 1,
                              0x5052: 547, 0x5050: 346, 0x5022: 0,
                              0x5046: 1, 0x503c: armed}.items():
            native.put_word(-offset, value)
        native.call(4, 0x2a8e)
        # Isolate the sword gate with the same loaded frame in both modes.
        native.put_word(-0x5022, mode)
        native.call(3, 0x0ac8)
        native.call(3, 0x09d2, stop=(3, 0x0a36))
        state = SequenceState(75, action=pose, target_x=340, facing=facing,
                              actor_type=6, sequence_mode=mode)
        weapon = art.draw(Image.new('RGBA', (510, 365)), state, 346, separate_sword=True)
        index = art.attachments[art.record(state).afrm_index][1]
        actual = None if weapon is None else (9, 0, index, weapon[1])
        assert native.sword == actual, (pose, facing, mode, armed, native.sword, actual)
        cases += 1
        drawn += weapon is not None
    return cases, drawn


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--recovery', default='../PoP2-Mac-Code-Recovery')
    parser.add_argument('--swords', action='store_true', help='Check the attack and sheathe attachments')
    args = parser.parse_args()
    if args.swords:
        cases, drawn = run_sword_probe(args.recovery)
        print(f'{cases} original opponent sword cases agree, including {drawn} drawn swords')
    else:
        print(f'{run_probe(args.recovery)} original final actor/sequence/frame-bank cases agree')
