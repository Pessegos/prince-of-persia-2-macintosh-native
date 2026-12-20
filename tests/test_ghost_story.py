"""Rebuild untimed story breaks from existing Hall recordings, without game files."""

import unittest
from unittest.mock import Mock, call

from pop2.ghost_comparison import Comparison
from pop2.ghost_pose import DIED, LOADED, RETRY, Entrance
from pop2.ghost_sound import MIXED, START, Soundtrack
from pop2.ghost_story import story_cues
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_ghost_track import pose, segment


def cues(track):
    return [(tick, chapter.program) for tick, chapter in story_cues(track)]


class StoryCuesTests(unittest.TestCase):
    def test_scenes_between_consecutive_levels_and_the_ending(self):
        track = Track()
        for n in range(1, 15):
            segment(track, n, [pose(0), pose(1)])
        self.assertEqual(cues(track), [
            (10, 'ending.json'), (30, 'discovery.json'), (40, 'tree-1.json'),
            (50, 'carpet.json'), (90, 'temple.json'), (130, 'tower.json'), (140, 'happy.json')])
        partial = Track()
        for n in (1, 3, 5, 9, 13):
            segment(partial, n, [pose(0)])
        self.assertEqual(cues(partial), [])

    def test_first_warning_on_restart_or_exit_but_not_on_load(self):
        for reason in (RETRY | DIED, RETRY, LOADED):
            with self.subTest(reason=reason):
                track = Track()
                part = segment(track, 4, [pose(0, 6), pose(1, flags=reason), pose(1, flags=RETRY)])
                part.entrance = Entrance(minutes=75, remaining=719)
                segment(track, 5, [pose(2)]).entrance = Entrance(minutes=75, remaining=719, stage=0)
                self.assertEqual(cues(track), [(11 if reason == LOADED else 6, 'tree-1.json')])
        track = Track()
        segment(track, 4, [pose(2, flags=LOADED), pose(2)])
        segment(track, 5, [pose(2)])
        self.assertEqual(cues(track), [(10, 'tree-1.json')])

    def test_tree_reminders_follow_clock_frames_and_the_recorded_next_stage(self):
        track = Track()
        part = segment(track, 7, [pose(3, 6), pose(3, flags=RETRY), pose(3, 6),
                                  pose(3, flags=RETRY), pose(1, flags=RETRY)])
        part.entrance = Entrance(minutes=64, remaining=3, stage=0)
        segment(track, 8, [pose(0)]).entrance = Entrance(minutes=63, remaining=717, stage=1)
        segment(track, 9, [pose(0)]).entrance = Entrance(minutes=54, remaining=87, stage=2)
        self.assertEqual(cues(track), [(17, 'tree-2.json'), (32, 'tree-3.json')])

    def test_vision_and_spell_belong_to_the_transition_not_a_room_visit(self):
        track = Track()
        fall = pose(8, action=185, sequence=237)
        wake = pose(8, action=185, sequence=231)
        segment(track, 8, [pose(8), fall, wake, wake, fall, wake._replace(flags=LOADED),
                           fall, wake, pose(8)])
        en_garde = pose(3, sequence=55)
        segment(track, 14, [pose(1), pose(0), en_garde, pose(1), en_garde._replace(flags=RETRY),
                            pose(1, 6), en_garde])
        self.assertEqual(cues(track), [(10, 'throne.json'), (35, 'throne.json'),
                                      (76, 'final_spell.json'), (81, 'happy.json')])


class StoryPlayerTests(unittest.TestCase):
    def viewer(self, *, story=True, comparison=False):
        run = Track()
        segment(run, 1, [pose(1)] * 60)
        segment(run, 2, [pose(2)] * 55)
        segment(run, 14, [pose(1), pose(3, sequence=55), pose(3)])
        pair = None
        if comparison:
            target = Track()
            segment(target, 1, [pose(1)] * 30)
            segment(target, 2, [pose(2)] * 60)
            segment(target, 14, [pose(1)] * 10)
            pair = Comparison(run, target)
        viewer = RouteViewer(run, None, comparison=pair, story=story)
        self.addCleanup(viewer.close)
        return viewer

    def test_exact_boundary_and_first_sound_once_even_when_a_refresh_passes_the_cut(self):
        for rate in (.5, 1, 2, 4):
            with self.subTest(rate=rate):
                view = self.viewer()
                view.rate = rate
                view.track.levels[1].stage.sounds = [(59, ((START, 1, MIXED),))]
                view.track.levels[2].stage.sounds = [(0, ((START, 2, MIXED),))]
                engine = Mock(speaker=False)
                view.sound = Soundtrack(view.track, engine)
                view.seek(295)
                view.advance(30)
                self.assertEqual(view.advance(30.25).key, 'voyage')
                self.assertEqual(view.position, 300)
                self.assertFalse(view.playing)
                self.assertIsNone(view.last)
                engine.reset.assert_called_once_with()
                tempo = {} if rate == 1 else {'tempo': rate}
                self.assertEqual(engine.playback.play_effect.call_args_list, [call(1, **tempo)])
                self.assertIsNone(view.advance(50))
                self.assertEqual(view.position, 300)
                view.activate('play')
                self.assertIsNone(view.advance(60))
                self.assertEqual(view.position, 300)
                self.assertEqual(engine.playback.play_effect.call_args_list,
                                 [call(1, **tempo), call(2, **tempo)])
                self.assertEqual(view.rate, rate)

    def test_manual_navigation_is_direct_and_rewinding_lets_the_same_film_play_again(self):
        view = self.viewer()
        view.advance(1)
        view.jump(1, levels=True)
        self.assertEqual(view.position, 300)
        self.assertIsNone(view.advance(20))
        self.assertIsNone(view.advance(21))
        for _ in range(2):
            view.seek(270)
            view.playing = True
            view.advance(22)
            self.assertEqual(view.advance(22.5).key, 'voyage')
        view.step(-1)
        self.assertEqual(view.position, 295)
        view.step(1)
        self.assertEqual(view.position, 300)
        self.assertFalse(view.playing)
        self.assertIsNone(view.advance(60))

    def test_take_the_first_crossed_scene_and_the_ending_once(self):
        view = self.viewer()
        view.advance(1)
        for now, expected, tick in ((2, 'voyage', 300), (4, 'spell', 580), (6, 'happy', 590)):
            if not view.playing:
                view.activate('play')
                view.advance(now)
            self.assertEqual(view.advance(now + 60).key, expected)
            self.assertEqual(view.position, tick)
            self.assertFalse(view.playing)
        self.assertEqual(view.position, view.total)
        view.activate('play')
        self.assertTrue(view.playing)
        self.assertEqual(view.position, 0)

    def test_follow_the_solid_camera_only_and_ignore_cuts_in_the_reel_or_practice(self):
        view = self.viewer(comparison=True)
        view.advance(1)
        self.assertIsNone(view.advance(4))
        view.seek(140)
        view.activate('swap')
        view.advance(5)
        self.assertEqual(view.advance(6).key, 'voyage')
        self.assertEqual(view.position, 150)
        view.watch_highlights()
        for second in range(10, 110, 10):
            self.assertIsNone(view.advance(second))
        self.assertFalse(view.playing)
        self.assertEqual(view.position, view.total)
        trial = self.viewer(story=False)
        trial.advance(1)
        self.assertIsNone(trial.advance(20))
        self.assertEqual(trial.position, trial.total)
