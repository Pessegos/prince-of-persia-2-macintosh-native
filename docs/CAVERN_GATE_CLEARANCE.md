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

## Braking

For SEQS:13, the check uses the settled idle footprint so a temporary
backward lean can finish naturally. The idle sprite is 18 pixels
wide with anchor 4, so its rear extends 14 pixels from the actor anchor. Reserve
one further pixel for the sequence's final backward displacement. The stop
may finish only when this entire 15-pixel rear reach is outside the gate on
the departure side. Its current head/limbs can therefore lean back into the
band without interrupting an otherwise completed passage.

## Scope and regression checks

Both checks are symmetric across facings and use the gate geometry.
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
