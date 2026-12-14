"""The rest before exploration resumes after an enemy victory."""

import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from pop2.audio import AudioEngine
from pop2.scene_music import game_position
from tests.mix_clock import MixClock
from tests.test_audio_loop import write_pcm


class VictoryMusicTests(unittest.TestCase):
    def setUp(self):
        driver = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        driver.start()
        self.addCleanup(driver.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.tone = np.zeros((48000 * 4, 2), dtype='<i2')
        # A long internal rest and a final note in the right channel only.
        self.tone[:24000] = 10000
        self.tone[72000:96000, 1] = -5000
        write_pcm(root / 'mac.wav', self.tone)
        cues = {cue: dict(kind='midi', file='mac.wav', duration=4)
                for cue in (63, 137, 189, 73, 124, 24)}
        (root / 'manifest.json').write_text(json.dumps({
            'schema': 1, 'cues': cues, 'level_one': {'bank': 0, 'groups': [0] * 960},
            'ambient': [{'starts': [73], 'counts': [0], 'combat_group': -1}],
        }))
        for source, end in (('dos-sb', 2.5), ('dos-mt32', 3), ('dos-speaker', 4)):
            folder = root / source
            folder.mkdir()
            pcm = self.tone.copy()
            pcm[96000:int(48000 * end)] = 500
            pcm[int(48000 * end):] = 8  # faint reverb all the way to EOF
            write_pcm(folder / 'song.wav', pcm)
            entries = {cue: dict(file='song.wav', duration=4) for cue in (63, 137, 189, 73)}
            if source == 'dos-speaker':
                write_pcm(folder / 'silent.wav', np.zeros((12000, 2), dtype='<i2'))
                entries[137].update(silent=True, file='silent.wav')
            (folder / 'manifest.json').write_text(json.dumps({'schema': 1, 'cues': entries}))
        self.audio = AudioEngine(root)
        self.addCleanup(self.audio.close)

    def play(self, cue):
        self.audio.add_song(cue)
        self.audio.flush()

    def playhead(self, at):
        return patch.object(self.audio.victory_clock, 'elapsed', return_value=at)

    def test_only_the_background_fades_out_at_the_selected_victory_tempo(self):
        a = self.audio
        for source, releases in (('mac', (300, 60, 300)), ('dos-sb', (180, 50, 100)),
                                 ('dos-mt32', (200, 80, 120)), ('dos-speaker', (0, 0, 0))):
            for cue, ms in zip((63, 137, 189), releases):
                with self.subTest(source=source, cue=cue):
                    a.reset()
                    a.set_music_source(source)
                    a.add_song(73, ambient=True)
                    a.flush()
                    previous = a.playback.channels['music']
                    self.play(cue)
                    channel = a.playback.channels['music']
                    self.assertTrue(a.song_playing(cue))
                    self.assertEqual(a.music_clock[1], 0)
                    self.assertFalse(a.current_music_ambient)
                    if ms:
                        self.assertIsNot(channel, previous)
                        self.assertIs(channel.get_sound(), a.playback.sounds[cue])
                        tail = a.playback.ambient_tails['music']
                        self.assertIs(tail.channel, previous)
                        self.assertEqual(len(tail.gain), ms * 48)
                        self.assertAlmostEqual(a.music_end, a.playing_song[1]['victory_end'] + .650)
                    else:
                        self.assertIs(channel, previous)
                        self.assertEqual(a.playback.music_sounding, cue != 137)

    def test_victory_does_not_mix_with_an_unrelated_foreground_song(self):
        self.play(24)
        previous = self.audio.playback.channels['music']
        self.play(63)
        self.assertIs(self.audio.playback.channels['music'], previous)
        self.assertIs(previous.get_sound(), self.audio.playback.sounds[63])

    def test_return_follows_the_last_note_of_each_recording_and_keeps_its_tail(self):
        a = self.audio
        for source, end in (('mac', 2), ('dos-sb', 2.5), ('dos-mt32', 3)):
            for cue in (63, 137, 189):
                with self.subTest(source=source, cue=cue):
                    a.reset()
                    a.set_music_source(source)
                    self.play(cue)
                    outgoing = a.playback.channels['music']
                    original = outgoing.get_sound().get_raw()
                    self.assertAlmostEqual(a.music_end, end + .650)
                    for at in (1.3, end + .549):
                        with self.playhead(at):
                            a.ambient(0, 0, 0)
                        self.assertIsNone(a.pending_song)
                    with self.playhead(end + .650):
                        a.ambient(0, 0, 0)
                        a.flush()
                    self.assertTrue(a.song_playing(73))
                    self.assertIs(a.playback.music_tail, outgoing)
                    self.assertEqual(outgoing.get_sound().get_raw(), original)
                    self.assertEqual(a.cues[cue]['duration'], 4)

    def test_return_between_ticks_keeps_the_rest_and_the_whole_incoming_phrase(self):
        a = self.audio
        self.play(189)
        with self.playhead(2.575):
            a.ambient(0, 0, 0)
            a.flush()
        self.assertAlmostEqual(a.music_clock[1], -.075)
        channel = a.playback.channels['music']
        self.assertEqual(channel.get_sound().get_raw(),
                         bytes(3600 * 4) + a.playback.sounds[73].get_raw())
        self.assertTrue(a.playback.music_tail.get_busy())

    def test_hotkey_in_the_silent_lead_in_keeps_the_remaining_rest(self):
        a = self.audio
        self.play(189)
        with self.playhead(2.575):
            a.ambient(0, 0, 0)
            a.flush()
        with patch.object(a, 'music_elapsed', return_value=-.035):
            a.set_music_source('dos-sb')
        self.assertEqual(a.music_clock[1], -.035)
        self.assertEqual(a.playback.channels['music'].get_sound().get_raw(),
                         bytes(1680 * 4) + a.playback.sounds[73].get_raw())

    def test_return_counts_leading_silence_but_keeps_the_quietest_attack(self):
        a = self.audio
        self.play(63)
        sound = a.playback.sounds[73]
        pcm = np.frombuffer(sound, dtype='<i2').reshape(-1, 2)
        pcm[:24000] = 0
        pcm[24000, 1] = -1
        original = sound.get_raw()
        with self.playhead(2.575):
            a.ambient(0, 0, 0)
            a.flush()
        self.assertAlmostEqual(a.music_clock[1], .425)
        incoming = a.playback.channels['music'].get_sound()
        self.assertEqual(incoming.get_raw(), original[20400 * 4:])
        self.assertEqual(sound.get_raw(), original)

    def test_hotkey_during_recorded_silence_does_not_skip_the_new_first_note(self):
        a = self.audio
        self.play(63)
        # The Mac version has 500 ms of recorded silence. The card starts
        # immediately. Switch 35 ms before the first note is due.
        pcm = np.frombuffer(a.playback.sounds[73], dtype='<i2').reshape(-1, 2)
        pcm[:24000] = 0
        pcm[24000:48000] = 10000
        with self.playhead(2.575):
            a.ambient(0, 0, 0)
            a.flush()
        with patch.object(a, 'music_elapsed', return_value=.465):
            a.set_music_source('dos-sb')
        self.assertAlmostEqual(a.music_clock[1], -.035)
        self.assertEqual(a.playback.channels['music'].get_sound().get_raw(),
                         bytes(1680 * 4) + a.playback.sounds[73].get_raw())

    def test_no_early_ambient_for_reinforcements_or_scripted_music(self):
        a = self.audio
        self.play(189)
        with self.playhead(2.649):
            a.ambient(0, 0, 0, combat_pending=True)
            a.ambient(0, 0, 0, special=124, special_when_idle=True)
            self.assertIsNone(a.pending_song)
            self.play(24)
            self.assertTrue(a.song_playing(24))

    def test_no_extra_wait_or_trimming_for_other_songs_or_speaker(self):
        a = self.audio
        for cue in (73, 124, 24):
            self.play(cue)
            self.assertIsNone(a.music_end)
        a.reset()
        a.set_music_source('dos-speaker')
        for cue in (63, 137, 189):
            self.play(cue)
            self.assertEqual(a.music_end, 4)
            self.assertEqual(a.playback.music_sounding, cue != 137)

    def test_sample_clock_stops_on_pause_and_restarts_at_zero_after_reset(self):
        a = self.audio
        mixer = MixClock()
        self.addCleanup(mixer.close)
        self.play(189)
        mixer.wait(.1)
        a.pause(True)
        heard = a.music_elapsed()
        self.assertGreaterEqual(heard, .1)
        mixer.wait(.05)
        self.assertEqual(a.music_elapsed(), heard)
        a.pause(False)
        mixer.wait(.06)
        self.assertGreater(a.music_elapsed(), heard)
        a.reset()
        self.assertIsNone(a.music_elapsed())
        self.play(63)
        self.assertLess(a.music_elapsed(), heard)

    def test_short_rest_is_not_padded_and_louder_tail_is_not_clipped(self):
        a = self.audio
        a.set_music_source('dos-mt32')
        pcm = np.frombuffer(a.playback.sounds[137], dtype='<i2')
        pcm[-48000:] = 400
        self.play(137)
        self.assertEqual(a.music_end, 4)
        self.assertTrue(a.song_playing(137))

    def test_hotkey_follows_the_phrase_and_does_not_replay_notes_during_the_rest(self):
        a = self.audio
        self.play(189)
        with self.playhead(1.6):
            a.set_music_source('dos-mt32')
        self.assertAlmostEqual(a.music_clock[1], 2.4)
        self.assertAlmostEqual(a.music_end, 3.65)
        a.pause(True)
        outgoing = a.playback.channels['music']
        a.set_music_source('mac')
        with self.playhead(3.1):
            a.pause(False)
        self.assertIs(a.playback.channels['music'], outgoing)
        self.assertAlmostEqual(a.music_end, 3.65)
        with self.playhead(3.65):
            a.ambient(0, 0, 0)
            a.flush()
        self.assertTrue(a.song_playing(73))
        self.assertIsNone(a.music_end)

    def test_switching_between_cards_keeps_the_same_sequencer_position(self):
        sb = dict(duration=4, music_source='dos-sb', victory_end=2.5)
        mt = dict(duration=4, music_source='dos-mt32', victory_end=3)
        self.assertEqual(game_position(63, sb, mt, 1.7), 1.7)
        self.assertIsNone(game_position(63, mt, sb, 2.6))

    def test_speaker_can_play_effects_when_selected_during_rest(self):
        a = self.audio
        self.play(137)
        with self.playhead(2.2):
            a.set_music_source('dos-speaker')
            self.assertTrue(a.song_playing(137))
            self.assertFalse(a.playback._song_sounds())
            self.assertAlmostEqual(a.music_end, 2.65)

    def test_gameplay_cue_in_the_silent_part_does_not_replace_a_scene_wait(self):
        a = self.audio
        a._track_song(189, a.cues[189], 0, scene=True)
        self.assertIsNone(a.music_end)
        self.assertIsNone(a.victory_clock)
