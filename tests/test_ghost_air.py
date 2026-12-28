"""Compare live pictures, held frames, independent previews, seeks and private movie frames."""

from unittest.mock import patch
import unittest
from zlib import crc32

from pop2.clip_video import Clip
from pop2.ghost_files import decode, encode
from pop2.ghost_pictures import ReplayPictures
from pop2.ghost_track import Track
from pop2.ghost_viewer import RouteViewer
from tests.test_hall_integration import HallWindow


class RecordedAir(HallWindow, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.scene.with_intro = False
        self.scene.peaceful = False
        self.scene.advance_animation_now = lambda: None
        self.scene.cave_ambience_enabled = True

    def begin(self, number):
        self.scene.load_level(number)
        self.scene.recording = Track()
        return self.scene.level_renderer

    def frame(self):
        from pop2.render_opening import ROOM_HEIGHT, ROOM_ORIGIN_X, ROOM_WIDTH

        field = self.scene.screenshot_viewport.crop((ROOM_ORIGIN_X, 0, ROOM_ORIGIN_X + ROOM_WIDTH, ROOM_HEIGHT))
        return crc32(field.tobytes())

    def draw(self):
        self.scene.render()
        self.scene.recording.record(self.scene, 5)
        return self.frame()

    def reopen(self):
        scene = self.scene
        track = decode(encode(scene.recording, bytes(32), scene.resources), bytes(32), scene.resources)
        self.assertIsNone(scene.recording.first_difference(track))
        return track

    def compare(self, reader, expected, order):
        part, = reader.track.levels.values()
        self.assertEqual(len(expected), len(part.ends))
        for i in order:
            reader.position = part.ends[i] - 1
            self.assertEqual(crc32(reader.picture()[0].tobytes()), expected[i], (part.number, i))
            self.assertIsNotNone(reader.projection)

    def test_window_escape_and_shore_advance_before_the_clock_and_keep_their_idle_load_order(self):
        from pop2.clip_passages import expand
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        for number, opening in ((1, 20), (2, 8)):
            renderer = self.begin(number)
            expected = []
            for _ in range(40):
                expected.append(self.frame())
                RooftopSceneTests.tick(self)
                if number == 1:
                    renderer.read_rooftops_ahead(scene.room_id)
                else:
                    renderer.read_beach_ahead(scene.room_id)
            track = self.reopen()
            part = track.levels[number]
            original = part.stage.at(0)
            self.assertEqual(original['air'], [(renderer.effect_seed, opening)])
            self.assertGreater(len(original['joined']), 1)
            self.assertEqual(len(part.opening), opening)
            if number == 1:
                self.assertEqual(len(original['flock']), opening)
                self.assertTrue(original['strides'])
                self.assertNotIn('get_up', part.stage.at(1))
            clip = Clip(track, scene.resources, 0, track.ticks, full=True, story='run')
            movie = expand(clip, None, None).track
            self.assertEqual(len(movie.levels[number].stage.before), opening)
            self.compare(ReplayPictures(movie, scene.resources), expected, [*range(40), 1, 0, 7, 23, 39])
            # Use two short intervals to exercise repeated restoration
            # before the Prince needs to fend off the first guard.
            viewer = ReplayPictures(track, scene.resources)
            with patch('pop2.ghost_air_cache.OUTDOOR_INTERVAL', 8):
                self.compare(viewer, expected[opening:],
                             [len(part.ends) - 1, 0, 5, 1, 8, 0, 9, 17, 0, 18, 12, 17])
            self.assertIn(8, viewer.projection.air_cache.points)
            self.assertIn(16, viewer.projection.air_cache.points)

    def test_a_guard_can_push_the_prince_below_the_rooftops_without_losing_the_replay(self):
        from pop2.enemy_profiles import QuickDrawRandom
        from tests.test_terrain import RooftopSceneTests
        from pop2.ghost_pose import DIED, RETRY

        # Wait after escaping the window. This first guard backs the Prince
        # off the roof. The last five timed poses are below the camera.
        scene = self.scene
        self.begin(1)
        scene.combat.rng = QuickDrawRandom(5)
        timed, tail = [], []
        record = Track.record

        def watch(track, game, duration, *, continuation=False):
            if game is scene:
                (tail if continuation else timed).append(self.frame())
            return record(track, game, duration, continuation=continuation)

        with patch.object(Track, 'record', watch):
            for _ in range(150):
                RooftopSceneTests.tick(self)
                if scene.death.prompt_visible:
                    break
            self.assertTrue(scene.death.prompt_visible)
            before = scene.recording.ticks
            self.assertTrue(tail)
            self.key('r')
            viewer = scene.game_menu.hall_page.speed.ghost.viewer
            self.compare(viewer, timed + tail, range(len(timed) + len(tail)))
            viewer.seek(before - 1)
            self.assertTrue(viewer.practice_target().before_fall)
            self.assertFalse(viewer.practice_target().level_start)
            self.key('Escape')
            self.key('space')
            if scene.intro:
                scene.finish_intro()
            RooftopSceneTests.tick(self, 30)
        track = self.reopen()
        part = track.levels[1]
        self.assertEqual(part.pose_at(before - 1).row, 6)
        self.assertEqual(part.pose_at(before).flags & (DIED | RETRY), DIED | RETRY)
        self.assertEqual(len(part.stage.samples), len(timed))
        self.compare(ReplayPictures(track, scene.resources), timed, range(len(timed)))

    def test_held_picture_torch_history_toggle_and_rewind_do_not_touch_live_particles(self):
        from random import Random
        from pop2.environments import environment_for

        scene = self.scene
        renderer = self.begin(3)
        renderer.restart_ambience()
        expected = [self.draw()]
        self.assertIsNone(renderer.ambience)
        lights = renderer.cavern_program['torches'][str(scene.room_id)]
        rng = Random(501)
        for step in range(76):
            if step == 24:
                scene.cave_ambience_enabled = False
            if step == 28:
                scene.cave_ambience_enabled = True
            if step != 12:
                scene.game.caverns.advance_torches(lights, rng=rng)
                environment_for(scene).advance_ambience()
            expected.append(self.draw())
        track = self.reopen()
        stage = track.levels[3].stage
        self.assertEqual(stage.at(0)['air'][0][1], 0)
        self.assertEqual(stage.at(12)['air'], stage.at(13)['air'])
        self.assertTrue(stage.at(6)['firelight'])
        self.assertNotIn('air', stage.at(27))
        self.assertEqual(stage.at(29)['air'][0][1], stage.at(24)['air'][0][1] + 1)
        self.assertEqual(expected[12], expected[13])
        viewer = RouteViewer(track, scene.resources)
        self.addCleanup(viewer.close)
        saved = renderer.effect_tick, renderer.ambience.rng.getstate(), self.frame()
        self.compare(viewer, expected, [0, 1, 4, 12, 13, 51, 34, 73])
        cache = viewer.projection.air_cache
        self.assertIn(48, cache.points)
        with patch.object(cache, 'restore', wraps=cache.restore) as restore:
            self.compare(viewer, expected, [50, 55, 74, 54])
            self.assertTrue(restore.called)
        self.compare(viewer, expected, [26])
        viewer.cycle_ambience()
        viewer.picture()
        self.assertTrue(viewer.projection.cave_ambience_enabled)
        viewer.cycle_ambience()
        viewer.picture()
        self.assertFalse(viewer.projection.cave_ambience_enabled)
        viewer.cycle_ambience()
        self.compare(viewer, expected, [26, 30, 42, 48, 65, 75])
        self.assertEqual(saved, (renderer.effect_tick, renderer.ambience.rng.getstate(), self.frame()))

    def test_wind_grit_and_roosts_survive_room_changes_and_a_fresh_attempt(self):
        from pop2.environments import environment_for

        scene = self.scene
        renderer = self.begin(7)
        expected = []
        seeds = []
        for room in (3, 5, 9, 3):
            scene.jump_to_room(room, row=2, x=211, facing=0)
            if expected and room == 3:
                renderer.restart_ambience()
            seeds.append(renderer.effect_seed)
            for _ in range(12):
                environment_for(scene).advance_ambience()
                expected.append(self.draw())
        track = self.reopen()
        part = track.levels[7]
        self.assertEqual(list(part.stage.air_starts), [0, 36])
        self.assertNotEqual(seeds[0], seeds[-1])
        self.assertEqual(len(part.stage.wind.starts), 4)
        self.assertTrue(any(part.stage.at(i).get('wings') for i in range(len(expected))))
        self.compare(ReplayPictures(track, scene.resources), expected, [46, 26, 24, 21, 33, 2, 39, 38, 42, 30])
