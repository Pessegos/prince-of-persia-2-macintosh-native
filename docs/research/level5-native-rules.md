# Level Five: Native Rule Index

Research note, 2026-10-22, audited 2026-10-23, `claude/ai-research`.
Level five (LEVL 2004, cavern environment 3, skeleton opponents) is playable
from the level-four exit to the carpet ride into level six. Addresses are
original CODE `segment:offset`; one-based room numbers are native. This is a
rule index, not a claim of full native equivalence.

Labels: **[D]** direct reading; **[I]** inference; **[?]** not yet read.

## Audit checklist (2026-10-23)

Every site in the original CODE that compares the level number (LEVL
`+0x218a`) with 5 was listed by scanning the listings (39 sites, plus the
unmapped-region sites below). Each is accounted for:

| Site | Function | Status |
| --- | --- | --- |
| `2:6e38` | level start (S02_697E) | clears bridge state (S08_3BCE: a5-0x3130, 16 bytes at -0x312e); the port creates a fresh bridge per level load |
| `3:0262`, `3:30b0` | AddMid / DrawMidItem | room 10 layer-4 items take CUST shapes (falling planks); covered by the plank drawing, checked against native redraws |
| `3:0832` | Opponent1 | Prince frame 295 in room 3 draws the ridden carpet (SetupCarpet); implemented |
| `3:4b8a` | DrawOppMeter | **fixed 2026-10-23**: no meter for a skeleton in the bridge rooms (row != 0) |
| `4:04be` | InRange | implemented (no advance away from the bridge end) |
| `4:0a3a`, `4:0aec`, `4:0bdc` | EnGarde | implemented (engage/hold) |
| `4:1036`, `4:106c`, `4:10cc` | GenFight | implemented |
| `4:1128`, `4:11b8` | OpponentClose | implemented |
| `4:1676` | skeleton AutoCtrl | implemented (bridge guard 8:033c) |
| `4:2e68` | AnimChar -1 link | read; no reachable case (only SEQS 60 links to 57) |
| `4:31be` | SetKidDeathMethod | implemented (tension level 3) |
| `4:350e` | DecLifePts | implemented (bridge skeleton immune) |
| `4:3830` | Catch | implemented (+25 reach at tension >= 40) |
| `4:4814` | IsDeadPos | implemented (mode-10 carpet crash counts as dead) |
| `4:4c54` | StartFall | implemented (SEQS 198) |
| `5:2688` | MakeSpace | read: in room 3 an emptied cell gets foreground 0xc000. Only Sitting (8:13e8) uses it there, emptying the carpet's cell 23; not modelled because the ride ends the level or kills the Prince |
| `5:3846` | AddGateSound | implemented (BrgDoor 120) |
| `5:539c` | SpecialMusic | implemented (BrgFight 119 in rooms 7/10/12) |
| `6:09b4` | GenCtrl | implemented (carpet sit) |
| `6:19a0` | DoClimbUp | implemented (SEQS 236, sword lost) |
| `6:22be` | SwordCtrl turn | **fixed 2026-10-23**: an engaging bridge skeleton (8:02ae) does not turn to a Prince more than 15 pixels behind it; otherwise SEQS 60 |
| `6:2318`, `6:26c0` | SwordCtrl / DoTurn | implemented (no Prince turn in room 10 while breaking). DoTurn's room check (6:26b8) is only reached for char types 0/1, so opponents still turn |
| `6:451a` | CutAllOpponents | implemented |
| `6:4cd6`, `6:4d32` | CutChar | implemented (no cut below room 10; chasm to room 0) |
| `8:0190`, `8:01ae` | BridgeGetCharCol | implemented (rooms 7/12 continue room 10's columns) |
| `8:06e0` | plank wobble | **implemented 2026-10-23** (see below) |
| `8:0a5e`, `8:0baa` | ATMBrgFloor / TriggerBrgFloorMob | implemented |
| `8:2d78` | TriggerGateWithRevPlate | implemented |
| `8:3b9a` | Caverns frame hook | implemented (BridgeCheckBreak in rooms 10/7/12) |

Other level-dependent tables reviewed for level five: IsTimeForNIS
(`2:00e8`) has no level-five case; CheckPlayNIS selects scene 1 (NISCarpet,
`15:1630` through the NIS 1-6 dispatcher `15:07c8`) when leaving level five.

**Tension persistence (fixed 2026-10-23):** SetTensionLevel's globals
(a5-0x36a2/-0x36a0) are written only by `6:5022` and a debug dialog
(`2:4a5a`). RestartGame (`2:5b66`) reloads the level (LoadLevelMinimum
`3:585a`) and clears only the bridge (`2:6e38`), so tension built up by
fatal falls survives a restart; the next-level opcode -16 (`4:2f5a`) resets
it, except when leaving level six. The port now carries it across restarts.
The heads of levels six/seven also use it (`7:04ea`, `7:092a`), so it will
need to move out of the bridge state for those levels.

**Approximations and gaps that remain:**
- The carpet's red fade recolours only the carpet's own sprites, not
  other pixels of entries 45/46.
- NISCarpet's music cues: the scene starts without music, so the cue waits
  of its callbacks (97, 99) return at once, as 16:26d0 does without music.
  Whether the ride's FlyinRug song still plays natively is unmeasured.
- Unmeasured: the bridge-fight tempo against the original over a whole
  fight (only the individual rules were checked).

No blocking progression defect is known: the route from the level-four exit
through the bridge, room 7's gate and the carpet into level six works, and
the failure paths (chasm fall, carpet crash, saves with bridge state) are
covered by tests in `tests/test_bridge.py` and `tests/test_level5.py`.
Death and restart use the shared rebirth path. The 2026-10-24 retry regression
in `tests/test_level5_retry.py` covers the actual Alt+R checkpoint path,
including gate/button state and bridge damage. Checkpoint snapshots now
include cavern mechanisms; subsequent retries restore that baseline, not
the post-checkpoint changes. Bridge tension and the flip timer remain
persistent, while float time and queued impact/music events reset. New
progress saves retain the baseline; old saves still load and acquire one
after their fresh world has been initialized.

## Room 23 opening after the short jump (2026-12-12 to 2026-12-13, port experiment)

The supplied DOS recording shows an immediate frontal exchange after
the jump from the pull-up position. The Macintosh recording shows the
fighters crossing. The port reproduced the crossing. This experiment
borrows the DOS outcome without inferring the DOS implementation.

Macintosh AutoCtrl `4:16c0-16dc` calls `4:1b9c-1be0` at pose 182 of
SEQS 88. Changing facing moves the skeleton 16 pixels in its new
direction. In the port replay, the left turn takes the original heap
from X353 (LEVL X560) to X337. It finishes rising at X327 while the
Prince draws to X303. The facing-adjusted distance is 45, below the
minimum 61. The skeleton steps through the Prince.

Only at that heap on the bottom floor, when turning left while the
right-facing Prince rises from his crouch (SEQS 49), the skeleton
instead pivots at X355. It finishes at X345. Distance 63 gives the
close parry its two pixels of forward motion before reaching 61.
The normal strike, parry, recoil, turn and lava rules still apply.

The second trial lets this heap detect the right-facing Prince as his
supporting foot lands in column 4 (SEQS 17, poses 107 and 108). These
two grounded poses still carry animation state 5, which normally
prevents a wake until pose 109. The skeleton starts rising two updates
earlier, with all 14 poses intact. Its rise sound now coincides with
the landing and replaces the separate rattle before the rise. The
longer campaign jump lands in column 6 and keeps the original timing.

`tests.test_skeleton_lava.SkeletonLavaOpeningTests` replays from the
level entrance. Seed 2 puts the skeleton in lava after two hits, seed
7 produces a parry and counter with the same keys. With seed 15 the
skeleton now strikes first. Repeated attacks cost the Prince one point
at frame 102. Blocking on the same draw lets him counter at frame 106
unhurt. An already standing Prince still gets the Macintosh turn.
The recordings provide visual evidence only. No DOS code or Macintosh
CPU probe was used for this change.

## Lava Skeletons Stay Removed On Revisit (2026-10-25)

Room 23's skeleton could return after falling into its cell-27/28 lava pool.
GetLavaInfoHnd `8:3546-3548` sets the actor's special word (`a5-0x5022`) to 5
immediately [D]. UpdateOppInfo `6:30c4-30d4` routes this marker to
RemoveOppInfo `6:3462`, via `6:32d8-32e0`, instead of preserving a room record.
The port previously set only zero HP and phase `lava`, so InitOpps could reload
it as a recoverable heap. NPC lava entry now retains the original marker.
The NPC hazard pass `2:6638` calls CheckLavaBoil even for a zero-HP heap;
`8:3480-3488` rejects an already-consumed special5 actor, not zero HP [D].
The port now uses that marker instead of its old HP guard, so an already
collapsed skeleton at the lava surface sinks as well.
Terminal actors are also excluded from room transfer and removed before their
room records can be reloaded, including a previous side-bank actor already
physically owned by the destination. Living/collapsed skeleton rules remain.

`tools/probe_lava_removal.py` executes the original common marker writes and
UpdateOppInfo branch for 192 controlled skeleton room/facing/level cases
(levels 3-5), stopping on RemoveOppInfo entry; no supplied services. This
excludes lava contact/lookup, damage, animation and actual bank removal.
`tests/test_skeleton_lava.py` exercises the real room-23 pool entry from a
controlled final recoil position, both facings, immediate/delayed exit,
zero-HP collapse, three revisits, a mid-lava snapshot and fresh level restart. No save schema
or imported scenery changes are needed.

## Running Down Must Crouch, Not Descend (2026-10-25)

The room-2 reproduction requires the loose slab at cell 12 to have fallen,
as after climbing onto that platform. Running right from X180 (port space),
then pressing Down at run pose 4/X197, previously dispatched SEQS68 and
entered the lower floor through the platform. The common standing dispatcher
tested a backward ledge using the running pose's foot and aligned it for a
different animation. With the slab intact, that accidental descent was rejected,
which made the bug appear inconsistent.

The original running controller `6:124a-1262` chooses SEQS26 directly [D];
it never calls StairClimbing `6:0e8e` in this branch. The port now takes that
direct running route. Standing descent and the original initial brake when
horizontal input is released at supporting poses 7/11 (`6:11f2-1214`, SEQS13)
remain separate. This is a shared input correction, not a room exception.

`tools/probe_run_crouch.py` executes the actual running handler and
ClearControls `4:3e3a-3e4e` up to JumpSeq `6:0006` entry, inspecting its stack
argument: 4,224 cases across all 32 rooms of levels 3-5, both facings, poses
4-14 and forward held/released; 3,840 crouches and 384 initial brakes, zero
mismatches or supplied services. Inputs are already relative (no Backward or
Up). This excludes JumpSeq execution, standing descent and full FrameAdv.
Regressions cover every running pose in both directions, the exact room-2
slab/controller replay, and six other real floor/space joins across levels
3-5 where the old dispatcher could accept a descent.

## Initially Open Gate Drawing (2026-10-25)

DrawCaveGateMovable `8:1f92-1fb6` clamps the low foreground byte's
quarter-phase to 46 [D]. Thus phases 184, 200 and 237 draw at the same height.
The importer's old comparison with phase 184 missed already-open gates:
level five room 2 cell 15 and room 20 cell 0 (both start at 200). Their live
controllers and collisions changed while their drawing remained open.
Room 11 also displays part of room 20's gate. The importer now compares
against the closed endpoint for already-open gates, retaining each original
foreground value. The same distinct-endpoint check covers exits at phase 79.

All 22 cavern gates were audited (level 3: nine, level 4: five, level 5:
eight). Only those two level-five gates lacked bindings; regenerated metadata
adds three records in view rooms 2, 11 and 20, removing none. A bounded
original-drawer audit compared 29 visible gate records at eight phases
(232 cases), with no mismatches in back-piece commands or, for front-only
records, movable pixels below the deliberately retained top cap. It uses
the existing modeled QuickDraw services and shared sprite decoder, not an
independent verification of that decoder or of the entire frame loop.
The original resources are unchanged. Existing installations need refreshed
`caverns_level5.json`; no other scenery or rules change. Regression checks
cover both real buttons closing/reopening the gates, their drawing and body
clearance, and the complete 22-gate binding inventory.

## Carpet Chamber Audio (2026-10-24)

CUST room entry `8:0d50-0d58` requests `AddSong(0x72)`, RugRoom cue 114 [D].
The port selects it once on entering level five, native room 3, before the
carpet ride. The leave hook `8:0d5c` calls `8:14f0`, which stops specifically
cue 114 through PrinceResetSnd `5:5252` [D]. The MIDI ends at 29.7 seconds
and contains no loop controls. There is no per-frame request to repeat it.
Sitting `8:14ae` replaces it with 115/116; leaving must not stop that new
song. An earlier port patch wrongly restarted 114 after completion; the
room-visit latch now prevents this, including after other foreground songs.
Treating it as ambient for the host toggle remains a port policy: muting it
does not rearm the used entry request. Re-entry can request it again.
Covered by `tests/test_carpet_room_music.py`.

`tests/test_level5_traps.py` also checks both room-4 launchers and room 9's
right loose floor (cell 16) striking button 26. The latter emits debris
impact 26 and shooter launch 65 in the same update. The mixed-effects host
policy coalesces that pair to impact 26 without disabling the projectile or
the concurrent gate sound; it does not change the original single-channel
comparison mode. The reported room-4 right-launcher failure was not
reproduced by these tests.

## Entry and scenery

- **Entry:** SetKidDefaults `2:5e34` selects ordinary sequence 5 [D].
- **Scenery:** `tools/extract_caverns.py` exports `caverns_level5.json`,
  including room 10's rope bridge and room 3's custom chamber (CUST
  4050/4225), with room 3's bars (pass 11).

## Level-specific tiles

- **Room 10, row 1, columns 1-8:** tile 44, the bridge floor.
- **Room 3:** tile 18 at cell 23 and tile 27 at cell 6 [?].
- **Customized rooms:** 3 and 10 (foreground bits 0xc000).

## The bridge (CODE 8 "Caverns")

Implemented; see `docs/LEVEL4_RECOVERY.md` ("The rope bridge breaks") for
BridgeCheckBreak `8:002e-016c`, the plank mobs (`8:0c1a`, TriggerBrgFloorMob
`8:0ba2`, ATMBrgFloor `8:0976`, DrawObjBrgFloor `8:0b44`) and the native
check of the redraw at each collapse stage.

**Bridge skeleton AI (implemented, cross-checked with dmucli/pop2-port):**
`roof_fight_room` means level 5, rooms 7/10/12, row not 0.
- `8:02ae` engage (native-checked 2026-10-31, `tools/probe_bridge_engage.py`;
  the sides were swapped before): facing left, bridge column >= 8; facing
  right, column < 2, or the Prince behind room 7's open gate (`8:0424`: gate
  trob phase 0/2, Prince bridge column < 2), or an armed Prince less than
  204 pixels ahead in column <= 6 with tension level 2 and amount >= 20.
  SwordCtrl `6:22de` also asks it for the Prince (no automatic turn while
  he may press forward). An engaging
  skeleton advances (EnGarde `4:0a30-0a7e`, GenFight, OpponentClose
  `4:1128-1154`) and does not back off from a gap (`4:0fb8`).
- `8:04a2` near its end (column < 3 facing right, > 3 facing left): away
  from it the skeleton neither retreats nor advances (EnGarde `4:0ae2`,
  `4:0b0c`, `4:0bfc`; InRange `4:04de`; OpponentClose `4:11d4`) and no
  run is resumed in pursuit.
- `8:033c` bridge guard (from the skeleton AutoCtrl `4:1672-169c`, which
  then skips the death-counter collapse): turns back right (+10) when the
  Prince hides behind the open gate; a right-facing runner brakes (SEQS 101,
  armed, alert 2) at column 9 or a shut gate; with the Prince behind the
  gate it runs (SEQS 102); past column 9 it turns (SEQS 60).
- A direct skeleton kill in room 10 adds 5 at tension level 2.
  Entering room 10 after the break started clears the amount (`8:050e`).
  See [Bridge combat tension](#bridge-combat-tension) below.
- DecLifePts `4:34f2-352e`: a skeleton in the bridge rooms (row not 0) takes
  no damage; only the collapse defeats it (implemented).
- CutAllOpponents `6:4510-4540`: bridge-room opponents always follow the
  Prince across a cut (implemented).
- Note: the symbol file's "IsBrgGateOpen" at `8:033c` is the bridge guard;
  the actual gate test is `8:0458`.

**Plank wobble (implemented 2026-10-23):**
- `8:06d8`/RedrawBrgFloor `8:0878`: each bridge cell is a trob
  (TriggerBrgFloor `8:091c` at room entry). While a character's column ±1
  is marked (8:0534/MarkBridgeForCol `8:05cc`; both on the bridge mark all),
  a resting marked plank takes nibble Rnd(3) - 1 when Rnd(3) >= 2, and a
  wobbling plank rests on the next frame. The cell is drawn with CUST record
  3 + nibble (SHAP 4227/4228, bottom one/two pixels lower, checked against
  native redraws) and a character's Y on a floor pose (frame flag 0x40)
  moves -1/+1 (`8:068c-06be`). The port re-renders room 10 for each wobble
  (about 5 ms) and keeps no wobble variants cached. While room 10 is not
  shown the trobs stop; the port then clears the nibbles.
- (Implemented) BridgeCheckBreak's room-7 side effect (`8:020a-0236`): a
  Prince who still has his sword (a5-0x503c != -1) outside the bridge in
  room 7, column <= 5, with the gate trob in phase 0 or 2, triggers
  TriggerGateWithRevPlate(7, 13).
- (Implemented) DoClimbUp `6:19aa-19c4`: the first climb out of a hang in
  room 10 uses SEQS 236 (poses 319-322 let the sword fall, sound 14) and sets
  a5-0x503c to -1, so Ctrl draws nothing (GenCtrl `6:0c70`). A sword hit
  writes 1 again (`6:53f8-5406`) and rebirth restores 0 (`2:5e66`, the level
  sword type a5-0x500a is still 1). Level 6 starts without a sword
  (`3:6202-6216`).
- (Implemented) StartFall `4:4c4a-4ca4`: in room 10 a Prince holding the
  direction behind him turns back with SEQS 198 (bypassing the pose table).
- (Implemented) Tension level 3: SetKidDeathMethod(3) `4:31b4-31d6` while
  room 10 is on screen adds 5; from 20 an armed right-facing fall uses SEQS
  198, from 40 a left-facing catch reaches 25 pixels further
  (`4:382c-3880`).
- (Implemented) CutChar `6:4d5a-4d66` moves the Prince to room 0: no floor
  of room 11 can stop his fall below the chasm.
- (Implemented) TriggerGateWithRevPlate `8:2d66-2d96`: a bridge skeleton
  (row != 0) cannot open a fully shut reversible gate.

**Rules elsewhere that depend on the bridge state [D]:**
- Prince turn `6:26d2` and voluntary turn `6:2322-2330`: no turn in level 5,
  room 10, while a5-0x3130 > 0.
- AnimChar `-1` link `4:2e64-2ea0`: in level 5, rooms 10/7/12, a char in row
  != 0 linking to 57 from a selected sequence other than 60, in column 9,
  links to 86 instead. Not implemented: only SEQS 60 links to 57, always
  selected by JumpSeq, so no reachable case was found.
- OpponentClose `4:1672-169c`: in level 5, rooms 10/7/12, with the char's row
  word nonzero, wake uses S08_033C (IsBrgGateOpen) instead of the proximity
  test.
- (Implemented) GenFight `4:102c-1054` and similar EnGarde sites: level 5,
  rooms 10/7/12, skip the run-after-the-Prince start.

### Bridge combat tension

Corrected 2026-12-13. The port used to count every skeleton hit in
room 10. In CheckStab, DecLifePts (`6:540c`) sends a surviving Prince
to the wound reaction at `6:541e`. A fatal hit over a gap starts the
fall at `6:5484` (SEQS 81). Both paths bypass the death routine
(`6:5562`). A direct kill calls it at `6:5474` or, for the special
fatal sequences, `6:5264`. Its type-4 entry at `6:5752-5772` checks
level 5 and the displayed room 10 before calling SetTensionLevel(2, 5)
at `6:5022`. Fall assistance still uses the separate death method 3.

Compared original `6:51f2` with `CombatEncounter.resolve_contacts`
using the `NativeRuinsPrinceStab` harness on LEVL 2004 (kind 3, level 5,
opponent set 2). Supplied room 10, row 1, Prince facing right at port
X 150/190/230/270/310/350, skeleton 60 pixels ahead facing left, poses
158/154 with checked SEQS cursors, 1–4 life points, tension pairs
(0, 0), (2, 15), (3, 20), (3, 40), and intact or missing planks 3–7.
All 192 cases agreed on life after queued damage, reaction sequence
and both tension words. Only the 32 direct kills changed tension.
The 144 wounds and 16 falls preserved it.

Another 40 cases agreed at X 230 with intact or missing planks and
the middle two tension pairs. Eight used a left-facing Prince with
1 or 2 life points and the skeleton 80 pixels behind him, including
four wounds (SEQS 94). The other 32 supplied the first poses of SEQS
10/14/16/28 facing right with 1 or 3 life points. All 32 went directly
to SEQS 85 and updated tension, even over missing planks.

The native run supplied the actor records, Kid frame handles and SEQS
availability. The harness recorded AddSound and skipped AnimChar,
supplying the first pose for SEQS 85. No random draws occurred.
The comparison starts after native contact selection and ends before
further fall physics. Full fight timing remains unmeasured.
The regression in `tests/test_bridge.py` exercises SEQS 74, 85 and 81.

## The finale: carpet and ceiling bars (room 3) [D, partly read]

Room 3 is customized (CUST 4050). Its tile 27 at cell 6 is the ceiling's
cave bars and tile 18 at cell 23 belongs to the flying carpet:
- **Bars (implemented):** RedrawCell `3:1d24-1d2e` adds back pass 11 for a
  loaded CUST room; the export now runs it, which only adds room 3's bars
  (levels 3 and 4 stay byte-identical, room 10 unchanged). DrawCaveBars
  `8:15c0` draws CUST record (foreground & 7) + 1 (SHAP 4051, 4052, 4053,
  4064: closed to open); native redraws of phases 1-3 only change that
  SHAP, so the bars are a pressure-drawing record. Room 3's plate (cell 8,
  link 17) triggers them: TriggerCaveBars `8:1672-16d0` opens fully closed
  bars and closes fully open ones on a fresh press; `8:1508-1576` moves one
  phase per update with sound 282 (opening from 0) or 284 (closing from 3).
  IsCaveBarsOpen `8:157a` tests phase >= 3.
- **Carpet (implemented, `pop2/carpet.py`):**
  - GenCtrl at frame 109 (`6:06b4` -> `6:099a`, check `6:09b4-09fe`): in
    level 5 room 3, a crouching Prince whose stored cell or the cell to its
    left is tile 18, outside selected sequences 17/20, sits down (`8:14ae`):
    JumpSeq 128, X 425 (+30 facing right; port 218/248), song 115 with the
    bars open, else 116.
  - SEQS 128: frame 296 four times, then frame 295 rising (-6 moves, 361
    pixels in all), -16 (next level), then SEQS 199 (frame 295 forever).
  - Leaving (implemented 2026-10-24): the end song is added only at the
    stairs' frame 224 (6:0fea-0ff2, AddSong(GetEndSong) 5:4b40), so the
    carpet's -16 adds none; FrameAdv (2:6134-6168) then ends the level as
    soon as the Prince's sound (a5-0x439a, except 272/17/192) has finished.
    For levels five and nine 2:61ce-61ea skips ResetSoundItem (16:2200):
    FlyinRug (115, started when he sat down) plays on into the carpet scene
    (NIS 1), whose cue operations (16:26d0) wait for its markers a (6.86 s)
    and c (36.57 s). The port starts the scene with the song's elapsed time
    and keeps the song when level six loads after the scene (the same
    skipped reset; the music stopped when the Prince's lives appeared).
  - QoL in the carpet scene (port exception, like the title clouds): the
    Mac fades block and freeze the animation; here a fade-in no longer
    blocks the drawing steps after it (palette, sound and cue steps still
    wait for it) and a fade-out starts its own duration (0.42 s) early over
    the fixed waits before it, so the clouds keep moving, as in the DOS
    version. Screens may start up to 0.84 s earlier; the cue markers
    re-anchor them to the music.
    Before, the port added end song 32 and waited about 7 s on the empty
    room, then reset the music.
  - The scene's Prince colours: SetKidPalette 3:5f1c -> PoPSetPalette
    3:508a(25000 + kind, 16) -> RemapCTBL 17:6a78 renumbers Kid CTBL entries
    (stored 1-16) to 16-31; the port had placed them at 17-32.
  - Sitting `8:13a8` (GenCtrl at frame 295, `6:0722`): the first call
    starts the carpet counter. Later, below Y 100 with the bars not open it
    crashes: Y 39, mode 10 (hidden), JumpSeq 129 (-> 199), sound 117. The
    next frames apply DecLifePts(100) and death method 9; IsDeadPos
    (`4:4814-4842`) counts a dead mode-10 Prince in room 3 as a dead pose.
  - Drawing: DrawCarpet `8:0e48` paints the unused carpet (SHAP 25312) at
    X 149, bottom 363; SetupCarpet `8:12b6` paints the ridden carpet at the
    Prince's X/Y plus a5-0x3104 offsets (-30 facing right), shape 25303 +
    a5-0x311a[frame]. Frame `8:11e4`: counter mod 9, then counter mod 6 + 3;
    after a crash min(counter + 8, 10) (SHAP 25318, the underside).
    DrawObjCarpet `8:11a4` counts each drawn frame.
  - **Palette:** CheckCarpetImg `8:0d30` is room 3's CUST enter hook (kind
    0, table a5-0x4c2e; the leave hook `8:0d5c` restores CTBL 3500 and 750).
    It loads CTBL 25303 at entries 32-46 and CTBL 3501 at 64-183, so the
    whole room uses 3501. Entries 16-31 hold the cavern Prince palette (Kid
    CTBL 25003) one bank up. An emulator capture of the room and the unused
    carpet matches pixel for pixel (mean difference below 1 outside the
    Prince). After a crash, DrawObjCarpet `8:10ba-11a2` fades entries 46 and
    45 towards dark red (0x7272, 0x4bc2; green and blue to 0) in seven steps
    (counter 5-11) with ComputeBloodRGB `8:0df6` (implemented 2026-10-23).
  - **Left column:** GetCells' neighbour cache (`5:0bbc-0be2`) marks the left
    room's last column 0xc000 in a CUST room (except rows 1-2 of CUST kind
    0x1f), so its pillar pieces are not drawn; the export harness now does
    the same (this removed the dark patch at the top left of room 3).
  - After the ride the port plays the cavern end song (32), shows the
    carpet scene (below) and loads level six.

## Cutscene 1: NISCarpet (implemented 2026-10-23)

CheckPlayNIS(5, 6) selects scene 1; the NIS dispatcher `15:07c8` runs
NISCarpet `15:1630`. It opens Caverns.rsrc, Ruins.rsrc and TNIS1-3.rsrc
(A5 file records -0x4712, -0x470c, -0x26ce, -0x26c8, -0x26c2), which take
precedence over NIS.rsrc while open. `tools/extract_intro.py` runs it under
Unicorn like the other scenes, tracking those opens and closes (17:3260,
17:322e) and emitting their SHAP/CTBL/ANI/SCRP as id + 100000 * n. New
helpers: 17:6dd6 (PaintRect in a palette index), 17:4fe4 (CopyBits),
15:0c98 (a SHAP of an open file), SetKidPalette 3:5f1c (Kid CTBL 25004 at
entry 16), and PlayTheAnimation flags 0x0c/0x1c: flag 16 places the
animation at its ANI bounds, `$1a` fills them first, and flag 8 saves the
background and restores it under the previous frame's layers (16:121c,
16:1378-13bc). Callbacks TransFunc1 `15:19c2` (show the screen, wait for
cue 97, fade in) and TransFunc3 `15:1a44` (cue 99) are recovered per frame.
The scene: the carpet over the sea, through the clouds and down to the
ruins' cliff, where level six starts. It needs a reimport (`carpet.json`,
TNIS1-3.rsrc).

## Rules found in unmapped listing regions [D, not implemented]

The `.asm` listings leave some real code unmapped (e.g. CODE 5 `4198-4681`,
ATMGate). Disassembled with capstone:
- ATMGate `5:4396-43bc` (implemented): in level 5, room 7's gate undoes
  its waiting step (phases 0/1 at position >= 184), so once open it never
  starts closing by itself.
- AddGateSound `5:3828-388e` (implemented): a slam (sound 20) of room 7's
  gate adds BrgDoor (120) unless it plays or the Prince is in room 7 left of
  column 3.
- CutChar `6:4cd2-4d0c` (implemented): falling out of room 10's bottom does
  not cut to room 11; the Prince dies (DecLifePts(100)).
- `6:5752-5772` (implemented): a direct skeleton kill in level 5 room 10
  calls SetTensionLevel(2, 5).
- ATMExit `5:15a4-168d`: as the exit finishes opening (position 79) it calls
  ResetSoundItem(0) before sound 18, except in level 13 room 4.
