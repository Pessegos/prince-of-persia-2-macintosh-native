# Temple Shadow Route and Recovery Checks

Macintosh executable and LEVL 2009–2012, checked 2026-12-02. The Windows
baseline is `9e0283f`. Native rooms are one-based and cells are zero-based.
The [initial investigation](temple-player-shadow.md) establishes the
transformation, health threshold and basic temple exit rule.

The [continuous level-10 replay](temple-shadow-continuous.md) subsequently
reached the real exit without repositioning or setting its open phase.

## Continuous entry round trips and staged exits

Each route starts with native level placement and 12/12 supplied, then uses
only controller input until reunion. The Shadow goes into the neighboring
room and returns to the body. It ends alive as the human Prince at 4/4.

| Level | Rooms visited | Body X in home / neighboring room, excluding the 207-pixel origin |
| --- | --- | --- |
| 10 | 22 → 11 → 22 | 213 / −297 |
| 11 | 5 → 1 → 5 | 278 / 788 |
| 12 | 19 → 8 → 19 | 125 / 635 |
| 13 | 3 → 20 → 3 | 227 / 737 |

After reunion, a separate test phase positions the same human actor at the
exit and sets the original door's open phase to 79. Up starts SEQS 70. All
four stairs play song 187 and increment a5-0x4f92 to request the next level
through SEQS opcode −16 (`4:2f2c`). The traced progression covers the early
trip, reunion and stair entry separately. It leaves the rooms and puzzles
between the doorway and reunion outside the comparison.

A second level-12 input run holds Left past the first boundary, then takes
the down link 8 → 16. The Shadow lands on row 0 in pose 107, with the
safe-landing cue 296 and 4/4. The body record remains available offscreen.

An exploratory replay of the current level-10 port macros against the
original diverged in native room 11 and died there. The run from the 4/4
reunion had less health. The 12/12 human control also died in room 11.
The current port key script therefore cannot serve as a successful
original route without further timing work.

## Representative temple interactions

| Scenario | Macintosh result |
| --- | --- |
| Level 10, loose floor in room 12, cell 21 | A standing human releases the slab. It lands on room 19, cell 21, the human lands and dies, and the rubble opens the exit in room 19, cell 15. In the equivalent Shadow fixture the floor stays intact and the exit stays shut through the 102-frame sample. `5:2716–2728` sends a type-1 actor's ordinary touch to the warning branch. Separate sources of collapse, including impacts, have their own rules. |
| Level 10, active room-11 Birdhead | The normal route generates and arms a Birdhead. On the update before a strike, the opponent has pose 153. With identical initial state and contact pose 154, the strike takes 1 HP from the human and leaves the supplied type-1 target at 12 HP. The earlier generation test independently covers an encounter that never starts when the Shadow arrives first. |
| Level 11, plate 12:4 and gate 6:19 | Standing on the plate and then running off it produced identical plate and gate foreground words over all 151 updates in the two fixtures. Both started opening the gate by four units per update and let it shut fully. |
| Level 12, the resting sword in room 7 | With the original FlameSword FRAM, AFRM and shape table installed, it rises when the human waits at X 492, restores 6 HP and takes 1 HP from the Prince on its first strike. With the Shadow at the same spot it remains at pose 213 with 0 HP for 39 updates. Starting from an already awakened sword remains outside this comparison. |

The Windows level-10 loose-floor fixture also releases that slab and opens
the exit with a supplied type-1 actor. The port's ordinary type-1 footing
already differs here, independently of the missing transformation. It also
matches the human fixture's slab and door outcomes.

## Checkpoints and saves

`2:6b8c–6b94` rejects type 1 before comparing room and supporting-foot cell.
Eight original FrameAdv fixtures cover both forms at each of the four valid
checkpoints in levels 11–13. Each human saves the expected slot. Each Shadow
has the correct foot cell and leaves the checkpoint pointer empty. Level 10
has no checkpoint. A separate hidden Windows comparison with the same four
positions and an injected actor type admitted all four checkpoints for both
forms through `ScenePrototype.advance_rebirth()`.

The original report's save concern applied to legacy version-1 live
snapshots. The current Windows version-2 format saves a rebirth checkpoint
or the level entry. In a hidden level-14 scene, the existing controls made
an actual Shadow at 4/4 after a 12/12 checkpoint. Capture and restore of the
current format resumed a human at that checkpoint with 12/12. Writing the
legacy-style snapshot of the same state to a temporary file and reading it
back raised `Saved actor is out of range`. In the four supplied Temple
checkpoint fixtures, version-2 saves also loaded successfully. The problem
there was checkpoint admission itself, because the port created a checkpoint
while the injected type-1 actor stood on it.

The [paired reproduction](temple-shadow-rebirth-comparison.md) runs all
eight Temple admission fixtures, including an actual version-2 write
and read. Its genuine level-14 control also records a capture during
transformation and compares retry and saved capacity without a checkpoint.

## Level 13, dying away from the body

The probe places the human in room 29, then all subsequent movement to the
fall uses ordinary controller input. The Shadow runs left into room 4, falls
into the altar chasm and reaches room 0 with 0/4 and death method 3. The view
stays in room 4. The return frame runs `CutToKidRoom` at `4:2338`, then
the room-4 altar hook at `10:27ba`, then `PrepCut` at `2:532c`. At
`10:2a62` the old altar room is still in view, but the actor is already the
human in room 29, on row 1 at 0/4 with SEQS 213 and fall method 3.

| Body native X | Altar result before the cut | State after the cut to room 29 |
| --- | --- | --- |
| 347 | Selects SEQS 230, forces X to 335, sets burn method 16 and writes flare `0x85` at `10:2ab4` | Human at X 335, SEQS 230, method 16, flare `0x85` |
| 348 | Retains X 348, SEQS 213 and fall method 3. The flame keeps its ordinary phase, 4 in this replay | Human at X 348, SEQS 213, method 3, ordinary flame |

The probe samples the last row of the transition at `2:62de`, just after
`PrepCut`. The previous Windows build moved the view to the body early
and rebased its X by 510 for the altar. The altar consequently saw 857
or 858 and missed the burn at 347. Windows now runs the altar with the
body's own coordinates while room 4 is still in view, then cuts to room 29.
Two hidden-scene regressions reproduce the fall using the real turn and
movement handlers. The human starts in native room 29, row 1, facing right
at local X 150 or 151 with 12/12. Alternate Left and Right, let the body
settle, then hold Left through the cut into room 4 and the fall. The
regressions sample the altar and room cut on the same update and verify
the sequence, death method and flame on both sides of the threshold.

The replay runs both X values with and without a pre-existing native
checkpoint. A human captures room 32, cell 19 through FrameAdv before the
supplied placement in room 29. Neither fall replaces that checkpoint. The
native restore (`2:1922`) and initial actor setup (`2:5cf4`) then request room
32 if checkpointed and room 3 otherwise. All four cases request a human at
12/12 with a cleared turn counter, and the checkpoint restores the altar
foreground to its saved value. The no-checkpoint test covers placement and
health. It leaves the main-loop key handling and full resource reload out.

The [full-bank follow-up](temple-shadow-body-loss.md) repeats the fall
after a cut into room 4 with four or five other records. It traces the
missing-body case and compares the same capacity limit in level 14.

## Level 13, the scripted altar event

The ordinary human approach is a separate native replay. With 1/12 supplied
and the Prince on the east side, the Birdhead's actual strike kills him.
The harness runs `2:6838–6862` when FrameAdv requests the death message and
transfers the original admission flag. The altar adds a type-1 opponent
while the controlled Kid is still type 0 and dead. Native movement takes the
scripted Shadow to the flame, opens the linked exit, and restores the human
at 12/12 with mode 13. At that point the exit is fully open (phase 79).
The probe positions the revived Prince at that exit, retaining the actual
open door and mode 13. The stairs request level 14 with the mode intact.

## Reproduction and limits

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_followup
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m unittest -v tests.test_temple_shadow_routes
```

The probe extends `tools.probe_temple_player_shadow` and inherits its supplied
controller axes, seed, display, sound, resource-handle, Macintosh Toolkit and
checkpoint checksum endpoints. The paired mechanisms and checkpoint fixtures
supply actor placement and type. The active Birdhead fixture changes actor
type immediately before contact. The scripted altar supplies the UI prompt
admission and executes its original state-transfer branch separately. The
field-level probes leave device playback, rasterization and native
post-stairs cutscene playback open. The Windows route tests also cover the
four complete mixed clears with opponents active.
