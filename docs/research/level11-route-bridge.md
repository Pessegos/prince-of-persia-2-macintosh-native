# Level 11 continuous human and mixed Shadow routes

Verified 2026-12-02 against the preserved Macintosh executable and
`LEVL 2010`. Rooms are one-based, cells and local X are zero-based. The
replays start in the original room 5 with 12/12 supplied and QuickDraw
seed 1. They play through the timed gate and room 18 to room 13, row 1,
X 263 with 11/12. Three replays branch from that native state.

## Sword damage in voluntary Shadow form

The Shadow enters room 23 and stops facing the existing Birdhead.
It draws the ordinary sword, strikes, puts the sword away to adjust
its position, and repeats. Each successful hit selects SEQS 75 and
reaches pose 154. The Birdhead's HP decreases from 3 to 2, 1 and 0,
while the Shadow remains at 3/4. The cuts also retain the offscreen
body record. The Shadow goes back to room 13 and crouches beside the
body, restoring human form at update 2006 at 3/4.

FrameAdv calls TestStrike and CheckStab at `2:627c–6280`.
The contact path at `6:5916–593a` excludes a Shadow target and
also excludes a type-1 attacker hitting a human. It permits the
type-1 attacker to strike this type-2 Birdhead. The replay uses the
actual transformation and checks the damage rather than inferring it
from the sword animation. It covers the original room-23 Birdhead.
The human re-entry with the additional generation points remains a
separate encounter.

## Advancing the human control

The human route uses adaptive Ctrl attacks, Up parries and direction at
sword range. Its timing differs from the earlier human replay that lost
the room-23 fight. It starts from the same level entrance and keeps the
original enemies and room mechanics active.

| Route milestone | Native position | Health |
| --- | --- | --- |
| Last live Birdhead cleared from the Prince's row | Room 23, row 1, X 302 | 6/12 |
| Small flask in room 25 and climb through the fallen overhead slab | Room 24, row 2, X 189 | 7/12 |
| Shorter leap to meet the room-26 Birdhead | Room 26, row 1, X 395 | 7/12 |
| Room-26 duel ends | Room 26, row 1, X 425 | 7/12 |
| Extra climb through the room-28 slab, then crawl under the blade | Room 27, row 2, X 1 | 7/12 |
| Cross the gap using a later jump than the port script | Rooms 22, 21 and 32 | 7/12 |
| Reach the last vertical passage with the shorter Shift jump | Room 29, row 0, X 309 | 6/12 |
| Drop through the slab and press the real exit opener | Room 29, row 2 | 5/12 |
| Return through the lower scythe and grab the ledge on descent | Room 26, row 1, X 172, pose 91 | 5/12 |
| Hop past the closing plate and enter the real stairs | Room 24, row 2, X 321, SEQS 70 | 5/12 |

This joins the original entrance to the real level-12 request at update
4705. The shorter Shift jump from room 32 reaches X 309 in room 29.
The longer jump from the same approach reaches X 291 and led to a
failed attempt with the sliding rock. The earlier
[staged approach](level11-shadow-route.md#staged-approach-from-room-29)
starts beyond the rock plate.

The later [live comparison](temple-human-comparison.md#shared-inputs-in-the-original)
found a limit in the bounded human replay. Its moving-object bank points
at address zero and the redraw overwrites the active rock just after the
plate triggers it. With a separate bank allocated, the recorded keys
instead lose the earlier room-23 fight. The reported level-12 request
records the old fixture's result. The room-29 route still needs a live
finish with the moving rock active.

On the return to room 28, the floor already has the opening used on the
outward climb from room 26. The staged drop inputs fall fatally from
this approach. Crawling less far and keeping Shift held during the
descent catches the ledge in room 26 instead. Down lets the Prince
drop onto the lower floor. A short careful step to X 403 sets up the
hop past close plate 26:18. Gate 26:19 stays at 255 and the exit at
24:25 at 79. This final part runs in the same replay as the earlier
duel, with the Birdhead's defeat and the slab changes still in the world.

## Mixed completion

Back on the west side of closing gate 13:13, the Prince stops at
X 134 and transforms while the gate is at phase 143. The gate closes
behind him and the body stays to its west at X 144. The Shadow drinks
the small flask at 13:11, raising its life from 3/4 to 4/4. It then
clears the fixed Birdhead in room 23 with the same three strikes and
returns to the body. Down restores human form at X 157 with 4/4.
The closed gate is now east of the reunion, leaving the route back
to room 23 accessible. The Prince goes back through room 23 in human
form, survives the newly generated encounter with 3/4, and drinks the
flask in room 25 to reach 4/4.

He then releases slab 24:22 from below and climbs the same passage
as in the human control. He wins the room-26 fight unhurt, opens the
real exit and leaves gate 26:19 open by hopping over the plate. The
recorder sees the original stairs sequence and the level-12 request at
update 5196, at 2/4. Only keyboard input is supplied after the original
level entry. Starting at 12/12 is a per-level fixture, so this run
does not carry over the 2/4 from the separate level-10 replay.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level11_route_bridge
```

The probe executes original `ResetFrameVars` and `FrameAdv`.
It inherits the [native replay endpoints](temple-shadow-continuous.md#reproduction)
for input, drawing, sound, resource handles, seeded RNG, memory,
rectangles and checkpoint checksums. Starting health and RNG seed are
supplied at level entry. The run stops on the level request. Device
playback and the campaign clock remain outside the replay. Windows focused regressions
for temple routes, exits, arrival, playtest cases and combat passed
191 tests in shared-desktop mode.
