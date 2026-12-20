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
    def test_pitch_duration_and_opposite_stereo_phase_survive_both_speeds(self):
        song = tone(RATE * 2)
        original = song.copy()
        for speed in (.5, 2):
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
        for speed in (.5, 2):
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


class ReplayMixerTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        data = tone(2 * RATE)
        with wave.open(str(Path(directory.name) / 'note.wav'), 'wb') as wav:
            wav.setparams((2, 2, RATE, len(data), 'NONE', 'uncompressed'))
            wav.writeframes(data.tobytes())
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        cues = {41: {'file': 'note.wav', 'kind': 'midi'}, 20: {'file': 'note.wav'}}
        self.playback = MixerPlayback(directory.name, cues, mix_mechanisms=True, split_mechanisms=True)
        self.addCleanup(self.playback.close)

    def test_gapless_queue_pause_and_stop_on_the_real_mixer(self):
        playback = self.playback
        channel = playback.channels['music']
        source = np.frombuffer(playback.sounds[41], np.int16).reshape(-1, 2)
        for speed in (.5, 2):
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

    def test_delay_changes_but_the_gate_impact_and_cached_sound_are_untouched(self):
        playback = self.playback
        channel = playback.channels['closing']
        original = playback.sounds[20].get_raw()
        impact = original[round(RATE * GATE_SLAM_DELAY) * 4:]
        for speed in (.5, 2, 1):
            with self.subTest(speed=speed):
                playback.play('closing', 20, tempo=speed)
                expected = bytes(round(RATE * GATE_SLAM_DELAY / speed) * 4) + impact
                self.assertEqual(channel.get_sound().get_raw(), expected)
        self.assertEqual(playback.sounds[20].get_raw(), original)
