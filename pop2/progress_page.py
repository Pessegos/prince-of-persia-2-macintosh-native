"""Shared history, player selection and chart for Recorded wins and Progress."""

from collections import Counter
from dataclasses import InitVar, dataclass, field

from pop2.hall_history import Finish


# Leave at least 15 pixels between points at the game's native resolution.
LEFT, RIGHT = 144, 450
PLOT_TOP = 112
TOP, BOTTOM = PLOT_TOP + 13, PLOT_TOP + 93
WINDOW = 21
PLAYERS_PER_PAGE = 7


def offset_for_player(index):
    """First page includes player 1. Row zero is always All players."""
    return max(0, index - 1) // PLAYERS_PER_PAGE * PLAYERS_PER_PAGE


@dataclass
class ProgressPage:
    wins: list[Finish]
    deaths: bool = False
    index: int = 0
    start: int = 0
    values: list[int] = field(default_factory=list)
    records: set[int] = field(default_factory=set)
    low: int = 0
    high: int = 0

    roster: InitVar[list[Finish] | None] = None
    players: list[Finish] = field(init=False)
    player_index: int = 0
    player_offset: int | None = None
    counts: Counter[str] = field(default_factory=Counter)

    def __post_init__(self, roster):
        # Keep names available even if No loads hides every run by one of
        # them. Match personal bests by name, most recent spelling first.
        names = {}
        for win in reversed(self.wins if roster is None else roster):
            names.setdefault(win.player, win)
        self.players = list(names.values())
        self.refresh(self.wins)

    @property
    def selected_player(self):
        return self.players[self.player_index - 1] if self.player_index else None

    @property
    def choosing(self):
        return self.player_offset is not None

    @property
    def player_rows(self):
        last = min(len(self.players), self.player_offset + PLAYERS_PER_PAGE)
        return range(self.player_offset + 1, last + 1)

    @property
    def filter_controls(self):
        return ['player', 'no_loads'] if len(self.players) > 1 else ['no_loads']

    @property
    def summary_controls(self):
        actions = ['progress', 'back'] if self.wins else ['back']
        return [*self.filter_controls, *actions]

    @property
    def controls(self):
        if self.choosing:
            items = [0, *self.player_rows]  # All players stays on every page.
            if self.player_offset:
                items.append('previous')
            if self.player_rows.stop <= len(self.players):
                items.append('next')
            return [*items, 'back']
        items = ['chart'] if self.wins else []
        if len(self.wins) > 1:
            items.extend(('previous', 'next'))
        return [*items, *self.filter_controls, 'metric', 'back']

    def apply_filters(self, wins):
        # Keep the all-player results available for the counts in the picker.
        if self.selected_player:
            player = self.selected_player.player
            wins = [win for win in wins if win.player == player]
        self.refresh(wins)

    def refresh(self, wins):
        key = self.wins[self.index].key if self.values else None
        self.wins = wins
        self.values = [win.campaign.total.deaths if self.deaths else win.ticks for win in wins]
        self.low, self.high = min(self.values, default=0), max(self.values, default=0)
        # Compute records across the entire filtered history, including
        # earlier results outside the visible window. A tie is not a new best.
        self.records.clear()
        best = None
        for i, value in enumerate(self.values):
            if best is None or value < best:
                self.records.add(i)
                best = value
        self.index = next((i for i, win in enumerate(wins) if win.key == key), max(0, len(wins) - 1))
        self.start = min(self.start, max(0, len(wins) - WINDOW))
        self.select(self.index)

    def metric(self):
        self.deaths = not self.deaths
        self.refresh(self.wins)

    @property
    def visible(self):
        return range(self.start, min(self.start + WINDOW, len(self.values)))

    def select(self, index):
        self.index = index
        self.start = max(index - WINDOW + 1, min(index, self.start))

    def x(self, index):
        n = len(self.visible)
        if n == 1:
            return (LEFT + RIGHT) // 2
        return LEFT + round((index - self.start) * (RIGHT - LEFT) / (n - 1))

    def points(self):
        # Keep a constant scale while scrolling. Horizontal spacing is by
        # finish order, even when two wins were on the same day.
        lo, hi = self.low, self.high
        for i in self.visible:
            if hi == lo:
                y = (TOP + BOTTOM) // 2
            else:
                y = TOP + round((hi - self.values[i]) * (BOTTOM - TOP) / (hi - lo))
            yield i, self.x(i), y

    @staticmethod
    def hit(x, y):
        # The scale at the left of the plot is just a label.
        return y < PLOT_TOP or x >= LEFT - 11

    def hover(self, target, x, y):
        # Both rows above the graph open the current result. Crossing
        # them on the way to the name must not select another run.
        if target == 'chart' and self.wins and x is not None and y is not None and y >= PLOT_TOP:
            index = min(self.visible, key=lambda i: abs(self.x(i) - x))
            if index != self.index:
                self.select(index)
                return True
        return False

    def turn(self, page, step):
        if self.choosing:
            offset = self.player_offset + step * PLAYERS_PER_PAGE
            if not 0 <= offset < len(self.players):
                return False
            self.player_offset = offset
            page.focus = self.player_rows.start
            return True
        if len(self.wins) < 2:
            return False
        self.select((self.index + step) % len(self.wins))
        page.focus = 'chart'
        return True

    def end(self, page, last):
        if self.choosing:
            page.focus = len(self.players) if last else 0
            self.player_offset = offset_for_player(page.focus)
        elif self.wins:
            self.select(len(self.wins) - 1 if last else 0)
            page.focus = 'chart'

    def activate(self, page, hall, x=None, y=None):
        key = page.focus
        if key == 'progress':
            self.select(len(self.wins) - 1)
            page.detail, page.focus = 'progress', 'chart'
        elif key in ('previous', 'next'):
            self.turn(page, -1 if key == 'previous' else 1)
        elif key == 'player':
            self.counts = Counter(win.player for win in page.wins)
            self.player_offset = offset_for_player(self.player_index)
            page.focus = self.player_index
        elif self.choosing and isinstance(key, int):
            self.player_index = key
            self.apply_filters(page.wins)
            self.back(page)
            if page.detail == 'progress' and self.wins:
                page.focus = 'chart'
        elif key == 'no_loads':
            page.filter_wins(hall)
            self.apply_filters(page.wins)
        elif key == 'chart' and self.wins:
            self.hover(key, x, y)
            hall.open_detail(self.wins[self.index])
        elif key == 'metric':
            self.metric()
        return 'changed'

    def back(self, page):
        if self.choosing:
            self.player_offset = None
            page.focus = 'player'
            return True
        if page.detail == 'progress':
            page.detail = 'recorded'
            page.focus = 'progress' if self.wins else 'no_loads'
            return True
        return False
