"""Read-only statistics for the Hall. Career counters and named finishes
have different lifetimes and must never be added together.
"""

from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from pathlib import Path

from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.career_store import APPLICATION, SCHEMA, Batch
from pop2.hall_history import recent


MODES = ('campaign', 'assisted', 'partial', 'partial_assisted', 'practice')


class Counts(Counter):
    """One level or an entire mode. Absent events have a count of zero."""

    @property
    def defeated(self):
        return sum(n for stat, n in self.items() if stat.startswith('defeated_'))

    @property
    def potions(self):
        return sum(self[f'potion_{kind}'] for kind in range(1, 7))

    @property
    def deathless_percent(self):
        if self['clears']:
            return self['deathless_clears'] * 100 // self['clears']


@dataclass
class Profile:
    rows: dict = field(default_factory=dict)
    since: int | None = None
    error: str = ''
    unsaved: bool = False

    def counts(self, mode, level=None):
        return self.rows.get((mode, level), Counts())

    @property
    def modes(self):
        return tuple(mode for mode in MODES if (mode, None) in self.rows)

    @classmethod
    def from_totals(cls, totals, *, unsaved=False):
        profile = cls(unsaved=unsaved)
        combined = Batch()
        for (mode, level, stat), value in totals.items():
            profile.rows.setdefault((mode, level), Counts())[stat] = value
            # Use exactly the writer's min/max rules across levels as well.
            combined.add(mode, None, stat, value)
        for (mode, _, stat), value in combined.totals.items():
            profile.rows.setdefault((mode, None), Counts())[stat] = value
        profile.since = min((row['min_tracked_at'] for row in profile.rows.values()
                             if 'min_tracked_at' in row), default=None)
        return profile


@contextmanager
def reader(path, sqlite3, table):
    """A missing file is a new player. Never create, repair or migrate it."""
    try:
        path.stat()
    except FileNotFoundError:
        yield None
        return
    uri = path.resolve().as_uri() + '?mode=ro'
    with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as db:
        db.execute('PRAGMA trusted_schema = OFF')
        db.execute('PRAGMA query_only = ON')
        db.execute('BEGIN')
        app, = db.execute('PRAGMA application_id').fetchone()
        version, = db.execute('PRAGMA user_version').fetchone()
        if app != APPLICATION or version != SCHEMA:
            raise ValueError('Unknown statistics format')
        # Never execute a substituted view.
        if db.execute('SELECT type FROM sqlite_master WHERE name=?', (table,)).fetchone() != ('table',):
            raise ValueError('Missing table')
        yield db


def _read_database(path, sqlite3):
    data = Batch()
    with reader(path, sqlite3, 'totals') as db:
        if db is None:
            return data
        for mode, level, stat, value in db.execute('SELECT mode, level, stat, value FROM totals LIMIT 8193'):
            if (mode not in MODES or type(level) is not int or level not in CAMPAIGN_LEVELS
                    or not isinstance(stat, str) or not 1 <= len(stat) <= 64
                    or type(value) is not int or value < 0 or len(data.totals) >= 8192
                    or (mode, level, stat) in data.totals):
                raise ValueError('Invalid counter')
            data.add(mode, level, stat, value)
    return data


def read_profile(path, live=None, retry=None):
    """Merge each pending delta once. Never mix a partial read with live data."""
    try:
        import sqlite3
    except ImportError:
        return Profile(error='Statistics unavailable')
    try:
        data = _read_database(Path(path), sqlite3)
    except (OSError, ValueError, sqlite3.Error):
        return Profile(error='Could not read statistics')
    for pending in (retry, live):
        if pending:
            for key, value in pending.items():
                data.add(*key, value)
    return Profile.from_totals(data.totals, unsaved=bool(retry))


def recorded_wins(history, *, uninterrupted=False):
    """Named, ranked local wins only. Loaded runs may share a prefix."""
    local = {}
    for finish in history:
        if not finish.shared:
            local.setdefault(finish.victory.id, finish)
    return [f for f in reversed(recent(list(local.values())))
            if f.ranked and not (uninterrupted and f.campaign.loads)]
