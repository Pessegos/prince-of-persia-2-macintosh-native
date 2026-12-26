"""Render a bounded excerpt from a private, windowless replay reader."""

from bisect import bisect_right
from dataclasses import dataclass
from math import gcd
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event, Thread

from PIL import Image

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.child_process import worker_environment
from pop2.clip_audio import MAX_TICKS, RATE, mix_effects
from pop2.clip_avi import write_avi
from pop2.ghost_pictures import ReplayPictures, VIEW_ERRORS
from pop2.ghost_stage import valid_meters
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH


def encoder():
    """Only an installed FFmpeg on PATH, never a download or a replay path."""
    for folder in os.get_exec_path():
        if os.path.isabs(folder):
            binary = shutil.which(os.path.join(folder, 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'))
            if binary:
                return binary


def encoder_environment():
    """Keep PyInstaller's private libraries out of the system FFmpeg process."""
    env = worker_environment()
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    return env


def spans(track, start, stop):
    if not 0 <= start < stop <= track.ticks or stop - start > MAX_TICKS:
        raise ValueError('Invalid clip interval')
    tick = start
    while tick < stop:
        part = track.section_at(tick)
        index = bisect_right(part.ends, tick - part.start)
        following = min(stop, part.start + part.ends[index])
        yield tick, following - tick
        tick = following


def clean_frame(reader, tick):
    reader.position = tick
    picture, _, _ = reader.picture()
    image = Image.new('RGB', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT))
    image.paste(picture, (ROOM_ORIGIN_X, 0))
    if reader.meters:
        frame, life, capacity, halves = reader.meters
        art = reader.meter_art()
        if art and capacity and valid_meters(life, capacity, halves):
            art.draw_bottles(image, frame, life, capacity, halves)
    return image


def _mp4(binary, path, frames, fps, pcm):
    # Feed only our own RGB pictures and the already mixed PCM. The encoder
    # sees no player names, source media, game data or user-supplied arguments.
    audio = path.with_suffix('.pcm')
    audio.write_bytes(pcm)
    command = [binary, '-nostdin', '-loglevel', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', f'{VIEWPORT_WIDTH}x{VIEWPORT_HEIGHT}', '-framerate', str(fps), '-i', 'pipe:0',
               '-f', 's16le', '-ar', str(RATE), '-ac', '2', '-i', str(audio),
               '-filter_threads', '1', '-vf', 'scale=iw*2:ih*2:flags=neighbor', '-c:v', 'libx264',
               '-preset', 'veryfast', '-threads', '2', '-crf', '15', '-pix_fmt', 'yuv420p',
               '-c:a', 'aac', '-b:a', '160k', '-movflags', '+faststart', str(path)]
    with subprocess.Popen(command, env=encoder_environment(), stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)) as process:
        try:
            for image, copies in frames:
                data = image.tobytes()
                for _ in range(copies):
                    process.stdin.write(data)
            process.stdin.close()
            if process.wait(timeout=30):
                raise OSError('MP4 encoder failed')
        finally:
            if process.poll() is None:
                process.kill()


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Clip:
    track: object
    resources: object
    start: int
    stop: int
    ambience: bool | None = None

    def export(self, destination, *, progress=None):
        path = Path(destination).absolute()
        extension = path.suffix.lower()
        if extension not in ('.mp4', '.avi'):
            raise ValueError('Choose an MP4 or AVI file')
        binary = encoder() if extension == '.mp4' else None
        if not binary and extension == '.mp4':
            raise OSError('FFmpeg unavailable')
        intervals = list(spans(self.track, self.start, self.stop))
        # Typical clips need 12 or 10 frames/sec. At a rate change, retain
        # exact tick lengths instead of rounding a 6-tick fight to 5 ticks.
        step = gcd(TICKS_PER_SECOND, *(duration for _, duration in intervals))
        fps = TICKS_PER_SECOND // step
        pcm, missing = mix_effects(self.track, self.start, self.stop, ambience=self.ambience)
        reader = ReplayPictures(self.track, self.resources, ambience=self.ambience)

        def frames():
            for at, duration in intervals:
                if progress:
                    progress((at - self.start) / (self.stop - self.start))
                yield clean_frame(reader, at), duration // step

        with TemporaryDirectory(prefix='.pop2-clip-', dir=path.parent) as temp:
            encoded = Path(temp) / ('clip' + extension)
            if binary:
                _mp4(binary, encoded, frames(), fps, pcm)
            else:
                write_avi(encoded, frames(), fps, pcm)
            if not encoded.stat().st_size:
                raise OSError('Empty clip')
            if progress:
                progress(1)
            encoded.replace(path)
        return missing


class Export:
    """A cancellable job with no window, Tk callbacks or live audio state."""

    def __init__(self, clip, path):
        self.path = path
        self.progress = 0
        self.cancelled = Event()
        self.status = ''
        self.worker = Thread(target=self._write, args=(clip,), name='Clip export', daemon=True)
        self.worker.start()

    def update(self, fraction):
        if self.cancelled.is_set():
            raise Cancelled
        self.progress = round(fraction * 100)

    def _write(self, clip):
        try:
            missing = clip.export(self.path, progress=self.update)
            self.status = 'Saved. Some effects were missing.' if missing else 'Clip saved.'
        except Cancelled:
            self.status = 'Export cancelled.'
        except VIEW_ERRORS + (OSError, ValueError, MemoryError, subprocess.SubprocessError):
            if self.path.suffix.lower() == '.mp4':
                self.status = 'Export failed. Try AVI or another folder.'
            else:
                self.status = 'Could not save this clip.'
