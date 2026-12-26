"""On-demand cause totals and spatial bins from 0.9 career records.

The aggregate query does not load positions. A map reads just one level,
retaining counts and weighted coordinates per tile instead of a list of
individual deaths. No room is inferred for an out-of-bounds impact.
"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.career_summary import reader
from pop2.terrain import ROOM_WIDTH, TILE_HEIGHT, TILE_WIDTH


CAUSES = {
    'fall': 'Falls', 'guard': 'Guards', 'bird_guard': 'Bird guards', 'skeleton': 'Skeletons',
    'head': 'Flying heads', 'serpent': 'Serpents', 'flame_sword': 'Flaming swords',
    'jaffar_copy': "Jaffar's doubles", 'jaffar_figure': "Jaffar's figures", 'opponent': 'Other enemies',
    'spikes': 'Spikes', 'scythe': 'Blades', 'lava': 'Lava', 'water': 'Water',
    'quicksand': 'Quicksand', 'gate': 'Gates', 'slab': 'Falling slabs', 'rock': 'Falling rocks',
    'dart': 'Darts', 'poison': 'Poison', 'carpet': 'Carpet', 'altar': 'Altar',
    'transformation': 'Transformation', 'rooftop_exit': 'Rooftop escape', 'unknown': 'Unknown',
}


def by_frequency(counts):
    return sorted(counts, key=lambda cause: (-counts[cause], CAUSES[cause]))


def placed(room, x, y):
    return 0 <= room < 32 and 0 <= x < ROOM_WIDTH and 0 <= y < 3 * TILE_HEIGHT


@dataclass
class Spot:
    room: int
    counts: Counter = field(default_factory=Counter)
    links: Counter = field(default_factory=Counter)
    total: int = 0
    sum_x: int = 0
    sum_y: int = 0

    @property
    def x(self):
        return self.sum_x // self.total

    @property
    def y(self):
        return self.sum_y // self.total

    @property
    def cell(self):
        return self.room, self.x // TILE_WIDTH, self.y // TILE_HEIGHT

    def add(self, cause, n, x, y):
        self.counts[cause] += n
        self.total += n
        self.sum_x += x * n
        self.sum_y += y * n


@dataclass
class DeathReport:
    mode: str
    level: int | None = None
    counts: dict = field(default_factory=lambda: defaultdict(Counter))
    bins: dict = field(default_factory=dict)
    error: str = ''

    @property
    def totals(self):
        result = Counter()
        for row in self.counts.values():
            result.update(row)
        return result

    def reconcile(self, profile):
        """Keep deaths without a usable record in the denominator."""
        if self.error:
            return
        for level in (self.level,) if self.level else CAMPAIGN_LEVELS:
            expected = profile.counts(self.mode, level)['deaths']
            missing = expected - self.counts[level].total()
            if missing < 0:
                # A second game may have committed between the two reads.
                self.error = 'Reopen Statistics to refresh totals.'
                return
            if missing:
                self.counts[level]['unknown'] += missing

    def add(self, level, cause, n, impact=None, origin=(-1, 0, 0)):
        if (type(level) is not int or level not in CAMPAIGN_LEVELS or type(n) is not int or n < 1
                or not isinstance(cause, str) or not 1 <= len(cause) <= 64):
            raise ValueError('Invalid death record')
        if cause in ('head_7', 'head_8'):
            cause = 'head'
        elif cause not in CAUSES:
            cause = 'unknown'
        self.counts[level][cause] += n
        if impact is None:
            return
        if any(type(value) is not int for value in (*impact, *origin)):
            raise ValueError('Invalid coordinates')
        # Retain both alternatives. Visits to a particular map select
        # exactly one of them, including when both positions coincide.
        if not placed(*origin):
            origin = impact
        for first, point, other in ((True, origin, impact), (False, impact, origin)):
            if placed(*point):
                room, x, y = point
                key = first, room, x // TILE_WIDTH, y // TILE_HEIGHT, cause
                bucket = self.bins.get(key)
                if bucket is None:
                    self.bins[key] = bucket = Spot(room)
                bucket.add(cause, n, x, y)
                if placed(*other):
                    target, tx, ty = other
                    bucket.links[target, tx // TILE_WIDTH, ty // TILE_HEIGHT] += n

    def hotspots(self, rooms, *, origins=True, cause=None):
        """One count-weighted centre per occupied tile on the visible map."""
        spots = {}
        for (first, room, col, row, kind), bin_ in self.bins.items():
            if first != origins or room not in rooms or cause and cause != kind:
                continue
            spot = spots.setdefault((room, col, row), Spot(room))
            spot.counts.update(bin_.counts)
            spot.links.update(bin_.links)
            spot.total += bin_.total
            spot.sum_x += bin_.sum_x
            spot.sum_y += bin_.sum_y
        return sorted(spots.values(), key=lambda s: (-s.total, s.room, s.y, s.x))


def read_deaths(path, mode, level=None, live=None, retry=None):
    """The writer serialises disk access and supplies any detached deltas."""
    report = DeathReport(mode, level)
    try:
        import sqlite3
    except ImportError:
        return DeathReport(mode, level, error='Locations unavailable')
    try:
        with reader(Path(path), sqlite3, 'deaths') as db:
            if db is not None and level is None:
                # SUM alone can mask an invalid site behind positive counts
                # at another site. Reject the same rows as the level query.
                for row in db.execute('''SELECT level, cause,
                                           CASE WHEN MIN(typeof(count)='integer' AND count>0)
                                                THEN SUM(count) END
                                         FROM deaths WHERE mode=? GROUP BY level, cause''', (mode,)):
                    report.add(*row)
            elif db is not None:
                for cause, n, room, x, y, start, sx, sy in db.execute(
                        '''SELECT cause, count, room, x, y, origin_room, origin_x, origin_y
                           FROM deaths WHERE mode=? AND level=?''', (mode, level)):
                    report.add(level, cause, n, (room, x, y), (start, sx, sy))
        for pending in (retry, live):
            if pending:
                for site, n in pending.items():
                    if site.mode == mode and (level is None or level == site.level):
                        report.add(site.level, site.cause, n, site[4:7] if level else None, site[7:])
    except (OSError, ValueError, sqlite3.Error):
        return DeathReport(mode, level, error='Could not read death records')
    return report
