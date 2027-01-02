"""The live Hall over a hidden game window, with temporary player data."""

import gc
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2 import menu_theme
from pop2.hall_history import read_history
from pop2.hall_of_fame import Entry, history_path, load_hall, record_finish
from pop2.hall_view import controls, date_label
from pop2.paths import ASSET_DIR
from tests.test_hall_history import finish


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
class HallWindow:
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        # A replay preview can collect the preceding scene's Tk images
        # on its worker thread. Release those cycles on the Tk thread first.
        gc.collect()
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'hall.json'
        self.history = history_path(self.path)
        for context in (patch('pop2.hall_of_fame.HALL_PATH', self.path),
                        patch('tkinter.filedialog.asksaveasfilename', side_effect=AssertionError('Unexpected export')),
                        patch('tkinter.filedialog.askopenfilename', side_effect=AssertionError('Unexpected import')),
                        patch.dict(os.environ, POP2_MENU_THEME='palace')):
            context.start()
            self.addCleanup(context.stop)
        self.addCleanup(menu_theme.use, menu_theme.current())
        RooftopSceneTests.setUp(self)
        self.scene.with_intro = True
        self.scene.copy_protection_enabled = False

    def win(self):
        scene = self.scene
        scene.game.campaign = finish().campaign
        scene.game.story.minutes, scene.game.story.frames_remaining = 45, 193
        scene.new_game_plus()
        scene.open_hall_of_fame(45)
        return scene.game_menu.hall_page

    def key(self, key, flags=0):
        event = SimpleNamespace(keysym=key, state=flags, char=key if len(key) == 1 else '')
        self.scene.dev_key_press(event)
        self.scene.dev_key_release(event)

    def pad(self, *buttons):
        for button in buttons:
            self.scene.process_pad_input({button})
            self.scene.process_pad_input(set())

    def click(self, target):
        menu = self.scene.game_menu
        page = menu.hall_page
        boxes = dict(enumerate(menu.BUTTONS) if page.confirming else controls(page))
        x0, y0, x1, y1 = boxes[target]
        point = ((x0 + x1) // 2, (y0 + y1) // 2)
        with patch.object(self.scene, 'dev_pointer', return_value=point):
            self.scene.dev_click(SimpleNamespace(num=1))

    def labels(self):
        from pop2.bitmap_labels import label_text

        with patch('pop2.hall_view.label_text', wraps=label_text) as labels:
            self.scene.redraw_menu()
        return {call.args[1] for call in labels.call_args_list}


class HallIntegrationTests(HallWindow, unittest.TestCase):
    def test_first_visit_suggests_useful_actions_before_saving_anything(self):
        self.key('h', 0x20000)
        self.assertIn('Practise any level in Speedrun.', self.labels())
        self.pad('dpdown')
        self.assertIn('Timer, splits, ghosts and practice.', self.labels())
        self.pad('dpdown')
        self.assertIn('Explore death maps and win trends.', self.labels())
        self.pad('dpdown')
        self.assertIn('Import a replay to watch or race.', self.labels())
        self.click('classic')
        self.assertIn('More time left means a higher rank.', self.labels())
        self.click('speedrun')
        self.click('target')
        self.assertIn('Use Clock only to time a run now.', self.labels())
        self.assertFalse(self.history.exists() or self.path.exists())

    def test_first_win_is_scoped_to_the_name_and_compare_is_discoverable(self):
        for result in (finish('First', day=1), finish('New', day=2),
                       finish('Late', day=3, partial=True)):
            record_finish(result, self.path)
        self.scene.open_hall_of_fame()
        self.click('history')
        self.click(0)
        self.assertIn('First win under this name', self.labels())
        self.assertNotIn('Open Level times to compare runs.', self.labels())
        self.click('back')
        self.click(1)
        self.assertTrue({'First win under this name', 'Open Level times to compare runs.'} <= self.labels())
        self.assertNotIn('First victory', self.labels())
        self.click('back')
        self.click(2)
        self.assertIn('First victory', self.labels())

    def test_compare_from_the_victory_page_and_return_to_the_waiting_intro(self):
        from pop2.preferences import load_preferences

        older = finish(ticks=6060)
        record_finish(older, self.path)
        page = self.win()
        self.key('Return')
        self.key('Return')
        self.assertTrue(page.celebrating)
        files = self.history.read_bytes(), self.path.read_bytes()
        before = load_preferences()
        self.click('levels')
        self.assertIn('Compare', self.labels())
        self.pad('dpleft', 'a', 'a', 'rightshoulder')
        self.assertEqual(page.speed.view, 'splits')
        self.assertEqual(page.speed.times[-1].difference, -60)
        self.assertEqual(page.speed.comparison.finish, older)
        self.assertIn(date_label(older, short=True), self.labels())
        self.pad('b', 'b', 'b')
        self.assertTrue(page.celebrating)
        self.assertIs(self.scene.game_menu.hall_page, page)
        self.assertTrue(self.scene.paused)
        self.assertEqual(before, load_preferences())
        self.assertEqual(files, (self.history.read_bytes(), self.path.read_bytes()))
        self.click('continue')
        self.assertFalse(self.scene.paused)

    def test_select_a_specific_target_with_a_controller_and_keep_it_across_restarts(self):
        from pop2.preferences import load_preferences
        from pop2.speedrun import Speedrun

        rows = [finish('Same name', 6000 + i) for i in range(7)]
        for row in rows:
            record_finish(row, self.path)
        before = self.history.read_bytes(), self.path.read_bytes()
        self.key('h', 0x20000)
        self.pad('dpup', 'a', 'dpdown', 'a', 'rightshoulder', 'dpdown', 'a')
        speed = self.scene.game_menu.hall_page.speed
        self.assertEqual(speed.view, 'home')
        self.assertIs(speed.clock, self.scene.speedrun)
        self.assertTrue(speed.clock.enabled)
        self.assertEqual(speed.clock.target.finish, rows[6])
        self.pad('dpdown', 'a', 'rightshoulder')
        self.assertEqual((speed.view, speed.times[0].level), ('splits', 8))
        self.pad('b', 'b', 'b')
        self.assertIsNone(self.scene.game_menu)
        restored = Speedrun.from_preferences(load_preferences())
        self.assertEqual(restored.target.finish, rows[6])
        self.assertTrue(restored.enabled)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes()))

    def test_the_timer_leaves_clean_captures_meters_and_priority_notices_untouched(self):
        from pop2.speedrun import Target
        from pop2.speedrun_hud import timer_text
        from tests.test_speedrun import LEFT, RIGHT, recorded

        scene = self.scene
        scene.load_level(8)
        scene.combat.player.life = scene.combat.player.max_life = 12
        scene.game.campaign = recorded(RIGHT[:7]).campaign
        scene.render()
        clean = scene.native_viewport.copy()
        scene.speedrun.target = Target.from_finish(recorded(LEFT))
        scene.speedrun.enabled = True
        scene.render()
        self.assertEqual(scene.screenshot_viewport.tobytes(), clean.tobytes())
        self.assertNotEqual(scene.native_viewport.tobytes(), clean.tobytes())
        for area in [(0, 0, 512, 365), (0, 365, 149, 384), (363, 365, 512, 384)]:
            self.assertEqual(scene.native_viewport.crop(area).tobytes(), clean.crop(area).tobytes())
        plus = timer_text(scene.ui_font, '+', scene.hud_text_color)
        self.assertGreater(plus.getbbox()[3], 8)  # Native '+' would draw a tiny trademark.
        self.assertEqual(timer_text(scene.ui_font, '1:11.11', scene.hud_text_color).size,
                         timer_text(scene.ui_font, '4:00.48', scene.hud_text_color).size)
        scene.time_message = '70 Minutes Left'
        scene.render()
        with_message = scene.native_viewport.tobytes()
        scene.speedrun.enabled = False
        scene.render()
        self.assertEqual(with_message, scene.native_viewport.tobytes())

    def test_a_new_record_does_not_move_its_own_finish_line(self):
        from pop2.speedrun import Target

        previous = finish(ticks=6060)
        record_finish(previous, self.path)
        self.scene.speedrun.enabled = True
        self.scene.speedrun.target = Target.from_finish(previous)
        page = self.win()
        self.key('Return')
        self.assertTrue(page.confirming)
        self.key('Return')
        self.assertTrue(page.celebrating)
        self.assertIn('0:01.00 ahead of target', self.labels())
        self.assertEqual(self.scene.speedrun.target.finish, page.detail)
        self.assertEqual(page.speed.finish_target.finish, previous)
        self.assertIs(page.speed.run, self.scene.last_victory.campaign)
        self.assertEqual(page.speed.through, 14)

    def test_row_preview_follows_the_mouse_and_filter_explains_itself_before_activation(self):
        first = finish('Same name', day=1, loads=1)
        first.campaign.levels[14].deaths = 1
        second = finish('Same name', ticks=6500, day=4)
        for result in (first, second):
            record_finish(result, self.path)
        self.key('h', 0x20000)
        scene = self.scene
        page = scene.game_menu.hall_page
        self.assertTrue({'No loads', 'Enter', 'Details', date_label(first), '1 death', '1 load'} <= self.labels())

        def hover(target):
            x, y, _, _ = dict(controls(page))[target]
            with patch.object(scene, 'dev_pointer', return_value=(x + 5, y + 5)):
                scene.dev_hover(SimpleNamespace())

        hover(0)
        self.assertIn('Click for details', self.labels())
        hover(1)
        self.assertTrue({date_label(second), '2 deaths', '0 loads'} <= self.labels())
        self.click('details')
        self.assertEqual(page.detail, second)
        self.assertTrue({'Level times', 'No loads'} <= self.labels())
        self.key('Escape')
        self.assertEqual(page.focus, 1)
        hover('filter')
        self.assertFalse(page.filtered)
        self.assertIn('No saves loaded. Deaths and restarts allowed.', self.labels())
        self.click('filter')
        self.assertEqual(page.visible, [second])
        self.key('Up')
        self.assertIn('Enter', self.labels())
        self.key('Right')
        self.key('Down')
        self.assertTrue({'Resumed', '1 death', '1 load', date_label(first)} <= self.labels())

    def test_no_loads_can_be_cleared_even_if_it_hides_every_result(self):
        resumed = finish(loads=1)
        record_finish(resumed, self.path)
        self.key('h', 0x20000)
        page = self.scene.game_menu.hall_page
        self.key('Down')
        self.key('space')
        self.assertEqual(page.visible, [])
        self.assertNotIn('details', dict(controls(page)))
        self.assertTrue({'No matching times', 'Clear the filter to see resumed runs.'} <= self.labels())
        self.key('space')
        self.key('Up')
        self.key('space')
        self.assertEqual(page.detail, resumed)

    def test_details_hint_tracks_the_active_controller_and_keyboard(self):
        from pop2.gamepad import PadState

        record_finish(finish(), self.path)
        self.key('h', 0x20000)
        scene = self.scene
        page = scene.game_menu.hall_page
        idle = PadState(1, 'Idle pad', 'xbox')
        with patch.object(scene, 'show_hud_notice'):
            for style, label in [('nintendo', 'B'), ('playstation', 'Cross'), ('xbox', 'A')]:
                with self.subTest(style=style):
                    pad = PadState(2, 'Active pad', style, frozenset({'dpdown'}))
                    scene.update_gamepads([idle, pad], foreground=True)
                    scene.update_gamepads([idle, PadState(2, 'Active pad', style)], foreground=True)
                    self.assertEqual(page.focus, 'filter')
                    self.key('Up')
                    self.assertIn('Enter', self.labels())
                    stick = PadState(2, 'Active pad', style, axes={'leftx': 1.0})
                    scene.update_gamepads([idle, stick], foreground=True)
                    scene.update_gamepads([idle, PadState(2, 'Active pad', style)], foreground=True)
                    self.assertEqual(page.tab, 'history')
                    self.assertTrue({label, 'Details'} <= self.labels())
                    self.pad('a')
                    self.assertIsNotNone(page.detail)
                    self.key('Escape')
                    self.key('Left')
                    self.assertIn('Enter', self.labels())
            self.pad('dpright')
            self.assertIn('A', self.labels())
            scene.update_gamepads([], foreground=True)
            self.assertIn('Enter', self.labels())

    def test_controller_only_name_confirmation_levels_and_return_to_intro(self):
        from pop2.bitmap_labels import label_text
        from pop2.campaign_timer import format_time

        scene = self.scene
        scene.last_input_device = 'pad'
        with patch('pop2.hall_view.label_text', wraps=label_text) as labels:
            page = self.win()
        self.assertTrue(page.keyboard)
        # The grid is the first result a controller player sees.
        elapsed = format_time(scene.last_victory.campaign.total.ticks)
        self.assertTrue(any(elapsed in call.args[1] for call in labels.call_args_list))
        self.assertEqual(scene.input_context(), 'text')
        self.assertEqual(scene.menu_frame[0], 'temple')
        self.pad('a', 'dpright', 'a', 'x', 'dpright', 'a')
        self.assertEqual(page.draft, 'AC')
        self.pad('start')
        self.assertTrue(page.confirming)
        self.pad('b')
        self.assertTrue(page.editing)
        self.pad('a', 'a')
        self.assertEqual(scene.input_context(), 'menu')
        self.assertTrue(page.celebrating)
        self.assertTrue(scene.paused)
        self.assertEqual(page.detail.name, 'AC')
        self.assertEqual(load_hall(self.path), [Entry('AC', 45)])
        self.assertEqual(read_history(self.history)[0].victory, scene.last_victory)
        self.pad('dpright', 'a')
        self.assertTrue(page.levels)
        self.assertEqual(scene.menu_frame[0], 'temple')
        self.pad('b', 'dpright', 'a')
        self.assertEqual(page.tab, 'best')
        self.assertEqual(page.visible[0].name, 'AC')
        self.assertEqual(scene.menu_frame[0], 'temple')
        self.pad('b')
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertIsNotNone(scene.intro)
        self.assertEqual(menu_theme.current().name, 'palace')
        self.key('h', 0x20000)
        self.assertEqual(scene.menu_frame[0], 'palace')
        self.assertEqual(scene.game_menu.hall_page.visible[0].victory, scene.last_victory)
        self.key('h', 0x20000)
        self.assertEqual(len(read_history(self.history)), 1)
        self.assertIsNone(scene.game_menu)

    def test_connecting_a_controller_at_the_name_field_cannot_skip_a_win(self):
        page = self.win()
        self.assertFalse(page.keyboard)
        self.pad('a')
        self.assertTrue(page.keyboard)
        self.assertTrue(page.editing)
        self.assertEqual(page.draft, '')
        self.pad('a', 'dpup', 'dpleft', 'a')
        self.assertTrue(page.confirming)
        self.pad('a')
        self.assertEqual(page.detail.name, 'A')

    def test_click_and_paste_long_unicode_name_and_retry_after_failed_save(self):
        scene = self.scene
        page = self.win()
        self.key('x')
        self.key('a', 4)
        with patch.object(scene.root, 'clipboard_get', return_value='João <王> ' + 'W' * 40):
            self.key('v', 4)
        name = 'João 王 ' + 'W' * 16
        self.assertEqual(page.draft, name)
        self.click('save')
        self.assertTrue(page.confirming)
        with patch('pop2.hall_history.os.fsync', side_effect=OSError('full')):
            self.click(1)
        self.assertTrue(page.editing)
        self.assertTrue(page.error)
        self.assertFalse(self.history.exists())
        self.assertEqual(page.draft, name)
        self.click('save')
        self.click(1)
        self.assertEqual(page.detail.name, name)
        self.assertTrue(page.celebrating)
        self.click('levels')
        self.assertTrue(page.levels)
        self.click('back')
        self.click('continue')
        self.assertIsNone(scene.game_menu)
        self.assertEqual(read_history(self.history)[0].name, name)
        self.assertEqual(load_hall(self.path), [Entry(name, 45)])

    def test_mouse_can_edit_inside_a_name_and_a_double_click_cannot_accept_done(self):
        from pop2.bitmap_labels import label_text
        from pop2.hall_view import NAME

        page = self.win()
        for key in 'Ana':
            self.key(key)
        scene = self.scene
        middle = NAME[0] + 9 + label_text(scene.ui_font, 'An', '#eeeeee').width
        with patch.object(scene, 'dev_pointer', return_value=(middle, NAME[1] + 10)):
            scene.dev_click(SimpleNamespace(num=1))
            self.assertEqual(page.caret, 2)
            self.key('n')
            self.assertEqual(page.draft, 'Anna')
            scene.dev_double_click(SimpleNamespace(num=1))
            self.assertTrue(page.selected_name)
        self.key('J')
        self.click('letters')
        for _ in range(2):
            self.click(14)
        self.assertEqual(page.draft, 'JOO')
        # This point is inside both Done and the Yes button that replaces it.
        with patch.object(scene, 'dev_pointer', return_value=(386, 241)):
            scene.dev_click(SimpleNamespace(num=1))
            scene.dev_double_click(SimpleNamespace(num=1))
        self.assertTrue(page.confirming)
        self.assertFalse(self.history.exists())
        self.click(1)
        self.assertEqual(page.detail.name, 'JOO')

    def test_manual_browsing_preserves_the_pause_world_and_both_scores(self):
        for i in range(12):
            record_finish(finish(str(i), 6000 + i, day=i, loads=i % 2), self.path)
        scene = self.scene
        scene.jump_to_screen('Room 9')
        original = self.path.read_bytes(), self.history.read_bytes()
        before = (scene.player_x, scene.room_id, scene.game.campaign.to_record(), scene.game.story.minutes)
        for paused in (False, True):
            scene.set_paused(paused)
            self.key('h', 0x20000)
            self.assertTrue(scene.paused)
            self.assertEqual(scene.menu_frame[0], 'palace')
            page = scene.game_menu.hall_page
            self.click('filter')
            self.assertTrue(all(not f.campaign.loads for f in page.visible))
            self.click('history')
            with patch.object(scene, 'dev_pointer', return_value=(236, 149)):
                scene.dev_scroll(SimpleNamespace(delta=-120))
                self.assertEqual(page.page, 1)
                self.click(3)
                scene.dev_scroll(SimpleNamespace(delta=-120))
                self.assertEqual(page.page, 1)
                self.click('levels')
                self.key('Escape')
                self.key('Escape')
                self.assertEqual((page.page, page.focus), (1, 3))
                scene.dev_scroll(SimpleNamespace(num=4))
                self.assertEqual(page.page, 0)
            self.click('classic')
            self.key('Escape')
            self.assertEqual(scene.paused, paused)
            self.assertIsNone(scene.game_menu)
            self.assertEqual((scene.player_x, scene.room_id, scene.game.campaign.to_record(),
                              scene.game.story.minutes), before)
            self.assertEqual((self.path.read_bytes(), self.history.read_bytes()), original)

    def test_controller_shoulders_change_history_pages_and_preserve_the_selected_run(self):
        for i in range(7):
            record_finish(finish(str(i), day=i), self.path)
        self.key('h', 0x20000)
        page = self.scene.game_menu.hall_page
        self.pad('dpright', 'rightshoulder', 'dpdown', 'a')
        self.assertEqual(page.detail.name, '0')
        self.pad('leftshoulder')
        self.assertEqual(page.page, 1)
        self.pad('b')
        self.assertEqual((page.page, page.focus), (1, 1))
        self.pad('leftshoulder')
        self.assertEqual((page.page, page.focus), (0, 0))
        self.pad('b')
        self.assertIsNone(self.scene.game_menu)

    def test_cancel_does_not_name_a_win_or_change_the_previous_table(self):
        record_finish(finish('First'), self.path)
        before = self.history.read_bytes(), self.path.read_bytes()
        page = self.win()
        self.assertTrue(page.selected_name)
        self.key('h', 0x20000)
        self.assertIs(page, self.scene.game_menu.hall_page)
        self.key('Escape')
        self.assertIsNone(self.scene.game_menu)
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes()), before)
        self.key('h', 0x20000)
        self.assertFalse(self.scene.game_menu.hall_page.editing)
        self.assertEqual(len(self.scene.game_menu.hall_page.history), 1)
        self.key('Escape')
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes()), before)

    def test_held_escape_backs_out_of_confirmation_without_losing_the_name(self):
        page = self.win()
        self.key('K')
        self.key('Return')
        self.assertTrue(page.confirming)
        escape = SimpleNamespace(keysym='Escape', state=0, char='')
        for _ in range(3):
            self.scene.dev_key_press(escape)
        self.scene.dev_key_release(escape)
        self.assertIs(page, self.scene.game_menu.hall_page)
        self.assertTrue(page.editing)
        self.assertEqual(page.draft, 'K')
        self.key('Escape')
        self.assertIsNone(self.scene.game_menu)
        self.assertFalse(self.history.exists())

    def test_saving_leaves_the_result_open_without_scheduling_a_dismissal(self):
        scene = self.scene
        page = self.win()
        self.key('A')
        self.key('Return')
        pending = scene.root.tk.call('after', 'info')
        self.key('Return')
        self.assertCountEqual(scene.root.tk.call('after', 'info'), pending)
        self.assertTrue(scene.paused)
        self.assertTrue(page.celebrating)
        self.key('F1')
        self.assertEqual(scene.game_menu.page, 'menu')
        self.assertIsNone(scene.game_menu.hall_page)
        self.key('h', 0x20000)
        self.assertTrue(scene.game_menu.hall_page.visible)
        self.assertFalse(scene.game_menu.hall_page.from_victory)
        self.assertEqual(scene.menu_frame[0], 'palace')

    def test_failed_classic_update_keeps_the_result_and_warning_open(self):
        page = self.win()
        self.key('A')
        self.key('Return')
        with patch('pop2.hall_of_fame.save_hall', side_effect=PermissionError()):
            self.key('Return')
        self.assertTrue(page.classic_error)
        self.assertTrue(page.celebrating)
        self.assertTrue(self.scene.paused)
        self.assertEqual(read_history(self.history), [page.detail])
        self.assertFalse(self.path.exists())
        self.click('continue')
        self.assertIsNone(self.scene.game_menu)
        self.assertFalse(self.scene.paused)
