"""Changing soundtracks without seeking the scene or advancing a paused game."""

import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pop2.audio import AudioEngine, DOS_SPEAKER_MUSIC
from pop2.intro import IntroPlayer
from pop2.paths import ASSET_DIR
from pop2.scene_music import game_position, matching_position


def song(duration, **markers):
    return {'kind': 0, 'duration': duration, 'markers': markers}


class SceneClockTests(unittest.TestCase):
    def test_exit_melodies_stay_aligned_across_the_shorter_speaker_versions(self):
        for cue, length, at, speaker_length, speaker_at in (
                (32, 6.944, 2.289, 3.347, 1.708),
                (124, 18.429, 9.925, 13.583, 9.847),
                (187, 13.655, 9.884, 9.333, 7.833)):
            with self.subTest(cue=cue):
                mac = song(length)
                speaker = dict(song(speaker_length), music_source=DOS_SPEAKER_MUSIC)
                self.assertAlmostEqual(game_position(cue, mac, speaker, at), speaker_at)
                self.assertAlmostEqual(game_position(cue, speaker, mac, speaker_at), at)
                self.assertIsNone(game_position(cue, mac, speaker, length - 0.1))

    def test_the_carpet_uses_its_scene_markers_even_before_the_flight(self):
        mac = song(52.571376)
        speaker = dict(song(46.983, a=7, b=31, c=33), music_source=DOS_SPEAKER_MUSIC)
        self.assertAlmostEqual(game_position(115, mac, speaker, 6.857136), 7)
        self.assertAlmostEqual(game_position(115, speaker, mac, 33), 36.571392)

    def test_tower_music_keeps_its_scene_marker_after_entering_the_roof(self):
        scene = song(30.05, a=2.88)
        mac = {'duration': 29.865}
        sb = dict(song(35.442, a=2.754), music_source='dos-sb')
        speaker = dict(song(30.012, a=1.653), music_source=DOS_SPEAKER_MUSIC)
        at = 8
        for old, new in ((mac, sb), (sb, speaker), (speaker, mac)):
            at = game_position(25009, old, new, at, scene=scene)
        self.assertAlmostEqual(at, 8)

    def test_marker_intervals_including_lead_in_and_tail(self):
        old = song(20, a=4, b=14)
        new = song(24, a=2, b=18)
        for before, after in ((0, 0), (2, 1), (4, 2), (9, 10), (14, 18), (17, 21)):
            self.assertAlmostEqual(matching_position(old, new, before), after)
            self.assertAlmostEqual(matching_position(new, old, after), before)
        self.assertAlmostEqual(matching_position(song(10), song(12), 5), 6)

    def test_declines_an_unreliable_match_or_a_song_about_to_end(self):
        old = song(20, a=4, b=14)
        for new in (song(20, a=3), song(20, b=1, a=4), song(20, a=5, b=5)):
            self.assertIsNone(matching_position(old, new, 8))
        self.assertIsNone(matching_position(old, old, 19.95))
        self.assertIsNone(matching_position(song(10), song(5), 3))

    def test_horse_handoff_uses_the_shortened_ending_and_tree_keeps_its_own_composition(self):
        self.assertEqual(matching_position(song(21.79), song(31.55), 17, cue=25006), 17)
        self.assertIsNone(matching_position(song(31.55), song(24.43), 18.9, cue=25006))
        self.assertIsNone(matching_position(song(16.14), song(14.12), 5, cue=26011))

    def player(self, wait, args):
        assets = SimpleNamespace(program={
            'audio': {'1': song(20, a=4, b=14), '2': song(10)},
            'operations': [{'op': 'sound', 'args': [1, 0]}, {'op': wait, 'args': args},
                           {'op': 'sound', 'args': [2, 0]}, {'op': 'wait_current', 'args': [0]}]})
        audio = Mock(music_source='mac')
        audio.scene_metadata.side_effect = lambda initial: (initial if audio.music_source == 'mac' else
                                                           {'1': song(24, a=2, b=18), '2': song(12)})
        player = IntroPlayer(assets, audio)
        player.advance(9)
        audio.music_source = 'dos-sb'
        return player

    def test_only_the_outstanding_music_deadline_moves(self):
        for op, args, expected in (('cue', [ord('b')], 17), ('wait_current', [0], 23),
                                   ('wait_sound', [1, 0], 23), ('wait', [1200], None)):
            with self.subTest(op=op):
                player = self.player(op, args)
                before = player.wait_until
                player.change_soundtrack()
                player.audio.switch_scene_song.assert_called_once_with(1, 10)
                self.assertEqual((player.time, player.position), (9, 2))
                self.assertEqual(player.wait_until, expected or before)
                player.advance(player.wait_until - player.time)
                self.assertEqual(player.playing[0][::2], (2, 12))

    def test_no_live_channel_keeps_old_cues_until_the_next_song(self):
        player = self.player('cue', [ord('b')])
        player.audio.switch_scene_song.return_value = False
        player.change_soundtrack()
        self.assertEqual(player.wait_until, 14)
        self.assertEqual(player.playing[0], (1, 0, 20))
        self.assertEqual(player.sound_metadata(1, 0)['markers']['b'], 14)
        player.advance(5)
        self.assertEqual(player.playing[0], (2, 14, 12))

    def test_title_wait_tracks_its_marker_but_never_extends_the_cloud_animation(self):
        player = self.player('cue', [ord('b')])
        player.transition = ('title', 8, 6, None, None)
        player.title_limit = 16
        player.change_soundtrack()
        self.assertEqual((player.wait_until, player.transition[:3]), (16, ('title', 8, 8)))
        player.audio.music_source = 'mac'
        player.change_soundtrack()
        self.assertEqual((player.wait_until, player.transition[:3]), (14, ('title', 8, 6)))

    def test_repeated_paused_selection_only_uses_the_last_choice_on_resume(self):
        player = self.player('cue', [ord('b')])
        player.change_soundtrack(paused=True)
        player.audio.music_source = 'mac'
        player.change_soundtrack(paused=True)
        player.change_soundtrack()
        player.audio.switch_scene_song.assert_not_called()
        self.assertEqual(player.wait_until, 14)
        self.assertFalse(player.pending_soundtrack)

    def test_a_line_started_on_speaker_resumes_once_even_without_music(self):
        assets = SimpleNamespace(program={
            'audio': {'scene-1-29001': {'kind': 1, 'duration': 4}},
            'operations': [{'op': 'sound', 'args': [29001, 1]}, {'op': 'wait', 'args': [600]}]})
        audio = Mock(music_source=DOS_SPEAKER_MUSIC)
        audio.scene_metadata.side_effect = dict
        player = IntroPlayer(assets, audio)
        audio.play_intro.reset_mock()
        player.advance(1.5)
        audio.music_source = 'dos-mt32'
        player.change_soundtrack(lag=0.125)
        audio.play_intro.assert_called_once_with(29001, 1, offset=1.625)
        audio.music_source = 'mac'
        player.change_soundtrack()
        audio.music_source = DOS_SPEAKER_MUSIC
        player.change_soundtrack()
        player.advance(2.5)
        audio.music_source = 'dos-sb'
        player.change_soundtrack()
        audio.play_intro.assert_called_once_with(29001, 1, offset=1.625)

    def test_speaker_round_trip_in_pause_restores_only_dialogue_on_resume(self):
        for cue in (27001, 26005, 28005, 30500, 9788):
            with self.subTest(cue=cue):
                player = self.player('cue', [ord('b')])
                player.playing[1] = (cue, 8, 3)
                audio = player.audio
                audio.play_intro.reset_mock()
                audio.music_source = DOS_SPEAKER_MUSIC
                player.change_soundtrack(paused=True)
                audio.music_source = 'mac'
                player.change_soundtrack(paused=True)
                audio.play_intro.assert_not_called()
                player.change_soundtrack()
                if cue in (27001, 26005, 28005):
                    audio.play_intro.assert_called_once_with(cue, 1, offset=1)
                else:
                    audio.play_intro.assert_not_called()


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file() and
                     (ASSET_DIR / 'audio/dos-sb/manifest.json').is_file(), 'Prepared DOS music required')
class LiveSoundtrackTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        with patch.dict('os.environ', {'SDL_AUDIODRIVER': 'dummy'}):
            self.scene.audio = AudioEngine()
        self.addCleanup(self.scene.audio.close)
        self.scene.start_intro()
        self.scene.intro.advance(4)
        self.scene.last_intro_at = time.perf_counter()
        self.scene.render()

    def cycle(self, backwards=False):
        event = SimpleNamespace(keysym='M', state=0x20005 if backwards else 0x20001)
        with patch('pop2.window_controls.remember') as remembered, patch.object(self.scene, 'play_menu_sound') as ui:
            self.scene.dev_key_press(event)
            self.scene.dev_key_press(event)
            self.scene.dev_key_release(event)
            remembered.assert_called_once()
            ui.assert_not_called()

    def check_narration(self, player, playback, pause=None):
        if not self.scene.audio.music_source_available(DOS_SPEAKER_MUSIC):
            self.skipTest('Prepared PC Speaker sounds required')
        while 1 not in player.playing and not player.done:
            player.advance(player.wait_until - player.time)
        player.advance(0.5)
        channel = playback.channels['effect']
        original = channel.get_sound().get_raw()
        voice = player.playing[1]
        self.assertEqual(voice[0], 27001)
        self.cycle(backwards=True)
        self.assertFalse(channel.get_busy())
        player.advance(0.5)
        if pause:
            pause(True)
        deadline = player.wait_until
        clock = self.scene.cutscene_replay.last_at if pause else self.scene.last_intro_at
        with patch('pop2.window_controls.time.perf_counter', return_value=clock + 0.125):
            self.cycle()
        if pause:
            self.assertFalse(channel.get_busy())
            pause(False)
        self.assertEqual(player.playing[1], voice)
        self.assertEqual(player.wait_until, deadline)
        self.assertTrue(channel.get_busy())
        rate, bits, channels = playback.mixer.get_init()
        frame = int(rate * (1 if pause else 1.125))
        self.assertTrue(channel.get_sound().get_raw() == original[frame * channels * (abs(bits) // 8):])

    def test_campaign_resumes_the_exact_remaining_speech_after_speaker(self):
        self.check_narration(self.scene.intro, self.scene.audio.playback)

    def test_exit_music_changes_on_the_key_press_without_another_game_tick(self):
        from pop2.level_transition import LevelExit

        scene = self.scene
        scene.intro = scene.attract_stage = None
        audio = scene.audio
        audio.reset()
        audio.add_song(32)
        audio.flush()
        scene.game.exit = LevelExit(32, audio.cues[32]['duration'])
        audio.music_clock = [None, 2.289]
        old = audio.playback.channels['music']
        self.cycle()
        self.assertIs(audio.playback.music_tail, old)
        self.assertAlmostEqual(audio.music_clock[1], 2.438)
        self.assertEqual(audio.music_end, audio.cues[32]['duration'])
        self.assertFalse(scene.game.exit.advance(0, audio))
        self.cycle(backwards=True)
        self.assertIs(audio.playback.channels['music'], old)
        self.assertIsNone(audio.music_end)
        self.assertEqual(audio.current_music, 32)
        self.assertFalse(scene.game.exit.advance(0, audio))

    def test_only_the_player_switches_a_game_song_carried_into_a_scene(self):
        from pop2.intro import game_song

        audio = self.scene.audio
        audio.reset()
        audio.add_song(115)
        audio.flush()
        assets = SimpleNamespace(program={'audio': {}, 'operations': []})
        player = IntroPlayer(assets, audio, (115, 3.0, game_song(115, audio=audio)))
        original = audio.playback.channels['music']
        audio.set_music_source('dos-sb')
        self.assertIs(audio.playback.channels['music'], original)
        player.change_soundtrack()
        self.assertIs(audio.playback.music_tail, original)
        audio.reset(keep_music=True)
        audio.set_music_source('mac')
        self.assertIs(audio.playback.channels['music'], original)
        self.assertAlmostEqual(audio.music_clock[1], 3.0, delta=0.25)

    def test_paused_viewer_restores_the_sentence_on_its_private_effect_channel(self):
        from pop2.cutscenes import OPENING_KEYS
        scene = self.scene
        scene.cutscene_collection.unlock(*OPENING_KEYS)
        scene.open_game_menu()
        scene.apply_game_action('cutscenes')
        scene.game_menu.cutscene_viewer.index = 0
        scene.start_cutscene_replay()
        self.addCleanup(scene.stop_cutscene_replay, False)
        replay = scene.cutscene_replay
        self.check_narration(replay.player, replay.audio, scene.pause_cutscene_replay)
        self.assertFalse(scene.audio.playback.channels['effect'].get_busy())

    def test_campaign_fades_at_the_same_frame_and_defers_while_paused(self):
        scene = self.scene
        playback = scene.audio.playback
        old = playback.channels['music']
        before = scene.screenshot_viewport.tobytes()
        with patch('pop2.window_controls.time.perf_counter', return_value=scene.last_intro_at):
            self.cycle()
        self.assertEqual(scene.audio.music_source, 'dos-sb')
        self.assertEqual(scene.intro.music_source, 'dos-sb')
        self.assertIs(playback.music_tail, old)
        self.assertTrue(playback.channels['music'].get_busy())
        new_song = playback.sounds[25010]
        offset = scene.intro.time - scene.intro.playing[0][1]
        self.assertAlmostEqual(playback.channels['music'].get_sound().get_length(),
                               new_song.get_length() - offset, places=2)
        self.assertEqual(scene.screenshot_viewport.tobytes(), before)
        self.assertNotEqual(scene.native_viewport.tobytes(), before)
        self.assertEqual(scene.cutscene_notice.tobytes(),
                         scene.ui_font.text('Music: Sound Blaster', scene.hud_text_color).tobytes())
        self.assertEqual(scene.intro.time, 4)
        scene.set_paused(True)
        held = playback.channels['music']
        self.cycle(backwards=True)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.audio.music_source, 'mac')
        self.assertIs(playback.channels['music'], held)
        scene.set_paused(False)
        self.assertIs(playback.music_tail, held)
        self.assertEqual(scene.intro.music_source, 'mac')

    def test_viewer_borrows_no_campaign_channels_even_on_resume(self):
        from pop2.cutscenes import OPENING_KEYS
        scene = self.scene
        scene.cutscene_collection.unlock(*OPENING_KEYS)
        scene.open_game_menu()
        scene.apply_game_action('cutscenes')
        scene.game_menu.cutscene_viewer.index = 0
        playback = scene.audio.playback
        count = playback.mixer.get_num_channels()
        original = playback.channels['music'].get_sound()
        scene.start_cutscene_replay()
        replay = scene.cutscene_replay
        self.addCleanup(scene.stop_cutscene_replay, False)
        replay.player.advance(4)
        scene.pause_cutscene_replay(True)
        old = replay.audio.channels['music']
        self.cycle()
        self.assertTrue(replay.paused)
        self.assertIs(replay.audio.channels['music'], old)
        self.assertEqual(replay.audio.music_source, 'dos-sb')
        scene.pause_cutscene_replay(False)
        self.assertIs(replay.audio.music_tail, old)
        self.assertEqual(replay.player.music_source, 'dos-sb')
        self.assertIs(playback.channels['music'].get_sound(), original)
        self.assertEqual(scene.audio.music_source, 'mac')
        self.assertEqual(scene.intro.time, 4)
        self.cycle(backwards=True)
        self.assertEqual(replay.player.music_source, 'mac')
        self.cycle()
        scene.stop_cutscene_replay()
        self.assertEqual(playback.mixer.get_num_channels(), count)
        self.assertIs(playback.channels['music'].get_sound(), original)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.audio.music_source, 'dos-sb')
        self.assertTrue(scene.intro.pending_soundtrack)

    def test_viewer_seeks_into_titles_using_the_selected_tempo_from_the_start(self):
        from pop2.cutscenes import CHAPTERS
        from pop2.cutscene_covers import chapter_player
        from pop2.cutscene_viewer import ReplayAudio
        scene = self.scene
        scene.set_paused(True)
        audio = ReplayAudio(scene.audio)
        self.addCleanup(audio.close)
        audio.set_music_source('dos-sb')
        chapter = next(c for c in CHAPTERS if c.key == 'opening_titles')
        player = chapter_player(chapter, scene.intro_assets, audio)
        self.assertEqual(player.music_source, 'dos-sb')
        self.assertEqual(player.playing[0][0], 25011)
        self.assertEqual(player.sound_metadata(25011, 0)['markers'], audio.song_metadata(25011)['markers'])
        self.assertTrue(audio.channels['music'].get_busy())
