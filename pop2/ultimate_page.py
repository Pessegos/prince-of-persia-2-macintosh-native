"""Inspect recorded segments. Only Race or Use clock selects an opponent."""

from dataclasses import dataclass, field

from pop2.ghost_files import LiveRead
from pop2.ghost_page import cycle
from pop2.hall_players import PlayerPicker
from pop2.speedrun import PERSONAL, ULTIMATES
from pop2.ultimate import SEGMENTS, Ultimate, UltimateRead


PAGES = (SEGMENTS[:6], SEGMENTS[6:])


@dataclass
class UltimatePage:
    picker: PlayerPicker
    source: str = PERSONAL
    sheet: int = 0
    detail: int | None = None
    pending: UltimateRead | LiveRead | None = None
    cache: dict[str, Ultimate] = field(default_factory=dict)
    filtered: Ultimate | None = None
    error: str = ''

    @property
    def player(self):
        if self.source == PERSONAL and self.picker.selected:
            return self.picker.selected.name
        return ''

    @property
    def plan(self):
        if self.player:
            return self.filtered if self.filtered and self.filtered.player == self.player else None
        return self.cache.get(self.source)

    @property
    def selected(self):
        return self.plan.segments[self.detail]

    @property
    def controls(self):
        if self.picker.choosing:
            return self.picker.controls
        if self.detail:
            if self.pending:
                return ['back']
            action = ['retry'] if self.error else ['watch'] if self.selected.recording else []
            return ['prev', 'next', *action, 'back']
        items = list(ULTIMATES)
        if self.plan and self.plan.target:
            items.extend(PAGES[self.sheet])
        if self.source == PERSONAL and not self.pending and (len(self.picker.players) > 1 or self.player):
            items.append('player')
        if self.error:
            items.append('retry')
        elif self.plan and self.plan.target:
            items.extend(('prev' if self.sheet else 'next', 'race'))
        return [*items, 'back']

    def cancel(self):
        if self.pending:
            self.pending.cancel()
            self.pending = None

    def choose(self, page, source):
        if self.pending and self.source == source and not self.detail:
            return 'changed'  # A held key must not keep restarting a long check.
        self.cancel()
        self.source, self.detail, self.error = source, None, ''
        page.view, page.focus = 'ultimate', source
        if self.plan:
            self.focus_row(page)
        else:
            try:
                # Only the unfiltered local plan can seed Community.
                personal = self.cache.get(PERSONAL) if source != PERSONAL else None
                self.pending = UltimateRead(source, page.records.uninterrupted, page.ghost.resources,
                                            page.ghost.path, records=page.records, personal=personal,
                                            player=self.player)
                return 'read_ultimate'
            except (OSError, RuntimeError, MemoryError):
                self.error = 'Could not check replays.'
                page.focus = 'retry'
        return 'changed'

    def focus_row(self, page):
        page.focus = PAGES[self.sheet][0] if self.plan.target else 'player' if self.player else self.source

    def ready(self, page):
        request, self.pending = self.pending, None
        if self.detail:
            if request.track:
                page.focus = 'watch'
                return page.ghost.watch(page, request.track, start=request.track.levels[self.detail].start,
                                        finish=self.selected.recording, uninterrupted=self.plan.uninterrupted)
            page.focus = 'retry'
            self.error = 'Replay unavailable. Check again.'
        else:
            plan = request.result()
            if plan:
                # Keep at most one player's decoded tracks alongside the two tabs.
                if plan.player:
                    self.filtered = plan
                else:
                    self.cache[self.source] = plan
                self.focus_row(page)
            else:
                self.error = 'Could not check replays.'
                page.focus = 'retry'
        return 'changed'

    def inspect(self, page, number):
        self.error, self.detail = '', number
        self.sheet = int(number >= 8)
        page.focus = 'watch' if self.selected.recording else 'back'

    def turn(self, page, step):
        if self.picker.choosing:
            return self.picker.turn(page, step)
        if self.pending or not self.plan or not self.plan.target:
            return False
        if self.detail:
            self.inspect(page, cycle(SEGMENTS, self.detail, step))
        elif 0 <= self.sheet + step < len(PAGES):
            self.sheet += step
            self.focus_row(page)
        else:
            return False
        return True

    def back(self, page):
        if self.picker.choosing:
            self.picker.close(page)
        elif self.detail:
            if self.pending:
                self.cancel()
                page.focus = 'watch'
            else:
                page.focus = self.detail
                self.error, self.detail = '', None
        else:
            self.cancel()
            page.ultimate = None
            page.view, page.focus = 'home', 'ultimate'
        return 'changed'

    def key(self, page, key, backwards):
        if key in ('Return', 'KP_Enter', 'space'):
            return page.activate()
        if key in ('Home', 'End') and self.picker.choosing:
            self.picker.end(page, key == 'End')
        elif key in ('Home', 'End') and self.plan and self.plan.target and not self.pending:
            number = SEGMENTS[0 if key == 'Home' else -1]
            if self.detail:
                self.inspect(page, number)
            else:
                self.sheet, page.focus = int(key == 'End'), number
        elif key in ('Left', 'Right') and page.focus in ULTIMATES:
            return self.choose(page, cycle(ULTIMATES, page.focus, -1 if key == 'Left' else 1))
        elif key in ('Left', 'Right', 'Prior', 'Next'):
            self.turn(page, -1 if key in ('Left', 'Prior') else 1)
        elif key in ('Tab', 'Up', 'Down'):
            step = -1 if key == 'Up' or key == 'Tab' and backwards else 1
            page.focus = cycle(self.controls, page.focus, step)
        return 'changed'

    def activate(self, page):
        key = page.focus
        if key == 'player':
            self.picker.open(page, page.records.runs)
            return 'changed'
        if self.picker.choosing and isinstance(key, int):
            self.picker.close(page, key)
            return self.choose(page, PERSONAL)
        if key in ULTIMATES:
            return self.choose(page, key)
        if key == 'retry':
            self.cache.clear()
            self.filtered = None
            return self.choose(page, self.source)
        if key in ('prev', 'previous', 'next'):
            self.turn(page, 1 if key == 'next' else -1)
        elif isinstance(key, int):
            self.inspect(page, key)
        elif key == 'watch':
            try:
                self.pending = LiveRead(self.selected.recording, page.ghost.resources, page.ghost.path)
                page.focus = 'back'
                return 'read_ultimate'
            except (OSError, RuntimeError, MemoryError):
                self.error = 'Replay unavailable. Check again.'
                page.focus = 'retry'
        elif key == 'race':
            clock, ghost = page.clock, page.ghost.settings
            clock.use_ultimate(self.plan)
            clock.enabled = True
            ghost.set_mode(ghost.last_mode if self.plan.levels else 'off')
            self.back(page)
            return 'speedrun_update'
        return 'changed'
