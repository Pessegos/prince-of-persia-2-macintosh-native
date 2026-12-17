"""Hall of Fame at the game's 510 x 384 resolution, using the active menu theme."""

from functools import lru_cache

from PIL import Image, ImageDraw

from pop2 import menu_theme
from pop2.bitmap_labels import label_text
from pop2.campaign_timer import format_time
from pop2.game_ui import DevelopmentMenu, centered_panel
from pop2.menu_theme import c


PANEL = centered_panel(456, 320)
CLOSE = (346, 294, 464, 325)
CONTINUE = (190, 294, 322, 325)
FILTER = (48, 294, 246, 325)
TABS = ('Best times', 'History', 'Classic')
MONTHS = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
NAME = (59, 209, 453, 241)
KEY_NAME = (59, 66, 453, 98)
PREV, NEXT = (48, 294, 98, 325), (244, 294, 294, 325)


def tab_rect(index):
    x = 48 + index * 140
    return x, 66, x + 136, 94


def row_rect(index):
    y = 126 + index * 27
    return 48, y, 464, y + 25


def controls(page):
    """The visible controls and their hit boxes, in native coordinates."""
    if page.editing or page.confirming:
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
    elif page.levels:
        yield 'back', CLOSE
    elif page.detail:
        yield 'levels', (48, 294, 179, 325)
        if page.celebrating:
            yield 'browse', CONTINUE
            yield 'continue', (333, 294, 464, 325)
        else:
            yield 'back', CLOSE
    else:
        for index, key in enumerate(page.TABS):
            yield key, tab_rect(index)
        for index in range(len(page.visible)):
            yield index, row_rect(index)
        if page.tab == 'best':
            yield 'filter', FILTER
        if page.tab == 'history' and page.pages > 1:
            if page.page:
                yield 'prev', PREV
            if page.page + 1 < page.pages:
                yield 'next', NEXT
        yield 'close', CONTINUE if page.saved and page.victory is None else CLOSE


def hit(page, buttons, x, y):
    targets = enumerate(buttons) if page.confirming else controls(page)
    return next((key for key, rect in targets if DevelopmentMenu.contains(rect, x, y)), None)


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
    try:
        local = finish.victory.finished_at.astimezone()
    except (OSError, OverflowError, ValueError):
        # Windows localtime covers a smaller range than ISO dates.
        local = finish.victory.finished_at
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


def best_message(finish, comparison, *, uninterrupted=False):
    if not finish.ranked:
        status = 'Partial and assisted' if finish.partial and finish.campaign.assisted else category(finish)
        return status, 'Excluded from Best times'
    if comparison.previous_best is None:
        if uninterrupted and not comparison.first:
            return 'First uninterrupted victory', ''
        return 'First victory' if comparison.first else 'First ranked victory', ''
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

    def title(self, label):
        width = self.text(label, 256, 46, self.gold, width=378)
        for side in (-1, 1):
            start = 256 + side * (width // 2 + 19)
            edge = 256 + side * 197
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

    def arrow(self, x, y, direction, color):
        self.draw.polygon(((x - 3 * direction, y - 5), (x + 2 * direction, y),
                           (x - 3 * direction, y + 5)), fill=color)

    def render(self):
        page = self.page
        if page.editing or page.confirming:
            self.name_entry()
        elif page.levels:
            self.breakdown()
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
        self.title('Hall of Fame')
        for index, (key, label) in enumerate(zip(page.TABS, TABS)):
            left, top, right, bottom = self.boxes[key]
            current = key == page.tab
            self.draw.rectangle((left, top, right, bottom), fill=c('#303030' if current else '#222222'))
            if current or page.focus == key:
                self.draw.rectangle((left, bottom - 1, right, bottom), fill=self.gold)
            self.text(label, (left + right) // 2, 80, self.gold if current else self.white)
        classic = page.tab == 'classic'
        history = page.tab == 'history'
        if history:
            columns = [('Date', 56, 'left'), ('Name', 132, 'left'), ('Run', 330, 'right'),
                       ('Play time', 438, 'right')]
        elif classic:
            columns = [('Name', 88, 'left'), ('Minutes left', 440, 'right')]
        else:
            columns = [('Name', 88, 'left'), ('Play time', 339, 'right'), ('Min left', 438, 'right')]
        for title, x, align in columns:
            self.text(title, x, 111, self.muted, align)
        self.draw.line((48, 121, 464, 121), fill=c('#626262'))
        rows = page.entries if classic else page.visible
        if not rows:
            self.empty_table()
        for i, item in enumerate(rows):
            left, top, right, bottom = row_rect(i)
            y = top + 12
            chosen = not classic and page.focus == i
            if chosen or i % 2 == 0:
                self.draw.rectangle((left, top, right, bottom), fill=c('#303030' if chosen else '#1c1c1c'))
            if chosen:
                self.draw.rectangle((left, top, left + 2, bottom), fill=self.gold)
            if not history:
                self.text(i + 1, 66, y, self.gold if not i or chosen else self.muted)
            if classic:
                self.text(item.name, 88, y, self.white, 'left', 268)
                self.text(item.minutes, 440, y, self.gold, 'right', 68)
                continue
            if history:
                secondary = self.white if chosen else self.muted
                self.text(date_label(item, short=True), 56, y, secondary, 'left', 68)
                self.text(item.name, 132, y, self.white, 'left', 110, shorten=True)
                self.text(category(item), 330, y, secondary, 'right', 80)
            else:
                self.text(item.name, 88, y, self.white, 'left', 151, shorten=True)
                self.text(item.victory.minutes, 438, y, self.white, 'right')
            self.text(format_time(item.ticks), 438 if history else 339, y,
                      self.gold if chosen or not history and not i else self.white, 'right', 93)
            self.arrow(455, y, 1, self.gold if chosen else c('#8a8a8a'))
        self.board_footer()

    def empty_table(self):
        page = self.page
        if page.tab == 'classic':
            title = 'Classic unavailable' if page.classic_error else 'No names yet'
            hint = ''
        elif page.history_error:
            title, hint = 'History unavailable', 'Your file has been left untouched.'
        elif page.tab == 'best' and page.uninterrupted and page.best:
            title, hint = 'No uninterrupted times', 'Clear the filter to include loaded games.'
        elif page.tab == 'best' and page.history:
            title, hint = 'No ranked times yet', 'See History for partial and assisted runs.'
        else:
            title = 'No times yet'
            hint = 'Earlier scores are in Classic.' if page.entries else 'Finish the game to add your name.'
        self.text(title, 256, 179, self.gold)
        self.text(hint, 256, 207, self.muted, width=400)

    def board_footer(self):
        page = self.page
        if page.tab == 'best':
            self.button('filter', '    Uninterrupted')
            self.draw.rectangle((67, 303, 79, 315), outline=self.gold if page.uninterrupted else self.muted)
            if page.uninterrupted:
                self.draw.line(((69, 308), (73, 313), (78, 305)), fill=self.gold, width=2)
            hint = 'Complete games without assists'
            if page.uninterrupted:
                hint = 'Complete games without assists or loads'
        elif page.tab == 'history':
            hint = ''
            if page.history:
                hint = f'{len(page.history)} recorded ' + ('victory' if len(page.history) == 1 else 'victories')
            if page.pages > 1:
                for key, rect, direction in (('prev', PREV, -1), ('next', NEXT, 1)):
                    if key in self.boxes:
                        self.button(key, '')
                        self.arrow((rect[0] + rect[2]) // 2, 309, direction, self.gold)
                self.text(f'{page.page + 1} of {page.pages}', 171, 309, width=136)
        else:
            hint = 'Ranked by minutes remaining' if page.entries else ''
        self.text(hint, 256, 275, self.muted, width=402)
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

    def hero(self, run, minutes, date=None):
        self.text(format_time(run.total.ticks), 256, 82, self.gold, width=394, scale=2)
        left = f'{minutes} min left'
        if date:
            self.text(date, 239, 112, self.muted, 'right')
            self.diamond(256, 112, self.gold, 3)
            self.text(left, 273, 112, self.muted, 'left')
        else:
            self.text(left, 256, 112, self.muted)

    def summary(self):
        page, finish = self.page, self.page.detail
        run, comparison = finish.campaign, page.comparison
        self.title(finish.name)
        self.hero(run, finish.victory.minutes, date_label(finish))
        title, message = best_message(finish, comparison, uninterrupted=page.filtered)
        if comparison.rank:
            place = f'Filtered rank {comparison.rank}' if page.filtered else f'Rank {comparison.rank}'
            mode = 'Resumed' if run.loads else 'Uninterrupted'
            self.text(place, 239, 144, self.white, 'right', 182)
            self.diamond(256, 144, self.gold, 3)
            self.text(mode, 273, 144, self.white, 'left')
        else:
            self.text('First victory' if comparison.first else 'Unranked', 256, 144, self.white)
        self.text(title, 256, 172 if message else 180, self.gold, width=404)
        self.text(message, 256, 195, self.white, width=404)
        self.statistics(run, 238)
        if page.celebrating and page.classic_error:
            self.text('Saved in History. Classic update failed.', 256, 278, c('#ff9b9b'), width=408)
        self.button('levels', 'Levels')
        if page.celebrating:
            self.button('browse', 'Hall of Fame')
            self.button('continue', 'Continue')
        else:
            self.button('back', 'Back')

    def breakdown(self):
        finish = self.page.detail
        self.title('Time by level')
        self.text(finish.name, 256, 73, self.white, width=400)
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
        self.text('D  Deaths     R  Restarts', 52, 309, self.muted, 'left')
        self.button('back', 'Back')

    def name_entry(self):
        page = self.page
        if page.keyboard:
            # A first-time controller player lands here directly after the ending.
            self.title('Victory    ' + format_time(page.victory.campaign.total.ticks)
                       if page.victory else 'Enter your name')
            for index, key in enumerate(page.letters):
                self.button(index, key)
            for key, label in zip(page.SPECIAL, ('ABC' if page.lowercase else 'abc', 'Space', 'Delete', 'Done')):
                self.button(key, label)
            self.text(page.error or 'Enter your name, then select Done', 256, 302,
                      c('#ff9b9b') if page.error else self.muted)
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
