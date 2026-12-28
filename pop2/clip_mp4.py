"""Cancellable, one-pass MP4 export. Each recorded image crosses the pipe once."""

from collections import deque
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext, suppress
from dataclasses import replace
import errno
import os
from pathlib import Path
import shutil
import subprocess
from threading import Event, Thread
import time

from pop2.clip_audio import RATE, SAMPLES
from pop2.clip_mix import Mix
from pop2.clip_profiles import (GPU, NAMES, TRIAL_PICTURES, audio_options, candidates,
                                full_colour_profiles, video_options)
from pop2.clip_settings import LABELS
from pop2.clip_stream import has_full_colour, header, name_tracks, packet
from pop2.ghost_pictures import ReplayPictures


def command(binary, path, settings, profile, ticks, count, last, *, full_colour=False):
    audio, prime = audio_options(profile, ticks * SAMPLES)
    labels = []
    for i, key in enumerate(settings.tracks):
        name = LABELS[key]
        # All mixes use the same English voice bank, including Effects only.
        labels.extend([f'-metadata:s:a:{i}', 'handler_name=' + name,
                       f'-metadata:s:a:{i}', 'title=PoP2' + name,
                       f'-metadata:s:a:{i}', 'language=eng', f'-disposition:a:{i}', 'default' if not i else '0'])
    scale = settings.scale
    threads = min(4, max(1, (os.cpu_count() or 2) // 3))
    # Windows may substitute one tick for the final duration, which has
    # no following timestamp. Force just that last packet to its exact end.
    final = f"setts=duration='if(eq(N,{count - 1}),{last},DURATION)'"
    # Leaving the matrix unspecified makes the scaler use SD coefficients
    # while players infer HD from the dimensions. Signal the conversion in
    # the MP4 as well, even when a system H.264 encoder omits its own tags.
    resize = f'scale=iw*{scale}:ih*{scale}:flags=neighbor:out_color_matrix=bt709:out_range=tv'
    if settings.filter != 'original':
        # Already filtered and packed on the GPU. Only the encoder's
        # required planar-to-interleaved layout conversion may remain.
        resize = 'scale=iw:ih:flags=neighbor:in_color_matrix=bt709:out_color_matrix=bt709:in_range=tv:out_range=tv'
    if full_colour:
        # Pin the *filter output* as well as the encoder input. A scale
        # filter can otherwise negotiate 4:2:0 even with +yuv444p.
        resize += ',format=yuv444p'
    args = [str(binary), '-nostdin', '-loglevel', 'error', '-y', '-f', 'matroska', '-i', 'pipe:0',
            '-map', '0:v:0', '-map', '0:a', '-map_metadata', '-1', '-filter_threads', str(min(2, threads)),
            '-vf', resize, *video_options(profile, settings, full_colour=full_colour), '-color_range', 'tv',
            '-colorspace', 'bt709', '-color_trc', 'bt709', '-color_primaries', 'bt709',
            '-threads', str(threads), '-enc_time_base:v', '1:60', '-fps_mode:v', 'passthrough',
            '-video_track_timescale', '60000', '-bsf:v', final, *audio, '-b:a', '160k',
            *labels, '-movflags', '+faststart+write_colr', str(path)]
    return args, prime


def _write(pipe, prime, count, pictures, *, scale=1, packing=None):
    pipe.write(header(count, scale=scale, packing=packing))
    padding = round(prime * 1_000_000 / RATE)
    if prime:
        for i in range(count):
            packet(pipe, i + 2, 0, padding, bytes(prime * 4))
    def send(start, end, data, audio):
        packet(pipe, 1, start, end, data)
        for i, pcm in enumerate(audio):
            packet(pipe, i + 2, padding + start, padding + end, pcm)

    # Keep one ordered writer. The painter can work through short stalls
    # without building a queue of uncompressed rooms or delaying controls.
    tick = 0
    pending = deque()
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='Replay packets') as writer:
        for data, duration, audio in pictures:
            start = round(tick * 1_000_000 / 60)
            tick += duration
            end = round(tick * 1_000_000 / 60)
            if pipe.probe:  # Measure the device, excluding our own buffer.
                send(start, end, data, audio)
            else:
                pending.append(writer.submit(send, start, end, data, audio))
                if len(pending) >= (2 if packing else 4):
                    pending.popleft().result()
        for future in pending:
            future.result()


class EncoderInput:
    """Detect a stalled driver without timing out a user-paused export."""

    def __init__(self, process, probe, timeout):
        self.process = process
        self.probe = probe
        self.done = Event()
        self.deadline = time.monotonic() + timeout if probe else None
        self.watchdog = Thread(target=self.watch, name='Video encoder timeout', daemon=True)
        self.watchdog.start()

    def watch(self):
        while not self.done.wait(1):
            deadline = self.deadline
            if deadline is not None and time.monotonic() > deadline:
                self.process.kill()
                return

    def _send(self, data=None):
        # A pause can last indefinitely between packets. A single pipe
        # write cannot legitimately block for minutes, even on a slow CPU.
        if not self.probe:
            self.deadline = time.monotonic() + 120
        try:
            if data is None:
                self.process.stdin.close()
            else:
                self.process.stdin.write(data)
        except OSError as exc:
            # Like Popen.communicate, recognise Windows EINVAL on a pipe
            # closed by the child. Keep unrelated file and renderer errors.
            if exc.errno == errno.EINVAL:
                raise BrokenPipeError('Encoder closed its input') from exc
            raise
        finally:
            if not self.probe and data is not None:
                self.deadline = None

    def write(self, data):
        self._send(data)

    def close(self):
        self._send()


def _packing(settings, full_colour):
    if settings.filter != 'original':
        return 'I444' if full_colour else 'I420'


def encode(binary, path, settings, profile, totals, pictures, *, probe=False, full_colour=False):
    from pop2.clip_video import encoder_environment

    args, prime = command(binary, path, settings, profile, *totals, full_colour=full_colour)
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0) | getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0)
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          creationflags=flags, env=encoder_environment()) as process:
        pipe = EncoderInput(process, probe, 12 if profile in GPU else 3)
        try:
            _write(pipe, prime, len(settings.tracks), pictures, scale=settings.scale,
                   packing=_packing(settings, full_colour))
            pipe.close()
            process.wait(timeout=120)
            if process.returncode or not path.is_file() or not path.stat().st_size:
                return False
        except (BrokenPipeError, subprocess.TimeoutExpired):
            return False
        finally:
            pipe.done.set()
            if process.poll() is None:
                process.kill()
            pipe.watchdog.join()
            # The Matroska header can still be buffered when a shader
            # fails or the player cancels before the first picture.
            # Flush here so Popen.__exit__ cannot replace the cause.
            # Windows can also return EINVAL for this last write to a
            # dead child. The normal close above still checks for errors.
            with suppress(OSError):
                process.stdin.close()
    if full_colour and not has_full_colour(path):
        return False
    name_tracks(path, [LABELS[t] for t in settings.tracks])
    return True


def check_device(binary, path, settings, profile):
    """Use real MP4 settings and synthetic, asset-free moving pictures."""
    # This measures encoding at the selected resolution without running
    # any user shader. The result is shared by all filters at that size.
    settings = replace(settings, filter='original')
    warmup = 32
    frames = warmup + TRIAL_PICTURES
    sound = bytes(5 * SAMPLES * 4)
    line = b'\x40\x20\x10' * 480 + b'\x70\xc0\xff' * 32
    times = []

    def samples():
        # The device that opens first can be much slower once running.
        # Exclude driver startup, format detection and the final MP4 flush.
        for i in range(frames):
            if i == warmup:
                times.append(time.perf_counter())
            yield (line[3*i:] + line[:3*i]) * 384, 5, (sound,) * len(settings.tracks)
        times.append(time.perf_counter())

    if encode(binary, path, settings, profile, (frames * 5, frames, 5), samples(), probe=True):
        return times[1] - times[0]
    return None


def _windows(intervals):
    # Bound buffered PCM even for a run with five stereo arrangements.
    first = 0
    for i, (at, length) in enumerate(intervals):
        if at - intervals[first][0] >= 240:
            yield intervals[first:i]
            first = i
    yield intervals[first:]


def _game(clip, intervals, mixer):
    from pop2.clip_video import clean_frame

    reader = ReplayPictures(clip.track, clip.resources, ambience=clip.ambience)
    windows = iter(_windows(intervals))

    def window(frames):
        return mixer.window(frames[0][0], sum(frames[-1]))

    # One audio task may run ahead of picture generation. Keep the visual
    # reader sequential for rooms that retain part of the preceding image.
    with ThreadPoolExecutor(max_workers=1, thread_name_prefix='Replay audio') as pool:
        block = next(windows)
        future = pool.submit(window, block)
        while block:
            data = future.result()
            following = next(windows, None)
            if following:
                future = pool.submit(window, following)
            for tick, duration in block:
                left = (tick - block[0][0]) * SAMPLES * 4
                end = left + duration * SAMPLES * 4
                yield tick, clean_frame(reader, tick), duration, [pcm[left:end] for pcm in data]
            block = following


def _pictures(clip, intervals, mixer, progress, packing=None, scenes=()):
    from pop2.clip_filters import VideoFilter

    total = clip.stop - clip.start + sum(scene.ticks for scene in scenes)
    effect = closing(VideoFilter(clip, packing, progress)) if packing else nullcontext()
    with effect as video, closing(_game(clip, intervals, mixer)) as game:
        if scenes:
            from pop2.clip_story import interleave

            stream = interleave(game, scenes, mixer)
        else:
            stream = ((image, duration, sound) for _, image, duration, sound in game)
        elapsed = 0
        for image, duration, sound in stream:
            if progress:
                progress(elapsed / total)
            frame = video.render(image) if video else image.tobytes('raw', 'BGR')
            yield frame, duration, sound
            elapsed += duration


def export_mp4(clip, binary, path, intervals, settings, progress, report, *, on_duration=None):
    def probe(profile, options):
        if progress:
            progress(0)
        if report:
            report('Testing ' + NAMES[profile])
        return check_device(binary, Path(path).with_name('probe.mp4'), options, profile)

    def attempts():
        for profile in full_colour_profiles(settings):
            yield profile, True
        for profile in candidates(binary, settings, probe):
            yield profile, False

    totals = (clip.stop - clip.start, len(intervals), intervals[-1][1])
    scenes = ()
    if clip.story:
        from pop2.clip_passages import expand
        from pop2.clip_story import prepare
        from pop2.clip_video import spans

        if report:
            report('Cutscenes')
        timing = Mix(clip.track, settings.tracks, clip.ambience)
        clip = expand(clip, timing, progress)
        intervals = list(spans(clip.track, 0, clip.stop, full=True))
        scenes = prepare(clip, intervals, timing, progress)
        last = scenes[-1].spans[-1][1] if scenes[-1].at == clip.stop else intervals[-1][1]
        totals = (clip.stop + sum(scene.ticks for scene in scenes),
                  len(intervals) + sum(len(scene.spans) for scene in scenes), last)
        if on_duration:
            on_duration(totals[0])
    cuts = tuple(scene.at for scene in scenes)
    carries = tuple((scene.at, *scene.handoff) for scene in scenes if scene.handoff)
    for profile, full_colour in attempts():
        if report:
            report(NAMES[profile] + ('  4:4:4' if full_colour else '  4:2:0'))
        mixer = Mix(clip.track, settings.tracks, clip.ambience, cuts=cuts, carries=carries)
        pictures = _pictures(clip, intervals, mixer, progress, _packing(settings, full_colour), scenes)
        try:
            if encode(binary, path, settings, profile, totals, pictures, full_colour=full_colour):
                return mixer.missing
        finally:
            pictures.close()
        # A full volume can make FFmpeg close its pipe just like a
        # missing driver. Do not retry an entire run on every device.
        if shutil.disk_usage(path.parent).free < 65536:
            raise OSError(errno.ENOSPC, 'Not enough space to finish the video')
    raise OSError('MP4 encoder failed')
