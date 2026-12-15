"""The DOS release's PC speaker sounds, played as PRINCE.EXE plays them.

Without a sound card the DOS game plays IBMSND.DAT on the PC's own speaker,
songs and sound effects alike, one at a time, and in the cutscenes
NISIBM.DAT. Each resource has the number of the song (MIDISND.DAT,
NISMIDI.DAT) or the digitized effect (DIGISND.DAT, NISDIGI.DAT) it stands
for. After the DAT's kind byte (0, or 0x80 for a sound that loops)
it holds a word, its timer rate in interrupts per second, then entries of
a word and a byte:

- a frequency from 19 Hz up: the speaker on at that pitch for the byte's
  number of interrupts (0 is 256);
- 0: the speaker off for that long;
- 1: the vibrato for the notes after it (the byte; 0 is none), at once;
- 2: a cue point (the byte, a character such as 'a'), at once;
- 3 to 18 (always 0x12, with no byte): the end; a looping sound starts over.

Recovered from PRINCE.EXE 1.0 (load-module offsets; 1.1 has the same code
0x108 bytes earlier): the play routine 0x14aa4 programs the timer through
0x19110 (PIT channel 0 at 0x1234DC // rate) and channel 2 for a square
wave, then the interrupt routine 0x14b15 counts each entry down
(0x14b20), reads the next (0x14b7d), sets channel 2 to 0x1234DC // frequency
and switches the speaker through port 0x61 (0x14b97). Between entries it
sweeps that divisor up and down (0x14b51), a 128th of it each vibrato
interrupts (0x14bb0): a triangle wave of 4 x vibrato interrupts, a 64th
from top to bottom.

In the game a song has the speaker: the arbitration of the effects
(1.0 0xe504, 1.1 0xe462, as the Macintosh's AddSound) first lets none
through while the song (1.0 [0x864]) plays, when the game has no other
sound device (flags 3 of 1.0 [0x2077] clear). The cutscenes play their
sounds without it, so there the last sound asked for takes the speaker.

Here the same steps run again, the 8254 timer's square wave (mode 3) is
followed edge by edge, and the speaker's on and off levels are sampled
band-limited (each step through a 20 kHz low-pass, so that no harmonic
folds back as a tone), with the speaker cone's slow return to rest (a first
order high-pass) after it. Nothing is synthesized during play: the import
keeps WAV files (tools.extract_dos_audio).
"""

from dataclasses import dataclass, field
import math

import numpy as np

PIT_HZ = 1193182          # the 8254's input clock (14.31818 MHz / 12)
DIVIDEND = 0x1234DC       # what the game divides by a rate or a frequency
LOWEST_NOTE = 19          # below it a word is a command (0x14b92)
VIBRATO, CUE, END = 1, 2, 0x12
LOOPS = 0x80
SAMPLE_RATE = 48000
# The cone's return to rest: a first-order high-pass at about 60 Hz, which
# also makes the click of each start and stop.
REST_HZ = 60.0
# The level of the square wave: how far a full swing of the speaker goes
# from the middle, in parts of full scale. On the PC songs and effects are
# as loud; here each is about as loud as the port's own (the songs as the
# Sound Blaster's, the effects as the Macintosh's), so that the Music and
# Game sounds volumes keep their balance.
SONG_LEVEL = 0.025
EFFECT_LEVEL = 0.057
TAIL_SECONDS = 0.05       # after the end, the cone settling
# The square wave is sampled band-limited: each of its steps as a step
# through a low-pass at CUTOFF_HZ (a Kaiser-windowed sinc, STEP_TAPS samples
# each side), so that its harmonics past the samples' reach do not fold back
# as tones the speaker never made (its fastest notes are ultrasonic).
CUTOFF_HZ = 20000.0
STEP_TAPS = 16
STEP_BETA = 8.0
STEP_RESOLUTION = 1024     # points of the step's table a sample
# A looping sound's file is one pass that repeats: the one, of SEAM_PASSES,
# whose next pass starts most nearly as it does, over SEAM_EDGES edges.
SEAM_PASSES = 64
SEAM_EDGES = 8


@dataclass
class SpeakerSound:
    """One IBMSND.DAT resource, read."""
    loops: bool
    rate: int
    entries: list          # [(word, byte)] up to the end
    ended: bool            # the end entry was found

    @property
    def sounding(self):
        """It plays at least one note (many are only their end)."""
        return any(word >= LOWEST_NOTE for word, _byte in self.entries)


def read(resource):
    """A resource of IBMSND.DAT (its kind byte first) read; ValueError when
    it is not a PC speaker sound."""
    if len(resource) < 3 or resource[0] & 0x7f != 0:
        raise ValueError('not a PC speaker sound')
    rate = int.from_bytes(resource[1:3], 'little')
    entries, position = [], 3
    while position + 2 <= len(resource):
        word = int.from_bytes(resource[position:position + 2], 'little')
        if 2 < word < LOWEST_NOTE:
            return SpeakerSound(bool(resource[0] & LOOPS), rate, entries, True)
        if position + 3 > len(resource):
            break
        entries.append((word, resource[position + 2]))
        position += 3
    return SpeakerSound(bool(resource[0] & LOOPS), rate, entries, False)


def tick_divisor(rate):
    """The timer's divisor for `rate` interrupts per second (0x19110); a
    rate the clock's own 18.2 Hz covers leaves it at 65536."""
    return DIVIDEND // rate if rate > 18 else 0x10000


@dataclass
class Timeline:
    """What the interrupt routine does with a sound, interrupt by interrupt."""
    ticks: int                                  # interrupts to the end
    tick_clocks: int                            # PIT clocks between interrupts
    events: list = field(default_factory=list)  # [(tick, 'on'/'off'/'count', value)]
    cues: list = field(default_factory=list)    # [(tick, byte)]

    @property
    def duration(self):
        return self.ticks * self.tick_clocks / PIT_HZ


def timeline(sound, passes=1):
    """The interrupt routine run over `passes` passes of `sound`: its
    speaker switches and channel 2 counts. A looping sound starts again in
    the interrupt that reads its end (1.0 0x14be2, 1.1 0x14ad8), the speaker,
    the count and the vibrato left as they were."""
    clocks = tick_divisor(sound.rate)
    result = Timeline(0, clocks)
    countdown, vibrato, counter, step, fraction, divisor = 1, 0, 0, 0, 0, 0
    entries = (entry for _pass in range(passes) for entry in sound.entries)
    tick = 0
    while True:
        countdown = (countdown - 1) & 0xff
        if countdown == 0:
            for word, byte in entries:
                countdown = byte
                if word == VIBRATO:
                    vibrato = byte
                    continue
                if word == CUE:
                    result.cues.append((tick, byte))
                    continue
                if word == 0:
                    result.events.append((tick, 'off', 0))
                    break
                result.events.append((tick, 'on', 0))
                divisor = DIVIDEND // word
                if vibrato:
                    # 0x14bb6: the step, in 256ths, that takes the divisor a
                    # 128th away in `vibrato` interrupts.
                    counter = vibrato
                    whole, rest = divmod(divisor >> 7, vibrato)
                    if whole > 0xff:
                        raise ValueError('the vibrato is too small for the note (a divide overflow)')
                    step = (whole << 8) | (rest * 256 // vibrato)
                    fraction = 0
                result.events.append((tick, 'count', divisor))
                break
            else:
                result.ticks = tick
                result.events.append((tick, 'off', 0))
                return result
        elif vibrato:
            counter = (counter - 1) & 0xffff
            if counter == 0:
                counter = (vibrato * 2) & 0xffff
                step = -step & 0xffff
            total = fraction + (step & 0xff)
            fraction = total & 0xff
            whole = ((step >> 8) + (total >> 8)) & 0xff
            if whole:
                divisor = (divisor + (whole - 256 if whole & 0x80 else whole)) & 0xffff
                result.events.append((tick, 'count', divisor))
        tick += 1


def _half_cycles(count):
    """Mode 3's high and low halves for a count (0 is 65536)."""
    count = count or 0x10000
    return (count + 1) // 2, count // 2


def edges(line):
    """[(PIT clock, speaker level 0 or 1)] of a timeline: where the speaker's
    input changes. Channel 2 in mode 3: the gate's rise starts its count
    again with its output high; a new count takes over at the end of a
    half-cycle; the speaker follows it while port 0x61 lets it."""
    changes = []
    on, count, loaded, high = False, None, None, True
    next_edge = None
    events = sorted(line.events, key=lambda event: event[0])   # stable: each tick's own order
    end = line.ticks * line.tick_clocks
    index = 0

    def level():
        return 1 if on and high else 0

    def emit(clock):
        value = level()
        if not changes or changes[-1][1] != value:
            changes.append((clock, value))

    while True:
        when = events[index][0] * line.tick_clocks if index < len(events) else end
        while next_edge is not None and next_edge <= when:
            high = not high
            if loaded is not None:
                count, loaded = loaded, None
            emit(next_edge)
            next_edge += _half_cycles(count)[0 if high else 1]
        if index >= len(events):
            break
        _tick, kind, value = events[index]
        index += 1
        if kind == 'on' and not on:
            on, high = True, True
            # The rise starts the count already written, if any.
            next_edge = when + _half_cycles(count)[0] if count is not None else None
        elif kind == 'off' and on:
            on, high, next_edge = False, True, None
        elif kind == 'count':
            if count is None or next_edge is None:
                count = value
                if on and next_edge is None:
                    next_edge = when + _half_cycles(count)[0]
            else:
                loaded = value
        emit(when)
    emit(end)
    return changes


@dataclass
class SpeakerRender:
    pcm: np.ndarray        # int16 frames, one channel
    duration: float        # seconds to the end, where the game counts it ended
    cues: dict             # {cue point text: seconds}
    loops: bool
    sounding: bool


def render(resource, rate=SAMPLE_RATE, *, level=SONG_LEVEL, repeated=False):
    """One pass of an IBMSND.DAT resource as the speaker played it, at
    `rate` samples per second, a little past its end. `repeated`, for a
    looping sound that plays again and again (the gates' movement): one
    pass with no tail, as it sounds once the sound repeats."""
    return render_sound(read(resource), rate, level=level, repeated=repeated)


def render_sound(sound, rate, *, level, repeated=False):
    """Render a decoded SpeakerSound, including notes written for the port."""
    line = timeline(sound)
    # The cone: a first-order high-pass (y[n] = a (y[n-1] + x[n] - x[n-1])),
    # run as a filter over blocks of the signal's runs, exactly.
    a = 1.0 / (1.0 + 2 * math.pi * REST_HZ / rate)
    if repeated and sound.loops and line.ticks:
        # Three passes, each started on a sample (a pass `frames` long,
        # within half a sample of the game's), and the middle one kept: its
        # speaker, cone and steps' ringing carry on from the pass before
        # into the one after, so that played again and again it goes on as
        # the game's did.
        frames = max(1, round(line.duration * rate))
        start = frames * PIT_HZ / rate
        changes = [(index * start + clock, value) for index, clock, value in _loop_passes(sound, line)]
        out = _high_pass(_band_limited(changes, 2 * frames + STEP_TAPS, rate), a)[frames:2 * frames]
    else:
        frames = max(1, math.ceil((line.duration + TAIL_SECONDS) * rate))
        out = _high_pass(_band_limited(edges(line), frames, rate), a)
    samples = np.clip(np.round(out * (2 * level * 32767)), -32768, 32767).astype(np.int16)
    tick_seconds = line.tick_clocks / PIT_HZ
    cues = {}
    for tick, byte in line.cues:
        cues.setdefault(chr(byte), tick * tick_seconds)
    # One speaker: one channel.
    return SpeakerRender(samples[:, None], line.duration, cues, sound.loops, sound.sounding)


def _loop_passes(sound, line):
    """[(pass 0 to 2, PIT clock in it, speaker level)]: the edges of three
    passes of a looping sound in a row, the middle one the pass that best
    repeats itself. The square wave runs on across the restart, so a note
    held over it starts each pass at another point of its cycle (the gates'
    10007 never twice the same in hundreds); the pass kept, of the first
    SEAM_PASSES, is the one whose next pass starts most nearly as it does.
    A sound that ends with a rest starts its count again each pass: there,
    the first pass that follows another."""
    period = line.ticks * line.tick_clocks
    for passes in (3, SEAM_PASSES):
        by_pass = [[] for _ in range(passes + 1)]
        for clock, value in edges(timeline(sound, passes=passes)):
            by_pass[clock // period].append((clock % period, value))

        def seam(index):
            here, after = by_pass[index][:SEAM_EDGES], by_pass[index + 1][:SEAM_EDGES]
            if [value for _clock, value in here] != [value for _clock, value in after]:
                return math.inf
            return sum(abs(a - b) for (a, _), (b, _) in zip(here, after))

        best = min(range(1, passes - 1), key=seam)
        if seam(best) == 0:
            break
    return [(index, clock, value) for index in range(3) for clock, value in by_pass[best - 1 + index]]


def _band_limited(changes, frames, rate):
    """`frames` samples of the speaker's level (0 or 1 from each change of
    `changes`, [(PIT clock, level)]), band-limited: the level at each sample
    plus, around each step, the difference between a step through the
    low-pass and a sharp one."""
    signal = np.zeros(frames + 2 * STEP_TAPS)
    if not changes:
        return signal[STEP_TAPS:STEP_TAPS + frames]
    clocks = np.array([clock for clock, _value in changes], dtype=np.float64)
    values = np.array([value for _clock, value in changes], dtype=np.float64)
    deltas = np.diff(np.concatenate(([0.0], values)))
    steps = deltas != 0
    times, deltas = clocks[steps] * (rate / PIT_HZ), deltas[steps]
    # The sharp steps, at the samples (shifted by STEP_TAPS for the room
    # before the first).
    starts = np.ceil(times).astype(np.int64) + STEP_TAPS
    np.add.at(signal, np.minimum(starts, len(signal) - 1), deltas)
    signal = np.cumsum(signal)
    # Their corrections, STEP_TAPS samples each side of each step.
    base = np.floor(times).astype(np.int64)
    offsets = np.arange(-STEP_TAPS + 1, STEP_TAPS + 1)
    where = base[:, None] + offsets[None, :] + STEP_TAPS
    # The smooth step from its table; the sharp one exactly (the table
    # cannot hold its jump).
    distance = offsets[None, :] - (times - base)[:, None]
    corrections = (_smooth_step(distance, rate) - (distance >= 0)) * deltas[:, None]
    inside = (where >= 0) & (where < len(signal))
    signal += np.bincount(where[inside], weights=corrections[inside], minlength=len(signal))
    return signal[STEP_TAPS:STEP_TAPS + frames]


_STEPS = {}


def _smooth_step(distance, rate):
    """Linear interpolation on the uniform step table for distances in
    [-STEP_TAPS, STEP_TAPS]. The spacing is a power of two, so scaling
    before splitting off the fraction preserves the exact sample position.
    """
    _, step = _band_limited_step(rate)
    fraction = distance * STEP_RESOLUTION
    index = np.floor(fraction).astype(np.int32)
    fraction -= index
    index += STEP_TAPS * STEP_RESOLUTION
    # The final grid point is included when an edge falls on a sample.
    delta = np.diff(step, append=step[-1])
    fraction *= delta[index]
    fraction += step[index]
    return fraction


def _band_limited_step(rate):
    """(x, a step through the low-pass, x samples from it)."""
    if rate not in _STEPS:
        grid = np.linspace(-STEP_TAPS, STEP_TAPS, 2 * STEP_TAPS * STEP_RESOLUTION + 1)
        cutoff = CUTOFF_HZ / rate
        window = np.i0(STEP_BETA * np.sqrt(np.clip(1 - (grid / STEP_TAPS) ** 2, 0, 1))) / np.i0(STEP_BETA)
        kernel = 2 * cutoff * np.sinc(2 * cutoff * grid) * window
        step = np.concatenate(([0.0], np.cumsum((kernel[1:] + kernel[:-1]) / 2) * (grid[1] - grid[0])))
        _STEPS[rate] = grid, step / step[-1]
    return _STEPS[rate]


def _high_pass(signal, a):
    """y[n] = a * (y[n-1] + x[n] - x[n-1]), with y[-1] = x[-1] = 0."""
    out = np.empty_like(signal)
    previous_in = previous_out = 0.0
    # Plain Python over the samples would take seconds a song. In a block,
    # y[k] = a^(k+1) (y[-1] + sum over j <= k of d[j] / a^j), d the input's
    # differences; blocks short enough that 1 / a^j stays well in range.
    block = 1024
    falling = a ** np.arange(block)            # a^j
    rising = a ** np.arange(1, block + 1)      # a^(k+1)
    for start in range(0, len(signal), block):
        x = signal[start:start + block]
        n = len(x)
        d = np.diff(np.concatenate(([previous_in], x)))
        y = rising[:n] * (previous_out + np.cumsum(d / falling[:n]))
        out[start:start + n] = y
        previous_in, previous_out = x[-1], y[-1]
    return out


# The Macintosh effects' sounds in the DOS release: {cue: DIGISND.DAT and
# IBMSND.DAT resource}. Found by their samples: the Macintosh DigiSnd.dat's
# sound 9752 + cue (the imported cue-N.wav) is byte for byte the start of
# the DOS one; 33, 51, 192 and 272, compressed or looped there, by their
# loop starts (3204, 0, 3184) and, for 272, by its samples' likeness (0.98),
# 34 by its length (13152 samples in both), and 36 is the other one left.
# Cue 18 is 10056 too (the same sound). Cue 261's 10262 has no speaker
# sound. In IBMSND.DAT 34's and 36's are silent, but NISIBM.DAT plays 36's
# in the intro.
SPEAKER_EFFECTS = {
    7: 10000, 8: 10001, 9: 10011, 10: 10012, 11: 10013, 12: 10014, 13: 10016, 14: 10019, 15: 10022,
    17: 10007, 18: 10008, 20: 10009, 23: 10018, 26: 10002, 27: 10003, 28: 10020, 29: 10031, 30: 10025,
    31: 10021, 33: 10047, 34: 10032, 35: 10048, 36: 10049, 51: 10038, 52: 10042, 53: 10043, 54: 10044,
    55: 10045, 56: 10046, 59: 10072, 60: 10075, 61: 10076, 65: 10080, 66: 10081, 67: 10082, 68: 10097,
    69: 10098, 70: 10099, 110: 10026, 117: 10036, 122: 10067, 123: 10068, 126: 10069, 127: 10070,
    128: 10071, 130: 10086, 131: 10087, 132: 10088, 133: 10089, 134: 10090, 191: 10053, 192: 10054,
    193: 10055, 197: 10094, 198: 10095, 239: 10193, 240: 10194, 241: 10195, 243: 10197, 249: 10057,
    256: 10256, 257: 10257, 258: 10258, 259: 10259, 260: 10261, 261: 10262, 272: 10004, 273: 10005,
    274: 10006, 275: 10015, 276: 10083, 277: 10084, 278: 10085, 281: 10077, 282: 10078, 284: 10079,
    288: 10093, 289: 10062, 294: 10023, 295: 10024, 296: 10017, 300: 10010,
}
# The cutscenes' own digitized sounds (the Macintosh NISDIGI.dat) that the
# PC speaker plays, by their DOS number (NISDIGI.DAT): 10050, the happy
# ending's, is 10545 (63586 samples in both).
CUTSCENE_EFFECTS = {10050: 10545}
# The DOS game's priorities where they are not the Macintosh's. Its table
# (DS:0xd5c; 1.0 load module 0x43b8c, 1.1 0x3bb9c) has three bytes a DOS
# sound, its mode and priority first, which its arbitration (1.0 0xe504,
# 1.1 0xe462) reads as the Macintosh's AddSound does. Of the 82 sounds of
# SPEAKER_EFFECTS 79 have the Macintosh's mode and priority; these three
# have its mode only. Cue 20 is the stone gate's slam.
DOS_PRIORITIES = {20: 105, 33: 1, 34: 2}
# Where the Macintosh numbers its in-game digitized sounds (DigiSnd.dat):
# cue N is sound 9752 + N, as the intro's 9788 (cue 36).
MAC_EFFECT_BASE = 9752
