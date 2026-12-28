"""The cave ambience made faster without changing a pixel of it.

The room reading was rewritten for speed: the stalactites, the smoothing of the
dark, the steady wall behind a flame, the palette search and the firelight are
each checked here against the way they were worked out before, and the rooms
next door are read ahead while the game waits for its next frame.
"""

import random
import time
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy
from PIL import Image, ImageFilter

from pop2.cavern_ambience import (
    AIR_LUMINANCE, HEIGHT, TIP_CLEARANCE, TIP_LENGTH, TIP_LUMINANCE, TIP_TAPER, TIP_WIDTH, WIDTH, Colours,
    analyze_room, majority, stalactite_tips, steady_wall,
)
from pop2.firelight import Relief, rock_height
from pop2.game_session import GameResources, GameSession
from pop2.paths import ASSET_DIR

CAVERNS_INSTALLED = (ASSET_DIR / 'caverns_level4.json').is_file()


def tips_as_before(shades):
    """stalactite_tips as it was: pixel by pixel."""
    def dark(x, y):
        return shades[y * WIDTH + x] < AIR_LUMINANCE

    found = []
    for x in range(TIP_WIDTH, WIDTH - TIP_WIDTH):
        for y in range(TIP_LENGTH, HEIGHT - TIP_CLEARANCE):
            if (shades[y * WIDTH + x] >= TIP_LUMINANCE and dark(x, y + 1)
                    and dark(x - TIP_WIDTH, y - 1) and dark(x + TIP_WIDTH, y - 1)
                    and dark(x - TIP_TAPER, y - TIP_LENGTH) and dark(x + TIP_TAPER, y - TIP_LENGTH)
                    and all(dark(x, below) for below in range(y + 1, y + TIP_CLEARANCE))):
                length = 0
                while length < y and not dark(x, y - length):
                    length += 1
                if length >= TIP_LENGTH:
                    found.append((x, y, length))
    return [tip for tip in found if not any(
        abs(other[0] - tip[0]) <= TIP_WIDTH and abs(other[1] - tip[1]) <= 2 * TIP_LENGTH
        and other[1] > tip[1] for other in found)]


def stalactite_field(seed):
    """Dark wall hung with thin bright spikes, some at the very edges of the rows."""
    rng = random.Random(seed)
    shades = bytearray(rng.randrange(0, AIR_LUMINANCE) for _ in range(WIDTH * HEIGHT))
    for _ in range(60):
        x = rng.choice((rng.randrange(WIDTH), rng.randrange(8), WIDTH - 1 - rng.randrange(8)))
        bottom = rng.randrange(TIP_LENGTH, HEIGHT - 1)
        for y in range(max(0, bottom - rng.randrange(4, 30)), bottom + 1):
            width = rng.randrange(1, 3) if y > bottom - 3 else rng.randrange(1, 6)
            for column in range(x - width // 2, x + width // 2 + 1):
                if 0 <= column < WIDTH:
                    shades[y * WIDTH + column] = rng.randrange(TIP_LUMINANCE - 4, 256)
    return bytes(shades)


def wall_as_before(frames, flame, unlit):
    wall = numpy.array(frames[0])
    codes = frames[..., 0].astype(numpy.int64) << 16 | frames[..., 1].astype(numpy.int64) << 8 | frames[..., 2]
    for row, column in numpy.argwhere((codes != codes[0]).any(axis=0) | flame.any(axis=0)):
        shows = codes[:, row, column][~flame[:, row, column]]
        if len(shows):
            colours, counts = numpy.unique(shows, return_counts=True)
            kept = int(colours[counts.argmax()])
            wall[row, column, :3] = kept >> 16, (kept >> 8) & 255, kept & 255
        else:
            wall[row, column] = unlit[row, column]
    return wall


class SameResultTests(unittest.TestCase):
    def test_stalactites_are_found_as_before(self):
        for seed in range(3):
            shades = stalactite_field(seed)
            expected = tips_as_before(shades)
            self.assertTrue(expected, seed)
            self.assertEqual(stalactite_tips(shades), expected, seed)

    def test_a_taper_past_the_edge_reads_the_next_row_as_before(self):
        shades = bytearray(bytes([10]) * (WIDTH * HEIGHT))
        # A spike at the right edge: its taper reads the start of the next row.
        for y in range(50, 71):
            shades[y * WIDTH + WIDTH - 5] = 150
        for value in (10, 150):
            shades[42 * WIDTH + WIDTH + 1] = value   # x + TIP_TAPER at y - TIP_LENGTH
            shades[43 * WIDTH + 1] = value
            self.assertEqual(stalactite_tips(bytes(shades)), tips_as_before(bytes(shades)), value)

    def test_the_dark_is_smoothed_as_the_median_filter_did(self):
        rng = numpy.random.default_rng(4)
        for height, width in ((HEIGHT, WIDTH), (9, 7), (5, 5), (3, 11)):
            picked = rng.random((height, width)) < rng.random()
            image = Image.fromarray(picked.astype(numpy.uint8) * 255, 'L')
            expected = numpy.asarray(image.filter(ImageFilter.MedianFilter(5))) > 0
            numpy.testing.assert_array_equal(majority(picked, 5), expected)

    def test_the_wall_behind_a_flame_is_the_same(self):
        rng = numpy.random.default_rng(7)
        for _ in range(5):
            # Few colours, so that two often show as often as each other.
            frames = rng.integers(0, 3, (9, 12, 10, 4), dtype=numpy.uint8) * 60
            flame = rng.random((9, 12, 10)) < 0.4
            flame[:, 0, 0] = True   # Behind the flame in every frame.
            unlit = rng.integers(0, 255, (12, 10, 4), dtype=numpy.uint8)
            numpy.testing.assert_array_equal(steady_wall(frames, flame, unlit),
                                             wall_as_before(frames, flame, unlit))

    def test_the_nearest_colour_is_the_same_ties_and_all(self):
        rng = numpy.random.default_rng(2)
        palette = {index: (*rng.integers(0, 256, 3), 255) for index in range(60)}
        palette[60] = palette[61] = (10, 10, 10, 255)
        palette.update({62: (0, 0, 0, 255), 63: (2, 0, 0, 255), 64: (0, 0, 2, 255)})
        colours = Colours(palette)
        values = numpy.concatenate((rng.integers(0, 256, (500, 3)), [[1, 0, 0], [1, 0, 1], [0, 0, 1]]))
        before = (((values[:, None, :] - colours.rgb[None, :, :]) * (2, 3, 2)) ** 2).sum(axis=2).argmin(axis=1)
        numpy.testing.assert_array_equal(colours.closest(values.astype(numpy.int32)), before)

    def test_the_whole_colour_cube_finds_the_same_colours_in_floats(self):
        # closest works in 32-bit floats for speed: every 5-bit colour must find what the
        # whole numbers found, ties included (equal colours, equal distances).
        rng = numpy.random.default_rng(5)
        palette = {index: (*rng.integers(0, 256, 3), 255) for index in range(200)}
        palette.update({200: (255, 255, 255, 255), 201: (0, 0, 0, 255), 202: (4, 4, 4, 255), 203: (12, 4, 4, 255)})
        colours = Colours(palette)
        levels = numpy.arange(32, dtype=numpy.int32) * 8 + 4
        cube = numpy.stack([axis.ravel() for axis in numpy.meshgrid(levels, levels, levels, indexing='ij')], axis=1)
        values = numpy.concatenate((cube, [[0, 0, 0], [255, 255, 255], [8, 4, 4], [255, 0, 255]]))
        among = colours.rgb.astype(numpy.int64)
        weights = numpy.array((4, 9, 4))
        whole = ((among ** 2 * weights).sum(axis=1) - 2 * (values.astype(numpy.int64) @ (among * weights).T)).argmin(axis=1)
        numpy.testing.assert_array_equal(colours.closest(values.astype(numpy.int32)), whole)

    def test_cells_of_flame_together_cast_the_light_each_casts_alone(self):
        rng = numpy.random.default_rng(3)
        relief = Relief(rock_height(rng.random((90, 110))).astype(numpy.float32))
        places = rng.random((19, 2)) * (110, 90)
        shares = rng.random(19)
        alone = sum(share * relief.light_from(x, y) for (x, y), share in zip(places, shares))
        numpy.testing.assert_array_equal(relief.flame(places, shares), alone)

    def test_a_room_without_torches_is_not_drawn_with_its_gates_up(self):
        art = Mock()
        art.background = Image.new('RGBA', (WIDTH, HEIGHT), (20, 10, 10, 255))
        art.foreground = Image.new('RGBA', (WIDTH, HEIGHT), (0, 0, 0, 0))
        terrain = Mock()
        terrain.tile.return_value = Mock(kind=0)
        palette = {index: (index, index, index, 255) for index in range(256)}
        raised = Mock()
        analyze_room({}, 0, art, terrain, palette, resources={}, shapes={}, raised=raised)
        raised.assert_not_called()


@unittest.skipUnless(CAVERNS_INSTALLED, 'Imported cavern resources required')
class ReadAheadTests(unittest.TestCase):
    def setUp(self):
        from pop2.cavern_state import CavernState
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file
        from pop2.terrain import LevelMap

        level = LevelDefinition.read(load_resource_file('Prince.rsrc'), 4)
        self.renderer = LevelRenderer(level, preload_room=False)
        self.world = CavernState()
        program = self.renderer.cavern_program
        self.world.configure_entry(program.get('entry_exit'))
        self.world.configure_torches(program.get('torches', {}))
        self.world.configure_lava(program.get('lava'))
        self.terrain = LevelMap(level.data)

    def read_ahead_fully(self, room):
        steps = 0
        while self.renderer.read_ambience_ahead(room, self.world, self.terrain):
            steps += 1
            self.assertLess(steps, 40)
        return steps

    def test_a_room_read_ahead_is_what_walking_in_reads(self):
        from pop2.cavern_ambience import room_air

        renderer = self.renderer
        renderer.enter_room(16, self.world)
        renderer.advance_ambience(16, self.terrain)
        self.assertGreater(self.read_ahead_fully(16), 0)
        self.assertTrue(renderer.ambience_ahead)
        for near, (seen, ahead) in tuple(renderer.ambience_ahead.items()):
            renderer.enter_room(near, self.world)
            # The room drawn ahead is the one shown, not drawn a second time.
            self.assertIs(renderer.rooms[near], renderer.cavern_frames[seen[0]])
            fresh = room_air(4, near, renderer.rooms[near], self.terrain, renderer.room_with_gates_up(near))
            renderer.advance_ambience(near, self.terrain)
            self.assertIs(renderer.ambience_air[near], ahead, near)
            self.assertEqual(ahead.open, fresh.open)
            self.assertEqual(ahead.covered, fresh.covered)
            self.assertEqual(ahead.drips, fresh.drips)
            self.assertEqual(ahead.flames, fresh.flames)
            self.assertEqual(len(ahead.torches), len(fresh.torches))
            for one, other in zip(ahead.torches, fresh.torches):
                numpy.testing.assert_array_equal(one.wall, other.wall)
                numpy.testing.assert_array_equal(one.light.falloff, other.light.falloff)
                numpy.testing.assert_array_equal(one.lit_air, other.lit_air)
            for one, other in zip(ahead.pool_glows, fresh.pool_glows):
                numpy.testing.assert_array_equal(one.falloff, other.falloff)

    def test_a_room_that_changed_since_is_read_again(self):
        renderer = self.renderer
        renderer.enter_room(16, self.world)
        renderer.advance_ambience(16, self.terrain)
        self.read_ahead_fully(16)
        near = next(iter(renderer.ambience_ahead))
        seen, ahead = renderer.ambience_ahead[near]
        # As if a tile of it had changed since it was read.
        renderer.ambience_ahead[near] = ((seen[0], (99,) + seen[1][1:]), ahead)
        renderer.enter_room(near, self.world)
        renderer.advance_ambience(near, self.terrain)
        self.assertIsNot(renderer.ambience_air[near], ahead)
        self.assertNotIn(near, renderer.ambience_ahead)

    def test_only_rooms_next_door_and_each_once(self):
        renderer = self.renderer
        renderer.enter_room(16, self.world)
        renderer.advance_ambience(16, self.terrain)
        self.read_ahead_fully(16)
        doors = {self.terrain.neighbor(16, way) for way in ('left', 'right', 'up', 'down')} - {None}
        self.assertTrue(set(renderer.ambience_ahead) <= doors)
        self.assertFalse(renderer.read_ambience_ahead(16, self.world, self.terrain))


@unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file() and CAVERNS_INSTALLED, 'Imported game resources required')
class NextDoorEntryTests(unittest.TestCase):
    """Walking into the room next door costs no more than a frame without the ambience."""

    def setUp(self):
        from pop2.scene_prototype import ScenePrototype

        original_tk = tk.Tk

        def hidden_root():
            root = original_tk()
            root.withdraw()
            return root

        with patch('pop2.window_controls.tk.Tk', hidden_root):
            self.scene = ScenePrototype()
        self.scene.root.after_cancel(self.scene.animation_after_id)
        self.scene.animation_after_id = None
        self.scene.schedule_next_animation = lambda: None
        self.scene.combat.rng = random.Random(1)
        self.addCleanup(self.scene.root.destroy)
        self.now = 1000.0

    def frame_ms(self):
        self.now += 0.101
        with patch('pop2.scene_prototype.time.perf_counter', return_value=self.now):
            start = time.perf_counter_ns()
            self.scene.advance_animation()
            return (time.perf_counter_ns() - start) / 1e6

    def test_spare_time_reads_the_rooms_next_door(self):
        from pop2.scene_prototype import ANIMATION_INTERVAL_MS

        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(4)
        if scene.opening is not None:
            scene.opening.active = False
        self.frame_ms()
        terrain, renderer = scene.level_map, scene.level_renderer
        rooms = sorted(renderer.supported_rooms())
        entries = []
        for room in rooms[:12]:
            scene.jump_to_room(room, 1, 200, 1)
            self.frame_ms()
            # The spare time of a few frames.
            scene.next_animation_at = time.perf_counter() + 1
            for _ in range(8):
                scene.use_spare_time()
            near = next((terrain.neighbor(room, way) for way in ('left', 'right', 'up', 'down')
                         if terrain.neighbor(room, way) in renderer.ambience_ahead), None)
            if near is None:
                continue
            scene.jump_to_room(near, 1, 200, 1)
            entries.append(self.frame_ms())
        self.assertGreater(len(entries), 5)
        entries.sort()
        self.assertLess(entries[len(entries) // 2], ANIMATION_INTERVAL_MS / 2, entries)

    def test_a_temple_room_next_door_is_drawn_before_he_walks_in(self):
        """Levels the ambience does not read, and any level with it off, drew a room
        when he walked in (15 to 40 ms of that frame; 2026-12-10)."""
        from pop2.level_rendering import LevelRenderer

        scene = self.scene
        for number, ambience in ((12, True), (5, False)):
            with self.subTest(level=number):
                scene.cave_ambience_enabled = ambience
                scene.load_level(number)
                terrain, renderer = scene.level_map, scene.level_renderer
                scene.next_animation_at = time.perf_counter() + 1
                with patch.object(scene, 'ready_next_level') as ready:
                    while not ready.called:
                        scene.use_spare_time()
                near = [terrain.neighbor(scene.room_id, way) for way in ('left', 'right', 'up', 'down')]
                near = [room for room in near if room in renderer.supported_rooms_cache()]
                self.assertTrue(near)
                self.assertEqual(renderer.drawn_ahead, set(near))
                with patch.object(LevelRenderer, 'built_room', side_effect=AssertionError('Drawn on entry')):
                    scene.jump_to_room(near[0], 1, 200, 1)

    def test_only_spare_time_offers_the_next_music_bank_and_skips_a_soundtrack_update(self):
        scene = self.scene
        scene.load_level(2)
        read = Mock()
        next_renderer = SimpleNamespace(level=SimpleNamespace(kind=3))
        with patch.object(scene, 'audio', SimpleNamespace(read_music_ahead=read)), \
                patch.object(scene, 'next_level', SimpleNamespace(renderer=next_renderer), create=True), \
                patch.object(scene.level_renderer, 'read_beach_ahead', return_value=True):
            scene.next_animation_at = time.perf_counter()
            scene.use_spare_time()
            scene.next_animation_at = time.perf_counter() + 1
            with patch.object(scene, 'dos_preparation', object()):
                scene.use_spare_time()
            read.assert_not_called()
            scene.use_spare_time()
            read.assert_called_once_with(3)

    def test_no_reading_without_spare_time(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(4)
        scene.next_animation_at = time.perf_counter() + 0.01
        with patch.object(scene.level_renderer, 'read_ambience_ahead') as read:
            scene.use_spare_time()
        read.assert_not_called()
        scene.next_animation_at = time.perf_counter() + 1
        with patch.object(scene.level_renderer, 'read_ambience_ahead') as read:
            scene.use_spare_time()
        read.assert_called_once()
        # 45 ms left is time for a step of 30 (2026-12-10: at 50, a frame of more than
        # 33 ms left none, and the next level was never readied).
        scene.next_animation_at = time.perf_counter() + 0.045
        with patch.object(scene.level_renderer, 'read_ambience_ahead') as read:
            scene.use_spare_time()
        read.assert_called_once()

    def test_rooms_next_door_are_read_only_with_the_ambience_on(self):
        scene = self.scene
        scene.load_level(4)
        scene.next_animation_at = time.perf_counter() + 1
        scene.cave_ambience_enabled = False
        with patch.object(scene.level_renderer, 'read_ambience_ahead') as read, \
                patch.object(scene, 'ready_next_level') as ready:
            # Without it the rooms next door are only drawn, then the next level readied.
            for _ in range(5):
                scene.use_spare_time()
        read.assert_not_called()
        self.assertTrue(scene.level_renderer.drawn_ahead)
        ready.assert_called()
        with patch.object(scene.root, 'after_idle', return_value='id') as idle:
            scene.schedule_spare_work()
            scene.schedule_spare_work()
        idle.assert_called_once()

    def ready_level_three(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(2)
        if scene.opening is not None:
            scene.opening.active = False
        self.frame_ms()
        # The beach's two other rooms, then level three, each in steps of no more than
        # about 30 ms (2026-12-10: 40 to 70 ms steps held up frames and keys): forty
        # frames are not four seconds of the beach.
        for _ in range(40):
            scene.next_animation_at = time.perf_counter() + 1
            scene.use_spare_time()
        self.assertTrue(scene.next_level.done)
        return scene.next_level.renderer

    def test_the_first_cave_level_is_ready_before_the_prince_walks_in(self):
        from pop2.cavern_ambience import room_air
        from pop2.level_rendering import LevelRenderer

        scene = self.scene
        prepared = self.ready_level_three()
        self.assertIsNotNone(prepared)
        built = []
        original = LevelRenderer.built_room

        def build(renderer, key):
            built.append(key)
            return original(renderer, key)

        with patch.object(LevelRenderer, 'built_room', build):
            scene.load_level(3)
            self.frame_ms()
            self.frame_ms()
        self.assertIs(scene.level_renderer, prepared)
        self.assertIs(prepared.level, scene.game.level)
        # Nothing drawn again: the start room and the door's first frames were ready.
        self.assertEqual(built, [])
        room = scene.room_id
        air = prepared.ambience_air[room]
        fresh = room_air(3, room, prepared.rooms[room], scene.level_map, prepared.room_with_gates_up(room))
        self.assertEqual((air.open, air.covered, air.drips, air.flames),
                         (fresh.open, fresh.covered, fresh.drips, fresh.flames))
        for one, other in zip(air.torches, fresh.torches, strict=True):
            numpy.testing.assert_array_equal(one.light.falloff, other.light.falloff)

    def test_another_level_is_built_as_before(self):
        scene = self.scene
        prepared = self.ready_level_three()
        scene.load_level(5)
        self.assertIsNot(scene.level_renderer, prepared)

def assert_same(test, one, other, where='air'):
    """one and other hold the same values, field by field, array by array."""
    from dataclasses import fields, is_dataclass

    if isinstance(one, numpy.ndarray) or isinstance(other, numpy.ndarray):
        numpy.testing.assert_array_equal(one, other, err_msg=where)
    elif isinstance(one, Image.Image):
        test.assertEqual((one.mode, one.size, one.tobytes()), (other.mode, other.size, other.tobytes()), where)
    elif is_dataclass(one) and not isinstance(one, type):
        test.assertIs(type(one), type(other), where)
        for item in fields(one):
            assert_same(test, getattr(one, item.name), getattr(other, item.name), f'{where}.{item.name}')
    elif isinstance(one, (tuple, list)):
        test.assertEqual(len(one), len(other), where)
        for index, (left, right) in enumerate(zip(one, other)):
            assert_same(test, left, right, f'{where}[{index}]')
    elif isinstance(one, dict):
        test.assertEqual(set(one), set(other), where)
        for key in one:
            assert_same(test, one[key], other[key], f'{where}[{key!r}]')
    elif hasattr(one, '__dict__') and not callable(one):
        assert_same(test, vars(one), vars(other), where)
    else:
        test.assertEqual(one, other, where)


@unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file() and CAVERNS_INSTALLED, 'Imported game resources required')
class ReadingInPartsTests(unittest.TestCase):
    """A room's reading done a part at a time in the frames' spare time is the reading
    done at once. The user, 2026-12-10: the game hitched while it readied the next
    level; a step of 40 to 70 ms held up the frame and the keys."""

    def parts(self, reading):
        count = 0
        while True:
            try:
                next(reading)
            except StopIteration as done:
                return count, done.value
            count += 1

    def test_a_cave_room_is_read_a_pool_and_a_torch_at_a_time(self):
        from pop2.cavern_ambience import lava_liquid, reading_room_air, room_air, room_torches
        from pop2.caverns import room_assets
        from pop2.level_rendering import LevelRenderer

        # Level four's room four has a torch over lava.
        game = GameSession.load(GameResources.load(), 4, True)
        renderer = LevelRenderer(game.level, preload_room=False)
        program, _resources, palette, _shapes = room_assets(4, 4)
        self.assertTrue(room_torches(program, 4) and lava_liquid(program, 4, palette))
        art = renderer.room(4)
        parts, air = self.parts(reading_room_air(4, 4, art, game.level_map))
        # The pool's glow, the torch traced, its light past the gates: each a part.
        self.assertGreaterEqual(parts, 3)
        assert_same(self, air, room_air(4, 4, art, game.level_map))

    def test_a_beach_room_is_read_in_parts_as_at_once(self):
        from pop2.beach_ambience import beach_air, reading_beach_air
        from pop2.level_rendering import LevelRenderer

        game = GameSession.load(GameResources.load(), 2, True)
        renderer = LevelRenderer(game.level, preload_room=False)
        for room in (0, 1, 2):
            art, scene = renderer.room(room), renderer.desert_rooms[room]
            parts, air = self.parts(reading_beach_air(2, room, art, scene=scene))
            self.assertGreaterEqual(parts, 3)
            assert_same(self, air, beach_air(2, room, art, scene=scene), f'room {room}')

    def test_readying_a_cave_level_draws_only_what_it_will_show(self):
        # The renderer drew the start room as it was made, without the level's state:
        # not the drawing the level asks for, 15 to 40 ms of a step for nothing.
        from pop2.level_preparation import NextLevel
        from pop2.level_rendering import LevelRenderer

        built = []
        original = LevelRenderer.built_room

        def build(renderer, key):
            built.append(key)
            return original(renderer, key)

        prepared = NextLevel(GameResources.load(), 3, ambience=lambda: True)
        with patch.object(LevelRenderer, 'built_room', build):
            while prepared.step():
                pass
        renderer = prepared.renderer
        self.assertTrue(built)
        self.assertNotIn(renderer.room_key(renderer.level.start_room), built)
        self.assertTrue(all(key in renderer.cavern_frames for key in built), built)

    def test_readying_level_five_reads_the_skeletons_sword_art(self):
        # A skeleton's first sword pose read level three's exports then (about 20 ms).
        from pop2.caverns import _cavern_assets
        from pop2.level_preparation import NextLevel

        _cavern_assets.cache_clear()
        prepared = NextLevel(GameResources.load(), 5, ambience=lambda: False)
        while prepared.step():
            pass
        with patch('pop2.caverns.json.loads', side_effect=AssertionError('Read when the sword is drawn')):
            from pop2.caverns import cavern_assets

            cavern_assets(3)
            cavern_assets(5)

    def test_the_desert_wind_is_readied_a_room_and_a_few_ticks_at_a_time(self):
        from pop2.level_rendering import LevelRenderer
        from pop2.ruins_ambience import DESERT_ROOMS, ruins_air

        level = GameSession.load(GameResources.load(), 9, True).level
        whole = LevelRenderer(level)
        whole.prepare_desert_wind(ruins_air)
        renderer = LevelRenderer(level)
        steps = 0
        while renderer.desert_wind is None:
            renderer.prepare_desert_wind(ruins_air, incremental=True)
            steps += 1
            self.assertLess(steps, 40)
        # Each desert room drawn and read apart, then the wind in more than one step
        # (each step had been a room drawn and read at once, up to 47 ms).
        self.assertGreaterEqual(steps, 2 * len(DESERT_ROOMS) + 2)
        for room in DESERT_ROOMS:
            assert_same(self, whole.ambience_air[room], renderer.ambience_air[room])
        self.assertEqual((whole.desert_wind.tick, whole.desert_wind.width),
                         (renderer.desert_wind.tick, renderer.desert_wind.width))
        self.assertIsNone(renderer.desert_reading)


DESERT_INSTALLED = (ASSET_DIR / 'Desert.rsrc').is_file()


@unittest.skipUnless(
    CAVERNS_INSTALLED and all((ASSET_DIR / name).is_file()
                              for name in ('Prince.rsrc', 'Ruins.rsrc', 'ruins_level7.json')),
    'Imported cavern and ruins resources required',
)
class AmbienceRestartTests(unittest.TestCase):
    setUp = NextDoorEntryTests.setUp
    frame_ms = NextDoorEntryTests.frame_ms

    def test_repeated_alt_r_clears_the_entrance_door_effects(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        restart = SimpleNamespace(keysym='r', char='r', state=0x20000)
        for level, effect in ((4, 'clouds'), (7, 'trickles')):
            with self.subTest(level=level):
                scene.load_level(level)
                scene.audio = None
                renderer = scene.level_renderer
                room = scene.room_id
                for _ in range(3):
                    self.frame_ms()
                    current = renderer.ambience
                    self.assertEqual(current.tick, 1)
                    self.assertFalse(getattr(current, effect))
                    current.rng.seed(77)
                    self.frame_ms()
                    self.assertTrue(scene.game.caverns.plates.shut)
                    self.assertTrue(getattr(current, effect))
                    if level == 7:
                        for _ in range(4):
                            self.frame_ms()
                        self.assertTrue(any(trickle.grains for trickle in current.trickles))

                    for _ in range(2):
                        world = scene.game.caverns
                        self.assertEqual(scene.dev_key_press(restart), 'break')
                        scene.dev_key_release(restart)
                        self.assertIsNot(scene.game.caverns, world)
                        self.assertEqual(scene.room_id, room)
                        self.assertTrue(renderer.ambience is None, 'The previous effects survived the restart')
                        self.assertTrue(renderer.drawn_ambience is None, 'The restart rendered old particles')
                        self.assertIs(renderer.ambience_air[room], current.air)


@unittest.skipUnless(DESERT_INSTALLED, 'Imported desert resources required')
class BeachSeamTests(unittest.TestCase):
    """The beach's ambience shows no seam: not while he gets up after a restart, not on
    walking into its other rooms, not on the first frame of the level."""

    setUp = NextDoorEntryTests.setUp
    frame_ms = NextDoorEntryTests.frame_ms

    def opening_gulls(self):
        scene = self.scene
        world = scene.level_renderer.beach_world
        self.assertIsNotNone(world)
        self.assertEqual(world.tick, 0)
        here = world.rooms[scene.room_id]
        pixels = world.gulls.pixels(here.air, here.origin)
        self.assertTrue(pixels)
        xs, ys, colours = pixels[0]
        frame = numpy.asarray(scene.screenshot_viewport.convert('RGB'))[:, 1:]
        numpy.testing.assert_array_equal(frame[ys, xs], colours)
        return tuple(zip(xs, ys))

    def drawn(self):
        """Whether the ambience changes the frame drawn for the room he is in now."""
        scene, renderer = self.scene, self.scene.level_renderer
        art = renderer.rooms[scene.room_id]
        frame = Image.alpha_composite(art.background, art.foreground)
        return renderer.ambient_layer(frame, scene.room_id).tobytes() != frame.tobytes()

    def test_a_restart_takes_it_back_to_the_levels_start_with_no_gap(self):
        # The user, 2026-12-02: going on after he died made him look immortal; a new try
        # goes back in time, the effects too. And none of it may be off a moment.
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(2)
        opening = self.opening_gulls()
        self.frame_ms()
        renderer = scene.level_renderer
        first = renderer.beach_world
        began = (first.breeze.way, first.breeze.next, first.perched.until, first.rooms[scene.room_id].crabs.crabs[0].home)
        for _ in range(12):
            self.frame_ms()
        scene.jump_to_room(2, 1, 200, 1)
        for _ in range(12):
            self.frame_ms()
        scene.restart_level()
        # The frame the restart draws already shows the room he wakes in.
        self.assertTrue(scene.game.entry_active)
        self.assertEqual(self.opening_gulls(), opening)
        self.assertTrue(self.drawn())
        world = renderer.beach_world
        self.assertIsNot(world, first)
        self.assertEqual((world.breeze.way, world.breeze.next, world.perched.until,
                          world.rooms[scene.room_id].crabs.crabs[0].home), began)
        ticks = []
        while scene.game.entry_active:
            self.frame_ms()
            ticks.append(renderer.beach_world.tick)
            self.assertEqual(renderer.ambience.room, scene.room_id)
            self.assertTrue(self.drawn())
        # One tick of the new beach each frame, from its start.
        self.assertIs(renderer.beach_world, world)
        self.assertEqual(ticks, list(range(ticks[0], ticks[0] + len(ticks))))
        self.assertLessEqual(ticks[0], 2)

    def test_the_resting_gull_flies_over_him_to_wood_nearer_than_he_is(self):
        # The user, 2026-12-02: it flew in behind him to land on the big log in front of him.
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(2)
        scene.jump_to_room(2, 1, 200, 1)
        for _ in range(4):
            self.frame_ms()
        world = scene.level_renderer.beach_world
        origin = world.origin(2)
        left, top, right, bottom = scene.player_bounds()
        shown = {}
        for base in (364, 200):     # the big log's base, below his floor; wood behind him
            gull = world.perched
            gull.perch = (origin + 470, 190, base)
            gull.state, gull.born, gull.flight, gull.facing = 'coming', world.tick, 100000, 1
            gull.start = gull.x, gull.y = (origin + (left + right) / 2, (top + bottom) / 2)
            self.frame_ms()
            frame = numpy.asarray(scene.screenshot_viewport.convert('RGB'))[:, 1:]
            xs, ys, colours = gull.pixels(world.tick, origin)[0]
            shown[base] = (frame[ys, xs] == colours).all(axis=1).mean()
        self.assertEqual(shown[364], 1.0)
        self.assertLess(shown[200], 0.9)

    def test_reading_neighbours_first_keeps_the_opening_gulls_over_the_prince(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(2)
        opening = self.opening_gulls()
        renderer = scene.level_renderer
        renderer.restart_ambience()
        while renderer.read_beach_ahead(scene.room_id):
            pass
        self.assertEqual(set(renderer.ambience_air), {0, 1, 2})
        scene.render()
        self.assertEqual(self.opening_gulls(), opening)
        # Once the world exists, the prepared rooms join the same flight.
        while renderer.read_beach_ahead(scene.room_id):
            pass
        self.assertEqual(set(renderer.beach_world.rooms), {0, 1, 2})
        self.assertEqual(self.opening_gulls(), opening)

    def test_its_other_rooms_are_ready_before_he_walks_in(self):
        from pop2.scene_prototype import ANIMATION_INTERVAL_MS

        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(2)
        for _ in range(10):
            self.frame_ms()
        # Each room drawn, read in four or five parts and joined to the beach.
        for _ in range(16):
            scene.next_animation_at = time.perf_counter() + 1
            scene.use_spare_time()
        renderer = scene.level_renderer
        self.assertEqual(set(renderer.beach_world.rooms), {0, 1, 2})
        scene.jump_to_room(2, 1, 200, 1)
        self.assertLess(self.frame_ms(), ANIMATION_INTERVAL_MS / 2)
        self.assertTrue(self.drawn())

    def test_its_rooms_are_drawn_ahead_even_without_the_ambience(self):
        scene = self.scene
        scene.cave_ambience_enabled = False
        scene.load_level(2)
        self.frame_ms()
        for _ in range(4):
            scene.next_animation_at = time.perf_counter() + 1
            scene.use_spare_time()
        renderer = scene.level_renderer
        self.assertEqual(set(renderer.rooms), {0, 1, 2})
        self.assertEqual(renderer.ambience_air, {})
        self.assertIsNone(renderer.beach_world)

    def test_level_two_is_ready_from_level_one(self):
        from pop2.level_preparation import NextLevel

        scene = self.scene
        scene.cave_ambience_enabled = True
        prepared = NextLevel(scene.resources, 2, scene.terrain_enabled, ambience=lambda: True)
        while prepared.step():
            pass
        renderer = prepared.renderer
        start = scene.resources.level(2).start_room
        self.assertIn(start, renderer.ambience_air)
        scene.next_level = prepared
        scene.load_level(2)
        self.assertIs(scene.level_renderer, renderer)
        # Its very first frame has the waves and the distant gulls.
        self.opening_gulls()
        self.assertTrue(self.drawn())



ROOFTOPS_INSTALLED = (ASSET_DIR / 'Prince.rsrc').is_file() and (ASSET_DIR / 'Rooftops.rsrc').is_file()


@unittest.skipUnless(ROOFTOPS_INSTALLED, 'Imported rooftop resources required')
class RooftopSeamTests(unittest.TestCase):
    """Level one's ambience (pop2.rooftop_ambience) shows no seam either: from the first
    frame of the window escape, walking into its other rooms, after a restart."""

    setUp = NextDoorEntryTests.setUp
    frame_ms = NextDoorEntryTests.frame_ms
    drawn = BeachSeamTests.drawn

    def test_the_first_frame_of_the_escape_has_the_doves(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        self.assertTrue(scene.opening.active)
        self.assertTrue(self.drawn())
        world = scene.level_renderer.rooftop_world
        self.assertTrue(any(bird.kind == 'dove' for bird in world.flock.birds))
        self.frame_ms()
        self.assertTrue(world.burst)

    def test_only_the_first_pose_has_glass_across_the_arm_and_vest(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)

        def highlights():
            picture = scene.screenshot_viewport
            return [picture.getpixel(point)[:3] for point in ((277, 80), (285, 69))]

        chips = [(116, 174, 255), (255, 255, 231)]
        self.assertEqual(highlights(), chips)
        # The drape hasn't lifted yet. Only the two chips in front of the
        # Prince change inside this part of the window.
        area = (273, 66, 287, 84)
        impact = numpy.asarray(scene.screenshot_viewport.crop(area))
        scene.cave_ambience_enabled = False
        scene.render()
        self.assertEqual(highlights(), [(220, 128, 48), (249, 18, 6)])
        native = numpy.asarray(scene.screenshot_viewport.crop(area))
        self.assertEqual(numpy.count_nonzero((impact != native).any(axis=2)), 40)
        scene.cave_ambience_enabled = True
        scene.render()
        self.assertEqual(highlights(), chips)
        self.frame_ms()
        self.assertNotEqual(highlights(), chips)
        scene.restart_level()
        self.assertEqual(highlights(), chips)

    def test_flying_glass_stays_in_view_until_it_clears_the_doves(self):
        from pop2.rooftop_ambience import LATTICE_BAR

        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        # A pane turns through the sky. The native clip loses it on 5
        # and 9. On 8 the rail used to cut across the flock instead.
        def wood_pixels(box):
            rgb = numpy.asarray(scene.screenshot_viewport.crop(box))[:, :, :3]
            return numpy.count_nonzero((rgb == LATTICE_BAR).all(axis=2))

        pane = {5: (325, 22, 355, 47), 8: (373, 78, 398, 104), 9: (390, 118, 417, 143)}
        for tick in range(1, 10):
            self.frame_ms()
            if tick in pane:
                self.assertGreater(wood_pixels(pane[tick]), 20, tick)
            if tick == 8:
                self.assertEqual(wood_pixels((460, 190, 494, 216)), 0)

    def test_the_hem_keeps_moving_after_the_prince_stands(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        window = scene.level_renderer.rooftop_world.window
        hems = []
        for tick in range(26):
            if tick == 1:
                # The free edge already clears the opening on the first update.
                self.assertEqual(scene.screenshot_viewport.getpixel((306, 91))[:3], (222, 214, 189))
            if tick >= 17:
                self.assertIsNone(window.guard)
                hems.append(scene.screenshot_viewport.crop((267, 85, 282, 105)).tobytes())
            self.frame_ms()
        self.assertEqual(scene.opening.tick, 20)
        self.assertEqual(len(set(hems)), len(hems))

    def test_glass_continues_after_the_source_frame_and_the_guard_waits_for_the_rise(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        world = scene.level_renderer.rooftop_world
        window = world.window
        for tick in range(44):
            self.assertEqual(world.tick, tick)
            self.assertEqual(scene.opening.tick, min(tick, 20))
            self.assertEqual(scene.opening.active, tick < 20)
            if tick <= 4:
                self.assertEqual(scene.opening.glass_frame, tick)
                self.assertIsNone(window.falling_pixels(tick))
            if tick == 5:
                self.assertIsNotNone(window.falling_pixels(tick))
            if tick < 26:
                self.assertIsNone(window.guard)
            self.frame_ms()
        self.assertEqual(window.guard, 'watch')
        self.assertIsNotNone(window.curtain_aside())

    def test_its_other_rooms_are_ready_before_he_walks_in(self):
        from pop2.scene_prototype import ANIMATION_INTERVAL_MS

        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        # The tower can hide the entire sky effect at entry. Use a skyline with
        # visible pixels in all three rooms so the first-frame check is meaningful.
        scene.level_renderer.rooftop_seed = 0
        scene.level_renderer.restart_ambience()
        scene.render()
        for _ in range(4):
            self.frame_ms()
        renderer = scene.level_renderer
        for _ in range(60):
            scene.next_animation_at = time.perf_counter() + 1
            scene.use_spare_time()
        world = renderer.rooftop_world
        self.assertEqual(set(world.rooms), set(world.layout))
        entries = []
        for room in (2, 0, 9):
            scene.jump_to_room(room, 1, 470, 0)
            entries.append(self.frame_ms())
            self.assertTrue(self.drawn())
        self.assertLess(sorted(entries)[1], ANIMATION_INTERVAL_MS / 2, entries)

    def test_a_restart_takes_it_back_to_the_levels_start(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        renderer = scene.level_renderer
        first = renderer.rooftop_world
        began = sorted((bird.kind, bird.x, bird.y) for bird in first.flock.birds)
        for _ in range(40):
            self.frame_ms()
        self.assertNotEqual(sorted((bird.kind, bird.x, bird.y) for bird in first.flock.birds), began)
        scene.restart_level()
        self.assertTrue(self.drawn())
        world = renderer.rooftop_world
        self.assertIsNot(world, first)
        self.assertEqual(world.dove_take, first.dove_take + 1)
        self.assertEqual(sorted((bird.kind, bird.x, bird.y) for bird in world.flock.birds
                                if bird.perch[0] == scene.room_id), [item for item in began])

    def test_new_game_in_level_one_replays_the_escape_without_the_previous_guard(self):
        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(1)
        renderer = scene.level_renderer
        for _ in range(44):
            self.frame_ms()
        first = renderer.rooftop_world
        self.assertEqual(first.window.guard, 'watch')
        scene.new_game()
        world = renderer.rooftop_world
        self.assertIsNot(world, first)
        self.assertEqual(world.tick, 0)
        self.assertFalse(world.burst)
        self.assertIsNone(world.window.guard)
        self.assertTrue(world.flock.birds)
        self.frame_ms()
        self.assertTrue(world.burst)
        self.assertNotEqual(world.takeoff, first.takeoff)

    def test_nothing_is_read_without_the_ambience(self):
        scene = self.scene
        scene.cave_ambience_enabled = False
        scene.load_level(1)
        for _ in range(4):
            self.frame_ms()
            scene.next_animation_at = time.perf_counter() + 1
            scene.use_spare_time()
        renderer = scene.level_renderer
        self.assertIsNone(renderer.rooftop_world)
        self.assertEqual(renderer.ambience_air, {})


@unittest.skipUnless(DESERT_INSTALLED, 'Imported desert resources required')
class QuicksandTests(unittest.TestCase):
    """With the ambience the quicksand churns up about him as the game sinks him, in
    place of the game's sprinkle; without it the game's own (the user, 2026-12-02: it was
    just a straight line with him going into it)."""

    setUp = NextDoorEntryTests.setUp
    frame_ms = NextDoorEntryTests.frame_ms

    def sink(self, ambience):
        from pop2.beach_ambience import SINK_SURFACE
        from pop2.desert import DesertScene
        from pop2.desert_state import Stone

        scene = self.scene
        scene.cave_ambience_enabled = ambience
        scene.load_level(2)
        self.frame_ms()
        scene.jump_to_room(0, x=278, facing=1)
        scene.game.desert.stones = [Stone(0, 0, 0) for _ in range(6)]
        sprinkles, bands, original = [], [], DesertScene.draw_sand

        def counted(art, frame, *rest):
            sprinkles.append(1)
            return original(art, frame, *rest)

        with patch.object(DesertScene, 'draw_sand', counted):
            for _ in range(30):
                self.frame_ms()
                frame = numpy.asarray(scene.screenshot_viewport.convert('RGB'))[:, 1:511]
                bands.append(frame[SINK_SURFACE - 6:SINK_SURFACE + 4, 180:320])
        self.assertTrue(scene.terrain_motion.dead)
        return len(sprinkles), bands

    def test_the_sand_churns_up_about_him_in_place_of_the_games_sprinkle(self):
        from pop2.beach_ambience import SINK_INKS

        sprinkles, plain = self.sink(False)
        self.assertGreater(sprinkles, 5)
        sprinkles, churned = self.sink(True)
        self.assertEqual(sprinkles, 0)
        inks = {SINK_INKS['lit'], SINK_INKS['deep']}
        shown = 0
        for game, ours in zip(plain, churned):
            changed = (game != ours).any(axis=2)
            colours = {tuple(int(v) for v in colour) for colour in ours[changed]}
            shown += changed.sum() >= 10 and inks <= colours
        # From the first frame he is in the sand to the hollow he leaves.
        self.assertGreater(shown, 20)


if __name__ == '__main__':
    unittest.main()
