"""Finish order, record markers and value inspection without installed art."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import Image

from pop2.game_menu import GameMenu
from pop2.hall_of_fame import HallOfFamePage
from pop2.hall_view import HallView, controls, draw_hall
from pop2.progress_page import LEFT, RIGHT, TOP, BOTTOM, WINDOW, ProgressPage
from pop2.progress_view import average, difference
from tests.test_hall_history import finish


def win(day, ticks, deaths, **kw):
    result = finish(f'Win {day}', ticks, day=day, **kw)
    result.campaign.levels[14].deaths = deaths
    return result


class ProgressTests(unittest.TestCase):
    def open(self, history):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hall = HallOfFamePage(path=Path(folder.name) / 'hall.json', history=history)
        self.menu = GameMenu(page='hall', hall_page=self.hall)
        self.hall.key('t')
        self.stats = self.hall.stats
        self.click('wins')
        self.click('recorded')

    def click(self, name, **kwargs):
        l, t, r, b = dict(controls(self.hall))[name]
        for x, y in ((l, t), (r - 1, b - 1)):
            self.assertEqual(self.menu.hit(x, y), name)
        self.menu.click((l + r) // 2, (t + b) // 2, **kwargs)
        self.assertIn(self.stats.focus, self.stats.controls)

    def labels(self):
        with patch.object(HallView, 'text', return_value=8) as text:
            draw_hall(self.menu, Image.new('RGBA', (512, 384)), None)
        return {str(call.args[0]) for call in text.call_args_list}

    def test_first_visit_explains_how_to_add_a_ranked_time(self):
        self.open([])
        self.assertTrue({'Ranked wins', 'No ranked wins yet', 'Finish a full game without assists.',
                         'Enter your name to save your time.'} <= self.labels())
        self.click('back')
        self.assertTrue({'No wins yet', 'Ranked wins'} <= self.labels())

    def test_mode_wins_and_named_rankings_have_separate_counts(self):
        from pop2.career_summary import Profile
        from pop2.statistics_view import date_text

        self.open([win(0, 7200, 1), win(1, 6300, 2)])
        self.click('back')
        since = 1796000000
        self.stats.loaded(Profile.from_totals({('campaign', 1, 'min_tracked_at'): since,
                                               ('campaign', 14, 'wins'): 3}))
        self.assertTrue({'Campaign wins', '3', 'Tracked since ' + date_text(since),
                         'Wins count even if you skip name entry.', 'Ranked wins'} <= self.labels())
        self.click('recorded')
        self.assertTrue({'Ranked wins', 'Runs', '2'} <= self.labels())
        self.assertNotIn('Campaign wins', self.labels())

    def test_player_scopes_records_and_comparisons_in_both_views(self):
        first = replace(win(0, 7200, 8), name='PESS')
        other = replace(win(1, 5400, 2), name='Mariana')
        middle = replace(win(2, 6000, 4, loads=1), name='pess')
        last = replace(win(3, 6300, 3), name='Pess')
        runs = [first, other, middle, last]
        self.open([*runs, win(4, 4200, 0, assisted=True), replace(win(5, 3600, 1), shared='external')])
        self.click('progress')
        panel = self.stats.panel
        self.assertEqual((panel.wins, panel.records), (runs, {0, 1}))
        self.assertIn('All players', self.labels())
        self.click('player')
        self.assertEqual(self.stats.focus, 0)
        self.assertEqual(panel.picker.counts, {'pess': 3, 'mariana': 1})
        self.assertTrue({'Filter by player', 'All players', 'Pess', 'Mariana', '2 players'} <= self.labels())
        self.click(1)
        self.assertEqual(panel.wins, [first, middle, last])
        self.assertEqual((panel.index, panel.records, panel.low, panel.high), (2, {0, 1}, 6000, 7200))
        self.assertTrue({'3 completed runs', '1:48.33', '0:15.00 faster'} <= self.labels())
        self.click('metric')
        self.assertEqual((panel.values, panel.records), ([8, 4, 3], {0, 1, 2}))
        self.assertTrue({'5.0', '5 fewer'} <= self.labels())
        self.click('no_loads')
        self.assertEqual((panel.wins, panel.values), ([first, last], [8, 3]))
        self.click('player')
        self.assertEqual(panel.picker.counts, {'pess': 2, 'mariana': 1})
        self.click(2)
        self.assertEqual(panel.wins, [other])
        self.assertNotIn('previous', self.stats.controls)
        self.click('player')
        self.click(0)
        self.assertEqual((panel.wins, panel.index), ([first, other, last], 1))
        self.assertIsNone(panel.selected_player)
        self.click('player')
        self.click(1)
        self.click('back')
        self.assertEqual(self.stats.wins, [first, other, last])
        self.assertEqual(panel.wins, [first, last])
        self.assertTrue({'Pess', '1:52.50', '0:15.00 faster than the first win'} <= self.labels())
        self.click('progress')
        self.assertIs(self.stats.panel.selected_player, last)
        self.assertTrue(self.stats.uninterrupted)

    def test_summary_filters_first_latest_and_last_five_before_opening_chart(self):
        runs = [replace(win(i, 7200 - i * 60, i), name='Pess') for i in range(6)]
        other = replace(win(6, 4800, 0), name='Mariana')
        self.open([*runs, other])
        self.assertEqual(self.stats.controls, ['player', 'no_loads', 'progress', 'back'])
        self.hall.key('Right')
        self.assertEqual(self.stats.focus, 'player')
        self.hall.key('Return')
        self.hall.key('End')
        self.hall.key('Return')
        self.assertEqual(self.stats.panel.wins, runs)
        self.assertTrue({'Pess', '1:57.50', 'Last 5 average', '1:57.00',
                         '0:05.00 faster than the first win'} <= self.labels())
        self.assertNotIn('1:20.00', self.labels())
        self.assertFalse(self.stats.turn_page(1))
        self.hall.key('Home')
        self.assertEqual(self.stats.focus, 'player')
        self.click('progress')
        self.assertTrue({'6 completed runs', 'Run 6', '1:57.00'} <= self.labels())
        self.click('back')
        self.click('player')
        self.hall.key('Home')
        self.hall.key('Escape')
        self.assertEqual((self.stats.detail, self.stats.focus), ('recorded', 'player'))
        self.assertEqual(self.stats.panel.wins, runs)
        self.click('player')
        self.click(0)
        self.assertEqual(self.stats.panel.wins, [*runs, other])

    def test_summary_and_graph_open_the_same_page_of_names_and_allow_cancelling(self):
        runs = [win(i, 6000 + i * 60, i) for i in range(16)]
        self.open(runs)
        self.click('player')
        self.hall.key('End')
        self.assertIn('Players 15-16 of 16', self.labels())
        self.hall.key('Return')
        self.assertEqual(self.stats.panel.wins, [runs[0]])
        self.click('progress')
        self.click('player')
        self.assertEqual(self.stats.focus, 16)
        self.assertIn('Players 15-16 of 16', self.labels())
        self.click('previous')
        self.click('back')
        self.assertEqual((self.stats.detail, self.stats.focus), ('progress', 'player'))
        self.click('back')
        self.assertEqual(self.stats.panel.wins, [runs[0]])
        self.click('player')
        self.click(0)
        self.assertEqual(self.stats.panel.wins, runs)

    def test_player_and_no_loads_last_one_visit_but_rank_still_includes_other_names(self):
        older = replace(win(0, 5000, 1, loads=1), name='Mariana')
        other = replace(win(1, 5300, 3), name='Pess')
        latest = replace(win(2, 6000, 2), name='Mariana')
        self.open([older, other, latest])
        self.click('player')
        self.click(1)
        self.click('no_loads')
        self.click('back')
        self.click('career')
        self.click('wins')
        self.click('recorded')
        self.assertEqual(self.stats.panel.wins, [latest])
        self.assertTrue({'Mariana', '1 matching win'} <= self.labels())
        self.assertNotIn('First ranked win', self.labels())
        self.click('progress')
        self.assertIn('First matching win', self.labels())
        self.hall.key('Return')
        self.assertIn('No-load rank 2', self.labels())
        self.hall.key('Escape')
        self.click('no_loads')
        self.hall.key('End')
        self.hall.key('Return')
        self.assertIn('Overall rank 3', self.labels())
        for _ in range(5):
            self.hall.key('Escape')
        self.assertIsNone(self.hall.stats)
        self.hall.key('t')
        self.stats = self.hall.stats
        self.click('wins')
        self.click('recorded')
        self.assertIsNone(self.stats.panel.selected_player)
        self.assertFalse(self.stats.uninterrupted)

    def test_summary_can_recover_when_no_loads_excludes_the_selected_player(self):
        first = replace(win(1, 7000, 3), name='Pess')
        saved = replace(win(2, 6400, 2, loads=1), name='Mariana')
        self.open([first, saved])
        self.click('player')
        self.click(1)
        self.assertIn('First ranked win', self.labels())
        self.click('no_loads')
        self.assertEqual(self.stats.controls, ['player', 'no_loads', 'back'])
        self.assertIn('Clear No loads or choose another player.', self.labels())
        self.click('player')
        self.assertEqual(self.stats.panel.picker.counts, {'pess': 1})
        self.click(2)
        self.click('progress')
        self.assertEqual(self.stats.panel.wins, [first])
        self.click('player')
        self.click(1)
        self.click('back')
        self.assertEqual((self.stats.detail, self.stats.focus), ('recorded', 'no_loads'))
        self.assertNotIn('progress', self.stats.controls)
        self.click('no_loads')
        self.assertEqual(self.stats.panel.wins, [saved])

    def test_only_one_name_needs_no_picker_and_no_loads_does_not_forget_names(self):
        first = replace(win(1, 7000, 3), name='Joa\u0303o')
        last = replace(win(2, 6700, 1), name='JOÃO')
        self.open([first, last])
        self.assertNotIn('player', self.stats.controls)
        self.click('progress')
        self.assertNotIn('player', self.stats.controls)
        self.assertNotIn('All players', self.labels())
        saved = replace(win(3, 6400, 2, loads=1), name='Mariana')
        self.open([first, last, saved])
        self.click('no_loads')
        self.click('progress')
        self.click('player')
        self.assertTrue({'JOÃO', 'Mariana', '0', 'Runs (no loads)'} <= self.labels())
        self.click(1)
        panel = self.stats.panel
        self.assertEqual((panel.wins, panel.selected_player), ([], saved))
        self.assertNotIn('chart', self.stats.controls)
        self.assertIn('No wins without loads', self.labels())
        self.click('no_loads')
        self.assertEqual(panel.wins, [saved])
        self.click('player')
        self.click(2)
        self.assertEqual(panel.wins, [first, last])

    def test_name_pages_cancel_and_reopen_without_moving_the_run(self):
        self.open([win(i, 6000 + i * 60, i) for i in range(16)])
        self.click('progress')
        panel = self.stats.panel
        self.hall.key('Home')
        self.click('player')
        self.assertIn('Players 1-7 of 16', self.labels())
        self.click('next')
        self.assertIn('Players 8-14 of 16', self.labels())
        self.hall.key('End')
        self.assertEqual(self.stats.focus, 16)
        self.assertIn('Players 15-16 of 16', self.labels())
        self.hall.key('Escape')
        self.assertEqual((panel.choosing, panel.index, self.stats.focus), (False, 0, 'player'))
        self.hall.key('Return')
        self.hall.key('End')
        self.hall.key('Return')
        self.assertEqual((len(panel.wins), panel.selected_player.name), (1, 'Win 0'))
        self.click('player')
        self.assertEqual(self.stats.focus, 16)
        self.click('previous')
        self.click(0)
        self.assertEqual((len(panel.wins), panel.index), (16, 0))

    def test_graph_uses_ranked_local_wins_once_in_same_date_insertion_order(self):
        first = win(0, 7200, 6)
        second = win(0, 6000, 4)
        later = win(2, 6000, 3, loads=1)
        latest = win(3, 6300, 8)
        self.open([later, first, second, win(6, 3000, 0, assisted=True),
                   win(5, 8000, 8, partial=True), replace(win(7, 9500, 1), shared='external'), latest, first])
        self.click('progress')
        chart = self.stats.panel
        self.assertEqual(chart.wins, [first, second, later, latest])
        self.assertEqual((chart.index, chart.records), (3, {0, 1}))
        self.assertEqual(chart.values, [7200, 6000, 6000, 6300])
        self.assertTrue({'4 completed runs', 'Run 4', 'Win 3', '1:45.00', '8', 'Average of runs 1-4',
                         '1:46.25', 'Run 4 vs run 1', '0:15.00 faster'} <= self.labels())
        self.click('metric')
        self.assertEqual((chart.index, chart.records), (3, {0, 1, 2}))
        self.assertEqual(chart.values, [6, 4, 3, 8])
        self.assertTrue({'2 more', '5.25'} <= self.labels())
        self.click('metric', double=True)
        self.assertFalse(chart.deaths)
        self.stats.reverse_cycle('metric')
        self.assertTrue(chart.deaths)
        self.hall.key('Return', backwards=True)
        self.assertFalse(chart.deaths)
        self.hall.key('Left')
        self.assertEqual(chart.index, 2)
        self.click('no_loads')
        self.assertEqual((chart.wins, chart.index), ([first, second, latest], 2))
        self.hall.key('Left')
        self.click('no_loads')
        self.assertEqual(chart.index, 1)
        self.assertFalse(self.hall.uninterrupted)
        self.assertFalse(self.hall.speed.clock.uninterrupted)
        self.hall.key('Escape')
        self.assertEqual((self.stats.detail, self.stats.focus), ('recorded', 'progress'))

    def test_summary_ends_at_the_selected_run_and_uses_the_filtered_first_finish(self):
        self.open([win(i, 7200 - i * 60, 14 - i, loads=int(i % 3 == 0)) for i in range(14)])
        self.click('progress')
        self.assertTrue({'14 completed runs', 'Run 14', 'First run', 'Latest run', 'Record',
                         'Average of runs 10-14', '1:49.00', 'Run 14 vs run 1', '0:13.00 faster'}
                        <= self.labels())
        panel = self.stats.panel
        self.assertTrue(self.menu.hover(panel.x(5), TOP))
        self.assertTrue({'Run 6', '1:55.00', 'Average of runs 2-6', '1:57.00', 'Run 6 vs run 1',
                         '0:05.00 faster'} <= self.labels())
        self.assertNotIn('0:13.00 faster', self.labels())
        # Moving over the time and death count must keep run 6 selected.
        self.menu.hover(RIGHT, 97)
        self.assertEqual(panel.index, 5)
        self.click('metric')
        self.assertTrue({'Run 6', '9', 'Average of runs 2-6', '11.0', '5 fewer'} <= self.labels())
        self.click('no_loads')
        self.assertTrue({'9 completed runs', 'Run 4', 'Win 5', 'Average of runs 1-4',
                         '11.0', 'Run 4 vs run 1', '4 fewer'} <= self.labels())
        self.hall.key('Home')
        labels = self.labels()
        self.assertTrue({'Run 1', 'Win 1', 'Choose a later run to compare.'} <= labels)
        self.assertFalse(any(' vs ' in line or 'Average' in line for line in labels))

    def test_mouse_hit_and_keyboard_window_keep_global_scale_and_records(self):
        self.open([win(i, 6000 + i * 60, i % 4) for i in range(63)])
        self.click('progress')
        panel = self.stats.panel
        self.assertEqual(list(panel.visible), list(range(63 - WINDOW, 63)))
        self.assertEqual(panel.records, {0})
        self.assertEqual(list(panel.points())[-1], (62, RIGHT, TOP))
        self.assertTrue(self.menu.hover(LEFT, BOTTOM))
        self.assertEqual(panel.index, 42)
        labels = self.labels()
        self.assertTrue({'63 completed runs', 'Run 43', 'Win 42', 'Latest run', '2:22.00',
                         'Average of runs 39-43', '2:20.00', 'Run 43 vs run 1', '0:42.00 slower'} <= labels)
        self.assertNotIn('First run', labels)
        self.assertFalse(self.menu.hover(LEFT + 1, TOP))
        self.assertIsNone(self.menu.hit(75, TOP))
        self.menu.click(RIGHT, TOP)
        self.assertEqual(panel.index, 62)
        self.assertIs(self.hall.detail, panel.wins[62])
        self.assertIsNone(self.hall.stats)
        self.hall.key('Escape')
        self.assertIs(self.hall.stats.panel, panel)
        self.hall.key('Home')
        self.assertEqual(list(panel.points())[0], (0, LEFT, BOTTOM))
        self.assertTrue({'First run', 'Run 21'} <= self.labels())
        self.assertNotIn('Latest run', self.labels())
        self.click('next')
        self.assertEqual(panel.index, 1)
        self.hall.key('End')
        self.assertEqual(panel.index, 62)
        self.click('previous')
        self.assertEqual(panel.index, 61)
        for _ in range(61):
            self.assertTrue(self.hall.turn_page(-1))
        self.assertEqual((panel.start, panel.index), (0, 0))
        self.hall.key('Return')
        self.assertIs(self.hall.detail, panel.wins[0])
        self.hall.key('Escape')
        self.click('metric')
        self.assertTrue(panel.deaths)
        self.assertEqual(len(panel.records), 1)
        self.assertEqual((panel.low, panel.high), (0, 3))

    def test_result_uses_chart_filter_and_keeps_window_board_and_race_separate(self):
        self.open([win(i, 6000 + i * 60, i % 4, loads=i % 2) for i in range(72)])
        self.click('no_loads')
        self.click('progress')
        self.click('metric')
        self.hall.key('Home')
        panel = self.stats.panel
        _, x, y = list(panel.points())[5]
        self.assertTrue(self.menu.hover(x, y))
        self.menu.hover(RIGHT, 73)
        self.menu.click(RIGHT, 73)
        self.assertIs(self.hall.detail, panel.wins[5])
        self.assertTrue(self.hall.filtered)
        self.click('levels')
        self.click('compare')
        self.assertTrue(self.hall.speed.review_uninterrupted)
        self.assertTrue(all(not row.campaign.loads for row in self.hall.speed.mine))
        for _ in range(3):
            self.hall.key('Escape')
        self.assertIs(self.hall.stats.panel, panel)
        self.assertEqual((panel.start, panel.index, panel.deaths, self.stats.focus), (0, 5, True, 'chart'))
        self.assertTrue(self.stats.uninterrupted)
        for _ in range(3):
            self.hall.key('Escape')
        self.assertIsNone(self.hall.stats)
        self.assertEqual((self.hall.tab, self.hall.focus, self.hall.page), ('best', 0, 0))
        self.assertFalse(self.hall.uninterrupted)
        self.assertFalse(self.hall.speed.clock.uninterrupted)

    def test_single_baseline_empty_filter_and_no_ranked_results(self):
        self.open([win(0, 6300, 0, loads=1)])
        self.click('progress')
        self.assertIn('Your first win sets the baseline.', self.labels())
        self.assertNotIn('next', self.stats.controls)
        self.assertEqual(list(self.stats.panel.points()), [(0, (LEFT + RIGHT) // 2, (TOP + BOTTOM) // 2)])
        self.click('no_loads')
        self.assertNotIn('chart', self.stats.controls)
        self.assertIn('No wins without loads', self.labels())
        self.click('metric')
        self.hall.key('Right')
        self.hall.key('Home')
        self.click('no_loads')
        self.assertEqual(self.stats.panel.values, [0])
        self.click('no_loads')
        self.hall.key('Escape')
        self.assertEqual(self.stats.focus, 'no_loads')
        self.assertIn('Clear No loads to see resumed runs.', self.labels())
        self.click('no_loads')
        self.assertIn('progress', self.stats.controls)
        self.open([win(0, 6400, 1, assisted=True)])
        self.assertNotIn('progress', self.stats.controls)
        self.assertIn('No ranked wins yet', self.labels())
        self.click('no_loads')
        self.assertIn('No ranked wins yet', self.labels())
        self.assertNotIn('Clear No loads to see resumed runs.', self.labels())

    def test_equal_values_stay_at_centre_and_averages_use_fractional_ticks(self):
        panel = ProgressPage([win(i, 6100, 0) for i in range(6)])
        self.assertEqual(panel.records, {0})
        self.assertEqual({y for _, _, y in panel.points()}, {(TOP + BOTTOM) // 2})
        self.assertEqual(average([7801, 7802, 7802, 7800, 7800], False), '2:10.01')
        self.assertEqual(average([1, 0, 2, 0, 0], True), '0.6')
        self.assertEqual(difference(-2, True), '2 fewer')
        self.assertEqual(difference(0, True), 'Same count')
        self.assertEqual(difference(0, False), 'Same time')
