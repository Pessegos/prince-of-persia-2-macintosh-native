"""Sample-clock checks for the temple trapdoor opening, motion and close."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from pop2.audio_loop import EffectLoop
from pop2.trapdoors import CLOSE_CUE, LOOP_CUE, OPEN_CUE
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class TrapdoorMixTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        # Non-buffer-aligned attack and period, with an independent impact.
        self.opening = np.arange(3517) + 6000
        self.travel = np.arange(1731) + 3000
        write_pcm(root / 'open.wav', np.column_stack((self.opening, self.opening * 0)))
        write_pcm(root / 'travel.wav', np.column_stack((self.travel, self.travel * 0)))
        write_pcm(root / 'close.wav', np.tile([0, 9000], (14400, 1)))
        cues = {cue: dict(kind='pcm', mode=1, priority=50, file=name + '.wav')
                for cue, name in ((OPEN_CUE, 'open'), (LOOP_CUE, 'travel'), (CLOSE_CUE, 'close'))}
        cues[LOOP_CUE]['loop'] = dict(rate=48000, start=0, end=len(self.travel), count=65535)
        (root / 'manifest.json').write_text(json.dumps({'schema': 1, 'cues': cues}))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)
        self.mix = self.audio.playback
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)

    def play(self, cue):
        self.audio.add_sound(cue)
        self.audio.flush()

    def output(self):
        return np.concatenate(self.clock.blocks).reshape(-1, 2)

    def test_open_then_loop_without_waiting_for_another_game_update(self):
        self.play(OPEN_CUE)
        self.assertTrue(self.audio.sound_playing(OPEN_CUE))
        self.assertFalse(self.audio.sound_playing(LOOP_CUE))
        self.clock.wait(.27)
        self.assertFalse(self.audio.sound_playing(OPEN_CUE))
        self.assertTrue(self.audio.sound_playing(LOOP_CUE))
        out = self.output()[:, 0]
        used = out[np.flatnonzero(out)[0]:]
        expected = np.r_[self.opening, np.tile(self.travel, 5)]
        np.testing.assert_array_equal(used[:len(expected)], expected)

    def test_close_releases_the_loop_once_and_starts_impact_immediately(self):
        self.play(OPEN_CUE)
        self.clock.wait(.15)
        self.audio.stop_sound(LOOP_CUE)
        self.assertFalse(self.audio.sound_playing(LOOP_CUE))
        self.play(CLOSE_CUE)
        self.clock.wait(.02)
        self.audio.stop_sound(LOOP_CUE)
        self.clock.wait(.08)
        self.audio.flush()
        out = self.output()
        hit = np.flatnonzero(out[:, 1])[0]
        self.assertTrue(np.all(out[hit:, 1] == 9000))
        self.assertGreater(out[hit, 0], 0)
        end = np.flatnonzero(out[:, 0])[-1] + 1
        self.assertAlmostEqual((end - hit) / 48000, .040, delta=.013)
        self.assertLess(out[end-40:end, 0].max(), 25)
        self.assertEqual(self.mix.playing_effects(), (CLOSE_CUE,))

    def test_an_already_open_door_skips_the_opening_and_a_second_door_shares_motion(self):
        self.play(LOOP_CUE)
        self.clock.wait(.09)
        channel = self.mix.effects[LOOP_CUE]
        self.assertEqual(self.output()[:, 0].max(), self.travel.max())
        self.play(OPEN_CUE)
        self.assertTrue(self.audio.sound_playing(OPEN_CUE))
        self.clock.wait(.12)
        self.assertEqual(self.mix.playing_effects(), (LOOP_CUE,))
        self.assertIs(self.mix.effects[LOOP_CUE], channel)
        self.audio.stop_sound(LOOP_CUE)
        self.clock.wait(.08)
        self.audio.flush()
        self.assertFalse(channel.get_busy())

    def test_pause_freezes_the_opening_and_reset_cancels_the_loop(self):
        self.play(OPEN_CUE)
        self.clock.wait(.02)
        self.audio.pause(True)
        self.clock.wait(.09)
        self.assertTrue(self.audio.sound_playing(OPEN_CUE))
        self.audio.pause(False)
        self.clock.wait(.13)
        self.assertTrue(self.audio.sound_playing(LOOP_CUE))
        self.audio.reset()
        self.clock.wait(.04)
        self.assertFalse(self.clock.blocks[-1].any())
        self.assertFalse(self.mix.playing_effects())

    def test_rounding_the_last_source_frame_cannot_add_a_silent_sample(self):
        sound = self.mix.sounds[LOOP_CUE]
        # SDL decodes the original 6428 frames at 11025 Hz into 27985
        # frames, but scaling the end marker to the nearest frame gives 27986.
        loop = EffectLoop(self.mix.mixer, sound, (0, len(self.travel) + 1), .04)
        out = np.empty((len(self.travel) * 2, 2), dtype='<i2')
        loop.fill(out, 0)
        np.testing.assert_array_equal(out[:, 0], np.tile(self.travel, 2))
        with self.assertRaises(ValueError):
            EffectLoop(self.mix.mixer, sound, (0, len(self.travel) + 2), .04)

    def test_new_opening_wins_over_a_pending_request_for_motion(self):
        self.audio.add_sound(LOOP_CUE)
        self.play(OPEN_CUE)
        self.assertEqual(self.mix.playing_effects(), (OPEN_CUE,))
        self.clock.wait(.13)
        self.assertEqual(self.mix.playing_effects(), (LOOP_CUE,))
        self.assertEqual(len(self.mix.effect_channels), 1)

    def test_early_close_cancels_future_motion_and_release_can_be_muted(self):
        self.play(OPEN_CUE)
        self.clock.wait(.02)
        self.audio.stop_sound(LOOP_CUE)
        self.audio.set_sound_enabled(False)
        self.audio.set_sound_enabled(True)
        self.clock.wait(.12)
        self.assertFalse(self.clock.blocks[-1].any())
        self.assertFalse(self.mix.playing_effects())
