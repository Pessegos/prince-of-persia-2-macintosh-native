"""Private, explicitly saved snapshots of a recording, independent of scores.

One small header and the usual bounded track. The recording identifies the
copy, so saving twice at the same instant keeps its name, star and bookmarks.
"""

from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
import hashlib
import json
import re
from struct import Struct

from pop2 import ghost_files as files, practice_points
from pop2.ghost_track import MAX_FRAMES
from pop2.hall_history import clean_name, updating
from pop2.replay_notes import Note


MAGIC = b'POP2RUN\x01'
HEADER = Struct('<8sHI32s')
MAX_INFO = 1024
RUN_ID = re.compile('run-[0-9a-f]{64}')


@dataclass(frozen=True)
class Unfinished:
    key: str
    saved_at: datetime
    first: int
    last: int
    ticks: int
    ending: str
    missing_start: bool
    practice: bool
    note: Note = field(default_factory=Note, compare=False)

    ranked = False

    @property
    def name(self):
        if self.practice:
            return f'Practice {self.last}' if self.first == self.last else 'Practice 6-7'
        return f'Level {self.first}' if self.first == self.last else f'Levels {self.first}-{self.last}'

    def identity(self):
        return dict(first=self.first, last=self.last, ticks=self.ticks, ending=self.ending,
                    missing_start=self.missing_start, practice=self.practice)

    def owner(self):
        return files.owner(dict(unfinished=1, **self.identity()))

    def metadata(self):
        if (type(self.first) is not int or type(self.last) is not int or not 1 <= self.first <= self.last <= 14
                or type(self.ticks) is not int or not 5 <= self.ticks <= MAX_FRAMES * 6
                or self.ending not in ('recording', 'impact') or type(self.missing_start) is not bool
                or type(self.practice) is not bool
                or self.practice and self.first != self.last and (self.first, self.last) != (6, 7)
                or self.saved_at.tzinfo != timezone.utc or not 2 <= self.saved_at.year <= 9998
                or type(self.note.favorite) is not bool or not isinstance(self.note.title, str)
                or self.note.title != clean_name(self.note.title).strip()):
            raise ValueError('Invalid unfinished replay')
        info = dict(**self.identity(), saved_at=self.saved_at.isoformat(),
                    title=self.note.title, favorite=self.note.favorite)
        return json.dumps(info, sort_keys=True, separators=(',', ':')).encode('ascii')


def directory(hall=None):
    return files.directory(hall) / 'unfinished'


def path_for(key, hall=None):
    if not RUN_ID.fullmatch(key):
        raise ValueError('Invalid recording key')
    return directory(hall) / (key + '.p2r')


def _header(stream):
    magic, length, size, digest = HEADER.unpack(stream.read(HEADER.size))
    if magic != MAGIC or not 0 < length <= MAX_INFO or not 0 < size <= files.FILE_LIMIT:
        raise ValueError('Invalid unfinished recording')
    raw = stream.read(length)
    try:
        row = json.loads(raw.decode('ascii'))
    except RecursionError as exc:
        raise ValueError('Invalid replay information') from exc
    info = Unfinished('run-' + digest.hex(), datetime.fromisoformat(row['saved_at']),
                      row['first'], row['last'], row['ticks'], row['ending'],
                      row['missing_start'], row['practice'], Note(row['title'], row['favorite']))
    if info.metadata() != raw:
        raise ValueError('Invalid replay information')
    return info, size


def saved(hall=None, *, first_only=False):
    """Browse small headers only. The Hall hint just needs one valid entry."""
    rows = []
    try:
        for path in directory(hall).glob('run-*.p2r'):
            if not RUN_ID.fullmatch(path.stem):
                continue
            try:
                with path.open('rb') as stream:
                    info, size = _header(stream)
                    if info.key == path.stem and path.stat().st_size == stream.tell() + size:
                        rows.append(info)
                        if first_only:
                            return rows
            except files.FILE_ERRORS:
                continue
    except OSError:
        pass
    return sorted(rows, key=lambda row: row.saved_at, reverse=True)


def _read(path):
    with path.open('rb') as stream:
        info, size = _header(stream)
        data = stream.read(size + 1)
    if (len(data) != size or info.key != path.stem
            or info.key != 'run-' + hashlib.sha256(data).hexdigest()):
        raise ValueError('Damaged recording')
    return info, data


def _write(path, info, data):
    raw = info.metadata()
    if len(raw) > MAX_INFO or not 0 < len(data) <= files.FILE_LIMIT:
        raise ValueError('Recording too large')
    header = HEADER.pack(MAGIC, len(raw), len(data), bytes.fromhex(info.key[4:]))
    files.write_bytes(path, header, raw, data)


def save(current, resources, hall=None):
    track = current.replay
    info = Unfinished('', datetime.now(timezone.utc), next(iter(track.levels)), next(reversed(track.levels)),
                      track.ticks, current.ending, current.missing_start, current.practice)
    data = files.encode(track, info.owner(), resources)
    info = replace(info, key='run-' + hashlib.sha256(data).hexdigest())
    path = path_for(info.key, hall)
    with updating(directory(hall) / 'library.json'):
        if path.exists():
            return _read(path)[0], False
        _write(path, info, data)
        practice_points.save(path, track, data)
    return info, True


def read(info, resources, hall=None):
    current, data = _read(path_for(info.key, hall))
    if current != info:
        raise ValueError('Recording changed')
    track = files.decode(data, info.owner(), resources)
    practice_points.attach(path_for(info.key, hall), track, data)
    if (track.ticks != info.ticks or next(iter(track.levels)) != info.first
            or next(reversed(track.levels)) != info.last):
        raise ValueError('Recording length mismatch')
    return track


def change_note(info, hall=None, **changes):
    """Merge a rename or favorite with the latest label without re-encoding."""
    path = path_for(info.key, hall)
    with updating(directory(hall) / 'library.json'):
        current, data = _read(path)
        if current != info:
            raise ValueError('Recording changed')
        updated = replace(current, note=replace(current.note, **changes))
        _write(path, updated, data)
        return updated


def remove(info, hall=None):
    path = path_for(info.key, hall)
    with updating(directory(hall) / 'library.json'):
        with path.open('rb') as stream:
            if _header(stream)[0] != info:
                raise ValueError('Recording changed')
        path.unlink()
        practice_points.forget(path)
        try:
            path.with_suffix('.bookmarks.json').unlink(missing_ok=True)
        except OSError:
            return False
    return True
