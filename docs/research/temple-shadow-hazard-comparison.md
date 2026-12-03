# Temple Shadow combat, trap contact and altar controls

Verified 2026-12-03 with the preserved Macintosh program and the matching
level resources. Room numbers are native and one-based. Local X excludes
the 207-pixel origin. Windows uses a hidden scene and temporary user data.

| Case | Macintosh | Windows |
| --- | --- | --- |
| Generate a Birdhead when running from level 10 room 22 into room 11 | A human generates a Birdhead. The genuine Shadow generates none | The human generates one. Supplying type 1 before the run suppresses generation |
| A Birdhead already swinging in room 11, poses 153 → 154 | The human loses 1 HP. Type 1 keeps 12/12 | Both targets lose 1 HP. Type 1 selects SEQS 183 instead of the human's SEQS 74 |
| Ctrl to draw the ordinary sword in the level 10–13 starting rooms | Genuine Shadow draws, selecting SEQS 55 at 4/4. Down sheathes and rejoins the body | Supplied type 1 draws and sheathes at 4/4. The Temple fixture has no body to rejoin |
| Standing near the resting flaming sword in level 12 room 7 | Proximity to the human wakes it at 6 HP. Type 1 leaves it at pose 213 with 0 HP | The same admission outcomes. The sampled human case has different timing and HP after combat |
| Extended scythe at level 13 room 20, X 234 and phase 2 | The human dies with method 5. Type 1 stays at 4/4 | The same life and contacted poses |
| Five Left updates into wall spikes at level 10 room 13 | The human dies with method 4. Type 1 stays at 4/4 | The same life outcomes. The Shadow position and spike phase after five updates differ |
| West side of the level-13 altar, native X 335 | Both types burn, select SEQS 230, and get death method 16 and flare 133 | Same |

The generation test precedes the state change in the strike test.
For strike contact, the original and the Windows replay each build the
encounter via real movement and generation with a human. At pose 153 the
probe supplies only the controlled actor type. The strike follows on the
next update at pose 154. The positions and RNG streams across engines are
outside the match. The paired forms within each engine start that update
with the same positions and opponent state. `6:3a12–3a20` governs generation.
`6:5916–593a` governs native strike admission and skips type 1. The
[awake flaming sword fixture](level12-shadow-sword.md) already reproduces
the same type-specific damage difference for a level-12 strike.

The blade control supplies phase 2 to both halves. `5:5894–58a0` skips
the native contact check for type 1. The spike fixture clears the wall
tile's foreground before moving. Native `5:3b06–3b16` bypasses damage for
type 1. The supplied Shadow controls have phase 1 in the Macintosh and 2
in Windows. Both human controls have foreground 240 after the strike.
The [genuine Macintosh Shadow run](temple-shadow-continuous.md#blade-and-wall-spike-contact)
also survives and samples phase 143 with the body present.

The altar test samples `10:2a62–2ac6` for the controlled actor. The original
[scripted death and Flame route](level13-shadow-bridge.md) covers the
other Shadow at that altar, the scripted opponent that moves on behalf
of a dead human and delivers the Flame. The Windows altar tests also run
the scripted actor. The voluntary Shadow and the scripted altar actor
use distinct states.

## Reproduction

```powershell
.venv\Scripts\python.exe -m tools.probe_temple_shadow_hazards
.venv\Scripts\python.exe -m tools.probe_level12_shadow_sword --compare-windows
```

The native cases inherit the [FrameAdv endpoints](temple-shadow-continuous.md#reproduction).
The probe supplies the starting HP and seed, keyboard axes and selected
actor placements or types. The resting sword fixture supplies its original
alternate resource bank. The scythe case supplies the extended phase and
the spike case supplies resting foreground. The recorded state changes
cover the tested simulation frames. Full combat scheduling equivalence,
device playback and rasterization are outside this comparison.
