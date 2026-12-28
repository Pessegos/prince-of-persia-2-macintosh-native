"""Per-level scenery caches, separate from gameplay and the window host."""

from dataclasses import replace
import random

from PIL import Image

from pop2.render_opening import (
    ROOF_DECORATIONS, build_opening_room, draw_harbor, rooftop_scene_data,
)
from pop2.stepwise import completed, take_step


# Environments drawn from the cave exports: caverns, ruins, temple and the tower.
CAVE_KINDS = (2, 3, 4, 6)


def room_kinds(terrain, room_id):
    """The kinds of a room's tiles: all that reading a room for the ambience takes from
    the level map."""
    return tuple(terrain.tile(room_id, column, row).kind for row in range(3) for column in range(10))


class LevelRenderer:
    def __init__(self, level, preload_room=True, retouch_caverns=True):
        if level.kind != 5 and level.number not in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14):
            raise ValueError(f"Level {level.number} scenery is not implemented (environment {level.kind})")
        self.level = level
        self.retouch_caverns = retouch_caverns
        self.rooms = {}
        self.desert_rooms = {}
        self.cavern_frames = {}
        self.cavern_display = None
        self.cavern_underlay = None
        self.cavern_scenery = None
        self.temple_plate_entry = None
        self.cavern_map = None
        # Rooms next door drawn ahead (draw_room_ahead), once each.
        self.drawn_ahead = set()
        # The beach and rooftops keep their opening seeds across restarts.
        self.beach_seed = None
        self.rooftop_seed = None
        self.rooftop_attempt = 0
        self.dove_take = 0
        self.ambience_air = {}
        # Rooms read before the Prince comes in: {room: ((drawing key, tiles), air)}.
        self.ambience_ahead = {}
        # A beach room being read ahead, a part at a time: (room, reading_beach_air).
        self.beach_reading = None
        self.restart_ambience()
        self.supported = None
        self.cavern_keys = {}
        if preload_room:
            self.room(level.start_room)

    @property
    def cavern_program(self):
        # Parsed on first use: menus build renderers for every level, and the
        # level-five export alone is about 25 MB of JSON.
        if self.level.kind not in (2, 3, 4, 6):
            return None
        from pop2.caverns import cavern_assets

        return cavern_assets(self.level.number)[0]

    def room(self, room_id, caverns=None):
        if not 0 <= room_id < 32:
            raise ValueError("Invalid scenery room")
        if self.level.kind in (2, 3, 4, 6):
            if caverns is not None:
                caverns.lava.enter_room(room_id,
                    self.cavern_program.get('lava', {}).get('rooms', {}).get(str(room_id), ()))
            key = self.room_key(room_id, caverns)
            self.cavern_keys[room_id] = key
            self.rooms[room_id] = self.cached_room(key)
            return self.rooms[room_id]
        if room_id not in self.rooms:
            if self.level.kind == 1:
                if room_id not in (0, 1, 2):
                    raise ValueError("Outside the desert shore")
                from pop2.desert import DesertScene
                from pop2.render_opening import load_resource_file

                scene = DesertScene.read(load_resource_file("Desert.rsrc"), room_id)
                self.desert_rooms[room_id] = scene
                self.rooms[room_id] = scene.room
            else:
                self.rooms[room_id] = build_opening_room(include_curtain=False, room_id=room_id,
                                                        level_resource_id=self.level.resource_id)
        return self.rooms[room_id]

    def room_key(self, room_id, caverns=None):
        """What a cave room's drawing depends on, as things stand. Only read."""
        from pop2.caverns import (
            cavern_pressure_signature,
            cavern_scene_signature,
            cavern_scythe_signature,
        )

        frame = caverns.entry_frame if caverns is not None else 0
        signature = (cavern_scene_signature(self.cavern_program, room_id, caverns)
                     if caverns is not None else '')
        pressure = cavern_pressure_signature(self.cavern_program, room_id, caverns) if caverns else ()
        plate_entry_phases = ()
        if self.temple_plate_entry is not None and self.temple_plate_entry[0] == room_id:
            entry_phases = self.temple_plate_entry[1]
            records = self.cavern_program.get('pressure_plates', {}).get('rooms', {}).get(str(room_id), ())
            if any(record['kind'] == 5 and entry_phase != phase
                   for record, entry_phase, phase in zip(records, entry_phases, pressure)):
                plate_entry_phases = entry_phases
        fallen = caverns.bridge.fallen() if caverns is not None else frozenset()
        wobble = frozenset(caverns.bridge.wobble.items()) if caverns is not None else frozenset()
        scythe = (cavern_scythe_signature(self.cavern_program, room_id, caverns)
                  if caverns is not None else ())
        entry = caverns.entry_room if caverns is not None else self.level.start_room
        alternate = caverns is not None and caverns.alternate_entry
        redrawn = frozenset(caverns.loose.redrawn) if caverns is not None else frozenset()
        return (room_id, frame if room_id == entry else 0, signature, pressure, fallen, scythe, wobble,
                alternate, plate_entry_phases, redrawn)

    def cached_room(self, key):
        """The cave room drawn for a key, built once."""
        if key not in self.cavern_frames:
            room_id, pressure, wobble, plate_entry_phases = key[0], key[3], key[6], key[8]
            # Retain loose-floor variants, not every historical gate
            # height, plank wobble or plate backdrop from a previous visit.
            for previous in tuple(self.cavern_frames):
                if previous[0] == room_id and (previous[3] != pressure or previous[6] or wobble
                                               or previous[8] != plate_entry_phases):
                    del self.cavern_frames[previous]
            self.cavern_frames[key] = self.built_room(key)
        return self.cavern_frames[key]

    def built_room(self, key):
        from pop2.caverns import cavern_room

        room_id, frame, signature, pressure, fallen, scythe, wobble, alternate, plate_entry_phases, redrawn = key
        return cavern_room(room_id, entry_frame=frame, animated=True, loose_key=signature, pressure_key=pressure,
                           retouched=self.retouch_caverns, level_number=self.level.number,
                           bridge_fallen=fallen, scythe_patch=scythe, bridge_wobble=wobble,
                           alternate_entry=alternate, plate_entry_phases=plate_entry_phases, redrawn=redrawn)

    def room_with_gates_up(self, room_id):
        """The room as it stands now, but with every gate raised."""
        key = self.cavern_keys.get(room_id)
        if key is None:
            return self.rooms[room_id]
        return self.gates_up_of(key, self.rooms[room_id])

    def gates_up_of(self, key, drawn):
        """drawn, the room as drawn for key, with every gate raised."""
        from pop2.caverns import cavern_gates_up

        pressure = cavern_gates_up(self.cavern_program, key[0], key[3])
        return drawn if pressure == key[3] else self.built_room((*key[:3], pressure, *key[4:]))

    def enter_room(self, room_id, caverns=None):
        display = self.cavern_display
        cut = display is None or display[0] != room_id
        if caverns is not None and display is not None and cut:
            # A room cut repaints crevices and loose floors from their full-room commands.
            caverns.loose.redrawn.clear()
        if self.level.kind == 2 and caverns is not None and cut:
            from pop2.caverns import cavern_pressure_signature

            self.temple_plate_entry = room_id, cavern_pressure_signature(self.cavern_program, room_id, caverns)
        room = self.room(room_id, caverns)
        if self.level.kind not in (2, 3, 4, 6):
            return room
        if display is not None and display[0] == room_id and display[1] is room:
            return display[2]
        if display is None or display[0] != room_id:
            # DoCleanCut (2:608c) repaints without erasing the scenery buffer.
            # Only pixels untouched by BOTH new layers retain the previous room.
            self.cavern_underlay = self.cavern_scenery
        if self.cavern_underlay is not None and room.retained_mask is not None:
            background = room.background.copy()
            background.paste(self.cavern_underlay, (0, 0), room.retained_mask)
            resolved = replace(room, background=background)
        else:
            resolved = room
        self.cavern_display = room_id, room, resolved
        self.cavern_scenery = Image.alpha_composite(resolved.background, resolved.foreground)
        return resolved

    def remember_scenery(self, frame):
        if self.level.kind in (2, 3, 4, 6):
            # Snapshot before actors/HUD; later drawing must not modify this image.
            self.cavern_scenery = frame.copy()

    def ambience_kind(self):
        """(how a room is read, the ambience made of what is read) for this level, or
        None when this level has no optional effects."""
        from pop2.beach_ambience import BEACH_LEVELS, beach_air
        from pop2.cavern_ambience import AMBIENCE_LEVELS, CavernAmbience, room_air
        from pop2.rooftop_ambience import ROOFTOP_LEVELS, rooftop_air
        from pop2.ruins_ambience import RUINS_LEVELS, RuinsAmbience, ruins_air

        if self.level.number in ROOFTOP_LEVELS:
            return rooftop_air, self.rooftop_room
        if self.level.number in AMBIENCE_LEVELS:
            return room_air, CavernAmbience
        if self.level.number in RUINS_LEVELS:
            return ruins_air, RuinsAmbience
        if self.level.number in BEACH_LEVELS:
            def read(number, room, art, terrain=None, raised=None):
                # Where the room's native animations draw, kept clear of the waves.
                return beach_air(number, room, art, terrain, raised, self.desert_rooms.get(room))
            return read, self.beach_room
        return None

    def beach_strip(self):
        """The rooms of the level's beach, left to right, or ()."""
        from pop2.beach_ambience import BEACH_STRIPS

        return BEACH_STRIPS.get(self.level.number, ())

    def beach_room(self, room_id, air):
        """A room of the beach, as he left it: its rooms are one place, whose effects keep
        going in the rooms he is not in and cross from one to the next."""
        from pop2.beach_ambience import BeachAmbience, BeachWorld

        strip = self.beach_strip()
        if room_id not in strip:
            return BeachAmbience(room_id, air)
        if self.beach_world is None:
            if self.beach_seed is None:
                self.beach_seed = random.Random().random()
            self.beach_world = BeachWorld(strip, random.Random(self.beach_seed))
        self.effect_joins.setdefault(room_id, self.beach_world.tick)
        if room_id not in self.beach_world.rooms and air.plants:
            # The pixels are static. Bend, direction and flutter deadlines
            # belong to this particular breeze, not to the cached reading.
            air = replace(air, plants=tuple(replace(plant) for plant in air.plants))
        return self.beach_world.enter(room_id, air)

    def rooftop_room(self, room_id, air):
        """A room of level one, as he left it: its rooms are one place (pop2.rooftop_ambience),
        whose birds, kites and clouds go on in the rooms he is not in."""
        from pop2.rooftop_ambience import RooftopWorld

        if self.rooftop_world is None:
            if self.rooftop_seed is None:
                self.rooftop_seed = self.effect_rng('rooftops').random()
            # Vary just the occasional running scuffs on a new attempt.
            self.rooftop_world = RooftopWorld(self.rooftop_layout(), random.Random(self.rooftop_seed),
                                               attempt=self.rooftop_attempt, dove_take=self.dove_take)
            self.rooftop_attempt += 1
        self.effect_joins.setdefault(room_id, self.rooftop_world.tick)
        return self.rooftop_world.enter(room_id, air)

    def rooftop_layout(self):
        """{room: (x, y)} of level one's rooms on its map, the start room at 0, 0."""
        from pop2.rooftop_ambience import level_layout

        terrain, _shapes, _pieces = rooftop_scene_data(self.level.resource_id)
        return level_layout(terrain, self.level.start_room, set(self.supported_rooms_cache()))

    def restart_ambience(self):
        """Reset the room and level effects while keeping the cached room readings."""
        # A visual clock independent of combat, the campaign and wall time.
        # The roof and beach have their own seeds that survive a retry.
        self.effect_seed = random.Random().getrandbits(64)
        self.effect_tick = 0
        self.effect_events = None
        self.effect_keys = {}
        self.effect_joins = {}
        self.effect_opening = []
        self.ambience = None
        self.ambience_input = None
        # Only an attempt that reached the window counts towards the
        # next flight. Room preparation and repeated resets consume none.
        if getattr(self, 'rooftop_world', None) is not None and self.rooftop_world.window_room is not None:
            self.dove_take += 1
        self.rooftop_world = None
        self.ship_frame = None
        self.drawn_ambience = None
        self.beach_world = None
        self.ruins_wind = None
        self.ruins_bats = None
        self.sky_bats = None
        self.horse_star_seen = False
        self.horse_star = None
        self.desert_wind = None
        self.desert_reading = None
        self.ambience_reading = None

    def advance_ambience(self, room_id, terrain, footing=None, thuds=(), shakes=(), *, water_contact=None, events=None):
        """Advance the optional effects once. RooftopEvents describes the window and ledge contacts."""
        from pop2.cavern_ambience import CavernAmbience
        from pop2.ruins_ambience import (
            DESERT_ROOMS, HORSE_ROOM, HORSE_STAR_DELAY_TICKS, WIDTH, RuinsAmbience, horse_shooting_star,
        )

        kind = self.ambience_kind()
        if kind is None:
            self.ambience = None
            return
        # Already-consumed, immutable drawing inputs. A replay must never
        # drain the game's loose-floor or door events a second time.
        thuds, shakes = tuple(thuds), tuple(shakes)
        self.effect_tick += 1
        self.effect_events = events
        if events is not None:
            # The live window tracks a guard by its motion object. Only
            # relative identities may leave the renderer in a recording.
            self.effect_keys = {step.key: self.effect_keys.get(step.key, self.effect_tick * 32 + slot)
                                for slot, step in enumerate(events.steps)}
        if self.level.number in (1, 2) and self.effect_tick <= 24:
            # The window escape (20 ticks) and beach get-up (8) begin
            # before the first timed pose. Keep their drawing inputs only.
            self.effect_opening.append((footing, events, self.effect_keys))
        self.ambience_input = room_id, footing, thuds, shakes
        room_air, ambience = kind
        if self.level.number == 9 and room_id in DESERT_ROOMS and self.desert_wind is None:
            self.prepare_desert_wind(room_air)
        if self.desert_wind is not None:
            self.desert_wind.advance()
        if self.ambience is None or self.ambience.room != room_id:
            if self.ruins_wind is not None and self.ambience is not None and terrain is not None:
                # Each streak keeps blowing in its own room.
                self.ruins_wind.went(self.ambience.room, room_id, terrain.neighbor)
            if room_id not in self.ambience_air:
                ahead = self.ambience_ahead.pop(room_id, None)
                if ahead is not None and ahead[0] == (self.cavern_keys.get(room_id), room_kinds(terrain, room_id)):
                    # Read beforehand from this very drawing of the room.
                    self.ambience_air[room_id] = ahead[1]
                else:
                    art = self.rooms[room_id] if room_id in self.rooms else self.room(room_id)
                    self.ambience_air[room_id] = room_air(self.level.number, room_id, art, terrain,
                                                          lambda: self.room_with_gates_up(room_id))
            self.ambience = self.make_ambience(ambience, room_id)
            if isinstance(self.ambience, RuinsAmbience):
                self.ambience.join(self.level_bats(terrain))
                self.ambience.join_sky(self.level_sky(terrain))
                if room_id == HORSE_ROOM and self.horse_star is not None:
                    self.ambience.shooter = self.horse_star
            if isinstance(self.ambience, RuinsAmbience) and self.ambience.air.windy:
                self.attach_ruins_wind()
        if self.ruins_wind is not None:
            self.ruins_wind.open = isinstance(self.ambience, RuinsAmbience) and self.ambience.air.windy
            self.ruins_wind.advance()
        if self.ruins_bats is not None:
            self.ruins_bats.advance()
        if self.desert_wind is not None:
            # His feet on the desert's sand: kicked grains, prints, sand off his legs.
            desert = room_id in DESERT_ROOMS and self.ambience.air.desert
            on_sand = self.desert_wind.prince(footing if desert else None,
                                              DESERT_ROOMS.index(room_id) * WIDTH if desert else 0)
            # There it takes the place of the puffs of dust from his feet.
            self.ambience.on_sand = on_sand
        if isinstance(self.ambience, RuinsAmbience) and self.ambience.air.grit_floor is not None:
            self.ambience.grit_floor = self.rooms[room_id].grit_floor
        if isinstance(self.ambience, CavernAmbience):
            self.ambience.advance(terrain, footing, thuds, shakes, water_contact=water_contact)
        elif events is not None:
            self.ambience.advance(terrain, footing, thuds, shakes, events=events)
        else:
            self.ambience.advance(terrain, footing, thuds, shakes)
        if self.horse_star is not None:
            if room_id == HORSE_ROOM:
                self.horse_star = self.ambience.shooter
            elif not self.horse_star.advance():
                # The flight and its sparks can finish while the Prince is away.
                self.horse_star = None
        elif (self.level.number == 9 and room_id == HORSE_ROOM and not self.horse_star_seen
              and self.ambience.tick > HORSE_STAR_DELAY_TICKS):
            # The first tick in the room draws the entry frame.
            self.horse_star_seen = True
            self.horse_star = self.ambience.shooter = horse_shooting_star()

    def level_bats(self, terrain):
        from pop2.ruins_ambience import RuinsBats

        if self.ruins_bats is None:
            neighbour = terrain.neighbor if terrain is not None else (lambda room, side: None)
            self.ruins_bats = RuinsBats(self.known_air, neighbour)
        return self.ruins_bats

    def level_sky(self, terrain):
        from pop2.ruins_ambience import SkyBats

        if self.sky_bats is None:
            neighbour = terrain.neighbor if terrain is not None else (lambda room, side: None)
            self.sky_bats = SkyBats(self.known_air, neighbour, rng=self.effect_rng('sky'))
        return self.sky_bats

    def known_air(self, room_id):
        """A room's ambience reading, if it has been read: on a visit or ahead of one."""
        if room_id in self.ambience_air:
            return self.ambience_air[room_id]
        ahead = self.ambience_ahead.get(room_id)
        return ahead[1] if ahead is not None else None

    def effect_rng(self, effect):
        """A separate visual stream per effect, reproducible from this attempt."""
        return random.Random(f'{self.effect_seed}:{effect}')

    def make_ambience(self, make, room):
        from pop2.cavern_ambience import CavernAmbience
        from pop2.ruins_ambience import RuinsAmbience

        air = self.ambience_air[room]
        if make is CavernAmbience or make is RuinsAmbience:
            # A second visit should not start with the very same drops.
            tag = f'{room}:{self.effect_tick}'
            rng = self.effect_rng(f'room:{tag}')
            if make is RuinsAmbience:
                return make(room, air, rng=rng, bat_rng=self.effect_rng(f'roost:{tag}'))
            return make(room, air, rng=rng)
        return make(room, air)

    def attach_ruins_wind(self):
        from pop2.ruins_ambience import RuinsWind

        if self.ruins_wind is None:
            self.ruins_wind = RuinsWind(rng=self.effect_rng('wind'))
            self.ruins_wind.prime()
        self.ambience.wind = self.ruins_wind

    def prepare_desert_wind(self, room_air, *, incremental=False):
        """Read the painted desert scenery, then start wind over the whole strip:
        at once, or (incremental) one step of it, as reading_desert_wind has them."""
        if self.desert_reading is None:
            self.desert_reading = self.reading_desert_wind(room_air)
        if incremental:
            finished, _ = take_step(self.desert_reading)
        else:
            completed(self.desert_reading)
            finished = True
        if finished:
            self.desert_reading = None

    def reading_desert_wind(self, room_air):
        """Each desert room drawn, then read, then the wind started over the strip a
        few ticks at a time: in the spare time before the frames, each step had been a
        room drawn and read at once or the whole wind started (up to 47 ms)."""
        from pop2.ruins_ambience import DESERT_ROOMS, DesertWind, Dunes

        for room in DESERT_ROOMS:
            if room not in self.ambience_air:
                art = self.rooms.get(room)
                if art is None:
                    art = self.room(room)
                    yield
                if room not in self.ambience_air:  # Unless he walked in meanwhile.
                    self.ambience_air[room] = room_air(9, room, art)
                    yield
        dunes = Dunes.join([self.ambience_air[room].dunes for room in DESERT_ROOMS])
        wind = DesertWind(dunes, rng=self.effect_rng('sand'))
        yield from wind.priming()
        self.desert_wind = wind

    def read_ambience_ahead(self, room_id, caverns, terrain):
        """Read one room next to this one that the ambience has not read yet, while the
        game waits for its next frame, so that walking in does not stall the frame.

        What is read is kept with the drawing and the tiles it was read from: a room
        that has changed by the time the Prince comes in is read again then, as it was
        before there was any reading ahead.
        It goes a step at a time, each call doing one: drawing the room, drawing it
        with its gates up when it has torches, then reading it (in the caves a part at
        a time). Returns whether a step was taken."""
        from pop2.cavern_ambience import room_torches

        kind = self.ambience_kind()
        if kind is None or self.level.kind not in CAVE_KINDS:
            return False
        room_air = kind[0]
        if self.level.number == 9 and self.desert_wind is None:
            self.prepare_desert_wind(room_air, incremental=True)
            return True
        reading = self.ambience_reading
        if reading is not None and reading[0] in self.ambience_air:
            reading = None  # The Prince went in first.
        if reading is None:
            reading = self.ambience_reading = self.room_to_read(room_id, caverns, terrain)
            if reading is None:
                return False
        near, seen, steps = reading
        key = seen[0]
        if 'drawn' not in steps:
            steps['drawn'] = self.cached_room(key)
            return True
        if 'raised' not in steps and room_torches(self.cavern_program, near):
            steps['raised'] = self.gates_up_of(key, steps['drawn'])
            return True
        from pop2.cavern_ambience import AMBIENCE_LEVELS, reading_room_air

        if self.level.number in AMBIENCE_LEVELS:
            # The reading itself a part at a time too: a torch or a lava pool is 25 ms.
            if 'reading' not in steps:
                steps['reading'] = reading_room_air(self.level.number, near, steps['drawn'], terrain,
                                                    steps.get('raised'))
            finished, air = take_step(steps['reading'])
            if not finished:
                return True
        else:
            air = room_air(self.level.number, near, steps['drawn'], terrain, steps.get('raised'))
        self.ambience_reading = None
        self.ambience_ahead[near] = seen, air
        return True

    def read_beach_ahead(self, room_id, ambience=True):
        """Ready one room of the beach the Prince is not in, nearest first, a step at a
        time while the game waits for its next frame: its drawing, then (with the
        ambience on) its reading, a part at a time, then it joins the beach, so that
        walking in stalls no frame and its waves are already going when he comes.
        Returns whether a step was taken."""
        strip = self.beach_strip()
        if room_id not in strip:
            return False
        here = strip.index(room_id)
        for near in sorted((room for room in strip if room != room_id), key=lambda room: abs(strip.index(room) - here)):
            if near not in self.rooms:
                self.room(near)
                return True
            if not ambience:
                continue
            if near not in self.ambience_air:
                air = self.read_beach_part(near)
                if air is not None:
                    self.ambience_air[near] = air
                return True
            # The first room to join gets the opening flight. Read ahead
            # freely, but let the Prince's own room start the beach.
            if self.beach_world is not None and near not in self.beach_world.rooms:
                self.beach_room(near, self.ambience_air[near])
                return True
        return False

    def read_beach_part(self, room):
        """One part of reading a beach room (pop2.beach_ambience.reading_beach_air), the
        same reading the ambience makes on walking in: its air once read, else None."""
        from pop2.beach_ambience import reading_beach_air

        if self.beach_reading is None or self.beach_reading[0] != room:
            self.beach_reading = room, reading_beach_air(self.level.number, room, self.rooms[room],
                                                         scene=self.desert_rooms.get(room))
        finished, air = take_step(self.beach_reading[1])
        if finished:
            self.beach_reading = None
        return air

    def room_to_read(self, room_id, caverns, terrain):
        """(room, (drawing key, tiles), {}) of a room next door to read ahead, or None."""
        rooms = set(self.supported_rooms_cache())
        for direction in ('left', 'right', 'up', 'down'):
            near = terrain.neighbor(room_id, direction)
            # Once each: a room whose gates keep moving would be read again every frame.
            if near is None or near not in rooms or near in self.ambience_air or near in self.ambience_ahead:
                continue
            # Walking in repaints the room whole, so no crevice keeps a redraw then.
            key = (*self.room_key(near, caverns)[:-1], frozenset())
            return near, (key, room_kinds(terrain, near)), {}
        return None

    def draw_room_ahead(self, room_id, caverns, terrain):
        """Draw one room next door that is not drawn yet, while the game waits for its
        next frame: with the ambience off, and in the levels it does not read (the
        temple, the tower), walking in drew it then, 15 to 40 ms of that frame (more
        with its lava). Once each: a room whose gates keep moving would be drawn again
        every frame; one that has changed by the time he comes in is drawn again then,
        as it always was. Returns whether a room was drawn."""
        if self.level.kind not in CAVE_KINDS:
            return False
        rooms = set(self.supported_rooms_cache())
        for direction in ('left', 'right', 'up', 'down'):
            near = terrain.neighbor(room_id, direction)
            if near is None or near not in rooms or near in self.drawn_ahead:
                continue
            self.drawn_ahead.add(near)
            # Walking in repaints the room whole, so no crevice keeps a redraw then.
            key = (*self.room_key(near, caverns)[:-1], frozenset())
            if key in self.cavern_frames:
                continue
            self.cached_room(key)
            return True
        return False

    def supported_rooms_cache(self):
        if self.supported is None:
            self.supported = tuple(self.supported_rooms())
        return self.supported

    def prepare_ambient_layer(self, room_id):
        """Room entry and gate visibility also matter between two displayed frames."""
        from pop2.ruins_ambience import OPENING_CLIFF, RuinsAmbience, ruins_air

        if (self.level.number, room_id) == OPENING_CLIFF and self.ambience is None:
            # The first playable frame follows the carpet's painted cliff directly.
            if room_id not in self.ambience_air:
                self.ambience_air[room_id] = ruins_air(self.level.number, room_id, self.rooms[room_id])
            self.ambience = self.make_ambience(RuinsAmbience, room_id)
            self.attach_ruins_wind()
        if self.ambience is None and room_id in self.beach_strip():
            # A direct start has no room reading prepared by level one.
            if room_id not in self.ambience_air:
                read, _ = self.ambience_kind()
                self.ambience_air[room_id] = read(self.level.number, room_id, self.rooms[room_id])
            self.ambience = self.beach_room(room_id, self.ambience_air[room_id])
        rooftops = self.ambience_kind() if self.level.kind == 5 else None
        if rooftops is not None and (self.rooftop_world is None or room_id not in self.rooftop_world.rooms):
            # Level one's first frame (or a restart's): the room read now.
            if room_id not in self.ambience_air:
                self.ambience_air[room_id] = rooftops[0](self.level.number, room_id, self.rooms[room_id])
            self.rooftop_room(room_id, self.ambience_air[room_id])
        ambience = self.ambience
        world = self.beach_world or self.rooftop_world
        if world is not None and (ambience is None or ambience.room != room_id):
            # The beach (and level one) keeps every room it has read: the frame a restart
            # draws, before the tick that moves the ambience to his room, shows that room
            # as it is.
            ambience = world.rooms.get(room_id, ambience)
        self.drawn_ambience = None
        if ambience is not None and ambience.room == room_id:
            ambience.see_gates(self.rooms[room_id])
            if self.rooftop_world is not None:
                ambience.ship_frame = self.ship_frame
            self.drawn_ambience = ambience

    def ambient_layer(self, frame, room_id):
        """Drawn after remember_scenery: a room cut keeps the scenery of the
        previous room in places, and must not keep a mote or a drop with it."""
        self.prepare_ambient_layer(room_id)
        if self.drawn_ambience is not None:
            frame = self.draw_ambience(frame)
        if self.level.number == 9:
            from pop2.ruins_ambience import DESERT_ROOMS, WIDTH, ruins_air

            if room_id in DESERT_ROOMS:
                if self.desert_wind is None:
                    self.prepare_desert_wind(ruins_air)
                origin = DESERT_ROOMS.index(room_id) * WIDTH
                self.desert_wind.put_sand(frame.load(), self.ambience_air[room_id], origin)
        return frame

    def draw_ambience(self, frame):
        return self.drawn_ambience.draw(frame)

    def beach_over_actors(self, frame, room_id, player_bounds=None):
        """What the beach's ambience drew this frame that is nearer than the Prince, drawn
        again over the characters."""
        drawn = self.drawn_ambience
        if drawn is None or drawn.room != room_id or self.beach_world is None:
            return frame
        return drawn.over_actors(frame, player_bounds)

    def rooftop_over_actors(self, frame, room_id, player_bounds=None):
        """What level one's ambience drew this frame that is nearer than the Prince (the
        birds on a rail in front of him), drawn again over the characters."""
        drawn = self.drawn_ambience
        if drawn is None or drawn.room != room_id or self.rooftop_world is None:
            return frame
        return drawn.over_actors(frame, player_bounds)

    def draw_window(self, frame, room_id, opening, sprites):
        """Draw the optional escape, then hand the hanging cloth to the wind and guard."""
        from pop2.render_opening import draw_opening_curtain
        from pop2.rooftop_ambience import CURTAIN_EDIT_BOX, curtain_edits, escape_curtain_tick

        world = self.rooftop_world
        ambience = world.rooms.get(room_id) if world is not None else None
        index = opening.curtain_frame
        tick = escape_curtain_tick(opening, world.window if world is not None else None)
        edit = curtain_edits().get(tick) if tick is not None else None
        if edit is not None:
            ink, changed = edit
            cloth = frame.crop(CURTAIN_EDIT_BOX)
            cloth.paste(ink, (0, 0), ink)
            draw_opening_curtain(frame, sprites, index)
            frame.paste(cloth, CURTAIN_EDIT_BOX, changed)
        else:
            resting = None
            if ambience is not None:
                frame = ambience.draw_guard(frame)
                resting = ambience.curtain(index, sprites[index])
            draw_opening_curtain(frame, sprites, index, resting=resting)
        return frame

    def read_rooftops_ahead(self, room_id):
        """Read one room of level one the Prince is not in, nearest first, a step at a
        time while the game waits for its next frame: its drawing, its reading, then it
        joins the rooftops, so that its birds are there when he comes in. Returns whether
        a step was taken."""
        kind = self.ambience_kind() if self.level.kind == 5 else None
        if kind is None or self.rooftop_world is None:
            return False
        layout = self.rooftop_world.layout
        here = layout.get(room_id, (0, 0))
        for near in sorted((room for room in layout if room != room_id),
                           key=lambda room: (abs(layout[room][0] - here[0]) + abs(layout[room][1] - here[1]), room)):
            if near not in self.rooms:
                self.room(near)
                return True
            if near not in self.ambience_air:
                self.ambience_air[near] = kind[0](self.level.number, near, self.rooms[near])
                return True
            if near not in self.rooftop_world.rooms:
                self.rooftop_room(near, self.ambience_air[near])
                return True
        return False

    def beach_takes_the_sinking(self, room_id):
        """Whether the beach's ambience draws the quicksand about him in this room this
        frame, in place of the game's sprinkle of sand."""
        drawn = self.drawn_ambience
        return (drawn is not None and drawn.room == room_id and self.beach_world is not None
                and getattr(drawn, 'takes_the_sinking', False))

    def animated_layer(self, frame, room_id, harbor, front=False, frame_number=0, desert=None, caverns=None,
                       falling=None, *, potion_colors='mac'):
        """The room's moving scenery behind (or, with ``front``, over) the characters.

        ``falling``, when a list, receives each falling slab as (MOB type, X,
        bottom, layer): the pixels its drawing changed, which the characters
        it is sorted after (pop2.object_order) are covered with again.
        """
        if self.level.kind == 6 and caverns is not None:
            # The final tower's flasks (native rooms 7, 8 and 10, and room
            # 3's drops) are front commands like the caverns' own; the static
            # room leaves their library-1 commands out.
            # Its moving scenery (pop2.final_scenery) has images in both.
            from pop2.terrain import LevelMap
            from pop2.caverns import draw_cavern_flasks, draw_final_scenery

            if self.cavern_map is None:
                self.cavern_map = LevelMap(self.level.data)
            if not front:
                return draw_final_scenery(frame, room_id, caverns, level_number=self.level.number,
                                          terrain=self.cavern_map)
            frame = draw_cavern_flasks(frame, room_id, caverns, self.cavern_map,
                                       level_number=self.level.number, potion_colors=potion_colors)
            return draw_final_scenery(frame, room_id, caverns, level_number=self.level.number,
                                      front=True, terrain=self.cavern_map)
        if self.level.kind in (2, 3, 4) and caverns is not None:
            from pop2.terrain import LevelMap
            from pop2.caverns import (
                draw_cavern_torches, draw_cavern_falling, draw_cavern_lava, draw_cavern_darts,
                draw_cavern_flasks, draw_cavern_spikes, draw_bridge_planks, draw_sword_items,
            )

            if self.cavern_map is None:
                self.cavern_map = LevelMap(self.level.data)
            if front:
                # Flask bodies and particles belong in front of actors.
                frame = draw_cavern_flasks(frame, room_id, caverns, self.cavern_map,
                                           level_number=self.level.number, potion_colors=potion_colors)
                if self.level.kind == 4:
                    # The sword item is a front-layer command (6:14ce, tile 22).
                    frame = draw_sword_items(frame, room_id, caverns, self.cavern_map,
                                             level_number=self.level.number)
                return draw_cavern_spikes(frame, room_id, caverns, self.cavern_map, front=True,
                                           level_number=self.level.number)
            occlusion = self.room(room_id, caverns).torch_occlusion if self.level.kind == 2 else None
            frame = draw_cavern_torches(frame, room_id, caverns, level_number=self.level.number,
                                       occlusion=occlusion)
            frame = draw_cavern_lava(frame, room_id, caverns, level_number=self.level.number)
            frame = draw_cavern_darts(frame, room_id, caverns, level_number=self.level.number)
            frame = draw_cavern_spikes(frame, room_id, caverns, self.cavern_map,
                                        level_number=self.level.number)
            frame = draw_bridge_planks(frame, room_id, caverns, level_number=self.level.number)
            if falling is None or not caverns.loose.falling:
                return draw_cavern_falling(frame, room_id, caverns, self.level.data,
                                           self.room(room_id, caverns), level_number=self.level.number)
            before, drawn = frame.copy(), []
            frame = draw_cavern_falling(frame, room_id, caverns, self.level.data,
                                        self.room(room_id, caverns), level_number=self.level.number,
                                        drawn=drawn)
            falling.extend(falling_layers(before, frame, drawn))
            return frame
        if room_id in self.desert_rooms:
            return self.desert_rooms[room_id].draw(frame, frame_number, desert, front)
        if harbor is None:
            return frame
        if not front:
            # Forget the previous frame even when ambient effects were
            # just switched off and ambient_layer will not run this time.
            self.drawn_ambience = None
            self.ship_frame = harbor.ship_frame
        drawn = self.drawn_ambience
        wash, reflections, ripples = (), (), ()
        if front and self.rooftop_world and drawn and drawn.room == room_id and drawn.sea is not None:
            from pop2.harbor_water import entry_ripples

            ripples = entry_ripples(room_id, harbor.water)
            wash = drawn.near_wash
            reflections = drawn.sea.reflections(drawn.world.tick, near=True)
        return draw_harbor(frame, room_id, harbor, front=front, level_resource_id=self.level.resource_id,
                           near_wash=wash, near_reflections=reflections, ripples=ripples)

    def supported_rooms(self):
        if self.level.kind == 1:
            return [0, 1, 2]
        if self.level.kind in (2, 3, 4, 6):
            from pop2.development_map import room_positions
            from pop2.terrain import LevelMap

            return sorted(room_positions(LevelMap(self.level.data)))
        scenery_map, _shapes, _pieces = rooftop_scene_data(self.level.resource_id)
        supported_kinds = {0, 1, 20, 47, 48, 49}
        rooms = []
        for room_id in range(32):
            if not any(scenery_map.tile(room_id, column, row).kind == 1
                       for row in range(3) for column in range(10)):
                continue
            tiles = [scenery_map.tile(room_id, column, row)
                     for row in range(-1, 4) for column in range(-1, 10)]
            if any(tile.room is not None and (tile.kind not in supported_kinds
                   or ((tile.foreground >> 8) & 15) > len(ROOF_DECORATIONS)) for tile in tiles):
                continue
            rooms.append(room_id)
        return rooms

    def screen_entries(self):
        if self.level.kind == 1:
            return {"Room 1": 1, "Room 2": 0, "Room 3": 2}
        if self.level.kind in (2, 3, 4, 6):
            return {f"Room {room + 1}": room for room in self.supported_rooms()
                    if not (self.level.number == 14 and room == 10)}
        terrain, _shapes, _pieces = rooftop_scene_data(self.level.resource_id)
        available = set(self.supported_rooms())
        route = []
        room = self.level.start_room
        while room in available and room not in route:
            route.append(room)
            left = terrain.neighbor(room, "left")
            room = left if left in available else terrain.neighbor(room, "down")
        entries = {f"Room {index + 1}": room for index, room in enumerate(route)}
        secret = terrain.neighbor(self.level.start_room, "right")
        if secret in available and secret not in route:
            entries[f"Room {len(entries) + 1}"] = secret
        return entries


def falling_layers(before, after, drawn):
    """(MOB type, X, bottom, layer) for each drawn slab: ``after``'s pixels
    inside the slab's pieces that its drawing changed, transparent elsewhere."""
    from PIL import Image, ImageChops

    layers = []
    for mob_type, x, y, area in drawn:
        box = (max(0, area[0]), max(0, area[1]), min(after.width, area[2]), min(after.height, area[3]))
        if box[0] >= box[2] or box[1] >= box[3]:
            continue
        changed = ImageChops.difference(before.crop(box), after.crop(box))
        red, green, blue, alpha = changed.split()
        mask = ImageChops.lighter(ImageChops.lighter(red, green), ImageChops.lighter(blue, alpha))
        mask = mask.point(lambda value: 255 if value else 0)
        if mask.getbbox() is None:
            continue
        layer = Image.new('RGBA', after.size)
        layer.paste(after.crop(box), box[:2], mask)
        layers.append((mob_type, x, y, layer))
    return layers
