# Level 12 complete Macintosh Shadow circuit

Verified 2026-12-02 against the preserved Macintosh executable with
`LEVL 2011`. The replay starts at the original entry in room 19
with 12/12 and QuickDraw seed 1. It supplies controller input
through the level-13 request. Rooms are one-based, cells are
zero-based and local X excludes the 207-pixel origin.

The human first takes the room-8 drop to room 16. The timed plate
at 16:2 opens 6:29. A left running leap clears closing plate 16:21
and lands on the east side of room 6 with 11/12. The Prince crawls
under the first scythe, defeats the Birdhead using Ctrl and Up,
then crawls under the second scythe. At X 467 in room 17 he still
has 10/12. Rapid turns make the Shadow at 2/4 and leave the body
in room 17 at X 477.

| Milestone | Native position | Health |
| --- | --- | --- |
| Human enters room 6 after the timed gate | Room 6, row 2, X 502 | 11/12 |
| Human reaches a safe spot to leave the body | Room 17, row 2, X 467 | 10/12 |
| Shadow opens the real exit via plate 24:23 | Room 24, row 2, X 208 | 2/4 |
| Shadow climbs and takes a careful step through 18:19 at phase 0 | Room 18, row 1, X 466 | 2/4 |
| Down beside the body after the east-to-west return | Room 17, row 2, X 490 | 2/4 |
| Human climbs through the ceiling slab at 10:25 and reaches the western approach | Room 8, row 0, X 231 | 2/4 |
| Two Shift jumps release slab 1:26 from below | Room 8, row 0, X 464 | 2/4 |
| Back across the top gap to opening plate 8:4 | Room 8, row 0, X 237 | 2/4 |
| Down through the gap and east through gate 8:29 | Room 19, row 2, X 163 | 1/4 |
| Up in the exit stairway, SEQS 70 requests level 13 | Room 7, row 2, X 219 | 1/4 |

The Shadow uses the room-24 exit plate and keeps the stairs at
phase 79 throughout the western return. It keeps the Jinnee flask
in place. Rejoining at X 490 lets the human handle the remaining
ceiling slabs. In a failed input branch, going straight down in
room 8 lets the lower plate 8:26 slam gate 8:29. In the complete
replay, the slab lands on that plate and replaces it with rubble
(tile 14). The rubble initially shuts the gate. The human then
crosses back to upper plate 8:4 and reopens it. On the second
descent there is no closing plate on the lower floor.

The original allows an eastern exit opener with a western human
return. The player recording and existing Windows route use the
western return after opening the exit from 14:8. The original
Jinnee and closed-gate comparisons are independent, with their
own starting positions. [Recorded route](level12-video-route.md)
[Jinnee and Shadow return](level12-jinnee-gate.md)

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level12_shadow_route
```

The probe runs FrameAdv `2:6224`, the gate bypass `4:5b3a–5b4c`,
the slab impact plate path `5:2d06–2d10` and the stairs request
through SEQS opcode −16 at `4:2f2c`. It inherits the
[native input and device endpoints](temple-shadow-continuous.md#reproduction).
The replay checks level entry through the next-level request.
The supplied entry HP and seed are independent of earlier levels.
The campaign clock, audiovisual output and resource loading after
the level request are outside the replay.
