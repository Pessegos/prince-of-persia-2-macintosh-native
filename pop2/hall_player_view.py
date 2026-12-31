"""Shared native controls for choosing a name from local ranked wins."""

from pop2.menu_theme import c


def player_controls(picker):
    for i, key in enumerate(picker.controls):
        if isinstance(key, int):
            y = 93 + 26 * i
            yield key, (48, y - 12, 464, y + 12)
        elif key in ('previous', 'next'):
            x = 48 if key == 'previous' else 433
            yield key, (x, 33, x + 31, 59)


def player_button(view, picker):
    player = picker.selected
    left, _, right, _ = view.boxes['player']
    view.button('player', '')
    ink = view.gold if view.page.focus == 'player' or player else view.white
    view.text(player.name if player else 'All players', (left + right) // 2, 309, ink,
              width=right - left - 12, shorten=True)


def draw_players(view, picker, uninterrupted):
    view.title('Filter by player', radius=154)
    for key, step in (('previous', -1), ('next', 1)):
        if key in view.boxes:
            view.arrow_button(key, step)
    view.text('Name', 77, 69, view.muted, 'left')
    view.text('Runs (no loads)' if uninterrupted else 'Runs', 453, 69, view.muted, 'right')
    view.draw.line((48, 79, 464, 79), fill=c('#626262'))
    for row, key in enumerate([0, *picker.rows]):
        left, top, right, bottom = view.boxes[key]
        y = top + 12
        name, count = 'All players', picker.counts.total()
        if key:
            win = picker.players[key - 1]
            name, count = win.name, picker.counts[win.player]
        focused = key == view.page.focus
        if focused or row % 2 == 0:
            view.draw.rectangle((left, top, right, bottom), fill=c('#303030' if focused else '#1c1c1c'))
        if key == picker.index:
            view.diamond(61, y, view.gold)
        view.text(name, 77, y, view.gold if focused else view.white, 'left', 286)
        view.text(f'{count:,}', 453, y, view.gold if focused else view.muted, 'right', 78)
    if 'previous' in view.boxes or 'next' in view.boxes:
        rows = picker.rows
        span = f'Player {rows.start}' if len(rows) == 1 else f'Players {rows.start}-{rows.stop - 1}'
        label = f'{span} of {len(picker.players)}'
    else:
        label = '1 player' if len(picker.players) == 1 else f'{len(picker.players):,} players'
    view.text(label, 55, 309, view.muted, 'left', 300)
