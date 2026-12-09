"""Windows entry-to-exit routes with opponents on and voluntary Shadow form."""

import os
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.caverns import FLARE
from pop2.environments import Temple, environment_for
from pop2.final_magic import DEAD_POSE, GLOW_PALETTE, REJOIN_SEQUENCE, SHADOW_PALETTE
from tests.test_temple_routes import INSTALLED, LEVEL_10_HOSTILE, LEVEL_12_GENIE, LEVEL_13_HOSTILE, ROUTES
from tools.audit_temple_routes import Harness, MACROS, guard_duel, play, press, release_all, settle


def hold(harness, key, ticks):
    press(harness, key, True)
    harness.tick(ticks)
    press(harness, key, False)


def rapid_turns(harness, count=8):
    """Alternate key presses at the turning cadence, including the entry turn."""
    scene = harness.scene
    for _ in range(count * 6):
        state = scene.sequence_state
        facing, actor = state.facing, state.actor_type
        hold(harness, 'L' if facing else 'R', 1)
        if state.facing != facing or state.actor_type != actor or not scene.combat.player.alive:
            count -= 1
            if count == 0:
                return
    raise AssertionError('The requested standing turns did not finish')


def duel(harness, *, ready_attacks=False):
    """Use the ordinary sword against opponents on the current floor."""
    from pop2.combat import opponent_distance, strike_range

    scene = harness.scene
    hero = scene.combat.player
    for tick in range(600):
        guards = [g for g in scene.combat.active_guards() if g.room == scene.room_id
                  and g.row == scene.terrain_motion.row and g.alive]
        if not guards or not hero.alive:
            break
        guard = min(guards, key=lambda g: abs(g.state.target_x - scene.player_x))
        toward = 'L' if guard.state.target_x < scene.player_x else 'R'
        backward = 'R' if toward == 'L' else 'L'
        distance = opponent_distance(hero, guard)
        low, high = strike_range(hero, guard)
        armed = scene.sword_drawn
        parry = armed and guard.state.action in (152, 153) and 20 < distance < 115
        attack = not parry and tick % 2 == 0 and (
            low <= distance <= high if armed else scene._is_resting())
        direction = None
        if armed and not attack and not parry and tick % 2 == 0:
            if distance < 0 or distance > high:
                direction = toward
            elif distance < low:
                direction = backward
        if ready_attacks and armed and hero.state.action not in (150, 157, 158, 161, 165, 170, 171):
            attack = False
        for key, pressed in (('up', parry), ('ctrl', attack),
                             ('L', direction == 'L'), ('R', direction == 'R')):
            press(harness, key, pressed)
        harness.tick()
    release_all(harness)


@unittest.skipUnless(INSTALLED, 'Temple levels imported with their blades required')
class TempleShadowRouteTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        env = patch.dict(os.environ, POP2_USER_DATA=directory.name,
                         POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy')
        env.start()
        self.addCleanup(env.stop)

    def start(self, level):
        self.harness = harness = Harness(level, peaceful=False)
        self.addCleanup(harness.close)
        harness.number = level
        self.scene = harness.scene
        self.player = self.scene.combat.player
        # Equivalent to arriving from the previous level with 12 hearts.
        self.player.life = self.player.max_life = 12
        self.assertTrue(settle(harness, 300))

    def moves(self, *names):
        harness = self.harness
        for name in names:
            play(harness, MACROS[name])
            release_all(harness)
            settle(harness)
            self.assertTrue(self.player.alive, (name, harness.player()))
            if harness.goal():
                break

    def transform(self, room, palette=SHADOW_PALETTE):
        before = self.player.life, self.player.max_life
        rapid_turns(self.harness)
        self.harness.tick(20)
        magic = self.scene.game.caverns.final_magic
        self.assertTrue(magic.shadow)
        self.assertEqual(self.scene.sequence_state.actor_type, 1)
        self.assertEqual((self.player.life, self.player.max_life), tuple(value - 8 for value in before))
        self.assertEqual((magic.body.room + 1, magic.body.state.action, magic.palette),
                         (room, DEAD_POSE, palette))
        return magic.body

    def cut(self, key, room):
        press(self.harness, key, True)
        for _ in range(85):
            self.harness.tick()
            if self.scene.room_id + 1 == room:
                break
        press(self.harness, key, False)
        self.assertEqual(self.scene.room_id + 1, room, self.harness.player())
        self.assertEqual(self.scene.sequence_state.actor_type, 1)

    def reunite(self, body, *, hold_down=False):
        scene, harness = self.scene, self.harness
        self.assertEqual(scene.room_id, body.room)
        if abs(scene.player_x - body.state.target_x) > 27:
            key = 'L' if scene.player_x > body.state.target_x else 'R'
            press(harness, key, True)
            for _ in range(50):
                harness.tick()
                if abs(scene.player_x - body.state.target_x) < 23:
                    break
            press(harness, key, False)
            self.assertTrue(settle(harness))
        before = self.player.life, self.player.max_life
        press(harness, 'down', True)
        reunited = False
        for _ in range(24):
            harness.tick()
            state = scene.sequence_state
            if not reunited and state.actor_type == 0 and state.source_sequence_id == REJOIN_SEQUENCE:
                self.assertEqual(state.action, 183)
                reunited = True
            if reunited and not hold_down:
                break
        press(harness, 'down', False)
        self.assertTrue(settle(harness))
        self.assertTrue(reunited)
        self.assertIsNone(scene.game.caverns.final_magic.body)
        self.assertEqual((scene.sequence_state.actor_type, self.player.life, self.player.max_life),
                         (0, *before))

    def exit(self, room, life):
        scene = self.scene
        self.assertTrue(self.harness.goal(), self.harness.player())
        self.assertEqual(scene.room_id + 1, room)
        self.assertEqual((scene.sequence_state.actor_type, scene.sequence_state.source_sequence_id), (0, 70))
        self.assertEqual((self.player.life, self.player.max_life), (life, 4))

    def test_level_10_slab_then_shadow_round_trip_and_human_stairs(self):
        self.start(10)
        self.moves(*LEVEL_10_HOSTILE[:-1])
        self.assertEqual(self.scene.level_map.tile(11, 1, 2).kind, 0)
        self.assertGreater(self.scene.level_map.tile(18, 5, 1).foreground & 255, 0)
        body = self.transform(19)
        self.assertEqual(self.scene.level_map.tile(18, 5, 1).foreground & 255, 79)
        self.cut('R', 7)
        self.assertEqual((body.room + 1, body.state.target_x), (19, 431))
        self.cut('L', 19)
        self.reunite(body)
        self.moves('stepL', 'climb')
        self.exit(19, 2)

    def test_level_11_shadow_duel_and_small_flask_then_human_stairs(self):
        self.start(11)
        route = ROUTES[11]
        self.moves(*route[:36], 'runL5')
        body = self.transform(13)
        self.moves('stepL', 'stepL', 'drink', 'runL20', 'runL5')
        self.assertEqual((self.scene.room_id + 1, self.player.life), (23, 4))
        bird, = self.scene.combat.active_guards()
        self.assertEqual(bird.life, 3)
        duel(self.harness)
        self.assertEqual((bird.life, self.player.life), (0, 4))
        self.harness.tick(150)  # Wait on guard before sheathing.
        self.moves('down', 'runR20')
        self.reunite(body)
        # Climb from below the ledge before the returning Birdheads draw.
        self.moves('tapL', 'runL20', 'tapR', 'climb')
        self.assertEqual((self.scene.room_id + 1, self.scene.terrain_motion.row, self.player.life),
                         (23, 0, 4))
        self.moves(*route[39:49])
        # Jump early from room 24 and drive the room-26 guard off the ledge.
        harness = self.harness
        press(harness, 'L', True)
        harness.tick(2)
        press(harness, 'up', True)
        for tick in range(22):
            harness.tick()
            if tick == 2:
                press(harness, 'up', False)
            if self.scene.sword_drawn:
                break
        press(harness, 'L', False)
        press(harness, 'up', False)
        # The closer gives the Birdhead another update before drawing.
        # Step in closer before striking to finish the duel with 3/4.
        guard_duel(62, 2)(harness)
        self.assertEqual(self.player.life, 3)
        self.moves('down', 'leapcatchL5', 'climb', 'climb', *route[56:])
        # Opening the slab from the west lets the human lower onto the
        # east passage without the first hard landing.
        self.exit(24, 1)

    def test_level_12_shadow_opens_exit_and_returns_through_closed_gate(self):
        self.start(12)
        self.moves(*LEVEL_12_GENIE[:6])
        body = self.transform(16)
        self.moves(*LEVEL_12_GENIE[6:14], 'climb', *LEVEL_12_GENIE[14:16], 'hopR')
        hold(self.harness, 'R', 8)
        self.assertTrue(settle(self.harness))
        terrain = self.scene.level_map
        self.assertEqual(self.scene.room_id + 1, 24)
        self.assertGreater(terrain.tile(6, 3, 2).foreground & 255, 0)
        self.moves('runL20', 'hopcatchL')
        self.assertEqual(terrain.tile(17, 9, 1).foreground & 255, 0)
        self.moves('stepL', 'leapcatchL14', 'climb', 'leapcatchL11')
        hold(self.harness, 'L', 85)
        self.assertTrue(settle(self.harness))
        self.moves('leapL11', 'leapL20', 'runL20')
        duel(self.harness)
        self.harness.tick(150)  # Wait on guard before sheathing.
        self.moves('down', 'runR20', 'runR11')
        self.reunite(body)
        self.moves('leapL5', *('crawlL',) * 6, 'down', 'stepL', 'stepL', 'crawlL',
                   'runL20', 'descendhangL', 'runL8', 'hopcatchR', *('climb',) * 4,
                   'leapcatchR11', 'climb', 'leapcatchR5', 'stepR', 'stepR',
                   'hopcatchR', 'hopcatchR', 'wait', 'wait')
        self.assertEqual(terrain.tile(7, 6, 2).kind, 14)
        self.moves('stepL', 'hopcatchL', 'tapL', *('runR20',) * 4, 'climb')
        self.exit(7, 2)

    def test_level_13_altar_then_voluntary_flame_shadow_and_human_stairs(self):
        self.start(13)
        self.moves(*LEVEL_13_HOSTILE[:46])
        self.assertEqual((self.scene.game.caverns.altar, self.scene.sequence_state.sequence_mode), (-1, 13))
        body = self.transform(4, GLOW_PALETTE)
        self.assertTrue(environment_for(self.scene).player_flame())
        self.cut('R', 13)
        self.cut('L', 4)
        self.reunite(body, hold_down=True)
        self.moves('tapR', 'stepR', *LEVEL_13_HOSTILE[46:])
        self.exit(32, 4)
        self.assertEqual(self.scene.sequence_state.sequence_mode, 13)

    def altar_chasm_return(self, body_x, expected_x, sequence, method, flare):
        self.start(13)
        scene, harness = self.scene, self.harness
        scene.jump_to_room(28, row=1, x=body_x - 207 + 10, facing=1, redraw=False)
        self.player = scene.combat.player
        self.player.life = self.player.max_life = 12
        body = self.transform(29)
        self.assertEqual(body.state.target_x + 207, body_x)
        observations = []

        def snapshot(phase):
            state = scene.sequence_state
            observations.append((phase, scene.room_id + 1, scene.terrain_motion.room + 1,
                                 state.actor_type, state.target_x + 207, state.selected_sequence_id,
                                 scene.death.method, scene.game.caverns.flame))

        original_altar = Temple.altar
        original_cut = scene.finish_room_entry

        def altar(environment):
            if scene.room_id == 3 and scene.sequence_state.actor_type == 0:
                snapshot('before altar')
            original_altar(environment)

        def finish_cut():
            if getattr(scene, 'pending_room_entry', None) == (3, 28):
                snapshot('before cut')
                original_cut()
                snapshot('after cut')
            else:
                original_cut()

        with patch.object(Temple, 'altar', altar), patch.object(scene, 'finish_room_entry', finish_cut):
            self.cut('L', 4)
            press(harness, 'L', True)
            for _ in range(90):
                harness.tick()
                if not self.player.alive:
                    break
            press(harness, 'L', False)

        self.assertEqual((self.player.life, self.player.max_life), (0, 4))
        self.assertIsNone(scene.game.caverns.final_magic.body)
        self.assertEqual(len(observations), 3, observations)
        ordinary_flame = observations[0][-1]
        self.assertIn(ordinary_flame, range(12))
        final_flame = FLARE if flare else ordinary_flame
        self.assertEqual(observations, [
            ('before altar', 4, 29, 0, body_x, 213, 3, ordinary_flame),
            ('before cut', 4, 29, 0, expected_x, sequence, method, final_flame),
            ('after cut', 29, 29, 0, expected_x, sequence, method, final_flame),
        ])

    def test_level_13_shadow_returns_at_347_and_burns_before_room_cut(self):
        self.altar_chasm_return(347, 335, 230, 16, True)

    def test_level_13_shadow_returns_at_348_without_igniting_flare(self):
        self.altar_chasm_return(348, 348, 213, 3, False)
