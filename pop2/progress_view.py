"""An inspectable line graph within the Hall's existing native panel."""

from pop2.campaign_timer import format_time
from pop2.hall_view import date_label
from pop2.menu_theme import c
from pop2.progress_page import LEFT, RIGHT, TOP, BOTTOM, PLOT_TOP
from pop2.statistics_view import BACK, MIDDLE, MODE, mean_time, plural


CHART = (48, 62, 464, BOTTOM + 12)
COMPACT_FOOTER = {
    'player': (48, 294, 162, 325),
    'no_loads': (168, 294, 271, 325),
    'middle': (277, 294, 402, 325),
    'back': (408, 294, 464, 325),
}


def progress_controls(page):
    keys = page.controls
    footer = COMPACT_FOOTER if 'player' in keys else {'no_loads': MODE, 'middle': MIDDLE, 'back': BACK}
    for i, key in enumerate(keys):
        if isinstance(key, int):
            y = 93 + 26 * i
            yield key, (48, y - 12, 464, y + 12)
        elif key in ('previous', 'next'):
            x = 48 if key == 'previous' else 433
            yield key, (x, 33, x + 31, 59)
        elif key == 'chart':
            yield key, CHART
        else:
            yield key, footer['middle' if key in ('metric', 'progress') else key]


def draw_players(view, panel):
    view.title('Filter by player', radius=154)
    for key, step in (('previous', -1), ('next', 1)):
        if key in view.boxes:
            view.arrow_button(key, step)
    view.text('Name', 77, 69, view.muted, 'left')
    view.text('Runs (no loads)' if view.page.uninterrupted else 'Runs', 453, 69, view.muted, 'right')
    view.draw.line((48, 79, 464, 79), fill=c('#626262'))
    for row, key in enumerate([0, *panel.player_rows]):
        left, top, right, bottom = view.boxes[key]
        y = top + 12
        name, count = 'All players', len(view.page.wins)
        if key:
            win = panel.players[key - 1]
            name, count = win.name, panel.counts[win.player]
        focused = key == view.page.focus
        if focused or row % 2 == 0:
            view.draw.rectangle((left, top, right, bottom), fill=c('#303030' if focused else '#1c1c1c'))
        if key == panel.player_index:
            view.diamond(61, y, view.gold)
        view.text(name, 77, y, view.gold if focused else view.white, 'left', 286)
        view.text(f'{count:,}', 453, y, view.gold if focused else view.muted, 'right', 78)
    if 'previous' in view.boxes or 'next' in view.boxes:
        rows = panel.player_rows
        label = f'Players {rows.start}-{rows.stop - 1} of {len(panel.players)}'
    else:
        label = plural(len(panel.players), 'player')
    view.text(label, 55, 309, view.muted, 'left', 300)
    view.button('back', 'Back')


def difference(delta, deaths):
    if not delta:
        return 'Same count' if deaths else 'Same time'
    if deaths:
        return f'{abs(delta):,} ' + ('fewer' if delta < 0 else 'more')
    return format_time(abs(delta)) + (' faster' if delta < 0 else ' slower')


def average(values, deaths):
    total = sum(values)
    if deaths:
        units, rest = divmod((total * 100 + len(values) // 2) // len(values), 100)
        return f'{units:,}.{rest:02}'.removesuffix('0')
    return mean_time(total, len(values))


def timeline(view, panel):
    draw = view.draw
    view.diamond(57, 227, view.gold)
    view.text('Record', 68, 227, view.muted, 'left')
    draw.line((135, 220, 135, 234), fill=c('#626262'))
    first, last = panel.visible.start + 1, panel.visible.stop
    if first == last:
        view.text('First run', panel.x(0), 227, view.muted)
        return
    # A scrolled window may show neither end of the history.
    left = 'First run' if first == 1 else f'Run {first}'
    right = 'Latest run' if last == len(panel.wins) else f'Run {last}'
    start = LEFT + view.text(left, LEFT, 227, view.muted, 'left', 108) + 10
    end = RIGHT - view.text(right, RIGHT, 227, view.muted, 'right', 108) - 12
    draw.line((start, 227, end, 227), fill=c('#626262'))
    draw.polygon(((end - 3, 224), (end, 227), (end - 3, 230)), fill=view.muted)


def plot(view, panel):
    low, high = panel.low, panel.high
    points = list(panel.points())
    draw = view.draw
    draw.rectangle((48, PLOT_TOP, 464, 238), fill=c('#1c1c1c'))
    mid = (TOP + BOTTOM) // 2
    scale = ((high, TOP), (low, BOTTOM)) if low < high else ((low, mid),)
    view.text('Deaths' if panel.deaths else 'Time', 92, mid if low < high else TOP, view.muted)
    for value, y in scale:
        label = f'{value:,}' if panel.deaths else format_time(value)
        view.text(label, LEFT - 15, y, view.muted, 'right', 78)
        for x in range(LEFT, RIGHT, 5):
            draw.line((x, y, x + 1, y), fill=c('#626262'))
    cursor = panel.x(panel.index)
    draw.line((cursor, TOP - 9, cursor, BOTTOM + 9), fill=view.gold)
    if len(points) > 1:
        draw.line([(x, y) for _, x, y in points], fill=view.muted, width=2)
    for i, x, y in points:
        if i in panel.records:
            view.diamond(x, y, view.gold, 4)
        else:
            draw.rectangle((x - 2, y - 2, x + 2, y + 2), fill=view.white)
        if i == panel.index:
            draw.rectangle((x - 6, y - 6, x + 6, y + 6), outline=view.gold)
    if panel.start:
        draw.polygon(((132, mid), (136, mid - 4), (136, mid + 4)), fill=view.muted)
    if panel.visible.stop < len(panel.wins):
        draw.polygon(((458, mid - 4), (462, mid), (458, mid + 4)), fill=view.muted)
    timeline(view, panel)


def draw_progress(view, panel):
    n = len(panel.wins)
    view.title(plural(n, 'completed run') if n else 'Completed runs', radius=154)
    if not panel.wins:
        hint = ('Clear No loads or choose another player.' if panel.selected_player
                else 'Clear No loads to see all ranked wins.')
        view.message('No wins without loads', hint)
        return
    if n > 1:
        view.arrow_button('previous', -1)
        view.arrow_button('next', 1)
    win = panel.wins[panel.index]
    run = panel.index + 1
    view.button('chart', '', (48, 62, 464, 85))
    view.text(f'Run {run}', 55, 73, view.gold, 'left', 121)
    view.text(win.name, 249, 73, view.white, width=135, shorten=True)
    view.text(date_label(win), 441, 73, view.muted, 'right', 118)
    view.draw.polygon(((450, 68), (455, 73), (450, 78)), fill=view.gold)
    view.draw.rectangle((48, 86, 464, 109), fill=c('#222222'))
    view.draw.line((259, 90, 259, 104), fill=c('#626262'))
    view.text('Finish time', 55, 97, view.muted, 'left')
    view.text(format_time(win.ticks), 246, 97, view.white if panel.deaths else view.gold, 'right', 90)
    view.text('Deaths', 273, 97, view.muted, 'left')
    view.text(f'{win.campaign.total.deaths:,}', 455, 97, view.gold if panel.deaths else view.white, 'right', 99)
    plot(view, panel)
    if run == 1:
        baseline = 'First matching win' if view.page.uninterrupted else 'Your first win sets the baseline.'
        view.text(baseline, 256, 253, view.white, width=408)
        view.hint('Choose a later run to compare.' if n > 1 else
                  'Finish again without loading a save.' if view.page.uninterrupted else
                  'Finish again to see your progress.')
        return
    start = max(0, run - 5)
    recent = panel.values[start:run]
    view.text(f'Average of runs {start + 1}-{run}', 55, 253, view.muted, 'left', 275)
    view.text(average(recent, panel.deaths), 455, 253, view.white, 'right', 119)
    view.text(f'Run {run} vs run 1', 55, 275, view.muted, 'left', 186)
    change = difference(panel.values[panel.index] - panel.values[0], panel.deaths)
    view.text(change, 455, 275, view.gold, 'right', 207)
