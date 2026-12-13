"""Terminal jump presentation must preserve stone occlusion and gameplay."""

from dataclasses import asdict, replace
import random
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import ImageChops, ImageDraw

from pop2.jump_descent import capture_jump_end, descent_drawing, wall_slip_drawing, wall_slip_sprite
from pop2.paths import ASSET_DIR
from pop2.sequence_runtime import SequenceState
from pop2.terrain import TerrainMotion, floor_y


class TerminalJumpPoseTests(unittest.TestCase):
    def test_slip_requires_a_jump_into_an_unsupported_stop_and_mirrors_without_moving_the_foot(self):
        motion = TerrainMotion(1, 2)
        frames = {pose: SimpleNamespace(offset_x=0, aux=2) for pose in (50, 51, 52)}
        for facing, direction in ((0, -1), (1, 1)):
            with self.subTest(facing=facing):
                incoming = SequenceState(4, action=44, actor_type=0, level_kind=3, facing=facing)
                jump = capture_jump_end(motion, incoming)
                stop = replace(incoming, sequence_id=47, action=50, target_x=279, current_x=279)
                floor = SimpleNamespace(supports=lambda *_: True)
                gap = SimpleNamespace(supports=lambda *_: False)
                self.assertIsNone(wall_slip_drawing(jump, None, motion, stop, floor, frames))
                self.assertIsNone(wall_slip_drawing(None, None, motion, stop, gap, frames))
                previous = None
                for pose, drawing, forward, drop in ((50, 37, 6, 4), (51, 37, 6, 4), (52, 55, -9, 9)):
                    state = replace(stop, action=pose)
                    drawn = wall_slip_drawing(jump, previous, motion, state, gap, frames)
                    self.assertEqual(drawn.action, drawing)
                    self.assertEqual((drawn.target_x, drawn.current_y), (279 + direction * forward, drop))
                    self.assertEqual(state, replace(stop, action=pose))
                    jump, previous = None, drawn
                self.assertIsNone(wall_slip_drawing(None, None, motion, replace(stop, action=52), gap, frames))

    def test_middle_gate_jump_only_draws_the_slip_after_a_bump(self):
        motion = TerrainMotion(1, 1)
        state = SequenceState(4, action=44, actor_type=0, level_kind=3)
        self.assertIsNone(capture_jump_end(motion, state, level_number=4))
        self.assertIsNone(capture_jump_end(replace(motion, room=6), state, level_number=5))
        jump = capture_jump_end(motion, state, level_number=5)
        self.assertIsNotNone(jump)
        fall = replace(state, sequence_id=21, action=102)
        self.assertIsNone(descent_drawing(jump, replace(motion, row=2, falling=True), fall))

    def test_only_the_first_fall_after_the_backward_tip_keeps_the_reach(self):
        motion = TerrainMotion(1, 3, falling=True)
        tip = SequenceState(47, action=55, actor_type=0, level_kind=3)
        fall = replace(tip, sequence_id=7, action=102, current_y=-101, target_x=259, current_x=259)
        before = asdict(fall), asdict(motion)
        drawn = descent_drawing(None, motion, fall, tip)
        self.assertEqual(drawn, replace(fall, current_y=-107))
        self.assertEqual((asdict(fall), asdict(motion)), before)
        for previous in (None, replace(tip, action=37), replace(tip, sequence_id=1), drawn):
            self.assertIsNone(descent_drawing(None, motion, fall, previous))
        self.assertIsNone(descent_drawing(None, motion, replace(fall, action=103), tip))
        self.assertIsNone(descent_drawing(None, motion, replace(fall, sequence_id=21), tip))
        self.assertIsNone(descent_drawing(None, replace(motion, dead=True), fall, tip))

    def test_pre_alignment_pose_is_rebased_for_drawing_without_moving_the_actor(self):
        state = SequenceState(4, action=44, actor_type=0, level_kind=3,
                              target_x=202, current_x=202, animation_state=1)
        motion = TerrainMotion(18, 2)
        previous = capture_jump_end(motion, state)
        state.target_x, state.current_y, state.action = 217, -100, 102
        state.select(21)
        motion.row, motion.falling = 3, True
        before = asdict(state), asdict(motion)
        drawn = descent_drawing(previous, motion, state)
        self.assertEqual((drawn.action, drawn.target_x, drawn.current_y), (44, 202, -120))
        self.assertEqual(floor_y(motion.row) + drawn.current_y, floor_y(2))
        self.assertEqual((asdict(state), asdict(motion)), before)
        self.assertIsNone(descent_drawing(previous, motion, replace(state, action=103)))
        self.assertIsNone(descent_drawing(previous, replace(motion, room=21), state))
        self.assertIsNone(descent_drawing(previous, replace(motion, falling=False), state))

    def test_ordinary_jumps_other_falls_enemies_and_ruins_keep_their_drawing(self):
        state = SequenceState(4, action=44, actor_type=0, level_kind=3)
        motion = TerrainMotion(18, 2)
        for changes in ({'actor_type': 2}, {'level_kind': 4}, {'action': 43}, {'sequence_id': 1}):
            with self.subTest(changes=changes):
                self.assertIsNone(capture_jump_end(motion, replace(state, **changes)))
        self.assertIsNone(capture_jump_end(replace(motion, row=1), state))
        self.assertIsNone(capture_jump_end(replace(motion, dead=True), state))


@unittest.skipUnless((ASSET_DIR / 'caverns_entry.json').is_file(), 'Imported caverns required')
class TerminalJumpSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)

    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def test_slip_drawings_leave_no_detached_pixels_from_the_source_limbs(self):
        s = self.scene
        with patch.object(s, 'render'):
            s.load_level(4)
        for pose in (50, 51, 52, 102):
            with self.subTest(pose=pose):
                mask = wall_slip_sprite(pose, s.player_sprite).getchannel('A')
                # Erase the connected silhouette starting at the waist.
                ImageDraw.floodfill(mask, (mask.width // 2, mask.height // 2), 0)
                self.assertIsNone(mask.getbbox())

    def test_room19_terminal_pose_preserves_the_wall_pixels_and_the_native_motion(self):
        s, traces, images = self.scene, [], []
        draw = s.render
        for improved in (False, True):
            random.seed(491)
            trace = []
            with patch.object(s, 'render'), patch.object(s, 'advance_audio'):
                s.load_level(3)
                s.jump_to_room(16, 2, 440, 1)
                s.horizontal_key(SimpleNamespace(keysym='Right', state=0), 1, True)
                self.tick(2)
                s.up_key(SimpleNamespace(keysym='Up', state=0))
                for _ in range(38):
                    self.tick()
                    state, motion = s.sequence_state, s.terrain_motion
                    if state.action == 102 and motion.room == 18:
                        self.assertIsNotNone(s.jump_descent_frame)
                        self.assertEqual(s.jump_descent_frame.action, 44)
                        if improved:
                            draw()
                        else:
                            with patch.object(s, 'jump_descent_frame', None):
                                draw()
                        images.append(s.screenshot_viewport.crop((1, 0, 511, 365)).convert('RGB'))
                        wall = s.foreground.getchannel('A').copy()
                    elif state.action == 103 and motion.room == 18:
                        self.assertIsNone(s.jump_descent_frame)
                    trace.append((asdict(state), asdict(motion), s.combat.player.life))
            traces.append(trace)
        self.assertEqual(traces[0], traces[1])
        self.assertEqual(len(images), 2)
        difference = ImageChops.difference(*images).convert('L')
        self.assertIsNotNone(difference.getbbox())
        # The rejected experiment removed the stone mask. Even one changed
        # opaque wall pixel fails this regression; the sprite stays behind it.
        self.assertIsNone(ImageChops.multiply(difference, wall).getbbox())
        self.assertGreater(sum(difference.histogram()[1:]), 30)
        self.assertEqual(s.room_id, 21)
        self.assertEqual(s.combat.player.life, 2)  # Unchanged unassisted fall damage.

    def test_dev_warp_and_level_reload_clear_the_ephemeral_drawing_pose(self):
        s = self.scene
        with patch.object(s, 'render'):
            s.jump_descent_frame = object()
            s.load_level(3)
            self.assertIsNone(s.jump_descent_frame)
            s.jump_descent_frame = object()
            s.jump_to_room(18, 2, 80, 1)
            self.assertIsNone(s.jump_descent_frame)
