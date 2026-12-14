# Level-nine horse transition repair (2026-11-04)

Scope: the upper-column leap, NIS 2 and the first playable room after the
ride. Temple mechanisms and later levels are outside this repair. The user's
`Macintosh Horse cutscene.mp4` and `Port Horse cutscene.mp4` show the same
intended route, with different initial positions and input timing.

## Findings and changes

The existing CutChar trigger works in the supplied port recording. Native
`6:4a68-4ad6` requires facing left, drawn left <=191 (scene -16), level9,
native room8 (port7), row0, pose41. Its caller supplies the drawn bounds and
current actor state. It increments a5-0x4f92 instead of cutting into native
room2. NIS 2 supplies the fall onto the horse. Preserve this trigger; an
additional collision trigger on the horse's floor would change the route.
The new integration regression runs the actual jump and actual scene player,
then enters level10 room22, without substituting a fake scene callback.

The desert shot's long empty hold was an importer error. `NISTemple 15:615e`
calls PlayTheAnimation for ANI25012, with TransFunc5. `15:654a-6552` returns -1
when the music marker a5-0x1f6e >=97; this permits **early termination**.
Independently, runScript opcode0 clears the animation's running word
(`16:099a-09a4`), and PlayTheAnimation tests isRunning at `16:14c4-14d0`
(`16:078a-0796`). The caller proceeds on a normal script end. There is no
subsequent WaitMusicCue(97). The previous exporter inserted one anyway.

Remove that synthetic cue. Existing `kind: temple` imports are normalized
on read by removing only cue97 with source PC0x615e; genuine cues elsewhere
and other scene programs are preserved. Fresh exports and normalized old
exports were compared: the same 5,037 operations, exactly. No resource or
audio reimport is needed. The local nominal scene duration falls from
43.6996s to34.4653s, removing9.2343s of empty scenery. This is the portable
player's nominal clock, not a measurement of Macintosh event-loop stalls.

The moving desert layers also reached the HUD strip, leaving fragments of
rocks visible underneath later shots. The initial unused right edge could
turn white when palette entry1 changed. For NIS2, initialize the offscreen
to black index255, constrain shape drawing to the510x365 picture and retain
a black status strip. SetGameRect `17:1ada-1af4` supplies width510; the game's
picture is365 rows and the recorded NIS has a black HUD area. Other scene
programs retain their existing drawing bounds and status behavior. This is
presentation containment; it does not certify native dirty-rectangle unions
or rasterization.

The red horse at the end of NIS2 disappeared on the first gameplay frame
because only level9's statue was drawn. GetHorsePtInPlane `3:45a0-45e8`
returns a5-0x4af2 for level10, room22, plane1 when a5-0x5000=-1: top-left
(74,198). DrawHorse `3:468a-46d2` uses Prince SHAP25360, masked, unmirrored
outside level9. Palette selection `3:1058-1076` loads Prince CTBL25361 at1.
The back/front drawing-list admission is `3:23e4-2414`. Draw this statue in
the arrival room's front layer, including its global actor mask. It remains
visible after the dismount and in front of a Prince who walks back behind it.
NIS2's animated last shot continues to use its own exported horse frames.

## Independent original-code check

Run from the worktree root, using a read-only sibling recovery directory:

```powershell
.venv\Scripts\python.exe -m tools.probe_horse_scene --source ..\PoP2-Mac-Code-Recovery --output rendered\horse-native.json
```

`tools.probe_horse_scene` executes original CODE16 runScript `08ee-0ada`
against all five original TempleNIS SCRPs, comparing layer IDs, positions,
flags, intervals, sound events and running state to the portable decoder.
There are338 incremental calls, including five terminators, with no
mismatches. This is independent execution of the decoder's source rules;
the port's decoder is the comparison target, not the native implementation.

| ANI | Displayed frames | Nominal ticks | Running after terminator |
| --- | ---: | ---: | --- |
|25011|64|384|false|
|25012|76|456|false|
|25013|46|276|false|
|25014|94|564|false|
|25015|53|318|false|

Sixteen original TransFunc5 calls cover frames0/1/76/77 and music markers
0/96/97/98: returns0 before97 and -1 from97, independently of frame. One
original GetHorsePtInPlane call confirms the arrival point. The level9 and
level10 fixture headers are checked against original LEVL2008/2009.

Supplied endpoints: constructed animation objects, handles and vtables;
HLock/HUnlock no-ops; virtual sound/notify methods record commands; TransFunc5
flip, copy and palette calls are inert sinks; callback frame/music globals;
arrival plane1 and global -1. No native drawing, synthesis, Resource Manager,
maintain/event-loop timing, full PlayTheAnimation or FrameAdv replay runs in
this probe. The earlier-music-marker abort is checked as a native callback
rule, but the portable export still follows the finite script under ordinary
imported music timing.

## Regression and visual verification

`tests.test_horse_scene` checks old-import compatibility, the desert-to-canyon
cut, every frame's black margins, statue continuity and front occlusion, and
the full jump/scene/level10 handoff. On unchanged08264a4, four methods reject
the old behavior (442 failing subcases); the route integration method already
passes, confirming that this report did not require replacing CutChar.

The recordings were inspected as frame sheets and the portable scene rendered
offscreen before/after. The final statue's visible pixels match Prince
SHAP25360/CTBL25361 in the scene and the playable room (accounting for the
game viewport's one-pixel room origin). No live game/emulator, physical input,
user settings/save changes, original-resource writes or release build.

Full shared-desktop discovery in a worktree-local Python3.10 environment:
3,411 tests, OK, ten explicit exclusive-desktop skips (680.2s). Fresh-import
GUI cancellation and completion both pass. Dependencies, Ruff F/E9, recovery
catalogue and whitespace checks pass. The preliminary focused command had
one misspelled module name (`test_throne_scene` instead of `test_throne_room`);
full discovery includes the correctly named module. The local report retains
ordinary Tk theme-destruction messages and Pillow deprecation warnings; no
test failures. Publication commit is recorded in the local handoff.

Remaining limits: no complete audio waveform/timing or native pixel parity
claim; later temple work remains deferred.

## Follow-up: continuous leap, music and doorway (2026-11-04)

The user requested three further adjustments after ca72756, and supplied a
marked still of the distant temple entrance. These are presentation choices;
they do not change the recovered CutChar trigger or claim native equivalence.

The first leap still paid for `IntroAssets('temple.json')` on the gameplay
thread, then waited another gameplay tick and any current effect through
`LevelExit(None, 0)`. One local cold preparation measured 196ms for assets
and 8ms for the initial player, excluding rendering and effect completion.
Prepare/cache NIS2 assets while binding level9 instead. On the horse trigger
tick, stop the remaining gameplay phases and enter/render NIS2 immediately.
The user explicitly requested removal of the initial delay, so this bypasses
the native current-effect wait at `2:6134-6168`. Other level exits retain
their gates. No per-frame animation intervals are shortened.

There are two different songs. Native `7:37d6-3836` requests game song292
(`Chasm.mmf`) on entering level9/native room16 with column >=9. NIS2's
`TransFunc6 15:6580-6596` starts scene song25006 (`ToTempl2.mmf`) at frame2
of ANI25013, while the chasm is still empty. The first follow-up3092b9d
misinterpreted the request and moved Chasm into the scene. The user corrected
that interpretation, heard an18s ToTempl2 preview and explicitly approved it.

The current port keeps both gameplay hooks: Chasm292/room16 and the
Horse185/room2 one-shot. It delays the original ToTempl2/scene25006 until
335ms before the takeoff pose: ANI25013 frame34, Horse SHAP25333 (exported725333).
The music starts at16.922598s; the takeoff picture stays at17.257598s.
Frames1-29 are the empty establishing view, and frames30-33
the approach. The earlier riding theme keeps its existing ending and is
not restarted. Scene audio uses its existing banked metadata/WAV, with no
game-song metadata dependency, resource reimport or new synthesis.

For ANI25014, the marked entrance's inner right edge is picture x362. Apply
a temporary drawing clip with right362 for this shot, leaving its saved
background untouched. The horse disappears progressively behind that jamb,
including the Prince and tail, rather than drawing across the facade.
Restore the 510x365 picture clip before the next shot so the arrival/dismount
and red statue remain intact. The original ANI header's rectangle is
`(top231,left0,bottom365,right365)`; the requested x362 alignment is a port
presentation decision, not an independently recovered native raster bound.

All adjustments occur when reading a `kind: temple` program. Both an older
temple.json and a fresh export therefore receive them without changing the
preserved extraction data or requiring resource reimport. Tower, carpet,
throne and tree programs do not receive these adjustments.

Regression checks exercise the real running jump with a current effect
that reports busy, forbid asset construction during the leap, follow the
ride into level10, check all46 canyon frames for the music trigger, and
compare all94 distant-entry frames against the saved backdrop past x362.
They also require intermediate visibility followed by complete occlusion.
The room-entry regression asserts the native Horse185 and Chasm292 requests;
the cutscene regression requires scene25006 exactly once335ms before takeoff and
rejects game292 throughout the ride. The scene's nominal duration remains
34.465319s. A second local timing sample
measured228ms of preparation moved to loading and7ms for a prepared player;
these samples exclude rendering and are not a hardware-wide latency claim.
Offscreen frame sheets confirm the marked jamb and gradual disappearance.
The user reviewed the before/after GIF and explicitly approved this entrance.

For easier playtesting, the user also requested the upper platform when
choosing level9's Room8 in the development menu. Give the existing safe-entry
selector preferred row0 only for level9/port room7. The selected floor is
column3 (x183), facing left. A regression idles there without falling, and the
real ride integration test now starts from this actual menu entry. Campaign
entry data and ordinary movement/physics rules are unchanged.

The first follow-up3092b9d passed82 focused tests and full shared-desktop
Python3.10 discovery3413 tests in642.705s, with ten explicit exclusive-desktop
skips. Its current-effect-wait and scheduling changes remain unchanged by
the subsequent music correction and development-menu entry preference.
The correction passes222 focused horse/arrival/ruins/development-entry/menu/
cliff/audio/carpet/throne tests, no skips (39.067s), plus dependencies, Ruff
F/E9, catalogue and whitespace checks. Its three changed regressions reject
3092b9d (16 failing cases, no errors). An AudioEngine recording sink resolves
ToTempl2 to `scene-0-25006` on the music bus at17.257598s, with no292 request
in the cutscene; the complete scene still lasts34.465319s. Full discovery was
not repeated for these audio-presentation and development-menu changes.
No live user game/emulator, focus/input, user saves/settings, source-resource
writes, source-assets import or release build was used.

### Music fine alignment after the user's frame comparison

The user compared the port and Macintosh in Premiere with60fps timecode.
Their initial "5ms" meant five video frames (about83.3ms); they explicitly
allowed85ms for the adjustment. Advance the existing cue by85ms relative to
fe0828e. Split ANI25013 frame33's six-tick wait into two waits surrounding the
sound call. Their sum remains six native ticks, so the picture stays on its
original deadline. No scheduler, source waveform, frame interval or inter-shot
hold changes are involved. This remains an approved presentation alignment,
not a recovered native music-onset claim.

A complete old/new interpreter trace compared4,642 visual/control operations,
including2,304 copy/game-room snapshots with matching pixel hashes and times.
Every other sound retains its timestamp. Only scene25006 moves from
17.2575980815s to17.1725980815s; duration stays34.4653187119s. These are nominal
scene-clock values, not an independent audio-device/capture latency measurement.
The regression checks no ToTempl2 call before the new deadline, its single call
at it, the unchanged approach image through the remaining85ms, then the
original takeoff image deadline and total duration.

Focused horse/level9/arrival/intro/audio/carpet/throne/tree/discovery suites:
196 tests OK, no skips (24.667s). Dependencies, Ruff F/E9, catalogue and
whitespace checks pass. The new timing regression rejects fe0828e (one failure,
no errors). Full discovery was not repeated for this scene-program
timing-only adjustment.

The user subsequently requested another15 video frames at60fps, i.e.250ms
in addition to the85ms alignment. Current total lead is335ms. Walk backward
over the earlier waits of ANI25013, then split frame30's wait around the
sound call; the other waits and all visual operations remain in order.
This moves only ToTempl2 from17.1725980815s (10a5085) to16.9225980815s.
The new complete old/new trace again matches4,642 visual/control operations,
2,304 copy/game-room snapshots and their pixel hashes/timestamps, and every
other sound timestamp. Total scene duration remains34.4653187119s.
Focused horse/level9/arrival/intro/audio/carpet/throne/tree/discovery checks:
196 tests OK, no skips (23.300s), with dependencies/Ruff/catalogue/whitespace
checks passing. No full suite rerun for this scene-program-only adjustment.

## Approved ending into temple gameplay (2026-11-04)

After the temple music preparation, the user approved an improvement over
the original hard stop: retain the horse theme during the first roughly9s
of level10, soften its ending over1-1.5s, then fade ambience in over1s.
Gameplay and picture timing remain immediate. The335ms lead, doorway x362
and upper Room8 development entry stay unchanged.

ToTempl2's prepared WAV is31.546s long, but has audible content only to about
26.2s. At scene end it has played17.542721s. Waiting for the full WAV would
insert several seconds of silent padding before temple ambience. Instead,
the mixer makes an in-memory variant: last sample over a-60dBFS peak threshold,
100ms release padding, and a raised-cosine fade over the final1.25s. Its
duration is26.279875s, leaving about8.737s at arrival. The source waveform,
MIDI, manifest and imported resources are unchanged.

Natural NIS2 completion explicitly asks the audio engine to retain song25006
and forwards keep_music into level10 loading. The existing foreground-song
protection keeps ambience from interrupting it. When it ends, the first
ambient cue receives a one-shot1s PCM fade in. There is one music voice, so
themes do not overlap. Later ambient cues use their original waveforms.
Other foreground requests can interrupt normally and consume/cancel the
pending fade. Skip and ordinary restart/load/warp resets do not retain it.

Both envelopes are baked into temporary Sound buffers; no frame-volume timer,
user-volume override, background thread or extra gameplay wait is introduced.
Pausing the mixer freezes the sound and its envelope together. Effects,
mechanism voices, other scenes and normal reset defaults keep their existing
behavior. NIS6's callback remains unchanged; NIS2's completion callback now
accepts the explicit keep_music flag.

Regression scope includes PCM endpoints/channel balance/untouched samples,
the real SDL dummy mixer's retained sound and faded ambient buffer, actual
NIS2-to-level10 completion, pause, natural-ending handoff, a single ambient
fade, skip, restart and foreground interruption. The deterministic clock
supplies the transformed duration; the separate SDL check verifies the actual
PCM buffer and duration. No live user game/emulator/audio-device capture or
native Sound Manager equivalence is claimed. A local preview uses the
remaining ending followed by Temple1A; gameplay still chooses its normal
random pool member.

Focused horse/music/arrival/audio/carpet/throne checks pass147 tests with no
skips (21.700s). Both the natural-completion and real SDL-buffer regressions
reject cf003f8 (two failures, no errors). Preparing the first faded ambient
buffer took about2ms in one local dummy-mixer sample using the longer
Temple2F cue; this is not a general device-latency guarantee.
Full shared-desktop discovery with worktree-local Python3.10 passes3425 tests
in660.564s, with ten explicit exclusive-desktop skips. Fresh GUI import
cancellation and completion both pass. Dependencies/installed assets, Ruff
F/E9, recovery catalogue and whitespace checks pass. Existing Tk theme and
Pillow deprecation messages remain in the local log, with no test failures.

## Developer playback access (2026-11-04)

The user requested direct access through Developer Tools. F3 -> Playback ->
After Level 9 now contains Mounting the Horse, Desert Ride, The Great Leap,
Temple Approach, Dismount and Temple (level 10 gameplay). Existing groups and
indices remain unchanged; append the new group after After Level 3.

The five scene bookmarks use the normalized program and original coordinator
call-site PCs, so the 335 ms music lead and doorway clipping are the same as
the campaign. Playback constructs level 9's own state, then starts the actual
NIS2 player at the selected operation. Natural completion enters level 10 and
uses the approved retained-theme/fade handoff. Direct Temple selection loads
level 10 normally. Current-part tracking recognizes the horse movie and its
arrival. Seeking to another sequence discards its unfinished story callbacks.

As with the existing movies, construct a sought scene silently and attach
audio only for its active cues at the correct offsets; do not briefly play
the opening theme when selecting a later shot. Gallery snapshots use private,
silent players and the existing code/asset fingerprint cache. Live actors,
scene clock and random state remain unchanged while browsing. No imported
artwork or cache files are committed.

Focused navigation/horse playback/gallery/development menu/discovery/attract/
music/horse/arrival suites pass 148 tests, no skips (55.748s). New gallery and
playback regressions reject f589d2f (two failures, no errors). An offscreen
gallery render verifies all six thumbnails and labels. The existing exact
catalog expectations were extended for the requested new group/stage; the
horse stage deliberately prepares its own level 9 combat bank while playing
through the common story player. Full discovery was not repeated for these
development-playback/UI changes; ordinary campaign timing remains unchanged.

## Shorter outro and interior reveal (2026-11-04)

After listening, the user found the retained 8.737s of horse music too long
after arrival, and requested a fade-in for the interior dismount shot after
the distant entrance fades to black. Both are deliberate port improvements.

Cap the in-memory ToTempl2 variant at 19s from its approved onset. With the
unchanged 16.922598s onset and 34.465319s movie ending, this leaves 1.457279s
in gameplay. The final 1.25s raised-cosine fade and first ambience's one-shot
1s fade-in remain. Earlier samples, source audio files, manifest and user
volume are unchanged. The actual scene/SDL duration regression constrains
the retained tail to 1.4-1.6s, so later picture/onset edits must reconsider
this cutoff rather than silently lengthening the handoff again.

Normalize the interior shot on read: after drawing the complete first pose
and before its first wait, add `fade_in_all(0x40001)`. It captures the current
palette, starts it at black, and uses the existing linear palette transition
for 25 Macintosh ticks (0.415645s). Include all current entries, particularly
the room's direct palette and Prince's palette-at entries; loaded tables
alone would leave parts of the image bright. This reveal is nonblocking:
the horse and Prince animate while fading, and every picture deadline and
the movie's total duration remain unchanged. Existing fades keep their
behavior. No resource reimport is needed.

Developer previews advance animated reveals through their transition deadline
within the current bookmark. Stopping at a fixed operation would stall at
the first animation wait and cache a black Dismount thumbnail. Blocking
reveals still stop before following text/animation changes. The existing
whole-gallery visibility/isolation checks cover both paths.

An offscreen six-frame sheet and GIF verify black, quarter, half, three-quarter
and full brightness while the rider keeps moving. A short audio preview uses
the last 2s of the movie, the 1.457s tail and Temple1A's fade-in; the gameplay
ambient pool remains random. Two new regressions reject a5a3b5f (two failures,
zero errors). The earlier room-arrival expectation of an immediately visible
palette is intentionally replaced by black followed by the revealed room;
the indexed scenery and arrival state assertions remain.

Focused movie, scheduling, gallery, navigation, development menu, music,
audio integration and arrival suites: 339 tests OK, one explicit exclusive-
desktop skip (149.295s). Fresh-import GUI cancellation/completion pass
(6.3s/63.5s), maximum heartbeat gap 0.094s. Dependencies/installed assets,
Ruff F/E9, recovery catalogue and whitespace pass. Full gameplay discovery
was not repeated: this is a NIS2-only presentation change, with existing
movie deadlines, gameplay scheduling and audio arbitration unchanged.

### Overlapping the first temple song (2026-12-14)

The previous handoff waited for ToTempl2 to reach silence before starting
the next fade. On natural completion the first eligible level 10 room
request now plays alongside the retained voice. The ride still starts
at 16.922598 s, the movie ends at 34.465319 s and the same 19 s PCM
version of the ride finishes about 1.46 s later. Its final 1.25 s fade,
scene markers, room selection and picture deadlines are unchanged.

The Macintosh ride decays after its accent near 17.5 s. Sound Blaster and
MT-32 have a further attack around 18 s. The incoming raised cosine lasts
1 s on Macintosh and 1.25 s on those cards. A late start shortens the rise
to the remaining tail, with a 350 ms minimum to avoid a sudden entrance.
PC Speaker's room cues are silent and wait for the full ride to finish.
This is a presentation choice in the port. No imported files change.

The mixer keeps the existing ride channel and uses another for the temple.
On a live soundtrack change each gets its own 150 ms crossfade. The temple
song maps relative progress while the ride keeps its absolute position.
The new room recording resumes its entrance curve. Pause, mute, reset and
foreground interruption cover both voices. Skip and direct level loads
still bypass the overlap. Standalone replay ends with the movie.

Checked the 16 first-room choices (200–215) on the three audible banks
with the imported samples. With a 50 ms load the median RMS across 500 ms
centred on the ride's end was −34.5, −33.4 and −34.4 dBFS (Macintosh,
Sound Blaster, MT-32). The previous sequential envelopes gave −66.6,
−59.8 and −62.9 dBFS even without a scheduling gap. These measure a
specific mix at full volume. The rests within each recording remain.
See `tests/test_music_transition.py` for the campaign, SDL and switch tests.
