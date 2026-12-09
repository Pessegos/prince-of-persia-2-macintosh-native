"""The Options page's volumes: master, music and the game's sounds."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from pop2.audio import VOLUME_LEVELS, AudioEngine, level_gain
from pop2.game_menu import GameMenu
from pop2 import preferences
from pop2.paths import ASSET_DIR


def engine():
    playback = Mock()
    playback.busy.return_value = False
    return AudioEngine(playback=playback), playback


def row(menu, kind):
    return next(index for index, item in enumerate(menu.items) if item.volume == kind)


class GainTests(unittest.TestCase):
    def test_levels_to_gain(self):
        self.assertEqual(level_gain(VOLUME_LEVELS), 1.0)
        self.assertEqual(level_gain(5), 0.25)
        self.assertEqual(level_gain(0), 0.0)
        self.assertEqual((level_gain(-3), level_gain(40)), (0.0, 1.0))


@unittest.skipUnless((ASSET_DIR / 'audio' / 'manifest.json').is_file(), 'The game files are not imported')
class EngineTests(unittest.TestCase):
    def test_each_bus_plays_at_the_master_volume_times_its_own(self):
        audio, playback = engine()
        playback.reset_mock()
        self.assertEqual(audio.set_volume_level('master', 5), 5)
        volumes = {args[0]: args[1] for args, _ in playback.set_volume.call_args_list}
        self.assertEqual(volumes, dict.fromkeys((*audio.effect_buses, 'music'), 0.25))
        playback.set_ui_volume.assert_called_with(0.25)
        audio.set_volume_level('music', 0)
        audio.set_volume_level('sound', 7)
        self.assertEqual(audio.bus_volume('music'), 0.0)
        self.assertAlmostEqual(audio.bus_volume('effect'), 0.25 * 0.49)
        self.assertAlmostEqual(audio.bus_volume('mechanism'), 0.25 * 0.49)
        self.assertEqual(audio.set_volume_level('sound', 99), VOLUME_LEVELS)

    def test_sound_turned_back_on_returns_to_the_chosen_volumes(self):
        # It used to come back at full volume whatever the levels.
        audio, playback = engine()
        audio.set_volume_level('music', 5)
        audio.set_sound_enabled(False)
        self.assertEqual(audio.bus_volume('music'), 0.0)
        playback.reset_mock()
        audio.set_sound_enabled(True)
        self.assertIn(call('music', 0.25), playback.set_volume.call_args_list)
        self.assertIn(call('effect', 1.0), playback.set_volume.call_args_list)


class MenuTests(unittest.TestCase):
    def test_left_and_right_set_a_volume(self):
        menu = GameMenu(page='options')
        for kind in ('master', 'music', 'sound'):
            menu.focus = row(menu, kind)
            self.assertEqual(menu.key('Right'), 'changed')        # already the loudest
            self.assertEqual(menu.key('Left'), 'volume')
            self.assertEqual(getattr(menu, f'{kind}_volume'), VOLUME_LEVELS - 1)
        menu.sound_volume = 0
        menu.focus = row(menu, 'sound')
        self.assertEqual(menu.key('Left'), 'changed')
        # Left and Right do nothing on the other rows.
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'menu_sounds')
        self.assertEqual(menu.key('Left'), 'changed')

    def test_choosing_a_volume_row(self):
        menu = GameMenu(page='options')
        menu.focus = row(menu, 'master')
        self.assertEqual(menu.key('Return'), 'sound')               # every sound on or off, as Alt+T
        menu.focus = row(menu, 'sound')
        self.assertEqual(menu.key('Return'), 'changed')

    def test_a_click_on_the_bar_sets_the_level(self):
        menu = GameMenu(page='options')
        index = row(menu, 'music')
        left, top, right, bottom = menu.volume_rect(index, 3)
        self.assertEqual(menu.click(left + 2, top + 4), 'volume')
        self.assertEqual(menu.music_volume, 4)
        self.assertEqual(menu.focus, index)
        first = menu.volume_rect(index, 0)
        self.assertEqual(menu.click(first[0], first[1]), 'volume')
        self.assertEqual(menu.music_volume, 1)
        self.assertEqual(menu.click(first[0], first[1]), 'volume')   # the only lit step: off
        self.assertEqual(menu.music_volume, 0)
        # Beside the bar, the row is chosen as Return chooses it.
        rect = menu.row_rect(index)
        self.assertEqual(menu.click(rect[0] + 8, rect[1] + 8), 'music_source')

    def test_the_bars_and_the_panel_fit(self):
        menu = GameMenu(page='options')
        for kind in ('master', 'music', 'sound'):
            index = row(menu, kind)
            rect = menu.row_rect(index)
            first, last = menu.volume_rect(index, 0), menu.volume_rect(index, VOLUME_LEVELS - 1)
            self.assertGreater(first[1], rect[1])
            self.assertLess(last[3], rect[3])
            # Clear of the longest value, "Sound Blaster" (123 pixels in the game's font).
            self.assertLessEqual(last[2] + 1 + 12, rect[2] - 10 - 123)
        self.assertLess(menu.OPTIONS_PANEL[3], 365)


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'preferences.json'
        patcher = patch.object(preferences, 'PREFERENCES_PATH', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_volumes_are_kept(self):
        self.assertEqual((preferences.load_preferences().master_volume,
                          preferences.load_preferences().music_volume), (10, 10))
        preferences.remember(master_volume=6, music_volume=3, sound_volume=0)
        found = preferences.load_preferences()
        self.assertEqual((found.master_volume, found.music_volume, found.sound_volume), (6, 3, 0))

    def test_a_later_version_s_choices_stay_in_the_file(self):
        # They used to be dropped whenever this version kept a change.
        self.path.write_text(json.dumps({'menu_sounds': False, 'from_a_later_version': [1, 2]}))
        preferences.remember(music_volume=4)
        saved = json.loads(self.path.read_text())
        self.assertEqual((saved['from_a_later_version'], saved['menu_sounds'], saved['music_volume']),
                         ([1, 2], False, 4))


@unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'The game files are not imported')
class SceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch.object(preferences, 'PREFERENCES_PATH', Path(directory.name) / 'preferences.json')
        patcher.start()
        self.addCleanup(patcher.stop)

    def press(self, key, state=0):
        event = SimpleNamespace(keysym=key, state=state)
        self.scene.dev_key_press(event)
        self.scene.dev_key_release(event)

    def test_a_volume_set_on_the_options_page_is_heard_and_kept(self):
        scene = self.scene
        scene.audio, playback = engine()
        self.press('p', 0x20000)
        menu = scene.game_menu
        self.assertEqual(menu.page, 'options')
        menu.focus = row(menu, 'music')
        self.press('Left')
        self.press('Left')
        self.assertEqual(scene.audio.volume_levels['music'], 8)
        self.assertEqual(preferences.load_preferences().music_volume, 8)
        playback.set_volume.assert_called_with('music', level_gain(8))
        # The page shows the engine's levels when it opens again.
        self.press('Escape')
        self.press('p', 0x20000)
        self.assertEqual(scene.game_menu.music_volume, 8)
