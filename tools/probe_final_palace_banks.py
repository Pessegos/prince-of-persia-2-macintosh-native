"""Run the original palace's opponent bank paths on level 14's LEVL 2013.

Both directions use the original links and a room-6 kind-3 template. The
probe supplies the view, the cut direction and slot 0's live character
record. It runs side admission 6:2f4e, the below-threshold per-frame check
6:424c and the player-room transfer pass 6:4476. There are no stub services.
The Y=730 controls stop on entry to 6:30b0. FrameAdv and InitOpps' reload
of the transferred record are outside this probe.
"""

import argparse
from pathlib import Path
from struct import pack_into, unpack_from

from pop2.mac_resources import parse_resource_fork
from pop2.terrain import LevelMap
from tools.probe_side_room_records import NativeSideRecords, room_records, with_record


class NativePalaceBanks(NativeSideRecords):
    RANGES = {
        4: ((0x322a, 0x3262), (0x3ad6, 0x3aea), (0x4ac0, 0x4af4)),
        5: ((0x48b0, 0x48dc),),
        6: (*NativeSideRecords.RANGES[6], (0x3304, 0x344a), (0x424c, 0x4370),
            (0x4476, 0x4626), (0x46ca, 0x490e)),
        9: ((0x185a, 0x1886), (0x192e, 0x193a)),
    }

    def set_view(self, terrain, room):
        self.put_word(-0x4fc2, room)
        for side, offset in (('left', -0x4fc0), ('right', -0x4fbe)):
            linked = terrain.neighbor(room - 1, side)
            self.put_word(offset, 0 if linked is None else linked + 1)

    def set_crossing(self, room, destination, direction, x, y, column):
        self.put_word(-0x5098, -1)
        self.put_word(-0x4f94, direction)
        self.put_word(-0x4fc4, destination)
        self.put_word(-0x50bc, destination)
        slot = bytearray(62)
        fields = {2: direction - 1, 4: x, 6: y, 8: 6, 10: 40, 12: column,
                  14: 2, 16: 1, 22: room, 28: -1, 30: 3, 36: 12, 38: 4}
        for offset, value in fields.items():
            pack_into('>h', slot, offset, value)
        self.cpu.mem_write(self.A5 - 0x5208, bytes(slot))
        return slot


def run_probe(recovery):
    forks = Path(recovery) / 'resource_forks'
    prince = parse_resource_fork((forks / 'Prince.rsrc.bin').read_bytes())
    level = prince['LEVL'][2013]['data']
    assert unpack_from('>H', level, 0x2186) == (6,)
    assert unpack_from('>H', level, 0x218a) == (14,)
    terrain = LevelMap(level)
    template = next(record for record in room_records(level, 6) if record[12] == 3)
    program = parse_resource_fork((forks / 'Prince of Persia 2.bin').read_bytes())
    machine = NativePalaceBanks(program)
    cases = 0
    for room, side, far_x, x, column in ((8, 'left', 622, 196, -1), (7, 'right', 488, 727, 10)):
        destination = terrain.neighbor(room - 1, side) + 1
        assert (room, destination) in ((8, 7), (7, 8))
        assert not room_records(level, room) and not room_records(level, destination)
        direction = int(side == 'right')
        shift = 510 if side == 'left' else -510
        for kind in (3, 0):
            words = list(template)
            words[0], words[1], words[12] = 22, far_x, kind
            supplied_level = with_record(level, room, words)
            machine.reset(supplied_level)
            machine.set_view(terrain, destination)
            machine.call(6, 0x2f4e)
            result = machine.level_bytes(len(level))
            expected_x = [far_x + shift] if kind == 3 else []
            assert [record[1] for record in room_records(result, destination)] == expected_x
            assert len(room_records(result, room)) == (kind != 3)
            cases += 1

        words = list(template)
        words[0], words[1] = 22, x
        words[14:17] = (1, 2, 1) if side == 'left' else (1, 0, 3)
        supplied_level = with_record(level, room, words)
        for y in (340, 729, 730):
            machine.reset(supplied_level)
            machine.set_view(terrain, room)
            slot = machine.set_crossing(room, destination, direction, x, y, column)
            if y == 730:
                machine.call(6, 0x424c, stop=(6, 0x30b0))
            else:
                machine.call(6, 0x424c)
                assert machine.level_bytes(len(level)) == supplied_level
                assert machine.cpu.mem_read(machine.A5 - 0x5208, len(slot)) == slot
            cases += 1

        machine.reset(supplied_level)
        machine.set_view(terrain, room)
        machine.set_crossing(room, destination, direction, x, 340, column)
        machine.call(6, 0x4476)
        result = machine.level_bytes(len(level))
        assert not room_records(result, room)
        moved, = room_records(result, destination)
        assert (moved[1], moved[4:6], moved[14:18]) == (x + shift, (4, 12), (*words[14:17], 340))
        assert machine.word(-0x5040) == destination
        cases += 1
    return cases


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--recovery', default='../PoP2-Mac-Code-Recovery')
    print(f'{run_probe(parser.parse_args().recovery)} original palace bank cases passed')
