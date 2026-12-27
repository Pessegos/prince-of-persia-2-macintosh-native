"""Small device-independent controls, tested with the actual local encoder."""

import json
from pathlib import Path
import subprocess
import sys
import time

from pop2.clip_audio import RATE
from pop2.clip_settings import QUALITIES
from pop2.ghost_files import write_bytes
from pop2.paths import BUNDLED


GPU = ('nvenc', 'qsv', 'amf', 'videotoolbox')
NAMES = {'nvenc': 'NVIDIA', 'qsv': 'Intel', 'amf': 'AMD', 'videotoolbox': 'Apple',
         'x264': 'CPU', 'mediafoundation': 'CPU', 'vp9': 'CPU', 'apple_cpu': 'CPU'}


def cpu_profiles():
    if not BUNDLED:
        return ('x264', 'vp9')
    if sys.platform == 'win32':
        return ('mediafoundation', 'vp9')
    if sys.platform == 'darwin':
        return ('apple_cpu', 'vp9')
    return ('vp9',)


def hardware():
    if sys.platform == 'darwin':
        return ('videotoolbox',)
    if BUNDLED and sys.platform == 'linux':
        return ('nvenc', 'amf')
    return ('nvenc', 'qsv', 'amf')


def video_options(profile, options):
    tier = QUALITIES.index(options.quality)
    quant = str((23, 15, 10)[tier])
    if profile == 'nvenc':
        # P3 keeps the game renderer busy on Blackwell. P6 spends more
        # encoder time to compress the highest-fidelity setting.
        args = ['h264_nvenc', '-preset', ('p2', 'p3', 'p6')[tier], '-tune', 'hq',
                '-rc', 'vbr', '-cq', quant, '-b:v', '0']
    elif profile == 'amf':
        args = ['h264_amf', '-quality', ('speed', 'balanced', 'quality')[tier],
                '-rc', 'cqp', '-qp_i', quant, '-qp_p', quant]
    elif profile == 'qsv':
        args = ['h264_qsv', '-preset', ('fast', 'medium', 'slow')[tier], '-global_quality', quant]
    elif profile == 'mediafoundation':
        args = ['h264_mf', '-rate_control', 'quality', '-quality', ('65', '98', '100')[tier]]
    elif profile in ('videotoolbox', 'apple_cpu'):
        choose = '-require_sw' if profile == 'apple_cpu' else '-allow_sw'
        rate = (1, 2, 4)[tier] * options.scale
        args = ['h264_videotoolbox', choose, '1' if profile == 'apple_cpu' else '0', '-b:v', f'{rate}M']
    elif profile == 'x264':
        args = ['libx264', '-preset', 'veryfast', '-crf', quant]
    elif profile == 'vp9':
        args = ['libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '6', '-crf', ('28', '13', '7')[tier],
                '-b:v', '0', '-row-mt', '1', '-tile-columns', '1', '-lag-in-frames', '0']
    else:
        raise ValueError('Unknown MP4 encoder')
    pixel = 'yuv420p' if profile in ('x264', 'vp9') else 'nv12'
    return ['-c:v', *args, '-g', '120', '-bf', '0', '-pix_fmt', pixel]


def audio_options(profile, samples):
    """Return settings and priming samples for each stereo stream."""
    if profile == 'vp9':
        return ['-c:a', 'libopus', '-ar', '48000', '-movie_timescale', '48000'], 0
    if profile == 'mediafoundation' or (BUNDLED and sys.platform == 'win32'):
        # The Windows encoder can discard the first transient. Prime it
        # with silence and skip exactly that packet via the MP4 edit list.
        trim = f"setts=ts=TS-1024:duration='min(1024,{1024 + samples}-PTS)'"
        return ['-c:a', 'aac_mf', '-movie_timescale', str(RATE), '-bsf:a', trim], 1024
    if profile in ('videotoolbox', 'apple_cpu'):
        return ['-c:a', 'aac_at', '-movie_timescale', str(RATE)], 0
    if BUNDLED:  # Linux has Opus, including with hardware H.264
        return ['-c:a', 'libopus', '-ar', '48000', '-movie_timescale', '48000'], 0
    return ['-c:a', 'aac', '-movie_timescale', str(RATE)], 0


def _cache_key(binary, settings):
    info = Path(binary).stat()
    return f'1-{sys.platform}-{info.st_size}-{info.st_mtime_ns}-{settings.scale}-{settings.quality}'


def _cache():
    from pop2.hall_of_fame import HALL_PATH

    path = HALL_PATH.with_name('video-encoders.json')
    try:
        table = json.loads(path.read_text(encoding='ascii'))
        if isinstance(table, dict):
            return path, table
    except (OSError, ValueError):
        pass
    return path, {}


def candidates(binary, settings, test):
    """Probe the real resolution once. Stale or missing drivers are recoverable."""
    cpu = cpu_profiles()
    if settings.encoder == 'CPU':
        return cpu
    path, table = _cache()
    key = _cache_key(binary, settings)
    choices = hardware()
    entry = table.get(key)
    if (isinstance(entry, dict) and isinstance(entry.get('at'), (float, int))
            and 0 <= time.time() - entry['at'] < 7 * 86400
            and entry.get('best') in (*choices, None)):
        best = entry.get('best')
    else:
        times = {}
        for profile in choices:
            try:
                duration = test(profile, settings)
            except (subprocess.TimeoutExpired, BrokenPipeError):
                continue
            if duration is not None:
                times[profile] = duration
        best = min(times, key=times.get) if times else None
        table[key] = {'at': time.time(), 'best': best}
        try:
            write_bytes(path, json.dumps(dict(list(table.items())[-12:])).encode('ascii'))
        except OSError:
            pass
    # Prefer the tested device, keeping the others available if it was
    # removed since the probe. Never send a cached name to the command line.
    if best is None and settings.encoder == 'Auto':
        return cpu
    order = sorted(choices, key=lambda p: p != best)
    return (*order, *cpu)
