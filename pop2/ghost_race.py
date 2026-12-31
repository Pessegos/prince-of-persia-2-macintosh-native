"""Synchronise a passive drawing to the playable clock and ordered visits."""

from dataclasses import dataclass, field
from typing import NamedTuple

from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.ghost_files import LiveRead, read_finish
from pop2.ghost_pose import Pose
from pop2.ghost_track import Track
from pop2.ultimate import Ultimate, UltimateRead


MODES = {'off': 'Off', 'race': 'From start', 'level': 'Each level'}
PRACTICE = {'off': 'Off', 'best': 'Session best', 'personal': 'Personal best', 'run': 'This run'}
STYLES = {'original': 'Original', 'ice': 'Ice', 'gold': 'Gold'}
LEADS = (0, 1, 2, 3, 5)
OPACITIES = (35, 45, 55, 65, 75)


class Reading(NamedTuple):
    pose: Pose | None = None
    gap: int | None = None


def matching_level(reference, level, entry):
    other = reference.levels.get(level)
    if other and (level != 7 or other.entry == entry):
        return other


def locate(reference, live, run, level, room, entry, *, lead=0, sync=False, paired=False):
    """The lead only shifts the drawing. Compare unshifted entrance times.

    Leading or trailing the other player's level never selects another
    section. The same room number can mean an entirely different place.
    """
    other = matching_level(reference, level, entry)
    if not other or live.stopped:
        return Reading()
    current = run.levels.get(level)
    elapsed = current.ticks if current else 0
    part = live.levels.get(level)
    if part is not None and part.ticks != elapsed or not part and elapsed:
        return Reading()  # No trustworthy visit index after loading an older save.
    if paired:
        start = reference.levels.get(6)
        if not start:
            return Reading()
        offset = run.total.ticks - elapsed - (other.start - start.start)
    elif sync:
        offset = 0
    else:
        if run.partial:
            return Reading()
        offset = run.total.ticks - elapsed - other.start
    visit = part.current(room, live.branch) if part else None
    number = visit.number if visit else 1
    position = elapsed + offset + lead * TICKS_PER_SECOND
    rival = other.visit_at(position)
    same = rival and (room, number) == (rival.room, rival.number)
    gap = None
    if visit and visit.tick and elapsed - visit.tick < 2 * TICKS_PER_SECOND:
        checkpoint = other.time_for(visit)
        if checkpoint is not None:
            gap = visit.tick + offset - checkpoint
    return Reading(other.pose_at(position) if same else None, gap)


@dataclass
class Ghost:
    mode: str = 'off'
    practice: str = 'off'
    lead: int = 1
    style: str = 'original'
    opacity: int = 55
    source: str = ''
    reference: Track | Ultimate | None = None
    last_mode: str = 'race'
    last_practice: str = 'best'
    loading: LiveRead | UltimateRead | None = field(default=None, init=False, repr=False, compare=False)

    def __post_init__(self):
        # A player with older preferences already has a mode to return to.
        self.set_mode(self.mode)
        self.set_mode(self.practice, practicing=True)

    @classmethod
    def from_preferences(cls, prefs, clock, resources):
        ghost = cls(prefs.ghost_mode, prefs.ghost_practice, prefs.ghost_lead,
                    prefs.ghost_style, prefs.ghost_opacity,
                    last_mode=prefs.ghost_last_mode, last_practice=prefs.ghost_last_practice)
        ghost.bind(clock, resources)
        return ghost

    def choices(self):
        return dict(ghost_mode=self.mode, ghost_practice=self.practice, ghost_lead=self.lead,
                    ghost_last_mode=self.last_mode, ghost_last_practice=self.last_practice,
                    ghost_style=self.style, ghost_opacity=self.opacity)

    def set_mode(self, mode, *, practicing=False):
        if practicing:
            self.practice = mode
            if mode != 'off':
                self.last_practice = mode
        else:
            self.mode = mode
            if mode != 'off':
                self.last_mode = mode

    def displays_enabled(self, clock, *, practicing):
        if practicing:
            return clock.practice_timer or self.practice != 'off'
        return clock.enabled or self.mode != 'off'

    def toggle(self, clock, *, practicing):
        """Hide either or both displays, then bring back both in this context."""
        enable = not self.displays_enabled(clock, practicing=practicing)
        if practicing:
            clock.practice_timer = enable
            self.set_mode(self.last_practice if enable else 'off', practicing=True)
        else:
            clock.enabled = enable
            self.set_mode(self.last_mode if enable else 'off')
        return enable

    def bind(self, clock, resources, path=None, *, background=False, inspecting=False):
        """Only the chosen time can supply a picture. Never silently substitute."""
        finish = clock.target.finish if clock.target else None
        if self.loading is not None:
            if background and finish and self.source == finish.key:
                return  # A second press can reuse the same read.
            if (background and isinstance(self.loading, UltimateRead) and clock.ultimate is None
                    and self.loading.player == clock.ultimate_player
                    and self.loading.source == clock.choice and self.loading.uninterrupted == clock.uninterrupted):
                return
            self.loading.cancel()
            self.loading = None
        if clock.composite:
            self.reference, self.source = None, ''
            if clock.ultimate is not None:
                self.use_ultimate(clock.ultimate)
            elif inspecting or clock.enabled or self.mode != 'off' or self.practice == 'run':
                try:
                    self.loading = UltimateRead(clock.choice, clock.uninterrupted, resources, path,
                                                player=clock.ultimate_player)
                except (OSError, RuntimeError, MemoryError):
                    pass  # The elapsed clock still works.
        elif not finish or self.mode == 'off' and self.practice != 'run':
            self.reference, self.source = None, ''
        elif self.source != finish.key or self.reference is None:
            self.source = finish.key
            if not background:
                self.reference = read_finish(finish, resources, path)
                return
            self.reference = None
            try:
                self.loading = LiveRead(finish, resources, path)
            except (OSError, RuntimeError, MemoryError):
                pass  # The timer still works.

    def use_ultimate(self, plan):
        if plan.levels and (self.mode != 'off' or self.practice == 'run'):
            self.reference, self.source = plan, plan.source
        else:
            self.reference, self.source = None, ''

    def poll(self, clock=None):
        if self.loading is None or not self.loading.done():
            return False
        read, self.loading = self.loading, None
        if isinstance(read, UltimateRead):
            plan = read.result()
            if (clock and plan and clock.choice == plan.source and clock.uninterrupted == plan.uninterrupted
                    and clock.ultimate_player == plan.player and clock.ultimate is None):
                clock.use_ultimate(plan)
                self.use_ultimate(plan)
        else:
            self.reference = read.track
        return True

    def track_for(self, scene):
        if scene.practice is None:
            return self.reference if self.mode != 'off' else None
        if getattr(scene.practice, 'point', None) is not None:
            return None  # A partial level has no common starting line.
        if self.practice in ('best', 'personal'):
            return scene.practice_log.recording_for(scene.practice.options, personal=self.practice == 'personal')
        return self.reference if self.practice == 'run' else None

    def available(self, scene):
        """A compatible race can be temporarily out of sight or paused."""
        reference = self.track_for(scene)
        if reference is None or scene.recording.stopped:
            return False
        game = scene.game
        if scene.practice is None and self.mode == 'race' and game.campaign.partial:
            return False
        return matching_level(reference, game.level.number, game.ruins_entry) is not None

    def practice_target(self, clock):
        """Return the chosen pace and the recorded ruins route, if known."""
        if self.practice in ('best', 'personal'):
            return None, None
        if self.practice == 'run' and self.reference is not None:
            ruins = self.reference.levels.get(7)
            return clock.target, ruins.entry if ruins else None
        return (clock.target if clock.enabled else None), None

    def draw(self, scene, viewport, player, actors):
        """Draw *after* taking the clean screenshot, underneath real actors."""
        reference = self.track_for(scene)
        if (reference is None or scene.paused or scene.game_menu or scene.dev_menu or scene.demo
                or scene.combat is None or not scene.combat.player.alive or scene.death.counter >= 0
                or scene.level_complete or scene.game.entry_active or scene._opening_active()):
            return None
        game = scene.game
        active = locate(reference, scene.recording, game.campaign, game.level.number,
                        scene.room_id, game.ruins_entry, lead=self.lead,
                        sync=scene.practice is not None or self.mode == 'level',
                        paired=scene.practice is not None and scene.practice.options.paired)
        if active.pose is not None:
            from pop2.ghost_art import DRAWING_ERRORS, GhostArt

            try:
                if not hasattr(self, 'art') or self.art.kind != game.level.kind:
                    self.art = GhostArt(scene.resources, game.level.kind)
                room = scene.room_cache.get(scene.room_id)
                if room is not None:
                    self.art.overlay(viewport, active.pose, room, scene.level_map, player, actors,
                                     self.style, self.opacity, scene.world_flipped())
            except DRAWING_ERRORS:
                pass  # Keep the live picture and gap. Try again on the next pose.
        if active.gap is not None:
            return f'R{scene.room_id + 1}  {format_time(game.campaign.total.ticks)}', active.gap
        return None
