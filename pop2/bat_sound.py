"""The squeak of the ruins' bat as it wakes: the port's own sound, made here.

The bats that live in the ruins are an addition of the port, so they have no original
sound. The user chose a recording of a bat's squeak to follow (2026-11-27); its source
and licence are unknown, so it is not distributed. This sound is made here instead,
from a coarse description measured from that recording (none of its samples):

- two chirps, 0.155 s apart, each a clear high whistle with its octave 9 dB below;
- the pitch of each, every 2.5 ms: it wavers a little at first, leaps up some 2.5 kHz
  for a few milliseconds, falls back and glides slowly down, and drops as it dies away
  (``CHIRPS``);
- the loudness of each: a sharp start, steady, then a fall of some 30 ms.

The user asked for the bat's sound only if it is subtle, then for it a little louder
(2026-11-27): half as loud again as the menu's click (``PEAK``), heard only as a bat
wakes.
"""

import math

import numpy

from pop2 import pc_speaker

# Each chirp: when it starts (s), its pitch [(ms from its start, Hz)] and its loudness
# [(ms, share of its loudest)], straight between the points.
CHIRPS = (
    (0.0,
     ((0, 6050), (20, 6120), (22.5, 8690), (26.5, 8690), (28, 7750), (31, 7730), (33, 6890), (35, 6460),
      (80, 6230), (85, 5900), (92, 5440), (113, 5450)),
     ((0, 0.2), (2.5, 0.7), (5, 1.0), (80, 1.0), (82.5, 0.83), (85, 0.55), (90, 0.5), (92.5, 0.24),
      (97.5, 0.14), (102.5, 0.1), (107.5, 0.05), (113, 0.0))),
    (0.156,
     ((0, 5430), (2.5, 5600), (5, 6000), (18, 6000), (21, 6850), (23.5, 7850), (26, 7820), (28.5, 7000),
      (31, 6360), (33.5, 6190), (36, 5830), (81, 5615), (86, 5460), (123, 5460)),
     ((0, 0.04), (1, 0.4), (3.5, 0.85), (5, 1.0), (83, 0.9), (85.5, 0.72), (88, 0.58), (90.5, 0.45),
      (93, 0.34), (95.5, 0.23), (98, 0.21), (103, 0.13), (108, 0.085), (113, 0.06), (118, 0.035),
      (123, 0.0))),
)
# At first it wavers this far either side of its pitch, this many times a second, for
# this long (ms).
WAVER, WAVER_RATE, WAVER_FOR = 100, 200, 19
# The octave above, beside the whistle (9 dB below, as measured over its steady part).
OCTAVE = 0.48
# Its loudest sample, as a fraction of full scale (the menu's click is 0.015): first
# 0.018, then half as loud again.
PEAK = 0.027


def _speaker_chirp(rate, pitch, count):
    # One octave down leaves room for the square wave's harmonics. Sample
    # the glide at the middle of each 4 ms note, with one continuous timer.
    times = numpy.arange(2, pitch[-1][0], 4)
    notes = [(round(hz / 2), 1) for hz in numpy.interp(times, *zip(*pitch))]
    sound = pc_speaker.SpeakerSound(loops=False, rate=250, entries=notes, ended=True)
    # Slightly quieter than the whistle, as the square wave carries further.
    return pc_speaker.render_sound(sound, rate, level=0.014).pcm[:count, 0] / 32767


def bat_samples(rate, *, speaker=False):
    """The two chirps, with the same timing and envelope on either device."""
    length = max(start + pitch[-1][0] / 1000 for start, pitch, _ in CHIRPS) + 0.005
    out = numpy.zeros(int(round(length * rate)))
    for start, pitch, loudness in CHIRPS:
        count = int(round(pitch[-1][0] / 1000 * rate))
        ms = numpy.arange(count) / rate * 1000
        if speaker:
            voice = _speaker_chirp(rate, pitch, count)
        else:
            frequency = numpy.interp(ms, *zip(*pitch))
            frequency += numpy.where(ms < WAVER_FOR, WAVER * numpy.sin(2 * math.pi * WAVER_RATE * ms / 1000), 0)
            phase = 2 * math.pi * numpy.cumsum(frequency) / rate
            voice = numpy.sin(phase) + OCTAVE * numpy.sin(2 * phase)
        begin = int(round(start * rate))
        out[begin:begin + count] += voice * numpy.interp(ms, *zip(*loudness))
    return out if speaker else out * (PEAK / numpy.abs(out).max())


def bat_pcm(rate, channels, *, speaker=False):
    """The mixer's interleaved 16-bit samples of the squeak."""
    samples = numpy.round(bat_samples(rate, speaker=speaker) * 32767).astype('<i2')
    return numpy.repeat(samples[:, None], channels, 1).tobytes()
