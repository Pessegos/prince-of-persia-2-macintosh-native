"""Local-only gameplay snapshots, indexed by the displayed replay frame.

A shareable recording never contains this data. An optional companion file
is tied to the exact compressed replay, including the resource checks.
"""

from bisect import bisect_right
from dataclasses import dataclass, field
import hashlib
from struct import Struct, error as StructError
import zlib

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_pose import HIDDEN
from pop2.ghost_stage import FALLING, ON_LEDGE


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

    def _block(self, start):
        if self.tail and self.start == start:
            return self.tail
        if start in self.blocks:
            return _lines(self.blocks[start])
        return ()

    def at(self, index):
        start = index // FRAMES * FRAMES
        frames = self._block(start)
        offset = index - start
        if offset < len(frames) and 0 < len(frames[offset]) <= FRAME_LIMIT:
            return frames[offset]

    def available(self, first, stop):
        """Check each compressed block of the short death clip just once."""
        for start in range(first // FRAMES * FRAMES, stop, FRAMES):
            try:
                frames = self._block(start)
            except _ERRORS:
                continue
            for index in range(max(first, start), min(stop, start + len(frames))):
                if 0 < len(frames[index - start]) <= FRAME_LIMIT:
                    yield index


def _grounded(part, index, tick):
    """Prefer a live stance or run over a jump, fall, ledge or hit reaction."""
    from pop2.control_mapping import JUMP_FORWARD_SEQUENCE, JUMP_VERTICAL_SEQUENCE, RUN_JUMP_SEQUENCE

    pose = part.pose_at(tick)
    if (pose.life <= 0 or pose.flags & HIDDEN or pose.current_y or pose.animation_state not in (0, 1, 7, 8)
            or pose.sequence in (JUMP_FORWARD_SEQUENCE, JUMP_VERTICAL_SEQUENCE, RUN_JUMP_SEQUENCE)):
        return False
    groups = part.stage.at(index) or {}
    if 'player' in groups and groups['player'][0][-1] & (FALLING | ON_LEDGE):
        return False
    # Foot contacts were recorded only with ambience on.
    return 'footing' not in groups or bool(groups['footing'][0][7])


def death_targets(clip):
    """Map pictures of a single Watch last death clip to local practice ticks.

    Exact selections win up to the impact. At and after it, give the player
    a second to react before the last grounded picture of the same attempt.
    """
    part, = clip.levels.values()
    stop = len(part.ends) if part.impact is None else part.impact
    first = part.point_offset
    targets = {}
    for index in part.points.available(first, first + stop):
        local = index - first
        targets[local] = part.ends[local - 1] if local else 0
    if targets:
        ground = [tick for index, tick in targets.items() if _grounded(part, index, tick)]
        if ground:
            lead = ground[-1] - TICKS_PER_SECOND
            start = min(ground, key=lambda tick: abs(tick - lead))
        else:
            # A very short retry can begin in mid-air.
            start = next(iter(targets.values()))
        # Include the stop cursor even if there is no death animation.
        targets.update(dict.fromkeys(range(stop, len(part.ends) + 1), start))
    return targets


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
        if part.impact is not None and index >= part.impact:
            index = part.impact - 1
            if index < 0:
                return None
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
