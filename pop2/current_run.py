"""Views of a paused recording. No game state, score or victory is constructed."""

from bisect import bisect_right
from copy import copy, deepcopy
from dataclasses import dataclass
from functools import cached_property

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_pose import BRANCH, DIED, RETRY
from pop2.ghost_scenery import MARK, MAX_MARKS, MAX_SCENERY
from pop2.ghost_sound import AMBIENT, MAX_CUES, MUSIC, SILENCE, START, STOP, valid_event
from pop2.ghost_stage import LIMITS, MAX_STAGE
from pop2.ghost_track import Death, MAX_FRAMES, Track


LEAD = 8 * TICKS_PER_SECOND


def latest_death(track):
    """Old and restored recordings know only the last pose before a retry."""
    if track.dying:
        return track.dying
    if track.last_death:
        return track.last_death
    branch = RETRY | DIED
    for part in reversed(track.levels.values()):
        for visit in reversed(part.visits):
            if visit.tick and part.pose_at(visit.tick).flags & branch == branch:
                return Death(part.number, visit.tick)


def _carry(part, attempt, first):
    """Enter a short clip with the current score and surf, never old strikes."""
    from pop2.audio import SURF_CUE

    start = part.ends[first - 1] if first else 0
    music = surf = None
    for index, events in part.stage.sounds:
        if index >= first:
            break
        tick = part.ends[index - 1] if index else 0
        if tick < attempt:
            continue
        for kind, cue, arg in events:
            if kind in (MUSIC, AMBIENT):
                music = kind, cue, arg + start - tick
            elif kind == SILENCE:
                music = None
            if cue == SURF_CUE and kind in (START, STOP):
                surf = (kind, cue, arg) if kind == START else None
    return [event for event in (music, surf) if event and valid_event(*event)]


def _append(target, source, first=0, stop=None, carry=()):
    """Rebase a few seconds of full pictures, scenery changes and sound cues."""
    part = target.levels[source.number]
    last = source.ticks if stop is None else stop
    for index in range(first, bisect_right(source.ends, last)):
        tick = source.ends[index - 1] if index else 0
        pose = source.pose_at(tick)
        if not part.ticks:
            # The restart that began this attempt is outside the clip.
            pose = pose._replace(flags=pose.flags & ~(BRANCH | DIED))
        drawing = source.scenery.at(tick)
        if drawing and drawing != part.scenery.at(part.ticks):
            part.scenery.ticks.append(part.ticks)
            part.scenery.values.append(drawing)
            target.scenery_bytes += MARK.size + len(drawing)
            target.marks += 1
        groups = source.stage.at(index)
        if groups:
            remaining = MAX_STAGE - target.stage_bytes
            size = 0
            if carry:
                events = [*carry, *groups.get('sound', ())]
                carried = dict(groups, sound=events[-LIMITS['sound']:])
                try:
                    size = part.stage.append(len(part.ends), carried, remaining)
                    if size:
                        groups = carried
                except ValueError:
                    # A full drawing can fit without the extra ambience.
                    pass
                carry = ()
            if not size:
                size = part.stage.append(len(part.ends), groups, remaining)
            if not size:
                raise ValueError('Replay stage full')
            target.stage_bytes += size
            target.cue_count += len(groups.get('sound', ()))
        part.append(pose)
        target.count += 1
    if (target.marks > MAX_MARKS or target.scenery_bytes > MAX_SCENERY
            or target.cue_count > MAX_CUES or target.count > MAX_FRAMES):
        raise ValueError('Replay full')


def _extra(death):
    if death.extra and death.extra.count and not death.extra.stopped:
        return death.extra.levels.get(death.number)


def death_clip(track, death):
    """Stop at the impact. Never show a previous attempt or the following retry."""
    from pop2.practice_points import earlier_approach

    part = track.levels[death.number]
    attempt = 0
    for visit in reversed(part.visits):
        if visit.tick < death.stop and part.pose_at(visit.tick).flags & BRANCH:
            attempt = visit.tick
            break
    first = bisect_right(part.ends, max(attempt, death.stop - LEAD))
    clip = Track()
    clip.build = track.build
    section = clip.start_level(part.number, part.entry, part.layout)
    section.points = part.points
    section.point_offset = first
    if not first:
        section.opening, section.entrance = part.opening, part.entrance
    elif part.stage.air_starts:
        # A clipped timeline has its own sound, controls and practice range.
        # Only the particle renderer may look back into the original pictures.
        section.air_lead = part, first
    _append(clip, part, first, death.stop, _carry(part, attempt, first))
    section.approach = earlier_approach(track, part, first, attempt)
    if extra := _extra(death):
        section.impact = len(section.ends)
        _append(clip, extra)
    return clip


def _with_impact(track, extra):
    """Only the final section needs a private writable copy for the untimed end."""
    view = copy(track)
    view.levels = track.levels.copy()
    view.levels[extra.number] = deepcopy(track.levels[extra.number])
    view.levels[extra.number].impact = len(view.levels[extra.number].ends)
    view.dying = view.last_death = view.displayed = None
    try:
        _append(view, extra)
    except ValueError:
        # Even a recording at the file limit still has all its timed frames.
        return track
    return view


@dataclass(frozen=True)
class CurrentRun:
    """The Hall owns this view only for the duration of a pause."""

    track: Track
    completed: int | None
    death: Death | None
    missing_start: bool
    practice: bool = False

    @classmethod
    def paused(cls, track, campaign, through, *, practice=False):
        if not track or track.stopped or not track.count:
            return None
        through = max(through, track.completed or 0)
        missing = not track.matches(campaign) or (campaign.partial and not practice)
        completed = None
        if through in track.levels and through in campaign.levels:
            if track.levels[through].ticks == campaign.levels[through].ticks:
                completed = through
        return cls(track, completed, latest_death(track), missing, practice)

    @property
    def ending(self):
        return 'impact' if self.track.dying and not self.track.branch else 'recording'

    @cached_property
    def replay(self):
        # A pause can include many redraws, watches and a save. Extend once.
        extra = _extra(self.track.dying) if self.ending == 'impact' else None
        return _with_impact(self.track, extra) if extra else self.track

    def last_level(self):
        if self.completed:
            # A shallow view is enough: playback only reads the section.
            part = copy(self.track.levels[self.completed])
            part.start = 0
            clip = Track()
            clip.build = self.track.build
            clip.levels[part.number] = part
            clip.count = len(part.ends)
            clip.marks = len(part.scenery.ticks)
            clip.scenery_bytes = sum(MARK.size + len(s) for s in part.scenery.values)
            clip.stage_bytes = len(part.stage.data)
            clip.cue_count = part.stage.cue_count
            return clip

    def last_death(self):
        if self.death:
            return death_clip(self.track, self.death)
