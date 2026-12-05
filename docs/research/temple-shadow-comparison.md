# Shadow Man in the Temple: Macintosh and Windows comparison

Verified 2026-12-03 against the preserved Macintosh executable and resources.
Rooms are one-based and cells are zero-based. The Windows comparisons use
real hidden-scene updates. Supplied actor types and level-14 controls are
identified below. The Macintosh executable is the behavioral reference.

## Windows implementation and mixed clears

The Windows port now runs the voluntary turn controller in environment 2.
Eight quick alternating standing turns cost eight current and maximum
life points, including the last three points while the body collapses.
A Prince with 9/9 settles as Shadow at 1/1; at 9/12 he settles at 1/4.
At 8/12 he collapses in human form. A stationary body keeps its physical
room and X across cuts. Down within range takes the reunion before the
ordinary ledge step and preserves the Shadow's life and capacity.

Run all four routes on Windows from an imported checkout. The tests use
the normal level entries and the keyboard handlers of a hidden
`ScenePrototype`. Each level independently starts at 12/12 with seed 1.
Opponents and traps remain active. Each route uses key input alone from
that entry until stairs SEQS 70 completes.

| Level | Voluntary Shadow section and exit | Human exit HP |
| --- | --- | --- |
| 10 | The slab at 12:21 opens the stairs. After transforming in 19, the Shadow crosses into 7, returns to the body in 19 and uses the stairs after reunion | 2/4 |
| 11 | The Shadow drinks the small flask in 13, kills the fixed Birdhead in 23 and returns to 13. The human climbs past 26, opens the exit from 29 and returns to the stairs in 24 | 1/4 |
| 12 | The body waits in 16 while the Shadow opens the exit at 24:23, passes the closed 18:19 gate and kills the room-6 Birdhead. The human reunites in 16, drops 1:26 onto 8:26, reopens 8:29 from above and reaches the stairs in 7 | 2/4 |
| 13 | The human dies at the eastern altar and receives the Flame from the scripted shadow. The voluntary Flame-bearing Shadow crosses 4 → 13 → 4, reunites and reaches the stairs in 32 with mode 13 | 4/4 |

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m unittest -v tests.test_temple_shadow_routes tests.test_temple_shadow
```

The focused fixtures check an armed Birdhead and awake flaming sword
against both forms, a standing Shadow and an impact on loose floors,
closed hatches, a falling body below 12:21, and a body on level 13's
pressure plate 10:10. The last fixture checks gate 19:11 after a real
room cut and again after moving the body three pixels off the plate.
They also check all four Temple checkpoint cells, plus a level-13
chasm fall with and without a checkpoint. Space and version-2 save/load
both restore a human at 12/12 at the original entry or saved checkpoint.
The level-14 controls cover the same restore choices, body retention
with five destination occupants, falling after support disappears, and
the refusal to take a checkpoint during a genuine transformation.

The level-13 chasm return now uses the restored body's own X at the altar
before cutting from room 4 to room 29. At native X 347, both engines burn
the body, set death method 16 and start flare `0x85`. At 348, both keep
fall method 3 and the ordinary flame. [Paired altar trace and regressions](temple-shadow-followup.md#level-13-dying-away-from-the-body)

Windows retains its separate body when the destination bank is full. In
the original level-13 event loop, the four-occupant fall accepts Space at
`ALIVE=7` and re-enters as human at 12/12, in room 3 or checkpoint room 32.
With five occupants, the System 7 replay runs the original sprite lookup
and the stale Birdhead falls out of the map. Space is refused on all four
attempts at `ALIVE=0`, with or without the checkpoint. The game continues
processing updates through the end of the observation at update 240.
[Full-bank System 7 replay](temple-shadow-body-loss.md#replay-in-system-7)

Version-1 live-state files still reject a supplied type-1 actor. The
supported version-2 writer records progress at the checkpoint or entry.

## Room 28 sliding wall and developer room warp

A genuine transformation on level 10's room-28 plate reproduced the crush
on System 7 and Windows. Both now keep the pinned Shadow at 4/4 through
pose 180 and the contact cue, reduce life to 0 as the wall stops, and play
poses 181–185 before restoring the body. The trace records the remaining
timing and placement differences.
[Room setup, paired frames and replay commands](temple-slide-rock-contact.md#voluntary-shadow-in-level-10-room-28)

The Windows F3 room warp used to create a human actor and leave the
Shadow's abandoned body in the level. Same-level warps now carry the active
Shadow, life and Flame mode, with the original body and checkpoint retained.
The level-12 regression transforms at the normal entrance, warps to room 1
and walks through a closed gate. It then warps to room 6 and approaches a
living Birdhead without starting combat. Warping to the entrance again
allows Down to reunite with the same body at 3/4. A separate level-13
replay acquires the Flame at the altar, transforms in room 4, and uses
the same menu to warp to room 13 with type 1, mode 13 and the body still
in room 4.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv/Scripts/python.exe -m unittest -v tests.test_temple_shadow.TempleShadowTests.test_dev_tools_teleports_the_shadow_across_a_gate_and_past_a_birdhead
```

## Baseline comparison before the Windows implementation

The paired Windows observations below describe the research baseline.
The verification commands now check the corrected build.

## Transformation and completion

Rapid standing turns work in the original Temple from level 10 through
level 13. At least **9 current HP** are required. The transformation costs
8 current and maximum HP. At 12/12 the Shadow settles at 4/4. The Prince
rejoins by crouching next to his body and retains the Shadow's current
and maximum life. The original stair controller admits the human form.
[Threshold and return controls](temple-player-shadow.md)

| Original level | Reproducible mixed route and original request | Exit HP |
| --- | --- | --- |
| 10 | [Birdhead, round trip and slab-opened stairs](temple-shadow-continuous.md#level-10-entry-to-exit-with-voluntary-shadow). Requests 11 at update 804 | 2/4 |
| 11 | [Timed plate, Shadow sword fight, small flask and reunion](level11-route-bridge.md). Requests 12 at update 5196 | 2/4 |
| 12 | [Shadow exit opener and western human return](level12-shadow-route.md). Requests 13 at update 2869 | 1/4 |
| 13 | [Scythe, timed gate, death at the altar and the Flame](level13-shadow-bridge.md). Requests 14 at update 3815 | 4/4 |

Each replay begins from the actual level entrance with independently supplied
12/12 and seed 1. In level 13 the harness supplies the death-prompt clock and
calls the original `KeepTime` admission slice. The four results are separate
clears. The authentic prior-level collection of enough health for successive
transformations and campaign transitions after each request are outside them.

The paired Windows replays exercise eight real turns in the four Temple
starting rooms. In all four the actor stays human at 12/12. An injected
type-1 actor can take the four paired outward and return links at 4/4.
A genuine mixed Windows route, including the body reunion, needs the
voluntary Temple transformation and its body lifecycle. Level 14 provides
a genuine Windows Shadow for comparisons involving the existing body.
[Entrance, room-cut and rebirth reproducer](temple-shadow-rebirth-comparison.md)

## Case-by-case results

| Case | Verified outcome and scope | Evidence |
| --- | --- | --- |
| Body location and reunion | The original carries the body's bank record across rooms with coordinates rebased to the current view. All four original round trips rejoin successfully. Windows Temple movement is covered with a supplied type 1. Authentic Windows Temple reunion requires the missing body lifecycle | [Round trips and rebirth](temple-shadow-rebirth-comparison.md) |
| Body in a full destination bank | The original loses the body with five existing records in the supplied cases. The level-13 lookup loads a stale Birdhead slot. The subsequent event-loop trace confirms the first Space refusal and records the sprite-read limit for later attempts. Windows level 14 preserves its separate body and retries from it | [Full bank and fatal fall](temple-shadow-body-loss.md) |
| Body on unsupported floor or near a blade | Original: the body can fall, reach 0 HP, and still accept reunion. With supplied missing support in level 14, the original body falls on the first update after its room returns to view. Windows retains the old height. The original prone body clears a supplied extended scythe at a position where the upright human dies | [Body and terrain](temple-shadow-body-physics.md) |
| The body presses a remote plate | Original plate 10:10 holds gate 19:11 after five westward cuts and four downward cuts. Moving the body three pixels off the plate in a paired snapshot releases the gate. Windows Temple body pressure needs the same missing body lifecycle | [Body and timed gate](level13-shadow-plate-range.md) |
| Stairs, trapdoors, loose slabs and timed plates | Both engines admit only the human to stairs. Type 1 can stand on a closed hatch and can open it in a hard fall without injury. Windows ordinary Shadow footing releases the level-10 loose slab and opens the exit, which stays shut in the equivalent original fixture. Within each engine, human and Shadow have the same supplied level-11 timed plate trace | [Terrain and mechanisms](temple-shadow-mechanism-comparison.md) |
| Level-11 overhead slab | Original and Windows fixture shake the slab from below as a Shadow. Its destruction and the ascent occur with the human control | [Overhead slab case](level11-shadow-route.md#the-overhead-slab-between-rooms-18-and-24) |
| Level-12 gate and Jinnee | Both engines allow the supplied Shadow to cross the closed gate and press its plate. In the original the Shadow can also leave the body west of the other gate, drink the flask, and come back through the still-closed gate to rejoin | [Jinnee and return gate](level12-jinnee-gate.md) |
| Five flasks | Both engines apply the small heal to type 1. The large heal, poison, slow fall and Jinnee effects are suppressed in the paired Shadow controls. The original held-kind word persists when the effect is suppressed. Windows clears its own field after the animation | [Flasks and effect checks](temple-shadow-mechanism-comparison.md#potion-effects-and-flask-state) |
| Ordinary sword and encounter generation | Type 1 can draw the ordinary sword in both engines. In the original a genuine Shadow can defeat the fixed Birdhead in level 11. Both engines suppress the tested level-10 generation point for type 1 | [Combat controls](temple-shadow-hazard-comparison.md) and [original Shadow duel](level11-route-bridge.md) |
| Already active Birdhead and flaming sword | The tested contacts take one point from the human in both engines. Type 1 takes one point in Windows and no damage in the original. The resting sword stays asleep for type 1 in the paired proximity tests | [Birdhead and resting sword](temple-shadow-hazard-comparison.md) and [awake sword](level12-shadow-sword.md) |
| Blades, wall spikes and west side of the altar | Type 1 survives the tested scythe and wall spikes in both engines. Both types burn at native X 335 on the west side of the altar. The scripted eastern death, Flame delivery and stairs have separate original and Windows controls | [Trap contacts and altar](temple-shadow-hazard-comparison.md) and [original Flame route](level13-shadow-bridge.md) |
| Flame palette and magic | The original ordinary Temple Shadow draws the sword. A voluntary level-13 transformation after the altar keeps mode 13 and requests the Flame palette. Projectile casting is gated to environment 6. A genuine Windows test of these Temple transformations needs the missing voluntary trigger | [Sword and Flame control](temple-shadow-continuous.md#drawing-a-sword-and-carrying-the-flame) |
| Checkpoint and retry | The original rejects type 1 at all four Temple checkpoints. Windows admits all four supplied type-1 actors. On an equivalent genuine level-14 fall without a checkpoint, the original restore yields 12/12 at entry. Windows Space retry and a version-2 save both yield 4/4. A 12/12 checkpoint gives 12/12 on both engines. Native retry is sampled through restore and actor setup, with native retry prompt behavior outside the probe | [Checkpoints, saves and capacity](temple-shadow-rebirth-comparison.md) |

This baseline is retained for comparison with the mixed Windows clears and
the Macintosh Space-event replays above. The probes measure simulation
state with the stated fixture inputs and device endpoints. The port's
body-retention safeguard is deliberate.

## Verification

Repeat the entrance, cut and restart checks, the mechanism controls, and
the contact comparisons from the worktree root. Import the original local
assets and use the read-only sibling recovery directory described in the
project instructions. The linked route reports contain their own commands
and describe the supplied state for each replay.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m tools.probe_temple_shadow_rebirth
.venv\Scripts\python.exe -m tools.probe_temple_shadow_mechanisms
.venv\Scripts\python.exe -m tools.probe_temple_shadow_hazards
.venv\Scripts\python.exe -m tools.probe_temple_shadow_followup
.venv\Scripts\python.exe -m tools.probe_temple_shadow_retry
```

All four original entrance-to-exit routes, the transformation threshold,
the body-loss and missing-support controls, the distant body plate, the
Jinnee gate and the awake sword ran again during this audit. On Windows,
the Temple altar, opponent generation, combat, scythe, wall spike and
flaming sword modules ran 199 tests successfully.
