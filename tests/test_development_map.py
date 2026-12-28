import random
from dataclasses import replace
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

from pop2.development_map import (DevelopmentMap, MAP_SIZE, build_development_map,
                                  level_landmarks, map_positions, room_positions, scaled_room)
from pop2.game_ui import DevelopmentMenu, fit_viewport
from pop2.paths import ASSET_DIR


def preview():
    return DevelopmentMap(Image.new('RGB', MAP_SIZE, '#101010'),
                          {'Room 1': (0, 0, 50, 40), 'Room 2': (50, 0, 100, 40),
                           'Room 3': (50, 40, 100, 80)},
                          {'Room 1': (0, 0), 'Room 2': (1, 0), 'Room 3': (1, 1)})


def room_point(menu, label):
    rect = menu.map_preview.rooms[label]
    left, top, right, bottom = menu.control_rect(4)
    scale, (ox, oy) = menu.map_preview.transform((right - left, bottom - top))
    return left + ox + (rect[0] + rect[2]) / 2 * scale, top + oy + (rect[1] + rect[3]) / 2 * scale


class DevelopmentMapModelTests(unittest.TestCase):
    def test_map_preparation_never_rebuilds_an_absent_or_stale_map(self):
        from pop2.development_map import read_map_details

        with (TemporaryDirectory() as folder, patch('pop2.paths.ASSET_DIR', Path(folder)),
              patch('pop2.development_map.build_development_map', side_effect=AssertionError('built'))):
            self.assertEqual(read_map_details(3, ((510, 384),), 'test'), ('test', None))
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_map_read_ahead_never_waits_on_the_ui_or_replaces_a_clicked_map(self):
        from concurrent.futures import Future
        from pop2.window_controls import WindowControls
        from pop2.development_map import read_map_details

        scene = WindowControls()
        scene.canvas, scene.root = Mock(), Mock()
        scene.canvas.winfo_width.return_value = 1440
        scene.canvas.winfo_height.return_value = 900
        scene.dev_map_placement = Mock(return_value=(510, (1195, 900), (122, 0)))
        menu = scene.dev_menu = Mock(level_index=0, level_options=((1,), (2,), (3,)))
        menu.map_area.return_value = 10, 20, 310, 220
        menu.projected_rect.return_value = 30, 40, 730, 540
        first, second, third = Future(), Future(), Future()
        with patch('pop2.menu_warmup.PREVIEWS.submit', side_effect=(first, second, third)) as load:
            scene.warm_dev_maps((0, 1, -1))
            step = scene.root.after.call_args.args[1]
            step()
            load.assert_called_once_with(read_map_details, 1, ((300, 200), (700, 500)), None)
            self.assertFalse(hasattr(scene, 'development_maps'))
            menu.map_provider.assert_not_called()
            atlas = preview()
            first.set_result(('test', atlas))
            step()
            self.assertIs(scene.development_maps[1], atlas)
            step()
            self.assertEqual(load.call_args.args[-1], 'test')
            clicked = scene.development_maps[2] = preview()
            second.set_result(('test', preview()))
            step()
            self.assertIs(scene.development_maps[2], clicked)
            step()
            scene.warm_dev_maps(())
            self.assertTrue(third.cancelled())
            self.assertIsNone(scene.dev_maps_warm_id)

    def test_map_warmup_is_a_quiet_low_priority_process(self):
        import subprocess
        import sys
        from pop2.development_map import start_map_warmup

        with patch('subprocess.Popen') as popen:
            self.assertIs(start_map_warmup(), popen.return_value)
        args, options = popen.call_args
        self.assertEqual(args[0][1:], ['-m', 'pop2.development_map', '--warm'])
        self.assertEqual(options['stdout'], subprocess.DEVNULL)
        if sys.platform == 'win32':
            self.assertTrue(options['creationflags'] & subprocess.BELOW_NORMAL_PRIORITY_CLASS)
            self.assertTrue(options['creationflags'] & subprocess.CREATE_NO_WINDOW)
        with patch('subprocess.Popen', side_effect=OSError):
            self.assertIsNone(start_map_warmup())

    def test_landmarks_use_native_start_and_all_exit_rooms_but_not_entrance(self):
        labels = {0: 'Room 1', 12: 'Room 13', 29: 'Room 30', 31: 'Room 32'}
        exits = {(0, 14), (12, 16), (29, 25)}
        terrain = SimpleNamespace(tile=lambda room, column, row:
                                  SimpleNamespace(kind=17 if (room, row * 10 + column) in exits else 1))
        data = bytearray(0x49ca)
        # Exits open only through plate links (LEVL +0x1680); room 32's exit
        # has none, like level six's decorative room-1 door.
        exits.add((31, 5))
        for index, (room, cell) in enumerate(((12, 16), (29, 25))):
            struct.pack_into('>5h', data, 0x1680 + index * 10, room + 1, cell, 0, -3, -3)
        level = SimpleNamespace(number=3, start_room=0, data=bytes(data))
        self.assertEqual(level_landmarks(level, terrain, labels),
                         ('Room 1', frozenset({'Room 13', 'Room 30'})))

    def test_level_one_ends_at_the_ship_and_the_desert_shows_no_markers(self):
        terrain = SimpleNamespace(tile=lambda *_: SimpleNamespace(kind=1))
        self.assertEqual(level_landmarks(SimpleNamespace(number=1, start_room=3), terrain,
                                         {3: 'Room 1', 18: 'Room 10'}), ('Room 1', frozenset({'Room 10'})))
        self.assertEqual(level_landmarks(SimpleNamespace(number=2, start_room=1), terrain,
                                         {0: 'Room 2', 1: 'Room 1', 2: 'Room 3'}),
                         (None, frozenset()))

    def menu(self, opened=True):
        atlas = preview()
        return DevelopmentMenu(tuple(atlas.rooms), 0, False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),),
                               map_provider=lambda _number: atlas, focus=4, map_open=opened,
                               return_screens={3: 'Room 1'})

    def test_map_rooms_stand_on_the_theme_ground(self):
        from pop2 import menu_theme
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)
        font = SimpleNamespace(text=lambda value, color=None: Image.new('RGBA', (6 * len(value), 10)))
        atlas = preview()
        atlas.image.paste((200, 10, 10), (0, 0, 100, 40))     # rooms 1 and 2
        menu = self.menu()
        menu.map_provider = lambda _number: atlas
        size = (488, 284)
        scale, (ox, oy) = atlas.transform(size)
        inside = round(25 * scale + ox), round(20 * scale + oy)
        outside = round(25 * scale + ox), round(60 * scale + oy)   # the gap beside room 3
        for theme, ground in ((menu_theme.NEUTRAL, (16, 16, 16, 255)),
                              (menu_theme.RUINS, menu_theme._rgb(menu_theme.RUINS.colour('backdrop')) + (255,))):
            menu_theme.use(theme)
            layer = menu.map_layer(font, size)
            self.assertEqual(layer.getpixel(outside), ground)
            self.assertEqual(layer.getpixel(inside), (200, 10, 10, 255))

    def test_map_picture_is_reused_until_something_it_shows_changes(self):
        from pop2 import menu_theme

        atlas = preview()
        font = SimpleNamespace(text=lambda text, color=None: Image.new('RGBA', (len(text) * 6, 9)))
        menu = self.menu()
        menu.map_provider = lambda _number: atlas
        size = (488, 284)
        menu_theme.use(menu_theme.NEUTRAL)
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)
        first = menu.map_layer(font, size)
        with patch.object(menu, 'draw_map_layer', side_effect=AssertionError('Redrew the map')):
            self.assertIs(menu.map_layer(font, size), first)
            menu.focus, menu.dropdown, menu.option_index, menu.popup_start = 0, True, 2, 1
            self.assertIs(menu.map_layer(font, size), first)
        for change in (lambda: setattr(menu, 'hovered_screen', 'Room 2'),
                       lambda: menu_theme.use(menu_theme.RUINS),
                       lambda: menu.__dict__.update(current_level=3, current_screen='Room 3'),
                       lambda: setattr(menu, 'map_provider', lambda _number: replace(atlas))):
            change()
            self.assertIsNot(menu.map_layer(font, size), first)
            first = menu.map_layer(font, size)
        menu.map_layer(font, (976, 568))
        menu.map_layer(font, (1464, 852))
        self.assertEqual(len(menu.map_layers), 2)

    def test_map_hits_are_half_open_and_do_not_select_gaps(self):
        atlas = preview()
        for point, expected in (((0, 0), 'Room 1'), ((49.9, 39.9), 'Room 1'),
                                ((50, 0), 'Room 2'), ((50, 40), 'Room 3'),
                                ((0, 40), None), ((100, 20), None), ((-1, 0), None)):
            self.assertEqual(atlas.hit(*point), expected)

    def test_open_map_is_a_separate_page_and_escape_returns_to_tools(self):
        menu = self.menu(opened=False)
        self.assertEqual(menu.controls, (4, 8, 1, 11, 3))
        self.assertFalse(menu.map_enabled)
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertTrue(menu.map_enabled)
        self.assertEqual(menu.focus, 4)
        menu.key('Right')
        self.assertEqual(menu.screen, 'Room 2')
        self.assertEqual(menu.key('Escape'), 'changed')
        self.assertFalse(menu.map_enabled)
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertTrue(menu.map_enabled)
        self.assertEqual(menu.screen, 'Room 2')
        menu.key('Escape')
        self.assertEqual(menu.key('Escape'), 'resume')

    def test_popup_back_button_and_level_arrows_do_not_close_tools_or_teleport(self):
        menu = self.menu()
        menu.level_options += ((4, 'Level 4', tuple(menu.map_preview.rooms)),)
        menu.focus = 6
        self.assertEqual(menu.activate(), 'changed')
        self.assertEqual(menu.level_number, 4)
        self.assertTrue(menu.map_enabled)
        self.assertEqual(menu.focus, 6)
        menu.focus = 5
        menu.activate()
        self.assertEqual(menu.level_number, 3)
        menu.focus = 0
        menu.open_dropdown()
        self.assertEqual(menu.key('Escape'), 'changed')
        self.assertFalse(menu.dropdown)
        self.assertTrue(menu.map_enabled)
        rect = menu.control_rect(7)
        self.assertEqual(menu.click(rect[0] + 4, rect[1] + 4), 'changed')
        self.assertFalse(menu.map_enabled)

    def test_map_preserves_aspect_ratio_and_hits_inside_taller_workspace(self):
        menu = self.menu()
        left, top, right, bottom = menu.control_rect(4)
        preview = menu.map_preview
        scale, (ox, oy) = preview.transform((right - left, bottom - top))
        # The rooms, not the overview's margins, fill the area and stand centred in it.
        x1, y1, x2, y2 = preview.bounds
        self.assertAlmostEqual(scale, min((right - left) / (x2 - x1), (bottom - top) / (y2 - y1)))
        self.assertAlmostEqual((x1 * scale + ox) * 2 + (x2 - x1) * scale, right - left)
        self.assertAlmostEqual((y1 * scale + oy) * 2 + (y2 - y1) * scale, bottom - top)
        self.assertIsNone(menu.map_hit(left + 1, top + 1))
        for label in menu.map_preview.rooms:
            self.assertEqual(menu.map_hit(*room_point(menu, label)), label)

    def test_focus_order_never_visits_hidden_tabs_in_map(self):
        menu = self.menu()
        for _ in range(len(menu.controls) * 2):
            menu.key('Tab')
            self.assertIn(menu.focus, menu.controls)
        menu.key('Escape')
        self.assertEqual(menu.focus, 4)
        menu.key('Tab', backwards=True)
        self.assertEqual(menu.focus, 3)
        menu.focus = 8
        self.assertEqual(menu.activate(), 'cutscenes')

    def test_spatial_keys_and_enter_select_without_numeric_room_order(self):
        menu = self.menu()
        self.assertEqual(menu.key('Right'), 'changed')
        self.assertEqual(menu.screen, 'Room 2')
        menu.key('Down')
        self.assertEqual(menu.screen, 'Room 3')
        self.assertEqual(menu.key('Return'), 'go')
        menu.key('Down')
        self.assertEqual(menu.screen, 'Room 3')
        menu.key('Up')
        self.assertEqual(menu.screen, 'Room 2')
        menu.key('Tab')
        self.assertEqual(menu.focus, 1)

    def test_wide_page_keeps_the_classic_arrangement_and_widens_the_map(self):
        classic = self.menu()
        menu = self.menu()
        menu.page_width = 682   # a 16:9 window
        self.assertEqual(menu.map_width, 682)
        extra = 682 - 510
        # Back and Return stay at the left, the level's controls are centred, Go and
        # Resume move to the right edge; every control keeps its size.
        for control, shift in ((7, 0), (1, 0), (5, extra // 2), (0, extra // 2), (6, extra // 2),
                               (2, extra), (3, extra)):
            x1, y1, x2, y2 = classic.control_rect(control)
            self.assertEqual(menu.control_rect(control), (x1 + shift, y1, x2 + shift, y2))
        x1, y1, x2, y2 = classic.control_rect(4)
        self.assertEqual(menu.control_rect(4), (x1, y1, x2 + extra, y2))
        level = menu.control_rect(0)
        self.assertEqual(level[0] + level[2], classic.control_rect(0)[0] + classic.control_rect(0)[2] + extra)
        for control in menu.controls:
            self.assertTrue(1 < menu.control_rect(control)[0] < menu.control_rect(control)[2] < 682)
        # The map grows with the area, and its rooms are still hit where they are drawn.
        self.assertGreater(menu.map_preview.transform((x2 + extra - x1, y2 - y1))[0],
                           menu.map_preview.transform((x2 - x1, y2 - y1))[0] - 1e-9)
        for label in menu.map_preview.rooms:
            self.assertEqual(menu.map_hit(*room_point(menu, label)), label)
        font = SimpleNamespace(text=lambda value, color=None: Image.new('RGBA', (6 * len(value), 10), 'white'))
        self.assertEqual(menu.draw(Image.new('RGBA', (512, 384)), font).size, (684, 384))
        # The tools hub stays the classic centred panel whatever the window.
        menu.close_map()
        classic.close_map()
        self.assertEqual(menu.map_width, 510)
        self.assertEqual(menu.control_rect(4), classic.control_rect(4))
        self.assertEqual(menu.draw(Image.new('RGBA', (512, 384)), font).size, (512, 384))

    def test_room_numbers_check_box_sits_at_the_toolbar_right_and_toggles(self):
        menu = self.menu()
        menu.level_options += ((4, 'Level 4', menu.screen_options),)
        self.assertFalse(menu.room_numbers)
        self.assertEqual(menu.controls.index(9), menu.controls.index(6) + 1)
        self.assertEqual(menu.control_rect(9), (390, 14, 500, 40))
        # As far from the next level's arrow as the arrows are from the level's box.
        self.assertEqual(menu.control_rect(9)[0] - menu.control_rect(6)[2], 8)
        self.assertEqual(menu.control_rect(9)[2], menu.control_rect(3)[2])
        # A page wide enough (16:10 and wider) gives it room for its whole label. (The
        # letters about as wide as the game's: "Room numbers" is 126 pixels there.)
        font = SimpleNamespace(text=lambda value, color=None: Image.new('RGBA', (10 * len(value), 10), (0, 0, 0, 1)))
        for width, rect in ((600, (390 + 90, 14, 500 + 90, 40)), (614, (500 + 104 - 161, 14, 500 + 104, 40)),
                            (682, (500 + 172 - 161, 14, 500 + 172, 40))):
            menu.page_width = width
            self.assertEqual(menu.control_rect(9), rect)
            self.assertGreaterEqual(rect[0] - menu.control_rect(6)[2], 8)
            with patch.object(font, 'text', wraps=font.text) as text:
                menu.draw(Image.new('RGBA', (512, 384)), font)
            labels = [call.args[0] for call in text.call_args_list]
            self.assertIn('Room numbers' if width > 600 else 'Numbers', labels)
            self.assertNotIn('Numbers' if width > 600 else 'Room numbers', labels)
        menu.page_width = 510
        x1, y1, x2, y2 = menu.control_rect(9)
        menu.hover(x1 + 5, y1 + 5)
        self.assertEqual(menu.focus, 9)
        tip = SimpleNamespace(text=lambda value: Image.new('RGBA', (60, 9)))
        self.assertEqual(menu.map_tooltip(tip)[0], 'Show room numbers')
        # Kept on the page at its right edge.
        self.assertLessEqual(menu.map_tooltip(tip)[1][2], menu.map_width - 10)
        tick = x1 + 13 + 1, y1 + 15   # the drawn page has a 1-pixel border at its left
        self.assertEqual(menu.draw(Image.new('RGBA', (512, 384)), font).getpixel(tick)[:3], (18, 18, 18))
        self.assertEqual(menu.click(x2 - 5, y2 - 5), 'room_numbers')
        self.assertTrue(menu.room_numbers)
        self.assertEqual(menu.map_tooltip(tip)[0], 'Hide room numbers')
        self.assertEqual(menu.draw(Image.new('RGBA', (512, 384)), font).getpixel(tick)[:3], (244, 216, 115))
        self.assertEqual(menu.key('Return'), 'room_numbers')
        self.assertFalse(menu.room_numbers)
        # N works from anywhere on the map page, not on the tools hub.
        menu.focus = 4
        self.assertEqual(menu.key('n'), 'room_numbers')
        self.assertTrue(menu.room_numbers)
        self.assertEqual(menu.focus, 4)
        menu.close_map()
        self.assertNotIn(9, menu.controls)
        self.assertEqual(menu.key('n'), 'changed')
        self.assertTrue(menu.room_numbers)

    def test_room_numbers_stand_in_each_room_clear_of_start_and_end(self):
        from pop2 import menu_theme
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)
        menu_theme.use(menu_theme.NEUTRAL)
        drawn = []

        def text(value, color=None):
            drawn.append(value)
            return Image.new('RGBA', (8 * len(value), 10), color or 'white')

        font = SimpleNamespace(text=text)
        atlas = replace(preview(), start='Room 1', exits=frozenset({'Room 3'}))
        menu = self.menu()
        menu.map_provider = lambda _number: atlas
        size = (488, 284)
        plain = menu.map_layer(font, size)
        before = menu.map_layers[size]
        self.assertEqual(sorted(drawn), ['End', 'Start'])
        drawn.clear()
        menu.room_numbers = True
        numbered = menu.map_layer(font, size)
        self.assertEqual(sorted(set(drawn)), ['1', '2', '3', 'End', 'Start'])
        # Shown again whole: the numbers are in every room, not only a highlight's.
        self.assertIsNone(DevelopmentMenu.map_layer_damage(before, menu.map_layers[size]))
        numbered_entry = menu.map_layers[size]
        menu.hovered_screen = 'Room 2'
        menu.map_layer(font, size)
        self.assertIsNotNone(DevelopmentMenu.map_layer_damage(numbered_entry, menu.map_layers[size]))
        menu.hovered_screen = None
        numbered = menu.map_layer(font, size)
        scale, (ox, oy) = atlas.transform(size)
        changed = ImageChops.difference(plain.convert('RGB'), numbered.convert('RGB'))
        for label, (x1, y1, x2, y2) in atlas.rooms.items():
            left, top = round(x1 * scale + ox), round(y1 * scale + oy)
            right, bottom = round(x2 * scale + ox), round(y2 * scale + oy)
            middle = (left + right) // 2
            # The border lines inside the room's edge, then the number in its right half only.
            frame = 2 * max(1, round(scale / 4))
            self.assertIsNotNone(changed.crop((left, top, left + frame, bottom)).getbbox(), label)
            left, top, right, bottom = left + frame, top + frame, right - frame, bottom - frame
            self.assertIsNone(changed.crop((left, top, middle, bottom)).getbbox(), label)
            box = changed.crop((middle, top, right, bottom)).getbbox()
            self.assertIsNotNone(box, label)
            self.assertLess(box[3], (bottom - top) // 2, label)    # at the top
        # A narrow room's Start reaching across sends its number to the bottom.
        wide_start = SimpleNamespace(text=lambda value, color=None: Image.new(
            'RGBA', (300 if value == 'Start' else 8 * len(value), 10), color or 'white'))
        menu.room_numbers = False
        plain = menu.map_layer(wide_start, size)
        menu.room_numbers = True
        changed = ImageChops.difference(plain.convert('RGB'), menu.map_layer(wide_start, size).convert('RGB'))
        x1, y1, x2, y2 = atlas.rooms['Room 1']
        left, top = round(x1 * scale + ox), round(y1 * scale + oy)
        right, bottom = round(x2 * scale + ox), round(y2 * scale + oy)
        frame = 2 * max(1, round(scale / 4))
        box = changed.crop((left + frame, top + frame, right - frame, bottom - frame)).getbbox()
        self.assertGreater(box[1], (bottom - top) // 2)

    def test_room_numbers_are_whole_cream_font_pixels_with_an_outline_and_no_chip(self):
        from pop2 import menu_theme
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)
        menu_theme.use(menu_theme.NEUTRAL)
        font = SimpleNamespace(text=lambda value, color=None: Image.new('RGBA', (3 * len(value), 5), color or 'white'))
        atlas = preview()
        for size in ((488, 284), (976, 568)):
            with self.subTest(size=size):
                menu = self.menu()
                menu.map_provider = lambda _number: atlas
                menu.current_level, menu.current_screen = 3, 'Room 1'
                plain = menu.map_layer(font, size).convert('RGB')
                menu.room_numbers = True
                numbered = menu.map_layer(font, size).convert('RGB')
                scale, (ox, oy) = atlas.transform(size)
                pad, whole = max(1, round(1.5 * scale)), round(0.6 * scale)
                x1, y1, x2, y2 = atlas.rooms['Room 1']
                room = (round(x1 * scale + ox), round(y1 * scale + oy),
                        round(x2 * scale + ox), round(y2 * scale + oy))
                box = ImageChops.difference(plain.crop(room), numbered.crop(room)).getbbox()
                # The digit and its outline only, its top and right edge inset like Start's letters.
                self.assertEqual((box[2] - box[0], box[3] - box[1]), (5 * whole, 7 * whole))
                self.assertEqual((box[1] + whole, room[2] - room[0] - box[2] + whole), (pad * 2, pad * 2))
                digit = numbered.crop(room).crop(box)
                self.assertEqual(sum(count for count, color in digit.getcolors()
                                     if color == DevelopmentMenu.ROOM_NUMBER_COLOR), 15 * whole * whole)
                # Under the current room's outline.
                self.assertEqual(numbered.getpixel((room[2] - 1, room[1])), (99, 200, 229))

    def test_hover_is_transient_and_click_is_direct_teleport(self):
        menu = self.menu()
        point = room_point(menu, 'Room 2')
        self.assertTrue(menu.hover(*point))
        self.assertEqual(menu.hovered_screen, 'Room 2')
        self.assertEqual(menu.screen, 'Room 1')
        self.assertFalse(menu.hover(*point))
        self.assertTrue(menu.hover(200, 250))
        self.assertIsNone(menu.hovered_screen)
        self.assertEqual(menu.click(200, 250), 'changed')
        self.assertEqual(menu.screen, 'Room 1')
        self.assertEqual(menu.click(*point), 'go')
        self.assertEqual(menu.screen, 'Room 2')
        self.assertTrue(menu.hover(-1, -1))
        self.assertIsNone(menu.hovered_screen)

    def test_only_level_field_opens_dropdown_and_popup_has_hit_priority(self):
        menu = self.menu()
        menu.open_dropdown()
        self.assertFalse(menu.dropdown)
        menu.focus = 0
        menu.open_dropdown()
        self.assertTrue(menu.dropdown)
        rect = menu.control_rect(0)
        self.assertEqual(menu.click(220, rect[3] + 6), 'changed')
        self.assertFalse(menu.dropdown)
        self.assertEqual(menu.screen, 'Room 1')

    def test_level_changes_clear_hover_without_loading_or_teleporting_game(self):
        menu = self.menu()
        menu.level_options += ((4, 'Level 4', ('Other',)),)
        menu.hover(*room_point(menu, 'Room 2'))
        menu.focus = 0
        menu.select(1)
        self.assertEqual((menu.level_number, menu.screen), (4, 'Other'))
        self.assertIsNone(menu.hovered_screen)
        menu.show_page('tools')
        self.assertFalse(menu.map_enabled)

    def test_destination_highlight_requires_keyboard_navigation_and_resets_on_level_change(self):
        menu = self.menu()
        self.assertFalse(menu.preview_keyboard_selection)
        menu.key('Right')
        self.assertTrue(menu.preview_keyboard_selection)
        menu.hover(*room_point(menu, 'Room 2'))
        self.assertFalse(menu.preview_keyboard_selection)
        menu.key('Left')
        self.assertTrue(menu.preview_keyboard_selection)
        menu.level_options += ((4, 'Level 4', menu.screens),)
        menu.cycle_level(1)
        self.assertFalse(menu.preview_keyboard_selection)
        menu.key('Right')
        menu.close_map()
        menu.open_map()
        self.assertFalse(menu.preview_keyboard_selection)

    def test_map_panel_and_controls_remain_inside_playfield(self):
        menu = self.menu()
        left, top, right, bottom = menu.panel_rect
        self.assertEqual(left + right, 512)
        self.assertEqual((left, top, right, bottom), (1, 0, 511, 384))
        for control in menu.controls:
            x1, y1, x2, y2 = menu.control_rect(control)
            self.assertTrue(left < x1 < x2 < right)
            self.assertTrue(top < y1 < y2 < bottom)

    def test_return_room_uses_history_for_selected_level_and_never_changes_peaceful(self):
        menu = self.menu()
        menu.focus = 1
        self.assertEqual(menu.activate(), 'return_room')
        self.assertEqual(menu.return_screen, 'Room 1')
        self.assertFalse(menu.peaceful)
        menu.return_screens.clear()
        self.assertIsNone(menu.return_screen)
        self.assertNotIn(1, menu.controls)
        self.assertEqual(menu.activate(), 'changed')
        menu.return_screens[4] = 'Room 2'
        menu.level_options += ((4, 'Level 4', menu.screens),)
        menu.focus = 6
        menu.activate()
        self.assertEqual(menu.return_screen, 'Room 2')

    def test_rooms_enlarged_past_their_art_keep_hard_pixels(self):
        # Level 2's three rooms at 3440x1440 are about 1120 pixels across, from 510.
        room = Image.new('RGB', (510, 360), 'black')
        room.paste('white', (0, 0, 255, 360))
        for x in range(0, 510, 2):
            room.putpixel((x, 100), (255, 0, 0))   # a row of single pixels
        big = scaled_room(room, (1119, 790))
        row = [big.getpixel((x, 500)) for x in range(1119)]
        blended = [x for x, colour in enumerate(row) if colour not in ((0, 0, 0), (255, 255, 255))]
        self.assertLessEqual(len(blended), 1)   # one averaged column at the edge, no blur or ringing
        # Each art pixel stays two or three pixels wide; none is lost or doubled.
        line = [big.getpixel((x, round(100.5 * 790 / 360))) for x in range(1119)]
        reds = sum(1 for previous, colour in zip([None] + line, line)
                   if colour == (255, 0, 0) and previous != (255, 0, 0))
        self.assertEqual(reds, 255)
        # Made smaller, a room is smoothed as before.
        self.assertEqual(scaled_room(room, (169, 119)).tobytes(),
                         room.resize((169, 119), Image.Resampling.LANCZOS).tobytes())

    def test_invalid_flat_map_links_are_rejected(self):
        links = {(0, 'right'): 1, (1, 'down'): 0}
        terrain = SimpleNamespace(start_room=0, neighbor=lambda room, side: links.get((room, side)))
        with self.assertRaisesRegex(ValueError, 'flat map'):
            room_positions(terrain)


@unittest.skipUnless((ASSET_DIR / 'caverns_entry.json').is_file(), 'Imported game resources required')
class ImportedDevelopmentMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pop2.game_session import GameResources
        cls.resources = GameResources.load()

    def test_final_map_restores_saved_opponents_before_drawing(self):
        if not all((ASSET_DIR / name).is_file() for name in ('Final.rsrc', 'final_level14.json')):
            self.skipTest('Imported final scenery required')
        from pop2.development_map import map_enemies
        from pop2.terrain import LevelMap

        level = self.resources.level(14)
        positions = map_positions(LevelMap(level.data))
        _art, actors = map_enemies(level, positions)
        self.assertEqual({room + 1: len(items) for room, items in actors.items() if items},
                         {6: 4, 11: 1})  # Room 10 is omitted from the map.
        self.assertEqual({(actor.state.sequence_id, actor.state.action)
                          for items in actors.values() for actor in items},
                         {(2, 15), (197, 297)})
        atlas = build_development_map(level)
        self.assertEqual(len(atlas.rooms), 8)
        self.assertEqual(atlas.enemy_rooms, {'Room 6'})

    def test_final_overview_places_tower_descent_above_first_mental_room(self):
        if not all((ASSET_DIR / name).is_file() for name in ('Final.rsrc', 'final_level14.json')):
            self.skipTest('Imported final scenery required')
        from pop2.terrain import LevelMap

        level = self.resources.level(14)
        terrain = LevelMap(level.data)
        positions = map_positions(terrain)
        self.assertEqual(positions[1], (positions[0][0], positions[0][1] + 1))
        self.assertEqual(positions[3], (positions[1][0], positions[1][1] + 1))
        self.assertEqual(len(set(point for room, point in positions.items() if room != 10)), 8)
        self.assertNotIn(8, positions)  # The user omitted rooms 9 and 10
        self.assertNotIn(9, positions)  # from the overview.
        self.assertEqual((terrain.neighbor(0, 'down'), terrain.neighbor(1, 'up')),
                         (1, 0))  # The overview does not modify native links.
        atlas = build_development_map(level)
        self.assertEqual(set(atlas.rooms), {f'Room {number}' for number in range(1, 9)})
        self.assertEqual((terrain.neighbor(2, 'right'), terrain.neighbor(7, 'up')), (8, 9))
        from pop2.level_rendering import LevelRenderer

        self.assertNotIn('Room 11', LevelRenderer(level).screen_entries())

    def test_level13_map_omits_room14(self):
        from pop2.terrain import LevelMap

        level = self.resources.level(13)
        terrain = LevelMap(level.data)
        positions = map_positions(terrain)
        self.assertNotIn(13, positions)
        self.assertIn(7, positions)
        self.assertEqual(terrain.neighbor(7, 'up'), 13)  # Native link kept.
        # Only the picture: the room is still rendered and warped to.
        self.assertIn(13, room_positions(terrain))

    def test_clicking_final_level_draws_its_developer_map(self):
        if not all((ASSET_DIR / name).is_file() for name in ('Final.rsrc', 'final_level14.json')):
            self.skipTest('Imported final scenery required')
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        scene = self.scene
        scene.load_level(13)
        scene.open_dev_mode()
        menu = scene.dev_menu
        menu.open_map()
        scene.render()
        level = next(index for index, option in enumerate(menu.level_options)
                     if option[0] == 14)
        left, top, _right, bottom = menu.control_rect(0)
        scene.apply_dev_action(menu.click(left + 10, top + 10))
        self.assertTrue(menu.dropdown)
        scene.apply_dev_action(menu.click(left + 10,
                                          bottom + (level - menu.popup_start) * menu.OPTION_HEIGHT + 5))
        self.assertEqual(menu.level_number, 14)
        self.assertTrue(menu.map_enabled)
        self.assertEqual(len(menu.map_preview.rooms), 8)
        self.assertEqual(scene.game.level.number, 13)

    def test_warmed_maps_open_from_the_cache_without_rebuilding(self):
        from pop2.development_map import cached_development_map, warm_development_maps
        from pop2.preview_cache import preview_fingerprint

        with TemporaryDirectory() as directory:
            warm_development_maps((3, 5), Path(directory))
            self.assertEqual({path.name for path in Path(directory).iterdir()},
                             {'level-3.zip', 'level-5.zip'})
            with patch('pop2.development_map.build_development_map',
                       side_effect=AssertionError('rebuilt')):
                for number in (3, 5):
                    level_map = cached_development_map(self.resources.level(number), preview_fingerprint(),
                                                       Path(directory))
                    self.assertTrue(level_map.rooms)

    def test_return_remembers_room_before_restart_and_uses_safe_entry(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.jump_to_screen('Room 17')
        s.restart_level()
        self.assertEqual(s.development_return_screens[3], 'Room 17')
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        self.assertEqual(s.dev_menu.return_screen, 'Room 17')
        s.dev_menu.focus = 1
        s.apply_dev_action(s.dev_menu.activate())
        self.assertIsNone(s.dev_menu)
        self.assertEqual(s.room_id, 16)
        self.assertTrue(s.combat.player.alive)
        self.assertFalse(s.paused)
        self.assertEqual(s.development_return_screens[3], 'Room 17')

    def test_dead_room_overrides_old_history_before_restart_and_pause_is_preserved(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.development_return_screens = {3: 'Room 17'}
        s.jump_to_screen('Room 20')
        s.combat.player.life = 0
        s.set_paused(True)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        self.assertEqual(s.dev_menu.return_screen, 'Room 20')
        s.dev_menu.focus = 1
        s.apply_dev_action(s.dev_menu.activate())
        self.assertEqual(s.room_id, 19)
        self.assertTrue(s.combat.player.alive)
        self.assertTrue(s.paused)

    def test_all_supported_levels_have_real_scenery_and_selectable_rooms(self):
        from pop2.level_rendering import LevelRenderer
        from pop2.terrain import LevelMap

        for number in (1, 2, 3, 4):
            with self.subTest(level=number):
                level = self.resources.level(number)
                atlas = build_development_map(level)
                expected = {1: ('Room 1', {'Room 10'}), 2: (None, set()),
                            3: ('Room 1', {'Room 13', 'Room 30'}),
                            4: ('Room 1', {'Room 22'})}[number]
                self.assertEqual((atlas.start, atlas.exits), expected)
                self.assertEqual(atlas.image.size, MAP_SIZE)
                self.assertEqual(set(atlas.rooms), set(LevelRenderer(level).screen_entries()))
                positions = room_positions(LevelMap(level.data))
                self.assertTrue(set(atlas.positions.values()).issubset(set(positions.values())))
                self.assertGreater(len(atlas.image.getcolors(100000)), 200)
                for label, (left, top, right, bottom) in atlas.rooms.items():
                    self.assertEqual(atlas.hit((left + right) / 2, (top + bottom) / 2), label)
                    self.assertEqual(atlas.source_frames[label].size, (510, 360))

    def test_level_13_keeps_room_28_selectable_and_only_marks_room_32_as_end(self):
        atlas = build_development_map(self.resources.level(13), include_enemies=False)
        self.assertIn('Room 28', atlas.rooms)
        self.assertEqual(atlas.exits, {'Room 32'})

    def test_temple_maps_draw_all_initial_opponents(self):
        expected_rooms = {
            10: (10, 13, 18, 20, 27),
            11: (23, 26),
            12: (6, 7, 9, 20),  # Room 7 contains the resting flaming sword.
            13: (2, 4, 10),
        }
        before = random.getstate()
        for number, rooms in expected_rooms.items():
            with self.subTest(level=number):
                level = self.resources.level(number)
                atlas = build_development_map(level)
                clean = build_development_map(level, include_enemies=False)
                expected = {f'Room {room}' for room in rooms}
                self.assertEqual(atlas.enemy_rooms, expected)
                visible = {room for room, frame in atlas.source_frames.items()
                           if ImageChops.difference(frame, clean.source_frames[room]).getbbox()}
                self.assertEqual(visible, expected)
        self.assertEqual(random.getstate(), before)

    def test_temple_map_draws_the_altar_flame_and_floor_flasks(self):
        from pop2.development_map import clean_room_frames
        from pop2.level_rendering import LevelRenderer
        from pop2.terrain import LevelMap

        level = self.resources.level(13)
        renderer = LevelRenderer(level, preload_room=False)
        terrain = LevelMap(level.data)
        frames = dict(clean_room_frames(renderer, terrain, (3, 5)))
        for room, area in ((3, (44, 135, 82, 206)), (5, (437, 334, 449, 350))):
            with self.subTest(room=room + 1):
                art = renderer.room(room)
                bare = Image.alpha_composite(art.background, art.foreground).convert('RGB')
                self.assertIsNotNone(ImageChops.difference(
                    bare.crop(area), frames[room].crop(area)).getbbox())

    def test_desert_map_includes_closed_door_and_settled_stones_without_changing_rng(self):
        from pop2.desert import DesertScene
        from pop2.desert_state import DesertState
        from pop2.render_opening import load_resource_file

        before = random.getstate()
        atlas = build_development_map(self.resources.level(2))
        self.assertEqual(random.getstate(), before)
        scene = DesertScene.read(load_resource_file('Desert.rsrc'), 0)
        world = DesertState(symbol=0, marked_stone=1)
        for stone in world.stones:
            stone.phase = 13
        reference = scene.draw(scene.room.background.copy(), 0, world)
        reference = Image.alpha_composite(reference, scene.room.foreground).crop((0, 0, 510, 360)).convert('RGB')
        actual = atlas.source_frames['Room 2']
        self.assertEqual(actual.tobytes(), reference.tobytes())
        old = Image.alpha_composite(scene.room.background, scene.room.foreground).convert('RGB')
        for rect in ((13, 75, 86, 248), (100, 205, 440, 250)):
            self.assertIsNotNone(ImageChops.difference(actual.crop(rect), old.crop(rect)).getbbox())

    def test_landmark_badges_stay_visible_without_hover_and_at_high_resolution(self):
        from pop2.game_ui import MacintoshFont

        atlas = build_development_map(self.resources.level(3))
        atlas = replace(atlas, image=Image.new('RGB', atlas.image.size, '#202020'),
                        source_frames={}, scaled_images={})
        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        menu = DevelopmentMenu(tuple(atlas.rooms), 0, False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),),
                               map_provider=lambda _: atlas, map_open=True,
                               current_level=3, current_screen='Room 17')
        for size in ((488, 284), (1464, 852)):
            with self.subTest(size=size):
                layer = menu.map_layer(font, size)
                scale, (ox, oy) = atlas.transform(size)
                for label, color in ((atlas.start, (127, 223, 170)), ('Room 13', (255, 157, 122))):
                    left, top = atlas.rooms[label][:2]
                    point = round(left * scale + ox), round(top * scale + oy)
                    expected = Image.alpha_composite(Image.new('RGBA', (1, 1), '#202020'),
                                                     Image.new('RGBA', (1, 1), (*color, 85)))
                    self.assertEqual(layer.getpixel(point), expected.getpixel((0, 0)))
                self.assertNotIn((127, 223, 170, 255),
                                 {color for _count, color in layer.getcolors(layer.width * layer.height)})
                self.assertEqual(layer.size, size)
        for label, caption in ((atlas.start, 'Start'), ('Room 13', 'End'), ('Room 30', 'End')):
            menu.hovered_screen = label
            with patch.object(font, 'text', wraps=font.text) as draw_text:
                menu.map_layer(font)
            self.assertIn(label + ' - ' + caption, [call.args[0] for call in draw_text.call_args_list])

    def test_landmark_borders_do_not_dim_current_hover_or_keyboard_selection(self):
        from pop2.game_ui import MacintoshFont

        atlas = build_development_map(self.resources.level(3))
        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        menu = DevelopmentMenu(tuple(atlas.rooms), tuple(atlas.rooms).index(atlas.start), False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),),
                               map_provider=lambda _: atlas, map_open=True, focus=4)
        size = (1464, 852)
        scale, (ox, oy) = atlas.transform(size)
        left, top = atlas.rooms[atlas.start][:2]
        point = round(left * scale + ox), round(top * scale + oy)
        menu.preview_keyboard_selection = True
        self.assertEqual(menu.map_layer(font, size).getpixel(point), (238, 238, 238, 255))
        menu.current_level, menu.current_screen = 3, atlas.start
        self.assertEqual(menu.map_layer(font, size).getpixel(point), (99, 200, 229, 255))
        menu.hovered_screen = atlas.start
        self.assertEqual(menu.map_layer(font, size).getpixel(point), (244, 216, 115, 255))

    def test_cavern_preview_includes_original_bones_without_touching_rng(self):
        level = self.resources.level(3)
        before = random.getstate()
        atlas = build_development_map(level)
        self.assertEqual(random.getstate(), before)
        clean = build_development_map(level, include_enemies=False)
        self.assertEqual(len(atlas.rooms), 32)
        self.assertEqual(atlas.enemy_rooms,
                         {'Room 4', 'Room 6', 'Room 11', 'Room 15', 'Room 20', 'Room 25', 'Room 29'})
        changed = {label for label in atlas.rooms if ImageChops.difference(
            atlas.source_frames[label], clean.source_frames[label]).getbbox() is not None}
        self.assertEqual(changed, atlas.enemy_rooms)
        from pop2.development_map import map_enemies
        _art, actors = map_enemies(level, range(32))
        self.assertTrue(all(actor.state.action in range(206, 210)
                            for entries in actors.values() for actor in entries))

    def test_high_resolution_uses_native_sources_and_reuses_bounded_cache(self):
        atlas = build_development_map(self.resources.level(3))
        high = atlas.detail((1856, 776))
        self.assertIs(atlas.detail(high.size), high)
        enlarged = atlas.image.resize(high.size, Image.Resampling.NEAREST)
        self.assertIsNotNone(ImageChops.difference(high, enlarged).getbbox())
        atlas.detail((928, 388))
        self.assertEqual(len(atlas.scaled_images), 2)

    def test_map_covers_hud_and_current_room_is_distinct_from_selection(self):
        from pop2.game_ui import MacintoshFont

        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        menu = DevelopmentMapModelTests().menu()
        menu.current_level, menu.current_screen = 3, 'Room 1'
        menu.key('Right')
        self.assertEqual(menu.screen, 'Room 2')
        layer = menu.map_layer(font)
        scale, (ox, oy) = menu.map_preview.transform(layer.size)
        for label, color in (('Room 1', (99, 200, 229)), ('Room 2', (238, 238, 238))):
            x, y = menu.map_preview.rooms[label][:2]
            self.assertEqual(layer.getpixel((round(x * scale + ox), round(y * scale + oy)))[:3], color)
        result = menu.draw(Image.new('RGBA', (512, 384), '#ff00ff'), font)
        hud, footer = result.crop((1, 365, 511, 384)), result.crop((1, 373, 511, 384))
        self.assertNotIn((255, 0, 255, 255), {color for _count, color in hud.getcolors(10000)})
        self.assertEqual(footer.getcolors(), [(footer.width * footer.height, (16, 16, 16, 255))])

    def test_disk_cache_reuses_native_room_art_in_a_new_session_and_invalidates(self):
        from pop2.development_map import cached_development_map

        level = self.resources.level(3)
        with TemporaryDirectory() as directory:
            path = Path(directory)
            first = cached_development_map(level, 'art-v1', path)
            with patch('pop2.development_map.build_development_map',
                       side_effect=AssertionError('Warm cache rebuilt artwork')):
                second = cached_development_map(level, 'art-v1', path)
            self.assertEqual(first.rooms, second.rooms)
            self.assertEqual(first.positions, second.positions)
            self.assertEqual(first.enemy_rooms, second.enemy_rooms)
            self.assertEqual(first.start, second.start)
            self.assertEqual(first.exits, second.exits)
            self.assertEqual(first.detail((1830, 982)).tobytes(), second.detail((1830, 982)).tobytes())
            with patch('pop2.development_map.build_development_map', return_value=first) as build:
                cached_development_map(level, 'art-v2', path)
                build.assert_called_once_with(level)

    def test_native_and_hd_redraws_reuse_both_images_without_resizing_rooms(self):
        atlas = build_development_map(self.resources.level(3))
        sizes = ((488, 262), (1830, 982))
        images = [atlas.detail(size) for size in sizes]
        with patch.object(Image.Image, 'resize', side_effect=AssertionError('Map cache missed')):
            for _ in range(5):
                for size, image in zip(sizes, images):
                    self.assertIs(atlas.detail(size), image)
        for size in ((1020, 540), (1300, 680), (800, 430)):
            atlas.detail(size)
            self.assertEqual(len(atlas.scaled_images), 2)

    def test_hub_cutscene_viewer_and_back_are_tabless_and_preserve_world(self):
        from pop2.save_game import capture_snapshot
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        menu = s.dev_menu
        before, game, combat = capture_snapshot(s.game), s.game, s.combat
        selected = menu.screen
        menu.focus = 8
        s.apply_dev_action(menu.activate())
        self.assertIsNone(s.dev_menu)
        self.assertEqual(s.game_menu.page, 'cutscenes')
        viewer = s.game_menu.cutscene_viewer
        viewer.text_cache.clear()
        viewer.card_cache.clear()
        viewer.background_cache = viewer.grid_cache = None
        with patch.object(s.ui_font, 'text', wraps=s.ui_font.text) as text:
            # The gallery has its own device-resolution presentation; the
            # low-resolution menu buffer intentionally contains no UI here.
            s.cutscene_gallery_frame((1020, 768))
        labels = [call.args[0] for call in text.call_args_list]
        self.assertIn('Cutscene Viewer - Dev Tools', labels)
        for removed in ('Playback', 'Debug status bar', 'Sequence', 'Part', 'Display'):
            self.assertNotIn(removed, labels)
        s.apply_game_action(s.game_menu.key('Escape'))
        self.assertEqual(s.game_menu.page, 'menu')
        self.assertEqual(menu.screen, selected)
        self.assertTrue(s.paused)
        self.assertIs(s.game, game)
        self.assertIs(s.combat, combat)
        self.assertEqual(capture_snapshot(s.game), before)

    def test_hover_patches_existing_tk_photo_without_rendering_world_or_leaving_trails(self):
        from PIL import ImageTk
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        menu = s.dev_menu
        before = (s.game, s.room_id, s.player_x, s.combat.world_frame,
                  s.screenshot_viewport.tobytes(), random.getstate())
        for width, height in ((1020, 768), (1920, 1080), (2560, 1440), (800, 602)):
            with self.subTest(size=(width, height)), \
                    patch.object(s.canvas, 'winfo_width', return_value=width), \
                    patch.object(s.canvas, 'winfo_height', return_value=height):
                s.present_viewport()
                photo = s.image_ref
                points = [room_point(menu, label) for label in ('Room 1', 'Room 32', 'Room 15')]
                points += [(20, 20), (200, 20), (-1, -1)]
                with patch.object(s, 'render', side_effect=AssertionError('Hover rendered world')):
                    for point in points:
                        with patch.object(s, 'dev_pointer', return_value=point):
                            s.dev_hover(SimpleNamespace())
                        self.assertIs(s.image_ref, photo)
                        actual = ImageTk.getimage(photo).convert('RGB')
                        native = menu.draw(s.screenshot_viewport, s.ui_font)
                        low = native.crop((1, 0, 1 + menu.map_width, 384)).resize(actual.size, Image.Resampling.NEAREST)
                        expected = menu.present_map(low, s.ui_font).convert('RGB')
                        self.assertEqual(actual.tobytes(), expected.tobytes())
                # The toolbar and footer are far apart. Moving between them
                # must not redraw or re-upload the untouched map in between.
                menu.focus = 0
                s.redraw_dev_menu()
                with patch.object(menu, 'present_map', side_effect=AssertionError('Recomposed the map')):
                    menu.focus = 3
                    s.redraw_dev_menu()
                self.assertIs(s.image_ref, photo)
                actual = ImageTk.getimage(photo).convert('RGB')
                native = menu.draw(s.screenshot_viewport, s.ui_font)
                low = native.crop((1, 0, 1 + menu.map_width, 384)).resize(actual.size, Image.Resampling.NEAREST)
                self.assertTrue(actual.tobytes() == menu.present_map(low, s.ui_font).convert('RGB').tobytes())
        self.assertEqual(before, (s.game, s.room_id, s.player_x, s.combat.world_frame,
                                  s.screenshot_viewport.tobytes(), random.getstate()))
        menu.focus = 0
        menu.open_dropdown()
        s.redraw_dev_menu()
        self.assertTrue(menu.dropdown)
        menu.key('Escape')
        s.redraw_dev_menu()
        self.assertFalse(menu.dropdown)
        s.close_dev_mode()
        self.assertIsNone(s.dev_map_frame)

    def test_hub_has_no_level_labels_or_map_generation_and_map_has_one_title(self):
        from pop2.game_ui import MacintoshFont

        atlas = build_development_map(self.resources.level(3))
        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        provider = Mock(return_value=atlas)
        menu = DevelopmentMenu(tuple(atlas.rooms), 0, False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),), map_provider=provider)
        with patch.object(font, 'text', wraps=font.text) as text:
            menu.draw(Image.new('RGBA', (512, 384)), font)
        labels = [call.args[0] for call in text.call_args_list]
        self.assertIn('Open map', labels)
        self.assertIn('Cutscene Viewer', labels)
        self.assertNotIn('Game', labels)
        self.assertNotIn('Display', labels)
        self.assertNotIn('Level', labels)
        self.assertNotIn('Level 3', labels)
        provider.assert_not_called()
        menu.activate()
        with patch.object(font, 'text', wraps=font.text) as text:
            menu.draw(Image.new('RGBA', (512, 384)), font)
        labels = [call.args[0] for call in text.call_args_list]
        self.assertEqual(labels.count('Level 3'), 1)
        self.assertNotIn('Developer Tools', labels)
        self.assertNotIn('Cutscene Viewer', labels)
        self.assertNotIn('Level', labels)

    def test_room_numbers_choice_is_kept_for_the_next_map(self):
        from pop2.preferences import load_preferences
        from tests.test_terrain import RooftopSceneTests

        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch('pop2.preferences.PREFERENCES_PATH', Path(directory.name) / 'preferences.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        self.assertTrue(s.dev_menu.map_enabled)
        self.assertFalse(s.dev_menu.room_numbers)
        s.dev_menu.focus = 9
        s.apply_dev_action(s.dev_menu.activate())
        self.assertTrue(s.dev_menu.map_enabled)
        self.assertTrue(s.dev_menu.room_numbers)
        self.assertTrue(load_preferences().map_room_numbers)
        s.close_dev_mode()
        s.open_dev_mode()
        self.assertTrue(s.dev_menu.room_numbers)
        s.apply_dev_action(s.dev_menu.activate())
        s.apply_dev_action(s.dev_menu.key('n'))
        self.assertFalse(load_preferences().map_room_numbers)

    def test_room_numbers_labels_fit_their_boxes_unsqueezed(self):
        from pop2.game_ui import MacintoshFont

        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        narrow = DevelopmentMenu.MAP_CONTROLS[9]
        for label, width in (('Numbers', narrow[2] - narrow[0]), ('Room numbers', DevelopmentMenu.ROOM_NUMBERS_WIDE)):
            # The letters start 28 in, after the check box, and keep 7 clear of the edge.
            self.assertLessEqual(28 + font.text(label).getbbox()[2] + 7, width, label)

    def test_toolbar_tooltip_survives_display_resolution_map_layer(self):
        from pop2.game_ui import MacintoshFont

        atlas = build_development_map(self.resources.level(3))
        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        menu = DevelopmentMenu(tuple(atlas.rooms), 0, False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),),
                               map_provider=lambda _number: atlas, map_open=True)
        rect = menu.control_rect(7)
        menu.hover(rect[0] + 6, rect[1] + 6)
        native = menu.draw(Image.new('RGBA', (512, 384)), font)
        label, (x1, y1, x2, y2) = menu.map_tooltip(font)
        self.assertEqual(label, 'Developer Tools')
        frame = native.crop((1, 0, 511, 384)).resize((1912, 1440), Image.Resampling.NEAREST)
        rect = (round((x1 - 1) * 1912 / 510), round(y1 * 1440 / 384),
                round(x2 * 1912 / 510), round((y2 + 1) * 1440 / 384))
        before = frame.crop(rect)
        menu.present_map(frame, font)
        self.assertEqual(before.tobytes(), frame.crop(rect).tobytes())

    def test_held_enter_and_escape_do_not_skip_nested_map_page(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        for paused in (False, True):
            s.set_paused(paused)
            s.open_dev_mode()
            before = s.room_id, s.player_x, s.combat.world_frame
            enter = SimpleNamespace(keysym='Return', state=0)
            escape = SimpleNamespace(keysym='Escape', state=0)
            s.dev_key_press(enter)
            s.dev_key_press(enter)
            self.assertTrue(s.dev_menu.map_enabled)
            self.assertEqual(before, (s.room_id, s.player_x, s.combat.world_frame))
            s.dev_key_release(enter)
            s.dev_key_press(escape)
            s.dev_key_press(escape)
            self.assertIsNotNone(s.dev_menu)
            self.assertFalse(s.dev_menu.map_enabled)
            self.assertTrue(s.paused)
            s.dev_key_release(escape)
            s.dev_key_press(escape)
            self.assertIsNone(s.dev_menu)
            self.assertEqual(s.paused, paused)
            s.dev_key_release(escape)

    def test_browsing_another_level_and_back_does_not_replace_live_game(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        before = s.game, s.room_id, s.player_x, s.combat.world_frame
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        s.dev_menu.focus = 5
        s.apply_dev_action(s.dev_menu.activate())
        self.assertEqual(s.dev_menu.level_number, 2)
        self.assertEqual(before, (s.game, s.room_id, s.player_x, s.combat.world_frame))
        s.dev_menu.focus = 7
        s.apply_dev_action(s.dev_menu.activate())
        self.assertFalse(s.dev_menu.map_enabled)
        s.dev_menu.focus = 3
        s.apply_dev_action(s.dev_menu.activate())
        self.assertIsNone(s.dev_menu)
        self.assertFalse(s.paused)
        self.assertEqual(before, (s.game, s.room_id, s.player_x, s.combat.world_frame))

    def test_labels_only_render_on_hover_and_popup_survives_high_resolution(self):
        from pop2.game_ui import MacintoshFont

        atlas = build_development_map(self.resources.level(3))
        font = MacintoshFont(self.resources.prince['NFNT'][23331]['data'])
        menu = DevelopmentMenu(tuple(atlas.rooms), 0, False,
                               level_options=((3, 'Level 3', tuple(atlas.rooms)),),
                               map_provider=lambda _number: atlas, map_open=True)
        native = Image.new('RGBA', (512, 384))
        with patch.object(font, 'text', wraps=font.text) as text:
            menu.draw(native, font)
        self.assertFalse(any(call.args[0].startswith('Room ') for call in text.call_args_list))
        menu.hover(*room_point(menu, 'Room 32'))
        with patch.object(font, 'text', wraps=font.text) as text:
            menu.draw(native, font)
        self.assertIn('Room 32', [call.args[0] for call in text.call_args_list])
        menu.focus = 0
        menu.open_dropdown()
        native = menu.draw(native, font)
        for size in ((510, 384), (1020, 768), (1912, 1440), (800, 602)):
            frame = native.crop((1, 0, 511, 384)).resize(size, Image.Resampling.NEAREST)
            before = frame.copy()
            menu.present_map(frame, font)
            sx, sy = size[0] / 510, size[1] / 384
            x1, _y1, x2, y2 = menu.control_rect(0)
            rect = (round((x1 - 1) * sx), round(y2 * sy),
                    round(x2 * sx), round((y2 + 20) * sy))
            self.assertEqual(frame.crop(rect).tobytes(), before.crop(rect).tobytes())

    def test_scene_map_cache_is_lazy_read_only_and_mouse_teleport_uses_safe_entry(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        self.assertFalse(hasattr(s, 'development_maps'))
        before = (s.room_id, s.player_x, s.background.tobytes(), s.sequence_state.__dict__.copy(),
                  s.combat.world_frame, random.getstate())
        s.open_dev_mode()
        self.assertFalse(hasattr(s, 'development_maps'))
        self.assertFalse(s.dev_menu.map_enabled)
        s.apply_dev_action(s.dev_menu.activate())
        atlas = s.dev_menu.map_preview
        self.assertIs(s.development_map(3), atlas)
        self.assertEqual(before, (s.room_id, s.player_x, s.background.tobytes(),
                                  s.sequence_state.__dict__, s.combat.world_frame, random.getstate()))
        point = room_point(s.dev_menu, 'Room 28')
        with patch.object(s, 'dev_pointer', return_value=point):
            s.dev_hover(SimpleNamespace())
            self.assertEqual(str(s.root.cget('cursor')), 'hand2')
            s.dev_pointer_leave(None)
            self.assertIsNone(s.dev_menu.hovered_screen)
            self.assertEqual(str(s.root.cget('cursor')), '')
            s.dev_click(SimpleNamespace(num=1))
        self.assertEqual(s.room_id, 27)
        self.assertIsNone(s.dev_menu)
        self.assertFalse(s.paused)

    def test_level_list_wheel_and_arrows_patch_only_the_list_over_a_frozen_world(self):
        from PIL import ImageTk
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        menu = s.dev_menu
        self.assertTrue(menu.map_enabled)
        menu.focus = 0
        with patch.object(s.canvas, 'winfo_width', return_value=2560),                 patch.object(s.canvas, 'winfo_height', return_value=1440):
            s.apply_dev_action(menu.activate())
            self.assertTrue(menu.dropdown)
            self.assertGreater(len(menu.options), menu.popup_count)
            photo = s.image_ref
            left, top, right, bottom = menu.popup_rect()
            point = ((left + right) / 2, top + 2.5 * menu.OPTION_HEIGHT)

            def shown():
                self.assertIs(s.image_ref, photo)
                actual = ImageTk.getimage(photo).convert('RGB')
                native = menu.draw(s.screenshot_viewport, s.ui_font)
                low = native.crop((1, 0, 1 + menu.map_width, 384)).resize(actual.size, Image.Resampling.NEAREST)
                self.assertEqual(actual.tobytes(), menu.present_map(low, s.ui_font).convert('RGB').tobytes())

            menu.popup_start = 0
            s.redraw_dev_menu()
            with patch.object(s, 'render', side_effect=AssertionError('The list rendered the world')),                     patch.object(s, 'dev_pointer', return_value=point):
                # One notch scrolls the rows; the highlight stays on the row under the pointer.
                s.dev_scroll(SimpleNamespace(delta=-120))
                self.assertEqual((menu.popup_start, menu.option_index), (1, 3))
                shown()
                # A touchpad's quarter notches add up to one row.
                for _ in range(3):
                    s.dev_scroll(SimpleNamespace(delta=-30))
                self.assertEqual(menu.popup_start, 1)
                s.dev_scroll(SimpleNamespace(delta=-30))
                self.assertEqual((menu.popup_start, menu.option_index), (2, 4))
                shown()
                s.dev_scroll(SimpleNamespace(delta=120))
                self.assertEqual((menu.popup_start, menu.option_index), (1, 3))
                # Past the end nothing is redrawn.
                for _ in range(len(menu.options)):
                    s.dev_scroll(SimpleNamespace(delta=-120))
                with patch.object(s, 'present_viewport', side_effect=AssertionError('Redrew a still list')):
                    s.dev_scroll(SimpleNamespace(delta=-120))
                shown()
                s.dev_key_press(SimpleNamespace(keysym='Up', state=0, char=''))
                s.dev_key_press(SimpleNamespace(keysym='Up', state=0, char=''))
                shown()
            # A full redraw afterwards still matches: the remembered frame is what is shown.
            s.redraw_dev_menu()
            shown()

    def test_map_page_patches_match_full_frames_through_hover_keys_levels_and_lists(self):
        from PIL import ImageTk
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        menu = s.dev_menu

        def key(name):
            event = SimpleNamespace(keysym=name, state=0, char='')
            s.dev_key_press(event)
            s.dev_key_release(event)

        def focus(control):
            menu.focus = control
            s.redraw_dev_menu()

        for width, height in ((2560, 1440), (1020, 768)):
            with self.subTest(size=(width, height)),                     patch.object(s.canvas, 'winfo_width', return_value=width),                     patch.object(s.canvas, 'winfo_height', return_value=height),                     patch.object(s, 'render', side_effect=AssertionError('The map page rendered the world')):
                s.redraw_dev_menu()
                photo = s.image_ref

                def pointer(point):
                    with patch.object(s, 'dev_pointer', return_value=point):
                        s.dev_hover(SimpleNamespace())

                def toolbar(control):
                    x1, y1, x2, y2 = menu.control_rect(control)
                    return (x1 + x2) / 2, (y1 + y2) / 2

                steps = [lambda label=label: pointer(room_point(menu, label))
                         for label in ('Room 1', 'Room 32', 'Room 15', 'Room 2')]
                steps += [lambda: pointer(toolbar(6)), lambda: pointer(toolbar(7)), lambda: pointer((-1, -1)),
                          lambda: focus(4), lambda: key('Right'), lambda: key('Down'),
                          lambda: key('Left'), lambda: focus(6), lambda: key('Return'),
                          lambda: pointer(room_point(menu, menu.screen_options[-1])),
                          lambda: focus(5), lambda: key('Return'),
                          lambda: focus(0), lambda: key('Return'),
                          lambda: key('Down'), lambda: key('Escape'),
                          lambda: key('n'), lambda: pointer(toolbar(9)),
                          lambda: focus(9), lambda: key('Return')]
                levels = []
                for index, step in enumerate(steps):
                    step()
                    levels.append(menu.level_number)
                    self.assertIs(s.image_ref, photo)
                    actual = ImageTk.getimage(photo).convert('RGB')
                    native = menu.draw(s.screenshot_viewport, s.ui_font)
                    low = native.crop((1, 0, 1 + menu.map_width, 384)).resize(actual.size, Image.Resampling.NEAREST)
                    expected = menu.present_map(low, s.ui_font).convert('RGB')
                    self.assertEqual(actual.tobytes(), expected.tobytes(), f'step {index}')
                self.assertTrue(menu.map_enabled)
                self.assertEqual(len(set(levels)), 2)
                self.assertFalse(menu.dropdown)

    def test_neighbouring_maps_are_loaded_and_scaled_while_idle(self):
        from threading import get_ident

        from pop2.development_map import cached_development_map, read_map_details
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        scheduled, reads = [], []
        ui_thread = get_ident()

        def read(number, sizes, fingerprint):
            reads.append((number, get_ident()))
            return read_map_details(number, sizes, fingerprint)

        with (TemporaryDirectory() as folder,
              patch.object(s.root, 'after', side_effect=lambda _ms, step: scheduled.append(step) or 'id'),
              patch.object(s.root, 'after_cancel'),
              patch('pop2.menu_warmup.schedule_dev_warmup'),  # unrelated film covers
              patch('pop2.development_map.read_map_details', side_effect=read),
              patch.object(s, 'development_map', wraps=s.development_map) as load,
              patch.object(s.canvas, 'winfo_width', return_value=2560),
              patch.object(s.canvas, 'winfo_height', return_value=1440)):
            s.open_dev_mode()
            menu = s.dev_menu
            menu.map_provider = s.development_map
            numbers = [option[0] for option in menu.level_options]
            here = numbers.index(3)
            self.assertEqual(reads, [])  # nothing is read on the F3 key itself
            expected = [3, numbers[(here + 1) % len(numbers)], numbers[here - 1]]
            # Prepare the real files as the launch helper does, independent of
            # which maps this installation has already opened.
            for number in expected:
                cached_development_map(s.resources.level(number), s.preview_fingerprint(),
                                       Path(folder) / '.developer-cache')
            with patch('pop2.paths.ASSET_DIR', Path(folder)):
                while scheduled:
                    scheduled.pop(0)()
                    if s.dev_map_loading is not None:
                        s.dev_map_loading.result(timeout=10)  # let the worker finish before the next Tk poll
            load.assert_not_called()  # the synchronous provider is only for clicks
            self.assertEqual([number for number, _ in reads], expected)
            self.assertTrue(all(thread != ui_thread for _, thread in reads))
            # A 16:9 window's map page is as wide as the window (s.dev_map_placement).
            units, size, _ = s.dev_map_placement(2560, 1440)
            self.assertEqual((units, size[1]), (682, 1440))
            self.assertLessEqual(2560 - size[0], 3)
            left, top, right, bottom = menu.projected_rect(menu.map_area(units), size, units)
            for number in expected:
                self.assertIn((right - left, bottom - top), s.development_maps[number].scaled_images)
                self.assertIs(s.development_map(number), s.development_maps[number])
            s.apply_dev_action(menu.activate())  # open the map
            self.assertEqual(scheduled, [])  # the same level: its neighbours are warm already
            menu.focus = 6
            s.apply_dev_action(menu.activate())  # the next level warms its own neighbours
            self.assertEqual(len(scheduled), 1)
            s.close_dev_mode()
            load.reset_mock()
            scheduled.pop()()  # a step left over after closing does nothing
            load.assert_not_called()
            self.assertEqual([number for number, _ in reads], expected)

    def test_wide_window_map_fills_the_width_and_pointer_finds_its_rooms(self):
        from PIL import ImageTk
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        menu = s.dev_menu
        with patch.object(s.canvas, 'winfo_width', return_value=1920), \
                patch.object(s.canvas, 'winfo_height', return_value=1080):
            s.present_viewport()
            units, size, (left, top) = s.dev_map_placement(1920, 1080)
            self.assertEqual(menu.map_width, units)
            self.assertEqual(ImageTk.getimage(s.image_ref).size, size)
            self.assertLessEqual(1920 - size[0], 3)
            x1, _y1, x2, _y2 = menu.projected_rect(menu.control_rect(4), size)
            self.assertGreater(x2 - x1, 1800)   # the 4:3 page's map was 1376 pixels across
            for label in ('Room 1', 'Room 15', 'Room 32'):
                ux, uy = room_point(menu, label)
                event = SimpleNamespace(x=round(left + (ux - 1) * size[0] / units),
                                        y=round(top + uy * size[1] / 384))
                point = s.dev_pointer(event)
                self.assertEqual(menu.map_hit(*point), label)
            self.assertIsNone(s.dev_pointer(SimpleNamespace(x=1919 if size[0] < 1920 else 1920, y=2000)))
            # Back to the hub: the classic panel, fitted as the game is.
            menu.close_map()
            s.redraw_dev_menu()
            self.assertEqual(ImageTk.getimage(s.image_ref).size, fit_viewport(1920, 1080)[0])

    def test_actual_presenter_uses_high_resolution_map_after_resize(self):
        from PIL import ImageTk
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        s = self.scene
        s.load_level(3)
        s.open_dev_mode()
        s.apply_dev_action(s.dev_menu.activate())
        menu = s.dev_menu
        for width, height in ((1020, 768), (1920, 1080), (2560, 1440)):
            with self.subTest(size=(width, height)), \
                    patch.object(s.canvas, 'winfo_width', return_value=width), \
                    patch.object(s.canvas, 'winfo_height', return_value=height):
                s.present_viewport()   # a new width draws the page for it
                native = s.native_viewport.copy()
                s.present_viewport()
                actual = ImageTk.getimage(s.image_ref).convert('RGB')
                low = native.crop((1, 0, 1 + menu.map_width, 384)).resize(actual.size, Image.Resampling.NEAREST)
                expected = s.dev_menu.present_map(low.copy(), s.ui_font).convert('RGB')
                self.assertEqual(actual.tobytes(), expected.tobytes())
                self.assertIsNotNone(ImageChops.difference(actual, low.convert('RGB')).getbbox())
                self.assertEqual(s.native_viewport.tobytes(), native.tobytes())
