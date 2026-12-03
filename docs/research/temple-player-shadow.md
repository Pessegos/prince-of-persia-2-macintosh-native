# Voluntary Shadow Man in the Macintosh Temple

Verified 2026-12-02 against the preserved Macintosh executable and `LEVL`
2009–2012. The Windows comparison used `823d09b`. Room and cell references
below use native one-based rooms and zero-based cells.

The [comparison overview](temple-shadow-comparison.md) links the complete
original routes, matched Windows controls and verification limits.

## When it works

The standing-turn controller `6:115c–1184` calls `4:1fb2` for environment 2,
which all four Temple levels use. It also calls it for environment 6, with a
specific level-14 exclusion in rooms 1 and 2. `6:0c3a–0c4e` and `6:1014–1024`
update the turn counter and blink through `4:2174`. Consecutive rapid turns
are needed. The ordinary standing pose resets the count.

The native replay reaches Shadow Man in the initial rooms of levels 10, 11,
12 and 13, respectively 22, 5, 19 and 3. Turn four begins the blink and drain.
Turn eight leaves a type-0 body in the opponent bank (`4:2206`) and makes the
controlled Kid slot type 1. The body advances in the same frame and drains
three more points while falling (`6:0bcc`). Down beside the settled body
uses `6:1068` → `4:1f1e`; the merge runs at `6:0b5a` → `4:25ce`. The actor
becomes type 0 again and retains the Shadow's current and maximum life.

| Starting HP / capacity | End of turn eight | Body settled | After Down |
| --- | --- | --- | --- |
| 8 / 12 | Human collapses at 0 HP | Dead | — |
| 9 / 9 | Shadow, 4 / 4 | 1 / 1 | Human, 1 / 1 |
| 9 / 12 | Shadow, 4 / 7 | 1 / 4 | Human, 1 / 4 |
| 12 / 12 | Shadow, 7 / 7 | 4 / 4 | Human, 4 / 4 |

The manual's nine units refer to **current HP**. With 8 current HP, even a
12-point capacity fails. In a separate level-10 run with 4/12 the human
collapsed on turn seven and the original registered Temple death method 13
(`4:2010–203e`). The eighth-turn failure at 8/12 followed the separate
`4:207e–2094` branch. In the level-14 room-1 control the same input preserved
12/12 and never transformed.

## What changes in the temple

| Case | Native result |
| --- | --- |
| Level 10, room 22 → 11 | At the same running position, a human spawns a Birdhead and the Shadow does not. `CheckOppGenPts` `6:3a12–3a20` rejects type 1. This covers new arrivals from generation points. Existing active enemies and every response to a Shadow need their own checks. |
| Level 10, room 22 → 11 → 22 | The Shadow uses ordinary room links. The original carries the body's bank record in the new room's coordinates, with the body physically offscreen. Its port-relative X is 213 in room 22, −297 in room 11, and 213 back in room 22. Down there rejoins the body with 4/4. |
| One open exit in each of 10–13 | Up selects the stairs (SEQS 70) for type 0 and a vertical jump (SEQS 28) for type 1. The type-0 requirement is in `6:0e46–0e4a`. |
| One closed trapdoor in each of 10–13 | The supporting foot of type 0 opens the platform and starts a fall. The type-1 actor stands on the closed platform. This is the direct-foot branch of `10:2540–25a8`. Collapse triggered by nearby rubble or an already moving door is a different case. |
| Level 12, unawakened flaming sword | The recovered proximity check also requires Kid type 0 (`4:13e6`). Check the complete encounter when a Shadow passes it or a human rejoins nearby. [Earlier rule recovery](flame-sword.md) |
| Level 13, west of the altar chasm | An already transformed Kid at native X 335 on row 1 still burns (SEQS 230, method 16, flare 0x85). `10:2a62–2ac6` acts on the controlled Kid. The scripted shadow is a distinct opponent spawned by the altar after a qualifying death on the east side. [Altar recovery](temple-altar.md) |

The ordinary Temple Shadow uses the dark palette. `4:2590` admits the flame
for mode 13 or for the life-based condition in environment 6. The fireball
call at `6:1f64–1f72` is gated to environment 6 as well.

## Windows comparison and test scope

A hidden scene with 12/12 at the start of each Temple level held the
alternating direction sequence without a life drain or change to type 1.
The level-14 room-4 positive control reached type 1 and settled at 4/4. The
ordinary turn path in `pop2/scene_prototype.py` calls an environment override,
and only `Final` supplies it. `Temple.shadow()` is the scripted altar actor.
The Windows special-case down-cut vetoes and falling-death handling for a
controlled Shadow are scoped to environment 6. A supplied type 1 can take
an ordinary vertical link in the Temple, as shown by the level-10 slab
comparison. Legacy live snapshots reject type 1. The current version-2
save format resumes at a checkpoint or level entry in human form. The
[follow-up](temple-shadow-followup.md) checks those save paths, original room
crossings and checkpoints, and the level-13 body return and altar.
The [paired mechanism comparison](temple-shadow-mechanism-comparison.md)
runs open stairs, closed trapdoors, hard impacts, a timed plate and flasks
in both engines with supplied actor types.
The [paired rebirth and movement comparison](temple-shadow-rebirth-comparison.md)
runs the Windows entrance turns and the four controlled crossings. It
also reproduces checkpoint admission, progress saves and genuine Final retry.

The [mixed native replays](temple-shadow-continuous.md#what-remains-to-compare)
finish levels 10–13. Each uses actual transformation, a room cut, reunion
and a human exit. The [follow-up](temple-shadow-followup.md#level-13-dying-away-from-the-body)
also exercises death away from the body and rebirth. The ordinary Windows
routes provide regression controls. A comparable Windows mixed run needs
the voluntary Temple trigger and its body lifecycle. The stairs require
type 0, so a progression check changes back to human before exiting.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_player_shadow
.venv\Scripts\python.exe -m unittest -q tests.test_temple_arrival tests.test_temple_routes tests.test_temple_exits tests.test_temple_altar tests.test_final_magic
```

The native probe checks 17 Temple starting-health cases, 13 merges, two
crossing traces, paired exit and trapdoor cases in each level, paired altar
burns, and the level-14 control. It runs original `ResetFrameVars` (`2:68c0`)
and `FrameAdv` (`2:6224`) with matching LEVL headers and Kid/Birdhead frame
resources. Starting health, random seed 1 and controller axes are supplied.
The inherited harness supplies device drawing, palette and audio endpoints,
resource handles, seeded QuickDraw RNG, memory/rectangle traps, and the
checkpoint checksum. The exit and trapdoor comparisons relocate the actor
and select its type. Exit openness is supplied explicitly. The altar case
checks admission and the initial burn, and does not continue through death
and body return. The probe does not cover rasterization, audio playback or
complete Shadow routes. The existing 104 focused Windows tests passed.
