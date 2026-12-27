"""Look up active sounds in the standalone viewer's chapter index."""

import numpy as np

from pop2.seek_audio import ScrubBlocks, ScrubPlayer


def samples_at(audio, track, kind, rate, channels, first, count):
    """Read only the requested window, including stops, gaps and changes of cue."""
    data = np.zeros((count, channels), np.int16)
    for cue, began, end in track:
        start = round(began * rate)
        left = max(0, first, start)
        right = min(first + count, round(end * rate))
        if right <= left:
            continue
        sound = audio.sample(audio.sample_key(cue, kind))
        samples = np.frombuffer(sound, np.int16).reshape(-1, channels)
        part = samples[left - start:right - start]
        data[left - first:left - first + len(part)] = part
    return data


class ScrubSound(ScrubBlocks):
    def __init__(self, audio, timeline):
        super().__init__(audio.mixer)
        self.audio = audio
        self.timeline = timeline

    def read(self, kind, first, count):
        return samples_at(self.audio, self.timeline.cues[kind], kind, self.rate, self.channels, first, count)


class ChapterScrub(ScrubPlayer):
    def __init__(self, root, audio, timeline, position, now):
        super().__init__(root, audio, ScrubSound(audio, timeline), position, now)
