"""Source and timing details for an Ultimate race, in the native Hall panel."""

from pop2.campaign_timer import format_time
from pop2.hall_player_view import draw_players, player_button, player_controls
from pop2.hall_view import CLOSE, DETAILS, NEXT, PREV, category, date_label
from pop2.menu_theme import c
from pop2.speedrun import COMMUNITY, PERSONAL, ULTIMATES
from pop2.ultimate_page import PAGES


def ultimate_controls(panel):
    if panel.picker.choosing:
        yield from player_controls(panel.picker)
        yield 'back', CLOSE
        return
    keys = panel.controls
    compact = 'player' in keys
    for key in keys:
        if key == PERSONAL:
            yield key, (48, 33, 166, 59)
        elif key == COMMUNITY:
            yield key, (346, 33, 464, 59)
        elif key == 'player':
            yield key, (48, 294, 165, 325)
        elif key == 'back':
            yield key, (379, 294, 464, 325) if compact else CLOSE
        elif key in ('prev', 'next'):
            if panel.detail:
                x = 48 if key == 'prev' else 433
                yield key, (x, 33, x + 31, 59)
            elif compact:
                x = 173 if key == 'prev' else 226
                yield key, (x, 294, x + 31, 325)
            else:
                yield key, PREV if key == 'prev' else NEXT
        elif key in ('race', 'retry'):
            yield key, (265, 294, 371, 325) if compact else DETAILS
        elif key == 'watch':
            yield key, (48, 294, 335, 325)
        elif isinstance(key, int):
            y = 125 + PAGES[panel.sheet].index(key) * (21 if panel.sheet else 25)
            yield key, (48, y - 10, 464, y + 10)


def source(view, finish, y):
    if finish is None:
        view.text('No compatible recording', 59, y, view.muted, 'left', 375)
        return
    view.text(view.hall.library.name(finish), 59, y, view.white, 'left', 252, shorten=True)
    view.text(date_label(finish), 453, y, view.muted, 'right', 127)
    label = ('Imported' if finish.shared else 'Local') + '    /    ' + category(finish)
    view.text(label, 59, y + 23, view.muted, 'left', 240)
    view.text('Run   ' + format_time(finish.ticks), 453, y + 23, view.muted, 'right', 142)


def detail(view, panel):
    row = panel.selected
    view.title('Levels 6 and 7' if row.number == 6 else f'Level {row.number}', radius=156)
    same = row.recording == row.fastest
    for y, label, win, ticks in ((81, 'Fastest replay', row.recording, row.recorded),
                                 (181, 'Best time', row.fastest, row.best)):
        if same and y == 181:
            break
        view.draw.rectangle((48, y - 14, 464, y + 14), fill=c('#1c1c1c'))
        view.text(label, 59, y, view.gold, 'left')
        view.text(format_time(ticks) if ticks else '-', 453, y, view.gold, 'right', 210)
        source(view, win, y + 31)
    if same:
        times = row.recording.campaign.levels
        start = sum(times[n].ticks for n in range(1, row.number))
        lines = [('Replay starts at', format_time(start))]
        if row.number == 6:
            lines.extend((f'Level {n}', format_time(times[n].ticks)) for n in (6, 7))
        else:
            lines.extend([('Deaths', times[row.number].deaths), ('Restarts', times[row.number].restarts)])
        for i, (label, value) in enumerate(lines):
            y = 178 + i * 28
            if not i % 2:
                view.draw.rectangle((48, y - 13, 464, y + 13), fill=c('#1c1c1c'))
            view.text(label, 59, y, view.muted, 'left')
            view.text(value, 453, y, view.white, 'right', 210)
    if panel.pending:
        hint = 'Opening the source replay...'
    elif panel.error:
        hint = panel.error
        view.button('retry', 'Check again')
    else:
        view.arrow_button('prev', -1)
        view.arrow_button('next', 1)
        if row.recording:
            view.button('watch', 'Watch from here')
            if row.number == 6:
                # The verified replay identifies the route even when the
                # fastest time came from an older result without an image.
                hint = ('Level 6 left exit   /   Level 7 lower entry' if panel.plan.levels[7].entry == 1
                        else 'Level 6 right exit   /   Level 7 upper entry')
            elif row.best != row.recorded:
                hint = 'Ghost is ' + format_time(row.recorded - row.best) + ' slower than best.'
            else:
                hint = 'The replay matches the best time.'
        else:
            hint = 'Only the time is available.'
    view.text(hint, 256, 273, view.muted, width=412)


def rows(view, panel):
    plan = panel.plan
    focus = view.page.focus
    for label, x, align in (('Lvl', 71, 'center'), ('Source', 102, 'left'),
                            ('Ghost', 342, 'right'), ('Best', 454, 'right')):
        view.text(label, x, 76, view.muted, align)
    view.draw.rectangle((48, 89, 464, 112), fill=c('#1c1c1c'))
    view.text('Total', 54, 100, view.gold, 'left')
    if plan.uninterrupted:
        scope = 'No loads'
    elif plan.source == COMMUNITY:
        scope = '+ Imports'
    else:
        scope = '1 player' if plan.player else 'Local only'
    view.text(scope, 116, 100, view.muted, 'left', 111)
    view.text(format_time(plan.target.ticks) if plan.levels else '-', 342, 100, view.gold, 'right', 105)
    view.text(format_time(plan.theoretical.ticks), 454, 100, view.gold, 'right', 105)
    for i, n in enumerate(PAGES[panel.sheet]):
        row = plan.segments[n]
        box = view.boxes[n]
        y = box[1] + 10
        ink = view.gold if focus == n else view.white
        win = row.recording or row.fastest
        if n == focus or i % 2:
            view.draw.rectangle(box, fill=c('#303030' if n == focus else '#1c1c1c'))
        if n == focus:
            view.draw.rectangle((48, y - 10, 50, y + 10), fill=view.gold)
        view.text('6-7' if n == 6 else n, 71, y, view.gold if n == focus else view.muted)
        if win.shared:
            view.diamond(93, y, view.gold, 3)
        view.text(view.hall.library.name(win), 102, y, ink, 'left', 129, shorten=True)
        view.text(format_time(row.recorded) if row.recorded else '-', 342, y, ink, 'right', 105)
        view.text(format_time(row.best), 454, y, ink, 'right', 105)
    if isinstance(focus, int):
        row = plan.segments[focus]
        if not row.recording:
            hint = 'No replay. Use clock to race the best time.'
        elif row.recorded != row.best:
            hint = 'No playable replay for the best time.'
        elif focus == 6:
            hint = 'One route for both levels. Select to watch.'
        else:
            origin = 'Imported' if row.recording.shared else 'Local'
            hint = origin + '    ' + date_label(row.recording) + '    Select for details'
    elif focus == COMMUNITY:
        hint = ('Diamonds mark imported replays.' if plan.source == COMMUNITY else
                'All local players plus imported replays.')
    elif focus == 'player':
        hint = 'Choose whose runs make up the ghost.'
    elif focus == PERSONAL:
        hint = ('Pick a player or use all local wins.' if len(panel.picker.players) > 1 else
                'Ranked wins from this Hall.')
    elif not plan.levels:
        hint = 'No compatible replays. Times only.'
    elif focus == 'race':
        hint = 'Time to beat    ' + format_time(plan.target.ticks)
    else:
        hint = 'Return without changing your target.'
    view.text(hint, 256, 276, view.muted, width=412)
    view.arrow_button('prev' if panel.sheet else 'next', -1 if panel.sheet else 1)
    center = (231 if panel.sheet else 199) if 'player' in view.boxes else 113
    view.text(f'{panel.sheet + 1}/2', center, 309, width=46)
    view.button('race', 'Race' if plan.levels else 'Use clock')


def draw_ultimate(view):
    panel = view.page.ultimate
    if panel.picker.choosing:
        draw_players(view, panel.picker, view.page.records.uninterrupted)
        return
    if panel.detail:
        detail(view, panel)
        return
    view.title('Ultimate', radius=81)
    for key, label in ULTIMATES.items():
        view.button(key, label)
        if key == panel.source:
            left, _, right, y = view.boxes[key]
            view.draw.rectangle((left, y - 1, right, y), fill=view.gold)
    if 'player' in view.boxes:
        player_button(view, panel.picker)
    if panel.plan and panel.plan.target:
        rows(view, panel)
        return
    local_hint = 'Only local ranked wins count here.'
    if panel.pending:
        title = 'Checking replays...'
        hint = f'{panel.pending.checked} checked'
    elif panel.error:
        title, hint = panel.error, 'Your target is unchanged.'
        view.button('retry', 'Check again')
    elif view.hall.history_error and panel.source == PERSONAL:
        title, hint = 'History unavailable', 'Your file has been left untouched.'
    elif panel.player:
        title, hint = 'No wins without loads', 'Change player or clear No loads in Speedrun.'
    elif view.page.hidden_by_no_loads(imports=panel.source == COMMUNITY):
        title, hint = 'No matching times', 'Clear No loads in Speedrun.'
    elif panel.source == PERSONAL:
        title, hint = 'No ranked wins yet', 'Finish a full game without assists.'
        local_hint = 'Enter your name to save a ranked time.'
    else:
        title, hint = 'No compatible runs', 'Import a ranked replay or finish a game.'
    view.text(title, 256, 157, view.gold, width=405)
    view.text(hint, 256, 186, view.muted, width=405)
    if not panel.pending:
        if view.page.focus == COMMUNITY or view.page.focus == 'back' and panel.source == COMMUNITY:
            hint = 'Add shared runs in Replays with Import.'
        else:
            hint = local_hint
        view.text(hint, 256, 269, view.muted, width=408)
