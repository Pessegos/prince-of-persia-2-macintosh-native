# The abandoned body keeps level 13's timed gate open across rooms

Verified 2026-12-03 with the preserved Macintosh executable and `LEVL 2012`.
Rooms are native and one-based. Local X excludes the 207-pixel origin.
The probe supplies the human standing at local X 56 in room 10, row 1,
with 12/12. The original turn inputs leave the body at local X 21 over
plate 10:10. The Shadow starts at 4/4. The plate's foreground is 8299
(`0x206b`) and gate 19:11 holds phase 237.

## The original route west and down

The Shadow runs west through room 11, climbs to row 0, jumps to the lower
ledge in room 19 and pulls up through the gate. The original plate remains
held during five westward cuts. The projected positions below are local to
the active view. The body stays on the plate in room 10 throughout.

| Active view | Elapsed update | Body X in that view | Plate and gate |
| --- | ---: | ---: | --- |
| Room 10 after transforming | 172 | 21 | 8299 and 237 |
| Room 11 after settling | 196 | 531 | 8299 and 237 |
| Room 19 after the lower ledge climb | 340 | 1041 | 8299 and 237 |
| Room 32 after 150 idle updates | 811 | 1551 | 8299 and 237 |
| Room 2 after 150 idle updates | 1004 | 2061 | 8299 and 237 |
| Room 28 after 150 idle updates | 1197 | 2571 | 8299 and 237 |

The same input tape has a return branch. From room 28, the Shadow goes
east through 2 and 32 to room 19. An eastward hop then falls through
rooms 22, 27 and 30 into room 25. After another 150 idle updates there,
the body is projected at X 1041 and Y −1214, and the plate and gate still
read 8299 and 237. These are four successive downward cuts from room 19.

## Moving the body releases the same plate

The paired control takes the same update-1197 snapshot in room 28.
In one branch everything stays in place. In the other, the probe supplies
a three-pixel left shift to the body's live X and its backing room record,
equivalent to moving it from X 21 to X 18 in room 10. The Shadow stands
in the same position in both cases. The unchanged branch holds plate
8299 and gate 237 throughout the 150 updates. With the body shifted, the
gate falls to 236 on the first update and reaches zero by update 120.
The plate is back to 107 by update 16. The comparison observes the gate
clock from the same view in both branches.

The unchanged body reaches the call to `PushPlate` at `5:139e` once per
update in room 28. The shifted body reaches it zero times. `5:127e` is
the support and mechanism check, and `5:240c` is the plate push on this
branch. The active-view copy preserves the offscreen press even with a
large projected X or a negative projected Y.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_level13_shadow_plate_range
```

The probe inherits the [native FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The long route uses the original terrain and opponent banks, from the
supplied starting placement and health. Only the paired release branch
changes the post-entry body state. The trace ends in room 25 after the
downward excursion. Campaign time, audiovisual playback and a Windows
mixed-route comparison are outside this run.
