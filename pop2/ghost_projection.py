"""Project a recorded room through the port's own playfield painter.

No GameSession, fighter, sequence runtime, window or AI is created. The
painter reads only the displayed poses and its private scenery caches.
"""

from bisect import bisect_right
from dataclasses import replace
import random
from types import SimpleNamespace

from PIL import ImageChops

from pop2.cavern_state import CavernState
from pop2.darts import Dart
from pop2.desert_state import DesertState, Stone
from pop2.environments import environment_for, prince_footing
from pop2.final_magic import Body, FinalMagic, Fireball
from pop2.final_scenery import CRYSTAL_ROOM
from pop2.ghost_pose import BRANCH, SECOND_SWORD, UPSIDE_DOWN
from pop2.ghost_scenery import unpack_room
from pop2.ghost_stage import (AMBIENCE, ARMED, DOS_INK, FALLING, HEADS, NO_NECK, NO_PIECE,
                              ON_LEDGE, SERPENT, WALL_SLIP, puffs, tiles, words)
from pop2.harbor import DOCK_GUARD_POSITIONS, SHIP_ROOM, Harbor, WaterEntry
from pop2.level_rendering import LevelRenderer
from pop2.loose_floors import FallingFloor
from pop2.render_opening import ROOM_WIDTH
from pop2.scene_prototype import ScenePrototype
from pop2.sequence_runtime import SequenceState
from pop2.terrain import LevelMap, TerrainMotion, floor_y


def actor(kind, row):
    seq, action, x, y, facing, animation, who, mode, spark = row[:9]
    return SequenceState(seq, action=action, current_x=x, target_x=x, current_y=y, facing=facing,
                         animation_state=animation, actor_type=who, level_kind=kind,
                         sequence_mode=mode, hit_flash=spark)


class Cast:
    """The already projected opponents, including those crossing a room edge."""

    def __init__(self):
        # Keep identity equality: the palace compares the previous view with this one.
        self.guards = []

    def show(self, groups, kind, pose, player, sag, flags):
        # Casting a fireball spends life before the next timed input. The
        # shadow's flame still belongs to the last displayed life total.
        life = groups['magic'][0][3] if 'magic' in groups else pose.life
        self.player = SimpleNamespace(state=player, life=life, sag=sag)
        self.world_frame = pose.world_frame
        self.guards = []
        for record in groups.get('guard', ()):
            row, depth, piece, x, y, palette = record[9:]
            guard = SimpleNamespace(state=actor(kind, record), row=row, palette_variant=palette,
                                    sag=depth, ruins=None, flame_sword=None)
            if piece != NO_PIECE:
                guard.flame_sword = SimpleNamespace(piece=piece)
            if x != NO_NECK:
                guard.ruins = SimpleNamespace(neck=(x, y))
            self.guards.append(guard)
        self.exit_guards = []
        if 'exit_y' in groups:
            state = SimpleNamespace(current_y=groups['exit_y'][0][0])
            self.exit_guards.append(SimpleNamespace(state=state))
        self.serpent = next((g for g in self.guards if g.state.actor_type == 11), None) if flags & SERPENT else None

    def active_guards(self):
        return self.exit_guards

    def visible_guards(self):
        return self.guards

    def visible_ruins(self):
        return ()

    def ruins_opponent(self):
        return self.serpent


class RecordedRooms(LevelRenderer):
    def effect_rng(self, effect):
        if self.measured:
            return super().effect_rng(effect)
        # Older recordings only have the layout.
        return random.Random(f'{self.beach_seed}:{effect}')

    def restart_ambience(self):
        super().restart_ambience()
        self.measured = False
        self.wings = None
        # Seeking in a recording is never a new attempt.
        self.dove_take = self.rooftop_attempt = 0

    def draw_ambience(self, frame):
        if self.wings is None:
            return super().draw_ambience(frame)
        from pop2.ghost_sky import poses

        cave = self.drawn_ambience
        previous = cave.bats, cave.roost_bats
        try:
            cave.bats, cave.roost_bats = poses(self.wings, cave.air.sky_rows is not None)
            return super().draw_ambience(frame)
        finally:
            cave.bats, cave.roost_bats = previous

    def make_ambience(self, make, room):
        if self.measured or self.level.kind in (1, 5):
            return super().make_ambience(make, room)
        from pop2.ruins_ambience import RuinsAmbience

        air = self.ambience_air[room]
        rng = random.Random(self.beach_seed + room)
        if make is RuinsAmbience:
            return make(room, air, rng=rng, bat_rng=self.effect_rng(f'roost:{room}'))
        return make(room, air, rng=rng)

    def align_air(self, groups):
        seed, tick = groups['air'][0]
        if not self.measured or seed != self.effect_seed:
            self.restart_ambience()
            self.measured = True
            self.effect_seed = seed
            if 'outdoors' in groups:
                root, self.rooftop_attempt, self.dove_take = groups['outdoors'][0]
                self.rooftop_seed = self.beach_seed = root
        return tick

    def room(self, room_id, caverns=None):
        # The key includes presentation-only gate and scythe phases. Do not
        # rederive it from the subset of mechanisms needed for the moving art.
        if caverns is not None:
            return self.rooms[room_id]
        return super().room(room_id)

    def set_room(self, key):
        room_id = key[0]
        self.cavern_keys[room_id] = key
        self.rooms[room_id] = self.cached_room(key)


def magic(state, room, kind, groups):
    if 'magic' in groups:
        shadow, flash, palette, _life = groups['magic'][0]
        m = state.final_magic = FinalMagic(shadow=shadow, flash=flash, palette=palette)
        for tag, field in (('body', 'body'), ('crushed', 'rock_crush_body')):
            if tag in groups:
                record = groups[tag][0]
                setattr(m, field, Body(actor(kind, record), TerrainMotion(room, record[9])))
        if 'fireball' in groups:
            x, y, row, phase, burst = groups['fireball'][0]
            m.fireball = Fireball(room, x, y, row, 0, phase, burst)
    if 'shadow' in groups:
        record = groups['shadow'][0]
        state.shadow = SimpleNamespace(state=actor(kind, record), motion=TerrainMotion(room, record[9]),
                                       palette=record[10])
    if 'jinnee' in groups:
        record = groups['jinnee'][0]
        state.jinnee = SimpleNamespace(state=actor(kind, record), motion=TerrainMotion(room, record[9]))


def draw_state(renderer, key, groups, pose):
    room = pose.room
    state = CavernState()
    state.potions.flip_timer = int(bool(pose.flags & UPSIDE_DOWN))
    state.bridge.pieces = dict.fromkeys(key[4], 1)
    state.torches = words(groups, 'torch')
    state.potions.phases = words(groups, 'potion')
    state.potions.tiles = tiles(groups, 'item')
    state.loose.tiles = tiles(groups, 'loose')
    state.loose.active = words(groups, 'contact')
    state.loose.falling = [FallingFloor(*row) for row in groups.get('falling', ())]
    state.plates.foreground = words(groups, 'gate')
    state.spikes.foreground = words(groups, 'spike')
    state.scythes.foreground = words(groups, 'scythe')
    state.plates.darts.projectiles = [Dart(*row) for row in groups.get('dart', ())]
    metadata = renderer.cavern_program.get('lava')
    if metadata:
        state.configure_lava(metadata)
        state.lava.enter_room(room, metadata.get('rooms', {}).get(str(room), ()))
        pools = state.lava.pools
        for r, c, flags in groups.get('pool', ()):
            pool = pools[r, c]
            pool.flags, pool.bubbles = flags, []
        for r, c, *values in groups.get('bubble', ()):
            pools[r, c].bubbles.append((1, *values))
    state.bridge.planks = groups.get('plank', ())
    if 'carpet' in groups:
        state.carpet.counter, state.carpet.crashed = groups['carpet'][0]
    state.rocks.bank = groups.get('rock', ())
    state.trapdoors.drawn = groups.get('trapdoor', ())
    if 'flame' in groups:
        state.flame = groups['flame'][0][0]
    if room == CRYSTAL_ROOM:
        state.final_scenery = words(groups, 'palace')
    else:
        state.final_scenery_drawn = words(groups, 'palace')
    magic(state, room, renderer.level.kind, groups)
    return state


class Projection(ScenePrototype):
    """Use only the drawing methods of ScenePrototype, with private artwork."""

    def __init__(self, resources, part, *, comparing=False):
        from pop2.ghost_air_cache import AirCache

        self.resources = resources
        self.load_actor_sheets()
        level = resources.level(part.number).with_ruins_entry(part.entry)
        self.game = SimpleNamespace(level=level, combat=Cast(), opening=None, harbor=None,
                                    desert=None, caverns=None, death=None)
        self.level_renderer = RecordedRooms(level, preload_room=False)
        self.level_renderer.beach_seed = part.layout
        self.level_map = LevelMap(level.data)
        self.room_cache = self.level_renderer.rooms
        self.part = part
        self.sand = False
        if part.number == 9:
            from pop2.ruins_ambience import DESERT_ROOMS

            self.sand = any(room in part.by_room for room in DESERT_ROOMS)
        self.comparing = comparing
        self.heads = None
        self.visit = self.index = None
        self.air_index = None
        self.air_cache = AirCache()
        self.cut_drawing = None

    def scenery(self, groups, pose, drawing, *, warm=False):
        level, room = self.game.level, pose.room
        self.room_id = room
        renderer = self.level_renderer
        if level.kind == 5:
            ship, wave, curtain, glass = groups['roof'][0]
            self.harbor = Harbor(ship_frame=ship, wave_frame=wave)
            self.harbor.water = {i: WaterEntry(*row) for i, row in enumerate(groups.get('splash', ()))}
            self.opening = SimpleNamespace(curtain_frame=curtain, glass_frame=glass - 1 if glass else None,
                                           active=bool(glass), tick=max(0, glass - 1))
        elif level.kind == 1:
            symbol, marked, gate, phase, *stones = groups['desert'][0]
            self.game.desert = DesertState(symbol=symbol, marked_stone=marked, gate=gate,
                                           palette_phase=phase, stones=[Stone(x) for x in stones])
            self.level_map.desert = self.game.desert
        else:
            key = unpack_room(drawing)
            if key[0] != room:
                raise ValueError('Replay room mismatch')
            renderer.set_room(key)
            self.level_map.caverns = self.game.caverns = draw_state(renderer, key, groups, pose)
        if warm:
            # Do not replace the underlay of the last displayed room.
            if room not in renderer.rooms:
                renderer.room(room)
            return
        room_art = renderer.enter_room(room, self.game.caverns)
        self.background, self.foreground = room_art.background, room_art.foreground

    def restore_underlay(self, visit, drawing):
        """A cut leaves the old scenery under holes in both new layers.

        For a seek, follow only the holes that survive each previous cut.
        Bound the work even on a route with thousands of room changes.
        """
        renderer, part = self.level_renderer, self.part
        renderer.cavern_display = renderer.cavern_scenery = renderer.cavern_underlay = None
        mask = renderer.cached_room(unpack_room(drawing)).retained_mask
        needed = []
        for _ in range(8):
            if not visit.tick and part.air_lead:
                # The first visible room in an eight-second excerpt can
                # retain artwork from a cut just before the excerpt.
                part, first = part.air_lead
                visit = part.visit_at(part.ends[first] - 1)
            if mask is None or not mask.getbbox() or not visit.tick or part.pose_at(visit.tick).flags & BRANCH:
                break
            tick = visit.tick - 1
            pose = part.pose_at(tick)
            groups = part.stage.at(bisect_right(part.ends, tick))
            drawing = part.scenery.at(tick)
            if not drawing or not groups:
                break
            needed.append((pose, groups, drawing))
            visit = part.visit_at(tick)
            old = renderer.cached_room(unpack_room(drawing)).retained_mask
            mask = ImageChops.multiply(mask, old) if old is not None else None
        for pose, groups, drawing in reversed(needed):
            self.paint(pose, groups, drawing, backdrop=True)

    def warm_sample(self, part, index):
        sample = part.stage.at(index)
        if sample and 'air' in sample:
            tick = part.ends[index] - 1
            self.paint(part.pose_at(tick), sample, part.scenery.at(tick), warm=True)

    def prepare_air_start(self, start, index):
        """Begin at a visit where the room-local simulation started afresh."""
        part = self.part
        renderer = self.level_renderer
        old_start = start
        if part.air_lead is not None:
            source, first = part.air_lead
            # Never include the unbilled death animation in the source timeline.
            if (part.impact is None or start < part.impact) and first + start < len(source.ends):
                index = first + start
                part = source
                start = part.stage.air_start(index)

        entry = start
        wind = part.stage.wind
        if wind is not None and not self.sand and 6 <= part.number <= 9:
            # Sand continues in a joined strip across room changes. Keep
            # the full history on routes that really reached the desert.
            entry = wind.entry(start, index)
        if 3 <= part.number <= 9:
            # The room's geometric readings persist from its first
            # visit, even after a gate has moved or a floor has fallen.
            room = part.pose_at(part.ends[entry] - 1).room
            initial = part.stage.first_cave.get(room)
            if room not in renderer.ambience_air and initial is not None and initial < entry:
                renderer.restart_ambience()
                self.warm_sample(part, initial)
        renderer.restart_ambience()
        if entry > start:
            renderer.align_air(part.stage.at(entry))
            wind.restore(renderer, self.level_map, start, entry)
        if part is self.part:
            return entry
        for i in range(entry, first):
            self.warm_sample(part, i)
        return old_start

    def warm_air(self, index, groups):
        """Advance the private visual clock, including samples skipped at 2x/4x."""
        renderer = self.level_renderer
        start = self.part.stage.air_start(index)
        entry = start
        if self.part.stage.wind is not None and not self.sand and 6 <= self.part.number <= 9:
            entry = self.part.stage.wind.entry(start, index)
        current = (renderer.measured and self.air_index is not None and start <= self.air_index <= index
                   and groups['air'][0][0] == renderer.effect_seed)
        if current and index - self.air_index <= 8:
            start = self.air_index + 1
        else:
            lower = max(entry, self.air_index + 1) if current else entry
            resumed = self.air_cache.restore(lower, index, renderer, self.level_map)
            if resumed is not None:
                start = resumed
            elif current and self.air_index >= entry:
                start = self.air_index + 1
            else:
                start = self.prepare_air_start(start, index)
        for i in range(start, index):
            self.warm_sample(self.part, i)
            self.air_cache.remember(i, renderer, self.level_map)
        self.air_index = index

    def picture(self, index, pose, groups, drawing, *, ambience=None):
        visit = self.part.visit_at(self.part.ends[index] - 1)
        if 'air' in groups and ambience is not False:
            self.warm_air(index, groups)
        elif self.index is not None and (not 0 < index - self.index <= 8 or pose.flags & BRANCH
                                         or self.level_renderer.measured and ambience is True):
            self.level_renderer.restart_ambience()
        if self.level_renderer.cavern_program:
            if visit != self.visit:
                self.cut_drawing = None
                if self.index != index - 1 or pose.flags & BRANCH:
                    self.restore_underlay(visit, drawing)
                    self.cut_drawing = drawing
            elif self.cut_drawing is not None and drawing != self.cut_drawing:
                # Falling floors can expose a different part of a previous room.
                self.restore_underlay(visit, drawing)
                self.cut_drawing = drawing
        frame = self.paint(pose, groups, drawing, ambience=ambience)
        if 'air' in groups and self.cave_ambience_enabled:
            self.air_cache.remember(index, self.level_renderer, self.level_map)
        self.visit, self.index = visit, index
        return frame

    def rooftop_air(self, environment, feet):
        """Use displayed poses and floor depths. Recorded guards have no live motion or AI."""
        from pop2.rooftop_ambience import RooftopEvents

        room, renderer = self.room_id, self.level_renderer
        # Timing usually starts just after the escape. Let the flock clear
        # the window during those recorded inputs, without running a controller.
        if (not renderer.measured and room == self.level_map.start_room and renderer.rooftop_world is None
                and not self.opening.active and self.part.opening):
            for tick in range(1, len(self.part.opening)):
                renderer.advance_ambience(room, self.level_map, events=RooftopEvents('fall', tick))

        guards, steps = [], []
        # Full + story continues beyond the last recording packet. The
        # guards on the dock have already been watching for several ticks.
        stops = {x: key for key, x in getattr(renderer.ambience, 'watch_ticks', ())}
        for slot, guard in enumerate(self.combat.guards):
            x = guard.state.target_x
            guards.append((x, floor_y(guard.row)))
            # The fixed stops identify the three watchers across a change in draw order.
            watching = (room == SHIP_ROOM and environment.dock_stance(guard)
                        and (x, guard.sag) in DOCK_GUARD_POSITIONS)
            guard.step_key = stops.get(x, x) if watching else -1 - slot
            if guard.state.actor_type == 2 and 0 <= x < ROOM_WIDTH:
                steps.append(environment.drawn_step(guard, guard.step_key, room, None, watching))

        def draw_guard(layer, guard, bounds):
            if guard.step_key >= 0:
                return environment.draw_dock_guard(layer, guard, bounds, guard.step_key)
            return None

        environment.draw_ambient_guard = draw_guard
        left, top, right, bottom = self.player_bounds()
        events = RooftopEvents('fall' if self.opening.active else 'done', self.opening.tick,
                               ((left + right) / 2, (top + bottom) / 2),
                               environment.plaster_contact(self.terrain_motion.row, left, top),
                               tuple(guards), steps=tuple(steps))
        renderer.advance_ambience(room, self.level_map, feet, events=events)

    def measured_air(self, environment, groups):
        from pop2.ghost_air import before, grit_mask, join, ledge_chips, watchers

        renderer = self.level_renderer
        tick = renderer.align_air(groups)
        renderer.wings = None
        if 'ruins_air' in groups and 6 <= self.part.number <= 9:
            renderer.wings = groups.get('wings', ())
            _, _, desert = groups['ruins_air'][0]
            if renderer.ambience is not None and renderer.effect_tick != tick:
                grit_mask(renderer.ambience, groups)
            if self.sand and desert and renderer.desert_wind is None:
                renderer.prepare_desert_wind(renderer.ambience_kind()[0])
        if self.game.harbor is not None:
            watchers(environment, groups)
        if 'outdoors' in groups and (self.game.harbor is not None or self.game.desert is not None):
            # Only the actual forced opening, never loop up to a file-supplied timestamp.
            if tick <= 24:
                for step in range(renderer.effect_tick + 1, tick):
                    prior = before(groups, step)
                    join(renderer, prior, step - 1)
                    self.advance_air(environment, prior)
            join(renderer, groups, max(0, tick - 1))
        if renderer.effect_tick != tick:
            renderer.effect_tick = tick - 1
            self.advance_air(environment, groups)
            if 3 <= self.part.number <= 9 and renderer.ambience is not None:
                ledge_chips(renderer.ambience, groups)
        if 'joined' in groups:
            join(renderer, groups, tick)

    def advance_air(self, environment, groups):
        """Use the same particle systems without touching the live world or its sound."""
        from pop2.cavern_ambience import Footing, Thud

        feet = Footing(*groups['footing'][0]) if 'footing' in groups else None
        if not self.recorded_ambience and feet is None:
            # With effects off, the recorder didn't collect foot contacts.
            # Use the displayed pose and terrain. A missing contact in a
            # recording with effects on (e.g. a ledge catch) is deliberate.
            feet = prince_footing(self)
        if self.game.harbor is not None and groups.get('flock'):
            from pop2.ghost_air import rooftop_events

            events = rooftop_events(self, environment, groups)
            self.level_renderer.advance_ambience(self.room_id, self.level_map, feet, events=events)
        elif self.game.harbor is not None:
            self.rooftop_air(environment, feet)
        elif self.game.desert is not None:
            self.level_renderer.advance_ambience(self.room_id, self.level_map, feet)
        elif self.game.caverns is not None and self.level_renderer.ambience_kind() is not None:
            # The palace also has a cavern bank, but no cave particles.
            environment.prince_footing = lambda: feet
            environment.thuds = lambda: [Thud(*t[:4], puffs()[t[4]], *t[5:]) for t in groups.get('thud', ())]
            environment.ambience_shakes = [(room, 'stamp' if stamp else 'bump', row)
                                           for room, stamp, row in groups.get('shake', ())]
            environment.advance_ambience()

    def paint(self, pose, groups, drawing, *, backdrop=False, ambience=None, warm=False):
        values = groups['player'][0]
        self.action, self.player_x, area, row, sag, flash, flags = values[9:]
        level = self.game.level
        heads = bool(flags & HEADS)
        if heads != self.heads:
            self.load_actor_colours(level, opponents=True, heads=heads)
            self.heads = heads
        self.sequence_state = state = actor(level.kind, values)
        self.terrain_motion = TerrainMotion(area, row, falling=bool(flags & FALLING))
        self.ledge_climbing, self.ledge_hanging = False, bool(flags & ON_LEDGE)
        self.sword_drawn = bool(flags & ARMED)
        self.loaded_sword_type = 2 if pose.flags & SECOND_SWORD else 1
        self.potion_colors = 'dos' if flags & DOS_INK else 'mac'
        self.recorded_ambience = bool(flags & AMBIENCE)
        enabled = self.recorded_ambience if ambience is None else ambience
        self.cave_ambience_enabled = enabled and not backdrop
        self.combat.show(groups, level.kind, pose, state, sag, flags)
        self.guard_art.select_room(self.combat.guards)
        self.scenery(groups, pose, drawing, warm=warm)
        self.palace_front_state = ((self.combat, pose.room), pose.world_frame, (), tuple(groups.get('marks', ())))
        environment = environment_for(self)
        # Sag and corrections were resolved by the original port on this
        # update. They do not require live actor support or collision tests.
        environment.draw_sag = lambda who: who.sag
        environment.drawn_player = lambda _: (state, None, None)
        if 'adjusted' in groups:
            action, x, y, height = groups['adjusted'][0]
            chosen = replace(state, action=action, target_x=x, current_y=y)
            sprite = None
            if flags & WALL_SLIP:
                from pop2.jump_descent import wall_slip_sprite

                sprite = wall_slip_sprite(state.action, self.player_sprite)
            environment.drawn_player = lambda _: (chosen, height, sprite)
        if self.cave_ambience_enabled:
            if 'air' in groups:
                self.measured_air(environment, groups)
            else:
                self.advance_air(environment, groups)
        if warm:
            self.level_renderer.prepare_ambient_layer(self.room_id)
            cave = self.level_renderer.drawn_ambience
            roof = self.level_renderer.rooftop_world
            if roof is not None and roof.window_room == self.room_id and roof.window.shards:
                # The window schedules its next glint while being drawn.
                roof.window.glint_pixels(roof.tick)
            if groups.get('firelight') and hasattr(cave, 'flickers'):
                for i, frame in groups['firelight']:
                    if i < len(cave.flickers) and frame < len(cave.air.torches[i].frames):
                        cave.advance_light(cave.air.torches[i], cave.flickers[i], frame)
            return
        frame, bounds, actors, _ = self.draw_playfield(environment)
        if self.comparing and not backdrop:
            # Keep the masks for a second pose that may change between two
            # primary samples. Do not advance this scene a second time.
            self.masks = ((self.room_cache[pose.room], self.level_map, bounds, actors)
                          if flash < 0 else None)
        if flash >= 0:
            from pop2.caverns import flash_viewport

            frame = flash_viewport(frame, flash, (0, 0, frame.width, frame.height))
        return frame
