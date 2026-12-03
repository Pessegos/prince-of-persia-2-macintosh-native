# Temple Shadow transformation, crossing, saves and retry comparison

Verified 2026-12-03 against the preserved Macintosh program with original
`LEVL 2009–2013` and the Windows worktree at the time of this comparison.
Rooms are one-based and cells are zero-based. Local X excludes the
207-pixel origin. The Windows scenes are hidden and use temporary user data.

## Transformation and room crossings

The probe runs the actual rapid turns at the initial position of each Temple
level with 12/12. The Macintosh reaches type 1 at 4/4 in all four levels.
The Windows input flips facing eight times in each level and the Prince
ends in type 0 at 12/12. The same Windows build executes the genuine
transformation in the level-14 controls below. The native threshold and
small-health cases are in the [initial transformation probe](temple-player-shadow.md).

For a separate Windows movement test, the probe supplies type 1 at the
native Shadow's settled X, row and facing. The actor takes the same links
under the original input direction changes. The test samples the room and
life at the outward and return cuts. It leaves the player-position
differences between engines visible in the report.

| Level | Rooms visited | Macintosh reunion |
| --- | --- | --- |
| 10 | 22 → 11 → 22 | Human at 4/4, SEQS 231 |
| 11 | 5 → 1 → 5 | Human at 4/4, SEQS 231 |
| 12 | 19 → 8 → 19 | Human at 4/4, SEQS 231 |
| 13 | 3 → 20 → 3 | Human at 4/4, SEQS 231 |

Both engines finish their outward and return cuts at 4/4. The supplied
Windows type 1 is a movement control. The voluntary transformation
and abandoned body in the Temple remain prerequisites for a Windows test
of reunion with Down and of a full mixed clear there.

## Checkpoint capture and version-2 saves

Each Temple fixture starts at the same real supporting-foot cell with
12/12 and an empty checkpoint. The original `2:6b8c–6b94` requires type 0.
The Macintosh captures all four points with type 0 and none with type 1.
Windows captures all four with either supplied type. The Windows
version-2 writer and reader resume the human Prince at 12/12 at the
checkpoint captured in each fixture.

| Level | Slot and room:cell |
| --- | --- |
| 11 | Slot 2 at 6:17 |
| 12 | Slot 1 at 11:10 and slot 2 at 2:9 |
| 13 | Slot 1 at 32:19 |

In a genuine Windows level-14 transformation at room 4, local X 226,
the first checkpoint capture is on update 43. The controlled actor is
already type 1 and its capacity is 7. The snapshot keeps that capacity
while the body finishes collapsing and the Shadow settles at 4/4. The
corresponding original turn control reaches 4/4 with an empty checkpoint.
This supplements the supplied Temple admission cases without requiring
the Windows Temple trigger.

## Death, retry and saved capacity in the level-14 control

Both engines transform in room 4, go east to room 5 and fall into the
chessboard void. Both return to the body with death method 3 at 0/4. The
checkpoint condition differs between the two runs below. In the first,
the probe captures a checkpoint at 12/12 before transformation. In the
second, it starts farther east at X 287 and completes the same route
without capturing or clearing a checkpoint in either engine.

| Condition | Macintosh restore | Windows Space retry | Windows version-2 save made as Shadow |
| --- | --- | --- | --- |
| Checkpoint at 12/12 | Human in room 4 at 12/12 | Human in room 4 at 12/12 | Loads human in room 4 at 12/12 |
| No checkpoint | Human in entry room 1 at 12/12 | Human in entry room 1 at 4/4 | Loads human in entry room 1 at 4/4 |

The Macintosh supplies 12 to the original entry-capacity word and calls
world restore `2:1922` and actor setup `2:5cf4` directly. The Windows
probe waits for the real retry admission and sends Space through the
scene's key handler. Windows `restart_level_now` falls back to the current
maximum when there is no checkpoint or initial potion capacity. The
version-2 `capture` uses the same fallback. The probe also writes an
equivalent version-1 compatibility snapshot while still in Shadow form.
Its reader rejects the live type-1 actor with `Saved actor is out of range`.
Version 2 resumes progress at an entry or a checkpoint in both cases.

The [native Temple fall and restore](temple-shadow-followup.md#level-13-dying-away-from-the-body)
also exercises a fatal fall in level 13 with and without a checkpoint.
Both native branches restore the original 12-point capacity. A genuine
Windows Temple death and reunion still depend on the voluntary trigger and
abandoned-body lifecycle there. The matched Windows retry above is a
control in the level that already has those behaviors.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_rebirth
```

The executable cases use the [FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The fixture supplies entry health and the seed, keyboard axes and selected
placements. The checkpointed level-14 retry supplies the actual slot-2
save before transformation. The Windows save check runs the same on-disk
encoder and decoder as the game, with a temporary file. The report stops
at the restored actor state. Native UI prompt handling and cross-format
Macintosh-to-Windows save compatibility are outside the comparison.
