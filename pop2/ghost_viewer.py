"""Scrubbable route replay. The playfield is painted without simulation."""

from bisect import bisect_right
from dataclasses import dataclass, replace
import time

from PIL import Image, ImageDraw

from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.ghost_comparison import Comparison
from pop2.ghost_highlights import Clip, Highlights
from pop2.ghost_markers import INK, draw_pins, symbol
from pop2.ghost_page import AMBIENCE_MODES, cycle
from pop2.ghost_pictures import VIEW_ERRORS, ReplayPictures
from pop2.ghost_preview import SeekPreview
from pop2.ghost_stage import valid_meters
from pop2.ghost_story import crossed, scene_options, story_cues
from pop2.menu_theme import c
from pop2.practice_points import PracticeTarget
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH
from pop2.speedrun import signed_time
from pop2.speedrun_hud import timer_text


# Fixed targets between the two five-bottle strips, even during a fight.
CONTROLS = {
    'previous': (116, 366, 136, 383), 'play': (138, 366, 163, 383), 'next': (165, 366, 185, 383),
    'rate': (189, 366, 232, 383), 'highlights': (236, 366, 259, 383),
    'seek': (1, 357, 511, 366), 'back': (66, 366, 112, 383),
}
DUAL_CONTROLS = {**CONTROLS, 'swap': (69, 1, 125, 21), 'sync': (393, 1, 509, 21)}
RATES = (1, 2, 4, .5)
AUDIO_ERRORS = (OSError, LookupError, TypeError, ValueError, RuntimeError, OverflowError)


@dataclass
class Reel:
    """Keep the selection stable if the player adds a bookmark during playback."""
    clips: tuple[Clip, ...]
    original: Comparison | None
    index: int = 0

    @property
    def clip(self):
        return self.clips[self.index]


class RouteViewer(ReplayPictures):
    def __init__(self, track, resources, *, comparison=None, timelines=None, story=False, victory=True):
        super().__init__(track, resources, comparison=comparison)
        self.index_jumps()
        self.rate = 1
        self.playing = True
        self.dragging = False
        self.seek_start = None
        self.pending = None  # Cancel the scheduled picture without owning a window.
        self.last = None
        self.error = False
        self.sound = self.audio_source = None
        self.swap_back = None
        self.preview = SeekPreview(track, resources, comparison=comparison)
        self.timelines = timelines or {track: Highlights(track, pair=comparison)}
        self.cutscenes = story
        self.stories = {}
        if story:
            self.stories[track] = story_cues(track, victory=victory)
            if comparison:
                self.stories[comparison.target] = story_cues(comparison.target)
        self.reel = None
        self.selected = None
        self.panel = None
        self.practice_point = None
        self.death_targets = None
        self.markers = 'auto'
        self.near_bar = False
        self.notice = ''
        self.notice_until = 0

    @property
    def highlights(self):
        return self.timelines[self.track]

    @property
    def elapsed(self):
        return self.selected.elapsed if self.selected else int(self.position)

    def align(self, comparison):
        if comparison != self.comparison:
            self.comparison = comparison
            self.reset_preview(comparison)
            self.swap_back = self.shown = None

    def reset_preview(self, comparison):
        self.preview.reset(self.track, self.resources, comparison, ambience=self.ambience)

    def scene_options(self, chapter):
        return scene_options(self, chapter)

    def toggle_cutscenes(self):
        """Change the full replay without seeking or restarting its sound."""
        from pop2.preferences import remember

        if not self.stories:
            return
        self.cutscenes = not self.cutscenes
        remember(replay_cutscenes=self.cutscenes)
        self.notice = 'Cutscenes   ' + ('On' if self.cutscenes else 'Off')
        self.notice_until = time.monotonic() + 2

    def cycle_ambience(self):
        """Change only this viewing session. Keep the clock and mixer running."""
        # While trimming or choosing video settings, Alt+A belongs to the export.
        if self.panel and hasattr(self.panel, 'cycle_ambience'):
            self.panel.cycle_ambience()
            return
        self.ambience = cycle(AMBIENCE_MODES, self.ambience, 1)
        scene = self.projection
        if scene is not None:
            enabled = scene.recorded_ambience if self.ambience is None else self.ambience
            if enabled != scene.cave_ambience_enabled:
                # Redraw even when paused. Retain the particles when the
                # new setting already matches the picture on screen.
                self.shown = self.sample = self.result = None
        target = self.preview.target
        self.reset_preview(self.preview.reader.comparison)
        if target:
            self.preview.move(target.x, target.tick, caption=target.caption, moment=target.moment)
        if self.panel:
            if self.result is None:
                try:
                    self.picture()
                except VIEW_ERRORS:
                    pass
            self.panel.update_picture(self)
        self.announce_ambience(self.ambience)

    def announce_ambience(self, mode):
        self.notice = 'Ambient Effects   ' + AMBIENCE_MODES[mode]
        self.notice_until = time.monotonic() + 2

    def watch_highlights(self):
        self.stop_highlights()
        self.reel = Reel(self.highlights.clips, self.comparison)
        self.playing = True
        self.select_clip(0)

    def select_clip(self, index):
        reel = self.reel
        if index >= len(reel.clips):
            self.reposition(self.total)
            return
        reel.index = max(0, index)
        clip = reel.clip
        self.align(self.clip_alignment(clip))
        self.reposition(clip.start)

    def clip_alignment(self, clip):
        """Keep a visible rival. After a long detour try the two level starts."""
        pair = self.alignment(clip.moment)
        if not pair or clip.moment.span or pair.sync == 'level':
            return pair
        part = self.track.levels[clip.moment.level]
        if pair.offset(part) == pair.target.levels[part.number].start - part.start:
            return pair
        analysis = pair.analyse(part.number)
        # A rival who left a fraction before an exit may still have been
        # visible through the run-up. Avoid erasing that real lead.
        times = clip.start, (clip.start + clip.stop) // 2, min(clip.moment.tick, clip.stop - 1)

        def together(clock):
            return any(clock.read(part, tick, analysis).pose is not None for tick in times)

        if not together(pair):
            entrances = replace(pair, sync='level', highlight=None)
            if together(entrances):
                return entrances
        return pair

    def alignment(self, moment=None):
        pair = self.reel.original if self.reel else self.comparison
        if moment and moment.span:
            return replace(pair, sync='mark', highlight=moment.span)
        return pair

    def stop_highlights(self):
        if self.reel:
            self.align(self.reel.original)
            self.reel = None

    def bookmark(self):
        self.preview.hide()
        tick = self.tick
        if self.highlights.toggle(tick):
            added = tick in self.highlights.bookmarks.points
            self.notice = ('Bookmark added' if added else 'Bookmark removed') + '   ' + format_time(tick)
        else:
            self.notice = self.highlights.bookmarks.error
        self.notice_until = time.monotonic() + 2

    def expire_notice(self):
        if self.notice and time.monotonic() >= self.notice_until:
            self.notice = ''
            return True
        return False

    def pin_at(self, x):
        if self.markers != 'off' and not self.panel and not self.dragging:
            return next((pin for pin in self.highlights.pins if pin.x - 5 <= x < pin.x + 5), None)

    @property
    def show_markers(self):
        return self.markers == 'always' or self.markers == 'auto' and (not self.playing or self.near_bar)

    def show_moment(self, moment, *, play=False):
        self.preview.hide()
        self.playing, self.dragging = play, False
        self.align(self.alignment(moment))
        self.reel = None
        if play:
            self.reposition(moment.play_from(self.track.levels[moment.level], self.stories.get(self.track, ())))
        else:
            self.reposition(moment.tick)
            self.selected = moment

    def preview_moment(self, x, moment, caption):
        pair = self.alignment(moment)
        if pair != self.preview.reader.comparison:
            self.reset_preview(pair)
        return self.preview.move(x, moment.tick, caption=caption, moment=moment)

    def index_jumps(self):
        self.levels = [s.start for s in self.track.levels.values()]
        self.visits = [s.start + v.tick for s in self.track.levels.values() for v in s.visits]

    def prepare_death(self, renderer):
        """Avoid rebuilding cave light and backdrops during a fast fall."""
        if self.death_targets is None or renderer is None:
            return
        from zlib import crc32

        from pop2.cavern_ambience import AMBIENCE_LEVELS
        from pop2.ghost_projection import Projection

        level = renderer.level
        part = self.track.levels.get(level.number)
        if (level.number not in AMBIENCE_LEVELS or not renderer.retouch_caverns
                or not part or part.layout != crc32(level.data)):
            return
        try:
            projection = Projection(self.resources, part)
        except VIEW_ERRORS:
            return  # The usual picture reader can still try its fallback.
        # Only the read-only cave art and light maps. Each reader needs its
        # own cache eviction, scenery buffers, particles and random stream.
        rooms = projection.level_renderer
        rooms.cavern_frames.update((key, art) for key, art in renderer.cavern_frames.items()
                                   if key[0] in part.by_room)
        rooms.ambience_air.update((room, air) for room, air in renderer.ambience_air.items()
                                  if room in part.by_room)
        self.projection = projection

    def practice_target(self, moment=None, *, exact=False):
        """A deliberate Shift-P bypasses the last-death rewind."""
        position = moment.tick if moment else self.position
        if self.death_targets is None:
            return PracticeTarget(int(position))
        part, = self.track.levels.values()
        index = bisect_right(part.ends, position)
        if exact:
            if position >= self.total or part.impact is not None and index >= part.impact:
                return None
            return PracticeTarget(int(position))
        return self.death_targets.get(index)

    @property
    def practice_box(self):
        y = 28 if self.reel else 5
        return 367, y, 505, y + 22

    @property
    def controls(self):
        if self.panel:
            return self.panel.controls
        items = DUAL_CONTROLS if self.comparison else CONTROLS
        if self.death_targets is not None and self.practice_target() is not None:
            items = {**items, 'practice_here': self.practice_box}
        if self.reel:
            y = 24 if self.comparison else 1
            return {**items, 'full': (393, y, 509, y + 20)}
        return items

    def swap(self):
        """Follow the other recording and its sound at the same instant."""
        self.reel = None
        old = self.position
        part = self.track.section_at(self.tick)
        at = self.comparison.position(part, old)
        if self.swap_back and self.swap_back[0] == old:
            at = self.swap_back[1]
        other = self.comparison.swap()
        self.bind(other.run, other)
        if self.track not in self.timelines:
            self.timelines[self.track] = Highlights(self.track, pair=other)
        self.index_jumps()
        self.reset_preview(other)
        self.seek(at)
        # A finished or not-yet-started run has no corresponding frame.
        # Swapping straight back while paused must still be reversible.
        self.swap_back = at, old
        if self.sound is None:
            self.listen(self.audio_source)
        else:
            self.sound.select(self.track, scenes=self.stories.get(self.track, ()))

    def listen(self, audio):
        """Allocate a private bank only for recordings with game sounds."""
        from pop2.ghost_sound import LOG, Soundtrack

        self.audio_source = audio
        if (self.sound is not None or not hasattr(audio, 'practice_audio')
                or not any(p.stage.sounds for p in self.track.levels.values())):
            return
        private = None
        try:
            private = audio.practice_audio()
            if private is not None:
                self.sound = Soundtrack(self.track, private, audio, scenes=self.stories.get(self.track, ()))
        except AUDIO_ERRORS as error:
            if private is not None:
                private.close()
            LOG.warning('Route audio unavailable: %s', error)

    def sync_sound(self, *, stop=False):
        if self.sound is None:
            return
        try:
            if stop:
                self.sound.stop()
            else:
                self.sound.follow(self)
        except AUDIO_ERRORS as error:
            from pop2.ghost_sound import LOG

            LOG.warning('Route audio stopped: %s', error)
            self.close_sound()

    def close(self):
        if hasattr(self.panel, 'dispose'):
            self.panel.dispose()
        if self.pending is not None:
            cancel, self.pending = self.pending, None
            cancel()
        self.preview.close()
        self.close_sound()
        self.audio_source = None

    def take_practice_audio(self):
        """Stop the replay and pass its private mixer to the new attempt."""
        sound = self.sound
        sound.stop()
        sound.sync_settings()
        # Closing the viewer must no longer close these channels.
        self.sound = None
        return sound.engine

    def close_sound(self):
        if self.sound is not None:
            sound, self.sound = self.sound, None
            try:
                sound.close()
            except AUDIO_ERRORS as error:
                from pop2.ghost_sound import LOG

                LOG.warning('Route audio device unavailable: %s', error)

    def seek(self, tick):
        self.stop_highlights()
        self.reposition(tick)

    def reposition(self, tick):
        self.dragging = False
        self.seek_start = None
        self.swap_back = None
        self.selected = None
        self.notice = ''
        self.sync_sound(stop=True)
        self.position = max(0, min(self.total, tick))
        if self.position == self.total:
            self.playing = False
        self.last = None

    def drag_to(self, root, x):
        """Only motion on the main bar auditions sound, never hover or a trim handle."""
        if not self.dragging or self.panel is not None or self.seek_start is None:
            return
        target = self.seek_tick(x)
        if target == self.position:
            return
        previous, self.position = self.position, target
        if self.sound is not None and not self.error:
            started, _playing = self.seek_start
            self.sound.drag(root, self, previous, started)

    def end_seek(self, x=None, *, pause=False):
        self.dragging = False
        start, self.seek_start = self.seek_start, None
        if self.panel is not None or start is None:
            return
        if x is not None:
            self.position = self.seek_tick(x)
        self.sync_sound(stop=True)
        # A press on the very last pixel pauses playback. Dragging back
        # from it still honours the state from before the gesture.
        _started, playing = start
        self.playing = playing and not pause and self.position < self.total and not self.error

    def jump(self, direction, *, levels=False):
        if self.reel and not levels:
            index = self.reel.index + direction
            if self.position == self.total and direction < 0:
                index = len(self.reel.clips) - 1
            self.select_clip(index)
            return
        points = self.levels if levels and len(self.levels) > 1 else self.visits
        if direction > 0:
            i = bisect_right(points, self.tick)
            self.seek(points[i] if i < len(points) else self.total)
        else:
            # Always reach the preceding room, even with playback running
            # between two presses. From the end, revisit the last room.
            i = bisect_right(points, self.tick) - (1 if self.position == self.total else 2)
            self.seek(points[max(0, i)])

    def step(self, direction):
        """One stored pose, including when a combat interval is six ticks."""
        self.playing = False
        self.stop_highlights()
        if self.comparison:
            start, end = self.comparison.interval(self.tick)
            if direction < 0:
                self.seek(self.comparison.interval(start - 1)[0] if start else 0)
            else:
                self.seek(end)
            return
        part = self.track.section_at(self.tick)
        index = bisect_right(part.ends, self.tick - part.start)
        if direction > 0:
            self.seek(part.start + part.ends[index])
        elif index or part.start:
            if not index:
                part = self.track.section_at(part.start - 1)
                index = len(part.ends)
            self.seek(part.start + (part.ends[index - 2] if index > 1 else 0))
        else:
            self.seek(0)

    def seek_tick(self, x):
        return round((max(1, min(510, x)) - 1) / 509 * self.total)

    def hover(self, x, *, marker=False, near=False):
        before = self.show_markers
        self.near_bar = near or x is not None
        if x is None or self.dragging:
            return self.preview.hide() or self.show_markers != before
        if marker and (pin := self.pin_at(x)):
            return self.preview_moment(pin.x, pin.moment, pin.caption)
        if self.preview.reader.comparison != self.alignment():
            self.reset_preview(self.alignment())
        return self.preview.move(max(1, min(510, x)), self.seek_tick(x))

    def activate(self, key, *, x=None, step=1):
        self.preview.hide()
        if self.dragging:
            self.end_seek()
        if key == 'play':
            if self.selected:
                self.position = self.elapsed
                self.selected = None
            if self.position == self.total:
                if self.reel:
                    self.select_clip(0)
                else:
                    self.seek(0)
            self.playing = not self.playing
            self.last = None
        elif key == 'rate':
            self.rate = RATES[(RATES.index(self.rate) + step) % len(RATES)]
            self.last = None
        elif key == 'full':
            self.stop_highlights()
        elif self.comparison and key == 'swap':
            self.swap()
        elif self.comparison and key == 'sync':
            self.reel = None
            self.align(self.comparison.cycle(step))
        elif key == 'seek' and x is not None:
            playing = self.playing
            self.seek(self.seek_tick(x))
            self.dragging = True
            self.seek_start = time.perf_counter(), playing
        elif key in ('previous', 'next', 'seek'):
            self.jump(-1 if key == 'previous' else 1)
        if key in ('play', 'rate'):
            self.sync_sound()

    def advance(self, now):
        if self.dragging:
            return
        if self.playing and self.last is not None:
            previous = self.position
            self.position += max(0, now - self.last) * self.rate * TICKS_PER_SECOND
            if self.reel:
                if self.position >= self.reel.clip.stop:
                    self.select_clip(self.reel.index + 1)
            elif self.cutscenes and (cue := crossed(self.stories[self.track], previous, self.position)):
                # Stop before paying for any of the next room, including
                # its first sound. The film owns a separate clock.
                at, chapter = cue
                self.playing = False
                self.preview.hide()
                self.reposition(at)
                return chapter
            elif self.position >= self.total:
                self.seek(self.total)
        self.last = now
        self.sync_sound()

    def draw_comparison(self, image, draw, text, focus, gold, white):
        """Keep the current camera, last shared split and sync mode distinct."""
        pair = self.comparison
        image.alpha_composite(Image.new('RGBA', (510, 23), (0, 0, 0, 207)), (1, 0))
        draw.polygon(((5, 11), (9, 7), (13, 11), (9, 15)), fill=gold)
        text('Target' if pair.swapped else 'Run', 41, 11, gold, 50)
        draw.line((236, 4, 236, 18), fill=c('#626262'))
        sync = {'race': 'From start', 'level': 'Each level', 'mark': 'At mark'}[pair.sync]
        for key, label in (('swap', 'Swap'), ('sync', sync)):
            rect = self.controls[key]
            colour = gold if focus == key else white
            draw.rectangle(rect, fill=c('#303030' if focus == key else '#1c1c1c'),
                           outline=gold if focus == key else c('#626262'))
            text(label, (rect[0] + rect[2]) // 2, 11, colour, rect[2] - rect[0] - 6)
        if self.reading is not None and not self.error:
            status, gap, label = self.reading.status, self.reading.gap, 'Split'
            if self.position == self.total:
                status, gap, label = 'Finished', self.total - pair.target.ticks, 'Final'
            text(status, 181, 11, white, 101)
            text(label, 266, 11, white, 48)
            ink = gold if not gap else (145, 242, 171, 255) if gap < 0 else (255, 164, 135, 255)
            text('-' if gap is None else signed_time(gap), 341, 11, ink, 93)
        if pair.highlight:
            left = 1 + round(509 * pair.highlight.start.run / self.total)
            right = 1 + round(509 * pair.highlight.end.run / self.total)
            shade = (145, 242, 171, 255) if pair.highlight.change < 0 else (255, 164, 135, 255)
            draw.rectangle((left, 357, right, 358), fill=shade)
            for x in (left, right):
                draw.line((x, 354, x, 360), fill=shade)

    def draw_highlights(self, image, draw, text, focus, gold, white):
        if self.reel:
            reel = self.reel
            left, y, right, bottom = self.controls['full']
            image.alpha_composite(Image.new('RGBA', (510, 23), (0, 0, 0, 207)), (1, y - 1))
            mark = reel.clip.moment
            image.alpha_composite(symbol(mark.kind), (11, y + 6))
            text(f'Highlights  {reel.index + 1}/{len(reel.clips)}', 102, y + 10, gold, 153)
            draw.line((190, y + 3, 190, y + 17), fill=c('#626262'))
            text(mark.label, 291, y + 10, INK.get(mark.kind, white), 184)
            chosen = focus == 'full'
            draw.rectangle((left, y, right, bottom), fill=c('#303030' if chosen else '#1c1c1c'),
                           outline=gold if chosen else c('#626262'))
            text('Full replay', 451, y + 10, gold if chosen else white, 111)
            progress = (self.position - reel.clip.start) / (reel.clip.stop - reel.clip.start)
            draw.line((1, bottom + 1, 1 + round(389 * progress), bottom + 1), fill=gold)
        if self.show_markers:
            point = self.preview.target
            hovered = self.pin_at(point.x) if point and point.caption else None
            draw_pins(image, draw, self.highlights.pins, hovered)
        message = self.notice
        if not message and not self.preview.target and focus == 'highlights':
            message = 'H  Highlights     B  Bookmark'
        if message:
            y = 66 if self.preview.target else 332
            draw.rectangle((91, y - 11, 421, y + 11), fill=c('#1c1c1c'), outline=gold)
            text(message, 256, y, white, 318)

    def draw_death_shortcuts(self, draw, text, focus, gold, white):
        left, top, right, bottom = self.practice_box
        y = (top + bottom) // 2
        if target := self.practice_target():
            selected = focus == 'practice_here'
            draw.rectangle(self.practice_box, fill=c('#303030' if selected else '#1c1c1c'),
                           outline=gold if selected else c('#626262'))
            label = ('P for level' if target.level_start else
                     'P before fall' if target.before_fall else 'P to practice')
            text(label, (left + right) // 2, y, white if selected else gold, right - left - 10)
            if selected and target.before_fall and self.practice_target(exact=True):
                draw.rectangle((left, bottom + 1, right, bottom + 21), fill=c('#1c1c1c'))
                text('Shift-P exact', (left + right) // 2, bottom + 11, gold, right - left - 10)
        if self.position == self.total and not self.playing:
            draw.rectangle((7, top, 161, bottom), fill=c('#1c1c1c'))
            text('Space to replay', 84, y, white, 146)

    def draw_meters(self, image, font, white):
        if self.meters is None:
            return
        frame, life, capacity, halves = self.meters
        if not capacity or not valid_meters(life, capacity, halves):
            return
        art = self.meter_art()
        if art is None:
            return
        art.draw_bottles(image, frame, life, 1 if capacity > 5 else capacity, 2 if halves > 10 else halves)
        if capacity > 5:
            label = font.text(f'{life}/{capacity}', white)
            image.alpha_composite(label, (17 + (46 - label.width) // 2, 368))
        if halves > 10:
            label = font.text(f'{halves / 2:g}', white)
            image.alpha_composite(label, (492 - label.width, 368))

    def draw(self, font, focus):
        image = Image.new('RGBA', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT), 'black')
        image.info['screenshot_notice_y'] = 4 + 23 * (int(bool(self.comparison)) + int(bool(self.reel)))
        draw = ImageDraw.Draw(image)
        gold, white = c('#f4d873'), c('#eeeeee')

        def text(value, x, y, colour, width):
            label = timer_text(font, value, colour)
            if label.width > width:
                label = label.resize((width, label.height), Image.Resampling.NEAREST)
            image.alpha_composite(label, (x - label.width // 2, y - 6))

        try:
            frame, level, _ = self.picture()
            image.alpha_composite(frame, (ROOM_ORIGIN_X, 0))
            text(f'L{level}', 277, 374, white, 32)
            self.draw_meters(image, font, white)
            self.error = False
        except VIEW_ERRORS:
            self.playing, self.error = False, True
            self.sync_sound(stop=True)
            text('Room unavailable', 256, 182, white, 440)
            text('Skip ahead or go back.', 256, 206, gold, 440)
        draw.rectangle((0, 360, 511, 365), fill='black')
        draw.rectangle((1, 361, 510, 364), fill=c('#626262'))
        x = 1 + round(509 * self.position / self.total)
        draw.rectangle((1, 361, x, 364), fill=white if focus == 'seek' else gold)
        for start in self.levels[1:]:
            at = 1 + round(509 * start / self.total)
            draw.line((at, 361, at, 364), fill='black')
        if self.comparison:
            self.draw_comparison(image, draw, text, focus, gold, white)
        draw.rectangle((max(1, x - 1), 359, min(510, x + 1), 365), fill=white)
        self.draw_highlights(image, draw, text, focus, gold, white)
        if self.death_targets is not None:
            self.draw_death_shortcuts(draw, text, focus, gold, white)
        self.preview.draw(image, draw, text, gold, white)
        labels = {'back': 'Back', 'rate': f'{self.rate:g}x'}
        for key in ('back', 'previous', 'play', 'next', 'rate', 'highlights'):
            left, top, right, bottom = CONTROLS[key]
            colour = gold if focus == key else white
            draw.rectangle((left, top, right, bottom), fill=c('#303030' if focus == key else '#1c1c1c'))
            cx = (left + right) // 2
            if key == 'highlights':
                image.alpha_composite(symbol('star', focus == key), (cx - 7, 368))
            elif key == 'play':
                if self.playing:
                    for x in (cx - 4, cx + 2):
                        draw.rectangle((x, 369, x + 2, 379), fill=colour)
                elif self.position == self.total:
                    draw.arc((cx - 5, 369, cx + 5, 379), -56, 225, fill=colour, width=2)
                    draw.polygon(((cx - 5, 368), (cx + 1, 369), (cx - 4, 374)), fill=colour)
                else:
                    draw.polygon(((cx - 3, 369), (cx + 5, 374), (cx - 3, 379)), fill=colour)
            elif key in labels:
                text(labels[key], cx, 374, colour, right - left - 3)
            else:
                dx = 1 if key == 'next' else -1
                draw.polygon(((cx - dx * 4, 370), (cx + dx * 3, 374), (cx - dx * 4, 378)), fill=colour)
                draw.line((cx + dx * 5, 370, cx + dx * 5, 378), fill=colour)
        elapsed, total = format_time(self.elapsed), format_time(self.total)
        # Two single-digit minute readings fit with both fractions. Keep
        # the elapsed hundredths on longer routes and trim only the total.
        clock = f'{elapsed}/{total}' if self.total < 600 * TICKS_PER_SECOND else f'{elapsed} / {total[:-3]}'
        text(clock, 371, 374, gold, 151)
        return image
