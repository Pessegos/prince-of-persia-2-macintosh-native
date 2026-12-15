# Gameplay Audio

Temple gameplay music is prepared as of2026-11-04: bank2's36 ambient/combat
tracks and11 associated temple songs. The previous importer retained their
MIDI files but omitted their WAVs. See [temple music](research/temple-music.md)
for the bounded fix, existing native selection rules and validation. This
does not change the horse scene's music-ending policy.

The [Temple and final-level audio replays](research/temple-final-audio-comparison.md)
record the original System 7 audio dispatcher and emulator PCM alongside
the Windows mixer. The Temple exit theme starts on the update after stair
pose 224 and continues through the level handoff.

The subsequent approved horse-to-temple transition carries ToTempl2's audible
ending into level10, with a1.25s PCM fade out and a1s fade in for the first
ambient cue. Source WAVs remain intact; the in-memory theme drops its silent
renderer padding. See [the horse scene note](research/horse-cutscene.md).

## Import And Playback

The importer reads `DigiSnd.dat` and `MIDISnd.dat` data forks as Mohawk
archives. Digital effects are unsigned 8-bit PCM. Their samples, channel
counts and source rates are retained; signed 16-bit conversion uses
`(sample - 128) * 64`. No smoothing, denoising or per-effect normalization is
applied. Fixed gain leaves headroom when effects and music overlap.

Music is MIDI, not a recording. Application `INST` and `snd ` resources
provide the original instrument samples, base notes, pitch/rate flags and
sustain loops. Import renders supported gameplay songs with upstream `smssynth`, then
stores conventional PCM WAVs under ignored `assets/audio/`. The application
itself is not retained. No game content is stored in `vendor/`.

Upstream's integer BPM/pulse conversion otherwise shortens these sequences.
Import preserves absolute MIDI event times on a 1 ms grid, with tempo 60 BPM
and 1000 ticks per beat: every pulse is exactly 48 frames at 48 kHz. Event
displacement is at most 0.5 ms. The importer also repairs that build's
oversized float-WAV length fields while converting the actual payload with
one common gain, not stretching or normalizing individual songs.

This is not a bit-exact reimplementation of Apple's MIDI driver. The host
sampler's interpolation, envelopes (including its default release tail), pan
and mixing may differ from Sound Manager. Original instruments and MIDI
timing are preserved, but listening comparisons remain necessary. The
manifest records MIDI event duration and actual prepared playback duration
separately; they are not assumed to be identical.

SDL/pygame uses independent music/effect channels. The mixer prepares the
Macintosh effects at startup. It reads songs and PC speaker sounds on first
use and keeps them until replaced (see [DOS music](DOS_AUDIO.md)).
Playback uses the imported WAVs throughout. Pause/F3 pauses both channels.
Restart/developer warps stop current and pending playback. Import is staged
before replacing installed resources; progress reaches Tk through a queue.

Level six's cliff-to-ruins entry now retains the playing music and its
ambient/combat classification. `Ruins.leave_cliff` previously reused the
developer warp's unconditional audio reset, cutting the song before requesting
another. Only this room cut opts into music retention; restart and developer
warps keep their reset policy. `tests.test_ruins_music` walks left from the
cliff through the actual cut with a deterministic playback clock: the song,
remaining duration and clock survive the entry, combat can replace ambience,
finished songs permit the next cue, and foreground songs retain protection.
The previous runtime failed the continuity and foreground regressions.
This is a port transition fix, with no new native audio/cadence parity claim.

## Host Menu Feedback

The port's menus have sounds of their own, not recovered Macintosh cues.
`pop2/ui_audio.py` synthesises them as a small plucked instrument, like a
santur or an oud. Each string is a Karplus-Strong loop: the string's shape as
a finger leaves it goes round a delay line one period long and is softened on
every turn, so a note starts clear and dies away dull. The notes are read back
at the speed that puts them on pitch at any mixer rate (within a few cents).

| Sound | When | What | Length | Peak |
| --- | --- | --- | --- | --- |
| `hover` | a new control is reached | one high damped note (A) with the fingertip's tap, nearer a click than a tone; always the same | 0.05 s | 0.75% |
| `click` | a control is activated | the same touch a fifth lower (D), a little firmer | 0.07 s | 1.5% |
| `reveal` | a chapter starts to resolve in the Cutscene Viewer | a quick run up the scale the game's music leans on (D, E flat, F sharp, G, A) to the octave, struck again twice like a short tremolo | 1.30 s | 9% |
| `burn` | a screenshot dropped on the lava meets it (screenshots page) | the port's own fire sound (`pop2/fire_sound.py`), made from seeded noise to follow a coarse description of the 1 s recording the user chose and faded (thirteen band levels every 10-60 ms, 25 crackles with their times and loudness, the user's constant-power fade from 0.65 s); none of the recording's samples, whose source and licence are unknown, so it is not distributed. Its 50 ms levels are within about 1 dB of the recording's on average. As the user edited it on a 60 fps recording, it starts six frames (0.1 s) before the picture alights, at about 106% (80%, then 10% and 20% louder as the user asked; past 100%, where a mixer sound's own volume stops, its samples are scaled). The recording itself, `menu-burn.wav` beside the imported audio, still replaces it. Rejected earlier: the game's cue 69 (a body sinking into lava; its start is a bright pulsing rattle, like bones, and its bubbling alone was the fallback until the fire sound was made) and a first synthesised fizz | 1 s | 8% |

Two earlier versions were rejected by the user and bound these values from
both sides. The first menu sounds were 12 and 18 ms ticks of filtered noise at
0.25 and 0.75 percent peak: far too quiet, and poor. The first plucked version
rang for a quarter of a second and more at 10 and 18 percent, and played a
different note of the scale on each hover: tiresome within a minute. A second,
damped version at 1.8 and 4 percent was the right direction but was asked to
be quieter, a little higher and more like a click. That third version, at 1.2
and 2.6 percent, was liked but asked a little lower again; after 0.95 and 2.1 the user chose
three and two times the first ticks' peaks: 0.75 and 1.5 percent. Keep the menu sounds very
short, soft and single-noted.
No additional assets, downloads or third-party libraries are required, and
the gameplay RNG is untouched (the noise comes from numpy's own generator).

Two separate SDL channels leave the game effect, music and gate-release
channels alone: one for hover notes, one shared by the click and the reveal
run. A new sound replaces the one still ringing on its channel, as a string
plucked again does. UI sounds remain audible during menu pause and finish
naturally across scene changes; they never enter the original priority queue
or affect death/retry timing. Sound off immediately stops the UI channels and
suppresses new sounds. Hover is limited to a new enabled control, dropdown
option, map room or gallery image/caption, with a 180 ms rate limit and a
fresh cooldown after each click. Rapid hover requests are dropped, never
queued. Empty space, disabled rows, repeated pointer motion within one target
and held activation keys are silent. Keyboard selection, activation, page
controls and wheel navigation also give feedback. `tests/test_ui_audio.py`
checks PCM, pitch, hit targets, muting, rate limits and real SDL isolation
while gameplay audio is paused.

## Mixed Gameplay Effects

The [stone-gate loop audit](research/stone-gate-opening-audio.md) recovered
cue17's original internal sustain region. Playback now keeps the introduction
once and repeats only source frames5025..11520, rather than the whole sample.
Import retains optional loop metadata; an exact PCM hash recognizes existing
original imports without requiring reimport. The historical Before demonstrates
the old port, not original Macintosh device timing. Two Macintosh recordings
contain one larger initial pause and much smaller later loop joins; these
emulator delays are not inserted into the resource-based playback.

The temple's [sliding stones](research/temple-slide-rock-motion.md)
request cue 192 on every moving update. Mixed playback used to restart
the whole 1.59 s recording on the first update after it ended. At 12
updates per second this left measured gaps of 74 to 85 ms. The mixer
now plays the attack once and loops source frames 3184 to 17471 (end
exclusive at 11025 Hz). An exact PCM hash identifies older imports with
no loop metadata. A 2 ms blend into the samples just before the loop
start smooths the join without changing the loop period or source file.

Moving stones share one voice. Another stone's stop in the same update
leaves it running. The last stop removes it from sound queries immediately
and lets the movement fade for 60 ms while the impact plays independently.
Each request renews a timeout of one recording length in case a stone
disappears without a stop. The blend and release are port mix choices.
The controller, PC Speaker and single-channel playback retain their
existing rules. See `tests.test_slide_rock_audio` for the mixer checks.

For the [temple trapdoors](research/temple-trapdoor-advance.md), mixed
playback puts the clack (197) and the first swing (198) on one sample
clock. This removes gaps between updates (28 ms after the opening and
78 ms between swings in one 12 Hz capture). Only the 6428-frame swing
repeats. A restored open door can start directly with 198. An additional
door can play its clack without doubling the swing. The
[closing update](research/temple-trapdoor-presentation.md) still plays
27 immediately. The last moving panel releases 198 over 40 ms. A
2.2 s timeout guards against lost stops beyond a full 16-update cycle.
These are mix choices. Single-channel and PC Speaker playback still
follow individual requests. See `tests.test_trapdoor_audio`.

The final palace also uses two sustained effects in mixed playback.

- During SEQS 241 the first swirl (256 at pose 326) repeats its 4255
  source frames until the final sound (257 at pose 338). It fades out
  over 40 ms on that update or if the sequence is interrupted.
- Casting and flight request 258 on successive updates. Play the launch
  once and repeat only frames 10266 to 17776 (end exclusive). A wall
  burst, contact with Jaffar, an interrupted cast or departure from the
  level releases the flight sound over 60 ms. In a long flight between
  the two palace rooms the old mix played the attack three times and
  continued after contact. The new mix plays it once, with the original
  impact at the same time. Neither the song nor the flight changes.

These release times are port choices independent of the music toggle.
See `tests.test_palace_audio` for the isolated mixer checks. Earlier
imports without loop metadata use exact PCM hashes for these two
effects and 198, as for the moving stones.

Loop markers alone do not enable sustained playback. The far-shore
splash (56) remains a separate random event in DesertFunc (18:0334).
For 33, the current gameplay callers, 237 imported sequences and 18
scene scripts showed no request with a corresponding stop. Its playback
is unchanged. This check covers the port, not every original code path.

The port's mixed-effects policy allows distinct effects to overlap, with one
gate voice for opening and one for closing. This is an intentional exception
to the native single-effect arbitration below, not a recovered Sound Manager rule.

Sword clashes (cue 10) can restart an in-progress clash in mixed mode.
They follow cue 10's native mode 2 retrigger rule (SetCueSnd 5:530a).
Requests within one update still coalesce, and other effects can continue
playing. The level 13 checkpoint recording shows a blocked counterattack
about 0.3 seconds after the first clash, within its 0.463-second sample.

Desert stone rises (cue 52) use the same mode-2 restart between
updates. They share one voice, and simultaneous rises share its
request. On the paired level-2 replay all four starts match the
Macintosh. A rising stone leaves the shore wave playing under
the port's mixed-effects policy.

The shore wave (cue 51, `DigiSnd.dat` WAVE 9803) loops its whole
sample: the resource's loop runs from frame 0 to 36396 of 36396 with
repeat count 65535. As for cue 17, calcBlocks 20:37a8 makes that one
block with both loop flags and resetLoop 20:467c repeats it for ever,
so on the Macintosh the waves follow one another with no gap. DesertFunc
(18:01ee-020a) asks for the wave again only once it has stopped:
another sound took the single channel from it, as any can (its priority
200 is the lowest). The port used to play the sample once and wait for
that request. The next game update, up to 1/12 s later, started the
next wave, and a capture of the mixer's output showed silences of 5 to
69 ms between waves. `MixerPlayback` now loops the wave on its channel.
In a 20-second capture of the actual output it is the sample repeated
frame for frame. Single-channel comparison mode loops it the same way.

On entering the cave, DesertFunc (18:0212-0238) waits for song 50 before
stopping the waves. The mixed playback keeps this timing and fades cue 51
from its current position over 550 ms. The first stop removes the loop
from sound queries immediately. Further stop requests leave the fade
alone. Returning to shore early replaces that tail with a single loop.

The mix gives the wave a port exception. On the Macintosh the next sound
cuts it: the quicksand's sinking (SEQS 27) begins with cue 54, so a death
there never waits for the wave. In the mix the wave goes on under the
other sounds, so it would hold PlayerCtrl's death wait (4:3c02-3c24,
which excuses only 272, 17 and 192) and the retry message for ever; in
the mix it holds neither. Song 50 still stops it in the room by the cave
(18:0212-0238), and a level change, retry or load stops it with every
other sound. The PC speaker's version of the sound is silent, as in DOS.
Tests: `tests.test_audio_loop` (SDL output), `tests.test_audio`
(death wait, comparison mode) and `tests.test_desert` (a quicksand death
with the wave sounding).

Falling slabs can restart the debris voice (cue 26, mode 2).
The room-8 blade trial in level 7 has two impacts six updates
apart. Both starts are audible while simultaneous debris
requests still share one voice. [Paired room-8 trial](research/early-campaign-audit.md#room-8-blade-catch-and-cut)

The controller retains its original integer cues/timing and supplies transient
`GateSound` direction/source records alongside them. Scene audio attributes
these before coalescing: opposite motions can overlap, but multiple gates
moving in the same direction still share one voice. An exit uses the opening
voice. Finishing one gate cannot stop another still moving in that direction;
reversal or a silent crush stop releases an unused movement voice over 12 ms.
Stop/slam 18/20 affect only their own direction, retaining the slam's existing
sample-clock delay. Both voices follow pause/mute/reset and debris ducking;
notifications are excluded from saves and cleared on checkpoint rebirth.
Untagged cue callers, `split_mechanisms=False` and native comparison mode keep
the prior shared-voice arbitration. Tests in `tests/test_gate_audio.py` cover
controller attribution, scene routing and actual SDL output. This is a user
listening trial, not a change to gate physics or native-rule equivalence.

When debris impact 26 and shooter launch 65 arrive in the same simulation
update, mixed mode keeps the impact and drops that launch transient. Level
five, room 9's falling floor can activate a shooter-linked button on impact;
layering both transients made that contact unnecessarily harsh. The trap
still fires, other effects (including the gate) remain eligible, and an
already playing launch is not stopped. Standalone launches and original
single-channel comparison mode are unchanged. Tests cover arbitration in
`tests/test_debris_audio.py` and the actual contact in
`tests/test_level5_traps.py`; subjective loudness still needs listening.

Mixed playback balances the two stone movement voices (17) independently
of the music. If opening and closing start together, the same PCM would
add coherently (+6.02 dB). Each gets a 3 dB trim during overlap, leaving
the pair 3.02 dB above one gate in that case. An existing voice eases into
the trim over 12 ms and returns over 120 ms when the other movement ends.
The short stop tail no longer counts as a moving gate. Level five room 20
can exercise this with plates 6 and 7 pressed 99 updates apart.

Debris (26) has a separate envelope. An already moving gate ducks by 9 dB
over 12 ms. A movement starting under the impact joins its fading sound
with an initial trim of 18 dB so the two attacks do not stack. Recovery
starts 250 ms into the hit and follows a raised cosine for 700 ms. A late
gate joins at the current sample position. A repeated hit starts from the
current gain. Stopping a hit during the hold releases it over 120 ms.
Pause freezes both envelopes. Solo sounds, gate stops and slams (18/20),
iron gates, music and PC Speaker playback retain their gains. These are
port mixing choices. No native timing, movement or gate rules changed.

In level five room 9 the original 3 dB debris trial left the right-hand
impact about 2.5 dB stronger over 250 ms. Holding a 9 dB trim until the
954 ms sample ended fixed that burst but left a dip and a rapid rebound
as the debris died away. In SDL captures the 800–900 ms window rose from
−32.8 to −24.7 dBFS RMS with the earlier recovery. The 100/250/500/950 ms
windows of the aligned hit plus one gate remain within 1 dB of the hit
alone. See `tests/test_audio_duck.py` and `tests/test_gate_audio.py` for the
sample ramps, original plate links, pause, independent stops and SDL output.

## Palace music transitions

The mixed player releases the outgoing song from its current sample.
The next song starts on the same update as before, with its complete
attack. Distinct level 14 room themes (Spider, ChessRm, Crystal and
Escher) use 300 ms, as does a return from palace magic to a room theme.
The spell scene still waits for 31031 and starts ChessRm during the
wait for effect 30500. Room entry keeps that performance.

The Shadow transformation leaves 303–319 ms before its first audible
note on the three mixed arrangements. Release the previous background
over 300 ms in both the Temple and the palace. The sword disappearance
uses the same interval. Two interruptions use shorter releases where
the first notes compete with the previous theme.

| Incoming song | Macintosh | Sound Blaster | MT-32 |
| --- | ---: | ---: | ---: |
| Last crystal copy disappears (270) | 180 ms | 300 ms | 200 ms |
| Cast (265) | 300 ms | 220 ms | 220 ms |

At a wall the cast clears immediately from song queries. Its recording
fades over 300 ms, including when Escher returns on that same update.
The movement effect still has its own 60 ms release. Completed songs
retain their natural decay. These are playback choices. PC Speaker and
single-channel comparison playback keep their original arbitration.
See `tests.test_palace_music` and the room route in `tests.test_final_tower`.

## Recovered Rules

Addresses are CODE segment:offset. `tools/extract_audio.py` expands DATA/ZERO
globals to export these tables, rather than installing a hand-written copy:

- A5 `-0x40a0`: cue mode, priority, handle and PCM/MIDI format, 301 entries.
- A5 `-0x4396`: 16 death-method-to-song entries.
- A5 `-0x40fe`, `-0x40e2`, `-0x40c6`: ambient starts, inclusive last indices
  and combat groups. LEVL `0x2186` selects the bank; `0x424a` stores cell groups.
- Level 1 uses bank 5: start 40, inclusive last index 3, combat group -1.
  Its four songs are RoofA-D (cues 40-43). The -1 gate clears combat selection
  before `SpecialMusic`; BrgFight is not enabled here.

On the ship climb, pose 149 (23:0a86-0a96) starts exit song 32.
The port fades the previous ambient track over 300 ms from its current
position. The new song starts on the same frame, with its original
attack and lead-in. The outgoing track never holds the level exit open.

The same playback rule applies to these transitions in the mixed soundtrack.

- Opening the exit door starts melody 297 over a 300 ms fade of the
  ambient track. Level 13 still opens the door without that melody.
- The stairs fade whichever is still playing (ambience or 297) over
  300 ms in the caverns (32), ruins (124) and temple (187).
  In the ruins, a C sharp in Ruins2C can clash with the opening C of
  LvRuins. Pose 224 gives the mixer one update of advance notice. The
  release targets a 16 ms lead and multiplies the usual 300 ms curve by
  a second half-cosine that falls to one eighth gain in the first 24 ms
  and stays there. The exact lead varies with frame and buffer timing.
  GenCtrl still requests 124 on the next update. Without advance notice
  the same curve starts at the handoff, with no delay to the new song.
- The solved desert puzzle starts the last stone (46) and then success
  (47). The latter can catch the end of 46. Failure (49) is unchanged.
- The open carpet route starts FlyinRug (115) on sitting down. It still
  follows its markers into the scene and continues onto the cliff.
- Level nine hands the ambient song to the opening shot of the ride
  (25004 at time zero). The later takeoff and temple arrival keep their
  own timing. Seeking to a scene part still resets playback.
- Healing and extra life share 24. Slow fall uses 111, inversion and
  restoration use 176 and 177, and the genie appears to 244. Poison's
  impact and the initial flask prompt remain effects.

Only a live ambient song or one of the two linked introductions above
receives this release. PC Speaker keeps one voice, and a finished DOS
song retains its natural decay. The 150 ms soundtrack switch is independent.

### Enemy victories

When an enemy victory interrupts combat or exploration, only the previous
ambient song fades. The game still starts the entire victory recording
on its usual update. These are port mix choices based on the time to the
first note. For example, KillBird begins with 388 ms of silence on Mac
but only about 40 ms on either card.

| Outgoing fade | Macintosh | Sound Blaster | MT-32 |
|---|---:|---:|---:|
| Skeleton (63) | 300 ms | 180 ms | 200 ms |
| Flying head (137) | 60 ms | 50 ms | 80 ms |
| Temple guard (189) | 300 ms | 100 ms | 120 ms |

PC Speaker and single-channel playback still replace the previous song.
An unrelated foreground song never gets this overlap.

#### Returning to exploration after an enemy victory

The port caps the final musical rest of KillSkel (63), KillHead (137)
and KillBird (189) at 650 ms. This is a playback choice. The victory
triggers, internal rests, original files, scene waits and level-exit
themes are unchanged. The ambient phrase still comes from the current
room and combat state. Only ordinary exploration can be prepared up to
one update (100 ms) early, with its remaining wait in the mixer. This
avoids adding another frame of silence to the rest. Leading zero samples
in the next exploration track count toward the rest. Even the quietest
nonzero sample is retained. A new fight, a scripted song or a level
change retains its existing priority.

Measure each loaded recording after its soundtrack gain and before
the volume controls. Macintosh uses the last nonzero sample. For
Sound Blaster and MT-32, use the last 10 ms block above -60 dBFS RMS
to avoid waiting on inaudible decay. The original recording can finish
on its own channel under the next song. A shorter wait stays short.
The table gives the earliest regular return in seconds from the start
of each victory, measured with the current imports and MT-32 2.07.

| Victory | Macintosh | Sound Blaster | MT-32 | PC Speaker |
|---|---:|---:|---:|---:|
| Skeleton (63) | 3.360 | 2.890 | 3.550 | 1.792 |
| Flying head (137) | 5.540 | 6.129 | 6.129 | 6.129 (silent) |
| Temple guard (189) | 5.894 | 8.146 | 6.830 | 4.250 |

PC Speaker has no exploration melody here. Its two audible victories
already play up to the sequencer stop. The silent head cue continues to
keep time for switching back and leaves the voice free for effects.
Tests in `tests.test_victory_music` cover the sample clock, rest, pause,
hotkey, full tail and next attack.

`AddSound` (5:4d84) retains one pending effect per simulation update; smaller
priority wins and a tie replaces the pending request. `SetCueSnd` (5:530a)
gates interruption: mode 0 waits, mode 1 rejects itself while playing, and
mode 2 can retrigger itself. Mode 1/2 priority still gates replacement.
Actor type 1 suppresses footsteps; rooftop guards are type 2. `AddSong`
(5:4d58) retains the first pending song independently of effects.

`PlayAmbient` (5:4f92) waits for the current song. `Rnd` (17:6e06) includes
both bounds. If it chooses the previous song, 5:50c2 advances one and wraps
at the inclusive end, rather than rerolling or excluding that song before
sampling. Cavern exploration/combat-group transitions are implemented below;
later special-music branches are not covered by that subset.

Non-sequence events use their ordinary recovered cue sites:

| Event | Source | Cue |
| --- | --- | --- |
| Window glass | TriggerRoofGlass 23:151e | 36 |
| Ordinary landing | HitFloor 6:039c | 296 |
| Damaging landing | HitFloor 6:03fe | 13 |
| Fatal landing / non-water void death | HitFloor 6:0436; Move 4:36ba | 7 |
| Long Prince fall outside harbor rooms 15/16/19 | Falling 6:00ae; AddKidScream 5:4b5a | 8 |
| Ordinary guard fall / tumble | Falling 6:00d4; SEQS:185 | 30 |
| Ledge catch | 4:38c8 | 9 |
| Sword-forward wall contact (SEQS:64) / blocked attacker pose 167 | 4:5a3c-5a54; AddSFX 5:4cf6 | 10 |
| Prince draws sword | DoKidEngarde 6:2126-2136 | 14 |
| Prince sword swing, pose 154 (including no target) | TestStrike 6:5876-588a, 5b00-5b1c | 11 |
| Ordinary NPC swing, pose 154 against a valid target | TestStrike 6:5896-592e, 5ab4-5af8 | 11 |
| Prince / guard hit | CheckStab 6:54dc/550e | 12 / 31 |
| Water splash | SetupSplash, CODE:23 | 35 |

SEQS opcode -15 forwards explicit sounds and alternates footsteps 294/295
through callback 1. Landing or catching stops the Prince's long-fall scream.
Offscreen/peaceful guard events are drained without playback, so they cannot
accumulate and sound on a later visit.

Unarmed wall bumps do not request cue 10: `Collide` calls it only for the
sword-forward response (64), not ordinary responses 45/46/47 or retreat 65.
Ground impacts are emitted in the shared terrain handler, including fatal
landings, rather than inferred from a surviving actor's `land` event.

The strike selector (6:2780-2816) and sequences 75/203-205 contain no sound
request: `TestStrike` supplies cue 11 later, at pose 154. Its zero-opponent
branch (5876-588a) still sounds the Prince's swing. The 5b18 site is the
Prince's no-contact fallback, not a block-specific sound.
The helper at 5e42-5eb6 confirms the ordinary strike pose is 154; special
actors have separate poses that are outside this port's current scope.
NPCs only reach their sound site after the valid-target checks. Hit and
blocked-attacker sounds retain their higher priority; winding up, blocking
without contact and returning to guard do not play a swing. Cue 15 belongs
to jump sequence 14, not this attack.

## Death And Retry

`DeathState` retains the settled-pose counter and retry gate. It asks the
audio engine about current/pending playback, including the original
272/17/192 effect exceptions, and queues the extracted death song at counter
6. The message appears after actual music/effect completion, not a fitted
delay or MIDI-duration table. Silent harnesses have no sound to await.
See [REBIRTH_RECOVERY.md](REBIRTH_RECOVERY.md) for checkpoint/input rules.

Tests cover arbitration, the inclusive pool, event retiming, PCM preservation,
headroom, real SDL pause/stop, scene cues, failed imports and playback-gated
retry. The SDL unit test uses a dummy device and synthetic audio; original
sample comparisons require locally imported game files.

When a death theme interrupts exploration or combat, the mixed player
starts that theme in full on the same update and fades the previous song
over 300 ms. Shorter releases in `pop2.music_transition.DEATH_RELEASE`
account for early attacks in the selected recording. For example, the
temple guard theme starts around 203 ms on Macintosh, 40 ms on MT-32 and
9 ms on Sound Blaster. Its outgoing fades last 180, 70 and 40 ms respectively.
The rooftop demo requests song 38 directly and uses the same transition.
These are port mixing choices. The fading voice holds neither retry nor the
prompt. Restart clears both voices. PC Speaker and single-channel playback
retain direct replacement. See `tests.test_death_music`.

## Level-Three Audio Audit

The importer now prepares all three bank-3 pools: cues 73-88 and 89-104
for the LEVL cell groups 0/1, and 105-108 for combat group 2. Inclusive
counts are 15, 15 and 3; these are 36 original MIDI tracks, not a guessed
loop. `AudioEngine.configure_level` reads bank and cell groups from the
current LEVL rather than reusing level one's rooftop selection everywhere.
Ambient admission (5:550c-56c8) permits a transition from exploration to
combat on `OppToFight`. The return to exploration checks for reinforcement
points and pending NPC cues on the Prince's row. The admission check runs
before `SpecialMusic`, and its scripted results use group -1, as do songs
started by `AddSong` and `UpdateAmbient` (5:5122/571c). The port retains
these cues while playing and keeps its ambient toggle independent of
foreground events. The temple route and native fixtures are recorded in
[level 13 music](research/level13-music-continuity.md).

For an admitted combat transition during a playing ambient song, the
port starts the new track immediately. Exploration fades out over 300 ms
and combat fades in over 25 ms to preserve the first beat. The return
uses 350 ms out and 170 ms in. The bridge fight receives the same attack
and keeps its scripted priority. These half-cosine curves follow the
mixed audio samples and pause with playback. Foreground interruptions,
natural endings, single-channel comparison and PC Speaker retain their
existing timing. The 150 ms soundtrack hotkey fade is independent.

Level five's carpet chamber requests RugRoom114 once on entry (8:0d50),
not continuously. After that track ends, ordinary ambient admission5:550c
can resume cavern-bank music while the Prince remains in the room; leaving
and re-entering requests114 again. There is no permanent room-three veto.
The port's unconditional carpet-room return incorrectly kept the room
silent after114 ended and is removed. Pending/playing room or foreground
songs still prevent ambient replacement through the normal audio policy.

`probe_carpet_room_repaint_music` independently executes96 native admission
fixtures for114/115, rooms1/3/4, enabled/disabled, ALIVE and pending-song
states, plus the actual8:0d50 entry request. Sound-status/combat/opponent
queries and AddSong are supplied endpoints; no MIDI driver or full frame
loop is executed. Scene tests use the actual level-five bank/cell groups,
verify a cavern-pool cue after completion, and retain once-per-visit,
departure/re-entry, music-toggle and foreground-song protection checks.

Both routines use OppToFight (6:2392-2492). For the implemented ordinary
guards and skeletons this means a living, alerted NPC, including alert 1
when a gap separates it from the Prince; it is not limited to alert >=2 or
attack distance. The predicate also preserves the original Prince mode
3/4, shadow, special-flag-13 and dead-pose exclusions. Changing floors
clears ordinary NPC alert acquisition, but does not independently hide the
enemy's health meter. The Room 17 ledge/jump regression checks exploration
above the skeleton, then combat music returning across the lower gap, with
its health still displayed. Native instruction execution confirmed 120
mode/row/alert combinations; no music delays or special room IDs were added.

The remaining level-three foreground MIDI cues are prepared too: 24
(drink), 62 (skeleton kills Prince), 63 (skeleton defeated), 71 (lava death),
279 (the death-method-5 mapping), 285 (spike death) and 297 (exit opening).
Existing cues 6/64 cover fatal falls and projectile/default deaths. The
death-method table remains the native source of selection; the lava SEQS
music-method override is distinct from the physical cause of death.

Skeleton wounds use effect 59 (CheckStab 6:54e0-54ea), not guard voice 31.
Their explicit sequences supply the shake/rise effect 60 and bone effect
61. The post-collapse victory song follows AddSkelSong 5:4c4a-4cdc's local
gates: after four death-counter updates, a living Prince, no engaged enemy
and no playing bone/lava effects 61/68/69. Each collapse consumes that
request only once. Exit-chasing skeleton music from later levels remains
outside this level-three subset.

The audit also checks availability of the current controller effects:
movement/contact 7-14, gate 17/18/20/29, drink 23, loose floor 26/28,
plate 27, trap 65-67, lava 68-70, spikes 281/282/284, footsteps 294/295,
landing 296 and hurt 300. Import validation rejects installations missing
the new prepared cavern MIDI cues. Tests cover all these files, actual
PCM waveforms/headroom, level-dependent pools, inclusive selection,
combat transitions, scene-level effects and protected foreground songs.

Ordinary guard audio was connected after the 2026-11-10 temple playtest.
Type-2 long-fall cue 30 stops at real impacts before queued effects drain,
including an impact-frame scream request with overlapping audio enabled.
Its onset uses the post-Move velocity, as in NPC FrameAdv 2:65da-65fe;
the room-9 fall now starts the scream in flight instead of requesting it
one frame late at the impact. The scene regression requires both endpoints.
The native pending-death-count subset now requests KillBird (189) for the
temple's birdheads too, subject to the ordinary combat/reinforcement gates.
The earlier assumption that this song first mattered in the palace confused
opponent set 7 with the runtime actor type 2. The existing skeleton/head/
flaming-sword handlers remain separate. [Evidence and limitations](research/death-counter-kill-song.md#ordinary-guard-implementation-2026-11-10).

## Next: Intro

The Macintosh intro is not a ready-made movie file. CODE:15 coordinates
ANI/SCRP/SHAP/CTBL animations in the NIS/TNIS resources, with separate
`NISDIGI.dat` and `NISMIDI.dat` sound archives. These are not part of the
gameplay cache above and have not been added to the launcher yet.

The generic dispatcher is `tAnimation::runScript`, CODE:16 08ee. Its indirect
handlers at 099c-0a9e are absent from the recursive disassembly but present
in CODE bytes. Commands carry an opcode byte and instruction-length byte:
stop, frame boundary, notify callback, sound callback, tick interval, layer
shape, layer position and layer flags (0-7). ANI supplies bounds, layer count
and script ID. This establishes a recoverable format, not a completed intro;
choreography, palettes, drawing and audio synchronization need translation
and validation before replacing the current startup.
