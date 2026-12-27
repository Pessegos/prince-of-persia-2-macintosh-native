"""Read the music and game effects at a replay position without playing intervening events."""

from bisect import bisect_left, bisect_right
from collections import defaultdict
from dataclasses import dataclass
import math
from operator import attrgetter

import numpy as np

from pop2.audio import AMBIENT_PAN, EFFECT_LOOPS, GATE_LOOP_CUES, SURF_CUE, SURF_RELEASE, TRAP_MOTION, TRAP_OPEN
from pop2.audio_loop import PcmSustain
from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_sound import AMBIENT, BAT, BUSES, HOLD, MIXED, MUSIC, RELEASE, SILENCE, START, STOP
from pop2.seek_audio import ScrubBlocks


@dataclass(slots=True)
class Voice:
    """A span in device frames. The music may already be partway through a song."""
    first: int
    end: int
    cue: int | str
    offset: int = 0
    pan: int = 0
    release: int = 0
    loop: PcmSustain | None = None

    def stop(self, at, fade=0):
        if self.end > at and not self.release:
            self.release = fade
            self.end = at + fade


class RouteSound(ScrubBlocks):
    """Index the current attempt on demand. Only the short window being heard owns PCM."""

    def __init__(self, track, total):
        self.engine = track.engine
        self.bank = self.engine.playback
        super().__init__(self.bank.mixer)
        self.ticks, self.events = track.ticks, track.events
        self.cuts = [*track.starts, total]
        self.frames = [self.frame(t) for t in self.cuts]
        self.sections = {}
        self.ambience = None

    def frame(self, tick):
        return round(tick * self.rate / TICKS_PER_SECOND)

    def index(self, section):
        """Group mutually exclusive voices. Mixed effects can overlap each other."""
        songs, effects = [], defaultdict(list)
        limit = self.frames[section + 1]
        left = bisect_left(self.ticks, self.cuts[section])
        right = bisect_left(self.ticks, self.cuts[section + 1])
        speaker = self.engine.speaker
        for i in range(left, right):
            at = self.frame(self.ticks[i])
            for kind, cue, arg in self.events[i]:
                if kind in (MUSIC, AMBIENT, SILENCE):
                    if songs:
                        songs[-1].stop(at)
                    if kind == SILENCE or (kind == AMBIENT and not self.engine.music_enabled):
                        continue
                    if (cue not in self.engine.mac_music or not self.engine.available(cue)
                            or cue in self.bank.absent or cue in self.bank.silent):
                        continue
                    offset = self.frame(arg)
                    end = limit
                    if speaker:
                        # The song takes the speaker. Never let a rejected
                        # effect reappear after the last note.
                        end = at - offset + self.duration(cue)
                        for lane in effects.values():
                            if lane:
                                lane[-1].stop(at)
                    songs.append(Voice(at, end, cue, offset))
                elif kind in (START, HOLD, BAT):
                    if speaker and songs and songs[-1].end > at:
                        continue
                    if kind == BAT:
                        if not speaker or not effects.get(0) or effects[0][-1].end <= at:
                            effects['bat'].append(Voice(at, limit, 'bat', pan=arg))
                    elif cue in self.engine.mac_effects and self.engine.available(cue):
                        self.effect(effects, kind, cue, arg, at, limit)
                elif kind == STOP:
                    fade = SURF_RELEASE if cue == SURF_CUE else EFFECT_LOOPS.get(cue, (None, 0))[1]
                    for bus in (0, 1, 2, ('mixed', cue)):
                        lane = effects.get(bus)
                        if lane and lane[-1].cue == cue:
                            lane[-1].stop(at, round(fade * self.rate))
                elif kind == RELEASE:
                    bus = arg if not speaker and BUSES[arg] in self.engine.effect_buses else 0
                    lane = effects.get(bus)
                    if lane and lane[-1].cue in GATE_LOOP_CUES:
                        lane[-1].stop(at, 0 if speaker else round(.04 * self.rate))
        return ([songs] if songs else [], list(effects.values()))

    def duration(self, cue):
        return round(self.engine.cues[cue]['duration'] * self.rate)

    def effect(self, effects, kind, cue, arg, at, end):
        if cue in self.bank.absent:
            return
        offset = 0
        loop = timeout = None
        if self.engine.speaker:
            bus = 0
            # A silent step stops a game cue, but leaves the bat alone.
            if cue not in self.bank.silent and effects.get('bat'):
                effects['bat'][-1].stop(at)
            if cue in self.bank.speaker_loops:
                timeout = self.bank.gate_lifetimes.get(cue, 1000)
            else:
                end = at + self.duration(cue)
        elif arg == MIXED and self.engine.mix_effects:
            # A trapdoor opens with a clack followed by the moving panel
            # on the same carrier. A second clack can overlap that motion.
            loop = self.bank.effect_loops.get(TRAP_MOTION if cue == TRAP_OPEN else cue)
            if loop is not None and cue == TRAP_OPEN and not loop.prefix_frames:
                loop = None
            if loop is not None:
                timeout = loop.timeout_ms
                if cue == TRAP_OPEN:
                    motion = effects.get(('mixed', TRAP_MOTION))
                    if motion and motion[-1].end > at and not motion[-1].release:
                        motion[-1].end = at + round(timeout * self.rate / 1000)
                        loop = None
                    else:
                        cue = TRAP_MOTION
                else:
                    offset = loop.prefix_frames
            bus = ('mixed', cue)
        else:
            bus = arg if BUSES[arg] in self.engine.effect_buses else 0
            loop = self.bank.gate_sustains.get(cue)
            timeout = self.bank.gate_lifetimes.get(cue)
        if cue in self.bank.silent:
            if effects.get(bus):
                effects[bus][-1].stop(at)
            return
        lane = effects[bus]
        if timeout is not None:
            end = min(end, at + round(timeout * self.rate / 1000))
        # A hold renews the deadline without restarting the attack. A
        # missing stop must not leave the loop sounding for the whole run.
        if kind == HOLD and lane and lane[-1].cue == cue and lane[-1].end > at and not lane[-1].release:
            lane[-1].end = end
        else:
            lane.append(Voice(at, end, cue, offset, loop=loop))

    def sample(self, voice):
        """Use the selected bank's unmodified samples and its existing loop boundaries."""
        if voice.loop is not None:
            loop = voice.loop
            return loop.samples, (loop.start_frame, loop.end_frame)
        cue = voice.cue
        speaker = self.engine.speaker
        if cue == 'bat':
            sounds = self.bank.speaker_ambient_sounds if speaker else self.bank.ambient_sounds
        else:
            sounds = self.bank.sounds
        data = np.frombuffer(sounds[cue], np.int16).reshape(-1, self.channels)
        repeat = cue in self.bank.speaker_loops if speaker else cue == SURF_CUE or cue in self.bank.gate_lifetimes
        return data, (0, len(data)) if repeat and len(data) else None

    def read(self, kind, first, count):
        """Find only the spans under this block, including across level and retry cuts."""
        result = np.zeros((count, self.channels), np.float32)
        stop = first + count
        index = max(0, bisect_right(self.frames, first) - 1)
        while index + 1 < len(self.frames) and self.frames[index] < stop:
            if index not in self.sections:
                self.sections[index] = self.index(index)
            songs, effects = self.sections[index]
            runs = songs if not kind else effects
            end = min(stop, self.frames[index + 1])
            for lane in runs:
                self.mix_lane(result, first, end, lane)
            index += 1
        return np.clip(result, -32768, 32767).astype(np.int16)

    def mix_lane(self, result, first, end, lane):
        index = max(0, bisect_right(lane, first, key=attrgetter('first')) - 1)
        while index < len(lane) and lane[index].first < end:
            voice = lane[index]
            index += 1
            if voice.cue == 'bat' and self.ambience is False:
                continue
            origin = voice.first - voice.offset
            left = max(first, voice.first, origin)
            right = min(end, voice.end)
            if index < len(lane):
                right = min(right, lane[index].first)
            if right <= left:
                continue
            samples, loop = self.sample(voice)
            if loop is None:
                right = min(right, origin + len(samples))
                if right <= left:
                    continue
                part = samples[left - origin:right - origin]
            else:
                start, stop = loop
                indices = np.arange(left - origin, right - origin)
                after = indices >= stop
                indices[after] = start + (indices[after] - start) % (stop - start)
                part = samples[indices]
            target = result[left - first:right - first]
            if voice.pan and self.channels == 2:
                angle = (voice.pan / 1000 * AMBIENT_PAN + 1) * math.pi / 4
                part = part * np.minimum(1, np.array((math.cos(angle), math.sin(angle))) * math.sqrt(2))
            if voice.release and right > voice.end - voice.release:
                gain = np.minimum(1, (voice.end - np.arange(left, right)) / voice.release)
                part = part * gain[:, None]
            target += part
