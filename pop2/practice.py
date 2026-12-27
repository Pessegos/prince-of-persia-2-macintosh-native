"""Level practice sessions. A practice time never enters the Hall history."""

from dataclasses import dataclass, field, replace

from pop2.campaign_timer import LevelStats, format_time
from pop2.ghost_stage import MAX_STAGE
from pop2.ghost_track import MAX_FRAMES, Track
from pop2.practice_records import PracticeRecords
from pop2.practice_points import LIMIT as POINT_LIMIT, Point
from pop2.speedrun import Target


# Macintosh levels with mega potions up to the 12-life cap. Keeping the
# counts here lets the setup page work without loading earlier levels.
_MEGA_POTIONS = {3: 2, 4: 1, 5: 2, 6: 1, 7: 2, 8: 1}


@dataclass(frozen=True)
class PracticeOptions:
    level: int = 1
    entry: int = 1
    paired: bool = False
    life: int = 3
    skip: bool = True

    @classmethod
    def at_level(cls, number, *, skip=True):
        upgrades = sum(count for level, count in _MEGA_POTIONS.items() if level < number)
        return cls(number, life=3 + upgrades, skip=skip)

    @property
    def last(self):
        return 7 if self.paired else self.level

    @property
    def label(self):
        return 'Levels 6 and 7' if self.paired else f'Level {self.level}'

    def reference(self, target, target_entry=None, *, exit_taken=None):
        if target is None:
            return None
        if self.paired:
            return target.split(7) - target.split(5)
        # A visual replay knows the branch, unlike an older Hall time.
        if self.level in (6, 7) and target_entry is not None:
            entry = exit_taken if self.level == 6 else self.entry
            if entry == target_entry:
                return target.duration(self.level)
        return target.segment(self.level)

    def category(self, entry):
        # Compare single-level practice only on the same entrance or exit.
        # Both routes have the same endpoints for a paired attempt.
        if self.level == 6 and not self.paired:
            return replace(self, entry=entry)
        return self


@dataclass(frozen=True)
class PracticeResult:
    options: PracticeOptions
    stats: LevelStats
    entry: int
    real_seconds: float
    previous: int | None
    target: int | None
    attempt: int
    expired: bool = False
    recording: Track | None = None
    saved: bool = True
    previous_personal: int | None = None
    point: Point | None = None

    @property
    def wall_time(self):
        minutes, rest = divmod(int(self.real_seconds * 100), 6000)
        return f'{minutes}:{rest // 100:02}.{rest % 100:02}'

    @property
    def route(self):
        if self.options.level == 6:
            return 'Left exit' if self.entry == 1 else 'Right exit'
        if self.options.level == 7:
            return 'Lower entry' if self.entry == 1 else 'Upper entry'
        return ''


@dataclass
class PracticeLog:
    """Track this launch separately from private personal records."""
    best: dict[PracticeOptions, int] = field(default_factory=dict)
    attempts: dict[PracticeOptions, int] = field(default_factory=dict)
    last: PracticeOptions | None = None
    tracks: dict[PracticeOptions, Track] = field(default_factory=dict)
    last_exits: dict[PracticeOptions, int] = field(default_factory=dict)
    records: PracticeRecords | None = None

    @classmethod
    def local(cls, resources, path=None):
        return cls(records=PracticeRecords(resources, path))

    @property
    def personal(self):
        return self.records.times if self.records else {}

    def keep(self, result, track):
        opts = result.options
        if opts.level == 6 and not opts.paired:
            self.last_exits[opts.category(1)] = result.entry
        key = opts.category(result.entry)
        if self.best.get(key) != result.stats.ticks:
            return
        self.tracks.pop(key, None)
        self.tracks[key] = track
        # A long session can visit hundreds of combinations of level, life
        # and route. Evict only their pictures, never their times.
        while len(self.tracks) > 1 and (
                sum(t.count for t in self.tracks.values()) > MAX_FRAMES
                or sum(t.stage_bytes for t in self.tracks.values()) > MAX_STAGE
                or sum(p.points.size for t in self.tracks.values() for p in t.levels.values()) > POINT_LIMIT):
            del self.tracks[next(iter(self.tracks))]

    def race_key(self, options, *, personal=False):
        route = self.last_exits.get(options.category(1))
        if route is None and personal and options.level == 6 and not options.paired:
            # Before the first attempt prefer the fastest recorded exit.
            exits = [options.category(n) for n in (1, 2)]
            return min(exits, key=lambda opt: self.personal.get(opt, float('inf')))
        return options.category(route or 1)

    def recording_for(self, options, *, personal=False):
        key = self.race_key(options, personal=personal)
        if personal:
            return self.records.recording(key) if self.records else None
        return self.tracks.get(key)

    def begin(self, options, target, target_entry=None):
        self.last = options
        self.attempts[options] = self.attempts.get(options, 0) + 1
        return Attempt(options, target, self.attempts[options], target_entry=target_entry)


@dataclass
class Attempt:
    options: PracticeOptions
    target: Target | None
    number: int
    started: float | None = None
    target_entry: int | None = None
    point: Point | None = None

    def hud(self, run, level):
        return f'Practice L{level}  {format_time(run.total.ticks)}', None

    def finish(self, game, log, now, *, expired=False, recording=None):
        stats = game.campaign.total
        elapsed = max(0, now - self.started) if self.started is not None else 0
        if self.point is not None:
            return PracticeResult(self.options, stats, game.ruins_entry, elapsed, None, None,
                                  self.number, expired, point=self.point)
        key = self.options.category(game.ruins_entry)
        previous = log.best.get(key)
        if not expired and stats.ticks and (previous is None or stats.ticks < previous):
            log.best[key] = stats.ticks
            # A faster attempt with an incomplete recording invalidates the
            # old picture. Never label the slower one as the session best.
            log.tracks.pop(key, None)
        valid = not expired and recording is not None and recording.matches(game.campaign)
        target = self.options.reference(self.target, self.target_entry, exit_taken=game.ruins_entry)
        personal = log.personal.get(key)
        saved = True
        if log.records and not expired and stats.ticks > 0:
            saved = log.records.submit(key, stats.ticks, recording if valid else None)
        result = PracticeResult(self.options, stats, game.ruins_entry, elapsed, previous,
                                target, self.number, expired, recording if valid else None, saved, personal)
        if valid:
            log.keep(result, recording)
        return result
