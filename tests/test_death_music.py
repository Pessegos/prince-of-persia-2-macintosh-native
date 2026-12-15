"""Death cues keep their own attack and the existing retry gate."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from pop2.rebirth import DeathState
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class DeathMusicTests(unittest.TestCase):
    def setUp(self):
        driver = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        driver.start()
        self.addCleanup(driver.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        cues = {cue: dict(kind='midi', file='left.wav' if cue == 42 else 'right.wav', duration=1)
                for cue in (6, 24, 38, 42, 188, 263, 285)}
        for source in ('mac', 'dos-mt32', 'dos-sb', 'dos-speaker'):
            folder = root if source == 'mac' else root / source
            folder.mkdir(exist_ok=True)
            for name, pair in (('left', [10000, 0]), ('right', [0, 9000])):
                write_pcm(folder / (name + '.wav'), np.tile(pair, (48000, 1)))
            (folder / 'manifest.json').write_text(json.dumps({
                'schema': 1, 'cues': cues, 'death_cues': [6, 188, 285, 38],
            }))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)
        self.playback = self.audio.playback

    def start_song(self, cue=42):
        self.audio.add_song(cue, ambient=cue == 42)
        self.audio.flush()
        return self.playback.channels['music']

    def test_only_the_interrupted_theme_fades_as_soon_as_retry_is_allowed(self):
        clock = MixClock(keep_blocks=True)
        self.addCleanup(clock.close)
        self.start_song()
        clock.wait(.04)
        death = DeathState(counter=6)
        death.advance(185, 1 / 12, self.audio)
        self.assertTrue(death.can_restart)
        self.assertFalse(death.prompt_visible)
        self.audio.flush()
        clock.wait(.35)
        left, right = np.concatenate(clock.blocks).reshape(-1, 2).T
        start = np.flatnonzero(right)[0]
        self.assertTrue((right[start:] == 9000).all())
        ramp = np.rint(5000 * (1 + np.cos(np.linspace(0, np.pi, 14400))))
        fade = np.flatnonzero(left == 10000)[-1] - np.flatnonzero(ramp == 10000)[-1]
        # SDL can mix a block between registering the release and starting the cue.
        self.assertLessEqual(abs(start - fade), len(clock.blocks[0]) // 2)
        np.testing.assert_array_equal(left[fade:fade + len(ramp)], ramp)
        self.assertFalse(left[fade + len(ramp):].any())
        death.advance(185, 1 / 12, self.audio)
        self.assertFalse(death.prompt_visible)

    def test_immediate_retry_clears_the_fade_and_death_song(self):
        old = self.start_song()
        self.audio.death_song(0)
        self.audio.flush()
        tail = self.playback.ambient_tails['music']
        self.assertTrue(tail.positions)
        self.audio.reset()
        self.assertFalse(tail.positions)
        self.assertFalse(old.get_busy())
        self.assertFalse(self.audio.music_busy)

    def test_switch_before_flush_uses_the_new_spike_arrangement(self):
        self.start_song()
        self.audio.death_song(2)
        self.audio.set_music_source('dos-sb')
        self.audio.flush()
        self.assertEqual(len(self.playback.ambient_tails['music'].gain), 40 * 48)

    def test_release_uses_the_arrangement_played_for_the_death(self):
        for source, times in (('mac', (300, 180, 300)), ('dos-mt32', (300, 70, 80)),
                              ('dos-sb', (300, 40, 40))):
            for method, ms in enumerate(times):
                with self.subTest(source=source, method=method):
                    self.audio.reset()
                    self.audio.set_music_source(source)
                    old = self.start_song()
                    self.audio.death_song(method)
                    self.audio.flush()
                    tail = self.playback.ambient_tails['music']
                    self.assertIs(tail.channel, old)
                    self.assertEqual(len(tail.gain), 48 * ms)
                    self.assertEqual(self.audio.current_music, (6, 188, 285)[method])

    def test_unrelated_songs_and_single_voice_modes_keep_direct_replacement(self):
        for source, mixed, cue in (('mac', True, 24), ('dos-speaker', True, 42), ('mac', False, 42)):
            with self.subTest(source=source, mixed=mixed, cue=cue):
                self.audio.reset()
                self.audio.set_music_source(source)
                self.audio.mix_effects = mixed
                old = self.start_song(cue)
                self.audio.death_song(0)
                self.audio.flush()
                self.assertIs(self.playback.channels['music'], old)
                self.assertEqual(self.audio.current_music, 6)

    def test_a_rejected_death_cannot_fade_another_pending_song(self):
        old = self.start_song()
        self.audio.add_song(188)
        self.audio.death_song(0)
        self.audio.flush()
        self.assertIs(self.playback.channels['music'], old)
        self.assertEqual(self.audio.current_music, 188)

    def test_magic_death_in_an_older_manifest_still_releases_the_room_theme(self):
        self.start_song()
        self.audio.death_song(17)
        self.audio.flush()
        self.assertEqual(self.audio.current_music, 263)
        self.assertEqual(len(self.playback.ambient_tails['music'].gain), 30 * 48)

    def test_rooftop_demo_requests_the_death_song_by_cue(self):
        from pop2.attract import DemoPlayer
        from tests.test_attract import fixture

        old = self.start_song()
        data = fixture()
        frame = data["frames"][0]
        frame["actors"][5][15] = 0
        frame["sounds"] = [["song", 38, 0]]
        DemoPlayer(data, self.audio)
        self.assertIs(self.playback.ambient_tails['music'].channel, old)
        self.assertEqual(self.audio.current_music, 38)
