"""Sound under the chapter pointer, using generated test signals only."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np

from pop2.cutscene_scrub import ChapterScrub, ScrubSound, samples_at
from pop2.cutscene_timeline import ChapterTimeline
from pop2.intro import IntroPlayer
from pop2.seek_audio import DragMotion


RATE = 48000


def sample_bank(signals):
    return SimpleNamespace(
        mixer=SimpleNamespace(get_init=lambda: (RATE, -16, 2)),
        sample_key=lambda cue, kind: cue, sample=signals.__getitem__)


class MotionTests(unittest.TestCase):
    def test_drag_speed_follows_chapter_time_and_only_sound_is_capped(self):
        motion = DragMotion(1, 0)
        self.assertFalse(motion.move(1, 0.1))
        for rate in (0.25, 1, 1.5, 2, 2.75, 4, 17, 47):
            with self.subTest(rate=rate):
                motion = DragMotion(1, 0)
                for step in range(1, 18):
                    now = step * 0.016
                    position = 1 + rate * now
                    self.assertTrue(motion.move(position, now))
                    if step == 1 and rate <= 4:
                        self.assertEqual(motion.speed, 1)
                    else:
                        self.assertAlmostEqual(motion.speed, min(4, max(1, rate)))
                    self.assertEqual(motion.samples[-1][1], position)
        motion.move(position - 1, now + 0.02)
        self.assertTrue(motion.reverse)
        self.assertEqual(motion.speed, 1)
        motion.move(position - 0.96, now + 0.04)
        self.assertFalse(motion.reverse)
        self.assertAlmostEqual(motion.speed, 2)

    def test_sparse_pixels_keep_playing_but_a_stationary_pointer_does_not_extend_the_hold(self):
        # Half a pixel of travel can move the pointer into the next
        # physical pixel. Do not start a slow gesture at double speed.
        first = DragMotion(0, 0)
        first.move(0.118, 0.059)
        self.assertEqual(first.speed, 1)
        self.assertGreater(first.until, 0.059 + 0.118)
        motion = DragMotion(0, 0)
        for i in range(1, 7):
            now = i * 0.118
            motion.move(now, now)
            self.assertEqual(motion.speed, 1)
            self.assertGreater(motion.until, now + 0.118)
            expiry = motion.until
            self.assertFalse(motion.move(now, now + 0.1))
            self.assertEqual(motion.until, expiry)
        motion.move(2, 1.5)
        self.assertEqual(motion.speed, 4)
        motion.move(2.1, 1.51)
        self.assertLess(motion.until, 1.56)

    def test_sound_spans_end_at_stops_replacements_and_chapter_boundaries(self):
        assets = SimpleNamespace(program={
            'audio': {'1': {'duration': 20}, '2': {'duration': 8}, '3': {'duration': 8}},
            'operations': [
                {'op': 'sound', 'args': [1, 0]}, {'op': 'wait', 'args': [60]},
                {'op': 'sound', 'args': [2, 1]}, {'op': 'wait', 'args': [60]},
                {'op': 'sound', 'args': [3, 1]}, {'op': 'wait', 'args': [60]},
                {'op': 'stop', 'args': [1]}, {'op': 'wait', 'args': [60]}]})
        player = IntroPlayer(assets)
        player.advance(0.5)
        timeline = ChapterTimeline(player)
        unit = (timeline.duration + 0.5) / 4
        self.assertEqual(timeline.cues[0], [(1, -0.5, timeline.duration)])
        self.assertEqual(timeline.cues[1], [(2, unit - 0.5, 2 * unit - 0.5),
                                            (3, 2 * unit - 0.5, 3 * unit - 0.5)])

    def test_window_across_carried_music_silence_and_a_short_recording(self):
        audio = sample_bank({1: np.arange(60, dtype=np.int16), 2: np.arange(80, 84, dtype=np.int16)})
        data = samples_at(audio, [(1, -1, 0.2), (2, 0.4, 1)], 0, 10, 2, -1, 9)
        np.testing.assert_array_equal(data, [[0, 0], [20, 21], [22, 23], [0, 0], [0, 0],
                                             [80, 81], [82, 83], [0, 0], [0, 0]])


class SoundTests(unittest.TestCase):
    def test_rounding_a_late_pixel_does_not_repeat_part_of_a_word(self):
        # SDL can already be filling the next block when the pointer reports
        # a point a fraction of a physical pixel behind it.
        source = np.random.default_rng(42).integers(-8000, 8000, (RATE * 2, 2), dtype=np.int16)
        sound = ScrubSound(sample_bank({1: source}), SimpleNamespace(cues={0: [(1, 0, 2)], 1: []}))
        parts = []
        for i in range(12):
            position = 0.5 + i * sound.seconds
            song, _ = sound.block(position - (0.09 if i == 6 else 0), 1, False)
            parts.append(song)
        pcm = np.concatenate(parts)
        np.testing.assert_array_equal(pcm[sound.hop:], source[RATE // 2 + sound.hop:RATE // 2 + len(pcm)])

    def test_a_slightly_faster_mixer_never_rewinds_a_syllable_to_catch_the_pointer(self):
        sound = ScrubSound(sample_bank({}), SimpleNamespace(cues={0: [], 1: []}))
        with patch.object(sound, 'stretch', side_effect=lambda kind, pos, speed: pos):
            for step in range(3):
                position = sound.block(1 + step * sound.seconds, 1, False)[0]
            for step in range(3, 600):
                # The dummy mixer can consume 1.5% more samples than the
                # wall clock predicts. Start with one late pixel as well.
                target = 1 + step * sound.seconds / 1.015 - 0.123
                actual = sound.block(target, 1, False)[0]
                self.assertGreater(actual - position, 0.035)
                self.assertLess(actual - target, 0.125)
                position = actual

    def test_fast_sweeps_skip_and_reverse_reads_forward_from_earlier_points(self):
        sound = ScrubSound(sample_bank({}), SimpleNamespace(cues={0: [], 1: []}))
        with patch.object(sound, 'stretch', side_effect=lambda kind, pos, speed: pos):
            fast = [sound.block(1 + i * 0.7, 4, False)[0] for i in range(4)]
            self.assertAlmostEqual(fast[1] - fast[0], sound.seconds * 4)
            self.assertAlmostEqual(fast[2] - fast[1], sound.seconds * 4)
            self.assertAlmostEqual(fast[3], 3.1)
            self.assertEqual(sound.block(21, 4, False)[0], 21)
            back = [sound.block(20 - i * 0.12, 1, True)[0] for i in range(4)]
            self.assertAlmostEqual(back[1] - back[0], sound.seconds)
            self.assertAlmostEqual(back[2] - back[1], sound.seconds)
            self.assertLess(back[3], back[0])
            self.assertEqual(sound.block(0, 1, True)[0], 0)
            self.assertEqual(sound.block(0.1, 1, False)[0], 0.1)

    def test_feed_queues_at_most_one_block_then_fades_once_and_stops_polling(self):
        audio = sample_bank({1: np.full((2 * RATE, 2), 4096, np.int16)})
        audio.channels = {bus: Mock() for bus in ('music', 'effect')}
        audio.mixer.Sound = lambda buffer: buffer
        for channel in audio.channels.values():
            channel.get_queue.return_value = None
            channel.get_busy.return_value = False
        root = Mock()
        scrub = ChapterScrub(root, audio, SimpleNamespace(cues={0: [(1, 0, 2)], 1: []}), 0.5, 0)
        root.after.assert_not_called()
        with patch('pop2.seek_audio.time.perf_counter', return_value=0.1):
            scrub.move(0.6, 0.1)
        music = audio.channels['music']
        self.assertEqual(music.play.call_count, 1)
        music.get_busy.return_value = True
        self.assertTrue(scrub.feed(0.13))
        self.assertEqual(music.queue.call_count, 1)
        music.get_queue.return_value = object()
        self.assertTrue(scrub.feed(0.18))
        self.assertEqual(music.queue.call_count, 1)
        # A new position arrives while the previous block is queued. A
        # slow repaint can already outlast the nominal pointer hold.
        scrub.move(1.4, 0.19)
        music.get_queue.return_value = None
        self.assertTrue(scrub.feed(scrub.motion.until + 0.003))
        self.assertGreater(scrub.sound.next_position, 1.4)
        with patch('pop2.seek_audio.time.perf_counter', return_value=0.38):
            scrub.pump()
        self.assertIsNone(scrub.pending)
        self.assertEqual(music.queue.call_count, 3)
        fade = music.queue.call_args.args[0]
        self.assertEqual(fade[0, 0], 4096)
        self.assertEqual(fade[-1, 0], 0)
        with patch('pop2.seek_audio.time.perf_counter', return_value=0.4):
            music.get_busy.return_value = False
            music.get_queue.return_value = object()  # stale even though SDL has drained
            scrub.move(0.95, 0.4)
        self.assertEqual(music.play.call_count, 2)
        scrub.stop()
        root.after_cancel.assert_called_once_with(root.after.return_value)
        scrub.pump()
        self.assertEqual(music.queue.call_count, 3)

    def test_pitch_and_stereo_survive_speed_changes_and_the_last_overlap_fades_to_zero(self):
        wave = np.rint(12000 * np.sin(2 * np.pi * 440 * np.arange(8 * RATE) / RATE)).astype(np.int16)
        source = np.column_stack((wave, -wave))
        before = source.copy()
        timeline = SimpleNamespace(cues={0: [(1, 0, 8)], 1: []})
        sound = ScrubSound(sample_bank({1: source}), timeline)
        for speed in (1, 1.5, 2, 2.75, 4):
            with self.subTest(speed=speed):
                parts = []
                for n in range(18):
                    song, voice = sound.block(0.5 + n * sound.seconds * speed, speed, False)
                    self.assertFalse(voice.any())
                    parts.append(song)
                pcm = np.concatenate(parts)
                np.testing.assert_array_equal(pcm[:, 0], -pcm[:, 1])
                spectrum = np.abs(np.fft.rfft(pcm[:, 0] * np.hanning(len(pcm))))
                self.assertAlmostEqual(np.argmax(spectrum) * RATE / len(pcm), 440, delta=1)
                self.assertEqual(pcm[0, 0], 0)
                tail, _ = sound.finish()
                self.assertTrue(tail.any())
                self.assertFalse(tail[-1].any())
                self.assertLess(np.abs(np.diff(np.concatenate((*parts, tail))[:, 0])).max(), 800)
        np.testing.assert_array_equal(source, before)
