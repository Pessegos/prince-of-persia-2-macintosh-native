"""Render a clip or complete recording from a private, windowless replay reader."""

from bisect import bisect_right
from dataclasses import dataclass
from math import gcd
import os
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory

from PIL import Image

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.child_process import worker_environment
from pop2.clip_audio import MAX_TICKS, mix_effects
from pop2.clip_settings import Settings
from pop2.clip_avi import write_avi
from pop2.ghost_pictures import ReplayPictures
from pop2.ghost_stage import valid_meters
from pop2.paths import BUNDLED, BUNDLED_WORKER, CODE_DIR
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH


def encoder():
    """Portable installs use only their own helper. Source runs use PATH."""
    name = 'ffmpeg.exe' if os.name == 'nt' else 'ffmpeg'
    if BUNDLED:
        root = CODE_DIR.parent if BUNDLED_WORKER else CODE_DIR
        binary = root / 'vendor' / 'ffmpeg' / name
        return str(binary) if binary.is_file() and os.access(binary, os.X_OK) else None
    for folder in os.get_exec_path():
        if os.path.isabs(folder):
            binary = shutil.which(os.path.join(folder, name))
            if binary:
                return binary


def encoder_environment():
    """Keep PyInstaller's private libraries out of the FFmpeg process."""
    env = worker_environment()
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    return env


def spans(track, start, stop, *, full=False):
    if not 0 <= start < stop <= track.ticks or (not full and stop - start > MAX_TICKS):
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


class Cancelled(Exception):
    pass


class StoryError(Exception):
    """The selected story could not be reconstructed from the local import."""


@dataclass(frozen=True)
class Clip:
    track: object
    resources: object
    start: int
    stop: int
    ambience: bool | None = None
    settings: Settings = Settings(scale=2, encoder='CPU')
    full: bool = False
    shader_path: str = ''  # Private accepted selection, never supplied by a recording.
    story: str = ''  # 'run' or 'victory'. Only a Hall result can request the epilogue.

    def export(self, destination, *, progress=None, report=None, before_replace=None, on_duration=None):
        from pop2.clip_mp4 import export_mp4

        path = Path(destination).absolute()
        extension = path.suffix.lower()
        if extension not in ('.mp4', '.avi'):
            raise ValueError('Choose an MP4 or AVI file')
        binary = encoder() if extension == '.mp4' else None
        if not binary and extension == '.mp4':
            raise OSError('FFmpeg unavailable')
        if self.full and (not binary or self.start or self.stop != self.track.ticks):
            raise ValueError('A full run needs an MP4 and the whole recording')
        if self.story and (not self.full or self.story not in ('run', 'victory')):
            raise ValueError('Story scenes need a complete replay export')
        intervals = list(spans(self.track, self.start, self.stop, full=self.full))
        with TemporaryDirectory(prefix='.pop2-clip-', dir=path.parent) as temp:
            encoded = Path(temp) / ('clip' + extension)
            if binary:
                missing = export_mp4(self, binary, encoded, intervals, self.settings, progress, report,
                                     on_duration=on_duration)
            else:
                missing = self._avi(encoded, intervals, progress)
            if not encoded.stat().st_size:
                raise OSError('Empty clip')
            if progress:
                progress(1)
            if before_replace:
                before_replace()
            encoded.replace(path)
        return missing

    def _avi(self, encoded, intervals, progress):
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

        write_avi(encoded, frames(), fps, pcm)
        return missing
