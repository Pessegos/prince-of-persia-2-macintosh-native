import ctypes
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
import wave

import numpy as np

from pop2.audio import AudioEngine, MixerPlayback, SURF_CUE
from pop2.audio_loop import PcmSustain, gate_loop_bounds
from pop2.paths import ASSET_DIR
from tests.mix_clock import MixClock


def write_pcm(path, samples, rate=48000):
    with wave.open(str(path), 'wb') as writer:
        writer.setparams((2, 2, rate, 0, 'NONE', ''))
        writer.writeframes(samples.astype('<i2').tobytes())


class SustainPcmTests(unittest.TestCase):
    def test_intro_plays_once_across_arbitrary_buffers_and_multiple_loop_wraps(self):
        source = np.repeat(np.arange(37, dtype=np.int16)[:, None], 2, axis=1)
        sustain = PcmSustain(None, source.tobytes(), 2, 11, 32)
        expected = np.r_[source[:11], np.tile(source[11:32], (100, 1))][:1000]
        for size in (1, 7, 31, 512, 2048):
            with self.subTest(buffer=size):
                out = np.zeros_like(expected)
                position = 0
                for start in range(0, len(out), size):
                    position = sustain.fill(out[start:start + size], position)
                np.testing.assert_array_equal(out, expected)
                np.testing.assert_array_equal(sustain.samples, source)

    def test_metadata_is_in_source_frames_and_invalid_regions_fail_explicitly(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, 'gate.wav')
            write_pcm(path, np.ones((3000, 2), np.int16), 24000)
            info = {'loop': dict(rate=24000, start=1200, end=2900, count=65535)}
            self.assertEqual(gate_loop_bounds(path, info, 48000), (2400, 5800))
            self.assertIsNone(gate_loop_bounds(path, {}, 48000))
            for overrides in ({'end': 3001}, {'start': 2900}, {'rate': 44100}, {'count': 0}):
                with self.subTest(overrides=overrides), self.assertRaises(ValueError):
                    gate_loop_bounds(path, {'loop': info['loop'] | overrides}, 48000)

    def test_legacy_recognition_does_not_apply_original_offsets_by_duration_alone(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory, 'gate.wav')
            with wave.open(str(path), 'wb') as writer:
                writer.setparams((1, 2, 11025, 0, 'NONE', ''))
                writer.writeframes(bytes(11524 * 2))
            self.assertIsNone(gate_loop_bounds(path, {}, 48000))

    @unittest.skipUnless((ASSET_DIR / 'audio/cue-17.wav').is_file(),
                         'Requires locally imported original cue17')
    def test_existing_original_import_gets_its_native_loop_without_reimport(self):
        self.assertEqual(gate_loop_bounds(ASSET_DIR / 'audio/cue-17.wav', {}, 48000),
                         (round(5025 * 48000 / 11025), round(11520 * 48000 / 11025)))


class SustainSdlTests(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        # Distinct intro, sustain and unused outro reject whole-file repeats,
        # skipped intros, repeated intros, cursor resets and wrap-boundary gaps.
        values = np.r_[np.arange(1300) + 2000, np.arange(1600) - 6000,
                       np.full(100, 12000)].astype(np.int16)
        self.source = np.repeat(values[:, None], 2, axis=1)
        write_pcm(path / 'gate.wav', self.source)
        write_pcm(path / 'stop.wav', np.zeros((4800, 2), np.int16))
        cues = {17: {'file': 'gate.wav', 'loop': dict(rate=48000, start=1300, end=2900, count=65535)},
                18: {'file': 'stop.wav'}, 26: {'file': 'stop.wav'}}
        self.playback = MixerPlayback(path, cues, mix_mechanisms=True, split_mechanisms=True)
        self.addCleanup(self.playback.close)
        self.playback.gate_lifetimes[17] = 1000
        self.sustain = self.playback.gate_sustains[17]
        self.blocks = []
        callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)

        def capture(_user, stream, length):
            self.blocks.append(np.frombuffer(ctypes.string_at(stream, length), np.int16).reshape(-1, 2).copy())

        self.capture = callback_type(capture)
        self.library = self.playback.gate_release.library
        self.library.Mix_SetPostMix.argtypes = [callback_type, ctypes.c_void_p]
        self.library.Mix_SetPostMix(self.capture, None)
        self.addCleanup(lambda: self.library.Mix_SetPostMix(callback_type(), None))

    def wait_blocks(self, count):
        deadline = time.monotonic() + 2
        while len(self.blocks) < count and time.monotonic() < deadline:
            time.sleep(.002)
        self.assertGreaterEqual(len(self.blocks), count)

    def test_actual_sdl_output_follows_intro_then_tail_even_across_carrier_wraps(self):
        original = self.playback.sounds[17].get_raw()
        self.playback.play('mechanism', 17)
        self.wait_blocks(22)
        self.playback.stop('mechanism')
        recorded = np.concatenate(self.blocks)
        first = np.flatnonzero(recorded[:, 0])[0]
        actual = recorded[first:first + 9500]
        expected = np.r_[self.source[:1300], np.tile(self.source[1300:2900], (8, 1))][:len(actual)]
        np.testing.assert_array_equal(actual, expected)
        self.assertEqual(self.playback.sounds[17].get_raw(), original)
        self.assertFalse(self.sustain.positions)

    def test_two_direction_cursors_pause_release_and_channel_reuse_are_independent(self):
        self.playback.play('mechanism', 17)
        self.wait_blocks(5)
        opening_channel = self.playback.effect_channel
        self.playback.play('closing', 17)
        self.wait_blocks(len(self.blocks) + 2)
        closing_channel = self.playback.closing_voice.effect_channel
        self.assertIn(opening_channel, self.sustain.positions)
        self.assertIn(closing_channel, self.sustain.positions)
        self.assertNotEqual(self.sustain.positions[opening_channel], self.sustain.positions[closing_channel])
        self.playback.pause(True)
        positions = self.sustain.positions.copy()
        time.sleep(.04)
        self.assertEqual(self.sustain.positions, positions)
        self.playback.pause(False)
        self.playback.play('closing', 18)
        time.sleep(.10)
        self.assertIn(opening_channel, self.sustain.positions)
        self.assertNotIn(closing_channel, self.sustain.positions)
        self.playback.play('closing', 17)
        new_channel = self.playback.closing_voice.effect_channel
        self.assertIn(new_channel, self.sustain.positions)
        self.playback.stop('closing')
        self.assertNotIn(new_channel, self.sustain.positions)
        self.assertIn(opening_channel, self.sustain.positions)
        self.playback.stop('mechanism')
        self.assertFalse(self.sustain.positions)

    def test_duck_and_release_process_the_generated_sustain_not_the_carrier(self):
        self.playback.play('mechanism', 17)
        self.wait_blocks(5)
        self.playback.play_effect(26)
        self.wait_blocks(len(self.blocks) + 4)
        # Both callbacks coexist; the envelope follows the generated tail.
        ducked = np.concatenate(self.blocks[-2:])
        self.assertTrue(np.all(ducked[:, 0] < 0))
        self.assertLess(np.max(np.abs(ducked.astype(int))), 2200)
        self.playback.play('mechanism', 18)
        self.wait_blocks(len(self.blocks) + 11)
        self.assertFalse(np.concatenate(self.blocks[-2:]).any())
        self.assertFalse(self.sustain.positions)


class SurfSdlTests(unittest.TestCase):
    """Level two's surf as SDL mixes it: one wave straight after another."""

    def setUp(self):
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        # Never zero and never the same twice in a wave: a gap between waves, a
        # wave started again part way or a stretch skipped would all show.
        self.wave = np.repeat((np.arange(1700) + 1000).astype(np.int16)[:, None], 2, axis=1)
        write_pcm(path / 'surf.wav', self.wave)
        self.playback = MixerPlayback(path, {SURF_CUE: {'file': 'surf.wav'}})
        self.addCleanup(self.playback.close)
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)

    def heard(self, channel):
        """Four waves heard, and the channel still playing the next."""
        self.clock.wait(4.5 * len(self.wave) / self.clock.rate)
        recorded = np.concatenate(self.clock.blocks).reshape(-1, 2)
        first = np.flatnonzero(recorded[:, 0])[0]
        np.testing.assert_array_equal(recorded[first:first + 4 * len(self.wave)], np.tile(self.wave, (4, 1)))
        self.assertTrue(channel.get_busy())

    def test_the_mixed_effect_repeats_its_wave_without_a_gap_until_stopped(self):
        self.playback.play_effect(SURF_CUE)
        self.heard(self.playback.effects[SURF_CUE])
        self.assertEqual(self.playback.playing_effects(), (SURF_CUE,))
        channel = self.playback.effects[SURF_CUE]
        self.playback.stop_effect(SURF_CUE)
        self.assertFalse(channel.get_busy())
        self.assertEqual(self.playback.playing_effects(), ())

    def test_the_single_channel_repeats_it_too(self):
        self.playback.play('effect', SURF_CUE)
        self.heard(self.playback.channels['effect'])
        self.playback.stop('effect')
        self.assertFalse(self.playback.busy('effect'))


class AmbientTransitionTests(unittest.TestCase):
    """Isolate the two voices on opposite sides of the actual SDL mix."""

    def setUp(self):
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name)
        write_pcm(path / 'left.wav', np.tile([10000, 0], (96000, 1)))
        write_pcm(path / 'right.wav', np.tile([0, 10000], (96000, 1)))
        write_pcm(path / 'surf.wav', np.tile([10000, 0], (1700, 1)))
        files = {cue: 'right' for cue in (32, 46, 47, 50, 105, 111, 115, 119, 124, 157, 176, 177, 187, 244)}
        files.update({cue: 'left' for cue in (24, 38, 40, 63, 73, 114, 137, 139, 189, 200, 297)})
        files[51] = 'surf'
        (path / 'manifest.json').write_text(json.dumps({
            'schema': 1, 'cues': {k: {'file': v + '.wav'} for k, v in files.items()},
            'level_one': {'bank': 0, 'groups': [0] * 960},
            'ambient': [{'starts': [73, 105], 'counts': [0, 0], 'combat_group': 1}],
        }))
        self.audio = AudioEngine(path)
        self.addCleanup(self.audio.close)
        self.playback = self.audio.playback
        self.clock = MixClock(keep_blocks=True)
        self.addCleanup(self.clock.close)

    def ambient(self, fighting=False, **options):
        self.audio.ambient(0, 0, 0, fighting=fighting, **options)
        self.audio.flush()

    def ramp_start(self, side, seconds, entering=False, *, ruins=False):
        signal = np.concatenate(self.clock.blocks).reshape(-1, 2)[:, side]
        curve = 5000 * (1 + np.cos(np.linspace(0, np.pi, round(self.clock.rate * seconds))))
        if ruins:
            head = round(.024 * self.clock.rate)
            curve[:head] *= .5625 + .4375 * np.cos(np.linspace(0, np.pi, head))
            curve[head:] *= .125
        curve = np.rint(curve)
        if entering:
            curve = curve[::-1]
        moving = np.flatnonzero((signal > 0) & (signal < 10000))
        self.assertTrue(len(moving))
        start = moving[0] - np.flatnonzero((curve > 0) & (curve < 10000))[0]
        np.testing.assert_array_equal(signal[start:start + len(curve)], curve)
        self.assertTrue(np.all(signal[start + len(curve):] == curve[-1]))
        return start

    def test_combat_and_return_keep_the_attack_and_release_on_the_audio_clock(self):
        self.ambient()
        for fight, cue, out_side, release, attack in (
                (True, 105, 0, .300, .025), (False, 73, 1, .350, .170)):
            self.clock.blocks.clear()
            self.clock.wait(.04)
            self.ambient(fight)
            self.assertTrue(self.audio.song_playing(cue))
            self.assertTrue(self.playback.combat_spare.get_busy())
            self.clock.wait(release + .04)
            self.audio.flush()
            self.assertFalse(self.playback.combat_spare.get_busy())
            leaving = self.ramp_start(out_side, release)
            arriving = self.ramp_start(1 - out_side, attack, entering=True)
            self.assertLessEqual(abs(arriving - leaving), len(self.clock.blocks[0]) // 2)
            self.assertEqual(memoryview(self.playback.sounds[cue]).cast('B').cast('h')[1 - out_side], 10000)

    def test_ship_exit_releases_rooftops_without_delaying_or_fading_the_victory_song(self):
        from pop2.level_transition import LevelExit

        self.audio.add_song(40, ambient=True)
        self.audio.flush()
        rooftop = self.playback.channels['music']
        self.clock.wait(.04)
        self.audio.add_song(32)
        self.audio.flush()
        self.assertTrue(self.audio.song_playing(32))
        self.assertFalse(self.audio.current_music_ambient)
        self.assertIs(self.playback.channels['music'].get_sound(), self.playback.sounds[32])
        self.clock.wait(.35)
        # Completed levels only poll LevelExit, without regular audio flushes.
        self.assertFalse(LevelExit(32, 2).advance(.35, self.audio))
        self.assertFalse(rooftop.get_busy())
        self.assert_song_mix(.300, outgoing_side=0)

    def assert_song_mix(self, release, outgoing_side, *, ruins=False, lead=0):
        leaving = self.ramp_start(outgoing_side, release, ruins=ruins)
        incoming = np.concatenate(self.clock.blocks)[1 - outgoing_side::2]
        arriving = np.flatnonzero(incoming)[0]
        expected = leaving + round(self.clock.rate * lead)
        self.assertLessEqual(abs(arriving - expected), len(self.clock.blocks[0]) // 2)
        self.assertTrue(np.all(incoming[arriving:] == 10000))

    def test_live_ambience_fades_under_exit_and_flask_music_without_softening_the_new_song(self):
        for background, cue in ((73, 32), (200, 187), (114, 115),
                                (50, 46), (50, 47), (73, 24), (73, 111),
                                (139, 176), (139, 177), (200, 244)):
            with self.subTest(background=background, cue=cue):
                self.audio.reset()
                self.audio.add_song(background, ambient=True)
                self.audio.flush()
                outgoing = self.playback.channels['music']
                self.audio.add_song(cue)
                self.audio.flush()
                self.assertTrue(self.audio.song_playing(cue))
                self.assertFalse(self.audio.current_music_ambient)
                self.assertIs(self.playback.channels['music'].get_sound(), self.playback.sounds[cue])
                tail = self.playback.ambient_tails.get('music')
                self.assertIsNotNone(tail)
                self.assertIs(tail.channel, outgoing)
                self.assertEqual(len(tail.gain), round(self.clock.rate * .300))

    def test_combat_fades_without_delaying_the_first_victory_note(self):
        for cue, seconds in ((63, .300), (137, .060), (189, .300)):
            with self.subTest(cue=cue):
                self.audio.reset()
                self.clock.blocks.clear()
                self.ambient(True)
                self.clock.wait(.04)
                self.audio.add_song(cue)
                self.audio.flush()
                self.clock.wait(seconds + .04)
                self.audio.flush()
                self.assert_song_mix(seconds, outgoing_side=1)

    def test_potion_keeps_its_first_note_over_combat_music(self):
        self.ambient(True)
        self.clock.wait(.04)
        self.audio.add_song(24)
        self.audio.flush()
        self.clock.wait(.35)
        self.audio.flush()
        self.assertTrue(self.audio.song_playing(24))
        self.assertFalse(self.audio.current_music_ambient)
        self.assert_song_mix(.300, outgoing_side=1)

    def test_opening_the_exit_door_releases_ambience_in_300_ms(self):
        self.audio.add_song(157, ambient=True)
        self.audio.flush()
        self.clock.wait(.04)
        self.audio.add_song(297)
        self.audio.flush()
        self.clock.wait(.35)
        self.assertTrue(self.audio.song_playing(297))
        self.assertFalse(self.audio.current_music_ambient)
        self.assert_song_mix(.300, outgoing_side=1)

    def test_ruins_stairs_start_the_two_stage_release_before_the_victory_note(self):
        for previous in (139, 297):
            with self.subTest(previous=previous):
                self.audio.reset()
                self.clock.blocks.clear()
                self.audio.add_song(previous, ambient=previous == 139)
                self.audio.flush()
                outgoing = self.playback.channels['music']
                self.clock.wait(.04)
                self.audio.prepare_ruins_exit(1 / 12)
                self.assertTrue(self.audio.song_playing(previous))
                self.assertFalse(self.audio.song_playing(124))
                self.clock.wait(1 / 12)
                self.audio.add_song(124)
                self.audio.flush()
                self.assertTrue(self.audio.song_playing(124))
                self.assertFalse(self.audio.current_music_ambient)
                self.assertIs(self.playback.ambient_tails['music'].channel, outgoing)
                self.assertIs(self.playback.channels['music'].get_sound(), self.playback.sounds[124])
                self.clock.wait(.35)
                self.assert_song_mix(.300, outgoing_side=0, ruins=True, lead=.016)
                self.assertTrue(self.audio.music_busy)
                self.assertFalse(outgoing.get_busy())

    def test_ruins_exit_without_warning_still_releases_without_delaying_the_song(self):
        self.ambient()
        self.clock.wait(.04)
        self.audio.add_song(124)
        self.audio.flush()
        self.clock.wait(.35)
        self.assert_song_mix(.300, outgoing_side=0, ruins=True)

    def test_ruins_release_pauses_and_reset_cancels_the_preparation(self):
        self.ambient()
        self.audio.prepare_ruins_exit(1 / 12)
        self.clock.wait(.03)
        self.audio.pause(True)
        tail = self.playback.ambient_tails['music']
        position = tail.positions[tail.index]
        self.clock.wait(.12)
        self.assertEqual(tail.positions[tail.index], position)
        self.audio.pause(False)
        self.audio.reset()
        self.assertFalse(tail.positions)
        self.ambient()
        self.clock.wait(.13)
        self.assertTrue(np.all(self.clock.blocks[-1][::2] == 10000))

    def test_exit_music_can_release_its_own_opening_cue(self):
        for opening, ending in ((46, 47), (297, 32), (297, 187)):
            with self.subTest(opening=opening, ending=ending):
                self.audio.reset()
                self.audio.add_song(opening)
                self.audio.flush()
                outgoing = self.playback.channels['music']
                self.audio.add_song(ending)
                self.audio.flush()
                self.assertIs(self.playback.ambient_tails['music'].channel, outgoing)
                self.assertTrue(self.audio.song_playing(ending))

    def test_unrelated_foreground_song_is_not_mixed_into_a_potion(self):
        self.audio.add_song(38)
        self.audio.flush()
        original = self.playback.channels['music']
        self.audio.add_song(24)
        self.audio.flush()
        self.assertIs(self.playback.channels['music'], original)
        self.assertIs(original.get_sound(), self.playback.sounds[24])

    def test_reinforcements_hold_combat_and_foreground_music_cancels_the_overlap(self):
        self.ambient()
        self.ambient(True)
        self.ambient(combat_pending=True)
        self.assertTrue(self.audio.song_playing(105))
        self.audio.add_song(38)
        self.audio.flush()
        self.assertTrue(self.audio.song_playing(38))
        self.assertFalse(self.playback.combat_spare.get_busy())
        self.assertIs(self.playback.channels['music'].get_sound(), self.playback.sounds[38])

    def test_bridge_fight_after_a_live_switch_keeps_its_special_priority(self):
        self.ambient()
        self.assertTrue(self.playback.switch_song(73, .1, 1))
        switched = self.playback.channels['music']
        self.ambient(True, special=119)
        self.assertIs(self.playback.combat_spare, switched)
        self.assertTrue(switched.get_busy())
        self.ambient()
        self.assertTrue(self.audio.song_playing(119))
        self.assertIsNone(self.audio.current_music_group)
        self.audio.set_music_enabled(False)
        self.assertFalse(any(c.get_busy() for c in self.playback._music_tails()))

    def test_cave_releases_the_loop_once_even_across_repeated_stop_requests(self):
        self.audio.add_sound(51)
        self.audio.add_song(50, ambient=True)
        self.audio.flush()
        surf = self.playback.effects[51]
        self.clock.wait(.04)
        for _ in range(7):
            self.audio.stop_sound(51)
            self.audio.flush()
            self.assertFalse(self.audio.sound_playing(51))
            self.assertTrue(self.audio.death_ready())
            self.clock.wait(.085)
        self.audio.flush()
        self.ramp_start(0, .550)
        self.assertFalse(surf.get_busy())
        self.assertTrue(self.audio.song_playing(50))

    def test_pause_then_early_return_to_shore_reuses_one_unattenuated_loop(self):
        self.audio.add_sound(51)
        self.audio.add_song(50, ambient=True)
        self.audio.flush()
        self.audio.stop_sound(51)
        self.clock.wait(.07)
        self.audio.pause(True)
        tail = self.playback.ambient_tails['effect']
        position = tail.positions[tail.index]
        self.clock.wait(.04)
        self.assertEqual(tail.positions[tail.index], position)
        self.audio.pause(False)
        self.audio.add_sound(51)
        self.audio.flush()
        self.clock.wait(.04)
        self.assertTrue(np.all(self.clock.blocks[-1][::2] == 10000))
        self.assertEqual(len(self.playback.effect_channels), 1)
        self.audio.stop_sound(51)
        self.audio.reset()
        self.assertFalse(self.playback.effect_channels[0].get_busy())
        self.assertFalse(tail.positions)


if __name__ == '__main__':
    unittest.main()
