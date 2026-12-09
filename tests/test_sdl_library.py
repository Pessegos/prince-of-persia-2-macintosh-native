"""Finding the SDL2 that pygame loaded, on Linux and macOS wheels."""

from pathlib import Path
import tempfile
import unittest

from pop2.gamepad import bundled_sdl_path, is_core_sdl, loaded_sdl_path


class SdlLibraryTests(unittest.TestCase):
    def test_only_the_core_library_counts(self):
        for name in ('libSDL2-2.0.so.0', 'libSDL2-2-1667c208.0.so.0.2800.4', 'libSDL2-2.0.0.dylib'):
            self.assertTrue(is_core_sdl(name), name)
        for name in ('libSDL2_mixer-2-673d03d7.0.so.0.600.3', 'libSDL2_ttf-2.0.so.0', 'SDL2.dll',
                     'libSDL2_image-2.0.0.dylib'):
            self.assertFalse(is_core_sdl(name), name)

    def test_the_mapped_wheel_copy_is_found_in_the_process_maps(self):
        with tempfile.TemporaryDirectory() as directory:
            maps = Path(directory) / 'maps'
            wheel = '/venv/site-packages/pygame.libs/libSDL2-2-1667c208.0.so.0.2800.4'
            maps.write_text(
                '7f00-7f01 r--p 00000000 08:01 1 /venv/site-packages/pygame.libs/'
                'libSDL2_mixer-2-673d03d7.0.so.0.600.3\n'
                f'7f02-7f03 r-xp 00001000 08:01 2 {wheel}\n'
                '7f04-7f05 rw-p 00000000 00:00 0 \n')
            self.assertEqual(loaded_sdl_path(str(maps)), wheel)
            self.assertIsNone(loaded_sdl_path(str(Path(directory) / 'missing')))

    def test_wheel_folders_beside_the_package(self):
        with tempfile.TemporaryDirectory() as directory:
            package = Path(directory) / 'pygame'
            (package / '.dylibs').mkdir(parents=True)
            (package / '.dylibs/libSDL2_mixer-2.0.0.dylib').touch()
            self.assertIsNone(bundled_sdl_path(str(package)))
            (package / '.dylibs/libSDL2-2.0.0.dylib').touch()
            self.assertEqual(bundled_sdl_path(str(package)), str(package / '.dylibs/libSDL2-2.0.0.dylib'))


if __name__ == '__main__':
    unittest.main()
