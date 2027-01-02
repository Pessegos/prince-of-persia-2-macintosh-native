"""Use the same file associations in the launcher, F2 and the exports list."""

import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
import unittest
from unittest.mock import patch

from pop2.desktop_files import file_filter
from pop2.screenshot_gallery import open_capture_folder
from pop2.video_history import open_video


class DesktopFilesTests(unittest.TestCase):
    def test_linux_associations_use_the_desktop_environment_in_both_menus(self):
        with TemporaryDirectory() as name:
            folder = Path(name) / 'Capturas de ecrã'
            folder.mkdir()
            movie = folder / 'Pérsia 2.MP4'
            movie.touch()
            with (patch.object(sys, 'platform', 'linux'),
                  patch.object(sys, 'frozen', True, create=True),
                  patch.dict(os.environ, {'LD_LIBRARY_PATH': '/game', 'LD_LIBRARY_PATH_ORIG': '/desktop'}),
                  patch('shutil.which', return_value='/usr/bin/xdg-open') as which,
                  patch('subprocess.Popen') as launch):
                for command in (['xdg-open'], ['gio', 'open']):
                    for target, show in ((folder, open_capture_folder), (movie, open_video)):
                        show(target)
                        self.assertEqual(launch.call_args.args[0], [*command, str(target)])
                        self.assertEqual(launch.call_args.kwargs['env']['LD_LIBRARY_PATH'], '/desktop')
                        self.assertEqual(os.environ['LD_LIBRARY_PATH'], '/game')
                    which.return_value = None

    def test_mac_uses_open_and_rejects_missing_or_non_video_files(self):
        with TemporaryDirectory() as name:
            folder = Path(name)
            movie = folder / 'Play.avi'
            data = folder / 'save.p2r'
            data.touch()
            with patch.object(sys, 'platform', 'darwin'), patch('subprocess.Popen') as launch:
                for path in (movie, data):
                    with self.assertRaises(FileNotFoundError):
                        open_video(path)
                launch.assert_not_called()
                movie.touch()
                open_video(movie)
                self.assertEqual(launch.call_args.args[0], ['open', str(movie)])
                open_capture_folder(folder)
                self.assertEqual(launch.call_args.args[0], ['open', str(folder)])

    def test_x11_patterns_cover_user_files_without_widening_native_filters(self):
        interp = tk.Tcl()
        for pattern, examples in (
                ('*.zip *.iso *.exe *.dat', ('PRINCECD.ISO', 'PRINCE.EXE', 'POP2.ZiP', 'MIDI.DAT')),
                ('*.p2r', ('Run.P2R', 'R.P2r', 'run.p2r')),
                ('*.mp4', ('Video.MP4', 'Clip.Mp4')),
                ('*.avi', ('Video.AVI', 'Run.avi')),
                ('*.slangp', ('CRT.SLANGP', 'Custom.SlangP'))):
            with patch.object(sys, 'platform', 'linux'):
                _, folded = file_filter('Filter', pattern)
            for name in examples:
                self.assertTrue(any(interp.call('string', 'match', p, name) for p in folded.split()), name)
                self.assertFalse(any(interp.call('string', 'match', p, name + '.bak') for p in folded.split()))
            for system in ('win32', 'darwin'):
                with patch.object(sys, 'platform', system):
                    self.assertEqual(file_filter('Filter', pattern), ('Filter', pattern))
