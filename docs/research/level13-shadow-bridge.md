# Level 13 mixed Shadow route from entry to the Flame and exit

Verified 2026-12-02 with the preserved Macintosh executable and
`LEVL 2012`. Rooms are one-based and local X excludes the 207-pixel
origin. The replay starts at the native room-3 placement with 12/12
and QuickDraw seed 1. A single run reaches the level-14 request with
the Flame and 4/4. The harness supplies the clock service at the
altar death prompt.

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
| Leap from the right and climb through the timed gate | Room 19, row 1, X 52 | 1/4 |
| Defeat both Birdheads without taking another hit | Room 32, row 1, X 470 | 1/4 |
| Leave the stairs room going west | Room 2, row 1, X 493 | 1/4 |
| Fight the resident and the reinforcements, then sheathe and run west | Room 28, row 1, X 484 | 1/4 |
| Jump west across the chasm and run to the east side of the altar room | Room 4, row 1, X 498 | 1/4 |
| Let the Birdhead kill the Prince on the east side | Room 4, row 1, X 394, pose 185 | 0/4 |
| The scripted Shadow takes the Flame and rematerializes | Room 4, row 1, X 405 | 4/4 |
| Climb the chasm's east ledge and run east past the Birdheads | Room 2, row 1, X 70 | 4/4 |
| Climb to the open stairs and request level 14 | Room 32, row 1, X 168 | 4/4 |

At the room-9 opening, running off the lip drops the human all the
way to room 16 and kills him. The caught ledge shortens that drop:
he lands in room 16 at 3/4. The route takes the leftward jump from
room 10 instead of the right-hand run used by the Windows route,
which allowed the reinforcing Birdheads to kill this 1/4 human
before he could make the jump west.

The branch that begins from the room-11 standing position after
the Windows inputs reaches the lower ledge in room 19. The gate
at 19:11 is at phase 175 before leaving and zero after landing.
The recorded Macintosh player uses the lower ledge and climbs
through to the passage into room 32.
[Macintosh longplay at 52:03](https://www.youtube.com/watch?v=fXPzKBH4j78&t=3123s)

An earlier catch reaches X 121, pose 91, at gate phase 59. Holding
Up and Shift leaves the Prince hanging on the lower ledge. From
the same caught state, supplying just gate phase 114 lets the
same inputs pull him onto the middle shelf at X 52. This isolates
the gate timing from the jump geometry. The climb's gate check
is at `6:19f6–1a22`.

The continuous native route skips the extra hop in room 11.
Running left for 20 updates before jumping lands directly at
X 44. It climbs from there and crosses the upper-right platform
without the separate careful step. The Prince catches the lower
ledge in room 19 at phase 119 and climbs with Up and Shift. He
reaches the west side on row 1 at X 52 with 1/4 at update 1883.
Gate 19:11 closes behind him. This branch uses its actual timed
phase throughout.

After the climb the Prince runs into room 32, draws against the
approaching Birdhead and waits for it to come within reach. The
replay uses Up on attack poses 152 and 153 and supplies Ctrl on
alternate updates in striking range. At update 2134, the two
Birdheads have been defeated. The Prince sheathes his sword and
crosses west into room 2 at update 2226 with 1/4.

## The altar and return to the stairs

In room 2, the same controller handles the resident and subsequent
guards, leaving the Prince with 1/4. At update 3238 there are no live
Birdheads on his row. Down sheathes the sword so Left can take him out
of the room. A running jump passes the gap in room 13 going west.

The Prince enters the altar room from the east and lets the Birdhead
strike. The corpse settles at local X 394 in pose 185, within the
range for the original altar's revival. At update 3433, the headless
replay runs `KeepTime` at `2:6838–6862` with the actual death-message
words. The original code admits the scripted Shadow. The Prince is
revived at 4/4 in mode 13 and the stairs at 32:12 are open at phase 79
by update 3569. The original altar and merge run at `10:2a62` and
`10:27d8`.

The return leap from the west reaches the east edge of the chasm below
standing height. Up and Shift pull the Prince back onto row 1 in
room 13. He runs east past the bowing Birdheads and catches the ledge
to the stairs at 32:12. The stairs request level 14 at update 3815.
The separate [altar fixture](temple-shadow-continuous.md#drawing-a-sword-and-carrying-the-flame)
also exercises voluntary transformation after acquiring the Flame.

## Can the abandoned body hold the gate?

Two paired native cases supply standing positions at local X 53
and 56 in room 10's middle passage. Both transform through the
original inputs. The settled bodies are at X 18 and X 21.
The Shadow runs west into room 11 and idles for 150 updates.
The body at X 21 continues to depress plate 10:10 with the gate
at 237, while the body at X 18 leaves the plate up and the gate
at zero. The observation covers the split body while the Shadow
is in the neighboring room. It leaves the path after reunion open.

The [range replay](level13-shadow-plate-range.md) follows the second case
through five rooms west and a separate descent. It isolates the release by
shifting the body three pixels while the Shadow stays in room 28.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level13_shadow_bridge
```

The replay inherits the [native FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The scythe contact branch is `5:5894–58a0`. It uses original movement,
opponents and terrain across the whole sampled route. At the altar it sets
the clock-ready word `a5-0x4fce` and carries back the admission flag from
original `KeepTime`. The continuous run uses the original positions,
life changes, opponents, terrain and stairs. Body reporting
checks the tag written at `4:2302–2304` together with the live slot's
type. The room-9 Birdhead shares the tag and loads as type 2.
The plate comparison supplies placement in room 10 and uses the
original pressure path at `5:127e`. The campaign clock beyond the death
prompt, audiovisual playback and the transition after requesting level 14
are outside this run. The combat controller reads the current actor poses
and spacing to choose keys.
