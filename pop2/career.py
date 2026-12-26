"""Local lifetime statistics, independent of the saveable campaign clock.

Observe the same updates as CampaignTimer. No input polling, random draws,
replay decoding or wall-clock estimates of time spent playing.
"""

from dataclasses import dataclass
from math import hypot
from time import time

from pop2.campaign_timer import CampaignTimer, TICKS_PER_SECOND
from pop2.career_store import CareerStore, Site
from pop2.temple_altar import ALTAR_LEVEL, ALTAR_ROOM
from pop2.terrain import TILE_HEIGHT, TILE_WIDTH, floor_y


def profile_path():
    from pop2.hall_of_fame import HALL_PATH

    return HALL_PATH.with_name('career.sqlite3')


def position(scene):
    """Unscaled scene anchor, including out-of-bounds X/Y on lethal falls."""
    motion, state = scene.terrain_motion, scene.sequence_state
    return motion.room, state.target_x, floor_y(motion.row) + state.current_y


def impact(scene, actor=None):
    """Take the contact point before a fatal sequence realigns the body."""
    if getattr(scene, 'career', None) is not None and (actor is None or actor is scene.combat.player):
        return position(scene)
    return None


def category(clock, practice):
    if practice:
        return 'practice'
    if clock.partial:
        return 'partial_assisted' if clock.assisted else 'partial'
    return 'assisted' if clock.assisted else 'campaign'


def opponent(level, actor_type):
    if actor_type == 2:
        if level == 14:
            return 'jaffar_copy'
        return 'bird_guard' if 10 <= level <= 13 else 'guard'
    return {4: 'skeleton', 6: 'jaffar_figure', 7: 'head_7', 8: 'head_8',
            10: 'flame_sword', 11: 'serpent'}.get(actor_type, 'opponent')


@dataclass
class Run:
    clock: CampaignTimer
    mode: str
    level: int
    started: bool = False
    attempting: bool = False
    cleared: bool = False
    streak: int = 0
    previous: tuple | None = None
    ground: tuple | None = None
    collapse: tuple | None = None
    pending: Site | None = None

    def reset_attempt(self):
        self.previous = self.ground = self.collapse = None
        self.attempting = self.cleared = False


class Career:
    """One local profile, with independent live and practice attempts."""

    def __init__(self, path=None):
        self.store = CareerStore(profile_path() if path is None else path)
        self.runs = {}
        self.until_flush = 0

    def _run(self, scene):
        practice = scene.practice is not None
        clock, level = scene.game.campaign, scene.game.level.number
        mode = category(clock, practice)
        run = self.runs.get(practice)
        if run is None or run.clock is not clock:
            self.end(practice)
            run = self.runs[practice] = Run(clock, mode, level)
        if level != run.level or mode != run.mode:
            if not (mode == run.mode and run.cleared and level == run.level + 1):
                run.streak = 0
            if level != run.level:
                # Changing assists in the altar room does not settle a
                # pending death. The shadow can still revive the Prince.
                self._commit_death(run)
                run.reset_attempt()
            run.mode, run.level = mode, level
        return run

    def count(self, scene, stat, value=1):
        run = self._run(scene)
        self.store.batch.add(run.mode, run.level, stat, value)

    def combat(self, scene, event):
        if event.kind == 'parry' and event.actor == 'player':
            self.count(scene, 'parries')
        if event.fatal_opponent is not None and (event.actor == 'guard' or event.kind == 'parry'):
            self.count(scene, 'defeated_' + opponent(scene.game.level.number, event.fatal_opponent))

    def play(self, scene, ticks):
        run = self._run(scene)
        add = self.store.batch.add
        if not run.started:
            run.started = True
            add(run.mode, run.level, 'min_tracked_at', int(time()))
            if not run.clock.loads:
                add(run.mode, run.level, 'starts')
        if not run.attempting:
            run.attempting = True
            add(run.mode, run.level, 'attempts')
        add(run.mode, run.level, 'ticks', ticks)
        self._move(scene, run)
        self.until_flush -= ticks
        if self.until_flush <= 0:
            self.flush()

    def _move(self, scene, run):
        # Compare consecutive playable poses in the same coordinate system.
        # A horizontal cut translates X by 510 and a vertical one Y by 360.
        here = position(scene)
        room, x, y = here
        if run.previous is not None:
            old_room, old_x, old_y = run.previous
            dx, rows = (scene.combat.crossing_offset(old_room, room) if room != old_room else (0, 0))
            connected = old_room == room or (dx, rows) != (0, 0)
            dx, dy = x + dx - old_x, y + rows * TILE_HEIGHT - old_y
            if connected and (dx or dy) and abs(dx) <= 2 * TILE_WIDTH and abs(dy) <= TILE_HEIGHT:
                self.store.batch.add(run.mode, run.level, 'distance_mpx', round(hypot(dx, dy) * 1000))
        run.previous = here
        motion = scene.terrain_motion
        if not (motion.falling or motion.sinking or motion.dead) and scene.sequence_state.current_y == 0:
            run.ground = here

    def loaded(self, scene):
        # The loaded clock contains the entire saved prefix. Never add it.
        self.count(scene, 'loads')
        self.flush()

    def warped(self, scene):
        run = self._run(scene)
        self._commit_death(run)
        run.streak = 0
        run.reset_attempt()
        self.count(scene, 'warps')

    def collapsing(self, scene):
        # A failed transformation on turn eight in the temple takes all
        # life before the generic death check. Wait for registration.
        self._run(scene).collapse = position(scene)

    def died(self, scene, cause, method, point=None):
        run = self._run(scene)
        if run.collapse is not None and cause == 'unknown':
            cause, point = 'transformation', run.collapse
        run.collapse = None
        point = point or position(scene)
        origin = run.ground if cause in ('fall', 'water', 'quicksand', 'lava', 'spikes') else None
        run.pending = Site(run.mode, run.level, cause, method if method is not None else -1,
                           *point, *(origin or ()))
        # The altar can resurrect him even after the retry prompt appears.
        if (run.level, scene.room_id) != (ALTAR_LEVEL, ALTAR_ROOM):
            self._commit_death(run)
            self.flush()

    def _commit_death(self, run):
        site = run.pending
        if site is not None:
            self.store.batch.deaths[site] += 1
            self.store.batch.add(site.mode, site.level, 'deaths')
            run.pending = None
            run.streak = 0

    def revived(self, scene):
        run = self._run(scene)
        run.pending = run.previous = run.ground = None
        self.count(scene, 'revivals')
        self.flush()

    def restart(self, scene, died):
        run = self._run(scene)
        self._commit_death(run)
        run.reset_attempt()
        self.count(scene, 'retries' if died else 'restarts')
        self.flush()

    def clear(self, scene):
        if getattr(scene.practice, 'point', None) is not None:
            # Keep activity and deaths in Practice, but no partial clear times.
            return
        run = self._run(scene)
        if run.cleared or not run.attempting:
            return
        run.cleared = True
        level = run.clock.levels[run.level]
        self.count(scene, 'clears')
        self.count(scene, 'clear_ticks', level.ticks)
        self.count(scene, 'min_clear_ticks', level.ticks)
        self.count(scene, 'max_clear_ticks', level.ticks)
        if level.deaths:
            run.streak = 0
        else:
            run.streak += 1
            self.count(scene, 'deathless_clears')
            self.count(scene, 'max_streak', run.streak)
        if run.level == 14 and scene.practice is None and scene.game.story.minutes > 0:
            # The win belongs to the player even if they never enter a name.
            now, total = int(time()), run.clock.total.ticks
            self.count(scene, 'wins')
            self.count(scene, 'min_win_at', now)
            self.count(scene, 'max_win_at', now)
            self.count(scene, 'min_win_ticks', total)
            self.count(scene, 'max_win_ticks', total)
        self.flush()

    def flush(self):
        self.store.flush()
        self.until_flush = 15 * TICKS_PER_SECOND

    def end(self, practice):
        run = self.runs.pop(practice, None)
        if run is not None:
            self._commit_death(run)
            self.flush()

    def close(self):
        self.end(True)
        self.end(False)
        self.store.close()
