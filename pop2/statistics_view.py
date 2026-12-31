"""The four Statistics tabs and their detail pages in the Hall's native panel."""

from datetime import datetime

from pop2 import menu_theme
from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.hall_player_view import draw_players, player_button
from pop2.hall_view import HallView, PANEL, MONTHS, date_label
from pop2.menu_theme import c
from pop2.terrain import ROOM_WIDTH


MODES = {'campaign': 'Campaign', 'assisted': 'Assisted', 'partial': 'Partial',
         'partial_assisted': 'Partial (help)', 'practice': 'Practice'}
SCOPE = {
    'campaign': 'Normal play until an assist is used.',
    'assisted': 'Play after a map jump or other assist.',
    'partial': 'Late starts and saves without a timer.',
    'partial_assisted': 'Partial games after using an assist.',
    'practice': 'Trials only. The campaign stays paused.',
}
SORTS = {'level': 'By level', 'ticks': 'By time', 'deaths': 'By deaths'}
MODE = (48, 294, 201, 325)
MIDDLE = (210, 294, 367, 325)
BACK = (376, 294, 464, 325)
OPPONENTS = (
    ('Guards', ('guard',)), ('Bird guards', ('bird_guard',)), ('Skeletons', ('skeleton',)),
    ('Flying heads', ('head_7', 'head_8')), ('Serpents', ('serpent',)),
    ('Flaming swords', ('flame_sword',)), ("Jaffar's doubles", ('jaffar_copy',)),
    ("Jaffar's figures", ('jaffar_figure',)), ('Jaffar', ('jaffar',)),
)
POTIONS = ('Health', 'Extra life', 'Slow fall', 'Upside down', 'Poison', 'Jinnee')


def statistics_controls(page):
    if page.detail == 'deaths':
        from pop2.death_view import death_controls

        yield from death_controls(page)
        return
    if page.detail in ('recorded', 'progress'):
        from pop2.progress_view import progress_controls

        yield from progress_controls(page)
        return
    if not page.detail:
        for i, key in enumerate(page.TABS):
            x = 48 + 105 * i
            yield key, (x, 66, x + 101, 94)
    for i, key in enumerate(page.controls):
        if isinstance(key, int):
            column, row = divmod(i, 7)
            x, y = 48 + column * 214, 131 + row * 21
            yield key, (x, y - 10, x + 202, y + 10)
        elif key in ('opponents', 'potions'):
            x = 48 if key == 'opponents' else 261
            yield key, (x, 104, x + 203, 150)
        elif key in ('previous', 'next'):
            x = 48 if key == 'previous' else 433
            yield key, (x, 33, x + 31, 59)
        elif key == 'deaths':
            yield key, (327, 67, 464, 113) if page.level else (187, 104, 325, 150)
        elif key == 'career_wins':
            yield key, (327, 104, 464, 150)
        elif key == 'mode':
            yield key, MODE
        else:
            yield key, BACK if key == 'back' else MIDDLE


def date_text(stamp):
    if stamp is None:
        return '-'
    try:
        day = datetime.fromtimestamp(stamp)
    except (OSError, OverflowError, ValueError):
        return '-'
    return f'{day.day} {MONTHS[day.month - 1]} {day.year}'


def played(ticks):
    """Whole seconds of active play. Finish times still show hundredths."""
    if 0 < ticks < TICKS_PER_SECOND:
        return '< 1 sec'
    minutes, seconds = divmod(ticks // TICKS_PER_SECOND, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}:{minutes:02}:{seconds:02}'


def mean_time(ticks, count):
    if ticks is None or not count:
        return '-'
    # Keep fractional ticks until truncating to the Hall's hundredths.
    minutes, rest = divmod(ticks * 100 // (TICKS_PER_SECOND * count), 6000)
    return f'{minutes}:{rest // 100:02}.{rest % 100:02}'


def timed(counter, key):
    return format_time(counter[key]) if key in counter else '-'


def plural(n, label):
    return f'{n:,} {label}' + ('' if n == 1 else 's')


class StatisticsView(HallView):
    def render(self):
        self.hall = self.page
        self.page = page = self.hall.stats
        self.data = page.counts
        if not page.detail:
            self.title('Statistics')
            self.tabs(page.TABS, ('Career', 'Levels', 'Activity', 'Wins'), page.tab)
        if page.detail == 'deaths':
            from pop2.death_view import draw_deaths

            draw_deaths(self, page.panel)
        elif page.detail in ('recorded', 'progress'):
            from pop2.progress_view import draw_progress

            if page.panel.choosing:
                draw_players(self, page.panel.picker, page.uninterrupted)
                self.button('back', 'Back')
            elif page.detail == 'recorded':
                self.recorded()
            else:
                draw_progress(self, page.panel)
        elif page.pending is not None:
            self.message('Reading statistics...')
        elif page.detail == 'guide':
            self.guide()
        elif not page.profile.modes:
            if page.profile.error:
                self.message(page.profile.error, 'Your file has been left untouched.')
            elif page.tab == 'wins':
                self.no_wins()
            else:
                self.message('No play tracked yet', 'Start a game or practise a level.')
                if page.wins:
                    self.hint('Earlier Hall times are in Wins.')
                else:
                    self.hint('Find level practice in Speedrun.')
        elif page.detail == 'level':
            self.level()
        elif page.detail == 'attempts':
            self.attempts()
        elif page.detail in ('opponents', 'potions'):
            self.breakdown_by_kind()
        elif page.tab == 'career':
            self.career()
        elif page.tab == 'activity' or page.detail == 'level_activity':
            self.activity()
        elif page.tab == 'levels':
            self.levels()
        elif page.tab == 'wins':
            self.wins()
        if page.detail == 'deaths':
            self.button('back', 'Back')
        elif page.detail not in ('recorded', 'progress') or not page.panel.choosing:
            self.footer()
        menu_theme.watermark(self.image, PANEL)
        return self.image

    def message(self, title, caption=''):
        self.text(title, 256, 175, self.gold, width=408)
        self.text(caption, 256, 204, self.muted, width=408)

    def hint(self, value):
        if self.page.profile.unsaved and self.page.detail not in ('recorded', 'progress'):
            self.text('Some activity is not yet saved.', 256, 276, c('#ff9b9b'))
            return
        focus = self.page.focus
        if focus == 'mode':
            value = SCOPE[self.page.mode]
        elif focus == 'guide':
            value = 'See how attempts and streaks work.'
        elif focus == 'sort':
            value = 'Sort by level, play time or deaths.'
        elif focus == 'progress':
            value = 'Compare your completed runs over time.'
        elif focus == 'no_loads' and self.page.detail == 'recorded':
            value = ('Clear to include resumed runs.' if self.page.uninterrupted else
                     'Hide runs that loaded a save.')
        self.text(value, 256, 276, self.muted, width=412)

    def cycle_button(self, key, label):
        self.button(key, '')
        x, _, right, _ = self.boxes[key]
        ink = self.gold if self.page.focus == key else self.white
        self.text(label, (x + right) // 2, 309, ink, width=right - x - 30)
        for mid, step in ((x + 9, -1), (right - 9, 1)):
            self.draw.polygon(((mid - 2 * step, 305), (mid + 2 * step, 309),
                               (mid - 2 * step, 313)), fill=ink)

    def footer(self):
        page = self.page
        if 'player' in self.boxes:
            player_button(self, page.panel.picker)
        if 'mode' in self.boxes:
            self.cycle_button('mode', MODES[page.mode])
        elif 'no_loads' in self.boxes:
            self.button('no_loads', '')
            ink = self.gold if page.focus == 'no_loads' else self.white
            left, _, right, _ = self.boxes['no_loads']
            x, label = (left + 6, (left + right) // 2 + 9) if 'player' in self.boxes else (69, 136)
            self.text('No loads', label, 309, ink)
            self.draw.rectangle((x, 303, x + 12, 315), outline=ink)
            if page.uninterrupted:
                self.draw.line(((x + 2, 308), (x + 7, 313), (x + 12, 305)), fill=self.gold, width=2)
        elif page.profile.modes:
            self.diamond(57, 309, self.gold, 3)
            self.text(MODES[page.mode], 71, 309, self.muted, 'left', 131)
        if 'sort' in self.boxes:
            self.cycle_button('sort', SORTS[page.order])
        elif 'metric' in self.boxes:
            self.cycle_button('metric', 'Deaths' if page.panel.deaths else 'Finish time')
        elif 'progress' in self.boxes:
            self.button('progress', 'Progress')
        for key, label in (('guide', 'What counts'), ('retry', 'Try again'), ('attempts', 'Attempts'),
                           ('recorded', 'Ranked wins'), ('activity', 'Activity')):
            # Activity is also a tab. Only draw its level shortcut here.
            if self.boxes.get(key) == MIDDLE:
                self.button(key, label)
        self.button('back', 'Back')

    def highlights(self, items, top=104):
        self.draw.rectangle((48, top, 464, top + 46), fill=c('#1c1c1c'))
        for x in (186, 326):
            self.draw.line((x, top + 7, x, top + 39), fill=c('#626262'))
        for (label, value), x in zip(items, (116, 256, 396)):
            key = {'Deaths': 'deaths', 'Wins': 'career_wins'}.get(label)
            if key in self.boxes:
                self.button(key, '')
                right = self.boxes[key][2]
                self.draw.polygon(((right - 14, top + 18), (right - 9, top + 23),
                                   (right - 14, top + 28)), fill=self.gold)
            self.text(label, x, top + 12, self.muted, width=126)
            self.text(f'{value:,}' if isinstance(value, int) else value, x, top + 34, self.gold, width=127)

    def pair(self, label, value, y, *, left=48, right=464, shade=False):
        if shade:
            self.draw.rectangle((left, y - 11, right, y + 11), fill=c('#1c1c1c'))
        width = self.text(label, left + 9, y, self.muted, 'left')
        self.text(f'{value:,}' if isinstance(value, int) else value, right - 9, y, self.white,
                  'right', right - left - 27 - width)

    def columns(self, rows):
        for i, row in enumerate(rows):
            for left, (label, value) in zip((48, 261), row):
                self.pair(label, value, 168 + 25 * i, left=left, right=left + 203, shade=i % 2 == 1)

    def career(self):
        data = self.data
        trial = self.page.mode == 'practice'
        last = ('Trials', data['starts']) if trial else ('Wins', data['wins'])
        self.highlights((('Play time', played(data['ticks'])), ('Deaths', data['deaths']), last))
        self.columns((
            (('Revivals', data['revivals']) if trial else ('Game starts', data['starts']),
             ('Attempts', data['attempts'])),
            (('Restarts', data['restarts']), ('Clears', data['clears'])),
            (('Retries', data['retries']), ('Deathless', data['deathless_clears'])),
            (('Map jumps', data['warps']) if trial else ('Loads', data['loads']),
             ('Best streak', data['max_streak'])),
        ))
        if self.page.focus == 'deaths':
            self.hint('See death maps and causes by level.')
        elif self.page.focus == 'career_wins':
            self.hint('See your wins and finish times.')
        elif self.page.profile.since is not None:
            self.hint('Tracked since ' + date_text(self.page.profile.since))
        else:
            self.hint('Active play across saved games')

    def guide(self):
        self.title('What counts')
        mode = self.page.mode
        rows = ((MODES[mode], SCOPE[mode]),
                ('Play time', 'Loading keeps all time already played.'),
                ('Attempts', 'A new level, retry, restart, load or warp.'),
                ('Deaths', 'Count even if you quit before retrying.'),
                ('Best streak', 'Consecutive levels cleared without dying.'))
        for i, (label, hint) in enumerate(rows):
            self.text(label, 56, 75 + i * 44, self.gold, 'left')
            self.text(hint, 56, 95 + i * 44, self.white, 'left', 401)

    def levels(self):
        page = self.page
        self.draw.line((256, 104, 256, 265), fill=c('#626262'))
        for x in (48, 262):
            for stat, label, pos, align in (('level', 'Lvl', 5, 'left'), ('ticks', 'Played', 125, 'right'),
                                            ('deaths', 'Deaths', 197, 'right')):
                self.text(label, x + pos, 110, self.gold if page.order == stat else self.muted, align)
            self.draw.line((x, 120, x + 202, 120), fill=c('#626262'))
        for i, number in enumerate(page.levels):
            left, top, _, _ = self.boxes[number]
            row = page.profile.counts(page.mode, number)
            selected = page.focus == number
            if selected or (i % 7) % 2 == 0:
                self.draw.rectangle(self.boxes[number], fill=c('#303030' if selected else '#1c1c1c'))
            if selected:
                self.draw.rectangle((left, top, left + 2, top + 20), fill=self.gold)
            ink = self.gold if selected else self.white if row else self.muted
            self.text(number, left + 29, top + 10, self.gold if selected else self.muted, 'right')
            self.text(played(row['ticks']) if row else '-', left + 125, top + 10, ink, 'right', 90)
            self.text(f"{row['deaths']:,}" if row else '-', left + 197, top + 10, ink, 'right', 62)
        if isinstance(page.focus, int):
            row = page.profile.counts(page.mode, page.focus)
            self.hint(plural(row['attempts'], 'attempt') + '     ' + plural(row['clears'], 'clear'))
        else:
            self.hint('Select a level for details')

    def level(self):
        data = self.data
        self.title(f'Level {self.page.level}', radius=160)
        self.arrow_button('previous', -1)
        self.arrow_button('next', 1)
        self.highlights((('Play time', played(data['ticks'])), ('Attempts', data['attempts']),
                         ('Deaths', data['deaths'])), 67)
        if self.page.focus == 'deaths':
            if not data['deaths'] and not self.hall.speed.practicing:
                self.hint('Open the map to set up practice.')
            else:
                self.hint('Open the map to see where you died.')
        elif self.page.focus == 'activity':
            self.hint('See combat, potions and attempts.')
        elif data:
            self.hint('Includes retries and time before a load.')
        if not data:
            self.message('No attempts yet', 'Play this level to see your statistics.')
            return
        self.pair('Clears', data['clears'], 134)
        pct = data.deathless_percent
        self.pair('Deathless clears', '-' if pct is None else f"{data['deathless_clears']:,}   ({pct}%)",
                  159, shade=True)
        if not data['clears']:
            self.text('Clear this level to record a time.', 256, 221, self.muted)
            return
        self.pair('Fastest clear', timed(data, 'min_clear_ticks'), 192)
        self.pair('Average clear', mean_time(data.get('clear_ticks'), data['clears']), 217, shade=True)
        self.pair('Slowest clear', timed(data, 'max_clear_ticks'), 242)

    def activity(self):
        if self.page.level:
            self.title(f'Level {self.page.level}')
            self.text('Activity', 256, 80, self.gold)
        data = self.data
        for key, label, count in (('opponents', 'Enemies defeated', data.defeated),
                                  ('potions', 'Potions used', data.potions)):
            self.button(key, '')
            left, _, right, _ = self.boxes[key]
            x = (left + right) // 2
            self.text(label, x, 116, self.gold if self.page.focus == key else self.white)
            self.text(f'{count:,}', x, 138, self.gold, width=148)
            self.draw.polygon(((right - 16, 122), (right - 11, 127), (right - 16, 132)), fill=self.gold)
        distance = data['distance_mpx'] / (ROOM_WIDTH * 1000)
        self.columns((
            (('Jumps', data['jumps']), ('Strikes', data['strikes'])),
            (('Distance', '< 0.1' if 0 < distance < 0.1 else f'{distance:,.1f}'), ('Blocks', data['blocks'])),
            (('Life upgrades', data['life_upgrades']), ('Parries', data['parries'])),
            (('Revivals', data['revivals']), ('Spells', data['spells'])),
        ))
        self.hint({
            'opponents': 'See how many of each enemy you defeated.',
            'potions': 'See the potions you used by type.',
            'attempts': 'See retries, restarts and loads.',
        }.get(self.page.focus, 'Distance in screen widths (approx.)'))

    def attempts(self):
        data = self.data
        self.title(f'Level {self.page.level}' if self.page.level else 'Attempts')
        self.highlights((('Attempts', data['attempts']), ('Deaths', data['deaths']),
                         ('Clears', data['clears'])), 67)
        for i, (label, key) in enumerate((('Retries after death', 'retries'), ('Manual restarts', 'restarts'),
                                         ('Saves loaded', 'loads'), ('Map jumps', 'warps'),
                                         ('Temple revivals', 'revivals'))):
            self.pair(label, data[key], 133 + 27 * i, shade=i % 2 == 1)
        self.hint('Attempts start when play begins.')

    def breakdown_by_kind(self):
        data = self.data
        if self.page.detail == 'potions':
            self.title('Potions')
            items = [(name, data[f'potion_{i}']) for i, name in enumerate(POTIONS, 1)]
            self.hint(plural(data['life_upgrades'], 'life upgrade'))
        else:
            self.title('Opponents defeated')
            items = [(label, sum(data['defeated_' + key] for key in keys)) for label, keys in OPPONENTS]
            items.append(('Other', data.defeated - sum(n for _, n in items)))
            self.hint('An opponent can be defeated again.')
        if self.page.level:
            self.text(f'Level {self.page.level}', 256, 73, self.muted)
        items = [(label, n) for label, n in items if n]
        if not items:
            self.message('None yet')
            return
        step = min(27, 180 // len(items))
        for i, (label, n) in enumerate(items):
            self.pair(label, n, 174 - step * (len(items) - 1) // 2 + i * step, shade=i % 2 == 0)

    def no_wins(self):
        hint = 'See Ranked wins for earlier times.' if self.hall.best else 'Finish level 14 to earn a win.'
        self.message('No wins in this mode yet' if self.page.profile.modes else 'No wins yet', hint)

    def wins(self):
        data = self.data
        if self.page.mode == 'practice':
            self.message('Practice clears are in Levels', 'Only campaigns can earn a win.')
        elif not data['wins']:
            self.no_wins()
        else:
            self.draw.rectangle((48, 104, 464, 148), fill=c('#1c1c1c'))
            since = self.page.profile.since
            dated = since is not None
            self.text(MODES[self.page.mode] + ' wins', 61, 116 if dated else 126, self.gold, 'left')
            if dated:
                self.text('Tracked since ' + date_text(since), 61, 137, self.muted, 'left')
            self.text(f"{data['wins']:,}", 451, 126, self.gold, 'right', 141, scale=2)
            self.pair('First win', date_text(data.get('min_win_at')), 167)
            self.pair('Latest win', date_text(data.get('max_win_at')), 192, shade=True)
            self.pair('Fastest finish', timed(data, 'min_win_ticks'), 217)
            self.pair('Slowest finish', timed(data, 'max_win_ticks'), 242, shade=True)
            self.hint('Wins count even if you skip name entry.')

    def recorded(self):
        self.title('Ranked wins')
        wins = self.page.panel.wins
        player = self.page.panel.selected_player
        if self.hall.history_error:
            self.message('History unavailable', 'Your file has been left untouched.')
        elif not wins:
            if player:
                self.message('No wins without loads', 'Clear No loads or choose another player.')
            elif self.page.uninterrupted and self.hall.best:
                self.message('No matching times', 'Clear No loads to see resumed runs.')
            else:
                self.message('No ranked wins yet', 'Finish a full game without assists.')
                self.hint('Enter your name to save your time.')
        elif len(wins) == 1:
            win = wins[0]
            title = '1 matching win' if self.page.uninterrupted else 'First ranked win'
            self.text(title, 256, 91, self.gold)
            self.text(format_time(win.ticks), 256, 134, self.gold, scale=2, width=398)
            self.text(win.name, 256, 171, width=396)
            self.text(date_label(win), 256, 197, self.muted)
            self.text(plural(win.campaign.total.deaths, 'death') + '     ' + plural(win.campaign.loads, 'load'),
                      256, 231, self.white, width=398)
            self.hint('Two matching wins are needed to compare.' if self.page.uninterrupted else
                      'Your next ranked win will show the change.')
        else:
            times = [win.ticks for win in wins]
            n = len(times)
            self.highlights((('Runs', n), ('Best', format_time(min(times))),
                             ('Average', mean_time(sum(times), n))), 68)
            self.pair('First    ' + date_label(wins[0]), format_time(times[0]), 137)
            self.pair('Latest    ' + date_label(wins[-1]), format_time(times[-1]), 164, shade=True)
            self.pair('Slowest finish', format_time(max(times)), 191)
            if n > 5:
                self.pair('Last 5 average', mean_time(sum(times[-5:]), 5), 218, shade=True)
            else:
                self.pair('Fewest deaths', min(win.campaign.total.deaths for win in wins), 218, shade=True)
            delta = times[-1] - times[0]
            note = 'Same time as the first win' if not delta else (
                format_time(abs(delta)) + (' faster' if delta < 0 else ' slower') + ' than the first win')
            self.text(note, 256, 251, self.gold, width=412)
            self.hint('Full games saved in the Hall without assists.')
