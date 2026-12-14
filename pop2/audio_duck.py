"""Sample-clock balance between the two stone gate voices and falling debris."""

import ctypes
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np


GATE_IMPACT_GAIN = 10 ** (-9 / 20)
GATE_ONSET_GAIN = 10 ** (-18 / 20)
GATE_PAIR_GAIN = 10 ** (-3 / 20)


@lru_cache(maxsize=12)
def _curve(frames):
    # Prepare the shared curves when the gate is armed, outside SDL's
    # audio callback. Only scale the slice being mixed in this buffer.
    return ((1 - np.cos(np.linspace(0, np.pi, max(2, frames)))) / 2)[:, None]


class GainRamp:
    def __init__(self):
        self.target = self.gain = 1.0
        self.ramp = ()
        self.position = 0

    def move(self, target, curve=(), elapsed=0):
        if target == self.target:
            return
        self.origin = self.gain
        self.target = target
        self.ramp = curve
        self.position = min(elapsed, len(curve))
        if self.position == len(curve):
            self.gain = target

    def apply(self, samples):
        count = min(len(samples), len(self.ramp) - self.position)
        if count:
            blend = self.ramp[self.position:self.position + count]
            gains = self.origin + (self.target - self.origin) * blend
            samples[:count] = np.rint(samples[:count] * gains)
            self.position += count
            self.gain = float(gains[-1, 0])
        if count < len(samples):
            if self.target != 1:
                samples[count:] = np.rint(samples[count:] * self.target)
            self.gain = self.target


@dataclass
class Impact:
    frames: int = 0


class DuckEnvelope:
    def __init__(self, rate):
        self.attack = _curve(round(rate * .012))
        self.release = _curve(round(rate * .120))
        self.hold = round(rate * .250)
        self.recovery = _curve(round(rate * .700))
        self.pair = GainRamp()
        self.debris = GainRamp()
        self.first = True
        self.impact = None
        self.age = 0

    def apply(self, samples, impact, paired=False):
        # A simultaneous start has no previous level to fade from. If a
        # second gate joins or leaves later, ease the continuing voice.
        curve = self.attack if paired else self.release
        self.pair.move(GATE_PAIR_GAIN if paired else 1, () if self.first else curve)
        self.pair.apply(samples)

        if impact is not self.impact:
            self.impact = impact
            if impact is None:
                # Only an early stop needs this short release. Natural
                # completion must leave the ongoing recovery uninterrupted.
                self.debris.move(1, self.release)
            else:
                # The hit already supplies the attack of a newly opening
                # gate. Preserve more of a rumble that was already audible.
                self.age = impact.frames
                target = GATE_ONSET_GAIN if self.first else min(self.debris.gain, GATE_IMPACT_GAIN)
                self.debris.move(target, () if self.first else self.attack)
        self.first = False
        if impact is not None:
            # Start bringing the gate back under the fading debris, well
            # before cue 26 ends. A late gate joins at the impact's age.
            # Count locally across SDL splits at the gate's loop boundary.
            age = self.age
            self.age += len(samples)
            if self.age > self.hold:
                if age < self.hold:
                    self.debris.apply(samples[:self.hold - age])
                    samples = samples[self.hold - age:]
                self.debris.move(1, self.recovery, max(0, age - self.hold))
        self.debris.apply(samples)


class PcmGateDuck:
    def __init__(self, mixer):
        import pygame

        self.rate, bits, self.channels = mixer.get_init()
        if bits != -16:
            raise RuntimeError("Gate impact mixing requires signed 16-bit output")
        library = Path(pygame.__file__).parent / 'SDL2_mixer.dll'
        self.library = ctypes.CDLL(str(library) if library.exists() else mixer.__file__)
        callback_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p,
                                        ctypes.c_int, ctypes.c_void_p)
        done_type = ctypes.CFUNCTYPE(None, ctypes.c_int, ctypes.c_void_p)
        self.callback = callback_type(self.process)
        self.done_callback = done_type(self.finished)
        self.library.Mix_RegisterEffect.argtypes = [ctypes.c_int, callback_type,
                                                    ctypes.c_void_p, ctypes.c_void_p]
        self.library.Mix_RegisterEffect.restype = ctypes.c_int
        self.library.Mix_UnregisterEffect.argtypes = [ctypes.c_int, callback_type]
        self.library.Mix_UnregisterEffect.restype = ctypes.c_int
        self.roles = {}
        self.envelopes = {}
        self.impacts = {}

    def watch(self, channel, role):
        self.cancel(channel)
        self.roles[channel] = role
        if role == 'gate':
            self.envelopes[channel] = DuckEnvelope(self.rate)
        else:
            self.impacts[channel] = Impact()
        if not self.library.Mix_RegisterEffect(
                channel, self.callback, ctypes.cast(self.done_callback, ctypes.c_void_p), None):
            self.finished(channel, None)
            raise RuntimeError("Cannot apply the gate impact mix")

    def cancel(self, channel):
        if channel in self.roles:
            self.library.Mix_UnregisterEffect(channel, self.callback)
            self.finished(channel, None)

    def release(self, channel):
        # A silent release carrier can outlive its 12 ms fade by several
        # buffers. It no longer counts as a second moving gate.
        if channel in self.envelopes:
            self.roles[channel] = 'tail'

    def finished(self, channel, _user):
        # SDL ends the overlap on completion/stop/reuse, including while muted.
        # Pausing both channels naturally freezes the envelope's sample clock.
        self.roles.pop(channel, None)
        self.envelopes.pop(channel, None)
        self.impacts.pop(channel, None)

    def process(self, channel, stream, length, _user):
        envelope = self.envelopes.get(channel)
        if envelope is None:
            impact = self.impacts.get(channel)
            if impact is not None:
                impact.frames += length // (2 * self.channels)
            return
        pcm = (ctypes.c_int16 * (length // 2)).from_address(stream)
        samples = np.ctypeslib.as_array(pcm).reshape(-1, self.channels)
        impact = next(reversed(self.impacts.values()), None)
        paired = sum(role == 'gate' for role in self.roles.values()) > 1
        envelope.apply(samples, impact, paired)

    def close(self):
        for channel in tuple(self.roles):
            self.cancel(channel)
