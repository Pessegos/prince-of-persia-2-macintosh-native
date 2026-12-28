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


def _falling(part, index):
    groups = part.stage.at(index) or {}
    if 'player' not in groups:
        return False
    flags = groups['player'][0][-1]
    return bool(flags & FALLING and not flags & ON_LEDGE)


def _approach(ground):
    lead = ground[-1] - TICKS_PER_SECOND
    return min(ground, key=lambda tick: abs(tick - lead))


def earlier_approach(track, part, first, attempt):
    """Keep one private state if the fall began before the eight-second cut."""
    if not first or first >= len(part.ends) or not _falling(part, first):
        return None
    index = first - 1
    while index >= 0 and part.ends[index] > attempt and _falling(part, index):
        index -= 1
    if index < 0 or part.ends[index] <= attempt:
        return None
    # Allow for the jump or a stumble between the last foothold and the fall.
    start = bisect_right(part.ends, max(attempt, part.ends[index] - 4 * TICKS_PER_SECOND))
    ground = []
    for i in part.points.available(start, index + 1):
        tick = part.ends[i - 1] if i else 0
        if _grounded(part, i, tick):
            ground.append(tick)
    if ground:
        return select(track, part.start + _approach(ground))


@dataclass(frozen=True)
class PracticeTarget:
    """A frame in this clip, an earlier private state, or level setup."""

    tick: int | None
    before_fall: bool = False
    earlier: 'Point | None' = None

    @property
    def level_start(self):
        return self.tick is None and self.earlier is None

    def point(self, track):
        return select(track, self.tick) if self.tick is not None else self.earlier


def death_targets(clip):
    """Only rewind an uninterrupted fall into the final impact, across cuts."""
    part, = clip.levels.values()
    stop = len(part.ends) if part.impact is None else part.impact
    first = part.point_offset
    targets = {}
    for index in part.points.available(first, first + stop):
        local = index - first
        targets[local] = PracticeTarget(part.ends[local - 1] if local else 0)
    if targets or part.approach:
        fall = stop
        while fall and _falling(part, fall - 1):
            fall -= 1
        ground = [t.tick for i, t in targets.items() if i < fall and _grounded(part, i, t.tick)]
        if fall < stop:
            target = PracticeTarget(_approach(ground) if ground else None, True,
                                    part.approach if not fall else None)
        else:
            target = PracticeTarget(_approach(ground)) if ground else next(iter(targets.values()), None)
        # Include the stop cursor even if there is no death animation.
        if target:
            targets.update(dict.fromkeys(range(fall, len(part.ends) + 1), target))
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
