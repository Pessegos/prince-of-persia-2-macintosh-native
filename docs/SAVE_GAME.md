# Checkpoint Saves

The Save/Load commands in F1, or Alt+S / Alt+O / Alt+L, open an in-game save browser,
not a native file picker.
Only existing `.pop2save` files in `~/Saved Games/PoP2 Macintosh Native` (or in
the `portable` folder beside the game, when the player made one) appear
in the library, newest first. Save mode adds a separate `New save` footer button,
beside `Overwrite`; no empty or action-only rows occupy the list. `New save`
is the primary action; overwriting the selected file still requires confirmation.
The list scrolls continuously using the wheel, scrollbar or keyboard, with a
critically damped, frame-rate-independent menu animation rather than discrete pages.
The animation targets 120 Hz, accounting for drawing time. Scrolling does not
advance gameplay, select another save or perform disk reads on hover.
Nothing is written merely by opening or navigating the browser.

New saves ask for a name in an integrated text field, with selection, keyboard
editing and clipboard support. Names are optional metadata in the version-two
format, not filenames: new files receive independent UUID names, so duplicate
display names and path separators cannot overwrite or escape another save.
The limit is 48 printable characters; blank names cannot be confirmed.
The pencil control renames a save without changing its progress or path.
Existing numbered slots and older named files remain visible and loadable.

The last successfully saved or loaded file is the current session's active save.
Opening either tab selects it and scrolls it fully into view, with keyboard focus
on its row. A subtle stripe and `Current` label distinguish it from another
selected or hovered entry. Switching tabs returns to it too. Browsing, renaming,
cancelled actions and failed writes/loads do not change the active file. Death,
level restart and level changes preserve it; New Game or deleting that file clears
it. The association is session-only and does not imply that a save was loaded
when starting the application. Missing files never mark an unrelated save current.

Each save also records the Cutscene Viewer's unlocked chapters. New Game resets
the collection and loading a save restores its own chapters. The viewer can
restore [The Mother's Warning](CUTSCENE_VIEWER.md#collection-and-existing-saves)
from a running story clock or an unlocked carpet. An older save without a
chapter list uses its validated level and story progress.
Newly viewed chapters remain in memory until the next Save.

Importing save support and testing progress-only slots does not load original
combat/AI resources. Fighter decoding and legacy RNG handling import those
dependencies only when needed. A subprocess regression test runs the complete
slot suite from a temporary copy with no imported game assets, matching CI.

Each entry shows its name, right-aligned `Level N` label and local save date; the detail
pane shows the complete name on up to two lines, an explicit `Resumes at level
start` / `Resumes at checkpoint` destination, banked life capacity and a full-colour
preview. Legacy files retain their legacy label until converted on a new save.
The preview is rendered from the same restored progress used by Load, showing
the level entry or activated checkpoint, not the Prince's position at Save.
For cavern entrances, only the isolated entry script advances until the door
has closed and the Prince is idle. Checkpoint previews remain immediate.
This does not change Load timing or advance live actors, hazards or audio.
It uses an isolated session/renderer and preserves the live world, actor
identity, input, audio and random state. A bounded in-memory cache avoids
rebuilding the same destination on redraw. Old point-of-save thumbnails are
ignored and their progress-based preview is reconstructed without rewriting
the file. New preview metadata explicitly records `preview_at_resume: true`
and `preview_version: 2`; older instant-entry previews are regenerated in memory.
`list_slots` keeps each save it has read while the file's time and size stay
the same, so opening the page does not parse every save and decode its preview
again. Opening the page straight from the game (Alt+S, Alt+O) draws only the
page, not the F1 menu first. The browser is drawn at the fitted window resolution: font glyphs and previews
are scaled directly from their sources, not from an enlarged 512x384 menu.
New previews retain all 510x365 scene pixels, without the HUD. Both old
224x160 and full-resolution PNG fields remain accepted by the file decoder.
Shift+F8 renders the browser and confirmations at the selected PNG scale;
ordinary F8 still exports only the clean game.
Bounded glyph, text, thumbnail and modal-background caches avoid repeated
rendering while editing names. Menu input does not redraw gameplay. Presentation
reuses the frozen game background, static menu regions and Tk image, uploading only changed pixels;
typing and scrolling restrict damage checks to the dialog or list respectively.
In the Load tab, double-click a save to resume it immediately. A single click
selects the save, and the Load game button still asks for confirmation.
Overwriting and deleting also ask for confirmation. Confirmations default to
Cancel. Successful saving stays in the browser. Loading
resumes play; Back preserves an existing user pause and returns to F1 when that
was the entry point. File errors remain inside the browser.

## Resume Rules

New version-two files record progress, not a live simulation snapshot:

- Without an activated checkpoint, loading restarts the level's normal entry.
- With a checkpoint, loading uses its native room/cell, saved facing and full
  checkpoint life, restoring the rebirth opponent/generator snapshot.
- Current X/Y, airborne motion, command queues, enemy combat timing, transient
  gates/projectiles, consumed potions and retained background pixels are not
  restored from the point where Save was pressed.
- A sword picked up after the level's entry is not kept by progress that
  resumes at the entry: as with Restart Level, it lies where it was found
  (level six has no checkpoint). Earlier saves that kept it are read the same
  way. A checkpoint keeps the sword in hand.
- Life capacity is banked at the checkpoint or level entry. In level three,
  upgrades collected during the replayed attempt are rolled back with its
  potions, using the same starting capacity as Restart Level.
- Copy-protection verification is retained. Audio/display/peaceful preferences
  remain local preferences, and held keys never become movement after loading.

This follows the recovered rebirth semantics, not the original save-file binary
format. CODE 2:132c-1386 chooses the rebirth bank or initial save header;
2:19ba-1a34 restores the LEVL checkpoint room/cell instead of current X/Y.
See [REBIRTH_RECOVERY.md](REBIRTH_RECOVERY.md) for bank and checkpoint limits.
The version-two decoder accepts level numbers 1 through 14.

### What a checkpoint keeps (2026-11-16)

A checkpoint keeps every room's actors and the level's mechanisms, so every
record they can hold must be savable. Two were not: level 12's genie
(`Jinnee`, kept by a checkpoint reached while he runs or stands frozen in
room 23) and level 14's palace figure's path record (`PathInfo`, opponent
+0x1c..+0x20). Either made every later save fail. Both are saved records now.

Level 14's magic (turns, shadow, body, fire) belongs to the Kid, not the
world: SetKidDefaults 2:5cf4 clears the turn count a5-0x5004 at 2:5e56 at
every level start and rebirth. A checkpoint no longer copies it, so a retry
and a loaded save both start with no turns. Before, a retry restored the
turns made before the checkpoint.

A record without a field added after its first saves takes that field's
default. Every new field must have one. `CavernState.jinnee` (43f1fe5), and
the temple's `rocks`, `trapdoors` and `flame` before it, had been required,
which refused every earlier cavern save of levels 3-14.
`tests/test_save_records.py` walks every record type a save can reach,
lists the fields typed `object` with the record each holds, and freezes the
fields without a default.

## Compatibility And Safety

Version-one native-port snapshot files remain readable. They are validated
using the existing decoder and then converted in memory to the new resume
rules. Loading does not rewrite them. New writes always use version two.

The optional version-two `campaign` field keeps the
[elapsed play timer](HALL_OF_FAME.md), deaths and restarts per level,
plus `loads`, `partial` and `assisted`. These values resume at the time
of saving even when the Prince returns to an earlier checkpoint. The
separate `story` field still holds the countdown. A save without
`campaign` starts a partial timer at zero. Only installing a loaded game
increments its load count. Browsing previews leaves it unchanged.

[Speedrun](HALL_OF_FAME.md#speedrun) keeps its timer switch, target and
filter in preferences. Practice holds the campaign in memory while save
and load are disabled. Leaving practice restores the suspended state,
including the active save selection. Practice times expire on quit.

A [Ghost recording](HALL_OF_FAME.md#local-files-and-limits) lives in a
separate `replays/<save filename>.p2r` next to the slot. To move a save
and keep recording the same run, also copy that file into the destination's
`replays` folder. A missing or incompatible recording leaves the save
and its elapsed time usable. The save format has no replay field.

**If you also play v0.8, use New save and keep the older file.** The
v0.8 loader rejects files containing the new field.

Saves remain outside the project, surviving a fresh download. Writes use an
fsynced temporary file and atomic replacement, preserving an existing save if
replacement fails. JSON has a 2 MiB cap, an original-level SHA-256 and strict
checkpoint/type validation. No pickle or executable deserialization is used.
Preview PNGs are size-bounded and are not used to reconstruct gameplay.

A candidate session and its art are prepared before replacing the live game.
Invalid loads leave the current session intact. Slot metadata and thumbnails
are read only when opening or updating the browser, never on pointer hover.

## Verification

`tests/test_save_slots.py` runs without original game files and covers resume
rules, checkpoint anchoring, names, previews, scroll bounds, selection, confirmations,
corrupt files and hover without disk access. `tests/test_save_game.py` covers the
legacy decoder and real game scenes, fresh cavern initialization, potion
rollback, repeated checkpoint retries, legacy conversion, in-game save/load/
delete, pause restoration and failed/cancelled writes. Scene tests compare the
preview pixels with the actual loaded destination across levels 1-3 and a
checkpoint, check isolation and exercise creation, rename, clipboard input,
old previews, menu-only scroll animation and active-save selection/visibility,
including failure, rename, deletion and New Game transitions. No README changes.
