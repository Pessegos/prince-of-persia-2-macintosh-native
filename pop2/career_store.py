"""Private career counters. Only detached batches go to the disk worker."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import NamedTuple


APPLICATION = 0x50324353  # P2CS
SCHEMA = 1


class Site(NamedTuple):
    mode: str
    level: int
    cause: str
    method: int
    room: int
    x: int
    y: int
    origin_room: int = -1
    origin_x: int = 0
    origin_y: int = 0


@dataclass
class Batch:
    totals: Counter = field(default_factory=Counter)
    deaths: Counter = field(default_factory=Counter)

    def add(self, mode, level, stat, value=1):
        key = mode, level, stat
        if stat.startswith('min_'):
            self.totals[key] = min(self.totals.get(key, value), value)
        elif stat.startswith('max_'):
            self.totals[key] = max(self.totals.get(key, value), value)
        else:
            self.totals[key] += value

    def merge(self, other):
        for key, value in other.totals.items():
            self.add(*key, value)
        self.deaths.update(other.deaths)


def _prepare(db):
    """Create both tables in the first transaction. Never migrate implicitly."""
    app, = db.execute('PRAGMA application_id').fetchone()
    schema, = db.execute('PRAGMA user_version').fetchone()
    if (app, schema) == (APPLICATION, SCHEMA):
        return True
    if app or schema or db.execute('SELECT 1 FROM sqlite_master LIMIT 1').fetchone():
        return False
    db.execute(f'PRAGMA application_id = {APPLICATION}')
    db.execute(f'PRAGMA user_version = {SCHEMA}')
    db.execute('''CREATE TABLE totals (
        mode TEXT, level INTEGER, stat TEXT, value INTEGER NOT NULL,
        PRIMARY KEY (mode, level, stat)) WITHOUT ROWID''')
    db.execute('''CREATE TABLE deaths (
        mode TEXT, level INTEGER, cause TEXT, method INTEGER,
        room INTEGER, x INTEGER, y INTEGER,
        origin_room INTEGER, origin_x INTEGER, origin_y INTEGER, count INTEGER NOT NULL,
        PRIMARY KEY (mode, level, cause, method, room, x, y,
                     origin_room, origin_x, origin_y)) WITHOUT ROWID''')
    return True


def write_batch(path, batch):
    """One transaction per flush, including when two games share a profile."""
    try:
        import sqlite3
    except ImportError:
        return False
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=1)) as db:
            db.execute('PRAGMA trusted_schema = OFF')
            db.execute('BEGIN IMMEDIATE')
            if not _prepare(db):
                return False
            db.executemany('''INSERT INTO totals VALUES (?, ?, ?, ?)
                ON CONFLICT(mode, level, stat) DO UPDATE SET value = CASE
                    WHEN substr(stat, 1, 4) = 'min_' THEN min(value, excluded.value)
                    WHEN substr(stat, 1, 4) = 'max_' THEN max(value, excluded.value)
                    ELSE value + excluded.value END''',
                           ((*key, value) for key, value in batch.totals.items()))
            db.executemany('''INSERT INTO deaths VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(mode, level, cause, method, room, x, y, origin_room, origin_x, origin_y)
                DO UPDATE SET count = count + excluded.count''',
                           ((*site, count) for site, count in batch.deaths.items()))
            db.commit()
        return True
    except (OSError, sqlite3.Error, OverflowError):
        return False


class CareerStore:
    """Keep playing into a new batch while the previous one reaches disk.

    The producer never waits for I/O. If a level ends during a write, queue
    the next flush immediately, even if there will be no further game ticks.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.batch = Batch()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Career')
        self.lock = Lock()
        self.queued = None
        self.retry = None

    def _write(self):
        with self.lock:
            batch, self.queued = self.queued, None
        # Only the single writer and shutdown access the failed batch.
        if self.retry is not None:
            batch.merge(self.retry)
        self.retry = None if write_batch(self.path, batch) else batch

    def snapshot(self):
        """Called on opening Statistics while play is paused. Queue behind
        prior writes so each is either on disk or in retry, never both.
        The reader never submits a write or inspects a live batch.
        """
        return self.worker.submit(self._snapshot, self.batch.totals.copy())

    def _snapshot(self, live):
        from pop2.career_summary import read_profile

        return read_profile(self.path, live, self.retry.totals if self.retry else None)

    def death_snapshot(self, mode, level=None):
        """Only copy locations when asked, on the same queue as the counters."""
        return self.worker.submit(self._locations, mode, level, self.batch.deaths.copy())

    def _locations(self, mode, level, live):
        from pop2.death_report import read_deaths

        return read_deaths(self.path, mode, level, live, self.retry.deaths if self.retry else None)

    def flush(self):
        if not self.batch.totals:
            return
        with self.lock:
            if self.queued is None:
                try:
                    self.worker.submit(self._write)
                except RuntimeError:
                    # Thread creation unavailable. Keep the unflushed totals.
                    return
                self.queued = self.batch
            else:
                self.queued.merge(self.batch)
            self.batch = Batch()

    def close(self):
        self.worker.shutdown(wait=True)
        if self.retry is not None:
            self.batch.merge(self.retry)
            self.retry = None
        if self.batch.totals and write_batch(self.path, self.batch):
            self.batch = Batch()
