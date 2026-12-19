# Hall of Fame and campaign time

Press **Alt+H** to see the fastest complete games. Select **History** for
every timed finish or **Classic** for the original minutes table.
The [Hall guide](#reading-the-hall) explains the rankings and controls.

Press **F3** during a game to see elapsed play time, time in the current
level, deaths and restarts. After a victory, F3 in the introduction, demo
or credits shows the last finish for this session. The story clock still
controls the HUD, time limit and ending.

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

## Phase 2 — finishes and personal bests

After a win the red and gold page shows elapsed time, minutes left,
deaths, restarts and loads. Type a name or keep the selected name from
the most recent timed finish. **Enter**, then **Yes** records the victory.
**No** returns to the field. **Skip** or **Esc** from the field leaves
both score files alone. An empty field asks for a name.

The result shows the player's first recorded victory, a new or matched
personal best, or the gap to their previous best. **Level times** shows
all 14 levels, with the time, deaths (D) and restarts (R) for each.
A dash means no data for a level.
**Hall of Fame** selects this result on the board, or in the history if
it missed the top five. **Continue** lets the waiting introduction run.
The result stays open until the player leaves, even for a victory with
only minutes left on record. Name entry, confirmation and save errors
also wait for input.

### Reading the Hall

Open **Hall of Fame** in F1 or press **Alt+H**. The Hall uses the current
level theme during play. It restores the previous pause state on exit.

In **Best times** and **History**, move up or down or point at a row.
The footer shows the local date with the year, deaths and loads for
that finish. Use it to tell apart several wins under the same name.
Open the row to see the full name and personal comparison. Returning
from the details keeps the same page and row selected.

| Page | What it shows |
| --- | --- |
| Best times | Five quickest complete, unassisted finishes. Lower play time wins. Ties on exact ticks favour the newer finish, then the later entry if both dates match. |
| No loads | The checkbox on Best times excludes runs that loaded a saved game. Saving, pausing, dying and restarting a level are allowed. The filter also applies to the ranks and personal comparisons opened here. Point at the checkbox or select it to read the rule before switching it on. |
| History | All confirmed timed wins, newest first, five at a time. Open a row for the full name, date, current rank, personal result and statistics. Partial and assisted wins stay here and are excluded from Best times. |
| Classic | The original five names and whole minutes left. New victories also enter Classic by the original rules, including the special fifth-place rule. Earlier scores stay in this category. |

A complete run needs a positive time for all 14 levels and a clear
`partial` flag. Best times ranks finishes, so one name may occupy several
places. A resumed run can qualify. Victory and History use the overall
ranking. Each personal comparison uses the eligible finishes **recorded
before that win** under the same name. The comparison survives later
improvements, while the rank updates. Case and equivalent Unicode spellings
of accented letters match. An old Classic row cannot supply a previous time.

### Controls

| Task | Keyboard and mouse | Controller |
| --- | --- | --- |
| Switch tabs | Left/Right or click a tab or the arrows beside the tabs | Left/Right on the D-pad or left stick |
| Select a row or button | Up/Down, Tab, Shift+Tab or point at it | Up/Down on the D-pad or left stick |
| Open a result | Enter, Space or click the row or its details hint | Lower face button, shown as A on Xbox, Cross on PlayStation or B on Nintendo |
| Go back | Esc or click Back | Right face button |
| Browse History | Mouse wheel, page buttons or Page Up/Down. Home/End jump to the first/last page. | Shoulder buttons |
| Enter a name | Type, click to place the caret, double-click or Ctrl+A to select all, Ctrl+V to paste. Choose Letters or press Insert for the on-screen keyboard. | The lower face button on an empty field opens the keyboard. Choose Letters to replace a suggested name. The lower button picks a key, the left button deletes, Start or Done asks for confirmation. |
| Confirm or cancel | Enter on Yes, No to edit again, Esc to close the innermost view | The lower face button confirms. The right button backs out one step. |

The name field accepts up to 23 printable characters, excluding `<`,
`>` and NUL. The on-screen keyboard has uppercase, lowercase, digits
and space. The physical keyboard and clipboard also support accents.
The Hall uses the existing menu frames and sounds.

### Score files and recovery

[Hall history](../pop2/hall_history.py) stores schema 1 in
`hall_of_fame_history.json` beside `hall_of_fame.json`. Each finish has a
victory ID, UTC timestamp, name, minutes, remaining story frames and the
same per-level [campaign data](../pop2/campaign_timer.py) used in saves.
The date on screen uses local time where available. Opening the Hall
only reads the files. A separate [page](../pop2/hall_of_fame.py) and
[renderer](../pop2/hall_view.py) handle navigation and drawing.

- The ending creates the ID once. Confirming re-reads the history while
  holding a short OS lock on `hall_of_fame_history.lock`. The lock file
  can stay on disk. A repeated ID selects the recorded result.
- Each file is written to a temporary neighbour, flushed, synced and
  replaced. History goes first. A busy writer, unsupported history or
  failed history write leaves the name available for retry. Keep a copy
  of an unreadable file before restoring a backup.
- The two files commit independently. If Classic fails, the timed win
  remains saved and the result shows a warning. A crash between replacements
  can also leave Classic one win behind. No automatic replay of a Classic
  insertion occurs, since old rows have no IDs.
- The port continues to accept the original local minutes table. There is
  no conversion of old minutes to elapsed times and no change to progress
  saves in this phase.

### Macintosh Hall music and waits

Run `python -m tools.probe_hall_music` with the preserved resource forks
and Unicorn. [The probe](../tools/probe_hall_music.py) executes the two
bounded CODE 2 paths and the CODE 5 reset lookup. It checks 42 cases.

- The caller at `2:4734-4736` passes zero to `ShowHallOfFame` at
  `2:28c2`. A null table returns early. A zero count also skips display
  unless the flag is set. Before drawing, `2:28f0-28fa` calls
  `16:201e` with `(-1, 9932, 0)`. The [audio importer](../tools/extract_audio.py)
  maps 9932 to cue 180, `Throne1.mmf`. With a zero result from `2:0746`,
  the ordinary path requests `17:31f2(0, 900)` and the set flag selects
  `17:321e`.
- After NIS 11, `2:45be` calls `HallOfFameDialog` at `2:1f2c`. With a
  table, it draws and asks for a name. Acceptance calls the writer at
  `2:202e` and requests `17:31f2(0, 900)` at `2:2034-203a`. Cancellation
  skips both. Neither tested victory path directly requests 9932.
- Displayed paths call `PrinceResetSnd(180)` at `2:299a` or `2:2086`.
  `5:5252` reads the word at `A5-0x40a0 + 8*180 + 4` and calls
  `16:2200` only for a positive value.

The probe supplies the table pointer, count and row zero, 40 minutes
for victory, the name result, zero at A5 offsets `-0x524a` and
`-0x5326`, and slot values -1, 0 and 23. It uses no level data.
`NativeHall.SUPPLIED` lists the exact stubbed init, drawing, menu, name,
write, input, wait and sound endpoints. `TRAPS` supplies stack effects for
A939, A93A, A938, A01F and A8A9. The real caller at `2:4734` covers the
zero flag. The set flag and victory minutes are direct inputs. The
[final handoff probe](../tools/probe_final_completion.py) separately checks
the victory caller. These checks cover direct calls and arguments only.
Menu dispatch, indirect sound requests, elapsed waits, files, sample
playback and audible mixing remain outside the check. The port leaves
the Hall music unchanged.

## Roadmap — proposals for later phases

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
.venv\Scripts\python.exe -m unittest -q tests.test_hall_history tests.test_hall_page tests.test_hall_integration
.venv\Scripts\python.exe -m unittest -q tests.test_campaign_timer tests.test_story_runtime tests.test_save_slots tests.test_temple_altar tests.test_final_whole_route tests.test_happy_ending
```

The Phase 2.1 checks cover tab and row navigation, the selected run's
preview, the filter explanation, controller prompts and the return from
level times. Both the timed and minutes-only paths check that saving
leaves the introduction paused without scheduling a dismissal.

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

The same two sessions continued through name confirmation, the result,
the level breakdown, the waiting introduction and Alt+H. Each temporary
history held one finish on reopening. Only the left route qualified for
Best times. Both Classic tables recorded 40. The route from the temple
in `tests.test_final_whole_route` also verifies the partial case, the
victory palette and the two files alongside earlier Classic entries.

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
