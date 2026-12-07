# Early campaign replay audit

The [Temple replays](temple-human-comparison.md) supply the key masks,
actor trace and logical image comparison. The [Temple audio replays](temple-final-audio-comparison.md)
supply the Sound Manager trace and PCM capture. Here both platforms enter
level 1 through New Game. The Macintosh observer skips the introductory
story with Space and retains the original executable, health, opponents
and entry controller. It writes the key masks immediately before the
game's keyboard routine, then reads the state and framebuffer at
FrameAdv `2:6170` or `2:6200`. Windows calls New Game in a hidden scene
with temporary user data. It turns Ambient Effects off and records RGB
from the ordinary renderer and PCM from the live SDL mixer.

The two host streams are captured at their respective output rates.
Sound Manager requests, starts, interrupts and completions accompany
the native PCM. Windows records engine requests and mixer dispatch calls
alongside the post-mix PCM. The hidden guest sends silence to the host
device after copying the original PCM, so its device clock stays active.
Audio comparison is by resource and timing, with samples available for
listening. The two synthesizers can produce different waveforms.

## Level 1

The initial image is sample −1. Both Princes enter native room 4 in
pose 43 at X324, Y127, facing right, with 3/3 health. Use viewport X in
this note, 207 less than the native actor field. The port represents the
opening Y relative to the landing floor in row 1. The native actor
records row 0 at entry and row 1 from update 0.

### Window, fall and foreground

Use the neutral tape `0*45`. On the previous Windows build the first
update went straight to pose 103 at (355,148). Macintosh FreeFall
(`4:4cc0–4cf8`) selects SEQS 21 on pose 44, and the same FrameAdv
displays the sequence's first pose 102 at (349,140). The port now
displays 102 before advancing. The fall starts on update 0, the
landing pose 107 appears on update 6 at (391,226), and pose 15 at
(411,226) returns control on update 19. Every Prince pose and X/Y
agrees during those 20 updates, including both pose-106 fall samples.
The prior build landed and returned control one update earlier.

The trace at `23:0cf2` first draws curtain SHAP 3596 and the call at
`23:1436` first draws glass SHAP 3597 at (263,107). The next update draws
3592 and 3598. The glass disappears after index 11 and curtain animates
through phase 13. The previous renderer started both at phase 1.
The two timelines now start at phase 0. DrawObj's branch at `3:4090`
dispatches glass as MOB type 13 through `23:1416`. GetObjForePriority
(`3:3e24`) gives it 200 against 127 for the Prince. Windows now draws
the fragments behind the Prince and retains the parapet mask.

The prior build differed in 1,644 RGB pixels at entry and 4,481 in the
first FrameAdv. Both 512×384 RGB images now match exactly at those
points. Updates 1–12 still have residual curtain and glass pixels,
including two pixels at the top of the curtain and up to 412
differences at update 4. Updates 13–23 in the neutral capture are exact.
The residual pixels need a comparison of the native redraw rectangles
before changing the compositor again.

### Sound and music

Both platforms start glass cue 36, resource 9788, at the initial draw.
The guest requests footsteps 295 and 294 during initialization but
starts only glass on its single effect bus. Windows starts all three.
At update 6 both request landing cue 296. Windows starts it alongside
the glass. The guest suppresses the landing during the glass sound.
Two native neutral trials stopped or completed glass at update 34
when the first sword strike started. With the guarded input tape one
trial let it finish at update 35. These are instances of the existing
port choice to mix effects. Cues can finish on the host device at a
different point within an update, so the trace retains PCM sample
cursors in addition to the gameplay update.

The native neutral trials selected rooftop ambient cues 42 and 43.
Windows selected cue 41 from its independent replay music seed. The
same level also selected cue 41 in the Temple observer's original
New Game prelude. This is a variation in cue selection. Keep the RNG
and the single-bus differences separate from missing audio.

The 45-update comparison after correcting the fall timing captures
3.90 seconds of guest PCM at 22,255 Hz, mono, and 4.05 seconds of
Windows PCM at 48 kHz, stereo. The glass onset is just before update 0
on the native run. Inspect the startup section of the original PCM
and raw events for that onset. The aligned WAV exports start at
update 0.

### Full Windows route and native combat join

The [Windows tape](early-campaign-tapes/level1-windows.rle) starts the
ordinary hostile level with the port's QuickDraw RNG set to 1. The
sequence covers rooms 4 → 2 → 3 → 1 → 10 → 11 → 12 → 15 → 16 → 19.
It clears the two guards in room 4, takes the gap jumps and the
room-10 climb, and actually catches and climbs onto the moving ship.
At update 818 the Prince finishes boarding with 1/3. The voyage plays
and the beach begins with 3/3 in native room 2, X277, Y226, pose 256.
The dry and audible replays reach that state at updates 4144 and 4142
respectively because the end-song hold uses the live mixer when present.
The port's existing guard stand-down stays part of this route.

The first 215 inputs also ran from New Game in System 7. After aligning
the opening, the Princes draw on update 20, parry at 35, counter at 37
and progress to the reinforcement together. Through update 100 the
visible combat states match over the measured lead-in from update 88.
At 101 the native reinforcement starts the attack at X186, pose 168.
Windows instead finishes its advance at X188, pose 158. At 105 the
native attack takes the first life while the Windows defender still
stands. This run used independently advanced combat RNG streams.
The Macintosh branch remains in room 4 after a fatal hit. A bounded
retry with the captured native entry seed 1735059710 and Up/Ctrl at
103/105 parries and counters that attack but dies to the next exchange.
This tests the earlier attack as a route divergence. It leaves the
RNG draw schedule open.

The [Macintosh tape](early-campaign-tapes/level1-macintosh.rle) uses the
same captured seed at entry. It counters the reinforcement a different
way, crosses into room 2 at update 162 with 3/3, and continues through
rooms 3, 1, 10, 11, 12, 15, 16 and 19. The Prince actually boards the
ship on update 826 with 1/3. At 910 the native run starts NIS 9 after
the end-song/effect gate. The first update boundary after the voyage is
sample 911 in level 2, native room 2, X277, Y226, pose 256 and 3/3.
The logical beach image differs in 107 pixels in the approved shallows
retouch at X1–88, Y120–128. The beach animation comparison below
covers the first 46 samples from this entry.

The native voyage records songs 28100 and 28101 and audible starts of
28001, 28002, 28003, 28005, 26005, 30500 and 10013. The original
reaches both guarded calls for thunder 26005 at `15:1096` and
`15:10f0`. Two independent full guest runs each logged one accepted
Sound Manager start at `16:24ec`, after the first call. The previous
Windows mixer started both, at updates 3175 and 3339. Run the full
Windows tape with audio to reproduce it. The imported voyage and legacy
ending-program loader now omit the second start. The finished Windows
audio capture dispatches 26005 once at 3175 and retains the other eight
resources. The reason the second native request has no audible start
remains open.

### Hard landing, retry and saves

The two completed tapes align around the drop from native room 12 to
room 15. Native 639–645 and Windows 632–638 agree in room, row, X/Y,
pose, sequence and life. In the last of those samples the Prince is
above the room-15 floor at X278, Y102, pose 106, 2/3. Keep Left for one
update. Both land at X266, Y106, pose 108, 1/3 and start the hard-land
effect 13. The original registers checkpoint slot 2. On the prior
Windows build the slot stays empty.

FrameAdv `2:6288` samples the checkpoint before the next room-cut
call. The check at `2:6bd4` reads the column from the last LoadFrame
(`2:6386 → 4:2a72`). On this impact the cached column is 5, while
the Windows check previously took column 4 from the recovered pose
and shifted X. The roof's hard-landing check now uses the incoming
support column on that update. The regression runs the first 640
inputs from New Game and checks that the fall leaves the checkpoint
empty and that slot 2 appears on impact. The original tape through
update 679 was replayed independently with the published masks and
still captures slot 2 at 646.

On Windows, save at sample 114 before the checkpoint and again at
639 after the impact. To test the retry with the checkpoint, continue
the tape through sample 773, then hold Left alone. The missed grip
leaves the Prince dead in room 19 by drowning, with the ship at phase
45. Space restores room 15, row 0, X287, pose 15, facing left, 3/3,
slot 2 and a fresh ship at phase 0. Reloading the first file restarts
at room 4, X324, pose 43, facing right, 3/3, no checkpoint and one
visited opponent bank. Reloading the second file restores the
checkpoint state with the eight banks saved there.

For the Macintosh no-checkpoint retry, use the Windows tape through
sample 134, then neutral input. Supply seed 1735059710 and
`--retry-at 200` to the observer. The sword death reaches zero at
134. A real emulated Space event after 200 restores 3/3 in room 4.
The next traced moving frame is update 202, pose 102 at X349.

For the Macintosh checkpoint trial, use its campaign tape through
sample 779, then Left alone for 36 samples and neutral for 190.
Build with `--retry-at 865 --capture 776 950`. The unassisted
harbor fall ends offscreen in pose 185 with 0/3 on 866. Space
restores native room 15 at sample 867, X287 and Y106, row 0,
pose 15, facing left, 3/3 and checkpoint 2. The original reads the
saved facing at `2:1a18` and passes −10 to AddCharX at
`2:5d72–5d7e → 4:2bae`. This adds ten to the base anchor when
facing left. The prior Windows build used only the base X277.
Both Windows retry and progress-save load now apply the adjustment.
The regression saves at Windows sample 639 and retries after a real
drowning at 865, then reloads the same saved checkpoint at 880.
The original harbor is reset on retry. Native save/load remains open.

### Reproduction

Prepare the same original reference disk as in the
[Temple setup](temple-final-audio-comparison.md#reproduction).
Run from the checkout root with a MinGW32 shell on the path. Store the
ROM, disk copies, images and PCM under ignored `rendered/`.

```powershell
$root = 'rendered/early-campaign'
New-Item -ItemType Directory -Force $root | Out-Null
Set-Content -Encoding ascii "$root/neutral.rle" '0*45'
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-neutral" --tape "$root/neutral.rle" --capture 0 44 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/observer" --capture 0 214
make -C "$root/observer" CC=gcc WINDRES=windres MDRV_HIFI=1
# In mac-neutral, place the built EXE, original ROM, a private disk1.dsk and windows-neutral/tape.txt.
$guest = (Resolve-Path "$root/mac-neutral").Path
$env:POP2_PALACE_FOREGROUND_TRACE = '1'
Start-Process -FilePath (Join-Path $guest 'minivmac-dx.exe') -WorkingDirectory $guest -WindowStyle Hidden -Wait
.venv/Scripts/python.exe -m tools.compare_replay_audio 1 "$guest" "$root/windows-neutral" "$root/paired-neutral" 0 0 45

.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-route" --tape docs/research/early-campaign-tapes/level1-windows.rle --capture 0 23 --capture 88 110 --capture 754 820 --audio
```

The input bits are Left 1, Right 2, Up 4, Down 8, Shift 16 and Ctrl 32.
For the bounded native combat run, place the first 215 lines of the
expanded Windows tape in a fresh guest directory. To repeat the
counter trial, build the observer with `--seed 1735059710` and replace
samples 103, 105, 107 and 109 with 4, 32, 0 and 0, respectively.

For the full Macintosh route, expand the published tape with
`tools.replay_early_campaign.read_tape` or expand the `mask*count` runs
to one integer per line. Build with `--seed 1735059710` and copy the
expanded masks to the guest's `tape.txt`. Add `--story-video` for the
voyage image copies and `--capture 638 656` for the hard landing.

## Level 2

The [263-update tape](early-campaign-tapes/level2-windows.rle) starts
at the beach reached through the level-1 voyage. Both platforms use
this same tape. Use Windows desert seed 20 for symbol 2 and marked
stone index 2, counting stones from zero. The seed leaves the original
stone delays and controller running normally on Windows. The native
run draws the same symbol and marked stone after the supplied level-1
seed. See [Desert Recovery](../DESERT_RECOVERY.md) for the controller
and challenge rules.

The Prince first stands at X247. Left crosses from native room 2 to
room 1 at X504. Release before the stones and wait 45 updates for
them to rise. The next eight Left samples and 40 neutral samples put
the supporting foot in column 5 at X303. Left+Up jumps past the marked
stone and lands in column 2, X138. Shift+Left sets off the remaining
unmarked stone. The door reaches phase 19 at X100, then its phase 20
limit before the final Left. The next frame that changes levels enters
native room 1 of level 3 at X238, Y226, pose 45 and 3/3 health
after the manual challenge.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-to-caverns" --tape docs/research/early-campaign-tapes/level1-windows.rle --tape docs/research/early-campaign-tapes/level2-windows.rle --desert-seed 20 --answer-manual --capture 4140 4470 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/observer-to-caverns" --seed 1735059710 --capture 900 1180 --story-video --last-level 2 --answer-manual
make -C "$root/observer-to-caverns" CC=gcc WINDRES=windres MDRV_HIFI=1
```

The harness switches tapes on the actual level change, since the voyage
hold can differ with the mixer. For the private native guest, put the
expanded Macintosh level-1 masks in `tape.txt` and the shared level-2
masks in `tape-02.txt`. The two tools feed the actual input handlers
one click on the correct challenge symbol after the prompt appears.
The native observer selects the resource's actual answer and records
the application return at `2:1b50`. Keep `--answer-manual` enabled
for the ordinary campaign passage.

The native prompt is NIS 100 at sample 1174. The captured page 14
asks for symbol 6, which is accepted. Arrival in level 3 occurs at
sample 1175. The Windows capture accepts symbol 4 on page 4 at update
4430 and enters level 3 at 4456 with the same actor state.

### Beach palette and stone chamber

The first beach entry is native sample 911 and Windows sample 4142
in the audible replay. With Ambient Effects off, the prior Windows
capture had about 29,500 incorrect RGB pixels beginning two updates
after entry. The native routine at `18:0180–01d8` calls `17:06da`
every third update to rotate three disjoint palette ranges in the
original resource. Windows already drew the moving planks with the
original images but flattened the colors before they could cycle.
The renderer now retains the relevant source indices for shore and
planks. The known shallows retouch remains in place. In the first
46 beach samples, only its 107 pixels differ. Test the first three
palette steps with the focused `test_native_water_palette_cycles_during_the_beach_entry`.
Palette phase on later return to a shore room is still open.

The chamber deliberately lifts the background to meet the beach.
A second Windows capture suppresses just that artwork in the test
renderer with `DesertScene.read(..., retouch=False)`. The original
and Windows then agree over most of the chamber. At native sample
1005, 1,068 pixels differ: 558 in the lagoon palette and 510 on the
blue strip along the top. Larger local differences during stone
rise and gate movement still need timing-aligned redraws. The lagoon
pixels are consistent with the chamber retaining the palette that
was active on leaving the beach. Compare the original palette
before and after the room cut to verify that behavior.

The seed-7 comparison uses the same marked stone and selects symbol 1
on Windows. With the shared tape, 262 samples agree on the measured
Prince pose, position, sequence and camera before the challenge.
They include the shore transition in running pose 8, the stop at
X432, the jump past the marked stone and the open-gate walk.

The audio comparison for those samples starts at native 912 and
Windows 4145 on the seed-7 capture. It contains 21.77 seconds of
Macintosh PCM and 22.27 seconds of Windows PCM, with seven effect and
three music starts matching by resource and update. The first
remaining audio difference is the repeating wave cue 51 two updates
earlier on Windows. Stone rise and sink cues differ under the
independently advanced puzzle RNGs. The gate-move cue is one update
later on Macintosh. Match the puzzle delays and distinguish host
mixer completion from controller timing before changing those
triggers.

### Quicksand, retry and save

The [quicksand tape](early-campaign-tapes/level2-quicksand.rle) crosses
directly into the chamber without waiting for the stones. It starts
from the ordinary beach on both platforms. In Windows use
`--retry 2 188 --save-restore 2 55 215` with that tape in place of
the main level-2 tape. Save in the chamber at X406, pose 56 and 3/3
before the fatal sink. Space after the death and a later reload both
restore the level entrance in room 2, X277, Y226, pose 256 and 3/3,
with zero stone phases, a closed gate and no checkpoint. The two
Windows resets draw new puzzle combinations.

On Macintosh expand the same tape into `tape-02.txt`. Build the
normal campaign observer with `--story-video --last-level 2
--retry-at 1100 --capture 911 1280`. The crossing enters native
method 8, reaches pose 185 by sample 991 and displays 0/3 by 999.
After the emulated Space, the first traced moving frame is 1102,
in room 2, X276, Y226, pose 257 and 3/3. The displayed puzzle
symbol and previous support column are still in memory on the
beach. Check the next chamber visit to see when it rerolls.
Macintosh save/load still needs an original save-menu trial.

## Level 3 entry and first landing

The [short tape](early-campaign-tapes/level3-entry-landing.rle) uses
the normal cave entry reached through the level-2 challenge.
Put the expanded masks in Macintosh `tape-03.txt` and build with
`--last-level 3 --answer-manual --story-video --capture 1175 1240`.
On Windows add the tape as the third `--tape` argument. Both enter
room 1 at X238, Y226, pose 45, sequence 5, facing right and 3/3.
With the same masks they fall across the foreground into room 4 at
entry+25, X417, Y106, pose 108, 2/3. The trace agrees through entry+58,
at X431, pose 119, SEQS 20.

Keep Right at entry+59. The original in sample 1234 draws idle,
pose 15 at X431, then starts the run at 1235 in pose 1 at X434.
The old Windows build immediately started pose 1 at X434. The first
disagreement is on input after the landing, before any different
guard action. GenCtrl sees the previous displayed pose at
`6:05fe–0618`, ahead of AnimChar at `2:6372`. The Windows cavern
controller uses the same one-update terminal idle already recovered
in the Temple. The regression replays the arrival and actual hard
landing from the normal level-3 initialization. The corrected
Windows campaign capture agrees with the original on all 61
observations from entry through the first running pose.

The visual samples include the advancing jump beside the room-1
column, the fall at X390/Y286 and the room-4 hard landing.
Eleven actor crops matched pixel for pixel when selecting colors
from the corresponding Prince sprite. The fully occluded
entry+24 sample has zero actor pixels in both images. On the first
visible sample after the room cut both have 948. The full RGB
playfield still differs by about 5,400 pixels in the entry room
and 600–770 on the sampled room-4 landing frames. These tests
check the actor masks at the aligned positions. They leave the
background differences open.

The first 58 gameplay samples include 4.81 seconds of Macintosh PCM
and 5.03 seconds of Windows PCM. The two aligned effects are the
entrance door and the hard landing. The guest starts ambient music
resource 9837 at the level transition. Windows starts 9832 at its
first gameplay update. Compare the cue-selection RNG before
classifying this as a missing or premature song. The room-4 route
after the landing, combat, traps, the two upgrades and the exit
still need a continuous paired replay.

## Validation

The first shared-desktop full suite ran 5,060 cases with no failures.
After the voyage and beach corrections, the full suite including
slow cases ran 5,062 with no failures. After the checkpoint restore
and cavern landing corrections it ran 5,064 with no failures.
Each run skipped 13 cases, ten requiring the exclusive desktop.
The voyage and beach focused run passed 267 tests. The checkpoint
and cavern run passed 347, with one exclusive-desktop skip.
The opening, checkpoint activation and restore, thunder, palette
and cavern landing regressions all reject their prior results.
Ruff F/E9, the
recovery catalog and `git diff --check` passed. The original ran
on private disk copies with PCM captured at the emulator output.

## Existing evidence for the next passages

| Levels | Reusable evidence | Campaign comparison still needed |
| --- | --- | --- |
| 2 | [Desert controller and rendering](../DESERT_RECOVERY.md), including the 15 stone variants, gate phase 19, sand peel, original challenge and deliberate artwork lift. Both ordinary passages enter the caverns and both quicksand trials return to the beach. | Macintosh save restoration, puzzle state on returning to the chamber after restart, and timed side trials for the stone-room rendering and audio differences. |
| 3 | [User's clean Macintosh route](../LEVEL3_ROUTE_AUDIT.md). The new paired tape covers the ordinary cave entry and first hard landing. | Continue the aligned route through the exit and add short retry/save branches. |
| 4–5 | [Cavern recovery](../CAVERN_RECOVERY.md) and [exit/bridge contours](cavern-ruins-exit-contours.md). | The ordinary entry through exit on both platforms, dynamic frame and audio joins, checkpoint and save restoration. |
| 6–9 | [Ruins integration](level6-ruins-plan.md), [playtest and tunnel findings](ruins-overnight-playtest.md), [November corrections](ruins-november-playtest.md) and [horse evidence](horse-cutscene.md). | Both level-7 entrance paths where relevant, shared route tapes, audio/foreground joins, death and saves, plus the full normal route into the horse scene and the playable level-10 entry. |
