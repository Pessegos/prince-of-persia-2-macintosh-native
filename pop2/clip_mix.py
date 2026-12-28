"""Offline soundtrack selection. Read only the player's imported game WAVs.

Mix once per short window, including any notes and effects already playing
at its start. Never seek the live channels or use paths from a recording.
"""

from bisect import bisect_right
from pathlib import Path
import wave

import numpy as np

from pop2.audio import MAC_MUSIC, DOS_MUSIC_SOURCES, dos_music, dos_music_entry, scene_sound_key
from pop2.clip_audio import Effects, RATE, SAMPLES, mix_effects
from pop2.clip_settings import EFFECTS
from pop2.ghost_pose import BRANCH
from pop2.ghost_sound import AMBIENT, MUSIC, SILENCE
from pop2.paths import ASSET_DIR


def _events(track, cuts=(), carries=()):
    # A branch or a new level stops a song even if the replay has no
    # explicit stop cue. New cues at that same tick take precedence.
    events = dict.fromkeys(cuts)
    for part in track.levels.values():
        events[part.start] = None
        for visit in part.visits:
            if visit.tick and part.pose_at(visit.tick).flags & BRANCH:
                events[part.start + visit.tick] = None
        for index, played in part.stage.sounds:
            at = part.start + (part.ends[index - 1] if index else 0)
            for kind, cue, offset in played:
                if kind in (MUSIC, AMBIENT):
                    events[at] = cue, offset * SAMPLES
                elif kind == SILENCE:
                    events[at] = None
    # A film-managed song is normally absent from the gameplay log (or
    # stored as silence). For the carpet the log carries a rounded offset.
    # Keep the film's exact next sample unless a new song has taken over.
    for at, cue, offset in carries:
        event = events.get(at)
        if event is None or (event[0] == cue and event[1] > 0):
            events[at] = cue, offset
    return sorted(events.items())


def _read(path, offset, count):
    """Resample just this interval at its absolute sample position."""
    with wave.open(str(path), 'rb') as wav:
        rate, channels = wav.getframerate(), wav.getnchannels()
        if wav.getsampwidth() != 2 or channels not in (1, 2) or not 8000 <= rate <= 192000:
            raise ValueError('Unsupported local song')
        count = min(count, round(wav.getnframes() * RATE / rate) - offset)
        if count <= 0:
            return None
        first = offset * rate // RATE
        wav.setpos(first)
        data = wav.readframes((offset + count) * rate // RATE + 2 - first)
    source = np.frombuffer(data, dtype='<i2').reshape(-1, channels)
    if rate == RATE:
        return source[:count].astype('f')
    times = np.arange(offset, offset + count) * (rate / RATE) - first
    return np.column_stack([np.interp(times, np.arange(len(col)), col) for col in source.T]).astype('f')


class Mix:
    def __init__(self, track, tracks, ambience=None, directory=ASSET_DIR / 'audio', *, cuts=(), carries=()):
        self.track = track
        self.tracks = tracks
        self.ambience = ambience
        self.directory = Path(directory)
        self.bank = Effects(directory)
        self.cuts = cuts
        self.events = _events(track, cuts, carries) if tracks != (EFFECTS,) else []
        self.rides = {}
        self.arrangements = {s: dos_music(directory, s) for s in tracks if s in DOS_MUSIC_SOURCES}
        self.missing = False

    def song_entry(self, cue, source):
        entry = self.bank.scene_cues.get(cue) or self.bank.cues.get(str(cue))
        if not entry or entry.get('kind') != 'midi':
            raise ValueError('Unknown local song')
        if source != MAC_MUSIC:
            dos = self.arrangements.get(source)
            if not dos:
                raise ValueError('Missing soundtrack')
            # Match the game's Macintosh fallback for unmapped cues.
            entry = dos_music_entry(self.directory, dos, cue, entry, source) or entry
        return entry

    def song(self, cue, source, offset, count):
        entry = self.song_entry(cue, source)
        if cue != scene_sound_key(25006, 0):
            return self.samples(entry, source, offset, count)
        # The horse's theme has a shorter, softened ending in the port.
        # Apply the same envelope once, even across a window or level cut.
        if source not in self.rides:
            from pop2.audio import trim_song
            from pop2.music_transition import HORSE_END_SECONDS, horse_music_ending

            pcm = self.samples(dict(entry, music_db=0), source, 0, round(HORSE_END_SECONDS * RATE))
            if pcm is None:
                return None
            channels = pcm.shape[1]
            raw = np.clip(pcm, -32768, 32767).astype('<i2').tobytes()
            faded = horse_music_ending(raw, RATE, channels)
            samples = np.frombuffer(faded, '<i2')
            if entry.get('music_db'):
                samples = samples.copy()
                trim_song(samples, entry['music_db'])
            self.rides[source] = samples.reshape(-1, channels)
        return self.rides[source][offset:offset + count]

    def samples(self, entry, source, offset, count):
        if entry.get('silent'):
            return None
        folder = self.directory / entry.get('music_source', '')
        path = self.directory / entry['file']
        if (folder not in (self.directory, self.directory / source) or path.parent != folder
                or path.suffix.lower() != '.wav' or path.resolve().parent != folder.resolve()):
            raise ValueError('Invalid local song path')
        sample = _read(path, offset, count)
        if sample is not None and entry.get('music_db'):
            sample *= 10 ** (entry['music_db'] / 20)
        return sample

    def _mix(self, effects, start, stop, source):
        if source == EFFECTS:
            return effects
        # The same effects bed stays audible on every arrangement, even
        # where the DOS score has a deliberate rest. Reserve mix headroom.
        audio = np.frombuffer(effects, '<i2').reshape(-1, 2).astype('f') * .7
        first = max(0, bisect_right(self.events, start, key=lambda row: row[0]) - 1)
        for i in range(first, len(self.events)):
            at, event = self.events[i]
            if at >= stop:
                break
            if event is None:
                continue
            cue, offset = event
            origin = at * SAMPLES - offset
            begin = max(start * SAMPLES, at * SAMPLES, origin)
            end = min(stop, self.events[i + 1][0]) if i + 1 < len(self.events) else stop
            end *= SAMPLES
            if begin >= end:
                continue
            try:
                source_pcm = self.song(cue, source, begin - origin, end - begin)
            except (OSError, EOFError, ValueError, TypeError, KeyError, wave.Error):
                self.missing = True
                continue
            if source_pcm is not None:
                left = begin - start * SAMPLES
                audio[left:left + len(source_pcm)] += source_pcm * .7
        return np.clip(audio, -32768, 32767).astype('<i2').tobytes()

    def window(self, start, stop):
        sound, missing = mix_effects(self.track, start, stop, ambience=self.ambience, bank=self.bank, cuts=self.cuts)
        self.missing |= missing
        return [memoryview(self._mix(sound, start, stop, key)) for key in self.tracks]
