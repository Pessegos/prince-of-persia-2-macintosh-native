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

### Shadow entrance controls on levels 11–13

Each level starts at 12/12 with seed 1 and takes the same 83 inputs
from its ordinary entrance. The start plus all 83 actor samples agree
per level. The actor turns into the Shadow at 42, finishes draining
to 4/4 by 62, and reunites at 69. The merged Prince stands at 4/4
at the end. On each level, both play the turn cue 288 at 18, 24, 30
and 36, then effect 260 and song 290 at 42. The original requests
288 at 42 as well. Windows plays it alongside 260. Both return to
ordinary Temple ambient music when 290 finishes, with a different
selection at native 58 and Windows 59. Windows also selects an
ambient track on the first update of this capture. The guest's
initial music is already running before the input window starts.
The paired PCM has signal in all six clips. The full routes and
the controls for Shadow state, traversal and persistence are in the
[Temple Shadow comparison](temple-shadow-comparison.md#windows-implementation-and-mixed-clears).

## Other human paths and the ending

| Replay with PCM capture | Verified scope | Remaining comparison |
| --- | --- | --- |
| Level 11 ordinary entry | Both take the same 4,863-input tape through checkpoint 2 and exit room 24 on 4862. At the port's gameplay cadence there are 200 paired effect starts and four paired song starts. The audible guest uses the combat RNG alignment detailed below. | In a natural 16x capture the guest guard changes pose at 1652 and the Prince loses an extra HP at 1656, then dies and restarts. The aligned guest exits with 5/12 vs Windows 4/12. Its music after the supplied seed is conditional on that game RNG state. |
| Level 12 ordinary entry | Both complete the full 4,548-input tape and reach room 7. The comparison has 2,384 matching actor samples, 178 paired effect starts and 11 paired song starts. | The original still exits with one extra HP. Gate, combat and music changes after the first actor divergence require local alignment. |
| Level 13 ordinary entry | System 7 exits with 12/12 and checkpoint 1 at 3054. Insert 30 neutral Windows samples before source update 2743, after the audible altar death. Windows then also exits with 12/12 and checkpoint 1, at 3084. The aligned 312-update suffix has 142 matching actor samples. | The unmodified tape replays the crouch input while Windows is still recovering from the audible revival. Different guard exchanges and music lengths already separate the death and altar recovery timing. |
| Level 13 return and NIS 3 | The staged post-altar return runs the real stairs into level 14. Both start resources 25009, 10053, 10053, 10054, 10053 and 10053 in that order. The flight theme now plays into the Windows roof. | The requested moving fades intentionally change the shot timing. See the [NIS 3 notes](final-level-preparation.md#resting-pose-and-moving-fades-2026-11-21). |
| Level 14 approach and NIS 5 | The roof replay captures the window spell and continues across the chessboard, crystal room and gargoyles to room 8. Both start 31030, 10055, 31031 and 30500 in that order. The room 7 flask plays its recovery song. | The successful passages use the supplied crystal seed and late upper-landing alignment described below. |
| Level 14 palace and NIS 11 | The real ending starts the same 14 cues in order. Both save Kid with 75 minutes and resume the introduction, beginning with 25010. | The prepared MIDI clock and System 7 take different amounts of time to reach later markers. The score UIs have their existing deliberate differences. |

Measure each scene relative to its first cue using guest ticks and the
Windows PCM cursor. NIS 3's last resource 10053 starts about 18.67 s into
the guest scene and 18.06 s into the Windows capture. The last NIS 5 cue
30500 starts at 8.48 and 8.64 s. In the baseline ending capture the
score music 30020 starts at 51.03 and 52.01 s. The existing cutscene
comparisons and score UI choices are documented in the
[Flame campaign](flame-campaign-visual-replay.md).

Sampling the Windows script on its game clock separates scene timing
from the wall-clock capture. Relative to the first cue, the three
remaining NIS 5 cue offsets are all two Macintosh ticks earlier on that
clock. Their intervals from the first effect agree to the guest tick.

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

### Level 14 room music and the upper flask

Compare the audio at the aligned gameplay samples from the
[roof-to-palace replay](flame-campaign-visual-replay.md#nis-3-the-roof-and-the-path-to-the-palace).
The successful crystal route supplies RNG seed 1 at the room-5 join
and repositions the guest in room 7 after update 3477. The initial
Crystal theme starts at the same room-6 entry. After the first
false-Prince fight, Windows restarts it 21 updates earlier. The room
watch tests whether the track is still busy. That first performance
lasts 36.18 s in the guest trace, and the prepared track is 34.77 s.
The next warp and its JafPoof song start one update earlier on
Windows, with the same cue 260. In three aligned strikes in room 6,
the guest requests both
cues 31 and 260. Windows mixes both and System 7 starts only 260.
At the spell's end, the original queues cue 14 and ChessRm inside
NIS 5, then starts them as 30500 ends. Windows starts ChessRm during
the spell's closing wait and cue 14 on returning to gameplay. Both
start Escher in room 8 after the upper join.

At the small flask in room 7, actor, pose and inputs agree. The
original plays the drink effect 23 on update 3313, then the short
Drink1 song 24 on update 3322 when the healing event runs, even at
12/12. DoPickupEffect 4:4640–465a goes straight to the AddSong call
at 4:4654 when current life equals maximum life. The Windows potion
controller generated the request, but environment 6 never drained
that queue. The shared dispatch now submits it for any environment
with the cavern scenery state. The regression picks up the room-7 flask
through the normal
controls, checks the heal, and verifies that the effect and song reach
the mixer in order and that the song queue drains. In the repeated
roof capture, both starts align on the corresponding updates. Windows
plays effect 23 at script update 1426 and song 24 at 1435.

### Level 14 palace footsteps during Shadow play

Run the staged palace tape from room 8 through the Flame cast, burn and
victory. Both games start effect 260 and transformation music 290 at
44, the casting song at 162, the cast effect at 164, and the impact
effect 289 and palace music at 183. The native Escher restart at 60
follows the short transformation song. Windows restarts at 61.

The earlier Windows capture lacks six audible steps from Jaffar at
116, 120, 127, 129, 133 and 135. A focused guest replay observes
CODE 4:3118, the call from AnimCharTap to AddSound, with the working
actor type at a5−0x504e and the cue on the stack. All six calls come
from type 6. The guest also requests type-6 steps at 44, 48, 52 and
113 while another effect occupies its single channel. Windows had
forwarded Jaffar's sequence effects through the Prince, whose
type-1 audio filter discarded them. His effects now drain under his
own actor type, with the active bank retained for audio when he
crosses into the adjacent physical room.

The repeated Windows PCM contains a step on each of the six formerly
silent updates. Four use the other member of the alternating pair
294/295, whose initial counter phase depends on the preceding steps.
The extra Windows starts at 44, 48, 52 and 113 have the corresponding
type-6 requests in the native trace. This is the existing overlapping
effects policy. The replay still reaches the epilogue on update 195.

### Level 14 epilogue marker and picture cut

The ending observer with `--audio` records `music_marker` at CODE
16:208a and the entry and return of the first two marker waits in
`ending_boundary`. On a fresh ending run, 30010 starts at tick 1763.
The marker 97 callback writes its value at 1929. The wait at 15:3dac
returns and 15:3dba enters DoDissolve (15:2bda) without a dissolve
table. It goes through the full-picture copy at 15:2c06 and returns
at 15:3dbe. ANI 30002 and its effect 29100 start at tick 1929 too.
The following two 29100 starts are at +54 and +84 ticks. The next
wait at 15:3e0e ends at marker 98 and starts voice 30001 at tick
2165. The observer changes no program state in these waits. The
ending replay uses the same supplied palace placement and score
input as the documented visual pass.

Windows used a synthetic dissolve table and delayed all three 29100
starts by 15 ticks. NIS 11 now uses the existing direct-copy path.
The first effect starts on marker 97 and the rest keep the original
54- and 84-tick intervals. The first is 164 ticks after song 30010
on the Windows script clock, versus 166 in both guest captures. The
fresh Windows recording matches all 351 animation copies against
the original comparison guest. The separately instrumented guest
yields 346 of 351 exact pairs. All five RGB differences around the
late epilogue fade were present with either Windows build.

The System 7 marker callbacks arrive 166, 402, 823, 1361, 1512
and 2487 ticks after the start of 30010 in the instrumented run.
The Windows scene uses the markers in the imported MIDI at about
164, 394, 804, 1329, 1476 and 2424 ticks. This changes absolute
dialogue and score-music offsets even though the same cues follow
each marker. The score theme also lasts about 14.53 s on System 7
and 14.12 s in the prepared sample. The port retains the cue
markers of its own soundtrack and the established host synthesis.
The PCM cursor is reported separately from the script clock because
it includes device buffers and capture execution time.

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

### Level 13 voluntary transformation with the Flame

Continue the live altar recording through native 2872 / Windows 2902.
Both begin the new input segment in room 13 at X550 native, Y226,
pose 15, facing right, mode 13 and 12/12. The next 63 actor samples
agree. On native 2915 / Windows 2945 they transform, beginning cue
260 and song 290, then settle at 4/4 with the Flame active. Windows
layers the native turn request over the transformation, as in the
other Shadow recordings. Ordinary ambience resumes when 290 ends,
one update earlier in the guest with a different track selection.

The first Down at native 2936 / Windows 2966 is a ledge control.
The guest's StairClimbing path selects the ledge descent SEQS 68
at 6:0f3e–0f48 before the crouch call at 6:0f4e. It draws pose 148
at X562, drops to the next row and falls out of the map. The port's
standing Down checks for reunion before checking the ledge. It lies
on the body and returns as human at Windows 2972, still carrying the
Flame at 4/4. The comparison retains that reunion priority. A paired
reunion at this specific body would need a stable approach from the
supported side before pressing Down. The ordinary paired reunions
and the full Windows Flame-bearing clear are covered in the
[Temple Shadow comparison](temple-shadow-comparison.md).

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
`2743 2773 312`.

For the Shadow entrance controls on levels 11, 12 and 13, use this tape.
Each pair is the decimal input mask and its repeat count. Use `--pose 50`
for 11 and 12 and `--pose 15` for 13. Compare `0 0 83`.

```text
2*1 1*6 2*6 1*6 2*6 1*6 2*6 1*6 0*20 8*10 0*10
```

For the Flame-bearing room-13 control, take the first 2,873 samples of
the level-13 human tape. Append the entrance tape above with its Left and
Right masks exchanged because the Prince faces right after the altar.
Use the same 30-sample Windows wait and compare `2873 2903 83`.

The [Flame campaign reproduction](flame-campaign-visual-replay.md#reproduction)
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
flight validation ran 5,054 cases with 5,041 passes and 13 skips.
A focused follow-up passed 128 cases across the palace replay, final
path, Jaffar, copies, route and audio. The epilogue and flask
regressions reject the old dissolve and missing queue dispatch. The
palace audio regression rejects the old routing through the Prince.

Final shared-desktop discovery used `tools.run_tests --jobs 3` with
`POP2_SHARED_DESKTOP=1`. It ran 5,056 cases in 428 seconds, with
5,043 passes and 13 skips. The skips cover ten exclusive-desktop
cases, two opt-in slow cases and one other prerequisite. Dependency,
Ruff F/E9, recovery-catalog and whitespace checks passed.
