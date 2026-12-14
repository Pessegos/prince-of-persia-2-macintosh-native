# Early campaign replay audit

## Windows campaign with the v0.7 movement response

Two seeded Windows replays start from New Game and play through the horse
scene into level 10, room 22, X223/Y346, pose 15, with 3/3 health. The left
and right stair routes from level 6 reach that state on global updates
32580 and 33011 respectively (zero-based). The ordinary key sequence in
each room is the same as in the earlier runs. Four recordings adjust how
long the keys are held or released. The archived aligned Windows and
Macintosh inputs elsewhere in this document retain their original timing.

From the worktree root in PowerShell, this plays the right staircase route:

```powershell
$tapes = 'docs/research/early-campaign-tapes'
$names = @('level1-windows', 'level2-windows', 'level3-windows-responsive', 'level4-windows',
           'level5-windows-responsive', 'level6-windows-scheduled', 'level7-alternate-windows-scheduled',
           'level8-windows-responsive', 'level9-windows-responsive')
$paths = foreach ($name in $names) { '--tape'; "$tapes/$name.rle" }
.venv/Scripts/python.exe -m tools.replay_early_campaign rendered/windows-responsive-right --desert-seed 20 --answer-manual --scheduled-guards --level-seed 2 1085208394 --level-seed 3 1884838136 --level-seed 4 831266149 --level-seed 5 1 --level-seed 6 1 --level-seed 7 1 --level-seed 8 1180522138 --level-seed 9 1 --clock-after-keys 5 --clock-after-keys 6 --clock-after-keys 7 --clock-after-keys 8 --clock-after-keys 9 @paths
```

For the left staircase, substitute `level6-left-exit-windows` and
`level7-windows-scheduled` in the same list. Two additional regression
recordings exercise both health upgrades in level 3 and the level-5 carpet
crash from their ordinary level initializers.

## Macintosh comparison and historical Windows routes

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

The recorded New Game routes finish levels 1–5 on both platforms
and cover the level-5 carpet crash in a separate branch. The
Macintosh level-5 route finishes via the bridge checkpoint and
carpet. The Windows New Game route also finishes levels 6–9 and crosses into playable level 10 via the
unskipped horse scene. Level 6's right
stairs supply the alternate level-7 entrance. A separate Windows
replay finishes from level 7's ordinary lower initializer. The
Macintosh level 6 and the lower level-7 entrance also have complete
routes. The original level-8 tapes reach the throne from the ordinary
initializer and level 9 after reopening the throne save in the
same application as well as in a fresh guest. The original level-9
tape completes the horse scene and reaches playable level 10.
The remaining coverage is listed by level below.

Both versions start these replays with 3/3 health. The entries
below use Macintosh room numbers and viewport coordinates.

| Level | Entry room, X/Y and pose | Entry-to-exit replay | Verified handoff |
| --- | --- | --- | --- |
| 1 | 4, 324/127, 43 | [Windows](early-campaign-tapes/level1-windows.rle) and [Macintosh](early-campaign-tapes/level1-macintosh.rle) from New Game | Ship, voyage and beach |
| 2 | 2, 277/226, 256 | [Shared inputs](early-campaign-tapes/level2-windows.rle) after the voyage | Stone door, manual and level 3 |
| 3 | 1, 238/226, 45 | [Shared inputs](early-campaign-tapes/level3-route.rle) after the manual | Room-30 stairs, discovery and level 4 |
| 4 | 1, 289/346, 45 | [Windows](early-campaign-tapes/level4-windows.rle) and [Macintosh](early-campaign-tapes/level4-macintosh.rle) after discovery | Exit, tree and level 5 |
| 5 | 1, 238/346, 45 | [Windows](early-campaign-tapes/level5-windows.rle) and [Macintosh](early-campaign-tapes/level5-macintosh.rle), with the original bridge save and retry | Carpet and level 6 |
| 6 | 27, 167/346, 15 | Right stairs on [Windows](early-campaign-tapes/level6-windows-scheduled.rle) and [Macintosh](early-campaign-tapes/level6-macintosh.rle). Left stairs on [Windows](early-campaign-tapes/level6-left-exit-windows.rle) and [Macintosh](early-campaign-tapes/level6-left-exit-macintosh.rle). | Level-7 room 4 from the right stairs or room 32 from the left |
| 7 | 32, 214/346, 45 or 4, 265/346, 45 | [Windows lower entrance](early-campaign-tapes/level7-windows-scheduled.rle), [Windows alternate](early-campaign-tapes/level7-alternate-windows-scheduled.rle) and [Macintosh lower entrance](early-campaign-tapes/level7-lower-macintosh.rle) with the original checkpoint trial | Exit plate, tree and level 8 |
| 8 | 16, 265/226, 45 | [Windows](early-campaign-tapes/level8-windows-scheduled.rle), [Macintosh with File Save and Open in the same application](early-campaign-tapes/level8-throne-same-app-exit-macintosh.rle), and [Macintosh after reopening in a fresh guest](early-campaign-tapes/level8-throne-save-exit-macintosh.rle) | Vision, sword, stairs and level 9 |
| 9 | 10, 316/226, 45 | [Windows](early-campaign-tapes/level9-windows.rle), [Macintosh standalone](early-campaign-tapes/level9-macintosh.rle), [Macintosh after reopening the level-8 save in a fresh guest](early-campaign-tapes/level9-from-throne-save-macintosh.rle) and [Macintosh after reopening that save in the same application](early-campaign-tapes/level9-room8-seven-strikes-macintosh.rle) | Full horse scene and playable level 10 |

Use the starting seeds, guest build flags, save and retry update
numbers in the level sections. A tape records held-key masks per
update. The Windows recorder uses staged timing for reproducible
comparison. Guest cutscenes play from the original resources.

The Ruins comparison at `099acf09` included an idle update after
prone rises. Its Windows captures used the insertions below.
The current tapes use the faster port handoff and omit those
insertions. The original guest timestamps stay the same.

| Windows tape | Inserted before these prior local updates |
| --- | --- |
| Level 6 right, scheduled right and left exit | 311, 673, 1822 |
| Level 6 sword detour | 311, 673 |
| Level 7 lower, scheduled lower | 920, 2353, 2544 (lower) or 920, 2289, 2480 (scheduled lower) |
| Level 7 alternate, scheduled alternate | 290, 1531, 2964, 3155 (alternate) or 290, 1531, 2899, 3090 (scheduled alternate) |
| Level 7 checkpoint blade catch | 920 |
| Level 7 checkpoint after the plate | 920, 2353 |
| Level 9 shared approach and complete route | 604 |

Both current scheduled New Game replays reach playable level 10,
room 22, X223/Y346, pose 15, with 3/3 health. The left-stairs
route reaches it at zero-based update 32613 and the right-stairs
route at 33044.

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
points. In the neutral replay, the first glass differences appeared
at update 3 and reached 412 pixels at update 4. The captured call at
`23:1436` queues SHAP 3602 at X258/Y207 with a clip rectangle
`(258, 97, 369, 208)` in room coordinates. Its clip uses the next
shape's width 111 and height 110. `ATMGlass 23:13ca–13e8` passes its
shape index to `GetBGSetImgSize 3:533a`, whose resource conversion is
one higher than the index read by `DrawMidItem 3:3144–3150`.
`ComputeMobRect 5:32f6–3342` builds the clip from those dimensions.
The port applies that rectangle to the current sprite before
compositing. Both the retained and omitted pixels match on the six
regression updates.

The glass correction left two to four curtain pixels different at
updates 1–12. With neutral inputs, the first differences are at
viewport X275/Y38 and X275/Y39 on update 1. `AnimRoofGlass 23:0c48`
passes A5−0x33be to `ComputeTrobMoveRect 5:1186`.
The original call to `MarkBufsForRect 5:19f8` at `23:0c66` uses
the rectangle `(265, 40, 341, 112)` in room coordinates. It leaves
the first draw above Y40 visible and redraws the new curtain inside
that rectangle. The port now uses the same bounds. The regression
checks the two retained pixels and the changing pixel on Y40.
The maintained observers agree across all 512×384 pixels
from the initial image through update 14.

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

A Windows New Game replay with audio RNG seed 31 matches the playlist
in two ordinary Macintosh runs, cues 40, 43 and 40. Both start the
first song with the entry pose. Windows starts cue 43 at update 261
and the third track at 537. The Macintosh starts them at 269 and
561–562. The PCM intervals between starts are 24.58 s and 25.06 s
on Windows and 25.20 s and 25.90 s on Macintosh. Spectral comparison
of the same songs over seconds 2–23 aligns the original notes about
2.8% and 3.4% farther apart, respectively. The difference is already
present during the songs. The original wave sample still lasts about
3.31 s against 3.30 s from the imported PCM. A third ordinary
Macintosh run traces the timer callback and its next request at
`11:0b9a` and `11:0bbc`, before calling `timerCreate 22:6ada`.
This run selects cue 41 followed by 43. The MIDI controller schedules
24,510 ms for cue 41 and 25,043 ms for cue 43, within 1 ms of their
score durations. The guest PCM spans 25,137 ms and 25,838 ms over
the corresponding 543 and 683 timer callbacks. The median time
beyond the requested wait is 1.28 ms per callback in both songs.
This accounts for the slower playback in the guest. The port's
existing MIDI importer preserves the score's event times. Further
work on a timing change needs to establish the latency on physical
Macintosh hardware or distinguish the emulator's timer service from
time taken by each native callback.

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
The dry and audible replays reach that state at updates 4144 and
4140 respectively because the end-song hold uses the live mixer
when present.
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

Two Macintosh full-route captures start the end song, resource
9784, on sample 823 in pose 149, three updates before pose 0 at
826. The harbor callback at 23:0a86–0a96 checks room 19 and
SEQS 59 through `RoofClimbingIntoShip` (23:12ba–12d4), then
calls the end-song wrapper (5:4b40–4b58) for pose 149. Use the
Windows tape with `--capture 815 820 --audio`. The previous
Windows mixer plays cue 32 at 818 in pose 0. The corrected
port starts it at 815 in pose 149 and lets the exit wait on
the same playback without restarting it. The climb and
guard stand-down still finish in the same gameplay updates.
The corrected Windows capture starts the voyage at 898, 7.13 s
after the song starts in the mixer. The original starts NIS 9 at
910, 7.23 s after its song onset. Both retain the full voyage and
reach the ordinary beach entry.

The native voyage records songs 28100 and 28101 and audible starts of
28001, 28002, 28003, 28005, 26005, 30500 and 10013. The original
reaches both guarded calls for voice 26005 at `15:1096` and
`15:10f0`. Two independent full guest runs each logged one accepted
Sound Manager start at `16:24ec`, after the first call. The previous
Windows mixer started both, at updates 3175 and 3339. Run the full
Windows tape with audio to reproduce it. The imported voyage and legacy
ending-program loader now omit the second start. The finished Windows
audio capture dispatches 26005 once at 3175 and retains the other eight
resources. A third ordinary New Game traced `SetSoundId 16:2396`
and the return from `GetSndItemForId 16:1ea0` at `16:23aa`.
At tick 7485, the first lookup returns item 2 and starts the effect.
The Sound Manager finishes that effect at 7608. At 7653 the second
lookup for resource 26005, on the same effects bus, returns 0.
The branch at `16:23ac` returns without calling `SetSoundItem`.
The observed gap is 168 native ticks between requests, with the
effect slot clear at the second request. The comparison uses the
original sound resources, controller and device clock.

Listening to the imported recordings identifies 26005 as the voice calling
the Prince and 30500 as thunder. The voyage and tree copies of 26005 are
byte-identical and accompany matching captions (TEXT 28000 line 4 and
26000 line 3). This corrects the sound label in the trace above.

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
The original harbor is reset on retry.

The Macintosh File menu also confirms both saves. In a fresh private
copy of the reference disk, use the Macintosh tape through its first
115 samples and append 150 neutral samples. Build with
`--save-restore 115 160 --answer-manual --capture 112 175`.
The original accepts Save Game at 116 and Open Game at 161.
After the original manual prompt, update 162 shows the first fall
pose 102, X349/Y140, with 3/3 in room 4 and no checkpoint.
The observed moving sample follows the window entry pose 43.

For the checkpoint save, use the first 648 Macintosh masks and
200 neutral samples, with
`--save-restore 648 690 --answer-manual --capture 645 705`.
At 692 the original restores room 15 at X287/Y106, pose 15, with
slot 2 and 3/3. Both original save trials accept the default
`Level 1` filename. In the reference guest the open dialog initially
selects the `Data` folder, and the observer sends Down then Return
to select the saved game by the ordinary dialog handlers. Opening
these saves asks for the manual on the first successful File Open
of the application. A level-3 save made after the genuine level-2
challenge bypasses the prompt when reopened in that application.
Copy that guest disk, relaunch the original, and use
`--open-at 30 --answer-manual` to reopen its existing save. The
fresh application prompts at the File Open even though the same
file was previously accepted. The original checks the application
word A5−0x56d8 at `2:1a40` and sets it at `2:1a52`.

In a separate original level-1 File trial, answer with the symbol one
place after the requested symbol on each page. The three clicks are
rejected and no restored gameplay frame follows Open. The successful
load calls the optional copy check from `ResumeGameDialog 2:0c3a`.
Three failures reach `2:1b98`, which calls `Terminate 17:2f6c` for
the original alert.

On the previous Windows build, enable Copy protection and choose
Open Game on any valid slot during a fresh application session.
The port used to resume immediately. It now displays the existing
manual challenge before committing the load. A correct answer
restores the selected game after the fade and verifies subsequent
interactive loads in that application. Turning Copy protection off
allows direct load through the same save browser. The third wrong
answer displays a Windows alert and closes the application after
acknowledgment. The file remains intact. These checks cover what
happens after a valid slot was selected. Invalid files still report
the save error before a challenge is created.

The Windows opening tape through update 115 supplies the level-start
save. Through update 639 it supplies the harbor checkpoint save.
Open those saves through the integrated menu with Copy protection
enabled. After a correct answer the level-start case draws room 4,
X324/Y127, pose 43, 3/3. Its next sample agrees with original 162
at X349/Y140, pose 102. The harbor resumes in room 15 at X287/Y106,
pose 15, checkpoint 2 with 3/3, matching original 692.

The first prompt captures use the same manual pages on both systems.
The former port placed the dialog one pixel left and filled both
outer columns. Placing the 510-pixel panel at viewport X1 aligns the
border, symbol sprites and highlight bounds with the original
dialog. Of 24,780 and 24,791 differing pixels, that change left
4,642 and 4,648 in the prompt text inside `(68, 50, 449, 95)`.

`DoCopyDialog 2:1d22` calls `DialogDrawStr 2:0546` with the text
rectangle. On page 2, the front pass of `TextInRect 17:285a`
uses (55,40)–(465,100) and sends the lines to QuickDraw at
(68,66) and (142,89). The width calculation uses 384 and 235
pixels, with the breaking space still on the first line. Its
line advance is 23 pixels from the NFNT metrics. The previous
Windows prompt used 24 pixels and centered each trimmed line
in the full panel. The port now applies the original rectangle,
wrap and baselines. Both full original prompt images, on pages
2 and 5, match the corrected Windows renderer pixel for pixel.
The regression compares their text regions. The matching page 14
prompt is also visible at the ordinary level-2 exit. The
save-browser tests cover application lifetime, final failure and
the optional bypass.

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

The chamber deliberately lifts the background to meet the beach.
A second Windows capture suppresses just that artwork in the test
renderer with `DesertScene.read(..., retouch=False)`. The original
and Windows then agree over most of the chamber. At native sample
1005, 1,068 pixels differ: 558 in the lagoon palette and 510 on the
blue strip along the top. At the native cut from room 2 to room 1
at 959, cycle index 222 displays the color from index 224.
The same 558 lagoon pixels hold that color through update 1159.
`DesertFunc 18:0186–018c` skips palette rotation in room 1.
The top strip is identical to row 0 of the last beach framebuffer at
958, including the two black gutters. The live chamber keeps both
the entering palette and that scanline. A return across the boundary
also has a bounded replay. Use the
[palette return tape](early-campaign-tapes/level2-palette-return.rle)
as the level-2 inputs after the recorded ship passage. Both games
enter room 1 on local input 47 at X504 in pose 8, return to room 2
on 95 at X10 in pose 10 and enter room 1 again on 153 at X504.
The native capture's global samples are 957, 1005 and 1063.
Index 222 uses color 224 during the first chamber stay and on
the first two return samples, 1005 and 1006. It changes to 225
at 1007, then advances every third update on the beach. The
second chamber stay holds color 222. Both room cuts preserve the
preceding top scanline in each direction.

The port now accumulates rotations on shore updates, using the
room being left during a cut. The three-update cadence continues
while the colors hold in the chamber, including the 558 lagoon
pixels moved up 20 rows by the approved lift.
On the previous renderer the lagoon stayed at color 222 and the
beach jumped to the phase implied by the total time spent away.
The first palette fix also copied the shore's first scanline into
the chamber. The December 9 Windows playtest showed the resulting
blue strip crossing the rock. Room 1 now draws the approved
chamber artwork all the way to its top edge. The native palette
sequence remains active on both sides of the cut.
The regression checks the top row on both sides of each cut, the
held lagoon, the return pulse and the second chamber visit.
A second ordinary Macintosh New
Game entered the beach at 911 and cut at 959, 1007 and 1065. Its
first rotation comes three updates after arrival, and its first
pulse after returning comes three updates after the cut. Unmodified
Windows New Game matches this second clock phase. The first
Macintosh run starts one update nearer its next rotation. The
original reads the world word A5−0x349a at `18:018e–01a0` before
`FrameAdv 2:6754` increments it. Windows initializes its three-step
phase at level entry and preserves it across room cuts and retry.
Cross-level alignment with the original's world clock is still open.
The native word counts the gameplay display path at `2:674c–6754`.
A Windows trace of the ordinary ship route shows the local combat
frame frozen at 816 from the exit token through the level-2 load.
The harbor continues animating during its exit-song wait. The
original's two runs reach the beach at world counts 908 and 910.
In the second run it draws the ship at count 910 on the last
departure sample, and the first beach pose after NIS 9 still reads
910. The Windows palette recording advances 83 more exit-wait
callbacks after the exit token, then switches to the voyage at
902 and displays the beach at 4144. An application clock needs
to count the Windows ship display updates and omit the voyage.
To compare the beach phases, reproduce the end-song wait with
the same number of gameplay displays before NIS 9.

The same replay exposed an actor difference in the last beach
frame before each westward cut. At Macintosh 956 and 1062, the
Prince has X4 in pose 7, and his mask lies one pixel left of the
previous Windows drawing. The edge crop differs in 810 pixels.
`AddCharObj 3:0174–017c` passes the drawing point to
`ConvertX 4:33e6–3406`, which subtracts one when the point is
negative. The port now applies this existing draw conversion to
the unarmed Prince in the desert. Collision bounds use the original
actor position. The regression checks the original RGB hash in the
edge crop at local tape inputs 46 and 152.

With Ambient Effects off and `DesertScene.read(..., retouch=False)`
in the capture harness, compare 41 viewports from each original run
with the corrected Windows New Game at 4144. From the first displayed
beach frame, capture offsets 0–5, 44–54, 93–105 and 149–159. All 82
paired viewports match pixel for pixel when the initial palette phase
matches. Use the normal Windows phase for the Macintosh run starting
at 911. Supply `scene.game.desert.palette_tick = 1` on entry for the
run starting at 909. On this desert comparison build, both Windows
campaigns reached playable level 10 at 32546 and 32977, room 22,
X223/Y346, pose 15, 3/3. The later level-7 correction retimes the
routes from the western descent onward.

The initial paired audio capture for the return tape covers 154
updates beginning at Macintosh 910 and paced Windows 4143, with
12.85 s and 13.29 s of PCM. Use `tools.compare_replay_audio` on these
starts. The first wave 9803, one stone 9804 and music 9802 start on
the same updates. The original stops the wave on its first stone
cue at 981 and plays four stone starts. Windows overlaps the wave
under its mixed-effects policy and plays two stone starts with its
independently generated delays. On the return cut the old Windows
mixer starts the next wave immediately at 4238. Macintosh starts
the wave at 1006, one update after its cut. Both stream captures
preserve the cave song across the return.

A second paired record uses the same palette return tape and the
six original delays. It cuts back to the shore on local input 95,
Macintosh 1007. `DesertFunc 18:01ee–0238` tests the outgoing room
before `PrepCut 2:532c`. The original requests and starts resource
9803 on 1008. Windows now uses the outgoing room and position for
the environment audio decision, then flushes the mixer at the usual
point after the cut. In the new SDL replay cue 51 starts on input 96,
with the same four stone starts and cave-song start as before. All
16 viewport images across the return match the original painting.
The focused wave test rejects the previous cut-time start and checks
the first update on the beach. The next wave
repeat still varies by up to two gameplay updates in these captures,
which run with different Sound Manager and SDL device clocks.

The two original first chamber entries store
`01f0/0190/0170/01e0/01f0/0170` in the six stone foreground words
at cells 12–17. For a second Windows comparison, supply
`31,25,23,30,31,23` to the six `randint(21, 31)` calls in
`DesertState.enter_room` and retain symbol 2 and marked stone 2.
Read the low nibble as the stone phase. All six phases match
throughout the chamber with the same keys. The normal-entry,
paced recordings begin at original 911 and Windows 4142.
With the original art in the test renderer, the previous port
matched 147 of 155 viewports. The eight remaining frames had 24
differing pixels in total at Y245 or Y247. The first is Macintosh
989 against Windows 4220. The stones' scheduled redraw rectangles
at `18:0b54` include the first two differing pixels at (251,245)
and (404,245). The later drawing pass has a narrower clip.
`RedrawStone 18:0aa8–0ad4` submits the phase image and
`DrawCustomRoomImg 3:2476–2486` intersects it with the tile's
redraw rectangle. The original drawing record at `3:301e` on
989 has SHAP 4009 at X226/Y219 and X379/Y219, with a bottom of
245 in both cells of each stone. On 992 the SHAP 4012 records
at X221/Y214 and X374/Y214 have the same bottom. The old port
drew those sprites uncut, including the ink at and below Y245.
The port now clips both rising stone images at that row and retains
the floor color in the exposed area. A focused regression checks
native RGB crops for both updates with the approved chamber lift
enabled, and both hashes fail on the old renderer. The separate
Windows replay from the ordinary level-2 initializer uses the same
six delays and original painting. All 155 viewport images, from the
arrival image through input 153, match Macintosh 911–1065 exactly.

For the door, use the [complete level-2 tape](early-campaign-tapes/level2-windows.rle)
with symbol 2 and marked stone 2. At local input 224, Macintosh
1136 starts song 47 with the door at phase 0, as recorded in
the low five bits of foreground cell 10. The next update draws
phase 1 and starts effect 17. The previous Windows port drew
phase 1 and started effect 17 alongside the song. `DesertFunc`
queues the exit and the song at `18:07ca–07fa`. The newly
scheduled object first runs `AnimDsrtExit 18:067c` on the next
update. Windows keeps the phase at 0 during activation and advances
the gate before collision on subsequent updates, as the original's
`AnimTrobs` call at `2:6230` does. A focused check verifies that
the frame which reaches phase 19 already lets the Prince pass.
The stage replay with the ordinary level-2 initializer,
the six recorded delays and the original painting matches all 27
door crops `(0,70,95,239)` at Macintosh 1132–1158. Song 47 starts
at 224, effect 17 at 225 and effect 17 stops at 245, matching
Macintosh 1136, 1137 and 1157. The replay still reaches level 3.

At original 983, 985, 990 and 991, cue 52 starts or replaces
itself. Windows requests it at the same four offsets, including
duplicate requests from stones that start together. The previous
mixed mixer coalesced the last three updates while its 0.738 s
stone voice was active. The comparison replay with
`AudioEngine(mix_mechanisms=False, mix_effects=False)`, from the
ordinary level-2 initializer and the same delays, starts all four
stone sounds on the matching updates and stops the wave at the
first start. It also starts the cave music on the same update.
The three remaining wave starts lead the original by one, one
and two updates in that one-voice trial.

The normal Windows mixer now restarts the rising-stone voice
between updates under its native mode-2 rule
(`18:0a18–0a20` and `SetCueSnd 5:530a`). Simultaneous stones
still share a request. With the same delays, paced Windows
from the ordinary level-2 initializer starts cue 52 at
71, 73, 78 and 79. Compare Macintosh 912 and Windows 0 for
154 updates with `tools.compare_replay_audio`. The two PCM
captures share six effect starts and cave music 9802. The
Windows wave still has about 0.69 s left when the first stone
starts. It can finish its sample while the stone plays. The
two remaining wave starts lead the Macintosh by one and two
updates. The regression
fails on the previous mixer at the second rise and also checks
one dispatch per update and a continuing wave.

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
earlier on Windows. The source clip lasts 3.301 seconds. The
Macintosh voice reports completion after 3.310 seconds, just after
update 952, and restarts on 953. The two Windows starts are 3.328
seconds apart in the mixer capture. The retry follows each
playback clock (`18:01ee–0206`).

Native stone effect 52 replaces the wave on update 983. Windows
keeps it eligible to overlap until the cave song starts at the
equivalent of native update 1004. The overlap follows the
[approved mixed-effects policy](../AUDIO_RECOVERY.md#mixed-gameplay-effects).
Stone rise and sink starts still differ under the independently
advanced puzzle RNGs. The gate-move cue is one update later on
Macintosh. Align the puzzle delays before changing those triggers.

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

The original save trial uses the same branch and
`--save-restore 963 1100 --answer-manual`. The unassisted quicksand
death still occurs. Save Game and Open Game both return success.
After the manual prompt the original restores the beach and 3/3
at update 1102, in pose 257, X276/Y226.

The [chamber reentry tape](early-campaign-tapes/level2-quicksand-reentry.rle)
adds a new walk from the beach, starting with Left at local update
250. In the native Space trial, the beach retains symbol 2 and
marked stone 2. At 1189 the Prince reaches the chamber at X504/Y226,
pose 8 and 3/3 health. The same choice remains in effect, the exit
is closed, the support column is reset, and all six stone counters
begin their rise delay. The previous Windows build rolled symbol 0
and marked stone 1 after the Space restart. With desert seed 20,
the correction keeps (2, 2) through Windows update 277 at the same
position and pose, with the six phases at zero. Both stop at X432
with pose 15, using the newly armed stone delays.

The original File Open clears the symbol to −1 at beach update 1102.
The chamber then draws symbol 2 and marked stone 5 at 1189. The
separate Windows File load also draws a fresh pair. Native
`RestartGame 2:5bca–5bd2` avoids the full LoadLevel path. Full
`LoadLevel 3:57a2–57c4` resets the symbol through `18:03aa–03b0`.
`SetupDesert 18:0462–0484` chooses both words only when the symbol
is −1. The Windows change preserves the two words across an in-level
restart while resetting the gate and stones through the existing
world setup. File saves retain the existing progress format.
The earlier Space capture also returns to the beach with the
rotated color at index 222 on original update 1102. The paired
File Open returns with the base color. Windows now preserves
the palette on Space and initializes it on Open Game.

## Level 3 entry and first landing

The [short tape](early-campaign-tapes/level3-entry-landing.rle) uses
the normal cave entry reached through the level-2 challenge.
Put the expanded masks in Macintosh `tape-03.txt` and build with
`--last-level 3 --answer-manual --story-video --capture 1175 1260`.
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
controller uses the one-update terminal idle already recovered in
the Temple. The same issue occurs in room 4 on the next landing,
this time in SEQS 49. At entry+82 both have pose 119 and X501.
Held Right leaves the original at pose 15/X501 on sample 1258,
then pose 1/X504 on 1259. The previous Windows build skipped the
idle here even after the first correction. The expanded tape and
regression cover both landings. With both fixes the continuous
Windows capture agrees through entry+114. At entry+115 the
native mode word becomes 8 during a room-16 dart contact. The
correction and a short retry branch are below.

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
classifying this as a missing or premature song. The safe route
beyond room 16, combat, the two upgrades and the exit still need
a continuous paired replay.

### Room 16 darts and retry

Append the [dart suffix](early-campaign-tapes/level3-darts.rle)
to the short level-3 tape. The normal campaign reaches native room 16
and takes two real projectile hits during the run. At entry+115
the first dart takes one life and continues pose 37 at X218/Y226.
Native `8:3154–3156` sets mode 8 on the impact update. Windows was
already drawing the hit flash but left the mode at 0. It now sets
mode 8 for that same flash and clears it on the next update.

At entry+124 the second dart reduces life to zero. The original
selects SEQS 85 through `8:3196 → 6:5562 → 6:57a6` and still
draws pose 8 at X413. On entry+125 it draws the first death pose,
179 at X413. The previous Windows controller advanced SEQS 85
as soon as the dart selected it. Delaying that advance to the
ordinary actor step matches the original two samples. The test
plays the route and checks both the transient mode and the
first visible death frame.

For the native retry build, add `--retry-at 1350 --capture 1288 1365`.
On Windows use `--retry 3 174` with the combined tape. This branch
stays clear of checkpoint and sword state and returns to the
cave entrance. Native sample 1352 is the first moving sample
after retry in room 1, X238/Y226, pose 46 and 3/3.
Windows restores the supported entry state, 3/3
and the entrance-door startup. The save trial made a progress save
from room 16 and reopened it after death. At native sample 1351
the original accepts the file without another manual prompt.
Sample 1352 restores room 1, X238/Y226 and 3/3 on the first update
after load. Windows `--save-restore 3 112 174` restores the same
entry pose as Retry, clears the darts and initializes the door at
phase 79. Both games return to the start of the cave because there
is no checkpoint in this trial.

### Level 3 exit and discovery scene

The [shared level-3 tape](early-campaign-tapes/level3-route.rle) leaves
room 16 with one life, reaches the western rooms via room 22 and
opens the room-30 exit from the ledge adjoining room 31. It takes
the room-30 stairs at X321/Y304 and plays the discovery cutscene.
Both campaigns enter level 4 in room 1 at X289/Y346, 3/3 life and
pose 45. The native run calls NIS 10 after sample 2288 and draws
the entry at sample 2289. Windows reaches playable level 4 at
global sample 10240. The `0` tail keeps the Windows cutscene
playing until the level changes. This route uses a different exit from
the user's Macintosh video, which shows room 13 and two upgrades.

For the Macintosh run from New Game, expand the level-1 Macintosh,
level-2 and level-3 shared tapes to `tape.txt`, `tape-02.txt` and
`tape-03.txt`. Build with `--last-level 3 --answer-manual --story-video`
and the level-1 recorded seed 1735059710. Save the private guest's
entry observation for level 4 before comparing the cutscene tail.

### Both health upgrades

The [user's level-3 route](../LEVEL3_ROUTE_AUDIT.md) identifies
the flasks in rooms 10 and 20. The [native pickup and drawing probes](../CAVERN_RECOVERY.md#normal-and-mega-potions)
already cover the tile types, phase table and mechanics. A live
side trial supplies the actor at each flask after the original
level initializer. It keeps the original resources, pickup
controller and audio. For the first room supply room 10, cell 17,
native X599/Y226 and 3/3 health. For the second supply room 20,
cell 8, X650/Y106 and 4/4. Use the same entry state on Windows
at viewport X392 and X443. The displayed pose is 15, with the
Prince facing left. The first startup comparison faced Windows
right and produced a different pickup alignment. After matching
the observed facing, the actor position and pose agree on all
41 samples in each room.

Use held masks `0*6 16*25 0*28`. In the guest's level-3 observer,
supply room and cell in LEVL at `2:5cf4`, X and entry capacity at
`2:5d82` and standing SEQS 2 at `2:5e36`. Use seed 1735059710
at the first key sample. In the Windows replay harness, resume
from the specified room and use Ambient Effects off. The first
drink poses are 191 at 9 and 198 at 16. The flask tile has been
removed at 9. Both engines refill the Prince and increase capacity
at 25, to 4/4 in room 10 and 5/5 in room 20. They return to pose 15
at 29 at X417 and X468, respectively.

The room-20 Prince and flask image agrees pixel for pixel in
`(405,12,512,110)` from 9 through 40. Earlier flask particles
and room scenery still vary. In room 10 the post-drink crop
has 58 differing pixels in `(371,215,398,230)` from 10 onward.
Replaying the supplied room with `LevelRenderer` art retouch
disabled makes that crop pixel-identical at 10, 16, 25, 29
and 40. Re-enabling the approved floor edits restores the same
58 differences. Both guest and Windows
PCM play effect 9775 at 16 and the upgrade music 9776 at 25.
They choose different ambient resources on each side of the
upgrade. The first supplied Windows start still had the level
entrance door closing and played its slam 9772 at 1. Set the
Windows entry door to its last frame before sampling. The
repeat has no slam and keeps both pickup cue offsets.
The ordinary full route recorded above uses the western exit.
The following branch verifies the first upgrade from New Game.

### First health upgrade from New Game

Replace the level-3 exit tape with the [438-update first-upgrade
tape](early-campaign-tapes/level3-first-upgrade.rle). On Windows
use the usual New Game and manual path, `--desert-seed 20
--answer-manual`, the level-1 Windows tape and the shared level-2
tape. On Macintosh use the previous section's New Game inputs and
build flags, substituting this tape for `tape-03.txt` and capturing
1550–1650. Ambient Effects is off. Start level 3 from its ordinary
room-1 entry, X238/Y226, pose 45, and 3/3 health. Both runs reach
room 10 facing left with 1/3 health. The Windows recorder can also
replay the branch independently with `--stage-level 3 --seed 1
--capture 398 430 --audio`. Sample 0 follows the entry image.
For this New Game guest run, add 1174 to the local update number
to find the equivalent original sample.

| Local update | Macintosh sample | Both games in room 10 |
| --- | --- | --- |
| 398 | 1572 | X410/Y226, pose 15, with 1/3 health |
| 402 | 1576 | X409/Y226, pose 191 and the flask removed |
| 409 | 1583 | Pose 198, with drink effect 9775 starting |
| 418 | 1592 | Pose 205, capacity and current health 4/4, music 9776 starting |
| 425 | 1599 | X417/Y226, pose 15, with 4/4 health |

The room-10 crop `(370,165,455,231)` agrees at 402, 409, 418,
425 and 430 with original floor art. The approved retouch
changes part of that crop below the Prince. There are also
differences in the bottom-floor band and in particles before
the pickup. The original effect finishes at local 417 and
music at 429. Windows plays their corresponding resources 23
and 24, and resumes ambient music at 430.

Before the correction, the first actor difference was local 227,
original image 1401. Through 226 both were in room 3, at X507/Y346
in pose 33 with all keys released. The original draws standing
pose 15 at X505 until Right is pressed at 232. Windows dispatched
a pending Right on the idle transition, drew pose 1 at X508 and
entered room 2 early. It rejoined at local 329.

The live guest was repeated from New Game with the same gameplay
seed and a read-only control trace. At original controller sample
1395, GenCtrl `6:074a–0760` calls ClearControls `4:3e3a` with
pose 26 and selected SEQS 3. Forward is consumed before that call
and zero afterward. At 1396, when both keys are up, SetControls
`4:3e84` sees neutral axes and leaves the bank neutral. At 1402
GenCtrl `6:0560` sees pose 33 and makes no selection. At 1407
the fresh Right reaches the standing gate and `6:0006` selects
SEQS 1. Controller event numbers precede the corresponding
frame commits by the order of the observer's sampling sites.
This trace uses original input, actor and animation routines
and adds read-only logging at those entry and return points.

The old port re-sampled Right during the Shift release callback
while Right itself was still held in the host key list. The
pose-26 clear had already run, so that transient sample wrote a
fresh pending Right. Windows now lets the update sample both
releases together during the cavern forward-jump recovery.
The regression replays the ordinary prefix through 232. The
old code fails at 227. After the correction all 438 updates
match in displayed room, Prince X/Y, pose and current and
maximum health. The same tape still reaches the flask with
4/4, and the western route still reaches playable level 4.

After the first flask, append `1*8 0*15 18*12 0` to the
first 430 inputs to reproduce a related room-10 difference.
On update 464 both Princes face right at X297/Y226 in pose 15
after the Shift turn. On 465 the original remains at X297
when both keys are up. The previous Windows callback dispatched
a run before the Right release arrived and drew pose 1 at X300.
The original bank probe at `4:3e84` and `4:3d96`, through
GenCtrl `6:0560`, starts with consumed Right, held Shift and
displayed pose 15. Neutral axes yield a zero bank and no request.
Keeping Right while releasing Shift yields Forward=1 and a
run request. The probe supplies the actor and old bank and
observes routing with action bodies as no-op call sinks. The
ordinary run supplies the actual keyboard sample and animation
result. Windows defers standing dispatch after the turn until
both host events are sampled. The regression checks both
releasing the arrow and continuing to hold it.

### Both upgrades from New Game

Use the [1,051-update two-flask
tape](early-campaign-tapes/level3-both-upgrades.rle) in place of
the first-upgrade tape with the same New Game setup. The first
430 inputs are shared. Right at 465 and Left at 497 explicitly
leave the room-10 plate and return to it. Run east after it
opens the gate. In room 17, the upper plate opens the stone
gate. The same ledge grab and climb used by the western exit
tape bring the Prince back from room 18 to room 17, then he
crosses the open gate and drops through rooms 19 and 22. Head
west from room 22's middle floor to room 18. Lower the Prince
from the ledge facing right and use the recorded Down/Shift
sequence to release onto room 20's upper shelf.

Original capture flags `--seed 1735059710 --capture 2174 2225
--last-level 3 --answer-manual --story-video` record the second
drink. This guest enters level 3 at 1174 and the first input
is 1175. The Windows early-campaign recorder can use
`--stage-level 3 --seed 1884838136 --capture 1002 1050 --audio`
for a shorter capture of the same level. On the full Windows
New Game run with SDL audio, the first and second capacity
increases were at global 4873 and 5484, equivalent to local
418 and 1029. The original increments at 1593 and 2204.

| Local update | Room | Shared observation |
| --- | --- | --- |
| 418 | 10 | X409/Y226, pose 205, capacity and current health 4/4 |
| 698 | 17 | X105/Y346, pose 67, takeoff for the upper plate |
| 790 | 17 | X355/Y346, pose 141, climb from room 18 |
| 817 | 19 | X43/Y320, pose 41, through the open gate |
| 832 | 22 | X204/Y92, pose 106, dropping from room 19 |
| 954 | 18 | X457/Y226, pose 145, lowering from the east shelf |
| 1010 | 20 | X461/Y106, pose 107, arrives facing right |
| 1013 | 20 | X463/Y106, pose 191, second flask removed |
| 1020 | 20 | Pose 198, drink effect 9775 starts |
| 1029 | 20 | Pose 205, capacity and current health 5/5, music 9776 starts |
| 1038–1050 | 20 | X455/Y106, pose 15, with 5/5 health |

At room-14 update 575 the Prince has pose 85 in SEQS 11
at X159/Y346, with Up held on both platforms. The original
shows idle at 576 and starts SEQS 24 at 577. The former port
skipped idle and showed pose 67 at X156 on 576. Executing
GenCtrl `6:0560` with that pose and a supplied pending Up
issues no action at 85 and requests Up at pose 15 via
`6:05fe–0618`. The microprobe supplies the input and action
endpoints and excludes physics and drawing. The corrected
live replay originally agreed from the initial update through 893 in
displayed room, Prince X/Y, pose and both health values.
The first visible separation on `aa1d4290` was in room 22 at
894, pose 105, with the Prince ten pixels farther left. A repeated
read-only original trace from the level initializer follows
`2:6376–63a6` and `4:582a/5868–5884` on 894. Move spends
the retained horizontal speed of three, then the native
wall contact restores X137 and backs off to X147 without
changing pose. Both actors entered the room-22 landing at
833 with horizontal speed three. `HitFloor 6:0476` clears
vertical speed, and the high bump at 891 takes the
`4:5886` branch to SEQS 45 without clearing drift.
The former port cleared speed at both points and remained
at X137 on 894. The displayed positions then differed
through 952.

Windows retains horizontal speed at the cavern soft landing
and on entering SEQS 45 from the high bump. The next mode-4
falling contact over open space applies the ten-pixel recoil
through the existing wall sweep and stops horizontal drift.
A narrow fixture verifies that an opposing wall can limit the
recoil. The two-flask regression checks seven original
position, pose and velocity samples from 833 through 897.
All 1,051 Windows updates now match the original New Game
trace in input mask, displayed room, Prince X/Y, pose and
health. Both recordings request effect 296 at the second
landing on 897. The short original collision trace uses the
normal level initializer and the full game loop with read-only
observation of the collision and actor state.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign rendered/room22 --stage-level 3 --seed 1884838136 --tape docs/research/early-campaign-tapes/level3-both-upgrades.rle --capture 890 898 --audio
```

The room-20 Prince and flask crop `(400,10,512,110)` is
pixel-identical at 1013, 1020, 1029, 1038 and 1050 with
original floor art. The right stone column crops the
Prince's upper body the same way when he bends for the
flask. The whole viewport matches at 1006 during the
room-18 descent. At the cut at 1010 the room
still shows different flask particles, and later the
skeleton or floor patch differs around `(103,277,127,313)`.
Both PCM streams start the drink and upgrade at 1020 and
1029. Native playback finishes the effect at 1028 and
music at 1040. It starts cave ambience 9851 at 1012. The
Windows ambience continues into the drink. On 1041 the
original and Windows start ambient resources 9856 and
9841, respectively. In the port's mixed-effects policy,
landing 10048 plays alongside the skeleton sound at 1010.
The original single voice plays skeleton cue 9813 alone.
The 42-update PCM comparison starts at Macintosh 2183
and Windows local 1008.

To test File Save and Open after the second flask, append
neutral updates to the tape. Windows `--save-restore 3 1038
1050` saves 5/5 in room 20 and loads the original entry
capacity of 3/3 with no checkpoint. Its first advancing
sample at 1051 is room 1, X238/Y226, pose 46 and door
phase 47. The next is X241, pose 47 and door phase zero.
The native trial uses New Game, the same manual observer
and `--save-restore 2213 2225`. It accepts both dialogs
and draws the same first two room-1 states at 2227 and
2228, including 3/3 health and the entrance door phases.
The staged Macintosh attempt also accepted File Open
but stopped at the menu before a playable sample. The
ordinary run supplies the successful restore evidence.

The two-flask tape ends with the upgrade. The separate
western tape above supplies the complete ordinary exit.
The [west trial](early-campaign-tapes/level3-both-upgrades-west-trial.rle)
adds 155 inputs to the two-flask tape. It uses the same
New Game setup in the original with 40 trailing neutral
updates. On Windows use the staged level-3 recorder and
seed 1884838136 as above. Match the first tape sample to
the first advancing cave input, since the ship's music
wait can shift the global index. In the repeated guest
run that input is global 1176. The Prince's position,
pose and health agree through local update 1142, X72/Y320,
pose 41 and 4/5 in room 20.

On local 1143 the running jump reaches X39/Y318 and
pose 42 on both platforms. Original Collide
(`2:639a → 4:5738 → 4:5766`) adds 31 pixels and selects
SEQS 46 through `4:589e → 4:5a26`. It finishes at X75/Y339
in pose 102. Windows also reaches X75 with that pose
before its second sweep. That sweep keeps the newly loaded
body outside the barrier. Its left edge is X63 before
the sweep and X72 afterwards, shifting the anchor to
X84. Retain the barrier safeguard. The extra clearance delays
the next wall contact from 1146 to 1149. By 1153 the next
Right press reaches the two actors in different poses.
The opponent phase and gameplay RNG also differ in this trial,
so the later combat is outside this terrain comparison.
Windows crosses the west gate at 1190 and rests in room 21
at X437/Y346 with 3/5. The same input leaves the Macintosh
in room 20 with 2/5 at 1205. It dies during the neutral
tail at 1242. A route retimed at the wall recovery and
with the skeleton's starting state aligned is still needed
for a shared comparison through room 13.

### Buffered cavern inputs after recovery

The [modifier trial](early-campaign-tapes/level3-modifier-recovery.rle)
keeps the original inputs at three measured cave transitions.
Native `GenCtrl` reads the displayed pose at `6:05fe–0618` before
`AnimChar`. With Shift held after the second hard landing, the
native actor shows pose 15 at X501 on update 82, then starts the
step at 83. Previous Windows selected pose 121 at X503 on 82.
At update 95 in room 16, the native actor draws one idle sample
after pose 132, then takes the Shift+Up command. After pose 85
at update 113, it also draws one idle before responding to Right.
Windows now lets each recovery show idle before the next command
and matches those samples. The original New Game trace uses
global samples 1258, 1271 and 1290 for the three idle poses.

When replayed unchanged, the old level-3 route dies on the second
dart with the recovered timing. The Windows exit tape holds the
original commands through the extra recovery updates and still
reaches level 4 on both systems. On the shared exit tape after
the run jump in room 3, the original shows pose 7 at X69 on update
154 with movement released. It begins the brake on update 155.
Windows previously showed pose 53 on update 154. The existing
`GenCtrl` gate at `6:11e4` now applies to the cavern run-jump
and run-start sequences. The regression checks updates 154–155
and the equivalent room-17 brake at updates 409–410.
The room-18 climb used to start one update late. Replay the shared
tape from the level initializer through 523 and capture 489–523.
The original stages with gameplay seed 1735059710. The Windows
capture uses seed 1887409215 and the clock sampled before key changes.
Both carry one life and catch at 492, X336/Y106 in pose 80, holding
Shift. Watch A5−0x4f96 in the original `PalaceState` after drawing.
`Catch 4:392e–3936` sets the timer to 12. On the next update,
`PlayerCtrl 4:3cc8–3cce` reduces it to 11 before `GenCtrl
6:18f2–1902` reads it. The port used to hold 12 for that update.
With Shift+Up held since 495, both now show pose 91 at 503, start
climbing at 504 and enter room 17 at 510, X355/Y346 in pose 141.
The route regression previously failed at 504 and 510.

A second Macintosh fixture checks an in-room catch on row 1 in
room 22. Supply room 22, cell 8 and facing word −1 during
`SetKidDefaults 2:5cf4`, X667 at `2:5d6e` and standing SEQS 2
at `2:5e36`. At the first `2:6100`, supply the collapse state
that `BreakLoose 5:272a–2790` creates. Apply `(word & 0xffb0) | 11`
to the foreground at `LEVL + 0x6f8 + 22*120 + 4*4` and append
`(cell 4, room 22, forced 1, type 11)` at the next eight-byte slot
in the Trob bank at A5−0x448e, incrementing A5−0x43e6. This
supplies the forced activation and omits its initial warning cue.
The original runs the falling floor, collision, hand catch and
climb. Use `0*2 1*25 20 16*56` or `0*2 1*25 16*2 20*54`.
Both catch in pose 80 at 30 with timer 12, decrement to 11 at 31,
and draw pose 135 at 42. The first tape releases Up after one
sample and the second holds it. The actual elapsed 12 updates
also sets the existing Windows collapse regression expectation.
The separate room-24 check supplies room 24, cell 15, facing word
0, X492 and standing SEQS 2 at the same initializer sites. Hold
Shift+Up from update 0. With the original loose floor untouched,
the climb reaches pose 145 at 25, falls at 26, catches at 30 and
climbs at 42. The original shows idle at X212/Y106 at 59 and the
next held-Up hop at 60. The Windows room-24 regression now checks
both updates, accounting for its one-based test ticks.

The full viewport at 492, 493 and 503 is pixel-identical before
and after the correction. At 504 and 505 the old build has 291
and 548 differing pixels around the Prince. The fixed frames match
exactly. Both now cut back to room 17 at 510, where 1,038 room
pixels still differ. The grip effect starts at 492 on both systems
(original 9761 and Windows cue 9, about 0.31 and 0.29 seconds).
Both start music at 511. The original reports resource 9860 and
Windows plays cue 108. The stairs from 1018–1028 still match for
actor position, pose, input and health.

On the room-30 stairs the paired effects start on the same updates.
The taps alternate resources 10046 and 10047 with opposite initial
phase. The frames at 1018, 1022, 1025 and 1028 differ by 926, 795,
633 and 869 pixels across the room. Comparing the complete room
frame includes the platform, door and surrounding animated scenery.

The original calls AddSong(32) at `6:0fea–0ff2` when the previous
stair pose is 224. Sound Manager starts resource 9784 as pose 225
appears at native sample 2202, or entry+1026. Before the fix Windows
started it at 1040 when SEQS 70 finished. Windows now queues it on the
update after pose 224 and keeps it playing through the exit handoff.
The short regression runs SEQS 70 at the room-30 stairs, checks
the first start and verifies that the exit gate keeps the same song.
Repeat the captured comparison by adding `--capture 1018 1054 --audio`
to a Windows `--stage-level 3` run with the shared tape. Pair 37
updates starting at global native 2194 and Windows 1018.
The corrected capture has one matched music start and eight updates
with the opposite footstep variant.

## Bounded level 4–9 entries

These are paired entrance probes at each game's level initializer,
before any dev room jump or changes to gates, items or opponents.
The earlier levels are supplied so each short repeat can start
without another campaign replay. Ambient Effects are off.
The Macintosh entry observer supplies 3 HP and its usual fixture RNG
settings. Independent ambient selections remain comparable by
resource and timing when the seeds match.

Use the [cavern inputs](early-campaign-tapes/cavern-entry.rle)
for levels 4 and 5, and the [ruins inputs](early-campaign-tapes/ruins-entry.rle)
for levels 6–9. The 60 updates have twelve neutral samples, fifteen
of horizontal input and thirty-three neutral. All actor fields in
the trace agree at entry and on all sixty input updates.
The matched effect counts align resource and update. The native
initial music starts before update 0 and the Windows start is
at update 0. The independent seeds selected different cues.

| Level | Entry room, X/Y and pose | Sampled playfield | Matched effect starts |
| --- | --- | --- | --- |
| 4 | 1, 289/346, 45 | 341–643 differing pixels within the low entrance room | 5 |
| 5 | 1, 238/346, 45 | 640–764 differing pixels in the entry and dart section | 5 |
| 6 | 27, 167/346, 15 | Exact through the sampled update 25. Twelve pixels near the cliff edge on 40 and 59 | 5 |
| 7 | 32, 214/346, 45 | Stair interior differed at entry. Four pixels around the upper slab on samples 25–59 | 3 |
| 8 | 16, 265/226, 45 | Stair interior differed at entry. Twelve pixels by the jamb on samples 12–59 | 5 |
| 9 | 10, 316/226, 45 | Stair interior differed at entry. Differences return as the blade and floor move near the end | 7 |

The level-5 dart at update 29 also shows the original mode 8,
confirming the fix on a second real projectile. Windows plays
additional simultaneous effects in the level-5, level-7 and level-9
trials. The native single-effect bus admits fewer starts in those
windows. For levels 7–9, the original Windows captures show the
stairs through the open entry arch and a dark interior on Macintosh.
The [Ruins entrance stair cover](#ruins-entrance-stair-cover) below
matches those first images after restoring the dark interior.
The later pixels and unmatched effect timings remain open
for room-specific checks.

```powershell
# Set $level, $tape and $pose for the row above. Expand the input
# tape into tape.txt in the fresh native guest after compiling.
.venv/Scripts/python.exe -m tools.prepare_temple_route_observer $level $emulatorSource "$root/entry-observer" --health 3 --pose $pose --capture 0 59 --audio --mute-audio
make -C "$root/entry-observer" CC=gcc WINDRES=windres MDRV_HIFI=1
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-entry" --stage-level $level --tape $tape --capture 0 59 --audio
.venv/Scripts/python.exe -m tools.compare_replay_audio $level "$root/mac-entry" "$root/windows-entry" "$root/paired-entry" 0 0 59
```

### Level 4 gate bump and exit

Start the [gate-bump tape](early-campaign-tapes/level4-gate-bump.rle)
at the level-4 initializer. Both traces agree through update 51
at room 2, X284/Y339, pose 43, 3/3 life and Right+Shift held. The
first mismatch is the gate collision at `2:639a–639e`, where the
Macintosh selects SEQS 47 at X279/Y346 and draws poses 50, 51 and
52 at updates 52–54. The previous Windows code ended update 52 in
pose 102 at X259/Y365. The mode-5 support gate in `5:1240–124c`
keeps the active wall-bump poses out of the floor check. The Windows
cavern Prince now finishes those poses and lets the floor check run
before the buffered standing command on update 55. The next fall
samples match through the catch in room 4 on update 59 at X285/Y106.
The swept wall correction still supplies the safe impact position.

The full room-2 frames at updates 48–58 differ by 109–131 pixels
around the scenery at X406–463. Replaying with only the artwork
retouch disabled removes the 109 approved floor-tip pixels from
the comparison. The remaining zero to 22 pixels lie in the torch
box `(460,279,464,308)` and vary with the torch phase. The actor
is outside both areas. The five room-4 frames at updates 59–63 are pixel-identical,
including the ledge overlap. The original PCM covers 1.32 s and
the Windows PCM 1.37 s. The one effect start in that interval
matches on the same update. The existing background music continues
through the room cut in both captures.

The port draws a slip when a cavern running jump enters SEQS 47
from pose 44 without support after the stop. This applies on the bottom
row and at the middle gate in level 5, room 2. On updates 52 and 53 the same
leading leg from 43 holds against the stone. A four-pixel drawing offset
puts the sole against the slope. The second drawing lets the shoulders
recoil (49), the trailing hand open (43) and the back leg drop (53).
On 54 the torso leans back (56), the arms spread (36 and 56) and the
front knee bends (57) as the heel lifts. The trailing leg enters 102.
On 55 the back arm sweeps up (154) behind the reach of 102 and the boot
turns down (103). That drawing sits six pixels above the simulation to
let the drop accelerate into pose 103. Both arm poses have slightly
fuller forearms, with the original hand positions and boot contact.
This timing is a presentation choice. The image comparison above predates
it. The simulation still runs poses 50–52 and reaches the room-4 catch on
update 59. The gate-bump test checks the hold, boot and hands alongside
that trace.

The [Windows level-4 tape](early-campaign-tapes/level4-windows.rle)
crosses the gap and drops to the room-22 landing, then goes east via
rooms 24, 25, 27 and 28 to the room-26 opener at row 1/column 8.
It waits for the door, returns west to room 22 and takes the stairs
at row 2/column 3. Windows enters level 5 at update 2459 in room 1,
X238/Y346, pose 45 and 3/3 life after the tree cutscene. The earlier
Macintosh trial takes two fatal hits on the return through room 24,
at updates 1106 and 1129. The
[Macintosh level-4 tape](early-campaign-tapes/level4-macintosh.rle)
keeps Left held from update 1075 until just past the room-22 cut.
This keeps the Prince ahead of the skeleton. At entry+1081 he
crosses into room 24 at X496/Y346 and at 1138 into room 22 at
X487/Y346. Both crossing samples show 2/3 life. After braking,
Shift+Left at 1190–1201 puts him in range of the stairs. Shift+Up
takes SEQS 70 and the exit song starts on pose 225 at 1211.
The native campaign from New Game plays NIS 20 after global update
3588 and reaches the ordinary level-5 entry at 3589, in room 1,
X238/Y346, pose 45 and 3/3 life. The bounded Macintosh run from
level 4 reaches the same entry at update 1298.

For the Macintosh campaign, expand the level-4 tape to
`tape-04.txt` alongside the first three tapes. Build with
`--last-level 4 --answer-manual --story-video --seed 1735059710`
using the same disk preparation as level 3. Capture global updates
3365–3505 for the westbound pass, cautious step and stairs, or
1075–1215 from the bounded entry.
Windows and Macintosh share the actor coordinates and poses up the
stairs. The five matched room frames in poses 217, 219, 222, 224
and 225 formerly differed by 2,156–2,530 pixels. Most of the
difference surrounds the skeletons and torches. Within the
doorway crop `(216,245,285,340)`, the first three poses matched
and the last two had 14 and 49 missing Prince pixels on Windows.

In the bounded Macintosh replay, `DrawCaveExitMovable 8:1cfe`
reads the saved Prince's pose while `8:1d0e–1d32` tests the
working actor's height. During room 22's poses 224 and 225, the
read-only trace sees the skeleton at row 2/Y346 in the working
record left by `CutOpponent 6:424c–4366`. The Prince is at
Y321 and Y320. The original does not promote the front stair
shape. Windows used the Prince's height for both tests and
hid his pixels at the jamb. The corrected draw samples the
last active opponent's relative height when the bank contains
an opponent. All five doorway crops now match. The regression
compares the two affected crops on Windows 1172–1173 to the
independently repeated native 1210–1211 images. The rectangular
stair clip still applies. The two ordinary level-5 entry images
differ by 751 pixels across the lower scenery, with the same
standing anchor and life.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign rendered/level4-stairs --stage-level 4 --seed 831266149 --tape docs/research/early-campaign-tapes/level4-windows.rle --capture 1172 1173
# Native stage 4, seed 1735059710, level4-macintosh.rle, capture 1210 1211.
```

On the westbound skeleton return, compare Windows 1050–1078
and native 3340–3368. At 1050/3340, 1060/3350 and 1070/3360
the Prince has the same X, Y, pose and 2/3 health in room 25.
The Windows stage uses seed 831266149. A separate bounded original capture from the level-4 initializer
confirms the Prince region pixel-for-pixel at 1050, 1060, 1070,
1073 and 1075. The full viewport differs by 255 pixels at 1050
and 4,975–5,547 pixels at the later samples, when the trailing
skeletons are in different positions. The paired PCM covers
about 2.4 seconds from the first aligned sample. The footstep
resources 10046/10047 occur on both. Windows starts cue 294
and cue 295 together at 1077. The original only uses one effect
slot at the corresponding point. Both record the gate movement
resource 9769, which is Windows cue 17. It starts at Windows
1073 and native 3364, one paired update apart. The room-24 and
room-22 cuts are at Windows 1082 and 1127 and native 3371 and
3428. These later samples have different pursuit spacing and
commands. Check the skeleton and mechanism hit timing with a
shared return input before treating their remaining sound starts
as trigger differences.

The bounded level-4 trial also locates the gate sound before the
camera cuts. At `AddGateSound 5:3828`, read the cue at SP+4
and the mechanism room and cell at A5−0x43ec and A5−0x43ee.
Original update 532 starts 9769 for room 24, cell 22, while the
camera is in room 25. On the Windows route the same gate first
queues cue 17 at 533, also from room 25. On the return leg, the
same gate starts again at native 1074 and Windows 1073. The native
probe also starts 9769 at update 64 for room 2, cell 25, while the
camera is in room 4. Both gates are audible offscreen in the original.

On the bounded return, the masks agree through 1076 and the
Prince agrees across the 1072–1075 cue window. The original
requests effect 27 at 1073, starts resource 9779, and replaces
it with the gate on 1074. Windows dispatches effect 27 at 1072
and starts the gate at 1073. At 1072 the leading skeleton is in
pose 197, X268, on Macintosh and pose 198, X263, on Windows.
The early difference in this tape predates the sound window.
On the room-23 cut at 307, both record the same zero-health
skeleton at X506 in pose 207. At 308 Macintosh keeps it in
room 23 at X506, while Windows transfers it to neighbouring
room 5 at X−4. Both display pose 208. The Prince and the mask
still agree, but the RNG words differ (1592981850 and 831266149).
Replaying the first 340 inputs from the Windows tape on Macintosh with
`--stage-level 4 --seed 1735059710 --gameplay-seed-at 4 307 23 831266149`
uses the captured Windows seed before the next update. The
Macintosh again keeps the heap at X506 in room 23 through
312. The native RNG then advances in this room while the
Windows RNG stays at the supplied value.

The original opponent pass enters 2:65da and leaves at 2:6674
with room 23 and native X713 on every observed heap update.
`CutAllOpponents` reads a room-cut delay of 2 and 1 at
308 and 309, and then calls `CutChar` for the Prince once the
delay expires. The heap is stationary throughout. Windows
previously ran the actor sprite bounds (right edge 528,
inclusive) through its horizontal room-cut check on 308.
It now keeps a stationary dormant heap in its room while
its pose changes. The regression checks the room, anchor,
health and pose across updates 307, 308 and 312. The live
Windows run also matches the original heap crop
`(478,324,512,357)` on all seven updates from 306 to 312.
The same pass records 2.46 s of mixed PCM across the
late room-25 approach, against 2.42 s on Macintosh.
Effects 27 and 17 still start one update earlier on
Windows. That join needs matched wake timing and step phase.

#### Retry and File Open after the exit plate

Replay the first 1,061 masks of the Windows level-4 tape,
then hold neutral for 2,489 updates. Start at the ordinary
level-4 initializer. Save after update 1047. Both Prince states
are in room 25, X451/Y346, pose 52, with 2/3 and no checkpoint.
The room-22 exit (cell 24) is open at phase 79. The room-24
gate (cell 22) is closed at foreground `0200`. Continuing
neutral lets the skeleton kill the Prince in room 25 on
Windows 1108 and Macintosh 1111. The exit is still open.

Press Space after 1235. The Macintosh starts NIS 20 after 1236
and displays pose 46 in room 1 at 1237. The Windows recorder
counts the tree scene in its updates. Its first pose 46 is
2424. Both are at X289/Y346, with 3/3, no checkpoint,
the room-22 exit closed and the room-24 gate reset to
`0200`. The entrance leaf is at phase 47 for pose 46
and shuts at pose 47 and X292 in both recordings.

Reopen the save after 1280 on Macintosh, with the original
manual answer. Its first restored pose 46 is 1282. Let the
Windows tree finish and load at 3450. Its first restored pose
46 is 3451 and matches the retry and original File Open.
Both resets discard the open exit state from the save. The
Prince and entry-door crop `(220,246,325,347)` matches at
poses 46 and 47 for both resets.

```powershell
.venv/Scripts/python.exe -c "from pathlib import Path; from tools.replay_early_campaign import read_tape; print(*(read_tape(Path('docs/research/early-campaign-tapes/level4-windows.rle'),1061)+[0]*2489),sep=chr(10))" | Set-Content -Encoding ascii "$root/l4-after-plate.txt"
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level4-after-plate" --stage-level 4 --seed 831266149 --tape "$root/l4-after-plate.txt" --retry 4 1235 --save-restore 4 1047 3450
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level4-after-plate" --stage-level 4 --seed 1735059710 --capture 1229 1286 --retry-at 1235 --save-restore 1047 1280 --answer-manual
# Use the same masks as tape.txt in the fresh native guest.
```

Replay the Windows sequence through level 5 from New Game with
one input file per level.

```powershell
$tapes = 'docs/research/early-campaign-tapes'
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-through-level-4" --desert-seed 20 --answer-manual --level-seed 2 1085208394 --level-seed 3 1887409215 --level-seed 4 831266149 --tape "$tapes/level1-windows.rle" --tape "$tapes/level2-windows.rle" --tape "$tapes/level3-route.rle" --tape "$tapes/level4-windows.rle"
```

### Level 5 carpet crash

The [carpet crash trial](early-campaign-tapes/level5-carpet-crash.rle)
starts at the level-5 initializer with 3/3 health. The Windows
recording predates the room-2 wall-spike correction. In it the
Prince enters the carpet room through room 9, takes two careful
steps to X211/Y346 and crouches with the ceiling bars closed. The
carpet stalls and kills him at update 417, with pose 295, SEQS 129
and death method 9. Space at update 470 restores room 1,
X238/Y346, 3/3 health and entrance door phase 79. This branch carries
no checkpoint. Bridge damage and gate state on a checkpoint retry
are exercised separately by `tests.test_level5_retry`.

The first mismatch on the original input tape was update 132.
With Shift held after pose 33 at the room-2 landing, the native
actor draws pose 15 at X16. Previous Windows began careful-step
pose 121 at X18. The same recovery gate now draws the idle in
Windows and is tested from the normal initializer. The new Windows
carpet tape allows one more Shift sample before continuing.
On the original input sequence after the correction, the next
join is update 234 in room 2. Macintosh still shows idle at X158
and Windows enters pose 107 at X161. The Macintosh carpet cannot
be compared from this tape yet. The room-3 CUST
foreground and theme already have targeted evidence in
[Level 5 native rules](level5-native-rules.md#carpet-chamber-audio-2026-10-24).
The paired crash and bridge-checkpoint tapes below cover those
branches from the ordinary initializer.

The historical [Windows room-17 prefix](early-campaign-tapes/level5-room17-windows.rle)
branches from the carpet approach and reaches the western side of
room 17 at update 1135, row 0, X112/Y106, one life. It goes through
rooms 5, 8, 13, 14, 15 and 16. The exit from room 17 is blocked by
its gate at row 0, column 0. Room 17's row-1 column-8 plate opens
it, and an exploratory suffix opens the gate and reaches room 20.
The remaining traversal goes through the bridge in room 10 and
returns to the upper carpet plate. Start the prefix with
`--stage-level 5 --clock-after-keys` to repeat the search timing.

The historical [Windows bridge approach](early-campaign-tapes/level5-bridge-windows.rle)
extends that approach through the room-17 plate and gate, rooms 20
and 25, the climb to room 6 and the upper path through rooms 11, 18
and 12. It reaches room 10 at update 2186, row 1, X455/Y226 with
one life. To use it after the ordinary level-4 exit, append
`--level-seed 5 1 --clock-after-keys 5 --tape "$tapes/level5-bridge-windows.rle"`
to the campaign command. The first 1666 samples already pass all
the way from New Game into room 6 without reloading the level
on commit `1472242`. The current game stops at the room-2
spikes on that tape. The alternate route uses the room-2
pressure plate to avoid the spike ledge.

The Macintosh New Game trial reaches level 5 at native update
3589 and has the same actor coordinates, pose and health through
entry+196. During the room-2 descending jump, Macintosh takes the
wall collision at `2:639a` into GroundBump `4:582a/5868`.
Previous Windows applied the collision sweep at 197 and kept
pose 103 at X367/Y254. The bump now uses that swept position,
backs up ten pixels and displays pose 102 at X357/Y259. The
three paired samples through 199 agree on the actor and differ by
767–772 scenery pixels to his left.

The [wall-spike tape](early-campaign-tapes/level5-wall-spike.rle)
isolates the room-2 fault using the level-5 initializer and
`--clock-after-keys`. At update 200, native Falling and Catch
(`4:37cc`, `4:38b0`) both succeed. Catch's final X387 puts the
actor in pose 80. CheckSpikes and CheckSpikeHit (`5:3c42`,
`5:3af8`) use the collision rectangle from before Catch and the
supporting-foot column 6 read before Catch's final alignment. Both
original and corrected Windows then impale the Prince at X337/Y346,
pose 188, SEQS 54, death method 4. Previous Windows used the caught
pose's rectangle and the column from the final X387 and survived.
The regression replays the bump, the catch and the death in order.

Another run in the port reaches the closed gate before falling. Use the
first 178 masks of the wall-spike tape with the default replay clock, then
`4*4 0*18 2*10 22*3 18*18`. The middle-floor gate stops the Prince at
X381/Y226 for updates 220–222. The level-4 slip drawings cover those
three updates and the first fall pose at 223. He hits the spikes at 226.
The shorter jump above goes directly into SEQS 21 and keeps its usual drawing.

The paired images at 200 and 201 differ by 778 pixels. The
194–209 PCM interval shares one effect start. With the existing
mixed-effects policy, Windows also starts 10034 and 9761 at 200,
and 9778 at 203. Windows starts 9769 at 203 and Macintosh at 206.
This comparison uses captured gameplay with Ambient Effects off.
The [replacement Windows bridge route](early-campaign-tapes/level5-room10-windows.rle)
presses the room-2 plate, bypasses the spike ledge and reaches the floor
of room 3. It continues through rooms 5, 8, 13–17, 20, 25, 6, 11,
18 and 12 to room 10 at update 2253, X494/Y225 in pose 26, with one life.
Its explicit Right at 1615 keeps the room-20 run after the Shift turn.
Use the level-5 initializer with `--clock-after-keys`. The bridge
combat and carpet exit remain open on that tape. The original
loses one life at 194 on the running approach, and the same
first branch dies to a later dart at 252. The paired carpet tape
below uses a different input after the plate.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-wall-spike" --stage-level 5 --clock-after-keys --tape "$tapes/level5-wall-spike.rle" --capture 194 209 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-wall-spike" --stage-level 5 --seed 1735059710 --capture 194 209
# Expand level5-wall-spike.rle to tape.txt in the fresh native guest after compiling.
```

The [paired carpet tape](early-campaign-tapes/level5-carpet-paired.rle)
uses the room-2 plate and a delayed forward jump to enter room 9
at 279 and the carpet chamber at 332, with one life on both
platforms. The same two careful steps approach the carpet. On
update 386, GenCtrl `6:05fe–0618` still sees pose 132, so the
original draws the idle at X206/Y346. Previous Windows already
drew the crouch at X209. The port now admits Down on the next
update.

The original crouch selects SEQS 128 at `8:14b4–14bc`. The
port previously played the first sequence frame in the control
handler and advanced again in the same tick. The corrected
handler selects the sequence for the regular animation phase,
preserving all four pose-296 updates from 390 to 393. Both
platforms draw pose 295 at 394, climb to the closed bars,
enter SEQS 129 at X248/Y39 on 423 and registers method-9
death at 424. The crash selector at `8:1466` now also lets
the frame loop advance the sequence once. Space after 470
restores room 1, X238/Y346 and 3/3 health, with the level's
tree scene before play resumes.

Fifteen paired 512×384 frames from 382–431, including the
carpet going behind the ceiling and the first blood palette
frames, match pixel for pixel. The PCM clips for 382–435
share both music starts and the crash effect on their
corresponding updates. This covers the closed-bars failure.
The same Macintosh input after the normal level-5 arrival from
New Game reaches room 3 at global update 3922 and repeats the
boarding at 3980, the crash at 4014 and the retry after 4060.
For this branch, append the paired input as `tape-05.txt` and
build with `--last-level 5 --retry-at 4060` using the previous
New Game setup.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-carpet" --stage-level 5 --clock-after-keys --tape "$tapes/level5-carpet-paired.rle" --retry 5 470 --capture 382 435 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-carpet" --stage-level 5 --seed 1735059710 --capture 382 435 --retry-at 470
```

### Level 5 open carpet exit and bridge checkpoint

The [complete Windows level-5 tape](early-campaign-tapes/level5-windows.rle)
activates checkpoint 1 in room 16 at update 983 and checkpoint 2 in
room 12 at 2230. It holds the opponent on the room-10 bridge until
the collapse starts at counter 60. The Prince presses the room-10
plate at cell 19, catches the left ledge and climbs out after losing
his sword. The opened gate leads through room 7, past a dart and
up the west shaft to room 4. In room 3 he crosses the upper plate
to open the bars and safely descends to the carpet. At 2701 the
carpet requests the exit at X218/Y-15, pose 295. The NIS 1 story
plays and level 6 admits the Prince in room 27, X167/Y346, pose 15,
with 3/3 health. The same tape works after the ordinary level-4 exit
in the Windows New Game sequence below.

Both Windows tapes now press Right explicitly at updates 1614
and 2260. In room 20 after the standing turn, the press at
1614 keeps the run starting at X355/Y106 in pose 1. In room 10
the previous tape relied on the release-order behavior
identified on the level-3 first-flask branch. In room 10 the
Prince faces left at X453/Y226, pose 33 at 2259. With both
keys released, the corrected callback handling leaves him
standing at X455. The new one-update Right starts the required
turn at 2260, X467/Y226, pose 45. It preserves the following
bridge route and the two recorded restores. The Macintosh
uses its own bridge inputs below.

The [bridge checkpoint trial](early-campaign-tapes/level5-bridge-checkpoint.rle)
saves at update 2280 in room 10, X428/Y226 with one health, slot 2,
an intact bridge and the room-7 gate open. Later the Prince falls
through the bridge. At 2400 the bridge has lost columns 3 through 7
and the gate is open. Space after 2440 and File load after 2460 both
restore slot 2 in room 12, X83/Y226, pose 15, with 3/3 health, all
eight bridge tiles intact and the room-7 gate closed. The separate
room-1 entry door reads phase 0 after retry and 79 after File load.
The original using the Windows approach loses its last life in room
15. The [Macintosh room-20 branch](early-campaign-tapes/level5-room20-macintosh.rle)
retimes the room-15 jump at 886, crosses rooms 16 and 17 and reaches
room 20 at 1637, X481/Y106 with one life. It lands near the edge
of the eastern platform. Running and jumping again at 1644 starts
SEQS 4 at X326, but the actor falls and dies at 1657, method 3.
Three other nearby jump timings and braking at entry also fall.
The [Macintosh bridge tape](early-campaign-tapes/level5-bridge-macintosh.rle)
uses a shorter jump into room 20, lands and asks for a fresh right run
at 1608. The next left jump crosses the central gap while the western
gate is still open. The gate closes behind the Prince as he enters
room 25 at 1671. The route crosses rooms 6, 11, 18 and 12 and reaches
the bridge in room 10 at 2248 with slot 2 active. The guard kills him
at 2633, X249/Y233, method 2. At death the bridge counter is 47,
all planks remain attached, and the room-7 gate is open at phase 237.

Space after 2700 plays NIS 20 and restores room 12 at 2702, X83/Y226,
pose 15, with 3/3 health. The native bridge state is 0, all eight planks
are intact and the room-7 gate is closed. File Save at 2710 and Open
at 2740, followed by the manual prompt, restore that same state. The
separate Windows collapse branch reaches the same checkpoint and gate
state.

The [Macintosh collapse-and-catch tape](early-campaign-tapes/level5-bridge-collapse-macintosh.rle)
opens that original save at update 30, then draws the skeleton onto
the planks while the Prince fences from the west. Down at 147
puts away the sword. Left and Up from 152 turn the Prince west
as the bridge starts collapsing at 156 with counter 60. The skeleton
lands a hit at 159. Left, Up and Shift from 162 let the Prince catch
the west ledge at 168, X168, pose 80 and 2/3 health. Up and Shift
finish the climb at 186, X149/Y230, pose 322. The bridge state is −1,
five planks have fallen, and the gate is open at phase 237.
The replay runs left at 221, enters room 7 at 237, takes one dart
hit at 251 and crosses the gate while it is still open. The next
jump begins at 262. The Prince climbs onto the west shelf at
X49/Y106, then enters room 4 at 317 and room 3 at 365. The
upper plate opens the bars. After the descent, the carpet
triggers NIS 1 at 490. It plays through to the playable level-6
entrance at 491.

The [complete Macintosh level-5 tape](early-campaign-tapes/level5-macintosh.rle)
joins the same controls after saving in the same session. It starts
in room 1, X238/Y346, pose 45, 3/3 health and no checkpoint.
Space after 2700 retries at checkpoint 2. File Save at 2710 and
Open at 2740 both report success in the original file dialog.
After the manual answer, the bridge controls from the short replay
continue at the matching checkpoint state. The original boards the
carpet and requests NIS 1 at 3200. The unskipped scene admits the
Prince to playable level 6 at 3201, room 27, X167/Y346, pose 15
and 3/3 health. This replay selects level 5 through its original
initializer.

The same tape also works after the ordinary level-4 finish in
the original New Game chain. It enters level 5 at global 3589
with the same Prince state and the inherited RNG 558615107.
Put the complete tape in the guest as `tape-05.txt`. Retry after
global 6290, save at 6300 and load at 6330. The game requests
NIS 1 at 6790 and admits playable level 6 at 6791, again in
room 27, X167/Y346, pose 15, with 3/3.

Pair the short Macintosh replay updates 292–320 with Windows
2503–2531, including the column masking the Prince in room 7
and the cut into room 4. Eight sampled frames have the same room,
anchor, pose and health in the first comparison. Replaying with
the approved retouch disabled and comparing the original clipped
actor rectangles removes the floor differences in poses 143
and 145, previously 35 and 34 pixels. The two comparisons also
match through the other climb poses. The remaining scenery
differences include the torch phase outside the actor area.

Just before the room cut, Macintosh 316 and Windows 2527
both show X4/Y106 in pose 8. The previous Windows renderer
paints the Prince one pixel too far right. Turning off the
retouch still leaves 884 differing pixels in the left 64×110
area. Applying the same `ConvertX` (4:33e6–3406) draw
point used in the desert and the ruins eliminates all 884
differences. The correction retains the original actor
position and the cut on the next update. For the bounded
regression, enter room 7's top row at X61, facing left,
and hold Left for eight updates. Its crop ends above the
approved floor pixels.

Both PCM streams start 9813 twice, on the same updates, and 9817
on the room-4 brake. Both also request effect 9779 on that update.
The original effect voice plays 9817 and Windows mixes the two.
On the room cut Windows starts footstep 10046 and the original
alternates from 10047. The original interrupts the footstep for
9813 and suppresses its next two footstep requests. Windows lets
them overlap. Just after the capture, both request gate effect
9772 and bridge-door music 9872 at Mac 323 and Windows 2534.

A separate [Macintosh bridge-to-gate tape](early-campaign-tapes/level5-bridge-to-gate-macintosh.rle)
uses the same initializer and seed. The guard kills the Prince in room
10 at 2287. Ctrl on the keyboard tape triggers the ordinary retry and
the first new update is 2327 in room 12 with 3/3 health. The Prince
jumps left across the intact bridge at 2380, X305/Y223, then puts away
the sword and leaves for room 7 at 2450, X491/Y228 with 2/3.
The jump avoids the dart damage from the running-only branch. At 2480
the Prince is stopped by the gate at X233/Y226, pose 15, with 2/3.
The gate reached phase 237 and closed at 2448 before the room-7
cut. The bridge-room hook itself also shuts an open room-7 gate
when a Prince still carrying his sword reaches column 5 or farther
west in room 7 (`8:020a–0236`). The collapse removes the sword
and makes the gate passage possible.
Two earlier escape attempts replace the suffix from 2389 or 2390
with `5*3 17*20 1*15 0*35`. Both draw the sword again in room 10
and end at X98/Y226–229 with 2/3 and the gate closed. Starting
Down at 2403 with `8*12 1*25 5*3 17*19 1*15 0*30` keeps the
gate open but the guard kills the Prince in room 10 at 2473.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level5" --stage-level 5 --clock-after-keys --tape "$tapes/level5-windows.rle"
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-bridge-checkpoint" --stage-level 5 --clock-after-keys --tape "$tapes/level5-bridge-checkpoint.rle" --retry 5 2440 --save-restore 5 2280 2460 --capture 2280 2461
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level5-room20" --stage-level 5 --seed 1735059710 --capture 1636 1665
# Expand level5-room20-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level5-bridge" --stage-level 5 --seed 1735059710 --capture 2689 2765 --retry-at 2700 --save-restore 2710 2740 --answer-manual
# Expand level5-bridge-macintosh.rle to tape.txt for this observer.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level5-bridge-to-gate" --stage-level 5 --seed 1735059710 --capture 2443 2458
# Expand level5-bridge-to-gate-macintosh.rle to tape.txt for this observer.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level5-resume-bridge" --stage-level 5 --seed 1735059710 --answer-manual --open-at 30 --capture 292 320 --last-level 6
# Use a private copy of the guest disk holding the bridge checkpoint save.
# Expand level5-bridge-collapse-macintosh.rle for the short branch.
# Put eight neutral masks in tape-06.txt for the first playable updates.
# For a close-up of the bridge collapse, run another capture with --capture 145 197.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level5-full" --stage-level 5 --seed 1735059710 --capture 2861 2909 --retry-at 2700 --save-restore 2710 2740 --answer-manual --last-level 6
# Expand level5-macintosh.rle into tape.txt and put eight neutral masks into tape-06.txt.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-new-game-through-level5" --last-level 6 --seed 1735059710 --capture 6795 6806 --retry-at 6290 --save-restore 6300 6330 --answer-manual --story-video
# Use the four earlier New Game tapes, level5-macintosh.rle as tape-05.txt, and the same neutral tape-06.txt.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level5-shaft" --stage-level 5 --clock-after-keys --tape "$tapes/level5-windows.rle" --capture 2499 2531 --audio
```

The shortened observer uses the same original File Open command and
manual dialog. At 32 it reaches slot 2 in room 12 with X83/Y226,
pose 15 and 3/3 health. Use that state to try bridge input runs
without repeating the first 2,700 updates. A full reference replay
still needs the ordinary approach and the correct checkpoint history.

### Level 6 sword pickup

The [Windows sword trial](early-campaign-tapes/level6-sword-windows.rle)
and [Macintosh sword trial](early-campaign-tapes/level6-sword-macintosh.rle)
start at the room-27 level initializer without a sword. They reach
room 17 via the cliff, door and lower corridors. The initial common
input enters room 17 on both systems. It leaves the Macintosh Prince
standing at X140 instead of at the pickup. The alternate Macintosh
suffix waits, turns right and approaches the blade in cautious steps.

On the pickup update, native 963 and Windows 816, both actors have
one life, local X296/Y226, face right, and display pose 229 of SEQS 91.
The inventory changes from no sword to type 2 and the sword stays
sheathed. Five paired frames, from native 960 to 968 and Windows 813
to 821, differ by the same 37 pixels in the health meter. The Prince,
sword sprite and adjacent foreground column agree throughout.

The 20-update recording starting at 952 and 805 shares one music
start in both games. Windows starts footsteps 10046 and 10047 while
approaching, plus a separate 9904 music start at 807. The different
approach and preceding music selection make this a pickup comparison.
To distinguish a sword-room audio error from the approach and music
history, replay a common room-17 entrance and capture the cursor
and bus at every update.

```powershell
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/sword-observer" --stage-level 6 --seed 1735059710 --capture 952 971
# Expand level6-sword-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-sword" --stage-level 6 --seed 1884838136 --tape "$tapes/level6-sword-windows.rle" --capture 805 824 --audio
.venv/Scripts/python.exe -m tools.compare_replay_audio 6 "$root/mac-sword" "$root/windows-sword" "$root/paired-sword" 952 805 20
```

### Level 6 right-hand exit

The [complete Windows level-6 tape](early-campaign-tapes/level6-windows.rle)
takes the sword in room 17 at update 816, defeats the room-4 head,
waits for the loose shelf, then climbs into room 8. The route runs
through rooms 12, 13, 9, 21, 23 and 22 to the stairs in room 16.
It takes the right-hand door, plays the tree scene and admits level 7
in room 4, X265/Y346, pose 45, 3/3, with the alternate entrance door
state. The entrance at room 27 used the level initializer through
the standard gameplay and exit controllers.

The Macintosh reaches room 4 on the Windows tape at 1221 after
taking the sword at X309. The [early ledge release tape](early-campaign-tapes/level6-early-release-macintosh.rle)
branches in room 20 after the usual catch at 126. Shift alone
keeps the Prince hanging, then releasing it at 131 falls clear
of the earlier hit and reaches the floor at 139, X318/Y346.
The hard landing costs one heart. At 173 the Prince rests at
X332/Y346 in pose 15, with 2/3. Releasing at 138 instead reaches
the floor with only one heart. The [longer Macintosh branch](early-campaign-tapes/level6-room4-early-release-macintosh.rle)
uses the two-heart landing, takes the sword and climbs into room 4
at 1318, X99/Y346, pose 141. The Prince parries at 1407 and 1421,
leaving the head with one life while retaining both hearts.
Holding neutral after the second parry leads to fatal attacks
at 1436 and 1449. The checked-in branch presses Ctrl at 1431,
takes the first hit and keeps one heart. Fresh Up at 1447
parries at 1448. The head has zero health and pose 182, and by
1478 it is gone from room 4. The winning run starts with music
9903. A continuation with the same masks starts with 9906 instead.
At 84 the soundtrack has already changed and the gameplay RNG
differs while the Prince still draws the same pose. The head's first
update in room 4 differs at 1319, X200/Y73 versus X204/Y74. The
first Prince pose difference in that fight appears at 1400.
The [room-12 Macintosh tape](early-campaign-tapes/level6-room12-macintosh.rle)
controls the first ambient draw at its original Rnd call
(PlayAmbient 5:50b6). An initial seed of 4 at A5−0x18fc selects
ambient cue 151, resource 9903. The captured gameplay seed
1735059710 is then applied at the first key sample. Check the
first music change before relying on the suffix. In the winning
runs 9903 finishes at 119 and 9920 starts on 119 or 120.
One boot entered gameplay at guest tick 954 and selected 9904
at update 102 despite the same seeds. Its first head update
in room 4 already differed, and it died before the room-12
join. Start again from a fresh guest if that happens. When the
original music sequence aligns, the replay defeats the room-4
head at 1448, enters room 8 at 1657 and room 12 at 1848 with 1/3.
The original reaches room 12 in pose 141 at X48/Y346, matching the Windows actor at
its update 1404. The unchanged later keys take the original
down the shaft again and produce a fatal fall in room 4 at 1979.

The [two-heart room-4 tape](early-campaign-tapes/level6-room4-two-hearts-macintosh.rle)
adds armed backsteps on Right at 1427 and 1432 after the
second parry. From X377/Y346, Up at 1436 gives pose 169.
The parry at 1437 leaves the head with zero health and
pose 182 while the Prince still has 2/3. At 1475 the head
has gone and the Prince is armed at X400/Y346. Use the same
stage seed and first music check as the room-12 tape.

The [room-9 Macintosh tape](early-campaign-tapes/level6-room9-macintosh.rle)
switches to the Windows room-12 suffix immediately after the
paired pose 141. All 191 samples, Macintosh 1848–2038 and
Windows 1404–1594, agree in room, position, pose and health.
At 2038 both finish the short landing in room 9, X396/Y106,
pose 85 and 1/3 with a neutral command. On the next neutral
update the Macintosh stays at X396 in idle pose 15. Windows
previously started a forward run at X399 in pose 1. The original
has RNG 855003615 and Windows has 823564440 at this join. There
is no active opponent. The Windows suffix puts the
next original left turn 54 pixels farther left, leading to a
fatal fall into room 7 at 2080.

The original updates its directional bank from one keyboard
sample (2:5620 and 4:3e84). After its short landing clears
the four directional words at native 2037, pose 84, Right
and Down are still physically held. Both are released for
2038. The original bank remains zero through 2044. The old
Windows event handlers sampled after releasing Down while
Right was still held, and the ensuing Right release left the
pending forward word at −1. That word was dispatched on the
update displaying idle. The corrected Windows landing samples
those releases together and waits until GenCtrl's displayed
pose 15 gate (6:05fe–0618). Neutral stays at X396 in pose 15.
Holding a fresh Right at 1595 and 1596 shows idle, then starts
the run at X399. The corresponding Macintosh updates are
2039 and 2040. Both cases fail the new route regression on
the previous build.

The room-9 capture has identical 512×384 pixels through the
shared landing at 1591–1594. The old forward-run frame changes
390 pixels at 1595. With the correction and both keys released,
all ten selected RGB frames at 1591–1600 match exactly. Both
audio traces start landing effect 9780 at Macintosh 2037 and
Windows 1593. It finishes at Macintosh 2042, about 0.45 s
after onset. The corresponding Windows cue 28 PCM lasts
0.44 s. The original starts ambient music 9906 at 2039
while Windows keeps the previous track across this window.

The [next Macintosh replay](early-campaign-tapes/level6-room16-macintosh.rle)
adds the fresh run from 2039 and another at 2454 when room 22's
turn ends. It crosses the gap and admits room 16 at 2505,
X29/Y346, pose 55 and 1/3, agreeing with the original Windows
tape at 2060. The return jump accepted in Windows starts
later on Macintosh and lands farther west in room 22. The
second crossing in this tape leaves a 68-pixel difference at
the final approach, and the head kills the Prince at 2594.
Six extra Right updates before the last jump bring the second
arrival in room 16 to X24/Y346 in pose 39 at 2582, within five
pixels of the Windows arrival. The original head is still at
X302 at that join. Windows has the head at X200, behind the
route to the stairs. The original kills the Prince at 2596.
The first retreat from room 16 determines what the second
entry must face.

The two door plates are on opposite ends of room 16.
Cell 20 opens the right door in cell 26. Cell 27 opens the
left door in cell 22. From the first room-16 stop at X34,
try seven Right updates, four Shift updates and then hold
Shift+Up. Both games stop at X114/Y346 and jump beside the
still-closed left door. The head interrupts both attempts.
The Macintosh death is at 2531 and Windows at 2087. The
Windows route can reach the far plate by keeping Right+Shift
from 2144. At 2157 the left exit starts opening at phase 1,
two updates before the fatal head strike. The complete left route is
described below. The right staircase is covered by the
[complete Macintosh tape](early-campaign-tapes/level6-macintosh.rle).
Use the ordinary room-27 initializer, gameplay seed 1735059710 and
entry ambient seed 4. The tape keeps two hearts through room 4 and
rejoins the earlier route when it climbs from room 4 into room 8
at 1755. The right-exit approach reaches room 16 at 2603 with
2/3 health. It returns for the running jump on 2680 and takes one
hit at 2694. Fresh Up at 2705, 2719 and 2732 counters the last
three attacks. The head reaches zero life at 2733, pose 182, with
one heart still on the Prince. Pressing the last Up one update
later leaves the head with one life and kills the Prince at 2734.
The successful tape sheathes the sword, steps to the stairs and
starts music 9876 at 2808. The right exit requests level 7 at
2822, X372/Y304, and opens into room 4 at 3037, X265/Y346,
pose 45 and 3/3 health. The Windows campaign arrives in the same
room and actor state.
The complete route also repeats with video capture enabled, entering
playable level 7 one gameplay update earlier with the same actor
state. On the
right stairs, pose 225 at Macintosh 2808 aligns with Windows 2159
at X356/Y320. At poses 217, 219, 222, 224 and 225 the matched
right-stair images differ by 604–996 pixels. The original starts
the eight step effects at 2800, 2804, 2807, 2810, 2813, 2816,
2819 and 2822, and starts the song immediately after pose 224.

The [paired left-stair probe](early-campaign-tapes/level6-left-stair-probe.rle)
starts on room 16's far plate at X425/Y346, facing left in
pose 15 with 3/3 health. It isolates the plate and door from
the head fight. On Windows place the actor with
`scene.jump_to_room(15, 2, 425, 0)` after loading level 6 and
set `scene.peaceful = True`. In the Macintosh level-6 observer,
temporarily give SetKidDefaults room 16, cell 28 and LEVL facing
word 0 at `2:5cf4`. Set X632 at `2:5d6e` and standing SEQS 2
at `2:5e36`. At the latter instruction restore the three LEVL
start words so the original still knows that room 27 is its
entry. Clear the room-16 opponent count at LEVL + 0x20e6 +
16 × 0xc0 and suppress the generation call at `2:6252` only
while level 6 is active. The original controller rejects the
stairs if the temporary start metadata is left at room 16.

Both actors agree from the supplied entry through 158 in room,
position, pose and health. The left door is fully open by
Macintosh 80. Shift+Up starts the climb at 136 and both request
level 7 at 158. The cutscene then admits level 7 in room 32,
X214/Y346, facing left, pose 45, 3/3. The captured playfield
still has scenery differences around the stairs. Both recordings
start the eight footsteps on the same updates from 136 to 158.
The original starts end music 9876 at 144. GenCtrl at
`6:0fea–0ff2` requests it while reading the preceding pose 224.
The old Windows capture starts cue 124, LvRuins, at 158 when
the exit gate begins. Windows now starts the cue at 144
and lets it continue when the level completes. The PCM
trace measures about 18.84 s to the original voice finish
and 18.55 s to the host's tree-scene handoff. The regression
fails at pose 225 on the old build and checks that initiating
the exit gate does not restart the music.

#### Left stairs with the room-16 opponent present

The [Windows left-exit tape](early-campaign-tapes/level6-left-exit-windows.rle)
starts at the ordinary room-27 initializer with seed 1 and the
scheduled guard interval. It draws before the head reaches the
western end of room 16 and wins with one heart. At local update 2117
the head has zero health, pose 182, and the Prince is at X24/Y346
in pose 154. The far plate in cell 27 reaches foreground `2025`
at 2185, opening the left exit at phase 1 while the Prince is at
X393/Y346. He turns at X425, stops on the return at X149/Y346
and lets the door reach phase 79 at 2263. Shift+Up starts the
climb at 2333, then the live audio run enters level 7 at 3753,
room 32, X214/Y346, pose 45 and 3/3 health.

The [Macintosh left-exit tape](early-campaign-tapes/level6-left-exit-macintosh.rle)
also starts at room 27, with the established gameplay seed 1735059710
and first ambient seed 4. It retains the right route's combat through
the third parry. At 2733 record 25 dies and the Prince has one heart.
The branch leaves the right stairs untouched, runs to the far plate
and trips it at 2811 from X406/Y346. The plate reads `2025`
and the left door starts at phase 1. The Prince briefly enters room 7
to the east while braking, turns back through room 16 and stops at
X183/Y346. The door reaches 79 at 2889. He climbs at 2973 and enters
playable level 7 at 3209 in the same room and actor state as Windows.
The opponent is active in both recordings until the Prince defeats it.

The actor's room, X/Y, pose and health agree throughout the 23 aligned
stair updates, beginning at native 2973 and Windows 2333. A second
native run with video capture enters level 7 at 3210 with an identical
512×384 arrival image. All 23 stair playfields are pixel-identical
with Ambient Effects off. The remaining 37 viewport pixels in each
sample belong to the blinking last heart at `(5, 373, 14, 380)`.
DrawKidMeter's phase follows the world tick at `2:5442–546c`.
Both live PCM streams start the end song 9876 on pose 225 and all
eight steps at the same offsets. The step samples alternate in opposite phases.
Original `AnimCharTap 4:30f8–3118` selects 294 or 295 from an
application-wide 16-bit counter. The former port chose the cue
from each actor's own step count. The live Windows runtimes now
share the counter and retain their individual callback counts
for guard control. At the eight stair updates listed above, the
Windows SDL capture now starts 294, 295, 294, 295, 294, 295, 294
and 295. Macintosh starts the corresponding 10046 and 10047 in
that order. The original and Windows paths to the stairs have
different actor histories. Windows still begins ambient 9905
during the approach while the original continues 9898 until the
end song.
For a bounded check of the counter, replay the first 215 inputs
of the Macintosh level-1 tape with seed 1735059710. Read
A5−0x349c before the increment at `4:30f8` and actor type from
A5−0x504e. The reinforcement reads 19 at 211 and the Prince
reads 20 at 212. The earlier guard reads 2 after the two initial
Prince calls. The counter crosses actor and room boundaries.
The early guard's five steps start on original updates
54/58/62/66/70. The Windows live replay with the same masks and
its established seed 1 plays the same alternating resources
10047/10046 one update earlier. The first difference is the
guard's entrance at X−102, pose 187, which Windows reaches at
46 and Macintosh at 47. The gameplay seeds in that pairing
are independent. This comparison preserves the one-frame
offset for the guard instead of adjusting the sound trigger.
The same Windows masks now start 294, 295, 294 and 295 at
144/148/152/156 on the Prince's first four running steps after
the early guard. The former Windows SDL capture started those
four variants in the opposite order. The Windows capture
starts 295 for the Prince at 212, matching the original. It
formerly started 294. Windows starts one more guard cue at
214, so the counters are 23 and 22 at 215.
A second observer follows the ordinary ship voyage with the
level-2 palette-return tape. It reads step word 124 on the final
harbor update and the first beach frame, 911. The first desert
callback at 944 reads 124, then 125 at 948. These callbacks
advance the word without playing a footstep (`4:30f8–3118`).
The world word independently retains 910 across the voyage and
the first beach frame. Log these words at the normal FrameAdv
samples and read the step word again at callback entry. The
observer writes neither word. The harbor checkpoint trial
also verifies Space and File Open. Save at 648 records step
word 82 and world word 649. At death the step word is 122.
It stays 122 when Space restores room 15 at 867 and when
File Open at 885 restores the earlier save at 886. The
world word is then 885. Both words follow the running
application instead of the save slot. Use the existing
checkpoint death suffix with `--retry-at 865 --save-restore
648 885 --answer-manual` and read both words on the restored
frames. In the corresponding Windows drowning branch the
word is 83 at Save after 639, 126 at Retry after 865 and still
126 at Open after 880. The restored Prince is X287, 3/3 in
room 15 after both operations.

A second-New-Game branch restarts from the rooftop. Use the
first 215 masks of the original level-1 tape, then neutral.
Send Command+N after update 215 and Return 30 guest ticks
later. The step word stays at 22 through 216 and reaches 24
at the restarted window, room 4 pose 43, on 217. The two
startup requests are 295 and 294, followed by glass cue 36.
The world word independently stays at 217 on that update.
The probe observes both words without writing them. The
Windows New Game retains its current step count and adds
the two opening callbacks. Rebirth and checkpoint saves
neither reset nor serialize the audio counter. Rehearsal
sessions and frame previews use independent state.

Windows `windows.json` reports `footstep_count` at each
update, including Retry and Open. The default initial count
is zero. Use `--initial-footsteps` for a staged run with a
recorded application history. To hear the opening comparison,
run the shared level-1 mask prefix through `--updates 216
--audio --seed 1`.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level6-left" --stage-level 6 --seed 1 --clock-after-keys --scheduled-guards --tape "$tapes/level6-left-exit-windows.rle" --audio --capture 2329 2367
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level6-left-observer" --stage-level 6 --seed 1735059710 --entry-ambient-seed 4 --capture 2968 3001 --story-video --last-level 6
# Expand level6-left-exit-macintosh.rle to tape.txt in the fresh native guest.
```

In the scheduled Windows New Game command, substitute the left-exit
level-6 tape and use `level7-windows-scheduled.rle` for the room-32
arrival. This campaign enters levels 7, 8 and 9 at global updates
19724, 22421 and 28781. It plays the complete horse scene and reaches
playable level 10 at 32546.

A tape joined at the paired X296/Y226
sword sample enters room 4 at 1335 with X99/Y346, pose 141 and 1/3.
The [Macintosh room-4 tape](early-campaign-tapes/level6-room4-macintosh.rle)
then turns and fights using the Windows suffix. The head begins at
local X200/Y73, pose 150. It reaches the lower floor and kills the
Prince at 1436, X322/Y346, pose 179 and method 6. The original retries
into room 27 with 3/3 at 1545. A fresh Up at 1434 postpones the
fatal bite to 1439. Starting at 1435 still dies at 1436. Release
Up at 1436 and press it again at 1437 to parry at 1438. The head
has one life left and kills the Prince at 1453. A continuation
aimed at that last attack encountered a different approach and died
at 1419 before the new input. Compare the head's RNG history and shelf
updates from 1335 before changing the fight. The later room-16 trial
above completes the Macintosh right exit and enters playable level 7. A direct
run to room 6 from room 3 and three jump timings did not find an open
crossing.

The full Windows New Game command below enters level 5 at global
update 12700, exits on the carpet at 15402, enters playable level 6
at 17146 and takes the right stairs at 19321. At 19543 the ordinary
level-7 entrance places the Prince in room 4 with the entrance door
at phase 79. The input files preserve the state across each exit.
### Ruins entrance stair cover

At the ordinary level-7 entrance, leave the controls neutral for
the first three updates. Use the level-6 right exit to reach room 4
or the left exit to reach room 32. For a shorter room-4 probe,
supply exit word 2 at original `2:5eda` and use the equivalent
Windows initializer. The level-8 room-16 and level-9 room-10
initializers reproduce the same check. Keep Ambient Effects off.

Both engines display poses 45/46/47 with door phases 79/47/0.
At phases 79 and 47 the old Windows render exposes the stairs.
The Macintosh aperture differs by 3,016 and 2,279 RGB pixels
respectively at all four entrances. The original room-4 drawing
trace shows `DrawRuinExitMovable 7:265a–2690` testing the live closing
trob, queuing SHAP 3546 from PIEC 3500:`0x156` and then queuing the
moving leaf and arch. The stair anchor is column times 51 plus 7,
with its bottom 31 pixels above the row baseline. Redraw repeats
the same ordering at phase 47. At phase 0 the native drawer
omits SHAP 3546.

The Windows entrance renderer restores the missing back command
before the leaf in the existing phase frames. The complete viewport
matches the Macintosh at all four entrances before input and in
updates 0 and 1. The native phase-0 frame already agreed. The
regression uses the Macintosh RGB aperture for each of the three
phases and rejects the former rendering at both raised positions.
The original closing sound (9772) starts at update 1. This change
preserves the door phase, actor position and timing.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level6" --stage-level 6 --clock-after-keys --tape "$tapes/level6-windows.rle" --capture 2080 2200
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level6-room4" --stage-level 6 --seed 1735059710 --capture 1333 1440
# Expand level6-room4-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level6-early-release" --stage-level 6 --seed 1735059710 --capture 125 174
# Expand level6-early-release-macintosh.rle or level6-room4-early-release-macintosh.rle to tape.txt.
# For the latter, use --capture 1404 1450.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level6-room12" --stage-level 6 --entry-ambient-seed 4 --seed 1735059710 --capture 1839 1855
# Expand level6-room12-macintosh.rle to tape.txt using a clean guest disk.
# For level6-room9-macintosh.rle, use the same seeds and --capture 2036 2042.
# For level6-room16-macintosh.rle, use the same seeds and --capture 2501 2518.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-to-level7" --desert-seed 20 --answer-manual --level-seed 2 1085208394 --level-seed 3 1887409215 --level-seed 4 831266149 --level-seed 5 1 --level-seed 6 1 --clock-after-keys 5 --clock-after-keys 6 --tape "$tapes/level1-windows.rle" --tape "$tapes/level2-windows.rle" --tape "$tapes/level3-route.rle" --tape "$tapes/level4-windows.rle" --tape "$tapes/level5-windows.rle" --tape "$tapes/level6-windows.rle"
```

### Ruins corridor movement and early combat

These are entrance-based probes. The packaged Windows tapes use the
normal level initializer, then supply the recorded seed before the
first played update. The original guest is staged at the same entrance
and supplies gameplay seed 1735059710. `--level-seed LEVEL SEED` can
apply a captured seed after a campaign handoff. The recorder also
includes the visible ruins opponents and sword state in each update.

The first common-input fork for the level-6 sword trial was at
update 90 in room 1 after the room-3 running jump. Both actors at
X31/Y346 entered that update from pose 14. The native actor drew
pose 7 before the brake while Windows had already switched to
pose 53. `GenCtrl` at `6:11e4` reads the displayed pose 7 before
selecting the brake. The port now displays it at 90 and begins the
brake at 91. The next difference is a jump at 99, with native
X68/pose 16 and Windows X64/pose 67.

The [level-7 Windows corridor tape](early-campaign-tapes/level7-room22-windows.rle)
reaches room 22 with X13/Y226 and 1/3 life at 273. Both traces
hold Shift+Up after a forward jump in room 30. At 166 the
original draws pose 15 at X212/Y106 after pose 33. At 167 it
starts pose 67. The previous Windows controller drew pose 67
at 166. The seed-1 Windows run diverges in the room-30 head's motion
at 136. From the same X404/Y193 at 135, the original moves left
by four pixels while Windows moves right by four. Windows
seed 1180522138 restores the original gameplay RNG 434158733
at the first head update. In that run the head coordinates and
poses match through the approach, including the change to row 2.
The Prince also agrees through 216, including the fall at 173
and a fatal head strike at 203, method 6, X254/Y346. The
remaining reentry difference after this sample is from the
retry controls. This comparison required no enemy-code change.

The [extended Windows tape](early-campaign-tapes/level7-room12-windows.rle)
clears the room-22 head and goes through the upper gate, room 11
and room 17. It ends alive in room 12 at update 558, X94/Y346,
with one life. Use `--clock-after-keys`. The original trial with
these inputs dies in room 30. The Windows next crossing must get
from the gate to the opposite platform above room 10.

Replay the right stair exit from the level-6 initializer with
`--stage-level 6 --seed 1735059710 --entry-ambient-seed 4 --capture 2796 2825 --story-video`
and `level6-macintosh.rle` expanded to `tape.txt`.

### Level 7 gap, climb and lower entrance

A separate [supplied room-12 gap trial](early-campaign-tapes/level7-room12-gap.rle)
starts the Prince at X60/Y346 facing right in pose 15, with 3/3 health
and gate cell 21 at phase 237 without a closing timer. In the native
observer request level 7, supply room 12 and cell 21 after the special
entry chooser at `2:5d10`, facing word -1 in LEVL, X267 at `2:5d6e`
and standing SEQS 2 at `2:5e36`. Set the low byte of the gate's
first tile word at `2:6100`. In the Windows hidden scene load level 7,
set `scene.game.caverns.plates.foreground[11, 21] = 237` and call
`scene.jump_to_room(11, 2, 60, 1)` before the tape.

The jump advances from X127/pose 34 at 20 to X149/pose 35 at 21.
At 22 both display pose 102 at X175/Y351 and drop to room 10. Death
is at 32, X210/Y346 and method 3. The actor samples match from 17
through the fall. The selected images differ by up to 1,845 pixels
around the gate and scenery in room 12, and match exactly at 29 in
room 10. The unsuccessful jump is reproducible on both systems.

On the original, Move advances vertical speed from 54 to 60 on update
30. Falling `6:00ae–00d2` sees the new speed, requests scream 9760
through `5:4b5a` and leaves the Prince's velocity at 60. Windows
previously checked the incoming speed and played the scream at 31.
Windows now checks after Move. The capture from 16–38 has four shared
effect starts, including the scream at 30, and no mismatched starts.
Both stop the scream at impact at 32. The audio regression starts an
ordinary room-10 fall at velocity 54 and checks the first queued cue.

The [paired catch tape](early-campaign-tapes/level7-room12-catch.rle)
uses the same observer and gate phase with X25/Y346 instead of X60.
It brings the Prince to X284 in running-jump pose 43 at update 24.
Holding Right+Shift through 29 catches the opposite platform from
room 10, X336/Y106 and pose 80. Hold Shift+Up from 30. The Windows
comparison uses seed 468103357, the native value at 30. The pursuing
head agrees on position and pose at the selected frames before the
old Windows bite.

Catch `4:392e–3936` sets the timer to 12. PlayerCtrl `4:3cc8–3cce`
decrements it starting at pose 80. GenCtrl `6:18f2–1902` tests the
result before drawing the next pose. At 41 the original draws the
first climb pose 135, while the previous Windows build drew an extra
hang pose 92 and was fatally bitten at 47. The corrected Windows
build climbs at 41 and returns to room 12 at 47, X355/Y346, pose 141
and 3/3 health, matching the original. The regression uses the real
head and input controller and fails on the previous pose at 41.

Selected RGB frames in room 10 at 30, 31, 34, 40–42 and 45–46 are
identical. At 29 the difference is 261 health-meter pixels. At 47
and 48 the difference is 11 and 14 pixels beside the Prince on the
floor line. The room-12 gate and scenery differences remain before
the cut. Three effect starts agree in the 16–48 PCM comparison.
Both games change music at 30 and 47. The original starts resources
9924 and 9917, and Windows starts 9923 and 9915. The music selection
needs comparison with the same preceding Sound Manager state.

The same pose-80 timer governs the room-5 drop into room 9. To reproduce
that branch, apply the supplied-start observer above to room 5, cell 26,
facing left, X330/Y346, and leave the gate state at its original value.
Use seed 1 and pose 15 at entry. The shared input
`24*9 16*7 20*2 16*27` catches in room 9 at 5. Both games start
the climb at 17 and return upstairs at 23. The head is at X146 on
the last update before the cut. In the native control take Up two
samples later with `24*9 16*9 20*2 16*25`. The Prince now
climbs at 18 and cuts at 24. The head has reached X170 before
the cut. The Windows slab regression uses this later input to put
the offscreen head at X194, under the column-3 slab. It still checks
that the actual impact kills the head while the Prince stays in room 5.
The timer change covers these top-row Ruins catches and the existing
Temple behavior. The lower-row Ruins catches need their own paired trial.

The [complete Windows lower-entrance tape](early-campaign-tapes/level7-windows.rle)
uses the ordinary level initializer through room 32, seed 1 and
`--clock-after-keys`. It catches the gap at 590 and climbs back to room
12. It jumps past both serpents in room 3, crawls under the blade and
enters room 29 at 907, X16/Y106, pose 250. It turns left at the edge,
holds Shift+Up and climbs backward into room 2 at 969, X99/Y346,
pose 141 and 1/3 health. It clears the head, climbs the left shelves
through room 16 and parries the head in room 28. It crosses the top of
room 20 and descends through rooms 27, 26, 14 and 13. At local
2138 the Prince is standing at X86/Y106 in room 8. The route takes
the western descent from the Macintosh checkpoint tape, reaches
the plate and crawls back under the blade. It takes the stairs
from the west end at 2605. The tree scene admits level 8 at 4015,
room 16, X265/Y226 and 3/3 health. Appending the level-8 and level-9
tapes enters level 9 at global 9524 and playable level 10 at 13289,
room 22, X223/Y346 and 3/3, after the complete horse scene.

The [Windows checkpoint-2 branch](early-campaign-tapes/level7-checkpoint2-windows.rle)
preserves the former room-8 approach for reproducing the fatal
catch at 2156. The [post-plate branch](early-campaign-tapes/level7-checkpoint2-post-plate-windows.rle)
instead activates checkpoint 2 at 907 and saves from room 2 at
973, X99/Y346 and 1/3, then follows the western descent. It steps
onto the room-8 plate and runs back into the blade at 2470,
X180/Y226, pose 267 and method 5. At that point the room-21 door
at cell 18 is fully open at phase 79. Space after 2510 and File
load at 2530 both restore room 3, X12/Y106, pose 15, checkpoint 2,
3/3, plate unpressed and door phase 0.

The [Macintosh lower-entrance tape](early-campaign-tapes/level7-room22-macintosh.rle)
uses the original initializer and seed 1475608308. Holding Shift+Up
from the room-30 ledge continues the climb at 240 and reaches the
upper floor at 246, X455/Y226. Right enters room 22 at 284, X6/Y226,
pose 8 and 1/3 health. The neutral approach is fatal at 314, method 6.
A separate trial draws with Ctrl at 297 and taps Up at 309. The
Prince parries at 310, pose 161. The [winning branch](early-campaign-tapes/level7-room22-parries-macintosh.rle)
uses fresh Up at 309, 324, 339 and 353 for the four hits at 310,
325, 340 and 354. Each parry takes one of the head's four health
points. At 354 the Prince is at X33/Y226, pose 161 and 1/3. By 380
the head has disappeared and the Prince is alive at X8/Y226,
pose 171. Moving the last tap one update either way results in a
fatal bite at 355. Pressing Ctrl immediately after the second parry
advances the Prince by 23 pixels and exposes him to a third strike.

The [Macintosh route to room 3](early-campaign-tapes/level7-room3-macintosh.rle)
sheathes after the fight, climbs out of room 22 and continues through
rooms 11 and 17. At the room-11 jump the actors agree from the first
takeoff through pose 33 at X180/Y106 (Macintosh 481, former Windows
477), with no active opponents. Both hold Shift. At 482 the
original draws pose 15, X178/Y106, before entering pose 121 at
483. Windows advanced directly to pose 121 at 478. At the end of
the cautious step the Prince is at X220/Y106, pose 132, SEQS 42.
The original draws pose 15 at 495 before starting the held Shift+Up
jump at 496. The old port used pose 67 immediately after 132. The
same delay is visible for SEQS 40 in room 30. GenCtrl
`6:05fe–0618` tests the displayed standing pose before AnimChar.
With the two earlier room-30 rests, the corrected Windows route
shows the room-11 rests at 480 and 493, and starts the next actions
at 481 and 494, respectively. The focused real-input regression
checks all four rests. The input tapes hold the recorded modifier
through the extra updates.

Both routes climb from room 11 into room 17 at X251/Y346. The
Macintosh catches from room 12 into room 10 at 592, X336/Y106,
pose 80, and returns to room 12 at 610, X355/Y346, pose 141,
matching the short supplied-start trial. The native route goes
through room 6 and enters room 3 at 836, X20/Y106 and 1/3 health.
Checkpoint 2 activates on 837. The first jump starts two updates
earlier relative to entry than the Windows tape and the serpent
kills the Prince at 852, X298/Y106, pose 179 and method 7.
The [Macintosh room-29 branch](early-campaign-tapes/level7-room29-macintosh.rle)
runs two extra updates before jumping at X64. It clears the two
room-3 serpents, crawls under the blade and enters room 29 at 911,
X16/Y106, pose 250 and 1/3. Its pose 15 after crawling is shown
at 924, where the Windows passage has already begun the run.
Using the unadjusted later inputs puts the Prince at X68 instead of
the stair approach at X117. The next comparison needs an aligned
running start and catch to room 2. A retimed attempt diverged
earlier in room 30. The original guest first differed at 131 in
the gameplay RNG while the actor still agreed. Song 9901 finished
at update 131 before the successful branch spawned the room-30 head.
In the failed branch the same actor update ran eight guest ticks
earlier, while that cue was still playing.

The [room-2 continuation](early-campaign-tapes/level7-room2-macintosh.rle)
adds two neutral updates after 107 and holds Right longer after
room 29's post-crawl idle. At 976 the Prince climbs back into room 2,
X99/Y346, pose 141 and 1/3, matching the Windows anchor. The head
comes down from the upper floor while the Prince turns and draws.
A late Up gave a fatal bite at 1010. The recorded branch presses
Up at 1008 and parries at 1009, when the head drops from six lives
to five. The next attack kills the Prince at 1024, X69/Y346,
pose 179 and method 6.

The [Macintosh checkpoint-2 branch](early-campaign-tapes/level7-checkpoint2-macintosh.rle)
saves at 839 in room 3, X38/Y106 and 1/3, and reproduces the first
serpent death at 852. Space after 920 plays the retry scene. At
922 the Prince is back in room 3, X12/Y106, pose 15 and 3/3.
Move right from 944. A second serpent hit kills at 955. The corpse
is at X94 by 965. File Open at 965 takes the manual answer and
returns to X12/Y106, pose 15, with 3/3 on the first new gameplay
update at 967. Both restorations retain slot 2. This Macintosh
branch has yet to visit the exit plate before save.

A [short Macintosh checkpoint replay](early-campaign-tapes/level7-checkpoint2-crawl-macintosh.rle)
opens that save at update 30, answers the manual prompt and restores
room 3 with 3/3 health. It runs from 33, jumps at 43 and crouches at
55. It passes both serpents and crawls below the blade, reaching
room 29 at 113 with all three hearts. The Prince rests at X66/Y106
at 150. A cautious step and a standing hop bring him to X120/Y106
at 184. Turn left at 185 and hold Up and Shift from 195. The Prince
enters room 2 in pose 141 at 216, X99/Y346 with all three hearts.
The turn, draw and fresh Up at 248 reproduce the first
parry at 249 and leave the head with five lives. With no counter
after the first parry, two bites at 264 and 266 leave the Prince
with one heart and the next bite at 279 is fatal. Fresh Up at
262 or 263 also fails from that position.

The checked-in branch takes the aligned Windows controls after
the first parry. Ctrl at Macintosh 250 and Windows 1004 advances
the Prince into counter pose 162 at X88. The next two parries
land at 262 and 276, and timed sword attacks clear the remaining
health at 289, 302 and 316. The Prince keeps all three hearts,
sheathes and climbs to the middle shelf in room 2. At 401 he stands
at X61/Y226, pose 15, with the head gone.

The [room-28 follow-through](early-campaign-tapes/level7-room28-macintosh.rle)
continues with the Windows controls from update 1148. Both climb
through room 16 and enter room 28 at Macintosh 504 and Windows 1251,
X493/Y226, pose 5. The Prince and the newly spawned head match
through Mac 522 and Windows 1269. The next Ctrl was the first
actor difference. The original finishes the crouch recovery in
pose 15 at X414. The former Windows build drew pose 207 at X420
in the same update. Original GenCtrl (6:05fe–0618, 0c90–0cba)
tests the displayed pose before entering the draw handler. A
level-7 native probe uses the real controller with the live
unarmed actor fields supplied. It allows Ctrl at pose 15
and 50–52 in modes 0–2, and leaves Ctrl unconsumed at 118–119.
Mode 5 admits no draw. The action and target calls are recorded
at their entry addresses. The probe supplies their bodies and
does not advance the animation. The paired in-game tapes cover
those boundaries in the room.

Windows now shows idle at 1270. A tap at 1270 leaves the sword
sheathed, and holding Ctrl also at 1271 draws pose 207 at X420 on
that update. Macintosh behaves the same at 523 and 524. The
five frames from Mac 520–524 agree outside the life icons. The Prince's drawing rectangle also agrees
through 529. Both traces dispatch the sword cue 9766 on the draw
update. The original effect voice finishes it at 527, about
0.29 s after the start. The Windows PCM cue has a duration of
0.266 s. At Mac 525 and Windows 1272 the head begins to separate
after the draw, which changes the spacing for the next parry.

On Windows the lower and alternate tapes hold Ctrl for two updates
at 1270–1271 and 1881–1882 respectively, and the checkpoint branch
uses the same two updates as the lower route. All three keep the
remainder of their timing. Both Windows campaign routes still reach
playable level 10 and the checkpoint branch reaches the exit plate
and repeats both restores.

The [Macintosh room-28 duel tape](early-campaign-tapes/level7-room28-duel-macintosh.rle)
starts from the same original checkpoint save. It keeps both
draw updates and steps back at 539, 553 and 567. The parries
at 543, 557 and 571 each take one health while the Prince stays
at 3/3. A direct Ctrl attack at 581 takes the remaining health
at 584, pose 182. At 606 the head is gone and the Prince is
standing armed at X488/Y226. The Windows suffix after the west
shelf brings him to room 20 in the original at 753 with all
three hearts. The straight approach enters room 14 at 888 and
dies to the serpent at 891. The original serpent is at X447
on the approach, versus X396 in the Windows passage.
Moving the running jump up to 881 or 882 gets over the bite
and falls past the ledge, down through rooms 13 and 12 into
room 10. The [room-14 aerial tape](early-campaign-tapes/level7-room14-aerial-macintosh.rle)
starts the jump at 890, X476/Y226, gets over the bite and reaches
X203/Y349 at 906. Windows reaches X155/Y349 at 1920 and
catches the ledge. The original misses the edge and dies
in room 13 at 911. Starting the jump one update later
returns to the fatal bite at 891.

The [Macintosh room-14 serpent tape](early-campaign-tapes/level7-room14-serpent-macintosh.rle)
draws from idle in room 20 at 873 and advances in short armed
steps. At 915 the Prince is at X480/Y226 and the serpent is
at X445, beginning its attack. Ctrl at 916 reaches low-strike
pose 244 at 918 and takes all three of the serpent's hearts
at 919. The Prince keeps 3/3. At 930 the serpent has pose 288
and is inactive. This route creates room for a later takeoff.

#### Room 8 blade catch and cut

The [Macintosh room-8 approach tape](early-campaign-tapes/level7-room8-macintosh.rle)
sheathes at 940 and takes off at 970, X428/Y226 in pose 34.
It catches at 988 from room 13 and climbs back into room 14
at 1006 in pose 141, X98/Y346, 3/3. Windows 1940 matches
the position and pose. The same suffix holds neutral when
the climb finishes. Macintosh displays idle on 1017 and 1018,
while Windows starts a vertical jump on 1952, the update
paired with Macintosh 1018. Fresh Up at 1018 supplies the
original jump and the rest of the route reaches room 8 alive.
The blade trips when the Prince catches its ledge at 1221,
and hits at 1223 in pose 267, method 5. The corresponding
Windows catch survives into the climb.

The first split is the trap admission on the catch, one update
before the first visible blade movement. At original 1221 and
Windows 2154, both have X234/Y226 in pose 80 and hold Right+Shift.
The original has 3/3 health and Windows has 1/3 on these routes.
Both are alive at the trigger.
The original cached supporting column is 3 and it sets cell 13
to `0020`. Windows recalculates the foot at X238, column 4,
selects ordinary tile 1 and leaves the trap idle. `Catch 4:38d2`
loads the pose and its supporting column before `4:3922–392a`
adjusts X. The original `5:5806–5816` trigger reads that cached
column. Supply the pre-alignment column 3 only to the Windows
trigger at this catch. The trial then dies at 2156, method 5
and pose 267, on the same held Shift update as the original.
The first death position is still X230 on Windows and X240 on
Macintosh. An original guest capture shows that this position
difference precedes death animation. At `5:57bc` on 1223,
the original has already selected release sequence 11 and
pose 81 at X240. Windows still has hanging pose 90 at X230.
`5:596e–5972` changes the original to pose 267 at the same X.
The trial on Windows supplies the column to the trigger only.
It leaves the renderer, collision body and controls alone.

The five playfields at 1216–1220 are pixel-identical before
the catch. Both Windows runs differ by 56 pixels at 1221,
below the ledge. At 1222 the baseline differs in 280 pixels
and supplying the column reduces that to the same 56 pixels.
The native audio trace requests effects 26 and 9 at the catch,
277 on the blade start and 278 on impact. The original starts
debris 9778 and neither blade cue starts while it plays in
this window.

At original 1223, `GenCtrl 6:196a–1990` finds empty space above
column 4, where the loose tile has fallen. It releases the
Prince with Shift still held. Windows previously applied that
support test only in the Temple. The live Windows tile at 2156
is also empty. The port now applies the support test in the
ruins and passes the pre-alignment column to the blade trigger
on the catch update. The regression checks the actual input tape
through both cut poses and previously failed on 2156 and 2157.
Windows now draws X240 and X239 in cut poses 267 and 268 there.
Through the fourth cut pose, the only 56 differing playfield
pixels are still beneath the ledge. Starting at original 1227
there are another 52 near the cut body.

The first residue covers `(205,230,212,240)` in viewport
coordinates. It begins when the slab from column 3 lands.
Both games write the rubble flag 0x20 in cell 13. On the
original, `5:2f26 → 5:33fa` marks `(153,209,244,241)` on the
back-buffer path. The live draw trace clips the cell-14
piece (SHAP 3518) to the row at Y240, while the front redraw
for that cell ends at Y206. Windows rebuilds the room from
the new static slot. Enable `POP2_PALACE_FOREGROUND_TRACE=1`
for the same bounded guest replay to see both clips. In a
Windows layer comparison, the impact's new background
under the preceding foreground matches all 56 Macintosh
pixels at 1221. At 1227 the second slab lands on cell
14. The original writes foreground 0x0040 in the ruins
branch `5:2e56–2e92` and marks `(204,209,295,241)`.
Windows' rubble record is kind 14, foreground 3. The
existing normal-room export contains that same 3. The same
layer substitution matches only 20 of the 56 pixels in the
second impact's comparison crop. A bounded native drawer
comparison supplies the two foreground words to the same
room record. With 0x0040 the room emits one additional
back command, SHAP 3514 at X206, bottom Y245. This probe
supplies the room state and excludes the dirty draw loop
and final raster. Finishing the redraw needs the correct
rubble word and the per-cell impact clip, with the old
scenery carried into the frame. The blade activation, fatal
cut and actor positions already agree.

The live A/V comparison takes 14 samples beginning at Macintosh
1216 and Windows 2149 before the prone-rise retiming, with 1.18 s
of guest PCM and 1.15–1.17 s
of Windows PCM. Both start debris 9778 at the catch. Windows
also starts catch 9761, blade 10029 and impact 10030 on the
updates where the original requests them. The original's single
effect voice suppresses them during the first debris sample.

The original calls for cue 26 on both impacts
(`MakeRubble 5:2c36–2f2c`). At 1227 the second request
restarts 9778 while its 0.954 s sample is still playing.
`SetCueSnd 5:530a` admits that restart for mode 2, priority
8 in the imported cue table. The previous mixed Windows
capture started cue 26 at 2154 and dropped its second
request at 2160. The mixed playback now restarts the one
debris voice across updates. Simultaneous hits still share
one request. The regression checks that the repeated impact
starts and an overlapping cue continues. The new SDL capture
starts 9778 at 2154 and 2160, matching both Macintosh impacts.
The current checkpoint tape places those two starts at 2155
and 2161. Replay it below with Ambient Effects off.

Footfalls 10046 and 10047 start at the same offset in
opposite variants in these independently staged runs. Starting
the staged runs with matching application step counts is
necessary to compare the variants. The earlier capture includes
ambient song 9918 on the blade update, while the repeat with
the same input tape has no start there. The original does
not request that song during this window. Align the preceding
mixer busy state before comparing the ambient timing.

The complete Windows tapes now start the shared west descent
from X86/Y106 in pose 15. Use Macintosh input 1206 onward after
Windows local 2074 or 2684 in the scheduled lower and alternate
routes. For the unscheduled routes the equivalent entry sample
is 2138 or 2749. The original catch route remains available as
the death branch. Both replacements reach playable level 10.

The [Macintosh checkpoint-to-exit tape](early-campaign-tapes/level7-checkpoint2-to-exit-macintosh.rle)
takes a different approach from X86/Y106 at 1205. It lowers
to the west side of the blade and reaches room 21 with 3/3.
It turns and crawls back east beneath the blade into room 8.
At 1449, X353/Y226, the plate's foreground changes from
0x001d to 0x201d and music 10049 starts. The Prince crawls
back west with all three hearts and starts climbing at
1650. The adjacent room-21 staircase admits level 8 at 1886
after the tree scene. The playable state agrees with Windows,
room 16, X265/Y226, pose 45, 3/3. This replay starts by loading
the genuine checkpoint-2 save.

The [complete lower-entrance Macintosh tape](early-campaign-tapes/level7-lower-macintosh.rle)
starts at the original room-32 initializer. It saves at 839,
dies, retries after 920 and reopens its own save at 965. At
967 the player is at room 3, X12/Y106, pose 15, with 3/3.
The remaining route starts with Right at 968, paired with 33
in the short checkpoint tape. The gameplay RNG differs between
the two loads. All three hearts survive both duels, the room-14
ledge, the crawl past the room-8 blade and the exit. The
ordinary tape admits level 8 at 2821 in the paired playable
state.

The [post-plate Macintosh retry tape](early-campaign-tapes/level7-plate-retry-macintosh.rle)
repeats the ordinary save and open at 839 and 965. It
presses the room-8 plate at 2384, then runs west into the
blade at 2466, X179/Y226, pose 267 and method 5. The
room-21 door is fully open at phase 79. Space after 2600
restores room 3, X12/Y106, pose 15, checkpoint 2 and
3/3 at 2602. The door returns to phase 0 and the plate's
foreground to 0x001d.

For the post-plate File trial, use the same tape and issue a
second Command+S after 2444. At 2445 the original Save dialog
opens with the Prince still in room 8, X360/Y226, pose 15, with
3/3 health. The plate word is 0x201d and the room-21 door is
at phase 61. In the Save dialog type `a` over the selected name
and press Return. The original reports success in `GetSaveGameLocation`
at `2:0e62`. The guest disk then contains the new `SAVE`/`PRNc`
file `Prince2/a` with a 14,182-byte data fork and no resource fork.
The earlier `Prince2/Level 7` remains available as a control.

Command+O after 2620 in the same guest, and a fresh Open with both
files present, stopped before the standard dialog. For an isolated
File Open, copy the new save's data fork byte-for-byte into the
existing 14,182-byte `Prince2/Level 7` data fork on a private copy
of the known working checkpoint-2 guest. The selected filename
and Finder metadata stay the same as the verified control. Boot
that copy for level 7 with `--open-at 30 --answer-manual`, using
neutral input. The original Open returns success at 31. Once the
manual prompt is accepted, update 32 is room 3, X12/Y106,
pose 15, checkpoint 2 and 3/3 health. The door is at phase 0 and
the plate foreground is 0x001d. The Windows File load and retry
above restore the same gameplay state. The original checkpoint-2
file on an unchanged third boot gives the same control result.

Use the ordinary initializers to replay both lower entrances.
The second Windows command samples guard updates at the interval
carried by the scheduled callback. Its tapes reach
playable level 10 at update 13224, room 22, X223/Y346, pose 15
and 3/3 health. The level-9 inputs are shared by both runs.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level7-to-level10" --stage-level 7 --seed 1 --level-seed 8 1180522138 --level-seed 9 1 --clock-after-keys --tape "$tapes/level7-windows.rle" --tape "$tapes/level8-windows.rle" --tape "$tapes/level9-windows.rle"
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level7-scheduled-to-level10" --stage-level 7 --seed 1 --level-seed 8 1180522138 --level-seed 9 1 --clock-after-keys --scheduled-guards --tape "$tapes/level7-windows-scheduled.rle" --tape "$tapes/level8-windows-scheduled.rle" --tape "$tapes/level9-windows.rle"
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level7-post-plate" --stage-level 7 --seed 1 --clock-after-keys --tape "$tapes/level7-checkpoint2-post-plate-windows.rle" --save-restore 7 974 2532 --retry 7 2512 --capture 2468 2477
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level7-caught-scythe" --stage-level 7 --seed 1 --clock-after-keys --tape "$tapes/level7-checkpoint2-windows.rle" --updates 2171 --capture 2150 2163 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level7-room22" --stage-level 7 --seed 1475608308 --capture 231 286
# Expand level7-room22-macintosh.rle, level7-room22-parries-macintosh.rle, level7-room3-macintosh.rle, level7-room29-macintosh.rle or level7-room2-macintosh.rle to tape.txt.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level7-checkpoint2" --stage-level 7 --seed 1475608308 --capture 836 860 --retry-at 920 --save-restore 839 965 --answer-manual
# Expand level7-checkpoint2-macintosh.rle to tape.txt in the fresh native guest.
# level7-lower-macintosh.rle continues the same save trial through playable level 8.
# For level7-plate-retry-macintosh.rle, also send Space after 2600.
# In the observer, extend retrySent to count two presses at 920 and 2600.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level7-checkpoint2-crawl" --stage-level 7 --seed 1475608308 --capture 40 62 --open-at 30 --answer-manual
# Copy the private guest disk holding the checkpoint-2 save and use level7-checkpoint2-crawl-macintosh.rle.
# Use level7-room28-macintosh.rle with --capture 517 547 for the one-update tap.
# Hold Ctrl at 524 as well for the paired draw, or use level7-room28-duel-macintosh.rle through the fight.
# Use level7-room14-aerial-macintosh.rle with the same save and --capture 887 911 for the jump.
# Use level7-room14-serpent-macintosh.rle with the same save and --capture 911 930 for the low strike.
# Use level7-room8-macintosh.rle with the same save and --capture 1218 1223 at the blade.
# Use level7-checkpoint2-to-exit-macintosh.rle with the same save and --capture 1445 1455 for the plate.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level7-room28-draw" --stage-level 7 --seed 1 --clock-after-keys --tape "$tapes/level7-windows.rle" --updates 1294 --capture 1266 1280 --audio
```

The [alternate room-10 tape](early-campaign-tapes/level7-alternate-room10-windows.rle)
starts from the ordinary room-4 arrival, climbs into room 1, lowers
from its platform and crawls through to room 10. Append it to the
Windows New Game command above using `--level-seed 7 1`,
`--clock-after-keys 7` and `--tape "$tapes/level7-alternate-room10-windows.rle"`.
The short run ends after 19,886 updates in room 10, row 2,
X416/Y346, pose 15, with 3/3 health. Straight, cautious and crawling
approaches from here take a fatal second hit from the head below.
The [complete alternate-entrance tape](early-campaign-tapes/level7-alternate-windows.rle)
draws at 351 as the Prince recovers from the descent, defeats that head at 432 and
approaches room 17 from the lower floors of room 11. It catches
the gap at 1201, climbs at 1213 and rejoins the lower tape's
position at 1230, X343/Y346, pose 15 and 1/3 health. The later
fights also work with the alternate entrance's carried RNG.
In New Game, the alternate tape starts at global 19545, takes
the stairs at 22762, and enters levels 8, 9 and 10 at 22984,
29345 and 33110. The level-10 arrival is room 22, X223/Y346,
pose 15 and 3/3 health.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-new-game-to-level10" --desert-seed 20 --answer-manual --level-seed 2 1085208394 --level-seed 3 1884838136 --level-seed 4 831266149 --level-seed 5 1 --level-seed 6 1 --level-seed 7 1 --level-seed 8 1180522138 --level-seed 9 1 --clock-after-keys 5 --clock-after-keys 6 --clock-after-keys 7 --clock-after-keys 8 --clock-after-keys 9 --tape "$tapes/level1-windows.rle" --tape "$tapes/level2-windows.rle" --tape "$tapes/level3-route.rle" --tape "$tapes/level4-windows.rle" --tape "$tapes/level5-windows.rle" --tape "$tapes/level6-windows.rle" --tape "$tapes/level7-alternate-windows.rle" --tape "$tapes/level8-windows.rle" --tape "$tapes/level9-windows.rle"
```

The Ruins timer retime also has a complete New Game route. Add
`--scheduled-guards` to that command and use
`level6-windows-scheduled.rle`, `level7-alternate-windows-scheduled.rle`
and `level8-windows-scheduled.rle` for their respective levels.
Keep the other masks and seeds. In level 6 the room-4 duel uses
Right at 1044, Up at 1047 and Ctrl at 1060. The head dies at 1063,
and the adjusted jump rejoins the tape at X80/Y346 in pose 85.
In level 7, six fresh Ctrl presses from update 1608 defeat the
room-2 head at 1677, with one heart remaining. The alternate route
joins the lower tape in room 28 before the sword draw.
The current tape enters levels 7, 8 and 9 at global updates
19545, 22919 and 29279. The unskipped horse scene ends in playable
level 10 at 33044, native room 22, X223/Y346, pose 15, with 3/3 health.
The route from level 6's left stairs with the lower level-7
tape reaches the same playable position at global 32613.

The [continuous left-exit branch](#left-stairs-with-the-room-16-opponent-present)
uses the far plate to supply level 7's lower entrance from New Game.

The [level-8 Windows corridor tape](early-campaign-tapes/level8-room12-windows.rle)
reached room 12 with X461/Y226 and 2/3 life at 339 before the
head-transfer correction. The current build reaches the room and
is bitten on the last recorded update. At 48
both hold Shift+Up after hard landing pose 119 in room 13.
Macintosh draws pose 15 at X380/Y346, then pose 67 at 49.
Windows previously took the jump at 48. The shared input
now agrees on that transition. A second comparison uses the full
level-8 tape from the ordinary initializer. At 83 both controllers
show pose 119 at X329/Y106 in room 4 with 3/3 health. Left+Up at
84 makes the original draw pose 15, with the jump starting at 85.
The prior Windows build drew pose 16 at X325 on 84. On the same
tape from room 20, both hold Left at 387–389. The original draws
pose 15 at X321/Y346 on 388 and starts running at 389, one update
after the previous Windows build. The difference is in the input
read at `6:05fe–0618`, before the next pose is drawn. Both Windows
command paths now wait for the displayed idle. The regression
also checks the resulting room-22 arrival at 411, X499/Y346,
pose 11 and 2/3 life.

For the room-4 capture, stage Macintosh level 8 with gameplay seed
1264413954 and `--entry-ambient-seed 3`. Use Windows seed
1180522138 with `--clock-after-keys`. There is no enemy or RNG
change across the compared input. Full-viewport RGB agrees at
77, 82–87 and 92 with Ambient Effects off. The paired PCM window
76–92 carries continuous music with no new cue starts or stops.
The longer chamber tape adds one Left update at 461 before the
room-22 jump, and releases Shift when the vision begins. The
level-9 Windows tape adds one Left update before the first
room-8 sword draw to retain its duel and horse route.

The room-30 and room-13 corrections use the same displayed-pose
rule at `6:05fe–0618`. The focused regression replays the
three initializers and checks both sides of each corrected join.

```powershell
# Set $level to 7 or 8 and $tape to that level's corridor tape.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-corridor" --stage-level $level --seed 1 --tape $tape
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/corridor-observer" --stage-level $level --seed 1735059710 --capture 40 280
# Expand the same corridor tape to tape.txt in the fresh native guest.
```

### Level 8 rolling gate and checkpoint

The [checkpoint tape](early-campaign-tapes/level8-checkpoint.rle)
continues the room-2 running jump. Both actors enter room 12 at 330,
X494/Y226, pose 36, 2/3. The next jump takes them past the loose
floor and gate and activates checkpoint 2 at 337. At 358 they
enter room 20 in pose 14 at X498/Y226, still with 2/3.

Windows seed 356842194 rejoins the Macintosh RNG at update 329,
1964764202, with the head at X146/Y193, pose 166 on both.
On the next update `6:4582–4606` admits the living type-8 head
as its X becomes 122 and `6:3304–33a0` moves its active record to
room 12. The previous Windows code handled it as a side-room
record and snapped it to a resting pose 150 at X608/Y193.
`6:2db4–2df4` restores the carried current sequence and cursor and
plays a frame on room entry. Windows now reloads that frame and
clears flight velocity before the next update. At 330 the head is
at X632/Y193, pose 165, on both; at 331 it is X629, pose 165,
and at 332 it is X621, pose 166. The second pursuit cut to room 20
at 358 carries the same head, which the previous Windows run lost.
The ordinary side-room path and five-opponent capacity check remain
in use.

Both Prince traces agree through 363, when the head hits him at
X425/Y226, pose 172 and 1/3. Both deaths are on update 365,
method 6, pose 179 and X407/Y226. The source of the earlier
Windows serpent death was the absent pursuing head. The head's
later bite pose and vertical alignment still vary with the two
RNG streams and timing at entry. Windows seed 1672412134 matches a later Macintosh capture of the
same approach at 329, with RNG 2083386742 and identical actor
state. Both native runs produce the same two cuts and death.
In both comparisons the RNG diverges again before the second cut. The focused replay verifies both transfers and the
changed death against the previous Windows output.

The corrected images at 330, 332, 334, 337, 339 and 350 match
pixel for pixel, including the gate, loose floors and the head where
it crosses the column. The difference is 50 pixels at 358 and 412
at 362. The 329–368 PCM pair has six common effect starts and
eight updates with differences. The original continues song 9925
from 303. Windows now also has no new song start in the interval.
Windows adds footsteps and head cues in the mixed-effects policy;
the original starts 9886 at 362 and the bite effect 9885 at 365.
The remaining cue and neck-overlay differences need an aligned
native draw and Sound Manager trace at the bite.

Space after update 470 restarts both at checkpoint 2, native
room 12, X287/Y226, facing left, pose 15, with 3/3 life. The
Macintosh plays NIS 20 after 471. Windows also selects the tree
scene. Reopening the Windows save from 347 at 520 gives the
same checkpoint. The original File dialogs save after retry
at 474, reopen at 506 and accept the manual prompt. Its first
restored update is 508, with the same room, position and health.
The gate in room 12 cell 15 stays at phase 200 on both. The
Windows retry and load also restore the loose floors at cells
16 and 17 from the fallen phase 3 to the intact baseline.
The corresponding native foreground words return to zero.
The restored native head resumes its room-entry record at X629/Y193,
pose 165. Windows has a resting head at X506/Y193, pose 150.
Follow the native record saved at the checkpoint to distinguish capture
from reload before changing the save or retry rules. The full route
below approaches the throne from the ordinary initializer and
continues after reopening its own throne save.
The [Macintosh checkpoint sprint](early-campaign-tapes/level8-room20-macintosh.rle)
moves left on the first update after retry and enters room 20 in
running-jump pose 42 at 495 with all three lives. The pursuing
head follows from room 12. The Prince drops to the lower floor
and is hit at 515, then the serpent ends the attempt at 534 in
room 20. A fresh jump at 501 keeps the Prince ahead of the pursuer, but this
time the serpent kills at 522, X133/Y346. Starting the same jump one
update later delays the fatal attack by one update. The Windows
east-side drop makes a safer first landing, X333/Y346 and 3/3 at 510.
In that aligned Macintosh branch, the head catches up from room 12
and takes two hearts at 515 and 517. The Prince raises his sword in pose 169
at 530 and dies at 534. The next attempt needs to keep the pursuing
head away during recovery or to subdue it in room 12. Opening the
existing room-12 save directly after the staged entrance stopped
after File Open at 30, before the file dialog returned. The earlier
File Save and Open sequence at 474 and 506 is the verified restore.
Use the Macintosh observer below with `--retry-at 470` and omit the File commands.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level8-checkpoint" --stage-level 8 --seed 356842194 --clock-after-keys --tape "$tapes/level8-checkpoint.rle" --retry 8 470 --save-restore 8 347 520 --capture 329 370 --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level8-checkpoint" --stage-level 8 --seed 1735059710 --capture 329 370 --retry-at 470 --save-restore 474 506 --answer-manual
```

### Level 8 vision, sword, and ordinary exit on Windows

The [room-11 side tape](early-campaign-tapes/level8-room11-windows.rle)
uses the level initializer and seed 1180522138. The first head stays
in room 2. The Prince goes through rooms 12, 20 and 22, enters room
11 at 484 with 2/3 health and climbs to its upper platform. The last
parry and counter kill the head at 611, while the Prince's retreat
falls back to the lower floor. The
[complete Windows tape](early-campaign-tapes/level8-windows.rle)
uses a different finish to the fight and holds the upper platform.
The Prince enters room 9 at 675, jumps past the opening beneath the
entrance and crouches for the sword. The vision starts at 747, ends
unskipped at 4506 and restores 3/3 health. The sword is still on the
floor after wake. A held Shift picks it up in pose 229 at 4517,
activating checkpoint 1 and loading the father's sword.

The return passes room 1 at 4574 and room 24 at 4817. The Prince
fights through the heads, enters room 23 and depresses the floor
plate. He sheaths before taking the left stairs. The exit is requested
at 5285 with 2/3 health. The Windows campaign from the lower level-7
entrance loads level 9 at global 9456, room 10, X316/Y226, pose 45,
3/3 life and sword type 1. The level-9 tape plays the full horse
transition and reaches playable level 10 at global 13221, room 22,
X223/Y346, pose 15 and 3/3.

In the [throne retry branch](early-campaign-tapes/level8-throne-checkpoint-windows.rle)
Windows saves after the sword at 4547 and takes a fatal head hit in
room 1 at 4612. Space after 4721 and File load after 4731 return to
room 9, X267/Y346, pose 15 and 3/3, checkpoint 1. Both keep the
vision complete, the picked-up sword in inventory and the room-23
exit closed until its plate is pressed. The Macintosh ordinary
level-8 route with this input and seed falls into room 6 and dies
at 363, before reaching room 11. The same tape with native seeds
17196836, 1642269561 or 2018530460 also changes the head behavior.
In all three attempts the Prince enters room 12 at 330 in pose 173,
X495/Y227 and 1/3, then falls and retries. The first 410 masks of
the complete tape reproduce these branches. The
[Macintosh room-12 retry tape](early-campaign-tapes/level8-room12-retry-macintosh.rle)
starts with music 9893, presses Ctrl after the death in room 20 and
turns east after checkpoint 2 restores all three hearts at 381.
One armed backstep allows a parry on the room-12 head at 414,
taking it from 4 to 3 health. A direct attack from X291/Y226 at
423 fails to reach it, and the next lunge is fatal at 429. Compare
the head in room 2 and approach the gate with the original health
and attack history.

A separate pair uses the complete Windows tape with seed
1180522138. The first Prince difference is at 84, when the
original displays pose 15 at X329/Y106 in room 4 while Windows
starts pose 16 at X325. The ambient RNG has already separated
at that point. The actor rejoins through room 3. At 329 the
original head wounds the Prince at the room-2 boundary, before
the fatal fall into room 6. The head and the RNG must be aligned
at that boundary before attributing the wound to the port.
After a checkpoint-2 retry, a later running jump at 503 reaches
room 20's lower floor at 510 with all three hearts, but the
head and serpents prevent the westward crossing. Stopping on
the eastern upper floor instead leaves the head behind the
Prince and ends in a fatal attack at 521.

The room-2 head first changes direction at 292, from identical
X353/Y313 and pose 150 at the previous update. Native moves
left and up to X351/Y305. The Windows head moves right to
X357/Y313. Native RNG becomes 760108459 and Windows
1903876672. The [Macintosh room-22 tape](early-campaign-tapes/level8-room22-macintosh.rle)
loads level 8 with gameplay seed 1264413954 and first ambient
seed 3. Check that the first music is 9896. In the successful
trace the RNG histories agree at 283–295, and the head matches
through its last attack opportunity in room 2. The original
keeps 2/3 through the gate and crosses both room-20 serpents.
It reaches room 22 at 411, X499/Y346, pose 11. The native
head there stays at X149/Y193 on its first active update at 412.
Windows descends to X147/Y201 on its paired update 411.
The original head later catches the Prince at 464 and 466.

The [room-11 Macintosh probe](early-campaign-tapes/level8-room11-macintosh.rle)
uses the same ordinary initializer and seeds, then supplies
RNG 948886004 at `2:6100` after update 411 in room 22.
This isolates the first decision of head record 12. Both
programs advance the supplied seed twice to 356842194
and execute the initial descent. One additional Left update
before the room-22 jump puts the takeoff at X322 and brings
the original into room 11 at 484, X475/Y226, pose 55, 2/3.
Windows 483 has the same state. The original remains on the
middle floor if it repeats the Windows Shift+Left+Up timing
from X390.

The [room-11 upper-floor probe](early-campaign-tapes/level8-room11-upper-macintosh.rle)
also supplies RNG 1180522138 at `2:6100` after update 291
in room 2. This repeats the matched head drift through entry
to room 22 when prior music timing varies. From 504 it uses
stationary Shift+Up to reach the upper floor at 525,
X355/Y106, pose 141 and 2/3. It draws at 537. The head
still has all six hearts and lunges at 547, then knocks
the Prince down with zero health at 549. The early alternate fights still lose the upper platform.
The extended [Macintosh throne-approach probe](early-campaign-tapes/level8-throne-approach-macintosh.rle)
retains the two supplied intermediate RNG values above. Parry with
Up at 544, 559, 573, 586, 598 and 612. Follow each successful
parry with a fresh Ctrl on the next update. A short forward step
at 583 avoids the earlier bad spacing. The sixth parry reduces
the head to zero health at 613 and the Prince retains 2/3. After
sheathing and running west, the Prince climbs into room 9 at
705, X49/Y346, pose 141 and 2/3. Right+Up then clears the opening
before the sword. Hold Shift from 762. The Prince reaches the vision
pose at 775 and the original plays NIS 6 unskipped. The captured PCM
starts music 31020 and all six voice clips from the paired vision
probe. Music 31020 lasts about 58.8 seconds in the guest recording.
Gameplay resumes at 776 with 3/3 health. The sword is still on the
floor. Held Shift takes it at 784, X309/Y347, pose 229, activating
checkpoint 1. Appending the Windows return inputs from local 4549
reaches native room 1 at 857, X498/Y347, with all three hearts.
The first run ends when head record 22 hits at 881 and 883 before
the sword draw; death follows at 896. Retry restores the throne at
X267/Y346 with the father's sword and 3/3.

The original File trial uses the throne-approach tape through
update 790, then 240 neutral samples. Build the observer with
`--stage-level 8 --seed 1264413954 --entry-ambient-seed 3
--gameplay-seed-at 8 291 2 1180522138
--gameplay-seed-at 8 411 22 948886004
--save-restore 791 930 --answer-manual --capture 783 790`. The two
supplied RNG values are logged with their level, update and room.
An independent build with these flags repeats the unskipped vision,
sword pickup and both File dialogs. Save
returns success at 792 and Open returns success at 931. The first
restored update is 932, room 9, X267/Y346, pose 15, checkpoint 1,
father's sword and 3/3. Windows restores the same checkpoint and
health on its separate retry and File branch. A clean boot of the
original save also restores this state at update 32 with
`--open-at 30 --answer-manual`.

The [single-seed Macintosh approach](early-campaign-tapes/level8-throne-single-seed-macintosh.rle)
starts using the ordinary level-8 initializer, gameplay seed 1196577179
and entry music seed 3. It has no writes to either RNG during play.
There are 18 extra neutral samples before the turn at original 138.
This keeps the second ambient cue's finish during the room-4
approach and gives the room-2 and room-22 heads the successful decisions.
The Prince reaches room 11 at 502, parries on the upper floor and
starts the unskipped vision at 793. At 794 the vision returns 3/3
health. Shift collects the father's sword at 802. An independent
run with three additional neutral samples gets the same result
three updates later. The recording without the added wait needed a
host timing stall and proved sensitive to the first ambient finish.

To create the throne save on a clean private disk, start this tape
in the observer with `--stage-level 8 --seed 1196577179
--entry-ambient-seed 3 --last-level 9 --capture 801 808
--save-restore 809 948 --answer-manual`. Append neutral samples after
the approach through at least update 950. Save returns success at
810. Open at 948 restores room 9, X267/Y346, pose 15, checkpoint 1
with the father's sword and 3/3 at 950. Keep this game's disk as
a private checkpoint. For the same-application splice, keep the
neutral masks through update 949 and append the exit tape below
starting at its zero-based input 32. The splice reaches room 23 and
kills the pursuing head at 1395, then dies to active record 23 at
1419. Starting with that same kill, hold Down for three updates
from 1396 and then Left. The Prince gets through the first charge,
takes a hit at 1418 and dies at 1430, X293/Y346. Adding Up to Left
for updates 1412–1414 and then releasing both starts a running jump
at 1413. It loses one heart at 1418 and the last at 1427, X252/Y346.
Starting Left+Up from the earlier idle at 1402 makes the Prince turn
into pose 45 at X418 before the leap. That branch loses its first
heart at 1418 and dies at 1430, X282/Y346.
For a branch before the first wound, keep the same-application splice
and add Up to the held Left on 1371–1377. The running jump starts
at X81, pose 34. It crosses into room 23 at 1377 in pose 40,
X458/Y340, with all three hearts. It lands near X345, too far west
to repeat the previous sword draw and plate approach. With the
same Left continuation, the first wound moves to 1386 and the
Prince dies at 1392. This gives a room-23 arrival with three
hearts for a separate landing and fight trial.
Keeping the same inputs through 1377, release Left on 1378–1381,
hold Ctrl on 1382–1385 and tap it again at 1388, 1390 and 1396.
The Prince starts braking at 1383, X355/Y346, pose 53, and keeps
3/3 through 1385. He loses the first heart during the brake at
1386, in pose 102, and dies at 1398. In both tapes, the original
room-23 bank has dormant record 23 at X212 and a moving record
20 on the right. On the walking approach, Ctrl at 1392 kills
record 20 at 1395 before record 23 takes the last two hearts.
The branch still needs a surviving approach to the stairs while
tracking record 23 through the sheathe and jump. The clean
application starts from the same throne state with different
room-23 head history.

The normal walking approach also permits an armed follow-up.
Use the same-application splice through the first kill at 1395.
Keep neutral through 1411, then tap Ctrl on 1412, 1414, 1420 and
1426. The first attack starts in pose 151 and takes record 23
from six hearts to four at 1415. The Prince keeps two hearts through
1429 at X452/Y346. The second strike starts while the head is still
126 pixels away and passes without contact. Record 23 takes the
last two hearts at 1430 and 1432. This gives a reproducible fight
to continue by delaying the second attack.

With the same tape through 1412, keep neutral except for Ctrl
at 1425 and 1438. Record 23 loses its third and fourth hearts
at 1428 and its last two at 1441. The Prince still has 2/3 at
X452/Y346. Holding the armed position through 1463 allows a
different head to take the first remaining heart at 1464.
The last falls at 1478. Another branch holds Down on 1442–1454
and Left on 1455–1475. It sheathes from 1442, reaches X425
on 1460 and loses its last two hearts to the descending
record 15 at 1464 and 1477. Record 15 still has six hearts
after the final blow, and the door is fully open.

A branch to fight record 15 instead taps Ctrl at 1455, 1468
and 1481. Two guest launches diverged before those inputs.
They had no opening music 9896 on sample −1 and started 9892
at 1. The successful approach starts 9896 before the first
key, finishes it at 123 and keeps the supplied gameplay seed
until then. The two retries advance that seed at 1, and the
Prince first loses the matching state at 347 in room 2. At
809 he is still in room 4, so neither attempt tests the second
fight from the throne save. Confirm the opening music and
the throne checkpoint before repeating those inputs.

#### Paired return from the throne save

Replay the [same-application exit
tape](early-campaign-tapes/level8-throne-same-app-exit-macintosh.rle)
from the ordinary room-16 initializer. Windows with gameplay
seed 1196577179, the post-key clock and scheduled guards
formerly started a cautious step at update 179 in room 4.
Both actors had X366/Y346 and pose 52 at 178 with Right
held. The original shows idle at 179 and first draws pose
121 at 180. Supplying the original seed 1835776945 after 178
leaves this difference intact in the old port. A native
GenCtrl probe with pose 52, animation mode 5 and SEQS 47
clears Forward at `6:0576–059c` and issues no request. The
probe supplies the input and action endpoints and excludes
full animation and scheduling. Windows now displays the
terminal idle for the simple held horizontal input. The
regression checks the preceding bump, idle and cautious step.

Following the entire native approach on Windows still takes
a fatal hit before the throne. To compare the return, use a
real Windows checkpoint from the [throne retry
tape](early-campaign-tapes/level8-throne-checkpoint-windows.rle).
Keep its first 4,551 masks, then append the Macintosh tape
from update 950 inclusive. Stage level 8 with seed 1180522138,
use the post-key clock, save after 4547 and open after 4550.
Both saves restore room 9, X267/Y346, pose 15, checkpoint 1,
the father's sword and 3/3 health. Supply gameplay RNG
1774992284 after Windows update 4551, when the restored
actor still has that state. Windows samples in this splice
are 3,601 higher than the original.

The three head poses and health values agree on the room-1
entry at native 974 and through the first attack. The
first mode difference after the second hit is native 1061
(Windows 4662), while both still show pose 170. The original
keeps the surviving head in attack mode and displays the
recoil from SEQS 153. Windows formerly counted the two
heads already removed by SEQS opcode −17. That gave it
three records and an extra RNG draw, and the survivor took
the flee branch. Original `7:1454 → 7:161c` reads the
current room bank, which has one record at that point. The
port now counts records still in the room. A dying head
still in the bank can count until its removal. The new
regression checks both the lone survivor and the retained
dying record.

For the bounded fight, also supply Windows gameplay RNG
18354043 after 4661 in room 1, X411/Y346, pose 153, to align
the earlier ambient draw. At native 1065 both then show
the head at X279/Y309 in pose 166, with 2 HP. The old port
showed X273/Y313, pose 175, in flight SEQS 159. The corrected
Prince keeps 3/3 through 1129, when the previous port died
to the returning head, and reaches room 24 at 1208. The
first later head difference is at 1081, during the Prince's
sheathe pose 233. Macintosh advances the defeated head to
pose 189 that update and Windows holds pose 188. This
needs the two opponent passes traced around the sheathe
at the same clock interval.

The room-1 repeat adds capture `1055 1092` to the native
observer and records Windows 4656–4693. The Prince and head
crop `(150,250,460,360)` is pixel-identical at the attack,
recoil and death poses checked through 1080. At 1061 the
stone column covers the middle of the blade and the
Prince's upper body while the head remains visible on
the other side. The left edge
has a separate difference within `(1,345,6,360)`. The head's
one-update delay first appears in the crop at 1081. The
crop agrees again at 1092.

The Windows PCM capture starts its SDL recorder on the
first update after File Open. A continuous PCM attempt
rejected Save at update 4547. Use the same input splice
with unpaced setup through the restore for this short
audio comparison. Four effect starts match within
the captured interval. The mixed Windows bus also starts
9763 at 1061 and 1074, and 9882 at 1074. The Windows music
requests 9899 at 1074 and starts 9889 at 1083. The guest
starts 9889 at 1092. Aligning the history before the audio
capture is still needed for a music timing comparison.

The unaltered room-24 suffix first wounds Windows at 1250
while the original still has 3/3. Supplying RNG 471811957
after Windows update 4809, at the room-24 cut in pose 76,
moves the wound to original 1283. Supplying 1233936575
moves it to 1300. With the post-key interval alone, both
branches die in room 24. In the latter branch the first
head difference is 1223, one update after the draw.

Use the interval from the preceding scheduled callback
after the Windows File restore. The approach to the save
keeps its existing post-key interval. For the bounded
recorder, set `scene.scheduled_animation_interval` during
`advance_animation` to the prior update's
`current_animation_interval_ms() / 1000` from update 4551
onward. Keep the RNG probes above and the room-24 seed
1233936575. This aligns the head ticks at the room-1
sheathe at 1081 and the room-24 draw at 1223. The first
head mismatch now occurs on the second sheathe at 1318.
An additional forced guard tick aligns the bodies that
update. The carried head still differs at the room cut.

With that guard tick and gameplay RNG 689580154 supplied after
Windows 4919, both Princes and heads agree through native
1373. On 1374 (Windows 4975) the head is at X63/Y313 in
pose 165, SEQS 141 with the selection cleared, both velocities
zero and two life points. Both controllers select the swoop
at `7:0728–073a`. On Macintosh, the ordinary GenCtrl follows
HeadCtrl in the same opponent pass. SwordCtrl reads the human
Prince's alert 3 and distance −31 at `6:2248–2256`.
`DoStrike 6:2638–267a` replaces the pending swoop with the
turn, SEQS 156, before AnimChar draws a frame. The original
ends 1374 at X66/Y313. The former port missed that second
decision and drew the first swoop frame at X63/Y318. The
correction covers the type-8 head's swoop after the hover
clears its selected sequence. The type-7 head on the level-6
right approach has a separate input and pursuit history.

On 1377 the head now matches X50/Y318, pose 160. On 1378
both head banks have four records and the carried head
matches X512/Y315, pose 167. The bite lands before the cut
and leaves both Princes at X494/Y346 in pose 172, with 2/3.
The former port carried the head to X566/Y325 in pose 165
and landed the first bite five updates later. On the corrected
cut, InitOpps advances SEQS 150 and clears the neck-attachment
flag. Windows also discards its cached neck point from the
room left. With that point retained the port hid 119 pixels of
the biting head at the right edge. All seven 512×384 viewports
from the cut through 1384 match with Ambient Effects off.
The existing five-actor capacity guard remains in use.

Both recordings request the bite on 1378 (cue 133, resource
9885). The guest starts it five ticks after starting that
gameplay update. Windows issues the mixer start on the same
update as the request. The room-23 plate requests 294 and 27
on 1376 in both. Macintosh starts only 9779, while the
Windows mixed bus starts both. The guest also requests gate
cue 17 from 1377 and starts 9769 twice, on 1377 and again on
1384 after the bite finishes. The Windows capture starts 17
on the `mechanism` bus at 4978 (native 1377) and sustains it
through the bite. This path bypasses `engine.add_sound`.
The matching exit cell 22 advances from 0 to 1 with the first
request and continues one pixel per update in both games.
The short capture verifies when the mechanism starts.
Playback during the bite follows the port's split-effects
policy. The music history before File Open remains separate.

The bite arms the Prince. On 1382 the original selects
SEQS 127 as soon as the hurt sequence displays mode-1 pose
156. The former port still lacked a ruins target in this
recovery step and displayed pose 157. Windows uses the
nearest active ruins opponent and its alert while recovering
from SEQS 94. The Prince and all four heads now match through
1387. Keep Left down from that pose. The turn SEQS 127 has
linked to SEQS 245 and displays its ready pose 171. At 1388,
the original can enter DoRetreat (`6:1d6e–1dca`) and switch
to SEQS 57. The former port continued SEQS 245 while waiting
for guard SEQS 227, drawing pose 160 at X454 rather than X453.
The next step was nine pixels instead of sixteen. Windows now
ends the recovery lock at the ruins turn's ready pose and
admits the retreat there. Both draw pose 160 at X453, then pose
157 at X437 on 1389. The Prince and the four heads stay aligned
through 1397, including the death of the carried head at 1395.
At 1398 the original turns toward a different head while
the former port continued pose 157. Both still had 2/3 and
RNG 439340690. A second original replay instruments SwordCtrl
and CheckStab. Slot 2 was the carried head. At 1398 the
original loads slot 0, whose head is at X347 in pose 166, and
selects SEQS 127 (SwordCtrl `6:2174–2258 → 6:2770`). Windows
now considers the next living ruins opponent at the verified
armed poses 156 and 213 while the defeated head remains in
the room. The turn draws pose 177 at X441 on both platforms.

On 1401 the second head reaches X452 and bite pose 167 before
TestStrike. Macintosh sets the Prince's pending wound at
`6:5a36`. CheckStab still visits the dead head in slot 2,
with mode 10 and pose 188. Its pass clears the Prince's
pending wound at `6:50ec–50fa`. The old Windows strike logic
filtered out the dead head and took a heart. A sword kill
now retains the head's wound mode through SEQS 154. The
pending Prince wound clears while that record remains, and
can apply after the record leaves. Both Princes stay at
2/3 through 1408 with the same positions and turn poses.
On 1401 the live Macintosh draw moves the attached head
to X456 after contact testing. The Windows state recorder
still reports X452. The later head positions diverge and the
paired Windows fight still dies. Trace the order of the neck
attachment draws and the upper head's opponent pass before
retiming that specific fight.

A live viewport repeat compares 1384–1414 against Windows
4985–5015. Updates 1384–1394 and 1398–1400 agree pixel for
pixel across the full 512×384 viewport. Together with
1378–1383, twenty viewports match between the cut and the
second turn. The dying head and the right meter differ on
1395–1397. At 1401 the difference is forty pixels around
the attached head at (451,268,457,282), with the rest of the
viewport identical. Use the same input splice, save, and
RNG samples with Ambient Effects disabled.

The second guest run initially drew an extra ambient RNG
value before the approach. At the end of update 1, use the
recorded gameplay seed 1196577179 if the extra draw left
1835776945 with the original entry pose. All saves, controls
and the return after File Open still use the real game
controllers. The supplied seed repairs the staged input
history before comparing the combat registers.

The [scheduled Windows route](early-campaign-tapes/level8-windows-scheduled.rle)
starts from the ordinary level entrance and uses a different
fight. A one-update Shift+Left command at 5037 turns the Prince
back toward the advancing head after his recovery. Updates
5043–5045 now hold Up for an earlier block. With those
commands, both Windows New Game routes still reach playable
level 10 at the same updates.

The two short regressions supply the aligned room-24 starting
state and room-23 recovery state. They check the original four
turn and swoop samples, immediate injury at the cut, transferred
head pose and RNG, the first pose of the Prince's turn and
retreat admission at pose 171.

```powershell
.venv/Scripts/python.exe -m unittest -q tests.test_ruins_ai.RuinsControllerTests.test_room24_head_turns_before_its_first_swoop_and_bites_at_the_cut tests.test_ruins_ai.RuinsControllerTests.test_room23_bite_recovery_turns_to_the_head_at_the_first_armed_pose
```

#### From Save and Open in the same Macintosh application

The [same-application exit tape](early-campaign-tapes/level8-throne-same-app-exit-macintosh.rle)
starts at the ordinary room-16 initializer. It plays the vision,
collects the father's sword, saves after 809, and uses File Open
after 948. Check for the restored Prince in room 9, X267/Y346,
3/3, checkpoint 1 at 950. The winning run starts 9896 before
the first key and 9892 at 123 or 124. If the opening song is
absent and 9892 starts at 1, restart the clean guest.

The faster return enters room 23 at 1378, X494/Y346 with
two hearts. The plate has started the door. Ctrl at 1392,
1412, 1425 and 1438 defeats records 20 and 23 by 1441.
Ctrl at 1456, 1470 and 1484 defeats descending record 15
at 1487. A first branch sheathed immediately after that kill
and died at 1512. The last head, record 11, still had all
eight hearts. Keep the sword out and tap Ctrl at 1509,
1523, 1537 and 1551. This defeats record 11 at 1554 and
leaves the Prince with 2/3. The door is fully open at phase 79.

Hold Down from 1560 to 1570, Left from 1571 to 1595 and
wait through 1603. The stop reaches X207/Y346. Holding
Up from 1604 begins SEQS 70 on pose 217. Stopping three
updates earlier leaves the Prince at X251 and Up jumps in
place. On the recorded run, resource 9876 starts as pose
225 appears at 1612. The exit requests level 9 at 1626,
plays NIS 20 after the end song, and enters room 10 at
1841 with X316/Y226, pose 45 and 3/3. With the maintained
observer, two fresh guests reproduce the same 83 complete
viewport images at 1548–1630 and the same audio starts
through the last kill and staircase. The two runs reach
the identical level-9 gameplay seed 1406123373. This trial uses
the normal level-9 arrival and neutral follow-up. The clean-open
route below supplies the established tape to the horse and level 10.
In both captures, effect 9884 starts with the last hit at
1554 and the end song starts about 4.98 s later in the guest
PCM. The RGB SHA-256 for the 512×384 viewport at 1612 is
`5bad3c7861ac6883b96d8436320844e2cb8afc11343bb1dee1c6052c8bedcb55`.

Appending that clean-open level-9 tape to the same-application
run reaches the lower room-8 approach, then loses the first
heart at level-9 entry+633. Both Princes are at X421/Y346.
The clean-open version is still in pose 171 with 3/3, while
the same-application version is in pose 172 with 2/3.
The two runs enter level 9 with the same actor and different
gameplay seeds, 1964764202 and 1406123373. On this second seed,
the first displayed actor and all 624 subsequent Prince states up
to the branch agree in two further same-application trials. Both
start music 9904 just before the entry image. The first later
difference in the random stream occurs at local 167 around the
change to music 9896. The streams rejoin before the lower duel.

For short defense trials, keep the same-application tape through
the level-9 entry and use the clean-open level-9 inputs through
local 625, counting the entry image as 0. Release Up at 626 and
press it again for a single update at 632 or 633. At 632 the
earlier press displays pose 169 at X420, but the next sample still
shows the first hit. The later press coincides with that hit. Both
trials lose their remaining hearts at 635 and 637. A third trial
uses the upper-return tape and avoids the lower duel. It catches
the upper room-8 ledge at local 1399, X423/Y226 with 3/3, and
dies to the upper head at 1416 during the climb. The two
established routes into playable level 10 remain reproducible.

A follow-up prevents the first hit and kills the lower head with
all three hearts intact. Keep the clean-open inputs through 624,
clear 625–743 and hold Ctrl for three samples starting at 628,
641, 655 and 669. Use Up at 634–635. On the genuine continuation
the strikes take record 22 to six, four, two and zero health at
631, 644, 658 and 672, respectively. A second continuation uses
642 and 668 for the second and fourth strikes and kills it at 671.
Record 14 descends from the upper ledge and is still at six health
when it kills the Prince. Further Ctrl presses every 14 updates from
683 or 682 leave it alive at the deaths at 714 and 710. For quick
iteration, the staged level-9 initializer reaches the same opening
song and entry seed with `--entry-ambient-seed 269685049
--seed 1406123373`. Check the first hit and the head's descent again
in the continuous replay because the ambient updates can drift by
one or more key samples.

The [seven-strike tape](early-campaign-tapes/level9-room8-seven-strikes-macintosh.rle)
uses that staged initializer. Expand it into `tape.txt` and build
with `--stage-level 9 --last-level 9 --story-video` and both seeds
above. It delays the first hit on record 14
until 688. Ctrl at 685, 698 and 712 takes its six hearts by 715.
The Prince has 3/3 after both fights and can sheath at 743. The
ordinary return on that tape requests the horse sequence at observer
update 1688. The original guest plays both main cues, 25004 and
25006. It enters playable level 10 at 1689 with room 22, X223/Y346,
pose 15 and 3/3, and its 512×384 viewport matches Windows.

For the continuous trial, expand the level-8 same-application tape
into `tape.txt` and the seven-strike tape into `tape-09.txt`. Start
with the level-8 initializer, gameplay seed 1196577179 and ambient
seed 3 for cue 9896. Save after 809 and reopen after 948. Use the same
observer flags as below with `--story-video` enabled. The native run
enters level 9 at 1841 with seed 1406123373. It defeats the same
two room-8 records at local 672 and 715 with 3/3 health, reaches
NIS 2 at global 3530 and enters playable level 10 at 3531.
The arrival matches the Windows viewport including the HUD. Both
hoof sequences play 10053, 10056, 10057 and 10054 exactly 18, 15, 9
and 3 times between NIS 2 and playable entry. The final 10054 comes
from the cutscene after the native level number changes to 10.
An independent run with the maintained observer and a fresh guest
reproduces all seven hit updates, the level-10 arrival image and all
four hoof counts. Check for 9896 on the initial level-8 image. If
the next song 9892 appears at 114, the room-2 opponent's first hit
shifts to 347 and spoils this tape before the throne save. The
reproduced starts of that song are at 123 or 124.

```powershell
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level8-same-app" --stage-level 8 --seed 1196577179 --entry-ambient-seed 3 --last-level 9 --capture 1548 1630 --save-restore 809 948 --answer-manual
# Expand level8-throne-same-app-exit-macintosh.rle into tape.txt in a clean guest.
# Add neutral samples in tape-09.txt to observe the next level's initializer.
```

### Room 1 return fight and vertical landing

The [throne-save return tape](early-campaign-tapes/level8-throne-save-return-macintosh.rle)
uses `--stage-level 8 --seed 1264413954 --entry-ambient-seed 3
--open-at 30 --answer-manual` with the original level-8 save from the
preceding trial. It has no intermediate RNG writes. Open restores the
throne at 32 with 3/3 health. The Prince enters room 1 at 56, reaches
pose 171 at 73 and strikes with fresh Ctrl at 77, 92, 111, 140 and
153. Head records 22, 15 and 12 die at 95, 114 and 156. The Prince
keeps all three hearts. A bounded Windows replay from the same
checkpoint state agrees on the Prince and all live heads at those
samples. A held Shift+Up around the left end takes the original
into room 24 at 290 with 3/3. A short branch releases Shift+Up and
draws with Ctrl from 302, then strikes at 310. Both platforms
take record 25 from 4 to 2 health at 313 in the staged comparison.
The first opponent difference appeared at 305, while the Prince's
pose 208 and position still matched. The port left all three heads
on their preceding sample when that draw pose changed the interval
from five to six Macintosh ticks. A hidden Tk replay resumed this
branch at 302 from its recorded checkpoint state. The scheduled
update at 305 arrived after 85.37 ms, and the old guard test
required 100 ms. The port now gives a scheduled guard update the
interval carried by the callback that woke it. The repeated live
sample at 305 advanced the opponents after 84.10 ms, using the
preceding pose's 83.33 ms. The next update used the new 100 ms
interval. Immediate key callbacks still use the guard time limit.
The regression checks both entry points at an 85 ms interval.
The room-entry music has already advanced the original RNG by
291. The first remaining opponent split appears at 314, when
the upper head advances in Windows and stays aloft in the
original. The earlier RNG split still needs a paired music and
opponent trace at the room transition.

The shared inputs also expose a controller difference before that
room cut. In room 1, the failed vertical jump shows pose 83 in
mode 5 at 227, pose 84 at 228 and pose 85 at 229. Release Shift and
Up together at 229. Both display those first three frames with the
same X positions of 30, 27 and 30. The original draws pose 15 at
230 and stays at X30. In the old Windows run, releasing Shift
while the Up release was still pending latched a second Up. The
first differing update at 230 draws pose 67 and begins another
jump. With both controls held, the original still draws pose 15
at 230, then pose 67 at 231. The level-6 room-17 vertical jump
has the same rule with a held sample. The original draws pose 85
at X96, then idle, then pose 67 at X113, at 1048–1050 in the
complete right-exit tape.

The port samples both releases together at the update boundary
and lets the vertical landing finish before dispatch. The bounded
regression starts at X43/Y346, facing left, and checks both
releasing and holding Shift+Up. The level-6 tape holds its commands
through the new idle display at Windows 918 and 1149. The level-8
tape takes the next vertical jump on a fresh Shift+Up after
showing idle at local 4808. The old port differs by 769 pixels at
230. After the correction, the paired saved-game capture at
225–233 has the same Prince pixels. All nine viewports differ in
the same 55 pixels at the far left room border. Neither soundtrack
starts, stops or finishes a cue in that window. Captures elsewhere
in this document retain the update numbers of their recorded builds.

### Level 8 exit from the original throne save

The [Macintosh throne-to-exit tape](early-campaign-tapes/level8-throne-save-exit-macintosh.rle)
continues the preceding return tape through update 301. In a clean
private guest with the original throne Save Game file, build with
`--stage-level 8 --seed 1264413954 --entry-ambient-seed 3
--open-at 30 --answer-manual --last-level 9 --capture 449 478`.
Place the expanded commands in `tape.txt` and a neutral
`tape-09.txt` to watch the arrival in level 9. On the reproduced
route the room-24 record 25 dies at 326. Fresh strikes at 376 and
390 defeat record 12 at 393. Record 15 pursues across the western
boundary after taking two damage. The Prince enters room 23 at
460 with 2/3 and presses the floor plate. The door already shows
phase 2 on that sample. Ctrl at 474 kills the pursuer in room 23
at 477. After sheathing, the Prince stops at X215/Y346 and climbs
the open stairs. Pose 225 and end music 9876 start at 555. The
next-level request appears at 598 and the original plays NIS 20
before entering level 9. Two captures enter native room 10 at
781 or 783, X316/Y226, pose 45, 3/3, sword type 1. The entry
viewport is pixel-identical to the corrected Windows entry.

Two clean reopens of the actual save from the single-seed approach
also complete the same exit, entering level 9 at 784. A playback with the same commands can
diverge earlier if guest music changes the room-24 head states.
Check for 3/3 and X479/Y346 in pose 171 at 389, then for the room-23
plate at 460. The Windows lower
campaign reaches the same level-9 entry at global 9457, and its
New Game campaign at 29278.

For the original post-plate death branch, keep the same tape through
update 473, hold Left until 493 inclusive and then remain neutral.
Use `--retry-at 530 --capture 526 535` in the same clean-open trial.
The Prince dies at 493. Read room 23's foreground words at LEVL
`0x780 + 22*120 + 22*4` (door) and `0x780 + 22*120 + 29*4`
(plate). On 530 they are `0048/002a`. Space restores the Prince at
532 in room 9, X267/Y346, pose 15, checkpoint 1, 3/3 and the father's
sword. The words are `0000/002a` after restart. The supplied
observer only reads offscreen words and sends an ordinary Space.

The matched room-11 approach also exposes an input-order case.
At X390/Y226 in displayed pose 50, native Shift+Left+Up selects
pose 16 at X386. The Windows recording selects pose 67 at X399
when Up reaches the callback first, and pose 121 at X388 when
Left goes first. Stationary Shift+Up is the native climbing branch
in the throne tape. The simultaneous chord still needs a matching
controller sample on Windows.

The [live Windows vision tape](early-campaign-tapes/level8-throne-audio-windows.rle)
extends the neutral wait because the cutscene also follows the SDL
mixer's live clock. The recorded wake is at 5185 and the sword pickup
at 5195. A Macintosh fixture supplies room 9, row 2, X235/Y346,
facing right in pose 15 and with the sword still on the floor. Set
room 9, cell 24 and LEVL facing word -1 at `2:5d10`, X442 at
`2:5d6e` and standing SEQS 2 at `2:5e36` in the level-8 observer.
After 14 neutral updates, hold Shift for 70 and release for 50. The
fixture invokes NIS 6 after update 28. Both live PCM streams start
music 31020 and each of 32001, 32002, 32003, 32004, 32006 and 32008
once, with their starts within 0.67 seconds of one another when
measured from the first song. That pairs the vision audio from the
supplied throne entry. The ordinary original approach also plays
the full vision and returns control before the sword pickup.

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level8-to-level10" --stage-level 8 --seed 1180522138 --level-seed 9 1 --clock-after-keys --tape "$tapes/level8-windows.rle" --tape "$tapes/level9-windows.rle"
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-throne-retry" --stage-level 8 --seed 1180522138 --clock-after-keys --tape "$tapes/level8-throne-checkpoint-windows.rle" --retry 8 4721 --save-restore 8 4547 4731
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-throne-audio" --stage-level 8 --seed 1180522138 --clock-after-keys --tape "$tapes/level8-throne-audio-windows.rle" --audio
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level8-room12-retry" --stage-level 8 --seed 1735059710 --capture 380 429
# Expand level8-room12-retry-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level8-room22" --stage-level 8 --seed 1264413954 --entry-ambient-seed 3 --capture 288 307
# Expand level8-room22-macintosh.rle to tape.txt in the fresh native guest.
```

### Ruins death and no-checkpoint retry

These short trials use the level initializer with normal room data
and no checkpoint. On Macintosh the observer supplies the requested
next level and the ordinary level-request flag. After the animation
and retry prompt, it sends Space. The Windows scene reaches the
same respawn anchor and begins its tree scene in these fresh
fixtures. The ordinary campaign cutscene history is outside these
initializer trials.

| Tape | Actor and retry evidence | Image and audio evidence |
| --- | --- | --- |
| [Level 6 cliff](early-campaign-tapes/level6-death.rle) | At update 22 the original enters room 0 and registers method 3 at X319/Y168. Updated Windows registers the same death, retaining the room-27 camera and its Y528 coordinate. The two coordinate systems differ by 360. Both retry to room 27, X167/Y346 and 3/3. | Updates 17, 20 and 21 are pixel-identical. Scream 9760 now starts at update 22 in both. The earlier cautious descent uses a different starting pose. |
| [Level 7 serpent](early-campaign-tapes/level7-death.rle) | The two runs reach room 31. Hard landing removes one life at update 53. The serpent kills the Prince at 57, with X339/Y346, pose 179 and method 7 in both. Space at 110 returns to room 32, X214/Y346 and 3/3. | Three effects and one music start match in updates 45–71. The fatal frame differs by four background pixels after the burst correction. The next update still has a separate serpent-body difference. |
| [Level 8 serpent](early-campaign-tapes/level8-death.rle) | Both runs die at update 20 in room 16, X390/Y226, pose 179 and method 7. Space at 83 returns to room 16, X265/Y226 and 3/3. | Three effects and one music start match in updates 17–52. The frames before, during and after the fatal hit differ by the same 12 background pixels after the burst correction. |
| [Level 9 fall](early-campaign-tapes/level9-death.rle) | The cut down to room 21 matches at update 29. At 31 both reach X471/Y239, pose 106, after the wall back-off correction. Both die at update 33 with method 3. Space at 83 returns to room 10, X316/Y226 and 3/3. | The fall-scream correction aligns 9760 at update 30. Four effect starts match from 17–45. Both request 9759 at 33. The native priority capture suppresses it while 9778 is playing. The Windows mixed-effects policy plays the overlap. |

The first moving Macintosh frame after the Space trials is at 85
in levels 6, 8 and 9, and at 112 in level 7. The Windows snapshot is
taken immediately after Space. Use `--retry-at` with the Macintosh
observer or `--retry LEVEL UPDATE` with the Windows replayer, as
listed in the table. Both sets of numbers are local to the level
initializer. The level-6 and level-8 trials above extend this evidence
to the alternate Windows entry and a live checkpoint.

In Windows before the correction, the level-6 running fall waited
until update 32 to deduct life and reported method 0. It also played
the scream three updates late. In the original trace, Cut `6:4890`
enters room 0 at 22. `CutAllOpponents` `6:4402–4432` requests the
scream and calls `DecLifePts(100)` and `SetKidDeathMethod(3)` in that
update. `Move` `4:374a–3776` later clamps the corpse to its terminal
height without the extra six-pixel displacement of Windows SEQS 22.
The updated Windows terrain retains logical camera space and the
port's collision safeguards while showing the same death pose and
timing. The actual-input regression checks the last live update,
the cut and two later corpse observations. PCM starts match in
the paired 38-update window.

In the level-9 tape, both Princes reach X479/Y176 during the
room-21 descent at 30. At 31, Move makes X482/Y239 and
Collide `4:5738` receives correction −1 with side −1. The native
contact checks the space tile, then GroundBump `4:5868–5884`
backs the Prince up a further 10 pixels, to X471. Pose 106
and vertical velocity 63 remain. Previously Windows stopped at
X481 and landed at X487. It now applies the back-off behind
the swept bounds check for an unarmed Ruins free fall over
space. X matches at 31–33, including X477 on the fatal landing.
A replay from the room-10 entry checks both sides of the contact,
the death pose and method 3. At 31, the 512×384 RGB difference
drops from 1,057 to 195 pixels. At 33 it drops from 417 to 177.
The foreground and head differences in these frames remain.

The original requests the same fatal impact, cue 7, on update
33. At 32 the debris impact, cue 26, started with priority 8
and was still playing. The fatal impact's priority 9 cannot
interrupt it on the original's single-effect channel. Windows
plays both as part of its approved mixed effects. A second SDL
capture using the original priority mode with
`AudioEngine(mix_mechanisms=False)` started the same four
resources on the same updates as the guest from 17–45.
This explains the impact overlap while retaining both requests
and the default Windows mixer policy.

#### Progress save and load from these starts

Save and reopen in the same private session. Use the same input tape
and supply `--save-restore SAVE RESTORE` on Macintosh or
`--save-restore LEVEL SAVE RESTORE` on Windows. The Macintosh uses
the original File menu and `--answer-manual` clicks the requested
symbol. All six sessions accept the save and open dialogs. Since
these staged sessions have no prior verification, the Macintosh
asks for the manual before resuming. The bounded Windows recorder
uses the load API to measure the restored positions. The interactive
menu uses the application verification described in level 1.
The doors in the visible start rooms reset to the entry
state. The first moving sample draws phase 47 in both versions and
the second closes the door to phase 0. For level 6, the initial
camera is in room 27, so this rule could not be observed in the
original room-3 door during this trial.

| Level and tape | Save / restore updates | First restored actor sample on each system |
| --- | --- | --- |
| 4, Windows route | 32 / 160 | Room 1, X289/Y346, pose 46, 3/3 |
| 5, carpet crash | 125 / 470 | Room 1, X238/Y346, pose 46, 3/3 |
| 6, cliff | 15 / 83 | Room 27, X167/Y346, pose 15, 3/3 |
| 7, serpent | 40 / 110 | Room 32, X214/Y346, pose 46, 3/3 |
| 8, serpent | 12 / 83 | Room 16, X265/Y226, pose 46, 3/3 |
| 9, fall | 18 / 83 | Room 10, X316/Y226, pose 46, 3/3 |

The recorded save precedes the fatal hit in levels 6–9, and the
open follows it. The level-5 Macintosh trial opens from alive in
room 2 because its tape diverged before the carpet. The level-4
trial opens from alive after the room-4 drop. These trials do
not establish what persists once the late gates and checkpoints
have been reached.

#### Prince hit burst against a serpent

In both fatal serpent frames the previous Windows renderer shifted
the burst 30 pixels above the body's draw anchor. Macintosh
`SetupHit` `3:0c36–0c50` checks for type 11 in the opponent bank,
applies the usual 14-pixel horizontal offset and leaves the Y
anchor at floor level. The captured effects use Kid shape 218 at
X309, bottom 346 in level 7 and X360, bottom 226 in level 8.
Windows now gets the current ruins opponent for a Prince impact
and leaves the burst at the same Y for this opponent type. The
regression replays both fatal bites and checks the alpha bounds
of the impact in the production renderer. The native actor and
effect frames were captured in System 7. The capture does not
use the port's shape decoder.

## Level 9 approach, horse leap and level 10 entry

The [shared room-8 approach](early-campaign-tapes/level9-room8-windows.rle)
starts at the level-9 entrance, clears the heads in rooms 9, 5 and 4,
and crosses room 6 prone beneath the sweeping blade. The earlier
Windows capture entered the lower room-8 corridor before the
Macintosh, which was at X15/Y346 in room 6 at 602.
The preceding neutral Macintosh trial stopped in room 5 and
took fatal damage. The shared approach adds the documented
Ctrl pulses to win that fight. From the Windows initializer use
`--stage-level 9 --seed 1 --clock-after-keys`. To inspect the blade
and columns, add `--capture 465 604`. In the earlier recorder clock,
update 50 skips the head's advance when the Prince starts to draw
his sword. That changes the room-9 fight and the same inputs kill
the Prince at 84. The capture uses the route search clock, which
chooses the next interval after sampling the key changes.

The first actor mismatch was the released run in room 5 at entry+208.
Macintosh draws pose 7 at X411/Y346, then brakes at 209. The previous
Windows code drew pose 53 at 208. The same `GenCtrl` gate already
verified on the level-6 running jump now covers the ordinary run in
the ruins. After room 5 rejoins, the first five paired frames under
the blade (480, 491, 506, 514 and 542) are pixel-identical. At 558
the former renderer differed in 643 pixels around the blade. The two 90-update
PCM intervals from 474 share four effect starts. The original changes
to music resource 9917 at 537 and Windows starts 9922 at 555.
The earlier room-5 fight aligns five effects over 57 updates,
with additional Windows starts under its mixed-effects policy.

A separate trap-state replay of the shared masks starts both
scythe halves at phase 13 on 536, completes the cycle at 542,
and reaches phase zero on 543. Both halves remain at phase zero
through 565, including 558. The former blade image difference
was visible even with the same underlying phase.

The last prone rise in room 6 shows pose 263 at X245/Y346 on
556. Both files hold Left+Down through the following update.
GenCtrl `6:06c4–06e4` routes that pose to `6:07ee`, whose
range check at `6:07f6–0802` returns with SEQS 124 still
selected. The original shows idle pose 15 at X246 on 557
before starting the run at 558. Windows previously consumed
the held direction as soon as the idle pose was ready and
showed pose 1 at X243 on 557. The matched capture below used
the interim Windows idle frame. Current Windows again consumes
the held direction on 557, as requested for the port. The
real-input regression checks that advance and entry into room 8
on 603.

To reproduce the archived paired capture, use the Windows
build and tape from `d1bf8c3c`, which extend the last Left hold
by one update.
With that adjustment, all 49 samples from 556 through 604
agree on held keys, visible room, Prince position, pose and
health. On 604 both enter room 8 at X501/Y346 in pose 9 with
3/3 health. Both also load heads at X149/Y313 with eight
health and X251/Y193 with six, in pose 150. The full viewport
matches in all captured updates 552–562 and 601–603, including
the blade at 558. On the cut update the only remaining 348
RGB differences lie in the right-hand health meter.

A read-only guest repeat traces the remaining meter difference.
Immediately after entering room 8, `2:53e2` caches opponent slot 0
and `2:54ca` calls DrawOppMeter (`3:4a8e`) with slot 0 and
eight health points. Four bottles appear on 604 before the heads'
first control pass. The previous Windows build waited for an alert
and missed that first draw. At the live crossing the port now draws
from the destination bank before the first alert pass. The regression
checks the empty meter before entry and the four bottles on
the entry and following update against the original HUD crops.
On the current Windows tape those are 602, 603 and 604.

The bounded `tools.probe_ruins_hud_exit` cut trials start immediately
after InitOpps at `2:5398` with the level-nine header, an already
rebased bank, and an empty meter cache. Native `6:36f2` selects slot 0
with the two fresh room-8 heads, slot 1 when the closer head is
fleeing, and slot 1 when a carried head occupies the nearer position.
A lone fleeing head selects no slot, and an empty bank requests a
clear. The probe records DrawOppMeter arguments without rasterizing
and supplies the post-transfer actor records.

The room-8 guest requests no new opponent meter draw on 605–611.
The meter from 604 stays on screen. The follow-up probe reuses the
fresh, fleeing-neighbor and carried-head banks after their cut and
runs `2:542a–54d4` again. At `2:546e` it reads the slot cached
by the cut. Unchanged HP keeps the drawing even if the cached
head has moved farther away. Lowering its HP by one draws the new
value from that same slot. The selected-slot branch `6:42c0–42d8`
clears the drawing and writes −1 to the cache when that record
leaves. The next meter pass produces no replacement. These controls
supply the HP and removal decision. They exclude transfer and
removal scheduling, the rest of the opponent AI and rasterization.

The previous Windows HUD dropped a quiet head's meter on the
update after the cut. An eight-HP head selected during a real level-9
room load exposed the missing bottles in the controlled viewport.
Windows now retains the head's drawing through the quiet interval
and uses its live HP until it leaves the bank, flees or is defeated.
The separate alert-based path can take over when a different head
engages. The new HUD regression checks persistence, damage and
removal. All eleven paired viewports from 601 through 611,
including the meter draw at 604, matched pixel for pixel in
the archived build. The current faster controller reaches
the room cut one update earlier.
Competition among several engaged heads later in the duel remains
outside this comparison.

Append `1*1 32*18 4*1` to the Windows room-8 tape to match
the guest through 624. In the recorder's `player_state` callback,
write original gameplay seed 2083386742 to `scene.combat.rng.seed`
after recording the 604 cut. The Prince remains aligned through 624. On 605 the
guest advances its RNG to 760108459 alongside the ambient-song
request. The Windows comparison keeps the gameplay seed while
drawing music from its separate RNG. In the 14-update PCM samples
beginning at 601, footfall 10046 and the head wake effect 9883
start on 604 and 605 in both. The guest starts music 9926 and
Windows starts 9923 on 605. Extra Windows audible footsteps and
the draw sword effect are requests the guest suppresses while
9883 plays. Align the previous music state and selection before
comparing the subsequent duel.

The [complete Windows route](early-campaign-tapes/level9-windows.rle)
continues from the ordinary room-10 initializer through the two
room-8 heads. It taps Down on update 678 for the corrected
timing after the first head goes down. It then returns east
under the blade through rooms 6, 4
and 5, clears the room-1 serpent and climbs to the top row.
The upper return passes through rooms 5, 4 and 6 and climbs to
the launching platform in room 8. The leftward running leap reaches
pose 34 at entry+1690, then pose 41 at X−41 at entry+1697.
Use `--clock-after-keys` with the level initializer for these
zero-based updates. The unskipped horse scene ends
at entry+3765 in playable level 10, room 22, X223/Y346, 3/3.

The original reaches the lower room-8 corridor at 605 with the
earlier tape, then dies to a head at 651. Holding Left three updates
longer enters at 604, defeats the lower head, and dies to the upper
head at 667. The [Macintosh lower-duel tape](early-campaign-tapes/level9-room8-duel-macintosh.rle)
puts the eight-health head into the retreating 179/180 poses while the
Prince keeps 1/3 health. A swing at 663 connects at 666
and takes two of the incoming head's six health points. Fresh Up at
677 or 678 displays pose 169 at 678 and both attempts still die
at 679. The [Macintosh duel and return tape](early-campaign-tapes/level9-room1-macintosh.rle)
times its next parries at 680, 694, 709 and 724. The six-health head
has zero health and pose 182 at 724 while the Prince has one heart.
Down sheaths the sword before the return to room 6 at 742.
The Prince crosses back under the blade, reaches rooms 4 and 5,
and enters room 1 at 999, X11/Y346, pose 14. With Right held,
the serpent kills him at 1017, method 7.

The [alternate Macintosh spacing tape](early-campaign-tapes/level9-room8-spacing-macintosh.rle)
starts with music 9905. After the first parry at 631, a single
Right at 638 moves the Prince to X460. The second parry sends
record 22 into retreat with six health at 646. A backstep
before the next parry puts the Prince at X497 for the hit
on record 14 at 669. That head has five health and the Prince
still has all three hearts. Moving east again at 677 reaches
the room boundary and brings the head with him. The recorded
tape stays in room 8 and dies to record 14 at 699.

Releasing the upper room-8 ledge after the room-1 shortcut
lets the Prince drop to the floor at 1405 with 3/3. Record
22 hits at 1415 and 1417 during the landing recovery, and
kills him at 1430. Releasing after the lower duel and upper
return instead drops to the floor at 1605 with 1/3 and is
fatal at 1607. The upper head remains active in that trial.

The independent [upper Macintosh route](early-campaign-tapes/level9-upper-macintosh.rle)
turns east after the blade, wins the room-1 serpent encounter and
climbs through the upper passages. It enters room 8 at 1392, catches
the ledge at X423/Y226 on 1398 and starts the climb at 1410. The
upper head kills the Prince with all three hearts remaining on the
preceding update, method 6 at 1415. Delays of 5, 11, 17, 26, 38 and
53 updates before the last room-6 jump only shift the same result.
The [Macintosh duel-to-upper-return tape](early-campaign-tapes/level9-upper-return-macintosh.rle)
keeps Right through update 1005, then jumps from X96/Y346.
This passes the room-1 serpent with one heart. It rejoins the
upper route, catches the room-8 ledge at 1589 and climbs up to
X404/Y106 at 1607. The eight-health head is still active, with
spawn record 25 when the upper room loads. The six-health opponent
defeated during the lower duel was record 14. The active head
knocks the Prince off the ledge at 1618, then he lands at 1627
with a fatal fall. Holding the ledge eight updates longer leaves
the climb frame unchanged. Holding it sixteen updates longer
causes a fatal bite while hanging. Three running starts from
X97 in the prior room fall before the gap jump can start.
The [complete Macintosh tape](early-campaign-tapes/level9-macintosh.rle)
uses the ordinary level-9 room-10 initializer with gameplay seed
1735059710. It wins the lower duel, passes the room-1 serpent,
and takes the first climb out of room 6 straight into the return.
The Prince climbs back onto the upper room-8 platform at 1581.
Release Up while the climb finishes and take one careful Left step
from X416 to X382. Shift+Left+Up then crosses the gap to X217/Y106.
Hold Left from 1624 and add Up at 1634. Record 25 still has eight
hearts and follows from the east while the Prince runs ahead.
The leap requests level 10 at 1641, X−41/Y80, pose 41, with 1/3
health. The original plays the horse sequence before admitting
playable level 10 at 1653, in room 22, X223/Y346, pose 15, 3/3.
The original song 25006 runs for about 18.3 seconds of guest PCM
on the complete route, within 0.4 seconds of the supplied-platform
native capture below. The viewport at the original 1653 is
pixel-identical to the Windows level-10 entry. At original updates
1634–1639, the matched Windows launch poses draw the same Prince
pixels. The original room-8 head still pursues from farther to
the east, where the full viewport differs. The correction at the
viewport edge on 1640 is verified in the short replay below.
The full tape was reproduced on a second
private guest with video capture enabled. The original throne-save
route from level 8 reaches the same initializer after the stairs
and tree scene. With the new entry seed 1964764202, the stand-alone
level-9 tape matches Prince poses, positions and health through
local 631. At 632 the staged tape takes a head hit while the
continuous tape remains at X421/Y346 in pose 171 with 3/3.
The [continuous level-9 tape](early-campaign-tapes/level9-from-throne-save-macintosh.rle)
holds Right+Down 36 updates longer on the lower blade return.
Use the expanded tape as `tape-09.txt` in the throne-save exit
trial. Two independent clean reopens of the single-seed throne save
reach playable level 10 at combined update 2474. NIS 2 plays
unskipped. Music 25004 and hoof effects 10054/10053 lead into song
25006. The final state is native room 22, X223/Y346, pose 15,
3/3. Both arrival viewports are pixel-identical to Windows.
The longplay shows an optional room-13 health upgrade on the route
back from the horse room. The Windows tape takes the direct return.
[Macintosh longplay](https://www.youtube.com/watch?v=fXPzKBH4j78).

```powershell
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-level9" --stage-level 9 --seed 1 --clock-after-keys --tape "$tapes/level9-windows.rle" --capture 1679 1720
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-upper" --stage-level 9 --seed 1735059710 --capture 1388 1420 --story-video
# Expand level9-upper-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-duel" --stage-level 9 --seed 1735059710 --capture 675 681
# Expand level9-room8-duel-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-duel-return" --stage-level 9 --seed 1735059710 --capture 719 746
# Expand level9-room1-macintosh.rle to tape.txt in the fresh native guest.
# For the room-1 approach, run another capture with --capture 995 1020.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-spacing" --stage-level 9 --seed 1735059710 --capture 628 699
# Expand level9-room8-spacing-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-upper-return" --stage-level 9 --seed 1735059710 --capture 1583 1628
# Expand level9-upper-return-macintosh.rle to tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/mac-level9-to-level10" --stage-level 9 --seed 1735059710 --capture 1603 1645 --story-video
# Expand level9-macintosh.rle to tape.txt in the fresh native guest.
```

The [short paired horse tape](early-campaign-tapes/level9-horse-leap.rle)
starts on native room 8's upper platform, X183/Y106, facing left,
pose 15, SEQS 2, 3/3. The bounded Macintosh observer supplies
the room, anchor, facing and starting sequence at the original
level initializer. Windows uses the equivalent room placement.
Both run the original-facing leap inputs under their ordinary
gameplay and transition controllers.

All sixteen actor observations from the supplied entry through
update 14 agree. At update 7 the running jump is pose 34 at
X122/Y106. At update 14 the trigger state is pose 41 at X−41/Y80.
The Macintosh then calls NIS 2. Windows displays the start of the ride
on the trigger update, in line with the approved cutscene handoff.
One update before the trigger, both platforms report X−11/Y100
and pose 40. Replaying under the previous renderer puts the Prince
one pixel too far right in the Windows clipping area. In the
ordinary Macintosh route this is update 1640, paired with Windows
1695. The left 96×110 pixels differ at 736 locations. The same
736 differences occur at update 13 in the short replay. In the
ordinary route native record 25 is still active farther to the
right, while the Windows replay has already cleared its heads.

`AddCharObj` (3:0174–017c) calls `ConvertX` (4:33e6–3406) on
the negative left draw point, shifting it one pixel left. Applying
that conversion to the Prince with his sword sheathed makes
the crop pixel-identical in both replays. The Windows route
still has the same position, pose, collision bounds and trigger
update. The remaining 795 ordinary playfield differences lie
outside the crop. In the short probe the only remaining full-frame
difference is 261 pixels in the right HUD, where the clock differs.

After the unskipped ride both load level 10, room 22, row 2,
X223/Y346, facing right, pose 15, SEQS 2 and 3/3. The first
512×384 arrival images match exactly, including the red statue
and the Prince. This is native sample 15 and Windows sample 2082
in these captures.

Both audio streams start 25004 and 25006 once, and start effects
10053 eighteen times, 10056 fifteen times, 10057 nine times and
10054 three times. Count from `nis=2` through `entered level 10`
in the native trace. This includes the final 10054 at native
tick 2489, after the level number changes to 10 during the cutscene.
The corresponding Windows cue is at sample 1945, before playable
level 10. Normalizing the trace to the first cutscene song, the three
10054 starts are at 2.83/4.63/32.49 s in the guest PCM and
2.94/4.82/33.72 s in the host PCM. Those host timestamps include
the live capture pacing. The approved music delay for ToTempl2 and the
marked right jamb of the distant doorway remain as described in
[Horse cutscene](horse-cutscene.md#follow-up-continuous-leap-music-and-doorway-2026-11-04).
The original stops ToTempl2 and starts the level-10 ambient resource
9966 on entry. With an additional 45 neutral updates, Windows starts
its selected ambient cue 202 at sample 2090 with the approved 1 s
fade-in after the retained theme. The difference follows the
[approved ending into Temple gameplay](horse-cutscene.md#approved-ending-into-temple-gameplay-2026-11-04).

```powershell
.venv/Scripts/python.exe -m tools.prepare_early_campaign_observer $emulatorSource "$root/horse-observer" --horse-leap --seed 1 --capture 0 25
make -C "$root/horse-observer" CC=gcc WINDRES=windres MDRV_HIFI=1
# Expand the horse tape into tape.txt in the fresh native guest.
.venv/Scripts/python.exe -m tools.replay_early_campaign "$root/windows-horse" --horse-leap --tape docs/research/early-campaign-tapes/level9-horse-leap.rle --capture 0 24 --capture 2050 2110 --audio
```

## Validation

The first shared-desktop full suite ran 5,060 cases with no failures.
After the voyage and beach corrections, the full suite including
slow cases ran 5,062 with no failures. After the checkpoint restore
and cavern landing corrections it ran 5,064 with no failures.
Each run skipped 13 cases, ten requiring the exclusive desktop.
The voyage and beach focused run passed 267 tests. The checkpoint
and cavern run passed 347, with one exclusive-desktop skip.
The later cavern and transition focused run passed 278. The ruins
impact, combat and cavern replay run passed 149.
The shared-desktop suite after the cavern bump and dart changes
ran 5,066 tests with no failures and 14 skips, including one opt-in
slow case. The captured cavern and serpent regressions fail on
the corresponding previous behavior.
The opt-in shared-desktop run with the serpent burst exposed a
missing target method in the rooftop demo. The renderer now
queries a ruins opponent only in a ruins impact. The focused run
that replays every demo frame and checks the new routes passed
19 tests after the change.
After the demo and cave exit-song corrections, the shared-desktop
suite ran 5,070 tests with no failures and 14 skips. The focused
discovery, cavern, ruins, ending and audio run covered 102 tests
with no failures and two skips. The earlier discovery run hit a
native-probe allocation error in Unicorn; the failing test passed
in isolation and in the successful 5,070-test run.
After the ruins control and blade comparisons, the shared-desktop
suite ran 5,071 tests with no failures and 14 skips. The wall-spike
change passed 235 focused cases. The following shared-desktop suite
ran 5,072 tests with no failures and 14 skips. The carpet changes
passed the 115 focused cases, followed by 5,073 shared-desktop
cases with no failures and 14 skips. The ruins head transfer passed
148 focused cases and the full shared-desktop suite ran 5,074 cases,
with no failures and 14 skips. Disabling the carry repeats the old
room-entry behavior and fails the new regression. After the fall-scream
and Ruins catch changes, 137 focused tests passed. The full run with
`POP2_SHARED_DESKTOP=1` covered 5,076 tests with no failures and 14
skips. An earlier run exhausted the importer's free-space allowance
before the final run. The later room-11 recovery change passed the
focused 197-test run with two skips and a new 5,076-test shared-desktop
run with 14 skips and no failures. Both updated Windows campaign tapes
were replayed through the unskipped horse scene into playable level 10.
The opening, checkpoint activation and restore, voyage voice, palette
and cavern landing regressions all reject their prior results.
The level-9 wall recoil passed 203 focused tests with two skips.
Both Windows campaign tapes still reach playable level 10. The
first full run saw a stale recovery catalog. The next run exhausted
local disk space during preview cache tests. The regenerated catalog
and a 22-test cache and regression recheck passed. The final
shared-desktop run completed 5,077 tests with 14 skips and no failures.
The Ruins crouch recovery and sword draw passed 421 focused tests.
The regression fails for both the tapped and held cases on the
previous implementation. The full shared-desktop run completed
5,078 tests with 14 skips and no failures. Both updated Windows
passages replayed through the unskipped horse scene into playable
level 10. The separate checkpoint branch reached the exit plate
and restored checkpoint 2 on both retry and File load.
The room-9 short-landing correction passed 440 focused tests.
The complete shared-desktop suite then ran 5,079 tests with
14 skips and no failures. The adjusted Windows New Game tape
reaches playable level 10 at global update 33038, and the
lower level-7 tape also completes the horse scene and reaches
level 10. The checkpoint-2 branch still runs through the
activated exit plate, retry and File load.
The Ruins stair music correction passed the 171-test focused
recheck with two skips. The first focused invocation included
a misspelled test module. Full shared-desktop discovery then
ran 5,080 tests with 14 skips and no failures. The live
left-stair comparison dispatches the song at 144, and
both Windows campaigns still reach playable level 10.
The first cavern-grip suite ran 5,081 tests with 14 skips and
one failure in the room-24 collapse replay. A bounded original
room-24 capture verified idle at 59 and the next hop at 60.
The Window test now checks the two distinct updates. The combined
cavern grip, desert retry and Ruins crouch changes passed all
400 focused tests. The desert replay rejects the former reroll
after Space. The Ruins replay rejects the early hop at 84 and
early run at 388. Both updated Windows campaign tapes play the
vision and horse scenes and reach playable level 10, at update
33040 from New Game and 13221 from the lower level-7 entrance.
The retimed throne branch also reaches checkpoint 1, dies and
restores it on both retry and File load. Full shared-desktop
discovery completed 5,083 tests with 14 skips and no failures.
Ruff F/E9, the dependency check, recovery catalog and
`git diff --check` passed. The original ran on private disk copies
with PCM captured at the emulator output.

The Ruins entrance drawing correction passed 187 focused tests.
The aperture regression rejects the old Windows draw in both
level-7 entrances and the level-8 and level-9 entrances. The
Windows lower campaign reached level 10 again at update 13221
after the complete horse scene. The full shared-desktop suite ran
5,084 tests with 14 skips and no failures.

The vertical-landing correction passed 205 focused tests. The
full shared-desktop suite ran 5,085 tests with 14 skips and no
failures. The retimed Windows New Game and lower campaigns
reach playable level 10 at updates 33043 and 13222 respectively.
The dependency check, Ruff F/E9, recovery catalog and
`git diff --check` all passed.

After integrating the approved Ambient Effects changes, the final
shared-desktop suite ran 5,108 tests with 14 skips and no failures.
The focused Windows recheck ran 830 tests with one skip and no
failures. The final curtain test failed on the previous render
and passed with the native redraw bounds. Dependency, Ruff F/E9,
recovery catalog and diff checks passed.

The Windows route with the scheduled Ruins timer enters playable
level 10 at update 33044 from New Game and at 13224 from the lower
level-7 entrance. An independent live SDL play of the short horse
tape records both songs, the four hoof effect resources and an
arrival image identical to the two Macintosh throne-save reopens.

After the prompt raster correction and the live left staircase
replay, the shared-desktop suite ran 5,109 tests with 14 skips
and no failures. The focused run covered 330 tests with one skip
and no failures. The two original prompt crops fail on the
previous renderer and pass on the corrected one.

After the desert palette and Prince drawing corrections, the
shared-desktop suite ran 5,110 tests with 14 skips and no
failures. The final focused run covered 506 tests with one
skip and no failures. The old renderer fails the repeated
shore-to-chamber checks and the two matching edge crops.
Both New Game routes through the ruins still reach playable
level 10. Dependency, Ruff F/E9, recovery catalog and diff
checks passed.

After the ruins catch and blade correction, the shared-desktop
suite ran 5,111 tests with 14 skips and no failures. All 277
focused tests passed. The uncorrected scene survives the catch
in the new regression. Both revised Windows campaigns and the
post-plate save and retry branch replay successfully. Ruff F/E9,
recovery catalog and diff checks passed.

The staggered stone voice passed 442 focused tests. The
first 5,112-case shared run found that the recovery index
and generated catalog were out of sync during the next
edit. The regenerated catalog and the full 5,113-case
run passed, with 14 skips. The latter run covers the
stone voice, harbor song and ruins edge corrections.
The harbor and ruins-edge focused run passed 316 cases.
The later cavern-edge focused run passed 290 cases. The
following shared-desktop suite ran 5,114 cases with 14 skips
and no failures.

The stationary heap correction passed all 379 focused
cases. The full shared-desktop suite ran 5,115 tests with
14 skips and no failures. Both Windows New Game routes reached playable level 10
after the full horse scene. The right-exit route reached it
at update 33044 and the left-exit route at 32613. Both arrive
in room 22 at X223/Y346, pose 15, with 3/3 health.

The desert stone clip and exit scheduling passed 242 and 244
focused tests, respectively. Their shared-desktop discovery runs
covered 5,116 and 5,118 tests, each with 14 skips and no failures.
The wave timing correction passed 144 focused tests. Its
shared-desktop discovery run covered 5,119 tests with 51 skips
and no failures. The nested worktree lacked the sibling reference
directory for 37 of those tests. All 37 passed separately in the
same worktree after linking the read-only reference.

The final cavern controls passed 190 focused tests and a
5,120-case shared-desktop discovery run, with 14 skips and
no failures. After the ruins wall-stop and flee corrections,
219 focused tests passed. The full shared-desktop suite
ran 5,122 tests with 14 skips and no failures. Dependencies,
Ruff F/E9, the recovery catalog and the diff check passed.
Both Windows New Game routes after that pass reached playable level 10
at 32613 and 33044. A separate live replay of the horse scene
reproduced both music starts, the four hoof-effect counts
and the 512×384 arrival image shared with the Macintosh.

The prone-rise correction and retimed tapes passed all 154
focused tests. Its first full shared-desktop run timed out on
a screenshot-gallery read. All 39 gallery tests passed alone.
Full discovery on the same gameplay commit then ran 5,131
tests with 14 skips and no failures. Dependencies, Ruff F/E9,
the recovery catalog and the diff check passed. The two
retimed New Game routes reached playable level 10 with 3/3
health at 32620 and 33052. The fresh live horse replay matched
the original song starts, hoof-effect counts and arrival
viewport again.

## Remaining comparisons by level

| Level | Verified routes and bounded trials | Campaign comparison still needed |
| --- | --- | --- |
| 1 | The paired New Game opening, rooftop and harbor, ship exit, and checkpoint and no-checkpoint trials. File verification, the prompt raster, the glass clip, the curtain redraw and the end-song cue have paired regressions. The voyage trace verifies why the second request for voice 26005 is silent. Aligned rooftop audio and the MIDI timer trace distinguish score timing from playback latency in the guest. | Establish how much of the MIDI callback delay comes from emulation or the original platform's timer service. |
| 2 | [Desert controller and rendering](../DESERT_RECOVERY.md), including the 15 stone variants, gate phase 19, sand peel, original challenge and deliberate artwork lift. Both ordinary passages enter the caverns. The quicksand branches compare chamber reentry after retry and File load. The paired tapes cover the held palette, Prince's edge clip, six synchronized stones, the floor clip, the four live stone starts, the gate's opening timing and the first wave after returning to the beach. The chamber keeps its approved top row across the cuts. | Align the original cross-level palette clock and the timing of later wave repeats. |
| 3 | [User's clean Macintosh route](../LEVEL3_ROUTE_AUDIT.md). The paired tapes cover ordinary entry, both hard landings, dart damage, death and save restoration. Both normal campaigns enter level 4. The shared New Game detour reaches 5/5 after both flasks and locates the first room-20 wall response difference in the Windows safety sweep. The room-22 landing, bumps and recoil now match the Macintosh. | Compare the remaining particle and ambient phases and retime the room-20 skeleton evasion on the optional two-flask route to room 13. |
| 4 | [Cavern recovery](../CAVERN_RECOVERY.md) and both normal campaigns through the tree scene. The gate-bump images distinguish the approved room-2 floor join from the torch phase. A seeded trial and regression verify the stationary heap's room ownership. The post-plate death branch matches the exit, gate and entrance state after retry and File Open. Five matched poses agree at the exit jamb. | Match the trailing skeletons, torch phases and the remaining room scenery. Align the return wake, footstep and gate sounds. |
| 5 | Both complete New Game chains through checkpoint 2, bridge collapse, open gate and carpet into playable level 6, paired wall-spike and carpet-crash replays, and [exit/bridge contours](cavern-ruins-exit-contours.md). The corrected last room-7 stride and the raw climb crops match. The general footstep clock is shared across actors and levels. | Pair the remaining torch phases and compare the room-cut audio with matching actor and mixer histories. |
| 6 | [Ruins integration](level6-ruins-plan.md), cliff death and save, both sword pickups, the paired room-9 landing and the two complete exits on both platforms with the room-16 opponent present. All eight timed footstep variants match on the left staircase. | Align the approach music and the remaining exit scenery. |
| 7 | [Playtest and tunnel findings](ruins-overnight-playtest.md), paired serpent and save branches, paired catches from rooms 9 and 10, complete revised Windows passages from both entrances and the complete original lower entrance through its native save and retry, room-8 plate and tree scene into playable level 8. Both retry and File load after the plate clear the exit state on each platform. The fatal blade catch, five cut poses and both debris starts line up. | Reproduce the old scenery carried into the clipped redraws and align the room's preceding mixer history. |
| 8 | [November corrections](ruins-november-playtest.md), paired serpent and save branches, checkpoint 2, both vision PCM streams, and complete original routes with same-application and fresh-guest reopens of the throne save. A post-plate death verifies the original door reset. The matched throne return covers the head's turn, the immediate bite into room 23, twenty exact viewports, the gate's start, the Prince's turn and retreat, the carried head's death and the cancelled follow-up bite. | Compare the music history before File Open, the head's draw anchor on 1401 and the rest of the fight. |
| 9 | Bounded death/save trials and complete routes through the horse scene. The Macintosh reaches playable level 10 after both ways of reopening the throne save. The normal and short replays verify the corrected left-edge clip before the leap. The archived aligned replay matches the 49 actor samples through the lower room-8 cut and eleven viewports around it. The current Windows replay crosses one update earlier and still draws the correct meter on entry. Post-cut controls verify the cached head's persistence, health update and removal. | Compare the rest of the lower duel, including meter handoff between engaged heads, with aligned RNG and music. |
