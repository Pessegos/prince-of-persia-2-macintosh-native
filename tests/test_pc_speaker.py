"""The DOS release's PC speaker version: its sounds as PRINCE.EXE plays them
(synthetic IBMSND.DAT resources), its preparation, and the engine playing
songs and effects on one speaker. With POP2_DOS_GAME (the DOS game) and the
imported audio, the table of the effects' DOS sounds is checked against
their samples."""

import gc
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, patch
import wave
import weakref

import numpy as np

from pop2 import dos_audio, pc_speaker
from pop2.audio import DOS_SPEAKER_MUSIC, MUSIC_SOURCES, AudioEngine, MixerPlayback, speaker_effects
from pop2.audio_formats import Sample
from pop2.dos_music_preparation import RENDERINGS, dos_game_versions, updatable_versions
from pop2.paths import ASSET_DIR
from tests.test_dos_audio import dat, number, song


def speaker_sound(*entries, rate=72, loops=False):
    """An IBMSND.DAT resource: its kind byte, rate and (word, byte) entries,
    then the end."""
    return (bytes([pc_speaker.LOOPS if loops else 0]) + rate.to_bytes(2, 'little')
            + b''.join(word.to_bytes(2, 'little') + bytes([byte]) for word, byte in entries) + b'\x12\x00')


STUB = speaker_sound(rate=0)


class ReadTests(unittest.TestCase):
    def test_entries_up_to_the_end(self):
        sound = pc_speaker.read(speaker_sound((440, 36), (2, ord('a')), (0, 0), rate=72, loops=True))
        self.assertEqual((sound.loops, sound.rate, sound.ended), (True, 72, True))
        self.assertEqual(sound.entries, [(440, 36), (2, ord('a')), (0, 0)])
        self.assertTrue(sound.sounding)

    def test_most_songs_are_only_their_end(self):
        sound = pc_speaker.read(STUB)
        self.assertEqual((sound.entries, sound.ended, sound.sounding), ([], True, False))
        # A cue point and a rest play no note either.
        self.assertFalse(pc_speaker.read(speaker_sound((2, ord('a')), (0, 10))).sounding)

    def test_any_word_from_three_to_eighteen_ends_it(self):
        resource = speaker_sound((440, 1))[:-2] + b'\x03\x00' + (880).to_bytes(2, 'little') + b'\x01'
        self.assertEqual(pc_speaker.read(resource).entries, [(440, 1)])

    def test_a_cut_resource_and_other_kinds(self):
        self.assertFalse(pc_speaker.read(speaker_sound((440, 1))[:-2]).ended)
        with self.assertRaises(ValueError):
            pc_speaker.read(b'\x02' + speaker_sound((440, 1))[1:])    # a MIDI song's kind
        with self.assertRaises(ValueError):
            pc_speaker.read(b'\x00\x48')


class TimelineTests(unittest.TestCase):
    def test_the_timer_rate(self):
        self.assertEqual(pc_speaker.tick_divisor(72), 0x1234DC // 72)
        self.assertEqual(pc_speaker.tick_divisor(300), 0x1234DC // 300)
        # What the clock's own 18.2 a second covers leaves the timer alone.
        self.assertEqual(pc_speaker.tick_divisor(18), 0x10000)
        self.assertEqual(pc_speaker.tick_divisor(0), 0x10000)

    def test_each_entry_lasts_its_byte_and_the_first_plays_at_once(self):
        line = pc_speaker.timeline(pc_speaker.read(speaker_sound((440, 36), (0, 10), (880, 0))))
        self.assertEqual(line.ticks, 36 + 10 + 256)            # 0 is 256
        self.assertEqual(line.events, [
            (0, 'on', 0), (0, 'count', 0x1234DC // 440), (36, 'off', 0),
            (46, 'on', 0), (46, 'count', 0x1234DC // 880), (302, 'off', 0)])
        self.assertAlmostEqual(line.duration, 302 * (0x1234DC // 72) / pc_speaker.PIT_HZ)

    def test_cue_points_and_the_vibrato_take_no_time(self):
        line = pc_speaker.timeline(pc_speaker.read(
            speaker_sound((440, 36), (2, ord('a')), (1, 0), (2, ord('b')), (523, 18))))
        self.assertEqual(line.ticks, 54)
        self.assertEqual(line.cues, [(36, ord('a')), (36, ord('b'))])

    def test_the_vibrato_sweeps_the_note_by_a_64th(self):
        divisor = 0x1234DC // 440
        line = pc_speaker.timeline(pc_speaker.read(speaker_sound((1, 3), (440, 120))))
        counts = [value for _tick, kind, value in line.events if kind == 'count']
        self.assertEqual(counts[0], divisor)
        self.assertGreater(len(set(counts)), 4)
        # 0x14b51: up for 2 interrupts, then down and up for 6 each, by a
        # 128th of the divisor in 3: a 64th from top to bottom.
        self.assertEqual((max(counts) - divisor, divisor - min(counts)), (2 * 7, 4 * 7))
        # A triangle of 4 x 3 interrupts: the same divisor every 12.
        by_tick = {}
        for tick, kind, value in line.events:
            if kind == 'count':
                by_tick[tick] = value
        ticks = sorted(by_tick)
        values = [by_tick[max(t for t in ticks if t <= tick)] for tick in range(1, 100)]
        self.assertEqual(values[12:84], values[24:96])

    def test_a_vibrato_too_small_for_a_low_note_overflows_as_on_the_pc(self):
        with self.assertRaises(ValueError):
            pc_speaker.timeline(pc_speaker.read(speaker_sound((1, 1), (19, 10))))


    def test_a_loop_starts_again_in_the_interrupt_that_reads_its_end(self):
        sound = pc_speaker.read(speaker_sound((1000, 3), (0, 2), rate=100, loops=True))
        line = pc_speaker.timeline(sound, passes=2)
        self.assertEqual(line.ticks, 10)
        self.assertEqual([(tick, kind) for tick, kind, _value in line.events],
                         [(0, 'on'), (0, 'count'), (3, 'off'), (5, 'on'), (5, 'count'), (8, 'off'), (10, 'off')])


# The gates' rumble (IBMSND.DAT 10007): its last note runs on into the next
# pass, so each pass starts at another point of the square wave.
GATE_RUMBLE = speaker_sound((39, 1), (38, 2), (37, 4), (36, 7), (35, 11), (34, 16), (33, 22), (32, 29), (31, 37),
                            loops=True)


class EdgeTests(unittest.TestCase):
    def test_the_square_wave_of_a_note(self):
        line = pc_speaker.timeline(pc_speaker.read(speaker_sound((1000, 100), rate=100)))
        changes = pc_speaker.edges(line)
        count = 0x1234DC // 1000
        self.assertEqual(changes[0], (0, 1))                       # on, high
        rises = [clock for clock, value in changes if value == 1]
        self.assertEqual(set(np.diff(rises[:-1])), {count})
        halves = set(np.diff([clock for clock, _value in changes[:-1]]))
        self.assertEqual(halves, {(count + 1) // 2, count // 2})
        self.assertEqual(changes[-1][1], 0)
        self.assertAlmostEqual(len(rises) / line.duration, pc_speaker.PIT_HZ / count, delta=2)

    def test_a_new_note_takes_over_at_the_end_of_a_half_cycle(self):
        line = pc_speaker.timeline(pc_speaker.read(speaker_sound((1000, 5), (500, 5), rate=100)))
        first, second = 0x1234DC // 1000, 0x1234DC // 500
        allowed = {(first + 1) // 2, first // 2, (second + 1) // 2, second // 2}
        gaps = set(np.diff([clock for clock, _value in pc_speaker.edges(line)[:-1]]))
        self.assertLessEqual(gaps, allowed)
        self.assertIn(second // 2, gaps)

    def test_silence_between_notes(self):
        line = pc_speaker.timeline(pc_speaker.read(speaker_sound((1000, 5), (0, 5), (1000, 5), rate=100)))
        changes = pc_speaker.edges(line)
        tick = line.tick_clocks
        during_rest = [value for clock, value in changes if 5 * tick < clock < 10 * tick]
        self.assertEqual(during_rest, [])
        # Off at the rest; on and high again at the next note.
        self.assertIn((10 * tick, 1), changes)
        self.assertEqual([value for clock, value in changes if clock == 5 * tick][-1:], [0])


class RenderTests(unittest.TestCase):
    def test_direct_step_lookup_is_identical_to_linear_interpolation(self):
        rng = np.random.default_rng(42)
        taps = pc_speaker.STEP_TAPS
        distances = np.linspace(-taps, taps, 10001)
        between = rng.uniform(-taps, taps, (3000, 2 * taps))
        for rate in (44100, 48000):
            grid, step = pc_speaker._band_limited_step(rate)
            np.testing.assert_array_equal(pc_speaker._smooth_step(grid, rate), step)
            for samples in (distances, between):
                # Search the actual grid independently of the direct index.
                # np.interp can fuse the multiply and add on Apple silicon,
                # rounding once. The direct lookup rounds each operation.
                left = np.searchsorted(grid, samples, side='right') - 1
                right = np.minimum(left + 1, len(grid) - 1)
                width = grid[1] - grid[0]
                weight = (samples - grid[left]) / width
                expected = step[left] + weight * (step[right] - step[left])
                np.testing.assert_array_equal(pc_speaker._smooth_step(samples, rate), expected)

    def test_speaker_pcm_matches_the_original_interpolator(self):
        def interpolate(distance, rate):
            grid, step = pc_speaker._band_limited_step(rate)
            return np.interp(distance, grid, step)

        melody = speaker_sound((440, 16), (0, 4), (523, 12), (1047, 6))
        for rate in (44100, 48000):
            for sound, repeat in ((melody, False), (GATE_RUMBLE, True)):
                with self.subTest(rate=rate, repeated=repeat):
                    with patch.object(pc_speaker, '_smooth_step', interpolate):
                        original = pc_speaker.render(sound, rate, repeated=repeat)
                    direct = pc_speaker.render(sound, rate, repeated=repeat)
                    np.testing.assert_array_equal(direct.pcm, original.pcm)

    def test_one_channel_at_the_level_asked_for(self):
        rendered = pc_speaker.render(speaker_sound((1000, 100), rate=100), level=pc_speaker.EFFECT_LEVEL)
        self.assertEqual(rendered.pcm.dtype, np.int16)
        self.assertEqual(rendered.pcm.shape[1], 1)
        seconds = 100 * (0x1234DC // 100) / pc_speaker.PIT_HZ
        self.assertAlmostEqual(rendered.duration, seconds)
        self.assertEqual(len(rendered.pcm), round((seconds + pc_speaker.TAIL_SECONDS) * pc_speaker.SAMPLE_RATE))
        middle = rendered.pcm[len(rendered.pcm) // 4:len(rendered.pcm) // 2, 0].astype(float)
        # A square wave swinging the level each way, centred by the cone.
        rms = np.sqrt(np.mean(middle ** 2))
        self.assertAlmostEqual(rms / (pc_speaker.EFFECT_LEVEL * 32767), 1.0, delta=0.12)
        self.assertLess(abs(middle.mean()), 0.02 * pc_speaker.EFFECT_LEVEL * 32767)
        spectrum = np.abs(np.fft.rfft(middle))
        peak = np.argmax(spectrum) * pc_speaker.SAMPLE_RATE / len(middle)
        self.assertAlmostEqual(peak, pc_speaker.PIT_HZ / (0x1234DC // 1000), delta=5)
        # The speaker comes to rest after the end.
        self.assertLess(np.abs(rendered.pcm[-50:]).max(), 0.05 * pc_speaker.EFFECT_LEVEL * 32767)

    def test_cue_points_loops_and_silence(self):
        rendered = pc_speaker.render(speaker_sound((440, 36), (2, ord('a')), (523, 36), loops=True))
        self.assertEqual(rendered.cues, {'a': 36 * (0x1234DC // 72) / pc_speaker.PIT_HZ})
        self.assertTrue(rendered.loops and rendered.sounding)
        stub = pc_speaker.render(STUB)
        self.assertEqual((stub.duration, stub.sounding), (0.0, False))
        self.assertFalse(stub.pcm.any())

    def test_a_looping_sound_is_one_pass_that_repeats(self):
        resource = speaker_sound((1000, 3), (0, 2), rate=100, loops=True)
        rendered = pc_speaker.render(resource, level=pc_speaker.EFFECT_LEVEL, repeated=True)
        level = pc_speaker.EFFECT_LEVEL * 32767
        # Played once (a song, the splash), it starts from silence and rests.
        once = pc_speaker.render(resource, level=pc_speaker.EFFECT_LEVEL)
        self.assertEqual(len(once.pcm), round((once.duration + pc_speaker.TAIL_SECONDS) * pc_speaker.SAMPLE_RATE))
        # No tail: played again and again it keeps the game's time.
        self.assertEqual(len(rendered.pcm), round(rendered.duration * pc_speaker.SAMPLE_RATE))
        self.assertGreater(np.abs(rendered.pcm[:20]).max(), 0.5 * level)       # on at once
        self.assertLess(np.abs(rendered.pcm[-200:-20]).max(), 0.01 * level)   # at rest before

    def test_a_note_held_over_the_restart_loops_from_a_pass_that_repeats(self):
        sound = pc_speaker.read(GATE_RUMBLE)
        line = pc_speaker.timeline(sound)
        passes = pc_speaker._loop_passes(sound, line)
        kept, after = ([(clock, value) for index, clock, value in passes if index == which][:8] for which in (1, 2))
        # The pass after it starts as it does, within a millisecond...
        self.assertEqual([value for _clock, value in kept], [value for _clock, value in after])
        self.assertLess(max(abs(a - b) for (a, _), (b, _) in zip(kept, after)), pc_speaker.PIT_HZ // 1000)
        # ...where the first pass's next starts at the other half of the wave.
        period = line.ticks * line.tick_clocks
        starts = [next(value for clock, value in pc_speaker.edges(pc_speaker.timeline(sound, passes=3))
                       if clock >= index * period) for index in (1, 2)]
        self.assertNotEqual(starts[0], starts[1])
        self.assertEqual(len(pc_speaker.render(GATE_RUMBLE, repeated=True).pcm),
                         round(line.duration * pc_speaker.SAMPLE_RATE))
        # Played once, its first pass starts from silence.
        self.assertEqual(pc_speaker.render(GATE_RUMBLE).pcm[0, 0], pc_speaker.render(
            speaker_sound((39, 1), (38, 2), (37, 4), (36, 7), (35, 11), (34, 16), (33, 22), (32, 29), (31, 37))).pcm[0, 0])

    def test_no_harmonic_folds_back_as_a_tone(self):
        # Averaging the level over each sample left tones 25 dB down for a
        # high note, and made the ultrasonic ones of the noisy effects whistle.
        level = pc_speaker.EFFECT_LEVEL * 32767
        for frequency, loudest in ((4699, -55), (9000, -55)):
            with self.subTest(frequency=frequency):
                rendered = pc_speaker.render(speaker_sound((frequency, 200), rate=100), level=pc_speaker.EFFECT_LEVEL)
                middle = rendered.pcm[24000:72000, 0].astype(float)
                spectrum = np.abs(np.fft.rfft(middle * np.hanning(len(middle))))
                frequencies = np.fft.rfftfreq(len(middle), 1 / pc_speaker.SAMPLE_RATE)
                note = pc_speaker.PIT_HZ / (0x1234DC // frequency)
                harmonic = np.zeros(len(spectrum), bool)
                for multiple in np.arange(note, pc_speaker.SAMPLE_RATE / 2, note):
                    harmonic |= abs(frequencies - multiple) < 8
                other = spectrum[(frequencies < 16000) & ~harmonic].max() / spectrum.max()
                self.assertLess(20 * np.log10(other), loudest)
        ultrasonic = pc_speaker.render(speaker_sound((65526, 200), rate=100), level=pc_speaker.EFFECT_LEVEL)
        self.assertLess(np.abs(ultrasonic.pcm[4800:-4800]).max(), 0.01 * level)

    def test_songs_softer_than_effects(self):
        resource = speaker_sound((1000, 100), rate=100)
        song_peak = np.abs(pc_speaker.render(resource).pcm).max()
        effect_peak = np.abs(pc_speaker.render(resource, level=pc_speaker.EFFECT_LEVEL).pcm).max()
        self.assertAlmostEqual(song_peak / effect_peak, pc_speaker.SONG_LEVEL / pc_speaker.EFFECT_LEVEL, delta=0.01)


def named(name, events, division=480):
    return song([(0, b'\xff\x03' + number(len(name)) + name.encode()), *events], division)


class PreparationTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.audio = Path(self.folder.name, 'audio')
        self.audio.mkdir()
        # Two DOS songs of 2 beats at 120 a minute: one the speaker plays
        # (with its cue point 'a' half way), one it leaves silent.
        roof = named('RoofA.mff', [(0, b'\x90\x3c\x40'), (480, b'\xff\x07\x01a'), (480, b'\x80\x3c\0')])
        tower = named('Tower.mff', [(0, b'\x90\x3c\x40'), (960, b'\x80\x3c\0')])
        # Two cutscene songs: the speaker has its own of each, one under
        # another name on the Macintosh.
        opening = named('Opening1.mff', [(0, b'\x90\x3c\x40'), (960, b'\x80\x3c\0')])
        tragic = named('OldTragic.mff', [(0, b'\x90\x3c\x40'), (960, b'\x80\x3c\0')])
        self.files = {
            'MIDISND.DAT': dat({('snd', 10246): b'\2' + roof, ('snd', 10247): b'\2' + tower}),
            'NISMIDI.DAT': dat({('snd', 25010): b'\2' + opening, ('snd', 26011): b'\2' + tragic}),
            'IBMSND.DAT': dat({('snd', 10246): speaker_sound((440, 36), (2, ord('a')), (523, 36)),
                               ('snd', 10247): STUB,
                               ('snd', 10000): speaker_sound((1000, 30), rate=300, loops=True),
                               ('snd', 10001): STUB,
                               ('snd', 10010): speaker_sound((2000, 3), rate=300),
                               ('snd', 10007): speaker_sound((500, 9), (600, 9), rate=300, loops=True),
                               ('snd', 10049): STUB}),
            'NISIBM.DAT': dat({('snd', 25010): speaker_sound((330, 72), (2, ord('b')), (440, 72)),
                               ('snd', 26011): speaker_sound((262, 144)),
                               ('snd', 10049): speaker_sound((1500, 60), rate=200),
                               ('snd', 10545): speaker_sound((800, 120), rate=120)})}
        # The Macintosh songs mark 'a' and 'b' (a beat and a half in).
        (self.audio / 'cue-40.mid').write_bytes(named('RoofA.mmf', [
            (240, b'\xff\x07\x01a'), (120, b'\xff\x07\x01b'), (120, b'\x80\x3c\0')], 240))
        (self.audio / 'cue-41.mid').write_bytes(named('Tower.mmf', [
            (360, b'\xff\x07\x01b'), (120, b'\x80\x3c\0')], 240))
        (self.audio / 'cue-42.mid').write_bytes(named('Unknown.mmf', [
            (0, b'\x90\x3c\x40'), (240, b'\xff\x07\x01a'), (240, b'\x80\x3c\0')], 240))
        (self.audio / 'scene-0-25010.mid').write_bytes(named('Opening1.mmf', [
            (240, b'\xff\x07\x01a'), (240, b'\xff\x07\x01b'), (480, b'\x80\x3c\0')], 240))
        (self.audio / 'scene-0-26011.mid').write_bytes(named('TreeCk1.mmf', [
            (480, b'\xff\x07\x01a'), (480, b'\x80\x3c\0')], 240))
        self.manifest = {'schema': 1, 'cues': {
            '40': {'kind': 'midi', 'file': 'cue-40.wav'},
            '41': {'kind': 'midi', 'file': 'cue-41.wav'},
            '42': {'kind': 'midi', 'file': 'cue-42.wav'},
            '7': {'kind': 'pcm', 'file': 'cue-7.wav'},
            '8': {'kind': 'pcm', 'file': 'cue-8.wav'},
            '19': {'kind': 'pcm', 'file': 'cue-19.wav'},
            '17': {'kind': 'pcm', 'file': 'cue-17.wav'},
            '10013': {'kind': 'pcm', 'file': 'intro-10013.wav', 'duration': 3.5, 'resource_id': 10013,
                      'source_archive': 'DigiSnd.dat'},
            '9788': {'kind': 'pcm', 'file': 'intro-9788.wav', 'duration': 3.25, 'resource_id': 9788,
                     'source_archive': 'DigiSnd.dat'}},
            'scene_cues': {
                'scene-0-25010': {'kind': 'midi', 'file': 'scene-0-25010.wav', 'resource_id': 25010,
                                  'source_archive': 'NISMIDI.dat'},
                'scene-0-26011': {'kind': 'midi', 'file': 'scene-0-26011.wav', 'resource_id': 26011,
                                  'source_archive': 'NISMIDI.dat'},
                'scene-1-5': {'kind': 'pcm', 'file': 'scene-1-5.wav', 'duration': 1.25, 'resource_id': 26001,
                              'source_archive': 'NISDIGI.dat'},
                'scene-1-10050': {'kind': 'pcm', 'file': 'scene-1-10050.wav', 'duration': 5.75,
                                  'resource_id': 10050, 'source_archive': 'NISDIGI.dat'},
                'scene-1-10052': {'kind': 'pcm', 'file': 'scene-1-10052.wav', 'duration': 0.25,
                                  'resource_id': 10052, 'source_archive': 'DigiSnd.dat'}}}
        (self.audio / 'manifest.json').write_text(json.dumps(self.manifest), encoding='ascii')

    def tearDown(self):
        self.folder.cleanup()

    def game(self, files=None):
        files = self.files if files is None else files
        return dos_audio.DosGame({name: (lambda data=data: data) for name, data in files.items()}, 'test')

    def test_songs_and_effects_as_the_speaker_plays_them(self):
        from tools.extract_dos_audio import extract_speaker_audio

        steps = []
        result = extract_speaker_audio(self.game(), self.audio, steps=lambda *step: steps.append(step))
        folder = self.audio / DOS_SPEAKER_MUSIC
        self.assertEqual((result['rendering'], result['device']), (RENDERINGS[DOS_SPEAKER_MUSIC], 'PC speaker'))
        tick = (0x1234DC // 72) / pc_speaker.PIT_HZ
        roof = result['cues']['40']
        self.assertEqual((roof['file'], roof['dos_resource']), ('song-10246.wav', 'IBMSND.DAT 10246'))
        self.assertAlmostEqual(roof['duration'], 72 * tick)
        # Its own 'a'; 'b' where the DOS song has it (1.5 of 2 beats), in
        # proportion to the speaker's length.
        self.assertAlmostEqual(roof['markers']['a'], 36 * tick)
        self.assertAlmostEqual(roof['markers']['b'], 0.75 * 72 * tick, places=3)
        self.assertEqual(roof['derived_markers'], ['b'])
        # Silent: the DOS song's length and its cue points, on the same beats.
        tower = result['cues']['41']
        self.assertEqual((tower['file'], tower['silent']), ('silence.wav', True))
        self.assertAlmostEqual(tower['duration'], 1.0)
        self.assertAlmostEqual(tower['markers']['b'], 0.75)
        # Without a DOS song: the Macintosh song's timing.
        unknown = result['cues']['42']
        self.assertTrue(unknown['silent'])
        self.assertAlmostEqual(unknown['duration'], 1.0)
        self.assertAlmostEqual(unknown['markers']['a'], 0.5)
        self.assertEqual(result['unmatched'], ['cues 42', 'nis 26011'])
        # A cutscene's song is NISIBM.DAT's: its own 'b'; 'a' where the DOS
        # song has it, between the start and 'b' (a third of the way to it).
        opening = result['nis']['25010']
        self.assertEqual((opening['file'], opening['dos_resource']), ('nis-25010.wav', 'NISIBM.DAT 25010'))
        self.assertAlmostEqual(opening['duration'], 144 * tick)
        self.assertAlmostEqual(opening['markers']['b'], 72 * tick)
        self.assertAlmostEqual(opening['markers']['a'], 36 * tick, places=3)
        # The Macintosh's cutscene song has another name; the DOS cutscene
        # plays its own, timed against the Macintosh song.
        tragic = result['nis']['26011']
        self.assertEqual(tragic['file'], 'nis-26011.wav')
        self.assertAlmostEqual(tragic['markers']['a'], 72 * tick, places=3)
        # Effects by the table: 7 sounds, 8 is silent, 19 has no DOS sound.
        self.assertEqual(result['effects']['7']['file'], 'effect-10000.wav')
        self.assertAlmostEqual(result['effects']['7']['duration'], 30 * (0x1234DC // 300) / pc_speaker.PIT_HZ)
        self.assertEqual(result['effects']['8'], {'file': 'silence.wav', 'silent': True, 'duration': 0.0})
        # The gate's movement loops on the speaker; another looping sound
        # plays once, as the port plays it with every version.
        self.assertEqual((result['effects']['17']['file'], result['effects']['17']['speaker_loop']),
                         ('effect-10007-loop.wav', True))
        self.assertNotIn('speaker_loop', result['effects']['7'])
        self.assertEqual(result['effects']['19'],
                         {'file': 'silence.wav', 'silent': True, 'duration': 0.0, 'absent': True})
        # The intro's and cutscenes' digitized sounds: NISIBM.DAT's sound of
        # their DOS number before IBMSND.DAT's (the intro's 9788 is cue 36,
        # 10049, silent in the game), else none, as long as on the Macintosh.
        self.assertEqual(result['effects']['9788']['file'], 'nis-effect-10049.wav')
        self.assertEqual(result['effects']['9788']['dos_resource'], 'NISIBM.DAT 10049')
        self.assertEqual(result['scene_effects']['scene-1-10050']['file'], 'nis-effect-10545.wav')
        self.assertEqual(result['scene_effects']['scene-1-10052']['file'], 'effect-10010.wav')
        self.assertEqual(result['effects']['10013'],
                         {'file': 'silence.wav', 'silent': True, 'duration': 3.5, 'absent': True})
        self.assertEqual(result['scene_effects']['scene-1-5'],
                         {'file': 'silence.wav', 'silent': True, 'duration': 1.25, 'absent': True})
        self.assertEqual(sorted(path.name for path in folder.iterdir()),
                         ['effect-10000.wav', 'effect-10007-loop.wav', 'effect-10010.wav', 'manifest.json', 'nis-25010.wav', 'nis-26011.wav',
                          'nis-effect-10049.wav', 'nis-effect-10545.wav', 'silence.wav', 'song-10246.wav'])
        self.assertEqual(set(result['source']), {'origin', 'ibmsnd_sha256', 'nisibm_sha256'})
        for name in ('song-10246.wav', 'silence.wav'):
            with wave.open(str(folder / name)) as reader:
                self.assertEqual((reader.getnchannels(), reader.getsampwidth(), reader.getframerate()),
                                 (1, 2, 48000))
        self.assertEqual(json.loads((folder / 'manifest.json').read_text(encoding='ascii')), result)
        # Three DOS songs and four effects.
        self.assertEqual(steps[0], (0, 7))
        self.assertEqual(steps[-1], (7, 7))
        self.assertFalse(list(self.audio.glob('.dos-speaker-new')))

    def test_without_the_speaker_sounds(self):
        from tools.extract_dos_audio import extract_speaker_audio, prepare_all

        files = dict(self.files)
        del files['IBMSND.DAT']
        with self.assertRaisesRegex(dos_audio.DosFilesMissing, 'IBMSND'):
            extract_speaker_audio(self.game(files), self.audio)
        with patch('pop2.opl.available', return_value=False), patch('pop2.mt32.available', return_value=False):
            with self.assertRaisesRegex(ValueError, 'IBMSND'):
                prepare_all(self.game(files), self.audio, keep=False)
            prepared, skipped = prepare_all(self.game(), self.audio)
        self.assertEqual(list(prepared), [DOS_SPEAKER_MUSIC])
        self.assertEqual(set(skipped), {'dos-sb', 'dos-mt32'})      # no drivers here
        # The speaker's sounds are kept with the other DOS files.
        for name in ('IBMSND.DAT', 'NISIBM.DAT'):
            self.assertTrue((self.audio / 'dos-files' / name).is_file())

    def test_without_the_cutscenes_speaker_sounds(self):
        from tools.extract_dos_audio import extract_speaker_audio

        files = dict(self.files)
        del files['NISIBM.DAT']
        result = extract_speaker_audio(self.game(files), self.audio)
        self.assertTrue(result['nis']['25010']['silent'])
        self.assertAlmostEqual(result['nis']['25010']['duration'], 1.0)
        self.assertEqual(result['effects']['7']['file'], 'effect-10000.wav')
        self.assertEqual(set(result['source']), {'origin', 'ibmsnd_sha256'})

    def test_the_update_needs_the_cutscenes_sounds_kept(self):
        import contextlib
        import io

        from tools.extract_dos_audio import extract_speaker_audio, keep_dos_files, main

        def update():
            output = io.StringIO()
            with contextlib.redirect_stdout(output), \
                    patch('pop2.opl.available', return_value=False), patch('pop2.mt32.available', return_value=False):
                self.assertEqual(main([str(kept), '--audio', str(self.audio), '--update', '--progress-json']), 0)
            return json.loads(output.getvalue().splitlines()[-1])['prepared']

        kept = keep_dos_files(self.game(), self.audio)
        extract_speaker_audio(self.game(), self.audio)
        manifest = self.audio / DOS_SPEAKER_MUSIC / 'manifest.json'
        older = {**json.loads(manifest.read_text(encoding='ascii')), 'rendering': 1}
        manifest.write_text(json.dumps(older), encoding='ascii')
        nisibm = (kept / 'NISIBM.DAT').read_bytes()
        (kept / 'NISIBM.DAT').unlink()
        self.assertEqual(update(), [])                    # not with silent cutscenes
        (kept / 'NISIBM.DAT').write_bytes(nisibm)
        self.assertEqual(update(), [DOS_SPEAKER_MUSIC])
        self.assertEqual(json.loads(manifest.read_text(encoding='ascii'))['nis']['25010']['file'], 'nis-25010.wav')

    def test_revision_four_update_adds_scene_effects_without_replacing_cd_only_songs(self):
        from tools.extract_dos_audio import extract_speaker_audio, keep_dos_files, main

        kept = keep_dos_files(self.game(), self.audio)
        folder = self.audio / DOS_SPEAKER_MUSIC
        # A first CD import prepared the songs before the scene effects.
        base = {section: {k: v for k, v in self.manifest[section].items()
                          if v['kind'] == 'midi' or not v.get('source_archive')}
                for section in ('cues', 'scene_cues')}
        old = extract_speaker_audio(self.game(), self.audio, manifest=base)
        old['rendering'] = 4
        old['nis']['25016'] = dict(file='nis-25016.wav', duration=3.0, markers={'a': 1.0})
        old['unmatched'].append('nis 25016')
        (folder / 'nis-25016.wav').write_bytes(b'CD song without an installed MIDI')
        path = folder / 'manifest.json'
        path.write_text(json.dumps(old), encoding='ascii')
        original = {p: p.read_bytes() for p in folder.glob('*.wav')}
        self.assertEqual(updatable_versions(self.audio), (DOS_SPEAKER_MUSIC,))
        replace = Path.replace

        def interrupted(src, dst):
            if dst == path:
                raise OSError('interrupted before the manifest')
            return replace(src, dst)

        with patch.object(Path, 'replace', interrupted), self.assertRaisesRegex(OSError, 'interrupted'):
            extract_speaker_audio(self.game(), self.audio, update=True)
        self.assertEqual(json.loads(path.read_text(encoding='ascii')), old)
        self.assertFalse((self.audio / '.dos-speaker-new').exists())
        with patch('builtins.print'):
            self.assertEqual(main([str(kept), '--audio', str(self.audio), '--update']), 0)
        repaired = json.loads(path.read_text(encoding='ascii'))
        for key in ('nis', 'cues', 'unmatched'):
            self.assertEqual(repaired[key], old[key])
        for file, data in original.items():
            self.assertEqual(file.read_bytes(), data)
        self.assertEqual(repaired['effects']['9788']['file'], 'nis-effect-10049.wav')
        self.assertEqual(repaired['scene_effects']['scene-1-10050']['file'], 'nis-effect-10545.wav')
        self.assertTrue(repaired['scene_effects']['scene-1-5']['absent'])
        self.assertEqual(updatable_versions(self.audio), ())

    def test_a_speaker_version_needs_no_emulator(self):
        with patch('pop2.opl.available', return_value=False), patch('pop2.mt32.available', return_value=False):
            self.assertEqual(dos_game_versions(), (DOS_SPEAKER_MUSIC,))
        from tools.extract_dos_audio import extract_speaker_audio, keep_dos_files

        keep_dos_files(self.game(), self.audio)
        extract_speaker_audio(self.game(), self.audio)
        self.assertEqual(updatable_versions(self.audio), ())
        manifest = self.audio / DOS_SPEAKER_MUSIC / 'manifest.json'
        older = json.loads(manifest.read_text(encoding='ascii'))
        older['rendering'] = 0
        manifest.write_text(json.dumps(older), encoding='ascii')
        self.assertEqual(updatable_versions(self.audio), (DOS_SPEAKER_MUSIC,))
        # Kept by a port before the cutscenes' sounds: the DOS game is asked for.
        (self.audio / 'dos-files' / 'NISIBM.DAT').unlink()
        self.assertEqual(updatable_versions(self.audio), ())


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        (root / DOS_SPEAKER_MUSIC).mkdir()
        for name in ('effect-10000.wav', 'silence.wav', 'song-10246.wav', 'nis-effect-10545.wav'):
            (root / DOS_SPEAKER_MUSIC / name).write_bytes(b'')
        self.manifest = {'schema': 1, 'death_cues': [], 'ambient': [], 'cues': {
            '40': {'kind': 'midi', 'file': 'cue-40.wav', 'duration': 24.5, 'mode': 1, 'priority': 1},
            '41': {'kind': 'midi', 'file': 'cue-41.wav', 'duration': 12.0, 'mode': 1, 'priority': 1},
            '7': {'kind': 'pcm', 'file': 'cue-7.wav', 'duration': 1.0, 'mode': 1, 'priority': 3},
            '8': {'kind': 'pcm', 'file': 'cue-8.wav', 'duration': 1.0, 'mode': 1, 'priority': 5},
            '17': {'kind': 'pcm', 'file': 'cue-17.wav', 'duration': 1.0, 'mode': 1, 'priority': 2}},
            'scene_cues': {'scene-1-5': {'kind': 'pcm', 'file': 'scene-1-5.wav', 'duration': 1.25,
                                         'source_archive': 'NISDIGI.dat'},
                           'scene-1-6': {'kind': 'pcm', 'file': 'scene-1-6.wav', 'duration': 5.75,
                                         'source_archive': 'NISDIGI.dat'}}}
        (root / 'manifest.json').write_text(json.dumps(self.manifest), encoding='ascii')
        silent = {'file': 'silence.wav', 'silent': True}
        self.dos = {'schema': 1, 'rendering': 1,
                    'cues': {'40': {'file': 'song-10246.wav', 'duration': 2.0, 'markers': {'a': 1.0}},
                             '41': {**silent, 'duration': 11.0, 'markers': {'b': 4.0}}},
                    'nis': {},
                    'effects': {'7': {'file': 'effect-10000.wav', 'duration': 0.25},
                                '8': {**silent, 'duration': 0.0}, '17': {**silent, 'duration': 0.0}},
                    'scene_effects': {'scene-1-5': {**silent, 'duration': 1.25, 'absent': True},
                                      'scene-1-6': {'file': 'nis-effect-10545.wav', 'duration': 3.5}}}
        (root / DOS_SPEAKER_MUSIC / 'manifest.json').write_text(json.dumps(self.dos), encoding='ascii')

    def tearDown(self):
        self.directory.cleanup()

    def engine(self, source):
        playback = Mock()
        playback.busy.return_value = False
        return AudioEngine(self.directory.name, playback, music_source=source), playback

    def test_the_dos_priorities(self):
        root = Path(self.directory.name)
        (root / DOS_SPEAKER_MUSIC / 'effect-10009.wav').write_bytes(b'')
        mac = {20: {'kind': 'pcm', 'file': 'cue-20.wav', 'duration': 0.4, 'mode': 1, 'priority': 80},
               7: {'kind': 'pcm', 'file': 'cue-7.wav', 'duration': 1.0, 'mode': 1, 'priority': 3}}
        dos = {'effects': {'20': {'file': 'effect-10009.wav', 'duration': 0.35},
                           '7': {'file': 'effect-10000.wav', 'duration': 0.25}}}
        effects = speaker_effects(root, dos, mac, {})
        # The stone gate's slam gives way to more sounds in DOS (1.1 table 0x3bb9c).
        self.assertEqual((effects[20]['mode'], effects[20]['priority']), (1, 105))
        self.assertEqual(effects[7]['priority'], 3)

    def test_every_frame_ends_a_gate_loop_no_longer_heard(self):
        audio, playback = self.engine(DOS_SPEAKER_MUSIC)
        playback.playing_effects.return_value = ()
        audio.flush()
        audio.flush()
        self.assertEqual(playback.expire_speaker_loop.call_count, 2)

    def test_the_fourth_soundtrack(self):
        self.assertEqual(MUSIC_SOURCES[-1], DOS_SPEAKER_MUSIC)
        audio, playback = self.engine(DOS_SPEAKER_MUSIC)
        self.assertTrue(audio.speaker)
        self.assertEqual(audio.cues[40]['file'], f'{DOS_SPEAKER_MUSIC}/song-10246.wav')
        self.assertEqual(audio.song_metadata(40)['markers'], {'a': 1.0})
        self.assertTrue(audio.cues[41]['silent'])
        self.assertEqual(audio.song_metadata(41)['duration'], 11.0)
        playback.set_single_voice.assert_called_once_with(True, fade=True)

    def test_the_speaker_plays_the_effects_too_with_their_rules(self):
        audio, playback = self.engine('mac')
        self.assertEqual(audio.cues[7]['file'], 'cue-7.wav')
        self.assertTrue(audio.set_music_source(DOS_SPEAKER_MUSIC))
        effect = audio.cues[7]
        self.assertEqual((effect['file'], effect['duration'], effect['priority'], effect['mode']),
                         (f'{DOS_SPEAKER_MUSIC}/effect-10000.wav', 0.25, 3, 1))
        self.assertTrue(audio.cues[8]['silent'])
        self.assertEqual(audio.scene_cues['scene-1-5']['duration'], 1.25)
        self.assertTrue(audio.scene_cues['scene-1-5']['silent'])
        changed = playback.reload.call_args.args[0]
        self.assertEqual(set(changed), {40, 41, 7, 8, 17, 'scene-1-5', 'scene-1-6'})
        playback.set_single_voice.assert_called_with(True, fade=True)
        # Back: the Macintosh's own sounds, and every voice again.
        self.assertTrue(audio.set_music_source('mac'))
        self.assertIs(audio.cues[7], audio.mac_effects[7])
        self.assertEqual(audio.scene_cues['scene-1-5']['file'], 'scene-1-5.wav')
        playback.set_single_voice.assert_called_with(False, fade=True)

    def test_other_dos_soundtracks_keep_the_macintosh_sounds(self):
        audio, playback = self.engine('mac')
        audio.dos_versions['dos-sb'] = {40: {**audio.cues[40], 'file': 'dos-sb/song-10246.wav'}}
        self.assertTrue(audio.set_music_source('dos-sb'))
        self.assertEqual(audio.cues[7]['file'], 'cue-7.wav')
        self.assertEqual(set(playback.reload.call_args.args[0]), {40})
        playback.set_single_voice.assert_not_called()

    def test_one_effect_at_a_time_by_the_native_rules(self):
        audio, _playback = self.engine(DOS_SPEAKER_MUSIC)
        self.assertTrue(audio.mix_effects and audio.mix_mechanisms)
        audio.add_sound(8)
        audio.add_sound(7)            # a smaller priority wins
        audio.add_sound(8)
        audio.add_sound(17)           # a mechanism, on the same speaker
        self.assertEqual(audio.pending_effects, {})
        self.assertEqual(audio.pending_effect, 17)
        self.assertIsNone(audio.pending_mechanism)
        audio_mac, _playback = self.engine('mac')
        audio_mac.add_sound(8)
        audio_mac.add_sound(7)
        self.assertEqual(list(audio_mac.pending_effects), [8, 7])

    def test_a_cutscene_sound_takes_the_speaker_from_its_song(self):
        audio, playback = self.engine(DOS_SPEAKER_MUSIC)
        self.assertTrue(audio.scene_cues['scene-1-5']['absent'])
        audio.play_intro(40, 0)
        playback.reset_mock()
        # No speaker sound at all: the song plays on.
        audio.play_intro(5, 1)
        playback.play.assert_called_once_with('effect', 'scene-1-5')
        self.assertNotIn(call('music'), playback.stop.call_args_list)
        playback.reset_mock()
        audio.play_intro(6, 1)
        playback.stop.assert_any_call('music')
        playback.play.assert_called_once_with('effect', 'scene-1-6')
        self.assertEqual(audio.current_music, 40)        # its time still runs
        # The other soundtracks mix them.
        audio.set_music_source('mac')
        playback.reset_mock()
        audio.play_intro(6, 1)
        self.assertNotIn(call('music'), playback.stop.call_args_list)

    def test_changing_the_speaker_drops_the_sounds_waiting(self):
        audio, playback = self.engine('mac')
        audio.add_sound(7)
        audio.current_effect = 8
        self.assertTrue(audio.set_music_source(DOS_SPEAKER_MUSIC))
        self.assertEqual(audio.pending_effects, {})
        self.assertIsNone(audio.current_effect)
        playback.set_single_voice.assert_called_once_with(True, fade=True)

    def test_a_round_trip_in_pause_leaves_game_effects_untouched(self):
        audio, playback = self.engine('mac')
        audio.add_sound(7)
        audio.pause(True)
        audio.set_music_source(DOS_SPEAKER_MUSIC)
        audio.set_music_source('mac')
        audio.pause(False)
        playback.set_single_voice.assert_not_called()
        self.assertIn(7, audio.pending_effects)
        audio.pause(True)
        audio.set_music_source(DOS_SPEAKER_MUSIC)
        playback.set_single_voice.assert_not_called()
        audio.pause(False)
        playback.set_single_voice.assert_called_once_with(True, fade=True)
        self.assertFalse(audio.pending_effects)


class SingleVoiceTests(unittest.TestCase):
    """MixerPlayback on SDL's dummy driver."""

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        (root / DOS_SPEAKER_MUSIC).mkdir()
        tone = Sample(b'\x90\x70' * 8000, 8000).wav()
        for name in ('cue-7.wav', 'cue-10.wav', 'cue-26.wav', 'cue-40.wav', f'{DOS_SPEAKER_MUSIC}/effect-10000.wav',
                     f'{DOS_SPEAKER_MUSIC}/song-10246.wav'):
            (root / name).write_bytes(tone)
        (root / DOS_SPEAKER_MUSIC / 'silence.wav').write_bytes(Sample(b'\x80' * 2000, 8000).wav())
        self.cues = {cue: {'kind': 'pcm', 'file': f'cue-{cue}.wav'} for cue in (7, 10, 26)}
        self.cues[40] = {'kind': 'midi', 'file': 'cue-40.wav'}
        patcher = patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.playback = MixerPlayback(self.directory.name, self.cues, mix_mechanisms=True)
        self.addCleanup(self.playback.close)

    def tearDown(self):
        self.directory.cleanup()

    def speaker(self, song='song-10246.wav', silent_song=None):
        def entry(cue, file, **more):
            return {**self.cues[cue], 'file': f'{DOS_SPEAKER_MUSIC}/{file}', 'music_source': DOS_SPEAKER_MUSIC,
                    **more}

        silence = {'silent': True}
        self.playback.reload({
            7: entry(7, 'effect-10000.wav'), 10: entry(10, 'silence.wav', duration=0.0, **silence),
            26: entry(26, 'effect-10000.wav'),
            40: entry(40, song) if silent_song is None else entry(40, 'silence.wav', duration=silent_song,
                                                                  **silence)})
        self.playback.set_single_voice(True)

    def test_a_song_has_the_speaker_until_it_ends(self):
        self.speaker()
        self.playback.play('effect', 7)
        self.assertTrue(self.playback.busy('effect'))
        self.playback.play('music', 40)
        self.assertTrue(self.playback.busy('music'))
        self.assertFalse(self.playback.busy('effect'))
        self.playback.play('effect', 7)
        self.playback.play_effect(26)
        self.assertFalse(self.playback.busy('effect'))
        self.assertEqual(self.playback.effects, {})
        self.playback.stop('music')
        self.playback.play_effect(26)
        self.assertTrue(self.playback.busy('effect'))
        self.assertIs(self.playback.channels['effect'].get_sound(), self.playback.sounds[26])

    def test_bat_uses_only_a_free_speaker_and_yields_to_songs_and_effects(self):
        from pop2.bat_sound import bat_pcm

        playback = self.playback
        self.speaker(silent_song=11)
        playback.play('music', 40)
        playback.play_ambient('bat', 1)
        bat = playback.ambient_channel
        rate, _, channels = playback.mixer.get_init()
        self.assertEqual(bat.get_sound().get_raw(), bat_pcm(rate, channels, speaker=True))
        self.assertTrue(playback.busy('music'))
        self.assertFalse(playback.busy('effect'))
        playback.play('effect', 10)  # Empty like the running footsteps (294, 295).
        self.assertTrue(bat.get_busy())
        playback.play('effect', 7)
        self.assertFalse(bat.get_busy())
        playback.play_ambient('bat')
        self.assertFalse(bat.get_busy())
        self.assertTrue(playback.busy('effect'))
        playback.stop('effect')
        self.speaker()
        playback.play_ambient('bat')
        self.assertTrue(bat.get_busy())
        playback.play('music', 40)
        playback.play_ambient('bat')
        self.assertFalse(bat.get_busy())
        self.assertTrue(playback.busy('music'))

    def test_bat_switch_fades_the_old_voice_and_can_reuse_its_channel(self):
        playback = self.playback
        playback.play_ambient('bat')
        channel = playback.ambient_channel
        playback.set_single_voice(True, fade=True)
        self.assertIn(channel, playback.fading_effects)
        playback.play_ambient('bat')
        self.assertNotIn(channel, playback.fading_effects)
        self.assertIsNot(channel.get_sound(), playback.ambient_sounds['bat'])
        playback.set_single_voice(False, fade=True)
        playback.play_ambient('bat')
        self.assertIs(channel.get_sound(), playback.ambient_sounds['bat'])

    def test_live_silent_arrangement_keeps_time_and_leaves_the_speaker_to_effects(self):
        playback = self.playback
        playback.play('music', 40)
        first = playback.channels['music']
        self.speaker(silent_song=11)
        self.assertTrue(playback.switch_song(40, 4, 1))
        self.assertIs(playback.music_tail, first)
        self.assertTrue(playback.busy('music'))
        self.assertFalse(playback.music_sounding)
        playback.play('effect', 7)
        self.assertTrue(playback.busy('effect'))
        playback.set_single_voice(False)
        playback.reload({40: self.cues[40]})
        self.assertTrue(playback.switch_song(40, 0.75, 1))
        self.assertTrue(playback.music_sounding)
        self.assertIs(playback.channels['music'], first)
        self.assertAlmostEqual(first.get_sound().get_length(), 1.25, places=3)

    def test_outgoing_effects_fade_without_delaying_or_repeating_a_game_event(self):
        playback = self.playback
        playback.play_effect(7)
        mixed = playback.effects[7]
        playback.play('mechanism', 10)
        gate = playback.channels['mechanism']
        playback.set_single_voice(True, fade=True)
        self.assertEqual(playback.playing_effects(), ())
        self.assertFalse(playback.busy('mechanism'))
        self.assertIn(gate, playback.fading_effects)
        self.assertIn(mixed, playback.fading_effects)
        self.assertNotIn(mixed, playback._speaker_effect_buses())
        self.assertNotIn(gate, playback._speaker_effect_buses())
        playback.play('effect', 26)
        self.assertTrue(playback.busy('effect'))
        playback.set_single_voice(False, fade=True)
        self.assertFalse(playback.busy('effect'))
        playback.play('mechanism', 7)
        self.assertTrue(playback.busy('mechanism'))
        self.assertIs(gate.get_sound(), playback.sounds[7])
        playback.set_volume('effect', 0)
        self.assertFalse(playback.channels['effect'].get_busy())
        self.assertFalse(playback.fading_effects)

    def test_an_absent_sound_leaves_the_speaker_alone(self):
        self.speaker()
        self.playback.reload({7: {**self.cues[7], 'file': f'{DOS_SPEAKER_MUSIC}/silence.wav', 'silent': True,
                                  'absent': True, 'duration': 0.0, 'music_source': DOS_SPEAKER_MUSIC}})
        self.playback.play('effect', 26)
        self.playback.play('effect', 7)
        self.playback.play_effect(7)
        self.assertIs(self.playback.channels['effect'].get_sound(), self.playback.sounds[26])
        self.playback.reload({7: self.cues[7]})
        self.assertEqual(self.playback.absent, set())

    def test_an_effect_takes_the_place_of_the_one_before(self):
        self.speaker()
        self.playback.play('mechanism', 7)
        self.playback.play('effect', 26)
        self.assertFalse(self.playback.busy('mechanism'))
        self.assertTrue(self.playback.busy('effect'))
        # The speaker's empty sound stops it too.
        self.playback.play('effect', 10)
        self.assertFalse(self.playback.busy('effect'))

    def test_a_silent_song_lasts_its_length_and_lets_the_effects_sound(self):
        self.speaker(silent_song=1.0)
        self.assertEqual(self.playback.silent, {10: 0.0, 40: 1.0})
        self.playback.play('music', 40)
        self.assertTrue(self.playback.busy('music'))
        self.playback.play('effect', 7)
        self.assertTrue(self.playback.busy('effect'))
        self.assertTrue(self.playback.busy('music'))

    def test_the_silence_plays_again_and_again_for_the_song(self):
        playback = MixerPlayback.__new__(MixerPlayback)
        channel, silence = Mock(), Mock()
        silence.get_length.return_value = 0.25
        playback.channels = {'music': channel}
        playback.sounds = {40: silence}
        playback.silent = {40: 1.1}
        playback.play('music', 40)
        channel.play.assert_called_once_with(silence, loops=4)
        channel.reset_mock()
        playback.play('music', 40, offset=0.5)
        channel.play.assert_called_once_with(silence, loops=2)
        playback.play('music', 40, offset=2)
        channel.stop.assert_called_once()

    def test_a_gate_loops_on_the_speaker_while_it_is_heard(self):
        playback = MixerPlayback.__new__(MixerPlayback)
        channel, music, sound = Mock(), Mock(), Mock()
        music.get_busy.return_value = False
        playback.channels, playback.sounds = {'effect': channel, 'music': music}, {17: sound, 7: Mock()}
        playback.effects, playback.effect_channels, playback.gate_tail = {}, [], Mock()
        playback.silent, playback.absent, playback.speaker_loops = {}, set(), {17}
        playback.single_voice, playback.music_sounding, playback.speaker_loop = True, True, None
        playback.gate_lifetimes = {17: 1045}
        clock = Mock(return_value=100.0)
        with patch('pop2.audio.time.monotonic', clock):
            playback.play('effect', 17)
            channel.play.assert_called_once_with(sound, loops=-1)
            channel.get_busy.return_value, channel.get_sound.return_value = True, sound
            clock.return_value = 101.0
            playback.sustain_gate()          # asked again: heard a while more
            clock.return_value = 102.0
            self.assertTrue(playback.busy('effect'))
            channel.stop.assert_not_called()
            clock.return_value = 102.1       # no longer asked for
            playback.busy('effect')
            channel.stop.assert_called_once()
            self.assertIsNone(playback.speaker_loop)
            # Other sounds play once.
            channel.reset_mock()
            playback.play('effect', 7)
            channel.play.assert_called_once_with(playback.sounds[7])

    def test_releasing_a_gate_stops_its_sound(self):
        self.speaker()
        self.playback.play('effect', 7)
        self.playback.sustain_gate('effect')
        self.playback.release_gate('effect')
        self.assertFalse(self.playback.busy('effect'))

    def test_the_macintosh_sounds_come_back_as_they_were(self):
        original = self.playback.sounds[7]
        self.speaker()
        self.assertIsNot(self.playback.sounds[7], original)
        self.assertIs(self.playback.sounds[7], self.playback.sounds[26])    # one file, loaded once
        self.playback.reload({cue: self.cues[cue] for cue in (7, 10, 40)})
        self.playback.set_single_voice(False)
        self.assertIs(self.playback.sounds[7], original)
        self.assertEqual(self.playback.silent, {})
        self.assertFalse(self.playback.single_voice)

    def test_switching_to_the_speaker_reads_no_files_until_playback(self):
        mixer = self.playback.mixer
        with patch.object(mixer, 'Sound', wraps=mixer.Sound) as load:
            self.speaker()
            load.assert_not_called()
            self.playback.play('effect', 7)
            self.playback.play('effect', 26)
            load.assert_called_once_with(str(Path(self.directory.name, DOS_SPEAKER_MUSIC, 'effect-10000.wav')))

    def test_a_silent_song_stays_silent_while_the_folder_is_replaced(self):
        effect = self.playback.sounds[7]
        self.speaker(silent_song=1.0)
        Path(self.directory.name, DOS_SPEAKER_MUSIC, 'silence.wav').unlink()
        Path(self.directory.name, DOS_SPEAKER_MUSIC, 'effect-10000.wav').unlink()
        self.playback.play('effect', 7)
        self.assertIs(self.playback.channels['effect'].get_sound(), effect)
        self.playback.play('music', 40)
        silence = self.playback.channels['music'].get_sound()
        self.assertAlmostEqual(silence.get_length(), .25)
        self.assertFalse(any(silence.get_raw()))

    def test_another_soundtrack_lets_the_macintosh_songs_go(self):
        # Kept beside the other source's songs, the Macintosh's held about
        # 500 MB more while a DOS soundtrack played, and as much again after
        # coming back (read again beside the kept ones).
        song, effect = weakref.ref(self.playback.sounds[40]), self.playback.sounds[7]
        self.speaker()
        gc.collect()
        self.assertIsNone(song())
        self.playback.reload({cue: self.cues[cue] for cue in (7, 10, 26, 40)})
        self.assertIs(self.playback.sounds[7], effect)
        back = weakref.ref(self.playback.sounds[40])
        # Read again from its file (the fixture's one tone, as cue 7's).
        self.assertEqual(self.playback.sounds[40].get_raw(), self.playback.sounds[7].get_raw())
        self.speaker()
        gc.collect()
        self.assertIsNone(back())

    def test_songs_another_source_replaces_are_not_read_at_the_start(self):
        playback = MixerPlayback(self.directory.name, self.cues, mix_mechanisms=True, unread={40})   # on the mixer setUp's playback closes
        self.assertNotIn(40, playback.sounds)
        self.assertIn(7, playback.original_sounds)
        playback.reload({40: {**self.cues[40], 'file': f'{DOS_SPEAKER_MUSIC}/song-10246.wav',
                              'music_source': DOS_SPEAKER_MUSIC}})
        self.assertIn(40, playback.sounds)

    def test_the_volume_sample_skips_a_silent_clash(self):
        self.speaker()
        self.playback.play_volume_sample('sound', 1.0)
        self.assertIs(self.playback.volume_sample_channel.get_sound(), self.playback.sounds[26])


@unittest.skipUnless(os.environ.get('POP2_DOS_GAME'), 'POP2_DOS_GAME does not name the DOS game')
class RealFilesTests(unittest.TestCase):
    def test_the_dos_priorities(self):
        manifest = ASSET_DIR / 'audio' / 'manifest.json'
        if not manifest.is_file():
            self.skipTest('no imported audio')
        mac = json.loads(manifest.read_text(encoding='ascii'))['cues']
        program = dos_audio.open_dos_game(os.environ['POP2_DOS_GAME']).read('PRINCE.EXE')
        header = int.from_bytes(program[8:10], 'little') * 16
        # The table at DS:0xd5c, three bytes a DOS sound: 1.0's, else 1.1's.
        table = next(header + start for start in (0x43b8c, 0x3bb9c)
                     if program[header + start:header + start + 2] == bytes((1, 9)))
        for cue, resource_id in pc_speaker.SPEAKER_EFFECTS.items():
            with self.subTest(cue=cue):
                entry = program[table + 3 * (resource_id - 10000):][:2]
                self.assertEqual(tuple(entry), (mac[str(cue)]['mode'],
                                                pc_speaker.DOS_PRIORITIES.get(cue, mac[str(cue)]['priority'])))

    def test_the_effects_table_matches_the_samples(self):
        manifest = ASSET_DIR / 'audio' / 'manifest.json'
        if not manifest.is_file():
            self.skipTest('no imported audio')
        game = dos_audio.open_dos_game(os.environ['POP2_DOS_GAME'])
        digitized = dos_audio.dat_resources(game.read('DIGISND.DAT'))
        speaker = dos_audio.dat_resources(game.read('IBMSND.DAT'))
        # Compressed (33, 34, 36, 51, 192) or looped differently (272) there:
        # matched otherwise (pop2.pc_speaker); 34 by its length, which a
        # compressed sound gives after its header.
        for cue, resource_id in pc_speaker.SPEAKER_EFFECTS.items():
            with self.subTest(cue=cue):
                body = digitized[('snd', resource_id)]
                with wave.open(str(ASSET_DIR / 'audio' / f'cue-{cue}.wav')) as reader:
                    samples = np.frombuffer(reader.readframes(reader.getnframes()), '<i2')
                if cue == 34:
                    self.assertEqual(int.from_bytes(body[10:12], 'little'), len(samples))
                if cue in (33, 34, 36, 51, 192, 272):
                    self.assertEqual(body[3], 8 if cue == 272 else 0xff)
                    continue
                mac = (samples.astype(int) // 64 + 128).astype(np.uint8).tobytes()
                self.assertEqual(body[3], 8)
                self.assertEqual(body[10:10 + len(mac)], mac)
        # The happy ending's sound in the cutscenes, by its length.
        cutscene = dos_audio.dat_resources(game.read('NISDIGI.DAT'))
        for mac_id, resource_id in pc_speaker.CUTSCENE_EFFECTS.items():
            with wave.open(str(ASSET_DIR / 'audio' / f'scene-1-{mac_id}.wav')) as reader:
                self.assertEqual(int.from_bytes(cutscene[('snd', resource_id)][10:12], 'little'), reader.getnframes())
        sounding = {resource_id for resource_id in pc_speaker.SPEAKER_EFFECTS.values()
                    if ('snd', resource_id) in speaker and pc_speaker.read(speaker[('snd', resource_id)]).sounding}
        self.assertEqual(len(sounding), 55)

    def test_every_speaker_sound_plays(self):
        game = dos_audio.open_dos_game(os.environ['POP2_DOS_GAME'])
        sounds = dos_audio.dat_resources(game.read('IBMSND.DAT'))
        self.assertEqual(len(sounds), 263)
        flying = pc_speaker.render(sounds[('snd', 10034)])
        self.assertAlmostEqual(flying.duration, 46.98, places=2)
        self.assertAlmostEqual(flying.cues['a'], 7.0, places=2)
        cutscenes = dos_audio.dat_resources(game.read('NISIBM.DAT'))
        # Every cutscene song but the final battle's 31030, and two sounds.
        self.assertEqual({resource_id for _tag, resource_id in cutscenes},
                         {resource_id for _tag, resource_id in dos_audio.dat_resources(game.read('NISMIDI.DAT'))}
                         - {31030} | {10049, 10545})
        opening = pc_speaker.render(cutscenes[('snd', 25010)])
        self.assertAlmostEqual(opening.duration, 61.91, places=2)
        self.assertEqual(sorted(opening.cues), list('abcdef'))
        for key, body in (*sounds.items(), *cutscenes.items()):
            with self.subTest(resource=key[1]):
                line = pc_speaker.timeline(pc_speaker.read(body))
                self.assertGreaterEqual(line.ticks, 0)
        # The cutscenes' sound 10049 beeps where the game's is silent.
        self.assertFalse(pc_speaker.read(sounds[('snd', 10049)]).sounding)
        self.assertTrue(pc_speaker.read(cutscenes[('snd', 10049)]).sounding)


if __name__ == '__main__':
    unittest.main()
