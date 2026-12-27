"""Split arithmetic against the published pair of early campaign replays."""

import unittest
from unittest.mock import patch

from pop2.campaign_timer import CampaignTimer, LevelStats, format_time
from pop2.game_menu import GameMenu
from pop2.hall_of_fame import HallOfFamePage
from pop2.hall_view import controls
from pop2.preferences import Preferences
from pop2.speedrun import Records, Speedrun, Target, signed_time, splits
from tests.test_hall_history import finish


LEFT = (4227, 1275, 5140, 5930, 13455, 11908, 13174, 8216, 8798, 2654, 23333, 23306, 16619, 9442)
RIGHT = LEFT[:5] + (10964, 16521) + LEFT[7:]


def recorded(ticks, **flags):
    row = finish(**flags)
    row.campaign.levels = {n: LevelStats(t) for n, t in enumerate(ticks, 1)}
    return row


class SpeedrunTests(unittest.TestCase):
    def test_compare_after_both_branches_rejoin(self):
        left, right = recorded(LEFT), recorded(RIGHT)
        self.assertEqual((left.ticks, right.ticks), (147477, 149880))
        target = Target.from_finish(left)
        self.assertEqual(target.split(9), 72123)
        self.assertIsNone(target.segment(6))
        self.assertIsNone(target.segment(7))
        self.assertEqual(target.segment(8), LEFT[7])
        rows = list(splits(right.campaign, 14, target))
        self.assertEqual([r.difference for r in rows], [0] * 5 + [None] + [2403] * 8)
        self.assertEqual(rows[8].elapsed, 74526)
        self.assertEqual(signed_time(rows[13].difference), '+0:40.05')
        self.assertEqual(signed_time(-2403), '-0:40.05')
        self.assertEqual(signed_time(0), '0:00.00')

    def test_sum_keeps_individual_records_but_never_splices_incompatible_routes(self):
        left, right = recorded(LEFT), recorded(RIGHT)
        right.campaign.levels[3].ticks -= 8
        board = Records([right, left])
        self.assertEqual((board.best[6], board.best[7]), (10964, 13174))
        self.assertEqual(board.pair, 25082)
        self.assertEqual(board.theoretical.ticks, left.ticks - 8)
        self.assertIsNone(board.theoretical.finish)
        self.assertIsNone(board.theoretical.split(6))
        self.assertEqual(board.theoretical.split(7), sum(LEFT[:7]) - 8)
        self.assertIs(board.target('sum'), board.theoretical)
        self.assertEqual(board.target('best').finish, left)
        self.assertEqual(board.target(right.victory.id).finish, right)

    def test_eligible_pool_includes_rank_six_and_honours_no_loads(self):
        runs = [finish(ticks=5000+n) for n in range(6)]
        sixth = runs[-1]
        sixth.campaign.levels[1].ticks -= 1
        sixth.campaign.levels[14].ticks += 1
        resumed = finish(loads=1)
        resumed.campaign.levels[1].ticks = 1
        partial = finish(partial=True)
        assisted = finish(assisted=True)
        missing = finish()
        del missing.campaign.levels[12]
        history = [*runs, resumed, partial, missing, assisted]
        board = Records(history, uninterrupted=True)
        self.assertEqual(board.runs, runs)
        self.assertIs(board.target(sixth.victory.id).finish, sixth)
        self.assertEqual(board.best[1], 59)
        self.assertIsNone(board.target(resumed.victory.id))
        self.assertIsNone(board.target('invalid'))
        self.assertEqual(Records(history).best[1], 1)
        for excluded in (partial, missing, assisted):
            with self.assertRaises(ValueError):
                Target.from_finish(excluded)
        empty = Records([partial, missing, assisted])
        self.assertIsNone(empty.target('sum'))
        self.assertIsNone(empty.target('best'))
        self.assertEqual(empty.best, {})

    def test_missing_or_unfinished_times_cannot_imply_a_lead(self):
        run = recorded(RIGHT).campaign
        target = Target.from_finish(recorded(LEFT))
        rows = list(splits(run, 8, target))
        self.assertEqual(rows[7].difference, 2403)
        self.assertIsNone(rows[8].elapsed)
        self.assertIsNone(rows[-1].difference)
        self.assertEqual(rows[-1].target, 147477)
        run.levels[5].ticks = 0
        self.assertTrue(all(r.difference is None for r in list(splits(run, 14, target))[4:]))
        run.partial = True
        self.assertTrue(all(r.elapsed is None for r in splits(run, 14, target)))

    def test_off_by_default_and_first_split_survives_a_load_or_immediate_cut(self):
        run = CampaignTimer()
        clock = Speedrun()
        self.assertIsNone(clock.hud(run, 1))
        clock.enabled = True
        self.assertEqual(clock.hud(run, 1), ('0:00.00', None))
        run.levels[1] = LevelStats(4226)
        clock.select(Records([recorded(LEFT)]), 'best')
        expected = ('L1 1:10.43', -1)
        self.assertEqual(clock.hud(run, 1, True), expected)
        self.assertEqual(clock.hud(CampaignTimer.from_record(run.to_record()), 2), expected)
        run.levels[2] = LevelStats(179)
        self.assertEqual(clock.hud(run, 2), expected)
        run.levels[2].ticks += 1
        self.assertEqual(clock.hud(run, 2), (format_time(4406), None))
        run.partial = True
        self.assertEqual(clock.hud(run, 2, True), ('L2 0:03.00', None))
        self.assertEqual(clock.hud(run, 2), ('Partial 1:13.43', None))

    def test_only_read_the_board_on_startup_when_a_comparison_is_requested(self):
        run = finish()
        with patch('pop2.hall_history.read_history', return_value=[run]) as read:
            Speedrun.from_preferences(Preferences())
            Speedrun.from_preferences(Preferences(speedrun_timer=True, speedrun_target='clock'))
            read.assert_not_called()
            options = Preferences(speedrun_timer=True, speedrun_target=run.victory.id)
            self.assertIs(Speedrun.from_preferences(options).target.finish, run)
            read.side_effect = ValueError('Bad history')
            clock = Speedrun.from_preferences(options)
            self.assertIsNone(clock.target)
            self.assertTrue(clock.enabled)
            self.assertEqual(clock.choice, run.victory.id)

    def test_a_late_switch_loads_the_requested_filtered_target_only_once(self):
        row = finish()
        with patch('pop2.hall_history.read_history', return_value=[row]) as read:
            clock = Speedrun.from_preferences(Preferences(speedrun_target=row.victory.id,
                                                         speedrun_no_loads=True))
            read.assert_not_called()
            clock.ensure_target()
            self.assertIs(clock.target.finish, row)
            clock.ensure_target()
            Speedrun(choice='clock').ensure_target()
            read.assert_called_once()
            clock = Speedrun(choice='missing')
            clock.ensure_target()
            self.assertIsNone(clock.target)
            self.assertEqual(clock.choice, 'missing')


class SpeedrunPageTests(unittest.TestCase):
    def setUp(self):
        self.menu = GameMenu(page='hall')
        self.runs = [finish(ticks=5000+n, day=n, loads=n % 2) for n in range(13)]
        self.hall = self.menu.hall_page = HallOfFamePage(history=self.runs)
        self.speed = self.hall.speed

    def click(self, key):
        boxes = dict(controls(self.hall))
        if self.speed.view:
            self.assertEqual(list(boxes), self.speed.controls)
        left, top, right, bottom = boxes[key]
        point = ((left + right) // 2, (top + bottom) // 2)
        self.assertEqual(self.menu.hit(*point), key)
        self.menu.hover(*point)
        return self.menu.click(*point)

    def test_open_from_first_row_and_reach_any_finish_with_keys_alone(self):
        self.menu.key('Up')
        self.assertEqual(self.hall.focus, 'speedrun')
        self.menu.key('Return')
        self.assertFalse(self.speed.clock.enabled)
        self.menu.key('Down')
        self.menu.key('Return')
        self.menu.key('Next')
        self.menu.key('Down')
        self.assertEqual(self.menu.key('space'), 'speedrun_update')
        self.assertEqual(self.speed.view, 'home')
        self.assertTrue(self.speed.clock.enabled)
        self.assertEqual(self.speed.clock.choice, self.runs[6].victory.id)
        self.menu.key('Return')
        self.assertEqual((self.speed.page, self.speed.focus), (1, 1))
        self.menu.key('End')
        self.assertEqual(self.speed.visible, self.runs[10:])
        self.menu.key('Escape')
        self.menu.key('Escape')
        self.assertFalse(self.speed.view)
        self.assertEqual(self.hall.focus, 'speedrun')
        self.assertEqual(self.menu.key('Escape'), 'hall_close')

    def test_setting_target_from_history_preserves_original_page_and_selected_finish(self):
        self.hall.show_tab('history', 1, 2)
        self.menu.key('Return')
        row = self.hall.detail
        self.assertTrue(row.campaign.loads)
        self.assertEqual(self.click('race'), 'speedrun_update')
        self.assertIs(self.speed.clock.target.finish, row)
        self.click('no_loads')
        self.assertIsNone(self.speed.clock.target)
        self.assertEqual(self.speed.clock.choice, row.victory.id)
        self.click('no_loads')
        self.assertIs(self.speed.clock.target.finish, row)
        self.click('back')
        self.assertEqual(self.hall.detail, row)
        self.click('back')
        self.assertEqual((self.hall.page, self.hall.focus), (1, 2))
        self.hall.open_detail(finish(assisted=True))
        self.assertNotIn('race', dict(controls(self.hall)))
        self.assertNotIn('race', self.hall.controls)

    def test_compare_two_finishes_without_changing_the_active_target(self):
        self.speed.open(self.runs, selected=self.runs[3])
        self.speed.back()
        original = self.speed.clock.target
        self.click(0)
        self.click('levels')
        self.assertEqual(self.click('compare'), 'changed')
        self.assertNotIn('clock', self.speed.controls)
        self.assertEqual(self.speed.candidates, self.runs[1:])
        self.click('next')
        self.assertEqual(self.click(0), 'changed')
        self.assertIs(self.speed.comparison.finish, self.runs[6])
        self.assertIsNone(self.speed.times[5].difference)
        self.click('second')
        self.assertEqual(self.speed.times[-1].difference, -6)
        self.menu.key('Escape')
        self.assertEqual((self.speed.view, self.speed.page, self.speed.focus), ('targets', 1, 0))
        self.click('best')
        self.assertIs(self.speed.comparison.finish, self.runs[1])
        self.click('back')
        self.click('sum')
        self.assertIsNone(self.speed.comparison.finish)
        self.click('back')
        self.click('back')
        self.assertTrue(self.hall.levels)
        self.assertEqual(self.hall.focus, 'compare')
        self.assertFalse(self.speed.view)
        self.assertIsNone(self.speed.reviewing)
        self.assertIs(self.speed.clock.target, original)
        self.assertEqual(self.speed.clock.choice, original.finish.victory.id)

    def test_comparison_respects_the_hall_filter_and_needs_two_ranked_finishes(self):
        self.hall.uninterrupted = True
        self.click(1)
        self.click('levels')
        self.click('compare')
        self.assertIs(self.speed.reviewing, self.runs[2])
        self.assertEqual(self.speed.candidates, [self.runs[0], *self.runs[4::2]])
        self.menu.key('Return')
        self.assertIs(self.speed.comparison.finish, self.runs[0])
        self.assertFalse(self.speed.clock.enabled)
        self.menu.key('Escape')
        self.menu.key('Escape')
        self.hall.history = self.runs[:2]
        self.hall.index_history()
        self.hall.open_detail(self.runs[0])
        self.assertNotIn('compare', dict(controls(self.hall)))
        self.hall.uninterrupted = False
        self.assertIn('compare', dict(controls(self.hall)))
        self.hall.open_detail(finish(partial=True))
        self.assertNotIn('compare', self.hall.controls)

    def test_all_subpages_have_matching_mouse_targets_and_do_not_page_the_underlying_history(self):
        self.hall.show_tab('history', 1)
        self.click('speedrun')
        self.click('timer')
        self.click('target')
        self.click('next')
        self.click('next')
        self.click('prev')
        self.click(2)
        self.assertIs(self.speed.clock.target.finish, self.runs[7])
        self.click('target')
        self.click('sum')
        self.assertIsNone(self.speed.clock.target.finish)
        self.click('splits')
        self.click('second')
        self.assertEqual(self.speed.times[0].level, 8)
        self.assertTrue(self.hall.turn_page(-1))
        self.assertEqual(self.speed.times[0].level, 1)
        self.click('back')
        self.click('bests')
        self.assertFalse(self.hall.turn_page(1))
        self.click('back')
        self.click('target')
        self.click('clock')
        self.assertIsNone(self.speed.clock.target)
        self.click('back')
        self.assertEqual((self.hall.tab, self.hall.page), ('history', 1))

    def test_practice_defaults_to_all_previous_mega_potions_and_keeps_manual_changes(self):
        self.click('speedrun')
        self.click('practice')
        for level, life in enumerate((3, 3, 3, 5, 6, 8, 9, 11, 12, 12, 12, 12, 12, 12), 1):
            with self.subTest(level=level):
                self.click(level)
                self.assertEqual(self.speed.options.life, life)
        self.click('more')
        self.assertEqual(self.speed.options.life, 1)
        self.click(7)
        self.click('less')
        self.click('less')
        self.click('entry')
        self.click('skip')
        self.click(7)
        self.assertEqual(self.speed.options.life, 7)
        self.click(6)
        self.click('paired')
        self.assertEqual(self.speed.options.life, 8)
        self.assertFalse(self.speed.options.skip)

    def test_show_only_matching_practice_times_before_starting(self):
        self.click('speedrun')
        self.click('timer')
        self.click('practice')
        self.assertEqual(self.speed.practice_times, [('Target', 60)])
        self.click(6)
        opts = self.speed.options
        self.assertEqual(self.speed.practice_times, [])
        self.speed.log.best[opts.category(1)] = 100
        self.speed.log.best[opts.category(2)] = 140
        self.assertEqual(self.speed.practice_times, [('Left best', 100), ('Right best', 140)])
        self.click('paired')
        self.assertEqual(self.speed.practice_times, [('Target', 120)])
        self.speed.log.best[self.speed.options] = 125
        self.assertEqual(self.speed.practice_times, [('Target', 120), ('Session best', 125)])
        self.click('skip')
        self.assertEqual(self.speed.practice_times, [('Target', 120)])
        self.click(7)
        self.speed.log.best[self.speed.options] = 110
        self.assertEqual(self.speed.practice_times, [('Session best', 110)])
        self.click('entry')
        self.assertEqual(self.speed.practice_times, [])
        self.click(10)
        self.assertEqual(self.speed.options.life, 12)
        self.speed.log.best[self.speed.options] = 130
        self.click('less')
        self.assertEqual(self.speed.practice_times, [('Target', 60)])
        self.speed.clock.enabled = False
        self.assertEqual(self.speed.practice_times, [])

    def test_home_and_end_do_not_focus_a_missing_row_in_an_empty_target_list(self):
        self.hall.history = [finish(loads=1)]
        self.hall.index_history()
        self.click('speedrun')
        self.click('no_loads')
        self.click('target')
        for key in ('Home', 'End', 'Next', 'Prior'):
            self.menu.key(key)
            self.assertEqual(self.speed.focus, 'best')
        self.assertEqual(self.menu.key('Return'), 'speedrun_update')
        self.assertIsNone(self.speed.clock.target)

    def test_available_before_the_first_finish_without_interfering_with_name_entry(self):
        self.hall.history.clear()
        self.hall.index_history()
        self.hall.show_tab('best')
        self.menu.key('s')
        self.click('target')
        self.click('best')
        self.assertTrue(self.speed.clock.enabled)
        self.assertIsNone(self.speed.clock.target)
        self.click('back')
        self.menu.hall_page = HallOfFamePage(position=0)
        self.menu.key('s', char='s')
        self.assertEqual(self.menu.hall_page.draft, 's')
        self.assertFalse(self.menu.hall_page.speed.view)
