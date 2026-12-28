"""Optional, bounded replay files. Progress and Hall JSON never depend on them."""

import hashlib
from functools import lru_cache
import json
import os
from pathlib import Path
import re
from struct import Struct, error as StructError
import tempfile
from threading import Event, Thread
import time
import zlib

from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.ghost_pose import Entrance, LOADED, Pose, valid_player_row
from pop2.ghost_scenery import MAX_MARKS, MAX_SCENERY
from pop2.ghost_sound import MAX_CUES
from pop2.ghost_stage import MAX_STAGE, LENGTH
from pop2.ghost_track import FRAME, MAX_FRAMES, Track


SOLO = b'POP2G\x03'
MAGIC = b'POP2G\x04'
# Bump for incompatible changes to the port's pose or timing conventions.
GAME_REVISION = 1
HEADER = Struct('<6sH32sIIB')
SECTION = Struct('<BBIIIB')
ENTRY = Struct('<IiHHbhhbBbbBi')
LIMIT = (HEADER.size + (SECTION.size + ENTRY.size + 255 + LENGTH.size) * len(CAMPAIGN_LEVELS)
         + MAX_FRAMES * FRAME.size + MAX_SCENERY + MAX_STAGE)
FILE_LIMIT = LIMIT + 65536
FINISH_ID = re.compile('[0-9a-f]{32}')
SHARED_ID = re.compile('import-[0-9a-f]{64}')
FILE_ERRORS = (OSError, ValueError, LookupError, TypeError, StructError, zlib.error, OverflowError)


def directory(path=None):
    from pop2.hall_of_fame import history_path

    return history_path(path).parent / 'replays'


def available(path=None):
    """Scan once when opening the Hall. Only decode the chosen run."""
    try:
        return {p.stem for p in directory(path).glob('*.p2r') if FINISH_ID.fullmatch(p.stem)}
    except OSError:
        return set()


def owner(document):
    # A renamed slot still refers to the same checkpoint and branch.
    values = {k: v for k, v in document.items() if k not in ('name', 'preview')}
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(',', ':')).encode()).digest()


def frames_id(resources):
    return zlib.crc32(resources.kid['FRAM'][25001]['data'])


@lru_cache(maxsize=1)
def game_build():
    """Local source version for input diagnostics, independent of OS newlines."""
    version = 0
    try:
        for path in sorted(Path(__file__).parent.glob('*.py')):
            version = zlib.crc32(path.name.encode(), version)
            version = zlib.crc32(path.read_bytes().replace(b'\r\n', b'\n'), version)
    except OSError:
        return 0
    return version


def encode(track, key, resources):
    build = game_build() if track.build is None else track.build
    data = bytearray(HEADER.pack(MAGIC, GAME_REVISION, key, frames_id(resources), build, len(track.levels)))
    for part in track.levels.values():
        data.extend(SECTION.pack(part.number, part.entry, part.layout, len(part.ends),
                                 len(part.scenery.ticks), len(part.opening)))
        data.extend(ENTRY.pack(*part.entrance))
        data.extend(part.opening)
        data.extend(part.data)
        part.scenery.write(data)
        part.stage.write(data)
    if not track.count or track.stopped or len(data) > LIMIT:
        raise ValueError('Incomplete replay')
    return zlib.compress(data, level=3)


def decode(raw, key, resources, *, cooperate=None):
    if len(raw) > FILE_LIMIT:
        raise ValueError('Replay too large')
    stream = zlib.decompressobj()
    data = stream.decompress(raw, LIMIT + 1)
    if not stream.eof or stream.unused_data or len(data) > LIMIT or len(data) < HEADER.size:
        raise ValueError('Invalid replay stream')
    magic, revision, recorded, frames, build, levels = HEADER.unpack_from(data)
    if (magic not in (SOLO, MAGIC) or (revision, recorded, frames) != (GAME_REVISION, key, frames_id(resources))
            or not 1 <= levels <= len(CAMPAIGN_LEVELS)):
        raise ValueError('Incompatible replay')
    track = Track()
    track.build = build
    offset = HEADER.size
    for _ in range(levels):
        if offset + SECTION.size + ENTRY.size > len(data):
            raise ValueError('Missing replay level')
        number, entry, layout, count, marks, opening = SECTION.unpack_from(data, offset)
        offset += SECTION.size
        part = track.start_level(number, entry, layout)
        part.entrance = Entrance(*ENTRY.unpack_from(data, offset))
        offset += ENTRY.size
        part.opening = data[offset:offset + opening]
        offset += opening
        if max(part.opening, default=0) >= 64:
            raise ValueError('Invalid entry controls')
        level = resources.level(number).with_ruins_entry(entry)
        end = offset + count * FRAME.size
        if (zlib.crc32(level.data) != layout or end > len(data)
                or not 1 <= count <= MAX_FRAMES - track.count):
            raise ValueError('Incompatible replay level')
        for values in FRAME.iter_unpack(memoryview(data)[offset:end]):
            pose = Pose(*values)
            if (pose.duration not in (5, 6) or pose.room >= 32 or not valid_player_row(pose.row)
                    or pose.action >= len(resources.frames) or pose.inputs >= 64 or pose.flags >= 512
                    or not -1024 <= pose.x <= 1536 or not -1024 <= pose.bottom <= 1536
                    or not -1024 <= pose.target_x <= 1536 or not -1024 <= pose.current_y <= 1536):
                raise ValueError('Invalid replay pose')
            part.append(pose)
            if cooperate and len(part.ends) % 512 == 0:
                cooperate()
        track.count += count
        track.marks += marks
        if track.marks > MAX_MARKS:
            raise ValueError('Too many replay drawings')
        offset = part.scenery.read(data, end, marks, part, cooperate=cooperate)
        track.scenery_bytes += offset - end
        if track.scenery_bytes > MAX_SCENERY:
            raise ValueError('Scenery too large')
        if magic == MAGIC:
            offset = part.stage.read(data, offset, count, MAX_STAGE - track.stage_bytes,
                                     MAX_CUES - track.cue_count, cooperate=cooperate)
            track.stage_bytes += len(part.stage.data)
            track.cue_count += part.stage.cue_count
    if offset != len(data):
        raise ValueError('Trailing replay data')
    return track


def write_bytes(path, *chunks):
    """Make one complete file visible, including when a library import fails."""
    temporary = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pop2-ghost-', delete=False) as stream:
            temporary = Path(stream.name)
            for data in chunks:
                stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.replace(path)
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def write(path, track, key, resources):
    from pop2 import practice_points

    try:
        data = encode(track, key, resources)
        write_bytes(path, data)
        practice_points.save(path, track, data)
        return True
    except FILE_ERRORS:
        return False


def read(path, key, run, resources, *, cooperate=None):
    from pop2 import practice_points

    try:
        with path.open('rb') as stream:
            data = stream.read(FILE_LIMIT + 1)
            track = decode(data, key, resources, cooperate=cooperate)
        if track.matches(run):
            practice_points.attach(path, track, data)
            return track
    except FILE_ERRORS:
        pass
    return None


def save_finish(finish, track, resources, path=None):
    name = finish.victory.id
    if finish.shared or not FINISH_ID.fullmatch(name) or not track.matches(finish.campaign):
        return False
    return write(directory(path) / (name + '.p2r'), track, owner(finish.to_record()), resources)


def read_finish(finish, resources, path=None, *, cooperate=None):
    if finish.shared:
        from pop2.replay_files import read_import

        try:
            return read_import(finish, resources, path, cooperate=cooperate)
        except FILE_ERRORS:
            return None
    name = finish.victory.id
    if not FINISH_ID.fullmatch(name):
        return None
    return read(directory(path) / (name + '.p2r'), owner(finish.to_record()), finish.campaign, resources,
                cooperate=cooperate)


class LiveRead:
    """Decode a long recording without holding up live input or touching Tk."""
    def __init__(self, finish, resources, path):
        self.cancelled = Event()
        self.track = None
        self.thread = Thread(target=self._read, args=(finish, resources, path), daemon=True, name='Hall ghost')
        self.thread.start()

    def _read(self, finish, resources, path):
        try:
            self.track = read_finish(finish, resources, path, cooperate=self._yield)
        except MemoryError:
            pass  # Keep the timer and the selected time.

    def cancel(self):
        self.cancelled.set()

    def done(self):
        return not self.thread.is_alive()

    def _yield(self):
        # Painting releases the GIL many times per frame. Checking in after
        # small batches of poses or pictures gives that frame time to finish.
        if self.cancelled.is_set():
            raise InterruptedError  # read() discards the incomplete track.
        time.sleep(.001)


def slot_path(path):
    path = Path(path)
    return path.parent / 'replays' / (path.name + '.p2r')


def forget_slot(path):
    from pop2 import practice_points

    try:
        slot_path(path).unlink(missing_ok=True)
        practice_points.forget(slot_path(path))
    except OSError:
        pass


def save_slot(path, document, track, run, resources):
    if track is not None and track.matches(run):
        return write(slot_path(path), track, owner(document), resources)
    forget_slot(path)
    return False


def restore_slot(path, document, run, resources):
    from pop2 import practice_points

    track = read(slot_path(path), owner(document), run, resources) if run.levels else None
    track = track or Track()
    practice_points.load(track)
    track.branch = LOADED
    return track
