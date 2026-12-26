"""An unfinished playthrough and the real retry prompt in a hidden window."""

import unittest

from pop2.current_run import CurrentRun
from pop2.ghost_files import decode, encode
from pop2.ghost_viewer import RouteViewer
from tests.test_hall_integration import HallWindow


class CurrentWindowTests(HallWindow, unittest.TestCase):
    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def fall(self):
        scene = self.scene
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        self.tick()
        scene.horizontal_key(None, 1, True)
        self.tick(38)
        self.assertTrue(scene.death.prompt_visible)

    def current(self):
        return CurrentRun.paused(self.scene.recording, self.scene.game.campaign, 3)

    def test_record_the_landing_in_the_next_room_without_billing_or_replaying_a_retry(self):
        self.fall()
        scene = self.scene
        track, run = scene.recording, scene.game.campaign
        before = encode(track, bytes(32), scene.resources)
        clip = self.current().last_death()
        self.assertGreater(clip.count, track.count)
        self.assertEqual(list(clip.levels[4].by_room), [15, 16])
        self.assertTrue(track.matches(run))
        self.assertEqual(run.total.deaths, 0)
        death = clip.levels[4].pose_at(clip.ticks - 1)
        self.assertEqual((death.room, death.action, death.life), (16, 185, 0))
        self.assertEqual(death.target_x, scene.sequence_state.target_x)
        viewer = RouteViewer(clip, scene.resources)
        self.addCleanup(viewer.close)
        for end in reversed(clip.levels[4].ends):
            viewer.seek(end - 1)
            viewer.picture()
            self.assertIsNotNone(viewer.projection)
        self.tick(5)
        self.assertEqual(encode(track, bytes(32), scene.resources), before)
        self.assertIsNone(self.current().last_death().first_difference(clip))
        paused = self.current().current()
        restored = decode(encode(paused, bytes(32), scene.resources), bytes(32), scene.resources)
        self.assertIsNone(restored.first_difference(clip))
        self.assertTrue(scene.restart_after_death())
        self.assertEqual(scene.tree_variant, 1)
        scene.finish_intro()
        self.tick(3)
        self.assertEqual(run.total.deaths, 1)
        self.assertTrue(track.matches(run))
        self.assertIsNone(self.current().last_death().first_difference(clip))
