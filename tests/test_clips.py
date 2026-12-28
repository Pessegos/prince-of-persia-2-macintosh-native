"""Bounded clip timing, independent audio and portable container checks."""

import json
from pathlib import Path
import subprocess
from struct import unpack_from
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np
from PIL import Image

from pop2.clip_audio import MAX_TICKS, RATE, SAMPLES, mix_effects, preview_sound
from pop2.clip_menu import ClipMenu, suggestion
from pop2.clip_video import Cancelled, Clip, encoder, encoder_environment, spans
from pop2.ghost_highlights import Highlights, Moment
from pop2.ghost_sound import AMBIENT, BAT, HOLD, MIXED, MUSIC, START, STOP
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_ghost_track import TestResources, pose, segment


class ClipTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.track = Track()
        self.part = segment(self.track, 4, [pose(2)] * 12 + [pose(3, duration=6)] * 10)

    def test_bundled_linux_export_uses_system_libraries_only_in_the_child(self):
        import os
        import sys

        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, 'platform', 'linux'), \
                patch.dict(os.environ, {'LD_LIBRARY_PATH': '/game', '_PYI_TEST': '1'}, clear=True):
            self.assertNotIn('LD_LIBRARY_PATH', encoder_environment())
            os.environ['LD_LIBRARY_PATH_ORIG'] = '/local/lib'
            env = encoder_environment()
            self.assertEqual(env['LD_LIBRARY_PATH'], '/local/lib')
            self.assertNotIn('_PYI_TEST', env)
            self.assertEqual(os.environ['LD_LIBRARY_PATH'], '/game')

    def test_portable_mp4_uses_only_the_packaged_program_even_if_path_has_ffmpeg(self):
        import os

        name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
        other = self.directory / name
        other.touch()
        other.chmod(0o755)
        code = self.directory / 'Game with spaces' / '_internal'
        with patch.dict(os.environ, {'PATH': str(self.directory)}), \
                patch('pop2.clip_video.CODE_DIR', code), patch('pop2.clip_video.BUNDLED', True):
            self.assertIsNone(encoder())
            helper = code / 'vendor' / 'ffmpeg' / name
            helper.parent.mkdir(parents=True)
            helper.touch()
            helper.chmod(0o755)
            self.assertEqual(Path(encoder()), helper)
            with patch('pop2.clip_video.BUNDLED', False):
                self.assertEqual(Path(encoder()), other)

    def test_bundled_profiles_and_short_media_foundation_audio(self):
        from pop2.clip_profiles import audio_options, cpu_profiles, hardware

        with patch('pop2.clip_profiles.BUNDLED', True):
            for system, expected in (('win32', ('mediafoundation', 'vp9')),
                                     ('darwin', ('apple_cpu', 'vp9')), ('linux', ('vp9',))):
                with patch('sys.platform', system):
                    self.assertEqual(cpu_profiles(), expected)
                    self.assertTrue(hardware())
        options, prime = audio_options('mediafoundation', SAMPLES)
        self.assertEqual(prime, 1024)
        self.assertIn(f"setts=ts=TS-1024:duration='min(1024,{1024 + SAMPLES}-PTS)'", options)
        for profile in ('videotoolbox', 'vp9', 'x264'):
            self.assertEqual(audio_options(profile, SAMPLES)[1], 0)

    def test_unavailable_native_encoder_restarts_frames_once_but_never_retries_cancellation(self):
        from pop2.clip_mp4 import export_mp4

        attempts = []

        def encode(binary, path, settings, profile, totals, frames, *, full_colour):
            self.assertFalse(full_colour)
            attempts.append((profile, next(frames)))
            return profile == 'vp9'

        clip = Clip(self.track, TestResources(), 0, 120)
        path = self.directory / 'clip.mp4'

        def run():
            return export_mp4(clip, 'helper', path, [(0, 5)], clip.settings, None, None)

        def pictures(*args):
            yield from (1, 2)

        with patch('pop2.clip_mp4.candidates', return_value=('mediafoundation', 'vp9')), \
                patch('pop2.clip_mp4._pictures', side_effect=pictures), \
                patch('pop2.clip_mp4.encode', side_effect=encode) as attempt:
            self.assertFalse(run())
            self.assertEqual(attempts, [('mediafoundation', 1), ('vp9', 1)])
            for error in (Cancelled, OSError):
                attempt.reset_mock()
                attempt.side_effect = error()
                with self.assertRaises(error):
                    run()
                attempt.assert_called_once()

    def test_exact_timing_even_when_cut_in_a_frame_or_across_levels(self):
        segment(self.track, 5, [pose(4)] * 4)
        self.assertEqual(list(spans(self.track, 56, 68)), [(56, 4), (60, 6), (66, 2)])
        self.assertEqual(list(spans(self.track, 115, 124)), [(115, 5), (120, 4)])
        for start, stop in ((0, 0), (-1, 0), (120, 150), (13, 1)):
            with self.assertRaises(ValueError):
                list(spans(self.track, start, stop))
        long = Track()
        segment(long, 3, [pose(0)] * 600)
        with self.assertRaises(ValueError):
            list(spans(long, 0, MAX_TICKS + 1))

    def test_death_highlight_and_montage_suggestions(self):
        view = RouteViewer(self.track, TestResources(), timelines={self.track: Highlights(self.track, ending='death')})
        self.addCleanup(view.close)
        self.assertEqual(suggestion(view), (0, 120))
        track = Track()
        segment(track, 4, [pose(0)] * 600)
        view = RouteViewer(track, TestResources())
        self.addCleanup(view.close)
        view.selected = Moment(2200, 4, 'bookmark')
        start, end = suggestion(view)
        self.assertTrue(start < 2200 < end)
        self.assertEqual(end - start, 540)
        view.watch_highlights()
        self.assertEqual(suggestion(view), (view.reel.clip.start, view.reel.clip.stop))

    def test_step_exact_boundaries_and_trim_limits(self):
        track = Track()
        segment(track, 2, [pose(2)] * 24)
        segment(track, 3, [pose(3, duration=6)] * 400)
        panel = ClipMenu.__new__(ClipMenu)
        panel.track, panel.start, panel.stop = track, 120, 540
        panel.update_previews = lambda: None
        panel.window()
        panel.nudge('start', -1)
        self.assertEqual(panel.start, 115)
        panel.nudge('start', 1)
        panel.nudge('start', 1)
        self.assertEqual(panel.start, 126)
        panel.set_edge('stop', 9000)
        self.assertEqual(panel.stop - panel.start, MAX_TICKS)
        panel.set_edge('start', 9999)
        self.assertLess(panel.start, panel.stop)
        self.assertIn(panel.start, range(panel.left, panel.right))

    def write_bank(self):
        manifest = {'cues': {
            '7': {'kind': 'pcm', 'mode': 1, 'file': 'cue-7.wav'},
            '23': {'kind': 'pcm', 'mode': 0, 'file': 'cue-7.wav'},
            '150': {'kind': 'midi', 'mode': 0, 'file': 'forbidden.wav'},
            '19': {'kind': 'pcm', 'mode': 1, 'file': '../outside.wav'}}}
        (self.directory / 'manifest.json').write_text(json.dumps(manifest))
        with wave.open(str(self.directory / 'cue-7.wav'), 'wb') as sound:
            sound.setparams((1, 2, RATE, 0, 'NONE', ''))
            sound.writeframes(np.full(RATE, 1200, dtype='<i2').tobytes())

    def test_effect_tails_across_trim_matching_stop_and_no_song_even_with_a_forged_start(self):
        self.write_bank()
        self.part.stage.sounds = [(1, [(MUSIC, 150, 0), (AMBIENT, 150, 0), (START, 7, MIXED)]),
                                  (3, [(HOLD, 7, MIXED)]), (5, [(STOP, 7, 0)])]
        audio, missing = mix_effects(self.track, 0, 120, self.directory)
        self.assertFalse(missing)
        samples = np.frombuffer(audio, '<i2').reshape(-1, 2)
        self.assertEqual(samples.shape, (2 * RATE, 2))
        self.assertFalse(samples[:5 * SAMPLES].any())
        self.assertTrue((samples[5 * SAMPLES:25 * SAMPLES] == 1200).all())
        self.assertFalse(samples[25 * SAMPLES:].any())
        chunk, _ = mix_effects(self.track, 11, 34, self.directory)
        self.assertEqual(chunk, audio[11 * SAMPLES * 4:34 * SAMPLES * 4])
        self.part.stage.sounds = [(0, [(START, 150, MIXED), (START, 19, MIXED)])]
        with patch('pop2.clip_audio.wave.open', side_effect=AssertionError('unexpected sample')):
            silent, missing = mix_effects(self.track, 0, 120, self.directory)
        self.assertTrue(missing)
        self.assertFalse(any(silent))

    def test_preview_plays_the_export_mix_on_a_private_channel_even_when_trimmed_mid_effect(self):
        self.write_bank()
        self.part.stage.sounds = [(0, [(MUSIC, 150, 0), (START, 7, MIXED)]), (4, [(STOP, 7, 0)])]
        soundtrack = Mock()
        engine = soundtrack.engine
        engine.directory = self.directory
        engine.bus_volume.return_value = .25
        channel = Mock()
        engine.playback.channels = {'effect': channel}
        result = preview_sound(self.track, 12, 31, soundtrack, False)
        self.assertIs(result, channel)
        channel.set_volume.assert_called_once_with(.25)
        channel.play.assert_called_once_with(engine.playback.mixer.Sound.return_value)
        with wave.open(engine.playback.mixer.Sound.call_args.kwargs['file'], 'rb') as sound:
            samples = sound.readframes(sound.getnframes())
            expected, missing = mix_effects(self.track, 12, 31, self.directory)
            self.assertFalse(missing)
            self.assertEqual(samples, expected)
            self.assertTrue(any(samples[:8 * SAMPLES * 4]))
            self.assertFalse(any(samples[8 * SAMPLES * 4:]))

    def test_mode_zero_digital_effect_is_a_sound_and_a_midi_cue_never_is(self):
        self.write_bank()
        self.part.stage.sounds = [(0, [(MUSIC, 150, 0), (START, 23, MIXED)])]
        pcm, missing = mix_effects(self.track, 0, 60, self.directory)
        self.assertFalse(missing)
        self.assertTrue((np.frombuffer(pcm, '<i2') == 1200).all())

    def test_effect_ambience_follows_local_viewer_and_does_not_change_the_recording(self):
        self.part.stage.sounds = [(0, [(BAT, 0, -900)])]
        audible, _ = mix_effects(self.track, 0, 60, self.directory)
        silent, _ = mix_effects(self.track, 0, 60, self.directory, ambience=False)
        self.assertFalse(any(silent))
        stereo = np.abs(np.frombuffer(audible, '<i2').reshape(-1, 2))
        self.assertGreater(stereo[:, 0].sum(), stereo[:, 1].sum())
        self.assertEqual(self.part.stage.sounds, [(0, [(BAT, 0, -900)])])

    def test_avi_contains_indexed_mjpeg_and_frame_aligned_pcm_without_an_encoder(self):
        dest = self.directory / 'test.avi'
        frame = Image.new('RGB', (512, 384), 'red')
        with patch('pop2.clip_video.clean_frame', return_value=frame) as paint, \
                patch('pop2.clip_video.encoder', side_effect=AssertionError('external encoder')):
            Clip(self.track, TestResources(), 50, 72).export(dest)
        self.assertEqual(paint.call_count, 4)
        data = dest.read_bytes()
        self.assertEqual(data[:4], b'RIFF')
        self.assertEqual(unpack_from('<I', data, 4)[0] + 8, len(data))
        self.assertIn(b'vidsMJPG', data)
        first = data.index(b'movi')
        index = data.rindex(b'idx1')
        entries = [unpack_from('<4sIII', data, i) for i in range(index + 8, len(data), 16)]
        self.assertEqual(len(entries), 22 * 2)
        pictures = []
        for i, (tag, flags, offset, size) in enumerate(entries):
            self.assertEqual(unpack_from('<4sI', data, first + offset), (tag, size))
            self.assertEqual(tag, b'01wb' if i % 2 else b'00dc')
            if tag == b'00dc':
                if size:
                    self.assertEqual(flags, 0x10)
                    self.assertEqual(data[first + offset + 8:first + offset + 10], b'\xff\xd8')
                    pictures.append(i // 2)
                else:
                    self.assertEqual(flags, 0)
            else:
                self.assertEqual((tag, size), (b'01wb', SAMPLES * 4))
        self.assertEqual(pictures, [0, 5, 10, 16, 20, 21])

    @unittest.skipUnless(encoder(), 'FFmpeg needed to verify playback of the portable AVI')
    def test_avi_reader_shows_each_pose_for_exactly_its_ticks_including_the_last(self):
        dest = self.directory / 'mixed.avi'
        pictures = [Image.new('RGB', (512, 384), (shade,) * 3) for shade in (30, 95, 155, 225)]
        with patch('pop2.clip_video.clean_frame', side_effect=pictures):
            Clip(self.track, TestResources(), 50, 72).export(dest)
        decoded = subprocess.check_output(
            [encoder(), '-nostdin', '-v', 'error', '-i', str(dest), '-map', '0:v',
             '-vf', 'fps=60,scale=1:1,format=gray', '-f', 'rawvideo', '-'], timeout=20)
        self.assertEqual(len(decoded), 22)
        self.assertEqual([i for i in range(1, len(decoded)) if decoded[i] != decoded[i - 1]], [5, 10, 16])
        self.assertEqual(sorted(decoded), list(decoded))

    def test_cancelled_and_failed_exports_do_not_replace_an_existing_video(self):
        dest = self.directory / 'kept.avi'
        dest.write_bytes(b'old')

        def cancel(fraction):
            if fraction >= .5:
                raise Cancelled

        clip = Clip(self.track, TestResources(), 0, 120)
        with patch('pop2.clip_video.clean_frame', return_value=Image.new('RGB', (512, 384))):
            with self.assertRaises(Cancelled):
                clip.export(dest, progress=cancel)
        with patch('pop2.clip_video.clean_frame', side_effect=OSError):
            with self.assertRaises(OSError):
                clip.export(dest)
        with self.assertRaises(ValueError):
            clip.export(self.directory / 'data.sav')
        self.assertEqual(list(self.directory.iterdir()), [dest])
        self.assertEqual(dest.read_bytes(), b'old')
