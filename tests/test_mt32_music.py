"""The DOS Roland MT-32 music without original game files or ROMs (synthetic
data), and with them when POP2_DOS_GAME names the DOS game and
POP2_MT32_ROMS a folder with MT-32 ROMs."""

import contextlib
import io
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageColor

from pop2 import dos_audio, mt32
from pop2.audio import DOS_MT32_MUSIC, DOS_SB_MUSIC, MUSIC_SOURCES, AudioEngine
from pop2.game_menu import GameMenu
from pop2.mt32_preparation import Mt32Preparation, kept_dos_files
from pop2.paths import ASSET_DIR
from tests.test_dos_audio import song
from tools.extract_dos_audio import keep_dos_files


def stub_mpu_driver(read_reply=True):
    """A driver with the Broderbund header. Function 1 resets the MPU-401
    (FF to the command port), waits for its reply and reads it; any other
    call writes AL and AH to the data port:

        cmp al,1 / je init / mov dx,330h / out dx,al / mov al,ah / out dx,al / retf
        init: mov dx,331h / mov al,0FFh / out dx,al
        wait: in al,dx / test al,80h / jnz wait / dec dx / in al,dx / retf
    """
    driver = bytearray(0x200)
    driver[:14] = b'Roland MPU-401'
    struct.pack_into('<I', driver, 0x90, dos_audio.DRIVER_MAGIC)
    code = bytes.fromhex('3c017408ba3003ee88e0eecb' 'ba3103b0ffee' 'eca88075fb4aeccb')
    if not read_reply:
        code = code[:-3] + b'\x90\x90\xcb'   # leave the reply unread
    driver[0x100:0x100 + len(code)] = code
    return bytes(driver)


def setup(*events):
    """PRESET40.DEF of the given (delta, bytes) events."""
    return b'\x02' + song(events)


class MpuDriverTests(unittest.TestCase):
    def test_the_driver_starts_and_sets_the_volume(self):
        mpu = dos_audio.MpuDriver(stub_mpu_driver())
        # Function 5 with the game's full volume, as the stub writes it.
        self.assertEqual(mpu.take(), bytes([dos_audio.VOLUME, dos_audio.FULL_VOLUME]))
        mpu.send(('channel', 0x90, 1, 60, 100))
        self.assertEqual(mpu.take(), bytes([0x90, 1]))

    def test_a_reply_left_unread_is_refused(self):
        with self.assertRaises(RuntimeError):
            dos_audio.MpuDriver(stub_mpu_driver(read_reply=False))


class EventTests(unittest.TestCase):
    def test_bytes_wait_for_the_cable(self):
        # 3125 bytes take a second at 31250 baud; a later byte waits for them.
        self.assertAlmostEqual(dos_audio.arrival_seconds([(0, bytes(3125)), (120, bytes(1))]), 1.00032)
        self.assertAlmostEqual(dos_audio.arrival_seconds([(0, bytes(3125)), (480, bytes(1))]), 2.00032)

    def test_the_song_follows_the_setup(self):
        # The setup ends a second in (960 ticks, two beats at 120 a minute).
        events, start, performance = dos_audio.mt32_events(
            song([(0, b'\x90\x3c\x40')]), stub_mpu_driver(),
            dos_audio.setup_song(setup((0, b'\x90\x3c\x40'), (960, b'\x80\x3c\x40'))))
        self.assertEqual(start % 3, 0)
        self.assertGreaterEqual(start, round((1.0 + dos_audio.SETUP_GAP_SECONDS) * dos_audio.TIMER_RATE))
        self.assertLess(start, round((1.05 + dos_audio.SETUP_GAP_SECONDS) * dos_audio.TIMER_RATE))
        self.assertEqual(events[0], (0, bytes([dos_audio.VOLUME, dos_audio.FULL_VOLUME])))
        times = [interrupt for interrupt, _data in events]
        self.assertEqual(times, sorted(times))
        # The song's note (the stub writes AL and AH) at the song's start.
        self.assertIn((start, bytes([0x90, 0])), events)
        # The reset that ends it, on the interrupt that reaches its end.
        self.assertEqual(events[-1][0], start + performance.end)

    def test_the_setup_song_is_checked(self):
        with self.assertRaises(ValueError):
            dos_audio.setup_song(b'\x01' + song([]))
        self.assertEqual(dos_audio.setup_song(setup()), song([]))

    def test_installed_copies_of_the_mt32_files(self):
        driver = stub_mpu_driver()
        mt32_setup = b'\x02' + song([(0, b'\xff\x03\x09MT-32.mff')])
        game = dos_audio.DosGame({'MIDI.DRV': lambda: driver, 'PRESETS.DEF': lambda: mt32_setup}, 'test')
        self.assertEqual(dos_audio.mt32_files(game), (driver, mt32_setup))
        general_midi = b'\x02' + song([(0, b'\xff\x03\x0cPrinceGM.mff')])
        game.files['PRESETS.DEF'] = lambda: general_midi
        with self.assertRaises(dos_audio.DosFilesMissing):
            dos_audio.mt32_files(game)


def rom(name, part=0, control=True):
    return mt32.Rom(name, control, part, name.encode())


class RomChoiceTests(unittest.TestCase):
    def test_whole_images_and_halves_pair_by_name(self):
        roms = [rom('ctrl_mt32_1_07_b', 4), rom('ctrl_mt32_1_07_a', 3),
                rom('pcm_mt32_h', 2, False), rom('pcm_mt32_l', 1, False)]
        chosen = mt32.choose(roms)
        self.assertEqual([item.name for item in chosen.control], ['ctrl_mt32_1_07_a', 'ctrl_mt32_1_07_b'])
        self.assertEqual([item.name for item in chosen.pcm], ['pcm_mt32_l', 'pcm_mt32_h'])
        self.assertEqual(chosen.model, 'ctrl_mt32_1_07')
        self.assertIsNone(mt32.choose(roms[:3]))

    def test_a_later_mt32_comes_first_and_a_cm32l_needs_its_own_pcm(self):
        roms = [rom('ctrl_cm32l_1_02'), rom('pcm_cm32l', control=False),
                rom('ctrl_mt32_2_04'), rom('pcm_mt32', control=False), rom('ctrl_mt32_1_07')]
        chosen = mt32.choose(roms)
        self.assertEqual((chosen.model, chosen.pcm[0].name), ('ctrl_mt32_2_04', 'pcm_mt32'))
        self.assertFalse(chosen.cm32l)
        # Before the 1.0x units, whose SysEx needs more time.
        chosen = mt32.choose([roms[0], roms[1], roms[3], roms[4]])
        self.assertEqual((chosen.model, chosen.pcm[0].name), ('ctrl_cm32l_1_02', 'pcm_cm32l'))
        self.assertTrue(chosen.cm32l)
        # A CM-32L control ROM does not play with the MT-32's PCM ROM.
        self.assertIsNone(mt32.choose([roms[0], roms[3]]))

    def test_rom_folders_include_the_one_chosen_on_the_sound_page(self):
        from pop2.preferences import Preferences

        with patch('pop2.preferences.load_preferences', return_value=Preferences(mt32_roms='mine')), \
                patch.dict(os.environ, {'POP2_MT32_ROMS': 'somewhere'}):
            self.assertEqual(mt32.rom_folders()[:2], [Path('somewhere'), Path('mine')])

    def test_rom_folders_start_with_the_environment(self):
        with patch.dict(os.environ, {'POP2_MT32_ROMS': 'somewhere'}):
            self.assertEqual(mt32.rom_folders()[0], Path('somewhere'))
        self.assertTrue(all(folder.name == 'mt32-roms' for folder in mt32.rom_folders()
                            if 'POP2_MT32_ROMS' not in os.environ))


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        manifest = {'schema': 1, 'cues': {'40': {'kind': 'midi', 'file': 'cue-40.wav'}}}
        (root / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
        (root / 'cue-40.wav').write_bytes(b'')
        for source in (DOS_SB_MUSIC, DOS_MT32_MUSIC):
            (root / source).mkdir()
            (root / source / 'song-10246.wav').write_bytes(b'')
            dos = {'schema': 1, 'cues': {'40': {'file': 'song-10246.wav', 'duration': 21.0, 'markers': {}}}}
            (root / source / 'manifest.json').write_text(json.dumps(dos), encoding='ascii')

    def tearDown(self):
        self.directory.cleanup()

    def engine(self, source='mac'):
        playback = Mock()
        return AudioEngine(self.directory.name, playback=playback, music_source=source), playback

    def test_three_soundtracks(self):
        self.assertEqual(MUSIC_SOURCES, ('mac', 'dos-sb', 'dos-mt32'))
        audio, _playback = self.engine(DOS_MT32_MUSIC)
        self.assertEqual(audio.music_source, DOS_MT32_MUSIC)
        self.assertEqual(audio.cues[40]['file'], f'{DOS_MT32_MUSIC}/song-10246.wav')
        self.assertEqual(audio.song_metadata(40)['duration'], 21.0)
        self.assertTrue(audio.set_music_source(DOS_SB_MUSIC))
        self.assertEqual(audio.cues[40]['file'], f'{DOS_SB_MUSIC}/song-10246.wav')
        self.assertTrue(audio.set_music_source('mac'))
        self.assertEqual(audio.cues[40]['file'], 'cue-40.wav')

    def test_without_the_mt32_music(self):
        (Path(self.directory.name) / DOS_MT32_MUSIC / 'manifest.json').unlink()
        audio, _playback = self.engine(DOS_MT32_MUSIC)
        self.assertEqual(audio.music_source, 'mac')
        self.assertFalse(audio.music_source_available(DOS_MT32_MUSIC))
        self.assertTrue(audio.music_source_available(DOS_SB_MUSIC))


class RingingPlayback:
    """The music bus of a playback: the song on it, and the one ringing out."""

    def __init__(self):
        self.music = self.tail = None

    def play(self, bus, cue, **_options):
        if bus == 'music':
            self.music = cue

    def busy(self, bus):
        return bus == 'music' and self.music is not None

    def ring_out_music(self):
        self.tail, self.music = self.music, None

    def stop(self, bus):
        if bus == 'music':
            self.music = self.tail = None

    def playing_effects(self):
        return ()

    def __getattr__(self, name):
        return lambda *args, **kwargs: None


class SongEndTests(unittest.TestCase):
    """A DOS song ends where the game counts it ended; what its file has after
    that (an MT-32's release and reverb) dies away under what comes next."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        cues = {str(cue): {'kind': 'midi', 'file': f'cue-{cue}.wav'} for cue in (40, 41)}
        (root / 'manifest.json').write_text(json.dumps({'schema': 1, 'cues': cues}), encoding='ascii')
        (root / DOS_MT32_MUSIC).mkdir()
        dos = {'schema': 1, 'cues': {str(cue): {'file': f'song-{cue}.wav', 'duration': 21.0, 'markers': {}}
                                     for cue in (40, 41)}}
        (root / DOS_MT32_MUSIC / 'manifest.json').write_text(json.dumps(dos), encoding='ascii')
        for cue in (40, 41):
            (root / f'cue-{cue}.wav').write_bytes(b'')
            (root / DOS_MT32_MUSIC / f'song-{cue}.wav').write_bytes(b'')

    def tearDown(self):
        self.directory.cleanup()

    def playing(self, source=DOS_MT32_MUSIC, played=21.0):
        """An engine playing song 40 for `played` seconds."""
        playback = RingingPlayback()
        audio = AudioEngine(self.directory.name, playback=playback, music_source=source)
        audio.add_song(40, ambient=True)
        audio.flush()
        audio.music_clock = [None, played]
        return audio, playback

    def test_a_song_is_over_at_its_length_while_it_still_sounds(self):
        audio, playback = self.playing(played=20.9)
        self.assertTrue(audio.song_playing(40))
        self.assertTrue(audio.music_busy)
        audio.music_clock = [None, 21.0]
        self.assertTrue(playback.busy('music'))      # the reverb
        self.assertFalse(audio.song_playing(40))
        self.assertFalse(audio.music_busy)

    def test_the_next_song_starts_over_the_last_ones_reverb(self):
        audio, playback = self.playing()
        audio.add_song(41, ambient=True)
        audio.flush()
        self.assertEqual((playback.music, playback.tail), (41, 40))
        # The level's ambient music picks the next song at once, not when
        # the file ends (the pause the user heard on the rooftops).
        audio, playback = self.playing()
        audio.manifest['ambient'] = [{'starts': [40], 'counts': [1], 'combat_group': -1}]
        audio.level_music = {'bank': 0, 'groups': (0,) * 960}
        audio.ambient(0, 0, 0)
        audio.flush()
        self.assertEqual((playback.music, playback.tail), (41, 40))

    def test_a_song_stopped_past_its_end_dies_away(self):
        audio, playback = self.playing()
        audio.reset()
        self.assertEqual((playback.music, playback.tail), (None, 40))
        audio, playback = self.playing(played=10.0)
        audio.reset()                                # in the middle: stopped
        self.assertEqual((playback.music, playback.tail), (None, None))

    def test_macintosh_songs_play_to_the_end_of_their_files(self):
        audio, playback = self.playing(source='mac', played=1000.0)
        self.assertTrue(audio.song_playing(40))
        audio.add_song(41)
        audio.flush()
        self.assertEqual((playback.music, playback.tail), (41, None))

    def test_the_mixer_rings_a_song_out_on_a_channel_of_its_own(self):
        from pop2.audio import MixerPlayback
        from pop2.audio_formats import Sample

        with tempfile.TemporaryDirectory() as directory:
            Path(directory, 'song.wav').write_bytes(Sample(b'\x90' * 16000, 8000).wav())
            cues = {40: {'file': 'song.wav'}, 41: {'file': 'song.wav'}}
            with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
                playback = MixerPlayback(directory, cues)
                try:
                    playback.set_volume('music', 0.5)
                    playback.play('music', 40)
                    first = playback.channels['music']
                    playback.ring_out_music()
                    self.assertIs(playback.music_tail, first)
                    self.assertTrue(first.get_busy())
                    self.assertFalse(playback.busy('music'))
                    playback.play('music', 41)
                    self.assertTrue(playback.busy('music') and first.get_busy())
                    self.assertAlmostEqual(playback.channels['music'].get_volume(), 0.5, places=2)
                    playback.set_volume('music', 0.25)
                    self.assertAlmostEqual(first.get_volume(), 0.25, places=2)
                    playback.pause(True)
                    playback.pause(False)
                    playback.stop('music')
                    self.assertFalse(first.get_busy() or playback.busy('music'))
                finally:
                    playback.close()


class MenuTests(unittest.TestCase):
    def source_row(self, menu):
        return next(i for i, item in enumerate(menu.items) if item.action == 'music_source')

    def test_mt32_in_the_soundtrack_list(self):
        menu = GameMenu(page='sound', music_source=DOS_MT32_MUSIC, music_sources=MUSIC_SOURCES)
        self.assertEqual(menu.items[self.source_row(menu)].shortcut, 'Roland MT-32')
        menu.focus = self.source_row(menu)
        menu.key('Return')
        self.assertEqual(menu.option_index, 2)
        menu.key('Up')
        self.assertEqual(menu.key('Return'), 'music_source')
        self.assertEqual(menu.music_source, DOS_SB_MUSIC)

    def drawn_texts(self, menu):
        font = Mock()
        font.text.side_effect = lambda value, color=None: Image.new('RGBA', (9 * len(value), 10), color)
        menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
        return [args[0] for args, _kwargs in font.text.call_args_list]

    def open_on_mt32(self, menu):
        menu.focus = self.source_row(menu)
        menu.key('Return')
        menu.key('Down')
        menu.key('Down')
        return menu

    def test_unprepared_mt32_says_what_it_needs(self):
        # Imported before the DOS files were kept: the DOS music is there, the MT-32's files not.
        menu = self.open_on_mt32(GameMenu(page='sound', music_sources=('mac', DOS_SB_MUSIC)))
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertEqual(menu.music_source, 'mac')
        self.assertIn('Import the game again', self.drawn_texts(menu))
        # Imported from the Macintosh disk alone: no DOS music at all.
        menu = self.open_on_mt32(GameMenu(page='sound'))
        self.assertIn('Needs the CD Collection', self.drawn_texts(menu))
        menu.key('Up')
        self.assertIn('Needs the CD Collection', self.drawn_texts(menu))

    def test_unprepared_mt32_offers_to_choose_the_roms(self):
        menu = self.open_on_mt32(GameMenu(page='sound', music_sources=('mac', DOS_SB_MUSIC),
                                          mt32_preparable=True))
        self.assertIn('Choose ROM folder...', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'mt32_roms')
        self.assertEqual((menu.music_source, menu.dropdown), ('mac', False))
        # With the mouse too.
        menu.key('Return')
        x, y, _right, _bottom = menu.soundtrack_option_rect(2)
        self.assertEqual(menu.click(x + 5, y + 5), 'mt32_roms')

    def test_the_preparation_shows_on_the_soundtrack_row(self):
        from pop2.menu_theme import c

        menu = GameMenu(page='sound', music_sources=('mac', DOS_SB_MUSIC), mt32_preparable=True,
                        mt32_progress=0.37, soundtrack_status=('busy', 'Preparing the MT-32 music...'))
        texts = self.drawn_texts(menu)
        self.assertIn('37%', texts)
        self.assertIn('Preparing the MT-32 music...', texts)
        self.assertNotIn('Macintosh', texts[:texts.index('37%') + 1])
        # The groove is inlaid in gold to 37% of a volume's.
        pixels = np.asarray(menu.draw(Image.new('RGBA', (512, 384), 'black'), Mock(
            text=lambda value, color=None: Image.new('RGBA', (9 * len(value), 10), (0, 0, 0, 0)))))
        row = self.source_row(menu)
        _left, top, _end, bottom = menu.volume_track(row)
        gold = (pixels[(top + bottom) // 2] == ImageColor.getcolor(c('#f4d873'), 'RGBA')).all(axis=1).nonzero()[0]
        self.assertEqual((int(gold.min()), int(gold.max())), (menu.volume_x(0) + 1, menu.volume_x(37)))
        # Not chosen again while it is under way.
        self.open_on_mt32(menu)
        self.assertIn('Preparing...', self.drawn_texts(menu))
        self.assertEqual(menu.key('Return'), 'changed')

    def test_what_came_of_it_beside_the_playback_heading(self):
        from pop2.menu_theme import c

        for kind, colour in (('ready', '#f4d873'), ('error', '#ff9b9b')):
            font = Mock()
            font.text.side_effect = lambda value, color=None: Image.new('RGBA', (9 * len(value), 10), color)
            menu = GameMenu(page='sound', soundtrack_status=(kind, 'Some news'))
            menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
            font.text.assert_any_call('Some news', c(colour))
        # Not on the Options page.
        self.assertNotIn('Some news', self.drawn_texts(GameMenu(page='options', soundtrack_status=('ready', 'Some news'))))


class PreparationTests(unittest.TestCase):
    """The Sound page prepares the MT-32 music from the DOS files the import kept."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def test_the_import_keeps_the_files_the_mt32_music_needs(self):
        driver = stub_mpu_driver()
        mt32_setup = b'\x02' + song([(0, b'\xff\x03\x09MT-32.mff')])
        files = {'MIDISND.DAT': b'songs', 'NISMIDI.DAT': b'scenes', 'DIGISND.DAT': b'not needed',
                 # An installation set up for an MT-32: its copies.
                 'MIDI.DRV': driver, 'PRESETS.DEF': mt32_setup}
        game = dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, 'test')
        folder = keep_dos_files(game, self.root)
        self.assertEqual(folder, self.root / 'dos-files')
        self.assertEqual(kept_dos_files(self.root), folder)
        self.assertEqual(sorted(str(path.relative_to(folder)).replace('\\', '/') for path in folder.rglob('*')
                                if path.is_file()),
                         ['MIDISND.DAT', 'NISMIDI.DAT', 'SNDDRVRS/MMPU401.DRV', 'SNDDRVRS/PRESET40.DEF'])
        kept = dos_audio.open_dos_game(folder)
        self.assertEqual(dos_audio.mt32_files(kept), (driver, mt32_setup))
        self.assertEqual(kept.read('MIDISND.DAT'), b'songs')

    def test_nothing_is_kept_without_the_mt32_driver(self):
        game = dos_audio.DosGame({'MIDISND.DAT': lambda: b'songs'}, 'test')
        self.assertIsNone(keep_dos_files(game, self.root))
        self.assertIsNone(kept_dos_files(self.root))
        self.assertFalse((self.root / 'dos-files').exists())

    def test_the_worker_prepares_from_the_kept_files(self):
        from pop2.child_process import worker_command

        (self.root / 'dos-files').mkdir()
        (self.root / 'dos-files' / 'MIDISND.DAT').write_bytes(b'')
        preparation = Mt32Preparation(self.root, 'roms')
        self.assertEqual(preparation.command, worker_command(
            'tools.extract_dos_audio', self.root / 'dos-files', '--audio', self.root, '--mt32', Path('roms'),
            '--progress-json'))
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'linux'), \
                patch.object(sys, 'executable', '/games/PoP2Mac/PoP2Mac'):
            self.assertEqual(worker_command('tools.extract_dos_audio', 'files')[:2],
                             ['/games/PoP2Mac/PoP2Mac', '--prepare-dos-music'])

    def test_the_build_s_worker_runs_the_tool(self):
        from pop2.worker_app import main

        with patch('tools.extract_dos_audio.main', return_value=0) as tool, self.assertRaises(SystemExit) as ended:
            main(['--prepare-dos-music', 'files', '--progress-json'])
        tool.assert_called_once_with(['files', '--progress-json'])
        self.assertEqual(ended.exception.code, 0)

    def run_worker(self, script):
        preparation = Mt32Preparation(self.root, 'roms', command=[sys.executable, '-c', script]).start()
        preparation.thread.join(30)
        self.assertTrue(preparation.finished)
        return preparation

    def test_the_worker_s_progress_and_end(self):
        preparation = self.run_worker(
            'import json\n'
            'for done in range(4): print(json.dumps(dict(event="step", done=done, total=4)))\n'
            'print("a line that is not JSON")')
        self.assertEqual((preparation.done, preparation.total, preparation.fraction), (3, 4, 0.75))
        self.assertIsNone(preparation.error)

    def test_what_the_worker_reports_when_it_fails(self):
        preparation = self.run_worker(
            'import json, sys\nprint(json.dumps(dict(event="error", message="No ROMs")))\nsys.exit(1)')
        self.assertEqual(preparation.error, 'No ROMs')
        preparation = self.run_worker('import sys\nprint("Traceback: it broke")\nsys.exit(2)')
        self.assertEqual(preparation.error, 'Traceback: it broke')

    def test_the_tool_reports_missing_roms_as_json(self):
        from tools.extract_dos_audio import main

        (self.root / 'manifest.json').write_text('{}', encoding='ascii')
        (self.root / 'empty').mkdir()
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(io.StringIO()), \
                self.assertRaises(SystemExit) as stopped:
            main([str(self.root), '--audio', str(self.root), '--mt32', str(self.root / 'empty'), '--progress-json'])
        self.assertEqual(stopped.exception.code, 1)
        event = json.loads(output.getvalue().splitlines()[-1])
        self.assertEqual(event['event'], 'error')
        self.assertIn('No MT-32 control and PCM ROMs', event['message'])


class WindowPreparationTests(unittest.TestCase):
    """The window's part: the folder dialog, the worker and the soundtrack it made."""

    def window(self, page='sound'):
        from pop2.window_controls import WindowControls

        window = object.__new__(WindowControls)
        window.root = Mock()
        window.root.after.return_value = 'after-id'
        window.audio = Mock(directory=Path('audio'))
        window.audio.set_music_source.return_value = True
        window.game_menu = Mock(page=page) if page else None
        window.redraw_menu = Mock()
        window.show_hud_notice = Mock()
        window.pause_resume_keys, window.window_keys_down = set(), set()
        window.mt32_preparation = window.mt32_follow_id = None
        window.mt32_preparable, window.soundtrack_status = True, ()
        return window

    def choose(self, window, folder, roms):
        with patch('tkinter.filedialog.askdirectory', return_value=folder) as dialog, \
                patch('pop2.mt32.find_roms', return_value=roms), \
                patch('pop2.mt32_preparation.Mt32Preparation') as preparation, \
                patch('pop2.window_controls.remember') as remembered:
            preparation.return_value.start.return_value = preparation.return_value
            preparation.return_value.finished = False
            preparation.return_value.fraction = 0.0
            window.choose_mt32_roms()
        return dialog, preparation, remembered

    def test_a_folder_without_roms(self):
        window = self.window()
        _dialog, preparation, remembered = self.choose(window, 'C:/somewhere', None)
        self.assertEqual(window.soundtrack_status, ('error', 'No MT-32 ROMs in that folder'))
        preparation.assert_not_called()
        remembered.assert_not_called()
        window.redraw_menu.assert_called()

    def test_the_dialog_cancelled(self):
        window = self.window()
        _dialog, preparation, _remembered = self.choose(window, '', None)
        self.assertEqual(window.soundtrack_status, ())
        preparation.assert_not_called()

    def test_the_roms_start_the_preparation(self):
        window = self.window()
        dialog, preparation, remembered = self.choose(window, 'C:/roms', object())
        self.assertEqual(dialog.call_args.kwargs['parent'], window.root)
        remembered.assert_called_once_with(mt32_roms=str(Path('C:/roms')))
        preparation.assert_called_once_with(Path('audio'), 'C:/roms')
        self.assertIs(window.mt32_preparation, preparation.return_value)
        self.assertEqual(window.soundtrack_status, ('busy', 'Preparing the MT-32 music...'))
        window.root.after.assert_called_once_with(250, window.follow_mt32_preparation)
        # Not twice at once.
        self.choose(window, 'C:/roms', object())
        self.assertIs(window.mt32_preparation, preparation.return_value)

    def test_the_music_made_is_chosen(self):
        window = self.window(page=None)
        window.mt32_preparation = Mock(finished=True, error=None)
        window.audio.read_dos_music.return_value = True
        with patch('pop2.window_controls.remember') as remembered:
            window.follow_mt32_preparation()
        window.audio.read_dos_music.assert_called_once_with(DOS_MT32_MUSIC)
        window.audio.set_music_source.assert_called_once_with(DOS_MT32_MUSIC)
        remembered.assert_called_once_with(music_source=DOS_MT32_MUSIC)
        self.assertEqual(window.soundtrack_status, ('ready', 'MT-32 music ready'))
        self.assertIsNone(window.mt32_preparation)
        window.show_hud_notice.assert_called_once_with('Music: Roland MT-32')

    def test_a_failed_preparation(self):
        window = self.window()
        window.mt32_preparation = Mock(finished=True, error='it broke')
        with patch('pop2.window_controls.remember') as remembered, contextlib.redirect_stderr(io.StringIO()):
            window.follow_mt32_preparation()
        window.audio.set_music_source.assert_not_called()
        remembered.assert_not_called()
        self.assertEqual(window.soundtrack_status, ('error', 'MT-32 music not prepared'))
        window.redraw_menu.assert_called_once()

    def test_closing_the_game_stops_the_worker(self):
        window = self.window()
        preparation = window.mt32_preparation = Mock()
        window.mt32_follow_id = 'after-id'
        window.cancel_mt32_preparation(Mock(widget=window.root))
        preparation.cancel.assert_called_once()
        window.root.after_cancel.assert_called_once_with('after-id')
        self.assertIsNone(window.mt32_preparation)


class EmulatorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not mt32.available():
            raise unittest.SkipTest('The MT-32 emulator is not built (python -m tools.build_mt32)')

    def test_unknown_images_are_not_roms(self):
        self.assertIsNone(mt32.identify(bytes(65536)))
        self.assertIsNone(mt32.identify(bytes(1000)))

    def test_silence_renders_as_floats(self):
        roms = mt32.find_roms(*mt32.rom_folders())
        if roms is None:
            self.skipTest('No MT-32 ROMs where DOSBox keeps them')
        pcm, display = mt32.render(roms, [], 480)
        self.assertEqual((pcm.dtype, pcm.shape), (np.float32, (480, 2)))
        self.assertLess(float(np.abs(pcm).max()), 1e-3)

    def test_unknown_roms_are_refused(self):
        roms = mt32.RomSet((rom('ctrl_mt32_1_07'),), (rom('pcm_mt32', control=False),))
        with self.assertRaisesRegex(mt32.Mt32Unavailable, 'control ROM'):
            mt32.render(roms, [(0, b'\x90\x3c\x40')], 100)


DOS_GAME = os.environ.get('POP2_DOS_GAME')


@unittest.skipUnless(DOS_GAME, 'Set POP2_DOS_GAME to the DOS game folder or CD image')
class RealDriverTests(unittest.TestCase):
    def test_the_setup_reaches_the_mt32(self):
        game = dos_audio.open_dos_game(DOS_GAME)
        driver, presets = dos_audio.mt32_files(game)
        songs = dos_audio.songs(dos_audio.dat_resources(game.read('MIDISND.DAT')))
        events, start, _performance = dos_audio.mt32_events(songs[10246], driver, dos_audio.setup_song(presets))
        # The volume, every channel at 8 x 15, then the reset of the setup song.
        self.assertEqual(events[0], (0, b''.join(bytes([0xb0 | channel, 7, 120]) for channel in range(16))))
        self.assertEqual(events[1][1][:6], bytes.fromhex('b07b00b17b00'))
        sent = b''.join(data for interrupt, data in events if interrupt < start)
        # The setup's first message: the module's display.
        message = sent[sent.index(b'\xf0'):]
        self.assertEqual(message[:8], bytes.fromhex('f041101612200000'))
        self.assertEqual(message[8:28], b'The saga continues..')


@unittest.skipUnless(DOS_GAME and os.environ.get('POP2_MT32_ROMS'),
                     'Set POP2_DOS_GAME and POP2_MT32_ROMS (a folder with MT-32 ROMs)')
class RealMusicTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not mt32.available():
            raise unittest.SkipTest('The MT-32 emulator is not built (python -m tools.build_mt32)')
        cls.roms = mt32.find_roms(os.environ['POP2_MT32_ROMS'])
        if cls.roms is None:
            raise unittest.SkipTest('POP2_MT32_ROMS holds no MT-32 control and PCM ROMs')

    def test_rooftop_song(self):
        game = dos_audio.open_dos_game(DOS_GAME)
        driver, presets = dos_audio.mt32_files(game)
        songs = dos_audio.songs(dos_audio.dat_resources(game.read('MIDISND.DAT')))
        rendered, display = dos_audio.render_mt32_song(songs[10246], driver, presets, self.roms)
        self.assertEqual(rendered.duration, 5049 / 240)
        self.assertGreater(int(np.abs(rendered.pcm).max()), 1000)
        # Rendered in floats, scaled and centred: clear of full scale, no offset.
        self.assertLess(int(np.abs(rendered.pcm.astype(np.int32)).max()), 32767)
        self.assertLess(float(np.abs(rendered.pcm.mean(axis=0)).max()), 50)
        if not self.roms.cm32l:
            # The setup's last message ("The saga continues.." comes first).
            self.assertEqual(display, '<<<<<<Beware!!>>>>>>')

    @unittest.skipUnless((ASSET_DIR / 'audio' / 'cue-40.mid').is_file(), 'The game files are not imported')
    def test_the_sound_page_s_worker_prepares_from_the_kept_files(self):
        from tools.extract_dos_audio import main

        with tempfile.TemporaryDirectory() as directory:
            audio = Path(directory)
            keep_dos_files(dos_audio.open_dos_game(DOS_GAME), audio)
            # One Macintosh song to match: the rooftops' first.
            (audio / 'cue-40.mid').write_bytes((ASSET_DIR / 'audio' / 'cue-40.mid').read_bytes())
            manifest = {'schema': 1, 'cues': {'40': {'kind': 'midi', 'file': 'cue-40.wav'}}}
            (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                self.assertEqual(main([str(kept_dos_files(audio)), '--audio', str(audio),
                                       '--mt32', os.environ['POP2_MT32_ROMS'], '--progress-json']), 0)
            events = [json.loads(line) for line in output.getvalue().splitlines()]
            steps = [(event['done'], event['total']) for event in events if event['event'] == 'step']
            self.assertEqual(steps, [(0, 1), (1, 1)])
            self.assertEqual(events[-1], {'event': 'done', 'songs': 1, 'cutscene_songs': 0, 'failed': 0})
            prepared = json.loads((audio / DOS_MT32_MUSIC / 'manifest.json').read_text(encoding='ascii'))
            self.assertEqual(prepared['cues']['40']['duration'], 5049 / 240)
            self.assertEqual(prepared['module'], self.roms.model)


if __name__ == '__main__':
    unittest.main()
