"""Menu-only checks. The four original choices work without a shader runtime."""

import os
import unittest
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from pop2 import slang
from pop2.game_menu import GameMenu
from pop2.preferences import DISPLAY_FILTERS
from pop2.slang.session import Selection, ShaderSession, enable


class InstallationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.library = self.project / 'shaders' / 'librashader.dll'
        self.root = self.library.parent / 'shaders_slang'
        (self.root / 'crt').mkdir(parents=True)
        for context in (patch.dict(os.environ, POP2_SLANG_ROOT='', POP2_SLANG_RUNTIME=''),
                        patch('pop2.paths.PROJECT_DIR', self.project),
                        patch('pop2.paths.CODE_DIR', self.project),
                        patch.object(slang.sys, 'platform', 'win32'),
                        patch.object(slang, 'get_platform', return_value='win-amd64')):
            context.start()
            self.addCleanup(context.stop)

    def test_only_the_game_folder_or_explicit_local_paths_enable_the_menu(self):
        scene = SimpleNamespace()
        (self.project / self.library.name).touch()
        enable(scene, {'path': str(self.library)})
        self.assertFalse(hasattr(scene, 'shaders'))
        self.library.touch()
        self.assertEqual(slang.installation(), (self.library, self.root))
        with patch.dict(os.environ, POP2_SLANG_RUNTIME='shaders/librashader.dll'):
            self.assertIsNone(slang.installation())
        with patch.dict(os.environ, POP2_SLANG_RUNTIME=str(self.project / self.library.name),
                        POP2_SLANG_ROOT=str(self.project / 'absent')):
            self.assertEqual(slang.installation(), (self.project / self.library.name, None))
        self.assertFalse(slang.local_path(PureWindowsPath(r'\\server\share\librashader.dll')))
        self.assertFalse(slang.local_path(self.project / '..' / self.library.name))
        with patch.object(Path, 'is_file', side_effect=PermissionError):
            self.assertIsNone(slang.installation())

    def test_windows_dll_cannot_enable_other_platforms_or_the_import_worker(self):
        self.library.touch()
        with patch.object(slang.sys, 'platform', 'linux'):
            self.assertIsNone(slang.installation())
        with patch.object(slang, 'get_platform', return_value='win-arm64'):
            self.assertIsNone(slang.installation())
        with patch('pop2.paths.BUNDLED_WORKER', True):
            self.assertIsNone(slang.installation())
        with patch.object(slang.sys, 'frozen', True, create=True):
            self.assertEqual(slang.installation(), (self.library, self.root))

    def test_unix_native_libraries_do_not_come_from_the_preset_collection(self):
        vendor = self.project / 'vendor/librashader'
        vendor.mkdir(parents=True)
        for system, ext in (('linux', 'so'), ('darwin', 'dylib')):
            with self.subTest(system=system), patch.object(slang.sys, 'platform', system):
                library = vendor / f'librashader.{ext}'
                (self.root / library.name).touch()
                self.assertIsNone(slang.installation())
                library.touch()
                self.assertEqual(slang.installation(), (library, self.root))

    def test_frozen_mac_uses_the_moved_app_not_its_writable_save_directory(self):
        contents = self.project / 'Moved game.app/Contents'
        library = contents / 'Frameworks/vendor/librashader/librashader.dylib'
        root = contents / 'Resources/shaders/shaders_slang'
        library.parent.mkdir(parents=True)
        library.touch()
        root.mkdir(parents=True)
        with patch.object(slang.sys, 'platform', 'darwin'), patch('pop2.paths.BUNDLED', True), \
                patch.object(slang.sys, 'executable', str(contents / 'MacOS/PoP2Mac')):
            self.assertEqual(slang.installation(), (library, root))

    def test_only_unmodified_shortcuts_follow_a_moved_app(self):
        session = ShaderSession(None, self.library, self.root)
        for action, digest in slang.SHIPPED.items():
            name, label = slang.PRESETS[action]
            old = self.project / 'old.app/Contents/Resources/shaders/shaders_slang/crt' / name
            selected = Selection('slang:1', label, action, old, SimpleNamespace(fingerprint=digest))
            saved = selected.saved()
            self.assertNotIn('path', saved)
            with self.subTest(preset=name), patch.object(session, '_start') as start:
                session.restore(saved)
                start.assert_called_once_with(action, self.root / 'crt' / name, digest)
                start.reset_mock()
                for bad in (dict(shortcut=[]), dict(shortcut='shader_file'), dict(fingerprint='b'*64),
                            dict(progressive=not saved['progressive'])):
                    session.restore({**saved, **bad})
                start.assert_not_called()
                # Choosing the file directly must never force Royale's shortcut settings.
                selected.action = 'shader_file'
                session.restore(selected.saved())
                start.assert_called_once_with('shader_file', old, digest)
                selected.action = action
                selected.worker.fingerprint = 'c' * 64
                self.assertEqual(selected.saved()['path'], str(old))
                self.assertNotIn('shortcut', selected.saved())
                start.reset_mock()
                session.restore(dict(path=str(self.root / 'crt' / name), fingerprint=digest,
                                     progressive=action == 'shader_royale'))
                start.assert_called_once_with(action, self.root / 'crt' / name, digest)

    def test_only_installed_shortcuts_are_active_and_browsing_always_works(self):
        self.library.touch()
        for row in (2, 1, 0):
            if row != 2:
                file = ('crt-aperture.slangp', 'crt-royale.slangp')[row]
                (self.root / 'crt' / file).touch()
            scene = SimpleNamespace()
            enable(scene, {})
            menu = GameMenu(page='display')
            scene.shaders.sync(menu)
            menu.focus = 3
            menu.key('Return')
            self.assertEqual(menu.focus, row)
            self.assertEqual(menu.key('Return'), ('shader_aperture', 'shader_royale', 'shader_file')[row])
            for missing in range(row):
                menu.focus = missing
                self.assertIn('missing', menu.display_help()[0])
                self.assertEqual(menu.key('Return'), 'changed')
            self.assertIsNone(scene.shaders.loading)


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
