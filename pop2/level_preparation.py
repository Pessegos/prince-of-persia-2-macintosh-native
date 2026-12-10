"""The next cave level (or the beach), readied a step at a time while the game waits
for frames.

Walking into the caves for the first time (level 2's last screen into level 3)
stalled for about a quarter of a second. The new level's scenery was built three
times over (the start room, then each of the first two frames of its entrance
door) and its first room was read for the ambience, all within the first two
frames. Most of that can be done beforehand, in the spare time of the level
before.

A rehearsal session of the next level is loaded and set up the way bind_level
sets up a real one. Only the drawings and readings of its start room are kept,
each under the exact key the real level asks for. The renderer is handed over
when that very level is loaded with the same entrance. Anything that does not
match is built again then, as it always was.

The beach (level two) is readied the same way from level one: the room the
Prince wakes in, drawn and (with the ambience on) read, so that its first frame
already has its waves.

Each step runs on the thread that draws the frames and hears the keys, so none
may be long. Measured on 2026-12-10 (python -m tools.spare_time_probe), a step
took 45 to 67 ms: the beach's reading and the caves' first renderer, mostly
shapes decoded a pixel at a time, the palette's tables in whole numbers and a
start room drawn without the level's state. A key pressed meanwhile waited as
long, and a step begun with 50 ms left ran past the next frame. With the shapes
decoded through a table, the tables in floats and the readings taken a part at a
time (pop2.stepwise), no step is above about 30 ms.
"""

from pop2.level_rendering import CAVE_KINDS, LevelRenderer, room_kinds

# The entrance door's first frames are drawn on the first frames of a level.
ENTRY_FRAMES_AHEAD = 3
# The levels whose cave artwork has touched-up pieces (pop2.cavern_retouch).
RETOUCHED_LEVELS = (3, 4, 5)
# The levels after the first caves with skeletons, whose swords use level three's
# exports (pop2.combat_art).
SKELETON_LEVELS = (4, 5)


class NextLevel:
    def __init__(self, resources, number, terrain_enabled=True, ruins_entry=1, ambience=lambda: False,
                 story_scene=None):
        self.resources, self.number = resources, number
        self.terrain_enabled, self.ruins_entry = terrain_enabled, ruins_entry
        self.ambience = ambience
        self.renderer = None
        # The story scene played in the level or on the way into it (level nine's ride
        # to the temple), read last, once its first room is ready.
        self.story_scene, self.story = story_scene, None
        self.done = False
        self._steps = self.steps()

    def step(self):
        """One step of readying. Returns whether a step was taken."""
        if self.done:
            return False
        try:
            next(self._steps)
        except StopIteration:
            self.done = True
        return True

    def take(self, number, terrain_enabled, ruins_entry, level):
        """The readied renderer, for this level as it is really loaded, or None."""
        if (self.renderer is None or (number, terrain_enabled, ruins_entry)
                != (self.number, self.terrain_enabled, self.ruins_entry)):
            return None
        renderer, self.renderer, self.done = self.renderer, None, True
        # The same level read again: the session's own definition is the one to keep.
        renderer.level = level
        renderer.cavern_map = None
        return renderer

    def steps(self):
        yield from self.level_steps()
        if self.story_scene is not None:
            from pop2.intro import reading_intro_assets

            yield
            self.story = yield from reading_intro_assets(self.story_scene)

    def level_steps(self):
        from pop2.game_session import GameSession

        game = GameSession.load(self.resources, self.number, self.terrain_enabled, ruins_entry=self.ruins_entry)
        if game.level.kind == 1:
            # The beach: the room he wakes in drawn and, with the ambience on, read (a
            # part at a time: the whole reading takes 40 to 70 ms).
            yield
            self.renderer = renderer = LevelRenderer(game.level)
            if self.ambience():
                yield
                room = game.level.start_room
                from pop2.beach_ambience import BEACH_LEVELS, reading_beach_air

                yield
                if self.number in BEACH_LEVELS:
                    renderer.ambience_air[room] = yield from reading_beach_air(
                        self.number, room, renderer.room(room), scene=renderer.desert_rooms.get(room))
                else:
                    renderer.ambience_air[room] = renderer.ambience_kind()[0](self.number, room, renderer.room(room))
            return
        if game.level.kind not in CAVE_KINDS or game.caverns is None:
            return
        yield
        # The exports first, then the caves' touched-up artwork (one picture, read once),
        # then the renderer. It does not draw the start room as it is first made: that
        # drawing, without the level's state, is not the one the level asks for, and
        # the room is drawn below as it is asked for, a frame of its door at a time.
        from pop2.caverns import cavern_assets, room_assets

        cavern_assets(self.number)
        yield
        if self.number in SKELETON_LEVELS:
            # A skeleton's sword poses draw with level three's exports (combat_art):
            # read on the first one otherwise, about 20 ms of that frame.
            cavern_assets(3)
            yield
        if self.number in RETOUCHED_LEVELS:
            from pop2.cavern_retouch import door_retouch_assets, retouch_assets

            retouch_assets(self.number)
            door_retouch_assets()
            yield
        renderer = LevelRenderer(game.level, preload_room=False)
        self.renderer = renderer
        # As bind_level sets up the world before entering the start room.
        caverns, program = game.caverns, renderer.cavern_program
        caverns.configure_level_entry(program, game)
        caverns.configure_torches(program.get('torches', {}))
        caverns.configure_lava(program.get('lava'))
        room = game.room_id
        key = renderer.room_key(room, caverns)
        keys = [key]
        if room == caverns.entry_room and caverns.entry_frames:
            last = min(len(caverns.entry_frames), caverns.entry_frame + ENTRY_FRAMES_AHEAD) - 1
            keys = [(key[0], frame, *key[2:]) for frame in range(caverns.entry_frame, last + 1)]
        for drawn_key in keys:
            renderer.cached_room(drawn_key)
            yield
        if not self.ambience():
            return
        # The ambience's modules only with the ambience on, in a step of their own: the
        # caves' alone takes about 25 ms to load.
        from pop2.cavern_ambience import AMBIENCE_LEVELS, colours_of, reading_room_air, room_torches
        from pop2.ruins_ambience import RUINS_LEVELS

        yield
        if self.number not in AMBIENCE_LEVELS:
            if self.number in RUINS_LEVELS:
                # The tables for the ruins' puffs of dust, one for each of the level's
                # palettes (levels six and eight have two).
                palettes = dict.fromkeys(tuple(sorted(room_assets(self.number, near)[2].items()))
                                         for near in renderer.supported_rooms_cache())
                for palette in palettes:
                    colours_of(palette)
                    yield
            return
        # The palette's tables, made once for the level.
        colours_of(tuple(sorted(room_assets(self.number, room)[2].items())))
        yield
        # The ambience first reads the room on the first tick, the door a frame on.
        key = keys[min(1, len(keys) - 1)]
        drawn = renderer.cached_room(key)
        raised = None
        if room_torches(program, room):
            raised = renderer.gates_up_of(key, drawn)
            yield
        # A part at a time: each torch and each lava pool is about 25 ms of it.
        air = yield from reading_room_air(self.number, room, drawn, game.level_map, raised)
        renderer.ambience_ahead[room] = (key, room_kinds(game.level_map, room)), air
