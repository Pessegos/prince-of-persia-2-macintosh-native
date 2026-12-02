# Level 12 Shadow and the active flaming sword

Verified 2026-12-02 against the preserved Macintosh executable with
`LEVL 2011` and the hidden Windows scene. The
[earlier wake comparison](temple-shadow-followup.md#representative-temple-interactions)
shows that a Shadow already present at the approach does not wake the
resting sword. This comparison lets the sword wake and attack first.

Both harnesses place a human at local X 285, row 0, native room 7,
with 12/12. They wait for the real type-10 sword to reach attack pose
223 with 6 HP. In each pair the experiment then changes only the
Prince's actor type before advancing one update. The human control
leaves it at type 0. The comparison supplies type 1, with no body
record. The sword reaches the same strike pose 224 in every case.

| Harness | Human HP and pose at contact | Shadow HP and pose at contact |
| --- | --- | --- |
| Macintosh | 11/12, 172 | 12/12, 15 |
| Windows | 11/12, 172 | 11/12, 172 |

Eleven updates later the sword has pose 171 and 6 HP in both
Shadow cases. The native sword is unarmed at this point, while the
Windows sword is still armed. That comparison covers this interval
following the strike. It leaves extended pursuit and genuine body
reunion outside the fixture.

FrameAdv `2:627c–6280` calls TestStrike and CheckStab. Within the
per-striker routine at `6:5896`, the target type test at
`6:5916–5918` skips type 1 before strike and parry resolution. The
Windows `CombatEncounter.resolve_contacts` reaches its ordinary
`contact_allowed` and damage path for the injected Shadow. This is
a separate divergence from proximity wake-up or the availability of
voluntary transformation.

## Reproduction

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m tools.probe_level12_shadow_sword --compare-windows
```

The original FrameAdv harness supplies the
[common native endpoints](temple-shadow-continuous.md#reproduction)
and the original FlameSword FRAM, AFRM and shapes in place of its art
bank switch. Both harnesses stage the same standing placement, seed
and health, and align by sword pose. This comparison does not measure
the number of elapsed updates required for the sword to wake.
