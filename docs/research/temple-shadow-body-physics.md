# The abandoned body on loose floors and at a scythe

Verified 2026-12-03 with the preserved Macintosh executable. Room numbers
are native and one-based. Local X excludes the 207-pixel origin. The
body is an original actor produced by the eight standing turns in each
Shadow case. The tests supply 12/12 at the start.

## The level-10 slab

The probe places the human in room 12, row 2, at local X 59. It
leaves the original loose tile at 12:21 and the stairs at 19:15 in
their initial terrain state. The original slab releases during the
replay. At update 167, the controlled Shadow and the body are both
in room 19. The body is still falling at X 77, Y 162, pose 105.
It reaches X 51, Y 346, prone pose 185 at update 172 and its life
has gone from 4 to 0. The Shadow stays at 4/4 through the landing.

At update 187, the Shadow stands at X 124. The body still has no
life and its native ALIVE field is 6. Six updates of
Left, eight neutral and 35 of Down take him back to the body. The
original reunion at `4:25ce` removes the body and restores the
human actor at 4/4 in SEQS 231. The slab activates the actual exit
as it falls on the lower plate at 19:21. The stairs reach phase 79.
This is a live floor-and-reunion replay from a supplied starting
position. `6:00a6` and `6:0214` are the original fall and landing
handlers. The fall measures the body slot's life separately from
the controlled character's life and their registered death state.

## The extended scythe in level 13

In room 20, both cases sample local X 234, row 1, facing right,
with the supplied phase 2 on both blade tiles. The first case
repositions the original settled body while the controlled Shadow
stands at X 423. The second places the standing human at X 234.
Both run `CheckScytheHit` at `5:588a` and reach the original rectangle
test at `5:58fa`. The prone body stays at pose 185 and keeps its
four life points. The upright human takes the collision branch at
`5:5942` and reaches 0/12 with death method 5 on the same update.

## Removed floor while the Shadow is in the next room

The original and Windows level-14 fixtures start the Prince at
room 4, row 1, local X 226. They transform on the original floor
and cross to room 5. The supplied terrain change clears cells
13–15 of room 4 while room 5 is in view. This isolates what happens
after the supporting floor has disappeared.

| Sample | Macintosh | Windows |
| --- | --- | --- |
| After 30 updates with room 5 in view | The body stays on row 1 at Y 226, projected at X −269 in room 5 | The body stays at its stored room 4, row 1, X 241 |
| Room 4 returns to view | The body is again at X 241, row 1 at update 134, and begins falling on the following update | The body stays at X 241, row 1 |
| After the resulting fall window | The body reaches pose 185, Y 466 and 0 HP at update 143. Y is relative to room 4 | The body stays at the original height even 24 updates after the return |

The original control with intact cells keeps the body at Y 226
after returning. The controlled Shadow keeps 4/4 in every branch.
Windows advances the collapse sequence via `Final.advance_body`
and stores a separate body without a terrain update.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_body_physics --compare-windows
```

The Macintosh cases inherit the [FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The probe supplies the starting placements and health, QuickDraw seed 1,
and keyboard axes. The scythe comparison supplies the blade phase and
contact position. The offscreen support comparison supplies the tile
removal after a real room crossing. The Windows comparison uses a hidden
scene and temporary user data. It samples equivalent milestones in the
shared room layout. Audiovisual output and frame-by-frame movement parity
are outside this comparison.
