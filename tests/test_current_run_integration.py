"""An unfinished playthrough and the real retry prompt in a hidden window."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2 import ghost_files, unfinished
from pop2.current_run import CurrentRun
from pop2.ghost_files import decode, encode
from pop2.ghost_viewer import RouteViewer
from pop2.hall_of_fame import ReplayRow
from pop2.paths import ASSET_DIR
from pop2.practice import PracticeOptions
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

    def open_current(self):
        self.key('h', 0x20000)
        self.key('r')
        self.key('c')
        page = self.scene.game_menu.hall_page
        self.assertEqual(page.library.view, 'current')
        return page

    def test_watch_the_whole_run_the_previous_level_and_the_fall_before_a_first_win(self):
        scene = self.scene
        scene.load_level(3)
        self.tick(32)
        self.fall()
        track, run = scene.recording, scene.game.campaign
        before = encode(track, bytes(32), scene.resources)
        original = run.to_record(), scene.combat.world_frame, scene.combat.rng.seed, scene.speedrun.choice
        page = self.open_current()
        self.assertEqual(page.library.current.completed, 3)
        self.assertTrue({'Watch current run', 'Watch last level', 'Watch last death', 'Save replay'} <= self.labels())
        self.pad('a')
        viewer = page.speed.ghost.viewer
        self.assertEqual(list(viewer.track.levels), [3, 4])
        self.assertEqual(viewer.highlights.events[-1].kind, 'death')
        self.key('End')
        self.assertFalse(viewer.error)
        self.assertEqual(viewer.meters[1], 0)
        self.pad('b', 'dpdown', 'a')
        level = page.speed.ghost.viewer
        self.assertEqual((list(level.track.levels), level.total), ([3], run.levels[3].ticks))
        self.key('End')
        self.assertFalse(level.error)
        self.click('back')
        self.assertEqual(page.focus, 'last_level')
        self.click('last_death')
        death = page.speed.ghost.viewer
        self.assertEqual(list(death.track.levels), [4])
        self.assertEqual(death.total, viewer.total - level.total)
        self.assertFalse(death.stories)
        self.key('Escape')
        self.assertEqual(page.focus, 'last_death')
        self.click('save_replay')
        self.assertIn('Saved in Unfinished.', self.labels())
        info = page.library.selected
        self.click('rename')
        self.assertIn('Local name', self.labels())
        self.key('A')
        self.key('B')
        self.key('Return')
        self.assertEqual(page.library.name(page.library.selected), 'AB')
        self.click('favorite')
        self.click('back')
        self.click('favorites')
        self.click(ReplayRow(0))
        replay = page.speed.ghost.viewer
        self.assertEqual(replay.total, viewer.total)
        self.assertIsNone(replay.track.first_difference(viewer.track))
        self.key('End')
        self.assertFalse(replay.error)
        self.key('b')
        self.key('Escape')
        self.assertEqual(page.focus, 0)
        self.key('h', 0x20000)
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.death.prompt_visible)
        self.assertFalse(scene.paused)
        self.assertIs(scene.recording, track)
        self.assertEqual(original, (run.to_record(), scene.combat.world_frame, scene.combat.rng.seed,
                                    scene.speedrun.choice))
        self.assertEqual(encode(track, bytes(32), scene.resources), before)
        self.assertFalse(self.history.exists() or self.path.exists())
        self.assertEqual(unfinished.saved(self.path), [info])
        self.key('space')
        scene.finish_intro()
        self.tick(2)
        self.assertEqual(run.total.deaths, 1)
        page = self.open_current()
        self.click('last_death')
        self.assertIsNone(page.speed.ghost.viewer.track.first_difference(death.track))
        self.key('h', 0x20000)
        scene.new_game()
        scene.open_hall_of_fame()
        for _ in range(3):
            self.pad('dpdown')
        self.assertIn('Watch your saved runs in Unfinished.', self.labels())
        self.key('r')
        page = scene.game_menu.hall_page
        self.assertNotIn('current', page.controls)
        self.assertEqual(page.library.tab, 'unfinished')
        self.click(0)
        self.assertIn('AB', self.labels())
        self.assertTrue(page.library.selected.note.favorite)
        self.click('replay')
        self.assertEqual(page.speed.ghost.viewer.highlights.bookmarks.points, (viewer.total - 1,))
        self.key('Escape')
        self.click('remove')
        self.assertIn('Delete unfinished replay?', self.labels())
        self.click('confirm')
        self.assertFalse(unfinished.saved(self.path))
        self.assertFalse(self.history.exists() or self.path.exists())

    def test_paused_tree_after_level_four_keeps_the_exit_available_and_resumes_the_scene(self):
        from pop2.level_transition import LevelExit

        scene = self.scene
        scene.load_level(4)
        self.tick(12)
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        self.tick()
        self.assertEqual(scene.attract_stage, 'tree')
        self.assertFalse(scene.game.complete)
        tree, elapsed = scene.intro, scene.recording.ticks
        page = self.open_current()
        self.assertEqual(page.library.current.completed, 4)
        self.click('last_level')
        self.key('End')
        self.assertEqual(page.speed.ghost.viewer.total, elapsed)
        self.assertFalse(page.speed.ghost.viewer.error)
        self.key('Escape')
        self.key('h', 0x20000)
        self.assertIs(scene.intro, tree)
        scene.finish_intro()
        self.tick(8)
        self.assertEqual(scene.game.level.number, 5)
        self.assertEqual(self.open_current().library.current.last_level().ticks, elapsed)

    def test_restore_with_or_without_the_optional_recording_never_borrows_a_later_attempt(self):
        scene = self.scene
        scene.load_level(5)
        self.tick(16)
        path = self.path.with_suffix('.pop2save')
        scene.save_game_to(path)
        recorded = ghost_files.slot_path(path)
        before = path.read_bytes(), recorded.read_bytes()
        ticks = scene.recording.ticks
        self.tick(8)
        scene.load_game_from(path)
        page = self.open_current()
        self.assertFalse(page.library.current.missing_start)
        self.click('watch_current')
        self.assertEqual(page.speed.ghost.viewer.total, ticks)
        self.key('Escape')
        self.click('save_replay')
        self.assertEqual(page.library.selected.ticks, ticks)
        self.assertEqual((path.read_bytes(), recorded.read_bytes()), before)
        self.key('h', 0x20000)
        recorded.unlink()
        scene.load_game_from(path)
        self.tick(3)
        page = self.open_current()
        self.assertTrue(page.library.current.missing_start)
        self.assertIn('Only part of this run was recorded.', self.labels())
        self.assertNotIn('last_level', page.controls)
        self.assertNotIn('last_death', page.controls)
        self.click('watch_current')
        self.assertEqual(page.speed.ghost.viewer.total, scene.game.campaign.total.ticks - ticks)
        self.key('Escape')
        self.click('save_replay')
        self.assertTrue(page.library.selected.missing_start)
        self.assertEqual(len(unfinished.saved(self.path)), 2)
        self.assertFalse(recorded.exists())
        self.assertEqual(path.read_bytes(), before[0])

    def test_paired_practice_keeps_the_chosen_entrance_and_the_paused_campaign(self):
        scene = self.scene
        scene.load_level(5)
        self.tick(9)
        original, campaign = scene.recording, scene.game
        before = encode(original, bytes(32), scene.resources)
        for entry in (1, 2):
            scene.open_hall_of_fame()
            scene.start_practice(PracticeOptions(level=6, paired=True))
            self.tick(12)
            scene.game.ruins_entry = entry
            scene.enter_next_level(7)
            self.tick(8)
            page = self.open_current()
            self.assertTrue(page.library.current.practice)
            self.assertEqual(page.library.current.completed, 6)
            self.click('save_replay')
            self.assertEqual(page.library.selected.name, 'Practice 6-7')
            self.click('replay')
            viewer = page.speed.ghost.viewer
            self.assertEqual(list(viewer.track.levels), [6, 7])
            self.assertEqual(viewer.track.levels[7].entry, entry)
            self.key('End')
            self.assertFalse(viewer.error)
            self.key('h', 0x20000)
            scene.leave_practice()
            self.assertIs(scene.game, campaign)
            self.assertIs(scene.recording, original)
            self.assertEqual(before, encode(original, bytes(32), scene.resources))
        self.assertEqual(len(unfinished.saved(self.path)), 2)
        self.assertFalse(self.history.exists() or self.path.exists())

    def test_diamond_and_click_target_follow_the_prompt_and_shoulder_label(self):
        self.fall()
        scene = self.scene
        clean = scene.screenshot_viewport.tobytes()
        gold = (255, 183, 93, 255)
        black = (0, 0, 0, 255)
        # Native pixels in the approved design, including the 14 px click
        # margin on each side of the action. The diamond is not a button.
        for style, key, left, right in ((None, 'R', 311, 437), ('xbox', 'LB', 306, 442),
                                        ('playstation', 'L1', 308, 439), ('nintendo', 'L', 312, 436)):
            with self.subTest(key=key), patch.object(scene, 'dev_pointer') as pointer:
                scene.last_input_device = 'pad' if style else 'keyboard'
                scene.pad_known = {1: SimpleNamespace(buttons={'leftshoulder'}, axes={}, style=style)} if style else {}
                scene.render()
                normal = scene.native_viewport
                self.assertEqual(normal.getpixel((left - 10, 373)), (175, 32, 20, 255))
                self.assertEqual(normal.getpixel((left, 374)), black)
                self.assertEqual(normal.getpixel((right - 1, 374)), black)
                for x, y, hit in ((left - 1, 374, False), (left, 365, True), (right - 1, 383, True),
                                  (right, 374, False), (left + 20, 364, False), (270, 374, False)):
                    pointer.return_value = (x, y)
                    self.assertEqual(scene.hit_retry_replay(None), hit, (x, y))
                pointer.return_value = (left + 20, 374)
                scene.dev_hover(SimpleNamespace())
                hot = scene.native_viewport
                self.assertEqual(hot.getpixel((left + 20, 383)), gold)
                prompt = (0, 365, left, 384)
                self.assertEqual(normal.crop(prompt).tobytes(), hot.crop(prompt).tobytes())
                self.assertEqual(scene.screenshot_viewport.tobytes(), clean)
                scene.dev_pointer_leave(None)
                self.assertEqual(scene.native_viewport.tobytes(), normal.tobytes())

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

    @unittest.skipUnless((ASSET_DIR / 'audio' / 'manifest.json').is_file(), 'Original audio has not been imported')
    def test_impact_sound_is_retained_without_waiting_for_the_end_of_the_death_song(self):
        from pop2.audio import AudioEngine
        from pop2.ghost_sound import MIXED, START
        from tests.test_audio import TimedPlayback
        from tests.test_rebirth import RebirthSceneTests

        scene = self.scene
        scene.audio = AudioEngine(playback=object())
        scene.audio.playback = TimedPlayback(scene.audio.cues)
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        RebirthSceneTests.tick(self)
        scene.horizontal_key(None, 1, True)
        for _ in range(250):
            if scene.death.prompt_visible:
                break
            RebirthSceneTests.tick(self)
        self.assertTrue(scene.death.prompt_visible)
        track = scene.recording
        before = track.levels[4].stage.sounds
        self.key('r')
        replay = scene.game_menu.hall_page.speed.ghost.viewer.track
        events = replay.levels[4].stage.sounds
        self.assertIn((START, 13, MIXED), events[-1][1])
        self.assertEqual(events[:-1], before)
        self.assertLess(replay.ticks - track.ticks, 60)
        self.key('Escape')
        self.assertTrue(scene.death.prompt_visible)
        self.assertTrue(track.matches(scene.game.campaign))

    def test_return_to_the_shadow_at_the_altar_and_drop_the_provisional_death_on_revival(self):
        from pop2.coordinates import scene_x

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=scene_x(600), facing=0)
        self.tick(2)
        before = scene.game.campaign.total
        scene.combat.player.life = 0
        scene.terrain_motion.dead = True
        scene.sequence_state.select(213)
        scene.death.begin(1)
        shadow = None
        for _ in range(300):
            self.tick()
            if shadow is None and scene.game.caverns.shadow is not None:
                shadow = scene.game.caverns.shadow
                self.assertTrue(scene.retry_replay_visible)
                self.key('r')
                self.key('End')
                self.assertFalse(scene.game_menu.hall_page.speed.ghost.viewer.error)
                self.key('Escape')
                self.assertIs(scene.game.caverns.shadow, shadow)
            if shadow is not None and scene.game.caverns.shadow is None:
                break
        self.assertIsNotNone(shadow)
        self.assertTrue(scene.combat.player.alive)
        self.assertFalse(scene.retry_replay_visible)
        self.assertEqual(scene.game.campaign.total, before)
        self.assertNotIn('last_death', self.open_current().controls)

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
        paused = self.current().replay
        restored = decode(encode(paused, bytes(32), scene.resources), bytes(32), scene.resources)
        self.assertIsNone(restored.first_difference(clip))
        self.assertTrue(scene.restart_after_death())
        self.assertEqual(scene.tree_variant, 1)
        scene.finish_intro()
        self.tick(3)
        self.assertEqual(run.total.deaths, 1)
        self.assertTrue(track.matches(run))
        self.assertIsNone(self.current().last_death().first_difference(clip))
