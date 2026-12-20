"""Audio for Watch route, using synthetic cue metadata and isolated clocks."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, call, patch

from pop2.audio import AudioEngine, SURF_CUE
from pop2.ghost_pose import LOADED, RETRY
from pop2.ghost_sound import AMBIENT, BAT, HOLD, MIXED, MUSIC, RELEASE, SILENCE, START, STOP, Soundtrack
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_audio import TimedPlayback
from tests.test_ghost_track import pose, segment


class PlayedTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        cues = {n: dict(mode=1, priority=80, duration=1, file=f'{n}.wav', kind='pcm')
                for n in (10, 11, 17, 26, 31, 41, 65, SURF_CUE)}
        cues[41]['kind'] = 'midi'
        manifest = dict(schema=1, cues=cues, death_cues=[], level_one={'bank': 0, 'groups': [0] * 960}, ambient=[])
        Path(directory.name, 'manifest.json').write_text(json.dumps(manifest))
        self.audio = AudioEngine(directory.name, TimedPlayback(cues))

    def test_only_the_sounds_that_survive_mixing_are_recorded(self):
        engine = self.audio
        engine.playback.play_ambient = Mock()
        engine.play_ambient('bat', -.625)
        for cue in (11, 10, 10, 26, 65):
            engine.add_sound(cue)
        engine.flush()
        self.assertEqual(engine.played.take(engine, first=True),
                         [(BAT, 0, -625), (START, 10, MIXED), (START, 26, MIXED)])
        self.assertFalse(engine.played.take(engine, first=False))
        engine.stop_sound(10)
        engine.flush()
        self.assertEqual(engine.played.take(engine, first=False), [(STOP, 10, 0)])
        engine.play_ambient('bat', -.4)
        engine.reset()
        engine.flush()
        self.assertFalse(engine.played.take(engine, first=True))

    def test_entry_remembers_music_position_and_surf_but_no_old_steps(self):
        engine = self.audio
        with patch('pop2.audio.time.monotonic', return_value=100):
            engine.add_sound(SURF_CUE)
            engine.add_song(41, ambient=True)
            engine.flush()
        engine.flush()
        with patch('pop2.ghost_sound.time.monotonic', return_value=101.5):
            self.assertEqual(engine.played.take(engine, first=True),
                             [(START, SURF_CUE, MIXED), (AMBIENT, 41, 90)])
        engine.set_music_enabled(False)
        self.assertEqual(engine.played.take(engine, first=False), [(SILENCE, 0, 0)])

    def test_moving_gate_is_started_then_sustained_and_released(self):
        engine = self.audio
        engine.playback.sustain_gate = Mock()
        engine.playback.release_gate = Mock()
        for kind in (START, HOLD):
            engine.add_sound(17)
            engine.flush()
            self.assertEqual(engine.played.take(engine, first=False), [(kind, 17, 1)])
        engine.drain(Mock(sound_events=[]), gate_events=())
        engine.flush()
        self.assertEqual(engine.played.take(engine, first=False), [(RELEASE, 0, 1)])


class SoundtrackTests(unittest.TestCase):
    def setUp(self):
        track = Track()
        section = segment(track, 2, [pose(1), pose(1, 6), pose(2), pose(1, flags=RETRY),
                                     pose(1), pose(2), pose(2, flags=LOADED), pose(3)])
        section.stage.sounds = [(0, ((AMBIENT, 41, 60), (START, SURF_CUE, MIXED))),
                                (1, ((START, 10, MIXED),)), (2, ((STOP, SURF_CUE, 0),)),
                                (3, ((MUSIC, 32, 0),)), (6, ((START, 11, MIXED),))]
        segment(track, 3, [pose(0), pose(1)])
        self.audio = Mock(speaker=False, music_enabled=True)
        self.audio.available.return_value = True
        self.mixer = self.audio.playback
        self.viewer = RouteViewer(track, None)
        self.viewer.sound = Soundtrack(track, self.audio)
        self.addCleanup(self.viewer.close)

    def test_pause_resume_skipped_ticks_and_holds_do_not_duplicate_attacks(self):
        view = self.viewer
        view.advance(10)
        view.advance(10.02)
        self.mixer.play.assert_called_once_with('music', 41, offset=1)
        self.mixer.play_effect.assert_called_once_with(SURF_CUE)
        view.activate('play')
        view.advance(12)
        view.activate('play')
        view.advance(15)
        self.assertEqual(self.audio.pause.call_args_list, [call(True), call(False)])
        view.advance(15.2)
        self.assertEqual(self.mixer.play_effect.call_args_list, [call(SURF_CUE), call(10)])
        self.mixer.release_surf.assert_called_once_with()
        view.activate('rate')
        self.assertEqual(view.rate, 2)
        self.audio.reset.assert_not_called()
        self.mixer.play.assert_called_with('music', 41, offset=(60 + view.tick) / 60, tempo=2)
        self.assertEqual(self.mixer.play_effect.call_count, 2)
        view.advance(15.2)
        view.advance(17)
        self.assertFalse(view.playing)
        self.audio.reset.assert_called_once_with()
        self.assertEqual(self.mixer.play_effect.call_count, 2)

    def test_change_speed_on_an_impact_and_keep_the_surf_through_every_speed(self):
        view = self.viewer
        view.seek(5)
        view.advance(10)
        self.assertEqual(self.mixer.play_effect.call_args_list, [call(SURF_CUE), call(10)])
        view.activate('rate')
        stream = self.mixer.play.return_value
        stream.feed.assert_called_once_with(65 / 60)
        view.activate('rate')
        self.assertEqual(view.rate, 4)
        self.audio.reset.assert_not_called()
        self.mixer.play.assert_called_with('music', 41, offset=65 / 60, tempo=4)
        view.advance(11)
        self.assertEqual(self.mixer.play.call_count, 3)
        view.activate('rate')
        self.assertEqual(view.rate, .5)
        self.mixer.play.assert_called_with('music', 41, offset=65 / 60, tempo=.5)
        self.assertEqual(self.mixer.play_effect.call_args_list, [call(SURF_CUE), call(10)])
        view.advance(12)
        view.advance(12.25)
        self.mixer.release_surf.assert_called_once_with()
        view.activate('rate')
        self.assertEqual(view.rate, 1)
        self.mixer.play.assert_called_with('music', 41, offset=72 / 60)
        self.assertEqual(self.mixer.play_effect.call_count, 2)

    def test_paused_rate_changes_take_effect_on_resume_without_repeating_the_blow(self):
        view = self.viewer
        view.seek(5)
        view.advance(10)
        view.activate('play')
        for _ in range(3):
            view.activate('rate')
            view.advance(11)
        self.mixer.play.assert_called_once_with('music', 41, offset=65 / 60)
        view.activate('play')
        self.mixer.play.assert_called_with('music', 41, offset=65 / 60, tempo=.5)
        self.assertEqual(self.mixer.play_effect.call_args_list, [call(SURF_CUE), call(10)])

    def test_fast_forward_only_plays_the_new_song_after_crossing_a_retry(self):
        view = self.viewer
        view.advance(10)
        for _ in range(2):
            view.activate('rate')
        self.mixer.reset_mock()
        view.advance(11)
        view.advance(11.125)
        self.mixer.play.assert_called_once_with('music', 32, offset=14 / 60, tempo=4)
        self.mixer.play_effect.assert_not_called()
        self.mixer.reset_mock()
        view.activate('rate')
        self.mixer.play.assert_called_once_with('music', 32, offset=14 / 60, tempo=.5)
        self.mixer.play_effect.assert_not_called()

    def test_every_effect_bus_and_bat_use_the_rate_at_their_attack(self):
        view = self.viewer
        view.track.levels[2].stage.sounds = [(0, ((START, 10, MIXED), (BAT, 0, -250),
                                                 (START, 11, 0), (START, 20, 1)))]
        view.sound.select(view.track)
        self.audio.effect_buses = ('effect', 'mechanism', 'closing')
        for rate in (.5, 2, 4):
            view.seek(0)
            self.audio.reset_mock()
            view.rate = rate
            view.advance(10)
            view.advance(10.01)
            self.mixer.play_effect.assert_called_once_with(10, tempo=rate)
            self.audio.play_ambient.assert_called_once_with('bat', -.25, tempo=rate)
            self.assertEqual(self.mixer.play.call_args_list,
                             [call('effect', 11, tempo=rate), call('mechanism', 20, tempo=rate)])

    def test_finished_music_is_not_restarted_by_changing_speed(self):
        view = self.viewer
        view.advance(10)
        self.mixer.busy.return_value = False
        view.activate('rate')
        self.mixer.play.assert_called_once_with('music', 41, offset=1)

    def test_gate_delay_follows_the_rate_and_only_music_is_streamed(self):
        view = self.viewer
        view.track.levels[2].stage.sounds = [(0, ((MUSIC, 41, -6), (START, 275, 2))),
                                             (1, ((SILENCE, 0, 0), (START, 20, 1)))]
        view.sound.select(view.track)
        self.audio.effect_buses = ('effect', 'mechanism', 'closing')
        view.rate = .5
        view.advance(10)
        self.assertEqual(self.mixer.play.call_args_list,
                         [call('music', 41, offset=-.1, tempo=.5), call('closing', 275, tempo=.5)])
        self.mixer.play.return_value.feed.assert_called_once_with(-.1)
        view.advance(10.2)
        self.mixer.stop.assert_called_once_with('music')
        self.mixer.play.assert_called_with('mechanism', 20, tempo=.5)
        self.assertIsNone(view.sound.stream)
        self.assertEqual(self.mixer.play.return_value.feed.call_count, 1)

    def test_seek_discards_the_queued_song_and_restores_only_the_destination(self):
        view = self.viewer
        view.rate = 2
        view.advance(10)
        first = self.mixer.play.return_value
        self.mixer.play.return_value = second = Mock()
        view.activate('seek', x=130)
        self.assertIsNone(view.sound.stream)
        view.advance(11)
        view.dragging = False
        view.seek(25)
        view.advance(12)
        self.mixer.play.assert_called_with('music', 32, offset=9 / 60, tempo=2)
        first.feed.assert_called_once_with(1)
        second.feed.assert_called_once_with(9 / 60)
        self.mixer.play_effect.assert_called_once_with(SURF_CUE)

    def test_scrubbing_and_stepping_are_silent_then_seek_resumes_at_music_offset(self):
        view = self.viewer
        view.advance(10)
        self.mixer.reset_mock()
        view.activate('seek', x=130)
        view.advance(11)
        self.assertFalse(self.mixer.mock_calls)
        view.dragging = False
        view.step(1)
        view.seek(14)
        view.advance(12)
        self.assertFalse(self.mixer.mock_calls)
        view.activate('play')
        self.mixer.play.assert_called_once_with('music', 41, offset=74 / 60)
        self.mixer.play_effect.assert_not_called()
        view.seek(9)
        view.advance(15)
        self.mixer.play_effect.assert_called_once_with(SURF_CUE)

    def test_seek_past_a_load_and_room_cut_never_restarts_the_abandoned_song(self):
        view = self.viewer
        view.seek(27)
        view.advance(10)
        self.mixer.play.assert_called_once_with('music', 32, offset=11 / 60)
        self.mixer.reset_mock()
        view.seek(38)
        view.advance(12)
        view.seek(42)
        view.advance(13)
        self.assertFalse(self.mixer.mock_calls)

    def test_normal_play_crossing_a_load_keeps_the_first_impact(self):
        view = self.viewer
        view.seek(30)
        view.advance(10)
        self.mixer.reset_mock()
        view.advance(10.04)  # Tick 32. The load and strike were at 31.
        self.mixer.play_effect.assert_called_once_with(11)
        self.mixer.play.assert_not_called()
        self.audio.reset.assert_called_once_with()

    def test_hiding_ambient_effects_mutes_only_the_recorded_bat(self):
        view = self.viewer
        view.track.levels[2].stage.sounds = [(0, ((AMBIENT, 41, 0), (BAT, 0, 300), (START, 10, MIXED)))]
        view.sound.select(view.track)
        for enabled in (None, True, False, None):
            view.seek(0)
            self.audio.reset_mock()
            view.advance(10)
            self.assertIs(view.ambience, enabled)
            self.mixer.play.assert_called_once_with('music', 41, offset=0)
            self.mixer.play_effect.assert_called_once_with(10)
            if enabled is False:
                self.audio.play_ambient.assert_not_called()
            else:
                self.audio.play_ambient.assert_called_once_with('bat', .3)
            view.cycle_ambience()
            self.audio.reset.assert_not_called()

    def test_private_bank_follows_user_preferences_and_releases_only_once(self):
        source = Mock(music_source='mac', music_enabled=True, sound_enabled=True, volume_levels={'master': 10})
        source.practice_audio.return_value = self.audio
        view = RouteViewer(self.viewer.track, None)
        view.listen(source)
        view.advance(10)
        source.sound_enabled = False
        view.advance(10.02)
        self.audio.copy_settings.assert_called_once_with(source)
        view.close()
        view.close()
        self.audio.close.assert_called_once_with()

    def test_mixer_failure_leaves_the_viewer_running_silently(self):
        self.mixer.play.side_effect = OSError('device lost')
        self.viewer.pending = cancel = Mock()
        with self.assertLogs('pop2.ghost_sound', 'WARNING'):
            self.viewer.advance(10)
        self.assertIsNone(self.viewer.sound)
        self.assertTrue(self.viewer.playing)
        cancel.assert_not_called()
        self.viewer.close()
        self.viewer.close()
        cancel.assert_called_once_with()
        self.audio.close.assert_called_once_with()

    def test_direct_page_shortcuts_leave_no_viewer_or_audio_running(self):
        from pop2.game_menu import GameMenu

        menu = GameMenu(page='hall')
        menu.hall_page = Mock()
        menu.hall_page.speed.ghost.viewer = self.viewer
        self.viewer.advance(10)
        menu.show_page('controls')
        self.assertIsNone(self.viewer.sound)
        self.assertIsNone(menu.hall_page)
        self.audio.close.assert_called_once_with()
