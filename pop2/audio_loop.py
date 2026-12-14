"""Original effect introductions and sustain regions on SDL's sample clock."""

import ctypes
import hashlib
import wave

import numpy as np

from pop2.audio_release import AmbientTail


# Optional metadata was absent from older imports. Recognize only the
# original PCM before applying the corresponding resource's offsets.
LEGACY_GATE_PCM = '235bf026660e45b488948d9dfcca6eaa493b1d15cf43ee2a75e3f1f6b39e6178'
LEGACY_ROCK_PCM = '5ed378109533e3a4573ae29349fc26046dff35ff1e226ba58b4c5057570d7109'
LEGACY_TRAPDOOR_PCM = '488cf5310e70e8aa5097ea0391231dbca9400bfcf87bb080a13f0856ec88d5b0'
LEGACY_DISARM_PCM = '6f0dfac6a8ba990d9b2914feb835cc6029d82216651563b9aa3c404b8a1641e4'
LEGACY_FIREBALL_PCM = '1652b4b137a2cd1846a3b87a6f41a2d15beef9b8ec9a5d1d9b77c813c12692b6'


def gate_loop_bounds(path, metadata, output_rate):
    return _loop_bounds(path, metadata, output_rate, LEGACY_GATE_PCM, 11524, 5025, 11520)


def rock_loop_bounds(path, metadata, output_rate):
    return _loop_bounds(path, metadata, output_rate, LEGACY_ROCK_PCM, 17525, 3184, 17471)


def trapdoor_loop_bounds(path, metadata, output_rate):
    return _loop_bounds(path, metadata, output_rate, LEGACY_TRAPDOOR_PCM, 6428, 0, 6428)


def disarm_loop_bounds(path, metadata, output_rate):
    return _loop_bounds(path, metadata, output_rate, LEGACY_DISARM_PCM, 4255, 0, 4255)


def fireball_loop_bounds(path, metadata, output_rate):
    return _loop_bounds(path, metadata, output_rate, LEGACY_FIREBALL_PCM, 17778, 10266, 17776)


def _loop_bounds(path, metadata, output_rate, digest, length, start, end):
    with wave.open(str(path)) as reader:
        rate, frames = reader.getframerate(), reader.getnframes()
        loop = metadata.get('loop')
        if loop is None:
            if (reader.getnchannels(), reader.getsampwidth(), rate, frames) != (1, 2, 11025, length):
                return None
            pcm = reader.readframes(frames)
            if hashlib.sha256(pcm).hexdigest() != digest:
                return None
            loop = dict(rate=11025, start=start, end=end, count=65535)
        if (loop.get('count') != 65535 or loop.get('rate') != rate
                or not isinstance(loop.get('start'), int) or not isinstance(loop.get('end'), int)
                or not 0 <= loop['start'] < loop['end'] <= frames):
            raise ValueError('Invalid effect sustain loop; import the game again')
        return round(loop['start'] * output_rate / rate), round(loop['end'] * output_rate / rate)


class PcmSustain:
    def __init__(self, library, raw, channels, start, end, *, blend=0):
        self.library, self.channels = library, channels
        self.samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, channels)
        if not 0 <= start < end <= len(self.samples):
            raise ValueError('Effect loop is outside the loaded PCM')
        # Blend toward the lead-in just before the loop start, so the
        # wrap follows adjacent samples without shifting either endpoint.
        blend = min(blend, start, end - start)
        if blend > 1:
            gain = ((1 + np.cos(np.linspace(0, np.pi, blend))) / 2)[:, None]
            self.samples = self.samples.copy()
            self.samples[end-blend:end] = np.rint(
                self.samples[end-blend:end] * gain + self.samples[start-blend:start] * (1 - gain))
        self.start_frame, self.end_frame = start, end
        self.positions = {}
        callback_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_void_p)
        done_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p)
        self.callback = callback_type(self.process)
        self.done_callback = done_type(self.finished)

    def start(self, channel, position=0):
        # MixerPlayback stops the carrier channel first. Register before play,
        # so the very first audio buffer begins at frame zero, without a race.
        self.cancel(channel)
        self.positions[channel] = position
        if not self.library.Mix_RegisterEffect(
                channel, self.callback, ctypes.cast(self.done_callback, ctypes.c_void_p), None):
            self.finished(channel, None)
            raise RuntimeError('Cannot apply the effect sustain loop')

    def cancel(self, channel):
        if channel in self.positions:
            self.library.Mix_UnregisterEffect(channel, self.callback)
            self.finished(channel, None)

    def finished(self, channel, _user):
        self.positions.pop(channel, None)

    def fill(self, samples, position):
        written = 0
        while written < len(samples):
            count = min(len(samples) - written, self.end_frame - position)
            samples[written:written + count] = self.samples[position:position + count]
            written += count
            position += count
            if position == self.end_frame:
                position = self.start_frame
        return position

    def process(self, channel, stream, length, _user):
        position = self.positions.get(channel)
        if position is None:
            return
        pcm = (ctypes.c_int16 * (length // 2)).from_address(stream)
        samples = np.ctypeslib.as_array(pcm).reshape(-1, self.channels)
        self.positions[channel] = self.fill(samples, position)

    def close(self):
        for channel in tuple(self.positions):
            self.cancel(channel)


class EffectLoop(PcmSustain):
    """One mixed effect, optionally preceded by a separate opening cue."""

    def __init__(self, mixer, sound, bounds, release, *, opening=None, blend=0, timeout_ms=None):
        self.tail = AmbientTail(mixer)
        self.release = release
        # A missing stop must never keep playing after the object disappears.
        self.timeout_ms = timeout_ms or max(250, round(sound.get_length() * 1000))
        prefix = opening.get_raw() if opening is not None else b''
        self.prefix_frames = len(prefix) // (2 * self.tail.channels)
        start, end = bounds
        raw = sound.get_raw()
        # SDL truncates the resampled buffer length. The trapdoor's
        # full-file end rounds one frame beyond it at 48 kHz.
        frames = len(raw) // (2 * self.tail.channels)
        if end == frames + 1:
            end = frames
        super().__init__(self.tail.library, prefix + raw, self.tail.channels,
                         self.prefix_frames + start, self.prefix_frames + end, blend=blend)

    def renew(self, index):
        self.tail.expire(index, self.timeout_ms)
