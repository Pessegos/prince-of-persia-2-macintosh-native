"""A `portable` folder beside the game keeps the player's files with it (GitHub issue #21)."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from pop2 import paths
from pop2.paths import PROJECT_DIR, restored, stored, user_data_dir
from pop2.preferences import load_preferences, remember
from pop2.screenshots import ScreenshotSettings

# Runs as a packaged build whose executable is argv[1]. 'paths' only names the
# player's files; 'write' also remembers argv[3] (inside or outside the game
# folder) and the default screenshot folder; 'read' reads them back.
PACKAGED = '''
import json, sys
sys.frozen = True
sys.executable = sys.argv[1]
from pathlib import Path
from pop2 import career, game_menu, ghost_files, hall_of_fame, paths, preferences, save_game, screenshots
game = paths.PROJECT_DIR
if sys.argv[2] == 'write':
    assert paths.PORTABLE
    assert career.profile_path().parent == game / 'portable'
    stats = career.Career()
    stats.store.batch.add('campaign', 3, 'ticks', 65)
    stats.close()
    preferences.remember(mt32_roms=str(game / 'mt32-roms'), game_image=sys.argv[3])
    screenshots.ScreenshotSettings().save()
named = dict(portable=paths.PORTABLE, menu=game_menu.GameMenu().portable, preferences=str(preferences.PREFERENCES_PATH),
             career=str(career.profile_path()),
             saves=str(save_game.SAVE_DIRECTORY), hall=str(hall_of_fame.HALL_PATH),
             replays=str(ghost_files.directory()), screenshot_settings=str(screenshots.SETTINGS_PATH))
if sys.argv[2] != 'paths':
    chosen = preferences.load_preferences()
    named.update(mt32_roms=chosen.mt32_roms, game_image=chosen.game_image,
                 screenshots=str(screenshots.ScreenshotSettings.load().folder))
print(json.dumps(named))
'''


def packaged(executable, *args):
    # Without the test suite's POP2_USER_DATA, as a player starts the game.
    environment = {name: value for name, value in os.environ.items() if name != 'POP2_USER_DATA'}
    result = subprocess.run([sys.executable, '-c', PACKAGED, str(executable), *args], cwd=PROJECT_DIR,
                            env=environment, capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


class PortableFolderTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        # Resolved like the executable's folder (an 8.3 TEMP alias becomes the long name).
        self.root = Path(directory.name).resolve()

    def test_root_discovery_isolates_the_game_before_loading_paths(self):
        # Discovery imports package directories even when the file pattern
        # matches nothing. Simulate a clean home and never open a game window.
        env = dict(os.environ, HOME=str(self.root), USERPROFILE=str(self.root))
        env.pop('POP2_USER_DATA', None)
        code = """
import os, sys, unittest
from pathlib import Path
if sys.argv[1] == 'early':
    import pop2.paths
loader = unittest.TestLoader()
loader.discover('.', pattern='test_no_such_file.py')
from pop2 import paths, preferences
profile = Path(os.environ['POP2_USER_DATA'])
print(paths.USER_DATA_DIR == profile, preferences.PREFERENCES_PATH == profile / 'preferences.json',
      any('before test isolation' in error for error in loader.errors))
"""
        for mode, expected in (('normal', 'True True False'), ('early', 'False False True')):
            with self.subTest(mode=mode):
                result = subprocess.run([sys.executable, '-B', '-c', code, mode], cwd=PROJECT_DIR, env=env,
                                        text=True, capture_output=True, check=True, timeout=30)
                self.assertEqual(result.stdout.strip(), expected)

    def game(self, name, portable=True):
        folder = self.root / name
        folder.mkdir(parents=True)
        if portable:
            (folder / 'portable').mkdir()
        (folder / 'PoP2Mac.exe').touch()
        return folder

    def test_the_player_folder_comes_from_the_environment_then_a_portable_folder(self):
        game = self.game('game', portable=False)
        self.assertIsNone(user_data_dir(game, {}))
        (game / 'portable').touch()                  # a file of that name is not the folder
        self.assertIsNone(user_data_dir(game, {}))
        (game / 'portable').unlink()
        (game / 'portable').mkdir()
        self.assertEqual(user_data_dir(game, {}), game / 'portable')
        self.assertEqual(user_data_dir(game, {'POP2_USER_DATA': 'tests'}), Path('tests'))
        self.assertEqual(user_data_dir(game, {'POP2_USER_DATA': ''}), game / 'portable')

    def test_a_packaged_game_keeps_every_player_file_in_its_portable_folder(self):
        game = self.game('PoP2 game')
        portable = game / 'portable'
        named = packaged(game / 'PoP2Mac.exe', 'paths')
        # Laid out like Saved Games, saves beside the settings, so either copies into the other.
        self.assertEqual(named, dict(
            portable=True, menu=True, preferences=str(portable / 'preferences.json'), saves=str(portable),
            career=str(portable / 'career.sqlite3'),
            hall=str(portable / 'hall_of_fame.json'), replays=str(portable / 'replays'),
            screenshot_settings=str(portable / 'screenshot-settings.json')))

    def test_without_a_portable_folder_the_files_stay_where_they_were(self):
        game = self.game('PoP2 game', portable=False)
        saved_games = Path.home() / 'Saved Games' / 'PoP2 Macintosh Native'
        named = packaged(game / 'PoP2Mac.exe', 'paths')
        self.assertEqual(named, dict(
            portable=False, menu=False, preferences=str(saved_games / 'preferences.json'), saves=str(saved_games),
            career=str(saved_games / 'career.sqlite3'),
            hall=str(saved_games / 'hall_of_fame.json'), replays=str(saved_games / 'replays'),
            screenshot_settings=str(game / 'rendered' / 'screenshot-settings.json')))

    def test_only_a_directory_outside_the_mac_bundle_opts_in_and_recomp_has_priority(self):
        executable = self.root / 'PoP2Mac.app/Contents/MacOS/PoP2Mac'
        (executable.parent / 'portable').mkdir(parents=True)
        ordinary = Path.home() / 'Library/Application Support/PoP2Mac'
        marker = self.root / 'portable'
        with patch.object(sys, 'platform', 'darwin'):
            marker.touch()
            self.assertEqual(paths.frozen_project_dir(executable, {}), ordinary)
            marker.unlink()
            marker.mkdir()
            self.assertEqual(paths.frozen_project_dir(executable, {}), self.root)
            data = self.root / 'recompdata'
            managed = {'RECOMPLAUNCHER': '1', 'RECOMPLAUNCHER_DATA': str(data)}
            self.assertEqual(paths.frozen_project_dir(executable, managed), data)
            self.assertEqual(paths.frozen_project_dir(executable, {'RECOMPLAUNCHER_DATA': str(data)}), self.root)

    @unittest.skipUnless(sys.platform == 'darwin', 'Mac app launch paths')
    def test_both_mac_apps_share_a_movable_profile_without_writing_inside_either_bundle(self):
        folder = self.root / 'Persia'
        game = Path('PoP2Mac.app/Contents/MacOS/PoP2Mac')
        menu = Path('PoP2 Launcher.app/Contents/MacOS/PoP2 Launcher')
        for app in (game, menu):
            (folder / app).parent.mkdir(parents=True)
            (folder / app).touch()
        (folder / 'portable').mkdir()
        image = 'Images/pop2.hfs'
        written = packaged(folder / menu, 'write', str(folder / image))
        self.assertEqual(Path(written['preferences']), folder / 'portable/preferences.json')
        moved = self.root / 'Moved game'
        folder.rename(moved)
        read = packaged(moved / game, 'read')
        self.assertTrue(read['portable'] and read['menu'])
        self.assertEqual(Path(read['screenshots']), moved / 'portable/screenshots')
        self.assertEqual(Path(read['game_image']), moved / image)
        self.assertEqual(Path(read['mt32_roms']), moved / 'mt32-roms')
        self.assertEqual(Path(read['saves']), moved / 'portable')
        self.assertEqual(Path(read['replays']), moved / 'portable/replays')
        for app in (game, menu):
            self.assertEqual(list((moved / app).parent.iterdir()), [moved / app])

    def test_chosen_folders_inside_the_game_still_work_after_it_moves_to_another_drive(self):
        game = self.game('D drive/PoP2')
        outside = self.root / 'images' / 'pop2.hfs'
        written = packaged(game / 'PoP2Mac.exe', 'write', str(outside))
        self.assertEqual(written['mt32_roms'], str(game / 'mt32-roms'))
        self.assertEqual(written['screenshots'], str(game / 'portable' / 'screenshots'))
        kept = json.loads((game / 'portable' / 'preferences.json').read_text(encoding='utf-8'))
        self.assertEqual((kept['mt32_roms'], kept['game_image']), ('mt32-roms', str(outside)))
        shots = json.loads((game / 'portable' / 'screenshot-settings.json').read_text(encoding='utf-8'))
        self.assertEqual(shots['folder'], 'portable/screenshots')

        moved = self.root / 'E drive' / 'Games' / 'PoP2'
        moved.parent.mkdir(parents=True)
        shutil.move(str(game), str(moved))
        read = packaged(moved / 'PoP2Mac.exe', 'read')
        from tests.test_career import totals

        self.assertEqual(Path(read['career']), moved / 'portable' / 'career.sqlite3')
        self.assertEqual(totals(Path(read['career'])), {('campaign', 3, 'ticks'): 65})
        self.assertEqual(read['mt32_roms'], str(moved / 'mt32-roms'))
        self.assertEqual(read['screenshots'], str(moved / 'portable' / 'screenshots'))
        # Outside the game folder a path cannot move with it, so it stays as it was.
        self.assertEqual(read['game_image'], str(outside))


class StoredPathTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.game = Path(directory.name).resolve() / 'game'
        (self.game / 'portable').mkdir(parents=True)

    def portable(self, game=None):
        return patch.multiple(paths, PORTABLE=True, PROJECT_DIR=game or self.game)

    def test_only_a_portable_game_stores_paths_relative_to_its_folder(self):
        inside, outside = self.game / 'roms' / 'mt32', self.game.parent / 'roms'
        self.assertEqual(stored(inside), str(inside))
        self.assertEqual(restored('roms/mt32'), Path('roms/mt32'))
        with self.portable():
            self.assertEqual(stored(inside), 'roms/mt32')
            self.assertEqual(stored(self.game / 'x' / '..' / 'roms'), 'roms')
            self.assertEqual(stored(outside), str(outside))
            self.assertEqual(stored(''), '')
            self.assertEqual(restored('roms/mt32'), self.game / 'roms' / 'mt32')
            self.assertEqual(restored(str(outside)), outside)

    def test_remembered_files_follow_the_portable_game_folder(self):
        moved = self.game.parent / 'moved'
        with patch('pop2.preferences.PREFERENCES_PATH', self.game / 'portable' / 'preferences.json'):
            with self.portable():
                remember(mt32_roms=str(self.game / 'mt32-roms'), potion_colors='dos')
                remember(fullscreen=True)               # rewrites every choice
                kept = json.loads((self.game / 'portable' / 'preferences.json').read_text(encoding='utf-8'))
                self.assertEqual((kept['mt32_roms'], kept['game_image']), ('mt32-roms', ''))
                self.assertEqual(load_preferences().mt32_roms, str(self.game / 'mt32-roms'))
            with self.portable(moved):
                chosen = load_preferences()
            self.assertEqual((chosen.mt32_roms, chosen.potion_colors, chosen.fullscreen),
                             (str(moved / 'mt32-roms'), 'dos', True))

    def test_screenshot_folder_is_relative_only_in_a_portable_game(self):
        path = self.game / 'portable' / 'screenshot-settings.json'
        path.write_text(json.dumps({'folder': 'portable/shots', 'scale': 2}), encoding='utf-8')
        self.assertEqual(ScreenshotSettings.load(path).folder, ScreenshotSettings().folder)
        with self.portable():
            self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings(self.game / 'portable/shots', 2))
            ScreenshotSettings(self.game / 'elsewhere', 3).save(path)
            self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['folder'], 'elsewhere')


if __name__ == '__main__':
    unittest.main()
