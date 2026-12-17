# Hall of Fame and campaign time

Press **F3** during a game to see elapsed play
time, time in the current level, deaths and restarts. After a victory, F3
in the introduction, demo or credits shows the last finish for this session.
**Alt+H** still opens the original table. The new clock does not change the
HUD, the time limit, the ending or any existing scores.

## Why two clocks

The [Macintosh story clock](LEVEL4_RECOVERY.md#scene-selection) starts at
75 minutes. The first restart in level 4, including Alt+R, starts the tree
sequence. Without a restart it starts on the way to level 5. CODE
`2:0180-027e` selects the scene and `2:51f4-5270` counts eligible frames
with a reload of 719. The clock governs the story and time expiry.

The [original Hall](research/final-level-preparation.md#nis-11-and-the-hall-of-fame-ported-2026-11-15)
stores a name and whole minutes left. In `2:260c` more minutes rank higher,
ties favour the new entry and even a slower sixth finish replaces fifth.
Subtracting those minutes from 75 loses the opening levels, the different
starts in level 4 and the fraction of a minute. Old scores cannot tell us
how long the whole game took.

## Phase 1 — elapsed play time

This is a port feature. The unit is 1/60 second of simulated play. An
exploration update costs 5 ticks at 12 Hz and a combat update costs 6 at
10 Hz. Use the displayed pose's interval before the next controls run,
including the transition into or out of a sword stance. Keep integer ticks
for totals and comparisons. Display `m:ss.hh` with truncated hundredths.
This measures in-game time (IGT). A slow redraw or a long pause adds
no ticks. An immediate input that advances play counts as an update.

| Event | Timer rule |
| --- | --- |
| New Game | Clear the run. Start with the first playable update after the window escape. |
| Live play | Count standing still, movement, combat, recovery, falls while alive and controlled shadow play. Charge the outgoing level for a step that changes levels. |
| Presentation | Skip the scripted beach entry, introductions, demos, cutscenes, the manual challenge, exit waits, menus and pauses. |
| Death and retry | Stop while dead, including the unlimited wait for Space. Record one death on retry. The automatic temple revival continues the same attempt. |
| Other restart | Record one restart. Both kinds of retry keep the time already spent, including time since the checkpoint. |
| Save and load | Restore exactly the saved counters. A successful load adds one to that branch's load count. Preview and cancelled loads do nothing. |
| Victory | Count the update that completes level 14, when Jaffar's burn reaches mode 12. Exclude the exit and epilogue. Keep both final times when the next game starts. |

`Run` in F3 is the sum of all recorded levels. `L4`, for example, is the
total for level 4 across attempts. The other row shows totals for the run.
Opening F3, browsing the map and watching a replay in the Cutscene Viewer
are neutral. Using a map jump, God mode or Peaceful marks the run
`Assisted` even after the setting is switched off. Starting on a later
level or loading a save that predates timing gives a `Partial` time.
Both labels can apply. Loading a save restores its flags and accounts for
any assists still enabled. These flags describe local play and provide
no proof against editing a file.

### Implementation and saves

- [CampaignTimer](../pop2/campaign_timer.py) holds per-level ticks, deaths
  and restarts. [GameSession](../pop2/game_session.py) owns it independently
  of `StoryProgress` and the rebirth snapshot.
- [ScenePrototype](../pop2/scene_prototype.py) charges one update in
  `advance_animation`, carries the same object through `load_level` and
  retains it in `last_victory` at `new_game_plus`. After the ending the
  live session already belongs to a fresh game. Read the result from
  `last_victory`, including `minutes` and `frames_remaining`.
- [Version-two saves](SAVE_GAME.md#compatibility-and-safety) include a
  `campaign` field. Older saves start a partial clock at zero without
  rewriting the file. **Use New save to keep a copy for v0.8.** That
  release rejects unknown fields. Loading a file rolls back play since
  that save. Use `loads` to distinguish a resumed run from continuous play.

## Roadmap — proposals for later phases

### 2. First finish and personal best

Start with a local, versioned history of finishes and a pure ranking
function. Keep `hall_of_fame.json` readable as **Classic** with its original
values. Never estimate an elapsed time for an old row. Store the new result
once per victory, including the date, name, per-level stats, both clocks,
flags and loads. Make writes atomic. A cancelled name, a write failure or
opening Alt+H again must never erase a previous result or duplicate one.

Proposed default view — five shortest complete, unassisted times, with the
newer result first on an exact tie. Retain slower finishes in history.
Keep partial and assisted results identifiable and make uninterrupted
runs easy to filter. On finishing, show the player's time, change from the
previous comparable best, minutes left and whether this was their first win.
Allow a level breakdown and a return to the original table.

Try a compact red and gold layout at the native size before choosing the
artwork. Check long names, name reuse, keyboard and controller entry.
Investigate the original manual Hall music cue 180 separately from the
victory path. Keep the current sound and art until reviewed.

**First tests for phase 2** — a win outside the top five, ties on exact
ticks, two results with the same minutes left, a partial save, an assisted
finish, a resumed run, cancellation, a failed write and a second visit to
the Hall. Run these with temporary user data.

### 3. Practice and speedrunning

Use the level totals for optional splits, comparisons with a selected
finish and best individual levels. Distinguish the sum of best segments
from an actual completed run. Keep practice starts, automatic scene skips
and any real-time category separate from default campaign play. Test both
level 6 exits before comparing splits across routes.

### 4. Replay and ghost

Prototype a single level first. Record a small visual track with tick,
level, room, pose, facing and position. Draw it only while both actors
share a room. Hide it on a different route and show a time difference at
the next common checkpoint. Match repeated visits in order. Never move
the camera, spawn a fighter, advance the live RNG or trigger a floor plate
for a ghost. Check visibility against the real Shadow and the edges of the
4:3 viewport.

Let a player choose a finish to race from the start or synchronise at a
level entrance for practice. A visual track alone cannot verify a run.
For input replays, record initial conditions, game version, random seeds,
sampled inputs and branch decisions. Detect divergence with periodic
state comparisons. A missing or incompatible track should leave the score
usable.

## Verification

With imported assets, run from the project root in PowerShell.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m unittest -q tests.test_campaign_timer tests.test_story_runtime tests.test_save_slots tests.test_temple_altar tests.test_final_whole_route tests.test_happy_ending
```

In the [early campaign replay](research/early-campaign-audit.md), the two
level 6 routes reached level 10 with **60 minutes left** in both cases.
The new timer distinguished them.

| Level 6 exit | 12 Hz steps | 10 Hz steps | Ticks | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| Left | 12,321 | 1,753 | 72,123 | 20:02.05 |
| Right | 12,504 | 2,001 | 74,526 | 20:42.10 |

Compared with `cbe9e1a6`, all 65,593 sampled states matched, including
story time. The comparison used the scheduled guard tapes and the same
seeds on each build, with seed 42 for the manual challenge and 1617 at
level 10. This checks the recorded port states under the replay harness.
It does not establish wall-clock duration or Macintosh equivalence.

Two additional test sessions continued to the Hall without reloading the
campaign. Each used the [Temple key scripts](../tests/test_temple_routes.py)
for levels 10–13 and the [palace route](../tests/test_final_whole_route.py)
for level 14. Both finished with **40 minutes left**. The first clock
stopped at 147,477 ticks (`40:57.95`) and the second at 149,880 ticks
(`41:38.00`). The 40.05-second gap survived all five later levels.
The tests supplied seed 1 for those levels and additional health. The
left route used 12 life at each Temple entry. The right used God mode's
health adjustment in level 11 and kept the assisted flag through victory.
These are checks of the timer and handoffs, with no claim to a player record.

For save compatibility, the v0.8 decoder and writer were exercised in an
isolated copy. One version-two save per level and a level-one snapshot
all loaded as partial, preserved story state and left the old bytes intact.
The same v0.8 decoder rejected all 15 resaves with `campaign` present.

### Would a ghost stay on screen?

The left route spent 42,096 ticks in levels 6–9. For each timed update
of both early replays, sample the displayed level, room and Prince's
position immediately before the step. Give that sample the 5 or 6 ticks
charged by the timer. Compare the resulting intervals over the left
route's play time. After the other recording ends, its ghost is absent.

| Ghost compared with the left route | Same level and room | Same room, different position |
| --- | ---: | ---: |
| Right route, both start together | 27.0% | 2.2% |
| Right route, restart comparison at each level | 66.1% | 0.9% |
| Left route, ghost three seconds ahead | 72.3% | 64.4% |

These are two specific recordings. They reuse identical inputs in levels
8 and 9. Synchronising there puts both actors at the same coordinates.
Even different coordinates can give overlapping sprites. For a first
prototype, try a short lead on the same route, fade the ghost as the two
actors overlap and use the time difference when their paths diverge.
