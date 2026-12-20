"""Rebuild untimed story breaks from existing Hall recordings, without game files."""

import unittest
from unittest.mock import Mock, call

from pop2.ghost_comparison import Comparison
from pop2.ghost_pose import DIED, LOADED, MIRROR, RETRY, Entrance
from pop2.ghost_sound import MIXED, MUSIC, SILENCE, START, Soundtrack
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

    def test_vision_uses_the_collapse_facing_and_anchor_instead_of_the_wake_pose(self):
        for flags, variant in ((0, -1), (MIRROR, 0)):
            with self.subTest(flags=flags):
                run = Track()
                segment(run, 8, [pose(8, action=185, sequence=237, flags=flags, target_x=277,
                                      row=2, current_y=-3), pose(8, sequence=231, flags=flags ^ MIRROR)])
                view = RouteViewer(run, None, story=True)
                self.addCleanup(view.close)
                view.advance(0)
                chapter = view.advance(1)
                self.assertEqual(chapter.key, 'vision')
                options = view.scene_options(chapter)
                self.assertEqual((options['variant'], options['prince']), (variant, (484, 343)))
                self.assertFalse(options['ambience']())
                view.cycle_ambience()
                self.assertTrue(options['ambience']())

    def test_meteor_does_not_repeat_if_already_seen_on_foot_during_this_attempt(self):
        for visit, meteor in (([], True), ([pose(1)] * 12, True), ([pose(1)] * 13, False),
                              ([pose(1)] * 13 + [pose(2, flags=RETRY)], True)):
            with self.subTest(samples=len(visit)):
                run = Track()
                segment(run, 9, [pose(0), *visit, pose(2)])
                segment(run, 10, [pose(0)])
                view = RouteViewer(run, None, story=True)
                self.addCleanup(view.close)
                view.cycle_ambience()
                view.advance(0)
                chapter = view.advance(2)
                self.assertEqual(chapter.key, 'horse')
                self.assertEqual(view.scene_options(chapter)['horse_meteor'], meteor)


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

    def test_cutscenes_off_still_plays_the_opening_sound_exactly_once_at_each_rate(self):
        for rate in (.5, 1, 2, 4):
            with self.subTest(rate=rate):
                view = self.viewer()
                view.cutscenes = False
                view.rate = rate
                view.track.levels[2].stage.sounds = [(0, ((START, 2, MIXED),))]
                engine = Mock(speaker=False)
                view.sound = Soundtrack(view.track, engine, scenes=view.stories[view.track])
                view.seek(295)
                view.advance(30)
                self.assertIsNone(view.advance(30.25))
                self.assertGreater(view.position, 300)
                self.assertIsNone(view.advance(30.3))
                tempo = {} if rate == 1 else {'tempo': rate}
                engine.playback.play_effect.assert_called_once_with(2, **tempo)
                self.assertTrue(view.playing)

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

    def test_only_the_current_song_carries_into_the_vision_and_never_restarts_on_waking(self):
        run = Track()
        part = segment(run, 8, [pose(0), pose(8, flags=RETRY), pose(8, 6, action=185, sequence=237),
                                pose(8, sequence=231), pose(8)])
        part.stage.sounds = [(0, ((MUSIC, 180, 0),)), (2, ((MUSIC, 181, 24),)), (3, ((SILENCE, 0, 0),))]
        view = RouteViewer(run, None, story=True)
        self.addCleanup(view.close)
        audio = Mock(speaker=False)
        view.sound = Soundtrack(run, audio, scenes=view.stories[run])
        self.assertIsNone(view.sound.song_before(9))
        view.seek(10)
        view.advance(10)
        audio.playback.play.assert_called_once_with('music', 181, offset=.4)
        chapter = view.advance(11)
        self.assertEqual(view.scene_options(chapter)['carry'], (181, .5))
        view.activate('play')
        view.advance(12)
        audio.playback.play.assert_called_once_with('music', 181, offset=.4)
        self.assertIsNone(view.sound.song_before(17))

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

    def test_cutscenes_off_keeps_both_clocks_moving_without_replaying_skipped_scenes(self):
        view = self.viewer(comparison=True)
        view.cutscenes = False
        view.rate = 4
        view.advance(10)
        self.assertIsNone(view.advance(11.5))
        self.assertEqual(view.position, 360)
        view.cutscenes = True
        self.assertIsNone(view.advance(11.75))
        self.assertEqual(view.position, 420)
        self.assertEqual(view.advance(13).key, 'spell')
        view.cutscenes = False
        view.activate('swap')
        view.activate('play')
        view.seek(0)
        view.advance(14)
        self.assertIsNone(view.advance(17))
        self.assertEqual(view.position, view.total)
        self.assertFalse(view.playing)
        view.cutscenes = True
        view.activate('play')
        view.advance(20)
        self.assertEqual(view.advance(21).key, 'voyage')
        self.assertEqual(view.position, 150)

    def test_clicking_finish_in_a_short_level_starts_after_the_spell_and_keeps_the_ending(self):
        view = self.viewer()
        view.seek(view.total)
        view.show_moment(view.highlights.moments[-1], play=True)
        self.assertTrue(view.playing)
        self.assertEqual(view.position, 580)
        view.advance(10)
        self.assertEqual(view.advance(11).key, 'happy')

    def test_follow_the_solid_camera_only_and_ignore_cuts_in_the_reel_or_practice(self):
        from pop2.ghost_highlight_menu import HighlightMenu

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
        trial.toggle_cutscenes()
        self.assertFalse(trial.cutscenes)
        self.assertNotIn('cutscenes', HighlightMenu(trial).controls)
        trial.playing = True
        trial.advance(1)
        self.assertIsNone(trial.advance(20))
        self.assertEqual(trial.position, trial.total)
