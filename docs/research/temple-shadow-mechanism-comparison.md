# Macintosh and Windows Shadow mechanism controls in the Temple

Verified 2026-12-03 using the preserved executable and `LEVL 2009–2012`.
Rooms are one-based and cells are zero-based. The probe supplies type 0 or
type 1 at the same local position in both engines. It uses the real
Macintosh frame loop and the normal Windows hidden-scene updates. Each
mechanism sees the actor type directly. The voluntary transformation and
the abandoned body are outside these paired fixtures.

## Stairs and trapdoors in all four levels

| Input and initial state | Result in both engines |
| --- | --- |
| Up next to the open stairs, phase 79 | Type 0 selects stairs SEQS 70. Type 1 selects jump SEQS 28 |
| Five neutral updates standing on a closed trapdoor | Type 0 releases the floor (tile 0, foreground 129). Type 1 remains standing on tile 26 |
| One impact update above a closed trapdoor, pose 106 and speed 63 | Both types release the floor. Type 0 has 0/12 HP after impact. Type 1 keeps 12/12 |

The stairs cases use 19:15, 24:25, 7:23 and 32:12. The standing and
impact cases both use trapdoors 25:21, 26:14, 10:21 and 20:3. The
Macintosh harness advances 100 idle updates at level entry before
supplying the mechanism position. This settles the entry room state
before relocating the actor.

On the continuing fall at 25:21 in level 10 and 10:21 in level 12,
the residual vertical speed is 31 in both engines. The original type-0
actor is still on pose 106 and SEQS 7 at 0 HP on that update.
The Windows actor is already on pose 185 and SEQS 22. The type-1
cases agree on position, pose, SEQS and life on the sampled update.
At the two other hatches, both engines have already selected the
landing sequence on that update, including the type-0 death pose.

The independent original decisions are `6:0e46–0e4a` for stair admission,
`10:2540–25a8` for a supporting foot, and `6:01ee–0248` for the airborne
impact. A standing Shadow cannot open a hatch by weight. A hard fall as
Shadow still opens the hatch, halving velocity while airborne when the
actor continues falling. The native type-1 damage bypass is at `6:0224`.

## The level-10 loose slab

The probe also supplies both types at 12:21 with the stairs at 19:15
closed. The Macintosh type-1 actor stands on the slab through the whole
sample. The equivalent Windows actor releases it while standing, drops
to room 19 and stays at 12/12. The slab opens the stairs in the Windows
case. In both human controls the slab falls, the human lands at 0/12 and
the stairs open. Native `5:2716–2728` sends ordinary type-1 contact to the
warning path. This difference is separate from the hard-impact rule.

## The level-11 timed plate

At plate 12:4, both actors open gate 6:19. After nine updates with Right
held, they let it close. All 151 plate/gate samples agree between the two
actor types within each engine. Across engines the start and terminal
states agree, and the gate differs in timing under the same supplied
input schedule. The first four frames are identical. At zero-based
sample 4, the original is at 16 and Windows is at 20. The actor type has no
effect on that difference in either engine. The run is a comparison of
the two production timing paths, with no attempt to resynchronize them.

## Potion effects and flask state

Both engines remove the flask and agree on the endpoint HP/capacity in
all ten fixtures. The initial HP/capacity is 2/4. The table shows the
observed end of the effect check, 50 updates after holding the pickup key.

| Original flask | Human | Type 1 |
| --- | --- | --- |
| Small red, level 10 room 17 | Heals to 3/4 | Heals to 3/4 |
| Large red, level 10 room 32 | Heals to 5/5 | Stays at 2/4 |
| Poison, level 11 room 15 | Drops to 1/4 | Stays at 2/4 |
| Jinnee, level 12 room 23 | Selects SEQS 111. Windows has an active Jinnee by the end of the sample | Consumes the flask with no Jinnee sequence or effect |
| Slow fall, level 13 room 18 | Timer active | Timer stays zero |

`4:45dc–45fe` gates the type-1 potion effect. The original still keeps the
held-kind word for suppressed effects at the end of the sample.
Windows clears its held kind after the animation for every case. The
comparison treats that as a state difference and records the observed
effects separately. [Original Jinnee cycle](level12-jinnee-gate.md)

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_mechanisms
```

The original cases inherit the [FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
They supply placements, actor type, health and seed. The stairs phase,
the impact's motion/sequence cursor and the input axes are explicit in
the reproducer. The Windows run uses temporary user data. The sampled
stairs result records admission on Up. The subsequent cutscenes, native
device timing and a full mixed Windows playthrough are outside this run.
