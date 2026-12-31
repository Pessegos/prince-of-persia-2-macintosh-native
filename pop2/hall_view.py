"""Hall of Fame at the game's 510 x 384 resolution, using the active menu theme."""

from functools import lru_cache

from PIL import Image, ImageDraw

from pop2 import menu_theme
from pop2.bitmap_labels import label_text
from pop2.campaign_timer import format_time
from pop2.game_ui import DevelopmentMenu, centered_panel
from pop2.hall_of_fame import ReplayRow
from pop2.menu_theme import c


PANEL = centered_panel(456, 320)
CLOSE = (346, 294, 464, 325)
CONTINUE = (190, 294, 322, 325)
FILTER = (48, 294, 179, 325)
DETAILS = (189, 294, 335, 325)
TABS = ('Best times', 'History', 'Classic')
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
NAME = (59, 209, 453, 241)
KEY_NAME = (59, 66, 453, 98)
PREV, NEXT = (48, 294, 79, 325), (148, 294, 179, 325)


def tab_rect(index):
    x = 48 + index * 140
    return x, 66, x + 136, 94


def row_rect(index):
    y = 126 + index * 27
    return 48, y, 464, y + 25


def replay_rect(index, history):
    """Keep the hit area wider than the glyph and clear of both text columns."""
    _, top, _, bottom = row_rect(index)
    left = 238 if history else 231
    return left, top + 1, left + 18, bottom - 1


def controls(page):
    """The visible controls and their hit boxes, in native coordinates."""
    if page.stats:
        from pop2.statistics_view import statistics_controls

        yield from statistics_controls(page.stats)
    elif page.speed.view:
        from pop2.speedrun_view import speed_controls

        yield from speed_controls(page.speed)
    elif page.editing or page.confirming:
        if page.keyboard:
            yield 'name', KEY_NAME
            for index in range(len(page.LETTERS)):
                row, col = divmod(index, 12)
                x, y = 48 + col * 35, 115 + row * 37
                yield index, (x, y, x + 31, y + 32)
            for i, key in enumerate(page.SPECIAL):
                x = 48 + i * 105
                yield key, (x, 229, x + 101, 261)
        else:
            yield 'name', NAME
            yield 'letters', (48, 294, 179, 325)
            yield 'skip', CONTINUE
            yield 'save', (333, 294, 464, 325)
    elif page.library.view and page.library.view != 'levels':
        from pop2.replay_view import library_controls

        yield from library_controls(page)
    elif page.levels or page.library.view == 'levels':
        if page.can_compare:
            yield 'compare', (244, 294, 337, 325)
        yield 'back', CLOSE
    elif page.detail:
        if page.has_recording:
            yield 'export', (365, 33, 464, 59)
            yield 'replay', (48, 256, 184, 285)
            yield 'highlights', (193, 256, 381, 285)
            yield 'ghost', (390, 256, 464, 285)
        yield 'levels', (48, 294, 179, 325)
        if page.celebrating:
            yield 'browse', CONTINUE
            yield 'continue', (333, 294, 464, 325)
        else:
            if page.detail.ranked:
                yield 'race', CONTINUE
            yield 'back', CLOSE
    else:
        yield 'replays', (178, 33, 260, 59)
        yield 'statistics', (265, 33, 361, 59)
        yield 'speedrun', (366, 33, 464, 59)
        for index, key in enumerate(page.TABS):
            yield key, tab_rect(index)
        for index, finish in enumerate(page.visible):
            # Hit the smaller play target before its enclosing details row.
            if finish.victory.id in page.speed.ghost.ids:
                yield ReplayRow(index), replay_rect(index, page.tab == 'history')
            yield index, row_rect(index)
        if page.focused_row is not None:
            yield 'details', DETAILS
        if page.tab == 'best':
            yield 'filter', FILTER
        if page.tab == 'history' and page.pages > 1:
            if page.page:
                yield 'prev', PREV
            if page.page + 1 < page.pages:
                yield 'next', NEXT
        yield 'close', CONTINUE if page.saved and page.victory is None and page.tab == 'classic' else CLOSE


def hit(page, buttons, x, y):
    if page.speed.view == 'watch' and 347 <= y < 357:
        if page.speed.ghost.viewer.pin_at(x):
            return 'marker'
    targets = enumerate(buttons) if page.confirming else controls(page)
    target = next((key for key, rect in targets if DevelopmentMenu.contains(rect, x, y)), None)
    if target == 'spot' and page.stats and page.stats.panel.nearby(x, y) is None:
        return None
    if target == 'chart' and page.stats and not page.stats.panel.hit(x, y):
        return None
    # The hint is another way to open the highlighted row. Moving there
    # must keep that row selected and its statistics visible.
    return page.focused_row if target == 'details' else target


def name_line(page, font, color):
    """Keep the text and pointer in the same horizontally scrolled field."""
    left, _, right, _ = KEY_NAME if page.keyboard else NAME
    width = right - left - 18
    glyphs = label_text(font, page.draft, color)
    cursor = label_text(font, page.draft[:page.caret], color).width
    start = min(max(0, cursor - width + 2), max(0, glyphs.width - width))
    return glyphs, width, cursor, start


def caret_at(page, font, x):
    left = (KEY_NAME if page.keyboard else NAME)[0]
    color = '#eeeeee'
    offset = x - left - 9 + name_line(page, font, color)[3]
    return min(range(len(page.draft) + 1),
               key=lambda i: abs(label_text(font, page.draft[:i], color).width - offset))


def date_label(finish, *, short=False):
    from pop2.replay_library import recorded_at

    when = recorded_at(finish)
    try:
        local = when.astimezone()
    except (OSError, OverflowError, ValueError):
        # Windows localtime covers a smaller range than ISO dates.
        local = when
    date = f'{local.day} {MONTHS[local.month - 1]}'
    return date if short else f'{date} {local.year}'


@lru_cache(maxsize=32)
def row_name(font, name, color, width):
    """Keep the fitted names across focus changes, including Unicode glyphs."""
    whole = label_text(font, name, color)
    if whole.width <= width:
        return whole
    low, high = 0, len(name)
    while high - low > 1:
        middle = (low + high) // 2
        if label_text(font, name[:middle].rstrip() + '...', color).width <= width:
            low = middle
        else:
            high = middle
    return label_text(font, name[:low].rstrip() + '...', color)


def category(finish):
    if finish.campaign.assisted:
        return 'Assisted'
    if finish.partial:
        return 'Partial'
    return 'Resumed' if finish.campaign.loads else 'No loads'


def best_message(finish, comparison, *, uninterrupted=False, first='First victory'):
    if not finish.ranked:
        status = 'Partial and assisted' if finish.partial and finish.campaign.assisted else category(finish)
        return status, 'Excluded from Best times'
    if comparison.previous_best is None:
        if uninterrupted and not comparison.first:
            return 'First win with no loads', ''
        return first if comparison.first else 'First ranked victory', ''
    delta = finish.ticks - comparison.previous_best
    if delta < 0:
        return 'Personal best!', 'Improved by ' + format_time(-delta)
    if delta > 0:
        return 'Personal best   ' + format_time(comparison.previous_best), format_time(delta) + ' behind'
    return 'Personal best matched', ''


def draw_hall(menu, viewport, font):
    # The fresh game already owns the level palette under the victory page.
    # Keep the temple's red and gold until Continue, including its subpages.
    previous = menu_theme.current()
    if menu.hall_page.from_victory:
        menu_theme.use(menu_theme.TEMPLE)
    try:
        if menu.hall_page.stats:
            from pop2.statistics_view import StatisticsView

            return StatisticsView(menu, viewport, font).render()
        if menu.hall_page.speed.view == 'watch':
            speed = menu.hall_page.speed
            if speed.ghost.viewer.panel:
                from pop2.ghost_highlight_menu import draw_highlights

                return draw_highlights(menu, font)
            return speed.ghost.viewer.draw(font, speed.focus)
        if menu.hall_page.speed.view:
            from pop2.speedrun_view import SpeedrunView

            return SpeedrunView(menu, viewport, font).render()
        return HallView(menu, viewport, font).render()
    finally:
        menu_theme.use(previous)


class HallView:
    def __init__(self, menu, viewport, font):
        self.menu, self.page, self.font = menu, menu.hall_page, font
        self.image = menu_theme.ground(viewport, PANEL)
        self.draw = ImageDraw.Draw(self.image)
        self.gold, self.white, self.muted = c('#f4d873'), c('#eeeeee'), c('#b9b9b9')
        self.boxes = dict(controls(self.page))

    def text(self, value, x, y, color=None, align='center', width=None, *, scale=1, shorten=False):
        """Align the capital letters. A wide name is shown in full in its detail view."""
        value = str(value)
        if not value:
            return 0
        color = color or self.white
        glyphs = row_name(self.font, value, color, width) if shorten else label_text(self.font, value, color)
        if scale != 1 or width and glyphs.width > width:
            size = glyphs.width * scale
            glyphs = glyphs.resize((min(size, width or size), glyphs.height * scale),
                                   Image.Resampling.NEAREST)
        left = x if align == 'left' else x - glyphs.width if align == 'right' else x - glyphs.width // 2
        y -= (glyphs.height - self.font.height * scale) // 2 + 6 * scale
        self.image.alpha_composite(glyphs, (left, y))
        return glyphs.width

    def diamond(self, x, y, color, size=4):
        self.draw.polygon(((x - size, y), (x, y - size), (x + size, y), (x, y + size)), fill=color)
        self.draw.line(((x - size + 1, y - 1), (x, y - size), (x + 1, y - size + 1)), fill=self.white)

    def title(self, label, *, center=256, radius=197):
        width = self.text(label, center, 46, self.gold, width=radius * 2 - 16)
        for side in (-1, 1):
            start = center + side * (width // 2 + 19)
            edge = center + side * radius
            if side * (edge - start) > 10:
                self.draw.line((start, 46, edge, 46), fill=c('#626262'))
                self.diamond(start, 46, self.gold, 3)

    def button(self, key, label, rect=None):
        rect = self.boxes[key] if rect is None else rect
        left, top, right, bottom = rect
        chosen = self.page.focus == key
        self.draw.rectangle(rect, fill=c('#303030') if chosen else c('#222222'),
                            outline=self.gold if chosen else c('#626262'))
        self.text(label, (left + right) // 2, (top + bottom) // 2,
                  self.gold if chosen else self.white, width=right - left - 12)

    def ghost_title(self, label):
        if 'ghost' in self.boxes:
            self.title(label, center=194, radius=135)
            self.button('ghost', 'Ghost')
        else:
            self.title(label)

    def arrow_button(self, key, direction):
        self.button(key, '')
        left, top, right, bottom = self.boxes[key]
        x, y = (left + right) // 2, (top + bottom) // 2
        self.draw.polygon(((x - 3 * direction, y - 5), (x + 2 * direction, y),
                           (x - 3 * direction, y + 5)), fill=self.gold)

    def render(self):
        page = self.page
        if page.editing or page.confirming:
            self.name_entry()
        elif page.levels or page.library.view == 'levels':
            self.breakdown()
        elif page.library.view:
            from pop2.replay_view import draw_library

            draw_library(self)
        elif page.detail:
            self.summary()
        else:
            self.board()
        menu_theme.watermark(self.image, PANEL)
        if page.confirming:
            self.confirm()
        return self.image

    def board(self):
        page = self.page
        self.text('Hall of Fame', 48, 46, self.gold, 'left')
        self.diamond(167, 46, self.gold, 3)
        self.button('replays', 'Replays')
        self.button('statistics', 'Statistics')
        self.button('speedrun', 'Speedrun')
        self.tabs(page.TABS, TABS, page.tab)
        self.table()
        self.board_footer()

    def tabs(self, keys, labels, selected):
        for key, label in zip(keys, labels):
            left, top, right, bottom = self.boxes[key]
            current = key == selected
            self.draw.rectangle((left, top, right, bottom), fill=c('#303030' if current else '#222222'))
            if current or self.page.focus == key:
                self.draw.rectangle((left, bottom - 1, right, bottom), fill=self.gold)
            self.text(label, (left + right) // 2, 80, self.gold if current else self.white)

    def play_mark(self, play, y):
        left, _, right, _ = self.boxes[play]
        x = (left + right) // 2
        if self.page.focus == play:
            self.draw.rectangle((x - 8, y - 8, x + 8, y + 8), fill=c('#222222'), outline=self.gold)
        self.draw.polygon(((x - 3, y - 4), (x - 3, y + 4), (x + 3, y)), fill=self.gold)
        return left - 2

    def table(self):
        page = self.page
        classic = page.tab == 'classic'
        history = page.tab == 'history'
        if history:
            columns = [('Date', 56, 'left'), ('Name', 130, 'left'), ('Run', 344, 'right'),
                       ('Play time', 454, 'right')]
        elif classic:
            columns = [('Name', 88, 'left'), ('Minutes left', 454, 'right')]
        else:
            columns = [('Name', 88, 'left'), ('Play time', 356, 'right'), ('Min left', 454, 'right')]
        for title, x, align in columns:
            self.text(title, x, 111, self.muted, align)
        self.draw.line((48, 121, 464, 121), fill=c('#626262'))
        rows = page.entries if classic else page.visible
        if not rows:
            self.empty_table()
        for i, item in enumerate(rows):
            left, top, right, bottom = row_rect(i)
            y = top + 12
            chosen = not classic and page.focused_row == i
            if chosen or i % 2 == 0:
                self.draw.rectangle((left, top, right, bottom), fill=c('#303030' if chosen else '#1c1c1c'))
            if chosen:
                self.draw.rectangle((left, top, left + 2, bottom), fill=self.gold)
            if not history:
                self.text(i + 1, 66, y, self.gold if not i or chosen else self.muted)
            if classic:
                self.text(item.name, 88, y, self.white, 'left', 268)
                self.text(item.minutes, 454, y, self.gold, 'right', 68)
                continue
            play = ReplayRow(i)
            name_x, name_end = (130, 254) if history else (88, 244)
            if play in self.boxes:
                name_end = self.play_mark(play, y)
            self.text(item.name, name_x, y, self.white, 'left', name_end - name_x, shorten=True)
            if history:
                secondary = self.white if chosen else self.muted
                self.text(date_label(item, short=True), 56, y, secondary, 'left', 68)
                self.text(category(item), 344, y, secondary, 'right', 80)
            else:
                self.text(item.victory.minutes, 454, y, self.white, 'right')
            self.text(format_time(item.ticks), 454 if history else 356, y,
                      self.gold if chosen or not history and not i else self.white, 'right', 101)

    def empty_table(self):
        page = self.page
        if page.tab == 'classic':
            title = 'Classic unavailable' if page.classic_error else 'No names yet'
            hint = 'Your file has been left untouched.' if page.classic_error else 'More time left means a higher rank.'
        elif page.history_error:
            title, hint = 'History unavailable', 'Your file has been left untouched.'
        elif page.tab == 'best' and page.uninterrupted and page.best:
            title, hint = 'No matching times', 'Clear the filter to see resumed runs.'
        elif page.tab == 'best' and page.history:
            title, hint = 'No ranked times yet', 'See History for partial and assisted runs.'
        else:
            title = 'No times yet'
            hint = 'Earlier scores are in Classic.' if page.entries else 'Finish the game to add your name.'
        self.text(title, 256, 179, self.gold)
        self.text(hint, 256, 207, self.muted, width=400)

    def row_info(self, finish, *, details=True):
        run = finish.campaign
        deaths = run.total.deaths
        self.text(date_label(finish), 126, 275, self.muted, width=138)
        self.diamond(205, 275, self.gold, 3)
        self.text('1 death' if deaths == 1 else f'{deaths} deaths', 273, 275, self.muted, width=115)
        self.diamond(341, 275, self.gold, 3)
        self.text('1 load' if run.loads == 1 else f'{run.loads} loads', 403, 275, self.muted, width=104)

        if not details:
            return
        key = self.page.details_key
        centre = (DETAILS[0] + DETAILS[2]) // 2
        if self.page.replay_error == finish.victory.id:
            self.text('No replay', centre, 309, c('#ff9b9b'))
            return
        if isinstance(self.page.focus, ReplayRow):
            self.text('Watch replay', centre, 309, self.gold)
            return
        if key is None:
            self.text('Click for details', centre, 309, self.muted)
            return
        width = label_text(self.font, key, self.gold).width + 12
        left = centre - (width + 9 + label_text(self.font, 'Details', self.muted).width) // 2
        self.draw.rectangle((left, 299, left + width, 319), fill=c('#222222'), outline=c('#626262'))
        self.text(key, left + width // 2, 309, self.gold)
        self.text('Details', left + width + 9, 309, self.muted, 'left')

    def board_footer(self):
        page = self.page
        if page.tab == 'best':
            self.button('filter', '')
            self.text('No loads', 125, 309, self.gold if page.focus == 'filter' else self.white)
            self.draw.rectangle((66, 303, 78, 315), outline=self.gold if page.uninterrupted else self.muted)
            if page.uninterrupted:
                self.draw.line(((68, 308), (72, 313), (77, 305)), fill=self.gold, width=2)
            hint = 'Complete games without assists'
            if page.focus == 'filter':
                hint = 'No saves loaded. Deaths and restarts allowed.'
            elif page.uninterrupted:
                hint = 'Complete games without assists or loads'
            elif not page.history and not page.history_error:
                hint = 'Practise any level in Speedrun.'
        elif page.tab == 'history':
            hint = '' if page.history_error else 'Partial and assisted runs count here.'
            if page.history:
                hint = f'{len(page.history)} recorded ' + ('victory' if len(page.history) == 1 else 'victories')
            if page.pages > 1:
                for key, direction in (('prev', -1), ('next', 1)):
                    if key in self.boxes:
                        self.arrow_button(key, direction)
                self.text(f'{page.page + 1}/{page.pages}', 113, 309, width=60)
        else:
            hint = 'Ranked by minutes remaining' if page.entries else ''
        if page.focused_row is not None:
            self.row_info(page.visible[page.focused_row])
        else:
            if page.focus != page.tab:
                hint = {
                    'best': 'Your five fastest full runs without assists.',
                    'history': 'Every saved victory, newest first.',
                    'classic': 'Ranked by minutes remaining.',
                    'replays': ('Watch or save your current run.' if page.library.current else
                                'Watch, compare or share replays.' if page.speed.ghost.ids else
                                'Watch your saved runs in Unfinished.' if page.library.saved else
                                'Import a replay to watch or race.'),
                    'statistics': 'Explore death maps and win trends.',
                    'speedrun': 'Timer, splits, ghosts and practice.',
                }.get(page.focus, hint)
            self.text(hint, 256, 275, self.muted, width=406)
        self.button('close', 'Continue' if page.saved else 'Back' if self.menu.return_to_menu else 'Close')

    def statistics(self, run, y):
        stats = run.total
        self.draw.rectangle((48, y - 25, 464, y + 25), fill=c('#1c1c1c'))
        for x in (186, 326):
            self.draw.line((x, y - 15, x, y + 15), fill=c('#626262'))
        for (label, value), x in zip((('Deaths', stats.deaths), ('Restarts', stats.restarts),
                                       ('Loads', run.loads)), (116, 256, 396)):
            self.text(label, x, y - 11, self.muted)
            self.text(value, x, y + 11, self.gold, width=118)

    def hero(self, run, minutes, date=None, *, compact=False):
        self.text(format_time(run.total.ticks), 256, 76 if compact else 82, self.gold, width=394, scale=2)
        left = f'{minutes} min left'
        if date:
            y = 101 if compact else 112
            self.text(date, 239, y, self.muted, 'right')
            self.diamond(256, y, self.gold, 3)
            self.text(left, 273, y, self.muted, 'left')
        else:
            self.text(left, 256, 112, self.muted)

    def summary(self):
        page, finish = self.page, self.page.detail
        run, comparison = finish.campaign, page.comparison
        recording = page.has_recording
        if recording:
            self.title(finish.name, center=202, radius=144)
            self.button('export', 'Export')
            self.watch_buttons()
        else:
            self.title(finish.name)
        self.hero(run, finish.victory.minutes, date_label(finish), compact=recording)
        # Personal comparisons restart with each name, including unranked runs.
        first = ('First win under this name' if page.history and page.history[0].key != finish.key
                 else 'First victory')
        title, message = best_message(finish, comparison, uninterrupted=page.filtered, first=first)
        y = 123 if recording else 144
        if comparison.rank:
            place = f'No-load rank {comparison.rank}' if page.filtered else f'Overall rank {comparison.rank}'
            self.text(place, 239, y, self.white, 'right', 182)
            self.diamond(256, y, self.gold, 3)
            self.text(category(finish), 273, y, self.white, 'left')
        else:
            self.text(first if comparison.first else 'Unranked', 256, y, self.white)
        y = 145 if recording else 172
        self.text(title, 256, y if message else y + 8, self.gold, width=404)
        self.text(message, 256, 165 if recording else 195, self.white, width=404)
        self.statistics(run, 202 if recording else 238)
        y = 241 if recording else 278
        if page.library.notice:
            self.text(page.library.notice, 256, y, c('#ff9b9b') if page.library.failed else self.gold, width=408)
        elif page.replay_error == finish.victory.id:
            self.text('Replay unavailable. Time saved.', 256, y, c('#ff9b9b'))
        elif page.celebrating and page.speed.ghost.save_error:
            label = 'Saved in History. Classic and replay failed.' if page.classic_error else 'Time saved. Replay unavailable.'
            self.text(label, 256, y, c('#ff9b9b'), width=408)
        elif page.celebrating and page.classic_error:
            self.text('Saved in History. Classic update failed.', 256, y, c('#ff9b9b'), width=408)
        elif page.celebrating and page.speed.finish_target and not finish.partial:
            gap = finish.ticks - page.speed.finish_target.ticks
            label = 'Tied with target'
            if gap:
                label = format_time(abs(gap)) + (' ahead of target' if gap < 0 else ' behind target')
            self.text(label, 256, y, self.gold, width=408)
        else:
            self.text(self.result_hint(), 256, y, self.muted, width=408)
        self.button('levels', 'Level times')
        if page.celebrating:
            self.button('browse', 'Hall of Fame')
            self.button('continue', 'Continue')
        else:
            if finish.ranked:
                self.button('race', 'Set target')
            self.button('back', 'Back')

    def result_hint(self):
        page = self.page
        if page.focus == 'back' and page.statistics:
            return 'Return to this win on the graph.'
        if page.focus in ('levels', 'back', 'continue') and page.can_compare:
            return 'Open Level times to compare runs.'
        if page.focus == 'ghost' and not page.detail.ranked:
            return 'Watch this run or set up practice.'
        return {
            'levels': 'See times, deaths and restarts by level.',
            'race': 'Use this target and turn on the timer.',
            'replay': 'Watch the full run from the start.',
            'highlights': 'Watch key moments and your bookmarks.',
            'ghost': 'Race this replay or adjust the ghost.',
            'export': 'Share the run without your bookmarks.',
            'browse': 'See the rankings and your other runs.',
        }.get(page.focus, '')

    def watch_buttons(self):
        from pop2.ghost_markers import symbol

        self.button('replay', 'Watch replay')
        self.button('highlights', '')
        l, top, r, bottom = self.boxes['highlights']
        y = (top + bottom) // 2
        self.image.alpha_composite(symbol('star'), (l + 7, y - 6))
        self.text('Watch highlights', (l + r) // 2 + 9, y,
                  self.gold if self.page.focus == 'highlights' else self.white, width=r - l - 33)
        if 'ghost' in self.boxes:
            self.button('ghost', 'Ghost')

    def breakdown(self):
        finish = self.page.library.selected or self.page.detail
        self.title('Level times')
        label = self.page.library.name(finish) if self.page.library.view else finish.name
        self.text(label, 256, 73, self.white, width=400)
        self.draw.line((256, 92, 256, 277), fill=c('#626262'))
        for side in range(2):
            x = 48 + side * 216
            for label, point in [('Lvl', 20), ('Time', 88), ('D', 151), ('R', 184)]:
                self.text(label, x + point, 99, self.gold)
            self.draw.line((x, 111, x + 200, 111), fill=c('#626262'))
            for row in range(7):
                level, y = 1 + row + 7 * side, 125 + 23 * row
                stats = finish.campaign.levels.get(level)
                if not row % 2:
                    self.draw.rectangle((x, y - 10, x + 200, y + 10), fill=c('#1c1c1c'))
                self.text(level, x + 20, y, self.muted)
                self.text(format_time(stats.ticks) if stats else '-', x + 128, y, self.white, 'right', 91)
                for point, value in ((151, stats.deaths if stats else None),
                                     (184, stats.restarts if stats else None)):
                    self.text('-' if value is None else value, x + point, y,
                              self.gold if value else self.muted, width=31)
        if self.page.can_compare:
            self.button('compare', 'Compare')
            self.text('D Deaths  R Restarts', 48, 309, self.muted, 'left', 189)
        else:
            self.text('D  Deaths     R  Restarts', 52, 309, self.muted, 'left')
        self.button('back', 'Back')

    def name_entry(self):
        page = self.page
        rename = page.library.view == 'rename'
        if page.keyboard:
            # A first-time controller player lands here directly after the ending.
            self.title('Replay name' if rename else 'Victory    ' + format_time(page.victory.campaign.total.ticks)
                       if page.victory else 'Enter your name')
            for index, key in enumerate(page.letters):
                self.button(index, key)
            for key, label in zip(page.SPECIAL, ('ABC' if page.lowercase else 'abc', 'Space', 'Delete', 'Done')):
                self.button(key, label)
            self.text(page.error or ('Choose a name, then select Done' if rename else 'Enter your name, then select Done'), 256, 302,
                      c('#ff9b9b') if page.error else self.muted)
        elif rename:
            finish = page.library.selected
            self.title('Rename replay')
            if page.library.private:
                self.text(format_time(finish.ticks), 256, 85, self.gold, width=396, scale=2)
                self.text(date_label(finish), 256, 116, self.muted)
                self.text(finish.name, 256, 143, self.white, width=396)
            else:
                self.hero(finish.campaign, finish.victory.minutes, date_label(finish))
                self.text('Player    ' + finish.name, 256, 143, self.white, width=396)
            self.text('Local name', 256, 195, self.muted)
            blank = 'Leave blank for the level name.' if page.library.private else 'Leave blank to use the player name.'
            self.text(page.error or blank, 256, 266,
                      c('#ff9b9b') if page.error else self.muted, width=402)
            self.button('letters', 'Letters')
            self.button('skip', 'Cancel')
            self.button('save', 'Save')
        else:
            self.title('Victory')
            if page.victory:
                self.hero(page.victory.campaign, page.victory.minutes)
                self.statistics(page.victory.campaign, 155)
            else:
                self.text(f'{page.entries[page.position].minutes} min left', 256, 122, self.gold)
            self.text('Your name', 256, 195, self.muted)
            hint = 'Type to replace the selected name' if page.selected_name else 'Type your name, then press Enter'
            if page.history_error:
                hint = 'History unavailable. File unchanged.'
            self.text(page.error or hint, 256, 266,
                      c('#ff9b9b') if page.error or page.history_error else self.muted, width=402)
            self.button('letters', 'Letters')
            self.button('skip', 'Skip')
            self.button('save', 'Save')
        left, top, right, bottom = self.boxes['name']
        self.draw.rectangle((left, top, right, bottom), fill=c('#121212'),
                            outline=self.gold if page.focus == 'name' else c('#626262'))
        glyphs, width, cursor, start = name_line(page, self.font, self.white)
        if page.selected_name:
            self.draw.rectangle((left + 7, top + 5, left + 10 + min(width, glyphs.width), bottom - 5),
                                fill=c('#385462'))
        if glyphs.width:
            line = glyphs.crop((start, 0, min(start + width, glyphs.width), glyphs.height))
            self.image.alpha_composite(line, (left + 9, top + 10 - (glyphs.height - self.font.height) // 2))
        if page.editing and not page.selected_name:
            x = left + 9 + cursor - start
            self.draw.line((x, top + 7, x, bottom - 6), fill=self.gold)

    def confirm(self):
        self.image.alpha_composite(Image.new('RGBA', self.image.size, (0, 0, 0, 148)))
        menu_theme.panel(self.image, self.menu.DIALOG)
        top = self.menu.DIALOG[1]
        self.text('Hall of Fame', 256, top + 27, self.gold)
        self.text(f'Put "{self.page.draft.strip()}"', 256, top + 63, width=308)
        self.text('in the Hall of Fame?', 256, top + 86)
        for i, (rect, label) in enumerate(zip(self.menu.BUTTONS, ('No', 'Yes'))):
            self.button(i, label, rect)
