# Macintosh level 11 Shadow room-23 route

Verified 2026-12-02 against the original Macintosh executable, `LEVL 2010`
and the original Temple, Kid and Birdhead resources. Rooms are one-based
and cell indices and local X are zero-based. The two replays start from
real level placement in room 5 with 12/12 supplied and QuickDraw seed 1.
They use keyboard axes through the actual timed plate and gate into
room 6, with 11/12 remaining. The harness inherits the keyboard, display,
palette, sound, resource-handle, seeded RNG, memory, rectangle and
checkpoint-checksum endpoints described in the
[earlier Shadow replay](temple-shadow-continuous.md). It excludes game
clock and device playback timing.

The [next comparison](level11-route-bridge.md) verifies that the Shadow
can defeat the fixed Birdhead and rejoin the body. It also follows
continuous human and mixed-form routes through the level-12 exit request.

## Input divergence before the fight

After the climb at zero-based macro index 32, the original is already in
room 18, row 2, local X 409. The port script reaches that position one
macro later. Keeping the extra climb in the original moves X to 441. The
next jump falls to room 1 and kills the human. Omitting that climb in the
original lets both replays reach room 13, row 1 and stand at X 263.

## Continuous human and Shadow approaches

| Keyboard step | Human run | Voluntary Shadow run |
| --- | --- | --- |
| Start at the common position in room 13 | 11/12 | 11/12, then 3/4 after rapid turns |
| First run left into room 23 | X 507, one Birdhead, 11/12 | X 482, one Birdhead plus the offscreen body, 3/4 |
| Second run left | X 389, two Birdheads, 9/12 | X 216, one Birdhead plus the body, 3/4 |
| Hop to the ledge and climb twice | Driven back to room 13 and killed | Reaches room 25, row 1, at 3/4 |

The two approaches have different X after transforming. The complete
level-11 runs show the route outcome with natural positions. The
type-0 gate in `6:3a12–3a20` independently accounts for the lack of new
Birdhead generation. The original room-23 guard in the Shadow route remains
at native X 458, Y 226, pose 166 during the crossing. It takes no life from
the Shadow. Other active and armed Birdhead states remain outside this run.

The original small red flask at 25:19 has tile kind 10 and foreground 52.
As part of the next Shift-assisted jump to room 18, the Shadow consumes the
flask and goes from 3/4 to 4/4. The tile becomes ordinary floor. This is
the small-flask branch of `4:45dc–45fe` acting in a real route.

The room-13 body survives the outward and return cuts. Its local X is 261
in room 13 and 771 in room 23, a 510-pixel rebase. The return via rooms 18
and 23 reaches room 13 again. The replay approaches to X 262, crouches, and
at update 2367 is human at 4/4 in SEQS 231 with the body record removed.
The harness supplies health at level entry. All subsequent changes in both
replays come from the original code. The runs start with a separate
level-11 setup at 12/12. The earlier level-10 replay exits at 2/4.

## The overhead slab between rooms 18 and 24

The probe branches at the room-25 potion to test the route out of room
18. It holds Shift to finish drinking, then makes a running jump and
three climb attempts. This reaches room 18, row 0, X 215, with the
overhead slab at 24:22 intact at foreground 32 after the original warnings.

| From the same saved state | First climb input | Second climb input |
| --- | --- | --- |
| Real Shadow, type 1 | Room 18, X 203. Tile 11, foreground 67 | Room 18, X 215. Tile 11, foreground 32 |
| Human type supplied as 0 | Room 18, X 203. Tile replaced by space, foreground 3 | Room 24, row 2, X 202, 4/4 |

The control changes only the working player type before the input.
The same native health, actor position, slab state and existing body record
are present at the split. This isolates the slab rule. It does not represent
an in-play reunion in room 18. The third-shake path at `5:2818–2826`
still chooses a warning for type 1. The native Shadow repeat attempts
produce further warnings while keeping the route's climb closed.

The peaceful Windows script reaches the same room 18 row and X 203
after its preceding climb commands with the slab already gone.
It then climbs to room 24 at X 202. The Shadow behavior therefore matters
on this route even before the later door and gate mechanisms.

## Staged approach from room 29

A separate human replay supplies a standing placement in room 29, row 0,
native X 529. The original exit and room-26 gate both start closed. From
that placement, keyboard inputs release the slab under the Prince,
activate plate 29:25, and open the exit at 24:25 to phase 79. The Prince
crawls past the scythes in rooms 29 and 28 and descends into room 26 at
11/12.

This route exposes an interaction independent of the exit door. The
room-28 slab falls on opening plate 26:13. The gate at 26:19 opens to
255. The tile changes from plate kind 5, link 80, to rubble kind 14,
foreground 0. MakeRubble calls PushPlate at `5:2d06–2d10` before writing
the replacement tile. In the first fight, the Birdhead ends in pose 179
at native X 674. The trace identifies the live Birdhead in pose 158 as
the first trigger of close plate 26:18, at update 1380. The gate shuts.
Returning to the site of the opener leaves the gate shut since the
plate has already become rubble. The exit itself remains open.

The second fight starts at the same saved native state. The replay
changes the interval between Ctrl attacks from two to three updates.
The Birdhead is defeated without a press on 26:18. After putting the
sword away, the Prince starts a hop at local X 420, lands below in room
24 and enters the open exit at update 1557 with 9/12. The native stairs
request level 12 with the gate still at 255. This is a continuous
input replay from the supplied position in room 29.

## Windows controls

In the Windows audit harness, the full existing peaceful route finishes
level 11. With hostiles enabled and the same route, the Prince reaches
room 23 at X 507 with 11/12 and dies during the second run macro at X 429.
The Macintosh human route, with the original's earlier climb adjustment,
survives that macro at 9/12 and dies later. This compares route outcomes,
and does not establish a shared RNG stream or a matched strike fixture.
The Windows port does not yet expose the voluntary Temple transformation.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level11_shadow_route
```

The main frame path is `2:6224`. The probe checks the entry, room 18's
early climb, guard and body records, potion consumption and the human
reunion. It also checks the overhead slab from the same natural phase
in both actor types. In the staged run it checks the open exit, the slab
and plate replacement and the gate after the Birdhead fight. The replay
fragments still leave a gap between the room-13 reunion and room 29.
