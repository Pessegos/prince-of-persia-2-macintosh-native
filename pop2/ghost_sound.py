"""Playback decisions, never PCM, device settings, UI sounds or microphone input."""

from bisect import bisect_right
from collections import deque
import logging
import time

from pop2.campaign_timer import TICKS_PER_SECOND
from pop2.ghost_pose import BRANCH


LOG = logging.getLogger(__name__)

# Cue arguments are numeric IDs in the local game bank. The third word is
# a bus, a music offset in ticks or a pan in thousandths, never a path.
START, HOLD, STOP, RELEASE, BAT, MUSIC, SILENCE, AMBIENT = range(8)
BUSES = ('effect', 'mechanism', 'closing', 'mixed')
MIXED = 3
MAX_CUES = 262_144


def valid_event(kind, cue, arg):
    if kind in (START, HOLD):
        return arg in range(len(BUSES))
    if kind == STOP:
        return arg == 0
    if kind == BAT:
        return cue == 0 and -1000 <= arg <= 1000
    if kind == RELEASE:
        return cue == 0 and arg in (1, 2)
    if kind in (MUSIC, AMBIENT):
        return -TICKS_PER_SECOND <= arg <= 24 * 3600 * TICKS_PER_SECOND
    return kind == SILENCE and cue == arg == 0


class Played:
    """One bounded frame of accepted effects from AudioEngine.flush."""

    def __init__(self):
        self.pending = deque(maxlen=32)
        self.ready = ()
        self.song = None
        self.surf = False

    def finish(self):
        self.ready = tuple(self.pending)
        self.pending.clear()

    def take(self, engine, *, first):
        from pop2.audio import SURF_CUE

        events = list(self.ready)
        self.ready = ()
        # The surf can begin during the untimed get-up on the shore.
        if first and self.surf and not any(cue == SURF_CUE for _, cue, _ in events):
            events.insert(0, (START, SURF_CUE, MIXED))
        # Two starts of the same piece have separate playheads.
        song = engine.playing_song
        if first or self.song is not song:
            self.song = song
            if song and not engine.scene_managed and isinstance(song[0], int):
                start, offset = engine.music_clock
                if first and start is not None:
                    offset += max(0, time.monotonic() - start)
                kind = AMBIENT if engine.current_music_ambient else MUSIC
                events.append((kind, song[0], round(offset * TICKS_PER_SECOND)))
            elif not first:
                events.append((SILENCE, 0, 0))
        return events


class Soundtrack:
    """Indexed events and a private mixer bank for a single visit to Watch route."""

    def __init__(self, track, engine, source=None, *, scenes=()):
        self.engine = engine
        self.source = source
        self.settings = self.preferences() if source is not None else None
        self.last = None
        self.paused = False
        self.rate = 1
        self.stream = None
        self.scrub = None
        self.select(track, scenes=scenes)

    def select(self, track, *, scenes=()):
        """Replace only the cue index. Keep this viewer's private mixer and samples."""
        from pop2.audio import SURF_CUE

        self.stop()
        self.scrub_blocks = None
        self.starts = []
        self.ticks = []
        self.events = []
        self.music = []
        self.surf = []
        for part in track.levels.values():
            self.starts.extend(part.start + v.tick for v in part.visits
                               if v.tick == 0 or part.pose_at(v.tick).flags & BRANCH)
            for i, events in part.stage.sounds:
                tick = part.start + (part.ends[i - 1] if i else 0)
                self.ticks.append(tick)
                self.events.append(events)
                for kind, cue, arg in events:
                    if kind in (MUSIC, SILENCE, AMBIENT):
                        self.music.append((tick, kind, cue, arg))
                    if cue == SURF_CUE and kind in (START, STOP):
                        self.surf.append((tick, kind, cue, arg))
        if scenes:
            # Also retire the old mix after an in-level film. In particular
            # the throne's music must not restart on the first waking pose.
            self.starts = sorted(set(self.starts).union(at for at, _ in scenes))

    def song_before(self, tick):
        """Last game song and its score time immediately before an untimed cut."""
        i = bisect_right(self.music, tick - 1, key=lambda row: row[0])
        if i and tick > 0:
            at, kind, cue, offset = self.music[i - 1]
            start = self.starts[bisect_right(self.starts, tick - 1) - 1]
            if at >= start and kind == MUSIC:
                return cue, (tick - at + offset) / TICKS_PER_SECOND

    def preferences(self):
        source = self.source
        return (source.music_source, source.music_enabled, source.sound_enabled, tuple(source.volume_levels.items()))

    def stop(self):
        self.stop_scrub()
        self.stream = None
        if self.last is not None:
            self.engine.reset()
        self.last = None
        if self.paused:
            self.engine.pause(False)
            self.paused = False

    def close(self):
        self.stop_scrub()
        self.stream = None
        self.engine.close()

    def restore(self, history, start, through, tick):
        pos = bisect_right(history, through, key=lambda row: row[0])
        if pos:
            at, kind, cue, arg = history[pos - 1]
            if at >= start and kind in (MUSIC, AMBIENT, START):
                self.play(kind, cue, arg, at, tick)

    def sync_settings(self):
        if self.source is not None and (settings := self.preferences()) != self.settings:
            if settings[:2] != self.settings[:2]:
                self.stop()
                self.scrub_blocks = None
            self.engine.copy_settings(self.source)
            self.settings = settings

    def drag(self, root, viewer, previous, started):
        """The press already stopped normal playback. Audition just the new location."""
        if not self.ticks:
            return
        from pop2.ghost_scrub import RouteSound
        from pop2.seek_audio import ScrubPlayer

        try:
            now = time.perf_counter()
            self.sync_settings()
            playback = self.engine.playback
            if (not getattr(playback, 'mixer', None) or not playback.mixer.get_init()
                    or not any(self.engine.bus_volume(bus) for bus in ('music', 'effect'))):
                self.stop_scrub()
                return
            if self.scrub is None:
                if self.scrub_blocks is None:
                    self.scrub_blocks = RouteSound(self, viewer.total)
                self.scrub = ScrubPlayer(root, playback, self.scrub_blocks,
                                         previous / TICKS_PER_SECOND, started)
            self.scrub_blocks.ambience = viewer.ambience
            self.scrub.move(viewer.position / TICKS_PER_SECOND, now)
        except (OSError, RuntimeError, LookupError, TypeError, ValueError, MemoryError) as error:
            LOG.warning('Route sound preview unavailable: %s', error)
            self.stop_scrub()

    def stop_scrub(self):
        if self.scrub is not None:
            self.scrub.stop()
            self.scrub = None

    def follow(self, viewer):
        self.stop_scrub()
        self.sync_settings()
        if viewer.dragging or viewer.position == viewer.total or viewer.error:
            self.stop()
            return
        if not viewer.playing:
            if not self.paused:
                self.paused = True
                self.engine.pause(True)
            return
        tick = viewer.tick
        changed = self.rate != viewer.rate
        self.rate = viewer.rate
        # A retry/load starts another sound world, even inside the same room.
        start = self.starts[bisect_right(self.starts, tick) - 1]
        if self.last is None or not 0 <= tick - self.last <= TICKS_PER_SECOND:
            through = tick - 1
            self.stop()
            # Restore continuous sounds, but never dump the intervening
            # sword blows, footsteps and door impacts onto the destination.
            for history in (self.music, self.surf):
                self.restore(history, start, through, tick)
            self.last = through
        elif self.last < start:
            # A normal refresh may land a tick or two past the cut. Don't
            # skip the new room's opening strike while retiring the old mix.
            self.stop()
            self.last = start - 1
        elif changed and (self.stream is not None or self.engine.playback.busy('music')):
            # Rejoin the song at its score position. Apply the new speed
            # to future effects without repeating an attack already heard.
            self.restore(self.music, start, self.last, tick)
        if self.paused:
            self.paused = False
            self.engine.pause(False)
        if tick != self.last:
            if self.engine.speaker:
                self.engine.playback.expire_speaker_loop()
            first = bisect_right(self.ticks, self.last)
            for j in range(first, bisect_right(self.ticks, tick)):
                for kind, cue, arg in self.events[j]:
                    if kind == BAT and viewer.ambience is False:
                        continue
                    self.play(kind, cue, arg, self.ticks[j], tick)
        self.last = tick
        if self.stream is not None and not self.stream.feed((tick - self.song_start) / TICKS_PER_SECOND):
            self.stream = None

    def play(self, kind, cue, arg, at, tick):
        from pop2.audio import GATE_LOOP_CUES, SURF_CUE

        engine = self.engine
        mixer = engine.playback
        tempo = {'tempo': self.rate} if self.rate != 1 and cue != SURF_CUE else {}
        if kind == BAT:
            engine.play_ambient('bat', arg / 1000, **tempo)
        elif kind == SILENCE:
            self.stream = None
            mixer.stop('music')
        elif kind == RELEASE:
            if arg in (1, 2) and BUSES[arg] in engine.effect_buses:
                mixer.release_gate(BUSES[arg])
        elif not engine.available(cue):
            return
        elif kind in (MUSIC, AMBIENT):
            if self.stream is not None:
                mixer.stop('music')
                self.stream = None
            if kind == AMBIENT and not engine.music_enabled:
                mixer.stop('music')
            elif -TICKS_PER_SECOND <= arg <= 24 * 3600 * TICKS_PER_SECOND:
                self.song_start = at - arg
                offset = (tick - self.song_start) / TICKS_PER_SECOND
                if self.rate == 1:
                    mixer.play('music', cue, offset=offset)
                else:
                    self.stream = mixer.play('music', cue, offset=offset, tempo=self.rate)
        elif kind == STOP:
            if cue == SURF_CUE:
                mixer.release_surf()
            else:
                engine.stop_sound(cue)
            engine.stopped_effects.clear()
        elif kind in (START, HOLD) and arg in range(len(BUSES)):
            bus = BUSES[arg]
            if arg == MIXED and engine.mix_effects and not engine.speaker:
                if kind == HOLD and cue in mixer.playing_effects():
                    mixer.sustain_effect(cue)
                else:
                    if kind == START:
                        mixer.stop_effect(cue)
                    mixer.play_effect(cue, **tempo)
            else:
                if bus not in engine.effect_buses or engine.speaker:
                    bus = 'effect'
                if kind == HOLD and cue in GATE_LOOP_CUES and mixer.busy(bus):
                    mixer.sustain_gate(bus)
                else:
                    mixer.play(bus, cue, **tempo)
                    setattr(engine, 'current_' + bus, cue)
