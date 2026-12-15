"""The DOS music prepared from the Sound page: the DOS game read from a folder,
a ZIP or a file in its folder, its files kept, both versions made by the worker, the
menu's entries and the window's dialogs. Synthetic data; with POP2_DOS_GAME
and POP2_MT32_ROMS also the real files, zipped."""

import contextlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from PIL import Image

from pop2 import dos_audio, mt32, opl
from pop2.audio import DOS_MT32_MUSIC, DOS_SB_MUSIC
from pop2.dos_music_preparation import (RENDERINGS, DosMusicPreparation, kept_dos_files, mt32_preparable,
                                        outdated_versions, updatable_versions)
from pop2.game_menu import GameMenu
from pop2.paths import ASSET_DIR
from pop2.preferences import Preferences
from tests.test_dos_audio import PRESETS, archive, dat, number, song, stub_driver
from tests.test_mt32_music import stub_mpu_driver
from tools.extract_dos_audio import keep_dos_files, main, prepare_all

MT32_SETUP = b'\x02' + song([(0, b'\xff\x03\x09MT-32.mff')])
FILES = {'MIDISND.DAT': b'songs', 'NISMIDI.DAT': b'scenes', 'SNDDRVRS/MSB_PRO.DRV': stub_driver(),
         'SNDDRVRS/PRESET33.DEF': PRESETS, 'SNDDRVRS/MMPU401.DRV': stub_mpu_driver(),
         'SNDDRVRS/PRESET40.DEF': MT32_SETUP, 'PRINCE.EXE': b'MZ'}


def game_of(files, origin='test'):
    return dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, origin)


def write_zip(path, files, prefix=''):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive_file:
        for name, data in files.items():
            archive_file.writestr(prefix + name, data)
    return path


def named(name, events, division=480):
    return song([(0, b'\xff\x03' + number(len(name)) + name.encode()), *events], division)


def playable_game():
    """A DOS game whose rooftop song the FM driver plays, as in tests.test_dos_audio."""
    roof = named('RoofA.mff', [(0, b'\x90\x3c\x40'), (480, b'\x80\x3c\0')])
    return {**FILES, 'MIDISND.DAT': dat({('snd', 10246): b'\2' + roof}),
            'NISMIDI.DAT': dat({('snd', 25010): b'\2' + named('Opening1.mff', [(480, b'\x80\x3c\0')])})}


def macintosh_audio(folder):
    """An imported audio folder with the one Macintosh song to match."""
    audio = Path(folder, 'audio')
    audio.mkdir()
    (audio / 'cue-40.mid').write_bytes(named('RoofA.mmf', [(960, b'\x80\x3c\0')]))
    manifest = {'schema': 1, 'cues': {'40': {'kind': 'midi', 'file': 'cue-40.wav', 'name': 'RoofA.mmf'}}}
    (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
    return audio


class SourceTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_a_zip_of_the_game_s_folder(self):
        # As the user's own PoP2.zip: the folder zipped, in any letter case and depth.
        path = write_zip(self.root / 'PoP2.zip', {name.title(): data for name, data in FILES.items()},
                         'Games/PoP2/')
        game = dos_audio.open_dos_game(path)
        self.assertEqual(game.origin, 'PoP2.zip')
        self.assertEqual(game.read('MIDISND.DAT'), b'songs')
        self.assertEqual(dos_audio.mt32_files(game), (FILES['SNDDRVRS/MMPU401.DRV'], MT32_SETUP))
        # The ZIP is read when a file is needed, not kept open.
        path.unlink()
        self.assertFalse(path.exists())

    def test_a_zip_of_the_cd_s_installer_archive(self):
        path = write_zip(self.root / 'cd.zip', {'PRINCE2/PRINCE1': archive(
            {name: data for name, data in FILES.items() if name != 'PRINCE.EXE'}), 'README.TXT': b'x'})
        game = dos_audio.open_dos_game(path)
        self.assertEqual(game.origin, 'cd.zip (PRINCE2/PRINCE1)')
        self.assertEqual(game.read('SNDDRVRS/MSB_PRO.DRV'), FILES['SNDDRVRS/MSB_PRO.DRV'])

    def test_a_zip_without_the_game(self):
        path = write_zip(self.root / 'other.zip', {'PoP2Mac/PoP2Mac.exe': b'MZ', 'readme.txt': b'x'})
        with self.assertRaisesRegex(dos_audio.DosFilesMissing, 'MIDISND.DAT'):
            dos_audio.open_dos_game(path)

    def test_any_file_in_the_game_s_folder(self):
        folder = self.root / 'PoP2'
        for name, data in FILES.items():
            (folder / name).parent.mkdir(parents=True, exist_ok=True)
            (folder / name).write_bytes(data)
        for chosen in (folder / 'PRINCE.EXE', folder / 'SNDDRVRS' / 'MSB_PRO.DRV'):
            game = dos_audio.open_dos_game(chosen)
            self.assertEqual((game.origin, game.read('MIDISND.DAT')), ('PoP2', b'songs'))
        (self.root / 'elsewhere.txt').write_bytes(b'x')
        with self.assertRaises(dos_audio.DosFilesMissing):
            dos_audio.open_dos_game(self.root / 'elsewhere.txt')
        with self.assertRaises(OSError):
            dos_audio.open_dos_game(self.root / 'missing.zip')


class KeepTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def kept(self):
        folder = self.root / 'dos-files'
        return sorted(str(path.relative_to(folder)).replace('\\', '/') for path in folder.rglob('*') if path.is_file())

    def test_both_drivers_files_are_kept(self):
        folder = keep_dos_files(game_of(FILES), self.root)
        self.assertEqual(folder, kept_dos_files(self.root))
        self.assertEqual(self.kept(), ['MIDISND.DAT', 'NISMIDI.DAT', 'SNDDRVRS/MMPU401.DRV', 'SNDDRVRS/MSB_PRO.DRV',
                                       'SNDDRVRS/PRESET33.DEF', 'SNDDRVRS/PRESET40.DEF'])
        kept = dos_audio.open_dos_game(folder)
        self.assertEqual(dos_audio.fm_files(kept), (FILES['SNDDRVRS/MSB_PRO.DRV'], PRESETS))
        self.assertEqual(dos_audio.mt32_files(kept), (FILES['SNDDRVRS/MMPU401.DRV'], MT32_SETUP))
        self.assertFalse(list(self.root.glob('.dos-files-new')))

    def test_installed_copies_and_a_game_with_one_driver(self):
        # An installation set up for an MT-32 keeps its copies as MIDI.DRV and PRESETS.DEF.
        keep_dos_files(game_of({'MIDISND.DAT': b'songs', 'MIDI.DRV': FILES['SNDDRVRS/MMPU401.DRV'],
                                'PRESETS.DEF': MT32_SETUP}), self.root)
        self.assertEqual(self.kept(), ['MIDISND.DAT', 'SNDDRVRS/MMPU401.DRV', 'SNDDRVRS/PRESET40.DEF'])
        # Another game replaces it: nothing of the first is left.
        keep_dos_files(game_of({'MIDISND.DAT': b'other', 'SNDDRVRS/MSB_PRO.DRV': stub_driver(),
                                'SNDDRVRS/PRESET33.DEF': PRESETS}), self.root)
        self.assertEqual(self.kept(), ['MIDISND.DAT', 'SNDDRVRS/MSB_PRO.DRV', 'SNDDRVRS/PRESET33.DEF'])
        self.assertEqual((self.root / 'dos-files' / 'MIDISND.DAT').read_bytes(), b'other')

    def test_nothing_is_kept_without_a_driver(self):
        self.assertIsNone(keep_dos_files(game_of({'MIDISND.DAT': b'songs'}), self.root))
        self.assertIsNone(kept_dos_files(self.root))
        self.assertFalse((self.root / 'dos-files').exists())

    def test_the_speaker_needs_no_driver(self):
        keep_dos_files(game_of({'MIDISND.DAT': b'songs', 'IBMSND.DAT': b'beeps'}), self.root)
        self.assertEqual(self.kept(), ['IBMSND.DAT', 'MIDISND.DAT'])

    def test_the_mt32_can_be_made_from_files_with_its_driver(self):
        keep_dos_files(game_of({'MIDISND.DAT': b'x', 'SNDDRVRS/MSB_PRO.DRV': stub_driver(),
                                'SNDDRVRS/PRESET33.DEF': PRESETS}), self.root)
        self.assertFalse(mt32_preparable(self.root))
        keep_dos_files(game_of(FILES), self.root)
        self.assertEqual(mt32_preparable(self.root), mt32.available())


@unittest.skipUnless(opl.available(), 'The OPL emulator is not built (python -m tools.build_opl)')
class PrepareAllTests(unittest.TestCase):
    """--all: the DOS files kept and every version the game and ROMs allow."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)
        self.audio = macintosh_audio(self.root)
        self.zip = write_zip(self.root / 'PoP2.zip', playable_game(), 'PoP2/')

    def tearDown(self):
        self.directory.cleanup()

    def test_the_sound_blaster_music_and_the_files_without_roms(self):
        stages, steps = [], []
        prepared, skipped = prepare_all(self.zip, self.audio, rom_folders=[], stages=stages.append,
                                        steps=lambda *step: steps.append(step), workers=1)
        self.assertEqual(sorted(prepared), [DOS_SB_MUSIC])
        self.assertEqual(sorted(prepared[DOS_SB_MUSIC]['cues']), ['40'])
        self.assertIn(DOS_MT32_MUSIC, skipped)
        self.assertEqual(stages, [{DOS_SB_MUSIC: 1.0}])
        # The one song's share: its length and tail, in interrupts.
        work = prepared[DOS_SB_MUSIC]['cues']['40']['duration'] * 240 + 120
        self.assertEqual(steps, [(DOS_SB_MUSIC, 0, work), (DOS_SB_MUSIC, work, work)])
        self.assertTrue((self.audio / DOS_SB_MUSIC / 'manifest.json').is_file())
        self.assertTrue((kept_dos_files(self.audio) / 'SNDDRVRS' / 'MMPU401.DRV').is_file())

    def test_cd_workers_match_the_serial_driver_and_keep_the_same_timing(self):
        serial, skipped = prepare_all(self.zip, self.audio, rom_folders=[], workers=1)
        path = self.audio / DOS_SB_MUSIC / serial[DOS_SB_MUSIC]['cues']['40']['file']
        expected = path.read_bytes()
        path.unlink()
        parallel, omitted = prepare_all(self.zip, self.audio, rom_folders=[], parallel=True, workers=2)
        self.assertEqual(omitted, skipped)
        self.assertEqual(parallel, serial)
        self.assertEqual(path.read_bytes(), expected)

    def test_cd_workers_share_the_budget_between_both_synthesizers(self):
        roms = Mock(model='test', pcm=[Mock()])
        for budget in range(2, 11):
            with self.subTest(budget=budget), patch.object(mt32, 'find_roms', return_value=roms), \
                    patch.object(mt32, 'available', return_value=True), \
                    patch('tools.extract_dos_audio.extract_dos_audio') as extract:
                prepare_all(self.zip, self.audio, parallel=True, workers=budget, keep=False)
                counts = {call.kwargs['roms'] is roms: call.kwargs['workers'] for call in extract.call_args_list}
                fm, roland = counts[False], counts[True]
                self.assertEqual(fm + roland, budget)
                self.assertGreaterEqual(fm, 1)
                self.assertGreaterEqual(roland, fm)
                if budget == 10:
                    self.assertEqual((fm, roland), (4, 6))

    def run_tool(self, *arguments):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()):
            try:
                code = main([*map(str, arguments), '--audio', str(self.audio), '--progress-json'])
            except SystemExit as stopped:
                code = stopped.code
        return code, [json.loads(line) for line in output.getvalue().splitlines()]

    def test_the_worker_s_events(self):
        code, events = self.run_tool(self.zip, '--all', '--roms', self.root / 'no roms here')
        self.assertEqual(code, 0)
        kinds = [event['event'] for event in events]
        self.assertEqual(kinds[kinds.index('stages')], 'stages')
        self.assertEqual(events[kinds.index('stages')]['stages'], {DOS_SB_MUSIC: 1.0})
        steps = [(event['stage'], event['done'], event['total']) for event in events if event['event'] == 'step']
        self.assertEqual(steps, [(DOS_SB_MUSIC, 0, steps[0][2]), (DOS_SB_MUSIC, steps[0][2], steps[0][2])])
        self.assertEqual(events[-1]['event'], 'done')
        self.assertEqual(events[-1]['prepared'], [DOS_SB_MUSIC])
        self.assertIn(DOS_MT32_MUSIC, events[-1]['skipped'])

    def test_the_update_prepares_again_only_what_an_older_port_prepared(self):
        code, events = self.run_tool(self.zip, '--all', '--roms', self.root / 'no roms here')
        self.assertEqual(code, 0)
        kept = kept_dos_files(self.audio)
        code, events = self.run_tool(kept, '--update')
        self.assertEqual((code, events), (0, [{'event': 'done', 'prepared': [], 'skipped': {}}]))
        manifest_path = self.audio / DOS_SB_MUSIC / 'manifest.json'
        manifest = json.loads(manifest_path.read_text(encoding='ascii'))
        manifest_path.write_text(json.dumps({**manifest, 'rendering': RENDERINGS[DOS_SB_MUSIC] - 1}), encoding='ascii')
        with patch('tools.extract_dos_audio.keep_dos_files') as keep:
            code, events = self.run_tool(kept, '--update')
        self.assertEqual(code, 0)
        keep.assert_not_called()      # read from the kept files, not kept again
        self.assertEqual([event['stages'] for event in events if event['event'] == 'stages'], [{DOS_SB_MUSIC: 1.0}])
        self.assertEqual(events[-1]['prepared'], [DOS_SB_MUSIC])
        self.assertEqual(json.loads(manifest_path.read_text(encoding='ascii'))['rendering'],
                         RENDERINGS[DOS_SB_MUSIC])

    def test_what_the_worker_says_about_a_file_that_is_not_the_game(self):
        (self.root / 'pop2.hfs').write_bytes(bytes(4096))
        code, events = self.run_tool(self.root / 'pop2.hfs', '--all')
        self.assertEqual(code, 1)
        self.assertEqual(events[-1]['event'], 'error')
        self.assertIn('No DOS Prince of Persia 2 files', events[-1]['message'])
        code, events = self.run_tool(self.zip, '--all', '--mt32', 'roms')
        self.assertEqual((code, events[-1]['event']), (1, 'error'))


class OutdatedTests(unittest.TestCase):
    """The music an older port prepared, and what the game can do about it."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def prepared(self, version, manifest):
        (self.root / version).mkdir(exist_ok=True)
        text = manifest if isinstance(manifest, str) else json.dumps(manifest)
        (self.root / version / 'manifest.json').write_text(text, encoding='ascii')

    def test_the_versions_an_older_port_prepared(self):
        self.assertEqual(outdated_versions(self.root), ())
        self.prepared(DOS_SB_MUSIC, {'schema': 1, 'rendering': RENDERINGS[DOS_SB_MUSIC] - 1, 'cues': {}})
        self.prepared(DOS_MT32_MUSIC, {'schema': 1, 'rendering': RENDERINGS[DOS_MT32_MUSIC], 'cues': {}})
        self.assertEqual(outdated_versions(self.root), (DOS_SB_MUSIC,))
        # Without a rendering, the first ones; a newer port's is left alone.
        self.prepared(DOS_SB_MUSIC, {'schema': 1, 'cues': {}})
        self.prepared(DOS_MT32_MUSIC, {'schema': 1, 'rendering': RENDERINGS[DOS_MT32_MUSIC] + 1, 'cues': {}})
        self.assertEqual(outdated_versions(self.root), (DOS_SB_MUSIC,))
        self.prepared(DOS_SB_MUSIC, '{not json')
        self.assertEqual(outdated_versions(self.root), ())

    def test_what_the_game_updates_by_itself(self):
        for version in (DOS_SB_MUSIC, DOS_MT32_MUSIC):
            self.prepared(version, {'schema': 1, 'rendering': 1, 'cues': {}})
        with patch('pop2.opl.available', return_value=True), patch('pop2.mt32.available', return_value=True), \
                patch('pop2.mt32.rom_folders', return_value=[Path('usual')]), \
                patch('pop2.mt32.find_roms', return_value=object()) as find_roms:
            self.assertEqual(updatable_versions(self.root), ())      # the DOS files were not kept
            keep_dos_files(game_of(FILES), self.root)
            self.assertEqual(updatable_versions(self.root), (DOS_SB_MUSIC, DOS_MT32_MUSIC))
            find_roms.assert_called_with(Path('usual'))
            find_roms.return_value = None
            self.assertEqual(updatable_versions(self.root), (DOS_SB_MUSIC,))


class WorkerTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_the_worker_s_commands(self):
        from pop2.child_process import worker_command

        self.assertEqual(DosMusicPreparation.from_dos_game(self.root, 'PoP2.zip').command, worker_command(
            'tools.extract_dos_audio', Path('PoP2.zip'), '--audio', self.root, '--all', '--progress-json'))
        self.assertEqual(DosMusicPreparation.from_dos_game(self.root, 'PoP2.zip', 'roms').command[-4:],
                         ['--all', '--roms', 'roms', '--progress-json'])
        keep_dos_files(game_of(FILES), self.root)
        self.assertEqual(DosMusicPreparation.mt32_from_kept_files(self.root, None).command, worker_command(
            'tools.extract_dos_audio', self.root / 'dos-files', '--audio', self.root, '--mt32', '--progress-json'))
        self.assertEqual(DosMusicPreparation.mt32_from_kept_files(self.root, 'roms').command, worker_command(
            'tools.extract_dos_audio', self.root / 'dos-files', '--audio', self.root, '--mt32', Path('roms'),
            '--progress-json'))
        self.assertEqual(DosMusicPreparation.update(self.root).command, worker_command(
            'tools.extract_dos_audio', self.root / 'dos-files', '--audio', self.root, '--update', '--progress-json'))
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'linux'), \
                patch.object(sys, 'executable', '/games/PoP2Mac/PoP2Mac'):
            self.assertEqual(worker_command('tools.extract_dos_audio', 'files')[:2],
                             ['/games/PoP2Mac/PoP2Mac', '--prepare-dos-music'])

    def test_the_build_s_worker_runs_the_tool(self):
        from pop2.worker_app import main as worker

        with patch('tools.extract_dos_audio.main', return_value=0) as tool, self.assertRaises(SystemExit) as ended:
            worker(['--prepare-dos-music', 'files', '--progress-json'])
        tool.assert_called_once_with(['files', '--progress-json'])
        self.assertEqual(ended.exception.code, 0)

    def run_worker(self, *lines, code=0):
        script = 'import json, sys\n' + ''.join(f'print(json.dumps({line!r}))\n' if isinstance(line, dict)
                                                 else f'print({line!r})\n' for line in lines) + f'sys.exit({code})'
        preparation = DosMusicPreparation([sys.executable, '-c', script]).start()
        preparation.thread.join(30)
        self.assertTrue(preparation.finished)
        return preparation

    def test_one_version_s_progress(self):
        preparation = self.run_worker(*(dict(event='step', done=done, total=4) for done in range(4)),
                                      'a line that is not JSON', dict(event='done', prepared=[DOS_MT32_MUSIC]))
        self.assertEqual(preparation.fraction, 0.75)
        self.assertEqual((preparation.error, preparation.prepared), (None, (DOS_MT32_MUSIC,)))

    def test_both_versions_progress_by_their_shares(self):
        preparation = self.run_worker(
            dict(event='stages', stages={DOS_SB_MUSIC: 1.0, DOS_MT32_MUSIC: 3.0}),
            dict(event='step', stage=DOS_SB_MUSIC, done=10, total=10),
            dict(event='step', stage=DOS_MT32_MUSIC, done=5, total=10),
            dict(event='done', prepared=[DOS_SB_MUSIC], skipped={DOS_MT32_MUSIC: 'stopped'}))
        self.assertEqual(preparation.fraction, (1.0 + 3.0 * 0.5) / 4.0)
        self.assertEqual(preparation.skipped, {DOS_MT32_MUSIC: 'stopped'})

    def test_what_the_worker_reports_when_it_fails(self):
        self.assertEqual(self.run_worker(dict(event='error', message='No ROMs'), code=1).error, 'No ROMs')
        self.assertEqual(self.run_worker('Traceback: it broke', code=2).error, 'Traceback: it broke')
        preparation = DosMusicPreparation([str(self.root / 'no such program')]).start()
        self.assertTrue(preparation.finished and preparation.error)


class MenuTests(unittest.TestCase):
    def source_row(self, menu):
        return next(i for i, item in enumerate(menu.items) if item.action == 'music_source')

    def drawn_texts(self, menu):
        font = Mock()
        font.text.side_effect = lambda value, color=None: Image.new('RGBA', (9 * len(value), 10), color)
        menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
        return [args[0] for args, _kwargs in font.text.call_args_list]

    def open_on(self, menu, index):
        menu.focus = self.source_row(menu)
        menu.key('Return')
        for _ in range(index):
            menu.key('Down')
        return menu

    def test_the_dimmed_sound_blaster_asks_for_the_dos_game(self):
        menu = self.open_on(GameMenu(page='sound', dos_choosable=(DOS_SB_MUSIC, DOS_MT32_MUSIC)), 1)
        self.assertIn('Choose DOS game...', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'dos_game')
        self.assertEqual((menu.dos_request, menu.dropdown), (DOS_SB_MUSIC, False))
        menu.key('Return')
        x, y, _right, _bottom = menu.soundtrack_option_rect(1)
        self.assertEqual(menu.click(x + 5, y + 5), 'dos_game')

    def test_the_pc_speaker_is_the_fourth_and_asks_for_the_dos_game(self):
        menu = self.open_on(GameMenu(page='sound', dos_choosable=('dos-speaker',)), 3)
        texts = self.drawn_texts(menu)
        self.assertIn('PC Speaker', texts)
        self.assertIn('Choose DOS game...', texts)
        self.assertEqual(menu.key('Return'), 'dos_game')
        self.assertEqual(menu.dos_request, 'dos-speaker')
        # Inside the panel.
        _x, _y, _right, bottom = menu.soundtrack_option_rect(3)
        self.assertLessEqual(bottom, menu.SOUND_PANEL[3])

    def test_dos_picker_back_returns_to_the_requested_soundtrack(self):
        menu = self.open_on(GameMenu(page='sound', dos_choosable=('dos-speaker',)), 3)
        for key in ('Escape', 'Return'):
            self.assertEqual(menu.key('Return'), 'dos_game')
            menu.open_dos_picker()
            self.assertEqual(menu.option_index, 0)
            self.assertTrue({'Choose DOS game', 'PC Speaker', 'Choose folder...', 'Choose file...', 'Back'}
                            <= set(self.drawn_texts(menu)))
            self.assertEqual(menu.key('Up'), 'changed')
            self.assertEqual(menu.option_index, 2)
            self.assertEqual(menu.key(key), 'changed')
            self.assertTrue(menu.dropdown)
            self.assertEqual(menu.option_index, 3)
            self.assertEqual(menu.music_source, 'mac')
        menu.key('Escape')
        self.assertFalse(menu.dropdown)

    def test_the_soundtrack_row_names_its_key(self):
        sources = ('mac', DOS_SB_MUSIC, DOS_MT32_MUSIC)
        menu = GameMenu(page='sound', music_sources=sources)
        self.assertNotIn(menu.SOUNDTRACK_HINT, self.drawn_texts(menu))     # on Master
        menu.focus = self.source_row(menu)
        self.assertIn(menu.SOUNDTRACK_HINT, self.drawn_texts(menu))
        self.assertIn(menu.SOUNDTRACK_HINT, self.drawn_texts(self.open_on(GameMenu(page='sound',
                                                                                   music_sources=sources), 1)))
        # A soundtrack's news comes first; with one prepared there is no other to take.
        menu = GameMenu(page='sound', music_sources=sources, soundtrack_status=('ready', 'DOS music ready'))
        menu.focus = self.source_row(menu)
        texts = self.drawn_texts(menu)
        self.assertIn('DOS music ready', texts)
        self.assertNotIn(menu.SOUNDTRACK_HINT, texts)
        menu = GameMenu(page='sound')
        menu.focus = self.source_row(menu)
        self.assertNotIn(menu.SOUNDTRACK_HINT, self.drawn_texts(menu))

    def test_nothing_is_asked_while_music_is_prepared(self):
        menu = self.open_on(GameMenu(page='sound', dos_choosable=(DOS_SB_MUSIC, DOS_MT32_MUSIC),
                                     dos_progress=0.5), 1)
        self.assertIn('Preparing...', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'changed')
        menu = self.open_on(GameMenu(page='sound'), 1)
        self.assertIn('Needs the OPL emulator', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'changed')

    @unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'The game files are not imported')
    def test_the_soundtrack_playing_offers_its_update(self):
        sources = ('mac', DOS_SB_MUSIC, DOS_MT32_MUSIC)
        updates = {DOS_SB_MUSIC: 'dos_update', DOS_MT32_MUSIC: 'dos_game'}
        menu = self.open_on(GameMenu(page='sound', music_sources=sources, music_source=DOS_SB_MUSIC,
                                     dos_updates=updates), 0)
        self.assertIn('Update', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'dos_update')
        self.assertFalse(menu.dropdown)
        # Another prepared soundtrack is only chosen: it says nothing.
        menu = self.open_on(GameMenu(page='sound', music_sources=sources, music_source=DOS_SB_MUSIC,
                                     dos_updates=updates), 1)
        self.assertFalse({'Update', 'Update...'} & set(self.drawn_texts(menu)))
        self.assertEqual(menu.key('Return'), 'music_source')
        self.assertEqual(menu.music_source, DOS_MT32_MUSIC)
        # One that needs the DOS game again.
        menu = self.open_on(GameMenu(page='sound', music_sources=sources, music_source=DOS_MT32_MUSIC,
                                     dos_updates=updates), 0)
        self.assertIn('Update...', self.drawn_texts(menu))
        self.assertEqual((menu.key('Return'), menu.dos_request), ('dos_game', DOS_MT32_MUSIC))
        # Nothing is offered while music is prepared.
        menu = self.open_on(GameMenu(page='sound', music_sources=sources, music_source=DOS_SB_MUSIC,
                                     dos_updates=updates, dos_progress=0.5), 0)
        self.assertNotIn('Update', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'changed')

    @unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'The game files are not imported')
    def test_the_new_texts_fit_in_the_game_s_font(self):
        from pop2.game_session import GameResources
        from pop2.game_ui import MacintoshFont
        from types import SimpleNamespace

        game_font = MacintoshFont(GameResources.load().prince['NFNT'][23331]['data'], plain_percent=True)

        def refuse_squeezing(value, color=None):
            glyphs = game_font.text(value, color)
            glyphs.resize = lambda *_args, **_kwargs: self.fail(f'{value!r} squeezed')
            return glyphs

        font = SimpleNamespace(text=refuse_squeezing, glyphs=game_font.glyphs)
        statuses = ('Preparing DOS music...', 'Preparing MT-32 music...', 'No DOS music in that file',
                    'No MT-32 ROMs there', 'Roland MT-32 music ready', 'Sound Blaster music ready',
                    'DOS music ready', 'DOS music not prepared', 'MT-32 music not prepared',
                    'Sound Blaster not prepared', 'No Sound Blaster driver', 'No MT-32 driver',
                    'No MT-32 ROMs found', 'Updating DOS music...', 'DOS music updated',
                    'DOS music not updated', 'PC Speaker music ready', 'PC Speaker not prepared',
                    'No PC speaker sounds', 'No DOS music in that folder', GameMenu.SOUNDTRACK_HINT)
        for status in statuses:
            menu = GameMenu(page='sound', soundtrack_status=('error', status))
            menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
            # Clear of the Playback heading.
            heading = game_font.text('Playback').width
            self.assertLess(82 + heading + 12, menu.VALUE_RIGHT - game_font.text(status).width, status)
        for options in (dict(dos_choosable=(DOS_SB_MUSIC, DOS_MT32_MUSIC, 'dos-speaker')), dict(mt32_preparable=True),
                        dict(dos_progress=0.5), dict()):
            for index in (1, 2, 3):
                self.open_on(GameMenu(page='sound', **options), index).draw(Image.new('RGBA', (512, 384), 'black'),
                                                                            font)
        for action in ('dos_update', 'mt32_roms'):     # 'Update' and 'Update...'
            self.open_on(GameMenu(page='sound', music_sources=('mac', DOS_SB_MUSIC, DOS_MT32_MUSIC),
                                  music_source=DOS_MT32_MUSIC, dos_updates={DOS_MT32_MUSIC: action}),
                         0).draw(Image.new('RGBA', (512, 384), 'black'), font)
        menu = self.open_on(GameMenu(page='sound', dos_choosable=(DOS_SB_MUSIC,)), 1)
        menu.key('Return')
        menu.open_dos_picker()
        menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
        left, _, right, bottom = menu.option_rect(2)
        self.assertLessEqual(bottom, menu.SOUND_PANEL[3])
        for label, hint in [('Choose DOS game', 'Sound Blaster'), ('Choose folder...', 'Installed game'),
                            ('Choose file...', 'ZIP, ISO or game file')]:
            self.assertLess(game_font.text(label).width + game_font.text(hint).width + 32, right - left)


class WindowTests(unittest.TestCase):
    """The window's part: the dialogs, the worker and the soundtrack it made."""

    def window(self, page='sound', offers=(True, (DOS_SB_MUSIC, DOS_MT32_MUSIC))):
        from pop2.window_controls import WindowControls

        window = object.__new__(WindowControls)
        window.root = Mock()
        window.root.after.return_value = 'after-id'
        window.audio = Mock(directory=Path('audio'))
        window.audio.set_music_source.return_value = True
        window.audio.read_dos_music.return_value = True
        window.game_menu = Mock(page=page) if page else None
        window.redraw_menu = Mock()
        window.show_hud_notice = Mock()
        window.pause_resume_keys, window.window_keys_down = set(), set()
        window.dos_preparation = window.dos_follow_id = None
        window.dos_music_offers, window.soundtrack_status = offers, ()
        return window

    @contextlib.contextmanager
    def dialogs(self, game='', rom_folder='', roms=None, known_roms=None, opens=True):
        """The file dialog gives `game`, the folder dialog `rom_folder`; `roms`
        is what that folder holds, `known_roms` what the usual folders hold."""
        def find(*folders):
            return known_roms if folders != (Path(rom_folder),) else roms

        with patch('tkinter.filedialog.askopenfilename', return_value=game) as game_dialog, \
                patch('tkinter.filedialog.askdirectory', return_value=rom_folder) as rom_dialog, \
                patch('pop2.mt32.find_roms', side_effect=find), \
                patch('pop2.mt32.rom_folders', return_value=[Path('usual')]), \
                patch('pop2.dos_audio.open_dos_game', side_effect=None if opens else dos_audio.DosFilesMissing('no')), \
                patch('pop2.dos_music_preparation.DosMusicPreparation') as preparation, \
                patch('pop2.window_controls.load_preferences', return_value=Preferences()), \
                patch('pop2.window_controls.remember') as remembered:
            for made in (preparation.from_dos_game.return_value, preparation.mt32_from_kept_files.return_value,
                         preparation.update.return_value):
                made.start.return_value = made
                made.finished, made.fraction = False, 0.0
            yield SimpleDialogs(game_dialog, rom_dialog, preparation, remembered)

    # "Choose DOS game..."

    def test_enter_selects_a_dos_folder_and_passes_it_to_the_worker(self):
        window = self.window()
        window.game_menu = menu = GameMenu(page='sound', dos_choosable=(DOS_SB_MUSIC,))
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'music_source')
        menu.key('Return')
        menu.key('Down')
        window.apply_game_action(menu.key('Return'))
        window.window_keys_down.add('Return')
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root, 'DOS games', 'Prince 2')
            folder.mkdir(parents=True)
            (folder / 'midisnd.dat').write_bytes(b'songs')
            with patch('tkinter.filedialog.askdirectory', return_value=root) as picker, \
                    patch('tkinter.filedialog.askopenfilename') as file_picker, \
                    patch('pop2.window_controls.load_preferences', return_value=Preferences()), \
                    patch.object(window, 'start_dos_preparation') as start:
                window.apply_game_action(menu.key('Return'))
            file_picker.assert_not_called()
            self.assertTrue(picker.call_args.kwargs['mustexist'])
            self.assertIs(picker.call_args.kwargs['parent'], window.root)
            preparation, wanted, *_ = start.call_args.args
            self.assertIn(root, preparation.command)
            self.assertEqual(wanted, DOS_SB_MUSIC)
        self.assertIn('Return', window.pause_resume_keys)
        self.assertFalse(menu.dropdown)

    def test_dos_picker_mouse_keeps_the_file_option_and_the_requested_version(self):
        window = self.window()
        window.game_menu = menu = GameMenu(page='sound', dos_choosable=(DOS_MT32_MUSIC,))
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'music_source')
        menu.key('Return')
        x, y, *_ = menu.option_rect(2)
        window.apply_game_action(menu.click(x + 5, y + 5))
        x, y, *_ = menu.option_rect(1)
        with self.dialogs(game='game.iso', known_roms=object()) as seen:
            window.apply_game_action(menu.click(x + 5, y + 5))
        seen.rom_dialog.assert_not_called()
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'game.iso', None)
        self.assertEqual(window.dos_wanted, DOS_MT32_MUSIC)

    def test_cancelling_or_choosing_an_empty_folder_keeps_the_soundtrack(self):
        for folder in ('', 'empty'):
            window = self.window()
            with self.dialogs(rom_folder=folder, opens=False) as seen:
                window.choose_dos_game(DOS_SB_MUSIC, folder=True)
            seen.game_dialog.assert_not_called()
            seen.preparation.from_dos_game.assert_not_called()
            window.audio.set_music_source.assert_not_called()
            self.assertEqual(window.soundtrack_status, ('error', 'No DOS music in that folder') if folder else ())

    def test_dos_folder_and_mt32_rom_folder_are_separate_choices(self):
        window = self.window()
        with self.dialogs(rom_folder='roms', roms=object()) as seen:
            seen.rom_dialog.side_effect = ['dos', 'roms']
            window.choose_dos_game(DOS_MT32_MUSIC, folder=True)
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'dos', Path('roms'))
        seen.remembered.assert_called_once_with(mt32_roms=str(Path('roms')))

    def test_the_dos_game_dialog_cancelled(self):
        window = self.window()
        with self.dialogs() as seen:
            window.choose_dos_game(DOS_SB_MUSIC)
        self.assertEqual(seen.game_dialog.call_args.kwargs['parent'], window.root)
        seen.preparation.from_dos_game.assert_not_called()
        self.assertEqual(window.soundtrack_status, ())

    def test_a_file_that_is_not_the_dos_game(self):
        window = self.window()
        with self.dialogs(game='C:/Videos/pop2.hfs', opens=False) as seen:
            window.choose_dos_game(DOS_SB_MUSIC)
        seen.preparation.from_dos_game.assert_not_called()
        self.assertEqual(window.soundtrack_status, ('error', 'No DOS music in that file'))
        window.redraw_menu.assert_called()

    def test_the_sound_blaster_from_a_zip(self):
        window = self.window()
        with self.dialogs(game='C:/Videos/PoP2.zip') as seen:
            window.choose_dos_game(DOS_SB_MUSIC)
        seen.rom_dialog.assert_not_called()
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'C:/Videos/PoP2.zip', None)
        self.assertEqual(window.soundtrack_status, ('busy', 'Preparing DOS music...'))
        window.root.after.assert_called_once_with(250, window.follow_dos_preparation)
        # Not twice at once.
        with self.dialogs(game='C:/Videos/other.zip') as again:
            window.choose_dos_game(DOS_SB_MUSIC)
        again.game_dialog.assert_not_called()

    def test_the_mt32_asks_for_its_roms_when_they_are_not_found(self):
        window = self.window()
        with self.dialogs(game='C:/Videos/PoP2.zip', rom_folder='C:/roms', roms=object()) as seen:
            window.choose_dos_game(DOS_MT32_MUSIC)
        seen.remembered.assert_called_once_with(mt32_roms=str(Path('C:/roms')))
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'C:/Videos/PoP2.zip', Path('C:/roms'))
        # Found where they are looked for: no second dialog.
        window = self.window()
        with self.dialogs(game='C:/Videos/PoP2.zip', known_roms=object()) as seen:
            window.choose_dos_game(DOS_MT32_MUSIC)
        seen.rom_dialog.assert_not_called()
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'C:/Videos/PoP2.zip', None)

    def test_a_rom_folder_without_roms_still_brings_the_sound_blaster(self):
        window = self.window()
        with self.dialogs(game='C:/Videos/PoP2.zip', rom_folder='C:/empty', roms=None) as seen:
            window.choose_dos_game(DOS_MT32_MUSIC)
        seen.remembered.assert_not_called()
        seen.preparation.from_dos_game.assert_called_once_with(Path('audio'), 'C:/Videos/PoP2.zip', None)
        window.dos_preparation = Mock(finished=True, error=None, prepared=(DOS_SB_MUSIC,),
                                      skipped={DOS_MT32_MUSIC: 'no MT-32 ROMs were found'})
        with patch('pop2.window_controls.remember') as remembered:
            window.follow_dos_preparation()
        window.audio.set_music_source.assert_not_called()
        remembered.assert_not_called()
        window.audio.read_dos_music.assert_called_once_with(DOS_SB_MUSIC)
        self.assertEqual(window.soundtrack_status, ('error', 'No MT-32 ROMs there'))
        self.assertIsNone(window.dos_music_offers)   # the kept files now offer "Find ROMs..."

    def finish(self, window, wanted, prepared, skipped=None, error=None, failure='DOS music not prepared'):
        window.dos_preparation = Mock(finished=True, error=error, prepared=prepared, skipped=skipped or {})
        window.dos_wanted, window.dos_failure, window.dos_rom_note = wanted, failure, None
        with patch('pop2.window_controls.remember') as remembered, contextlib.redirect_stderr(io.StringIO()):
            window.follow_dos_preparation()
        return remembered

    def test_both_versions_made(self):
        window = self.window(page=None)
        remembered = self.finish(window, DOS_MT32_MUSIC, (DOS_SB_MUSIC, DOS_MT32_MUSIC))
        window.audio.set_music_source.assert_called_once_with(DOS_MT32_MUSIC)
        remembered.assert_called_once_with(music_source=DOS_MT32_MUSIC)
        self.assertEqual(window.soundtrack_status, ('ready', 'DOS music ready'))
        window.show_hud_notice.assert_called_once_with('Music: Roland MT-32')
        self.assertIsNone(window.dos_preparation)

    def test_one_version_made(self):
        window = self.window()
        self.finish(window, DOS_SB_MUSIC, (DOS_SB_MUSIC,), {DOS_MT32_MUSIC: 'no MT-32 ROMs were found'})
        window.audio.set_music_source.assert_called_once_with(DOS_SB_MUSIC)
        self.assertEqual(window.soundtrack_status, ('ready', 'Sound Blaster music ready'))
        window.show_hud_notice.assert_not_called()   # the Sound page says it
        window.redraw_menu.assert_called_once()
        # The game lacked the driver of the version asked for.
        window = self.window()
        self.finish(window, DOS_SB_MUSIC, (DOS_MT32_MUSIC,), {DOS_SB_MUSIC: 'The DOS files lack the driver'})
        window.audio.set_music_source.assert_not_called()
        self.assertEqual(window.soundtrack_status, ('error', 'No Sound Blaster driver'))
        # Its songs failed: not a missing driver.
        for wanted, said in ((DOS_MT32_MUSIC, 'MT-32 music not prepared'),
                             (DOS_SB_MUSIC, 'Sound Blaster not prepared')):
            window = self.window()
            made = ({DOS_SB_MUSIC, DOS_MT32_MUSIC} - {wanted}).pop()
            self.finish(window, wanted, (made,), {wanted: 'the module stopped answering'})
            window.audio.set_music_source.assert_not_called()
            self.assertEqual(window.soundtrack_status, ('error', said))

    def test_nothing_made(self):
        window = self.window()
        remembered = self.finish(window, DOS_SB_MUSIC, (), error='it broke')
        window.audio.set_music_source.assert_not_called()
        remembered.assert_not_called()
        self.assertEqual(window.soundtrack_status, ('error', 'DOS music not prepared'))

    # "Find ROMs..."

    def test_roms_added_after_import_need_no_folder_dialog(self):
        window = self.window()
        with self.dialogs(known_roms=object()) as seen:
            window.choose_mt32_roms()
        seen.rom_dialog.assert_not_called()
        seen.remembered.assert_not_called()
        seen.preparation.mt32_from_kept_files.assert_called_once_with(Path('audio'), None)
        self.assertEqual(window.soundtrack_status, ('busy', 'Preparing MT-32 music...'))
        self.finish(window, DOS_MT32_MUSIC, (DOS_MT32_MUSIC,))
        window.audio.set_music_source.assert_called_once_with(DOS_MT32_MUSIC)

    def test_a_rom_folder_without_roms(self):
        window = self.window()
        with self.dialogs(rom_folder='C:/somewhere', roms=None) as seen:
            window.choose_mt32_roms()
        self.assertEqual(window.soundtrack_status, ('error', 'No MT-32 ROMs there'))
        seen.preparation.mt32_from_kept_files.assert_not_called()
        seen.remembered.assert_not_called()

    def test_the_rom_dialog_cancelled(self):
        window = self.window()
        with self.dialogs() as seen:
            window.choose_mt32_roms()
        self.assertEqual(window.soundtrack_status, ())
        seen.preparation.mt32_from_kept_files.assert_not_called()

    def test_the_roms_start_the_mt32_preparation(self):
        window = self.window()
        with self.dialogs(rom_folder='C:/roms', roms=object()) as seen:
            window.choose_mt32_roms()
        self.assertEqual(seen.rom_dialog.call_args.kwargs['parent'], window.root)
        seen.remembered.assert_called_once_with(mt32_roms=str(Path('C:/roms')))
        seen.preparation.mt32_from_kept_files.assert_called_once_with(Path('audio'), Path('C:/roms'))
        self.assertEqual(window.soundtrack_status, ('busy', 'Preparing MT-32 music...'))
        self.finish(window, DOS_MT32_MUSIC, (DOS_MT32_MUSIC,))
        window.audio.set_music_source.assert_called_once_with(DOS_MT32_MUSIC)
        self.assertEqual(window.soundtrack_status, ('ready', 'Roland MT-32 music ready'))
        window = self.window()
        self.finish(window, DOS_MT32_MUSIC, (), error='it broke', failure='MT-32 music not prepared')
        self.assertEqual(window.soundtrack_status, ('error', 'MT-32 music not prepared'))

    def test_without_the_kept_files_there_is_no_rom_folder_to_choose(self):
        window = self.window(offers=(False, (DOS_SB_MUSIC, DOS_MT32_MUSIC)))
        with self.dialogs(rom_folder='C:/roms', roms=object()) as seen:
            window.choose_mt32_roms()
        seen.rom_dialog.assert_not_called()

    # The music an older port prepared.

    def test_the_game_s_start_prepares_it_again(self):
        window = self.window(page=None)
        with self.dialogs() as seen, \
                patch('pop2.dos_music_preparation.updatable_versions', return_value=(DOS_SB_MUSIC,)) as updatable:
            window.update_dos_music()
        updatable.assert_called_once_with(Path('audio'))
        seen.preparation.update.assert_called_once_with(Path('audio'))
        self.assertEqual(window.soundtrack_status, ('busy', 'Updating DOS music...'))
        self.assertIsNone(window.dos_wanted)
        window.dos_music_update_offers = {DOS_SB_MUSIC: 'dos_update'}
        self.finish(window, None, (DOS_SB_MUSIC,), failure='DOS music not updated')
        # Read again (pop2.audio puts its songs in place of the old); nothing chosen.
        window.audio.read_dos_music.assert_called_once_with(DOS_SB_MUSIC)
        window.audio.set_music_source.assert_not_called()
        self.assertEqual(window.soundtrack_status, ('ready', 'DOS music updated'))
        self.assertIsNone(window.dos_music_update_offers)
        window.show_hud_notice.assert_not_called()
        self.finish(window, None, (), error='it broke', failure='DOS music not updated')
        self.assertEqual(window.soundtrack_status, ('error', 'DOS music not updated'))

    def test_nothing_to_prepare_again(self):
        for updatable, busy in (((), None), ((DOS_SB_MUSIC,), Mock())):
            window = self.window()
            window.dos_preparation = busy
            with self.dialogs() as seen, patch('pop2.dos_music_preparation.updatable_versions', return_value=updatable):
                window.update_dos_music()
            seen.preparation.update.assert_not_called()
            self.assertEqual(window.soundtrack_status, ())

    def test_what_the_sound_page_offers_for_it(self):
        window = self.window(offers=(True, (DOS_SB_MUSIC, DOS_MT32_MUSIC)))
        with patch('pop2.dos_music_preparation.outdated_versions', return_value=(DOS_SB_MUSIC, DOS_MT32_MUSIC)), \
                patch('pop2.dos_music_preparation.updatable_versions', return_value=(DOS_SB_MUSIC,)):
            self.assertEqual(window.dos_music_updates(), {DOS_SB_MUSIC: 'dos_update', DOS_MT32_MUSIC: 'mt32_roms'})
        # Prepared before the import kept the DOS files: the DOS game again.
        window = self.window(offers=(False, (DOS_SB_MUSIC, DOS_MT32_MUSIC)))
        with patch('pop2.dos_music_preparation.outdated_versions', return_value=(DOS_SB_MUSIC, DOS_MT32_MUSIC)), \
                patch('pop2.dos_music_preparation.updatable_versions', return_value=()):
            self.assertEqual(window.dos_music_updates(), {DOS_SB_MUSIC: 'dos_game', DOS_MT32_MUSIC: 'dos_game'})
        # Up to date: nothing else is asked of the disk.
        window = self.window(offers=None)
        with patch('pop2.dos_music_preparation.outdated_versions', return_value=()), \
                patch('pop2.dos_music_preparation.mt32_preparable') as asked:
            self.assertEqual(window.dos_music_updates(), {})
        asked.assert_not_called()

    def test_the_sound_page_s_update(self):
        window = self.window()
        window.update_dos_music = Mock()
        window.apply_game_action('dos_update')
        window.update_dos_music.assert_called_once_with()

    def test_closing_the_game_stops_the_worker(self):
        window = self.window()
        preparation = window.dos_preparation = Mock()
        window.dos_follow_id = 'after-id'
        window.cancel_dos_preparation(Mock(widget=window.root))
        preparation.cancel.assert_called_once()
        window.root.after_cancel.assert_called_once_with('after-id')
        self.assertIsNone(window.dos_preparation)

    def test_the_menu_is_told_what_can_be_prepared(self):
        window = self.window()
        window.game_menu = GameMenu(page='sound')
        window.audio.music_source = 'mac'
        window.audio.music_source_available.side_effect = lambda source: source == 'mac'
        window.audio.volume_levels = None
        window.sound_enabled = window.music_enabled = window.fullscreen = True
        window.dos_preparation = Mock(fraction=0.25)
        window.soundtrack_status = ('busy', 'Preparing DOS music...')
        window.dos_music_update_offers = {DOS_SB_MUSIC: 'dos_update'}
        window.refresh_game_menu()
        menu = window.game_menu
        self.assertEqual((menu.mt32_preparable, menu.dos_choosable, menu.dos_progress, menu.soundtrack_status),
                         (True, (DOS_SB_MUSIC, DOS_MT32_MUSIC), 0.25, ('busy', 'Preparing DOS music...')))
        self.assertEqual(menu.dos_updates, {})       # the Macintosh music plays
        # Only the version still missing is offered.
        window.audio.music_source_available.side_effect = lambda source: source != DOS_SB_MUSIC
        window.refresh_game_menu()
        self.assertEqual((menu.mt32_preparable, menu.dos_choosable), (False, (DOS_SB_MUSIC,)))
        # Both prepared: the disk is not asked.
        window.audio.music_source_available.side_effect = lambda source: True
        window.dos_music_offers = None
        with patch('pop2.dos_music_preparation.mt32_preparable') as asked:
            window.refresh_game_menu()
        asked.assert_not_called()
        self.assertEqual((menu.mt32_preparable, menu.dos_choosable), (False, ()))
        # A DOS version plays: its update.
        window.audio.music_source = DOS_SB_MUSIC
        window.refresh_game_menu()
        self.assertEqual(menu.dos_updates, {DOS_SB_MUSIC: 'dos_update'})


class SimpleDialogs:
    def __init__(self, game_dialog, rom_dialog, preparation, remembered):
        self.game_dialog, self.rom_dialog = game_dialog, rom_dialog
        self.preparation, self.remembered = preparation, remembered


DOS_GAME = os.environ.get('POP2_DOS_GAME')


@unittest.skipUnless(DOS_GAME and os.environ.get('POP2_MT32_ROMS') and opl.available() and mt32.available(),
                     'Set POP2_DOS_GAME and POP2_MT32_ROMS (a folder with MT-32 ROMs)')
@unittest.skipUnless((ASSET_DIR / 'audio' / 'cue-40.mid').is_file(), 'The game files are not imported')
class RealFilesTests(unittest.TestCase):
    def test_every_version_from_the_real_game_zipped(self):
        game = dos_audio.open_dos_game(DOS_GAME)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            files = {name: game.read(name) for name in game.files}
            path = write_zip(root / 'PoP2.zip', files, 'PoP2/')
            audio = root / 'audio'
            audio.mkdir()
            (audio / 'cue-40.mid').write_bytes((ASSET_DIR / 'audio' / 'cue-40.mid').read_bytes())
            manifest = {'schema': 1, 'cues': {'40': {'kind': 'midi', 'file': 'cue-40.wav'}}}
            (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(path), '--audio', str(audio), '--all',
                                       '--roms', os.environ['POP2_MT32_ROMS'], '--progress-json']), 0)
            events = [json.loads(line) for line in output.getvalue().splitlines()]
            self.assertEqual(events[-1]['prepared'], [DOS_SB_MUSIC, DOS_MT32_MUSIC, 'dos-speaker'])
            for version in (DOS_SB_MUSIC, DOS_MT32_MUSIC):
                prepared = json.loads((audio / version / 'manifest.json').read_text(encoding='ascii'))
                self.assertEqual(prepared['cues']['40']['duration'], 5049 / 240)
            # Silent on the speaker, for as long as the DOS song.
            speaker = json.loads((audio / 'dos-speaker' / 'manifest.json').read_text(encoding='ascii'))
            self.assertEqual(speaker['cues']['40']['silent'], True)
            self.assertAlmostEqual(speaker['cues']['40']['duration'], 5049 / 240, places=6)
            self.assertTrue(mt32_preparable(audio))


if __name__ == '__main__':
    unittest.main()
