"""Play in hidden windows. Each test has its own Hall and career file."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.career import Career, profile_path
from pop2.paths import ASSET_DIR
from pop2.practice import PracticeOptions
from tests.test_career import sites, totals
from tests.test_hall_integration import HallWindow


class CareerWindowTests(HallWindow, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.db = profile_path()
        self.scene.career = Career()
        self.addCleanup(self.scene.career.close)

    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def test_idle_title_loop_demo_and_credits_never_create_a_profile(self):
        scene = self.scene
        with patch.object(scene, 'render'):
            scene.start_intro()
            self.tick(3)
            scene.intro = None
            scene.start_demo()
            self.tick(24)
            scene.start_credits()
            self.tick(3)
        scene.career.close()
        self.assertFalse(self.db.exists())

    def test_idle_opening_guard_kill_and_quit_at_prompt_use_real_run_lifetime(self):
        scene = self.scene
        scene.career = None

        def play():
            while scene.opening.active:
                self.tick()
            self.assertFalse(self.db.exists())
            for _ in range(300):
                self.tick()
                if scene.death.prompt_visible:
                    break
            self.assertTrue(scene.death.prompt_visible)
            self.tick(10)

        with patch.object(scene.presence, 'configure'), patch.object(scene.root, 'mainloop', play):
            scene.run()
        self.assertIsNone(scene.career)
        t = totals(self.db)
        self.assertEqual(t['campaign', 1, 'ticks'], scene.game.campaign.total.ticks)
        self.assertEqual(t['campaign', 1, 'deaths'], 1)
        self.assertEqual(scene.game.campaign.total.deaths, 0)
        self.assertEqual([row[:4] for row in sites(self.db)], [('campaign', 1, 'guard', 14)])

    def test_two_reloads_and_assists_keep_the_live_ticks_but_do_not_repeat_the_opening(self):
        scene = self.scene
        scene.jump_to_room(14, row=0, x=277, facing=0)
        self.tick(3)
        path = self.path.with_name('test.pop2save')
        scene.save_game_to(path)
        self.tick(2)
        scene.load_game_from(path)
        self.tick()
        scene.set_god_mode(True)
        scene.load_game_from(path)
        scene.set_god_mode(False)
        self.tick(2)
        scene.career.close()
        t = totals(self.db)
        self.assertEqual(t['campaign', 1, 'ticks'], 30)
        self.assertEqual(t['assisted', 1, 'ticks'], 10)
        self.assertEqual(t['campaign', 1, 'starts'], 1)
        self.assertEqual(t['campaign', 1, 'loads'], 1)
        self.assertEqual(t['assisted', 1, 'loads'], 1)
        self.assertEqual(scene.game.campaign.total.ticks, 25)
        self.assertNotIn(b'career', path.read_bytes())

    def test_death_retry_and_manual_restart_never_replay_the_potion(self):
        scene = self.scene
        scene.load_level(4)
        scene.jump_to_room(13, row=1, x=290, facing=1)
        scene.combat.player.life = 1
        scene.shift_held = True
        self.tick(45)
        self.assertTrue(scene.death.can_restart)
        self.assertTrue(scene.restart_after_death())
        self.assertEqual(scene.tree_variant, 1)
        scene.finish_intro()
        self.tick(2)
        scene.restart_level()
        self.tick(2)
        scene.career.close()
        t = totals(self.db)
        for stat in ('potion_5', 'deaths', 'retries', 'restarts'):
            self.assertEqual(t['campaign', 4, stat], 1)
        self.assertEqual(t['campaign', 4, 'attempts'], 3)
        self.assertEqual([row[2:5] for row in sites(self.db)], [('poison', 3, 13)])

    def test_upgrade_flasks_track_consumption_even_at_the_capacity_limit(self):
        from pop2.potions import potion_kind

        scene = self.scene
        for life in (3, 12):
            scene.load_level(3)
            room, cell = next((r, c) for r, c in scene.game.caverns.potions.phases
                              if potion_kind(scene.level_map.tile(r, c % 10, c // 10).foreground) == 2)
            scene.jump_to_room(room, row=cell // 10, x=cell % 10 * 51 + 35, facing=0)
            scene.combat.player.max_life = life
            scene.shift_held = True
            self.tick(28)
        scene.career.close()
        t = totals(self.db)
        self.assertEqual(t['campaign', 3, 'potion_2'], 2)
        self.assertEqual(t['campaign', 3, 'life_upgrades'], 1)

    def test_running_off_a_ledge_keeps_both_rooms_even_after_the_corpse_moves(self):
        scene = self.scene
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        with patch.object(scene, 'render'):
            self.tick()
            scene.horizontal_key(None, 1, True)
            self.tick(25)
        self.assertEqual(scene.room_id, 16)
        self.assertEqual(scene.sequence_state.target_x, 187)
        scene.career.close()
        # Last grounded pose, fatal landing and prone body have different X.
        self.assertEqual(sites(self.db), [('campaign', 4, 'fall', 3, 16, 181, 226, 15, 132, 346, 1)])
        self.assertEqual(totals(self.db)['campaign', 4, 'deaths'], 1)

    def test_lava_and_scythe_share_method_five_but_have_distinct_locations_and_causes(self):
        from pop2.environments import environment_for

        scene = self.scene
        scene.load_level(3)
        scene.jump_to_room(2, row=1, x=213, facing=0)
        state = scene.sequence_state
        scene.physics.select(scene.sequence_runtime, 12)
        scene.action, scene.player_x = state.action, state.target_x
        state.current_y, state.vertical_velocity = -45, 1
        state.horizontal_velocity = 0
        scene.terrain_motion.falling = True
        self.tick(40)
        self.assertEqual(scene.death.method, 5)
        scene.load_level(6)
        scene.jump_to_room(18, 2, 380, 1)
        state = scene.sequence_state
        state.action = scene.action = 34
        state.current_y = -20
        scene.terrain_motion.falling = True
        scene.game.caverns.scythes.foreground = {(18, 25): 2, (18, 26): 2}
        environment_for(scene).check_scythes()
        self.tick(6)
        scene.career.close()
        self.assertEqual([row[1:5] for row in sites(self.db)], [(3, 'lava', 5, 9), (6, 'scythe', 5, 18)])
        self.assertEqual(sites(self.db)[1][5:7], (380, 326))  # before forced floor alignment

    def test_failed_temple_transformation_waits_for_death_registration(self):
        from pop2.environments import environment_for
        from pop2.final_magic import TURN_SEQUENCE

        scene = self.scene
        scene.load_level(10)
        self.tick()
        temple = environment_for(scene)
        temple.magic().turns = 7
        scene.sequence_state.selected_sequence_id = TURN_SEQUENCE
        self.assertTrue(temple.standing_turn())
        self.assertEqual(scene.combat.player.life, 0)
        self.assertEqual(scene.death.counter, -1)
        self.assertFalse(scene.career.store.batch.deaths)
        self.tick(3)
        scene.career.close()
        self.assertEqual([row[1:5] for row in sites(self.db)], [(10, 'transformation', 0, 21)])

    def test_temple_shadow_joins_the_body_without_creating_a_death(self):
        from pop2.coordinates import scene_x

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=scene_x(600), facing=0)
        scene.combat.player.life = 0
        scene.terrain_motion.dead = True
        scene.sequence_state.select(213)
        scene.death.begin(1, scene=scene)
        with patch.object(scene, 'render'):
            for _ in range(300):
                self.tick()
                if scene.combat.player.alive:
                    break
        self.assertTrue(scene.combat.player.alive)
        scene.career.close()
        self.assertEqual(sites(self.db), [])
        self.assertEqual(totals(self.db)['campaign', 13, 'revivals'], 1)

    def test_finish_a_beach_trial_then_resume_the_same_campaign_attempt(self):
        scene = self.scene
        scene.jump_to_room(14, row=0, x=277, facing=0)
        self.tick(2)
        scene.open_hall_of_fame()
        scene.start_practice(PracticeOptions.at_level(2))
        for _ in range(100):
            if not scene.game.entry_active:
                break
            self.tick()
        scene.jump_to_room(0, x=90)
        scene.game.desert.gate = 20
        scene.sequence_state.current_x = scene.sequence_state.target_x = scene.player_x = -1
        self.tick()
        self.assertIsNone(scene.practice)
        scene.close_game_menu(resume=True)
        self.tick()
        scene.career.close()
        t = totals(self.db)
        self.assertEqual(t['practice', 2, 'ticks'], 5)
        self.assertEqual(t['practice', 2, 'clears'], 1)
        self.assertEqual(t['campaign', 1, 'ticks'], 15)
        self.assertEqual(t['campaign', 1, 'attempts'], 1)
        self.assertNotIn(('campaign', 2, 'ticks'), t)

    def test_playing_a_replay_and_seeking_cannot_create_a_career(self):
        from tests.test_ghost_integration import GhostWindowTests

        page = GhostWindowTests.run_and_win(self)
        self.key('Return')
        self.key('Return')
        self.click('replay')
        self.assertEqual(page.speed.view, 'watch')
        viewer = page.speed.ghost.viewer
        viewer.seek(120)
        viewer.advance(0.1)
        self.key('Escape')
        self.scene.career.close()
        self.assertFalse(self.db.exists())


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
class CareerRouteTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'career.sqlite3'
        self.career = Career(self.db)
        self.addCleanup(self.career.close)

    def test_rooftop_input_tape_counts_actions_once_and_does_not_require_the_hud(self):
        from pop2.scene_prototype import ScenePrototype
        from tools.check_ghost_inputs import example

        # The harness drives live input on a hidden scene. Explicitly enable
        # its observer for this pass only. The tape ends at the ship.
        with patch.object(ScenePrototype, 'career', self.career):
            recording = example()
        self.career.close()
        t = totals(self.db)
        self.assertEqual(t['campaign', 1, 'ticks'], recording.ticks)
        self.assertEqual(t['campaign', 1, 'clears'], 1)
        self.assertEqual(t['campaign', 1, 'defeated_guard'], 7)
        self.assertEqual(t['campaign', 1, 'strikes'], 11)
        self.assertEqual(t['campaign', 1, 'blocks'], 7)
        self.assertEqual(t['campaign', 1, 'parries'], 7)
        self.assertEqual(t['campaign', 1, 'jumps'], 5)

    def test_spell_ends_the_run_before_the_epilogue_even_without_a_hall_entry(self):
        from contextlib import closing
        from tests.test_final_whole_route import WholeRouteTests
        from tools.audit_temple_routes import Harness

        with closing(Harness(14, peaceful=False, draw=False)) as harness:
            scene = harness.scene
            scene.career = self.career
            scene.game.campaign.partial = True
            scene.combat.player.life = scene.combat.player.max_life = 12
            WholeRouteTests().play_final_level(harness)
            played = scene.game.campaign.total.ticks
        self.career.close()
        t = totals(self.db)
        for stat in ('wins', 'clears', 'spells', 'defeated_jaffar'):
            self.assertEqual(t['partial', 14, stat], 1)
        self.assertEqual(t['partial', 14, 'ticks'], played)
        self.assertEqual(t['partial', 14, 'defeated_jaffar_figure'], 3)
        self.assertNotIn(('campaign', 14, 'wins'), t)
