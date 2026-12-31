"""Menu choices kept from one session to the next."""

from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from pop2.paths import ASSET_DIR
from pop2.preferences import Preferences, load_preferences, remember
from pop2.window_controls import centered_window_geometry


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'nested' / 'preferences.json'
        patcher = patch('pop2.preferences.PREFERENCES_PATH', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def write(self, text):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(text, encoding='utf-8')

    def test_first_windowed_position_is_centered(self):
        root = Mock()
        root.winfo_screenwidth.return_value = 1920
        root.winfo_screenheight.return_value = 1080
        self.assertEqual(centered_window_geometry(root, 1020, 768), '1020x768+450+156')

    @unittest.skipUnless((ASSET_DIR / 'caverns_level4.json').is_file(), 'Imported resources required')
    def test_windowed_startup_places_the_window_at_the_center(self):
        from tkinter import Tk
        from tests.test_terrain import RooftopSceneTests

        remember(fullscreen=False)
        with patch.object(Tk, 'geometry', autospec=True) as geometry:
            RooftopSceneTests.setUp(self)
        expected = centered_window_geometry(self.scene.root, 1020, 768)
        geometry.assert_any_call(self.scene.root, expected)
        self.assertFalse(self.scene.fullscreen)

    def test_the_first_session_has_the_defaults(self):
        self.assertEqual(load_preferences(), Preferences())
        self.assertFalse(load_preferences().cave_ambience)
        self.assertEqual(load_preferences().discord_presence, 'detailed')

    def test_discord_defaults_to_detailed_only_when_no_mode_was_saved(self):
        self.write('{"potion_colors": "dos"}')
        self.assertEqual(load_preferences().discord_presence, 'detailed')
        for mode in ('off', 'basic', 'detailed'):
            with self.subTest(mode=mode):
                remember(discord_presence=mode)
                remember(fullscreen=True)
                self.assertEqual(load_preferences().discord_presence, mode)
                self.assertEqual(load_preferences().potion_colors, 'dos')

    def test_unrecognized_discord_choices_do_not_enable_sharing(self):
        for value in ('"unknown"', 'null', 'true', '1', '[]', '{}'):
            self.write('{"discord_presence": ' + value + ', "fullscreen": true}')
            self.assertEqual(load_preferences(), Preferences(fullscreen=True, discord_presence='off'), value)

    def test_replay_cutscenes_default_on_and_ignore_damaged_values(self):
        for data in ('{}', '{"replay_cutscenes": 0}', '{"replay_cutscenes": "off"}'):
            self.write(data)
            self.assertTrue(load_preferences().replay_cutscenes)
        remember(replay_cutscenes=False)
        remember(replay_markers='always')
        self.assertEqual(load_preferences(), Preferences(replay_cutscenes=False, replay_markers='always'))

    def test_launcher_music_starts_at_midpoint_and_respects_the_slider(self):
        self.assertEqual(load_preferences().launcher_music_percent, 50)
        self.assertEqual(load_preferences().launcher_music_resume_percent, 50)
        for text in ('{"launcher_theme":"day"}', '{"launcher_music_percent":true}',
                     '{"launcher_music_percent":101}', '{"launcher_music_percent":-1}'):
            self.write(text)
            self.assertEqual(load_preferences().launcher_music_percent, 50, text)
        for volume in (0, 15, 50, 100):
            remember(launcher_music_percent=volume)
            remember(launcher_theme='night')
            self.assertEqual(load_preferences().launcher_music_percent, volume)

    def test_old_launcher_volume_and_resume_migrate_only_once(self):
        for old, new in ((0, 0), (1, 1), (36, 18), (75, 38), (100, 50)):
            self.write('{"launcher_music_percent":%d,"launcher_music_resume_percent":100}' % old)
            for _ in range(2):
                settings = load_preferences()
                self.assertEqual(settings.launcher_music_percent, new)
                self.assertEqual(settings.launcher_music_resume_percent, 50)
                remember(launcher_theme='night')
        self.write('{"launcher_music_percent":0,"launcher_music_resume_percent":60}')
        remember(launcher_theme='day')
        self.assertEqual(load_preferences().launcher_music_percent, 0)
        self.assertEqual(load_preferences().launcher_music_resume_percent, 30)
        remember(launcher_music_percent=100, launcher_music_resume_percent=100)
        self.assertEqual(load_preferences().launcher_music_percent, 100)
        self.assertEqual(load_preferences().launcher_music_resume_percent, 100)

    def test_legacy_launcher_preset_only_applies_before_a_slider_choice(self):
        for preset, level in enumerate((0, 18, 30, 50)):
            self.write('{"launcher_music":%d}' % preset)
            self.assertEqual(load_preferences().launcher_music_percent, level)
        self.write('{"launcher_music":1, "launcher_music_percent":-1}')
        self.assertEqual(load_preferences().launcher_music_percent, 18)
        remember(launcher_music_percent=0)
        self.assertEqual(load_preferences().launcher_music_percent, 0)

    def test_music_mute_always_has_a_valid_level_to_restore(self):
        for value in ('0', '-1', '101', 'false', '"20"', 'null'):
            self.write('{"launcher_music_percent":0, "launcher_music_resume_percent":%s}' % value)
            settings = load_preferences()
            self.assertEqual(settings.launcher_music_percent, 0)
            self.assertEqual(settings.launcher_music_resume_percent, 50)

    def test_bad_launcher_icon_position_leaves_other_icon_intact(self):
        for value in ('true', '[]', '{}', '[1]', '[false,2]', '["3",4]', '[1,2,3]'):
            self.write('{"launcher_icon_positions":{"files":[74,120],"launcher":%s}}' % value)
            self.assertEqual(load_preferences().launcher_icon_positions, {"files": [74, 120]})

    def test_a_choice_is_there_in_the_next_session(self):
        remember(cave_ambience=True, copy_protection=False, fullscreen=True)
        self.assertEqual(load_preferences(), Preferences(cave_ambience=True,
                                                        copy_protection=False, fullscreen=True))
        remember(cave_ambience=False, fullscreen=False)
        self.assertEqual(load_preferences(), Preferences(copy_protection=False))

    def test_no_partial_file_is_left_behind(self):
        remember(cave_ambience=True)
        self.assertEqual([path.name for path in self.path.parent.iterdir()], ['preferences.json'])

    def test_an_unreadable_file_keeps_sharing_off_and_other_defaults(self):
        for text in ('{"cave_ambience": tr', '[true]', ''):
            self.write(text)
            self.assertEqual(load_preferences(), Preferences(discord_presence='off'), text)
        with patch.object(Path, 'read_text', side_effect=PermissionError()):
            self.assertEqual(load_preferences(), Preferences(discord_presence='off'))

    def test_a_damaged_choice_means_its_default(self):
        for text in ('{"cave_ambience": "yes"}', '{"cave_ambience": 1}'):
            self.write(text)
            self.assertEqual(load_preferences(), Preferences(), text)

    def test_an_unknown_choice_from_another_version_is_ignored(self):
        self.write('{"cave_ambience": true, "from_the_future": 3}')
        self.assertEqual(load_preferences(), Preferences(cave_ambience=True))

    def test_old_preferences_keep_new_settings_at_their_defaults(self):
        self.write('{"cave_ambience": true, "copy_protection": "off", "fullscreen": 1}')
        self.assertEqual(load_preferences(), Preferences(cave_ambience=True))

    def test_a_disk_that_refuses_does_not_stop_the_game(self):
        with patch.object(Path, 'write_text', side_effect=OSError('read only')):
            remember(cave_ambience=True)
        self.assertFalse(load_preferences().cave_ambience)

    @unittest.skipUnless((ASSET_DIR / 'caverns_level4.json').is_file(), 'Imported resources required')
    def test_the_game_starts_with_the_choice_left_in_it(self):
        from tests.test_terrain import RooftopSceneTests

        for choice in (True, False):
            remember(cave_ambience=choice, copy_protection=not choice, fullscreen=choice,
                     map_room_numbers=choice)
            RooftopSceneTests.setUp(self)
            self.assertIs(self.scene.cave_ambience_enabled, choice)
            self.assertIs(self.scene.map_room_numbers, choice)
            self.assertIs(self.scene.copy_protection_enabled, not choice)
            self.assertIs(self.scene.fullscreen, choice)
            if choice:
                expected = centered_window_geometry(self.scene.root, 1020, 768)
                self.assertEqual(self.scene.windowed_geometry, expected)
                self.assertEqual(self.scene.windowed_state, 'normal')
                with patch.object(self.scene.root, 'geometry') as geometry:
                    self.scene.toggle_fullscreen()
                geometry.assert_called_once_with(expected)
                moved = '1020x768+700+120'
                with patch.object(self.scene.root, 'geometry', return_value=moved) as geometry, \
                        patch.object(self.scene.root, 'state', return_value='normal'), \
                        patch.object(self.scene.root, 'attributes'):
                    self.scene.toggle_fullscreen()
                    self.assertEqual(self.scene.windowed_geometry, moved)
                    self.scene.toggle_fullscreen()
                self.assertEqual(geometry.call_args_list[-1].args, (moved,))
            self.doCleanups()
            self.setUp()


if __name__ == '__main__':
    unittest.main()
