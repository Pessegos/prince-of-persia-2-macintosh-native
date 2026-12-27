"""Seek-bar audio in Watch route, with small local signals and a fake device."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from pop2.audio import SURF_CUE, TRAP_MOTION, TRAP_OPEN
from pop2.ghost_pose import RETRY
from pop2.ghost_scrub import RouteSound
from pop2.ghost_sound import AMBIENT, BAT, HOLD, MIXED, MUSIC, RELEASE, SILENCE, START, STOP, Soundtrack
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_ghost_track import pose, segment


RATE = 48000
TICK = RATE // 60


def sound(value, frames=RATE):
    return np.full((frames, 2), value, np.int16)


class ReplayDragTests(unittest.TestCase):
    def setUp(self):
        self.root = Mock()
        self.engine = engine = Mock(speaker=False, music_enabled=True, mix_effects=True)
        engine.effect_buses = ('effect', 'mechanism', 'closing')
        engine.mac_music = {41}
        engine.mac_effects = {10, 11, 17, SURF_CUE, TRAP_MOTION, TRAP_OPEN}
        engine.cues = {cue: {'duration': 1} for cue in engine.mac_music | engine.mac_effects}
        engine.available.return_value = True
        engine.bus_volume.return_value = 1
        self.bank = bank = engine.playback
        bank.mixer.get_init.return_value = RATE, -16, 2
        bank.mixer.Sound = lambda buffer: buffer
        bank.channels = {bus: Mock() for bus in ('music', 'effect')}
        for channel in bank.channels.values():
            channel.get_queue.return_value = None
            channel.get_busy.return_value = False
        bank.silent, bank.absent, bank.speaker_loops = {}, set(), set()
        bank.gate_sustains, bank.gate_lifetimes, bank.effect_loops = {}, {}, {}
        bank.sounds = {41: sound(800, 10 * RATE), 10: sound(200), 11: sound(500),
                       SURF_CUE: sound(1000, 130), TRAP_OPEN: sound(301, 80)}
        bank.ambient_sounds = bank.speaker_ambient_sounds = {'bat': sound(100)}
        track = Track()
        self.part = segment(track, 2, [pose(1) for _ in range(120)])
        self.part.stage.sounds = [(0, ((MUSIC, 41, 0),)), (1, ((START, 10, MIXED),)),
                                  (2, ((START, 11, MIXED),))]
        self.viewer = RouteViewer(track, None)
        self.addCleanup(self.viewer.close)
        self.viewer.sound = Soundtrack(track, engine)

    def source(self, events, **kwargs):
        self.part.stage.sounds = events
        viewer = self.viewer
        viewer.sound.select(viewer.track, **kwargs)
        return RouteSound(viewer.sound, viewer.track.ticks)

    def test_seek_directly_to_offset_delayed_start_silence_and_retry(self):
        self.bank.sounds[41][:, 0] = np.arange(10 * RATE) // TICK + 1
        track = Track()
        self.part = segment(track, 2, [pose(1) for _ in range(5)] + [pose(1, flags=RETRY), pose(2)])
        segment(track, 3, [pose(0), pose(0)])
        self.viewer.bind(track, None)
        song = self.source([(0, ((MUSIC, 41, 60), (START, 10, MIXED))),
                            (1, ((SILENCE, 0, 0),)), (2, ((AMBIENT, 41, -2),)),
                            (4, ((MUSIC, 41, 2),)), (6, ((MUSIC, 41, 0),))],
                           scenes=[(20, None)])
        np.testing.assert_array_equal(song.read(0, -1, 3)[:, 0], [0, 61, 61])
        np.testing.assert_array_equal(song.read(0, 5 * TICK - 1, 2)[:, 0], [65, 0])
        np.testing.assert_array_equal(song.read(0, 12 * TICK - 1, 2)[:, 0], [0, 1])
        np.testing.assert_array_equal(song.read(0, 20 * TICK - 1, 2)[:, 0], [8, 3])
        np.testing.assert_array_equal(song.read(1, 20 * TICK - 1, 2)[:, 0], [200, 0])
        np.testing.assert_array_equal(song.read(0, 25 * TICK - 1, 2)[:, 0], [7, 0])
        np.testing.assert_array_equal(song.read(0, 35 * TICK - 1, 2)[:, 0], [5, 0])

    def test_mixed_and_exclusive_strikes_stop_at_the_right_sample(self):
        for mixed, value in ((True, 700), (False, 500)):
            self.engine.mix_effects = mixed
            effects = self.source([(0, ((START, 10, MIXED),)), (1, ((START, 11, MIXED),)),
                                   (2, ((STOP, 10, 0),)), (3, ((STOP, 11, 0),))])
            values = effects.read(1, 0, 16 * TICK)[::5 * TICK, 0]
            np.testing.assert_array_equal(values, [200, value, 500, 0])
            self.assertFalse(effects.read(1, 70 * TICK, 32).any())

    def test_loop_phase_holds_expiration_and_release(self):
        samples = np.arange(1, 8, dtype=np.int16)[:, None].repeat(2, axis=1) * 100
        self.bank.gate_sustains[17] = SimpleNamespace(samples=samples, start_frame=2, end_frame=5)
        self.bank.gate_lifetimes[17] = 125
        player = self.source([(0, ((START, 17, 1),)), (1, ((HOLD, 17, 1),)),
                              (2, ((RELEASE, 0, 1),)), (4, ((START, 17, 1),))])
        np.testing.assert_array_equal(player.read(1, 4000, 4)[:, 0], [500, 300, 400, 500])
        self.assertGreater(player.read(1, 7999, 1)[0, 0], 0)
        self.assertEqual(player.read(1, 8960, 1)[0, 0], 150)
        self.assertFalse(player.read(1, 9920, 10).any())
        np.testing.assert_array_equal(player.read(1, 22000 - 1, 2)[:, 0], [300, 0])

    def test_trapdoor_clack_leads_into_motion_and_does_not_repeat_on_hold(self):
        self.bank.effect_loops[TRAP_MOTION] = SimpleNamespace(
            samples=np.vstack((sound(301, 80), sound(123, 32))), prefix_frames=80,
            start_frame=80, end_frame=112, timeout_ms=150)
        player = self.source([(0, ((START, TRAP_OPEN, MIXED),)), (1, ((HOLD, TRAP_MOTION, MIXED),)),
                              (2, ((STOP, TRAP_MOTION, 0),)), (4, ((START, TRAP_MOTION, MIXED),))])
        np.testing.assert_array_equal(player.read(1, 79, 2)[:, 0], [301, 123])
        self.assertEqual(player.read(1, 4000, 1)[0, 0], 123)
        self.assertFalse(player.read(1, 11000, 50).any())
        self.assertEqual(player.read(1, 16000, 1)[0, 0], 123)

    def test_surf_release_bat_pan_and_muted_ambience(self):
        self.engine.music_enabled = False
        player = self.source([(0, ((AMBIENT, 41, 0), (START, SURF_CUE, MIXED))),
                              (1, ((STOP, SURF_CUE, 0),)), (9, ((BAT, 0, -1000),))])
        self.assertFalse(player.read(0, 0, 1000).any())
        self.assertEqual(player.read(1, 4000 + 13200, 1)[0, 0], 500)
        left, right = player.read(1, 36000, 1)[0]
        self.assertGreater(left, right)
        player.ambience = False
        self.assertFalse(player.read(1, 36000, 1).any())

    def test_speaker_discards_an_attack_during_music_and_respects_the_bank(self):
        self.engine.speaker = True
        self.bank.sounds[41] = sound(800)
        self.bank.silent[11] = 1
        self.bank.absent.add(17)
        player = self.source([(0, ((START, 10, MIXED),)), (1, ((MUSIC, 41, 0),)),
                              (2, ((START, 10, MIXED),)), (15, ((START, 10, MIXED),)),
                              (16, ((START, 17, 1),)), (17, ((START, 11, MIXED),))])
        self.assertEqual(player.read(0, 4500, 1)[0, 0], 800)
        np.testing.assert_array_equal(player.read(1, 3999, 2)[:, 0], [200, 0])
        self.assertFalse(player.read(1, 52000, 2000).any())
        np.testing.assert_array_equal(player.read(1, 60000, 12000)[::4000, 0], [200, 200, 0])

    def test_silent_step_spares_the_bat_and_an_audible_one_takes_the_speaker(self):
        self.engine.speaker = True
        self.bank.silent[11] = 0
        player = self.source([(0, ((BAT, 0, 0),)), (1, ((START, 11, MIXED),)),
                              (2, ((START, 10, MIXED),)), (3, ((BAT, 0, 0),))])
        np.testing.assert_array_equal(player.read(1, 0, 16000)[::4000, 0], [100, 100, 200, 200])

    def test_swapping_to_a_silent_run_keeps_the_picture_and_schedules_no_audio(self):
        view = self.viewer
        view.activate('seek', x=40)
        view.drag_to(self.root, 80)
        old = view.sound.scrub
        view.end_seek()
        self.assertTrue(old.closed)
        self.part.stage.sounds = []
        view.sound.select(view.track)
        self.root.reset_mock()
        view.activate('seek', x=20)
        view.drag_to(self.root, 50)
        self.assertEqual(view.position, view.seek_tick(50))
        self.assertIsNone(view.sound.scrub)
        self.root.after.assert_not_called()

    def test_drag_only_auditions_motion_caps_sound_and_tracks_the_latest_picture(self):
        view = self.viewer
        with patch('pop2.ghost_viewer.time.perf_counter', return_value=10) as clock:
            view.activate('seek', x=1)
            view.drag_to(self.root, 1)
            self.assertIsNone(view.sound.scrub)
            self.root.after.assert_not_called()
            for at, x, rate in ((10.125, 7, 1), (10.25, 20, 2), (10.375, 46, 4), (10.39, 470, 4)):
                clock.return_value = at
                view.drag_to(self.root, x)
                player = view.sound.scrub
                self.assertAlmostEqual(player.motion.speed, rate, delta=.06)
                self.assertEqual(view.position, view.seek_tick(x))
            # The normal playback clock cannot interrupt an active drag.
            view.advance(10.4)
            self.assertIs(view.sound.scrub, player)
            self.assertTrue(player.feed(10.4))
            self.assertAlmostEqual(player.sound.next_position, view.position / 60 + player.sound.seconds * 4)
            self.assertTrue(self.bank.channels['music'].play.call_args.args[0].any())
            self.assertFalse(self.bank.channels['effect'].play.call_args.args[0].any())
            clock.return_value = 10.42
            view.drag_to(self.root, 19)
            self.assertTrue(player.motion.reverse)
            self.assertEqual(player.motion.speed, 1)
            self.assertTrue(player.feed(10.43))
            self.assertTrue(self.bank.channels['effect'].play.call_args.args[0].any())
            self.assertLess(player.sound.next_position, view.position / 60)
            view.end_seek(23)
        self.root.after_cancel.assert_called_once_with(self.root.after.return_value)
        self.assertTrue(player.closed)
        self.assertIsNone(view.sound.scrub)
        self.assertFalse(view.dragging)
        self.assertEqual(view.position, view.seek_tick(23))
        for channel in self.bank.channels.values():
            channel.stop.assert_called_once()
        self.bank.play_effect.assert_not_called()

    def test_release_keeps_pause_and_rate_and_never_plays_skipped_effects(self):
        view = self.viewer
        for playing, rate in ((False, 4), (True, .5), (True, 1), (True, 2), (True, 4)):
            with self.subTest(playing=playing, rate=rate):
                view.playing, view.rate = playing, rate
                view.activate('seek', x=510)
                view.drag_to(self.root, 312)
                self.assertIsNotNone(view.sound.scrub)
                view.end_seek(333)
                self.assertEqual((view.playing, view.rate), (playing, rate))
                self.bank.reset_mock()
                view.advance(1)
                self.bank.play_effect.assert_not_called()
                if playing:
                    options = {'tempo': rate} if rate != 1 else {}
                    self.bank.play.assert_called_once_with('music', 41, offset=view.seek_tick(333) / 60, **options)
                else:
                    self.bank.play.assert_not_called()
        view.activate('seek', x=20)
        view.drag_to(self.root, 440)
        view.end_seek(510)
        self.assertEqual((view.position, view.playing), (view.total, False))

    def test_mute_no_device_and_select_or_close_during_a_drag(self):
        view = self.viewer
        self.engine.bus_volume.return_value = 0
        view.activate('seek', x=0)
        view.drag_to(self.root, 100)
        self.assertIsNone(view.sound.scrub)
        self.engine.bus_volume.return_value = .7
        self.bank.mixer.get_init.return_value = None
        view.drag_to(self.root, 200)
        self.assertIsNone(view.sound.scrub)
        self.bank.mixer.get_init.return_value = RATE, -16, 2
        view.drag_to(self.root, 300)
        old = view.sound.scrub
        view.sound.select(view.track)
        self.assertTrue(old.closed)
        self.assertIsNone(view.sound.scrub_blocks)
        view.drag_to(self.root, 400)
        latest = view.sound.scrub
        self.assertIsNot(old.sound, latest.sound)
        view.close()
        self.assertTrue(latest.closed)
        self.assertEqual(self.root.after_cancel.call_count, 2)

    def test_loss_of_focus_cancels_the_preview_and_step_cannot_leave_it_armed(self):
        view = self.viewer
        view.activate('seek', x=2)
        view.drag_to(self.root, 300)
        view.end_seek(pause=True)
        self.assertFalse(view.playing)
        self.assertIsNone(view.sound.scrub)
        view.activate('seek', x=4)
        view.drag_to(self.root, 50)
        view.step(1)
        here = view.position
        view.drag_to(self.root, 200)
        self.assertFalse(view.dragging)
        self.assertIsNone(view.sound.scrub)
        self.assertEqual(view.position, here)
