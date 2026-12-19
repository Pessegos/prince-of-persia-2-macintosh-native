# Controls, Remapping And Controllers

The Macintosh game reads fixed key combinations, including the numeric
keypad and two letter layouts. The port adds configurable keys and gamepads.

## Where

F1 > **Controls** (also Alt+K, from play or from any menu page). The page has
two tabs:

- **Keyboard**: a drawn keyboard with each action's keys lit in its colour,
  and a legend. Keys that are not on the drawing (some national keys) are
  named in the legend.
- **Controller**: a drawn controller in the connected pad's style (Xbox,
  PlayStation or Nintendo layout and symbols) with labelled callouts, the
  connected controller's name and a **Use controller** switch.

Both drawings are original pixel art made by code (`pop2/controls_art.py`)
at the native 510x384 size: each shape is lit from the upper left and
reduced to a few hard shades, in colours taken from the game's palace. The
controller has the proportions and layout of an Xbox Series controller: an
ivory shell with mauve shadows and dark brown outlines, frieze-blue sticks
with a rolled rim round a shallow dish, a crimson D-pad lit with the palace
tapestries' orange, dark face buttons with ivory letters, ivory View, Menu
and Share buttons and a tan guide coin (drawn pixel by pixel after the
user's sketch) quartered by the Xbox X. Sticks and D-pad sit exactly centred
in their dishes. A PlayStation pad is drawn as a DualSense in the same
materials: its own outline, the top bowing up a little, with long grips, a
dark mauve centre running round the sticks and down the inside of each
grip, a tall ivory touchpad with the frieze-blue light bar at its sides, a
speaker grille just below it, four separate crimson arrow keys, the Xbox's
dark face buttons with an ivory cross, circle, square and triangle, slim
ivory Create and Options buttons, a PS button shaped as the P-on-S mark
itself, in the guide coin's tan, and a Mic button as dark as the centre.
Grille, PS mark and Mic button share one centre line. The
Nintendo style still reuses the Xbox body with its own buttons. The keyboard is a full 1990s office keyboard
(keypad, lock lights, and on the Windows keys the Windows 98 flag without
its colours: four solid panes, the right pair a row lower so it waves, with
a trail of single pixels flying out of each row of panes, rising to the left
and fading into the key) in a
thick-bordered case, keys a pixel
apart, light letter keys and darker mauve modifiers, legends at the top left
of each key. Jump, Crouch, Sword and Time left take the Xbox colours of their
default buttons (A, B, X, Y). Nothing is traced from another game.

### The controller as it is held

While the Controller tab is shown, its drawing follows the real pad
(`ControlsPage.follow_pads`, `controls_art.pad_live`). The Xbox and the
DualSense drawings do all of it alike: on the DualSense its four arrow keys
light one by one, the touchpad lights whole while clicked, and Create,
Options, the PS button and Mic as the Xbox's View, Menu, guide and Share
(checked on pictures only: no DualSense was at hand).

- A pressed button lights in the colour of what it does in the game (the
  remap list's colours: Jump green, Crouch red, Sword blue, Time left yellow,
  Grab orange, Pause violet, Menu pink); one that does nothing in the game
  lights in the menus' gold, and the guide button white, as the real one
  lights. Its letter or icon turns dark on the lit dome. The D-pad's arms
  light one by one, all four in the Left/Right turquoise. The shoulders light
  in pairs by place, whatever they are bound to: both triggers in the menus'
  gold, both bumpers in the Grab orange. The DualSense's face buttons light in
  their own symbols' colours, whatever they do (cross blue, circle red, square
  pink, triangle green, a little greener than Move's turquoise); the actions'
  colours came from the Xbox's buttons.
- A pressed button only lights, in its own place: sunk into the pad by one
  pixel or two, it looked worse.
- A stick's cap leans in its well, up to four pixels (three each way on the
  diagonal), and lights when the stick is clicked. A small dead zone keeps a
  stick at rest upright, and a lean moves on only once the value is past the
  middle between two pixels by 0.2 more, so a stick held still never
  flickers.
- A trigger lights from the bumper up as far as it is pulled, every column of
  it reaching its top together.
- The held button's callout row (icon and label) and the way from its row to
  the button light in its colour: a little paler over the dark panel, deep
  and strong over the light shell (saturated, at 0.62 of full value), so it
  never passes for the dark line it replaces. Only that button's way lights:
  on the face diamond the line goes round to its own button (X over the top),
  and a bumper drawn below its trigger has a short line of its own from the
  bracket. On the bracket it lights the way from its line to its row and a
  tick round the row as long as a lone row's whole bracket (six pixels each
  way), so a button alone in its group lights its whole bracket.
- A trigger lights its way from the button out towards its label as far as it
  is pulled, and Move (left stick) and the right stick as far as the stick is
  pushed out of its dead zone; the right stick's click lights the whole way.
  Their icon and label light as strongly as that: the lit colour laid over the
  one at rest from nothing to full, in sixty-fourths like the line.
- The D-pad's icon lights only the arms held, as the big D-pad does, and
  Move's icon its stick and only the arrow on the side the stick leans to.

Pixels only, no blending but those rows fading in, like the rest of the
drawing. The pad at rest is the same picture as before, laid control by
control over the shell (`pad_shell`, `part_sprite`); every lit picture is
prepared in 3 ms steps
after the page opens (`ControlsPage.pad_warmup`), so a first press draws at
once. While the drawing is shown, the controller thread reads the pads every
2 ms and the window looks every 2 ms (8 and 16 at other times); a change is
drawn over the page shown, about 1.5-2.5 ms at 3440x1440. On this tab the
controller only moves about the page: the D-pad moves the highlight (but
does not change tabs), A presses, B goes back. Its other buttons, the stick
and the bumpers are only shown, so they can be tried; the keyboard and the
pointer keep all their meanings.

On Windows the drawn Num Lock, Caps Lock and Scroll Lock lights follow the real
keyboard while the page is open (read every 150 ms, so a change made outside
the game shows too); elsewhere Num Lock alone is drawn lit.

### The keyboard as it is held

The keyboard tab lights the keys held on the real keyboard, as the pad
lights its buttons: a key with an action in its action's colour, brighter
(`held_color`), and a key that does nothing in the menus' gold. The legend
row of a held key's action lights too: its swatch the same brighter colour
and its label the pad's label shade (`label_glow`). Only the held keys are
drawn again over the keyboard at rest. A held key also goes down,
as a mechanical key does: its top `KEY_TRAVEL` (1) pixel lower, its front
that much shorter and the well's shadow above it, its legend going down with
it. (On the pad, pressed buttons only light: sunk, they looked worse.)

Keys are followed from the window's own key events, so only while it has the
focus; losing it lets go of them all. Each is kept by its physical key (its
key code, and for Shift, Ctrl and Alt its side), so a letter released after
Shift changed its case, or the right Shift let go while the left is held,
lets go of the right key. A key is found on the drawing by the symbol it
types (a US layout's shifted symbols on their key, a layout's own symbols on
the US key in their place); on Windows a letter or digit not found by its
symbol is found by its virtual key code. A repeating key draws nothing new,
and the page is drawn once its keys' own work is done (`after_idle`): a
press or release is shown in about 2 ms at 3440x1440.

On Windows, Tk can report keypad digits and the decimal key as ordinary
characters. The port identifies them by virtual key codes 0x60–0x69 and
0x6E. With Num Lock off, the same keys send navigation codes (including
Clear for 5, Insert for 0 and Delete for decimal). Only the separate
navigation keys carry Tk's extended bit (0x40000). The drawing, assignment
screen and game use the same physical identity even if Num Lock changes
during a press. Text fields still receive the original character.

Tk tells the right Shift from the left only as
it is pressed, by asking Windows whether the right one is down (Tk bug
2945130): let go, the right Shift reads as `Shift_L`, and the left one pressed
while the right is held reads as `Shift_R`. So on Windows both Shifts are read
from the keyboard's own state with each Shift event (`shifts_down`); the
right Shift used to stay lit. And with both Shifts held, Windows sends no
release for the first one let go, only one release once both are (SDL works
round it the same way): while both are held they are read from the keyboard
itself every 2 ms (`check_shifts`), and the first let go goes out at once.
The gameplay router groups both Shifts only for the shared Windows
`VK_SHIFT` code (0x10). Independently reported left and right Shifts and
Num decimal each keep Grab active until the last source is released. A Shift
pressed in a menu, the intro or a text field never reaches the router, so its
release is matched to the side the window has down (`shift_release`). A right
Shift used to stay recorded there and kept Grab held in play.

AltGr, the right Alt of many layouts (the
Portuguese one among them), reaches the window as a left Ctrl and then the
right Alt, both with the very same time (Tk's event time is the message's).
That Ctrl is no key the player pressed, and it struck: as the left Ctrl is
handled, the right Alt still waits in the window's queue, so a peek at the
next key message (`altgr_follows`) tells it apart, and the key router
swallows it with its repeats and its release (`altgr_control`). So AltGr
neither strikes nor lights the Ctrl, as in the DOS version, where the right
Alt does nothing and the right Ctrl strikes; both Ctrls strike here. Should
the peek miss, the drawing still drops a left Ctrl pressed at the right
Alt's very time (`forget_altgr_control`). A left Ctrl really pressed, even an
instant before, keeps its own time and strikes. Checked by posting the pair
to a window of its own: the peek sees the right Alt behind the left Ctrl,
and nothing behind a left Ctrl alone or one followed by the left Alt.

Not told apart: Print Screen (Windows sends only its release, so it never
lights) and the keypad's Enter if Tk reports it as Return.

The controller's labels come in groups, one per control or cluster (the
shoulders, the face buttons, a stick with its movement and click): each
bound button gets a row with its small icon and action, on one 18-pixel grid
beside a bracket, and one line per group runs level from the bracket, then
straight up or down, stopping two clear pixels short of the control. The
face buttons' line meets a diamond drawn round all four. The icons are the
pad's own parts made small: round face buttons with their letters exactly
centred, a stick in its well, the cross in its dish, shoulder buttons with
centred names. Tests check that no line crosses another, the diamond or
another button, where each line stops, and that every drawn button has a
group.

**Change keys...** shows ten actions at a time. Use Up and Down, the D-pad,
the mouse wheel or the scrollbar to reach the rest. The list scrolls smoothly
using the Cutscene Viewer's spring and display timing. Dragging the scrollbar
moves the list directly and releasing it settles on the nearest row. Scrolling
past either end makes the rows bounce back without moving the selection.
The headings and the **Defaults** and **Back** buttons stay in place.

Each action has a **Main key** and up to two **Other keys**. Selecting
**Other keys** or moving the pointer over it reveals both slots. When both
are assigned, they stay visible. For example, Down, Num 2 and Num 5 can
each be edited independently. **Change buttons...** provides two slots per
action. Enter (or A) waits for the next key or button, Delete (or X) clears a
slot and Esc (or B) goes back. Page Up/Page Down (LB/RB) switch tabs. The
hints follow whichever device was used last.

- **F6** restores just the highlighted slot. At the keyboard's **Press...**
  prompt, click the restore button or press F6 to use the original key shown.
  An originally empty slot becomes empty again. Esc cancels the prompt.
- On the controller, highlight the slot and press **Y** (Xbox), **Triangle**
  (PlayStation) or **X** (Nintendo) to restore it. Once **Press...** appears,
  this button can be assigned like any other. Menu, Options or Plus cancels.
- **Defaults** restores the entire layout for the selected device.
- **Ctrl+Z** in the list undoes the last edit, including **Defaults**. Choosing
  or restoring a key already in use swaps it with the slot's previous key.
  One undo reverses both sides. The Controls page keeps up to 32 edits per
  device until it closes. The undo hint appears only while the current device
  has an edit to undo. Each change and undo is saved immediately.

Choices are kept in `preferences.json` beside the saves
(`keyboard_bindings`, `controller_bindings`, `controller_enabled`). A damaged
or hand-edited table is repaired on load: unknown actions, reserved keys and
duplicates are dropped.

## Actions

| Action | Default key | Default button | Original key the game receives |
| --- | --- | --- | --- |
| Left, Right | arrows, Num 4 and Num 6 | D-pad, left stick | Left, Right |
| Up / Jump | Up, Num 8 | D-pad/stick up | Up |
| Down / Crouch | Down, Num 2, Num 5 | B, D-pad/stick down | Down |
| Jump Forward | Unassigned | A | Up and the direction faced, with the exceptions below |
| Jump Left | Num 7 | Unassigned | Up and Left |
| Jump Right | Num 9 | Unassigned | Up and Right |
| Down Left | Num 1 | Keyboard only | Down and Left |
| Down Right | Num 3 | Keyboard only | Down and Right |
| Grab / Step | Shift, Num decimal | RB, RT | Shift |
| Sword / Strike | Ctrl, Num 0 | X | Ctrl |
| Show time left | Space | Y | Space |
| Pause | Esc (fixed) | View | Escape |
| Game menu | F1 (fixed) | Menu (fixed) | F1 |

Esc and F1 always keep their meaning. Highlighting either in **Change keys...**
shows “Fixed key. Use Other keys” in the footer. Move right to assign an
additional key for Pause or Game menu. The controller's Menu button is
also fixed and has a free second slot.
Function keys, Alt, Windows/Menu keys, lock keys and dead keys cannot be
chosen. On a controller the D-pad and left stick always move and the guide
(Xbox/PS) button stays with the system. Grab and Sword are different native
modifiers: with both held, Shift wins (4:3f08), so one key cannot both grab
and strike.

### Numeric keypad

The keypad works in play with Num Lock on or off. The number row stays
free. Num 1 and Num 3 send Down together with a direction, so the result
depends on the player's pose and surroundings. Holding the decimal key
with Num 4 or Num 6 gives the same careful step as Shift with an arrow.

On loading an older two-slot keyboard layout, the port adds the lower
diagonals and fills free slots for actions that kept their original primary
key. Custom keys take priority. For example, a player who already uses
Down and S for crouching gets Num 2 in the third slot. **Defaults** restores
the full keyboard table above. Cleared keys stay cleared after saving.
The keyboard overview lights Down Left and Down Right separately. Its
legend centres up to seven rows between the keyboard and the buttons.

### One-button jumps

The controller drawing labels Jump Forward as **Jump**. From a standstill,
A jumps in the direction the Prince faces. A direction
already held or pushed at the same time still steers the jump. During a
run A works like Up. The button also keeps Up's functions when the Prince
can climb a ledge or enter an open exit from rest, while hanging or falling,
with the sword drawn, and when the vertical controls are inverted. Grab
remains on RB and RT. To put the two directional jumps on LT and RT, assign
them under **Change buttons...**. RB still grabs after RT moves.

Num 7 and Num 9 choose a screen direction. If the Prince has to turn from
rest or while braking after a run, even a quick tap carries the direction
through to the jump. The same applies to a key or button assigned to Jump
Left or Jump Right. Separate arrow presses retain their usual release timing.
The router releases each arrow only when its last physical source lets go.

During the brake (sequence 13), the port gives the standing controller
both parts of a dedicated reverse jump together. At poses 50–52 the first
key alone can already trigger an action. Earlier taps wait for that gate.
If the player taps the stick and releases it before pressing A, a pending
turn takes priority over the old facing. A also sees a direction pressed
in the same controller snapshot, without holding that direction after
the stick is released.

The turn normally consumes Backward and clears Up. For a steered A or a
dedicated directional jump, the port restores the pair in the directional
bank when the turn starts. A jump pressed during the turn (sequence 5)
keeps its direction even on early release. This preserves the turn and
the next legal takeoff pose. Clearing input or changing sequence discards
the turn marker. Once the new run starts, the existing running rules apply.
Releasing the direction before run pose 7 can still select a brake there.

The letter alternatives W/E/R and U/I/O stay free by default. Choose them
under **Change keys...**. On loading a pre-jump layout the port adds the free
keypad shortcuts, including Num 8 if the old Up row is unchanged. An unchanged
A-only Up row moves to Jump Forward. Existing custom assignments take priority.
Once saved in the new layout, even cleared slots stay cleared.

The Macintosh evidence comes from static inspection of CODE 2. ReadKeyboard
at 55d2 calls 560e and then 5614. With only one keypad key held, the low
word of the long at key map offset 8 selects both axes independently.

| Routine | Mask | Keypad digits | Result |
| --- | --- | --- | --- |
| IsUpKeyPressed (56d2) | 0x001a | 7, 8, 9 | −1 at A5−3496 |
| IsDownKeyPressed (5756) | 0xb800 | 1, 2, 3, 5 | +1 at A5−3496 |
| IsLeftKeyPressed (57de) | 0x4802 | 1, 4, 7 | −1 at A5−3498 |
| IsRightKeyPressed (5866) | 0x2011 | 3, 6, 9 | +1 at A5−3498 |

The same long's 0x02000000 bit (decimal, 5692) selects Shift (−1 at
A5−3494), then 0x00000400 (Num 0, 56b0) selects Ctrl (−2) if Shift
was absent. The letter tests are gated by the cheat flag at A5−2824.
These masks establish the input sample.
Forward on A and the short-tap behavior through a turn are port choices.

## How it reaches the game

`pop2/input_routing.py` translates a chosen key into one or two original keys
*before* any existing handler sees it (`dev_key_press` is now the routing
wrapper; the previous body is `key_press_unrouted`). The pause, resume, retry,
Alt+R restore and menu-consumption rules therefore stay those of the
keyboard, and `window_keys_down` still holds original key names. Nothing in
`mac_input.py` or the GenCtrl banks changed.

- A router counts which physical sources hold each original key, so W and K
  for Up, or the D-pad and the stick, release Up only together.
- A release always follows the meaning its press had, even if a menu opened
  in between.
- During play, an original key the player moved elsewhere (say, Left after
  choosing A) is swallowed. Menus always keep arrows/Enter/Esc/Tab and only
  take the chosen Pause and Game menu keys. Text fields (save names, folder
  paths), Developer Tools and Alt shortcuts are never translated.
- While a slot listens, the chosen key stays inert until released, so its
  autorepeat cannot act on the page.

## Controllers

`pop2/gamepad.py` uses the SDL2 library pygame already ships, through
ctypes: a daemon thread initialises SDL's game-controller layer and polls it
every 8 ms (no SDL window and no SDL event loop; joystick events are
disabled so nothing queues). Hints keep the drivers polled: background input
allowed, RAWINPUT and Windows.Gaming.Input off (so Xbox pads use XInput),
positional Nintendo buttons. SDL normalises Xbox, PlayStation, Switch Pro and
many other pads to one layout named by position.

The displayed name normally comes from SDL. A generic **XInput Controller**
does not establish the manufacturer: `pop2/controller_identity.py` only
replaces it with an Xbox model name when a read-only Windows
`XInputGetCapabilitiesEx` query returns a recognised Microsoft hardware
vendor/product pair for that controller's exact `XInput#0`..`XInput#3` path.
Specific SDL names are preserved. Other vendors, unknown IDs, unavailable
queries and ambiguous paths keep the reported name. Driver software IDs
`02a1`/`02ff`, receiver IDs and the commonly emulated Xbox 360 ID `028e`
deliberately stay generic. Names are resolved afresh on each connection;
the Xbox button drawing alone never supplies the device's name.

This avoids SDL 2.28's XInput VID/PID guesses, which can substitute a
Microsoft Bluetooth identity or associate the wrong device when several
pads are connected. Sources: [SDL 2.28.4 XInput backend](https://github.com/libsdl-org/SDL/blob/release-2.28.4/src/joystick/windows/SDL_xinputjoystick.c),
[current SDL per-slot query](https://github.com/libsdl-org/SDL/blob/main/src/joystick/windows/SDL_xinputjoystick.c),
[extension ABI](https://github.com/libsdl-org/SDL/blob/main/src/core/windows/SDL_xinput.h),
[SDL product IDs](https://github.com/libsdl-org/SDL/blob/main/src/joystick/usb_ids.h)
and [original Xbox One IDs in Linux](https://github.com/torvalds/linux/blob/master/drivers/input/joystick/xpad.c).
Device-reported identity is not hardware authentication: a driver or device
that impersonates an exact supported Microsoft model cannot be distinguished
by this query. Ordinary third-party XInput compatibility is not a reason to
rename a pad Xbox. A genuine Xbox can still remain generic when Windows
exposes only a software identity.

The Tk thread reads the newest snapshot every 16 ms and turns edges into the
same original keys:

- Play: D-pad/stick are arrows, bound buttons their actions. Modifiers are
  delivered before directions pressed in the same poll, and released after
  them. The stick has hysteresis; up needs a firmer push (0.65) than sideways
  (0.5) so running does not jump by accident.
- During play, hold both stick buttons (**LS + RS** or **L3 + R3**) on
  one controller to restart the level just like **Alt+R**.
  A bar fills under **Restart level**. Release either button early to cancel.
  Pausing or losing focus also cancels the hold. A continuous hold restarts
  only once. Each stick click can still be assigned individually.
- Menus, copy protection and text fields: D-pad/stick navigate with repeat
  (0.35 s, then every 0.08 s), A is Enter, B is Esc, LB/RB are Page Up/Down,
  X clears a slot and Y restores it in the remapping list. On the controller
  overview only the D-pad, A and B act (see above).
- Intro/demo: face buttons skip like Space. Cutscene replay: A pauses, B stops.
- Input is ignored while the window is not in the foreground, and anything
  held across a focus change waits for a fresh press.
- Unplugging the last controller after it was used pauses play, like focus
  loss, and releases its holds. Connecting or disconnecting shows a short
  notice in the status strip.

Copy protection also accepts arrows and Enter (or the controller) to pick a
symbol, besides the original mouse.

Tests set `POP2_NO_GAMEPAD=1` (tests/__init__.py) so no test reads a real
controller. `python -m tools.gamepad_probe` lists connected controllers and
prints every input change with its meaning, without the game.

## Verified and not verified

Verified: unit and scene tests in `tests/test_controls.py`, including a
scripted run where chosen letters and a simulated controller produce exactly
the same per-tick trace as the arrows (movement, turn, step, crouch, pause
with a held key, time display). SDL initialises and polls on Windows in
this environment with no controller attached.

For the directional jumps, a rooftop comparison against Windows v0.7
(`38752c46`) used both facings, taps, held jumps, a jump queued during
a careful step, and a running jump. The arrow traces matched in 218
samples of room, row, X, pose, sequence and facing. Num 7 or 9 in the
facing direction and a simulated A reproduced the same traces. The separate
opposite-direction tests cover a turn through poses 45–50 into pose 16.
Across the eight brake poses and both facings, 224 sequences using the
arrows or controller Up with the stick matched Windows v0.7 in 4,032
samples of pose, sequence, facing and X. Pressing
Up and the opposite arrow at brake pose 49 and releasing at 50 can still
produce a vertical jump after the turn. The dedicated jump tests require
forward takeoff in the chosen direction at the same point.

The controller tests cover A with an opposite direction in the same poll,
while held and after release. From a leftward run, tapping right at brake
pose 53, releasing at 49 and tapping A at 50 used to produce two turns.
The test now requires one turn and a rightward jump through landing.
Another test distinguishes releasing the stick during a turn from releasing
it after the new run has reached pose 2.

Hidden Windows Tk tests with synthetic key messages checked all ten keypad
digits and decimal in both Num Lock forms, changes between press and
release, the separate navigation keys and the number row. Scene tests
compare movement, crouching, both lower diagonals, careful steps and
sword draws with their arrow and modifier equivalents in both facings.
A separate comparison of those inputs with Windows v0.7 matched all 324
rooftop samples, including taps, holds and Down queued during a step.
Physical keypad and controller timing remain untested in these checks.

Not yet verified on hardware: any real controller. Xbox-compatible pads use
XInput through SDL; PlayStation and Nintendo pads rely on SDL's HIDAPI
drivers and its mapping database. Their names and symbols come from SDL's
reported type and need checking by someone who owns one.

Controller-name regression tests in `tests/test_controller_identity.py`
cover mixed vendors in different XInput slots, unknown/software/emulated
IDs, preservation of specific names, query failure, Windows ABI bindings
and replacement of an Xbox by a third-party pad in the same slot, with
button input retained. The local Windows extension loaded successfully;
all four slots reported disconnected during the check, so an actual Xbox
friendly name has not yet been verified on hardware.
