"""Audio for moving temple stones, measured at the SDL mixer output."""

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from pop2.paths import ASSET_DIR
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class RockAudioTests(unittest.TestCase):
    def setUp(self):
        driver = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        driver.start()
        self.addCleanup(driver.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        # Unique attack, sustain and unused end, on the left channel.
        left = np.r_[np.arange(1300) + 6000, np.arange(1600) + 1000, np.full(100, 16000)]
        self.source = np.column_stack((left, np.zeros(len(left)))).astype('<i2')
        write_pcm(root / 'rock.wav', self.source)
        write_pcm(root / 'impact.wav', np.tile([0, 9000], (48000, 1)))
        (root / 'manifest.json').write_text(json.dumps({
            'schema': 1,
            'cues': {192: dict(kind='pcm', mode=1, priority=35, file='rock.wav',
                               loop=dict(rate=48000, start=1300, end=2900, count=65535)),
                     193: dict(kind='pcm', mode=1, priority=4, file='impact.wav')},
        }))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)
        self.p = self.audio.playback
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)

    def move(self):
        self.audio.add_sound(192)
        self.audio.flush()
        return self.p.effects[192]

    def test_intro_once_and_only_sustain_across_multiple_wraps_and_requests(self):
        original = self.p.sounds[192].get_raw()
        channel = self.move()
        for _ in range(5):
            self.clock.wait(.045)
            self.assertIs(self.move(), channel)
        recorded = np.concatenate(self.clock.blocks)[::2]
        first = np.flatnonzero(recorded)[0]
        # At every join blend the last 2 ms into the audio immediately
        # before the loop start, without shortening the original period.
        ref = self.source[:, 0].copy()
        gain = (1 + np.cos(np.linspace(0, np.pi, 96))) / 2
        ref[2804:2900] = np.rint(ref[2804:2900] * gain + ref[1204:1300] * (1 - gain))
        expected = np.r_[ref[:1300], np.tile(ref[1300:2900], 5)]
        np.testing.assert_array_equal(recorded[first:first + len(expected)], expected)
        self.assertEqual(self.p.sounds[192].get_raw(), original)
        self.assertTrue(self.audio.death_ready())

    def test_stop_releases_once_in_place_without_stopping_or_delaying_the_impact(self):
        channel = self.move()
        self.clock.wait(.035)
        self.audio.stop_sound(192)
        self.assertFalse(self.audio.sound_playing(192))
        self.assertTrue(channel.get_busy())
        self.audio.add_sound(193)
        self.audio.flush()
        self.clock.wait(.02)
        self.audio.stop_sound(192)
        self.clock.wait(.065)
        self.audio.flush()
        self.assertFalse(channel.get_busy())
        self.assertTrue(self.audio.sound_playing(193))
        out = np.concatenate(self.clock.blocks).reshape(-1, 2)
        hit = np.flatnonzero(out[:, 1])[0]
        self.assertGreater(out[hit, 0], 0)
        self.assertTrue(np.all(out[hit:, 1] == 9000))
        end = np.flatnonzero(out[:, 0])[-1] + 1
        self.assertAlmostEqual((end - hit) / 48000, .060, delta=.013)
        self.assertTrue(np.all(out[end-100:end, 0] < 30))

    def test_pause_resume_retrigger_reset_and_channel_reuse(self):
        channel = self.move()
        self.clock.wait(.04)
        self.audio.stop_sound(192)
        self.audio.pause(True)
        self.clock.wait(.09)
        self.assertTrue(channel.get_busy())
        self.audio.pause(False)
        self.clock.blocks.clear()
        self.assertIs(self.move(), channel)
        self.clock.wait(.025)
        out = np.concatenate(self.clock.blocks)[::2]
        self.assertIn(self.source[:800, 0].tobytes(), out.tobytes())
        self.audio.reset()
        self.assertFalse(channel.get_busy())
        self.audio.add_sound(193)
        self.audio.flush()
        self.clock.wait(.04)
        self.assertTrue(self.audio.sound_playing(193))
        self.assertFalse(self.clock.blocks[-1][::2].any())

    def test_one_stone_stops_while_another_keeps_moving(self):
        from pop2.environments import Temple
        from pop2.slide_rocks import SlideRocks
        from tests.test_slide_rocks import FakeTerrain

        # A marked stone reaches control 100, a second travels two pixels.
        state = SimpleNamespace(action=0, actor_type=0, sound_events=[])
        scene = SimpleNamespace(sequence_state=state, terrain_motion=None,
                                game=SimpleNamespace(caverns=SimpleNamespace()),
                                level_map=FakeTerrain({}), player_collision_bounds=lambda: (0, 0, 10, 10),
                                combat=SimpleNamespace(player=None, _supporting_column=lambda _: 0))
        rocks = SlideRocks([(310, 235, 1, 1, -2, 6, 1, 408), (408, 116, 1, 0, -2, 6, 0, 408)])
        channel = self.move()
        self.clock.wait(.035)
        Temple(scene).advance_rocks(rocks, self.audio)
        self.assertIn(('stop', 192), rocks.sounds)
        self.assertIn(('play', 192), rocks.sounds)
        self.audio.drain(state)
        self.audio.flush()
        self.assertIs(self.p.effects.get(192), channel)
        self.assertIsNone(self.p.effect_loops[192].tail.channel)

    def test_missing_stop_cannot_leave_an_infinite_loop(self):
        import time
        channel = self.move()
        deadline = time.monotonic() + 2
        while channel.get_busy() and time.monotonic() < deadline:
            self.clock.wait(.035)
        self.assertFalse(channel.get_busy())
        self.assertFalse(self.audio.sound_playing(192))
        self.assertFalse(self.p.effect_loops[192].positions)

    def test_mute_and_reset_retire_a_fading_rock(self):
        for stop in (lambda: self.audio.set_sound_enabled(False), self.audio.reset):
            self.audio.set_sound_enabled(True)
            channel = self.move()
            self.audio.stop_sound(192)
            self.assertTrue(channel.get_busy())
            stop()
            self.assertFalse(channel.get_busy())

    @unittest.skipUnless((ASSET_DIR / 'audio/cue-192.wav').is_file(), 'Needs the original rock recording')
    def test_original_import_without_loop_metadata(self):
        from pop2.audio_loop import rock_loop_bounds

        self.assertEqual(rock_loop_bounds(ASSET_DIR / 'audio/cue-192.wav', {}, 48000),
                         (round(3184 * 48000 / 11025), round(17471 * 48000 / 11025)))
