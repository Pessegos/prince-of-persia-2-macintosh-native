"""Sparse changes to a room's drawing, without pictures or world objects."""

from array import array
from bisect import bisect_right
from itertools import chain
from struct import Struct


MARK = Struct('<IH')  # Level-relative tick and length in bytes.
ROOM = Struct('<BHB7B')
MAX_MARKS = 32_768
MAX_SCENERY = 2 * 1024 * 1024


def pack_room(key):
    """Keep only LevelRenderer.room_key's small indices into local artwork."""
    room, frame, loose, pressure, fallen, blades, wobble, alternate, plates, redrawn = key
    slots = blades[:1] == ('slots',)
    if slots:
        blades = blades[1]
    parts = (loose.encode('ascii'), bytes(pressure), bytes(sorted(fallen)),
             bytes(i + 1 for i in blades), bytes(chain.from_iterable(sorted(wobble))),
             bytes(plates), bytes(chain.from_iterable(sorted(redrawn))))
    header = ROOM.pack(room, frame, int(alternate) | (2 if slots else 0), *map(len, parts))
    return header + b''.join(parts)


def unpack_room(data):
    if len(data) < ROOM.size:
        raise ValueError('Missing room drawing')
    room, frame, flags, *sizes = ROOM.unpack_from(data)
    if (room >= 32 or flags > 3 or ROOM.size + sum(sizes) != len(data)
            or sizes[4] % 2 or sizes[6] % 2):
        raise ValueError('Invalid room drawing')
    parts = []
    start = ROOM.size
    for size in sizes:
        parts.append(data[start:start + size])
        start += size
    loose, pressure, fallen, blades, wobble, plates, redrawn = parts
    if (loose and not loose.isdigit() or max(pressure + plates, default=0) > 92
            or max(fallen + wobble[::2], default=0) > 9 or max(wobble[1::2], default=0) > 2
            or max(redrawn[::2], default=0) > 31 or max(redrawn[1::2], default=0) > 29):
        raise ValueError('Invalid scenery state')
    scythes = tuple(i - 1 for i in blades)
    return (room, frame, loose.decode('ascii'), tuple(pressure), frozenset(fallen),
            ('slots', scythes) if flags & 2 else scythes, frozenset(zip(wobble[::2], wobble[1::2])),
            bool(flags & 1), tuple(plates), frozenset(zip(redrawn[::2], redrawn[1::2])))


class Scenery:
    def __init__(self):
        self.ticks = array('I')
        self.values = []
        self.last = None

    def observe(self, scene, tick):
        if scene.game.caverns is None:
            return 0
        # room_key is a read. enter_room and room would alter the live level.
        key = scene.level_renderer.room_key(scene.room_id, scene.game.caverns)
        if key == self.last:
            return 0
        data = pack_room(key)
        self.last = key
        self.ticks.append(tick)
        self.values.append(data)
        return MARK.size + len(data)

    def at(self, tick):
        index = bisect_right(self.ticks, tick) - 1
        return self.values[index] if index >= 0 else None

    def write(self, data):
        for tick, drawing in zip(self.ticks, self.values):
            data.extend(MARK.pack(tick, len(drawing)))
            data.extend(drawing)

    def read(self, data, offset, count, section, *, cooperate=None):
        for _ in range(count):
            if offset + MARK.size > len(data):
                raise ValueError('Missing scenery change')
            tick, size = MARK.unpack_from(data, offset)
            offset += MARK.size
            drawing = data[offset:offset + size]
            offset += size
            frame = section.pose_at(tick)
            if (not frame or len(drawing) != size or self.ticks and tick <= self.ticks[-1]
                    or unpack_room(drawing)[0] != frame.room):
                raise ValueError('Invalid scenery change')
            self.values.append(drawing)
            self.ticks.append(tick)
            if cooperate and len(self.ticks) % 128 == 0:
                cooperate()
        return offset
