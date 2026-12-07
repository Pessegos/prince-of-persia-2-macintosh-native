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
The logical beach image differs in 107 pixels along the animated
planks at X1–88, Y120–128. This entry comparison leaves the phase
of the individual planks open.

The native voyage records songs 28100 and 28101 and audible starts of
28001, 28002, 28003, 28005, 26005, 30500 and 10013. Those resources
also appear on Windows, where the mixer additionally starts a second
26005. The original CODE 15 has two guarded call sites at 1096 and
10f0, and the importer emits both. Trace the calls and their Sound
Manager results before attributing the difference to the importer.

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
45. Space restores room 15, row 0, X277, pose 15, facing left, 3/3,
slot 2 and a fresh ship at phase 0. Reloading the first file restarts
at room 4, X324, pose 43, facing right, 3/3, no checkpoint and one
visited opponent bank. Reloading the second file restores the
checkpoint state with the eight banks saved there.

For the Macintosh no-checkpoint retry, use the Windows tape through
sample 134, then neutral input. Supply seed 1735059710 and
`--retry-at 200` to the observer. The sword death reaches zero at
134. A real emulated Space event after 200 restores 3/3 in room 4.
The next traced moving frame is update 202, pose 102 at X349.
Native checkpoint retry after drowning and native save/load remain
separate trials.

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

## Level 2 Windows passage

The [263-update tape](early-campaign-tapes/level2-windows.rle) starts
at the beach reached through the level-1 voyage. Use desert seed 7
for symbol 1 and marked stone index 2, counting stones from zero.
This seeds the port's existing generator and leaves its stone delays
and controller running normally. The harness disables the optional
manual check. The original controller and the manual check already have
separate evidence in [Desert Recovery](../DESERT_RECOVERY.md).

The Prince first stands at X247. Left crosses from native room 2 to
room 1 at X504. Release before the stones and wait 45 updates for
them to rise. The next eight Left samples and 40 neutral samples put
the supporting foot in column 5 at X303. Left+Up jumps past the marked
stone and lands in column 2, X138. Shift+Left sets off the remaining
unmarked stone. The door reaches phase 19 at X100, then its phase 20
limit before the final Left. The next frame that changes levels enters
native room 1 of level 3 at X238, Y226, pose 45 and 3/3 health.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-to-caverns" --tape docs/research/early-campaign-tapes/level1-windows.rle --tape docs/research/early-campaign-tapes/level2-windows.rle --desert-seed 7 --capture 4140 4170 --capture 4190 4410 --audio
```

The harness switches tapes on the actual level change, since the voyage
hold can differ with the mixer. Both tapes start from the campaign's
natural entry. The level-2 report records the stone phases, gate and
support contact with the same input and image samples.

The same level-2 tape follows the full native voyage in System 7.
Both enter room 1 at X504 in pose 8, stop at X432, jump from X303
to X138 and reach the opened exit. The native run draws symbol 2
with marked stone index 2 and reaches the original manual prompt,
NIS 100, at global guest sample 1174. Windows seed 20 chooses
that symbol and marked stone. The native prompt response, level-3
arrival, quicksand restart and save branches remain open.

## Validation

The shared-desktop full suite ran 5,060 cases with no failures.
It skipped 13 cases, ten requiring the exclusive desktop. The
opening timing and landing checkpoint regressions reject their
previous Windows results. Ruff F/E9, the recovery catalog and
`git diff --check` passed. The two native builds ran on private
disk copies with sound captured at the emulator output.

## Existing evidence for the next passages

| Levels | Reusable evidence | Campaign comparison still needed |
| --- | --- | --- |
| 2 | [Desert controller and rendering](../DESERT_RECOVERY.md), including the 15 stone variants, gate phase 19, sand peel, original challenge and deliberate artwork lift. The live passage reaches the caverns on Windows and the manual prompt on Macintosh. | Complete the native prompt and compare the stone-room image and audio, quicksand death and reset, and save restoration. |
| 3 | [User's clean Macintosh route](../LEVEL3_ROUTE_AUDIT.md) and its room/timing landmarks. | An observed input tape with the ordinary arrival state, paired capture through the exit, and short retry/save branches. |
| 4–5 | [Cavern recovery](../CAVERN_RECOVERY.md) and [exit/bridge contours](cavern-ruins-exit-contours.md). | The ordinary entry through exit on both platforms, dynamic frame and audio joins, checkpoint and save restoration. |
| 6–9 | [Ruins integration](level6-ruins-plan.md), [playtest and tunnel findings](ruins-overnight-playtest.md), [November corrections](ruins-november-playtest.md) and [horse evidence](horse-cutscene.md). | Both level-7 entrance paths where relevant, shared route tapes, audio/foreground joins, death and saves, plus the full normal route into the horse scene and the playable level-10 entry. |
