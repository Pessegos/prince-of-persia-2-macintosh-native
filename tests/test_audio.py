import io
import json
import os
from pathlib import Path
import random
import struct
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch
import wave

from pop2.audio import AudioEngine, GATE_SLAM_DELAY, MixerPlayback
from pop2.audio_formats import Sample, digitized_sound, mohawk_resources, standard_sound
from pop2.rebirth import DeathState
from tests.mix_clock import MixClock


class TimedPlayback:
    """Deterministic cue clock; SDL integration tests cover actual PCM mixing."""

    def __init__(self, cues):
        self.cues = cues
        self.remaining = {"effect": 0, "mechanism": 0, "closing": 0, "music": 0}
        self.effects = {}
        self.paused = False

    def play(self, bus, cue):
        self.remaining[bus] = self.cues[cue]["duration"]

    def busy(self, bus):
        return self.remaining[bus] > 1e-9

    def play_effect(self, cue):
        if cue not in self.effects:
            self.effects[cue] = self.cues[cue]['duration']

    def playing_effects(self):
        return tuple(self.effects)

    def stop_effect(self, cue):
        self.effects.pop(cue, None)

    def advance(self, interval):
        if not self.paused:
            for bus in self.remaining:
                self.remaining[bus] = max(0, self.remaining[bus] - interval)
            self.effects = {cue: duration - interval for cue, duration in self.effects.items()
                            if duration - interval > 1e-9}

    def stop(self, bus):
        self.remaining[bus] = 0
        if bus == 'effect':
            self.effects.clear()

    def pause(self, paused):
        self.paused = paused

    def close(self):
        pass


class CueTests(unittest.TestCase):
    """Native foreground arbitration remains available as a comparison mode."""
    def test_cavern_banks_switch_for_combat_without_interrupting_foreground_songs(self):
        audio = self.audio
        audio.manifest['ambient'] = [{'starts': [40, 41, 42], 'counts': [0, 0, 1],
                                     'combat_group': 2}]
        level = bytearray(0x49ca)
        struct.pack_into('>h', level, 0x424a + (3 * 30 + 10 + 8) * 2, 1)
        audio.configure_level(level)
        audio.ambient(3, 1, 8)
        audio.flush()
        self.assertEqual((audio.current_music, audio.current_music_group), (41, 1))
        self.busy['music'] = True
        audio.ambient(3, 1, 8, fighting=True)
        self.assertIn(audio.pending_song, (42, 43))
        audio.flush()
        self.assertEqual(audio.current_music_group, 2)
        audio.ambient(3, 1, 8)
        self.assertEqual(audio.pending_song, 41)
        audio.flush()
        audio.add_song(38)
        audio.flush()
        audio.ambient(3, 1, 8, fighting=True)
        self.assertIsNone(audio.pending_song)

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.playback = Mock()
        self.busy = {"effect": False, "mechanism": False, "music": False}
        self.playback.busy.side_effect = self.busy.__getitem__
        cues = {str(i): {"mode": 1, "priority": i, "file": f"{i}.wav"}
                for i in (7, 11, 12, 17, 18, 20, 31, 38, 40, 41, 42, 43, 51, 60,
                          61, 119, 294, 295, 300)}
        for cue, priority in ((17, 110), (18, 110), (20, 80), (60, 125), (61, 90)):
            cues[str(cue)]['priority'] = priority
        manifest = {"schema": 1, "cues": cues, "death_cues": [38] * 16,
                    "level_one": {"bank": 0, "groups": [0] * 960},
                    "ambient": [{"starts": [40], "counts": [3], "combat_group": -1}]}
        Path(self.directory.name, "manifest.json").write_text(json.dumps(manifest))
        self.audio = AudioEngine(self.directory.name, self.playback, random.Random(1),
                                 mix_effects=False)

    def test_room_song_departure_cancels_a_still_pending_entry_request(self):
        self.audio.room_song((5, 2), 40)
        self.assertEqual(self.audio.pending_song, 40)
        self.audio.room_song((5, 3))
        self.audio.flush()
        self.playback.play.assert_not_called()

    def test_room_song_is_once_per_visit_and_reset_allows_a_new_entry(self):
        self.audio.room_song((5, 2), 40)
        self.audio.flush()
        self.playback.play.reset_mock()
        self.audio.room_song((5, 2), 40)
        self.audio.flush()
        self.playback.play.assert_not_called()
        self.audio.reset()
        self.audio.room_song((5, 2), 40)
        self.audio.flush()
        self.playback.play.assert_called_once_with('music', 40)

    def test_room_song_can_start_once_when_entered_with_ambient_disabled(self):
        self.audio.set_music_enabled(False)
        self.audio.room_song((5, 2), 40)
        self.assertIsNone(self.audio.pending_song)
        self.audio.set_music_enabled(True)
        self.audio.room_song((5, 2), 40)
        self.assertEqual(self.audio.pending_song, 40)

    def test_intro_audio_bypasses_game_effect_priority_and_preserves_pause(self):
        self.audio.add_sound(7)
        self.audio.play_intro(11, 1)
        self.assertIsNone(self.audio.pending_effect)
        self.playback.play.assert_called_with("effect", 11)
        self.audio.pause(True)
        self.audio.play_intro(40, 0)
        self.assertEqual(self.audio.current_music, 40)
        self.assertFalse(self.audio.current_music_ambient)
        self.playback.play.assert_called_with("music", 40)
        self.playback.pause.assert_called_with(True)

    def test_missing_intro_audio_requires_reimport(self):
        with self.assertRaisesRegex(ValueError, "import the game again"):
            self.audio.play_intro(25010, 0)

    def test_repeated_gate_requests_extend_playback_without_restarting_the_sample(self):
        self.audio.cues[17] = {"mode": 1, "priority": 110, "file": "17.wav"}
        self.audio.add_sound(17)
        self.audio.flush()
        self.busy['mechanism'] = True
        for _ in range(3):
            self.audio.add_sound(17)
            self.audio.flush()
        self.playback.play.assert_called_once_with('mechanism', 17)
        self.assertEqual(self.playback.sustain_gate.call_count, 3)

    def test_gate_repeat_respects_pause_but_is_independent_of_foreground_effects(self):
        self.audio.cues[17] = {"mode": 1, "priority": 110, "file": "17.wav"}
        self.audio.add_sound(17)
        self.audio.flush()
        self.busy['mechanism'] = True
        self.audio.add_sound(17)
        self.audio.pause(True)
        self.audio.flush()
        self.playback.sustain_gate.assert_not_called()
        self.audio.pause(False)
        self.audio.add_sound(7)
        self.audio.flush()
        self.playback.play.assert_any_call('effect', 7)
        self.playback.sustain_gate.assert_called_once()

    def test_door_and_bones_requested_in_the_same_tick_both_play(self):
        for cues in ((17, 61), (61, 17), (17, 60), (60, 17)):
            with self.subTest(cues=cues):
                self.audio.reset()
                self.playback.reset_mock()
                for cue in cues:
                    self.audio.add_sound(cue)
                self.assertTrue(self.audio.sound_playing(17))
                bones = next(cue for cue in cues if cue != 17)
                self.assertTrue(self.audio.sound_playing(bones))
                self.audio.flush()
                self.assertEqual(self.playback.play.call_args_list,
                                 [call('effect', bones), call('mechanism', 17)])

    def test_repeated_bones_do_not_cut_or_restart_the_moving_door(self):
        self.audio.add_sound(17)
        self.audio.flush()
        self.busy['mechanism'] = True
        for _ in range(8):
            self.audio.add_sound(17)
            self.audio.add_sound(61)
            self.audio.flush()
            self.busy['effect'] = True
        self.assertEqual(self.playback.play.call_args_list,
                         [call('mechanism', 17), call('effect', 61)])
        self.assertEqual(self.playback.sustain_gate.call_count, 8)
        self.assertTrue(self.audio.sound_playing(17))
        self.assertTrue(self.audio.sound_playing(61))

    def test_door_stop_replaces_movement_without_cutting_bones(self):
        self.audio.add_sound(17)
        self.audio.add_sound(61)
        self.audio.flush()
        self.busy.update(effect=True, mechanism=True)
        self.audio.add_sound(18)
        self.audio.flush()
        self.playback.play.assert_called_with('mechanism', 18)
        self.assertEqual(self.audio.current_effect, 61)
        self.assertFalse(self.audio.sound_playing(17))
        self.assertTrue(self.audio.sound_playing(18))
        self.assertTrue(self.audio.sound_playing(61))

    def test_stopping_bones_does_not_stop_the_door_and_vice_versa(self):
        self.audio.add_sound(17)
        self.audio.add_sound(61)
        self.audio.flush()
        self.busy.update(effect=True, mechanism=True)
        self.audio.stop_sound(61)
        self.playback.stop.assert_called_once_with('effect')
        self.assertTrue(self.audio.sound_playing(17))
        self.audio.stop_sound(17)
        self.assertEqual(self.playback.stop.call_args_list,
                         [call('effect'), call('mechanism')])

    def test_pending_mechanisms_are_cancelled_by_reset_and_not_flushed_while_paused(self):
        self.audio.pause(True)
        self.audio.add_sound(17)
        self.audio.add_sound(61)
        self.audio.flush()
        self.playback.play.assert_not_called()
        self.assertTrue(self.audio.effect_busy)
        self.audio.reset()
        self.audio.pause(False)
        self.audio.flush()
        self.playback.play.assert_not_called()
        self.assertIsNone(self.audio.pending_mechanism)
        self.assertIsNone(self.audio.current_mechanism)
        self.playback.stop.assert_any_call('mechanism')

    def test_mechanism_volume_follows_master_mute_without_stopping_its_clock(self):
        self.audio.add_sound(17)
        self.audio.flush()
        self.busy['mechanism'] = True
        self.audio.set_sound_enabled(False)
        self.playback.set_volume.assert_any_call('mechanism', 0.0)
        self.playback.stop.assert_not_called()
        self.assertTrue(self.audio.effect_busy)
        self.audio.set_sound_enabled(True)
        self.playback.set_volume.assert_any_call('mechanism', 1.0)

    def test_death_can_ignore_door_movement_but_not_a_foreground_impact(self):
        self.audio.add_sound(17)
        self.audio.flush()
        self.busy['mechanism'] = True
        self.assertTrue(self.audio.death_ready())
        self.audio.add_sound(7)
        self.assertFalse(self.audio.death_ready())
        self.audio.flush()
        self.busy['effect'] = True
        self.assertFalse(self.audio.death_ready())
        self.busy['effect'] = False
        self.assertTrue(self.audio.death_ready())

    def test_on_one_channel_the_surf_holds_a_death_until_a_sound_takes_it(self):
        audio = AudioEngine(self.directory.name, self.playback, mix_mechanisms=False)
        audio.add_sound(51)
        audio.flush()
        self.playback.play.assert_called_with('effect', 51)
        self.busy['effect'] = True
        self.assertFalse(audio.death_ready())
        self.assertTrue(audio.effect_busy)
        audio.add_sound(7)
        audio.flush()
        self.playback.play.assert_called_with('effect', 7)
        self.busy['effect'] = False
        self.assertTrue(audio.death_ready())

    def test_native_single_effect_arbitration_remains_available_for_comparison(self):
        audio = AudioEngine(self.directory.name, self.playback, mix_mechanisms=False)
        audio.cues[17]['priority'] = 110
        audio.add_sound(17)
        audio.flush()
        self.busy['effect'] = True
        audio.add_sound(61)
        audio.flush()
        self.assertEqual(self.playback.play.call_args_list,
                         [call('effect', 17), call('effect', 61)])
        self.assertFalse(audio.sound_playing(17))

    def test_song_playing_checks_pending_and_live_music_not_the_effect_channel(self):
        audio = self.audio
        self.assertFalse(audio.song_playing(40))
        audio.add_song(40)
        self.assertTrue(audio.song_playing(40))
        self.assertFalse(audio.song_playing(41))
        audio.flush()
        self.assertFalse(audio.song_playing(40))
        self.busy['music'] = True
        self.assertTrue(audio.song_playing(40))
        self.assertFalse(audio.sound_playing(40))

    def test_seek_offset_is_forwarded_without_losing_pause(self):
        self.audio.pause(True)
        self.audio.play_intro(40, 0, offset=2.5)
        self.playback.play.assert_called_with("music", 40, offset=2.5)
        self.playback.pause.assert_called_with(True)

    def test_pending_effect_uses_priority_and_current_effect_rejects_lower_priority(self):
        audio = self.audio
        audio.add_sound(294)
        audio.add_sound(12)
        audio.add_sound(31)
        audio.flush()
        self.playback.play.assert_called_once_with("effect", 12)
        self.busy["effect"] = True
        audio.add_sound(294)
        audio.flush()
        self.assertEqual(self.playback.play.call_count, 1)
        self.assertIsNone(audio.pending_effect)

    def test_sound_playing_checks_the_requested_cue_not_any_effect(self):
        self.audio.current_effect = 12
        self.busy["effect"] = True
        self.assertTrue(self.audio.sound_playing(12))
        self.assertFalse(self.audio.sound_playing(51))
        self.audio.pending_effect = 51
        self.assertTrue(self.audio.sound_playing(51))
        self.busy["effect"] = False
        self.audio.pending_effect = None
        self.assertFalse(self.audio.sound_playing(12))

    def test_mode_one_does_not_restart_itself_but_mode_two_can(self):
        audio = self.audio
        audio.add_sound(12)
        audio.flush()
        self.busy["effect"] = True
        audio.add_sound(12)
        audio.flush()
        self.assertEqual(self.playback.play.call_count, 1)
        audio.cues[12]["mode"] = 2
        audio.add_sound(12)
        audio.flush()
        self.assertEqual(self.playback.play.call_count, 2)

    def test_music_keeps_first_pending_request_and_has_a_separate_bus(self):
        self.audio.add_song(40)
        self.audio.add_song(41)
        self.audio.add_sound(12)
        self.audio.flush()
        self.assertEqual(self.audio.current_music, 40)
        self.assertEqual(self.audio.current_effect, 12)
        self.assertEqual(self.playback.play.call_count, 2)

    def test_drain_clears_offscreen_events_without_playing_them_later(self):
        state = SimpleNamespace(sound_events=[294, 12], actor_type=2)
        self.audio.drain(state, audible=False)
        self.audio.flush()
        self.assertEqual(state.sound_events, [])
        self.playback.play.assert_not_called()
        state.sound_events = [294]
        self.audio.drain(state)
        self.audio.flush()
        self.playback.play.assert_called_once_with("effect", 294)

    def test_suppressed_actor_footsteps_do_not_suppress_the_guards(self):
        self.audio.add_sound(294, actor_type=1)
        self.assertIsNone(self.audio.pending_effect)
        self.audio.add_sound(294, actor_type=2)
        self.assertEqual(self.audio.pending_effect, 294)

    def test_bridge_fight_plays_its_special_song_instead_of_the_combat_group(self):
        # SpecialMusic 5:5398-53bc: BrgFight (119) in level five's bridge rooms.
        audio = self.audio
        audio.manifest['ambient'] = [{'starts': [40, 41, 42], 'counts': [0, 0, 1],
                                     'combat_group': 2}]
        level = bytearray(0x49ca)
        struct.pack_into('>h', level, 0x424a + (3 * 30 + 10 + 8) * 2, 1)
        audio.configure_level(level)
        audio.ambient(3, 1, 8)
        audio.flush()
        self.busy['music'] = True
        audio.ambient(3, 1, 8, fighting=True, special=119)
        self.assertEqual(audio.pending_song, 119)
        audio.flush()
        self.assertEqual((audio.current_music, audio.current_music_group), (119, None))
        audio.ambient(3, 1, 8, fighting=True, special=119)
        self.assertIsNone(audio.pending_song)
        audio.ambient(3, 1, 8, special=119)
        self.assertIsNone(audio.pending_song)
        self.busy['music'] = False
        audio.ambient(3, 1, 8, special=119)
        self.assertEqual(audio.pending_song, 41)

    def test_ambient_avoids_repeating_and_waits_for_current_song(self):
        audio = self.audio
        audio.current_music = 40
        audio.ambient(3, 1, 8)
        self.assertIn(audio.pending_song, (41, 42, 43))
        audio.flush()
        self.busy["music"] = True
        audio.ambient(6, 1, 5, fighting=True)
        self.assertIsNone(audio.pending_song)
        self.busy["music"] = False
        audio.ambient(6, 1, 5, fighting=True)
        self.assertIn(audio.pending_song, (40, 41, 42, 43))

    def test_ambient_includes_last_song_and_wraps_repeats(self):
        self.audio.rng = Mock()
        self.audio.rng.randrange.return_value = 3
        self.audio.ambient(3, 1, 8)
        self.assertEqual(self.audio.pending_song, 43)
        self.audio.flush()
        self.audio.ambient(3, 1, 8)
        self.assertEqual(self.audio.pending_song, 40)

    def test_dead_player_does_not_restart_ambient_music(self):
        self.audio.ambient(3, 1, 8, alive=False)
        self.assertIsNone(self.audio.pending_song)

    def test_pause_freezes_playback_and_does_not_flush_a_new_cue(self):
        self.audio.add_sound(12)
        self.audio.pause(True)
        self.audio.flush()
        self.playback.play.assert_not_called()
        self.audio.pause(False)
        self.audio.flush()
        self.playback.play.assert_called_once_with("effect", 12)

    def test_reset_cancels_both_current_and_pending_audio(self):
        self.audio.add_sound(12)
        self.audio.add_song(40)
        self.audio.reset()
        self.audio.flush()
        self.playback.play.assert_not_called()
        self.assertIsNone(self.audio.current_music)
        self.assertIsNone(self.audio.current_effect)

    def test_master_mute_changes_both_volumes_without_stopping_the_cue_clock(self):
        self.audio.add_song(38)
        self.audio.flush()
        self.busy["music"] = True
        self.audio.set_sound_enabled(False)
        self.assertFalse(self.audio.sound_enabled)
        self.playback.set_volume.assert_any_call("music", 0.0)
        self.playback.set_volume.assert_any_call("effect", 0.0)
        self.playback.stop.assert_not_called()
        self.assertTrue(self.audio.music_busy)
        self.audio.reset()
        self.assertFalse(self.audio.sound_enabled)
        self.audio.set_sound_enabled(True)
        self.playback.set_volume.assert_any_call("music", 1.0)
        self.playback.set_volume.assert_any_call("effect", 1.0)

    def test_music_toggle_cancels_only_ambient_and_preserves_effects(self):
        self.audio.ambient(3, 1, 8)
        self.audio.add_sound(12)
        self.audio.set_music_enabled(False)
        self.assertIsNone(self.audio.pending_song)
        self.audio.flush()
        self.playback.play.assert_called_once_with("effect", 12)
        self.audio.ambient(3, 1, 8)
        self.assertIsNone(self.audio.pending_song)
        self.audio.reset()
        self.assertFalse(self.audio.music_enabled)
        self.audio.set_music_enabled(True)
        self.audio.ambient(3, 1, 8)
        self.audio.flush()
        self.audio.set_music_enabled(False)
        self.playback.stop.assert_called_with("music")
        self.assertIsNone(self.audio.current_music)

    def test_disabling_ambient_preserves_death_music_current_or_pending(self):
        self.audio.death_song(14)
        self.audio.set_music_enabled(False)
        self.assertEqual(self.audio.pending_song, 38)
        self.audio.flush()
        self.audio.set_music_enabled(False)
        self.playback.stop.assert_not_called()
        self.assertEqual(self.audio.current_music, 38)

    def test_stop_sound_cancels_only_the_matching_current_or_pending_effect(self):
        self.audio.add_sound(12)
        self.audio.flush()
        self.busy["effect"] = True
        self.audio.add_sound(31)
        self.audio.stop_sound(31)
        self.assertIsNone(self.audio.pending_effect)
        self.assertEqual(self.audio.current_effect, 12)
        self.playback.stop.assert_not_called()
        self.audio.stop_sound(12)
        self.playback.stop.assert_called_once_with("effect")
        self.assertIsNone(self.audio.current_effect)

    def test_death_waits_for_real_audio_not_a_literal_duration(self):
        death = DeathState()
        death.begin(14)
        self.busy["effect"] = True
        death.advance(185, 100, self.audio)
        self.assertEqual(death.counter, 0)
        self.busy["effect"] = False
        for _ in range(7):
            death.advance(185, 0, self.audio)
        self.assertTrue(death.can_restart)
        self.assertEqual(self.audio.pending_song, 38)
        death.advance(185, 1000, self.audio)
        self.assertFalse(death.prompt_visible)
        self.audio.flush()
        self.busy["music"] = True
        death.advance(185, 1000, self.audio)
        self.assertFalse(death.prompt_visible)
        self.busy["music"] = False
        death.advance(185, 0, self.audio)
        self.assertTrue(death.prompt_visible)

    def test_final_death_plays_jaffkill_and_reaches_retry_with_old_manifests(self):
        cues = [38] * 16 + [250, 263]
        self.audio.cues[263] = {"mode": 0, "priority": 1, "file": "263.wav"}
        for entries in (16, 17, 18):
            with self.subTest(entries=entries):
                self.audio.reset()
                self.audio.manifest["death_cues"] = cues[:entries]
                death = DeathState()
                death.begin(17)
                for _ in range(7):
                    death.advance(185, 1 / 12, self.audio)
                self.assertTrue(death.can_restart)
                self.assertEqual(self.audio.pending_song, 263)
                self.audio.flush()
                self.assertEqual(self.audio.current_music, 263)
                self.busy["music"] = True
                death.advance(185, 1 / 12, self.audio)
                self.busy["music"] = False
                self.assertFalse(death.prompt_visible)
                death.advance(185, 1 / 12, self.audio)
                self.assertTrue(death.prompt_visible)


    def test_music_elapsed_counts_playing_time_without_pauses(self):
        clock = [100.0]
        with patch('pop2.audio.time.monotonic', side_effect=lambda: clock[0]):
            self.assertIsNone(self.audio.music_elapsed())
            self.audio.add_song(119)
            self.audio.flush()
            self.busy['music'] = True
            clock[0] = 103.0
            self.assertAlmostEqual(self.audio.music_elapsed(), 3.0)
            self.audio.pause(True)
            clock[0] = 110.0
            self.assertAlmostEqual(self.audio.music_elapsed(), 3.0)
            self.audio.pause(False)
            clock[0] = 111.5
            self.assertAlmostEqual(self.audio.music_elapsed(), 4.5)
            self.busy['music'] = False
            self.assertIsNone(self.audio.music_elapsed())


class PolyphonicCueTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        Path(self.directory.name, 'sample.wav').write_bytes(
            Sample(b'\x90\x70' * 4000, 8000).wav())
        cues = {str(cue): {'mode': 1, 'priority': cue, 'file': 'sample.wav'}
                for cue in (7, 8, 9, 10, 11, 12, 13, 14, 15, 17, 18, 20, 26, 27, 31,
                            38, 40, 51, 52, 60, 61, 69, 71, 192, 272, 294, 295, 296, 300)}
        cues['17']['priority'] = cues['18']['priority'] = 110
        Path(self.directory.name, 'manifest.json').write_text(json.dumps({
            'schema': 1, 'cues': cues, 'death_cues': [38] * 16}))
        env = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        env.start()
        self.addCleanup(env.stop)
        self.audio = AudioEngine(self.directory.name)
        self.addCleanup(self.audio.close)
        self.playback = self.audio.playback
        # Waits in mixed-audio time (tests.mix_clock), not wall time.
        self.clock = MixClock()
        self.addCleanup(self.clock.close)
        self.clock.wait(.02)

    def test_practice_audio_releases_its_own_channels_and_keeps_the_paused_game_intact(self):
        self.audio.add_sound(61)
        self.audio.flush()
        self.audio.set_volume_level('master', 5)
        self.audio.pause(True)
        channel = self.playback.effects[61]
        sample = channel.get_sound()
        base = self.playback.mixer.get_num_channels()
        other = self.audio.practice_audio()
        try:
            bank = other.playback
            self.assertEqual(other.volume_levels['master'], 5)
            other.set_volume_level('master', 7)
            self.assertEqual(self.audio.volume_levels['master'], 5)
            self.assertEqual(bank.effect_channel, base + 5)
            self.assertEqual(bank.closing_voice.tail_channel, base + 7)
            self.assertEqual(bank.music_channel_ids[bank.channels['music']], base + 1)
            other.add_sound(61)
            other.flush()
            self.assertGreaterEqual(bank.effect_channel_ids[bank.effects[61]], base + 8)
            self.audio.copy_settings(other)
        finally:
            other.close()
        self.assertTrue(self.audio.paused)
        self.assertEqual(self.audio.volume_levels['master'], 7)
        self.assertEqual(self.playback.mixer.get_num_channels(), base)
        self.assertIs(channel.get_sound(), sample)
        self.audio.pause(False)
        self.assertTrue(self.audio.sound_playing(61))

    def test_replay_seek_stops_only_its_bank_and_returns_the_paused_game_intact(self):
        from pop2.ghost_sound import MIXED, MUSIC, START
        from pop2.ghost_track import Track
        from pop2.ghost_viewer import RouteViewer
        from tests.test_ghost_track import pose, segment

        self.audio.add_sound(61)
        self.audio.flush()
        self.audio.pause(True)
        channel = self.playback.effects[61]
        sample = channel.get_sound()
        base = self.playback.mixer.get_num_channels()
        track = Track()
        part = segment(track, 1, [pose(1)] * 10)
        part.stage.sounds = [(0, ((START, 10, MIXED), (MUSIC, 40, 0)))]
        viewer = RouteViewer(track, None)
        self.addCleanup(viewer.close)
        viewer.listen(self.audio)
        viewer.advance(10)
        bank = viewer.sound.engine.playback
        self.assertIn(10, bank.playing_effects())
        self.assertTrue(bank.busy('music'))
        self.assertGreater(self.playback.mixer.get_num_channels(), base)
        viewer.activate('seek', x=100)
        self.assertFalse(bank.playing_effects())
        self.assertFalse(bank.busy('music'))
        viewer.dragging = False
        viewer.advance(11)
        self.assertTrue(bank.busy('music'))
        self.assertFalse(bank.playing_effects())
        music = bank.channels['music']
        for rate in (2, 4, .5, 1, 2):
            with self.subTest(rate=rate):
                viewer.activate('rate')
                self.assertEqual(viewer.rate, rate)
                self.assertTrue(bank.busy('music'))
                # The remainder of this one-second fixture fits in one
                # 341 ms block at 4x. Longer songs queue at 4x too.
                self.assertEqual(music.get_queue() is not None, rate in (.5, 2))
                if rate == 4:
                    remaining = bank.sounds[40].get_length() - viewer.tick / 60
                    self.assertAlmostEqual(music.get_sound().get_length(), remaining / 4, delta=1 / 48000)
                self.assertFalse(bank.playing_effects())
                self.assertIs(channel.get_sound(), sample)
        viewer.close()
        self.assertTrue(self.audio.paused)
        self.assertEqual(self.playback.mixer.get_num_channels(), base)
        self.assertIs(channel.get_sound(), sample)
        self.audio.pause(False)
        self.assertTrue(self.audio.sound_playing(61))

    def test_distinct_effects_mix_regardless_of_priority_or_request_order(self):
        for cues in ((61, 294, 7), (7, 294, 61)):
            with self.subTest(cues=cues):
                self.audio.reset()
                for cue in cues:
                    self.audio.add_sound(cue)
                    self.assertTrue(self.audio.sound_playing(cue))
                self.audio.flush()
                self.assertEqual(set(self.playback.playing_effects()), set(cues))
                self.assertEqual(len({id(channel) for channel in self.playback.effects.values()}), 3)
                self.assertTrue(all(self.audio.sound_playing(cue) for cue in cues))

    def test_new_effect_does_not_cut_an_already_playing_effect(self):
        self.audio.add_sound(61)
        self.audio.flush()
        bones = self.playback.effects[61]
        self.audio.add_sound(7)
        self.audio.flush()
        self.assertIs(self.playback.effects[61], bones)
        self.assertTrue(bones.get_busy())
        self.assertTrue(self.audio.sound_playing(7))

    def test_pool_grows_past_default_sdl_channel_count_without_stealing(self):
        cues = (7, 8, 9, 13, 14, 15, 27, 31, 51, 60, 61, 69, 71, 294, 295, 296)
        for cue in cues:
            self.audio.add_sound(cue)
        self.audio.flush()
        self.assertEqual(set(self.playback.playing_effects()), set(cues))
        self.assertEqual(len(self.playback.effect_channels), len(cues))
        self.assertTrue(all(channel.get_busy() for channel in self.playback.effects.values()))

    def test_same_cue_is_coalesced_and_never_restarted_even_for_mode_two(self):
        self.audio.cues[61]['mode'] = 2
        for _ in range(20):
            self.audio.add_sound(61)
        self.audio.flush()
        self.assertEqual(len(self.playback.effect_channels), 1)
        self.clock.wait(.6)
        for _ in range(20):
            self.audio.add_sound(61)
            self.audio.flush()
        self.assertEqual(len(self.playback.effect_channels), 1)
        self.clock.wait(.55)
        self.assertFalse(self.audio.sound_playing(61))
        self.audio.add_sound(61)
        self.audio.flush()
        self.assertTrue(self.audio.sound_playing(61))
        self.assertEqual(len(self.playback.effect_channels), 1)

    def test_sword_clash_restarts_before_the_previous_clash_ends(self):
        self.audio.cues[10].update(mode=2, duration=0.463)
        self.audio.cues[61]['duration'] = 0.5
        playback = TimedPlayback(self.audio.cues)
        with patch.object(self.audio, 'playback', playback):
            self.audio.add_sound(61)
            self.audio.add_sound(10)
            self.audio.flush()
            playback.advance(0.3)
            self.assertAlmostEqual(playback.effects[10], 0.163)

            self.audio.add_sound(10)
            self.audio.add_sound(10)
            self.audio.flush()
            self.assertAlmostEqual(playback.effects[10], 0.463)
            self.assertAlmostEqual(playback.effects[61], 0.2)

    def test_staggered_desert_stones_restart_the_same_voice_over_the_wave(self):
        self.audio.cues[51]['duration'] = 3.301
        self.audio.cues[52].update(mode=2, duration=0.738)
        playback = TimedPlayback(self.audio.cues)
        with patch.object(self.audio, 'playback', playback), \
                patch.object(playback, 'play_effect', wraps=playback.play_effect) as play:
            self.audio.add_sound(51)
            self.audio.flush()
            # The chamber's rise requests come at offsets 0, 2, 7 and 8.
            # Simultaneous stones share one request.
            for delay in (0, 2, 5, 1):
                playback.advance(delay / 12)
                self.audio.add_sound(52)
                self.audio.add_sound(52)
                self.audio.flush()
                self.assertAlmostEqual(playback.effects[52], 0.738)
            self.assertEqual(play.call_args_list, [call(51)] + [call(52)] * 4)
            self.assertAlmostEqual(playback.effects[51], 3.301 - 8 / 12)

    def test_loose_floor_impacts_restart_one_debris_voice_across_updates(self):
        self.audio.cues[26].update(mode=2, duration=0.954)
        self.audio.cues[9]['duration'] = 1.0
        playback = TimedPlayback(self.audio.cues)
        with patch.object(self.audio, 'playback', playback), \
                patch.object(playback, 'play_effect', wraps=playback.play_effect) as play:
            self.audio.add_sound(26)
            self.audio.add_sound(9)
            self.audio.flush()
            playback.advance(6 / 12)
            self.audio.add_sound(26)
            self.audio.add_sound(26)
            self.audio.flush()
            self.assertEqual(play.call_args_list, [call(26), call(9), call(26)])
            self.assertAlmostEqual(playback.effects[26], 0.954)
            self.assertAlmostEqual(playback.effects[9], 0.5)

    def test_stop_sound_is_selective_and_idle_channels_are_reused(self):
        for cue in (61, 294, 17):
            self.audio.add_sound(cue)
        self.audio.flush()
        first = self.playback.effects[61]
        self.audio.stop_sound(61)
        self.assertFalse(self.audio.sound_playing(61))
        self.assertTrue(self.audio.sound_playing(294))
        self.assertTrue(self.audio.sound_playing(17))
        self.audio.add_sound(7)
        self.audio.flush()
        self.assertIs(self.playback.effects[7], first)
        self.assertEqual(len(self.playback.effect_channels), 2)

    def test_doors_keep_one_shared_channel_while_distinct_effects_mix(self):
        for _ in range(10):
            self.audio.add_sound(17)
        for cue in (61, 294):
            self.audio.add_sound(cue)
        self.audio.flush()
        self.assertNotIn(17, self.playback.effects)
        self.assertEqual(set(self.playback.playing_effects()), {61, 294})
        self.audio.add_sound(18)
        self.audio.flush()
        self.assertIs(self.playback.channels['mechanism'].get_sound(), self.playback.sounds[18])
        self.assertEqual(set(self.playback.playing_effects()), {61, 294})

    def test_pause_mute_and_reset_apply_to_all_active_and_future_effects(self):
        for cue in (61, 294):
            self.audio.add_sound(cue)
        self.audio.flush()
        self.audio.pause(True)
        time.sleep(1.05)
        self.assertEqual(set(self.playback.playing_effects()), {61, 294})
        self.audio.add_sound(7)
        self.audio.flush()
        self.assertNotIn(7, self.playback.playing_effects())
        self.assertTrue(self.audio.sound_playing(7))
        self.audio.set_sound_enabled(False)
        self.assertTrue(all(channel.get_volume() == 0 for channel in self.playback.effect_channels))
        self.audio.pause(False)
        self.audio.flush()
        self.assertTrue(self.audio.sound_playing(7))
        self.assertEqual(self.playback.effects[7].get_volume(), 0)
        self.assertTrue(self.audio.effect_busy)
        self.audio.set_sound_enabled(True)
        self.assertTrue(all(channel.get_volume() == 1 for channel in self.playback.effect_channels))
        self.audio.add_sound(8)
        self.audio.reset()
        self.audio.flush()
        self.assertFalse(self.audio.effect_busy)
        self.assertFalse(self.playback.playing_effects())
        self.assertFalse(self.audio.pending_effects)

    def test_a_burning_screenshot_plays_the_ports_own_fire_sound(self):
        from pygame import mixer
        from pop2.fire_sound import fire_pcm

        burn = self.playback.ui_sounds['burn']
        self.assertIsNot(burn, self.playback.sounds[69])          # no longer the game's lava cue
        self.assertEqual(self.playback.sounds[69].get_volume(), 1)
        import numpy
        from pop2.fire_sound import fire_samples

        rate, _bits, channels = mixer.get_init()
        # 20% louder three times than the 88% it had: past what a sound's own volume reaches,
        # so made louder, rounded once from the synthesis (not the quiet sound's samples
        # scaled). Beside the sound made at 1, half a step of each rounding apart.
        gain = 0.88 * 1.2 * 1.2 * 1.2
        self.assertEqual(burn.get_volume(), 1)
        self.assertLouder(burn.get_raw(), fire_pcm(rate, channels), gain, tolerance=0.5 + 0.5 * gain)
        made = numpy.frombuffer(burn.get_raw(), dtype='<i2').reshape(-1, channels).astype(float)
        exact = fire_samples(rate) * 32767 * 0.88 * 1.2 * 1.2 * 1.2
        for channel in range(channels):
            self.assertLessEqual(abs(made[:, channel] - exact).max(), 0.5)
        self.assertLess(abs(made).max(), 32767 * 0.15)   # far from full scale: nothing cut off
        self.playback.play_ui('burn')
        self.assertIs(self.playback.ui_channels['click'].get_sound(), burn)
        del self.playback.ui_sounds['burn']
        self.playback.play_ui('burn')

    def assertLouder(self, raw, original, gain, tolerance=0.5):
        import numpy

        louder, original = (numpy.frombuffer(data, dtype='<i2').astype(float) for data in (raw, original))
        self.assertEqual(len(louder), len(original))
        self.assertGreater(abs(original).max(), 0)
        self.assertLessEqual(abs(louder - original * gain).max(), tolerance)   # rounded, never clipped here

    def test_the_users_fire_recording_beside_the_audio_replaces_the_ports_sound(self):
        from pygame import mixer
        from pop2.audio import MixerPlayback

        fire = Sample(b' ' * 3000, 8000).wav()
        Path(self.directory.name, 'menu-burn.wav').write_bytes(fire)
        cues = {69: {'mode': 1, 'priority': 69, 'file': 'sample.wav'}}
        playback = MixerPlayback(self.directory.name, cues)
        burn = playback.ui_sounds['burn']
        self.assertNotEqual(burn.get_raw(), self.playback.ui_sounds['burn'].get_raw())
        self.assertEqual(burn.get_volume(), 1)
        recorded = mixer.Sound(file=io.BytesIO(fire)).get_raw()
        # This recording is loud (a steady 75% of full scale): it is made only as loud as it
        # goes without being cut off, not distorted at full scale.
        peak = max(abs(value) for value in memoryview(recorded).cast('h'))
        self.assertGreater(peak * 0.88 * 1.2 * 1.2 * 1.2, 32767)
        self.assertLouder(burn.get_raw(), recorded, 32767 / peak)
        playback.play_ui('burn')
        self.assertIs(playback.ui_channels['click'].get_sound(), burn)
        # One that is quiet enough (like the user's, near 11%) is made louder by all of it.
        fire = Sample(b'\x90\x70' * 1500, 8000).wav()
        Path(self.directory.name, 'menu-burn.wav').write_bytes(fire)
        quiet = MixerPlayback(self.directory.name, cues).ui_sounds['burn']
        self.assertLouder(quiet.get_raw(), mixer.Sound(file=io.BytesIO(fire)).get_raw(), 0.88 * 1.2 * 1.2 * 1.2)
        # A file that cannot be read leaves the port's own sound.
        Path(self.directory.name, 'menu-burn.wav').write_bytes(b'not a wave')
        playback = MixerPlayback(self.directory.name, cues)
        self.assertEqual(playback.ui_sounds['burn'].get_raw(), self.playback.ui_sounds['burn'].get_raw())


    def test_the_ruins_bat_squeaks_on_a_channel_of_its_own_from_its_side(self):
        from pop2.bat_sound import bat_pcm
        from pygame import mixer

        rate, _bits, channels = mixer.get_init()
        squeak = self.playback.ambient_sounds['bat']
        self.assertEqual(squeak.get_raw(), bat_pcm(rate, channels))
        self.audio.add_sound(61)
        self.audio.flush()
        effects = dict(self.playback.effects)
        self.audio.play_ambient('bat', 1.0)
        channel = self.playback.ambient_channel
        self.assertIs(channel.get_sound(), squeak)
        self.assertNotIn(channel, self.playback.effect_channels)
        self.assertEqual(self.playback.effects, effects)
        # Muted or paused, it is not heard.
        channel.stop()
        self.audio.set_sound_enabled(False)
        self.audio.play_ambient('bat')
        self.assertFalse(channel.get_busy())
        self.audio.set_sound_enabled(True)
        self.audio.pause(True)
        self.audio.play_ambient('bat')
        self.assertFalse(channel.get_busy())

    def test_paused_bat_resumes_with_current_volume_and_original_pan(self):
        import numpy as np

        # A steady tone keeps this independent of where the pause falls in a chirp.
        tone = np.tile([12000, 12000], (48000, 1)).astype('<i2')
        self.playback.ambient_sounds['bat'] = self.playback.mixer.Sound(buffer=tone.tobytes())
        self.clock.blocks = []

        def levels():
            self.clock.wait(.04)
            return tuple(self.clock.blocks[-1][-2:])

        self.audio.play_ambient('bat', 1)
        left, right = levels()
        self.assertTrue(0 < left < right)
        self.audio.pause(True)
        self.audio.set_volume_level('sound', 50)
        self.audio.pause(False)
        quieter = levels()
        # SDL stores each side's gain in one byte.
        np.testing.assert_allclose(quieter, [left / 4, right / 4], atol=12000 / 255 + 1)
        self.audio.set_sound_enabled(False)
        self.assertEqual(levels(), (0, 0))
        self.audio.set_sound_enabled(True)
        self.assertEqual(levels(), quieter)
        self.audio.set_volume_level('master', 0)
        self.assertEqual(levels(), (0, 0))

    def test_replacing_a_squeak_keeps_the_new_side_and_effects_volume(self):
        self.clock.blocks = []
        self.audio.play_ambient('bat', 1)
        self.clock.wait(.04)
        self.audio.play_ambient('bat', -1)
        self.clock.wait(.04)
        block = abs(self.clock.blocks[-1])
        self.assertGreater(max(block[::2]), max(block[1::2]))
        self.audio.set_volume_level('sound', 0)
        self.audio.play_ambient('bat', 1)
        self.clock.wait(.04)
        self.assertFalse(self.clock.blocks[-1].any())

    def test_reset_discards_a_paused_bat_even_when_the_music_carries_over(self):
        for keep in (False, True):
            with self.subTest(keep=keep):
                self.audio.play_ambient('bat', -1)
                self.audio.pause(True)
                self.assertTrue(self.playback.ambient_channel.get_busy())
                self.audio.reset(keep_music=keep)
                self.audio.pause(False)
                self.assertFalse(self.playback.ambient_channel.get_busy())

    def test_effect_pool_never_steals_music_menu_or_mechanism_channels(self):
        self.audio.add_song(40)
        self.audio.add_sound(17)
        self.audio.flush()
        self.playback.play_ui('click')
        music = self.playback.channels['music'].get_sound()
        door = self.playback.channels['mechanism'].get_sound()
        menu = self.playback.ui_channels['click'].get_sound()
        for cue in (7, 8, 9, 13, 14, 15, 27, 31, 51, 60, 61, 69, 71, 294, 295):
            self.audio.add_sound(cue)
        self.audio.flush()
        self.assertIs(self.playback.channels['music'].get_sound(), music)
        self.assertIs(self.playback.channels['mechanism'].get_sound(), door)
        self.assertIs(self.playback.ui_channels['click'].get_sound(), menu)
        self.assertTrue(self.audio.song_playing(40))
        self.assertTrue(self.audio.sound_playing(17))

    def test_death_waits_for_all_relevant_effects_not_only_the_latest(self):
        self.audio.add_sound(7)
        self.audio.add_sound(272)
        self.audio.flush()
        self.assertFalse(self.audio.death_ready())
        self.audio.stop_sound(7)
        self.assertTrue(self.audio.death_ready())
        self.assertTrue(self.audio.effect_busy)
        self.audio.stop_sound(272)
        self.assertFalse(self.audio.effect_busy)

    def test_the_surf_sounds_on_past_its_wave_and_holds_no_death(self):
        self.audio.add_sound(51)
        self.audio.flush()
        surf = self.playback.effects[51]
        self.clock.wait(.6)   # past the end of its half-second sample
        self.assertTrue(surf.get_busy())
        self.assertTrue(self.audio.sound_playing(51))
        self.assertTrue(self.audio.death_ready())
        self.assertFalse(self.audio.effect_busy)
        self.audio.add_sound(7)
        self.assertFalse(self.audio.death_ready())
        self.assertTrue(self.audio.effect_busy)
        self.audio.flush()
        self.assertFalse(self.audio.death_ready())
        self.audio.stop_sound(7)
        self.assertTrue(self.audio.death_ready())
        self.assertIs(self.playback.effects[51], surf)
        self.audio.stop_sound(51)
        self.assertFalse(surf.get_busy())
        self.assertFalse(self.audio.sound_playing(51))

    def test_contact_still_suppresses_the_same_ticks_redundant_empty_swing(self):
        for contact in (10, 12, 31):
            with self.subTest(contact=contact):
                self.audio.reset()
                for cue in (11, 294, contact):
                    self.audio.add_sound(cue)
                self.audio.flush()
                self.assertEqual(set(self.playback.playing_effects()), {294, contact})

    def test_intro_effect_clears_game_effects_and_pending_requests(self):
        self.audio.add_sound(61)
        self.audio.flush()
        self.audio.add_sound(294)
        self.audio.play_intro(7, 1)
        self.audio.flush()
        self.assertFalse(self.playback.playing_effects())
        self.assertTrue(self.audio.sound_playing(7))
        self.assertFalse(self.audio.sound_playing(294))

    def test_stop_discards_stale_frame_events_without_blocking_later_frames(self):
        self.audio.add_sound(8)
        self.audio.flush()
        self.audio.stop_sound(8)
        state = SimpleNamespace(sound_events=[8, 7], actor_type=0)
        self.audio.drain(state)
        self.audio.flush()
        self.assertEqual(set(self.playback.playing_effects()), {7})
        self.assertFalse(state.sound_events)
        state.sound_events = [8]
        self.audio.drain(state)
        self.audio.flush()
        self.assertTrue(self.audio.sound_playing(8))

    def test_active_effect_is_not_resubmitted_to_playback(self):
        with patch.object(self.playback, 'play_effect', wraps=self.playback.play_effect) as play:
            for _ in range(5):
                self.audio.add_sound(61)
                self.audio.flush()
            play.assert_called_once_with(61)


class FormatTests(unittest.TestCase):
    def test_pcm_wav_preserves_samples_rate_and_channel_count(self):
        sample = Sample(bytes((0, 64, 128, 255)), 11127)
        with wave.open(io.BytesIO(sample.wav())) as reader:
            self.assertEqual((reader.getframerate(), reader.getnchannels()), (11127, 1))
            self.assertEqual(reader.readframes(4), sample.pcm)

    def test_sustain_metadata_is_opt_in_and_does_not_modify_pcm(self):
        sample = Sample(b"\x80" * 8, 22050, loop_start=2, loop_end=7)
        self.assertNotIn(b"smpl", sample.wav())
        self.assertIn(b"smpl", sample.wav(sustain=True))
        with wave.open(io.BytesIO(sample.wav(sustain=True))) as reader:
            self.assertEqual(reader.readframes(8), sample.pcm)

    def test_mohawk_pcm_data_and_truncation(self):
        header = struct.pack(">IHBB", 11025 << 16, 4, 8, 1) + bytes(12)
        chunk = b"Data" + struct.pack(">I", len(header) + 4) + header + b"abcd"
        sample = digitized_sound(chunk)
        self.assertEqual((sample.pcm, sample.rate), (b"abcd", 11025))
        with self.assertRaises(ValueError):
            digitized_sound(chunk[:-1])

    def test_mohawk_retains_loop_region_and_full_32bit_frame_count(self):
        pcm = b'a' * 70000
        header = struct.pack('>HIBBHHII', 11025, len(pcm), 8, 1, 0, 65535, 5025, 11520)
        sample = digitized_sound(b'Data' + struct.pack('>I', len(header) + len(pcm)) + header + pcm)
        self.assertEqual((sample.rate, len(sample.pcm)), (11025, 70000))
        self.assertEqual((sample.loop_start, sample.loop_end, sample.loop_count), (5025, 11520, 65535))

    def test_mohawk_out_of_range_loop_words_do_not_loop_an_ordinary_effect(self):
        header = struct.pack('>HIBBHHII', 11025, 4, 8, 1, 0, 65535, 134732, 25032688)
        sample = digitized_sound(b'Data' + struct.pack('>I', 24) + header + b'abcd')
        self.assertEqual((sample.loop_start, sample.loop_end, sample.loop_count), (0, 0, 0))

    def test_standard_sound_header_and_truncation(self):
        data = struct.pack(">HHHHHI", 2, 0, 1, 0x8051, 0, 14)
        data += struct.pack(">5IBB", 0, 4, 22050 << 16, 0, 0, 0, 67) + b"abcd"
        sample = standard_sound(data)
        self.assertEqual((sample.pcm, sample.base_note), (b"abcd", 67))
        with self.assertRaises(ValueError):
            standard_sound(data[:-1])

    def test_invalid_mohawk_header_and_tables_are_rejected(self):
        for data in (b"", b"MHWK" + bytes(4) + b"RSRC" + bytes(16)):
            with self.assertRaises(ValueError):
                mohawk_resources(data)


class SdlPlaybackTests(unittest.TestCase):
    def test_mechanism_loop_survives_foreground_playback_and_stop(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'sample.wav').write_bytes(Sample(b'\x90\x70' * 4000, 8000).wav())
            cues = {cue: {'file': 'sample.wav'} for cue in (17, 18, 61)}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                playback = MixerPlayback(directory, cues, mix_mechanisms=True)
                try:
                    playback.play('mechanism', 17)
                    movement = playback.channels['mechanism']
                    playback.play('effect', 61)
                    self.assertTrue(movement.get_busy())
                    self.assertIs(movement.get_sound(), playback.sounds[17])
                    self.assertTrue(playback.busy('effect'))
                    self.assertEqual(playback.effect_channel, 5)
                    playback.stop('effect')
                    self.assertTrue(movement.get_busy())
                    self.assertFalse(playback.busy('effect'))
                    playback.play('effect', 61)
                    playback.play('mechanism', 18)
                    self.assertIs(playback.gate_tail, movement)
                    self.assertIs(playback.channels['mechanism'].get_sound(), playback.sounds[18])
                    self.assertIs(playback.channels['effect'].get_sound(), playback.sounds[61])
                    playback.play('effect', 61)
                    self.assertTrue(playback.gate_tail.get_busy())
                    self.assertEqual(playback.gate_release.positions[5], 0)
                    playback.stop('mechanism')
                    self.assertFalse(playback.gate_tail.get_busy())
                    self.assertFalse(playback.busy('mechanism'))
                    self.assertTrue(playback.busy('effect'))
                finally:
                    playback.close()

    def test_mixed_mechanism_pause_mute_and_close_include_both_gate_channels(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'sample.wav').write_bytes(Sample(b'\x90\x70' * 8000, 8000).wav())
            cues = {cue: {'file': 'sample.wav'} for cue in (17, 18, 61)}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                playback = MixerPlayback(directory, cues, mix_mechanisms=True)
                try:
                    time.sleep(.02)
                    playback.play('mechanism', 17)
                    playback.play('effect', 61)
                    playback.pause(True)
                    time.sleep(.04)
                    for bus in ('effect', 'mechanism'):
                        self.assertTrue(playback.busy(bus))
                    playback.pause(False)
                    playback.play('mechanism', 18)
                    playback.pause(True)
                    position = playback.gate_release.positions[5]
                    time.sleep(.04)
                    self.assertEqual(playback.gate_release.positions[5], position)
                    playback.set_volume('effect', .5)
                    self.assertEqual(playback.channels['effect'].get_volume(), .5)
                    self.assertEqual(playback.channels['mechanism'].get_volume(), 1)
                    playback.set_volume('mechanism', 0)
                    self.assertFalse(playback.gate_tail.get_busy())
                    self.assertTrue(playback.busy('mechanism'))
                    self.assertEqual(playback.channels['mechanism'].get_volume(), 0)
                    playback.pause(False)
                finally:
                    playback.close()
                self.assertFalse(playback.gate_release.positions)
                self.assertIsNone(playback.mixer.get_init())

    def test_gate_slam_has_exact_eleven_frame_lead_in_without_changing_the_sample(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'sample.wav').write_bytes(Sample(b'\x90\x70' * 1000, 8000).wav())
            cues = {20: {'file': 'sample.wav'}, 27: {'file': 'sample.wav'}}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                from pygame import mixer
                make_sound = mixer.Sound
                loaded = []

                def load_sound(*args, **kwargs):
                    sound = make_sound(*args, **kwargs)
                    if args:
                        loaded.append(sound.get_raw())
                    return sound

                with patch.object(mixer, 'Sound', side_effect=load_sound):
                    playback = MixerPlayback(directory, cues)
                try:
                    delayed = playback.sounds[20].get_raw()
                    self.assertEqual(GATE_SLAM_DELAY, 11 / 60)
                    self.assertEqual(delayed, bytes(8800 * 4) + loaded[0])
                    self.assertEqual(playback.sounds[27].get_raw(), loaded[1])
                    playback.play('effect', 20)
                    playback.pause(True)
                    time.sleep(.2)
                    self.assertTrue(playback.busy('effect'))
                    self.assertIs(playback.channels['effect'].get_sound(), playback.sounds[20])
                    playback.pause(False)
                    playback.stop('effect')
                    self.assertFalse(playback.busy('effect'))
                finally:
                    playback.close()

    def test_gate_sustain_crosses_multiple_repeats_but_is_not_an_infinite_orphan(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'sample.wav').write_bytes(
                Sample(bytes((128, 140, 160, 140, 128, 116, 96, 116)) * 80, 8000).wav())
            cues = {17: {'file': 'sample.wav'}, 18: {'file': 'sample.wav'}}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                playback = MixerPlayback(directory, cues)
                clock = MixClock(playback.gate_release.library)
                try:
                    playback.play('effect', 17)
                    sound = playback.channels['effect'].get_sound()
                    for _ in range(12):
                        clock.wait(.02)
                        self.assertTrue(playback.busy('effect'))
                        playback.sustain_gate()
                        self.assertIs(playback.channels['effect'].get_sound(), sound)
                    playback.pause(True)
                    clock.wait(.12)
                    playback.pause(False)
                    self.assertTrue(playback.busy('effect'))
                    playback.sustain_gate()
                    clock.wait(.12)
                    self.assertFalse(playback.busy('effect'))
                finally:
                    clock.close()
                    playback.close()

    def test_clean_stop_release_also_crosses_a_loop_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'sample.wav').write_bytes(Sample(b'\x90' * 40, 8000).wav())
            cues = {17: {'file': 'sample.wav'}, 18: {'file': 'sample.wav'}}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                playback = MixerPlayback(directory, cues)
                try:
                    playback.gate_lifetimes = {17: 1000}
                    playback.play('effect', 17)
                    playback.play('effect', 18)
                    time.sleep(.04)
                    self.assertEqual(playback.gate_release.positions[0], 576)
                finally:
                    playback.close()

    def test_mixer_can_close_while_a_gate_release_is_active(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "sample.wav").write_bytes(Sample(b"\x90" * 1600, 8000).wav())
            cues = {17: {"file": "sample.wav"}, 18: {"file": "sample.wav"}}
            with patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}):
                playback = MixerPlayback(directory, cues)
                try:
                    playback.play("effect", 17)
                    playback.play("effect", 18)
                finally:
                    playback.close()
                self.assertIsNone(playback.mixer.get_init())

    def test_gate_stop_starts_immediately_with_a_short_independent_movement_tail(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "sample.wav").write_bytes(Sample(b"\x90" * 1600, 8000).wav())
            cues = {17: {"file": "sample.wav"}, 18: {"file": "sample.wav"}}
            with patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}):
                playback = MixerPlayback(directory, cues)
                try:
                    time.sleep(0.02)
                    playback.set_volume("effect", 0.5)
                    playback.play("effect", 17)
                    movement = playback.channels["effect"]
                    movement_sound = movement.get_sound()
                    original = playback.sounds[17].get_raw()
                    playback.play("effect", 18)
                    self.assertIs(playback.gate_tail, movement)
                    self.assertIs(playback.channels["effect"].get_sound(), playback.sounds[18])
                    self.assertIs(playback.gate_tail.get_sound(), movement_sound)
                    self.assertIs(movement_sound, playback.sounds[17])
                    self.assertEqual(playback.sounds[17].get_raw(), original)
                    self.assertEqual(playback.channels["effect"].get_volume(), 0.5)
                    playback.pause(True)
                    position = playback.gate_release.positions[0]
                    time.sleep(0.04)
                    self.assertEqual(playback.gate_release.positions[0], position)
                    self.assertTrue(playback.busy("effect"))
                    playback.pause(False)
                    time.sleep(0.10)
                    self.assertFalse(playback.gate_tail.get_busy())
                    self.assertEqual(playback.gate_release.positions[0], 576)
                    self.assertEqual(playback.sounds[17].get_raw(), original)
                    self.assertTrue(playback.busy("effect"))
                    playback.stop("effect")
                    self.assertFalse(playback.busy("effect"))
                    playback.play("effect", 17)
                    playback.play("effect", 18)
                    playback.set_volume("effect", 0)
                    self.assertFalse(playback.gate_tail.get_busy())
                    self.assertEqual(playback.channels["effect"].get_volume(), 0)
                    self.assertTrue(playback.busy("effect"))
                finally:
                    playback.close()

    def test_real_sdl_channels_pause_resume_and_stop_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "sample.wav").write_bytes(Sample(b"\x90" * 800, 8000).wav())
            cues = {1: {"file": "sample.wav"}}
            with patch.dict(os.environ, {"SDL_AUDIODRIVER": "dummy"}):
                playback = MixerPlayback(directory, cues)
                try:
                    # SDL_mixer uses tick zero as its unpaused sentinel.
                    time.sleep(0.02)
                    playback.play("music", 1)
                    playback.play("effect", 1)
                    playback.set_volume("music", 0.0)
                    playback.play("music", 1)
                    self.assertEqual(playback.channels["music"].get_volume(), 0.0)
                    self.assertTrue(playback.busy("music"))
                    self.assertTrue(playback.busy("effect"))
                    playback.pause(True)
                    time.sleep(0.16)
                    self.assertTrue(playback.busy("music"))
                    playback.stop("effect")
                    self.assertFalse(playback.busy("effect"))
                    playback.pause(False)
                    time.sleep(0.16)
                    self.assertFalse(playback.busy("music"))
                finally:
                    playback.close()


class MixerSeekTests(unittest.TestCase):
    def test_pcm_offset_is_aligned_to_whole_sample_frames(self):
        playback = MixerPlayback.__new__(MixerPlayback)
        playback.mixer = Mock()
        playback.mixer.get_init.return_value = (48000, -16, 2)
        original = Mock()
        pcm = bytes(range(256)) * 1000
        original.get_raw.return_value = pcm
        playback.sounds = {40: original}
        channel = Mock()
        playback.channels = {"music": channel}
        playback.play("music", 40, offset=.25)
        playback.mixer.Sound.assert_called_once_with(buffer=pcm[48000:])
        channel.play.assert_called_once_with(playback.mixer.Sound.return_value)
        playback.play("music", 40, offset=100)
        channel.stop.assert_called_once()


class MixerGateTransitionTests(unittest.TestCase):
    def setUp(self):
        self.playback = MixerPlayback.__new__(MixerPlayback)
        self.playback.sounds = {cue: Mock() for cue in (7, 17, 18, 20)}
        self.effect, self.music, self.tail = Mock(), Mock(), Mock()
        self.playback.channels = {"effect": self.effect, "music": self.music}
        self.playback.gate_tail = self.tail
        self.playback.effects = {}
        self.playback.effect_channels = []
        self.playback.effect_channel, self.playback.tail_channel = 0, 2
        self.playback.gate_release = Mock()
        self.playback.gate_duck = None
        self.playback.gate_lifetimes = {17: 1045}
        self.effect.get_sound.return_value = self.playback.sounds[17]
        self.effect.get_busy.return_value = True
        self.effect.get_volume.return_value = 0.5

    def test_gate_movement_loops_in_the_mixer_without_a_queued_restart(self):
        self.playback.play('effect', 17)
        self.effect.play.assert_called_once_with(self.playback.sounds[17], loops=-1)
        self.effect.queue.assert_not_called()
        self.playback.gate_release.expire.assert_called_once_with(0, 1045)

    def test_only_an_active_movement_sample_can_have_its_deadline_renewed(self):
        self.effect.get_sound.return_value = self.playback.sounds[20]
        self.playback.sustain_gate()
        self.effect.get_sound.return_value = self.playback.sounds[17]
        self.effect.get_busy.return_value = False
        self.playback.sustain_gate()
        self.playback.gate_release.expire.assert_not_called()

    def test_music_playback_of_the_same_resource_is_not_looped(self):
        self.playback.play('music', 17)
        self.music.play.assert_called_once_with(self.playback.sounds[17])
        self.playback.gate_release.expire.assert_not_called()

    def test_only_a_playing_gate_movement_to_stop_transition_gets_a_fading_tail(self):
        self.playback.play("effect", 18)
        self.assertIs(self.playback.channels["effect"], self.tail)
        self.assertIs(self.playback.gate_tail, self.effect)
        self.playback.gate_release.start.assert_called_once_with(0)
        self.assertEqual((self.playback.effect_channel, self.playback.tail_channel), (2, 0))
        self.effect.fadeout.assert_not_called()
        self.tail.set_volume.assert_called_once_with(0.5)
        self.tail.play.assert_called_once_with(self.playback.sounds[18])
        self.tail.queue.assert_not_called()
        self.effect.stop.assert_not_called()
        self.effect.play.assert_not_called()

    def test_unrelated_cue_replacement_is_unchanged(self):
        self.playback.play("effect", 7)
        self.effect.play.assert_called_once_with(self.playback.sounds[7])
        self.effect.fadeout.assert_not_called()
        self.tail.play.assert_not_called()
        self.playback.gate_release.start.assert_not_called()

    def test_delayed_slam_releases_movement_smoothly_without_cutting_its_attack(self):
        self.playback.play('effect', 20)
        self.assertIs(self.playback.channels['effect'], self.tail)
        self.playback.gate_release.start.assert_called_once_with(0)
        self.effect.stop.assert_not_called()
        self.tail.play.assert_called_once_with(self.playback.sounds[20])
        self.playback.gate_release.cancel.assert_called_once_with(2)

    def test_consecutive_stops_release_the_correct_alternating_channel(self):
        self.playback.play("effect", 18)
        self.playback.play("effect", 17)
        self.tail.get_sound.return_value = self.playback.sounds[17]
        self.tail.get_busy.return_value = True
        self.playback.play("effect", 18)
        self.assertEqual(self.playback.gate_release.start.call_args_list, [call(0), call(2)])
        self.assertEqual((self.playback.effect_channel, self.playback.tail_channel), (0, 2))
        self.assertIs(self.playback.channels["effect"], self.effect)

    def test_new_effect_clears_the_previous_release_tail(self):
        self.playback.play("effect", 18)
        self.playback.play("effect", 20)
        self.effect.stop.assert_called_once_with()
        self.tail.play.assert_called_with(self.playback.sounds[20])

    def test_finished_movement_does_not_leave_a_tail(self):
        self.effect.get_busy.return_value = False
        self.playback.play("effect", 18)
        self.effect.play.assert_called_once_with(self.playback.sounds[18])
        self.effect.fadeout.assert_not_called()
        self.playback.gate_release.start.assert_not_called()

    def test_stop_after_another_cue_does_not_leave_a_tail(self):
        self.effect.get_sound.return_value = self.playback.sounds[20]
        self.playback.play("effect", 18)
        self.effect.play.assert_called_once_with(self.playback.sounds[18])
        self.effect.fadeout.assert_not_called()
        self.playback.gate_release.start.assert_not_called()

    def test_pause_mute_and_reset_include_the_tail(self):
        self.playback.play("effect", 18)
        self.playback.pause(True)
        for channel in (self.effect, self.music, self.tail):
            channel.pause.assert_called_once()
        self.playback.pause(False)
        for channel in (self.effect, self.music, self.tail):
            channel.unpause.assert_called_once()
        self.playback.set_volume("effect", 0)
        self.effect.set_volume.assert_called_once_with(0)
        self.tail.set_volume.assert_called_with(0)
        self.effect.stop.assert_called_once()
        self.playback.stop("effect")
        self.tail.stop.assert_called_with()
        self.assertEqual(self.effect.stop.call_count, 2)
        self.music.stop.assert_not_called()


if __name__ == "__main__":
    unittest.main()
