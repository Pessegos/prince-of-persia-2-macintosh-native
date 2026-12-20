"""Solo replay timing and real mixed output, with no imported game files."""

from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import wave

import numpy as np

from pop2.audio import GATE_SLAM_DELAY, MixerPlayback
from pop2.ghost_tempo import blocks
from tests.mix_clock import MixClock


RATE = 48000


def tone(length):
    t = np.arange(length) / RATE
    signal = np.rint(12000 * np.sin(2 * np.pi * 440 * t)).astype(np.int16)
    return np.column_stack((signal, -signal))


class TempoTests(unittest.TestCase):
    def test_pitch_duration_and_opposite_stereo_phase_survive_all_speeds(self):
        song = tone(RATE * 2)
        original = song.copy()
        for speed in (.5, 2, 4):
            with self.subTest(speed=speed):
                chunks = list(blocks(song, RATE, speed))
                self.assertTrue(all(len(chunk) % 512 == 0 for chunk in chunks[:-1]))
                played = np.concatenate(chunks)
                self.assertEqual(len(played), len(song) / speed)
                self.assertEqual(played.dtype, np.int16)
                np.testing.assert_array_equal(played[:, 0], -played[:, 1])
                spectrum = np.abs(np.fft.rfft(played[:, 0] * np.hanning(len(played))))
                hz = np.argmax(spectrum) * RATE / len(played)
                self.assertAlmostEqual(hz, 440, delta=1)
                np.testing.assert_array_equal(song, original)

    def test_offsets_are_in_score_time_and_do_not_move_later_samples(self):
        song = tone(49001)
        for speed in (.5, 2, 4):
            with self.subTest(speed=speed):
                delayed = np.concatenate(list(blocks(song, RATE, speed, -.875)))
                lead = int(.875 * RATE / speed)
                self.assertFalse(delayed[:lead].any())
                direct = np.concatenate(list(blocks(song, RATE, speed)))
                np.testing.assert_array_equal(delayed[lead:], direct)
                seek = np.concatenate(list(blocks(song, RATE, speed, .5)))
                expected = np.concatenate(list(blocks(song[RATE // 2:], RATE, speed)))
                np.testing.assert_array_equal(seek, expected)
                self.assertEqual(len(seek), np.ceil((len(song) - RATE // 2) / speed))
                self.assertFalse(list(blocks(song, RATE, speed, 2)))

    def test_fast_forward_matches_two_passes_across_block_boundaries(self):
        # A transient or a short final block must survive the streaming
        # overlap exactly as it would in a full offline rendering.
        song = np.random.default_rng(42).integers(-30000, 30000, (190001, 2), dtype=np.int16)
        doubled = np.concatenate(list(blocks(song, RATE, 2)))
        expected = np.concatenate(list(blocks(doubled, RATE, 2)))
        np.testing.assert_array_equal(np.concatenate(list(blocks(song, RATE, 4))), expected)


class ReplayMixerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        data = tone(3 * RATE)
        with wave.open(str(Path(directory.name) / 'note.wav'), 'wb') as wav:
            wav.setparams((2, 2, RATE, len(data), 'NONE', 'uncompressed'))
            wav.writeframes(data.tobytes())
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        cues = {41: {'file': 'note.wav', 'kind': 'midi'}, 20: {'file': 'note.wav'},
                10: {'file': 'note.wav'}, 51: {'file': 'note.wav'}}
        self.playback = MixerPlayback(directory.name, cues, mix_mechanisms=True, split_mechanisms=True)
        self.addCleanup(self.playback.close)

    def test_gapless_queue_pause_and_stop_on_the_real_mixer(self):
        playback = self.playback
        channel = playback.channels['music']
        source = np.frombuffer(playback.sounds[41], np.int16).reshape(-1, 2)
        for speed in (.5, 2, 4):
            with self.subTest(speed=speed), closing(MixClock(keep_blocks=True)) as tap:
                reader = blocks(source, RATE, speed)
                first, second = next(reader), next(reader)
                expected = first.tobytes() + second[:2048].tobytes()
                stream = playback.play('music', 41, tempo=speed)
                self.assertTrue(stream.feed(0))
                tap.wait((len(first) + 4096) / RATE)
                playback.pause(True)
                tap.wait(.05)
                self.assertFalse(np.any(tap.blocks[-1]))
                self.assertTrue(expected in b''.join(chunk.tobytes() for chunk in tap.blocks))
                playback.pause(False)
                self.assertTrue(stream.feed(.5 * speed))
                self.assertIsNotNone(channel.get_queue())
                playback.stop('music')
                self.assertIsNone(channel.get_queue())
                tap.wait(.05)
                self.assertFalse(np.any(tap.blocks[-1]))

    def test_after_a_stall_the_current_picture_sets_the_music_position(self):
        playback = self.playback
        channel = playback.channels['music']
        source = np.frombuffer(playback.sounds[41], np.int16).reshape(-1, 2)
        stream = playback.play('music', 41, tempo=2)
        channel.stop()  # No pending block survived a stalled viewer.
        self.assertTrue(stream.feed(.703))
        expected = next(blocks(source, RATE, 2, .703))
        self.assertEqual(channel.get_sound().get_raw(), expected.tobytes())
        self.assertIsNone(channel.get_queue())

    def test_gate_delay_and_impact_scale_separately_and_leave_the_original_untouched(self):
        playback = self.playback
        channel = playback.channels['closing']
        original = playback.sounds[20].get_raw()
        impact = original[round(RATE * GATE_SLAM_DELAY) * 4:]
        for speed in (.5, 2, 4, 1):
            with self.subTest(speed=speed):
                playback.play('closing', 20, tempo=speed)
                played = channel.get_sound().get_raw()
                delay = round(RATE * GATE_SLAM_DELAY / speed) * 4
                self.assertEqual(played[:delay], bytes(delay))
                self.assertEqual(played[delay:delay + 4096], impact[:4096])
                self.assertEqual(len(played) - delay, len(impact) / speed)
                if speed == 1:
                    self.assertEqual(played, original)
        self.assertEqual(playback.sounds[20].get_raw(), original)

    def test_mixed_and_single_effects_keep_pitch_and_reuse_only_the_same_source(self):
        playback = self.playback
        original = playback.sounds[10]
        raw = original.get_raw()
        for speed in (.5, 2, 4, 1):
            with self.subTest(speed=speed):
                playback.play_effect(10, tempo=speed)
                effect = playback.effects[10].get_sound()
                pcm = np.frombuffer(effect, np.int16).reshape(-1, 2)
                self.assertEqual(len(pcm), 3 * RATE / speed)
                np.testing.assert_array_equal(pcm[:, 0], -pcm[:, 1])
                hz = np.argmax(abs(np.fft.rfft(pcm[:, 0] * np.hanning(len(pcm))))) * RATE / len(pcm)
                self.assertAlmostEqual(hz, 440, delta=1)
                self.assertEqual(effect is original, speed == 1)
                playback.stop_effect(10)
                playback.play('effect', 10, tempo=speed)
                self.assertIs(playback.channels['effect'].get_sound(), effect)
                self.assertEqual(original.get_raw(), raw)
        playback.sounds[10] = playback.mixer.Sound(buffer=raw[:4000])
        playback.play_effect(10, tempo=2)
        self.assertEqual(len(playback.effects[10].get_sound().get_raw()), 2000)

    def test_surf_keeps_its_loop_and_the_panned_bat_uses_replay_tempo(self):
        playback = self.playback
        playback.play_effect(51, tempo=.5)
        self.assertIs(playback.effects[51].get_sound(), playback.sounds[51])
        playback.play_ambient('bat', -.5)
        bat = playback.ambient_channel.get_sound()
        pan = playback.ambient_pan
        playback.play_ambient('bat', -.5, tempo=4)
        self.assertEqual(playback.ambient_pan, pan)
        shortened = playback.ambient_channel.get_sound()
        self.assertEqual(len(shortened.get_raw()) // 4, np.ceil(len(bat.get_raw()) / 16))
