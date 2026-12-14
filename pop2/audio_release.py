"""PCM loop joins and sample-accurate releases on live mixer channels."""

import ctypes
from pathlib import Path

import numpy as np


def seamless_loop(raw, channels, overlap):
    samples = np.frombuffer(raw, dtype=np.int16).reshape(-1, channels)
    overlap = min(overlap, len(samples) // 4)
    if overlap < 2:
        return raw
    gain = ((1 - np.cos(np.linspace(0, np.pi, overlap))) / 2)[:, None]
    loop = samples[overlap:].copy()
    loop[-overlap:] = np.rint(samples[-overlap:] * (1 - gain) + samples[:overlap] * gain)
    # Start near zero without adding a fade or a quiet patch on each repeat.
    start = np.abs(loop[:overlap].astype(np.int32)).max(axis=1).argmin()
    return np.roll(loop, -start, axis=0).tobytes()


class PcmRelease:
    def __init__(self, mixer):
        import pygame

        self.rate, bits, self.channels = mixer.get_init()
        if bits != -16:
            raise RuntimeError("PCM release requires signed 16-bit mixer output")
        # Windows wheels bundle the DLL; POSIX resolves the dependency through
        # the mixer extension, ensuring this is pygame's already-loaded SDL.
        library = Path(pygame.__file__).parent / "SDL2_mixer.dll"
        self.library = ctypes.CDLL(str(library) if library.exists() else mixer.__file__)
        callback_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_void_p)
        self.callback = callback_type(self.process)
        self.library.Mix_RegisterEffect.argtypes = [ctypes.c_int, callback_type,
                                                    ctypes.c_void_p, ctypes.c_void_p]
        self.library.Mix_RegisterEffect.restype = ctypes.c_int
        self.library.Mix_UnregisterEffect.argtypes = [ctypes.c_int, callback_type]
        self.library.Mix_UnregisterEffect.restype = ctypes.c_int
        self.library.Mix_ExpireChannel.argtypes = [ctypes.c_int, ctypes.c_int]
        self.library.Mix_ExpireChannel.restype = ctypes.c_int
        self.gain = self.curve(.012)
        self.positions = {}

    def curve(self, seconds):
        return ((1 + np.cos(np.linspace(0, np.pi, round(self.rate * seconds)))) / 2)[:, None]

    def _begin(self, channel, name):
        self.cancel(channel)
        self.positions[channel] = 0
        if not self.library.Mix_RegisterEffect(channel, self.callback, None, None):
            del self.positions[channel]
            raise RuntimeError(f"Cannot apply the {name} audio release")

    def start(self, channel):
        self._begin(channel, "gate")
        # The channel is silent after 12 ms; retire it after several buffers.
        self.expire(channel, 80)

    def expire(self, channel, milliseconds):
        self.library.Mix_ExpireChannel(channel, milliseconds)

    def cancel(self, channel):
        if channel in self.positions:
            self.library.Mix_UnregisterEffect(channel, self.callback)
            del self.positions[channel]

    def process(self, channel, stream, length, _user):
        position = self.positions[channel]
        if position >= len(self.gain):
            ctypes.memset(stream, 0, length)
            return
        pcm = (ctypes.c_int16 * (length // 2)).from_address(stream)
        samples = np.ctypeslib.as_array(pcm).reshape(-1, self.channels)
        self.positions[channel] = self.apply(samples, self.gain, position)

    @staticmethod
    def apply(samples, gain, position):
        count = max(0, min(len(samples), len(gain) - position))
        samples[:count] = np.rint(samples[:count] * gain[position:position + count])
        samples[count:] = 0
        return position + count


class AmbientTail(PcmRelease):
    """Release one interrupted loop or song from its exact playback position."""

    channel = None

    def fade(self, channel, index, seconds):
        self.stop()
        if not channel.get_busy() or not channel.get_volume():
            channel.stop()
            return
        self.gain = self.curve(seconds)
        self.channel, self.index = channel, index
        self._begin(index, "ambient")

    def retire(self):
        # SDL expiry uses wall time. A pause or a slow device must not cut
        # the fade short. Stop on the game thread after mixing the last frame.
        if self.channel is not None and (not self.channel.get_busy()
                                         or self.positions[self.index] >= len(self.gain)):
            self.stop()

    def stop(self):
        if self.channel is not None:
            self.channel.stop()
            self.cancel(self.index)
            self.channel = None
