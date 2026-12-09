"""Whole temple routes, run by tools/audit_temple_routes.py's real-key harness.

docs/research/temple-route-audit.md explains them. Each route is an exact key
script found by the audit's search. When a deliberate physics change breaks
one, run the audit again rather than editing its keys by hand.
"""

from contextlib import closing
import hashlib
import unittest

from pop2.paths import ASSET_DIR
from pop2.scythes import CUT_SEQUENCE, CUT_SOUND, START_SOUND
from pop2.terrain import TerrainMotion
from tools.audit_temple_routes import Harness, MACROS, altar_death, play, press, replay, settle

ROUTES = {
    10: ['runR20', 'leapcatchR20', 'runR8', 'climb', 'hopR', 'leapR20', 'hopcatchR', 'leapR5',
         'hopcatchLstairs'],
    11: ['runL20', 'leapcatchL5', 'hopcatchL', 'hopcatchL', 'hopcatchL', 'descendL', 'tapR',
         'climb', 'tapL', 'jump', 'tapR', 'climb', 'hopL', 'leapcatchR5', 'leapcatchR11',
         'climb', 'climb', 'hopcatchR', 'leapcatchL14', 'climb', 'climb', 'climb', 'tapL',
         'stepL', 'leapR5', 'rushcatchL', 'hopcatchL', 'tapL', 'tapR', 'climb', 'climb',
         'climb', 'climb', 'climb', 'hopcatchR', 'leapcatchL5', 'runL20', 'runL20', 'hopcatchR',
         'climb', 'climb', 'drink', 'hopcatchRlate', 'climb', 'climb', 'climb', 'stepR', 'runR20',
         'leapcatchL20', 'leapL14', 'climb', 'crawlL', 'descendhangR', 'runL5', 'leapcatchL11',
         'climb', 'hopcatchR', 'descendhangR9', 'hopcatchRlate', 'climb', 'hopcatchR', 'climb',
         'climb', 'leapR8', 'runR20',
         'runR8', 'climb', 'climb', 'tapL', 'climb', 'stepL', 'tapR', 'climb',
         'nudgeR', 'nudgeR', 'nudgeR', 'tapL', 'down', 'runR28',
         'tapL', 'stepL', 'stepL', 'stepL', 'stepL', 'crawlL',
         'creepL8', 'creepL8', 'creepL8', 'creepL8', 'creepL8', 'creepL8',
         'leapcatchL11', 'leapcatchLroom27', 'crawlLroom28', 'descendhangLroom28',
         'hopR', 'hopR', 'hopcatchR'],
    13: ['runL8', 'hopcatchRroom3', 'descendhangL', 'tapL', 'climb', 'leapL5', 'hopcatchL', 'leapL5',
         'leapL20', 'leapcatchL14', 'leapcatchL8', 'tapL', 'leapL14', 'leapL20',
         'leapL11', 'leapL14', 'leapL11', 'drink', 'leapR20', 'leapcatchR5', 'stepR', 'leapR8',
         'descendR', 'runL5', 'leapL5', 'leapcatchL5', 'runL8', 'leapcatchL11', 'altar',
         'leapR11', 'leapcatchR20', 'runR8', 'leapR20', 'leapcatchR20'],
}


# An earlier, peaceful partial search of level 12 (see the audit). This far,
# three loose floors hold gates 3:2, 5:0 and 2:9 open for good.
LEVEL_12_GATES = ['leapR11', 'leapcatchL20', 'leapL5', 'runR5', 'runL5', 'hopcatchL', 'crawlL',
                  'creepL8', 'creepL8', 'creepL8', 'creepL8', 'creepL8', 'tapL', 'stepL',
                  'crawlL', 'creepL8', 'creepL8', 'creepL8', 'creepL8', 'creepL8', 'creepL8',
                  'runL8', 'hopcatchR', 'climb', 'hopcatchR', 'climb', 'climb', 'leapcatchR11',
                  'climb', 'climb', 'climb', 'climb', 'hopcatchR', 'leapcatchL11', 'tapL',
                  'hopcatchR', 'runL5', 'leapcatchR5', 'leapR11', 'jump', 'tapL', 'climb',
                  'hopR', 'runR11', 'hopcatchL', 'leapcatchL20', 'tapL', 'runL8',
                  'leapcatchL11early', 'hopcatchL', 'leapcatchR5']

def blades_exported(number):
    path = ASSET_DIR / f'temple_level{number}.json'
    return path.is_file() and '"scythes"' in path.read_text(encoding='ascii')


# The way east and back. Plate 16:7 reopens gate 16:28 after 16:1 shut it, and the
# flask's genie reopens gate 18:19 after 24:22 shut it behind the Prince.
LEVEL_12_GENIE = ['leapR11', 'leapcatchL20', 'leapL5', 'runL11', 'leapcatchR5', 'runL5', 'runR20',
                  'leapcatchR11', 'leapL20', 'leapR11', 'descendhangR', 'descendhangR9',
                  'leapcatchR20', 'climb', 'tapR', 'leapcatchR20', 'hopR', 'leapR20', 'crawlL',
                  'descendhangL', 'runL20', 'hopcatchLlate', 'runR5']

# The player's Macintosh recording (docs/research/level12-video-route.md), with
# opponents on from a fresh load: up through loose 1:26 from room 8, slabs on
# 19:20, 5:28, 9:0 and 2:22, the room-9 guard fought off his platform onto
# plate 9:24, the flaming sword parried down, plate 14:8 and back west through
# rooms 14, 16, 6, 17, 10, 9, 8 and 19 to the stairway in room 7.
LEVEL_12_VIDEO = [
    'tapR', 'runR20', 'leapL11', 'tapL', 'climb', 'climb', 'tapR', 'jump', 'wait20', 'wait20', 'tapL',
    'climb', 'tapR', 'hopshortR', 'nudgeR', 'nudgeR', 'tapL', 'jump', 'tapR', 'jump', 'tapL', 'jump',
    'stepL', 'hopL', 'leapL5', 'stepL', 'stepL', 'tapR', 'climb', 'tapL', 'stepL', 'hopL', 'strike',
    'descendL', 'leapR8', 'leapcatchL5', 'climb', 'hopcatchR', 'climb', 'leapcatchR20', 'stepL',
    'hopcatchL', 'tapL', 'tapR', 'climb', 'climb', 'tapR', 'down', 'runL5', 'hopL', 'runL11', 'runR5',
    'leapcatchL5', 'descendhangL', 'drink', 'leapR5', 'crawlL', 'leapcatchR5', 'climb', 'climb', 'climb',
    'climb', 'runR11', 'hopR', 'leapcatchR11', 'nudgeR', 'wait4', 'landlowR', 'swordduel',
    'down', 'runR20', 'leapR5', 'tapR',
    'leapL11', 'runL11', 'runR5', 'runL5', 'crawlL', 'crawlL', 'crawlL', 'crawlL', 'crawlL', 'down',
    'crawlL', 'duel', 'down', 'nudgeL', 'nudgeL', 'runL11', 'runL11', 'leapcatchL14', 'leapL20', 'runL20', 'crawlL',
    'crawlL', 'crawlL', 'crawlL', 'duelfar', 'down', 'stepL', 'stepL', 'crawlL', 'runL20',
    'nudgeL', 'descendhangL', 'hopcatchR',
    'climb', 'climb', 'climb', 'leapcatchR11', 'climb', 'leapcatchR11', 'runR8', 'runR20', 'runR20',
    'hopcatchR']
# Since the temple's parried attacker steps 13 forward (TestStrike 6:5a84,
# 2026-11-16) the two birdhead duels of native rooms 15 and 7 end with the
# Prince further east, so one more run and one more step follow them.
# Since the flaming sword strikes with SEQS 109 (DoStrike 6:27e0, 2026-11-20)
# its duel takes other random draws and life; the room-14 birdhead duel
# that follows ends 9 pixels west, so two nudges west follow it.
# Since a room's opponents first move in the frame after the Prince enters it
# (FrameAdv 2:626c before PrepCut 2:629a, 2026-11-20) the room-14 birdhead
# meets the crawling Prince a frame later and strikes him down; a crouch
# before the last crawl lets it come first.
# At the room-1 wall near room 3, the running jump bumps into the next
# room and returns to X 501 in room 1. One cautious step right enters
# room 3 at X 29 before the long leap. Starting that leap at X 501 is fatal.
# Keep Down and Right through the landing to clear the closing gate
# before rising. Standing in its path starts the original soft response.
# The recording's life bar shows twelve flasks on arrival; a level loaded on
# its own starts with three, too few for the flaming sword.
LEVEL_12_VIDEO_LIFE = 12

# Searched with opponents on (2026-11-16, life 12 supplied as for level 12):
# past the room-11 birdhead, which follows him into room 8, then the route's
# second half. It costs six life points; with three he dies in room 11.
# Searched again 2026-11-20 from room 22 on, once a room's opponents first
# move in the frame after the Prince enters it (FrameAdv 2:626c before PrepCut
# 2:629a): the old leap into room 11 met the birdhead a frame later and died.
# This one leaps past it from further back and costs two life points; it
# also finishes with the three of a level loaded alone (one left).
LEVEL_10_HOSTILE = ['leapL5', 'runR20', 'leapR11', 'leapR14', 'crawlL', 'hopcatchR', 'leapcatchR5',
                    'leapR5', 'hopcatchR', 'leapR5', 'hopcatchLstairs']

# Beat the reinforcements in room 23, drink from a fresh Shift press
# after the room-25 climb, then clear the Birdhead in room 26.
LEVEL_11_HOSTILE = [*ROUTES[11][:35], 'wait4', 'leapcatchL5', 'runL5', 'room23duel', 'down',
                    *ROUTES[11][38:49], 'room26duel', 'down', 'leapcatchL5', 'climb', 'climb',
                    *ROUTES[11][56:]]


# Searched with opponents on (2026-11-16, life 12 supplied): from a fresh load
# to the stairway, with the altar birdhead woken by three steps (`wake`), not
# supplied. With the three of a level loaded alone he dies in native room 7.
# Searched again 2026-11-20 from the altar room on, after the crossing frame
# began stepping the room left (FrameAdv 2:626c before PrepCut): the old
# route died leaping into native room 32. After the first three steps the
# birdhead wounds him (12 -> 7) without killing him, so no flame yet; he
# steps back east and three more steps bring the death and the flame.
LEVEL_13_HOSTILE = ['runL8', 'hopcatchRroom3', 'crawlL', 'leapcatchL14', 'leapL5', 'leapcatchL20',
                    'runR11', 'runL5', 'descendhangL', 'jump', 'crawlL', 'runL20', 'leapL5',
                    'climb', 'climb', 'hopL', 'hopcatchL', 'leapcatchR5', 'climb', 'hopcatchRlate',
                    'climb', 'climb', 'runR8', 'descendR', 'leapR5', 'leapL23', 'hopL',
                    'hopcatchL', 'leapcatchL8', 'descendL', 'leapL20', 'tapR', 'crawlL',
                    'runL5', 'creepL24', 'runR8', 'hopL', 'crawlR', 'hopL', 'leapL11',
                    'leapL11', 'leapL11', 'wake', 'runR5', 'creepR4', 'wake', 'stepR',
                    'leapR14', 'leapcatchR5', 'engageR', 'leapcatchR20']

INSTALLED = all(blades_exported(number) for number in (10, 11, 12, 13))


@unittest.skipUnless(INSTALLED, 'Temple levels imported with their blades required')
class TempleRouteTests(unittest.TestCase):
    def test_room_13_jump_timing_changes_whether_the_guard_can_follow(self):
        for jump, intact in [('leapcatchL5', True), ('leapcatchL7', False)]:
            with self.subTest(jump=jump), closing(Harness(13, peaceful=False)) as harness:
                scene = harness.scene
                scene.jump_to_room(12, 1, 425, 0)
                play(harness, MACROS[jump])
                combat = scene.combat
                self.assertEqual(combat.terrain.tile(12, 5, 1).kind, 11 if intact else 0)
                guard, = combat.active_guards()
                jumped = False
                for _ in range(120):
                    harness.tick()
                    jumped |= guard.selected_sequence == 100
                    if guard.sword_drawn:
                        break
                self.assertEqual(jumped, intact)
                self.assertEqual((guard.room, guard.row, guard.life), (12, 1, 4))
                self.assertEqual(combat.terrain.tile(12, 5, 1).kind, 0)
                if intact:
                    self.assertIn(combat._supporting_column(guard), (0, 1))
                    self.assertTrue(guard.sword_drawn)
                    # End the duel so the generator sends the next runner
                    # across the same room, now without a takeoff slab.
                    combat.kill_room_enemies(12)
                    harness.tick(120)
                    reinforcement, = [g for g in combat.active_guards() if g.alive]
                    self.assertEqual(combat.generation_points[0].remaining, 7)
                    self.assertEqual((combat._supporting_column(reinforcement),
                                      reinforcement.state.action, reinforcement.sword_drawn),
                                     (6, 166, False))
                else:
                    self.assertEqual(combat._supporting_column(guard), 6)
                    self.assertEqual((guard.state.action, guard.sword_drawn), (166, False))

    def test_room_13_guard_crosses_when_the_prince_waits_at_the_west_exit(self):
        with closing(Harness(13, peaceful=False)) as harness:
            scene = harness.scene
            scene.jump_to_room(12, 1, 15, 1)
            combat = scene.combat
            self.assertEqual(combat._supporting_column(combat.player), -1)
            harness.tick(65)
            guard, = combat.active_guards()
            self.assertEqual((guard.room, guard.row, guard.life), (12, 1, 4))
            self.assertLessEqual(combat._supporting_column(guard), 1)
            self.assertTrue(guard.sword_drawn)

    def test_room_13_guard_brakes_if_the_slab_is_triggered_during_his_run(self):
        with closing(Harness(13, peaceful=False)) as harness:
            scene = harness.scene
            scene.jump_to_room(12, 1, 65, 1)
            combat = scene.combat
            for _ in range(80):
                harness.tick()
                guards = combat.active_guards()
                if guards and guards[0].state.target_x < 390:
                    break
            guard, = guards
            self.assertGreater(guard.state.target_x, 366)
            self.assertIn(guard.state.action, range(187, 200))
            slab = combat.terrain.tile(12, 5, 1)
            self.assertEqual(slab.kind, 11)
            scene.game.caverns.loose.trigger(slab)
            for _ in range(80):
                harness.tick()
                self.assertNotEqual(guard.selected_sequence, 100)
            self.assertEqual(combat.terrain.tile(12, 5, 1).kind, 0)
            self.assertEqual((guard.state.action, combat._supporting_column(guard), guard.life),
                             (166, 6, 4))

    def test_level_13_birdhead_waits_at_the_room_13_gap(self):
        harness = Harness(13, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(12, 1, 15, 1)
        combat = scene.combat
        scene.game.caverns.loose.trigger(combat.terrain.tile(12, 5, 1), force=True)
        harness.tick(25)
        guard, = combat.active_guards()
        self.assertEqual(guard.state.actor_type, 2)
        self.assertGreater(combat._supporting_column(guard), 6)
        for _ in range(40):
            harness.tick()
            self.assertNotIn(guard.selected_sequence, (100, 186))
        stop_x = guard.state.target_x
        self.assertEqual(combat._supporting_column(guard), 6)
        for _ in range(600):
            harness.tick()
            self.assertEqual((guard.room, guard.row, guard.life), (12, 1, 4))
            self.assertEqual((guard.state.target_x, guard.state.facing, guard.state.action),
                             (stop_x, 0, 166))
            self.assertFalse(guard.sword_drawn)
            self.assertFalse(combat.opponent_to_fight())
            self.assertEqual(combat.generation_points[0].remaining, 8)

        # Bring the Prince back onto the guard's platform, keeping the encounter.
        scene.jump_to_room(12, 1, 390, 0, reset_guards=False)
        harness.tick(5)
        self.assertIs(combat.active_guards()[0], guard)
        self.assertTrue(guard.sword_drawn)
        self.assertEqual(guard.alert_mode, 3)

        # Break contact again while the guard is facing east with his sword out.
        scene.jump_to_room(12, 1, 65, 1, reset_guards=False)
        harness.tick(50)
        self.assertEqual((guard.state.action, guard.state.facing, guard.sword_drawn),
                         (166, 0, False))

    def test_room_13_birdhead_recognises_the_ledge_after_the_loose_floor_falls(self):
        with closing(Harness(13, peaceful=False)) as harness:
            scene = harness.scene
            combat = scene.combat
            west = combat.terrain.neighbor(12, 'left')
            scene.jump_to_room(west, 1, 478, 1)
            scene.game.caverns.loose.trigger(combat.terrain.tile(12, 5, 1), force=True)
            play(harness, MACROS['runR5'])
            harness.tick(30)
            self.assertEqual((scene.room_id, scene.terrain_motion.row), (12, 1))
            self.assertTrue(combat.player.alive)
            self.assertEqual(combat.terrain.tile(12, 5, 1).kind, 0)
            harness.tick(600)
            guard, = combat.active_guards()
            self.assertEqual((guard.room, guard.row, guard.life), (12, 1, 4))
            self.assertEqual((combat._supporting_column(guard), guard.state.action), (6, 166))
            self.assertFalse(guard.sword_drawn)
            self.assertEqual(combat.generation_points[0].remaining, 8)

    def room_13_return_jump(self, *, draw=False):
        harness = Harness(13, peaceful=False, draw=draw)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(12, 1, 400, 0)
        play(harness, MACROS['leapcatchL7'])
        harness.tick(25)
        self.assertEqual(scene.room_id, 28)
        play(harness, [(('R',), (), 9), ((), ('R',), 80)])
        self.assertEqual(scene.room_id, 12)
        self.assertEqual(scene.level_map.tile(12, 5, 1).kind, 0)
        guard, = scene.combat.active_guards()
        self.assertEqual(scene.combat.generation_points[0].remaining, 8)
        start_x = guard.state.target_x
        play(harness, [(('R',), (), 5), (('shift', 'up'), (), 3), ((), ('up',), 13)])
        self.assertTrue(scene.ledge_hanging)
        return harness, guard, start_x

    def test_room_13_guard_yields_before_the_catch_and_engages_after_the_pull_up(self):
        harness, guard, start_x = self.room_13_return_jump()
        scene = harness.scene
        self.assertGreater(guard.state.target_x, start_x)
        press(harness, 'R', False)
        harness.tick(18)
        self.assertFalse(scene.combat.opponent_to_fight())
        press(harness, 'up', True)
        harness.tick(2)
        press(harness, 'up', False)
        poses = set()
        for _ in range(32):
            harness.tick()
            if not scene.ledge_hanging:
                break
            poses.add(scene.action)
            self.assertFalse(scene.combat.opponent_to_fight())
        self.assertIn(149, poses)
        self.assertFalse(scene.ledge_hanging)
        self.assertEqual((scene.room_id, scene.terrain_motion.row, scene.combat.player.life),
                         (12, 1, 3))
        press(harness, 'shift', False)
        harness.tick(2)
        self.assertTrue(scene.combat.opponent_to_fight())
        press(harness, 'ctrl', True)
        harness.tick(4)
        self.assertTrue(scene.sword_drawn)
        self.assertEqual(scene.combat.player.life, 3)

    def test_room_13_ledge_repaint_preserves_the_overlapping_guards_feet(self):
        from unittest.mock import patch

        harness, guard, start_x = self.room_13_return_jump(draw=True)
        scene = harness.scene
        press(harness, 'R', False)
        harness.tick(12)
        composite_actor = scene.composite_actor

        def image_with(*kinds):
            def draw(frame, layer, row, bottom, state, *args, **kwargs):
                if state.actor_type not in kinds:
                    layer.putalpha(0)
                    return frame
                return composite_actor(frame, layer, row, bottom, state, *args, **kwargs)
            with patch.object(scene, 'composite_actor', draw):
                scene.render()
            return scene.screenshot_viewport.crop((start_x - 20, 219, start_x + 10, 233))

        for stage in ('hang', 'climb'):
            if stage == 'climb':
                press(harness, 'up', True)
                harness.tick(5)
                self.assertEqual(scene.sequence_state.source_sequence_id, 10)
            # Keep the guard above the hands for this drawing, independently
            # of the live retreat. Use the same pose for all four renders.
            guard.state.current_x = guard.state.target_x = start_x
            both, kid, bird, stone = (image_with(*kinds) for kinds in ((0, 2), (0,), (2,), ()))
            feet = [(x, y) for y in range(bird.height) for x in range(bird.width)
                    if bird.getpixel((x, y)) != stone.getpixel((x, y))
                    and kid.getpixel((x, y)) == stone.getpixel((x, y))]
            self.assertTrue(feet, stage)
            for pixel in feet:
                self.assertEqual(both.getpixel(pixel), bird.getpixel(pixel), (stage, pixel))

    def test_each_level_can_be_finished_from_a_fresh_load(self):
        for number, route in ROUTES.items():
            with self.subTest(level=number):
                reached, trace, harness = replay(number, route, draw=False)
                harness.close()
                self.assertTrue(reached, trace[-3:])

    def test_a_restored_search_copy_plays_on_as_a_fresh_load_does(self):
        # With opponents on, Combat.step reads the clock against the saved
        # last_guard_at: a copy restored later must bring its clock back.
        route = ['leapcatchL8', 'hopR', 'leapR14', 'leapR11']

        def run(detour):
            harness = Harness(10, peaceful=False)
            try:
                harness.number = 10
                settle(harness, 300)
                for name in route:
                    if detour:
                        saved = harness.save()
                        play(harness, MACROS['runR20'])
                        harness.restore(saved)
                    play(harness, MACROS[name])
                    settle(harness)
                guards = harness.scene.combat.active_guards()
                return harness.player(), [(guard.state.target_x, guard.state.action)
                                          for guard in guards]
            finally:
                harness.close()

        self.assertEqual(run(True), run(False))

    def test_level_13s_birdhead_wakes_to_steps_and_the_flame_survives_the_climb(self):
        # The peaceful route to the altar room, then opponents on: three
        # steps behind the birdhead wake it (no supplied waking), it kills
        # the Prince, the shadow brings the flame, and the armed opponent of
        # native room 13 bows. A catch used to clear mode 13 (the hang
        # control 6:18e0 clears it only when letting go, 6:1916), and that
        # opponent then killed the Prince with one stroke.
        route = ROUTES[13]
        index = route.index('altar')
        _reached, _trace, harness = replay(13, route[:index], draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.peaceful = False
        for name in ('stepL', 'stepL', 'stepL'):
            play(harness, MACROS[name])
        for _ in range(600):
            harness.tick()
            if scene.combat.player.alive and scene.game.caverns.altar == -1:
                break
        settle(harness)
        self.assertEqual(scene.game.caverns.altar, -1)
        self.assertEqual(scene.sequence_state.sequence_mode, 13)
        modes = []
        for name in route[index + 1:]:
            play(harness, MACROS[name])
            settle(harness)
            modes.append(scene.sequence_state.sequence_mode)
            if harness.goal() or not scene.combat.player.alive:
                break
        self.assertTrue(harness.goal(), harness.player())
        self.assertEqual(set(modes), {13})

    def test_level_10_is_finished_with_opponents_on(self):
        reached, trace, harness = replay(10, LEVEL_10_HOSTILE, draw=False, peaceful=False,
                                         life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertTrue(reached, trace[-3:])
        self.assertEqual(trace[-1][1:3], (19, 1))

    def test_level_11_is_finished_human_with_opponents_on(self):
        reached, trace, harness = replay(11, LEVEL_11_HOSTILE, draw=False, peaceful=False,
                                         life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertTrue(reached, trace[-3:])
        self.assertEqual(trace[-1][1:3], (24, 2))
        self.assertEqual(harness.scene.checkpoint.checkpoint.slot, 2)
        self.assertEqual(harness.scene.sequence_state.actor_type, 0)

    def test_level_11_hard_landing_uses_the_incoming_foot_to_start_the_rock(self):
        approach = LEVEL_11_HOSTILE.index('leapR8') + 2
        reached, trace, harness = replay(
            11, LEVEL_11_HOSTILE[:approach] + ['climb'], draw=False,
            peaceful=False, life=LEVEL_12_VIDEO_LIFE,
        )
        self.addCleanup(harness.close)
        self.assertFalse(reached)
        self.assertEqual(trace[-1][1:5], (32, 1, 1, 102))
        scene = harness.scene
        landings = []
        advance = scene.advance_animation

        def observe():
            advance()
            state, motion = scene.sequence_state, scene.terrain_motion
            if (motion.room, motion.row, state.action) == (28, 0, 108):
                plate = scene.level_map.tile(28, 4, 0)
                landings.append((state.target_x, plate.foreground,
                                 len(scene.game.caverns.rocks.bank)))

        scene.advance_animation = observe
        play(harness, MACROS['leapcatchR11'])
        self.assertEqual(landings, [(292, 0x204c, 1)])

    def test_level_10_hanging_cut_waits_two_updates_after_the_room_changes(self):
        harness = Harness(10, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(12, row=0, x=509, facing=1, redraw=False)
        scene.native_ledge = scene.ledge_hanging = True
        state, motion = scene.sequence_state, scene.terrain_motion
        state.animation_state = 2
        state.current_x = state.target_x = 536
        motion.temple_hanging_cut_delay = 2
        # After the cut up from room 14, the original shows two hang
        # poses in room 13 before the rightward cut at update 371.
        for pose, expected in ((91, (13, 536)), (90, (13, 536)), (89, (19, 26))):
            with self.subTest(pose=pose):
                state.action = pose
                scene.advance_terrain(536)
                self.assertEqual((motion.room + 1, state.target_x), expected)
                self.assertTrue(scene.ledge_hanging)
        self.assertEqual(motion.temple_hanging_cut_delay, 2)

    def test_level_10_wall_bump_displays_idle_before_the_next_wall_step(self):
        harness = Harness(10, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(7, row=2, x=110, facing=1, redraw=False)
        scene.start_sequence(47)
        state = scene.sequence_state
        for _ in range(3):
            scene.sequence_runtime.next_frame()
        self.assertEqual(state.action, 52)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 110
        press(harness, 'R', True)

        # Room 8, System 7 updates 187 and 188 after the first bump.
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (110, 15, 47))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (110, 121, 31))
        harness.tick(12)
        self.assertEqual((state.target_x, state.action), (119, 15))

    def test_level_10_failed_vertical_jump_chains_into_held_forward(self):
        harness = Harness(10, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(7, row=1, x=153, facing=1, redraw=False)
        scene.start_sequence(11)
        state = scene.sequence_state
        # The sequence link retains selection 0 after the failed catch.
        state.selected_sequence_id = 0
        for _ in range(5):
            scene.sequence_runtime.next_frame()
        self.assertEqual(state.action, 85)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 153
        press(harness, 'R', True)

        # Windows starts the run at its first ready update on the shelf.
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (156, 1, 1))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (157, 2, 1))

    def test_temple_wall_stop_displays_idle_before_the_next_request(self):
        # Native level 11: room 29 at 3554, room 1 at 103.
        # Native level 12: room 9 at 659, room 5 at 1237.
        cases = (
            (11, 29, 0, 244, 0, ('R',), (256, 45, 1)),
            (11, 1, 1, 109, 0, ('shift', 'L'), (107, 121, 0)),
            (12, 9, 0, 168, 0, ('ctrl',), (174, 207, 0)),
            (12, 5, 2, 448, 1, ('shift', 'up'), (448, 67, 1)),
        )
        for level, room, row, x, facing, keys, expected in cases:
            with self.subTest(level=level, room=room), closing(Harness(level, peaceful=False, draw=False)) as harness:
                scene = harness.scene
                scene.jump_to_room(room - 1, row=row, x=x, facing=facing, redraw=False)
                scene.start_sequence(47)
                state = scene.sequence_state
                for _ in range(3):
                    scene.sequence_runtime.next_frame()
                self.assertEqual(state.action, 52)
                scene.action = state.action
                scene.player_x = state.current_x = state.target_x = x
                for key in keys:
                    press(harness, key, True)

                harness.tick()
                self.assertEqual((state.target_x, state.action, state.facing, state.source_sequence_id),
                                 (x, 15, facing, 47))
                harness.tick()
                self.assertEqual((state.target_x, state.action, state.facing), expected)

    def test_level_11_wall_stop_displays_idle_after_a_held_jump_hits_the_wall(self):
        harness = Harness(11, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(19, row=2, x=93, facing=0, redraw=False)
        scene.start_sequence(47)
        state = scene.sequence_state
        for _ in range(3):
            scene.sequence_runtime.next_frame()
        self.assertEqual((state.action, state.animation_state), (52, 5))
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 93
        for key in ('shift', 'L', 'up'):
            press(harness, key, True)
        scene.jump_started_for_press = True
        scene.jump_repeat_armed = False

        # Native level 11 room 20, updates 4396 and 4397 after the impact.
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (93, 15, 47))
        press(harness, 'up', False)
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (92, 121, 32))

    def test_level_11_rock_in_the_gap_changes_the_wall_bump(self):
        harness = Harness(11, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(28, row=0, x=394, facing=1, redraw=False)
        caverns = scene.game.caverns
        caverns.loose.tiles[28, 7] = (0, 3)
        caverns.rocks.bank[:] = [[403, 116, 29, 0, -2, 6, 0, 459]]
        scene.start_sequence(201)
        state = scene.sequence_state
        state.selected_sequence_id = 43
        self.assertEqual(scene.sequence_runtime.next_frame().action, 7)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 394
        press(harness, 'R', True)

        # System 7 update 3574. The moving rock occupies the missing floor cell.
        harness.tick()
        self.assertEqual(caverns.rocks.bank[0][0], 401)
        self.assertEqual((state.target_x, state.current_y, state.action, state.source_sequence_id),
                         (385, 0, 50, 47))
        self.assertFalse(scene.terrain_motion.falling)

    def test_level_12_entry_displays_recovery_poses_before_the_next_request(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(12, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        harness.number = 12
        scene = harness.scene
        self.assertTrue(settle(harness, 300))
        for _ in range(60):
            if scene.sequence_state.action == 50:
                break
            harness.tick()
        self.assertEqual(scene.sequence_state.action, 50)

        frames = []
        advance = scene.advance_animation

        def observe():
            advance()
            state = scene.sequence_state
            frames.append((state.target_x, state.action, state.facing))

        scene.advance_animation = observe
        samples = ((2, 3), (0, 3), (2, 21), (0, 10), (1, 12), (5, 3), (1, 14),
                   (0, 11), (1, 3), (0, 13), (20, 35), (0, 16), (20, 35), (0, 17), (2, 2))
        play_tape(harness, [mask for mask, count in samples for _ in range(count)])
        # Native run brake in room 19, then the held jump and the turn in room 8.
        for update, expected in (
            (28, [(357, 7, 1), (357, 53, 1)]),
            (68, [(-6, 7, 0), (-6, 53, 0)]),
            (111, [(375, 15, 0), (348, 67, 0)]),
            (196, [(311, 45, 1), (311, 46, 1)]),
        ):
            with self.subTest(update=update):
                self.assertEqual(frames[update:update + 2], expected)

    def test_level_12_shift_release_does_not_run_on_the_cautious_step_handoff(self):
        harness = Harness(12, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(0, row=2, x=467, facing=0, redraw=False)
        scene.start_sequence(40)
        state = scene.sequence_state
        for _ in range(30):
            scene.sequence_runtime.next_frame()
            if state.action == 15:
                break
        self.assertEqual((state.action, state.source_sequence_id), (15, 40))
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 467
        scene.shift_held = True
        scene.held_directions[:] = [-1]
        scene.begin_waiting_controls(-1)
        scene.advance_animation_now = lambda: None

        # The keyboard sample following the room-1 cautious step releases both.
        press(harness, 'shift', False)
        press(harness, 'L', False)
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (467, 15, 40))

    def test_level_12_captures_the_destination_checkpoint_after_the_room_cut(self):
        crossing = LEVEL_12_VIDEO.index('runL11')
        reached, trace, harness = replay(12, LEVEL_12_VIDEO[:crossing], draw=False,
                                         peaceful=False, life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertFalse(reached)
        self.assertEqual(trace[-1][1:5], (5, 0, 2, 143))
        scene = harness.scene
        samples = []
        advance = scene.advance_animation

        def observe():
            advance()
            if scene.terrain_motion.room == 1:
                state, snapshot = scene.sequence_state, scene.checkpoint
                slot = snapshot.checkpoint.slot if snapshot is not None else None
                samples.append((state.target_x, state.action, slot))

        scene.advance_animation = observe
        play(harness, MACROS['runL11'])
        harness.tick(20)
        self.assertEqual(samples[:3], [(485, 55, None), (479, 56, None), (479, 49, 2)])

    def test_level_12_brake_chord_and_forward_jump_idle(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(12, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        harness.number = 12
        scene = harness.scene
        scene.jump_to_room(0, row=0, x=7, facing=1, redraw=False)
        scene.start_sequence(13)
        state = scene.sequence_state
        for _ in range(8):
            scene.sequence_runtime.next_frame()
        self.assertEqual(state.action, 52)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 7

        samples = []
        advance = scene.advance_animation

        def observe():
            advance()
            samples.append((state.target_x, state.action, state.source_sequence_id))

        scene.advance_animation = observe
        # Forward and Up arrive on update 2103 in room 1, then both release.
        play_tape(harness, [6] * 4 + [2] * 12 + [0] * 4)
        self.assertEqual(samples[0], (11, 16, 3))
        self.assertEqual(samples[-2:], [(172, 15, 3), (175, 1, 1)])

    def test_level_12_vertical_bump_keeps_the_linked_view_until_idle(self):
        harness = Harness(12, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(0, row=0, x=507, facing=1, redraw=False)
        scene.game.caverns.plates.foreground[2, 0] = 51
        scene.start_sequence(14)
        state = scene.sequence_state
        for _ in range(9):
            scene.sequence_runtime.next_frame()
        self.assertEqual(state.action, 75)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 507
        press(harness, 'shift', True)
        press(harness, 'up', True)

        # System 7 updates 2179–2182. The bump crosses on the cached bounds.
        frames = []
        for _ in range(4):
            harness.tick()
            frames.append((scene.room_id + 1, state.target_x, state.action))
        self.assertEqual(frames, [(3, -25, 50), (3, -25, 51), (3, -25, 52), (1, 485, 15)])

    def test_level_12_sword_draw_consumes_forward_through_ctrl_release(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(12, draw=False)
        self.addCleanup(harness.close)
        harness.number = 12
        scene = harness.scene
        scene.jump_to_room(13, row=2, x=303, facing=0, redraw=False)
        scene.combat.player.life = 6

        # Native room 14, updates 2854–2865. Ctrl draws and Left is
        # already consumed when it replaces Ctrl on the next sample.
        play_tape(harness, [32] + [1] * 11)
        state = scene.sequence_state
        bank = scene.armed_input_bank().remap(facing_right=False)
        self.assertEqual((bank.left, bank.modifier), (1, 0))
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (281, 171, 55))

    def test_level_12_cautious_step_displays_idle_before_starting_the_run(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(12, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        harness.number = 12
        scene = harness.scene
        scene.jump_to_room(2, row=0, x=29, facing=1, redraw=False)
        scene.start_sequence(40)
        state = scene.sequence_state
        for _ in range(16):
            scene.sequence_runtime.next_frame()
            if state.action == 132:
                break
        self.assertEqual(state.action, 132)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 29
        scene.begin_waiting_controls(0)

        # Native level 12 room 3, updates 2214 and 2215 on the earlier gate approach.
        play_tape(harness, [2])
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (29, 15, 40))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (32, 1, 1))

    def test_level_12_hard_landing_chains_into_horizontal_movement(self):
        from tools.replay_temple_human import play_tape

        for mask, expected in ((1, ((70, 45, 0, 5), (70, 46, 0, 5))),
                               (2, ((85, 1, 1, 1), (86, 2, 1, 1)))):
            with self.subTest(mask=mask), closing(Harness(12, draw=False)) as harness:
                harness.number = 12
                scene = harness.scene
                scene.jump_to_room(21, row=2, x=82, facing=1, redraw=False)
                scene.start_sequence(20)
                state = scene.sequence_state
                for _ in range(40):
                    scene.sequence_runtime.next_frame()
                    if state.action == 119:
                        break
                self.assertEqual(state.action, 119)
                scene.action = state.action
                scene.player_x = state.current_x = state.target_x = 82
                scene.begin_waiting_controls(1)

                play_tape(harness, [mask])
                self.assertEqual((state.target_x, state.action, state.facing, state.source_sequence_id),
                                 expected[0])
                harness.tick()
                self.assertEqual((state.target_x, state.action, state.facing, state.source_sequence_id),
                                 expected[1])

    def test_level_11_crouch_rise_displays_idle_before_a_cautious_step(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(11, draw=False)
        self.addCleanup(harness.close)
        harness.number = 11
        scene = harness.scene
        scene.jump_to_room(27, row=2, x=328, facing=1, redraw=False)
        scene.start_sequence(49)
        state = scene.sequence_state
        for _ in range(20):
            scene.sequence_runtime.next_frame()
            if state.action == 119:
                break
        self.assertEqual(state.action, 119)
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 328
        scene.begin_waiting_controls(1)

        # Native level 11 room 28, updates 3260 and 3261 after the crouch rise.
        play_tape(harness, [18])
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (328, 15, 49))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (328, 121, 44))

    def test_level_11_shift_consumed_on_the_climb_preserves_the_flask(self):
        from tools.replay_temple_human import play_tape
        from pop2.mac_input import DirectionalInput

        harness = Harness(11, draw=False)
        self.addCleanup(harness.close)
        harness.number = 11
        scene = harness.scene
        scene.combat.player.life, scene.combat.player.max_life = 6, 12
        scene.jump_to_room(24, row=1, x=444, facing=1, redraw=False)
        scene.shift_held = scene.up_held = True
        scene.directional_input = DirectionalInput(up=-1, modifier=1)
        scene.advance_animation_now = lambda: None
        state = scene.sequence_state

        # Level 11 room 25, update 2303. The held Shift word is positive
        # after the climb, and the fresh Up starts the short vertical jump.
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (444, 67, 14))
        self.assertIsNone(scene.game.caverns.potions.picking)

        harness.tick(15)
        press(harness, 'up', False)
        press(harness, 'shift', False)
        harness.tick(3)
        self.assertEqual((state.target_x, state.action), (460, 15))

        # Native 2322 gives the fresh Shift word priority over Right+Up.
        play_tape(harness, [22])
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (487, 107, 50))
        self.assertEqual(scene.game.caverns.potions.picking, (24, 19))

    def test_level_11_closer_plate_delays_guard_drawing_until_the_prince_passes(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(11, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        harness.number = 11
        scene = harness.scene
        scene.jump_to_room(25, row=1, x=485, facing=0, redraw=False)
        state = scene.sequence_state
        state.select(4)
        state.action = scene.action = 36
        state.cursor = 11
        state.animation_state = 1
        plates = scene.game.caverns.plates
        plates.foreground[25, 19] = 193
        plates.active[25, 19] = 0
        bird, = scene.combat.active_guards()

        # Native level 11 room 26, updates 2646–2648. The plate's new
        # press and the next step each inhibit drawing for one update.
        expected = ((473, 37, 353, 166, 77), (462, 38, 353, 166, 77),
                    (431, 39, 370, 158, 90))
        for sample in expected:
            play_tape(harness, [1])
            self.assertEqual((state.target_x, state.action, bird.state.target_x,
                              bird.state.action, bird.state.source_sequence_id), sample)
        self.assertEqual(scene.level_map.tile(25, 8, 1).foreground, 0x2049)

    def test_level_13_birdhead_holds_the_remote_gate_on_the_original_updates(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(13, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        harness.number = 13
        self.assertTrue(settle(harness, 300))
        scene = harness.scene
        # Native room 11 at update 1447, just before running away from
        # the pending generator. The gate is already counting down.
        scene.jump_to_room(10, row=1, x=489, facing=0, redraw=False)
        gate = (18, 11)
        plates = scene.game.caverns.plates
        plates.foreground[gate], plates.active[gate] = 228, 0

        play_tape(harness, [1] * 22)
        self.assertEqual(scene.sequence_state.target_x, 276)
        self.assertFalse(scene.combat.active_guards())
        self.assertEqual(plates.foreground[gate], 206)

        play_tape(harness, [1])
        bird, = scene.combat.active_guards()
        self.assertEqual((bird.state.target_x, bird.state.action), (561, 187))
        self.assertEqual(plates.foreground[gate], 237)

        play_tape(harness, [1] * 6)
        self.assertEqual((bird.state.target_x, bird.state.action), (504, 193))
        self.assertEqual(plates.foreground[gate], 237)
        play_tape(harness, [1])
        self.assertEqual(plates.foreground[gate], 236)

    def test_level_13_climbing_into_a_closing_gate_crouches_and_clears_the_edge(self):
        from tools.replay_temple_human import play_tape

        cases = (
            (31, ((98, 141, 50), (95, 107, 50), (89, 108, 50), (75, 109, 50))),
            (255, ((98, 141, 10),)),
        )
        for start_phase, expected in cases:
            with self.subTest(start_phase=start_phase), closing(Harness(13, draw=False)) as harness:
                harness.number = 13
                self.assertTrue(settle(harness, 300))
                scene = harness.scene
                scene.jump_to_room(18, row=2, x=121, facing=0, redraw=False)
                scene.native_ledge = scene.ledge_climbing = True
                state = scene.sequence_state
                state.select(10)
                state.cursor = 8
                state.action = scene.action = 140
                state.animation_state = 1
                plates = scene.game.caverns.plates
                plates.foreground[18, 11], plates.active[18, 11] = start_phase, 1

                # Native room 19, update 1569. The gate selects the crouch
                # on the landing frame and pushes 7 pixels west at pose 109.
                for sample in expected:
                    harness.tick()
                    self.assertEqual((state.target_x, state.action, state.source_sequence_id), sample)
                    self.assertEqual(scene.terrain_motion.row, 1)
                if start_phase == 31:
                    play_tape(harness, [20] * 11)
                    self.assertEqual((state.target_x, state.action, state.source_sequence_id), (68, 15, 49))
                    play_tape(harness, [20])
                    self.assertEqual((state.target_x, state.action, state.source_sequence_id), (68, 67, 14))

    def test_level_13_reinforcement_waits_until_the_running_birdheads_foot_clears(self):
        with closing(Harness(13, peaceful=False, draw=False)) as harness:
            harness.number = 13
            self.assertTrue(settle(harness, 300))
            scene = harness.scene
            scene.jump_to_room(31, row=1, x=460, facing=0, redraw=False)
            combat = scene.combat
            point, = combat.generation_points
            point.countdown = 0
            combat.world_frame = 1615
            combat.generate_opponents()
            runner, = combat.active_guards()

            # Native room 32, updates 1634–1637. At X 86, pose 197,
            # the actor's foot still blocks column 0 for one update.
            for x, pose, countdown, count in ((86, 197, 2, 1), (92, 198, 1, 1),
                                               (93, 199, 0, 1), (117, 192, 2, 2)):
                runner.state.target_x = runner.state.current_x = x
                runner.state.action = pose
                combat.world_frame += 1
                combat.generate_opponents()
                self.assertEqual((point.countdown, len(combat.active_guards())), (countdown, count))

    def test_temple_cautious_requests_at_step_and_vertical_jump_recovery(self):
        # Native level 11, update 115, and level 12, update 1260.
        cases = (
            (11, 1, 1, 80, 0, 37, 37, 132, 'up', ((80, 15, 0), (93, 67, 0))),
            (12, 5, 2, 461, 1, 11, 0, 85, 'L', ((449, 45, 0), (449, 46, 0))),
        )
        for level, room, row, x, facing, clip, selected, pose, key, expected in cases:
            with self.subTest(level=level, room=room), closing(Harness(level, peaceful=False, draw=False)) as harness:
                scene = harness.scene
                scene.jump_to_room(room - 1, row=row, x=x, facing=facing, redraw=False)
                scene.start_sequence(clip)
                state = scene.sequence_state
                state.selected_sequence_id = selected
                for _ in range(16):
                    scene.sequence_runtime.next_frame()
                    if state.action == pose:
                        break
                self.assertEqual(state.action, pose)
                scene.action = state.action
                scene.player_x = state.current_x = state.target_x = x
                press(harness, 'shift', True)
                if clip == 37:
                    scene.begin_waiting_controls(-1)
                press(harness, key, True)

                for sample in expected:
                    harness.tick()
                    self.assertEqual((state.target_x, state.action, state.facing), sample)

    def test_level_10_catch_decrements_the_grip_timer_on_pose_80(self):
        harness = Harness(10, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(12, row=0, x=336, facing=1, redraw=False)
        scene.advance_animation_now = lambda: None
        press(harness, 'shift', True)
        scene._begin_native_ledge(15)
        scene.action = scene.sequence_runtime.next_frame().action
        press(harness, 'up', True)
        self.assertEqual((scene.action, scene.ledge_grip_delay), (80, 12))

        # System 7 updates 317 and 328 from the first room-13 catch.
        harness.tick()
        self.assertEqual((scene.action, scene.ledge_grip_delay), (91, 11))
        harness.tick(10)
        self.assertEqual((scene.action, scene.ledge_grip_delay), (91, 1))
        harness.tick()
        self.assertEqual((scene.action, scene.ledge_grip_delay), (135, 0))

    def test_level_10_stair_approach_steps_at_the_first_ready_update(self):
        harness = Harness(10, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(18, row=1, x=443, facing=1, redraw=False)
        scene.start_sequence(20)
        state = scene.sequence_state
        for _ in range(34):
            scene.sequence_runtime.next_frame()
        self.assertEqual((state.action, state.source_sequence_id), (119, 20))
        scene.action = state.action
        scene.player_x = state.current_x = state.target_x = 443

        # The stair approach starts its wall step on the ready update.
        press(harness, 'R', True)
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (444, 121, 34))
        harness.tick(5)

        # Reverse during the step. The idle pose at 509 still faces right.
        press(harness, 'R', False)
        press(harness, 'L', True)
        harness.tick(3)
        self.assertEqual((state.target_x, state.action, state.facing), (462, 15, 1))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.facing), (450, 45, 0))

    def test_level_11_generated_birdhead_keeps_entry_landing_after_the_fall_link(self):
        harness = Harness(11, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(22, row=1, x=360, facing=0, redraw=False)
        guard = scene.combat.active_guards()[0]
        guard.sword_drawn = False
        guard.terrain_motion = TerrainMotion(22, 1, falling=True)
        state = guard.state
        # System 7 room 23, update 1649: SEQS 209 is playing, with
        # SEQS 186 still selected and Y 196, descending at 33.
        state.sequence_id, state.selected_sequence_id, state.cursor = 209, 186, 1
        state.action, state.animation_state, state.facing = 219, 4, 1
        state.current_x = state.target_x = 252
        state.current_y, state.horizontal_velocity, state.vertical_velocity = -30, 1, 33
        scene.combat._advance_guard_terrain(guard, 252)
        self.assertEqual((guard.room, guard.row, state.target_x, state.current_y,
                          state.action, state.source_sequence_id), (22, 1, 253, 0, 220, 187))
        self.assertTrue(guard.sword_drawn)
        guard.runtime.next_frame()
        self.assertEqual((state.target_x, state.action), (261, 221))

    def test_level_13_forward_jump_displays_idle_before_held_shift_up(self):
        harness = Harness(13, peaceful=False)
        self.addCleanup(harness.close)
        harness.number = 13
        scene = harness.scene
        self.assertTrue(settle(harness, 300))
        # Replay one Macintosh keyboard sample per world update. Key
        # callbacks still record their requests for the regular controller.
        scene.advance_animation_now = lambda: None
        play(harness, [
            (('L',), (), 8), ((), ('L',), 12),
            (('shift', 'up', 'R'), (), 3), ((), ('up',), 14),
            ((), ('R',), 4), (('up',), (), 3),
        ])
        state = scene.sequence_state
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (264, 33, 3))

        # System 7 updates 44–45, with Shift and Up still held.
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (262, 15, 3))
        harness.tick()
        self.assertEqual((state.target_x, state.action, state.source_sequence_id), (262, 67, 28))

    def test_level_13_displays_idle_before_held_cautious_step_and_jump(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(13, peaceful=False)
        self.addCleanup(harness.close)
        harness.number = 13
        self.assertTrue(settle(harness, 300))
        scene = harness.scene
        advance = scene.advance_animation
        samples = []

        def observe():
            advance()
            state = scene.sequence_state
            samples.append((scene.room_id + 1, state.target_x,
                            state.action, state.source_sequence_id))

        scene.advance_animation = observe
        # System 7 input from the level entry to the room-9 approach.
        runs = ((1, 8), (0, 12), (22, 3), (18, 14), (16, 4), (20, 24),
                (0, 3), (8, 6), (9, 8), (0, 11), (1, 14), (21, 3), (17, 12),
                (0, 18), (8, 20), (9, 122), (0, 25), (21, 3), (17, 14),
                (16, 4), (20, 12))
        play_tape(harness, [mask for mask, length in runs for _ in range(length)])

        self.assertEqual(samples[324:327], [
            (9, 494, 33, 3), (9, 496, 15, 3), (9, 494, 121, 40),
        ])
        self.assertEqual(samples[337:340], [
            (9, 458, 132, 40), (9, 458, 15, 40), (9, 458, 67, 14),
        ])

    def test_level_13_left_edge_draws_the_prince_at_the_native_negative_point(self):
        from tools.replay_temple_human import play_tape

        harness = Harness(13, peaceful=False, draw=True)
        self.addCleanup(harness.close)
        harness.number = 13
        self.assertTrue(settle(harness, 300))
        scene = harness.scene
        scene.present_viewport = lambda: None
        # The paired System 7 tape through 164 reaches X -1 before the
        # room-3 cut. The screenshot mask comes from that update's capture.
        runs = ((1, 8), (0, 12), (22, 3), (18, 14), (16, 4), (20, 24),
                (0, 3), (8, 6), (9, 8), (0, 11), (1, 14), (21, 3), (17, 12),
                (0, 18), (8, 20), (9, 5))
        play_tape(harness, [mask for mask, length in runs for _ in range(length)])
        self.assertEqual((scene.room_id, scene.player_x, scene.action), (2, -1, 109))
        self.assertEqual(scene.player_bounds(), (-2, 183, 35, 226))
        colors = {pixel[:3] for pixel in scene.player_sprite(109).getdata() if pixel[3]}
        crop = scene.screenshot_viewport.convert('RGB').crop((0, 110, 110, 249))
        mask = bytes(pixel in colors for pixel in crop.getdata())
        self.assertEqual(sum(mask), 904)
        self.assertEqual(hashlib.sha256(mask).hexdigest(),
                         'f3e3d6672938073ef769a7c502cfaf60c731d02dc27f9da5b114ad7941ac77d3')

    def test_level_13_is_finished_with_opponents_on(self):
        reached, trace, harness = replay(13, LEVEL_13_HOSTILE, draw=False, peaceful=False,
                                         life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertTrue(reached, trace[-3:])
        self.assertFalse(harness.scene.peaceful)
        self.assertEqual(harness.scene.game.caverns.altar, -1)

    def test_level_13_key_tape_can_continue_through_the_altar_revival(self):
        from pop2.temple_shadow import IMBUED_MODE
        from tools.replay_temple_human import play_tape

        harness = Harness(13, draw=False)
        self.addCleanup(harness.close)
        harness.number = 13
        scene = harness.scene
        scene.jump_to_room(3, row=1, x=393, facing=0, redraw=False)
        scene.combat.player.life = 0
        scene.terrain_motion.dead = True
        scene.sequence_state.select(213)
        scene.death.begin(1)

        play_tape(harness, [0] * 300, through_death=True)
        self.assertTrue(scene.combat.player.alive)
        self.assertEqual(scene.sequence_state.sequence_mode, IMBUED_MODE)

    def test_the_supplied_altar_death_keeps_opponents_on(self):
        # The fixture used to leave the scene peaceful, so a hostile replay
        # through it ran its second half without opponents.
        route = LEVEL_13_HOSTILE[:LEVEL_13_HOSTILE.index('wake')] + ['altar']
        _reached, trace, harness = replay(13, route, draw=False, peaceful=False, life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertEqual(trace[-1][0], 'altar')
        self.assertEqual(harness.scene.game.caverns.altar, -1)
        self.assertFalse(harness.scene.peaceful)

    def test_level_12s_loose_floors_hold_their_gates_open(self):
        _reached, trace, harness = replay(12, LEVEL_12_GATES, draw=False)
        self.addCleanup(harness.close)
        self.assertTrue(trace[-1][-1], trace[-3:])
        terrain, plates = harness.scene.level_map, harness.scene.game.caverns.plates
        for room, cell, link in ((3, 2, 103), (5, 0, 156), (2, 9, 154)):
            with self.subTest(room=room, cell=cell):
                self.assertEqual(plates.timers[link], 31)
                self.assertEqual(terrain.tile(room - 1, cell % 10, cell // 10).foreground & 255, 255)

    def test_level_12_running_jump_wall_bump_uses_pre_impact_bounds_for_room_cut(self):
        harness = Harness(12, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        # System 7 update 2156: pose 41 reaches exclusive right X 527.
        # Collide selects 46 at X 516. CutChar uses the earlier rectangle
        # and rebases that pose to X 6 in native room 3.
        for cut_enabled, room, x in ((True, 3, 6), (False, 1, 509)):
            with self.subTest(cut_enabled=cut_enabled):
                scene.jump_to_room(0, row=0, x=497, facing=1, redraw=False)
                scene.start_sequence(4)
                state, motion = scene.sequence_state, scene.terrain_motion
                state.action, state.animation_state, state.current_y = 41, 1, -26
                state.current_x = state.target_x = 527
                scene.physics.advance(
                    motion, scene.sequence_runtime, 497, scene.player_bounds(),
                    frame_record=scene.frames[41], bounds_for_state=scene.player_bounds,
                    collision_bounds_for_state=scene.player_collision_bounds,
                    old_bounds=(423, 21, 495, 100), cut_enabled=cut_enabled)
                self.assertEqual((motion.room + 1, state.target_x, state.current_y,
                                  state.action, state.source_sequence_id), (room, x, -7, 102, 46))

    def test_level_12_closing_gate_reacts_during_landing_recovery(self):
        harness = Harness(12, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        # System 7 update 2261: 4:6164 has two 0x00ff overlap words.
        # 4:619c returns clearance 10, so the response selects the
        # crouch and backs up by 15 without animating it until next tick.
        covering = (444, 161, 480, 226)
        short = (432, 161, 466, 226)
        # A previous body short of the gate still meets the new front
        # contact through ordinary Collide, before CheckGateForKid.
        # A leading pose whose anchor has cleared the gate keeps the
        # admitted passage even while its trailing pixels still overlap.
        for phase, x, pose, previous, expected in (
                (92, 473, 117, covering, (458, 117, 50)),
                (172, 473, 117, covering, (473, 117, 49)),
                (92, 473, 117, short, (444, 50, 47)),
                (92, 501, 114, (461, 177, 503, 226), (501, 114, 49))):
            with self.subTest(phase=phase, previous=previous, x=x):
                scene.jump_to_room(2, row=1, x=x, facing=1, redraw=False)
                scene.game.caverns.plates.foreground[2, 18] = phase
                scene.terrain_motion.gate_passages = ((2, 18),)
                scene.terrain_motion.gate_contact_bounds = (2, 1, short, short)
                scene.start_sequence(49)
                state = scene.sequence_state
                state.action, state.animation_state = pose, 1
                scene.advance_terrain(x, previous)
                self.assertEqual((state.target_x, state.action, state.source_sequence_id), expected)
                self.assertEqual(scene.combat.player.life, 3)

    def test_level_13_falling_jump_restarts_the_bump_when_it_meets_the_shaft_wall(self):
        harness = Harness(13, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        # System 7 room 16, update 424. The current pose 103 has reached
        # X 484 / Y 252 and Collide selects the new SEQS 45 pose 102.
        for mode, expected in ((0, (459, -89, 102, 45)), (13, (469, -94, 103, 18))):
            with self.subTest(mode=mode):
                scene.jump_to_room(15, row=2, x=472, facing=1, redraw=False)
                scene.start_sequence(18)
                state = scene.sequence_state
                state.sequence_mode, state.animation_state = mode, 3
                state.action, state.current_y = 102, -102
                previous = scene.player_collision_bounds()
                state.action, state.current_y = 103, -94
                state.current_x = state.target_x = 484
                state.horizontal_velocity = -2
                scene.terrain_motion.falling = True
                scene.advance_terrain(472, previous)
                self.assertEqual((state.target_x, state.current_y, state.action,
                                  state.source_sequence_id), expected)
                self.assertEqual(state.horizontal_velocity, -2 if mode == 0 else 0)

    def test_level_13_surviving_hard_landing_keeps_horizontal_velocity(self):
        harness = Harness(13, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        # The fall into room 16 at update 372 keeps -2 through HitFloor.
        scene.jump_to_room(15, row=1, x=359, facing=0, redraw=False)
        scene.start_sequence(12)
        state = scene.sequence_state
        state.action, state.animation_state, state.current_y = 106, 4, -12
        state.horizontal_velocity, state.vertical_velocity = -2, 52
        scene.terrain_motion.falling = True
        scene.advance_terrain(359, scene.player_collision_bounds())
        self.assertEqual((state.action, state.source_sequence_id), (108, 20))
        self.assertEqual((state.horizontal_velocity, state.vertical_velocity), (-2, 0))
        self.assertEqual(scene.combat.player.life, 2)

    def test_level_12s_genie_reopens_the_gate_behind_the_prince(self):
        shut = []

        def before_the_flask(harness, name, phase):
            if (name, phase) == ('crawlL', 'start'):
                shut.append(harness.scene.level_map.tile(17, 9, 1).foreground & 255)

        _reached, trace, harness = replay(12, LEVEL_12_GENIE, draw=False, log=before_the_flask)
        self.addCleanup(harness.close)
        self.assertEqual(shut, [0])
        self.assertIn((22, 24), harness.scene.game.caverns.potions.tiles)
        self.assertEqual(trace[-1][1:4], (18, 1, 9))
        self.assertTrue(trace[-1][-1], trace[-3:])

    def test_level_12s_flaming_sword_can_be_passed_as_in_the_video(self):
        # The video (02:33-02:36) lands where the port lands, crouched just
        # left of the resting sword, and the sword wakes about as late. The
        # player draws and advances east over it while it rises, so it ends
        # behind him and he runs on to room 12. Parrying it down is only the
        # port route's choice. As in the video, the awake sword follows him
        # across the cut (CutAllOpponents 6:4476, type 10 on the Kid's row,
        # 6:46a8); it was left in room 7 before.
        route = LEVEL_12_VIDEO[:LEVEL_12_VIDEO.index('swordduel')] + ['swordpass', 'runR20']
        _reached, trace, harness = replay(12, route, draw=False, peaceful=False, life=LEVEL_12_VIDEO_LIFE)
        self.addCleanup(harness.close)
        self.assertEqual(trace[-1][1:3], (12, 0), trace[-3:])
        self.assertTrue(trace[-1][-1])
        sword = next(guard for guards, _points in harness.scene.combat.room_encounters.values()
                     for guard in guards if guard.flame_sword is not None)
        self.assertEqual(sword.room + 1, 12)
        self.assertTrue(sword.flame_sword.native_alive)
        self.assertEqual(sword.life, sword.max_life - 1)

    def test_level_12_is_finished_along_the_macintosh_video_route(self):
        corpse = []

        def after_the_fight(harness, name, phase):
            if (name, phase) == ('strike', 'end'):
                guards = harness.scene.combat.room_encounters[8][0]
                corpse.extend((guard.alive, guard.row) for guard in guards)

        reached, trace, harness = replay(12, LEVEL_12_VIDEO, draw=False, peaceful=False,
                                         life=LEVEL_12_VIDEO_LIFE, log=after_the_fight)
        self.addCleanup(harness.close)
        self.assertTrue(reached, trace[-3:])
        self.assertEqual(trace[-1][1:3], (7, 2))
        # The guard lies dead on the lower floor, his body holding gate 5:2.
        self.assertEqual(corpse, [(False, 2)])
        terrain, plates = harness.scene.level_map, harness.scene.game.caverns.plates
        for room, cell, link in ((3, 2, 103), (5, 0, 156), (5, 2, 106), (2, 9, 154), (1, 3, 159)):
            with self.subTest(room=room, cell=cell):
                self.assertEqual(plates.timers[link], 31)
                self.assertEqual(terrain.tile(room - 1, cell % 10, cell // 10).foreground & 255, 255)

    def test_a_temple_blade_starts_and_cuts_like_a_ruins_scythe(self):
        # FrameAdv's environment 2 case (2:63e2-63f0) falls through to 5:57bc
        # and CheckScytheHit 5:588a; the blade is drawn by 10:0772.
        harness = Harness(10)
        self.addCleanup(harness.close)
        harness.number = 10
        settle(harness, 300)
        scene = harness.scene
        self.assertIn('scythes', scene.level_renderer.cavern_program)
        scene.jump_to_room(20, 0, 150, 1, redraw=False)
        press(harness, 'R', True)
        sounds = []
        for _ in range(40):
            harness.tick()
            sounds.extend(scene.sequence_state.sound_events)
            if not scene.combat.player.alive:
                break
        press(harness, 'R', False)
        self.assertEqual(scene.sequence_state.selected_sequence_id, CUT_SEQUENCE)
        self.assertEqual(scene.death.method, 5)
        self.assertIn(START_SOUND, sounds)
        self.assertIn(CUT_SOUND, sounds)
        self.assertEqual(scene.game.caverns.scythes.foreground[20, 5] & 0x40, 0x40)

    def test_a_key_can_run_a_frame_that_clears_the_control_bank(self):
        # A fresh Shift during SEQS 11 ran a frame whose wall bump cleared the
        # bank; the airborne handler then sampled None (AttributeError).
        _reached, _trace, harness = replay(13, ['climb', 'leapL5', 'tapR', 'jump', 'jump'], draw=False)
        self.addCleanup(harness.close)
        play(harness, MACROS['descendhangL'])

    def test_a_sword_death_at_the_altar_raises_the_shadow_and_it_opens_the_door(self):
        # The shadow's CheckPress (2:6602) on plate 4:12 opens door 32:12, the
        # level's only exit, and a sword kill leaves terrain_motion alive.
        harness = Harness(13)
        self.addCleanup(harness.close)
        harness.number = 13
        settle(harness, 300)
        scene = harness.scene
        scene.jump_to_room(3, 1, 470, 0, redraw=False)
        door = scene.level_map.tile(31, 2, 1)
        self.assertEqual((door.kind, door.foreground & 255), (17, 0))
        altar_death(harness)
        self.assertTrue(scene.combat.player.alive)
        self.assertEqual(scene.game.caverns.altar, -1)
        self.assertIsNone(scene.game.caverns.shadow)
        self.assertEqual(scene.level_map.tile(31, 2, 1).foreground & 255, 79)
