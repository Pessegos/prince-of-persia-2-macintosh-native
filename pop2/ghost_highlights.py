"""Highlights from the timed observations of one or two local replays."""

from dataclasses import dataclass

from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.ghost_bookmarks import Bookmarks
from pop2.ghost_comparison import Stretch
from pop2.ghost_markers import pins
from pop2.ghost_pose import DIED, RETRY


@dataclass(frozen=True)
class Moment:
    tick: int
    level: int
    kind: str
    amount: int = 0
    span: Stretch | None = None
    paired: bool = False

    @property
    def label(self):
        title = {'death': 'Death', 'retry': 'Restart', 'bookmark': 'Bookmark',
                 'best': 'New best', 'gain': 'Gain', 'loss': 'Loss',
                 'end': f'Level {self.level} end', 'finish': 'Finish'}[self.kind]
        return f'{title} {format_time(self.amount)}' if self.amount else title

    @property
    def levels(self):
        return '6-7' if self.paired else str(self.level)


def attempts(track):
    # A branch always starts a visit, even on a retry in the same room.
    # The last playable picture before the retry is all that survives of
    # a death. Loading a checkpoint or being revived is not a new death.
    for part in track.levels.values():
        for visit in part.visits:
            flags = part.pose_at(visit.tick).flags
            if flags & RETRY:
                yield Moment(part.start + max(0, visit.tick - 1), part.number,
                             'death' if flags & DIED else 'retry')


def previous_wins(finish, history, uninterrupted):
    if not finish or not finish.ranked or uninterrupted and finish.campaign.loads:
        return
    player = finish.player
    for other in history:
        if other.victory.id == finish.victory.id:
            break
        if other.ranked and other.player == player and not (uninterrupted and other.campaign.loads):
            yield other


def personal(track, previous, *, solo):
    """Use only the history known at the time. Never assume a level 6 exit."""
    if not previous:
        return
    fastest = min(previous, key=lambda row: row.ticks)
    changes = []
    for n, part in track.levels.items():
        if n == 6:
            continue
        levels = (6, 7) if n == 7 else (n,)
        ticks = sum(track.levels[k].ticks for k in levels)
        end = part.start + part.ticks - 1

        def elapsed(row):
            return sum(row.campaign.levels[k].ticks for k in levels)

        if ticks < min(map(elapsed, previous)):
            yield Moment(end, n, 'best', ticks, paired=n == 7)
        delta = ticks - elapsed(fastest)
        if solo and delta:
            changes.append(Moment(end, n, 'gain' if delta < 0 else 'loss', abs(delta), paired=n == 7))
    # In a solo replay only the previous best's level times are needed.
    for kind in ('gain', 'loss'):
        largest = max((m for m in changes if m.kind == kind), key=lambda m: m.amount, default=None)
        if largest:
            yield largest


def differences(pair):
    """The same passages and cues as Level times -> Compare, once per fork."""
    for n in pair.run.levels:
        analysis = pair.analyse(n)
        if n == analysis.levels[0]:
            for stretch in analysis.highlights:
                span = pair.cue(stretch)
                level = pair.run.section_at(span.start.run).number
                yield Moment(span.start.run, level, 'gain' if span.change < 0 else 'loss',
                             abs(span.change), span, len(analysis.levels) == 2)


@dataclass(frozen=True)
class Clip:
    start: int
    stop: int
    moment: Moment


CLIP_TICKS = 9 * TICKS_PER_SECOND
MAX_CLIPS = 18


def clip_for(moment, part):
    """An exit needs a run-up. At a split leave time to see the paths diverge."""
    end = part.start + part.ticks
    before = {'death': 6, 'retry': 5, 'bookmark': 4}.get(moment.kind, 3)
    start = max(part.start, moment.tick - before * TICKS_PER_SECOND)
    stop = min(end, start + CLIP_TICKS)
    return Clip(max(part.start, stop - CLIP_TICKS), stop, moment)


def montage(track, moments):
    """A bounded chronological selection. Dense events share the same footage."""
    last = next(reversed(track.levels))
    clips = []

    def include(moment):
        candidate = clip_for(moment, track.levels[moment.level])
        if any(c.stop > candidate.start and c.start < candidate.stop for c in clips):
            return
        clips.append(candidate)

    # Keep the finish and give distinct kinds of event a turn before filling
    # spare places. A long series of retries should never consume the reel.
    groups = {}
    for mark in moments:
        groups.setdefault(mark.kind, []).append(mark)
    for kind in ('gain', 'loss'):
        if kind in groups:
            groups[kind].sort(key=lambda m: -m.amount)
    for index in range(max(map(len, groups.values()), default=0)):
        for kind in ('finish', 'bookmark', 'best', 'gain', 'loss', 'death', 'retry'):
            rows = groups.get(kind)
            if rows and index < len(rows):
                include(rows[index])
                if len(clips) == MAX_CLIPS:
                    return tuple(sorted(clips, key=lambda c: c.start))
    # A clean first victory can have no other markers. Show how each level
    # ended without pretending that every exit set a new personal record.
    for n, part in track.levels.items():
        if n != last and not any(c.moment.level == n for c in clips):
            include(Moment(part.start + part.ticks - 1, n, 'end'))
            if len(clips) == MAX_CLIPS:
                break
    return tuple(sorted(clips, key=lambda c: c.start))


class Highlights:
    """One perspective. Keep the two players' personal bookmarks independent."""

    def __init__(self, track, finish=None, *, history=(), uninterrupted=False, hall=None, pair=None):
        self.track = track
        self.bookmarks = Bookmarks(track.ticks, finish, hall)
        previous = list(previous_wins(finish, history, uninterrupted))
        self.events = list(attempts(track))
        self.events.extend(personal(track, previous, solo=pair is None))
        if pair:
            self.events.extend(differences(pair))
        self.events.append(Moment(track.ticks, next(reversed(track.levels)), 'finish'))
        self.refresh()

    def refresh(self):
        stars = [Moment(t, self.track.section_at(t).number, 'bookmark') for t in self.bookmarks.points]
        self.moments = tuple(sorted(stars + self.events, key=lambda m: m.tick))
        self.clips = montage(self.track, self.moments)
        self.pins = pins(self.moments, self.track.ticks)

    def toggle(self, tick):
        saved = self.bookmarks.change(tick)
        self.refresh()
        return saved
