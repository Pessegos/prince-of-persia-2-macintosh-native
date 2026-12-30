"""Launcher clicks and short musical phrases from the local import."""

from time import perf_counter

import numpy as np

from pop2.music_transition import fade_pcm


RATE = 22050
MUSIC_LIFT = 10 ** (5 / 20)
# The filtered magic cue sits over the music in either direction.
MAGIC_GAIN = 0.08 * 10 ** (4 / 20)  # +4 dB relative to the original mix


def note(hz, seconds, gain, colour="key"):
    t = np.arange(round(seconds * RATE)) / RATE
    phase = 2 * np.pi * hz * t
    if colour == "key":
        # A short wooden tap, with a higher, softer contact transient.
        attack = 0.00055
        tone = (
            np.sin(phase + 0.75 * (1 - np.exp(-420 * t)))
            + 0.40 * np.sin(phase * 1.72) * np.exp(-110 * t)
            + 0.19 * np.sin(phase * 3.13) * np.exp(-245 * t)
        )
    else:
        attack = 0.0028
        tone = (
            np.sin(phase)
            + 0.21 * np.sin(2.005 * phase) * np.exp(-12 * t)
            + 0.11 * np.sin(3.017 * phase) * np.exp(-25 * t)
            + 0.065 * np.sin(5.09 * phase) * np.exp(-70 * t)
        )
    envelope = (
        (1 - np.exp(-t / attack))
        * np.exp(-5 * t / seconds)
        * np.minimum(1, (seconds - t) / 0.004)
    )
    return gain * envelope * tone


def chord(*sounds):
    pieces = [(round(RATE * start), note(*args)) for start, *args in sounds]
    mix = np.zeros(max(t + len(s) for t, s in pieces))
    for t, s in pieces:
        mix[t : t + len(s)] += s
    assert np.abs(mix).max() < 0.35
    return np.rint(mix * 32767).astype("<i2")


def cues():
    # Keep ordinary controls dry. Reserve sustained notes for changes of state.
    return {
        "tap": chord((0, 870, 0.042, 0.105), (0.012, 540, 0.037, 0.060)),
        "open": chord((0, 605, 0.048, 0.108), (0.054, 918, 0.094, 0.095)),
        "close": chord((0, 885, 0.042, 0.097), (0.052, 540, 0.079, 0.102)),
        "ready": chord(
            (0, 659.26, 0.18, 0.083, "glass"), (0.11, 987.77, 0.35, 0.078, "glass")
        ),
    }


class Sounds:
    """The musical accents are available only after a local import."""

    # The desert's marked stone sinks, then the exit opens.
    MUSIC = {
        "enter": (46, 0.43),
        "return": (47, 40 / 128),  # Mixer gain used by the HTML audition.
        "day": (24, MAGIC_GAIN),
        "night": (24, MAGIC_GAIN),
    }

    def __init__(self, project, preferences):
        self.project = project
        self.folder = project / "assets" / "audio"
        self.enabled = preferences.launcher_sounds
        self.volume = max(0, min(1, preferences.master_percent / 100))
        self.music_level = 0.0
        self.mixer = None
        self.clips = {}
        self.voice = None
        self.last_magic = float("-inf")

    def _start(self):
        import pygame.mixer as mixer

        mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
        self.mixer = mixer
        for key, samples in cues().items():
            at = np.arange(0, len(samples), RATE / 48000)
            mono = np.interp(at, np.arange(len(samples)), samples).astype("<i2")
            self.clips[key] = mixer.Sound(buffer=mono.repeat(2).tobytes())

    def _music(self, key):
        cue, gain = self.MUSIC[key]
        clip = self.mixer.Sound(str(self.folder / f"cue-{cue}.wav"))
        if key == "return":
            # Keep both instruments through the seventh note of Succeed.
            # Match the audition's gain before the fade, then apply Master once.
            rate, _, channels = self.mixer.get_init()
            end = round(0.930 * rate) * channels
            samples = np.frombuffer(clip.get_raw(), "<i2")[:end]
            phrase = (samples * gain).astype("<i2").tobytes()
            clip = self.mixer.Sound(buffer=fade_pcm(phrase, rate, channels, out=0.100))
            gain = 1.0
        elif key in ("night", "day"):
            # Keep the original sweep, but leave the bass and lower midrange
            # to the sustained music. A centred moving average has no delay.
            raw = np.frombuffer(clip.get_raw(), "<i2").reshape(-1, 2)
            step = 0.75 if key == "night" else 1.0
            at = np.arange(0, len(raw), step)
            signal = np.column_stack(
                [np.interp(at, np.arange(len(ch)), ch) for ch in raw.T]
            )
            rate = self.mixer.get_init()[0]
            radius = round(rate * 0.00114)
            acc = np.cumsum(np.pad(signal, ((radius + 1, radius), (0, 0))), axis=0)
            n = radius * 2 + 1
            signal -= 0.81 * (acc[n:] - acc[:-n]) / n
            t = np.arange(len(at)) / rate
            env = np.sin(np.minimum(1, t / 0.116) * np.pi / 2) ** 2
            env *= np.minimum(1, (len(at) / rate - t) / 0.16)
            signal *= env[:, None]
            # A little space around the magic, with a soft tail to either side.
            wet = np.zeros((len(signal) + round(0.56 * rate), 2))
            wet[: len(signal)] = signal
            taps = (
                (0.068, 0.19),
                (0.103, 0.14),
                (0.171, 0.115),
                (0.235, 0.09),
                (0.296, 0.061),
                (0.389, 0.041),
                (0.51, 0.024),
            )
            for i, (delay, weight) in enumerate(taps):
                for ch in range(2):
                    j = round((delay + 0.008 * ((i + ch) % 2)) * rate)
                    wet[j : j + len(signal), ch] += signal[:, ch] * weight
            # Cache the full sweep before rounding. Choose its playback level
            # on each switch, including switches after a mute or a slider move.
            pcm = np.rint(wet * (gain * MUSIC_LIFT)).clip(-32768, 32767).astype("<i2")
            clip = self.mixer.Sound(buffer=pcm.tobytes())
            gain = 1.0
        clip.set_volume(gain * self.volume)
        return clip

    def play(self, key):
        if not self.enabled or not self.volume:
            return
        import pygame

        try:
            if self.mixer is None:
                self._start()
            if key not in self.clips:
                self.clips[key] = self._music(key)
            clip = self.clips[key]
            if key in self.MUSIC:
                magic = key in ("day", "night")
                if magic:
                    now = perf_counter()
                    if now - self.last_magic < 0.32:
                        return
                    self.last_magic = now
                    # Preserve the old sweep when quiet. Once the score exceeds
                    # its old maximum, keep their original full-volume balance.
                    level = max(self.volume, self.music_level) / MUSIC_LIFT
                    clip.set_volume(round(level * 128) / 128)
                if self.voice and self.voice.get_busy():
                    if magic:
                        self.voice.fadeout(125)
                    else:
                        self.voice.stop()
                self.voice = clip.play()
            else:
                clip.set_volume(self.volume)
                clip.play()
        except (OSError, ValueError, pygame.error):
            # Missing import, or no audio output on this machine.
            return

    def close(self):
        if self.mixer:
            self.mixer.quit()
            self.clips.clear()
            self.voice = None
            self.mixer = None
