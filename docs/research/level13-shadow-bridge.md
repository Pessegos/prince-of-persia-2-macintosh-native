# Level 13 from Shadow reunion to room 19

Verified 2026-12-02 with the preserved Macintosh executable and
`LEVL 2012`. Rooms are one-based and local X excludes the 207-pixel
origin. The replay starts at the native room-3 placement with 12/12
and QuickDraw seed 1. It uses only controller input after entry.

The [first scythe replay](temple-shadow-continuous.md#blade-and-wall-spike-contact)
showed that the human dies if he runs at the same blade the Shadow
survives. That trial left open how the human can resume after rejoining.
This replay crosses and returns through room 20 in Shadow form,
rejoins the body at 4/4, then holds Left and Down to crawl under the
same scythe in human form. There is also a second crawl under the
blade in room 7.

| Milestone | Native position | Health |
| --- | --- | --- |
| Reunite with Down after crossing the blade as Shadow | Room 20, row 1, X 446 | 4/4 |
| Crawl west through the scythe, SEQS 124 on standing | Room 20, row 1, X 145 | 4/4 |
| Catch the left side of the opening with Left, Down and Shift | Room 9, row 2, X 325, pose 91 | 4/4 |
| Drop with Down, then hop east to the next shaft | Rooms 16 and 1 | 3/4 then 2/4 |
| Crawl under the next scythe and climb through the trapdoor | Room 7, row 0, X 147 | 1/4 |
| Climb from below via rooms 18 and 17 | Room 10, row 1, X 202 | 1/4 |
| Take a short Shift jump west across the gap and leave the Birdheads behind | Room 11, row 1, X 489 | 1/4 |
| Climb and step onto the upper-right platform | Room 19, row 0, X 482 | 1/4 |

At the room-9 opening, running off the lip drops the human all the
way to room 16 and kills him. The caught ledge shortens that drop:
he lands in room 16 at 3/4. The route takes the leftward jump from
room 10 instead of the right-hand run used by the Windows route,
which allowed the reinforcing Birdheads to kill this 1/4 human
before he could make the jump west.

The replay stops on the upper-right platform in room 19. The
Windows input for the next leap landed on the original lower
ledge, one row below the intended shelf. The
[altar-to-exit replay](temple-shadow-continuous.md#drawing-a-sword-and-carrying-the-flame)
starts from a separate altar fixture.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level13_shadow_bridge
```

The replay inherits the [native FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The scythe contact branch is `5:5894–58a0`. It uses original movement,
opponents and terrain across the whole sampled route. Body reporting
checks the tag written at `4:2302–2304` together with the live slot's
type. The room-9 Birdhead shares the tag and loads as type 2.
The campaign clock, audiovisual playback and the late altar path
are outside this run.
