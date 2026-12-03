# Continuous Macintosh Shadow Replay and Temple Interactions

Macintosh executable and LEVL 2009–2012, checked 2026-12-02. Native rooms
are one-based and cells are zero-based. The [earlier checks](temple-shadow-followup.md)
cover transformation in the four starting rooms, a room cut and reunion in
each, checkpoint admission, timed plates, the flaming sword, and level-13
death and rebirth.

## Level 10, entry to exit with voluntary Shadow

A complete input replay starts at the original level-10 placement in room
22 with 12/12 supplied, the original opponent records and seed 1. From that
point, the harness supplies keyboard axes. No stage changes the character's
position, opponent bank, tile state or health. The sequence stops when the
original level-completion opcode requests level 11.

| Event | Native room | Health | Result |
| --- | --- | --- | --- |
| Start | 22 | 12/12 | Human, current level 10 |
| First Birdhead defeated | 11 | 11/12 | Normal sword fight and sheath |
| Eight rapid turns and body collapse | 11 | 3/4 | Shadow, body at local X 446 |
| Cross right into the neighbor | 8 | 3/4 | Body appears in the active bank at local X −64 |
| Return and crouch next to the body | 11 | 3/4 | Human, SEQS 231, body record removed |
| Climb and cross room 14 | 8, 14, 12 | 3/4 | Arrive in room 12 with the loose slab intact and the exit still closed |
| Run across the loose floor and trapdoor | 12, 19 | 2/4 | Fall to the exit balcony, and the original slab opens the door below |
| Enter the open stairs | 19 | 2/4 | SEQS 70 requests level 11 (update 804) |

Room 11's native strike timing needs a different input sequence from the
existing Windows route. The new replay fights the Birdhead before changing
form. The standard trigger, shadow movement, reunion and stair handoff all
occur during the same run. The older staged exit remains a useful isolated
check. In an original control run, the current Windows level-11 key script
reached the timed gate. Removing an extra climb allowed it to reach room 23,
where the local Birdheads stopped the normal route. A different jump entered
room 31 at 11/12. Room 31 is below room 23 and does not advance the documented
route towards room 25 above. The level-12 audit inputs diverged near rooms 1
and 8. Both level-13 Windows scripts died at the room-20 scythe in the original.
The [blade replay](#blade-and-wall-spike-contact) retraces that approach
from the original start and passes the scythe as Shadow. The
[level-13 continuation](level13-shadow-bridge.md) resumes in human
form and reaches room 19 in the same execution.

The [complete level-11 replay](level11-route-bridge.md) uses voluntary
Shadow to defeat the fixed Birdhead, drink a small flask and rejoin the
body. That run completes the remaining route in human form.
The [complete level-12 replay](level12-shadow-route.md) opens the
eastern exit plate as Shadow and rejoins in room 17 before the western
return through rooms 10, 9 and 8.

## Potion pickup and effect

Ten original cases use the listed temple cells. Each pair starts in the same
supplied location at 2/4, with actor type 0 or 1. Shift then runs the full
pickup and drink animation. In both forms the tile changes from a flask to
floor. The effect admission at `4:45dc–45fe` depends on actor type.

| Flask | Tested location | Human | Shadow |
| --- | --- | --- | --- |
| Small red (1) | Level 10, 17:2 | +1 HP, stays at capacity 4 | Same |
| Large red (2) | Level 10, 32:16 | Refilled at 5/5 | Flask consumed, stays at 2/4 |
| Poison (5) | Level 11, 15:24 | −1 HP | Flask consumed, stays at 2/4 |
| Jinnee (6) | Level 12, 23:24 | Starts SEQS 111 and requests the release sound | Flask consumed, stays on the drinking sequence |
| Slow fall (3) | Level 13, 18:4 | Timer 228 and song 111 | Flask consumed, timer stays zero |

In a second level-12 run, a genuine Shadow drinks the Jinnee flask, then
returns to the same body using Down. The floor is still empty and the Jinnee
has not appeared after the human settles. The original held-kind word remains
6. This test stops after reunion and the next 25 idle updates. The
potion rule is already present in the Windows
`Potions.consume_events` for an actor of type 1.

The [level-12 comparison](level12-jinnee-gate.md) follows the human
Jinnee through the whole gate cycle. The Shadow can press the linked
plate itself or cross the closed gate and rejoin on the west side if it
left its body there. The player's Macintosh recording shows a separate
route to the exit that skips the Jinnee branch.

## Drawing a sword and carrying the Flame

In all four temple starting rooms, the actual Shadow produced by rapid turns
can draw the ordinary sword with Ctrl. The request becomes SEQS 55, the armed
word becomes 1 and health stays 4/4. Holding Down puts the sword away and
rejoins the body. `6:1f64–1f72` reserves the projectile call for environment 6.

After the level-13 scripted altar event really gives the human mode 13, the
probe transforms him again in the same room. The fourth turn requests CTBL
2001 at offset 48. The resulting Shadow keeps mode 13. Ctrl still draws the
ordinary sword and costs no life. After putting it away and rejoining, the
human still has mode 13. From that reunion, a continuous input sequence passes
rooms 29, 13, 28 and 2, takes the open stairs at 32:12 and asks for level 14
with the Flame and 4/4 HP at update 520. The probe supplies the initial altar
placement and the prompt flag from original KeepTime as in the earlier probe.
After the scripted event, it uses only the keyboard axes. The sampled palette
is the original request. Pixel comparison and playback after the level
request are outside the replay.

## Blade and wall spike contact

The level-13 scythe runs start at native entry in room 3 with 12/12.
From there they use only keyboard input. At the approach to the blade in
room 20 the human waits and the Shadow transforms. Both are still at the
same standing X 423 and row 1 when they start running left towards the
blade at cells 13 and 14.

- Both forms start the scythe and reach local X 234 in phase 2 after
  19 updates. The blade kills the human (SEQS 113, method 5) and the
  Shadow keeps 4/4. The contact gate at `5:5894–58a0` admits types 0 and 2.
- The Shadow continues left through room 9. Letting it coast drops it
  into room 16 with the body record still present at local X 943.
  At the same split, turning around instead returns it to room 20.
  Down beside the body restores human form at update 501 with 4/4.

The level-10 spike comparison supplies the approach in room 13, then
clears the foreground for cell 26 to zero before the identical run. At
the fifth approach update both actors are at local X 396. The human dies
(SEQS 51, method 4) and the spikes become bloodied (240). The Shadow
activates them (143) and keeps 4/4. `5:3b06–3b16` exits the damage
routine for type 1.

The Windows `Scythes.cut` and `WallSpikes.contact` predicates already
exclude actor type 1.

## Full destination bank

The level-10 body passes from room 22 into room 11 with the Shadow during
ordinary input. For this comparison, the destination has four or five
supplied opponent records derived from the genuine level-10 Birdhead
record. With four, the body occupies the remaining slot and returns to
room 22 when the Shadow turns back. With five, the body disappears from both
room banks. On return to room 22, Down selects SEQS 71 but the living actor
stays in Shadow form. `6:3304` removes the source before `6:358e` tries to append
at the destination. The five-opponent fixture does not establish how often
normal gameplay reaches that state. The original loss is an edge case to
keep in mind alongside the project's approved capacity safeguards.
The [full-bank fall comparison](temple-shadow-body-loss.md) also
tracks what happens on death after the body is lost in levels 13 and 14.

## What remains to compare

The original requires a human to enter the exit stairs, so a clear that uses
voluntary Shadow must rejoin the body. Continuous mixed clears exist
for levels 10–13, including the [level-13 climb, altar and exit](level13-shadow-bridge.md).
Each replay starts independently with 12/12. The level-12 return gates and
Jinnee flask and the [active sword contact](level12-shadow-sword.md) have
bounded comparisons. The existing normal-form replays provide controls.
The Windows port still lacks the voluntary Temple trigger, so the existing
suite provides a baseline without a continuous mixed-form comparison.
The [comparison overview](temple-shadow-comparison.md) collects the paired
controls and the cases that need the full Windows Temple transformation.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_continuous
.venv\Scripts\python.exe -m tools.probe_temple_shadow_followup
```

Both tools execute original `ResetFrameVars` and `FrameAdv`. They inherit the
recorded-game harness endpoints for keyboard axes, device drawing, palette
and sound services, original resource handles, seeded QuickDraw RNG, memory
manager and rectangle traps, and checkpoint checksums. The loop reuses the
native initial placement and verifies the level and opponent headers. It
supplies starting health and the seed, leaving authentic prior-level health
collection, audiovisual playback and campaign transition outside scope.

The previous probe emitted the same report after extracting the shared altar
setup. On Windows, 236 focused tests for the Temple, final magic, rebirth,
saves and the flaming sword passed, as did 33 focused wall-spike and scythe
tests. The earlier full Windows run had 4,861 tests with 13 skips and no
failures in shared-desktop mode.
