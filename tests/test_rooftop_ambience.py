"""The optional ambience of level one's palace and rooftops (a port addition): read
from each room's painting, drawn in the rooftops' own colours, never touching the game."""

import math
import random
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy
from PIL import Image

from pop2 import market_cat, palace_doves, rooftop_ambience as roof
from pop2.cavern_ambience import CAREFUL_STEP_SEQUENCES, Footing
from pop2.paths import ASSET_DIR
from pop2.rooftop_ambience import (
    BIRD_POSES, DOVE, FLEE_RUNNING, GUARD_AFTER, HEIGHT, KITE, OPENING_DOVES, PIGEON, REACT,
    SHARD_GLINTS, SKY_RAMP, SITTING_REACT, WIDTH, WINDOW_BOX, Bird, Clouds, Flock, Kites, RooftopAir,
    Kick, RooftopAmbience, RooftopEvents, RooftopWorld, Splinters, Window, WindowScene, find_perches, hard_landing,
    level_layout,
    sky_steps, window_glass,
)

ROOFTOPS_INSTALLED = all((ASSET_DIR / name).is_file() for name in ('Rooftops.rsrc', 'Prince.rsrc', 'Guard.rsrc'))

PLASTER = (247, 244, 234)
RAIL_TOP, RAIL_BOTTOM = 212, 240
TIP_X, TIP_TOP = 150, 206


def painted_room():
    """(rgb, front, covered) of a room: the painted sky above, a lit plaster rail in front
    of the characters on floor 1 from column 100 to 400 with a finial at column 150."""
    rgb = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
    band = HEIGHT // len(SKY_RAMP) + 1
    for place, colour in enumerate(SKY_RAMP):
        rgb[place * band:(place + 1) * band] = colour
    front = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
    front[RAIL_TOP:RAIL_BOTTOM, 100:401] = True
    front[TIP_TOP:RAIL_TOP, TIP_X - 1:TIP_X + 2] = True
    rgb[front] = PLASTER
    return rgb, front, {1: front.copy(), 0: front.copy()}


def rooftop_air(room=0, window=None, doves=None, edge=()):
    rgb, front, covered = painted_room()
    steps = sky_steps(rgb)
    shards = window_glass(window) if window is not None else ()
    lips = (roof.PlasterLip(225, 104, 0, -1),) if room == 14 else ()
    return RooftopAir(room, steps, find_perches(rgb, steps, front, covered), covered, window, shards, doves, edge, lips=lips)


def test_window():
    """A window of the dark of the room, columns 6 to 11 of the box, and the curtain hanging
    beside it, columns 12 to 25."""
    left, top, right, bottom = WINDOW_BOX
    inside = numpy.zeros((bottom - top, right - left), dtype=bool)
    inside[10:80, 6:26] = True
    dark, drape = inside.copy(), inside.copy()
    dark[:, 12:] = False
    drape[:, :12] = False
    return Window(WINDOW_BOX, inside, top + 80, left + 16, dark=dark, drape=drape,
                  dark_rows=numpy.zeros((bottom - top, 3), dtype=numpy.uint8))


def test_edge():
    """Tips down a slope, as the balcony's right edge."""
    return tuple(roof.Perch(x, x, 214 + (x - roof.EDGE_SPOTS[0]) * 2 // 3, -1, True) for x in roof.EDGE_SPOTS)


def running(x, step=-6, floor=226):
    """Footings of him running from x, a step a tick."""
    while True:
        yield Footing(x, x, floor, True, False)
        x += step


def perched_in(world, room):
    return [bird for bird in world.flock.birds if bird.state == 'perched' and bird.perch[0] == room]


class SpriteTests(unittest.TestCase):
    def test_each_pose_faces_both_ways_about_its_middle(self):
        for pictures in (PIGEON, DOVE):
            for name in BIRD_POSES:
                right, left = pictures[name, 1], pictures[name, 0]
                self.assertEqual(sorted((-dx, dy, rgb) for dx, dy, rgb in right), sorted(left))

    def test_flying_it_is_as_big_as_standing(self):
        # The wing needs a readable silhouette even when edge-on.
        def size(picture):
            xs = [dx for dx, _dy, _rgb in picture]
            ys = [dy for _dx, dy, _rgb in picture]
            return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1

        stand = size(PIGEON['stand', 1])
        for name in ('up', 'level', 'down', 'glide'):
            width, height = size(PIGEON[name, 1])
            self.assertGreaterEqual(width, stand[0])
            self.assertGreaterEqual(height, 5)
        self.assertTrue(all(len(KITE[name, facing]) >= 15 for name, facing in KITE))

    def test_the_doves_are_smaller_than_the_pigeons(self):
        # White doves can be smaller than pigeons against the blue sky.
        def size(picture):
            xs = [dx for dx, _dy, _rgb in picture]
            ys = [dy for _dx, dy, _rgb in picture]
            return max(xs) - min(xs) + 1, max(ys) - min(ys) + 1

        for name in BIRD_POSES:
            dove, pigeon = size(DOVE[name, 1]), size(PIGEON[name, 1])
            self.assertLess(dove[0], pigeon[0], name)
            self.assertLess(dove[1] * dove[0], pigeon[1] * pigeon[0], name)


class ReadingTests(unittest.TestCase):
    def test_birds_stand_on_the_rail_and_the_finial_not_on_the_sky(self):
        air = rooftop_air()
        tips = [perch for perch in air.perches if perch.tip]
        ledges = [perch for perch in air.perches if not perch.tip]
        self.assertEqual([(perch.x0, perch.y, perch.row) for perch in tips], [(TIP_X, TIP_TOP, 1)])
        # The finial breaks the rail's top in two.
        self.assertEqual(sorted((perch.x0, perch.x1, perch.y) for perch in ledges),
                         [(104, TIP_X - 2 - 4, RAIL_TOP), (TIP_X + 2 + 4, 396, RAIL_TOP)])
        for perch in ledges:
            spots = perch.spots()
            self.assertTrue(all(perch.x0 <= spot <= perch.x1 for spot in spots))
            self.assertTrue(all(b - a >= roof.BIRDS_APART - 1 for a, b in zip(spots, spots[1:])))

    def test_a_dark_top_or_one_with_something_close_over_it_holds_no_bird(self):
        rgb, front, covered = painted_room()
        rgb[front] = (90, 70, 60)
        self.assertEqual(find_perches(rgb, sky_steps(rgb), front, covered), ())
        rgb, front, covered = painted_room()
        # Scenery a few rows over the rail: no room for a bird under it.
        front[RAIL_TOP - 6:RAIL_TOP - 4, 100:401] = True
        rgb[front] = PLASTER
        ledges = [perch for perch in find_perches(rgb, sky_steps(rgb), front, covered) if perch.y == RAIL_TOP]
        self.assertEqual(ledges, [])

    def test_only_the_painted_ramp_is_sky(self):
        rgb, _front, _covered = painted_room()
        steps = sky_steps(rgb)
        self.assertEqual(steps[0, 0], 0)
        self.assertEqual(steps[RAIL_TOP + 1, 200], -1)
        rgb[:20] = (68, 104, 254)       # a blue of the palace's tiles, not of the sky
        self.assertTrue((sky_steps(rgb)[:20] == -1).all())


class FlockTests(unittest.TestCase):
    def world(self, seed=1):
        world = RooftopWorld({0: (0, 0), 1: (-WIDTH, 0)}, random.Random(seed), room_birds=True)
        here, there = world.enter(0, rooftop_air(0)), world.enter(1, rooftop_air(1))
        return world, here, there

    def test_only_the_escapes_doves_for_now(self):
        # No additional flocks between the palace and the market.
        world = RooftopWorld({3: (0, 0), 0: (WIDTH, 0), 1: (-WIDTH, 0)}, random.Random(1))
        world.enter(3, rooftop_air(3, test_window(), doves=(0, WIDTH), edge=test_edge()))
        world.enter(0, rooftop_air(0, doves=(0, WIDTH)))
        world.enter(1, rooftop_air(1))
        self.assertEqual(perched_in(world, 0) + perched_in(world, 1), [])
        self.assertGreaterEqual(len(perched_in(world, 3)), OPENING_DOVES[0])

    def test_each_room_has_a_few_pigeons_on_its_perches_from_the_start(self):
        world, here, _there = self.world()
        for room in (0, 1):
            birds = perched_in(world, room)
            self.assertGreaterEqual(len(birds), roof.PIGEONS_A_ROOM[0])
            self.assertLessEqual(len(birds), roof.PIGEONS_A_ROOM[1])
            self.assertTrue(all(bird.kind == 'pigeon' for bird in birds))
        # Feet on the row over the stone.
        bird = perched_in(world, 0)[0]
        perch = here.air.perches[bird.perch[1]]
        self.assertEqual(bird.y, perch.y - 1)

    def test_him_running_by_sends_them_off_to_the_room_next_door_and_his_stays_empty(self):
        world, here, there = self.world()
        birds = perched_in(world, 0)
        start = int(min(bird.x for bird in birds)) + FLEE_RUNNING // 2
        steps = running(start + 6)
        here.advance(footing=next(steps))
        for _tick in range(REACT[1] + SITTING_REACT + 2):
            here.advance(footing=next(steps))
        near = [bird for bird in birds if abs(bird.x - start) < FLEE_RUNNING - 20]
        self.assertTrue(near)
        self.assertTrue(all(bird.state != 'perched' for bird in near))
        # Then he stands still far off; they settle away from him, none where they were.
        still = Footing(30, 30, 226, True, False)
        for _tick in range(300):
            here.advance(footing=still)
        self.assertTrue(all(bird.state in ('perched', 'gone') or bird not in world.flock.birds for bird in near))
        landed = [bird for bird in near if bird in world.flock.birds]
        self.assertTrue(all(bird.perch[0] == 1 or abs(bird.x - 30) >= roof.REFUGE_APART for bird in landed))
        # Back in the room next door later: the birds there are as they settled.
        self.assertIs(world.enter(1, rooftop_air(1)), there)

    def test_stepping_carefully_or_standing_still_he_can_come_close(self):
        careful = min(CAREFUL_STEP_SEQUENCES)
        for sequence, flees in ((careful, False), (-1, True)):
            world, here, _there = self.world()
            bird = min(perched_in(world, 0), key=lambda bird: bird.x)
            x = int(bird.x) - 50
            # Up to a little nearer than a man walking would frighten it (the bird may
            # shuffle a few pixels along its rail meanwhile).
            while x < bird.x - roof.FLEE_NEAR + 3:
                here.advance(footing=Footing(x, x, 226, True, False, sequence=sequence))
                x += 2
            x -= 2      # Where he stopped.
            for _tick in range(30):
                here.advance(footing=Footing(x, x, 226, True, False))
            self.assertEqual(bird.state != 'perched', flees)

    def test_one_going_up_takes_those_beside_it_up_too(self):
        world, _here, _there = self.world()
        flock = world.flock
        perch = perched_in(world, 0)[0].perch
        first = Bird('pigeon', 100.0, 200.0, perch=perch)
        beside = Bird('pigeon', 100.0 + roof.FLOCK_NEAR[0], 200.0, perch=perch)
        apart = Bird('pigeon', 100.0 + 2 * roof.FLOCK_NEAR[0] + 2, 200.0, perch=perch)
        next_door = Bird('pigeon', 110.0, 200.0, perch=(1,) + perch[1:])
        flock.birds = [first, beside, apart, next_door]
        # Only the first is near enough to what frightens them.
        flock.advance(0, [(100.0, 200.0, 2)], 100.0)
        up = [bird.fright is not None or bird.state != 'perched' for bird in flock.birds]
        self.assertEqual(up, [True, True, False, False])

    def test_far_flying_birds_are_only_on_the_sky_near_ones_over_the_rail(self):
        world, here, _there = self.world()
        flock = world.flock
        far = Bird('pigeon', 200.0, float(RAIL_TOP + 6), state='flying', pose='level')
        near = Bird('pigeon', 300.0, float(RAIL_TOP + 6), state='flying', pose='level', near=True)
        flock.birds = [far, near]
        behind, ahead = flock.pictures((0, 0), here.sky, 1)
        self.assertEqual(ahead, [])
        far_xs, far_ys, _colours = behind[0]
        self.assertTrue(here.sky[far_ys, far_xs].all())
        near_xs, near_ys, _colours = behind[1]
        self.assertFalse(here.sky[near_ys, near_xs].all())

    def test_a_bird_on_the_rail_is_drawn_over_him_on_that_floor_or_a_higher_one(self):
        world, here, _there = self.world()
        bird = perched_in(world, 0)[0]
        world.flock.birds = [bird]
        self.assertEqual(len(world.flock.pictures((0, 0), here.sky, 1)[1]), 1)
        self.assertEqual(world.flock.pictures((0, 0), here.sky, 2)[1], [])

    def test_flying_birds_keep_apart(self):
        flock = Flock(random.Random(1), {0: (0, 0)})
        flock.birds = [Bird('dove', 100.0, 100.0, state='flying'), Bird('dove', 103.0, 101.0, state='flying')]
        for _tick in range(12):
            flock.keep_apart()
        first, second = flock.birds
        self.assertFalse(abs(first.x - second.x) < roof.BIRD_ROOM[0] and abs(first.y - second.y) < roof.BIRD_ROOM[1])


class OpeningTests(unittest.TestCase):
    """The palace flock takes off when the Prince breaks through the window."""

    def world(self, seed=2):
        world = RooftopWorld({3: (0, 0), 1: (-WIDTH, 0)}, random.Random(seed))
        start = world.enter(3, rooftop_air(3, test_window(), doves=(0, WIDTH), edge=test_edge()))
        world.enter(1, rooftop_air(1))
        return world, start

    def test_five_or_six_doves_close_together_on_the_balconys_right_edge_and_no_other_bird(self):
        # The flock starts close together near the right corner.
        self.assertTrue(all(b - a <= 7 for a, b in zip(roof.EDGE_SPOTS, roof.EDGE_SPOTS[1:])))
        self.assertLessEqual(roof.EDGE_SPOTS[0], 430)
        self.assertGreaterEqual(OPENING_DOVES[0], 5)
        self.assertGreaterEqual(len(roof.EDGE_SPOTS), OPENING_DOVES[1])
        world, start = self.world()
        birds = perched_in(world, 3)
        self.assertGreaterEqual(len(birds), OPENING_DOVES[0])
        self.assertLessEqual(len(birds), OPENING_DOVES[1])
        self.assertTrue(all(bird.kind == 'dove' for bird in birds))
        self.assertTrue(all(bird.perch[1] >= len(start.air.perches) for bird in birds))
        self.assertTrue(all(bird.kind == 'pigeon' for bird in perched_in(world, 1)))

    def test_they_go_off_at_once_as_a_flock_out_of_sight(self):
        # The crash sends the flock away immediately.
        world, start = self.world()
        doves = perched_in(world, 3)
        start.advance(events=RooftopEvents(opening='window', opening_tick=0))
        self.assertTrue(all(bird.away and bird.heading is not None for bird in doves))
        # The approved flights split around the falling glass. The inner
        # birds climb steeply while the outer ones can bank out sooner.
        ways = [math.degrees(bird.heading) for bird in doves]
        self.assertTrue(all(34 < way < 80 for way in ways))
        self.assertGreater(max(ways) - min(ways), 10)
        self.assertTrue(all(1 <= bird.fright <= 4 for bird in doves))
        for tick in range(1, 6):
            start.advance(events=RooftopEvents(opening='fall', opening_tick=tick))
        self.assertTrue(all(bird.flying for bird in doves))
        self.assertTrue(all(bird.pose in palace_doves.LIFT for bird in doves))
        # Compare over a wingbeat, since the upstroke now costs a little speed.
        before = [(bird.heading, math.hypot(bird.vx, bird.vy)) for bird in doves]
        for tick in range(6, 10):
            start.advance(events=RooftopEvents(opening='fall', opening_tick=tick))
        for bird, (heading, speed) in zip(doves, before):
            self.assertLess(bird.heading, heading)
            self.assertGreater(math.hypot(bird.vx, bird.vy), speed)
            self.assertGreater(bird.vx, 0)
            self.assertLess(bird.vy, 0)
        # Out of the start room within two seconds.
        for tick in range(10, 28):
            start.advance(events=RooftopEvents(opening='fall', opening_tick=tick))
        self.assertTrue(all(bird not in world.flock.birds or not (0 <= bird.x < WIDTH and 0 <= bird.y < HEIGHT)
                            for bird in doves))
        for _tick in range(200):
            start.advance(events=RooftopEvents(opening='done', opening_tick=12))
        self.assertFalse(any(bird in world.flock.birds for bird in doves))
        self.assertEqual(perched_in(world, 3), [])

    def test_their_wings_beat_and_their_bodies_hold_still(self):
        up, down = DOVE['high', 1], DOVE['down', 1]
        beak = roof.DOVE_INKS['B']
        head = [{(dx, dy) for dx, dy, rgb in DOVE[pose, 1] if rgb == beak}
                for pose in palace_doves.LIFT]
        self.assertTrue(head[0])
        self.assertTrue(all(points == head[0] for points in head))
        self.assertLess(min(dy for _dx, dy, _rgb in up), min(dy for _dx, dy, _rgb in down))
        self.assertGreater(max(dy for _dx, dy, _rgb in down), max(dy for _dx, dy, _rgb in up))

    def test_retry_uses_all_ten_flights_and_keeps_the_window_clock(self):
        for seed in range(6):
            takes = []
            starts = set()
            for attempt in range(20):
                world = RooftopWorld({3: (0, 0)}, random.Random(seed), dove_take=attempt)
                room = world.enter(3, rooftop_air(3, test_window(), doves=(0, WIDTH), edge=test_edge()))
                room.advance(events=RooftopEvents(opening='window', opening_tick=0))
                takes.append(world.takeoff)
                starts.add(world.window.guard_at)
                self.assertEqual(world.takeoff, palace_doves.takeoff_index(world.seed, attempt))
                room.advance(events=RooftopEvents(opening='fall', opening_tick=1))
                self.assertEqual(world.takeoff, takes[-1])
            self.assertEqual(len(starts), 1)
            self.assertEqual(set(takes[:10]), set(range(10)))
            self.assertEqual(set(takes[10:]), set(range(10)))
            self.assertFalse(set(takes[7:10]) & set(takes[10:13]))

    def test_only_once_and_only_with_the_escape(self):
        world, start = self.world()
        for _tick in range(30):
            start.advance(events=RooftopEvents())
        self.assertTrue(all(bird.fright is None and not bird.away for bird in world.flock.birds))
        start.advance(events=RooftopEvents(opening='window'))
        self.assertTrue(world.burst)


class MarketBreezeTests(unittest.TestCase):
    def test_fixed_rope_staggered_swing_and_rest(self):
        from pop2.market_breeze import CYCLE, swing

        poses = [swing(t) for t in range(CYCLE)]
        self.assertEqual(poses, [swing(t + CYCLE) for t in range(CYCLE)])
        paths = list(zip(*poses))
        self.assertEqual([max(path) for path in paths], [1, 2, 2, 1])
        self.assertEqual([min(path) for path in paths], [-1] * 4)
        self.assertEqual([path.index(1) for path in paths], [5, 6, 7, 9])
        self.assertTrue(all(not any(pose) for pose in poses[20:36]))
        self.assertTrue(all(pose[2:] == (0, 0) for pose in poses[36:52]))

    def test_only_the_free_edges_stir_and_the_awning_follows_the_fringe(self):
        from pop2.market_breeze import CYCLE, market_breeze

        y, x = numpy.indices((HEIGHT, WIDTH))
        rgb = numpy.stack((x % 256, y % 256, x // 256), axis=2).astype(numpy.uint8)
        covered = rgb.copy()
        covered[210:229, 471:] = 0
        fringe, awning = [], []
        for tick in range(CYCLE):
            pose = market_breeze(rgb, rgb, tick)
            if pose is None:
                continue
            x, y, ink = pose
            low = (x >= 275) & (x < 350) & (y >= 314) & (y < 323)
            high = (x >= 471) & (y >= 210) & (y < 229)
            self.assertTrue((low | high).all())
            self.assertLessEqual(abs(ink[:, 0].astype(int) + 256 * ink[:, 2].astype(int) - x).max(), 2)
            self.assertLessEqual(abs(ink[:, 1].astype(int) - y % 256).max(), 2)
            if low.any():
                fringe.append(tick)
            if high.any():
                awning.append(tick)
            self.assertFalse((market_breeze(rgb, covered, tick)[0] >= 471).any())
            self.assertTrue(all(numpy.array_equal(a, b) for a, b in
                                zip(pose, market_breeze(rgb, rgb, tick + CYCLE))))
        self.assertLess(fringe[0], awning[0])
        self.assertLess(len(set(fringe + awning)), CYCLE)
        self.assertIsNone(market_breeze(rgb, rgb, CYCLE - 1))


class MarketCatTests(unittest.TestCase):
    def test_arrival_from_above_and_three_reactions(self):
        from collections import Counter

        self.assertEqual(Counter(market_cat.reaction(i) for i in range(20)),
                         {'watch': 12, 'peek': 5, 'sleep': 3})
        for mood, pose, eyes in [('watch', 'roof', None), ('peek', 'rest', 'high'), ('sleep', 'rest', None)]:
            cat = market_cat.Cat(mood)
            cat.advance(0, Footing(410, 410, 106, False, False, action=117), True)
            self.assertEqual(cat.state(2)[2], 1)
            cat.advance(6, Footing(410, 410, 106, False, False, action=119), False)
            self.assertEqual((cat.state(12)[0], cat.state(12)[4]), (pose, eyes))
            cat.advance(15, Footing(297, 297, 226, False, False), True)
            self.assertEqual(cat.state(15)[0], 'left' if mood == 'watch' else 'rest')
            if mood == 'peek':
                self.assertEqual(cat.state(15)[4], 'level')
            if mood == 'sleep':
                self.assertEqual(cat.state(17)[2], 2)
            self.assertEqual(cat.state(45)[0], 'rest')
            self.assertIsNone(cat.state(45)[4])

    def test_only_the_market_has_a_cat_and_it_stays_on_the_rug(self):
        world = RooftopWorld({14: (0, 0), 15: (-WIDTH, 0)}, random.Random(1))
        room = world.enter(14, rooftop_air(14))
        pier = world.enter(15, rooftop_air(15))
        frame = Image.new('RGBA', (WIDTH, HEIGHT))
        self.assertIsNone(pier.market_cat)
        self.assertIsNotNone(room.market_cat)
        for mood in ('watch', 'peek', 'sleep'):
            room.market_cat = market_cat.Cat(mood, here=0, wake=2, ground=15)
            for tick in range(42):
                world.tick = tick
                shot = room.over_actors(frame)
                self.assertEqual(shot.tobytes(), room.over_actors(frame).tobytes())
                x0, y0, x1, y1 = shot.getbbox()
                self.assertTrue(342 <= x0 < x1 <= 372 and 228 <= y0 < y1 <= 251)
        self.assertIsNone(frame.getbbox())


class WindowTests(unittest.TestCase):
    def scene(self, seed=3):
        window = test_window()
        return WindowScene(random.Random(seed), window, window_glass(window))

    def escape(self, scene, prince_x=440):
        for tick in range(14):
            scene.advance(tick, 'window' if tick == 0 else 'fall', tick, prince_x)
        return 14

    @staticmethod
    def escape_phase(tick):
        """The game's window escape (pop2.opening_animation) on its tick, with level one's
        start: falling from the first tick, landing from the seventh, getting up from the
        tenth, up from the twentieth."""
        for phase, start in (('done', 20), ('rise', 10), ('landing', 7), ('fall', 1)):
            if tick >= start:
                return phase, min(tick, 20)
        return 'window', 0

    def test_the_last_fold_yields_to_the_first_breeze_or_the_guard(self):
        scene = self.scene()
        opening = SimpleNamespace(active=False, tick=20)
        self.assertIsNone(roof.escape_curtain_tick(opening, scene))
        scene.advance(11, 'fall', 1, 440)
        scene.guard_at = 44
        scene.advance(30, 'done', 20, 440)
        scene.next_stir = 42
        scene.advance(41, 'done', 20, 440)
        self.assertEqual(roof.escape_curtain_tick(opening, scene), 31)
        scene.advance(42, 'done', 20, 440)
        self.assertIsNotNone(scene.curtain_stir())
        self.assertIsNone(roof.escape_curtain_tick(opening, scene))
        scene.advance(44, 'done', 20, 440)
        self.assertEqual(scene.guard, 'come')
        self.assertIsNone(scene.curtain_stir())
        self.assertIsNone(roof.escape_curtain_tick(opening, scene))

    def test_the_wind_waits_until_he_is_up_then_stirs_the_hem_a_little(self):
        # A resting stir only gathers the free edge.
        scene = self.scene()
        scene.guard_done = True     # with no guard at the window
        tick = self.escape(scene)
        self.assertIsNone(scene.curtain_stir())
        seen, starts = [], []
        for tick in range(tick, tick + 600):
            scene.advance(tick, 'done', 14, 440)
            stir = scene.curtain_stir()
            seen.append(0 if stir is None else int(roof.stir_shifts(69, *stir)[-1]))
            if stir is not None and stir[1] == 0:
                starts.append(tick)
        # Gusts and breaths, the hem gathered in and swung back out past where it hangs.
        self.assertEqual(max(seen), max(roof.CURTAIN_STIRS))
        self.assertLess(min(seen), 0)
        self.assertEqual({stir for stir in roof.CURTAIN_STIRS if stir in seen}, set(roof.CURTAIN_STIRS))
        self.assertGreaterEqual(max(roof.CURTAIN_STIRS), 4)
        # A stir every three to five and a half seconds, each over before the next.
        self.assertGreaterEqual(len(starts), 600 // (roof.CURTAIN_EVERY[1] + 1))
        self.assertLessEqual(roof.CURTAIN_EVERY[1], 6 * 12)
        self.assertTrue(all(later - earlier >= roof.CURTAIN_STIR_STEPS for earlier, later in zip(starts, starts[1:])))
        self.assertGreater(seen.count(0), 0.3 * len(seen))

    def test_a_stir_runs_down_the_curtain_as_a_ripple(self):
        self.assertTrue(roof.CURTAIN_STIRRING)
        height = 69
        still = int(height * roof.CURTAIN_STILL)
        for pixels in roof.CURTAIN_STIRS:
            shifts = numpy.array([roof.stir_shifts(height, pixels, step) for step in range(roof.CURTAIN_STIR_STEPS)])
            # The top hangs still; the hem gathers in its pixels, swings back out half as
            # far past where it hangs, in again a little, and is still.
            self.assertFalse(shifts[:, :still].any())
            hem = shifts[:, -1]
            self.assertEqual(hem.max(), pixels)
            self.assertEqual(hem.min(), -pixels // 2)
            out = int(numpy.argmin(hem))
            self.assertLess(int(numpy.argmax(hem)), out)
            if pixels == max(roof.CURTAIN_STIRS):
                self.assertGreater(hem[out:].max(), 0)
            self.assertFalse(shifts[-1].any())
            # In quicker than back out.
            self.assertLess(int(numpy.argmax(hem)) - int(numpy.flatnonzero(hem)[0]), out - int(numpy.argmax(hem)))
            # A row further down is out later.
            ticks = numpy.arange(len(shifts))
            middle = (still + height) // 2
            gathered = numpy.maximum(shifts, 0)
            when = [(ticks * gathered[:, row]).sum() / gathered[:, row].sum() for row in (middle, height - 1)
                    if gathered[:, row].any()]
            self.assertEqual(when, sorted(when))
            if len(when) > 1:
                self.assertLess(when[0], when[-1])
            # Never more than two pixels between one tick and the next.
            self.assertLessEqual(numpy.abs(numpy.diff(shifts, axis=0)).max(), 2)

    def test_the_curtain_is_drawn_as_cloth_not_opened_as_a_door(self):
        # The curtain gathers in folds.
        height = 69
        held = round(roof.CURTAIN_HELD * (height - 1))
        steps = [roof.curtain_shares(height, step) for step in range(roof.CURTAIN_STEPS)]
        # The row his hand holds goes first, the rows above it after, the hem last.
        middle = steps[roof.CURTAIN_DRAW // 2]
        self.assertGreater(middle[held], middle[0])
        self.assertGreater(middle[0], middle[-1])
        self.assertEqual(steps[roof.CURTAIN_DRAW - 1][held], 1)
        self.assertLess(steps[roof.CURTAIN_DRAW - 1][-1], 1)
        # The hand pulls fastest at first, then slows as the folds gather.
        moves = numpy.diff([0] + [shares[held] for shares in steps[:roof.CURTAIN_DRAW]])
        self.assertEqual(moves.tolist(), sorted(moves.tolist(), reverse=True))
        self.assertGreater(moves[0], 2 * moves[-1])
        self.assertGreaterEqual(moves[0], 0.4)
        # The hem swings past where it comes to hang and back; the top never does.
        self.assertGreater(max(shares[-1] for shares in steps), 1.05)
        self.assertLessEqual(max(shares[0] for shares in steps), 1)
        self.assertTrue((steps[-1] == 1).all())

    def test_a_guard_draws_the_curtain_aside_and_stays_back_in_the_room_watching_him(self):
        # The guard watches from behind the sill until the Prince leaves.
        scene = self.scene()
        states, asides, poses, shifts = [], [], [], []
        for tick in range(400):
            phase, opening_tick = self.escape_phase(tick)
            scene.advance(tick, phase, opening_tick, 440)
            states.append(scene.guard)
            asides.append(scene.curtain_aside())
            poses.append(scene.guard_pose if scene.guard else None)
            shifts.append(scene.guard_shift)
            if scene.guard is not None:
                self.assertIsNone(scene.curtain_stir())
        # The guard arrives just after the Prince stands up.
        first = states.index('come')
        self.assertTrue(GUARD_AFTER[0] <= first <= GUARD_AFTER[1])
        self.assertGreaterEqual(first, roof.ESCAPE_CURTAIN_RESTS)
        self.assertTrue(20 + 6 <= first <= 20 + 14)
        order = [state for index, state in enumerate(states) if index == 0 or state != states[index - 1]]
        self.assertEqual(order, [None, 'come', 'sweep', 'watch'])
        # Running in from the left, three columns a tick at least, and there within a
        # quarter of a second.
        coming = shifts[first:first + roof.GUARD_COME[0]]
        self.assertLessEqual(coming[0], -roof.GUARD_COME[1] // 2)
        self.assertEqual(coming[-1], 0)
        self.assertGreaterEqual(min(numpy.diff([-roof.GUARD_COME[1]] + coming)), 3)
        self.assertLessEqual(roof.GUARD_COME[0], 3)
        self.assertFalse(any(shift for shift in shifts[first + roof.GUARD_COME[0]:]))
        # His hand takes the curtain before he is there: no stop between.
        self.assertTrue(all(aside is None for state, aside in zip(states, asides) if state == 'come'))
        self.assertTrue(any(aside is not None and shift < 0 for aside, shift in zip(asides, shifts)))
        # The whole curtain drawn aside a tick a picture, his hand on it, then let go as
        # its hem settles, and kept aside: all within two thirds of a second of his coming.
        sweep = [aside for state, aside in zip(states, asides) if state == 'sweep']
        self.assertEqual(sweep, list(range(roof.CURTAIN_STEPS)))
        drawing = [pose for state, pose in zip(states, poses) if state == 'sweep']
        self.assertEqual(drawing, ['draw'] * roof.CURTAIN_DRAW + ['stand'] * (roof.CURTAIN_STEPS - roof.CURTAIN_DRAW))
        self.assertLessEqual(states.index('watch') - first, 8)
        self.assertTrue(all(aside == roof.CURTAIN_STEPS - 1 for state, aside in zip(states, asides) if state == 'watch'))
        # Then standing, the Prince's way, well back from the side of the window he faces.
        self.assertEqual({pose for state, pose in zip(states, poses) if state == 'watch'}, {'stand'})
        self.assertEqual(scene.guard_facing, 1)
        self.assertLess(scene.face_x(), scene.window.drawn_edge(scene.face_row()))
        # He stays as long as the Prince is in the room.
        self.assertEqual(states[-1], 'watch')

    def test_he_watches_the_stationary_prince_then_follows_him_below(self):
        scene = self.scene()
        middle = scene.window.middle
        watching = []
        for tick in range(90):
            phase, opening_tick = self.escape_phase(tick)
            scene.advance(tick, phase, opening_tick, middle + 150)
            if scene.guard == 'watch':
                watching.append(scene.guard_dip)
            else:
                self.assertEqual(scene.guard_dip, 0)
        self.assertGreater(len(watching), 12)
        self.assertEqual(set(watching), {0}, 'no glance away when the curtain settles')

        def follow(distance):
            scene.advance(scene.now + 1, 'done', 20, middle + distance)
            return scene.guard_dip

        self.assertEqual([follow(d) for d in (75, 35, 0, -35)], [1, 2, 2, 2])
        for distance in (49, 47, 51, 48, 50):
            self.assertEqual(follow(-distance), 2)
        self.assertEqual(scene.guard_facing, 0)
        self.assertEqual([follow(-150) for _ in range(3)], [1, 0, 0])
        follow(0)
        scene.advance(scene.now + 1, 'done', 20, -40, here=False)
        self.assertEqual(scene.guard_dip, 0)

    def test_he_keeps_looking_down_if_the_prince_is_already_under_the_window(self):
        scene = self.scene()
        dips = []
        for tick in range(80):
            phase, opening_tick = self.escape_phase(tick)
            scene.advance(tick, phase, opening_tick, scene.window.middle)
            if scene.guard == 'watch':
                dips.append(scene.guard_dip)
        self.assertEqual(dips[:2], [1, 2])
        self.assertEqual(set(dips[2:]), {2})

    def test_he_turns_to_keep_the_prince_in_sight_and_is_gone_once_he_has_left(self):
        scene = self.scene()
        tick = self.escape(scene)
        for tick in range(tick, tick + 200):
            scene.advance(tick, 'done', 14, 440)
        self.assertEqual((scene.guard, scene.guard_facing), ('watch', 1))
        middle = scene.window.middle
        # Under the window he keeps his way.
        tick += 1
        scene.advance(tick, 'done', 14, middle - roof.GUARD_TURN + 2)
        self.assertEqual(scene.guard_facing, 1)
        # The head crosses the window in steps before settling.
        for prince_x, facing in ((middle - roof.GUARD_TURN - 30, 0), (middle + roof.GUARD_TURN + 30, 1)):
            heads, facings = [scene.head_x()], [scene.guard_facing]
            for tick in range(tick + 1, tick + 1 + roof.GUARD_REACT + len(roof.GUARD_TURNING) + 2):
                scene.advance(tick, 'done', 14, prince_x)
                heads.append(scene.head_x())
                facings.append(scene.guard_facing)
            self.assertEqual(heads[:roof.GUARD_REACT + 1], [heads[0]] * (roof.GUARD_REACT + 1))
            self.assertEqual(facings[:roof.GUARD_REACT + 1], [1 - facing] * (roof.GUARD_REACT + 1))
            moves = numpy.diff(heads[roof.GUARD_REACT:])
            way = numpy.sign(heads[-1] - heads[0])
            self.assertTrue(way)
            self.assertTrue(all(move * way >= 0 for move in moves))
            self.assertLessEqual(max(abs(moves)), (abs(heads[-1] - heads[0]) + 1) / 2)
            self.assertGreaterEqual(sum(1 for move in moves if move), 2)
            # The face turns partway through the step.
            turned = facings.index(facing)
            self.assertGreater(turned, roof.GUARD_REACT + 1)
            self.assertNotEqual(heads[turned], heads[-1])
            self.assertEqual((scene.guard_facing, scene.guard_shift), (facing, 0))
            self.assertEqual(scene.face_x() < middle, facing == 0)
        # The Prince has left the room: the window is as it was, the curtain hanging and
        # stirring again, and he does not come again.
        tick += 1
        scene.advance(tick, 'done', 14, -40, here=False)
        self.assertIsNone(scene.guard)
        self.assertIsNone(scene.curtain_aside())
        stirs = []
        for later in range(tick + 1, tick + 600):
            scene.advance(later, 'done', 14, 440)
            stirs.append(scene.curtain_stir())
            self.assertIsNone(scene.guard)
        self.assertTrue(any(stirs))
        self.assertTrue(scene.guard_done)

    def test_no_guard_without_the_escape(self):
        scene = self.scene()
        for tick in range(400):
            scene.advance(tick, None, 0, 440)
        self.assertIsNone(scene.guard)
        self.assertFalse(scene.guard_done)

    def test_the_glass_twinkles_now_and_then_once_he_is_up(self):
        # The glint brightens, flashes white for one tick and fades.
        scene = self.scene()
        (bar_ys, bar_xs, _kinds, _crossed), _glass = scene.shards
        bars = set(zip(bar_xs.tolist(), bar_ys.tolist()))
        starts = {tip: [] for tip in range(len(SHARD_GLINTS))}
        seen = {tip: [] for tip in range(len(SHARD_GLINTS))}
        twinkling = [False] * len(SHARD_GLINTS)
        for tick in range(900):
            phase, opening_tick = self.escape_phase(tick)
            scene.advance(tick, phase, opening_tick, 440)
            glints = scene.glint_pixels(tick)
            if phase != 'done':
                self.assertIsNone(glints)
            drawn = {} if glints is None else {(x, y): tuple(colour) for x, y, colour in
                                                zip(glints[0].tolist(), glints[1].tolist(), glints[2].tolist())}
            for tip, (x, y) in enumerate(SHARD_GLINTS):
                now = (x, y) in drawn
                if now and not twinkling[tip]:
                    starts[tip].append(tick)
                twinkling[tip] = now
                if now:
                    arms = {(x + dx, y + dy) for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1))} & set(drawn)
                    seen[tip].append((drawn[(x, y)], frozenset(arms)))
                    # Arms only at the white flash, in the glass's lightest shade, never over a bar.
                    self.assertFalse(arms & bars)
                    for arm in arms:
                        self.assertEqual(drawn[arm], roof.GLASS_SHADES['e'])
                    if arms:
                        self.assertEqual(drawn[(x, y)], roof.SHARD_SPARK)
            for point in drawn:
                self.assertTrue(any(abs(point[0] - x) + abs(point[1] - y) <= 1 for x, y in SHARD_GLINTS), point)
        for tip in starts:
            gaps = numpy.diff(starts[tip])
            self.assertGreaterEqual(len(starts[tip]), 4)
            self.assertTrue((gaps >= roof.SHARD_GLINT[0]).all())
            self.assertTrue((gaps <= roof.SHARD_GLINT[1] + len(roof.SHARD_TWINKLE) + 1).all())
            # Each twinkle: pale, white, pale; the white a tick only.
            corners = [corner for corner, _arms in seen[tip]]
            self.assertEqual(corners[:3], [roof.SHARD_PALE, roof.SHARD_SPARK, roof.SHARD_PALE])
            self.assertEqual(corners.count(roof.SHARD_SPARK), len(starts[tip]))

    def test_the_lattices_bars_are_lit_against_the_dark_and_brown_against_the_curtain_or_glass(self):
        window = test_window()
        (ys, xs, kinds, crossed), (glass_xs, glass_ys, shades) = window_glass(window)
        left, top, _right, _bottom = WINDOW_BOX
        frame = numpy.zeros((HEIGHT, WIDTH, 4), dtype=numpy.uint8)
        frame[..., 3] = 255
        frame[top:top + window.inside.shape[0], left:left + window.inside.shape[1]][window.drape, :3] = (206, 190, 167)
        frame[top:top + window.inside.shape[0], left:left + window.inside.shape[1]][window.dark, :3] = (16, 16, 24)
        image = Image.fromarray(frame)
        drawn_glass, (bar_xs, bar_ys, colours) = roof.lattice_pixels(image, window_glass(window))
        self.assertTrue(numpy.array_equal(drawn_glass[2], roof.clear_glass(image, (glass_xs, glass_ys, shades))[2]))
        self.assertFalse(set(zip(glass_xs.tolist(), glass_ys.tolist())) & set(zip(bar_xs.tolist(), bar_ys.tolist())))
        seen = set()
        for x, y, kind, cross, colour in zip(bar_xs.tolist(), bar_ys.tolist(), kinds.tolist(), crossed.tolist(),
                                             colours.tolist()):
            dark = frame[y, x, :3].astype(int).sum() < roof.LATTICE_DARK
            lit = (kind == 1 or (kind == 0 and dark)) != cross
            self.assertEqual(tuple(colour), roof.LATTICE_LIT if lit else roof.LATTICE_BAR, (x, y, kind))
            seen.add((kind, dark, cross))
        # Each case is met: the middle bar, bars against the dark and the curtain, a bar
        # in front of glass, the crossing of an X.
        self.assertLessEqual({(0, True, False), (0, False, False)}, seen)
        self.assertTrue({kind for kind, _dark, _cross in seen} == {0, 1, 2})
        self.assertTrue(any(cross for _kind, _dark, cross in seen))
        # The middle bar is never crossed: it is always lit.
        self.assertFalse(any(cross for kind, _dark, cross in seen if kind == 1))

    def test_the_glass_is_clear_what_is_behind_it_showing_through_but_where_it_twinkles(self):
        # The guard's colour shows through the glass.
        glint = SHARD_GLINTS[0]
        xs, ys = numpy.array([glint[0], 300, 301]), numpy.array([glint[1], 50, 50])
        shades = numpy.array([roof.GLASS_SHADES['e'], roof.GLASS_SHADES['g'], roof.GLASS_SHADES['g']], dtype=numpy.uint8)
        frame = numpy.zeros((HEIGHT, WIDTH, 3), dtype=numpy.uint8)
        frame[50, 301] = (165, 41, 33)              # the guard's red behind one of them
        _xs, _ys, colours = roof.clear_glass(Image.fromarray(frame), (xs, ys, shades))
        colours = [tuple(colour) for colour in colours.tolist()]
        self.assertEqual(colours[0], roof.GLASS_SHADES['e'], 'the light where it twinkles')
        self.assertNotEqual(colours[1], roof.GLASS_SHADES['g'])
        self.assertLess(sum(colours[1]), sum(roof.GLASS_SHADES['g']), 'the dark through it')
        self.assertGreater(colours[2][0] - colours[2][2], colours[1][0] - colours[1][2], 'the red through it')
        self.assertTrue(set(colours) <= {tuple(colour) for colour in roof.rooftop_colours().rgb.tolist()}, 'on the palette')

    def test_the_balcony_the_glass_comes_down_on_is_read_from_the_sky(self):
        steps = numpy.full((HEIGHT, WIDTH), -1, dtype=numpy.int8)
        steps[:212, 300:] = 0                       # the sky down to the floor line,
        for x in range(408, WIDTH):                 # and past its corner to the sloped edge
            steps[212:212 + (x - 406) // 2, x] = 0
        steps[:, :320] = -1                         # the tower
        floor, corner, edge = roof.glass_ground(steps)
        self.assertEqual((floor, corner), (212, 407))
        self.assertEqual(edge[409], 213)
        self.assertEqual(edge[WIDTH - 1], 212 + (WIDTH - 1 - 406) // 2)

    def test_falling_glass_lands_on_the_floor_and_is_gone_and_past_the_corner_drops_behind_the_edge(self):
        # The floor clears after impact.
        ground = (212, 407, {x: 212 + (x - 407) // 2 for x in range(408, WIDTH)})
        shown = {}
        bits = [roof.GlassBit(300, 200, 0, 3, {(0, 0): roof.FALL_CREAM}),
                roof.GlassBit(330, 200, 0, 3, {(0, 0): roof.FALL_CREAM}, hops=1, flash=True),
                roof.GlassBit(405, 205, 4, 0, {(0, 0): roof.SHARD_SPARK}),
                roof.GlassBit(360, 150, 0, 1, {(0, 0): roof.FALL_BLUE}, seen=3)]
        roof.fall_bits(0, bits, ground, random.Random(1), shown)
        drawn = [(tick, x, y, colour) for tick, pixels in shown.items() for x, y, colour in pixels]
        floor, corner, edge = ground
        for tick, x, y, _colour in drawn:
            self.assertLess(y, floor if x <= corner else edge[x], 'never on or behind the floor or the edge')
        landed = [(tick, x) for tick, x, y, _colour in drawn if x == 300 and y == floor - 1]
        self.assertEqual(len(landed), 1, 'it lands for a tick and is gone')
        self.assertFalse([1 for tick, x, y, _colour in drawn if x == 300 and tick > landed[0][0]])
        # The one that skips flashes white as it strikes, and comes down again.
        skip = sorted((tick, y, colour) for tick, x, y, colour in drawn if abs(x - 330) <= 2)
        strikes = [(tick, colour) for tick, y, colour in skip if y == floor - 1]
        self.assertEqual(strikes[0][1], roof.SHARD_SPARK)
        self.assertTrue(any(y < floor - 1 for tick, y, _colour in skip if tick > strikes[0][0]))
        # The one past the corner drops behind the edge; the one losing the light is gone in the air.
        self.assertTrue(any(x > corner for _tick, x, _y, _colour in drawn))
        self.assertEqual(max(tick for tick, x, _y, _colour in drawn if x == 360), 2)
        self.assertLess(max(shown, key=lambda tick: bool(shown[tick]) and tick), 20)

    def test_only_the_flat_balcony_can_shatter_an_outgoing_pane(self):
        floor, corner = 212, 407
        ground = (floor, corner, {x: 212 + (x - corner) // 2 for x in range(corner + 1, WIDTH)})

        def drop(left):
            frame = {(left + i, 205): roof.FALL_BLUE for i in range(5)}
            return roof.falling_glass({4: {}, 5: frame}, ground, random.Random(1))

        # With three pixels of travel to go, the first centre reaches the
        # corner. One pixel further right would spark over empty sky.
        self.assertIn(6, drop(corner - 5))
        self.assertFalse(drop(corner - 4))
        self.assertFalse(drop(486))

    def test_the_last_chip_turns_and_falls_after_the_main_crash(self):
        floor = 212
        frame = Image.new('RGB', (WIDTH, HEIGHT), (0, 0, 16))

        def points(tick):
            pixels = roof.last_chip(frame, tick, floor)
            if pixels is None:
                return {}
            xs, ys, colours = pixels
            return dict(zip(zip(xs, ys), map(tuple, colours)))

        self.assertIn((265, 59), {(x, y) for x, y, _ in roof.LATTICE_PANES})
        for tick in range(14):
            self.assertIn((265, 60), points(tick))
        # As dark and translucent as the rest of the pane until it breaks free.
        self.assertLess(sum(map(int, points(1)[265, 60])), sum(roof.GLASS_SHADES['g']))
        self.assertNotEqual(points(13), points(1))
        self.assertFalse(points(-1))
        fall = [points(tick) for tick in range(14, 32)]
        self.assertNotIn(roof.FALL_BLUE, {ink for pic in fall for ink in pic.values()})
        bottoms = [max(y for x, y in pic) for pic in fall if pic]
        self.assertEqual(bottoms[:4], [64, 65, 69, 74])
        self.assertEqual(max(bottoms), floor - 1)
        self.assertEqual(bottoms.count(floor - 1), 2)
        self.assertEqual(fall[12][302, floor - 1], roof.SHARD_SPARK)
        self.assertFalse(fall[-1])

    def test_the_crashs_glass_comes_down_from_the_tick_of_the_escape(self):
        scene = self.scene()
        scene.falling = {}
        pixels = (numpy.array([300]), numpy.array([211]), numpy.array([roof.SHARD_SPARK], dtype=numpy.uint8))
        scene.fall = ('frames', 'ground')
        made = []
        real = roof.falling_glass
        roof.falling_glass = lambda frames, ground, rng: made.append((frames, ground)) or {4: pixels}
        try:
            self.assertIsNone(scene.falling_pixels(0))
            for tick in range(10, 30):
                phase, opening_tick = self.escape_phase(tick - 10)
                scene.advance(tick, phase, opening_tick, 440)
        finally:
            roof.falling_glass = real
        self.assertEqual(made, [('frames', 'ground')], 'once, at the crash')
        self.assertIs(scene.falling_pixels(10 + 4), pixels)
        self.assertIsNone(scene.falling_pixels(10 + 5))


class WhiteRoofTests(unittest.TestCase):
    def test_scattered_grains_skip_to_the_right_then_leave_the_ledge_clear(self):
        air = rooftop_air(9)
        air.perches = (roof.Perch(201, 225, RAIL_TOP, 1),)

        def gust(tick):
            return list(roof.cornice_gust(air, tick, 0.0))

        active = [tick for tick in range(204) if gust(tick)]
        self.assertEqual(len(active), 30)
        for start in (12, 88):
            frames = [gust(tick) for tick in range(start, start + 15)]
            self.assertFalse(gust(start - 1) or gust(start + 15))
            self.assertEqual(frames[0], gust(start))
            lead = [frame[0] for frame in frames]
            self.assertEqual(lead[0][:2], (201, RAIL_TOP - 1))
            self.assertEqual(lead[-1][:2], (225, RAIL_TOP - 1))
            self.assertTrue(all(a[0] < b[0] for a, b in zip(lead, lead[1:])))
            self.assertLess(lead[5][1], lead[10][1])
            self.assertEqual(lead[8][1], RAIL_TOP - 1)
            for frame in frames:
                self.assertLessEqual(len(frame), 5)
                for x, y, colour in frame:
                    self.assertTrue(201 <= x <= 225 and RAIL_TOP - 6 <= y < RAIL_TOP)
                    self.assertIn(colour, roof.PLASTER_INKS)
        self.assertGreater(len(gust(94)), len(gust(18)))

    def test_the_wind_avoids_sheltered_stone_short_rails_and_other_rooms(self):
        air = rooftop_air(9)
        air.perches = (roof.Perch(201, 225, RAIL_TOP, 1), roof.Perch(250, 258, RAIL_TOP, 1))
        air.steps[RAIL_TOP - 1, 202] = -1
        self.assertFalse(list(roof.cornice_gust(air, 17, 0.0)))
        for room in (1, 2, 3, 14, 15, 18):
            air = rooftop_air(room)
            self.assertFalse(any(list(roof.cornice_gust(air, t, 0.0)) for t in range(204)))


class SkyTests(unittest.TestCase):
    def test_kites_circle_on_the_sky_without_jumping(self):
        air = rooftop_air()
        kites = Kites(random.Random(4), {0: (0, 0)}, count=2)
        last = [(kite.x, kite.y) for kite in kites.kites]
        for tick in range(3000):
            kites.advance(near_x=200)
            for kite, (x, y) in zip(kites.kites, last):
                self.assertLess(math.hypot(kite.x - x, kite.y - y), 3)
            last = [(kite.x, kite.y) for kite in kites.kites]
            if tick % 50 == 0:
                for xs, ys, colours in kites.pictures((0, 0), air.sky):
                    self.assertTrue(air.sky[ys, xs].all())
                    self.assertTrue({tuple(colour) for colour in colours.tolist()} <= set(roof.KITE_INKS.values()))

    def test_no_kites_for_now(self):
        world = RooftopWorld({3: (0, 0)}, random.Random(1))
        self.assertEqual(world.kites.kites, [])

    def test_cloud_drawings_use_their_own_light_and_keep_clear_of_the_scenery(self):
        sky = numpy.zeros((HEIGHT, WIDTH), dtype=numpy.int8)
        clouds = Clouds(random.Random(5), {0: (0, 0)})
        for index, (dx, dy, tones, width, height) in enumerate(roof.cloud_drawings()):
            with self.subTest(drawing=index):
                self.assertGreater(len(dx), 40)
                self.assertTrue(0 < height < width < WIDTH)
                self.assertTrue((tones >= 1).all() and (tones <= 6).all())
                clouds.clouds = [roof.SkyCloud(100, 30, index, 4)]
                sky.fill(0)
                sky[:, 125:133] = -1  # a tower cuts across the drawing
                sky[40:, 133:] = 7    # a lighter band of open sky
                xs, ys, rgb = clouds.pictures((0, 0), sky)[0]
                keep = (dx + 100 < 125) | (dx + 100 >= 133)
                numpy.testing.assert_array_equal(xs, dx[keep] + 100)
                numpy.testing.assert_array_equal(ys, dy[keep] + 30)
                self.assertTrue((rgb > 0).all())
                numpy.testing.assert_array_equal(rgb, roof.CLOUD_COLOURS[sky[ys, xs], tones[keep]])
                self.assertEqual(clouds.pictures((0, roof.ROOM_TALL), sky), [])

    def test_clusters_keep_open_sky_between_them_and_restart_in_place(self):
        layout = {i: (i * WIDTH, 0) for i in range(-6, 2)}
        for seed in range(8):
            clouds = Clouds(random.Random(seed), layout)
            reset = Clouds(random.Random(seed), layout)
            self.assertEqual(clouds.clouds, reset.clouds)
            for wind in (4, 10):
                starts = sorted(c.x % clouds.span for c in clouds.clouds if c.ticks_per_pixel == wind)
                self.assertGreater(len(starts), 1)
                gaps = [b - a for a, b in zip(starts, starts[1:] + [starts[0] + clouds.span])]
                self.assertGreater(min(gaps), WIDTH // 2)

    def test_two_cloud_layers_drift_continuously_across_a_room_boundary(self):
        clouds = Clouds(random.Random(5), {0: (0, 0), 1: (WIDTH, 0)})
        sky = numpy.zeros((HEIGHT, WIDTH), dtype=numpy.int8)
        # Keep each layer's real drawing and wind; place it across the seam.
        sample = {cloud.ticks_per_pixel: cloud.drawing for cloud in clouds.clouds}
        self.assertEqual(set(sample), {4, 10})
        for speed, index in sample.items():
            clouds.tick = 0
            clouds.clouds = [roof.SkyCloud(WIDTH - 20, 50, index, speed)]
            dx, dy, tones, _, _ = roof.cloud_drawings()[index]
            for tick in range(21):
                left = clouds.pictures((0, 0), sky)[0]
                right = clouds.pictures((WIDTH, 0), sky)[0]
                actual = set(zip(left[0], left[1], map(tuple, left[2]))) | set(
                    zip(right[0] + WIDTH, right[1], map(tuple, right[2])))
                expected = set(zip(dx + WIDTH - 20 + tick // speed, dy + 50,
                                   map(tuple, roof.CLOUD_COLOURS[0, tones])))
                self.assertEqual(actual, expected)
                clouds.advance()

    def test_harbour_haze_is_fixed_without_the_repeating_column_of_dots(self):
        with patch.object(roof, 'HARBOR_CLOUDS', ()):
            clear = roof.harbor_sky(WIDTH, 0)
            numpy.testing.assert_array_equal(clear, roof.harbor_sky(WIDTH, 500))
        self.assertEqual(len(numpy.unique(clear.reshape(-1, 3), axis=0)), 8)
        self.assertFalse(numpy.array_equal(clear[:, :-51], clear[:, 51:]))
        self.assertLessEqual(numpy.abs(numpy.diff(clear.astype(int), axis=1)).max(), 6)
        self.assertLessEqual(numpy.abs(clear[:5].mean(axis=(0, 1)) - (112, 176, 240)).max(), 1)
        self.assertLessEqual(numpy.abs(clear[-5:].mean(axis=(0, 1)) - (144, 192, 240)).max(), 1)

    def test_sea_clouds_share_one_slow_drift_through_the_room_cuts(self):
        def cloud_pixels(offset, tick):
            sky = roof.harbor_sky(offset, tick)
            _, clear = roof.harbor_haze(offset)
            y, x = numpy.where(numpy.any(sky != clear, axis=2))
            return x, y

        self.assertEqual({c.ticks_per_pixel for c in roof.HARBOR_CLOUDS}, {14, 18})
        for edge, speed in ((WIDTH, 14), (2 * WIDTH, 18), (3 * WIDTH, 18)):
            cloud = roof.SkyCloud(edge - 32, 50, 5, speed)
            dx, dy, *_ = roof.cloud_drawings()[cloud.drawing]
            with patch.object(roof, 'HARBOR_CLOUDS', (cloud,)):
                for tick in (0, speed - 1, speed, 2 * speed):
                    left = cloud_pixels(edge - WIDTH, tick)
                    right = cloud_pixels(edge % (3 * WIDTH), tick)
                    visible = set(zip(left[0] - WIDTH, left[1])) | set(zip(right[0], right[1]))
                    self.assertEqual(visible, set(zip(dx - 32 + tick // speed, dy + 50)))


class DustTests(unittest.TestCase):
    FELL = Footing(100, 100, 226, False, True, speed=30, grounded=False)
    DOWN = Footing(100, 100, 226, True, False)

    def test_a_hard_landing_raises_dust_a_small_hop_or_a_jump_elsewhere_none(self):
        self.assertGreater(hard_landing(self.FELL, self.DOWN, 0), 0.8)
        gentle = Footing(100, 100, 226, False, True, speed=roof.LANDING_HARDNESS[0], grounded=False)
        self.assertEqual(hard_landing(gentle, self.DOWN, 0), 0)
        hop = Footing(100, 100, 226, False, False, grounded=False, height=3)
        self.assertIsNone(hard_landing(hop, self.DOWN, 3))
        self.assertIsNotNone(hard_landing(hop, self.DOWN, roof.JUMP_LANDING))
        self.assertIsNone(hard_landing(self.FELL, Footing(400, 400, 226, True, False), 0))

    def landed(self, room, x=100, covered=False):
        air = rooftop_air(room)
        if not covered:
            air.covered.clear()
        ambience = RooftopAmbience(room, air, random.Random(4))
        ambience.step(Footing(x, x, 226, False, True, speed=30, grounded=False), None)
        ambience.step(Footing(x, x, 226, True, False), None)
        return ambience

    def test_only_the_docks_and_the_street_answer_a_landing_and_only_where_his_feet_are_seen(self):
        self.assertEqual(self.landed(3).knocked, [], "the palace's roofs: nothing")
        (splinters, _row), = self.landed(15).knocked
        self.assertIsInstance(splinters, Splinters)
        (kick, _row), = self.landed(14).knocked
        self.assertIsInstance(kick, Kick)
        self.assertEqual(self.landed(15, x=200, covered=True).knocked, [], 'feet behind the rail: nothing')
        street = self.landed(14)
        for _tick in range(roof.KICK_TICKS + 1):
            street.step(Footing(100, 100, 226, True, False), None)
        self.assertEqual(street.knocked, [])

    def test_splinters_jump_from_his_feet_turn_over_skip_and_are_gone(self):
        splinters = Splinters(200, 226, 1.0, random.Random(3))
        self.assertEqual(len(splinters), roof.SPLINTERS[1])
        self.assertTrue((splinters.x < 200 - roof.FEET_APART + 1).any() and (splinters.x > 200 + roof.FEET_APART - 1).any())
        highest, turns, inks = 226, set(), set()
        for _tick in range(roof.SPLINTER_LIFE[1]):
            xs, ys, colours = splinters.pixels()
            self.assertTrue((ys < 226).all(), 'on the boards, never in them')
            highest = min(highest, int(ys.min()) if len(ys) else highest)
            turns |= set(splinters.turn[splinters.long].tolist())
            inks |= {tuple(colour) for colour in colours.tolist()}
            splinters.advance()
        self.assertLess(highest, 226 - 2, 'they jump')
        self.assertGreater(highest, 226 - 9, 'but only a little')
        self.assertGreater(len(turns), 1, 'the long ones turn over as they fly')
        self.assertTrue(inks <= set(roof.SPLINTER_INKS) | {roof.SPLINTER_EDGE})
        self.assertEqual(len(splinters), 0)

    def test_dock_jumps_use_the_painted_sole_and_the_size_of_the_jump(self):
        def dock():
            air = rooftop_air(15)
            air.covered.clear()
            return RooftopAmbience(15, air, random.Random(1))

        # In the replay the upright jump is grounded one drawing early.
        # The sole is four pixels above the contact line on 81.
        hop = dock()
        for height in (7, 11, 11, 7):
            hop.step(Footing(365, 355, 226, False, False, action=79,
                             grounded=False, sequence=28, height=height), None)
        hop.step(Footing(365, 366, 226, True, False, action=81, sequence=11), None)
        self.assertFalse(hop.knocked)
        hop.step(Footing(360, 363, 226, True, False, action=82, sequence=11), None)
        (small, _), = hop.knocked
        self.assertEqual(len(small), 2)
        self.assertTrue((small.x < 363).any() and (small.x > 363).any())

        # Same zero fall speed. The long jump carries most of the wood
        # behind the heel, to the right as he runs towards the ship.
        run = dock()
        for pose, x, height in ((40, 329, 6), (41, 299, 26), (42, 266, 28), (43, 254, 7)):
            run.step(Footing(x, x, 226, False, False, action=pose, grounded=False,
                             sequence=4, height=height), None)
        run.step(Footing(237, 251, 226, True, False, action=44, sequence=4), None)
        (large, _), = run.knocked
        self.assertEqual(len(large), 4)
        self.assertEqual((large.x > 251).sum(), 3)

    def test_short_forward_jump_sheds_wood_at_the_heel_not_four_ticks_later(self):
        air = rooftop_air(15)
        air.covered.clear()
        dock = RooftopAmbience(15, air, random.Random(1))
        for pose, x, height in ((24, 280, 7), (25, 231, 13), (26, 224, 1)):
            dock.step(Footing(x, 232, 226, False, False, action=pose,
                              grounded=False, sequence=3, height=height), None)
        (chips, _), = dock.knocked
        self.assertEqual(len(chips), 3)
        self.assertEqual((chips.x > 232).sum(), 2)
        self.assertTrue((abs(chips.x - 232) <= 12).all())
        for pose, x in ((27, 206), (28, 204), (29, 183), (30, 182)):
            dock.step(Footing(x, x, 226, False, False, action=pose,
                              grounded=pose == 30, sequence=3, height=int(pose < 30)), None)
        self.assertEqual(dock.knocked, [(chips, 1)])

    def test_splinters_do_not_land_or_slide_on_the_water_by_the_ship(self):
        self.assertFalse(self.landed(18, x=250).knocked)
        dock = self.landed(18, x=265)
        self.assertTrue(dock.knocked)
        for _ in range(roof.SPLINTER_LIFE[1]):
            for chips, _row in dock.knocked:
                self.assertTrue((chips.pixels()[0] >= 255).all())
            dock.step(None, None)
        self.assertFalse(dock.knocked)

    def test_even_a_hard_fall_only_bounces_the_long_chip_once(self):
        for seed in range(16):
            chips = Splinters(200, 226, 1, random.Random(seed))
            bounces = 0
            for _ in range(roof.SPLINTER_LIFE[1]):
                chips.advance()
                if len(chips) and chips.y[0] == chips.rest[0] and chips.dy[0] < 0:
                    bounces += 1
            self.assertEqual(bounces, 1, seed)

    def test_running_splinters_turn_skip_and_settle_in_both_directions(self):
        left = Splinters(200, 226, 0.5, random.Random(2), stride=-17)
        right = Splinters(200, 226, 0.5, random.Random(2), stride=17)
        hidden = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        hidden[:, :205] = True
        arc = []
        for _ in range(roof.SPLINTER_LIFE[1]):
            left.advance()
            right.advance()
            if not len(left):
                break
            xs, ys, rgb = left.pixels()
            mx, my, other = right.pixels()
            numpy.testing.assert_array_equal(xs - 200, 200 - mx)
            numpy.testing.assert_array_equal(ys, my)
            numpy.testing.assert_array_equal(rgb, other)
            numpy.testing.assert_array_equal(left.pixels(hidden)[0], xs[xs >= 205])
            arc.append(round(left.rest[0] - left.y[0]))
        self.assertGreaterEqual(max(arc), 3)
        landed = arc.index(0, arc.index(max(arc)) + 1)
        self.assertGreater(max(arc[landed:]), 0)
        self.assertEqual(arc[-1], 0)
        self.assertEqual(len(left), 0)

    def test_market_jump_lands_on_the_visible_sole_then_releases_only_a_few_grains(self):
        air = rooftop_air(14)
        air.covered.clear()
        street = RooftopAmbience(14, air, random.Random(1))
        # Replay of a standing jump. Frame 81 is grounded, with four pixels
        # of daylight under the drawn shoe. On frame 82 its sole is flat.
        for height in (7, 11, 11, 7):
            street.step(Footing(156, 146, 226, False, False, grounded=False, height=height), None)
        street.step(Footing(156, 157, 226, True, False, action=81), None)
        kick, _row = street.knocked[0]
        self.assertEqual(len(kick.pixels()[0]), 0)
        counts = []
        for tick in range(5):
            street.step(Footing(152, 155, 226, True, False, action=82), None)
            xs, ys, _inks = kick.pixels()
            counts.append(len(xs))
            self.assertTrue((abs(xs - 157) < 14).all())
            self.assertTrue(((ys >= 223) & (ys < 226)).all())
        self.assertGreaterEqual(counts[0], 2)
        self.assertLessEqual(max(counts), 5)
        self.assertEqual(street.knocked, [])

    def test_running_jump_scuffs_the_pavement_even_with_zero_vertical_velocity(self):
        air = rooftop_air(14)
        air.covered.clear()
        street = RooftopAmbience(14, air, random.Random(1))
        for x, height in ((290, 6), (320, 26), (353, 28), (365, 7)):
            street.step(Footing(x, x, 226, False, False, speed=0, grounded=False, height=height), None)
        street.step(Footing(382, 368, 226, True, False), None)
        kick, _row = street.knocked[0]
        kick.advance()
        xs = kick.pixels()[0]
        self.assertGreater(len(xs[xs < 368]), len(xs[xs > 368]))
        self.assertGreater(len(xs), 5)
        self.assertLess(kick.life, roof.KICK_TICKS)

    def test_heavy_market_dust_trails_movement_stays_low_and_breaks_apart(self):
        left = Kick(200, 226, 1, random.Random(3), stride=-5)
        right = Kick(200, 226, 1, random.Random(3), stride=5)
        hidden = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        hidden[:, :212] = True
        counts = []
        for tick in range(roof.KICK_TICKS):
            left.advance()
            right.advance()
            xs, ys, colours = left.pixels()
            counts.append(len(xs))
            self.assertTrue((ys < 226).all() and (ys >= 220).all())
            self.assertTrue((abs(xs - 200) < 30).all())
            self.assertTrue({tuple(colour) for colour in colours.tolist()} <= set(roof.KICK_INKS))
            mirrored, other_y, _colours = right.pixels()
            numpy.testing.assert_array_equal(xs - 200, 200 - mirrored)
            numpy.testing.assert_array_equal(ys, other_y)
            numpy.testing.assert_array_equal(left.pixels(hidden)[0], xs[xs >= 212])
            if tick == 3:
                self.assertGreater((xs > 200).sum(), 2 * (xs < 200).sum())
        self.assertGreater(max(counts), 30)
        self.assertLess(counts[-1], max(counts) / 4)
        self.assertTrue((ys < 225).all(), 'the last powder lifts clear of the stones')
        left.advance()
        self.assertEqual((len(left), len(left.pixels()[0])), (0, 0))

    def test_market_dust_is_confined_to_cobbles_and_forgets_an_interrupted_fall(self):
        air = rooftop_air(14)
        air.covered.clear()
        street = RooftopAmbience(14, air, random.Random(1))
        street.step(Footing(220, 220, 106, False, True, speed=36, grounded=False, height=120), None)
        street.step(Footing(220, 220, 106, True, False), None)
        self.assertEqual(street.knocked, [])
        street.step(Footing(100, 100, 226, False, True, speed=36, grounded=False, height=112), None)
        street.step(None, None)
        for height in (11, 7):
            street.step(Footing(100, 100, 226, False, False, grounded=False, height=height), None)
        street.step(self.DOWN, None)
        kick, _row = street.knocked[0]
        self.assertEqual(len(kick.pixels()[0]), 0)

    def contact(self, kind, x=225, y=104):
        mask = Image.new('L', (1, 1), 255)
        return RooftopEvents(contact=roof.PlasterContact(kind, 0, x, y, mask))

    def grip(self, ambience, running=True):
        if running:
            ambience.advance(footing=Footing(240, 240, 106, False, False, action=42, grounded=False, sequence=4))
        ambience.advance(footing=Footing(236, 236, 106, False, True, grounded=False, sequence=21))
        ambience.advance(events=self.contact('catch'))

    def test_plaster_breaks_at_the_corner_only_once_per_airborne_catch(self):
        for running in (False, True):
            ambience = RooftopAmbience(14, rooftop_air(14), random.Random(6))
            self.grip(ambience, running=running)
            grains = list(ambience.grains)
            self.assertIn(len(grains), (4, 5) if running else (2,))
            self.assertEqual(any(g.turns for g in grains), running)
            self.assertTrue(all(g.x == 225 and 104 <= g.y <= 105 for g in grains))
            self.assertEqual(sum(g.age == 0 for g in grains), 1)
            visible = []
            for _ in range(20):
                points = list(ambience.plaster_pixels())
                visible.append(len({(x, y) for x, y, _ink in points}))
                self.assertTrue(all(205 <= x <= 226 and 99 <= y < 143 for x, y, _ink in points))
                ambience.advance(events=self.contact('catch'))
                self.assertTrue(all(any(g is old for old in grains) for g in ambience.grains))
            if running:
                self.assertGreaterEqual(sum(size >= 7 for size in visible), 4)
            self.assertFalse(ambience.grains)

    def test_boot_needs_a_jump_contact_at_the_rim_and_a_free_fall_lands_only_once(self):
        for kind, sequence, first, final in (('push', 4, 38, 39), ('land', 4, 43, 44),
                                              ('land', 3, 25, 26), ('land', 11, 81, 82)):
            for x, y, count in ((225, 106, 2), (217, 106, 0), (225, 98, 0)):
                ambience = RooftopAmbience(14, rooftop_air(14), random.Random(6))
                ambience.advance(footing=Footing(x, x, 106, False, False, action=first, sequence=sequence))
                current = Footing(x, x, 106, True, False, action=final, sequence=sequence)
                events = self.contact(kind, x, y)
                ambience.advance(footing=current, events=events)
                self.assertEqual(len(ambience.grains), count)
                self.assertEqual(any(g.turns for g in ambience.grains), bool(count and kind == 'land'))
                ambience.advance(footing=current, events=events)
                self.assertEqual(len(ambience.grains), count)
                self.assertIsNone(ambience.world.last_plaster_break)
        ambience = RooftopAmbience(14, rooftop_air(14), random.Random(6))
        ambience.advance(footing=Footing(225, 225, 106, False, True, grounded=False, sequence=12))
        for action in (107, 108):
            ambience.advance(footing=Footing(225, 225, 106, True, False, action=action, sequence=17),
                             events=self.contact('land'))
            self.assertEqual(len(ambience.grains), 2)

    def test_successive_grips_change_the_break_and_keep_it_for_the_whole_fall(self):
        air = rooftop_air(14)
        ambience = RooftopAmbience(14, air, random.Random(17))
        sequence = []
        # The number of drawn fragments and when they loosen distinguish
        # the broad flake, the split sliver and the late crumb after grit.
        for _ in range(12):
            self.grip(ambience)
            fragments = [grain for grain in ambience.grains if grain.turns]
            signature = tuple(grain.turns for grain in fragments)
            sequence.append(signature)
            if signature == (roof.PLASTER_CRUMB,):
                self.assertIn(fragments[0].age, (-4, -5))
            else:
                self.assertEqual(fragments[0].age, 0)
            for _ in range(20):
                ambience.advance(events=self.contact('catch'))
            self.assertFalse(ambience.grains)
        shapes = {(roof.PLASTER_TURNS,), (roof.PLASTER_SLIVER, roof.PLASTER_CRUMB), (roof.PLASTER_CRUMB,)}
        for i in range(0, len(sequence), 3):
            self.assertEqual(set(sequence[i:i + 3]), shapes)
        self.assertTrue(all(first != second for first, second in zip(sequence, sequence[1:])))

    def test_a_sole_hidden_by_the_facade_cannot_loosen_the_nearby_corner(self):
        air = rooftop_air(14)
        air.covered[0][106, 224] = True
        ambience = RooftopAmbience(14, air, random.Random(6))
        for pose in (38, 39):
            ambience.advance(footing=Footing(224, 224, 106, True, False, action=pose, sequence=4),
                             events=self.contact('push', 224, 106) if pose == 39 else None)
        self.assertFalse(ambience.grains)

    def test_foreground_clips_each_pixel_of_a_turning_flake_at_its_original_depth(self):
        air = rooftop_air(14)
        near = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        near[104, 225] = True
        near[105, 225] = True
        air.covered = {0: near, 1: numpy.zeros_like(near)}
        ambience = RooftopAmbience(14, air, random.Random(1))
        ambience.grains.append(roof.Grain(225, 104, 0, -1, 1.65, 0.75, 14, 0, roof.PLASTER_TURNS))
        # The Prince moves to the lower floor. Only the single corner of the
        # flake through the opening belongs in front of this two-pixel rail.
        ambience.floor_row = 1
        self.assertEqual(list(ambience.plaster_pixels()), [(226, 104, roof.MARKET_PLASTER[2])])
        frame = Image.new('RGBA', (WIDTH, HEIGHT), (8, 8, 8, 255))
        shown = numpy.asarray(ambience.draw(frame))
        ambience.grains.clear()
        base = numpy.asarray(ambience.draw(frame))
        ys, xs = numpy.nonzero((shown != base).any(axis=2))
        self.assertEqual(list(zip(xs, ys)), [(226, 104)])


class PrinceStrideTests(unittest.TestCase):
    def room(self, index, seed=7):
        world = RooftopWorld({index: (0, 0)}, random.Random(seed))
        air = rooftop_air(index)
        air.covered.clear()
        return world.enter(index, air)

    def stride(self, room, direction=-1, x=200, floor=226, sequence=201, distance=7):
        # The body advances seven pixels on 9 -> 10 while the shoe moves one.
        room.advance(footing=Footing(x, x - direction, floor, True, False, action=9, sequence=sequence))
        room.advance(footing=Footing(x + distance * direction, x, floor, True, False,
                                    action=10, sequence=sequence))

    def test_running_uses_one_chip_or_a_few_grains_behind_the_heel(self):
        for direction in (-1, 1):
            pier = self.room(15)
            state = (pier.rng.getstate(), pier.guard_rng.getstate(), pier.plaster_rng.getstate())
            self.stride(pier, direction)
            (chips, row), = pier.knocked
            self.assertEqual((row, len(chips)), (1, 1))
            self.assertLess((chips.x[0] - 200) * direction, 0)
            self.assertFalse(pier.landed)
            self.assertEqual(state, (pier.rng.getstate(), pier.guard_rng.getstate(), pier.plaster_rng.getstate()))
            market = self.room(14)
            self.stride(market, direction)
            (dust, _), = market.knocked
            self.assertEqual(dust.side, -direction)
            self.assertFalse(market.landed)
            counts = []
            for _ in range(roof.KICK_TICKS):
                if not market.knocked:
                    break
                xs = dust.pixels()[0]
                self.assertTrue(((xs - 200) * direction < 0).all())
                counts.append(len(xs))
                market.advance()
            self.assertTrue(0 < max(counts) < 6)
            self.assertFalse(market.knocked)

    def test_only_the_running_dice_change_on_a_retry(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(SimpleNamespace(kind=5, number=1), preload_room=False)
        renderer.rooftop_layout = lambda: {15: (0, 0)}
        renderer.rooftop_seed = 7
        air = rooftop_air(15)
        air.covered.clear()
        first = renderer.rooftop_room(15, air)
        self.stride(first)
        self.assertTrue(first.knocked)
        self.assertIs(renderer.rooftop_room(15, air), first)
        renderer.restart_ambience()
        retry = renderer.rooftop_room(15, air)
        self.stride(retry)
        self.assertFalse(retry.knocked)
        self.assertEqual(first.world.seed, retry.world.seed)
        self.assertEqual(first.rng.getstate(), retry.rng.getstate())
        self.assertEqual(first.guard_rng.getstate(), retry.guard_rng.getstate())

    def test_an_ordinary_step_a_cut_or_a_covered_boot_stays_quiet(self):
        for sequence in (1, 2, 6, 13, 42, 43):
            room = self.room(15)
            self.stride(room, sequence=sequence)
            self.assertFalse(room.knocked)
        for room_id, x, floor, distance in ((3, 200, 226, 7), (14, 200, 106, 7), (18, 245, 226, 7),
                                           (15, 200, 226, 0), (15, 200, 226, 80)):
            room = self.room(room_id)
            self.stride(room, x=x, floor=floor, distance=distance)
            self.assertFalse(room.knocked)
        room = self.room(14)
        room.air.covered[1] = numpy.ones((HEIGHT, WIDTH), dtype=bool)
        self.stride(room)
        self.assertFalse(room.knocked)
        room.air.covered.clear()
        room.advance(footing=None)
        room.advance(footing=Footing(193, 200, 226, True, False, action=10, sequence=201))
        self.assertFalse(room.knocked)

    def test_only_some_eligible_strides_scuff_and_the_next_cycle_stays_quiet_across_a_cut(self):
        quiet = self.room(15, seed=1)
        self.stride(quiet)
        self.assertFalse(quiet.knocked)
        market = self.room(14)
        self.stride(market)
        self.assertTrue(market.knocked)
        pier = market.world.enter(15, rooftop_air(15))
        pier.air.covered.clear()
        for _ in range(6):
            market.advance()
        state = market.world.stride_rng.getstate()
        self.stride(pier)
        self.assertFalse(pier.knocked)
        self.assertEqual(pier.world.stride_rng.getstate(), state)

    def test_scuffs_can_coexist_across_the_street_but_never_pile_up_at_the_same_feet(self):
        for other, count in ((202, 1), (411, 2)):
            room = self.room(14)
            guard = Kick(other, 226, 0.15, room.guard_rng, stride=-8)
            room.knocked.append((guard, 1))
            self.stride(room)
            self.assertIs(room.knocked[0][0], guard)
            self.assertEqual(len(room.knocked), count)


class GuardDustTests(unittest.TestCase):
    def room(self, index):
        air = rooftop_air(index)
        air.covered.clear()
        if index == 0:
            air.lips = (roof.PlasterLip(172, 226, 1, 1),)
        return RooftopAmbience(index, air, random.Random(13))

    def boot(self, key, x, pose, kind=None, *, floor=226, speed=None):
        mask = Image.new("L", (16, 3), 255)
        touch = roof.PlasterContact(kind, 1, x + 1, floor - 2, mask) if kind else None
        return roof.GuardStep(key, x, floor, pose, speed, touch)

    def advance(self, room, *steps):
        room.step(None, RooftopEvents(steps=steps))

    def test_dock_watch_starts_per_guard_and_resets_on_motion_or_disappearance(self):
        from dataclasses import replace

        room = self.room(18)
        lead = replace(self.boot(9, 299, (77, 166)), watching=True)
        second = replace(self.boot(5, 326, (77, 166)), watching=True)
        self.advance(room, lead)
        self.advance(room, second, lead)
        self.advance(room, lead, second)
        self.assertEqual(room.watch_ticks, {(9, 299): 2, (5, 326): 1})
        self.advance(room, replace(second, x=325), replace(lead, watching=False))
        self.assertEqual(room.watch_ticks, {(5, 325): 0})
        self.advance(room)
        self.assertFalse(room.watch_ticks)

    def test_pursuit_uses_the_same_visible_rim_as_the_prince(self):
        for x, hit in ((161, True), (143, False)):
            # Same running jump, two different takeoff points in the replay.
            room = self.room(0)
            self.advance(room, self.boot(1, x + 22, (100, 211)))
            self.advance(room, self.boot(1, x, (100, 212), 'land'))
            self.assertEqual(bool(room.grains), hit)
            if hit:
                self.assertEqual((room.grains[0].x, room.grains[0].turns), (172, roof.PLASTER_CRUMB))
            self.assertFalse(room.landed)
            self.assertIsNone(room.last)
        room = self.room(0)
        self.advance(room, self.boot(1, 193, (100, 206)), self.boot(2, 194, (100, 206)))
        self.advance(room, self.boot(2, 162, (100, 207), 'push'), self.boot(1, 161, (100, 207), 'push'))
        self.assertEqual(len(room.grains), 2)
        self.assertFalse(any(g.turns for g in room.grains))

    def test_dock_scuffs_follow_the_guards_depth_and_leave_a_gap_for_the_group(self):
        room = self.room(18)
        for key in range(3):
            if key:
                for _ in range(6):
                    self.advance(room)
            self.advance(room, self.boot(key, 401, (208, 194), floor=219))
            self.advance(room, self.boot(key, 393, (208, 195), 'run', floor=219))
            if key == 1:  # eight ticks since the first, no new chip
                self.assertEqual(room.next_scuff, 2 + roof.GUARD_SCUFF_GAP)
                continue
            (chips, row), = room.knocked
            self.assertEqual((len(chips), row), (1, 1))
            self.assertGreater(chips.x[0], 401)
            self.assertTrue((chips.pixels()[1] < 219).all())
        self.assertEqual(room.next_scuff, room.tick + roof.GUARD_SCUFF_GAP)

    def test_market_scuffs_are_spaced_even_when_the_first_dust_is_gone(self):
        room = self.room(14)
        for key in (1, 2):
            self.advance(room, self.boot(key, 410, (208, 194)))
            self.advance(room, self.boot(key, 402, (208, 195), 'run'))
            if key == 1:
                (dust, _), = room.knocked
                self.assertIs(dust.frames, roof.DUST_SCUFF)
                self.assertEqual(dust.side, 1)
                for _ in range(6):
                    self.advance(room)
            self.assertFalse(room.knocked)
        self.advance(room, self.boot(2, 370, (209, 219), speed=33))
        self.advance(room, self.boot(2, 372, (187, 220), 'fall'))
        self.assertIs(room.knocked[0][0].frames, roof.DUST_ROLL)

    def test_landing_uses_the_same_guard_even_if_the_draw_order_changes(self):
        room = self.room(14)
        self.advance(room, self.boot(1, 370, (209, 219), speed=33), self.boot(2, 380, (208, 194)))
        self.advance(room, self.boot(2, 381, (187, 220), 'fall'), self.boot(1, 372, (187, 220), 'fall'))
        (dust, _), = room.knocked
        self.assertEqual(dust.foot, 380)
        self.assertIs(dust.frames, roof.DUST_ROLL)
        self.assertIsNone(room.floor_row)
        self.assertFalse(room.landed)

    def test_cuts_repeated_poses_and_covered_feet_cannot_fake_a_footfall(self):
        room = self.room(15)
        tail = self.boot(1, 410, (208, 194))
        heel = self.boot(1, 402, (208, 195), 'run')
        self.advance(room, tail)
        room.step(None, None)
        self.advance(room, heel)
        self.advance(room, heel)
        self.advance(room, self.boot(2, 410, (208, 194)))
        self.advance(room, heel)
        self.advance(room, self.boot(1, 470, (208, 194)))
        self.advance(room, heel)
        self.assertFalse(room.knocked)
        room.air.covered[1] = numpy.ones((HEIGHT, WIDTH), dtype=bool)
        self.advance(room, tail)
        self.advance(room, heel)
        self.assertFalse(room.knocked)

    def test_guard_does_not_change_the_princes_chips_or_rolls(self):
        room = self.room(15)
        before = room.rng.getstate(), room.plaster_rng.getstate()
        self.advance(room, self.boot(1, 183, (100, 211)))
        self.advance(room, self.boot(1, 161, (100, 212), 'land'))
        (chips, _), = room.knocked
        self.assertGreater(len(chips), 1)
        self.assertEqual((room.rng.getstate(), room.plaster_rng.getstate()), before)
        self.assertFalse(room.landed)

    def test_live_boot_mask_uses_the_guard_art_and_ignores_dead_or_absent_runners(self):
        from pop2.environments import Rooftops

        body = Image.new('RGBA', (18, 30))
        body.putpixel((11, 29), (12, 12, 12, 255))
        art = SimpleNamespace(body=Mock(return_value=body), bounds=Mock(return_value=(160, 197, 177, 226)))
        state = SimpleNamespace(action=211, sequence_id=100, facing=0, target_x=183, actor_type=2, current_y=-10)
        motion = SimpleNamespace(dead=False, falling=False)
        guard = SimpleNamespace(terrain_motion=motion, state=state, row=1, room=0, alive=True, palette_variant=2)
        combat = SimpleNamespace(visible_guards=lambda: [guard], opponent_to_fight=lambda **kw: None)
        scene = SimpleNamespace(guard_art=art, combat=combat, terrain_motion=None, peaceful=False)
        env = Rooftops(scene)
        prior, = env.ambience_events().steps
        self.assertIsNone(prior.contact)
        state.action, state.current_y, state.target_x = 212, 0, 161
        for state.facing, column in ((0, 171), (1, 166)):
            step, = env.ambience_events().steps
            self.assertEqual(step.key, prior.key)
            self.assertTrue(step.contact.touches(roof.PlasterLip(column, 226, 1, 1)))
            self.assertFalse(step.contact.touches(roof.PlasterLip(column + 4, 226, 1, 1)))
        motion.dead = True
        self.assertFalse(env.ambience_events().steps)
        motion.dead, scene.peaceful = False, True
        self.assertFalse(env.ambience_events().steps)


class AmbienceTests(unittest.TestCase):
    def frame(self):
        return Image.fromarray(painted_room()[0]).convert('RGBA')

    def run_world(self, seed, ticks=200):
        world = RooftopWorld({3: (0, 0), 1: (-WIDTH, 0)}, random.Random(seed))
        start = world.enter(3, rooftop_air(3, test_window(), doves=(0, WIDTH)))
        world.enter(1, rooftop_air(1))
        steps = running(480)
        frames = []
        for tick in range(ticks):
            footing = next(steps) if tick > 40 else None
            start.advance(footing=footing, events=RooftopEvents(opening='window' if tick == 0 else 'done'))
            frames.append(start.draw(self.frame()).tobytes())
        return frames

    def test_its_random_numbers_are_its_own_and_a_seed_makes_it_again(self):
        state = random.getstate()
        first = self.run_world(7)
        self.assertEqual(random.getstate(), state)
        self.assertEqual(first, self.run_world(7))
        self.assertNotEqual(first, self.run_world(8))

    def test_drawing_leaves_the_frame_alone_and_keeps_its_mode(self):
        ambience = RooftopAmbience(0, rooftop_air(), random.Random(3))
        frame = self.frame()
        before = frame.tobytes()
        for _tick in range(20):
            ambience.advance(footing=Footing(30, 30, 226, True, False))
        drawn = ambience.draw(frame)
        self.assertEqual(frame.tobytes(), before)
        self.assertEqual(drawn.mode, 'RGBA')
        self.assertNotEqual(drawn.tobytes(), before)

    def test_the_level_map_places_each_room(self):
        links = {(3, 'left'): 1, (1, 'left'): 2, (1, 'right'): 3, (2, 'down'): 14}
        terrain = SimpleNamespace(neighbor=lambda room, side: links.get((room, side)))
        self.assertEqual(level_layout(terrain, 3, {1, 2, 3, 14}),
                         {3: (0, 0), 1: (-WIDTH, 0), 2: (-2 * WIDTH, 0), 14: (-2 * WIDTH, roof.ROOM_TALL)})


class EnvironmentTests(unittest.TestCase):
    def scene(self, enabled):
        return SimpleNamespace(cave_ambience_enabled=enabled, level_renderer=Mock(), room_id=3, level_map=None,
                               terrain_motion=None, opening=None, combat=None, peaceful=True, sequence_state=None,
                               ledge_hanging=False, ledge_climbing=False)

    def test_level_one_moves_its_ambience_only_while_it_is_on(self):
        from pop2.environments import Rooftops

        for enabled in (False, True):
            scene = self.scene(enabled)
            Rooftops(scene).advance_ambience()
            self.assertEqual(scene.level_renderer.advance_ambience.called, enabled)
        events = scene.level_renderer.advance_ambience.call_args.kwargs['events']
        self.assertEqual(events, RooftopEvents())

    def test_fingers_and_soles_follow_the_drawn_pose_in_both_directions(self):
        from pop2.environments import Rooftops

        scene = self.scene(True)
        sprite = Image.new('RGBA', (18, 30))
        sprite.paste((50, 20, 10, 255), (3, 0, 7, 4))
        sprite.putpixel((11, 29), (12, 12, 12, 255))
        scene.player_sprite = Mock(return_value=sprite)
        scene.ledge_hanging = True
        state = scene.sequence_state = SimpleNamespace(action=80, facing=0, sequence_id=15, source_sequence_id=15)
        env = Rooftops(scene)
        for facing, finger, toe, outward in ((0, 103, 111, 1), (1, 114, 106, -1)):
            state.facing = facing
            touch = env.plaster_contact(2, 100, 221)
            self.assertTrue(touch.touches(roof.PlasterLip(finger, 224, 1, outward)))
            self.assertFalse(touch.touches(roof.PlasterLip(finger, 224, 1, -outward)))
            self.assertFalse(touch.touches(roof.PlasterLip(finger + 7, 224, 1, outward)))
            scene.ledge_hanging = False
            state.sequence_id, state.action = 4, 39
            boot = env.plaster_contact(2, 100, 221)
            self.assertTrue(boot.touches(roof.PlasterLip(toe, 250, 2, outward)))
            self.assertFalse(boot.touches(roof.PlasterLip(toe + 4, 250, 2, outward)))
            scene.ledge_hanging = True
            state.sequence_id, state.action = 15, 80
        for state.action, state.source_sequence_id in ((79, 24), (80, 24), (91, 68), (91, 25)):
            self.assertIsNone(env.plaster_contact(2, 100, 221))
        scene.ledge_climbing = True
        state.action, state.source_sequence_id = 80, 15
        self.assertIsNone(env.plaster_contact(2, 100, 221))

    def test_the_escape_is_told_to_it(self):
        from pop2.environments import Rooftops

        scene = self.scene(True)
        scene.opening = SimpleNamespace(phase='fall', tick=5)
        events = Rooftops(scene).ambience_events()
        self.assertEqual((events.opening, events.opening_tick), ('fall', 5))


@unittest.skipUnless(ROOFTOPS_INSTALLED, 'Imported rooftop resources required')
class LevelOneTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        level = LevelDefinition.read(load_resource_file('Prince.rsrc'), 1)
        cls.renderer = renderer = LevelRenderer(level, preload_room=False)
        read, cls.kind = renderer.ambience_kind()
        cls.air = {room: read(1, room, renderer.room(room)) for room in (3, 9, 14)}

    def test_the_watchers_move_only_above_their_feet_after_the_ship_grip(self):
        from pop2.combat_art import opponent_artwork, sword_palette_for_level
        from pop2.environments import Rooftops
        from pop2.render_opening import load_resource_file

        prince = load_resource_file('Prince.rsrc')
        base = int.from_bytes(prince['SHPL'][1000]['data'][:2], 'big')
        art = opponent_artwork(self.renderer.level, prince['SHAP'], base, sword_palette_for_level(prince, 5))
        state = SimpleNamespace(action=166, actor_type=2, level_kind=5, facing=0, current_y=0, source_sequence_id=0)
        guard = SimpleNamespace(state=state, terrain_motion=object(), room=18, row=1, alive=True,
                                sword_drawn=False, palette_variant=1)
        drawn = SimpleNamespace(room=18, watch_ticks={})
        scene = SimpleNamespace(room_id=18, combat=SimpleNamespace(rooftop_escape=True), guard_art=art,
                                level_renderer=SimpleNamespace(drawn_ambience=drawn))
        env = Rooftops(scene)
        for x, ground, start, peak in ((299, 226, 5, 12), (326, 219, 6, 13), (362, 224, 3, 5)):
            state.target_x = x
            bounds = art.bounds(state, ground)
            before = Image.new("RGBA", (WIDTH, HEIGHT))
            sword = art.draw(before, state, ground)
            body = art.body(state).tobytes()
            after = Image.new("RGBA", before.size)
            key = id(guard.terrain_motion), x
            drawn.watch_ticks[key] = start - 1
            self.assertIsNone(env.draw_ambient_guard(after, guard, bounds))
            drawn.watch_ticks[key] = peak
            scene.combat.rooftop_escape = False
            self.assertIsNone(env.draw_ambient_guard(after, guard, bounds))
            self.assertIsNone(after.getbbox())
            scene.combat.rooftop_escape = True
            moved = env.draw_ambient_guard(after, guard, bounds)
            self.assertNotEqual(before, after)
            self.assertEqual(art.body(state).tobytes(), body)
            self.assertEqual((state.action, state.target_x), (166, x))
            feet = (0, ground - 10, WIDTH, HEIGHT)
            self.assertEqual(after.crop(feet), before.crop(feet))
            if x == 299:
                self.assertGreater(moved[3], sword[3])
            else:
                self.assertEqual(moved, sword)
                head = (0, 0, WIDTH, bounds[1] + 17)
                old, new = before.crop(head).getbbox(), after.crop(head).getbbox()
                if x == 326:
                    self.assertEqual(new[0], old[0] - 4)
                else:
                    self.assertEqual(new[1], old[1] - 2)
            again = Image.new("RGBA", before.size)
            self.assertEqual(env.draw_ambient_guard(again, guard, bounds), moved)
            self.assertEqual(again, after)

    def test_the_tower_grilles_stay_original_even_during_a_gust(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        still = renderer.room(9).flattened()
        renderer.ambient_layer(still, 9)
        grilles = (0, 250, 220, HEIGHT)
        rail = (341, 209, 478, 215)
        seen = False
        for tick in range(130):
            renderer.rooftop_world.tick = tick
            after = renderer.ambient_layer(still, 9)
            self.assertEqual(after.crop(grilles), still.crop(grilles))
            if after.crop(rail) != still.crop(rail):
                seen = True
                self.assertEqual(after, renderer.ambient_layer(still, 9))
        self.assertTrue(seen)
        self.assertEqual(still, renderer.room(9).flattened())

    def test_the_two_last_gaps_keep_the_open_sky_below_the_clouds(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        for room in (10, 11):
            still = renderer.room(room).flattened()
            result = renderer.ambient_layer(still, room)
            below = (0, 240, WIDTH, HEIGHT)
            self.assertEqual(result.crop(below), still.crop(below))
            self.assertEqual(result, renderer.ambient_layer(still, room))
            self.assertEqual(still, renderer.room(room).flattened())

    def test_heavy_blue_rug_stays_folded_through_both_gusts_and_the_puff(self):
        from pop2.level_rendering import LevelRenderer
        from pop2.market_breeze import CYCLE

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        still = renderer.room(14).flattened()
        fold = (350, 276, 378, 301)
        original = still.crop(fold)
        renderer.ambient_layer(still, 14)
        for tick in range(CYCLE):
            renderer.rooftop_world.tick = tick
            self.assertEqual(renderer.ambient_layer(still, 14).crop(fold), original, tick)

    def test_swinging_goods_uncover_the_wall_and_mask_runners_in_the_same_pose(self):
        from pop2.level_rendering import LevelRenderer
        from pop2.market_breeze import CYCLE, STALL
        from pop2.scene_prototype import ScenePrototype

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        art = renderer.room(14)
        still = art.flattened()
        renderer.ambient_layer(still, 14)
        room = renderer.drawn_ambience
        scene = SimpleNamespace(room_id=14, room_cache={14: art}, level_renderer=renderer,
                                cave_ambience_enabled=True, game=SimpleNamespace(level=renderer.level))
        original = art.actor_occlusion[1].copy()
        wall = numpy.asarray(art.background.crop(STALL).convert('RGB'))
        fixed = numpy.asarray(original.crop(STALL)) > 0
        runner = Image.new('RGBA', still.size)
        runner.paste((1, 2, 3, 255), STALL)
        moved = False
        for tick in range(CYCLE):
            room.world.tick = tick
            frame = renderer.ambient_layer(still, 14)
            mask = room.market_mask(art.actor_occlusion[1])
            covered = numpy.asarray(mask.crop(STALL)) > 0
            moved |= not numpy.array_equal(covered, fixed)
            self.assertEqual(covered.sum(), fixed.sum())
            for knot in ((255, 173), (266, 177), (282, 179), (296, 179)):
                self.assertEqual(mask.getpixel(knot), 255)
            ink = numpy.asarray(frame.crop(STALL).convert('RGB'))
            numpy.testing.assert_array_equal(ink[~covered], wall[~covered])
            behind = ScenePrototype.composite_actor(scene, frame, runner.copy(), row=1)
            visible = numpy.asarray(behind.crop(STALL).convert('RGB'))
            numpy.testing.assert_array_equal(visible[covered], ink[covered])
            self.assertTrue((visible[~covered] == (1, 2, 3)).all())
            self.assertIs(room.market_mask(art.actor_occlusion[2]), art.actor_occlusion[2])
        self.assertTrue(moved)
        self.assertIsNone(room.stall_cover)
        self.assertEqual(original, art.actor_occlusion[1])
        self.assertEqual(still, art.flattened())

    def test_level_one_is_the_rooftops(self):
        self.assertEqual(self.kind, self.renderer.rooftop_room)

    def test_original_painted_rims_at_the_players_depth(self):
        # Each coordinate is the crest on the boot plane. The old wrist scan
        # picked (177, 228) in room 0 and even a decorative tooth in room 9.
        for room, row, x, y in ((0, 1, 172, 226), (2, 1, 172, 226), (3, 1, 428, 227),
                                (9, 0, 226, 107), (10, 1, 73, 226), (14, 0, 225, 104)):
            air = self.air.get(room) or roof.rooftop_air(1, room, self.renderer.room(room))
            self.assertIn(roof.PlasterLip(x, y, row, -1 if room == 14 else 1), air.lips)
            self.assertFalse(air.covered[row][y, x])
        for room, x, y in ((0, 326, 224), (10, 275, 104), (18, 275, 224)):
            air = roof.rooftop_air(1, room, self.renderer.room(room))
            self.assertFalse(any(abs(p.x - x) <= 2 and abs(p.y - y) <= 2 for p in air.lips))

    def test_the_palace_rail_the_window_and_the_glass(self):
        air = self.air[3]
        rail = [perch for perch in air.perches if perch.y == 212 and not perch.tip]
        self.assertTrue(rail)
        self.assertLessEqual(min(perch.x0 for perch in rail), 190)
        self.assertGreaterEqual(max(perch.x1 for perch in rail), 395)
        self.assertEqual(air.doves, roof.DOVE_SPANS[3])
        window = air.window
        self.assertEqual(window.sill, 108)
        # The dark of the room and the curtain at rest in it.
        self.assertGreater(window.inside.sum(), 1000)
        self.assertTrue(260 <= window.middle <= 285)
        self.assertEqual(len(air.shards), 2)

    def test_the_glass_is_a_broken_lattice_left_in_the_windows_frame_clear_of_the_guards_face(self):
        air = self.air[3]
        window = air.window
        left, top, _right, _bottom = window.box
        inside = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
        inside[top:top + window.inside.shape[0], left:left + window.inside.shape[1]] = window.inside
        (ys, xs, kinds, crossed), (glass_xs, glass_ys, shades) = air.shards
        self.assertTrue(inside[ys, xs].all() and inside[glass_ys, glass_xs].all(), 'in the opening')
        self.assertGreaterEqual(len(glass_xs), 20, 'a little more glass than the twenty-second round')
        self.assertGreaterEqual(len(xs), 40)
        # Whole under the arch's point, only stubs lower down: nothing between them.
        rows = set(ys.tolist()) | set(glass_ys.tolist())
        self.assertFalse(rows & set(range(63, 95)))
        self.assertTrue(rows & set(range(37, 48)) and rows & set(range(53, 63)) and rows & set(range(95, 104)))
        # Keep the space over the curtain clear to the right of the central bar.
        self.assertFalse(any(x > roof.LATTICE_MIDDLE[0] for x in xs.tolist()))
        # The X touches both the side jamb and the crossbar.
        corner = {(x, y) for x, y in zip(xs.tolist(), ys.tolist()) if 50 <= y < 63}
        cross = next(bar for bar in roof.LATTICE_BARS if bar[:2] == (264, 57))
        under = {}
        for x, y in roof.line(*cross):
            under[x] = max(under.get(x, y), y)
        self.assertTrue(all(y <= under.get(x, -1) for x, y in corner), 'nothing hangs below the cross bar')
        self.assertTrue(any(x == cross[0] and y < cross[1] for x, y in corner), 'hanging from the frame')
        piece, todo = set(), [min(corner)]
        while todo:
            x, y = todo.pop()
            if (x, y) in corner and (x, y) not in piece:
                piece.add((x, y))
                todo += [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)]
        self.assertEqual(piece, corner, 'one piece, the X on the cross bar')
        # The glass is where the room's dark is behind it: over the curtain it would not show.
        flat = self.renderer.room(3).flattened().convert('RGBA')
        frame = numpy.asarray(flat)[..., :3].astype(int)
        self.assertGreater((frame[glass_ys, glass_xs].sum(axis=1) < roof.LATTICE_DARK).mean(), 0.9)
        # Its bars lit against the dark, and some brown against the curtain.
        _glass, (bar_xs, bar_ys, colours) = roof.lattice_pixels(flat, air.shards)
        lit = [tuple(colour) == roof.LATTICE_LIT for colour in colours.tolist()]
        dark = frame[bar_ys, bar_xs].sum(axis=1) < roof.LATTICE_DARK
        self.assertTrue(all(lit[index] for index, kind in enumerate(kinds.tolist()) if kind == 1))
        self.assertTrue(all(lit[index] for index, kind in enumerate(kinds.tolist())
                            if kind == 0 and dark[index] and not crossed[index]))
        self.assertTrue(any(not on for on in lit))
        for x, y in SHARD_GLINTS:
            self.assertIn((x, y), set(zip(glass_xs.tolist(), glass_ys.tolist())))
        scene = WindowScene(random.Random(1), window, air.shards)
        for facing in (0, 1):
            scene.guard_facing = facing
            face = scene.face_row()
            self.assertFalse(set(range(face - 10, face + 7)) & rows, facing)

    def test_pigeons_stand_on_the_finials_and_the_rails_of_the_rooftops(self):
        air = self.air[9]
        self.assertIsNone(air.window)
        self.assertGreaterEqual(len([perch for perch in air.perches if perch.tip and perch.y == 188]), 5)
        self.assertTrue(any(not perch.tip and perch.row >= 0 for perch in air.perches))

    def test_harbour_clouds_stay_behind_the_market_cliffs_and_moving_rigging(self):
        from pop2.harbor import Harbor
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        blues = ((112, 176, 240), (128, 176, 240), (144, 192, 240))
        step = 8
        for room in (14, 15, roof.SHIP_ROOM):
            art = renderer.room(room)
            frame = renderer.animated_layer(art.background.copy(), room, Harbor(ship_frame=step))
            frame = Image.alpha_composite(frame, art.foreground)
            with patch.object(roof, 'HARBOR_CLOUDS', ()):
                clear = renderer.ambient_layer(frame, room)
            cloudy = renderer.ambient_layer(frame, room)
            changed = numpy.any(numpy.asarray(cloudy) != numpy.asarray(clear), axis=2)
            self.assertTrue(changed.any(), room)
            self.assertFalse(changed[125:].any(), room)
            self.assertLessEqual(set(map(tuple, numpy.asarray(clear)[changed, :3])), set(roof.HARBOR_RAMP))
            # Keep the cliff repair and posed rig in the reference image.
            with patch.object(renderer.drawn_ambience, 'harbor_sky_mask', False):
                base = renderer.ambient_layer(frame, room)
            before = numpy.asarray(base)[:, :, :3]
            altered = numpy.any(numpy.asarray(cloudy)[:, :, :3] != before, axis=2)
            self.assertFalse(altered[125:].any())
            self.assertLessEqual(set(map(tuple, before[altered])), set(blues))

            if room == roof.SHIP_ROOM:
                # Build the opposite way around, painting the complete posed rig over
                # the clouds. A one-pixel gap at either edge of the loose rope matters.
                pose = Image.fromarray(renderer.drawn_ambience.rigging.pose(step))
                box = (0, 0, pose.width - 2 * step, pose.height)
                expected = Image.fromarray(roof.harbor_sky(0, 0)).convert('RGBA').crop(box)
                expected.alpha_composite(pose, (-2 * step, 0))
                self.assertEqual(cloudy.crop(box).tobytes(), expected.tobytes())

    def test_market_sky_does_not_open_rooftop_perches(self):
        self.assertEqual(self.air[14].perches, ())
        self.assertFalse(self.air[14].sky.any())

    def test_its_colours_are_the_rooftops_palette(self):
        from pop2.render_opening import decode_ctbl, load_resource_file

        palette = {tuple(colour[:3]) for colour in
                   decode_ctbl(load_resource_file('Rooftops.rsrc')['CTBL'][3500]['data']).values()}
        inks = (set(roof.PIGEON_INKS.values()) | set(roof.DOVE_INKS.values()) | set(roof.KITE_INKS.values())
                | set(roof.PLASTER_INKS)
                | {roof.LATTICE_BAR, roof.LATTICE_LIT, roof.SHARD_SPARK, roof.SHARD_PALE} | set(roof.GLASS_SHADES.values())
                | set(roof.CHIP_INKS.values()) | {roof.FALL_CREAM, roof.FALL_BLUE} | {roof.CLOUD_LIGHT} | set(SKY_RAMP))
        self.assertTrue(inks <= palette)

    def test_the_landings_colours_are_the_harbours_palette(self):
        from pop2.render_opening import decode_ctbl, load_resource_file

        palette = {tuple(colour[:3]) for colour in
                   decode_ctbl(load_resource_file('Rooftops.rsrc')['CTBL'][3501]['data']).values()}
        self.assertTrue(set(market_cat.INKS.values()) <= palette)
        self.assertTrue(set(roof.SPLINTER_INKS) | {roof.SPLINTER_EDGE} | set(roof.KICK_INKS) | set(roof.MARKET_PLASTER) <= palette)

    def test_the_crashs_glass_strikes_the_floor_and_its_fine_glass_goes_on_falling_to_it(self):
        # Continue the flight all the way to the floor.
        frames, ground = self.air[3].fall
        floor, corner, edge = ground
        self.assertEqual((floor, corner), (212, 407))
        for seed in range(4):
            falling = roof.falling_glass(frames, ground, random.Random(seed))
            drawn = {tick: {(x, y): tuple(colour) for x, y, colour in
                            zip(xs.tolist(), ys.tolist(), colours.tolist())} for tick, (xs, ys, colours) in falling.items()}
            # The shards strike: a white flash on the floor with pale arms, frame 4's by the
            # tower's foot on tick 5 and frame 5's two on tick 6.
            self.assertEqual(min(drawn), 5)
            for tick, count in ((5, 1), (6, 2)):
                flashes = [x for (x, y), colour in drawn[tick].items() if y == floor - 1 and colour == roof.SHARD_SPARK
                           and drawn[tick].get((x - 1, y)) == roof.GLASS_SHADES['e']
                           and drawn[tick].get((x, y - 1)) == roof.GLASS_SHADES['e']]
                self.assertGreaterEqual(len(flashes), count, (seed, tick))
            # No floor flash or spray high over the flock beyond the balcony.
            self.assertFalse(any(x >= 430 for pixels in drawn.values() for x, _ in pixels))
            # The fine glass is still coming down the tower's wall when the game's own
            # frames drop it (tick 5), and some of it reaches the floor.
            self.assertGreater(len([1 for x, y in drawn[5] if x <= 350 and y < floor - 3]), 20)
            self.assertTrue(any(y == floor - 1 and x < 350 for tick in drawn for x, y in drawn[tick]))
            for tick, pixels in drawn.items():
                for x, y in pixels:
                    self.assertLess(y, floor if x <= corner else edge.get(x, HEIGHT))
            # Nothing is left lying (each bit lands for a tick: the falling glass test), and
            # all is gone within a second and a half.
            self.assertLessEqual(max(drawn), 20)
            self.assertTrue({colour for pixels in drawn.values() for colour in pixels.values()}
                            <= {roof.SHARD_SPARK, roof.FALL_CREAM, roof.FALL_BLUE, roof.GLASS_SHADES['e']}
                            | set(frames[4].values()))

    def test_the_guard_stays_inside_the_window(self):
        scene = WindowScene(random.Random(1), self.air[3].window)
        frame = self.renderer.room(3).flattened().convert('RGBA')
        left, top, right, bottom = WINDOW_BOX
        inside = numpy.zeros((frame.height, frame.width), dtype=bool)
        inside[top:bottom, left:right] = self.air[3].window.inside
        for name in roof.GUARD_PICTURES:
            self.assertIsNotNone(roof.guard_picture(name, 1))
        for state, pose, facing in (('come', 'stand', 1), ('sweep', 'draw', 1), ('watch', 'stand', 1),
                                    ('watch', 'stand', 0)):
            with self.subTest(pose=pose, facing=facing):
                scene.guard, scene.guard_pose, scene.guard_facing = state, pose, facing
                drawn = numpy.asarray(scene.draw_guard(frame))
                changed = (drawn != numpy.asarray(frame)).any(axis=2)
                self.assertGreater(changed.sum(), 300)
                self.assertFalse((changed & ~inside).any())
        # The sill should reach the guard's belt.
        window = self.air[3].window
        image, _anchor, bottom_offset = roof.guard_picture('stand', 1)
        head = window.sill + roof.GUARD_SINK + bottom_offset - image.height
        self.assertGreaterEqual(head - top, numpy.flatnonzero(window.inside.any(axis=1))[0] + 30)
        rgba = numpy.asarray(image)
        below = round(roof.GUARD_HEAD * roof.GUARD_SIZE)
        belt = head + below + numpy.flatnonzero(((rgba[below:, :, :3] == (223, 25, 22)).all(axis=2)
                                                 & (rgba[below:, :, 3] > 0)).any(axis=1))
        wide = top + numpy.flatnonzero(window.inside.sum(axis=1) >= 12)[-1]
        self.assertTrue(len(belt))
        self.assertLessEqual(abs(int(belt.mean()) - wide), 3)
        # Only part of the guard shows between the left jamb and the cloth.
        scene.guard, scene.guard_pose, scene.guard_facing = 'watch', 'stand', 1
        row = scene.face_row()
        self.assertLessEqual(window.drawn_edge(row) - window.jamb(row), 10)
        # Coming in, he starts behind the window's left side and is at its edge on his
        # first tick, seen on each tick of his run.
        scene.guard = 'come'
        self.assertLess(scene.face_x() - roof.GUARD_COME[1], window.jamb(row))
        first = -round(roof.GUARD_COME[1] * (1 - 1 / roof.GUARD_COME[0]) ** roof.GUARD_RUN)
        self.assertTrue(window.jamb(row) - 2 <= scene.face_x() + first <= window.jamb(row) + 1)
        self.assertEqual(scene.face_x(), window.drawn_edge(row) - roof.GUARD_FACE[1])

    def test_lowering_his_head_keeps_his_clasp_colours_and_standing_body(self):
        def view(facing, dip):
            return numpy.asarray(roof.guard_shade('stand', facing, roof.GUARD_SHADE, dip)[0])

        standing = view(1, 0).copy()
        colours = set(map(tuple, standing[standing[..., 3] > 0]))
        clasp = (165, 41, 33, 255)
        # The belt uses the same red as the two pixels on the turban.
        y, x = numpy.nonzero((standing[:10] == clasp).all(axis=2))
        self.assertEqual(len(y), 2)
        for dip in (1, 2):
            right = view(1, dip)
            numpy.testing.assert_array_equal(view(0, dip), right[:, ::-1])
            numpy.testing.assert_array_equal(right[16:], standing[16:])
            numpy.testing.assert_array_equal(right[y + dip, x], standing[y, x])
            self.assertEqual(set(map(tuple, right[right[..., 3] > 0])), colours)
        numpy.testing.assert_array_equal(view(1, 0), standing)

    def test_turning_he_steps_over_to_the_other_side_of_the_window(self):
        # Check the intermediate head positions as the guard turns.
        scene = WindowScene(random.Random(1), self.air[3].window)
        frame = self.renderer.room(3).flattened().convert('RGBA')
        scene.guard, scene.guard_pose, scene.guard_facing = 'watch', 'stand', 1
        middle = scene.window.middle
        tick = 0
        for prince_x, facing in ((middle - roof.GUARD_TURN - 30, 0), (middle + roof.GUARD_TURN + 30, 1)):
            heads, shown = [scene.head_x()], []
            for tick in range(tick + 1, tick + 1 + roof.GUARD_REACT + len(roof.GUARD_TURNING) + 1):
                scene.advance_turn(tick, prince_x)
                heads.append(scene.head_x())
                drawn = numpy.asarray(scene.draw_guard(frame))
                shift, scene.guard_shift = scene.guard_shift, -200
                without = numpy.asarray(scene.draw_guard(frame))
                scene.guard_shift = shift
                shown.append(int((drawn != without).any(axis=2).sum()))
            moves = [move for move in numpy.diff(heads) if move]
            self.assertGreaterEqual(abs(heads[-1] - heads[0]), 6)
            self.assertEqual(len(moves), len(roof.GUARD_TURNING))
            self.assertLessEqual(max(abs(move) for move in moves), 4)
            self.assertEqual(scene.guard_facing, facing)
            # Some of him shows all the way, the back of his head by the wall or the curtain.
            self.assertGreater(min(shown), 150)

    def test_standing_he_keeps_the_head_of_drawing_the_curtain_on_an_upright_body(self):
        # Keep the face from the pulling pose and lower the shoulder with the arm.
        from pop2.animation_data import parse_frame_records, shape_id_for_action
        from pop2.render_opening import decode_ctbl, decode_shap, load_resource_file

        resource = load_resource_file('Guard.rsrc')
        frames = parse_frame_records(resource['FRAM'][750]['data'])
        base = int.from_bytes(resource['SHPL'][750]['data'][:2], 'big')
        palette = decode_ctbl(resource['CTBL'][749 + roof.GUARD_PALETTE]['data'])

        def own(index):
            return numpy.asarray(decode_shap(resource['SHAP'][shape_id_for_action(frames, base, index)]['data'],
                                             palette).convert('RGBA'))

        drawing, upright = own(roof.GUARD_PICTURES['draw']), own(roof.GUARD_BODY[0])
        draw = numpy.asarray(roof.guard_picture('draw', 0)[0])
        stand = numpy.asarray(roof.guard_picture('stand', 0)[0])
        # At 85% size the belt and original palette remain intact.
        self.assertEqual(draw.shape[:2], (round(drawing.shape[0] * roof.GUARD_SIZE),
                                          round(drawing.shape[1] * roof.GUARD_SIZE)))
        self.assertTrue(((draw[..., :3] == (223, 25, 22)).all(axis=2) & (draw[..., 3] > 0)).any())
        self.assertTrue(set(map(tuple, draw[draw[..., 3] > 0][:, :3].tolist()))
                        <= set(map(tuple, drawing[drawing[..., 3] > 0][:, :3].tolist())))
        # The same head and face, drawn the same, so nothing jumps as he lets go.
        self.assertEqual(stand.shape, draw.shape)
        self.assertEqual(roof.guard_picture('stand', 0)[1:], roof.guard_picture('draw', 0)[1:])
        head = round(roof.GUARD_HEAD * roof.GUARD_SIZE)
        self.assertTrue((stand[:head] == draw[:head]).all())
        # Under it, as drawn, the upright body of the game's standing picture.
        made = roof.under_head(drawing, upright)
        first, (down, along) = roof.GUARD_BODY[1:]
        self.assertTrue((made[:first] == drawing[:first]).all())
        part = made[first + down:, along:along + upright.shape[1]]
        self.assertTrue((part == upright[first:first + len(part), :part.shape[1]]).all())
        # Its shoulder down: nothing of him out in front (facing left, as drawn) under his
        # face, where the arm reached up.
        face = int(numpy.flatnonzero(drawing[:first, :, 3].any(axis=0))[0])
        self.assertTrue(drawing[first:first + 20, :face, 3].any())
        self.assertFalse(made[first:first + 20, :face, 3].any())

    def test_the_escapes_doves_sit_down_the_balconys_sloping_edge(self):
        edge = self.air[3].edge
        self.assertEqual([perch.x0 for perch in edge], list(roof.EDGE_SPOTS))
        self.assertTrue(all(perch.tip for perch in edge))
        # Its top runs down two rows for every three columns.
        rows = [perch.y for perch in edge]
        self.assertEqual(rows, sorted(rows))
        self.assertAlmostEqual((rows[-1] - rows[0]) / (roof.EDGE_SPOTS[-1] - roof.EDGE_SPOTS[0]), 2 / 3, delta=0.1)

    def test_the_guard_draws_the_curtain_part_of_the_way_against_its_right_edge(self):
        window = self.air[3].window
        rest = numpy.asarray(roof.resting_curtain_picture().convert('RGBA'))
        self.assertEqual(sorted(window.asides), list(range(roof.CURTAIN_STEPS)))
        swung = False
        for step in sorted(window.asides):
            pushed = numpy.asarray(window.asides[step])
            self.assertEqual(pushed.shape, rest.shape)
            for y in range(rest.shape[0]):
                opaque = numpy.flatnonzero(rest[y, :, 3])
                if not len(opaque):
                    self.assertFalse(pushed[y, :, 3].any())
                    continue
                moved = numpy.flatnonzero(pushed[y, :, 3])
                # Its right edge where it hung, its left gathered towards it.
                self.assertEqual(int(moved[-1]), int(opaque[-1]))
                self.assertGreaterEqual(int(moved[0]), int(opaque[0]))
                width = int(opaque[-1] - opaque[0] + 1)
                swung |= int(moved[-1] - moved[0] + 1) < min(width, max(roof.CURTAIN_BUNCH_LEAST,
                                                                        round(width * roof.CURTAIN_BUNCH)))
                # Only its own colours.
                colours = {tuple(colour) for colour in rest[y][rest[y, :, 3] > 0].tolist()}
                self.assertTrue({tuple(colour) for colour in pushed[y][pushed[y, :, 3] > 0].tolist()} <= colours)
        # Its hem swings past where it comes to hang on the way.
        self.assertTrue(swung)
        # No gap in the cloth drawn aside (it would show the room's dark).
        for step in sorted(window.asides):
            drawn = numpy.asarray(window.asides[step])
            for y in range(drawn.shape[0]):
                opaque = numpy.flatnonzero(drawn[y, :, 3])
                if len(opaque):
                    self.assertTrue(drawn[y, opaque[0]:opaque[-1] + 1, 3].all())
        # The narrowest row still needs four pixels.
        self.assertGreaterEqual(roof.CURTAIN_BUNCH, 0.5)
        whole = numpy.asarray(window.asides[roof.CURTAIN_STEPS - 1])
        for y in range(rest.shape[0]):
            span = numpy.flatnonzero(rest[y, :, 3])
            if len(span):
                width = int(span[-1] - span[0] + 1)
                kept = numpy.flatnonzero(whole[y, :, 3])
                self.assertEqual(int(kept[-1] - kept[0] + 1),
                                 min(width, max(roof.CURTAIN_BUNCH_LEAST, round(width * roof.CURTAIN_BUNCH))))

    def test_the_curtain_stirs_only_below_its_top_and_keeps_to_the_room_behind(self):
        # The hem gathers towards the fixed right edge without breaking apart.
        window = self.air[3].window
        rest = numpy.asarray(roof.resting_curtain_picture().convert('RGBA'))
        height, width = rest.shape[:2]
        margin = roof.CURTAIN_MARGIN
        still = int(height * roof.CURTAIN_STILL)
        self.assertEqual(sorted(window.stirs), sorted((pixels, step) for pixels in roof.CURTAIN_STIRS
                                                      for step in range(roof.CURTAIN_STIR_STEPS)))
        first_row = roof.CURTAIN_AT[1] - height - roof.WINDOW_BOX[1]
        spread = 0
        for (pixels, step), picture in window.stirs.items():
            shifts = roof.stir_shifts(height, pixels, step)
            stirred = numpy.asarray(picture)
            self.assertEqual(stirred.shape, (height, width + margin, 4))
            self.assertTrue((stirred[:still, margin:] == rest[:still]).all())
            self.assertFalse(stirred[:still, :margin, 3].any())
            for y in range(height):
                x0, x1 = roof.cloth_span(rest[y, :, 3])
                if x0 is None:
                    continue
                row, dark = stirred[y, margin:], window.dark_rows[first_row + y]
                # What lies beyond its right end as it was, and the quarter of its cloth by
                # the window's side (a pixel's gap in it may be filled).
                self.assertTrue((row[x1 + 1:] == rest[y, x1 + 1:]).all())
                if x1 - x0 + 1 >= 12:
                    quarter = x1 - (x1 - x0 + 1) // 4
                    cloth = rest[y, quarter:x1 + 1, 3] > 0
                    self.assertTrue((row[quarter:x1 + 1][cloth] == rest[y, quarter:x1 + 1][cloth]).all())
                shift = int(shifts[y])
                if not shift:
                    self.assertTrue((row == rest[y]).all())
                if not shift or (shift < 0 and (row == rest[y]).all()):
                    # (Not let out where the opening leaves it no room.)
                    continue
                # Never a hole onto the painted curtain behind: where it was, the cloth or
                # the room's dark.
                self.assertTrue((row[x0:x1 + 1, 3] == 255).all())
                if shift > 0:
                    left = min(shift, x1 - x0)
                    self.assertTrue((row[x0:x0 + left, :3] == dark).all())
                    self.assertFalse((row[x0 + left:x1 + 1, :3] == dark).all(axis=1).all())
                else:
                    # Out into the opening, no further than its side.
                    reach = int(numpy.flatnonzero(stirred[y, :, 3])[0]) - margin
                    self.assertGreaterEqual(reach, x0 + max(shift, -margin))
                    opening = numpy.flatnonzero(window.dark[first_row + y])
                    self.assertGreaterEqual(roof.CURTAIN_AT[0] + reach, roof.WINDOW_BOX[0] + int(opening[0]))
                    spread = max(spread, x0 - reach)
        self.assertGreaterEqual(spread, 1)

    def test_the_renderer_draws_it_and_a_restart_makes_it_again(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        renderer.rooftop_seed = 0.25
        for room in self.air:
            renderer.rooms[room] = self.renderer.rooms[room]
            renderer.ambience_air[room] = self.air[room]
        frame = self.renderer.room(3).flattened().convert('RGBA')

        def frames():
            drawn, without_doves = [], []
            for tick in range(60):
                renderer.advance_ambience(3, None, events=RooftopEvents(opening='window' if tick < 4 else 'done',
                                                                        opening_tick=tick))
                drawn.append(renderer.ambient_layer(frame, 3).tobytes())
                with patch.object(renderer.rooftop_world.flock, 'birds', []):
                    without_doves.append(renderer.ambient_layer(frame, 3).tobytes())
            return drawn, without_doves

        first, scenery = frames()
        self.assertIsInstance(renderer.ambience, RooftopAmbience)
        self.assertTrue(any(image != frame.tobytes() for image in first))
        renderer.restart_ambience()
        self.assertIsNone(renderer.rooftop_world)
        # A retry changes the escape flight only. Repeating the same
        # attempt must reproduce every pixel, including the flock.
        second, again = frames()
        self.assertTrue(first != second)
        self.assertTrue(scenery == again)
        self.assertTrue(first[24:] == second[24:])
        renderer.restart_ambience()
        renderer.dove_take = 0
        self.assertTrue(frames()[0] == first)

    def test_rooms_are_read_ahead_and_kept_as_he_left_them(self):
        from pop2.level_rendering import LevelRenderer

        renderer = LevelRenderer(self.renderer.level, preload_room=False)
        for room in self.air:
            renderer.rooms[room] = self.renderer.rooms[room]
            renderer.ambience_air[room] = self.air[room]
        renderer.advance_ambience(3, None, events=RooftopEvents())
        first = renderer.ambience
        steps = 0
        while renderer.read_rooftops_ahead(3) and steps < 200:
            steps += 1
        self.assertEqual(set(renderer.rooftop_world.rooms), set(renderer.rooftop_world.layout))
        renderer.advance_ambience(9, None, events=RooftopEvents())
        renderer.advance_ambience(3, None, events=RooftopEvents())
        self.assertIs(renderer.ambience, first)
        self.assertEqual(first.tick, 3)


if __name__ == '__main__':
    unittest.main()
