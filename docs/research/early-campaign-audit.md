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
RNG draw schedule, successful Macintosh boarding and post-death save
and restart comparisons open.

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

## Existing evidence for the next passages

| Levels | Reusable evidence | Campaign comparison still needed |
| --- | --- | --- |
| 2 | [Desert controller and rendering](../DESERT_RECOVERY.md), including the 15 stone variants, gate phase 19, sand peel, original challenge and deliberate artwork lift. | Normal beach arrival and complete tape, stone-room image and audio, quicksand death and reset with the actual puzzle layout. |
| 3 | [User's clean Macintosh route](../LEVEL3_ROUTE_AUDIT.md) and its room/timing landmarks. | An observed input tape with the ordinary arrival state, paired capture through the exit, and short retry/save branches. |
| 4–5 | [Cavern recovery](../CAVERN_RECOVERY.md) and [exit/bridge contours](cavern-ruins-exit-contours.md). | The ordinary entry through exit on both platforms, dynamic frame and audio joins, checkpoint and save restoration. |
| 6–9 | [Ruins integration](level6-ruins-plan.md), [playtest and tunnel findings](ruins-overnight-playtest.md), [November corrections](ruins-november-playtest.md) and [horse evidence](horse-cutscene.md). | Both level-7 entrance paths where relevant, shared route tapes, audio/foreground joins, death and saves, plus the full normal route into the horse scene and the playable level-10 entry. |
