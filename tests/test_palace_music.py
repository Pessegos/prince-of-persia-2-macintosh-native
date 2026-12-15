"""Level 14 music transitions on the SDL sample clock."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class PalaceMusicTests(unittest.TestCase):
    def setUp(self):
        driver = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        driver.start()
        self.addCleanup(driver.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        # Isolate the outgoing and incoming recordings on separate sides.
        cues = {cue: dict(kind='midi', file='left.wav' if cue in (267, 265, 268) else 'right.wav',
                          duration=2) for cue in (24, 200, 262, 263, 264, 265, 267, 268, 269, 270, 290)}
        spell = dict(cues[269], source_archive='NISMIDI.dat', resource_id=31031)
        for source in ('mac', 'dos-sb', 'dos-mt32', 'dos-speaker'):
            folder = root if source == 'mac' else root / source
            folder.mkdir(exist_ok=True)
            for name, pair in (('left', [10000, 0]), ('right', [0, 10000])):
                write_pcm(folder / (name + '.wav'), np.tile(pair, (96000, 1)))
            (folder / 'manifest.json').write_text(json.dumps({
                'schema': 1, 'cues': cues, 'scene_cues': {'scene-0-31031': spell},
            }))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)
        self.playback = self.audio.playback
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)

    def play(self, cue):
        self.audio.add_song(cue, ambient=cue in (200, 262, 267, 268, 269))
        self.audio.flush()
        return self.playback.channels['music']

    def test_room_and_magic_interruptions_release_only_the_outgoing_song(self):
        for source, cast, shimmer in (('mac', 300, 180), ('dos-sb', 220, 300),
                                      ('dos-mt32', 220, 200)):
            self.audio.set_music_source(source)
            for first, second, ms in ((268, 267, 300), (267, 269, 300), (267, 268, 300),
                                      (269, 270, shimmer), (269, 262, 300), (262, 264, 300),
                                      (200, 290, 300), (262, 290, 300), (262, 265, cast), (290, 265, cast),
                                      (265, 262, 300)):
                with self.subTest(source=source, first=first, second=second):
                    self.audio.reset()
                    old = self.play(first)
                    new = self.play(second)
                    self.assertIsNot(old, new)
                    tail = self.playback.ambient_tails['music']
                    self.assertIs(tail.channel, old)
                    self.assertEqual(len(tail.gain), ms * 48)
                    self.assertIs(new.get_sound(), self.playback.sounds[second])
                    self.assertTrue(self.audio.song_playing(second))
                    self.assertFalse(self.audio.song_playing(first))
                    self.assertEqual(self.audio.music_clock[1], 0)

    def test_spell_wait_is_unchanged_and_chess_continues_across_room_entry(self):
        # NIS 5 waits on 31031 before Chess begins under effect 30500.
        self.audio.play_intro(31031, 0)
        chess = self.play(267)
        self.audio.reset(keep_music=True)
        self.assertIsNone(self.playback.combat_spare)
        self.assertIs(chess.get_sound(), self.playback.sounds[267])
        self.assertTrue(self.audio.song_playing(267))
        self.play(269)
        self.assertIs(self.playback.ambient_tails['music'].channel, chess)

    def test_wall_can_release_to_silence_with_room_music_disabled(self):
        self.audio.set_music_enabled(False)
        old = self.play(265)
        self.audio.stop_song(265)
        self.assertFalse(self.audio.music_busy)
        tail = self.playback.ambient_tails['music']
        self.assertIs(tail.channel, old)
        self.clock.wait(.33)
        self.assertFalse(self.audio.music_busy)
        self.assertFalse(old.get_busy())
        self.assertFalse(tail.positions)

    def test_wall_stops_cast_immediately_even_if_escher_returns_in_the_same_update(self):
        self.play(265)
        self.clock.wait(.04)
        self.audio.stop_song(265)
        self.assertFalse(self.audio.music_busy)
        self.assertFalse(self.audio.song_playing(265))
        self.play(262)
        self.clock.wait(.35)
        self.audio.flush()
        samples = np.concatenate(self.clock.blocks).reshape(-1, 2)
        left, right = samples.T
        # A buffer can be mixed between registering the fade and starting Escher.
        ramp = np.rint(5000 * (1 + np.cos(np.linspace(0, np.pi, 14400))))
        start = np.flatnonzero(left == 10000)[-1] - np.flatnonzero(ramp == 10000)[-1]
        np.testing.assert_array_equal(left[start:start + len(ramp)], ramp)
        self.assertFalse(left[start + len(ramp):].any())
        arrival = np.flatnonzero(right)[0]
        self.assertLessEqual(abs(arrival - start), len(self.clock.blocks[0]) // 2)
        self.assertTrue(np.all(right[arrival:] == 10000))
        self.assertFalse(self.playback.combat_spare.get_busy())

    def test_pause_switch_and_reset_during_shadow_release(self):
        old = self.play(262)
        self.play(290)
        self.clock.wait(.04)
        self.audio.pause(True)
        tail = self.playback.ambient_tails['music']
        position = tail.positions[tail.index]
        self.audio.set_music_source('dos-mt32')
        self.clock.wait(.06)
        self.assertEqual(tail.positions[tail.index], position)
        self.audio.pause(False)
        self.assertTrue(self.audio.song_playing(290))
        self.assertIs(tail.channel, old)
        self.assertIsNot(self.playback.channels['music'], old)
        self.audio.reset()
        self.assertFalse(tail.positions)
        self.assertFalse(any(c.get_busy() for c in self.playback._music_tails()))

    def test_unrelated_foreground_restarts_and_speaker_keep_one_music_channel(self):
        for first, second in ((24, 290), (262, 263), (262, 262), (265, 265)):
            self.audio.reset()
            self.assertIs(self.play(first), self.play(second))
        self.audio.reset()
        self.audio.set_music_source('dos-speaker')
        self.assertIs(self.play(262), self.play(265))
        self.audio.stop_song(265)
        self.assertIsNone(self.playback.combat_spare)
        self.assertFalse(self.audio.music_busy)
        self.audio.set_music_source('mac')
        self.audio.mix_effects = False
        self.assertIs(self.play(267), self.play(269))
