"""The game can leave its viewer, continue playing or exit while rendering."""

from dataclasses import replace
import errno
import json
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.clip_video import Cancelled, Clip
from pop2.clip_worker import Changed, Renderer
from pop2.ghost_files import decode
from pop2.ghost_track import Track
from pop2.video_jobs import Exports, KEY
from tests.test_ghost_track import TestResources, pose, segment


class VideoJobs(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.queue = Exports()
        self.clip = Clip(Track(), TestResources(), 0, 10)
        self.part = segment(self.clip.track, 4, [pose(2), pose(3)])
        channel = patch('pop2.video_jobs._Channel')
        self.pipe = channel.start().return_value
        self.addCleanup(channel.stop)
        self.pipe.incoming = Queue()

    def test_snapshot_is_independent_and_only_one_export_owns_a_destination(self):
        path = self.root / 'clip.mp4'
        job = self.queue.submit(self.clip, path)
        message = self.pipe.post.call_args.kwargs
        self.part.append(pose(9))
        saved = decode(message['data'], KEY, self.clip.resources)
        self.assertEqual(saved.ticks, job.total)
        self.assertNotEqual(saved.ticks, self.clip.track.ticks)
        with self.assertRaises(FileExistsError):
            self.queue.submit(self.clip, path)
        for name in ('example.sav', 'bookmarks.json', 'video.mp4.exe'):
            with self.assertRaises(ValueError):
                self.queue.submit(self.clip, self.root / name)
        with self.assertRaises(ValueError):
            self.queue.submit(replace(self.clip, full=True), self.root / 'whole.avi')
        self.assertEqual(self.queue.pending, [job])
        self.assertFalse(path.exists())

    def test_progress_cancel_and_worker_failure_do_not_lose_an_earlier_success(self):
        a, b, c = [self.queue.submit(self.clip, self.root / f'{i}.avi') for i in range(3)]
        self.queue.pause(b)
        self.assertEqual(b.label, 'Paused')
        self.queue.cancel(b)
        self.assertEqual(b.label, 'Cancelling...')
        self.pipe.incoming.put(dict(number=a.number, status='working', percent=46, encoder='CPU', remaining=5))
        self.assertFalse(self.queue.poll(playing=True))
        self.pipe.post.assert_called_with('playing', value=True)
        self.assertEqual((a.percent, a.encoder, a.remaining), (46, 'CPU', 5))
        self.pipe.incoming.put(dict(number=b.number, status='cancelled'))
        self.pipe.incoming.put(dict(number=a.number, status='saved', percent=100))
        self.pipe.incoming.put(None)
        self.assertEqual(self.queue.poll(), [b, a, c])
        self.assertEqual([j.status for j in self.queue.jobs], ['failed', 'cancelled', 'saved'])
        self.assertTrue(a.saved)
        self.assertFalse(self.queue.pending)
        self.assertFalse(self.queue.poll())
        self.assertIsNone(self.queue.channel)

    def test_story_request_reports_movie_time_without_changing_the_recording(self):
        worker = Renderer()
        worker.resources = self.clip.resources
        path = self.root / 'movie.mp4'
        with self.assertRaises(ValueError):
            self.queue.submit(replace(self.clip, story='run'), path)
        job = self.queue.submit(replace(self.clip, full=True, story='run'), path)
        worker.current = job.number
        self.assertFalse(job.total)
        message = self.pipe.post.call_args.kwargs.copy()
        raw = message.pop('data')

        def render(clip, destination, *, on_duration, **callbacks):
            self.assertEqual((clip.full, clip.story, clip.track.ticks), (True, 'run', 10))
            on_duration(1234)

        def send(number, status, **info):
            self.pipe.incoming.put(dict(number=number, status=status, **info))

        with patch.object(Clip, 'export', render), patch.object(worker, 'send', side_effect=send):
            worker.export(json.loads(json.dumps(message)), raw)
        self.assertFalse(self.queue.poll())
        self.assertEqual(job.total, 1234)
        self.assertEqual(self.clip.track.ticks, 10)
        self.pipe.incoming.put(dict(number=job.number, status='story_failed'))
        self.assertEqual(self.queue.poll(), [job])
        self.assertEqual(job.label, 'Cutscene unavailable')
        self.assertFalse(job.saved)

    def test_worker_rechecks_the_destination_before_committing(self):
        worker = Renderer()
        worker.resources = self.clip.resources
        path = self.root / 'película.mp4'
        worker.current = self.queue.submit(self.clip, path).number
        message = self.pipe.post.call_args.kwargs.copy()
        raw = message.pop('data')

        def render(clip, destination, *, before_replace, **callbacks):
            self.assertEqual(clip.track.ticks, 10)
            before_replace()
            destination.write_bytes(b'changed elsewhere')
            before_replace()

        with patch.object(Clip, 'export', render), patch.object(worker, 'send'):
            with self.assertRaises(Changed):
                worker.export(json.loads(json.dumps(message)), raw)
        self.assertEqual(path.read_bytes(), b'changed elsewhere')
        self.queue.close(keep=True)
        self.pipe.close.assert_called_once_with(True)
        self.pipe.writer.join.assert_called_once()

    def test_a_missing_renderer_dependency_must_not_stall_the_next_job(self):
        worker = Renderer()
        for i in (1, 2, 3):
            worker.receive(dict(op='export', number=i, destination=str(self.root / f'video{i}.mp4')), b'next')
        worker.finish(True)
        failures = [ImportError('no renderer'), OSError(errno.ENOSPC, 'full drive'), False]
        with patch.object(worker, 'export', side_effect=failures), \
                patch.object(worker, 'send') as send:
            worker.run()
        self.assertEqual([call.args for call in send.call_args_list], [(1, 'failed'), (2, 'space'), (3, 'saved')])

    def test_leaving_paused_resumes_if_kept_and_discards_if_cancelled(self):
        for keep in (True, False):
            worker = Renderer()
            worker.current = 1
            worker.receive(dict(op='export', number=2), b'next')
            worker.receive(dict(op='export', number=3), b'delete')
            worker.receive(dict(op='pause', number=1, value=True), None)
            worker.receive(dict(op='pause', number=2, value=True), None)
            with patch.object(worker, 'send') as send:
                worker.receive(dict(op='cancel', number=3), None)
                send.assert_called_once_with(3, 'cancelled')
            self.assertEqual(len(worker.pending), 1)
            worker.finish(keep)
            self.assertEqual(bool(worker.pending), keep)
            self.assertFalse(worker.paused)
            if keep:
                worker.control()
            else:
                with self.assertRaises(Cancelled):
                    worker.control()
