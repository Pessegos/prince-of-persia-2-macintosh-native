# Temple and final-level audio replays

The same input and state reference as the [human Temple replays](temple-human-comparison.md)
and the [Flame campaign](flame-campaign-visual-replay.md). Audio comparison
keeps the original and the Windows reimplementation's approved overlapping
effects, gate releases and story transitions. Resource numbers 9752–10052
identify gameplay cues 0–300. The story recordings also use their own
resource IDs.

## What the recording observes

The System 7 observer captures the application's original calls and the
emulator's PCM before Windows device submission. CODE 5:4d58 and 5:4d84
log song/effect requests. CODE 5:50f6 logs ambient selection. CODE 16:1c42
records the resource associated with each allocated item. CODE 16:24e4
and 16:24ec observe an accepted start. CODE 16:2246 and 16:228c observe
resets on active items, and 16:2098 and 16:20aa observe completion callbacks.
CODE 2:5620 supplies the update marker used with the recorded key mask.
Mechanisms can request a cue earlier in that same update, before ReadKeyboard.
The host writes the mono samples from Mini vMac DX's MySound_EndWrite
before WAV formatting or device playback. The guest application and its
audio resources execute from a private disk copy.

Use the 16x emulated CPU configuration and build with `MDRV_HIFI=1`.
On the original replay disk with default 32x, CODE 16 reported accepted
starts but the ASC supplied silence after the system startup sound. A
diagnostic trace found no ASC FIFO playback at 32x. Changing the generated
observer to 16x restored FIFO playback with the same disk and ROM. The
disk's application resource fork matches the preserved executable,
SHA-256 `ca2c5886244efa7e19d63fee9317ae5c2341b8a7cc79c7740fdd505575f44bd5`.
An exploratory 16x run with the customized standalone pack disk also
produced signal, but that disk's application fork differs and is excluded
from the reference results.

Windows runs the production AudioEngine and SDL mixer against the hidden
scene. SDL's dummy device keeps the samples off the shared speakers.
Mix_SetPostMix records the stereo PCM, including simultaneous effects,
gate tails and music. The cue trace records requests and dispatch calls
alongside the audio sample cursor. The capture uses an independently seeded
Windows music RNG and the replay's existing combat seed. Sample cursors
measure mixer buffers and the guest tick log measures simulated time.
System 7 and SDL synthesize and mix at different rates. Waveform equality
is outside this comparison.

## Level 10

The ordinary entrance tape reaches room 19 and requests level 11.
With audible capture on both platforms, the initial state and all 557
updates still match on the actor fields. In the first timed replay, the
Windows stair cue 187 (LvTemple, resource 9939) started at update 556.
The guest requested and started the same cue at 542, while the Prince
climbed. CODE 6:0fea tests the already displayed stair pose 224; 6:0ff2
calls CODE 5:4b40, which obtains 187 from 5:4e0c and queues it through
5:4d58. The sample drawn for update 542 displays pose 225.

Windows now queues LvTemple on that pre-animation update and retains
its playback position when LevelExit takes over. The replay starts 187
at 542 on both games. A real-scene timed regression checks the start
after pose 224 and the uninterrupted completion in each Temple level.
The stair sequence, actor trace and victory condition retain the same
endpoint.

KillBird (cue 189) originally started at Windows updates 115 and 325,
one and three updates after the guest. The first corpse has zero HP at
107. In the original its ALIVE count registers at 108, then goes
1, 2, 3, 5, 7 through update 113. FrameAdv 2:653c–654c calls
GetOppDeadSeq for type 2 at pose 185 after AnimChar. CODE 4:009c–00a4
advances ALIVE even for a slot-zero corpse with no alternate pose.
PlayerCtrl 4:3d24–3d36 reaches the song gate at six. Windows now counts
the post-animation corpse update in its separate victory counter. The
audible replay starts 189 on updates 114 and 322 on both games. The
regressions cover a sword kill and a fatal landing. The landing fixture
already shows pose 185 at impact and next counts 1, 3, 5, then reaches
the capped gate at 6. The song starts on the fifth update after impact.

The paced comparison after these fixes has 49 effect and four song
starts aligned by update and ID. The 35 other start updates include
alternate ambient choices and approved overlaps. Those figures are an
inventory for further comparison, with the original single-effect queue
and the SDL mixer giving different busy/finish intervals.

### Room 10 Birdhead fall

The normal tape bypasses this room. The bounded guest case places the
Prince by the upper ledge and supplies the start of SEQS 82 at 2:64dc in
the room's normal guard slot. The Windows case stages the same camera and
supplies the successful nonfatal strike through CombatEncounter before
running ordinary hidden scene updates. Both leave the view in room 10
while the guard lands in room 23. The starting guard state is supplied
on each side and the two hit reactions differ before free fall.

| Update | System 7 | Windows |
| --- | --- | --- |
| 6 | Starts the Birdhead scream, cue 30 | Starts cue 30 |
| 7 | Requests 277 and 7, interrupts the scream and starts 7 | Stops the scream and starts both 277 and 7 |
| 22 | Starts the scythe retract, cue 276 | Starts cue 276 |

Both clips contain actual mixer samples. The native single-effect queue gives
the impact priority over the scythe's start. The port's simultaneous playback
is intentional. The staged trial also differs in victory music at update 15:
the Windows hit arms a pending death song, which the guest post-hit fixture
does not supply. The user-provided recordings and the earlier
[guard fall audit](temple-november-playtest.md#level-10-room-10-guard-fall-2026-12-06)
independently establish the normal scream and impact. The staged fixture
does not establish a victory-song omission.

### Shared Shadow route

Take the first 532 samples of the published human tape, through update
531, then append these decimal masks and repeat counts:

```text
0*2 2*1 1*6 2*6 1*6 2*6 1*6 2*6 1*5 0*20 2*23 1*32 0*9 8*7 0*5 4*32
```

The Prince stands in room 19 at 10/12. Both runs transform, settle at
2/4, visit room 7, return and crouch next to the body. Initially only
the guest showed pose 183 on the first human update, 666. Its GenCtrl
calls 6:0b5a via 6:071a, and 4:2618 runs AnimChar inside the reunion
before the normal 2:6372 call. Windows now runs the same first
animation step inside the shared reunion controller. The first
human pose is 183 in all four Temple route tests and in the level-14
reunion regression. Both take the actual stairs in human form on 694.
The corrected Windows replay with audio matches all 696 actor samples
from entrance through exit. The Kid masks match on each reunion update
666–671 in the 90×66 crop, including all 595 visible Kid pixels on 666.
The wider RGB crop retains scenery/color differences.

The audible baseline through 694 had 17 paired effect starts and two
paired song starts in the Shadow route segment. At transformation
update 576 both start effect 260 and song 290. The guest also requests
the turn cue 288, which Windows plays alongside the transformation as
part of its overlapping-effects policy.

## Other human paths and the ending

| Replay with PCM capture | Verified scope | Remaining comparison |
| --- | --- | --- |
| Level 11 ordinary entry | Both take the same 4,863-input tape through checkpoint 2 and exit room 24 on 4862. At the port's gameplay cadence there are 200 paired effect starts and four paired song starts. The audible guest uses the combat RNG alignment detailed below. | In a natural 16x capture the guest guard changes pose at 1652 and the Prince loses an extra HP at 1656, then dies and restarts. The aligned guest exits with 5/12 vs Windows 4/12. Its music after the supplied seed is conditional on that game RNG state. |
| Level 12 ordinary entry | Both complete the full 4,548-input tape and reach room 7. The comparison has 2,384 matching actor samples, 178 paired effect starts and 11 paired song starts. | The original still exits with one extra HP. Gate, combat and music changes after the first actor divergence require local alignment. |
| Level 13 ordinary entry | System 7 exits with 12/12 and checkpoint 1 at 3054. Insert 30 neutral Windows samples before source update 2743, after the audible altar death. Windows then also exits with 12/12 and checkpoint 1, at 3084. The aligned 312-update suffix has 142 matching actor samples. | The unmodified tape replays the crouch input while Windows is still recovering from the audible revival. Different guard exchanges and music lengths already separate the death and altar recovery timing. |
| Level 13 return and NIS 3 | The staged post-altar return runs the real stairs into level 14. Both start resources 25009, 10053, 10053, 10054, 10053 and 10053 in that order. The flight theme now plays into the Windows roof. | The requested moving fades intentionally change the shot timing. See the [NIS 3 notes](final-level-preparation.md#resting-pose-and-moving-fades-2026-11-21). |
| Level 14 approach and NIS 5 | The independent roof replay captures the window spell. Both start 31030, 10055, 31031 and 30500 in that order. | Compare the room music handoffs and combat from the chessboard to the palace, including the staged crystal seed. |
| Level 14 palace and NIS 11 | The real ending starts the same 14 cues in order. Both save Kid with 75 minutes and resume the introduction, beginning with 25010. | The inline dialogue effect offsets vary within the cutscene. The score UIs have their existing deliberate differences. |

Measure each scene relative to its first cue using guest ticks and the
Windows PCM cursor. NIS 3's last resource 10053 starts about 18.67 s into
the guest scene and 18.06 s into the Windows capture. The last NIS 5 cue
30500 starts at 8.48 and 8.64 s. The ending score music 30020 starts at
51.03 and 52.01 s. The three NIS 11 dialogue effects (29100) use the
same resource. The three captured bedroom/panel shot groups have 350
matching RGB images in the audio replay. The first bedroom comparison
image still differs. The existing cutscene comparisons and score UI
choices are documented in the [Flame campaign](flame-campaign-visual-replay.md).

Sampling the Windows script on its game clock separates scene timing
from the wall-clock capture. Relative to the first cue, the three
remaining NIS 5 cue offsets are all two Macintosh ticks earlier on that
clock. In NIS 11 the 29100 effects are about ten ticks later, while the
last score music is about 21 ticks earlier. Those are the remaining
timing cases to isolate from the SDL and Sound Manager playback clocks.
The first dialogue animation at 15:3dea follows music marker 97 at
15:3dac and the dissolve at 15:3dba. The next scene waits for marker
98 at 15:3e0e. Compare those boundaries separately from PCM wake-up
and completion times.

Windows previously stopped music on loading level 14, roughly 22
seconds into flight resource 25009 (prepared length 30.05 seconds).
The System 7 roof tape keeps 25009 active and replaces it with 31030
inside NIS 5. The normal Windows NIS 3 completion now keeps the
playing channel across the load. A staged live run begins at the
post-altar return, enters the roof in mode 13 with 25009 active, and
continues through the window spell into room 4. The mixer preserves
25009 at the level cut and replaces it with 31030 without restarting
25009. The regression checks retention of the playback position and
that skipping the flight clears its theme.

### Level 11 combat RNG alignment

The scene state through the first duel setup uses the usual entrance and
seed 1. Pass `--pose 50 --seed-at 1652 579642951` when building the guest
observer. The supplied value is the game RNG word at the preceding draw
in the published shared route's native trace. This single write at the
frame boundary preserves the existing movement tape through the room-23
fight. The guest Sound Manager, subsequent random numbers, both fights,
traps, room cuts and exit execute normally. The complete comparison with
the early Windows audio capture has 1,421 exact actor samples, with the
first player X difference at 214 and both exits at 4862. This replay
measures sound under the aligned combat state. The unmodified 16x
recording remains the natural-audio control for the first duel.

On level 11, at updates with matching actor samples, 42 additional
Windows effect starts have a native request on the same update. Five
have one within three updates. The remaining one is footstep variant
295 at 1639, where the original plays 294. On level 12 all 77
additional Windows effect starts at matching actor updates have the
same native request on that update, including sword effect 14 at 660.
The native single-effect queue discards that cue in favor of 11.
Across the aligned level-13 return, 44 of 54 differing start updates
contain a footstep on both games with opposite variants 294 and 295.

## Checkpoint and retry coverage

The existing [Shadow retry traces](temple-shadow-body-loss.md#space-through-the-original-event-loop)
compare the preserved Macintosh event loop with the Windows checkpoint
and entry fallback. The focused run exercises the four Temple checkpoint
admissions, loading and pressing Space after a genuine Shadow death
with and without a checkpoint, and the final-level full-bank and retry
cases. It also checks the Windows save during the final palace controller
and the reset of final magic when reloading a checkpoint. Those fixtures
use supplied checkpoint/actor placement or audio endpoints where the
linked ledgers describe them. The real-audio level-13 replay captures
the separate scripted altar recovery.
The audible Temple death and revival use the same music sequence (188,
254, 251, 252). The original starts these at 2511, 2616, 2655 and 2736.
Windows starts them at 2529, 2627, 2666 and 2748, before the inserted
neutral wait. These are replay update numbers rather than a comparison
of the same living guard and actor state on every update.

## Reproduction

Use the local System 7 reference disk and tape preparation in the
[Temple replay instructions](temple-human-comparison.md#reproduction).
Build a new observer per level. Keep the disk images, ROMs and generated audio
under ignored `rendered/`.

```powershell
$root = 'rendered/audio-parity'
.venv/Scripts/python.exe -m tools.prepare_temple_route_observer 10 $emulatorSource "$root/observer10" --pose 15 --audio
make -C "$root/observer10" CC=gcc WINDRES=windres MDRV_HIFI=1
# Copy the ROM, private disk, tape and built EXE to mac10.
$guest = (Resolve-Path "$root/mac10").Path
Start-Process -FilePath (Join-Path $guest 'minivmac-dx.exe') -WorkingDirectory $guest -WindowStyle Hidden -Wait
.venv/Scripts/python.exe -m tools.replay_temple_human replay 10 "$root/windows10" "$guest/palace-trace.txt" --audio
.venv/Scripts/python.exe -m tools.compare_replay_audio 10 "$guest" "$root/windows10" "$root/paired10" 0 0 557
```

For the fall observer add `--birdhead-fall`, use a tape of 30 neutral
samples and record Windows with `tools.replay_temple_human birdhead-fall`.
Pass `0 0 30` to the comparison. The raw traces retain requests, stops
and callback timing. The comparison exports aligned WAVs and compares
start events by resource ID and update. Confirm input and actor continuity
with the separate gameplay comparer before attributing cue differences
to the audio system.

For level 13 add `--through-death --neutral-at 2743 30` to the Windows
replay. Compare the prefix with `0 0 2743` and the suffix with
`2743 2773 312`. The [Flame campaign reproduction](flame-campaign-visual-replay.md#reproduction)
accepts `--audio` on both observer preparation and the Windows
`return`, `roof` and `ending` capture commands.
The continuous flight-to-spell check runs `temple_return` and then
`WholeRouteTests.play_moves(harness, ROOF_ROUTE)` in the same harness
and audio capture, keeping the roof entry produced by the flight.

## Validation

The first focused run passed 230 cases. Substituting the old routines
rejected all four Temple stair music subcases, the slot-zero Birdhead
victory count and the level-14 first reunion pose. The pre-flight-fix
slow import and frame-cost tests also passed when run serially.

The flight regression rejects the old level-load music reset. The
final shared-desktop discovery ran 5,054 cases with 5,041 passes and 13 skips (ten
exclusive-desktop, two opt-in slow cases and one other prerequisite).
Dependency, Ruff F/E9, recovery-catalog and whitespace checks passed.
