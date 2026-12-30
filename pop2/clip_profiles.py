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
FULL_COLOUR = ('nvenc', 'x264', 'vp9')
TRIAL_PICTURES = 48
KEYFRAME_INTERVAL = 120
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


def video_options(profile, options, *, full_colour=False):
    tier = QUALITIES.index(options.quality)
    quant = str((23, 15, 10)[tier])
    if profile == 'nvenc':
        # P3 keeps the game renderer busy on Blackwell. P6 spends more
        # encoder time to compress the highest-fidelity setting.
        args = ['h264_nvenc', '-preset', ('p2', 'p3', 'p6')[tier], '-tune', 'hq']
        if full_colour or options.filter != 'original':
            # Variable rate control can starve the colour channels in
            # dense masks, even at very low CQ settings on Blackwell.
            # Use a fixed quantiser on the finished phosphor pattern.
            args += ['-rc', 'constqp', '-qp', ('20', '12', '8')[tier]]
        else:
            if tier == 0 and options.scale == 4:
                quant = '20'  # Less noise at the edges of repeated 4x4 pixel blocks.
            args += ['-rc', 'vbr', '-cq', quant, '-b:v', '0']
    elif profile == 'amf':
        if tier == 0:
            # Raising QP can *increase* the cost of sharp static rooms on
            # AMF. Give action a peak allowance without dropping pictures.
            rate = {2: 580, 4: 1000, 6: 2400}[options.scale]
            if options.filter != 'original':
                rate = max(rate, round(1250 * options.video_rate()))
            args = ['h264_amf', '-quality', 'balanced', '-rc', 'vbr_peak', '-frame_skipping', '0',
                    '-b:v', f'{rate}k', '-maxrate:v', f'{rate * 3}k', '-bufsize:v', f'{rate * 3}k']
        else:
            args = ['h264_amf', '-quality', 'balanced' if tier == 1 else 'quality',
                    '-rc', 'cqp', '-qp_i', quant, '-qp_p', quant]
    elif profile == 'qsv':
        args = ['h264_qsv', '-preset', ('fast', 'medium', 'slow')[tier], '-global_quality', quant]
    elif profile == 'mediafoundation':
        if tier == 0 and options.scale <= 4:
            # Extra compression work preserves flat colours better than
            # lowering quality alone. Keep 6x practical for older CPUs.
            q = '84' if options.scale == 2 else '94'
            args = ['h264_mf', '-rate_control', 'quality', '-quality', q, '-compression_level:v', '100']
        else:
            args = ['h264_mf', '-rate_control', 'quality', '-quality', ('65', '98', '100')[tier]]
    elif profile in ('videotoolbox', 'apple_cpu'):
        choose = '-require_sw' if profile == 'apple_cpu' else '-allow_sw'
        rate = (1, 2, 4)[tier] * options.scale
        if options.filter != 'original':
            rate = max(rate, round(1.25 * options.video_rate()))
        args = ['h264_videotoolbox', choose, '1' if profile == 'apple_cpu' else '0', '-b:v', f'{rate}M']
    elif profile == 'x264':
        args = ['libx264', '-preset', 'veryfast', '-crf', quant]
    elif profile == 'vp9':
        flat = full_colour and options.filter == 'original'
        args = ['libvpx-vp9', '-deadline', 'realtime', '-cpu-used', '6', '-crf', '0' if flat else ('28', '13', '7')[tier],
                '-b:v', '0', '-row-mt', '1', '-tile-columns', '1', '-lag-in-frames', '0']
        if flat:
            # Repeated, perfectly flat pixel blocks compress better and
            # faster without quantisation. CRT masks do not have this property.
            args += ['-lossless', '1', '-tune-content', 'screen']
    else:
        raise ValueError('Unknown MP4 encoder')
    pixel = 'yuv420p' if profile in ('x264', 'vp9') else 'nv12'
    if full_colour:
        if profile not in FULL_COLOUR:
            raise ValueError('This encoder cannot preserve full colour')
        # Without the + FFmpeg can silently substitute a supported format.
        pixel = '+yuv444p'
    return ['-c:v', *args, '-g', str(KEYFRAME_INTERVAL), '-bf', '0', '-pix_fmt', pixel]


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
    return f'3-{sys.platform}-{info.st_size}-{info.st_mtime_ns}-{settings.scale}-{settings.quality}'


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

    def trial(profile):
        try:
            return test(profile, settings)
        except (subprocess.TimeoutExpired, BrokenPipeError):
            return None

    fresh = (isinstance(entry, dict) and isinstance(entry.get('at'), (float, int))
             and 0 <= time.time() - entry['at'] < 7 * 86400
             and entry.get('best') in (*choices, None)
             and isinstance(entry.get('seconds'), (float, int)))
    if not fresh:
        times = {p: d for p in choices if (d := trial(p)) is not None}
        best = min(times, key=times.get) if times else None
        entry = dict(at=time.time(), best=best, seconds=times.get(best, 0))
    best = entry['best']
    auto = settings.encoder == 'Auto'
    # A slow integrated device can hold up the painter. Compare against
    # software once in that case, keeping hardware for close results so
    # the game gets the CPU. Skip the extra test at 200+ pictures/sec.
    if auto and best and 'prefer_cpu' not in entry and entry['seconds'] > TRIAL_PICTURES / 200:
        duration = trial(cpu[0])
        entry['prefer_cpu'] = duration is not None and duration * 1.25 < entry['seconds']
        fresh = False
    if not fresh:
        table[key] = entry
        try:
            write_bytes(path, json.dumps(dict(list(table.items())[-12:])).encode('ascii'))
        except OSError:
            pass
    # Prefer the tested device, keeping the others available if it was
    # removed since the probe. Never send a cached name to the command line.
    if best is None and auto:
        return cpu
    order = sorted(choices, key=lambda p: p != best)
    if auto and entry.get('prefer_cpu') is True:
        return (cpu[0], *order, *cpu[1:])
    return (*order, *cpu)


def full_colour_profiles(settings):
    """Prefer real full-chroma encodes for Maximum. Keep normal fallbacks lazy."""
    if settings.quality == 'Maximum':
        # Some cards expose an H.264 encoder but lack its 4:4:4 profile.
        # Use the actual encode to decide. A cached 4:2:0 speed test cannot.
        devices = () if settings.encoder == 'CPU' else hardware()
        for profile in (*devices, *cpu_profiles()):
            if profile in FULL_COLOUR:
                yield profile
