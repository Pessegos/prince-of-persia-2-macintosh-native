"""Browse recordings without changing the race until the player opts in."""

from dataclasses import dataclass, field
from pathlib import Path

from pop2 import ghost_files
from pop2.ghost_race import Ghost, LEADS, MODES, OPACITIES, PRACTICE, STYLES
from pop2.ghost_track import Track
from pop2.hall_history import Finish
from pop2.ultimate import Ultimate


AMBIENCE_MODES = {None: 'As recorded', True: 'On', False: 'Off'}


def cycle(values, value, step):
    choices = tuple(values)
    return choices[(choices.index(value) + step) % len(choices)]


@dataclass
class GhostPage:
    settings: Ghost = field(default_factory=Ghost)
    ids: set = field(default_factory=set)
    path: Path | None = None
    resources: object = None
    origin: str = 'home'
    selected: Finish | None = None
    track: Track | None = None
    ultimate: Ultimate | None = None
    waiting: bool = False
    viewer: object = None
    watch_return: tuple | None = ('', 'timer')
    runs: list = field(default_factory=list)
    filtered_recordings: bool = False
    save_error: bool = False

    @property
    def trial(self):
        return self.origin == 'result'

    @property
    def eligible(self):
        return bool(self.ultimate or self.track and self.selected and self.selected.ranked)

    def active(self, clock):
        if self.ultimate:
            return self.ultimate is clock.ultimate
        return bool(self.eligible and clock.target and clock.target.finish == self.selected)

    def open(self, page, finish=None):
        if page.view != 'ghost':
            self.origin = '' if finish else page.view
        self.runs = [f for f in page.records.choices if f.key in self.ids]
        self.ultimate = None
        self.waiting = bool(not self.trial and not finish and page.clock.composite
                            and page.clock.ultimate is None and self.settings.loading)
        if self.waiting:
            # Do not present an arbitrary single finish as the active ghost.
            self.selected = self.track = None
            page.view, page.focus = 'ghost', 'back'
            return 'changed'
        if self.trial:
            self.selected, self.track = None, page.result.recording
        elif not finish and page.clock.ultimate and page.clock.ultimate.levels:
            self.ultimate = page.clock.ultimate
            self.selected = self.track = None
        else:
            if not finish and page.clock.target and page.clock.target.finish in self.runs:
                finish = page.clock.target.finish
            self.preview(finish or next(iter(self.runs), None))
        self.filtered_recordings = (not (self.selected or self.trial or self.ultimate or self.runs)
                                    and page.hidden_by_no_loads(imports=True, recordings=True))
        page.view = 'ghost'
        page.focus = 'mode' if self.eligible else 'watch' if self.track else 'practice_mode'
        return 'changed'

    def preview(self, finish):
        self.ultimate = None
        self.selected = finish
        self.track = self.recording(finish)

    def recording(self, finish):
        if finish and self.resources is not None:
            return ghost_files.read_finish(finish, self.resources, self.path)

    def watch(self, page, track, *, comparison=None, start=0, finish=None, uninterrupted=False, highlights=False,
              ending='finish', direct=False, saved=None):
        """Return to the invoking screen, including a Hall row outside Speedrun."""
        from pop2.ghost_highlights import Highlights
        from pop2.ghost_viewer import RouteViewer
        from pop2.preferences import load_preferences

        if comparison:
            finish = page.reviewing
            uninterrupted = page.review_uninterrupted
        if saved:
            ending = saved.ending
        options = dict(history=page.history, hall=self.path, uninterrupted=uninterrupted)
        timelines = {track: Highlights(track, finish, pair=comparison, ending=ending, saved=saved, **options)}
        if comparison:
            other = comparison.target
            timelines[other] = Highlights(other, page.comparison.finish, pair=comparison.swap(), **options)
        story = finish is not None or ending in ('recording', 'end', 'impact')
        self.viewer = RouteViewer(track, self.resources, comparison=comparison, timelines=timelines,
                                  story=story, victory=finish is not None)
        if ending == 'death' and len(track.levels) == 1:
            from pop2.practice_points import death_targets

            self.viewer.death_targets = death_targets(track)
        preferences = load_preferences()
        self.viewer.markers = preferences.replay_markers
        self.viewer.cutscenes = story and preferences.replay_cutscenes
        if start:
            self.viewer.seek(start)
        if highlights:
            self.viewer.watch_highlights()
        self.watch_return = None if direct else (page.view, page.focus)
        page.view, page.focus = 'watch', 'play'
        return 'watch_route'

    def controls(self, page):
        if self.waiting:
            return ['back']
        items = []
        if not self.trial and self.runs:
            items.append('recording')
        if self.eligible:
            items.append('mode')
        items.extend(('practice_mode', 'lead', 'style', 'opacity'))
        if self.track:
            items.append('watch')
        if not page.practicing and (not self.trial or page.log.recording_for(
                page.result.options, personal=self.settings.practice == 'personal')):
            items.append('train')
        return [*items, 'back']

    def practice_mode(self, clock):
        mode = self.settings.practice
        return 'off' if mode == 'run' and not self.active(clock) else mode

    def change(self, page, key, step):
        ghost = self.settings
        if key == 'mode':
            mode = ghost.mode if self.active(page.clock) else 'off'
            ghost.set_mode(cycle(MODES, mode, step))
            if ghost.mode != 'off':
                self.select_target(page)
                page.clock.enabled = True
        elif key == 'practice_mode':
            choices = [mode for mode in PRACTICE
                       if (mode != 'run' or self.eligible)
                       and (mode != 'personal' or page.log.personal or ghost.practice == mode)]
            ghost.set_mode(cycle(choices, self.practice_mode(page.clock), step), practicing=True)
            if ghost.practice != 'off':
                page.clock.practice_timer = True
            if ghost.practice == 'run':
                self.select_target(page)
        else:
            values = {'lead': LEADS, 'style': STYLES, 'opacity': OPACITIES}[key]
            setattr(ghost, key, cycle(values, getattr(ghost, key), step))
        return 'speedrun_update'

    def select_target(self, page):
        if self.ultimate:
            return  # Keep the composite target while changing how to race it.
        if self.selected.campaign.loads and page.clock.uninterrupted:
            page.clock.uninterrupted = False
            page.refresh()
            self.runs = [f for f in page.records.choices if f.key in self.ids]
        page.clock.select(page.records, self.selected.key)
        self.settings.source = self.selected.key
        self.settings.reference = self.track

    def activate(self, page, *, x=None, step=1):
        key = page.focus
        if page.view == 'watch':
            if self.viewer.panel:
                return self.viewer.panel.activate(page, step=step, x=x)
            if key == 'highlights':
                self.open_highlights(page)
            elif key == 'practice_here':
                return self.tool(page, 'p')
            elif key == 'marker':
                pin = self.viewer.pin_at(x)
                if pin and pin.count > 1:
                    self.open_highlights(page)
                    self.viewer.panel.locate(page, pin.moment)
                else:
                    if pin:
                        self.viewer.show_moment(pin.moment, play=True)
                    page.focus = 'play'
            else:
                self.viewer.activate(key, x=x, step=step)
                if key == 'full':
                    page.focus = 'play'
        elif page.view == 'ghost_runs':
            if isinstance(key, int):
                self.preview(page.visible[key])
                page.candidates = page.records.runs
                page.view, page.focus = 'ghost', 'mode' if self.eligible else 'recording'
            else:
                page.turn_page(1 if key == 'next' else -1)
        elif key == 'recording':
            page.list_runs('ghost_runs', self.runs, selected=self.selected)
        elif key == 'watch':
            return self.watch(page, self.track, finish=self.selected, uninterrupted=page.clock.uninterrupted)
        elif key == 'train':
            if self.trial:
                mode = 'personal' if self.settings.practice == 'personal' else 'best'
                self.settings.set_mode(mode, practicing=True)
                page.clock.practice_timer = True
                page.options = page.result.options
                page.view, page.focus = 'result', 'retry'
                return 'ghost_retry'
            page.show_practice()
        else:
            return self.change(page, key, step)
        return 'changed'

    def back(self, page):
        if page.view == 'watch':
            if self.viewer.panel:
                return self.viewer.panel.close(page)
            self.viewer.close()
            self.viewer = None
            if self.watch_return is None:
                page.view = ''
                return 'hall_close'
            page.view, page.focus = self.watch_return
        elif page.view == 'ghost_runs':
            page.candidates = page.records.runs
            page.view, page.focus = 'ghost', 'recording'
        else:
            self.track = self.selected = self.ultimate = None
            self.waiting = False
            page.view, page.focus = self.origin, 'ghost'
        return 'changed'

    def tool(self, page, key, *, exact=False):
        from pop2.ghost_tools import open_tool

        return open_tool(page, key, exact=exact)

    def open_highlights(self, page):
        from pop2.ghost_highlight_menu import HighlightMenu

        self.viewer.panel = HighlightMenu(self.viewer)
        page.focus = 'reel'

    def watch_hover(self, page, target, x, y):
        view = self.viewer
        if view.panel:
            return view.panel.focus(page, target)
        near = x is not None and y is not None and 1 <= x < 511 and 319 <= y < 384
        changed = view.hover(x if target in ('seek', 'marker') else None, marker=target == 'marker', near=near)
        if target == 'marker':
            target = 'seek'
        if target is None and page.focus in ('highlights', 'practice_here'):
            target = 'play'
        if target is not None and target != page.focus:
            page.focus = target
            return True
        return changed

    def watch_key(self, page, key):
        view = self.viewer
        if key.lower() == 'h':
            self.open_highlights(page)
        elif key.lower() == 'b':
            view.bookmark()
        elif key == 'space':
            view.activate('play')
        elif key in ('Left', 'Right'):
            view.seek(view.position + (300 if key == 'Right' else -300))
        elif key in ('Home', 'End'):
            view.seek(0 if key == 'Home' else view.total)
        elif key in ('Prior', 'Next'):
            view.jump(1 if key == 'Next' else -1, levels=True)
        elif key in ('comma', 'period'):
            view.step(1 if key == 'period' else -1)
        elif view.comparison and key.lower() in ('x', 's'):
            view.activate('swap' if key.lower() == 'x' else 'sync')
        else:
            return False
        return True
