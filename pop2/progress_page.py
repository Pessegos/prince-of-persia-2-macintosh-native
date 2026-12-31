"""Chronological progress across the same local results as Recorded wins."""

from dataclasses import dataclass, field

from pop2.hall_history import Finish


# Leave at least 15 pixels between points at the game's native resolution.
LEFT, RIGHT = 144, 450
PLOT_TOP = 112
TOP, BOTTOM = PLOT_TOP + 13, PLOT_TOP + 93
WINDOW = 21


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

    def __post_init__(self):
        self.refresh(self.wins)

    @property
    def controls(self):
        items = ['chart'] if self.wins else []
        if len(self.wins) > 1:
            items.extend(('previous', 'next'))
        return [*items, 'no_loads', 'metric', 'back']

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
        if len(self.wins) < 2:
            return False
        self.select((self.index + step) % len(self.wins))
        page.focus = 'chart'
        return True

    def end(self, page, last):
        if self.wins:
            self.select(len(self.wins) - 1 if last else 0)
            page.focus = 'chart'

    def activate(self, page, hall, x=None, y=None):
        key = page.focus
        if key in ('previous', 'next'):
            self.turn(page, -1 if key == 'previous' else 1)
        elif key == 'no_loads':
            page.filter_wins(hall)
            self.refresh(page.wins)
        elif key == 'chart' and self.wins:
            self.hover(key, x, y)
            hall.open_detail(self.wins[self.index])
        elif key == 'metric':
            self.metric()
        return 'changed'

    def back(self, page):
        return False
