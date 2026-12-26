"""Synchronize the two optional launcher mixes to the sky animation."""

from math import exp, sqrt
from time import perf_counter

from .harbour import HALF_TURN


class Bed:
    def __init__(self, sounds, prefs, returning):
        self.sounds = sounds
        self.night_path = sounds.project / "Harbour.wav"
        self.day_path = sounds.project / "Daylight.wav"
        self.available = self.night_path.is_file() and self.day_path.is_file()
        self.level = prefs.launcher_music_percent
        self.gain = sounds.volume * min(100, max(0, prefs.music_percent)) / 100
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
        if self.channel is not None and self.sounds.mixer:
            self.channel.stop()
            self.day_channel.stop()
        self.channel = self.clip = self.day_clip = self.day_channel = None
        self.balance = None

    def _open(self):
        if self.sounds.mixer is None:
            self.sounds._start()
        mixer = self.sounds.mixer
        night = mixer.Sound(str(self.night_path))
        day = mixer.Sound(str(self.day_path))
        if not night.get_length() or day.get_length() != night.get_length():
            raise ValueError("Both scores must have the same number of frames")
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

    def fading(self, minimized):
        target = 0 if minimized else self.level * self.gain
        return (
            self.channel is not None
            and not self.done
            and abs(self.shown - target) > 0.1
        )

    def paint(self, minimized):
        if self.done or not self.available or not self.gain:
            return
        now = perf_counter()
        dt = max(0.0, min(0.15, now - self.last))
        self.last = now
        target = 0 if minimized else self.level
        if now < self.start or not (target or self.shown):
            return
        import pygame

        try:
            if self.clip is None:
                self._open()
            target *= self.gain
            # A mute click should respond even during the opening fade.
            opening = target and now < self.start + 1.6
            tau = 0.105 if minimized else (0.53 if opening else 0.046)
            self.shown = target + (self.shown - target) * exp(-dt / tau)
            if self.shown < 0.1 and not target:
                self.shown = 0.0
            v = round(self.shown)
            # Add a small lift at dusk, then split the total between
            # channels so the 1% setting never rounds down to silence.
            d = self.daylight
            total = round(v / sqrt(1 - 0.32 * d * (1.0 - d)))
            day = round(total * d)
            balance = (total - day, day)
            if balance != self.balance:
                self.channel.set_volume(balance[0] / 128.0)
                self.day_channel.set_volume(balance[1] / 128.0)
                self.balance = balance
            self.sent = v
        except (pygame.error, OSError, ValueError):
            self.available = False
            self.stop()
