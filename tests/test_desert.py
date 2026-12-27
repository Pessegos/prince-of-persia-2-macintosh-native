from hashlib import sha256
import random
import struct
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

from pop2.copy_protection import CopyProtection
from pop2.intro import MAC_TICKS_PER_SECOND
from pop2.desert_state import DesertState, Stone
from pop2.paths import ASSET_DIR
from pop2.window_controls import WindowControls


class StoneTests(unittest.TestCase):
    def state(self, column, pose=15):
        return SimpleNamespace(target_x=column * 51 + 26, facing=1, action=pose)

    record = SimpleNamespace(offset_x=0, aux=0)

    def test_auto_raise_waits_for_native_delay_then_stops_at_thirteen(self):
        stone = Stone(delay=21)
        for _ in range(21):
            stone.advance()
        self.assertEqual(stone.phase, 0)
        for _ in range(30):
            stone.advance()
        self.assertEqual((stone.phase, stone.direction), (13, 0))

    def test_sinking_cancels_delayed_rise(self):
        stone = Stone(delay=24)
        stone.sink()
        for _ in range(50):
            stone.advance()
        self.assertEqual((stone.phase, stone.delay, stone.direction), (0, 0, 0))

    def test_leaving_a_stone_sinks_it_but_airborne_poses_do_not_update_contact(self):
        desert = DesertState(marked_stone=5, stones=[Stone(13, 0, 0) for _ in range(6)], room=0)
        desert.advance(0, self.state(2), self.record)
        desert.advance(0, self.state(3, 52), self.record)
        self.assertEqual(desert.last_column, 2)
        self.assertEqual(desert.stones[0].phase, 13)
        self.assertIn(53, desert.advance(0, self.state(3), self.record))
        self.assertEqual(desert.stones[0].phase, 11)

    def test_failure_song_is_requested_once_when_leaving_the_marked_stone(self):
        desert = DesertState(marked_stone=2, room=0,
                             stones=[Stone(13, 0, 0) for _ in range(6)])
        self.assertNotIn(49, desert.advance(0, self.state(4), self.record))
        self.assertTrue(desert.failed)
        self.assertIn(49, desert.advance(0, self.state(5), self.record))
        self.assertNotIn(49, desert.advance(0, self.state(5), self.record))

    def test_only_a_braking_foot_on_a_stone_adds_a_contact(self):
        desert = DesertState(room=0, last_column=9, marked_stone=4,
                             stones=[Stone(13, 0, 0) for _ in range(6)])
        brake = self.state(8, 53)
        brake.sequence_id = 13
        desert.advance(0, brake, self.record)
        self.assertEqual(desert.last_column, 9)
        desert.advance(0, self.state(7), self.record)
        drift = self.state(6, 53)
        drift.sequence_id = 6
        desert.advance(0, drift, self.record)
        self.assertEqual(desert.last_column, 7)
        brake.target_x = drift.target_x
        self.assertEqual(desert.advance(0, brake, self.record), [53])
        self.assertTrue(desert.failed)
        self.assertEqual(desert.advance(0, self.state(5), self.record), [53, 49])

    def test_buffered_standing_contact_is_consumed_once_and_cleared_on_room_entry(self):
        desert = DesertState(room=0, last_column=6, marked_stone=2,
                             stones=[Stone(13, 0, 0) for _ in range(6)])
        ready = self.state(5, 50)
        ready.sequence_id = 13
        desert.remember_footing(ready, self.record)
        self.assertEqual(desert.advance(0, self.state(5, 16), self.record), [53])
        self.assertEqual(desert.advance(0, self.state(4, 24), self.record), [])
        self.assertEqual(desert.last_column, 5)
        self.assertFalse(desert.failed)
        self.assertEqual(desert.advance(0, self.state(3, 26), self.record), [53])
        self.assertEqual(desert.advance(0, self.state(3, 27), self.record), [])
        self.assertEqual(desert.last_column, 3)
        desert.remember_footing(ready, self.record)
        desert.enter_room(1)
        desert.enter_room(0)
        desert.advance(0, self.state(8, 8), self.record)
        self.assertEqual(desert.last_column, -1)

    def test_sand_fall_sinks_the_previous_and_current_stones(self):
        desert = DesertState(room=0, last_column=4,
                             stones=[Stone(13, 0, 0) for _ in range(6)])
        self.assertEqual(desert.fall_into_sand(5), [53, 53])
        self.assertEqual([stone.phase for stone in desert.stones], [13, 13, 12, 12, 13, 13])

    def test_only_marked_stone_remaining_opens_the_exit_with_native_cues(self):
        stones = [Stone(0, 0, 0) for _ in range(6)]
        stones[3].phase = 13
        desert = DesertState(marked_stone=3, stones=stones, room=0)
        cues = []
        for _ in range(50):
            if desert.advance_gate():
                cues.append(17)
            cues.extend(desert.advance(0, self.state(8), self.record))
        self.assertTrue(desert.exit_open)
        self.assertEqual(desert.stones[3].phase, 0)
        self.assertEqual(cues, [46, 55, 53, 47] + [17] * 20)

    def test_stone_delays_start_on_cave_entry_after_waiting_on_the_beach(self):
        desert = DesertState(marked_stone=3)
        for _ in range(200):
            self.assertEqual(desert.advance(1, self.state(8), self.record), [])
        self.assertEqual([(stone.phase, stone.delay) for stone in desert.stones], [(0, 0)] * 6)
        with patch('pop2.desert_state.random.randint', return_value=21):
            self.assertEqual(desert.advance(0, self.state(8), self.record), [])
            self.assertEqual([stone.delay for stone in desert.stones], [21] * 6)
            for _ in range(21):
                self.assertEqual(desert.advance(0, self.state(8), self.record), [])
        self.assertEqual([stone.phase for stone in desert.stones], [0] * 6)
        self.assertEqual(desert.advance(0, self.state(8), self.record), [52] * 6)
        self.assertEqual([stone.phase for stone in desert.stones], [1] * 6)

    def test_room_reentry_rearms_sunken_stones_and_clears_puzzle_failure(self):
        desert = DesertState(marked_stone=2, room=0, failed=True)
        desert.stones[0] = Stone(13, 0, 0)
        desert.stones[1] = Stone(5, 0, -1)
        desert.enter_room(1)
        with patch('pop2.desert_state.random.randint', return_value=31):
            desert.enter_room(0)
        self.assertFalse(desert.failed)
        self.assertEqual(desert.last_column, -1)
        self.assertEqual((desert.stones[0].phase, desert.stones[0].direction), (13, 0))
        self.assertEqual((desert.stones[1].phase, desert.stones[1].direction), (5, -1))
        self.assertEqual([(s.phase, s.delay, s.direction) for s in desert.stones[2:]],
                         [(0, 31, 1)] * 4)

    def test_activated_stones_animate_offscreen_and_dead_delays_wait(self):
        desert = DesertState(room=1)
        desert.stones[0] = Stone(2, 0, 1)
        desert.stones[1] = Stone(0, 21, 1)
        desert.advance(1, self.state(8), self.record, alive=False)
        self.assertEqual(desert.stones[0].phase, 3)
        self.assertEqual(desert.stones[1].delay, 21)
        desert.advance(1, self.state(8), self.record)
        self.assertEqual((desert.stones[0].phase, desert.stones[1].delay), (4, 20))

    def test_gate_movement_sound_waits_for_puzzle_effect_and_stops_at_twenty(self):
        desert = DesertState(room=0, gate_active=True)
        audio = Mock()
        audio.sound_playing.return_value = True
        self.assertFalse(desert.advance_gate(audio))
        self.assertEqual(desert.gate, 1)
        audio.sound_playing.return_value = False
        self.assertTrue(desert.advance_gate(audio))
        for _ in range(18):
            desert.advance_gate(audio)
        self.assertTrue(desert.exit_open)
        audio.stop_sound.assert_not_called()
        self.assertFalse(desert.advance_gate(audio))
        audio.stop_sound.assert_called_once_with(17)
        self.assertFalse(desert.gate_active)

    def test_solved_puzzle_arms_exit_on_song_update_before_door_motion(self):
        # Macintosh 1136 starts song 47 at gate phase 0. Update 1137
        # advances to phase 1 and starts effect 17.
        desert = DesertState(room=0, marked_stone=2, counter=20)
        desert.stones[2] = Stone(2, 0, -1)
        audio = Mock()
        audio.sound_playing.return_value = False
        self.assertFalse(desert.advance_gate(audio))
        self.assertEqual(desert.advance(0, self.state(1), self.record, audio=audio), [47])
        self.assertTrue(desert.gate_active)
        self.assertEqual(desert.gate, 0)
        self.assertTrue(desert.advance_gate(audio))
        self.assertEqual(desert.gate, 1)
        self.assertEqual(desert.advance(0, self.state(1), self.record, audio=audio), [])

    def test_sequence_twenty_seven_freezes_rise_delays_across_animation_links(self):
        desert = DesertState(room=0)
        desert.stones[0] = Stone(0, 21, 1)
        state = self.state(8)
        state.sequence_id, state.source_sequence_id = 2, 27
        desert.advance(0, state, self.record)
        self.assertEqual(desert.stones[0].delay, 21)
        state.source_sequence_id = 2
        desert.advance(0, state, self.record)
        self.assertEqual(desert.stones[0].delay, 20)

    def test_desert_song_starts_when_the_last_stone_finishes_rising(self):
        desert = DesertState(room=0, stones=[Stone(13, 0, 0) for _ in range(6)])
        desert.stones[0] = Stone(12, 0, 1)
        self.assertNotIn(50, desert.advance(0, self.state(8), self.record))
        self.assertIn(50, desert.advance(0, self.state(8), self.record))
        self.assertTrue(desert.music_started)
        self.assertNotIn(50, desert.advance(0, self.state(8), self.record))

    def test_every_native_symbol_and_marked_stone_uses_the_same_solution_rule(self):
        for symbol in range(3):
            for marked in range(1, 6):
                for skip_marked in (False, True):
                    with self.subTest(symbol=symbol, marked=marked, skip=skip_marked):
                        desert = DesertState(symbol=symbol, marked_stone=marked, room=0,
                                             stones=[Stone(13, 0, 0) for _ in range(6)])
                        cues = []
                        for column in range(8, 0, -1):
                            pose = 52 if skip_marked and column == marked + 2 else 15
                            desert.advance_gate()
                            cues.extend(desert.advance(0, self.state(column, pose), self.record))
                        for _ in range(60):
                            desert.advance_gate()
                            cues.extend(desert.advance(0, self.state(1), self.record))
                        self.assertEqual(desert.exit_open, skip_marked)
                        self.assertEqual(desert.failed, not skip_marked)
                        self.assertEqual(49 in cues, not skip_marked)
    def test_standing_on_marked_stone_fails_but_jumping_over_it_does_not(self):
        desert = DesertState(marked_stone=2)
        desert.advance(0, self.state(4, 52), self.record)
        self.assertFalse(desert.failed)
        desert.advance(0, self.state(4), self.record)
        self.assertTrue(desert.failed)
        for stone in desert.stones:
            stone.phase, stone.delay, stone.direction = 0, 0, 0
        desert.stones[2].phase = 13
        for _ in range(60):
            desert.advance(0, self.state(8), self.record)
        self.assertFalse(desert.exit_open)

    def test_death_and_shore_do_not_solve_the_puzzle(self):
        desert = DesertState(marked_stone=2)
        for _ in range(50):
            desert.advance(1, self.state(4), self.record)
        phases = [stone.phase for stone in desert.stones]
        for _ in range(50):
            desert.advance(0, self.state(4), self.record, alive=False)
        self.assertFalse(desert.failed)
        self.assertEqual([stone.phase for stone in desert.stones], phases)


class CopyProtectionTests(unittest.TestCase):
    def challenge(self):
        resources = {'COPY': {8005: {'data': struct.pack('>5H', 2, 1, 3, 2, 7)}},
                     'TEXT': {8005: {'data': b'\1Select the symbol on page %d\0'}},
                     'CTBL': {8000: {'data': b''}},
                     'SHAP': {8000 + i: {'data': b''} for i in range(15)},
                     'NFNT': {24878: {'data': b''}}}
        with patch('pop2.copy_protection.decode_ctbl', return_value={}), \
                patch('pop2.copy_protection.decode_shap', return_value=Image.new('RGBA', (50, 50))), \
                patch('pop2.copy_protection.indexed_shape', return_value=Image.new('L', (2, 2))), \
                patch('pop2.copy_protection.MacintoshFont'):
            return CopyProtection(resources, random.Random(12))

    def test_original_table_drives_acceptance(self):
        challenge = self.challenge()
        challenge.choose(challenge.answers[challenge.challenge][1])
        self.assertTrue(challenge.accepted)
        challenge.choose(0)
        self.assertEqual(challenge.attempts, 0)

    def test_native_fades_use_four_percent_steps_and_twenty_five_ticks(self):
        challenge = self.challenge()
        self.assertFalse(challenge.input_ready)
        self.assertEqual(challenge.brightness, 0)
        challenge.advance(0.5 / MAC_TICKS_PER_SECOND)
        self.assertEqual(challenge.brightness, 0)
        challenge.advance(0.5 / MAC_TICKS_PER_SECOND)
        self.assertEqual(challenge.brightness, 0.04)
        challenge.advance(23 / MAC_TICKS_PER_SECOND)
        self.assertFalse(challenge.input_ready)
        self.assertEqual(challenge.brightness, 0.96)
        challenge.advance(1 / MAC_TICKS_PER_SECOND)
        self.assertTrue(challenge.input_ready)
        self.assertEqual(challenge.brightness, 1)
        challenge.choose(challenge.answers[challenge.challenge][1])
        self.assertFalse(challenge.input_ready)
        self.assertFalse(challenge.closed)
        challenge.advance(24 / MAC_TICKS_PER_SECOND)
        self.assertEqual(challenge.brightness, 0.04)
        self.assertFalse(challenge.closed)
        challenge.advance(1 / MAC_TICKS_PER_SECOND)
        self.assertTrue(challenge.closed)
        self.assertEqual(challenge.brightness, 0)

    def test_wrong_pages_do_not_restart_fade_but_final_failure_fades_out(self):
        challenge = self.challenge()
        challenge.advance(25 / MAC_TICKS_PER_SECOND)
        for _ in range(2):
            challenge.choose(0)
            self.assertTrue(challenge.input_ready)
            self.assertEqual(challenge.brightness, 1)
        challenge.choose(0)
        self.assertTrue(challenge.failed)
        self.assertFalse(challenge.input_ready)
        self.assertFalse(challenge.closed)
        challenge.advance(25 / MAC_TICKS_PER_SECOND)
        self.assertTrue(challenge.closed)

    def test_fading_dialog_ignores_mouse_press_and_release(self):
        host = WindowControls()
        host.copy_challenge = self.challenge()
        host.copy_pointer_held = False
        host.game_menu = host.dev_menu = None
        host.paused = False
        host.canvas = Mock()
        host.render = Mock()
        host.resolve_copy_challenge = Mock()
        event = SimpleNamespace(num=1, x=80, y=131)
        with patch.object(host, 'dev_pointer', return_value=(80, 131)):
            host.dev_click(event)
            self.assertFalse(host.copy_pointer_held)
            self.assertIsNone(host.copy_challenge.focus)
            host.copy_pointer_held = True
            host.dev_release(event)
        self.assertEqual(host.copy_challenge.attempts, 0)
        self.assertFalse(host.copy_challenge.accepted)
        host.resolve_copy_challenge.assert_not_called()

    def test_three_wrong_answers_fail_and_pages_do_not_repeat_immediately(self):
        challenge = self.challenge()
        for attempt in range(3):
            previous = challenge.challenge
            challenge.choose(0)
            self.assertEqual(challenge.attempts, attempt + 1)
            if attempt < 2:
                self.assertNotEqual(challenge.challenge, previous)
        self.assertTrue(challenge.failed)
        self.assertFalse(challenge.accepted)

    def test_native_symbol_rectangles_start_without_a_selection(self):
        challenge = self.challenge()
        self.assertEqual(challenge.hit(80, 131), 0)
        self.assertEqual(challenge.hit(384, 207), 9)
        self.assertIsNone(challenge.hit(0, 0))
        self.assertIsNone(challenge.focus)

    def test_symbol_outline_uses_native_color_and_exclusive_bounds(self):
        class PixelFont:
            line_height = 23
            ascent = 15

            def text(self, _text, color=(255, 255, 255, 255)):
                return Image.new('RGBA', (1, 1), color)

        challenge = CopyProtection.__new__(CopyProtection)
        challenge.border = Image.new('RGBA', (512, 384), (123, 0, 0, 255))
        challenge.message = 'Select the symbol on page %d'
        challenge.answers = ((8, 0),)
        challenge.challenge = 0
        challenge.font = PixelFont()
        challenge.palette = {16: (238, 135, 33, 255), 27: (245, 220, 140, 255)}
        challenge.symbols = ()
        challenge.focus = 0

        image = challenge.draw(None, None)

        self.assertEqual(image.getpixel((76, 126)), challenge.palette[27])
        self.assertEqual(image.getpixel((135, 185)), challenge.palette[27])
        self.assertEqual(image.getpixel((136, 185)), (123, 0, 0, 255))
        self.assertIsNone(challenge.hit(75, 126))
        self.assertEqual(challenge.hit(76, 126), 0)
        self.assertEqual(image.getpixel((0, 100)), (0, 0, 0, 255))
        self.assertEqual(image.getpixel((511, 100)), (0, 0, 0, 255))

    def test_copy_protection_text_shadow_uses_macintosh_offsets(self):
        class PixelFont:
            line_height = 23
            ascent = 15

            def text(self, _text, color=(255, 255, 255, 255)):
                return Image.new('RGBA', (1, 1), color)

        challenge = CopyProtection.__new__(CopyProtection)
        challenge.border = Image.new('RGBA', (512, 384), (123, 0, 0, 255))
        challenge.message = 'Select the symbol on page %d'
        challenge.answers = ((8, 0),)
        challenge.challenge = 0
        challenge.font = PixelFont()
        challenge.palette = {16: (238, 135, 33, 255), 27: (245, 220, 140, 255)}
        challenge.symbols = ()
        challenge.focus = None

        image = challenge.draw(None, None)

        self.assertEqual(image.getpixel((260, 62)), challenge.palette[27])
        self.assertEqual(image.getpixel((261, 62)), challenge.palette[16])
        self.assertEqual(image.getpixel((263, 62)), (0, 0, 0, 255))
        self.assertNotEqual(image.getpixel((260, 63)), challenge.palette[27])

    @unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'Imported game required')
    def test_manual_prompt_text_matches_macintosh_open_dialog(self):
        from pop2.render_opening import load_resource_file

        challenge = CopyProtection(load_resource_file('Prince.rsrc'))
        challenge.advance(25 / MAC_TICKS_PER_SECOND)
        expected = {
            2: 'c79fb7a4cfb8707cbdf2e723364cd1267e7f56de67e34d2a39ce1e28e89d1f4c',
            5: '14a997a0626718288a27fd1663638e2c83783b1adc5b6705e59963e651884480',
        }
        for page, digest in expected.items():
            with self.subTest(page=page):
                challenge.challenge = next(i for i, (number, _) in enumerate(challenge.answers) if number == page)
                text = challenge.draw(None, None).convert('RGB').crop((60, 46, 456, 100))
                self.assertEqual(sha256(text.tobytes()).hexdigest(), digest)

    def test_fullscreen_cursor_is_visible_for_copy_challenge_only(self):
        host = WindowControls()
        host.root = Mock()
        host.root.cget.return_value = 'none'   # as fullscreen play left it
        host.fullscreen = True
        host.game_menu = host.dev_menu = None
        host.copy_challenge = object()
        host.copy_pointer_held = False

        with patch('pop2.window_controls.refresh_pointer'):
            host.update_cursor_visibility()
            self.assertEqual(host.root.configure.call_args.kwargs, {'cursor': ''})

            host.root.cget.return_value = ''
            host.copy_challenge = None
            host.update_cursor_visibility()
            self.assertEqual(host.root.configure.call_args.kwargs, {'cursor': 'none'})

    def test_copy_symbol_highlight_tracks_only_while_button_held_and_selects_on_release(self):
        class Challenge:
            focus = None

            @staticmethod
            def hit(x, _y):
                return x if x in (0, 1) else None

            def choose(self, symbol):
                self.chosen = symbol

        host = WindowControls()
        host.copy_challenge = Challenge()
        host.copy_pointer_held = False
        host.game_menu = host.dev_menu = None
        host.paused = False
        host.canvas = Mock()
        host.render = Mock()
        host.resolve_copy_challenge = Mock()
        event = SimpleNamespace(num=1, x=0, y=0)

        with patch.object(host, 'dev_pointer', return_value=(0, 0)):
            host.dev_hover(event)
        self.assertIsNone(host.copy_challenge.focus)

        with patch.object(host, 'dev_pointer', return_value=(0, 0)):
            host.dev_click(event)
        self.assertTrue(host.copy_pointer_held)
        self.assertEqual(host.copy_challenge.focus, 0)
        self.assertFalse(hasattr(host.copy_challenge, 'chosen'))
        host.resolve_copy_challenge.assert_not_called()

        with patch.object(host, 'dev_pointer', return_value=(1, 0)):
            host.dev_hover(event)
        self.assertEqual(host.copy_challenge.focus, 1)

        with patch.object(host, 'dev_pointer', return_value=(1, 0)):
            host.dev_release(event)
        self.assertFalse(host.copy_pointer_held)
        self.assertEqual(host.copy_challenge.chosen, 1)
        host.resolve_copy_challenge.assert_called_once_with()

    def test_paused_dialog_ignores_keys_without_selecting_an_answer(self):
        from unittest.mock import Mock

        host = WindowControls()
        host.copy_challenge = self.challenge()
        host.game_menu = host.dev_menu = None
        host.paused = True
        host.window_keys_down = set()
        host.pause_resume_keys = set()
        host.set_paused = Mock()
        host.resolve_copy_challenge = Mock()
        host.dev_key_press(SimpleNamespace(keysym='Return', state=0, char='\r'))
        host.set_paused.assert_not_called()
        host.resolve_copy_challenge.assert_not_called()
        self.assertFalse(host.copy_challenge.accepted)
        self.assertNotIn('Return', host.pause_resume_keys)

    def test_dialog_consumes_keyboard_input_and_disables_development(self):
        host = WindowControls()
        host.copy_challenge = self.challenge()
        host.game_menu = host.dev_menu = None
        host.paused = False
        host.level_map = object()
        host.window_keys_down = set()
        host.pause_resume_keys = set()
        self.assertFalse(host.development_available())
        self.assertEqual(host.dev_key_press(SimpleNamespace(keysym='Escape', state=0, char='')),
                         'break')


@unittest.skipUnless((ASSET_DIR / 'Caverns.rsrc').is_file(), 'Imported game resources required')
class DesertRetryReplayTests(unittest.TestCase):
    def test_quicksand_retry_keeps_the_stone_choice_and_file_load_rerolls(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools.replay_early_campaign import read_tape, record

        directory = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes'
        tapes = [read_tape(directory / name, 16000) for name in (
            'level1-windows.rle', 'level2-quicksand-reentry.rle')]
        for file_load in (False, True):
            with self.subTest(file_load=file_load), TemporaryDirectory() as output:
                args = {'save_restore': (2, 55, 215)} if file_load else {}
                trace = record(Path(output), tapes, desert_seed=20, answer_manual=True,
                               retry=(2, 188), **args)
                frames = {row['level_update']: row for row in trace['frames'] if row['level'] == 2}
                before = frames[55]['desert']
                choice = (before['symbol'], before['marked'])
                self.assertEqual(choice, (2, 2))
                retry = next(row['state']['desert'] for row in trace['side_trials'] if row['action'] == 'retry')
                self.assertGreater(before['palette_phase'], 0)
                self.assertEqual(retry['palette_phase'], before['palette_phase'])
                self.assertEqual(retry['palette_tick'], frames[188]['desert']['palette_tick'])
                beach = frames[216 if file_load else 189]
                self.assertEqual(tuple(beach[k] for k in ('room', 'x', 'y', 'pose', 'life')),
                                 (2, 276, 226, 257, 3))
                chamber = frames[277]
                self.assertEqual(tuple(chamber[k] for k in ('room', 'x', 'y', 'pose', 'life')),
                                 (1, 504, 226, 8, 3))
                puzzle = chamber['desert']
                self.assertEqual((puzzle['gate'], puzzle['contact'], puzzle['failed']), (0, -1, False))
                self.assertEqual(puzzle['phases'], [0] * 6)
                if file_load:
                    reopened = next(row['state']['desert'] for row in trace['side_trials'] if row['action'] == 'load')
                    self.assertEqual(reopened['palette_phase'], 0)
                    self.assertNotEqual((puzzle['symbol'], puzzle['marked']), choice)
                else:
                    self.assertEqual((puzzle['symbol'], puzzle['marked']), choice)


@unittest.skipUnless((ASSET_DIR / 'Caverns.rsrc').is_file(), 'Imported game resources required')
class OriginalDesertTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        self.scene.load_level(2)
        self.scene.peaceful = True

    def test_native_water_palette_cycles_during_the_beach_entry(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.cave_ambience_enabled = False
        points = ((400, 330), (273, 289), (350, 322))
        # One pixel in each CLUT range, sampled at the actual System 7
        # beach entry and after the first three rotations.
        expected = (
            ((1, 146, 156), (255, 222, 161), (3, 148, 150)),
            ((0, 143, 148), (211, 225, 188), (1, 178, 187)),
            ((3, 150, 150), (148, 205, 180), (3, 175, 172)),
            ((5, 150, 163), (90, 196, 178), (1, 159, 167)),
        )
        for index, colors in enumerate(expected):
            with self.subTest(rotation=index):
                self.assertEqual(tuple(scene.screenshot_viewport.getpixel(point)[:3] for point in points), colors)
            RooftopSceneTests.tick(self, 3)

    def test_native_palette_preserves_the_approved_chamber_top_across_room_cuts(self):
        from hashlib import sha256
        from pathlib import Path
        from tests.test_terrain import RooftopSceneTests
        from tools.replay_early_campaign import read_tape

        scene = self.scene
        scene.cave_ambience_enabled = False
        scene.advance_animation_now = lambda: None
        # The Macintosh return capture starts two updates before a rotation.
        scene.game.desert.palette_tick = 1
        tape = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level2-palette-return.rle'
        expected = {
            # The approved chamber painting lifts the lagoon sample by 20 rows.
            47: (0, (341, 121), (3, 150, 150)),
            80: (0, (341, 121), (3, 150, 150)),
            94: (0, (341, 121), (3, 150, 150)),
            95: (1, (400, 330), (3, 150, 150)),
            96: (1, (400, 330), (3, 150, 150)),
            97: (1, (400, 330), (5, 150, 163)),
            152: (1, (400, 330), (1, 146, 156)),
            153: (0, (341, 121), (1, 146, 156)),
        }
        horizon = scene.screenshot_viewport.crop((0, 0, 512, 1)).tobytes()
        chamber = scene.level_renderer.room(0)
        chamber_top = Image.new("RGBA", (512, 1), (0, 0, 0, 255))
        chamber_top.paste(Image.alpha_composite(chamber.background, chamber.foreground).crop((0, 0, 510, 1)),
                          (1, 0))
        self.assertNotEqual(chamber_top, horizon)
        previous = 0
        for update, mask in enumerate(read_tape(tape, 154)):
            for bit, direction in ((1, -1), (2, 1)):
                if (previous ^ mask) & bit:
                    scene.horizontal_key(None, direction, bool(mask & bit))
            RooftopSceneTests.tick(self)
            if update in (46, 152):
                with self.subTest(shore_edge=update):
                    # Original samples 956/1062 have the same pose and edge crop.
                    crop = scene.screenshot_viewport.crop((1, 152, 39, 227)).convert('RGB')
                    self.assertEqual(sha256(crop.tobytes()).hexdigest(),
                                     'c8588b1890b58d797d9df93f2de2a3c0e07526c16b810a570cc80ddf16e4b814')
            if update in expected:
                room, point, color = expected[update]
                with self.subTest(update=update):
                    viewport = scene.screenshot_viewport
                    self.assertEqual(scene.room_id, room)
                    self.assertEqual(viewport.getpixel(point)[:3], color)
                    self.assertEqual(viewport.crop((0, 0, 512, 1)).tobytes(),
                                     horizon if room else chamber_top.tobytes())
            previous = mask

    def test_cave_entry_has_no_ground_symbol_and_keeps_the_foreground_cliff(self):
        scene = self.scene
        scene.jump_to_room(0, x=440)
        art = scene.level_renderer.desert_rooms[0]
        back = art.draw(art.room.background.copy(), 0, scene.game.desert)
        ground = (100, 200, 445, 250)
        self.assertIsNone(ImageChops.difference(back.convert('RGB'),
                                              art.room.background.convert('RGB')).crop(ground).getbbox())
        self.assertIsNotNone(art.room.foreground.getbbox())

    def test_wave_restarts_on_the_update_after_crossing_to_the_shore(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.cave_ambience_enabled = False
        scene.jump_to_room(0, x=504, facing=1)
        scene.advance_animation_now = lambda: None
        scene.audio = Mock(music_busy=True, music_enabled=True)
        scene.audio.song_playing.side_effect = lambda cue: cue == 50
        scene.audio.sound_playing.return_value = False
        scene.horizontal_key(None, 1, True)
        for _ in range(12):
            scene.audio.add_sound.reset_mock()
            RooftopSceneTests.tick(self)
            if scene.room_id == 1:
                break
        self.assertEqual(scene.room_id, 1)
        # Native room 2 appears at 1007. Cue 51 starts on 1008.
        scene.audio.add_sound.assert_not_called()
        RooftopSceneTests.tick(self)
        scene.audio.add_sound.assert_called_once_with(51)

    def test_door_and_symbol_use_native_horizontal_offsets_in_the_background(self):
        scene = self.scene
        scene.jump_to_room(0, x=440)
        art = scene.level_renderer.desert_rooms[0]
        desert = scene.game.desert
        desert.symbol = 1
        for phase in (0, 1, 10, 20):
            with self.subTest(phase=phase):
                desert.gate = phase
                back = art.draw(art.room.background.copy(), 0, desert)
                expected = art.room.background.copy()
                # DrawDsrtExit 18:074c-0788: recovered CUST 2 and 16 calls.
                for shape_id, bottom, x in ((4002, 248, 13 - phase * 3),
                                             (4017, 158, 41 - phase * 3)):
                    sprite = art.shapes[shape_id]
                    expected.paste(sprite, (x, bottom - sprite.height), sprite)
                self.assertIsNone(ImageChops.difference(back.convert('RGB'),
                                                      expected.convert('RGB')).getbbox())
                front = art.draw(back.copy(), 0, desert, front=True)
                self.assertIsNone(ImageChops.difference(front.convert('RGB'),
                                                      back.convert('RGB')).getbbox())

    def test_native_stone_clip_keeps_the_chamber_floor_under_the_rising_stones(self):
        scene = self.scene
        scene.cave_ambience_enabled = False
        scene.jump_to_room(0, x=475)
        desert = scene.game.desert
        desert.symbol, desert.marked_stone = 2, 2
        observations = (
            ((0, 5, 7, 0, 0, 7), 'b88d1fbcddde4d90c57970298ac9e846f5917e97697156c965cca1ba33da152c'),
            ((2, 8, 10, 3, 2, 10), 'e65d10dbcfed9240ed40917cd1bce098bbba790868acf2d4965126a024e1171d'),
        )
        for phases, expected in observations:
            with self.subTest(phases=phases):
                for stone, phase in zip(desert.stones, phases):
                    stone.phase = phase
                scene.render()
                # Macintosh updates 989 and 992. The crop excludes the actor
                # and the approved artwork changes higher up the chamber.
                crop = scene.screenshot_viewport.crop((145, 230, 434, 250)).convert('RGB')
                self.assertEqual(sha256(crop.tobytes()).hexdigest(), expected)

    def test_marked_stone_symbol_appears_at_nine_then_uses_the_raised_variant(self):
        scene = self.scene
        scene.jump_to_room(0, x=440)
        art = scene.level_renderer.desert_rooms[0]
        desert = scene.game.desert
        desert.symbol, desert.marked_stone = 1, 2
        blank = art.draw(art.room.background.copy(), 0, desert)
        for phase, symbol_id, symbol_bottom in ((8, None, None), (9, 4023, 241),
                                                  (10, 4020, 238), (13, 4020, 234)):
            with self.subTest(phase=phase):
                desert.stones[2].phase = phase
                actual = art.draw(art.room.background.copy(), 0, desert)
                expected = blank.copy()
                record = art.records[phase + 2]
                sprite = art.shapes[4000 + record[0]]
                top = 240 + record[1] - sprite.height
                sprite = sprite.crop((0, 0, sprite.width, min(sprite.height, 245 - top)))
                expected.paste(sprite, (204 + record[2], top), sprite)
                if symbol_id is not None:
                    symbol = art.shapes[symbol_id]
                    expected.paste(symbol, (234, symbol_bottom - symbol.height), symbol)
                self.assertIsNone(ImageChops.difference(actual.convert('RGB'),
                                                      expected.convert('RGB')).getbbox())

    def test_actual_controls_solve_stones_and_open_the_cavern(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=440, facing=0)
        desert = scene.game.desert
        desert.marked_stone = 2
        RooftopSceneTests.tick(self, 45)
        scene.horizontal_key(None, -1, True)
        RooftopSceneTests.tick(self, 7)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 40)
        self.assertEqual(desert.last_column, 5)
        scene.up_key(None)
        scene.horizontal_key(None, -1, True)
        scene.set_key_state('up', False)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 35)
        self.assertFalse(desert.failed)
        self.assertEqual(desert.last_column, 2)
        scene.set_key_state('shift', True)
        scene.horizontal_key(None, -1, True)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 70)
        self.assertTrue(desert.exit_open)
        self.assertEqual([stone.phase for stone in desert.stones], [0] * 6)
        self.assertFalse(scene.terrain_motion.dead)

    def test_jump_during_braking_and_step_during_landing_keep_both_stones(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=432, facing=0)
        desert = scene.game.desert
        desert.marked_stone = 2
        RooftopSceneTests.tick(self, 45)
        scene.horizontal_key(None, -1, True)
        RooftopSceneTests.tick(self, 7)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 5)
        scene.up_key(None)
        scene.horizontal_key(None, -1, True)
        scene.set_key_state('up', False)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 17)
        scene.set_key_state('shift', True)
        scene.horizontal_key(None, -1, True)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 6)
        self.assertEqual((scene.action, scene.player_x), (121, 136))
        self.assertFalse(desert.failed)
        self.assertEqual(desert.last_column, 2)
        self.assertEqual([stone.phase for stone in desert.stones], [13, 11, 13, 3, 0, 0])
        RooftopSceneTests.tick(self, 70)
        self.assertFalse(scene.terrain_motion.dead)
        self.assertTrue(desert.exit_open)
        self.assertEqual([stone.phase for stone in desert.stones], [0] * 6)

    def test_queued_careful_steps_sink_the_last_two_stones(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=175, facing=0)
        desert = scene.game.desert
        desert.marked_stone = 2
        desert.stones = [Stone(13, 0, 0) for _ in range(6)]
        RooftopSceneTests.tick(self)
        scene.set_key_state('shift', True)
        for _ in range(3):
            scene.horizontal_key(None, -1, True)
            scene.horizontal_key(None, -1, False)
            RooftopSceneTests.tick(self, 8)
        RooftopSceneTests.tick(self, 30)
        self.assertEqual(desert.last_column, 1)
        self.assertEqual([stone.phase for stone in desert.stones], [0, 0, 13, 13, 13, 13])

    def test_braking_across_the_marked_stone_counts_as_stepping_on_it(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=452, facing=0)
        desert = scene.game.desert
        desert.marked_stone = 4
        RooftopSceneTests.tick(self, 45)
        scene.horizontal_key(None, -1, True)
        RooftopSceneTests.tick(self, 7)
        scene.horizontal_key(None, -1, False)
        RooftopSceneTests.tick(self, 40)
        self.assertEqual(desert.last_column, 5)
        self.assertTrue(desert.failed)
        self.assertEqual([stone.phase for stone in desert.stones], [13, 13, 13, 13, 0, 0])

    def test_supplied_manual_matches_every_original_answer(self):
        challenge = CopyProtection(self.scene.resources.prince)
        pages = ((5, 7), (2, 12), (1, 19), (8, 17), (4, 16),
                 (6, 15), (11, 14), (3,), (9, 13), (10, 18))
        self.assertEqual(set(challenge.answers), {(page, symbol) for symbol, group in enumerate(pages)
                                                for page in group})

    def test_challenge_blocks_world_and_acceptance_preserves_puzzle_state(self):
        scene = self.scene
        scene.jump_to_room(0, x=440)
        scene.game.desert.gate = 20
        scene.player_x = -1
        scene.advance_level_events()
        challenge, desert = scene.copy_challenge, scene.game.desert
        self.assertIsNotNone(challenge)
        before = scene.sequence_state.action
        scene.advance_animation()
        self.assertEqual(scene.action, before)
        challenge.choose(challenge.answers[challenge.challenge][1])
        scene.resolve_copy_challenge()
        self.assertIs(scene.copy_challenge, challenge)
        self.assertIs(scene.game.desert, desert)
        challenge.advance(25 / MAC_TICKS_PER_SECOND)
        scene.resolve_copy_challenge()
        self.assertTrue(scene.copy_verified)
        self.assertIsNone(scene.copy_challenge)
        self.assertEqual(scene.game.level.number, 3)

    def test_the_challenge_is_drawn_without_the_game_under_it_and_only_when_it_changes(self):
        # Its page covers the window, yet the game was drawn under it at each of its 60 frames
        # a second (about 5 ms each), and the same page was drawn again between its fades.
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=440)
        scene.game.desert.gate = 20
        scene.player_x = -1
        scene.advance_level_events()
        challenge = scene.copy_challenge
        self.assertIsNotNone(challenge)
        self.now = 100

        def page():
            return challenge.draw(Image.new('RGBA', (512, 384), 'black'), scene.ui_font).tobytes()

        with patch('pop2.scene_prototype.environment_for', side_effect=AssertionError('the game was drawn')), \
                patch.object(scene, 'render', wraps=scene.render) as render:
            scene.render()
            self.assertEqual(scene.native_viewport.tobytes(), page())
            self.assertEqual(scene.screenshot_viewport.tobytes(), page())
            fading = 0
            while challenge.fade == 'in':
                render.reset_mock()
                brightness = challenge.brightness
                RooftopSceneTests.tick(self)
                self.assertEqual(render.call_count, int(challenge.brightness != brightness))
                fading += render.call_count
                self.assertEqual(scene.native_viewport.tobytes(), page())
            self.assertGreater(fading, 1)
            render.reset_mock()
            RooftopSceneTests.tick(self, 10)
            render.assert_not_called()
            scene.copy_challenge_key(challenge, 'Right')
            render.assert_called_once_with()
            self.assertEqual(challenge.focus, 0)
            self.assertEqual(scene.native_viewport.tobytes(), page())

    def test_f1_bypass_keeps_stones_and_does_not_open_exit(self):
        scene = self.scene
        scene.jump_to_room(0, x=440)
        scene.advance_level_events()
        desert = scene.game.desert
        scene.apply_game_action('copy_protection')
        self.assertIsNone(scene.copy_challenge)
        self.assertIs(scene.game.desert, desert)
        self.assertFalse(desert.exit_open)
        self.assertFalse(scene.copy_verified)

    def test_open_cave_exit_enters_level_three_with_health_capacity(self):
        scene = self.scene
        scene.copy_protection_enabled = False
        scene.jump_to_room(0, x=90)
        scene.game.desert.gate = 20
        scene.combat.player.max_life = 5
        scene.sequence_state.current_x = scene.sequence_state.target_x = scene.player_x = -1
        scene.advance_level_events()
        self.assertEqual((scene.game.level.number, scene.room_id), (3, 0))
        self.assertEqual(scene.combat.player.life, 5)
        self.assertIsNone(scene.game.desert)
        self.assertGreater(len(scene.native_viewport.getcolors(512 * 384)), 100)

    def test_cave_exit_hands_over_at_phase_nineteen(self):
        # DesertFunc 18:02f8 tests only X < 207 in native room 1; 4:5b0e
        # already lets the body through at phase 19 (formerly the port
        # waited for exit_open, phase 20).
        scene = self.scene
        scene.copy_protection_enabled = False
        scene.jump_to_room(0, x=90)
        scene.game.desert.gate = 19
        scene.sequence_state.current_x = scene.sequence_state.target_x = scene.player_x = -1
        scene.advance_level_events()
        self.assertEqual((scene.game.level.number, scene.room_id), (3, 0))

    def test_closed_gate_blocks_walk_and_open_gate_does_not(self):
        terrain = self.scene.level_map
        bounds = (60, 160, 80, 226)
        # The port follows the rock's foot (X85, moving left by three)
        # until the original X72 gate face takes over. CheckCollide asks
        # 4:5b0e, which still lets the body through from phase 19.
        for gate, expected in ((0, 105), (1, 102), (2, 99), (3, 96), (4, 93),
                               (5, 92), (18, 92), (19, 80), (20, 80)):
            with self.subTest(gate=gate):
                self.scene.game.desert.gate = gate
                self.assertEqual(terrain.wall_correction(0, 90, 80, bounds, facing=0), expected)

        # A new approach from the front during SEQS 28 still meets the door
        # until phase 19 (native CheckCollide1 at pose 68).
        jump = SimpleNamespace(actor_type=0, source_sequence_id=28)
        for phase, expected in ((0, 89), (3, 80), (4, 77), (5, 77), (18, 77), (19, 75)):
            with self.subTest(jump_phase=phase):
                self.scene.game.desert.gate = phase
                self.assertEqual(terrain.wall_correction(
                    0, 100, 75, (70, 160, 88, 226), (96, 160, 113, 226), 0, 1, jump), expected)

    def test_gate_reaches_passable_phase_before_the_prince_moves(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=90, facing=0)
        desert = scene.game.desert
        desert.gate, desert.gate_active = 18, True
        bounds = (60, 160, 80, 226)
        self.assertEqual(scene.level_map.wall_correction(0, 90, 80, bounds, facing=0), 92)
        corrections = []
        advance_terrain = scene.advance_terrain

        def compare_gate(*args, **kwargs):
            corrections.append(scene.level_map.wall_correction(0, 90, 80, bounds, facing=0))
            return advance_terrain(*args, **kwargs)

        with patch.object(scene, 'advance_terrain', side_effect=compare_gate):
            RooftopSceneTests.tick(self)
        self.assertEqual(corrections, [80])
        self.assertEqual(desert.gate, 19)

    def test_cave_music_and_puzzle_effects_use_separate_audio_channels(self):
        from unittest.mock import Mock

        scene = self.scene
        scene.copy_protection_enabled = False
        scene.jump_to_room(0, x=440)
        scene.audio = Mock(music_busy=False, effect_busy=False, current_music=None,
                           music_enabled=True)
        scene.audio.song_playing.return_value = False
        scene.audio.rng.randrange.return_value = 0
        scene.game.desert.stones = [Stone(0, 0, 0) for _ in range(6)]
        scene.game.desert.stones[scene.game.desert.marked_stone].phase = 13
        scene.game.desert.counter = 6
        scene.advance_level_events()
        scene.audio.add_song.assert_called_once_with(46)
        scene.audio.reset_mock()
        scene.game.desert.counter = 9
        scene.advance_level_events()
        self.assertIn(55, scene.sequence_state.sound_events)
        scene.audio.add_song.assert_not_called()
        scene.advance_audio()
        scene.audio.stop_sound.assert_not_called()
        scene.audio.add_song.assert_called_once_with(50, ambient=True)
        scene.audio.current_music = 50
        scene.audio.song_playing.return_value = True
        scene.audio.music_busy = True
        scene.advance_audio()
        scene.audio.stop_sound.assert_called_once_with(51)

    def test_prepared_desert_music_plays_on_entry_and_failure_interrupts_it(self):
        from pop2.audio import AudioEngine
        from tests.test_audio import TimedPlayback
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=440)
        audio = AudioEngine(playback=Mock())
        for cue in (46, 47, 48, 49, 50):
            self.assertTrue(audio.available(cue))
        audio.playback = TimedPlayback(audio.cues)
        scene.audio = audio
        scene.audio.rng = random.Random(1)
        scene.audio.add_sound(51)
        scene.audio.flush()
        RooftopSceneTests.tick(self)
        self.assertTrue(audio.sound_playing(51))
        self.assertIsNone(audio.current_music)
        RooftopSceneTests.tick(self, 50)
        self.assertEqual(audio.current_music, 50)
        self.assertTrue(audio.song_playing(50))
        self.assertFalse(audio.sound_playing(51))
        desert = scene.game.desert
        desert.last_column = desert.marked_stone + 2
        desert.failed = True
        scene.advance_level_events()
        scene.advance_audio()
        self.assertEqual(audio.current_music, 49)
        self.assertTrue(audio.song_playing(49))
        scene.advance_audio()
        self.assertEqual(audio.current_music, 49)

    def test_a_quicksand_death_does_not_wait_for_the_surf_sounding_on(self):
        from pop2.audio import AudioEngine
        from tests.test_audio import TimedPlayback
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=278)
        scene.game.desert.stones = [Stone(0, 0, 0) for _ in range(6)]
        audio = AudioEngine(playback=Mock())
        # No cave song to stop the surf, which loops (MixerPlayback).
        audio.set_music_enabled(False)
        playback = audio.playback = TimedPlayback(audio.cues)
        audio.cues[51]['duration'] = float('inf')
        scene.audio = audio
        audio.add_sound(51)
        audio.flush()
        song = audio.manifest['death_cues'][8]
        for _ in range(80):
            playback.advance(0.101)
            RooftopSceneTests.tick(self)
            if audio.current_music == song:
                break
        self.assertEqual(scene.death.method, 8)
        self.assertEqual(audio.current_music, song)
        self.assertTrue(audio.sound_playing(51))

    def test_quicksand_inputs_do_not_cancel_the_native_death_animation(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(0, x=278)
        scene.game.desert.stones = [Stone(0, 0, 0) for _ in range(6)]
        RooftopSceneTests.tick(self)
        self.assertTrue(scene._combat_controls_locked())
        scene.up_key(None)
        scene.horizontal_key(None, 1, True)
        scene.set_key_state('ctrl', True)
        RooftopSceneTests.tick(self, 26)
        # SEQS:27 ends -18, -21 7, 185: AnimChar 4:2d7e clears the selected
        # ID, and +0x34 = 7 makes ClipChar skip the sunk Prince (4:4724).
        state = scene.sequence_state
        self.assertEqual((state.sequence_id, state.source_sequence_id, state.action,
                          state.sequence_mode), (27, 0, 185, 7))
        self.assertTrue(scene.terrain_motion.dead)
        self.assertEqual(scene.death.method, 8)

    def test_non_viewable_sequence_mode_hides_the_actor_layer(self):
        from dataclasses import replace
        from PIL import Image

        frame = Image.new('RGBA', (64, 64), (10, 20, 30, 255))
        state = replace(self.scene.sequence_state, sequence_mode=0, level_kind=2)
        for mode, hidden in ((0, False), (7, True), (11, False)):
            with self.subTest(mode=mode):
                layer = Image.new('RGBA', (64, 64), (255, 0, 0, 255))
                state.sequence_mode = mode
                result = self.scene.composite_actor(frame, layer, state=state)
                self.assertEqual(result.getpixel((5, 5)) == frame.getpixel((5, 5)), hidden)

    def test_live_stone_phase_drives_the_native_two_phase_support_threshold(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        for phase in (0, 1, 2, 13):
            with self.subTest(phase=phase):
                scene.jump_to_room(0, x=278, facing=1)
                desert = scene.game.desert
                desert.stones = [Stone(13, 0, 0) for _ in range(6)]
                desert.stones[2] = Stone(phase, 0, 0)
                self.assertEqual(scene.level_map.tile(0, 4, 1).foreground & 15, phase)
                RooftopSceneTests.tick(self)
                self.assertEqual(scene.terrain_motion.sinking, phase < 2)
                self.assertEqual(scene.sequence_state.source_sequence_id, 27 if phase < 2 else 2)

    def test_quicksand_uses_original_sequence_and_death_method_without_gravity(self):
        from tests.test_terrain import RooftopSceneTests
        from copy import deepcopy
        from pop2.sequence_runtime import SequenceRuntime

        scene = self.scene
        scene.jump_to_room(0, x=278, facing=1)
        scene.game.desert.stones = [Stone(0, 0, 0) for _ in range(6)]
        RooftopSceneTests.tick(self)
        self.assertTrue(scene.terrain_motion.sinking)
        reference = SequenceRuntime(scene.sequences, deepcopy(scene.sequence_state))
        for _ in range(27):
            reference.next_frame()
            RooftopSceneTests.tick(self)
            self.assertEqual((scene.sequence_state.action, scene.player_x,
                              scene.sequence_state.current_y),
                             (reference.state.action, reference.state.target_x,
                              reference.state.current_y))
        self.assertTrue(scene.terrain_motion.dead)
        self.assertEqual(scene.death.method, 8)
        self.assertFalse(scene.combat.player.alive)

    def test_quicksand_clips_actor_below_original_surface_and_draws_the_sand_peel(self):
        scene = self.scene
        scene.jump_to_room(0, x=278)
        scene.sequence_state.select(27)
        layer = Image.new('RGBA', scene.background.size, (255, 0, 255, 255))
        composite = scene.composite_actor(scene.background.copy(), layer, state=scene.sequence_state)
        self.assertEqual(composite.getpixel((278, 243)), scene.background.getpixel((278, 243)))
        # ClipChar 18:0026 ends the clip at 240 for every desert character;
        # the sand peel, not the Prince, fills rows 240-242.
        self.assertEqual(composite.getpixel((278, 240)), scene.background.getpixel((278, 240)))
        self.assertEqual(composite.getpixel((278, 239)), (255, 0, 255, 255))
        scene.sequence_state.select(2)
        composite = scene.composite_actor(scene.background.copy(), layer, state=scene.sequence_state)
        self.assertEqual(composite.getpixel((278, 241)), scene.background.getpixel((278, 241)))
        art = scene.level_renderer.desert_rooms[0]
        for frame in (0, 1):
            actual = art.draw_sand(scene.background.copy(), frame, (264, 200, 283, 270))
            sprite = art.shapes[4004 + frame]
            expected = scene.background.copy()
            expected.paste(sprite, (274 - (sprite.width >> 1), 243 - sprite.height), sprite)
            self.assertIsNone(ImageChops.difference(actual.convert('RGB'),
                                                  expected.convert('RGB')).getbbox())

    def test_running_straight_into_unraised_stones_sinks_without_loading_dummy_rooms(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.copy_protection_enabled = False
        RooftopSceneTests.tick(self, 50)
        self.assertEqual(scene.action, 15)
        scene.horizontal_key(None, -1, True)
        RooftopSceneTests.tick(self, 130)
        self.assertEqual(scene.room_id, 0)
        self.assertTrue(scene.terrain_motion.dead)
        self.assertEqual(scene.death.method, 8)
        self.assertGreater(scene.player_x, 100)


@unittest.skipUnless((ASSET_DIR / 'Desert.rsrc').is_file(), 'Imported desert resources required')
class DesertDoorJumpTests(unittest.TestCase):
    def test_opening_door_step_keeps_a_queued_jump_or_turn_through_the_sequence_link(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        for key, first_pose in (('up', 67), ('R', 45)):
            with self.subTest(key=key):
                scene.jump_to_room(0, row=1, x=120, facing=0, redraw=False)
                desert = scene.game.desert
                desert.gate, desert.gate_active = 1, True
                press(harness, 'shift', True)
                press(harness, 'L', True)
                harness.tick(2)
                press(harness, 'L', False)
                press(harness, 'shift', False)
                state = scene.sequence_state
                self.assertEqual((state.source_sequence_id, state.sequence_id), (38, 211))
                press(harness, key, True)
                harness.tick(3)
                press(harness, key, False)
                harness.tick(5)
                self.assertEqual(scene.action, 132)
                harness.tick()
                self.assertEqual(scene.action, first_pose)

    def assert_clear_of_door(self, scene):
        from pop2.environments import environment_for

        self.assertFalse(scene.sequence_state.facing)
        art = scene.level_renderer.desert_rooms[0]
        index, bottom, left = art.records[2][:3]
        left -= 3 * scene.game.desert.gate
        door = art.shapes[art.first_shape + index].getchannel('A')
        sprite = scene.player_sprite()
        bounds, x = scene.player_draw_bounds(environment_for(scene), scene.sequence_state,
                                             scene.frames[scene.action], sprite, None)
        dx, dy = x - left, bounds[1] - (bottom - door.height)
        rock = door.crop((dx, dy, dx + sprite.width, dy + sprite.height))
        self.assertIsNone(ImageChops.multiply(sprite.getchannel('A'), rock).getbbox(), scene.action)

    def test_step_and_turn_back_clear_the_moving_door_without_shifting_the_stop(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2, draw=True)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        for phase, stop in ((0, 92), (2, 86), (4, 80), (6, 80), (18, 80)):
            with self.subTest(phase=phase):
                scene.jump_to_room(0, row=1, x=stop + 15, facing=0)
                scene.game.desert.gate = phase
                press(harness, 'L', True)
                harness.tick(2)
                press(harness, 'L', False)
                harness.tick()
                self.assertEqual(scene.action, 124)
                self.assert_clear_of_door(scene)
                harness.tick(9)
                self.assertEqual((scene.player_x, scene.action), (stop, 15))
                press(harness, 'R', True)
                harness.tick()
                press(harness, 'R', False)
                harness.tick(10)
                self.assertEqual((scene.player_x, scene.action), (stop + 9, 15))
                press(harness, 'L', True)
                harness.tick()
                press(harness, 'L', False)
                for pose in (47, 48, 49):
                    harness.tick()
                    self.assertEqual(scene.action, pose)
                    self.assert_clear_of_door(scene)
                harness.tick(8)
                self.assertEqual((scene.player_x, scene.action), (stop, 15))

    def test_closed_door_keeps_the_boot_on_sand_even_after_repeated_steps(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2, draw=True)
        try:
            scene = harness.scene
            scene.audio = None
            scene.jump_to_room(0, row=1, x=119, facing=0)
            # A fresh Left at the stop takes the normal step into the
            # wall and recoils. The next press walks back up to it.
            for attempt, stop in enumerate((107, 92, 104, 92, 104)):
                if attempt == 3:
                    press(harness, 'shift', True)
                press(harness, 'L', True)
                if attempt in (2, 4):
                    self.assertEqual((scene.sequence_state.source_sequence_id, scene.action), (42, 121))
                harness.tick(2)
                if attempt in (2, 4):
                    self.assertEqual((scene.sequence_state.source_sequence_id, scene.action), (47, 50))
                press(harness, 'L', False)
                harness.tick(12)
                self.assertEqual((scene.action, scene.player_x), (15, stop))
                self.assert_clear_of_door(scene)
        finally:
            harness.close()

    def test_step_from_the_last_pixel_of_sand_does_not_use_the_sunken_stone(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        for phase, stop in ((0, 92), (1, 89), (2, 86), (3, 83), (4, 80)):
            with self.subTest(phase=phase):
                scene.jump_to_room(0, row=1, x=122, facing=0, redraw=False)
                desert = scene.game.desert
                desert.gate = phase
                desert.stones[0] = Stone(direction=0)
                press(harness, 'shift', True)
                press(harness, 'L', True)
                harness.tick(2)
                press(harness, 'L', False)
                press(harness, 'shift', False)
                harness.tick(14)
                self.assertEqual((scene.action, scene.player_x, desert.last_column), (15, stop, 1))
                self.assertFalse(scene.terrain_motion.sinking or scene.terrain_motion.dead)

    def test_up_queued_during_the_wall_step_clears_the_door_on_the_rebound(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(0, row=1, x=92, facing=0, redraw=False)
        press(harness, 'L', True)
        harness.tick(2)
        self.assertEqual(scene.sequence_state.source_sequence_id, 47)
        press(harness, 'L', False)
        press(harness, 'up', True)
        harness.tick(3)
        press(harness, 'up', False)
        self.assertEqual(scene.sequence_state.source_sequence_id, 28)
        for _ in range(25):
            harness.tick()
            self.assertNotEqual(scene.sequence_state.source_sequence_id, 47)
        self.assertEqual((scene.action, scene.player_x), (15, 91))

    def test_running_arm_clears_the_door_base_until_the_foot_reaches_the_shore(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        # One pixel closer and the braking toe would overlap the rock.
        for start, expected in ((138, (91, 7)), (137, (107, 50))):
            with self.subTest(start=start):
                scene.jump_to_room(0, row=1, x=start, facing=0, redraw=False)
                desert = scene.game.desert
                desert.stones[0] = Stone(phase=13, direction=0)
                harness.tick()
                press(harness, 'L', True)
                harness.tick(2)
                press(harness, 'L', False)
                harness.tick(4)
                self.assertEqual((scene.player_x, scene.action), expected)
                if start == 138:
                    self.assertEqual((desert.last_column, desert.stones[0].phase), (1, 11))

    def test_jumps_against_closed_door_keep_the_foot_off_the_first_sunken_stone(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        # Up from the new stop keeps the eight rising poses seen at the old
        # stop. Both impacts must leave room for a turn on the sand.
        for start, keys, bump_after in ((92, ('up',), 8), (119, ('up', 'L'), 6)):
            with self.subTest(keys=keys):
                scene.jump_to_room(0, row=1, x=start, facing=0, redraw=False)
                scene.game.desert.stones[0] = Stone(direction=0)
                for key in keys:
                    press(harness, key, True)
                harness.tick(2)
                for key in keys:
                    press(harness, key, False)
                harness.tick(bump_after - 2)
                self.assertNotEqual(scene.sequence_state.source_sequence_id, 47)
                harness.tick()
                self.assertEqual(scene.sequence_state.source_sequence_id, 47)
                harness.tick(6)
                self.assertEqual((scene.action, scene.game.desert.last_column), (15, 1))
                press(harness, 'R', True)
                harness.tick()
                press(harness, 'R', False)
                harness.tick(12)
                self.assertEqual((scene.action, scene.sequence_state.facing), (15, 1))
                self.assertEqual(scene.game.desert.last_column, 1)
                self.assertFalse(scene.terrain_motion.dead)

    def test_held_left_at_the_stop_runs_through_on_phase_19(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.audio = None
        scene.jump_to_room(0, row=1, x=92, facing=0, redraw=False)
        press(harness, 'L', True)
        # A hold makes one attempt, returns to the stop and waits there.
        poses = []
        for _ in range(16):
            poses.append(scene.action)
            harness.tick()
        self.assertEqual(poses, [121, 122, 50, 51, 52, 121, 122, 123, 130, 132] + [15] * 6)
        self.assertEqual(scene.player_x, 92)
        desert = scene.game.desert
        desert.gate_active = True
        harness.tick(18)
        self.assertEqual((desert.gate, scene.action), (18, 15))
        harness.tick()
        self.assertEqual((desert.gate, scene.action), (19, 1))
        harness.tick(10)
        self.assertEqual(scene.game.level.number, 3)

    def test_turn_and_jump_beside_the_closed_door_stays_on_the_shore(self):
        from tools.audit_temple_routes import Harness, press

        harness = Harness(2)
        scene = harness.scene
        scene.audio = None

        def tap(key, ticks, settle):
            press(harness, key, True)
            harness.tick(ticks)
            press(harness, key, False)
            harness.tick(settle)

        try:
            # Also exercise the old X80 start at phase zero. Turning from
            # that position must still allow the jump away from the gate.
            for phase, start, stop in ((0, 119, 92), (0, 80, 80), (18, 119, 80)):
                with self.subTest(phase=phase, start=start):
                    scene.jump_to_room(0, row=1, x=start, facing=0, redraw=False)
                    scene.game.desert.gate = phase
                    if start != stop:
                        tap('L', 2, 12)
                        tap('L', 2, 12)
                    self.assertEqual((scene.action, scene.player_x), (15, stop))
                    tap('R', 1, 10)
                    self.assertEqual((scene.action, scene.player_x, scene.sequence_state.facing), (15, stop + 9, 1))
                    poses = []
                    press(harness, 'up', True)
                    for tick in range(16):
                        harness.tick()
                        if tick == 1:
                            press(harness, 'up', False)
                        self.assertEqual(scene.sequence_state.source_sequence_id, 28)
                        self.assertGreaterEqual(scene.player_x, stop + 9)
                        self.assertEqual((scene.game.level.number, scene.room_id, scene.terrain_motion.row),
                                         (2, 0, 1))
                        poses.append(scene.action)
                    self.assertEqual(poses, [*range(68, 79), *([79] * 5)])
                    harness.tick(8)
                    self.assertEqual((scene.action, scene.game.desert.gate), (15, phase))
        finally:
            harness.close()
