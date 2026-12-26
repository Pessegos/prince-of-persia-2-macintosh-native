"""Private practice records. Keep one time and an optional race per setup."""

from contextlib import closing
from dataclasses import astuple
import sqlite3

from pop2 import ghost_files
from pop2.ghost_track import MAX_FRAMES, FRAME, Track

_ERRORS = ghost_files.FILE_ERRORS + (sqlite3.Error,)
_LIMIT = MAX_FRAMES * FRAME.size + 65536
_SCHEMA = """CREATE TABLE IF NOT EXISTS records (
    level INTEGER, entry INTEGER, paired INTEGER, life INTEGER, skip INTEGER,
    ticks INTEGER NOT NULL, ghost BLOB, PRIMARY KEY(level, entry, paired, life, skip)
) WITHOUT ROWID"""
_WHERE = " WHERE level=? AND entry=? AND paired=? AND life=? AND skip=?"


def _owner(key, ticks):
    return ghost_files.owner({'practice': astuple(key), 'ticks': ticks})


def _race(track, key, ticks, resources):
    if not track:
        return None
    race = Track()
    for part in track.levels.values():
        leg = part.for_race()
        leg.start = race.ticks
        race.levels[leg.number] = leg
        race.count += len(leg.ends)
    try:
        data = ghost_files.encode(race, _owner(key, ticks), resources)
        if len(data) <= _LIMIT:
            return data
    except _ERRORS:
        pass
    return None


class PracticeRecords:
    def __init__(self, resources, path=None):
        self.resources = resources
        self.path = ghost_files.directory(path) / 'practice.sqlite3'
        self.times = {}
        self.cache = None
        self.load()

    def connect(self):
        return closing(sqlite3.connect(self.path, timeout=0.1))

    def load(self):
        from pop2.practice import PracticeOptions

        try:
            if not self.path.is_file():
                return
            with self.connect() as db:
                rows = db.execute('SELECT level,entry,paired,life,skip,ticks FROM records LIMIT 408')
                for level, entry, paired, life, skip, ticks in rows:
                    if (level in range(1, 15) and life in range(1, 13) and skip in (0, 1)
                            and (paired == 0 or paired == 1 and level == 6)
                            and (entry == 1 or entry == 2 and level in (6, 7) and not paired)
                            and type(ticks) is int and ticks > 0):
                        key = PracticeOptions(level, entry, bool(paired), life, bool(skip))
                        self.times[key] = ticks
        except _ERRORS:
            pass  # Never lose the current session on a damaged/locked profile.

    def submit(self, key, ticks, track):
        if self.times.get(key, ticks) < ticks:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            data = _race(track, key, ticks, self.resources)
            with self.connect() as db, db:
                db.execute(_SCHEMA)
                # Recheck under the write lock. Two windows may train the same level.
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT ticks FROM records' + _WHERE, astuple(key)).fetchone()
                if not row or ticks < row[0] or ticks == row[0] and data:
                    db.execute('INSERT OR REPLACE INTO records VALUES (?,?,?,?,?,?,?)',
                               (*astuple(key), ticks, data))
                else:
                    ticks = row[0]
            self.times[key] = ticks
            self.cache = None
            return True
        except _ERRORS:
            return False

    def recording(self, key):
        ticks = self.times.get(key)
        if not ticks:
            return None
        if self.cache is not None and self.cache[0] == key:
            return self.cache[1]
        track = None
        try:
            if self.path.is_file():
                with self.connect() as db:
                    row = db.execute('SELECT ghost FROM records' + _WHERE +
                                     ' AND ticks=? AND length(ghost) BETWEEN 1 AND ?',
                                     (*astuple(key), ticks, _LIMIT)).fetchone()
                if row:
                    race = ghost_files.decode(row[0], _owner(key, ticks), self.resources)
                    if (race.ticks == ticks and list(race.levels) == list(range(key.level, key.last + 1))
                            and (key.level != 7 or race.levels[7].entry == key.entry)):
                        track = race
        except _ERRORS:
            pass
        self.cache = key, track
        return track
