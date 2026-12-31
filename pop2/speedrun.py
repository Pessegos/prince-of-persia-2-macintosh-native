"""Optional comparisons against the Hall's active-play clock.

All calculations use the original integer ticks. The Hall stores durations,
not the level-six exit. Both routes meet at the start of level eight.
"""

from dataclasses import dataclass, field
from itertools import accumulate
from typing import TYPE_CHECKING

from pop2.campaign_timer import CAMPAIGN_LEVELS, TICKS_PER_SECOND, format_time
from pop2.hall_history import Finish, clean_name, ranking

if TYPE_CHECKING:
    from pop2.ultimate import Ultimate


PERSONAL = 'ultimate-personal'
COMMUNITY = 'ultimate-community'
# Keep the stored source IDs stable when changing the tab labels.
ULTIMATES = {PERSONAL: 'Local', COMMUNITY: 'Community'}


def ultimate_name(source, player):
    return 'Ultimate - ' + player if player else ULTIMATES[source] + ' Ultimate'


def signed_time(ticks):
    """Negative means ahead, positive means behind."""
    sign = '-' if ticks < 0 else '+' if ticks > 0 else ''
    return sign + format_time(abs(ticks))


@dataclass(frozen=True)
class Target:
    """A fixed pace for this game, even if a faster finish is recorded."""
    elapsed: tuple[int, ...]
    finish: Finish | None = None  # A composite pace has no single finish.

    @classmethod
    def from_finish(cls, finish):
        if not finish.ranked:
            raise ValueError('Only ranked finishes have comparable splits')
        return cls(tuple(accumulate(finish.campaign.levels[n].ticks for n in CAMPAIGN_LEVELS)), finish)

    @property
    def ticks(self):
        return self.elapsed[-1]

    def split(self, level):
        # The exit of six is not a common checkpoint across the two routes.
        return None if level == 6 else self.elapsed[level - 1]

    def segment(self, level):
        if level in (6, 7):
            return None
        return self.duration(level)

    def duration(self, level):
        """Only compare individual ruins times when both routes are known."""
        return self.elapsed[level - 1] - (self.elapsed[level - 2] if level > 1 else 0)


class Records:
    """All eligible finishes, including those outside the five Hall places."""

    def __init__(self, history, *, uninterrupted=False, imports=()):
        self.uninterrupted = uninterrupted
        self.runs = ranking(history, uninterrupted=uninterrupted)
        # Visitors are explicit opponents only. Community opts into this
        # separate list without changing Best levels or Sum of best.
        self.visitors = [f for f in imports if f.shared and f.ranked
                         and not (uninterrupted and f.campaign.loads)]
        self.choices = self.runs + self.visitors
        self.best = {}
        self.pair = None
        self.theoretical = None
        if not self.runs:
            return
        for n in CAMPAIGN_LEVELS:
            self.best[n] = min(f.campaign.levels[n].ticks for f in self.runs)
        # Keep the two individual records for display. Only combine times
        # from a single traversal of six and seven for the theoretical pace.
        pair = min(self.runs, key=lambda f: f.campaign.levels[6].ticks + f.campaign.levels[7].ticks)
        segments = self.best.copy()
        for n in (6, 7):
            segments[n] = pair.campaign.levels[n].ticks
        self.pair = segments[6] + segments[7]
        self.theoretical = Target(tuple(accumulate(segments[n] for n in CAMPAIGN_LEVELS)))

    def target(self, key):
        if key == 'sum':
            return self.theoretical
        if key == 'best' and self.runs:
            return Target.from_finish(self.runs[0])
        selected = next((f for f in self.choices if f.key == key), None)
        return Target.from_finish(selected) if selected else None


@dataclass(frozen=True)
class Split:
    level: int
    elapsed: int | None
    target: int | None

    @property
    def difference(self):
        if self.elapsed is None or self.target is None:
            return None
        return self.elapsed - self.target


def splits(run, through, target=None):
    """Cumulative times up to the last completed level. Never fill gaps.

    On a partial run we still know the individual times, but there is no
    reliable elapsed time from the campaign start. A live level is unfinished.
    """
    elapsed = 0
    for level in CAMPAIGN_LEVELS:
        stats = run.levels.get(level)
        if run.partial or level > through or elapsed is None or not stats or not stats.ticks:
            elapsed = None
        else:
            elapsed += stats.ticks
        yield Split(level, elapsed, target.split(level) if target else None)


@dataclass
class Speedrun:
    """Live display and target, independent of the save and story clocks."""
    enabled: bool = False
    choice: str = 'best'
    uninterrupted: bool = False
    target: Target | None = None
    practice_timer: bool = True
    ultimate: 'Ultimate | None' = field(default=None, repr=False, compare=False)
    ultimate_player: str = ''

    @property
    def composite(self):
        return self.choice in ULTIMATES

    @classmethod
    def from_preferences(cls, preferences):
        clock = cls(preferences.speedrun_timer, preferences.speedrun_target, preferences.speedrun_no_loads,
                    practice_timer=preferences.practice_timer)
        if clock.choice == PERSONAL:
            clock.ultimate_player = clean_name(preferences.speedrun_ultimate_player).strip()
        if clock.enabled or preferences.ghost_mode != 'off' or preferences.ghost_practice == 'run':
            clock.ensure_target()
        return clock

    def choices(self):
        return dict(speedrun_timer=self.enabled, speedrun_target=self.choice,
                    speedrun_ultimate_player=self.ultimate_player,
                    speedrun_no_loads=self.uninterrupted, practice_timer=self.practice_timer)

    def ensure_target(self):
        """A shortcut may be the first request for a comparison this session."""
        from pop2.hall_history import read_history
        from pop2.hall_of_fame import history_path

        # An Ultimate pace needs the exact same compatibility checks as the
        # drawing. Ghost.bind restores the two together on a worker.
        if self.target is None and self.choice != 'clock' and not self.composite:
            try:
                self.refresh([] if self.choice.startswith('import-') else read_history(history_path()))
            except (OSError, ValueError):
                pass  # The clock works without a target, even with an unreadable history.

    def refresh(self, history, path=None):
        from pop2.replay_files import lookup

        if self.composite:
            self.ultimate = self.target = None
            return
        guest = lookup(self.choice, path) if self.choice.startswith('import-') else None
        self.target = Records(history, uninterrupted=self.uninterrupted,
                              imports=[guest] if guest else ()).target(self.choice)

    def select(self, records, choice):
        self.ultimate = None
        self.ultimate_player = ''
        self.choice = choice
        self.target = records.target(choice)

    def use_ultimate(self, plan):
        self.choice, self.ultimate, self.target = plan.source, plan, plan.target
        self.ultimate_player = plan.player

    def hud(self, run, level, complete=False):
        """Return a short label and signed difference for the lower status bar."""
        if not self.enabled:
            return None
        current = run.levels.get(level)
        # Carry the split across the cutscene for three playable seconds.
        # The beach, horse leap and spell can cut straight to another scene.
        previous = level if complete else level - 1
        if (previous in run.levels and (complete or not current or current.ticks < 3 * TICKS_PER_SECOND)):
            split = next(row for row in splits(run, previous, self.target) if row.level == previous)
            label = f'L{previous} ' + format_time(split.elapsed if split.elapsed is not None
                                                  else run.levels[previous].ticks)
            return label, split.difference
        prefix = 'Partial ' if run.partial else 'Assisted ' if run.assisted else ''
        return prefix + format_time(run.total.ticks), None
