"""Compact timed pictures. A track has no reference to a game or renderer."""

from array import array
from bisect import bisect_right
from struct import Struct, error as StructError
from typing import NamedTuple
import zlib
from zlib import crc32

from pop2.campaign_timer import CAMPAIGN_LEVELS, TICKS_PER_SECOND
from pop2.ghost_pose import BRANCH, DIED, Entrance, Pose, entrance, input_mask, sample
from pop2.ghost_scenery import Scenery, MAX_MARKS, MAX_SCENERY
from pop2.ghost_sound import MAX_CUES, Played
from pop2.ghost_stage import MAX_STAGE, Stage, valid_meters
from pop2.practice_points import LIMIT as POINT_LIMIT, Points


# In Pose order. Keep the packed bytes in memory as well as on disk. A
# 40-minute game at 12 Hz needs about 1 MiB plus the tick and visit indices.
FRAME = Struct('<BBbH4hbhHBBhhIII')
MAX_FRAMES = 120_000
MAX_VISITS = 8_192
CAPTURE_ERRORS = (ValueError, KeyError, IndexError, AttributeError, TypeError, StructError,
                  OverflowError, StopIteration, OSError)


class Visit(NamedTuple):
    room: int
    number: int
    tick: int


class Death(NamedTuple):
    """Where the race clock stopped, followed by untimed pictures of the impact."""
    number: int
    stop: int
    extra: 'Track | None' = None


class Section:
    """All attempts on one level, with times relative to its entrance."""

    def __init__(self, number, entry, layout, start):
        self.number = number
        self.entry = entry
        self.layout = layout
        self.start = start
        self.entrance = Entrance()
        self.opening = b''
        self.data = bytearray()
        self.ends = array('I')
        self.visits = []
        self.starts = array('I')
        self.by_room = {}
        self.scenery = Scenery()
        self.stage = Stage()
        self.points = Points()
        self.point_offset = 0
        self.approach = None  # Local-only point just outside a short death clip.
        self.air_lead = None  # Local drawing history outside the visible eight seconds.
        self.impact = None

    @property
    def ticks(self):
        return self.ends[-1] if self.ends else 0

    def current(self, room, branch=False):
        # Also works on the entry picture, before this room has been billed.
        if self.visits and self.visits[-1].room == room and not branch:
            return self.visits[-1]
        return Visit(room, len(self.by_room.get(room, ())) + 1, self.ticks)

    def append(self, pose):
        visit = self.current(pose.room, pose.flags & BRANCH)
        if visit.tick == self.ticks:
            if len(self.visits) >= MAX_VISITS:
                raise ValueError('Too many replay visits')
            self.starts.append(visit.tick)
            self.visits.append(visit)
            self.by_room.setdefault(pose.room, []).append(visit.tick)
        self.data.extend(FRAME.pack(*pose))
        self.ends.append(self.ticks + pose.duration)

    def pose_at(self, tick):
        if 0 <= tick < self.ticks:
            index = bisect_right(self.ends, tick)
            return Pose(*FRAME.unpack_from(self.data, index * FRAME.size))
        return None

    def visit_at(self, tick):
        if 0 <= tick < self.ticks:
            return self.visits[bisect_right(self.starts, tick) - 1]
        return None

    def scenery_before(self, visit):
        """Section and local tick under a room cut, never across a retry."""
        part = self
        if not visit.tick and part.air_lead:
            # The first room in a death clip may retain scenery from a
            # room the player left before those eight seconds began.
            part, first = part.air_lead
            visit = part.visit_at(part.ends[first] - 1)
        if not visit.tick or part.pose_at(visit.tick).flags & BRANCH:
            return None
        return part, visit.tick - 1

    def time_for(self, visit):
        times = self.by_room.get(visit.room, ())
        return times[visit.number - 1] if visit.number <= len(times) else None

    def for_race(self):
        """Keep only the passive pose and visit indices of a finished section.

        Ultimate can pick each leg from a different run. Share read-only arrays
        but give it its own start and release all the playback-only data.
        """
        section = Section(self.number, self.entry, self.layout, 0)
        section.data, section.ends = self.data, self.ends
        section.visits, section.starts, section.by_room = self.visits, self.starts, self.by_room
        return section


class Track:
    def __init__(self):
        self.levels = {}
        self.build = None
        self.pending_level = None
        self.pending_start = Entrance()
        self.opening = bytearray()
        self.count = 0
        self.marks = self.scenery_bytes = 0
        self.stage_bytes = 0
        self.cue_count = 0
        self.stage_full = False
        self.displayed = None
        self.branch = 0
        self.stopped = False
        self.dying = self.last_death = None
        self.completed = None
        self.point_source = None
        self.point_bytes = 0
        self.point_pending = None

    @property
    def ticks(self):
        return sum(part.ticks for part in self.levels.values())

    def section_at(self, tick):
        return next((part for part in self.levels.values()
                     if part.start <= tick < part.start + part.ticks), None)

    def matches(self, run):
        return (not self.stopped and bool(self.count)
                and {n: p.ticks for n, p in self.levels.items()} ==
                {n: row.ticks for n, row in run.levels.items() if row.ticks})

    def start_level(self, number, entry, layout):
        if (number not in CAMPAIGN_LEVELS or number <= max(self.levels, default=0)
                or entry != 1 and (entry != 2 or number != 7)):
            raise ValueError('Invalid replay level or entrance')
        if self.levels:
            self.point_bytes += next(reversed(self.levels.values())).points.seal()
        self.levels[number] = Section(number, entry, layout, self.ticks)
        if self.pending_level == number:
            self.levels[number].entrance = self.pending_start
            self.levels[number].opening = bytes(self.opening)
        return self.levels[number]

    def prepare(self, scene):
        """Observe the starting RNG before the scripted escape consumes it."""
        if self.stopped:
            return
        try:
            number = scene.game.level.number
            if number in self.levels or scene.combat is None:
                return
            if number != self.pending_level:
                self.pending_level = number
                self.pending_start = entrance(scene)
                self.opening.clear()
            if (scene.game.entry_active or scene._opening_active()) and len(self.opening) < 255:
                self.opening.append(input_mask(scene))
        except CAPTURE_ERRORS:
            # Missing diagnostic metadata must not interrupt a playable level.
            self.pending_start = Entrance()
            self.opening.clear()

    def record(self, scene, duration, *, continuation=False):
        if self.stopped:
            return
        if self.count >= MAX_FRAMES:
            self.stopped = True
            return
        try:
            if self.branch & DIED:
                self.last_death = self.dying
            # A revival at the altar can resume play without a retry.
            self.dying = None
            # The exit override only applies during the story break.
            self.completed = None
            game = scene.game
            number = game.level.number
            entry = game.ruins_entry if number == 7 else 1
            part = self.levels.get(number)
            if part is None:
                part = self.start_level(number, entry, crc32(game.level.data))
            elif part.entry != entry or number != next(reversed(self.levels)):
                # A development warp can revisit levels in arbitrary order.
                self.stopped = True
                return
            check = len(part.ends) % 60 == 0 or bool(self.branch)
            pose = sample(scene, duration, checkpoint=check)
            if self.branch:
                pose = pose._replace(flags=pose.flags | self.branch)
                self.branch = 0
            size = part.scenery.observe(scene, part.ticks)
            if size:
                self.marks += 1
                self.scenery_bytes += size
                if self.marks > MAX_MARKS or self.scenery_bytes > MAX_SCENERY:
                    self.stopped = True
                    return
            part.append(pose)
            self.count += 1
            self.record_stage(scene, part, pose, continuation=continuation)
            if not continuation and self.point_bytes < POINT_LIMIT:
                self.record_point(scene, part, pose)
        except CAPTURE_ERRORS:
            # A missing picture in a custom level must not stop play or
            # shorten a run. Keep the clock and discard the incomplete track.
            self.stopped = True

    def record_death(self, scene, interval_ms):
        """Retain the animation separately. Never advance the race or its ghost.

        The final pose can wait for audio, then for input indefinitely. Take
        only the action and its short settling time, even if audio gets stuck.
        """
        if self.stopped or self.branch or not self.count or scene.death.can_restart:
            return
        number = scene.game.level.number
        if number not in self.levels:
            return
        if self.dying is None:
            self.dying = Death(number, self.levels[number].ticks, Track())
        extra = self.dying.extra
        if extra.ticks >= 4 * TICKS_PER_SECOND:
            return
        extra.displayed, self.displayed = self.displayed, None
        extra.record(scene, round(interval_ms * TICKS_PER_SECOND / 1000), continuation=True)

    def observe_display(self, scene, drawn):
        """A key may start a move or change the final battle before the next
        timed update. Save what the player saw, separately from the race pose.
        """
        if self.stopped or self.stage_full:
            return
        from pop2.ghost_capture import capture

        self.point_pending = None
        try:
            key = id(scene.game), scene.combat.world_frame, scene.room_id
            self.displayed = key, capture(scene, drawn)
        except CAPTURE_ERRORS:
            self.displayed = None
            return
        if (self.point_bytes < POINT_LIMIT and not getattr(scene, 'paused', False)
                and getattr(scene, 'recording', None) is self):
            from pop2.practice_state import capture_point

            self.point_pending = key, capture_point(scene)

    def record_point(self, scene, part, pose):
        from pop2.practice_state import capture_point

        pending, self.point_pending = self.point_pending, None
        key = id(scene.game), pose.world_frame, pose.room
        raw = pending[1] if pending and pending[0] == key else capture_point(scene)
        try:
            self.point_bytes += part.points.append(len(part.ends) - 1, raw)
        except (ValueError, zlib.error):
            # Damaged private history must never invalidate a visual replay.
            self.point_bytes = POINT_LIMIT

    def observe_meters(self, scene, meters):
        """Attach the HUD to the same picture without selecting an opponent again."""
        if (self.displayed and self.displayed[0] == (id(scene.game), scene.combat.world_frame, scene.room_id)
                and meters and valid_meters(*meters)):
            self.displayed[1]['meters'] = [meters]

    def record_stage(self, scene, part, pose, *, continuation=False):
        """A missing actor or unsupported drawing must not break the race."""
        if self.stage_full:
            return
        from pop2.ghost_capture import capture

        try:
            shown, self.displayed = self.displayed, None
            key = id(scene.game), pose.world_frame, pose.room
            groups = shown[1] if shown and shown[0] == key else capture(scene)
            if not continuation and 'air' in groups and part.stage.air_seed != groups['air'][0][0]:
                from pop2.ghost_air import opening

                opening(groups, scene.level_renderer)
            # The pose already supplies the common case of the Prince alone.
            if groups.get('meters') == [(pose.life, pose.capacity, 0)]:
                del groups['meters']
            played = getattr(getattr(scene, 'audio', None), 'played', None)
            if isinstance(played, Played):
                first = not continuation and (len(part.ends) == 1 or bool(pose.flags & BRANCH))
                events = played.take(scene.audio, first=first)
                if self.cue_count + len(events) <= MAX_CUES:
                    groups['sound'] = events
            size = part.stage.append(len(part.ends) - 1, groups, MAX_STAGE - self.stage_bytes)
            if size:
                self.stage_bytes += size
                self.cue_count += len(groups.get('sound', ()))
            else:
                self.stage_full = True
        except CAPTURE_ERRORS:
            # Use the original solo picture for this sample only.
            return

    def first_difference(self, other):
        """First differing timed observation, including inputs, seeds and checks."""
        for n in sorted(self.levels.keys() | other.levels.keys()):
            a, b = self.levels.get(n), other.levels.get(n)
            if (not a or not b or (a.entry, a.layout) != (b.entry, b.layout)
                    or a.entrance != b.entrance or a.opening != b.opening):
                return n, 0
            changes = sorted(set(a.scenery.ticks) | set(b.scenery.ticks))
            different = next((t for t in changes if a.scenery.at(t) != b.scenery.at(t)), None)
            if a.data == b.data:
                if different is not None:
                    return n, different
                continue
            for i in range(min(len(a.ends), len(b.ends))):
                if FRAME.unpack_from(a.data, i * FRAME.size) != FRAME.unpack_from(b.data, i * FRAME.size):
                    tick = a.ends[i - 1] if i else 0
                    return n, min(tick, different) if different is not None else tick
            return n, min(a.ticks, b.ticks, different if different is not None else a.ticks)
        return None
