"""Reported post-alpha scenarios exercised through the scene host."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.paths import ASSET_DIR
from pop2.story_progress import MESSAGE_FRAMES


@unittest.skipUnless((ASSET_DIR / 'caverns_entry.json').is_file(), 'Imported game required')
class CavernEntryReplayTests(unittest.TestCase):
    @unittest.skipUnless((ASSET_DIR / 'caverns_level5.json').is_file(), 'Imported level-five resources required')
    def test_running_out_of_room_seven_matches_the_macintosh_left_edge(self):
        from tools.audit_temple_routes import Harness, press

        with closing(Harness(5, peaceful=False, draw=True)) as harness:
            scene = harness.scene
            scene.cave_ambience_enabled = False
            scene.advance_animation_now = lambda: None
            scene.present_viewport = lambda: None
            scene.jump_to_room(6, 0, 61, 0)
            press(harness, 'L', True)
            harness.tick(8)
            self.assertEqual((scene.room_id, scene.player_x, scene.player_floor_y(), scene.action),
                             (6, 4, 106, 8))
            crop = scene.screenshot_viewport.crop((0, 30, 46, 95)).convert('RGB')
        # Macintosh bridge checkpoint replay, update 316. The crop
        # ends above the port's approved floor artwork.
        self.assertEqual(sha256(crop.tobytes()).hexdigest(),
                         '85f349e03fa5499074ad0c3026073b3924586a1739aa96f9567b0978b39b359d')

    def test_level_three_landings_chain_directly_into_running(self):
        from tools.audit_temple_routes import Harness
        from tools.replay_early_campaign import read_tape
        from tools.replay_temple_human import play_tape

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level3-entry-landing.rle'
        masks = read_tape(route, 85)
        with closing(Harness(3, peaceful=False, draw=False)) as harness:
            harness.number = 3
            harness.scene.cave_ambience_enabled = False
            advance = harness.tick
            observed = []

            def sample():
                advance()
                state = harness.scene.sequence_state
                observed.append((harness.scene.room_id + 1, state.target_x, state.action, state.source_sequence_id))

            with patch.object(harness, 'tick', side_effect=sample):
                play_tape(harness, masks)
            # v0.7 consumes held forward on the first standing update.
            self.assertEqual(observed[57:59], [(4, 431, 119, 20), (4, 434, 1, 1)])
            self.assertEqual(observed[80:82], [(4, 501, 119, 49), (4, 504, 1, 1)])

    def test_level_three_darts_flash_then_draw_the_death_track_on_the_next_update(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        roof, desert, cave, darts = [read_tape(tapes / filename, 16000) for filename in (
            'level1-windows.rle', 'level2-windows.rle', 'level3-entry-landing.rle', 'level3-darts.rle')]
        with TemporaryDirectory() as output:
            replay = record(Path(output), [roof, desert, cave + darts], desert_seed=20, answer_manual=True)
        cave_frames = [row for row in replay['frames'] if row['level'] == 3]
        for update, expected in {
            109: (16, 191, 9, 8, 1, 1),
            110: (16, 198, 10, 0, 1, 1),
            124: (16, 462, 8, 0, 85, 0),
            125: (16, 462, 179, 0, 85, 0),
        }.items():
            with self.subTest(update=update):
                row = cave_frames[update]
                self.assertEqual(tuple(row[k] for k in ('room', 'x', 'pose', 'mode', 'sequence', 'life')), expected)

    def test_level_three_grip_timer_counts_the_first_catch_update(self):
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level3-windows-responsive.rle'
        with TemporaryDirectory() as output:
            frames = record(Path(output), [read_tape(route, 501)], start_level=3,
                            seed=1887409215)['frames']

        for update, expected in (
                (482, (18, 336, 106, 80)), (483, (18, 332, 106, 91)),
                (493, (18, 332, 106, 91)), (494, (18, 332, 106, 135)),
                (500, (17, 355, 346, 141))):
            with self.subTest(update=update):
                self.assertEqual(tuple(frames[update][key] for key in ('room', 'x', 'y', 'pose')), expected)

    def test_level_three_room_22_keeps_drift_until_the_second_wall_bump(self):
        from tools.replay_early_campaign import player_state, read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level3-both-upgrades-responsive.rle'

        def sample(scene, frame, mask):
            row = player_state(scene, frame, mask)
            state = scene.sequence_state
            row['velocity'] = (state.horizontal_velocity, state.vertical_velocity)
            return row

        with TemporaryDirectory() as output, patch('tools.replay_early_campaign.player_state', side_effect=sample):
            frames = record(Path(output), [read_tape(route, 1051)], start_level=3, seed=1884838136)['frames']

        for update, expected in {
            834: (206, 106, 107, (3, 0)),
            892: (138, 98, 102, (3, 0)),
            894: (140, 126, 104, (3, 0)),
            895: (147, 153, 105, (0, 6)),
            896: (147, 186, 106, (2, 33)),
            897: (145, 225, 106, (2, 39)),
            898: (141, 226, 107, (2, 0)),
        }.items():
            with self.subTest(update=update):
                row = frames[update]
                self.assertEqual(row['room'], 22)
                self.assertEqual(tuple(row[key] for key in ('x', 'y', 'pose', 'velocity')), expected)
        self.assertEqual(tuple(frames[-1][key] for key in ('room', 'x', 'life', 'capacity')), (20, 455, 5, 5))

    def test_level_four_gate_bump_finishes_before_the_prince_falls(self):
        from PIL import Image
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level4-gate-bump.rle'
        with TemporaryDirectory() as output:
            path = Path(output)
            replay = record(path, [read_tape(route, 64)], start_level=4, capture=((52, 55),))
            # The leading shin and boot stay planted for two updates,
            # clear of the moving gate. The rest of the pose keeps moving.
            leading_leg = (261, 325, 284, 354)
            with Image.open(path / 'w0052.png') as contact, Image.open(path / 'w0053.png') as hold:
                self.assertEqual(contact.crop(leading_leg).tobytes(), hold.crop(leading_leg).tobytes())
                # The trailing hand opens and the other boot drops.
                for point, colour in (((229, 307), (220, 141, 70)), ((236, 332), (220, 92, 17))):
                    self.assertNotEqual(contact.getpixel(point)[:3], colour)
                    self.assertEqual(hold.getpixel(point)[:3], colour)
            # The sole meets the slope at the heel and then just the toe.
            # The rear hand rises behind the shoulder as the Prince reaches.
            # Both arm silhouettes retain their fuller upper edge.
            boot = (220, 92, 17)
            sole = (19, 19, 20)
            for frame, point, colour in (
                (52, (284, 343), boot), (53, (284, 343), boot),
                (52, (277, 350), sole), (52, (277, 351), (74, 41, 41)),
                (54, (272, 349), boot), (54, (272, 350), sole), (54, (272, 351), (123, 90, 82)),
                (54, (213, 306), (220, 141, 70)), (55, (212, 303), (253, 170, 98)),
                (55, (263, 310), (220, 141, 70)),
                (54, (234, 300), (220, 141, 70)), (54, (260, 312), (220, 141, 70)),
                (55, (229, 306), (220, 141, 70)), (55, (259, 312), (220, 141, 70)),
            ):
                with self.subTest(frame=frame, point=point), Image.open(path / f'w{frame:04}.png') as image:
                    self.assertEqual(image.getpixel(point)[:3], colour)
        # Native level-4 entry updates 51–59: gate contact, three bump
        # poses, the fall and the catch after entering the room below.
        frames = replay['frames'][51:60]
        self.assertEqual([tuple(row[key] for key in ('room', 'x', 'y', 'pose')) for row in frames], [
            (2, 284, 339, 43),
            (2, 279, 346, 50),
            (2, 279, 346, 51),
            (2, 279, 346, 52),
            (2, 259, 365, 102),
            (2, 260, 376, 103),
            (2, 257, 393, 104),
            (2, 262, 416, 105),
            (4, 285, 106, 80),
        ])

    def test_level_four_exit_uses_the_opponent_height_for_the_front_staircase(self):
        from PIL import Image
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level4-windows.rle'
        expected = (
            '4047b3ee1bfc1e82030df44ad1a712771f62f2787bddbc5e6d017712f0e6ff35',
            'e3b7d035f015d541202d429f60c9b39f95ca074614e1ebae25d70fa5f7226aa2',
        )
        with TemporaryDirectory() as output:
            path = Path(output)
            replay = record(path, [read_tape(route, 1172)], start_level=4, seed=831266149,
                            capture=((1170, 1171),))
            for frame, digest in zip(replay['frames'][1170:1172], expected):
                with self.subTest(pose=frame['pose']):
                    self.assertEqual(frame['room'], 22)
                    with Image.open(path / f"w{frame['frame']:04}.png") as viewport:
                        crop = viewport.crop((216, 245, 285, 340)).convert('RGB')
                    self.assertEqual(sha256(crop.tobytes()).hexdigest(), digest)

    @unittest.skipUnless((ASSET_DIR / 'caverns_level5.json').is_file(), 'Imported level-five resources required')
    def test_level_five_middle_gate_slip_keeps_the_spike_timing(self):
        from PIL import Image
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level5-wall-spike.rle'
        # A vertical jump before the run moves the takeoff far enough right
        # for the last stride to reach the second gate above the spikes.
        masks = read_tape(route, 178) + [4] * 4 + [0] * 18 + [2] * 10 + [22] * 3 + [18] * 18
        with TemporaryDirectory() as output:
            path = Path(output)
            replay = record(path, [masks], start_level=5, capture=((220, 223),))
            # The heel holds, then the toe slips and the trailing arm rises.
            for frame, point, colour in (
                (220, (379, 230), (19, 19, 20)), (221, (379, 230), (19, 19, 20)),
                (222, (374, 229), (220, 92, 17)), (223, (331, 186), (220, 141, 70)),
            ):
                with self.subTest(frame=frame), Image.open(path / f'w{frame:04}.png') as image:
                    self.assertEqual(image.getpixel(point)[:3], colour)

        frames = replay['frames'][219:227]
        self.assertEqual([(f['pose'], f['x'], f['y']) for f in frames], [
            (43, 385, 219), (50, 381, 226), (51, 381, 226), (52, 381, 226),
            (102, 361, 245), (103, 362, 256), (104, 359, 273), (188, 337, 346),
        ])
        self.assertEqual((frames[-1]['room'], frames[-1]['death_method']), (2, 4))

    def test_level_five_wall_bump_then_spike_death_on_the_catch(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        with TemporaryDirectory() as output:
            masks = read_tape(tapes / 'level5-wall-spike.rle', 201)
            replay = record(Path(output), [masks], start_level=5, clock_after_keys=True)

        self.assertEqual([
            tuple(frame[key] for key in ('room', 'x', 'y', 'pose', 'sequence', 'life'))
            for frame in replay['frames'][195:200]
        ], [
            (2, 370, 246, 102, 21, 3),
            (2, 357, 259, 102, 45, 3),
            (2, 357, 270, 103, 45, 3),
            (2, 355, 287, 104, 45, 3),
            (2, 337, 346, 188, 54, 0),
        ])
        self.assertEqual(replay['frames'][199]['death_method'], 4)

    def test_level_five_carpet_boards_from_crouch_and_crashes_at_the_ceiling(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        with TemporaryDirectory() as output:
            masks = read_tape(tapes / 'level5-carpet-crash-responsive.rle', 425)
            frames = record(Path(output), [masks], start_level=5, clock_after_keys=True)['frames']

        samples = {
            385: (206, 346, 132, 40, 1, 0),
            386: (209, 346, 107, 50, 1, 0),
            388: (222, 346, 109, 50, 1, 0),
            389: (248, 346, 296, 128, 1, 0),
            392: (248, 346, 296, 128, 1, 0),
            393: (248, 346, 295, 128, 1, 0),
            422: (248, 39, 295, 129, 1, 0),
            423: (248, 39, 295, 129, 0, 9),
        }
        for update, expected in samples.items():
            with self.subTest(update=update):
                frame = frames[update]
                self.assertEqual(frame['room'], 3)
                self.assertEqual(tuple(frame[key] for key in
                                       ('x', 'y', 'pose', 'sequence', 'life', 'death_method')),
                                 expected)

    def test_cavern_recovery_chains_buffered_moves(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        for level, filename, expected in (
                (3, 'level3-modifier-recovery.rle', {
                    81: (4, 501, 119, 49), 82: (4, 503, 121, 40),
                    93: (16, 29, 132, 40), 94: (16, 29, 67, 14),
                    112: (16, 45, 15, 0), 113: (16, 48, 1, 1),
                }),
                (3, 'level3-route.rle', {
                    151: (16, 493, 7, 4), 152: (16, 493, 53, 13),
                }),
                (3, 'level3-both-upgrades-responsive.rle', {
                    225: (3, 507, 33, 3), 226: (3, 508, 1, 1),
                    576: (14, 159, 85, 11), 577: (14, 156, 67, 24),
                }),
                (5, 'level5-carpet-crash.rle', {
                    131: (2, 18, 33, 3), 132: (2, 18, 121, 40),
                }),
        ):
            with self.subTest(level=level, tape=filename), TemporaryDirectory() as output:
                masks = read_tape(tapes / filename, max(expected) + 1)
                rows = record(Path(output), [masks], start_level=level)['frames']
                for update, pose in expected.items():
                    self.assertEqual(tuple(rows[update][key] for key in ('room', 'x', 'pose', 'sequence')),
                                     pose, f'update {update}')


    def test_cavern_shift_and_arrow_release_together_after_turning(self):
        from tools.replay_early_campaign import read_tape, record

        tape = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level3-both-upgrades-responsive.rle'
        prefix = read_tape(tape, 430) + [1] * 8 + [0] * 15 + [18] * 12
        for mask, expected in ((0, (297, 15)), (2, (300, 1))):
            with self.subTest(mask=mask), TemporaryDirectory() as output:
                frames = record(Path(output), [prefix + [mask]], start_level=3)['frames']
                self.assertEqual((frames[464]['room'], frames[464]['x'], frames[464]['pose']),
                                 (10, 297, 15))
                self.assertEqual((frames[465]['x'], frames[465]['pose']), expected)


@unittest.skipUnless((ASSET_DIR / 'ruins_level6.json').is_file(), 'Imported game required')
class RuinsBorderJumpTests(unittest.TestCase):
    def test_scheduled_sword_draw_advances_opponents_on_the_due_update(self):
        from pop2.control_mapping import SWORD_DRAW_SEQUENCE
        from tools.audit_temple_routes import Harness

        with closing(Harness(8, peaceful=False)) as harness:
            scene = harness.scene
            scene.jump_to_room(23, 2, 479, 0)
            scene.start_sequence(SWORD_DRAW_SEQUENCE)
            harness.tick()
            self.assertEqual(scene.action, 207)
            before = scene.combat.last_guard_at
            self.assertIsNotNone(before)
            start = harness.save()
            with patch.object(scene.root, 'after', return_value='scheduled-draw') as timer, \
                    patch.object(scene, 'schedule_spare_work'):
                type(scene).schedule_next_animation(scene)
                callback = timer.call_args.args[1]
                harness.clock.now += .085
                callback()
            self.assertEqual(scene.action, 208)
            self.assertGreater(scene.combat.last_guard_at, before)

            harness.restore(start)
            harness.clock.now += .085
            scene.advance_animation()
            self.assertEqual(scene.action, 208)
            self.assertEqual(scene.combat.last_guard_at, before)

    def test_left_stair_song_starts_on_pose_224_and_continues_through_exit(self):
        from pop2.audio import AudioEngine
        from tests.test_audio import TimedPlayback
        from tools.audit_temple_routes import Harness

        with closing(Harness(6)) as harness:
            scene = harness.scene
            scene.jump_to_room(15, 2, 159, 0)
            scene.game.caverns.plates.foreground[(15, 22)] = 79
            audio = scene.audio = AudioEngine(playback=object())
            playback = audio.playback = TimedPlayback(audio.cues)
            self.assertTrue(scene.start_cavern_exit())

            for _ in range(40):
                if scene.action == 224:
                    break
                harness.tick()
            self.assertEqual(scene.action, 224)
            self.assertFalse(audio.song_playing(124))

            harness.tick()
            self.assertEqual(scene.action, 225)
            self.assertFalse(scene.level_complete)
            self.assertTrue(audio.song_playing(124))

            playback.advance(.5)
            for _ in range(40):
                if scene.level_complete:
                    break
                harness.tick()
            self.assertTrue(scene.level_complete)
            self.assertEqual(scene.game.exit.song, 124)
            self.assertAlmostEqual(playback.remaining['music'], audio.cues[124]['duration'] - .5)

    def test_ruins_wall_stop_accepts_held_forward_on_solid_ground(self):
        from tools.replay_early_campaign import read_tape, record

        tape = (Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
                / 'level8-throne-same-app-exit-macintosh.rle')
        with TemporaryDirectory() as output:
            frames = record(Path(output), [read_tape(tape, 181)], start_level=8,
                            seed=1196577179, clock_after_keys=True, scheduled_guards=True)['frames']
        for update, expected in ((178, (366, 52, 47)), (179, (368, 121, 30)), (180, (370, 122, 30))):
            state = frames[update]
            self.assertEqual(state['room'], 4)
            self.assertEqual((state['x'], state['pose'], state['sequence']), expected, f'update {update}')

    def test_short_landing_consumes_jump_or_run_on_the_first_ready_update(self):
        from tools.audit_temple_routes import Harness
        from tools.replay_temple_human import play_tape

        # Measured in v0.7 with the same room, last landing pose and key mask.
        for level, room, row, x, mask, expected in (
                (3, 14, 2, 159, 4, (156, 67)), (3, 14, 2, 159, 0, (159, 15)),
                (3, 16, 1, 45, 2, (48, 1)),
                (6, 9, 0, 396, 2, (399, 1)), (6, 9, 0, 396, 0, (396, 15))):
            with self.subTest(level=level, room=room, mask=mask), closing(Harness(level)) as harness:
                scene = harness.scene
                harness.number = level
                scene.cave_ambience_enabled = False
                scene.jump_to_room(room - 1, row, x, 1)
                scene.start_sequence(11)
                for _ in range(5):
                    scene.sequence_runtime.next_frame()
                scene.action = scene.sequence_state.action
                self.assertEqual(scene.action, 85)
                scene.player_x = scene.sequence_state.current_x = scene.sequence_state.target_x = x
                scene.begin_waiting_controls(1)
                play_tape(harness, [mask])
                self.assertEqual((scene.player_x, scene.action), expected)

    def test_room8_catch_releases_into_the_scythe_after_the_ledge_falls(self):
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level7-checkpoint2-windows.rle'
        with TemporaryDirectory() as output:
            frames = record(Path(output), [read_tape(route, 2158)], start_level=7,
                            clock_after_keys=True)['frames']

        for update, expected in (
                (2153, (224, 176, 105, 0)), (2154, (234, 226, 80, 0)),
                (2155, (230, 226, 91, 0)), (2156, (240, 226, 267, 5)),
                (2157, (239, 226, 268, 5))):
            with self.subTest(update=update):
                frame = frames[update]
                self.assertEqual((frame['room'], frame['checkpoint']), (8, 2))
                self.assertEqual(tuple(frame[key] for key in ('x', 'y', 'pose', 'death_method')),
                                 expected)

    def test_ruins_vertical_landing_preserves_held_and_released_queued_jump(self):
        from tools.audit_temple_routes import Harness, press
        from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

        for held in (False, True):
            with self.subTest(held=held), closing(Harness(8)) as harness:
                scene = harness.scene
                scene.cave_ambience_enabled = False
                scene.jump_to_room(0, 2, 43, 0)
                scene.advance_animation_now = lambda: None
                chord = [key for key in SAMPLE_EDGE_ORDER if KEY_BITS[key] & 20]
                for key in chord:
                    press(harness, key, True)
                harness.tick(21)
                self.assertEqual((scene.player_x, scene.action), (27, 84))
                self.assertEqual(scene.sequence_state.source_sequence_id, 0)
                if not held:
                    for key in chord:
                        press(harness, key, False)
                for expected in ((30, 85), (30, 67), (30, 68)):
                    harness.tick()
                    self.assertEqual((scene.player_x, scene.action), expected)

    def test_room28_draw_starts_as_crouch_recovery_finishes(self):
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level7-windows.rle'
        approach = read_tape(route, 1270)
        for last_mask in (0, 32):
            with self.subTest(held=bool(last_mask)), TemporaryDirectory() as output:
                frames = record(Path(output), [approach + [32, last_mask]], start_level=7,
                                clock_after_keys=True)['frames']
                for update, expected in (
                        (1269, (414, 119, False)), (1270, (420, 207, True)), (1271, (420, 208, True))):
                    frame = frames[update]
                    self.assertEqual(frame['room'], 28)
                    self.assertEqual(tuple(frame[key] for key in ('x', 'pose', 'sword_drawn')),
                                     expected, f'update {update}')

    def test_level_eight_crouch_recovery_chains_into_jumping_or_running(self):
        from tools.replay_early_campaign import read_tape, record

        route = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level8-windows.rle'
        with TemporaryDirectory() as output:
            frames = record(Path(output), [read_tape(route, 412)], start_level=8,
                            seed=1180522138, clock_after_keys=True)['frames']
        for update, expected in (
                (82, (4, 329, 119)), (83, (4, 329, 15)), (84, (4, 325, 16)),
                (387, (20, 321, 119)), (388, (20, 318, 1)), (389, (20, 317, 2)),
                (410, (22, 499, 11))):
            with self.subTest(update=update):
                self.assertEqual(tuple(frames[update][key] for key in ('room', 'x', 'pose')), expected)

    def test_ruins_playable_routes_chain_actions_at_the_first_ready_update(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        for level, seed, clock_after_keys, filename, expected in (
                (6, 1884838136, False, 'level6-sword-windows.rle', {
                    89: (1, 11, 14, 4), 90: (1, 31, 53, 13),
                }),
                (7, 1, False, 'level7-room22-windows.rle', {
                    165: (30, 214, 33, 3), 166: (30, 212, 67, 14),
                }),
                (7, 1, True, 'level7-windows.rle', {
                    210: (30, 413, 33, 3), 211: (30, 413, 121, 40),
                    222: (30, 449, 132, 40), 223: (30, 411, 67, 24),
                    479: (11, 180, 33, 3), 480: (11, 178, 121, 42),
                    491: (11, 220, 132, 42),
                    492: (11, 207, 67, 24),
                }),
                (8, 1, False, 'level8-room12-windows.rle', {
                    47: (13, 380, 119, 49), 48: (13, 380, 67, 28),
                }),
                (9, 1, True, 'level9-room8-windows.rle', {
                    207: (5, 431, 14, 1), 208: (5, 411, 53, 13),
                    556: (6, 245, 263, 124), 557: (6, 243, 1, 1),
                    558: (6, 242, 2, 1), 601: (6, 5, 8, 1),
                    602: (8, 501, 9, 1),
                }),
        ):
            with self.subTest(level=level), TemporaryDirectory() as output:
                masks = read_tape(tapes / filename, max(expected) + 1)
                frames = record(Path(output), [masks], start_level=level, seed=seed,
                                clock_after_keys=clock_after_keys)['frames']
                for update, expected_pose in expected.items():
                    frame = frames[update]
                    self.assertEqual(tuple(frame[key] for key in ('room', 'x', 'pose', 'sequence')),
                                     expected_pose, f'update {update}')

    def test_the_room12_head_continues_through_both_level8_room_cuts(self):
        from tools.replay_early_campaign import read_tape, record

        tapes = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        with TemporaryDirectory() as output:
            masks = read_tape(tapes / 'level8-checkpoint.rle', 366)
            frames = record(Path(output), [masks], start_level=8, seed=356842194,
                            clock_after_keys=True)['frames']

        self.assertEqual(frames[329]['rng'], 1964764202)
        for update, expected in {
            329: (2, 146, 166),
            330: (12, 632, 165),
            331: (12, 629, 165),
            332: (12, 621, 166),
            358: (20, 591, 165),
            362: (20, 491, 165),
        }.items():
            with self.subTest(update=update):
                frame = frames[update]
                self.assertEqual([(actor['room'], actor['x'], actor['pose'])
                                  for actor in frame['opponents'] if actor['actor'] == 8], [expected])

        for update, expected in {362: (447, 10, 2, 0), 363: (425, 172, 1, 0),
                                 365: (407, 179, 0, 6)}.items():
            with self.subTest(update=update):
                frame = frames[update]
                self.assertEqual(tuple(frame[key] for key in ('x', 'pose', 'life', 'death_method')), expected)

    def test_the_prince_is_visible_through_the_top_after_the_ruins_floor_breaks(self):
        from PIL import Image

        from pop2.caverns import room_assets
        from tools.audit_temple_routes import Harness, press

        # Level 6 native room 17, below the breakable floor in room 4.
        # Exercise the previous exporter's static records even when the
        # installed assets predate that section.
        program = room_assets(6, 16)[0]
        resting_border = {'16': [
            ['back', 3509, 40, 100, 0, 0, [0, 102, 5, 142], 4, 2, -1],
            ['front', 3518, 102, 5, 16, -1, [0, 102, 5, 153], 4, 2, -1],
        ]}
        harness = Harness(6, draw=True)
        scene = harness.scene
        scene.cave_ambience_enabled = False
        scene.present_viewport = lambda: None
        sprite_for = scene.player_sprite

        def marker(*args, **kwargs):
            sprite = sprite_for(*args, **kwargs)
            painted = Image.new('RGBA', sprite.size, 'magenta')
            painted.putalpha(sprite.getchannel('A'))
            return painted

        try:
            with patch.dict(program, border_redraw=resting_border), patch.object(scene, 'player_sprite', marker):
                scene.jump_to_room(16, row=0, x=111, facing=1, redraw=False)
                harness.tick(3)
                press(harness, 'up', True)
                observations = []
                for tick in range(12):
                    if tick == 2:
                        press(harness, 'up', False)
                    harness.tick()
                    if scene.action in (78, 79):
                        above = scene.level_map.tile(16, 2, -1).kind
                        strip = scene.screenshot_viewport.crop((1, 0, 511, 5)).convert('RGB')
                        pixels = sum(count for count, color in strip.getcolors(2550) if color == (255, 0, 255))
                        observations.append((scene.action, above, pixels))
                self.assertEqual(observations, [(78, 15, 0), (79, 0, 42)])
        finally:
            harness.close()


@unittest.skipUnless((ASSET_DIR / 'ruins_level6.json').is_file(), 'Imported game required')
class PlaytestSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)

    def test_space_displays_running_campaign_time_in_ruins_even_after_teleport(self):
        scene = self.scene
        for number in (6, 7, 8, 9):
            with self.subTest(level=number):
                scene.load_level(number)
                scene.game.story.tree_stage = 1
                scene.game.story.minutes = 65
                scene.jump_to_room(3, 2, 180, 1)
                scene.dev_key_press(SimpleNamespace(keysym='space', state=0))
                self.assertEqual(scene.time_message, '65 Minutes Left')
                self.assertEqual(scene.time_message_frames, MESSAGE_FRAMES)
                self.assertEqual(scene.game.story.minutes, 65)
                scene.dev_key_release(SimpleNamespace(keysym='space'))

    def test_space_does_not_start_the_deferred_campaign_clock(self):
        scene = self.scene
        scene.load_level(3)
        scene.dev_key_press(SimpleNamespace(keysym='space', state=0))
        self.assertIsNone(scene.time_message)
        self.assertFalse(scene.game.story.clock_started)

    def test_space_used_to_resume_pause_does_not_also_request_the_clock(self):
        scene = self.scene
        scene.load_level(6)
        scene.game.story.tree_stage = 1
        scene.set_paused(True)
        event = SimpleNamespace(keysym='space', state=0)
        scene.dev_key_press(event)
        self.assertFalse(scene.paused)
        self.assertIsNone(scene.time_message)
        scene.dev_key_press(event)
        self.assertIsNone(scene.time_message)
        scene.dev_key_release(event)
        scene.dev_key_press(event)
        self.assertIsNotNone(scene.time_message)

    def test_inverted_run_jump_starts_while_physical_down_is_still_held(self):
        from tests.test_terrain import RooftopSceneTests
        scene = self.scene
        traces = []
        for flipped in (False, True):
            scene.load_level(6)
            scene.peaceful = True
            scene.jump_to_room(7, 1, 300, 1)
            scene.game.caverns.potions.flip_timer = 100 if flipped else 0
            scene.sync_flipped_controls()
            scene.in_animation_tick = True
            scene.horizontal_key(None, 1, True)
            RooftopSceneTests.tick(self, 4)
            if flipped:
                scene.set_key_state('down', True)
            else:
                scene.up_key(None)
            trace = []
            for _ in range(8):
                RooftopSceneTests.tick(self)
                trace.append((scene.sequence_state.source_sequence_id, scene.action))
            traces.append(trace)
            self.assertTrue(scene.up_held)
        self.assertEqual(traces[0], traces[1])
        self.assertTrue(any(sequence == 4 for sequence, _action in traces[1]))

    def test_inverted_jump_press_during_a_jump_matches_the_upright_handler(self):
        scene = self.scene
        requests = []
        for flipped in (False, True):
            scene.load_level(6)
            scene.jump_to_room(7, 1, 300, 1)
            scene.game.caverns.potions.flip_timer = 100 if flipped else 0
            scene.sync_flipped_controls()
            scene.in_animation_tick = True
            scene.held_directions = [1]
            scene.horizontal_input = 1
            scene.run_active = True
            scene.up_held = True
            scene.start_sequence(4)
            scene.sequence_runtime.next_frame()
            # A real takeoff consumes its held Up. Supply the release before
            # testing a new press in the arc, in physical key coordinates.
            scene.set_key_state('down' if flipped else 'up', False)
            if flipped:
                scene.set_key_state('down', True)
            else:
                scene.up_key(None)
            requests.append(scene.directional_input)
        self.assertLess(requests[0].up, 0)
        self.assertEqual(requests[0], requests[1])

    def test_room4_reach_and_catch_preserve_the_macintosh_hands(self):
        from tests.test_terrain import RooftopSceneTests
        from pop2.scene_prototype import ROOM_ORIGIN_X
        scene = self.scene
        scene.load_level(6)
        scene.peaceful = True
        # The supplied Macintosh/port recordings have already lost these
        # loose slabs. Intact slabs prevent this jump from reaching the edge.
        for cell in (12, 13, 22, 23):
            scene.game.caverns.loose.tiles[3, cell] = (0, 3)
            scene.game.caverns.loose.cleared.add((3, cell))
        scene.jump_to_room(3, 2, 108, 0)
        scene.in_animation_tick = True
        scene.up_key(None)
        scene.start_jump_if_needed()
        hands = {79: (250, 168, 97, 255), 80: (220, 141, 70, 255),
                 91: (250, 168, 97, 255)}
        seen = set()
        for _ in range(40):
            RooftopSceneTests.tick(self)
            if scene.action in hands:
                with self.subTest(pose=scene.action):
                    self.assertEqual((scene.player_x, scene.terrain_motion.row,
                                      scene.sequence_state.facing), (122, 2, 0))
                    # The fingers and forearm cross the perspective slab in
                    # the original video; the former full-surface mask erased
                    # both, including pixels below the logical floor plane.
                    self.assertEqual(scene.native_viewport.getpixel((124, 224)),
                                     hands[scene.action])
                    self.assertNotEqual(scene.native_viewport.getpixel((125, 230)),
                                        scene.background.getpixel((125 - ROOM_ORIGIN_X, 230)))
                seen.add(scene.action)
            if scene.action == 135:
                scene.set_key_state('up', False)
        self.assertEqual(seen, set(hands))
        self.assertEqual((scene.action, scene.terrain_motion.row), (15, 1))
        self.assertFalse(scene.ledge_hanging or scene.terrain_motion.falling)

    def begin_room8_descent(self, modifier='shift'):
        scene = self.scene
        scene.load_level(6)
        scene.peaceful = True
        scene.jump_to_room(7, 1, 245, 1)
        scene.in_animation_tick = True
        scene.shift_held = scene.down_held = True
        self.assertTrue(scene.start_native_descent())
        scene.set_key_state('down', False)
        if modifier == 'ctrl':
            scene.set_key_state('ctrl', True)
            scene.set_key_state('shift', False)
        return scene

    def test_room8_swing_hides_the_turban_above_the_native_clip_top(self):
        from PIL import ImageChops
        from tests.test_terrain import RooftopSceneTests
        from pop2.scene_prototype import ROOM_ORIGIN_X

        scene = self.begin_room8_descent()
        seen = set()
        for _ in range(50):
            RooftopSceneTests.tick(self)
            if scene.sequence_state.animation_state != 2 or not 87 <= scene.action <= 99:
                continue
            scenery = scene.room_cache[7].flattened().convert('RGB')
            viewport = scene.native_viewport.convert('RGB')
            with self.subTest(pose=scene.action):
                # Original ClipChar raises the top to245 here. In particular
                # pose87's blue pixels at viewport(222,236..239) must vanish.
                self.assertEqual(viewport.crop((221 + ROOM_ORIGIN_X, 221,
                                                 260 + ROOM_ORIGIN_X, 245)).tobytes(),
                                 scenery.crop((221, 221, 260, 245)).tobytes())
                self.assertIsNotNone(ImageChops.difference(
                    viewport.crop((221 + ROOM_ORIGIN_X, 245, 260 + ROOM_ORIGIN_X, 320)),
                    scenery.crop((221, 245, 260, 320))).getbbox())
            seen.add(scene.action)
        self.assertEqual(seen, set(range(87, 100)))

    def test_room8_grip_expiry_falls_without_catching_the_same_ledge_again(self):
        from unittest.mock import patch
        from tests.test_terrain import RooftopSceneTests

        for modifier in ('shift', 'ctrl'):
            with self.subTest(modifier=modifier):
                scene = self.begin_room8_descent(modifier)
                expired, catches, release = False, [], []
                with patch.object(scene, 'render'):
                    for _ in range(80):
                        RooftopSceneTests.tick(self)
                        state = scene.sequence_state
                        expired |= state.sequence_mode == 11
                        if scene.action == 80:
                            catches.append((scene.room_id, scene.player_x))
                        if state.source_sequence_id == 99 and state.animation_state == 3:
                            release.append(scene.action)
                self.assertTrue(expired)
                self.assertEqual(catches, [])
                # SEQS99's three mode-3 poses81 are release motion. CheckFloor
                # 5:1254-1268 cannot call Catch during those frames.
                self.assertEqual(release, [81, 81, 81])
                self.assertFalse(scene.native_ledge or scene.terrain_motion.falling)
                self.assertEqual((scene.room_id, scene.terrain_motion.row), (3, 2))
                self.assertTrue(scene.terrain_motion.dead)


if __name__ == '__main__':
    unittest.main()
