"""Active play in the port, independent of the Macintosh story countdown."""

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


TICKS_PER_SECOND = 60
CAMPAIGN_LEVELS = tuple(range(1, 15))


def format_time(ticks):
    """Display hundredths, keeping the original ticks for comparisons."""
    minutes, rest = divmod(ticks, 60 * TICKS_PER_SECOND)
    seconds, fraction = divmod(rest, TICKS_PER_SECOND)
    return f'{minutes}:{seconds:02}.{fraction * 100 // TICKS_PER_SECOND:02}'


@dataclass
class LevelStats:
    ticks: int = 0
    deaths: int = 0
    restarts: int = 0


@dataclass
class CampaignTimer:
    levels: dict[int, LevelStats] = field(default_factory=dict)
    assisted: bool = False
    partial: bool = False
    loads: int = 0

    def _level(self, number):
        if number not in self.levels:
            self.levels[number] = LevelStats()
        return self.levels[number]

    def advance(self, number, interval_ms):
        # Both simulation rates have exact durations in ticks. Sample the
        # pose before controls can switch between exploration and combat.
        ticks = round(interval_ms * TICKS_PER_SECOND / 1000)
        self._level(number).ticks += ticks
        return ticks

    def restart(self, number, *, died):
        # Commit a failure on retry. The altar can revive the Prince after
        # a registered death without ending the attempt.
        level = self._level(number)
        if died:
            level.deaths += 1
        else:
            level.restarts += 1

    @property
    def total(self):
        rows = self.levels.values()
        return LevelStats(sum(row.ticks for row in rows), sum(row.deaths for row in rows),
                          sum(row.restarts for row in rows))

    def to_record(self):
        """One format for the timer in progress saves and finished games."""
        return {
            'assisted': self.assisted, 'partial': self.partial, 'loads': self.loads,
            'levels': {str(number): asdict(stats) for number, stats in self.levels.items()},
        }

    @classmethod
    def from_record(cls, value):
        def count(n):
            return type(n) is int and 0 <= n < 2**53

        if (not isinstance(value, dict) or set(value) != {'assisted', 'partial', 'loads', 'levels'}
                or type(value['assisted']) is not bool or type(value['partial']) is not bool
                or not count(value['loads']) or not isinstance(value['levels'], dict)
                or set(value['levels']) - {str(number) for number in CAMPAIGN_LEVELS}):
            raise ValueError('Invalid saved campaign')
        levels = {}
        for key, row in value['levels'].items():
            if (not isinstance(row, dict) or set(row) != {'ticks', 'deaths', 'restarts'}
                    or not all(count(n) for n in row.values())):
                raise ValueError('Invalid level statistics')
            levels[int(key)] = LevelStats(**row)
        return cls(levels, value['assisted'], value['partial'], value['loads'])


@dataclass(frozen=True)
class Victory:
    """The completed run survives the switch to a fresh game after the ending."""
    campaign: CampaignTimer
    minutes: int
    frames_remaining: int
    # Issued once by the ending, never by the dialog or a save retry.
    id: str = field(default_factory=lambda: uuid4().hex)
    finished_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
