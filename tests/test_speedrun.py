"""Split arithmetic against the published pair of early campaign replays."""

import unittest

from pop2.campaign_timer import CampaignTimer, LevelStats, format_time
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
