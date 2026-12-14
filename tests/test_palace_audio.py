"""Final palace effects through the mixed sound device and scene audio hook."""

import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from pop2.environments import Final
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class PalaceMixTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.tone = np.arange(3411) + 3000
        write_pcm(root / 'loop.wav', np.column_stack((self.tone, self.tone * 0)))
        write_pcm(root / 'hit.wav', np.tile([0, 9000], (14400, 1)))
        cues = {cue: dict(kind='pcm', mode=1, priority=50, file='hit.wav') for cue in (257, 259, 289)}
        for cue, start, end in ((256, 0, 3411), (258, 1330, 3270)):
            cues[cue] = dict(kind='pcm', mode=1, priority=50, file='loop.wav',
                             loop=dict(rate=48000, start=start, end=end, count=65535))
        (root / 'manifest.json').write_text(json.dumps({'schema': 1, 'cues': cues}))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)
        self.audio.set_music_enabled(False)
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)
        self.state = SimpleNamespace(action=272, selected_sequence_id=242)
        self.magic = SimpleNamespace(fireball=None)
        self.env = Final(SimpleNamespace(sequence_state=self.state, room_id=7, combat=object(),
                                         game=SimpleNamespace(caverns=SimpleNamespace(final_magic=self.magic))))

    def step(self, *cues):
        for cue in cues:
            self.audio.add_sound(cue)
        self.env.ambient_audio(self.audio, None)
        self.audio.flush()

    def check_loop(self, reference):
        out = np.concatenate(self.clock.blocks)[::2]
        start = np.flatnonzero(out)[0]
        np.testing.assert_array_equal(out[start:start + len(reference)], reference)

    def check_impact(self, cue, duration):
        self.assertFalse(self.audio.sound_playing(cue))
        self.clock.wait(.1)
        self.audio.flush()
        out = np.concatenate(self.clock.blocks).reshape(-1, 2)
        hit = np.flatnonzero(out[:, 1])[0]
        self.assertGreater(out[hit, 0], 0)
        self.assertTrue(np.all(out[hit:, 1] == 9000))
        end = np.flatnonzero(out[:, 0])[-1] + 1
        self.assertAlmostEqual((end - hit) / 48000, duration, delta=.013)

    def test_sword_disappearance_last_swirl_releases_into_its_own_final_sound(self):
        self.state.selected_sequence_id = 241
        self.step(256)
        self.clock.wait(.24)
        self.check_loop(np.tile(self.tone, 3))
        self.step(257)
        self.check_impact(256, .04)

    def test_fire_sustains_only_the_flight_and_releases_at_each_kind_of_impact(self):
        for impact in (259, 289):
            with self.subTest(impact=impact):
                self.audio.reset()
                self.clock.blocks.clear()
                self.magic.fireball = None
                self.state.action = 272
                self.step(258)
                self.clock.wait(.045)
                self.state.action = 282
                self.magic.fireball = SimpleNamespace(burst=False, active=True)
                for _ in range(4):
                    self.step(258)
                    self.clock.wait(.05)
                self.check_loop(np.r_[self.tone[:1330], np.tile(self.tone[1330:3270], 5)])
                self.magic.fireball.burst = True
                self.step(258, impact)
                self.check_impact(258, .06)

    def test_interruption_without_impact_releases_the_sound(self):
        for cue, sequence in ((258, 242), (256, 241)):
            with self.subTest(cue=cue):
                self.state.selected_sequence_id, self.state.action = sequence, 272
                self.step(cue)
                self.clock.wait(.025)
                self.state.selected_sequence_id, self.state.action = 2, 15
                self.step()
                self.assertFalse(self.audio.sound_playing(cue))
                self.clock.wait(.10)
                self.audio.flush()
                self.assertFalse(self.clock.blocks[-1].any())
                self.assertFalse(self.audio.effect_busy)
