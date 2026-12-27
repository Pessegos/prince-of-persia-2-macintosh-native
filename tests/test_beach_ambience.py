"""The optional ambience of level two's beach (a port addition): read from each room's
painting, drawn in its own colours, never touching the game."""

import math
import random
from types import SimpleNamespace
import unittest
from unittest import mock
from unittest.mock import Mock

import numpy
from PIL import Image

from pop2 import beach_ambience, beach_gull
from pop2.beach_ambience import (
    DEEP_GLINT, GLINT_HOLD, GLINT_STEPS, GULL_INKS, LAGOON_GLINT, OPEN_ROWS, Glints, Gulls, gull_flight,
    open_water, sky_band, sky_mask,
    FISH_INKS, FISH_NEAREST_Y, FISH_POSES, RING_TICKS, Fish, fish_size,
    PERCH_ALARM, PERCH_AWAY, PERCH_FEET_ROW, PERCH_GULLS, PERCH_INKS, PERCH_SIZES, PERCH_TOO_NEAR, PerchGull,
    perch_size,
    LIZARD_CALM, LIZARD_FLEE, LIZARD_INKS, LIZARD_LENGTH, LIZARD_NEAR, Ledge, Lizard, lizard_ledges,
    PRINT_APART, PRINT_CLEAR, PRINT_FADE, PRINT_HOLD, PRINT_STAGES, PRINTS_KEPT, QUICKSAND, Footprints,
    quicksand_mask, ramp_shade,
    BREEZE_BENDS, BREEZE_SPEED, FLUTTER, FLUTTER_TICKS, Breeze, Plant, find_plants,
    CRAB_CALM, CRAB_CLIMB, CRAB_FILL_STEP, CRAB_HOLE_STEPS, CRAB_TRACK_FADE, CRAB_TRACK_HOLD, CRAB_INKS, CRAB_RANGE, Crabs, beach_air, place_crabs, warm_colours, pack, unpack,
    FOAM, FOAM_FADED, FOAM_PALE, HEIGHT, SHALLOW, SLANT_SPEED, SLANT_WOBBLE, WIDTH, BeachAir,
    BeachAmbience, BeachWorld, Surf, darker, new_wave, read_shores,
)
from pop2.beach_ambience import (
    SINK_CLOSE, SINK_GONE, SINK_HIGH, SINK_HOLLOW, SINK_HOLLOW_STAGES, SINK_INKS, SINK_ROWS, SINK_SEQUENCE,
    SINK_SETTLE, SINK_SPLASH, SINK_SPREAD, SINK_SURFACE, Sinking,
)
from pop2.beach_ambience import (
    LEAF_CLEAR, LEAF_MOST, SKY_RAMP, SUN_AT, SUN_RAY_LEVELS, SUN_RAY_REACH, SUN_RAY_TICKS, SUN_RAY_WIDTH, SUN_RAYS,
    foliage_mask, grown, ray_pulses, read_sun,
)
from pop2.cavern_ambience import Footing
from pop2.paths import ASSET_DIR

DESERT_INSTALLED = (ASSET_DIR / 'Desert.rsrc').is_file() and (ASSET_DIR / 'Prince.rsrc').is_file()

SAND = (254, 222, 165)
WATER = (1, 146, 156)
EDGE = (211, 211, 168)      # the pale edge the painter drew towards the horizon
OURS = {FOAM, FOAM_PALE, FOAM_FADED, SHALLOW}


def beach(edge_row, *, sand_above=True, painted=0):
    """An RGB room: sand on one side of row edge_row, water on the other, a painted edge
    of this many pixels between them."""
    rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
    near, far = (SAND, WATER) if sand_above else (WATER, SAND)
    rgb[:edge_row] = near
    rgb[edge_row:] = far
    if painted:
        rgb[edge_row:edge_row + painted] = EDGE
        if sand_above:
            rgb[edge_row + painted:] = WATER
    return rgb


def drawn(surf, tick):
    """{(x, y): colour} of what one shore draws on a tick."""
    pixels = {}
    for xs, ys, colours in surf.pixels(tick):
        for x, y, colour in zip(numpy.asarray(xs).tolist(), numpy.asarray(ys).tolist(),
                                numpy.asarray(colours).tolist()):
            pixels[x, y] = tuple(colour)
    return pixels


class ReadingTests(unittest.TestCase):
    def test_an_edge_is_the_sand_pixel_touching_the_water(self):
        (shore,) = read_shores(beach(300))
        self.assertEqual(shore.step, -1)
        self.assertEqual(len(shore.xs), WIDTH)
        self.assertEqual(set(shore.ys.tolist()), {299})
        self.assertEqual(set(shore.gap.tolist()), {0})

    def test_a_painted_edge_is_crossed_once(self):
        # Allowing for the painted edge once found edges a pixel or two up the sand too,
        # which left a band of dry sand between the water and a wave.
        for painted in (1, 2):
            (shore,) = read_shores(beach(300, painted=painted))
            self.assertEqual(len(shore.xs), WIDTH)
            self.assertEqual(set(shore.ys.tolist()), {299})
            self.assertEqual(set(shore.gap.tolist()), {painted})

    def test_sand_below_the_water(self):
        (shore,) = read_shores(beach(150, sand_above=False))
        self.assertEqual(shore.step, 1)
        self.assertEqual(set(shore.ys.tolist()), {150})

    def test_waves_reach_further_near_the_foot_of_the_screen(self):
        (far,) = read_shores(beach(130))
        (near,) = read_shores(beach(340))
        self.assertLess(far.room.max(), near.room.max())
        self.assertLessEqual(near.room.max(), beach_ambience.NEAR_REACH)

    def test_nothing_where_the_native_animations_draw(self):
        keep_out = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        keep_out[250:340, 100:160] = True
        shores = read_shores(beach(300), keep_out)
        self.assertEqual(len(shores), 2)   # either side of it
        for shore in shores:
            self.assertFalse(((shore.xs >= 100) & (shore.xs < 160)).any())
            sea_rows = shore.sea_rows()
            for column, x in enumerate(shore.xs):
                for d in numpy.nonzero(shore.sea[column])[0]:
                    self.assertFalse(keep_out[sea_rows[column, d], x])

    def test_wet_sand_keeps_the_sands_hue(self):
        # The nearest darker colour by value alone was the painter's grey-green edge,
        # which made the wet sand look dirty.
        colours = numpy.array([SAND, (214, 202, 145), (212, 182, 139), (236, 188, 134), (219, 190, 119)])
        self.assertEqual(darker(SAND, beach_ambience.WET_DARKER, colours), (212, 182, 139))

    def test_a_waves_water_on_the_sand(self):
        (front,) = read_shores(beach(300))
        (far,) = read_shores(beach(300, painted=1))
        self.assertEqual({tuple(colour) for colour in front.film.tolist()}, {SHALLOW})
        # Towards the horizon, the painted edge coming up the sand.
        self.assertEqual({tuple(colour) for colour in far.film.tolist()}, {EDGE})


class SurfTests(unittest.TestCase):
    def setUp(self):
        self.rgb = beach(340)
        (self.shore,) = read_shores(self.rgb)

    def play(self, ticks, seed=1):
        surf = Surf(self.shore, random.Random(seed))
        for tick in range(1, ticks + 1):
            surf.advance(tick)
            yield tick, surf

    def test_wet_sand_is_one_band_at_the_waters_edge(self):
        # Sand drying pixel by pixel at random looked like dirt.
        wet_colours = {tuple(colour) for colour in self.shore.wet.reshape(-1, 3).tolist()}
        wet_colours |= {tuple(colour) for colour in self.shore.drying.reshape(-1, 3).tolist()}
        rows = self.shore.pixel_rows()
        seen = 0
        for tick, surf in self.play(600):
            pixels = drawn(surf, tick)
            for column in range(0, len(self.shore.xs), 7):
                x = int(self.shore.xs[column])
                wet = [k for k in range(self.shore.depth)
                       if pixels.get((x, int(rows[column, k]))) in wet_colours]
                if wet:
                    seen += 1
                    self.assertEqual(wet, list(range(int(surf.covered[column]), wet[-1] + 1)))
        self.assertGreater(seen, 1000)

    def test_the_wet_edge_goes_back_towards_the_water_a_pixel_at_a_time(self):
        last, went = None, 0
        for _tick, surf in self.play(800):
            if last is not None:
                wet, covered = surf.wet, surf.covered
                drying = covered < last[0]
                change = wet - last[0]
                self.assertTrue((change[drying & (covered < wet)] >= -1).all())
                went += int((change == -1).sum())
            last = surf.wet.copy(), surf.covered.copy()
        self.assertGreater(went, 0)

    def test_the_lace_stays_on_the_sand_as_the_water_goes_back(self):
        # It was once taken away by the very wave that left it.
        lace_on_sand = 0
        for tick, surf in self.play(600):
            rows = self.shore.pixel_rows()
            lace = numpy.argwhere(surf.lace_until > tick)
            for column, k in lace:
                if k >= surf.covered[column]:
                    pixels = drawn(surf, tick)
                    self.assertIn(pixels[int(self.shore.xs[column]), int(rows[column, k])],
                                  {FOAM, FOAM_PALE, FOAM_FADED})
                    lace_on_sand += 1
                    break
        self.assertGreater(lace_on_sand, 10)

    def test_a_wave_comes_in_over_the_water_first(self):
        sea_rows = set(self.shore.sea_rows().ravel().tolist())
        for tick, surf in self.play(200):
            if any((~numpy.isnan(wave.coming(tick))).any() for wave in surf.waves):
                pixels = drawn(surf, tick)
                if any(y in sea_rows and colour == SHALLOW for (x, y), colour in pixels.items()):
                    return
        self.fail('no wave seen coming in')

    def test_waves_meet_the_shore_at_a_slant(self):
        rng = random.Random(4)
        noise = numpy.random.default_rng(4)
        for _ in range(20):
            wave = new_wave(self.shore, 0, rng, noise)
            self.assertEqual(wave.delay.min(), 0)
            ends = wave.delay[0], wave.delay[-1]
            spread = len(self.shore.xs) / SLANT_SPEED[1] - 2 * SLANT_WOBBLE
            self.assertGreaterEqual(abs(int(ends[1]) - int(ends[0])), spread)

    def test_only_the_paintings_colours_and_the_palettes_water_and_foam(self):
        painting = {tuple(colour) for colour in numpy.unique(self.rgb.reshape(-1, 3), axis=0).tolist()}
        colours = set()
        for tick, surf in self.play(400):
            colours |= set(drawn(surf, tick).values())
        self.assertTrue(colours <= painting | OURS | {tuple(c) for c in self.shore.wet.reshape(-1, 3).tolist()}
                        | {tuple(c) for c in self.shore.drying.reshape(-1, 3).tolist()})
        self.assertTrue({FOAM, SHALLOW} <= colours)

    def test_only_on_the_shore_and_the_water_beyond_it(self):
        allowed = set()
        rows, sea_rows = self.shore.pixel_rows(), self.shore.sea_rows()
        for column, x in enumerate(self.shore.xs.tolist()):
            allowed |= {(x, int(y)) for y in rows[column, :self.shore.room[column]]}
            allowed |= {(x, int(y)) for y in sea_rows[column][self.shore.sea[column]]}
        for tick, surf in self.play(300):
            self.assertTrue(set(drawn(surf, tick)) <= allowed)


class GlintTests(unittest.TestCase):
    def air(self, rgb, keep_out=None):
        return BeachAir(read_shores(rgb, keep_out), open_water(rgb, keep_out), rgb[..., 1] <= 120)

    def test_open_water_keeps_off_the_shore_and_the_animations(self):
        keep_out = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        keep_out[320:340, 200:260] = True
        water = open_water(beach(300), keep_out)
        self.assertFalse(water[:300 + OPEN_ROWS].any())
        self.assertTrue(water[300 + OPEN_ROWS, 10:500].all())
        self.assertFalse(water[keep_out].any())

    def test_glints_only_on_open_water_brightening_and_going(self):
        air = self.air(beach(200))
        glints = Glints(air, random.Random(5))
        seen, middles = 0, {}
        for tick in range(1, 300):
            glints.advance(tick)
            for xs, ys, colours in glints.pixels(tick):
                self.assertTrue(air.open_water[ys, xs].all())
                self.assertTrue({tuple(c) for c in colours.tolist()} <= set(LAGOON_GLINT))
                seen += len(xs)
            for glint in glints.glints:
                if glint.born <= tick:
                    middles.setdefault(glint, []).append(glint.step(tick))
        self.assertGreater(seen, 200)
        for glint, steps in middles.items():
            if glint.end > 299:
                continue
            self.assertIn(2, steps)
            self.assertEqual(steps[-1], 0)
            # Each step a while, not a tick: the user found them too quick.
            self.assertEqual(len(steps), len(glint.steps) * GLINT_HOLD)
            self.assertEqual(steps[::GLINT_HOLD], list(glint.steps))
        self.assertTrue(all(steps[-1] == 0 and 2 in steps for steps in GLINT_STEPS))
        self.assertGreaterEqual(GLINT_HOLD, 2)

    def test_paler_on_the_deep_sea_and_a_pixel_at_the_horizon(self):
        rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
        rgb[:] = SAND
        rgb[110:135] = (0, 37, 70)
        air = self.air(rgb)
        glints = Glints(air, random.Random(6))
        for tick in range(1, 200):
            glints.advance(tick)
            for glint in glints.glints:
                self.assertEqual(glint.colours, DEEP_GLINT)
                self.assertEqual(glint.length, 1)

    def test_no_open_water_no_glints(self):
        glints = Glints(BeachAir(), random.Random(1))
        glints.advance(1)
        self.assertEqual(glints.pixels(1), [])


SKY = (76, 135, 240)
DUNE = (236, 188, 134)


def sky_room():
    """Sky over the top 110 rows, a dune rising into it at the right, sand below."""
    rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
    rgb[:] = SAND
    rgb[:110] = SKY
    rgb[60:110, 400:] = DUNE
    return rgb


class GullTests(unittest.TestCase):
    def air(self, rgb):
        sky = sky_mask(rgb)
        return BeachAir(sky=sky, gull_band=sky_band(sky))

    def test_the_sky_is_blue_not_the_turquoise_water(self):
        rgb = sky_room()
        rgb[200:] = (69, 214, 214)
        sky = sky_mask(rgb)
        self.assertTrue(sky[:60].all())
        self.assertFalse(sky[110:].any())
        self.assertEqual(sky_band(sky), (8, 97))
        self.assertIsNone(sky_band(sky_mask(beach(200))))

    def test_gulls_are_already_flying_and_show_only_against_the_sky(self):
        air = self.air(sky_room())
        world = BeachWorld((0, 1, 2), random.Random(8))
        here = world.enter(1, air)
        gulls = here.gulls
        self.assertTrue(gulls.pixels(air, WIDTH))
        first = list(gulls.gulls)
        world.enter(0, air)
        world.enter(2, air)
        self.assertEqual(gulls.gulls, first)
        seen = 0
        for tick in range(1, 2000):
            gulls.advance(tick, air, WIDTH)
            for xs, ys, colours in gulls.pixels(air, WIDTH):
                self.assertTrue(air.sky[ys, xs].all())
                self.assertTrue({tuple(c) for c in colours.tolist()} <= set(GULL_INKS.values()))
                seen += 1
        self.assertGreater(seen, 500)

    def test_later_flights_enter_from_outside_even_when_they_wheel(self):
        rng = random.Random(11)
        air = self.air(sky_room())
        wheeling_pair = False
        for _ in range(32):
            flight = gull_flight(air.gull_band, 500, rng, WIDTH)
            self.assertFalse(any(gull.pixels(air.sky, WIDTH) for gull in flight))
            if not flight[0].wheel_until:
                continue
            wheeling_pair |= len(flight) == 2
            for gull in flight:
                for tick in range(501, gull.wheel_until + 1):
                    x, y = gull.x, gull.height()
                    gull.advance(tick, rng)
                    self.assertLessEqual(abs(gull.x - x), 3.3)
                    self.assertLessEqual(abs(gull.height() - y), 1.0)
                self.assertTrue(WIDTH < gull.x < 2 * WIDTH)
        self.assertTrue(wheeling_pair)

    def test_no_sky_no_gulls(self):
        gulls, air = Gulls(random.Random(1)), self.air(beach(200))
        for tick in range(1, 400):
            gulls.advance(tick, air)
        self.assertEqual(gulls.gulls, [])

    def test_a_flight_flies_on_over_the_room_next_door(self):
        air = self.air(sky_room())
        gulls = Gulls(random.Random(2), 3 * WIDTH)
        # He is in the middle room; the flight comes in at one of its sides.
        tick = 0
        while not gulls.gulls:
            tick += 1
            gulls.advance(tick, air, WIDTH)
        flight = list(gulls.gulls)
        for gull in flight:
            self.assertTrue(WIDTH - 60 <= gull.x <= 2 * WIDTH + 60 or gull.wheel_until)
        for gull in flight:
            gull.wheel_until, gull.way = 0, 1
        # Past his room's right side it is over the next room's sky, not his.
        for _ in range(3000):
            tick += 1
            gulls.advance(tick, air, WIDTH)
            if all(gull.x > 2 * WIDTH + 20 for gull in flight):
                break
        self.assertTrue(all(gull in gulls.gulls for gull in flight))
        self.assertEqual(gulls.pixels(air, WIDTH), [])
        self.assertTrue(gulls.pixels(air, 2 * WIDTH))
        # And gone past the far end of the beach.
        for _ in range(3000):
            tick += 1
            gulls.advance(tick, air, 0)
        self.assertFalse(any(gull in gulls.gulls for gull in flight))

    def test_a_pair_wheels_together_and_leaves_without_a_jump(self):
        rng = random.Random(3)
        for attempt in range(200):
            flight = gull_flight((8, 97), 0, rng)
            if len(flight) == 2 and flight[0].wheel_until:
                break
        else:
            self.fail('no wheeling pair')
        first, second = flight
        self.assertEqual((first.centre, first.width, first.turn), (second.centre, second.width, second.turn))
        for tick in range(1, max(first.wheel_until, second.wheel_until) + 60):
            for gull in flight:
                before = gull.x, gull.height()
                gull.advance(tick, rng)
                self.assertLessEqual(abs(gull.x - before[0]), 3.0)
                self.assertLessEqual(abs(gull.height() - before[1]), 1.0)
        self.assertFalse(first.wheel_until or second.wheel_until)


def sandy_air(rgb):
    """The beach's reading of a painting, without the native animations."""
    art = SimpleNamespace(background=Image.fromarray(rgb).convert('RGBA'),
                          foreground=Image.new('RGBA', (WIDTH, HEIGHT)))
    return beach_air(2, 1, art)


def prince(x, floor, action=15):
    return SimpleNamespace(x=x, floor=floor, height=0, action=action)


class CrabTests(unittest.TestCase):
    def setUp(self):
        # Darker sand too (the dunes' shadows), for its shadow and its hole.
        rgb = beach(330)
        rgb[10:20, 10:20], rgb[10:20, 30:40], rgb[10:20, 50:60] = (212, 182, 139), (183, 135, 66), (219, 190, 119)
        # And the painter's ramp of it, for the sand it throws out and heaps.
        for k, colour in enumerate(SAND_RAMP):
            rgb[10:20, 70 + 20 * k:80 + 20 * k] = colour
        self.air = sandy_air(rgb)

    def crab(self, seed=2):
        crabs = place_crabs(self.air, random.Random(seed))
        self.assertTrue(crabs)
        return crabs[0]

    def test_its_hole_is_in_the_dry_sand_above_the_waves(self):
        for seed in range(10):
            for crab in place_crabs(self.air, random.Random(seed)):
                self.assertGreater(crab.home_up, crab.shore.room[crab.home])
                x, y = crab.at(crab.home, crab.home_up)
                self.assertTrue(self.air.sand[y, x])
        # No shore big enough, no crab.
        self.assertEqual(place_crabs(sandy_air(beach(120)), random.Random(1)), [])

    def test_it_digs_out_eyes_first_climbs_out_then_goes_about_never_into_the_waves(self):
        crab, rng = self.crab(), random.Random(3)
        crab.until = 20
        states = []
        for tick in range(1, 1500):
            crab.advance(tick, self.air, None, rng)
            states.append(crab.state)
            self.assertLessEqual(abs(crab.column - crab.home), CRAB_RANGE)
            self.assertGreater(crab.up, crab.shore.room[crab.column])
        firsts = [state for index, state in enumerate(states) if not index or states[index - 1] != state]
        self.assertEqual(firsts[:5], ['buried', 'dig', 'peep', 'climb', 'stand'])
        self.assertEqual(states.count('climb'), CRAB_CLIMB)
        self.assertIn('scuttle', states)
        self.assertNotIn('flee', states)

    def test_digging_out_it_throws_sand_out_of_its_hole_and_heaps_it(self):
        crab, rng = self.crab(), random.Random(8)
        crab.until = 1
        hx, hy = crab.at(crab.home, crab.home_up)
        grains, opened, holes = 0, [], []
        for tick in range(1, 80):
            crab.advance(tick, self.air, None, rng)
            if crab.state == 'dig':
                holes.append(crab.hole)
                for grain in crab.grains:
                    # Damp sand, darker than the sand it is thrown over.
                    self.assertLess(sum(grain.colour), sum(SAND))
                pixels = crab.pixels(self.air, tick)
                grains += sum(y < hy for _x, y, _colour in pixels)
                self.assertTrue(all(colour not in CRAB_INKS.values() for _x, _y, colour in pixels))
            opened.append(crab.state)
        self.assertGreater(grains, 3)
        # Its hole opens up as it digs: from none at all to open.
        self.assertEqual(holes, sorted(holes))
        self.assertEqual(crab.hole, CRAB_HOLE_STEPS)
        self.assertIn('stand', opened)
        # Before it digs, nothing shows.
        buried = place_crabs(self.air, random.Random(2))[0]
        self.assertEqual(buried.pixels(self.air, 0), [])

    def test_in_its_hole_the_sand_fills_it_and_it_digs_out_again(self):
        crab, rng = self.crab(), random.Random(9)
        crab.state, crab.hole, crab.until, crab.fills = 'hidden', CRAB_HOLE_STEPS, 10 ** 6, 5
        seen = []
        for tick in range(1, 5 + CRAB_HOLE_STEPS * CRAB_FILL_STEP + 2):
            crab.advance(tick, self.air, None, rng)
            seen.append(crab.hole)
        self.assertEqual(crab.state, 'buried')
        self.assertEqual(seen, sorted(seen, reverse=True))
        self.assertEqual(sorted(set(seen), reverse=True), [3, 2, 1, 0])
        self.assertEqual(crab.pixels(self.air, tick), [])

    def test_climbing_out_and_going_in_it_shows_only_above_the_sand(self):
        crab, rng = self.crab(), random.Random(10)
        hx, hy = crab.at(crab.home, crab.home_up)
        crab.state, crab.hole = 'peep', CRAB_HOLE_STEPS
        crab.until = 1
        heights = []
        for tick in range(1, 1 + CRAB_CLIMB + 1):
            crab.advance(tick, self.air, None, rng)
            inked = [y for _x, y, colour in crab.pixels(self.air, tick) if colour in CRAB_INKS.values()]
            if crab.state == 'climb':
                self.assertLessEqual(max(inked), hy)
                heights.append(hy - min(inked))
        self.assertEqual(heights, sorted(heights))
        self.assertEqual(len(set(heights)), len(heights))

    def test_walking_it_leaves_tiny_tracks_that_fill_in(self):
        # The user, 2026-12-02: little footprints as it walks.
        crab, rng = self.crab(), random.Random(4)
        crab.state, crab.hole, crab.until = 'stand', CRAB_HOLE_STEPS, 1
        for tick in range(1, 400):
            crab.advance(tick, self.air, None, rng)
            if len(crab.tracks) >= 8:
                break
        tracks = list(crab.tracks)
        self.assertEqual(len(tracks), 8)
        # A dent every other column it went, on the sand, on two rows by turns.
        self.assertEqual(crab.strides // 2, len(tracks))
        for x, y, _made in tracks:
            self.assertTrue(self.air.sand[y, x])
        pairs = list(zip(tracks, tracks[1:]))
        self.assertGreaterEqual(sum(abs(b[0] - a[0]) == 2 for a, b in pairs), len(pairs) - 2)
        self.assertGreater(len({y for _x, y, _made in tracks}), 1)
        # As dark as a footprint's far wall, then a shade lighter at a time, then gone.
        hx, _hy = crab.at(crab.home, crab.home_up)
        x, y, made = next(track for track in tracks if abs(track[0] - hx) > 5)
        crab.state, crab.until, crab.fills = 'hidden', 10 ** 6, 0     # itself out of the way
        painted = tuple(int(v) for v in self.air.rgb[y, x])
        shades = []
        for stage in range(4):
            pixels = {(px, py): colour for px, py, colour in crab.pixels(self.air, made + CRAB_TRACK_HOLD + stage * CRAB_TRACK_FADE)}
            shades.append(pixels.get((x, y)))
        self.assertEqual(shades[0], self.air.shade(x, y, 'deep'))
        self.assertLess(sum(shades[0]), sum(painted))
        self.assertLessEqual(sum(shades[0]), sum(shades[1]))
        self.assertLessEqual(sum(shades[1]), sum(shades[2]))
        self.assertIsNone(shades[3])
        crab.advance(tracks[-1][2] + CRAB_TRACK_HOLD + 3 * CRAB_TRACK_FADE, self.air, None, rng)
        self.assertEqual(crab.tracks, [])
        # The user, 2026-12-02: gone much sooner than the Prince's prints, and those
        # whole 8 to 15 seconds were too long too.
        self.assertLessEqual(CRAB_TRACK_HOLD + 3 * CRAB_TRACK_FADE, 48)
        self.assertLess(CRAB_TRACK_HOLD + 3 * CRAB_TRACK_FADE, PRINT_HOLD[0])
        self.assertLess(PRINT_HOLD[1], 96)

    def test_the_prince_moving_near_sends_it_running_home(self):
        crab, rng = self.crab(), random.Random(4)
        for tick in range(1, 200):
            crab.advance(tick, self.air, None, rng)
        self.assertIn(crab.state, ('stand', 'scuttle'))
        x, y = crab.at()
        seen = []
        for tick in range(200, 260):
            crab.advance(tick, self.air, prince(x - 50 + (tick - 200), y - 20), rng, still=0)
            seen.append(crab.state)
        self.assertEqual(seen[0], 'alarm')
        self.assertIn('flee', seen)
        self.assertEqual(seen[seen.index('dive') - 1], 'flee')
        self.assertEqual(seen[-1], 'hidden')
        self.assertEqual((crab.column, crab.up), (crab.home, crab.home_up))
        # Its hole stays open for it.
        self.assertEqual(crab.hole, CRAB_HOLE_STEPS)

    def test_it_stays_in_while_he_moves_about_and_dares_out_when_he_stands_still(self):
        crab, rng = self.crab(), random.Random(5)
        x, y = crab.at()
        near = prince(x + 40, y - 20)
        for tick in range(1, 400):
            crab.advance(tick, self.air, near, rng, still=0)
            self.assertEqual(crab.state, 'buried')
        for tick in range(400, 400 + CRAB_CALM + 100):
            crab.advance(tick, self.air, near, rng, still=tick - 400)
        self.assertNotEqual(crab.state, 'hidden')

    def test_it_draws_its_hole_on_the_sand_and_itself_in_its_inks(self):
        crabs = Crabs(self.air, random.Random(6))
        inks = set(CRAB_INKS.values())
        shaded = lit = 0
        for tick in range(1, 300):
            crabs.advance(tick, None)
            for xs, ys, colours in crabs.pixels(tick):
                for x, y, colour in zip(xs.tolist(), ys.tolist(), map(tuple, colours.tolist())):
                    if colour not in inks:
                        # A shade of the sand: darker (its hole, its shadow, the grains it
                        # throws) or the sand it heaped, in the light.
                        self.assertTrue(self.air.sand[y, x] or any(
                            colour == grain.colour for crab in crabs.crabs for grain in crab.grains))
                        lighter = sum(colour) > sum(int(v) for v in self.air.rgb[y, x])
                        lit += lighter
                        shaded += not lighter
        self.assertGreater(shaded, 0)
        self.assertGreater(lit, 0)

    def test_packing_colours_round_trips(self):
        colours = numpy.array([[254, 222, 165], [0, 37, 70], [1, 2, 3]])
        self.assertTrue((unpack(pack(colours)) == colours).all())
        self.assertTrue(len(warm_colours(colours)) == 1)


class FishTests(unittest.TestCase):
    def test_a_fish_leaps_in_the_lagoon_and_leaves_rings(self):
        rgb = beach(240)
        rgb[110:135] = (0, 37, 70)    # the far sea, where no fish leaps
        air = sandy_air(rgb)
        fish = Fish(air, random.Random(7))
        fish.wait = 1
        fish.advance(1)
        (leap,) = fish.leaps
        self.assertGreaterEqual(leap.y, FISH_NEAREST_Y)
        self.assertFalse(air.deep[leap.y, leap.x])
        inks = set(FISH_INKS.values())
        drops = {drop.at(tick) for drop in leap.drops for tick in range(leap.born, leap.end)} - {None}
        flying = rings = 0
        for tick in range(1, leap.end):
            for xs, ys, colours in fish.pixels(tick):
                for x, y, colour in zip(xs.tolist(), ys.tolist(), map(tuple, colours.tolist())):
                    if colour in inks and 0 < tick - leap.born < leap.ticks or (x, y) in drops:
                        # The fish and the drops in the air over the water, not under its face.
                        self.assertLessEqual(y, leap.y)
                        flying += colour in inks
                    else:
                        self.assertTrue(air.open_water[y, x])
                        rings += tick > leap.born + leap.ticks
            fish.advance(tick + 1)
        self.assertGreater(flying, 0)
        self.assertGreater(rings, RING_TICKS)
        self.assertEqual(fish.leaps, [])

    def test_bigger_and_higher_the_nearer_it_leaps(self):
        sizes = {}
        for y in (210, 260, 340):
            size, _ticks, high, across = fish_size(y)
            pixels = len(FISH_POSES[size]['level'])
            sizes[y] = (pixels, high, across)
        near, middle, far = sizes[340], sizes[260], sizes[210]
        self.assertEqual([far[0] < middle[0] < near[0]], [True])
        self.assertLess(far[1][1], near[1][0])
        # Near the foot of the screen it is far more than the three pixels it was.
        self.assertGreaterEqual(near[0], 30)
        self.assertGreaterEqual(near[1][0], 12)

    def test_drops_thrown_up_where_it_leaves_and_comes_back(self):
        rgb = beach(240)
        fish = Fish(sandy_air(rgb), random.Random(11))
        fish.wait = 1
        fish.advance(1)
        (leap,) = fish.leaps
        out = [drop for drop in leap.drops if drop.born == leap.born]
        back = [drop for drop in leap.drops if drop.born == leap.born + leap.ticks]
        self.assertEqual(len(out), len(back))
        self.assertTrue(out)
        for drop in out + back:
            heights = [leap.y - drop.at(tick)[1] for tick in range(drop.born, drop.born + drop.ticks)]
            self.assertGreater(max(heights), 0)
            self.assertIsNone(drop.at(drop.born + drop.ticks))

    def test_no_lagoon_no_fish(self):
        rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
        rgb[:] = SAND
        rgb[110:135] = (0, 37, 70)
        fish = Fish(sandy_air(rgb), random.Random(1))
        for tick in range(1, 2000):
            fish.advance(tick)
            self.assertEqual(fish.leaps, [])


WOOD = (140, 90, 40)


def wooded_air(edge_row=330):
    """A beach with a block of wood on the sand, columns 100 to 139, rows 200 to 229."""
    rgb = beach(edge_row)
    rgb[200:230, 100:140] = WOOD
    return sandy_air(rgb)


def standing_gull(air, seed=1):
    gull = PerchGull(random.Random(seed), list(air.perches))
    tick = 0
    while gull.state != 'standing':
        tick += 1
        gull.advance(tick, None)
    return gull, tick


class PerchTests(unittest.TestCase):
    def test_a_gull_rests_on_the_middle_of_a_flat_top_of_wood(self):
        self.assertEqual(wooded_air().perches, ((120, 199, 230),))

    def test_none_where_there_is_no_lagoon(self):
        # Only a far shore, a pixel or two deep, as by the cave.
        self.assertEqual(wooded_air(edge_row=115).perches, ())

    def test_it_flies_in_from_off_the_screen_stands_and_flies_off(self):
        air = wooded_air()
        gull = PerchGull(random.Random(4), list(air.perches))
        seen, tick = ['away'], 0
        while len(seen) < 2 or seen[-1] != 'away':
            tick += 1
            gull.advance(tick, None)
            if seen[-1] != gull.state:
                seen.append(gull.state)
                if gull.state == 'coming':
                    self.assertFalse(0 <= gull.x < WIDTH)
                if gull.state == 'standing':
                    self.assertEqual((gull.x, gull.y), (120, 199))
            self.assertLess(tick, 3000)
        self.assertEqual(seen, ['away', 'coming', 'standing', 'leaving', 'away'])
        self.assertGreaterEqual(gull.until - tick, PERCH_AWAY[0])
        self.assertLessEqual(gull.until - tick, PERCH_AWAY[1])

    def test_as_big_as_its_place_in_the_picture(self):
        # The user, 2026-12-02: the resting gull looked too small.
        self.assertEqual(PERCH_SIZES, {'small': 7, 'medium': 10, 'big': 17})
        self.assertEqual(perch_size(PERCH_FEET_ROW), 'big')    # by his feet, a fifth of him
        self.assertEqual(perch_size(330), 'big')
        self.assertEqual(perch_size(193), 'medium')
        self.assertEqual(perch_size(165), 'small')
        for size, gull in PERCH_GULLS.items():
            # Resting, its belly where its feet were.
            self.assertEqual(max(dy for _dx, dy, _ink in gull['rest']), 0)
            self.assertNotIn('L', {ink for _dx, _dy, ink in gull['rest']})
        gull, _tick = standing_gull(wooded_air())
        self.assertEqual(gull.size(), 'big')     # the wood rests on row 230

    def test_on_wood_nearer_than_him_it_is_drawn_again_over_him(self):
        # The user, 2026-12-02: it flew in behind him to land on the raft in front of him.
        air = wooded_air()          # the wood rests on row 230
        base = Image.fromarray(beach(330)).convert('RGBA')
        for floor, over in ((226, True), (240, False)):
            ambience = BeachAmbience(1, air, random.Random(1))
            gull = ambience.perched
            for _tick in range(3000):
                ambience.advance(footing=Footing(450, 450, floor, True, False))
                ambience.draw(base)
                if gull.state == 'standing':
                    break
            self.assertEqual(gull.state, 'standing')
            self.assertEqual(bool(ambience.front), over)
            prince = Image.new('RGBA', base.size, (200, 0, 0, 255))
            drawn = numpy.asarray(ambience.over_actors(prince))
            xs, ys, colours = gull.pixels(ambience.world.tick)[0]
            self.assertEqual((drawn[ys, xs, :3] == colours).all(), over)
            # Once a draw.
            self.assertIs(ambience.over_actors(prince), prince)

    def test_flying_it_is_as_big_as_standing_and_flies_where_it_stood(self):
        # The user, 2026-12-02: flying it looked like the old small one, squashed.
        for size, gull in PERCH_GULLS.items():
            standing = gull['stand']
            body = [dy for _dx, dy, ink in standing if ink == 'w']
            for pose in ('up', 'level', 'down'):
                flying = gull[pose]
                self.assertGreaterEqual(len(flying), 0.75 * len(standing), (size, pose))
                width = max(dx for dx, _dy, _ink in flying) - min(dx for dx, _dy, _ink in flying) + 1
                self.assertGreaterEqual(width, max(dx for dx, _dy, _ink in standing)
                                        - min(dx for dx, _dy, _ink in standing) + 1, (size, pose))
                # Its belly where it is standing: no drop as it takes off.
                belly = [dy for _dx, dy, ink in flying if ink == 'w']
                self.assertLessEqual(abs(max(belly) - max(body)), 1, (size, pose))
            # The wings up and down reach well above and below its body.
            up, down = gull['up'], gull['down']
            self.assertGreaterEqual(max(body) - min(dy for _dx, dy, _ink in up), PERCH_SIZES[size] * 0.8)
            self.assertGreater(max(dy for _dx, dy, _ink in down), max(body))

    def test_braking_and_folding_keep_the_head_with_the_body(self):
        for base in (165, 193, 330):
            gull = PerchGull(random.Random(4), [(120, 160, base)])
            eyes = []
            touched = None
            for tick in range(1, 300):
                gull.advance(tick, None)
                if gull.state == 'away':
                    continue
                pose = gull.pose(tick)
                if gull.state == 'standing' and touched is None:
                    touched = tick
                if gull.born + gull.flight - tick <= 5:
                    eye = next(y for _, y, ink in PERCH_GULLS[gull.size()][pose] if ink == 'k')
                    eyes.append(round(gull.y) + eye)
                if touched is not None and pose == 'stand':
                    break
            self.assertIsNotNone(touched)
            self.assertEqual(pose, 'stand')
            self.assertEqual((gull.x, gull.y), (120, 160))
            self.assertLessEqual(max(abs(y - x) for x, y in zip(eyes, eyes[1:])), 2, eyes)

    def test_wingtips_come_down_to_the_tail_with_feet_planted(self):
        for size, poses in PERCH_GULLS.items():
            feet = {(x, y) for x, y, ink in poses['stand'] if ink == 'L'}
            for pose in beach_gull.TOUCH:
                planted = {(x, y) for x, y, ink in poses[pose] if ink == 'L'}
                self.assertEqual(planted, feet, (size, pose))
            # Follow the upper edge of the black tips behind the shoulder.
            frames = (beach_gull.BRAKE[-1], *beach_gull.TOUCH, 'stand')
            tips = [min(y for x, y, ink in poses[pose] if x < 0 and ink == 'K') for pose in frames]
            self.assertTrue(all(0 <= b - a <= 3 for a, b in zip(tips, tips[1:])), (size, tips))

    def test_approach_levels_out_with_flight_and_glide_poses(self):
        gull = PerchGull(random.Random(8), [(365, 242, 328)])
        start = gull.until
        gull.advance(start, None)
        poses = set()
        for age in range(1, gull.flight):
            gull.advance(start + age, None)
            poses.add(gull.pose(start + age))
            if age == gull.flight // 2:
                x, y = gull.start
                along = (gull.x - x) / (365 - x)
                descent = (gull.y - y) / (242 - y)
                self.assertGreater(along, descent + 0.1)
            self.assertLess(round(gull.y), 242)
        self.assertTrue({'up', 'down', 'glide', 'flare', 'land'} <= poses)

    def test_flee_from_either_side_then_level_out_without_accelerating_off_screen(self):
        for side in (-1, 1):
            gull, tick = standing_gull(wooded_air())
            gull.extent = 3 * WIDTH
            gull.x = 700
            gull.perch = (700, 199, 230)
            gull.facing = side
            gull.advance(tick + 1, prince(700 + 50 * side, 199))
            self.assertEqual((gull.state, gull.facing), ('leaving', -side))
            poses = set()
            for age in range(2, 55):
                x, y = gull.x, gull.y
                gull.advance(tick + age, None)
                poses.add(gull.pose(tick + age))
                self.assertLessEqual(gull.y, y)
                self.assertLessEqual(abs(gull.x - x), 6)
                self.assertLessEqual((gull.x - x) * side, 0)
            self.assertIn('glide', poses)
            self.assertLess(gull.y, 150)

    def test_aborted_approach_has_no_landing_or_turn_in_midair(self):
        gull = PerchGull(random.Random(5), [(120, 199, 230)])
        tick = gull.until
        gull.advance(tick, None)
        alarm = tick + gull.flight - 9
        for now in range(tick + 1, alarm):
            gull.advance(now, None)
        self.assertTrue(gull.pixels(alarm - 1))
        way = gull.facing
        gull.advance(alarm, prince(120, 199))
        self.assertEqual((gull.state, gull.facing), ('leaving', way))
        for now in range(alarm, alarm + 5):
            self.assertNotIn(gull.pose(now), ('land', 'settle', 'spring', 'turn'))
            self.assertNotIn('L', {ink for _, _, ink in PERCH_GULLS['big'][gull.pose(now)]})
            gull.advance(now + 1, None)

    def test_small_gestures_keep_feet_planted_and_drawing_consumes_no_random_numbers(self):
        gull, tick = standing_gull(wooded_air())
        poses = set()
        for age in range(6, 162):
            now = tick + age
            state = gull.rng.getstate()
            poses.add(gull.pose(now))
            gull.pixels(now)
            self.assertEqual(gull.rng.getstate(), state)
        self.assertTrue({'stand', 'look', 'preen'} <= poses)
        for size, art in PERCH_GULLS.items():
            def legs(name):
                return {(x, y) for x, y, ink in art[name] if ink == 'L'}

            for pose in poses:
                self.assertEqual(legs(pose), legs('stand'), (size, pose))
            for drawing in art.values():
                self.assertTrue({ink for _, _, ink in drawing} <= PERCH_INKS.keys())

    def test_it_flies_in_from_out_of_sight_of_his_room(self):
        # Its perch in the room next door, or in his: it never shows up in the middle of his.
        for seed in range(30):
            gull = PerchGull(random.Random(seed), [(WIDTH + 30, 199, 230), (2 * WIDTH - 30, 199, 230)])
            tick = 0
            while gull.state == 'away':
                tick += 1
                gull.advance(tick, None, origin=WIDTH)
            self.assertFalse(WIDTH - 14 < gull.x < 2 * WIDTH + 14)
            while gull.state == 'coming':
                tick += 1
                last = gull.x
                gull.advance(tick, None, origin=WIDTH)
                self.assertLess(abs(gull.x - last), 15)
            self.assertEqual(gull.state, 'standing')

    def test_drawn_only_in_its_rooms_place(self):
        gull, tick = standing_gull(wooded_air())
        gull.perch = (gull.perch[0] + WIDTH, *gull.perch[1:])
        gull.x += WIDTH
        self.assertEqual(gull.pixels(tick, 0), [])
        (xs, _ys, _colours), = gull.pixels(tick, WIDTH)
        self.assertTrue((abs(xs - 120) <= 10).all())

    def test_the_prince_moving_near_sends_it_off(self):
        air = wooded_air()
        gull, tick = standing_gull(air)
        gull.advance(tick + 1, prince(120 + PERCH_ALARM - 10, 199), still=40)
        self.assertEqual(gull.state, 'standing')
        gull.advance(tick + 2, prince(120 + PERCH_ALARM - 10, 199), still=0)
        self.assertEqual(gull.state, 'leaving')
        gull, tick = standing_gull(air, seed=2)
        gull.advance(tick + 1, prince(120 + PERCH_TOO_NEAR - 10, 199), still=40)
        self.assertEqual(gull.state, 'leaving')

    def test_none_comes_down_while_he_is_near(self):
        gull = PerchGull(random.Random(3), list(wooded_air().perches))
        for tick in range(1, 600):
            gull.advance(tick, prince(130, 199), still=0)
            self.assertEqual(gull.state, 'away')

    def test_it_draws_in_its_inks_on_the_screen(self):
        gull = PerchGull(random.Random(5), list(wooded_air().perches))
        inks, drew = set(PERCH_INKS.values()), False
        for tick in range(1, 1500):
            gull.advance(tick, None)
            for xs, ys, colours in gull.pixels(tick):
                drew = True
                self.assertTrue((0 <= xs).all() and (xs < WIDTH).all() and (0 <= ys).all() and (ys < HEIGHT).all())
                self.assertTrue({tuple(c) for c in colours.tolist()} <= inks)
        self.assertTrue(drew)


def lizard_on_a_ledge(seed=1, out=None):
    """A lizard on one flat ledge, columns 100 to 130 on row 200, its crevice at the left."""
    lizard = Lizard((Ledge.through(((100, 200), (130, 200)), -1),), random.Random(seed))
    if out is None:
        lizard.state, lizard.ledge, lizard.until = 'in', None, 20
    else:
        lizard.ledge, lizard.facing, lizard.x, lizard.state = lizard.ledges[0], 1, out, 'out'
        lizard.until, lizard.still_until, lizard.target, lizard.bobs = 10_000, 10_000, None, 0
    return lizard


def lizard_pixels(lizard):
    return [(x, y, tuple(colour)) for xs, ys, colours in lizard.pixels()
            for x, y, colour in zip(xs.tolist(), ys.tolist(), colours.tolist())]


class LizardTests(unittest.TestCase):
    def test_a_ledge_runs_through_its_points_and_has_its_crevice_past_one_end(self):
        ledge = Ledge.through(((10, 50), (12, 48), (16, 48)), 1)
        self.assertEqual(ledge.xs.tolist(), list(range(10, 17)))
        self.assertEqual(ledge.rows.tolist(), [50, 49, 48, 48, 48, 48, 48])
        self.assertEqual(ledge.hole, 17)
        self.assertEqual(Ledge.through(((10, 50), (16, 48)), -1).hole, 9)

    def test_only_by_the_cave(self):
        self.assertEqual(len(lizard_ledges(2, 0)), 3)
        self.assertEqual(lizard_ledges(2, 1), ())
        self.assertEqual(lizard_ledges(2, 2), ())
        lizard = Lizard((), random.Random(1))
        for tick in range(1, 500):
            lizard.advance(tick)
            self.assertEqual(lizard.pixels(), [])

    def test_it_peeps_comes_out_onto_its_ledge_and_goes_back_in(self):
        for seed in range(6):
            lizard = lizard_on_a_ledge(seed)
            states, tick = [lizard.state], 0
            while tick < 6000 and not (states[-1] == 'in' and 'home' in states):
                tick += 1
                lizard.advance(tick)
                if lizard.state != states[-1]:
                    states.append(lizard.state)
                drawn = lizard_pixels(lizard)
                columns = {x for x, _y, _colour in drawn}
                self.assertTrue(all(100 <= x <= 130 for x in columns))       # never past its crevice
                self.assertTrue(all(196 <= y <= 200 for _x, y, _colour in drawn))
                if lizard.state == 'peep':
                    self.assertLessEqual(len(columns), 2)                    # its head only
            self.assertIn('home', states)
            self.assertEqual(states[-1], 'in')
            self.assertIn('peep', states)

    def test_it_basks_doing_push_ups_and_darts_along(self):
        lizard = lizard_on_a_ledge(3, out=110)
        lizard.still_until = 1
        poses, places = set(), set()
        for tick in range(1, 3000):
            lizard.advance(tick)
            poses.add(lizard.pose())
            places.add(lizard.x)
            columns = [lizard.x - k * lizard.facing for k in range(LIZARD_LENGTH)]
            self.assertTrue(all(100 <= x <= 130 for x in columns))
        self.assertLessEqual({'stand', 'up', 'run', 'run2'}, poses)
        self.assertGreater(len(places), 3)

    def test_the_prince_moving_near_sends_it_running_in(self):
        lizard = lizard_on_a_ledge(out=120)
        lizard.advance(1, prince(120 + LIZARD_NEAR - 8, 226), still=60)
        self.assertEqual(lizard.state, 'out')
        lizard.advance(2, prince(120 + LIZARD_NEAR - 8, 226), still=0)
        self.assertEqual((lizard.state, lizard.speed, lizard.facing), ('home', LIZARD_FLEE, -1))
        tick = 2
        while lizard.state == 'home':
            tick += 1
            lizard.advance(tick, prince(150, 226))
        self.assertEqual(lizard.state, 'in')
        self.assertEqual(lizard.pixels(), [])

    def test_it_stays_in_while_he_moves_near_and_comes_out_when_he_stands_still(self):
        lizard = lizard_on_a_ledge()
        for tick in range(1, 400):
            lizard.advance(tick, prince(160 + tick % 2, 226), still=0)
            self.assertEqual(lizard.state, 'in')
        for still in range(LIZARD_CALM, LIZARD_CALM + 400):
            lizard.advance(400 + still, prince(160, 226), still=still)
        self.assertNotEqual(lizard.state, 'in')

    def test_it_draws_in_its_inks(self):
        lizard = lizard_on_a_ledge(out=115)
        self.assertTrue(lizard_pixels(lizard))
        self.assertTrue({colour for _x, _y, colour in lizard_pixels(lizard)} <= set(LIZARD_INKS.values()))


def feet(foot, floor=226, on_floor=True):
    return Footing(foot, foot, floor, True, False, grounded=on_floor)


# The painter's shades of the sand on the beach: the dunes' shadows and the lit sand.
SAND_RAMP = ((216, 171, 113), (236, 188, 134), (242, 205, 141), (254, 232, 175))


def ramped_air():
    """A beach with the painter's shades of the sand in it, and a lagoon."""
    rgb = beach(330)
    # Darker sand too (the dunes' shadows), and a grey-brown of the rocks.
    for k, colour in enumerate(SAND_RAMP + ((212, 182, 139), (175, 147, 97))):
        rgb[10:20, 10 + 20 * k:20 + 20 * k] = colour
    rgb[100:200, 300:400] = WATER
    return sandy_air(rgb)


class FootprintTests(unittest.TestCase):
    def setUp(self):
        self.air = ramped_air()

    def test_a_standing_jump_leaves_no_steps_between_takeoff_and_landing(self):
        # Level 2, starting at x=140. His height is still zero on frames 20-23.
        prints = Footprints(self.air, random.Random(1))
        prints.advance(1, feet(138))
        for action, foot in enumerate((153, 151, 148, 177), 20):
            prints.advance(action, Footing(foot, foot, 226, False, False, action=action, sequence=3))
        prints.advance(24, feet(223, on_floor=False))
        prints.advance(30, feet(304))
        self.assertEqual([mark.x for mark in prints.prints], [138, 304])

    def test_running_prints_follow_the_same_sole_as_the_dust(self):
        prints = Footprints(self.air, random.Random(1))
        for action, foot, down in ((8, 152, True), (9, 170, True), (12, 210, False)):
            prints.advance(action, Footing(foot, foot, 226, down, False, action=action))
        self.assertEqual([mark.x for mark in prints.prints], [170, 210])

    def test_running_jump_keeps_one_print_per_planted_boot(self):
        # Level 2, running right from x=45. The toe stays at x=117 on 34-36,
        # then near x=171 on 37-39, even as the support coordinate moves on.
        prints = Footprints(self.air, random.Random(1))
        for action, foot in enumerate((115, 116, 131, 171, 169, 190, 234, 264, 299, 329, 334), 34):
            prints.advance(action, Footing(foot, foot, 226, action < 39 or action == 44, False,
                                           action=action, sequence=4, grounded=not 40 <= action <= 43))
        self.assertEqual([(mark.born, mark.x) for mark in prints.prints], [(34, 115), (37, 171), (44, 334)])

    def test_a_print_where_his_foot_comes_down_on_the_sand(self):
        prints = Footprints(self.air, random.Random(1))
        prints.advance(1, feet(100))
        prints.advance(2, feet(103))                    # the same step
        prints.advance(3, feet(100 + PRINT_APART))
        prints.advance(4, feet(200, on_floor=False))    # in the air
        prints.advance(5, feet(350, floor=150))         # in the water
        prints.advance(6, feet(100 + 2 * PRINT_APART))
        self.assertEqual([(footprint.x, footprint.y, footprint.lower) for footprint in prints.prints],
                         [(100, 226, False), (100 + PRINT_APART, 226, True), (100 + 2 * PRINT_APART, 226, False)])

    def test_a_hollow_in_the_painters_shades_of_the_sand(self):
        # The user, 2026-12-02, of the first round's grey dashes: not convinced.
        self.assertEqual(ramp_shade(SAND, -0.15, self.air.warm), SAND_RAMP[0])
        self.assertEqual(ramp_shade(SAND, -0.07, self.air.warm), SAND_RAMP[1])
        self.assertEqual(ramp_shade(SAND, -0.045, self.air.warm), SAND_RAMP[2])
        self.assertEqual(ramp_shade(SAND, 0.0, self.air.warm), SAND_RAMP[3])
        prints = Footprints(self.air, random.Random(1))
        prints.advance(1, feet(100))
        prints.advance(2, feet(100 + 3 * PRINT_APART))
        first, second = prints.prints
        drawn = drawn_by(prints.pixels(2))
        for footprint in (first, second):
            top = footprint.y - 1 + footprint.lower
            rows = [sorted(x for (x, y) in drawn if y == row and abs(x - footprint.x) <= 5) for row in range(top, top + 3)]
            # Its far wall in shadow, its floor, the sand pushed up at its near edge lit.
            self.assertEqual([drawn[rows[k][0], top + k] for k in range(3)], [SAND_RAMP[0], SAND_RAMP[1], SAND_RAMP[3]])
            self.assertEqual(len(rows[1]), footprint.width)
            self.assertEqual((len(rows[0]), len(rows[2])), (footprint.width - 2, footprint.width - 2))
        self.assertNotIn((175, 147, 97), set(drawn.values()))

    def test_it_stays_a_while_then_fills_in_shallower_and_shorter(self):
        prints = Footprints(self.air, random.Random(2))
        prints.advance(1, feet(100))
        footprint = prints.prints[0]
        self.assertGreaterEqual(footprint.hold, PRINT_HOLD[0])
        self.assertEqual(footprint.rows(footprint.hold), footprint.rows(1))
        brightness = []
        for stage in range(len(PRINT_STAGES)):
            tick = 1 + footprint.hold + (stage - 1) * PRINT_FADE if stage else 1
            colours = drawn_by(prints.pixels(tick)).values()
            brightness.append(min(sum(colour) for colour in colours))
        self.assertEqual(brightness, sorted(brightness))
        self.assertLess(brightness[0], brightness[-1])
        for tick in range(2, footprint.hold + len(PRINT_STAGES) * PRINT_FADE + 2):
            prints.advance(tick, None)
        self.assertEqual(prints.prints, [])

    def test_none_on_the_quicksand(self):
        # The user, 2026-12-02: never prints on the quicksand.
        rgb = beach(330)
        rng = numpy.random.default_rng(1)
        patch = numpy.array(QUICKSAND, dtype=numpy.uint8)[rng.integers(len(QUICKSAND), size=(80, 200))]
        rgb[190:270, 150:350] = patch
        rgb[190:270, 150:350][rng.random((80, 200)) < 0.1] = SAND      # a few grains of plain sand
        quicksand = quicksand_mask(rgb)
        self.assertTrue(quicksand[200:260, 160:340].all())
        self.assertFalse(quicksand[:, :130].any() or quicksand[:, 370:].any() or quicksand[:170].any())
        art = SimpleNamespace(background=Image.fromarray(rgb).convert('RGBA'), foreground=Image.new('RGBA', (WIDTH, HEIGHT)))
        air = beach_air(2, 0, art, scene=SimpleNamespace(kind=6, first_shape=0, records=(), shapes={}))
        self.assertIsNotNone(air.quicksand)
        self.assertIsNone(beach_air(2, 1, art, scene=SimpleNamespace(kind=7, first_shape=0, records=(), shapes={}))
                          .quicksand)
        prints = Footprints(air, random.Random(1))
        for step, x in enumerate(range(20, 490, PRINT_APART)):
            prints.advance(step + 1, feet(x))
        xs = [footprint.x for footprint in prints.prints]
        self.assertTrue(xs)
        edges = numpy.nonzero(air.quicksand[226])[0]
        for x in xs:
            self.assertTrue(x < edges.min() - PRINT_CLEAR or x > edges.max() + PRINT_CLEAR)

    def test_only_the_newest_stay(self):
        prints = Footprints(self.air, random.Random(3))
        for step in range(PRINTS_KEPT + 10):
            prints.advance(step + 1, feet(10 + step * PRINT_APART % 480))
        self.assertLessEqual(len(prints.prints), PRINTS_KEPT)


SKY = (89, 150, 244)
BLADE = (16, 142, 13)


def dune_with_grass():
    """Sky above row 100, sand below, and a tuft of three blades rows 80 to 99."""
    rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
    rgb[:100], rgb[100:] = SKY, SAND
    for x in (200, 204, 208):
        rgb[80:100, x] = BLADE
    return rgb


class BreezeTests(unittest.TestCase):
    def test_the_top_of_a_tuft_bends_most_and_the_sky_fills_in(self):
        rgb = dune_with_grass()
        plants = find_plants(rgb, 2, 1)
        self.assertEqual([plant.x for plant in plants], [204])
        plant, = plants
        # A few blades at a time: the one at 200 on its own, those at 204 and 208 together,
        # each with the pixels it moves into.
        self.assertEqual(len(plant.parts), 2)
        for (part, bend, way), (xs, ys, _colours) in plant.changes.items():
            self.assertTrue(((xs < 203) if part == 0 else (xs >= 202)).all())
        # Rows 80 to 99, the lower half still, bending from three eighths of the way up the
        # rest: bent a pixel its top seven rows; bending two, two its top four and one the
        # next five.
        self.assertEqual(beach_ambience.BREEZE_FROM, 0.375)
        bends = ((1, {range(80, 87): 1}), (2, {range(80, 84): 2, range(84, 89): 1}))
        self.assertEqual({bend for _part, bend, _way in plant.changes}, set(range(1, BREEZE_BENDS + 1)))
        for bend, shifts in bends[:BREEZE_BENDS]:
            leant = rgb.copy()
            for part in range(2):
                xs, ys, colours = plant.changes[part, bend, 1]
                leant[ys, xs] = colours
            for y in range(80, 100):
                shift = next((by for rows, by in shifts.items() if y in rows), 0)
                for x in (200, 204, 208):
                    self.assertEqual(tuple(leant[y, x + shift]), BLADE)
                    if shift:
                        self.assertEqual(tuple(leant[y, x]), SKY)
            self.assertEqual((leant != rgb).any(axis=2).sum(), 2 * 3 * sum(len(rows) for rows in shifts))

    def test_moss_scattered_over_rocks_is_no_tuft(self):
        rgb = dune_with_grass()
        rgb[80:100] = SKY
        rgb[150:300:20, 100:200:9] = BLADE
        self.assertEqual(find_plants(rgb, 2, 1), ())

    def test_palms_only_by_the_cave(self):
        rgb = dune_with_grass()
        self.assertEqual(find_plants(rgb, 2, 0), ())        # no fronds about its crowns

    def test_a_gust_reaches_each_plant_in_turn_and_passes(self):
        plants = tuple(bare_plant(x) for x in (40, 440))
        breeze = Breeze(random.Random(1))
        breeze.join(plants)
        breeze.way, breeze.next = 1, 10
        first, full = {}, set()
        with mock.patch.object(beach_ambience, 'FLUTTER', 0):
            for tick in range(1, 200):
                bends = [plant.bends[0] for plant in plants]
                breeze.advance(tick)
                for plant, was in zip(plants, bends):
                    self.assertIn(plant.lean, (0, 1))
                    # A pixel at a time, never further than BREEZE_BENDS.
                    self.assertLessEqual(abs(plant.bends[0] - was), 1)
                    self.assertLessEqual(plant.bends[0], BREEZE_BENDS)
                    if plant.bends[0] == BREEZE_BENDS:
                        full.add(plant.x)
                    if plant.lean and plant.x not in first:
                        first[plant.x] = tick
            self.assertEqual(first[40], 10 + -(-40 // BREEZE_SPEED))
            self.assertEqual(first[440], 10 + -(-440 // BREEZE_SPEED))
            self.assertEqual(full, {40, 440})
            breeze.next = 10_000
            for tick in range(200, 300):
                breeze.advance(tick)
        self.assertEqual([plant.lean for plant in plants], [0, 0])
        self.assertEqual(breeze.pixels(), [])

    def test_it_ripples_through_a_crown_frond_by_frond(self):
        crown = bare_plant(200, parts=(150, 200, 250, 300))
        breeze = Breeze(random.Random(3))
        breeze.join((crown,))
        breeze.way, breeze.next = -1, 10
        first, apart = {}, False
        with mock.patch.object(beach_ambience, 'FLUTTER', 0):
            for tick in range(1, 120):
                breeze.advance(tick)
                for part, bend in enumerate(crown.bends):
                    if bend and part not in first:
                        first[part] = tick
                # Once the gust is on them all, some bent while others are not.
                apart |= len(first) == 4 and 0 < sum(1 for bend in crown.bends if bend) < 4
                self.assertEqual(len(breeze.pixels()), sum(1 for bend in crown.bends if bend))
        # From the right: the frond furthest right first.
        self.assertEqual([first[part] for part in range(4)],
                         [10 + -(-(WIDTH - x) // BREEZE_SPEED) for x in (150, 200, 250, 300)])
        self.assertTrue(apart)      # each on its own, not all bent as one
        self.assertEqual(crown.active(), [])

    def test_between_gusts_a_frond_now_and_then_flutters_a_pixel(self):
        crown = bare_plant(200, parts=(150, 200, 250))
        breeze = Breeze(random.Random(5))
        breeze.join((crown,))
        breeze.way, breeze.next = -1, 10 ** 6
        flutters, held = 0, 0
        for tick in range(1, 12 * 600):
            bends = list(crown.bends)
            breeze.advance(tick)
            self.assertLessEqual(max(crown.bends), 1)
            flutters += sum(1 for was, now in zip(bends, crown.bends) if now > was)
            held += sum(crown.bends)
            if any(crown.bends):
                self.assertEqual(crown.lean, -1)    # the way the breeze blows
        # About FLUTTER a tick, each FLUTTER_TICKS long.
        self.assertGreater(flutters, 12 * 600 * FLUTTER / 2)
        self.assertLess(flutters, 12 * 600 * FLUTTER * 2)
        self.assertGreaterEqual(held, flutters * FLUTTER_TICKS[0])
        self.assertLessEqual(held, flutters * FLUTTER_TICKS[1])

    def test_a_gust_on_a_fluttering_frond_bends_it_no_further_than_fully(self):
        crown = bare_plant(200, parts=(150, 200, 250))
        breeze = Breeze(random.Random(2))
        breeze.join((crown,))
        breeze.way, breeze.next = 1, 10
        crown.bends[:], crown.until[:] = [1, 1, 1], [10 ** 6] * 3
        with mock.patch.object(beach_ambience, 'FLUTTER', 0):
            for tick in range(1, 200):
                breeze.advance(tick)
                self.assertLessEqual(max(crown.bends), BREEZE_BENDS)
                breeze.pixels()             # every bend it takes has its pixels
                if tick == 20:
                    crown.until[:] = [0] * 3

    def test_a_gust_crosses_the_rooms_one_after_the_other(self):
        here, next_door = bare_plant(400), bare_plant(100)
        breeze = Breeze(random.Random(1), extent=2 * WIDTH)
        breeze.join((here,), 0)
        breeze.join((next_door,), WIDTH)
        breeze.way, breeze.next = -1, 10
        first = {}
        with mock.patch.object(beach_ambience, 'FLUTTER', 0):
            for tick in range(1, 200):
                breeze.advance(tick)
                for plant in (here, next_door):
                    if plant.lean and id(plant) not in first:
                        first[id(plant)] = tick
                self.assertEqual(len(breeze.pixels(0)), bool(here.lean))
                self.assertEqual(len(breeze.pixels(WIDTH)), bool(next_door.lean))
        # From the right: the room next door first, then his.
        self.assertEqual(first[id(next_door)], 10 + -(-(2 * WIDTH - WIDTH - 100) // BREEZE_SPEED))
        self.assertEqual(first[id(here)], 10 + -(-(2 * WIDTH - 400) // BREEZE_SPEED))


def sinking_at(x, action=58):
    """His footing as the game sinks him at x."""
    return Footing(x, x, 226, False, False, action=action, sequence=SINK_SEQUENCE)


class SinkingTests(unittest.TestCase):
    SAND = (238, 194, 119)

    def band(self, body=None):
        """The rows just over the cut: sand, and his body in columns body."""
        band = numpy.full((SINK_ROWS, WIDTH, 3), self.SAND, dtype=numpy.uint8)
        if body is not None:
            band[:, body] = (255, 0, 0)
        return band

    def drawn(self, sinking, body=None):
        sinking.under = self.band()
        parts = sinking.pixels_over(self.band(body))
        return {} if not parts else drawn_by(parts)

    def test_only_when_the_game_sinks_him(self):
        sinking = Sinking(random.Random(1))
        sinking.advance(1, None)
        sinking.advance(2, Footing(110, 110, 226, False, False, action=58, sequence=1))
        self.assertFalse(sinking.active)
        sinking.advance(3, sinking_at(110))
        self.assertTrue(sinking.active)
        # A splash of sand as he falls in.
        self.assertEqual(len(sinking.grains), SINK_SPLASH)

    def test_where_he_goes_in_a_lumpy_mound_of_sand_not_a_straight_cut(self):
        sinking = Sinking(random.Random(4))
        sinking.advance(1, sinking_at(110))
        sinking.grains = []
        pixels = self.drawn(sinking, slice(100, 121))
        self.assertTrue(set(pixels.values()) <= set(SINK_INKS.values()))
        columns = sorted({x for x, _y in pixels})
        self.assertEqual((columns[0], columns[-1]), (100 - SINK_SPREAD, 120 + SINK_SPREAD))
        tops = {x: min(y for c, y in pixels if c == x) for x in columns}
        bottoms = {x: max(y for c, y in pixels if c == x) for x in columns}
        # Over his body it covers him SINK_HIGH rows over the cut, lumpy, its top lit...
        over = [SINK_SURFACE - tops[x] for x in range(100, 121)]
        self.assertTrue(all(SINK_HIGH[0] <= rows <= SINK_HIGH[1] for rows in over))
        self.assertGreater(len(set(over)), 1)
        self.assertEqual(pixels[110, tops[110]], SINK_INKS['lit'])
        # ...and its front bulges out below the cut in the middle, not at its ends.
        self.assertGreater(bottoms[110], SINK_SURFACE)
        self.assertLessEqual(max(bottoms[columns[0]], bottoms[columns[-1]]), SINK_SURFACE)
        self.assertEqual(pixels[110, bottoms[110]], SINK_INKS['deep'])

    def test_it_boils_a_little_while_he_sinks(self):
        sinking = Sinking(random.Random(6))
        sinking.advance(1, sinking_at(110))
        first = self.drawn(sinking, slice(100, 121))
        changed = 0
        for tick in range(2, 14):
            sinking.advance(tick, sinking_at(110))
            sinking.grains = []
            now = self.drawn(sinking, slice(100, 121))
            changed += now != first
            first = now
        self.assertGreater(changed, 6)

    def test_once_he_is_under_the_sand_closes_over_him_and_the_hollow_fills_in(self):
        sinking = Sinking(random.Random(2))
        for tick in range(1, 6):
            sinking.advance(tick, sinking_at(110))
            self.drawn(sinking, slice(104, 117))
        sinking.advance(6, sinking_at(110, SINK_GONE))
        # A last few grains as the sand closes.
        self.assertEqual(sum(grain.born == 6 for grain in sinking.grains), SINK_CLOSE)
        hollow = drawn_by(sinking.pixels_under(6))
        self.assertTrue(set(hollow.values()) <= set(SINK_INKS.values()))
        self.assertEqual({y for _x, y in hollow}, {SINK_SURFACE - 1, SINK_SURFACE, SINK_SURFACE + 1})
        self.assertAlmostEqual(sum(x for x, _y in hollow) / len(hollow), 110, delta=1)
        # The mound goes down a row every SINK_SETTLE ticks, then is gone.
        rows = []
        for tick in range(7, 7 + SINK_SETTLE * (SINK_HIGH[1] + 1)):
            sinking.advance(tick, sinking_at(110, SINK_GONE))
            sinking.grains = []
            mound = self.drawn(sinking)
            rows.append(max((SINK_SURFACE - y for _x, y in mound), default=0))
        self.assertEqual(rows, sorted(rows, reverse=True))
        self.assertEqual(rows[-1], 0)
        # The hollow fills in as a footprint does.
        fade = beach_ambience.PRINT_FADE
        stages = [len(drawn_by(sinking.pixels_under(6 + SINK_HOLLOW + k * fade))) for k in range(len(SINK_HOLLOW_STAGES))]
        self.assertEqual(stages, sorted(stages, reverse=True))
        self.assertEqual(sinking.pixels_under(6 + SINK_HOLLOW + len(SINK_HOLLOW_STAGES) * fade), [])


def bare_plant(x, parts=None):
    """A plant of parts at parts (by default one at x), each changing a pixel."""
    nothing = (numpy.zeros(1, dtype=int), numpy.zeros(1, dtype=int), numpy.zeros((1, 3), dtype=numpy.uint8))
    count = 1 if parts is None else len(parts)
    return Plant(x, {(part, bend, way): nothing for part in range(count)
                     for bend in range(1, BREEZE_BENDS + 1) for way in (-1, 1)}, parts)


def drawn_by(parts):
    pixels = {}
    for xs, ys, colours in parts:
        for x, y, colour in zip(xs.tolist(), ys.tolist(), colours.tolist()):
            pixels[x, y] = tuple(colour)
    return pixels


def ramped_sky():
    """The painter's sky ramp in bands, darkest at the top, over sand."""
    rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
    rgb[:] = SAND
    for k, colour in enumerate(SKY_RAMP):
        rgb[11 * k:11 * (k + 1)] = colour
    return rgb


def glowed(sun, pulses):
    pixels = {}
    for xs, ys, colours in sun.pixels(pulses):
        for x, y, colour in zip(xs.tolist(), ys.tolist(), map(tuple, colours.tolist())):
            pixels[x, y] = colour
    return pixels


def ray_angle(x, y):
    """The angle of a pixel seen from the sun, from the top of the screen leftwards."""
    return math.atan2(y - SUN_AT[1], SUN_AT[0] - x)


# The palms' own greens, darkest first, and a yellower one.
PALM_GREENS = ((9, 44, 8), (5, 106, 4), (16, 142, 13), (14, 175, 14), (39, 209, 37), (40, 237, 38), (108, 175, 51))


def leafy_sky():
    """The ramped sky with a block of dark leaves by the top right corner, and the palms'
    lighter greens far off, in its lower left."""
    rgb = ramped_sky()
    rgb[20:40, 440:480] = PALM_GREENS[1]
    rgb[22:38:4, 444:476:3] = PALM_GREENS[0]
    for k, colour in enumerate(PALM_GREENS):
        rgb[100:104, 4 * k:4 * k + 4] = colour
    return rgb


def sunlit(rgb, pulses, plants=(), sun=None):
    """rgb with the sun over its sky and leaves (plants leaning as they lean)."""
    sun = sun or read_sun(rgb, sky_mask(rgb), None, grown(foliage_mask(rgb), LEAF_CLEAR), plants)
    pixels = rgb.copy()
    for xs, ys, colours in sun.pixels(pulses):
        pixels[ys, xs] = colours
    sun.leaves.light(pixels, pulses, plants)
    return pixels


class SunTests(unittest.TestCase):
    def test_the_sky_lightens_about_the_top_right_corner_the_sun_itself_never_shows(self):
        rgb = ramped_sky()
        sky = sky_mask(rgb)
        drawn = glowed(read_sun(rgb, sky), (0,) * len(SUN_RAYS))
        ramp = list(SKY_RAMP)
        for (x, y), colour in drawn.items():
            self.assertTrue(sky[y, x])
            self.assertGreater(ramp.index(colour), ramp.index(tuple(int(v) for v in rgb[y, x])))
        self.assertIn((WIDTH - 1, 0), drawn)
        self.assertNotIn((0, 0), drawn)
        self.assertFalse(any(x < WIDTH - SUN_RAY_REACH for x, _y in drawn))
        # The user, 2026-12-02: the rays as round 3 had them, the glow about them too,
        # only not the sun itself: nothing past the ramp's lightest blue, not even right
        # by the corner, and the glow between the rays.
        self.assertEqual(drawn[WIDTH - 1, 0], SKY_RAMP[-1])
        self.assertNotIn((250, 250, 250), drawn.values())
        between = (SUN_RAYS[1][0] + SUN_RAYS[2][0]) / 2
        spot = (round(SUN_AT[0] - 80 * math.cos(between)), round(SUN_AT[1] + 80 * math.sin(between)))
        self.assertIn(spot, drawn)

    def test_its_rays_brighten_and_dim_slowly(self):
        rgb = ramped_sky()
        sun = read_sun(rgb, sky_mask(rgb))
        dim, bright = (glowed(sun, (level,) * len(SUN_RAYS)) for level in (0, SUN_RAY_LEVELS))
        self.assertGreater(len(bright), len(dim))
        ramp = list(SKY_RAMP)
        self.assertTrue(any(ramp.index(colour) > ramp.index(dim[spot]) for spot, colour in bright.items() if spot in dim))
        # Along a ray only.
        for x, y in set(bright) - set(dim):
            self.assertLess(min(abs(ray_angle(x, y) - at) for at, _strength in SUN_RAYS), SUN_RAY_WIDTH)
        rays = tuple((ticks, 0.0) for ticks in SUN_RAY_TICKS)
        levels = [ray_pulses(tick, rays)[0] for tick in range(400)]
        self.assertGreater(max(levels), min(levels))
        self.assertLessEqual(max(abs(a - b) for a, b in zip(levels, levels[1:])), 1)

    def test_it_keeps_out_of_what_the_game_animates(self):
        rgb = ramped_sky()
        keep_out = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        keep_out[0:40, WIDTH - 40:] = True
        drawn = glowed(read_sun(rgb, sky_mask(rgb), keep_out), (SUN_RAY_LEVELS,) * len(SUN_RAYS))
        self.assertTrue(drawn)
        self.assertFalse(any(keep_out[y, x] for x, y in drawn))

    def test_the_leaves_it_falls_on_go_lighter_up_their_own_greens(self):
        # The user, 2026-12-02: the sun's light passing through the palms.
        rgb = leafy_sky()
        pulses = (SUN_RAY_LEVELS,) * len(SUN_RAYS)
        lit = sunlit(rgb, pulses)
        block = (slice(20, 40), slice(440, 480))
        before, after = rgb[block].reshape(-1, 3), lit[block].reshape(-1, 3)
        lighter = after.sum(axis=1) > before.sum(axis=1)
        self.assertGreater(lighter.mean(), 0.5)
        greens = {tuple(int(v) for v in colour) for colour in PALM_GREENS}
        for colour in map(tuple, after.tolist()):
            self.assertIn(colour, greens)
        # Never more than LEAF_MOST shades up.
        order = [colour for colour in PALM_GREENS[:-1]]
        for old, new in zip(map(tuple, before.tolist()), map(tuple, after.tolist())):
            if new in order and old in order:
                self.assertLessEqual(order.index(new) - order.index(old), LEAF_MOST)
        # Out of its reach, as it was.
        self.assertTrue((lit[100:104, :28] == rgb[100:104, :28]).all())
        # The sky about the leaves lit as the rest of it.
        ramp = list(SKY_RAMP)
        self.assertGreater(ramp.index(tuple(int(v) for v in lit[18, 470])), ramp.index(tuple(int(v) for v in rgb[18, 470])))

    def test_what_the_breeze_moves_is_lit_as_it_is_then(self):
        rgb = leafy_sky()
        foliage = foliage_mask(rgb)
        zone = numpy.zeros_like(foliage)
        zone[:60, 420:500] = True
        plant = beach_ambience.leaning(rgb, foliage, zone, 460, 0, 60)
        pulses = (7,) * len(SUN_RAYS)
        sun = read_sun(rgb, sky_mask(rgb), None, grown(foliage, LEAF_CLEAR), (plant,))
        leaned = rgb.copy()
        xs, ys, colours = plant.changes[0, 1, 1]
        leaned[ys, xs] = colours
        plant.way, plant.bends[0] = 1, 1
        lit = sunlit(leaned, pulses, (plant,), sun)
        # As if the picture were painted leaning so.
        fresh = sunlit(leaned, pulses)
        self.assertTrue((lit[ys, xs] == fresh[ys, xs]).all())
        self.assertTrue((lit[ys, xs] != leaned[ys, xs]).any(axis=1).any())
        plant.bends[0] = 0
        still = sunlit(rgb, pulses, (plant,), sun)
        self.assertTrue((still == sunlit(rgb, pulses)).all())

    def test_no_sky_no_glow(self):
        rgb = beach(200)
        self.assertIsNone(read_sun(rgb, sky_mask(rgb)))


class AmbienceTests(unittest.TestCase):
    def test_its_random_numbers_are_its_own(self):
        state = random.getstate()
        ambience = BeachAmbience(1, BeachAir(read_shores(beach(320))), random.Random(2))
        frame = Image.fromarray(beach(320)).convert('RGBA')
        for _ in range(100):
            ambience.advance()
            frame = ambience.draw(frame)
        self.assertEqual(random.getstate(), state)

    def test_the_sand_is_wet_in_places_on_coming_in(self):
        ambience = BeachAmbience(1, BeachAir(read_shores(beach(320))), random.Random(3))
        self.assertGreater(sum(int(surf.wet.sum()) for surf in ambience.surf), 0)

    def test_drawing_leaves_the_frame_alone_and_keeps_its_mode(self):
        ambience = BeachAmbience(1, BeachAir(read_shores(beach(320))), random.Random(3))
        frame = Image.fromarray(beach(320)).convert('RGBA')
        before = frame.tobytes()
        drawn_frame = ambience.draw(frame)
        self.assertEqual(frame.tobytes(), before)
        self.assertEqual(drawn_frame.mode, 'RGBA')


class WorldTests(unittest.TestCase):
    """The user, 2026-12-02: the beach's effects as if all its rooms were one, as in the
    ruins."""

    def test_each_room_goes_on_while_he_is_in_another(self):
        world = BeachWorld((0, 1, 2), random.Random(1))
        first = world.enter(1, ramped_air())
        for _ in range(5):
            first.advance(footing=Footing(200, 200, 226, True, False))
        self.assertEqual(len(first.footprints.prints), 1)
        second = world.enter(2, ramped_air())
        for _ in range(10):
            second.advance(footing=Footing(300, 300, 226, True, False))
        # Coming back: the same room, its clock and its prints gone on meanwhile.
        self.assertIs(world.enter(1, ramped_air()), first)
        self.assertEqual((first.tick, second.tick, world.tick), (15, 10, 15))
        self.assertEqual(len(first.footprints.prints), 1)
        self.assertEqual(len(second.footprints.prints), 1)
        for _ in range(PRINT_HOLD[1] + len(PRINT_STAGES) * PRINT_FADE):
            second.advance(footing=Footing(300, 300, 226, True, False))
        self.assertEqual(first.footprints.prints, [])

    def test_the_resting_gull_and_the_breeze_know_every_room_read(self):
        world = BeachWorld((0, 1, 2), random.Random(1))
        world.enter(1, wooded_air())
        world.enter(2, wooded_air())
        self.assertEqual(world.perched.perches, [(WIDTH + 120, 199, 230), (2 * WIDTH + 120, 199, 230)])
        self.assertIs(world.enter(2, wooded_air()).perched, world.perched)
        self.assertEqual(world.gulls.extent, 3 * WIDTH)

    def test_his_footing_is_placed_across_the_beach(self):
        world = BeachWorld((0, 1, 2), random.Random(1))
        world.enter(1, wooded_air())
        here = world.enter(2, wooded_air())
        seen = []
        world.perched.advance = lambda tick, footing, still=0, origin=0: seen.append((footing.x, origin))
        here.advance(footing=Footing(100, 104, 226, True, False))
        self.assertEqual(seen, [(2 * WIDTH + 100, 2 * WIDTH)])


class DesertTests(unittest.TestCase):
    def scene(self, enabled):
        renderer = Mock()
        return SimpleNamespace(cave_ambience_enabled=enabled, level_renderer=renderer, room_id=1,
                               level_map=None, terrain_motion=None, ledge_hanging=False, ledge_climbing=False,
                               sequence_state=None)

    def test_level_two_moves_the_beach_only_while_the_ambience_is_on(self):
        from pop2.environments import Desert

        for enabled in (False, True):
            scene = self.scene(enabled)
            Desert(scene).advance_ambience()
            self.assertEqual(scene.level_renderer.advance_ambience.called, enabled)


@unittest.skipUnless(DESERT_INSTALLED, 'Imported desert resources required')
class LevelTwoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        level = LevelDefinition.read(load_resource_file('Prince.rsrc'), 2)
        cls.renderer = renderer = LevelRenderer(level, preload_room=False)
        read, cls.kind = renderer.ambience_kind()
        cls.air, cls.pictures = {}, {}
        for room in (0, 1, 2):
            art = renderer.room(room)
            cls.air[room] = read(2, room, art)
            cls.pictures[room] = numpy.asarray(Image.alpha_composite(art.background, art.foreground).convert('RGB'))

    def test_level_two_is_the_beach(self):
        self.assertEqual(self.kind, self.renderer.beach_room)

    def test_the_shore_he_starts_on_meets_the_water(self):
        front = max(self.air[1].shores, key=lambda shore: len(shore.xs))
        self.assertEqual(front.step, -1)
        self.assertLessEqual(front.xs.min(), 40)
        self.assertGreaterEqual(front.xs.max(), 360)
        rgb = self.pictures[1]
        beyond = rgb[front.ys + 1, front.xs]
        self.assertGreater((beyond == WATER).all(axis=1).mean(), 0.95)

    def test_the_far_shore_and_the_far_beach(self):
        steps = sorted((shore.step, len(shore.xs)) for shore in self.air[2].shores)
        self.assertEqual([step for step, _count in steps], [-1, 1, 1])
        self.assertGreater(max(count for step, count in steps if step == -1), 300)

    def test_by_the_cave_only_the_far_lagoon(self):
        self.assertTrue(self.air[0].shores)
        for shore in self.air[0].shores:
            self.assertLess(shore.ys.max(), 140)
            self.assertLessEqual(shore.room.max(), 2)

    def test_no_wave_over_the_planks_or_the_rock(self):
        for room in (1, 2):
            keep_out = beach_ambience.animation_boxes(self.renderer.desert_rooms[room])
            self.assertTrue(keep_out.any())
            ambience = BeachAmbience(room, self.air[room], random.Random(room))
            for _ in range(300):
                ambience.advance()
                for surf in ambience.surf:
                    for xs, ys, _colours in surf.pixels(ambience.tick):
                        self.assertFalse(keep_out[numpy.asarray(ys), numpy.asarray(xs)].any())

    def test_its_water_and_foam_are_the_beachs_palette(self):
        from pop2.render_opening import decode_ctbl, load_resource_file

        palette = decode_ctbl(load_resource_file('Desert.rsrc')['CTBL'][3500]['data'])
        self.assertTrue(OURS <= {tuple(colour[:3]) for colour in palette.values()})
        colours = {tuple(colour[:3]) for colour in palette.values()}
        for inks in (CRAB_INKS, GULL_INKS, FISH_INKS, PERCH_INKS, LIZARD_INKS, SINK_INKS):
            self.assertTrue(set(inks.values()) <= colours)

    def test_the_lizard_basks_on_the_boulders_by_the_cave(self):
        self.assertEqual(self.air[1].ledges, ())
        self.assertEqual(self.air[2].ledges, ())
        rgb = self.pictures[0].astype(int)
        for ledge in self.air[0].ledges:
            # Warm rock (or its dark outline) under its feet, not the sky or the mountains.
            rock = numpy.zeros(len(ledge.xs), dtype=bool)
            for down in (1, 2):
                under = rgb[ledge.rows + down, ledge.xs]
                rock |= ((under[:, 0] > under[:, 1] + 10) & (under[:, 0] > under[:, 2] + 40)) | (under.sum(axis=1) < 150)
            self.assertGreater(rock.mean(), 0.75)
            self.assertGreaterEqual(len(ledge.xs), LIZARD_LENGTH + 6)

    def test_the_palms_by_the_cave_and_the_grass_on_the_dunes(self):
        self.assertEqual(len(self.air[0].plants), 3)
        self.assertEqual(len(self.air[1].plants), 3)
        self.assertEqual(self.air[2].plants, ())
        for room in (0, 1):
            rgb = self.pictures[room]
            for plant in self.air[room].plants:
                self.assertGreater(len(plant.parts), 1)
                for way in (-1, 1):
                    for bend in range(1, BREEZE_BENDS + 1):
                        changes = [plant.changes[part, bend, way] for part in range(len(plant.parts))]
                        xs, ys, colours = (numpy.concatenate(values) for values in zip(*changes))
                        self.assertTrue(len(xs))
                        # Each changed pixel takes one up to bend pixels upwind of it, the
                        # tips the furthest.
                        upwind = [(rgb[ys, xs - way * by] == colours).all(axis=1) for by in range(1, bend + 1)]
                        self.assertTrue(numpy.logical_or.reduce(upwind).all())
                        self.assertTrue(upwind[-1].any())

    def test_the_quicksand_by_the_cave_and_no_other(self):
        self.assertIsNone(self.air[1].quicksand)
        self.assertIsNone(self.air[2].quicksand)
        quicksand = self.air[0].quicksand
        # On his floor it lies between the sand by the cave and the sand by the lagoon.
        self.assertTrue(quicksand[226, 160:420].all())
        self.assertFalse(quicksand[226, :100].any() or quicksand[226, 470:].any())
        self.assertFalse(self.air[0].off_quicksand(300, 226))
        self.assertTrue(self.air[0].off_quicksand(480, 226))

    def test_gulls_rest_on_the_wood_by_the_lagoons_not_by_the_cave(self):
        self.assertEqual(self.air[0].perches, ())
        for room in (1, 2):
            self.assertGreaterEqual(len(self.air[room].perches), 3)
            rgb = self.pictures[room]
            r, g, b = (rgb[..., channel].astype(int) for channel in range(3))
            wood = (r > b + 40) & ~beach_ambience.sand_mask(rgb) & (r + g + b < 560)
            for x, feet, base in self.air[room].perches:
                # Wood under its feet (the top is the highest of three columns), none at them.
                self.assertTrue(wood[feet + 1, x - 1:x + 2].any())
                self.assertFalse(wood[feet, x - 1:x + 2].any())
                self.assertGreater(base, feet)

    def test_the_sun_lights_the_sky_from_the_top_right_and_the_palms_by_the_cave(self):
        pulses = (SUN_RAY_LEVELS,) * len(SUN_RAYS)
        for room in (1, 2):
            sun = self.air[room].sun
            drawn = glowed(sun, pulses)
            self.assertGreater(len(drawn), 2000)
            self.assertTrue(set(drawn.values()) <= set(SKY_RAMP))
            self.assertTrue(all(math.hypot(x - SUN_AT[0], y - SUN_AT[1]) < SUN_RAY_REACH for x, y in drawn))
        # By the cave the sky part never touches what the breeze moves: the leaves' light
        # does, lighting the palms' crowns as they are each frame.
        sun = self.air[0].sun
        moved = {(x, y) for plant in self.air[0].plants for change in plant.changes.values()
                 for x, y in zip(*(values.tolist() for values in change[:2]))}
        self.assertFalse(moved & set(glowed(sun, pulses)))
        painted = self.pictures[0]
        lit = painted.copy()
        sun.leaves.light(lit, pulses, self.air[0].plants)
        foliage = foliage_mask(painted)
        changed = (lit != painted).any(axis=2)
        self.assertGreater((changed & foliage).sum(), 500)
        # Each a brighter green (its brightest channel higher), as a sunlit leaf.
        self.assertTrue((lit[changed & foliage].max(axis=1) > painted[changed & foliage].max(axis=1)).all())

    def test_the_renderer_draws_it_behind_the_actors(self):
        renderer = self.renderer
        frame = Image.fromarray(self.pictures[1]).convert('RGBA')
        changed = False
        for _ in range(120):
            renderer.advance_ambience(1, None)
            changed |= renderer.ambient_layer(frame, 1).tobytes() != frame.tobytes()
        self.assertIsInstance(renderer.ambience, BeachAmbience)
        self.assertTrue(changed)

    def test_the_renderer_keeps_each_room_as_he_left_it(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        for room in (0, 1, 2):
            renderer.rooms[room] = self.renderer.rooms[room]
            renderer.ambience_air[room] = self.air[room]
        renderer.advance_ambience(1, None)
        first = renderer.ambience
        renderer.advance_ambience(2, None)
        renderer.advance_ambience(1, None)
        self.assertIs(renderer.ambience, first)
        self.assertEqual(first.tick, 3)
        self.assertEqual(set(renderer.beach_world.rooms), {1, 2})


if __name__ == '__main__':
    unittest.main()
