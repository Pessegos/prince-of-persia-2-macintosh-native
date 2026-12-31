"""Synchronize the two launcher mixes to the sky animation."""

from concurrent.futures import ThreadPoolExecutor, wait
from math import exp, sqrt
from pathlib import Path
from time import perf_counter

import numpy as np

from .harbour import HALF_TURN
from .sounds import MUSIC_LIFT


MUSIC_DIR = Path(__file__).with_name("music")
# SDL has 128 volume steps. Put the previous maximum (100 steps) at 72
# and make up the difference in the decoded PCM. 128 / 72 is +5.00 dB.
MIX_MAX = 128
OLD_MAX = 100
MIDPOINT = round(MIX_MAX / MUSIC_LIFT)
SCORE_GAIN = OLD_MAX / MIDPOINT


def _decode(mixer, night, day):
    pair = mixer.Sound(str(night)), mixer.Sound(str(day))
    if night.parent != MUSIC_DIR:
        return pair, 1.0  # Local WAV previews already have their own levels.

    # Scale the bundled 16-bit masters once on the decoder thread. Keep
    # the same gain across both mixes, even if a future master peaks higher.
    tracks = [np.frombuffer(clip, dtype="<i2") for clip in pair]
    peak = max(max(int(p.max(initial=0)), -int(p.min(initial=0))) for p in tracks)
    gain = max(1.0, min(SCORE_GAIN, 32767 / max(1, peak)))
    if gain > 1:
        for samples in tracks:
            for start in range(0, len(samples), 65536):
                block = samples[start : start + 65536]
                block[:] = np.rint(block * gain)
    return pair, gain


class Bed:
    def __init__(self, sounds, prefs, returning):
        self.sounds = sounds
        self.night_path = sounds.project / "Harbour.wav"
        self.day_path = sounds.project / "Daylight.wav"
        # Keep a complete local preview pair usable. Never mix a preview
        # with a bundled recording, even when their lengths happen to match.
        if not (self.night_path.is_file() and self.day_path.is_file()):
            self.night_path = MUSIC_DIR / "Harbour.flac"
            self.day_path = MUSIC_DIR / "Daylight.flac"
        self.available = self.night_path.is_file() and self.day_path.is_file()
        self.loading = None
        self.level = prefs.launcher_music_percent
        self.gain = sounds.volume * min(100, max(0, prefs.music_percent)) / 100
        self.lift = 1.0
        self.clip = self.channel = None
        self.day_clip = self.day_channel = None
        self.balance = None
        self.daylight = 0.0
        self.done = False
        self.shown = 0.0
        self.last = perf_counter()
        self.start = self.last + (0.62 if returning else 0.10)
        self.sent = -1

    def fade(self):
        self.done = True
        if self.channel is not None and self.sounds.mixer:
            for channel in (self.channel, self.day_channel):
                # SDL skips fadeout when a channel is already at zero.
                if channel.get_volume() == 0:
                    channel.stop()
                else:
                    channel.fadeout(215)

    def stop(self):
        self.sounds.music_level = 0.0
        if self.loading is not None:
            # A quick exit can reach mixer.quit() during FLAC decoding.
            wait((self.loading,))
            self.loading = None
        if self.channel is not None and self.sounds.mixer:
            self.channel.stop()
            self.day_channel.stop()
        self.channel = self.clip = self.day_clip = self.day_channel = None
        self.balance = None

    def _prepare(self):
        if self.sounds.mixer is None:
            self.sounds._start()
        # Decode during the opening animation. Retire the worker as soon
        # as the pair is ready, even if the user muted during the load.
        worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix="Launcher music")
        self.loading = worker.submit(
            _decode, self.sounds.mixer, self.night_path, self.day_path
        )
        worker.shutdown(wait=False)

    def _open(self):
        (night, day), self.lift = self.loading.result()
        self.loading = None
        if not night.get_length() or day.get_length() != night.get_length():
            raise ValueError("Both scores must have the same number of frames")
        mixer = self.sounds.mixer
        self.clip, self.day_clip = night, day
        self.channel, self.day_channel = mixer.Channel(7), mixer.Channel(6)
        self.channel.set_volume(0)
        self.day_channel.set_volume(0)
        # Both recordings are phase-related. Start them back to back once
        # and leave both running even when one is silent or the user mutes.
        start_night, start_day = self.channel.play, self.day_channel.play
        start_night(night, -1)
        start_day(day, -1)

    def follow(self, orbit, now):
        t = abs(orbit.position(now) / HALF_TURN - 1.0)
        self.daylight = t * t * (3.0 - 2.0 * t)

    def _target(self, minimized):
        if minimized:
            return 0.0
        # Map the slider before applying Master and Music. The first half
        # spans the original range. Only the upper half adds gain.
        middle = OLD_MAX / self.lift
        if self.level <= 50:
            ticks = middle * self.level / 50
        else:
            ticks = middle + (MIX_MAX - middle) * (self.level - 50) / 50
        return ticks * self.gain

    def fading(self, minimized):
        return (
            self.channel is not None
            and not self.done
            and abs(self.shown - self._target(minimized)) > 0.1
        )

    def paint(self, minimized):
        if self.done or not self.available or not self.gain:
            return
        now = perf_counter()
        dt = max(0.0, min(0.15, now - self.last))
        self.last = now
        if not self.shown and (minimized or not self.level):
            return
        import pygame

        try:
            if self.clip is None and self.loading is None:
                self._prepare()
                return
            if now < self.start:
                return
            if self.clip is None:
                if not self.loading.done():
                    return
                self._open()
            target = self._target(minimized)
            # A mute click should respond even during the opening fade.
            opening = target and now < self.start + 1.6
            tau = 0.105 if minimized else (0.53 if opening else 0.046)
            self.shown = target + (self.shown - target) * exp(-dt / tau)
            if self.shown < 0.1 and not target:
                self.shown = 0.0
            # Includes Master. A mute takes effect for the next sweep immediately.
            self.sounds.music_level = min(target, self.shown) * self.lift / OLD_MAX
            v = round(self.shown)
            # Add a small lift at dusk, then split the total between
            # channels so the 1% setting never rounds down to silence.
            d = self.daylight
            total = round(v / sqrt(1 - 0.32 * d * (1.0 - d)))
            day = round(total * d)
            balance = (total - day, day)
            if balance != self.balance:
                self.channel.set_volume(balance[0] / MIX_MAX)
                self.day_channel.set_volume(balance[1] / MIX_MAX)
                self.balance = balance
            self.sent = v
        except (pygame.error, OSError, ValueError):
            self.available = False
            self.stop()
