"""Publish a prepared image, retaining the previous files until commit.

The worker and backups share the assets volume. Renames need no second
copy of the old soundtrack. The pending file survives an interrupted import
and is removed only after validation or a complete rollback.
"""

from contextlib import contextmanager
import errno
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile


PREFIX = '.setup-'
MARKER = 'pop2-install-v1'
RECEIPT = 'import-receipt.json'


class InstallBusy(OSError):
    pass


class RecoveryPending(OSError):
    pass


@contextmanager
def _exclusive(project):
    # An OS lock dies with the process. Do not remove the lock file and
    # accidentally let another process lock a different file of that name.
    logs = project / 'rendered'
    logs.mkdir(parents=True, exist_ok=True)
    with (logs / 'setup.lock').open('a+b') as handle:
        try:
            if sys.platform == 'win32':
                import msvcrt

                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise InstallBusy('Another game file import is running.') from error
        yield


def asset_path(name, assets):
    """Validate a relative name from a recovery journal or import receipt."""
    path = Path(name)
    if (path.anchor or not path.parts or '..' in path.parts or ':' in name
            or path.parts[0].casefold().startswith(PREFIX)
            or (assets / path).resolve() != assets / path):
        raise ValueError(f'Invalid installation path: {name!r}')
    return path


def _restore(work):
    pending = work / 'pending.json'
    assets = work.parent
    if not pending.exists():
        return
    try:
        plan = json.loads(pending.read_text(encoding='utf-8'))
        files = [(asset_path(name, assets), existed) for name, existed in plan['files']]
        folders = [asset_path(name, assets) for name in plan['folders']]
        if any(type(existed) is not bool for _, existed in files):
            raise ValueError('Invalid file state')
        for path, existed in reversed(files):
            target = assets / path
            backup = work / 'previous' / path
            if existed:
                # The old file may never have moved, or may already have
                # been restored by an earlier interrupted rollback.
                if backup.is_file():
                    backup.replace(target)
                elif not target.is_file():
                    raise OSError(f'Missing original: {path}')
            else:
                # Put a newly installed file back in staging. Repeating the
                # recovery will then leave this path alone.
                source = work / 'assets' / path
                if not source.exists() and target.is_file():
                    target.replace(source)
        for folder in reversed(folders):
            try:
                (assets / folder).rmdir()
            except OSError as error:
                if error.errno not in (errno.ENOENT, errno.ENOTEMPTY):
                    raise
        pending.unlink()
    except (OSError, ValueError, TypeError, KeyError) as error:
        raise RecoveryPending(f'Could not restore the previous game files: {error}') from error


def _recover(assets):
    for work in assets.glob(PREFIX + '*'):
        if (work / MARKER).is_file() and work.resolve() == work:
            _restore(work)
            shutil.rmtree(work, ignore_errors=True)


def recover_installation(project):
    """Run before checking assets, even on direct game startup."""
    project = Path(project)
    assets = (project / 'assets').resolve()
    if any(assets.glob(PREFIX + '*')):
        with _exclusive(project):
            _recover(assets)


@contextmanager
def installation(project):
    with _exclusive(project):
        assets = (project / 'assets').resolve()
        assets.mkdir(parents=True, exist_ok=True)
        _recover(assets)
        # A worker orphaned during extraction cannot write into the next
        # import's output, even if it outlives the installer.
        work = Path(tempfile.mkdtemp(prefix=PREFIX, dir=assets))
        try:
            (work / MARKER).touch()
            (work / 'assets').mkdir()
            yield work
        finally:
            # Never discard the only copy of an original if restore fails.
            _restore(work)
            shutil.rmtree(work, ignore_errors=True)


def publish(work, steps, check_cancelled, validate):
    assets = work.parent
    staging = work / 'assets'
    files = []
    folders = set()
    for source in sorted(staging.rglob('*'), key=Path.as_posix):
        if source.is_file():
            path = asset_path(source.relative_to(staging).as_posix(), assets)
            target = assets / path
            if target.exists() and not target.is_file():
                raise IsADirectoryError(str(target))
            files.append((path, target.is_file()))
            folders.update(p for p in path.parents if not (assets / p).exists())
    steps('install', 0, len(files))
    check_cancelled()
    plan = dict(files=[(p.as_posix(), existed) for p, existed in files],
                folders=[p.as_posix() for p in sorted(folders)])
    draft = work / 'plan.tmp'
    with draft.open('w', encoding='utf-8') as stream:
        json.dump(plan, stream)
        stream.flush()
        os.fsync(stream.fileno())
    pending = work / 'pending.json'
    draft.replace(pending)
    for index, (path, existed) in enumerate(files, 1):
        check_cancelled()
        target = assets / path
        if existed:
            backup = work / 'previous' / path
            backup.parent.mkdir(parents=True, exist_ok=True)
            target.replace(backup)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
        (staging / path).replace(target)
        steps('install', index, len(files))
    validate()
    check_cancelled()
    pending.unlink()
