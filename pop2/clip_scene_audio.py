"""One picture clock for all audio tracks in a Full + story export."""

import wave

import numpy as np

from pop2.audio import MAC_MUSIC, scene_sound_key
from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.clip_audio import RATE, SAMPLES
from pop2.clip_settings import EFFECTS


READ_ERRORS = (OSError, EOFError, ValueError, TypeError, KeyError, wave.Error)
CONTINUES = {'carpet': 115, 'vision': 182, 'horse': 25006, 'tower': 25009}


class SceneAudio:
    """Supply IntroPlayer with score metadata without opening a sound device.

    Use the main track's waits and markers (Macintosh for effects only).
    Alternate scores start and stop with the same pictures, at native pitch.
    Narration and sound effects are shared, like the effects in gameplay.
    """

    def __init__(self, mixer):
        self.mixer = mixer
        primary = mixer.tracks[0]
        self.music_source = MAC_MUSIC if primary == EFFECTS else primary

    def song_metadata(self, cue):
        if self.music_source != MAC_MUSIC:
            try:
                entry = self.mixer.song_entry(cue, self.music_source)
                if entry.get('music_source'):
                    return dict(duration=entry['duration'], markers=dict(entry['markers']), kind=0)
            except READ_ERRORS:
                # The chapter's own Mac metadata can still time the pictures.
                self.mixer.missing = True

    def scene_metadata(self, sounds):
        if self.music_source == MAC_MUSIC:
            return sounds
        result = dict(sounds)
        for key, sound in sounds.items():
            if sound.get('kind') == 0:
                meta = self.song_metadata(int(key) if str(key).isdigit() else key)
                if meta:
                    result[key] = {**sound, **meta}
        return result

    def handoff(self, chapter, timeline, ticks):
        """Only these four scenes leave a song running in the live game."""
        songs = timeline.cues[0]
        if not songs or chapter.key not in CONTINUES:
            return None
        cue, began, ended = songs[-1]
        if cue != CONTINUES[chapter.key] or ended < timeline.duration - 1e-8:
            return None
        # Chapter waits are fractional seconds. Cover the rest of the last
        # video tick, then continue at the next sample without a silent gap.
        songs[-1] = cue, began, ticks / TICKS_PER_SECOND
        key = scene_sound_key(cue, 0)
        return (key if key in self.mixer.bank.scene_cues else cue), ticks * SAMPLES - round(began * RATE)

    def _add(self, audio, cues, start, stop, source):
        bank = self.mixer.bank
        effects = source == EFFECTS
        for cue, began, ended in cues:
            # An inherited carpet or throne song starts before this chapter.
            origin, end = round(began * RATE), round(ended * RATE)
            a, b = max(start, origin), min(stop, end)
            if a >= b:
                continue
            key = scene_sound_key(cue, int(effects))
            try:
                if effects:
                    entry = bank.scene_cues.get(key) or bank.cues[str(cue)]
                    if entry.get('kind') != 'pcm':
                        raise ValueError('Invalid chapter effect')
                    sample = self.mixer.samples(entry, MAC_MUSIC, a - origin, b - a)
                else:
                    song = key if key in bank.scene_cues else cue
                    sample = self.mixer.song(song, source, a - origin, b - a)
            except READ_ERRORS:
                self.mixer.missing = True
                continue
            if sample is not None:
                audio[a - start:a - start + len(sample)] += sample

    def window(self, cues, start, stop, *, fade_out=0):
        start, stop = start * SAMPLES, stop * SAMPLES
        effects = np.zeros((stop - start, 2), dtype='f')
        self._add(effects, cues[1], start, stop, EFFECTS)
        # The credits song outlasts the four pages. Follow their last
        # fade to silence, even if it straddles two PCM windows.
        gain = None
        if fade_out:
            end = round(cues[0][-1][2] * RATE)
            length = round(fade_out * RATE)
            if stop > end - length:
                gain = np.clip((end - 1 - np.arange(start, stop)) / length, 0, 1)
        result = []
        for source in self.mixer.tracks:
            if source == EFFECTS:
                audio = effects
            else:
                audio = effects.copy()
                self._add(audio, cues[0], start, stop, source)
                audio *= .7
                if gain is not None:
                    audio *= gain[:, None]
            result.append(memoryview(np.clip(audio, -32768, 32767).astype('<i2').tobytes()))
        return result
