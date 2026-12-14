"""Quick volume and the detailed sound settings, from input to mixer and preferences."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

from pop2.audio import VOLUME_LEVELS, AudioEngine, MixerPlayback, level_gain
from pop2.game_menu import GameMenu
from pop2.game_ui import MacintoshFont
from pop2 import preferences
from pop2.paths import ASSET_DIR


def engine():
    playback = Mock()
    playback.busy.return_value = False
    return AudioEngine(playback=playback), playback


def row(menu, kind):
    return next(index for index, item in enumerate(menu.items) if item.volume == kind)


class GainTests(unittest.TestCase):
    def test_percentages_to_gain(self):
        self.assertEqual(VOLUME_LEVELS, 100)
        self.assertEqual(level_gain(100), 1.0)
        self.assertEqual(level_gain(50), 0.25)
        self.assertEqual(level_gain(0), 0.0)
        self.assertAlmostEqual(level_gain(37), 0.1369)
        self.assertEqual((level_gain(-3), level_gain(400)), (0.0, 1.0))

    def test_preview_uses_its_own_sdl_channel_while_the_game_is_paused(self):
        with TemporaryDirectory() as directory, patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            mixer = MixerPlayback(directory, {})
            try:
                for cue in (10, 24):
                    mixer.sounds[cue] = mixer.mixer.Sound(buffer=bytes(48000 * 4))
                mixer.play('music', 24)
                mixer.pause(True)
                mixer.play_volume_sample('music', 0.5)
                channel = mixer.volume_sample_channel
                self.assertIs(channel.get_sound(), mixer.sounds[24])
                self.assertEqual(channel.get_volume(), 0.5)
                mixer.play_volume_sample('sound', 0.25)
                self.assertIs(channel.get_sound(), mixer.sounds[10])
                self.assertEqual(channel.get_volume(), 0.25)
                with patch.object(mixer, 'volume_sample_channel', wraps=channel) as preview:
                    mixer.play_volume_sample('sound', 0.125)
                    preview.play.assert_not_called()
                    self.assertEqual(channel.get_volume(), 0.125)
                mixer.play_volume_sample('master', 0.0)
                self.assertFalse(channel.get_busy())
                self.assertIs(mixer.channels['music'].get_sound(), mixer.sounds[24])
            finally:
                mixer.close()


@unittest.skipUnless((ASSET_DIR / 'audio' / 'manifest.json').is_file(), 'The game files are not imported')
class EngineTests(unittest.TestCase):
    def test_each_bus_plays_at_the_master_volume_times_its_own(self):
        audio, playback = engine()
        playback.reset_mock()
        self.assertEqual(audio.set_volume_level('master', 50), 50)
        volumes = {args[0]: args[1] for args, _ in playback.set_volume.call_args_list}
        self.assertEqual(volumes, dict.fromkeys((*audio.effect_buses, 'music'), 0.25))
        playback.set_ui_volume.assert_called_with(0.25)
        audio.set_volume_level('music', 0)
        audio.set_volume_level('sound', 70)
        self.assertEqual(audio.bus_volume('music'), 0.0)
        self.assertAlmostEqual(audio.bus_volume('effect'), 0.25 * 0.49)
        self.assertAlmostEqual(audio.bus_volume('mechanism'), 0.25 * 0.49)
        self.assertEqual(audio.set_volume_level('sound', 990), VOLUME_LEVELS)

    def test_sound_turned_back_on_returns_to_the_chosen_volumes(self):
        # It used to come back at full volume whatever the levels.
        audio, playback = engine()
        audio.set_volume_level('music', 50)
        audio.set_sound_enabled(False)
        self.assertEqual(audio.bus_volume('music'), 0.0)
        playback.reset_mock()
        audio.set_sound_enabled(True)
        self.assertIn(call('music', 0.25), playback.set_volume.call_args_list)
        self.assertIn(call('effect', 1.0), playback.set_volume.call_args_list)


class MenuTests(unittest.TestCase):
    def test_left_and_right_go_by_five_percent_and_shift_by_one(self):
        menu = GameMenu(page='sound')
        for kind in ('master', 'music', 'sound'):
            menu.focus = row(menu, kind)
            self.assertEqual(menu.key('Right'), 'changed')        # already the loudest
            self.assertEqual(menu.key('Left'), 'volume')
            self.assertEqual(getattr(menu, f'{kind}_volume'), 95)
        menu.focus = row(menu, 'music')
        self.assertEqual(menu.key('Left', backwards=True), 'volume')     # Shift: one percent
        self.assertEqual(menu.music_volume, 94)
        menu.key('Left')
        self.assertEqual(menu.music_volume, 90)                          # to the next multiple of five
        menu.key('Right', backwards=True)
        menu.key('Right')
        self.assertEqual(menu.music_volume, 95)
        menu.music_volume = 3
        menu.key('Left')
        self.assertEqual(menu.music_volume, 0)
        self.assertEqual(menu.key('Left'), 'changed')
        # Left and Right do nothing on the switches.
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'sound')
        self.assertEqual(menu.key('Left'), 'changed')
        self.assertEqual(menu.master_volume, 95)

    def test_choosing_a_volume_row_does_nothing_else(self):
        menu = GameMenu(page='sound')
        for kind in ('master', 'music', 'sound'):
            menu.focus = row(menu, kind)
            self.assertEqual(menu.key('Return'), 'changed')
            self.assertEqual(menu.page, 'sound')

    def test_every_percent_has_its_place_on_the_slider(self):
        menu = GameMenu(page='sound')
        places = [menu.volume_x(level) for level in range(VOLUME_LEVELS + 1)]
        self.assertEqual((places[0], places[-1]), (menu.VALUE_LEFT + menu.KNOB_HALF,
                                                   menu.VALUE_LEFT + menu.KNOB_HALF + menu.TRACK_LENGTH))
        self.assertTrue(all(0 < b - a <= 2 for a, b in zip(places, places[1:])))
        self.assertEqual([menu.volume_level_at(x) for x in places], list(range(VOLUME_LEVELS + 1)))

    def test_a_click_on_the_slider_moves_its_knob_there(self):
        menu = GameMenu(page='sound')
        index = row(menu, 'music')
        left, top, right, bottom = menu.volume_track(index)
        self.assertEqual(menu.click(menu.volume_x(37), top), 'volume')
        self.assertEqual(menu.music_volume, 37)
        self.assertEqual(menu.focus, index)
        # Each end, from just beyond it: silence and the loudest.
        self.assertEqual(menu.click(menu.VALUE_LEFT, bottom), 'volume')
        self.assertEqual(menu.music_volume, 0)
        self.assertEqual(menu.click(right + menu.KNOB_HALF + 2, bottom), 'volume')
        self.assertEqual(menu.music_volume, VOLUME_LEVELS)
        # Beside the slider the row is only chosen, and nothing is held.
        menu.volume_drag = None
        rect = menu.row_rect(index)
        menu.focus = 0
        for x in (rect[0] + 8, menu.VALUE_RIGHT - 4):
            self.assertEqual(menu.click(x, rect[1] + 8), 'changed')
            self.assertEqual((menu.focus, menu.music_volume, menu.volume_drag), (index, VOLUME_LEVELS, None))

    def test_a_held_knob_follows_the_pointer(self):
        menu = GameMenu(page='sound')
        index = row(menu, 'sound')
        middle = menu.volume_track(index)[1] + 3
        self.assertEqual(menu.click(menu.volume_x(60), middle), 'volume')
        self.assertEqual((menu.sound_volume, menu.volume_drag), (60, 'sound'))
        self.assertEqual(menu.drag_volume(menu.volume_x(21)), 'volume')
        self.assertEqual(menu.sound_volume, 21)
        self.assertEqual(menu.drag_volume(menu.volume_x(21)), 'changed')     # the same place
        self.assertEqual(menu.drag_volume(0), 'volume')                      # far left of it
        self.assertEqual(menu.sound_volume, 0)
        self.assertEqual(menu.drag_volume(511), 'volume')                    # far past it
        self.assertEqual(menu.sound_volume, VOLUME_LEVELS)
        # Only that slider: the others keep their levels; going back lets it go.
        self.assertEqual((menu.master_volume, menu.music_volume), (VOLUME_LEVELS, VOLUME_LEVELS))
        menu.back()
        self.assertIsNone(menu.volume_drag)
        self.assertEqual(menu.drag_volume(300), 'changed')

    def test_the_sliders_and_the_panel_fit(self):
        menu = GameMenu(page='sound')
        for kind in ('master', 'music', 'sound'):
            index = row(menu, kind)
            rect = menu.row_rect(index)
            left, top, right, bottom = menu.volume_track(index)
            # The jewel (2 * KNOB_HALF + 1 tall) inside its row, at either end.
            middle = top + 3
            self.assertGreater(middle - menu.KNOB_HALF, rect[1])
            self.assertLess(middle + menu.KNOB_HALF, rect[3])
            self.assertEqual((left, right), (menu.volume_x(0), menu.volume_x(VOLUME_LEVELS)))
            # After the longest label ("Game sounds" ends at x 201) and clear of
            # the widest percentage ("100%", 42 pixels in the game's font).
            self.assertGreaterEqual(left - menu.KNOB_HALF, 201 + 12)
            self.assertLessEqual(right + menu.KNOB_HALF + 12, menu.VALUE_RIGHT - 42)
            self.assertEqual(menu.VALUE_RIGHT, rect[2] - 10)
        self.assertLess(menu.SOUND_PANEL[3], 365)


class PreferencesTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'preferences.json'
        patcher = patch.object(preferences, 'PREFERENCES_PATH', self.path)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_volumes_are_kept_in_percent(self):
        found = preferences.load_preferences()
        self.assertEqual((found.master_percent, found.music_percent, found.sound_percent), (100, 100, 100))
        preferences.remember(master_percent=60, music_percent=37, sound_percent=0)
        found = preferences.load_preferences()
        self.assertEqual((found.master_percent, found.music_percent, found.sound_percent), (60, 37, 0))

    def test_a_test_build_s_volumes_from_0_to_10_are_not_read_as_percentages(self):
        self.path.write_text(json.dumps({'master_volume': 10, 'music_volume': 4}))
        found = preferences.load_preferences()
        self.assertEqual((found.master_percent, found.music_percent), (100, 100))

    def test_a_later_version_s_choices_stay_in_the_file(self):
        # They used to be dropped whenever this version kept a change.
        self.path.write_text(json.dumps({'menu_sounds': False, 'from_a_later_version': [1, 2]}))
        preferences.remember(music_percent=40)
        saved = json.loads(self.path.read_text())
        self.assertEqual((saved['from_a_later_version'], saved['menu_sounds'], saved['music_percent']),
                         ([1, 2], False, 40))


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

    def open_sound_page(self):
        self.press('p', 0x20000)
        self.assertEqual(self.scene.game_menu.page, 'options')
        self.press('Down')
        self.press('Return')                           # Sound settings
        self.assertEqual(self.scene.game_menu.page, 'sound')
        return self.scene.game_menu

    def test_ui_percent_removes_only_the_bar_and_keeps_its_width(self):
        source = self.scene.resources.prince['NFNT'][23331]['data']
        original = MacintoshFont(source)
        font = self.scene.ui_font
        old, offset, advance = original.glyphs[ord('%')]
        mark, new_offset, new_advance = font.glyphs[ord('%')]
        expected = old.copy()
        expected.paste(0, (4, 1, 8, 2))
        self.assertNotEqual(mark.tobytes(), old.tobytes())
        self.assertEqual(mark.tobytes(), expected.tobytes())
        self.assertEqual((new_offset, new_advance), (offset, advance))
        self.assertEqual(font.text('100%').size, original.text('100%').size)

    def test_a_volume_set_on_the_page_is_heard_and_kept(self):
        scene = self.scene
        scene.audio, playback = engine()
        menu = self.open_sound_page()
        menu.focus = row(menu, 'music')
        self.press('Left')
        self.press('Left', 0x1)                        # with Shift
        self.assertEqual(playback.play_volume_sample.call_args_list,
                         [call('music', level_gain(95)), call('music', level_gain(94))])
        self.assertEqual(scene.audio.volume_levels['music'], 94)
        self.assertEqual(preferences.load_preferences().music_percent, 94)
        playback.set_volume.assert_called_with('music', level_gain(94))
        # The page shows the engine's levels when it opens again.
        self.press('Escape')
        self.press('Escape')
        self.assertIsNone(scene.game_menu)
        self.assertEqual(self.open_sound_page().music_volume, 94)

    def test_quick_volume_and_sound_settings_share_one_level(self):
        scene = self.scene
        scene.audio, playback = engine()
        self.press('p', 0x20000)
        menu = scene.game_menu
        self.assertEqual(menu.items[menu.focus].volume, 'master')
        self.press('Left')
        self.press('Left', 1)
        self.press('Down')
        self.press('Return')
        self.assertEqual(menu.items[menu.focus].level, 94)
        self.press('Home')
        self.press('Escape')
        self.assertEqual(menu.items[menu.focus].action, 'sound_page')
        self.press('Up')
        self.assertEqual(menu.items[menu.focus].level, 0)
        self.press('End')
        self.assertEqual(preferences.load_preferences().master_percent, 100)
        playback.play_volume_sample.assert_called_with('master', 1.0)

    def test_music_knob_replays_on_click_and_keeps_playing_through_drag(self):
        scene = self.scene
        scene.audio, playback = engine()
        menu = self.open_sound_page()
        y = menu.row_rect(row(menu, 'music'))[1] + 2
        knob = SimpleNamespace(num=1, x=menu.volume_x(menu.music_volume), y=y)
        drag = SimpleNamespace(num=1, state=0x100, x=menu.volume_x(40), y=y)
        playback.reset_mock()
        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
            scene.dev_click(knob)
            scene.dev_release(knob)
            playback.play_volume_sample.assert_called_once_with('music', 1.0)
            playback.set_volume.assert_not_called()
            scene.dev_click(knob)
            scene.dev_hover(drag)
            scene.dev_release(drag)
        self.assertEqual(playback.stop_volume_sample.call_count, 2)
        self.assertEqual(playback.play_volume_sample.call_args_list, [call('music', 1.0)] * 2)
        playback.set_volume_sample_gain.assert_called_once_with(level_gain(40))

    def test_drag_after_preview_ends_stays_silent_until_next_press(self):
        scene = self.scene
        with TemporaryDirectory() as directory, patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            mixer = MixerPlayback(directory, {})
            try:
                scene.audio = AudioEngine(playback=mixer, mix_mechanisms=False)
                menu = self.open_sound_page()
                for kind, cue in (('music', 24), ('sound', 10)):
                    with self.subTest(kind=kind), patch.object(scene, 'dev_pointer', side_effect=lambda e: (e.x, e.y)):
                        mixer.sounds[cue] = mixer.mixer.Sound(buffer=bytes(48000 * 4))
                        y = menu.row_rect(row(menu, kind))[1] + 2
                        press = SimpleNamespace(num=1, x=menu.volume_x(80), y=y)
                        scene.dev_click(press)
                        channel = mixer.volume_sample_channel
                        self.assertTrue(channel.get_busy())
                        scene.dev_hover(SimpleNamespace(state=0x100, x=menu.volume_x(50), y=y))
                        self.assertEqual(channel.get_volume(), 0.25)
                        channel.stop()  # Simulate the end of the sample while still held.
                        for level in (40, 0, 80):
                            scene.dev_hover(SimpleNamespace(state=0x100, x=menu.volume_x(level), y=y))
                            self.assertEqual(scene.audio.volume_levels[kind], level)
                            self.assertFalse(channel.get_busy())
                        scene.dev_release(press)
                        self.assertFalse(channel.get_busy())
                        scene.dev_click(press)
                        self.assertTrue(channel.get_busy())
                        scene.dev_release(press)
            finally:
                mixer.close()

    def test_successive_music_clicks_restart_the_phrase_at_each_new_level(self):
        scene = self.scene
        scene.audio, playback = engine()
        menu = self.open_sound_page()
        y = menu.row_rect(row(menu, 'music'))[1] + 2
        playback.reset_mock()
        expected = []
        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
            for level in (80, 60, 40):
                event = SimpleNamespace(num=1, x=menu.volume_x(level), y=y)
                scene.dev_click(event)
                scene.dev_release(event)
                expected.extend([call.stop_volume_sample(), call.play_volume_sample('music', level_gain(level))])
        self.assertEqual([c for c in playback.method_calls if c[0].endswith('volume_sample')], expected)

    def test_effect_previews_once_on_key_release_at_its_effective_gain(self):
        scene = self.scene
        scene.audio, playback = engine()
        scene.audio.set_volume_level('master', 50)
        menu = self.open_sound_page()
        menu.focus = row(menu, 'sound')
        left = SimpleNamespace(keysym='Left', state=0)
        scene.dev_key_press(left)
        scene.dev_key_press(left)
        playback.play_volume_sample.assert_not_called()
        scene.dev_key_release(left)
        playback.play_volume_sample.assert_called_once_with('sound', level_gain(50) * level_gain(90))

    def test_effect_previews_on_each_mouse_press_and_follows_drag_without_release_echo(self):
        scene = self.scene
        scene.audio, playback = engine()
        scene.audio.set_volume_level('master', 50)
        menu = self.open_sound_page()
        playback.reset_mock()
        y = menu.row_rect(row(menu, 'sound'))[1] + 2
        knob = SimpleNamespace(num=1, x=menu.volume_x(80), y=y)
        drag = SimpleNamespace(num=1, state=0x100, x=menu.volume_x(40), y=y)
        initial = call('sound', level_gain(50) * level_gain(80))
        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
            scene.dev_click(knob)
            self.assertEqual(playback.play_volume_sample.call_args_list, [initial])
            scene.dev_release(knob)
            scene.dev_click(knob)
            self.assertEqual(playback.play_volume_sample.call_args_list, [initial, initial])
            scene.dev_hover(drag)
            scene.dev_release(drag)
        self.assertEqual(playback.stop_volume_sample.call_count, 2)
        self.assertEqual(playback.play_volume_sample.call_args_list, [initial, initial])
        playback.set_volume_sample_gain.assert_called_once_with(level_gain(50) * level_gain(40))

    def test_quick_volume_reopens_at_the_saved_level_without_audio(self):
        self.scene.audio = None
        self.press('p', 0x20000)
        self.press('End')
        self.press('Left')
        self.press('Escape')
        self.press('p', 0x20000)
        self.assertEqual(self.scene.game_menu.items[0].level, 95)

    def test_a_knob_dragged_with_the_pointer_is_heard_as_it_goes(self):
        scene = self.scene
        scene.audio, playback = engine()
        self.press('p', 0x20000)
        menu = scene.game_menu
        index = row(menu, 'master')
        top = menu.volume_track(index)[1]
        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
            scene.dev_click(SimpleNamespace(x=menu.volume_x(70), y=top, num=1))
            self.assertEqual(scene.audio.volume_levels['master'], 70)
            # Leftwards a pixel at a time, off the row (still held), past the slider's end.
            for x in range(menu.volume_x(70), menu.VALUE_LEFT - 10, -1):
                scene.dev_hover(SimpleNamespace(x=x, y=top + 30, state=0x100))
            self.assertEqual(scene.audio.volume_levels['master'], 0)
            playback.play_volume_sample.assert_called_with('master', 0.0)
            scene.dev_release(SimpleNamespace(x=0, y=top, num=1))
            scene.dev_hover(SimpleNamespace(x=menu.volume_x(90), y=top, state=0))
        self.assertEqual(scene.audio.volume_levels['master'], 0)
        self.assertEqual(preferences.load_preferences().master_percent, 0)
        playback.set_ui_volume.assert_called_with(0.0)
        # A hold whose release never reached the window ends at the next plain move.
        menu.volume_drag = 'music'
        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
            scene.dev_hover(SimpleNamespace(x=menu.VALUE_LEFT, y=top, state=0))
        self.assertIsNone(menu.volume_drag)
        self.assertEqual(scene.audio.volume_levels['music'], VOLUME_LEVELS)
