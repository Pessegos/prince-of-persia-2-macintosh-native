"""Chosen keys and controller buttons, delivered as the game's own keys.

Every physical key or pad input that stands for a game action is turned into
the key the existing handlers already understand (an arrow, Shift, Ctrl,
Space, Escape or F1) before they see it. Pause, retry, menu and held-key
rules therefore stay exactly as they are for the keyboard. A small router
counts which physical sources hold each of those keys, so two sources for
one key (W and K, or the D-pad and the stick) release it only together.
"""

import sys
from types import SimpleNamespace
import time

from pop2.input_bindings import (ACTION_BY_NAME, CANONICAL_KEYS, COMMAND_ACTIONS, PAD_BINDABLE,
                                 PAD_LOCKED, Bindings, KEYPAD_ALIASES, key_token)


# ReadKeyboard (Mac CODE 2:5614) sees these keys on both axes at once.
# Deliver the vertical key first so a horizontal press cannot start a run.
DIRECTION_CHORDS = {'JumpLeft': ('Up', 'Left'), 'JumpRight': ('Up', 'Right'),
                    'DownLeft': ('Down', 'Left'), 'DownRight': ('Down', 'Right')}

# Windows sends navigation virtual keys for the keypad with Num Lock off.
WIN_KEYPAD_NAV = {
    0x2D: 'KP_0', 0x23: 'KP_1', 0x28: 'KP_2', 0x22: 'KP_3', 0x25: 'KP_4',
    0x0C: 'KP_5', 0x27: 'KP_6', 0x24: 'KP_7', 0x26: 'KP_8', 0x21: 'KP_9',
    0x2E: 'KP_Decimal',
}


class KeyRouter:
    def __init__(self):
        self.sources = {}

    def press(self, source, key):
        """Record a source; True when it is the first one holding `key`."""
        first = key is not None and not self.holding(key)
        self.sources[source] = key
        return first

    def recorded(self, source):
        return source in self.sources

    def key_of(self, source):
        return self.sources.get(source)

    def release(self, source):
        """(key, last) for a recorded source; key None if it was swallowed."""
        if source not in self.sources:
            return None, False
        key = self.sources.pop(source)
        return key, key is not None and not self.holding(key)

    def holding(self, key):
        return [source for source, held in self.sources.items()
                if held == key or key in DIRECTION_CHORDS.get(held, ())]

    def pad_sources(self):
        return [source for source in self.sources if source.startswith('pad:')]

    def clear(self, prefix=None):
        if prefix is None:
            self.sources.clear()
        else:
            for source in [source for source in self.sources if source.startswith(prefix)]:
                del self.sources[source]


def key_source(keysym):
    """One physical key, whatever case or Num Lock state it reports."""
    if len(keysym) == 1:
        return 'key:' + keysym.lower()
    return 'key:' + KEYPAD_ALIASES.get(keysym, keysym)


def event_source(event):
    # VK_SHIFT has a single release for both sides, which Tk can call
    # Shift_L even after Shift_R. Keep independently reported keys separate.
    if sys.platform == 'win32' and getattr(event, 'keycode', None) == 0x10:
        return 'key:Shift'
    return key_source(physical_keysym(event))


def physical_keysym(event):
    """Tk on Windows reports plain digits, or navigation keys with Num Lock off.

    Only the separate navigation cluster has Tk's extended-key bit. Keep
    the original event intact for text, shortcuts and menu navigation.
    """
    if sys.platform == 'win32':
        code = getattr(event, 'keycode', None)
        if code in range(0x60, 0x6A):
            return f'KP_{code - 0x60}'
        if code == 0x6E:
            return 'KP_Decimal'
        if not getattr(event, 'state', 0) & 0x40000:
            return WIN_KEYPAD_NAV.get(code, event.keysym)
    return event.keysym


# Fixed controller meanings outside play (menus, intro, cutscene replay).
PAD_MENU_KEYS = {'dpup': 'Up', 'stickup': 'Up', 'dpdown': 'Down', 'stickdown': 'Down',
                 'dpleft': 'Left', 'stickleft': 'Left', 'dpright': 'Right',
                 'stickright': 'Right', 'a': 'Return', 'b': 'Escape', 'start': 'F1',
                 'leftshoulder': 'Prior', 'rightshoulder': 'Next'}
PAD_DIRECTIONS = {'dpup': 'Up', 'stickup': 'Up', 'dpdown': 'Down', 'stickdown': 'Down',
                  'dpleft': 'Left', 'stickleft': 'Left', 'dpright': 'Right',
                  'stickright': 'Right'}
PAD_INTRO_KEYS = {'a': 'space', 'b': 'space', 'x': 'space', 'y': 'space', 'start': 'F1',
                  'back': 'Escape'}
PAD_REPLAY_KEYS = {'a': 'Escape', 'b': 'BackSpace', 'back': 'Escape', 'start': 'F1'}
# Modifiers reach the game before directions pressed in the same poll, as
# the keyboard restore order does (mac_input chords).
PRESS_ORDER = {'Shift_L': 0, 'Control_L': 0, 'Up': 1, 'Down': 1, 'Left': 2, 'Right': 2}
PRESS_ORDER.update(dict.fromkeys(DIRECTION_CHORDS, 1))
PRESS_ORDER['JumpForward'] = 1
# On the Controls page's controller overview the pad's buttons are drawn as they
# are pressed: only these still move about the page (no tab switching, so the
# stick and bumpers can be tried); the others are only shown.
PAD_SHOWN_KEYS = frozenset(('a', 'b', 'dpup', 'dpdown', 'dpleft', 'dpright'))
MENU_REPEAT_DELAY = 0.35
MENU_REPEAT_INTERVAL = 0.08
RESTART_CLICKS = frozenset(('leftstick', 'rightstick'))
RESTART_HOLD_SECONDS = 0.5


class InputRouting:
    """Mixed into WindowControls; needs its key handlers and menu state."""

    # -- shared state ---------------------------------------------------
    @property
    def key_router(self):
        router = self.__dict__.get('_key_router')
        if router is None:
            router = self.__dict__['_key_router'] = KeyRouter()
        return router

    @property
    def keyboard_bindings(self):
        bindings = self.__dict__.get('_keyboard_bindings')
        if bindings is None:
            bindings = self.__dict__['_keyboard_bindings'] = Bindings('keyboard')
        return bindings

    @keyboard_bindings.setter
    def keyboard_bindings(self, bindings):
        self.__dict__['_keyboard_bindings'] = bindings

    @property
    def controller_bindings(self):
        bindings = self.__dict__.get('_controller_bindings')
        if bindings is None:
            bindings = self.__dict__['_controller_bindings'] = Bindings('controller')
        return bindings

    @controller_bindings.setter
    def controller_bindings(self, bindings):
        self.__dict__['_controller_bindings'] = bindings

    def controls_page(self):
        menu = getattr(self, 'game_menu', None)
        return getattr(menu, 'controls_page', None) if getattr(menu, 'page', None) == 'controls' else None

    retry_replay_bounds = None
    retry_replay_hovered = False

    @property
    def retry_replay_visible(self):
        return self.retry_replay_bounds is not None

    def input_context(self):
        if getattr(self, 'cutscene_replay', None) is not None:
            return 'replay'
        menu = getattr(self, 'game_menu', None)
        if menu is not None:
            page = self.controls_page()
            if page is not None and page.listening is not None:
                return 'listening'
            page_name = getattr(menu, 'page', None)
            gallery = getattr(menu, 'screenshot_gallery', None)
            if ((page_name == 'saves' and getattr(getattr(menu, 'save_browser', None), 'editing', False))
                    or (page_name == 'hall' and getattr(getattr(menu, 'hall_page', None), 'editing', False))
                    or (page_name == 'screenshots' and getattr(gallery, 'choosing', False))):
                return 'text'
            return 'menu'
        if getattr(self, 'dev_menu', None) is not None:
            return 'dev'
        if getattr(self, 'copy_challenge', None) is not None:
            return 'copy'
        if getattr(self, 'intro', None) is not None or getattr(self, 'demo', None) is not None:
            return 'intro'
        return 'gameplay'

    # -- keyboard -------------------------------------------------------
    def routed_key(self, event, context):
        """The original key a physical key stands for here: (key, routed).

        routed is False for keys that pass through untouched; key None with
        routed True swallows a moved original key during play.
        """
        keysym = event.keysym
        if context in ('text', 'dev', 'listening') or self.alt_held(event):
            return keysym, False
        if (context == 'gameplay' and self.retry_replay_visible and keysym.lower() == 'r'
                and not getattr(event, 'state', 0) & (0x4 | 0x40)
                and not {'R', 'r'}.intersection(self.window_keys_down)):
            return 'WatchDeath', True
        action = self.keyboard_bindings.action_for(key_token(physical_keysym(event)))
        if action is not None and (context == 'gameplay' or action in COMMAND_ACTIONS):
            definition = ACTION_BY_NAME[action]
            return (keysym if keysym in definition.native else definition.canonical), True
        if context == 'gameplay' and keysym in CANONICAL_KEYS:
            return None, True
        return keysym, False

    def altgr_control(self, event):
        """The left Ctrl Windows sends for AltGr (window_controls.altgr_follows): no key the
        player pressed, so it does not strike. As in the DOS version, the right Ctrl strikes,
        the right Alt does not. Swallowed with its repeats and its release."""
        from pop2.window_controls import altgr_follows

        if event.keysym != 'Control_L' or not altgr_follows(getattr(event, 'time', None)):
            return False
        source = key_source(event.keysym)
        if not self.key_router.recorded(source):   # a left Ctrl really held keeps its own
            self.key_router.press(source, None)
        return True

    def alt_held(self, event):
        from pop2.window_controls import alt_pressed

        return alt_pressed(event, getattr(self, 'window_keys_down', ()))

    def synthetic_key(self, keysym, event=None):
        return SimpleNamespace(
            keysym=keysym, state=getattr(event, 'state', 0),
            char={'space': ' ', 'Return': '\r'}.get(keysym, ''), keycode=None,
            widget=getattr(event, 'widget', None), synthetic=True)

    def note_input_device(self, device):
        self.__dict__['last_input_device'] = device
        page = self.controls_page()
        if page is not None:
            page.input_device = device

    def dev_key_press(self, event):
        if sys.platform == 'darwin':
            from pop2.mac_keyboard import aqua_event

            event = aqua_event(event, self.__dict__.setdefault('_aqua_held', {}), pressed=True,
                               text=self.input_context() == 'text')
            if event is None:
                return 'break'
        self.note_input_device('keyboard')
        if self.altgr_control(event):
            return 'break'
        self.follow_held_key(event, True)
        context = self.input_context()
        source = event_source(event)
        router = self.key_router
        if context == 'menu' and (page := self.controls_page()) is not None and page.view == 'remap':
            # Ctrl may itself be bound to Pause or Menu. It must not
            # leave the list before the Z arrives.
            if event.keysym in ('Control_L', 'Control_R'):
                if not router.recorded(source):
                    router.press(source, None)
                return 'break'
            # Keep shortcuts local to the list. A held key must not restore
            # another slot or undo a second change on autorepeat.
            ctrl = bool(getattr(event, 'state', 0) & 4)
            if (event.keysym == 'F6' or (ctrl and event.keysym.lower() == 'z')) and not self.alt_held(event):
                if not router.recorded(source):
                    router.press(source, None)
                    self.apply_game_action(page.key(event.keysym, control=ctrl))
                return 'break'
        if context == 'listening':
            page = self.controls_page()
            if not router.recorded(source) and (page.device == 'keyboard' or event.keysym == 'Escape'):
                # The chosen key stays inert until released, so its
                # autorepeat cannot also act on the page (Enter, say).
                router.press(source, None)
                self.apply_game_action(page.capture_key(physical_keysym(event)))
            return 'break'
        if router.recorded(source):
            if context == 'text' or router.key_of(source) in DIRECTION_CHORDS:
                return 'break'
            key, routed = router.key_of(source), True
        else:
            key, routed = self.routed_key(event, context)
            if key == 'JumpForward':
                key = self.forward_jump_key()
        if not routed:
            return self.key_press_unrouted(event)
        if key in DIRECTION_CHORDS:
            return self.press_direction_chord(source, key, event)
        router.press(source, key)
        if key is None:
            return 'break'
        if key == event.keysym:
            return self.key_press_unrouted(event)
        return self.deliver_key(key, True, event)

    def shift_release(self, event):
        """The shared VK_SHIFT release, named as the Shift the window has down.

        Windows sends one release for both sides and Tk calls it Shift_L even
        after Shift_R. The router pairs it with a press made in play, but one
        made in a menu, the intro or a text field is only in the window's own
        sets. Left there, that side would keep every later Shift held in play.
        """
        router = self.key_router
        down = {side for side in ('Shift_L', 'Shift_R')
                if side in self.window_keys_down and not router.holding(side)}
        name = event.keysym
        if not router.recorded('key:Shift') and down:
            if name not in down:
                name = min(down)
            down.remove(name)
        self.window_keys_down -= down
        self.pause_resume_keys -= down
        return event if name == event.keysym else self.synthetic_key(name, event)

    def dev_key_release(self, event):
        if sys.platform == 'darwin':
            from pop2.mac_keyboard import aqua_event

            event = aqua_event(event, self.__dict__.setdefault('_aqua_held', {}), pressed=False)
        self.follow_held_key(event, False)
        source = event_source(event)
        router = self.key_router
        if source == 'key:Shift':
            event = self.shift_release(event)
        if not router.recorded(source):
            return self.key_release_unrouted(event)
        key, last = router.release(source)
        if key is None or not last:
            return 'break'
        if key in DIRECTION_CHORDS:
            return self.release_direction_chord(key, event)
        if key == event.keysym:
            return self.key_release_unrouted(event)
        return self.deliver_key(key, False, event)

    def forward_jump_key(self, steering=0):
        """Windows without a playable character have only the normal Up action."""
        return 'Up'

    def press_direction_chord(self, source, key, event=None):
        router = self.key_router
        fresh = [part for part in DIRECTION_CHORDS[key] if not router.holding(part)]
        router.press(source, key)
        for part in fresh:
            self.deliver_key(part, True, event)
        return 'break'

    def release_direction_chord(self, key, event=None):
        # A regular arrow, stick, or another diagonal can still own either half.
        for part in reversed(DIRECTION_CHORDS[key]):
            if not self.key_router.holding(part):
                self.deliver_key(part, False, event)
        return 'break'

    def deliver_key(self, key, pressed, event=None):
        """Hand an original key to the same handlers a real key reaches."""
        synthetic = self.synthetic_key(key, event)
        result = (self.key_press_unrouted if pressed else self.key_release_unrouted)(synthetic)
        if result is None:
            self.run_key_binding(key, pressed, synthetic)
        return 'break'

    def run_key_binding(self, keysym, pressed, event):
        """The window's own gameplay bindings, shared with create_window."""
        if keysym in ('Left', 'Right'):
            return self.horizontal_key(event, -1 if keysym == 'Left' else 1, pressed)
        if keysym == 'Up':
            return self.up_key(event) if pressed else self.set_key_state('up', False)
        if keysym == 'Down':
            return self.set_key_state('down', pressed)
        if keysym in ('Shift_L', 'Shift_R'):
            return self.set_key_state('shift', pressed)
        if keysym in ('Control_L', 'Control_R'):
            return self.set_key_state('ctrl', pressed)
        if keysym == 'Escape':
            return self.escape_key(event) if pressed else self.escape_release(event)
        return None

    def forget_routed_keys(self):
        """Focus loss: every hold is gone, so are the router's records."""
        self.cancel_pad_restart()
        self.key_router.clear()
        self.__dict__.pop('_aqua_held', None)
        self.__dict__['pad_suppressed'] = set(self.__dict__.get('pad_held', ()))
        self.__dict__['pad_repeat'] = {}

    # -- controllers ----------------------------------------------------
    def pad_key(self, name, context):
        if context == 'text' and getattr(self.game_menu, 'page', None) == 'hall':
            hall = self.game_menu.hall_page
            if name == 'x':
                return 'BackSpace'
            if name == 'start':
                return 'KP_Enter'
            if (name == 'a' and not hall.keyboard and hall.focus == 'name'
                    and (not hall.draft or hall.library.view == 'rename')):
                return 'Insert'
        page = self.controls_page() if context == 'menu' else None
        if page is not None and page.pad_shown and (
                name not in PAD_SHOWN_KEYS
                or name in ('dpleft', 'dpright') and page.focused in ('tab_keyboard', 'tab_controller')):
            return None
        if context in ('menu', 'text', 'copy', 'dev'):
            if name in ('a', 'b') or name in PAD_DIRECTIONS:
                return PAD_MENU_KEYS[name]
            if name == 'y' and page is not None and page.view == 'remap':
                return 'F6'
            if name == 'x' and self.controls_page() is not None:
                return 'Delete'
            action = self.controller_bindings.action_for(name)
            if action == 'pause':
                return 'Escape'
            if action == 'menu':
                return 'F1'
            return PAD_MENU_KEYS.get(name)
        if context == 'intro':
            return PAD_INTRO_KEYS.get(name)
        if context == 'replay':
            if getattr(self.cutscene_replay, 'bar', None) and name in ('dpleft', 'dpright', 'stickleft', 'stickright'):
                return PAD_DIRECTIONS[name]
            return PAD_REPLAY_KEYS.get(name)
        if name == 'leftshoulder' and self.retry_replay_visible:
            return 'WatchDeath'
        if name in PAD_DIRECTIONS:
            return PAD_DIRECTIONS[name]
        action = self.controller_bindings.action_for(name)
        return ACTION_BY_NAME[action].canonical if action is not None else None

    pad_restart_pads = frozenset()
    pad_restart_hold = None
    pad_restart_progress = None

    def cancel_pad_restart(self):
        # Keep the button edges: resuming with both sticks held must not
        # start another countdown until the player releases one.
        self.pad_restart_hold = self.pad_restart_progress = None

    def pad_restart_available(self):
        return (not self.paused and self.input_context() == 'gameplay'
                and self.gameplay_controls_available() and getattr(self, 'controller_enabled', True))

    def process_pad_input(self, held, now=None, foreground=True, *, pads=None):
        """Edges between two pad snapshots, as presses of original keys."""
        now = time.perf_counter() if now is None else now
        held = frozenset(held)
        # Normal gameplay merges all controllers. A restart needs both
        # clicks on the same controller throughout the hold.
        previous = self.pad_restart_pads
        if not RESTART_CLICKS <= held:
            if previous:
                self.pad_restart_pads = frozenset()
                self.cancel_pad_restart()
            return self.route_pad_edges(held, now, foreground, shortcut=False)
        pairs = (frozenset(pad.instance for pad in pads if RESTART_CLICKS <= pad.buttons)
                 if pads is not None else frozenset((0,)))
        self.pad_restart_pads = pairs
        shortcut = bool(pairs) and foreground and self.pad_restart_available()
        self.route_pad_edges(held, now, foreground, shortcut)
        # A simultaneous menu or pause press takes priority.
        if not shortcut or not self.pad_restart_available():
            self.cancel_pad_restart()
            return
        hold = self.pad_restart_hold
        if hold is None or hold[0] not in pairs:
            self.cancel_pad_restart()
            fresh = pairs - previous
            if not fresh:
                return
            self.pad_used = True
            self.note_input_device('pad')
            self.pad_restart_hold = hold = (min(fresh), now)
        self.pad_restart_progress = (now - hold[1]) / RESTART_HOLD_SECONDS
        if self.pad_restart_progress >= 1:
            self.cancel_pad_restart()
            self.apply_game_action('restart', preserve_controls=True)

    def route_pad_edges(self, held, now, foreground, shortcut):
        state = self.__dict__
        previous = state.get('pad_held', frozenset())
        suppressed = state.setdefault('pad_suppressed', set())
        repeat = state.setdefault('pad_repeat', {})
        state['pad_held'] = held
        suppressed &= held
        if not foreground:
            suppressed |= held
            return
        router = self.key_router
        released = previous - held
        for name in sorted(released, key=lambda name: (
                -PRESS_ORDER.get(router.key_of('pad:' + name), 3), name)):
            repeat.pop(name, None)
            source = 'pad:' + name
            if router.recorded(source):
                self.release_pad_source(source)
        pressed = held - previous - suppressed
        if shortcut:
            pressed -= RESTART_CLICKS
        context = self.input_context()
        if context == 'listening':
            page = self.controls_page()
            for name in sorted(pressed):
                suppressed.add(name)
                if page.device == 'controller' and (name in PAD_BINDABLE or name in PAD_LOCKED.values()):
                    self.apply_game_action(page.capture_pad(name))
                    break
                if name in ('b', 'start') and page.device == 'keyboard':
                    self.apply_game_action(page.capture_key('Escape'))
                    break
            return
        presses = []
        if pressed:
            self.note_input_device('pad')
        for name in pressed:
            key = self.pad_key(name, context)
            if key is not None:
                presses.append((PRESS_ORDER.get(key, 3), name, key))
        for _order, name, key in sorted(presses):
            source = 'pad:' + name
            if key == 'JumpForward':
                # The jump arrives before the direction in this poll. Let
                # it see the actual side, without owning the stick's hold.
                sides = {PAD_DIRECTIONS.get(item) for item in pressed}
                steering = -1 if 'Left' in sides else 1 if 'Right' in sides else 0
                key = self.forward_jump_key(steering)
            if key in DIRECTION_CHORDS:
                self.press_direction_chord(source, key)
            else:
                router.press(source, key)
                if context in ('menu', 'text', 'copy', 'dev') and name in PAD_DIRECTIONS:
                    repeat[name] = now + MENU_REPEAT_DELAY
                self.deliver_key(key, True)
            if self.input_context() != context:
                # A press that opened or closed a menu ends this poll's chord.
                for _later, rest, _key in sorted(presses):
                    if rest != name and not router.recorded('pad:' + rest):
                        suppressed.add(rest)
                break
        for name, due in list(repeat.items()):
            if name not in held or self.input_context() not in ('menu', 'text', 'copy', 'dev'):
                repeat.pop(name, None)
            elif now >= due:
                repeat[name] = now + MENU_REPEAT_INTERVAL
                key = self.key_router.key_of('pad:' + name)
                if key is not None:
                    self.deliver_key(key, True)

    def release_pad_source(self, source):
        key, last = self.key_router.release(source)
        if key in DIRECTION_CHORDS and last:
            self.release_direction_chord(key)
        elif key is not None and last:
            self.deliver_key(key, False)

    def release_all_pad_inputs(self):
        self.cancel_pad_restart()
        for source in self.key_router.pad_sources():
            self.release_pad_source(source)
        self.__dict__['pad_repeat'] = {}
