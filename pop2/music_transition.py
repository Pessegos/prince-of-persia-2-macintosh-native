"""PCM timing and envelopes for gameplay music transitions."""

import numpy as np


HORSE_FADE_OUT = 1.25
# ToTempl2 starts at 16.922598s; NIS2 ends at 34.465319s. Cap the
# in-memory cue at 19s, leaving about 1.46s after arrival, rather than 8.74s.
HORSE_END_SECONDS = 19.0
TEMPLE_FADE_IN = 1.0
# Fade only the outgoing music. The Mac skeleton and guard start with
# 504 and 388 ms of silence. Both cards enter much earlier. The head
# starts almost immediately in all three arrangements.
VICTORY_RELEASE = {
    63:  {'mac': .300, 'dos-sb': .180, 'dos-mt32': .200},
    137: {'mac': .060, 'dos-sb': .050, 'dos-mt32': .080},
    189: {'mac': .300, 'dos-sb': .100, 'dos-mt32': .120},
}
VICTORY_REST = .650


# Death songs usually leave at least 330 ms before the first note. Shorten
# only the outgoing ambience where the incoming arrangement starts sooner.
# Durations in seconds, using the recording actually loaded for each cue.
DEATH_RELEASE = {
    48:  {'mac': .030},                                      # SuckedIn
    129: {'dos-sb': .040, 'dos-mt32': .060},                 # SnakKill
    188: {'mac': .180, 'dos-sb': .040, 'dos-mt32': .070},    # BirdKill
    194: {'dos-sb': .040, 'dos-mt32': .070},                 # WallKill
    237: {'dos-sb': .040, 'dos-mt32': .060},                 # FSKill
    263: {'mac': .030, 'dos-sb': .040, 'dos-mt32': .060},    # JaffKill
    285: {'dos-sb': .040, 'dos-mt32': .080},                 # StabKill
}


def victory_phrase_end(raw, rate, channels, *, card):
    """Last sound before the final rest, independent of the volume sliders."""
    pcm = np.frombuffer(raw, dtype='<i2')
    if not pcm.size:
        return None
    if not card:
        # Mac arrangements end in digital silence. Keep even the quietest
        # final sample on either side, including notes after internal rests.
        last = len(pcm) - 1 - int(np.argmax(pcm[::-1] != 0))
        return (last // channels + 1) / rate if pcm[last] else None

    # Card recordings can decay past the sequencer stop. Count the last
    # 10 ms block above -60 dBFS RMS. The entire decay still plays.
    block = max(1, round(.010 * rate)) * channels
    samples = pcm.astype(np.float32)
    if len(samples) % block:
        samples = np.pad(samples, (0, -len(samples) % block))
    frames = samples.reshape(-1, block)
    power = np.einsum('ij,ij->i', frames, frames)
    active = np.flatnonzero(power > block * (32768 * .001) ** 2)
    if not len(active):
        return None
    return min(len(pcm), (int(active[-1]) + 1) * block) / (channels * rate)


def temple_rise(elapsed, source):
    """Meet the end of the ride even after a slow level load or a late seek."""
    # The two card arrangements have one more strong attack around 18 s.
    # Give it room before bringing the temple up to full level. On Mac the
    # final chord is already decaying by then.
    duration = HORSE_FADE_OUT if source in ('dos-sb', 'dos-mt32') else TEMPLE_FADE_IN
    return min(duration, max(.35, HORSE_END_SECONDS - elapsed))


def fade_pcm(raw, rate, channels, *, into=0, out=0):
    samples = np.frombuffer(raw, dtype='<i2').reshape(-1, channels).copy()
    for seconds, entering in ((into, True), (out, False)):
        count = min(len(samples), round(seconds * rate))
        if count < 2:
            continue
        gain = (1 - np.cos(np.linspace(0, np.pi, count))) / 2
        if not entering:
            gain = 1 - gain
        region = samples[:count] if entering else samples[-count:]
        region[:] = np.rint(region * gain[:, None])
    return samples.tobytes()


def horse_music_ending(raw, rate, channels):
    """Shorten ToTempl2 to the temple handoff and soften its ending.

    A -60dBFS peak threshold plus100ms of release padding retains the quiet
    ending of short sources. Cap the full theme at the approved transition;
    source files and all samples before the final fade are preserved.
    """
    samples = np.frombuffer(raw, dtype='<i2').reshape(-1, channels)
    if not len(samples):
        return raw
    peak = np.abs(samples.astype(np.int32)).max(axis=1)
    active = np.flatnonzero(peak > 33)
    if not len(active):
        return raw
    end = min(len(samples), int(active[-1]) + 1 + round(.1 * rate),
              round(HORSE_END_SECONDS * rate))
    return fade_pcm(samples[:end].tobytes(), rate, channels, out=HORSE_FADE_OUT)
