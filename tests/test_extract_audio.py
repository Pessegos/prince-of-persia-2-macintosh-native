import io
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch
import wave

import mido
import numpy as np

from tools.extract_audio import (
    audio_tables, extract_audio, render_midi, DESERT_SONGS, LEVEL_ONE_SONGS,
    CAVERN_SONGS, LATE_CAVERN_SONGS, TEMPLE_SONGS, FINAL_SONGS, RENDERER_NAME,
)
from pop2.audio_formats import Sample


class AudioTableTests(unittest.TestCase):
    def test_death_table_includes_the_final_level_method(self):
        data = bytearray(0x5000)
        struct.pack_into(">3h", data, len(data) - 0x4396 + 2 * 16, 250, 263, 294)
        with patch("tools.extract_audio.expand_a5_data", return_value=bytes(data)):
            manifest = audio_tables({})
        self.assertEqual(len(manifest["death_cues"]), 18)
        self.assertEqual(manifest["death_cues"][16:], [250, 263])

    def test_import_prepares_gameplay_and_temple_songs_from_original_midi(self):
        songs = (LEVEL_ONE_SONGS + DESERT_SONGS + CAVERN_SONGS + LATE_CAVERN_SONGS + TEMPLE_SONGS
                 + FINAL_SONGS)
        effects = (7, 8, 9, 10, 11, 12, 13, 14, 17, 30, 31, 34, 35, 36, 294, 295, 296)
        manifest = {'schema': 1, 'cues': {
            str(cue): {'kind': 'midi' if cue in songs else 'pcm'}
            for cue in songs + effects}}
        midi = io.BytesIO()
        sequence = mido.MidiFile()
        sequence.tracks.append(mido.MidiTrack([mido.MetaMessage('end_of_track')]))
        sequence.save(file=midi)
        archives = {'MIDISnd.dat': {'MIDI': {9752 + cue: midi.getvalue() for cue in songs}},
                    'DigiSnd.dat': {'snd ': {9752 + cue: b'pcm' for cue in effects}}}
        level = bytes(0x49ca)
        with (tempfile.TemporaryDirectory() as directory,
              patch('tools.extract_audio.parse_resource_fork', side_effect=[{}, {'LEVL': {2000: {'data': level}}}]),
              patch('tools.extract_audio.audio_tables', return_value=manifest),
              patch('tools.extract_audio.instrument_bank'),
              patch('tools.extract_audio.get_data_fork', side_effect=lambda _image, name: name),
              patch('tools.extract_audio.mohawk_resources', side_effect=archives.__getitem__),
              patch('tools.extract_audio.digitized_sound', return_value=Sample(
                  b'\x80' * 8, 22050, loop_start=2, loop_end=7, loop_count=65535)),
              patch('tools.extract_audio.render_midi', return_value=1.0) as render):
            result = extract_audio(b'image', b'program', b'prince', directory)
            with wave.open(str(Path(directory, 'cue-17.wav'))) as reader:
                self.assertEqual(reader.readframes(8), bytes(16))
            self.assertEqual(result['cues']['17']['loop'],
                             dict(rate=22050, start=2, end=7, count=65535))
        for cue in DESERT_SONGS + CAVERN_SONGS + LATE_CAVERN_SONGS + TEMPLE_SONGS + FINAL_SONGS:
            self.assertEqual(result['cues'][str(cue)].get('file'), f'cue-{cue}.wav')
            self.assertIn(f'cue-{cue}.mid', [call.args[1] for call in render.call_args_list])

    def test_rooftop_pool_has_one_group_not_three_adjacent_tables(self):
        data = bytearray(0x5000)
        base = len(data)
        for cue in range(301):
            struct.pack_into(">4h", data, base - 0x40a0 + cue * 8, 0, 0, 0, -1)
        struct.pack_into(">4h", data, base - 0x40a0 + 40 * 8, 0, 1, 0, 0)
        struct.pack_into(">i", data, base - 0x40fe + 5 * 4, -0x4126)
        struct.pack_into(">i", data, base - 0x40e2 + 5 * 4, -0x4124)
        struct.pack_into(">3h", data, base - 0x4126, 40, 3, 73)
        struct.pack_into(">h", data, base - 0x40c6 + 5 * 2, -1)
        with patch("tools.extract_audio.expand_a5_data", return_value=bytes(data)):
            manifest = audio_tables({})
        self.assertEqual(manifest["ambient"][5],
                         {"starts": [40], "counts": [3], "combat_group": -1})
        self.assertEqual(manifest["cues"],
                         {"40": {"mode": 0, "priority": 1, "kind": "midi"}})


class MidiRenderingTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.synth = self.directory / "synth"
        self.synth.mkdir()
        (self.synth / RENDERER_NAME).touch(mode=0o755)
        song = mido.MidiFile(ticks_per_beat=96)
        song.tracks.append(mido.MidiTrack([
            mido.MetaMessage("set_tempo", tempo=666667),
            mido.Message("program_change", program=12),
            mido.Message("note_on", note=60, velocity=83, time=1),
            mido.Message("note_off", note=60, time=95),
            mido.MetaMessage("set_tempo", tempo=600001),
            mido.Message("note_on", note=64, velocity=91, time=7),
            mido.Message("note_off", note=64, time=89),
        ]))
        song.save(self.directory / "original.mid")
        self.samples = np.array((0, 1, -1, 0.125), dtype="<f4")

    def synthesize(self, arguments, **kwargs):
        self.assertEqual(kwargs["cwd"], self.directory)
        synth_path = Path(kwargs["env"]["PATH"].split(os.pathsep)[0])
        self.assertTrue(synth_path.samefile(self.synth))
        self.assertNotIn("--silent", arguments)
        payload = self.samples.tobytes()
        fmt = struct.pack("<HHIIHH", 3, 2, 48000, 384000, 8, 32)
        # Reproduce upstream's doubled length fields, not its actual payload.
        data = b"RIFF" + struct.pack("<I", 36 + len(payload) * 2) + b"WAVE"
        data += b"fmt " + struct.pack("<I", 16) + fmt
        data += b"data" + struct.pack("<I", len(payload) * 2) + payload
        (self.directory / "synthesis.wav").write_bytes(data)
        return Mock(returncode=0)

    def render(self):
        with patch("tools.extract_audio.subprocess.run", side_effect=self.synthesize):
            return render_midi(self.directory, "original.mid", "song.wav", self.synth)

    def test_midi_retiming_preserves_absolute_events_and_velocities(self):
        self.render()

        def events(path):
            elapsed, result = 0, []
            for message in mido.MidiFile(path):
                elapsed += message.time
                if not message.is_meta:
                    result.append((elapsed, message.copy(time=0)))
            return result

        original = events(self.directory / "original.mid")
        playback = events(self.directory / "playback.mid")
        self.assertEqual(len(original), len(playback))
        for (before, source), (after, result) in zip(original, playback):
            self.assertEqual(source, result)
            self.assertLessEqual(abs(before - after), 0.0005)

    def test_actual_float_payload_becomes_pcm_without_clipping_or_normalization(self):
        duration = self.render()
        with wave.open(str(self.directory / "song.wav")) as reader:
            self.assertEqual(reader.getparams()[:4], (2, 2, 48000, 2))
            actual = np.frombuffer(reader.readframes(2), dtype="<i2")
            np.testing.assert_array_equal(actual, (0, 8191, -8191, 1024))
        self.assertEqual(duration, 2 / 48000)
        self.assertFalse((self.directory / "synthesis.wav").exists())

    def test_nonfinite_or_unexpected_levels_are_rejected_before_pcm_conversion(self):
        for value in (float("nan"), float("inf"), 4.1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.samples[0] = value
                self.render()
        self.assertFalse((self.directory / "song.wav").exists())

    def test_missing_renderer_and_timeout_have_actionable_errors(self):
        with self.assertRaisesRegex(ValueError, "bundled MIDI renderer"):
            render_midi(self.directory, "original.mid", "song.wav", self.directory)
        with (patch("tools.extract_audio.subprocess.run",
                    side_effect=subprocess.TimeoutExpired("smssynth", 120)),
              self.assertRaisesRegex(ValueError, "timed out")):
            render_midi(self.directory, "original.mid", "song.wav", self.synth)
