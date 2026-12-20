"""Pitch-preserving replay music at half and double speed.

Use waveform similarity overlap-add on short spans of the current song.
Both channels take the same cut. Only the replay reads these samples and
no changed sound is ever written to the game's sound bank.
"""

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


def grains(pcm, hop, speed):
    """Crossfade adjacent grains. The search never shifts later deadlines."""
    step = int(hop * speed)
    radius = hop * 3 // 8
    fade = (.5 - .5 * np.cos(np.linspace(0, np.pi, hop, dtype=np.float32)))[:, None]
    tail = None
    for centre in range(0, len(pcm), step):
        start = max(0, centre - radius)
        stop = centre + radius + 2 * hop
        samples = pcm[start:stop].astype(np.float32)
        if stop > len(pcm):
            samples = np.pad(samples, ((0, stop - len(pcm)), (0, 0)))
        if tail is None:
            at = 0
            yield samples[:hop]
        else:
            at = radius + matching_shift(tail, samples[:hop + 2 * radius], radius)
            yield tail + (samples[at:at + hop] - tail) * fade
        tail = samples[at + hop:at + 2 * hop]


def blocks(pcm, frequency, speed, offset=0):
    """Yield signed 16-bit blocks at device frequency, starting in source seconds."""
    if speed not in (.5, 2):
        raise ValueError('Expected half or double speed')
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
    for grain in grains(source, hop, speed):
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
