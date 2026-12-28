"""A session's video exports. Only immutable replay bytes go to the renderer."""

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from queue import Empty, Queue
import subprocess
from threading import Thread

from pop2.child_process import SINGLE_THREAD_BLAS, worker_command, worker_environment
from pop2.ghost_files import decode, encode
from pop2.paths import CODE_DIR


KEY = bytes(32)
DONE = ('saved', 'partial', 'cancelled', 'failed', 'conflict', 'space', 'story_failed',
        'shader_changed', 'filter_size', 'filter_failed')


def freeze(clip):
    """Only a death excerpt can refer to an earlier part of the paused level."""
    snapshot = encode(clip.track, KEY, clip.resources)
    if len(clip.track.levels) == 1:
        part, = clip.track.levels.values()
        if part.air_lead:
            from pop2.ghost_track import Track

            source, first = part.air_lead
            history = Track()
            history.levels[source.number] = source
            history.count = len(source.ends)
            # Retained scenery under the first cut needs the lead even
            # with effects off. Keep the separately validated level out of
            # the exported clock, soundtrack and any shared recording.
            lead = encode(history, KEY, clip.resources)
            return snapshot + lead, (len(snapshot), first, part.impact)
    return snapshot, None


def thaw(raw, history, resources, cooperate):
    if not history:
        return decode(raw, KEY, resources, cooperate=cooperate)
    offset, first, impact = history
    if not 0 < offset < len(raw):
        raise ValueError('Invalid replay history')
    track = decode(raw[:offset], KEY, resources, cooperate=cooperate)
    earlier = decode(raw[offset:], KEY, resources, cooperate=cooperate)
    part, = track.levels.values()
    source, = earlier.levels.values()
    if (source.number != part.number or source.entry != part.entry or source.layout != part.layout
            or not 0 < first < len(source.ends)
            or impact is not None and not 0 < impact <= len(part.ends)):
        raise ValueError('Invalid replay history')
    part.air_lead = source, first
    part.impact = impact
    return track


def identity(path):
    """Do not overwrite a video that changed while this request was waiting."""
    try:
        info = path.stat()
    except FileNotFoundError:
        return None
    return [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns]


@dataclass
class Job:
    number: int
    path: Path
    total: int
    scale: int
    status: str = 'waiting'
    percent: int = 0
    encoder: str = ''
    remaining: int | None = None
    paused: bool = False
    cancelling: bool = False
    byte_count: int | None = None
    filter_name: str = ''

    @property
    def finished(self):
        return self.status in DONE

    @property
    def saved(self):
        return self.status in ('saved', 'partial')

    @property
    def label(self):
        if self.cancelling and not self.finished:
            return 'Cancelling...'
        if self.paused and not self.finished:
            return 'Paused'
        return {'waiting': 'Queued', 'working': 'Exporting', 'saved': 'Saved',
                'partial': 'Some sounds missing', 'cancelled': 'Cancelled',
                'conflict': 'Destination changed', 'space': 'Not enough space',
                'shader_changed': 'Shader changed or missing', 'filter_size': 'Filter too large',
                'filter_failed': 'Filter unavailable',
                'story_failed': 'Cutscene unavailable',
                'failed': 'Export failed'}[self.status]


class _Channel:
    """The game thread never waits for a renderer to drain a pipe."""

    def __init__(self):
        env = worker_environment()
        env.update(SINGLE_THREAD_BLAS, PYGAME_HIDE_SUPPORT_PROMPT='1')
        flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
        self.process = subprocess.Popen(worker_command('pop2.clip_worker'), cwd=CODE_DIR, env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                        creationflags=flags, start_new_session=os.name != 'nt')
        self.incoming, self.outgoing = Queue(), Queue()
        self.writer = Thread(target=self._send, daemon=True, name='Send video requests')
        self.writer.start()
        self.reader = Thread(target=self._receive, daemon=True, name='Receive video progress')
        self.reader.start()

    def post(self, op, **args):
        data = args.pop('data', b'')
        line = json.dumps(dict(op=op, size=len(data), **args)).encode('ascii') + b'\n'
        self.outgoing.put((line, data))

    def _send(self):
        try:
            with self.process.stdin as pipe:
                while item := self.outgoing.get():
                    line, data = item
                    pipe.write(line)
                    if data:
                        pipe.write(data)
                    pipe.flush()
                    del item, data
        except OSError:
            pass  # The reader reports a closed worker to the game.

    def _receive(self):
        try:
            with self.process.stdout as pipe:
                for line in pipe:
                    if line.startswith(b'video '):
                        self.incoming.put(json.loads(line[6:]))
        except (OSError, ValueError):
            pass
        finally:
            self.incoming.put(None)
            self.outgoing.put(None)
            self.process.wait()

    def close(self, keep):
        self.post('finish', keep=keep)
        self.outgoing.put(None)


class Exports:
    """One encoder at a time, independent of Hall pages and live game state."""

    def __init__(self):
        self.jobs = []
        self.channel = None
        self.playing = False
        self.serial = 0

    @property
    def pending(self):
        return [job for job in self.jobs if not job.finished]

    def submit(self, clip, path):
        path = Path(path).absolute()
        if (path.suffix.lower() not in ('.mp4', '.avi') or (clip.full and path.suffix.lower() != '.mp4')
                or (clip.story and (not clip.full or clip.story not in ('run', 'victory')))):
            raise ValueError('Choose a video destination')
        if not path.parent.is_dir() or path.is_dir():
            raise OSError('Choose a file in a writable folder')
        if any(job.path.resolve() == path.resolve() for job in self.pending):
            raise FileExistsError('Another export uses this destination')
        # The paused campaign may resume or retry as soon as the menu closes.
        # The same bounded format used for local replays freezes this view.
        stamp = identity(path)
        snapshot, history = freeze(clip)
        if self.channel is None:
            self.channel = _Channel()
            self.channel.post('playing', value=self.playing)
        self.serial += 1
        total = 0 if clip.story else clip.stop - clip.start
        job = Job(self.serial, path, total, 1 if path.suffix.lower() == '.avi' else clip.settings.scale)
        self.channel.post('export', number=job.number, destination=str(path), identity=stamp, data=snapshot, history=history,
                          start=clip.start, stop=clip.stop, ambience=clip.ambience, full=clip.full,
                          settings=asdict(clip.settings), shader_path=clip.shader_path, story=clip.story)
        self.jobs.insert(0, job)
        return job

    def pause(self, job):
        if self.channel and not (job.finished or job.cancelling):
            job.paused = not job.paused
            self.channel.post('pause', number=job.number, value=job.paused)

    def cancel(self, job):
        if self.channel and not (job.finished or job.cancelling):
            job.cancelling = True
            self.channel.post('cancel', number=job.number)

    def poll(self, *, playing=False):
        if not self.channel:
            return []
        if playing != self.playing:
            self.playing = playing
            self.channel.post('playing', value=playing)
        completed = []
        while True:
            try:
                update = self.channel.incoming.get_nowait()
            except Empty:
                break
            if update is None:
                for job in self.pending:
                    job.status = 'failed'
                    completed.append(job)
                self.channel = None
                break
            job = next((j for j in self.jobs if j.number == update['number']), None)
            if job is not None and not job.finished:
                job.status = update['status']
                job.total = update.get('total', job.total)
                job.percent = update.get('percent', job.percent)
                job.encoder = update.get('encoder', job.encoder)
                job.remaining = update.get('remaining')
                job.byte_count = update.get('byte_count')
                if job.finished:
                    completed.append(job)
        if self.channel and not self.pending:
            self.channel.close(False)
            self.channel = None
        return completed

    def close(self, keep=False):
        if self.channel:
            self.channel.close(keep)
            # Deliver the final choice before the application releases stdio.
            self.channel.writer.join(timeout=5)
            self.channel = None
