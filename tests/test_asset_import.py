import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

from pop2.asset_import import AssetImport, ImportCancelled, ImportFailed
from pop2.asset_install import RECEIPT, InstallBusy, RecoveryPending, installation, recover_installation
from pop2.import_advice import os_problem
from pop2.paths import PROJECT_DIR


class AssetImportProcessTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.project = Path(directory.name)
        self.task = AssetImport(self.project)
        # Two files stand in for the full validated export in the mock worker.
        validation = patch('run_game.missing_assets', return_value=[])
        self.validate = validation.start()
        self.addCleanup(validation.stop)
        self.process = Mock()
        self.process.__enter__ = Mock(return_value=self.process)
        self.process.__exit__ = Mock(return_value=False)
        self.process.stdout = [json.dumps({'event': 'progress', 'message': 'Cavern scenery: room 1/32'}) + '\n']
        self.process.wait.return_value = 0
        self.process.poll.return_value = 0

    def start(self, command, **options):
        staging = Path(command[command.index('--output') + 1])
        (staging / 'Prince.rsrc').write_bytes(b'prepared resource')
        (staging / 'audio').mkdir()
        (staging / 'audio' / 'manifest.json').write_text('{}')
        return self.process

    def test_separate_python_process_reports_progress_and_publishes_complete_files(self):
        progress = Mock()
        with patch('pop2.asset_import.subprocess.Popen', side_effect=self.start) as launch:
            self.task.run('game.hfs', progress)
        self.assertEqual(launch.call_args.kwargs['cwd'], PROJECT_DIR)
        if sys.platform == 'win32':
            self.assertEqual(launch.call_args.kwargs['creationflags'],
                             subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        else:
            self.assertNotIn('creationflags', launch.call_args.kwargs)
            self.assertTrue(launch.call_args.kwargs['start_new_session'])
        self.assertIn('--progress-json', launch.call_args.args[0])
        self.assertIn('Cavern scenery: room 1/32', [call.args[0] for call in progress.call_args_list])
        self.assertEqual((self.project / 'assets/Prince.rsrc').read_bytes(), b'prepared resource')
        self.assertTrue((self.project / 'assets/audio/manifest.json').is_file())
        self.assertFalse(list((self.project / 'assets').glob('.setup-*')))
        self.assertIsNone(self.task.process)

    def test_process_failure_preserves_existing_installation_and_keeps_diagnostics(self):
        assets = self.project / 'assets'
        assets.mkdir()
        (assets / 'Prince.rsrc').write_bytes(b'old resource')
        self.process.stdout = ['Traceback: native recovery failed\n']
        self.process.wait.return_value = 1
        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaisesRegex(ValueError, 'native recovery failed')):
            self.task.run('game.hfs')
        self.assertEqual((assets / 'Prince.rsrc').read_bytes(), b'old resource')
        self.assertFalse(list(assets.glob('.setup-*')))
        self.assertIn('native recovery failed', (self.project / 'rendered/setup.log').read_text())

    def test_stages_reach_the_window_and_the_installation_is_counted(self):
        self.process.stdout = [json.dumps({'event': 'step', 'stage': 'scenery', 'done': 5, 'total': 1000}) + '\n',
                               json.dumps({'event': 'progress', 'message': 'Preparing music: A (1/2)'}) + '\n']
        steps = Mock()
        with patch('pop2.asset_import.subprocess.Popen', side_effect=self.start):
            self.task.run('game.hfs', Mock(), steps)
        calls = [call.args for call in steps.call_args_list]
        self.assertEqual(calls, [('scenery', 5, 1000), ('install', 0, 2), ('install', 1, 2), ('install', 2, 2)])

    def test_reported_problem_kind_and_message_survive_the_process(self):
        self.process.stdout = [
            json.dumps({'event': 'error', 'kind': 'archive', 'message': 'This is not a supported image'}) + '\n',
            'Asset extraction failed: This is not a supported image\n',
            'This file is an archive. Extract the disk image from it first.\n']
        self.process.wait.return_value = 1
        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaises(ImportFailed) as failure):
            self.task.run('game.hfs')
        self.assertEqual(failure.exception.kind, 'archive')
        self.assertTrue(str(failure.exception).startswith('This is not a supported image\nDetails: '))
        self.assertEqual(failure.exception.log, self.project / 'rendered/setup.log')

    def test_real_child_reports_invalid_image_and_cleans_up(self):
        image = self.project / 'invalid disk image.hfs'
        image.write_bytes(b'not HFS')
        with self.assertRaisesRegex(ImportFailed, 'not a supported Macintosh PoP2') as failure:
            self.task.run(image)
        self.assertEqual(failure.exception.kind, 'not_mac')
        self.assertIsNone(self.task.process)
        self.assertEqual(list((self.project / 'assets').iterdir()), [])
        self.assertIn('Asset extraction failed:', (self.project / 'rendered/setup.log').read_text())

    def test_cancel_before_launch_does_not_create_files_or_start_a_child(self):
        self.task.cancel()
        with (patch('pop2.asset_import.subprocess.Popen') as launch,
              self.assertRaises(ImportCancelled)):
            self.task.run('game.hfs')
        launch.assert_not_called()
        self.assertFalse((self.project / 'assets').exists())

    def test_cancel_while_recovering_terminates_child_and_removes_staged_output(self):
        self.process.poll.return_value = None
        self.process.terminate.side_effect = lambda: setattr(self.process.poll, 'return_value', 1)

        def output():
            self.task.cancel()
            yield 'Terminated\n'

        self.process.stdout = output()
        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaises(ImportCancelled)):
            self.task.run('game.hfs')
        self.process.terminate.assert_called_once()
        self.assertEqual(list((self.project / 'assets').iterdir()), [])

    def test_cancel_at_publication_boundary_does_not_install_resources(self):
        def progress(message):
            if message == 'Installing prepared game files...':
                self.task.cancel()

        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaises(ImportCancelled)):
            self.task.run('game.hfs', progress)
        self.assertEqual(list((self.project / 'assets').iterdir()), [])

    def installed(self):
        assets = self.project / 'assets'
        (assets / 'audio').mkdir(parents=True)
        (assets / 'Prince.rsrc').write_bytes(b'old resource')
        (assets / 'audio/manifest.json').write_bytes(b'old manifest')
        (assets / 'audio/custom.wav').write_bytes(b'local audio')
        return assets

    def snapshot(self):
        assets = self.project / 'assets'
        return {p.relative_to(assets): p.read_bytes() if p.is_file() else None
                for p in assets.rglob('*')}

    @unittest.skipUnless(sys.platform == 'win32', 'Windows file sharing semantics')
    def test_locked_second_file_restores_the_first_and_allows_retry(self):
        assets = self.installed()
        before = self.snapshot()
        steps = Mock()
        with patch('pop2.asset_import.subprocess.Popen', side_effect=self.start):
            with (assets / 'audio/manifest.json').open('rb'), self.assertRaises(OSError) as exc:
                self.task.run('game.hfs', steps=steps)
            self.assertEqual(os_problem(exc.exception), 'locked')
            steps.assert_any_call('install', 1, 2)
            self.assertEqual(self.snapshot(), before)
            self.assertIn('Installation failed:', (self.project / 'rendered/setup.log').read_text())
            AssetImport(self.project).run('game.hfs')
        self.assertEqual((assets / 'Prince.rsrc').read_bytes(), b'prepared resource')
        self.assertEqual((assets / 'audio/manifest.json').read_bytes(), b'{}')
        self.assertEqual((assets / 'audio/custom.wav').read_bytes(), b'local audio')

    def test_stop_after_a_replacement_and_a_new_file_restores_exact_tree(self):
        assets = self.installed()
        (assets / 'audio/manifest.json').unlink()
        before = self.snapshot()

        def stop(stage, done, total):
            if stage == 'install' and done == total:
                self.task.cancel()

        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaises(ImportCancelled)):
            self.task.run('game.hfs', steps=stop)
        self.assertEqual(self.snapshot(), before)

    def test_incomplete_worker_or_failed_final_check_keeps_the_old_files(self):
        self.installed()
        before = self.snapshot()
        for results in ([['Kid.rsrc']], [[], ['audio/manifest.json']]):
            self.validate.side_effect = results
            with (self.subTest(results=results),
                  patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
                  self.assertRaisesRegex(ImportFailed, 'Incomplete import')):
                AssetImport(self.project).run('game.hfs')
            self.assertEqual(self.snapshot(), before)

    def test_launcher_checks_staging_and_the_installed_copy_before_commit(self):
        self.installed()
        before = self.snapshot()
        task = AssetImport(self.project, background_checks=True)
        helper = Mock(returncode=0)
        helper.__enter__ = Mock(return_value=helper)
        helper.__exit__ = Mock(return_value=False)
        helper.communicate.side_effect = [(b'[]', b''), (b'["Kid.rsrc"]', b'')]
        checked = []

        def launch(command, **options):
            if '--output' in command:
                return self.start(command, **options)
            self.assertEqual(command[1:3], ['-m', 'pop2.asset_import'])
            checked.append(Path(command[-1]))
            return helper

        with (patch('pop2.asset_import.subprocess.Popen', side_effect=launch),
              self.assertRaisesRegex(ImportFailed, 'Kid.rsrc')):
            task.run('game.hfs')
        self.assertEqual(len(checked), 2)
        self.assertEqual(checked[0].parent, self.project.resolve() / 'assets')
        self.assertEqual(checked[1], self.project.resolve())
        self.validate.assert_not_called()
        self.assertIsNone(task.process)
        self.assertEqual(self.snapshot(), before)

    def test_failed_or_malformed_check_is_repeated_locally(self):
        task = AssetImport(self.project, background_checks=True)
        (self.project / 'rendered').mkdir()
        self.validate.return_value = ['Kid.rsrc']
        with patch('pop2.asset_import.subprocess.Popen') as launch:
            helper = launch.return_value.__enter__.return_value
            for status, output in [(1, b'[]'), (0, b'not JSON'), (0, b'{}'), (0, b'[1]')]:
                helper.returncode = status
                helper.communicate.return_value = output, b'failure'
                self.assertEqual(task.missing(self.project, {}), ['Kid.rsrc'])
        self.assertEqual(self.validate.call_count, 4)

    def test_bundled_helper_checks_the_requested_tree(self):
        from pop2.worker_app import main

        self.validate.return_value = ['missing.rsrc']
        with patch('builtins.print') as report:
            main(['--check-assets', str(self.project)])
        self.validate.assert_called_once_with(self.project)
        self.assertEqual(json.loads(report.call_args.args[0]), ['missing.rsrc'])

    def test_receipt_is_published_only_after_the_files_and_final_validation(self):
        self.installed()
        record = self.project / 'rendered' / RECEIPT
        record.parent.mkdir()
        record.write_bytes(b'old')

        def worker(command, **options):
            staging = Path(command[command.index('--output') + 1])
            (staging.parent / RECEIPT).write_bytes(b'new')
            return self.start(command, **options)

        with patch('pop2.asset_import.subprocess.Popen', side_effect=worker):
            self.validate.side_effect = [[], ['missing'], [], []]
            with self.assertRaises(ImportFailed):
                self.task.run('game.hfs')
            self.assertEqual(record.read_bytes(), b'old')
            self.task.run('game.hfs')
            self.assertEqual(record.read_bytes(), b'new')

    def test_verified_reimport_finishes_without_replacing_files(self):
        self.installed()
        before = self.snapshot()
        self.process.stdout = ['{"event": "verified"}\n']
        steps = Mock()
        with (patch('pop2.asset_import.subprocess.Popen', return_value=self.process),
              patch('pop2.asset_import.publish') as publish):
            self.task.run('game.hfs', steps=steps)
        publish.assert_not_called()
        self.assertEqual(steps.call_args.args, ('install', 1, 1))
        self.assertEqual(self.snapshot(), before)

    def test_simultaneous_start_or_retry_cannot_touch_active_import(self):
        with installation(self.project) as work:
            (work / 'assets/Prince.rsrc').write_bytes(b'working')
            with self.assertRaises(InstallBusy):
                recover_installation(self.project)
            with self.assertRaises(InstallBusy):
                self.task.run('game.hfs')
            self.assertEqual((work / 'assets/Prince.rsrc').read_bytes(), b'working')

    def test_process_exit_mid_install_recovers_on_next_start(self):
        self.installed()
        before = self.snapshot()
        # os._exit skips all cleanup, including the installation context.
        code = """
import os, sys
from pathlib import Path
from pop2.asset_install import installation, publish

def crash(stage, done, total):
    if done == 2:
        os._exit(79)

with installation(Path(sys.argv[1])) as work:
    (work / 'assets/Prince.rsrc').write_bytes(b'new resource')
    (work / 'assets/additions').mkdir()
    (work / 'assets/additions/test.dat').write_bytes(b'new data')
    (work / 'assets/last.dat').write_bytes(b'never installed')
    publish(work, crash, lambda: None, lambda: None)
"""
        child = subprocess.run([sys.executable, '-c', code, str(self.project)], cwd=PROJECT_DIR,
                               timeout=15, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        self.assertEqual(child.returncode, 79)
        self.assertEqual((self.project / 'assets/Prince.rsrc').read_bytes(), b'new resource')
        self.assertTrue((self.project / 'assets/additions/test.dat').is_file())
        recover_installation(self.project)
        self.assertEqual(self.snapshot(), before)

    def test_bad_journal_cannot_move_files_outside_assets_or_discard_backups(self):
        assets = self.installed()
        work = assets / '.setup-interrupted'
        (work / 'previous').mkdir(parents=True)
        (work / 'pop2-install-v1').touch()
        (work / 'previous/Prince.rsrc').write_bytes(b'old resource')
        (work / 'pending.json').write_text(json.dumps(dict(files=[['../notes', False]], folders=[])))
        (self.project / 'notes').write_bytes(b'keep me')
        before = self.snapshot()
        with self.assertRaises(RecoveryPending):
            recover_installation(self.project)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual((self.project / 'notes').read_bytes(), b'keep me')

    def test_blocked_rollback_preserves_backup_until_next_attempt(self):
        # The installer resolves the assets directory. Match its path even
        # when TEMP uses a Windows short name or a macOS directory alias.
        assets = self.installed().resolve()
        before = self.snapshot()
        replace = Path.replace

        def block_restore(source, target):
            if 'previous' in source.parts and target == assets / 'Prince.rsrc':
                raise PermissionError('file still open')
            return replace(source, target)

        self.validate.side_effect = [[], ['incomplete']]
        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              patch.object(Path, 'replace', block_restore), self.assertRaises(RecoveryPending)):
            self.task.run('game.hfs')
        self.assertEqual(next(assets.glob('.setup-*/previous/Prince.rsrc')).read_bytes(), b'old resource')
        self.assertEqual((assets / 'audio/manifest.json').read_bytes(), b'old manifest')
        recover_installation(self.project)
        self.assertEqual(self.snapshot(), before)

    def test_bad_progress_callback_also_reaps_a_running_child(self):
        self.process.poll.return_value = None
        self.process.terminate.side_effect = lambda: setattr(self.process.poll, 'return_value', 1)
        with (patch('pop2.asset_import.subprocess.Popen', side_effect=self.start),
              self.assertRaisesRegex(ValueError, 'callback')):
            self.task.run('game.hfs', Mock(side_effect=ValueError('callback')))
        self.process.terminate.assert_called_once()
        self.process.wait.assert_called_once()
        self.assertEqual(list((self.project / 'assets').iterdir()), [])


if __name__ == '__main__':
    unittest.main()
