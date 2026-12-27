"""Replay library at the Hall's native resolution."""

from pop2.campaign_timer import format_time
from pop2.ghost_markers import ART, symbol
from pop2.hall_of_fame import ReplayRow
from pop2.hall_view import CLOSE, DETAILS, FILTER, NEXT, PREV, category, date_label, row_rect
from pop2.menu_theme import c
from pop2.replay_library import FavoriteRow
from pop2.unfinished import Unfinished


CURRENT = ('watch_current', 'last_level', 'last_death', 'save_replay')


def current_box(index):
    y = 101 + 40 * index
    return 48, y, 464, y + 33


def library_controls(hall):
    library = hall.library
    if library.view == 'exports':
        yield from library.videos.controls.items()
        return
    if library.view == 'remove':
        yield 'cancel', (81, 255, 243, 286)
        yield 'confirm', (269, 255, 431, 286)
        return
    if library.view == 'current':
        for i, key in enumerate(CURRENT):
            if key in hall.controls:
                yield key, current_box(i)
    elif library.view == 'list':
        if library.current:
            yield 'current', (48, 33, 181, 59)
        yield 'exports', (331, 33, 464, 59)
        for key, x, right in zip(library.TABS, (48, 137, 240, 360), (133, 236, 356, 464)):
            yield key, (x, 66, right, 94)
        for i in range(len(library.visible)):
            _, top, _, bottom = row_rect(i)
            yield FavoriteRow(i), (51, top + 1, 76, bottom - 1)
            yield ReplayRow(i), (224, top + 1, 244, bottom - 1)
            yield i, row_rect(i)
        if library.page:
            yield 'prev', PREV
        if library.page + 1 < library.pages:
            yield 'next', NEXT
        yield 'import', DETAILS
    else:
        yield 'rename', (48, 33, 158, 59)
        yield 'favorite', (354, 33, 464, 59)
        if library.selected.ranked:
            yield 'replay', (48, 202, 184, 231)
            yield 'highlights', (193, 202, 381, 231)
            yield 'ghost', (390, 202, 464, 231)
        else:
            yield 'replay', (48, 202, 224, 231)
            yield 'highlights', (233, 202, 464, 231)
        if library.private:
            yield 'remove', FILTER
        elif hall.can_compare:
            yield 'levels', (48, 239, 184, 268)
            yield 'compare', (193, 239, 329, 268)
            yield 'export', (338, 239, 464, 268)
        else:
            yield 'levels', (48, 239, 251, 268)
            yield 'export', (261, 239, 464, 268)
        if not library.private and library.selected.shared:
            yield 'remove', FILTER
    yield 'back', CLOSE


def star(view, x, y, favorite, active):
    if favorite:
        view.image.alpha_composite(symbol('star', active), (x - 7, y - 6))
    else:
        ink = view.white if active else view.muted
        for j, pixels in enumerate(ART['star']):
            for i, pixel in enumerate(pixels):
                if pixel == '#':
                    view.draw.point((x + i - 6, y + j - 5), fill=ink)


def notice(view, y, hint):
    library = view.page.library
    if library.notice:
        view.text(library.notice, 256, y, c('#ff9b9b') if library.failed else view.gold, width=408)
    elif library.notes_error and not (library.private or library.view == 'current' or library.tab == 'unfinished'):
        view.text('Names and favorites unavailable.', 256, y, c('#ff9b9b'), width=408)
    else:
        view.text(hint, 256, y, view.muted, width=408)


def listing(view):
    hall = view.page
    library = hall.library
    favorites = library.tab == 'favorites'
    if library.current:
        view.button('current', 'Current run')
        view.title('Replays', radius=68)
    else:
        view.title('Replays', center=187, radius=131)
    view.button('exports', library.videos.title)
    view.tabs(library.TABS, ('Mine', 'Imported', 'Unfinished', 'Favorites'), library.tab)
    time_label = 'Duration' if favorites or library.tab == 'unfinished' else 'Play time'
    for label, x, align in [('Name', 81, 'left'), ('Source' if favorites else 'Date', 253, 'left'),
                            (time_label, 454, 'right')]:
        view.text(label, x, 111, view.muted, align)
    view.draw.line((48, 121, 464, 121), fill=c('#626262'))
    if not library.rows:
        title, hint = {
            'mine': ('No recorded wins yet', 'During play, choose Current run to watch.'),
            'unfinished': ('No unfinished replays', 'Save a replay from Current run during play.'),
            'imported': ('No imported replays', 'Choose Import to open a shared .p2r file.'),
            'favorites': ('No favorites yet', 'Star a replay to keep it here.'),
        }[library.tab]
        if library.tab == 'mine' and hall.history_error:
            title, hint = 'History unavailable', 'Your file has been left untouched.'
        elif library.tab == 'mine' and hall.history:
            title, hint = 'No recordings found', 'Your results are still in History.'
        elif library.tab == 'mine' and library.current:
            hint = 'Choose Current run to watch now.'
        view.text(title, 256, 179, view.gold)
        view.text(hint, 256, 207, view.muted, width=404)
    for i, finish in enumerate(library.visible):
        chosen = hall.focused_row == i
        left, top, _, bottom = view.boxes[i]
        y = top + 12
        if chosen or i % 2 == 0:
            view.draw.rectangle(view.boxes[i], fill=c('#303030' if chosen else '#1c1c1c'))
        if chosen:
            view.draw.rectangle((left, top, left + 2, bottom), fill=view.gold)
        star(view, 64, y, library.note(finish).favorite, hall.focus == FavoriteRow(i))
        end = view.play_mark(ReplayRow(i), y)
        view.text(library.name(finish), 81, y, view.white, 'left', end - 81, shorten=True)
        source = 'Saved' if isinstance(finish, Unfinished) else 'Guest' if finish.shared else 'Mine'
        view.text(source if favorites else date_label(finish, short=True), 253, y,
                  view.white if chosen else view.muted, 'left', 76)
        view.text(format_time(finish.ticks), 454, y, view.gold if chosen else view.white, 'right', 114)
    if library.pages > 1:
        for key, direction in (('prev', -1), ('next', 1)):
            if key in view.boxes:
                view.arrow_button(key, direction)
        view.text(f'{library.page + 1}/{library.pages}', 113, 309, width=60)
    if hall.focused_row is not None:
        finish = library.visible[hall.focused_row]
        if isinstance(hall.focus, ReplayRow):
            hint = 'Watch replay'
        elif isinstance(hall.focus, FavoriteRow):
            hint = 'Remove from Favorites' if library.note(finish).favorite else 'Add to Favorites'
        elif isinstance(finish, Unfinished):
            hint = 'Open to watch, rename or delete.' if not finish.note.title else finish.name
        elif library.note(finish).title:
            hint = 'Player    ' + finish.name
        else:
            hint = 'Open a replay to watch, rename or share it.'
    elif hall.focus == 'current':
        hint = 'Watch or save your run so far.'
    elif hall.focus == 'exports':
        hint = 'Check progress or open a saved video.'
    elif hall.focus == 'import':
        hint = 'Imported runs stay out of your scores.'
    else:
        hint = 'Left and right change tabs.'
    notice(view, 275, hint)
    view.button('import', 'Import')
    view.button('back', 'Back')


def current_run(view):
    hall = view.page
    live = hall.library.current
    level = next(reversed(live.track.levels))
    view.title('Current run')
    source = 'Practice' if live.practice else 'Partial run' if live.missing_start else 'Campaign'
    view.text(source, 240, 78, view.white, 'right')
    view.diamond(256, 78, view.gold, 3)
    view.text(f'Level {level}', 272, 78, view.white, 'left')
    labels = ('Watch current run', 'Watch last level', 'Watch last death', 'Save replay')
    values = (format_time(live.replay.ticks), f'Level {live.completed}' if live.completed else 'None yet',
              f'Level {live.death.number}' if live.death else 'None yet', 'Unfinished')
    for i, (key, label, value) in enumerate(zip(CURRENT, labels, values)):
        left, top, right, bottom = current_box(i)
        enabled, chosen = key in view.boxes, hall.focus == key
        y = (top + bottom) // 2
        if enabled:
            view.button(key, '')
        else:
            view.draw.rectangle(current_box(i), fill=c('#1c1c1c'))
        ink = view.gold if chosen else view.white if enabled else c('#898989')
        if key == 'save_replay':
            view.draw.rectangle((left + 14, y - 5, left + 15, y + 5), fill=ink)
            view.draw.rectangle((left + 10, y - 1, left + 19, y), fill=ink)
        else:
            view.draw.polygon(((left + 12, y - 5), (left + 12, y + 5), (left + 19, y)), fill=ink)
        view.text(label, left + 32, y, ink, 'left', 207)
        view.text(value, right - 13, y, view.gold if enabled else ink, 'right', 143)
    hints = {
        'watch_current': 'Watch from the first recorded moment.' if not live.missing_start
                         else 'Only part of this run was recorded.',
        'last_level': 'Replay the last level you completed.',
        'last_death': 'See the last few seconds before the retry.' if live.death and not live.death.extra
                      else 'Review the lead-up and the impact.',
        'save_replay': 'Keep a local copy without adding a score.',
        'back': 'Return to your replay library.',
    }
    notice(view, 275, hints.get(hall.focus, ''))
    view.button('back', 'Back')


def detail(view):
    hall = view.page
    library = hall.library
    finish = library.selected
    view.title('Unfinished' if library.private else 'Imported' if finish.shared else 'My replay', radius=88)
    view.button('rename', 'Rename')
    view.button('favorite', '')
    active = hall.focus == 'favorite'
    star(view, 368, 46, library.note(finish).favorite, active)
    view.text('Favorite', 418, 46, view.gold if active else view.white, width=79)
    renamed = bool(library.note(finish).title)
    view.text(library.name(finish), 256, 75 if renamed else 80, view.white, width=402)
    if renamed:
        view.text(finish.name if library.private else 'Player    ' + finish.name, 256, 94, view.muted, width=402)
    view.text(format_time(finish.ticks), 256, 121 if renamed else 111, view.gold, width=398, scale=2)
    y = 148 if renamed else 138
    view.text(date_label(finish), 240, y, view.muted, 'right')
    view.diamond(256, y, view.gold, 3)
    if library.private:
        label = 'Practice' if finish.practice else 'Partial run' if finish.missing_start else 'Campaign'
    else:
        label = category(finish)
    view.text(label, 272, y, view.muted, 'left')
    hints = {
        'rename': 'Only you see this name.',
        'favorite': 'Remove from Favorites' if library.note(finish).favorite else 'Add to Favorites',
        'ghost': 'Race this run or practice a level.',
        'compare': 'Watch both needs two ranked replays.',
        'export': 'Share the run without your bookmarks.',
        'remove': 'Delete this local replay.' if library.private else 'Remove the copy in this library.',
        'highlights': 'Watch key moments and your bookmarks.',
    }
    hint = 'Open the full replay.'
    if hall.focus == 'levels':
        hint = 'View times, deaths and restarts.'
    elif hall.focus == 'back':
        hint = 'Return to your library.'
    notice(view, 174, hints.get(hall.focus, hint))
    view.watch_buttons()
    if library.private:
        view.text('Local replay. Your scores are unchanged.', 256, 253, view.muted, width=404)
        view.button('remove', 'Delete')
        view.button('back', 'Back')
        return
    view.button('levels', 'Level times')
    if 'compare' in view.boxes:
        view.button('compare', 'Compare')
    view.button('export', 'Export')
    if finish.shared:
        view.button('remove', 'Remove')
    view.button('back', 'Back')


def draw_library(view):
    library = view.page.library
    if library.view == 'exports':
        library.videos.draw(view)
    elif library.view == 'current':
        current_run(view)
    elif library.view == 'list':
        listing(view)
    elif library.view == 'remove' and library.private:
        view.title('Delete unfinished replay?')
        view.text(library.name(library.selected), 256, 93, view.white, width=398)
        view.text(format_time(library.selected.ticks), 256, 122, view.gold, width=398)
        view.text('This also deletes its bookmarks.', 256, 161, view.white, width=404)
        view.text('Your saved games and scores are safe.', 256, 186, view.muted, width=404)
        view.button('cancel', 'Cancel')
        view.button('confirm', 'Delete')
    elif library.view == 'remove':
        finish = library.selected
        view.title('Remove imported replay?')
        view.text(library.name(finish), 256, 93, view.white, width=398)
        view.text(format_time(finish.ticks), 256, 122, view.gold, width=398)
        view.text('Only the library copy will be removed.', 256, 161, view.white, width=404)
        view.text('Your original file and notes are kept.', 256, 186, view.muted, width=404)
        if view.page.speed.clock.choice == finish.key:
            view.text('Your timer will switch to Clock only.', 256, 218, view.gold, width=404)
        view.button('cancel', 'Cancel')
        view.button('confirm', 'Remove')
    else:
        detail(view)
