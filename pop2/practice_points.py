"""Local-only gameplay snapshots, indexed by the displayed replay frame.

A shareable recording never contains this data. An optional companion file
is tied to the exact compressed replay, including the resource checks.
"""

from bisect import bisect_right
from dataclasses import dataclass, field
import hashlib
from struct import Struct, error as StructError
import zlib


MAGIC = b'POP2PTS\x01'
HEADER = Struct('<8s32s')
BLOCK = Struct('<BII')
FRAMES = 32
FRAME_LIMIT = 96 * 1024
BLOCK_LIMIT = FRAMES * (FRAME_LIMIT + 1)
LIMIT = 48 * 1024 * 1024
_ERRORS = (OSError, ValueError, LookupError, TypeError, StructError, zlib.error, OverflowError)


def _lines(data):
    stream = zlib.decompressobj()
    raw = stream.decompress(data, BLOCK_LIMIT + 1)
    if (len(raw) > BLOCK_LIMIT or not stream.eof or stream.unused_data or not raw.endswith(b'\n')
            or raw.count(b'\n') > FRAMES):
        raise ValueError('Bad practice block')
    return raw[:-1].split(b'\n')


class Points:
    """Compress neighbouring pictures together. Only the last block is mutable."""

    def __init__(self):
        self.blocks = {}
        self.tail = []
        self.start = 0

    def __deepcopy__(self, memo):
        # The death view only appends untimed pictures, never playable ones.
        return self

    @property
    def size(self):
        return sum(map(len, self.blocks.values())) + sum(map(len, self.tail))

    def seal(self):
        if not self.tail:
            return 0
        data = zlib.compress(b'\n'.join(self.tail) + b'\n', level=3)
        diff = len(data) - len(self.blocks.get(self.start, b''))
        self.blocks[self.start] = data
        self.tail = []
        return diff

    def append(self, index, raw):
        if not raw or len(raw) > FRAME_LIMIT:
            return 0
        start = index // FRAMES * FRAMES
        diff = 0
        if not self.tail or start != self.start:
            diff = self.seal()
            self.start = start
            if start in self.blocks:
                self.tail = _lines(self.blocks[start])[:index - start]
        self.tail.extend([b''] * (index - start - len(self.tail)))
        self.tail.append(raw)
        if len(self.tail) == FRAMES:
            diff += self.seal()
        return diff

    def at(self, index):
        start = index // FRAMES * FRAMES
        if self.tail and self.start == start:
            frames = self.tail
        elif start in self.blocks:
            frames = _lines(self.blocks[start])
        else:
            return None
        offset = index - start
        if offset < len(frames) and 0 < len(frames[offset]) <= FRAME_LIMIT:
            return frames[offset]


@dataclass(frozen=True)
class Point:
    raw: bytes
    number: int
    tick: int
    room: int
    frame: int
    # Optional scenery from the local replay painter, for this attempt and
    # its retries only. The companion files never store pixels.
    underlay: object = field(default=None, compare=False, repr=False)


def select(track, tick):
    """Use the exact displayed picture. A death tail has no playable frames."""
    if track.point_source:
        load(track)
    tick = min(tick, track.ticks - 1)
    part = track.section_at(tick)
    if not part:
        return None
    index = bisect_right(part.ends, tick - part.start)
    try:
        # Only back up through the untimed death animation. Never cross a retry.
        raw = part.points.at(index + part.point_offset)
        if not raw and part.impact is not None and index >= part.impact:
            index = part.impact - 1
            if index >= 0:
                raw = part.points.at(index + part.point_offset)
        if raw:
            local = part.ends[index - 1] if index else 0
            pose = part.pose_at(local)
            return Point(raw, part.number, part.start + local, pose.room, pose.world_frame)
    except _ERRORS:
        pass
    return None


def companion(path):
    return path.with_suffix(path.suffix + '.practice')


def forget(path):
    try:
        companion(path).unlink(missing_ok=True)
    except OSError:
        pass


def save(path, track, recording):
    from pop2.ghost_files import write_bytes

    try:
        chunks = [HEADER.pack(MAGIC, hashlib.sha256(recording).digest())]
        size = HEADER.size
        for part in track.levels.values():
            track.point_bytes += part.points.seal()
            if part.impact is not None and size + BLOCK.size <= LIMIT:
                chunks.append(BLOCK.pack(part.number, part.impact, 0))
                size += BLOCK.size
            for start, data in part.points.blocks.items():
                if size + BLOCK.size + len(data) > LIMIT:
                    # Preserve the earlier points even when the last sealed
                    # block and index cross the on-disk limit.
                    break
                size += BLOCK.size + len(data)
                chunks.extend((BLOCK.pack(part.number, start, len(data)), data))
        if len(chunks) > 1:
            write_bytes(companion(path), *chunks)
            return
    except _ERRORS:
        pass
    forget(path)


def attach(path, track, recording):
    """Racing and watching need no extra I/O. Open the companion on demand."""
    track.point_source = companion(path), hashlib.sha256(recording).digest()


def load(track):
    if not track.point_source:
        return
    path, fingerprint = track.point_source
    track.point_source = None
    try:
        with path.open('rb') as stream:
            if HEADER.unpack(stream.read(HEADER.size)) != (MAGIC, fingerprint):
                return
            blocks = {}
            impacts = {}
            size = HEADER.size
            while header := stream.read(BLOCK.size):
                n, start, length = BLOCK.unpack(header)
                size += BLOCK.size + length
                if size > LIMIT:
                    return
                if not length and 0 < start < len(track.levels[n].ends) and n not in impacts:
                    impacts[n] = start
                    continue
                if (not 0 < length <= BLOCK_LIMIT + 4096 or start % FRAMES
                        or start >= len(track.levels[n].ends) or (n, start) in blocks):
                    return
                data = stream.read(length)
                if len(data) != length:
                    return
                blocks[n, start] = data
        for (n, start), data in blocks.items():
            track.levels[n].points.blocks[start] = data
        for n, index in impacts.items():
            track.levels[n].impact = index
        track.point_bytes = size
    except _ERRORS:
        pass
