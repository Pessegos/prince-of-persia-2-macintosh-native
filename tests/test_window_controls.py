import json
import subprocess
import sys
import textwrap
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from pop2.game_ui import VISIBLE_VIEWPORT, fit_viewport, viewport_point
from pop2.game_menu import GameMenu
from pop2.window_controls import WindowControls, alt_pressed, game_display, is_resume_key

from tests.desktop import ALT_WITH_LOCK, exclusive_desktop


class PresentationTests(unittest.TestCase):
    def test_native_movies_and_menus_share_the_game_filter_browsers_keep_their_own_layout(self):
        host = WindowControls()
        host.display_filter, host.integer_scaling = 'crt_mac', True
        for page in ('menu', 'options', 'sound', 'display', 'controls', 'hall'):
            host.game_menu = GameMenu(page=page)
            self.assertEqual(game_display(host), ('crt_mac', True))
        for page in ('saves', 'screenshots', 'cutscenes'):
            host.game_menu = GameMenu(page=page)
            self.assertEqual(game_display(host), ('crt_mac', False))
            self.assertEqual(game_display(host, background=True), ('crt_mac', True))
        host.cutscene_replay = object()
        self.assertEqual(game_display(host), ('crt_mac', True))
        host.game_menu = host.cutscene_replay = None
        host.dev_menu = object()
        self.assertEqual(game_display(host), ('crt_mac', False))
        self.assertEqual(game_display(host, background=True), ('crt_mac', True))

    def test_integer_backdrop_uses_window_coordinates_even_when_the_ui_is_odd_sized(self):
        host = WindowControls()
        host.screenshot_viewport = Image.new('RGBA', (512, 384), 'red')
        host.screenshot_viewport.paste('blue', VISIBLE_VIEWPORT)
        host.integer_scaling = True
        # An odd-width UI moves relative to the even-width game on a one-pixel resize.
        for width, height in ((1920, 1080), (1400, 801), (1401, 801), (801, 913), (401, 312)):
            with self.subTest(window=(width, height)):
                ui, pos = fit_viewport(width, height)
                size, origin = fit_viewport(width, height, integer=True)
                frame = host.menu_picture('dev_menu_source', ui, pos, (width, height))
                x, y = origin[0] - pos[0], origin[1] - pos[1]
                self.assertEqual(frame.size, ui)
                self.assertEqual(frame.getchannel('B').point(lambda v: 255 if v == 255 else 0).getbbox(),
                                 (x, y, x + size[0], y + size[1]))
                self.assertLess(frame.getchannel('R').getextrema()[1], 255)

    def test_fullscreen_intro_and_gameplay_reuse_bitmap_then_windowed_restores_tk(self):
        host = WindowControls()
        host.canvas = Mock()
        host.canvas.find_all.return_value = (1,)
        host.canvas.winfo_width.return_value = 3440
        host.canvas.winfo_height.return_value = 1440
        host.native_viewport = Image.new("RGBA", (512, 384), "red")
        host.intro, host.fullscreen = object(), True
        with patch("pop2.window_controls.sys.platform", "win32"), \
                patch("pop2.bitmap_presenter.CanvasBitmap") as bitmap, \
                patch("pop2.window_controls.ImageTk.PhotoImage", side_effect=lambda frame: frame):
            host.present_viewport()
            frame, origin = bitmap.return_value.present.call_args.args
            self.assertEqual((frame.size, origin), fit_viewport(3440, 1440))
            self.assertEqual(frame.mode, "RGB")
            self.assertIsNone(host.image_ref)
            host.expose_viewport()
            bitmap.return_value.redraw.assert_called_once()
            host.intro = None
            host.present_viewport()
            self.assertEqual(bitmap.return_value.present.call_count, 2)
            bitmap.return_value.close.assert_not_called()
            self.assertIsNone(host.image_ref)
            host.fullscreen = False
            host.present_viewport()
            bitmap.return_value.close.assert_called_once()
            self.assertIsNone(host.bitmap_presenter)
            self.assertIsNotNone(host.image_ref)

    def test_fullscreen_intro_menu_uses_tk_photo_and_resumes_bitmap_presenter(self):
        host = WindowControls()
        host.canvas = Mock()
        host.canvas.find_all.return_value = (1,)
        host.canvas.winfo_width.return_value = 3440
        host.canvas.winfo_height.return_value = 1440
        host.native_viewport = Image.new("RGBA", (512, 384), "red")
        host.intro, host.fullscreen, host.paused = object(), True, True
        host.integer_scaling = True
        host.game_menu = object()
        presenter = Mock()
        host.bitmap_presenter = presenter
        with patch("pop2.window_controls.sys.platform", "win32"), \
                patch("pop2.bitmap_presenter.CanvasBitmap") as bitmap, \
                patch("pop2.window_controls.photo_holder") as holder, \
                patch("pop2.window_controls.ImageTk.PhotoImage", side_effect=lambda frame: frame):
            host.present_viewport()
            presenter.close.assert_called_once_with(next_viewport=fit_viewport(3440, 1440, integer=True))
            self.assertIsNone(host.bitmap_presenter)
            self.assertIsNotNone(host.image_ref)
            self.assertEqual(host.canvas.itemconfigure.call_args.kwargs["image"], host.image_ref)

            host.paused = False
            host.game_menu = None
            photo = host.image_ref
            host.present_viewport()
            bitmap.return_value.present.assert_called_once()
            # The menu's photo is kept, prepared, for the next menu over the game.
            self.assertIsNone(host.image_ref)
            self.assertIs(host.spare_photos()[photo.size][0], photo)
            holder.assert_called_once_with(host.canvas, photo)

    def fullscreen_host(self, **state):
        host = WindowControls()
        host.canvas = Mock()
        host.canvas.find_all.return_value = (1,)
        host.canvas.winfo_width.return_value = 1020
        host.canvas.winfo_height.return_value = 768
        place = {}
        host.canvas.coords.side_effect = lambda item, *xy: place.update({item: xy}) if xy else place.get(item, ())
        host.root, host.status_label = Mock(), Mock()
        host.root.geometry.return_value, host.root.state.return_value = '1020x768+200+100', 'normal'
        host.native_viewport = Image.new('RGBA', (512, 384), 'red')
        host.fullscreen = host.paused = False
        host.game_menu = host.dev_menu = host.copy_challenge = host.image_ref = None
        for name, value in state.items():
            setattr(host, name, value)
        return host

    def test_a_still_picture_is_drawn_for_the_monitor_before_the_window_grows(self):
        # Windows shows the grown window's old pixels at its top-left until the canvas paints
        # again: the paused or menu picture used to be drawn for the new size only then.
        for still in ({'paused': True}, {'game_menu': object(), 'paused': True}):
            with self.subTest(still=still):
                host = self.fullscreen_host(**still)
                shown = []
                host.root.attributes.side_effect = lambda *args: shown.append(
                    (host.image_ref.size, host.canvas.coords.call_args.args))
                with patch('pop2.window_controls.sys.platform', 'win32'), \
                        patch('pop2.display_refresh.window_monitor_size', return_value=(3440, 1440)), \
                        patch('pop2.window_controls.remember'), \
                        patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=lambda frame: frame) as photo:
                    host.toggle_fullscreen()
                    size, origin = fit_viewport(3440, 1440)
                    self.assertEqual(shown, [(size, (1, *origin))])
                    made = photo.call_count
                    # The canvas grown, the drawing that follows finds the picture shown.
                    host.canvas.winfo_width.return_value, host.canvas.winfo_height.return_value = 3440, 1440
                    picture, moves = host.image_ref, host.canvas.coords.call_count
                    host.present_viewport()
                    self.assertIs(host.image_ref, picture)
                    self.assertEqual(photo.call_count, made)
                    self.assertEqual(host.canvas.coords.call_count, moves + 1)   # read, not moved

    def test_the_running_game_or_an_unknown_monitor_is_drawn_after_the_window_grows(self):
        for state, monitor in (({}, (3440, 1440)), ({'paused': True}, None)):
            with self.subTest(state=state, monitor=monitor):
                host = self.fullscreen_host(**state)
                host.root.attributes.side_effect = lambda *args: self.assertIsNone(host.image_ref)
                with patch('pop2.window_controls.sys.platform', 'win32'), \
                        patch('pop2.display_refresh.window_monitor_size', return_value=monitor) as size, \
                        patch('pop2.window_controls.remember'), \
                        patch('pop2.window_controls.ImageTk.PhotoImage', side_effect=lambda frame: frame):
                    host.toggle_fullscreen()
                self.assertEqual(size.call_count, 1 if state else 0)
                host.root.after_idle.assert_called_once_with(host.present_viewport)

    def test_presentation_crops_padding_before_nearest_neighbor_scaling(self):
        host = WindowControls()
        host.native_viewport = Image.new("RGB", (512, 384), "red")
        host.native_viewport.paste("blue", VISIBLE_VIEWPORT)
        host.native_viewport.putpixel((101, 100), (255, 255, 255))
        host.canvas = Mock()
        host.canvas.find_all.return_value = (1,)
        for width, height in ((1020, 768), (1920, 1080), (3440, 1440), (2560, 1070), (800, 900)):
            with self.subTest(size=(width, height)):
                host.canvas.winfo_width.return_value = width
                host.canvas.winfo_height.return_value = height
                with patch("pop2.window_controls.ImageTk.PhotoImage", side_effect=lambda frame: frame), \
                        patch("pop2.window_controls.photo_holder"):
                    host.present_viewport()
                size, origin = fit_viewport(width, height)
                self.assertEqual(host.image_ref.size, size)
                self.assertEqual({color for _count, color in host.image_ref.getcolors(2)},
                                 {(0, 0, 255), (255, 255, 255)})
                host.canvas.coords.assert_called_with(1, *origin)
                expected = host.native_viewport.crop(VISIBLE_VIEWPORT).resize(size, Image.Resampling.NEAREST)
                self.assertEqual(host.image_ref.tobytes(), expected.tobytes())

    def test_pointer_maps_visible_edges_to_composition_coordinates(self):
        size, origin = fit_viewport(3440, 1440)
        self.assertEqual(viewport_point(*origin, 3440, 1440), (1, 0))
        self.assertIsNone(viewport_point(origin[0] + size[0], 0, 3440, 1440))
        self.assertEqual(viewport_point(origin[0] + size[0] / 2, size[1] / 2,
                                        3440, 1440), (256, 192))

    def test_a_menu_s_changed_pixels_are_enlarged_as_the_whole_page_is(self):
        # Enlarging only a part (Image.resize with a source box) rounds differently: about
        # half the parts tried showed pixels the whole enlargement does not.
        import numpy
        from pop2.window_controls import nearest_axes

        source = Image.effect_noise((510, 384), 70).convert('RGB')
        pixels = numpy.asarray(source)
        for size in ((1912, 1440), (1020, 768), (800, 602), (1366, 1029), (511, 385), (510, 384), (2867, 2160)):
            with self.subTest(size=size):
                columns, rows = nearest_axes(source.size, size)
                whole = numpy.asarray(source.resize(size, Image.Resampling.NEAREST))
                self.assertTrue((pixels[rows][:, columns] == whole).all())

    def test_options_far_apart_are_compared_and_sent_as_separate_bands(self):
        import numpy
        from pop2.window_controls import changed_bands

        before = numpy.zeros((384, 510, 3), numpy.uint8)
        after = before.copy()
        self.assertEqual(changed_bands(before, after), [])
        after[100:112, 40:300] = 255    # the option the pointer left
        after[118:121, 60:90] = 9       # close enough to join it
        after[300:312, 200:470] = 255   # the option it reached
        self.assertEqual(changed_bands(before, after), [(40, 100, 300, 121), (200, 300, 470, 312)])

    def test_changes_far_apart_in_the_same_rows_are_sent_as_separate_boxes(self):
        import numpy
        from pop2.window_controls import changed_boxes

        before = numpy.zeros((384, 510), numpy.uint32)
        after = before.copy()
        self.assertEqual(changed_boxes(before, after), [])
        after[90:120, 60:100] = 1     # a stick's cap leaning, on the left
        after[104:110, 104:106] = 1   # close enough to join it
        after[110:122, 400:440] = 1   # the label it lit, on the right, in the same rows
        after[300:302, 200:210] = 1   # far below
        self.assertEqual(changed_boxes(before, after), [(60, 90, 106, 120), (400, 110, 440, 122),
                                                        (200, 300, 210, 302)])
        # Every changed pixel is in a box.
        covered = numpy.zeros(after.shape, bool)
        for left, top, right, bottom in changed_boxes(before, after):
            covered[top:bottom, left:right] = True
        self.assertTrue(covered[after != before].all())

    def test_only_the_exposed_part_of_a_moving_replay_preview_needs_restoring(self):
        import numpy
        from pop2.window_controls import changed_boxes, outside_box

        # Two high-resolution pictures may look identical in the native buffer.
        native = numpy.zeros((18, 30), numpy.uint32)
        old = 4, 3, 25, 16
        bands = changed_boxes(native, native, restore=old)
        for box in (old, (6, 3, 27, 16), (12, 9, 20, 12), (0, 0, 12, 9), (25, 0, 30, 18)):
            expected = numpy.zeros_like(native)
            expected[3:16, 4:25] = 1
            x, y, end, bottom = box
            expected[y:bottom, x:end] = 0
            actual = numpy.zeros_like(native)
            for left, top, right, bottom in outside_box(bands, box):
                actual[top:bottom, left:right] += 1
            numpy.testing.assert_array_equal(actual, expected)

    def test_leaving_two_clip_previews_restores_even_identical_small_pixels(self):
        from pop2.window_controls import NativePageShown, paste_replay_previews

        host = WindowControls()
        host.display_filter = 'original'
        host.image_ref = object()
        host.keep_photo_at = Mock()
        source = Image.new('RGBA', (510, 384), 'black')
        before = source.copy()
        for key, left in (('replay_preview', 63), ('replay_preview_end', 277)):
            card = Mock()
            card.fit.side_effect = lambda size: Image.new('RGBA', size, 'white')
            before.info[key] = (left, 68, left + 170, 190), card
        canvas = source.resize((1020, 768))
        cards = paste_replay_previews(host, before, canvas)
        previous = NativePageShown(host.image_ref, before, canvas.size, 'original',
                                   preview=cards[0], end_preview=cards[1])
        self.assertEqual(canvas.getpixel((700, 180)), (255, 255, 255, 255))

        def draw(photo, image, x, y):
            if not isinstance(image, Image.Image):
                image = Image.fromarray(image)
            canvas.paste(image, (x, y))

        with patch('pop2.window_controls.put_patch', side_effect=draw):
            self.assertTrue(host.patch_native_menu(previous, source, canvas.size, (0, 0), 'original', None, None))
        self.assertEqual(canvas.tobytes(), source.resize(canvas.size).tobytes())

    def test_preview_can_move_without_resampling_but_crt_pattern_follows_the_screen(self):
        from pop2.window_controls import NativePageShown, replay_patch

        picture = Mock()
        picture.fit.side_effect = lambda size: Image.new('RGBA', size)
        size = 1020, 768
        scene = SimpleNamespace(display_filter='original')
        first = Image.new('RGBA', (510, 384))
        first.info['replay_preview'] = (5, 209, 175, 331), picture
        moved = first.copy()
        moved.info['replay_preview'] = (12, 209, 182, 331), picture
        patch = replay_patch(scene, first, size)
        previous = NativePageShown(None, first, size, 'original', preview=patch)
        pixels, x, y = replay_patch(scene, moved, size, previous)
        picture.fit.assert_called_once_with((340, 244))
        self.assertIs(pixels, patch[0])
        self.assertEqual((x, y), (24, 418))
        scene.display_filter = 'crt_mac'
        scene.display_renderer = Mock(unavailable=False)
        previous = previous._replace(profile='crt_mac')
        replay_patch(scene, moved, size, previous)
        scene.display_renderer.interface.assert_called_once_with(unittest.mock.ANY, 'crt_mac', (24, 418), 768)


class SaveRenamePointerTests(unittest.TestCase):
    def test_name_hover_uses_hand_cursor_and_clears_tooltip_on_window_leave(self):
        from pathlib import Path
        from pop2.save_slots import SaveBrowser, SaveSlot

        browser = SaveBrowser((SaveSlot(Path('journey.pop2save'), 'My journey', True),))
        host = WindowControls()
        host.game_menu = GameMenu(page='saves', save_browser=browser)
        host.dev_menu = None
        host.root = FakeRoot()
        host.canvas = Mock()
        host.dev_pointer = Mock(return_value=(258, 280))
        host.menu_sound_target = Mock(return_value=None)
        host.redraw_save_menu = Mock()
        with patch('pop2.window_controls.refresh_pointer') as refresh:
            host.dev_hover(None)
            self.assertEqual(browser.hovered, 25)
            self.assertEqual(host.root.cursor, 'hand2')
            refresh.assert_called_once_with(host.root)
            host.redraw_save_menu.assert_called_once()
            host.dev_pointer_leave(None)
        self.assertIsNone(browser.hovered)
        self.assertEqual(host.root.cursor, '')
        self.assertEqual(host.redraw_save_menu.call_count, 2)
        host.canvas.configure.assert_not_called()


class FakeRoot:
    """A toplevel's cursor, as Tk keeps it."""
    def __init__(self, cursor=''):
        self.cursor = cursor
        self.changes = 0

    def cget(self, option):
        assert option == 'cursor'
        return self.cursor

    def configure(self, cursor):
        self.cursor = cursor
        self.changes += 1


class WindowCursorTests(unittest.TestCase):
    def test_only_the_visible_replay_label_keeps_the_pointer_in_fullscreen(self):
        host = WindowControls()
        host.fullscreen = True
        host.game_menu = host.dev_menu = host.copy_challenge = None
        host.root = FakeRoot('none')
        host.dev_pointer = Mock(return_value=(308, 375))
        host.render = Mock()
        with patch('pop2.window_controls.refresh_pointer'):
            host.set_retry_replay_bounds((311, 365, 437, 384))  # R
            self.assertEqual(host.root.cursor, '')
            host.dev_hover(None)
            self.assertFalse(host.retry_replay_hovered)
            host.set_retry_replay_bounds((306, 365, 442, 384))  # LB
            host.dev_hover(None)
            self.assertEqual(host.root.cursor, 'hand2')
            self.assertTrue(host.retry_replay_hovered)
            host.set_retry_replay_bounds(None)
            self.assertEqual(host.root.cursor, 'none')
            self.assertFalse(host.retry_replay_hovered)
            self.assertFalse(host.hit_retry_replay(None))

    def test_the_cursor_is_the_toplevels_and_the_canvas_is_never_configured(self):
        # Configuring the canvas, even with the cursor it had, made Tk paint all of it
        # again: about 8 ms at 3440x1440 for each option where the cursor changed.
        host = WindowControls()
        host.root, host.canvas = FakeRoot(), Mock()
        with patch('pop2.window_controls.refresh_pointer') as refresh:
            for cursor in ('hand2', 'hand2', 'fleur', '', ''):
                host.set_window_cursor(cursor)
                self.assertEqual(host.root.cursor, cursor)
        self.assertEqual(host.root.changes, 3, 'set only when it changes')
        self.assertEqual(refresh.call_count, 3, 'shown at once, not when the pointer next moves')
        host.canvas.configure.assert_not_called()

    def test_hidden_pointer_of_fullscreen_play_is_the_toplevels_too(self):
        host = WindowControls()
        host.root, host.canvas = FakeRoot('hand2'), Mock()
        host.fullscreen = True
        host.game_menu = host.dev_menu = host.copy_challenge = None
        with patch('pop2.window_controls.refresh_pointer'):
            host.update_cursor_visibility()
            self.assertEqual(host.root.cursor, 'none')
            host.game_menu = GameMenu()
            host.update_cursor_visibility()
            self.assertEqual(host.root.cursor, '')
            host.fullscreen = False
            host.game_menu = None
            host.update_cursor_visibility()
        self.assertEqual(host.root.cursor, '')
        host.canvas.configure.assert_not_called()

    def test_cutscene_cards_and_arrows_change_only_the_toplevels_cursor(self):
        host = WindowControls()
        host.root, host.canvas = FakeRoot(), Mock()
        host.game_menu = GameMenu(page='cutscenes')
        host.game_menu.cutscene_viewer = Mock(drag=None, hover=Mock(return_value=True))
        host.dev_menu = host.copy_challenge = host.cutscene_replay = None
        host.active_cutscene_gallery = Mock(return_value=host.game_menu.cutscene_viewer)
        host.dev_pointer = Mock(return_value=(30, 200))
        host.play_menu_sound = Mock()
        host.redraw_cutscene_gallery = Mock()
        with patch('pop2.window_controls.refresh_pointer'):
            for target, cursor in ((101, 'hand2'), (None, ''), (102, 'hand2')):
                host.menu_sound_target = Mock(return_value=target)
                host.dev_hover(None)
                self.assertEqual(host.root.cursor, cursor)
        self.assertEqual(host.redraw_cutscene_gallery.call_count, 3)
        host.canvas.configure.assert_not_called()


class CloseShortcutTests(unittest.TestCase):
    def test_alt_f4_closes_before_intro_pause_or_menu_input_filters(self):
        for mode in ("intro", "paused", "menu", "development", "gameplay"):
            for state, held in ((0x20000, set()), (ALT_WITH_LOCK, set()), (0, {"Alt_L"}), (0, {"Alt_R"})):
                with self.subTest(mode=mode, state=state, held=held):
                    host = WindowControls()
                    host.root = Mock()
                    host.window_keys_down = held | {"F4"}
                    host.pause_resume_keys = {"F4"}
                    host.intro = object() if mode == "intro" else None
                    host.paused = mode == "paused"
                    host.game_menu = object() if mode == "menu" else None
                    host.dev_menu = object() if mode == "development" else None
                    event = SimpleNamespace(keysym="F4", state=state, char="")
                    self.assertEqual(host.dev_key_press(event), "break")
                    host.root.destroy.assert_called_once_with()

    def test_f4_without_alt_does_not_close_the_intro(self):
        host = WindowControls()
        host.root = Mock()
        host.window_keys_down = set()
        host.pause_resume_keys = set()
        host.game_menu = host.dev_menu = None
        host.paused = False
        host.intro = object()
        self.assertEqual(host.dev_key_press(SimpleNamespace(keysym="F4", state=0, char="")), "break")
        host.root.destroy.assert_not_called()


class WheelTests(unittest.TestCase):
    def test_gallery_gets_a_whole_step_on_aqua_and_preserves_partial_windows_input(self):
        from pop2.cutscene_gallery import CutsceneGallery

        host = WindowControls()
        shelf = SimpleNamespace(PITCH=160, scroll_target=0, max_scroll=600)
        shelf.wheel = lambda steps: CutsceneGallery.wheel(shelf, steps)
        host.game_menu = SimpleNamespace(page='cutscenes', cutscene_viewer=shelf)
        host.redraw_cutscene_gallery = Mock()
        with patch('sys.platform', 'darwin'):
            event = SimpleNamespace(delta=-1)
            host.mouse_wheel(event)
            self.assertEqual(event.delta, -1)
            self.assertEqual(shelf.scroll_target, 88)
            host.mouse_wheel(SimpleNamespace(delta=0))
            self.assertEqual(shelf.scroll_target, 88)
        with patch('sys.platform', 'win32'):
            host.mouse_wheel(SimpleNamespace(delta=-60))
            self.assertEqual(shelf.scroll_target, 132)
        host.dev_scroll(SimpleNamespace(num=4))
        self.assertEqual(shelf.scroll_target, 44)
        host.dev_scroll(SimpleNamespace(num=5))
        self.assertEqual(shelf.scroll_target, 132)

    def test_aqua_can_scroll_the_screenshot_folder_picker_one_tick_at_a_time(self):
        from pop2.screenshot_gallery import ScreenshotGallery

        host = WindowControls()
        gallery = SimpleNamespace(choosing=True, deleting=False, FOLDER_LIST=(0, 0, 60, 60),
                                  contains=lambda *args: True, folders=range(16), folder_offset=0)
        gallery.wheel = lambda steps: ScreenshotGallery.wheel(gallery, steps)
        host.dev_pointer = Mock(return_value=(15, 15))
        host.redraw_screenshot_gallery = host.schedule_screenshot_gallery = Mock()
        host.game_menu = SimpleNamespace(page='screenshots', screenshot_gallery=gallery)
        with patch('sys.platform', 'darwin'):
            host.mouse_wheel(SimpleNamespace(delta=-1))
            self.assertEqual(gallery.folder_offset, 3)
            host.mouse_wheel(SimpleNamespace(delta=1))
            self.assertEqual(gallery.folder_offset, 0)


class ModifierKeyTests(unittest.TestCase):
    def setUp(self):
        self.host = WindowControls()
        self.host.root = Mock()
        self.host.window_keys_down = set()
        self.host.pause_resume_keys = set()
        self.host.game_menu = self.host.dev_menu = None
        self.host.paused = False
        self.host.intro = object()
        self.host.finish_intro = Mock()
        self.host.apply_game_action = Mock()
        self.host.open_game_menu = Mock()
        self.host.capture_screenshot = Mock()

    def press(self, key, state):
        event = SimpleNamespace(keysym=key, state=state, char="")
        result = self.host.dev_key_press(event)
        self.host.dev_key_release(event)
        return result

    def test_alt_masks_are_platform_specific_and_held_alt_is_preserved(self):
        for platform, states in (("win32", ((8, False), (16, True), (0x20000, True))),
                                 ("darwin", ((8, False), (16, True), (0x20000, True))),
                                 ("linux", ((8, True), (16, False), (0x20000, True)))):
            with patch("pop2.window_controls.sys.platform", platform):
                for state, expected in states:
                    with self.subTest(platform=platform, state=state):
                        self.assertEqual(alt_pressed(SimpleNamespace(state=state)), expected)
                for held in ({"Alt_L"}, {"Alt_R"}):
                    self.assertTrue(alt_pressed(SimpleNamespace(state=0), held))

    @patch('sys.platform', 'darwin')
    def test_mac_command_skips_game_commands_option_opens_hall_and_fn_allows_f8(self):
        self.press('h', 8)
        self.press('q', 8)
        self.press('space', 8)
        self.press('F4', 8)
        self.press('F4', 0x18)
        self.host.root.destroy.assert_not_called()
        self.host.apply_game_action.assert_not_called()
        self.host.finish_intro.assert_not_called()
        self.press('h', 16)
        self.host.apply_game_action.assert_called_once_with('hall')
        self.press('F8', 0x40)
        self.host.capture_screenshot.assert_called_once_with()
        self.press('F4', 0x50)
        self.host.root.destroy.assert_called_once_with()

    @patch('sys.platform', 'darwin')
    def test_mac_option_letter_tracks_the_layout_and_release_after_option(self):
        self.host.next_display_filter = Mock()
        self.host.next_music_source = Mock()
        for letter, virtual, symbol, state, action, step in (
                ('f', 3, 'U00CF', 0x11, self.host.next_display_filter, 1),
                ('m', 46, 'U00C2', 0x15, self.host.next_music_source, -1)):
            down = SimpleNamespace(keysym=symbol, state=state, keycode=(virtual << 24) | (3 << 22))
            up = SimpleNamespace(keysym=letter, state=0, keycode=(virtual << 24) | ord(letter))
            with patch('pop2.mac_keyboard.shortcut_letter', return_value=letter) as lookup:
                self.host.dev_key_press(down)
                self.host.dev_key_press(down)
                self.host.dev_key_release(up)
                lookup.assert_called_once_with(virtual)
            action.assert_called_once_with(step)
            self.assertFalse(self.host.window_keys_down)
            self.assertFalse(self.host.held_keys())
            self.assertFalse(self.host._aqua_held)

    @patch('sys.platform', 'darwin')
    def test_mac_option_types_in_names_and_command_v_pastes(self):
        browser = SimpleNamespace(editing=True, anchor=0, caret=0, edit_text=Mock())
        self.host.root.clipboard_get.return_value = 'Pess'
        self.host.game_menu = SimpleNamespace(page='saves', save_browser=browser, key=Mock())
        self.host.window_keys_down.add('Alt_L')
        event = SimpleNamespace(keysym='oslash', char=chr(248), state=16, keycode=(31 << 24) | 248)
        with patch('pop2.mac_keyboard.shortcut_letter') as lookup:
            self.host.dev_key_press(event)
            self.host.dev_key_release(event)
            lookup.assert_not_called()
        self.host.game_menu.key.assert_called_once_with('oslash', False, chr(248), False)
        self.host.window_keys_down.clear()
        self.press('v', 8)
        browser.edit_text.assert_called_once_with('', 'Pess')

    @unittest.skipUnless(sys.platform == 'darwin', 'Aqua keyboard layout')
    def test_installed_mac_layout_and_fullscreen_binding(self):
        from pop2.mac_keyboard import shortcut_letter

        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        root.bind('<Option-Return>', lambda _event: None)
        letters = {shortcut_letter(code) for code in range(51)}
        self.assertTrue({'f', 'm', 'h', 'o'}.issubset(letters), letters)

    def test_windows_lock_states_allow_space_to_skip_and_never_turn_letters_into_commands(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            for state in (0x8, 0xA, 0x28, 0x2A):
                with self.subTest(state=state):
                    self.press("space", state)
                    for key in ("s", "S", "n", "r", "t", "m", "o", "h", "v"):
                        self.press(key, state)
                    self.press("Return", state)
                    self.press("F4", state)
            self.assertEqual(self.host.finish_intro.call_count, 4)
            self.host.apply_game_action.assert_not_called()
            self.host.open_game_menu.assert_not_called()
            self.host.root.destroy.assert_not_called()

    def test_windows_numlock_allows_screenshots_and_menu_activation(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            self.press("F8", 8)
            self.host.capture_screenshot.assert_called_once_with()
            self.host.game_menu = GameMenu()
            self.host.paused = True
            self.assertEqual(self.press("Return", 8), "break")
            self.host.apply_game_action.assert_called_once_with("resume")

    def test_alt_l_and_alt_o_are_load_aliases_without_changing_f1_label(self):
        for key in ('l', 'L', 'o', 'O'):
            self.press(key, 0x20000)
        self.assertEqual(self.host.apply_game_action.call_count, 4)
        for call in self.host.apply_game_action.call_args_list:
            self.assertEqual(call.args, ('open',))
        self.assertEqual(next(item.shortcut for item in GameMenu().items if item.action == 'open'), 'Alt+O')

    def test_windows_numlock_does_not_prevent_pause_resume(self):
        self.host.paused = True
        self.host.set_paused = Mock(side_effect=lambda value: setattr(self.host, "paused", value))
        with patch("pop2.window_controls.sys.platform", "win32"):
            self.press("space", 8)
        self.host.set_paused.assert_called_once_with(False)
        self.host.finish_intro.assert_not_called()

    def test_windows_real_alt_still_blocks_skip_and_invokes_shortcuts_with_numlock(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            for state in (0x10, 0x18, 0x20000, 0x20008):
                self.press("space", state)
                self.press("s", state)
                self.assertIsNone(self.press("Return", state))
        self.host.finish_intro.assert_not_called()
        self.assertEqual(self.host.apply_game_action.call_count, 4)
        self.host.apply_game_action.assert_called_with("save")

    @unittest.skipUnless(sys.platform == "win32", "Windows Tk modifier states")
    @exclusive_desktop('focused real Tk key events')
    def test_real_tk_events_distinguish_numlock_from_alt(self):
        result = subprocess.run([sys.executable, "-c", textwrap.dedent("""
            import tkinter as tk
            from tests.test_window_controls import ModifierKeyTests

            fixture = ModifierKeyTests()
            fixture.setUp()
            host = fixture.host
            root = tk.Tk()
            host.root = root
            root.bind('<KeyPress>', host.dev_key_press)
            root.bind('<KeyRelease>', host.dev_key_release)
            try:
                root.update()
                root.focus_force()
                root.update()
                def key(symbol, state):
                    root.event_generate('<KeyPress>', keysym=symbol, state=state)
                    root.event_generate('<KeyRelease>', keysym=symbol, state=state)
                for state in (0, 8, 0xA, 0x28, 0x2A):
                    key('space', state)
                    key('s', state)
                assert host.finish_intro.call_count == 5
                host.apply_game_action.assert_not_called()
                for state in (0x20000, 0x20008):
                    key('space', state)
                    key('s', state)
                assert host.finish_intro.call_count == 5
                assert host.apply_game_action.call_count == 2
                host.apply_game_action.assert_called_with('save')
            finally:
                root.destroy()
        """)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")


class ResumeKeyTests(unittest.TestCase):
    def test_directional_resume_press_and_release_reach_gameplay_only(self):
        for key in ("Left", "Right", "Up", "Down"):
            for mode in ("gameplay", "intro", "demo", "death", "complete"):
                with self.subTest(key=key, mode=mode):
                    host = WindowControls()
                    host.window_keys_down = set()
                    host.pause_resume_keys = set()
                    host.game_menu = host.dev_menu = None
                    host.paused = True
                    host.intro = object() if mode == "intro" else None
                    host.demo = object() if mode == "demo" else None
                    host.level_complete = mode == "complete"
                    host.death = SimpleNamespace(counter=0 if mode == "death" else -1)
                    host.set_paused = Mock(side_effect=lambda value: setattr(host, "paused", value))
                    event = SimpleNamespace(keysym=key, char="", state=0)
                    expected = None if mode == "gameplay" else "break"
                    self.assertEqual(host.dev_key_press(event), expected)
                    host.set_paused.assert_called_once_with(False)
                    self.assertEqual(key in host.pause_resume_keys, mode != "gameplay")
                    self.assertEqual(host.dev_key_release(event), expected)
                    self.assertNotIn(key, host.window_keys_down)

    @unittest.skipUnless(sys.platform == "win32", "Windows virtual-key events")
    @exclusive_desktop('a mapped, focused root receiving key events')
    def test_windows_tk_media_and_navigation_events_cannot_resume(self):
        result = subprocess.run([sys.executable, "-c", textwrap.dedent("""
            import json
            import tkinter as tk
            from pop2.window_controls import is_resume_key

            root = tk.Tk()
            root.withdraw()
            seen = []
            root.bind('<KeyPress>', lambda e: seen.append([e.keycode, is_resume_key(e)]))
            root.deiconify()
            root.update()
            root.focus_force()
            root.update()
            for code in (*range(0xAD, 0xB4), 0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E, 0x41):
                root.event_generate('<KeyPress>', keycode=code)
                root.event_generate('<KeyRelease>', keycode=code)
            root.destroy()
            print(json.dumps(seen))
        """)], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        expected = [[code, False] for code in
                    (*range(0xAD, 0xB4), 0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E)]
        self.assertEqual(json.loads(result.stdout), [*expected, [0x41, True]])

    def test_windows_media_and_browser_codes_cannot_resume_even_with_printable_text(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            for code in range(0xA6, 0xB8):
                with self.subTest(code=code):
                    event = SimpleNamespace(keysym="a", char="a", keycode=code, state=0)
                    self.assertFalse(is_resume_key(event))

    def test_navigation_keys_cannot_resume_even_with_printable_text(self):
        for key in ("Insert", "Delete", "Home", "End", "Prior", "Next",
                    "KP_Insert", "KP_Delete", "KP_Home", "KP_End", "KP_Prior", "KP_Next"):
            with self.subTest(key=key):
                event = SimpleNamespace(keysym=key, char="x", state=0)
                self.assertFalse(is_resume_key(event))
        with patch("pop2.window_controls.sys.platform", "win32"):
            for code in (0x21, 0x22, 0x23, 0x24, 0x2D, 0x2E):
                with self.subTest(code=code):
                    event = SimpleNamespace(keysym="a", char="a", keycode=code, state=0)
                    self.assertFalse(is_resume_key(event))

    def test_special_and_unknown_symbols_never_resume_via_the_character_fallback(self):
        for key in ("XF86AudioMute", "XF86AudioLowerVolume", "XF86AudioRaiseVolume",
                    "XF86AudioPlay", "F12", "Control_L", "Caps_Lock", "??", "NoSymbol"):
            with self.subTest(key=key):
                self.assertFalse(is_resume_key(SimpleNamespace(keysym=key, char="x", state=0)))

    def test_windows_text_arrows_and_keypad_still_resume(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            for key, char, code in (("a", "a", 0x41), ("A", "A", 0x41),
                                    ("ccedilla", "\u00e7", 0xBA), ("less", "<", 0xE2),
                                    ("period", ".", 0xBE), ("space", " ", 0x20),
                                    ("Left", "", 0x25), ("KP_0", "0", 0x60),
                                    ("Return", "\r", 0x0D)):
                with self.subTest(key=key):
                    self.assertTrue(is_resume_key(
                        SimpleNamespace(keysym=key, char=char, keycode=code, state=0)))

    def test_non_windows_keycodes_are_not_interpreted_as_virtual_keys(self):
        with patch("pop2.window_controls.sys.platform", "linux"):
            self.assertTrue(is_resume_key(
                SimpleNamespace(keysym="minus", char="-", keycode=0x2D, state=0)))

    def test_windows_lock_flags_do_not_block_text_or_directional_resume(self):
        with patch("pop2.window_controls.sys.platform", "win32"):
            for key in ("space", "s", "Left", "Right", "Up", "Down"):
                for state in (8, 0xA, 0x28, 0x2A):
                    with self.subTest(key=key, state=state):
                        self.assertTrue(is_resume_key(SimpleNamespace(keysym=key, char="", state=state)))


class ExternalCaptureKeyTests(unittest.TestCase):
    def test_f9_f10_do_not_change_gameplay_pause_death_or_modal_state(self):
        for mode in ('gameplay', 'paused', 'death', 'intro', 'demo', 'menu', 'development'):
            for key in ('F9', 'F10'):
                for modifiers in (0, 8, 0x4, 0x20000):
                    with self.subTest(mode=mode, key=key, modifiers=modifiers):
                        host = WindowControls()
                        host.window_keys_down = {'Right'}
                        host.pause_resume_keys = {'space'}
                        host.paused = mode == 'paused'
                        host.game_menu = object() if mode == 'menu' else None
                        host.dev_menu = object() if mode == 'development' else None
                        host.intro = object() if mode == 'intro' else None
                        host.demo = object() if mode == 'demo' else None
                        host.death = SimpleNamespace(counter=20 if mode == 'death' else -1)
                        host.set_paused = Mock()
                        host.finish_intro = Mock()
                        host.restart_after_death = Mock()
                        host.apply_game_action = Mock()
                        host.apply_dev_action = Mock()
                        host.capture_screenshot = Mock()
                        event = SimpleNamespace(keysym=key, state=modifiers, char='')
                        for _ in range(2):
                            self.assertEqual(host.dev_key_press(event), 'break')
                        self.assertEqual(host.dev_key_release(event), 'break')
                        self.assertEqual(host.window_keys_down, {'Right'})
                        self.assertEqual(host.pause_resume_keys, {'space'})
                        for callback in (host.set_paused, host.finish_intro, host.restart_after_death,
                                         host.apply_game_action, host.apply_dev_action, host.capture_screenshot):
                            callback.assert_not_called()

    @exclusive_desktop('focused real Tk key events')
    def test_real_tk_capture_keys_do_not_reach_the_default_menu_binding(self):
        result = subprocess.run([sys.executable, '-c', textwrap.dedent('''
            import tkinter as tk
            from types import SimpleNamespace
            from unittest.mock import Mock
            from pop2.window_controls import WindowControls

            root = tk.Tk()
            host = WindowControls()
            host.root = root
            host.window_keys_down = set()
            host.pause_resume_keys = set()
            host.game_menu = host.dev_menu = host.intro = host.demo = None
            host.paused = False
            host.death = SimpleNamespace(counter=-1)
            host.capture_screenshot = Mock()
            reached = []
            root.bindtags(('DevelopmentInput', *root.bindtags()))
            root.bind_class('DevelopmentInput', '<KeyPress>', host.dev_key_press)
            root.bind_class('DevelopmentInput', '<KeyRelease>', host.dev_key_release)
            for key in ('F9', 'F10'):
                root.bind_class('all', '<KeyPress-' + key + '>', lambda e: reached.append(e.keysym))
            try:
                root.update()
                root.focus_force()
                root.update()
                for key in ('F9', 'F10', 'F9', 'F10'):
                    root.event_generate('<KeyPress>', keysym=key)
                    root.event_generate('<KeyRelease>', keysym=key)
                assert not reached, reached
                assert not host.window_keys_down, host.window_keys_down
                root.event_generate('<KeyPress>', keysym='F8')
                root.event_generate('<KeyRelease>', keysym='F8')
                host.capture_screenshot.assert_called_once_with()
                host.capture_screenshot.reset_mock()
                root.event_generate('<KeyPress>', keysym='F8', state=1)
                root.event_generate('<KeyRelease>', keysym='F8', state=1)
                host.capture_screenshot.assert_called_once_with(include_ui=True)
                assert not host.window_keys_down, host.window_keys_down
            finally:
                root.destroy()
        ''')], capture_output=True, text=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


class FocusPauseTests(unittest.TestCase):
    def test_native_menu_focus_is_not_a_switch_to_another_application(self):
        host = self.host
        host.root.focus_get.return_value = None
        with patch('pop2.window_controls.window_is_foreground', return_value=True):
            host.pause_if_unfocused()
        host.set_paused.assert_not_called()

    def setUp(self):
        self.host = WindowControls()
        self.host.root = Mock()
        self.host.root.after_idle.return_value = "focus-pause"
        self.host.focus_pause_after_id = None
        self.host.clear_keys = Mock()
        self.host.set_paused = Mock()

    def test_focus_loss_clears_input_and_coalesces_the_focus_check(self):
        host = self.host
        event = SimpleNamespace(widget=host.root)
        host.focus_out(event)
        host.focus_out(event)
        host.clear_keys.assert_called_with(event)
        host.root.after_idle.assert_called_once_with(host.pause_if_unfocused)
        self.assertEqual(host.focus_pause_after_id, "focus-pause")
        host.set_paused.assert_not_called()
        host.root.focus_get.return_value = None
        host.pause_if_unfocused()
        host.set_paused.assert_called_once_with(True)
        self.assertIsNone(host.focus_pause_after_id)

    def test_focus_inside_the_game_neither_pauses_nor_resumes(self):
        host = self.host
        for focused in (host.root, Mock()):
            with self.subTest(focused=focused):
                focused.winfo_toplevel.return_value = host.root
                host.root.focus_get.return_value = focused
                host.pause_if_unfocused()
        host.set_paused.assert_not_called()

    def test_another_toplevel_is_outside_the_game_even_in_the_same_tk_application(self):
        self.host.root.focus_get.return_value = Mock()
        self.host.pause_if_unfocused()
        self.host.set_paused.assert_called_once_with(True)

    def test_destroy_cancels_pending_check_without_reacting_to_child_destruction(self):
        host = self.host
        host.focus_pause_after_id = "focus-pause"
        host.cancel_focus_pause(SimpleNamespace(widget=Mock()))
        host.root.after_cancel.assert_not_called()
        host.cancel_focus_pause(SimpleNamespace(widget=host.root))
        host.root.after_cancel.assert_called_once_with("focus-pause")
        self.assertIsNone(host.focus_pause_after_id)
        host.cancel_focus_pause(SimpleNamespace(widget=host.root))
        host.root.after_cancel.assert_called_once()

    def test_late_focus_check_does_not_touch_a_destroyed_window(self):
        self.host.root.focus_get.side_effect = tk.TclError("application has been destroyed")
        self.host.pause_if_unfocused()
        self.host.set_paused.assert_not_called()


if __name__ == "__main__":
    unittest.main()
