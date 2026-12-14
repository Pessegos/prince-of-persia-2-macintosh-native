"""Changing an arrangement while the same scene keeps playing."""

import math

from pop2.music_transition import HORSE_END_SECONDS


CROSSFADE_MS = 150


def matching_position(old, new, elapsed, *, cue=None):
    """Match progress between successive musical cues, including the lead-in and ending."""
    if cue == 26011:  # The first tree reminder is a different composition on the speaker.
        return None
    if cue == 25006:
        # All versions of ToTempl2 end at the same in-game fade, well before the file ends.
        return elapsed if 0 <= elapsed <= HORSE_END_SECONDS - CROSSFADE_MS / 1000 else None
    before, after = old['markers'], new['markers']
    if before.keys() != after.keys() or not 0 <= elapsed < old['duration']:
        return None
    if not before and not 0.75 <= new['duration'] / old['duration'] <= 4 / 3:
        # Without a common cue, substantially different arrangements are unsafe.
        return None
    points = [(0.0, 0.0)]
    points.extend(sorted((at, after[name]) for name, at in before.items()))
    points.append((old['duration'], new['duration']))
    if any(not math.isfinite(at) for pair in points for at in pair):
        return None
    position = None
    for (a, b), (c, d) in zip(points, points[1:]):
        if c < a or d < b:
            return None
        if a <= elapsed < c and d > b:
            position = b + (elapsed - a) * (d - b) / (c - a)
    if (position is None or min(old['duration'] - elapsed, new['duration'] - position)
            < CROSSFADE_MS / 1000):
        return None
    return position


def crossfade_music(playback, sound, offset, gain):
    """Leave the outgoing SDL channel at its actual playhead while the new one fades in."""
    mixer = playback.mixer
    rate, bits, channels = mixer.get_init()
    frame_bytes = (abs(bits) // 8) * channels
    start = int(offset * rate) * frame_bytes
    remaining = memoryview(sound).cast('B')[start:]
    if len(remaining) < round(rate * CROSSFADE_MS / 1000) * frame_bytes:
        return False
    incoming = mixer.Sound(buffer=remaining)
    outgoing = playback.channels['music']
    if not outgoing.get_busy():
        return False
    if playback.music_tail is None:
        index = mixer.get_num_channels()
        mixer.set_num_channels(index + 1)
        playback.music_tail = mixer.Channel(index)
    channel = playback.music_tail
    channel.stop()
    channel.set_volume(gain)
    channel.play(incoming, fade_ms=CROSSFADE_MS)
    outgoing.fadeout(CROSSFADE_MS)
    playback.music_tail, playback.channels['music'] = outgoing, channel
    return True
