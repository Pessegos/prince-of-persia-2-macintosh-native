"""The open pier occasionally gets a gull or a leaping fish."""

import unittest
from unittest.mock import patch

import numpy

from pop2 import harbor_wildlife as wildlife
from pop2.paths import ASSET_DIR


class WildlifeTests(unittest.TestCase):
    def test_repainting_and_skipping_ticks_keep_the_same_flight_and_jumps(self):
        pier = wildlife.PierWildlife(0.5, 0)
        start = wildlife.PERIOD - pier.phase
        seen = []
        for tick in range(start, start + wildlife.PERIOD):
            pixels = list(pier.pixels(tick))
            if pixels:
                rows = [y for _, y, _ in pixels]
                self.assertTrue(max(rows) < 125 or min(rows) > 250)
                seen.append(tick)
        self.assertLess(len(seen), wildlife.PERIOD // 2)
        again = wildlife.PierWildlife(0.5, 0)
        for tick in reversed(seen):
            self.assertEqual(list(pier.pixels(tick)), list(again.pixels(tick)))
        self.assertGreater(len({wildlife.PierWildlife(0.5, i).phase for i in range(10)}), 1)
        for stop in (wildlife.FLIGHT, *(t + 28 for t in wildlife.LEAPS)):
            self.assertFalse(list(pier.pixels(start + stop)))

    def test_the_first_crossing_catches_a_wingbeat_without_moving_the_fish(self):
        for tick in range(wildlife.PERIOD):
            pier = wildlife.PierWildlife(0.5, 0)
            before = [list(pier.pixels(t)) for t in range(tick, tick + 44)]
            pier.arrive(tick, from_market=True)
            birds = []
            for frame, old in enumerate(before):
                points = list(pier.pixels(tick + frame))
                self.assertEqual([p for p in points if p[1] >= 125], [p for p in old if p[1] >= 125])
                bird = [(x, y) for x, y, _ in points if y < 125]
                self.assertTrue(any(0 <= x < 510 for x, y in bird))
                birds.append(max(y for x, y in bird) - min(y for x, y in bird))
            self.assertGreaterEqual(max(birds), 11)  # wings fully raised
            self.assertLessEqual(min(birds), 5)       # swept through level

    def test_a_direct_start_keeps_the_original_timing(self):
        pier = wildlife.PierWildlife(0.5, 1)
        before = [list(pier.pixels(t)) for t in range(wildlife.PERIOD)]
        pier.arrive(1, from_market=False)
        pier.arrive(34, from_market=True)
        self.assertEqual(before, [list(pier.pixels(t)) for t in range(wildlife.PERIOD)])

    def test_the_fish_turns_then_leaves_a_ring_where_it_went_under(self):
        for direction in (-1, 1):
            def frame(t):
                return list(wildlife.leap(t, 251, 315, direction))

            top = [min(y for _, y, _ in frame(t)) for t in range(13)]
            self.assertEqual(top.index(min(top)), 6)
            self.assertGreater(top[0], top[3])
            self.assertLess(top[9], top[12])
            self.assertTrue(any(ink == wildlife.SCALES[5] for _, _, ink in frame(6)))
            self.assertFalse(any(ink in wildlife.SCALES for _, _, ink in frame(13)))
            self.assertLess(min(y for _, y, _ in frame(15)), 311)
            entry = 251 + 30 * direction
            for t in (16, 23):
                xs = [x for x, _, _ in frame(t)]
                self.assertLess(min(xs), entry)
                self.assertGreater(max(xs), entry)
            self.assertFalse(frame(28))


@unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in ('Rooftops.rsrc', 'Prince.rsrc')),
                     'Imported rooftop resources required')
class PierTests(unittest.TestCase):
    def test_preloading_and_reentry_do_not_start_the_flight(self):
        from pop2.render_opening import build_opening_room
        from pop2.rooftop_ambience import RooftopWorld, rooftop_air

        world = RooftopWorld({14: (510, 0), 15: (0, 0)})
        for room in (14, 15):
            world.enter(room, rooftop_air(1, room, build_opening_room(room_id=room)))
        pier = world.rooms[15].wildlife
        for _ in range(10):
            world.advance(14, None)
        self.assertIsNone(pier.gull_phase)
        world.advance(15, None)
        self.assertIsNotNone(pier.gull_phase)
        return_view = list(pier.pixels(world.tick + 4))
        for room in (14, 14, 14, 15):
            world.advance(room, None)
        self.assertEqual(list(pier.pixels(world.tick)), return_view)

    def test_the_lowest_flight_clears_the_cliffs_and_the_fish_misses_the_posts(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        for room in (14, 18, 15):
            still = renderer.room(room).flattened()
            renderer.ambient_layer(still, room)
            drawn = renderer.drawn_ambience
            self.assertEqual(drawn.wildlife is not None, room == 15)

        for age in range(wildlife.FLIGHT):
            for x, y, _ in wildlife.flight(age, 49):
                if 0 <= x < still.width:
                    self.assertTrue(drawn.harbor_sky_mask[y, x], (x, y))
        for centre in (195, 309):
            for surface in (303, 330):
                for direction in (-1, 1):
                    for age in range(28):
                        for x, y, _ in wildlife.leap(age, centre, surface, direction):
                            self.assertTrue(drawn.sea.allowed[y, x], (x, y))

        for age in (85, wildlife.LEAPS[0] + 6, wildlife.LEAPS[1] + 17):
            drawn.world.tick = wildlife.PERIOD - drawn.wildlife.phase + age
            visible = renderer.ambient_layer(still, 15)
            with patch.object(drawn, 'wildlife', None):
                base = renderer.ambient_layer(still, 15)
            self.assertEqual(visible, renderer.ambient_layer(still, 15))
            y, x = numpy.nonzero(numpy.any(numpy.asarray(base) != numpy.asarray(visible), axis=2))
            self.assertGreater(len(y), 0)
            mask = drawn.harbor_sky_mask if age < wildlife.FLIGHT else drawn.sea.allowed
            self.assertTrue(mask[y, x].all())
        self.assertEqual(still, renderer.room(15).flattened())
