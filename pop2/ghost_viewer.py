"""Scrubbable route replay. The playfield is painted without simulation."""

from bisect import bisect_right
from dataclasses import replace

from PIL import Image, ImageDraw, ImageOps

from pop2.campaign_timer import TICKS_PER_SECOND, format_time
from pop2.ghost_art import DRAWING_ERRORS, GhostArt
from pop2.ghost_pose import UPSIDE_DOWN
from pop2.ghost_scenery import unpack_room
from pop2.level_rendering import LevelRenderer
from pop2.menu_theme import c
from pop2.render_opening import ROOM_ORIGIN_X, VIEWPORT_HEIGHT, VIEWPORT_WIDTH
from pop2.speedrun_hud import timer_text
from pop2.terrain import LevelMap


CONTROLS = {
    'previous': (58, 366, 81, 383), 'play': (83, 366, 146, 383), 'next': (148, 366, 171, 383),
    'rate': (175, 366, 230, 383), 'seek': (1, 357, 510, 365), 'back': (1, 366, 54, 383),
}
RATES = (1, 2, 4, .5)
VIEW_ERRORS = DRAWING_ERRORS + (AttributeError, ArithmeticError, RuntimeError)
AUDIO_ERRORS = (OSError, LookupError, TypeError, ValueError, RuntimeError, OverflowError)


class DrawingMap(LevelMap):
    """Clip the Prince against the same missing floors as the picture."""

    def update_cells(self, program, key):
        from pop2.bridge import BRIDGE_ROOM, BRIDGE_ROW

        self.changes = {}
        room, _frame, indices, _pressure, fallen = key[:5]
        floors = program.get('loose_floors', {})
        cells = floors.get('rooms', {}).get(str(room), {}).get('cells', ())
        for (area, cell), index in zip(cells, indices):
            options = floors['cells'][f'{area}:{cell}']
            self.changes[area, cell] = options[int(index)][0]
        for column in fallen:
            self.changes[BRIDGE_ROOM, BRIDGE_ROW * 10 + column] = 0

    def tile(self, room, column, row):
        tile = super().tile(room, column, row)
        if getattr(self, 'changes', None):
            kind = self.changes.get((tile.room, tile.row * 10 + tile.column))
            if kind is not None:
                return replace(tile, kind=kind)
        return tile


class RouteViewer:
    def __init__(self, track, resources):
        self.track = track
        self.resources = resources
        self.total = track.ticks
        self.levels = [s.start for s in track.levels.values()]
        self.visits = [s.start + v.tick for s in track.levels.values() for v in s.visits]
        self.position = 0
        self.rate = 1
        self.playing = True
        self.dragging = False
        self.pending = None  # Cancel the scheduled picture without owning a window.
        self.last = None
        self.scene_key = None
        self.section = None
        self.projection = None
        self.shown = None
        self.error = False
        self.sound = None

    def listen(self, audio):
        """Allocate a private bank only for recordings with game sounds."""
        from pop2.ghost_sound import LOG, Soundtrack

        if (self.sound is not None or not hasattr(audio, 'practice_audio')
                or not any(p.stage.sounds for p in self.track.levels.values())):
            return
        private = None
        try:
            private = audio.practice_audio()
            if private is not None:
                self.sound = Soundtrack(self.track, private, audio)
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
        if self.pending is not None:
            cancel, self.pending = self.pending, None
            cancel()
        self.close_sound()

    def close_sound(self):
        if self.sound is not None:
            sound, self.sound = self.sound, None
            try:
                sound.close()
            except AUDIO_ERRORS as error:
                from pop2.ghost_sound import LOG

                LOG.warning('Route audio device unavailable: %s', error)

    @property
    def tick(self):
        return min(int(self.position), self.total - 1)

    def seek(self, tick):
        self.sync_sound(stop=True)
        self.position = max(0, min(self.total, tick))
        if self.position == self.total:
            self.playing = False
        self.last = None

    def jump(self, direction, *, levels=False):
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

    def activate(self, key, *, x=None):
        self.dragging = key == 'seek' and x is not None
        if key == 'play':
            if self.position == self.total:
                self.seek(0)
            self.playing = not self.playing
            self.last = None
        elif key == 'rate':
            self.rate = RATES[(RATES.index(self.rate) + 1) % len(RATES)]
            self.last = None
        elif key == 'seek' and x is not None:
            self.seek(round((x - 1) / 509 * self.total))
        elif key in ('previous', 'next', 'seek'):
            self.jump(-1 if key == 'previous' else 1)
        if key in ('play', 'rate'):
            self.sync_sound()

    def advance(self, now):
        if self.playing and not self.dragging and self.last is not None:
            self.position += max(0, now - self.last) * self.rate * TICKS_PER_SECOND
            if self.position >= self.total:
                self.seek(self.total)
        self.last = now
        self.sync_sound()

    def picture(self):
        """Cache each room only in the viewer. Keep the paused game untouched."""
        tick = self.tick
        part = self.track.section_at(tick)
        local = tick - part.start
        index = bisect_right(part.ends, local)
        if self.shown == (part, index):
            return self.result
        pose = part.pose_at(local)
        drawing = part.scenery.at(local)
        groups = part.stage.at(index)
        if groups:
            from pop2.ghost_projection import Projection

            try:
                if self.projection is None or self.projection.part is not part:
                    self.projection = Projection(self.resources, part)
                frame = self.projection.picture(index, pose, groups, drawing)
            except VIEW_ERRORS:
                # Missing optional art must not hide an otherwise usable route.
                self.projection = None
                frame = self.solo(part, pose, drawing)
        else:
            frame = self.solo(part, pose, drawing)
        self.result = frame, part.number, pose.room
        self.shown = part, index
        return self.result

    def solo(self, part, pose, drawing):
        """Earlier recordings contain no opponents. Keep their original route."""
        if self.section is not part:
            level = self.resources.level(part.number).with_ruins_entry(part.entry)
            self.renderer = LevelRenderer(level, preload_room=False)
            self.terrain = DrawingMap(level.data)
            self.art = GhostArt(self.resources, level.kind)
            self.section = part
        if self.scene_key != (part, pose.room, drawing):
            if drawing and drawing[0] == pose.room:
                key = unpack_room(drawing)
                self.terrain.update_cells(self.renderer.cavern_program, key)
                self.room = self.renderer.built_room(key)
            else:
                self.terrain.changes = {}
                self.room = self.renderer.room(pose.room)
            self.scene_key = part, pose.room, drawing
        harbor = self.solo_harbor(part, pose) if part.number == 1 else None
        frame = self.solo_background(part, pose, harbor)
        layer = self.art.layer(pose, self.room, self.terrain, style='solid', opacity=100)
        if layer is not None:
            frame.alpha_composite(layer)
        if harbor is not None:
            frame = self.renderer.animated_layer(frame, pose.room, harbor, front=True)
        return ImageOps.flip(frame) if pose.flags & UPSIDE_DOWN else frame

    def solo_harbor(self, part, pose):
        """Earlier tracks have no ship bank. Anchor the crossing to the visit."""
        from pop2.harbor import Harbor, SHIP_ROOM

        tick = self.tick - part.start
        harbor = Harbor(wave_frame=bisect_right(part.ends, tick) % 4)
        if pose.room == SHIP_ROOM:
            entry = part.pose_at(part.visit_at(tick).tick)
            harbor.enter_room(SHIP_ROOM, entry.action)
            elapsed = max(0, pose.world_frame - entry.world_frame)
            harbor.ship_frame = min(99, harbor.ship_frame + elapsed)
        return harbor

    def solo_background(self, part, pose, harbor):
        """Rebuild decorative loops absent from the first format, without RNG."""
        from pop2.cavern_state import CavernState
        from pop2.caverns import draw_cavern_lava, draw_cavern_torches

        frame = self.room.background.copy()
        program = self.renderer.cavern_program
        room, phase = pose.room, pose.world_frame
        if program:
            state = CavernState()
            for item in program.get('torches', {}).get(str(room), ()):
                key = item['room'], item['cell']
                state.torches[key] = (item['foreground'] & ~15) | ((phase + key[1]) % item.get('frame_count', 9))
            draw_cavern_torches(frame, room, state, level_number=part.number, occlusion=self.room.torch_occlusion)
            lava = program.get('lava') or {}
            pools = lava.get('rooms', {}).get(str(room), ())
            if pools:
                state.configure_lava(lava)
                state.lava.enter_room(room, pools)
                for _ in range(22 + phase % 22):
                    state.lava.advance()
                draw_cavern_lava(frame, room, state, level_number=part.number)
        elif part.number in (1, 2):
            frame = self.renderer.animated_layer(frame, room, harbor, frame_number=phase)
        return Image.alpha_composite(frame, self.room.foreground)

    def draw(self, font, focus):
        image = Image.new('RGBA', (VIEWPORT_WIDTH, VIEWPORT_HEIGHT), 'black')
        draw = ImageDraw.Draw(image)
        gold, white = c('#f4d873'), c('#eeeeee')

        def text(value, x, y, colour, width):
            label = timer_text(font, value, colour)
            if label.width > width:
                label = label.resize((width, label.height), Image.Resampling.NEAREST)
            image.alpha_composite(label, (x - label.width // 2, y - 6))

        try:
            frame, level, room = self.picture()
            image.alpha_composite(frame, (ROOM_ORIGIN_X, 0))
            text(f'L{level} R{room + 1}', 272, 374, white, 75)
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
        draw.rectangle((max(1, x - 1), 359, min(510, x + 1), 365), fill=white)
        action = 'Pause' if self.playing else 'Replay' if self.position == self.total else 'Play'
        labels = {'play': action, 'back': 'Back', 'rate': f'{self.rate:g}x'}
        for key in ('back', 'previous', 'play', 'next', 'rate'):
            left, top, right, bottom = CONTROLS[key]
            colour = gold if focus == key else white
            draw.rectangle((left, top, right, bottom), fill=c('#303030' if focus == key else '#1c1c1c'))
            cx = (left + right) // 2
            if key in labels:
                text(labels[key], cx, 374, colour, right - left - 3)
            else:
                dx = 1 if key == 'next' else -1
                draw.polygon(((cx - dx * 4, 370), (cx + dx * 3, 374), (cx - dx * 4, 378)), fill=colour)
                draw.line((cx + dx * 5, 370, cx + dx * 5, 378), fill=colour)
        text(f'{format_time(int(self.position))} / {format_time(self.total)}', 411, 374, gold, 195)
        return image
