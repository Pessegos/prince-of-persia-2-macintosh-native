"""Menu-only checks. The four original choices work without a shader runtime."""

import unittest

from pop2.game_menu import GameMenu
from pop2.preferences import DISPLAY_FILTERS


class PickerTests(unittest.TestCase):
    def setUp(self):
        self.menu = GameMenu(page='display', shader_enabled=True)
        self.menu.set_display_size((1434, 1080))

    def click(self, index):
        x, y, *_ = self.menu.row_rect(index)
        return self.menu.click(x + 8, y + 9)

    def test_existing_four_filters_and_preview_can_be_used_without_opening_the_picker(self):
        menu = self.menu
        self.assertEqual([item.action for item in menu.items],
                         ['display_filter', 'integer_scaling', 'display_preview', 'shader_page', 'display_back'])
        self.click(0)
        self.assertEqual(menu.dropdown_choices, DISPLAY_FILTERS)
        self.click(3)  # dismiss the open list
        self.assertFalse(menu.dropdown)
        self.assertFalse(menu.shader_picker)
        self.click(2)
        for key in (*tuple(DISPLAY_FILTERS)[1:], 'original'):
            menu.key('Right')
            self.assertEqual(menu.preview_filter, key)
        menu.key('Up')
        menu.key('Escape')
        self.assertEqual((menu.integer_scaling, menu.display_filter), (False, 'original'))

    def test_picker_navigation_cancel_during_load_and_return(self):
        menu = self.menu
        self.assertEqual(menu.display_items[3].shortcut, '')
        menu.focus = 3
        self.assertIn('trust', ' '.join(menu.display_help()))
        self.click(3)
        self.assertTrue(menu.shader_picker)
        self.assertEqual(menu.key('Return'), 'shader_aperture')
        menu.key('Down')
        self.assertEqual(menu.key('Return'), 'shader_royale')
        self.assertEqual(self.click(2), 'shader_file')
        self.assertIn('trusted .slangp', ' '.join(menu.display_help()))
        self.assertIn('unsupported', ' '.join(menu.display_help()))
        menu.shader_loading = 'example'
        self.assertEqual(self.click(1), 'changed')
        self.assertFalse(menu.hover(100, menu.row_rect(0)[1] + 8))
        for key in ('Up', 'Down', 'Return', 'space'):
            self.assertEqual(menu.key(key), 'changed')
        self.assertEqual(menu.focus, 2)
        self.assertEqual(self.click(3), 'shader_cancel')
        self.assertEqual(menu.key('Escape'), 'shader_cancel')
        menu.shader_loading = ''
        self.assertEqual(menu.key('Escape'), 'changed')
        self.assertFalse(menu.shader_picker)
        self.assertEqual((menu.page, menu.focus), ('display', 3))

    def test_compare_to_active_external_or_any_builtin_before_commit(self):
        menu = self.menu
        menu.shader_names = {'slang:1': 'CRT Aperture'}
        menu.display_filter = 'slang:1'
        menu.shader_selected = 'shader_aperture'
        self.click(0)
        self.assertEqual(tuple(menu.dropdown_choices), (*DISPLAY_FILTERS, 'slang:1'))
        self.assertEqual(menu.option_index, 4)
        self.assertLess(menu.option_rect(4)[3], menu.row_rect(4)[1] - menu.HELP_HEIGHT)
        menu.key('Escape')
        self.click(3)
        menu.shader_names['slang:2'] = 'CRT Royale'
        menu.preview_filter = 'slang:2'
        menu.key('Left')
        self.assertEqual(menu.preview_filter, 'slang:1')
        menu.key('Left')
        self.assertEqual(menu.preview_filter, 'crt_arcade')
        self.assertEqual(menu.key('Escape'), 'shader_cancel')
        self.assertEqual(menu.display_filter, 'slang:1')
        menu.preview_filter = 'slang:2'
        menu.key('Up')
        self.assertEqual(menu.click(345, 374), 'display_apply')
        self.assertEqual((menu.display_filter, menu.integer_scaling), ('slang:2', True))
        self.assertFalse(menu.shader_picker)
        self.assertEqual(menu.focus, 3)

    def test_shortcut_leaves_no_transient_rows_in_other_pages(self):
        menu = self.menu
        self.click(3)
        menu.shader_loading = 'CRT Royale'
        menu.show_page('sound')
        self.assertFalse(menu.shader_picker)
        self.assertFalse(menu.shader_loading)
        menu.show_page('display')
        self.assertEqual(menu.focus, 0)
        self.assertEqual(menu.items[0].action, 'display_filter')
