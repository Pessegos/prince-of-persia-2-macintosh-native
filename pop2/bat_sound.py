"""The squeak of the ruins' bat as it wakes: the port's own sound, made here.

The bats that live in the ruins are an addition of the port, so they have no original
sound. As one wakes it gives two tiny squeaks, each a quick fall in pitch with a little
rasp and breath in it, dulled so that it is heard as a small creature somewhere in the
ruins rather than as a whistle. The user asked for it only if it is subtle
(2026-11-27): it is about as quiet as the menu's click and heard only as a bat wakes.
"""

import math

import numpy

# Each squeak: when it starts (s), the pitch it falls from and to (Hz), how long it
# lasts (s) and how loud it is beside the first.
SQUEAKS = ((0.0, 4300, 3000, 0.024, 1.0), (0.075, 4600, 3200, 0.020, 0.7))
# How much of it is the octave above (its rasp) and noise (its breath).
RASP, BREATH = 0.25, 0.15
# The two gentle low passes that dull it, Hz.
DULL = 2600
# Its loudest sample, as a fraction of full scale (the menu's click is 0.015).
PEAK = 0.018
SEED = 5


def bat_samples(rate):
    """The squeak at this sample rate, peaking at PEAK."""
    length = max(start + seconds for start, _, _, seconds, _ in SQUEAKS) + 0.02
    out = numpy.zeros(int(round(length * rate)))
    noise = numpy.random.RandomState(SEED)
    for start, high, low, seconds, loudness in SQUEAKS:
        count = int(round(seconds * rate))
        t = numpy.arange(count) / rate
        # The pitch falls quickly, then levels.
        frequency = low + (high - low) * numpy.exp(-t / (seconds / 3))
        phase = 2 * math.pi * numpy.cumsum(frequency) / rate
        voice = numpy.sin(phase) + RASP * numpy.sin(2 * phase) + BREATH * noise.uniform(-1, 1, count)
        envelope = numpy.sin(math.pi * numpy.arange(count) / count) ** 2
        begin = int(round(start * rate))
        out[begin:begin + count] += voice * envelope * loudness
    keep = math.exp(-2 * math.pi * DULL / rate)
    for _ in range(2):
        dulled, last = numpy.empty_like(out), 0.0
        for index, value in enumerate(out):
            last = value * (1 - keep) + last * keep
            dulled[index] = last
        out = dulled
    return out * (PEAK / numpy.abs(out).max())


def bat_pcm(rate, channels):
    """The mixer's interleaved 16-bit samples of the squeak."""
    samples = numpy.round(bat_samples(rate) * 32767).astype('<i2')
    return numpy.repeat(samples[:, None], channels, 1).tobytes()
