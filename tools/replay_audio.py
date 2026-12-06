"""Capture real Windows replay audio through SDL_mixer's post-mix callback."""

from contextlib import ExitStack, contextmanager
import ctypes
import json
import os
from pathlib import Path
import random
import time
from unittest.mock import patch
import wave

from pop2.audio import AudioEngine


class ReplayAudio:
    def __init__(self, destination, mixer, stack, interval):
        import pygame

        self.rate, bits, channels = mixer.get_init()
        if bits != -16:
            raise RuntimeError('Replay audio needs a signed 16-bit SDL mixer')
        self.sample_width = 2 * channels
        self.sample = 0
        self.frame = -1
        self.events = []
        self.interval = interval
        self.last_update = None
        self.wav = stack.enter_context(wave.open(str(destination / 'windows-audio.wav'), 'wb'))
        self.wav.setparams((channels, 2, self.rate, 0, 'NONE', 'not compressed'))
        library = Path(pygame.__file__).parent / 'SDL2_mixer.dll'
        self.library = ctypes.CDLL(str(library) if library.exists() else mixer.__file__)
        self.library.Mix_SetPostMix.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        self.library.Mix_SetPostMix.restype = None
        callback_type = ctypes.CFUNCTYPE(None, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int)
        self.callback = callback_type(self.write_pcm)
        self.library.Mix_SetPostMix(self.callback, None)
        self.active = True
        stack.callback(self.stop_pcm)

    def stop_pcm(self):
        if self.active:
            self.library.Mix_SetPostMix(None, None)
            self.active = False

    def write_pcm(self, _user, stream, length):
        self.wav.writeframesraw(ctypes.string_at(stream, length))
        self.sample += length // self.sample_width

    def event(self, name, args=(), options=None):
        self.events.append(dict(frame=self.frame, sample=self.sample, event=name,
                                args=args, options=options or {}))

    def wrap(self, target, name, stack, prefix):
        method = getattr(target, name)

        def observed(*args, **options):
            self.event(f'{prefix}.{name}', args, options)
            return method(*args, **options)

        stack.enter_context(patch.object(target, name, observed))

    def update(self, frame, level, *, interval=None):
        # Retain the real mixer clock and record any host scheduling slippage.
        if self.last_update is not None:
            delay = self.last_update + (self.interval if interval is None else interval) - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
        self.last_update = time.perf_counter()
        self.frame = frame
        self.event('update', (level,))


@contextmanager
def capture_replay_audio(scene, destination, interval=.101):
    with ExitStack() as stack:
        # Capture the actual mixer output without opening the shared speakers.
        stack.enter_context(patch.dict(os.environ, SDL_AUDIODRIVER='dummy'))
        audio = AudioEngine(rng=random.Random(1))
        stack.callback(audio.close)
        capture = ReplayAudio(destination, audio.playback.mixer, stack, interval)
        for name in ('add_sound', 'add_song', 'stop_sound', 'stop_song', 'play_intro'):
            capture.wrap(audio, name, stack, 'engine')
        for name in ('play', 'play_effect', 'stop', 'stop_effect', 'sustain_gate', 'release_gate', 'pause'):
            capture.wrap(audio.playback, name, stack, 'mixer')
        if scene.game is not None:
            audio.configure_level(scene.game.level.data)
        stack.enter_context(patch.object(scene, 'audio', audio))
        yield capture
        capture.event('end')
        time.sleep(interval)
        capture.stop_pcm()
        if capture.sample == 0:
            raise RuntimeError('SDL supplied no mixed audio')
        report = dict(rate=capture.rate, interval=interval, samples=capture.sample, events=capture.events)
        (destination / 'windows-audio.json').write_text(json.dumps(report, indent=2) + '\n',
                                                       encoding='utf-8')
