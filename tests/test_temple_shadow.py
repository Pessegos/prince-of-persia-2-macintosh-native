"""Focused regressions for voluntary Shadow state, terrain and rebirth."""

from contextlib import closing
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.environments import environment_for
from pop2.final_magic import DEAD_POSE
from tests.test_temple_shadow_routes import INSTALLED, hold, rapid_turns
from tools.audit_temple_routes import Harness, press, settle


@unittest.skipUnless(INSTALLED, 'Temple levels imported with their blades required')
class TempleShadowTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.save_path = Path(directory.name) / 'shadow.json'
        env = patch.dict(os.environ, POP2_USER_DATA=directory.name,
                         POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy')
        env.start()
        self.addCleanup(env.stop)

    def load(self, level, *, draw=False):
        harness = Harness(level, peaceful=False, draw=draw)
        self.addCleanup(harness.close)
        harness.number = level
        self.assertTrue(settle(harness, 300))
        return harness

    def test_turn_threshold_uses_current_hp(self):
        for life, capacity, expected in ((4, 12, (0, 0, 9)), (8, 12, (0, 0, 7)),
                                         (9, 9, (1, 1, 1)), (9, 12, (1, 1, 4))):
            with self.subTest(life=life, capacity=capacity), closing(Harness(10, peaceful=False)) as harness:
                harness.number = 10
                self.assertTrue(settle(harness, 300))
                scene = harness.scene
                player = scene.combat.player
                player.life, player.max_life = life, capacity
                rapid_turns(harness)
                harness.tick(20)
                self.assertEqual((scene.sequence_state.actor_type, player.life, player.max_life), expected)
                body = scene.game.caverns.final_magic.body
                if life >= 9:
                    self.assertEqual((body.room, body.state.target_x, body.state.action), (21, 213, DEAD_POSE))
                    layers = environment_for(scene).extra_actors((510, 365))
                    self.assertIs(layers[0][0], body.state)
                else:
                    self.assertIsNone(body)
                    self.assertEqual(scene.death.method, 13 if life == 4 else 0)

    def test_body_falls_through_level_10_slab_and_can_rejoin_below(self):
        harness = self.load(10)
        scene = harness.scene
        scene.jump_to_room(11, row=2, x=59, facing=1, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 12
        rapid_turns(harness)
        harness.tick(20)
        body = scene.game.caverns.final_magic.body
        self.assertEqual((scene.room_id, body.room, body.motion.falling), (18, 18, True))
        harness.tick(95)
        self.assertEqual((body.row, body.state.action), (2, DEAD_POSE))
        self.assertEqual(scene.level_map.tile(18, 5, 1).foreground & 255, 79)
        hold(harness, 'L', 5)
        self.assertTrue(settle(harness))
        hold(harness, 'down', 20)
        self.assertEqual((scene.sequence_state.actor_type, scene.combat.player.life), (0, 4))

    def test_a_body_holds_the_timed_gate_while_the_shadow_is_away(self):
        harness = self.load(13)
        scene = harness.scene
        scene.jump_to_room(9, row=1, x=56, facing=1, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 12
        rapid_turns(harness)
        harness.tick(20)
        hold(harness, 'L', 15)
        self.assertTrue(settle(harness))
        harness.tick(130)
        body = scene.game.caverns.final_magic.body
        self.assertEqual((scene.room_id, body.room, body.state.target_x), (10, 9, 21))
        self.assertEqual(scene.level_map.tile(18, 1, 1).foreground, 237)
        # Match the native control: slide the body three pixels off the plate.
        body.state.current_x = body.state.target_x = 18
        harness.tick(150)
        self.assertEqual(scene.level_map.tile(18, 1, 1).foreground, 0)

    def test_room_28_rock_keeps_the_shadow_pinned_until_the_wall_stops(self):
        harness = self.load(10, draw=True)
        scene = harness.scene
        scene.present_viewport = lambda: None
        scene.jump_to_room(27, row=2, x=229, facing=0, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 12
        tape = ('R',) * 2 + tuple(key for _ in range(3) for key in ('L',) * 6 + ('R',) * 6) + ('L',) * 6
        expected = {
            113: (1, 180, 4, 4, 0),
            121: (1, 180, 4, 4, 13),
            124: (1, 180, 4, 4, 13),
            125: (1, 181, 4, 0, 13),
            128: (1, 185, 4, 0, 13),
            134: (1, 185, 4, 0, 13),
            135: (1, 185, 4, 0, 13),
            136: (0, 185, 0, 0, 13),
            137: (0, 185, 0, 0, 13),
        }
        previous = None
        for update, key in enumerate(tape + (None,) * 96):
            if key != previous:
                if previous is not None:
                    press(harness, previous, False)
                if key is not None:
                    press(harness, key, True)
                previous = key
            harness.tick()
            if update in expected:
                with self.subTest(update=update):
                    state = scene.sequence_state
                    self.assertEqual((state.actor_type, state.action, state.sequence_mode,
                                      scene.combat.player.life, scene.death.method), expected[update])
                    if update < 136:
                        self.assertFalse(scene.death.prompt_visible)
                    elif update in (136, 137):
                        self.assertEqual((state.target_x, state.current_y),
                                         (239 if update == 136 else 247, 1))
        self.assertEqual(scene.combat.player.max_life, 4)
        self.assertIsNone(scene.game.caverns.final_magic.body)
        self.assertTrue(scene.death.can_restart)
        body = scene.game.caverns.final_magic.rock_crush_body
        self.assertEqual((body.state.target_x, body.state.current_y, body.state.action), (239, 1, 185))
        # Mac 143: the rock covers the moved Kid, while the origin slot's
        # hand is visible against the different room palette.
        colors = {(87, 13, 13), (151, 62, 24), (230, 115, 58), (255, 148, 76)}
        crop = scene.screenshot_viewport.crop((201, 321, 210, 354)).convert('RGB')
        raw = crop.tobytes()
        pixels = list(zip(raw[::3], raw[1::3], raw[2::3]))
        mask = bytes(pixel in colors for pixel in pixels)
        visible = bytes(channel for pixel in pixels if pixel in colors for channel in pixel)
        self.assertEqual(sum(mask), 40)
        self.assertEqual(sha256(mask + visible).hexdigest(),
                         '333eddce39eb285776083732f3ffeec30c5b1e08609131503cba0b7f4da8e2ce')

    def test_dev_tools_teleports_the_shadow_across_a_gate_and_past_a_birdhead(self):
        harness = self.load(12)
        scene = harness.scene
        scene.combat.player.life = scene.combat.player.max_life = 12
        rapid_turns(harness)
        harness.tick(20)
        shadow = scene.game.caverns.final_magic
        body = shadow.body
        origin = body.room, body.row, body.state.target_x
        checkpoint = scene.checkpoint
        scene.combat.player.life = 3

        def teleport(room):
            scene.open_dev_mode()
            scene.dev_menu.screen_index = scene.dev_menu.screens.index(scene.screen_label(room - 1))
            scene.apply_dev_action('go')
            self.assertEqual((scene.room_id + 1, scene.sequence_state.actor_type), (room, 1))
            self.assertEqual((scene.combat.player.life, scene.combat.player.max_life), (3, 4))
            self.assertIs(shadow.body, body)
            self.assertEqual((body.room, body.row, body.state.target_x), origin)
            self.assertIs(scene.checkpoint, checkpoint)

        teleport(1)
        self.assertEqual(scene.level_map.tile(0, 3, 0).foreground & 255, 0)
        hold(harness, 'R', 12)
        harness.tick()
        self.assertGreater(scene.player_x, 204)
        self.assertEqual(scene.level_map.tile(0, 3, 0).foreground & 255, 0)

        teleport(6)
        guard, = [g for g in scene.combat.visible_guards() if g.room == scene.room_id and g.alive]
        self.assertEqual(guard.state.actor_type, 2)
        hold(harness, 'L', 10)
        harness.tick(25)
        self.assertEqual((scene.combat.player.life, scene.sword_drawn, guard.sword_drawn), (3, False, False))

        # Returning to the original entry keeps the body available for reunion.
        teleport(origin[0] + 1)
        hold(harness, 'down', 20)
        self.assertEqual((scene.sequence_state.actor_type, scene.combat.player.life), (0, 3))
        self.assertIsNone(shadow.body)

    def test_temple_checkpoints_admit_the_human_only(self):
        from tools.probe_temple_shadow_mechanisms import windows_setup

        for level, room, cell, slot in ((11, 6, 17, 2), (12, 11, 10, 1), (12, 2, 9, 2), (13, 32, 19, 1)):
            with self.subTest(level=level, room=room):
                harness = Harness(level, peaceful=False)
                try:
                    scene, _, _ = windows_setup(harness, level, room, cell, 1)
                    harness.tick()
                    self.assertIsNone(scene.checkpoint)
                    scene.sequence_state.actor_type = 0
                    harness.tick()
                    self.assertEqual(scene.checkpoint.checkpoint.slot, slot)
                finally:
                    harness.close()

    def test_save_and_space_retry_restore_entry_or_checkpoint_capacity(self):
        from tools.probe_temple_shadow_rebirth import saved_progress

        for checkpointed in (False, True):
            with self.subTest(checkpoint=checkpointed):
                harness = Harness(13, peaceful=False)
                try:
                    harness.number = 13
                    scene = harness.scene
                    player = scene.combat.player
                    player.life = player.max_life = 12
                    if checkpointed:
                        point, = scene.checkpoints
                        scene.jump_to_room(point.room, point.row, point.x + 5, 1, redraw=False)
                        harness.tick()
                        self.assertEqual(scene.checkpoint.checkpoint, point)
                    snapshot = scene.checkpoint
                    scene.jump_to_room(28, row=1, x=131, facing=1, redraw=False, preserve_checkpoint=True)
                    player = scene.combat.player
                    rapid_turns(harness)
                    harness.tick(20)
                    self.assertEqual((scene.sequence_state.actor_type, player.life, player.max_life), (1, 4, 4))
                    self.assertLessEqual(scene.game.caverns.final_magic.body.state.target_x + 207, 347)
                    destination = 32 if checkpointed else 3
                    saved = saved_progress(scene, self.save_path)
                    self.assertEqual((saved['version'], saved['room'], saved['actor'], saved['life'],
                                      saved['capacity'], saved['checkpoint']),
                                     (2, destination, 0, 12, 12, 1 if checkpointed else None))
                    press(harness, 'L', True)
                    for _ in range(90):
                        harness.tick()
                        if not player.alive:
                            break
                    press(harness, 'L', False)
                    # The old altar view burns the returned body before the cut.
                    self.assertEqual((scene.room_id, scene.sequence_state.actor_type, player.life,
                                      scene.death.method), (28, 0, 0, 16))
                    self.assertIs(scene.checkpoint, snapshot)
                    harness.tick(24)
                    self.assertTrue(scene.death.can_restart)
                    retry = SimpleNamespace(keysym='space', state=0, char=' ')
                    scene.dev_key_press(retry)
                    scene.dev_key_release(retry)
                    player = scene.combat.player
                    self.assertEqual((scene.room_id + 1, scene.sequence_state.actor_type,
                                      player.life, player.max_life), (destination, 0, 12, 12))
                finally:
                    harness.close()

    def test_swinging_birdhead_and_awake_flaming_sword_skip_shadow_contact(self):
        from tools.probe_level12_shadow_sword import windows_trial
        from tools.probe_temple_shadow_hazards import windows_birdhead

        for kind in (0, 1):
            with self.subTest(actor=kind):
                life = 12 if kind else 11
                self.assertEqual(windows_birdhead(kind, False)['after']['life'], life)
                self.assertEqual(windows_trial(kind)['contact']['kid_life'], life)

    def test_standing_shadow_warns_on_slab_and_suppresses_jinnee(self):
        from tools.probe_temple_shadow_mechanisms import windows_loose_floor, windows_potion

        self.assertEqual(windows_loose_floor(1)[200], dict(room=12, life=12, slab=11, door=0))
        flask = windows_potion(dict(level=12, room=23, cell=24, actor=1, trace=(103, 149)))[149]
        self.assertEqual((flask['tile'], flask['holding'], flask['jinnee']), (1, 6, False))

    def test_fatal_hatch_impact_can_continue_falling_at_zero_hp(self):
        from tools.probe_temple_shadow_mechanisms import windows_door

        for level, room, cell in ((10, 25, 21), (12, 10, 21)):
            with self.subTest(level=level):
                state = windows_door(level, room, cell, 0, 'impact')
                self.assertEqual((state['tile'], state['life'], state['pose'], state['sequence'],
                                  state['method'], state['fall_speed']), (0, 0, 106, 7, 0, 31))

    def test_final_level_keeps_body_with_full_bank_and_restores_entry_capacity(self):
        from tools.probe_temple_shadow_body_loss import windows_chessboard
        from tools.probe_temple_shadow_body_physics import windows_support
        from tools.probe_temple_shadow_rebirth import windows_checkpoint_during_transformation, windows_retry

        self.assertIsNone(windows_checkpoint_during_transformation()['capture'])
        self.assertEqual(windows_chessboard(5)['retry']['capacity'], 12)
        for checkpointed, x in ((False, 287), (True, 226)):
            with self.subTest(checkpoint=checkpointed):
                result = windows_retry(checkpointed, x, self.save_path)
                self.assertEqual((result['save']['capacity'], result['retry']['capacity']), (12, 12))
        self.assertEqual(windows_support()['returned']['body_room'], 3)
