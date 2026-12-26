"""An unfinished playthrough and the real retry prompt in a hidden window."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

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

    def test_watch_and_leave_the_same_prompt_by_keyboard_mouse_and_controller(self):
        self.fall()
        scene = self.scene
        self.assertTrue(scene.retry_replay_visible)
        game, death = scene.game, scene.death
        snapshot = game.campaign.to_record(), scene.combat.world_frame, scene.combat.rng.seed
        self.assertIsNone(scene.game_menu)
        with patch('pop2.replay_files.imported', side_effect=AssertionError('Scanned the library')):
            self.key('r')
        speed = scene.game_menu.hall_page.speed
        viewer = speed.ghost.viewer
        self.assertTrue(scene.paused and viewer.playing)
        self.assertFalse(scene.retry_replay_visible)
        self.assertEqual(viewer.highlights.events[-1].kind, 'death')
        self.assertFalse(viewer.stories)
        viewer.advance(100)
        viewer.advance(110)
        self.assertEqual(viewer.position, viewer.total)
        self.assertFalse(viewer.playing)
        self.key('space')
        self.assertTrue(viewer.playing)
        self.assertEqual(viewer.position, 0)
        self.key('h')
        self.key('Escape')
        self.assertIsNone(viewer.panel)
        self.assertIs(scene.game_menu.hall_page.speed, speed)
        self.key('Escape')
        self.assertIsNone(viewer.pending)
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.retry_replay_visible)
        with patch.object(scene, 'dev_pointer', return_value=(365, 365)) as pointer:
            scene.dev_hover(SimpleNamespace())
            self.assertTrue(scene.retry_replay_hovered)
            pointer.return_value = (365, 364)
            scene.dev_hover(SimpleNamespace())
            self.assertFalse(scene.retry_replay_hovered)
            scene.dev_click(SimpleNamespace(num=1))
            self.assertIsNone(scene.game_menu)
            pointer.return_value = (365, 374)
            scene.dev_click(SimpleNamespace(num=1))
        self.assertEqual(scene.game_menu.hall_page.speed.view, 'watch')
        self.click('back')
        self.assertIsNone(scene.game_menu)
        self.pad('leftshoulder')
        self.assertEqual(scene.game_menu.hall_page.speed.view, 'watch')
        self.pad('b')
        self.assertIsNone(scene.game_menu)
        self.assertIs(scene.game, game)
        self.assertIs(scene.death, death)
        self.assertEqual(snapshot, (game.campaign.to_record(), scene.combat.world_frame, scene.combat.rng.seed))
        self.assertTrue(death.prompt_visible)
        self.assertFalse(scene.paused)
        self.assertFalse(scene.window_keys_down)
        self.assertFalse(self.history.exists() or self.path.exists())
        self.key('space')
        self.assertEqual(game.campaign.total.deaths, 1)
        self.assertFalse(scene.retry_replay_visible)

    def test_repeated_r_and_holding_space_in_the_viewer_cannot_trigger_retry_on_exit(self):
        self.fall()
        scene = self.scene
        event = SimpleNamespace(keysym='r', state=0, char='r')
        scene.dev_key_press(event)
        viewer = scene.game_menu.hall_page.speed.ghost.viewer
        scene.dev_key_press(event)
        self.assertIs(viewer, scene.game_menu.hall_page.speed.ghost.viewer)
        space = SimpleNamespace(keysym='space', state=0, char=' ')
        scene.dev_key_press(space)
        self.key('Escape')
        scene.dev_key_press(event)
        self.tick()
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.death.prompt_visible)
        scene.dev_key_release(event)
        scene.dev_key_release(space)
        self.key('space')
        self.assertEqual(scene.game.campaign.total.deaths, 1)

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
