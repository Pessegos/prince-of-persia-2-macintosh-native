"""Private career counters. Only detached batches go to the disk worker."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path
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
                ON CONFLICT DO UPDATE SET value = CASE
                    WHEN substr(stat, 1, 4) = 'min_' THEN min(value, excluded.value)
                    WHEN substr(stat, 1, 4) = 'max_' THEN max(value, excluded.value)
                    ELSE value + excluded.value END''',
                           ((*key, value) for key, value in batch.totals.items()))
            db.executemany('''INSERT INTO deaths VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT DO UPDATE SET count = count + excluded.count''',
                           ((*site, count) for site, count in batch.deaths.items()))
            db.commit()
        return True
    except (OSError, sqlite3.Error, OverflowError):
        return False


class CareerStore:
    """At most one pending write. Keep playing into a new batch during I/O."""

    def __init__(self, path):
        self.path = Path(path)
        self.batch = Batch()
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Career')
        self.pending = None

    def _collect(self):
        batch, future = self.pending
        self.pending = None
        if not future.result():
            self.batch.merge(batch)

    def flush(self):
        if self.pending is not None:
            if not self.pending[1].done():
                return
            self._collect()
        if self.batch.totals:
            batch = self.batch
            try:
                self.pending = batch, self.worker.submit(write_batch, self.path, batch)
            except RuntimeError:
                # Thread creation unavailable. Try again on the next flush.
                return
            self.batch = Batch()

    def close(self):
        self.worker.shutdown(wait=True)
        if self.pending is not None:
            self._collect()
        if self.batch.totals and write_batch(self.path, self.batch):
            self.batch = Batch()
