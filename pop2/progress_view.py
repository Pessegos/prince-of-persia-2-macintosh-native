"""An inspectable line graph within the Hall's existing native panel."""

from pop2.campaign_timer import format_time
from pop2.hall_view import date_label
from pop2.menu_theme import c
from pop2.progress_page import LEFT, RIGHT, TOP, BOTTOM, PLOT_TOP
from pop2.statistics_view import mean_time


CHART = (48, 62, 464, 197)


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


def plot(view, panel):
    low, high = panel.low, panel.high
    points = list(panel.points())
    draw = view.draw
    draw.rectangle((48, PLOT_TOP, 464, 197), fill=c('#1c1c1c'))
    scale = ((high, TOP), (low, BOTTOM)) if low < high else ((low, (TOP + BOTTOM) // 2),)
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
        draw.polygon(((135, 143), (139, 139), (139, 147)), fill=view.muted)
    if panel.visible.stop < len(panel.wins):
        draw.polygon(((459, 143), (455, 139), (455, 147)), fill=view.muted)


def draw_progress(view, panel):
    view.title('Progress', radius=154)
    if not panel.wins:
        view.message('No wins without loads', 'Clear No loads to see all ranked wins.')
        return
    if len(panel.wins) > 1:
        view.arrow_button('previous', -1)
        view.arrow_button('next', 1)
    win = panel.wins[panel.index]
    n = len(panel.wins)
    view.button('chart', '', (48, 62, 464, 85))
    view.text(f'Win {panel.index + 1} of {n}', 55, 73, view.gold, 'left', 121)
    view.text(win.name, 249, 73, view.white, width=135, shorten=True)
    view.text(date_label(win), 441, 73, view.muted, 'right', 118)
    view.draw.polygon(((450, 68), (455, 73), (450, 78)), fill=view.gold)
    plot(view, panel)
    # Both exact values stay visible as the focus moves or the metric changes.
    view.text('Time', 57, 214, view.muted, 'left')
    view.text(format_time(win.ticks), 246, 214, view.gold if not panel.deaths else view.white, 'right', 132)
    view.text('Deaths', 273, 214, view.muted, 'left')
    view.text(f'{win.campaign.total.deaths:,}', 455, 214, view.gold if panel.deaths else view.white, 'right', 99)
    view.draw.line((48, 229, 464, 229), fill=c('#626262'))
    view.diamond(57, 246, view.gold, 4)
    view.text('New best', 71, 246, view.muted, 'left')
    if n == 1:
        view.hint('Your first win sets the baseline.')
        return
    recent = panel.values[-5:]
    view.text(f'Last {len(recent)} average', 195, 246, view.muted, 'left')
    view.text(average(recent, panel.deaths), 455, 246, view.white, 'right', 119)
    view.text('Latest vs first', 54, 274, view.muted, 'left')
    change = difference(panel.values[-1] - panel.values[0], panel.deaths)
    view.text(change, 455, 274, view.gold, 'right', 223)
