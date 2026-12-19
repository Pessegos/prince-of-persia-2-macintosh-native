# Level 14: Inventory

Status: 2026-11-11. The level-13 completion path through NIS 3, all 11 static rooms, entry
placement and saving are integrated. The final battle and ending are not.

The two playtest blockers of 2026-11-11 (NIS 5 on the room-2 outside
landing, and the freeze after the room-4 sword draw) are fixed; see
[the 2026-11-14 section](#room-2-window-gate-and-armed-reset-2026-11-14).
[The Claude handoff](final-level-claude-handoff.md) also records the
manual's shadow/fireball rules and the optional room-3 potion recovery route.

The player's complete Macintosh run is now indexed in
[the video reference](final-level-video-reference.md). It confirms the copy
sequence, separate blue form/body, projectile victory, bedroom aftermath,
final epilogue and Hall of Fame. The final epilogue is NIS 11 (15:3c76);
the existing `ending.json` is the level-1 voyage and must not be reused for it.
The bounded final completion caller now has 12 original CPU checks with
PlayNIS and HallOfFameDialog supplied. The port now plays NIS 11 from the
original coordinator, then the Hall of Fame takes the remaining minutes and
the introduction restarts (see "NIS 11 and the Hall of Fame" below).
Names in the inventory below come from preserved symbols.

## The level

`LEVL` 2013: level 14, environment 6, 11 rooms, 18,890 bytes. The only tiles seen
in the rooms' lower rows are 0, 1, 10, 20 and 40. Rooms 7 and 8 take the wall
rules already noted in `opponent-barriers.md`, and rooms 1 and 2 are named in
`gate-barrier-distances.md`. `GetUndefineCellId`'s environment 6 branch is already
ported.

`Final.rsrc` holds 66 SHAP, 9 CUST (4000-4250), 4 CTBL (3500-3503), PIEC and
SHPL 3500. `tools/extract_assets.py` now exports its rooms as
`final_level14.json` during import.

## What the level depends on

Windows carries mode 13 over from level 13. SEQS -18 clears the selected
ID. The [live System 7 handoff](flame-campaign-visual-replay.md#joins-and-results)
also shows the native level initializer reset the working mode at
2:5e82 before saving the Kid at 2:5ec2. IsShadowImbued 4:2590 is true
for mode 13, or in environment 6 with life above 2. SetupOpponent draws
through 3:0852 there, using Kid CTBL 2001 at palette base 48 for the
imbued case. See the [altar notes](temple-altar.md).

The shadow's flame (3:0884 for type 1 in environment 6, then SetupShadowFlame
4:2630) asks the same IsShadowImbued. No SEQS the shadow runs resets mode 13
(the port's run keeps it through LeaveBody, SEQS 2 and running), so a Prince
who brought the temple's flame keeps a burning shadow at 2 life or less.
`Final.player_flame` followed the life test alone until 2026-11-16; both now
use `final_magic.shadow_imbued` (`tests.test_final_magic`). The cast's own
gate (9:2674, life above 2) and the weak palette at the fire's end
(9:2838-2850) test life only, and stay as they were.

The shadow's colours also follow its life. Every life change goes through the
delta at Kid +0x22 (DecLifePts 4:34f2), which ChangeMeters 2:54d6 applies;
for a saved type-1 record in environment 6 it first calls 4:210a: life above
2 falling to 2 or less loads CTBL 2000, unless the saved SEQS is the cast
(242, whose fire's end 9:2838 and 4:20b0 set it); life of 2 or less rising
above 2 loads CTBL 2001. Mode 13 plays no part there. The port had no such
call, so a flask drunk after a miss left the weak colours (while the flame
came back), and a shadow drained to 2 kept the glow. `Final.change_meters`
applies `final_magic.meter_palette` once a tick to the life the previous tick
left. The body's drain goes the same way: 6:0b5a sends a body (type 0,
index other than the Kid's 10) in a pose that is not lying (4:47a0) to
6:0bcc, which saves it to its active slot (SaveChar 4:4a46, slots of 0x3e
bytes at a5-0x5208), reloads the shadow from the saved record (4:4b02),
takes DecLifePts(1) from it (capacity -1 when that returns 0), saves the
shadow back to a5-0x50d2 and only then reloads the body (LoadShad 4:4ac0)
for its own DecLifePts(1). The saved record is the shadow's when
ChangeMeters runs, so a drain across 2 loads CTBL 2000 too.

### LeaveBody, rejoining and CutToKidRoom, read against the port (2026-11-16)

- LeaveBody 4:2206: AddCharX(25) when the cell behind is empty (4:3a48 ->
  3:4eb2), else AddCharX(-25) when the cell in front is (GetCellsInFront
  4:39fc); the Kid is copied to the saved record; a new opp-info record
  (GetOppInfoIdx 6:3642, at the room bank's count, which goes up by one)
  takes the cell, X, facing, life (+0x12), capacity (+0x1a) and 10 at
  +0x18; the Char becomes that index, type 0, draw mode 0x10, SEQS 71, one
  AnimChar, SaveChar, then the Kid is reloaded; 4:2052 makes him type 1,
  draw mode 0x30, SEQS 2 (sound 260, song 290). The port keeps the body as
  `FinalMagic.body` rather than in the room bank (an exception noted under
  the relocation's call sites); the shift and the shadow's record match.
- Rejoining 4:25ce (from 6:0b5a: a lying body, the shadow type 1 with +0x18
  clear, |4:24b2| <= 2): only when the opponent slot's type is 0 (the
  body); the body is loaded and removed (RemoveChar 4:48f8), the shadow
  reloaded and made type 0, draw mode 0, +0x18 = 1, SEQS 231. The Prince
  keeps the shadow's own life and X, as `Final.rejoin_body` does; the
  body's drained life is never read.
- CutToKidRoom 4:2338 (a dead shadow): the body's record becomes the Kid
  (index 10, draw mode 0) with the dead shadow's life, capacity and delta
  (a5-0x50b4/-50b2/-50b0), as `Final.shadow_died` copies the body's state
  and keeps the player's life.
- AllOtherJaffarsShimmerAway 9:090e: for each slot of the opponent's room
  bank, LoadShad; type 6, index other than the opponent's, pose 15 ->
  SEQS 240, SaveChar; the Kid record is restored. `final_tower.shimmer_others`.
- 9:19fa: column 17, X 1132, row -3 (Y -254), the facing of path position
  0 (a5-0x2a02), +0x22 of its opp-info record cleared, SEQS 2, one AnimChar,
  UpdateOppInfo 6:30b0. `Combat._transfer_final_jaffar`.

These are short straight-line routines read against the port, not CPU
probes.

## CODE 9, by the symbols

| Group | Routines | Lines |
| --- | --- | --- |
| Opponents | FinlCheckDeadOpp 9:00e2, FinlCheckGenOpp 9:0202, FinlGenerateOpp 9:02a6, FinlWatchOpps 9:0654 | 545 |
| Jaffar's path | JaffarSetToNextPos 9:09ca, SetToPrevPos, GoToPos and GoToPos0-3, HoneInOnExactPos, UpdateOppInfo 9:185a, ShadowInRange 9:1954 | 1,340 |
| The end | AllOtherJaffarsShimmerAway 9:090e | 56 |
| Scenery | AnimFinlSpider, AnimFinlCrystal, TriggerFinlCrystal, AnimFinlGargoyle, TriggerFinlGargoyle and their Draw routines | 560 |
| Fireballs | ATMFireball 9:23a8, DrawObjFireball, GetFireballImg | 175 |
| Environment hooks | 9:24ee (from FrameAdv 2:6654, the actors' check), 9:2674 (barrier for type 1), 9:27a0 (AutoCtrl's type table) | 215 |

FinlWatchOpps calls five CODE 2 routines, palette and song routines and
4:2442, so it looks like the battle's controller and the ending.

## Milestone order

1. Export rooms and connect NIS 3 to the native entry. Done for static
   scenery and placement; the mode-13 palette still needs visual comparison.
2. Read FinlCheckGenOpp and FinlGenerateOpp and spawn Jaffar's copies.
   The initial room-3 records are integrated below; the path is still open.
3. Recover the path (9:09ca-14b6), which is the largest part, then the
   final victory and ending.

Scenery can go in any order. The crystals and gargoyles have Trigger routines, so
plates or events reach them.

## First integration findings (2026-11-10)

- `SetKidDefaults` 2:5d10 copies LEVL 2013's native start room 1 into
  a5-0x5040. At 2:5e10-5e32, native level 14 with that start room selects
  SEQS 2 and overrides X to native 498 (port X 291). Other level-14 start
  rooms fall through to SEQS 5 at 2:5e34. `LevelDefinition` now models
  those entry values. `Temple.finish_exit` now follows NIS 3 into this entry
  when the imported scenery is available. It keeps mode 13 and max life.
- The environment-6 tile drawer table at a5-0x4aea has entries for tiles
  0, 1, 10, 20, 31, 40, 41 and 42. The nonzero level-14 entries route to
  CODE 9 (or CODE 3 for tile 10). The existing export harness draws all 11
  real rooms from the preserved code and Final.rsrc. Room 1 also calls
  CODE 9:1a4c from DrawCustomRoomImgs 3:2324. That routine fills the whole
  drawing rect with palette index 64 through PoPFillRect 17:6dd6, with
  SaveCurrentWorld and RestoreOriginalWorld around it. The exporter records
  that fill directly; the local result is a blue sky behind the tower.
- The importer stores the Final resource and export together. Existing
  imports need reimporting for a portable installation; a local
  `final_level14.json` can also be generated from the preserved Macintosh
  image. Without it, NIS 3 still ends safely at the level-13 complete state.
  Development navigation lists level 14 only when its rooms are available.
- An isolated real-resource export produced the 32 room slots (11 linked
  rooms), with the room-1 fill recorded once. All 11 linked rooms rendered
  in the port, and a hidden scene entered level 14, stayed alive for 25
  updates and preserved mode 13. A save/read round trip kept level, room,
  mode and X. Focused tests cover the original entry header, import file set,
  NIS callback, static renderer, handoff and save path.
- The CODE 9 enemy controller, final scenery animation, room palette changes,
  flame's full presentation, victory, credits/ending and a native full-frame
  comparison remain open. The native drawing harness supplies only the
  specified rectangle fill endpoint; it is not an independent pixel check.

### Tower arrival statue (2026-11-21)

The two supplied recordings show the gold horse in the final shot. At the
first frame with the life meter, it disappears in the port and stays on the
tower in the Macintosh recording. The room renderer now places the imported
statue in the first playable room's front plane and includes it in the actor
occlusion mask, using the same path as the level-ten arrival statue.

GetHorsePtInPlane `3:45a0-45e8`, called by the drawing-list builder at
`3:23f0-2414`, selects the point at `a5-0x4aee`. A bounded original-code call
with the original LEVL 2013 header `(6, 5, 14)`, native room 1, plane 1, and
`a5-0x5000=-1` returned top-left `(141,78)`. Switching to plane 0, room 2, or
setting `a5-0x5000=0` independently returned null. The probe supplied the
level record and those arguments/globals and stopped at the helper's return.
`DrawHorse` `3:468a-46d2` files masked Prince SHAP 25360, unmirrored, and
palette selection `3:10a6-10c0` loads Prince CTBL 25363 at entry 1.

### Tower playback follow-up (2026-11-21)

The overlap check now includes the entire statue. The supplied Macintosh
capture keeps the parapet in front of the rear hooves at the gameplay handoff.
The first room draws its existing front piece over the statue and includes both
in the actor mask. The test compares all statue pixels, including those covered
by the parapet, with the last replayed shot and checks entry and re-entry.

All 1,471 Macintosh frames and 1,591 port frames were decoded in presentation
order. Monitoring the statue region found the white flash at capture times
23.387–23.470 s in the Macintosh video and no matching white frame in the port
recording. This reproduces in the current portable player. `TransFunc11`
`15:75e2-7642` emits gold, white, and gold palette operations. In the flattened
program they affect inks 1–14 while the displayed horse still uses inks 32–46.
An isolated execution of original `runScript` `16:08ee-0ada` with ANI/SCRP
25023 and LEVL 2012 header `(2,22,13)` returns horse shapes 359, 358, 357 on
calls 40–42 and statue shape 360 on call 48, each with interval 6. The probe
steps one script interval per call with a supplied animation object and
resource handle, no-op HLock/HUnlock, and event sinks for sound and notify.
It excludes PlayTheAnimation's event loop, frame batching and QuickDraw.
The read-time fix retains the existing palettes and presents the white then
gold operations on the second and third frames that display the statue. The
rendered RGB regression samples a statue pixel in all three frames. This is
an alignment within the portable player, with no change to animation or audio
waits. Native frame-counter scheduling, fades and audio timing remain unverified.

Using the first reveal's blue-channel threshold as the zero point in each
recording, the rider's first visible movement occurs at 3.349/3.333 s
(Macintosh/port). The first and second fades cross the same darkening threshold
at 7.515/7.500 s and 17.749/17.799 s. The life meter appears at 23.832/23.683 s.
These are sampled capture times and do not establish native script deadlines.

### Doorway and flight clipping (2026-11-21)

The supplied recordings show the horse emerging from the doorway on Macintosh
while the port draws it over the stone at the left. The reported vertical streak
also reproduces in the port's second shot. Its animation draws outside the sky
erase rectangle, leaving cloud or horse indices in column 509 as they move.

The animation calls at `15:7302` and `15:73f6` use TowerNIS ANI 25021 and
25022. The original resource bounds (top, left, bottom, right) are
`(36,26,225,511)` and `(81,0,246,509)`. `PlayTheAnimation` `16:118c-11b6`
intersects those bounds with the game rectangle and installs the result on
the drawing port. In the portable player, the two animation spans now enforce
those clips on shape writes. The second clip's exclusive right edge matches
its existing erase rectangle, and the paint outside both clips remains intact.
This applies at read time to existing imports and both playback entry points.

The rendered regression checks that the first rider pose touches the opening
without covering its left edge. The flight check visits each displayed pose
and verifies that column 509 keeps the sky index. The old player changed that
column on 66 poses. A playback comparison at the Macintosh tick rate found
451 earlier frames with changes and 331 identical displayed frames in the
final shot. The portable player kept the same sound events and finish time.
These checks use imported resources and do not execute QuickDraw or compare
the native event loop or audio timing.

The user then pointed out that the Macintosh recording itself shows the last
column of sky between the rider and the border. For the port, extend only the
middle shot's animation clip, sky clear and matching display copy from the
exclusive right edge 509 to 510. This deliberately lets the horse and clouds
reach the last visible column and clears their pixels as soon as they leave.
The regression builds an independent one-column composite of the current
sprites over fresh sky and checks it against every displayed pose. It rejects
the original fixed strip and a wider clip without a wider erase. Comparing
all 1,426 ticks of portable playback changed only column 509 in the sky
animation area, on 294 ticks, with the same sound events and deadlines.

### Resting pose and moving fades (2026-11-21)

At the user's request, the dismounted Prince takes the same resting pose as
the first playable frame. The last shot's standing Horse SHAP 25314 becomes
Kid SHAP 25016, the level-14 entry action 15 from SEQS 2. Gameplay's mirrored
18-by-79 shape at X277, Y148 fits in the earlier drawing rectangle. The tilt
in the forearms disappears at the handoff because both sides use the same
shape, palette and anchor. An offscreen campaign transition compares the
rendered Prince and parapet at the last cutscene and first gameplay frames.

The two 25-tick `fade_both` darkenings and the middle shot's 25-tick reveal
use the carpet scene's overlapping animation and palette timing. The opening
reveal still shows the empty balcony before song 25009's cue. The existing
cue holds the entrance until the music reaches it. The picture comparison
finds five animation states within each of the three fades between shots.
Overlap shortens the whole scene by 75 ticks (about 1.25 s); it retains the
fades' durations and the individual animation intervals. The scene's music
and final input handoff were checked through the portable player, with no
new native audiovisual comparison.

## Jaffar generation block (2026-11-10)

The preserved `LEVL` 2013 is environment 6, opponent set 0, with an empty
opponent bank at native room 3 (`+0x2326`). `FinlWatchOpps` 9:0654 calls
9:0874, which checks the current native room is 3 and the environment is 6,
then supplies that bank's count to `FinlCheckGenOpp` 9:0202. The room-3 count
at `+0x2326` is increased by the record constructor 9:03c8. Source inputs
at a5-0x51e0 and a5-0x51fa are the **first active opponent's** selected
sequence and row (+0x28 and +0x0e from a5-0x5208); a5-0x50c4 is the
Prince's row. They must not be read as Prince sequence/facing.

- At count 0, row 1 is chosen if the Prince is on row 2; otherwise row 2.
  At count 1, selected `SEQS 238` blocks another birth. Otherwise row 2 is
  chosen when the first opponent is on row 1, row 1 otherwise. A match
  between that row and the Prince's row blocks birth. Next, `Rnd(20) == 0`
  admits it: `Rnd` is inclusive, so this is **1/21**. Count 2 stops
  further births.
- The column is 4 on row 1 and 2 on row 2, plus 4 when `Rnd(1)` is
  nonzero. The constructor 9:03c8 increments the room-3 count, calls
  `GetOppInfoIdx(3, old_count)` 6:3642 and writes cell `FirstInRow(row) +
  column` (14/18 or 22/26), native X a5-0x4b88[column] (411/615 or
  309/513), facing right below column 5, skill 5 and life `Rnd(2) + 3`
  (3-5), then starts `SEQS 238`. (This bullet was corrected on
  2026-11-15; an earlier reading swapped row and column and described
  cells 21-82 as path rows.) When the first palette-bank slot is empty,
  9:042a-043e and 6:40f6 assign variant 3; Guard.rsrc CTBL 752 gives
  Jaffar's red and white outfit. Its frame 233 resolves to SHAP 782. The
  port stores these as marked type-2 room-3 opponents and persists them
  through room visits and saves.
- Despite its preserved name, `FinlGenerateOpp` 9:02a6 is called from
  `DrawBFItem` 3:2cc8-2d16. It scans 38-byte background/foreground item
  records and chooses which entries to draw (including `0x1025..0x1028`,
  `0x1051..0x1058` and `0x6310`). It does **not** allocate the Jaffar
  opponent records. Its moving scenery remains a separate block.

`python -m tools.probe_final_jaffar_generation` executed 216 combinations
of count, first-opponent sequence/row, Prince row and supplied random results
against the original CODE 9:0202, with no differences. The probe supplies
only `Rnd` 17:6e06 and 9:03c8 as a record-constructor endpoint; it verifies
the call arguments but excludes the native constructor's writes, resource
loading, sound and drawing. The original LEVL and Guard SHAP/FRAM/CTBL are
checked separately by `tests.test_final_jaffars`. Port tests also reject an
immediate second birth during `SEQS 238`, a third birth, loss on room exit
and loss on save. They do not establish full frame cadence or pixel parity.

**Superseded (2026-11-15):** the "column" and "row" in this block are
swapped. See "The room-3 copies and their flasks" below: the copies stand on
rows 1/2 of room 3 and are ordinary guards; there are no path rows 4-8.

## Level-14 handoff and developer warp follow-up (2026-11-10)

The level-13 completion fallback was reachable when an older installation had
not imported `tower.json`, `TowerNIS.rsrc`, `Final.rsrc` and
`final_level14.json`. The launcher's required-file check now requests reimport
before play, and checks the final scenery header, room set and pressure-plate
schema. If files disappear during play, the exit names the missing level-14
files instead of reporting level 13 as the end. No Macintosh behavior is
inferred from this installation guard.

The level-14 F3 menu listed all linked rooms, but its generic room-entry branch
required solid tile 1 in the rightmost column. Rooms 2, 6, 8 and 10 have usable
floor elsewhere. Final-level warps now use the existing room-entry search and
reject room 9, which has no standing tile in its LEVL room data. A hidden Tk
regression runs NIS 3 from level 13 to level 14 and another chooses level 14
through the developer menu, then enters these sparse rooms and advances frames.
The source worktree's imported assets pass the installation check. This does
not establish which build or import the player used for the reported freeze;
the external Mini vMac launcher seen running during investigation is not this
port.

Focused shared-desktop verification: `python -m unittest -q tests.test_run_game
tests.test_temple_arrival tests.test_development_menu tests.test_final_jaffars
tests.test_opponent_generation` passed 151 tests. Dependency, Ruff, recovery
catalogue and `git diff --check` checks passed. Full discovery was interrupted
without a result after memory rose to about 15 GB in the shared desktop; the
focused result does not imply full-suite success. The next bounded gameplay
task remains the Jaffar position path and subsequent battle controller.

## F3 level-selection freeze follow-up (2026-11-10)

The reported freeze occurs on selecting level 14 in the developer map, before
pressing Go. A clean `build_development_map(LEVL 2013)` raised
`IndexError: FRAM action 148 is out of range`: the preview read raw room-11
`SEQS 197` (action 297), and room-6 `SEQS 2` (action 15), from zero-cursor
opponent records and tried to draw them with Guard FRAM 750. The live room-entry
path restores those records through `GuardRoomRecord.restore`, selecting
`SEQS 77` (action 166) for a living zero-cursor guard. The preview now applies
that same restoration for environment 6 before drawing its static actors.
This fixes a port preview path; it does not recover new CODE 9 battle behavior.

A regression checks all six original static records in rooms 6, 10 and 11,
their restored pose, the 11-room map, and the actual level-13 to level-14
dropdown click followed by menu redraw. The old preview path fails before
completing that redraw. The separate background map warmup can now build the
same level, so both cached and uncached menu selection work.

Focused shared-desktop run: `python -m unittest -q tests.test_development_map
tests.test_development_menu tests.test_temple_arrival tests.test_final_jaffars
tests.test_run_game` passed 160 tests. A cold temporary cache warmup wrote
`level-14.zip` and read back all 11 rooms. Dependencies, Ruff, recovery
catalogue and diff checks passed. Full discovery was not repeated after the
previous memory-limited run; physical desktop tests remained excluded.

## Level-13 completion and final-map layout (2026-11-11)

The previously tested NIS 3 handoff began by calling `Temple.finish_exit`
directly. Actual level-13 completion emits `SEQS -16`, but
`ScenePrototype.advance_level_events` did not create a `LevelExit` for 13;
`level_complete` then stopped scheduling with no NIS 3 callback. The dispatch
now includes 13. `GetEndSong` 5:4e0c-4e3e selects song 187 (`LvTemple`) for
environment 2, so the temple exit waits for that song before calling
`Temple.finish_exit` and playing NIS 3. A hidden-scene regression starts at
the real `-16` event, sees song 187 and the flight, and reaches native room 1
of level 14 with mode 13. Audio hardware timing remains unprobed.

The initial F3 map placed room 1 right of room 11 and room 2 above room 1.
The player corrected that reading: room 1 is above room 2, which is above
room 4; room 11 is a cutscene setting and is omitted from the F3 room picker.
This is a presentation exception. Original LEVL 2013 still links native room
1 down to 2, 1 up to 3 and 11 down to 4; live links and entry are unchanged.

The player supplied labelled Macintosh screenshots for rooms 3/9, 4, 5, 6,
7 and 8/10. These show the two shared views and the scenery's intended colours;
they do not establish the puzzle or opponent triggers. The original export has
no own CUST draw commands for room 9 and only a foreground SHAP 3001 for room
10. Their F3/live static scenery now uses the room-3 and room-8 backdrops,
respectively, with room 10's extra item. This is a screenshot-backed retained
view, not a native frame trace of the redraw sequence.

## Visual correction and cutscene routing (2026-11-11)

The port had applied Final CTBL 3500 to every room. In the preserved CODE 9,
9:1a90-1a9c loads CTBL 3501 at palette entry 64; 9:1d84-1d92 loads CTBL
3502 there; 9:00c6-00d2 loads CTBL 3503. The player's original screenshots
and a four-table render grid of the imported Macintosh shapes independently
identify 3501 for the tree/chess rooms 3-5 and 9, and 3502 for crystals/palace
rooms 6-8 and 10. The room-11 cutscene backdrop uses 3503. Room 1-2 retain
3500. A static renderer regression checks pixels from the tree, chess,
crystals and palace, plus the retained backdrops for 9 and 10. This fixes the
large colour mismatch; moving scenery, actors and cutscene animation still
need native-frame comparison.

The initial spell route has a concrete code gate: `FinlWatchOpps` 9:0654
calls 9:0760, whose 9:0764-0784 branch tests the current room word
a5-0x50bc in the saved Prince record for native room 2, a right-side drawing bound at a5-0x3566 no
greater than 486 (computed at 4:5d5a-5d6a),
and the saved Prince animation state a5-0x50c2 different from 4, then calls PlayNIS(5)
through 9:071a. The rest of 9:071a-075e resets the Prince through 9:05d2;
9:05fc-0622 chooses native room 4, row 1 and column 5. The CODE 15
dispatcher 15:07c8 maps NIS 5 to 15:0880, which opens `Happy.rsrc` from the
original A5 file record at -0x26b0. Despite that file name, its ANI callback
is `TransFuncJaffarMagic` 15:09fa. NIS 4 opens `Title.rsrc` and NIS 6 opens
`ThroneNIS.rsrc`; neither is this room-2 spell. The exact sprite/clip rectangle
that satisfies this spatial gate and a native end-to-end transition still need
tracing.
`GenCtrl` 6:0780-07a0 has a separate environment-6 branch that calls
9:0062; that routine puts the character in native room 11, at column 6,
row 2 and SEQS 71. The branch depends on the original actor state, and the
following death presentation needs a native execution trace. Thus room 11
remains an original resource and script destination, but is not a walkable
choice in the F3 overview. The player's account of an initial and a death
variant is consistent with these separate gates; their complete sequence
and the Jaffar laughter are still to be verified.

The player's proposed room-6 clone riddle and a Jaffar who appears only in
room 8/10 after that riddle remain hypotheses. CODE 9's path/state machine,
opponent visuals, transitions, full fight, animations and ending are open.
The preserved LEVL opponent banks give a useful boundary: native room 6 has
four raw-kind-3 records (actor type 6), native room 8 has none, room 10 has one
raw-kind-0 guard (actor type 2), and room 11 has one raw-kind-3 scripted actor.
The room-6 figures are Jaffar's false Princes, as the player clarified; they
use the Kid frame bank with CTBL 25008, distinct from the real Prince's
environment palette 25006. Their bank and initial sequence are now recovered
below; their riddle and controller remain open. Different LEVL tile and
opponent records show that the
shared views 3/9 and 8/10 are distinct logical rooms despite their repeated
backdrops. Room 10's one static record does not by itself establish when
Jaffar is revealed or how the room-6 riddle is solved.

The duplicated views should retain their separate room IDs. In original LEVL
2013, native room 3 links right to 9, up to 4 and down to 1; room 9 links left
to 3 and up to 5. Room 3 has standing tiles in its bottom row, while room 9's
three rows contain only a kind-20 column at the left edge and empty cells
elsewhere. Room 8 links left to 7 and up to 10; room 10 links down to 8. Room
8 has bottom-row platforms; room 10's two lower tile rows are empty and it
has one static opponent record where room 8 has none. Their shared backdrops
are a drawing reuse, not duplicate collision/transition states. A map overview
may group them visually, but teleport and simulation must still address each
room separately.

The first actor-art audit treated all set-0 records as type 2 and therefore
followed the wrong `LoadFrame` jump-table entry. A first presentation patch
substituted Kid pose 166 with the real Prince's red palette. The subsequent
native trace below corrects both assumptions: raw kind 3 is preserved before
the actor-table lookup, and actor 6 uses Kid pose 15 with the false-Prince
palette at initial room entry.

## Jaffar spell resource recovery (2026-11-11)

`tools.extract_intro.recover_final_spell` executes the preserved CODE 15
coordinator 15:0880 with the `Happy.rsrc` file-open endpoint supplied, then
executes `TransFuncJaffarMagic` 15:09fa for the 79 original SCRP animation
frames. It expands the ANI/SCRP sequence to 766 portable draw, timing, fade,
brightness and sound operations. The native coordinator selects CTBL 31001
at palette entry 70 and stores it for the callback fade; the isolated callback
probe's uninitialized palette pointer is replaced by that selected CTBL.
`extract_assets` now imports `Happy.rsrc` and writes `final_spell.json` and
its audio during the user's normal resource import. The original-resource
regression checks the expanded operation count, palette fade, sound IDs
31030/31031, and that `IntroAssets` decodes every referenced SHAP. The probe
supplies CODE 16 animation playback, Resource Manager open/close, shape
decoding and sound endpoints; it does not prove Macintosh pixel or
audio-device parity. The separate `pop2.hfs` check generated the scene JSON
and three sound files in a temporary folder. This checks import against the
preserved disk without writing its source resources.

## Room-2 spell gameplay gate (2026-11-11)

`tools.probe_final_spell_gate` executed 27 combinations of saved Prince room,
right sprite bound and saved animation state against original CODE 9:0760,
agreeing at the inclusive 486 threshold. It supplies only the saved-to-current
Prince record copy 4:4b02 and the full PlayNIS/reset continuation 9:071a; those endpoints are
excluded from the admission claim. `Final.frame_start` now snapshots the
pre-control Prince room/bound/animation for the next environment phase, so a
room-1-to-2 crossing first enters room 2 and plays the NIS on the following
frame. The port uses its decoded Prince sprite right edge for the native
`GetCharEdges` 4:5cbc bound; that equivalence is a geometry inference, not a
native frame comparison. The exit places the Prince in port room index 3
(native room 4), row 1, initial X 277 (native 484), and selects SEQS 55;
its first animation frame advances to X 283/action 207. A hidden scene test
plays the complete imported scene and checks room, sequence, mode and retained
life. The launcher now requires `Happy.rsrc` and `final_spell.json`, so an old
installation asks for a resource reimport before level-14 play.

The native reset services called by 9:071a-075e have not been executed as an
end-to-end CPU trace. The port keeps existing life/capacity and sequence mode
through the scene and uses its room placement helper to reset controls. These
state choices need comparison with a Macintosh capture. Next: compare
original and port scene frames and trace the final actor sprite bank. The room-11
death variant, copy puzzle, complete fight and ending remain separate work.

The original CODE 9 gate probe passed 27/27 cases. The hidden scene and import
tests passed 142/142; frame-phase, save, combat and generation tests passed
175/175. Dependency, Ruff, catalogue and diff checks passed. Shared-desktop
full discovery was attempted but stopped without a test verdict after memory
rose above 10 GB and free RAM fell near 2 GB, matching the earlier runaway
Tk-heavy run. Exclusive-desktop tests were not run while the user's desktop
remained in use. The focused tests are passes; the interrupted discovery is
not counted as a pass.

## Room-6 copy appearance (2026-11-11)

The player's Macintosh room-6 capture places four false-Prince figures at
the four saved opponent positions in native LEVL 2013: cells 25, 3, 7 and 14
with native X 509, 407, 611 and 458. All four have raw kind 3 at record +0x18.
`InitOpps` 6:2bca-2bfe preserves raw kinds 1/3/9/10 instead of replacing them
with the level's set 0; the original DATA table at a5-0x5280 maps index 3 to
actor type 6. At zero cursor, 6:2d64-2d88 selects `SEQS 2` for this type,
except that the room-11 record keeps `SEQS 197`. Their first Kid poses are
15 and 297 respectively. The room-10 raw-kind-0 actor follows the ordinary
type-2 branch and starts `SEQS 77`/pose 166.

`LoadFrame` 4:2a8e's actor-6 jump entry goes to 4:2ad6, loading FRAM and AFRM
through the Kid handles at a5-0x3472 and -0x3476. Pose indices are direct;
the type-2 `pose - 149` remap does not apply. `InitOpps` calls 6:3972;
its actor-6 branch 6:3986-39a0 loads `Kid CTBL 25008` at palette 32,
giving the false Princes their magenta shirts and purple turbans. Room setup
9:1da2-1daa selects the same table. The real Prince remains on CTBL 25006.

`tools.probe_final_clone_frames` executes the original selector, zero-cursor
sequence branch, frame/attachment copy and palette calls for all six static
records in rooms 6/10/11. All six agree. It supplies CheckLoadedOppSet,
room-11 sound, palette and Rnd endpoints, plus resident resource handles and pose
inputs. It compares raw FRAM/AFRM bytes, without the port's frame decoder.
Resource loading, AnimChar, full room entry, AI and combat are excluded.

The port preserves actor type 6 through room-record restore and snapshots,
and uses the Kid frames and false-Prince palette in gameplay and F3. Existing
snapshots without the newly added visual marker remain loadable. A snapshot
from the earlier visual-only patch migrates its marked type-2 copy to type 6.
These scripted copies currently advance their animation without ordinary
guard AI or terrain control; the CODE 9 riddle/path controller, later actions,
combat and room-11 death presentation remain to be integrated. The original
room-10 guard is not treated as one of the room-6 copies. The native actor-6
palette service also randomizes room-6 facing with `Rnd(1) - 1` at
6:39a2-39c8. The port currently retains the record's facing; recover the
controller and its random-state cadence before adding this draw.

The next bounded controller trace is now identified: `AutoCtrl`
6:4eb6-4f02 dispatches actor 6 through 6:4efe to 9:08e8, which selects
9:1526 in the final room 6 and 9:16fe elsewhere. The fatal-hit branch at
6:56a6-56ae calls `AllOtherJaffarsShimmerAway` 9:090e for an actor-6 target;
that routine selects SEQS 240 for other idle type-6 figures. Recover its
saved-Prince pose/distance gates, bank removal and animation timing before
connecting the riddle. This does not yet establish a room-10 reveal trigger.

Validation: six native selector/frame-bank cases and 249 focused port tests
passed. Full discovery ran all 4,101 discovered cases in separate module
processes to avoid the earlier Tk memory accumulation: 4,090 passed, 10 skipped,
and one failed. The failure is the existing
`test_cave_ambience.MenuTests.test_every_row_stays_inside_the_panel`
(row bottom 371 exceeds panel bottom 357), reproduced unchanged on published
main 7c5e98c. Exclusive-desktop tests remained skipped in shared mode.
Dependency, Ruff, recovery catalogue and diff checks passed. The reviewed
hidden gameplay image shows a red player and four purple false Princes.

## Room-2 audio freeze repair (2026-11-11)

The player's room-1 descent and room-2 teleport both reproduced an exception
in the real animation loop when audio was enabled: `AudioEngine.play_intro`
could not find cue `scene-0-31030`. The local installation had the scene JSON
and WAVs but lacked all three final-spell registrations in `audio/manifest.json`.
The Tk callback raised before it could schedule another animation tick, leaving
the game stopped. The earlier silent hidden-scene test did not exercise this.

The local audio registrations and files were rebuilt from the preserved disk
in a temporary directory, then only those three entries were merged into each
worktree's ignored manifest. `run_game.missing_assets` now checks the audio
of the final spell, tower, throne and temple programs along with other story
scenes, so an incomplete installation requests reimport before gameplay.
An installation regression rejects the precise missing-manifest case. A hidden
full animation-loop test with the real AudioEngine and supplied playback checks
both the downward room crossing and teleport, completes NIS 5 and reaches native
room 4. A separate real mixer check with SDL's dummy audio device also completed.
No live player window, shared save/settings or original resource was changed.

Focused shared-desktop checks: 185 tests passed across temple arrival,
developer map/menu, level ending, music transition and installation. Dependency,
Ruff, recovery catalogue and diff checks passed. Full discovery was not repeated
because the prior shared-desktop run grew to about 15 GB without finishing.

## Room-2 window gate and armed reset (2026-11-14)

Both reported blockers reproduced with real keys from the native entry in a
hidden scene: step to the roof edge, turn, climb down and drop.

- **Early spell.** `GetCharEdges` 4:5cbc stores a5-0x3566 at 4:5d5a-5d6a
  as left + width, where left already includes `X + 0xcf`: the edge is in
  working X (drawing X + 207) and exclusive. `Final.frame_start` passed the
  port's inclusive drawing column instead, so 486 admitted every room-2
  position. The landing on the outer sill now gives native edge 534 and
  plays no scene; the first step left reaches 481 and plays NIS 5 on the
  next frame, with the Prince hidden in the window as in the video at
  00:44-00:44.5. The edge comes from the existing collision bounds, which
  add 4:5e6e's sword extension.
- **Freeze in room 4.** After NIS 5 the reset 9:05d2 selects SEQS 55
  (9:05e2), sets a5-0x503c = 1 (sword drawn, 9:05ec) and calls
  `AddSound(14)` (9:05f6). The port selected SEQS 55 without the sword flag.
  SEQS 55 ends in the en-garde hold (pose 171), which only the armed
  controls leave, so no key did anything. `finish_spell` now sets the flag
  and queues sound 14. Advance, sheathe and run respond afterwards.

Also read but not changed: 9:05d6 sets the Kid draw mode a5-0x5020 to 16;
9:064a clears the Up-held catch flag a5-0x3480; 9:0758 writes -1 to
a5-0x5000. The port already draws the Prince with CTBL 25006 in level 14,
which matches the red Prince of the video after the spell.

`tests.test_final_spell_flow` now plays that real-key route with an
`AudioEngine` over mocked playback. It checks the landing and the window
step, the NIS 5 audio, room 4, and then advance, sheathe and run. Two direct
regressions cover the native edge and the armed reset. The previous code
fails all three (three failures, no errors). A separate run with SDL's dummy
audio device and the real mixer completed the same route with no Tk
callback exception. The route keys are supplied; they are not the video's
recorded input.

## Room-6 false-Prince controller (2026-11-14)

`pop2/final_tower.py` translates 9:1526, the AutoCtrl branch for type-6
figures in native room 6, and `CombatEncounter` now runs it for actor
type 6 in environment 6 instead of the generic scripted advance.

- **Shimmer of the last figure.** 9:1568-1594 counts the room bank (less
  one when the Prince is the shadow, type 1). With one figure left, a
  selected sequence other than 240 and the saved Prince alive
  (a5-0x50b6 < 0), it selects SEQS 240: nine idle frames, sound 270, then
  SEQS 196. Selection returns at 9:1594. A figure already in SEQS 240
  reaches the pose tests on later frames and can still strike.
- **Strike.** In pose 15 the figure strikes only when the Prince is alive,
  not in SEQS 44/6, type 0, in an exposed pose (FRAM +8 flag 0x40 or poses
  191-205) and not in animation state 3/4. With CharDistance 4:49ee:
  same facing 24 < d-15 < 71; behind it (d < 0) 24 < -15-d < 71 with a
  turn; facing a landing Prince (pose 145) 24 < d-15 < 78. The strike
  moves 15 px (AddCharX 4:2bae), draws the sword and selects SEQS 75.
- **After the strike.** Pose 171 sheathes (sword off, SEQS 92); pose 52
  after the Prince's death laughs (SEQS 197, sound 261); pose 109 rises
  (SEQS 49).
- **Fatal hits.** CheckStab 6:52b8-52ca deals 100 points when either side
  is type 6. The kill routine 6:5562 gives a type-6 victim SEQS 196
  (sound 260, poses 301-305, then `-17` removal). When a type-6 figure
  kills the Prince, 6:56a6 calls `AllOtherJaffarsShimmerAway` 9:090e:
  every other idle figure of the bank selects SEQS 240. The death method
  table at 6:570e gives 17 for a type-6 killer.
- **Transfer.** `RemoveChar` 4:48f8 removes a figure; in room 6 with
  SEQS 240 and the Prince alive it calls 9:19fa, which sets column 17,
  X 1132, row -3, path index 0 and SEQS 2. In the port the figure enters
  native room 8 at native X 622 (1132 - 510), row 0, facing left, marked
  `final_path` for the path controller.

The path controller that then drives this figure is described in the next
section. The room-6 random facing draw 6:39a2 is ported (2026-11-15): every
entry into native room 6 runs CheckSideRoomsForVisibleOpps 6:2b7e (PrepCut
2:5394, after KeepTime), whose 6:3972 call draws `Rnd(1) - 1` for each
actor-6 record in bank order. As of 2026-11-29, the port sets up the
crystal waits before those facing draws in `Combat.enter_room`.

`tests.test_final_tower` covers the decision windows without the scene,
then in a hidden level-14 scene: three hits dissolve three figures and the
last shimmers into room 8; a figure that kills the Prince stays while the
others shimmer; a crouching Prince ahead of a figure is struck and the
figure laughs. The earlier port played SEQS 2 without control, so these
scene checks fail on it. No native CPU probe of 9:1526 is claimed yet.

## Palace path controller (2026-11-14)

`pop2/final_path.py` translates 9:16fe and its helpers for the figure that
9:19fa moved to native room 8. The figure keeps actor type 6 and the Kid's
frames. It runs the Kid's own control routines, so it climbs, hangs, drops
and run-jumps like the Prince.

- **Decision (9:16fe).** The opponent record holds +0x1c mode (1 fleeing,
  2 closing in), +0x1e target position and +0x20 last position reached;
  all three are zero in LEVL. Against the ordinary Prince (type 0): if his
  armed word (+0x1a, -0x507a; corrected 2026-11-16, it is not ALIVE) is 1,
  a drawn sword, and the figure is within 91 px (and not in poses 207-210
  or 158), the Kid takes SEQS 241 with AddSong 264 and armed becomes -1:
  the sword is taken. Otherwise, on the figure's row while a5-0x5004 >= 4
  (his turn count, 4:1fb2), it flees if his life is above 2 or he is in
  SEQS 242. Otherwise it closes in only if armed is -1 (no sword). Against the shadow (type 1) it
  flees while his life is above 2 or he casts, and closes in otherwise.
  SEQS 230 in mode 12 (burnt) increments a5-0x4f92.
- **Positions.** DATA a5-0x2a06 gives four 22-byte entries (global column,
  row, facing, arrival X1..X2 in the target room's coordinates, then the
  ShadowInRange 9:1954 zones). In order: upper right of room 8, lower
  right of room 8, lower left of room 7, upper left of room 7. Fleeing
  (9:0b28) moves away from the side where the Prince stands. Closing in
  (9:0a42) moves the other way. On arrival with the Prince in range
  (9:0ba6), 9:09ca turns to face him or selects SEQS 242.
- **Spell.** Pose 281 of SEQS 242 plays sound 289. At pose 282, with the
  Prince still in range, 9:14c8 selects SEQS 244 for the figure. The
  Prince gets SEQS 71, sound 12, 100 points of damage and death method 17.
  In range (9:0ba6) means the same row and the Prince's life above zero.
  The pose tests at 9:0bee-0c2c read -0x504c, the Char record: the
  figure's own pose must be exposed (FRAM 0x40, or 191-205) and must not
  be the crouch (109). A crouching Prince is still struck. On the upper floor the figure must be at
  global column <= 6 or >= 13. On the middle floor both must be on the same
  side of column 13.
- **Routes (9:0d28).** 0ed2/107c/11fe/136e choose the Kid routine from the
  position, the row and the pose: forward 6:11a0, standing jump 6:15ea,
  DoJumpUp 6:1600, climb 6:1998, release 6:1a84, DoRunJump(4) 6:1c14,
  StairClimbing 6:0e8e (lower over the edge), DoStepFwd 6:1276. They also
  select SEQS 5 (turn), 13 (stop) and 49 (rise). HoneIn 9:0dac steps into
  the X window and sets the last position reached.
- **Away from the palace.** JaffarUpdateOppInfo 9:185a puts a travelling
  figure at its target (X1 + 10, the position's facing, SEQS 2). The port
  applies this while the Prince is outside native rooms 7/8.

HitFloor 6:036a-0374 lands types 1 and 6 in SEQS 17 (crouch) instead of
the armed SEQS 63; the port's landing rule now follows that. The type-6
figure's footsteps (`-15 1`) are played like the Kid's.

The port's Kid routines reuse the Prince's terrain helpers (ledge, step,
run-jump and release tests) with the figure's foot column. The earlier
interpretation that CutOpponent freezes Jaffar across the side edge was
superseded by the [palace crossing checks](#jaffars-palace-crossings-2026-11-29).

The relocation's call sites, traced 2026-11-16: JaffarUpdateOppInfo 9:185a
is reached only through SetSpecialOppInfo 6:33bc (type 6), which runs when
a record is stored in a room bank: UpdateOppInfo 6:30b0 at 6:3164 and
TransferOppInfo 6:3304 at 6:338e. Their callers are CutOpponent 6:424c
(6:42fc, 6:433a), the room change's opponent pass (6:45fe, 6:4606) and the
copies' hand-off 9:1a44. 9:185a does nothing while the view room
(a5-0x4fc4) is native 7 or 8, or when the target equals the last position;
otherwise it sets the last position, the row, column and X1 + 10 of the
target, then SetCharFloor, SEQS 2 and AnimChar, and writes the record.
It keeps the record in its own room's bank: in native room 8 it subtracts
510 and 10 columns, so a target in room 7 is stored in room 8's
coordinates, left of its edge, and HoneIn's +510 counts it as arrived.
The port moves such a figure into the target room instead (port
exception: the native one would not be seen in room 7 until it walked
back). The port's per-frame check while the Prince is outside the palace
is equivalent to the store, which happens once as he leaves.
The turn count (a5-0x5004) and the shadow are now ported (next section),
so the figure flees from a strong shadow.

`tests.test_final_path` covers decisions with a recording Kid. In a hidden
scene it checks four cases: standing on the figure's floor is fatal
(method 17); the figure waits in room 8 while the Prince is in room 7; a
Prince below sends it through room 7's upper floor and down its ledge
toward position 2; and relocation away from the palace. No native CPU
probe of 9:16fe is claimed yet.

## Route playthrough fixes (2026-11-15)

Playing native room 1 to Jaffar in a hidden scene found six faults. Each
has a regression in `tests.test_final_route` or `tests.test_final_path`
that fails on the earlier port.

- **Room 3 right exit (CutChar 6:4c50-4c6c).** In environment 6 native
  room 3 refuses its right exit, so the Prince bumps against the wall
  column and never reaches room 9. The port had let him walk into room 9.
- **False Princes' strike range (6:5b38).** For a type-6 defender the
  Kid's window is (16, 86) facing each other and (16, 79) facing the same
  way (6:5bd2-5c06); a type-6 attacker gets (16, 79) (6:5cd4-5cec). The
  ordinary (61, 99) left all four room-6 figures out of reach. Not ported:
  with sword type -0x500a == 2 (levels 7-8) the Kid's high bound is 10
  lower.
- **Flasks.** The palace flasks are library-1 front commands left out of
  the static room. `animated_layer` now draws them on the front pass in
  environment 6, and `Final.level_events` consumes potion events, so
  drinking heals (`advance_potions`, shared with the caverns).
- **Jaffar's in-range pose** reads his own record, as above.
- **Jaffar at the side edge.** The November 15 implementation froze him
  out of view. The later palace crossing check corrected that rule.
- **Casting at rest.** After the eight turns the waiting controls own the
  Ctrl bank, and their Ctrl branch drew the sword. It now calls the same
  DoKidEngarde 6:1f4c-1f72 cast as the standing gate.

Played in the hidden scene: room 6 (climb, kill the left figure from 76 px,
run-jump, kill the right one, descend, kill the bottom one, the last
shimmers away), the climb through rooms 7/8, the eight turns (12 -> 4 life
with the body's fall), the chase across both views, and a cast on
Jaffar's row that burns him (SEQS 230 to pose 185) and returns to the
introduction.

Resolved 2026-11-16: standing in range on Jaffar's floor killed before
four turns were possible (SEQS 242 reaches pose 282 in 11 frames; four
standing turns take about 15). The missed gate is 9:17ec-17fc: closing in,
and so the cast, needs the Prince's armed word at -1. The port read ALIVE
(+0x1c) where 9:16fe reads +0x1a, so it cast at every living Prince. A
Prince who keeps his sword, sheathed or drawn out of reach, can stand on
his floor and turn; a drawn sword within 91 px is taken first (SEQS 241),
and only then does he cast. This also explains the video (he stands at the
upper right while the Prince is on his floor, then flees) and the guide's
"the final Jaffar resists the sword". The scene now also drops the drawn
sword when it is taken (a `disarm` combat event); before, the scene's
sword flag re-armed the Kid on the next frame. `tests.test_final_path`
rejects the ALIVE reading (decisions and three hidden-scene cases).

## Shadow form and magic fire (2026-11-14)

`pop2/final_magic.py` holds the rules. `Final` in `pop2/environments.py`
runs them in the scene. Native facing word 0 is the port's facing 1.

- **Turns (4:1fb2).** The standing turn calls it at 6:1184, before
  JumpSeq(5). This happens in environments 2 and 6, but not in native
  rooms 1/2 of level 14.
  - A type-0 Kid already in SEQS 5 adds one to a5-0x5004; otherwise the
    count becomes 1.
  - On the fourth turn, palette 2000 + IsShadowImbued is loaded at 48.
  - From the fourth turn on, each turn plays sound 288 and costs one point
    (DecLifePts(1)) and one unit of capacity. A fatal point gives SEQS 71
    with death method 17.
  - On the eighth turn, the 4:2046 test reads the life from before this
    turn's pending point. Above 4, LeaveBody runs and the Kid becomes type
    1 (draw mode 0x30, SEQS 2, sound 260, song 290). Otherwise he takes
    SEQS 71 and 100 points.
  - 6:1188 skips the turn after SEQS 71.
- **Flashes (4:2174).** GenCtrl runs this before the turn decision.
  - Pose 15 clears the count.
  - Poses 45-52 with a count of 4 or more select draw mode 0x30 when
    4:250a says so.
  - Any other sequence clears the count and restores the palette.
- **The body (4:2206, 6:0bcc).** LeaveBody shifts the Kid 25 px away from
  an empty cell, first behind him, then ahead. It then leaves a type-0
  record with his position, facing and life, running SEQS 71 (179, then
  SEQS 213 to 185). While the body falls through poses other than
  179/183/185, every frame costs the Prince a point and a unit of
  capacity. From 12 life this gives 7 at the change and 4 after the fall,
  as in the video.
- **Lying down and rejoining.** The shadow's Down (6:1068 -> 4:1f1e) acts
  within 51 px of the body (4:24b2 distance: 6 more when both face the
  same way):
  - A shadow facing away from the body turns and moves 6 px.
  - X then becomes X - (d - sign * 7), and the shadow takes SEQS 71.
  - At pose 185 within 2 px, 6:0b5a -> 4:25ce removes the body and gives
    type 0, draw mode 0 and SEQS 231.
  - A dead shadow goes back into the dead body (4:2338).
- **Cast (9:2674, from DoKidEngarde 6:1f4c).** This needs the type-1 Kid
  in native rooms 7/8 of environment 6.
  - With life above 2, a barrier closer than 35 moves him back by
    AddCharX(d - 35). Then SEQS 242, DecLifePts(2) and AddSong 265.
  - Otherwise nothing happens, and no sword is drawn either way.
  - Poses 272-281 play sound 258 (9:2868). Pose 281 throws (9:2880): X is
    AddCharX(43) - 207, Y is the Kid's Y - 55, the room is his, and the
    speed is +-12.
- **Flight (ATM 9:27a0, 9:25e4).**
  - The speed changes by 3 a frame while below 25, reaching 27.
  - In room 0 the fire ends.
  - The wall test reads the cell at X - 22 + image width, or at
    X - 22 - width when flying left. The width is a5-0x44e4, from the last
    drawing. A negative X steps one column left.
  - At a wall the fire aligns to the cell, bursts (state 8), plays 259
    and stops song 265.
  - Flying frames cycle through four images, with sound 258. A burst shows
    frames 0-3 and ends.
  - When the fire ends with the Prince's life at 2 or less, palette 2000
    returns.
  - The drawing (9:23a8) moves the fire into a side room as it crosses the
    edge. It uses SHAP 4115-4118 in flight and 4119-4122 for the burst, in
    CTBL 2001, centred on its point.
- **Burning Jaffar (9:24ee).** For a living type-6 record not in SEQS 230:
  - The fire must be on his row and not bursting.
  - The span [x + speed - 17, x + speed + 17] must overlap his edges, ±510
    between the palace rooms.
  - Then the fire bursts at his edge, he takes DecLifePts(100) and SEQS
    230 (AnimChar at once), and sound 289 plays.
  - SEQS 230 ends in mode 12 at pose 185. 9:16fe then increments a5-0x4f92
    to 15, and CODE 2:4596 starts NIS 11 and the Hall of Fame.

Port choices:
- The port's controller runs only in view, so the burnt Jaffar is also
  read directly by `Final.level_events`.
- The victory plays NIS 11 and the Hall of Fame, then the introduction
  (see the next section).
- The lie-down's native Y - 1 (4:1f80) is left out. It has no visible
  effect: SEQS 71 (-7, 1, -19, 179) opens with SetCharFloor 4:31fa, which
  sets Y to row * 120 + 106 again on the next AnimChar.
- The shadow's fall off the bottom of the screen (4:374a-3780: 100 life,
  pose 185, Y 730, then CutToKidRoom 4:2338 for type 1) needs no separate
  code: the port's void death kills the shadow and `Final.shadow_died`
  returns him to the body. `tests.test_final_magic` falls through port
  room 7's row-2 gap at column 0, which has no room below.
- The flame behind the shadow reuses the temple's SetupShadowFlame
  drawing (4:2630) while his life is above 2.

`tests.test_final_magic` checks the following:
- the flash table, body distance, fire acceleration, wall bursts and the
  hit span;
- in hidden scenes, eight turns from 12 life leave the body and end at 4;
- a weak Prince (8 life) collapses on the eighth turn with method 17;
- lying down on the body rejoins it;
- a dead shadow returns to the dead body;
- from room 7, the fire burns Jaffar in room 8 and the game returns to the
  introduction;
- with 2 life the shadow cannot cast and draws no sword.

No native CPU probe is claimed.

### NIS 11 and the Hall of Fame (ported 2026-11-15)

**NIS 11 (HappyEnding 15:3c76).** `tools.extract_intro.recover_happy` runs
the coordinator with Happy.rsrc open (a5-0x26b0, resource offset 1000000):

- 15:44e2, the victory bedroom, runs inline. It uses palette 0x7919 and
  SHAP 0x7a47, then ANI 0x7918 with flags 0x0e and callback
  TransFuncSetCTABframe1 15:09c0, which sets brightness (0x51, 100) at
  frame 1.
- SetForeColor 17:0eae and the PaintRect trap after it become a `fill`.
- The epilogue ANI 30004 (285 timed steps, 284 redraws, callback HappyFunc
  15:411a) is
  recovered one frame at a time into a table (`happy_frames` in
  `happy.json`). Each frame's callback runs with persistent state
  a5-0x2340/-0x2342/-0x2344 and sound status a5-0x1f7c/-0x1f6e; the
  sound-ensure call at 15:448c is left out. The player then applies the
  rules of HappyFunc that depend on time:
  - frames 131..141 with song cue 102 or later (a5-0x1f6e, set by
    PoPAudioCallBack 16:2054) move the remaining frames on to 142, once;
  - from frame 3, whenever no digitized sound plays (a5-0x1f7c), one
    frame passes and HappyDialog 15:44b0 starts the next line: voice
    30004 + line and text 30000 entry line + 4, for five lines, then the
    panel is cleared;
  - past frame 182, once song 30020 has ended, the callback returns -1 and
    the animation ends.
- HappyDialog draws its panel through NISTextDraw (a5-0x27de) on the
  picture under it, in colours (8, 255), (6, 253), (5, 254).
- SetNISCTAB flags 0x2000/0x4000 blend the current or target table with the
  third table (palette flag 0x1000) as (a * p + b * (100 - p)) / 100.

Timeline in the port: bedroom 0-6 s, song 30010 from 8.35 s, the three
narrative panels, the epilogue from 32.1 s, voices and dialog 32.7-46.1 s,
fade 46.6 s, the observer from 50.6 s, done at 64.7 s once song 30020 ends.
This matches the user's Macintosh capture (circle on black about 50 s,
observer dimmed about 62 s, scene about 64.7 s). In that timeline the redraws run out before song 30020 ends, so the -1 path is checked only with
a shortened song in the test.

**Hall of Fame (CODE 2).** `pop2/hall_of_fame.py` and the `hall` menu page:

- HOFAddPlayer 2:260c: at most five 30-byte entries (Pascal name, word
  minutes); a new score goes before the first entry it equals or beats; a
  full table drops its last entry and a lower score still takes fifth
  place.
- GetHallOfFameName 2:2220: '<', '>' and NUL are refused and names stay
  below 24 characters; Return asks whether this is the name to insert
  (2:235e-237e); an empty name is not written (2:254c-2560, 2:1f88).
- After writing the name at 2:202e, the dialog requests a wait of 900
  ticks at 2:2034-203a. The earlier 2:1fa4-1fd8 prepares the row for
  drawing. See the [two Hall paths](../HALL_OF_FAME.md#macintosh-hall-music-and-waits)
  for the direct sound and wait calls.
- CODE 2:4596-45c2: only with minutes left does the victory play NIS 11 and
  the Hall of Fame; the next level becomes 0 and the presentation restarts.

Port choices:
- [Classic](../HALL_OF_FAME.md) keeps the minutes table as JSON beside
  the saves (`hall_of_fame.json`). The original writes a Macintosh file
  at 2:29de with creator 'PRNc'. Timed finishes have their own history.
- Alt+H opens Best times in the level theme, even with no scores. Victory
  uses red and gold. Escape from the name field skips the entry. An
  empty name prompts for text in a timed game.
- ShowHallOfFame's song cue 180 and the native pixel-width limit on the
  name are not ported.
- The introduction waits under the Hall page until the player leaves.
  At the player's request the result stays open indefinitely, including
  after a save. The Macintosh's 900-tick wait is documented above.
- `happy.json` is optional at launch; without it the victory goes straight
  to the Hall of Fame. A reimport writes it.

`tests.test_happy_ending` checks the recovered program, the dialog order and
the -1 end, the table rules, the page and the victory flow through real key
events. The later [System 7 campaign comparison](flame-campaign-visual-replay.md#nis-11-and-the-hall-of-fame)
checks HappyFunc indexing and the shape and background restore clip on
all 351 composed NIS 11 animation redraws.

### The defeat variant (ported 2026-11-15)

GenCtrl 6:0560 sends a dead actor (ALIVE a5-0x503a >= 0) to 6:0762. At
6:0780-07a0 a dead type-0 Kid in environment 6 with ALIVE > 6 calls 9:0062:

- 9:0066-0074: nothing happens when he is already in native room 11
  (a5-0x5040) or when no rebirth point exists (a5-0x5018 is zero).
  SaveRebirthPtStatus 2:1674 allocates that bank at a checkpoint;
  SetRebirthPtInitials 2:179e frees it at level start. Level 14's only
  checkpoint (LEVL 0x39a6) is native room 4, cell 14.
- 9:0076-00a4: the target room a5-0x4fc4 (the view follows, 2:5344) and
  the Kid's room become 11; column 6 gives X a5-0x4b88[6] = 513 (scene
  306); row 2 gives Y 2 * 120 + 112 = 352.
- 9:00a8-00be: SEQS 71 (pose 179, then SEQS 213 to the dead pose 185) and
  AnimChar five times.

Room 11 is the princess's bedroom. Entering it restores its one record, a
type-6 figure (the false Prince's frames and CTBL 25008) at zero cursor.
InitOpps 6:2d64-2d86 keeps its SEQS 197 (poses 297-300, then standing) and
calls AddSound(0x105): the laugh, sound 261. The two sound routines are
AddSong 5:4d58 and AddSound 5:4d84; 6:2d82 is the latter.

The port runs this in `Final.defeat` from the environment's GenCtrl hook,
after the death counter: the scene moves to port room 10 without the audio
reset of a developer warp, so the death song continues. The retry restores
the checkpoint as usual. Without a checkpoint the body stays where he fell.
A dead shadow (type 1) takes 6:07a2 -> 4:2338 instead (already ported).

Exclusions:
- AutoCtrl sends type-6 figures outside room 6 to the palace path
  controller 9:16fe. In room 11 the port only plays the figure's sequence.
  With the Prince dead (life 0), 9:16fe never moves him: the flee branch
  for four or more turns on the row needs life above 2, closing in moves
  only towards a Prince with life (9:0a42's `life > 0`) and CharDistance's
  life gate blocks the sword dissolve. Only the invisible PathInfo target
  may change, so playing the sequence is the whole behaviour
  (`tests.test_final_path`).
- No native CPU probe and no Macintosh capture of this death is available.

`tests.test_final_magic.DefeatSceneTests` checks, in hidden level-14
scenes: the move on the first frame after ALIVE 6, room 10 row 2 near X 306
in the dead pose, the laughing figure and one sound 261, a death without a
checkpoint staying in place, and the retry at the checkpoint. Without the
change three of the four fail.

### The room-3 copies and their flasks (ported 2026-11-15)

**Correction.** The generation block above read 9:0202's two pushed
values the wrong way round. 9:0202 pushes d6 and then d3, so the
constructor's first argument `$8(a6)` is d3 and its second `$a(a6)` is d6.
9:03c8 uses the first as the **column** (X from a5-0x4b88, the facing,
-0x504a) and the second as the **row** (FirstInRow, -0x5048 and +0x20).
So d6, the value compared with the Prince's row, is the copy's row (1 or
2), and d3 (2 or 4, plus 4 from `Rnd(1)`) is its column. There are no path
rows 4-8: a copy stands on room 3's row 1 at column 4 or 8 (cells 14/18,
native X 411/615) or row 2 at column 2 or 6 (cells 22/26, X 309/513). It
is born on the row the Prince is not on. Columns below 5 face right
(9:040c-0420). Life is `Rnd(2) + 3`, so 3, 4 or 5 (the old port drew
only 3 or 4). The constructor also arms the cue word (-0x503e = 1), sets
ALIVE -1 and calls AddSound(0xf3), sound 243, as SEQS 238 starts.

**Control.** The copies are ordinary type-2 guards: AutoCtrl 6:4e90's
table sends type 2 to 6:4f04 -> 6:4f60, the ordinary guard controller,
with skill 5. The port no longer parks them in their sequence: they
alert, draw and fight like the other guards.

**Death (FinlCheckDeadOpp 9:00e2).** GenCtrl 6:0762 sends a dead type-2
actor in native room 3 of environment 6 to 9:00e2 (6:07b8-07d6). PlayerCtrl
4:3d24 still counts ALIVE 0..6 while the cue word is set and then plays the
opponent's death song as usual (4:3d32).

- At ALIVE 6: ReadCell(room, column, row) 4:27ee, then `Rnd(2)` is always
  drawn. With a nonzero draw, a floor cell (kind 1), fewer than four
  animated objects (a5-0x43e6) and a cell (`row * 10 + column`) outside
  22-24, room 3's tile becomes 10 and its foreground `(draw << 5) |
  0x4000`: 1 a healing flask, 2 a life enhancement. TriggerFlask 5:1ce8
  starts the bubbling at `Rnd(26) + 1` and 5:18f0 redraws the cell. ALIVE
  becomes 7.
- 9:01d4-01e2: once the cue word is clear and ALIVE > 6, ALIVE goes up by
  one per call.
- At ALIVE 96, unless +0x28 is already 239: SEQS 239 (poses 242-254), sound
  243, the target (a5-0x5098) reset when it was this copy. The sequence's
  -17 is RemoveChar 4:48f8, which takes the record out of the room-3 bank,
  so FinlCheckGenOpp can bring another copy: the respawning opponents the
  strategy guide describes.

Port: `final_jaffars.dead_copy_step` is the routine; combat runs it from
the dead-guard path with `death_song_frames` as ALIVE up to 6 and
`final_alive` after it, queues the flask in `final_drops`, and removes the
copy on SEQS 239's -17. `Final.place_drops` writes it into the flasks'
state (tile and phase), and `cavern_flask_instances` gives such a flask the
same front command as the imported ones (shape 3001, X `column * 51 + 29`,
bottom `row * 120 + 110`). The dropped flasks now advance their
[bubbling phases](#dropped-flask-animation-and-health).

Evidence:
- `python -m tools.probe_final_jaffar_record`: 144 original cases run
  9:0202 and 9:03c8 with FirstInRow 4:322a and GetOppInfoIdx 6:3642
  native; Rnd, the palette-bank helpers 6:40f6/41dc, 4:31fa, 4:34e2,
  SetSeq, 4:2c0c, AddSound and 4:4a46 are supplied and only record their
  arguments. The room-3 count, the record's cell, X, facing, skill,
  palette slot, index, life words and row, the character words and the
  target agree. A model that always faces left is rejected.
- `python -m tools.probe_final_dead_copy`: 1684 original cases of 9:00e2
  with ReadCell, FirstInRow and the room loader 5:0004 native and Rnd,
  TriggerFlask, the redraw, SetSeq and AddSound supplied. ALIVE, the
  level's tile and foreground bytes, the supplied calls and the target
  agree. Dropping the 22-24 exclusion, allowing four objects or moving
  the shimmer to 97 is each rejected.
- `python -m tools.probe_final_jaffar_generation` (216 cases) now
  compares the constructor's arguments as (column, row).
- `tests.test_final_jaffars` and `tests.test_final_copies` (hidden level-14
  scenes): the copy on row 1 at cell 14, a copy that draws and wounds a
  Prince on its row, the life-enhancement flask on its cell at ALIVE 6,
  drawn in the front layer, SEQS 239 on the 97th frame after the death,
  removal 13 frames later and a new copy, and drinking the flask
  (maximum life 4 -> 5).

Exclusions:
- a5-0x43e6 is the trob count of the room on screen (capacity 20,
  5:20bc). KeepTime 2:4fd0 adds one per flask, per cell of kinds
  28/29/31/40/43 and, in native rooms 6-8, per crystal/gargoyle cell
  (foreground 0x1000). Room 3's spider is kind 40, so with it three flasks
  already refuse a fourth. The port counts these cells in the Prince's
  room; the neighbouring rooms' edge cells that KeepTime also scans are
  left out (room 3 has none of those kinds).
- A copy that dies outside native room 3 keeps the ordinary body (6:07b8
  requires room 3); the port does not let copies follow the Prince out of
  room 3 (it has no exit they can walk through: CutChar refuses the right
  edge and the other links are vertical).
- The winning video skips this room. The later
  [paired room-3 recordings](#room-3-copy-appearance-and-disappearance)
  show the SEQS 238/239 effects in play.

## Moving scenery: fangs, face, crystals and gargoyles (ported 2026-11-15)

Every moving object is a trob (AnimTrobs 5:0c38). AnimTrob 5:0cd6 loads
the trob's room (5:0004) and its cell's foreground word into a5-0x4818
(5:29a8), dispatches on the type through the table in the unmapped gap at
5:0d0e, and writes the word back (5:0e24). The drawing hooks read the same
word from the cell's draw record (a5-0x4f8c + 0x14), move a CUST record of
the room and call DrawCustomRoomImg 3:2438(record, pass). All tables are in
the A5 data.

- **Room 3, the spider's fangs** (kind 40, cell 23; CUST 4050).
  AnimFinlSpider 9:1bf0: bits 0-2 a frame, bits 3-10 a timer. With the
  timer at 0 the frame advances to 5 and the rectangle a5-0x298e is
  redrawn; at frame 5 the timer becomes `Rnd(60) + 30`. When the timer
  runs out, 9:1c66-1c74 draws `Rnd(5) + 1` and sets frame 7 (a5-0x5002,
  zero in play, would restart the long wait instead). The timer therefore
  never returns to 0: the fangs move once. DrawFinlSpider 9:1cba (pass
  11) draws a5-0x29a6[a] + 3 and a5-0x299a[b] + 3; with the timer at 0
  both are the rest pose, so frames 1-4 are never shown, and frame 5
  shows the right fang's record 4. The frame-7 word reads a5-0x29a6[7],
  past the six-entry table, which is a5-0x299a[1]: records 8 and 7, both
  left-fang images. That change is not redrawn (no 5:19f8 call), so it
  appears when the room is drawn again: from the second visit on, the
  right fang is missing. Running the native renderer (`recover_room`)
  over the words 0x0, 0x2d, 0xf and 0x80d confirms the records drawn for
  cells 23 and 24 (column 4 draws from the same word).
  **Port exception (the user's choice, 2026-11-15):** an index past the
  first table draws the left fang at rest, so both fangs stay on every
  visit. `spider_images(word, native=True)` keeps the original reading,
  which the probe checks.
- **Room 4, Jaffar's face** (kind 31, cell 1; CUST 4075). 9:1b3a counts
  the word up by one per frame. Counts 12-15 are redrawn and 9:1ba4 (pass
  11) draws records a5-0x29ae[count - 12] + 3: 3, 4, 4 and 3, a wink. At
  16 the trob ends with the word cleared and no redraw, so the half-closed
  eye stays until the room is drawn again. It happens on each entry.
- **Room 6, crystal glints** (CUST 4125). Cells with foreground 0x1000 get
  TriggerFinlCrystal 9:2068 from KeepTime 2:5182-51a8 at room entry:
  index from a5-0x2872 (reset by the room hook 9:1d84; nine at most),
  wait `Rnd(40)`, the trob flag, AddTrob type 41. AnimFinlCrystal
  9:1e30: bits 4-10 a wait, or frames while 0x800 is set. An ended wait
  activates; frames 1-5 are redrawn; frame 6 starts a wait of `Rnd(40) +
  40` without marking a new image. The sprite from frame 5 is removed
  by Peel before the next frame. DrawFinlCrystal 9:1f5e (pass 1) draws record
  a5-0x2986[frame - 1] + 8 moved by a5-0x297c[index] (dy, dx) in pass
  a5-0x2958[index].
- **Rooms 7 and 8, gargoyle faces** (CUST 4150, 4175). TriggerFinlGargoyle
  9:233a: index from a5-0x2874, which 9:1d84 starts at 0 in room 7 and 2
  in room 8, AddTrob type 42. AnimFinlGargoyle 9:20dc is the crystal
  logic with frames 1-7; an index outside its room's pair ends the trob.
  DrawFinlGargoyle 9:2238 (pass 1) draws record a5-0x2946[frame - 1] + 2,
  plus 4 for every gargoyle but the first, at a5-0x2938[index] (bottom,
  x) in pass a5-0x2928[index], then puts the record back at 0, 0, pass 11.

Port: `pop2/final_scenery.py` holds the routines and tables.
`Final.advance_scenery` sets up a newly entered room (KeepTime's scan;
the fangs' and face's words carry over, crystals and gargoyles are
triggered again) and steps the room's trobs in cell order with the game's
Rnd. `CavernState.final_scenery` keeps the live words and
`final_scenery_drawn` caches the last drawing words for the other moving
scenery. The crystals use their live words. `draw_final_scenery` draws pass-0/11 images
in the back layer and pass-1 images in the front layer. The static room 3
no longer contains the exported rest pose (SHAP 4053-4060).

Evidence:
- `python -m tools.probe_final_scenery`: 2326 original cases run the face
  routines, AnimFinlSpider, DrawFinlSpider, the crystal and gargoyle
  routines and both triggers in Unicorn over the original A5 data and the
  room's original CUST record. Rnd, the redraw call 5:19f8,
  DrawCustomRoomImg (with the record's bottom, X and pass at the call),
  AddTrob and the OffsetRect trap are supplied. Words, Rnd arguments,
  redraw requests, drawn records and positions, trob ends and counters
  agree. States the routines never produce are left out: an active frame
  past the last one, gargoyle indexes above 3 and active-fang frames 6-7.
- `tests.test_final_scenery`: the fangs' single movement and the
  never-zero timer (a model that animates again is rejected), the frame-7
  images, the wink, crystal and gargoyle cycles and records, room-entry
  triggers, and in hidden level-14 scenes the fangs drawn from their word
  (absent from the static room), the frame-7 word shown only after
  re-entry, room 6's glints, and a save round trip.

Exclusions:
- The original can also redraw parts of cells from their current words
  on actor motion. The port composes a full room. Its cached drawing
  words approximate the other moving scenery's redraws.
- KeepTime also scans the neighbouring rooms' edge cells; a crystal or
  gargoyle cell there would get a trob (and Rnd draws) in the original.
  The port sets up only the room on screen. Traced 2026-11-16 (2:4fd0-51e4):
  cells 30-32 are column 9 of the left room (a5-0x4fc0), rows 0-2, and
  cells 33-42 the top row of the room below (a5-0x4fba); the kind and
  0x1000 tests use the scanned room's number. In level 14 two such cells
  exist: native room 6's cell 9 (foreground 0x11c0, a crystal) below
  native room 7, and native room 4's cell 1 (kind 31, the face) below
  native room 11. Their trobs animate in a room that is not drawn; the
  only effect is the Rnd draws, which shift the random glint timing of
  room 7's gargoyles and nothing in play (9:16fe and the fire draw no Rnd).
  Left out deliberately.
- 9:1d84 also asks for songs (269 in room 6; 262 in rooms 7 and 8 under
  conditions); see the room themes section below.
- Room-6 capture evidence is recorded in the follow-ups below.

## The mental rooms' themes (ported 2026-11-15)

Environment 6 has no ambient bank (bank 6 is empty), so before this the
final level was silent apart from effects, and the audio import did not
render any of its songs. CODE 9 plays four room themes:

- The CUST enter hooks: 9:1a90 (native rooms 3-5) adds Spider (268) in
  room 3 and ChessRm (267) in room 4, then waits on sound 30500
  (WaitSndId 16:270e); 9:1d84 (rooms 6-8) adds Crystal (269) in room 6,
  Escher (262) in room 7 when a5-0x4ff2 is set, and Escher in room 8 when
  it is not already playing and room 8's bank holds an opponent (LEVL
  0x26e6 = 0x20e6 + 8 * 0xc0).
- FinlWatchOpps 9:0654, every frame, when the music is on (a5-0x3738), the
  current song (a5-0x4398) has ended (PrinceSndOn 5:52c8), the Prince is
  alive (a5-0x50b6 < 0) and no level change is pending: through the jump
  table at 9:06aa (in an unmapped gap; decoded with capstone) room 3 asks
  for Spider, rooms 4 and 5 for ChessRm, room 6 for Crystal while its bank
  holds opponents (LEVL 0x2566, the false Princes; otherwise Crystal is
  stopped with PrinceResetSnd 5:5252), room 8 sets a5-0x4ff2 and asks for
  Escher, and room 7 asks for Escher once a5-0x4ff2 is set. 9:06fc-0714
  adds the song unless it already plays. a5-0x4ff2 is cleared when an
  environment-6 level starts (2:6e74).

Port: `pop2/final_music.py` (`entry_song`, `watch_song`) and
`Final.ambient_audio`; the themes are ambient songs, so the port's music
switch silences them. `CavernState.final_escher` is a5-0x4ff2. The audio
import now renders `FINAL_SONGS`: 262-265 and 267-270 and Shadow (290),
which also gives sound to the shadow form, the spell (265) and the body's
dissolve (264) that were already requested. Happy1 (266, a .gmf song)
renders silent and is left out. An older import has no files for these
and stays silent until the game is imported again.

Evidence: static reading of the hooks and of 9:0654-0716 including the
decoded table; `tests.test_final_music` checks both tables (a reading
that swaps rooms 7 and 8 is rejected) and, in hidden level-14 scenes,
each room's requests, the Escher flag, no new theme while a song plays
and nothing with the music off. No native CPU probe and no capture.

Which rooms run each hook: LoadCustomRoomData 3:1378 loads CUST 3975 +
native room * 25 and, with a record, takes the enter hook through
3:18aa (table a5-0x4c2e by CUST kind, 3:13ec-13f8). The
expanded DATA gives kinds 25-27 (rooms 3-5) the 9:1a90 entry, kinds 28-30
(rooms 6-8) 9:1d84, kind 23 (room 1) 9:1a4c and kind 9 (room 11) 9:00c6 (the
CTBL 3503 hook). Rooms 9 and 10 have no CUST resource, so no hook runs there
and room 10 gets no Crystal.

ChessRm and the room-4 wait (corrected 2026-11-16): the hook adds ChessRm
before WaitSndId(30500, 1), so it plays during the black hold. The port's
scene step for that wait carries `code: 9`; `IntroPlayer.code_hooks[9]`
runs `Final.enter_chess_room` as the step starts (add the song and flush
it), and `finish_spell` keeps the playing song through the jump to port
room 3 without asking for it again. Earlier the song started after the
wait, about two seconds later than on the Macintosh.
`tests.test_final_spell` and `tests.test_final_music` check the hook,
the kept song and the music switch.

### The spell's last sound and room 4's wait (2026-11-15)

From frame 51 `TransFuncJaffarMagic` checks sound 10055 (SoundIdOn
16:25b0): once it has ended and a5-0x245a is clear (cleared at 15:0918),
it starts 30500 with StartSndId 16:2396 and sets the flag (15:0ae4-0b0c).
The extractor reported SoundIdOn as playing and emitted the throne scene's
"restart when ended" operation, so the port replayed 10055 and never played
30500. The scene now has a `sound_after` operation. Room 4's enter hook
(9:1ab4-1b06) sets the room palettes, adds ChessRm, erases the screen and
calls WaitSndId(30500, 1) 16:270e; the scene's black last frame is held by
a closing `wait_sound` (30500, 1) tagged `code: 9`. In the scene's own
timeline 30500 starts at 8.6 s and ends at 11.5 s, after the scene's 9.5 s.

Evidence: static reading; `tests.test_final_spell` rejects the old
operation and checks the follow sound plays once and holds the end. A
re-import writes the corrected scene and its 30500 entry.

### The Final Battle redraws, flashes and black hold (2026-12-02)

The supplied captures show four flashes above normal brightness in NIS 5
on the Macintosh. The earlier port's four peaks stop at normal brightness.
Identifying effects 10055 and 30500 by waveform puts 30500 about 0.85 s
before the original room goes black and about 0.24 s after the earlier
port goes black. The original black hold is 2.08 s and the earlier port's
hold is 3.23 s in these recordings.

PlayTheAnimation increments its display counter at 16:1464 when
Maintain reports a dirty animation layer at 16:0468. An empty SCRP step
still consumes seven ticks (16:0454-0464). TransFuncJaffarMagic receives
the redraw number (16:13ee-13f8). Happy's SCRP 31002 has 78 timed steps,
ten of them without layer writes. The fade belongs to redraw 2 (script
step 6). It takes 25 ticks while the animation's clock continues, so
the next step is due when it returns. The first flash belongs to redraw
47 (script step 57). The sequence is 120, 90, 140, 80, 160, 70, 180,
then 60 down to 4 in steps of four. SetNISCTAB (15:2626-2634) sends
the full percentage to SetColors, which saturates each RGB channel at
255 (17:052a-05bc). The animation terminates after redraw 68 and the
coordinator clears the view. Room 4 waits for sound 30500 (9:1afe).

`python -m tools.probe_final_spell_timing ../PoP2-Mac-Code-Recovery/resource_forks`
runs original Maintain/RunScript (16:0366/08ee) on the preserved SCRP and
TransFuncJaffarMagic (15:09fa), including SetNISCTAB, SetColors and the
initial FadeInColors loop. Supplied are the vtable's relevant entries,
the initialized animation record and palette handles, TickCount,
Toolbox rectangle/handle primitives, shape mirroring, palette upload,
and sound starts/status with lengths of 208 and 178 ticks. The probe
compares all 223 colors in each of the 26 fade palettes and 22 callback
palette writes, their ticks and the sound-start ticks. Its port side
skips shape rasterization.
The bedroom clears at tick 564, 56 ticks after the final effect starts at
508, and normal playback ends at tick 686. This is a 122-tick black
hold (2.03 s). The native room-enter wait is represented by the end of
the supplied sound, and audio hardware and full captured pixels remain
outside the comparison.

NIS 5 imports carry the updated timing revision so old generated
programs are refreshed. The port's rendering regression uses the
preserved room shapes and actual indexed scene output at the last
flash, the cut to black, and the wait for the final effect. The viewer
now takes the existing cover at 6.4 s so its approved crop keeps the
same pixels with the corrected playback.

## Saves and the retry (2026-11-16)

A save keeps the rebirth snapshot only (`docs/SAVE_GAME.md`), never the
battle's live state. Two faults sat in that snapshot:

- The palace figure's `PathInfo` was not a saved record. A checkpoint first
  reached after the figure ran (the Prince can leave room 4 right of cell
  14 and come back) made every later save fail. It is saved now.
- The checkpoint copied `final_magic` with the world, so a retry kept the
  turns made before it. SetKidDefaults 2:5cf4 clears a5-0x5004 at 2:5e56 at
  every level start and rebirth; the checkpoint no longer keeps the magic.

`tests.test_save_records` rejects both, with the temple's genie and the
older cavern saves fixed in the same change.

## Native probe of the palace controller 9:16fe (2026-11-16)

`python -m tools.probe_final_path` runs the original 9:16fe with all of its
own CODE 9 callees (0a42, 0b28, 09ca, 0ba6, 0cac/0cec, the routes 0d28,
0ed2, 107c, 11fe, 136e, HoneIn 0dac, the kill 14c8, ShadowInRange 1954)
and CharDistance 4:49ee, over the original DATA tables. Supplied, each
recording its arguments: the record lookup 6:3642, SetSeq 6:0006, AddSound,
AddSong, the record swaps 4:4a46/4b02/4ac0/335a, DecLifePts 4:34f2, the
death method 4:3196, the Kid routines 6:11a0, 15ea, 1600, 1998, 1a84, 1c14,
0e8e, 1276 and AddCharX 4:2bae. The FRAM flag table is synthetic and shared
by both sides. 6,000 seeded cases (40% closing in on a Prince without a
sword, 15% at the spell's poses 281/282, 15% fleeing) compare the calls in
order, the record's +0x1c/+0x1e/+0x20 and a5-0x4f92: no differences after
one fix. Every route call kind is reached.

The fix: CharDistance returns 999 when the opponent's life is exactly 0
(4:49f0) or his facing word is 0x56 (4:4a0a). The port measured a dead
Prince's distance, so a drawn sword at 0 life could still be taken.

`tests.test_probe_final_path` runs 1,500 cases and rejects two wrong
models (CharDistance without the life gate; a range test that ignores the
floors' columns). Not covered: the Kid routines' own effects, AnimChar,
the caller 9:08e8 and its scheduling.

## Native probe of room 6's controller 9:1526 (2026-11-16)

`python -m tools.probe_final_copies` runs the original 9:1526 and
CharDistance 4:49ee over LEVL 2013, rewriting room 6's bank count per
case. Supplied: SetSeq 6:0006, AddSound 5:4d84 and AddCharX 4:2bae (X + 15
along the facing). The FRAM flags are synthetic and shared. The port reads
one Prince view for the opponent record and the saved Prince, so the probe
writes both from it; a frame in which they differ is excluded. 6,000 cases
(40% strike candidates) compare the calls, the facing word (the turn) and
the armed word: no differences. The shimmer (240), the strike (75, 15 px),
the sheathe (92), the laugh (197 with 261), the rise (49) and the turn are
all reached. `tests.test_probe_final_path` also rejects a distance measured
in the port's facing instead of the native word.

## Native probe of the turn rules (2026-11-16)

`python -m tools.probe_final_magic` runs three original routines over LEVL
2013 (environment 6, level 14):

- 4:250a, the turn flash (with the division helper 19:4bd0): every pose
  0-399 and count 0-15, 6,400 cases, against `turn_flash`.
- 4:2174, GenCtrl's per-frame count, now `final_magic.count_turn_frame`
  (moved out of `Final.controls`): 2,400 cases of pose, selected SEQS,
  count and native room. The palette restore 3:5f1c is supplied and
  recorded; it runs exactly where the port clears its flash outside
  standing. Where 4:2174 leaves the draw mode alone (pose 15) the port
  also clears its flash flag; that presentation is not compared.
- 4:1fb2, the standing turn, with DecLifePts 4:34f2 and IsShadowImbued
  4:2590 run natively, against `Final.standing_turn` on a minimal scene:
  1,152 cases of life 1-8, capacity 8/12, shadow, SEQS 5 or not, mode 13
  and count 0-8. Supplied and recorded: PoPSetPalette 3:508a, SetSeq,
  4:3196, LeaveBody 4:2206, AddSound and AddSong; the port's kill and
  body-leaving are recorded too. The room gate 6:116c and the port's
  same-frame order (`fresh_turn`) are outside the routine.

One difference was fixed: a fatal DecLifePts(1) on the eighth turn. The
original still runs 4:203e, whose low-life branch kills again and clears
the count; the port returned with the count at 8. Life plus pending damage
and capacity agree in every case, as do the palette (2000 + imbued at the
fourth turn), sound 288 and the shadow's SEQS 2, sound 260 and song 290.
`tests.test_final_magic` and `tests.test_probe_final_path` reject the old
return and a transform threshold of 3.

## The fire, traced (2026-11-16)

Read from CODE 9, then run natively (below):

- 9:2674, the cast at pose 281, already matched `final_magic.throw_fireball`.
- 9:2880 starts the fire in state 2 (the port started it in 0) and tests
  the cell it is thrown into at once: a wall there stops it before its
  first flight frame, with the wall sound and a reset of song 265. It also
  runs whenever the pose is 281, so a second cast restarts a fire that is
  still in flight; the port ignored that cast.
- 9:25e4 (the wall hit) stops song 265; 9:27a0 stops sound 258 when the
  fire leaves the screen. The port's `fire_hits_wall` and `advance_fireball`
  now return those resets, and `Final.reset_sounds` stops them (a song with
  `stop_song`, a sound with `stop_sound`).
- 9:24ee, the hit on Jaffar, already matched; its room offset is a plain
  +/-510 with no adjacency check (0 in his room, -510 when he is in native
  room 8, else +510). Read again on 2026-11-16: the gates (type 6, ALIVE
  negative, not SEQS 230; each type-12 object on his row, not bursting),
  the span against GetCharEdges' working edges (left a5-0x3564, exclusive
  right -0x3566) and the burst X (left - 199 flying right, right - 215
  flying left, i.e. drawing left + 8 and right - 7) agree with
  `fireball_hits` and `Final.advance_fireball`. One port exception: the
  original writes that burst X in his room's coordinates without moving
  the fire's room word, so a hit across the palace's middle bursts 510 px
  away (off screen); the port subtracts the offset and bursts it at him.
- 9:25d0 moves the view room (a5-0x4fc4) to the burning Jaffar's room. The
  original therefore never lets him burn out of view; the port has no
  separate view room and keeps its exception that a burning figure
  (SEQS 230) finishes out of view, so the victory stays reachable.
- The native burst X is written in Jaffar's room's coordinates; the port
  keeps the fire room's coordinates (port exception, same picture).

`tests.test_final_magic` checks the initial state 2, the throw-time wall
(column 2, X 124, sound 259, reset 265) and the off-screen reset 258.

## Native probe of the defeat and the room-11 laugh (2026-11-16)

`python -m tools.probe_final_defeat` runs two original pieces over LEVL
2013:

- GenCtrl 6:0780-07a2 and 9:0062 for a dead type-0 Kid: ALIVE 0-12,
  native rooms 1-14 and a rebirth bank (a5-0x5018) present or not, 364
  cases. SetSeq 6:0006 and AnimChar 4:2c0c are supplied and recorded. In
  the 78 cases that move him, the view room and his room become 11, column
  6, row 2, X 513, Y 352, SEQS 71 and five AnimChar calls; in the others
  nothing is written. The port's gate is now `final_magic.defeat_moves`
  (ALIVE above `DEFEAT_DELAY` 6, a rebirth point, not already in the room).
  The shadow's 6:07a2 branch and other levels are outside the probe.
- InitOpps 6:2d64-2d9e for a record at zero cursor: actor types 0-9 and
  SEQS 0-255, 2,560 cases, AddSound 5:4d84 supplied. Only a type-6 record
  in SEQS 197 keeps it and laughs (261); other type-6 records take SEQS 2,
  other types keep 22 or take 77. The port's rule is now
  `opponent_records.fresh_sequence`. Type 10 (handled before 6:2d64) and the
  record's other fields are excluded.

No difference was found. `tests.test_probe_final_path` rejects an ALIVE
bound of 5 and a laugh for every type.

### Native probe of the fire (2026-11-16)

`python -m tools.probe_final_fire` runs 9:2880 (the throw, with its wall
test 9:25e4) for 1,000 cases and 9:27a0 (one frame of flight or burst,
with 9:25e4 and the end at 9:2838-2850) for 4,000 cases over LEVL 2013,
GetRow 4:3afa included. Supplied and recorded: AddCharX 4:2bae, ReadCell
4:27ee with IsWall 3:4ef2 over a synthetic wall map given to both sides,
AddSound, PrinceResetSnd 5:5252, PoPSetPalette 3:508a and AddObject
5:2914. The cases cover flight in both directions at speeds 1-26, bursts
and their end, walls ahead (aligned bursts, sound 259 and reset 265), a
fire in native room 0 (reset 258), an ended fire, and a weak Prince's CTBL
2000. X, speed, state, room, row, the calls and their order agree with
`throw_fireball`, `fire_hits_wall`, `advance_fireball` and the palette in
`Final.advance_fireball`; no difference.

Excluded: the drawing and side transfer 9:23a8 (the original moves the
fire into the view room when it enters it and keeps the room while it
leaves, reading the side room's cells through ReadCell's columns 10 and
up; the port moves it when it leaves a room), the fire's Y, the drawing
width's source (the probe gives 9:25e4 the port's width; at the throw the
original reads the previous fire's last width) and the hit 9:24ee.
`tests.test_probe_final_path` rejects the old state 0 and a wall hit
without the 265 reset.

## Native probe of the lie-down (2026-11-16)

`python -m tools.probe_final_body` runs 4:1f1e (the shadow's Down near
the body) with IsShadowBlinkOn 4:24b2 over LEVL 2013: 6,000 cases of
shadow and body X, facings, rows and the shadow's pose. GetKidIdxAsOpp
4:2442, the record load/restore 4:3286/3312 (the probe writes the body
into a5-0x5094) and AddCharX are supplied. The return, the shadow's X and
facing are compared with `Final.crouch_sequence`; the native Y - 1, the
copy into the saved Prince record and a5-0x503e are excluded.

One difference was fixed: when the shadow turns to face the body
(4:1f50-1f60, AddCharX(6)), the original keeps the distance measured
before the turn. The port measured again, which is the same except in
pose 185, where 4:24b2 drops its 6-pixel facing term: a lying shadow
facing away moved 6 pixels too far. `tests.test_final_magic` checks that
case.

## Shadow fall and retry (2026-12-02)

The supplied Macintosh recording shows the transformed Shadow running off
the second chess room (native 5), leaving that view in place, then
returning to the body in native 4 before the bedroom (native 11). The
body has four empty hearts. Retry returns to room 4 with twelve full
hearts. The supplied former port capture cuts into other rooms during the
fall, skips the bedroom, and retries on the tower roof with four hearts.

`python -m tools.probe_final_shadow_fall ../PoP2-Mac-Code-Recovery/resource_forks`
runs original FrameAdv (2:6224) with raw keys and the preserved LEVL 2013.
The fixture starts the Kid after the spell, standing on native room 4
row 1 with 12/12, and calls SaveRebirthPtStatus (2:1674) with slot 2.
Input and services reuse the crossing/duel harness: resource lookup and
allocation, Toolbox geometry, QuickDraw random, palette and audio/display
endpoints, plus EraseKidMeter (3:4902) and QuickDraw EraseRect. The route
itself executes the turns, body creation, run, jump, room 5 entry and fall
in the executable. It uses seed 1 after the rebirth save. No rasterization
or playback timing is compared.

CutChar (6:4caa-4cd0) refuses the down links of native rooms 3 and 5 in
environment 6 for the working Kid, including actor type 1. ReadCell
still resolves links when Falling checks a floor. In the native room-5
replay, row 3 is reached at update 124 (Y 360), Y passes 730 with the
Shadow alive, and update 140 reaches row 11 at Y 1341. The next update
enters the out-of-screen path (4:3788, FrameAdv 2:6468), sets method 3
(4:374a) and calls CutToKidRoom (4:2338), which transfers the reduced
capacity and pending damage to the abandoned body. The same update
presents the room-4 body, pose 185 and 0/4. The rebirth pointer and its
saved capacity of 12 are intact. The original shows the bedroom at
update 149. Calling 2:1922 and 2:5cf4 with the same snapshot requests
room 4, row 1 and sets 12/12. The probe calls these retry routines
directly. The port regression presses Space through the window handler.

The port uses the Kid's vertical cut for the Shadow and returns to the
body through room entry without resetting death state, audio or rebirth.
The hidden route through both chess rooms rejects the earlier transfer to
native room 9. Recovery-counter and retry-X comparisons still differ:
the port's existing Final defeat control can admit the bedroom on the
update that reaches counter 7, and its general retry placement uses the
checkpoint anchor (X 226 here) while the probe's SetKidDefaults has
applied the saved facing's ten-pixel adjustment (X 216).

## Shadow landing in the spider room (2026-12-02)

In the new pair of recordings, the Shadow runs left from the first chess
room (native 4) and enters the spider room (native 3) below it. LEVL 2013
links 4 down to 3; CutChar (6:48f2) allows the normal downward cut and
subtracts 360 from Y. The veto at 6:4caa applies to a departure downward
from 3 or 5. The second chess room (native 5) has a stored down link to
native room 9, whose three rows contain only a left wall and nine spaces.
It shares the spider view's backdrop and provides no landing floor. The
room-5 fall and return to the body follow the void rule described above.

`python -m tools.probe_final_shadow_fall ../PoP2-Mac-Code-Recovery/resource_forks --landing`
uses the same FrameAdv endpoints as the room-5 replay. It places the Kid
at native X 484 (port X 277) in room 4, row 1, with 12/12 after the spell.
Seed 1 and the turn inputs produce type 1 with 4/4. Holding Left from
update 53 starts the fall at update 69. The cut occurs at 76 into row 0
with Y 102 and velocity 54. On update 80 the Shadow lands in room 3,
row 2, at port X 116 and local Y 346 with 4/4, ALIVE -1, pose 107,
sequence 17, zero velocity and cue 296. The port's hidden input route
matches the 12 sampled falling and landing updates for position, room,
row, velocity, pose, selected sequence and life. Rasterization and audio
device timing are outside the comparison.

HitFloor (6:0348–0356) bypasses the hard-impact damage path for actor
type 1 at speed 50 and above, including the usual fatal speed of 63.
It selects the unarmed landing (6:036a–0394) and queues cue 296
(6:03a2). The old port used the NPC death path and selected pose 185.
The regression reaches the landing through real turn and movement inputs
and verifies that the abandoned body remains in room 4.

Falling also skips the loose-floor impact damage call for type 1
(6:0214–0234), after the floor release (6:01ee–0210) and before halving
velocity (6:0236–0244). The same command executes the bounded impact and
DecLifePts (4:34f2) with supplied working actor, slot, speed and life. It
starts after the release and stops before the Y write. It supplies no
routine endpoints for this part. At speeds 49, 62 and 63, the Shadow's
queued life delta is 0, the Kid's is 0, 0, −4, and the guard's is −4 in
all three cases. All nine cases halve speed. A separate port fixture
checks that the loose floor is released on its tile update and the Shadow
continues falling at speed 31 after striking it at 63.

## Whole-route regression (2026-11-16)

`tests.test_final_whole_route` plays level 14 in one hidden scene with the
opponents on and real keys: the roof and window to the spell scene (NIS 5),
native room 4 en garde and the sheathe, native rooms 5 and 6, two false
Princes struck with the sword, the climb into the palace, eight standing
turns into the shadow, the cast and NIS 11 starting. The third false
Prince is supplied (the port's own `combat._hurt`): its platform leaves no
room to draw the sword in front of it. The fourth then shimmers away and
becomes the palace's Jaffar on row 0 of native room 8. The route's room
moves were found with `tools.audit_temple_routes.Search` on level 14,
with its settle extended to wait out the spell scene and sheathe.

The route found a port fault: a slow fall onto an engaged opponent's row
(FrameAdv's bump, `Combat.choose_player_bump`) set the Prince on the floor
in SEQS 46 but left `TerrainMotion.falling` set, so he stood frozen in
pose 15 and every key was ignored. SEQS 46/47 open with -7 5 (animation
state 5); the scene now ends the fall there. Without the change the test
fails at the second false Prince.

Not covered: the level-13 exit and NIS 3 before it, a real AudioEngine,
the Hall of Fame page and the return to the introduction (they have their
own tests), and the variants listed in the queue.

## The bump's opponent types (2026-11-16)

FrameAdv's bump 2:6c64-6daa reads the opponent copy a5-0x5094: its type
(+8, -0x508c) must not be 6, 11, 7 or 8; type 12 is excluded in poses
179-235, type 4 in pose 206 and type 2 in SEQS 110 (2:6cb4-6d0a). The
port only had the SEQS-110 test, for every type, so the Prince bumped into
the false Princes and the palace's Jaffar (actor 6). Now he passes through
them, as in the original (`combat.bump_opponent`,
`tests.test_combat`). The whole-route test relied on the old bump to stop
on the second false Prince's floor; it now climbs down (`descendR`) instead
of leaping, and passes.

The same pass found a second difference: the port's Collide counted every
opponent as armed (SEQS 64/65 bumps), standing in for HitFloor arming them
on landing (6:038c). HitFloor 6:036a-0374 leaves actors 1 and 6 unarmed,
and Collide 4:58a6/5910 reads the armed word, so the palace's Jaffar now
bumps a wall unarmed (SEQS 46/47). With the old rule, a Jaffar that
followed the Prince down to row 1 bumped into pose 171 en garde, which
9:16fe's face-and-cast (pose 15, 1-14 or 49-56) never leaves.
`tests.test_final_path` covers both (each fails without its change).

`tools.probe_bump` runs FrameAdv's bump 2:6c64-6daa with CharDistance
4:49ee and AddCharX 4:2bae in Unicorn over LEVL 2000 and compares it with
`choose_player_bump` called without a previous X: 8,000 cases (569 bumps:
SEQS 46, 47 and the 246-261 shift), no difference. Supplied: SetCharFloor
4:31fa, JumpSeq 6:0006 (its SEQS recorded) and 4:2c0c (the new SEQS's
first frame, stubbed on both sides). Excluded: the port's one-frame sweep
and its own gates (`controls_locked`, `targetable`, a running SEQS 46/47).
The earlier opponent test (SEQS 110 for every type) is rejected
(`tests.test_probe_bump`).

Open (answered 2026-11-17, see "Whole-level exploration" below): with the
Prince standing still against the wall on row 1 of native room 8 (written
"room 7" here at first) and Jaffar just behind him, 9:16fe selected SEQS 13
at each bump's pose 50 and the next step bumped again, so he never cast.
The bump itself was the divergence: the Kid's Collide is not an opponent
routine.

## Whole-level exploration (2026-11-17)

`tools.explore_final_level` replays `tests.test_final_whole_route` with the
opponents on, keeps a snapshot after each move, and plays random episodes
from them: the route tool's macros, sword moves, waits, a changed life (1,
2, 3 or 12) or a lost sword, with a save and load now and then. After each
move it checks exceptions, a Prince who never comes to rest, a cutscene
that never ends, the opponents' bookkeeping (each figure listed once, in its
own room, row 0-2, X near the room), the life range, a death that offers no
retry, a failed save or load, and a final Jaffar who repeats a cycle of
frames while the Prince stands still. Each finding records the snapshot,
the change and the moves (`--replay` plays them again). Findings are faults
to explain against the code, not divergences in themselves.

About 120,000 moves in nine runs, plus runs that start only from the palace
with no sword, found three things.

### Turning on the spot (native)

With the Prince standing between Jaffar's two turned positions, Jaffar
turns forever. 9:09ca compares raw X (the Prince's X against Jaffar's,
both working X), and SEQS 5's turn moves him: pose 5 flips him, then -5
and 12, a net +9 in his new direction. A Prince within those 9 pixels is on
the other side after every turn, so 9:09ca selects SEQS 5 again, and he
never reaches the spell's pose 15 facing the Prince. Nothing in 9:16fe
breaks the cycle; the port keeps it
(`DecisionTests.test_a_prince_between_his_two_turned_positions_keeps_him_turning`).

### A fall through a floor gap (fixed)

A Jaffar who ran off row 2 of the palace's left view stayed in that room's
list with row 3 or more, where 9:16fe went on steering him. In the
original, UpdateOppInfo 6:30b0 tests IndexCell 4:29d8 for each opponent
record; a cell outside the room (30) calls Cut 6:472a, which moves the
record to the neighbouring room in any direction, down included
(AddOppToRoom 6:358e, RemoveOppFromRoom 6:3462). The row word is GetRow
4:3afa of Y, not the row a fall would land on. Native room 7's row-2 gaps
lead to room 6, the copies' room. There 9:08e8 chooses the controller by
the record's room, so the copies' controller 9:1526 runs for him (the port
had kept 9:16fe). SetSpecialOppInfo 6:3432-343e calls JaffarUpdateOppInfo
9:185a for every type-6 record it saves, whatever the room, and 9:185a
never writes the room word: in room 6 he is placed in place, standing at
the position's X. When the Prince is in room 6, 9:1526 sends the last
figure back to the palace with SEQS 240, and 9:19fa keeps his path words
(+0x1c-0x20; it clears only +0x22).
`PalaceSceneTests.test_a_fall_through_the_left_views_floor_ends_in_room_6_and_back_at_the_start`
fails on the previous code (he stayed in room 7 at row 3).

### Row 1's wall (fixed)

The row-1 cycle of 2026-11-16 (SEQS 47, then 9:09ca's STOP 13 at pose 50,
whose step bumps again) came from the port's Kid-like wall bump. FrameAdv
runs the Kid's barrier routines only in the Kid's pass (CheckBarr 4:4e34,
CheckCollide1 4:54da with Collide 4:5738 and GroundBump 4:5868, at
2:6396-639e). The opponent pass 2:65da-6602 runs Move 4:341a/3464, LoadFrame,
SetupSword 3:0ac8, GetCharEdges 4:5cbc, then (unless a5-0x5046 is 9)
EnemyCollide 4:62b0, CheckGateForOpp 4:5ffc, CheckFloor 5:1202 and
CheckPress 5:127e. EnemyCollide leaves at 4:6310 unless the armed word
a5-0x503c is 1. The palace's Jaffar is never armed: segment 9 writes the
word only in FinlGenerateOpp (9:04dc, room 3's generated copies), the Kid's
reset after NIS 5 (9:05ee), the copies' controller 9:1526 (1 at 9:1696, 0
at 9:16b0) and 9:16fe's dissolve (-1 at 9:17a0, the Prince's), and HitFloor
6:036a-0374 leaves types 1 and 6 unarmed. So he meets
no wall at all. The 2026-11-16 note that "Collide 4:58a6/5910 reads the
armed word" for him was wrong: those addresses lie in GroundBump, a Kid
routine.

`RooftopPhysics.advance` gains `barriers=False`, which the final Jaffar
passes; other unarmed opponents keep the port's swept correction
(a documented safeguard, see [opponent barriers](opponent-barriers.md)).
CheckGateForOpp still runs for him. In the same scene he now runs off row
0, lands softly in row 1 (HitFloor 6:0394, SEQS 17) inside the wall column
at port X 491 and stays crouched at pose 109: route 3 with prev 0 (9:136e)
acts only on poses 15, 7 and 11, and 9:0ba6 refuses a crouch, so he
neither rises nor casts until the Prince leaves the view and 9:185a places
him at his position. That outcome follows from the code read here; it was
not seen in an emulator.
`PalaceSceneTests.test_he_passes_through_and_meets_no_wall_unarmed` replaces
the bump test and fails on the previous code (SEQS 47).

### A player's timing (2026-11-17)

`--raw` mixes bursts of raw keys into the episodes: one of fourteen keys or
pairs (L, R, up, down, shift, Ctrl and their combinations) held for 1-18
ticks, then released for 0-9 (`key:R+up:7:3`, replayable like the macros).
Four 25-minute runs at `--raw 0.5` (seeds 101-104) played 28,894 episodes
and 167,169 moves, 21,573 deaths among them, each followed by a retry. They
found only the native turning cycle above, five times: period 18, SEQS 5
alone, with Jaffar on rows 1 and 2 of the palace's left view within 9 pixels
of a Prince left there without a sword. No exception, unsettled Prince,
endless cutscene, bookkeeping fault or failed save or load.

Not covered: the raw keys are random, not a player's intent, and the macros
still carry the route; rooms 1-5 were explored with the opponents the whole route
leaves alive; the level-13 exit, the Hall of Fame and audio are outside it.

## Room 6 recording comparison (2026-11-29)

Both captures show the Prince entering from the chessboard, striking the
two upper copies and the bottom copy in the successful visit, then leaving
upwards after the middle copy dissolves by itself. The recordings contain
no input trace. The first visit in each returns to the chessboard before
the room is cleared. The room artwork, actors, and route are corroborated
by the captures. Variations in facing and input timing make their wall-clock
times unsuitable as exact game deadlines.

- The Macintosh's last shimmer begins around 38 s. The audio matches
  JafPoof and drops to silence before the climb out of the crystal room.
  In the port capture the shimmer is around 37 s and the room theme
  continues beneath it. SEQS 240 plays nine pose-15 frames, then callback
  270 and a link to SEQS 196. AnimCharTap 4:3166-317e sends 270 to AddSong
  5:4d58 and 260 to AddSound 5:4d84. Flush 5:5122 resets the previous song
  handle at 5:5174 and starts the new one at 5:51ae. The port now queues
  270 with the other final combat songs. The dissolve effect 260 still
  plays in parallel. An empty room 6 does not ask for Crystal again.
- PrepCut calls KeepTime at 2:5374 and InitOpps at 2:5394. Native LEVL
  2013 has nine room-6 crystal cells (9, 11, 12, 14, 16, 17, 20, 24, 28).
  The scanned left edge has no crystal and there is no lower room.
  TriggerFinlCrystal 9:2068 takes Rnd(40) for each wait before 6:39a2
  takes Rnd(1) for each of the four facing words. AnimTrobs runs at
  2:6230 before the cut, so the new waits first advance on the next
  tick. The port now follows this order on a real cut and prepares the
  same waits before drawing facings on a developer warp.

The native tests used LEVL 2013, environment 6, CUST 4125 of kind 28,
and four initial type-6 records. In 64 entry traces, the Unicorn runs
of 9:2068 and 6:3972 matched the crystal words, inclusive Rnd bounds,
and facing words against the port for four wait schedules and every
initial facing combination. Entry applies the statically traced call
order. Rnd results, AddTrob and palette loading were supplied.
Five runs of AnimCharTap and 5:5122 checked the queues with/without
an active song, with an earlier pending song, and with Music off.
Effect arbitration, resident audio handles, and the sound manager's
reset and play endpoints were supplied. PCM/MIDI synthesis, native
FrameAdv as a whole, and the exact QuickDraw dirty rectangles remain
outside these checks.

The existing copy controller probe passed its 6,000 scenarios again.
A second run used the 352 actual Kid FRAM 25001 records' flag words
in place of the shared synthetic flag table. It matched all 6,000
scenarios and exercised 545 strike decisions and 213 turns. The other
supplied endpoints and the shared opponent/saved Prince record remain
as documented for that probe. The existing scenery and clone probes
also agreed in 2,326 and six cases respectively.

Two bounded probes extended that coverage. In 128 calls to 9:090e,
every killer slot and every idle-pose subset left the killer alone
and selected SEQS 240 only for the other idle type-6 figures. The
record load, store and sequence selector were supplied. In 72 calls
to RemoveChar 4:48f8, the relocation ran only for native room 6,
SEQS 240 and the saved Prince's ALIVE below zero. 9:19fa presented
facing -1, X1132, Y-254, column 17, row -3 and SEQS 2 to the update,
and cleared record word +0x22. Record lookup, JumpSeq, AnimChar,
UpdateOppInfo, sprite hide and retargeting were supplied. The probe
checks the transfer inputs and gate. The hidden replay checks the
port's actual destination after rebasing.

The hidden-scene route starts on the room-5 floor next to the cut and
uses timed key presses with a fixed gameplay seed. No hits, copy poses,
or transfers are supplied. It kills cells 3, 7 and 25 in order, hears
one JafPoof on the song channel and four dissolve effects, sees the
cell-14 copy transfer to native room 8 (native X622), and climbs into
native room 7 with all three life points. The previous port failed
the song assertion with Crystal still playing. The entry regressions
check real crossing timing and the RNG draw order on both visits.

### Room 6 crystal background restoration (2026-11-29)

The user's screenshots showed the small crystal stars still visible between
flashes. In five-second excerpts of the supplied second visits (Macintosh
39.25-44.25 s, port 37.75-42.75 s), registered screen samples show the original
crystals returning to the underlying art between flashes. The port keeps the
small CUST 4125 record-8 star even while the cell waits for its next flash.
The raw wait schedule and sprite positions were already recovered correctly.

The earlier inference confused a draw mark with background restoration.
AnimFinlCrystal 9:1ec8-1ee6 clears the active bit and sets the new wait without
marking a new draw. DrawFinlCrystal 9:1f76-1f9a skips the inactive word.
In CUST 4125 the four flash records (8-11, SHAP 4133-4136) have word
+0x1a = 1. DrawBFItem 3:2f70-2f82 uses that word to call AddCustomPiecePeel
3:0f90, which requests a mode-1 rectangle save through AddPeel 3:0384.
CheckAddDRect 3:335e calls Peel before drawing the new frame. Peel restores
the saved rectangle through 3:05cc and drops that record at 3:067a. There is
no new sprite to draw during the wait, even if the Prince stands still.

An isolated native CPU probe ran DrawBFItem up to 3:2f88, AddPeel and Peel
using LEVL 2013 (environment 6), CUST 4125 (kind 28) and a supplied draw
command and rectangle. It observed the save, next-frame restore and
record removal for all 36 combinations of four sprite records and nine
positions. Nine ordinary CUST record-1 controls made no save. The clip
intersection and QuickDraw region/clip services, SaveRect, RestoreRectKeep
and AddDRect were supplied. Capture comparison and hidden port tests check
visible pixels. The CPU probe checks the queue and calls.

The port composes room 6 from each crystal's current word in both drawing
layers. Old saved drawing words are ignored in this room. The gameplay
pixel test checks all nine crystals over the five flash frames, the clean
background while waiting, and the following flash. The previous renderer
fails on the first waiting frame. The 2,326-case native scenery probe
still agrees on the original timing, drawing records and redraw marks.

The later [System 7 campaign comparison](flame-campaign-visual-replay.md#nis-3-the-roof-and-the-path-to-the-palace)
captures the edge of SHAP 4136 on cells 12, 28 and 14. The star reaches
outside the cell, but 9:202c → 3:246c–2486 intersects it with the current
cell clip. The port now does the same. Three visible row comparisons
reject the former spill and preserve the active glint inside its cell.

### Jaffar's palace crossings (2026-11-29)

In the paired playthroughs, the Macintosh Jaffar clears the lower jump
from native room 8 to 7 and is already on the landing when the Prince
follows. The port's figure froze on SEQS 4 pose 40 at the left edge of
room 8. The hidden scene reproduced the freeze at port room 6, X499,
with the Prince still in port room 7.

- FrameAdv calls CutOpponent at 2:62a8. The check in 6:429c-42a2 skips
  UpdateOppInfo when the actor's Y is below 730. Crossing the side at
  palace height therefore leaves the live record in the Prince's bank.
- For a player cut between the two palace rooms, 6:4546-4580 takes the
  type-6 and environment-6 branch straight to TransferOppInfo (6:4606,
  6:3304). It rebases the live X by 510 and writes the current sequence
  and cursor. JaffarUpdateOppInfo 9:185a skips relocation in either
  palace view, so the path words are carried over.
- When Jaffar starts in the side bank, CheckSideRoomsForVisibleOpps
  6:2fe8-300a admits room 7 or 8's kind-3 record in environment 6 even
  if it fails the normal X threshold.

`python -m tools.probe_final_palace_banks` runs 12 original CPU cases
using LEVL 2013 (environment 6) and the original links in both
directions. It moves kind 3 at X622 and X488 to X1132 and -22
respectively, and leaves identical kind-0 controls in the source banks.
At Y340 and 729, the live slot and LEVL bytes stay unchanged. At Y730
the execution reaches 6:30b0, where the probe stops. The 8→7 and 7→8
player cuts respectively rebase X196 to 706 and X727 to 217 and preserve
the sequence, cursor, path words and Y. The probe supplies the active
slot and cut globals. It excludes FrameAdv and InitOpps' record reload.

The port still normalizes physical X for terrain and rendering as Jaffar
crosses. AutoCtrl reads the same position in the Prince's room
coordinates, and the animation keeps running through both sides. That
also lets an older save resume a figure whose bank was cleared at the
edge. A hidden scene turns into the shadow via real controls and places
it at successive approach zones. Jaffar takes the lower jump into room 7,
climbs its ledges and takes the upper jump back to room 8 before the Prince
changes views. A second scene supplies the positions for a cast from room
8 into room 7 and verifies the fire hits and starts NIS 11. The whole-level
replay also drives the shadow with keys from the upper landing down the
right ledges and casts left across the lower jump into room 7. The port
kept the current camera until the cutscene in this version. The bounded
probe left the full native animation and terrain scheduler for later.

The original controller can turn back while fleeing as ShadowInRange
9:1954 changes the choice of route. With the Prince unarmed or the shadow
weak, 9:09ca turns Jaffar to face him before casting. SEQS 5 shifts X by
nine pixels in the new direction, so a Prince between those two final
positions can cause repeated turns. The existing decision regression
already covers that case.

### The false Prince's sword on the fatal strike

In the paired recordings the Prince enters from the chessboard, jumps to
the middle landing, then drops to the lower figure's right and starts to
rise. The lower figure turns, draws and strikes from behind, and the
Prince dies from the single hit. The hit flash appears near 6.13 s in the
Macintosh capture and 7.93 s in the port. The remaining figures shimmer
and the view later cuts to the bedroom in both. The Macintosh shows the
blade from wind-up through SEQS 92's sheathing poses. The earlier port
drew the same attacking character poses without the blade.

- AutoCtrl 9:164c-1664 tests the behind position and can turn the figure.
  9:1686-16a2 moves him forward 15 pixels, sets ARMED and selects SEQS 75.
  CheckStab 6:52b8-52ca applies the type-6 fatal damage. The pose-171
  branch at 9:16a6-16be clears ARMED before SEQS 92 plays.
- LoadFrame 4:2a8e and SetupSword 3:0af2-0b14 use the Kid frame and
  attachment tables for actor 6. The opponent pass 3:09d2-0a36 queues
  an AFRM type-1 attachment when mode is other than 5, independent of
  ARMED. The sheathe can therefore still carry a blade. At 3:0e14-0e84
  it applies the signed horizontal and vertical offsets from the body
  drawing point and adds a separate kind-9 object behind the characters.
  The ordinary sword library is SHPL 1000, with CTBL 1006 in environment 6
  (3:5aaa-5ac2 and 3:5ada-5aec).

`python -m tools.probe_final_clone_frames --swords` compares both
facings, mode 0 or 5, and both ARMED values for 25 native poses at
X547/Y346 in LEVL 2013. It runs LoadFrame, SetupSword and the opponent
sword branch with original FRAM and AFRM handles. The mode is supplied
after loading to isolate the draw gate. SHAP size lookup uses the
original headers. SectRect, AddCharObj and MarkBufsForRect are supplied.
The comparison checks admission, object kind, blade library and index,
and the sprite rectangle. The original dirty rectangle includes one
extra row above the sprite. Resource Manager loading, native rasterization
and the full FrameAdv schedule are outside this probe.

The hidden play test lets the lower copy attack through normal input
while the Prince is rising from a crouch. It checks the painted thrust
pixel, the wind-up and sheathe rectangles, and no sword in the clear-hand
pose or laugh. In gameplay the blade joins the existing object sort and
has its own foreground redraw rectangle.

### Room 3 copy appearance and disappearance

The paired room-3 recordings show a red swirl on the upper landing as a
copy appears at about 13 s on the Macintosh. It is missing when the upper
copy appears at about 15 s in the port. The Macintosh also shows the swirl
over the fallen lower copy at about 35 s. The Prince briefly passes behind
the right-hand rock in both recordings.

- LoadFrame 4:2a8e loads the type-2 Guard FRAM and AFRM records.
  SEQS 238 poses 230–241 and SEQS 239 poses 242–254 use AFRM type 6.
  Some of the FRAM records have no body shape. The port was ignoring type 6
  and also returned early when the body shape was absent.
- SetupSword 3:0ac8 sets the drawing point and palette offset from the
  actor. The opponent branch 3:0a36–0a4a calls 3:0dca to add the type-6
  attachment from library 3 as a kind-9 object, with its own rectangle
  marked through 5:19f8. AddFCharX 4:2bda applies the signed horizontal
  offset in the actor's facing. DrawObjs 3:3a80–3b06 draws the linked
  attachment immediately after its body. The port paints both in the
  same layer and includes the attachment rectangle in the foreground mask.
- The constructor at 9:04e0–04ee selects SEQS 238 and advances it to
  pose 230. FrameAdv calls the environment hook at 2:628c/62d0, after
  the opponent pass, and FinlWatchOpps 9:0654 reaches the spawn check via
  9:0874. The port previously ran generation before the opponent pass,
  advancing copies to pose 231 before their first draw. Room-3 generation
  now follows the combat pass, including on the frame SEQS 239 removes
  a record.

A local probe ran 216 cases of the original frame and object setup with
LEVL 2013, guard poses 230–254 plus two ordinary corpse poses, both facings
and the four spawn positions. Original FRAM/AFRM handles and the palette
offset were supplied. SHAP size was supplied from the original headers.
SectRect, AddCharObj and MarkBufsForRect were supplied. The drawn cases
agree on object kind, library, shape and sprite rectangle after accounting
for the extra row in the native dirty rectangle. Resource Manager loading,
rasterization and the complete native FrameAdv loop were outside the
probe. The hidden-scene regression checks rendered pixels with and
without a body sprite, the first pose on birth, and removal followed by a
new copy. The recordings provide no input or RNG trace for duel timing.

### Dropped flask animation and health

The room-3 guard drops were stored both as a tile override and as a flask
phase. The phase update skipped every tile override, so a dropped flask
stayed on its first bubble image or stayed quiet. Visible overrides
with tile kind 10 now advance. A consumed flask has tile kind 1.
FrameAdv 2:6230 steps AnimTrobs before the opponents can create a drop.
The port advances existing flasks before placing new ones, so the first
draw uses TriggerFlask's rolled phase and the next tick starts the cycle.
The custom foreground is drawn after the flask by 3:2598–26c6.
Room 3 has only the two CUST pieces in its front pass. Applying their
existing masks to dropped flasks keeps the bottle and bubbles below
the rocks. At some positions on the upper landing, only the rising
bubbles are visible.

FinlCheckDeadOpp 9:0108–0162 uses a draw of 0 for no drop, 1 for a small
flask and 2 for a mega flask when the death cell is eligible. For the
Prince before transforming, DoPickupEffect 4:4640–465a adds one point
up to his maximum. Branch 4:465c calls 2:53f8–5428 to increase the maximum
by one (up to 12) and refill it. The refill applies at maximum capacity
too. At 5 of 12 a small flask gives 6 of 12 and a mega flask gives 12 of
12. At 5 of 10 the mega gives 11 of 11.

A local probe ran 5:1ce8 and 5:13ec with both kinds, all 27 initial
rolls and all 28 steps (1,512 comparisons). Rnd, AddTrob, the visibility
check (5:11e2) and RedrawFlask were supplied. The comparison covers the
kind and phase bits. The port retains the upper foreground flags. The
same probe ran 156 type-0 drink cases in 4:45dc and 2:53f8 with every
positive HP/maximum pair through 12, supplying AddSong and comparing
the native pending health delta to the port's applied effect.
The hidden test generates a drop by advancing a dead copy, sees its
bubbles and drinks each kind through the normal controls. Another local
comparison ran the original full-room drawer at all 13 eligible floor
cells, both kinds and phases 0, 8 and 11. All 78 matched the port's
flask compositing over the same base. The original drawing commands
and the port use the port's SHAP decoder in this comparison.

DoPickupEffect 4:45e4–45fe tests the current actor type when the sip
event fires. A type-1 Shadow receives the small flask's usual healing.
The mega flask is collected and drunk as usual (6:1576–1596 and
SEQS 78), but applies neither healing, extra capacity nor the healing
song. A local probe checked 468 type-1 cases across all six flask kinds
and every positive life/capacity pair through 12, supplying AddSong
and comparing the pending life delta, capacity and cue. The hidden
room-3 tests use eight rapid turns followed by normal pickup. The mega
flask is consumed at 3 of 4 and leaves both values intact. The small
flask raises 3 of 4 to 4 of 4.

Before any healing as the shadow, a direct cast needs 11 *current*
points before the rapid turns. Five points are spent on turns 4–8
(4:1fb2) and three while the body falls (6:0bcc). The cast requires more
than two (9:2674). In a hidden scene, 10, 11 and 12 became 2, 3 and 4,
respectively, with Ctrl casting in the last two cases. A separate hidden
run drank the room-3 mega flask at capacity 10, warped to the palace
with capacity 11, transformed and cast with the usual inputs.

### Room 3 combat frame comparison

Run the deterministic comparison from the repository root with the local
Macintosh resource forks and the port assets installed.

```powershell
.venv\Scripts\python.exe -m tools.probe_final_room3_duel ..\PoP2-Mac-Code-Recovery\resource_forks --output rendered\room3-combat-trace.json
```

The original runs CODE 2:68c0 ResetFrameVars and 2:6224 FrameAdv in
Unicorn. The port runs its normal frame loop in a hidden Tk scene. The
probe checks LEVL 2013 (kind 6, level 14, opponent set 0), supplies
original Kid/Guard animation banks and original resource handles, and
records the source hashes. The native keyboard endpoint (2:55d2) supplies
raw horizontal, vertical and modifier words. Native keyboard sampling,
controllers, AnimChar and combat run in CODE. The other supplied services
are those listed by the crossing harness in
[probe_crossing_frame](../../tools/probe_crossing_frame.py), including the
seeded Rnd implementation, resource/handle operations, drawing/palette
and audio endpoints. Sound requests are recorded on the native side.
The scope is simulation state at each tick. Pixel output, sound playback,
wall-clock pacing and the spider hazards are outside the comparison.

Both runs place the Prince at local X=200 on the upper floor and start
with seed 1. The first copy is generated by each engine. Across all
13 frames, the Prince and first copy match in pose, current and selected
sequence, room-relative position, facing, action mode, sword flag, HP
and HP cap. The guard plays 230–241, then displays 166. The port consumes
an extra background RNG draw on birth frame 5 in this fixture. Before the
duel, both runs place the unarmed Prince on the lower floor 70 pixels to
the left of the copy, give him 8/8 HP, and reseed to 23. The first Ctrl is
supplied as a held key at the frame boundary because a Tk Ctrl event can
advance the draw pose immediately between ticks. Subsequent keys use the
port's normal handlers. The trace also records both guard counts.

With Ctrl on duel frames 0, 14 and 24 and Up on frame 12, all 32 duel
frames agree on the measured state and RNG draws. The Prince and guard
draw and change sides, the guard lands a hit on frame 26, and the Prince
drops from 8 to 7 HP. A second copy appears on the same frame in both
runs. The trace measures the first copy's pose throughout.

On the 5956e33 baseline, adding one Up pulse on duel frame 21 leaves the
first 22 frames in agreement. On frame 22, the native Prince enters DoBlock (6:282a, caller 6:255a)
with the previous pose 157 in SEQS 245. The pose check at 6:2844–2864 and
6:28c0–28d2 refuses the block. The animation step then emits pose 158
in SEQS 227. The port runs its armed dispatch again after it has advanced
to pose 158 in SEQS 227 and emits block pose 169 in SEQS 62 in the same
tick. That is the extra dispatch in ScenePrototype's frame loop, after
its sequence runtime emits pose 158. The original guard starts its strike
at pose 168 (SEQS 58) and takes one combat RNG draw on frame 22. The port
guard instead displays pose 170 and skips that draw. On frame 26 the
original guard's hit costs 1 HP and the port Prince is still at 8 HP.
The shared combat fix now matches all 32 frames of this route, including
the hit and the second guard's birth. The extended probe also compares
the saved Up word and replays six more timelines covering release and
held-input variants. See the [protected sword pose comparison](armed-input-priority.md#defense-after-a-counter-and-protected-sword-poses).

The repeat for the recovery route matched the actor banks across all 104
birth samples and all 266 duel updates (six 32-update cases and two
37-update cases). Combat RNG draws and saved Up agreed on every duel
update. The extra background draw during birth remains in the trace.
The release and hold variants use the same birth setup, then duel seed
23 or 25 and an initial gap of 70 or 75 pixels.

The disappearance case keeps the Prince at the upper-floor start and
lets the first copy reach pose 166 in both engines. It supplies only the
copy's HP change to zero at that boundary, then ticks both normal frame
drivers with no keys held. Both select SEQS 239 at update 96 (zero-based),
display poses 242–254 on updates 96–108 and remove the copy on update
109. The native trace observes RemoveChar at 4:48f8. The Windows trace
checks the same copy's removal from the live opponent bank. This isolates
the delay and animation from the inputs and strikes needed to kill a
copy in normal play.

### Windows recovery through room 3 (2026-12-03)

The replay starts at the ordinary level-14 roof with opponents enabled.
It supplies campaign state at entry (Flame mode 13 and 10/10 HP) and
seeds the port's combat RNG once with `Random(16)`. From there the replay
sends normal movement, climb, sword, and pickup keys in one hidden Tk
scene. The same scene plays NIS 5 and continues from room 4 into room 3.
Both room-3 copies fought by the Prince and the kind-2 drop use the
game's generation rules and the resulting RNG draws. After the advance
pause was corrected, the two duels tap Ctrl on ready poses. The
retimed replay still verifies the cell-26 drop, both life values
after the pickup, the second duel and the palace finish.

| Route milestone (native rooms) | Current / maximum HP |
|---|---:|
| Room 1 roof, carrying the Flame | 10/10 |
| Room 3 lower floor after the drop from room 4, before the flask | 9/10 |
| After the lower copy dies and the Prince drinks its flask from cell 26 | 11/11 |
| After fighting the upper copy on the way out | 9/11 |
| After the two ordinary healing flasks on the room-7 approach | 11/11 |
| Room 8, after the eighth turn, with the body on the upper landing | 6/6 |
| After the body settles | 3/3 |
| After casting across the lower seam and burning Jaffar in room 7 | 1/3 |

After the second duel, the Prince leaves by the ledges on the left,
climbing through room 4's bottom platform and back onto the normal
chessboard path. In room 6 he strikes the three false Princes; the first
strike is taken a step farther back for the facing produced by this
seed. The last copy provides Jaffar in room 8. The room-7 healing
flasks repay damage from the upper duel, and the room-3 flask supplies
the capacity for the third Shadow heart. Ctrl selects SEQS 242, Jaffar
burns in SEQS 230, and the replay observes the start of NIS 11. The
route can be replayed independently with temporary test user data:

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m unittest -v tests.test_final_whole_route.WholeRouteTests.test_from_the_roof_via_room_three_life_enhancement_to_victory
```

The paired recordings and the earlier frame/object probe cover the
shimmer's appearance. The recent CPU probe compares pose timing and
bank removal with its supplied state. The Windows run validates the
complete recovery route; a continuous Macintosh input replay of that
route remains unrecorded.

### Palace turns and fire contact (2026-12-01)

```powershell
.venv\Scripts\python.exe -m tools.probe_final_palace_turns ..\PoP2-Mac-Code-Recovery\resource_forks --output rendered\palace-handoff.json
.venv\Scripts\python.exe -m tools.probe_final_palace_fire
```

The turns comparison runs ResetFrameVars 2:68c0 and FrameAdv 2:6224
against the hidden scene loop after the last copy's real room-6 transfer.
The original uses LEVL 2013, opponent set 0 and the original animation
banks. The fixture supplies the earlier losses by reducing room 6's
bank to its live cell-14 record. Room initialization and 15 updates
execute the original shimmer and relocation through RemoveChar 4:48f8
and 9:19fa. The resulting room-8 record has X622, facing −1, SEQS 2,
cursor 3, 3 HP and path words `(0, 0, 0)`. The port starts on the
chessboard in room 5 and uses ordinary keys to strike cells 3, 7 and 25,
then climb into room 7 and, for the right-side cases, cross into room 8.
The original places the Prince at the corresponding upper-floor
checkpoint and enters the room through InitOpps with the transferred
record. Both use the same starting life and seed 1 and receive the
same held direction on each update of the turns. The original's earlier
three duels and the Prince's approach are supplied. OS event delivery
is outside the turn comparison. The other services are those of the
room-3 FrameAdv harness, including the raw keyboard endpoint, resource
handles, seeded Rnd and QuickDraw, palette and audio endpoints.

- Both standing controls agree on actor, path and view state for all
  72 updates. The eight turn traces start at 8, 10, 11 or 12 life in
  each room. At update 20 (zero-based), both engines count the fourth
  turn. Native 4:1fc8 updates the word read by 9:16fe in time to flee.
  The port increments the magic state's count to four, but the
  controller's copy still holds three from the earlier controls
  phase. It first reads four at update 21. Both play SEQS 68, pose 148,
  at the beginning of the descent. In both 12-life traces, moving the
  comparison by one update matches all 51 available Jaffar actor
  samples from native updates 20–70. An additional room-8 control
  supplies the port's current count only at the call to
  `CombatEncounter._advance_final_path`. With this diagnostic hook,
  Jaffar's measured actor and path state both agree for all 72
  updates, while the Prince's transformation and body differences
  remain visible.
- The earlier prepared palace fixture in 650bc34 copied the facing
  word 255 from a static record, and the report displayed it as
  left-facing. Native 4:3a4e–3a5a uses the full signed word to index
  its direction table. Changing only the transferred record's facing
  word from −1 to 255 reproduces the crouch. At 6:0ed8 the actual
  transfer's read behind Jaffar checks room 8 column 8 and returns
  floor. The altered record checks column 7 and returns no floor.
  StairClimbing then falls through to 6:1068, selects SEQS 50 and
  displays pose 107. The earlier crouch was a fixture error.
- At update 44, the eighth turn with 10–12 life calls LeaveBody
  4:2206 from 4:204e. The original selects SEQS 2 for the Shadow at
  4:2062 and resumes the turn caller, which selects SEQS 5 at 6:1194.
  The resulting pose is 45. The port shows pose 15 and ends the
  transformation 9 pixels away from the original in opposite
  directions in the two rooms. The original's body first displays
  pose 180 and the port's displays 179. At 12 life the first body-drain
  point arrives at update 45 in the original and 46 in the port. Both
  finish at 2, 3 or 4 life from starts of 10, 11 or 12 respectively.
  At 8, both reach pose 185 with zero life and the compared Prince
  state agrees for all 72 updates.
- The trace logs the actual facing word, both turn counts, the port
  controller's sampled count, both body poses and RNG separately.
  The new setup's first unmatched RNG draw is at update 58 in room 7
  and 27 in room 8. The starting scenery phases come from the
  respective approach setups.

The fire comparison runs 9:24ee (FrameAdv caller 2:6654), GetMobTypeItem
5:293c and DecLifePts 4:34f2 on the original CPU. It supplies the working
actor, horizontal edges and a type-12 object entry in the native object
list. SetSeq, AnimChar and AddSound are counted endpoints. It excludes
the flight update, actual sprite bounds, animation, drawing and the
outer room-cut scheduler. All 2,352 cases agree with the port's contact
predicate under the supplied bounds. The cases cover both directions,
all three rows, same-room and cross-room shots, exact edge misses,
and controls for an absent or bursting fire, wrong row, wrong actor,
non-negative ALIVE and an already burning actor. On each of the 192
hits the original queues −3 life, SEQS 230, one AnimChar and cue 289.
The native burst X is in Jaffar's coordinate system while the object
retains its source room word at contact. All 96 cross-room hits write
the actor's room word as the view request at 9:25d0. At this point
the port kept the camera until NIS 11. The following comparison
follows the room request through the cut and drawing dispatch.

The hidden test starts on room 7's upper landing with Jaffar active.
Eight turns, a shot into the wall and a flask pickup use ordinary
keyboard handlers. Life goes 12 → 4 → 2 → 3. Jaffar first flees,
closes in while the Shadow is weak, then flees again after the flask
restores the glow. A second Ctrl starts SEQS 242 and costs two life.
The separate whole-route replay starts on the roof and now plays all
three room-6 strikes with keys. It then crosses the upper passage into
room 8, transforms, follows Jaffar down and ends at NIS 11 after a
successful shot across the lower passage into room 7.

### Palace turn timing and burn view (2026-12-02)

The port now samples the count in the combat phase, after the Prince
can start a turn. In the 8-life routes Jaffar lowers over the ledge
starting at update 20 just as he does with 10–12 life. At successful
transformation the standing turn continues into SEQS 5 (6:1188–1194).
LeaveBody still seeds pose 179 in the body runtime. The environment
phase steps it before drawing, so the first painted body pose is 180.
The first life point from its fall is taken on the next update.

The native handoff probe now agrees for all 72 updates of each of the
six successful turn traces (10, 11 and 12 life across rooms 7 and 8)
on the Prince, Jaffar, his path words, the view and the body's pose.
The two standing controls agree on the same state. At 8 life the
Prince's fatal turn and Jaffar's initial descent agree. After the
Prince dies the original pauses Jaffar one update at pose 106 (frame
57) before landing. The port lands on that update. The comparison
still logs different scenery RNG timing with the supplied starts.

```powershell
.venv\Scripts\python.exe -m tools.probe_final_palace_burn_view ..\PoP2-Mac-Code-Recovery\resource_forks
```

In the original, a Jaffar standing across a palace seam can still
belong to the view's active bank. In both cross-room cases, 9:25d0
initially writes the old view. CutChar 6:4940–4968 detects SEQS 230
in the first two slots and calls 9:052a. From native room 7 a column
at least 10 requests room 8. From room 8 a negative column requests
room 7. Otherwise the special branch declines the player's ordinary
room cut while the actor burns. CutAllOpponents rebases the Prince
even far from the seam. PrepCut 2:5344 sets the new view in the hit
update and InitOpps advances Jaffar from pose 50 to 51. The paired
display dispatch 2:674c enters the new room's full redraw at
2:6778. Both same-room hits keep the view and start in pose 50. The
different-row miss keeps the view and does no damage.

The probe runs the original transfer, FrameAdv 2:6224 and the display
dispatch. It supplies the Prince's start, Jaffar's contact position
and a fire already in the type-12 object list. In addition to the
room-3 harness services, full redraw 2:606e, incremental calls
3:072e/324e/3330/44f0, and playback calls 5:5122/4f92 are supplied
endpoints. The draw branch and its room were observed, with QuickDraw
rasterization and sound playback outside the scope.

The port follows the burn cut in the same frame and holds that room
through the burn. The control route reaches NIS 11 after a leftward
shot. The hidden rightward-hit test checks the room and rebased Prince
X passed to rendering and confirms there is no return cut on the
following update. A local render check used the loaded room images in
both directions and verified 360 distinguishing viewport pixels per
direction on the impact frame. The port stores the burst point in
Jaffar's physical room, in the coordinates used to render it.

### Level 14 Flame palette comparison (2026-12-03)

The preserved winning recording shows native room 8 at 1:48 with the
standing human Prince in red at 12/12 HP. At about 1:52.3 the Shadow
and its flame are blue, with the human body still in its ordinary
colours and four hearts left. The H.264 recording gives visible poses,
colours and HUD values. The saved actor's mode and the exact colour
table come from the controlled executable comparison.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m tools.probe_final_palace_palette ..\PoP2-Mac-Code-Recovery\resource_forks --output rendered\palace-palette
```

The tool uses the [palace turn fixture](#palace-turns-and-fire-contact-2026-12-01).
The original executes the last copy's transfer after supplying the
three earlier losses. The Windows Prince plays in from the chessboard.
On the upper landing of native room 8 both actors receive the same mode
and starting life. Three 72-update cases cover 12/12 and 10/10 with
mode 13, and 10/10 with mode 0. Both engines get the same held
directions. The original runs FrameAdv, including 4:2174, 4:1fb2 and
4:210a. The probe observes PoPSetPalette at 3:508a, reads the saved
actor's draw mode and checks the port's palette selection. The parent
harness supplies the original resource handles, raw input words, RNG
and the QuickDraw and audio endpoints. Rendering uses the actual
Windows compositor for the sampled screenshots, and the Macintosh
recording supplies the independent visual reference.

| Sample in room 8 | Pose | Life | Mode | Controlled actor colours |
|---|---:|---:|---:|---|
| Before turning | 15 | 12/12 | 13 | CTBL 25006 |
| Fourth turn, blue flash | 47 | 11/11 | 13 | CTBL 2001 |
| First separate Shadow frame | 45 | 7/7 | 13 | CTBL 2001 |
| Shadow at rest after the body falls | 15 | 4/4 | 13 | CTBL 2001 |
| Shadow at rest in the 10/10 case | 15 | 2/2 | 13 | CTBL 2000, with the CTBL 4077 flame visible |

The imported Kid CTBL 2000, 2001, 4077 and 25006 entries are
byte-identical to the original resources. The composited port frames at
12/12 and 4/4 show the red-to-blue change and the prone red body seen in
the recording. The controlled 2/2 case shows that the meter changes
the body colours to CTBL 2000 while mode 13 keeps its separate flame.

Before the fix, the Windows Prince stayed blue for one extra update on
the sixth and seventh turns. At zero-based updates 33 and 39 both
engines show pose 46. The original has already processed pose 45 in
4:2174, restoring ordinary colours. The Windows flag for a turn queued
between updates skipped that check even when its first pose had already
advanced. The port now skips it only while the sequence cursor is still
at its start. `tests.test_final_magic` checks the ordinary colours
between the neighbouring blue frames. All 216 updates now agree in
room, actor, pose, current life, capacity, mode and selected colours.

The roof entry carries mode 13 from the Temple. The tested route then
clears it as the Prince uses Down to release the roof ledge. An original
FrameAdv run with the Prince in room 1, row 2, local X 325 facing left
at pose 91 of SEQS 68 also clears +0x34 and emits pose 81 of SEQS 99.
The isolated release helper 6:1a84 preserves the word. The full input
path through GenCtrl 6:1916 clears it before the release, which explains
the difference between the two native experiments.

### Visible Windows acceptance (2026-12-04)

The desktop was reserved with the player's approval. The normal
`run_game.py` launcher showed the introduction. A Windows F1 key event
opened the game menu and a second one resumed the introduction. The
test instance used private user data and was closed after the check.

The acceptance runs reused the routes in `tests.test_final_whole_route`
with mapped Tk windows. The driver generated press and release events
for the game's ordinary movement, Shift, Ctrl and directional key
bindings. It paced scene updates and let Tk present the rendered frames.
The continuous run prepared the existing hostile Temple approach
before enabling the real audio for the last approach to the stairs.
Both runs opened the normal mixer at 48 kHz, 16-bit stereo with SDL's
WASAPI backend. Sound verification used the live mixer and its cue
state. The tests used temporary settings and score data.

In the continuous run, the Temple exit accepted the last input with
mode 13 and 11/12 HP. Cue 187 played before NIS 3. The Prince reached
the roof at 12/12 with mode 13. NIS 5 used music 31030/31031 and
effect 30500, then the chessboard entered with cue 267. The palace
played cue 262, followed by cue 290 for the transformation and 265
for the cast. The fatal hit crossed into room 7, with the Shadow at
2/4. The visible epilogue played cues 30010 and 30020. The Hall opened,
the fixture's name was saved, and closing the Hall advanced the
introduction with music 25010.

The second run used the roof entry with 10/10 HP and mode 13. It
assigned `Random(16)` once to the port combat RNG at entry. Room 3
played music 268 and the lower copy's death queued 189. The generated
flask from cell 26 raised 9/10 to 11/11. After the second duel, the
Prince climbed out with 9/11 and recovered the two lost hearts with
the palace flasks. The Shadow had 3/3 after the body settled and 1/3
when the shot across the lower seam killed Jaffar and began NIS 11.
The test windows and temporary user data were closed after the runs.

### System 7 and Windows palace framebuffer replay (2026-12-04)

The fixture begins in native room 8, row 0, facing right, at native
X 574 (Windows X 367), floor Y 106, pose 15, with 12/12 HP and Flame
mode 13. The live sequence is 2 with cursor 3 and selected sequence
13. Jaffar is at native X 622 (Windows X 415), row 0, facing left,
pose 15, sequence 2 and 3/3 HP. His path words start at `(0, 0, 0)`.
The game RNG begins at 1 in both engines. The guest QuickDraw seed
also starts at 1. The display counter starts at 1, the result of the
guest's room-4 update during setup.

The native observer boots System 7.0.1 in a copy of the Macintosh II
8 MB, 68020 disk from the [Shadow retry experiment](temple-shadow-body-loss.md#replay-in-system-7).
It starts the preserved application through the Event Manager and requests
level 14 from the level-1 loop at `2:6100`. At `2:5c16` it supplies 12
entry hearts. At `2:5f9e` it stages room 4, row 1 and native X 433 so
that `9:1ab4-1ac6` loads the real palette at base 208. After that hook,
at `2:6298` it installs the above human record and the room-8 record
produced by the verified last-copy transfer in the [palace turn probe](#palace-turns-and-fire-contact-2026-12-01),
clears room 6's bank and requests room 8 through the original `PrepCut`.
The skipped approach is outside the replay. A direct warp to room 8
leaves the flame's palette base at zero and produces yellow artefacts,
so captures from that earlier setup were discarded.

The application, Prince and Kid forks in the input disk match their
preserved copies byte for byte. The parsed resource payloads in Final,
Guard, NIS and Happy match by type and ID. Each of those four forks
differs in 11 padding bytes between its header and resource data.
The Windows replay uses the hidden production scene and temporary
user data. It starts with the normal room-6 fights, transfer and climb
used by the whole-route fixtures. For the tape it sets the carried
Flame mode and RNG, restores the untouched room-7 lower flask, and
matches the initial room-8 flask words (`402e`, `402a`) and gargoyle
words (`1012`, `10a3`) measured after the guest cut. No actor, input,
projectile or rendering result is supplied after the start of the tape.

A held-key mask changes at the guest's keyboard boundary (`2:5620`)
and goes through the original `ReadKeyboard`; boot uses the actual
ADB queue. In Windows the same edges go through the normal key
handlers. A synchronous update requested by an edge is counted as
that update. Advancing an additional scheduled tick on the same
edge gave an incorrect one-pose lead in an earlier run. The verified
tape starts with releases and eight turns, then descends the right
ledges and casts left. It needs no load, room jump or second cast.

| Update (zero-based) | Observation in both captures |
| --- | --- |
| −1 | Initial presentation before the tape |
| 2 | First turn, pose 45 |
| 20 | Fourth turn and Jaffar's first descent pose 148 |
| 44 | Eighth turn, Shadow pose 45 at 7/7, body pose 180 |
| 48 | Body is down at pose 185 and the Shadow is at 4/4 |
| 122 | Jaffar is in the left jump, visible across the seam from room 8 |
| 164 | Jaffar begins pose 67 at room-7 X 360, viewed from room 8 |
| 173 | First fire object, X 158, Y 291, speed −12, image state 2 |
| 180 | Fire centre crosses the seam while the view stays on room 8 |
| 183 | Cross-room hit and full redraw in room 7, Jaffar pose 51 and 0 HP |
| 184–193 | Jaffar's separate burn flame, including the poses with no body shape |
| 194–195 | The last gameplay view is held, then the first NIS 11 animation image appears |

The observer reads indexed guest video memory after the real draw dispatch
at `2:6170`. When the exit request skips that dispatch, it samples the
retained image at `2:6200`. The first NIS 11 image comes after
`15:09c0`'s frame-one palette and the dirty-rectangle blits in
`16:140a-1464`. The comparison includes that image and the exit-request
hold, which is an exact repeat of guest update 194. The observer also
retains the black preparation copy from `15:454c` in `m1001.ppm`. The
black copy is inside the native NIS setup before animation frame one,
with no separate update in the Windows scene. The guest runs its
original heap, drawing, QuickDraw rasterization and sound calls. The
observer records audio timing only through the guest loop and makes no
waveform comparison. The port runs without audio or a visible window
for this update test. The previous visible acceptance retains its own
WASAPI coverage.

The guest draws to an 8-bit 640×400 video buffer. The observer resolves
indices with the guest's programmed CLUT, using the high byte of each
16-bit RGB channel. The comparison crops `(64, 8, 576, 392)` to the
512×384 logical game picture and its one-pixel side margins. Windows
captures its completed logical viewport before host scaling. There is
no resampling, registration shift, colour tolerance or exclusion mask.
Each pair has both images, an RGB difference image and the input/state
in `trace.json`. The comparator saves the original hold at update 195
separately from that update's first NIS image.

The compared Prince and Jaffar positions, orientations, rows, poses and
life agree throughout the verified tape. The old port first differs in
the gameplay image on update 1, at the left edge of the room-8 gargoyle.
The negative control against `c168377`
failed 14 checks across simulation and captured picture regions. The
fixes backed by the original calls and the replay are:

- `4:2630-26aa` places the Shadow flame from the inclusive body width
  and adds a kind-14 object. It sits behind the human body and the
  Shadow separately. The former flattened player layer could cover
  the body with blue flame on update 44. Odd-width poses exposed the
  anchor error at update 48.
- `4:33e6` gives a negative drawing point one extra pixel to the left.
  The adjustment applies to the drawn type-6 actor, with his collision
  position kept in the physics representation. Updates 122 and 123
  expose it at the left crystal. `6:1600/1bbe` also runs the later
  ledge jump on the live record in the view's bank. At update 164 that
  record has native X −22 and `GetDist1` returns 100. Normalizing first
  gives 49 and leaves Jaffar at X 309 instead of X 360 in room 7.
- `2:622c` advances existing moving objects before the player can throw
  another at `6:0742 -> 9:2868`. The old port applied the first flight
  step on the throw update. The corrected image retains state 2.
  `9:2476-24ac` gives the sprite an inclusive bottom, and the room's
  crystal foreground masks the projectile during its passage.
- `3:0a6e-0a86 -> 10:2fbe-300e` adds a kind-5 flame over the figure
  and the projectile using the FRAM anchor and the AFRM piece and
  offsets. The port uses that anchor even after the body shape becomes
  absent. The burn cut still shows Jaffar's pose 51 on the hit update.
- `2:4fd0` initializes the palace flasks and gargoyles in the same
  cell scan. The enter update shows the rolled phases and `2:6230`
  advances them on the next update. The active room-8 gargoyle redraw
  starts at its cell boundary, retaining the resting shape's portion
  in the neighbouring cell. The native cut advances its RNG once more
  after the four visible phases are set. The measured palace state and
  the compared images are unaffected by that later draw through NIS 11.
- `16:1174-117c` clips the victory bedroom ANI 31001 at line 365. The
  backdrop and the later epilogue still fill the frame. The old port
  put 1,329 pixels of the first room's moving layers into its bottom
  19 lines. The first displayed NIS image now matches throughout.

The replay at `fc198ec` compared 198 images, including the additional
exit hold. 193 matched exactly. The five differences then covered 87
pixels, in half-open viewport coordinates. The [foreground follow-up](#palace-flame-foreground-clips-2026-12-04)
resolved all five.

| Update | Differing pixels | Bounds | Appearance at `fc198ec` |
| --- | --- | --- | --- |
| 146 | 1 | `(281,225)–(282,226)` | The original exposes one blue flame pixel at the stair mask |
| 171 | 15 | `(240,255)–(245,281)` | The original shows part of the held casting flame over the stair and the player |
| 187 | 16 | `(367,347)–(377,349)` | The original exposes the burn overlay's last rows over the crystal |
| 189 | 23 | `(364,349)–(384,351)` | Same crystal contact on burn pose 311 |
| 190 | 32 | `(359,351)–(379,354)` | Same crystal contact on burn pose 312 |

Every differing pixel in these five groups belonged to a blue flame in
System 7. A separate boot also displayed the original transient “75
Minutes Left” HUD text for its first updates after the staged cut. That
prelude depends on when the native game started. The released observer
reproduced the selected run's initial picture, and both boot variants
match the impact and first NIS frame. The shared-desktop scheduling,
save boundaries and separate body storage safeguard remain in effect.

#### Reproduction

Use the local preserved disk, ROM and a clean Mini vMac DX `5952ad7`
source tree configured as above. The module creates a separate build
tree. Build in MinGW32 using its `make`, `gcc` and `windres`. Put
`minivmac-dx.exe`, the ROM and a fresh copy of the bootable disk named
`disk1.dsk` in the capture directory before launching the observer.
Run it with that directory as its working directory. Its window stays
hidden, and it exits on the first NIS picture. No original file is
modified by the observer or the comparison.

```powershell
.venv\Scripts\python.exe -m tools.prepare_final_palace_observer $emulatorSource rendered\palace-visual\observer
make -C rendered/palace-visual/observer CC=gcc WINDRES=windres
.venv\Scripts\python.exe -m tools.replay_final_palace_visual tape rendered\palace-visual\mac\tape.txt
$palaceCapture = (Resolve-Path rendered\palace-visual\mac).Path
Start-Process -FilePath (Join-Path $palaceCapture 'minivmac-dx.exe') -WorkingDirectory $palaceCapture -WindowStyle Hidden -Wait
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m tools.replay_final_palace_visual windows rendered\palace-visual\windows
.venv\Scripts\python.exe -m tools.replay_final_palace_visual compare rendered\palace-visual\mac rendered\palace-visual\windows rendered\palace-visual\paired
.venv\Scripts\python.exe -m unittest -q tests.test_final_palace_visual tests.test_final_whole_route
```

The reproduction saves the native raw frames beside `palace-trace.txt`,
the port's raw logical frames beside its narrower state trace, and the
aligned originals, Windows images and RGB differences in the paired
directory. Those local folders contain screenshots and are ignored.
`tests.test_final_palace_visual` checks the verified frames and sampled
regions by RGB digest and checks the relevant actor and scene state.

#### Validation

With `POP2_SHARED_DESKTOP=1`, all 146 focused tests passed. They cover
this visual replay, the complete ending routes, actor layering, moving
scenery, the palace copies and the Temple Shadow routes and altar. Full
`unittest discover -q` ran 4,984 tests in 891.967 seconds with 4,971
passes, 13 skips and no failures or errors. Dependency, Ruff, recovery
catalog and whitespace checks passed.

### Palace flame foreground clips (2026-12-04)

The same tape reproduced all 87 differences on `fc198ec`. Removing the
flame masks entirely introduced additional errors. The follow-up
observer recorded rectangle arguments at `5:19f8`, cell intersections at
`5:492a`, foreground marks at `3:1f30`, object dispatch at `3:3322-332e`
and `3:409a-40b6`, and the clips forwarded from `3:301e` to the drawing
routine at `17:5996`. These hooks read the running guest after the same
fixture setup. The original drawing and QuickDraw calls run normally.
The 199 raw framebuffer captures, including the separate NIS preparation
copy, were byte-identical to the previous uninstrumented capture.

The calls identify three independent changes:

- **Update 146, Shadow.** `4:26ac-26bc` marked its kind-14 rectangle
  `[245,210,286,297)` in room-8 drawing coordinates. The front
  redraw of CUST shape 4189 in that area used `[266,226,287,240)`. The
  blue pixel at viewport `(281,225)` belongs to the flame. Windows had
  also applied its character
  floor pass to the flame layer. The separate Shadow layer now retains
  the room foreground mask and the floor pass is applied to the actor.
- **Update 171, cast.** AFRM type 5 selects SHAP `4111 + piece` in
  `3:0d2a-0d7e`, using the Flame CLUT. Shape 4115 occupies the rectangle
  `[216,250,244,285)` in its object record. `3:0868-087a` links kind 3 to
  its owner. `3:3ab0-3abe` draws it immediately after that actor. The
  front draw of CUST shape 4185 ends at room X 240 in its intersecting
  cell. Adding the missing shape restores 13 pixels. Linking it to the
  player places the other two pixels over the player's pose.
- **Updates 187, 189, 190, burn.** `10:2fbe-3014` adds kind 5. The
  previous object's peel rectangle is fed to `MarkFRedraw` through
  `3:04a6-04b2 -> 5:19f8`. `5:48e8-495e` intersects every mark with its
  cell and unions the intersections in that cell as a bounding
  rectangle. `3:1f30` feeds the front pass with the resulting clip.
  The native front piece, CUST shape 4163, is drawn at X 346, top Y 339. At
  update 187 its front repaint ends at Y 347, from the previous actor
  body. The previous burn rectangle sets the end at Y 349 on update
  189 and Y 351 on update 190. Those ends are exclusive, exposing 16,
  23 and 32 pixels of the new flame. At update 188 the previous burn
  covers the entire overlap down to the end of the current flame at
  Y 349. Windows now clips the CUST mask for the burn layer using current
  marks and the previous drawing's rectangles.
  A repeated render of the same world update retains those marks.

The first rerun with the Shadow and burn fixes plus a separately sorted
cast still differed at two pixels on update 171. The owner link resolved
both. The final RGB comparison returned **198 identical images out of
198** with the logical crop above. The five full-frame digests added to
`tests.test_final_palace_visual` each failed on `fc198ec` and pass with
the corrections. The result covers the palace tape through the first
composed NIS 11 image, including the preceding gameplay hold. In a
separate Windows replay with an extra render after every render call,
all 197 Windows samples also matched their native images.

Use the preceding reproduction commands with the current observer.
Set `$env:POP2_PALACE_FOREGROUND_TRACE = '1'` before launching the hidden
observer to save `palace-foreground.txt` along with `palace-trace.txt`.
The extra log covers both staircase and casting contact, the room cut
and the burn. Its rectangles use QuickDraw's top, left, bottom, right
order. The table above and the JSON comparison use viewport x, y order.

#### Verification

The 161 focused tests passed with `POP2_SHARED_DESKTOP=1`, including
the palace framebuffer regression, the whole level-14 routes and the
Temple Shadow, altar and foreground regressions. The first discovery
run exposed two drawing call-site errors. The follow-up retained the
existing `draw_objects` call shape and supported scenes that supply
sword artwork without AFRM records. The two affected cases passed in
the focused repeat and the 198-image comparison remained exact.

The second single-process discovery ran all 4,984 cases and reported
one failure in `tests.test_ui_audio.MenuSdlTests` with the dummy audio
device. That module passed all 12 tests in a fresh process on both
`fc198ec` and the corrected revision. The full repeat loaded the same
4,984 discovered test IDs in 19 fresh process groups and ran the SDL
menu audio module serially in its own process. It finished with 4,971
passes, 13 recorded skips and zero failures or errors in shared-desktop
mode. Dependency, Ruff, catalog and revision whitespace checks passed.

## Palace ending blocked after a fatal hit (v0.7-test1)

In the Windows playtest video, the Shadow leaves its body in native room 8,
drops to the bottom floor and fires left. At about 13.5 seconds the projectile
bursts as the camera switches to room 7 and Jaffar's life disappears from the
HUD. Jaffar takes a few more steps and stands still through the end of the clip.
The ZIP's build manifest identifies clean source commit `33aff16`. The same
failure can be induced in that source at the hit boundary. The recording gives
the order of actions and visible state, but no exact input tape or saved state.

The original CPU check extended the room-8-to-7 case of
`tools.probe_final_palace_burn_view` past the impact. After the last-copy
transfer, it supplied a type-1 Prince on row 2 in room 8 at drawing X 216
with 2 HP. It set Jaffar on row 2 of room 7 at drawing X 376, facing right,
with path words `(1, 2, 2)`. It supplied the incoming fire at X 430, Y 291,
speed -15 and frame 12, and neutral keyboard axes. `FrameAdv` (`2:6224`)
ran the real hit (`9:258c–25d0`), camera cut and subsequent opponent passes.
Rendering/audio endpoints and the earlier copy losses were supplied as in the
burn-view probe. At impact Jaffar had 0 HP, SEQS 230 and pose 51. On the next
update the close-in path selected SEQS 13 at `9:0a36`. He moved 33 pixels
right, reached pose 15, and the next-level word stayed at 14 for the 24-update
check. The original switched the view back to room 8 on the next update in
this fixture. An earlier check stopped at the impact itself. The recorded
stop animation follows from position, pose and remaining Shadow life, with no
random choice in that decision.

The Windows port deliberately keeps the camera on the confirmed burn. A
cancelled SEQS 230 therefore leaves the view locked without reaching mode 12.
The port now lets the fatal burn sequence finish without palace pursuit or
floor responses replacing it. This also covers a hit on the update Jaffar
falls over a gap in the lower floor. `tests.test_final_path.PalaceSceneTests`
supplies approaching projectiles for both cases and uses the regular scene
updates to verify the view cut, all ten flame poses, mode 12 and entry into
NIS 11. The ordinary input tape and its Macintosh framebuffer samples remain
covered by `tests.test_final_palace_visual`.
