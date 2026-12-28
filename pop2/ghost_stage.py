"""Indexed drawing and sound cues for Watch route. No images or live objects.

Each packet stands alone, so a seek needs neither simulation nor a scan
from the beginning. All drawing values are bounded integers. An old save
can have a prefix with no packets, and a race only needs the pose stream.
"""

from array import array
from bisect import bisect_left
from struct import Struct

from pop2.ghost_sound import MAX_CUES, valid_event


MAX_STAGE = 32 * 1024 * 1024
MAX_PACKET = 8192
LENGTH = Struct('<I')
PACKET = Struct('<IH')  # sample index, bytes
GROUP = Struct('<BB')   # drawing type, number of rows
# Sequence ID, action, X, Y, facing, animation, actor, mode, hit spark.
STATE = 'hHhhBbbbB'

# Append only within this revision. One tag per nonempty group, never
# arbitrary attributes, Python objects, resource paths or drawing code.
LAYOUT = {
    'player': STATE + 'hhbbbhB',  # action used for drawing, X, room, row, sag, flash, flags
    'adjusted': 'HhhB',  # descent or crushing pose, X, Y, height
    'guard': STATE + 'bbhhhB',  # row, sag, flame piece, neck X/Y, palette
    'exit_y': 'h',
    'roof': 'BBBB',  # ship, waves, curtain, glass + 1
    'splash': 'BhBB',
    'desert': 'BBBI6B',
    'torch': 'BBH',
    'potion': 'BBH',
    'item': 'BBHH',
    'loose': 'BBHH',
    'contact': 'BBH',
    'falling': 'bBbhhb',
    'gate': 'BBH',
    'spike': 'BBH',
    'scythe': 'BBH',
    'dart': 'Bhhbhh',
    'pool': 'BBH',
    'bubble': 'BB5h',
    'plank': 'BB',
    'carpet': 'HB',
    'rock': '8h',
    'trapdoor': '5h',
    'flame': 'H',
    'palace': 'BBH',
    'magic': 'BBHh',  # shadow, flash, palette and life when the flame was drawn
    'body': STATE + 'b',
    'crushed': STATE + 'b',
    'shadow': STATE + 'bH',
    'jinnee': STATE + 'b',
    'fireball': 'hhbBB',
    'marks': '4h',
    'sound': 'BHi',
    'footing': 'hhhBBhHBhH',
    'thud': '4hBBbB',
    'shake': 'BBb',
    'meters': 'BBB',  # displayed life and capacity, opponent in half bottles
}
TABLE = tuple((name, Struct('<' + layout)) for name, layout in LAYOUT.items())
TAGS = {name: tag for tag, (name, _) in enumerate(TABLE)}
ACTORS = frozenset(('player', 'guard', 'body', 'shadow', 'crushed', 'jinnee'))
SINGLE = (ACTORS - {'guard'}) | {'adjusted', 'exit_y', 'roof', 'desert', 'carpet', 'flame',
                                  'magic', 'fireball', 'footing', 'meters'}
LIMITS = {'guard': 32, 'rock': 30, 'thud': 64, 'sound': 34}

DOS_INK = 1
WALL_SLIP = 2
SERPENT = 4
AMBIENCE = 8
FALLING = 16
ON_LEDGE = 32
HEADS = 64
ARMED = 128
NO_NECK = -32768
NO_PIECE = -32768


def words(groups, name):
    return {(r, c): value for r, c, value in groups.get(name, ())}


def tiles(groups, name):
    return {(r, c): (kind, value) for r, c, kind, value in groups.get(name, ())}


def puffs():
    from pop2.cavern_ambience import SHUT_PUFF, SLAM_PUFF, TILE_PUFF

    return SHUT_PUFF, SLAM_PUFF, TILE_PUFF


def valid_meters(life, capacity, halves):
    return 0 <= life <= capacity <= 12 and 0 <= halves <= 240 and (capacity > 0 or halves == 0)


def check_rows(name, rows):
    if name in ACTORS:
        for row in rows:
            if (not -1536 <= row[2] <= 2048 or not -1536 <= row[3] <= 2048
                    or row[4] > 1 or not 0 <= row[6] < 32):
                raise ValueError('Invalid replay actor')
        if name == 'player' and (not 0 <= rows[0][11] < 32 or not -1 <= rows[0][12] <= 3):
            raise ValueError('Invalid replay position')
    elif name == 'rock':
        # A strip is repeated from X up to the unsigned wall anchor.
        if any(not -1024 <= r[0] <= 1536 or not 0 <= r[7] <= 1536 for r in rows):
            raise ValueError('Invalid replay wall')
    elif name == 'sound' and not all(valid_event(*r) for r in rows):
        raise ValueError('Invalid replay sound')
    elif name == 'meters' and not valid_meters(*rows[0]):
        raise ValueError('Invalid replay health')
    elif name == 'thud' and any(r[4] > 2 or not -1024 <= r[0] <= r[1] <= 1536 for r in rows):
        raise ValueError('Invalid replay dust')


def pack(groups):
    packet = bytearray()
    for name, rows in groups.items():
        if not rows:
            continue
        tag = TAGS[name]
        fmt = TABLE[tag][1]
        if len(rows) > (1 if name in SINGLE else LIMITS.get(name, 255)):
            raise ValueError('Too many replay objects')
        check_rows(name, rows)
        packet.extend(GROUP.pack(tag, len(rows)))
        for row in rows:
            packet.extend(fmt.pack(*row))
    if len(packet) > MAX_PACKET:
        raise ValueError('Replay picture too large')
    return packet


def unpack(data, start, end, *, indexing=False):
    groups = {}
    while start < end:
        if start + GROUP.size > end:
            raise ValueError('Missing replay group')
        tag, count = GROUP.unpack_from(data, start)
        start += GROUP.size
        if tag >= len(TABLE) or not count:
            raise ValueError('Invalid replay group')
        name, fmt = TABLE[tag]
        stop = start + count * fmt.size
        if name in groups or stop > end or count > (1 if name in SINGLE else LIMITS.get(name, 255)):
            raise ValueError('Invalid replay group size')
        if indexing and name not in ACTORS and name not in ('sound', 'rock', 'thud', 'meters'):
            groups[name] = None
        else:
            rows = list(fmt.iter_unpack(memoryview(data)[start:stop]))
            if indexing:
                check_rows(name, rows)
            groups[name] = rows
        start = stop
    if 'player' not in groups:
        raise ValueError('Missing replay actor')
    return groups


class Stage:
    def __init__(self):
        self.data = bytearray()
        self.samples = array('I')
        self.offsets = array('I')
        self.sounds = []
        self.cue_count = 0

    def append(self, index, groups, remaining):
        packet = pack(groups)
        size = len(packet) + PACKET.size
        if size > remaining:
            return 0
        self.samples.append(index)
        self.offsets.append(len(self.data))
        self.data.extend(PACKET.pack(index, len(packet)))
        self.data.extend(packet)
        if groups.get('sound'):
            self.sounds.append((index, tuple(groups['sound'])))
            self.cue_count += len(groups['sound'])
        return size

    def at(self, index):
        i = bisect_left(self.samples, index)
        if i >= len(self.samples) or self.samples[i] != index:
            return None
        offset = self.offsets[i]
        _, size = PACKET.unpack_from(self.data, offset)
        start = offset + PACKET.size
        return unpack(self.data, start, start + size)

    def write(self, data):
        data.extend(LENGTH.pack(len(self.data)))
        data.extend(self.data)

    def read(self, data, offset, count, remaining, cues=MAX_CUES, *, cooperate=None):
        if offset + LENGTH.size > len(data):
            raise ValueError('Missing replay stage')
        size, = LENGTH.unpack_from(data, offset)
        offset += LENGTH.size
        end = offset + size
        if size > remaining or end > len(data):
            raise ValueError('Invalid replay stage size')
        self.data = bytearray(memoryview(data)[offset:end])
        pos = 0
        while pos < size:
            if pos + PACKET.size > size:
                raise ValueError('Missing replay picture')
            index, length = PACKET.unpack_from(self.data, pos)
            start = pos + PACKET.size
            if (index >= count or self.samples and index <= self.samples[-1]
                    or length > MAX_PACKET or start + length > size):
                raise ValueError('Invalid replay picture')
            groups = unpack(self.data, start, start + length, indexing=True)
            self.samples.append(index)
            self.offsets.append(pos)
            if 'sound' in groups:
                self.cue_count += len(groups['sound'])
                if self.cue_count > cues:
                    raise ValueError('Too many replay sounds')
                self.sounds.append((index, tuple(groups['sound'])))
            pos = start + length
            if cooperate and len(self.samples) % 128 == 0:
                cooperate()
        return end
