"""Statistics navigation and shortcuts to recorded results and practice setup."""

from concurrent.futures import Future
from dataclasses import dataclass, field
from pathlib import Path

from pop2.campaign_timer import CAMPAIGN_LEVELS
from pop2.career_summary import Profile, read_profile, recorded_wins
from pop2.ghost_page import cycle
from pop2.hall_history import Finish
from pop2.progress_page import ProgressPage


@dataclass
class StatisticsPage:
    profile: Profile = field(default_factory=Profile)
    pending: Future | None = None
    mode: str = 'campaign'
    tab: str = 'career'
    detail: str = ''
    focus: str | int = 'back'
    order: str = 'level'
    level: int | None = None
    wins: list[Finish] = field(default_factory=list)
    uninterrupted: bool = False
    results: ProgressPage | None = None
    panel: object = None
    origins: bool = True
    from_career: bool = False

    TABS = ('career', 'levels', 'activity', 'wins')
    ORDERS = ('level', 'ticks', 'deaths')
    ACTIVITY = ('opponents', 'potions', 'attempts')

    @staticmethod
    def path(hall):
        from pop2.hall_of_fame import HALL_PATH

        return Path(hall.path or HALL_PATH).with_name('career.sqlite3')

    def open(self, hall):
        self.wins = recorded_wins(hall.history, uninterrupted=self.uninterrupted)
        if hall.career_store is not None:
            try:
                self.pending = hall.career_store.snapshot()
            except RuntimeError:
                self.loaded(Profile(error='Statistics unavailable'))
                return 'changed'
            return 'read_statistics'
        self.loaded(read_profile(self.path(hall)))
        return 'changed'

    def loaded(self, profile):
        self.pending = None
        self.profile = profile
        if self.mode not in profile.modes:
            self.mode = next(iter(profile.modes), 'campaign')
        self.show_tab(self.tab)

    def ready(self):
        if not self.pending.done():
            return False
        if self.detail == 'deaths':
            from pop2.death_report import DeathReport

            request, self.pending = self.pending, None
            if request.cancelled():
                self.panel.loaded(self, DeathReport(self.mode, self.panel.level, error='Locations unavailable'), None)
            else:
                self.panel.loaded(self, *request.result())
        elif self.pending.cancelled():
            self.loaded(Profile(error='Statistics unavailable'))
        else:
            self.loaded(self.pending.result())
        return True

    @property
    def counts(self):
        return self.profile.counts(self.mode, self.level)

    @property
    def levels(self):
        if self.order == 'level':
            return CAMPAIGN_LEVELS

        def rank(number):
            counts = self.profile.counts(self.mode, number)
            return not counts, -counts[self.order], number

        return sorted(CAMPAIGN_LEVELS, key=rank)

    @property
    def recorded_summary(self):
        return self.detail == 'recorded' and not self.panel.choosing

    @property
    def controls(self):
        if self.pending is not None:
            return ['back']
        if self.recorded_summary:
            return self.panel.summary_controls
        if self.panel:
            return self.panel.controls
        if self.detail:
            if self.detail == 'level':
                return ['previous', 'next', 'deaths', 'activity', 'back']
            if self.detail == 'level_activity':
                return [*self.ACTIVITY, 'back']
            return ['back']
        items = []
        if self.profile.modes:
            if self.tab == 'career':
                items.append('deaths')
                if self.mode != 'practice':
                    items.append('career_wins')
            elif self.tab == 'levels':
                items.extend(self.levels)
            elif self.tab == 'activity':
                items.extend(('opponents', 'potions'))
            if len(self.profile.modes) > 1:
                items.append('mode')
            if self.tab == 'activity':
                items.append('attempts')
        if self.tab == 'wins':
            items.append('recorded')
        elif self.profile.error:
            items.append('retry')
        elif self.tab == 'career':
            items.append('guide')
        elif self.tab == 'levels' and self.profile.modes:
            items.append('sort')
        items.append('back')
        return items

    def show_tab(self, tab):
        self.from_career = False
        self.tab, self.level, self.detail = tab, None, ''
        if tab == 'career' or self.pending is not None:
            self.focus = 'back'
        elif tab == 'wins':
            self.focus = 'recorded'
        else:
            self.focus = self.controls[0]

    def back(self, hall):
        if self.pending is not None:
            self.pending.cancel()
            if self.panel:
                self.pending = None
        if self.panel:
            if not self.panel.back(self):
                self.panel = None
                self.focus = self.detail
                self.detail = 'level' if self.level else ''
        elif self.detail in self.ACTIVITY:
            self.focus = self.detail
            self.detail = 'level_activity' if self.level else ''
        elif self.detail == 'level_activity':
            self.detail, self.focus = 'level', 'activity'
        elif self.detail == 'level':
            self.detail, self.focus, self.level = '', self.level, None
        elif self.detail:
            self.focus, self.detail = self.detail, ''
        elif self.from_career:
            self.show_tab('career')
            self.focus = 'career_wins' if self.mode != 'practice' else 'mode'
        else:
            hall.statistics = None
        return 'changed'

    def turn_page(self, step):
        if self.pending is not None or self.recorded_summary:
            return False
        if self.panel:
            return self.panel.turn(self, step)
        if self.detail == 'level':
            self.level = cycle(self.levels, self.level, step)
        elif not self.detail and self.tab == 'levels' and self.profile.modes:
            # Move between the two columns at the same height.
            levels = self.levels
            self.focus = cycle(levels, self.focus, step * 7) if self.focus in levels else levels[0]
        else:
            return False
        return True

    def is_cycle(self, target):
        return target in ('mode', 'sort', 'origin', 'metric') and target in self.controls

    def reverse_cycle(self, target):
        if self.is_cycle(target):
            self.focus = target
            return self.change(-1)

    def change(self, step):
        if self.focus == 'origin':
            self.panel.origin(self)
        elif self.focus == 'metric':
            self.panel.metric()
        elif self.focus == 'mode':
            self.mode = cycle(self.profile.modes, self.mode, step)
        else:
            self.order = cycle(self.ORDERS, self.order, step)
        return 'changed'

    def hover(self, target, x, y):
        if target is None:
            return False
        changed = self.panel and self.pending is None and self.panel.hover(target, x, y)
        if changed or target != self.focus:
            self.focus = target
            return True
        return False

    def filter_wins(self, hall):
        self.uninterrupted = not self.uninterrupted
        self.wins = recorded_wins(hall.history, uninterrupted=self.uninterrupted)

    def activate(self, hall, x=None, y=None):
        item = self.focus
        if item == 'back':
            return self.back(hall)
        if self.panel and item in self.controls:
            return self.panel.activate(self, hall, x, y)
        if item in self.TABS and not self.detail:
            self.show_tab(item)
        elif item not in self.controls:
            return 'changed'
        elif self.is_cycle(item):
            return self.change(1)
        elif item == 'retry':
            self.focus = 'back'
            return self.open(hall)
        elif item in ('previous', 'next'):
            self.turn_page(-1 if item == 'previous' else 1)
        elif item == 'career_wins':
            self.show_tab('wins')
            self.from_career = True
        elif item == 'recorded':
            # Keep both filters until this visit to Statistics ends.
            if self.results is None:
                roster = recorded_wins(hall.history) if self.uninterrupted else self.wins
                self.results = ProgressPage(self.wins, roster=roster)
            self.panel = self.results
            self.detail, self.focus = 'recorded', 'back'
        elif item == 'activity':
            self.detail, self.focus = 'level_activity', 'opponents'
        elif item == 'deaths':
            from pop2.death_page import DeathPage

            self.detail, self.panel = 'deaths', DeathPage()
            return self.panel.load(self, hall, self.level)
        elif isinstance(item, int):
            self.level, self.detail, self.focus = item, 'level', 'back'
        else:
            self.detail, self.focus = item, 'back'
        return 'changed'

    def key(self, hall, key, backwards=False):
        if key == 'Escape':
            return self.back(hall)
        if key in ('Return', 'KP_Enter', 'space'):
            if backwards and self.is_cycle(self.focus):
                return self.change(-1)
            return self.activate(hall)
        # On the summary, Left and Right move between buttons as usual.
        navigating = self.panel and not self.recorded_summary
        if navigating and self.pending is None and key in ('Home', 'End'):
            self.panel.end(self, key == 'End')
        elif navigating and key in ('Left', 'Right'):
            self.turn_page(-1 if key == 'Left' else 1)
        elif key in ('Left', 'Right') and not self.detail:
            self.show_tab(cycle(self.TABS, self.tab, -1 if key == 'Left' else 1))
        elif key in ('Next', 'Prior') or key in ('Left', 'Right') and self.detail == 'level':
            self.turn_page(-1 if key in ('Prior', 'Left') else 1)
        elif key in ('Home', 'End') and self.tab == 'levels' and self.profile.modes:
            level = self.levels[0 if key == 'Home' else -1]
            if self.detail == 'level':
                self.level = level
            elif not self.detail:
                self.focus = level
        elif key in ('Tab', 'Up', 'Down', 'Left', 'Right'):
            items = self.controls
            step = -1 if key in ('Up', 'Left') or key == 'Tab' and backwards else 1
            self.focus = cycle(items, self.focus, step) if self.focus in items else items[0]
        return 'changed'
