"""Send Macintosh Space events after the level-13 Shadow fall and record retry."""

import argparse
import json
from pathlib import Path
import struct

from unicorn import UC_ERR_READ_UNMAPPED, UcError

from tools.probe_crossing_frame import KID, bank_records
from tools.probe_final_shadow_fall import sample
from tools.probe_temple_player_shadow import NativeTempleShadow, expect
from tools.probe_temple_shadow_body_loss import altar_bank_setup


LEFT_FRAMES = 50
SPACE_FRAMES = (51, 57, 90, 120)
LAST_FRAME = 240


class NativeTempleRetry(NativeTempleShadow):
    KEY_MAP, ERASE_RECT, LOOP_ENTRY = 0xa00030, 0xa00040, 0xa00050
    # Drawing and sound services in the outer loop and reload. The native
    # event handler, counters, retry branch and level map restore run below.
    DEVICE_CALLS = NativeTempleShadow.DEVICE_CALLS | {
        *((3, offset) for offset in (0x072e, 0x0fd0, 0x1958, 0x1a9c, 0x324e, 0x3330,
                                    0x4252, 0x433a, 0x448a, 0x44f0, 0x4f30, 0x4f6e, 0x58ae)),
        (5, 0x09e0), (5, 0x4f92), (5, 0x5122), (17, 0x4fe4),
    }
    RUN_MARKERS = {
        0x42338: 'cut_to_kid', 0x4236a: 'loaded_slot', 0x24918: 'retry_flag',
        0x24912: 'altar_veto', 0x2612a: 'consume_retry', 0x25c82: 'frameadv_result',
        0x25b16: 'restart_level', 0x357fa: 'load_level_map', 0x21922: 'restore_checkpoint',
        0x25cf4: 'set_kid_defaults', 0x25fbc: 'first_view',
    }
    live = False

    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [(address, address) for address in (
            cls.KEY_MAP, cls.ERASE_RECT, 0x247f4, 0x26100, 0x262e0, 0x11673a, *cls.RUN_MARKERS,
        )]

    def record(self, name, address, **fields):
        self.trace.append(dict(event=name, code=f'{address >> 16}:{address & 0xffff:04x}',
                               frame=self.frame, **sample(self), **fields))

    def hook(self, cpu, address, size, user):
        if not self.live:
            super().hook(cpu, address, size, user)
            return
        a7, d0, pc = self.registers
        if address == 0x255d2:  # Enable the original ReadKeyboard.
            return
        if address in (self.KEY_MAP, self.ERASE_RECT):
            sp = cpu.reg_read(a7)
            if address == self.KEY_MAP:
                # Macintosh KeyMap bit 123 (the Left arrow).
                keys = bytes(15) + bytes((8 if self.frame <= LEFT_FRAMES else 0,))
                cpu.mem_write(self.long(sp + 4), keys)
            cpu.reg_write(a7, sp + 8)
            cpu.reg_write(pc, self.long(sp))
            return
        if address == 0x26100:
            if self.frame == LAST_FRAME:
                self.record('end_of_observation', address)
                cpu.reg_write(pc, self.END)
            self.frame += 1
            return
        if address == 0x262e0:
            if self.frame in (23, 45, 49):
                self.record('frame', address, sequence=self.word(self.A5 + KID + 40),
                            altar_opponents=len(bank_records(self, self.level, 4)))
            return
        if address == 0x247f4:
            if cpu.reg_read(d0) & 0xffff == 0x20:
                self.record('space_decoded', address, time_remaining=self.word(self.A5 - 0x4fce))
            return
        if address == 0x11673a:
            sp = cpu.reg_read(a7)
            index = self.word(sp + 8)
            if index < 0 and self.word(self.A5 - 0x504e) == 2:
                self.record('invalid_shape', address, index=index)
                if self.allow_missing_shape:
                    # The diagnostic continuation supplies no extents for
                    # an invalid Birdhead shape. Leave every valid index native.
                    cpu.reg_write(d0, 0)
                    cpu.reg_write(a7, sp + 4)
                    cpu.reg_write(pc, self.long(sp))
            return
        if marker := self.RUN_MARKERS.get(address):
            fields = {}
            if marker == 'loaded_slot':
                fields = dict(loaded_actor=self.word(self.A5 - 0x504e),
                              loaded_room=self.word(self.A5 - 0x5040),
                              loaded_native_x=self.word(self.A5 - 0x5052))
            elif marker in ('frameadv_result', 'altar_veto'):
                fields = dict(result=cpu.reg_read(d0) & 0xffff)
            self.record(marker, address, **fields)
            if marker == 'first_view':
                cpu.reg_write(pc, self.END)
            return
        super().hook(cpu, address, size, user)

    def trap(self, cpu, number, user):
        a7, d0, pc = self.registers
        address = cpu.reg_read(pc)
        opcode = self.word(address) & 0xffff
        if not self.live or number != 10 or opcode not in (0xa975, 0xa032, 0xa9b4, 0xa970, 0xa01c, 0xa924):
            super().trap(cpu, number, user)
            return
        sp = cpu.reg_read(a7)
        ticks = 2000 + 5 * self.frame
        if opcode == 0xa975:  # TickCount
            cpu.mem_write(sp, struct.pack('>I', ticks))
        elif opcode == 0xa01c:  # FreeMem; keep the graphics cache unpurged.
            cpu.reg_write(d0, 0x100000)
        elif opcode == 0xa924:  # FrontWindow; no host windows.
            cpu.mem_write(sp, bytes(4))
        elif opcode == 0xa970:  # GetNextEvent: write the original EventRecord.
            key = self.frame in SPACE_FRAMES and self.last_key != self.frame
            if key:
                self.last_key = self.frame
                self.record('space_event', address, event_mask=self.word(sp + 4))
            cpu.mem_write(self.long(sp), struct.pack('>HIIhhH', 3 if key else 0,
                          0x3120 if key else 0, ticks, 0, 0, 0))
            cpu.mem_write(sp + 6, bytes((int(key), 0)))
            cpu.reg_write(a7, sp + 6)
        # FlushEvents and SystemTask are inert in this standalone event queue.
        cpu.reg_write(pc, address + 2)

    def retry(self, level, *, allow_missing_shape):
        self.level, self.allow_missing_shape = level, allow_missing_shape
        self.live, self.frame, self.last_key, self.trace = True, 0, None, []
        # Active play and campaign, clock just under 60 minutes, and the
        # early story cutscene already accounted for in this level-13 setup.
        for offset, value in ((-0x5000, -1), (-0x4faa, 1), (-0x4fce, 60), (-0x4fc6, 719),
                              (-0x27d2, 1), (-0x53b0, -1)):
            self.write_word(offset, value)
        self.write_long(-0x1f68, self.KEY_MAP)
        self.write_long(-0x1f64, self.ERASE_RECT)
        # The fixture initially used the resource bytes as its live map.
        # Reloading gets the immutable original in a distinct handle.
        del self.handles['LEVL', 2012, None]
        cpu = self.cpu
        prologue = bytes(cpu.mem_read(0x25aea, 8))  # RestartGame LINK and MOVEM.
        cpu.mem_write(self.LOOP_ENTRY, prologue + b'\x4e\xf9' + struct.pack('>I', 0x25c7e))
        a7, _, pc = self.registers
        cpu.mem_write(self.STACK, struct.pack('>Ih', self.END, 13))
        cpu.reg_write(a7, self.STACK)
        try:
            cpu.emu_start(self.LOOP_ENTRY, self.END, count=25_000_000)
        except UcError as error:
            if (allow_missing_shape or error.errno != UC_ERR_READ_UNMAPPED
                    or cpu.reg_read(pc) != 0x11676e or self.trace[-1]['event'] != 'invalid_shape'):
                raise
            self.record('unmapped_shape_read', cpu.reg_read(pc))
        else:
            if cpu.reg_read(pc) != self.END:
                raise RuntimeError(self.failure or f'Instruction budget exceeded at {cpu.reg_read(pc):#x}')
        return self.trace


def trial(program, banks, occupants, checkpointed, *, allow_missing_shape=False):
    sim, level, checkpoint = altar_bank_setup(program, banks, occupants, checkpointed,
                                               simulation=NativeTempleRetry)
    events = sim.retry(level, allow_missing_shape=allow_missing_shape)
    by_name = {event['event']: event for event in events}
    frames = {event['frame']: event for event in events if event['event'] == 'frame'}
    decoded = [event for event in events if event['event'] == 'space_decoded']
    assert [event['frame'] for event in decoded] == [event['frame'] for event in events
                                                      if event['event'] == 'space_event']
    expect(frames[23], view=4, room=4, actor=1, life=4, altar_opponents=5)
    expect(frames[45], view=4, room=0, actor=1, life=0, method=3)
    expect(by_name['cut_to_kid'], frame=49, view=4, room=0, actor=1, life=0, capacity=4, method=3)
    assert sim.long(sim.A5 - 0x5018) == checkpoint
    if occupants == 4:
        expect(by_name['loaded_slot'], loaded_actor=0, loaded_room=4, loaded_native_x=883)
        expect(frames[49], view=29, room=29, actor=0, life=0, sequence=213)
        assert [event['frame'] for event in decoded] == [51, 57]
        expect(decoded[0], actor=0, view=29, alive=1, life=0, capacity=4, method=3)
        expect(decoded[1], actor=0, view=29, alive=7, life=0, capacity=4, method=3)
        expect(by_name['retry_flag'], frame=57)
        expect(by_name['frameadv_result'], frame=57, result=13)
        for name in ('consume_retry', 'restart_level', 'load_level_map', 'restore_checkpoint', 'set_kid_defaults'):
            expect(by_name[name], frame=57)
        room, x = (32, 471) if checkpointed else (3, 214)
        expect(by_name['first_view'], view=room, room=room, row=1, x=x, actor=0, alive=-1,
               life=12, capacity=12)
    else:
        expect(by_name['loaded_slot'], loaded_actor=2, loaded_room=4, loaded_native_x=275)
        expect(frames[49], view=4, room=4, actor=2, life=0, sequence=230)
        assert [event['frame'] for event in decoded] == list(SPACE_FRAMES if allow_missing_shape else (51,))
        assert not {'retry_flag', 'first_view', 'altar_veto'} & by_name.keys()
        for event in decoded:
            expect(event, actor=2, view=4, alive=0, life=0, capacity=4, method=3)
            assert event['time_remaining'] > 0
        if allow_missing_shape:
            expect(by_name['end_of_observation'], frame=LAST_FRAME, actor=2, alive=0, life=0)
        else:
            expect(by_name['invalid_shape'], frame=52, index=-41)
            expect(by_name['unmapped_shape_read'], code='17:676e', frame=52)
    return dict(occupants=occupants, checkpoint=checkpointed, missing_shape_shim=allow_missing_shape,
                accepted='retry_flag' in by_name, blocked='unmapped_shape_read' in by_name, events=events)


def run(source):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    return [trial(program, banks, occupants, checkpoint, allow_missing_shape=shim)
            for occupants, shim in ((4, False), (5, False), (5, True)) for checkpoint in (False, True)]


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
