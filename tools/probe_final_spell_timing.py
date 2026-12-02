"""Compare NIS 5 playback with the original animation and palette code.

Runs 16:0366/08ee on Happy SCRP 31002 and calls 15:09fa on redraws as
16:13ee does. The callback runs real SetNISCTAB and SetColors, including
the blocking fade. Supplied endpoints are a virtual TickCount, Toolbox
SetRect and handle operations, palette upload, shape mirroring and sound
playback/status. Sound durations are supplied in ticks. The probe compares
palette colors and timing, with rasterization and sound hardware excluded.
"""

import argparse
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from pop2.audio import scene_sound_key
from pop2.intro import MAC_TICKS_PER_SECOND, IntroPlayer, palette_colors
from pop2.mac_resources import parse_resource_fork
from tools.extract_intro import recover_final_spell
from tools.probe_level7_rules import NativeRules


ANIMATION, VTABLE = 0xb0000, 0xb0300
SCRIPT_HANDLE, SCRIPT = 0xb0400, 0xb0500
SOURCE_HANDLE, SOURCE = 0xb4000, 0xb4010
DISPLAY_HANDLE, DISPLAY = 0xb4400, 0xb4410
EFFECT_LENGTHS = {10055: 208, 30500: 178}


class NativeSpell(NativeRules):
    INSTRUCTION_BUDGET = 3_000_000  # The blocking fade reprocesses all 223 colors.
    RANGES = {
        15: ((0x09fa, 0x0b18), (0x24a0, 0x26f0)),
        16: ((0x0366, 0x0477), (0x08ee, 0x0add), (0x0f34, 0x0f59)),
        17: ((0x02de, 0x06cb), (0x0ab6, 0x0bf9)),
        19: ((0x4b88, 0x4c4d),),
    }
    SUPPLIED = {
        (15, 0x047a): 'mirror',
        (16, 0x201e): 'script_sound',
        (16, 0x2396): 'callback_sound',
        (16, 0x25b0): 'sound_on',
    }

    def setup(self, script, palette, layers):
        self.reset(b'')
        self.tick = self.redraws = self.steps = 0
        self.events = []
        self.effect_ends = {}
        self.fade_colors = {}
        self.in_fade = False
        self.colors = palette_colors(palette)
        for address, value in ((ANIMATION, VTABLE), (ANIMATION + 0x12, SCRIPT_HANDLE),
                               (ANIMATION + 0x22, layers), (SCRIPT_HANDLE, SCRIPT),
                               (VTABLE + 0x28, self.address(16, 0x08ee)),
                               (VTABLE + 0x4c, self.address(16, 0x0f34)),
                               (self.A5 - 0x2450, SOURCE_HANDLE),
                               (self.A5 - 0x5342, DISPLAY_HANDLE),
                               (self.A5 - 0x5242, DISPLAY_HANDLE),
                               (SOURCE_HANDLE, SOURCE), (DISPLAY_HANDLE, DISPLAY)):
            self.cpu.mem_write(address, struct.pack('>I', value))
        self.cpu.mem_write(ANIMATION + 8, struct.pack('>3h', 1, 1, 3))
        self.cpu.mem_write(SCRIPT, script)
        self.cpu.mem_write(SOURCE, palette)
        self.cpu.mem_write(DISPLAY + 6, struct.pack('>H', 255))

    def dispatch(self, cpu, address, size, user):
        sp_reg, pc = self.registers['a7'], self.registers['pc']
        sp = cpu.reg_read(sp_reg)
        segment, offset = divmod(address - self.CODE_BASE, 0x10000)
        if (segment, offset) == (17, 0x0ab6):
            self.in_fade = True
        if (segment, offset) == (17, 0x0694) and self.in_fade:
            # TickCount returns its value before the fixture advances it.
            self.fade_colors[self.tick - 1] = self.display_palette()
        if (segment, offset) == (17, 0x02de) and self.in_callback:
            handle, flags, percent, denominator = struct.unpack('>I3h', cpu.mem_read(sp + 4, 10))
            if handle != SOURCE_HANDLE or flags != 39 or denominator != 100:
                # The last fade write uses the equivalent factor 1/1.
                if (handle, flags, percent, denominator) != (SOURCE_HANDLE, 39, 1, 1):
                    raise AssertionError((handle, flags, percent, denominator))
        if segment in self.RANGES:
            opcode, = struct.unpack('>H', cpu.mem_read(address, 2))
            if opcode in (0xa029, 0xa02a, 0xa049, 0xa8a7, 0xa975, 0xaa9a):
                if opcode == 0xa8a7:  # SetRect, four supplied zero arguments
                    pointer, = struct.unpack('>I', cpu.mem_read(sp + 8, 4))
                    cpu.mem_write(pointer, bytes(8))
                    cpu.reg_write(sp_reg, sp + 12)
                elif opcode == 0xa975:
                    cpu.mem_write(sp, struct.pack('>I', self.tick))
                    self.tick += 1
                elif opcode == 0xaa9a:  # SetEntries; the source table is in memory.
                    cpu.reg_write(sp_reg, sp + 14)
                cpu.reg_write(pc, address + 2)
                return
        service = self.SUPPLIED.get((segment, offset))
        if service in ('script_sound', 'callback_sound', 'sound_on'):
            if service == 'script_sound':
                cue, bank = struct.unpack('>hI', cpu.mem_read(sp + 6, 6))
            else:
                cue, bank = struct.unpack('>2h', cpu.mem_read(sp + 4, 4))
            if service != 'sound_on':
                self.events.append(('sound', cue, bank, self.tick, self.steps))
                if cue in EFFECT_LENGTHS:
                    self.effect_ends[cue] = self.tick + EFFECT_LENGTHS[cue]
            super().dispatch(cpu, address, size, user)
            if service == 'sound_on':
                cpu.reg_write(self.registers['d0'], int(self.tick < self.effect_ends.get(cue, 0)))
            return
        super().dispatch(cpu, address, size, user)

    def display_palette(self):
        return {index: tuple(value >> 8 for value in struct.unpack(
                '>3H', self.cpu.mem_read(DISPLAY + 10 + 8 * index, 6))) for index in self.colors}

    def animation(self):
        for step in range(1, 80):
            self.steps = step
            self.in_callback = False
            redraw = self.call(16, 0x0366, arg_bytes=struct.pack('>2I', ANIMATION, self.tick))
            if redraw:
                self.redraws += 1
                self.in_callback = True
                start = self.tick
                # 16:13ee-13f8 passes the running redraw count plus one.
                self.call(15, 0x09fa, (self.redraws,))
                if self.tick != start:
                    self.in_fade = False
                    # TickCount advances in the supplied trap after recording
                    # its value, so the final polling call adds one tick.
                    self.tick -= 1
                    self.events.append(('fade', 100, start, step, self.tick - start))
                elif self.redraws >= 47:
                    self.events.append(('palette', start, step, self.display_palette()))
            if not struct.unpack('>H', self.cpu.mem_read(ANIMATION + 8, 2))[0]:
                if step != 79:
                    raise AssertionError(('unexpected script end', step))
                break
            deadline, = struct.unpack('>I', self.cpu.mem_read(ANIMATION + 0x0e, 4))
            self.tick = max(self.tick, deadline)
        else:
            raise AssertionError('The native script did not terminate')
        return self.events


def run_probe(source):
    program, nis, happy = [(source / name).read_bytes() for name in (
        'Prince of Persia 2.bin', 'NIS.rsrc.bin', 'Happy.rsrc.bin')]
    resources = parse_resource_fork(happy)
    layers, script = struct.unpack_from('>2h', resources['ANI '][31002]['data'], 8)
    palette = resources['CTBL'][31001]['data']
    native = NativeSpell(parse_resource_fork(program))
    native.setup(resources['SCRP'][script]['data'], palette, layers)
    expected = native.animation()
    actual = []
    operations = recover_final_spell(program, nis, happy)
    audio = {scene_sound_key(item['args'][0], item['args'][1]): {'duration': 0.01}
             for item in operations if item['op'] == 'sound'}
    audio.update({scene_sound_key(cue, 1): {'duration': ticks / MAC_TICKS_PER_SECOND}
                  for cue, ticks in EFFECT_LENGTHS.items()})

    class Playback(IntroPlayer):
        def draw_shape(self, *args):
            pass

        def execute(self, op, args):
            before = self.time
            super().execute(op, args)
            tick = round(before * MAC_TICKS_PER_SECOND)
            if op == 'fade':
                actual.append(('fade', 100, tick,
                               round((self.wait_until - before) * MAC_TICKS_PER_SECOND)))
            if op == 'brightness':
                actual.append(('palette', tick, {index: self.palette[index] for index in native.colors}))

        def sound(self, cue, bank):
            super().sound(cue, bank)
            if cue != 31030:
                actual.append(('sound', cue, bank, round(self.time * MAC_TICKS_PER_SECOND)))

    player = Playback(SimpleNamespace(
        program={'kind': 'final_spell', 'operations': operations, 'audio': audio},
        palettes={1031001: native.colors}, shapes={}))
    room_wait = []
    player.code_hooks[9] = lambda: room_wait.append(round(player.time * MAC_TICKS_PER_SECOND))
    for tick, colors in native.fade_colors.items():
        player.advance(tick / MAC_TICKS_PER_SECOND - player.time)
        if any(player.palette[index] != color for index, color in colors.items()):
            raise AssertionError(('fade palette', tick))
    player.advance(20)
    matching = []
    for event in expected:
        if event[0] == 'palette':
            matching.append((event[0], event[1], event[3]))
        elif event[0] == 'fade':
            matching.append((*event[:3], event[4]))
        else:
            matching.append(event[:4])

    def time_and_kind(event):
        return (event[3] if event[0] == 'sound' else event[2] if event[0] == 'fade' else event[1],
                event[0])

    # A palette write and a sound on the same tick share the frame's deadline.
    matching.sort(key=time_and_kind)
    actual.sort(key=time_and_kind)
    if matching != actual:
        for a, b in zip(matching, actual):
            if a != b:
                raise AssertionError((str(a)[:180], str(b)[:180]))
        raise AssertionError((len(matching), len(actual)))
    # Native 9:1afe waits for effect 30500 after NIS 5 leaves the view black.
    gameplay_tick = max(native.tick, native.effect_ends[30500])
    if (room_wait != [native.tick] or not player.done
            or round(player.time * MAC_TICKS_PER_SECOND) != gameplay_tick):
        raise AssertionError(('gameplay', native.tick, room_wait, gameplay_tick, player.time))
    return {'redraws': native.redraws, 'fade_samples': len(native.fade_colors),
            'blackout_tick': native.tick, 'gameplay_tick': gameplay_tick, 'events': [
        event[:3] if event[0] == 'palette' else event for event in expected]}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    print(json.dumps(run_probe(args.source), indent=2))
