import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pop2.asset_import import STAGES, ImportFailed
import pop2.packaged_app as packaged_app
import pop2.prepare_game as prepare_game


class FakeImport:
    """Reports every stage as tools.extract_assets and AssetImport do."""

    def __init__(self, failure=None):
        self.failure = failure
        self.images = []

    def run(self, image, progress, steps):
        self.images.append(image)
        for stage, _label, _weight in STAGES:
            steps(stage, 0, 4)
            progress(f'{stage} work')
            if self.failure is not None and stage == 'scenery':
                raise self.failure
            for done in range(1, 5):
                steps(stage, done, 4)


def progress_lines(text):
    lines = [line.split(' ', 2) for line in text.splitlines()]
    return [(float(fraction), message) for word, fraction, message in lines if word == 'progress']


class PrepareTests(unittest.TestCase):
    """The launcher's windowless import (--prepare --game=IMAGE)."""

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        self.image = self.project / 'game.dsk'
        self.image.write_bytes(b'image')
        for target, value in (('preflight', lambda _image, _project: None),):
            patcher = patch.object(prepare_game, target, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        remember = patch.object(prepare_game, 'remember')
        self.remember = remember.start()
        self.addCleanup(remember.stop)

    def prepare(self, argv, task=None):
        output = io.StringIO()
        code = prepare_game.prepare(argv, self.project, output, task or FakeImport())
        return code, output.getvalue()

    def test_both_spellings_of_the_image_argument(self):
        for argv in ([f'--game={self.image}'], ['--game', str(self.image)]):
            with self.subTest(argv=argv):
                task = FakeImport()
                code, _text = self.prepare(argv, task)
                self.assertEqual(code, 0)
                self.assertEqual(task.images, [str(self.image)])

    def test_progress_lines_rise_to_one_and_the_image_is_remembered(self):
        code, text = self.prepare([f'--game={self.image}'])
        self.assertEqual(code, 0)
        lines = progress_lines(text)
        self.assertEqual(len(lines), len(text.splitlines()), text)
        fractions = [fraction for fraction, _message in lines]
        self.assertEqual(fractions, sorted(fractions))
        self.assertEqual(fractions[0], 0)
        self.assertEqual(lines[-1], (1.0, 'Game files ready'))
        messages = [message for _fraction, message in lines]
        self.assertIn('Drawing the level scenery', messages)
        self.assertIn('scenery work', messages)
        # Unchanged lines are not repeated.
        self.assertEqual(len(set(text.splitlines())), len(text.splitlines()))
        self.remember.assert_called_once_with(game_image=str(self.image.resolve()))

    def test_a_missing_image_argument_imports_nothing(self):
        for argv in ([], ['--game'], ['--game=']):
            with self.subTest(argv=argv):
                task = FakeImport()
                code, text = self.prepare(argv, task)
                self.assertEqual(code, 2)
                self.assertTrue(text.startswith('error '))
                self.assertEqual(task.images, [])
        self.remember.assert_not_called()

    def test_an_unusable_image_is_explained_as_the_window_would(self):
        task = FakeImport()
        with patch.object(prepare_game, 'preflight', return_value='compressed_dmg'):
            code, text = self.prepare([f'--game={self.image}'], task)
        self.assertEqual(code, 1)
        self.assertEqual(task.images, [])
        self.assertIn(prepare_game.problem('compressed_dmg').title, text)
        self.remember.assert_not_called()

    def test_a_failed_import_exits_with_its_problem(self):
        failure = ImportFailed('unsupported', 'Missing PRINCE.rsrc', self.project / 'setup.log')
        with patch('sys.stderr', io.StringIO()) as detail:
            code, text = self.prepare([f'--game={self.image}'], FakeImport(failure))
        self.assertEqual(code, 1)
        self.assertEqual(text.splitlines()[-1],
                         'error ' + ' '.join(vars(prepare_game.problem('unsupported'))[key]
                                              for key in ('title', 'advice')))
        self.assertIn('Missing PRINCE.rsrc', detail.getvalue())
        self.remember.assert_not_called()


class PackagedDispatchTests(unittest.TestCase):
    def test_prepare_runs_without_starting_the_game(self):
        with patch('pop2.prepare_game.prepare', return_value=0) as prepare, \
                patch('run_game.main') as game:
            packaged_app.main(['--prepare', '--game=x.dsk'])
        prepare.assert_called_once_with(['--game=x.dsk'])
        game.assert_not_called()

    def test_a_failed_prepare_sets_the_exit_code(self):
        with patch('pop2.prepare_game.prepare', return_value=1), patch('run_game.main') as game:
            with self.assertRaises(SystemExit) as stop:
                packaged_app.main(['--prepare', '--game=x.dsk'])
        self.assertEqual(stop.exception.code, 1)
        game.assert_not_called()

    def test_without_prepare_the_game_starts_as_before(self):
        with patch('pop2.prepare_game.prepare') as prepare, patch('run_game.main') as game:
            packaged_app.main([])
        game.assert_called_once_with([])
        prepare.assert_not_called()


class LauncherManifestTests(unittest.TestCase):
    """distribution/recomplauncher.json, shipped beside PoP2Mac.exe, against the port."""

    def setUp(self):
        import json

        self.manifest = json.loads((Path(__file__).resolve().parents[1] / 'distribution'
                                    / 'recomplauncher.json').read_text(encoding='utf-8'))

    def test_it_starts_the_portable_program_and_prepares_through_prepare_mode(self):
        self.assertEqual(self.manifest['format'], 1)
        self.assertNotIn('game', self.manifest)
        # One manifest for every system: the launcher runs the first program
        # that exists, so the Windows, macOS and Linux builds share it.
        programs = ['PoP2Mac.exe', 'PoP2Mac.app', 'PoP2Mac']
        self.assertEqual(self.manifest['start']['program'], programs)
        self.assertNotIn('args', self.manifest['start'])
        prepare = self.manifest['prepare']
        self.assertEqual(prepare['program'], programs)
        self.assertEqual(prepare['args'][0], '--prepare')
        # The copy as one argument, as the launcher leaves out whole arguments.
        self.assertEqual([item for item in prepare['args'] if '{input:game}' in item], ['--game={input:game}'])
        self.assertEqual(prepare_game.game_argument(
            [item.replace('{input:game}', 'C:/a b/game.dsk') for item in prepare['args'][1:]]), 'C:/a b/game.dsk')

    def test_the_system_floor_matches_the_unix_builds(self):
        system = self.manifest['system']
        self.assertEqual(system['linux'], {'glibc': '2.35'})
        self.assertEqual(system['macos'], {'version': '13.3'})
        build = (Path(__file__).resolve().parents[1] / 'tools' / 'build_unix.py').read_text(encoding='utf-8')
        self.assertIn("'LSMinimumSystemVersion': '13.3'", build)

    def test_saves_and_logs_are_where_the_game_writes_them(self):
        saves = '{home}/Saved Games/PoP2 Macintosh Native'
        # A portable folder (pop2.paths.user_data_dir) is backed up too, after
        # Saved Games: the launcher matches backed-up saves by position. Its
        # Saves button opens the first folder whose `if` exists.
        self.assertEqual(self.manifest['saves'], [saves, '{install}/portable'])
        self.assertEqual(self.manifest['folders']['saves'],
                         [{'path': '{install}/portable', 'if': '{install}/portable'}, {'path': saves}])
        # Windows and Linux log beside the program; the macOS app logs in the
        # launcher's data folder (RECOMPLAUNCHER_DATA, see pop2.paths).
        self.assertEqual(self.manifest['folders']['logs'],
                         [{'path': '{install}/rendered'}, {'path': '{data}/rendered'}])
        # The tests redirect these folders (POP2_USER_DATA), so read the
        # players' defaults from the sources.
        code = Path(__file__).resolve().parents[1] / 'pop2'
        for name in ('save_game.py', 'preferences.py', 'hall_of_fame.py'):
            with self.subTest(name=name):
                self.assertIn("Path.home() / 'Saved Games' / 'PoP2 Macintosh Native'",
                              (code / name).read_text(encoding='utf-8'))
        self.assertIn('OUTPUT_DIR = PROJECT_DIR / "rendered"', (code / 'paths.py').read_text(encoding='utf-8'))

    def test_the_label_names_every_image_type_the_window_accepts(self):
        from pop2.setup_game import IMAGE_TYPES

        (game,) = self.manifest['inputs']
        self.assertEqual((game['id'], game['role']), ('game', 'game'))
        patterns = IMAGE_TYPES[1].split()
        for pattern in patterns:
            self.assertIn(pattern.removeprefix('*'), game['label'])
        self.assertEqual(game['formats'], [{'type': 'file', 'extensions': [
            pattern.removeprefix('*.') for pattern in patterns]}])


if __name__ == '__main__':
    unittest.main()
