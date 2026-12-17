"""Active play in the port, independent of the Macintosh story countdown."""

from dataclasses import dataclass, field


TICKS_PER_SECOND = 60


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
        self._level(number).ticks += round(interval_ms * TICKS_PER_SECOND / 1000)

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


@dataclass(frozen=True)
class Victory:
    """The completed run survives the switch to a fresh game after the ending."""
    campaign: CampaignTimer
    minutes: int
    frames_remaining: int
