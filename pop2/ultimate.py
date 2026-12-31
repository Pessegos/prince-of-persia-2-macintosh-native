"""An offline race opponent, never a Hall finish or an exportable Track."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from itertools import accumulate
from threading import Event
import time

from pop2 import ghost_files
from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.ghost_track import Section
from pop2.hall_history import Finish, player_key, read_history
from pop2.speedrun import COMMUNITY, PERSONAL, ULTIMATES, Records, Target, ultimate_name


SEGMENTS = tuple(n for n in CAMPAIGN_LEVELS if n != 7)


def levels(number):
    return (6, 7) if number == 6 else (number,)


def duration(finish, number):
    rows = finish.campaign.levels
    return rows[number].ticks + (rows[7].ticks if number == 6 else 0)


@dataclass(frozen=True)
class Segment:
    number: int
    fastest: Finish
    recording: Finish | None

    @property
    def best(self):
        return duration(self.fastest, self.number)

    @property
    def recorded(self):
        return duration(self.recording, self.number) if self.recording else None


@dataclass(frozen=True)
class Ultimate:
    source: str
    uninterrupted: bool
    segments: dict[int, Segment]
    levels: dict[int, Section]
    theoretical: Target | None
    target: Target | None
    player: str = ''

    @property
    def name(self):
        return ultimate_name(self.source, self.player)


def assemble(records, resources, path=None, source=PERSONAL, *, player='', cooperate=None, checked=None, personal=None):
    """Select the fastest *compatible* recording for each common checkpoint.

    Old local times are valid even without images. A guest has no independent
    Hall result, so only a verified import can contribute to either column.
    The input lists are already filtered by Records. Their order breaks ties
    in favour of local runs, then the existing Hall order.
    """
    if source not in ULTIMATES:
        raise ValueError('Unknown Ultimate source')
    local = records.runs
    if player:
        if source != PERSONAL:
            raise ValueError('Only Personal Ultimate can select a local player')
        # Scope both replay candidates and the fallback pace before picking
        # a single segment. A missing player must never race someone else.
        key = player_key(player)
        local = [win for win in local if win.player == key]
    picks, parts = {}, {}
    if personal is not None:
        # A player inspecting both tabs in one visit already paid for the
        # local decode. Rebase private copies, never the first tab's clock.
        if (source != COMMUNITY or personal.source != PERSONAL or personal.player
                or personal.uninterrupted != records.uninterrupted):
            raise ValueError('Mismatched Ultimate preview')
        picks = {n: row.recording for n, row in personal.segments.items() if row.recording}
        parts = {n: part.for_race() for n, part in personal.levels.items()}
        eligible = []
    else:
        files = ghost_files.available(path) if local else set()
        eligible = [win for win in local if win.key in files]
    if source == COMMUNITY:
        eligible.extend(records.visitors)
    order = {f.key: i for i, f in enumerate(records.choices)}
    # Read the likely winners first. With intact clips we only decompress
    # those winners. A missing or incompatible one admits the next candidate.
    priority = Counter()
    if eligible:
        for n in SEGMENTS:
            fastest = min(eligible, key=lambda f: duration(f, n))
            priority[fastest.key] += 1
    for finish in sorted(eligible, key=lambda f: -priority[f.key]):
        def beats(n):
            other = picks.get(n)
            return other is None or (duration(finish, n), order[finish.key]) < (duration(other, n), order[other.key])

        improves = [n for n in SEGMENTS if beats(n)]
        if not improves:
            continue
        if cooperate:
            cooperate()
        track = ghost_files.read_finish(finish, resources, path, cooperate=cooperate)
        if checked:
            checked()
        if track is None:
            continue
        for n in improves:
            picks[n] = finish
            for level in levels(n):
                parts[level] = track.levels[level].for_race()
        del track

    segments, best, pace = {}, [], []
    for n in SEGMENTS:
        recording = picks.get(n)
        fastest = min(local, key=lambda f: duration(f, n), default=None)
        if recording and (not fastest or duration(recording, n) < duration(fastest, n)):
            fastest = recording
        if fastest is None:
            continue
        segments[n] = Segment(n, fastest, recording)
        for level in levels(n):
            best.append(fastest.campaign.levels[level].ticks)
            pace.append((recording or fastest).campaign.levels[level].ticks)
    theoretical = Target(tuple(accumulate(best))) if best else None
    target = Target(tuple(accumulate(pace))) if pace else None
    # Only the private section's start changes. Visits and pose times are
    # relative to its own level and remain in the source recording's clock.
    for number, part in parts.items():
        part.start = target.elapsed[number - 2] if number > 1 else 0
    return Ultimate(source, records.uninterrupted, segments, parts, theoretical, target, player)


# Share one bounded decoder across menu previews and restoration on launch.
# The worker returns a complete value, never a partially updated game object.
_DECODER = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Ultimate')


class UltimateRead:
    def __init__(self, source, uninterrupted, resources, path=None, *, records=None, personal=None, player=''):
        self.source, self.uninterrupted = source, uninterrupted
        self.player = player
        self.cancelled = Event()
        self.checked = 0
        self.future = _DECODER.submit(self._load, records, resources, path, personal)

    def _load(self, records, resources, path, personal):
        from pop2.hall_of_fame import history_path
        from pop2.replay_files import imported

        try:
            if records is None:
                guests = imported(path) if self.source == COMMUNITY else ()
                try:
                    history = read_history(history_path(path))
                except (OSError, ValueError):
                    # Match the Hall preview. Imports have independent results
                    # and can still be verified without a readable history.
                    if not guests:
                        raise
                    history = []
                records = Records(history, uninterrupted=self.uninterrupted, imports=guests)
            self._yield()
            return assemble(records, resources, path, self.source, cooperate=self._yield, checked=self._checked,
                            personal=personal, player=self.player)
        except (OSError, ValueError, MemoryError):
            return None

    def _checked(self):
        self.checked += 1

    def _yield(self):
        # The file reader can swallow an InterruptedError as an invalid
        # replay. Check cancellation between files and before publishing too.
        if self.cancelled.is_set():
            raise InterruptedError
        time.sleep(.001)

    def cancel(self):
        self.cancelled.set()
        self.future.cancel()

    def done(self):
        return self.future.done()

    def result(self):
        if not self.cancelled.is_set():
            return self.future.result()
