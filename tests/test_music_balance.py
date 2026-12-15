"""Playback trims with synthetic stereo recordings and the real SDL mixer."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import wave

import numpy as np

from pop2.audio import AudioEngine, DOS_MUSIC_SOURCES, trim_song
from pop2.cutscene_viewer import ReplayAudio
from pop2.dos_music_preparation import RENDERINGS
from pop2.music_levels import RENDERINGS as BALANCED_RENDERINGS, SONG_DB


class MusicBalanceTests(unittest.TestCase):
    def test_table_tracks_the_prepared_versions(self):
        self.assertEqual(BALANCED_RENDERINGS, RENDERINGS)
        self.assertEqual(tuple(BALANCED_RENDERINGS), DOS_MUSIC_SOURCES)
        self.assertEqual(len(SONG_DB), 203)
        self.assertEqual([sum(row[i] is not None for row in SONG_DB.values()) for i in range(3)],
                         [202, 202, 70])

    def test_peak_guard_scales_both_channels_together_without_wrapping(self):
        samples = np.array([2000, -1000, -20000, 10000, 0, 1000], dtype='<i2')
        original = samples.copy()
        trim_song(samples, 18)
        self.assertAlmostEqual(int(samples[2]), -32767 * 10 ** (-1 / 20), delta=1)
        np.testing.assert_allclose(samples, original * (samples[2] / original[2]), atol=1)
        hot = np.array([-32768, 32767], dtype='<i2')
        trim_song(hot, 18)
        self.assertEqual(hot.tolist(), [-32768, 32767])


class PlaybackTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.pcm = np.tile(np.array([1400, -2300, -600, 900], dtype='<i2'), 48000)
        with wave.open(str(self.root / 'song.wav'), 'wb') as stream:
            stream.setparams((2, 2, 48000, 0, 'NONE', ''))
            stream.writeframes(self.pcm.tobytes())
        song = {'kind': 'midi', 'file': 'song.wav', 'duration': 2.0}
        cues = {str(cue): song for cue in (24, 32, 40, 187, 267, 10019, 999)}
        scene = {**song, 'source_archive': 'NISMIDI.dat', 'resource_id': 25009}
        mac = {'schema': 1, 'cues': {**cues, '7': {**song, 'kind': 'pcm'}},
               'scene_cues': {'scene-0-25009': scene}}
        (self.root / 'manifest.json').write_text(json.dumps(mac), encoding='ascii')
        for source in DOS_MUSIC_SOURCES:
            bank = self.root / source
            bank.mkdir()
            (bank / 'song.wav').write_bytes((self.root / 'song.wav').read_bytes())
            manifest = {'schema': 1, 'rendering': RENDERINGS[source], 'cues': dict(cues),
                        'nis': {'25009': song}, 'effects': {'7': song}}
            if source == 'dos-speaker':
                manifest['cues']['40'] = {**song, 'silent': True}
            (bank / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            self.audio = AudioEngine(self.root)
        self.addCleanup(self.audio.close)
        self.mixer = self.audio.playback

    def expected(self, key, source):
        db = SONG_DB[key][DOS_MUSIC_SOURCES.index(source)]
        return np.rint(self.pcm * 10 ** (db / 20)).astype('<i2').tobytes()

    def test_same_wav_different_cues_and_cached_aliases(self):
        sounds = self.mixer.sounds
        self.assertEqual(sounds[40].get_raw(), self.pcm.tobytes())
        for source in DOS_MUSIC_SOURCES:
            self.audio.set_music_source(source)
            for key in (24, 32, 187, 'scene-0-25009'):
                self.assertEqual(sounds[key].get_raw(), self.expected(key, source))
            self.assertEqual(sounds[7].get_raw(), self.pcm.tobytes())
            self.assertEqual(sounds[999].get_raw(), self.pcm.tobytes())
            if source != 'dos-speaker':
                self.assertIs(sounds[267], sounds[10019])
                self.assertEqual(sounds[267].get_raw(), self.expected(267, source))
        self.assertNotIn('music_db', self.audio.cues[40])
        self.audio.set_music_source('mac')
        self.assertEqual(sounds[24].get_raw(), self.pcm.tobytes())

    def test_crossfade_and_preview_keep_the_trim_and_the_slider_gain_independent(self):
        self.audio.set_volume_level('music', 50)
        self.audio.add_song(40, ambient=True)
        self.audio.flush()
        self.audio.music_clock = [None, .5]
        self.audio.set_music_source('dos-sb')
        channel = self.mixer.channels['music']
        self.assertEqual(channel.get_volume(), .25)
        skip = 48000 * 4 * 150 // 1000
        incoming = channel.get_sound().get_raw()
        self.assertEqual(incoming[skip:], self.expected(40, 'dos-sb')[48000 * 2 + skip:])
        self.audio.play_volume_sample('music')
        preview = self.mixer.volume_sample_channel
        self.assertEqual(preview.get_sound().get_raw(), self.expected(24, 'dos-sb'))
        self.assertEqual(preview.get_volume(), .25)
        self.audio.set_sound_enabled(False)
        self.assertEqual(channel.get_volume(), 0)

    def test_private_viewer_seek_uses_its_own_arrangement(self):
        key = 'scene-0-25009'
        original = self.mixer.sounds[key]
        viewer = ReplayAudio(self.audio)
        self.addCleanup(viewer.close)
        viewer.set_music_source('dos-mt32')
        viewer.play_intro(25009, 0, offset=.5)
        tail = viewer.channels['music'].get_sound().get_raw()
        self.assertEqual(tail, self.expected(key, 'dos-mt32')[48000 * 2:])
        self.assertIs(self.mixer.sounds[key], original)
        self.assertEqual(original.get_raw(), self.pcm.tobytes())
        self.audio.set_music_source('dos-mt32')
        self.assertEqual(self.mixer.sounds[key].get_raw(), self.expected(key, 'dos-mt32'))

    def test_fallback_keeps_the_original_macintosh_level(self):
        self.audio.set_music_source('dos-sb')
        (self.root / 'dos-sb' / 'song.wav').unlink()
        self.assertEqual(self.mixer.sounds[40].get_raw(), self.pcm.tobytes())
        self.assertEqual(self.mixer.sounds[24].get_raw(), self.pcm.tobytes())

    def test_speaker_scene_repair_preserves_song_levels(self):
        source = 'dos-speaker'
        path = self.root / source / 'manifest.json'
        bank = json.loads(path.read_text(encoding='ascii'))
        self.audio.set_music_source(source)
        expected = self.expected(24, source)
        self.assertNotEqual(expected, self.pcm.tobytes())
        for revision in (3, 4, 5):
            with self.subTest(revision=revision):
                bank['rendering'] = revision
                path.write_text(json.dumps(bank), encoding='ascii')
                self.audio.read_dos_music(source)
                self.assertEqual(self.mixer.sounds[24].get_raw(),
                                 self.pcm.tobytes() if revision == 3 else expected)

    def test_repreparing_a_bank_applies_only_the_matching_trim_once(self):
        source = 'dos-sb'
        path = self.root / source / 'manifest.json'
        current = path.read_text(encoding='ascii')
        older = dict(json.loads(current), rendering=RENDERINGS[source] - 1)
        path.write_text(json.dumps(older), encoding='ascii')
        self.audio.read_dos_music(source)
        self.audio.set_music_source(source)
        self.assertEqual(self.mixer.sounds[40].get_raw(), self.pcm.tobytes())
        path.write_text(current, encoding='ascii')
        for _ in range(2):
            self.audio.read_dos_music(source)
            self.assertEqual(self.mixer.sounds[40].get_raw(), self.expected(40, source))
