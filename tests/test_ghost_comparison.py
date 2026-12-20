"""Paired replay timing, independent of the window, audio device and assets."""

from dataclasses import replace
import unittest

from pop2.ghost_comparison import Comparison, Crossing, Stretch, shared_passages
from pop2.ghost_pose import LOADED, RETRY
from pop2.ghost_track import Track
from tests.test_ghost_track import pose, segment


def track(*rooms):
    recording = Track()
    segment(recording, 1, [pose(r) if isinstance(r, int) else r for r in rooms])
    return recording


class AnalysisTests(unittest.TestCase):
    def test_equal_level_still_shows_earliest_loss_and_gain_at_actual_ticks(self):
        a = track(1, pose(1, 6), 2, 3, 3, 4)
        b = track(1, 2, pose(2, 6), 3, 4, 4)
        review = Comparison(a, b)
        analysis = review.analyse(1)
        self.assertEqual(analysis.points, ((0, 0), (11, 5), (16, 16), (26, 21), (31, 31)))
        self.assertEqual(analysis.whole.change, 0)
        self.assertEqual([s.change for s in analysis.highlights], [6, -6])
        self.assertEqual(analysis.highlights[0].start, Crossing(0, 0))
        self.assertEqual(analysis.highlights[1].start, Crossing(11, 5))
        self.assertEqual(Comparison(a, a).analyse(1).highlights, ())
        self.assertEqual([s.change for s in review.swap().analyse(1).highlights], [6, -6])

    def test_ambiguous_orders_and_other_approaches_are_not_checkpoints(self):
        # Both enter 3 from 2 and 5 from 4, but in opposite orders.
        a = track(1, 2, 3, 4, 5, 6, 7)
        b = track(1, 4, 5, 2, 3, 6, 7)
        for first, second in ((a, b), (b, a)):
            points = list(shared_passages(first.levels[1], second.levels[1]))
            self.assertEqual(points, [(30, 30)])

    def test_visits_include_retries_and_loads_without_mistaking_them_for_progress(self):
        for flag in (RETRY, LOADED):
            a = track(1, 2, pose(2, flags=flag), 3, 2, 3, 4)
            b = track(1, 2, 3, 2, 3, 4)
            levels = Comparison(a, b).analyse(1)
            self.assertEqual(levels.points, ((0, 0), (5, 5), (15, 10), (25, 20), (30, 25), (35, 30)))
            self.assertEqual(levels.highlights, (((5, 5), (15, 10)),))
            self.assertIsNone(Comparison(a, b).read(a.levels[1], 15, levels).pose)
            both = Comparison(a, a).analyse(1)
            self.assertNotIn((10, 10), both.points)

    def test_different_ruins_routes_charge_the_detour_through_seven_once(self):
        a, b = Track(), Track()
        segment(a, 6, [pose(1), pose(2)])
        segment(b, 6, [pose(1), pose(2), pose(3)])
        segment(a, 7, [pose(1), pose(2), pose(3), pose(4)], entry=2)
        segment(b, 7, [pose(1)])
        c = Comparison(a, b)
        levels = c.analyse(6)
        self.assertEqual(levels, c.analyse(7))
        self.assertEqual(levels.levels, (6, 7))
        self.assertEqual(levels.points, ((0, 0), (5, 5), (30, 20)))
        self.assertEqual(levels.highlights[0].change, 10)
        self.assertEqual(c.swap().analyse(7).highlights[0].change, -10)
        self.assertEqual(c.cycle().read(a.levels[7], 10, levels), (None, 'Other route', None))
        self.assertEqual(Comparison(b, b).analyse(7).levels, (7,))


class ComparisonClockTests(unittest.TestCase):
    def test_same_level_and_visit_only_without_training_lead(self):
        a, b = track(1, 2, 1), track(1, 2, 2)
        c = Comparison(a, b, style='ice', opacity=35)
        self.assertEqual(c.read(a.levels[1], 5, c.analyse(1)).pose, pose(2))
        self.assertEqual(c.read(a.levels[1], 10, c.analyse(1)), (None, 'Apart', 0))
        self.assertEqual(c.swap().swap(), c)
        b.levels[1].layout += 1
        self.assertIsNone(c.read(a.levels[1], 0, c.analyse(1)).pose)

    def test_campaign_and_level_offsets_with_a_shorter_rival(self):
        a, b = track(1), track(1, 1)
        part = segment(a, 2, [pose(2), pose(2), pose(2), pose(2)])
        segment(b, 2, [pose(2), pose(2)])
        c = Comparison(a, b)
        analysis = c.analyse(2)
        self.assertEqual(c.read(part, 5, analysis), (None, 'Apart', -5))
        self.assertEqual(c.read(part, 10, analysis), (pose(2), 'Together', -5))
        self.assertEqual(c.read(part, 20, analysis), (None, 'Finished', -5))
        by_level = c.cycle()
        self.assertEqual(by_level.read(part, 5, analysis), (pose(2), 'Together', 0))
        self.assertEqual(by_level.position(part, 6.5), 11.5)
        self.assertEqual(by_level.swap().position(b.levels[2], 11.5), 6.5)
        self.assertEqual(by_level.position(part, 19), 19)
        self.assertEqual(by_level.cycle(), c)

    def test_mark_aligns_the_selected_passage_and_starts_three_seconds_before_it(self):
        a, b = track(*([1] * 44), 2, 2, 3), track(*([1] * 42), 2, 3, 3)
        c = Comparison(a, b)
        analysis = c.analyse(1)
        spot = Stretch(Crossing(220, 210), Crossing(230, 215))
        marked = replace(c, sync='mark', highlight=spot)
        self.assertEqual(marked.start(1), 40)
        self.assertEqual(marked.swap().start(1), 30)
        self.assertEqual(marked.read(a.levels[1], 0, analysis), (None, 'Waiting', None))
        self.assertEqual(marked.read(a.levels[1], 220, analysis), (pose(2), 'Together', 0))
        self.assertEqual(marked.read(a.levels[1], 230, analysis), (pose(3), 'Together', 5))
        self.assertEqual(marked.swap().highlight.change, -5)
        self.assertEqual(marked.cycle().cycle().cycle(), marked)
