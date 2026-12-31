# Trailing Gate Contact

This is an intentional port improvement, not Macintosh parity. The original
CheckGateForKid response (CODE:4 613c-616e) can force a crouch when only the
trailing edge of a running pose still touches a stone gate's collision band.
The user requested that a nearly completed passage finish naturally instead.

The port ignores four native pixels of rear contact for an unarmed, grounded
Prince in run start/cycle/stop sequences 1, 200-202 or 13. Two more checks
cover the wider poses.

## Running through the gate

For running poses 7–14, the swinging leg may trail behind once the upper
body and supporting foot have both cleared the exit side. For each pose
`RUN_GATE_REAR_REACH` measures the greater of the rear extent of the upper
half of the sprite (round height up) and the supporting foot's distance
behind the anchor. The imported sprite faces left. Mirroring the reach
handles a rightward run. A test derives all eight values from the local
sprites and frame records. No sprite inspection runs during gameplay.

In the level 3 room 10 → 14 reproduction, start at X420 on the middle row,
hold right and let the room 14 plate close the waiting gate. In room 14
the gate ends at X21. On pose 7 at X50 the trailing leg reaches X16, five
pixels inside the band, while the upper body and supporting foot clear it
at X27. The previous four-pixel check selected SEQS:50 here. The runner now
continues through poses 7, 8 and 9 at gate phases 124, 44 and 0. Holding
right carries him over the edge onto the spikes. Releasing early enough
to brake on the plate still lets him stop safely.

For a movement comparison against Windows v0.7 (`38752c46`), use starts
X420 and X435 with a waiting gate and a permanently open control. Hold
right, release after 11 or 15 updates, or queue Up after 15 updates.
Over 32 updates, room, X, pose, selected sequence, row and life match the
open control for all four inputs. Compared with the waiting gate in v0.7,
only the X420 cases still running on update 15 diverge, at the forced crouch.

With right held from X380 through X465, 26 of the 86 starts changed from
a crouch to the open-gate movement. Fourteen retained a crouch with the
upper body or foot still in the band, and the other 46 were unchanged.
This comparison ends at the first forced crouch or fall (up to 23 updates).

## Jump interrupted by an opening gate

On level 3, stand at X45 facing left on the plate in room 14's middle row.
After 27 updates, jump left from rest. Room 10's gate reaches phase 140
as pose 24 raises the feet from Y226 to Y219. Contact selects crouch
SEQS 50. That cancels the rest of the jump, including the relative steps
that would bring the feet down. The old port kept Y219 through the room
change, the rise and the next run to the potion. Waiting one more update
instead gives phase 144 at contact and the full jump clears the gate.

The port deliberately restores floor height when the gate forces a crouch
during a forward, running or high vertical jump (SEQS 3, 4, 28). It measures
clearance before the correction. The crouch still starts on the next
update. Falls and climbs keep their own height. See the two room 14 tests
in `tests/test_stone_gates.py` and both facings in `tests/test_gate_clearance.py`.

Compared with build `2026aa3d`, starts at X44, 45, 46 and 49 with waits
of 25–29 updates covered a tap, a held jump and Left queued during the rise.
Over 42 updates per attempt, only the 12 cases with a wait of 27 changed.
Their Y offset went from −7 to 0. Room, row, X, facing, pose, animation
sequence and cursor, vertical velocity, falling state, life and gate word
matched in all 60 attempts.

A bounded Macintosh check used the same level, actor and services as the
vertical jump probe below, with the original SEQS 3 selected by JumpSeq
(6:0006) and supplied opening phases from 108 or 112 in steps of four.
At pose 24 both masks were ff. CheckGateForKid (4:60e4, called at 2:639e)
kept Y219 and selected 50 at phase 140 or retained 3 at 144. Running only
animation and movement with a supplied rise selection (49) after pose 109
also kept Y219 through pose 15. This excludes the native room cut, floor
and input controllers and does not establish a full Macintosh playthrough.

## Vertical jumps beside a gate

On level 3, stand on the depressed plate in room 14 facing right, turn
left, take a careful step towards the closed gate, turn back and press Up.
The step ends at X29 and the turn leaves the Prince at X41. The gate in
room 10, cell 19, ends at X21 in room 14. The supporting foot stays at
X40 during poses 71 and 72, but the arm swings back across that boundary.
The port's sprite reaches X17 and X12. The Macintosh collision edges are
X16 and X11, relative to the same origin.

The Macintosh cancels this jump. DoJumpUp (6:1600 → 1774) selects SEQS 14.
FrameAdv (2:6396–639e) calls CheckBarr, CheckCollide1 and CheckGateForKid.
At 4:613c–616e the two overlap masks change from 0f/ff on pose 71 to
ff/ff on pose 72. The gate word is 0x0300. Its low byte means fully shut
and the full word passes the nonzero test at 4:6178. At 4:6192 JumpSeq
selects SEQS 50. The next displayed pose is 107 at X44. From room 10,
facing left at X482, the original selects 50 on pose 71, one pose before
the previous port did. With the gate held open (0x03ff), both native
starts keep SEQS 14 through pose 77.

These four checks executed the original routines with LEVL 2002, Kid
FRAM/AFRM 25001 and original SEQS data. Each supplied a standing unarmed
actor on the middle row, a depressed plate, fixed gate word, empty moving
object bank and zero float timer. Pose 15 primed the collision tables.
The probe called DoJumpUp, then animation, gravity, movement, frame load,
sword setup, edge calculation and the three collision routines separately.
It supplied resource handles, Memory Manager trap results, shape dimensions
from the SHAP headers and rectangle intersection. The recorded Collide
stub received no calls. Keyboard sampling, earlier steps and turns, plate
updates, drawing and the complete FrameAdv loop were outside this check.

The port deliberately lets the unarmed Prince finish the arm swing on
poses 71–74 of either ordinary vertical jump (14 or 28) while grounded.
The first takeoff pose must fit completely on the side facing away from
the gate. Its rear reach is 16 pixels (pose 67, width 20, anchor 4).
This applies in both directions. A gate in front or one pixel of overlap
with that takeoff pose still triggers the usual contact rules.

`tests/test_vertical_jump_walls.py` replays the approach on both sides.
Room 14's plate releases during the jump and starts opening the gate on
landing. A level 4 high jump also clears the gate as it opens. The
boundary checks in `tests/test_gate_clearance.py` cover closed and partial
gates. At room 14 X41 the first 32 samples of position, pose, sequence,
room, row and life match Windows v0.7 (`38752c46`) with an open gate for
a tap, held Up and Right queued during landing. Against the closed gate in
v0.7 the first difference is the sequence selected at pose 72.

An offscreen comparison used 40 starts on either side of cavern gates in
levels 3–5, 20 pixels clear of the gate edge within the same room. Each
start used a shut gate and a permanently open control. Over 25 samples,
31 low jumps and three high jumps changed at pose 72 and matched the open
control through landing. The six starts that did not enter a vertical
jump and all 40 open controls were unchanged. The starts and gate states
were supplied, with ordinary terrain and pressure updates from then on.

## Braking

For SEQS:13, the check uses the settled idle footprint so a temporary
backward lean can finish naturally. The idle sprite is 18 pixels
wide with anchor 4, so its rear extends 14 pixels from the actor anchor. Reserve
one further pixel for the sequence's final backward displacement. The stop
may finish only when this entire 15-pixel rear reach is outside the gate on
the departure side. Its current head/limbs can therefore lean back into the
band without interrupting an otherwise completed passage.

## Scope and regression checks

The running, braking and vertical jump checks use the same gate geometry
in both directions.
There is no grace timer, forced movement or gate animation change. The closed
phase uses the same rule, avoiding an ejection during the permitted settling.

Front contact and overlap of the settled body during braking retain their
existing response. Idle, turning, airborne, crouching and sword poses are
excluded. Side collision, height thresholds, the crush sequence,
displayed-health timing and slam presentation are unchanged.

`tests/test_gate_clearance.py` covers the ordinary four/five-pixel boundary,
exact fit and one pixel of overlap for running and braking, both facings,
every permitted sequence and excluded poses. The room-11 level-four
host regression in `tests/test_cavern_retry.py` reproduces a short left tap
while its lower gate closes, checking normal run completion, retained life
and a real slam (the next reversible plate can subsequently reopen it).

The initial fixed four-pixel margin missed the user's follow-up video:
the last wide stop pose (56) still overlapped the gate by about nine pixels,
despite the head and torso having cleared it. The next per-pose head margins
still missed the plate-edge return. Pose 56 at X119 overlaps the band by about
20 pixels, while the idle footprint including the final backward pixel clears
it by eight. This motivated the stable footprint instead of larger pose tables.

Live host regressions close the gate during SEQS:13 at several start anchors,
including the earlier X114/X108 and plate-edge X125/X119 pose 55/56 pairs.
They verify uninterrupted settling and retained life, mirrored right. The
exact-fit boundary (pose 56 at X127) finishes. One pixel further in (X128)
still crouches. An imported-art/sequence regression verifies the 15-pixel reach.

The room 10 → 14 braking regression still checks for a clean room cut.
Starts X477 and X480 still need a crouch because the settled body overlaps
the rebased gate by 9 and 6 pixels respectively. Starts X489 and X495 finish
without crouching because they clear by 3 and 9 pixels.
