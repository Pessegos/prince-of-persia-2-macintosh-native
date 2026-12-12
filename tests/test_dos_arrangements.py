"""The port's DOS arrangements of RoofC and RoofD (synthetic songs),
and with POP2_DOS_GAME and the imported Macintosh audio the real ones."""

import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import mido

from pop2 import dos_arrangements, dos_audio, opl
from pop2.audio import DOS_SB_MUSIC
from pop2.dos_arrangements import rooftop, track_events
from pop2.paths import ASSET_DIR
from tests.test_dos_audio import PRESETS, dat, number, song, stub_driver


def dos_song(name, events, end):
    """A DOS song named `name` of (tick, bytes) events, ending at `end`."""
    timed, now = [(0, b'\xff\x03' + number(len(name)) + name.encode())], 0
    for tick, data in [*events, (end, b'\xb3\x07\x64')]:
        timed.append((tick - now, data))
        now = tick
    return song(timed)


def mac_song(name, parts):
    """A Macintosh song (format 1, 480 ticks to the beat): {(channel, program):
    [(start, pitch, velocity, length)]}, each part on its own track."""
    midi = mido.MidiFile(type=1, ticks_per_beat=480)
    midi.tracks.append(mido.MidiTrack([mido.MetaMessage('track_name', name=name)]))
    for (channel, program), notes in parts.items():
        timed = [(0, mido.Message('program_change', channel=channel, program=program))]
        for start, pitch, velocity, length in notes:
            timed += [(start, mido.Message('note_on', channel=channel, note=pitch, velocity=velocity)),
                      (start + length, mido.Message('note_off', channel=channel, note=pitch, velocity=64))]
        track, now = mido.MidiTrack(), 0
        for tick, message in sorted(timed, key=lambda item: item[0]):
            track.append(message.copy(time=tick - now))
            now = tick
        midi.tracks.append(track)
    data = io.BytesIO()
    midi.save(file=data)
    return data.getvalue()


def events_of(song_bytes):
    return track_events(dos_audio.midi_tracks(song_bytes)[2][0])


def notes_of(song_bytes):
    """{(start, stop, channel, pitch, velocity)} of a DOS song."""
    sounding, notes = {}, set()
    for tick, raw in events_of(song_bytes):
        if raw[0] < 0xf0 and raw[0] & 0xf0 in (0x80, 0x90):
            key = raw[0] & 0x0f, raw[1]
            if raw[0] & 0xf0 == 0x90 and raw[2]:
                sounding[key] = tick, raw[2]
            else:
                start, velocity = sounding.pop(key)
                notes.add((start, tick, *key, velocity))
    return notes


def is_note(raw, channels=range(16)):
    return raw[0] < 0xf0 and raw[0] & 0xf0 in (0x80, 0x90) and raw[0] & 0x0f in channels


def other_calls(performance, channels=(1, 2)):
    """The sequencer's calls but the notes of `channels`."""
    return [(time, call) for time, call in performance.calls
            if not (call[0] == 'channel' and call[1] in (0x80, 0x90) and call[2] in channels)]


TEMPO = b'\xff\x51\x03\x03\xe5\x57'


def roof_dos():
    """A DOS rooftop song: its melody on channels 1 and 2, other parts on 3 and 10."""
    return dos_song('RoofC.mff', [
        (0, TEMPO), (0, b'\xc1\x00'), (0, b'\xc2\x00'), (0, bytes.fromhex('f007000034210109f7')),
        (0, b'\x91\x3c\x50'), (0, b'\x93\x30\x40'), (200, b'\x81\x3c\x40'), (240, b'\x92\x40\x50'),
        (400, b'\x82\x40\x40'), (480, b'\x9a\x24\x60'), (720, b'\x8a\x24\x40'), (960, b'\x83\x30\x40')], 1920)


def roof_mac(parts=None):
    return mac_song('RoofC.mmf', parts or {
        (0, 0): [(0, 72, 100, 120), (125, 74, 50, 100), (480, 60, 80, 200), (480, 72, 80, 200),
                 (1000, 76, 70, 300), (1900, 79, 60, 100), (2000, 77, 40, 100)],
        (1, 7): [(240, 84, 90, 100)],
        (2, 3): [(0, 40, 100, 960)]})


class RooftopTests(unittest.TestCase):
    def setUp(self):
        self.dos, self.mac = roof_dos(), roof_mac()

    def test_the_macintosh_melody_in_the_dos_style(self):
        arranged = rooftop(self.dos, self.mac)
        # The loudest lead note (100) reaches 120 before the mean (about 67)
        # reaches 86: every velocity times 1.2.
        lead = {(0, 108, 72, 120), (0, 108, 84, 120),             # 0.9 of the gap to the next onset
                (120, 336, 74, 60), (120, 336, 86, 60),           # 125 is on the sixteenth; 216 at most
                (480, 696, 60, 96), (480, 696, 72, 96),           # already in octaves: as it is
                (1000, 1216, 76, 84), (1000, 1216, 88, 84),       # 40 ticks off the grid: where it is
                (1900, 1920, 79, 72), (1900, 1920, 91, 72)}       # cut at the end; the note after it left out
        # Program 7's octave above would pass 92: an octave down.
        second = {(240, 456, 72, 108), (240, 456, 84, 108)}
        expected = ({(start, stop, 1, pitch, velocity) for start, stop, pitch, velocity in lead}
                    | {(start, stop, 2, pitch, velocity) for start, stop, pitch, velocity in second})
        notes = notes_of(arranged)
        self.assertEqual({note for note in notes if note[2] in (1, 2)}, expected)
        # Everything else as it was, in its order; the end where it was.
        self.assertEqual([event for event in events_of(arranged) if not is_note(event[1], (1, 2))],
                         [event for event in events_of(self.dos) if not is_note(event[1], (1, 2))])
        self.assertIn((0, TEMPO), events_of(arranged))
        self.assertEqual(events_of(arranged)[-1][0], 1920)
        # The sequencer plays it: same length, the other parts' calls unchanged.
        before, after = dos_audio.perform(self.dos), dos_audio.perform(arranged)
        self.assertEqual(after.end, before.end)
        self.assertEqual(other_calls(after), other_calls(before))

    def test_what_it_cannot_arrange(self):
        with self.assertRaises(ValueError):           # no lead
            rooftop(self.dos, roof_mac({(1, 7): [(240, 84, 90, 100)]}))
        with self.assertRaises(ValueError):           # not a format 0 song
            rooftop(song([], tracks=[b'\0\xff\x2f\0'] * 2), self.mac)

    def test_the_killhead_stays_the_dos_one(self):
        # The user chose the DOS killhead (snakkill's notes) over an
        # arrangement of the Macintosh KillHead (cue 137), 2026-12-12.
        self.assertEqual(set(dos_arrangements.ARRANGEMENTS), {10248, 10249})
        self.assertIsNone(dos_arrangements.arranged(10147, self.dos, self.mac))


@unittest.skipUnless(opl.available(), 'The OPL emulator is not built (python -m tools.build_opl)')
class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.dos, self.mac = roof_dos(), roof_mac()

    def prepare(self, mac):
        from tools.extract_dos_audio import extract_dos_audio

        files = {'MIDISND.DAT': dat({('snd', 10248): b'\2' + self.dos}),
                 'SNDDRVRS/MSB_PRO.DRV': stub_driver(), 'SNDDRVRS/PRESET33.DEF': PRESETS}
        rendered, said = [], []
        render_song = dos_audio.render_song

        def recording(song_bytes, *args):
            rendered.append(song_bytes)
            return render_song(song_bytes, *args)

        with tempfile.TemporaryDirectory() as folder:
            audio = Path(folder, 'audio')
            audio.mkdir()
            (audio / 'cue-42.mid').write_bytes(mac)
            manifest = {'schema': 1, 'cues': {'42': {'kind': 'midi', 'file': 'cue-42.wav'}}}
            (audio / 'manifest.json').write_text(json.dumps(manifest), encoding='ascii')
            game = dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, 'test')
            with patch.object(dos_audio, 'render_song', recording), contextlib.redirect_stdout(io.StringIO()):
                result = extract_dos_audio(game, audio, workers=1, progress=said.append)
            saved = json.loads((audio / DOS_SB_MUSIC / 'manifest.json').read_text(encoding='ascii'))
        self.assertEqual(saved['cues'], result['cues'])
        return result['cues']['42'], rendered, said

    def test_the_arrangement_is_what_is_rendered(self):
        entry, rendered, _said = self.prepare(self.mac)
        self.assertEqual(rendered, [rooftop(self.dos, self.mac)])
        self.assertTrue(entry['port_arrangement'])
        self.assertEqual(entry['dos_resource'], 'MIDISND.DAT 10248')

    def test_a_song_it_cannot_arrange_stays_the_dos_one(self):
        entry, rendered, said = self.prepare(roof_mac({(1, 7): [(240, 84, 90, 100)]}))
        self.assertEqual(rendered, [self.dos])
        self.assertNotIn('port_arrangement', entry)
        self.assertTrue(any(text.startswith('Kept the DOS song MIDISND.DAT 10248') for text in said))


DOS_GAME = os.environ.get('POP2_DOS_GAME')


@unittest.skipUnless(DOS_GAME, 'Set POP2_DOS_GAME to the DOS game folder or CD image')
@unittest.skipUnless((ASSET_DIR / 'audio' / 'cue-137.mid').is_file(), 'The game files are not imported')
class RealFilesTests(unittest.TestCase):
    # The arrangements the user chose (2026-12-12), from the DOS release's
    # MIDISND.DAT and the imported Macintosh songs (their resources as they are).
    ARRANGED = {10248: '96c330d0333f09a95c652dca20c23a9c53d20676d1d06f2a4fc3780054fbc3b0',
                10249: '022e3cdd744e978835deb18998b2783caf8d8c4f2fd2f117627fd075592b3281'}

    @classmethod
    def setUpClass(cls):
        game = dos_audio.open_dos_game(DOS_GAME)
        cls.songs = dos_audio.songs(dos_audio.dat_resources(game.read('MIDISND.DAT')))
        cls.mac = {resource_id: (ASSET_DIR / 'audio' / f'cue-{cue}.mid').read_bytes()
                   for resource_id, (cue, _arrangement) in dos_arrangements.ARRANGEMENTS.items()}

    def test_the_arrangements(self):
        for resource_id, digest in self.ARRANGED.items():
            arranged = dos_arrangements.arranged(resource_id, self.songs[resource_id], self.mac[resource_id])
            self.assertEqual(hashlib.sha256(arranged).hexdigest(), digest, resource_id)

    def test_the_rooftops_play_the_macintosh_melodies_over_the_dos_parts(self):
        def melody(notes):
            return sorted({(start, pitch % 12) for start, pitch in notes})

        for resource_id, name in ((10248, 'roofc'), (10249, 'roofd')):
            original = self.songs[resource_id]
            arranged = dos_arrangements.arranged(resource_id, original, self.mac[resource_id])
            self.assertEqual(dos_audio.track_name(arranged), name)
            ons = [(tick, program, message) for tick, program, message
                   in dos_arrangements._mac_messages(self.mac[resource_id])
                   if program in (0, 7) and message.type == 'note_on' and message.velocity]
            for program, channel in ((0, 1), (7, 2)):
                mac_notes = [(round(tick / 120) * 120 if abs(tick - round(tick / 120) * 120) <= 10 else tick,
                              message.note) for tick, part, message in ons if part == program]
                dos_notes = [(start, pitch) for start, _stop, part, pitch, _velocity in notes_of(arranged)
                             if part == channel]
                self.assertEqual(melody(dos_notes), melody(mac_notes), (name, program))
            before, after = dos_audio.perform(original), dos_audio.perform(arranged)
            self.assertEqual((after.end, after.markers), (before.end, before.markers))
            self.assertEqual(other_calls(after), other_calls(before))


if __name__ == '__main__':
    unittest.main()
