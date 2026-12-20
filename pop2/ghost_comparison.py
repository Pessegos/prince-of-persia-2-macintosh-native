"""Shared passages and clocks for two read-only Hall recordings."""

from bisect import bisect_right
from dataclasses import dataclass, replace
from itertools import pairwise
from typing import NamedTuple

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_pose import BRANCH, Pose
from pop2.ghost_track import Track


class Crossing(NamedTuple):
    """Absolute ticks of the same event in the two recordings."""
    run: int
    target: int

    @property
    def gap(self):
        return self.run - self.target


class Stretch(NamedTuple):
    start: Crossing
    end: Crossing

    @property
    def change(self):
        return self.end.gap - self.start.gap


@dataclass(frozen=True)
class Analysis:
    levels: tuple[int, ...]
    points: tuple[Crossing, ...]

    @property
    def whole(self):
        return Stretch(self.points[0], self.points[-1])

    @property
    def highlights(self):
        """Keep the first occurrence of the biggest loss and the biggest gain."""
        parts = [Stretch(a, b) for a, b in pairwise(self.points)]
        worst = max(parts, key=lambda p: p.change)
        best = min(parts, key=lambda p: p.change)
        return tuple(p for p, show in ((worst, worst.change > 0), (best, best.change < 0)) if show)


def passages(part):
    # The same room entered from a different direction, or by reloading,
    # need not put the players in the same place. Keep that time in the
    # surrounding stretch instead of attributing it to a new passage.
    return {(before.room, visit.room, visit.number): part.start + visit.tick
            for before, visit in pairwise(part.visits)
            if not part.pose_at(visit.tick).flags & BRANCH}


def shared_passages(run, target):
    """Drop both sides of any order inversion, symmetrically and in linear time."""
    other = passages(target)
    pairs = [Crossing(t, other[key]) for key, t in passages(run).items() if key in other]
    earliest = target.start + target.ticks
    later = []
    for point in reversed(pairs):
        later.append(earliest)
        earliest = min(earliest, point.target)
    latest = target.start
    for point, limit in zip(pairs, reversed(later)):
        if latest < point.target < limit:
            yield point
        latest = max(latest, point.target)


def compatible(a, b):
    return (a.number, a.entry, a.layout) == (b.number, b.entry, b.layout)


def pose_interval(part, tick):
    """Half-open interval of a pose, in campaign ticks."""
    i = bisect_right(part.ends, tick - part.start)
    return part.start + (part.ends[i - 1] if i else 0), part.start + part.ends[i]


def analyse(run, target, level):
    """When the exits differ, measure the detour through the end of seven."""
    a, b = run.levels, target.levels
    paired = (level in (6, 7) and 7 in a and 7 in b and a[7].entry != b[7].entry)
    levels = (6, 7) if paired else (level,)
    first, last = levels[0], levels[-1]
    points = [Crossing(a[first].start, b[first].start)]
    for number in levels:
        if compatible(a[number], b[number]):
            points.extend(shared_passages(a[number], b[number]))
    end_a, end_b = a[last], b[last]
    points.append(Crossing(end_a.start + end_a.ticks, end_b.start + end_b.ticks))
    return Analysis(levels, tuple(points))


class Reading(NamedTuple):
    pose: Pose | None
    status: str
    gap: int | None


@dataclass(frozen=True)
class Comparison:
    """One perspective. The other recording shares this clock without a head start."""
    run: Track
    target: Track
    style: str = 'original'
    opacity: int = 55
    swapped: bool = False
    sync: str = 'race'
    highlight: Stretch | None = None

    def analyse(self, level):
        return analyse(self.run, self.target, level)

    def cue(self, span):
        """Skip identical opening movements without changing the measured gain.

        A long fight may play out identically before one Prince hesitates.
        Only trim complete, equal-duration poses. Seeds, check values and
        different world clocks are not visible movements.
        """
        x, y = span.start
        a, b = self.run.section_at(x), self.target.section_at(y)
        stop = min(span.end.run - x, span.end.target - y, a.start + a.ticks - x, b.start + b.ticks - y)
        elapsed = 0
        while elapsed < stop:
            p = a.pose_at(x + elapsed - a.start)
            q = b.pose_at(y + elapsed - b.start)
            if (p[:6], p.flags, p.height) != (q[:6], q.flags, q.height) or elapsed + p.duration >= stop:
                break
            elapsed += p.duration
        return Stretch(Crossing(x + elapsed, y + elapsed), span.end)

    def start(self, level):
        point = self.run.levels[level].start
        if self.highlight:
            point = max(point, self.highlight.start.run - 3 * TICKS_PER_SECOND)
        return point

    def cycle(self, step=1):
        choices = ('race', 'level', 'mark') if self.highlight else ('race', 'level')
        return replace(self, sync=choices[(choices.index(self.sync) + step) % len(choices)])

    def swap(self):
        span = self.highlight
        if span:
            span = Stretch(Crossing(*reversed(span.start)), Crossing(*reversed(span.end)))
        return replace(self, run=self.target, target=self.run, swapped=not self.swapped, highlight=span)

    def offset(self, part):
        if self.sync == 'level':
            return self.target.levels[part.number].start - part.start
        if self.sync == 'mark':
            return -self.highlight.start.gap
        return 0

    def position(self, part, tick):
        """Seek the other camera, even if it has already finished this level."""
        at = tick + self.offset(part)
        if self.sync == 'level':
            other = self.target.levels[part.number]
            at = min(at, other.start + other.ticks - 1)
        return max(0, min(self.target.ticks, at))

    def interval(self, tick):
        """Step through both poses together, and just the main one when apart."""
        part = self.run.section_at(tick)
        start, end = pose_interval(part, tick)
        offset = self.offset(part)
        other = self.target.levels[part.number]
        same = compatible(part, other)
        # Even with no rival sprite, stepping must reach the exact instant
        # the other clock starts, finishes or switches to a different route.
        origin = other.start - offset
        edges = [-offset, self.target.ticks - offset]
        if self.sync == 'level' or not same:
            edges.extend((origin, origin + other.ticks))
        for edge in edges:
            if tick < edge:
                end = min(end, edge)
            else:
                start = max(start, edge)
        if not same:
            return start, end
        visit = part.visit_at(tick - part.start)
        arrival = other.time_for(visit)
        if arrival is None:
            return start, end
        i = bisect_right(other.starts, arrival)
        departure = other.starts[i] if i < len(other.starts) else other.ticks
        if tick < origin + arrival:
            return start, min(end, origin + arrival)
        if tick >= origin + departure:
            return max(start, origin + departure), end
        left, right = pose_interval(other, tick + offset)
        return max(start, left - offset), min(end, right - offset)

    def read(self, part, tick, analysis):
        other = self.target.levels[part.number]
        offset = self.offset(part)
        at = tick + offset
        # The previous common passage is a measured split. Distance between
        # sprites is not a time difference, particularly on a detour.
        i = bisect_right(analysis.points, tick, key=lambda point: point.run)
        gap = analysis.points[i - 1].gap + offset
        if self.sync == 'level' and len(analysis.levels) > 1 and part.number == 7:
            gap = None
        if self.sync == 'mark' and tick < self.highlight.start.run:
            gap = None
        if at < 0:
            return Reading(None, 'Waiting', gap)
        if at >= self.target.ticks:
            return Reading(None, 'Finished', gap)
        local = at - other.start
        if not 0 <= local < other.ticks:
            return Reading(None, 'Level done' if self.sync == 'level' else 'Apart', gap)
        if not compatible(part, other):
            return Reading(None, 'Other route', gap)
        visit = part.visit_at(tick - part.start)
        rival = other.visit_at(local)
        if (visit.room, visit.number) != (rival.room, rival.number):
            return Reading(None, 'Apart', gap)
        return Reading(other.pose_at(local), 'Together', gap)
