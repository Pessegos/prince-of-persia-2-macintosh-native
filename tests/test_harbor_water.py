"""Travelling water and pier wash are a switchable drawing, outside Harbor's rules."""

import unittest
from unittest.mock import patch

import numpy
from PIL import Image

from pop2.harbor import Harbor, WaterEntry
from pop2.harbor_water import (
    HarborWater, NEAR, SEA_INKS, WASH_INKS, crests, open_water, reflection_ripple,
    side_foam, swash, wake, wash, wave_field,
)
from pop2.paths import ASSET_DIR


class HarborWaterTests(unittest.TestCase):
    def test_market_rug_and_mountains_share_water_colours(self):
        canvas = numpy.full((365, 510, 3), SEA_INKS[0], dtype=numpy.uint8)
        mask = open_water(14, canvas)
        self.assertTrue(mask[168, 8] and mask[280, 5])
        self.assertFalse(mask[252, 328] or mask[255, 369] or mask[222, 4])
        self.assertFalse(open_water(15, canvas)[134, 497])

    def test_entry_rings_keep_actor_depth_and_expire_independently(self):
        from pop2.harbor_water import entry_ripples

        near = WaterEntry(15, 215, True, age=6)
        far = WaterEntry(15, 100, False, age=6)
        both = {0: far, 1: near, 2: WaterEntry(18, 30, False, age=6)}
        hits = list(entry_ripples(15, both))
        self.assertTrue(hits)
        self.assertEqual([(x + 115, y + 27, ink) for x, y, front, ink in hits if not front],
                         [(x, y, ink) for x, y, front, ink in hits if front])
        near.age, far.age = 20, 3
        self.assertFalse(list(entry_ripples(15, both)))
        far.age = 18
        last = list(entry_ripples(15, both))
        self.assertTrue(last)
        self.assertFalse(any(front for x, y, front, ink in last))
        self.assertLess(len(last), len(hits) // 2)
        self.assertEqual(last, list(entry_ripples(15, both)))

    def test_one_field_across_the_room_cut(self):
        left = tuple(wave_field(-4080, 510, 5))
        right = tuple(wave_field(-3570, 510, 5))
        for tick in (0, 18, 83, 201):
            a = [(x - 510, y, ink) for x, y, ink in crests(left, tick) if 490 <= x < 530]
            b = [(x, y, ink) for x, y, ink in crests(right, tick) if -20 <= x < 20]
            self.assertTrue(a)
            self.assertEqual(a, b)

    def test_reflections_vary_from_wave_to_wave_but_not_on_redraw(self):
        field = tuple(wave_field(-3570, 510, 5))
        cell = (field[0],)
        period = field[0][5]

        def cycle(start):
            return [tuple(crests(cell, start + tick)) for tick in range(period)]

        first = cycle(0)
        self.assertNotEqual(first, cycle(period))
        self.assertEqual(first, cycle(0))

    def test_foam_only_on_breakers_then_two_fading_patches(self):
        for power in (0, 1, 2):
            foam = [age for age in range(-12, 31)
                    if any(ink == WASH_INKS[-1] for x, y, ink in wash(age, power))]
            if power == 2:
                self.assertTrue(foam)
                self.assertTrue(all(0 < age < 8 for age in foam))
            else:
                self.assertFalse(foam)
        flecks = [x for x, y, ink in wash(9, 2) if ink in WASH_INKS[3:]]
        self.assertTrue(any(x < -14 for x in flecks))
        self.assertTrue(any(-14 <= x < 0 for x in flecks))

    def test_same_swell_can_break_on_one_post_only(self):
        def breakers(phase, near):
            return {tick for tick in range(435)
                    if any(ink == WASH_INKS[-1] for x, y, ink in swash(tick, phase, near))}

        rear, front = breakers(10, False), breakers(0, True)
        self.assertTrue(rear and front)
        self.assertTrue(any(all(abs(t - u) > 15 for u in rear) for t in front))
        self.assertTrue(any(all(abs(t - u) > 15 for u in front) for t in rear))
        self.assertNotEqual(swash(3, 0), swash(148, 0))
        self.assertEqual(swash(3, 0), swash(438, 0))

    def test_light_climbs_the_wood_and_fades_with_the_swell(self):
        from pop2.harbor_water import RIM, post_light, swell

        for power in (0, 1, 2):
            for variation in (-1, 0, 1):
                self.assertIsNone(post_light(-5, power, variation))
                self.assertIsNone(post_light(20, power, variation))
                peak = 0
                for age in range(-4, 20):
                    pose = post_light(age, power, variation)
                    if pose is None:
                        continue
                    x, y, strength = pose
                    self.assertTrue(((x >= -13) & (x < 13)).all())
                    distance = numpy.asarray(RIM)[x + 14] - y
                    self.assertTrue(((distance >= 3) & (distance <= 14)).all())
                    self.assertTrue(((strength >= 1) & (strength <= 3)).all())
                    peak = max(peak, distance.max())
                self.assertEqual(peak, (11, 12, 14)[power])
        # One crest at the rear before it reaches the near support.
        self.assertIsNotNone(post_light(*swell(0, 0, False)))
        self.assertIsNone(post_light(*swell(0, -10, True)))
        self.assertIsNotNone(post_light(*swell(10, -10, True)))

    def test_swell_wraps_the_post_and_spreads_out(self):
        def footprint(age):
            return {(x, y) for x, y, ink in wash(age, 2)}

        self.assertTrue(all(x < -14 for x, y in footprint(-2)))
        self.assertTrue(any(-14 <= x < 0 and y < -5 for x, y in footprint(3)))
        self.assertFalse(any(x > 5 for x, y in footprint(3)))
        self.assertTrue(any(x > 13 and y < 0 for x, y in footprint(10)))
        self.assertTrue(any(y > 6 for x, y in footprint(18)))
        self.assertFalse(footprint(30))
        self.assertGreater(sum(ink == NEAR[-1] for x, y, ink in wash(3, 2)),
                           sum(ink == NEAR[-1] for x, y, ink in wash(3, 0)))

    def test_reflected_wood_moves_in_patches_and_thins_out(self):
        from pop2.harbor_water import reflected_post

        water = numpy.full((50, 28, 3), SEA_INKS[4], dtype=numpy.uint8)
        grain = numpy.full_like(water, (49, 33, 24))
        grain[:, 8:10] = (83, 36, 17)
        frames = numpy.stack([reflected_post(water, tick, grain) for tick in range(48)])
        self.assertTrue(numpy.array_equal(frames[0], reflected_post(water, 0, grain)))
        self.assertTrue((water == SEA_INKS[4]).all())
        wood = (frames != water).any(axis=3)
        self.assertGreater(wood[:, :8].mean(), wood[:, 16:24].mean())
        self.assertGreater(wood[:, 16:24].mean(), wood[:, -8:].mean())
        # During a lull most pixels persist from one tick to the next,
        # but the same four frames must no longer repeat.
        changed = (frames[1:] != frames[:-1]).any(axis=3).mean(axis=(1, 2))
        self.assertTrue(((changed > 0) & (changed < .5)).all())
        self.assertFalse(numpy.array_equal(frames[0], frames[4]))

    def test_moss_is_fixed_to_each_post_and_misses_the_open_water(self):
        from pop2.harbor_water import MOSS, MOSS_INKS, RIM, wet_rim

        wood = numpy.full((365, 510, 3), (49, 33, 24), dtype=numpy.uint8)
        sea = numpy.full_like(wood, SEA_INKS[4])
        patterns = set()
        for column, rows in MOSS.items():
            self.assertEqual([len(row) for row in rows], [len(RIM) - 1] * 3)
            for near in (False, True):
                rim = wet_rim(wood, 78, 342, column, near)
                patches = (rim[:, :, None, :] == MOSS_INKS).all(axis=3).any(axis=2)
                patterns.add(patches.tobytes())
                self.assertFalse(patches[-1, 12:16].any())
                self.assertTrue((wet_rim(sea, 78, 342, column, near) == SEA_INKS[4]).all())
        self.assertEqual(len(patterns), 6)
        self.assertTrue((wood == (49, 33, 24)).all())

    def test_contact_shadow_holds_the_grain_until_the_wave_reaches_it(self):
        from pop2.harbor_water import reflected_post

        water = numpy.full((22, 28, 3), SEA_INKS[4], dtype=numpy.uint8)
        grain = numpy.full_like(water, (49, 33, 24))
        grain[:, 8:10] = (83, 36, 17)
        frames = numpy.stack([reflected_post(water, tick, grain) for tick in range(54)])
        self.assertTrue((frames[:, :2, 8:20] == grain[:2, 8:20]).all())
        # The first column is outside the post at the rim. Below those
        # two anchored rows the normal sideways sway can cross it.
        self.assertTrue((frames[:, :2, 0] == water[:2, 0]).all())
        # Keep motion lower down without exposing full-bright sea in
        # the shadow next to the contact line.
        self.assertFalse((frames[:, 2:5, 8:20] == SEA_INKS[4]).all(axis=3).any())
        self.assertTrue((frames[:, 5:, 8:20] == SEA_INKS[4]).all(axis=3).any())

    def test_mirror_follows_curved_rim_without_swapping_left_and_right(self):
        from pop2.harbor_water import mirror_post

        canvas = numpy.full((365, 510, 3), SEA_INKS[4], dtype=numpy.uint8)
        cx, cy = 117, 314
        canvas[cy - 1, cx] = (83, 36, 17)
        canvas[cy - 2, cx] = (49, 33, 24)
        # Six pixels to the left the rim is one pixel higher. A mark
        # two above it is reflected two below it, on the same side.
        canvas[cy - 3, cx - 6] = (67, 50, 43)
        mirror = mirror_post(canvas, cx, cy)
        self.assertEqual(tuple(mirror[0, 14]), (83, 36, 17))
        self.assertEqual(tuple(mirror[1, 14]), (49, 33, 24))
        self.assertEqual(tuple(mirror[0, 8]), (67, 50, 43))
        self.assertNotEqual(tuple(mirror[0, 20]), (67, 50, 43))

    def test_each_post_reflects_its_own_paint_before_the_wash(self):
        for room, columns in ((15, (1, 7)), (18, (5,))):
            canvas = numpy.full((365, 510, 3), SEA_INKS[4], dtype=numpy.uint8)
            marks = {}
            for column in columns:
                for dx, cy, near in ((66, 314, False), (27, 342, True)):
                    cx = column * 51 + dx
                    colour = (40 + 4 * column, 36 if near else 18, 30)
                    canvas[cy - 1, cx] = colour
                    marks[cx, cy, near] = colour
            sea = HarborWater(room, canvas, 0, 1)
            for near in (False, True):
                for left, top, strip in sea.reflections(30, near):
                    cy = 342 if near else 314
                    self.assertEqual(top, cy if near else cy + 1)
                    self.assertEqual(tuple(strip[cy + 1 - top, 14]), marks.pop((left + 14, cy, near)))
            self.assertFalse(marks)

    def test_return_wave_splits_the_reflection_then_closes(self):
        for strength in range(3):
            self.assertIsNone(reflection_ripple(0, strength, 0))
            rows, cols, src = reflection_ripple(15, strength, 0)
            moved = src >= 0
            shifts = cols[moved] - src[moved]
            self.assertLess(shifts.min(), 0)
            self.assertGreater(shifts.max(), 0)
            self.assertGreaterEqual(rows.min(), 5)
            self.assertLess(rows.max(), 23)
            self.assertTrue((~moved).any())
            later, _, samples = reflection_ripple(24, strength, 0)
            self.assertGreater(later[samples < 0].mean(), rows[~moved].mean())
            self.assertIsNone(reflection_ripple(30, strength, 0))
        light = reflection_ripple(15, 0, 0)[2]
        heavy = reflection_ripple(15, 2, 0)[2]
        self.assertGreater((heavy < 0).sum(), (light < 0).sum())

    def test_stern_leaves_a_short_wake_only_after_moving(self):
        self.assertFalse(list(wake(0)))
        self.assertEqual(min(x for x, y, ink in wake(10)), 68)
        self.assertEqual(min(x for x, y, ink in wake(20)), 48)
        arms = [y for x, y, ink in wake(22)]
        self.assertLess(min(arms), 314)
        self.assertGreater(max(arms), 320)
        self.assertTrue(list(wake(48)))  # Stern has just left the picture.
        self.assertFalse(list(wake(98)))

    def test_foam_breaks_both_at_the_tip_and_along_the_side(self):
        # The pale peaks behind the stern are separate from the contact
        # along the curved hull. Each dies out before the ship is gone.
        self.assertTrue(any(ink == WASH_INKS[-1] for x, y, ink in wake(6)))
        edge = 18 - numpy.arange(66) // 4
        line = edge - numpy.maximum(0, edge - 10) // 2
        patch = numpy.zeros((35, len(edge), 3), dtype=numpy.uint8)
        clear = numpy.ones(patch.shape[:2], dtype=bool)
        side_foam(patch, clear, line, edge, 0)
        self.assertFalse(patch.any())
        side_foam(patch, clear, line, edge, 10)
        ys, xs = numpy.where(patch.any(axis=2))
        self.assertTrue((xs < 20).any() and (xs > 40).any())
        self.assertTrue((abs(ys - line[xs]) <= 2).all())
        self.assertTrue((edge[xs] >= 5).all())
        self.assertTrue(numpy.all(patch == WASH_INKS[-1], axis=2).any())
        patch.fill(0)
        clear[ys, xs] = False
        side_foam(patch, clear, line, edge, 10)
        self.assertFalse(patch.any())
        clear.fill(True)
        side_foam(patch, clear, line, edge, 34)
        self.assertFalse(patch.any())

    def test_a_passing_object_hides_the_crests(self):
        canvas = numpy.full((365, 510, 3), SEA_INKS[0], dtype=numpy.uint8)
        sea = HarborWater(18, canvas, 0, 4)
        shot = Image.fromarray(canvas)
        shot.paste((50, 23, 12), (0, 120, 196, 335))
        parts, front = sea.pixels(shot, 30, ship_frame=16)
        xs, ys, inks = parts[0]
        self.assertTrue(len(xs))
        self.assertFalse(((xs < 196) & (ys < 335)).any())


@unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in ('Rooftops.rsrc', 'Prince.rsrc')),
                     'Imported rooftop resources required')
class PierDrawingTests(unittest.TestCase):
    def test_light_stays_on_the_six_supports_and_off_the_foam(self):
        from pop2.harbor_water import BOUNCE, RIM
        from pop2.render_opening import build_opening_room
        from pop2.rooftop_ambience import painted

        for room in (15, 18):
            still = build_opening_room(room_id=room).flattened()
            rgb = numpy.asarray(still.convert('RGB'))
            sea = HarborWater(room, rgb, 0, 1)
            wood = numpy.zeros(rgb.shape[:2], dtype=bool)
            for cx, cy, phase, near in sea.posts:
                for i, rim in enumerate(RIM):
                    wood[cy + rim - 14:cy + rim - 2, cx + i - 14] = True
            touched = numpy.zeros_like(wood)
            for tick in range(0, 100, 4):
                parts, _ = sea.pixels(still, tick)
                lit = numpy.asarray(painted(still, parts).convert('RGB'))
                with patch.object(sea, 'reflected_light', return_value=()):
                    plain = numpy.asarray(painted(still, sea.pixels(still, tick)[0]).convert('RGB'))
                changed = (lit != plain).any(axis=2)
                self.assertFalse(changed[~wood | sea.allowed].any())
                self.assertTrue(numpy.array_equal(plain[changed], rgb[changed]))
                steps = lit[changed].astype(int) - plain[changed]
                self.assertTrue((steps <= BOUNCE[-1]).all() and (steps > 0).all())
                touched |= changed
            for cx, cy, _, _ in sea.posts:
                self.assertTrue(touched[cy - 30:cy, cx - 14:cx + 14].any())
            self.assertFalse(list(sea.reflected_light(numpy.full_like(rgb, 255), 8)))

    def test_post_light_leaves_the_departing_hull_and_its_shadow_alone(self):
        from pop2.harbor_water import SternReflection
        from pop2.render_opening import build_opening_room, draw_harbor, rooftop_scene_data
        from pop2.rooftop_ambience import painted

        _, shapes, pieces = rooftop_scene_data()
        art = build_opening_room(room_id=18).flattened()
        sea = HarborWater(18, numpy.asarray(art.convert('RGB')), 0, 1)
        sea.stern = SternReflection(shapes, pieces)
        tick = (8 - sea.posts[0][2]) % 435
        for step in (0, 7, 18, 30, 43, 62, 98):
            frame = draw_harbor(art, 18, Harbor(ship_frame=step))
            with patch.object(sea, 'reflected_light', return_value=()):
                plain = painted(frame, sea.pixels(frame, tick, step)[0])
            lit = painted(frame, sea.pixels(frame, tick, step)[0])
            changed = (numpy.asarray(lit) != numpy.asarray(plain)).any(axis=2)
            self.assertTrue(changed.any())
            self.assertFalse(changed[:, :shapes[3622].width].any())
            self.assertEqual(lit, painted(frame, sea.pixels(frame, tick, step)[0]))

    def test_keel_is_steady_but_water_keeps_moving(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        level = LevelDefinition.read(load_resource_file('Prince.rsrc'), 1)
        renderer = LevelRenderer(level, preload_room=False)
        renderer.rooftop_seed = 1
        art = renderer.room(18)
        harbor = Harbor(ship_frame=8)

        def shoot():
            base = renderer.animated_layer(art.background.copy(), 18, harbor)
            base = Image.alpha_composite(base, art.foreground)
            native = base.tobytes()
            ambient = renderer.ambient_layer(base, 18)
            self.assertEqual(native, base.tobytes())
            return numpy.asarray(base), numpy.asarray(ambient)

        original, before = shoot()
        self.assertTrue(numpy.array_equal(before, shoot()[1]))
        # A two-pixel step changes the native SHAP even on the timber.
        # Compare the same stretch of wood in ship coordinates.
        harbor.ship_active = True
        harbor.advance_ship()
        renderer.rooftop_world.tick += 1
        other, after = shoot()
        wood = numpy.s_[314:322, 2:37]
        moved = numpy.s_[314:322, :35]
        self.assertFalse(numpy.array_equal(original[wood], other[moved]))
        self.assertTrue(numpy.array_equal(before[wood], after[moved]))
        # Ambient time, rather than a different hull, also moves the water.
        renderer.rooftop_world.tick += 5
        now = shoot()[1]
        self.assertTrue(numpy.array_equal(now[moved], after[moved]))
        self.assertFalse(numpy.array_equal(now[328:340, :35], after[328:340, :35]))

    def test_stern_clears_the_edge_and_respects_a_covering_object(self):
        from pop2.harbor_water import SternReflection
        from pop2.render_opening import build_opening_room, draw_harbor, rooftop_scene_data

        _, shapes, pieces = rooftop_scene_data()
        stern = SternReflection(shapes, pieces)
        art = build_opening_room(room_id=18).flattened()
        background = numpy.asarray(art.convert('RGB'))
        for step in (0, 8, 9, 20, 42, 43, 98):
            frame = numpy.array(draw_harbor(art, 18, Harbor(ship_frame=step)))
            frame[322:337, 3:6, :3] = (248, 218, 173)
            before = frame.copy()
            patch = stern.paint(frame, background, step + 98, step)
            changed = numpy.any(frame != before, axis=2)
            if step >= 43:
                self.assertIsNone(patch)
                self.assertFalse(changed.any())
            else:
                self.assertTrue(changed.any())
                self.assertFalse(changed[322:337, 3:6].any())
                self.assertFalse(changed[:, 86 - step * 2:].any())
                self.assertFalse(changed[:314].any())
                self.assertFalse(changed[349:].any())

    def test_six_feet_and_both_depths_of_reflection(self):
        from pop2.render_opening import build_opening_room, rooftop_scene_data
        from pop2.rooftop_ambience import rooftop_air

        level, shapes, pieces = rooftop_scene_data()
        for room in (15, 18):
            air = rooftop_air(1, room, build_opening_room(room_id=room))
            sea = HarborWater(room, air.harbor_rgb, 0, 1)
            columns = [i for i in range(10) if level.tile(room, i, 2).kind == 47]
            self.assertEqual(len(sea.posts), 2 * len(columns))
            for column, rear, near in zip(columns, sea.posts[::2], sea.posts[1::2]):
                self.assertEqual(rear[:2], (51 * column + 52 + 14, 365 + 13 - shapes[3619].height - 1))
                self.assertEqual(near[:2], (51 * column + 13 + 14, 365 + pieces[46][6] - shapes[3617].height))
                self.assertGreater(rear[2], near[2])

    def test_cliff_reflections_keep_both_sides_of_the_inlet_clear(self):
        from pop2.render_opening import build_opening_room

        art = build_opening_room(room_id=15).flattened()
        rgb = numpy.asarray(art.convert('RGB'))
        sea = HarborWater(15, rgb, -3570, 1)
        original = art.tobytes()

        def shoot(tick, frame=art):
            parts, _ = sea.pixels(frame, tick)
            scene = numpy.array(frame)
            for x, y, ink in parts:
                scene[y, x, :3] = ink
            return scene

        a = shoot(0)
        self.assertTrue(numpy.array_equal(a, shoot(0)))
        self.assertEqual(original, art.tobytes())
        # The upper cove and the lower water share the same columns,
        # separated by a sloping tongue of rock.
        for tick in (0, 27, 60):
            b = shoot(tick)
            self.assertTrue(numpy.array_equal(b[:125, 140:, :3], rgb[:125, 140:]))
            self.assertTrue(numpy.array_equal(b[128:134, 408:460, :3], rgb[128:134, 408:460]))
            self.assertTrue(numpy.array_equal(b[132:135, 403:407, :3], rgb[132:135, 403:407]))
            self.assertTrue(numpy.array_equal(b[125:138, 493:506, :3], rgb[125:138, 493:506]))
            for box in (numpy.s_[128:132, 340:399], numpy.s_[136:148, 408:480]):
                water = b[box][:, :, :3].astype(int)
                red, green, blue = water.transpose(2, 0, 1)
                self.assertFalse(((green > blue + 15) & (green > red + 15)).any())
                self.assertFalse(((red < 20) & (blue > green + 85)).any())
                if tick:
                    self.assertTrue((b[box] != a[box]).any())
        covered = art.copy()
        covered.paste((50, 23, 12, 255), (392, 125, 460, 151))
        self.assertTrue((shoot(13, covered)[125:151, 392:460, :3] == (50, 23, 12)).all())

    def test_market_cliff_keeps_its_palette_and_casts_the_new_shadow(self):
        from pop2.harbor_water import DistantCoast
        from pop2.render_opening import build_opening_room
        from pop2.rooftop_ambience import painted, rooftop_air

        art = build_opening_room(room_id=14)
        air = rooftop_air(1, 14, art)
        rgb, cover = air.harbor_rgb, air.covered[1]
        frame = art.flattened()
        sea = HarborWater(14, rgb, 0, 1, cover=cover)

        def shoot(image, tick):
            parts, _ = sea.pixels(image, tick)
            return numpy.asarray(painted(image, parts))[:, :, :3]

        first = shoot(frame, 0)
        self.assertTrue(numpy.array_equal(rgb, numpy.asarray(frame)[:, :, :3]))
        self.assertTrue(numpy.array_equal(first[:135], shoot(frame, 37)[:135]))
        # The old face repeats eight columns of chalk across the join.
        self.assertFalse(numpy.array_equal(first[98:108, 53:61], first[98:108, 61:69]))
        changed = (first[:135] != rgb[:135]).any(axis=2)
        y, x = numpy.nonzero(changed)
        self.assertTrue(((x >= 34) & (x < 60) & (y >= 91)).all())
        palette = set(map(tuple, rgb[86:136, 30:70].reshape(-1, 3)))
        self.assertTrue(set(map(tuple, first[y, x])) <= palette)

        # The actual foot of the rock supplies the first band in the water.
        with patch.object(sea, 'coast', None):
            cliff = shoot(frame, 0)
        self.assertFalse(numpy.array_equal(sea.coast.tones, DistantCoast(rgb, cover).tones))
        self.assertTrue(numpy.array_equal(sea.coast.tones, DistantCoast(cliff, cover).tones))
        covered = frame.copy()
        covered.paste((50, 23, 12, 255), (45, 93, 60, 137))
        self.assertTrue((shoot(covered, 14)[93:137, 45:60] == (50, 23, 12)).all())

    def test_market_reflections_move_behind_the_post_and_stop_at_the_barrels(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        renderer.rooftop_seed = 1
        art = renderer.room(14)
        original = art.flattened()
        post = numpy.asarray(art.foreground)[:, :, 3] != 0

        def shoot():
            return numpy.asarray(renderer.ambient_layer(original, 14))

        first = shoot()
        room = renderer.drawn_ambience
        coast = room.sea.coast
        self.assertIsNotNone(coast)
        self.assertFalse(post[coast.y, coast.x].any())
        self.assertTrue(numpy.array_equal(coast.along, coast.x + original.width))
        self.assertTrue(numpy.array_equal(first, shoot()))
        renderer.rooftop_world.tick += 36
        after = shoot()
        with patch.object(room.sea, 'coast', None):
            before = shoot()
        diff = (after != before).any(axis=2)
        self.assertFalse(diff[post].any())
        self.assertFalse(diff[:135].any() or diff[158:].any())
        self.assertFalse(diff[:, 99:].any() or diff[135:138, 98].any())
        self.assertFalse(diff[150:155, 98].any() or diff[157, 97:].any())
        for bank in (numpy.s_[136:152, :29], numpy.s_[136:152, 38:98]):
            self.assertTrue(diff[bank].any())
            self.assertTrue((first[bank] != after[bank]).any())
            red, green, blue = after[bank][:, :, :3].astype(int).transpose(2, 0, 1)
            self.assertFalse(((green > blue + 15) & (green > red + 15)).any())
            self.assertFalse(((red < 20) & (blue > green + 85)).any())

    def test_reflected_point_tapers_back_towards_the_cliff(self):
        from pop2.harbor_water import DistantCoast
        from pop2.render_opening import build_opening_room

        rgb = numpy.asarray(build_opening_room(room_id=15).flattened().convert('RGB'))
        coast = DistantCoast(rgb)
        # With no open-water crests, only the blue sea should show
        # past the sloping edge, even at the full sideways excursion.
        touched = numpy.zeros(rgb.shape[:2], dtype=bool)
        for tick in range(0, 180, 3):
            x, y, ink = coast.pixels(rgb, tick)
            reflected = (ink != coast.sea).any(axis=1)
            touched[y[reflected], x[reflected]] = True
        self.assertTrue(touched[136, 400:404].any())
        self.assertTrue(touched[140:144, 408:416].any())
        self.assertFalse(touched[139:147, 399:403].any())
        self.assertFalse(touched[141:147, 399:407].any())

    def test_reflections_cover_the_cycling_near_rim_and_water_only(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        renderer.rooftop_seed = 1
        harbor = Harbor()

        def shoot(room):
            art = renderer.room(room)
            base = renderer.animated_layer(art.background.copy(), room, harbor)
            scene = renderer.ambient_layer(Image.alpha_composite(base, art.foreground), room)
            return numpy.asarray(renderer.animated_layer(scene, room, harbor, front=True))

        for room in (15, 18):
            reference = shoot(room)
            sea = renderer.drawn_ambience.sea
            for harbor.wave_frame in range(4):
                with patch.object(sea, 'reflections', return_value=()):
                    old = shoot(room)
                actual = shoot(room)
                changed = (actual != old).any(axis=2)
                for cx, cy, _, near in sea.posts:
                    # The near wave starts on the last timber row.
                    # Only the rear wave already starts in the water.
                    top = cy if near else cy + 1
                    strip = numpy.s_[top:, cx - 14:cx + 14]
                    self.assertTrue(changed[strip].any())
                    self.assertTrue(numpy.array_equal(actual[strip], reference[strip]))
                    changed[strip] = False
                self.assertFalse(changed.any())

    def test_near_post_has_one_painted_rim_across_all_four_native_waves(self):
        from pop2.render_opening import build_opening_room, draw_harbor

        for room in (15, 18):
            still = build_opening_room(room_id=room).flattened()
            rgb = numpy.asarray(still.convert('RGB'))
            sea = HarborWater(room, rgb, 0, 1)
            for phase in range(4):
                harbor = Harbor(wave_frame=phase)
                native = draw_harbor(still, room, harbor, front=True)
                fixed = draw_harbor(still, room, harbor, front=True,
                                    near_reflections=sea.reflections(32, True))
                for cx, cy, _, near in sea.posts:
                    if near:
                        rim = numpy.s_[cy, cx - 14:cx + 14, :3]
                        self.assertFalse(numpy.array_equal(numpy.asarray(native)[rim], rgb[rim]))
                        # The stable strip now includes a dark waterline
                        # between the timber and the moving reflection.
                        contact = numpy.asarray(fixed)[rim]
                        self.assertTrue(numpy.array_equal(contact, sea.near_rims[cx][0]))
                        self.assertTrue((contact[12:16] == (0, 64, 96)).all())
                self.assertEqual(native, draw_harbor(still, room, harbor, front=True))

    def test_waterline_and_moss_follow_the_curved_edge_under_the_wash(self):
        from pop2.harbor_water import MOSS_INKS, RIM, mirror_post
        from pop2.render_opening import build_opening_room
        from pop2.rooftop_ambience import painted

        for room in (15, 18):
            still = build_opening_room(room_id=room).flattened()
            rgb = numpy.asarray(still.convert('RGB'))
            sea = HarborWater(room, rgb, 0, 1)
            for cx, cy, phase, near in sea.posts:
                # A lull with no crest, reflected light or receding wave.
                tick = (32 - phase) % 435
                frame = painted(still, sea.pixels(still, tick)[0])
                for left, top, strip in sea.reflections(tick, near=True):
                    frame.paste(Image.fromarray(strip), (left, top))
                foot = numpy.s_[cy - 4:cy + 1, cx - 14:cx + 15, :3]
                old, new = rgb[foot], numpy.asarray(frame)[foot]
                depth = numpy.arange(-4, 1)[:, None] - numpy.asarray(RIM + (-5,))
                moss = (new[:, :, None, :] == MOSS_INKS).all(axis=3).any(axis=2)
                self.assertTrue(((depth[moss] >= -2) & (depth[moss] <= 0)).all())
                self.assertTrue(20 <= moss.sum() <= 35)
                dry = (depth < 0) & ~moss
                self.assertTrue(numpy.array_equal(old[dry], new[dry]))
                # The submerged strokes never enter the mirror. The
                # green in the first two rows comes from the moss above.
                mirror = sea.mirrors[cx]
                source = mirror_post(rgb, cx, cy)
                row, col = numpy.nonzero((mirror != source).any(axis=2))
                self.assertTrue(len(col) and (row < 2).all())
                lifted = 4 + 2 * numpy.asarray(RIM)[col] - (row + 1)
                self.assertTrue(moss[lifted, col].all())
                # The darkest ink takes some blue from the water.
                painted_source = rgb.copy()
                painted_source[foot] = new
                numpy.testing.assert_array_equal(mirror, mirror_post(painted_source, cx, cy))
                self.assertTrue((old[:, :, 0] >= 92).any())
                self.assertFalse((new[:, :, 0] >= 75).any())
                self.assertTrue((new[-1, 12:16] == (0, 64, 96)).all())
                if near:
                    self.assertTrue((new[1:3, 28] == (5, 68, 92)).all())
                # The wash still paints over the new edge.
                tick = (3 - phase) % 435
                wave = numpy.asarray(painted(still, sea.pixels(still, tick)[0]))
                overlap = [(dx, dy, ink) for dx, dy, ink in swash(tick, phase, near)
                           if -13 <= dx < 14 and -4 <= dy < 0 and dy >= RIM[dx + 14]]
                self.assertTrue(overlap)
                for dx, dy, ink in overlap:
                    self.assertEqual(tuple(wave[cy + dy, cx + dx, :3]), ink)
            self.assertTrue(numpy.array_equal(rgb, numpy.asarray(still.convert('RGB'))))

    def test_reflection_follows_each_foot_in_its_own_pass(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        renderer.rooftop_seed = 1
        harbor = Harbor()
        art = renderer.room(15)

        def shoot():
            base = renderer.animated_layer(art.background.copy(), 15, harbor)
            scene = renderer.ambient_layer(Image.alpha_composite(base, art.foreground), 15)
            return numpy.asarray(renderer.animated_layer(scene, 15, harbor, front=True))

        shoot()
        room = renderer.drawn_ambience
        rear, front = room.sea.posts[:2]

        def changed(age):
            room.world.tick = (age - rear[2]) % 435
            # Compare the same moving grain with and without the return arc.
            with patch('pop2.harbor_water.reflection_ripple', return_value=None):
                undisturbed = shoot()
            actual = shoot()
            self.assertTrue(numpy.array_equal(actual, shoot()))
            diff = (actual != undisturbed).any(axis=2)
            result = []
            for cx, cy, _, _ in (rear, front):
                # Include the undisturbed foot and the strip down to the
                # bottom of the picture. The bright wash must stay intact.
                strip = diff[cy:, cx - 14:cx + 14]
                self.assertFalse(strip[:5].any())
                result.append(strip.any())
            for x, y, ink in room.near_wash:
                self.assertFalse(diff[y, x])
            return tuple(result)

        for harbor.wave_frame in range(4):
            self.assertEqual(changed(13), (True, False))
            self.assertEqual(changed(23), (True, True))
            self.assertEqual(changed(33), (False, True))
            self.assertEqual(changed(41), (False, False))

    def test_impact_stays_in_front_of_rings_and_the_post_masks_regular_falls(self):
        from pop2.harbor_water import entry_ripples
        from pop2.render_opening import build_opening_room, draw_harbor, rooftop_scene_data

        _, shapes, pieces = rooftop_scene_data()
        frame = build_opening_room(room_id=15).flattened()
        post = shapes[3615]
        left, top = 51 + pieces[47][8], 365 + pieces[47][9] - post.height
        mask = Image.new('L', frame.size)
        mask.paste(post.getchannel('A'), (left, top))
        covered = numpy.asarray(mask) != 0
        still = numpy.asarray(draw_harbor(frame, 15, Harbor(), front=True))
        for age in range(21):
            entry = WaterEntry(15, left + post.width // 2, False, age)
            harbor = Harbor(water={0: entry})
            original = numpy.asarray(draw_harbor(frame, 15, harbor, front=True))
            result = numpy.asarray(draw_harbor(frame, 15, harbor, front=True,
                                               ripples=entry_ripples(15, harbor.water)))
            change = (result != original).any(axis=2)
            self.assertFalse(change[covered].any())
            self.assertFalse(change[(original != still).any(axis=2)].any())
            self.assertEqual(change.any(), 4 <= age < 20)

    def test_toggle_removes_the_front_strip_and_preserves_a_tumble_splash(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        renderer.rooftop_seed = 1
        harbor = Harbor()
        art = renderer.room(15)

        def shoot(enabled):
            frame = renderer.animated_layer(art.background.copy(), 15, harbor)
            frame = Image.alpha_composite(frame, art.foreground)
            if enabled:
                frame = renderer.ambient_layer(frame, 15)
            return renderer.animated_layer(frame, 15, harbor, front=True)

        original = shoot(False)
        shoot(True)
        room = renderer.rooftop_world.rooms[15]
        cx, _, phase, _ = room.sea.posts[1]
        room.world.tick = (9 - phase) % 145
        wet = shoot(True)
        self.assertTrue(room.near_wash)
        self.assertTrue(any(wet.getpixel((x, y))[:3] == ink for x, y, ink in room.near_wash))
        self.assertEqual(wet.tobytes(), shoot(True).tobytes())
        self.assertEqual(original.tobytes(), shoot(False).tobytes())
        # Where the tumble splash is opaque, it must cover the extra wash.
        harbor.water[0] = WaterEntry(15, cx, True, age=2)
        clean = shoot(False)
        changed = [(x, y) for x, y, ink in room.near_wash
                   if abs(x - cx) < 14 and clean.getpixel((x, y)) != original.getpixel((x, y))]
        self.assertTrue(changed)
        splash = shoot(True)
        for xy in changed:
            self.assertEqual(splash.getpixel(xy), clean.getpixel(xy))
        harbor.water[0].age = 8
        after = shoot(True)
        harbor.water.clear()
        self.assertNotEqual(after.tobytes(), shoot(True).tobytes())
        harbor.water[0] = WaterEntry(15, cx, True, age=8)
        self.assertEqual(original.tobytes(), shoot(False).tobytes())
        harbor.water[0].age = 2
        renderer.restart_ambience()
        self.assertEqual(clean.tobytes(), shoot(False).tobytes())
