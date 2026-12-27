"""Short, pitch-preserving sounds under the standalone viewer's playhead."""

from collections import deque
import logging
import math
import time
from tkinter import TclError

import numpy as np

from pop2.ghost_tempo import blocks, matching_shift


LOG = logging.getLogger(__name__)
MAX_SPEED = 4
MAX_HOLD = 0.145
BUSES = ('music', 'effect')
HOPS = 2


class DragMotion:
    """Measure chapter seconds per real second over the most recent movement."""

    def __init__(self, position, now):
        self.samples = deque([(now, position)], maxlen=32)
        self.reverse = False
        self.speed = 1
        self.until = now

    def move(self, position, now):
        last, previous = self.samples[-1]
        if position == previous:
            return False
        reverse = position < previous
        # A press can land anywhere inside a pixel. The first small step
        # alone gives a poor speed estimate, especially at low zoom.
        travel = abs(position - previous)
        first_step = (len(self.samples) == 1 or now > self.until) and travel < MAX_HOLD
        # Forget the old direction immediately. A hold before the next
        # movement shouldn't count towards the speed of the new gesture.
        if reverse != self.reverse or now - last > 0.28:
            self.samples.clear()
            self.samples.append((max(last, now - 0.2), previous))
        # A single physical pixel in the opening spans 118 ms at 2x zoom.
        # Bridge sparse mouse reports at low speeds, but release quickly
        # when the pointer was moving every frame.
        interval = max(now - last, travel) if first_step else now - last
        self.until = now + min(MAX_HOLD, max(0.032, 1.25 * interval + 0.008))
        self.reverse = reverse
        self.samples.append((now, position))
        while len(self.samples) > 2 and self.samples[1][0] <= now - 0.11:
            self.samples.popleft()
        start, origin = self.samples[0]
        velocity = (position - origin) / max(0.001, now - start)
        # Backwards travel visits earlier fragments, each read forwards.
        self.speed = 1 if first_step or velocity < 1.08 else min(MAX_SPEED, velocity)
        return True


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


class ScrubSound:
    """Carry one overlap per bus between short blocks on the SDL sample clock."""

    def __init__(self, audio, timeline):
        self.audio = audio
        self.timeline = timeline
        self.rate, bits, self.channels = audio.mixer.get_init()
        if bits != -16:
            raise ValueError('Cutscene scrubbing needs signed 16-bit samples')
        # Use the same ~20 ms splice as replay tempo. At 48 kHz one block
        # covers four mixer buffers, with one more hop kept for the next join.
        self.hop = 1 << round(math.log2(self.rate / 50))
        self.seconds = HOPS * self.hop / self.rate
        self.fade = (0.5 - 0.5 * np.cos(np.linspace(0, np.pi, self.hop, dtype=np.float32)))[:, None]
        self.tails = np.zeros((2, self.hop, self.channels), np.float32)
        self.next_position = None
        self.reverse = False
        self.remaining = 0

    def block(self, position, speed, reverse):
        lead = math.inf
        if self.next_position is not None and self.reverse == reverse:
            lead = self.next_position - position
        # Give a syllable three short blocks (~128 ms) before hopping again
        # on a reverse or very fast sweep. Large jumps always take priority.
        skipping = reverse or speed == MAX_SPEED
        if skipping and self.remaining and abs(lead) < 1.5:
            position = self.next_position
            self.remaining -= 1
        else:
            self.remaining = 2 if skipping else 0
            if reverse:
                position = max(0, position - 1.5 * self.seconds)
            elif -0.12 * speed < lead < 0.2 * speed:
                # Ignore a queued block and pointer rounding. If the mixer
                # slowly gets ahead, take up the drift inside the overlap
                # search window instead of repeating a whole syllable.
                slip = min(self.hop / (4 * self.rate), max(0, lead - 0.1 * speed))
                position = self.next_position - slip
        self.next_position = position + self.seconds * speed
        self.reverse = reverse
        return [self.stretch(kind, position, speed) for kind in range(2)]

    def stretch(self, kind, position, speed):
        # Above 2x, use two shorter strides so short attacks survive. The
        # second pass also joins the previous block when the speed changes.
        factor = 2 if speed > 2 else 1
        hop = self.hop
        radius = hop * 3 // 8
        step = hop * speed / factor
        first = round(position * self.rate) - radius * factor
        count = round((HOPS - 1) * step) + 2 * (hop + radius)
        source = samples_at(self.audio, self.timeline.cues[kind], kind, self.rate, self.channels,
                            first, count * factor)
        tail = self.tails[kind]
        if not source.any() and not tail.any():
            return np.zeros((HOPS * hop, self.channels), np.int16)
        if factor == 2:
            source = next(blocks(source, self.rate, 2))
        source = source.astype(np.float32)
        output = np.empty((HOPS, hop, self.channels), np.int16)
        for i in range(HOPS):
            begin = round(i * step)
            choices = source[begin:begin + hop + 2 * radius]
            at = begin + radius + matching_shift(tail, choices, radius)
            output[i] = np.rint(tail + (source[at:at + hop] - tail) * self.fade)
            tail[:] = source[at + hop:at + 2 * hop]
        return output.reshape(-1, self.channels)

    def finish(self):
        release = np.rint(self.tails * (1 - self.fade)).astype(np.int16)
        self.reset()
        return release

    def reset(self):
        self.tails.fill(0)
        self.next_position = None
        self.remaining = 0


class ChapterScrub:
    """Feed only the viewer's two private channels while the pointer moves."""

    def __init__(self, root, audio, timeline, position, now):
        self.root = root
        self.mixer = audio.mixer
        self.channels = [audio.channels[bus] for bus in BUSES]
        self.motion = DragMotion(position, now)
        self.sound = ScrubSound(audio, timeline)
        self.pending = None
        self.dirty = False
        self.closed = False

    def move(self, position, now):
        if not self.closed and self.motion.move(position, now):
            self.dirty = True
            if self.pending is None:
                self.pump()

    def pump(self):
        self.pending = None
        if self.closed:
            return
        try:
            if self.feed(time.perf_counter()):
                self.pending = self.root.after(10, self.pump)
        except (OSError, RuntimeError, LookupError, TypeError, ValueError, MemoryError, TclError):
            LOG.exception('Could not preview cutscene sound')
            self.stop()

    def feed(self, now):
        # SDL consumes samples on its own clock. Waiting for a wall-time
        # deadline as well can run the queue dry even on a responsive UI.
        busy = any(channel.get_busy() for channel in self.channels)
        if busy and any(channel.get_queue() is not None for channel in self.channels):
            return True
        moved, position = self.motion.samples[-1]
        if not busy:
            # A stalled window may have missed both buffers. Rejoin the
            # picture with a fresh attack instead of playing a stale tail.
            self.sound.reset()
            if not self.dirty or now - moved > 0.2:
                return False
        # A long repaint can outlast the pointer hold before the newest
        # position gets a turn in the queue. Play it once if still recent.
        ending = busy and now >= self.motion.until and not self.dirty
        if ending:
            data = self.sound.finish()
        else:
            # Fill gaps between physical pixels by continuing forward.
            # A reverse gesture must always anchor to the last real point.
            if not self.dirty and not self.motion.reverse and self.sound.next_position is not None:
                position = self.sound.next_position
            data = self.sound.block(position, self.motion.speed, self.motion.reverse)
        sounds = [self.mixer.Sound(buffer=pcm) for pcm in data]
        for channel, sound in zip(self.channels, sounds):
            # A drained channel can briefly report a stale queued object.
            # Start explicitly to discard it and avoid polling indefinitely.
            if busy:
                channel.queue(sound)
            else:
                channel.play(sound)
        self.dirty = False
        return not ending

    def stop(self):
        self.closed = True
        if self.pending is not None:
            try:
                self.root.after_cancel(self.pending)
            except TclError:
                pass
            self.pending = None
        if self.mixer.get_init():
            for channel in self.channels:
                channel.stop()
