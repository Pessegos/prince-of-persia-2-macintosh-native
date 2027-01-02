"""Remappable keys, controllers and the Controls page (port-only feature)."""

import itertools
import math
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import numpy as np
from PIL import Image, ImageChops, ImageColor

from pop2 import controls_art, controls_page, window_controls
from pop2.controls_page import (ACTION_COLORS, BRACKET_X, ControlsPage, draw_keycap, keyboard_bounds,
                                keyboard_keys, led_rect, line_pixels, lock_lights)
from pop2.game_menu import GameMenu
from pop2.gamepad import Hysteresis, PadReader, PadState, pad_style
from pop2.input_bindings import (Bindings, CONTROLLER_DEFAULTS, KEYBOARD_DEFAULTS, PAD_BINDABLE, key_name,
                                 key_token, pad_name)
from pop2.input_routing import KeyRouter, key_source
from pop2.preferences import load_preferences, remember
from pop2.window_controls import WindowControls

KYO = (('left', 'a'), ('down', 's'), ('right', 'd'), ('up', 'k'), ('grab', 'j'),
       ('sword', 'l'), ('time', 'o'), ('pause', 'i'), ('menu', 'u'))


def kyo_layout():
    """The layout asked for on GitHub: arrows kept, letters as second keys."""
    bindings = Bindings('keyboard')
    for action, token in KYO:
        bindings.assign(action, 1, token)
    return bindings


class BindingTests(unittest.TestCase):
    def test_jump_defaults_leave_letters_and_number_row_free(self):
        keys, pad = Bindings('keyboard'), Bindings('controller')
        self.assertEqual(keys.keys('jump_left'), ('KP_7',))
        self.assertEqual(keys.keys('up'), ('Up', 'KP_8'))
        self.assertEqual(keys.keys('jump_right'), ('KP_9',))
        self.assertEqual(keys.keys('jump_forward'), ())
        for token in (*'weruiosdfjkl0123456789', 'comma', 'period'):
            self.assertIsNone(keys.action_for(token))
        self.assertEqual(pad.keys('jump_forward'), ('a',))
        self.assertEqual(pad.keys('grab'), ('rightshoulder', 'righttrigger'))
        for action in ('up', 'jump_left', 'jump_right'):
            self.assertEqual(pad.keys(action), ())
        self.assertIsNone(pad.action_for('lefttrigger'))

    def test_old_tables_upgrade_free_slots_and_respect_custom_bindings(self):
        def legacy(kind, **changes):
            saved = Bindings(kind).to_saved()
            for name in ('jump_forward', 'jump_left', 'jump_right'):
                del saved[name]
            saved['up'] = ['a' if kind == 'controller' else 'Up', None]
            return Bindings.from_saved(kind, dict(saved, **changes))

        for kind in ('keyboard', 'controller'):
            self.assertEqual(legacy(kind), Bindings(kind))
        keys = legacy('keyboard', up=['Up', 'w'], time=['KP_7', 'KP_8'])
        self.assertEqual(keys.keys('up'), ('Up', 'w'))
        self.assertEqual(keys.keys('time'), ('KP_7', 'KP_8'))
        self.assertEqual(keys.keys('jump_left'), ())
        self.assertEqual(keys.keys('jump_right'), ('KP_9',))
        pad = legacy('controller', up=['x', None], sword=['a', None])
        self.assertEqual(pad.keys('up'), ('x',))
        self.assertEqual(pad.keys('sword'), ('a',))
        self.assertEqual(pad.keys('jump_forward'), ())
        # A player choosing the old layout again must keep it after restart.
        pad.assign('up', 0, 'a')
        keys.clear('jump_right', 0)
        for layout in (keys, pad):
            self.assertEqual(Bindings.from_saved(layout.kind, layout.to_saved()), layout)

    def test_upgrade_two_slot_keyboard_keeps_custom_assignments_and_cleared_jumps(self):
        saved = {'left': ['Left', None], 'right': ['Right', None], 'up': ['Up', 'KP_8'],
                 'down': ['Down', None], 'jump_left': ['KP_7', None], 'jump_right': ['KP_9', None],
                 'jump_forward': [None, None], 'grab': ['Shift', None], 'sword': ['Control', None],
                 'time': ['space', None], 'pause': ['Escape', None], 'menu': ['F1', None]}
        self.assertEqual(Bindings.from_saved('keyboard', saved), Bindings('keyboard'))
        saved.update(left=['Left', 'a'], time=['KP_0', 'KP_1'], jump_right=[None, None])
        keys = Bindings.from_saved('keyboard', saved)
        self.assertEqual(keys.keys('left'), ('Left', 'a', 'KP_4'))
        self.assertEqual(keys.keys('time'), ('KP_0', 'KP_1'))
        self.assertEqual(keys.keys('sword'), ('Control',))
        self.assertEqual(keys.keys('down_left'), ())
        self.assertEqual(keys.keys('jump_right'), ())
        keys.clear('down', 2)
        keys.clear('down_right', 0)
        self.assertEqual(Bindings.from_saved('keyboard', keys.to_saved()), keys)

    def test_defaults_are_the_original_keys(self):
        bindings = Bindings('keyboard')
        self.assertEqual(bindings.keys('left'), ('Left', 'KP_4'))
        self.assertEqual(bindings.keys('right'), ('Right', 'KP_6'))
        self.assertEqual(bindings.keys('down'), ('Down', 'KP_2', 'KP_5'))
        self.assertEqual(bindings.keys('down_left'), ('KP_1',))
        self.assertEqual(bindings.keys('down_right'), ('KP_3',))
        self.assertEqual(bindings.keys('grab'), ('Shift', 'KP_Decimal'))
        self.assertEqual(bindings.keys('sword'), ('Control', 'KP_0'))
        self.assertEqual(bindings.keys('time'), ('space',))
        self.assertEqual(set(bindings.slots), set(KEYBOARD_DEFAULTS))
        pad = Bindings('controller')
        self.assertNotIn('left', pad.slots)
        self.assertEqual(set(pad.slots), set(CONTROLLER_DEFAULTS))

    def test_physical_keys_are_saved_independently_of_shift_and_num_lock(self):
        self.assertEqual(key_token('A'), 'a')
        self.assertEqual(key_token('Shift_R'), 'Shift')
        self.assertEqual(key_token('Control_L'), 'Control')
        self.assertEqual(key_token('KP_Left'), 'KP_4')
        self.assertEqual(key_token('KP_4'), 'KP_4')
        self.assertEqual(key_source('J'), key_source('j'))
        self.assertEqual(key_source('KP_Home'), key_source('KP_7'))
        self.assertEqual(key_source('KP_Separator'), key_source('KP_Delete'))

    def test_a_used_key_swaps_places_instead_of_doing_two_things(self):
        bindings = Bindings('keyboard')
        self.assertTrue(bindings.assign('up', 1, 'Shift'))
        self.assertEqual(bindings.slots['up'], ['Up', 'Shift', None])
        self.assertEqual(bindings.slots['grab'], ['KP_8', 'KP_Decimal', None])
        self.assertTrue(bindings.assign('grab', 0, 'Up'))
        self.assertEqual(bindings.slots['grab'], ['Up', 'KP_Decimal', None])
        self.assertEqual(bindings.slots['up'], ['KP_8', 'Shift', None])
        self.assertTrue(bindings.assign('up', 0, 'Shift'))
        self.assertEqual(bindings.slots['up'], ['Shift', 'KP_8', None])

    def test_escape_f1_and_window_keys_cannot_be_moved_or_reused(self):
        bindings = Bindings('keyboard')
        for token in ('Escape', 'F1', 'F2', 'F8', 'Alt_L', 'Caps_Lock', 'dead_acute'):
            with self.subTest(token=token):
                self.assertFalse(bindings.assign('up', 1, token))
        self.assertFalse(bindings.assign('pause', 0, 'p'))
        self.assertFalse(bindings.clear('menu', 0))
        self.assertTrue(bindings.assign('pause', 1, 'p'))
        pad = Bindings('controller')
        for token in ('start', 'guide', 'dpup', 'stickup'):
            self.assertFalse(pad.assign('up', 1, token))
        self.assertTrue(pad.assign('up', 1, 'lefttrigger'))

    def test_saved_tables_are_repaired_rather_than_trusted(self):
        saved = {'left': ['a', 'a'], 'right': ['a', 'F5'], 'pause': ['q', 'p'],
                 'up': 'k', 'grab': ['j', 7], 'unknown': ['x']}
        bindings = Bindings.from_saved('keyboard', saved)
        self.assertEqual(bindings.slots['left'], ['a', None, None])
        self.assertEqual(bindings.slots['right'], [None, None, None])
        self.assertEqual(bindings.slots['pause'], ['Escape', 'p', None])
        self.assertEqual(bindings.slots['menu'], ['F1', None, None])
        self.assertEqual(Bindings.from_saved('controller', {'menu': []}).keys('menu'), ('start',))
        self.assertEqual(bindings.slots['up'], [None, None, None])
        self.assertEqual(bindings.slots['grab'], ['j', None, None])
        self.assertNotIn('unknown', bindings.slots)
        self.assertEqual(Bindings.from_saved('keyboard', {}), Bindings('keyboard'))
        self.assertEqual(Bindings.from_saved('keyboard', None), Bindings('keyboard'))
        round_trip = Bindings.from_saved('keyboard', kyo_layout().to_saved())
        self.assertEqual(round_trip, kyo_layout())

    def test_names_fit_the_menu_font(self):
        self.assertEqual(key_name('Control'), 'Ctrl')
        self.assertEqual(key_name('KP_4'), 'Num 4')
        self.assertEqual(key_name('bracketleft'), 'Left bracket')
        self.assertEqual(key_name('k'), 'K')
        self.assertEqual(pad_name('a', 'playstation'), 'Cross')
        # Positional: the bottom button of a Nintendo pad is printed B.
        self.assertEqual(pad_name('a', 'nintendo'), 'B')
        self.assertEqual(pad_name('righttrigger', 'xbox'), 'RT')

    def test_preferences_keep_the_tables_between_sessions(self):
        with TemporaryDirectory() as directory, \
                patch('pop2.preferences.PREFERENCES_PATH', Path(directory) / 'preferences.json'):
            self.assertEqual(load_preferences().keyboard_bindings, {})
            remember(keyboard_bindings=kyo_layout().to_saved(), controller_enabled=False)
            preferences = load_preferences()
            self.assertFalse(preferences.controller_enabled)
            self.assertFalse(preferences.cave_ambience)
            self.assertEqual(Bindings.from_saved('keyboard', preferences.keyboard_bindings), kyo_layout())
            (Path(directory) / 'preferences.json').write_text('{"keyboard_bindings": [1]}')
            self.assertEqual(load_preferences().keyboard_bindings, {})


class RouterTests(unittest.TestCase):
    def test_a_key_held_by_two_sources_is_released_by_the_last(self):
        router = KeyRouter()
        self.assertTrue(router.press('key:w', 'Up'))
        self.assertFalse(router.press('pad:a', 'Up'))
        self.assertEqual(router.release('key:w'), ('Up', False))
        self.assertEqual(router.release('pad:a'), ('Up', True))
        self.assertEqual(router.release('pad:a'), (None, False))
        router.press('key:Left', None)
        self.assertEqual(router.release('key:Left'), (None, False))


class RoutedHost(WindowControls):
    """WindowControls with recorded gameplay handlers, no scene behind it."""

    def __init__(self, bindings=None):
        self.root = Mock()
        self.window_keys_down = set()
        self.pause_resume_keys = set()
        self.game_menu = self.dev_menu = None
        self.paused = False
        self.escape_held = False
        self.calls = []
        if bindings is not None:
            self.keyboard_bindings = bindings
        self.apply_game_action = Mock()
        self.open_game_menu = Mock()
        self.show_remaining_time = Mock()
        self.death = SimpleNamespace(counter=-1)

    def gameplay_controls_available(self):
        return self.game_menu is None

    def horizontal_key(self, event, direction, pressed):
        self.calls.append(('horizontal', direction, pressed))
        return 'break'

    def up_key(self, event):
        self.calls.append(('up', True))
        return 'break'

    def set_key_state(self, key, pressed):
        self.calls.append((key, pressed))
        return 'break'

    def escape_key(self, event=None):
        self.calls.append(('escape', True))
        return 'break'

    def escape_release(self, event=None):
        self.calls.append(('escape', False))
        return 'break'


def send(host, keysym, pressed, state=0):
    """A key as Tk delivers it: class binding first, then the window's own."""
    event = SimpleNamespace(keysym=keysym, state=state, char=keysym if len(keysym) == 1 else '')
    result = (host.dev_key_press if pressed else host.dev_key_release)(event)
    if result is None:
        host.run_key_binding(keysym, pressed, event)
    return result


class KeyRoutingTests(unittest.TestCase):
    def test_windows_keypad_both_lock_states_and_dedicated_navigation(self):
        host = RoutedHost()
        with patch.object(sys, 'platform', 'win32'):
            for digit, code, name, key in ((0, 0x2D, 'Insert', 'Control_L'),
                                           (1, 0x23, 'End', 'DownLeft'),
                                           (2, 0x28, 'Down', 'Down'),
                                           (3, 0x22, 'Next', 'DownRight'),
                                           (4, 0x25, 'Left', 'Left'),
                                           (5, 0x0C, 'Clear', 'Down'),
                                           (6, 0x27, 'Right', 'Right'),
                                           (7, 0x24, 'Home', 'JumpLeft'),
                                           (8, 0x26, 'Up', 'Up'),
                                           (9, 0x21, 'Prior', 'JumpRight')):
                arrow = name in ('Left', 'Right', 'Up', 'Down')
                for sym, vk, state, expected in ((str(digit), 0x60 + digit, 8, (key, True)),
                                                  (name, code, 0, (key, True)),
                                                  (str(digit), 0x30 + digit, 0, (str(digit), False)),
                                                  (name, code, 0x40000, (name, arrow))):
                    event = SimpleNamespace(keysym=sym, keycode=vk, state=state)
                    self.assertEqual(host.routed_key(event, 'gameplay'), expected)
                    for context in ('text', 'menu'):
                        self.assertEqual(host.routed_key(event, context), (sym, False))
            for sym, code, state in (('period', 0x6E, 8), ('comma', 0x6E, 8), ('Delete', 0x2E, 0)):
                event = SimpleNamespace(keysym=sym, keycode=code, state=state)
                self.assertEqual(host.routed_key(event, 'gameplay'), ('Shift_L', True))
                self.assertEqual(host.routed_key(event, 'text'), (sym, False))
                self.assertEqual(host.routed_key(event, 'menu'), (sym, False))
            event = SimpleNamespace(keysym='Delete', keycode=0x2E, state=0x40000)
            self.assertEqual(host.routed_key(event, 'gameplay'), ('Delete', False))
            host.dev_key_press(SimpleNamespace(keysym='9', keycode=105, state=8))
            host.dev_key_release(SimpleNamespace(keysym='Prior', keycode=33, state=0))
        self.assertEqual(host.calls, [('up', True), ('horizontal', 1, True),
                                      ('horizontal', 1, False), ('up', False)])
        self.assertEqual((host.key_router.sources, host.held_keys(), host.window_keys_down), ({}, {}, set()))

    def test_windows_keypad_and_separate_arrow_release_independently_across_num_lock_changes(self):
        host = RoutedHost()
        arrow = SimpleNamespace(keysym='Left', keycode=0x25, state=0x40000)
        off = SimpleNamespace(keysym='Left', keycode=0x25, state=0)
        on = SimpleNamespace(keysym='4', keycode=0x64, state=8)
        with patch.object(sys, 'platform', 'win32'):
            for press, release in ((on, off), (off, on)):
                host.dev_key_press(arrow)
                host.dev_key_press(press)
                self.assertEqual(set(host.held_keys().values()), {'Left', 'KP_4'})
                host.dev_key_release(release)
                self.assertEqual(set(host.held_keys().values()), {'Left'})
                self.assertEqual(host.window_keys_down, {'Left'})
                host.dev_key_release(arrow)
                self.assertEqual((host.key_router.sources, host.held_keys(), host.window_keys_down), ({}, {}, set()))

    def test_keypad_down_diagonals_and_modifiers_keep_overlapping_sources(self):
        host = RoutedHost()
        send(host, 'KP_End', True)
        send(host, 'KP_1', True)
        self.assertEqual(host.calls, [('down', True), ('horizontal', -1, True)])
        send(host, 'KP_5', True)
        send(host, 'KP_4', True)
        send(host, 'KP_1', False)
        self.assertEqual(host.window_keys_down, {'Down', 'Left'})
        send(host, 'KP_Left', False)
        send(host, 'KP_Begin', False)
        self.assertFalse(host.window_keys_down)
        for keypad, physical, action in (('KP_Decimal', 'Shift_R', 'shift'), ('KP_0', 'Control_R', 'ctrl')):
            for first, last in ((keypad, physical), (physical, keypad)):
                send(host, first, True)
                send(host, last, True)
                send(host, first, False)
                self.assertEqual(host.calls[-1], (action, True))
                send(host, last, False)
                self.assertEqual(host.calls[-1], (action, False))
        self.assertEqual((host.key_router.sources, host.held_keys(), host.window_keys_down), ({}, {}, set()))

    def test_independent_shift_events_and_keypad_grab_each_hold_during_pause(self):
        host = RoutedHost()
        host.paused = True
        with patch.object(sys, 'platform', 'win32'):
            for order in itertools.permutations(('Shift_L', 'Shift_R', 'KP_Decimal')):
                for key in order:
                    send(host, key, True)
                for key in order[:-1]:
                    send(host, key, False)
                    self.assertEqual(host.calls[-1], ('shift', True))
                send(host, order[-1], False)
                self.assertEqual(host.calls[-1], ('shift', False))
                self.assertFalse(host.window_keys_down or host.key_router.sources)

    def test_windows_right_shift_released_as_left_cannot_leave_keypad_grab_stuck(self):
        host = RoutedHost()
        with patch.object(sys, 'platform', 'win32'), patch('pop2.window_controls.shifts_down') as shifts:
            shifts.return_value = {'Shift_R'}
            host.dev_key_press(SimpleNamespace(keysym='Shift_R', keycode=16, state=0))
            send(host, 'KP_Decimal', True)
            shifts.return_value = set()
            host.dev_key_release(SimpleNamespace(keysym='Shift_L', keycode=16, state=0))
            self.assertEqual(host.window_keys_down, {'Shift_L'})
            self.assertEqual(host.calls[-1], ('shift', True))
            send(host, 'KP_Delete', False)
            self.assertEqual(host.calls[-1], ('shift', False))
            self.assertEqual((host.key_router.sources, host.held_keys(), host.window_keys_down), ({}, {}, set()))

    def shift(self, host, pressed, name, state=0):
        """A Windows Shift event as Tk names it, through to the window's own binding."""
        event = SimpleNamespace(keysym=name, keycode=16, state=state, char='')
        with patch('pop2.window_controls.shifts_down', return_value={name} if pressed else set()):
            result = (host.dev_key_press if pressed else host.dev_key_release)(event)
        if result is None:
            host.run_key_binding(name, pressed, event)

    def test_windows_right_shift_tapped_outside_play_does_not_hold_later_shifts(self):
        # Tk calls every Shift release on Windows Shift_L (bug 2945130).
        def menu(host):
            host.game_menu = SimpleNamespace(page='options', items=[], focus=0)

        def name(host):
            host.game_menu = SimpleNamespace(page='saves', save_browser=SimpleNamespace(editing=True),
                                             key=Mock(return_value=None))

        def intro(host):
            host.intro = object()

        def back(host):
            host.game_menu = host.intro = None

        with patch.object(sys, 'platform', 'win32'):
            for opened in (menu, name, intro):
                for outside, inside in itertools.product(('Shift_L', 'Shift_R'), repeat=2):
                    with self.subTest(opened=opened.__name__, outside=outside, inside=inside):
                        host = RoutedHost()
                        host.menu_key_action = Mock(return_value=None)
                        opened(host)
                        self.shift(host, True, outside)
                        self.shift(host, False, 'Shift_L')
                        self.assertFalse(host.window_keys_down)
                        back(host)
                        host.calls.clear()
                        self.shift(host, True, inside)
                        self.shift(host, False, 'Shift_L')
                        self.assertEqual(host.calls, [('shift', True), ('shift', False)])
                        self.assertFalse(host.window_keys_down or host.key_router.sources)

    def test_windows_right_shift_held_out_of_a_menu_grabs_at_its_next_press(self):
        host = RoutedHost()
        host.menu_key_action = Mock(return_value=None)
        with patch.object(sys, 'platform', 'win32'):
            host.game_menu = SimpleNamespace(page='options', items=[], focus=0)
            self.shift(host, True, 'Shift_R')
            host.game_menu = None
            host.pause_resume_keys.update(host.window_keys_down)
            self.shift(host, False, 'Shift_L')
            self.assertFalse(host.window_keys_down or host.pause_resume_keys)
            self.assertEqual(host.calls, [])
            self.shift(host, True, 'Shift_R')
            self.assertEqual(host.calls, [('shift', True)])

    def test_windows_shift_pressed_with_alt_lets_go_and_keeps_a_keypad_grab(self):
        host = RoutedHost()
        with patch.object(sys, 'platform', 'win32'):
            self.shift(host, True, 'Shift_R', state=0x20000)
            self.shift(host, False, 'Shift_L', state=0x20000)
            self.assertEqual(host.calls, [('shift', True), ('shift', False)])
            send(host, 'KP_Decimal', True)
            self.shift(host, True, 'Shift_R', state=0x20000)
            self.shift(host, False, 'Shift_L', state=0x20000)
            self.assertEqual(host.calls[-1], ('shift', True))
            send(host, 'KP_Decimal', False)
            self.assertEqual(host.calls[-1], ('shift', False))
            self.assertFalse(host.window_keys_down or host.key_router.sources)

    def test_windows_single_release_ends_shifts_pressed_in_and_out_of_play(self):
        # Windows sends one release for both: one was pressed in a menu, the other in play.
        with patch.object(sys, 'platform', 'win32'):
            for outside, inside in (('Shift_L', 'Shift_R'), ('Shift_R', 'Shift_L')):
                with self.subTest(outside=outside):
                    host = RoutedHost()
                    host.menu_key_action = Mock(return_value=None)
                    host.game_menu = SimpleNamespace(page='options', items=[], focus=0)
                    self.shift(host, True, outside)
                    host.game_menu = None
                    host.pause_resume_keys.update(host.window_keys_down)
                    self.shift(host, True, inside)
                    self.shift(host, False, 'Shift_L')
                    self.assertEqual(host.calls[-1], ('shift', False))
                    self.assertFalse(host.window_keys_down or host.key_router.sources
                                     or host.pause_resume_keys)

    def test_jump_autorepeat_and_overlapping_sources_release_only_their_own_keys(self):
        host = RoutedHost()
        host.controller_bindings.assign('jump_left', 0, 'lefttrigger')
        send(host, 'KP_7', True)
        send(host, 'KP_Home', True)
        host.process_pad_input({'lefttrigger'})
        self.assertEqual(host.calls, [('up', True), ('horizontal', -1, True)])
        send(host, 'KP_Home', False)
        self.assertEqual(host.window_keys_down, {'Up', 'Left'})
        send(host, 'Left', True)
        host.release_all_pad_inputs()
        self.assertEqual(host.window_keys_down, {'Left'})
        self.assertEqual(host.calls[-1], ('up', False))
        send(host, 'Left', False)
        send(host, 'Up', True)
        send(host, 'KP_9', True)
        send(host, 'Up', False)
        self.assertEqual(host.window_keys_down, {'Up', 'Right'})
        send(host, 'KP_9', False)
        self.assertFalse(host.window_keys_down)
        self.assertFalse(host.key_router.sources)

    def test_default_keys_pass_through_untouched(self):
        host = RoutedHost()
        with patch.object(host, 'key_press_unrouted', wraps=host.key_press_unrouted) as press:
            send(host, 'Left', True)
        self.assertEqual(press.call_args.args[0].keysym, 'Left')
        self.assertFalse(hasattr(press.call_args.args[0], 'synthetic'))
        send(host, 'Left', False)
        send(host, 'Shift_R', True)
        send(host, 'Shift_R', False)
        self.assertEqual(host.calls, [('horizontal', -1, True), ('horizontal', -1, False),
                                      ('shift', True), ('shift', False)])

    def test_altgr_does_not_strike_but_both_ctrls_do(self):
        # Windows sends AltGr, the right Alt of the Portuguese layout, as a left Ctrl and the
        # right Alt: it struck. In the DOS version the right Alt does nothing, the right Ctrl
        # strikes, as here.
        host = RoutedHost()
        altgr = {1000, 1500, 3100}   # the times a right Alt waits behind a left Ctrl
        codes = {'Control_L': 17, 'Control_R': 17, 'Alt_R': 18}

        def key(keysym, pressed, time):
            event = SimpleNamespace(keysym=keysym, state=0, char='', keycode=codes[keysym], time=time)
            if (host.dev_key_press if pressed else host.dev_key_release)(event) is None:
                host.run_key_binding(keysym, pressed, event)

        # 17 and 18 are Windows virtual keys. Aqua encodes a different
        # physical key in the high byte, which is zero for both of these.
        with (patch('sys.platform', 'win32'),
              patch('pop2.window_controls.altgr_follows', side_effect=lambda time: time in altgr)):
            key('Control_L', True, 1000)    # AltGr
            key('Alt_R', True, 1000)
            self.assertEqual(set(host.held_keys().values()), {'Alt_R'})   # nor drawn
            key('Control_L', True, 1500)    # held, it repeats
            key('Alt_R', True, 1500)
            key('Control_L', False, 1700)
            key('Alt_R', False, 1700)
            self.assertEqual(host.calls, [])
            self.assertEqual(host.held_keys(), {})
            key('Control_L', True, 2000)    # the left Ctrl itself
            key('Control_L', False, 2100)
            key('Control_R', True, 2500)
            key('Control_R', False, 2600)
            self.assertEqual(host.calls, [('ctrl', True), ('ctrl', False)] * 2)
            # AltGr pressed while the left Ctrl is held: that Ctrl is let go when it is.
            key('Control_L', True, 3000)
            key('Control_L', True, 3100)    # AltGr's, over the held one
            key('Alt_R', True, 3100)
            key('Alt_R', False, 3200)
            key('Control_L', False, 3300)
            self.assertEqual(host.calls[4:], [('ctrl', True), ('ctrl', False)])
        self.assertFalse(window_controls.altgr_follows(None))   # events without a time
        for platform in ('linux', 'darwin'):
            with patch('sys.platform', platform):
                self.assertFalse(window_controls.altgr_follows(1000))
        if sys.platform == 'win32':   # nothing waits in this test's queue
            self.assertFalse(window_controls.altgr_follows(1000))

    def test_chosen_letters_reach_the_game_as_the_original_keys(self):
        host = RoutedHost(kyo_layout())
        for letter in 'adksjl':
            self.assertEqual(send(host, letter, True), 'break')
            self.assertEqual(send(host, letter, False), 'break')
        self.assertEqual(host.calls, [
            ('horizontal', -1, True), ('horizontal', -1, False),
            ('horizontal', 1, True), ('horizontal', 1, False),
            ('up', True), ('up', False), ('down', True), ('down', False),
            ('shift', True), ('shift', False), ('ctrl', True), ('ctrl', False)])
        # The original keys reach the same state the window keeps for pauses.
        send(host, 'k', True)
        self.assertIn('Up', host.window_keys_down)
        self.assertNotIn('k', host.window_keys_down)

    def test_shift_held_letters_and_autorepeat_stay_the_same_key(self):
        host = RoutedHost(kyo_layout())
        send(host, 'd', True)
        send(host, 'D', True, state=1)
        send(host, 'D', False, state=1)
        self.assertEqual(host.calls, [('horizontal', 1, True), ('horizontal', 1, True),
                                      ('horizontal', 1, False)])

    def test_two_keys_for_one_action_release_together(self):
        bindings = kyo_layout()
        bindings.assign('up', 1, 'w')
        host = RoutedHost(bindings)
        send(host, 'Up', True)
        send(host, 'w', True)
        send(host, 'Up', False)
        self.assertEqual(host.calls, [('up', True), ('up', True)])
        self.assertIn('Up', host.window_keys_down)
        send(host, 'w', False)
        self.assertEqual(host.calls[-1], ('up', False))
        self.assertNotIn('Up', host.window_keys_down)

    def test_a_moved_original_key_no_longer_acts_during_play(self):
        bindings = Bindings('keyboard')
        bindings.assign('left', 0, 'a')
        bindings.assign('time', 0, 'o')
        host = RoutedHost(bindings)
        self.assertEqual(send(host, 'Left', True), 'break')
        self.assertEqual(send(host, 'Left', False), 'break')
        self.assertEqual(send(host, 'space', True), 'break')
        host.show_remaining_time.assert_not_called()
        self.assertEqual(host.calls, [])
        send(host, 'o', True)
        host.show_remaining_time.assert_called_once_with()

    def test_menus_keep_their_own_keys_but_take_chosen_pause_and_menu_keys(self):
        bindings = kyo_layout()
        bindings.assign('left', 0, 'q')
        host = RoutedHost(bindings)
        host.game_menu = GameMenu()
        host.menu_key_action = Mock(return_value='changed')
        host.play_menu_sound = Mock()
        send(host, 'Left', True)
        self.assertEqual(host.menu_key_action.call_args.args[1].keysym, 'Left')
        send(host, 'Left', False)
        send(host, 'a', True)
        self.assertEqual(host.menu_key_action.call_args.args[1].keysym, 'a')
        send(host, 'a', False)
        send(host, 'u', True)
        host.open_game_menu.assert_called_once_with()

    def test_alt_shortcuts_are_never_translated(self):
        bindings = kyo_layout()
        bindings.assign('right', 1, 'r')
        host = RoutedHost(bindings)
        with patch('pop2.window_controls.sys.platform', 'win32'):
            send(host, 'r', True, state=0x20000)
        host.apply_game_action.assert_called_once_with('restart', preserve_controls=True)
        self.assertEqual(host.calls, [])

    def test_text_fields_receive_the_letters_themselves(self):
        host = RoutedHost(kyo_layout())
        host.game_menu = SimpleNamespace(page='saves', save_browser=SimpleNamespace(editing=True))
        self.assertEqual(host.input_context(), 'text')
        self.assertEqual(host.routed_key(SimpleNamespace(keysym='a', state=0), 'text'), ('a', False))

    def test_a_release_follows_the_meaning_its_press_had(self):
        host = RoutedHost(kyo_layout())
        send(host, 'd', True)
        host.game_menu = GameMenu()
        host.key_release_unrouted = Mock(return_value='break')
        send(host, 'd', False)
        self.assertEqual(host.key_release_unrouted.call_args.args[0].keysym, 'Right')

    def test_focus_loss_forgets_every_routed_hold(self):
        host = RoutedHost(kyo_layout())
        host.clear_keys = Mock()
        host.root.after_idle.return_value = 'idle'
        send(host, 'd', True)
        host.focus_pause_after_id = None
        host.copy_pointer_held = False
        host.focus_out(SimpleNamespace(widget=host.root))
        self.assertEqual(host.key_router.sources, {})


class PadReaderTests(unittest.TestCase):
    def test_hysteresis_holds_near_the_edge(self):
        gate = Hysteresis(.5, .35)
        self.assertEqual([gate.update(v) for v in (.4, .55, .4, .36, .3, .45)],
                         [False, True, True, True, False, False])

    def test_stick_up_needs_a_firmer_push_than_sideways(self):
        reader = PadReader()
        pad = PadState(1, 'Pad', 'xbox', frozenset(), {'leftx': .55, 'lefty': -.55})
        self.assertEqual(reader.inputs([pad]), {'stickright'})
        pad = PadState(1, 'Pad', 'xbox', frozenset(), {'leftx': .7, 'lefty': -.7})
        self.assertEqual(reader.inputs([pad]), {'stickright', 'stickup'})

    def test_triggers_and_several_pads_merge(self):
        reader = PadReader()
        pads = [PadState(1, 'One', 'xbox', frozenset({'a'}), {'righttrigger': .9}),
                PadState(2, 'Two', 'playstation', frozenset({'b'}), {})]
        self.assertEqual(reader.inputs(pads), {'a', 'b', 'righttrigger'})
        self.assertEqual(reader.inputs(pads[1:]), {'b'})

    def test_styles_come_from_sdl_types_or_names(self):
        self.assertEqual(pad_style(4), 'playstation')
        self.assertEqual(pad_style(7), 'playstation')
        self.assertEqual(pad_style(5), 'nintendo')
        self.assertEqual(pad_style(2), 'xbox')
        self.assertEqual(pad_style(0, 'Wireless Controller DualSense'), 'playstation')
        self.assertEqual(pad_style(0, 'Generic USB Gamepad'), 'xbox')


class PadRoutingTests(unittest.TestCase):
    def test_restart_counts_from_second_click_and_requires_a_new_hold(self):
        host = RoutedHost()
        both = {'leftstick', 'rightstick'}
        host.process_pad_input({'leftstick'}, now=0)
        host.process_pad_input(both, now=2)
        host.process_pad_input(both, now=2.499)
        host.process_pad_input({'rightstick'}, now=2.5)
        self.assertIsNone(host.pad_restart_progress)
        host.process_pad_input(both, now=5)
        host.process_pad_input(both, now=5.25)
        self.assertEqual(host.pad_restart_progress, .5)
        host.process_pad_input(both, now=5.499)
        host.apply_game_action.assert_not_called()
        host.process_pad_input(both, now=5.5)
        host.apply_game_action.assert_called_once_with('restart', preserve_controls=True)
        host.process_pad_input(both, now=9)
        host.apply_game_action.assert_called_once_with('restart', preserve_controls=True)
        self.assertIsNone(host.pad_restart_progress)
        host.process_pad_input(set(), now=10)
        host.process_pad_input(both, now=11)
        host.process_pad_input(both, now=11.5)
        self.assertEqual(host.apply_game_action.call_count, 2)

    def test_restart_cannot_start_or_resume_across_an_interruption(self):
        both = {'leftstick', 'rightstick'}
        for field, value in (('paused', True), ('game_menu', SimpleNamespace(page='menu')),
                             ('cutscene_replay', object()), ('demo', object()), ('intro', object()),
                             ('controller_enabled', False), ('foreground', False)):
            with self.subTest(field=field):
                host = RoutedHost()
                host.process_pad_input(both, now=0)
                with patch.object(host, field, value, create=True):
                    host.process_pad_input(both, now=.49, foreground=field != 'foreground')
                self.assertIsNone(host.pad_restart_progress)
                host.process_pad_input(both, now=1)
                host.process_pad_input(both, now=3)
                host.apply_game_action.assert_not_called()

    def test_restart_needs_one_pad_and_does_not_inherit_another_pads_time(self):
        host = RoutedHost()
        host.show_hud_notice = Mock()

        def pad(instance, *buttons):
            return PadState(instance, 'Pad', 'xbox', frozenset(buttons))

        mixed = (pad(1, 'leftstick'), pad(2, 'rightstick'))
        host.update_gamepads(mixed, now=0, foreground=True)
        host.update_gamepads(mixed, now=2, foreground=True)
        self.assertIsNone(host.pad_restart_progress)
        for instance, now in ((1, 3), (2, 3.25), (2, 3.74)):
            host.update_gamepads([pad(instance, 'leftstick', 'rightstick')], now=now, foreground=True)
        host.apply_game_action.assert_not_called()
        host.update_gamepads([pad(2, 'leftstick', 'rightstick')], now=3.75, foreground=True)
        host.apply_game_action.assert_called_once_with('restart', preserve_controls=True)

    def test_single_click_remains_bindable_and_both_together_take_priority(self):
        host = RoutedHost()
        host.controller_bindings.assign('grab', 0, 'leftstick')
        host.controller_bindings.assign('sword', 0, 'rightstick')
        host.process_pad_input({'leftstick', 'rightstick'}, now=0)
        host.process_pad_input(set(), now=.3)
        self.assertEqual(host.calls, [])
        host.process_pad_input({'leftstick'}, now=1)
        host.process_pad_input({'leftstick', 'rightstick'}, now=1.1)
        host.process_pad_input(set(), now=1.2)
        self.assertEqual(host.calls, [('shift', True), ('shift', False)])

    def test_pad_buttons_reach_the_game_as_original_keys_in_chord_order(self):
        host = RoutedHost()
        host.process_pad_input({'dpright', 'rightshoulder', 'a'}, now=0)
        self.assertEqual(host.calls, [('shift', True), ('up', True), ('horizontal', 1, True)])
        host.process_pad_input({'dpright'}, now=.1)
        # Releases run the other way: the modifier outlives what it modifies.
        self.assertEqual(host.calls[-2:], [('up', False), ('shift', False)])

    def test_dpad_and_stick_hold_one_direction_together(self):
        host = RoutedHost()
        host.process_pad_input({'dpleft'}, now=0)
        host.process_pad_input({'dpleft', 'stickleft'}, now=.1)
        host.process_pad_input({'stickleft'}, now=.2)
        self.assertEqual(host.calls, [('horizontal', -1, True), ('horizontal', -1, True)])
        host.process_pad_input(set(), now=.3)
        self.assertEqual(host.calls[-1], ('horizontal', -1, False))

    def test_pad_and_keyboard_share_one_key(self):
        host = RoutedHost()
        send(host, 'Right', True)
        host.process_pad_input({'dpright'}, now=0)
        host.process_pad_input(set(), now=.1)
        self.assertEqual(host.calls[-1], ('horizontal', 1, True))
        send(host, 'Right', False)
        self.assertEqual(host.calls[-1], ('horizontal', 1, False))

    def test_inputs_held_while_unfocused_wait_for_a_fresh_press(self):
        host = RoutedHost()
        host.process_pad_input({'a'}, now=0, foreground=False)
        host.process_pad_input({'a'}, now=.1)
        self.assertEqual(host.calls, [])
        host.process_pad_input(set(), now=.2)
        host.process_pad_input({'a'}, now=.3)
        self.assertEqual(host.calls, [('up', True)])

    def test_menus_use_fixed_buttons_with_repeat(self):
        host = RoutedHost()
        host.game_menu = GameMenu()
        host.menu_key_action = Mock(return_value='changed')
        host.play_menu_sound = Mock()
        host.process_pad_input({'dpdown'}, now=0)
        host.process_pad_input({'dpdown'}, now=.2)
        host.process_pad_input({'dpdown'}, now=.36)
        host.process_pad_input({'dpdown'}, now=.45)
        keys = [call.args[1].keysym for call in host.menu_key_action.call_args_list]
        self.assertEqual(keys, ['Down', 'Down', 'Down'])
        host.process_pad_input({'a'}, now=.5)
        self.assertEqual(host.menu_key_action.call_args.args[1].keysym, 'Return')
        host.escape_key = Mock(return_value='break')
        host.process_pad_input({'b'}, now=.6)
        host.escape_key.assert_called_once()

    def test_intro_and_cutscene_replay_have_their_own_buttons(self):
        host = RoutedHost()
        host.intro = object()
        host.finish_intro = Mock()
        host.process_pad_input({'a'}, now=0)
        host.finish_intro.assert_called_once_with()
        host.intro = None
        host.cutscene_replay = object()
        host.cutscene_replay_key = Mock(return_value=True)
        host.process_pad_input({'b'}, now=.1)
        self.assertEqual(host.cutscene_replay_key.call_args.args[0].keysym, 'BackSpace')


class ControlsPageTests(unittest.TestCase):
    def page(self, **options):
        return ControlsPage(Bindings('keyboard'), Bindings('controller'), **options)

    def test_short_keyboard_hints_only_offer_undo_for_a_real_edit_on_this_device(self):
        page = self.page()
        page.view = 'remap'
        self.assertEqual(page.hints(), 'Enter: edit    Del: clear')
        page.key('F6')
        self.assertNotIn('Ctrl-Z', page.hints())
        page.key('Delete')
        self.assertIn('Ctrl-Z', page.hints())
        page.switch_device('controller')
        self.assertNotIn('Ctrl-Z', page.hints())
        page.switch_device('keyboard')
        page.key('F6')
        self.assertEqual(page.message, 'Default restored')
        self.assertIn('Ctrl-Z', page.hints())
        page.key('z', control=True)
        self.assertIn('Ctrl-Z', page.hints())
        page.key('z', control=True)
        self.assertNotIn('Ctrl-Z', page.hints())
        page.focus = page.controls().index('defaults')
        self.assertNotIn('Del:', page.hints())

    def test_fixed_key_hint_follows_keyboard_focus_and_allows_undo(self):
        page = self.page()
        page.view = 'remap'
        hint = 'Fixed key. Use Other keys'
        page.key('Up')  # Defaults
        for action in ('menu', 'pause'):
            page.key('Up')
            self.assertEqual(page.focused, ('slot', action, 0))
            self.assertEqual(page.hints(), hint)
            page.key('Right')
            self.assertEqual(page.hints(), 'Enter: edit    Del: clear')
            page.key('Left')
        page.key('Right')
        page.activate()
        page.capture_key('p')
        page.advance_scroll(1)
        x, y = page.control_rect(('slot', 'menu', 0))[:2]
        self.assertTrue(page.hover(x, y))
        self.assertEqual(page.hints(), hint + '    Ctrl-Z: undo')
        page.click(x, y)
        self.assertEqual(page.message, hint)
        self.assertIsNone(page.listening)
        page.key('z', control=True)
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        self.assertEqual(page.hints(), 'Enter: edit    Del: clear')
        page.input_device = 'pad'
        page.key('Left')
        self.assertEqual(page.hints(), hint)
        page.key('Right')
        self.assertIn('A: change', page.hints())

    def test_restore_one_slot_swaps_and_undo_restores_both_sides(self):
        page = self.page()
        page.view = 'remap'
        page.keyboard.assign('jump_left', 1, 'w')
        page.keyboard.assign('jump_right', 0, 'KP_7')
        before = page.keyboard.copy()
        page.focus = page.controls().index(('slot', 'jump_left', 0))
        page.activate()
        self.assertEqual(page.capture_key('F6'), 'controls_saved')
        self.assertIsNone(page.listening)
        self.assertEqual(page.keyboard.keys('jump_left'), ('KP_7', 'w'))
        self.assertEqual(page.keyboard.keys('jump_right'), ('KP_9',))
        self.assertIn('Jump Right', page.message)
        page.key('F6')  # No change, so no extra undo step.
        page.key('Down')
        self.assertEqual(page.key('z', control=True), 'controls_saved')
        self.assertEqual(page.focused, ('slot', 'jump_left', 0))
        self.assertEqual(page.keyboard, before)
        self.assertEqual(page.key('z', control=True), 'changed')

    def test_restore_empty_slot_by_mouse_cancel_and_locked_slot(self):
        page = self.page()
        page.view = 'remap'
        page.keyboard.assign('jump_left', 1, 'w')
        page.focus = page.controls().index(('slot', 'jump_left', 1))
        page.activate()
        self.assertEqual(page.click(*page.CANCEL[:2]), 'changed')
        self.assertIsNone(page.listening)
        self.assertEqual(page.keyboard.keys('jump_left'), ('KP_7', 'w'))
        page.activate()
        self.assertEqual(page.click(*page.RESTORE[:2]), 'controls_saved')
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        for device in ('keyboard', 'controller'):
            page.switch_device(device)
            page.focus = page.controls().index(('slot', 'menu', 0))
            self.assertEqual(page.key('F6'), 'changed')
            self.assertIsNone(page.listening)
            self.assertEqual(page.bindings, Bindings(device))

    def test_undo_clear_and_defaults_are_separate_for_each_device(self):
        page = self.page()
        page.view = 'remap'
        page.key('Delete')
        cleared = page.keyboard.copy()
        page.focus = page.controls().index('defaults')
        page.activate()
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        page.switch_device('controller')
        page.focus = page.controls().index(('slot', 'jump_forward', 0))
        page.key('Delete')
        page.switch_device('keyboard')
        page.key('z', control=True)
        self.assertEqual(page.keyboard, cleared)
        page.key('z', control=True)
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        self.assertFalse(page.controller.keys('jump_forward'))
        page.switch_device('controller')
        page.key('Z', control=True)
        self.assertEqual(page.controller, Bindings('controller'))

    def test_jump_slots_can_be_assigned_to_letters_and_triggers_then_restored(self):
        page = self.page()
        page.view = 'remap'
        for device, tokens in (('keyboard', ('w', 'r')), ('controller', ('lefttrigger', 'righttrigger'))):
            page.switch_device(device)
            for action, token in zip(('jump_left', 'jump_right'), tokens):
                page.focus = page.controls().index(('slot', action, 1))
                page.key('Return')
                capture = page.capture_key if device == 'keyboard' else page.capture_pad
                self.assertEqual(capture(token), 'controls_saved')
                self.assertEqual(page.bindings.action_for(token), action)
            if device == 'controller':
                self.assertEqual(page.controller.keys('grab'), ('rightshoulder',))
                labels = {button: label for *_, rows in page.callouts() for button, label, _, _ in rows}
                self.assertEqual((labels['lefttrigger'], labels['righttrigger']), ('Jump L', 'Jump R'))
            page.focus = page.controls().index('defaults')
            self.assertEqual(page.key('Return'), 'controls_saved')
            self.assertEqual(page.bindings, Bindings(device))

    def test_overview_tabs_and_remap_navigation(self):
        page = self.page()
        self.assertEqual(page.focused, 'tab_keyboard')
        page.key('Right')
        self.assertEqual((page.device, page.focused), ('controller', 'tab_controller'))
        page.key('Down')
        self.assertEqual(page.focused, 'toggle')
        page.key('Down')
        self.assertEqual(page.focused, 'change')
        page.key('Return')
        self.assertEqual(page.view, 'remap')
        self.assertEqual(page.focused, ('slot', 'up', 0))
        page.key('Right')
        page.key('Down')
        self.assertEqual(page.focused, ('slot', 'down', 1))
        page.key('Up')
        page.key('Up')
        self.assertEqual(page.focused, 'back')
        self.assertEqual(page.key('Escape'), 'changed')
        self.assertEqual((page.view, page.focused), ('overview', 'change'))
        self.assertEqual(page.key('Escape'), 'controls_back')
        page.key('Prior')
        self.assertEqual(page.device, 'keyboard')

    def test_keypad_assignments_can_be_edited_and_cleared_independently(self):
        page = self.page()
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'down', 0))
        page.key('Right')
        page.key('Right')
        self.assertEqual(page.focused, ('slot', 'down', 2))
        self.assertEqual(page.hit(*page.control_rect(page.focused)[:2]), page.focus)
        self.assertEqual(page.key('Delete'), 'controls_saved')
        self.assertEqual(page.keyboard.keys('down'), ('Down', 'KP_2'))
        self.assertIsNone(page.keyboard.action_for('KP_5'))
        page.key('Return')
        self.assertEqual(page.capture_key('KP_Begin'), 'controls_saved')
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        page.key('Left')
        self.assertEqual(page.focused, ('slot', 'down', 1))
        for action in ('down_left', 'down_right'):
            page.focus = page.controls().index(('slot', action, 0))
            self.assertEqual(page.key('Delete'), 'controls_saved')
        self.assertFalse({'KP_1', 'KP_3'} & page.keyboard_colors().keys())

    def test_listening_assigns_swaps_and_explains(self):
        page = self.page()
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'up', 1))
        page.key('Return')
        self.assertEqual(page.listening, ('up', 1))
        self.assertEqual(page.capture_key('Shift_L'), 'controls_saved')
        self.assertEqual(page.keyboard.slots['up'], ['Up', 'Shift', None])
        self.assertIn('Grab', page.message)
        page.key('Return')
        self.assertEqual(page.capture_key('F2'), 'changed')
        self.assertTrue(page.message_error)
        page.key('Return')
        self.assertEqual(page.capture_key('Escape'), 'changed')
        self.assertIsNone(page.listening)
        self.assertEqual(page.keyboard.slots['up'], ['Up', 'Shift', None])
        self.assertEqual(page.key('Delete'), 'controls_saved')
        self.assertEqual(page.keyboard.slots['up'], ['Up', None, None])
        page.focus = page.controls().index(('slot', 'pause', 0))
        page.key('Return')
        self.assertIsNone(page.listening)
        self.assertEqual(page.message, 'Fixed key. Use Other keys')
        self.assertEqual(page.keyboard.keys('pause'), ('Escape',))
        page.focus = page.controls().index('defaults')
        self.assertEqual(page.key('Return'), 'controls_saved')
        self.assertEqual(page.keyboard, Bindings('keyboard'))

    def test_controller_slots_take_buttons_and_start_cancels(self):
        page = self.page(pads=(PadState(1, 'Pad', 'playstation'),))
        page.switch_device('controller')
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'sword', 1))
        page.key('Return')
        self.assertEqual(page.capture_pad('start'), 'changed')
        self.assertEqual(page.controller.slots['sword'], ['x', None])
        page.key('Return')
        self.assertEqual(page.capture_pad('y'), 'controls_saved')
        self.assertEqual(page.controller.slots['sword'], ['x', 'y'])
        self.assertEqual(page.controller.slots['time'], [None, None])
        page.input_device = 'pad'
        self.assertIn('Cross: change', page.hints())

    def test_every_control_can_be_clicked(self):
        for device in ('keyboard', 'controller'):
            for view in ('overview', 'remap'):
                page = self.page()
                page.device, page.view = device, view
                for index, control in enumerate(page.controls()):
                    if index:
                        page.key('Tab')
                    self.assertEqual(page.focused, control)
                    page.advance_scroll(1)
                    left, top, right, bottom = page.control_rect(control)
                    with self.subTest(device=device, view=view, control=control):
                        self.assertTrue(page.PANEL[0] < left < right < page.PANEL[2])
                        self.assertTrue(page.PANEL[1] < top < bottom < page.PANEL[3])
                        self.assertEqual(page.hit((left + right) // 2, (top + bottom) // 2), index)

    def test_key_list_scrolls_only_the_rows_and_undo_reveals_its_slot(self):
        page = self.page()
        page.view = 'remap'
        first = ('slot', 'left', 0)
        last = ('slot', 'menu', 0)
        self.assertIsNone(page.control_rect(last))
        page.key('Delete')
        for _ in range(9):
            page.key('Down')
        self.assertEqual((page.focused, page.scroll), (('slot', 'grab', 0), 0))
        page.key('Down')
        self.assertEqual(page.scroll, 1)
        self.assertEqual(page.control_rect(first)[1], 57)  # No jump before the first frame.
        self.assertFalse(page.advance_scroll(1))
        self.assertIsNone(page.control_rect(first))
        self.assertIsNone(page.hit(246, 40))  # The hidden first row would cover the header.
        self.assertIsNone(page.hit(246, 301))  # The next row would cover the hints.
        for _ in range(3):
            page.key('Down')
        self.assertEqual((page.focused, page.scroll), (last, 4))
        page.advance_scroll(1)
        self.assertEqual(page.control_rect(last)[1], 57 + 9 * 23)
        page.key('Down')
        self.assertEqual((page.focused, page.scroll), ('defaults', 4))
        self.assertEqual(page.control_rect('defaults'), page.BUTTONS[0])
        self.assertEqual(page.key('z', control=True), 'controls_saved')
        self.assertEqual((page.focused, page.scroll), (first, 0))
        page.advance_scroll(1)
        self.assertEqual(page.control_rect(first)[1], 57)
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        page.key('Tab', backwards=True)
        self.assertEqual(page.focused, 'back')
        page.key('Up')
        self.assertEqual((page.focused, page.scroll), (('slot', 'menu', 1), 4))
        page.key('Next')
        self.assertEqual((page.device, page.scroll), ('controller', 0))
        self.assertFalse(page.wheel(1))
        page.key('Prior')
        page.back()
        page.activate()
        self.assertEqual((page.focused, page.scroll), (first, 0))

    def test_key_scroll_carries_wheel_velocity_and_clicks_the_row_on_screen(self):
        page = self.page()
        page.view = 'remap'
        page.wheel(.25)
        page.wheel(.75)
        self.assertEqual(page.scroll, 1)
        self.assertTrue(page.advance_scroll(.05))
        first_frame = page.scroll_position, page.scroll_velocity
        self.assertGreater(page.scroll_velocity, 0)
        self.assertGreater(page.scroll_position, 0)
        self.assertLess(page.scroll_position, page.row_height)
        page.wheel(3)
        self.assertEqual((page.scroll_position, page.scroll_velocity), first_frame)
        self.assertEqual(page.scroll, 4)
        page.advance_scroll(.03)
        offset = round(page.scroll_position)
        self.assertGreater(offset, 23)
        self.assertLess(offset, 40)
        self.assertIsNone(page.hit(246, 55))  # Clipped above the first visible row.
        self.assertIsNone(page.hit(246, 285))  # Clipped below the last visible row.
        self.assertEqual(page.hit(246, 57), page.controls().index(('slot', 'right', 0)))
        page.click(246, 57 + 3 * 23 + 9 - offset)
        self.assertEqual(page.listening, ('down', 0))
        self.assertFalse(page.wheel(1))
        page.capture_key('Escape')
        page.wheel(-4)
        for _ in range(240):
            page.advance_scroll(1 / 120)
        self.assertFalse(page.scrolling)
        self.assertEqual((page.scroll_position, page.scroll_velocity), (0, 0))

    def test_key_scroll_timing_is_independent_of_refresh_and_stops_on_exit(self):
        for hz in (30, 60, 120, 240):
            page = self.page()
            page.view = 'remap'
            page.wheel(4)
            for frame in range(hz // 10):
                self.assertTrue(page.advance_scroll(1 / hz))
            self.assertAlmostEqual(page.scroll_position, 92 * (1 - 3.4 * math.exp(-2.4)))
            page.key('Next')
            self.assertFalse(page.advance_scroll(1 / hz))
            self.assertEqual((page.scroll, page.scroll_position, page.scroll_velocity), (0, 0, 0))

    def test_wheel_and_arrows_rebound_from_both_ends_without_changing_focus(self):
        for direction in (-1, 1):
            page = self.page()
            page.view = 'remap'
            if direction > 0:
                page.scroll_to(page.max_scroll)
                page.advance_scroll(1)
            edge, thumb, slot = page.scroll_position, page.scroll_thumb(), page.focused
            for gesture in ('wheel', 'arrow'):
                if gesture == 'wheel':
                    self.assertTrue(page.wheel(direction))
                else:
                    page.click(470, 60 if direction < 0 else 280)
                positions = []
                for _ in range(240):
                    page.advance_scroll(1 / 120)
                    positions.append(direction * (page.scroll_position - edge))
                    self.assertEqual(page.scroll_thumb(), thumb)
                self.assertGreater(positions[0], .5)
                self.assertGreater(max(positions), 16)
                self.assertLessEqual(max(positions), 40)
                self.assertGreater(positions[60], 1)
                self.assertEqual((page.scroll_position, page.focused), (edge, slot))
                self.assertFalse(page.scrolling)

    def test_scroll_bounce_can_be_reversed_and_dragged_without_an_extra_kick(self):
        page = self.page()
        page.view = 'remap'
        page.wheel(8)
        page.advance_scroll(.05)
        page.wheel(-1)
        for _ in range(150):
            page.advance_scroll(1 / 120)
            self.assertLessEqual(page.scroll_position, page.max_scroll * page.row_height)
        self.assertEqual(page.scroll_position, 3 * page.row_height)
        page.click(470, 150)
        self.assertTrue(page.drag_scroll(340))
        limit = page.max_scroll * page.row_height
        self.assertTrue(limit < page.scroll_position < limit + 40)
        held = page.scroll_position
        self.assertFalse(page.advance_scroll(.1))
        self.assertEqual(page.scroll_position, held)
        self.assertTrue(page.release_scroll())
        self.assertTrue(page.advance_scroll(.01))
        self.assertLess(page.scroll_position, held)
        page.advance_scroll(2)
        self.assertEqual(page.scroll_position, limit)
        self.assertFalse(page.scrolling)

    def test_drag_takes_over_mid_scroll_and_settles_on_a_row_when_released(self):
        page = self.page()
        page.view = 'remap'
        page.wheel(4)
        page.advance_scroll(.05)
        before = page.scroll_position
        page.click(470, 160)
        self.assertFalse(page.advance_scroll(.1))
        self.assertEqual(page.scroll_position, before)
        self.assertTrue(page.drag_scroll(177))
        self.assertFalse(page.scrolling)
        dropped = page.scroll_position
        self.assertGreater(dropped, before)
        self.assertTrue(page.release_scroll())
        self.assertEqual(page.scroll_position, dropped)
        self.assertTrue(page.advance_scroll(.05))
        self.assertFalse(page.advance_scroll(1))
        self.assertEqual(page.scroll_position, round(dropped / page.row_height) * page.row_height)

    def test_other_keys_shares_space_but_keeps_both_assignments_editable(self):
        page = self.page()
        page.view = 'remap'
        first, second = ('slot', 'left', 1), ('slot', 'left', 2)
        self.assertIsNone(page.control_rect(second))
        self.assertEqual(page.control_rect(first), (298, 57, 458, 76))
        page.hover(378, 66)
        self.assertEqual(page.focused, first)
        page.click(378, 66)  # Same point, now between the two boxes.
        self.assertEqual(page.listening, ('left', 1))
        page.capture_key('Escape')
        page.hover(246, 66)
        page.hover(419, 66)
        self.assertEqual(page.focused, second)
        page.click(419, 66)
        self.assertEqual(page.listening, ('left', 2))
        self.assertEqual(page.capture_key('a'), 'controls_saved')
        page.key('Down')
        self.assertEqual(page.keyboard.keys('left'), ('Left', 'KP_4', 'a'))
        for x, slot in ((337, first), (419, second)):
            self.assertEqual(page.hit(x, 66), page.controls().index(slot))
        page.click(337, 66)
        page.capture_key('Escape')
        page.key('Delete')
        page.key('Down')
        self.assertEqual(page.keyboard.keys('left'), ('Left', 'a'))
        self.assertEqual(page.hit(419, 66), page.controls().index(second))
        page.click(419, 66)
        page.capture_key('F6')
        page.key('Down')
        self.assertIsNone(page.control_rect(second))

    def test_scrollbar_arrows_track_and_wheel_keep_the_selected_column_visible(self):
        page = self.page()
        page.view = 'remap'
        page.key('Right')
        page.click(470, 280)
        self.assertEqual((page.scroll, page.focused), (1, ('slot', 'right', 1)))
        page.advance_scroll(1)
        page.click(470, 265)
        self.assertEqual((page.scroll, page.focused), (4, ('slot', 'jump_forward', 1)))
        page.advance_scroll(1)
        self.assertTrue(page.wheel(1))
        self.assertEqual(page.scroll, 4)
        self.assertEqual(page.hit(470, 280), 'down')
        page.click(470, 60)
        self.assertEqual(page.scroll, 3)
        page.advance_scroll(1)
        page.click(470, 75)
        self.assertEqual(page.scroll, 0)
        page.advance_scroll(1)
        self.assertEqual(page.hit(470, 60), 'up')
        self.assertEqual(page.focused, ('slot', 'jump_forward', 1))
        for x, token in ((337, 'KP_2'), (419, 'KP_5')):
            page.click(x, 136)
            self.assertEqual(page.keyboard.default_token(*page.listening), token)
            self.assertFalse(page.wheel(1))
            self.assertEqual(page.scroll, 0)
            page.capture_key('Escape')
        self.assertEqual(page.keyboard, Bindings('keyboard'))

    def test_drawings_stay_inside_the_panel(self):
        self.assertLessEqual(max(rect[2] for _token, _label, rect in
                                 keyboard_keys(ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT)),
                             ControlsPage.PANEL[2] - 8)
        # The case, borders and all, sits clear of the panel's sides, the
        # tabs above it and the legend below it.
        left, top, right, bottom = keyboard_bounds(ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT)
        self.assertGreaterEqual(left, ControlsPage.PANEL[0] + 16)
        self.assertLessEqual(right, ControlsPage.PANEL[2] - 16)
        self.assertGreater(top, max(tab[3] for tab in ControlsPage.TABS) + 8)
        self.assertLess(bottom, ControlsPage.LEGEND_TOP - 8)

    def test_the_keyboard_laid_at_once_looks_as_laid_key_by_key(self):
        # Drawn key by key over the page, it took most of the controls page's time for each
        # option the pointer reached; it is now one picture, drawn once.
        origin, unit = ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT
        left, top, right, bottom = keyboard_bounds(origin, unit)
        keys = keyboard_keys(origin, unit)

        def key_by_key(image, colors, lit):
            holes = tuple((x0 - left, y0 - top, x1 - left, y1 - top) for _token, _label, (x0, y0, x1, y1) in keys)
            image.alpha_composite(controls_art.keyboard_case(right - left + 1, bottom - top + 1, holes), (left, top))
            for token, label, rect in keys:
                draw_keycap(image, rect, token, label, colors.get(token))
            controls_art.draw_leds(image, led_rect(origin, unit), lit)

        noise = Image.effect_noise((512, 384), 80).convert('RGBA')
        grounds = (noise, Image.new('RGBA', (512, 384), (24, 24, 24, 255)), Image.new('RGBA', (512, 384)))
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        colors = (page.keyboard_colors(), {}, {'a': ACTION_COLORS['left'], 'space': ACTION_COLORS['up']})
        for ground, token_colors, lit in itertools.product(grounds, colors, (('NUM',), frozenset(), ('CAPS', 'SCRL'))):
            expected, laid = ground.copy(), ground.copy()
            key_by_key(expected, token_colors, lit)
            controls_page.draw_keyboard(laid, origin, unit, token_colors, lit)
            self.assertEqual(laid.tobytes(), expected.tobytes())
        controls_page.draw_keyboard(noise.copy(), origin, unit, colors[0], ('NUM',))
        with patch('pop2.controls_page.draw_keycap', side_effect=AssertionError('drawn again')):
            controls_page.draw_keyboard(noise.copy(), origin, unit, dict(colors[0]), frozenset({'NUM'}))

    def test_lock_lights_follow_the_real_keyboard(self):
        page = self.page()
        self.assertEqual(page.locks, {'NUM'})  # until the real state is read
        self.assertTrue(page.refresh_locks(lambda: frozenset({'CAPS', 'SCRL'})))
        self.assertFalse(page.refresh_locks(lambda: frozenset({'CAPS', 'SCRL'})))
        self.assertFalse(page.refresh_locks(lambda: None))  # unreadable: keep what is shown
        image = page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())
        left, top, right, _bottom = led_rect(ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT)
        step = (right - left) / len(controls_art.LEDS)
        for index, name in enumerate(controls_art.LEDS):
            cx = round(left + step * (index + .5))
            with self.subTest(light=name):
                self.assertEqual(image.getpixel((cx + 1, top + 11))[:3],
                                 controls_art.LED_GREEN[1 if name in ('CAPS', 'SCRL') else 0])

    def test_lock_lights_read_the_windows_toggle_bit_and_handle_unsupported_desktops(self):
        states = {0x90: 0x8000, 0x14: 1, 0x91: 0x8001}  # Num held but off; Caps and Scroll on
        windll = SimpleNamespace(user32=SimpleNamespace(GetKeyState=lambda code: states.get(code, 0)))
        with patch.object(controls_page.sys, 'platform', 'win32'), patch('ctypes.windll', windll, create=True):
            self.assertEqual(lock_lights(), {'CAPS', 'SCRL'})
        with patch.object(controls_page.sys, 'platform', 'other'):
            self.assertIsNone(lock_lights())

    def test_xkb_lock_lights_use_named_positions_and_tolerate_missing_display(self):
        x = Mock()

        def state(_display, device, pointer):
            self.assertEqual(device, 0x100)
            pointer._obj.value = 0b110
            return 0

        x.XkbGetIndicatorState.side_effect = state
        with (patch('sys.platform', 'linux'),
              patch('pop2.x11_desktop._connection', return_value=(x, 7)) as connection,
              patch('pop2.x11_desktop._indicators', return_value={'SCRL': 2, 'NUM': 1, 'CAPS': 4})):
            self.assertEqual(lock_lights(), {'CAPS', 'SCRL'})
            x.XkbGetIndicatorState.side_effect = lambda *_: 1
            self.assertIsNone(lock_lights())
            connection.side_effect = OSError
            self.assertIsNone(lock_lights())

    def test_mac_keyboard_shows_caps_lock_and_keeps_the_keypad_numeric(self):
        with (patch('sys.platform', 'darwin'), patch('pop2.mac_desktop._objc'),
              patch('pop2.mac_desktop._read') as read):
            read.return_value = 1 << 16
            self.assertEqual(lock_lights(), {'NUM', 'CAPS'})
            read.return_value = 1 << 17  # Shift held
            self.assertEqual(lock_lights(), {'NUM'})
            read.return_value = None
            self.assertIsNone(lock_lights())

    def test_window_redraws_when_a_lock_light_changes(self):
        host = RoutedHost()
        host.render = Mock()
        page = self.page()
        host.game_menu = SimpleNamespace(page='controls', controls_page=page)
        with patch('pop2.controls_page.lock_lights', return_value=frozenset({'NUM', 'CAPS'})):
            host.watch_lock_lights()
            host.render.assert_called_once()
            host.watch_lock_lights()  # unchanged: no redraw, still watching
            host.render.assert_called_once()
        host.root.after.assert_called_with(host.LOCK_POLL_MS, host.watch_lock_lights)
        host.game_menu = None
        host.root.after.reset_mock()
        host.watch_lock_lights()  # the page has closed: the watch ends
        host.root.after.assert_not_called()

    def test_every_view_and_style_draws(self):
        font = FakeFont()
        for device in ('keyboard', 'controller'):
            for view in ('overview', 'remap'):
                for style in ('xbox', 'playstation', 'nintendo'):
                    page = self.page(pads=(PadState(1, 'Pad', style),))
                    page.device, page.view = device, view
                    page.listening = ('up', 1) if view == 'remap' else None
                    image = page.draw(Image.new('RGBA', (512, 384), 'black'), font)
                    self.assertEqual(image.size, (512, 384))


class PadArtTests(unittest.TestCase):
    """The drawn controller: tidy callouts and an exact distance field."""

    STYLES = ('xbox', 'playstation', 'nintendo')
    ROUND = {'leftstick': controls_art.STICK_WELL, 'rightstick': controls_art.STICK_WELL,
             'dpad': controls_art.DPAD_DISH, 'a': controls_art.FACE_RADIUS,
             'b': controls_art.FACE_RADIUS, 'x': controls_art.FACE_RADIUS,
             'y': controls_art.FACE_RADIUS, 'back': 6, 'start': 6, 'guide': controls_art.GUIDE_RADIUS,
             'misc1': 5}

    @staticmethod
    def polyline(side, line, path):
        return [(BRACKET_X[side], line), *path]

    @staticmethod
    def crosses(p, q, r, s):
        def turn(a, b, c):
            value = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            return (value > 0) - (value < 0)
        return turn(p, q, r) * turn(p, q, s) < 0 and turn(r, s, p) * turn(r, s, q) < 0

    @staticmethod
    def clearance(point, a, b):
        (px, py), (ax, ay), (bx, by) = point, a, b
        dx, dy = bx - ax, by - ay
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / max(1e-9, dx * dx + dy * dy)))
        return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** .5

    def test_callout_lines_neither_cross_nor_touch_another_button(self):
        for style in self.STYLES:
            cx, cy, reach = controls_art.FACE_FRAMES[controls_art.layout_name(style)]
            cy += controls_art.ABOVE
            art = controls_art.pad_art(style)
            lines = {name: self.polyline(side, line, path)
                     for name, (side, _first, line, _buttons, path) in art.groups.items()}
            frame = list(zip(art.frame, art.frame[1:]))
            for name, line in lines.items():
                segments = list(zip(line, line[1:]))
                buttons = art.groups[name][3]
                for other, centre in art.points.items():
                    if other in buttons or other not in self.ROUND or (name == 'face' and other in 'abxy'):
                        continue
                    with self.subTest(style=style, line=name, near=other):
                        self.assertGreater(min(self.clearance(centre, *segment) for segment in segments),
                                           self.ROUND[other] + 1)
                for other, other_line in lines.items():
                    if other <= name:
                        continue
                    with self.subTest(style=style, line=name, other=other):
                        self.assertFalse(any(self.crosses(*first, *second)
                                             for first in segments
                                             for second in zip(other_line, other_line[1:])))
                if name != 'face':
                    # Only the face group's line reaches the face buttons' frame.
                    with self.subTest(style=style, line=name, near='frame'):
                        self.assertFalse(any(self.crosses(*first, *second) for first in segments
                                             for second in frame))
                        self.assertTrue(all(abs(x - cx) + abs(y - cy) > reach for x, y in line))

    def test_callout_lines_run_level_then_straight_up_or_down(self):
        for style in self.STYLES:
            for name, (side, _first, line, _buttons, path) in controls_art.pad_art(style).groups.items():
                points = self.polyline(side, line, path)
                with self.subTest(style=style, group=name):
                    self.assertEqual(points[1][1], line)  # leaves its bracket level
                    self.assertLessEqual(len(points), 3)  # bends at most once
                    for (x0, y0), (x1, y1) in zip(points, points[1:]):
                        self.assertTrue(x0 == x1 or y0 == y1)

    def test_face_frame_keeps_clear_of_the_buttons_round_it(self):
        for style in self.STYLES:
            cx, cy, reach = controls_art.FACE_FRAMES[controls_art.layout_name(style)]
            cy += controls_art.ABOVE
            for button, centre in controls_art.pad_art(style).points.items():
                if button not in self.ROUND:
                    continue
                nearest = abs(centre[0] - cx) + abs(centre[1] - cy)
                with self.subTest(style=style, button=button):
                    if button in 'abxy':
                        # inside, with room to spare all round
                        self.assertLess(nearest + self.ROUND[button] * 2 ** .5, reach)
                    else:
                        self.assertGreater(nearest - self.ROUND[button] * 2 ** .5, reach)

    def test_labels_sit_on_one_grid_and_never_share_a_row(self):
        rows = {row + controls_art.ABOVE for row in controls_art.ROWS}
        for style in self.STYLES:
            used = {}
            for name, (side, first, line, buttons, _path) in controls_art.pad_art(style).groups.items():
                block = [first + 18 * index for index in range(len(buttons))]
                with self.subTest(style=style, group=name):
                    self.assertTrue(set(block) <= rows)
                    self.assertIn(line, block)
                    for row in block:
                        self.assertNotIn((side, row), used)
                        used[side, row] = name

    def test_every_drawn_bindable_button_has_a_callout(self):
        for style in self.STYLES:
            art = controls_art.pad_art(style)
            members = {button for _side, _first, _line, buttons, _path in art.groups.values()
                       for button in buttons}
            self.assertIn('move', members)
            for button in PAD_BINDABLE:
                if button in art.points or button.endswith(('shoulder', 'trigger')):
                    with self.subTest(style=style, button=button):
                        self.assertIn(button, members)

    def test_a_callout_draws_the_line_it_worked_out_once(self):
        # Each pixel's colour was worked out from the pad under it for each option the
        # pointer reached: most of the controller page's drawing.
        for style in ('xbox', 'playstation', 'nintendo'):
            page = ControlsPage(Bindings('keyboard'), Bindings('controller'),
                                pads=(PadState(1, 'Pad', style),))
            page.device = 'controller'
            art = controls_art.pad_art(page.style)
            origin = page.PAD_ORIGIN
            for _name, _side, _line, points, _rows in page.callouts():
                with self.subTest(style=style, line=points[0]):
                    expected = Image.effect_noise((512, 384), 50).convert('RGBA')
                    drawn = expected.copy()
                    for x, y in line_pixels(points):
                        px, py = x - origin[0], y - origin[1]
                        over = ((0 <= px < art.image.width and 0 <= py < art.image.height)
                                and art.image.getpixel((px, py)))
                        light = over and over[3] and sum(over[:3]) > 330
                        expected.putpixel((x, y), (*(controls_art.INK if light else controls_page.LINE), 255))
                    controls_page.draw_callout(drawn, points, art, origin)
                    self.assertEqual(drawn.tobytes(), expected.tobytes())
                    with patch('pop2.controls_page.line_pixels', side_effect=AssertionError('worked out again')):
                        again = expected.copy()
                        controls_page.draw_callout(again, points, art, origin)
                    self.assertEqual(again.tobytes(), expected.tobytes())

    def test_moving_a_button_changes_only_its_own_callout(self):
        def labels(page):
            return {button: label for _name, _side, _line, _points, rows in page.callouts()
                    for button, label, _action, _y in rows}

        page = ControlsPage(Bindings('keyboard'), Bindings('controller'),
                            pads=(PadState(1, 'Pad', 'xbox'),))
        before = labels(page)
        self.assertEqual(before['move'], 'Move')
        self.assertEqual(before['a'], 'Jump')
        self.assertNotIn('leftstick', before)
        self.assertEqual(before['dpad'], 'Move')
        self.assertEqual(before['righttrigger'], 'Grab')
        self.assertNotIn('leftshoulder', before)
        self.assertNotIn('leftshoulders', {entry[0] for entry in page.callouts()})
        page.controller.assign('sword', 1, 'leftshoulder')
        after = labels(page)
        self.assertEqual(after['leftshoulder'], 'Sword')
        self.assertEqual({k: v for k, v in after.items() if k != 'leftshoulder'}, before)

    def test_a_group_lists_its_bound_buttons_from_its_first_row(self):
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'),
                            pads=(PadState(1, 'Pad', 'xbox'),))
        page.controller.slots['time'] = [None, None]  # Y left unbound
        face = next(entry for entry in page.callouts() if entry[0] == 'face')
        first = page.PAD_ORIGIN[1] + controls_art.GROUPS['xbox']['face'][1] + controls_art.ABOVE
        self.assertEqual([(button, y) for button, _label, _action, y in face[4]],
                         [('x', first), ('b', first + 18), ('a', first + 36)])

    def test_distance_field_matches_brute_force(self):
        mask = controls_art.body_mask()[::3, ::3]
        fast = controls_art.distance_inside(mask)
        inside = np.argwhere(mask)
        outside = np.argwhere(np.pad(~mask, 1, constant_values=True)) - 1
        for y, x in inside[::17]:
            expected = np.sqrt(((outside - (y, x)) ** 2).sum(axis=1)).min()
            self.assertAlmostEqual(float(fast[y, x]), float(expected), places=4)

    def test_guide_coin_is_a_whole_disc_with_its_outline_round_it(self):
        coin = controls_art.GUIDE_COIN
        disc = controls_art.circle_mask(controls_art.GUIDE_RADIUS)
        drawn = np.array([[cell != ' ' for cell in row] for row in coin])
        self.assertTrue((drawn == disc).all())
        outline = np.array([[cell == '0' for cell in row] for row in coin])
        self.assertTrue(outline[controls_art.edge(disc)].all())
        self.assertTrue(all(cell == ' ' or int(cell) < len(controls_art.COIN) for row in coin for cell in row))

    def test_shading_never_bites_into_a_shape(self):
        for mask, shading in ((controls_art.rounded(15, 11, 5), dict(rim=2, bias=.1)),
                              (controls_art.circle_mask(6, slack=1.0), dict(rim=2, dome=.3)),
                              (controls_art.dpad_cross(), dict(rim=3, bias=.15))):
            with self.subTest(shape=mask.shape):
                self.assertTrue(((controls_art.lit_levels(mask, **shading) > 0) == mask).all())

    def test_sticks_and_dpad_sit_centred_in_their_dishes(self):
        # The pad's own, and the small ones of the legends drawn by the same code.
        stick, dpad = controls_art.stick, controls_art.dpad
        for draw, args, size, ramp, least in (
                (stick, (), controls_art.STICK_WELL, controls_art.FRIEZE, 300),
                (dpad, (), controls_art.DPAD_DISH, controls_art.TAPESTRY, 300),
                (stick, controls_art.ICON_STICK, controls_art.ICON_STICK[0], controls_art.FRIEZE, 40),
                (dpad, controls_art.ICON_DPAD, controls_art.ICON_DPAD[0], controls_art.TAPESTRY, 40)):
            image = Image.new('RGBA', (2 * size + 1, 2 * size + 1), (0, 0, 0, 0))
            draw(image, (size, size), *args)
            pixels = np.array(image)[:, :, :3]
            # The cap or cross: every pixel in its own colours, mirrored both ways.
            part = np.zeros(pixels.shape[:2], bool)
            for color in ramp:
                part |= (pixels == color).all(axis=2)
            well = np.zeros(pixels.shape[:2], bool)
            for color in controls_art.WELL:
                well |= (pixels == color).all(axis=2)
            with self.subTest(part=draw.__name__, size=size):
                self.assertGreater(part.sum(), least)
                self.assertTrue((part == part[::-1]).all() and (part == part[:, ::-1]).all())
                self.assertGreater(well.sum(), least // 4)  # its dark dish shows round it

    def test_legend_icons_are_round_and_their_letters_centred(self):
        disc = controls_art.circle_mask(6, slack=1.0)
        for token in ('a', 'b', 'x', 'y', 'leftshoulder', 'rightshoulder', 'lefttrigger', 'righttrigger'):
            icon = np.array(controls_art.button_icon(token, 'xbox'))
            shape = icon[:, :, 3] > 0
            if token in 'abxy':
                letter = (icon[:, :, :3] == controls_art.SHELL[5]).all(axis=2)
            else:  # ink inside the outline, which is the same colour
                letter = (icon[:, :, :3] == controls_art.INK).all(axis=2) & ~controls_art.edge(shape)
            rows, columns = np.nonzero(shape)
            letter_rows, letter_columns = np.nonzero(letter)
            with self.subTest(token=token):
                self.assertTrue(letter.any())
                self.assertEqual(rows.min() + rows.max(), letter_rows.min() + letter_rows.max())
                self.assertEqual(columns.min() + columns.max(), letter_columns.min() + letter_columns.max())
                if token in 'abxy':  # a round button, not an octagon
                    self.assertTrue((shape[:, 2:15] == disc).all())

    def test_callout_lines_stop_short_of_their_controls(self):
        gap = controls_art.LINE_GAP
        for style in self.STYLES:
            art = controls_art.pad_art(style)
            height, width = art.controls.shape
            for name, (side, _first, line, _buttons, path) in art.groups.items():
                if name == 'face':  # it meets the frame round the face buttons
                    continue
                points = self.polyline(side, line, path)
                (x0, y0), (x1, y1) = points[-2:]
                dx, dy = (x1 > x0) - (x1 < x0), (y1 > y0) - (y1 < y0)
                ahead = [bool(art.controls[y1 + dy * step, x1 + dx * step]) for step in range(1, gap + 2)]
                with self.subTest(style=style, group=name):
                    self.assertEqual(ahead, [False] * gap + [True])
                    self.assertFalse(any(art.controls[y, x] for x, y in line_pixels(points)
                                         if 0 <= x < width and 0 <= y < height))

    def test_windows_flag_is_uncoloured_fits_its_key_and_fades_to_the_left(self):
        left, top, right, bottom = next(rect for token, _label, rect in keyboard_keys(
            ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT) if token == 'Win_L')
        width, height = right - left + 1, bottom - top + 1
        image = Image.new('RGBA', (width, height), (0, 0, 0, 0))
        draw_keycap(image, (0, 0, width - 1, height - 1), 'Win_L', 'WIN')
        plain = np.array(controls_art.keycap(width, height, None, True))
        drawn = np.array(image)
        flag = (drawn != plain).any(axis=2)
        rows, columns = np.nonzero(flag)
        # A pixel of the key's top left clear all round (its top ends 4 rows above the bottom).
        self.assertGreater(rows.min(), 1)
        self.assertLess(rows.max(), height - 6)
        self.assertGreater(columns.min(), 0)
        self.assertLess(columns.max(), width - 2)
        # Only shades between the key's top and its ink.
        paper, ink = np.array(controls_art.KEY_DARK[4]), np.array(controls_art.legend_ink(None, True))
        tones = {tuple(np.round(paper + (ink - paper) * n / 9).astype(int)) for n in range(1, 10)}
        self.assertTrue(all(tuple(int(v) for v in drawn[y, x, :3]) in tones for y, x in zip(rows, columns)))
        # The trail left of the flag only grows fainter outwards.
        cells = controls_art.WINDOWS_FLAG
        body = min(row.index('9') for row in cells if '9' in row)
        darkest = [max((int(row[x]) for row in cells if row[x] != '.'), default=0) for x in range(body)]
        seen = [value for value in reversed(darkest) if value]
        self.assertTrue(seen and seen == sorted(seen, reverse=True) and seen[-1] < seen[0])
        # Its particles are single pixels: none touches another or the frame.
        drawn_cells = {(x, y) for y, row in enumerate(cells) for x, cell in enumerate(row) if cell != '.'}
        for y, row in enumerate(cells):
            for x, cell in enumerate(row):
                if cell not in '.9':
                    with self.subTest(particle=(x, y)):
                        self.assertFalse({(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)} & drawn_cells)
        # Four solid panes of one size, a pixel apart, the right pair a row lower.
        ink = {(x, y) for y, row in enumerate(cells) for x, cell in enumerate(row) if cell == '9'}
        panes = []
        while ink:
            stack, pane = [ink.pop()], set()
            while stack:
                x, y = stack.pop()
                pane.add((x, y))
                for near in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if near in ink:
                        ink.remove(near)
                        stack.append(near)
            xs, ys = [x for x, _ in pane], [y for _, y in pane]
            box = (min(xs), min(ys), max(xs), max(ys))
            self.assertEqual(len(pane), (box[2] - box[0] + 1) * (box[3] - box[1] + 1))
            panes.append(box)
        self.assertEqual(len(panes), 4)
        self.assertEqual(len({(r - l, b - t) for l, t, r, b in panes}), 1)
        (a, b), (c, d) = sorted(sorted(panes)[:2], key=lambda p: p[1]), sorted(sorted(panes)[2:], key=lambda p: p[1])
        self.assertEqual(c[0], a[2] + 2)
        self.assertEqual(b[1], a[3] + 2)
        self.assertEqual((c[1], d[1]), (a[1] + 1, b[1] + 1))

    def test_shell_top_is_one_unbroken_line(self):
        for layout, shape in controls_art.SHAPES.items():
            body = controls_art.body_mask(layout)
            top = np.nonzero(body.any(axis=1))[0][0]
            columns = np.nonzero(body[top])[0]
            with self.subTest(layout=layout):
                self.assertEqual(len(columns), columns[-1] - columns[0] + 1)
                self.assertEqual(top, shape.shell[0][1] + controls_art.ABOVE)

    def test_playstation_pads_draw_a_dualsense(self):
        # Not the Xbox shell with a touchpad stuck on: its own outline, a
        # dark centre round the sticks, a touchpad lit blue at its sides and
        # a D-pad of four separate keys.
        self.assertFalse((controls_art.body_mask('playstation') == controls_art.body_mask('xbox')).all())
        art = controls_art.pad_art('playstation')
        pixels = np.array(art.image)[:, :, :3]

        def colours(ramp):
            found = np.zeros(pixels.shape[:2], bool)
            for color in ramp:
                found |= (pixels == color).all(axis=2)
            return found

        plate = colours(controls_art.PLATE[1:])
        logo = colours(controls_art.COIN)  # the PS button sits there
        (lx, ly), (rx, _ry) = art.points['leftstick'], art.points['rightstick']
        rows, columns = slice(ly - 4, ly + 5), slice(lx + controls_art.STICK_WELL + 2, rx - controls_art.STICK_WELL - 2)
        self.assertGreater(plate[rows, columns][~logo[rows, columns]].mean(), .9)
        self.assertTrue(logo[art.points['guide'][1], columns].any())
        pad = controls_art.touchpad_mask()
        self.assertTrue(art.controls[pad].all())
        blue = colours(controls_art.FRIEZE)
        sides = blue[pad.any(axis=1)]
        self.assertTrue(sides.any() and not blue[pad].any())
        cx, cy = art.points['dpad']
        keys = colours(controls_art.TAPESTRY)[cy - 22:cy + 23, cx - 22:cx + 23]
        self.assertEqual(self.pieces(keys), 4)
        self.assertFalse(keys[22, 22])  # the centre between them is clear

    def test_dualsense_centre_parts_share_one_centre(self):
        # The grille, the PS mark and the Mic button are even widths centred
        # between columns 120 and 121, one above the other.
        holes = {(x + dx, y + dy) for x, y in controls_art.SPEAKER for dx, dy in controls_art.SPEAKER_HOLE}
        self.assertEqual({x for x, _y in holes}, {241 - x for x, _y in holes})
        for y in {y for _x, y in holes}:
            row = [x for x, hole_y in holes if hole_y == y]
            self.assertEqual(min(row) + max(row), 241)
        art = controls_art.pad_art('playstation')
        between = slice(100, 141)  # between the stick wells
        for name, height in (('guide', len(controls_art.PS_LOGO)), ('misc1', 4)):
            y = art.points[name][1]
            drawn = art.controls[y - height // 2:y + height // 2, between]
            columns = np.nonzero(drawn.any(axis=0))[0] + between.start
            with self.subTest(name=name):
                self.assertEqual(columns.min() + columns.max(), 241)
        # the grille sits just below the touchpad, a clear row or two between
        pad_bottom = np.nonzero(controls_art.touchpad_mask()[:, 120])[0].max()
        self.assertIn(min(y for _x, y in holes) + controls_art.ABOVE - pad_bottom, (2, 3))

    def test_dualsense_outlines_are_exact_mirror_images(self):
        # Its right side steps exactly as its left does: the dark centre's
        # edge down each grip, the touchpad's sides, the shell and shoulders.
        body = controls_art.body_mask('playstation')
        triggers, bumpers = controls_art.shoulder_masks(body, 'playstation')
        masks = {'body': body, 'plate': controls_art.plate_mask(body), 'touchpad': controls_art.touchpad_mask(),
                 'triggers': triggers, 'bumpers': bumpers}
        for name, mask in masks.items():
            with self.subTest(name=name):
                self.assertTrue((mask == mask[:, ::-1]).all())

    def test_dualsense_dark_centre_edge_steps_evenly(self):
        # Down each grip the ivory meets the dark centre in clean pixel
        # runs: one column at a time, never more than three rows to a step
        # below the touchpad, and only even steps of two or three rows
        # (alternating at most) once it has turned down the grip.
        columns = controls_art.plate_edge()
        runs = [len(list(group)) for _column, group in itertools.groupby(columns)]
        self.assertEqual(set(np.diff(columns)), {0, -1})
        self.assertTrue(all(1 <= run <= 3 for run in runs[1:-1]))
        grip = runs[runs.index(3, 4):-1]  # from the first three-row step
        self.assertTrue(set(grip) <= {2, 3})
        self.assertEqual(grip[-11:], [3] * 10 + [2])  # then it turns into the grip's end
        body = controls_art.body_mask('playstation')
        plate = controls_art.plate_mask(body)
        for y, x in enumerate(columns, controls_art.PLATE_TOP + controls_art.ABOVE):
            if body[y, x - 1]:
                with self.subTest(row=y):
                    self.assertEqual(int(np.argmax(plate[y])), x)

    def test_shadowed_right_rim_has_no_pale_pixels(self):
        # Where the right-hand outline steps outwards, the pixel inside it
        # keeps the shadow's shade rather than catching the light.
        for style in ('playstation', 'xbox'):
            body = controls_art.body_mask(controls_art.layout_name(style))
            rim = controls_art.edge(body)
            inner = body & ~rim
            art = controls_art.pad_art(style)
            pixels = np.array(art.image)[:, :, :3]
            levels = np.full(body.shape, -1)
            for level, color in enumerate(controls_art.SHELL):
                levels[(pixels == color).all(axis=2)] = level
            levels[art.controls] = -1  # the shell only, not the shoulders or buttons on it
            for y, x in np.argwhere(inner[:, 1:-1] & rim[:, 2:] & inner[:, :-2]):
                x += 1
                if x > 120 and levels[y, x] > 0 and levels[y, x - 1] > 0:
                    with self.subTest(style=style, x=x, y=y):
                        self.assertLessEqual(levels[y, x], levels[y, x - 1])

    def test_dualsense_top_bows_up_towards_the_middle(self):
        # Highest at the centre, then a pixel lower at a time towards the
        # wings, never rising again; the touchpad's top is the shell's own.
        body = controls_art.body_mask('playstation')
        pad = controls_art.touchpad_mask()
        tops = [int(np.argmax(body[:, x])) for x in range(61, 121)]
        self.assertEqual(tops, sorted(tops, reverse=True))
        self.assertEqual(tops[0] - tops[-1], 2)
        for x in range(76, 121):
            self.assertEqual(np.argmax(pad[:, x]), np.argmax(body[:, x]))

    def test_create_and_options_ends_round_off_a_step_at_a_time(self):
        # No corner pixel pokes out: from each end the pill widens by one
        # pixel a side per row until it is full width.
        for height in (13, 15):
            mask = controls_art.capsule(9, height)
            insets = [int(np.argmax(row)) for row in mask]
            with self.subTest(height=height):
                self.assertEqual(insets[:3], [2, 1, 0])
                self.assertEqual(insets, insets[::-1])
                self.assertTrue((mask == mask[:, ::-1]).all())

    @staticmethod
    def pieces(mask):
        """4-connected pieces of a mask."""
        seen = np.zeros_like(mask)
        count = 0
        for y, x in np.argwhere(mask):
            if seen[y, x]:
                continue
            count += 1
            stack = [(y, x)]
            while stack:
                y, x = stack.pop()
                if 0 <= y < mask.shape[0] and 0 <= x < mask.shape[1] and mask[y, x] and not seen[y, x]:
                    seen[y, x] = True
                    stack += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
        return count

    def test_playstation_symbols_sit_centred_on_their_buttons(self):
        for radius, image_size in ((controls_art.FACE_RADIUS, 21), (6, 13)):
            for button in 'abxy':
                image = Image.new('RGBA', (image_size, image_size), (0, 0, 0, 0))
                centre = (image_size // 2, image_size // 2)
                controls_art.face_button(image, centre, button, 'playstation', radius)
                pixels = np.array(image)
                shape = pixels[:, :, 3] > 0
                dome = np.zeros(shape.shape, bool)
                for color in controls_art.WELL:
                    dome |= (pixels[:, :, :3] == color).all(axis=2)
                ink = shape & ~dome
                rows, columns = np.nonzero(shape)
                ink_rows, ink_columns = np.nonzero(ink)
                with self.subTest(button=button, radius=radius):
                    self.assertTrue(ink.any())
                    self.assertEqual(rows.min() + rows.max(), ink_rows.min() + ink_rows.max())
                    self.assertEqual(columns.min() + columns.max(), ink_columns.min() + ink_columns.max())

    def test_stick_dish_edge_is_a_whole_circle(self):
        levels = controls_art.stick_cap()
        pad = controls_art.STICK_CAP - controls_art.STICK_DISH
        ring = np.pad(controls_art.edge(controls_art.circle_mask(controls_art.STICK_DISH)), pad)
        self.assertTrue((levels[ring] == 1).all())
        self.assertFalse((levels[~ring] == 1).any())

    def test_default_actions_take_their_xbox_buttons_colours(self):
        bindings = Bindings('controller')
        for button in 'abxy':
            action = next(action for action in bindings.actions if button in bindings.keys(action))
            with self.subTest(button=button, action=action):
                self.assertEqual(ACTION_COLORS[action], controls_art.XBOX_COLORS[button])

    def test_keyboard_draws_the_keypad_and_no_key_overlaps_another(self):
        keys = keyboard_keys(ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT)
        tokens = {token for token, _label, _rect in keys}
        self.assertTrue({'KP_0', 'KP_5', 'KP_Enter', 'KP_Add', 'Pause'} <= tokens)
        rects = [rect for _token, _label, rect in keys]
        for index, (left, top, right, bottom) in enumerate(rects):
            for other in rects[index + 1:]:
                self.assertFalse(left <= other[2] and other[0] <= right and top <= other[3] and other[1] <= bottom,
                                 ((left, top, right, bottom), other))


class LivePadTests(unittest.TestCase):
    """The controller overview draws the pad as the real one is held."""

    STYLES = ('xbox', 'playstation', 'nintendo')
    PADS = ('xbox', 'playstation')   # the drawings the live pad's callouts are checked on

    def page(self, style='xbox'):
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'), pads=(PadState(1, 'Pad', style),))
        page.switch_device('controller')
        return page

    @staticmethod
    def held(page, buttons=(), **axes):
        pad = PadState(1, 'Pad', page.style, frozenset(buttons), axes)
        return page.follow_pads((pad,), PadReader().inputs((pad,)))

    @staticmethod
    def changed(before, after):
        return np.argwhere((np.array(before) != np.array(after)).any(axis=2))

    def test_a_pad_at_rest_is_the_drawn_pad(self):
        for style in self.STYLES:
            with self.subTest(style=style):
                art = controls_art.pad_art(style).image
                self.assertIs(controls_art.pad_live(style, controls_art.REST), art)
                # Laid part by part over the shell, the same pixels as laid on one layer at once.
                composed = controls_art.pad_live(style, controls_art.PadView(lit=(('nothing', None),)))
                self.assertEqual(composed.tobytes(), art.tobytes())
                page = self.page(style)
                self.assertFalse(self.held(page))
                self.assertEqual(page.pad_view, controls_art.REST)

    def test_a_pressed_control_lights_only_itself_in_its_actions_colour(self):
        for style in self.STYLES:
            rest = controls_art.pad_art(style).image
            names = {name for name, _only in controls_art.part_order(style)}
            for control in sorted(controls_page.LIT_CONTROLS):
                part = {'leftstick': 'leftcap', 'rightstick': 'rightcap'}.get(control, control)
                if part not in names and control not in controls_art.SHOULDERS:
                    continue
                with self.subTest(style=style, control=control):
                    page = self.page(style)
                    self.assertTrue(self.held(page, (control,)))
                    lit = controls_art.pad_live(style, page.pad_view)
                    changed = self.changed(rest, lit)
                    self.assertGreater(len(changed), 8)
                    sprite, (x, y) = controls_art.part_sprite(style, part)
                    (top, left), (bottom, right) = changed.min(axis=0), changed.max(axis=0)
                    self.assertTrue(x <= left and right < x + sprite.width and y <= top and bottom < y + sprite.height)
                    color = page.control_color(control)
                    glow = set(controls_art.glow_ramp(color, (0, 0, 0))[1:]) | set(controls_art.coin_glow(color)[1:])
                    pixels = np.array(lit)[:, :, :3]
                    self.assertTrue(any(tuple(int(v) for v in pixels[y, x]) in glow for y, x in changed))
                    self.held(page)
                    self.assertEqual(page.pad_view, controls_art.REST)
        page = self.page()
        self.assertEqual(page.control_color('a'), ACTION_COLORS['up'])
        self.assertEqual(page.control_color('x'), ACTION_COLORS['sword'])
        self.assertEqual(page.control_color('misc1'), controls_page.NEUTRAL_GLOW)
        page.controller.assign('sword', 1, 'y')
        self.assertEqual(page.control_color('y'), ACTION_COLORS['sword'])
        # The D-pad is one control, in Move's colour, whichever arm is pressed.
        self.assertEqual({page.control_color(arm) for arm in controls_art.DPAD_ARMS}, {ACTION_COLORS['left']})
        # The shoulders light in pairs, the same on both sides, whatever they do.
        page.controller.assign('sword', 1, 'leftshoulder')
        self.assertEqual(page.control_color('leftshoulder'), page.control_color('rightshoulder'))
        self.assertEqual(page.control_color('lefttrigger'), page.control_color('righttrigger'))
        self.assertNotEqual(page.control_color('lefttrigger'), page.control_color('leftshoulder'))

    def test_a_pressed_button_stays_where_it_is(self):
        # Sunk into the pad by one pixel or two, it looked worse than only lit (the user's
        # verdict): a pressed control is its lit picture, in its own place.
        for style in ('xbox', 'playstation'):
            page = self.page(style)
            for name in ('a', 'start', 'guide', 'dpup', 'rightshoulder'):
                with self.subTest(style=style, name=name):
                    color = page.control_color(name)
                    self.held(page, (name,))
                    sprite, (x, y) = controls_art.part_sprite(style, name, color)
                    lit = np.array(sprite)
                    mask = lit[:, :, 3] > 0
                    image = np.array(controls_art.pad_live(style, page.pad_view))
                    self.assertTrue((image[y:y + lit.shape[0], x:x + lit.shape[1]][mask] == lit[mask]).all())
        self.assertFalse(hasattr(controls_art, 'sunk'))

    def test_the_dpad_and_move_icons_light_only_the_way_they_are_held(self):
        page = self.page()
        color = page.control_color('dpad')
        for style in ('xbox', 'playstation'):
            rest = np.array(controls_art.button_icon('dpad', style))

            def lit(arms):
                return (np.array(controls_art.button_icon('dpad', style, color, frozenset(arms))) != rest).any(axis=2)

            singles = {name: lit((name,)) for name in controls_art.DPAD_ARMS}
            for turns, name in enumerate(controls_art.DPAD_ARMS):
                with self.subTest(style=style, arm=name):
                    # Each arm lights on its own side of the icon's centre (8, 6), apart.
                    ys, xs = np.nonzero(singles[name])
                    dx, dy = xs.mean() - 8, ys.mean() - 6
                    self.assertEqual((round(dx / 3), round(dy / 3)) if abs(dx) > abs(dy) else (0, round(dy / 3)),
                                     {0: (0, -1), 1: (1, 0), 2: (0, 1), 3: (-1, 0)}[turns])
                    for other in controls_art.DPAD_ARMS[turns + 1:]:
                        self.assertFalse((singles[name] & singles[other]).any())
            for arms in controls_page.DPAD_HOLDS:
                with self.subTest(style=style, arms=sorted(arms)):
                    expected = np.zeros_like(singles['dpup'])
                    for name in arms:
                        expected |= singles[name]
                    self.assertTrue((lit(arms) == expected).all())
        # Move lights its stick and the arrow on the side the stick leans to, only.
        self.held(page, leftx=-1.0)
        self.assertEqual(page.icon_parts('move'), frozenset({'left'}))
        self.held(page, leftx=1.0)
        self.assertEqual(page.icon_parts('move'), frozenset({'right'}))
        self.held(page, lefty=-1.0)
        self.assertEqual(page.icon_parts('move'), frozenset())
        self.held(page, ('dpup', 'dpleft'))
        self.assertEqual(page.icon_parts('dpad'), frozenset({'dpup', 'dpleft'}))
        move = page.control_color('move')
        rest = np.array(controls_art.button_icon('move', 'xbox'))
        for parts in controls_page.MOVE_HOLDS:
            with self.subTest(parts=sorted(parts)):
                icon = np.array(controls_art.button_icon('move', 'xbox', move, parts))
                for arrow, side in zip(controls_art.MOVE_ARROWS, controls_art.MOVE_SIDES):
                    lit = any(tuple(icon[y, x][:3]) == move for x, y in arrow)
                    self.assertEqual(lit, side in parts)
                    if side not in parts:
                        self.assertTrue(all((icon[y, x] == rest[y, x]).all() for x, y in arrow))
        # Wholly lit as before when no parts are named (the remap list, the other buttons).
        whole = np.array(controls_art.button_icon('move', 'xbox', move))
        self.assertTrue(all(tuple(whole[y, x][:3]) == move for arrow in controls_art.MOVE_ARROWS for x, y in arrow))

    def test_dualsense_face_buttons_light_in_their_symbols_colours(self):
        page = self.page('playstation')
        symbols = {'a': 'cross', 'b': 'circle', 'x': 'square', 'y': 'triangle'}
        for button, color in controls_art.PS_COLORS.items():
            with self.subTest(button=symbols[button]):
                self.assertEqual(page.control_color(button), color)
                # Not the Xbox button's colour that the action took.
                self.assertNotEqual(color, controls_art.XBOX_COLORS[button])
                self.held(page, (button,))
                image = np.array(page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont()))[:, :, :3]
                row = next(row for entry in page.callouts() for row in entry[4] if row[0] == button)
                # Its label (FakeFont's box) lights in it too.
                self.assertTrue((image[row[3] - 8:row[3] + 12] == controls_page.label_glow(color)).all(axis=2).any())
        # Whatever they do: a remapped one keeps its symbol's colour.
        page.controller.assign('sword', 1, 'y')
        self.assertEqual(page.control_color('y'), controls_art.PS_COLORS['y'])
        # Triangle green and Move's turquoise never look alike.
        self.assertGreater(math.dist(controls_art.PS_COLORS['y'], ACTION_COLORS['left']), 40)
        # The Xbox keeps lighting them by what they do.
        xbox = self.page('xbox')
        xbox.controller.assign('sword', 1, 'y')
        self.assertEqual(xbox.control_color('y'), ACTION_COLORS['sword'])

    def test_a_dpad_arm_lights_on_its_own(self):
        for style in ('xbox', 'nintendo'):
            cx, cy = controls_art.pad_art(style).points['dpad']
            rest = controls_art.pad_art(style).image
            for arm, (dx, dy) in zip(controls_art.DPAD_ARMS, ((0, -1), (1, 0), (0, 1), (-1, 0))):
                with self.subTest(style=style, arm=arm):
                    page = self.page(style)
                    self.held(page, (arm,))
                    changed = self.changed(rest, controls_art.pad_live(style, page.pad_view))
                    # Out from the centre square on its own side, as wide as the arm.
                    along = (changed[:, 1] - cx) * dx + (changed[:, 0] - cy) * dy
                    across = (changed[:, 1] - cx) * dy + (changed[:, 0] - cy) * dx
                    self.assertGreaterEqual(along.min(), 7)
                    self.assertLessEqual(abs(across).max(), 6)

    def test_a_stick_leans_its_cap_and_a_trigger_fills_as_pulled(self):
        page = self.page()
        rest = controls_art.pad_art('xbox').image
        cx, cy = controls_art.pad_art('xbox').points['leftstick']
        self.held(page, leftx=1.0)
        self.assertEqual(page.pad_view.sticks, ((4, 0), (0, 0)))
        leaned = controls_art.pad_live('xbox', page.pad_view)
        changed = self.changed(rest, leaned)
        self.assertTrue(((abs(changed[:, 1] - cx) <= controls_art.STICK_CAP + 4)
                         & (abs(changed[:, 0] - cy) <= controls_art.STICK_CAP + 4)).all())
        # The cap itself, four pixels over: its blue where the well showed at rest.
        sprite, (x, y) = controls_art.part_sprite('xbox', 'leftcap')
        cap = np.array(sprite)
        self.assertTrue((np.array(leaned)[y:y + sprite.height, x + 4:x + 4 + sprite.width][cap[:, :, 3] > 0]
                         == cap[cap[:, :, 3] > 0]).all())
        lit = []
        for value in (0.0, .25, .5, .75, 1.0):
            self.held(page, righttrigger=value)
            lit.append(len(self.changed(rest, controls_art.pad_live('xbox', page.pad_view))))
        self.assertEqual(lit[0], 0)
        self.assertEqual(lit, sorted(lit))
        self.assertEqual(len(set(lit)), len(lit))
        depth = controls_art.trigger_depth('xbox', 'righttrigger')
        self.assertEqual(page.pad_view.triggers[1][0], depth.max())

    def test_follower_keeps_a_still_stick_still(self):
        follower = controls_page.PadFollower()
        self.assertEqual(follower.lean(0, .1, -.05), (0, 0))   # the dead zone
        self.assertEqual(follower.lean(0, 1.0, 0.0), (4, 0))
        self.assertEqual(follower.lean(0, .71, .71), (3, 3))   # a full lean on the diagonal
        self.assertEqual(follower.lean(0, -1.0, -1.0), (-3, -3))
        follower = controls_page.PadFollower()
        # Wavering round the middle between two pixels draws one of them only.
        middle = .12 + .88 * 1.5 / 4
        seen = {follower.lean(1, middle + wobble, 0)[0] for wobble in (-.02, .02, -.03, .01, .03)}
        self.assertEqual(len(seen), 1)
        self.assertEqual(follower.lean(1, 1.0, 0), (4, 0))
        self.assertEqual(follower.lean(1, 0, 0), (0, 0))
        self.assertEqual(follower.fill(0, .02, 8), 0)
        self.assertEqual(follower.fill(0, 1.0, 8), 8)
        self.assertEqual(follower.fill(0, .5 + .02, 8), 4)
        self.assertEqual({follower.fill(0, value, 8) for value in (.43, .47, .5, .45)}, {4})

    def test_several_pads_draw_together(self):
        page = self.page()
        first = PadState(1, 'Pad', 'xbox', frozenset({'a'}), {'leftx': .2})
        second = PadState(2, 'Pad', 'xbox', frozenset({'b'}), {'leftx': -1.0})
        page.follow_pads((first, second), PadReader().inputs((first, second)))
        self.assertEqual({name for name, _color in page.pad_view.lit}, {'a', 'b'})
        self.assertEqual(page.pad_view.sticks[0], (-4, 0))

    def test_held_buttons_light_their_callouts(self):
        page = self.page()
        self.held(page, ('a',), leftx=1.0)
        self.assertTrue(page.active('a'))
        self.assertTrue(page.active('move'))
        self.assertFalse(page.active('dpad'))
        self.assertFalse(page.active('b'))
        image = page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())
        pixels = np.array(image)[:, :, :3]
        for action in ('up', 'left'):
            with self.subTest(action=action):
                self.assertTrue((pixels == controls_page.label_glow(ACTION_COLORS[action])).all(axis=2).any())
        self.assertFalse((pixels == controls_page.label_glow(ACTION_COLORS['down'])).all(axis=2).any())
        # The trigger lights its row only once it is pulled as far as the game takes it.
        self.held(page, righttrigger=.4)
        self.assertFalse(page.active('righttrigger'))
        self.held(page, righttrigger=.6)
        self.assertTrue(page.active('righttrigger'))

    def lit_path(self, page, color):
        """The callout pixels a held button lit in ``color``, over the panel or the shell."""
        image = page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())
        pixels = np.array(image)[:, :, :3]
        hit = np.zeros(pixels.shape[:2], bool)
        for shade in (controls_page.label_glow(color), controls_page.shell_glow(color)):
            hit |= (pixels == shade).all(axis=2)
        # Leave out the labels (drawn by FakeFont as solid boxes) and the pad itself.
        x0, _y0 = page.PAD_ORIGIN
        hit[:, x0 + BRACKET_X['right'] + 1:] = False
        hit[:, :x0 + BRACKET_X['left']] = False
        return {(int(x), int(y)) for y, x in np.argwhere(hit)}

    def test_a_face_button_lights_only_its_own_way_round_the_diamond(self):
        for style in self.PADS:
            with self.subTest(style=style):
                page = self.page(style)
                art = controls_art.pad_art(style)
                x0, y0 = page.PAD_ORIGIN
                cx, cy, reach = controls_art.FACE_FRAMES[style]
                cx, cy = cx + x0, cy + controls_art.ABOVE + y0
                rows = {row[0]: row for row in next(entry for entry in page.callouts() if entry[0] == 'face')[4]}
                for button, quarters in (('b', set()), ('a', {'lower right'}), ('y', {'upper right'}),
                                         ('x', {'upper right', 'upper left'})):
                    with self.subTest(button=button):
                        self.held(page, (button,))
                        lit = self.lit_path(page, page.control_color(button))
                        frame = {(x, y) for x, y in lit if abs(abs(x - cx) + abs(y - cy) - reach) <= 1 and x < cx + reach - 1}
                        seen = {('upper' if y < cy else 'lower') + (' left' if x < cx else ' right') for x, y in frame
                                if x != cx and y != cy}
                        self.assertEqual(seen, quarters)
                        # Then the line, and the bracket from it to the button's own row, with a tick
                        # round that row as long as a lone row's bracket, and no further.
                        bracket = x0 + BRACKET_X['right']
                        line_y = next(entry for entry in page.callouts() if entry[0] == 'face')[2]
                        on_bracket = {y for x, y in lit if x == bracket}
                        row_y = rows[button][3]
                        tick = controls_page.BRACKET_TICK
                        self.assertEqual(on_bracket, set(range(min(row_y, line_y), max(row_y, line_y) + 1))
                                         | set(range(row_y - tick, row_y + tick + 1)))
                del art

    def test_a_bumper_below_its_trigger_has_a_line_of_its_own(self):
        for style in self.PADS:
            with self.subTest(style=style):
                page = self.page(style)
                entry = next(entry for entry in page.callouts() if entry[0] == 'rightshoulders')
                rows = {row[0]: row for row in entry[4]}
                trigger, bumper = page.row_lead(entry, rows['righttrigger']), page.row_lead(entry, rows['rightshoulder'])
                self.assertEqual(tuple(trigger), tuple(entry[3]))
                (start, y), (end, end_y) = bumper
                self.assertEqual((y, end_y), (rows['rightshoulder'][3],) * 2)   # level, at its own row
                x0, y0 = page.PAD_ORIGIN
                bumpers = controls_art.pad_shell(style).bumpers
                controls = controls_art.pad_art(style).controls
                # It stops two clear pixels short of the bumper, the first control it meets.
                self.assertFalse(controls[y - y0, end - x0 - controls_art.LINE_GAP:end - x0 + 1].any())
                self.assertTrue(bumpers[y - y0, end - x0 - controls_art.LINE_GAP - 1])
                # Pressed, the bumper lights its own line and its own tick of the bracket, not its
                # trigger's line.
                self.held(page, ('rightshoulder',))
                lit = self.lit_path(page, page.control_color('rightshoulder'))
                tick = controls_page.BRACKET_TICK
                self.assertEqual({px for px, py in lit if py != y}, {start})
                self.assertEqual({py for px, py in lit if px == start}, set(range(y - tick, y + tick + 1)))
                self.assertEqual(len(lit), start - end + 1 + 2 * tick)

    def test_a_lone_row_lights_its_whole_bracket(self):
        for style in self.PADS:
            with self.subTest(style=style):
                page = self.page(style)
                tick = controls_page.BRACKET_TICK
                for button in ('back', 'start', 'dpup'):
                    with self.subTest(button=button):
                        entry = next(entry for entry in page.callouts()
                                     if [row[0] for row in entry[4]] == [{'dpup': 'dpad'}.get(button, button)])
                        _name, side, line_y, points, rows = entry
                        self.held(page, (button,))
                        lit = self.lit_path(page, page.control_color(button))
                        x0, _y0 = page.PAD_ORIGIN
                        bracket = x0 + BRACKET_X[side]
                        self.assertEqual({y for x, y in lit if x == bracket}, set(range(line_y - tick, line_y + tick + 1)))
                        # Its line is lit all the way: pale over the panel, deep over the shell.
                        art = controls_art.pad_art(style)
                        line = controls_page.callout_pixels(tuple(points), art, page.PAD_ORIGIN)
                        self.assertIn((*controls_art.INK, 255), {colour for _x, _y, colour in line})
                        self.assertEqual({(x, y) for x, y, _colour in line} - lit, set())
                        image = np.array(page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont()))[:, :, :3]
                        color = page.control_color(button)
                        for x, y, colour in line:
                            over_panel = colour == (*controls_page.LINE, 255)
                            shade = (controls_page.label_glow if over_panel else controls_page.shell_glow)(color)
                            self.assertEqual(tuple(int(v) for v in image[y, x]), shade)

    def test_a_lit_way_over_the_shell_stands_out_from_the_dark_line_and_the_shell(self):
        def luminance(color):
            linear = [(v / 255) / 12.92 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4 for v in color]
            return .2126 * linear[0] + .7152 * linear[1] + .0722 * linear[2]

        def contrast(a, b):
            high, low = sorted((luminance(a), luminance(b)), reverse=True)
            return (high + .05) / (low + .05)

        page = self.page()
        colors = {page.control_color(button) for entry in page.callouts() for button, *_row in entry[4]}
        colors |= {controls_page.NEUTRAL_GLOW, *ACTION_COLORS.values(), *controls_art.PS_COLORS.values()}
        for color in sorted(colors):
            with self.subTest(color=color):
                shade = controls_page.shell_glow(color)
                # Plainly a colour (the muddy 0.55 shades were 71-99 apart), not the dark brown
                # line it replaces, and darker than the ivory it crosses.
                self.assertGreater(max(shade) - min(shade), 120)
                self.assertGreater(math.dist(shade, controls_art.INK), 80)
                self.assertGreater(contrast(shade, controls_art.SHELL[4]), 2.0)

    def test_a_trigger_and_the_stick_light_their_line_as_far_as_they_are_pulled_or_pushed(self):
        for style in self.PADS:
            with self.subTest(style=style):
                page = self.page(style)
                for button, axis in (('righttrigger', 'righttrigger'), ('move', 'leftx')):
                    entry = next(entry for entry in page.callouts() if any(row[0] == button for row in entry[4]))
                    row = next(row for row in entry[4] if row[0] == button)
                    path = page.row_path(entry, row)
                    color = page.control_color(button)
                    lengths = []
                    for value in (0.0, .3, .45, .7, 1.0):
                        with self.subTest(button=button, value=value):
                            self.held(page, **{axis: value})
                            lit = self.lit_path(page, color)
                            on_path = [(x, y) for x, y, _colour in path]
                            # Lit from the control's end of the path, in order, and nothing else.
                            self.assertEqual(lit, set(on_path[:len(lit)]))
                            lengths.append(len(lit))
                            # The game takes the pull or push from half way.
                            self.assertEqual(page.active(button), value >= .5)
                    self.assertEqual(lengths[0], 0)
                    self.assertEqual(lengths, sorted(lengths))
                    self.assertEqual(lengths[-1], len(set((x, y) for x, y, _colour in path)))

    def test_a_trigger_and_the_stick_light_their_row_as_strongly_as_they_are_pulled_or_pushed(self):
        for style in self.PADS:
            with self.subTest(style=style):
                page = self.page(style)
                white = ImageColor.getrgb(controls_page.WHITE)
                for button, axis in (('righttrigger', 'righttrigger'), ('move', 'leftx')):
                    row = next(row for entry in page.callouts() for row in entry[4] if row[0] == button)
                    color = page.control_color(button)
                    glow = controls_page.label_glow(color)
                    rest_icon = np.array(controls_art.button_icon(button, style))
                    lit_icon = np.array(controls_art.button_icon(button, style, color))
                    for value, share in ((0.0, 0), (.5, None), (1.0, controls_page.SHARES)):
                        with self.subTest(button=button, value=value):
                            self.held(page, **{axis: value})
                            if share is None:
                                share = round(page.reached(button) * controls_page.SHARES)
                                self.assertTrue(0 < share < controls_page.SHARES)
                            image = page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())
                            pixels = np.array(image)[:, :, :3]
                            ink = controls_page.mixed(white, glow, share)
                            # FakeFont draws the label as a box in its ink, beside the icon.
                            self.assertTrue((pixels[row[3] - 8:row[3] + 12] == ink).all(axis=2).any())
                            icon = np.array(controls_page.faded_icon(button, style, color, share))
                            expected = rest_icon if share == 0 else lit_icon if share == controls_page.SHARES else None
                            if expected is not None:
                                self.assertTrue((icon == expected).all())
                            else:
                                self.assertFalse((icon == rest_icon).all())
                                self.assertFalse((icon == lit_icon).all())

    def test_only_the_controller_overview_follows_the_pad(self):
        page = self.page()
        page.switch_device('keyboard')
        self.assertFalse(self.held(page, ('a',)))   # kept, but nothing to draw again
        page.switch_device('controller')
        self.assertTrue(page.pad_shown)
        self.assertFalse(self.held(page, ('a',)))
        self.assertTrue(self.held(page, ('a', 'b')))
        page.view = 'remap'
        self.assertFalse(page.pad_shown)
        self.assertFalse(self.held(page))

    def test_warmup_leaves_nothing_to_draw_at_a_press(self):
        for style in self.STYLES:
            with self.subTest(style=style):
                page = self.page(style)
                # Nothing kept from other tests: only the warm-up may have made the pictures.
                for cached in (controls_art._part_sprite, controls_art.button_icon, controls_page.faded_icon):
                    cached.cache_clear()
                for _step in page.pad_warmup(FakeFont()):
                    pass
                drawn = AssertionError('drawn at the press')
                with patch('pop2.controls_art.draw_part', side_effect=drawn), \
                        patch('pop2.controls_art.lit_levels', side_effect=drawn):
                    for control in sorted(controls_page.LIT_CONTROLS) + ['lefttrigger', 'righttrigger']:
                        for leftx in (.6, -.6):
                            self.held(page, (control,), leftx=leftx, righty=-1.0, lefttrigger=.3, righttrigger=1.0)
                            controls_art.pad_live(style, page.pad_view)
                            page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())
                    for arms in controls_page.DPAD_HOLDS:
                        self.held(page, arms)
                        page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont())

    def test_on_the_controller_overview_the_pad_only_moves_about_the_page(self):
        host = RoutedHost()
        page = self.page()
        host.game_menu = SimpleNamespace(page='controls', controls_page=page)
        for name in ('stickleft', 'stickright', 'stickup', 'leftshoulder', 'rightshoulder', 'back', 'start',
                     'x', 'y', 'lefttrigger', 'guide'):
            with self.subTest(name=name):
                self.assertIsNone(host.pad_key(name, 'menu'))
        self.assertEqual(page.focused, 'tab_controller')
        # Left and right would leave the tab the pad is tried on.
        self.assertIsNone(host.pad_key('dpleft', 'menu'))
        self.assertEqual(host.pad_key('dpdown', 'menu'), 'Down')
        self.assertEqual(host.pad_key('a', 'menu'), 'Return')
        self.assertEqual(host.pad_key('b', 'menu'), 'Escape')
        page.focus = page.controls().index('change')
        self.assertEqual(host.pad_key('dpright', 'menu'), 'Right')
        # Elsewhere the pad keeps every meaning it has in the menus.
        page.switch_device('keyboard')
        self.assertEqual(host.pad_key('rightshoulder', 'menu'), 'Next')
        self.assertEqual(host.pad_key('stickleft', 'menu'), 'Left')
        page.switch_device('controller')
        page.view = 'remap'
        self.assertEqual(host.pad_key('stickdown', 'menu'), 'Down')

    def test_the_window_redraws_the_pad_as_it_moves_and_reads_it_more_often(self):
        host = RoutedHost()
        host.window_has_focus = Mock(return_value=True)
        host.redraw_menu = Mock()
        host.render = Mock()
        host.show_hud_notice = Mock()
        page = self.page()
        host.game_menu = SimpleNamespace(page='controls', controls_page=page)
        pad = PadState(1, 'Pad', 'xbox')
        host.pad_known = {1: pad}
        host.update_gamepads([pad], now=0)
        host.redraw_menu.assert_not_called()
        host.update_gamepads([PadState(1, 'Pad', 'xbox', axes={'rightx': 1.0})], now=.01)
        host.redraw_menu.assert_called_once()
        host.update_gamepads([PadState(1, 'Pad', 'xbox', axes={'rightx': .995})], now=.02)
        host.redraw_menu.assert_called_once()   # the same pixel: nothing drawn again
        self.assertEqual(page.pad_view.sticks[1], (4, 0))
        # Not in front: the pad is drawn at rest.
        host.window_has_focus.return_value = False
        host.update_gamepads([PadState(1, 'Pad', 'xbox', axes={'rightx': 1.0})], now=.03)
        self.assertEqual(page.pad_view, controls_art.REST)
        host.gamepads = SimpleNamespace(snapshot=(pad,), INTERVAL=.008, interval=.008)
        host.poll_gamepads()
        host.root.after.assert_called_with(host.PAD_LIVE_POLL_MS, host.poll_gamepads)
        self.assertEqual(host.gamepads.interval, host.PAD_LIVE_INTERVAL)
        page.switch_device('keyboard')
        host.poll_gamepads()
        host.root.after.assert_called_with(host.PAD_POLL_MS, host.poll_gamepads)
        self.assertEqual(host.gamepads.interval, .008)


class HeldKeysTests(unittest.TestCase):
    """The keyboard overview lights the keys held on the real keyboard."""

    def page(self):
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        self.assertTrue(page.keys_shown)
        return page

    def draw(self, page):
        return np.array(page.draw(Image.new('RGBA', (512, 384), 'black'), FakeFont()))[:, :, :3]

    def test_a_real_key_is_found_on_the_drawing(self):
        held_key = controls_page.held_key
        self.assertEqual(held_key('a', 65), 'a')
        self.assertEqual(held_key('A', 65), 'a')                 # with Shift held
        self.assertEqual(held_key('exclam', 49), '1')            # Shift+1
        self.assertEqual(held_key('Shift_L', 16), 'Shift_L')     # the two Shifts apart
        self.assertEqual(held_key('Shift_R', 16), 'Shift_R')
        self.assertEqual(held_key('Control_R', 17), 'Control_R')
        self.assertEqual(held_key('KP_Home', 103), 'KP_7')       # Num Lock off
        self.assertEqual(held_key('ccedilla', 186), 'semicolon')  # a layout's own key
        self.assertEqual(held_key('Alt_R'), 'Alt_R')
        self.assertIsNone(held_key('guillemotleft', 221))        # nowhere on the drawing
        ids = controls_page.keyboard_ids(ControlsPage.KEYBOARD_ORIGIN, ControlsPage.KEYBOARD_UNIT)
        self.assertEqual(len(ids), len(controls_page.keyboard_keys(ControlsPage.KEYBOARD_ORIGIN,
                                                                    ControlsPage.KEYBOARD_UNIT)))
        self.assertLess(ids['Shift_L'][2][0], ids['Shift_R'][2][0])
        with patch('pop2.controls_page.sys.platform', 'win32'):
            self.assertEqual(held_key('eacute', 0x32), '2')      # by its key code on Windows

    def test_a_held_key_goes_down_as_a_mechanical_one(self):
        travel = controls_art.KEY_TRAVEL
        color = ACTION_COLORS['grab']
        rest = np.array(controls_art.keycap(40, 17, color))
        held = np.array(controls_art.keycap(40, 17, color, False, travel))
        well = (*controls_art.KEY_WELL, 255)
        self.assertTrue((held[:travel, 1:-1] == well).all())          # the well shows above it
        self.assertTrue((held[travel:, 1:-1] == rest[:-travel, 1:-1])[:-4].all())   # its top, lower
        front = tuple(rest[-2, 5])
        self.assertEqual(sum(tuple(row[5]) == front for row in rest), 3)
        self.assertEqual(sum(tuple(row[5]) == front for row in held), 3 - travel)  # its front shorter
        self.assertTrue((held[-1] == rest[-1]).all())                  # on the same shadow
        # Its legend goes down with it.
        page = self.page()
        ids = controls_page.keyboard_ids(page.KEYBOARD_ORIGIN, page.KEYBOARD_UNIT)
        token, label, rect = ids['Shift_L']
        ink = controls_art.legend_ink(controls_page.held_color(color))

        def ink_rows(sunk):
            image = Image.new('RGBA', (512, 384))
            controls_page.draw_keycap(image, rect, token, label, controls_page.held_color(color), sunk)
            pixels = np.array(image)[:, :, :3]
            return np.nonzero((pixels == ink).all(axis=2).any(axis=1))[0]

        self.assertEqual(list(ink_rows(travel)), [row + travel for row in ink_rows(0)])

    def test_down_diagonals_have_separate_labels_and_light_independently(self):
        page = self.page()
        for extra in (False, True):
            if extra:
                page.keyboard.assign('jump_forward', 0, 'j')
            for token, action, other in (('KP_1', 'Down Left', 'Down Right'), ('KP_3', 'Down Right', 'Down Left')):
                with self.subTest(extra=extra, key=token):
                    page.follow_keys((token,))
                    labels = {}
                    page.draw_keyboard_overview(Image.new('RGBA', (512, 384)), None,
                                                lambda name, x, y, ink, **kw: labels.update({name: (x, y, ink)}))
                    self.assertEqual('Jump Forward' in labels, extra)
                    self.assertEqual(labels[action][1], labels[other][1])
                    self.assertNotEqual(labels[action][0], labels[other][0])
                    self.assertNotEqual(page.keyboard_colors()['KP_1'], page.keyboard_colors()['KP_3'])
                    self.assertEqual(labels[action][2], controls_page.label_glow(page.keyboard_colors()[token]))
                    self.assertEqual(labels[other][2], controls_page.c(controls_page.WHITE))
                    rows = sorted({y for x, y, ink in labels.values()})
                    self.assertGreaterEqual(rows[0] - 2, page.LEGEND_TOP)
                    self.assertLessEqual(rows[-1] + 10, page.BUTTONS[0][1] - 10)
                    self.assertTrue(all(b - a >= 14 for a, b in zip(rows, rows[1:])))

    def test_held_keys_light_alone_and_light_their_actions_row(self):
        page = self.page()
        rest = self.draw(page)
        self.assertFalse(page.follow_keys(()))
        self.assertTrue(page.follow_keys(('Shift_L', 'a')))
        self.assertFalse(page.follow_keys(('a', 'Shift_L')))   # the same keys: nothing to draw again
        held = self.draw(page)
        self.assertEqual(page.keys_drawn, page.keys_held)
        ids = controls_page.keyboard_ids(page.KEYBOARD_ORIGIN, page.KEYBOARD_UNIT)
        changed = (rest != held).any(axis=2)
        inside = np.zeros_like(changed)
        for key in ('Shift_L', 'a'):
            left, top, right, bottom = ids[key][2]
            inside[top:bottom + 1, left:right + 1] = True
        keyboard_bottom = controls_page.keyboard_bounds(page.KEYBOARD_ORIGIN, page.KEYBOARD_UNIT)[3]
        self.assertTrue(changed[:keyboard_bottom][inside[:keyboard_bottom]].any())
        self.assertFalse(changed[:keyboard_bottom][~inside[:keyboard_bottom]].any())   # the right Shift too
        # Shift (Grab) brighter in its colour; A, which does nothing, in the menus' gold.
        grab = ACTION_COLORS['grab']
        left, top, right, bottom = ids['Shift_L'][2]
        self.assertIn(controls_page.held_color(grab), {tuple(int(v) for v in pixel) for pixel in
                                                        held[top:bottom + 1, left:right + 1].reshape(-1, 3)})
        left, top, right, bottom = ids['a'][2]
        self.assertIn(controls_page.NEUTRAL_GLOW, {tuple(int(v) for v in pixel) for pixel in
                                                   held[top:bottom + 1, left:right + 1].reshape(-1, 3)})
        # Below, the Grab row lights in its label colour; the others stay as they were.
        legend = held[keyboard_bottom:]
        self.assertTrue((legend == controls_page.label_glow(grab)).all(axis=2).any())
        for action in ('up', 'sword', 'time'):
            self.assertFalse((legend == controls_page.label_glow(ACTION_COLORS[action])).all(axis=2).any())
        # Released, the keyboard is the one at rest again.
        page.follow_keys(())
        self.assertTrue((self.draw(page) == rest).all())
        # Only the keyboard tab follows them (kept for when it is shown again).
        page.switch_device('controller')
        self.assertFalse(page.follow_keys(('a',)))
        self.assertEqual(page.keys_held, {'a'})

    def window(self):
        host = RoutedHost(Bindings('keyboard'))
        host.redraw_menu = Mock()
        page = self.page()
        host.game_menu = SimpleNamespace(page='controls', controls_page=page)

        def key(keysym, code, pressed=True, time=None):
            event = SimpleNamespace(keysym=keysym, keycode=code, state=0, char='', time=time)
            host.follow_held_key(event, pressed)

        return host, page, key

    @patch('pop2.window_controls.shifts_down', return_value=None)   # each Shift reported as itself
    def test_the_window_follows_the_keys_held_down_while_it_has_the_focus(self, _shifts):
        host, page, key = self.window()
        key('Shift_R', 16)
        key('a', 65)
        self.assertEqual(page.keys_held, {'Shift_R', 'a'})
        host.root.after_idle.assert_called_once_with(host.redraw_held_keys)
        host.redraw_held_keys()
        host.redraw_menu.assert_called_once()
        page.keys_drawn = page.keys_held   # as the page drawn again would have it
        key('a', 65)                       # the key repeating: nothing to draw
        host.redraw_held_keys()
        host.redraw_menu.assert_called_once()
        key('A', 65, False)                # released as Shift changed its case
        key('Shift_L', 16)
        key('Shift_R', 16, False)          # one Shift let go, the other held
        self.assertEqual(page.keys_held, {'Shift_L'})
        # Losing the focus lets go of them all: their releases go to another window.
        host.forget_held_keys()
        self.assertEqual(page.keys_held, frozenset())
        # Each is kept by its physical key, for the page opened while it is held.
        key('F5', 116)
        self.assertEqual(host.held_keys(), {('code', 116, ''): 'F5'})

    def test_the_right_shift_goes_out_when_let_go_although_windows_tk_names_it_shift_l(self):
        # Tk on Windows names a Shift by asking whether the right one is down: true as the
        # right one is pressed, false as it is let go. The right Shift stayed lit.
        host, page, key = self.window()
        down = set()

        def shift(side, pressed):
            (down.add if pressed else down.discard)(side)
            named = 'Shift_R' if 'Shift_R' in down else 'Shift_L'   # as Tk names it
            with patch('pop2.window_controls.shifts_down', return_value=frozenset(down)):
                key(named, 16, pressed)

        shift('Shift_R', True)
        self.assertEqual(page.keys_held, {'Shift_R'})
        shift('Shift_R', False)                  # named Shift_L
        self.assertEqual(page.keys_held, frozenset())
        shift('Shift_R', True)
        shift('Shift_L', True)                   # named Shift_R: the right one is down
        self.assertEqual(page.keys_held, {'Shift_L', 'Shift_R'})
        shift('Shift_L', False)                  # named Shift_R
        self.assertEqual(page.keys_held, {'Shift_R'})
        shift('Shift_R', True)                   # repeating
        shift('Shift_R', False)
        self.assertEqual(page.keys_held, frozenset())
        self.assertEqual(host.held_keys(), {})
        with patch('pop2.window_controls.sys.platform', 'linux'):
            self.assertIsNone(window_controls.shifts_down())
        if sys.platform == 'win32':   # read from the real keyboard
            self.assertIsInstance(window_controls.shifts_down(), frozenset)

    def test_the_first_shift_let_go_of_two_goes_out_although_windows_sends_no_release(self):
        # Left Shift, then the right, then the right let go: Windows sends nothing until both
        # are, so the right one stayed lit until the left was let go too.
        host, page, key = self.window()
        with patch('pop2.window_controls.shifts_down', return_value=frozenset({'Shift_L'})):
            key('Shift_L', 16)
        host.root.after.assert_not_called()               # one Shift: its release will come
        with patch('pop2.window_controls.shifts_down', return_value=frozenset({'Shift_L', 'Shift_R'})):
            key('Shift_R', 16)
            self.assertEqual(page.keys_held, {'Shift_L', 'Shift_R'})
            host.root.after.assert_called_once_with(host.SHIFT_WATCH_MS, host.check_shifts)
            host.check_shifts()                           # both still down: watched on
            self.assertEqual(host.root.after.call_count, 2)
        with patch('pop2.window_controls.shifts_down', return_value=frozenset({'Shift_L'})) as read:
            host.check_shifts()                           # the right one let go, no event
            read.assert_called_once_with(now=True)
        self.assertEqual(page.keys_held, {'Shift_L'})
        self.assertEqual(host.root.after.call_count, 2)   # one Shift left: no more watching
        with patch('pop2.window_controls.shifts_down', return_value=frozenset()):
            key('Shift_L', 16, False)                     # the one release, for both
        self.assertEqual(page.keys_held, frozenset())
        host.check_shifts()                               # a watch already due finds nothing

    @patch('pop2.window_controls.shifts_down', return_value=None)
    def test_altgr_lights_the_right_alt_alone(self, _shifts):
        # Windows sends AltGr as a left Ctrl, then the right Alt, both at the very same time.
        host, page, key = self.window()
        key('Control_L', 17, time=1000)
        key('Alt_R', 18, time=1000)
        self.assertEqual(page.keys_held, {'Alt_R'})
        key('Control_L', 17, time=1500)          # held, it repeats as both
        key('Alt_R', 18, time=1500)
        self.assertEqual(page.keys_held, {'Alt_R'})
        key('Control_L', 17, False, time=1700)
        key('Alt_R', 18, False, time=1700)
        self.assertEqual(page.keys_held, frozenset())
        # A left Ctrl really pressed before the right Alt stays lit; so does one already held.
        key('Control_L', 17, time=2000)
        key('Alt_R', 18, time=2120)
        self.assertEqual(page.keys_held, {'Control_L', 'Alt_R'})
        key('Alt_R', 18, False, time=2300)
        key('Control_L', 17, time=2500)          # repeating
        key('Alt_R', 18, time=2500)
        self.assertEqual(page.keys_held, {'Control_L', 'Alt_R'})
        # Without times (another system's events), nothing is taken for AltGr.
        host.forget_held_keys()
        key('Control_L', 17)
        key('Alt_R', 18)
        self.assertEqual(page.keys_held, {'Control_L', 'Alt_R'})


class FakeFont:
    height = 16
    glyphs = {code: None for code in range(32, 127)}

    def text(self, value, color=(255, 255, 255, 255)):
        return Image.new('RGBA', (max(1, 7 * len(value)), 16), color)


class GameMenuRowTests(unittest.TestCase):
    def test_controls_row_follows_options_and_fits(self):
        menu = GameMenu()
        actions = [item.action for item in menu.items]
        self.assertEqual(actions.index('controls'), actions.index('options') + 1)
        self.assertEqual(actions.index('cutscenes'), actions.index('controls') + 1)
        self.assertLessEqual(menu.row_rect(menu.visible_indices()[-1])[3], menu.PANEL[3])
        menu.key('Up')  # Wrap to Quit, which is already in view.
        self.assertEqual(menu.focus, len(menu.items) - 1)
        self.assertEqual(menu.visible_indices()[-1], menu.focus)
        self.assertLessEqual(menu.row_rect(menu.focus)[3], menu.PANEL[3])
        self.assertGreaterEqual(menu.PANEL[1], 0)

    def test_menu_delegates_to_the_controls_page(self):
        menu = GameMenu()
        menu.show_page('controls')
        menu.controls_page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        self.assertEqual(menu.key('Right'), 'changed')
        self.assertEqual(menu.controls_page.device, 'controller')
        self.assertEqual(menu.key('Escape'), 'controls_back')


class CopyProtectionKeyTests(unittest.TestCase):
    def test_arrows_and_enter_pick_a_symbol(self):
        host = RoutedHost()
        host.copy_challenge = SimpleNamespace(focus=None, input_ready=True, choose=Mock())
        host.render = Mock()
        host.resolve_copy_challenge = Mock()
        for key in ('Right', 'Right', 'Down', 'Left'):
            send(host, key, True)
            send(host, key, False)
        self.assertEqual(host.copy_challenge.focus, 5)
        send(host, 'Return', True)
        host.copy_challenge.choose.assert_called_once_with(5)
        host.resolve_copy_challenge.assert_called_once_with()
        host.process_pad_input({'dpup'}, now=0)
        self.assertEqual(host.copy_challenge.focus, 0)


class ControlsPageFontTests(unittest.TestCase):
    """Labels in the game's own font, at its own width."""

    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)

    def test_key_names_fit_even_split_alternatives_at_native_size(self):
        from pop2.bitmap_labels import label_text
        from pop2.input_bindings import KEY_NAMES

        page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'down', 2))
        left, top, right, bottom = page.control_rect(page.focused)
        white = controls_page.c(controls_page.WHITE)
        font = self.scene.ui_font
        for token, name in KEY_NAMES.items():
            label = controls_page.SLOT_KEY_NAMES.get(token, name)
            glyphs = label_text(font, label, white)
            self.assertLessEqual(glyphs.width, right - left - 4, token)
            self.assertIsNotNone(glyphs.getbbox(), token)
            # Compare the ink inside the outline against the original bitmap.
            # Accents have different margins from native font characters.
            page.keyboard.slots['down'][2] = token
            image = page.draw(self.scene.native_viewport, font)
            inside = image.crop((left + 1, top + 1, right, bottom)).convert('RGB')
            background = inside.getpixel((0, 0))
            expected = Image.new('RGB', glyphs.size, background)
            expected.paste(glyphs, (0, 0), glyphs)
            bounds = ImageChops.difference(inside, Image.new('RGB', inside.size, background)).getbbox()
            self.assertEqual(inside.crop(bounds), expected.crop(glyphs.getbbox()), token)

    def test_scrolling_moves_only_the_clipped_list_and_reuses_the_row_bitmap(self):
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'jump_left', 0))
        page.wheel(4)
        viewport, font = self.scene.native_viewport, self.scene.ui_font
        start = page.draw(viewport, font)
        page.advance_scroll(.025)
        dy = round(page.scroll_position)
        self.assertTrue(0 < dy < page.row_height)
        with patch.object(page, 'draw_binding_rows', wraps=page.draw_binding_rows) as rows:
            frame = page.draw(viewport, font)
            rows.assert_not_called()
            page.activate()
            page.draw(viewport, font)
            rows.assert_called_once()
        left, top, _, bottom = page.KEY_LIST
        right = page.KEY_SLOTS[-1][1] + 1
        self.assertEqual(frame.crop((left, top, right, bottom - dy)),
                         start.crop((left, top + dy, right, bottom)))
        for box in ((0, 0, start.width, top), (0, bottom, start.width, start.height)):
            self.assertEqual(frame.crop(box), start.crop(box))

    def test_bouncing_rows_and_their_hit_boxes_stop_at_the_same_pixels(self):
        page = ControlsPage(Bindings('keyboard'), Bindings('controller'))
        page.view = 'remap'
        for direction, action in ((-1, 'left'), (1, 'menu')):
            page.focus = page.controls().index(('slot', action, 0))
            page.advance_scroll(2)
            viewport, font = self.scene.native_viewport, self.scene.ui_font
            still = page.draw(viewport, font)
            page.wheel(direction)
            page.advance_scroll(.1)
            frame = page.draw(viewport, font)
            delta = round(page.scroll_position) - page.scroll * page.row_height
            self.assertGreater(direction * delta, 0)
            left, top, _, bottom = page.KEY_LIST
            gap = top + 2 if direction < 0 else bottom - 2
            self.assertIsNone(page.hit(246, gap))
            self.assertEqual(page.hit(246, gap - delta), page.focus)
            y0, y1 = max(top, top - delta), min(bottom, bottom - delta)
            self.assertEqual(frame.crop((left, y0, 459, y1)), still.crop((left, y0 + delta, 459, y1 + delta)))
            for box in ((0, 0, still.width, top), (0, bottom, still.width, still.height)):
                self.assertEqual(frame.crop(box), still.crop(box))

    def test_fixed_key_footer_replaces_even_playstation_icons_at_native_width(self):
        from pop2.bitmap_labels import label_text

        page = ControlsPage(Bindings('keyboard'), Bindings('controller'),
                            pads=(PadState(1, 'Pad', 'playstation'),))
        page.view = 'remap'
        page.key('Delete')
        font = self.scene.ui_font
        for source in ('keyboard', 'pad'):
            page.input_device = source
            page.focus = page.controls().index(('slot', 'pause', 0))
            page.advance_scroll(1)
            label = 'Fixed key. Use Other keys' + ('    Ctrl-Z: undo' if source == 'keyboard' else '')
            color = controls_page.c(controls_page.MUTED)
            glyphs = label_text(font, label, color)
            self.assertLessEqual(glyphs.width, 434)
            image = page.draw(self.scene.native_viewport, font)
            footer = np.asarray(image.crop((32, 289, 480, page.BUTTONS[0][1])))
            ink = Image.fromarray((footer[:, :, :3] == ImageColor.getrgb(color)).all(axis=2))
            expected = glyphs.getchannel('A').crop(glyphs.getbbox())
            np.testing.assert_array_equal(np.asarray(ink.crop(ink.getbbox())), np.asarray(expected) > 0)

    def test_no_label_is_squeezed_to_fit(self):
        # A label squeezed with NEAREST loses a column in every few: in "Change
        # buttons..." two of the three dots lost one and the first kept its own.
        resize = Image.Image.resize
        squeezed = []

        def watch(image, size, *args, **kwargs):
            if size[1] == image.height and size[0] < image.width:
                squeezed.append((image.width, size[0]))
            return resize(image, size, *args, **kwargs)

        font, viewport = self.scene.ui_font, self.scene.native_viewport
        for style in ('xbox', 'playstation', 'nintendo'):
            page = ControlsPage(Bindings('keyboard'), Bindings('controller'),
                                pads=(PadState(1, 'Pad', style),))
            for device in ('keyboard', 'controller'):
                page.device = device
                for view in ('overview', 'remap'):
                    page.view = view
                    for source, listening in (('keyboard', None), ('pad', None),
                                              ('keyboard', (page.bindings.actions[0], 0)),
                                              ('pad', ('jump_left', 1))):
                        page.input_device, page.listening = source, listening
                        squeezed.clear()
                        with self.subTest(style=style, device=device, view=view, source=source, listening=listening):
                            with patch.object(Image.Image, 'resize', watch):
                                page.draw(viewport, font)
                            self.assertEqual(squeezed, [])


class SceneTests(unittest.TestCase):
    """The real game: chosen keys and a controller act exactly like the keyboard."""

    SCRIPT = (('Left', True, 6), ('Up', True, 1), ('Up', False, 10), ('Left', False, 8),
              ('Right', True, 3), ('Right', False, 6), ('Shift_L', True, 0), ('Left', True, 1),
              ('Left', False, 6), ('Shift_L', False, 2), ('Down', True, 6), ('Down', False, 6),
              ('Escape', True, 0), ('Escape', False, 0), ('Right', True, 0), ('Escape', True, 0),
              ('Escape', False, 4), ('Right', False, 6), ('space', True, 1), ('space', False, 2))
    LETTERS = {'Left': 'a', 'Right': 'd', 'Up': 'k', 'Down': 's', 'Shift_L': 'j',
               'space': 'o', 'Escape': 'i'}

    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        self.fixture = RooftopSceneTests
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        patcher = patch('pop2.preferences.PREFERENCES_PATH', Path(directory.name) / 'preferences.json')
        patcher.start()
        self.addCleanup(patcher.stop)

    def new_scene(self):
        import tkinter

        # A second hidden root in one test must own its own images.
        tkinter._default_root = None
        self.fixture.setUp(self)
        self.tick(19)
        return self.scene

    def tick(self, count=1):
        self.fixture.tick(self, count)

    def state(self):
        scene = self.scene
        return (scene.player_x, scene.action, scene.room_id, scene.sequence_state.sequence_id,
                scene.sequence_state.facing, scene.paused, getattr(scene, 'time_message', None))

    def run_script(self, translate):
        trace = []
        for key, pressed, ticks in self.SCRIPT:
            send(self.scene, translate(key), pressed)
            trace.append(self.state())
            for _ in range(ticks):
                self.tick()
                trace.append(self.state())
        return trace

    def test_keypad_movement_crouch_step_and_sword_match_the_original_keys(self):
        scene = self.new_scene()
        scene.peaceful = True

        def trace(keys, facing):
            scene.jump_to_room(1, row=1, x=250, facing=facing)
            for key in keys:
                send(scene, key, True)
            states = [self.state()]
            for tick in range(12):
                if tick == 6:
                    for key in reversed(keys):
                        send(scene, key, False)
                self.tick()
                states.append(self.state())
            self.assertFalse(scene.window_keys_down)
            self.assertFalse(scene.key_router.sources)
            return states

        for keypad, original in ((('KP_1',), ('Down', 'Left')), (('KP_3',), ('Down', 'Right')),
                                 (('KP_2',), ('Down',)), (('KP_5',), ('Down',)),
                                 (('KP_4',), ('Left',)), (('KP_6',), ('Right',)),
                                 (('KP_Decimal', 'KP_6'), ('Shift_L', 'Right')), (('KP_0',), ('Control_L',))):
            for facing in (0, 1):
                with self.subTest(keypad=keypad, facing=facing):
                    self.assertEqual(trace(keypad, facing), trace(original, facing))

    def test_one_button_forward_and_up_are_distinct_from_rest(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.keyboard_bindings.assign('jump_forward', 0, 'w')
        for facing, direction in ((0, -1), (1, 1)):
            for key in ('a', 'w', 'dpup', 'stickup', 'KP_8'):
                with self.subTest(facing=facing, key=key):
                    scene.jump_to_room(1, row=1, x=250, facing=facing)
                    if key in ('w', 'KP_8'):
                        send(scene, key, True)
                        send(scene, key, False)
                    else:
                        scene.process_pad_input({key})
                        scene.process_pad_input(set())
                    if key in ('a', 'w'):
                        self.assertEqual((scene.sequence_state.sequence_id, scene.action), (3, 16))
                        self.assertEqual(scene.player_x, 250 + direction * 4)
                    else:
                        self.assertEqual((scene.sequence_state.sequence_id, scene.action), (28, 67))
                    self.assertFalse(scene.window_keys_down)
                    self.assertFalse(scene.up_held or scene.held_directions)

    def test_tapping_a_diagonal_once_keeps_its_direction_through_a_standing_turn(self):
        scene = self.new_scene()
        scene.peaceful = True
        for side, trigger in (('left', 'lefttrigger'), ('right', 'righttrigger')):
            scene.controller_bindings.assign('jump_' + side, 0, trigger)
        for facing in (0, 1):
            for target, key, trigger in ((0, 'KP_7', 'lefttrigger'), (1, 'KP_9', 'righttrigger')):
                for pad in (False, True):
                    with self.subTest(facing=facing, target=target, pad=pad):
                        scene.jump_to_room(1, row=1, x=250, facing=facing)
                        if pad:
                            scene.process_pad_input({trigger})
                            scene.process_pad_input(set())
                        else:
                            send(scene, key, True)
                            send(scene, key, False)
                        if target != facing:
                            for pose in range(45, 51):
                                self.assertEqual(scene.action, pose)
                                self.tick()
                        self.assertEqual((scene.sequence_state.facing, scene.action), (target, 16))
                        self.assertEqual(scene.sequence_state.sequence_id, 3)
                        self.assertFalse(scene.held_directions or scene.up_held)
                        self.assertFalse(scene.key_router.sources)

    def start_brake(self, facing, delay):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=250, facing=facing)
        key = 'Right' if facing else 'Left'
        send(scene, key, True)
        self.tick(7)
        send(scene, key, False)
        for _ in range(10):
            if scene.sequence_state.sequence_id == 13:
                break
            self.tick()
        self.tick(delay)
        self.assertEqual((scene.sequence_state.sequence_id, scene.action),
                         (13, (53, 54, 55, 56, 49, 50, 51, 52)[delay]))

    def test_dedicated_reverse_jump_keeps_its_side_through_every_brake_pose(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        for facing, key, side in ((1, 'KP_7', 'left'), (0, 'KP_9', 'right')):
            trigger = side + 'trigger'
            scene.controller_bindings.assign('jump_' + side, 0, trigger)
            for delay in range(8):
                for press in ('trigger tap', 'key tap', 'held key'):
                    with self.subTest(facing=facing, delay=delay, press=press):
                        self.start_brake(facing, delay)
                        if press == 'trigger tap':
                            scene.process_pad_input({trigger})
                            scene.process_pad_input(set())
                        else:
                            send(scene, key, True)
                        poses = []
                        for tick in range(16):
                            if press == 'key tap' and tick == 1:
                                send(scene, key, False)
                            poses.append(scene.action)
                            if scene.action in (16, 34, 67):
                                break
                            self.tick()
                        if press == 'held key':
                            send(scene, key, False)
                        self.assertIn(48, poses)  # turn before takeoff
                        self.assertEqual(poses[-3:], [49, 50, 16])
                        self.assertEqual((scene.sequence_state.sequence_id, scene.sequence_state.facing),
                                         (3, 1 - facing))
                        self.assertFalse(scene.held_directions or scene.up_held or scene.key_router.sources)

    def test_forward_jump_follows_the_requested_turn_even_after_releasing_the_stick(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        for facing, side in ((0, 'right'), (1, 'left')):
            for delay in range(8):
                for timing in ('together', 'while held', 'after release'):
                    with self.subTest(facing=facing, delay=delay, timing=timing):
                        self.start_brake(facing, delay)
                        direction = {'stick' + side}
                        if timing != 'together':
                            scene.process_pad_input(direction)
                        if timing == 'after release':
                            scene.process_pad_input(set())
                            direction = set()
                        scene.process_pad_input(direction | {'a'})
                        scene.process_pad_input(set())
                        poses = []
                        for _ in range(16):
                            poses.append(scene.action)
                            if scene.action in (16, 34, 67):
                                break
                            self.tick()
                        self.assertEqual(poses.count(45), 1, poses)
                        self.assertEqual(poses[-3:], [49, 50, 16])
                        self.assertEqual(scene.sequence_state.facing, 1 - facing)
                        self.assertFalse(scene.key_router.sources or scene.up_held or scene.held_directions)

    def test_forward_jump_at_last_brake_gate_does_not_turn_back(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.controller_enabled = True

        def pad(x, *buttons):
            state = PadState(1, 'Pad', 'xbox', frozenset(buttons), {'leftx': x})
            scene.update_gamepads([state], foreground=True)

        scene.jump_to_room(1, row=1, x=304, facing=0)
        pad(-1)
        self.tick(7)
        pad(0)
        for _ in range(10):
            if scene.sequence_state.sequence_id == 13:
                break
            self.tick()
        pad(1)
        self.tick(4)
        pad(0)
        self.tick()
        self.assertEqual((scene.action, scene.sequence_state.facing), (50, 0))
        pad(0, 'a')
        pad(0)
        self.tick(6)
        self.assertEqual((scene.action, scene.sequence_state.facing), (16, 1))
        takeoff = scene.player_x
        self.tick(23)
        self.assertEqual((scene.action, scene.sequence_state.facing), (15, 1))
        self.assertGreater(scene.player_x, takeoff)
        self.assertFalse(scene.window_keys_down or scene.key_router.sources)

    def test_explicit_jump_with_its_direction_already_held_survives_release(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        for facing, side, key in ((0, 'right', 'KP_9'), (1, 'left', 'KP_7')):
            trigger = side + 'trigger'
            scene.controller_bindings.assign('jump_' + side, 0, trigger)
            for delay in (0, 5):
                for device in ('keyboard', 'controller'):
                    with self.subTest(facing=facing, delay=delay, device=device):
                        self.start_brake(facing, delay)
                        scene.process_pad_input({'dp' + side})
                        self.tick()
                        if device == 'keyboard':
                            send(scene, key, True)
                            send(scene, key, False)
                        else:
                            scene.process_pad_input({'dp' + side, trigger})
                        scene.process_pad_input(set())
                        for _ in range(14):
                            if scene.action in (16, 67):
                                break
                            self.tick()
                        self.assertEqual((scene.action, scene.sequence_state.facing), (16, 1 - facing))
                        self.assertFalse(scene.held_directions or scene.up_held or scene.key_router.sources)

    def test_a_tap_while_turning_survives_releasing_direction_before_takeoff(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        for facing, side in ((0, 'right'), (1, 'left')):
            for delay in range(4):
                for brake in (True, False):
                    with self.subTest(facing=facing, delay=delay, brake=brake):
                        if brake:
                            self.start_brake(facing, 5)
                        else:
                            scene.jump_to_room(1, row=1, x=250, facing=facing)
                        scene.process_pad_input({'dp' + side})
                        self.tick(delay)
                        self.assertEqual(scene.action, 45 + delay)
                        scene.process_pad_input({'dp' + side, 'a'})
                        scene.process_pad_input({'a'})
                        self.assertFalse(scene.held_directions)
                        scene.process_pad_input(set())
                        self.tick(6 - delay)
                        self.assertEqual((scene.action, scene.sequence_state.facing), (16, 1 - facing))
                        self.assertFalse(scene.key_router.sources or scene.up_held or scene.held_directions)

    def test_a_and_a_brief_opposite_stick_press_from_standing_turn_then_jump(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(1, row=1, x=250, facing=0)
        scene.process_pad_input({'stickright', 'a'})
        scene.process_pad_input(set())
        self.assertEqual(scene.action, 45)
        self.tick(6)
        self.assertEqual((scene.action, scene.sequence_state.facing), (16, 1))
        self.assertFalse(scene.key_router.sources or scene.up_held or scene.held_directions)

    def test_a_after_the_turn_has_started_a_run_keeps_the_running_jump_gate(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        for hold, expected in ((True, (4, 34)), (False, (13, 53))):
            with self.subTest(hold=hold):
                self.start_brake(0, 5)
                scene.process_pad_input({'stickright'})
                self.tick(5)
                self.assertEqual((scene.sequence_state.sequence_id, scene.action), (1, 2))
                scene.process_pad_input({'stickright', 'a'})
                self.tick()
                scene.process_pad_input({'stickright'} if hold else set())
                self.tick(5)
                self.assertEqual((scene.sequence_state.sequence_id, scene.action), expected)
                scene.process_pad_input(set())

    def test_brake_arrow_timing_is_unchanged_and_clearing_drops_a_dedicated_tap(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.render = Mock()
        self.start_brake(1, 0)
        send(scene, 'KP_7', True)
        send(scene, 'KP_7', False)
        scene.clear_keys(None)
        self.tick(4)
        self.assertEqual(scene.action, 49)
        # As in v0.7, releasing both arrows at pose 50 keeps Up alone after the turn.
        for key in ('Up', 'Left'):
            send(scene, key, True)
        self.tick()
        for key in ('Left', 'Up'):
            send(scene, key, False)
        self.tick(6)
        self.assertEqual((scene.sequence_state.facing, scene.action), (0, 67))

    def test_forward_button_climbs_a_real_ledge_and_blocks_with_sword(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(9, row=1, x=240, facing=0)
        scene.process_pad_input({'a'})
        scene.start_jump_if_needed()
        self.assertTrue(scene.native_ledge)
        self.assertEqual(scene.window_keys_down, {'Up'})
        self.tick(15)
        self.assertEqual(scene.action, 135)  # climbing, safe to release before Up rearms
        scene.process_pad_input(set())
        self.tick(19)
        self.assertEqual((scene.terrain_motion.row, scene.action), (0, 15))
        scene.jump_to_room(1, row=1, x=250, facing=1)
        scene.sword_drawn = True
        scene.start_sequence(227)
        self.tick(2)
        scene.process_pad_input({'a'})
        self.assertEqual(scene.window_keys_down, {'Up'})
        self.tick()
        self.assertEqual(scene.action, 169)  # block, without advancing
        scene.process_pad_input(set())
        self.assertFalse(scene.held_directions or scene.up_held)

    def test_jump_after_a_careful_step_and_with_a_running_direction(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(1, row=1, x=250, facing=0)
        scene.process_pad_input({'rightshoulder', 'dpleft'})
        self.tick(2)
        scene.process_pad_input(set())
        scene.process_pad_input({'a'})
        scene.process_pad_input(set())
        self.tick(10)
        self.assertEqual(scene.action, 16)
        scene.jump_to_room(1, row=1, x=250, facing=0)
        scene.process_pad_input({'dpleft'})
        self.tick(7)
        scene.process_pad_input({'dpleft', 'a'})
        self.tick()
        self.assertEqual(scene.sequence_state.sequence_id, 4)
        scene.process_pad_input({'dpleft'})
        self.assertEqual(scene.window_keys_down, {'Left'})
        self.assertEqual(scene.horizontal_input, -1)
        scene.process_pad_input(set())
        self.assertFalse(scene.window_keys_down)

    def test_forward_button_with_a_simultaneous_stick_direction_defers_to_the_stick(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(1, row=1, x=250, facing=0)
        scene.process_pad_input({'a', 'stickright'})
        self.assertEqual(scene.window_keys_down, {'Right', 'Up'})
        self.tick(6)
        self.assertEqual((scene.sequence_state.facing, scene.action), (1, 16))
        scene.process_pad_input(set())
        self.assertFalse(scene.window_keys_down)

    def test_a_pulls_up_from_a_hang(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(3, row=1, x=408, facing=0)
        scene.shift_held = True
        scene.in_animation_tick = True
        self.assertTrue(scene.start_native_descent())
        self.tick(20)
        scene.shift_held = False
        self.assertTrue(scene.ledge_hanging)
        scene.process_pad_input({'a'})
        self.tick()
        self.assertEqual((scene.action, scene.horizontal_input), (135, 0))
        scene.process_pad_input(set())
        self.tick(18)
        self.assertEqual((scene.action, scene.terrain_motion.row), (15, 1))
        self.assertFalse(scene.native_ledge)

    def test_remapped_triggers_jump_from_rest_and_release_below_the_threshold(self):
        scene = self.new_scene()
        scene.peaceful = True
        for side, facing in (('left', 0), ('right', 1)):
            scene.jump_to_room(1, row=1, x=250, facing=facing)
            trigger = side + 'trigger'
            scene.controller_bindings.assign('jump_' + side, 0, trigger)
            for value in (0.0, 0.8, 0.4, 0.1):
                pad = PadState(1, 'Pad', 'xbox', axes={trigger: value})
                scene.update_gamepads([pad], foreground=True)
                self.assertEqual(scene.up_held, value in (0.8, 0.4))
            self.assertEqual((scene.action, scene.player_x), (16, 254 if facing else 246))
            self.assertFalse(scene.held_directions)

    def test_chosen_letters_play_exactly_like_the_original_keys(self):
        self.new_scene()
        expected = self.run_script(lambda key: key)
        # The script really moves, turns, steps, crouches, pauses and asks the time.
        self.assertGreater(len({state[0] for state in expected}), 5)
        self.assertGreater(len({state[3] for state in expected}), 5)
        self.assertEqual({state[4] for state in expected}, {0, 1})
        self.assertIn(True, {state[5] for state in expected})
        scene = self.new_scene()
        bindings = Bindings('keyboard')
        for action in ('left', 'right', 'up', 'down', 'grab', 'time'):
            original = bindings.slots[action][0]
            letter = self.LETTERS['Shift_L' if original == 'Shift' else original]
            bindings.assign(action, 0, letter)
        bindings.assign('pause', 1, 'i')
        scene.keyboard_bindings = bindings
        self.assertEqual(self.run_script(lambda key: self.LETTERS[key]), expected)
        self.assertEqual(scene.key_router.sources, {})

    def test_a_controller_plays_exactly_like_the_keyboard(self):
        self.new_scene()
        expected = self.run_script(lambda key: key)
        scene = self.new_scene()
        names = {'Left': 'dpleft', 'Right': 'dpright', 'Up': 'a', 'Down': 'b',
                 'Shift_L': 'rightshoulder', 'space': 'y', 'Escape': 'back'}
        held = set()
        trace = []
        for key, pressed, ticks in self.SCRIPT:
            (held.add if pressed else held.discard)(names[key])
            scene.process_pad_input(set(held), now=self.now, foreground=True)
            trace.append(self.state())
            for _ in range(ticks):
                self.tick()
                trace.append(self.state())
        self.assertEqual(trace, expected)

    def test_start_opens_the_menu_and_the_pad_drives_it(self):
        scene = self.new_scene()
        scene.process_pad_input({'start'}, now=0, foreground=True)
        self.assertEqual(scene.game_menu.page, 'menu')
        self.assertTrue(scene.paused)
        scene.process_pad_input(set(), now=.1, foreground=True)
        scene.process_pad_input({'dpdown'}, now=.2, foreground=True)
        self.assertEqual(scene.game_menu.focus, 1)
        scene.process_pad_input(set(), now=.3, foreground=True)
        scene.process_pad_input({'b'}, now=.4, foreground=True)
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        # Still held, B is the Escape that closed the menu, not a crouch.
        self.tick(3)
        self.assertFalse(scene.down_held)
        scene.process_pad_input(set(), now=.5, foreground=True)
        self.assertEqual(scene.key_router.sources, {})

    def test_unplugging_a_used_controller_pauses_and_releases_it(self):
        scene = self.new_scene()
        pad = PadState(7, 'Xbox Series X Controller', 'xbox', frozenset({'dpright'}))
        scene.update_gamepads([pad], now=0, foreground=True)
        self.assertEqual(scene.held_directions, [1])
        self.assertIsNotNone(scene.audio_notice_text)
        scene.update_gamepads([], now=.1, foreground=True)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.held_directions, [])
        self.assertEqual(scene.key_router.sources, {})

    def test_a_connected_but_idle_controller_leaving_does_not_pause(self):
        scene = self.new_scene()
        scene.update_gamepads([PadState(7, 'Pad', 'xbox')], now=0, foreground=True)
        scene.update_gamepads([], now=.1, foreground=True)
        self.assertFalse(scene.paused)

    def test_switching_the_controller_off_ignores_it(self):
        scene = self.new_scene()
        scene.controller_enabled = False
        scene.update_gamepads([PadState(7, 'Pad', 'xbox', frozenset({'dpright'}))], now=0,
                              foreground=True)
        self.assertEqual(scene.held_directions, [])

    def test_stick_restart_stops_on_disconnect_death_or_opening_the_menu(self):
        scene = self.new_scene()
        scene.controller_enabled = True
        pad = PadState(3, 'Pad', 'xbox', frozenset(('leftstick', 'rightstick')))
        with patch.object(scene, 'restart_level') as restart:
            scene.update_gamepads([pad], now=0, foreground=True)
            scene.update_gamepads([], now=.4, foreground=False)
            self.assertTrue(scene.paused)
            self.assertIsNone(scene.pad_restart_progress)
            scene.set_paused(False)
            scene.update_gamepads([pad], now=1, foreground=True)
            with patch.object(scene.death, 'counter', 0):
                scene.update_gamepads([pad], now=1.5, foreground=True)
                self.assertIsNone(scene.pad_restart_progress)
            scene.update_gamepads([PadState(3, 'Pad', 'xbox')], now=3, foreground=True)
            scene.update_gamepads([pad], now=4, foreground=True)
            scene.update_gamepads([PadState(3, 'Pad', 'xbox', pad.buttons | {'start'})],
                                  now=4.5, foreground=True)
            self.assertIsNotNone(scene.game_menu)
            self.assertIsNone(scene.pad_restart_progress)
            restart.assert_not_called()

    def test_stick_clicks_show_progress_and_restart_like_alt_r(self):
        scene = self.new_scene()
        scene.peaceful = True
        scene.jump_to_room(1, row=1, x=250, facing=1)
        scene.controller_enabled = True
        pad = PadState(7, 'Pad', 'xbox', frozenset(('leftstick', 'rightstick')))
        with patch.object(scene, 'restart_level', wraps=scene.restart_level) as restart:
            send(scene, 'Right', True)
            scene.update_gamepads([pad], now=0, foreground=True)
            scene.update_gamepads([pad], now=.25, foreground=True)
            scene.render()
            x, y = scene.native_viewport.width // 2, scene.native_viewport.height - 3
            self.assertEqual(scene.native_viewport.getpixel((x - 3, y)), scene.hud_text_color)
            self.assertNotEqual(scene.native_viewport.getpixel((x + 3, y)), scene.hud_text_color)
            self.assertNotEqual(scene.screenshot_viewport.getpixel((x - 3, y)), scene.hud_text_color)
            restart.assert_not_called()
            scene.update_gamepads([pad], now=.5, foreground=True)
            restart.assert_called_once_with()
            scene.update_gamepads([pad], now=3, foreground=True)
            restart.assert_called_once_with()
            self.assertIsNone(scene.pad_restart_progress)
            self.assertFalse(scene.paused)
            self.assertEqual(scene.held_directions, [1])
            send(scene, 'Right', False)
            self.assertFalse(scene.held_directions)

    def test_only_one_key_scroll_timer_runs_and_stops_when_leaving_the_list(self):
        scene = self.new_scene()
        scene.open_controls_page()
        page = scene.controls_page()
        page.view = 'remap'
        pending = []
        with (patch.object(scene.root, 'after', side_effect=lambda ms, fn: pending.append(fn)),
              patch.object(scene.root, 'after_idle', side_effect=pending.append),
              patch.object(window_controls.time, 'perf_counter', return_value=0) as now,
              patch.object(scene, 'present_viewport'), patch.object(scene, 'dev_pointer', return_value=(200, 150))):
            scene.dev_scroll(SimpleNamespace(delta=-120))
            scene.dev_scroll(SimpleNamespace(delta=-120))
            self.assertEqual(len(pending), 1)
            now.return_value = .05
            pending.pop()()
            self.assertTrue(0 < page.scroll_position < 2 * page.row_height)
            pending.pop()()  # Tk has painted the frame.
            self.assertEqual(len(pending), 1)
            page.back()
            with patch.object(scene, 'redraw_menu') as redraw:
                pending.pop()()
                redraw.assert_not_called()
            self.assertFalse(pending)
            self.assertIsNone(scene.key_scroll_page)

    def test_key_list_wheel_drag_and_pad_navigation_through_the_window(self):
        scene = self.new_scene()
        scene.open_controls_page()
        page = scene.controls_page()
        page.focus = page.controls().index('change')
        page.activate()
        with patch.object(scene, 'dev_pointer') as point, patch.object(scene, 'redraw_menu') as redraw:
            point.return_value = (215, 330)
            scene.dev_scroll(SimpleNamespace(delta=-120))
            redraw.assert_not_called()
            point.return_value = (215, 140)
            scene.dev_scroll(SimpleNamespace(delta=-120))
            self.assertEqual(page.scroll, 1)
            redraw.assert_called_once()
            scene.dev_scroll(SimpleNamespace(num=4))
            self.assertEqual(page.scroll, 0)
            point.return_value = (470, 103)
            scene.dev_click(SimpleNamespace(num=1))
            point.return_value = (390, 160)
            scene.dev_hover(SimpleNamespace(state=0x100))
            self.assertEqual(page.scroll, 4)
            self.assertEqual(page.focused, ('slot', 'jump_forward', 0))
            scene.dev_release(SimpleNamespace(num=1))
            point.return_value = (246, 66)
            scene.dev_hover(SimpleNamespace(state=0))
            self.assertEqual(page.scroll, 4)
            self.assertIsNone(page.scroll_grab)
        for button in ('dpup', 'dpright', 'dpright', 'x', 'y'):
            scene.process_pad_input({button})
            scene.process_pad_input(set())
            if button == 'x':
                self.assertEqual(page.keyboard.keys('down'), ('Down', 'KP_2'))
        self.assertEqual((page.focused, page.scroll), (('slot', 'down', 2), 3))
        self.assertEqual(page.keyboard, Bindings('keyboard'))
        self.assertEqual(load_preferences().keyboard_bindings['down'], ['Down', 'KP_2', 'KP_5'])

    def test_f6_and_ctrl_z_save_once_per_press_in_the_remap_list(self):
        scene = self.new_scene()
        # Neither half of Ctrl+Z may trigger a custom menu command.
        scene.keyboard_bindings.assign('pause', 1, 'Control')
        scene.keyboard_bindings.assign('menu', 1, 'z')
        initial = scene.keyboard_bindings.copy()
        scene.open_controls_page()
        page = scene.controls_page()
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'jump_left', 0))
        for key in ('Return', 'w', 'Return', 'F6'):
            send(scene, key, True)
            send(scene, key, False)
        self.assertEqual(load_preferences().keyboard_bindings['jump_left'][0], 'KP_7')
        send(scene, 'Control_L', True)
        for _ in range(2):
            send(scene, 'z', True, state=4)
        self.assertEqual(scene.keyboard_bindings.keys('jump_left'), ('w',))
        self.assertEqual(load_preferences().keyboard_bindings['jump_left'][0], 'w')
        send(scene, 'z', False, state=4)
        send(scene, 'z', True, state=4)
        send(scene, 'z', False, state=4)
        send(scene, 'Control_L', False)
        self.assertEqual(scene.keyboard_bindings, initial)
        self.assertEqual(page.view, 'remap')

    def test_pad_top_button_restores_on_list_but_is_assignable_at_press(self):
        scene = self.new_scene()
        scene.open_controls_page()
        page = scene.controls_page()
        page.switch_device('controller')
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'jump_forward', 0))
        for button in ('a', 'y'):
            scene.process_pad_input({button})
            scene.process_pad_input(set())
        self.assertEqual(page.controller.keys('jump_forward'), ('y',))
        self.assertEqual(page.controller.keys('time'), ('a',))
        scene.process_pad_input({'y'})
        scene.process_pad_input(set())
        self.assertEqual(page.controller, Bindings('controller'))
        self.assertEqual(load_preferences().controller_bindings['jump_forward'][0], 'a')

    def test_ctrl_stays_assignable_and_the_top_button_overrides_pause_only_in_the_list(self):
        scene = self.new_scene()
        scene.open_controls_page()
        page = scene.controls_page()
        page.view = 'remap'
        page.focus = page.controls().index(('slot', 'jump_left', 1))
        page.activate()
        send(scene, 'Control_R', True)
        send(scene, 'Control_R', False)
        self.assertEqual(page.keyboard.keys('jump_left'), ('KP_7', 'Control'))
        page.switch_device('controller')
        page.controller.assign('pause', 0, 'y')
        page.focus = page.controls().index(('slot', 'pause', 0))
        scene.process_pad_input({'y'})
        scene.process_pad_input(set())
        self.assertEqual(page.view, 'remap')
        self.assertEqual(page.controller, Bindings('controller'))

    def test_controls_page_remaps_a_key_and_keeps_it(self):
        scene = self.new_scene()
        send(scene, 'F1', True)
        send(scene, 'F1', False)
        menu = scene.game_menu
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'controls')
        send(scene, 'Return', True)
        send(scene, 'Return', False)
        page = menu.controls_page
        self.assertEqual(menu.page, 'controls')
        self.assertIsNotNone(page)
        page.focus = page.controls().index('change')
        send(scene, 'Return', True)
        send(scene, 'Return', False)
        page.focus = page.controls().index(('slot', 'grab', 1))
        send(scene, 'Return', True)
        send(scene, 'Return', False)
        self.assertEqual(scene.input_context(), 'listening')
        send(scene, 'j', True)
        # The chosen key does nothing more until it is released.
        send(scene, 'j', True)
        send(scene, 'j', False)
        self.assertEqual(scene.keyboard_bindings.slots['grab'], ['Shift', 'j', None])
        self.assertEqual(load_preferences().keyboard_bindings['grab'], ['Shift', 'j', None])
        send(scene, 'Escape', True)
        send(scene, 'Escape', False)
        send(scene, 'Escape', True)
        send(scene, 'Escape', False)
        self.assertEqual(menu.page, 'menu')
        self.assertEqual(menu.items[menu.focus].action, 'controls')
        send(scene, 'Escape', True)
        send(scene, 'Escape', False)
        self.assertIsNone(scene.game_menu)
        send(scene, 'j', True)
        self.assertTrue(scene.shift_held)
        send(scene, 'j', False)
        self.assertFalse(scene.shift_held)

    def test_alt_k_opens_the_page_from_play_and_the_page_draws(self):
        scene = self.new_scene()
        with patch('pop2.window_controls.sys.platform', 'win32'):
            send(scene, 'k', True, state=0x20000)
        self.assertEqual(scene.game_menu.page, 'controls')
        self.assertFalse(scene.game_menu.return_to_menu)
        for device in ('keyboard', 'controller'):
            scene.game_menu.controls_page.switch_device(device)
            scene.render()
            self.assertEqual(scene.native_viewport.size, (512, 384))
        send(scene, 'F1', True)
        self.assertEqual(scene.game_menu.page, 'menu')


if __name__ == '__main__':
    unittest.main()
