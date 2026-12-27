"""The DOS Sound Blaster music without original game files (synthetic data),
and with them when POP2_DOS_GAME names the DOS game (folder or CD image)."""

import json
import os
from pathlib import Path
import struct
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, call, patch
import wave
import weakref

import numpy as np
from PIL import Image

from pop2 import dos_audio, opl
from pop2.audio import DOS_SB_MUSIC, AudioEngine, dos_music_entry
from pop2.audio_formats import Sample
from pop2.game_menu import GameMenu
from pop2.paths import ASSET_DIR


def number(value):
    """A MIDI variable-length number."""
    out = [value & 0x7f]
    value >>= 7
    while value:
        out.insert(0, 0x80 | value & 0x7f)
        value >>= 7
    return bytes(out)


def song(events, division=480, tracks=None):
    """A format-0 MIDI file of (delta, bytes) events, ended at once."""
    body = b''.join(number(delta) + data for delta, data in events) + b'\0\xff\x2f\0'
    chunks = [body] if tracks is None else tracks
    header = b'MThd' + struct.pack('>IHHH', 6, 0 if len(chunks) == 1 else 1, len(chunks), division)
    return header + b''.join(b'MTrk' + struct.pack('>I', len(chunk)) + chunk for chunk in chunks)


def tempo(microseconds):
    return b'\xff\x51\x03' + microseconds.to_bytes(3, 'big')


def dat(resources):
    """A DOS DAT (version 2) of {(tag, id): body}, each after its checksum."""
    data = bytearray(6)
    records = {}
    for (tag, resource_id), body in resources.items():
        offset = len(data)
        data.append((0xff - sum(body)) & 0xff)
        data += body
        records.setdefault(tag, []).append(struct.pack('<HIH', resource_id, offset, len(body)) + b'\0\0\0')
    tags = sorted(records)
    index = bytearray(struct.pack('<H', len(tags)))
    sections = 2 + 6 * len(tags)
    tables = bytearray()
    for tag in tags:
        index += tag.encode().ljust(4, b'\0')[::-1] + struct.pack('<H', sections + len(tables))
        tables += struct.pack('<H', len(records[tag])) + b''.join(records[tag])
    index += tables
    struct.pack_into('<IH', data, 0, len(data), len(index))
    return bytes(data + index)


def archive(files):
    """The DOS CD's installer archive of {path: bytes} (one folder level)."""
    directory, data = bytearray(), bytearray()
    folders = {}
    for path, content in files.items():
        folder, _, name = path.rpartition('/')
        folders.setdefault(folder, []).append((name, content))
    for folder, items in folders.items():
        if folder:
            directory += b'\1' + folder.encode().ljust(13, b'\0')
        for name, content in items:
            directory += b'\2' + name.encode().ljust(13, b'\0') + struct.pack('<I', len(content))
            data += content
        if folder:
            directory += b'\3'
    return b'1.01\0' + struct.pack('<H', len(directory)) + bytes(directory) + bytes(data)


def iso(files):
    """A minimal ISO 9660 image of {path: bytes}, one folder level deep."""
    sectors = {}
    next_sector = [20]

    def place(content):
        start = next_sector[0]
        count = max(1, -(-len(content) // 2048))
        next_sector[0] += count
        sectors[start] = content
        return start

    def record(name, sector, size, folder):
        identifier = name if folder or name in (b'\0', b'\1') else name + b';1'
        length = 33 + len(identifier) + (len(identifier) + 1) % 2
        return (bytes([length, 0]) + struct.pack('<I', sector) + struct.pack('>I', sector)
                + struct.pack('<I', size) + struct.pack('>I', size) + bytes(7)
                + bytes([2 if folder else 0, 0, 0]) + struct.pack('<H', 1) + struct.pack('>H', 1)
                + bytes([len(identifier)]) + identifier + bytes(length - 33 - len(identifier)))

    def folder(entries, sector):
        body = record(b'\0', sector, 2048, True) + record(b'\1', sector, 2048, True)
        for name, (start, size, is_folder) in entries.items():
            body += record(name.encode(), start, size, is_folder)
        return body.ljust(2048, b'\0')

    tree = {}
    for path, content in files.items():
        parent, _, name = path.rpartition('/')
        tree.setdefault(parent, {})[name] = content
    root = {}
    for parent, items in tree.items():
        entries = {name: (place(content), len(content), False) for name, content in items.items()}
        if parent:
            sector = next_sector[0]
            next_sector[0] += 1
            sectors[sector] = folder(entries, sector)
            root[parent] = (sector, 2048, True)
        else:
            root.update(entries)
    sectors[18] = folder(root, 18)
    descriptor = bytearray(2048)
    descriptor[0:6] = b'\1CD001'
    descriptor[156:156 + 34] = record(b'\0', 18, 2048, True)
    sectors[16] = bytes(descriptor)
    image = bytearray(next_sector[0] * 2048)
    for start, content in sectors.items():
        image[start * 2048:start * 2048 + len(content)] = content
    return bytes(image)


def stub_driver():
    """A driver with the Broderbund header whose entry writes (AL, AH) to the
    OPL ports: mov dx,388h / out dx,al / inc dx / mov al,ah / out dx,al / retf."""
    driver = bytearray(0x200)
    driver[:13] = b'Sound Blaster'
    struct.pack_into('<I', driver, 0x90, dos_audio.DRIVER_MAGIC)
    driver[0x100:0x10a] = bytes.fromhex('ba8803ee4288e0eecb90')
    return bytes(driver)


PRESETS = bytes([2]) + bytes(32)


class NumberTests(unittest.TestCase):
    def test_variable_length_numbers(self):
        for value in (0, 0x40, 0x7f, 0x80, 0x2000, 0x3fff, 0x4000, 0x1fffff):
            self.assertEqual(dos_audio.read_number(number(value) + b'\0', 0), (value, len(number(value))))

    def test_a_four_byte_number_loses_the_bits_above_its_low_half(self):
        # 1:451e shifts its two 16-bit halves apart: what crossed into the high
        # half by the third byte is lost, so 2**22 + 2**15 reads as 2**15.
        self.assertEqual(dos_audio.read_number(number(0x408000), 0), (0x8000, 4))


class DatTests(unittest.TestCase):
    def test_resources_and_checksums(self):
        data = dat({('snd', 10246): b'\2MThd-song', ('snd', 7): b'\1wave', ('txt', 1): b'x'})
        resources = dos_audio.dat_resources(data)
        self.assertEqual(resources[('snd', 10246)], b'\2MThd-song')
        self.assertEqual(dos_audio.songs(resources), {10246: b'MThd-song'})
        damaged = bytearray(data)
        damaged[8] ^= 1
        with self.assertRaisesRegex(ValueError, 'checksum'):
            dos_audio.dat_resources(bytes(damaged))


class SequencerTests(unittest.TestCase):
    def test_timer_rate_from_tempo(self):
        # 480 ticks a beat at 120 BPM: four ticks per 1/240 s interrupt (16.16).
        self.assertEqual(dos_audio.ticks_per_interrupt(500000, 480), 4 << 16)
        self.assertEqual(dos_audio.ticks_per_interrupt(1000000, 480), 2 << 16)

    def test_events_play_on_the_interrupt_that_reaches_them(self):
        performance = dos_audio.perform(song([
            (0, b'\xc1\x05'), (0, b'\x91\x3c\x40'), (4, b'\x3e\x40'), (5, b'\x81\x3c\x00'),
            (480, b'\xff\x07\x01a')]))
        self.assertEqual(performance.calls, [
            (0, ('channel', 0xc0, 1, 5, 0)), (0, ('channel', 0x90, 1, 0x3c, 0x40)),
            (1, ('channel', 0x90, 1, 0x3e, 0x40)), (3, ('channel', 0x80, 1, 0x3c, 0))])
        # 489 ticks at four per interrupt: the 123rd; the end comes with it.
        self.assertEqual(performance.markers, [(123, 'a')])
        self.assertEqual(performance.end, 123)
        self.assertEqual(performance.seconds_at(489), 123 / 240)

    def test_tempo_bytes_read_as_the_game_reads_them(self):
        # 0x07a120 (500000) is read as 0x0720a1 (467105): the song runs faster.
        performance = dos_audio.perform(song([(0, tempo(500000)), (4800, b'\x90\x3c\x00')]))
        expected = dos_audio.ticks_per_interrupt(0x0720a1, 480)
        ticks, interrupt, fraction = 0, 0, 0
        while ticks < 4800:
            interrupt += 1
            fraction += expected & 0xffff
            ticks += (expected >> 16) + (fraction >> 16)
            fraction &= 0xffff
        self.assertEqual(performance.calls[-1][0], interrupt)
        self.assertLess(performance.end / 240, 10.0)

    def test_custom_messages_for_the_fm_device(self):
        mute = b'\xf0\x06\0\0\x34\x21\x01\x09'           # device 33, mute channel 9
        other = b'\xf0\x06\0\0\x34\x28\x01\x02'          # another card's: to the driver
        unmute = b'\xf0\x06\0\0\x34\0\x02\x09'           # any device: unmute 9
        block = b'\xf0\x06\0\0\x34\x21\x06\0'            # silence channel 15
        performance = dos_audio.perform(song([
            (0, mute), (0, other), (0, b'\x99\x24\x40'), (0, b'\x89\x24\x00'), (0, unmute),
            (0, b'\x99\x26\x40'), (0, block), (0, b'\x9f\x30\x40'), (0, b'\x92\x30\x40')]))
        sent = [call for _interrupt, call in performance.calls]
        self.assertEqual(sent, [
            ('sysex', 0xf0, 0, b'\0\0\x34\x28\x01\x02'),
            ('channel', 0x80, 9, 0x24, 0),                # a muted channel's note-off still goes
            ('channel', 0x90, 9, 0x26, 0x40),
            ('channel', 0x90, 2, 0x30, 0x40)])

    def test_redirected_channels(self):
        redirect = b'\xf0\x07\0\0\x34\x21\x03\x02\x05'   # channel 2 plays on 5
        performance = dos_audio.perform(song([(0, redirect), (0, b'\x92\x30\x40')]))
        self.assertEqual(performance.calls, [(0, ('channel', 0x90, 5, 0x30, 0x40))])

    def test_the_first_track_ends_the_song(self):
        long_track = number(0) + b'\x91\x3c\x40' + number(9600) + b'\x81\x3c\0' + b'\0\xff\x2f\0'
        short_track = number(480) + b'\xff\x2f\0'
        performance = dos_audio.perform(song([], tracks=[short_track, long_track]))
        self.assertEqual(performance.end, 120)
        self.assertEqual([call[1] for _interrupt, call in performance.calls], [0x90])

    def test_unplayable_songs(self):
        with self.assertRaises(ValueError):
            dos_audio.perform(b'RIFF')
        with self.assertRaises(ValueError):
            dos_audio.perform(song([], tracks=[number(0) + b'\x90\x3c\x40']))


class SourceTests(unittest.TestCase):
    FILES = {'MIDISND.DAT': b'songs', 'NISMIDI.DAT': b'scenes', 'SNDDRVRS/MSB_PRO.DRV': b'driver',
             'SNDDRVRS/PRESET33.DEF': b'patches'}

    def check(self, game):
        self.assertEqual(game.read('midisnd.dat'), b'songs')
        self.assertEqual(game.read('SNDDRVRS/msb_pro.drv'), b'driver')
        self.assertFalse(game.has('PRINCE.EXE'))

    def test_folder_with_any_letter_case(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder, 'PoP2', 'Install')
            (game / 'Snddrvrs').mkdir(parents=True)
            (game / 'Midisnd.dat').write_bytes(b'songs')
            (game / 'Snddrvrs' / 'Msb_pro.drv').write_bytes(b'driver')
            self.check(dos_audio.open_dos_game(folder))
            with self.assertRaises(dos_audio.DosFilesMissing):
                dos_audio.open_dos_game(game / 'Snddrvrs')

    def test_installer_archive_and_cd_images(self):
        packed = archive(self.FILES)
        with tempfile.TemporaryDirectory() as folder:
            for name, data in (('PRINCE1', packed),
                               ('collection.iso', iso({'PRINCE2/PRINCE1': packed, 'README.TXT': b'x'})),
                               ('copy.iso', iso({'GAME/MIDISND.DAT': b'songs', 'GAME/X': b'y'}))):
                path = Path(folder, name)
                path.write_bytes(data)
                game = dos_audio.open_dos_game(path)
                self.assertEqual(game.read('MIDISND.DAT'), b'songs')
            self.check(dos_audio.open_dos_game(Path(folder, 'collection.iso')))
            Path(folder, 'other.iso').write_bytes(iso({'README.TXT': b'x'}))
            with self.assertRaises(dos_audio.DosFilesMissing):
                dos_audio.open_dos_game(Path(folder, 'other.iso'))


class DriverTests(unittest.TestCase):
    def test_the_driver_runs_in_the_emulator(self):
        driver = dos_audio.FmDriver(stub_driver(), PRESETS)
        # Function 1's chip setup, then the reset, the patch bank and the volume.
        self.assertEqual(driver.take(), [(0x01, 0), (0xbd, 0), (0x01, 0x20), (4, 0), (6, 2), (5, 15)])
        driver.send(('channel', 0x90, 3, 60, 100))
        driver.send(('sysex', 0xf0, 7, b'\0\0\x34\0\0\x02'))
        self.assertEqual(driver.take(), [(0x90, 3), (0xf0, 7)])

    def test_the_chip_receives_the_writes_in_turn(self):
        # The driver's waits put a register every 211 us (a thirtieth and a
        # sixtieth of its 0x13b2 timer period): the three notes of the first
        # interrupt reach the chip one after another, not at one instant
        # (a voice released and keyed again there kept no attack); a later
        # interrupt starts at its time, or after the work still pending.
        self.assertAlmostEqual(dos_audio.WRITE_SECONDS, 211.3e-6, delta=0.1e-6)
        spacing = round(dos_audio.WRITE_SECONDS * 48000 * 1000)
        received = []

        def render(writes, frames, _rate):
            received.extend(writes)
            return np.zeros((frames, 2), np.int16)

        # The stub driver writes one register a call: (0x90, channel).
        chord = [(0, bytes([0x93, note, 64])) for note in range(30, 60)]
        with patch.object(opl, 'render', render):
            dos_audio.render_song(song(chord + [(4, b'\x91\x3e\x40'), (476, b'\x92\x40\x40')]),
                                  stub_driver(), PRESETS)
        frames = {}
        for frame, register, value in received:
            frames.setdefault((register, value), []).append(frame)
        # The chip as set up, then the song's reset at its start.
        self.assertEqual([frame for frame, *_ in received[:7]], [0] * 7)
        self.assertEqual(frames[0x90, 3][:3], [k * spacing // 1000 for k in (1, 2, 3)])
        self.assertEqual(len(set(frames[0x90, 3])), 30)
        # Interrupt 1 (frame 200) comes while the 31 writes of the first are
        # still going out; interrupt 120 (frame 24000) finds the chip idle.
        self.assertEqual(frames[0x90, 1], [31 * spacing // 1000])
        self.assertEqual(frames[0x90, 2], [24000])
        self.assertEqual(received, sorted(received, key=lambda write: write[0]))

    def test_other_files_are_refused(self):
        with self.assertRaises(ValueError):
            dos_audio.FmDriver(bytes(0x200), PRESETS)
        with self.assertRaises(ValueError):
            dos_audio.FmDriver(stub_driver(), bytes([128]) + bytes(16))


@unittest.skipUnless(opl.available(), 'The OPL emulator is not built (python -m tools.build_opl)')
class OplTests(unittest.TestCase):
    NOTE = [(0x20, 0x01), (0x23, 0x01), (0x40, 0x10), (0x43, 0x00), (0x60, 0xf0), (0x63, 0xf0),
            (0x80, 0x77), (0x83, 0x77), (0xa0, 0x98), (0xb0, 0x31)]

    def test_a_note(self):
        pcm = opl.render([(100, register, value) for register, value in self.NOTE], 4800, 48000)
        self.assertEqual(pcm.shape, (4800, 2))
        self.assertFalse(pcm[:100].any())
        self.assertGreater(int(np.abs(pcm[200:]).max()), 1000)
        self.assertFalse(opl.render([], 100, 48000).any())
        with self.assertRaises(ValueError):
            opl.render([(10, 0xb0, 0), (5, 0xb0, 0)], 100, 48000)

    def test_opl2_matches_full_bank_for_delayed_channels_and_rhythm_noise(self):
        # 0x100 is unused. It selects full processing from reset, even
        # if the first upper-bank write comes after all audible samples.
        writes = []
        for channel, offset in ((0, 0), (6, 16), (7, 17), (8, 18)):
            for reg, value in self.NOTE:
                writes.append((0, reg + (channel if reg >= 0xa0 else offset), value))
        rhythm = [(700, 0xbd, 0x3f), (2200, 0xbd, 0x20), (2701, 0xbd, 0x3f)]
        for rate in (32000, 44100, 48000):
            with self.subTest(rate=rate):
                samples = opl.render(writes + rhythm, 5000, rate)
                self.assertFalse(np.array_equal(samples, opl.render(writes, 5000, rate)))
                reference = opl.render(writes + rhythm + [(5000, 0x100, 0)], 5000, rate)
                np.testing.assert_array_equal(samples, reference)

    def test_late_upper_bank_writes_remain_audible(self):
        writes = [(600, reg + 0x100, value) for reg, value in self.NOTE]
        samples = opl.render(writes, 3600, 48000)
        self.assertFalse(samples[:600].any())
        self.assertGreater(int(np.abs(samples).max()), 1000)

    def test_a_song_ends_with_a_short_fade(self):
        rendered = dos_audio.render_song(song([(0, b'\x90\x3c\x40'), (480, b'\x80\x3c\x00')]),
                                         stub_driver(), PRESETS)
        self.assertEqual(rendered.duration, 120 / 240)
        self.assertEqual(len(rendered.pcm), 120 * 200 + round(dos_audio.FADE_SECONDS * 48000))

    def test_the_chip_offset_is_blocked_as_by_the_card(self):
        # A held note on the half sine (waveform 1, enabled by 0x01 bit 5) is
        # positive only: the chip's output sits well above zero.
        half_sine = [(0x01, 0x20), (0xe0, 0x01), (0xe3, 0x01)] + self.NOTE
        raw = opl.render([(0, register, value) for register, value in half_sine], 48000, 48000)
        held = raw[24000:].astype(np.float64)
        self.assertGreater(held.mean(), 0.2 * np.abs(held).max())
        blocked = dos_audio.remove_offset(raw, 48000)[24000:]
        self.assertLess(abs(blocked.mean()), 0.01 * np.abs(blocked).max())
        # The music itself passes: the lowest notes keep their level.
        time = np.arange(48000) / 48000
        bass = (10000 * np.sin(2 * np.pi * 40 * time))[:, None]
        self.assertGreater(np.abs(dos_audio.remove_offset(bass, 48000)[24000:]).max(), 0.99 * 10000)

    def test_a_stopped_song_steps_from_no_offset(self):
        # Whatever offset the chip holds, a song cut in the middle drops from
        # the music alone to silence, not from the offset (a click).
        with patch.object(opl, 'render', lambda _writes, frames, _rate: np.full((frames, 2), 8000, np.int16)):
            rendered = dos_audio.render_song(song([(0, b'\x90\x3c\x40'), (480, b'\x80\x3c\x00')]),
                                             stub_driver(), PRESETS)
        self.assertEqual(int(np.abs(rendered.pcm[0]).max()), 2000)
        self.assertLess(int(np.abs(rendered.pcm[12000:]).max()), 8)


class OffsetTests(unittest.TestCase):
    def test_integer_differences_do_not_wrap_even_inside_a_block(self):
        samples = np.array([[-32768, 32767], [32767, -32768], [0, 0]] * 5, dtype=np.int16)
        expected = dos_audio.remove_offset(samples.astype(np.float64), 48000, block=4)
        np.testing.assert_array_equal(dos_audio.remove_offset(samples, 48000, block=4), expected)

    def test_blocks_solve_the_recurrence(self):
        samples = np.random.default_rng(7).integers(-32768, 32767, (1000, 2)).astype(np.float64) + 3000
        a = np.exp(-2 * np.pi * dos_audio.OFFSET_CUTOFF / 48000)
        expected, last_input, last_output = np.empty_like(samples), np.zeros(2), np.zeros(2)
        for index, sample in enumerate(samples):
            last_output = sample - last_input + a * last_output
            expected[index], last_input = last_output, sample
        for block in (1, 7, 256, 4096):
            np.testing.assert_allclose(dos_audio.remove_offset(samples, 48000, block=block), expected,
                                       rtol=0, atol=1e-6)

    def test_the_samples_come_out_as_the_whole_song_in_floats_gives_them(self):
        # Scaled and rounded a block at a time: the same samples as rounding
        # the float64 result of the whole song, for the chip's 16-bit output
        # and the MT-32's floats.
        rng = np.random.default_rng(11)
        for samples, gain in ((rng.integers(-32768, 32767, (20000, 2)).astype(np.int16), dos_audio.FM_GAIN),
                              (rng.normal(0, 0.3, (20000, 2)).astype(np.float32), dos_audio.MT32_GAIN * 32768),
                              (np.full((9000, 2), 32000, np.int16), 4.0)):     # clipped
            whole = np.clip(np.rint(dos_audio.remove_offset(samples, 48000) * gain), -32768, 32767).astype(np.int16)
            blocked = dos_audio.remove_offset(samples, 48000, gain=gain)
            self.assertEqual(blocked.dtype, np.int16)
            np.testing.assert_array_equal(blocked, whole)


@unittest.skipUnless(opl.available(), 'The OPL emulator is not built (python -m tools.build_opl)')
class ExtractionTests(unittest.TestCase):
    def test_songs_are_matched_by_name(self):
        from tools.extract_dos_audio import extract_dos_audio

        def named(name, events, division=480):
            return song([(0, b'\xff\x03' + number(len(name)) + name.encode()), *events], division)

        dos_song = named('RoofA.mff', [(0, b'\x90\x3c\x40'), (960, b'\xff\x07\x01a'), (480, b'\x80\x3c\0')])
        scene = named('Opening1.mff', [(480, b'\x90\x3c\x40'), (480, b'\x80\x3c\0')])
        files = {'MIDISND.DAT': dat({('snd', 10246): b'\2' + dos_song}),
                 'NISMIDI.DAT': dat({('snd', 25010): b'\2' + scene}),
                 'SNDDRVRS/MSB_PRO.DRV': stub_driver(), 'SNDDRVRS/PRESET33.DEF': PRESETS}
        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder, 'audio')
            audio.mkdir()
            # The Macintosh song marks 'a' and 'b'; the DOS one only 'a'.
            (audio / 'cue-40.mid').write_bytes(named('RoofA.mmf', [
                (480, b'\xff\x07\x01a'), (120, b'\xff\x07\x01b'), (120, b'\x80\x3c\0')], 240))
            (audio / 'scene-0-25010.mid').write_bytes(named('Opening1.mmf', [(960, b'\x80\x3c\0')]))
            (audio / 'cue-41.mid').write_bytes(named('Unknown.mmf', [(960, b'\x80\x3c\0')]))
            manifest = {'schema': 1, 'cues': {
                '40': {'kind': 'midi', 'file': 'cue-40.wav', 'name': 'RoofA.mmf'},
                '41': {'kind': 'midi', 'file': 'cue-41.wav', 'name': 'Unknown.mmf'},
                '7': {'kind': 'pcm', 'file': 'cue-7.wav'}},
                'scene_cues': {'scene-0-25010': {'kind': 'midi', 'file': 'scene-0-25010.wav',
                                                 'resource_id': 25010, 'source_archive': 'NISMIDI.dat'}}}
            (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
            game = dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, 'test')
            result = extract_dos_audio(game, audio, workers=2)
            self.assertEqual(sorted(result['cues']), ['40'])
            self.assertEqual(sorted(result['nis']), ['25010'])
            self.assertEqual(result['unmatched'], ['cues 41'])
            roof = result['cues']['40']
            self.assertEqual(roof['duration'], 360 / 240)
            # 'a' is the DOS song's own; 'b' the same beat in it (2.5 beats: tick 1200).
            self.assertEqual(roof['markers'], {'a': 240 / 240, 'b': 300 / 240})
            self.assertEqual(roof['derived_markers'], ['b'])
            with wave.open(str(audio / DOS_SB_MUSIC / roof['file'])) as reader:
                self.assertEqual((reader.getnchannels(), reader.getframerate()), (2, 48000))
            saved = json.loads((audio / DOS_SB_MUSIC / 'manifest.json').read_text(encoding='ascii'))
            self.assertEqual(saved['cues'], result['cues'])
            self.assertFalse(list(audio.glob('.dos-sb-new')))

    def test_the_longest_songs_first_and_no_samples_kept(self):
        from tools.extract_dos_audio import extract_dos_audio

        def named(name, beats):
            return song([(0, b'\xff\x03' + number(len(name)) + name.encode()), (0, b'\x90\x3c\x40'),
                         (480 * beats, b'\x80\x3c\0')])

        lengths = {'Short.mff': 1, 'Long.mff': 6, 'Middle.mff': 3}
        resources = {('snd', 10240 + index): b'\2' + named(name, beats)
                     for index, (name, beats) in enumerate(lengths.items())}
        files = {'MIDISND.DAT': dat(resources), 'SNDDRVRS/MSB_PRO.DRV': stub_driver(),
                 'SNDDRVRS/PRESET33.DEF': PRESETS}
        started, rendered, alive = [], [], []
        render_song = dos_audio.render_song

        def recording(dos_song, *args):
            started.append(dos_audio.track_name(dos_song))
            result = render_song(dos_song, *args)
            # The songs before this one were written: their samples are gone.
            alive.append(sum(sample() is not None for sample in rendered))
            rendered.append(weakref.ref(result.pcm))
            return result

        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder, 'audio')
            audio.mkdir()
            manifest = {'schema': 1, 'cues': {}}
            for cue, name in enumerate(lengths, 40):
                (audio / f'cue-{cue}.mid').write_bytes(named(name.replace('.mff', '.mmf'), 1))
                manifest['cues'][str(cue)] = {'kind': 'midi', 'file': f'cue-{cue}.wav'}
            (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
            game = dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, 'test')
            order = []
            with patch.object(dos_audio, 'render_song', recording):
                result = extract_dos_audio(game, audio, workers=1, steps=lambda *step: order.append(step))
            self.assertEqual(started, ['long', 'middle', 'short'])
            self.assertEqual(sorted(result['cues']), ['40', '41', '42'])
            # Each song counts by its length and tail (half a second), in
            # interrupts: 6, 3 and 1 beats at 120 a minute.
            self.assertEqual(order, [(0, 1560), (840, 1560), (1320, 1560), (1560, 1560)])
            self.assertEqual(alive, [0, 0, 0])
            for entry in result['cues'].values():
                self.assertTrue((audio / DOS_SB_MUSIC / entry['file']).is_file())


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        (root / DOS_SB_MUSIC).mkdir()
        for name in ('cue-40.wav', 'scene-0-25010.wav', f'{DOS_SB_MUSIC}/song-10246.wav',
                     f'{DOS_SB_MUSIC}/nis-25010.wav'):
            (root / name).write_bytes(b'')
        self.manifest = {'schema': 1, 'death_cues': [], 'ambient': [], 'cues': {
            '40': {'kind': 'midi', 'file': 'cue-40.wav', 'duration': 24.5, 'mode': 1, 'priority': 1},
            '7': {'kind': 'pcm', 'file': 'cue-7.wav', 'duration': 1.0, 'mode': 1, 'priority': 1}},
            'scene_cues': {'scene-0-25010': {'kind': 'midi', 'file': 'scene-0-25010.wav', 'duration': 67.0,
                                             'resource_id': 25010, 'source_archive': 'NISMIDI.dat'}}}
        (root / 'manifest.json').write_text(json.dumps(self.manifest), encoding='ascii')
        self.dos = {'schema': 1, 'cues': {'40': {'file': 'song-10246.wav', 'duration': 21.0,
                                                 'markers': {'a': 1.5}}},
                    'nis': {'25010': {'file': 'nis-25010.wav', 'duration': 66.9, 'markers': {'a': 2.4}}}}
        (root / DOS_SB_MUSIC / 'manifest.json').write_text(json.dumps(self.dos), encoding='ascii')

    def tearDown(self):
        self.directory.cleanup()

    def engine(self, source):
        playback = Mock()
        playback.busy.return_value = False
        return AudioEngine(self.directory.name, playback, music_source=source), playback

    def test_the_songs_a_chosen_source_replaces_are_not_read_first(self):
        for source, unread in (('mac', set()), ('dos-sb', {40, 'scene-0-25010'})):
            with self.subTest(source=source), patch('pop2.audio.MixerPlayback') as made:
                audio = AudioEngine(self.directory.name, music_source=source)
                self.assertEqual(set(made.call_args.kwargs['unread']), unread)
                self.assertEqual(audio.music_source, source)
                if unread:
                    self.assertEqual(set(made.return_value.reload.call_args.args[0]), unread)
        (Path(self.directory.name) / DOS_SB_MUSIC / 'manifest.json').unlink()
        with patch('pop2.audio.MixerPlayback') as made:
            AudioEngine(self.directory.name, music_source='dos-sb')     # not prepared: all read
            self.assertEqual(set(made.call_args.kwargs['unread']), set())

    def test_the_macintosh_music_by_default(self):
        audio, _playback = self.engine('mac')
        self.assertEqual(audio.music_source, 'mac')
        self.assertTrue(audio.music_source_available('dos-sb'))
        self.assertEqual(audio.cues[40]['file'], 'cue-40.wav')
        self.assertIsNone(audio.song_metadata(40))

    def test_the_dos_music(self):
        audio, _playback = self.engine('dos-sb')
        self.assertEqual(audio.cues[40]['file'], f'{DOS_SB_MUSIC}/song-10246.wav')
        self.assertEqual(audio.cues[40]['duration'], 21.0)
        self.assertEqual(audio.cues[7]['file'], 'cue-7.wav')
        self.assertEqual(audio.scene_cues['scene-0-25010']['file'], f'{DOS_SB_MUSIC}/nis-25010.wav')
        self.assertEqual(audio.song_metadata(40), {'duration': 21.0, 'markers': {'a': 1.5}, 'kind': 0})
        sounds = {'scene-0-25010': {'duration': 67.0, 'markers': {'a': 2.0}, 'kind': 0},
                  '40': {'duration': 24.5, 'markers': {}, 'kind': 0},
                  '7': {'duration': 1.0, 'markers': {}, 'kind': 1}}
        scene = audio.scene_metadata(sounds)
        self.assertEqual(scene['scene-0-25010']['markers'], {'a': 2.4})
        self.assertEqual(scene['40']['duration'], 21.0)
        self.assertIs(scene['7'], sounds['7'])

    def test_switching_keeps_the_ambient_song_and_its_combat_group(self):
        audio, playback = self.engine('mac')
        playback.playing_effects.return_value = ()
        audio.add_song(40, ambient=True)
        audio.pending_music_group = 3
        audio.flush()
        playback.busy.return_value = True
        audio.music_clock = [None, 12.25]
        self.assertTrue(audio.set_music_source('dos-sb'))
        changed = playback.reload.call_args.args[0]
        self.assertEqual(set(changed), {40, 'scene-0-25010'})
        playback.switch_song.assert_called_once_with(40, 10.5, audio.bus_volume('music'))
        self.assertEqual((audio.current_music, audio.current_music_group), (40, 3))
        self.assertTrue(audio.current_music_ambient)
        self.assertEqual(audio.music_end, 21.0)
        self.assertFalse(audio.set_music_source('dos-sb'))
        self.assertTrue(audio.set_music_source('mac'))
        playback.stop.assert_not_called()
        self.assertIsNone(audio.music_end)
        self.assertEqual(audio.cues[40]['file'], 'cue-40.wav')

    def test_a_queued_song_still_plays_once_from_the_new_source(self):
        audio, playback = self.engine('mac')
        playback.playing_effects.return_value = ()
        audio.add_song(40, ambient=True)
        audio.set_music_source(DOS_SB_MUSIC)
        audio.flush()
        playback.play.assert_called_once_with('music', 40)
        self.assertTrue(audio.current_music_ambient)
        self.assertEqual(audio.music_end, 21.0)

    def test_exit_waits_for_the_new_arrangement_but_not_its_reverb(self):
        from pop2.level_transition import LevelExit

        audio, playback = self.engine('mac')
        playback.playing_effects.return_value = ()
        playback.busy.side_effect = lambda bus: bus == 'music'
        audio.add_song(40)
        audio.flush()
        exit = LevelExit(40, 24.5)
        audio.music_clock = [None, 12.25]
        audio.set_music_source(DOS_SB_MUSIC)
        playback.switch_song.assert_called_once_with(40, 10.5, audio.bus_volume('music'))
        self.assertFalse(exit.advance(25, audio))
        audio.music_clock = [None, 21]
        self.assertTrue(exit.advance(0, audio))
        audio.set_music_source('mac')
        self.assertTrue(exit.advance(0, audio))
        self.assertEqual(playback.switch_song.call_count, 1)

    @patch('pop2.audio.time.monotonic')
    def test_while_paused_only_the_final_choice_is_heard_at_resume(self, clock):
        audio, playback = self.engine('mac')
        playback.playing_effects.return_value = ()
        playback.busy.return_value = True
        clock.return_value = 10
        audio.add_song(40)
        audio.flush()
        clock.return_value += 6.125
        audio.pause(True)
        audio.set_music_source(DOS_SB_MUSIC)
        audio.set_music_source('mac')
        audio.pause(False)
        playback.switch_song.assert_not_called()
        audio.pause(True)
        audio.set_music_source(DOS_SB_MUSIC)
        clock.return_value += 60
        playback.switch_song.assert_not_called()
        audio.pause(False)
        playback.switch_song.assert_called_once_with(40, 5.25, audio.bus_volume('music'))
        self.assertEqual(audio.music_elapsed(), 5.25)

    def mixer_engine(self):
        root = Path(self.directory.name)
        tone = Sample(b'\x90\x70' * 8000, 8000).wav()
        for path in (*root.rglob('*.wav'), root / 'cue-7.wav'):
            path.write_bytes(tone)
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            audio = AudioEngine(root)
        self.addCleanup(audio.close)
        return audio

    def test_only_the_first_150_ms_of_the_new_recording_fade_in_and_mute_sticks(self):
        audio = self.mixer_engine()
        playback = audio.playback
        audio.add_song(40)
        audio.flush()
        audio.music_clock = [None, 0.875]  # 0.75 seconds into the replacement
        audio.set_music_source(DOS_SB_MUSIC)
        rate, bits, channels = playback.mixer.get_init()
        frame = abs(bits) // 8 * channels
        incoming = playback.channels['music'].get_sound().get_raw()
        original = playback.sounds[40].get_raw()[round(0.75 * rate) * frame:]
        end = round(0.150 * rate) * frame
        self.assertEqual(len(incoming), len(original))
        self.assertEqual(incoming[:frame], bytes(frame))
        self.assertNotEqual(incoming[:end], original[:end])
        self.assertEqual(incoming[end:], original[end:])
        self.assertEqual(playback.channels['music'].get_volume(), 1)
        audio.set_sound_enabled(False)
        self.assertFalse(playback.music_tail.get_busy())
        self.assertEqual(playback.channels['music'].get_volume(), 0)
        self.assertTrue(audio.music_busy)

    def test_a_scene_owns_its_song_until_it_hands_it_back_to_gameplay(self):
        audio = self.mixer_engine()
        audio.begin_scene_music({'scene-0-25010': {'kind': 0, 'duration': 67, 'markers': {'a': 1.2}}})
        audio.play_intro(25010, 0)
        original = audio.playback.channels['music']
        audio.set_music_source(DOS_SB_MUSIC)
        self.assertIs(audio.playback.channels['music'], original)
        self.assertTrue(audio.switch_scene_song(25010, 0.5))
        audio.reset(keep_music=True)
        audio.music_clock = [None, 0.5]
        audio.set_music_source('mac')
        self.assertIs(audio.playback.channels['music'], original)
        self.assertAlmostEqual(audio.music_clock[1], 0.25)  # first marker at 1.2 s, vs 2.4 s on SB

    def test_failed_switch_keeps_actual_clock_through_a_second_choice(self):
        audio, playback = self.engine('mac')
        playback.playing_effects.return_value = ()
        playback.busy.return_value = True
        audio.add_song(40)
        audio.flush()
        playback.switch_song.return_value = False
        audio.music_clock = [None, 6]
        audio.set_music_source(DOS_SB_MUSIC)
        audio.set_music_source('mac')
        self.assertEqual(playback.switch_song.call_count, 1)
        self.assertIsNone(audio.music_end)
        self.assertEqual(audio.music_elapsed(), 6)

    def test_switching_reads_only_the_song_that_plays_next(self):
        from pygame import mixer

        with patch.object(mixer, 'Sound', wraps=mixer.Sound) as load:
            audio = self.mixer_engine()

            def reads():
                return [Path(args[0]).name for args, _ in load.call_args_list if args]

            self.assertEqual(reads(), ['cue-7.wav'])
            audio.set_music_source(DOS_SB_MUSIC)
            audio.set_music_source('mac')
            audio.set_music_source(DOS_SB_MUSIC)
            self.assertEqual(reads(), ['cue-7.wav'])
            for _ in range(2):
                audio.add_song(40, ambient=True)
                audio.flush()
            self.assertEqual(reads(), ['cue-7.wav', 'song-10246.wav'])

            audio.play_intro(25010, 0)
            channel = audio.playback.channels['music']
            playing = channel.get_sound()
            self.assertIsNotNone(playing)
            audio.set_music_source('mac')
            self.assertIs(channel.get_sound(), playing)
            audio.play_intro(25010, 0)
            self.assertEqual(reads(), ['cue-7.wav', 'song-10246.wav', 'nis-25010.wav', 'scene-0-25010.wav'])

    def test_idle_ambient_reads_leave_selection_decoding_and_replacements_to_the_player(self):
        from pop2.audio import _read_wave_ahead

        audio = self.mixer_engine()
        audio.manifest['ambient'] = [{'starts': [], 'counts': []}, {'starts': [40], 'counts': [1]}]
        audio.level_music = {'bank': 0}
        audio.set_music_source(DOS_SB_MUSIC)
        sounds = audio.playback.sounds
        sounds[41] = sounds.data[40]  # Aliases share the same first read.
        original = sounds.data[40]
        state = audio.rng.getstate()
        path = Path(self.directory.name) / DOS_SB_MUSIC / 'song-10246.wav'
        with patch('pop2.audio._read_wave_ahead', wraps=_read_wave_ahead) as read:
            audio.read_music_ahead()
            audio.pause(True)
            audio.read_music_ahead(1)
            audio.pause(False)
            audio.set_music_enabled(False)
            audio.read_music_ahead(1)
            audio.set_music_enabled(True)
            audio.set_sound_enabled(False)
            audio.read_music_ahead(1)
            audio.set_sound_enabled(True)
            self.assertIsNone(sounds.reader)
            audio.read_music_ahead(1)
            sounds.reading.result(timeout=5)
            audio.level_music = {'bank': 1}
            audio.read_music_ahead()
            sounds.reading.result(timeout=5)
            read.assert_called_once_with(path)
        self.assertIs(sounds.data[40], original)
        self.assertIsNone(original.sound)
        self.assertIsNone(audio.current_music)
        self.assertIsNone(audio.pending_song)
        self.assertEqual(state, audio.rng.getstate())
        # A file changed between the background read and the actual request.
        path.write_bytes(Sample(b'\x80' * 8000, 8000).wav())
        audio.add_song(40, ambient=True)
        audio.flush()
        self.assertAlmostEqual(audio.playback.channels['music'].get_sound().get_length(), 1.0)

    def test_slow_ambient_read_has_no_backlog_and_cannot_repopulate_a_switched_bank(self):
        audio = self.mixer_engine()
        audio.manifest['ambient'] = [{'starts': [40], 'counts': [1]}]
        audio.level_music = {'bank': 0}
        sounds = audio.playback.sounds
        sounds[41] = sounds.data['scene-0-25010']
        entered, release = threading.Event(), threading.Event()
        seen = []

        def delayed(path):
            seen.append((path.name, threading.get_ident()))
            entered.set()
            if not release.wait(5):
                raise TimeoutError('The main thread waited for disk I/O')

        with patch('pop2.audio._read_wave_ahead', delayed):
            try:
                audio.read_music_ahead()
                first = sounds.reading
                self.assertTrue(entered.wait(5))
                for _ in range(10):
                    audio.read_music_ahead()
                audio.set_music_source(DOS_SB_MUSIC)
                audio.read_music_ahead()
                self.assertIs(sounds.reading, first)
                self.assertEqual(seen[0][0], 'cue-40.wav')
                self.assertNotEqual(seen[0][1], threading.get_ident())
            finally:
                release.set()
            first.result(timeout=5)
            audio.read_music_ahead()
            sounds.reading.result(timeout=5)
            self.assertEqual([name for name, _ in seen], ['cue-40.wav', 'song-10246.wav'])

    def test_missing_ambient_file_or_unavailable_thread_does_not_break_playback(self):
        audio = self.mixer_engine()
        audio.manifest['ambient'] = [{'starts': [40], 'counts': [0]}]
        audio.level_music = {'bank': 0}
        audio.set_music_source(DOS_SB_MUSIC)
        (Path(self.directory.name) / DOS_SB_MUSIC / 'song-10246.wav').unlink()
        audio.read_music_ahead()
        audio.playback.sounds.reading.result(timeout=5)
        audio.set_music_source('mac')
        with patch.object(audio.playback.sounds.reader, 'submit', side_effect=RuntimeError) as attempt:
            audio.read_music_ahead()
            audio.read_music_ahead()
        attempt.assert_called_once()
        audio.add_song(40, ambient=True)
        audio.flush()
        self.assertAlmostEqual(audio.playback.channels['music'].get_sound().get_length(), 2.0)

    def test_prefetch_bounds_large_replacements_and_closes_the_file(self):
        from pop2.audio import _read_wave_ahead

        path = MagicMock()
        stream = path.open.return_value
        source = stream.__enter__.return_value
        source.readinto.side_effect = [256 * 1024] * 33 + [0]
        _read_wave_ahead(path)
        self.assertEqual(sum(len(args[0]) for args, _ in source.readinto.call_args_list), 8 * 1024**2)
        stream.__exit__.assert_called_once()

    def test_a_song_requested_as_the_dos_folder_is_replaced(self):
        audio = self.mixer_engine()
        audio.set_music_source(DOS_SB_MUSIC)
        root = Path(self.directory.name)
        path = root / DOS_SB_MUSIC / 'song-10246.wav'
        path.unlink()
        audio.add_song(40)
        audio.flush()
        channel = audio.playback.channels['music']
        self.assertAlmostEqual(channel.get_sound().get_length(), 2.0)
        path.write_bytes(Sample(b'\x80' * 8000, 8000).wav())
        audio.add_song(40)
        audio.flush()
        self.assertAlmostEqual(channel.get_sound().get_length(), 1.0)
        current = channel.get_sound()
        # A fresh preparation can also replace a file under the same name.
        path.write_bytes((root / 'cue-40.wav').read_bytes())
        audio.read_dos_music(DOS_SB_MUSIC)
        self.assertIs(channel.get_sound(), current)
        audio.add_song(40)
        audio.flush()
        self.assertAlmostEqual(channel.get_sound().get_length(), 2.0)

    def test_a_live_switch_keeps_the_playhead_if_the_new_folder_is_being_replaced(self):
        audio = self.mixer_engine()
        audio.add_song(40)
        audio.flush()
        channel = audio.playback.channels['music']
        clock = audio.music_clock
        (Path(self.directory.name) / DOS_SB_MUSIC / 'song-10246.wav').unlink()
        audio.set_music_source(DOS_SB_MUSIC)
        self.assertIs(audio.playback.channels['music'], channel)
        self.assertIs(audio.music_clock, clock)
        self.assertIsNone(audio.music_end)

    def test_music_prepared_again_while_it_plays(self):
        root = Path(self.directory.name)
        audio, playback = self.engine('mac')
        self.assertTrue(audio.read_dos_music(DOS_SB_MUSIC))
        playback.reload.assert_not_called()          # not playing: nothing to load
        audio, playback = self.engine(DOS_SB_MUSIC)
        self.dos['cues']['40']['duration'] = 20.0
        (root / DOS_SB_MUSIC / 'manifest.json').write_text(json.dumps(self.dos), encoding='ascii')
        self.assertTrue(audio.read_dos_music(DOS_SB_MUSIC))
        self.assertEqual(set(playback.reload.call_args.args[0]), {40, 'scene-0-25010'})
        self.assertEqual(audio.song_metadata(40)['duration'], 20.0)
        self.assertEqual(audio.music_source, DOS_SB_MUSIC)
        # Nothing came of it: the Macintosh songs.
        (root / DOS_SB_MUSIC / 'manifest.json').unlink()
        self.assertFalse(audio.read_dos_music(DOS_SB_MUSIC))
        self.assertEqual((audio.music_source, audio.cues[40]['file']), ('mac', 'cue-40.wav'))

    def test_missing_dos_music_keeps_the_macintosh_music(self):
        (Path(self.directory.name) / DOS_SB_MUSIC / 'song-10246.wav').unlink()
        entry = dos_music_entry(self.directory.name, self.dos, '40', self.manifest['cues']['40'])
        self.assertIsNone(entry)
        (Path(self.directory.name) / DOS_SB_MUSIC / 'manifest.json').unlink()
        audio, _playback = self.engine('dos-sb')
        self.assertEqual(audio.music_source, 'mac')
        self.assertFalse(audio.music_source_available('dos-sb'))
        self.assertFalse(audio.set_music_source('dos-sb'))


class MenuTests(unittest.TestCase):
    def source_row(self, menu):
        return [item.action for item in menu.items].index('music_source')

    def test_the_soundtrack_row(self):
        menu = GameMenu(page='sound')
        row = menu.items[self.source_row(menu)]
        self.assertEqual((row.label, row.shortcut, row.shortcut_enabled), ('Soundtrack', 'Macintosh', False))
        menu.focus = self.source_row(menu)
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertTrue(menu.dropdown)
        menu.key('Down')
        self.assertEqual(menu.key('Return'), 'changed')  # unprepared Sound Blaster
        self.assertEqual(menu.music_source, 'mac')
        self.assertTrue(menu.dropdown)
        self.assertEqual(menu.key('Escape'), 'changed')
        self.assertEqual((menu.page, menu.dropdown), ('sound', False))
        menu = GameMenu(page='sound', music_source='dos-sb', music_sources=('mac', 'dos-sb'))
        row = menu.items[self.source_row(menu)]
        self.assertEqual((row.shortcut, row.shortcut_enabled), ('Sound Blaster', True))
        menu.focus = self.source_row(menu)
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertEqual(menu.option_index, 1)
        menu.key('Up')
        self.assertEqual(menu.music_source, 'dos-sb')
        self.assertEqual(menu.key('Return'), 'music_source')
        self.assertEqual((menu.music_source, menu.dropdown), ('mac', False))

    def test_mouse_selects_an_available_source_and_dismisses_outside(self):
        menu = GameMenu(page='sound', music_sources=('mac', 'dos-sb'))
        rect = menu.row_rect(self.source_row(menu))
        trigger = (menu.VALUE_RIGHT - 2, rect[1] + 8)
        self.assertEqual(menu.click(*trigger), 'changed')
        self.assertTrue(menu.dropdown)
        x, y, _, _ = menu.soundtrack_option_rect(1)
        self.assertEqual(menu.click(x + 5, y + 5), 'music_source')
        self.assertEqual(menu.music_source, 'dos-sb')
        menu.click(*trigger)
        self.assertEqual(menu.click(60, y + 5), 'changed')
        self.assertEqual((menu.music_source, menu.dropdown), ('dos-sb', False))

    def test_the_value_and_the_hint_keep_their_width(self):
        # Every character a 9-pixel block (wider than the old 100-pixel limit
        # for "Sound Blaster"); the texts under test in their own colour.
        hint = 'Needs the OPL emulator'
        marked = {'Sound Blaster': (1, 2, 3, 255), hint: (4, 5, 6, 255)}
        font = SimpleNamespace(text=lambda value, color=None: Image.new(
            'RGBA', (9 * len(value), 10), marked.get(value, color)))

        def width(menu, colour):
            pixels = np.asarray(menu.draw(Image.new('RGBA', (512, 384), 'black'), font))
            return int((pixels == colour).all(axis=2).any(axis=0).sum())

        menu = GameMenu(page='sound', music_source='dos-sb', music_sources=('mac', 'dos-sb'))
        self.assertEqual(width(menu, marked['Sound Blaster']), 117)
        menu.focus = self.source_row(menu)
        menu.key('Return')
        self.assertEqual(width(menu, marked[hint]), 0)
        menu = GameMenu(page='sound')
        menu.focus = self.source_row(menu)
        self.assertEqual(width(menu, marked[hint]), 0)
        menu.key('Return')
        self.assertEqual(width(menu, marked[hint]), 0)
        menu.key('Down')
        pixels = np.asarray(menu.draw(Image.new('RGBA', (512, 384), 'black'), font))
        ys, xs = np.nonzero((pixels == marked[hint]).all(axis=2))
        self.assertEqual(int(xs.max() - xs.min() + 1), 9 * len(hint))
        # The compact list leaves the full hint beside Playback, clear of the field.
        left, top, _, _ = menu.soundtrack_option_rect(1)
        row_left, row_top, _, _ = menu.row_rect(menu.focus)
        self.assertGreater(int(xs.min()), row_left + 2 + 9 * len('Playback'))
        self.assertLess(int(xs.max()), menu.VALUE_RIGHT)
        self.assertTrue(row_top - menu.HEADING_HEIGHT < ys.min() <= ys.max() < row_top)
        mac_left, mac_top, _, _ = menu.soundtrack_option_rect(0)
        menu.hover(mac_left + 10, mac_top + 5)
        self.assertEqual(width(menu, marked[hint]), 0)
        menu.hover(left + 10, top + 5)
        self.assertEqual(width(menu, marked[hint]), 9 * len(hint))
        menu.key('Escape')
        self.assertEqual(width(menu, marked[hint]), 0)

    def test_only_sound_blaster_is_dimmed_without_dos_music(self):
        from pop2.menu_theme import c

        font = Mock()
        font.text.side_effect = lambda value, color: Image.new('RGBA', (9 * len(value), 10), color)
        menu = GameMenu(page='sound')
        menu.focus = self.source_row(menu)
        menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
        font.text.assert_any_call('Macintosh', c('#eeeeee'))
        self.assertFalse(any(args[0] == 'Sound Blaster' for args, _ in font.text.call_args_list))
        menu.key('Return')
        menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
        font.text.assert_any_call('Sound Blaster', c('#999999'))
        self.assertNotIn(call('Macintosh', c('#999999')), font.text.call_args_list)

    @unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'The game files are not imported')
    def test_no_options_text_is_squeezed_in_the_game_s_font(self):
        from pop2.game_session import GameResources
        from pop2.game_ui import MacintoshFont

        game_font = MacintoshFont(GameResources.load().prince['NFNT'][23331]['data'], plain_percent=True)

        def refuse_squeezing(value, color=None):
            glyphs = game_font.text(value, color)
            glyphs.resize = lambda *_args, **_kwargs: self.fail(f'{value!r} squeezed')
            return glyphs

        font = SimpleNamespace(text=refuse_squeezing, glyphs=game_font.glyphs)
        for page in ('options', 'sound'):
            for sources in (('mac', 'dos-sb'), ('mac',)):
                menu = GameMenu(page=page, music_source=sources[-1], music_sources=sources,
                                master_volume=7, music_volume=0)
                menu.focus = self.source_row(menu) if page == 'sound' else 0
                menu.draw(Image.new('RGBA', (512, 384), 'black'), font)
                if page == 'sound':
                    menu.key('Return')
                    menu.draw(Image.new('RGBA', (512, 384), 'black'), font)


DOS_GAME = os.environ.get('POP2_DOS_GAME')


@unittest.skipUnless(DOS_GAME and opl.available(), 'Set POP2_DOS_GAME to the DOS game folder or CD image')
class RealFilesTests(unittest.TestCase):
    def test_rooftop_song(self):
        game = dos_audio.open_dos_game(DOS_GAME)
        songs = dos_audio.songs(dos_audio.dat_resources(game.read('MIDISND.DAT')))
        self.assertEqual(dos_audio.track_name(songs[10246]), 'roofa')
        driver, presets = dos_audio.fm_files(game)
        rendered = dos_audio.render_song(songs[10246], driver, presets)
        # 235 BPM in the file, read as 0x0357e5 microseconds a beat.
        self.assertEqual(rendered.duration, 5049 / 240)
        self.assertGreater(int(np.abs(rendered.pcm).max()), 1000)

    def test_every_note_gets_its_attack(self):
        # The bridge fight's song (cue 119) releases a voice and keys it again
        # within one interrupt 407 times. All at one instant, the chip never
        # saw those voices released and the new notes had no attack.
        game = dos_audio.open_dos_game(DOS_GAME)
        songs = dos_audio.songs(dos_audio.dat_resources(game.read('MIDISND.DAT')))
        self.assertEqual(dos_audio.track_name(songs[10064]), 'brgfight')
        received = []

        def render(writes, frames, _rate):
            received.extend(writes)
            return np.zeros((frames, 2), np.int16)

        with patch.object(opl, 'render', render):
            dos_audio.render_song(songs[10064], *dos_audio.fm_files(game))
        # The chip sees each voice's key as the last write before a frame left
        # it: a voice on, then released and keyed again before the next frame,
        # was never seen released.
        seen, unseen, notes = [False] * 9, 0, 0
        frames = {}
        for frame, register, value in received:
            if 0xb0 <= register <= 0xb8:
                frames.setdefault(frame, []).append((register - 0xb0, bool(value & 0x20)))
        for frame in sorted(frames):
            keys = {}
            for voice, on in frames[frame]:
                keys.setdefault(voice, []).append(on)
            for voice, states in keys.items():
                notes += states.count(True)
                if seen[voice] and False in states and True in states[states.index(False):]:
                    unseen += 1
                seen[voice] = states[-1]
        self.assertGreater(notes, 1000)
        self.assertEqual(unseen, 0)


if __name__ == '__main__':
    unittest.main()
