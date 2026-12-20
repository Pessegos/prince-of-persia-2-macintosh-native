"""Pitch-preserving replay music and effects.

Use waveform similarity overlap-add on short spans of the current song.
Both channels take the same cut. Only the replay reads these samples and
no changed sound is ever written to the game's sound bank.
"""

from functools import lru_cache
from math import ceil, log2

import numpy as np


def matching_shift(tail, choices, radius):
    """Match the outgoing waveform near the ideal position in the song."""
    # Correlate on the louder side. Summing to mono can cancel a stereo
    # instrument. The other channel still uses exactly the same splice.
    channel = np.argmax((tail * tail).sum(axis=0))
    reference = tail[:, channel]
    energy = np.dot(reference, reference)
    if not energy:
        return 0
    signal = choices[:, channel]
    dots = np.correlate(signal, reference, 'valid')
    powers = np.empty(len(signal) + 1, np.float64)
    powers[0] = 0
    np.cumsum(signal * signal, dtype=np.float64, out=powers[1:])
    scores = dots / np.sqrt(1 + energy * (powers[len(tail):] - powers[:-len(tail)]))
    # Prefer the nearest of several equally good periods of a steady note.
    scores -= .06 * np.linspace(-1, 1, len(scores)) ** 2
    return int(np.argmax(scores)) - radius


def grains(pcm, frequency, hop, speed):
    """Crossfade adjacent grains. The search never shifts later deadlines."""
    origin, length = 0, len(pcm)
    # A four-hop stride would skip whole attacks. Use two 2x passes,
    # retaining only the overlap and one block of the first pass.
    intermediate = blocks(pcm, frequency, 2) if speed == 4 else None
    if intermediate is not None:
        pcm = next(intermediate)
        length = ceil(length / 2)
        speed = 2
    step = int(hop * speed)
    radius = hop * 3 // 8
    fade = (.5 - .5 * np.cos(np.linspace(0, np.pi, hop, dtype=np.float32)))[:, None]
    tail = None
    for centre in range(0, length, step):
        start = max(0, centre - radius)
        stop = centre + radius + 2 * hop
        if intermediate is not None and origin + len(pcm) < min(stop, length):
            pcm = np.concatenate((pcm[start - origin:], next(intermediate)))
            origin = start
        samples = pcm[start - origin:stop - origin].astype(np.float32)
        if stop > length:
            samples = np.pad(samples, ((0, stop - length), (0, 0)))
        if tail is None:
            at = 0
            yield samples[:hop]
        else:
            at = radius + matching_shift(tail, samples[:hop + 2 * radius], radius)
            yield tail + (samples[at:at + hop] - tail) * fade
        tail = samples[at + hop:at + 2 * hop]


def blocks(pcm, frequency, speed, offset=0):
    """Yield signed 16-bit blocks at device frequency, starting in source seconds."""
    if speed not in (.5, 2, 4):
        raise ValueError('Expected half, double or quadruple speed')
    start = round(offset * frequency)
    source = pcm[max(0, start):]
    if not len(source):
        return
    # About 20 ms per hop. Full blocks are a multiple of the SDL buffer.
    hop = 1 << round(log2(frequency / 50))
    size = 16 * hop
    delay = round(max(0, -start) / speed)
    remaining = ceil(len(source) / speed)
    shape = (size, pcm.shape[1])
    while delay >= size:
        yield np.zeros(shape, np.int16)
        delay -= size
    block = np.zeros(shape, np.int16)
    cursor = delay
    for grain in grains(source, frequency, hop, speed):
        samples = np.rint(grain[:remaining])
        remaining -= len(samples)
        count = min(len(samples), size - cursor)
        block[cursor:cursor + count] = samples[:count]
        cursor += count
        if cursor == size:
            yield block
            block = np.empty(shape, np.int16)
            cursor = len(samples) - count
            block[:cursor] = samples[count:]
    if cursor:
        yield block[:cursor]


def effect_cache(mixer):
    """Keep short, frequently repeated effects local to one replay mixer."""
    frequency, bits, channels = mixer.get_init()
    if bits != -16:
        raise ValueError('Replay effects need signed 16-bit samples')

    @lru_cache(maxsize=32)
    def convert(sound, speed, delay):
        # Key on the actual Sound. Switching arrangements can replace the
        # samples under a cue number without closing the viewer.
        pcm = np.frombuffer(sound, np.int16).reshape(-1, channels)
        # _Sounds._prepare prepends silence to a gate impact. Keep the
        # attack out of the crossfade and scale the delay separately.
        pcm = pcm[round(delay * frequency):]
        if not len(pcm):
            return sound
        samples = np.concatenate(list(blocks(pcm, frequency, speed, -delay)))
        # An accelerated footstep may end mid-wave, even in the first
        # grain. Fade just the tip of the tail to avoid a click.
        n = min(len(samples) // 4, round(.002 * frequency))
        if n:
            samples[-n:] = np.rint(samples[-n:] * np.linspace(1, 0, n)[:, None])
        return mixer.Sound(buffer=samples)

    return convert


class MusicStream:
    """Feed one private music channel from the viewer's existing refresh.

    SDL joins consecutive blocks on its sample clock. Always keep one in
    reserve. A seek or a speed change can discard the rest immediately.
    """

    def __init__(self, mixer, channel, song, speed, offset):
        self.mixer, self.channel, self.speed = mixer, channel, speed
        self.frequency, bits, channels = mixer.get_init()
        if bits != -16:
            raise ValueError('Replay music needs signed 16-bit samples')
        self.pcm = np.frombuffer(song, np.int16).reshape(-1, channels)
        self.start(offset)

    def start(self, offset):
        self.reader = blocks(self.pcm, self.frequency, self.speed, offset)
        first = next(self.reader, None)
        self.channel.stop()
        if first is not None:
            self.channel.play(self.mixer.Sound(buffer=first))

    def feed(self, offset):
        if self.channel.get_queue() is not None:
            return True
        block = next(self.reader, None)
        if block is None:
            return False
        if not self.channel.get_busy():
            # A stalled window used up both blocks. Rejoin the picture
            # instead of playing an old passage late.
            self.start(offset)
        else:
            self.channel.queue(self.mixer.Sound(buffer=block))
        return True
