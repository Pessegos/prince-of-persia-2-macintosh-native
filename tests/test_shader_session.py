"""Opt-in hidden-window checks at the real Display, Tk and screenshot boundaries."""

import gc
import os
import sys
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageTk

from pop2 import window_controls
from pop2.bitmap_presenter import CanvasBitmap
from pop2.game_ui import VISIBLE_VIEWPORT, fit_viewport
from pop2.preferences import DISPLAY_FILTERS, load_preferences
from pop2.screenshots import ScreenshotSettings
from pop2.slang.session import (
    ERRORS,
    ShaderSession,
    enable,
    menu_label,
    menu_name,
    prepare_display,
)
from tests import test_cutscene_viewer, test_game_menu
from tests.test_slang_worker import DLL, PASS, ROOT, SHADER


@unittest.skipUnless(ROOT and DLL, 'provide a local Slang collection and runtime for hidden-window tests')
class SessionTests(unittest.TestCase):
    press = test_game_menu.GameMenuSceneTests.press
    event = staticmethod(test_game_menu.GameMenuSceneTests.event)
    settle_screenshot_gallery = test_game_menu.GameMenuSceneTests.settle_screenshot_gallery
    displayed_screenshots = test_game_menu.GameMenuSceneTests.displayed_screenshots
    displayed_gallery = test_cutscene_viewer.ViewerSceneTests.displayed_gallery

    def setUp(self):
        # Reclaim any previous hidden Tk roots on their owner thread. A
        # collection in a screenshot worker can otherwise block that worker.
        gc.collect()
        # The window caches the installation when it creates its canvas.
        # Use the test presets then, even if a local library is also present.
        with patch.dict(os.environ, {'POP2_SLANG_RUNTIME': DLL, 'POP2_SLANG_ROOT': ROOT}):
            test_cutscene_viewer.ViewerSceneTests.setUp(self)
            scene = self.scene
            enable(scene, load_preferences().external_shader)
        self.assertEqual(scene.shader_installation, (Path(DLL), Path(ROOT)))
        self.assertEqual(scene.root.state(), 'withdrawn')
        self.faults = []
        scene.root.report_callback_exception = lambda *exc: self.faults.append(exc[1])
        self.addCleanup(self.assertEqual, self.faults, [])
        self.addCleanup(scene.root.update_idletasks)
        self.addCleanup(scene.close_game_menu)
        self.addCleanup(scene.close_dev_mode)
        for obj, attr, value in [(scene.canvas, 'winfo_width', 1400), (scene.canvas, 'winfo_height', 800),
                                 (scene, 'show_screenshot_toast', None), (ScreenshotSettings, 'save', None)]:
            p = patch.object(obj, attr, return_value=value)
            p.start()
            self.addCleanup(p.stop)
        scene.render()

    def wait(self):
        s = self.scene
        deadline = time.monotonic() + 40
        while s.shaders.loading and time.monotonic() < deadline:
            s.root.update()
            time.sleep(.005)
        self.assertFalse(s.shaders.loading)
        self.assertFalse(self.faults)

    def start(self, row, file=None):
        s = self.scene
        if not s.game_menu or s.game_menu.page != 'display':
            s.open_game_menu('display')
        menu = s.game_menu
        if not menu.shader_picker:
            menu.focus = 3
            self.press('Return')
        self.assertTrue(menu.shader_picker)
        menu.focus = row
        with patch('tkinter.filedialog.askopenfilename', return_value=str(file) if file else '') as picker:
            self.press('Return')
        self.assertEqual(picker.called, row == 2)
        return menu

    def select(self, name):
        s = self.scene
        menu = self.start({'aperture': 0, 'royale': 1}[name])
        self.wait()
        self.assertTrue(menu.preview_filter, menu.shader_error)
        self.press('Return')
        self.assertEqual(s.shaders.active.action, 'shader_' + name)
        self.assertFalse(menu.preview_filter)
        s.close_game_menu()

    def filtered(self, raw, size):
        shaders = self.scene.shaders
        return shaders.active.worker.render(raw, size, shaders.number)

    def presented(self, size, position=None):
        """Read the actual surface used for a mapped, filtered viewport."""
        s = self.scene
        if sys.platform == 'win32':
            self.assertIsNone(s.image_ref)
            bitmap = s.bitmap_presenter.bitmap
            self.assertEqual(bitmap.size, size)
            if position is not None:
                self.assertEqual(s.bitmap_presenter.position, position)
            stride = (size[0] * 3 + 3) & ~3
            return Image.frombytes('RGB', size, bitmap.tobytes(), 'raw', 'BGR', stride, -1)
        self.assertIsNone(s.bitmap_presenter)
        photo = ImageTk.getimage(s.image_ref).convert('RGB')
        self.assertEqual(photo.size, size)
        if position is not None:
            self.assertEqual(tuple(s.canvas.coords(s.canvas.find_all()[0])), tuple(position))
        return photo

    def test_shift_f8_on_royale_can_open_f2_before_the_file_is_ready(self):
        s = self.scene
        self.select('royale')
        s.paused = False
        s.render()
        with TemporaryDirectory() as d:
            s.screenshot_settings = ScreenshotSettings(Path(d), 2)
            raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
            expected = self.filtered(raw, (1020, 768)).convert('RGB')
            self.press('F8', state=1)
            self.assertIsNotNone(s.pending_png)
            self.assertFalse(s.paused)
            self.assertEqual(list(Path(d).iterdir()), [])
            s.show_screenshot_toast.assert_not_called()
            self.press('F2')
            deadline = time.monotonic() + 5
            while s.pending_png is not None and time.monotonic() < deadline:
                s.root.update()
                time.sleep(.002)
            self.assertIsNone(s.pending_png)
            gallery = self.settle_screenshot_gallery()
            self.assertEqual(len(gallery.entries), 1)
            path = gallery.entry.path
            s.show_screenshot_toast.assert_called_once_with(path.name)
            with Image.open(path) as png:
                self.assertEqual(png.size, expected.size)
                self.assertTrue(png.convert('RGB').tobytes() == expected.tobytes())
            s.close_game_menu()

    def test_compare_without_advancing_or_changing_saved_mode_until_applied(self):
        s = self.scene
        self.select('aperture')
        kept = s.shaders.active
        number = s.shaders.number
        before = load_preferences()
        self.assertEqual(before.display_filter, 'original')
        self.assertEqual(before.external_shader, kept.saved())
        menu = self.start(1)
        self.wait()
        candidate = s.shaders.candidate
        self.assertEqual(menu.preview_filter, candidate.key)
        self.assertEqual(menu.display_choices[candidate.key], 'CRT Royale')
        self.press('Up')
        for key in (kept.key, *reversed(DISPLAY_FILTERS), candidate.key):
            self.press('Left')
            self.assertEqual(window_controls.game_display(s), (key, True))
        self.assertEqual(s.shaders.number, number)
        self.press('Escape')
        self.assertIsNone(candidate.worker.process)
        self.assertIs(s.shaders.active, kept)
        self.assertEqual(load_preferences(), before)
        self.start(0)
        self.wait()
        self.assertEqual(menu.preview_filter, kept.key)
        self.assertEqual(len(menu.display_choices), 5)
        self.press('Escape')
        self.start(1)
        self.wait()
        self.press('Up')
        self.press('Return')
        self.assertTrue(load_preferences().integer_scaling)
        self.assertTrue(load_preferences().external_shader['progressive'])
        self.assertTrue(kept.worker.ready())  # the previous accepted preset stays available to the shortcut
        self.assertEqual(window_controls.game_display(s), (s.shaders.active.key, True))
        menu.focus = 0
        self.press('Return')
        self.press('Down')
        self.press('Return')
        self.assertEqual(load_preferences().external_shader, {})
        self.assertEqual(menu.display_filter, 'original')
        self.assertIsNone(s.shaders.active)
        self.assertIsNone(kept.worker.process)
        self.assertFalse(s.shaders.prepared)
        self.assertEqual(menu.display_choices, DISPLAY_FILTERS)

    def test_hotkey_cycles_only_ready_modes_both_ways_without_reloading_or_resuming(self):
        s = self.scene
        self.select('aperture')
        aperture = s.shaders.active
        self.select('royale')
        royale = s.shaders.active
        s.open_game_menu('display')
        s.integer_scaling = True
        number = s.shaders.number
        choices = [*DISPLAY_FILTERS, aperture.key, royale.key]
        with patch('pop2.slang.session.Presenter', side_effect=AssertionError('unexpected compilation')):
            for modifier, sequence in ((0x20001, choices), (0x20005, [*choices[-2::-1], royale.key])):
                for key in sequence:
                    self.assertEqual(self.press('F', state=modifier), 'break')
                    self.assertTrue(s.paused)
                    self.assertEqual(window_controls.game_display(s), (key, True))
                    self.assertEqual(s.game_menu.display_filter, key)
                    self.assertEqual(load_preferences().external_shader,
                                     s.shaders.active.saved() if s.shaders.active else {})
                    if key in DISPLAY_FILTERS:
                        self.assertEqual(load_preferences().display_filter, key)
        self.assertEqual(number, s.shaders.number)
        self.assertTrue(aperture.worker.ready() and royale.worker.ready())
        self.assertEqual(len(s.shaders.prepared), 2)
        s.close_game_menu()
        held = self.event('f', 0x20001)
        s.dev_key_press(held)
        s.dev_key_press(held)
        s.dev_key_release(held)
        self.assertEqual(window_controls.game_display(s), ('original', True))
        self.assertEqual(s.screenshot_toast, 'Filter: Original')
        for state in (0x20000, 1, 0x20041):
            self.press('F', state=state)
            self.assertEqual(window_controls.game_display(s), ('original', True))
        self.press('F', state=0x20005)
        self.assertIs(s.shaders.active, royale)
        self.assertEqual(s.screenshot_toast, 'Filter: CRT Royale')
        s.shaders.close()
        self.assertIsNone(royale.worker.process)
        self.assertIsNone(aperture.worker.process)

    def test_hotkey_during_preview_keeps_the_accepted_chain_and_escape_restores_it(self):
        s = self.scene
        self.select('aperture')
        before, kept = load_preferences(), s.shaders.active
        menu = self.start(1)
        self.press('F', 0x20001)
        self.assertIs(s.shaders.active, kept)
        self.wait()
        preview = s.shaders.candidate
        self.press('F', 0x20005)
        self.assertEqual(menu.preview_filter, kept.key)
        self.press('F', 0x20001)
        self.assertEqual(menu.preview_filter, preview.key)
        self.press('Escape')
        self.assertEqual(load_preferences(), before)
        self.assertIsNone(preview.worker.process)
        self.assertIs(s.shaders.active, kept)
        self.assertEqual(s.shaders.prepared, [kept])

    def test_lost_inactive_worker_does_not_replace_the_working_filter(self):
        s = self.scene
        self.select('aperture')
        old = s.shaders.active
        self.select('royale')
        before, active = load_preferences(), s.shaders.active
        old.worker.process.terminate()
        old.worker.process.join(5)
        self.press('F', 0x20005)
        self.assertEqual(s.shaders.error, ERRORS['lost'])
        self.assertEqual(load_preferences(), before)
        self.assertEqual(s.shaders.prepared, [active])
        self.assertIs(s.shaders.active, active)
        self.assertIsNone(old.worker.process)
        self.press('F', 0x20005)
        self.assertEqual(window_controls.game_display(s)[0], 'crt_arcade')

    def test_file_can_join_the_cycle_after_apply_and_filter_row_releases_parked_workers(self):
        s = self.scene
        self.select('aperture')
        first = s.shaders.active
        self.select('royale')
        second = s.shaders.active
        folder = Path(self.directory.name)
        preset = folder / 'Custom.slangp'
        preset.write_text(PASS)
        (folder / 'pass.slang').write_text(SHADER)
        menu = self.start(2, preset)
        self.wait()
        self.assertEqual(s.shaders.prepared, [first, second])
        self.press('Return')
        last = s.shaders.active
        self.assertEqual(last.name, 'Custom')
        self.assertIsNone(first.worker.process)
        self.assertEqual(s.shaders.prepared, [second, last])
        self.press('F', 0x20001)
        self.assertEqual(menu.display_filter, 'original')
        menu.focus = 1
        self.press('Return')
        self.assertTrue(s.integer_scaling)
        self.assertEqual(s.shaders.prepared, [second, last])
        self.press('F', 0x20005)
        self.assertIs(s.shaders.active, last)
        self.press('F', 0x20001)
        menu.focus = 0
        self.press('Return')
        self.assertTrue(menu.dropdown)
        self.press('F', 0x20005)
        self.assertEqual(menu.display_filter, 'original')
        self.press('Return')
        self.assertFalse(s.shaders.prepared)
        self.assertIsNone(last.worker.process)
        self.assertIsNone(second.worker.process)
        self.assertFalse(load_preferences().external_shader)

    def test_pointer_targets_follow_the_preview_and_its_unwarped_control_strip(self):
        s = self.scene
        s.open_game_menu('display')
        menu = s.game_menu

        def click(x, y):
            size, origin = fit_viewport(1400, 800, integer=window_controls.game_display(s)[1])
            s.dev_click(SimpleNamespace(num=1, x=round(origin[0] + (x - 1) * size[0] / 510),
                                        y=round(origin[1] + y * size[1] / 384)))

        def row(index):
            x, y, *_ = menu.row_rect(index)
            click(x + 10, y + 9)

        row(3)
        row(1)
        pending = s.shaders.loading
        row(3)
        self.assertIsNone(pending.worker.process)
        row(0)
        self.wait()
        candidate = s.shaders.candidate
        self.assertEqual(menu.preview_filter, candidate.key)
        click(166, 374)
        self.assertEqual(menu.preview_filter, 'original')
        click(10, 374)
        self.assertEqual(menu.preview_filter, candidate.key)
        for integer in (False, True):
            if integer:
                click(200, 374)
            self.assertEqual(menu.preview_integer, integer)
            screen = ImageTk.getimage(s.image_ref).convert('RGB')
            self.assertEqual(screen.size, fit_viewport(1400, 800, integer=integer)[0])
            top = round(364 * screen.height / 384)
            bar = screen.crop((0, top, screen.width, screen.height))
            raw = s.native_viewport.crop((1, 364, 511, 384)).convert('RGB')
            clean = raw.resize(bar.size, Image.Resampling.NEAREST)
            self.assertEqual(bar.tobytes(), clean.tobytes())
        click(345, 374)
        self.assertIs(s.shaders.active, candidate)
        self.assertTrue(s.integer_scaling)
        self.assertFalse(menu.preview_filter or menu.shader_picker)

    def test_preview_keeps_one_baseline_and_clean_controls_above_all_six_filters(self):
        s = self.scene
        self.select('aperture')
        menu = self.start(1)
        self.wait()
        self.assertEqual(len(menu.display_choices), 6)
        base = s.kept_menu_underlay().crop(VISIBLE_VIEWPORT)
        prefixes = {}
        with patch.object(s.canvas, 'winfo_ismapped', return_value=True), patch.object(CanvasBitmap, 'redraw'):
            for integer in (False, True):
                menu.preview_integer = integer
                size = fit_viewport(1400, 800, integer=integer)[0]
                top = round(menu.PREVIEW_TOP * size[1] / 384)
                controls = None
                for key, name in menu.display_choices.items():
                    menu.preview_filter = key
                    s.redraw_menu()
                    actual = self.presented(size)
                    raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
                    strip = raw.crop((0, menu.PREVIEW_TOP, 510, 384)).convert('RGB')
                    if name.startswith('CRT '):
                        x = 87 - s.ui_font.text(name).width // 2
                        prefixes[name] = strip.crop((x, 0, x + s.ui_font.text('CRT').width, 20)).tobytes()
                    bar = strip.resize((size[0], size[1] - top), Image.Resampling.NEAREST)
                    rest = strip.crop((175, 0, 510, 20)).tobytes()
                    if controls is not None:
                        self.assertEqual(rest, controls)
                    controls = rest
                    self.assertTrue(actual.crop((0, top, *size)).tobytes() == bar.tobytes(), name)
                    # The whole game, including the last twenty native rows,
                    # goes through the effect before the common bar is pasted.
                    game = window_controls.render_filter(s, base, size, key).convert('RGB')
                    self.assertTrue(actual.crop((0, 0, size[0], top)).tobytes()
                                    == game.crop((0, 0, size[0], top)).tobytes(), name)
                    photo = window_controls.display_frame(s, raw, size, key).convert('RGB')
                    self.assertTrue(photo.tobytes() == actual.tobytes(), name)
        self.assertEqual(len(prefixes), 4)
        self.assertEqual(len(set(prefixes.values())), 1)

    def test_cancel_file_load_shortcut_and_failed_file_leave_last_working_mode(self):
        s = self.scene
        # Match the trial launcher. A clean preview bar no longer starts
        # the game's trusted UI renderer as a side effect of drawing it.
        prepare_display(s)
        if sys.platform != 'win32':
            # On Unix the first built-in CRT selection creates this context.
            raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
            window_controls.render_filter(s, raw, (1020, 768), 'crt_mac')
        renderer = s.display_renderer
        gpu = renderer.gpu
        self.assertIsNotNone(gpu)
        self.select('aperture')
        kept = s.shaders.active
        self.assertIs(s.display_renderer.gpu, gpu)
        menu = self.start(2)
        self.assertFalse(menu.shader_loading or menu.shader_error)
        self.start(1)
        pending = s.shaders.loading
        self.press('Escape')
        self.assertFalse(menu.shader_loading)
        self.assertIsNone(pending.worker.process)
        self.start(2, Path(self.directory.name) / 'gone.slangp')
        self.wait()
        self.assertEqual(menu.shader_error, ERRORS['missing'])
        self.assertIs(s.shaders.active, kept)
        self.assertEqual(load_preferences().external_shader, kept.saved())
        self.start(1)
        pending = s.shaders.loading
        self.press('F1')
        self.assertIsNone(pending.worker.process)
        self.assertIs(s.shaders.active, kept)
        self.assertIs(s.display_renderer, renderer)
        self.assertIs(s.display_renderer.gpu, gpu)
        self.assertFalse(renderer.unavailable)
        s.close_game_menu()
        self.assertEqual(window_controls.game_display(s)[0], kept.key)

    def test_file_preview_restart_and_rejection_of_changed_resources(self):
        s = self.scene
        folder = Path(self.directory.name)
        preset = folder / 'Original.slangp'
        shader = folder / 'pass.slang'
        preset.write_text(PASS)
        shader.write_text(SHADER)
        menu = self.start(2, preset)
        self.wait()
        self.assertNotEqual(menu.display_choices[menu.preview_filter], 'Original')
        self.assertFalse(load_preferences().external_shader)
        self.press('Return')
        saved = load_preferences().external_shader
        self.assertEqual(Path(saved['path']), preset)
        self.assertFalse(saved['progressive'])
        menu.focus = 0
        self.assertIn(preset.name, menu.display_help())

        def restart():
            s.shaders.close()
            s.shaders = ShaderSession(s, DLL, ROOT)
            s.shaders.restore(saved)
            s.redraw_menu()
            self.assertTrue(menu.shader_loading)
            self.wait()

        restart()
        self.assertEqual(s.shaders.active.saved(), saved)
        shader.write_text(SHADER + '\n// changed\n')
        restart()
        self.assertIsNone(s.shaders.active)
        self.assertEqual(menu.shader_error, ERRORS['changed'])
        self.assertFalse(load_preferences().external_shader)
        self.assertEqual(menu.display_choices, DISPLAY_FILTERS)

    def test_long_file_names_keep_distinguishing_suffixes_and_fit_the_native_font(self):
        font = self.scene.ui_font
        names = [menu_name(Path('crt-simulated-very-long-display-' + ending + '.slangp'), font)
                 for ending in ('fast', 'slow')]
        self.assertNotEqual(*names)
        for name in names:
            self.assertLessEqual(font.text(name).width, 125)
        reserved = menu_name(Path('ORIGINAL.slangp'), font)
        self.assertNotEqual(reserved.lower(), 'original')
        self.assertNotEqual(menu_name(Path('ORIGINAL.slangp'), font, (reserved,)), reserved)
        filename = '液晶_' + 'W' * 200 + '.slangp'
        self.assertLessEqual(font.text(menu_label(filename, font, 322)).width, 322)

    def test_cancel_restoring_shader_is_not_overridden_later(self):
        s = self.scene
        self.select('aperture')
        saved = s.shaders.active.saved()
        s.shaders.close()
        s.shaders.restore(saved)
        pending = s.shaders.loading
        s.open_game_menu('display')
        self.assertTrue(s.game_menu.shader_loading)
        self.press('Escape')
        self.assertIsNone(pending.worker.process)
        self.assertFalse(load_preferences().external_shader)
        self.assertEqual(s.game_menu.page, 'display')
        self.assertFalse(s.game_menu.shader_loading)

    def test_lost_worker_before_and_after_apply_never_poisons_builtin_filters(self):
        s = self.scene
        s.open_game_menu('display')
        self.press('Return')
        self.press('Down')
        self.press('Return')
        self.assertEqual(s.display_filter, 'sharp')
        self.select('aperture')
        kept = s.shaders.active
        menu = self.start(1)
        self.wait()

        def kill(selection):
            process = selection.worker.process
            process.terminate()
            process.join(5)
            self.assertFalse(process.is_alive())

        self.press('Up')
        kill(s.shaders.candidate)
        self.press('Return')
        self.assertIs(s.shaders.active, kept)
        self.assertEqual(menu.shader_error, ERRORS['lost'])
        self.assertFalse(s.integer_scaling)
        s.close_game_menu()
        kill(kept)
        s.render()
        s.root.update()
        self.assertIsNone(s.shaders.active)
        self.assertEqual(window_controls.game_display(s)[0], 'sharp')
        self.assertFalse(s.display_renderer.unavailable)
        self.assertFalse(load_preferences().external_shader)

    def test_running_resize_and_paused_return_use_the_same_source(self):
        s = self.scene
        self.select('aperture')
        # Exercise DIB presentation or the Tk photo without painting a physical window.
        with patch.object(s, 'fullscreen', True), patch.object(CanvasBitmap, 'redraw'):
            number = s.shaders.number
            for canvas, integer in [((1280, 900), False), ((1920, 1080), True), ((1400, 800), False)]:
                s.integer_scaling = integer
                s.present_viewport(canvas)
                size, position = fit_viewport(*canvas, integer=integer)
                actual = self.presented(size, position)
                raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
                self.assertTrue(actual.tobytes() == self.filtered(raw, size).convert('RGB').tobytes())
                self.assertEqual(s.shaders.number, number)
            self.press('F1')
            self.assertIsNone(s.bitmap_presenter)
            self.assertEqual(s.shaders.number, number)

    def test_mapped_and_paused_windows_use_the_platform_presenter(self):
        s = self.scene
        self.select('royale')
        self.assertFalse(s.fullscreen or s.canvas.winfo_ismapped())
        self.assertIsNone(s.bitmap_presenter)
        with patch.object(s.canvas, 'winfo_ismapped', return_value=True), patch.object(CanvasBitmap, 'paint'):
            for canvas in [(1920, 1080), (1195, 900), (1020, 768)]:
                s.present_viewport(canvas)
                bitmap = s.bitmap_presenter
                size, position = fit_viewport(*canvas)
                frame = self.presented(size, position)
                raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
                self.assertTrue(frame.tobytes() == self.filtered(raw, size).convert('RGB').tobytes())
                s.expose_viewport()
                if sys.platform == 'win32':
                    self.assertIsNotNone(bitmap.after_id)
            self.press('p', state=0x20000)
            self.assertIs(s.bitmap_presenter, bitmap)
            self.check_presented_menu()
            s.open_game_menu('display')
            self.check_presented_menu()
            self.press('Return')
            self.press('Down')
            self.press('Return')
            if sys.platform == 'win32':
                self.assertIsNone(bitmap.after_id)
            self.press('p', state=0x20000)
            self.assertFalse(s.paused)
            self.assertIsNone(s.shaders.active)
            # A mapped trial uses the same fast live path even while
            # restoring a preset or comparing against an installed filter.
            self.presented(*fit_viewport(1400, 800, integer=s.integer_scaling))
            self.press('F1')
            self.assertIsNone(s.bitmap_presenter)
            self.assertIsNotNone(s.image_ref)

    def check_presented_menu(self):
        s = self.scene
        size = fit_viewport(s.canvas.winfo_width(), s.canvas.winfo_height(), integer=s.integer_scaling)[0]
        actual = self.presented(size)
        source = window_controls.viewport_source(s.native_viewport, VISIBLE_VIEWPORT, animated=s.menu_frame)
        self.assertTrue(actual.tobytes() == self.filtered(source, size).convert('RGB').tobytes())

    def test_missing_runtime_preserves_the_four_installed_choices(self):
        s = self.scene
        s.shaders.library = Path(self.directory.name) / 'librashader.dll'
        menu = self.start(0)
        self.wait()
        self.assertEqual(menu.shader_error, ERRORS['runtime'])
        self.assertIsNone(s.shaders.active)
        self.press('Escape')
        self.assertEqual(menu.display_choices, DISPLAY_FILTERS)
        menu.focus = 2
        self.press('Return')
        for key in (*tuple(DISPLAY_FILTERS)[1:], 'original'):
            self.press('Right')
            self.assertEqual(window_controls.game_display(s)[0], key)
        self.assertFalse(s.display_renderer.unavailable)

    def test_gallery_filter_menu_flags_and_both_shortcuts(self):
        s = self.scene
        for name in ('aperture', 'royale'):
            with self.subTest(name=name), TemporaryDirectory() as directory:
                self.select(name)
                folder = Path(directory)
                s.screenshot_settings = ScreenshotSettings(folder, 2)
                colour = (51, 153, 217)
                for i in range(8):
                    Image.new('RGB', (110 + i, 121), colour).save(folder / f'{i}.png')
                self.press('F2')
                gallery = self.settle_screenshot_gallery()
                raw = s.screenshot_viewport.crop(VISIBLE_VIEWPORT)
                clean = raw.convert('RGB').resize((1020, 768), Image.Resampling.NEAREST)
                filtered = self.filtered(raw, clean.size).convert('RGB')
                self.assertNotEqual(clean.tobytes(), filtered.tobytes())
                shown = np.asarray(self.displayed_screenshots())
                page = s.screenshot_gallery_frame[1]
                self.assertTrue(page.info.get('filter_coverage'))
                plain = np.asarray(page.convert('RGB'))
                self.assertGreater((shown[45:120] != plain[45:120]).sum(), 1000)
                np.testing.assert_array_equal(np.all(shown == colour, axis=2), np.all(plain == colour, axis=2))
                np.testing.assert_array_equal(shown, np.asarray(window_controls.display_page(s, page).convert('RGB')))
                for area in (gallery.LIST, gallery.PREVIEW):
                    x, y, right, bottom = gallery.pixel_rect(area, self.displayed_screenshots().size)
                    self.assertGreater(np.all(shown[y:bottom, x:right] == colour, axis=2).sum(), 1000)
                self.press('Right')
                self.settle_screenshot_gallery()
                with patch.object(window_controls.ImageChops, 'difference',
                                  wraps=window_controls.ImageChops.difference) as difference:
                    self.press('Left')
                    self.settle_screenshot_gallery()
                    self.assertFalse(any(call.args[0].size == page.size for call in difference.call_args_list))
                self.assertEqual(gallery.selected, 0)
                page = s.screenshot_gallery_frame[1]
                np.testing.assert_array_equal(np.asarray(self.displayed_screenshots()),
                                              np.asarray(window_controls.display_page(s, page).convert('RGB')))
                for menus, effect, key in [(False, False, False), (False, True, False),
                                           (True, True, False), (False, False, True),
                                           (True, False, False), (True, True, True)]:
                    gallery.focus = 12
                    if not key:
                        gallery.include_ui = menus
                        gallery.include_filter = effect
                    expected = filtered if effect else clean
                    if menus:
                        source = s.capture_menu_background(2, s.shaders.active.key if effect else 'original')
                        page = s.draw_screenshot_notice(gallery.draw(source, s.ui_font))
                        if effect:
                            page = window_controls.display_page(s, page, (-2, 0))
                        expected = page.crop((2, 0, 1022, 768)).convert('RGB')
                    if key:
                        self.press('F8', state=int(menus))
                    else:
                        s.apply_game_action(gallery.key('Return'))
                    self.settle_screenshot_gallery()
                    with Image.open(gallery.entry.path) as png:
                        self.assertEqual(png.size, clean.size)
                        self.assertTrue(png.tobytes() == expected.tobytes(), (name, menus, effect, key))
                self.assertFalse(s.shaders.error)
                self.press('F2')

    def test_external_curve_includes_native_menu_animation_in_photos_and_captures(self):
        from pop2 import menu_theme

        s = self.scene
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)
        motions = patch.dict(menu_theme._motions, clear=True)
        motions.start()
        self.addCleanup(motions.stop)
        self.select('royale')
        for theme in ('escher', 'crystal'):
            with self.subTest(theme=theme), patch.dict(os.environ, {'POP2_MENU_THEME': theme}), TemporaryDirectory() as d:
                s.close_game_menu()
                s.screenshot_settings = ScreenshotSettings(Path(d), 2)
                self.press('F1')
                number = s.shaders.number
                view = s.frame_motion_view
                name, _, whole, _ = s.menu_frame
                self.assertEqual(name, theme)
                raw = s.native_viewport.copy()
                for _ in range(120):
                    s.root.after_cancel(view.after_id)
                    view.tick()
                    if any(view.motion.parts()):
                        break
                self.assertTrue(any(view.motion.parts()))
                combined = raw.copy()
                for part in view.motion.parts():
                    if part:
                        x, y, image = part
                        combined.alpha_composite(image, (whole[0] + x, whole[1] + y))
                source = combined.crop(VISIBLE_VIEWPORT)
                expected = self.filtered(source, fit_viewport(1400, 800)[0]).convert('RGB')
                self.assertTrue(test_game_menu.window_photo(s) == expected.tobytes())
                self.assertFalse(view.items)  # No unfiltered duplicates over the curved image.
                self.assertTrue(raw.tobytes() == s.native_viewport.tobytes())
                with Image.open(s.capture_screenshot(include_ui=True)) as png:
                    self.assertTrue(png.convert('RGB').tobytes() == self.filtered(source, png.size).convert('RGB').tobytes())
                self.assertEqual(s.shaders.number, number)
                s.apply_game_action('options')
                self.assertEqual(window_controls.game_display(s)[0], s.shaders.active.key)
                # The wider options frame has no animated parts in some themes.
                frame = s.menu_frame
                motion = menu_theme.frame_motion(*frame[:2]) if frame else None
                self.assertEqual(view.repaint, s.present_viewport if motion else None)
                self.assertFalse(view.items)
                source = window_controls.viewport_source(s.native_viewport, VISIBLE_VIEWPORT, animated=frame)
                expected = self.filtered(source, fit_viewport(1400, 800)[0]).convert('RGB')
                self.assertTrue(test_game_menu.window_photo(s) == expected.tobytes())
                s.close_game_menu()
                self.assertIsNone(view.after_id)

    def test_native_pages_tools_map_and_viewer(self):
        s = self.scene
        for name in ('aperture', 'royale'):
            with self.subTest(name=name):
                self.select(name)
                self.press('F1')
                for focus in (1, 4, 7):
                    s.game_menu.focus = focus
                    s.redraw_menu()
                    raw = s.native_viewport.crop(VISIBLE_VIEWPORT)
                    expected = self.filtered(raw, fit_viewport(1400, 800)[0])
                    self.assertTrue(test_game_menu.window_photo(s) == expected.convert('RGB').tobytes(),
                                    (name, focus))
                s.apply_game_action('cutscenes')
                viewer = s.game_menu.cutscene_viewer
                for scroll in (0, 22, 81, 5):
                    viewer.scroll = viewer.scroll_target = scroll
                    s.present_viewport()
                    expected = s.cutscene_gallery_frame(s.image_ref_size, capture=True)
                    self.assertTrue(self.displayed_gallery().tobytes() == expected.convert('RGB').tobytes())
                s.close_game_menu()
                s.open_dev_mode()
                panel = s.native_viewport.crop(VISIBLE_VIEWPORT)
                self.assertFalse(s.dev_layered)
                expected = self.filtered(panel, fit_viewport(1400, 800)[0])
                self.assertTrue(test_game_menu.window_photo(s) == expected.convert('RGB').tobytes())
                s.dev_menu.open_map()
                s.redraw_dev_menu()
                for focus in (0, 5):
                    s.dev_menu.focus = focus
                    s.redraw_dev_menu()
                    raw = s.dev_map_frame[1]
                    expected = window_controls.display_page(s, raw).convert('RGB')
                    self.assertTrue(expected.tobytes() != raw.convert('RGB').tobytes())
                    self.assertTrue(ImageTk.getimage(s.image_ref).convert('RGB').tobytes() == expected.tobytes())
                s.close_dev_mode()
                self.assertFalse(s.shaders.error)

    def test_external_pattern_respects_coverage_origins_and_frozen_frame(self):
        s = self.scene
        image = Image.new('RGBA', (295, 148), (112, 137, 165, 255))
        image.paste((50, 93, 177, 0), (12, 8, 177, 112))
        for name, period in (('aperture', 2), ('royale', 3)):
            self.select(name)
            s.open_save_browser(load=True)
            active = s.shaders.active
            number = s.shaders.number
            self.assertTrue(s.save_menu_source[2].info.get('filter_coverage'))
            with patch.object(active.worker, 'render', wraps=active.worker.render) as render:
                whole = window_controls.display_page(s, image, (-3, 5), 901)
                pattern = s.shaders.pattern(active.key, 901)
                self.assertEqual(pattern.shape, (901, period, 3))
                self.assertEqual(whole.crop((12, 8, 177, 112)).convert('RGB').getcolors(), [(165 * 104, (50, 93, 177))])
                self.assertGreater(len(whole.crop((0, 0, 295, 8)).getcolors(3000)), 1)
                for box in ((0, 0, 22, 111), (1, 21, 240, 136), (41, 5, 245, 141)):
                    patch_image = window_controls.display_page(s, image.crop(box), (box[0] - 3, 5 + box[1]), 901)
                    self.assertTrue(patch_image.tobytes() == whole.crop(box).tobytes())
                self.assertEqual(render.call_count, 1)
                self.assertEqual(number, s.shaders.number)
                self.assertFalse(s.shaders.screen_failed)
                # A pass with no screen pattern still shows dragged pictures.
                active.screens[901] = None
                clean = window_controls.display_page(s, image, (-3, 5), 901)
                self.assertEqual(clean.mode, 'RGB')
                self.assertTrue(clean.tobytes() == image.convert('RGB').tobytes())
            s.close_game_menu()

    def test_external_gallery_drag_clipped_thumbnails_and_dialog(self):
        s = self.scene
        self.select('royale')
        colour = (51, 153, 217)
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            s.screenshot_settings = ScreenshotSettings(folder, 2)
            for i in range(18):
                Image.new('RGB', (110 + i, 121), colour).save(folder / f'{i}.png')
            self.press('F2')
            gallery = self.settle_screenshot_gallery()
            gallery.scroll = gallery.scroll_target = 21.5
            s.redraw_screenshot_gallery()
            s.schedule_screenshot_gallery()
            self.settle_screenshot_gallery()
            page = s.screenshot_gallery_frame[1]
            mask = np.all(np.asarray(page.convert('RGB')) == colour, axis=2)
            np.testing.assert_array_equal(np.all(np.asarray(self.displayed_screenshots()) == colour, axis=2), mask)
            with patch.object(s, 'dev_pointer', side_effect=lambda event: (event.x, event.y)):
                s.dev_click(SimpleNamespace(x=70, y=100, num=1))
                for x in (290, 291, 332):
                    s.dev_hover(SimpleNamespace(x=x, y=180))
                    self.assertTrue(gallery.dragging)
                    item = s.screenshot_held
                    self.assertIsNotNone(item)
                    drag = np.asarray(ImageTk.getimage(item[1]).convert('RGB'))
                    self.assertGreater(np.all(drag == colour, axis=2).sum(), 1000)
                self.press('Escape')
                self.assertFalse(gallery.dragging)
            gallery.deleting = True
            s.redraw_screenshot_gallery()
            page = s.screenshot_gallery_frame[1]
            panel = page.getchannel('A')
            l, t, r, b = gallery.pixel_rect(gallery.dialog_rect, page.size)
            self.assertEqual(panel.getpixel(((l + r) // 2, (t + b) // 2)), 255)
            self.assertGreater(np.sum((np.asarray(panel) == 0) & mask), 1000)
            self.assertEqual(len(list(folder.glob('*.png'))), 18)
            s.close_game_menu()
