# Level 12 Jinnee flask and return gate in both forms

Verified 2026-12-02 with the preserved Macintosh executable, `LEVL 2011`,
the original Jinnee graphics bank, and the hidden Windows route harness.
Rooms are one-based and cell indices are zero-based. The probe supplies a
standing placement by the real flask at 23:24, at native X 438 on row 2.
Both gates start closed as in the original level data. The Shadow goes
through the actual turn sequence before drinking. Both forms use Shift
for 50 updates, Down for 15, and idle through the end of the observation.

## What happens to the gate

The human drinks the flask. SEQS 111 calls `4:1d7e` and creates the
type-12 Jinnee. He passes through the still-closed local gate at 23:28,
presses plate 23:29 and opens **the return gate at 18:19**. The first
plate word is 8361 (169 with bit 0x2000). The return gate advances to
237 and eventually returns to zero. These are elapsed update indices
from the first Shift update in each harness.

| Event | Macintosh | Windows |
| --- | ---: | ---: |
| Jinnee first present | 16 | 27 |
| Plate 23:29 depressed | 62 | 73 |
| Return gate first moves (phase 4) | 63 | 74 |
| Jinnee removed | 80 | 91 |
| Return gate reaches 237 | 108 | 119 |
| Return gate reaches zero again | 208 | 219 |

With the traces aligned on the appearance of the Jinnee, his presence
and both the plate and return-gate foreground words match on all
233 overlapping updates. The 11-update difference before the release
is a difference between the two harness runs. The comparison leaves
its cause open.

In the genuine Shadow run, the same flask disappears. The native
Shadow rejoins the body with Down. Its held-kind word remains 6. The
Jinnee never appears and the plate stays up and the return gate at zero
through all 260 updates, including 195 idle updates after releasing
Down. In the Windows fixture, the actor type is supplied as 1 since
Temple transformation is unavailable there. The flask, plate and gate
show the same outcomes through 260 updates.

The [player's Macintosh recording](level12-video-route.md#walkthrough-in-capture-order)
shows a separate route to the stairs that skips the entire Jinnee branch.
It uses the northern gate preparation and the western return through
rooms 16, 6 and 17. This establishes that the Jinnee is optional for
level completion.

## What movement changes after the Shadow drinks

A second native pair runs east after the genuine Shadow drinks the
flask. In the human branch, Down restores the Prince before he runs.
He stops at X 462 in room 23 and never presses the plate. In the
Shadow branch, the local gate at 23:28 stays closed while the Shadow
runs through it. The controlled actor presses 23:29 at X 496, and the
return gate begins moving on the next update. No Jinnee appears.
The Shadow enters room 25, turns back and rejoins in room 23 with
4/4 and the return gate at 206. The hidden Windows comparison
supplies actor type and a standing pose at X 239. The human is
blocked and the Shadow opens the gate, with no flask used in that
fixture.

The Shadow can also leave the body in room 18 and bypass the
entire timed return. Starting at a supplied standing position on
the western side, the genuine Shadow reaches room 23, drinks the
flask, and goes directly west. It runs to X 29 at the foot of the
spiked wall in room 24, holds Up to climb, then takes a careful step
left through the closed gate into room 18. Down restores the human
at X 448 with 4/4. Gate 18:19 stays at zero and the eastern opening
plate stays untouched on every sampled update. This is a continuous
input replay of the branch from room 18.

The two returns distinguish body placement from the flask effect.
The shadow-side gate predicate at `4:5b3a–5b4c` bypasses collision
for type 1 in the Temple. The flask's missing release does not
force a retry when the body is left on the western side.

## Reproduction

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m tools.probe_level12_jinnee_gate --compare-windows
.venv\Scripts\python.exe -m unittest -q tests.test_jinnee
```

The probe uses native FrameAdv `2:6224`, flask admission
`4:45dc–45fe`, release `4:1d7e` reached from `4:2df0`, CheckPress
`5:127e` and the real gate animation. In addition to keyboard, display,
palette, sound, resource-handle, RNG, memory, rectangle and checksum
services in the [base harness](temple-shadow-continuous.md#reproduction),
the flask cycle fixture preinstalls original Jinnee FRAM, AFRM and shapes
because the art-bank switch is supplied. The native movement trials
start in rooms 23 and 18 and retain the standard Birdhead bank.
Rasterization, actual device playback and entry-to-stairs coverage
are outside this comparison. The
[complete mixed replay](level12-shadow-route.md) uses the same
closed return gate and goes on to the original stairs.
