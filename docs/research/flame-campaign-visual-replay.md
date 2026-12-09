# The Flame from the altar to the ending

System 7 and Windows replay, 2026-12-04. The altar and palace have complete
comparisons over their recorded intervals. The staged campaign has separate
joins. The Temple return and the route to the palace have remaining differences
listed below. The NIS 11 redraws now agree.

The observer boots the preserved Macintosh executable with System 7 in
Mini vMac DX on a private disk copy. It observes gameplay drawing at
CODE 2:6170 (or 2:6200 if necessary) and animation copies at 16:12d4/1464.
The gameplay tape carries held key masks sampled at 2:5620. Windows
applies the same press and release edges through the hidden scene's game
input and uses temporary user data. Native QuickDraw and Sound Manager
run in the guest. Windows uses the scene clock and imported sound
lengths with no physical audio device.

The logical RGB crop in the original capture is `(64,8,576,392)`. Compare
each pixel, with no tolerance. The manifests keep both states, the first
unequal image pair and its RGB difference. The gameplay comparison records
room, position, pose, orientation, current/max life, Flame mode, key mask,
sequence, RNG and display phase. The NIS comparison aligns `d5` at
`16:1464` to the SCRP steps that request a redraw. Empty steps still take
time. These are native image captures paired to the port's redraw schedule.

## Joins and results

| Passage | Starting state and continuity | Evidence |
| --- | --- | --- |
| Altar | Native room 4, X625, row 1, pose 15, left, 1/12, mode 0, gameplay and QuickDraw seeds 1. Left for six updates, then released. Windows rejoins after the birdhead's fatal hit with the staged corpse at X560. | All 106 complete playfields match from native 197–302, covering the Shadow, body, flare, repaint and reunion. The retry HUD differs up to the reunion. The last 51 full RGB images also match. The guard's pose before the death first differs at update 7. See [altar setup and replay](level13-second-half-visuals.md#system-7-acquisition-and-repaint-2026-12-04). |
| Return and exit | Fresh staged post-merge Temple room 4, X612, Y226, pose 15, left, 4/4, mode 13. Select SEQS 47, with the stairs already open at cell phase 79. Remove the active roster in room 2 to model the earlier fight. Both seeds 1 in the guest, Windows RNG 1. | The same tape crosses rooms 4 → 29 → 13 → 28 → 2 → 32 and takes the real stairs with the Flame. Native NIS 3 follows the wait at update 400. Windows NIS 3 begins at 408 with dry audio. Both captures run continuously to the level-14 entry. |
| First draw in level 14 | Room 1, X498, Y226, pose 15, right, 4/4 in both replays. | Entire first framebuffer matches. The guest resets the working Flame mode to 0 (`SetKidDefaults` 2:5e66–5ec2). Windows retains 13 as in the existing campaign. The mode divergence is recorded even though this frame has no visual difference. The entry seeds and display phases also differ. |
| Fresh roof join | Independently stage by the open level-13 stairs in room 32, X336, Y226, pose 15, right, 12/12, mode 13 and initial seeds 1. Feed Up once and release. Continue naturally through NIS 3 into the roof. Windows uses the corresponding roof fixture. | Native 1999 and Windows initial have X498, Y226, pose 15, right, 12/12, mode 0, display 176, game seed 1300601360. Native QuickDraw seed 1. Use the same 1,472 gameplay masks sourced from the Windows test route. |
| Palace | Independently stage both games after room 4 palette initialization with Jaffar supplied in room 8. | The published tape still gives **198 identical RGB images**, including the cast, kill, and first composed NIS 11 image. See [palace state and reproduction](final-level-preparation.md#reproduction). |
| Ending to introduction | Continue from the palace tape through the real NIS 11. Enter Kid, confirm and wait out the native score table. Close the integrated Windows score page with Return. | Native `FSWrite` at 2:2a68 returned 0 and wrote the requested 62 bytes. `WriteHallOfFame` returned 1 at 2:2032. The native table shows Kid, 75 minutes, and returns via NIS 7 to NIS 4. Windows reloads the same name and score from temporary JSON and resumes its introduction. The score UIs and their dismissal rules differ by design. |

At the end of the matched altar tape, native update 302 and Windows 174
have the human Prince standing at X547, Y227, facing left, with pose 15,
12/12 HP and Flame mode 13. For the independent return tape both keep
the room, pose, facing and Flame mode. They stage the new position,
4/4 HP, open stairs and active roster shown above. The native cut into
level 14 on that tape is continuous from this setup. The later roof tape
uses the second stair setup to start the approach at 12/12.

### Temple return and the stair mask

The same-mask comparison first differs in room 29 at update 16, with the
Prince's state still matched. The pair exposes the candelabra and the flask
sparkles in that room. At update 33 the Prince's first pose mismatch is
native 7 against Windows 53 at X519, Y226. Windows changes into rooms 28,
2 and 32 each an update earlier than the guest. Nominal pairs in rooms 28
and 2 first have different actor states. A separate corridor alignment
matches native update 123 to Windows 122 in room 28. Both are in pose 7,
right, at Y226, with 4/4 HP and mode 13. Bring the Windows X from 220
to the native 217 and stage the native game seed 1902737335 and display
counter 124. Set the Windows draw X as well as the sequence X; a first
trial left the drawing three pixels too far right on the join frame.
Resume with native mask 124. The matching actor state and keys continue
for all 44 room-28 frames, all 38 room-2 frames and the first 11
room-32 frames. The Prince crop is exact in all 38 room-2 frames and
31 of 44 room-28 frames. Every crop difference in the other 13 falls
inside either candle's draw rectangle. The room-32 stop phase diverges
before the independently matched stair poses. Room 4 has 17 exact full
images.

Windows stages its independent candle and flask random streams at seed 1
and logs the current candle and flask words. Native room entry consumes
its game RNG. In a separate draw check, supplying only the native
candle and flask words for frames 16, 17, 31, 61 and 62 removes the
moving prop differences. The resulting images differ in 39 floor-lip
pixels over four rows starting at Y240, below the Prince. Their colours
come from two variants of the front lip under a torch (tile kind 19).
Room 29's native cell 10 starts with foreground word 1 instead of the
stored 2. Room 13's cell 16 starts with 4 instead of 5. Running the
original DrawForeImg pass at 3:2598 in `tools.extract_caverns.recover_room`
with just each captured word substituted selects SHAP 3530 and 3529,
respectively, in place of 3529 and 3530. Both shapes have the same bounds
and reproduce all 39 observed pixel substitutions. Subsequent candle
updates change the word while those floor pixels retain the room-entry
variant. That probe uses the existing exporter drawing endpoints. It
does not supply a new QuickDraw comparison or change the Windows art.
The same probe confirms the lip change in room 28 cells 10 and 13,
room 2 cell 19 and room 32 cell 17. The raw traces record the native
entry words 5, 5, `0x8000` and 1, respectively.

The remaining playfield differences in matching Prince states in rooms
29, 13, 28 and 32 lie inside the candle and flask drawing regions and
the lip variants. Room 2 has those lip pixels and three updates with a
birdhead visible at the left edge. Native updates 203 and 204 have
exact sword crops at `(1,180,19,230)` one update earlier on Windows.
This is a phase difference from the adjacent encounter with the same
Prince state, consistent with the earlier birdhead differences at the
altar.

Room 13 also exposed an overdraw on updates 79 and 80, when the loose
floor in cell 15 reaches its last crack frame. On the full room draw,
SHAP 3548 can reach room X306. RedrawLoose 5:0f90 and the per-cell
RedrawCell clip at 3:1d3a leave viewport pixel `(307,239)` to the next
cell. The port now applies that edge when the crack updates in the
current view. A clean room cut continues to use the full-room command.
Both recorded pixels now match.

Outside the candles, the first room-32 Prince-crop difference is at
update 207. Both games depress the plate in cell 10 through update 212
(foreground bit `0x2000`). The Windows backdrop switches directly to
the pressed SHAP 3541 and exposes a wall-coloured scanline at Y214.
The original retains the unpressed contour there. RedrawPlate 5:0f38
passes the DATA rectangle `(95,0,126,91)` at A5−0x458c to
ComputeTrobMoveRect 5:1186. Its room-space top is Y215, one row below
the unpressed shape's top. Update 207's complete line difference is
40 pixels from viewport X52 to X91 in the cell to the right of the
plate. The plate's own cell updates the line on both platforms. The
renderer now uses the plate pose from the current room cut for the
spill above the neighboring cell's clip. A fresh cut takes the plate's
live pose. The regression checks the original 40-pixel strip and then
re-enters with the plate down and releases it in the new view. This
line falls outside the doorway region used for the stair check. All
six strips match on the replay after the correction. The Prince crop
matches on 173 of 176 room-32 pairs with equivalent actor state. The
three remaining crop differences are inside the left candelabra.
On the same six updates, the translated front lip SHAP 3543 also
reached Y245 on Windows, replacing the first line of the row below.
The dirty front pass now ends at the cell boundary, retaining all
51 pixels of the lower row from the original capture.

The stair poses agree by pairing native updates 223–234 with Windows
222–233, after both have pressed Up+Shift. Each pair has the same
pose, X/Y, facing, 4/4 and mode 13. The doorway crop `(83,92,196,226)`
matched in 11 of the 12 images before the correction. On pose 218
(native 224), viewport pixel `(110,210)` is the Prince's `(25,10,40)`
on Macintosh. The port's full SHAP 3579 mask replaced it with
`(99,16,0)`. At 5:0ec6, the guest reads the template
`[-10,10,97,80)`. For room 32, cell 12 becomes
`[110,112,217,182)`. The four 3:301e redraw clips stay within this
rectangle and never reach room X109. The port now intersects the
promoted SHAP alpha with that rectangle. The original stair ClipChar and the mask keeping the sprawled birdhead
in front are covered by separate regressions. All 12 paired door crops
match after the correction.

### NIS 3, the roof and the path to the palace

The three NIS 3 clips installed by 16:11b8 are `[36,26,225,510)`,
`[81,0,246,509)` and `[0,0,365,510)` in QuickDraw top/left/bottom/right
order. The first shot has 38/42 exact composed frames. Its last four
differ as the port's moving fade begins. The sky has 37/95 exact. Its
first five unequal frames and last four occur at the reveal or darken.
The other differences are exclusively in viewport X510. The port
[deliberately animates the final column](final-level-preparation.md#resting-pose-and-moving-fades-2026-11-21).
The last shot has 22/45 exact. Its first mismatch is native 1159, Windows
script wait 28. All 23 remaining differences are the intended rest pose
replacement in rectangle `(280,161,298,202)`, 316 pixels per frame.

For the roof join, the first 70 frames through rooms 1 and 2 are exact.
At native 2069–2070 the guest plays NIS 5 and has already drawn the
chessboard preparation poses 207/208 in room 4 by the gameplay observer's
return. Windows still displays room 2 at the same input ordinal. Compare
NIS 5 at its own redraw boundaries. All 68 redraws match using SCRP
31002's redraw mapping, with its combined initial hold on Windows.
At update 2071 the games agree again. Room 4 has 31 exact out of 34
matched states. The three differences start at 2081 away from the Prince,
in the face's draw region `(68,49,95,87)`. The three pairs at 2081,
2082 and 2084 have native cell-1 words 12, 13 and 15 and Windows
words 11, 12 and 14. The phase difference changes which of the
repeated face pictures is drawn. Native game RNG at this point is
1754711748 versus Windows 1300601360. All 75 room-5 frames through
2179 match.

The first traversal divergence after NIS 5 is at mask 20 (Up+Shift),
native 2180 at X641, Y346, facing right, 12/12, mode 0. Native starts
climb SEQS 10, pose 135, while Windows displays pose 92 before the same
climb on the following update. The RGB frames at 2180/2181 still match
because the actor is off the visible edge. The games rejoin at 2221 and
enter the crystal room at the same update 2231, X230, Y226, pose 55.

An additional join just before that cut sets the port's game seed
to the native 1754711748 and its display counter to 407 while both
are at X713, Y226, pose 54 in room 5. The native run needs no state
write for this comparison. The first 305 updates of room 6 agree in
the Prince's state and game RNG, which begins at 9135231 on entry.
Windows and Macintosh both lose this attempt after the ledge approach
with the second copy still active. Native 2549 records method 17 and
pose 179 with 0/12. Windows takes the lethal strike on the following
update while its body is in a different pose.

The first room-6 pair differs at one retained pixel, `(496,194)`.
CUST SHAP 4129 has a transparent pixel there. Both sources show the
Prince's bright pixel on the previous update. Native keeps that pixel
on the room cut. The port's previous scenery snapshot is taken before
the actors and keeps the gray scenery instead. This preserves the
existing handling of retained scenery without carrying pieces of
actors between rooms.

The first glint difference is native 2237 at X154–158, Y150,
followed by X404–408 at Y281 on 2239 and X202–204 at Y176 on 2254.
They are the part of SHAP 4136's bright center row past the edges of
crystal cells 12, 28 and 14. DrawFinlCrystal 9:202c calls
DrawCustomRoomImg 3:2438, whose intersection at 3:246c–2486 clips the
moving shape to the current cell's rectangle. The port now applies
that clip. The sampled regressions reject all three prior spills.

The crystal route clears the figures with seed 1 at the same room-5
join. Set it in both replays, with no supplied hits or deaths. The
Windows capture completes the room-7/8 route to X574, Y106, pose 15.
The native same-tape run crosses rooms 6→7 at update 3241 and later
enters room 8 via its lower rows. Before the gargoyle correction, the
first 27 room-7 images agree. At 3268 the actor state and gargoyle words in cells 13 and 14 agree
(`0x1810` and `0x1021`). The only difference is 55 pixels in the first
three rows of gargoyle 0's moving SHAP, outside the owning cell's top
at Y125. DrawFinlGargoyle 9:22fa calls the same clipped
DrawCustomRoomImg routine used by the crystal glints. The port now
uses the full cell clip for both. The sampled regression compares
the top and visible face against the native update. From 3241 to 3326,
80 of 86 corresponding images now agree. The six remaining differences
at 3317–3322 are within gargoyle 0's cell when it is active only on
Windows. In room 6, 582 of the 588 later actor-state pairs differ at
the retained pixel alone. The six others cover the false Prince's
warp at 2902–2907, which begins one update earlier on Windows
(pose 301 versus 15 when it begins).

At update 3326 both princes have X471, Y346, pose 15, left and 12/12.
At 3327, Up+Shift leaves the
guest running left on the bottom row while Windows begins a jump up.
The unstaged native run dies in room 8. This first control difference
is outside the scope of the compositor correction.

An upper landing join at update 3477 records the original's lower
route at room 7, X247, Y346, face left, pose 15, 12/12. The observer
then supplies the corresponding Windows upper landing state at X446,
Y106 and the same pose, life and mode 0. Its game RNG and display phase
are 532236123 and 1635, taken from this run's Windows trace. It changes
only the Prince's record and those two counters. The native Jaffar
carries forward from the real copy transfer. The suffix uses the same
input masks through the cross-room jump and the approach to X574 on
the upper floor of room 8. Sixteen of the 22 images at 3478–3499 agree.
The remaining six at 3485–3490 coincide with gargoyle 1 being active
only on Macintosh. The first 56 room-8 images (3500–3555) agree in full
RGB. The last approach to X574 has another
movement phase difference from 3556. With one extra no-key update
the guest settles at X574, Y106, pose 15, right, 12/12 and mode 0.
Native 3572 and the last Windows frame are then exact RGB and have
the same active Jaffar at X622. The independent palace capture starts
from this geometry with mode 13 and seed 1.

### Shared route from the room 7 flask to Jaffar

The original selects a standing forward jump at 3327. At the end of
the drink animation, both Princes stand at
X471/Y346 in pose 15. The native trace at GenCtrl 6:0560 and StandingCtrl
6:0c32 shows Forward = -1, Up = -1 and modifier = 1. The released
Left remains in the direction bank during the drink, and Shift has
already been consumed. The original reaches DoJumpUp 6:0e36 and the
forward jump at 6:15ea, selecting SEQS 3. Windows sees Forward = 0
with the same Up and modifier, offers an unsteered jump and chooses
the ledge jump SEQS 24.

The [shared input tape](flame-roof-shared.rle) supplies Left with
Up+Shift on 3327 so both start SEQS 3 in pose 16 at X467/Y346. The
suffix climbs to the middle row, takes one short-held forward jump
from X474 and rests at X639/Y226. Holding Up+Shift from there moves
both to X701/Y106, the upper floor of room 7. A Right tap crosses into
room 8, and a forward jump reaches Jaffar on the upper floor.

Two runs reached the palace from the original roof setup. With the
last eight neutral samples, all 1,685 masks agree from 2000 through
3684. From 3326 onward, 276 of 359 Prince samples agree in room, X/Y,
facing, pose, HP and current sequence at the same ordinal. The runs
rejoin at 3427 (room 7, X335/Y226), 3499 (X639/Y226), 3590
(X701/Y106) and 3639 (room 8, X271/Y106). Both settle at upper
room 8, X601/Y106, pose 15 and 12/12, on update 3677. Jaffar is
active at X622/Y106 in pose 15 with three HP on both. The full logical
RGB viewport matches at 3326, 3327, 3639, 3677 and 3684. The approach
at 3676 is one update apart, while the 3590 capture differs by four
scenery pixels. All movement between the roof entry and the arrival
uses the normal controllers and room cuts.

Reproduce with the original level-13 stair setup above, the roof
observer and `POP2_FLAME_CRYSTAL_SEED=1`. Leave
`POP2_FLAME_UPPER_JOIN` unset. The room-5 seed alignment is the same
one used in the existing successful crystal route. From room 7
onward the observer supplies only the keyboard masks and reads the
actor and scene records. The Windows replay uses the same room-5
seed and display phase already supplied by the existing roof probe.

```powershell
$roofTape = 'docs/research/flame-roof-shared.rle'
.venv/Scripts/python.exe -m tools.replay_flame_campaign roof "$root/windows-roof-shared" --crystal-seed 1 --roof-tape $roofTape
# The Windows run exports the expanded masks for the Macintosh guest.
Copy-Item "$root/windows-roof-shared/tape.txt" "$root/mac-roof-shared/approach.txt"
.venv/Scripts/python.exe -m tools.replay_flame_campaign roof-entry-tape "$root/mac-roof-shared/tape.txt"
```

#### Released jumps after the forward landing

The first later timing difference in room 7 is update 3345.
At 3344 both display pose 33 of SEQS 3 at X304/Y346 after
releasing the keys. GenCtrl runs before AnimChar
(`2:6354 → 6372`) and checks the displayed pose at
`6:05fe–0618`. Pose 33 does not enter StandingCtrl. The
original draws pose 15 at X306 on 3345 and consumes the pending
Up on 3346, displaying pose 67 of SEQS 28. Windows previously
consumed the command as soon as its animation reached idle
and displayed pose 67 on 3345.

The same boundary starts the last timing difference in room 8.
Both have pose 33 at X438/Y106 on 3657. The original shows
pose 15 at X436 on 3658 before the pending Up+Forward starts
SEQS 3 at X440 on 3659. The old port skipped idle on 3658.
At the end of the resulting one-update offset, native update
3676 still shows pose 33 at X603 while Windows already shows
idle at X601.

With the keys released and a jump pending, Windows now displays
idle for one update after the palace's SEQS 3 pose 33. The
existing horizontal-only macro route and the native shared tape
both reach Jaffar. On the unchanged 1,685 masks, Prince state
matches in 317 of 359 samples from 3326 through 3684. Corrected
3676 now matches across the entire RGB viewport. Both replays
arrive with the Prince at room 8, X601/Y106, pose 15 and 12/12,
and active Jaffar at X622/Y106, pose 15 and 3 HP. The final RGB
capture at 3684 is identical after the normal room cuts.
The four scenery pixels at 3590 and the other 42 Prince-state
differences remain outside these two timing corrections.

### NIS 11 and the Hall of Fame

The 56 bedroom redraws, including its initial copy, and all 11 redraws
of ANI 30002 match. ANI 30004 contains 285 timed script steps, one of
them idle. PlayTheAnimation at 16:1366–136a runs HappyFunc after a redraw
and skips it on the idle step. Native callback entries 0–284 were
recorded at 15:4154 with voice and music-cue status. The port skips the
idle callback while keeping its time, and normalizes older imports from
their 286-entry callback stream. New imports use the redraw count directly.
This corrects the first fade and text timing. Before the corrections, 129
of the 284 epilogue redraws agreed. After advancing callbacks on redraws,
the first 152 agreed, including every dialogue change.

The remaining differences were outside the ANI 30004 clip installed by
16:11b8, `[106,0,248,510)`. At callback 152, HappyFunc 15:42da–4354 saves
the animation clip, draws SHAP 25378 and 25382 with a full-picture clip
and restores the saved region. The later animation restores and shapes
must respect the ANI clip while the display copies can still show the
callback's pixels outside it. The original indexes persist across the
following palette changes. Before the clip correction, frame 152 of the
redraw sequence replaced 118 pixels in `[260,248,309,263)`. At sequence
frame 172, the animated layer appeared with a different ink bank over
779 pixels in `[198,98,321,271)`. The indexed captures distinguish this
from rounding a colour in a palette. A pilot clipping display copies
instead of shape and restore left the mismatch in place.

With the layer and restore clip, **284/284 epilogue redraws match**.
Combined with the bedroom and ANI 30002, all **351 paired NIS 11
animation copies** match. The regressions reject the old callback
numbering and three affected framebuffer digests. Both score paths were exercised all the way to
the initial scene, using their respective interfaces.

### NIS 11 palette and narrative panels

The three static narrative panels, captured after NISTextDraw returns
to 15:3e4c, 3f34 and 3f54, are exact RGB. Draw events and palette
events are recorded independently. `FadeInColors` 17:0b52–0b90
and `FadeOutColors` 17:0da8–0de8 use integer TickCount percentages.
SetColors 17:02de scales the eight-bit inks using integer arithmetic
before ShowColors 17:0694 sends them to QuickDraw. Windows previously
rounded a floating interpolation. The epilogue now uses the native
integer rule for both fade directions, without changing fade deadlines.

The fade comparator groups each native palette update with its Windows
scene operation and the preceding picture. Six samples in both
directions reject the former rounding. The rebuilt observer records
all 284 epilogue redraws. All 449 writes across the seven fades and 47
of the 48 other pre-Hall palette writes have exact Windows counterparts.
A separate pilot had 515 of 516 exact pre-Hall palette writes. Both
found the same exceptional write (`m4002`). It exposes the bedroom
backdrop with some of the first frame's sprites still absent. The native
first buffered draw (`m1000`) follows in the same TickCount and matches
the Windows first image, which composes the backdrop and sprites
together before presenting. The other 350 animation copies and all
three narrative panels match in the rebuilt capture.

Earlier instrumented runs matched every sampled write in the first six
fades and all three panels. Their final fade began after only 201 and
198 raw callback steps, with the epilogue voice cue advancing the
animation offset by eleven. The observer originally checked its host
environment on every emulated instruction. Caching that check restored
all callback steps and made the final fade comparable. The score entry,
persistence and return are checked under each platform's own interface.

## Reproduction

Use the [palace emulator setup](final-level-preparation.md#reproduction)
and build in MinGW32. Use a fresh private Macintosh disk for each stage.
The examples use the clean Mini vMac DX source tree `$emulatorSource`.

```powershell
$root = 'rendered/flame-campaign'
$env:POP2_SHARED_DESKTOP = '1'
.venv/Scripts/python.exe -m tools.replay_flame_campaign return-tape "$root/mac-return/tape.txt"
.venv/Scripts/python.exe -m tools.replay_flame_campaign roof-entry-tape "$root/mac-roof/tape.txt"
.venv/Scripts/python.exe -m tools.replay_final_palace_visual tape "$root/mac-ending/tape.txt"
.venv/Scripts/python.exe -m tools.replay_flame_campaign return "$root/windows-return"
.venv/Scripts/python.exe -m tools.replay_flame_campaign roof "$root/windows-roof"
Copy-Item "$root/windows-roof/tape.txt" "$root/mac-roof/approach.txt"
.venv/Scripts/python.exe -m tools.replay_flame_campaign tower "$root/windows-tower"
.venv/Scripts/python.exe -m tools.replay_flame_campaign final_spell "$root/windows-spell"
.venv/Scripts/python.exe -m tools.replay_flame_campaign ending "$root/windows-ending" --indices
```

Prepare and run each of `return`, `roof` and `ending`. Set
`$env:POP2_FLAME_INDICES = '1'` for indexed guest frames. The native
ending observer supplies Macintosh event records for K, i, d and Return
at `2:2322`, and a temporary ADB Return press for the confirmation.
The observer lets the normal timer close the score table. Drawing, score
storage and ending control flow execute in the original game.

```powershell
$stage = 'return' # then roof and ending, one private disk per stage
.venv/Scripts/python.exe -m tools.prepare_flame_campaign_observer $stage $emulatorSource "$root/observer-$stage"
make -C "$root/observer-$stage" CC=gcc WINDRES=windres
# Put minivmac-dx.exe, the ROM and a fresh disk1.dsk in mac-$stage.
$capture = (Resolve-Path "$root/mac-$stage").Path
Start-Process -FilePath (Join-Path $capture 'minivmac-dx.exe') -WorkingDirectory $capture -WindowStyle Hidden -Wait
```

```powershell
.venv/Scripts/python.exe -m tools.compare_flame_campaign return "$root/mac-return" "$root/windows-return" "$root/paired-return"
.venv/Scripts/python.exe -m tools.compare_flame_campaign tower "$root/mac-return" "$root/windows-tower" "$root/paired-tower"
.venv/Scripts/python.exe -m tools.compare_flame_campaign roof "$root/mac-roof" "$root/windows-roof" "$root/paired-roof"
.venv/Scripts/python.exe -m tools.compare_flame_campaign final_spell "$root/mac-roof" "$root/windows-spell" "$root/paired-spell"
.venv/Scripts/python.exe -m tools.compare_flame_campaign ending "$root/mac-ending" "$root/windows-ending" "$root/paired-ending"
```
For the second crystal route, add `--crystal-seed 1` to the Windows roof
command and set `$env:POP2_FLAME_CRYSTAL_SEED = '1'` when launching the
guest roof observer. With the same tape, `$env:POP2_FLAME_UPPER_JOIN = '1'`
enables the late room-7 alignment in the guest. Extend that guest
tape with eight zero masks to observe its standing pose after the
last Windows sample. To repeat the first matched crystal visit with
the original's natural seed, give just Windows
`--crystal-seed 1754711748` and leave the guest seed unset. Match the
capture directories to the tape of each run.

For the Temple corridor alignment, add `--corridor-join` to the Windows
return command and compare that capture against the same native return
tape. Keep the unaltered return capture for the first divergence and the
stair alignment.

For NIS 11 palette writes, enable `$env:POP2_FLAME_NIS11_TIMELINE = '1'`
on a fresh ending run. From the same worktree, use the timeline
recorder and comparator.

```powershell
.venv/Scripts/python.exe -m tools.replay_flame_campaign ending-timeline "$root/windows-ending-timeline"
.venv/Scripts/python.exe -m tools.compare_flame_campaign ending-timeline "$root/mac-ending" "$root/windows-ending-timeline" "$root/paired-ending-timeline"
```


The comparer saves trace JSON and the first pair and RGB delta for each
passage and failure class. Keep the disk images and framebuffer captures
under ignored `rendered/`.
The focused follow-up pairs for the lowered plate lip, loose-floor crack
and adjacent birdhead are in `rendered/temple-final-counterexamples` with
their held input, both states and capture regions.

## Validation

The altar milestone was published as 8e401ef after 113 focused tests,
4,972 of 4,985 discovery cases, and 29 repeats on main. The later
revision passed all 4,975 available tests out of 4,988 discovered
cases, with 13 skips and zero failures or errors in shared-desktop mode.
It ran the discovered test IDs in 19 fresh-process groups and the
SDL menu audio module in a separate process. The earlier discovery
run for the ending-only milestone overlapped regeneration of the
recovery catalog and failed that one catalog check. The grouped
repeat and the separate catalog check use the regenerated ledger.

The fade milestone passed 156 focused tests. The concurrent discovery
run found 4,989 cases and reported 13 skips and one failure. The setup
progress test expected ten to nineteen elapsed seconds and observed
twenty under load. It passed alone. A follow-up in a single discovery
process was stopped when it exceeded 20 GiB of private memory and the
host had only 0.6 GiB free. A full record therefore needs fresh test
processes, one batch at a time. The 321-test group containing the one
failure passed in a fresh sequential repeat. That covers 4,976 passes
and 13 shared-desktop skips from the 4,989 discovered IDs. The palace
still matched all 198 logical RGB images after the fade correction
and again after the plate and gargoyle corrections.

Both new image regressions fail against 49e1f15 and pass with the
corrections. The 187 focused Temple, cavern renderer and ending tests
pass. The new route capture verifies six exact plate strips, 96 of
108 matched room-7 RGB images, all 56 matched room-8 approach images,
the matched standing image and all 198 palace RGB images.
Shared-desktop discovery then ran all 4,991 test IDs in sequential
fresh-process groups, with 4,978 passes, 13 skips and zero failures
or errors.

The final lower-lip and loose-floor crack samples fail against f5d18c0.
Their correction passed 237 focused tests and all 4,980 available cases
from 4,993 shared-desktop discovery IDs, with 13 skips and zero failures
or errors in sequential fresh processes. The final Windows run saved
Kid with 75 minutes in temporary user data and reached the introduction.
It again matched all 351 buffered NIS 11 images, the 12 stair crops and
the 198 palace RGB images against the saved System 7 captures.
