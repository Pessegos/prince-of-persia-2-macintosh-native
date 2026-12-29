from datetime import datetime
from types import SimpleNamespace
from pathlib import Path
from tempfile import TemporaryDirectory
import gc
import math
import subprocess
import sys
import textwrap
import time
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageChops, ImageDraw, ImageTk

from pop2.game_menu import GameMenu
from pop2.game_ui import PLAYFIELD_VIEWPORT, VISIBLE_VIEWPORT, fit_menu_viewport, fit_viewport, viewport_point
from pop2.preferences import load_preferences, remember
from pop2.screenshots import ScreenshotSettings
from pop2.window_controls import put_patch

from tests.desktop import exclusive_desktop


def window_photo(scene):
    """The pixels of the window's photo: black where the Cutscene Viewer's shelf, a widget of
    its own, lies over it, which a page shown at once leaves unwritten."""
    image = ImageTk.getimage(scene.image_ref).convert('RGB')
    strip = getattr(scene, '_cutscene_gallery_strip', None)
    if strip is not None and strip.shown:
        x, y = scene.canvas.coords(scene.canvas.find_all()[0])
        left, top, right, bottom = strip.region
        ImageDraw.Draw(image).rectangle((left - x, top - y, right - x - 1, bottom - y - 1), fill=0)
    return image.tobytes()


class GameMenuModelTests(unittest.TestCase):
    def test_integer_scaling_centers_whole_pixels_and_keeps_pointer_aligned(self):
        for window, factor, origin in [((1920, 1080), 2, (450, 156)), ((2560, 1440), 3, (515, 144)),
                                       ((3440, 1440), 3, (955, 144)), ((3840, 2160), 5, (645, 120)),
                                       ((1366, 768), 2, (173, 0))]:
            with self.subTest(window=window):
                w, h = 510 * factor, 384 * factor
                self.assertEqual(fit_viewport(*window, integer=True), ((w, h), origin))
                x, y = origin
                self.assertEqual(viewport_point(x, y, *window, integer=True), (1, 0))
                self.assertEqual(viewport_point(x + w - factor, y + h - factor, *window, integer=True),
                                 (510, 383))
                for outside in [(x - 1, y), (x, y - 1), (x + w, y), (x, y + h)]:
                    self.assertIsNone(viewport_point(*outside, *window, integer=True))
        self.assertEqual(fit_viewport(320, 200, integer=True), fit_viewport(320, 200))
        self.assertEqual(fit_viewport(1920, 1080), ((1434, 1080), (243, 0)))

    def test_display_help_follows_keyboard_and_hover_before_the_choice_is_saved(self):
        menu = GameMenu(page='display')
        menu.set_display_size((1434, 1080))
        original = menu.display_help()
        menu.key('Return')
        menu.key('Down')
        self.assertIn('uneven', menu.display_help()[0])
        hints = set()
        for i in range(4):
            left, top, _, _ = menu.option_rect(i)
            menu.hover(left + 3, top + 5)
            hints.add(menu.display_help())
            self.assertEqual(menu.display_filter, 'original')
        self.assertEqual(len(hints), 4)
        self.assertLess(menu.option_rect(3)[3], menu.row_rect(3)[1] - menu.HELP_HEIGHT)
        menu.key('Escape')
        self.assertEqual(menu.display_help(), original)
        menu.hover(128, menu.row_rect(1)[1] + 5)
        self.assertIn('black borders', menu.display_help()[1])
        menu.key('Down')
        self.assertIn('Left and Right', menu.display_help()[0])

    def test_display_scale_reports_whole_and_fractional_sizes_even_near_a_whole_step(self):
        menu = GameMenu(page='display', display_filter='sharp')
        for window, integer, label, size in [
                ((1920, 1080), False, '2.81x', '1434 x 1080'),
                ((1920, 1080), True, '2x', '1020 x 768'),
                ((3840, 2160), True, '5x', '2550 x 1920'),
                ((1020, 768), False, '2x', '1020 x 768'),
                ((1020, 767), False, '1.997x', '1018 x 767'),
                ((765, 900), False, '1.50x', '765 x 576'),
                ((255, 192), True, '0.50x', '255 x 192')]:
            with self.subTest(window=window, integer=integer):
                menu.set_display_size(fit_viewport(*window, integer=integer)[0])
                self.assertEqual((menu.scale_label, menu.display_size), (label, size))
                self.assertEqual('Original' in menu.display_help()[1], '.' not in label)
        menu.set_display_size(None)
        self.assertEqual((menu.scale_label, menu.display_size), ('', ''))

    def test_display_dropdown_and_preview_clicks_do_not_leak_to_hidden_rows(self):
        menu = GameMenu(page='options', return_to_menu=False)
        row = next(i for i, item in enumerate(menu.items) if item.action == 'display_page')
        menu.click(100, menu.row_rect(row)[1] + 4)
        self.assertEqual(menu.page, 'display')
        menu.activate()
        self.assertEqual(list(menu.dropdown_choices.values()), ['Original', 'Sharp', 'CRT Macintosh', 'CRT Arcade'])
        self.assertLess(menu.option_rect(3)[3], menu.DISPLAY_PANEL[3])
        # The compact list leaves Preview visible. Clicking it dismisses
        # the list without applying the filter or starting a preview.
        menu.click(128, menu.row_rect(2)[1] + 5)
        self.assertEqual((menu.dropdown, menu.display_filter, menu.preview_filter), (False, 'original', ''))
        menu.activate()
        x, y, *_ = menu.option_rect(2)
        menu.click(x + 5, y + 5)
        self.assertEqual(menu.display_filter, 'crt_mac')
        menu.click(100, menu.row_rect(2)[1] + 4)
        self.assertFalse(menu.hover(100, menu.row_rect(1)[1] + 3))
        menu.click(100, menu.row_rect(1)[1] + 3)
        self.assertEqual(menu.preview_filter, 'crt_mac')
        menu.click(166, 374)
        menu.click(208, 374)
        self.assertEqual((menu.preview_filter, menu.preview_integer), ('crt_arcade', True))
        menu.click(467, 374)
        self.assertEqual((menu.display_filter, menu.integer_scaling), ('crt_mac', False))
        self.assertFalse(menu.preview_filter)
        menu.key('Escape')
        self.assertEqual((menu.page, menu.focus, menu.return_to_menu), ('options', row, False))

    def test_shortcuts_include_quit_and_alt_enter_but_exclude_removed_commands(self):
        items = GameMenu().items
        shortcuts = {item.shortcut for item in items}
        self.assertIn("Alt+Q", shortcuts)
        self.assertEqual(items[-1].action, "quit")
        self.assertNotIn("Alt+F", shortcuts)
        self.assertNotIn("Alt+E", shortcuts)
        self.assertIn("Alt+P", shortcuts)
        self.assertIn("Alt+Enter", {item.shortcut for item in GameMenu(page="options").items})
        self.assertNotIn("F2", shortcuts)
        self.assertNotIn("F3", shortcuts)
        self.assertNotIn("development", {item.action for item in items})
        self.assertNotIn("screenshots", {item.action for item in items})
        # The Hall of Fame (ShowHallOfFame 2:28c2) is the last entry to be enabled.
        self.assertEqual({item.action for item in items if not item.enabled}, set())

    def test_navigation_wraps_and_activation_is_explicit(self):
        menu = GameMenu()
        self.assertEqual(menu.key("Up"), "changed")
        self.assertEqual(menu.focus, len(menu.items) - 1)
        menu.key("Tab")
        self.assertEqual(menu.focus, 0)
        menu.key("Down")
        self.assertEqual(menu.key("Return"), "confirm_new")
        self.assertEqual(menu.page, "menu")
        menu.key("Tab", backwards=True)
        self.assertEqual(menu.key("space"), "resume")

    def test_quit_is_available_by_keyboard_and_mouse(self):
        menu = GameMenu()
        menu.key("Up")
        self.assertEqual(menu.menu_scroll, 0)
        self.assertEqual(menu.key("Return"), "quit")
        left, top, _, _ = menu.row_rect(len(menu.items) - 1)
        self.assertEqual(menu.click(left + 8, top + 8), "quit")

    def test_original_row_spacing_is_kept_and_every_command_fits_without_scrolling(self):
        # The settings moved to the Options page, so the command list no
        # longer scrolls (it had 15 rows for 14 places).
        menu = GameMenu()
        self.assertEqual(menu.ROW_HEIGHT, 22)
        self.assertEqual(list(menu.visible_indices()), list(range(len(menu.items))))
        self.assertIsNone(menu.hit(90, menu.ROW_TOP + len(menu.items) * menu.ROW_HEIGHT + 8))
        self.assertEqual(menu.click(440, menu.row_rect(len(menu.items) - 1)[1] + 8), "changed")
        self.assertEqual(menu.menu_scroll, 0)
        self.assertFalse(menu.wheel(1))
        self.assertFalse(menu.wheel(-1))
        self.assertLess(menu.row_rect(len(menu.items) - 1)[3], menu.PANEL[3])

    def test_settings_live_on_the_options_page(self):
        settings = {"sound", "menu_sounds", "music", "music_source", "sound_volume", "ambience", "fullscreen",
                    "copy_protection", "potion_colors", "discord_presence", "timer_ghost"}
        menu = GameMenu()
        self.assertFalse(settings & {item.action for item in menu.items})
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == "options")
        self.assertEqual(menu.key("Return"), "options")
        menu.show_page("options")
        self.assertEqual([item.action for item in menu.items][:-1],
                         ["master_volume", "sound_page", "ambience", "potion_colors", "display_page", "fullscreen",
                          "copy_protection", "discord_presence", "timer_ghost"])
        switch = menu.items[-2]
        self.assertEqual((switch.label, switch.shortcut, switch.checked), ("Timer & Ghost", "Alt+G", False))
        menu.focus = len(menu.items) - 2
        self.assertEqual(menu.key('Return'), 'timer_ghost')
        self.assertEqual(menu.page, 'options')
        self.assertLess(menu.row_rect(len(menu.items) - 1)[3], menu.OPTIONS_PANEL[3])
        self.assertEqual(menu.OPTION_HEADINGS, {0: "Sound", 2: "Display", 6: "Misc"})
        self.assertEqual([item.label for item in menu.items[:2]], ["Volume", "Sound settings"])
        sound = GameMenu(page="sound")
        self.assertEqual([item.action for item in sound.items],
                         ["master_volume", "music_volume", "sound_volume", "sound", "music_source", "music",
                          "menu_sounds", "sound_back"])
        self.assertEqual(sound.SOUND_HEADINGS, {0: "Volume", 4: "Playback"})
        self.assertIs(GameMenu(page="sound", menu_sounds=False).items[6].checked, False)
        self.assertFalse(sound.items[3].checked)
        self.assertTrue(GameMenu(page="sound", sound=False).items[3].checked)
        rect = sound.row_rect(6)
        self.assertEqual(sound.click(rect[0] + 8, rect[1] + 8), "menu_sounds")
        menu.focus = 0
        menu.key("Up")
        self.assertEqual(menu.items[menu.focus].label, "Back")
        self.assertEqual(menu.key("Return"), "changed")
        self.assertEqual(menu.page, "menu")
        direct = GameMenu(page="options", return_to_menu=False)
        self.assertEqual(direct.items[-1].label, "Close")
        rect = direct.row_rect(len(direct.items) - 1)
        self.assertEqual(direct.click(rect[0] + 8, rect[1] + 8), "close")
        self.assertEqual(GameMenu(page="options", return_to_menu=False).key("Escape"), "close")
        # Headings sit between rows, never on them.
        options = GameMenu(page="options")
        tops = [options.row_rect(i)[1] for i in options.visible_indices()]
        self.assertEqual(tops[2] - tops[1], menu.ROW_HEIGHT + menu.HEADING_HEIGHT)
        self.assertEqual(tops[1] - tops[0], menu.ROW_HEIGHT)

    def test_new_selectors_fit_and_only_apply_on_confirmation(self):
        menu = GameMenu(page='options', discord_presence='off')
        for action, index, value in (('potion_colors', 1, 'dos'), ('discord_presence', 2, 'detailed')):
            row = next(i for i, item in enumerate(menu.items) if item.action == action)
            menu.focus = row
            previous = getattr(menu, action)
            menu.key('Return')
            menu.key('Up')
            self.assertEqual(menu.option_index, index)
            menu.key('Escape')
            self.assertFalse(menu.dropdown)
            self.assertEqual(getattr(menu, action), previous)
            menu.activate()
            x, y, _, bottom = menu.option_rect(index)
            self.assertLess(bottom, menu.row_rect(len(menu.items) - 1)[1])
            self.assertGreater(menu.option_rect(0)[1], menu.OPTIONS_TOP)
            self.assertTrue(menu.hover(x + 2, y + 3))
            self.assertEqual((menu.focus, menu.option_index), (row, index))
            self.assertEqual(menu.click(x + 2, y + 3), action)
            self.assertEqual(getattr(menu, action), value)
            menu.activate()
            self.assertEqual(menu.option_index, index)
            menu.click(0, 0)
            self.assertFalse(menu.dropdown)
            self.assertEqual(getattr(menu, action), value)

    def test_dropdown_hits_exclude_borders_shadow_and_exposed_controls(self):
        for page in GameMenu.SETTING_PAGES:
            menu = GameMenu(page=page)
            for index, item in enumerate(menu.items):
                if item.action not in menu.CHOICES:
                    continue
                menu.focus = index
                menu.activate()
                left, top, right, bottom = menu.dropdown_layout().box
                if item.action != 'discord_presence':
                    self.assertGreater(left, menu.row_rect(index)[0])
                for i in range(len(menu.dropdown_choices)):
                    x, y, end, low = menu.option_rect(i)
                    self.assertEqual(menu.hit(x, y), i)
                    self.assertEqual(menu.hit(end - 0.1, low - 0.1), i)
                for point in [(left, top), (right, bottom), (right + 1, top + 8), (left - 1, bottom - 5)]:
                    self.assertIsNone(menu.hit(*point))
                menu.key('Escape')
        sound = GameMenu(page='sound', music_sources=tuple(GameMenu.MUSIC_SOURCE_LABELS))
        sound.focus = next(i for i, item in enumerate(sound.items) if item.action == 'music_source')
        sound.activate()
        rows = [sound.option_rect(i) for i in range(len(sound.dropdown_choices))]
        sound.dos_progress = 0.37
        self.assertEqual(rows, [sound.option_rect(i) for i in range(len(sound.dropdown_choices))])
        # Over Ambient music, immediately to the left of the popup.
        sound.click(110, sound.row_rect(sound.focus + 1)[1] + 8)
        self.assertEqual((sound.dropdown, sound.music, sound.music_source), (False, True, 'mac'))

    def test_invalid_options_cannot_opt_a_player_in(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'preferences.json'
            path.write_text('{"discord_presence":"online","potion_colors":"other","fullscreen":true,'
                            '"display_filter":"unknown","integer_scaling":"yes"}')
            with patch('pop2.preferences.PREFERENCES_PATH', path):
                settings = load_preferences()
            self.assertEqual((settings.potion_colors, settings.discord_presence), ('mac', 'off'))
            self.assertEqual((settings.display_filter, settings.integer_scaling), ('original', False))
            self.assertTrue(settings.fullscreen)

    def test_the_sound_page_leads_back_to_the_options_as_they_were_opened(self):
        for return_to_menu in (True, False):
            with self.subTest(return_to_menu=return_to_menu):
                menu = GameMenu(page="options", return_to_menu=return_to_menu)
                menu.key("Down")
                self.assertEqual(menu.key("Return"), "changed")
                self.assertEqual((menu.page, menu.focus), ("sound", 0))
                self.assertEqual(menu.items[-1].label, "Back")
                menu.focus = 2
                self.assertEqual(menu.key("Escape"), "changed")
                self.assertEqual((menu.page, menu.focus, menu.return_to_menu), ("options", 1, return_to_menu))
                rect = menu.row_rect(1)
                self.assertEqual(menu.click(rect[0] + 8, rect[1] + 8), "changed")
                self.assertEqual(menu.page, "sound")
                back = menu.row_rect(len(menu.items) - 1)
                self.assertEqual(menu.click(back[0] + 8, back[1] + 8), "changed")
                self.assertEqual(menu.page, "options")
                self.assertEqual(menu.key("Escape"), "changed" if return_to_menu else "close")
        # Its switches are the shortcuts' own; a volume row is only a volume.
        menu = GameMenu(page="sound")
        actions = [item.action for item in menu.items]
        for action, shortcut in (("sound", "Alt+T"), ("music", "Alt+M")):
            menu.focus = actions.index(action)
            self.assertEqual((menu.items[menu.focus].shortcut, menu.key("Return")), (shortcut, action))
        menu.focus = 0
        self.assertEqual(menu.key("Return"), "changed")
        self.assertEqual(menu.page, "sound")
        # Its rows stand in two groups under their headings, Back below them, all inside the panel.
        tops = [menu.row_rect(i)[1] for i in menu.visible_indices()]
        self.assertEqual(tops[0] - menu.SOUND_TOP, menu.HEADING_HEIGHT)
        self.assertEqual(tops[3] - tops[2], menu.ROW_HEIGHT)
        self.assertEqual(tops[4] - tops[3], menu.ROW_HEIGHT + menu.HEADING_HEIGHT)
        self.assertEqual(tops[7] - tops[6], menu.ROW_HEIGHT + menu.BACK_GAP)
        self.assertLess(menu.row_rect(7)[3], menu.SOUND_PANEL[3] - 10)

    def test_confirmation_defaults_to_cancel_and_returns_to_its_parent(self):
        menu = GameMenu(focus=1)
        menu.show_page("confirm")
        self.assertEqual(menu.focus, 0)
        self.assertEqual(menu.key("Return"), "changed")
        self.assertEqual(menu.page, "menu")
        menu = GameMenu(page="confirm", return_to_menu=False)
        self.assertEqual(menu.key("Escape"), "close")
        menu.key("Right")
        self.assertEqual(menu.key("Return"), "new_game")

    def test_disabled_items_are_visible_but_never_activate(self):
        menu = GameMenu(practicing=True, save_available=False)
        self.assertEqual([item.action for item in menu.items if not item.enabled], ['save', 'open'])
        for index, item in enumerate(menu.items):
            if not item.enabled:
                menu.focus = index
                self.assertEqual(menu.key("Return"), "changed")
                rect = menu.row_rect(index)
                self.assertEqual(menu.click(rect[0] + 8, rect[1] + 8), "changed")

    def test_mouse_requires_a_control_hit_and_does_not_confirm_on_hover(self):
        menu = GameMenu(page="confirm", return_to_menu=False)
        self.assertEqual(menu.click(10, 10), "changed")
        self.assertTrue(menu.hover(300, 240))
        self.assertEqual(menu.page, "confirm")
        self.assertEqual(menu.click(300, 240), "new_game")
        self.assertEqual(menu.click(130, 240), "close")

    def test_about_returns_to_menu_or_game_as_appropriate(self):
        menu = GameMenu()
        menu.show_page("about")
        self.assertEqual(menu.key("space"), "changed")
        self.assertEqual(menu.page, "menu")
        menu = GameMenu(page="about", return_to_menu=False)
        self.assertEqual(menu.click(256, menu.ABOUT_BUTTON[1] + 8), "close")

    def test_all_command_rows_fit_inside_the_panel(self):
        menu = GameMenu()
        for position in (0, 1):
            menu.menu_scroll = position
            for index in menu.visible_indices():
                left, top, right, bottom = menu.row_rect(index)
                self.assertTrue(menu.PANEL[0] < left < right < menu.PANEL[2])
                self.assertTrue(menu.PANEL[1] < top < bottom < menu.PANEL[3])

    def test_all_game_menu_pages_are_centered_above_the_health_strip(self):
        menu = GameMenu()
        for panel in (menu.PANEL, menu.OPTIONS_PANEL, menu.DISPLAY_PANEL, menu.SCREENSHOT_PANEL,
                      menu.DIALOG, menu.ABOUT_DIALOG):
            with self.subTest(panel=panel):
                self.assertEqual(panel[0] - 1, 511 - panel[2])
                self.assertLessEqual(abs(panel[1] - (PLAYFIELD_VIEWPORT[3] - panel[3])), 1)
                self.assertLess(panel[3], PLAYFIELD_VIEWPORT[3])

    def test_centered_capture_controls_and_dropdown_share_mouse_geometry(self):
        menu = GameMenu(page="screenshots", return_to_menu=False)
        for index, (left, top, right, bottom) in enumerate(menu.CAPTURE_CONTROLS):
            self.assertEqual(menu.hit((left + right) // 2, (top + bottom) // 2), index)
            self.assertTrue(menu.SCREENSHOT_PANEL[1] < top < bottom < menu.SCREENSHOT_PANEL[3])
        left, top, right, bottom = menu.CAPTURE_CONTROLS[0]
        menu.click(left + 8, top + 8)
        self.assertTrue(menu.dropdown)
        self.assertIsNone(menu.hit(left + 8, bottom))
        menu.click(left + 8, menu.option_rect(3)[1] + 8)
        self.assertEqual(menu.screenshot_scale, 4)
        self.assertFalse(menu.dropdown)

    def test_centered_game_and_capture_hits_survive_window_and_fullscreen_scaling(self):
        for page, scroll in (("menu", 0), ("menu", 1), ("screenshots", 0)):
            menu = GameMenu(page=page, menu_scroll=scroll)
            rects = (menu.CAPTURE_CONTROLS if page == "screenshots" else
                     [menu.row_rect(i) for i in menu.visible_indices()])
            for dimensions in ((512, 384), (800, 900), (1920, 1080), (3440, 1440)):
                size, origin = fit_viewport(*dimensions)
                for slot, (left, top, right, bottom) in enumerate(rects):
                    index = slot if page == "screenshots" else slot + scroll
                    with self.subTest(page=page, dimensions=dimensions, control=index):
                        x, y = (left + right) / 2, (top + bottom) / 2
                        point = viewport_point(origin[0] + (x - 1) * size[0] / 510,
                                               origin[1] + y * size[1] / 384, *dimensions)
                        self.assertEqual(menu.hit(*point), index)


class GameMenuSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        # Release previous Tk fixtures before a menu worker can run the
        # cyclic collector and try to destroy an interpreter off-thread.
        gc.collect()
        RooftopSceneTests.setUp(self)

    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.tick(self, count)

    @staticmethod
    def event(key, state=0):
        return SimpleNamespace(keysym=key, state=state)

    def press(self, key, state=0):
        result = self.scene.dev_key_press(self.event(key, state))
        self.scene.dev_key_release(self.event(key, state))
        return result

    def test_menu_preparation_yields_while_navigating_both_menus(self):
        from pop2 import menu_warmup

        scene = self.scene
        self.addCleanup(scene.close_game_menu)
        self.addCleanup(scene.close_dev_mode)
        for show, draw, close in ((scene.open_game_menu, scene.redraw_menu, scene.close_game_menu),
                                  (scene.open_dev_mode, scene.redraw_dev_menu, scene.close_dev_mode)):
            show()
            draw()
            steps = iter((17,))
            with patch.object(menu_warmup.time, 'perf_counter', return_value=scene.menu_redrawn_at):
                self.assertEqual(menu_warmup.next_step(scene, steps), menu_warmup.FIRST_DELAY_MS)
            with patch.object(menu_warmup.time, 'perf_counter', return_value=scene.menu_redrawn_at + 1):
                self.assertEqual(menu_warmup.next_step(scene, steps), 17)
            close()

    def test_f1_prepares_the_pages_it_leads_to_and_stops_when_left(self):
        # The first opening of screenshots, saves and the viewer used to do all its reading then.
        from pop2 import screenshot_gallery

        scene = self.scene
        for cache in (screenshot_gallery.SHARED_READS, screenshot_gallery.LAST_SCANS):
            cache.clear()
            self.addCleanup(cache.clear)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            # More than the background queue can hold at once on a wide page.
            names = {f'{i:02}.png' for i in range(14)}
            for name in names:
                Image.new('RGB', (510, 384), '#ab3456').save(folder / name)
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            with (patch.object(scene.canvas, 'winfo_width', return_value=1920),
                  patch.object(scene.canvas, 'winfo_height', return_value=1080)):
                self.press('F1')
                deadline = time.monotonic() + 20
                draw = screenshot_gallery.ScreenshotGallery.draw
                with patch.object(screenshot_gallery.ScreenshotGallery, 'draw', autospec=True,
                                  side_effect=draw) as painted:
                    while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                        scene.root.update()
                        time.sleep(0.002)
                    self.assertFalse(any(call.kwargs.get('visible') for call in painted.call_args_list))
                self.assertIsNone(scene.menu_warmup_after_id)
                thumbs = {key[1].name for key in screenshot_gallery.SHARED_READS if key[0] == 'thumb'}
                self.assertEqual(thumbs, names)
                self.assertEqual(len(screenshot_gallery.LAST_SCANS[folder]), len(names))
                self.assertEqual({key[0] for key in scene.menu_warm_keys}, {'screenshots', 'saves', 'cutscenes'})
                with patch('pop2.screenshot_gallery.read_capture', side_effect=AssertionError('read on opening')):
                    self.press('F2')
                    gallery = scene.game_menu.screenshot_gallery
                    self.assertEqual(len(gallery.entries), len(names))
                    self.assertTrue(all(key in gallery.reads.cache for key in gallery.reads.wanted))
                scene.close_game_menu()
                # Leaving F1 at once stops it before it has done anything.
                self.press('F1')
                self.assertIsNotNone(scene.menu_warmup_after_id)
                steps = scene.menu_warmup_steps
                self.press('F2')
                deadline = time.monotonic() + 5
                while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                    scene.root.update()
                    time.sleep(0.002)
                self.assertIsNone(scene.menu_warmup_after_id)
                self.assertIsNone(steps.gi_frame)   # closed, not finished later
                scene.close_game_menu()

    def test_saves_and_cutscenes_opened_directly_draw_only_their_own_page(self):
        # Opening them straight from the game used to draw the F1 menu first, then the page.
        scene = self.scene
        for page, opening in (('saves', lambda: scene.open_save_browser(load=True)),
                              ('cutscenes', scene.open_cutscene_viewer)):
            with self.subTest(page=page):
                self.assertIsNone(scene.game_menu)
                with patch('pop2.save_slots.list_slots', return_value=()),                         patch.object(scene, 'render', wraps=scene.render) as render:
                    opening()
                self.assertEqual(render.call_count, 1)
                self.assertEqual(scene.game_menu.page, page)
                self.assertTrue(scene.paused)
                scene.close_game_menu()

    def test_f1_is_a_paused_in_game_overlay_without_another_window(self):
        scene = self.scene
        scene.jump_to_screen("Room 5")
        before = scene.native_viewport.copy()
        children = scene.root.winfo_children()
        position = (scene.player_x, scene.action, scene.combat.world_frame)
        self.assertEqual(self.press("F1"), "break")
        self.assertEqual(scene.root.winfo_children(), children)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.game_menu.page, "menu")
        self.assertTrue(all(scene.native_viewport.getpixel((30, 20))[i] < before.getpixel((30, 20))[i]
                            for i in range(3)))
        self.tick(12)
        self.assertEqual(position, (scene.player_x, scene.action, scene.combat.world_frame))
        self.press("F1")
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertEqual(scene.native_viewport.tobytes(), before.tobytes())

    def test_opening_f1_menu_renders_only_once_while_it_pauses(self):
        scene = self.scene
        with patch.object(scene, "render", wraps=scene.render) as render:
            self.assertEqual(self.press("F1"), "break")
        self.assertEqual(render.call_count, 1)

    def test_closing_a_menu_or_opening_a_page_from_the_game_draws_the_window_once(self):
        # Closing drew the game twice (resuming drew it, then the closing): about 30 ms more at
        # 3440x1440. Alt+K drew the menu without its page, then the page.
        scene = self.scene
        steps = (('F1', lambda: self.press('F1'), lambda: self.press('F1')),
                 ('F2', lambda: self.press('F2'), lambda: self.press('F2')),
                 ('Alt+S', lambda: self.press('s', 0x20000), lambda: self.press('Escape')),
                 ('Alt+K', lambda: self.press('k', 0x20000), lambda: self.press('Escape')),
                 ('Alt+H', lambda: self.press('h', 0x20000), lambda: self.press('Escape')),
                 ('F3', lambda: self.press('F3'), lambda: self.press('F3')))
        for paused in (False, True):
            for name, opening, closing in steps:
                with self.subTest(paused=paused, menu=name):
                    scene.set_paused(paused)
                    with patch('pop2.save_slots.list_slots', return_value=()), \
                            patch('pop2.hall_of_fame.load_hall', return_value=()), \
                            patch.object(scene, 'present_viewport', wraps=scene.present_viewport) as shown:
                        opening()
                        self.assertTrue(scene.game_menu is not None or scene.dev_menu is not None)
                        self.assertEqual(shown.call_count, 1)
                        shown.reset_mock()
                        closing()
                    self.assertIsNone(scene.game_menu)
                    self.assertIsNone(scene.dev_menu)
                    self.assertEqual(scene.paused, paused)
                    self.assertEqual(shown.call_count, 1)

    def test_the_running_game_in_a_window_takes_turns_between_two_photos(self):
        # A new photo for each frame made Tk prepare all of its pixels for the display again:
        # about 7 ms more at 1920x1440 than writing them into a photo kept prepared.
        scene = self.scene
        with patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            scene.render()
            scene.render()
            photos = {id(scene.image_ref)}
            with patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=AssertionError('a new photo')):
                for _ in range(4):
                    self.tick()
                    photos.add(id(scene.image_ref))
                    shown = ImageTk.getimage(scene.image_ref).convert('RGB')
                    size, _origin = fit_viewport(1400, 800)
                    expected = scene.native_viewport.crop((1, 0, 511, 384)).resize(size, Image.Resampling.NEAREST)
                    self.assertEqual(shown.tobytes(), expected.convert('RGB').tobytes())
            self.assertEqual(len(photos), 2)
            self.assertEqual(list(scene.spare_photos()), [size])   # the running game keeps one size

    def test_pages_reached_from_f1_and_back_do_not_draw_the_game_again(self):
        # The game under F1 is paused: the saves, Hall of Fame, Controls and Cutscene Viewer
        # pages and the way back to F1 drew all of it again first.
        scene = self.scene

        def shown():
            return window_photo(scene)

        render = type(scene).render

        def game_drawn():
            # The scene's own game; a save's preview draws a game of its own.
            def guarded(this):
                if this is scene:
                    raise AssertionError('the game was drawn')
                return render(this)
            return patch.object(type(scene), 'render', guarded)

        pages = (('saves', lambda: scene.apply_game_action('save'), 'Escape'),
                 ('saves', lambda: scene.apply_game_action('open'), 'Escape'),
                 ('hall', lambda: scene.apply_game_action('hall'), 'Escape'),
                 ('controls', lambda: scene.apply_game_action('controls'), 'Escape'),
                 ('cutscenes', lambda: scene.apply_game_action('cutscenes'), 'Escape'))
        with patch('pop2.save_slots.list_slots', return_value=()), \
                patch('pop2.hall_of_fame.load_hall', return_value=()), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            self.press('F1')
            wide = []
            for page, opening, key in pages:
                with self.subTest(page=page):
                    menu_photo = scene.image_ref
                    with game_drawn():
                        opening()
                    self.assertEqual(scene.game_menu.page, page)
                    page_photo = scene.image_ref
                    if page not in ('hall', 'controls'):
                        # A wide page is shown in a photo of its own, kept for the next one.
                        wide.append(page_photo)
                        self.assertIsNot(page_photo, menu_photo)
                        self.assertIs(page_photo, wide[0])
                    drawn = shown()
                    scene.render()   # the same as the window drawn again, game and all
                    self.assertEqual(shown(), drawn)
                    menu_photo = scene.image_ref if page_photo is menu_photo else menu_photo
                    # Back to F1: its own photo again, as it was under a wide page, written
                    # into only where it changed (writing all of it took about 35 ms at 3440x1440).
                    with game_drawn(), \
                            patch.object(ImageTk.PhotoImage, 'paste', side_effect=AssertionError('all written')), \
                            patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=AssertionError('a new photo')):
                        self.press(key)
                    self.assertEqual(scene.game_menu.page, 'menu')
                    self.assertIs(scene.image_ref, menu_photo)
                    drawn = shown()
                    scene.render()
                    self.assertEqual(shown(), drawn)
            self.assertEqual(len(wide), 3)   # the saves pages and the Cutscene Viewer

    @unittest.skipUnless(sys.platform == 'win32', 'the fullscreen bitmap presenter is a Windows GDI path')
    def test_a_menu_over_the_fullscreen_game_writes_into_the_photo_the_last_one_left(self):
        # In fullscreen the game is drawn without a photo, and each F1 made a new one, all of
        # whose pixels Tk prepared for the window: about 34 ms at 3440x1440. The photo the last
        # menu left is kept, with what it showed: the next one writes into it what changed.
        from tests.test_terrain import RooftopSceneTests
        from pop2 import window_controls

        scene = self.scene
        scene.fullscreen = True
        room, row = scene.room_id, scene.terrain_motion.row
        size = fit_viewport(1400, 800)[0]
        with patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            RooftopSceneTests.place(self, room, row, 450)    # beside the panel, which hides the middle
            self.tick()
            self.press('F1')
            photo = scene.image_ref
            self.press('Escape')
            self.assertIsNotNone(scene.bitmap_presenter)
            self.assertIsNone(scene.image_ref)
            RooftopSceneTests.place(self, room, row, 490)   # the game moved on
            self.tick()
            written = []
            put = window_controls.put_patch

            def put_patch(target, image, x, y):
                written.append(image.shape[0] * image.shape[1] if hasattr(image, 'shape') else image.width * image.height)
                put(target, image, x, y)

            with patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=AssertionError('a new photo')), \
                    patch.object(ImageTk.PhotoImage, 'paste', side_effect=AssertionError('all of it written')), \
                    patch.object(window_controls, 'put_patch', put_patch):
                self.press('F1')
            self.assertIsNone(scene.bitmap_presenter)
            self.assertIs(scene.image_ref, photo)
            self.assertTrue(0 < sum(written) < size[0] * size[1] // 2)
            expected = scene.native_viewport.crop(VISIBLE_VIEWPORT).resize(size, Image.Resampling.NEAREST)
            self.assertEqual(ImageTk.getimage(photo).convert('RGB').tobytes(), expected.convert('RGB').tobytes())
            scene.close_game_menu()

    def test_the_first_wide_page_from_f1_writes_into_the_photo_its_warm_up_made(self):
        # Its first opening made a new photo of the whole window: about 12 ms more at 3440x1440.
        scene = self.scene
        pages = (('saves', lambda: scene.apply_game_action('save')),
                 ('saves', lambda: scene.apply_game_action('open')),
                 ('cutscenes', lambda: scene.apply_game_action('cutscenes')))
        with patch('pop2.save_slots.list_slots', return_value=()), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            size = fit_menu_viewport(1400, 800)[0]
            for page, opening in pages:
                with self.subTest(page=page):
                    self.press('F1')
                    deadline = time.monotonic() + 20
                    while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                        scene.root.update()
                        time.sleep(0.002)
                    self.assertIsNone(scene.menu_warmup_after_id)
                    prepared = scene.spare_photos()[size][0]
                    with patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=AssertionError('a new photo')):
                        opening()
                    self.assertEqual(scene.game_menu.page, page)
                    self.assertIs(scene.image_ref, prepared)
                    drawn = window_photo(scene)
                    scene.render()   # the same as the window drawn again
                    self.assertEqual(window_photo(scene), drawn)
                    scene.close_game_menu()
                    # The running game keeps no photo of the wide pages' size.
                    self.assertNotIn(size, scene.spare_photos())

    def test_saves_pages_from_f1_take_the_picture_and_ground_its_warm_up_drew(self):
        # Each saves page opened from F1 made the picture under it again and darkened it:
        # about 16 ms at 3440x1440.
        from pop2 import menu_theme

        scene = self.scene
        dimmed = menu_theme.dimmed

        def small_only(image, alpha):
            if image.width > 512:
                raise AssertionError('the picture was darkened again')
            return dimmed(image, alpha)

        with patch('pop2.save_slots.list_slots', return_value=()), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            self.press('F1')
            deadline = time.monotonic() + 20
            while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                scene.root.update()
                time.sleep(0.002)
            self.assertIsNone(scene.menu_warmup_after_id)
            for action in ('save', 'open', 'save'):
                with self.subTest(action=action):
                    with patch('pop2.menu_theme.dimmed', small_only), \
                            patch.object(type(scene), 'menu_backdrop', side_effect=AssertionError('made again')):
                        scene.apply_game_action(action)
                    self.assertEqual(scene.game_menu.page, 'saves')
                    shown = ImageTk.getimage(scene.image_ref).convert('RGB').tobytes()
                    # The same as the page drawn from nothing.
                    browser = scene.game_menu.save_browser
                    browser.ground_cache = None
                    browser.list_base_cache.clear()
                    browser.kept_pages.clear()
                    scene.save_menu_source = scene.save_menu_frame = None
                    scene.present_viewport()
                    self.assertEqual(ImageTk.getimage(scene.image_ref).convert('RGB').tobytes(), shown)
                    self.press('Escape')
                    self.assertEqual(scene.game_menu.page, 'menu')
            scene.close_game_menu()
            self.assertIsNone(scene.save_menu_source)
            self.assertIsNone(scene.save_grounds)

    def test_f1_reads_saves_once_off_tk_and_a_click_rechecks_the_folder(self):
        from threading import get_ident

        scene, ui = self.scene, get_ident()
        self.addCleanup(scene.close_game_menu)
        reads = []

        def listing(_directory):
            reads.append(get_ident())
            return ()

        with (patch('pop2.save_slots.list_slots', side_effect=listing),
              patch.object(scene.canvas, 'winfo_width', return_value=1400),
              patch.object(scene.canvas, 'winfo_height', return_value=800)):
            self.press('F1')
            deadline = time.monotonic() + 20
            while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                scene.root.update()
                time.sleep(.002)
            self.assertIsNone(scene.menu_warmup_after_id)
            self.assertEqual(len(reads), 1)
            self.assertNotEqual(reads[0], ui)
            scene.apply_game_action('save')
            self.assertEqual(reads[1:], [ui])
            self.assertEqual(scene.game_menu.page, 'saves')

    def test_partial_save_upload_is_never_reused_as_a_complete_page(self):
        from pop2.menu_warmup import cancel_menu_warmup
        from pop2.window_controls import display_page

        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        scene.display_filter = 'crt_mac'
        with (patch('pop2.save_slots.list_slots', return_value=()),
              patch.object(scene.canvas, 'winfo_width', return_value=1400),
              patch.object(scene.canvas, 'winfo_height', return_value=800)):
            self.press('F1')
            cancel_menu_warmup(scene)
            saved = scene.prepare_save_page(1400, 800)
            size = saved.frame.size
            list(scene.prepare_page_photo(saved.frame, saved))
            photo, _, shown = scene.spare_photos()[size]
            self.assertIs(shown.photo, photo)
            expected = display_page(scene, saved.frame).convert('RGB')
            self.assertEqual(ImageTk.getimage(photo).convert('RGB').tobytes(), expected.tobytes())

            upload = scene.prepare_page_photo(Image.new('RGBA', size, 'red'), saved)
            next(upload)
            self.assertIsNone(scene.spare_photos()[size][2])
            scene.apply_game_action('save')
            self.assertIs(scene.image_ref, photo)
            self.assertEqual(window_photo(scene), expected.tobytes())
            self.assertEqual(list(upload), [])
            self.assertEqual(window_photo(scene), expected.tobytes())

    def test_save_game_from_f1_opens_on_the_page_its_warm_up_wrote(self):
        # F1's warm-up draws the page that Save game opens and writes it into the photo it
        # makes; a saves page left for F1 stays in its photo. Writing all of it again took
        # about 25 ms at 3440x1440, drawing it 15.
        from pop2 import window_controls
        from pop2.save_slots import SaveSlot

        scene = self.scene
        written = []
        put = window_controls.put_patch

        def put_patch(target, image, x, y):
            written.append(image.shape[0] * image.shape[1] if hasattr(image, 'shape') else image.width * image.height)
            put(target, image, x, y)

        def settle():
            deadline = time.monotonic() + 20
            while scene.menu_warmup_after_id is not None and time.monotonic() < deadline:
                scene.root.update()
                time.sleep(0.002)
            self.assertIsNone(scene.menu_warmup_after_id)

        def drawn_from_nothing():
            browser = scene.game_menu.save_browser
            browser.ground_cache = None
            browser.list_base_cache.clear()
            browser.kept_pages.clear()
            scene.save_menu_source = scene.save_menu_frame = None
            scene.present_viewport()
            return window_photo(scene)

        slots = []
        with patch('pop2.save_slots.list_slots', side_effect=lambda *_: tuple(slots)), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            size = fit_menu_viewport(1400, 800)[0]
            self.press('F1')
            settle()
            photo, _, prepared = scene.spare_photos()[size]
            self.assertEqual(prepared.browser.mode, 'save')
            for minute, opening in enumerate(('from the warm-up', 'again, from the page left')):
                with self.subTest(opening=opening):
                    written.clear()
                    # Chosen a while after F1 opened: the game to save is captured at another time.
                    later = SimpleNamespace(now=lambda zone=None, minute=minute: datetime(2099, 1, 1, 0, minute,
                                                                                          tzinfo=zone))
                    with patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=AssertionError('a new photo')), \
                            patch.object(ImageTk.PhotoImage, 'paste', side_effect=AssertionError('all of it written')), \
                            patch.object(window_controls, 'put_patch', put_patch), \
                            patch('pop2.save_game.datetime', later):
                        scene.apply_game_action('save')
                    self.assertEqual(scene.game_menu.page, 'saves')
                    self.assertIs(scene.game_menu.save_browser, prepared.browser)
                    self.assertIs(scene.image_ref, photo)
                    self.assertEqual(written, [])
                    shown = window_photo(scene)
                    self.assertEqual(drawn_from_nothing(), shown)
                    photo, prepared = scene.image_ref, SimpleNamespace(browser=scene.game_menu.save_browser)
                    self.press('Escape')
                    self.assertEqual(scene.game_menu.page, 'menu')
            # Another save since: the page is drawn and shown as it is now.
            slots.append(SaveSlot(Path('other.pop2save'), 'Other', exists=True, level=2, date='Today', modified=1.0))
            scene.apply_game_action('save')
            self.assertIsNot(scene.game_menu.save_browser, prepared.browser)
            self.assertEqual(scene.game_menu.save_browser.slots, tuple(slots))
            shown = window_photo(scene)
            self.assertEqual(drawn_from_nothing(), shown)
            scene.close_game_menu()

    def test_f2_capture_works_during_intro_with_developer_tools_unavailable(self):
        scene = self.scene
        scene.start_intro()
        scene.render()
        intro = scene.intro
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            with patch.object(scene, "development_available", return_value=False):
                self.press("F2")
                self.assertEqual(scene.game_menu.page, "screenshots")
                expected = scene.screenshot_viewport.crop((1, 0, 511, 384)).convert("RGB")
                self.press("F8")
                files = list(Path(directory).glob("*.png"))
                self.assertEqual(len(files), 1)
                with Image.open(files[0]) as image:
                    self.assertEqual(image.tobytes(), expected.tobytes())
                self.assertTrue(scene.paused)
                self.assertIs(scene.intro, intro)
                self.assertIsNone(scene.dev_menu)
                self.press("F2")
                self.assertIsNone(scene.game_menu)
                self.assertFalse(scene.paused)

    def test_f2_hold_and_escape_close_restore_running_and_paused_states(self):
        scene = self.scene
        for paused in (False, True):
            with self.subTest(paused=paused):
                scene.set_paused(paused)
                event = self.event("F2")
                scene.dev_key_press(event)
                self.assertEqual(scene.game_menu.page, "screenshots")
                scene.dev_key_press(event)
                self.assertIsNotNone(scene.game_menu)
                self.assertTrue(scene.paused)
                scene.dev_key_release(event)
                self.press("Escape")
                self.assertIsNone(scene.game_menu)
                self.assertEqual(scene.paused, paused)

    def test_f8_notice_names_the_file_with_spaces_as_the_screenshots_page_does(self):
        # The font has no underscore: "PoP2_2026-11-17_18.15.37.png" read "PoP22026-11-1718.15.37.png".
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            path = scene.capture_screenshot()
            self.assertIn('_', path.name)
            self.assertEqual(scene.screenshot_toast, f"Saved screenshot as {path.name.replace('_', ' ')}")
            self.assertNotIn('_', scene.screenshot_toast)
            scene.clear_screenshot_toast()

    def test_filtered_shift_f8_defers_compression_without_a_shader_installation(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        scene.paused = False
        scene.display_filter = 'crt_arcade'
        scene.render()
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            self.press('F8', state=1)
            self.assertIsNotNone(scene.pending_png)
            self.assertEqual(list(Path(directory).iterdir()), [])
            self.press('F8')
            self.assertIsNone(scene.pending_png)
            captures = sorted(Path(directory).glob('*.png'))
            self.assertEqual(len(captures), 2)
            raw = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT)
            with Image.open(captures[0]) as filtered, Image.open(captures[1]) as clean:
                self.assertEqual(clean.size, (1020, 768))
                self.assertEqual(clean.convert('RGB'), raw.resize(clean.size, Image.Resampling.NEAREST).convert('RGB'))
                self.assertEqual(filtered.convert('RGB'),
                                 scene.display_renderer.render(raw, clean.size, 'crt_arcade').convert('RGB'))

    def test_shift_f8_preserves_visible_pause_menus_and_cutscene_overlay(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            for overlay in ('pause', 'menu', 'saves', 'screenshots', 'tools', 'intro'):
                with self.subTest(overlay=overlay):
                    if scene.game_menu is not None:
                        scene.close_game_menu(resume=True)
                    if scene.dev_menu is not None:
                        scene.close_dev_mode()
                    scene.clear_screenshot_toast()
                    scene.set_paused(False)
                    if overlay == 'pause':
                        scene.set_paused(True)
                    elif overlay in ('menu', 'saves', 'screenshots'):
                        if overlay == 'saves':
                            scene.apply_game_action('save')
                        else:
                            scene.open_game_menu(overlay)
                    elif overlay == 'tools':
                        scene.open_dev_mode()
                    else:
                        scene.start_intro()
                        scene.set_paused(True)
                    scene.render()
                    expected = scene.native_viewport.crop((1, 0, 511, 384)).convert('RGB')
                    clean = scene.screenshot_viewport.crop((1, 0, 511, 384)).convert('RGB')
                    self.assertNotEqual(expected.tobytes(), clean.tobytes())
                    menus = scene.game_menu, scene.dev_menu
                    position = scene.player_x, scene.action, scene.combat.world_frame
                    before = set(Path(directory).glob('*.png'))
                    self.assertEqual(self.press('F8', 0x1), 'break')
                    path, = set(Path(directory).glob('*.png')) - before
                    with Image.open(path) as image:
                        self.assertEqual(image.tobytes(), expected.tobytes())
                    self.assertTrue(scene.paused)
                    self.assertIs(scene.game_menu, menus[0])
                    self.assertIs(scene.dev_menu, menus[1])
                    self.assertEqual(position, (scene.player_x, scene.action, scene.combat.world_frame))
                    before.add(path)
                    self.press('F8')
                    path, = set(Path(directory).glob('*.png')) - before
                    with Image.open(path) as image:
                        self.assertEqual(image.tobytes(), clean.tobytes())

    def settle_screenshot_gallery(self):
        gallery = self.scene.game_menu.screenshot_gallery
        deadline = time.monotonic() + 5
        while gallery.reads.pending:
            pending = self.scene.screenshot_gallery_after_id
            if pending is not None:
                script, _kind = self.scene.root.tk.call('after', 'info', pending)
                self.scene.root.tk.call('after', 'cancel', pending)
                self.scene.root.tk.call(script)
            if time.monotonic() >= deadline:
                self.fail('Screenshot gallery did not settle')
            time.sleep(0.002)
        return gallery

    def displayed_screenshots(self):
        """The page as the window shows it: its photo, the delete button's own item over it
        and a dragged picture's item over both, in the canvas's order."""
        scene = self.scene
        image = ImageTk.getimage(scene.image_ref).convert('RGB')
        page = scene.canvas.coords(scene.canvas.find_all()[0])
        shown = [shown for shown in (getattr(scene, 'screenshot_lava', None), getattr(scene, 'screenshot_held', None))
                 if shown is not None]
        self.assertEqual([item for item in scene.canvas.find_all()[1:]], [shown[0] for shown in shown])
        for item, photo, *_rest in shown:
            x, y = scene.canvas.coords(item)
            image.paste(ImageTk.getimage(photo).convert('RGB'), (round(x - page[0]), round(y - page[1])))
        return image

    def expected_screenshots(self, fresh=False):
        """The whole page drawn at once, a dragged picture included; ``fresh`` draws it from
        scratch rather than over the page's cached surface."""
        scene = self.scene
        gallery = scene.game_menu.screenshot_gallery
        frame = scene.screenshot_gallery_frame[1]
        caches = gallery.surface_cache, gallery.modal_cache, gallery.backdrops
        if fresh:
            gallery.surface_cache, gallery.modal_cache, gallery.backdrops = {}, {}, {}
        try:
            return scene.draw_screenshot_notice(
                gallery.draw(scene.screenshot_gallery_source[2], scene.ui_font, visible=True), visible=True,
                uniform=bool(gallery.spread), inset=gallery.shift).convert('RGB') if frame is not None else None
        finally:
            gallery.surface_cache, gallery.modal_cache, gallery.backdrops = caches

    def test_screenshot_gallery_capture_selects_new_png_and_preserves_live_game(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            position = scene.player_x, scene.action, scene.combat.world_frame
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            self.assertEqual(gallery.entries, ())
            clean = scene.screenshot_viewport.crop((1, 0, 511, 384)).convert('RGB')
            with patch.object(scene, 'render', wraps=scene.render) as render:
                self.press('F8')
                self.assertIn('Saved screenshot', scene.screenshot_toast)
                scene.clear_screenshot_toast()
                render.assert_not_called()  # F2 shows the new PNG through its own scheduled refresh.
            self.settle_screenshot_gallery()
            self.assertEqual(len(gallery.entries), 1)
            with Image.open(gallery.entry.path) as image:
                self.assertEqual(image.tobytes(), clean.tobytes())
            gallery.include_ui = True
            expected = scene.draw_screenshot_notice(gallery.draw(scene.screenshot_viewport, scene.ui_font))
            expected = expected.crop((1, 0, 511, 384)).convert('RGB')
            scene.apply_game_action('gallery_capture')
            self.settle_screenshot_gallery()
            self.assertEqual(len(gallery.entries), 2)
            with Image.open(gallery.entry.path) as image:
                self.assertEqual(image.tobytes(), expected.tobytes())
            self.assertTrue(scene.paused)
            self.assertEqual(position, (scene.player_x, scene.action, scene.combat.world_frame))

    def test_gallery_capture_combines_menus_and_filter_without_changing_f8_presets(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        scene.display_filter, scene.integer_scaling = 'crt_arcade', True
        with TemporaryDirectory() as directory, patch.object(ScreenshotSettings, 'save'), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            if scene.display_renderer.unavailable:
                self.skipTest('No OpenGL 3.3 context')
            game = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT)
            clean = game.resize((1020, 768), Image.Resampling.NEAREST).convert('RGB')
            filtered = scene.display_renderer.render(game, clean.size, 'crt_arcade').convert('RGB')
            self.assertIsNotNone(ImageChops.difference(clean, filtered).getbbox())

            def capture(menus, effect, shortcut=False):
                if menus:
                    gallery.focus = 12
                    profile = 'crt_arcade' if effect else 'original'
                    source = scene.capture_menu_background(2, profile)
                    page = scene.draw_screenshot_notice(gallery.draw(source, scene.ui_font))
                    page = page.crop((2, 0, 1022, 768))
                    if effect:
                        page = scene.display_renderer.interface(page, profile, (0, 0), 768)
                    expected = page.convert('RGB')
                else:
                    expected = filtered if effect else clean
                if shortcut:
                    self.press('F8', state=int(menus))
                else:
                    gallery.focus = 12
                    scene.apply_game_action(gallery.key('Return'))
                self.settle_screenshot_gallery()
                with Image.open(gallery.entry.path) as png:
                    self.assertEqual(png.size, clean.size)
                    self.assertIsNone(ImageChops.difference(png, expected).getbbox(), (menus, effect, shortcut))
                self.assertEqual((scene.display_filter, scene.integer_scaling), ('crt_arcade', True))

            capture(False, False)
            scene.apply_game_action(gallery.click(*gallery.INCLUDE_FILTER[:2]))
            capture(False, True)
            scene.apply_game_action(gallery.click(*gallery.INCLUDE_UI[:2]))
            capture(True, True)
            capture(False, False, shortcut=True)
            scene.apply_game_action(gallery.click(*gallery.INCLUDE_FILTER[:2]))
            capture(True, False)
            capture(True, True, shortcut=True)
            self.press('F2')
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            self.assertEqual((gallery.include_ui, gallery.include_filter), (True, False))

    def test_gallery_folder_accepts_clipboard_paths_and_persists_only_on_confirmation(self):
        scene = self.scene
        with TemporaryDirectory() as directory, patch.object(ScreenshotSettings, 'save') as save:
            original = Path(directory)
            scene.screenshot_settings = ScreenshotSettings(original, 2)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            scene.choose_screenshot_folder()
            self.settle_screenshot_gallery()
            destination = original / 'Capturas de teste'
            scene.root.clipboard_clear()
            scene.root.clipboard_append(str(destination))
            self.press('a', 4)
            self.press('v', 4)
            self.assertEqual(gallery.draft, str(destination))
            self.assertEqual(scene.screenshot_settings.folder, original)
            save.assert_not_called()
            gallery.focus = 46
            scene.apply_game_action(gallery.activate())
            self.settle_screenshot_gallery()
            self.assertFalse(gallery.choosing)
            self.assertEqual(scene.screenshot_settings.folder, destination.resolve())
            save.assert_called_once_with()
            self.assertTrue(destination.is_dir())
            self.press('F2')
            self.assertTrue(gallery.reads.closed)
            self.assertIsNone(scene.screenshot_gallery_after_id)
            self.press('F2')
            self.assertEqual(scene.game_menu.screenshot_gallery.folder, destination.resolve())

    def test_gallery_folder_typing_reuses_tk_photo_and_never_redraws_gameplay(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 3)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            scene.choose_screenshot_folder()
            self.settle_screenshot_gallery()
            with patch.object(scene.canvas, 'winfo_width', return_value=3440), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1440):
                scene.redraw_screenshot_gallery()
                photo = scene.image_ref
                with patch.object(scene, 'render') as gameplay, patch.object(scene.canvas, 'itemconfigure') as configure:
                    for char in 'new path':
                        event = SimpleNamespace(keysym='space' if char == ' ' else char, char=char, state=0)
                        scene.dev_key_press(event)
                        scene.dev_key_release(event)
                        actual = self.displayed_screenshots()
                        self.assertEqual(actual.tobytes(), scene.screenshot_gallery_frame[1].convert('RGB').tobytes())
                    gameplay.assert_not_called()
                    configure.assert_not_called()
                self.assertIs(scene.image_ref, photo)
                self.assertTrue(gallery.choosing)

    def test_gallery_scroll_uploads_exact_pixels_without_gameplay_redraw(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(16):
                Image.new('RGB', (510, 384), (index * 15, 100, 200)).save(folder / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            for size in ((3440, 1440), (900, 1100)):
                with patch.object(scene.canvas, 'winfo_width', return_value=size[0]), \
                        patch.object(scene.canvas, 'winfo_height', return_value=size[1]):
                    scene.redraw_screenshot_gallery()
                    photo = scene.image_ref
                    with patch.object(scene, 'render') as gameplay:
                        for offset in (23.7, 108.1, 380.9, 0):
                            gallery.scroll = min(offset, gallery.max_scroll)
                            scene.redraw_screenshot_gallery()
                            scene.schedule_screenshot_gallery()
                            self.settle_screenshot_gallery()
                            actual = self.displayed_screenshots()
                            self.assertEqual(actual.tobytes(), scene.screenshot_gallery_frame[1].convert('RGB').tobytes())
                        # The delete button sits under the picture; a wide window's page puts it at its right edge.
                        delete = gallery.DELETE
                        gallery.hover((delete[0] + delete[2]) / 2, (delete[1] + delete[3]) / 2)
                        scene.redraw_screenshot_gallery()
                        actual = self.displayed_screenshots()
                        self.assertEqual(actual.tobytes(), scene.screenshot_gallery_frame[1].convert('RGB').tobytes())
                        gallery.scroll_target, gallery.velocity = gallery.scroll, 0
                        for _ in range(3):
                            before = actual
                            gallery.animate(1 / 12)
                            scene.redraw_screenshot_gallery()
                            actual = self.displayed_screenshots()
                            self.assertEqual(actual.tobytes(), scene.screenshot_gallery_frame[1].convert('RGB').tobytes())
                            changed = ImageChops.difference(before, actual).getbbox()
                            self.assertIsNotNone(changed)
                            # Only the animated lava in the delete button changes.
                            left, top, right, bottom = gallery.pixel_rect(delete, actual.size)
                            self.assertTrue(left - 2 <= changed[0] < changed[2] <= right + 3, (changed, left, right))
                            self.assertTrue(top - 2 <= changed[1] < changed[3] <= bottom + 3, (changed, top, bottom))
                        gameplay.assert_not_called()
                    self.assertIs(scene.image_ref, photo)

    def test_gallery_drag_drop_confirmation_and_burn_present_exact_pixels(self):
        scene = self.scene
        # Pixel checks advance burn frames explicitly; real setup/render time
        # must not consume the short animation before those checks begin.
        with TemporaryDirectory() as directory, \
                patch('pop2.window_controls.time.perf_counter', return_value=100.0):
            path = Path(directory) / 'drop.png'
            Image.new('RGB', (510, 384), '#ab3456').save(path)
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            game = scene.player_x, scene.action, scene.combat.world_frame
            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
                for size in ((3440, 1440), (900, 1100)):
                    with patch.object(scene.canvas, 'winfo_width', return_value=size[0]), \
                            patch.object(scene.canvas, 'winfo_height', return_value=size[1]):
                        scene.redraw_screenshot_gallery()
                        photo = scene.image_ref
                        scene.dev_click(SimpleNamespace(x=70, y=100, num=1))
                        delete = gallery.DELETE   # where this window's page draws it
                        drop = (delete[0] + delete[2]) // 2, (delete[1] + delete[3]) // 2
                        for x, y in ((72, 100), (250, 160), (400, 230), drop):
                            scene.dev_hover(SimpleNamespace(x=x, y=y))
                            # The window, the dragged picture's own item included, shows the whole page.
                            self.assertEqual(self.displayed_screenshots().tobytes(), self.expected_screenshots().tobytes())
                        # A step that only carries the picture moves its item and redraws nothing:
                        # redrawing the page for each step made dragging slow in a large window.
                        scene.dev_hover(SimpleNamespace(x=250, y=160))
                        item, held_photo = scene.screenshot_held[:2]
                        page = ImageTk.getimage(scene.image_ref).tobytes()
                        before = scene.canvas.coords(item)
                        with patch.object(gallery, 'draw', side_effect=AssertionError('Redrew the page')),                                 patch.object(scene.canvas, 'configure', side_effect=AssertionError('Configured the canvas')):
                            scene.dev_hover(SimpleNamespace(x=260, y=170))
                        self.assertNotEqual(scene.canvas.coords(item), before)
                        self.assertEqual(scene.screenshot_held[:2], (item, held_photo))
                        self.assertEqual(ImageTk.getimage(scene.image_ref).tobytes(), page)
                        self.assertEqual(self.displayed_screenshots().tobytes(), self.expected_screenshots().tobytes())
                        scene.dev_hover(SimpleNamespace(x=drop[0], y=drop[1]))
                        scene.dev_release(SimpleNamespace(x=drop[0], y=drop[1], num=1))
                        self.assertTrue(gallery.deleting)
                        self.assertEqual(gallery.focus, 60)
                        self.assertTrue(path.exists())
                        self.assertIsNone(scene.screenshot_held)                 # dropped: its item is gone
                        self.press('Escape')
                        self.assertFalse(gallery.deleting)
                        self.assertTrue(path.exists())
                        self.assertIs(scene.image_ref, photo)
                scene.dev_click(SimpleNamespace(x=70, y=100, num=1))
                scene.dev_hover(SimpleNamespace(x=453, y=286))
                scene.dev_release(SimpleNamespace(x=453, y=286, num=1))
                scene.dev_click(SimpleNamespace(x=330, y=238, num=1))
                self.settle_screenshot_gallery()
                self.assertFalse(path.exists())
                self.assertIsNotNone(gallery.burn_seconds)
                self.assertTrue(gallery.animation_running)
                for _ in range(round(gallery.BURN_SECONDS * 60) + 6):   # past the burn's end
                    gallery.animate(1 / 60)
                    scene.redraw_screenshot_gallery()
                    actual = self.displayed_screenshots()
                    self.assertEqual(actual.tobytes(), scene.screenshot_gallery_frame[1].convert('RGB').tobytes())
                self.assertFalse(gallery.overlay_active)
                self.assertEqual((scene.player_x, scene.action, scene.combat.world_frame), game)

    def test_a_burn_s_steps_each_last_a_twelfth_of_a_second(self):
        # Ticked 60 times a second, the burn showed its steps for 70 or 88 ms in turn and the
        # fire's sound up to a tick late; the window now waits for the burn's next step, the
        # lava's next frame or the sound, whichever comes first.
        scene = self.scene
        clock = [100.0]
        with TemporaryDirectory() as directory, \
                patch('pop2.window_controls.time.perf_counter', side_effect=lambda: clock[0]):
            for index in range(2):
                Image.new('RGB', (510, 384), (index * 90, 52, 86)).save(Path(directory) / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
                scene.dev_click(SimpleNamespace(x=70, y=100, num=1))
                scene.dev_hover(SimpleNamespace(x=453, y=286))
                scene.dev_release(SimpleNamespace(x=453, y=286, num=1))
                scene.dev_click(SimpleNamespace(x=330, y=238, num=1))
            self.settle_screenshot_gallery()   # deleted: the burn starts, its clock still at 0
            self.assertEqual(gallery.burn_seconds, 0)
            self.assertTrue(gallery.animation_running)
            pending = scene.screenshot_gallery_after_id
            if pending is not None:
                scene.root.after_cancel(pending)
                scene.screenshot_gallery_after_id = None
            timers, cues, steps = [], [], {}
            with patch.object(scene.root, 'after', side_effect=lambda delay, tick: timers.append((delay, tick)) or 'tick'), \
                    patch.object(scene, 'play_menu_sound', side_effect=lambda kind: cues.append(gallery.burn_seconds)):
                scene.schedule_screenshot_gallery()
                while timers and gallery.burn_seconds is not None:
                    delay, tick = timers.pop(0)
                    clock[0] += delay / 1000
                    tick()
                    if gallery.burn_seconds is not None:
                        steps.setdefault(math.floor(gallery.burn_seconds * 12 + 1e-9), clock[0])
            self.assertIsNone(gallery.burn_seconds)
            self.assertEqual(sorted(steps), list(range(12)))
            for step in range(2, 12):   # step 1 began on the clock's first frame, a share of a tick
                self.assertAlmostEqual(steps[step] - steps[step - 1], 1 / 12, delta=0.0011, msg=step)
            self.assertEqual(len(cues), 1)
            self.assertAlmostEqual(cues[0], gallery.burn_cue_seconds, delta=0.0011)

    def test_reaching_the_lava_with_a_picture_changes_only_the_lava_s_own_item(self):
        # Reaching or leaving the lava with a dragged picture drew the whole page again and
        # compared all of it (50-90 ms at 3440x1440); each of the lava's frames was copied
        # into the page's photo, and Tk then looked over all of that photo again.
        scene = self.scene
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(5):
                Image.new('RGB', (510, 384), (index * 40, 90, 160)).save(folder / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=3440), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1440):
                scene.redraw_screenshot_gallery()
                scene.dev_click(SimpleNamespace(x=70, y=100, num=1))
                scene.dev_hover(SimpleNamespace(x=300, y=200))
                delete = gallery.DELETE
                lava = SimpleNamespace(x=(delete[0] + delete[2]) / 2, y=(delete[1] + delete[3]) / 2)
                photo, page = scene.image_ref, ImageTk.getimage(scene.image_ref).tobytes()
                surfaces = list(gallery.surface_cache.values())
                shown = self.displayed_screenshots()
                for step, over in (('enter', True), ('tick', True), ('leave', False), ('tick', False)):
                    with self.subTest(step=step, over=over):
                        button = ImageTk.getimage(scene.screenshot_lava[1]).tobytes()
                        if step == 'tick':
                            gallery.animate(1 / 12)
                            scene.redraw_screenshot_gallery()
                        else:
                            scene.dev_hover(lava if over else SimpleNamespace(x=300, y=200))
                        self.assertEqual(gallery.hovered, 13 if over else None)
                        # The label and the fill come and go, the lava moves (under the held picture
                        # while it is over it): all of that in the button's own item.
                        self.assertNotEqual(ImageTk.getimage(scene.screenshot_lava[1]).tobytes(), button)
                        before, shown = shown, self.displayed_screenshots()
                        if step != 'tick':
                            self.assertNotEqual(shown.tobytes(), before.tobytes())
                        self.assertEqual(shown.tobytes(), self.expected_screenshots(fresh=True).tobytes())
                        # The page's photo is as it was, and its cached surface was not drawn again.
                        self.assertIs(scene.image_ref, photo)
                        self.assertEqual(ImageTk.getimage(scene.image_ref).tobytes(), page)
                        self.assertTrue(all(any(surface is kept for kept in gallery.surface_cache.values())
                                            for surface in surfaces))
                gallery.cancel_drag()
                scene.redraw_screenshot_gallery()
                self.assertIsNone(scene.screenshot_held)
                self.assertEqual(self.displayed_screenshots().tobytes(), self.expected_screenshots(fresh=True).tobytes())
            self.press('F2')
            self.assertIsNone(scene.screenshot_lava)   # closing the page takes its item away

    def test_the_delete_confirmation_compares_only_its_dialog_while_it_is_open(self):
        # Opening the confirmation compared the whole page, though a dialog darkens all of
        # it, and so did each pointer step over its buttons (16-20 ms at 3440x1440). Then a
        # step compared the dialog alone; now the dialog is drawn in place, and the window
        # looks only at the buttons drawn again.
        scene = self.scene
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(3):
                Image.new('RGB', (510, 384), (index * 60, 90, 160)).save(folder / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            compared = []
            difference = ImageChops.difference

            def counted(first, second):
                compared.append(first.size)
                return difference(first, second)

            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=3440), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1440), \
                    patch('pop2.window_controls.ImageChops.difference', side_effect=counted):
                scene.redraw_screenshot_gallery()
                photo = scene.image_ref
                compared.clear()
                self.press('Delete')
                self.assertTrue(gallery.deleting)
                self.assertEqual(compared, [])   # all of the page darkens: nothing to compare
                self.assertEqual(self.displayed_screenshots().tobytes(), self.expected_screenshots(fresh=True).tobytes())
                dialog = gallery.pixel_rect(gallery.dialog_rect, (3440, 1440))
                area = (dialog[2] - dialog[0] + 20) * (dialog[3] - dialog[1] + 20)
                cancel, confirm = gallery.CONFIRM_BUTTONS
                for x, y in (((cancel[0] + cancel[2]) / 2, 238), ((confirm[0] + confirm[2]) / 2, 238), (250, 150)):
                    compared.clear()
                    scene.dev_hover(SimpleNamespace(x=x + gallery.dialog_shift, y=y))
                    self.assertEqual(compared, [])
                    self.assertIsNotNone(gallery.redrawn)
                    self.assertTrue(all((box[2] - box[0]) * (box[3] - box[1]) * 8 <= area and dialog[0] <= box[0]
                                        and dialog[1] <= box[1] and box[2] <= dialog[2] + 1 and box[3] <= dialog[3] + 1
                                        for box, _before in gallery.redrawn), (gallery.redrawn, dialog))
                    self.assertEqual(self.displayed_screenshots().tobytes(),
                                     self.expected_screenshots(fresh=True).tobytes())
                self.press('Escape')
                self.assertFalse(gallery.deleting)
                self.assertEqual(self.displayed_screenshots().tobytes(), self.expected_screenshots(fresh=True).tobytes())
                self.assertIs(scene.image_ref, photo)

    def test_passing_over_the_screenshots_page_s_controls_draws_and_sends_only_what_changed(self):
        # The page's surface was kept for each focus: each control or picture the pointer
        # reached drew the whole page again and compared all of it (up to 45 ms at 3440x1440).
        # After that each step copied the window-sized surface (about 8 ms in all): the page
        # shown is now drawn over where the focus changed, and a picture's outline goes to
        # Tk as its four sides.
        from pop2 import menu_theme

        scene = self.scene
        self.addCleanup(menu_theme.use, menu_theme.current())
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(6):
                Image.new('RGB', (510, 384), (index * 40, 90, 160)).save(folder / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            copied = []
            copy = Image.Image.copy

            def counted(image):
                copied.append(image.size)
                return copy(image)

            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=3440), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1440):
                scene.redraw_screenshot_gallery()
                targets = {}
                for y in range(0, 384, 3):
                    for x in range(-200, 900, 4):
                        index = gallery.hit(x, y)
                        if index is not None and (index in (0, 1, 2, 3, 4, 5, 10, 11, 12, 15, 18) or 100 <= index < 103):
                            targets.setdefault(index, (x, y))
                self.assertEqual(set(targets), {0, 1, 2, 3, 4, 5, 10, 11, 12, 15, 18, 100, 101, 102})
                # From a picture to the controls and back, from one control to the next, from
                # a picture to the next.
                order = (100, 101, 15, 1, 4, 5, 102, 10, 18, 12, 101, 3, 0, 102, 100)
                route = [targets[index] for index in order] + [(250, 160)]
                frame = 3440 * 1440
                for theme in menu_theme.THEMES.values():
                    with self.subTest(theme=theme.name):
                        menu_theme.use(theme)
                        # A level's theme is chosen as the game is drawn, before the page opens:
                        # here the page is shown again from the start in this one.
                        for cache in (gallery.surface_cache, gallery.modal_cache, gallery.backdrops):
                            cache.clear()
                        scene.screenshot_gallery_frame = None
                        scene.redraw_screenshot_gallery()
                        photo, page = scene.image_ref, scene.screenshot_gallery_frame[1]
                        surfaces = [surface[0] for surface in gallery.surface_cache.values()]
                        for step, (x, y) in enumerate(route):
                            copied.clear()
                            with patch('pop2.window_controls.put_patch', wraps=put_patch) as sent, \
                                    patch.object(Image.Image, 'copy', counted):
                                scene.dev_hover(SimpleNamespace(x=x, y=y))
                            # No copy of the window-sized page (the game's resolution's is small).
                            self.assertFalse([size for size in copied if size[0] * size[1] * 4 > frame], (x, y))
                            sizes = [call.args[1].size for call in sent.call_args_list]
                            self.assertTrue(all(width * height * 40 < frame for width, height in sizes), (x, y, sizes))
                            if step and step < len(order) and min(order[step - 1], order[step]) >= 100:
                                # From a picture to another: only their outlines, by their sides.
                                self.assertTrue(sizes, (x, y))
                                self.assertTrue(all(min(size) <= 8 for size in sizes), (x, y, sizes))
                            self.assertEqual(self.displayed_screenshots().tobytes(),
                                             self.expected_screenshots(fresh=True).tobytes(), (x, y))
                            self.assertIs(scene.screenshot_gallery_frame[1], page)
                        self.assertIs(scene.image_ref, photo)
                        # The surface was not drawn again: only the list took the pictures' outlines.
                        self.assertTrue(all(any(surface is kept[0] for kept in gallery.surface_cache.values())
                                            for surface in surfaces))

    def test_the_screenshots_page_drawn_in_place_shows_what_a_fresh_drawing_shows(self):
        # The page shown is drawn over where its focus, list, delete button or label changed,
        # while no picture is held or burning; a held or burning picture draws the page as
        # before, after which the page drawn over is not the one shown.
        from pop2 import menu_theme

        scene = self.scene
        self.addCleanup(menu_theme.use, menu_theme.current())
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index in range(14):
                Image.new('RGB', (510, 384), (index * 17, 90, 160)).save(folder / f'{index:02}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()

            def check(label):
                in_place.append(gallery.redrawn is not None)   # a fresh drawing is a new picture
                self.assertEqual(self.displayed_screenshots().tobytes(),
                                 self.expected_screenshots(fresh=True).tobytes(), label)

            for width, height, theme in ((3440, 1440, 'spider'), (1020, 768, 'ruins')):
                in_place = []
                with self.subTest(window=(width, height), theme=theme), \
                        patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                        patch.object(scene.canvas, 'winfo_width', return_value=width), \
                        patch.object(scene.canvas, 'winfo_height', return_value=height):
                    menu_theme.use(menu_theme.THEMES[theme])
                    for cache in (gallery.surface_cache, gallery.modal_cache, gallery.backdrops):
                        cache.clear()
                    gallery.scroll = gallery.scroll_target = 0
                    scene.screenshot_gallery_frame = None
                    scene.redraw_screenshot_gallery()
                    self.settle_screenshot_gallery()
                    scene.redraw_screenshot_gallery()
                    photo = scene.image_ref
                    cells = {}
                    for y in range(84, 330, 4):
                        for x in range(30, 400, 6):
                            index = gallery.hit(x, y)
                            if index is not None and index >= 100:
                                cells.setdefault(index, (x, y))
                    cells = list(cells.values())
                    self.assertGreater(len(cells), 3)
                    delete = gallery.DELETE
                    lava = (delete[0] + delete[2]) / 2, (delete[1] + delete[3]) / 2
                    for x, y in cells[:3] + [lava, (250, 160), lava, cells[0]]:
                        scene.dev_hover(SimpleNamespace(x=x, y=y))
                        check(('hover', x, y, gallery.hovered))
                    scene.dev_hover(SimpleNamespace(x=lava[0], y=lava[1]))
                    for _ in range(3):   # the lava's frames under its label, then without it
                        gallery.animate(1 / 12)
                        scene.redraw_screenshot_gallery()
                        check(('lava', gallery.icon_frame))
                    scene.dev_hover(SimpleNamespace(x=cells[1][0], y=cells[1][1]))
                    gallery.animate(1 / 12)
                    scene.redraw_screenshot_gallery()
                    check('lava without its label')
                    self.assertTrue(gallery.wheel(1))
                    for _ in range(10):
                        gallery.animate(1 / 60)
                        scene.redraw_screenshot_gallery()
                        self.settle_screenshot_gallery()
                        scene.redraw_screenshot_gallery()
                        check(('scroll', gallery.scroll))
                    for x, y in cells[:3]:
                        scene.dev_hover(SimpleNamespace(x=x, y=y))
                        check(('scrolled hover', x, y))
                    # A picture held and let go where it was: the page is drawn as before.
                    scene.dev_click(SimpleNamespace(x=cells[2][0], y=cells[2][1], num=1))
                    scene.dev_hover(SimpleNamespace(x=250, y=160))
                    self.assertTrue(gallery.dragging)
                    scene.dev_hover(SimpleNamespace(x=cells[2][0], y=cells[2][1]))
                    scene.dev_release(SimpleNamespace(x=cells[2][0], y=cells[2][1], num=1))
                    self.assertFalse(gallery.overlay_active)
                    for x, y in (cells[0], (250, 160), cells[1], lava, cells[2]):
                        scene.dev_hover(SimpleNamespace(x=x, y=y))
                        check(('after the drag', x, y))
                    self.assertIs(scene.image_ref, photo)
                    # A picture dropped into the lava and burnt: then drawn in place again.
                    scene.dev_click(SimpleNamespace(x=cells[0][0], y=cells[0][1], num=1))
                    scene.dev_hover(SimpleNamespace(x=lava[0], y=lava[1]))
                    scene.dev_release(SimpleNamespace(x=lava[0], y=lava[1], num=1))
                    self.assertTrue(gallery.deleting)
                    confirm = gallery.CONFIRM_BUTTONS[1]
                    scene.dev_click(SimpleNamespace(x=(confirm[0] + confirm[2]) / 2 + gallery.dialog_shift,
                                                    y=238, num=1))
                    self.settle_screenshot_gallery()
                    self.assertIsNotNone(gallery.burn_seconds)
                    while gallery.burn_seconds is not None:
                        gallery.animate(1 / 36)
                        scene.redraw_screenshot_gallery()
                        self.settle_screenshot_gallery()
                    scene.redraw_screenshot_gallery()
                    check('burnt')
                    for x, y in (cells[1], lava, (250, 160), cells[0], cells[2]):
                        scene.dev_hover(SimpleNamespace(x=x, y=y))
                        check(('after the burn', x, y))
                    # All but the first frames after a new list or a burn were drawn in place.
                    self.assertGreater(sum(in_place), len(in_place) * 3 // 4, in_place)

    def test_the_screenshots_dialogs_drawn_in_place_redraw_only_what_the_pointer_lit(self):
        # The delete confirmation and the folder chooser are drawn over the page shown where
        # the pointer or the keys lit or left a button or a folder: neither the rest of the
        # dialog nor the darkened page under it is drawn again.
        from pop2 import menu_theme

        scene = self.scene
        self.addCleanup(menu_theme.use, menu_theme.current())
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for name in ('Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon', 'Zeta', 'Eta', 'Theta'):
                (folder / name).mkdir()
            for index in range(4):
                Image.new('RGB', (510, 384), (index * 40, 90, 160)).save(folder / f'{index:02}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()

            def check(label, lit=True):
                if lit:   # drawn over the same page, in no more than a button and two folders
                    self.assertIs(scene.screenshot_gallery_frame[1], page, label)
                    self.assertTrue(gallery.redrawn, label)
                    self.assertLessEqual(len(gallery.redrawn), 3, label)
                    for box, _before in gallery.redrawn:   # a button, or a folder's row, which is wide
                        self.assertLess(box[3] - box[1], height // 8, (label, box))
                        self.assertLess((box[2] - box[0]) * (box[3] - box[1]) * 20, width * height, (label, box))
                self.assertEqual(self.displayed_screenshots().tobytes(),
                                 self.expected_screenshots(fresh=True).tobytes(), label)

            def centre(rect):
                return SimpleNamespace(x=(rect[0] + rect[2]) / 2 + gallery.dialog_shift, y=(rect[1] + rect[3]) / 2)

            def row(index):
                return SimpleNamespace(x=200 + gallery.dialog_shift, y=gallery.FOLDER_LIST[1] + 20 * index + 10)

            for width, height, theme in ((3440, 1440, 'spider'), (1020, 768, 'ruins')):
                with self.subTest(window=(width, height), theme=theme), \
                        patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                        patch.object(scene.canvas, 'winfo_width', return_value=width), \
                        patch.object(scene.canvas, 'winfo_height', return_value=height):
                    menu_theme.use(menu_theme.THEMES[theme])
                    scene.screenshot_gallery_frame = None
                    scene.redraw_screenshot_gallery()
                    scene.schedule_screenshot_gallery()
                    self.settle_screenshot_gallery()
                    gallery.confirm_delete()
                    scene.redraw_screenshot_gallery()
                    self.settle_screenshot_gallery()
                    scene.redraw_screenshot_gallery()
                    page = scene.screenshot_gallery_frame[1]
                    check('confirmation opened', lit=False)
                    cancel, delete = gallery.CONFIRM_BUTTONS
                    for name, event in (('delete', centre(delete)), ('cancel', centre(cancel)),
                                        ('delete again', centre(delete))):
                        scene.dev_hover(event)
                        check(name)
                    gallery.key('Escape')
                    scene.redraw_screenshot_gallery()
                    self.assertFalse(gallery.deleting)
                    gallery.choose_folder()
                    scene.redraw_screenshot_gallery()
                    scene.schedule_screenshot_gallery()
                    for _ in range(200):   # the folders read, then shown
                        self.settle_screenshot_gallery()
                        pending = scene.screenshot_gallery_after_id
                        if gallery.folders or pending is None:
                            break
                        script, _kind = scene.root.tk.call('after', 'info', pending)
                        scene.root.tk.call('after', 'cancel', pending)
                        scene.root.tk.call(script)
                        time.sleep(0.005)
                    self.assertEqual(len(gallery.folders), 8)
                    scene.redraw_screenshot_gallery()
                    page = scene.screenshot_gallery_frame[1]
                    check('chooser opened', lit=False)
                    use, up = gallery.FOLDER_BUTTONS[1], gallery.FOLDER_TOOLS[2]
                    for name, event in (('first folder', row(0)), ('second folder', row(1)), ('Use folder', centre(use)),
                                        ('Up', centre(up)), ('third folder', row(2))):
                        scene.dev_hover(event)
                        check(name)
                    gallery.key('Escape')
                    scene.redraw_screenshot_gallery()
                    scene.schedule_screenshot_gallery()
                    self.settle_screenshot_gallery()
                    self.assertFalse(gallery.choosing)

    def test_gallery_drag_escape_leave_and_close_cancel_without_deleting(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'keep.png'
            Image.new('RGB', (510, 384), 'red').save(path)
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
                for cancellation in ('Escape', 'leave', 'F2'):
                    scene.dev_click(SimpleNamespace(x=70, y=100, num=1))
                    scene.dev_hover(SimpleNamespace(x=300, y=180))
                    self.assertTrue(gallery.dragging)
                    if cancellation == 'leave':
                        scene.dev_pointer_leave(SimpleNamespace())
                    else:
                        self.press(cancellation)
                    self.assertIsNone(gallery.drag_target)
                    self.assertFalse(gallery.dragging)
                    self.assertEqual(str(scene.root.cget('cursor')), '')
                    self.assertTrue(path.exists())
                    if cancellation == 'Escape':
                        self.assertIsNotNone(scene.game_menu)
            self.assertIsNone(scene.game_menu)
            self.assertIsNone(scene.screenshot_gallery_after_id)

    def test_gallery_restores_original_f8_hint_below_panel_and_hides_it_in_dialogs(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            plain = gallery.draw(scene.screenshot_viewport, scene.ui_font)
            hint = scene.draw_screenshot_notice(plain.copy())
            bounds = ImageChops.difference(plain.convert('RGB'), hint.convert('RGB')).getbbox()
            self.assertIsNotNone(bounds)
            self.assertGreater(bounds[1], gallery.PANEL[3])
            # Three units lower than it was (bottom 357), clear of the themed frame, still above the health strip.
            self.assertEqual(bounds[3], 360)
            for modal in ('choosing', 'deleting'):
                setattr(gallery, modal, True)
                self.assertIs(scene.draw_screenshot_notice(plain), plain)
                setattr(gallery, modal, False)

    def test_holding_escape_cannot_cancel_folder_picker_and_close_gallery_together(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            scene.choose_screenshot_folder()
            gallery = scene.game_menu.screenshot_gallery
            event = self.event('Escape')
            scene.dev_key_press(event)
            self.assertFalse(gallery.choosing)
            scene.dev_key_press(event)
            self.assertIsNotNone(scene.game_menu)
            scene.dev_key_release(event)
            self.press('Escape')
            self.assertIsNone(scene.game_menu)

    def test_shift_f8_gallery_and_folder_picker_use_output_resolution_at_every_scale(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            for choosing in (False, True):
                if choosing:
                    scene.choose_screenshot_folder()
                    self.settle_screenshot_gallery()
                for scale in (1, 2, 3, 4):
                    with self.subTest(choosing=choosing, scale=scale):
                        scene.screenshot_settings.scale = scale
                        source = scene.screenshot_viewport.resize((512 * scale, 384 * scale), Image.Resampling.NEAREST)
                        expected = scene.draw_screenshot_notice(gallery.draw(source, scene.ui_font))
                        expected = expected.crop((scale, 0, 511 * scale, 384 * scale)).convert('RGB')
                        path = scene.capture_screenshot(include_ui=True)
                        with Image.open(path) as image:
                            self.assertEqual(image.tobytes(), expected.tobytes())
                        self.assertTrue(scene.paused)

    def test_save_browser_presentation_keeps_source_detail_at_fitted_window_resolution(self):
        scene = self.scene
        # Embedded previews in a user's saves may differ from a fresh render.
        with patch('pop2.save_slots.list_slots', return_value=()):
            scene.apply_game_action('save')
        browser = scene.game_menu.save_browser
        preview = browser.preview_provider(browser.detail)
        self.assertEqual(preview.size, (510, 365))
        for width, height in ((1020, 768), (1920, 1080), (3440, 1440), (800, 900)):
            with self.subTest(window=(width, height)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=width), \
                    patch.object(scene.canvas, 'winfo_height', return_value=height), \
                    patch('pop2.window_controls.ImageTk.PhotoImage', wraps=ImageTk.PhotoImage):
                scene.present_viewport()
                frame = scene.save_menu_frame[1].convert('RGBA')
                size, _origin = fit_viewport(width, height)
                # Windows wide enough get the wide page, which fills them
                # (docs/MENU_THEMES.md, "Wide windows"); the others keep the fitted 4:3 page.
                wide = width * 384 / height - 510 >= browser.WIDE_FROM
                self.assertEqual(bool(browser.spread), wide)
                self.assertEqual(frame.size, (width, height) if wide else size)
                left, top, right, bottom = browser.PREVIEW
                rect = browser.pixel_rect((left + 1, top + 1, right - 1, bottom - 1), frame.size)
                if not wide:
                    sx, sy = size[0] / 510, size[1] / 384
                    self.assertEqual(rect, (round(left * sx), round((top + 1) * sy),
                                            round((right - 2) * sx), round((bottom - 1) * sy)))
                expected = preview.resize((rect[2] - rect[0], rect[3] - rect[1]), Image.Resampling.NEAREST)
                self.assertEqual(frame.crop(rect).convert('RGB').tobytes(), expected.tobytes())
                if not wide:
                    old = scene.native_viewport.crop((1, 0, 511, 384)).resize(size, Image.Resampling.NEAREST)
                    self.assertNotEqual(frame.crop(rect).tobytes(), old.crop(rect).tobytes())
                self.assertEqual(frame.getpixel(browser.pixel_rect(browser.PANEL, frame.size)[:2]),
                                 (133, 133, 133, 255))

    def test_wide_save_page_answers_the_pointer_where_it_is_drawn(self):
        scene = self.scene
        with patch('pop2.save_slots.list_slots', return_value=()):
            scene.apply_game_action('save')
        browser = scene.game_menu.save_browser
        for width, height in ((1920, 1080), (2560, 1080), (1434, 1080), (1920, 1200)):
            with self.subTest(window=(width, height)),                     patch.object(scene.canvas, 'winfo_width', return_value=width),                     patch.object(scene.canvas, 'winfo_height', return_value=height):
                scene.present_viewport()
                frame = scene.save_menu_frame[1]
                origin = ((width - frame.width) // 2, (height - frame.height) // 2)
                for index, rect in zip((28, 26, 27, 29), browser.footer_rects):
                    left, top, right, bottom = browser.pixel_rect(rect, frame.size)
                    for x, y in ((left + 3, top + 3), (right - 3, bottom - 3)):
                        point = scene.dev_pointer(SimpleNamespace(x=origin[0] + x, y=origin[1] + y))
                        self.assertEqual(browser.hit(*point), index)

    def test_double_click_on_a_save_resumes_it_without_the_load_button(self):
        from pop2.save_game import capture, write_save

        scene = self.scene
        scene.copy_verified = True
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            path = folder / 'journey.pop2save'
            scene.load_level(2)
            write_save(path, capture(scene.game))
            scene.load_level(1)
            scene.root.update_idletasks()
            scene.canvas.winfo_id()
            with patch('pop2.save_slots.SAVE_DIRECTORY', folder), \
                    patch.object(scene.canvas, 'winfo_width', return_value=1920), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1080):
                scene.apply_game_action('open')
                browser = scene.game_menu.save_browser
                frame = scene.save_menu_frame[1]
                self.assertEqual(frame.size, (1920, 1080))
                left, top, right, bottom = browser.pixel_rect(browser.row_rect(0), frame.size)
                point = dict(x=(left + right) // 2, y=(top + bottom) // 2)
                scene.canvas.event_generate('<ButtonPress-1>', time=1000, **point)
                scene.canvas.event_generate('<ButtonRelease-1>', time=1020, **point)
                self.assertIs(scene.game_menu.save_browser, browser)
                self.assertIsNone(browser.confirmation)
                scene.canvas.event_generate('<ButtonPress-1>', time=1100, **point)
                self.assertIs(scene.game_menu.save_browser, browser)
                scene.canvas.event_generate('<ButtonRelease-1>', time=1120, **point)
                self.assertIsNone(scene.game_menu, scene.status.get())
                self.assertFalse(scene.paused)
                self.assertEqual(scene.active_save_path, path)
                self.assertEqual(scene.game.level.number, 2)

    def test_dragging_a_save_on_the_page_keeps_the_new_order(self):
        import json
        import os
        from pop2.save_slots import ORDER_FILE, list_slots

        scene = self.scene
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            for index, name in enumerate(('a', 'b', 'c')):
                (folder / f'{name}.pop2save').write_text(json.dumps({
                    'format': 'pop2-macintosh-native-save', 'version': 2, 'level': 3, 'name': name,
                    'resume': {'checkpoint': None, 'max_life': 3}}))
                os.utime(folder / f'{name}.pop2save', (1000 + index, 1000 + index))
            with patch('pop2.save_slots.SAVE_DIRECTORY', folder), \
                    patch.object(scene.canvas, 'winfo_width', return_value=1920), \
                    patch.object(scene.canvas, 'winfo_height', return_value=1080):
                scene.apply_game_action('open')
                browser = scene.game_menu.save_browser
                browser.slots = list_slots(folder)
                scene.redraw_save_menu()
                self.assertEqual([slot.name for slot in browser.slots], ['c', 'b', 'a'])
                frame = scene.save_menu_frame[1]
                origin = ((1920 - frame.width) // 2, (1080 - frame.height) // 2)

                def at(x, y):   # page units to a window event
                    left, top, _, _ = browser.pixel_rect((x, y, x, y), frame.size)
                    return SimpleNamespace(x=origin[0] + left, y=origin[1] + top, num=1)

                rect = browser.row_rect(0)
                x, y = rect[0] + 30, rect[1] + 10
                scene.dev_click(at(x, y))
                for step in range(1, 12):
                    scene.dev_hover(at(x, y + step * 8))
                    actual = ImageTk.getimage(scene.image_ref).convert('RGB')
                    self.assertEqual(actual.tobytes(), scene.save_menu_frame[1].convert('RGB').tobytes())
                self.assertTrue(browser.moving)
                scene.dev_release(at(x, y + 88))
                self.assertFalse(browser.moving)
                self.assertEqual([slot.name for slot in browser.slots], ['b', 'a', 'c'])
                self.assertEqual(json.loads((folder / ORDER_FILE).read_text()),
                                 ['b.pop2save', 'a.pop2save', 'c.pop2save'])
                self.assertEqual(browser.entry.name, 'c')
                scene.dev_click(at(x, browser.row_rect(0)[1] + 10))   # a click selects, moves nothing
                scene.dev_release(at(x, browser.row_rect(0)[1] + 10))
                self.assertEqual(browser.entry.name, 'b')
                self.assertEqual([slot.name for slot in list_slots(folder)], ['b', 'a', 'c'])

    def test_wide_screenshots_page_answers_the_pointer_where_it_is_drawn(self):
        scene = self.scene
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            Image.new('RGB', (510, 384), '#ab3456').save(Path(directory) / 'one.png')
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            hint = scene.ui_font.text('Take Screenshots with F8', (253, 255, 168, 255))
            for width, height in ((1920, 1080), (2560, 1080), (1434, 1080), (1920, 1200)):
                with self.subTest(window=(width, height)), \
                        patch.object(scene.canvas, 'winfo_width', return_value=width), \
                        patch.object(scene.canvas, 'winfo_height', return_value=height):
                    scene.present_viewport()
                    frame = scene.screenshot_gallery_frame[1].convert('RGB')
                    wide = width * 384 / height - 510 >= 136
                    self.assertEqual(bool(gallery.spread), wide)
                    self.assertEqual(frame.size, (width, height) if wide else fit_viewport(width, height)[0])
                    origin = ((width - frame.width) // 2, (height - frame.height) // 2)
                    for index, rect in ((10, gallery.FOOTER[0]), (12, gallery.FOOTER[2]), (18, gallery.OPEN_FOLDER),
                                        (13, gallery.DELETE), (15, gallery.REFRESH)):
                        left, top, right, bottom = gallery.pixel_rect(rect, frame.size)
                        for x, y in ((left + 3, top + 3), (right - 3, bottom - 3)):
                            point = scene.dev_pointer(SimpleNamespace(x=origin[0] + x, y=origin[1] + y))
                            self.assertEqual(gallery.hit(*point), index)
                    # The hint keeps to the page's right edge, 12 units past the panel as on
                    # the classic page, under it.
                    sy = frame.height / 384
                    plain = gallery.draw(scene.screenshot_gallery_source[2], scene.ui_font, visible=True)
                    ink = ImageChops.difference(frame, plain.convert('RGB')).getbbox()
                    self.assertIsNotNone(ink)
                    hint_right = gallery.pixel_rect((0, 0, gallery.PANEL[2] + 12, 0), frame.size)[2]
                    self.assertAlmostEqual(ink[2], hint_right, delta=round(2 * sy) + 2)
                    self.assertGreater(ink[2] - ink[0], hint.width * sy * 0.8)
                    self.assertGreater(ink[1], gallery.pixel_rect(gallery.PANEL, frame.size)[3])

    def test_controls_page_stays_the_classic_page_in_wide_windows(self):
        # Its keyboard and controller cannot grow, so a wide window gains it nothing
        # (docs/MENU_THEMES.md, "Wide windows"): it is fitted like the game's picture.
        scene = self.scene
        scene.open_controls_page()
        page = scene.game_menu.controls_page
        for width, height in ((1920, 1080), (2560, 1080), (1434, 1080)):
            with self.subTest(window=(width, height)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=width), \
                    patch.object(scene.canvas, 'winfo_height', return_value=height):
                scene.present_viewport()
                frame = ImageTk.getimage(scene.image_ref).convert('RGB')
                size, origin = fit_viewport(width, height)
                expected = scene.native_viewport.crop((1, 0, 511, 384)).resize(size, Image.Resampling.NEAREST)
                self.assertEqual(frame.tobytes(), expected.convert('RGB').tobytes())
                for device in ('keyboard', 'controller'):
                    page.device = device
                    for index, control in enumerate(page.controls()):
                        left, top, right, bottom = page.control_rect(control)
                        x, y = (left + right) / 2, (top + bottom) / 2
                        pixel = origin[0] + (x - 1) * size[0] / 510, origin[1] + y * size[1] / 384
                        point = scene.dev_pointer(SimpleNamespace(x=pixel[0], y=pixel[1]))
                        self.assertEqual(page.hit(*point), index, (device, control))
                page.device = 'keyboard'

    def test_passing_over_options_drawn_at_the_game_s_resolution_sends_only_what_changed(self):
        # Each option the pointer reached on the game menu, its options or its controls made
        # a new photo of the whole window, which Tk then painted again in full: about 35 ms
        # at 3440x1440, against 19 ms in a small window.
        scene = self.scene
        for width, height in ((3440, 1440), (1020, 768), (800, 900)):
            size, _origin = fit_viewport(width, height)
            with self.subTest(window=(width, height)), \
                    patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                    patch.object(scene.canvas, 'winfo_width', return_value=width), \
                    patch.object(scene.canvas, 'winfo_height', return_value=height):
                if scene.game_menu is not None:
                    scene.close_game_menu()
                self.press('F1')
                menu = scene.game_menu
                for page in ('menu', 'options', 'sound', 'controls'):
                    if page == 'controls':
                        scene.open_controls_page()
                    else:
                        menu.page, menu.focus = page, 0
                    points = [(x, y) for y in range(8, 384, 6) for x in range(8, 512, 12) if menu.hover(x, y)]
                    self.assertGreater(len(points), 3, page)
                    scene.render()
                    photo = scene.image_ref
                    with patch('pop2.window_controls.put_patch', wraps=put_patch) as made:
                        for x, y in points[::max(1, len(points) // 10)] + [(-1, -1)]:
                            scene.dev_hover(SimpleNamespace(x=x, y=y))
                            shown = ImageTk.getimage(scene.image_ref).convert('RGB')
                            expected = scene.native_viewport.crop((1, 0, 511, 384)).resize(size, Image.Resampling.NEAREST)
                            self.assertEqual(shown.tobytes(), expected.convert('RGB').tobytes(), (page, x, y))
                    self.assertIs(scene.image_ref, photo)
                    sent = [call.args[1].shape[1::-1] for call in made.call_args_list]
                    self.assertTrue(sent, page)
                    self.assertTrue(all(w * h * 8 < size[0] * size[1] for w, h in sent), (page, sent))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows bitmap presentation')
    def test_mapped_native_filtered_menus_reuse_the_game_bitmap_and_match_the_photo(self):
        from pop2.bitmap_presenter import CanvasBitmap

        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        scene.display_filter, scene.integer_scaling = 'crt_mac', False
        with (patch.object(scene.canvas, 'winfo_width', return_value=1440),
              patch.object(scene.canvas, 'winfo_height', return_value=901),
              patch.object(scene.canvas, 'winfo_ismapped', return_value=True),
              patch.object(scene, 'fullscreen', True), patch.object(CanvasBitmap, 'redraw')):
            scene.render()
            bitmap = scene.bitmap_presenter
            size, position = fit_viewport(1440, 901)
            stride = (size[0] * 3 + 3) & ~3
            for page, profile in [('menu', 'crt_mac'), ('options', 'crt_arcade'),
                                  ('display', 'sharp'), ('sound', 'crt_mac')]:
                scene.display_filter = profile
                scene.open_game_menu(page)
                for focus in (0, 1):
                    scene.game_menu.focus = focus
                    scene.redraw_menu()
                    self.assertIs(scene.bitmap_presenter, bitmap)
                    self.assertIsNone(scene.image_ref)
                    self.assertEqual(bitmap.position, position)
                    actual = Image.frombytes('RGB', size, bitmap.bitmap.tobytes(), 'raw', 'BGR', stride, -1)
                    expected = scene.display_renderer.render(scene.native_viewport.crop(VISIBLE_VIEWPORT),
                                                             size, profile)
                    self.assertEqual(actual.tobytes(), expected.convert('RGB').tobytes())
            scene.display_filter = 'original'
            scene.redraw_menu()
            self.assertIsNone(scene.bitmap_presenter)
            self.assertIsNotNone(scene.image_ref)
            scene.display_filter = 'crt_mac'
            scene.open_game_menu('screenshots')
            self.assertIsNone(scene.bitmap_presenter)
            self.assertIsNotNone(scene.image_ref)

    def test_filtered_menu_patches_match_fresh_frames_across_profile_changes(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        with patch.object(scene.canvas, 'winfo_width', return_value=1440), \
                patch.object(scene.canvas, 'winfo_height', return_value=901):
            scene.open_game_menu('options')
            size = fit_viewport(1440, 901)[0]
            for profile in ('crt_mac', 'sharp', 'crt_arcade', 'original'):
                scene.display_filter = profile
                scene.redraw_menu()
                photo = scene.image_ref
                for focus in (2, 3, 7):
                    scene.game_menu.focus = focus
                    scene.redraw_menu()
                    source = scene.native_viewport.crop(VISIBLE_VIEWPORT)
                    expected = scene.display_renderer.render(source, size, profile)
                    self.assertIs(scene.image_ref, photo)
                    self.assertEqual(window_photo(scene), expected.convert('RGB').tobytes(), (profile, focus))

    def test_passing_over_a_menu_draws_it_over_the_paused_game_without_drawing_the_game(self):
        # Each option the pointer or the keys reached, and each page the menu led to, drew the
        # whole game again under the menu: about 5 ms of every step, whatever the window's size.
        scene = self.scene

        def shown():
            return ImageTk.getimage(scene.image_ref).convert('RGB').tobytes()

        with patch.object(scene, 'dev_pointer', side_effect=lambda event: (event.x, event.y)), \
                patch.object(scene.canvas, 'winfo_width', return_value=1020), \
                patch.object(scene.canvas, 'winfo_height', return_value=768):
            self.press('F1')
            menu = scene.game_menu
            for page in ('menu', 'options', 'controls'):
                with self.subTest(page=page):
                    if page == 'controls':
                        scene.open_controls_page()
                    elif page == 'options':
                        # Led to from the menu: the game under it is not drawn either.
                        with patch.object(scene, 'render', side_effect=AssertionError('the game was drawn')):
                            scene.apply_game_action('options')
                        self.assertEqual(menu.page, 'options')
                        drawn = shown()
                        scene.render()
                        self.assertEqual(shown(), drawn)
                    points = [(x, y) for y in range(8, 384, 6) for x in range(8, 512, 12) if menu.hover(x, y)]
                    self.assertGreater(len(points), 3)
                    scene.render()
                    steps = [('pointer', point) for point in points[::max(1, len(points) // 8)]]
                    steps += [('key', 'Down'), ('key', 'Down'), ('key', 'Up')]
                    for kind, step in steps:
                        # Nor are the page's ground (the veil and the panel) and the keyboard
                        # drawn again: they took most of the menu's own drawing. (A key held lights
                        # alone over the keyboard kept, and goes out once the window is idle.)
                        with patch.object(scene, 'render', side_effect=AssertionError('the game was drawn')),                                 patch('pop2.menu_theme.panel', side_effect=AssertionError('the ground was drawn')),                                 patch('pop2.controls_page.keyboard_case', side_effect=AssertionError('the keyboard was drawn')):
                            if kind == 'pointer':
                                scene.dev_hover(SimpleNamespace(x=step[0], y=step[1]))
                            else:
                                self.press(step)
                            scene.root.update_idletasks()
                        drawn = shown()
                        # The same as the whole window drawn again, game and all.
                        scene.render()
                        self.assertEqual(shown(), drawn, (kind, step))

    def test_the_font_draws_each_line_once_and_gives_each_caller_its_own_picture(self):
        # A menu page drew each of its labels letter by letter again for each option the
        # pointer reached: most of its drawing.
        font = self.scene.ui_font
        first = font.text('Options', (238, 238, 238, 255))
        reference = first.tobytes()
        first.paste((255, 0, 0, 255), (0, 0, first.width, first.height))   # a caller may change its own
        with patch.object(type(font), 'draw_line', side_effect=AssertionError('drawn again')):
            again = font.text('Options', (238, 238, 238, 255))
        self.assertIsNot(again, first)
        self.assertEqual(again.tobytes(), reference)
        self.assertEqual(again.tobytes(), font.draw_line('Options', (238, 238, 238, 255)).tobytes())
        self.assertNotEqual(font.text('Options', '#f4d873').tobytes(), reference)   # another colour
        for index in range(font.KEPT_LINES + 10):
            font.text(str(index))
        self.assertLessEqual(len(font.drawn), font.KEPT_LINES)

    def test_a_menu_s_game_picture_is_drawn_again_once_it_may_have_changed(self):
        scene = self.scene

        def shown():
            return ImageTk.getimage(scene.image_ref).convert('RGB').tobytes()

        self.press('F1')
        menu = scene.game_menu
        points = [(x, y) for y in range(8, 384, 6) for x in range(8, 512, 12) if menu.hover(x, y)]
        kept = scene.kept_menu_underlay()
        self.assertIsNotNone(kept)
        # What changes the game draws it again, and the menu then passes over the new picture.
        scene.player_x += 40
        scene.render()
        self.assertIsNot(scene.kept_menu_underlay(), kept)
        with patch.object(scene, 'render', side_effect=AssertionError('the game was drawn')):
            scene.dev_hover(SimpleNamespace(x=-1, y=-1))
            for x, y in points[:3]:
                with patch.object(scene, 'dev_pointer', return_value=(x, y)):
                    scene.dev_hover(SimpleNamespace(x=x, y=y))
        drawn = shown()
        scene.render()
        self.assertEqual(shown(), drawn)
        # Another picture shown since (a cutscene played from the menu), a game that runs or a
        # closed menu: the game is drawn again.
        for change, undo in ((lambda: setattr(scene, 'screenshot_viewport', scene.screenshot_viewport.copy()), None),
                             (lambda: setattr(scene, 'paused', False), lambda: setattr(scene, 'paused', True)),
                             (lambda: setattr(scene, 'cutscene_replay', object()),
                              lambda: setattr(scene, 'cutscene_replay', None))):
            scene.render()
            change()
            self.assertIsNone(scene.kept_menu_underlay())
            with patch.object(scene, 'render') as render:
                scene.redraw_menu()
            render.assert_called_once_with()
            if undo is not None:
                undo()
        scene.close_game_menu()
        self.assertIsNone(scene.kept_menu_underlay())

    def test_f3_over_the_restart_prompt_shows_the_same_picture_when_the_pointer_moves(self):
        # The tools were drawn again over the captures' picture, which keeps the prompt to
        # restart that the window does not show under a menu.
        scene = self.scene

        def shown():
            return ImageTk.getimage(scene.image_ref).convert('RGB').tobytes()

        scene.death.prompt_visible = True
        self.press('F3')
        menu = scene.dev_menu
        self.assertIsNotNone(menu)
        scene.render()
        points = [(x, y) for y in range(8, 384, 4) for x in range(8, 512, 8) if menu.hit(x, y) is not None]
        self.assertTrue(points)
        for x, y in points[::max(1, len(points) // 6)] + [(-1, -1)]:
            with patch.object(scene, 'render', side_effect=AssertionError('the game was drawn')), \
                    patch.object(scene, 'dev_pointer', return_value=(x, y)):
                scene.dev_hover(SimpleNamespace(x=x, y=y))
                scene.redraw_dev_menu()
            drawn = shown()
            scene.render()
            self.assertEqual(shown(), drawn, (x, y))

    def test_save_dialog_and_scroll_update_pixels_without_redrawing_gameplay(self):
        scene = self.scene
        scene.apply_game_action('save')
        browser = scene.game_menu.save_browser
        with patch.object(scene.canvas, 'winfo_width', return_value=3440), \
                patch.object(scene.canvas, 'winfo_height', return_value=1440):
            scene.present_viewport()
            photo = scene.image_ref
            clean = scene.screenshot_viewport
            position = scene.player_x, scene.action, scene.combat.world_frame
            browser.edit_name('create')
            scene.apply_game_action('changed')
            with patch.object(scene, 'render') as gameplay_render, \
                    patch.object(scene.canvas, 'itemconfigure') as configure:
                for character in 'Cavern run':
                    browser.edit_text(character, character)
                    scene.apply_game_action('changed')
                    actual = ImageTk.getimage(scene.image_ref).convert('RGB')
                    self.assertEqual(actual.tobytes(), scene.save_menu_frame[1].convert('RGB').tobytes())
                browser.key('Escape')
                browser.slots = browser.slots * 20
                scene.redraw_save_menu()
                browser.wheel(3)
                for _ in range(8):
                    browser.animate(1 / 120)
                    scene.redraw_save_menu()
                    actual = ImageTk.getimage(scene.image_ref).convert('RGB')
                    self.assertEqual(actual.tobytes(), scene.save_menu_frame[1].convert('RGB').tobytes())
                gameplay_render.assert_not_called()
                configure.assert_not_called()
            self.assertIs(scene.image_ref, photo)
            self.assertIs(scene.screenshot_viewport, clean)
            self.assertEqual(position, (scene.player_x, scene.action, scene.combat.world_frame))

    def test_shift_f8_saves_refined_browser_and_confirmations_at_selected_scale(self):
        scene = self.scene
        scene.apply_game_action('save')
        browser = scene.game_menu.save_browser
        with TemporaryDirectory() as directory:
            for confirmation in (None, 'save', 'load', 'delete'):
                for scale in (1, 2, 3, 4):
                    with self.subTest(confirmation=confirmation, scale=scale):
                        scene.clear_screenshot_toast()
                        browser.confirmation = confirmation
                        scene.screenshot_settings = ScreenshotSettings(Path(directory), scale)
                        scene.render()
                        source = scene.screenshot_viewport.resize((512 * scale, 384 * scale), Image.Resampling.NEAREST)
                        expected = browser.draw(source, scene.ui_font).crop((scale, 0, 511 * scale, 384 * scale)).convert('RGB')
                        path = scene.capture_screenshot(include_ui=True)
                        with Image.open(path) as image:
                            self.assertEqual(image.size, (510 * scale, 384 * scale))
                            self.assertEqual(image.tobytes(), expected.tobytes())
                        self.assertEqual(browser.confirmation, confirmation)
                        self.assertTrue(scene.paused)

    def test_alt_n_never_restarts_until_explicit_confirmation(self):
        scene = self.scene
        scene.jump_to_screen("Room 9")
        checkpoint = scene.checkpoint
        before = (scene.room_id, scene.player_x, scene.action)
        self.press("n", 0x20000)
        self.assertEqual(scene.game_menu.page, "confirm")
        self.assertEqual(scene.game_menu.focus, 0)
        self.press("Return")
        self.assertIsNone(scene.game_menu)
        self.assertEqual(before, (scene.room_id, scene.player_x, scene.action))
        self.assertIs(scene.checkpoint, checkpoint)
        self.assertFalse(scene.paused)
        self.press("N", 0x20000)
        self.press("Right")
        self.press("Return")
        self.assertIsNone(scene.game_menu)
        self.assertIsNone(scene.checkpoint)
        self.assertEqual(scene.room_id, scene.level_map.start_room)
        self.assertTrue(scene.opening.active)
        self.assertFalse(scene.paused)

    def test_holding_activation_cannot_confirm_a_new_page(self):
        scene = self.scene
        self.press("F1")
        scene.game_menu.focus = 1
        scene.dev_key_press(self.event("Return"))
        self.assertEqual(scene.game_menu.page, "confirm")
        self.press("Right")
        with patch.object(scene, "restart_opening") as restart:
            scene.dev_key_press(self.event("Return"))
            restart.assert_not_called()
        scene.dev_key_release(self.event("Return"))
        self.press("Return")
        self.assertIsNone(scene.game_menu)

    def test_confirmation_cannot_be_bypassed_by_function_or_command_keys(self):
        scene = self.scene
        self.press("n", 0x20000)
        with patch.object(scene, "restart_opening") as new, \
                patch.object(scene, "restart_level") as restart:
            for key, state in (("F1", 0), ("F2", 0), ("F3", 0), ("F5", 0),
                               ("r", 0x20000), ("v", 0x20000), ("t", 0x20000)):
                self.assertEqual(self.press(key, state), "break")
                self.assertEqual(scene.game_menu.page, "confirm")
                self.assertIsNone(scene.dev_menu)
            # Its own shortcut, Alt+N, closes it unanswered, as the other menus' shortcuts do.
            self.assertEqual(self.press("n", 0x20000), "break")
            self.assertIsNone(scene.game_menu)
            new.assert_not_called()
            restart.assert_not_called()

    def test_escape_from_confirmation_returns_to_menu_and_does_not_toggle_pause(self):
        scene = self.scene
        self.press("F1")
        scene.game_menu.focus = 1
        self.press("Return")
        scene.dev_key_press(self.event("Escape"))
        self.assertEqual(scene.game_menu.page, "menu")
        scene.dev_key_press(self.event("Escape"))
        self.assertIsNotNone(scene.game_menu)
        scene.dev_key_release(self.event("Escape"))
        self.press("Escape")
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)

    def test_cancel_restores_pause_but_resume_explicitly_resumes(self):
        scene = self.scene
        scene.set_paused(True)
        self.press("F1")
        self.press("Escape")
        self.assertTrue(scene.paused)
        self.press("F1")
        self.press("Return")
        self.assertFalse(scene.paused)

    def test_alt_r_uses_the_existing_checkpoint_without_a_death_gate(self):
        scene = self.scene
        scene.jump_to_screen("Room 9")
        snapshot = scene.checkpoint
        scene.combat.player.life = 1
        self.assertFalse(scene.death.can_restart)
        self.press("r", 0x20000)
        point = snapshot.checkpoint
        self.assertEqual((scene.room_id, scene.terrain_motion.row, scene.player_x),
                         (point.room, point.row, point.spawn_x(snapshot.facing)))
        self.assertIs(scene.checkpoint, snapshot)
        self.assertEqual(scene.combat.player.life, scene.combat.player.max_life)
        self.assertFalse(scene.paused)

    def test_restart_without_checkpoint_preserves_capacity_but_new_game_resets_it(self):
        scene = self.scene
        scene.jump_to_screen("Room 5")
        scene.combat.player.max_life = 5
        self.press("r", 0x20000)
        self.assertEqual((scene.combat.player.max_life, scene.combat.player.life), (5, 5))
        self.press("n", 0x20000)
        self.press("Right")
        self.press("Return")
        self.assertEqual((scene.combat.player.max_life, scene.combat.player.life), (3, 3))

    def test_menu_restart_resumes_and_clears_menu_and_queued_gameplay(self):
        scene = self.scene
        scene.jump_to_screen("Room 5")
        self.press("F1")
        scene.game_menu.focus = 2
        scene.dev_key_press(self.event("Return"))
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertTrue(scene.opening.active)
        self.assertEqual(scene.dev_key_press(self.event("Return")), "break")

    def test_sound_shortcuts_work_when_paused_and_do_not_repeat_or_resume(self):
        scene = self.scene
        scene.audio = Mock()
        scene.set_paused(True)
        for key, field in (("t", "sound"), ("m", "music")):
            scene.dev_key_press(self.event(key, 0x20000))
            self.assertFalse(getattr(scene, field + "_enabled"))
            scene.dev_key_press(self.event(key, 0x20000))
            getattr(scene.audio, "set_" + field + "_enabled").assert_called_once_with(False)
            self.assertTrue(scene.paused)
            scene.dev_key_release(self.event(key))
            self.press(key, 0x20000)
            self.assertTrue(getattr(scene, field + "_enabled"))
            self.assertTrue(scene.paused)

    def keep_preferences_here(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch('pop2.preferences.PREFERENCES_PATH', Path(directory.name) / 'preferences.json')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_cave_ambience_is_found_as_it_was_left(self):
        self.keep_preferences_here()
        scene = self.scene
        scene.set_paused(True)
        scene.dev_key_press(self.event("a", 0x20000))
        self.assertTrue(scene.cave_ambience_enabled)
        self.assertTrue(load_preferences().cave_ambience)
        scene.dev_key_release(self.event("a"))
        self.press("a", 0x20000)
        self.assertFalse(scene.cave_ambience_enabled)
        self.assertFalse(load_preferences().cave_ambience)

    @patch('pop2.discord_ipc.application_id', return_value='')
    def test_potion_colors_and_discord_are_remembered(self, _application_id):
        self.keep_preferences_here()
        self.press("p", 0x20000)
        menu = self.scene.game_menu
        self.assertEqual(menu.discord_presence, 'detailed')
        for action, step in (('potion_colors', 'Down'), ('discord_presence', 'Up')):
            menu.focus = next(i for i, item in enumerate(menu.items) if item.action == action)
            for key in ('Return', step, 'Return'):
                self.press(key)
        settings = load_preferences()
        self.assertEqual((settings.potion_colors, settings.discord_presence), ('dos', 'basic'))
        self.assertEqual((menu.potion_colors, menu.discord_presence), ('dos', 'basic'))
        self.assertEqual(menu.discord_status, 'Discord setup needed')

    def test_options_names_portable_mode_beside_misc_unless_the_row_has_a_status(self):
        scene = self.scene

        def change(action, page='options', **state):
            """Where the page differs in a portable game."""
            pictures = []
            for portable in (False, True):
                menu = GameMenu(page=page, portable=portable, **state)
                menu.focus = next(i for i, item in enumerate(menu.items) if item.action == action)
                pictures.append(menu.draw(scene.screenshot_viewport, scene.ui_font).convert('RGB'))
            return ImageChops.difference(*pictures).getbbox()

        menu = GameMenu(page='options')
        self.assertFalse(menu.portable)                 # the tests' folder is not a portable one
        misc = next(i for i, name in menu.headings.items() if name == 'Misc')
        above, below = menu.row_rect(misc - 1)[3], menu.row_rect(misc)[1]
        for action in (item.action for item in menu.items if item.action != 'timer_ghost'):
            with self.subTest(action=action):
                left, top, right, bottom = change(action)
                self.assertGreater(left, 256)
                self.assertLessEqual(right, menu.VALUE_RIGHT)
                self.assertTrue(above < top < bottom <= below)
        self.assertIsNone(change('discord_presence', discord_status='Connected'))
        self.assertIsNone(change('timer_ghost'))
        self.assertIsNone(change('display_filter', page='display'))

    def test_copy_protection_and_fullscreen_are_remembered(self):
        self.keep_preferences_here()
        scene = self.scene
        scene.apply_game_action("copy_protection")
        self.assertFalse(scene.copy_protection_enabled)
        self.assertFalse(load_preferences().copy_protection)
        with patch.object(scene.root, "attributes"), patch.object(scene.root, "state"):
            scene.toggle_fullscreen()
            self.assertTrue(load_preferences().fullscreen)
            scene.toggle_fullscreen()
        self.assertFalse(load_preferences().fullscreen)
        self.assertFalse(load_preferences().copy_protection)

    def test_quit_menu_and_shortcut_close_the_window(self):
        scene = self.scene
        with patch.object(scene.root, "destroy") as destroy:
            self.press("F1")
            scene.game_menu.focus = len(scene.game_menu.items) - 1
            self.press("Return")
            destroy.assert_called_once_with()
            destroy.reset_mock()
            self.press("q", 0x20000)
            destroy.assert_called_once_with()

    def test_f1_shows_quit_without_scrolling(self):
        scene = self.scene
        self.press("F1")
        menu = scene.game_menu
        last = len(menu.items) - 1
        with patch.object(scene, "dev_pointer", return_value=(440, menu.row_rect(last)[1] + 8)):
            self.assertEqual(scene.dev_scroll(SimpleNamespace(delta=-120)), "break")
        self.assertEqual(menu.menu_scroll, 0)
        self.assertEqual(menu.hit(90, menu.row_rect(last)[1] + 8), last)

    def test_browsers_filter_the_controls_and_keep_the_game_at_its_original_position(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        scene.display_filter, scene.integer_scaling = 'crt_arcade', True
        with patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            scene.render()
            game = window_photo(scene)
            self.assertEqual(scene.image_ref_size, (1020, 768))
            for name, opening, cache in (
                    ('screenshots', scene.toggle_screenshot_menu, 'screenshot_gallery_source'),
                    ('saves', lambda: scene.open_save_browser(load=True), 'save_menu_source'),
                    ('cutscenes', scene.open_cutscene_viewer, '_cutscene_gallery_source')):
                with self.subTest(page=name):
                    opening()
                    self.assertEqual(scene.image_ref_size, (1400, 800))
                    background = getattr(scene, cache)[2]
                    self.assertEqual(background.crop((190, 16, 1210, 784)).convert('RGB').tobytes(), game)
                    shown = Image.frombytes('RGB', scene.image_ref_size, window_photo(scene))
                    with patch.object(scene, 'menu_backdrop', side_effect=AssertionError('filtered twice')):
                        scene.present_viewport()
                    # The title and controls change even though the game is
                    # completely hidden behind this part of each page.
                    scene.display_filter, scene.integer_scaling = 'original', False
                    scene.present_viewport()
                    plain = Image.frombytes('RGB', scene.image_ref_size, window_photo(scene))
                    diff = ImageChops.difference(shown, plain)
                    if not scene.display_renderer.unavailable:
                        self.assertIsNotNone(diff.crop((180, 40, 1220, 110)).getbbox())
                    self.assertIsNotNone(diff.getbbox())
                    scene.display_filter, scene.integer_scaling = 'crt_arcade', True
                    scene.close_game_menu()
                    self.assertEqual(window_photo(scene), game)
            # F1 still filters the complete menu together with its background.
            scene.open_game_menu()
            expected = scene.display_renderer.render(scene.native_viewport.crop(VISIBLE_VIEWPORT),
                                                     (1020, 768), 'crt_arcade')
            self.assertEqual(window_photo(scene), expected.convert('RGB').tobytes())

    def test_crt_gallery_preserves_only_the_pictures_in_the_window_and_ui_png(self):
        import numpy as np

        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        with TemporaryDirectory() as directory, patch.object(scene, 'show_screenshot_toast'), \
                patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            folder = Path(directory)
            colour = (91, 157, 213)
            for index in range(18):
                Image.new('RGB', (110 + 11 * index, 131), colour).save(folder / f'{index}.png')
            scene.screenshot_settings = ScreenshotSettings(folder, 2)
            scene.integer_scaling = True
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            gallery.scroll = gallery.scroll_target = 21.5  # partly clipped thumbnails
            scene.redraw_screenshot_gallery()
            scene.schedule_screenshot_gallery()
            self.settle_screenshot_gallery()
            plain = self.displayed_screenshots()

            def pictures(image):
                return np.all(np.asarray(image) == colour, axis=2)

            mask = pictures(plain)
            for area in (gallery.LIST, gallery.PREVIEW):
                x, y, right, bottom = gallery.pixel_rect(area, plain.size)
                self.assertGreater(mask[y:bottom, x:right].sum(), 1000)
            for profile in ('crt_mac', 'crt_arcade'):
                scene.display_filter = profile
                scene.redraw_screenshot_gallery()
                if scene.display_renderer.unavailable:
                    self.skipTest('No OpenGL 3.3 context')
                shown = self.displayed_screenshots()
                np.testing.assert_array_equal(pictures(shown), mask)
                self.assertIsNotNone(ImageChops.difference(plain, shown).crop((120, 45, 1220, 120)).getbbox())
                page = scene.screenshot_gallery_frame[1]
                full = scene.display_renderer.interface(page, profile, (0, 0), page.height)
                self.assertEqual(shown.tobytes(), full.convert('RGB').tobytes())
            # A dialog over the picture gets the filter. Its exposed edges
            # retain the ordinary dimming underneath it.
            gallery.deleting = True
            scene.redraw_screenshot_gallery()
            panel = scene.screenshot_gallery_frame[1].getchannel('A')
            x, y, right, bottom = gallery.pixel_rect(gallery.dialog_rect, plain.size)
            self.assertEqual(panel.getpixel(((x + right) // 2, (y + bottom) // 2)), 255)
            self.assertGreater(np.sum((np.asarray(panel) == 0) & mask), 1000)
            gallery.deleting = False
            scene.redraw_screenshot_gallery()
            raw = scene.screenshot_viewport.resize((1024, 768), Image.Resampling.NEAREST)
            before = scene.draw_screenshot_notice(gallery.draw(raw, scene.ui_font))
            before = before.crop((2, 0, 1022, 768)).convert('RGB')
            with Image.open(scene.capture_screenshot(include_ui=True)) as image:
                self.assertGreater(pictures(before).sum(), 1000)
                np.testing.assert_array_equal(pictures(before), pictures(image))
                self.assertIsNotNone(ImageChops.difference(before, image).crop((90, 50, 900, 110)).getbbox())

    def test_display_changes_invalidate_prepared_pages_even_if_the_pause_picture_is_unchanged(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        scene.open_game_menu()
        size = (1400, 800)
        old_save = scene.save_page_source(*size)[3]
        old_viewer = scene.cutscene_gallery_source(size)
        old_key = scene.menu_picture_key()
        scene.integer_scaling = True
        save = scene.save_page_source(*size)[3]
        viewer = scene.cutscene_gallery_source(size)
        self.assertIsNot(old_save, save)
        self.assertIsNot(old_viewer, viewer)
        self.assertNotEqual(old_key, scene.menu_picture_key())
        self.assertEqual(save.tobytes(), viewer.tobytes())
        scene.display_filter = 'sharp'
        self.assertIsNot(scene.save_page_source(*size)[3], save)
        self.assertIsNot(scene.cutscene_gallery_source(size), viewer)

    def test_f3_filters_tools_and_map_including_on_focus_changes_and_png_capture(self):
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_dev_mode)
        scene.integer_scaling, scene.display_filter = True, 'crt_mac'
        with patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800), \
                TemporaryDirectory() as directory, patch.object(scene, 'show_screenshot_toast'):
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            scene.render()
            game = ImageTk.getimage(scene.image_ref)
            scene.open_dev_mode()
            menu = scene.dev_menu
            self.assertEqual(scene.image_ref_size, (1062, 800))
            background = scene.dev_menu_source[2]
            self.assertEqual(background.crop((21, 16, 1041, 784)).convert('RGB').tobytes(),
                             game.convert('RGB').tobytes())
            photo = scene.image_ref

            def tools(base):
                layer = scene.display_renderer.render(overlay, base.size, 'crt_mac')
                layer.putalpha(overlay.getchannel('A').resize(base.size, Image.Resampling.NEAREST))
                return Image.alpha_composite(base, layer).convert('RGB').tobytes()

            with patch.object(scene, 'menu_backdrop', side_effect=AssertionError('recomputed')), \
                    patch('pop2.window_controls.composite_tools',
                          side_effect=AssertionError('composited the entire paused game for a button')):
                for focus in (1, 4):
                    menu.focus = focus
                    scene.redraw_dev_menu()
                    overlay = menu.draw(Image.new('RGBA', (512, 384)), scene.ui_font).crop(VISIBLE_VIEWPORT)
                    self.assertIs(photo, scene.image_ref)
                    self.assertEqual(window_photo(scene), tools(background))
            with Image.open(scene.capture_screenshot(include_ui=True)) as capture:
                self.assertEqual(capture.tobytes(), tools(game))
            with Image.open(scene.capture_screenshot()) as raw:
                clean = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT).resize(game.size, Image.Resampling.NEAREST)
                self.assertEqual(raw.tobytes(), clean.convert('RGB').tobytes())
            with patch.object(scene, 'menu_backdrop', side_effect=AssertionError('map needs no game backdrop')):
                menu.open_map()
                scene.redraw_dev_menu()
                self.assertTrue(menu.map_enabled)
                self.assertFalse(scene.dev_layered)
                for focus in (0, 5):
                    menu.focus = focus
                    scene.redraw_dev_menu()
                    frame = scene.dev_map_frame[1]
                    expected = scene.display_renderer.interface(frame, 'crt_mac', (0, 0), frame.height)
                    self.assertEqual(window_photo(scene), expected.convert('RGB').tobytes())
            menu.close_map()
            menu.focus = 4
            scene.redraw_dev_menu()
            self.assertEqual(window_photo(scene), tools(background))

    def test_display_help_fits_the_original_font_and_stays_clear_of_the_list_and_back(self):
        font = self.scene.ui_font
        menu = GameMenu(page='display')
        menu.set_display_size((1434, 1080))
        viewport = self.scene.native_viewport
        menu.activate()
        for i in range(4):
            menu.option_index = i
            lines = menu.display_help()
            self.assertEqual(len(lines), 2)
            for value in lines:
                self.assertLessEqual(font.text(value).width, 352)
            image = menu.draw(viewport, font)
            with patch.object(menu, 'display_help', return_value=()):
                blank = menu.draw(viewport, font)
            left, top, right, bottom = ImageChops.difference(
                image.convert('RGB'), blank.convert('RGB')).getbbox()
            self.assertGreater(top, menu.option_rect(3)[3])
            self.assertLess(bottom, menu.row_rect(3)[1])
            self.assertTrue(80 <= left < right <= 432)
        menu.key('Escape')
        for width, height in ((1434, 1080), (2868, 2160), (2550, 1920)):
            menu.set_display_size((width, height))
            label = menu.display_items[1].label
            used = sum(font.text(s).width for s in (label, menu.scale_label, menu.display_size))
            # Checkbox, margins, gap and dot take another 66 pixels.
            self.assertLessEqual(used + 66, 352)

    def test_filter_shortcut_and_clean_comparison_bar_work_without_external_shaders(self):
        self.keep_preferences_here()
        scene = self.scene
        self.addCleanup(scene.root.update_idletasks)
        self.assertIsNone(getattr(scene, 'shaders', None))
        scene.open_game_menu('display')
        menu = scene.game_menu
        with patch.object(scene.canvas, 'winfo_width', return_value=1400), \
                patch.object(scene.canvas, 'winfo_height', return_value=800):
            for name in ('sharp', 'crt_mac', 'crt_arcade', 'original'):
                self.press('F', 0x20001)
                self.assertEqual((menu.display_filter, load_preferences().display_filter), (name, name))
                self.assertTrue(scene.paused)
            menu.focus = 2
            self.press('Return')
            self.press('F', 0x20005)
            self.assertEqual(menu.preview_filter, 'crt_arcade')
            size = scene.image_ref_size
            top = round(menu.PREVIEW_TOP * size[1] / 384)
            raw = scene.native_viewport.crop(VISIBLE_VIEWPORT)
            bar = raw.crop((0, menu.PREVIEW_TOP, 510, 384)).convert('RGB')
            self.assertEqual(ImageTk.getimage(scene.image_ref).crop((0, top, *size)).convert('RGB'),
                             bar.resize((size[0], size[1] - top), Image.Resampling.NEAREST))
            self.press('Escape')
            self.assertEqual(load_preferences().display_filter, 'original')

    def test_missing_runtime_only_forgets_the_saved_shader_on_an_explicit_filter_choice(self):
        self.keep_preferences_here()
        self.addCleanup(self.scene.root.update_idletasks)
        saved = {'path': 'previous.slangp', 'fingerprint': 'f' * 64, 'progressive': False}
        remember(external_shader=saved)
        scene = self.scene
        scene.open_game_menu('display')
        scene.game_menu.focus = 1
        self.press('Return')
        self.assertEqual(load_preferences().external_shader, saved)
        self.press('Up')
        self.press('Return')
        self.press('Return')
        self.assertEqual(load_preferences().external_shader, {})
        self.assertTrue(load_preferences().integer_scaling)

    def test_display_preview_scales_the_real_picture_and_only_saves_on_apply(self):
        self.keep_preferences_here()
        scene = self.scene
        with patch.object(scene.canvas, 'winfo_width', return_value=1920), \
                patch.object(scene.canvas, 'winfo_height', return_value=1080):
            self.press('p', 0x20000)
            menu = scene.game_menu
            menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'display_page')
            self.press('Return')
            self.assertEqual(menu.display_size, '1434 x 1080')
            self.assertEqual(menu.scale_label, '2.81x')
            menu.focus = 2
            self.press('Return')
            self.press('Up')
            self.press('Right')
            self.assertEqual(scene.image_ref_size, (1020, 768))
            self.assertIsNone(scene.dev_pointer(SimpleNamespace(x=449, y=156)))
            self.assertEqual(scene.dev_pointer(SimpleNamespace(x=450, y=156)), (1, 0))
            self.assertEqual((load_preferences().display_filter, load_preferences().integer_scaling),
                             ('original', False))
            self.press('Escape')
            self.assertEqual(scene.image_ref_size, (1434, 1080))
            self.assertEqual(menu.page, 'display')
            self.press('Return')
            self.press('Down')
            self.press('Right')
            self.press('Return')
            self.assertEqual((load_preferences().display_filter, load_preferences().integer_scaling),
                             ('sharp', True))
            self.assertEqual(menu.display_size, '1020 x 768')
            self.assertEqual(menu.scale_label, '2x')
            with patch.object(scene.canvas, 'winfo_width', return_value=3840), \
                    patch.object(scene.canvas, 'winfo_height', return_value=2160):
                scene.resize_viewport(None)
                self.assertEqual((menu.scale_label, menu.display_size), ('5x', '2550 x 1920'))
            scene.resize_viewport(None)
            self.assertEqual(menu.scale_label, '2x')
            self.press('p', 0x20000)
            self.assertIsNone(scene.game_menu)
            expected = scene.native_viewport.crop(VISIBLE_VIEWPORT).convert('RGB').resize(
                (1020, 768), Image.Resampling.NEAREST)
            self.assertEqual(window_photo(scene), expected.tobytes())

    def close_prepared_display(self):
        # With Slang installed, Windows can warm up the built-in GL context
        # before these tests simulate failure on first creation.
        renderer = getattr(self.scene, 'display_renderer', None)
        if renderer is not None:
            renderer.close()

    @unittest.skipUnless(sys.platform == 'win32', 'Windows bitmap presentation')
    def test_first_bitmap_filter_error_returns_to_the_menu_with_a_warning(self):
        self.close_prepared_display()
        scene = self.scene
        self.addCleanup(scene.close_game_menu)
        scene.display_filter = 'crt_mac'
        with (patch.object(scene.canvas, 'winfo_ismapped', return_value=True),
              patch('pop2.display_gl.FilterContext', side_effect=RuntimeError('driver')) as create,
              self.assertLogs('pop2.display_filters', level='WARNING')):
            scene.open_game_menu('display')
            self.assertTrue(scene.game_menu.filter_unavailable)
            self.assertIsNone(scene.bitmap_presenter)
            self.assertIsNotNone(scene.image_ref)
            create.assert_called_once()

    def test_display_dropdown_applies_immediately_and_warns_on_first_driver_failure(self):
        self.close_prepared_display()
        self.keep_preferences_here()
        scene = self.scene
        scene.open_game_menu('display')
        menu = scene.game_menu
        with patch('pop2.display_gl.FilterContext', side_effect=RuntimeError('driver')) as create:
            self.press('Return')
            self.press('Down')
            self.press('Down')
            with self.assertLogs('pop2.display_filters', level='WARNING'):
                self.press('Return')
            self.assertTrue(menu.filter_unavailable)
            self.assertEqual(load_preferences().display_filter, 'crt_mac')
            self.press('Down')
            self.press('Return')
            self.assertTrue(menu.integer_scaling)
            self.assertTrue(load_preferences().integer_scaling)
            self.assertEqual(load_preferences().display_filter, 'crt_mac')
            create.assert_called_once()

    def test_raw_screenshot_stays_clean_and_ui_uses_the_png_scale_for_effects(self):
        scene = self.scene
        scene.display_filter, scene.integer_scaling = 'crt_arcade', True
        with TemporaryDirectory() as directory, patch.object(scene, 'show_screenshot_toast'):
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            scene.render()
            expected = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT).convert('RGB').resize(
                (1020, 768), Image.Resampling.NEAREST)
            with Image.open(scene.capture_screenshot()) as clean:
                self.assertEqual(clean.tobytes(), expected.tobytes())
            source = scene.native_viewport.crop(VISIBLE_VIEWPORT)
            effect = scene.display_renderer.render(source, (1020, 768), 'crt_arcade')
            with Image.open(scene.capture_screenshot(include_ui=True)) as ui:
                self.assertEqual(ui.size, (1020, 768))
                self.assertEqual(ui.tobytes(), effect.convert('RGB').tobytes())

    def test_options_page_opens_from_f1_and_alt_p_and_keeps_its_switches(self):
        self.keep_preferences_here()
        scene = self.scene
        self.press("F1")
        scene.game_menu.focus = next(i for i, item in enumerate(scene.game_menu.items)
                                     if item.action == "options")
        self.press("Return")
        self.assertEqual(scene.game_menu.page, "options")
        self.assertTrue(scene.game_menu.return_to_menu)
        scene.game_menu.focus = 1
        self.press("Return")
        self.assertEqual(scene.game_menu.page, "sound")
        scene.game_menu.focus = 6
        self.press("Return")
        self.assertFalse(scene.menu_sounds_enabled)
        self.assertFalse(load_preferences().menu_sounds)
        scene.refresh_game_menu()
        self.assertIs(scene.game_menu.items[6].checked, False)
        self.press("Escape")
        self.assertEqual(scene.game_menu.page, "options")
        self.press("Escape")
        self.assertEqual(scene.game_menu.page, "menu")
        self.press("F1")
        self.assertIsNone(scene.game_menu)
        self.press("p", 0x20000)
        self.assertEqual(scene.game_menu.page, "options")
        self.assertFalse(scene.game_menu.return_to_menu)
        self.press("h", 0x20000)
        self.assertEqual(scene.game_menu.page, "hall")
        self.assertFalse(scene.game_menu.return_to_menu)

    def test_a_menu_s_shortcut_pressed_again_closes_it(self):
        # As F1, F2 and F3 do. It used to open the same page again over itself.
        self.keep_preferences_here()
        scene = self.scene
        for key, page in (('p', 'options'), ('k', 'controls'), ('c', 'cutscenes'), ('h', 'hall'),
                          ('v', 'about'), ('n', 'confirm'), ('s', 'saves'), ('o', 'saves'), ('L', 'saves')):
            for paused in (False, True):
                with self.subTest(key=key, paused=paused):
                    scene.set_paused(paused)
                    self.press(key, 0x20000)
                    self.assertEqual(scene.game_menu.page, page)
                    self.assertTrue(scene.paused)
                    with patch.object(scene, 'restart_opening') as new_game:
                        self.assertEqual(self.press(key, 0x20000), 'break')
                    new_game.assert_not_called()
                    self.assertIsNone(scene.game_menu)
                    self.assertEqual(scene.paused, paused)
        scene.set_paused(False)
        # Reached from F1 the same: the shortcut closes the whole menu.
        self.press('F1')
        scene.game_menu.focus = next(i for i, item in enumerate(scene.game_menu.items)
                                     if item.action == 'options')
        self.press('Return')
        self.assertTrue(scene.game_menu.return_to_menu)
        self.press('p', 0x20000)
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        # Another page's shortcut still goes there; loading and saving are each their own.
        self.press('p', 0x20000)
        self.press('k', 0x20000)
        self.assertEqual(scene.game_menu.page, 'controls')
        self.press('o', 0x20000)
        self.assertEqual(scene.game_menu.save_browser.mode, 'load')
        self.press('s', 0x20000)
        self.assertEqual((scene.game_menu.page, scene.game_menu.save_browser.mode), ('saves', 'save'))
        self.press('o', 0x20000)
        self.assertEqual((scene.game_menu.page, scene.game_menu.save_browser.mode), ('saves', 'load'))
        # The Options shortcut closes its Sound page too.
        self.press('p', 0x20000)
        self.press('Down')
        self.press('Return')
        self.assertEqual(scene.game_menu.page, 'sound')
        self.press('p', 0x20000)
        self.assertIsNone(scene.game_menu)
        # Held down, it does not close what it opened.
        scene.dev_key_press(self.event('p', 0x20000))
        scene.dev_key_press(self.event('p', 0x20000))
        self.assertEqual(scene.game_menu.page, 'options')
        scene.dev_key_release(self.event('p', 0x20000))
        self.press('p', 0x20000)
        self.assertIsNone(scene.game_menu)

    def test_cave_ambience_starts_off_and_its_shortcut_works_when_paused(self):
        self.keep_preferences_here()
        scene = self.scene
        self.assertFalse(scene.cave_ambience_enabled)
        scene.set_paused(True)
        scene.dev_key_press(self.event("a", 0x20000))
        self.assertTrue(scene.cave_ambience_enabled)
        scene.dev_key_press(self.event("a", 0x20000))
        self.assertTrue(scene.cave_ambience_enabled)
        self.assertTrue(scene.paused)
        scene.dev_key_release(self.event("a"))
        self.press("a", 0x20000)
        self.assertFalse(scene.cave_ambience_enabled)
        self.assertTrue(scene.paused)

    def test_audio_toggle_does_not_consume_an_existing_run_key_release(self):
        scene = self.scene
        scene.jump_to_screen("Room 5")
        scene.dev_key_press(self.event("Left"))
        scene.horizontal_key(None, -1, True)
        self.press("m", 0x20000)
        self.assertNotIn("Left", scene.pause_resume_keys)
        self.assertIsNone(scene.dev_key_release(self.event("Left")))
        scene.horizontal_key(None, -1, False)
        self.assertEqual(scene.horizontal_input, 0)

    def test_releasing_shift_during_a_shortcut_cannot_repeat_or_stick_the_command(self):
        scene = self.scene
        scene.dev_key_press(self.event("T", 0x20001))
        self.assertTrue(scene.sound_enabled)
        scene.dev_key_press(self.event("t", 0x20000))
        self.assertTrue(scene.sound_enabled)
        scene.dev_key_release(self.event("t"))
        self.assertNotIn("T", scene.window_keys_down)
        self.assertNotIn("T", scene.pause_resume_keys)
        self.press("t", 0x20000)
        self.assertFalse(scene.sound_enabled)

    def test_menu_preferences_survive_new_game_and_restart(self):
        scene = self.scene
        scene.jump_to_screen("Room 9")
        scene.peaceful = True
        self.press("m", 0x20000)
        self.press("t", 0x20000)
        self.press("r", 0x20000)
        self.assertFalse(scene.music_enabled)
        self.assertFalse(scene.sound_enabled)
        self.assertTrue(scene.peaceful)
        self.press("n", 0x20000)
        self.press("Right")
        self.press("Return")
        self.assertFalse(scene.music_enabled)
        self.assertFalse(scene.sound_enabled)
        self.assertTrue(scene.peaceful)

    def test_hall_of_fame_shortcut_shows_the_table_without_mutating_progress(self):
        scene = self.scene
        scene.jump_to_screen("Room 9")
        before = (scene.room_id, scene.player_x, scene.checkpoint)
        self.press("h", 0x20000)
        self.assertEqual(scene.game_menu.page, "hall")
        self.press("Return")
        self.assertIsNone(scene.game_menu)
        self.assertEqual(before, (scene.room_id, scene.player_x, scene.checkpoint))

    def test_removed_end_game_shortcut_does_not_reset_or_open_a_menu(self):
        scene = self.scene
        scene.jump_to_screen("Room 9")
        before = scene.room_id, scene.player_x, scene.checkpoint
        for paused in (False, True):
            scene.set_paused(paused)
            self.press("e", 0x20000)
            self.assertIsNone(scene.game_menu)
            self.assertEqual(scene.paused, paused)
            self.assertEqual((scene.room_id, scene.player_x, scene.checkpoint), before)

    def test_f1_f2_and_f3_switch_menus_without_losing_the_original_pause_state(self):
        scene = self.scene
        for paused in (True, False):
            scene.set_paused(paused)
            scene.open_dev_mode()
            self.press("F1")
            self.assertIsNone(scene.dev_menu)
            self.assertIsNotNone(scene.game_menu)
            self.assertTrue(scene.paused)
            self.press("F2")
            self.assertEqual(scene.game_menu.page, "screenshots")
            self.assertFalse(scene.game_menu.return_to_menu)
            self.press("F1")
            self.assertEqual(scene.game_menu.page, "menu")
            self.assertEqual(scene.dev_key_press(self.event("F3")), "break")
            scene.dev_key_release(self.event("F3"))
            self.assertIsNone(scene.game_menu)
            self.assertIsNotNone(scene.dev_menu)
            scene.close_dev_mode()
            self.assertEqual(scene.paused, paused)

    def test_about_from_shortcut_and_menu_return_to_the_correct_parent(self):
        scene = self.scene
        self.press("v", 0x20000)
        self.assertEqual(scene.game_menu.page, "about")
        self.press("Return")
        self.assertIsNone(scene.game_menu)
        self.press("F1")
        scene.game_menu.focus = next(i for i, item in enumerate(scene.game_menu.items)
                                     if item.action == "about")
        self.press("Return")
        self.assertEqual(scene.game_menu.page, "about")
        self.press("Escape")
        self.assertEqual(scene.game_menu.page, "menu")

    def test_excluded_shortcuts_and_altgr_do_not_trigger_commands(self):
        scene = self.scene
        with patch.object(scene, "restart_opening") as restart:
            for key, state in (("f", 0x20000), ("n", 0x20004)):
                self.press(key, state)
                self.assertIsNone(scene.game_menu)
            restart.assert_not_called()
        self.assertFalse(scene.fullscreen)

    def test_alt_enter_is_available_in_confirmation_without_confirming(self):
        scene = self.scene
        self.press("n", 0x20000)
        event = self.event("Return", 0x20000)
        self.assertIsNone(scene.dev_key_press(event))
        self.assertEqual(scene.dev_key_press(event), "break")
        with patch.object(scene.root, "attributes"), patch.object(scene.root, "state"):
            scene.toggle_fullscreen()
        self.assertTrue(scene.fullscreen)
        self.assertEqual(str(scene.root.cget("cursor")), "")
        self.assertEqual(scene.game_menu.page, "confirm")
        scene.dev_key_release(event)
        self.press("Escape")
        self.assertEqual(str(scene.root.cget("cursor")), "none")

    def test_focus_loss_while_in_menu_keeps_pause_after_cancel(self):
        scene = self.scene
        self.press("F1")
        with patch.object(scene.root, "focus_get", return_value=None):
            scene.pause_if_unfocused()
        self.press("Escape")
        self.assertTrue(scene.paused)

    def test_mouse_coordinates_follow_fullscreen_letterboxing_and_do_not_leak_input(self):
        scene = self.scene
        self.press("F1")
        for key in ("Left", "Up", "Control_L", "Shift_L"):
            scene.dev_key_press(self.event(key))
        scene.game_menu.focus = 0
        scene.game_menu.scroll_to_focus()
        size, origin = fit_viewport(3440, 1440)
        row_y = scene.game_menu.row_rect(0)[1] + 8
        with patch.object(scene.canvas, "winfo_width", return_value=3440), \
                patch.object(scene.canvas, "winfo_height", return_value=1440):
            scene.dev_click(SimpleNamespace(x=20, y=50, num=1))
            self.assertIsNotNone(scene.game_menu)
            scene.dev_click(SimpleNamespace(x=origin[0] + 199 * size[0] / 510,
                                             y=origin[1] + row_y * size[1] / 384, num=3))
            self.assertIsNotNone(scene.game_menu)
            scene.dev_click(SimpleNamespace(x=origin[0] + 199 * size[0] / 510,
                                             y=origin[1] + row_y * size[1] / 384, num=1))
        self.assertIsNone(scene.game_menu)
        for key in ("Left", "Up", "Control_L", "Shift_L"):
            self.assertEqual(scene.dev_key_press(self.event(key)), "break")
            scene.dev_key_release(self.event(key))
        self.assertEqual(scene.horizontal_input, 0)
        self.assertFalse(scene.up_held)
        self.assertFalse(scene.ctrl_held)

    def test_all_pages_fit_the_native_canvas_and_leave_source_untouched(self):
        viewport = Image.new("RGBA", (512, 384), (80, 80, 80, 255))
        for page in ("menu", "options", "sound", "display", "confirm", "about"):
            menu = GameMenu(page=page)
            rendered = menu.draw(viewport, self.scene.ui_font)
            self.assertEqual(rendered.size, viewport.size)
            self.assertEqual(viewport.getpixel((256, 192)), (80, 80, 80, 255))
            for rect in ([menu.row_rect(i) for i in menu.visible_indices()]
                         if page in menu.LIST_PAGES else menu.BUTTONS):
                self.assertTrue(0 <= rect[0] < rect[2] <= 512)
                self.assertTrue(0 <= rect[1] < rect[3] <= 384)

    def test_save_and_load_hints_fit_between_each_themed_frame_and_the_health_strip(self):
        from pop2 import menu_theme

        self.addCleanup(menu_theme.use, menu_theme.current())
        font = self.scene.ui_font
        viewport = Image.new("RGBA", (512, 384), "black")
        for theme in menu_theme.THEMES.values():
            menu_theme.use(theme)
            for practicing, action, message in (
                    (True, 'save', 'Saving is disabled during practice'),
                    (True, 'open', 'Loading is disabled during practice'),
                    (False, 'save', 'Save unavailable right now')):
                with self.subTest(theme=theme.name, message=message):
                    menu = GameMenu(practicing=practicing, save_available=False)
                    plain = menu.draw(viewport, font)
                    menu.focus = next(i for i, item in enumerate(menu.items) if item.action == action)
                    with patch.object(font, 'text', wraps=font.text) as labels:
                        image = menu.draw(viewport, font)
                    self.assertIn(message, [call.args[0] for call in labels.call_args_list])
                    # Measure the actual ink, including ascenders and descenders.
                    footer = (0, menu.PANEL[3], 512, viewport.height)
                    diff = ImageChops.difference(image.crop(footer), plain.crop(footer)).convert('RGB')
                    self.assertIsNotNone(diff.getbbox())
                    _, top, _, bottom = diff.getbbox()
                    frame = menu_theme.frame_rect(menu.PANEL, clear_sides=True)
                    above = footer[1] + top - (frame[3] + 1)
                    below = PLAYFIELD_VIEWPORT[3] - (footer[1] + bottom)
                    self.assertGreaterEqual(min(above, below), 3)
                    self.assertLessEqual(abs(above - below), 1)

    def test_centered_panels_and_controls_are_drawn_at_their_mouse_coordinates(self):
        from pop2.game_ui import DevelopmentMenu
        from pop2.render_opening import ROOM_HEIGHT

        self.assertEqual(PLAYFIELD_VIEWPORT[3], ROOM_HEIGHT)
        viewport = Image.new("RGBA", (512, 384), (80, 80, 80, 255))
        menus = [(GameMenu(page=page), panel) for page, panel in (
            ("menu", GameMenu.PANEL), ("options", GameMenu.OPTIONS_PANEL), ("sound", GameMenu.SOUND_PANEL),
            ("display", GameMenu.DISPLAY_PANEL),
            ("screenshots", GameMenu.SCREENSHOT_PANEL),
            ("confirm", GameMenu.DIALOG), ("about", GameMenu.ABOUT_DIALOG))]
        for levels in ((), ((1, "Level 1", ("1", "2")),)):
            menu = DevelopmentMenu(("1", "2"), 0, False, level_options=levels)
            menus.append((menu, menu.panel_rect))
        for menu, (left, top, right, bottom) in menus:
            with self.subTest(menu=type(menu).__name__, panel=(left, top, right, bottom)):
                image = menu.draw(viewport, self.scene.ui_font)
                for point in ((left, top), (right, top), (left, bottom), (right, bottom)):
                    self.assertEqual(image.getpixel(point), (133, 133, 133, 255))
                self.assertEqual(left + right, 512)
                self.assertLessEqual(abs(top - (ROOM_HEIGHT - bottom)), 1)
                if isinstance(menu, DevelopmentMenu):
                    rects = [menu.control_rect(i) for i in menu.controls]
                else:
                    rects = (menu.CAPTURE_CONTROLS if menu.page == "screenshots" else
                             menu.BUTTONS if menu.page == "confirm" else
                             (menu.ABOUT_BUTTON,) if menu.page == "about" else
                             [menu.row_rect(i) for i in menu.visible_indices()])
                for index, rect in enumerate(rects):
                    self.assertEqual(menu.hit((rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2),
                                     menu.controls[index] if isinstance(menu, DevelopmentMenu) else index)
                    corner = image.getpixel((rect[0], rect[1]))
                    if (isinstance(menu, GameMenu) and menu.page in menu.LIST_PAGES
                            and (menu.page == 'menu' or index != len(menu.items) - 1)):
                        self.assertEqual(corner, (244, 216, 115, 255) if index == menu.focus
                                         else (64, 64, 64, 255))
                    else:
                        self.assertNotEqual(corner, (24, 24, 24, 255))

    def test_open_fields_keep_the_full_value_clear_of_the_frame_arrow_and_tick(self):
        font = self.scene.ui_font
        viewport = self.scene.native_viewport
        for page in GameMenu.SETTING_PAGES:
            menu = GameMenu(page=page, music_sources=tuple(GameMenu.MUSIC_SOURCE_LABELS))
            for index, item in enumerate(menu.items):
                if item.action not in menu.CHOICES:
                    continue
                menu.focus = index
                for key, label in menu.CHOICES[item.action].items():
                    with self.subTest(field=item.action, value=label):
                        setattr(menu, item.action, key)
                        menu.activate()
                        saved = menu.option_index
                        menu.key("Down")
                        popup = menu.dropdown_layout()
                        left, top, right, bottom = popup.field
                        image = menu.draw(viewport, font)
                        # Sound Blaster used to touch the left border on reopening.
                        ink = font.text(label).getbbox()
                        self.assertGreaterEqual(right - 21 - font.text(label).width + ink[0] - left, 7)
                        self.assertGreaterEqual(left - (90 + font.text(item.label).width), 8)
                        self.assertLessEqual(19 + ink[2] + 7, popup.box[2] - popup.box[0])
                        field = image.crop((left + 1, top + 1, right - 16, bottom))
                        ground = Image.new("RGBA", field.size, field.getpixel((0, 0)))
                        bounds = ImageChops.difference(field.convert('RGB'), ground.convert('RGB')).getbbox()
                        self.assertEqual(bounds[2] - bounds[0], ink[2] - ink[0])
                        self.assertGreaterEqual(bounds[0], 6)
                        self.assertGreaterEqual(field.width - bounds[2], 5)
                        # The saved tick stays in its own row as the highlight moves.
                        x, y, _, low = popup.row(saved)
                        tick = image.crop((x, y, x + 13, low))
                        self.assertIn((244, 216, 115, 255), {v for _, v in tick.getcolors()})
                        self.assertEqual(getattr(menu, item.action), key)
                        menu.key('Escape')

    def test_the_discord_choices_and_hints_fit_the_bitmap_font(self):
        font = self.scene.ui_font
        menu = GameMenu(page='options', discord_presence='detailed')
        for index, item in enumerate(menu.items):
            if item.action not in menu.CHOICES:
                continue
            left, _top, right, _bottom = menu.row_rect(index)
            self.assertLessEqual(font.text(item.label).width, 204)
            self.assertGreater(right - 28 - font.text(item.shortcut).width,
                               left + 10 + font.text(item.label).width + 12)
            if item.action == 'discord_presence':
                for key, label in menu.CHOICES[item.action].items():
                    self.assertLess(font.text(label).width + font.text(menu.DISCORD_HINTS[key]).width,
                                    right - left - 32)

    def test_options_and_sound_center_the_visible_back_and_close_text(self):
        viewport = Image.new("RGBA", (512, 384), (80, 80, 80, 255))
        font = self.scene.ui_font
        draw_text = font.text

        def without_label(value, color):
            glyphs = draw_text(value, color)
            return Image.new("RGBA", glyphs.size) if value == label else glyphs

        for page, return_to_menu in (("options", True), ("options", False), ("sound", False)):
            menu = GameMenu(page=page, return_to_menu=return_to_menu)
            index = len(menu.items) - 1
            label, rect = menu.items[index].label, menu.row_rect(index)
            for focus in (0, index):
                with self.subTest(page=page, label=label, selected=focus == index):
                    menu.focus = focus
                    rendered = menu.draw(viewport, font)
                    with patch.object(font, "text", side_effect=without_label):
                        blank = menu.draw(viewport, font)
                    region = (rect[0], rect[1], rect[2] + 1, rect[3] + 1)
                    diff = ImageChops.difference(rendered.crop(region).convert("RGB"),
                                                 blank.crop(region).convert("RGB"))
                    _, top, _, bottom = diff.getbbox()
                    self.assertLessEqual(abs(top - (diff.height - bottom)), 1)

    def test_shortcuts_avoid_the_original_fonts_trademark_glyph(self):
        font = self.scene.ui_font
        with patch.object(font, "text", wraps=font.text) as text:
            GameMenu().draw(self.scene.native_viewport, font)
            GameMenu(page="options").draw(self.scene.native_viewport, font)
            GameMenu(page="sound").draw(self.scene.native_viewport, font)
        labels = [call.args[0] for call in text.call_args_list]
        self.assertIn("Alt-N", labels)
        self.assertIn("Alt-G", labels)
        self.assertIn("Alt-Enter", labels)
        self.assertIn("Alt-T", labels)
        self.assertFalse(any("+" in label for label in labels))

    def test_about_shows_the_running_build(self):
        font = self.scene.ui_font
        menu = GameMenu(page="about")
        for tag, label in (("v0.9", "Version 0.9"), ("dev", "Development build")):
            with self.subTest(tag=tag), patch("pop2.build_info.build_tag", return_value=tag), \
                    patch.object(font, "text", wraps=font.text) as text:
                menu.draw(self.scene.native_viewport, font)
                labels = [call.args[0] for call in text.call_args_list]
                self.assertIn(label, labels)
                self.assertNotIn("Work in progress", labels)

    def test_about_credit_fits_below_the_button_inside_the_dialog(self):
        font = self.scene.ui_font
        menu = GameMenu(page="about")
        with patch.object(font, "text", wraps=font.text) as text:
            image = menu.draw(self.scene.native_viewport, font)
        self.assertIn("by Pessegos", [call.args[0] for call in text.call_args_list])
        credit = font.text("by Pessegos", "#999999")
        ink = credit.getbbox()
        self.assertGreaterEqual(420 - credit.width + ink[0], menu.ABOUT_DIALOG[0] + 1)
        credit_y = menu.ABOUT_DIALOG[1] + 162
        self.assertLess(credit_y + ink[3] - ink[1], menu.ABOUT_DIALOG[3])
        footer = image.crop((420 - credit.width, credit_y, 420, credit_y + 16))
        self.assertIn((153, 153, 153, 255),
                      {color for _count, color in footer.getcolors(footer.width * footer.height)})

    def test_about_peach_sits_right_of_the_credit_at_half_opacity(self):
        from pop2.game_menu import peach_mark
        menu = GameMenu(page="about")
        image = menu.draw(self.scene.native_viewport, self.scene.ui_font)
        mark = peach_mark()
        self.assertEqual({a for *_rgb, a in mark.getdata()}, {0, 128})
        credit = self.scene.ui_font.text("by Pessegos", "#999999")
        top = menu.ABOUT_DIALOG[1] + 155
        self.assertLess(400 + mark.width, menu.ABOUT_DIALOG[2] - 4)
        self.assertGreater(395 - credit.width, menu.ABOUT_DIALOG[0])
        # The front lobe's centre: the light peach blended halfway into the panel
        # (the pixel above the lobe, in the mark's empty top row, is bare panel).
        panel = image.getpixel((400 + 9, top))
        lobe = image.getpixel((400 + 9, top + 8))
        expected = tuple(round((p + q) / 2) for p, q in zip((255, 158, 129), panel[:3]))
        for got, want in zip(lobe[:3], expected):
            self.assertLessEqual(abs(got - want), 1)

    @exclusive_desktop('a mapped, focused menu receiving key events')
    def test_real_tk_bindings_route_alt_n_escape_f1_and_alt_enter(self):
        result = subprocess.run([sys.executable, "-c", textwrap.dedent("""
            from unittest.mock import patch
            import sys
            from tests.test_game_menu import GameMenuSceneTests

            fixture = GameMenuSceneTests()
            fixture.setUp()
            scene = fixture.scene
            root = scene.root
            try:
                root.deiconify()
                root.update()
                root.focus_force()
                root.update()
                scene.set_paused(False)

                def key(symbol, state=0):
                    root.event_generate('<KeyPress>', keysym=symbol, state=state)
                    root.event_generate('<KeyRelease>', keysym=symbol, state=state)

                if sys.platform == 'win32':
                    scene.start_intro()
                    intro = scene.intro
                    key('s', 8)
                    assert scene.game_menu is None and scene.intro is intro
                    key('space', 8)
                    assert scene.intro is None and scene.opening.active
                    scene.jump_to_screen('Room 5')
                    scene.set_paused(True)
                    root.event_generate('<KeyPress>', keysym='Right', state=8)
                    assert not scene.paused and scene.horizontal_input == 1
                    root.event_generate('<KeyRelease>', keysym='Right', state=8)
                    assert scene.horizontal_input == 0
                    key('F1', 8)
                    assert scene.game_menu.page == 'menu'
                    key('Return', 8)
                    assert scene.game_menu is None and not scene.paused
                    key('F2', 8)
                    assert scene.game_menu.page == 'screenshots'
                    gallery = scene.game_menu.screenshot_gallery
                    gallery.focus = 11
                    key('Return', 8)
                    assert gallery.choosing and not scene.fullscreen
                    key('Escape', 8)
                    key('F2', 8)
                    with patch.object(scene, 'capture_screenshot') as capture:
                        key('F8', 8)
                        capture.assert_called_once_with()
                key('n', 0x20000)
                assert scene.game_menu.page == 'confirm'
                key('Escape')
                assert scene.game_menu is None and not scene.paused
                key('F1')
                assert scene.game_menu.page == 'menu'
                with patch.object(root, 'attributes'), patch.object(root, 'state'):
                    key('Return', 0x20000)
                assert scene.fullscreen and scene.game_menu.page == 'menu'
                key('Escape')
                assert scene.game_menu is None and not scene.paused
                root.update_idletasks()
            finally:
                fixture.doCleanups()
        """)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")


if __name__ == "__main__":
    unittest.main()
