"""Short local fixtures for full run timing, soundtrack choices and device fallback."""

from dataclasses import replace
import errno
from io import BytesIO
import json
from pathlib import Path
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
import unittest
from unittest.mock import patch
import wave

import numpy as np
from PIL import Image

from pop2.clip_audio import SAMPLES
from pop2.clip_estimate import Footage
from pop2.clip_mix import Mix
from pop2.clip_mp4 import _write, check_device, command, encode
from pop2.clip_profiles import candidates, full_colour_profiles, video_options
from pop2.clip_settings import LABELS, Settings, installed_sources
from pop2.clip_stream import has_full_colour, header, name_tracks
from pop2.clip_video import Clip, encoder, spans
from pop2.cutscenes import CHAPTER_BY_KEY
from pop2.ghost_sound import MUSIC, SILENCE
from pop2.ghost_track import Track
from tests.test_ghost_track import TestResources, pose, segment


def box(tag, data):
    return struct.pack('>I', len(data) + 8) + tag + data


class SizeTests(unittest.TestCase):
    def test_partial_frames_visits_and_level_cuts_use_the_export_interval(self):
        track = Track()
        segment(track, 3, [pose(1), pose(1, duration=6), pose(2)])
        segment(track, 4, [pose(2), pose(3, duration=6)])
        for start in range(track.ticks):
            for stop in range(start + 1, track.ticks + 1):
                pictures = list(spans(track, start, stop))
                rooms = set()
                for tick, _ in pictures:
                    part = track.section_at(tick)
                    rooms.add((part.number, part.visit_at(tick - part.start)))
                clip = Footage.recording(track, start, stop)
                self.assertEqual((clip.seconds, clip.frames, clip.changes),
                                 ((stop - start) / 60, len(pictures), len(rooms) - 1))

    def test_equal_duration_can_include_more_motion_and_room_changes(self):
        options = Settings(4, 'Maximum', filter='shader_royale')
        fight = Footage(10, 100, 0)
        run = Footage(10, 120, 0)
        self.assertLess(fight.megabytes(options), run.megabytes(options))
        self.assertLess(run.megabytes(options), replace(run, changes=3).megabytes(options))

    def test_motion_sampling_is_bounded_and_stays_inside_the_trim(self):
        track = Track()
        part = segment(track, 6, [pose(1)] * 300 + [pose(1, x=i) for i in range(300)])
        with patch.object(part, 'pose_at', wraps=part.pose_at) as read:
            still = Footage.recording(track, 0, 1500)
        self.assertLessEqual(read.call_count, 64)
        moving = Footage.recording(track, 1500, 3000)
        self.assertEqual(still.frames, moving.frames)
        self.assertLess(still.megabytes(Settings()), moving.megabytes(Settings()))

    def test_story_includes_only_recorded_openings_and_reached_exits(self):
        from pop2.clip_story import INTRO

        track = Track()
        segment(track, 1, [pose(1)]).opening = bytes(20)
        segment(track, 2, [pose(1)]).opening = bytes(8)
        segment(track, 3, [pose(1)])
        plain = Footage.recording(track, 0, track.ticks)
        self.assertEqual((plain.opening, plain.exits, plain.chapters), (0, (), ()))
        story = Footage.recording(track, 0, track.ticks, [INTRO, CHAPTER_BY_KEY['voyage']])
        self.assertEqual(story, replace(plain, opening=28, exits=(1,), chapters=('intro', 'voyage')))
        options = Settings(tracks=('mac', 'dos-speaker'))
        self.assertLess(plain.megabytes(options), story.megabytes(options))
        self.assertLess(story.megabytes(replace(options, tracks=('dos-speaker', 'mac'))),
                        story.megabytes(options))
        self.assertEqual(story.megabytes(replace(options, tracks=('effects', 'mac'))),
                         story.megabytes(options))

    @patch('pop2.clip_profiles.hardware', lambda: ('nvenc',))
    def test_measured_windows_movies_with_five_tracks(self):
        # v0.9 exports, decimal MB. The story clock adds 1,475 untimed
        # gameplay updates plus 13 scenes to this 41:38 recording.
        run = Footage(2498, 29134, 276)
        story = replace(run, opening=28, exits=(1, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14),
                        chapters=('intro', 'voyage', 'discovery', 'tree1', 'carpet', 'vision', 'tree2',
                                  'horse', 'tree3', 'tower', 'spell', 'happy', 'credits'))
        original = Settings(tracks=tuple(LABELS))
        royale = replace(original, filter='shader_royale', quality='Maximum')
        self.assertAlmostEqual(run.megabytes(original), 615, delta=45)
        self.assertAlmostEqual(story.megabytes(royale), 6457, delta=320)

    def test_software_maximum_can_compress_clean_blocks_better_than_high(self):
        # Two packaged Windows exports of the same rooftop sequence.
        footage = Footage(30, 338, 3)
        high = Settings(4, 'High', 'CPU', tuple(LABELS))
        maximum = replace(high, quality='Maximum')
        with patch('pop2.clip_profiles.BUNDLED', True), patch('pop2.clip_profiles.sys.platform', 'win32'):
            self.assertAlmostEqual(footage.megabytes(maximum), 5.25, delta=.55)
            self.assertLess(footage.megabytes(maximum), footage.megabytes(high))
            self.assertGreater(footage.megabytes(replace(maximum, filter='shader_royale')),
                               footage.megabytes(maximum))

    def test_auto_accounts_for_software_full_colour_without_probing(self):
        film = Footage(30, 338, 3, chapters=('intro', 'voyage'))
        auto = Settings(4, 'Maximum', 'Auto', tuple(LABELS))
        with patch('pop2.clip_profiles.BUNDLED', True), \
                patch('pop2.clip_profiles.hardware', return_value=('videotoolbox',)), \
                patch('pop2.clip_profiles.cpu_profiles', return_value=('apple_cpu', 'vp9')), \
                patch('pop2.clip_profiles._cache', side_effect=AssertionError('Read the device cache')), \
                patch('subprocess.Popen', side_effect=AssertionError('Launched an encoder')):
            software = film.megabytes(replace(auto, encoder='CPU'))
            self.assertEqual(film.megabytes(auto), software)
            with patch('pop2.clip_profiles.hardware', return_value=('nvenc',)):
                self.assertGreater(film.megabytes(auto), software)

    def test_menu_calibration_does_not_change_rate_targets(self):
        for profile, settings, rate in (
                ('amf', Settings(4, 'Compact', filter='shader_royale'), '3025k'),
                ('videotoolbox', Settings(6, 'Maximum', filter='shader_royale'), '34M')):
            args = video_options(profile, settings)
            self.assertEqual(args[args.index('-b:v') + 1], rate)


class VideoTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.track = Track()
        self.part = segment(self.track, 4, [pose(2)] * 12 + [pose(3, duration=6)] * 10)

    def test_selected_primary_and_preferences_do_not_change_the_recording(self):
        path = self.root / 'classic'
        self.assertEqual(Settings.read(path).tracks, ('mac',))
        self.assertEqual(Settings().available(['effects']).tracks, ('effects',))
        effects = Settings(tracks=('effects',))
        effects.save(path)
        self.assertEqual(Settings.read(path).available(['mac', 'effects']), effects)
        settings = effects.include('mac').include('dos-sb', primary=True)
        self.assertEqual(settings.tracks, ('dos-sb', 'effects', 'mac'))
        settings.save(path)
        self.assertEqual(Settings.read(path), settings)
        self.assertEqual(settings.available(['mac']).tracks, ('effects', 'mac'))
        self.assertEqual(settings.include('dos-sb').include('mac').include('effects'), effects)
        self.assertFalse(path.exists())
        for data in ({'scale': 8}, {'encoder': '-y'}, {'tracks': ['mac'] * 2}, {'tracks': ['../user']}):
            with self.assertRaises((ValueError, TypeError)):
                Settings.parse({'tracks': ['effects'], **data})
        (self.root / 'video-settings.json').write_text('{"tracks":null}')
        self.assertEqual(Settings.read(path), Settings())

    def test_auto_probes_once_per_setting_and_keeps_cpu_available(self):
        path = self.root / 'devices.json'
        trials = []

        def trial(key, settings):
            trials.append(key)
            return {'nvenc': .2, 'amf': .5}.get(key)

        with patch('pop2.clip_profiles.hardware', return_value=('amf', 'nvenc', 'qsv')), \
                patch('pop2.clip_profiles.cpu_profiles', return_value=('software',)), \
                patch('pop2.hall_of_fame.HALL_PATH', path):
            for _ in range(2):
                result = candidates(__file__, Settings(), trial)
                self.assertEqual(result[0], 'nvenc')
                self.assertEqual(result[-1], 'software')
            self.assertEqual(trials, ['amf', 'nvenc', 'qsv'])
            self.assertEqual(candidates(__file__, Settings(encoder='CPU'), trial), ('software',))
            self.assertEqual(candidates(__file__, Settings(scale=6), lambda *_: None), ('software',))
            self.assertEqual(len(trials), 3)

    def test_auto_compares_a_slow_gpu_once_and_preserves_a_manual_gpu_choice(self):
        trials = []

        def speed(key, settings):
            trials.append(key)
            return .5 if key == 'amf' else (.3 if settings.scale == 6 else .45)

        with patch('pop2.clip_profiles.hardware', return_value=('amf',)), \
                patch('pop2.clip_profiles.cpu_profiles', return_value=('mediafoundation', 'vp9')), \
                patch('pop2.hall_of_fame.HALL_PATH', self.root / 'classic'):
            gpu = Settings(scale=6, encoder='GPU')
            self.assertEqual(candidates(__file__, gpu, speed)[0], 'amf')
            self.assertEqual(trials, ['amf'])
            for _ in range(2):
                self.assertEqual(candidates(__file__, Settings(scale=6), speed),
                                 ('mediafoundation', 'amf', 'vp9'))
                self.assertEqual(candidates(__file__, gpu, speed)[0], 'amf')
            self.assertEqual(trials, ['amf', 'mediafoundation'])
            self.assertEqual(candidates(__file__, Settings(scale=4), speed)[0], 'amf')
            self.assertEqual(trials, ['amf', 'mediafoundation'] * 2)

    # This quality ordering holds for NVIDIA. Clean VP9 is covered separately.
    @patch('pop2.clip_profiles.hardware', lambda: ('nvenc',))
    def test_estimates_include_each_track_and_grow_with_detail(self):
        options = Settings()
        all_audio = replace(options, tracks=tuple(LABELS))
        self.assertLess(options.size(30), options.size(31))
        self.assertAlmostEqual(all_audio.size(3600) - options.size(3600), 288)
        self.assertLess(replace(options, quality='Compact').size(3600), options.size(3600))
        self.assertLess(options.size(3600), replace(options, quality='Maximum').size(3600))
        self.assertLess(replace(options, scale=2).size(3600), options.size(3600))
        self.assertLess(options.size(3600), replace(options, scale=6).size(3600))

    def test_mask_estimates_allow_for_a_large_keyframe_and_the_chosen_chroma(self):
        for key in ('crt_mac', 'crt_arcade', 'shader_aperture', 'shader_royale', 'slang:' + 'f'*64):
            high = Settings(filter=key)
            compact = replace(high, quality='Compact')
            full = replace(high, quality='Maximum')
            self.assertLess(compact.size(60), high.size(60))
            self.assertLess(high.size(60), full.size(60))
            self.assertLess(Settings().size(60), high.size(60))
            self.assertLess(replace(full, scale=2).size(60), full.size(60))
            self.assertLess(full.size(60), replace(full, scale=6).size(60))
            self.assertGreater(high.size(1), high.size(60) / 60)
            self.assertEqual(full.size(0), 0)
        royale = Settings(6, 'Maximum', filter='shader_royale')
        self.assertGreater(royale.size(1/60), 8)
        self.assertLess(royale.size(2), 30)

    def test_filtered_quality_presets_leave_room_for_the_mask_at_six_times_size(self):
        compact = Settings(6, 'Compact', filter='shader_royale')
        for profile in ('amf', 'videotoolbox', 'apple_cpu'):
            def rate(options):
                args = video_options(profile, options)
                return int(args[args.index('-b:v') + 1][:-1])
            self.assertGreater(rate(compact), rate(replace(compact, filter='original')))
        for quality, qp in (('Compact', '20'), ('High', '12')):
            opts = replace(compact, quality=quality)
            args = video_options('nvenc', opts)
            self.assertEqual(args[args.index('-qp') + 1], qp)
            self.assertIn('nv12', args)
            self.assertNotIn('-qp', video_options('nvenc', replace(opts, filter='original')))

    def test_presets_scale_the_image_and_name_tracks_in_player_order(self):
        options = Settings(6, 'High', 'GPU', ('dos-mt32', 'effects'))
        args, _ = command('helper', self.root / 'movie.mp4', options, 'nvenc', 73, 15, 3)
        self.assertEqual(args[args.index('-vf') + 1],
                         'scale=iw*6:ih*6:flags=neighbor:out_color_matrix=bt709:out_range=tv')
        self.assertIn('p3', args)
        self.assertIn('handler_name=DOS - Roland MT-32', args)
        self.assertIn('title=PoP2Effects only', args)
        self.assertEqual(args[args.index('-disposition:a:0') + 1], 'default')
        self.assertEqual(args[args.index('-disposition:a:1') + 1], '0')
        for profile in ('nvenc', 'amf', 'qsv', 'x264', 'mediafoundation', 'videotoolbox', 'vp9'):
            self.assertEqual(len({tuple(video_options(profile, replace(options, quality=quality)))
                                  for quality in ('Compact', 'High', 'Maximum')}), 3)

    def test_compact_presets_keep_frame_timing_and_handle_pixel_art_at_each_scale(self):
        rates = []
        for scale in (2, 4, 6):
            settings = Settings(scale=scale, quality='Compact')
            amf = video_options('amf', settings)
            self.assertIn('vbr_peak', amf)
            self.assertEqual(amf[amf.index('-frame_skipping') + 1], '0')
            rates.append(int(amf[amf.index('-b:v') + 1].removesuffix('k')))
            cpu = video_options('mediafoundation', settings)
            self.assertEqual('-compression_level:v' in cpu, scale < 6)
            if scale == 4:
                nv = video_options('nvenc', settings)
                self.assertEqual(nv[nv.index('-cq') + 1], '20')
        self.assertLess(rates[0], rates[1])
        self.assertLess(rates[1], rates[2])

    def test_maximum_only_requests_strict_444_on_capable_profiles(self):
        opts = Settings(quality='Maximum')
        with patch('pop2.clip_profiles.hardware', return_value=('nvenc', 'qsv', 'amf')), \
                patch('pop2.clip_profiles.cpu_profiles', return_value=('mediafoundation', 'vp9')):
            self.assertEqual(list(full_colour_profiles(opts)), ['nvenc', 'vp9'])
            self.assertEqual(list(full_colour_profiles(replace(opts, encoder='CPU'))), ['vp9'])
            for quality in ('Compact', 'High'):
                self.assertEqual(list(full_colour_profiles(replace(opts, quality=quality))), [])
        for profile in ('nvenc', 'x264', 'vp9'):
            args, _ = command('helper', 'movie.mp4', opts, profile, 73, 15, 3, full_colour=True)
            self.assertEqual(args[args.index('-pix_fmt') + 1], '+yuv444p')
            self.assertTrue(args[args.index('-vf') + 1].endswith(',format=yuv444p'))
        with self.assertRaises(ValueError):
            video_options('amf', opts, full_colour=True)

    def test_maximum_preserves_dense_masks_and_repeated_original_pixels(self):
        opts = Settings(quality='Maximum')
        crt = replace(opts, filter='shader_royale')
        nv = video_options('nvenc', crt, full_colour=True)
        self.assertIn('constqp', nv)
        self.assertEqual(nv[nv.index('-qp') + 1], '8')
        self.assertNotIn('-cq', nv)
        flat = video_options('vp9', opts, full_colour=True)
        self.assertEqual(flat[flat.index('-lossless') + 1], '1')
        self.assertEqual(flat[flat.index('-tune-content') + 1], 'screen')
        self.assertNotIn('-lossless', video_options('vp9', crt, full_colour=True))
        self.assertNotIn('-lossless', video_options('vp9', opts))

    def test_full_colour_fallback_reports_what_was_saved(self):
        opts = Settings(quality='Maximum')
        sample = Clip(self.track, TestResources(), 0, self.track.ticks, settings=opts)
        path = self.root / 'archive.mp4'
        reports = []

        def encode(binary, dest, settings, profile, totals, pictures, *, full_colour):
            dest.write_bytes(b'failed' if full_colour else b'compatible')
            return not full_colour

        with patch('pop2.clip_video.encoder', return_value='helper'), \
                patch('pop2.clip_mp4.full_colour_profiles', return_value=('nvenc', 'vp9')), \
                patch('pop2.clip_mp4.candidates', return_value=('mediafoundation',)), \
                patch('pop2.clip_mp4.encode', side_effect=encode):
            sample.export(path, report=reports.append)
        self.assertEqual(reports, ['NVIDIA  4:4:4', 'CPU  4:4:4', 'CPU  4:2:0'])
        self.assertEqual(path.read_bytes(), b'compatible')

    def test_only_the_first_video_sample_description_can_confirm_full_colour(self):
        avc = bytes.fromhex('01f4001fffe1000567f4001f9101000268effff8f800')
        vp9 = bytes.fromhex('01000000011f860202010000')
        decoy = box(b'mdat', box(b'avcC', avc) + box(b'vpcC', vp9))
        path = self.root / 'clip.mp4'

        def track(codec, tag, body):
            entry = box(codec, bytes(78) + box(tag, body))
            samples = box(b'stsd', struct.pack('>II', 0, 1) + entry)
            return box(b'trak', box(b'mdia', box(b'minf', box(b'stbl', samples))))

        for codec, tag, valid, invalid in (
                (b'avc1', b'avcC', avc, avc[:-4] + b'\xfd\xf8\xf8\x00'),
                (b'vp09', b'vpcC', vp9, bytes.fromhex('01000000001f800202010000'))):
            good = track(codec, tag, valid)
            path.write_bytes(decoy + box(b'moov', good))
            self.assertTrue(has_full_colour(path))
            for bad in (invalid, valid[:6], b''):
                path.write_bytes(decoy + box(b'moov', track(codec, tag, bad) + good))
                self.assertFalse(has_full_colour(path))

    def test_closing_a_stopped_encoder_preserves_the_original_filter_error_or_cancellation(self):
        from pop2.clip_filters import FilterError
        from pop2.clip_video import Cancelled

        class BufferedInput(BytesIO):
            def close(self):
                if not self.closed:
                    super().close()
                    raise self.error

        def pictures(error):
            raise error
            yield

        for error in (FilterError('changed'), Cancelled(), BrokenPipeError()):
            with self.subTest(error=type(error)), patch('pop2.clip_mp4.subprocess.Popen') as popen:
                context = popen.return_value
                process = context.__enter__.return_value
                process.poll.return_value = None
                process.stdin = BufferedInput()
                process.stdin.error = (OSError(errno.EINVAL, 'Stopped Windows pipe') if isinstance(error, BrokenPipeError)
                                       else BrokenPipeError('Buffered header flushed after encoder stopped'))
                context.__exit__.side_effect = lambda *args: process.stdin.close()
                args = 'helper', self.root/'movie.mp4', Settings(filter='shader_royale'), 'vp9', (6, 1, 6)
                if isinstance(error, BrokenPipeError):
                    self.assertFalse(encode(*args, pictures(error)))
                else:
                    with self.assertRaises(type(error)) as raised:
                        encode(*args, pictures(error))
                    self.assertIs(raised.exception, error)
                process.kill.assert_called_once()
                self.assertTrue(process.stdin.closed)

    def test_closed_encoder_stdin_can_report_einval_on_write_or_final_flush(self):
        args = 'helper', self.root / 'movie.mp4', Settings(), 'vp9', (5, 1, 5)
        for operation in ('write', 'close'):
            with self.subTest(operation=operation), patch('pop2.clip_mp4.subprocess.Popen') as popen:
                process = popen.return_value.__enter__.return_value
                getattr(process.stdin, operation).side_effect = OSError(errno.EINVAL, 'Driver stopped')
                self.assertFalse(encode(*args, [(b'picture', 5, (b'audio',))], probe=True))
        with patch('pop2.clip_mp4.subprocess.Popen') as popen:
            process = popen.return_value.__enter__.return_value
            process.stdin.write.side_effect = OSError(errno.ENOSPC, 'Disk full')
            with self.assertRaises(OSError) as raised:
                encode(*args, (), probe=True)
            self.assertEqual(raised.exception.errno, errno.ENOSPC)

    def test_pipe_runs_ahead_by_at_most_four_and_preserves_every_byte(self):
        rendered, writing, release = [], Event(), Event()
        samples = [(bytes([i]) * 100, d, (bytes([i]) * d,)) for i, d in enumerate([5, 6, 6, 5, 2])]

        class Output(BytesIO):
            probe = False

            def write(self, data):
                if data is samples[0][0] and not self.probe:
                    writing.set()
                    if not release.wait(3):
                        raise TimeoutError('The next picture did not overlap the write')
                return super().write(data)

        def replay():
            for i, picture in enumerate(samples):
                if i == 1:
                    self.assertTrue(writing.wait(3))
                if i == 3:
                    release.set()
                rendered.append(i)
                yield picture

        expected = Output()
        expected.probe = True
        _write(expected, 1024, 1, samples)
        actual = Output()
        _write(actual, 1024, 1, replay())
        self.assertEqual(rendered, list(range(len(samples))))
        self.assertEqual(actual.getvalue(), expected.getvalue())

        class Broken(Output):
            def write(self, data):
                if data is samples[0][0]:
                    raise BrokenPipeError()
                return super().write(data)

        rendered.clear()
        with self.assertRaises(BrokenPipeError):
            _write(Broken(), 0, 1, replay())
        self.assertLessEqual(len(rendered), 4)

    def test_probe_excludes_the_driver_start_and_final_flush(self):
        clock = 0

        def encode(binary, path, options, profile, totals, pictures, *, probe):
            nonlocal clock
            self.assertTrue(probe)
            for i, _ in enumerate(pictures):
                if i == 0 and profile == 'nvenc':
                    clock += 1000  # slow driver start
                clock += 1 if profile == 'nvenc' else 2
            if profile == 'nvenc':
                clock += 1000  # slow final flush
            return True

        with patch('pop2.clip_mp4.encode', side_effect=encode), \
                patch('pop2.clip_mp4.time.perf_counter', side_effect=lambda: clock):
            discrete = check_device('helper', self.root, Settings(), 'nvenc')
            integrated = check_device('helper', self.root, Settings(), 'amf')
        self.assertGreater(discrete, 0)
        self.assertEqual(integrated, discrete * 2)

    def test_mpv_titles_keep_offsets_and_ignore_lookalikes_in_video_payload(self):
        path = self.root / 'movie.mp4'
        labels = list(LABELS.values())
        tracks = b''.join(box(b'trak', box(b'udta', box(b'name', b'PoP2' + s.encode()))) for s in labels)
        payload = box(b'mdat', box(b'name', b'PoP2Macintosh'))
        raw = box(b'moov', box(b'trak', b'') + tracks) + payload
        path.write_bytes(raw)
        name_tracks(path, labels)
        result = path.read_bytes()
        self.assertEqual(len(raw), len(result))
        self.assertTrue(result.endswith(payload))
        for label in labels:
            self.assertIn(b'\xa9nam' + struct.pack('>HH', len(label), 0x15c7) + label.encode(), result)
        for partial in (raw[:-3], raw[1:], payload):
            path.write_bytes(partial)
            with self.assertRaises(ValueError):
                name_tracks(path, labels)

    def test_single_picture_supplies_a_rate_even_when_there_are_no_two_timestamps(self):
        # Windows Media Foundation refuses the Matroska time base as a
        # nominal rate. DefaultDuration is in nanoseconds per picture.
        self.assertIn(b'\x23\xe3\x83\x10\x00\x00\x04' + struct.pack('>I', round(1e9 / 12)), header(1))

    @unittest.skipUnless(encoder() and shutil.which('ffprobe'), 'MP4 encoder and probe required')
    def test_shortest_cut_is_one_tick_in_both_streams(self):
        sample = Clip(self.track, TestResources(), 2, 3)
        dest = self.root / 'one tick.mp4'
        with patch('pop2.clip_video.clean_frame', return_value=Image.new('RGB', (512, 384))):
            sample.export(dest)
        streams = json.loads(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(dest)], timeout=25))['streams']
        self.assertEqual(len(streams), 2)
        for stream in streams:
            self.assertAlmostEqual(float(stream['duration']), 1 / 60, delta=.002)

    def bank(self, source, value):
        folder = self.root / source
        folder.mkdir(exist_ok=True)
        name = 'test.wav'
        with wave.open(str(folder / name), 'wb') as sound:
            sound.setparams((1, 2, 48000, 0, 'NONE', ''))
            sound.writeframes(np.full(2 * 48000, value, dtype='<i2').tobytes())
        entry = dict(file=name, duration=2, kind='midi')
        (folder / 'manifest.json').write_text(json.dumps({'schema': 1, 'cues': {'24': entry}}))

    def test_music_offset_silence_and_separate_effects_across_windows(self):
        self.assertEqual(installed_sources(self.root), ('effects',))
        self.bank('', 3000)
        self.bank('dos-sb', 5000)
        self.assertEqual(installed_sources(self.root), ('mac', 'dos-sb', 'effects'))
        self.part.stage.sounds = [(0, [(MUSIC, 24, 70)]), (12, [(SILENCE, 0, 0)])]
        mixer = Mix(self.track, ('mac', 'dos-sb', 'effects'), directory=self.root)
        whole = mixer.window(0, 120)
        left, right = mixer.window(0, 19), mixer.window(19, 120)
        for i, value in enumerate((2100, 3500, 0)):
            self.assertEqual(whole[i], bytes(left[i]) + bytes(right[i]))
            samples = np.frombuffer(whole[i], '<i2').reshape(-1, 2)
            self.assertTrue((samples[:50 * SAMPLES] == value).all())
            self.assertFalse(samples[50 * SAMPLES:].any())
        self.assertFalse(mixer.missing)
        self.part.stage.sounds = [(0, [(MUSIC, 24, -2)]), (3, [(SILENCE, 0, 0)])]
        sound = Mix(self.track, ('mac',), directory=self.root).window(0, 25)[0]
        self.assertFalse(any(sound[:2 * SAMPLES * 4]))
        self.assertTrue(any(sound[2 * SAMPLES * 4:15 * SAMPLES * 4]))
        self.assertFalse(any(sound[15 * SAMPLES * 4:]))

    def test_full_disk_stops_retries_without_replacing_an_old_video(self):
        clip = Clip(self.track, TestResources(), 0, self.track.ticks, full=True)
        path = self.root / 'old.mp4'
        path.write_bytes(b'old')
        with patch('pop2.clip_video.encoder', return_value='helper'), \
                patch('pop2.clip_mp4.candidates', return_value=('nvenc', 'x264')), \
                patch('pop2.clip_mp4.encode', return_value=False) as run, \
                patch('pop2.clip_mp4.shutil.disk_usage') as disk:
            disk.return_value.free = 0
            with self.assertRaises(OSError) as caught:
                clip.export(path)
        self.assertEqual(caught.exception.errno, errno.ENOSPC)
        self.assertEqual(run.call_count, 1)
        self.assertEqual(path.read_bytes(), b'old')
        self.assertEqual(list(self.root.iterdir()), [path])

    def test_only_explicit_full_mp4_can_exceed_the_trim_limit(self):
        segment(self.track, 5, [pose(3)] * 470)
        full = Clip(self.track, TestResources(), 0, self.track.ticks, full=True)
        with self.assertRaises(ValueError):
            full.export(self.root / 'run.avi')
        with self.assertRaises(ValueError):
            list(spans(self.track, 0, self.track.ticks))
        self.assertEqual(sum(d for t, d in spans(self.track, 0, self.track.ticks, full=True)), self.track.ticks)
        dest = self.root / 'run.mp4'
        dest.write_bytes(b'old')
        with patch('pop2.clip_video.encoder', return_value='helper'), \
                patch('pop2.clip_mp4.encode', return_value=False):
            with self.assertRaises(OSError):
                full.export(dest)
        self.assertEqual(dest.read_bytes(), b'old')
        self.assertEqual(list(self.root.iterdir()), [dest])

    @unittest.skipUnless(encoder() and shutil.which('ffprobe'), 'MP4 encoder and probe required')
    def test_prepacked_video_keeps_bt709_when_the_scaler_passes_frames_through(self):
        # A saturated green distinguishes the two matrices. Reading the
        # same YUV values as BT.601 adds red and brightens the picture.
        size = 1024 * 768

        def green(video, image):
            samples = size if video.packing == 'I444' else size // 4
            return bytes([147]) * size + bytes([56]) * samples + bytes([43]) * samples

        for quality in ('High', 'Maximum'):
            with self.subTest(quality=quality):
                settings = Settings(scale=2, quality=quality, encoder='CPU', filter='crt_mac')
                clip = Clip(self.track, TestResources(), 0, 15, settings=settings)
                path = self.root / (quality + '.mp4')
                with patch('pop2.clip_video.clean_frame', return_value=None), \
                        patch('pop2.clip_filters.VideoFilter.render', green):
                    clip.export(path)
                video = json.loads(subprocess.check_output(
                    ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)], timeout=25))['streams'][0]
                self.assertEqual(video.get('color_space'), 'bt709')
                self.assertEqual(video.get('color_range'), 'tv')
                first = subprocess.check_output(
                    [encoder(), '-v', 'error', '-i', str(path), '-frames:v', '1',
                     '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], timeout=20)
                np.testing.assert_allclose(list(first[:3]), [0, 214, 0], atol=5)

    @unittest.skipUnless(encoder() and shutil.which('ffprobe'), 'MP4 encoder and probe required')
    def test_vfr_and_five_stereo_tracks_including_a_cut_frame_and_last_fight(self):
        path = self.root / 'verified.mp4'
        options = Settings(scale=2, encoder='CPU', tracks=tuple(LABELS))
        sample = Clip(self.track, TestResources(), 48, 120, settings=options)
        image = Image.new('RGB', (512, 384), '#d34424')
        image.paste('#4068a2', (0, 192, 512, 384))
        with patch('pop2.clip_video.clean_frame', return_value=image) as render:
            self.assertFalse(sample.export(path))
        observed = json.loads(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_streams', '-show_packets', '-of', 'json', str(path)], timeout=25))
        video, *sound = observed['streams']
        self.assertEqual((video['width'], video['height']), (1024, 768))
        self.assertEqual(video['color_space'], 'bt709')
        self.assertEqual(video['color_range'], 'tv')
        self.assertEqual(video['color_primaries'], 'bt709')
        self.assertEqual(video['color_transfer'], 'bt709')
        self.assertEqual([s['tags']['handler_name'] for s in sound], list(LABELS.values()))
        self.assertEqual([s['tags']['language'] for s in sound], ['eng'] * len(LABELS))
        data = path.read_bytes()
        for label in LABELS.values():
            self.assertIn(b'\xa9nam' + struct.pack('>HH', len(label), 0x15c7) + label.encode(), data)
        self.assertEqual([s['disposition']['default'] for s in sound], [1, 0, 0, 0, 0])
        for stream in observed['streams']:
            self.assertAlmostEqual(float(stream['duration']), 1.2, delta=.002)
        frames = [p for p in observed['packets'] if p['stream_index'] == 0]
        self.assertEqual(len(frames), render.call_count)
        self.assertEqual([p['pts'] for p in frames], [(t - 48) * 1000 for t, _ in spans(self.track, 48, 120)])
        pixels = subprocess.check_output([encoder(), '-v', 'error', '-i', str(path), '-frames:v', '1',
                                          '-vf', 'scale=1:2', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], timeout=20)
        self.assertGreater(pixels[0], pixels[2])
        self.assertLess(pixels[3], pixels[5])
        first = subprocess.check_output([encoder(), '-v', 'error', '-i', str(path), '-frames:v', '1',
                                         '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'], timeout=20)
        sample = np.frombuffer(first, 'u1').reshape(768, 1024, 3)
        np.testing.assert_allclose(sample[[192, 576], 512], [[211, 68, 36], [64, 104, 162]], atol=6)
