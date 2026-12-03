# Shadow body loss on a full room cut

Verified 2026-12-03 with the preserved Macintosh executable, `LEVL 2012`
and `LEVL 2013`. Room numbers are native and one-based. Local X excludes
the 207-pixel origin. The test supplies opponent records to make four- and
five-occupant destination banks. The Shadow transforms and crosses with
normal controller input.

## The altar chasm in level 13

The Prince starts in room 29 at native X 383 with 12/12. Turning leaves the
body at local X 166. The destination, room 4, keeps its original resident.
The other records are copies of that Birdhead with supplied positions on
the west side. When the Shadow enters, the source bank loses the body
record in both cases. `6:3394–33a0` calls the add routine at `6:358e`.
Its count check at `6:35ce–35d2` drops an incoming record if five are already
present. The transfer's failure leaves no body for a later room cut.

| Occupants before the cut | Arrival in room 4, update 122 | Fatal fall, update 144 | Body-return update 148 |
| --- | --- | --- | --- |
| Four | The body is in slot 4, local X 676 | Shadow at 0/4, method 3, with room 4 still in view | The body has moved to slot 3. The dead human returns to room 29 at X 166 |
| Five | No body | Same fall | Four records remain. The lookup returns index 4 and reads a stale type-2 Birdhead slot. The controlled actor becomes type 2 in room 4 at 0/4 |

`CutToKidRoom` at `4:2338` calls `GetKidIdxAsOpp` at `4:2442`.
When no body matches, the lookup returns the active count. The caller at
`4:2362–2366` uses that index directly. In the five-occupant case, the
loaded slot has native X 275, so the altar hook also selects SEQS 230 on
that frame.

Both cases were repeated with a checkpoint captured as human in room 32,
cell 19 before the supplied placement. The checkpoint pointer stayed
the same. Direct calls to the native restore and actor setup, `2:1922`
and `2:5cf4`, request a human at 12/12 in room 32 with the checkpoint or
room 3 without it, including when the preceding lookup selected a Birdhead.

### Space through the original event loop

`probe_temple_shadow_retry` repeats the same setup with and without the
checkpoint, then enters the already-running `RestartGame` loop at `2:5c7e`
after transformation. It supplies the Macintosh Left-arrow KeyMap bit for
50 updates and an unmodified Space key-down `EventRecord` (`what=3`,
`message=0x3120`) at updates 51, 57, 90 and 120, or until re-entry. This
runs the original outer and inner `FrameAdv`, `ReadKeyboard`, `HandleEvent`
and the retry gate. The Shadow arrives in room 4 on update 23, falls to
room 0 at 0/4 on update 45, and triggers the body lookup on update 49.

| Destination occupants | Space admission | Without checkpoint | With checkpoint |
| --- | --- | --- | --- |
| Four | Update 51 is refused at `ALIVE=1`. Update 57 is accepted at `ALIVE=7` | First view is room 3, row 1, local X 214, human at 12/12 | First view is room 32, row 1, local X 471, human at 12/12 |
| Five | Update 51 is refused at `ALIVE=0` for the type-2 actor. The unmodified sprite lookup stops the headless run at update 52 | No re-entry before the stop | No re-entry before the stop |
| Five, with missing shape extents supplied | Updates 51, 57, 90 and 120 are all refused at `ALIVE=0` | No re-entry through update 240 | No re-entry through update 240 |

In both accepted runs, `2:4918` sets the retry flag, `2:612a` consumes it,
and `2:5c82` receives level 13 from `FrameAdv`. The same `RestartGame`
loop loads the original level map (`3:57fa`), calls the rebirth restore
(`2:1922`) and resets the actor (`2:5cf4`). The first view is sampled at
`2:5fbc` after the cut. In the five-occupant runs, type 2 skips the death
counter increment by branching at `4:3bfe`. The retry gate at `2:4804`
requires `ALIVE > 6` with time remaining and the normal controller, so the
attempts never reach the additional altar veto at `2:490e`.

The unmodified lookup uses shape index −41 for the Birdhead during
SEQS 230. `17:676e` dereferences a handle from before the shape table and
Unicorn reports an unmapped read. The diagnostic continuation supplies no
extents only for negative type-2 shape indices at `17:673a`. It makes no
changes to actor type, life, death counter, event decoding or retry logic.
The late key attempts are confirmed under that supplied endpoint. To see
whether the unmodified game reaches those same updates, replay the exact
five-occupant state in a full Macintosh environment with its own graphics
heap and observe the lookup and later Space events. The Unicorn fault alone
does not establish that the Macintosh application crashes there.

## The level-14 chessboard control

Both engines start with the Prince standing in room 4, row 1, local
X 226 and health 12/12. The supplied room-5 records come from the original
room-10 guard template. The same four or five records are used in each
engine. Both transform to 4/4 and cross over to the chessboard.

| Engine | Four occupants | Five occupants |
| --- | --- | --- |
| Macintosh | Carries the body into room 5. The void fall returns a dead human to room 4 at X 241. The view then switches to the bedroom in room 11 | Room 5 never receives the body. The void fall leaves the controlled Shadow dead in room 5. There is no bedroom cut through update 149 |
| Windows | Keeps the body in room 4. The void fall returns to it at X 241, the bedroom appears, and Space restarts at the checkpoint with 12/12 | The same sequence completes with all five occupants still present at arrival |

The Windows port stores the abandoned body separately from `room_encounters`
in `FinalMagic.body`, so its lifetime is independent of the destination guard
count. It is an existing safeguard to preserve. The native direct restore
also returns to room 4 at 12/12 in both cases. The native and Windows
movements are checked at the relevant milestones. Their full input timelines
and animation updates are outside the comparison.

A separate [terrain replay](temple-shadow-body-physics.md) follows the
body after losing its footing, including a reunion after a fatal landing.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_body_loss --compare-windows
.venv\Scripts\python.exe -m tools.probe_temple_shadow_retry
```

The original cases inherit the [FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The probe supplies the starting placements and health, copied NPC records,
keyboard axes and QuickDraw seed 1. In level 14 it calls the original
checkpoint save with slot 2. The Windows comparison uses a hidden scene
with temporary user data. It supplies the equivalent raw NPC records before
the real room cut and uses the existing retry key handler. The event-loop
probe retains the base fixture's placement, seed, resource, timing,
checkpoint checksum and audio endpoints. It also supplies the Event Manager
queue, key map, tick count, free-memory reply, no front window and the
listed drawing and sound endpoints in `NativeTempleRetry.DEVICE_CALLS`.
This verifies Space admission and first-room state in the original code.
It does not measure audiovisual output or host keyboard timing.
