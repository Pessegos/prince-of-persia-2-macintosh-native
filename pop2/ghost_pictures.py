"""Read the recorded playfield without a window, timeline controls or audio."""

from bisect import bisect_right
from dataclasses import replace

from PIL import Image, ImageOps

from pop2.ghost_art import DRAWING_ERRORS, GhostArt
from pop2.ghost_pose import UPSIDE_DOWN
from pop2.ghost_scenery import unpack_room
from pop2.level_rendering import LevelRenderer
from pop2.terrain import LevelMap


VIEW_ERRORS = DRAWING_ERRORS + (AttributeError, ArithmeticError, RuntimeError)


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


class ReplayPictures:
    """Keep the current room, actors and last picture private to each reader."""

    def __init__(self, track, resources, *, comparison=None, ambience=None):
        self.resources = resources
        self.ambience = ambience  # None follows each sample, including changes within a level.
        self.bind(track, comparison)

    def bind(self, track, comparison):
        self.track = track
        self.comparison = comparison
        self.analysis = self.reading = self.ghost_art = None
        self.total = track.ticks
        self.position = 0
        self.scene_key = None
        self.section = None
        self.projection = None
        self.renderer = self.room = self.terrain = self.art = None
        self.frame = self.result = self.meters = None
        self.shown = self.sample = self.masks = None

    @property
    def tick(self):
        return min(int(self.position), self.total - 1)

    def picture(self):
        """Paint one recorded pose, independent of the paused game."""
        tick = self.tick
        part = self.track.section_at(tick)
        local = tick - part.start
        index = bisect_right(part.ends, local)
        rival = None
        if self.comparison:
            if self.analysis is None or part.number not in self.analysis.levels:
                self.analysis = self.comparison.analyse(part.number)
            self.reading = self.comparison.read(part, tick, self.analysis)
            rival = self.reading.pose
        key = part, index, rival
        if self.shown == key:
            return self.result
        pose = part.pose_at(local)
        if self.sample != (part, index):
            groups = part.stage.at(index)
            self.frame = self.primary(part, index, pose, local, groups)
            if groups and 'meters' in groups:
                meters = groups['meters'][0]
            else:
                # Old tracks have no opponent meter. The tower recorded
                # the life used to draw a flame before a cast spent it.
                life = groups['magic'][0][3] if groups and 'magic' in groups else pose.life
                meters = max(0, min(life, pose.capacity)), pose.capacity, 0
            self.meters = (pose.world_frame, *meters)
            self.sample = part, index
        frame = self.frame
        if rival and self.masks and rival != pose:
            try:
                frame = self.overlay(part, pose, rival)
            except VIEW_ERRORS:
                # Optional artwork must never stop the main recording.
                pass
        self.result = frame, part.number, pose.room
        self.shown = key
        return self.result

    def meter_art(self):
        if self.projection is not None and self.projection.part is self.sample[0]:
            return self.projection.health_art
        try:
            return self.art.health_art
        except VIEW_ERRORS:
            return None  # Older solo recordings can lack optional shapes.

    def overlay(self, part, pose, rival):
        style, opacity = self.comparison.style, self.comparison.opacity
        if self.ghost_art is None or self.ghost_art[0] is not part:
            self.ghost_art = part, GhostArt(self.resources, self.resources.level(part.number).kind)
        frame = self.frame.copy()
        self.ghost_art[1].overlay(frame, rival, *self.masks, style, opacity,
                                  bool(pose.flags & UPSIDE_DOWN), origin=0)
        return frame

    def primary(self, part, index, pose, local, groups):
        drawing = part.scenery.at(local)
        if groups:
            from pop2.ghost_projection import Projection

            try:
                if self.projection is None or self.projection.part is not part:
                    self.projection = Projection(self.resources, part, comparing=self.comparison is not None)
                frame = self.projection.picture(index, pose, groups, drawing, ambience=self.ambience)
                if self.comparison:
                    self.masks = self.projection.masks
                return frame
            except VIEW_ERRORS:
                # Missing optional art must not hide an otherwise usable route.
                self.projection = None
        return self.solo(part, pose, drawing)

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
        if self.comparison:
            self.masks = self.room, self.terrain, layer.getbbox() if layer else None, [(layer,)] if layer else []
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
