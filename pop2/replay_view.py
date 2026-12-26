"""Replay library at the Hall's native resolution."""

from pop2.campaign_timer import format_time
from pop2.ghost_markers import ART, symbol
from pop2.hall_of_fame import ReplayRow
from pop2.hall_view import CLOSE, DETAILS, FILTER, NEXT, PREV, category, date_label, row_rect, tab_rect
from pop2.menu_theme import c
from pop2.replay_library import FavoriteRow


def library_controls(hall):
    library = hall.library
    if library.view == 'remove':
        yield 'cancel', (81, 255, 243, 286)
        yield 'confirm', (269, 255, 431, 286)
        return
    if library.view == 'list':
        for i, key in enumerate(library.TABS):
            yield key, tab_rect(i)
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
        if hall.can_compare:
            yield 'levels', (48, 239, 184, 268)
            yield 'compare', (193, 239, 329, 268)
            yield 'export', (338, 239, 464, 268)
        else:
            yield 'levels', (48, 239, 251, 268)
            yield 'export', (261, 239, 464, 268)
        if library.selected.shared:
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
    elif library.notes_error:
        view.text('Names and favorites unavailable.', 256, y, c('#ff9b9b'), width=408)
    else:
        view.text(hint, 256, y, view.muted, width=408)


def listing(view):
    hall = view.page
    library = hall.library
    favorites = library.tab == 'favorites'
    view.title('Replays')
    view.tabs(library.TABS, ('Mine', 'Imported', 'Favorites'), library.tab)
    for label, x, align in [('Name', 81, 'left'), ('Source' if favorites else 'Date', 253, 'left'),
                            ('Play time', 454, 'right')]:
        view.text(label, x, 111, view.muted, align)
    view.draw.line((48, 121, 464, 121), fill=c('#626262'))
    if not library.rows:
        title, hint = {
            'mine': ('No recordings yet', 'Save a victory to keep its replay.'),
            'imported': ('No imported replays', 'Choose Import to open a shared .p2r file.'),
            'favorites': ('No favorites yet', 'Star a replay to keep it here.'),
        }[library.tab]
        if library.tab == 'mine' and hall.history_error:
            title, hint = 'History unavailable', 'Your file has been left untouched.'
        elif library.tab == 'mine' and hall.history:
            title, hint = 'No recordings found', 'Your results are still in History.'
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
        source = 'Guest' if finish.shared else 'Mine'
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
        elif library.note(finish).title:
            hint = 'Player    ' + finish.name
        else:
            hint = 'Open a replay to watch, rename or share it.'
    elif hall.focus == 'import':
        hint = 'Imported runs stay out of your scores.'
    else:
        hint = 'Left and right change tabs.'
    notice(view, 275, hint)
    view.button('import', 'Import')
    view.button('back', 'Back')


def detail(view):
    hall = view.page
    library = hall.library
    finish = library.selected
    view.title('Imported' if finish.shared else 'My replay', radius=88)
    view.button('rename', 'Rename')
    view.button('favorite', '')
    active = hall.focus == 'favorite'
    star(view, 368, 46, library.note(finish).favorite, active)
    view.text('Favorite', 418, 46, view.gold if active else view.white, width=79)
    renamed = bool(library.note(finish).title)
    view.text(library.name(finish), 256, 75 if renamed else 80, view.white, width=402)
    if renamed:
        view.text('Player    ' + finish.name, 256, 94, view.muted, width=402)
    view.text(format_time(finish.ticks), 256, 121 if renamed else 111, view.gold, width=398, scale=2)
    y = 148 if renamed else 138
    view.text(date_label(finish), 240, y, view.muted, 'right')
    view.diamond(256, y, view.gold, 3)
    view.text(category(finish), 272, y, view.muted, 'left')
    hints = {
        'rename': 'Only you see this name.',
        'favorite': 'Remove from Favorites' if library.note(finish).favorite else 'Add to Favorites',
        'ghost': 'Race this run or practice a level.',
        'compare': 'Watch both needs two ranked replays.',
        'export': 'Share the run without your bookmarks.',
        'remove': 'Remove the copy in this library.',
        'highlights': 'Watch key moments and your bookmarks.',
    }
    hint = 'Open the full replay.'
    if hall.focus == 'levels':
        hint = 'View times, deaths and restarts.'
    elif hall.focus == 'back':
        hint = 'Return to your library.'
    notice(view, 174, hints.get(hall.focus, hint))
    view.watch_buttons()
    view.button('levels', 'Level times')
    if 'compare' in view.boxes:
        view.button('compare', 'Compare')
    view.button('export', 'Export')
    if finish.shared:
        view.button('remove', 'Remove')
    view.button('back', 'Back')


def draw_library(view):
    library = view.page.library
    if library.view == 'list':
        listing(view)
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
