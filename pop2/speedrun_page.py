"""Keyboard, controller and mouse state for the Speedrun pages in the Hall."""

from dataclasses import dataclass, field, replace

from pop2.campaign_timer import CAMPAIGN_LEVELS, CampaignTimer
from pop2.career_summary import recorded_wins
from pop2.ghost_comparison import Analysis, Comparison
from pop2.ghost_page import GhostPage
from pop2.hall_history import MAX_ENTRIES, Finish
from pop2.hall_players import PlayerPicker
from pop2.livesplit import LiveSplit
from pop2.practice import PracticeLog, PracticeOptions, PracticeResult
from pop2.speedrun import PERSONAL, Records, Speedrun, Target, splits
from pop2.ultimate_page import UltimatePage


GHOST_CYCLES = ('mode', 'practice_mode', 'style', 'opacity', 'lead')


@dataclass
class SpeedrunPage:
    clock: Speedrun = field(default_factory=Speedrun)
    run: CampaignTimer = field(default_factory=CampaignTimer)
    through: int = 0
    finish_target: Target | None = None
    view: str = ''
    focus: str | int = 'timer'
    page: int = 0
    log: PracticeLog = field(default_factory=PracticeLog)
    level: int = 1
    entry: int = 1
    practicing: bool = False
    options: PracticeOptions = field(default_factory=PracticeOptions)
    result: PracticeResult | None = None
    error: str = ''
    reviewing: Finish | None = None
    history: list = field(default_factory=list)
    imports: list = field(default_factory=list)
    mine: list = field(default_factory=list)
    visitors: list = field(default_factory=list)
    visiting: bool = False
    review_uninterrupted: bool = False
    comparison: Target | None = None
    pair: Comparison | None = None
    analysis: Analysis | None = None
    highlights: dict = field(default_factory=dict)
    selected_level: int = 1
    ghost: GhostPage = field(default_factory=GhostPage)
    ultimate: UltimatePage | None = None
    practice_origin: str = 'home'
    replay_focus: str | int = 'play'
    livesplit: LiveSplit = field(default_factory=LiveSplit)

    def open(self, history, *, selected=None):
        self.history = history
        self.reviewing = self.comparison = None
        self.analysis = self.pair = None
        self.view, self.focus = 'home', 'timer'
        if selected and selected.campaign.loads:
            self.clock.uninterrupted = False
        self.refresh()
        if selected:
            return self.choose(selected.key)
        if self.clock.composite and self.clock.ultimate is None and not self.ghost.settings.loading:
            return 'refresh_ultimate'  # A hidden target was not needed at startup.
        return 'changed'

    def refresh(self):
        self.records = Records(self.history, uninterrupted=self.clock.uninterrupted, imports=self.imports)
        self.candidates = self.records.runs
        if not self.clock.composite:
            self.clock.select(self.records, self.clock.choice)

    def hidden_by_no_loads(self, *, imports=False, recordings=False):
        """Only suggest clearing the filter if it hides an eligible result here."""
        if not self.clock.uninterrupted:
            return False
        sources = (self.history, self.imports) if imports else (self.history,)
        return any(f.campaign.loads and (not recordings or f.key in self.ghost.ids) and f.ranked
                   for rows in sources for f in rows)

    def compare(self, finish, history, *, uninterrupted=False, prefer_imports=False):
        """Browse another finish without changing the race in progress."""
        self.reviewing = finish
        self.history = history
        self.review_uninterrupted = uninterrupted
        self.analysis = self.comparison = self.pair = None
        self.highlights.clear()
        self.records = Records(history, uninterrupted=uninterrupted, imports=self.imports)
        others = [row for row in self.records.choices if row.key != finish.key]
        self.list_runs('targets', others, prefer_imports=prefer_imports)
        return 'changed'

    def list_runs(self, view, rows, *, selected=None, prefer_imports=False):
        self.view = view
        self.mine = [f for f in rows if not f.shared]
        self.visitors = [f for f in rows if f.shared]
        guests = bool(self.visitors and (prefer_imports or not self.mine or selected and selected.shared))
        self.show_group(guests)
        if selected in self.candidates:
            self.page, self.focus = divmod(self.candidates.index(selected), MAX_ENTRIES)

    @property
    def groups(self):
        if self.visitors and (self.mine or self.view == 'targets' and not self.reviewing):
            return ['mine', 'imported']
        return []

    @property
    def presets(self):
        if self.view == 'ghost_runs' or self.visiting:
            return []
        return ['best', 'sum'] if self.reviewing else ['best', 'sum', 'clock']

    def show_group(self, imported):
        self.visiting = imported
        self.candidates = self.visitors if imported else self.mine
        self.page = 0
        if self.presets:
            self.focus = ('best' if self.reviewing else
                          self.clock.choice if self.clock.choice in self.presets else 'clock')
        else:
            self.focus = 0 if self.candidates else 'back'

    def choose(self, choice):
        if self.reviewing:
            if choice == 'best':
                choice = self.mine[0].key
            self.comparison = self.records.target(choice)
            self.return_to_targets = self.page, self.focus, self.reviewing
            if self.reviewing.shared and self.comparison.finish and not self.comparison.finish.shared:
                # Put the local runner first so negative gaps always mean a
                # gain for the player, whichever side opened Compare.
                self.reviewing, self.comparison = self.comparison.finish, Target.from_finish(self.reviewing)
            self.error = ''
            self.view, self.page = 'splits', 0
            self.focus = 'both' if self.recorded_pair else 'back'
            return 'changed'
        self.clock.select(self.records, choice)
        self.clock.enabled = True
        self.view, self.focus = 'home', 'target'
        return 'speedrun_update'

    def recorded_with(self, finish):
        return bool(self.reviewing and finish and self.reviewing.key in self.ghost.ids
                    and finish.key in self.ghost.ids)

    @property
    def recorded_pair(self):
        return bool(self.comparison and self.recorded_with(self.comparison.finish))

    def review_pair(self, key):
        """Read at most two files and only on an explicit playback or analysis request."""
        if self.pair is None:
            tracks = []
            for finish in (self.reviewing, self.comparison.finish):
                track = self.ghost.recording(finish)
                if track is None:
                    self.ghost.ids.discard(finish.key)
                    self.error, self.focus = 'Replay unavailable. Times are still valid.', 'back'
                    return 'changed'
                tracks.append(track)
            settings = self.ghost.settings
            self.pair = Comparison(*tracks, style=settings.style, opacity=settings.opacity)
        if key == 'both':
            return self.ghost.watch(self, self.pair.run, comparison=self.pair)
        self.selected_level = key
        self.analysis = self.pair.analyse(key)
        self.highlights = {'loss' if span.change > 0 else 'gain': self.pair.cue(span)
                           for span in self.analysis.highlights}
        self.view = 'analysis'
        self.focus = next(iter(self.highlights), 'watch_level')
        return 'changed'

    def watch_part(self, key):
        span = self.highlights.get(key)
        pair = replace(self.pair, sync='mark' if span else 'level', highlight=span)
        level = self.analysis.levels[0] if span else self.selected_level
        return self.ghost.watch(self, pair.run, comparison=pair, start=pair.start(level))

    @property
    def visible(self):
        start = self.page * MAX_ENTRIES
        return self.candidates[start:start + MAX_ENTRIES]

    @property
    def pages(self):
        if self.view == 'splits':
            return 2
        return max(1, (len(self.candidates) + MAX_ENTRIES - 1) // MAX_ENTRIES)

    @property
    def times(self):
        if self.reviewing:
            rows = splits(self.reviewing.campaign, CAMPAIGN_LEVELS[-1], self.comparison)
        else:
            rows = splits(self.run, self.through, self.clock.target)
        return list(rows)[self.page * 7:self.page * 7 + 7]

    @property
    def controls(self):
        if self.view == 'home':
            return ['ultimate', 'ghost', 'timer', 'livesplit', 'target', 'splits', 'bests',
                    'practice', 'no_loads', 'back']
        if self.view == 'ultimate':
            return self.ultimate.controls
        if self.view == 'ghost':
            return self.ghost.controls(self)
        if self.view == 'watch':
            return list(self.ghost.viewer.controls)
        if self.view == 'analysis':
            return [*self.highlights, 'watch_level', 'back']
        if self.view == 'practice':
            return [*CAMPAIGN_LEVELS, *self.practice_controls]
        if self.view == 'result':
            return (['ghost'] if self.result.recording else []) + ['retry', 'levels', 'back']
        if self.view in ('targets', 'ghost_runs'):
            items = self.groups + self.presets
            items.extend(range(len(self.visible)))
            if self.page:
                items.append('prev')
            if self.page + 1 < self.pages:
                items.append('next')
            return [*items, 'back']
        if self.view == 'splits':
            items = ['both', *(row.level for row in self.times)] if self.recorded_pair else []
            return [*items, 'first', 'second', 'back']
        return ['back']

    def turn_page(self, delta):
        if self.view == 'ultimate':
            return self.ultimate.turn(self, delta)
        if self.view == 'watch':
            viewer = self.ghost.viewer
            if viewer.panel:
                return viewer.panel.turn(self, delta)
            viewer.jump(delta)
            return True
        if self.view not in ('targets', 'splits', 'ghost_runs') or not 0 <= self.page + delta < self.pages:
            return False
        if self.view == 'targets' and not self.candidates:
            return False  # Home and End may request page zero with no rows to focus.
        self.page += delta
        if self.view == 'splits' and isinstance(self.focus, int):
            self.focus += delta * 7
        else:
            self.focus = ('first', 'second')[self.page] if self.view == 'splits' else 0
        return True

    def back(self):
        if self.view == 'ultimate':
            return self.ultimate.back(self)
        if self.view in ('watch', 'ghost', 'ghost_runs'):
            return self.ghost.back(self)
        if self.reviewing:
            if self.view == 'analysis':
                self.view, self.focus = 'splits', self.selected_level
                self.analysis = None
                self.highlights.clear()
            elif self.view == 'splits':
                self.pair = self.comparison = None
                self.error = ''
                self.view = 'targets'
                self.page, self.focus, self.reviewing = self.return_to_targets
            else:
                self.reviewing = self.comparison = None
                self.view = ''
            return 'changed'
        if self.view == 'result':
            return 'hall_close'
        if self.view == 'practice':
            self.view = self.practice_origin
            if self.view == 'watch':
                self.focus = self.replay_focus
                viewer = self.ghost.viewer
                viewer.listen(viewer.audio_source)
            else:
                self.focus = {'result': 'levels', 'home': 'practice', 'ghost': 'train', '': 'timer'}[self.view]
            self.error = ''
            return 'changed'
        self.focus = {'targets': 'target', 'splits': 'splits', 'bests': 'bests'}.get(self.view, 'timer')
        self.view = '' if self.view == 'home' else 'home'
        return 'changed'

    def is_cycle(self, target):
        if self.view == 'ghost':
            choices = GHOST_CYCLES
        elif self.view == 'watch' and not self.ghost.viewer.dragging:
            choices = getattr(self.ghost.viewer.panel, 'cycles', ('rate', 'sync', 'markers', 'cutscenes'))
        else:
            return False
        return target in choices and target in self.controls

    def reverse_cycle(self, target):
        """Only cycle a visible choice. Never activate a neighbouring command."""
        if self.is_cycle(target):
            self.focus = target
            return self.ghost.activate(self, step=-1)

    def key(self, key, backwards=False):
        if key == 'Escape':
            return self.back()
        if self.view == 'ultimate':
            return self.ultimate.key(self, key, backwards)
        if key.lower() == 'u' and self.view == 'home':
            return self.open_ultimate()
        if self.view == 'home' and (self.focus, key) in (('timer', 'Down'), ('target', 'Up')):
            # The two timer switches share a row. Right or Tab reaches LiveSplit.
            self.focus = 'target' if key == 'Down' else 'timer'
            return 'changed'
        if backwards and key in ('Return', 'KP_Enter'):
            action = self.reverse_cycle(self.focus)
            if action is not None:
                return action
        if self.view == 'watch':
            if key.lower() == 'c':
                self.ghost.viewer.toggle_cutscenes()
                return 'changed'
            if self.ghost.viewer.panel:
                return self.ghost.viewer.panel.key(self, key, backwards)
            if key.lower() in ('p', 'e'):
                return self.ghost.tool(self, key.lower(), exact=backwards)
            self.ghost.viewer.preview.hide()
            if self.ghost.watch_key(self, key):
                if self.focus == 'full' and not self.ghost.viewer.reel:
                    self.focus = 'play'
                return 'changed'
        if self.view == 'ghost' and key in ('Left', 'Right') and self.focus in GHOST_CYCLES:
            return self.ghost.change(self, self.focus, -1 if key == 'Left' else 1)
        if key.lower() == 'g' and self.view in ('home', 'result') and 'ghost' in self.controls:
            return self.ghost.open(self)
        if key in ('Return', 'KP_Enter', 'space'):
            return self.activate()
        if self.view == 'practice' and key in ('Left', 'Right', 'Up', 'Down'):
            self.move_practice(key)
            return 'changed'
        if key in ('Prior', 'Next'):
            self.turn_page(-1 if key == 'Prior' else 1)
        elif key in ('Home', 'End') and self.view in ('targets', 'splits', 'ghost_runs'):
            self.turn_page((0 if key == 'Home' else self.pages - 1) - self.page)
        elif key in ('Left', 'Right') and self.view == 'splits':
            self.turn_page(1 if not self.page else -1)
        elif key in ('Left', 'Right') and self.view in ('targets', 'ghost_runs') and isinstance(self.focus, int):
            self.turn_page(-1 if key == 'Left' else 1)
        elif key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            step = -1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1
            items = self.controls
            # The replay can play past a gap in its local practice history.
            if self.view == 'watch' and self.focus == 'practice_here' and self.focus not in items:
                self.focus = 'play'
            self.focus = items[(items.index(self.focus) + step) % len(items)]
        return 'changed'

    @property
    def practice_controls(self):
        extra = {6: ['paired'], 7: ['entry']}.get(self.options.level, [])
        return [*extra, 'less', 'more', 'skip', 'start', 'back']

    @property
    def practice_times(self):
        opts = self.options
        if opts.level == 6 and not opts.paired:
            # The player can still take either exit.
            rows = [('Left best', self.log.best.get(opts.category(1))),
                    ('Right best', self.log.best.get(opts.category(2)))]
        else:
            target = opts.reference(*self.ghost.settings.practice_target(self.clock))
            rows = [('Target', target), ('Session best', self.log.best.get(opts))]
        return [(name, ticks) for name, ticks in rows if ticks is not None]

    def move_practice(self, key):
        """Two rows of seven, followed by the setup and Start / Back rows."""
        selected = self.options.level
        if isinstance(self.focus, int):
            if key in ('Left', 'Right'):
                self.focus = (self.focus - 1 + (-1 if key == 'Left' else 1)) % 14 + 1
            elif key == 'Up':
                self.focus = self.focus - 7 if self.focus > 7 else 'start'
            else:
                self.focus = self.focus + 7 if self.focus <= 7 else self.practice_controls[0]
            return
        row = self.practice_controls
        if key in ('Left', 'Right'):
            if self.focus in ('start', 'back'):
                self.focus = 'start' if self.focus == 'back' else 'back'
            elif self.focus in ('less', 'more', 'skip'):
                choices = ['less', 'more', 'skip']
                self.focus = choices[(choices.index(self.focus) + (-1 if key == 'Left' else 1)) % 3]
            else:
                self.setup_change(self.focus)
        elif self.focus in ('start', 'back'):
            self.focus = 'skip' if key == 'Up' else selected
        elif self.focus in ('less', 'more', 'skip'):
            self.focus = ('start' if key == 'Down' else row[0] if row[0] != 'less' else selected)
        else:
            self.focus = 'less' if key == 'Down' else selected

    def setup_change(self, key):
        self.error = ''
        if isinstance(key, int):
            if key != self.options.level:
                self.options = PracticeOptions.at_level(key, skip=self.options.skip)
            self.focus = 'start'
        elif key in ('less', 'more'):
            life = (self.options.life - 1 + (-1 if key == 'less' else 1)) % 12 + 1
            self.options = replace(self.options, life=life)
        elif key == 'entry':
            self.options = replace(self.options, entry=3 - self.options.entry)
        elif key in ('skip', 'paired'):
            self.options = replace(self.options, **{key: not getattr(self.options, key)})

    def show_practice_from_replay(self):
        """A whole attempt in free fall has no safe point. Let Start confirm the level."""
        viewer = self.ghost.viewer
        part = viewer.track.section_at(viewer.tick)
        self.replay_focus = self.focus
        viewer.playing = viewer.dragging = False
        viewer.last = None
        viewer.preview.hide()
        viewer.close_sound()
        self.show_practice(level=part.number)
        if part.number == 7:
            self.options = replace(self.options, entry=part.entry)

    def show_practice(self, *, level=None):
        self.practice_origin = self.view
        last = self.log.last
        if last and level is None:
            self.options = last
        elif last and level == last.level:
            self.options = replace(last, paired=False)
        else:
            self.options = PracticeOptions.at_level(level or self.level, skip=last.skip if last else True)
            if self.options.level == self.level == 7:
                self.options = replace(self.options, entry=self.entry)
        self.view, self.focus = 'practice', self.options.level
        self.error = ''

    def open_ultimate(self):
        self.ultimate = UltimatePage(PlayerPicker(recorded_wins(self.history), self.clock.ultimate_player))
        return self.ultimate.choose(self, self.clock.choice if self.clock.composite else PERSONAL)

    def activate(self, *, x=None):
        key = self.focus
        if key == 'back':
            return self.back()
        if self.view == 'ultimate':
            return self.ultimate.activate(self)
        if key == 'ultimate':
            return self.open_ultimate()
        if self.view in ('targets', 'ghost_runs') and key in self.groups:
            self.show_group(key == 'imported')
            return 'changed'
        if key == 'ghost':
            return self.ghost.open(self)
        if self.view in ('ghost', 'ghost_runs', 'watch'):
            return self.ghost.activate(self, x=x)
        if self.view == 'practice':
            if key == 'start':
                return 'start_practice'
            self.setup_change(key)
        elif self.view == 'result':
            if key == 'retry':
                self.error = ''
                self.options = self.result.options
                return 'start_practice'
            self.show_practice()
        elif self.view == 'targets':
            if isinstance(key, int):
                return self.choose(self.visible[key].key)
            if key in ('best', 'sum', 'clock'):
                return self.choose(key)
            self.turn_page(1 if key == 'next' else -1)
        elif self.view == 'splits':
            if self.recorded_pair and (isinstance(key, int) or key == 'both'):
                return self.review_pair(key)
            self.page = int(key == 'second')
        elif self.view == 'analysis':
            return self.watch_part(key)
        elif key == 'timer':
            self.clock.enabled = not self.clock.enabled
            return 'speedrun_update'
        elif key == 'livesplit':
            self.livesplit.toggle()
            return 'livesplit_update'
        elif key == 'no_loads':
            self.clock.uninterrupted = not self.clock.uninterrupted
            if self.clock.composite:
                self.clock.refresh(self.history)
            self.refresh()
            return 'speedrun_update'
        elif key == 'target':
            selected = next((f for f in self.records.choices if f.key == self.clock.choice), None)
            self.list_runs('targets', self.records.choices, selected=selected)
        elif key == 'splits':
            self.view = 'splits'
            self.page = int(self.through >= 7)
            self.focus = 'back'
        elif key == 'bests':
            self.view, self.focus = 'bests', 'back'
        elif key == 'practice':
            if self.practicing:
                return 'end_practice'
            self.show_practice()
        return 'changed'
