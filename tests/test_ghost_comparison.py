"""Paired replay timing, independent of the window, audio device and assets."""

from dataclasses import replace
import unittest
from unittest.mock import Mock, patch

from pop2.ghost_comparison import Comparison, Crossing, Stretch, shared_passages
from pop2.ghost_pose import LOADED, RETRY
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_ghost_track import pose, segment


def track(*rooms):
    recording = Track()
    segment(recording, 1, [pose(r) if isinstance(r, int) else r for r in rooms])
    return recording


class AnalysisTests(unittest.TestCase):
    def test_skip_identical_fight_but_keep_the_original_measurement_and_pre_roll(self):
        a = track(*([pose(1, 6, seed=10)] * 90), 1, 2)
        b = track(*([pose(1, 6, seed=20, world_frame=7)] * 90), pose(1, action=2), 1, 1, 2)
        pair = Comparison(a, b)
        span, = pair.analyse(1).highlights
        cue = pair.cue(span)
        self.assertEqual(span.start, (0, 0))
        self.assertEqual(cue, ((540, 540), (545, 555)))
        self.assertEqual(cue.change, span.change)
        self.assertEqual(replace(pair, highlight=cue).start(1), 360)
        self.assertEqual(pair.cue(Stretch(Crossing(0, 0), Crossing(6, 12))).start, (0, 0))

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


class ComparisonPlayerTests(unittest.TestCase):
    def setUp(self):
        self.a = track(pose(1, 6), 1, 2, 2)
        self.b = track(1, 1, 2)
        self.view = RouteViewer(self.a, None, comparison=Comparison(self.a, self.b))
        self.addCleanup(self.view.close)

    def test_step_forward_and_back_includes_the_other_players_intermediate_poses(self):
        v = self.view
        for expected in [5, 6, 10, 11, 15, 16, 21]:
            v.step(1)
            self.assertEqual(v.position, expected)
            self.assertFalse(v.playing)
        for expected in [15, 11, 10, 6, 5, 0, 0]:
            v.step(-1)
            self.assertEqual(v.position, expected)

    def test_steps_ignore_invisible_poses_but_keep_the_exact_instant_of_rejoining(self):
        a = track(pose(1, 6), pose(1, 6), pose(2, 6))
        b = track(3, 3, 3, 2)
        pair = Comparison(a, b)
        self.assertEqual(pair.interval(0), (0, 6))
        self.assertEqual(pair.interval(9), (6, 12))
        self.assertEqual(pair.interval(12), (12, 15))
        self.assertEqual(pair.interval(15), (15, 18))
        self.assertEqual(pair.interval(17), (15, 18))

    def test_step_reaches_the_other_finish_even_if_the_rival_was_out_of_view(self):
        a, b = track(pose(1, 6), 1), track(2)
        pair = Comparison(a, b)
        self.assertEqual(pair.interval(4), (0, 5))
        self.assertEqual(pair.interval(5), (5, 6))
        self.assertEqual(pair.read(a.levels[1], 5, pair.analyse(1)).status, 'Finished')

    def test_swap_retains_speed_pause_and_source_including_an_already_finished_target(self):
        v = self.view
        v.seek(18)
        v.activate('play')
        v.activate('rate')
        v.activate('swap')
        self.assertIs(v.track, self.b)
        self.assertEqual((v.position, v.total, v.rate, v.playing), (15, 15, 2, False))
        self.assertEqual(v.visits, [0, 10])
        self.assertIs(v.preview.reader.track, self.b)
        v.activate('swap')
        self.assertEqual((v.position, v.total, v.visits), (18, 21, [0, 11]))
        v.seek(8.25)
        v.activate('play')
        v.activate('swap')
        self.assertEqual((v.position, v.playing, v.rate), (8.25, True, 2))
        self.assertIs(v.comparison.target, self.a)

    def test_disabled_audio_silent_prefix_and_switching_to_a_recording_with_sound(self):
        from pop2.ghost_sound import MIXED, START
        v = self.view
        source = Mock(music_source='mac', music_enabled=True, sound_enabled=True, volume_levels={})
        bank = source.practice_audio.return_value
        bank.speaker = False
        self.b.levels[1].stage.sounds = [(0, ((START, 10, MIXED),))]
        v.listen(source)
        v.advance(1)
        source.practice_audio.assert_not_called()
        v.activate('swap')
        v.advance(2)
        source.practice_audio.assert_called_once_with()
        bank.playback.play_effect.assert_called_once_with(10)
        v.activate('sync')
        v.advance(2.01)
        bank.close.assert_not_called()
        v.activate('swap')
        v.close()
        bank.close.assert_called_once_with()
        self.assertIsNone(v.sound)

    def test_swap_stops_the_old_cues_and_keeps_one_private_mixer_bank(self):
        from pop2.ghost_sound import MIXED, START
        v = self.view
        source = Mock(music_source='mac', music_enabled=True, sound_enabled=True, volume_levels={})
        bank = source.practice_audio.return_value
        bank.speaker = False
        for sound, part in ((10, self.a.levels[1]), (11, self.b.levels[1])):
            part.stage.sounds = [(0, ((START, sound, MIXED),))]
        v.listen(source)
        v.advance(1)
        bank.playback.play_effect.assert_called_once_with(10)
        v.activate('play')
        v.activate('swap')
        source.sound_enabled = False
        v.advance(2)
        bank.reset.assert_called_once_with()
        bank.copy_settings.assert_called_once_with(source)
        self.assertEqual(bank.playback.play_effect.call_count, 1)
        source.sound_enabled = True
        v.activate('play')
        self.assertEqual([c.args[0] for c in bank.playback.play_effect.call_args_list], [10, 11])
        v.activate('swap')
        v.advance(3)
        self.assertEqual([c.args[0] for c in bank.playback.play_effect.call_args_list], [10, 11, 10])
        source.practice_audio.assert_called_once_with()
        bank.close.assert_not_called()
        v.close()
        bank.close.assert_called_once_with()

    def test_ambient_override_follows_the_angle_and_discards_a_late_thumbnail(self):
        from concurrent.futures import Future

        v = self.view
        v.activate('rate')
        v.advance(1)
        v.advance(1.05)
        clock = v.position, v.last, v.playing, v.rate
        v.sound = Mock()
        preview = v.preview
        with patch('pop2.ghost_preview.ThreadPoolExecutor') as pool:
            submit = pool.return_value.submit
            submit.side_effect = lambda *args: Future()
            v.hover(98)
            reader, target, job = preview.reader, preview.target, preview.job
            self.assertIsNone(reader.ambience)
            v.cycle_ambience()
            self.assertIs(v.ambience, True)
            self.assertIs(preview.reader.ambience, True)
            self.assertIsNone(reader.ambience)
            self.assertEqual(preview.target, target)
            self.assertEqual((v.position, v.last, v.playing, v.rate), clock)
            self.assertFalse(v.sound.mock_calls)
            job.set_result(object())
            preview.poll()
            self.assertFalse(preview.cache)
            self.assertEqual(submit.call_count, 2)
            preview.job.set_result(object())
            preview.poll()
            self.assertIs(preview.shown, preview.target)
            v.activate('swap')
            self.assertIs(preview.reader.ambience, True)
            v.activate('sync')
            self.assertIs(preview.reader.ambience, True)
            v.cycle_ambience()
            self.assertIs(preview.reader.ambience, False)
            v.activate('swap')
            self.assertIs(v.ambience, False)
            v.cycle_ambience()
            self.assertIsNone(v.ambience)
            self.assertIsNone(preview.reader.ambience)
            self.assertEqual(pool.call_count, 1)

    def test_an_old_thumbnail_cannot_replace_the_new_angle_and_worker_is_reused(self):
        from concurrent.futures import Future
        v = self.view
        preview = v.preview
        with patch('pop2.ghost_preview.ThreadPoolExecutor') as pool:
            submit = pool.return_value.submit
            submit.side_effect = lambda *args: Future()
            v.hover(98)
            old = preview.reader
            job = preview.job
            v.hover(122)
            # Same primary pose, but now a different rival pose.
            self.assertEqual(preview.target.tick, 5)
            self.assertNotEqual(preview.reading.sample, preview.target.sample)
            v.activate('swap')
            v.hover(1)
            self.assertIsNot(old, preview.reader)
            self.assertIs(preview.reader.track, self.b)
            job.set_result(object())
            preview.poll()
            self.assertFalse(preview.cache)
            self.assertIsNone(preview.shown)
            self.assertEqual(submit.call_count, 2)
            self.assertEqual(pool.call_count, 1)
            preview.job.set_result(object())
            preview.poll()
            self.assertTrue(preview.cache)
            v.activate('sync')
            self.assertFalse(preview.cache)
            self.assertEqual(preview.reader.comparison.sync, 'level')
