"""Mix recorded gameplay effects offline. Never open a song or a mixer device."""

from dataclasses import dataclass
from heapq import merge
from io import BytesIO
import json
import math
from pathlib import Path
import wave

import numpy as np

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_pose import BRANCH
from pop2.ghost_sound import BAT, HOLD, MIXED, RELEASE, START, STOP
from pop2.paths import ASSET_DIR


RATE = 44100
SAMPLES = RATE // TICKS_PER_SECOND
MAX_SECONDS = 30
MAX_TICKS = MAX_SECONDS * TICKS_PER_SECOND


def preview_sound(track, start, stop, soundtrack, ambience):
    """Use the export mix, including the tail of an effect before Start.

    SDL converts the WAV to the actual device rate. Playback belongs to the
    replay's private effects channel, so this cannot steal a live game voice.
    """
    engine = soundtrack.engine
    playback = engine.playback
    if not getattr(playback, 'mixer', None):
        return None
    pcm, _ = mix_effects(track, start, stop, engine.directory, ambience=ambience)
    buffer = BytesIO()
    with wave.open(buffer, 'wb') as sound:
        sound.setparams((2, 2, RATE, 0, 'NONE', ''))
        sound.writeframes(pcm)
    buffer.seek(0)
    sample = playback.mixer.Sound(file=buffer)
    channel = playback.channels['effect']
    channel.set_volume(engine.bus_volume('effect'))
    channel.play(sample)
    return channel


@dataclass
class Sample:
    frames: np.ndarray
    loop: tuple | None = None


def read_effect(directory, meta, cue):
    from pop2.audio import (EFFECT_LOOPS, GATE_LOOP_CUES, GATE_SLAM_CUES, GATE_SLAM_DELAY,
                            SURF_CUE)
    from pop2.audio_loop import gate_loop_bounds

    # Cue numbers in a replay are untrusted. Resolve only imported digitised
    # effects. In particular a START event cannot redirect us to a MIDI WAV.
    # Match AudioEngine.mac_effects by kind. Cues 23 and 281 are both
    # digitised effects with mode 0, also used by many of the songs.
    if meta.get('kind') != 'pcm':
        return None
    name = meta.get('file')
    if not name or Path(name).name != name or not name.lower().endswith('.wav'):
        return None
    path = directory / name
    with wave.open(str(path), 'rb') as sound:
        rate, channels, count = sound.getframerate(), sound.getnchannels(), sound.getnframes()
        if (sound.getsampwidth() != 2 or channels not in (1, 2) or not 8000 <= rate <= 96000
                or not 1 <= count <= 12 * rate):
            return None
        raw = np.frombuffer(sound.readframes(count), dtype='<i2').reshape(count, channels)
    target = np.arange(round(count * RATE / rate)) * (rate / RATE)
    frames = np.column_stack([np.interp(target, np.arange(count), column) for column in raw.T]).astype('f')
    loop = None
    if cue == SURF_CUE:
        loop = 0, len(frames)
    elif cue in GATE_LOOP_CUES:
        loop = gate_loop_bounds(path, meta, RATE)
    elif cue in EFFECT_LOOPS:
        loop = EFFECT_LOOPS[cue][0](path, meta, RATE)
    elif cue in GATE_SLAM_CUES:
        frames = np.pad(frames, ((round(RATE * GATE_SLAM_DELAY), 0), (0, 0)))
    return Sample(frames, loop)


class Effects:
    def __init__(self, directory):
        self.directory = Path(directory)
        self.samples = {}
        self.missing = False
        try:
            manifest = json.loads((self.directory / 'manifest.json').read_bytes())
            self.cues = manifest['cues']
            self.scene_cues = manifest.get('scene_cues', {})
        except (OSError, ValueError, KeyError, TypeError):
            self.cues = {}
            self.scene_cues = {}

    def get(self, cue):
        if cue not in self.samples:
            if cue == 'bat':
                from pop2.bat_sound import bat_pcm

                data = np.frombuffer(bat_pcm(RATE, 2), dtype='<i2').reshape(-1, 2)
                sample = Sample(data.astype('f'))
            else:
                try:
                    sample = read_effect(self.directory, self.cues.get(str(cue), {}), cue)
                except (OSError, ValueError, TypeError, KeyError, EOFError, wave.Error, AttributeError):
                    sample = None
                if sample is None:
                    self.missing = True
            self.samples[cue] = sample
        return self.samples[cue]


def mix_effects(track, start, stop, directory=ASSET_DIR / 'audio', *, ambience=None, bank=None, cuts=()):
    """Return stereo s16le and whether any requested samples were unavailable.

    Walk from each attempt's start to carry sustained voices and the tail of
    a sound across a trim. Clip the mix at the exact same ticks as the video.
    """
    from pop2.audio import AMBIENT_PAN, EFFECT_LOOPS, SURF_CUE, SURF_RELEASE

    if not 0 <= start < stop <= track.ticks or stop - start > MAX_TICKS:
        raise ValueError('Invalid clip interval')
    if bank is None:
        bank = Effects(directory)
    total = (stop - start) * SAMPLES
    audio = np.zeros((total, 2), dtype='f')
    voices = {}

    def finish(bus, at, release=0):
        if bus not in voices:
            return
        cue, first, pan = voices.pop(bus)
        begin = (first - start) * SAMPLES
        end = min(total, (at - start) * SAMPLES + round(RATE * release))
        offset = max(0, begin)
        if end <= offset:
            return
        sample = bank.get(cue)
        if not sample:
            return
        if sample.loop:
            left, right = sample.loop
            indices = np.arange(offset - begin, end - begin)
            after = indices >= right
            indices[after] = left + (indices[after] - left) % (right - left)
            source = sample.frames[indices]
        else:
            end = min(end, begin + len(sample.frames))
            if end <= offset:
                return
            source = sample.frames[offset - begin:end - begin]
        if pan:
            angle = (pan / 1000 * AMBIENT_PAN + 1) * math.pi / 4
            source = source * np.minimum(1, np.array((math.cos(angle), math.sin(angle))) * math.sqrt(2))
        if release:
            scale = np.clip(1 - (np.arange(offset, end) - (at - start) * SAMPLES) / (release * RATE), 0, 1)
            source = source * scale[:, None]
        audio[offset:end] += source

    def reset(at):
        for bus in list(voices):
            finish(bus, at)

    for part in track.levels.values():
        if part.start >= stop or part.start + part.ticks <= start:
            continue
        reset(part.start)
        branches = iter(v.tick for v in part.visits if v.tick and part.pose_at(v.tick).flags & BRANCH)
        if cuts:
            branches = merge(branches, (at - part.start for at in cuts if part.start < at < part.start + part.ticks))
        branch = next(branches, None)
        for index, events in part.stage.sounds:
            local = part.ends[index - 1] if index else 0
            tick = part.start + local
            if tick >= stop:
                break
            while branch is not None and branch <= local:
                reset(part.start + branch)
                branch = next(branches, None)
            for kind, cue, arg in events:
                if kind in (START, HOLD):
                    bus = ('mixed', cue) if arg == MIXED else arg
                    if kind == HOLD and bus in voices and voices[bus][0] == cue:
                        continue
                    finish(bus, tick)
                    voices[bus] = cue, tick, 0
                elif kind == BAT and ambience is not False:
                    finish('bat', tick)
                    voices['bat'] = 'bat', tick, arg
                elif kind == STOP:
                    release = SURF_RELEASE if cue == SURF_CUE else EFFECT_LOOPS.get(cue, (None, 0))[1]
                    for bus in list(voices):
                        if voices[bus][0] == cue:
                            finish(bus, tick, release)
                elif kind == RELEASE:
                    finish(arg, tick, .04)
        if branch is not None and part.start + branch < stop:
            reset(part.start + branch)
    reset(stop)
    # Keep quiet effects quiet and attenuate the whole mix only on overload.
    peak = float(np.max(np.abs(audio)))
    if peak > 32000:
        audio *= 32000 / peak
    return audio.astype('<i2').tobytes(), bank.missing
