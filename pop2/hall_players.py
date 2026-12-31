"""Player selection for local ranked wins, shared by Statistics and Ultimate."""

from collections import Counter

from pop2.hall_history import player_key


PLAYERS_PER_PAGE = 7


def offset_for_player(index):
    """First page includes player 1. Row zero is always All players."""
    return max(0, index - 1) // PLAYERS_PER_PAGE * PLAYERS_PER_PAGE


class PlayerPicker:
    def __init__(self, roster, name=''):
        # Build from all ranked wins in chronological order. No loads may
        # hide a player's runs, but it should never hide the player.
        names = {}
        for win in reversed(roster):
            names.setdefault(win.player, win)
        self.players = list(names.values())
        key = player_key(name)
        self.index = next((i for i, win in enumerate(self.players, 1) if win.player == key), 0)
        self.offset = None
        self.counts = Counter()

    @property
    def selected(self):
        return self.players[self.index - 1] if self.index else None

    @property
    def choosing(self):
        return self.offset is not None

    @property
    def rows(self):
        last = min(len(self.players), self.offset + PLAYERS_PER_PAGE)
        return range(self.offset + 1, last + 1)

    @property
    def controls(self):
        items = [0, *self.rows]  # All players stays on every page.
        if self.offset:
            items.append('previous')
        if self.rows.stop <= len(self.players):
            items.append('next')
        return [*items, 'back']

    def open(self, page, wins):
        self.counts = Counter(win.player for win in wins)
        self.offset = offset_for_player(self.index)
        page.focus = self.index

    def turn(self, page, step):
        offset = self.offset + step * PLAYERS_PER_PAGE
        if not 0 <= offset < len(self.players):
            return False
        self.offset = offset
        page.focus = self.rows.start
        return True

    def end(self, page, last):
        page.focus = len(self.players) if last else 0
        self.offset = offset_for_player(page.focus)

    def close(self, page, index=None):
        if index is not None:
            self.index = index
        self.offset = None
        page.focus = 'player'
