"""Practice over a paused game. No live desktop or real player files."""

from pathlib import Path
import unittest
from unittest.mock import patch

from pop2.hall_of_fame import record_finish
from pop2.level_transition import LevelExit
from pop2.paths import ASSET_DIR
from pop2.practice import PracticeLog, PracticeOptions
from pop2.save_game import SaveGameError
from tests.test_hall_integration import HallWindow
from tests.test_hall_history import finish


class PracticeWindowTests(HallWindow, unittest.TestCase):
    def setup_page(self):
        self.key('h', 0x20000)
        self.click('speedrun')
        self.click('practice')
        page = self.scene.game_menu.hall_page.speed
        self.assertEqual(page.view, 'practice')
        return page

    def finish(self):
        scene = self.scene
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.advance_animation()
        self.assertIsNone(scene.practice)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.game_menu.hall_page.speed.view, 'result')
        return scene.game_menu.hall_page.speed.result

    def test_return_preserves_the_world_mid_animation_and_cannot_touch_saves_or_unlocks(self):
        scene = self.scene
        scene.load_level(5)
        for _ in range(10):
            scene.advance_animation()
        scene.horizontal_key(None, -1, True)
        scene.advance_animation()
        scene.horizontal_key(None, -1, False)
        scene.mark_cutscene_seen('voyage')
        scene.copy_verified = True
        save = self.path.with_name('before.json')
        scene.save_game_to(save)
        original_save = save.read_bytes()
        game, renderer = scene.game, scene.level_renderer
        rng = scene.combat.rng
        original = (game.campaign.to_record(), game.story.minutes, game.story.frames_remaining, scene.room_id,
                    scene.player_x, scene.action, scene.sequence_state.cursor, scene.combat.world_frame,
                    frozenset(scene.cutscene_collection.seen), scene.screenshot_viewport.tobytes())
        self.setup_page()
        self.click(14)
        self.click('start')
        self.assertEqual((scene.game.level.number, scene.sequence_state.sequence_mode), (14, 13))
        self.assertEqual(scene.combat.player.life, 12)
        self.assertIsNot(scene.game, game)
        self.assertFalse(scene.copy_verified)
        self.assertFalse(scene.can_save_game())
        self.assertIsNone(scene.active_save_path)
        self.assertFalse(scene.level_navigation_available())
        self.assertTrue(scene.game.campaign.partial)
        scene.mark_cutscene_seen('happy')
        self.assertFalse(scene.cutscene_collection.seen)
        for key in ('s', 'o', 'l'):
            self.key(key, 0x20000)
            self.assertIsNone(scene.game_menu)
        with self.assertRaises(SaveGameError):
            scene.save_game_to(save)
        with self.assertRaises(SaveGameError):
            scene.load_game_from(save)
        for _ in range(3):
            scene.advance_animation()
        self.key('F1')
        items = scene.game_menu.menu_items
        self.assertEqual(items[1].action, 'end_practice')
        self.assertFalse(items[3].enabled or items[4].enabled)
        self.key('Down')
        self.key('Return')
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertIs(scene.game, game)
        self.assertIs(scene.level_renderer, renderer)
        self.assertIs(scene.combat.rng, rng)
        self.assertIs(scene.sequence_state, game.runtime.state)
        self.assertTrue(scene.copy_verified)
        self.assertIsNone(scene.audio_notice_text)
        self.assertEqual(scene.active_save_path, save)
        self.assertEqual(save.read_bytes(), original_save)
        self.assertEqual(original, (game.campaign.to_record(), game.story.minutes, game.story.frames_remaining,
                                    scene.room_id, scene.player_x, scene.action, scene.sequence_state.cursor,
                                    scene.combat.world_frame, frozenset(scene.cutscene_collection.seen),
                                    scene.screenshot_viewport.tobytes()))

    def test_victory_in_practice_never_replaces_a_finish_and_restores_the_intro(self):
        record_finish(finish(), self.path)
        before = self.history.read_bytes(), self.path.read_bytes()
        scene = self.scene
        scene.new_game_plus()
        intro, win = scene.intro, scene.last_victory
        position = intro.position
        self.setup_page()
        self.click(14)
        self.click('start')
        for _ in range(3):
            scene.advance_animation()
        result = self.finish()
        self.assertEqual(result.options.level, 14)
        self.assertGreater(result.stats.ticks, 0)
        self.assertIs(scene.intro, intro)
        self.assertEqual(intro.position, position)
        self.assertIs(scene.last_victory, win)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes()))
        self.click('retry')
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        self.assertEqual(scene.practice.number, 2)
        scene.advance_animation()
        again = self.finish()
        self.assertEqual(again.previous, result.stats.ticks)
        self.click('levels')
        self.click(4)
        self.key('Escape')
        self.assertEqual(scene.game_menu.hall_page.speed.view, 'result')
        self.key('Escape')
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertIs(scene.intro, intro)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes()))

    def test_starting_life_counts_only_upgrades_in_earlier_macintosh_levels(self):
        from pop2.campaign_timer import CAMPAIGN_LEVELS
        from pop2.potions import potion_kind

        page = self.setup_page()
        life = 3
        for level in CAMPAIGN_LEVELS:
            self.click(level)
            game = self.scene.prepare_practice(page.options).game
            with self.subTest(level=level):
                self.assertEqual(game.level.number, level)
                self.assertEqual(page.options.life, life)
                player = game.combat.player
                self.assertEqual((player.life, player.max_life), (life, life))
            if game.caverns:
                upgrades = sum(potion_kind(fg) == 2 for fg in game.caverns.potions.phases.values())
                life = min(12, life + upgrades)

    def test_space_keeps_the_attempt_and_restart_repeats_the_original_setup(self):
        scene = self.scene
        self.setup_page()
        self.click(7)
        self.click('entry')
        self.click('more')
        self.click('start')
        game = scene.game
        self.assertEqual((game.level.number, scene.room_id + 1, scene.combat.player.life), (7, 4, 10))
        scene.advance_animation()
        elapsed = game.campaign.total.ticks
        self.assertGreater(elapsed, 0)
        scene.death.counter = 8
        scene.death.prompt_visible = True
        scene.combat.player.life = 0
        self.key('space')
        self.assertTrue(scene.combat.player.alive)
        self.assertEqual((scene.combat.player.life, scene.combat.player.max_life), (10, 10))
        self.assertIs(scene.game, game)
        self.assertEqual((game.campaign.total.deaths, game.campaign.total.ticks), (1, elapsed))
        self.key('r', 0x20000)
        self.assertIsNot(scene.game, game)
        self.assertEqual((scene.practice.number, scene.room_id + 1, scene.combat.player.life), (2, 4, 10))
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        self.assertEqual(scene.game.campaign.total.deaths, 0)
        self.key('n', 0x20000)
        self.assertIsNone(scene.practice)
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertFalse(self.history.exists())

    def test_revisit_level_practice_with_a_target_and_both_level_six_exits(self):
        from tests.test_speedrun import LEFT, recorded

        record_finish(recorded(LEFT), self.path)
        self.key('h', 0x20000)
        self.click(0)
        self.click('race')
        self.click('practice')
        self.click(8)
        self.assertIn('Target   2:16.93', self.labels())
        self.click(6)
        self.assertFalse(any(text.startswith('Target') for text in self.labels()))
        for entry, ticks, label in ((1, 11908, 'Left best   3:18.46'), (2, 10964, 'Right best   3:02.73')):
            self.click('start')
            self.scene.advance_animation()
            self.scene.game.ruins_entry = entry
            self.scene.game.campaign.levels[6].ticks = ticks
            result = self.finish()
            self.assertIsNone(result.previous)
            self.assertIsNone(result.target)
            self.click('levels')
            self.assertIn(label, self.labels())
        self.assertIn('Left best   3:18.46', self.labels())
        self.click('paired')
        self.click(6)
        self.assertIn('Target   6:58.03', self.labels())
        self.assertFalse(any(' best ' in text for text in self.labels()))

    def test_personal_ghost_after_reopening_and_session_ghost_from_the_result(self):
        scene = self.scene
        self.setup_page()
        self.click(4)
        self.click('start')
        for _ in range(4):
            scene.advance_animation()
        first = self.finish()
        self.assertIn('New personal best!', self.labels())
        self.click('back')
        scene.practice_log = PracticeLog.local(scene.resources)
        self.key('h', 0x20000)
        self.click('speedrun')
        self.click('ghost')
        self.click('practice_mode')
        self.click('practice_mode')
        self.assertEqual(scene.ghost.practice, 'personal')
        self.click('train')
        self.click(4)
        self.assertIn('Ghost   /   Personal best', self.labels())
        self.click('start')
        self.assertEqual(scene.ghost.track_for(scene).ticks, first.stats.ticks)
        for _ in range(9):
            scene.advance_animation()
        second = self.finish()
        self.assertGreater(second.stats.ticks, first.stats.ticks)
        self.assertIsNone(second.previous)
        self.click('ghost')
        self.click('train')
        self.assertEqual(scene.ghost.track_for(scene).ticks, first.stats.ticks)
        scene.ghost.set_mode('best', practicing=True)
        self.assertEqual(scene.ghost.track_for(scene).ticks, second.stats.ticks)
        self.assertFalse(self.history.exists())

    def test_controller_only_practice_and_preexisting_pause(self):
        scene = self.scene
        scene.set_paused(True)
        self.key('h', 0x20000)
        self.pad('dpdown', 'a', 'dpdown', 'dpdown', 'dpright', 'dpdown', 'a')
        speed = scene.game_menu.hall_page.speed
        self.assertEqual(speed.view, 'practice')
        self.pad('dpdown', 'dpright', 'a', 'a')
        self.assertEqual(scene.game.level.number, 9)
        self.assertFalse(scene.paused)
        self.pad('start', 'dpdown', 'a')
        self.assertIsNone(scene.practice)
        self.assertTrue(scene.paused)
        self.assertIsNone(scene.game_menu)

    def test_time_spent_in_menus_only_counts_in_the_practice_wall_clock(self):
        scene = self.scene
        self.setup_page()
        self.click(3)
        self.click('start')
        with patch('pop2.scene_prototype.time.perf_counter', return_value=100):
            scene.advance_animation()
            scene.open_game_menu()
        before = scene.game.campaign.total.ticks
        with patch('pop2.scene_prototype.time.perf_counter', return_value=223.25):
            scene.close_game_menu()
            result = self.finish()
        self.assertEqual(result.wall_time, '2:03.25')
        self.assertEqual(result.stats.ticks, before)
        self.assertEqual(scene.game.campaign.total.ticks, 0)

    def test_level_load_failure_leaves_the_picker_and_campaign_intact(self):
        scene = self.scene
        game = scene.game
        speed = self.setup_page()
        with patch('pop2.practice_controls.LevelRenderer', side_effect=ValueError('Bad asset')):
            self.click('start')
        self.assertTrue(scene.paused)
        self.assertIsNone(scene.practice)
        self.assertIs(scene.game, game)
        self.assertIsNotNone(scene.game_menu)
        self.assertTrue(speed.error)
        self.assertEqual(scene.practice_log.attempts, {})
        self.click(5)
        self.assertFalse(speed.error)
        self.click('start')
        self.assertEqual(scene.practice.options, PracticeOptions.at_level(5))
        self.key('h', 0x20000)
        self.click('speedrun')
        self.click('practice')
        self.assertIs(scene.game, game)
        self.assertFalse(scene.paused)

    def test_return_to_death_prompt_and_do_not_admit_a_beach_trial_to_the_campaign(self):
        scene = self.scene
        scene.copy_protection_enabled = True
        scene.combat.player.life = 0
        scene.death.counter = 8
        scene.death.prompt_visible = True
        death = scene.death
        self.setup_page()
        self.click(2)
        self.click('start')
        scene.jump_to_room(0, x=440)
        scene.game.desert.gate = 20
        scene.player_x = -1
        scene.advance_level_events()
        self.assertTrue(scene.level_complete)
        self.assertIsNone(scene.copy_challenge)
        scene.advance_animation()
        self.click('back')
        self.assertFalse(scene.copy_verified)
        self.assertIs(scene.death, death)
        self.assertTrue(scene.death.prompt_visible)

    def test_the_horse_jump_ends_practice_without_starting_the_ride(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        self.setup_page()
        self.click(9)
        self.click('start')
        scene.jump_to_room(7, 0, 190, 0)
        scene.in_animation_tick = True
        scene.horizontal_key(None, -1, True)
        with patch.object(scene, 'start_temple_ride') as ride:
            for tick in range(20):
                if tick == 6:
                    scene.set_key_state('up', True)
                RooftopSceneTests.tick(self)
                if scene.practice is None:
                    break
            ride.assert_not_called()
        self.assertIsNone(scene.practice)
        self.assertEqual(scene.game_menu.hall_page.speed.result.options.level, 9)

    def test_expiry_in_practice_cannot_end_the_suspended_campaign_or_set_a_best(self):
        scene = self.scene
        game = scene.game
        self.setup_page()
        self.click(5)
        self.click('start')
        scene.game.story.minutes = 1
        scene.game.story.frames_remaining = 1
        scene.advance_animation()
        self.assertIsNotNone(scene.intro)
        scene.advance_animation()
        self.assertIs(scene.game, game)
        self.assertTrue(scene.paused)
        self.assertTrue(scene.game_menu.hall_page.speed.result.expired)
        self.assertEqual(scene.practice_log.best, {})
        self.assertFalse(self.history.exists())


@unittest.skipUnless((ASSET_DIR / 'throne.json').is_file(), 'Imported campaign required')
class PracticeRouteTests(unittest.TestCase):
    """Same scheduled inputs as the early campaign, starting in a private level."""

    def setUp(self):
        from tools.audit_temple_routes import Harness

        self.harness = Harness(4, peaceful=False, draw=False)
        self.addCleanup(self.harness.close)
        self.scene = self.harness.scene
        self.scene.advance_animation_now = lambda: None
        self.scene.present_viewport = lambda: None
        self.game = self.scene.game
        for module in ('window_controls', 'practice_controls'):
            clock = patch(f'pop2.{module}.time', self.harness.clock)
            clock.start()
            self.addCleanup(clock.stop)

    def play(self, tape_name, seed, *, skip_vision=False):
        from pop2.enemy_profiles import QuickDrawRandom
        from tools.audit_temple_routes import press
        from tools.replay_early_campaign import read_tape
        from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

        folder = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        tape = read_tape(folder / (tape_name + '.rle'), 50000)
        if skip_vision:
            # The throne scene starts at 747 and returns at 4506 in this
            # recording. The same handoff with auto-skip takes one update.
            self.assertEqual(set(tape[749:4507]), {0})
            del tape[749:4507]
        scene, harness = self.scene, self.harness
        scene.combat.rng = QuickDrawRandom(seed)
        previous, number = 0, scene.game.level.number
        scheduled = scene.current_animation_interval_ms() / 1000
        for mask in tape:
            for key in SAMPLE_EDGE_ORDER:
                if previous & ~mask & KEY_BITS[key]:
                    press(harness, key, False)
            for key in SAMPLE_EDGE_ORDER:
                if mask & ~previous & KEY_BITS[key]:
                    press(harness, key, True)
            harness.clock.now += scene.current_animation_interval_ms() / 1000 - .101
            with patch.object(scene, 'scheduled_animation_interval', scheduled, create=True):
                harness.tick()
            if scene.practice is None or scene.game.level.number != number:
                return
            scheduled = scene.current_animation_interval_ms() / 1000
            previous = 0 if scene.level_complete or scene.intro is not None else mask
        self.fail(f'Level {number} did not finish')

    def test_both_paired_routes_end_at_the_same_checkpoint_and_keep_the_actual_pair(self):
        for six, seven, room, ticks, route, previous in (
                ('level6-left-exit-windows', 'level7-windows-scheduled', 32, 25082, 'Left exit', None),
                ('level6-windows-scheduled', 'level7-alternate-windows-scheduled', 4, 27485, 'Right exit', 25082)):
            with self.subTest(route=route):
                scene = self.scene
                scene.open_hall_of_fame()
                scene.start_practice(PracticeOptions(level=6, paired=True))
                self.play(six, 1)
                self.assertEqual((scene.game.level.number, scene.room_id + 1), (7, room))
                self.play(seven, 1)
                self.assertIs(scene.game, self.game)
                result = scene.game_menu.hall_page.speed.result
                self.assertEqual((result.stats.ticks, result.route, result.previous), (ticks, route, previous))
                self.assertEqual(scene.game.campaign.total.ticks, 0)
                scene.close_game_menu()

    def test_skipping_the_throne_changes_wall_time_only(self):
        real = []
        for skip in (False, True):
            scene = self.scene
            scene.open_hall_of_fame()
            scene.start_practice(PracticeOptions(level=8, skip=skip))
            self.play('level8-windows-responsive', 1180522138, skip_vision=skip)
            self.assertIs(scene.game, self.game)
            result = scene.game_menu.hall_page.speed.result
            self.assertEqual(result.stats.ticks, 8216)
            self.assertIsNone(result.previous)
            real.append(result.real_seconds)
            scene.close_game_menu()
        self.assertAlmostEqual(real[0] - real[1], 3758 / 60, places=4)
