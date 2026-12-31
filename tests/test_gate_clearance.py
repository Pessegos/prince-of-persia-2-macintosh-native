"""Intentional port tolerances for rear contact with a cavern gate."""

import struct
from types import SimpleNamespace
import unittest

from pop2.sequence_runtime import SequenceRuntime, SequenceState
from pop2.terrain import LevelMap, RooftopPhysics, TerrainMotion


class GateClearanceTests(unittest.TestCase):
    def setUp(self):
        level = bytearray(0x49ca)
        struct.pack_into('>H', level, 0x2186, 3)
        struct.pack_into('>H', level, 0x2198, 1)
        for cell in range(30):
            struct.pack_into('>H', level, cell * 2, 1)
        struct.pack_into('>H', level, 15 * 2, 4)
        self.level = level
        self.physics = RooftopPhysics(LevelMap(level))
        self.record = SimpleNamespace(offset_x=0, aux=0)

    def contact(self, facing, overlap, *, sequence=13, phase=104, falling=False,
                y=0, sword=False, front=False, action=49):
        left, right = 295, 327
        on_right = bool(facing) != front
        edge = right - overlap if on_right else left + overlap
        body = ((edge, 155, edge + 24, 226) if on_right else
                (edge - 25, 155, edge - 1, 226))
        # Keep the settled footprint under the gate in this edge-only fixture.
        x = right - overlap + 15 if on_right else left + overlap - 15
        state = SequenceState(sequence, action=action, target_x=x,
                              facing=facing, level_kind=3, actor_type=0, current_y=y)
        motion = TerrainMotion(0, 1, falling=falling)
        struct.pack_into('>H', self.level, 0x780 + 15 * 4, 0x300 | phase)
        event = self.physics.check_gate(motion, SequenceRuntime({}, state), body, body,
                                        self.record, True, sword)
        return event, state

    def pose_contact(self, facing, clearance, *, action=56, sequence=13,
                     phase=104, falling=False, y=0, sword=False, front=False):
        left, right = 295, 327
        width, offset, reach = {
            7: (42, 8, 23), 11: (41, 7, 24), 14: (33, 7, 19),
            37: (60, 0, 47), 38: (31, -3, 28), 39: (50, -1, 38),
            53: (50, 6, 15), 54: (34, 5, 15), 55: (61, 8, 15), 56: (49, 6, 15),
            71: (30, 6, 16), 72: (36, 7, 16), 73: (39, 8, 16), 74: (37, 10, 16),
        }[action]
        x = right + reach + clearance if facing else left - reach - clearance
        if front:
            x = left - 1 if facing else right + 1
        start = x - (width - offset if facing else offset)
        body = (start, 155, start + width - 1, 226)
        state = SequenceState(sequence, action=action, target_x=x, facing=facing,
                              level_kind=3, actor_type=0, current_y=y)
        motion = TerrainMotion(0, 1, falling=falling)
        struct.pack_into('>H', self.level, 0x780 + 15 * 4, 0x300 | phase)
        event = self.physics.check_gate(motion, SequenceRuntime({}, state), body, body,
                                        self.record, True, sword)
        return event, state

    def test_forced_crouch_clears_the_interrupted_jump_height_only_on_contact(self):
        for facing in (0, 1):
            for sequence, action, y in ((3, 24, -7), (4, 42, -28), (28, 79, -11)):
                with self.subTest(facing=facing, sequence=sequence):
                    options = dict(sequence=sequence, action=action, y=y)
                    event, state = self.contact(facing, 12, phase=255, **options)
                    self.assertIsNone(event)
                    self.assertEqual((state.source_sequence_id, state.current_y), (sequence, y))
                    event, state = self.contact(facing, 12, phase=104, **options)
                    self.assertEqual((event.kind, state.source_sequence_id, state.current_y),
                                     ('gate', 50, 0))

    def test_gate_does_not_snap_a_fall_or_climb_to_the_floor(self):
        for sequence, action, falling in ((7, 102, True), (10, 141, False)):
            event, state = self.contact(0, 12, sequence=sequence, action=action, y=-33, falling=falling)
            self.assertEqual((event.kind, state.source_sequence_id, state.current_y), ('gate', 50, -33))

    def test_rejected_takeoff_only_undoes_a_retreat_across_the_rear_gate_edge(self):
        struct.pack_into('>H', self.level, 0x780 + 15 * 4, 0x300 | 44)
        for facing, edge, direction in ((1, 327, 1), (0, 295, -1)):
            for before, aligned, expected in ((16, -2, 16), (-1, -2, -2), (16, 4, 4)):
                with self.subTest(facing=facing, before=before, aligned=aligned):
                    x = edge + aligned * direction
                    body = (x - 52, 156, x - 1, 226) if facing else (x, 156, x + 51, 226)
                    state = SequenceState(4, action=34, target_x=x, facing=facing,
                                          level_kind=3, actor_type=0)
                    event = self.physics.check_gate(
                        TerrainMotion(0, 1), SequenceRuntime({}, state), body, body,
                        self.record, True, False, old_x=edge + before * direction)
                    self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))
                    self.assertEqual(state.target_x, edge + expected * direction)

    def test_running_jump_boot_needs_a_clear_upper_body_in_both_directions(self):
        for facing in (0, 1):
            for action in (37, 38, 39):
                for phase in (0, 44, 124):
                    with self.subTest(facing=facing, action=action, phase=phase):
                        args = dict(sequence=4, action=action, phase=phase)
                        self.assertIsNone(self.pose_contact(facing, 0, **args)[0])
                        event, state = self.pose_contact(facing, -1, **args)
                        self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))
            self.assertIsNotNone(self.contact(facing, 1, sequence=4, action=38, front=True)[0])
            for options in ({'falling': True}, {'y': -1}, {'sword': True}, {'sequence': 1}, {'sequence': 3}):
                args = dict(sequence=4, action=38, phase=124) | options
                self.assertIsNotNone(self.pose_contact(facing, 0, **args)[0])

    def test_vertical_jump_arm_swing_requires_clear_takeoff_in_both_directions(self):
        for facing in (0, 1):
            for sequence in (14, 28):
                for action in range(71, 75):
                    for phase in (0, 104):
                        with self.subTest(facing=facing, sequence=sequence, action=action, phase=phase):
                            args = dict(sequence=sequence, action=action, phase=phase)
                            event, state = self.pose_contact(facing, 0, **args)
                            self.assertIsNone(event)
                            self.assertEqual(state.target_x, 343 if facing else 279)
                            event, state = self.pose_contact(facing, -1, **args)
                            self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))

    def test_vertical_jump_exemption_stops_at_front_contact_and_other_actions(self):
        for facing in (0, 1):
            for options in ({'front': True}, {'falling': True}, {'sword': True}, {'y': -1},
                            {'sequence': 3}, {'sequence': 4}, {'sequence': 16}, {'sequence': 5}):
                with self.subTest(facing=facing, options=options):
                    args = dict(action=72, sequence=14) | options
                    event, _ = self.pose_contact(facing, 0, **args)
                    self.assertIsNotNone(event)

    def test_ordinary_running_and_settling_poses_keep_the_four_pixel_margin(self):
        for facing in (0, 1):
            for sequence in (1, 13, 200, 201, 202):
                for phase in (0, 64, 104):
                    for overlap in (1, 3, 4):
                        with self.subTest(facing=facing, sequence=sequence, phase=phase,
                                          overlap=overlap):
                            event, state = self.contact(facing, overlap, sequence=sequence, phase=phase)
                            self.assertIsNone(event)
                            self.assertEqual(state.source_sequence_id, sequence)
                            self.assertEqual(state.target_x,
                                             327 - overlap + 15 if facing else 295 + overlap - 15)

    def test_stride_requires_both_upper_body_and_supporting_foot_to_clear(self):
        for facing in (0, 1):
            for action in (7, 11, 14):
                for sequence in (1, 43, 200, 201, 202):
                    with self.subTest(facing=facing, action=action, sequence=sequence):
                        event, _ = self.pose_contact(facing, 0, action=action, sequence=sequence)
                        self.assertIsNone(event)
                        event, state = self.pose_contact(facing, -1, action=action, sequence=sequence)
                        self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))

    def test_high_gate_checks_the_head_and_supporting_foot_in_both_directions(self):
        for facing in (0, 1):
            for sequence in (1, 43):
                with self.subTest(facing=facing, sequence=sequence):
                    # Pose 14 extends 19 px at the back, 9 at the head.
                    # Phase 116 leaves exactly the lower 56 of 72 px clear.
                    args = dict(sequence=sequence, action=14, phase=116)
                    self.assertIsNone(self.pose_contact(facing, -10, **args)[0])
                    for options in ({'clearance': -11}, {'clearance': -10, 'phase': 115},
                                    {'clearance': -10, 'front': True},
                                    {'clearance': -1, 'action': 7}):
                        event, state = self.pose_contact(facing, **(args | options))
                        self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))

    def test_stride_clearance_is_limited_to_grounded_unarmed_running(self):
        for facing in (0, 1):
            for options in ({'sword': True}, {'falling': True}, {'y': -1}):
                event, _ = self.pose_contact(facing, 0, sequence=1, action=7, **options)
                self.assertIsNotNone(event)
            event, _ = self.pose_contact(facing, 0, sequence=4, action=7)
            self.assertIsNotNone(event)

    def test_run_stop_can_finish_only_if_the_settled_footprint_fits(self):
        for facing in (0, 1):
            for action in (53, 54, 55, 56):
                for phase in (0, 64, 104):
                    with self.subTest(facing=facing, action=action, phase=phase):
                        for clearance in (0, 8):
                            event, state = self.pose_contact(facing, clearance, action=action, phase=phase)
                            self.assertIsNone(event)
                            self.assertEqual(state.source_sequence_id, 13)
                        event, state = self.pose_contact(facing, -1, action=action, phase=phase)
                        self.assertIsNotNone(event)
                        self.assertEqual(state.source_sequence_id, 50)

    def test_stop_pose_numbers_do_not_extend_the_margin_for_other_sequences(self):
        for facing in (0, 1):
            for sequence in (1, 200, 201, 202, 5):
                event, _state = self.pose_contact(facing, 8, sequence=sequence)
                self.assertIsNotNone(event)

    def test_settled_clearance_does_not_exempt_sword_or_airborne_stop_poses(self):
        for facing in (0, 1):
            for options in ({'sword': True}, {'falling': True}, {'y': -1}):
                with self.subTest(facing=facing, options=options):
                    event, _state = self.pose_contact(facing, 8, **options)
                    self.assertIsNotNone(event)

    def test_deeper_rear_contact_and_front_contact_still_interrupt_the_run(self):
        for facing in (0, 1):
            for overlap, front in ((5, False), (16, False), (1, True), (4, True)):
                with self.subTest(facing=facing, overlap=overlap, front=front):
                    event, state = self.contact(facing, overlap, front=front)
                    self.assertEqual((event.kind, state.source_sequence_id), ('gate', 50))

    def test_tolerance_does_not_cover_idle_turn_jump_crouch_sword_or_airborne(self):
        for facing in (0, 1):
            for options in ({'sequence': 2}, {'sequence': 5}, {'sequence': 4},
                            {'sequence': 117}, {'sword': True}, {'falling': True}, {'y': -1}):
                with self.subTest(facing=facing, options=options):
                    event, _state = self.contact(facing, 3, **options)
                    self.assertIsNotNone(event)
