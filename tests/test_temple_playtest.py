"""The user's temple playtest reports of 2026-11-06, in the real hidden scene."""

import os
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageChops

from pop2.audio import AudioEngine
from pop2.combat import guard_frame_index, select_sequence
from pop2.coordinates import column_left
from pop2.loose_floors import FallingFloor, floor_hits_body, floor_hits_record
from pop2.opponent_records import GuardRoomRecord, corpse_sequence, is_dead_pose
from pop2.paths import ASSET_DIR
from pop2.terrain import TerrainMotion, floor_contact_x, floor_y
from pop2.wall_spikes import WallSpikes
from tests.test_audio import TimedPlayback
from tools.audit_temple_routes import Harness, press

TEMPLE_INSTALLED = all((ASSET_DIR / name).is_file()
                       for name in ('temple_level10.json', 'Temple.rsrc', 'Birdhead.rsrc'))


class TempleSpikeDrawingTests(unittest.TestCase):
    def commands(self, value, **options):
        terrain = SimpleNamespace(neighbor=lambda _room, _side: None)
        spikes = WallSpikes(foreground={(13, 22): value})
        return list(spikes.drawing_commands(terrain, 13, **options))

    def test_the_temple_binds_its_own_banks_and_origin(self):
        # 10:1296 and TriggerSpikes 5:40d6-411e. Before, the temple drew the
        # caverns' SHAP 3575 (a scenery piece) at the caverns' origin.
        self.assertEqual(self.commands(2, temple=True),
                         [['back', 3608, 2 * 51 + 66 + 5, 2 * 120 + 105 - 13, 16]])
        self.assertEqual(self.commands(2, front=True, temple=True),
                         [['front', 3614, 2 * 51 + 66 - 1, 2 * 120 + 105 - 2, 16]])

    def test_the_caverns_keep_theirs(self):
        self.assertEqual(self.commands(2), [['back', 3573, 2 * 51 + 63 + 12, 2 * 120 + 106 - 14, 16]])

    def test_a_retracted_trap_draws_nothing_in_either(self):
        self.assertEqual(self.commands(0, temple=True), [])


class CorpseSequenceTests(unittest.TestCase):
    def test_birdheads_have_four_flat_corpses_by_slot(self):
        # 4:00ac with set 7: base 191, modulo five; slot 0 stays on pose 185.
        self.assertEqual([corpse_sequence(7, 2, slot) for slot in range(6)],
                         [None, 191, 192, 193, 194, None])

    def test_ordinary_guards_keep_slot_parity(self):
        self.assertEqual([corpse_sequence(0, 1, slot) for slot in range(3)], [None, 195, None])

    def test_no_variant_on_level_kind_six_or_other_sets(self):
        self.assertIsNone(corpse_sequence(0, 6, 1))
        self.assertIsNone(corpse_sequence(2, 3, 1))

    def test_a_reloaded_birdhead_corpse_stays_dead(self):
        for pose in range(252, 256):
            self.assertTrue(is_dead_pose(2, 7, pose))

    def test_dead_poses_of_type_two_follow_the_opponent_set(self):
        # IsDeadPos 4:4846-4896: set 0 adds 228 to 185; any other set adds
        # 248 and 251-256 instead. The port used one list for every set, so
        # a temple record in pose 228 reloaded dead and one in 248, 251 or
        # 256 reloaded alive.
        for pose in (185, 228, 248, 251, 256):
            with self.subTest(pose=pose):
                self.assertEqual(is_dead_pose(2, 0, pose), pose in (185, 228))
                self.assertEqual(is_dead_pose(2, 7, pose), pose != 228)
        self.assertTrue(is_dead_pose(6, 0, 185))
        self.assertFalse(is_dead_pose(6, 0, 228))


class RecordContactTests(unittest.TestCase):
    def test_temple_body_contact_does_not_depend_on_the_advancing_foot(self):
        block = FallingFloor(12, 5, 1, 186, 48)
        motion = SimpleNamespace(room=12, row=1)
        self.assertTrue(floor_hits_body(block, motion, (300, 169, 325, 226)))
        self.assertFalse(floor_hits_body(block, motion, (342, 169, 365, 226)))
        self.assertFalse(floor_hits_body(block, motion, (300, 169, 325, 226), alive=False))
        self.assertFalse(floor_hits_body(block, SimpleNamespace(room=13, row=1), (300, 169, 325, 226)))
        self.assertFalse(floor_hits_body(block, SimpleNamespace(room=12, row=0), (300, 49, 325, 106)))

    def test_contact_needs_the_column_and_a_crossing_of_the_head(self):
        floor = 226  # floor_y(1)
        hit = FallingFloor(12, 5, 1, floor - 56, 8)
        self.assertTrue(floor_hits_record(hit, 1, 302))
        self.assertFalse(floor_hits_record(FallingFloor(12, 4, 1, floor - 56, 8), 1, 302))
        self.assertFalse(floor_hits_record(FallingFloor(12, 5, 1, floor - 57, 8), 1, 302))
        self.assertFalse(floor_hits_record(FallingFloor(12, 5, 1, floor - 56 + 32, 8), 1, 302))


@unittest.skipUnless(TEMPLE_INSTALLED, 'Imported temple resources required')
class TemplePlaytestTests(unittest.TestCase):
    def harness(self, number=10, **options):
        options.setdefault('peaceful', True)
        options.setdefault('draw', True)
        harness = Harness(number, **options)
        self.addCleanup(harness.close)
        return harness

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room3_crouch_and_rise_against_both_faces_of_the_wall(self):
        harness = self.harness(11, draw=False)
        scene = harness.scene
        # Contact on rise, then on each of the three lowering poses.
        for facing, start in ((1, 110), (0, 191), (1, 111), (0, 190),
                              (1, 116), (0, 185), (1, 123), (0, 178)):
            scene.jump_to_room(2, row=1, x=start, facing=facing, redraw=False)
            for cycle in range(3):
                with self.subTest(facing=facing, start=start, cycle=cycle):
                    scene.in_animation_tick = True
                    press(harness, 'down', True)
                    for pose in (107, 108, 109, 109, *range(110, 120), 15):
                        if pose == 110:
                            press(harness, 'down', False)
                        harness.tick()
                        self.assertEqual(scene.action, pose)
                        left, _, right, _ = scene.player_collision_bounds()
                        if facing:
                            self.assertLess(right, 127)
                        else:
                            self.assertGreaterEqual(left, 174)
                        self.assertFalse(scene.terrain_motion.falling)
                    self.assertEqual(scene.player_x, 110 if facing else 191)
                    self.assertIsNone(scene.terrain_motion.rise_backoff)

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room3_rise_preserves_wall_stops_and_takes_the_held_turn(self):
        harness = self.harness(11, draw=False)
        scene = harness.scene
        # Free rise, then contacts on poses 118, 117, 115, 113, 112, 111 and 110.
        for start, stop in ((80, 103), (94, 100), (95, 101), (96, 110), (98, 108),
                            (105, 110), (106, 110), (110, 110)):
            with self.subTest(start=start):
                scene.jump_to_room(2, row=1, x=start, facing=1, redraw=False)
                scene.in_animation_tick = True
                press(harness, 'down', True)
                harness.tick(3)
                press(harness, 'down', False)
                for pose in range(110, 120):
                    if pose == 112:
                        press(harness, 'L', True)
                    harness.tick()
                    self.assertEqual(scene.action, pose)
                    self.assertLess(scene.player_collision_bounds()[2], 127)
                self.assertEqual(scene.player_x, stop)
                harness.tick()
                self.assertEqual(scene.action, 45)
                press(harness, 'L', False)

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room3_crouch_under_falling_slab_still_requires_timing(self):
        harness = self.harness(11, draw=False)
        scene = harness.scene
        initial = harness.save()
        # The same vertical jump releases the slab and lands at X 114.
        # At tick 23 the old bump ended just as the slab reached the Kid.
        # After tick 24 there is no longer time to reach pose 109.
        for down_tick, damage in ((23, 0), (24, 0), (25, 1), (None, 1)):
            with self.subTest(down_tick=down_tick):
                harness.restore(initial)
                scene.jump_to_room(2, row=1, x=98, facing=1, redraw=False)
                life = scene.combat.player.life
                scene.in_animation_tick = True
                scene.up_key(None)
                harness.tick(2)
                press(harness, 'up', False)
                harness.tick(21)
                self.assertEqual((scene.action, scene.player_x), (15, 114))
                for tick in range(23, 34):
                    if tick == down_tick:
                        scene.in_animation_tick = True
                        press(harness, 'down', True)
                    harness.tick()
                    if tick == 24:
                        slab, = scene.game.caverns.loose.falling
                        self.assertEqual((slab.column, slab.y), (1, 125))
                    if damage == 0 and tick >= down_tick:
                        self.assertEqual(scene.action, min(107 + tick - down_tick, 109))
                        self.assertLess(scene.player_collision_bounds()[2], 127)
                self.assertEqual(scene.combat.player.life, life - damage)
                if damage == 0:
                    press(harness, 'down', False)
                    harness.tick(11)
                    self.assertEqual((scene.action, scene.player_x), (15, 110))

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room13_loose_slab_keeps_the_bump_and_fall_after_crouching(self):
        harness = self.harness(11, draw=False)
        scene = harness.scene
        scene.jump_to_room(12, row=0, x=467, facing=1, redraw=False)
        scene.in_animation_tick = True
        press(harness, 'down', True)
        harness.tick(4)
        press(harness, 'down', False)
        harness.tick()
        self.assertEqual((scene.action, scene.player_x), (50, 467))
        harness.tick(8)
        self.assertTrue(scene.terrain_motion.falling)
        self.assertEqual((scene.action, scene.player_x), (102, 463))

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room29_landing_rise_keeps_the_standing_bump(self):
        harness = self.harness(11, draw=False)
        scene = harness.scene
        scene.jump_to_room(28, row=0, x=157, facing=1, redraw=False)
        scene.in_animation_tick = True
        scene.start_sequence(17)
        harness.tick(3)
        self.assertEqual((scene.action, scene.player_x), (109, 172))
        harness.tick(3)
        self.assertEqual((scene.action, scene.player_x), (50, 161))

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_god_mode_k_keeps_room2_birdhead_deaths_on_the_floor(self):
        harness = self.harness(13, peaceful=False, god=True, draw=False)
        scene = harness.scene
        scene.jump_to_room(1, row=1, x=395, facing=0, redraw=False)
        combat = scene.combat
        initial, = combat.guards

        def kill_with_key():
            event = SimpleNamespace(keysym='k', state=0)
            # This roll allowed the old sword-hit path to pick the tumble.
            with patch.object(combat.rng, 'randrange', return_value=0):
                self.assertEqual(scene.dev_key_press(event), 'break')
                scene.dev_key_release(event)

        kill_with_key()
        first_death = initial.state.source_sequence_id, initial.state.action
        point = combat.generation_points[0]
        self.assertTrue(point.tumble_enabled)
        point.countdown = 0
        combat.world_frame = 1
        combat.generate_opponents()
        _, reinforcement = combat.guards
        harness.tick(7)
        self.assertLess(reinforcement.state.target_x, 0)

        # Place the Prince at the last jump in the clip. The real room cut
        # brings the offscreen reinforcement into native room 28.
        scene.jump_to_room(1, row=1, x=10, facing=0, reset_guards=False, redraw=False)
        scene.start_sequence(4)
        press(harness, 'L', True)
        kill_with_key()
        second_death = reinforcement.state.source_sequence_id, reinforcement.state.action
        heights = []
        for _ in range(3):
            harness.tick()
            heights.append(floor_y(reinforcement.row) + reinforcement.state.current_y)
        self.assertEqual((scene.room_id, reinforcement.room), (27, 27))
        self.assertTrue(any(guard is reinforcement for guard in combat.active_guards()))
        self.assertFalse(reinforcement.alive)
        self.assertEqual((first_death, second_death), ((85, 179), (85, 179)))
        self.assertEqual(heights, [floor_y(1)] * 3)

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_room32_birdhead_tumbles_in_front_of_the_floor_on_a_fatal_hit(self):
        scene = self.harness(13, peaceful=False).scene
        scene.audio = None
        checkpoint, = scene.checkpoints
        self.assertEqual((checkpoint.room, checkpoint.row), (31, 1))
        scene.jump_to_room(checkpoint.room, checkpoint.row, 220, 0, redraw=False)
        combat = scene.combat
        point, = combat.generation_points
        self.assertTrue(point.tumble_enabled)
        point.countdown = 0
        combat.world_frame = 1
        combat.generate_opponents()
        guard, = combat.guards
        guard.life = 1
        guard.entry_x = None
        guard.state.current_x = guard.state.target_x = 140
        select_sequence(guard, 227)
        guard.runtime.next_frame()
        guard.sword_drawn = combat.player.sword_drawn = True
        combat.player.state.action = 154

        with patch.object(combat.rng, 'randrange', return_value=0) as roll:
            self.assertEqual([event.kind for event in combat.resolve_contacts()], ['death'])
            roll.assert_called_once_with(4)
        self.assertEqual((guard.state.selected_sequence_id, guard.life), (185, 0))

        frames = []
        for _ in range(14):
            state = guard.state
            frames.append((state.target_x, floor_y(guard.row) + state.current_y,
                           guard.row, state.action))
            if state.action == 216:
                # SetupOpponent 3:0f46 draws the falling body in front of the
                # room. Compare its opaque pixels below the balcony itself.
                scene.render()
                sprite = Image.new('RGBA', (510, 365))
                scene.guard_art.draw(sprite, state, floor_y(guard.row), guard.palette_variant)
                body = sprite.crop((0, 240, 180, 365))
                shown = scene.screenshot_viewport.crop((1, 240, 181, 365))
                opaque = body.getchannel('A').point(lambda alpha: 255 if alpha == 255 else 0)
                self.assertIsNotNone(opaque.getbbox())
                missing = ImageChops.difference(body.convert('RGB'), shown.convert('RGB'))
                self.assertIsNone(ImageChops.multiply(missing, opaque.convert('RGB')).getbbox())
            combat.advance_guard()
        # CheckStab 6:51f2 and FrameAdv 2:64de-668a, native LEVL 2012.
        self.assertEqual(frames, [
            (118, 226, 1, 213), (109, 231, 1, 214), (93, 250, 2, 215),
            (76, 281, 2, 216), (58, 328, 2, 217), (51, 373, 3, 218),
            (64, 427, 3, 217), (64, 490, 4, 218), (64, 538, 4, 218),
            (64, 592, 4, 218), (64, 652, 4, 218), (64, 715, 4, 218),
            (64, 730, 4, 185), (64, 730, 4, 185),
        ])
        self.assertEqual(guard.state.sound_events, [30])
        self.assertEqual(guard.room, checkpoint.room)
        self.assertTrue(guard.death_registered)
        self.assertFalse(guard.targetable)

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    @unittest.skipUnless((ASSET_DIR / 'audio/cue-292.wav').is_file(), 'Imported Chasm cue required')
    def test_inscription_music_on_right_entry(self):
        harness = self.harness(13, peaceful=False)
        scene = harness.scene
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            scene.audio = AudioEngine(ASSET_DIR / 'audio')
        scene.audio.configure_level(scene.game.level.data)
        self.addCleanup(scene.audio.close)
        for room, x, facing, key, expected in ((31, 22, 0, 'L', 1), (27, 500, 1, 'R', 0)):
            with self.subTest(room=room):
                scene.jump_to_room(room, 1, x, facing, redraw=False)
                if expected:
                    scene.audio.add_song(189)
                    scene.audio.flush()
                    self.assertTrue(scene.audio.song_playing(189))
                with patch.object(scene.audio, 'add_song', wraps=scene.audio.add_song) as songs:
                    press(harness, key, True)
                    for _ in range(15):
                        harness.tick()
                        if scene.room_id == 1:
                            break
                    press(harness, key, False)
                    self.assertEqual(scene.room_id, 1)
                    harness.tick(10)
                    self.assertEqual(sum(call.args == (292,) for call in songs.call_args_list), expected)
                    if expected:
                        self.assertEqual(scene.audio.current_music, 292)

    @unittest.skipUnless((ASSET_DIR / 'audio/cue-235.wav').is_file(), 'Imported temple music required')
    def test_checkpoint_combat_music_waits_for_the_reinforcement_and_death_cue(self):
        scene = self.harness(13, peaceful=False, draw=False).scene
        checkpoint, = scene.checkpoints
        scene.jump_to_room(checkpoint.room, checkpoint.row, 220, 0, redraw=False)
        audio = scene.audio = AudioEngine(playback=object())
        audio.playback = TimedPlayback(audio.cues)
        audio.configure_level(scene.game.level.data)

        combat = scene.combat
        point, = combat.generation_points
        point.countdown = 0
        combat.world_frame = 1
        combat.generate_opponents()
        guard, = combat.guards
        guard.alert_mode = 1
        scene.advance_audio()
        self.assertIn(audio.current_music, range(232, 236))
        clock = audio.music_clock

        guard.life, guard.native_alive = 0, False
        guard.death_song_pending, guard.death_song_frames = True, 6
        guard.row = checkpoint.row
        self.assertTrue(point.active(checkpoint.row, combat._supporting_column(combat.player)))
        scene.advance_audio()
        self.assertIs(audio.music_clock, clock)
        guard.death_song_pending = False
        scene.advance_audio()
        self.assertIs(audio.music_clock, clock)

        point.remaining = 0
        guard.death_song_pending = True
        scene.advance_audio()
        self.assertIs(audio.music_clock, clock)
        combat._advance_guard_death_song(guard)
        scene.advance_audio()
        self.assertEqual(audio.current_music, 189)
        scene.advance_audio()
        self.assertEqual(audio.current_music, 189)
        audio.playback.advance(60)
        scene.advance_audio()
        self.assertIn(audio.current_music, range(216, 232))

    @unittest.skipUnless((ASSET_DIR / 'audio/cue-253.wav').is_file(), 'Imported temple music required')
    def test_level13_approach_and_shadow_themes_wait_for_ambient_admission(self):
        scene = self.harness(13, draw=False).scene
        scene.jump_to_room(31, 1, 220, 0, redraw=False)
        audio = scene.audio = AudioEngine(playback=object())
        audio.playback = TimedPlayback(audio.cues)
        audio.configure_level(scene.game.level.data)

        scene.advance_audio()
        self.assertIn(audio.current_music, range(216, 232))
        clock = audio.music_clock
        scene.game.place(28, 0, 277, 1)
        scene.advance_audio()
        self.assertIs(audio.music_clock, clock)
        audio.playback.advance(60)
        scene.advance_audio()
        self.assertEqual(audio.current_music, 253)

        scene.game.place(3, 1, 220, 0)
        player = scene.combat.player
        player.state.actor_type, player.life = 1, 3
        scene.advance_audio()
        self.assertEqual(audio.current_music, 253)
        audio.playback.advance(60)
        scene.advance_audio()
        self.assertEqual(audio.current_music, 252)

    def enter_inscription_with_corpse(self, *, draw=True):
        harness = self.harness(13, peaceful=False, draw=draw)
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(31, 1, 40, 0, redraw=False)
        combat = scene.combat
        point, = combat.generation_points
        scene.sequence_state.current_x = scene.sequence_state.target_x = 250
        point.countdown = 0
        combat.world_frame = 1
        combat.generate_opponents()
        corpse, = combat.guards
        corpse.life, corpse.native_alive, corpse.death_registered = 0, False, True
        corpse.entry_x = None
        corpse.state.current_x = corpse.state.target_x = 65
        select_sequence(corpse, 193)
        corpse.runtime.next_frame()
        point.remaining = 0
        scene.sequence_state.current_x = scene.sequence_state.target_x = 40

        press(harness, 'L', True)
        harness.tick(7)
        self.assertEqual((scene.room_id, scene.action), (1, 8))
        resident, carried = combat.guards
        self.assertIs(carried, corpse)
        return harness, resident

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_inscription_guard_draws_after_entry_footstep_with_corpse_in_bank(self):
        harness, resident = self.enter_inscription_with_corpse()
        scene = harness.scene
        self.assertEqual(resident.state.action, 166)
        harness.tick()  # Pose 9's footstep prevents the draw for this one tick.
        self.assertEqual(resident.state.action, 166)
        self.assertEqual(scene.sequence_state.callback_flag, 0)
        harness.tick()
        self.assertEqual((resident.state.action, resident.sword_drawn), (158, True))

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_inscription_reinforcements_wait_for_the_first_active_point(self):
        scene = self.harness(13, peaceful=False).scene
        scene.audio = None
        scene.jump_to_room(1, 1, 350, 0, redraw=False)
        combat = scene.combat
        left, right = combat.generation_points
        resident, = combat.guards
        combat.world_frame = 1
        for _ in range(23):
            combat.generate_opponents()
        self.assertEqual((left.countdown, right.countdown), (8, 22))
        self.assertEqual(combat.guards, [resident])
        resident.life, resident.native_alive = 0, False

        arrivals = []
        for _ in range(41):
            count = len(combat.guards)
            combat.generate_opponents()
            if len(combat.guards) > count:
                guard = combat.guards[-1]
                arrivals.append((guard.state.target_x, guard.state.facing))
                guard.life, guard.native_alive = 0, False
        self.assertEqual(arrivals, [(left.x, 1), (left.x, 1), (right.x, 0)])
        self.assertEqual((left.remaining, right.remaining), (0, 4))

        scene.jump_to_room(1, 1, 130, 0, redraw=False)
        left, right = combat.generation_points
        combat.world_frame = 1
        for _ in range(23):
            combat.generate_opponents()
        self.assertEqual((left.remaining, right.remaining), (2, 4))
        self.assertEqual(combat.guards[-1].state.target_x, right.x)

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_tumbled_birdhead_frees_room2_slot_for_another_right_reinforcement(self):
        harness, resident = self.enter_inscription_with_corpse(draw=False)
        scene = harness.scene
        combat = scene.combat
        scene.jump_to_room(1, 1, 350, 0, reset_guards=False, redraw=False)
        resident.life, resident.native_alive = 0, False
        select_sequence(resident, 193)
        resident.runtime.next_frame()
        left, right = combat.generation_points
        for _ in range(9):
            combat.generate_opponents()
        first_left = combat.guards[-1]
        first_left.life, first_left.native_alive = 0, False
        first_left.state.current_x = first_left.state.target_x = 170
        select_sequence(first_left, 193)
        first_left.runtime.next_frame()
        for _ in range(32):
            combat.generate_opponents()
        self.assertEqual((len(combat.guards), left.remaining, right.remaining), (5, 0, 4))
        second_left, first_right = combat.guards[-2:]
        self.assertEqual((second_left.state.target_x, first_right.state.target_x), (left.x, right.x))

        scene.jump_to_room(1, 1, 150, 0, reset_guards=False, redraw=False)
        scene.set_god_mode(True)
        second_left.life = 1
        second_left.entry_x = first_right.entry_x = None
        second_left.state.current_x = second_left.state.target_x = 100
        first_right.state.current_x = first_right.state.target_x = 405
        select_sequence(second_left, 90)
        second_left.runtime.next_frame()
        # Supply the fatal hit, then run the original SEQS and real world ticks.
        with patch.object(combat.rng, 'randrange', return_value=0):
            combat._hurt('guard', second_left, combat.player)
        self.assertEqual(second_left.state.source_sequence_id, 185)
        harness.tick(11)
        self.assertEqual((len(combat.guards), right.countdown), (5, 22))
        self.assertLess(floor_y(second_left.row) + second_left.state.current_y, 730)
        harness.tick()
        self.assertEqual(floor_y(second_left.row) + second_left.state.current_y, 730)
        self.assertEqual((len(combat.guards), right.countdown), (4, 22))
        self.assertIs(combat.guards[-1], first_right)
        self.assertEqual(first_right.bank_slot, 3)
        harness.tick(23)
        self.assertEqual((len(combat.guards), right.remaining, right.countdown), (5, 3, 22))
        self.assertEqual(combat.guards[-1].state.target_x, right.x)

    def climb_room10_from_below(self, harness):
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(9, 2, 188, 1, redraw=False)
        press(harness, 'up', True)
        press(harness, 'shift', True)
        harness.tick(16)
        press(harness, 'up', False)
        for _ in range(35):
            if (scene.terrain_motion.row, scene.action) == (1, 15):
                break
            harness.tick()
        press(harness, 'shift', False)
        self.assertEqual((scene.room_id, scene.terrain_motion.row, scene.action, scene.player_x),
                         (9, 1, 15, 189))
        first, runner = scene.combat.guards
        self.assertEqual((first.state.action, runner.generation_flags), (166, 1))
        return runner

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_room10_reinforcement_starts_on_first_standing_frame_after_climb(self):
        harness = self.harness(13, draw=False, peaceful=False)
        guard = self.climb_room10_from_below(harness)
        # FrameAdv 2:6252 counts from the frame after the climb changes rows.
        self.assertEqual((guard.state.action, guard.state.target_x), (187, -102))
        press(harness, 'L', True)
        press(harness, 'L', False)
        self.assertEqual((harness.scene.action, guard.state.action), (15, 187))
        harness.tick()
        self.assertEqual((harness.scene.action, guard.state.action), (45, 188))
        harness.tick(9)
        self.assertEqual((guard.selected_sequence, guard.state.action), (100, 202))

    @unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file(), 'Imported level 13 required')
    def test_room10_standing_turn_preserves_the_crossing_jump_window(self):
        harness = self.harness(13, draw=False, peaceful=False)
        for turn_at, expected in ((191, 101), (192, 100)):
            with self.subTest(guard_pose=turn_at):
                guard = self.climb_room10_from_below(harness)
                for _ in range(12):
                    if guard.state.action == turn_at:
                        break
                    harness.tick()
                self.assertEqual(guard.state.action, turn_at)
                press(harness, 'L', True)
                press(harness, 'L', False)
                for _ in range(15):
                    harness.tick()
                    if guard.selected_sequence != 84:
                        break
                self.assertEqual(guard.selected_sequence, expected)
                if expected == 101:
                    self.assertEqual((harness.scene.action, guard.state.action), (49, 200))
                    continue

                scene = harness.scene
                self.assertEqual((scene.action, guard.state.action), (49, 202))
                harness.tick()  # The guard's first visible airborne pose.
                press(harness, 'up', True)
                press(harness, 'L', True)
                harness.tick()
                press(harness, 'L', False)
                press(harness, 'up', False)
                player = scene.sequence_state
                self.assertLess(guard.state.target_x, player.target_x)
                crossed_in_air = False
                for _ in range(30):
                    harness.tick()
                    crossed_in_air |= (guard.state.target_x > player.target_x
                                       and player.current_y < 0 and guard.state.current_y < 0)
                self.assertTrue(crossed_in_air)
                self.assertEqual((scene.room_id, scene.terrain_motion.row, scene.action,
                                  scene.player_x, scene.combat.player.life), (9, 1, 15, 15, 3))

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room4_right_turn_extends_the_spikes_before_ledge_alignment(self):
        harness = Harness(11)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        room, row = 3, 1

        for x, delay in ((372, 0), (394, 0), (394, 10)):
            with self.subTest(x=x, delay=delay):
                scene.jump_to_room(room, row, x, 0, redraw=False)
                spikes = scene.game.caverns.spikes
                spikes.foreground.clear()
                spikes.active.clear()

                press(harness, 'R', True)
                press(harness, 'R', False)
                self.assertEqual((scene.action, scene.player_x), (45, x + 12))
                self.assertEqual(scene.level_map.tile(room, 5, row).foreground & 255, 1)
                harness.tick(delay)
                press(harness, 'up', True)
                try:
                    for _ in range(16):
                        harness.tick()
                        if scene.sequence_state.source_sequence_id == 24:
                            break
                    self.assertEqual(scene.sequence_state.source_sequence_id, 24)
                    self.assertEqual(scene.player_x, 360)
                    self.assertEqual(scene.level_map.tile(room, 5, row).foreground & 255, 143)
                    for _ in range(75):
                        harness.tick()
                        if scene.terrain_motion.row == 0 and scene.action == 15:
                            break
                    self.assertEqual((scene.room_id, scene.terrain_motion.row, scene.action), (room, 0, 15))
                    self.assertEqual(scene.combat.player.life, 3)
                finally:
                    press(harness, 'up', False)

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room4_turn_outside_ledge_reach_leaves_spikes_retracted(self):
        harness = Harness(11)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(3, 1, 400, 0, redraw=False)
        press(harness, 'R', True)
        press(harness, 'R', False)
        self.assertEqual(scene.action, 45)
        for _ in range(10):
            self.assertEqual(scene.level_map.tile(3, 5, 1).foreground & 255, 0)
            harness.tick()

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_down_from_room32_ledge_lands_on_room29_plate(self):
        harness = Harness(11)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(31, 1, 187, 1)
        press(harness, 'shift', True)
        press(harness, 'R', True)
        harness.tick(2)
        press(harness, 'R', False)
        press(harness, 'shift', False)
        harness.tick(14)
        state = scene.sequence_state
        self.assertEqual((state.action, state.target_x), (15, 224))
        self.assertFalse(scene.level_map.tile(28, 4, 0).foreground & 0x2000)

        press(harness, 'down', True)
        with self.subTest('first fall frame'):
            self.assertTrue(scene.terrain_motion.falling)
            self.assertEqual((state.source_sequence_id, state.action, state.target_x), (7, 102, 248))
        harness.tick(6)
        press(harness, 'down', False)
        for _ in range(24):
            harness.tick()
            if scene.room_id == 28 and not scene.terrain_motion.falling:
                break
        with self.subTest('pressure plate on arrival'):
            self.assertEqual((scene.room_id, scene.terrain_motion.row), (28, 0))
            self.assertTrue(scene.level_map.tile(28, 4, 0).foreground & 0x2000)
            self.assertIn((25, 28, 9, 6), scene.game.caverns.plates.triggered)
            self.assertEqual((state.action, state.target_x), (108, 277))

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_crouch_just_before_room32_ledge_finishes_rising_before_fall(self):
        harness = Harness(11)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(31, 1, 223, 1)
        press(harness, 'down', True)
        harness.tick(6)
        state = scene.sequence_state
        self.assertEqual((state.action, state.target_x), (109, 239))
        press(harness, 'down', False)
        for pose in range(110, 117):
            harness.tick()
            with self.subTest(pose=pose):
                self.assertEqual(state.action, pose)
                self.assertFalse(scene.terrain_motion.falling)
        harness.tick()
        with self.subTest('fall after rising'):
            self.assertEqual((state.source_sequence_id, state.action, state.target_x), (7, 102, 249))
        for _ in range(24):
            harness.tick()
            if scene.room_id == 28 and not scene.terrain_motion.falling:
                break
        with self.subTest('pressure plate on arrival'):
            self.assertEqual(scene.room_id, 28)
            self.assertTrue(scene.level_map.tile(28, 4, 0).foreground & 0x2000)

    @unittest.skipUnless((ASSET_DIR / 'temple_level11.json').is_file(), 'Imported level 11 required')
    def test_room26_fatal_hit_and_gate_reopening(self):
        harness = Harness(11, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        room, gate = 25, (25, 19)  # Native room 26, cell 19.
        scene.jump_to_room(room, 1, 415, 1, redraw=False)
        prince, guard = scene.combat.player, scene.combat.guard
        # Start after the swap, with the birdhead backed up to the gate.
        guard.state.current_x = guard.state.target_x = 491
        guard.state.facing = 0
        guard.life, guard.alert_mode = 1, 3
        for fighter in (prince, guard):
            fighter.sword_drawn = True
            select_sequence(fighter, 227)
            fighter.runtime.next_frame()

        for tick in range(24):
            press(harness, 'ctrl', tick % 2 == 0)
            harness.tick()
            if not guard.alive:
                break
        press(harness, 'ctrl', False)
        self.assertEqual(guard.life, 0)
        with self.subTest('death sequence'):
            frames = []
            for _ in range(6):
                frames.append((guard.state.target_x, guard.state.action))
                harness.tick()
            self.assertEqual(frames, [(467, 179), (466, 180), (463, 181),
                                      (457, 182), (449, 183), (465, 185)])

        # Place only the Prince on the opening plate across the loose slab.
        # Both actors and scenery now run through the regular frame loop.
        scene.jump_to_room(room, 1, 195, 0, reset_guards=False, redraw=False)
        plates = scene.game.caverns.plates
        cues = []
        for _ in range(55):
            harness.tick()
            cues.extend(event.cue for event in plates.gate_sounds if event.source == gate)
        with self.subTest('gate and pressure plate'):
            self.assertTrue(scene.level_map.tile(room, 8, 1).foreground & 0x2000)
            self.assertEqual((plates.foreground[gate] & 255, plates.active[gate]), (237, 0))
            self.assertEqual(cues.count(273), 1)
            self.assertNotIn(275, cues)

    @unittest.skipUnless((ASSET_DIR / 'temple_level12.json').is_file(), 'Imported level 12 required')
    def test_room20_guard_fall_latches_both_room18_plate_gates(self):
        harness = Harness(12, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        room, plate_cell = 17, 27
        gates = ((room, 19), (11, 21))
        plates = scene.game.caverns.plates
        scene.jump_to_room(19, 1, 285, 1, redraw=False)
        prince, guard = scene.combat.player, scene.combat.guard
        guard.state.current_x = guard.state.target_x = 349
        guard.state.facing = 0
        guard.life, guard.alert_mode = 2, 3
        for fighter in (prince, guard):
            fighter.sword_drawn = True
            select_sequence(fighter, 227)
            fighter.runtime.next_frame()
        prince.state.action = 154
        guard.state.action = 170
        self.assertEqual(scene.combat.resolve_contacts()[0].kind, 'hit')
        self.assertEqual(guard.life, 1)
        self.assertEqual([scene.level_map.tile(r, c % 10, c // 10).foreground & 255
                          for r, c in gates], [0, 0])

        for _ in range(24):
            harness.tick()
            if not guard.alive:
                break
        self.assertEqual((guard.room, guard.row, guard.state.target_x, guard.state.action),
                         (room, 2, 400, 185))
        self.assertEqual(scene.room_id, 19)
        self.assertTrue(scene.level_map.tile(room, plate_cell % 10, plate_cell // 10).foreground & 0x2000)
        self.assertEqual([plates.active.get(key) for key in gates], [3, 3])

        # The plate can release while both gates stay open past a timed cycle.
        for _ in range(300):
            plates.advance(scene.level_map)
        self.assertFalse(scene.level_map.tile(room, plate_cell % 10, plate_cell // 10).foreground & 0x2000)
        self.assertEqual([plates.foreground[key] & 255 for key in gates], [255, 255])

    def test_room2_standing_jump_cannot_catch_room10_after_the_down_cut(self):
        harness = self.harness(12)
        scene = harness.scene
        scene.jump_to_room(1, row=1, x=220, facing=1)
        press(harness, 'R', True)
        press(harness, 'up', True)
        self.assertEqual(scene.sequence_state.source_sequence_id, 3)
        harness.tick(4)
        press(harness, 'shift', True)
        grips = []
        for _ in range(30):
            harness.tick()
            if scene.native_ledge:
                grips.append((scene.room_id, scene.terrain_motion.row))
            if not scene.combat.player.alive:
                break
        self.assertEqual(grips, [])
        self.assertEqual(scene.room_id, 9)
        self.assertFalse(scene.combat.player.alive)

    def test_room2_running_jump_with_the_middle_tile_reaches_room10(self):
        harness = self.harness(12)
        scene = harness.scene
        scene.jump_to_room(1, row=1, x=100, facing=1)
        press(harness, 'R', True)
        harness.tick(5)
        press(harness, 'up', True)
        harness.tick(3)
        self.assertEqual(scene.sequence_state.source_sequence_id, 4)
        press(harness, 'R', False)
        press(harness, 'up', False)
        press(harness, 'shift', True)
        harness.tick(35)
        self.assertEqual((scene.room_id, scene.terrain_motion.row), (9, 0))
        self.assertTrue(scene.combat.player.alive)
        self.assertFalse(scene.terrain_motion.falling)

    def test_standing_jump_from_14_turns_the_guard_when_the_prince_lands_behind(self):
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(13, row=2, x=330, facing=0)
        scene.physics.select(scene.sequence_runtime, 3)
        scene.action = scene.sequence_state.action
        harness.tick(45)
        self.assertEqual((scene.room_id, scene.terrain_motion.row), (12, 1))
        guard = scene.combat.active_guards()[0]
        self.assertEqual(guard.state.facing, 0, 'the landing behind him must make him turn left')
        self.assertTrue(guard.sword_drawn)

    def test_recoiling_guard_falls_into_the_wall_spikes(self):
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=270, facing=1)
        guard = scene.combat.active_guards()[0]
        guard.state.target_x = guard.state.current_x = 340
        guard.state.facing = 0
        guard.sword_drawn = True
        select_sequence(guard, 104)
        guard.runtime.next_frame()
        # Supply the combat recoil only; real FRAM/AFRM, floor alignment,
        # falling and wall-spike activation/contact run normally.
        with patch.object(scene.combat, 'choose_guard_action', return_value=None):
            for _ in range(12):
                harness.tick()
                if not guard.alive:
                    break
        self.assertFalse(guard.alive, 'the guard landed beyond the spikes')
        self.assertEqual(scene.level_map.tile(12, 6, 2).foreground & 255, 240)
        self.assertIn(guard.state.source_sequence_id, (188, 189))
        self.assertTrue(guard.terrain_motion.dead)

    def test_a_nonfatal_hit_knocks_the_guard_onto_the_wall_spikes(self):
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=290, facing=1)
        guard = scene.combat.active_guards()[0]
        scene.sword_drawn = scene.combat.player.sword_drawn = True
        guard.state.target_x = guard.state.current_x = 360
        guard.state.facing = 0
        guard.sword_drawn = True
        select_sequence(guard, 90)
        guard.runtime.next_frame()
        # Supply one successful strike, then retain the real AI, hit recovery,
        # floor checks, falling and trap lifecycle (the user's follow-up clip).
        scene.combat._hurt('guard', guard, scene.combat.player)
        self.assertEqual(guard.state.source_sequence_id, 183)
        self.assertTrue(guard.alive, 'the sword hit itself must be nonfatal')
        fell = False
        for _ in range(15):
            harness.tick()
            if guard.terrain_motion.falling and guard.alive:
                fell = True
                self.assertFalse(guard.sword_drawn, 'StartFall must put the sword away')
            if not guard.alive:
                break
        self.assertTrue(fell)
        self.assertFalse(guard.alive, 'the struck guard landed beside the spikes')
        self.assertEqual(scene.level_map.tile(12, 6, 2).foreground & 255, 240)
        self.assertIn(guard.state.source_sequence_id, (188, 189))
        self.assertTrue(guard.terrain_motion.dead)

    def test_running_prince_still_dies_on_these_wall_spikes_without_god_mode(self):
        harness = self.harness()
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=200, facing=1)
        press(harness, 'R', True)
        for _ in range(45):
            harness.tick()
            if not scene.combat.player.alive:
                break
        self.assertFalse(scene.combat.player.alive)
        self.assertEqual(scene.level_map.tile(12, 6, 2).foreground & 255, 240)

    def room2_scythe_guard(self, *, god=False):
        harness = self.harness(peaceful=False, god=god)
        scene = harness.scene
        scene.jump_to_room(1, row=2, x=330, facing=1)
        press(harness, 'ctrl', True)
        harness.tick()
        press(harness, 'ctrl', False)
        harness.tick(24)
        # Use room 2's actual generated birdhead, not an imported room-27 NPC.
        guard = scene.combat.active_guards()[0]
        self.assertEqual((guard.room, guard.row, guard.life), (1, 2, 3))
        guard.sword_drawn = True
        select_sequence(guard, 90)
        guard.runtime.next_frame()
        scythes = scene.game.caverns.scythes
        # Supply a raised blade; its subsequent timing, contact and AI are real.
        scythes.foreground[1, 27] = scythes.foreground[1, 28] = 5
        scythes.active.add((1, 28))
        return harness, scene, guard

    def test_room2_scythe_does_not_push_a_wounded_guard_out_of_its_blade(self):
        harness, scene, guard = self.room2_scythe_guard()
        scene.sequence_state.target_x = scene.sequence_state.current_x = 300
        scene.sequence_state.facing = 1
        guard.state.target_x = guard.state.current_x = 390
        guard.state.facing = 0
        # Supply one nonfatal strike, then keep normal AI and all collisions.
        scene.combat._hurt('guard', guard, scene.combat.player)
        self.assertTrue(guard.alive)
        harness.tick()
        self.assertEqual(guard.state.source_sequence_id, 183,
                         'the raised scythe replaced the wound with a wall bump')
        for _ in range(15):
            harness.tick()
            if not guard.alive:
                break
        self.assertFalse(guard.alive, 'the wall correction saved him from the blade')
        self.assertEqual(guard.state.source_sequence_id, 190)
        self.assertTrue(scene.level_map.tile(1, 7, 2).foreground & 0x40)

    def test_room2_scythe_does_not_cancel_the_guards_turn_after_a_side_exchange(self):
        # Keep the exposed Prince alive to observe NPC control through retraction.
        harness, scene, guard = self.room2_scythe_guard(god=True)
        scene.sequence_state.target_x = scene.sequence_state.current_x = 450
        scene.sequence_state.facing = 0
        guard.state.target_x = guard.state.current_x = 420
        guard.state.facing = 0
        harness.tick()
        self.assertEqual(guard.state.source_sequence_id, 60,
                         'the raised scythe cancelled the normal automatic turn')
        harness.tick(3)
        self.assertEqual(guard.state.facing, 1)
        for _ in range(12):
            harness.tick()
            if not guard.alive:
                break
        self.assertFalse(guard.alive)
        self.assertEqual(guard.state.source_sequence_id, 190)
        self.assertTrue(scene.level_map.tile(1, 7, 2).foreground & 0x40)

    def test_room2_wall_still_stops_a_wounded_guard_beside_the_scythe(self):
        harness, scene, guard = self.room2_scythe_guard()
        scene.sequence_state.target_x = scene.sequence_state.current_x = 380
        scene.sequence_state.facing = 1
        guard.state.target_x = guard.state.current_x = 470
        guard.state.facing = 0
        scene.combat._hurt('guard', guard, scene.combat.player)
        harness.tick()
        self.assertEqual(guard.state.source_sequence_id, 65)
        self.assertLess(guard.state.target_x, 470)
        self.assertTrue(guard.alive)

    def test_room24_corpse_keeps_its_linked_gate_open_after_leaving_for_room29(self):
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(28, row=2, x=300, facing=0)
        harness.tick(25)
        guard = scene.combat.active_guards()[0]
        scene.jump_to_room(23, row=2, x=300, facing=0, reset_guards=False)
        # Supply the chase/death endpoint using this room-29 generated NPC.
        for actors, _points in scene.combat.room_encounters.values():
            if guard in actors:
                actors.remove(guard)
        scene.combat.room_encounters[23][0].append(guard)
        guard.room, guard.row = 23, 2
        guard.terrain_motion = TerrainMotion(23, 2)
        scene.combat._select_opponent_bank(23)
        guard.life, guard.native_alive = 0, False
        guard.death_registered, guard.sword_drawn, guard.targetable = True, False, False
        select_sequence(guard, 22)
        guard.runtime.next_frame()
        guard.state.facing = 0
        record = scene.guard_art.frames[guard_frame_index(guard.state.action)]
        guard.state.target_x = 244 - floor_contact_x(0, 0, record)
        guard.state.current_x = guard.state.target_x
        scene.peaceful = True  # The remaining generator is irrelevant to this wait.
        harness.tick(60)
        plates = scene.game.caverns.plates
        self.assertEqual(plates.timer(scene.level_map, 54), 31)
        # Original link 54: room 24:24 -> room 32:9, to the left of room 29.
        self.assertEqual(plates.link(scene.level_map, 54)[:2], (32, 9))
        scene.jump_to_room(28, row=2, x=300, facing=1, reset_guards=False)
        self.assertNotIn(guard, scene.combat.active_guards())
        harness.tick(160)
        self.assertEqual(scene.level_map.tile(31, 9, 0).foreground & 255, 255,
                         'the gate closed after the corpse left the active bank')
        self.assertNotIn((31, 9), plates.active)

    def test_repeated_combat_retreat_cuts_to_room24_before_reaching_its_wall(self):
        harness = self.harness()
        scene = harness.scene
        scene.jump_to_room(28, row=2, x=450, facing=0)
        press(harness, 'ctrl', True)
        harness.tick()
        press(harness, 'ctrl', False)
        harness.tick(12)
        for _ in range(40):
            # Host key repeat can start another retreat at ready pose 158.
            press(harness, 'R', False)
            press(harness, 'R', True)
            harness.tick()
            if scene.room_id != 28:
                break
        self.assertEqual(scene.room_id, 23, 'the camera stayed behind during repeated retreats')
        self.assertLess(scene.sequence_state.target_x, 80,
                        'the camera waited until the far wall in the next room')
        self.assertEqual(scene.sequence_state.source_sequence_id, 57)

    def catch_room14_floor(self, harness, x=270):
        # Last falling frame of the jump, before the vertical cut 14 -> 13.
        # The real Catch/AnimChar aligns the grip to floor 14:25 at X 281.
        scene = harness.scene
        scene.jump_to_room(13, row=2, x=x, facing=1)
        scene.physics.select(scene.sequence_runtime, 21)
        # At this absolute Y (446) Falling has already advanced past floor
        # 346. Supplying row 2 here bypassed that earlier floor crossing and
        # depended on the port cutting before Falling to manufacture a grip.
        scene.terrain_motion.row = 3
        scene.sequence_state.current_y = -20
        scene.sequence_state.vertical_velocity = 8
        scene.terrain_motion.falling = True
        scene.action = scene.sequence_state.action
        press(harness, 'shift', True)
        harness.tick()
        self.assertEqual(scene.room_id, 12)
        self.assertTrue(scene.native_ledge)
        return scene

    def test_the_falling_grabbed_floor_drops_the_prince_and_kills_the_guard(self):
        harness = self.harness(peaceful=False)
        scene = self.catch_room14_floor(harness)
        guard = scene.combat.active_guards()[0]
        self.assertTrue(guard.alive)
        collapsed = released = None
        for tick in range(40):
            harness.tick()
            if collapsed is None and scene.level_map.tile(13, 5, 2).kind == 0:
                collapsed = tick
            if released is None and not scene.native_ledge:
                released = tick
        self.assertIsNotNone(collapsed)
        self.assertIsNotNone(released, 'the Prince still hangs after his support has fallen')
        self.assertLessEqual(released, collapsed + 1)
        self.assertTrue(scene.shift_held, 'letting go must not require releasing Shift')
        self.assertFalse(scene.ledge_hanging)
        self.assertEqual(scene.terrain_motion.row, 1)
        self.assertTrue(scene.combat.player.alive)
        # Deliberate port behavior requested by the user: keep the debris
        # lethal here even though his Macintosh recording leaves the guard alive.
        self.assertFalse(guard.alive)
        self.assertTrue(is_dead_pose(2, 7, guard.state.action))

    def test_an_intact_temple_ledge_keeps_its_grip(self):
        harness = self.harness(peaceful=False)
        # The same geometry with a permanent floor must keep hanging.
        harness.scene.game.caverns.loose.tiles[13, 25] = 1, 0
        scene = self.catch_room14_floor(harness)
        harness.tick(24)
        self.assertEqual(scene.level_map.tile(13, 5, 2).kind, 1)
        self.assertTrue(scene.native_ledge)

    def run_onto_door(self, harness, *, shift):
        # Trap door 12:27, entered at a run from the west along row 2.
        scene = harness.scene
        scene.jump_to_room(11, row=2, x=column_left(4) + 25, facing=1)
        harness.tick(3)
        press(harness, 'R', True)
        for _ in range(40):
            harness.tick()
            if scene.level_map.tile(11, 7, 2).kind != 26:
                break
        self.assertEqual(scene.level_map.tile(11, 7, 2).kind, 0, 'the door never opened')
        press(harness, 'R', False)
        if shift:
            press(harness, 'shift', True)
        return scene

    def test_running_onto_a_trap_door_opens_it_and_drops_the_prince(self):
        harness = self.harness()
        scene = self.run_onto_door(harness, shift=False)
        door = scene.game.caverns.trapdoors.bank[0]
        self.assertEqual(door[7], 1, 'A door under his own column starts at phase 1')
        harness.tick(3)
        self.assertTrue(scene.terrain_motion.falling)

    def test_an_open_trap_door_cannot_be_grabbed(self):
        # IsLedge 4:3f58-3f6e. Holding Shift all the way down: without the
        # rule he caught the far edge of the door.
        harness = self.harness()
        scene = self.run_onto_door(harness, shift=True)
        for _ in range(12):
            harness.tick()
            self.assertFalse(scene.native_ledge or scene.ledge_hanging)
            if scene.terrain_motion.room != 11:
                break
        self.assertNotEqual(scene.terrain_motion.room, 11)

    def test_check_trap_door_admits_a_foot_on_the_floor_of_a_closed_door(self):
        # CheckTrapDoor 10:2540: FRAM bit 0x40, exact floor height, tile 26 with
        # a clear low foreground, any actor but the shadow (type 1).
        harness = self.harness()
        scene = harness.scene
        terrain, doors = scene.level_map, scene.game.caverns.trapdoors
        motion = SimpleNamespace(room=11, row=2)
        record = scene.frames[15]
        foot = SimpleNamespace(aux=record.aux | 0x40, offset_x=record.offset_x)
        x = column_left(7) + 25

        def actor(**changes):
            return SimpleNamespace(**{'actor_type': 2, 'target_x': x, 'facing': 1, 'current_y': 0,
                                      **changes})

        self.assertEqual(doors.check(terrain, motion, actor(actor_type=1), foot), ())
        self.assertEqual(doors.check(terrain, motion, actor(current_y=-1), foot), ())
        self.assertEqual(doors.check(terrain, motion, actor(),
                                     SimpleNamespace(aux=0, offset_x=record.offset_x)), ())
        self.assertEqual(terrain.tile(11, 7, 2).kind, 26)
        self.assertEqual(doors.check(terrain, motion, actor(), foot), (197,))
        self.assertEqual(terrain.tile(11, 7, 2).kind, 0)
        self.assertEqual(doors.bank[0][7], 1)

    def test_each_frame_checks_the_door_under_a_guard_too(self):
        # FrameAdv 2:6642 runs CheckTrapDoor for each opponent as well.
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=column_left(2) + 25, facing=1)
        harness.tick(2)
        doors = scene.game.caverns.trapdoors
        with patch.object(type(doors), 'check', return_value=()) as check:
            harness.tick()
        guard = scene.combat.active_guards()[0]
        self.assertIn(guard.state, [call.args[2] for call in check.call_args_list])

    def test_a_block_falling_into_the_next_room_kills_its_sleeping_guard(self):
        # Loose 14:25 over guard 13's column 5, the Prince above in room 14.
        # MakeRubble 5:3602-362c reaches the saved record; before, only actors
        # in the Prince's own bank were tested and the guard survived.
        harness = self.harness()
        scene = harness.scene
        scene.jump_to_room(13, row=1, x=column_left(1) + 25, facing=1)
        harness.tick(2)
        tile = scene.level_map.tile(13, 5, 2)
        self.assertEqual(tile.kind, 11)
        scene.game.caverns.loose.trigger(tile, force=1)
        for _ in range(60):
            harness.tick()
            if not scene.game.caverns.loose.falling:
                break
        guards = scene.combat.room_encounters[12][0]
        self.assertEqual(len(guards), 1)
        self.assertFalse(guards[0].alive)
        record = guards[0].guard_record
        self.assertEqual((record.sequence, record.cursor, record.pending), (22, 0, True))
        scene.jump_to_room(12, row=1, x=column_left(2) + 25, facing=1, reset_guards=False)
        harness.tick(12)
        self.assertEqual(guards[0].state.action, 185)
        self.assertFalse(guards[0].alive)
        self.assertFalse(guards[0].targetable)

    def test_a_block_falling_on_a_guard_in_his_own_room_still_kills_him(self):
        harness = self.harness(peaceful=False)
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=column_left(2) + 25, facing=1)
        harness.tick(2)
        guard = scene.combat.active_guards()[0]
        scene.game.caverns.loose.trigger(scene.level_map.tile(13, 5, 2), force=1)
        for _ in range(60):
            harness.tick()
            if not guard.alive:
                break
        self.assertFalse(guard.alive)

    def test_the_second_birdhead_of_a_room_lies_down(self):
        # GetOppDeadSeq on set 7: slot 1 is SEQS 191, pose 252. SEQS 195's
        # pose 228 is an upright frame in Birdhead.rsrc.
        harness = self.harness()
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=column_left(2) + 25, facing=1)
        harness.tick(2)
        combat = scene.combat
        guard = combat.active_guards()[0]
        guard.bank_slot = 1
        guard.state.select(22)
        guard.runtime.next_frame()
        self.assertEqual(guard.state.action, 185)
        combat._select_guard_corpse_pose(guard)
        self.assertEqual((guard.state.sequence_id, guard.state.action), (191, 252))
        art = scene.guard_art
        body = art.body(guard.state, guard.palette_variant)
        self.assertGreater(body.width, body.height)
        guard.state.select(195)
        guard.runtime.next_frame()
        upright = art.body(guard.state, guard.palette_variant)
        self.assertGreater(upright.height, upright.width)

    def test_a_room_record_restores_the_temple_corpse(self):
        harness = self.harness()
        scene = harness.scene
        scene.jump_to_room(12, row=1, x=column_left(2) + 25, facing=1)
        harness.tick(2)
        guard = scene.combat.active_guards()[0]
        self.assertTrue(GuardRoomRecord(22, 0, 0, False, 10).restore(guard, 1, opponent_set=7))
        self.assertEqual(guard.state.sequence_id, 191)
        self.assertFalse(guard.native_alive)

    def test_every_temple_screen_has_a_development_entry(self):
        # Before, all but the rooms with floor in column 9 refused the warp.
        for number in (10, 11, 12, 13):
            with self.subTest(level=number):
                harness = Harness(number, peaceful=True, draw=True)
                try:
                    scene = harness.scene
                    screens = scene.dev_screens()
                    self.assertGreaterEqual(len(screens), 26)
                    for label, room in screens.items():
                        scene.jump_to_screen(label)
                        self.assertEqual(scene.terrain_motion.room, room, label)
                finally:
                    harness.close()

    def test_a_temple_wall_trap_comes_out_of_the_wall(self):
        # Room 14 cell 22. Drawing commands alone do not show that the pieces
        # exist in Temple.rsrc or reach the frame, so check the pixels.
        harness = self.harness()
        scene = harness.scene
        terrain = scene.level_map
        scene.jump_to_room(13, row=1, x=column_left(1) + 25, facing=1)
        harness.tick(2)
        spikes = scene.game.caverns.spikes
        tile = terrain.tile(13, 2, 2)
        self.assertEqual(tile.kind, 2)
        spikes.trigger(tile)
        harness.tick(1)
        key = 13, 22
        self.assertTrue(spikes.foreground[key] & 255)
        for front in (False, True):
            commands = list(spikes.drawing_commands(terrain, 13, front, temple=True))
            self.assertEqual(len(commands), 1)
            self.assertGreaterEqual(commands[0][1], 3604)
        rest = scene.background.crop((100, 270, 240, 370)).tobytes()
        spikes.foreground[key] = 3
        drawn = scene.level_renderer.animated_layer(
            scene.background.copy(), 13, None, caverns=scene.game.caverns)
        self.assertNotEqual(drawn.crop((100, 270, 240, 370)).tobytes(), rest)


if __name__ == '__main__':
    unittest.main()
