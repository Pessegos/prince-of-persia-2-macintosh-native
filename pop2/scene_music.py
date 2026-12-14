"""Changing the arrangement of a song in progress."""

import math

from pop2.music_transition import HORSE_END_SECONDS, fade_pcm


CROSSFADE_MS = 150


# Seconds into the three level-exit songs, from matching MIDI note attacks,
# the DOS sequencer clock and the speaker note timeline, respectively. The
# speaker omits the introductions of LvCav and LvTemple and has shorter
# endings. Stretching the whole file would skip part of the melody.
#                     Macintosh      SB / MT-32       PC speaker
EXIT_PHRASES = {
    32:  ((0.945, 2.289), (1.008, 2.438), (0.347, 1.708)),  # second note, trill
    124: ((9.925,),       (10.029,),      (9.847,)),        # closing phrase
    187: ((2.460, 9.884), (2.488, 9.988), (0.403, 7.833)),  # second and last melody notes
}


def game_position(cue, old, new, elapsed, *, scene=None):
    """Follow a gameplay cue even when its other version is much shorter or silent."""
    if scene or cue == 25006:
        # A film's song can continue into the next level. Its original Mac
        # markers are in the scene program, absent from the audio manifest.
        if scene and not old.get('music_source'):
            old = scene
        if scene and not new.get('music_source'):
            new = scene
        return matching_position(old, new, elapsed, cue=cue)

    if 'victory_end' in old or 'victory_end' in new:
        # A long final rest is not part of the phrase. Switching during
        # it must not resurrect the last notes in a different arrangement.
        before = old.get('victory_end', old['duration'])
        after = new.get('victory_end', new['duration'])
        cards = ('dos-sb', 'dos-mt32')
        if old.get('music_source') in cards and new.get('music_source') in cards:
            # The two cards share the same sequence but decay differently.
            before = after = min(before, after)
        return _position(before, after, {}, {}, elapsed)

    def markers(entry):
        if cue in EXIT_PHRASES:
            source = entry.get('music_source')
            index = 2 if source == 'dos-speaker' else 1 if source else 0
            times = EXIT_PHRASES[cue][index]
            return dict(enumerate(times)) if times[-1] < entry['duration'] else {}
        if cue == 115:
            if entry.get('music_source'):
                return entry.get('markers', {})
            # FlyinRug crosses into and out of the carpet scene. The Mac
            # file has 92 beats at a constant tempo, with these three cues.
            beat = entry['duration'] / 92
            return {'a': 12 * beat, 'b': 60 * beat, 'c': 64 * beat}
        # DOS-only markers would shift the playhead on a round trip via Mac.
        return {}

    before, after = markers(old), markers(new)
    if before.keys() != after.keys():
        before, after = {}, {}
    return _position(old['duration'], new['duration'], before, after, elapsed)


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
    return _position(old['duration'], new['duration'], before, after, elapsed)


def _position(old_end, new_end, before, after, elapsed):
    points = [(0.0, 0.0)]
    points.extend(sorted((at, after[name]) for name, at in before.items()))
    points.append((old_end, new_end))
    if any(not math.isfinite(at) for pair in points for at in pair):
        return None
    position = None
    for (a, b), (c, d) in zip(points, points[1:]):
        if c < a or d < b:
            return None
        if a <= elapsed < c and d > b:
            position = b + (elapsed - a) * (d - b) / (c - a)
    if (position is None or min(old_end - elapsed, new_end - position)
            < CROSSFADE_MS / 1000):
        return None
    return position


def new_music_channel(playback):
    """Keep the SDL index with the channel through music and ride swaps."""
    mixer = playback.mixer
    index = mixer.get_num_channels()
    mixer.set_num_channels(index + 1)
    channel = mixer.Channel(index)
    indices = getattr(playback, 'music_channel_ids', None)
    if indices is not None:
        indices[channel] = index
    return channel


class HorseEnding:
    """Keep the original ride voice live beside the first temple song.

    The hotkey can crossfade both arrangements during the overlap. Give
    the ride its own pair of channels so switching the temple song cannot
    recycle the still-audible ending. Reuse them on subsequent visits.
    """

    def __init__(self, mixer, music_channel_ids=None):
        self.mixer = mixer
        self.music_channel_ids = music_channel_ids
        self.channels = {'music': new_music_channel(self)}
        self.music_tail = None

    def take(self, playback):
        old = playback.channels['music']
        spare = self.channels['music']
        self.stop()
        spare.set_volume(old.get_volume())
        playback.channels['music'], self.channels['music'] = spare, old

    def busy(self):
        return self.channels['music'].get_busy()

    def stop(self):
        self.channels['music'].stop()
        if self.music_tail is not None:
            self.music_tail.stop()


def crossfade_music(playback, sound, offset, gain, *, silent_duration=None):
    """Leave the outgoing SDL channel at its actual playhead while the new one fades in."""
    mixer = playback.mixer
    loops = 0
    if silent_duration is not None:
        # A silent speaker song is a short shared buffer, timed by the game clock.
        incoming = sound
        loops = max(0, math.ceil((silent_duration - offset) / max(sound.get_length(), 0.01)) - 1)
    else:
        rate, bits, channels = mixer.get_init()
        frame_bytes = (abs(bits) // 8) * channels
        start = int(offset * rate) * frame_bytes
        remaining = memoryview(sound).cast('B')[start:]
        fade_bytes = round(rate * CROSSFADE_MS / 1000) * frame_bytes
        if len(remaining) < fade_bytes:
            return False
        incoming = mixer.Sound(buffer=remaining)
        # SDL's fade-in writes its original gain back on every audio callback,
        # even after a mute. Shape only the private copy's first 150 ms.
        head = memoryview(incoming).cast('B')[:fade_bytes]
        head[:] = fade_pcm(head, rate, channels, into=CROSSFADE_MS / 1000)
    outgoing = playback.channels['music']
    if not outgoing.get_busy():
        return False
    if playback.music_tail is None:
        playback.music_tail = new_music_channel(playback)
    channel = playback.music_tail
    channel.stop()
    channel.set_volume(gain)
    channel.play(incoming, loops=loops)
    if outgoing.get_volume():
        outgoing.fadeout(CROSSFADE_MS)
    else:
        outgoing.stop()
    playback.music_tail, playback.channels['music'] = outgoing, channel
    return True
