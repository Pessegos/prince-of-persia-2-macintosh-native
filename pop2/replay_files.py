"""Portable Hall recordings. Only explicit imports install a local copy.

The envelope contains a bounded canonical finish and one existing v3/v4
recording. No archive members, paths, assets, save state or preferences.
The digest detects damage and identifies a copy. It proves no authorship.
"""

from dataclasses import replace
import hashlib
import json
from pathlib import Path
import re
from struct import Struct

from pop2 import ghost_files as files
from pop2.hall_history import Finish, recent, updating


MAGIC = b'POP2RPL\x01'
HEADER = Struct('<8sHI32s')
MAX_RESULT = 8192


class PrivateRecording(ValueError):
    """A local recording needs its score. Export it from the source Hall."""


class ProtectedPath(ValueError):
    """Do not overwrite local recordings or unrelated files."""


def _result(finish):
    return json.dumps(finish.to_record(), sort_keys=True, separators=(',', ':')).encode('ascii')


def suggested_name(finish):
    """Keep the original player and time, never a local alias or path."""
    from pop2.campaign_timer import format_time

    name = re.sub(r'[^\w -]+', '_', finish.name).strip()
    return 'PoP2 - ' + name + ' - ' + format_time(finish.ticks).replace(':', '-') + '.p2r'


def _digest(result, data):
    digest = hashlib.sha256(result)
    digest.update(data)
    return digest.digest()


def _header(stream):
    magic, length, size, digest = HEADER.unpack(stream.read(HEADER.size))
    if magic != MAGIC:
        if magic.startswith(b'\x78'):
            raise PrivateRecording('Local recording')
        raise ValueError('Unknown replay format')
    if not 0 < length <= MAX_RESULT or not 0 < size <= files.FILE_LIMIT:
        raise ValueError('Invalid replay size')
    result = stream.read(length)
    try:
        finish = Finish.from_record(json.loads(result.decode('ascii')))
    except RecursionError as exc:
        raise ValueError('Invalid replay result') from exc
    # Also excludes duplicate fields, alternate encodings and hidden metadata.
    if len(result) != length or result != _result(finish):
        raise ValueError('Invalid replay result')
    return replace(finish, shared=digest.hex()), result, size


def _path(key, hall):
    if not files.SHARED_ID.fullmatch(key):
        raise ValueError('Invalid import key')
    return files.directory(hall) / 'imported' / (key + '.p2r')


def _metadata(path):
    with path.open('rb') as stream:
        finish, result, size = _header(stream)
    if finish.key != path.stem or path.stat().st_size != HEADER.size + len(result) + size:
        raise ValueError('Mismatched library entry')
    return finish


def lookup(key, hall=None):
    """Look up only the explicit target. Never scan imports at game startup."""
    try:
        return _metadata(_path(key, hall))
    except files.FILE_ERRORS:
        return None


def imported(hall=None):
    """Read only small headers while browsing. One damaged copy is isolated."""
    finishes = []
    try:
        for path in (files.directory(hall) / 'imported').glob('*.p2r'):
            if files.SHARED_ID.fullmatch(path.stem):
                try:
                    finishes.append(_metadata(path))
                except files.FILE_ERRORS:
                    pass
    except OSError:
        pass
    return recent(finishes)


def _read(path):
    if not path.is_file():
        raise ValueError('Not a replay file')
    with path.open('rb') as stream:
        finish, result, size = _header(stream)
        data = stream.read(size + 1)
    if len(data) != size or _digest(result, data).hex() != finish.shared:
        raise ValueError('Damaged replay')
    return finish, data


def _track(finish, data, resources, cooperate=None):
    track = files.decode(data, files.owner(finish.to_record()), resources, cooperate=cooperate)
    if not track.matches(finish.campaign):
        raise ValueError('Replay and splits disagree')
    return track


def read_import(finish, resources, hall=None, *, cooperate=None):
    current, data = _read(_path(finish.key, hall))
    if current != finish:
        raise ValueError('Recording changed')
    return _track(finish, data, resources, cooperate)


def _write(path, finish, data):
    result = _result(finish)
    if not 0 < len(result) <= MAX_RESULT or not 0 < len(data) <= files.FILE_LIMIT:
        raise ValueError('Replay too large')
    header = HEADER.pack(MAGIC, len(result), len(data), _digest(result, data))
    files.write_bytes(path, header, result, data)


def export_replay(finish, destination, resources, hall=None):
    """Copy the original recording exactly, including its recorded build."""
    path = Path(destination)
    if path.suffix.lower() != '.p2r' or files.directory(hall).resolve() in path.resolve().parents:
        raise ProtectedPath('Choose a .p2r file outside the local library')
    if path.exists():
        with path.open('rb') as stream:
            if stream.read(len(MAGIC)) != MAGIC:
                raise ProtectedPath('Cannot replace this file')
    if finish.shared:
        current, data = _read(_path(finish.key, hall))
        if current != finish:
            raise ValueError('Recording changed')
    else:
        if Finish.from_record(finish.to_record()) != finish:
            raise ValueError('Invalid result')
        with (files.directory(hall) / (finish.victory.id + '.p2r')).open('rb') as stream:
            data = stream.read(files.FILE_LIMIT + 1)
    _track(finish, data, resources)
    _write(path, finish, data)


def import_replay(source, resources, hall=None):
    """Validate before installation. Repeat imports select the existing copy."""
    finish, data = _read(Path(source))
    _track(finish, data, resources)
    path = _path(finish.key, hall)
    with updating(files.directory(hall) / 'library.json'):
        if path.exists():
            try:
                if _read(path)[0] == finish:
                    return finish, False
            except files.FILE_ERRORS:
                pass  # Reimporting this exact recording can repair a damaged copy.
        _write(path, finish, data)
    return finish, True


def remove_import(finish, hall=None):
    """Only a content-addressed, installed copy can be removed."""
    path = _path(finish.key, hall)
    with updating(files.directory(hall) / 'library.json'):
        path.unlink(missing_ok=True)
