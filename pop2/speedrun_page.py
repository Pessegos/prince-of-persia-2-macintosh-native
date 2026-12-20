"""Keyboard, controller and mouse state for the Speedrun pages in the Hall."""

from dataclasses import dataclass, field, replace

from pop2.campaign_timer import CAMPAIGN_LEVELS, CampaignTimer
from pop2.ghost_page import GhostPage
from pop2.hall_history import MAX_ENTRIES, Finish
from pop2.practice import PracticeLog, PracticeOptions, PracticeResult
from pop2.speedrun import Records, Speedrun, Target, splits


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
    comparison: Target | None = None
    ghost: GhostPage = field(default_factory=GhostPage)
    practice_origin: str = 'home'

    def open(self, history, *, selected=None):
        self.history = history
        self.reviewing = self.comparison = None
        self.view, self.focus = 'home', 'timer'
        if selected and selected.campaign.loads:
            self.clock.uninterrupted = False
        self.refresh()
        if selected:
            return self.choose(selected.victory.id)
        return 'changed'

    def refresh(self):
        self.records = Records(self.history, uninterrupted=self.clock.uninterrupted)
        self.candidates = self.records.runs
        self.clock.select(self.records, self.clock.choice)

    def compare(self, finish, history, *, uninterrupted=False):
        """Browse another finish without changing the race in progress."""
        self.reviewing = finish
        self.records = Records(history, uninterrupted=uninterrupted)
        self.candidates = [row for row in self.records.runs if row.victory.id != finish.victory.id]
        self.view, self.page, self.focus = 'targets', 0, 'best'
        return 'changed'

    def choose(self, choice):
        if self.reviewing:
            if choice == 'best':
                choice = self.candidates[0].victory.id
            self.comparison = self.records.target(choice)
            self.return_to_targets = self.page, self.focus
            self.view, self.page, self.focus = 'splits', 0, 'back'
            return 'changed'
        self.clock.select(self.records, choice)
        self.clock.enabled = True
        self.view, self.focus = 'home', 'target'
        return 'speedrun_update'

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
            return ['ghost', 'timer', 'target', 'splits', 'bests', 'practice', 'no_loads', 'back']
        if self.view == 'ghost':
            return self.ghost.controls(self)
        if self.view == 'watch':
            from pop2.ghost_viewer import CONTROLS

            return list(CONTROLS)
        if self.view == 'practice':
            return [*CAMPAIGN_LEVELS, *self.practice_controls]
        if self.view == 'result':
            return (['ghost'] if self.result.recording else []) + ['retry', 'levels', 'back']
        if self.view in ('targets', 'ghost_runs'):
            items = [] if self.view == 'ghost_runs' else ['best', 'sum'] if self.reviewing else ['best', 'sum', 'clock']
            items.extend(range(len(self.visible)))
            if self.page:
                items.append('prev')
            if self.page + 1 < self.pages:
                items.append('next')
            return [*items, 'back']
        if self.view == 'splits':
            return ['first', 'second', 'back']
        return ['back']

    def turn_page(self, delta):
        if self.view == 'watch':
            self.ghost.viewer.jump(delta)
            return True
        if self.view not in ('targets', 'splits', 'ghost_runs') or not 0 <= self.page + delta < self.pages:
            return False
        if self.view == 'targets' and not self.candidates:
            return False  # Home and End may request page zero with no rows to focus.
        self.page += delta
        self.focus = ('first', 'second')[self.page] if self.view == 'splits' else 0
        return True

    def back(self):
        if self.view in ('watch', 'ghost', 'ghost_runs'):
            return self.ghost.back(self)
        if self.reviewing:
            if self.view == 'splits':
                self.view = 'targets'
                self.page, self.focus = self.return_to_targets
            else:
                self.reviewing = self.comparison = None
                self.view = ''
            return 'changed'
        if self.view == 'result':
            return 'hall_close'
        if self.view == 'practice':
            self.view = self.practice_origin
            self.focus = {'result': 'levels', 'home': 'practice', 'ghost': 'train'}[self.view]
            self.error = ''
            return 'changed'
        self.focus = {'targets': 'target', 'splits': 'splits', 'bests': 'bests'}.get(self.view, 'timer')
        self.view = '' if self.view == 'home' else 'home'
        return 'changed'

    def key(self, key, backwards=False):
        if key == 'Escape':
            return self.back()
        if self.view == 'watch':
            self.ghost.viewer.preview.hide()
            if self.ghost.watch_key(key):
                return 'changed'
        if self.view == 'ghost' and key in ('Left', 'Right') and self.focus in (
                'mode', 'practice_mode', 'style', 'opacity', 'lead'):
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

    def show_practice(self):
        self.practice_origin = self.view
        if self.log.last:
            self.options = self.log.last
        else:
            self.options = PracticeOptions.at_level(self.level)
            if self.level == 7:
                self.options = replace(self.options, entry=self.entry)
        self.view, self.focus = 'practice', self.options.level
        self.error = ''

    def activate(self, *, x=None):
        key = self.focus
        if key == 'back':
            return self.back()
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
                return self.choose(self.visible[key].victory.id)
            if key in ('best', 'sum', 'clock'):
                return self.choose(key)
            self.turn_page(1 if key == 'next' else -1)
        elif self.view == 'splits':
            self.page = int(key == 'second')
        elif key == 'timer':
            self.clock.enabled = not self.clock.enabled
            return 'speedrun_update'
        elif key == 'no_loads':
            self.clock.uninterrupted = not self.clock.uninterrupted
            self.refresh()
            return 'speedrun_update'
        elif key == 'target':
            self.view, self.page = 'targets', 0
            self.focus = self.clock.choice if self.clock.choice in ('best', 'sum', 'clock') else 'clock'
            for i, row in enumerate(self.records.runs):
                if row.victory.id == self.clock.choice:
                    self.page, self.focus = divmod(i, MAX_ENTRIES)
                    break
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
