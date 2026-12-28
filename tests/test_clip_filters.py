"""Replay filters never take executable choices from a recording."""

from contextlib import closing
from dataclasses import asdict, replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from pop2.clip_filters import FilterError, VideoFilter, available_filters
from pop2.clip_mp4 import command
from pop2.clip_settings import Settings
from pop2.clip_stream import header
from pop2.clip_video import Cancelled, Clip
from pop2.clip_worker import Renderer
from pop2.ghost_track import Track
from pop2.slang import SHIPPED
from pop2.video_jobs import Job
from tests.test_ghost_track import TestResources, pose, segment


class FilterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        track = Track()
        segment(track, 4, [pose(2), pose(3), pose(3)])
        segment(track, 5, [pose(4, duration=6), pose(4, duration=6)])
        self.clip = Clip(track, TestResources(), 22, 27, settings=Settings(filter='shader_royale'))
        self.frame = Image.new('RGB', (512, 384))
        self.dll = self.root / 'librashader.dll'
        self.shaders = self.root / 'shaders_slang'

    def test_old_preferences_preserve_audio_and_default_to_original(self):
        options = Settings.parse({'tracks': ['mac', 'effects'], 'quality': 'Maximum'})
        self.assertEqual(options, Settings(4, 'Maximum', 'Auto', ('mac', 'effects')))
        for key in ('crt_mac', 'crt_arcade', *SHIPPED, 'slang:' + 'b'*64):
            filtered = replace(options, filter=key)
            path = self.root / 'classic'
            filtered.save(path)
            self.assertEqual(Settings.read(path), filtered)
            self.assertEqual(filtered.available(['effects']).filter, key)
        for bad in (None, '', 'sharp', 'slang:1', 'slang:' + 'g'*64, '--help', '../crt.slangp', []):
            with self.assertRaises(ValueError):
                Settings(filter=bad)

    def test_only_accepted_custom_choices_can_supply_a_path(self):
        path = self.root / 'Custom.slangp'
        custom = SimpleNamespace(action='shader_file', name='Custom', path=path,
                                 worker=SimpleNamespace(fingerprint='a' * 64))
        royale = SimpleNamespace(action='shader_royale', worker=SimpleNamespace(fingerprint=SHIPPED['shader_royale']))
        session = SimpleNamespace(shortcuts=tuple(SHIPPED), prepared=[royale], candidate=custom)
        self.assertEqual(tuple(available_filters(None)), ('original', 'crt_mac', 'crt_arcade'))
        self.assertEqual(tuple(available_filters(session)), ('original', 'crt_mac', 'crt_arcade', *SHIPPED))
        session.prepared.append(custom)
        choices = available_filters(session)
        key = 'slang:' + 'a' * 64
        self.assertEqual(choices[key], ('Custom', str(path)))
        self.assertNotIn('Custom.slangp', json.dumps(asdict(Settings(filter=key))))
        with patch('pop2.clip_filters.installation', return_value=(self.dll, self.shaders)), \
                patch('pop2.slang.worker.Presenter') as start:
            for bad in ('', 'relative.slangp', str(self.dll)):
                clip = replace(self.clip, settings=Settings(filter=key), shader_path=bad)
                with closing(VideoFilter(clip, 'I420', None)) as effect, self.assertRaises(FilterError):
                    effect.render(self.frame)
            start.assert_not_called()
            clip = replace(self.clip, settings=Settings(filter=key), shader_path=str(path))
            with closing(VideoFilter(clip, 'I420', None)) as effect:
                effect.render(self.frame)
            self.assertEqual(start.call_args.args[1:3], (self.root, path))
            self.assertEqual(start.call_args.kwargs, dict(expected='a'*64, progressive=False, packing='I420'))

    def test_trim_uses_absolute_pose_phase_and_royale_progressive_override(self):
        with patch('pop2.clip_filters.installation', return_value=(self.dll, self.shaders)), \
                patch('pop2.slang.worker.Presenter') as start, \
                closing(VideoFilter(self.clip, 'I444', None)) as effect:
            effect.render(self.frame)
            self.assertEqual(start.call_args.args[1:3], (self.shaders, self.shaders/'crt/crt-royale.slangp'))
            self.assertEqual(start.call_args.args[3].size, (510, 384))
            self.assertEqual(start.call_args.kwargs, dict(progressive=True, expected=SHIPPED['shader_royale'],
                                                         packing='I444'))
            self.assertEqual(start.return_value.render.call_args.args[1:], ((2040, 1536), 4))
        start.return_value.close.assert_called_once()

    def test_accepted_edited_shortcut_replaces_the_unavailable_shipped_version(self):
        path = self.shaders / 'crt/crt-royale.slangp'
        edited = SimpleNamespace(action='shader_royale', name='CRT Royale', path=path,
                                 worker=SimpleNamespace(fingerprint='e' * 64))
        session = SimpleNamespace(shortcuts=tuple(SHIPPED), prepared=[edited])
        choices = available_filters(session)
        key = 'progressive:' + 'e' * 64
        self.assertNotIn('shader_royale', choices)
        self.assertEqual(choices[key], ('CRT Royale', str(path)))
        with patch('pop2.clip_filters.installation', return_value=(self.dll, self.shaders)), \
                patch('pop2.slang.worker.Presenter') as start:
            clip = replace(self.clip, settings=Settings(filter=key), shader_path=str(path))
            with closing(VideoFilter(clip, 'I420', None)) as effect:
                effect.render(self.frame)
            self.assertTrue(start.call_args.kwargs['progressive'])
            self.assertEqual(start.call_args.kwargs['expected'], 'e' * 64)
            with closing(VideoFilter(replace(clip, shader_path=str(self.root/'file.slangp')), 'I420', None)) as effect:
                with self.assertRaisesRegex(FilterError, 'changed'):
                    effect.render(self.frame)
            start.assert_called_once()

    def test_cancellation_during_shader_startup_releases_worker(self):
        def cancel(value):
            self.assertEqual(value, 0)
            raise Cancelled

        with patch('pop2.clip_filters._external') as start:
            start.return_value.ready.return_value = False
            with self.assertRaises(Cancelled), closing(VideoFilter(self.clip, 'I420', cancel)) as effect:
                effect.render(self.frame)
            start.return_value.close.assert_called_once()
            start.return_value.render.assert_not_called()

    def test_worker_continues_after_filter_failures(self):
        worker = Renderer()
        for i in range(4):
            worker.receive(dict(op='export', number=i, destination=str(self.root / f'video{i}.mp4')), b'next')
        worker.finish(True)
        errors = [FilterError('changed'), FilterError('size'), FilterError('draw'), False]
        with patch.object(worker, 'export', side_effect=errors), patch.object(worker, 'send') as send:
            worker.run()
        states = [call.args[1] for call in send.call_args_list]
        self.assertEqual(states, ['shader_changed', 'filter_size', 'filter_failed', 'saved'])
        for status in states[:3]:
            job = Job(1, self.root/'clip.mp4', 100, 4, status=status)
            self.assertTrue(job.finished)
            self.assertFalse(job.saved)
            self.assertTrue(job.label)

    def test_filtered_packets_are_at_output_size_with_no_second_enlargement(self):
        for scale in (2, 4, 6):
            for full, tag in ((False, 'I420'), (True, 'I444')):
                options = Settings(scale=scale, filter='crt_arcade')
                args, _ = command('helper', 'movie.mp4', options, 'nvenc', 73, 15, 3, full_colour=full)
                self.assertNotIn('iw*', args[args.index('-vf') + 1])
                data = header(1, scale=scale, packing=tag)
                self.assertIn(tag.encode('ascii'), data)
                at = data.index(tag.encode('ascii'))
                self.assertEqual(int.from_bytes(data[at-12:at-8], 'little'), 512 * scale)
                self.assertEqual(int.from_bytes(data[at-8:at-4], 'little'), 384 * scale)
