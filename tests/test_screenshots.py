import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from pop2.game_ui import VISIBLE_VIEWPORT
from pop2.game_menu import GameMenu
from pop2.screenshots import PendingPNG, ScreenshotSettings, _encode_png, save_screenshot
from pop2.window_controls import WindowControls


class ScreenshotTests(unittest.TestCase):
    def test_pending_png_freezes_pixels_folder_and_time_before_encoding(self):
        started, release = Event(), Event()

        def encode(image):
            started.set()
            self.assertTrue(release.wait(5))
            return _encode_png(image)

        with TemporaryDirectory() as directory, patch('pop2.screenshots.datetime') as clock:
            frame = Image.new('RGB', (510, 384), 'red')
            settings = ScreenshotSettings(Path(directory), 1)
            clock.now.return_value.strftime.return_value = 'taken'
            try:
                with patch('pop2.screenshots._encode_png', encode):
                    pending = PendingPNG(frame, settings)
                    self.assertTrue(started.wait(5))
                    self.assertFalse(pending.ready())
                    self.assertEqual(list(settings.folder.iterdir()), [])
                    frame.paste('blue', (0, 0, *frame.size))
                    settings.folder, settings.scale = settings.folder / 'other', 3
                    clock.now.return_value = Mock()
            finally:
                release.set()
            saved = pending.save()
            self.assertEqual(saved, Path(directory).resolve() / 'PoP2_taken.png')
            with Image.open(saved) as png:
                self.assertEqual(png.size, frame.size)
                self.assertEqual(png.getpixel((0, 0)), (255, 0, 0))

    def test_native_crop_integer_scaling_and_source_pixels_are_preserved(self):
        viewport = Image.new("RGBA", (512, 384), "magenta")
        viewport.paste("blue", VISIBLE_VIEWPORT)
        viewport.putpixel((101, 100), (255, 255, 255, 255))
        original = viewport.tobytes()
        with TemporaryDirectory() as directory:
            for scale in range(1, 5):
                with self.subTest(scale=scale):
                    path = save_screenshot(viewport, ScreenshotSettings(Path(directory), scale))
                    with Image.open(path) as image:
                        self.assertEqual(image.format, "PNG")
                        self.assertEqual(image.mode, "RGB")
                        self.assertEqual(image.size, (510 * scale, 384 * scale))
                        expected = viewport.crop(VISIBLE_VIEWPORT).convert("RGB").resize(
                            image.size, Image.Resampling.NEAREST)
                        self.assertEqual(image.tobytes(), expected.tobytes())
            self.assertEqual(len(list(Path(directory).glob("*.png"))), 4)
        self.assertEqual(viewport.tobytes(), original)

    def test_default_directory_is_created_and_existing_png_is_never_overwritten(self):
        with TemporaryDirectory() as directory:
            settings = ScreenshotSettings(Path(directory) / "new folder", 1)
            viewport = Image.new("RGBA", (512, 384), "blue")
            with patch("pop2.screenshots.datetime") as clock:
                clock.now.return_value.strftime.return_value = "fixed-time"
                first = save_screenshot(viewport, settings)
                viewport.paste("red", (0, 0, 512, 384))
                second = save_screenshot(viewport, settings)
            self.assertNotEqual(first, second)
            with Image.open(first) as image:
                self.assertEqual(image.getpixel((0, 0)), (0, 0, 255))
            with Image.open(second) as image:
                self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))

    def test_prescaled_composition_is_not_downsampled_before_export(self):
        frame = Image.new('RGBA', (1536, 1152), 'blue')
        frame.putpixel((101, 100), (255, 255, 255, 255))
        with TemporaryDirectory() as directory:
            path = save_screenshot(frame, ScreenshotSettings(Path(directory), 3))
            with Image.open(path) as image:
                self.assertEqual(image.size, (1530, 1152))
                self.assertEqual(image.tobytes(), frame.crop((3, 0, 1533, 1152)).convert('RGB').tobytes())
            for size in ((510, 384), (1024, 384), (2560, 1920)):
                with self.subTest(size=size), self.assertRaises(ValueError):
                    save_screenshot(Image.new('RGBA', size), ScreenshotSettings(Path(directory), 3))

    def test_wide_ui_export_keeps_the_complete_frame_and_native_export_stays_strict(self):
        with TemporaryDirectory() as directory:
            settings = ScreenshotSettings(Path(directory), 3)
            for size in ((2048, 1152), (2731, 1152)):
                frame = Image.effect_noise(size, 40).convert('RGB')
                path = save_screenshot(frame, settings, framed_ui=True)
                with Image.open(path) as image:
                    self.assertEqual(image.size, size)
                    self.assertEqual(image.tobytes(), frame.tobytes())
                with self.assertRaises(ValueError):
                    save_screenshot(frame, settings)
            with self.assertRaises(ValueError):
                save_screenshot(Image.new('RGB', (1920, 1080)), settings, framed_ui=True)

    def test_folder_and_size_persist_and_bad_settings_fall_back_to_defaults(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "settings" / "capture.json"
            settings = ScreenshotSettings((Path(directory) / "chosen folder").resolve(), 4)
            settings.save(path)
            self.assertEqual(ScreenshotSettings.load(path), settings)
            for value in ("broken JSON", "[]", json.dumps({"folder": 42, "scale": True}),
                          json.dumps({"folder": "relative", "scale": 99})):
                path.write_text(value, encoding="utf-8")
                self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings())
            self.assertEqual(ScreenshotSettings.load(path.with_name("missing.json")), ScreenshotSettings())

    def test_legacy_and_invalid_capture_flags_keep_the_other_preferences(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'capture.json'
            folder = (Path(directory) / 'shots').resolve()
            for flags, expected in (({}, (False, False)),
                                    (dict(include_ui=True, include_filter='false'), (True, False)),
                                    (dict(include_ui=1, include_filter=True), (False, True))):
                with self.subTest(flags=flags):
                    path.write_text(json.dumps(dict(folder=str(folder), scale=2, **flags)), encoding='utf-8')
                    self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings(folder, 2, *expected))

    def test_failed_png_write_does_not_leave_a_partial_file(self):
        with TemporaryDirectory() as directory:
            settings = ScreenshotSettings(Path(directory), 1)
            with patch.object(Image.Image, "save", side_effect=OSError("Disk full")):
                with self.assertRaises(OSError):
                    save_screenshot(Image.new("RGBA", (512, 384)), settings)
            self.assertEqual(list(Path(directory).iterdir()), [])


class CaptureMenuTests(unittest.TestCase):
    def test_size_folder_capture_and_close_are_keyboard_and_mouse_accessible(self):
        menu = GameMenu(page="screenshots", return_to_menu=False)
        menu.key("Return")
        menu.key("Down")
        menu.key("Return")
        self.assertEqual(menu.screenshot_scale, 4)
        self.assertFalse(menu.dropdown)
        menu.key("Down")
        self.assertEqual(menu.key("Return"), "screenshot_folder")
        menu.key("Left")
        self.assertEqual(menu.focus, 1)
        self.assertEqual(menu.click(150, menu.CAPTURE_CONTROLS[2][1] + 8), "screenshot")
        self.assertEqual(menu.click(290, menu.CAPTURE_CONTROLS[3][1] + 8), "close")

    def test_capture_controls_do_not_require_developer_tools(self):
        menu = GameMenu()
        self.assertNotIn("screenshots", {item.action for item in menu.items})
        self.assertNotIn("development", {item.action for item in menu.items})
        menu.show_page("screenshots")
        menu.focus = 2
        self.assertEqual(menu.activate(), "screenshot")

    def test_escape_cancels_the_size_popup_before_closing_screenshot_controls(self):
        menu = GameMenu(page="screenshots", return_to_menu=False)
        menu.key("Return")
        menu.key("Down")
        menu.key("Escape")
        self.assertEqual(menu.screenshot_scale, 3)
        self.assertEqual(menu.page, "screenshots")
        self.assertEqual(menu.key("Escape"), "close")


class WindowScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.host = WindowControls()
        self.host.root = Mock()
        self.host.status = Mock()
        self.host.render = Mock()
        self.host.clear_keys = Mock()
        self.host.window_keys_down = set()
        self.host.pause_resume_keys = set()
        self.host.paused = True
        self.host.dev_menu = None
        self.host.game_menu = GameMenu(page="screenshots")
        self.host.screenshot_settings = ScreenshotSettings()
        self.host.screenshot_viewport = Image.new("RGBA", (512, 384), "blue")

    def queue_filtered_capture(self, directory):
        host = self.host
        host.shaders = SimpleNamespace(active=None)
        host.display_filter = 'crt_mac'
        host.native_viewport = host.screenshot_viewport
        host.screenshot_settings = ScreenshotSettings(Path(directory), 1)
        host.game_menu, host.paused = None, False
        event = SimpleNamespace(keysym='F8', state=1)
        with patch('pop2.window_controls.display_frame', return_value=Image.new('RGB', (510, 384), 'red')):
            self.assertEqual(host.dev_key_press(event), 'break')
            host.dev_key_release(event)
        self.assertIsNotNone(host.pending_png)
        host.render.assert_not_called()

    def test_shift_f8_then_clean_f8_order_files_with_same_timestamp(self):
        with TemporaryDirectory() as directory, patch('pop2.screenshots.datetime') as clock:
            clock.now.return_value.strftime.return_value = 'same'
            self.queue_filtered_capture(directory)
            second = self.host.capture_screenshot()
            self.assertIsNone(self.host.pending_png)
            self.assertIsNone(self.host.png_after_id)
            self.assertEqual(second.name, 'PoP2_same_1.png')
            with Image.open(second.with_name('PoP2_same.png')) as first, Image.open(second) as clean:
                self.assertEqual(first.getpixel((0, 0)), (255, 0, 0))
                self.assertEqual(clean.getpixel((0, 0)), (0, 0, 255))

    def test_pending_capture_is_flushed_once_when_the_window_detaches_without_a_redraw(self):
        host = self.host
        with TemporaryDirectory() as directory, patch.object(host, 'dispose_screenshot_gallery'):
            self.queue_filtered_capture(directory)
            host.destroy_screenshot_gallery(SimpleNamespace(widget=object()))
            self.assertIsNotNone(host.pending_png)
            for _ in range(2):
                host.destroy_screenshot_gallery(SimpleNamespace(widget=host.root))
            self.assertEqual(len(list(Path(directory).glob('*.png'))), 1)
            self.assertIsNone(host.pending_png)
            host.root.after_cancel.assert_called_once()
            host.render.assert_not_called()

    def test_failed_background_compression_does_not_publish_a_file_or_confirm_success(self):
        host = self.host
        with TemporaryDirectory() as directory, patch('pop2.screenshots._encode_png', side_effect=OSError('bad PNG')), \
                patch.object(host, 'show_screenshot_toast') as notice:
            self.queue_filtered_capture(directory)
            host.finish_pending_png()
            self.assertIsNone(host.pending_png)
            self.assertEqual(list(Path(directory).iterdir()), [])
            host.status.set.assert_called_once_with('bad PNG')
            notice.assert_called_once()
            self.assertTrue(notice.call_args.kwargs['error'])

    def test_gallery_remembers_each_checkbox_immediately_and_keeps_both_when_resizing(self):
        host = self.host
        with TemporaryDirectory() as directory, patch.object(host, 'redraw_screenshot_gallery'):
            folder = Path(directory).resolve()
            path = folder / 'settings.json'
            host.screenshot_settings = ScreenshotSettings(folder, 2)
            host.install_screenshot_gallery()
            gallery = host.game_menu.screenshot_gallery
            self.addCleanup(gallery.close)
            save = ScreenshotSettings.save
            with patch.object(ScreenshotSettings, 'save', autospec=True,
                              side_effect=lambda settings: save(settings, path)) as write:
                gallery.focus = 5
                host.apply_game_action(gallery.key('space'))
                self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings(folder, 2, False, True))
                host.apply_game_action(gallery.click(*gallery.INCLUDE_UI[:2]))
                self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings(folder, 2, True, True))
                host.apply_game_action(gallery.click(*gallery.SCALES[3][:2]))
                self.assertEqual(ScreenshotSettings.load(path), ScreenshotSettings(folder, 4, True, True))
                host.apply_game_action(gallery.click(*gallery.INCLUDE_FILTER[:2]))
                host.apply_game_action(gallery.key('Tab'))
                self.assertEqual(write.call_count, 4)

            restarted = WindowControls()
            restarted.root = Mock()
            restarted.game_menu = GameMenu(page='screenshots')
            restarted.screenshot_settings = ScreenshotSettings.load(path)
            restarted.install_screenshot_gallery()
            restored = restarted.game_menu.screenshot_gallery
            self.addCleanup(restored.close)
            self.assertEqual((restored.include_ui, restored.include_filter, restored.scale), (True, False, 4))

    def test_failed_checkbox_save_warns_and_keeps_options_for_this_session(self):
        host = self.host
        with TemporaryDirectory() as directory, patch.object(host, 'redraw_screenshot_gallery'), \
                patch.object(ScreenshotSettings, 'save', side_effect=PermissionError()):
            host.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            host.install_screenshot_gallery()
            gallery = host.game_menu.screenshot_gallery
            self.addCleanup(gallery.close)
            host.apply_game_action(gallery.click(*gallery.INCLUDE_FILTER[:2]))
            self.assertTrue(gallery.include_filter)
            self.assertTrue(host.screenshot_settings.include_filter)
            self.assertIn('session only', gallery.error)
            self.assertEqual(host.screenshot_settings.scale, 2)

    def test_f8_does_not_repeat_resume_pause_or_skip_a_cutscene(self):
        host = self.host
        host.intro = object()
        with patch.object(host, "capture_screenshot") as capture:
            event = SimpleNamespace(keysym="F8", state=0)
            self.assertEqual(host.dev_key_press(event), "break")
            host.dev_key_press(event)
            capture.assert_called_once_with()
            self.assertTrue(host.paused)
            host.dev_key_release(event)
            host.dev_key_press(event)
            self.assertEqual(capture.call_count, 2)
            host.dev_key_release(event)
            host.dev_key_press(SimpleNamespace(keysym="F8", state=0x20000))
            self.assertEqual(capture.call_count, 2)

    def test_f2_toggles_screenshots_once_per_press_without_developer_availability(self):
        host = self.host
        with patch.object(host, "toggle_screenshot_menu") as toggle, \
                patch.object(host, "development_available", return_value=False) as available:
            event = SimpleNamespace(keysym="F2", state=0)
            host.dev_key_press(event)
            host.dev_key_press(event)
            toggle.assert_called_once_with(event)
            available.assert_not_called()
            host.dev_key_release(event)
            host.dev_key_press(event)
            self.assertEqual(toggle.call_count, 2)

    def test_shift_f8_captures_ui_once_without_resuming_or_changing_menu(self):
        host = self.host
        menu = host.game_menu
        with patch.object(host, "capture_screenshot") as capture:
            event = SimpleNamespace(keysym="F8", state=0x1)
            self.assertEqual(host.dev_key_press(event), "break")
            host.dev_key_press(event)
            capture.assert_called_once_with(include_ui=True)
            host.dev_key_release(event)
            for platform, modifiers in (('win32', (0x4, 0x40, 0x20000)),
                                        ('linux', (0x4, 0x40, 0x8)),
                                        ('darwin', (0x4, 0x8, 0x10))):
                with self.subTest(platform=platform), patch('sys.platform', platform):
                    for modifier in modifiers:
                        blocked = SimpleNamespace(keysym="F8", state=0x1 | modifier)
                        host.dev_key_press(blocked)
                        host.dev_key_release(blocked)
                    capture.assert_called_once_with(include_ui=True)
            # On Aqua Mod4 means Fn. It can be required to reach F8.
            capture.reset_mock()
            with patch('sys.platform', 'darwin'):
                fn = SimpleNamespace(keysym='F8', state=0x41)
                host.dev_key_press(fn)
                host.dev_key_press(fn)
                host.dev_key_release(fn)
            capture.assert_called_once_with(include_ui=True)
        self.assertIs(host.game_menu, menu)
        self.assertTrue(host.paused)

    def test_shift_f8_with_windows_lock_keys_still_selects_ui_capture(self):
        with patch("pop2.window_controls.sys.platform", "win32"), \
                patch.object(self.host, "capture_screenshot") as capture:
            for state in (0x1, 0x3, 0x9, 0xB):
                event = SimpleNamespace(keysym="F8", state=state)
                self.host.dev_key_press(event)
                self.host.dev_key_release(event)
            self.assertEqual(capture.call_count, 4)
            for call in capture.call_args_list:
                self.assertEqual(call.kwargs, {'include_ui': True})

    def test_capture_uses_clean_buffer_and_keeps_menu_and_pause(self):
        host = self.host
        host.native_viewport = Image.new("RGBA", (512, 384), "red")
        with TemporaryDirectory() as directory:
            host.screenshot_settings = ScreenshotSettings(Path(directory), 1)
            path = host.capture_screenshot()
            with Image.open(path) as image:
                self.assertEqual(image.getpixel((0, 0)), (0, 0, 255))
        self.assertTrue(host.paused)
        self.assertIsNotNone(host.game_menu)
        self.assertEqual(host.game_menu.screenshot_status, "PNG saved")

    def test_write_failure_keeps_menu_open_and_reports_inline_error(self):
        host = self.host
        with patch("pop2.window_controls.save_screenshot", side_effect=PermissionError()):
            self.assertIsNone(host.capture_screenshot())
        self.assertIn("Could not save", host.game_menu.error)
        self.assertTrue(host.paused)
        host.render.assert_called_once_with()

    def test_ui_capture_saves_presented_buffer_before_showing_new_toast(self):
        host = self.host
        host.native_viewport = Image.new("RGBA", (512, 384), "red")
        host.native_viewport.putpixel((100, 100), (255, 255, 255, 255))
        before = host.native_viewport.tobytes()
        host.render.side_effect = lambda: host.native_viewport.paste("green", (0, 0, 512, 384))
        with TemporaryDirectory() as directory:
            host.screenshot_settings = ScreenshotSettings(Path(directory), 2)
            path = host.capture_screenshot(include_ui=True)
            with Image.open(path) as image:
                expected = Image.frombytes("RGBA", (512, 384), before).crop(VISIBLE_VIEWPORT).convert("RGB")
                expected = expected.resize((1020, 768), Image.Resampling.NEAREST)
                self.assertEqual(image.tobytes(), expected.tobytes())
        self.assertTrue(host.paused)
        self.assertIsNotNone(host.game_menu)
        self.assertEqual(host.screenshot_viewport.getpixel((100, 100)), (0, 0, 255, 255))

    def test_ui_capture_without_presented_frame_does_not_silently_save_clean_buffer(self):
        self.host.native_viewport = None
        with patch("pop2.window_controls.save_screenshot") as save:
            self.assertIsNone(self.host.capture_screenshot(include_ui=True))
        save.assert_not_called()
        self.assertIn("Could not save", self.host.game_menu.error)

    def test_folder_picker_is_internal_and_cancel_preserves_pause_and_settings(self):
        host = self.host
        host.game_was_paused = False
        host.window_keys_down.add("Return")
        original = host.screenshot_settings.folder

        with TemporaryDirectory() as directory:
            host.screenshot_settings.folder = Path(directory)
            with patch.object(host, 'redraw_screenshot_gallery'), \
                    patch.object(ScreenshotSettings, 'save') as save:
                host.choose_screenshot_folder()
                gallery = host.game_menu.screenshot_gallery
                self.addCleanup(gallery.close)
                self.assertTrue(gallery.choosing)
                self.assertIn('Return', host.pause_resume_keys)
                gallery.draft = str(Path(directory) / 'not-created')
                gallery.key('Escape')
                self.assertFalse(gallery.choosing)
                self.assertFalse((Path(directory) / 'not-created').exists())
                save.assert_not_called()
                self.assertEqual(host.screenshot_settings.folder, Path(directory))
                self.assertFalse(host.game_was_paused)
            self.assertNotEqual(original, Path(directory))
        self.assertTrue(host.paused)


if __name__ == "__main__":
    unittest.main()
