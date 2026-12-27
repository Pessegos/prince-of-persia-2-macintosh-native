"""The MP4 download is self-contained and keeps its rebuild and license material."""

import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from tools import build_ffmpeg as ff


class EncoderBuildTests(unittest.TestCase):
    def test_worker_starts_in_a_clean_install_before_enemy_data_has_been_imported(self):
        # A development checkout normally has game files. Isolate the
        # import in a new interpreter so cached combat tables cannot help.
        check = """\
import os
from pathlib import Path
import sys
os.environ['POP2_USER_DATA'] = sys.argv[1]
from pop2 import paths
paths.ASSET_DIR = Path(sys.argv[1]) / 'assets'
from pop2.packaged_app import main
main(['--export-video'])
"""
        child = subprocess.run([sys.executable, '-B', '-c', check, str(self.root)],
                               input=b'{"op":"check","imported":false}\n',
                               capture_output=True, timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        reports = [json.loads(line[6:]) for line in child.stdout.splitlines() if line.startswith(b'video ')]
        self.assertEqual([r['painter'] for r in reports], ['ReplayPictures'])
        self.assertTrue(reports[0]['tk'])
        self.assertFalse((self.root / 'assets').exists())

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_windows_assembler_can_be_local_to_the_build_environment(self):
        root = self.root / 'msys'
        tools = root / 'mingw64/bin'
        scripts = self.root / 'venv/Scripts'
        for folder in (tools, scripts, root / 'usr/bin'):
            folder.mkdir(parents=True)
        (tools / 'gcc.exe').touch()
        (root / 'usr/bin/bash.exe').touch()
        for name in ('crt', 'libgcc', 'libstdc++', 'libwinpthread'):
            (root / 'mingw64/share/licenses' / name).mkdir(parents=True)
        with patch.object(ff, 'msys_root', return_value=root), \
                patch.object(sys, 'executable', str(scripts / 'python.exe')), \
                patch.object(sys, 'prefix', str(scripts.parent)):
            with self.assertRaisesRegex(RuntimeError, 'NASM'):
                ff.windows_environment(self.root / 'missing', {})
            (scripts / 'nasm.exe').touch()
            env = {'PATH': 'other programs'}
            ff.windows_environment(self.root / 'local', env)
            self.assertEqual(env['PATH'].split(os.pathsep), list(map(str, (tools, root / 'usr/bin', scripts))))
            (tools / 'nasm.exe').touch()
            ff.windows_environment(self.root / 'system', env)
            self.assertEqual(env['PATH'].split(os.pathsep), list(map(str, (tools, root / 'usr/bin'))))

    def test_bad_download_or_cached_source_cannot_reach_the_build(self):
        expected = hashlib.sha256(b'known').hexdigest()
        with patch.object(ff, 'SOURCES', {'src.gz': (expected, 'https://example.invalid/src')}), \
                patch.object(ff, 'urlopen', return_value=BytesIO(b'unexpected')) as fetch:
            with self.assertRaisesRegex(ValueError, 'download'):
                list(ff.sources(self.root))
            self.assertFalse((self.root / 'src.gz').exists())
            (self.root / 'src.gz').write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError, 'cached'):
                list(ff.sources(self.root))
            (self.root / 'src.gz').write_bytes(b'known')
            self.assertEqual(list(ff.sources(self.root)), [self.root / 'src.gz'])
            fetch.assert_called_once()

    def test_one_identical_source_zip_for_all_builds_including_crlf_checkouts(self):
        sources = []
        script = ff.SCRIPT.read_text()
        for name in ff.SOURCES:
            self.assertIn(name, script)
            path = self.root / name
            path.write_bytes(b'\x00\r\n' + name.encode())
            sources.append(path)
        unix, windows = self.root / 'source/encoder-source.zip', self.root / 'win.zip'
        ff.source_archive(unix, sources)
        instructions = self.root / ff.INSTRUCTIONS.name
        instructions.write_bytes(ff.INSTRUCTIONS.read_text().replace('\n', '\r\n').encode())
        with patch.object(ff, 'INSTRUCTIONS', instructions):
            ff.source_archive(windows, sources)
        self.assertEqual(unix.read_bytes(), windows.read_bytes())
        with ZipFile(unix) as archive:
            checksums = archive.read('FFmpeg-source/SHA256SUMS').decode().splitlines()
            self.assertEqual({line.split('  ')[1] for line in checksums},
                             {*ff.SOURCES, 'build_ffmpeg.sh', 'FFmpeg.txt', 'LICENSE'})
            for entry in checksums:
                checksum, name = entry.split('  ')
                self.assertEqual(hashlib.sha256(archive.read('FFmpeg-source/' + name)).hexdigest(), checksum)
            for path in sources:
                self.assertEqual(archive.read('FFmpeg-source/' + path.name), path.read_bytes())
        game = self.root / 'game.zip'
        info = dict(source=unix.name, source_sha256=ff.digest(unix))
        with patch.object(ff, 'SOURCES', {p.name: (ff.digest(p),) for p in sources}):
            ff.check_source(game, info)
        with self.assertRaisesRegex(ValueError, 'upstream source'):
            ff.check_source(game, info)
        unix.write_bytes(b'wrong version')
        with self.assertRaisesRegex(ValueError, 'mismatched'):
            ff.check_source(game, info)

    def test_check_actual_program_including_gpl_network_and_encoder_mismatch(self):
        reports = {
            '-version': 'ffmpeg version 9.1 Copyright\nconfiguration: --disable-network',
            '-L': 'GNU Lesser General Public License',
            '-protocols': 'Input:\n  file\n  pipe\nOutput:\n  file\n  pipe',
            '-encoders': (' V..... = Video\n V....D libvpx-vp9\n A....D libopus\n'
                          ' V....D h264_nvenc\n V....D h264_amf\n'),
        }

        def probe(command, **kwargs):
            return reports[command[-1]]

        with patch.object(ff.sys, 'platform', 'linux'), patch.object(ff.subprocess, 'check_output', probe):
            self.assertEqual(ff.inspect_encoder('ffmpeg'), ['h264_amf', 'h264_nvenc', 'libopus', 'libvpx-vp9'])
            for option, value in (('-version', reports['-version'] + ' --enable-gpl'),
                                  ('-version', reports['-version'] + ' --enable-nonfree'),
                                  ('-L', 'GNU General Public License'),
                                  ('-protocols', reports['-protocols'] + '\n  https'),
                                  ('-encoders', reports['-encoders'] + ' V...B. libx264'),
                                  ('-encoders', ' V....D libvpx-vp9')):
                with self.subTest(value=value), patch.dict(reports, {option: value}), self.assertRaises(ValueError):
                    ff.inspect_encoder('ffmpeg')

    def test_a_missing_license_or_build_instructions_blocks_a_portable_download(self):
        binary = self.root / ff.PROGRAM
        binary.write_bytes(b'helper')
        binary.chmod(0o755)
        for name in ff.NOTICES:
            path = self.root / 'licenses/FFmpeg' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('notice')
        ff.validate(binary, self.root)
        for name in ('SOURCE.txt', 'COPYING.LGPLv2.1', 'libvpx/PATENTS', 'opus/COPYING', 'build_ffmpeg.sh'):
            path = self.root / 'licenses/FFmpeg' / name
            path.write_bytes(b'')
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'notice'):
                ff.validate(binary, self.root)
            path.write_text('notice')
