"""Level 14 room 3: Jaffar copies fight, leave flasks and shimmer away."""

import random
import unittest

from PIL import Image

from pop2.paths import ASSET_DIR
from pop2.potions import potion_kind
from pop2.render_opening import ROOM_ORIGIN_X


INSTALLED = all((ASSET_DIR / name).is_file() for name in (
    'Final.rsrc', 'final_level14.json'))


class RoomThreeDraws(random.Random):
    potion_roll = 2

    def randrange(self, start, stop=None, step=1):
        if stop is None and start == 3:
            return self.potion_roll
        if stop is None and start == 27:
            return 10  # TriggerFlask starts the new flask at phase 11.
        return super().randrange(start, stop, step)


@unittest.skipUnless(INSTALLED, 'Imported Macintosh final level required')
class RoomThreeCopyTests(unittest.TestCase):
    def setUp(self):
        from tools.audit_temple_routes import Harness

        self.harness = Harness(14, peaceful=False, draw=True)
        self.scene = self.harness.scene
        self.scene.render = lambda: None
        self.combat = self.scene.combat
        self.combat.rng = RoomThreeDraws(4)
        # Native room 3; the copy is born on row 1 while the Prince is on 2.
        self.scene.jump_to_room(2, row=2, x=60, facing=1, redraw=False)

    def tearDown(self):
        self.harness.close()

    def test_a_copy_appears_on_the_other_row_with_its_shimmer(self):
        self.harness.tick()
        copy, = self.combat.guards
        self.assertEqual((copy.row, copy.guard_record.cell, copy.life, copy.skill,
                          copy.state.facing), (1, 14, 5, 5, 1))
        self.assertEqual(self.combat.visible_guards()[0].state.actor_type, 2)
        self.assertEqual(copy.state.action, 230)
        self.harness.tick(2)
        self.assertEqual(copy.state.action, 232)
        self.assertIsNone(self.scene.guard_art.body(copy.state, copy.palette_variant))
        self.harness.real_render()
        self.assertEqual(self.scene.native_viewport.getpixel((ROOM_ORIGIN_X + 197, 153)),
                         (48, 7, 7, 255))
        self.harness.tick(3)
        self.assertEqual(copy.state.action, 235)
        self.assertIsNotNone(self.scene.guard_art.body(copy.state, copy.palette_variant))
        self.harness.real_render()
        self.assertEqual(self.scene.native_viewport.getpixel((ROOM_ORIGIN_X + 183, 137)),
                         (48, 7, 7, 255))

    def test_a_copy_on_the_princes_row_draws_and_fights(self):
        # The copies are ordinary type-2 guards (AutoCtrl 6:4f04 -> 6:4f60);
        # they were frozen in their sequence before.
        self.harness.tick(13)
        copy, = self.combat.guards
        self.scene.jump_to_room(2, row=1, x=330, facing=0, reset_guards=False, redraw=False)
        player = self.combat.player
        player.life = player.max_life = 12
        self.harness.tick(30)
        self.assertTrue(copy.sword_drawn)
        self.assertGreater(copy.alert_mode, 0)
        self.assertLess(player.life, 12)

    def test_a_dead_copy_leaves_a_flask_then_shimmers_away(self):
        self.harness.tick(13)
        copy, = self.combat.guards
        scene, potions = self.scene, self.scene.game.caverns.potions
        copy.life = 0
        self.harness.tick(10)
        # ALIVE 6 (9:00e2): tile 10 on the copy's cell, kind 2 in bits 5-7.
        column = self.combat._supporting_column(copy)
        tile = scene.level_map.tile(2, column, 1)
        self.assertEqual((tile.kind, potion_kind(tile.foreground)), (10, 2))
        self.assertEqual(potions.tiles[2, 10 + column], (10, 0x4040))
        self.assertIn((2, 10 + column), potions.phases)
        blank = Image.new('RGBA', (510, 365))
        drawn = scene.level_renderer.animated_layer(blank.copy(), 2, None, front=True,
                                                    caverns=scene.game.caverns)
        box = drawn.getbbox()
        self.assertIsNotNone(box)
        self.assertTrue(column * 51 + 20 <= box[0] <= column * 51 + 40 and box[3] <= 231)
        # PlayerCtrl counts 0..6 over seven calls; 9:00e2 then goes on.
        self.assertEqual(copy.final_alive, 10)
        # 9:019c: at ALIVE 96 the body takes SEQS 239 (sound 243); its -17
        # removes the record from the room-3 bank.
        self.harness.tick(86)
        self.assertNotEqual(copy.state.selected_sequence_id, 239)
        self.harness.tick(1)
        self.assertEqual(copy.state.selected_sequence_id, 239)
        self.assertIn(copy, self.combat.guards)
        self.harness.tick(7)
        self.assertEqual(copy.state.action, 249)
        self.assertIsNone(scene.guard_art.body(copy.state, copy.palette_variant))
        self.harness.real_render()
        pixel = (ROOM_ORIGIN_X + 202, 169)
        self.assertEqual(scene.native_viewport.getpixel(pixel), (48, 7, 7, 255))
        self.harness.tick(6)
        self.assertNotIn(copy, self.combat.guards)
        # FinlCheckGenOpp brings another copy on the removal frame.
        self.assertEqual(len(self.combat.guards), 1)
        self.assertIsNot(self.combat.guards[0], copy)
        self.assertEqual(self.combat.guards[0].state.action, 230)
        self.harness.real_render()
        self.assertNotEqual(scene.native_viewport.getpixel(pixel), (48, 7, 7, 255))
        # The flask stays where the copy fell.
        self.assertEqual(scene.level_map.tile(2, column, 1).kind, 10)

    def test_room_three_counts_its_spider_and_flasks_as_animated_objects(self):
        # a5-0x43e6: room 3's kind-40 spider is one trob, each flask
        # another, so a fourth flask is refused (9:011e) after three drops.
        potions = self.scene.game.caverns.potions
        self.assertEqual(self.combat._final_room_objects(2), 1)
        for cell in (13, 15, 17):
            potions.tiles[2, cell] = 10, 0x4020
        self.assertEqual(self.combat._final_room_objects(2), 4)

    def test_a_dropped_flask_starts_at_its_rolled_phase_and_bubbles(self):
        self.harness.tick(13)
        copy, = self.combat.guards
        scene = self.scene
        potions = scene.game.caverns.potions
        copy.life = 0
        column = self.combat._supporting_column(copy)
        self.harness.tick(6)
        self.assertEqual(scene.level_map.tile(2, column, 1).kind, 1)
        phases = []
        images = []
        for _ in range(28):
            self.harness.tick()
            phases.append(potions.phases[2, 10 + column] & 31)
            layer = Image.new('RGBA', (510, 365))
            images.append(scene.level_renderer.animated_layer(
                layer, 2, None, front=True, caverns=scene.game.caverns).getbbox())
        self.assertEqual(phases, [*range(11, 28), *range(11)])
        # This upper-ledge flask is behind the rock. Only the rising
        # bubbles clear it, in both halves of the cycle.
        self.assertIsNone(images[0])
        self.assertIsNone(images[13])
        for bubbles in (images[3:13], images[17:27]):
            self.assertTrue(all(box is not None for box in bubbles))
            self.assertGreater(len(set(bubbles)), 1)

    def drink_dropped_flask(self, roll, life, maximum, *, shadow=False):
        self.harness.tick(13)
        copy, = self.combat.guards
        scene = self.scene
        self.combat.rng.potion_roll = roll
        copy.life = 0
        self.harness.tick(10)
        column = self.combat._supporting_column(copy)
        tile = scene.level_map.tile(2, column, 1)
        self.assertEqual((tile.kind, potion_kind(tile.foreground)), (10, roll))
        scene.jump_to_room(2, row=1, x=column * 51 + 35, facing=0, reset_guards=False,
                           redraw=False)
        player = self.combat.player
        player.life, player.max_life = life, maximum
        if shadow:
            from tests.test_final_magic import ShadowSceneTests

            ShadowSceneTests.turn(self, 8)
            self.harness.tick(8)
            self.assertEqual(scene.sequence_state.actor_type, 1)
            self.assertEqual((player.life, player.max_life), (life - 8, maximum - 8))
        scene.shift_held = True
        self.harness.tick(28)
        self.assertEqual(scene.level_map.tile(2, column, 1).kind, 1)
        self.assertFalse(scene.game.caverns.potions.effect_pending)
        return player.life, player.max_life

    def test_a_small_drop_heals_one_point_at_maximum_capacity(self):
        self.assertEqual(self.drink_dropped_flask(1, 5, 12), (6, 12))

    def test_a_mega_drop_refills_health_at_maximum_capacity(self):
        self.assertEqual(self.drink_dropped_flask(2, 5, 12), (12, 12))

    def test_a_mega_drop_raises_capacity_and_refills_health(self):
        self.assertEqual(self.drink_dropped_flask(2, 5, 10), (11, 11))

    def test_shadow_drinks_the_mega_drop_without_a_health_effect(self):
        self.assertEqual(self.drink_dropped_flask(2, 11, 12, shadow=True), (3, 4))

    def test_shadow_drinks_the_small_drop_and_heals_one_point(self):
        self.assertEqual(self.drink_dropped_flask(1, 11, 12, shadow=True), (4, 4))


if __name__ == '__main__':
    unittest.main()
