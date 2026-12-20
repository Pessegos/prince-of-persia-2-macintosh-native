"""Browse recordings without changing the race until the player opts in."""

from dataclasses import dataclass, field
from pathlib import Path

from pop2 import ghost_files
from pop2.ghost_race import Ghost, LEADS, MODES, OPACITIES, PRACTICE, STYLES
from pop2.ghost_track import Track
from pop2.hall_history import MAX_ENTRIES, Finish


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
    viewer: object = None
    watch_return: tuple = ('', 'timer')
    runs: list = field(default_factory=list)
    save_error: bool = False

    @property
    def trial(self):
        return self.origin == 'result'

    @property
    def eligible(self):
        return bool(self.track and self.selected and self.selected.ranked)

    def active(self, clock):
        return bool(self.eligible and clock.target and clock.target.finish == self.selected)

    def open(self, page, finish=None):
        self.origin = '' if finish else page.view
        self.runs = [f for f in page.records.runs if f.victory.id in self.ids]
        if self.trial:
            self.selected, self.track = None, page.result.recording
        else:
            if not finish and page.clock.target and page.clock.target.finish in self.runs:
                finish = page.clock.target.finish
            self.preview(finish or next(iter(self.runs), None))
        page.view = 'ghost'
        page.focus = 'mode' if self.eligible else 'watch' if self.track else 'practice_mode'
        return 'changed'

    def preview(self, finish):
        self.selected = finish
        self.track = self.recording(finish)

    def recording(self, finish):
        if finish and self.resources is not None:
            return ghost_files.read_finish(finish, self.resources, self.path)

    def watch(self, page, track, *, comparison=None, start=0, finish=None, uninterrupted=False, highlights=False):
        """Return to the invoking screen, including a Hall row outside Speedrun."""
        from pop2.ghost_highlights import Highlights
        from pop2.ghost_viewer import RouteViewer

        if comparison:
            finish = page.reviewing
            uninterrupted = page.review_uninterrupted
        options = dict(history=page.history, hall=self.path, uninterrupted=uninterrupted)
        timelines = {track: Highlights(track, finish, pair=comparison, **options)}
        if comparison:
            other = comparison.target
            timelines[other] = Highlights(other, page.comparison.finish, pair=comparison.swap(), **options)
        self.viewer = RouteViewer(track, self.resources, comparison=comparison, timelines=timelines)
        if start:
            self.viewer.seek(start)
        if highlights:
            self.viewer.watch_highlights()
        self.watch_return = page.view, page.focus
        page.view, page.focus = 'watch', 'play'
        return 'watch_route'

    def controls(self, page):
        items = []
        if not self.trial and self.runs:
            items.append('recording')
        if self.eligible:
            items.append('mode')
        items.extend(('practice_mode', 'lead', 'style', 'opacity'))
        if self.track:
            items.append('watch')
        if not page.practicing and (not self.trial or page.log.recording_for(page.result.options)):
            items.append('train')
        return [*items, 'back']

    def practice_mode(self, clock):
        mode = self.settings.practice
        return 'off' if mode == 'run' and not self.active(clock) else mode

    def change(self, page, key, step):
        ghost = self.settings
        if key == 'mode':
            mode = ghost.mode if self.active(page.clock) else 'off'
            ghost.mode = cycle(MODES, mode, step)
            if ghost.mode != 'off':
                self.select_target(page)
                page.clock.enabled = True
        elif key == 'practice_mode':
            choices = PRACTICE if self.eligible else ('off', 'best')
            ghost.practice = cycle(choices, self.practice_mode(page.clock), step)
            if ghost.practice == 'run':
                self.select_target(page)
        else:
            values = {'lead': LEADS, 'style': STYLES, 'opacity': OPACITIES}[key]
            setattr(ghost, key, cycle(values, getattr(ghost, key), step))
        return 'speedrun_update'

    def select_target(self, page):
        if self.selected.campaign.loads and page.clock.uninterrupted:
            page.clock.uninterrupted = False
            page.refresh()
            self.runs = [f for f in page.records.runs if f.victory.id in self.ids]
        page.clock.select(page.records, self.selected.victory.id)
        self.settings.source = self.selected.victory.id
        self.settings.reference = self.track

    def activate(self, page, *, x=None):
        key = page.focus
        if page.view == 'watch':
            self.viewer.activate(key, x=x)
        elif page.view == 'ghost_runs':
            if isinstance(key, int):
                self.preview(page.visible[key])
                page.candidates = page.records.runs
                page.view, page.focus = 'ghost', 'mode' if self.eligible else 'recording'
            else:
                page.turn_page(1 if key == 'next' else -1)
        elif key == 'recording':
            page.candidates = self.runs
            index = self.runs.index(self.selected) if self.selected in self.runs else 0
            page.page, page.focus = divmod(index, MAX_ENTRIES)
            page.view = 'ghost_runs'
        elif key == 'watch':
            return self.watch(page, self.track, finish=self.selected, uninterrupted=page.clock.uninterrupted)
        elif key == 'train':
            if self.trial:
                self.settings.practice = 'best'
                page.options = page.result.options
                page.view, page.focus = 'result', 'retry'
                return 'ghost_retry'
            page.show_practice()
        else:
            return self.change(page, key, 1)
        return 'changed'

    def back(self, page):
        if page.view == 'watch':
            self.viewer.close()
            self.viewer = None
            page.view, page.focus = self.watch_return
        elif page.view == 'ghost_runs':
            page.candidates = page.records.runs
            page.view, page.focus = 'ghost', 'recording'
        else:
            self.track = self.selected = None
            page.view, page.focus = self.origin, 'ghost'
        return 'changed'

    def watch_key(self, key):
        view = self.viewer
        if key == 'space':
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
