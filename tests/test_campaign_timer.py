"""The port's campaign time and the independent Macintosh story clock."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from pop2.campaign_timer import CampaignTimer, LevelStats, format_time
from pop2.paths import ASSET_DIR
from pop2.save_game import SaveGameError, capture, capture_snapshot, read_save, write_save


# The model can also run in CI, where the original actor files are absent.
ANIMATION_INTERVAL_MS = 1000 / 12
COMBAT_ANIMATION_INTERVAL_MS = 1000 / 10


class CampaignTimerTests(unittest.TestCase):
    def test_rates_accumulate_without_per_frame_rounding_loss(self):
        run = CampaignTimer()
        for _ in range(60):
            for _ in range(12):
                run.advance(1, ANIMATION_INTERVAL_MS)
            for _ in range(10):
                run.advance(2, COMBAT_ANIMATION_INTERVAL_MS)
        self.assertEqual(run.levels, {1: LevelStats(3600), 2: LevelStats(3600)})
        self.assertEqual(format_time(run.total.ticks), '2:00.00')
        self.assertEqual(format_time(3599), '0:59.98')
        self.assertEqual(format_time(360005), '100:00.08')

    def test_retries_keep_time_and_each_attempt_has_one_outcome(self):
        run = CampaignTimer()
        run.advance(1, ANIMATION_INTERVAL_MS)
        run.restart(1, died=True)
        run.advance(1, COMBAT_ANIMATION_INTERVAL_MS)
        run.restart(2, died=False)
        self.assertEqual(run.levels, {1: LevelStats(11, 1, 0), 2: LevelStats(0, 0, 1)})
        self.assertEqual(run.total, LevelStats(11, 1, 1))
        self.assertEqual(CampaignTimer().total, LevelStats())

    def test_f3_shows_the_played_level_even_after_browsing_another(self):
        from pop2.game_ui import DevelopmentMenu

        run = CampaignTimer({1: LevelStats(3600, 1), 2: LevelStats(15, 0, 2)}, assisted=True, partial=True)
        options = ((1, 'Level 1', ('Room 1',)), (2, 'Level 2', ('Room 1',)))
        menu = DevelopmentMenu(('Room 1',), 0, False, level_options=options, current_level=2,
                               map_provider=lambda level: None, campaign=run)
        text = Mock()
        menu.draw_game_tools(Mock(), text)
        labels = [call.args[0] for call in text.call_args_list]
        self.assertIn('Partial 1:00.25    L2 0:00.25', labels)
        self.assertIn('Deaths 1   Restarts 2   Assisted', labels)
        menu.level_available = False
        text.reset_mock()
        menu.draw_game_tools(Mock(), text)
        self.assertIn('Last finish (partial)   1:00.25', [call.args[0] for call in text.call_args_list])


@unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'Imported game resources required')
class CampaignSaveTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pop2.game_session import GameResources

        cls.resources = GameResources.load()

    def setUp(self):
        from pop2.game_session import GameSession

        self.game = GameSession.load(self.resources, 1)

    def test_json_roundtrip_keeps_ticks_per_level_and_both_flags(self):
        from pop2.game_session import GameSession

        game = GameSession.load(self.resources, 5)
        run = game.campaign
        self.assertTrue(run.partial)
        run.levels = {4: LevelStats(315, 1), 5: LevelStats(1299, 0, 2)}
        run.assisted = True
        run.loads = 3
        game.story.select_scene(4, 5)
        game.story.advance_frame()
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'campaign.pop2save'
            write_save(path, capture(game))
            restored, _ = read_save(path, self.resources)
        self.assertEqual(restored.story, game.story)
        self.assertEqual(restored.campaign, run)
        restored.campaign.advance(5, ANIMATION_INTERVAL_MS)
        self.assertEqual(run.total, LevelStats(1614, 1, 2))

    def test_older_saves_never_appear_to_have_timed_the_whole_game(self):
        progress = capture(self.game)
        del progress['campaign']
        for old in (progress, capture_snapshot(self.game)):
            with self.subTest(version=old['version']), TemporaryDirectory() as directory:
                path = Path(directory) / 'old.pop2save'
                write_save(path, old)
                restored, _ = read_save(path, self.resources)
                self.assertEqual(restored.campaign, CampaignTimer(partial=True))
                restored.campaign.advance(1, ANIMATION_INTERVAL_MS)
                self.assertTrue(capture(restored)['campaign']['partial'])


@unittest.skipUnless((ASSET_DIR / 'tree-1.json').is_file(), 'Imported game scenes required')
class CampaignSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        self.run_timer = self.scene.game.campaign

    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def test_window_escape_then_first_playable_update_and_menu_pauses(self):
        scene, run = self.scene, self.run_timer
        for _ in range(60):
            if not scene.opening.active:
                break
            self.tick()
        self.assertFalse(scene.opening.active)
        self.assertEqual(run.levels, {})
        self.tick()
        self.assertEqual(run.total.ticks, 5)
        self.assertFalse(scene.game.story.clock_started)
        scene.set_paused(True)
        self.tick(3)
        scene.set_paused(False)
        scene.open_game_menu()
        self.tick(3)
        scene.close_game_menu()
        scene.open_game_menu('screenshots')
        self.tick(3)
        scene.close_game_menu()
        scene.open_dev_mode()
        self.assertIs(scene.dev_menu.campaign, run)
        self.tick(3)
        scene.close_dev_mode()
        self.assertEqual(run.total.ticks, 5)
        self.assertFalse(run.assisted)
        self.now += 400
        self.tick()
        self.assertEqual(run.total.ticks, 10)

    def test_draw_sword_switches_rates_on_the_displayed_pose(self):
        from pop2.control_mapping import SWORD_DRAW_SEQUENCE

        scene = self.scene
        scene.jump_to_screen('Room 1')
        scene.start_sequence(SWORD_DRAW_SEQUENCE)
        self.tick()
        start = self.run_timer.total.ticks
        self.assertEqual(scene.action, 207)
        self.tick()
        self.assertEqual((scene.action, self.run_timer.total.ticks - start), (208, 5))
        self.tick()
        self.assertEqual(self.run_timer.total.ticks - start, 11)

    def test_beach_entry_and_immediate_level_change(self):
        scene, run = self.scene, self.run_timer
        scene.load_level(2)
        self.assertTrue(scene.game.entry_active)
        for _ in range(100):
            if not scene.game.entry_active:
                break
            self.tick()
        self.assertFalse(scene.game.entry_active)
        self.assertEqual(run.levels, {})
        scene.copy_protection_enabled = False
        scene.jump_to_room(0, x=90)
        scene.game.desert.gate = 20
        scene.sequence_state.current_x = scene.sequence_state.target_x = scene.player_x = -1
        self.tick()
        self.assertEqual(scene.game.level.number, 3)
        self.assertIs(scene.game.campaign, run)
        self.assertEqual(run.levels, {2: LevelStats(5)})

    def test_death_retry_and_manual_restart_never_rewind_time(self):
        scene, run = self.scene, self.run_timer
        scene.jump_to_room(14, row=0, x=277, facing=0)
        self.tick()
        self.assertIsNotNone(scene.checkpoint)
        scene.combat.player.life = 0
        scene.death.counter = 8
        scene.death.prompt_visible = True
        self.tick(6)
        self.assertTrue(scene.restart_after_death())
        self.assertEqual(run.total, LevelStats(5, 1, 0))
        self.assertFalse(run.assisted)
        self.tick()
        scene.restart_level()
        self.assertEqual(run.total, LevelStats(10, 1, 1))
        self.assertIs(scene.game.campaign, run)
        scene.new_game()
        self.assertEqual(scene.game.campaign, CampaignTimer())

    def test_transition_tree_and_delayed_countdown(self):
        scene, run = self.scene, self.run_timer
        scene.load_level(4)
        self.tick(16)
        self.assertGreater(run.levels[4].ticks, 0)
        self.assertFalse(scene.game.story.clock_started)
        scene.game.runtime.state.sequence_events.append((-16, ()))
        self.tick()
        self.assertIsNotNone(scene.game.exit)
        level_ticks = run.total.ticks
        for _ in range(400):
            if scene.intro is not None:
                break
            self.tick()
        self.assertEqual(scene.tree_variant, 1)
        self.tick()
        scene.finish_intro()
        self.assertIs(scene.game.campaign, run)
        self.assertEqual(run.total.ticks, level_ticks)
        self.assertEqual(scene.game.level.number, 5)
        self.assertTrue(scene.game.story.clock_started)
        self.tick()
        self.assertEqual(run.total.ticks, level_ticks + 5)
        self.assertEqual(run.levels[5], LevelStats(5))

    def test_level_four_retry_starts_countdown_and_keeps_elapsed_time(self):
        from types import SimpleNamespace
        from pop2.enemy_profiles import QuickDrawRandom

        scene, run = self.scene, self.run_timer
        scene.load_level(4)
        scene.combat.rng = QuickDrawRandom(831266149)
        # Run off the first ledge. Leave both clocks alone through the
        # fall's aftermath, the retry prompt and the first tree scene.
        with patch.object(scene, 'render', lambda: None):
            self.tick(16)
            scene.horizontal_key(None, 1, True)
            for _ in range(120):
                self.tick()
                if scene.death.prompt_visible:
                    break
            scene.horizontal_key(None, 1, False)
            self.assertTrue(scene.death.prompt_visible)
            played = run.total.ticks
            self.assertGreater(played, 0)
            self.tick(60)
            self.assertEqual(run.total, LevelStats(played))
        self.assertFalse(scene.game.story.clock_started)
        space = SimpleNamespace(keysym='space', state=0, char=' ')
        scene.dev_key_press(space)
        scene.dev_key_release(space)
        self.assertEqual(scene.tree_variant, 1)
        self.assertTrue(scene.game.story.clock_started)
        self.tick(3)
        scene.finish_intro()
        self.assertEqual(run.total, LevelStats(played, 1))
        scene.set_god_mode(True)
        self.assertTrue(scene.god_mode_adjust_minutes(-1))
        self.assertEqual(scene.game.story.minutes, 74)
        self.assertEqual(run.total, LevelStats(played, 1))
        self.tick()
        self.assertEqual(run.total.ticks, played + 5)

    def test_saves_and_previews_leave_live_time_and_load_count_alone(self):
        scene, run = self.scene, self.run_timer
        scene.jump_to_room(14, row=0, x=277, facing=0)
        self.tick(3)
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'test.pop2save'
            scene.save_game_to(path)
            self.assertEqual((run.total.ticks, run.loads), (15, 0))
            self.tick(2)
            scene.load_game_from(path)
            self.assertEqual((scene.game.campaign.total.ticks, scene.game.campaign.loads), (15, 1))
            self.assertIsNotNone(scene.checkpoint)
            self.tick()
            self.assertEqual(scene.game.campaign.total.ticks, 20)
            scene.set_god_mode(True)
            scene.load_game_from(path)
            self.assertTrue(scene.game.campaign.assisted)

    def test_invalid_load_cannot_replace_the_active_run(self):
        scene, run = self.scene, self.run_timer
        scene.jump_to_screen('Room 1')
        self.tick(3)
        invalid = capture(scene.game)
        invalid['campaign']['levels']['1']['ticks'] = -1
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'invalid.pop2save'
            write_save(path, invalid)
            with self.assertRaises(SaveGameError):
                scene.load_game_from(path)
        self.assertIs(scene.game.campaign, run)
        self.assertEqual((run.total.ticks, run.loads), (15, 0))

    def test_map_browsing_is_neutral_but_teleport_and_cheats_stick(self):
        scene = self.scene
        scene.open_dev_mode()
        scene.dev_menu.open_map()
        scene.dev_menu.cycle_level(1)
        self.assertFalse(self.run_timer.assisted)
        scene.apply_dev_action('go')
        self.assertEqual(scene.game.level.number, 2)
        self.assertTrue(self.run_timer.assisted)
        scene.new_game()
        scene.open_dev_mode()
        scene.dev_menu.open_map()
        with patch.object(scene, 'jump_to_screen', side_effect=ValueError('No entry')):
            scene.apply_dev_action('go')
        self.assertFalse(scene.game.campaign.assisted)
        scene.apply_dev_action('go')
        self.assertTrue(scene.game.campaign.assisted)
        for enable in (scene.set_peaceful, scene.set_god_mode):
            scene.new_game()
            self.assertFalse(scene.game.campaign.assisted)
            enable(True)
            self.assertTrue(scene.game.campaign.assisted)
            scene.new_game()
            enable(False)
            self.assertTrue(scene.game.campaign.assisted)
            self.assertTrue(capture(scene.game)['campaign']['assisted'])

    def test_intro_and_demo_stay_at_zero_after_victory(self):
        scene = self.scene
        scene.with_intro = True
        self.run_timer.advance(14, ANIMATION_INTERVAL_MS)
        scene.new_game_plus()
        self.tick()
        scene.start_demo()
        self.tick()
        self.assertEqual(scene.game.campaign, CampaignTimer())
        scene.open_dev_mode()
        self.assertIs(scene.dev_menu.campaign, self.run_timer)
        self.assertEqual(scene.last_victory.campaign.total.ticks, 5)
        scene.close_dev_mode()
        scene.finish_intro()
        self.assertEqual(scene.game.campaign, CampaignTimer())

    def test_copy_protection_has_no_effect_on_the_campaign(self):
        from pop2.copy_protection import CopyProtection

        scene = self.scene
        scene.jump_to_screen('Room 1')
        scene.copy_challenge = CopyProtection(scene.resources.prince)
        with patch.object(scene, 'render'):
            self.tick(5)
        self.assertEqual(self.run_timer.total.ticks, 0)
