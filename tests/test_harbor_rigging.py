"""The departure wind is optional, in ship coordinates, behind the actors."""

import unittest

import numpy
from PIL import Image

from pop2.harbor import Harbor
from pop2.harbor_rigging import ShipRigging
from pop2.paths import ASSET_DIR


@unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in ('Rooftops.rsrc', 'Prince.rsrc')),
                     'Imported rooftop resources required')
class ShipRiggingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from pop2.render_opening import rooftop_scene_data

        _, shapes, pieces = rooftop_scene_data()
        cls.ship = shapes[3622]
        cls.rig = ShipRigging(cls.ship)
        cls.top = 125 + pieces[48][3] - cls.ship.height

    def test_spar_knots_and_rail_hold_while_the_hem_moves(self):
        self.assertEqual(self.top, 0)
        rig = self.rig
        rest = rig.rest
        self.assertTrue(numpy.array_equal(rig.pose(0), rest))
        self.assertFalse(numpy.array_equal(rig.pose(6)[:27], rest[:27]))
        self.assertFalse(numpy.array_equal(rig.pose(10)[32:51, 66:84], rest[32:51, 66:84]))
        self.assertFalse(numpy.array_equal(rig.pose(6)[76:], rest[76:]))
        self.assertTrue(numpy.array_equal(rig.pose(3)[rig.loop], rest[rig.loop]))
        self.assertFalse(numpy.array_equal(rig.pose(12)[rig.loop], rest[rig.loop]))
        for step in range(44):
            pose = rig.pose(step)
            for box in (numpy.s_[27:35, :64], numpy.s_[35:44, 58:64],
                        numpy.s_[49:56, 84:], numpy.s_[116:, :]):
                self.assertTrue(numpy.array_equal(pose[box], rest[box]), (step, box))
            # The loop stays connected right across its narrowest part.
            for x in range(63, 85):
                left = pose[44:60, x, 3] != 0
                right = pose[44:60, x + 1, 3] != 0
                self.assertTrue((left & right).any(), (step, x))
        self.assertTrue(numpy.array_equal(numpy.asarray(self.ship)[:117, :88], rest))

    def test_the_lashed_canvas_only_moves_at_the_hem_and_the_loop_never_overshoots(self):
        rig = self.rig
        rest = rig.rest
        y, x = rig.loop
        changed = numpy.zeros(rest.shape[:2], dtype=bool)
        allowed = changed.copy()
        for xs, hem, _ in rig.canvas:
            allowed[hem - numpy.arange(4)[:, None], xs] = True
        allowed[y, x] = True
        allowed[y - 1, x] = True
        for step in range(44):
            pose = rig.pose(step)
            moved = numpy.any(pose != rest, axis=2)
            self.assertFalse((moved[:76] & ~allowed[:76]).any(), step)
            changed |= moved
            for xs, hem, _ in rig.canvas:
                self.assertTrue(pose[hem - 1, xs, 3].all(), step)
            # The bottom of each strand can lift once, never droop
            # below its original point or rise by a second pixel.
            for col in numpy.unique(x):
                low = y[x == col].max()
                self.assertTrue(pose[low - 1, col, 3], (step, col))
                self.assertFalse(pose[low + 1, col, 3], (step, col))
        self.assertTrue(changed[y, x].any())
        for xs, hem, _ in rig.canvas:
            self.assertTrue(changed[hem, xs].any())

    def test_against_moving_sky_and_off_the_left_edge(self):
        from pop2.render_opening import build_opening_room, draw_harbor
        from pop2.rooftop_ambience import painted

        art = build_opening_room(room_id=18).flattened()
        sky = numpy.asarray(art.convert('RGB'))
        for step in range(56):
            frame = draw_harbor(art, 18, Harbor(ship_frame=step))
            part = self.rig.pixels(frame, sky, step)
            if step >= 44:
                self.assertIsNone(part)
                continue
            # Independent full sprite composition catches trails and
            # screen vs ship coordinate mixups as the cloth leaves view.
            width = 88 - 2 * step
            expected = art.crop((0, 0, width, 117))
            expected.alpha_composite(Image.fromarray(self.rig.pose(step)), (-2 * step, 0))
            actual = painted(frame, [] if part is None else [part])
            self.assertEqual(actual.crop((0, 0, width, 117)).tobytes(), expected.tobytes(), step)

    def test_switching_off_returns_the_original_and_redraw_is_stable(self):
        from pop2.level_data import LevelDefinition
        from pop2.level_rendering import LevelRenderer
        from pop2.render_opening import load_resource_file

        renderer = LevelRenderer(LevelDefinition.read(load_resource_file('Prince.rsrc'), 1), preload_room=False)
        art = renderer.room(18)
        ship = Harbor(ship_frame=8)

        def shoot(enabled):
            frame = renderer.animated_layer(art.background.copy(), 18, ship)
            frame = Image.alpha_composite(frame, art.foreground)
            if enabled:
                frame = renderer.ambient_layer(frame, 18)
            return frame.crop((0, 0, 90, 117)).tobytes()

        original = shoot(False)
        posed = shoot(True)
        self.assertNotEqual(original, posed)
        self.assertEqual(posed, shoot(True))
        self.assertEqual(original, shoot(False))
