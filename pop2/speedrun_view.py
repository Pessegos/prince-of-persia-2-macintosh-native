"""Speedrun pages using the Hall's theme, typography and native controls."""

from PIL import Image

from pop2 import menu_theme
from pop2.campaign_timer import format_time
from pop2.hall_history import MAX_ENTRIES
from pop2.hall_view import (CLOSE, FILTER, NEXT, PANEL, PREV, HallView, category, date_label,
                            row_rect, tab_rect)
from pop2.menu_theme import c
from pop2.speedrun import signed_time, ultimate_name
from pop2.speedrun_hud import timer_text


def speed_controls(page):
    if page.view == 'home':
        yield 'ultimate', (48, 33, 158, 59)
        yield 'ghost', (354, 33, 464, 59)
        yield 'timer', (48, 66, 265, 97)
        yield 'livesplit', (275, 66, 464, 97)
        yield 'target', (48, 104, 464, 155)
        yield 'splits', (48, 162, 251, 193)
        yield 'bests', (261, 162, 464, 193)
        yield 'practice', (48, 200, 464, 231)
        yield 'no_loads', FILTER
    elif page.view == 'ultimate':
        from pop2.ultimate_view import ultimate_controls

        yield from ultimate_controls(page.ultimate)
        return
    elif page.view == 'practice':
        for i in range(14):
            row, col = divmod(i, 7)
            x, y = 48 + col * 60, 66 + row * 37
            yield i + 1, (x, y, x + 56, y + 32)
        if page.options.level in (6, 7):
            yield 'paired' if page.options.level == 6 else 'entry', (48, 142, 464, 172)
        yield 'less', (48, 181, 81, 212)
        yield 'more', (218, 181, 251, 212)
        yield 'skip', (261, 181, 464, 212)
        yield 'start', (48, 294, 333, 325)
    elif page.view == 'result':
        if page.result.recording:
            yield 'ghost', (354, 33, 464, 59)
        yield 'retry', FILTER
        yield 'levels', (189, 294, 334, 325)
    elif page.view == 'watch':
        yield from page.ghost.viewer.controls.items()
        return
    elif page.view == 'ghost':
        from pop2.ghost_view import ghost_controls

        yield from ghost_controls(page)
    elif page.view in ('targets', 'ghost_runs'):
        if page.groups:
            yield 'mine', (48, 33, 158, 59)
            yield 'imported', (354, 33, 464, 59)
        if page.presets and page.reviewing:
            yield 'best', (48, 66, 251, 94)
            yield 'sum', (261, 66, 464, 94)
        else:
            for i, key in enumerate(page.presets):
                yield key, tab_rect(i)
        for i in range(len(page.visible)):
            yield i, row_rect(i)
        if page.page:
            yield 'prev', PREV
        if page.page + 1 < page.pages:
            yield 'next', NEXT
    elif page.view == 'splits':
        if page.recorded_pair:
            yield 'both', (194, 294, 337, 325)
            for i, row in enumerate(page.times):
                y = 124 + i * 22
                yield row.level, (48, y - 10, 464, y + 10)
            yield 'first', (48, 294, 108, 325)
            yield 'second', (115, 294, 186, 325)
        else:
            yield 'first', FILTER
            yield 'second', (189, 294, 320, 325)
    elif page.view == 'analysis':
        highlights = page.highlights
        for i, key in enumerate(highlights):
            x = 155 if len(highlights) == 1 else 48 + i * 214
            yield key, (x, 222, x + 202, 251)
        yield 'watch_level', (48, 294, 337, 325)
    yield 'back', CLOSE


class SpeedrunView(HallView):
    def render(self):
        self.hall = self.page
        self.page = self.hall.speed
        self.clock = self.page.clock
        if self.page.view == 'practice':
            self.practice()
        elif self.page.view == 'result':
            self.result()
        elif self.page.view == 'home':
            self.home()
        elif self.page.view == 'ultimate':
            from pop2.ultimate_view import draw_ultimate

            draw_ultimate(self)
        elif self.page.view == 'ghost':
            from pop2.ghost_view import draw_ghost

            draw_ghost(self)
        elif self.page.view in ('targets', 'ghost_runs'):
            self.targets()
        elif self.page.view == 'splits':
            self.splits()
        elif self.page.view == 'analysis':
            self.analysis()
        else:
            self.bests()
        self.button('back', 'Return' if self.page.view == 'result' else 'Back')
        menu_theme.watermark(self.image, PANEL)
        return self.image

    def empty_times(self, *, imports=False):
        if self.page.hidden_by_no_loads(imports=imports):
            return 'No matching times', 'Clear No loads to see resumed runs.'
        if self.hall.history_error:
            return 'History unavailable', 'The timer still works.'
        return 'No ranked times yet', 'Finish a full game without assists.'

    def target_name(self):
        if self.clock.choice == 'clock':
            return 'Clock only'
        if self.clock.composite:
            return ultimate_name(self.clock.choice, self.clock.ultimate_player)
        if self.clock.target is None:
            if self.clock.choice not in ('best', 'sum') and not self.hall.history_error:
                return 'Target unavailable'
            return self.empty_times()[0]
        if self.clock.choice == 'best':
            return 'Best time'
        if self.clock.choice == 'sum':
            return 'Sum of best'
        return self.hall.library.name(self.clock.target.finish)

    def home(self):
        self.title('Speedrun', radius=86)
        self.button('ultimate', 'Ultimate')
        self.button('ghost', 'Ghost')
        focus = self.page.focus
        self.button('timer', '')
        self.text('In-game timer', 63, 81, self.gold if focus == 'timer' else self.white, 'left')
        self.text('On' if self.clock.enabled else 'Off', 250, 81,
                  self.gold if self.clock.enabled else self.muted, 'right')
        self.button('livesplit', '')
        self.text('LiveSplit', 289, 81, self.gold if focus == 'livesplit' else self.white, 'left')
        link = self.page.livesplit
        self.text('On' if link.enabled else 'Off', 449, 81, self.gold if link.enabled else self.muted, 'right')
        self.button('target', '')
        self.text('Target', 63, 119, self.gold if focus == 'target' else self.muted, 'left')
        target = self.clock.target
        self.text(self.target_name(), 63, 140, self.white, 'left', 243, shorten=True)
        if self.clock.composite:
            plan = self.clock.ultimate
            if self.page.ghost.settings.loading:
                status = 'Checking replays...'
            elif plan is None:
                status = 'History unavailable' if self.hall.history_error else 'Replay check failed'
            elif not target:
                status = 'No matching times'
            else:
                status = 'Recorded segments' if plan.levels else 'Times only'
                self.text(format_time(target.ticks), 449, 140, self.gold, 'right', 134)
            self.text(status, 449, 119, self.muted, 'right', 255)
        elif target:
            self.text(format_time(target.ticks), 449, 140, self.gold, 'right', 134)
            if target.finish:
                name = ('Imported' if target.finish.shared else
                        target.finish.name if self.clock.choice == 'best' else category(target.finish))
                self.text(name, 318, 119, self.muted, 'right', 165, shorten=True)
                self.text(date_label(target.finish), 449, 119, self.muted, 'right', 120)
            else:
                self.text('Theoretical', 449, 119, self.muted, 'right')
        self.button('splits', 'Splits')
        self.button('bests', 'Best levels')
        self.button('practice', 'End practice' if self.page.practicing else 'Practice a level')
        self.button('no_loads', '')
        self.text('No loads', 125, 309, self.gold if focus == 'no_loads' else self.white)
        self.draw.rectangle((66, 303, 78, 315), outline=self.gold if self.clock.uninterrupted else self.muted)
        if self.clock.uninterrupted:
            self.draw.line(((68, 308), (72, 313), (77, 305)), fill=self.gold, width=2)
        hint, more = {
            'ultimate': ('Race the fastest recorded segments.', 'Use your runs or include imported replays.'),
            'ghost': ('Race a recording or your practice best.', 'Choose the colour and opacity.'),
            'timer': ('Show time and splits in the lower bar.', 'Alt-G toggles the timer and ghost in play.'),
            'livesplit': link.hint,
            'target': ('Choose a finish or the sum of best segments.', 'Selecting a target turns the timer on.'),
            'splits': ('Compare cumulative times at each exit.', 'A minus sign means you are ahead.'),
            'bests': ('Fastest individual levels in ranked games.', 'Includes finishes outside the top five.'),
            'practice': (('Go back to your paused game.', 'This attempt will end.') if self.page.practicing else
                         ('Choose a level and race the clock.', 'Your current game stays paused.')),
            'no_loads': ('Use only targets and records without loads.', 'Deaths and restarts are allowed.'),
            'back': ('Return to the Hall of Fame.', 'Your timer settings are kept.'),
        }[focus]
        if focus == 'target' and not self.page.records.choices:
            hint, more = 'Choose Clock only to time a run.', 'You can start without a saved win.'
        if (focus in ('target', 'no_loads') and target is None
                and not (self.clock.composite and self.page.ghost.settings.loading)
                and self.clock.choice != 'clock' and self.page.hidden_by_no_loads(imports=True)):
            hint, more = 'No loads hides resumed runs.', 'Clear the filter or choose another target.'
        self.text(hint, 256, 251, self.white, width=408)
        self.text(more, 256, 274, self.muted, width=408)

    def practice_times(self, times, y):
        for i, (name, ticks) in enumerate(times):
            x = 256 if len(times) == 1 else (142, 357)[i]
            self.text(name + '   ' + format_time(ticks), x, y, self.gold, width=204 if len(times) > 1 else 406)

    def practice(self):
        opts = self.page.options
        times = self.page.practice_times
        log = self.page.log
        extra = []
        if opts.level == 6 and not opts.paired and log.personal:
            personal = [(side + ' best', log.personal[opts.category(i)]) for i, side in ((1, 'Left'), (2, 'Right'))
                        if opts.category(i) in log.personal]
            if personal:
                extra = [('Session ' + name.split()[0].lower(), ticks) for name, ticks in times]
                times = personal
        elif opts in log.personal:
            times = [('Personal', log.personal[opts]), *times]
            if len(times) == 3:
                extra = [times.pop(1)]  # Keep both bests together, then show the target.
        self.title('Level practice')
        for n in range(1, 15):
            self.button(n, n)
            if n == opts.level:
                l, _, r, y = self.boxes[n]
                self.draw.line((l, y - 1, r, y - 1), fill=self.gold, width=2)
        if opts.level == 6:
            self.button('paired', 'Finish after level 7' if opts.paired else 'Finish after level 6')
        elif opts.level == 7:
            self.button('entry', 'Lower entry   (Left exit)' if opts.entry == 1 else 'Upper entry   (Right exit)')
        elif times:
            self.practice_times(times, 157)
        else:
            attempt = self.page.log.attempts.get(opts, 0) + 1
            self.text(f'{opts.label}   /   Attempt {attempt}', 256, 157, self.gold)
        self.text(f'Life   {opts.life}', 149, 196, self.white)
        for key, sign in (('less', '-'), ('more', '+')):
            self.button(key, '')
            glyph = timer_text(self.font, sign, self.gold if self.page.focus == key else self.white)
            self.image.alpha_composite(glyph, (self.boxes[key][0] + 11, 190))
        self.button('skip', 'Skip scenes   ' + ('On' if opts.skip else 'Off'))
        if self.page.error:
            hint, more = self.page.error, 'Your game is still paused.'
        elif self.page.focus == 'back' and not self.page.practice_origin:
            hint, more = 'Return to the death map.', 'Your campaign stays paused.'
        elif self.page.focus == 'paired':
            hint, more = 'Choose level 6 alone or both levels.', 'Both exits lead to level 7.'
        elif self.page.focus == 'entry':
            hint, more = 'Choose where to start level 7.', 'Each entrance has its own practice best.'
        elif self.page.focus == 'skip':
            hint, more = 'Skip story scenes during practice.', 'The campaign keeps its normal scenes.'
        elif self.page.focus in ('less', 'more'):
            hint, more = 'Choose your starting health.', 'Each setting has its own practice best.'
        elif opts.level in (6, 7) and times:
            self.practice_times(times, 230 if extra else 239)
            hint, more = '', 'No saves, scores or scene unlocks.'
        elif extra:
            self.practice_times(extra, 239)
            hint, more = '', 'Your campaign stays paused.'
        else:
            hint, more = 'Your campaign stays paused.', 'No saves, scores or scene unlocks.'
        if self.page.focus == 'start' and not self.page.error:
            settings = self.page.ghost.settings
            if settings.practice in ('best', 'personal'):
                personal = settings.practice == 'personal'
                track = log.recording_for(opts, personal=personal)
                name = 'Personal best' if personal else 'Session best'
                key = log.race_key(opts, personal=personal)
                if opts.level == 6 and not opts.paired:
                    name += '   /   ' + ('Left' if key.entry == 1 else 'Right')
                more = 'Ghost   /   ' + name if track else 'No matching ghost for this setup.'
            elif settings.practice == 'run':
                part = settings.reference.levels.get(opts.level) if settings.reference else None
                if part and (opts.level != 7 or part.entry == opts.entry):
                    target = self.page.clock.target
                    if self.clock.ultimate:
                        name = self.clock.ultimate.name
                    else:
                        name = self.hall.library.name(target.finish) if target and target.finish else 'Selected run'
                    more = 'Ghost   /   ' + name
                elif part:
                    more = 'Ghost needs the other entry.'
                elif settings.loading:
                    more = 'Checking replays...'
                else:
                    more = 'No recording for this target.'
        if not hint and extra and opts.level in (6, 7):
            self.practice_times(extra, 251)
            self.text(more, 256, 275, self.muted, width=406)
        else:
            self.text(hint, 256, 239, self.white, width=406)
            self.text(more, 256, 265, self.muted, width=406)
        self.button('start', 'Start ' + opts.label.lower())

    def result(self):
        result = self.page.result
        stats = result.stats
        self.ghost_title('Time expired' if result.expired else 'Practice complete')
        self.text(format_time(stats.ticks), 256, 82, self.gold, width=394, scale=2)
        info = [result.options.label, result.route, f'Life {result.options.life}']
        self.text('   /   '.join(x for x in info if x), 256, 112, self.muted, width=402)
        key = result.options.category(result.entry)
        log = self.page.log
        times = [(label, scores[key]) for label, scores in (('Personal', log.personal), ('Session', log.best))
                 if key in scores]
        if result.point:
            self.text('From replay   /   ' + format_time(result.point.tick), 256, 142, self.gold)
        else:
            self.practice_times(times, 142)
        if result.point:
            line = 'Partial practice leaves bests unchanged.'
        elif not result.saved:
            line = 'Could not save your personal best.'
        elif result.expired:
            line = 'Your practice bests are unchanged.'
        elif result.target is not None:
            delta = stats.ticks - result.target
            line = (format_time(abs(delta)) + (' ahead of target' if delta < 0 else ' behind target')
                    if delta else 'Tied with target')
        elif key in log.personal and stats.ticks == log.personal[key] and (
                result.previous_personal is None or stats.ticks < result.previous_personal):
            line = 'New personal best!'
        elif result.previous is not None and stats.ticks < result.previous:
            line = 'New session best!'
        elif result.previous is not None:
            diff = stats.ticks - result.previous
            line = format_time(diff) + ' behind session best' if diff else 'Matched your session best'
        else:
            line = 'First finish this session.'
        self.text(line, 256, 168, self.white, width=402)
        self.draw.rectangle((48, 190, 464, 241), fill=c('#1c1c1c'))
        for x in (186, 326):
            self.draw.line((x, 199, x, 232), fill=c('#626262'))
        for (name, value), x in zip((('Real time', result.wall_time), ('Deaths', stats.deaths),
                                     ('Attempt', result.attempt)), (116, 256, 396)):
            self.text(name, x, 204, self.muted)
            self.text(value, x, 227, self.gold, width=122)
        note = 'Watch your route or race your best.' if self.page.focus == 'ghost' else 'Return to your paused game.'
        self.text(self.page.error or note, 256, 270, self.muted, width=406)
        self.button('retry', 'Retry')
        self.button('levels', 'Other level')

    def targets(self):
        review = self.page.reviewing
        recorded = self.page.view == 'ghost_runs'
        visiting = self.page.visiting
        if self.page.groups:
            self.title('Ghost' if recorded else 'Compare with' if review else 'Target', radius=88)
            for key, label in (('mine', 'Mine'), ('imported', 'Imported')):
                self.button(key, label)
                if visiting == (key == 'imported'):
                    left, _, right, y = self.boxes[key]
                    self.draw.line((left, y - 1, right, y - 1), fill=self.gold, width=2)
        else:
            self.title('Recorded runs' if recorded else 'Compare with' if review else 'Choose a target')
        choices = (('best', 'Fastest other run'), ('sum', 'Sum of best')) if review else (
            ('best', 'Best time'), ('sum', 'Sum of best'), ('clock', 'Clock only'))
        if visiting or recorded:
            hint = ('Choose an imported replay to compare.' if review else
                    'Select an imported replay to race.' if visiting else 'Select a recording to watch or race.')
            self.text(hint, 256, 81, self.white, width=408)
            choices = ()
        for key, label in choices:
            self.button(key, label)
            if not review and self.clock.choice == key:
                left, _, right, y = self.boxes[key]
                self.draw.line((left, y - 1, right, y - 1), fill=self.gold, width=2)
        for title, x, align in [('No.' if visiting else 'Rank', 54, 'left'), ('Name', 112, 'left'), ('Date', 258, 'left'),
                                ('Play time', 454, 'right')]:
            self.text(title, x, 111, self.muted, align)
        self.draw.line((48, 121, 464, 121), fill=c('#626262'))
        focus = self.page.focus
        if not self.page.candidates:
            title, message = self.empty_times(imports=not self.page.visitors)
            self.text(title, 256, 176, self.gold)
            self.text(message, 256, 205, self.muted)
        for i, row in enumerate(self.page.visible):
            left, top, right, bottom = self.boxes[i]
            y = top + 12
            if i == focus or i % 2 == 0:
                self.draw.rectangle(self.boxes[i], fill=c('#303030' if i == focus else '#1c1c1c'))
            if i == focus:
                self.draw.rectangle((left, top, left + 2, bottom), fill=self.gold)
            rank = self.page.page * MAX_ENTRIES + i + 1
            if recorded and not visiting:
                rank = self.page.records.runs.index(row) + 1
            if review and not visiting and self.page.records.runs[rank - 1] is not row:
                rank += 1
            self.text(rank, 76, y, self.muted, width=38)
            if not review and row.key == self.clock.choice:
                self.diamond(102, y, self.gold, 3)
            self.text(self.hall.library.name(row), 112, y, self.white, 'left', 134, shorten=True)
            self.text(date_label(row, short=True), 258, y, self.muted, 'left', 71)
            self.text(format_time(row.ticks), 454, y, self.gold if i == focus else self.white, 'right', 114)
        if isinstance(focus, int):
            self.row_info(self.page.visible[focus], details=False)
        elif review:
            self.text('Run', 54, 275, self.muted, 'left')
            self.text(self.hall.library.name(review), 110, 275, self.white, 'left', 212, shorten=True)
            self.text(format_time(review.ticks), 454, 275, self.gold, 'right', 120)
        elif not self.page.candidates and focus in ('best', 'sum', 'clock'):
            self.text('Use Clock only to time a run now.', 256, 275, self.muted)
        else:
            hint = {'best': 'Follow the fastest ranked finish.', 'sum': 'Theoretical pace from several levels.',
                    'clock': 'Show elapsed time without a comparison.',
                    'imported': 'Choose a replay from another player.',
                    'mine': 'Choose one of your own finishes.'}.get(focus, 'Choose a recording.' if visiting
                                                                  else 'Choose a ranked finish.')
            self.text(hint, 256, 275, self.muted, width=406)
        if review and (isinstance(focus, int) or focus in ('best', 'sum')):
            other = self.page.visible[focus] if isinstance(focus, int) else (
                self.page.candidates[0] if focus == 'best' and self.page.candidates else None)
            both = self.page.recorded_with(other)
            self.text('Both recorded' if both else 'Times only', 262, 309,
                      self.gold if both else self.muted, width=148)
        if self.page.pages > 1:
            for key, direction in (('prev', -1), ('next', 1)):
                if key in self.boxes:
                    self.arrow_button(key, direction)
            self.text(f'{self.page.page + 1}/{self.page.pages}', 113, 309, width=60)

    def comparison_row(self, label, finish, ticks, y, ink):
        self.text(label, 54, y, self.muted, 'left')
        self.text(self.hall.library.name(finish) if finish else 'Sum of best', 134, y, ink, 'left', 134, shorten=True)
        if finish:
            self.text(date_label(finish, short=True), 333, y, self.muted, 'right', 62)
        self.text(format_time(ticks), 454, y, ink, 'right', 113)

    def splits(self):
        review = self.page.reviewing
        if review:
            other = self.page.comparison
            self.comparison_row('Run', review, review.ticks, 46, self.gold)
            self.comparison_row('Target', other.finish, other.ticks, 72, self.white)
        else:
            self.title('Splits')
            self.text('Target', 54, 72, self.muted, 'left')
            self.text(self.target_name(), 454, 72, self.gold, 'right', 310, shorten=True)
        for label, x in (('Lvl', 73), ('Elapsed', 188), ('Target', 315), ('Gap', 441)):
            self.text(label, x + (0 if x == 73 else 13), 99, self.muted, 'center' if x == 73 else 'right')
        self.draw.line((48, 110, 464, 110), fill=c('#626262'))
        for i, row in enumerate(self.page.times):
            y = 124 + i * 22
            chosen = self.page.focus == row.level
            if chosen or i % 2 == 0:
                self.draw.rectangle((48, y - 10, 464, y + 10), fill=c('#303030' if chosen else '#1c1c1c'))
            if chosen:
                self.draw.rectangle((48, y - 10, 50, y + 10), fill=self.gold)
            self.text(row.level, 73, y, self.gold if chosen else self.muted)
            for x, ticks in ((201, row.elapsed), (328, row.target)):
                self.text(format_time(ticks) if ticks is not None else '-', x, y,
                          self.white if ticks is not None else self.muted, 'right', 105)
            delta = row.difference
            ink = self.muted if not delta else self.gold if delta < 0 else c('#ff9b9b')
            if delta is None:
                self.text('-', 454, y, ink, 'right')
            else:
                gap = timer_text(self.font, signed_time(delta), ink)
                if gap.width > 116:
                    gap = gap.resize((116, gap.height), Image.Resampling.NEAREST)
                self.image.alpha_composite(gap, (454 - gap.width, y - 6))
        hint = 'A minus sign means you are ahead.' if self.page.page else 'Both routes rejoin after level 7.'
        if not review and self.page.run.partial:
            hint = 'Partial run. No cumulative comparison.'
        elif not review and not self.page.through:
            hint = 'Elapsed times appear as you finish levels.'
        labels = ('Levels 1-7', 'Levels 8-14')
        if 'both' in self.boxes:
            labels = ('1-7', '8-14')
            self.button('both', 'Watch both')
            hint = 'Select a level to see gains and losses.'
            if isinstance(self.page.focus, int):
                hint = f'Analyse level {self.page.focus} and watch key moments.'
        elif review and self.page.error:
            hint = self.page.error
        self.text(hint, 256, 276, self.muted, width=406)
        for i, (key, label) in enumerate(zip(('first', 'second'), labels)):
            self.button(key, label)
            if i == self.page.page:
                l, _, r, y = self.boxes[key]
                self.draw.line((l, y - 1, r, y - 1), fill=self.gold, width=2)

    def analysis(self):
        page = self.page
        review = page.analysis
        whole = review.whole
        paired = len(review.levels) > 1
        self.title('Levels 6 and 7' if paired else f'Level {page.selected_level}')
        self.comparison_row('Run', page.reviewing, whole.end.run - whole.start.run, 76, self.gold)
        self.comparison_row('Target', page.comparison.finish, whole.end.target - whole.start.target, 101, self.white)
        self.draw.line((48, 115, 464, 115), fill=c('#626262'))
        delta = whole.change
        lost = c('#ff9b9b')
        result = 'Even'
        if delta:
            result = ('Lost ' if delta > 0 else 'Gained ') + format_time(abs(delta))
        self.text('Combined time' if paired else 'Level result', 54, 131, self.white, 'left')
        self.text(result, 454, 131, lost if delta > 0 else self.gold, 'right', 221)
        highlights = page.highlights
        if not highlights:
            count = len(review.points) - 1
            self.text('Matching times', 256, 183, self.gold)
            message = 'Only the exit could be compared.' if count == 1 else f'Even at all {count} shared splits.'
            self.text(message, 256, 210, self.muted, width=406)
        for key, span in highlights.items():
            left, top, right, _ = self.boxes[key]
            x = (left + right) // 2
            self.draw.rectangle((left, 151, right, top - 1), fill=c('#1c1c1c'))
            self.text('Biggest ' + key, x, 164, self.muted)
            self.text(format_time(abs(span.change)), x, 186, lost if key == 'loss' else self.gold, width=190)
            self.text('At ' + format_time(span.start.run), x, 208, self.white, width=190)
            self.button(key, 'Watch time loss' if key == 'loss' else 'Watch time gain')
        hint = 'Both runs start together at this level.'
        if paired:
            hint = 'Different exits. Both levels count together.'
        elif page.focus in highlights:
            hint = 'Watch from just before the marked split.'
        self.text(hint, 256, 273, self.muted, width=406)
        self.button('watch_level', f'Watch level {page.selected_level}')

    def bests(self):
        self.title('Best levels')
        records = self.page.records
        if not records.best:
            title, message = self.empty_times()
            self.text(title, 256, 164, self.gold)
            self.text(message, 256, 194, self.muted)
            return
        self.draw.line((256, 67, 256, 233), fill=c('#626262'))
        for side in range(2):
            x = 48 + side * 216
            self.text('Level', x + 36, 72, self.muted)
            self.text('Best time', x + 183, 72, self.muted, 'right')
            self.draw.line((x, 84, x + 200, 84), fill=c('#626262'))
            for i in range(7):
                n, y = 1 + i + side * 7, 96 + i * 21
                if i % 2 == 0:
                    self.draw.rectangle((x, y - 9, x + 200, y + 9), fill=c('#1c1c1c'))
                self.text(n, x + 36, y, self.gold if n in (6, 7) else self.muted)
                self.text(format_time(records.best[n]), x + 183, y, self.white, 'right', 114)
        self.text('Levels 6 and 7 from one run', 54, 251, self.gold, 'left')
        self.text(format_time(records.pair), 454, 251, self.gold, 'right', 135)
        self.text('Theoretical time across ranked games', 256, 276, self.muted, width=400)
        self.text('Sum of best', 54, 309, self.white, 'left')
        self.text(format_time(records.theoretical.ticks), 316, 309, self.gold, 'right', 137)
