import json
import os
import unittest
from unittest.mock import patch
import wave

import numpy as np

from pop2.audio import AudioEngine, MixerPlayback, scene_sound_key
from pop2.music_transition import fade_pcm, horse_music_ending, temple_rise
from pop2.paths import ASSET_DIR
from tests.mix_clock import MixClock
from tests.test_audio import TimedPlayback


class MusicEnvelopeTests(unittest.TestCase):
    def test_temple_entrance_matches_the_remaining_fade_and_card_attack(self):
        self.assertEqual(temple_rise(17.54, 'mac'), 1)
        for source in ('dos-sb', 'dos-mt32'):
            self.assertEqual(temple_rise(17.54, source), 1.25)
            self.assertEqual(temple_rise(18.5, source), .5)
        self.assertEqual(temple_rise(18.99, 'mac'), .35)

    def test_fades_keep_unaffected_pcm_and_channel_balance(self):
        samples = np.tile(np.array([10000, -10000], dtype='<i2'), (4000, 1))
        raw = samples.tobytes()
        faded = np.frombuffer(fade_pcm(raw, 1000, 2, into=1, out=1.25), dtype='<i2').reshape(-1, 2)
        self.assertEqual(len(faded), len(samples))
        np.testing.assert_array_equal(faded[1000:2750], samples[1000:2750])
        np.testing.assert_array_equal(faded[0], [0, 0])
        np.testing.assert_array_equal(faded[-1], [0, 0])
        np.testing.assert_array_equal(faded[:, 0], -faded[:, 1])
        self.assertLess(np.abs(np.diff(faded[:1000, 0].astype('i4'))).max(), 20)
        self.assertEqual(raw, samples.tobytes())

    def test_horse_ending_removes_padding_and_fades_only_the_last_phrase(self):
        samples = np.concatenate((np.full((3000, 2), 10000, dtype='<i2'),
                                  np.zeros((5000, 2), dtype='<i2')))
        ending = np.frombuffer(horse_music_ending(samples.tobytes(), 1000, 2), dtype='<i2').reshape(-1, 2)
        self.assertEqual(len(ending), 3100)
        np.testing.assert_array_equal(ending[:1850], samples[:1850])
        self.assertGreater(ending[2000, 0], ending[2500, 0])
        self.assertGreater(ending[2500, 0], ending[2999, 0])
        self.assertFalse(ending[-100:].any())
        silent = bytes(800)
        self.assertEqual(horse_music_ending(silent, 1000, 2), silent)

    def test_long_horse_theme_ends_with_a_short_fade_after_the_movie(self):
        samples = np.full((32000, 2), 10000, dtype='<i2')
        ending = np.frombuffer(horse_music_ending(samples.tobytes(), 1000, 2), dtype='<i2').reshape(-1, 2)
        self.assertEqual(len(ending), 19000)
        np.testing.assert_array_equal(ending[:17750], samples[:17750])
        self.assertGreater(ending[18000, 0], ending[18500, 0])
        np.testing.assert_array_equal(ending[-1], [0, 0])


class RecordingPlayback(TimedPlayback):
    def __init__(self, cues):
        super().__init__(cues)
        self.plays = []

    def play(self, bus, cue, *, fade_in=0):
        super().play(bus, cue)
        self.plays.append((bus, cue, fade_in))

    def retain_horse(self):
        self.remaining['horse'] = self.remaining['music']
        self.remaining['music'] = 0


INSTALLED = all((ASSET_DIR / name).is_file() for name in (
    'temple.json', 'Temple.rsrc', 'audio/scene-0-25006.wav', 'audio/manifest.json'))


@unittest.skipUnless(INSTALLED, 'Imported horse and temple music required')
class HorseMusicHandoffTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        manifest = json.loads((ASSET_DIR / 'audio/manifest.json').read_text())
        cues = {int(key): dict(value) for key, value in manifest['cues'].items()}
        cues.update({key: dict(value) for key, value in manifest['scene_cues'].items()})
        with wave.open(str(ASSET_DIR / 'audio/scene-0-25006.wav'), 'rb') as stream:
            raw = stream.readframes(stream.getnframes())
            rate, channels = stream.getframerate(), stream.getnchannels()
        # Supply the actual mixer's transformed duration to the deterministic
        # clock; the SDL test below independently checks that PCM transform.
        cues[scene_sound_key(25006, 0)]['duration'] = len(horse_music_ending(raw, rate, channels)) / (2 * channels * rate)
        self.playback = RecordingPlayback(cues)
        self.scene.audio = self.audio = AudioEngine(playback=self.playback)
        self.scene.load_level(9)

    def ride(self, until=None):
        from pop2.environments import Ruins

        Ruins(self.scene).finish_exit()
        player = self.scene.intro
        while not player.done and (until is None or player.time < until):
            delta = max(0, player.wait_until - player.time)
            self.playback.advance(delta)
            player.advance(delta)
        return player

    def test_natural_finish_fades_in_ambience_once_under_the_original_ending(self):
        self.ride()
        music_plays = [play for play in self.playback.plays if play[0] == 'music']
        self.scene.finish_tree()
        self.assertEqual((self.scene.game.level.number, self.scene.room_id), (10, 21))
        self.assertEqual(self.audio.current_music, 25006)
        remaining = self.playback.remaining['music']
        self.assertGreater(remaining, 1.4)
        self.assertLess(remaining, 1.6)
        self.audio.music_clock = [None, 19 - remaining]
        self.scene.advance_audio()
        ambient = self.audio.current_music
        self.assertIn(ambient, range(200, 216))
        self.assertEqual([p for p in self.playback.plays if p[0] == 'music'],
                         [*music_plays, ('music', ambient, 1.0)])
        self.assertEqual(self.playback.remaining['horse'], remaining)
        self.assertAlmostEqual(self.audio.horse_start, 17.542721, places=5)
        self.audio.pause(True)
        self.playback.advance(20)
        self.assertEqual(self.playback.remaining['horse'], remaining)
        self.assertEqual(self.playback.remaining['music'], self.playback.cues[ambient]['duration'])
        self.audio.pause(False)
        self.playback.advance(remaining - .01)
        self.scene.advance_audio()
        self.assertTrue(self.playback.busy('horse'))
        self.assertEqual(self.audio.current_music, ambient)
        self.playback.advance(.01)
        self.scene.advance_audio()
        self.assertFalse(self.playback.busy('horse'))
        self.assertEqual(self.audio.current_music, ambient)
        self.assertEqual(len([p for p in self.playback.plays if p[0] == 'music']), len(music_plays) + 1)
        self.playback.advance(60)
        self.scene.advance_audio()
        self.assertEqual(self.playback.plays[-1][2], 0)
        self.assertIsNone(self.audio.horse_start)

    def test_disabling_ambience_preserves_the_ride_and_never_restarts_it(self):
        self.ride()
        self.scene.finish_tree()
        self.audio.set_music_enabled(False)
        self.scene.advance_audio()
        self.assertEqual(self.audio.current_music, 25006)
        self.playback.advance(2)
        self.audio.set_music_enabled(True)
        self.scene.advance_audio()
        self.assertNotIn('horse', self.playback.remaining)
        self.assertIn(self.audio.current_music, range(200, 216))
        self.assertIsNone(self.audio.horse_start)

    def test_skip_does_not_carry_or_delay_the_temple_music(self):
        self.ride(until=17)
        self.scene.finish_tree(skipped=True)
        self.assertIsNone(self.audio.current_music)
        self.assertFalse(self.audio.music_fade_in_pending)
        self.scene.advance_audio()
        self.assertIn(self.audio.current_music, range(200, 232))
        self.assertEqual(self.playback.plays[-1][2], 0)

    def test_restart_cancels_the_retained_theme_and_its_pending_fade(self):
        self.ride()
        self.scene.finish_tree()
        self.scene.load_level(10)
        self.assertIsNone(self.audio.current_music)
        self.assertFalse(self.audio.music_fade_in_pending)
        self.scene.advance_audio()
        self.assertEqual(self.playback.plays[-1][2], 0)

    def test_a_foreground_song_can_interrupt_the_retained_theme(self):
        self.ride()
        self.scene.finish_tree()
        self.audio.add_song(253)
        self.audio.flush()
        self.assertEqual(self.audio.current_music, 253)
        self.assertEqual(self.playback.plays[-1], ('music', 253, 0))
        self.assertFalse(self.audio.music_fade_in_pending)


@unittest.skipUnless(INSTALLED, 'Imported horse and temple music required')
class MixerMusicEnvelopeTests(unittest.TestCase):
    def engine(self):
        from pop2.game_session import GameResources
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            audio = AudioEngine()
        self.addCleanup(audio.close)
        audio.configure_level(GameResources.load().level(10).data)
        return audio

    def arrive(self, audio):
        audio.play_intro(25006, 0, offset=17.55)
        ride = audio.playback.channels['music']
        self.assertTrue(audio.carry_story_music(25006))
        audio.reset(keep_music=True)
        audio.music_clock = [None, 17.55]
        with patch.object(audio.rng, 'randrange', return_value=0):
            audio.ambient(21, 2, 0)
        audio.flush()
        return ride

    def test_level_nine_leap_releases_ambience_under_the_first_shot(self):
        from pop2.environments import Ruins
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        scene = self.scene
        scene.load_level(9)
        scene.prepare_story_scene('temple.json')
        audio = scene.audio = self.engine()
        audio.configure_level(scene.level_map.level)
        audio.ambient(7, 0, 0)
        audio.flush()
        self.assertIn(audio.current_music_group, (0, 1))
        playback = audio.playback
        previous = playback.channels['music']
        clock = MixClock()
        self.addCleanup(clock.close)
        Ruins(scene).finish_exit()
        self.assertEqual(scene.intro.playing[0][:2], (25004, 0))
        self.assertEqual(audio.current_music, 25004)
        self.assertIsNot(previous, playback.channels['music'])
        self.assertIs(playback.channels['music'].get_sound(), playback.sounds[scene_sound_key(25004, 0)])
        self.assertTrue(previous.get_busy())
        self.assertEqual(len(playback.ambient_tails['music'].gain), round(clock.rate * .300))
        self.assertFalse(audio.current_music_ambient)
        self.assertIsNone(audio.current_music_group)
        clock.wait(.35)
        self.assertTrue(audio.song_playing(25004))
        self.assertFalse(previous.get_busy())

    def test_sdl_overlaps_both_voices_and_reuses_the_channel_after_a_reset(self):
        audio = self.engine()
        p = audio.playback
        clock = MixClock()
        self.addCleanup(clock.close)
        original = p.sounds[200].get_raw()
        count = p.mixer.get_num_channels()
        for _ in range(2):
            ride = self.arrive(audio)
            self.assertEqual(audio.current_music, 200)
            self.assertIs(p.horse_ending.channels['music'], ride)
            self.assertEqual(p.mixer.get_num_channels(), count + 1)
            theme = p.channels['music']
            self.assertIsNot(ride, theme)
            self.assertEqual(theme.get_sound().get_raw(), fade_pcm(original, 48000, 2, into=1))
            self.assertEqual(p.sounds[200].get_raw(), original)
            audio.set_volume_level('music', 50)
            self.assertEqual([v.get_volume() for v in (ride, theme)], [.25, .25])
            audio.set_sound_enabled(False)
            self.assertEqual([v.get_volume() for v in (ride, theme)], [0, 0])
            audio.set_sound_enabled(True)
            clock.wait(.04)
            self.assertTrue(ride.get_busy() and theme.get_busy())
            audio.reset()
            self.assertFalse(ride.get_busy() or theme.get_busy())

    def test_switch_during_overlap_follows_both_playheads_and_keeps_the_fade(self):
        audio = self.engine()
        sources = ('dos-sb', 'dos-mt32', 'dos-speaker')
        if not all(audio.music_source_available(name) for name in sources):
            self.skipTest('All three DOS arrangements required')
        p = audio.playback
        self.arrive(audio)
        elapsed = .25
        audio.music_clock = [None, elapsed]
        for source in (*sources, 'mac'):
            old = p.channels['music']
            ride = p.horse_ending.channels['music']
            self.assertTrue(audio.set_music_source(source))
            self.assertIs(p.music_tail, old)
            self.assertIs(p.horse_ending.music_tail, ride)
            self.assertAlmostEqual(p.horse_ending.channels['music'].get_sound().get_length(), 1.2, places=4)
            offset = audio.music_clock[1]
            audio.music_clock = [None, offset]
            self.assertAlmostEqual(audio.horse_start + offset, 17.8)
            if source == 'dos-speaker':
                self.assertFalse(p.music_sounding)
                self.assertTrue(p._song_sounds())
            else:
                # Beyond the hotkey's 150 ms, the temple's longer rise
                # still has to be in progress on the new arrangement.
                faded = fade_pcm(p.sounds[200].get_raw(), 48000, 2, into=1)
                skip = int(.15 * 48000) * 4
                actual = p.channels['music'].get_sound().get_raw()
                self.assertEqual(actual[skip:], faded[int(offset * 48000) * 4 + skip:])
        audio.add_song(253)
        audio.flush()
        self.assertFalse(p.horse_ending.busy())
        self.assertFalse(p.horse_ending.music_tail.get_busy())
        self.assertIsNone(audio.horse_start)

    def test_speaker_keeps_the_full_ending_before_the_silent_room_song(self):
        audio = self.engine()
        if not audio.music_source_available('dos-speaker'):
            self.skipTest('Prepared PC Speaker sounds required')
        audio.set_music_source('dos-speaker')
        ride = self.arrive(audio)
        self.assertEqual(audio.current_music, 25006)
        self.assertIsNone(audio.playback.horse_ending)
        self.assertTrue(ride.get_busy())
        ride.stop()
        audio.ambient(21, 2, 0)
        audio.flush()
        self.assertIn(audio.current_music, range(200, 216))
        self.assertFalse(audio.playback._song_sounds())

    def test_paused_handoff_freezes_both_songs_and_defers_the_switch(self):
        audio = self.engine()
        if not audio.music_source_available('dos-sb'):
            self.skipTest('Prepared Sound Blaster sounds required')
        p = audio.playback
        clock = MixClock()
        self.addCleanup(clock.close)
        ride = self.arrive(audio)
        temple = p.channels['music']
        with patch('pop2.audio.time.monotonic', return_value=audio.music_clock[0] + .4):
            audio.pause(True)
        audio.set_music_source('dos-sb')
        clock.wait(1.5)
        self.assertTrue(ride.get_busy() and temple.get_busy())
        self.assertIs(p.channels['music'], temple)
        self.assertIs(p.horse_ending.channels['music'], ride)
        audio.pause(False)
        self.assertIs(p.music_tail, temple)
        self.assertIs(p.horse_ending.music_tail, ride)
        self.assertAlmostEqual(audio.horse_start + audio.music_clock[1], 17.95, delta=.06)
        audio.reset()
        self.assertFalse(any(channel.get_busy() for channel in p._music_tails()))

    def test_sdl_uses_the_trimmed_ending_and_pcm_fade_without_changing_bus_volume(self):
        key = scene_sound_key(25006, 0)
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            playback = MixerPlayback(ASSET_DIR / 'audio', {
                key: {'file': 'scene-0-25006.wav'}, 200: {'file': 'cue-200.wav'}})
            try:
                rate, _bits, channels = playback.mixer.get_init()
                original = playback.mixer.Sound(str(ASSET_DIR / 'audio/scene-0-25006.wav')).get_raw()
                self.assertEqual(playback.sounds[key].get_raw(), horse_music_ending(original, rate, channels))
                self.assertAlmostEqual(playback.sounds[key].get_length(), 19, places=4)
                playback.set_volume('music', .5)
                playback.play('music', 200, fade_in=1)
                played = playback.channels['music'].get_sound()
                self.assertEqual(played.get_raw(), fade_pcm(playback.sounds[200].get_raw(), rate, channels, into=1))
                self.assertEqual(playback.channels['music'].get_volume(), .5)
            finally:
                playback.close()
