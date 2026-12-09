"""Wait in audio time, not wall time, in tests that hear SDL_mixer's real output.

SDL's dummy audio driver mixes one buffer, then sleeps for about one buffer.
On a loaded machine (shared macOS CI runners especially) those sleeps
overshoot, so the mixer falls behind the wall clock and a test that sleeps a
fixed time sees too little audio. MixClock counts the frames SDL_mixer has
actually mixed (its post-mix hook), so `wait(0.04)` means "after 40 ms of
mixed audio" on every machine.
"""

import ctypes
from pathlib import Path
import threading
import time

import numpy as np

CALLBACK = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)


def mixer_library():
    """pygame's already-loaded SDL_mixer (as pop2.audio_release loads it)."""
    import pygame
    from pygame import mixer

    library = Path(pygame.__file__).parent / 'SDL2_mixer.dll'
    return ctypes.CDLL(str(library) if library.exists() else mixer.__file__)


class MixClock:
    """Counts mixed frames; optionally keeps each mixed block (16-bit PCM)."""

    def __init__(self, library=None, keep_blocks=False):
        from pygame import mixer

        rate, bits, channels = mixer.get_init()
        self.rate, self.frame_bytes = rate, abs(bits) // 8 * channels
        self.frames = 0
        self.blocks = [] if keep_blocks else None
        self.condition = threading.Condition()
        self.library = library or mixer_library()
        self.library.Mix_SetPostMix.argtypes = [CALLBACK, ctypes.c_void_p]

        def mixed(_user, stream, length):
            if self.blocks is not None:
                self.blocks.append(np.frombuffer(ctypes.string_at(stream, length), np.int16).copy())
            with self.condition:
                self.frames += length // self.frame_bytes
                self.condition.notify_all()

        self.callback = CALLBACK(mixed)
        self.library.Mix_SetPostMix(self.callback, None)

    def wait(self, seconds):
        """Return once `seconds` more audio has been mixed (a stall fails the test)."""
        with self.condition:
            target = self.frames + round(seconds * self.rate)
            deadline = time.monotonic() + 5 + seconds * 20
            while self.frames < target:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise AssertionError(f'SDL mixed no audio for {seconds} s of requested time')
                self.condition.wait(remaining)

    def close(self):
        self.library.Mix_SetPostMix(CALLBACK(), None)
