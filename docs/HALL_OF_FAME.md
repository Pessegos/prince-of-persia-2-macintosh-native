# Hall of Fame and campaign time

Press **Alt+H** to see the fastest complete games. Select **History** for
every timed finish or **Classic** for the original minutes table.
Click **▶** beside a name to [watch that replay](#watch-route) immediately.
You can also choose **Watch replay** in the result after saving a victory.
Choose [Watch highlights](#phase-51--replay-highlights) there for a
shorter version. The gold star in the player opens the list of moments.
The [Hall guide](#reading-the-hall) explains the rankings and controls.
Choose [Replays](#phase-6--sharing-replays) or press **R** on a table
to import a friend's run, mark favorites or export a recording.
Choose [Statistics](#phase-7--statistics) or press **T** on a table
to find the level that cost you the most time or compare your wins.
Choose [Speedrun](#speedrun) beside the title or press **S** on a table
to try the optional clock, race a recorded finish or practise a level.
Choose [Ghost](#phase-4--ghost-and-replays) or press **G** in Speedrun
to watch a route or race a translucent Prince.
To [compare two replays](#phase-5--watch-both), open a finish and choose
**Level times → Compare**, then **Watch both** or a level.

You can [watch your own game before your first win](#replays-before-your-first-win).
During play, press **Alt+H**, **R**, then **C** for **Current run**.
At **Press key to continue**, click **R to replay** beside the diamond
or press **R** or the left shoulder button. **Space** still retries from the prompt.
In the player, open **★ → Tools**. Press **P** to
[practise a moment](#practice-from-here) or **E** to
[save a video](#export-clip). With a row selected in **★**, both keys
use that highlight. For automatic splits, see [LiveSplit](#livesplit).

Point at an option or select it with the keyboard or controller to read
the hint above the buttons. You can also practise any level, use
**Clock only** or import a friend's replay before finishing the game.

Press **F3** during a game to see elapsed play time, time in the current
level, deaths and restarts. After a victory, F3 in the introduction, demo
or credits shows the last finish for this session. The story clock still
controls the HUD, time limit and ending.

[Career statistics](#phase-61--local-career-statistics) start accumulating
locally as you play. In Statistics, open [Deaths](#death-maps) to see
where you keep falling, or [Progress](#progress-graphs) to follow your
finishing times. Select [Ultimate](#ultimate-ghost) or press **U** in
Speedrun to race the fastest recorded segments.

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
Click **▶** for the replay or the rest of the row for the full name
and personal comparison. Returning from either keeps the same page
and row selected.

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
improvements, while the rank updates. **First win under this name** means
earlier victories used other names. Case and equivalent Unicode spellings
of accented letters match. An old Classic row cannot supply a previous time.

### Controls

| Task | Keyboard and mouse | Controller |
| --- | --- | --- |
| Switch tabs | Left/Right or click a tab | Left/Right on the D-pad or left stick |
| Select a row or button | Up/Down, Tab, Shift+Tab or point at it | Up/Down on the D-pad or left stick |
| Open a result | Enter, Space or click the row or its details hint | Lower face button, shown as A on Xbox, Cross on PlayStation or B on Nintendo |
| Watch a recording | Click **▶** or open the result and select **Watch replay** | Open the result, select **Watch replay** and press the lower face button |
| Watch a selection | Choose **Watch highlights** in the result or press **H** during a replay | Select **Watch highlights** in the result or the gold star in the player |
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

## Phase 3 — practice and speedrunning

### Speedrun

Press **Alt+H**, then choose **Speedrun** from any of the three tables.
Press **S**, click the button beside the title or move up from the first
row and confirm. The same arrows and controller buttons work inside these pages.
Use the wheel, shoulder buttons or Page Up/Down to turn pages. **Esc** or
the right face button goes back one step.

**In-game timer** starts off. Turn it on at any point to see the elapsed
play time already counted since the first playable update. The lower bar
shows the level number and cumulative time on exit and for the first
three seconds of play in the next level. When a comparison is possible,
the gap reads **−** for ahead, **+** for behind and `0:00.00` for a tie.
Pause, story messages, the retry prompt and notices have priority. Clean
screenshots keep the clock out of the picture.

Press **Alt+G** while playing or select **F1 → Options → Timer & Ghost**.
If either display is on, this hides both. Switch them back on to see the
timer and race in your last ghost mode. If you have never chosen a mode,
the campaign uses **From start**. The target, **No loads** filter, lead,
colour and opacity stay as you set them. Timing and recording continue
even with both displays hidden.

Highlight the row in Options to see which displays are active. You will
see **Timer only** if the recording is missing or incompatible, or if you
chose **Clock only** or **Sum of best**. The game keeps your target.
When you use the shortcut during play, the recording loads in the
background. The ghost joins at your current time once it is ready.

| Choice | How it works |
| --- | --- |
| Target → Best time | Follow the fastest eligible finish. The victory page compares against the target in effect at the finish, even if the new time takes first place. |
| Target → a row | Pin a particular finish by its ID. All ranked games are available, five per page. **Set target** in a ranked result does the same. |
| Target → Sum of best | Use the fastest compatible segments across all eligible games. This theoretical time never occupies a place on the board. |
| Target → Clock only | See elapsed time without a gap. This works even before the first finish. |
| Ultimate | Race the fastest compatible recorded segments. Inspect their source runs and see how close the ghost comes to the best possible time. |
| Splits | See elapsed time, target and gap at each completed exit. Left/Right switch between levels 1–7 and 8–14. Future exits and missing data have dashes. Partial runs have no cumulative comparison. |
| Best levels | See each level's fastest time, the best combined 6–7 and the theoretical total. |
| No loads | Filter the targets and level records independently of the Best times checkbox. A filtered-out target stays selected and has no gap. Clear the filter to restore it. Setting a resumed run as a target clears this filter. |

Choosing a target turns the timer on. The [preferences](../pop2/preferences.py)
file remembers the switch, target and filter. The [comparison logic](../pop2/speedrun.py)
uses existing elapsed ticks and leaves the history and save formats intact.
If the history is missing or unreadable, the timer still works.

To compare **two recorded games**, open one and choose **Level times →
Compare**. Pick a second game, the fastest other finish or the theoretical
time. The first is **Run** and the second is **Target** for two local
games. When comparing with an imported replay, your own game is always
**Run** at first. This view uses
the Hall filter of the first game and leaves the live target and timer
alone. It is available when at least two eligible finishes are visible
to that filter. Going back returns to the same selection.

### Two routes through the ruins

The history has per-level times but no route marker. The left exit of 6
leads to the lower entrance of 7 (room 32). The right exit leads to the
upper one (room 4). The split at 6 shows elapsed time only. The gap
returns after 7. Both level records are visible, but **Sum of best** uses
the fastest **pair from one game**. These two recorded paths illustrate why.

| Exit from 6 | Level 6 | Level 7 | Combined ticks | Combined time |
| --- | ---: | ---: | ---: | ---: |
| Left | 3:18.46 | 3:39.56 | 25,082 | 6:58.03 |
| Right | 3:02.73 | 4:35.35 | 27,485 | 7:38.08 |

The right exit wins level 6 alone. Through both levels the left route is
40.05 seconds faster. The combined time comes from the original ticks,
so adding the displayed hundredths can lose a hundredth.

### LiveSplit

The **LiveSplit** button next to **In-game timer** starts off. It works
even with the in-game clock hidden.

1. Open [PoP2-Mac.lss](PoP2-Mac.lss) in LiveSplit. Desktop packages
   include a copy with the game. Save your own copy for your records.
2. Select **Compare Against → Game Time** and **Control → Start TCP
   Server** in [LiveSplit](https://github.com/LiveSplit/LiveSplit#the-livesplit-server).
   Check that the server is running each time you open LiveSplit.
   Leave the timer reset. Disable any other automatic splitter for this run.
3. In **Alt+H → Speedrun**, switch **LiveSplit** on. Start a **new game**
   from level 1. Highlight the button again to check the connection status.

The [client](../pop2/livesplit.py) talks only to `127.0.0.1:16834`.
It starts on the first timed update and sends cumulative Hall play time
and one split per level, including the beach transition and horse leap. Pauses, story
scenes and practice leave game time still. Deaths and retries keep the
elapsed time. The game sends timer commands without names or recordings.

Enabling it mid-run takes effect on the next new game. An interrupted,
loaded or assisted run, or switching the option off, asks LiveSplit to
reset only if the active attempt and split still match. An already running
timer is left alone. A manual split, a disconnected server or a different
split count can stop synchronisation. Check the setup and reset LiveSplit
before the next game. The Hall continues timing independently.

### Practice a level

Choose **Speedrun → Practice a level**, select 1–14 and choose **Start**.
The [practice controls](../pop2/practice_controls.py) keep the campaign
in memory at the point where the menu opened. Save and load, developer
warps and assists are unavailable. The trial has its own actors, timers,
checkpoints and audio channels. It cannot change Hall scores or unlock
scenes. End practice before quitting the game to save the campaign.

- **Life** sets 1–12 starting health. Selecting a new level assumes you
  collected every mega potion in earlier levels. Levels 1–3 start with
  3 life, levels 4–8 with 5, 6, 8, 9 and 11 respectively, and levels 9–14
  with 12. You can still collect the selected level's potions. Retrying
  keeps your chosen setup. The last level starts with the sacred flame.
- **Skip scenes** starts on for practice. It uses the normal scene skip
  during the trial. Campaign scenes and the story clock keep their rules.
- In **level 6**, choose whether to finish at its exit or play through 7.
  In **level 7**, choose the entrance. The two individual exits and the
  two entrances have separate practice bests. A paired 6–7 trial can
  use any ranked target. A matching replay also identifies the route
  for individual comparisons.
- **Space** after death retries the checkpoint and keeps elapsed play
  time. **Alt+R** or holding both stick buttons for half a second starts
  a fresh attempt with the same setup. **F1 → End practice** or **Alt+N**
  returns to the suspended game. An already paused game stays paused.
- The result offers **Retry**, **Other level** and **Return**. The large
  time is active play. **Real time** runs from the first timed update
  through the finish, including intervening waits, menus and scenes.
  It appears only on this result. Expiry cannot set a best.

The [practice log](../pop2/practice.py) compares **Session best** for this
launch and **Personal best** across launches. Times are grouped by level
or pair, starting health, scene setting and route where relevant. The setup
page shows matching bests and any applicable segment from the enabled target.
Open **Ghost → Practice ghost** to choose which best to race.

[Personal records](../pop2/practice_records.py) are local to the player
folder. The first qualifying result creates `practice.sqlite3` in the
replay folder. Each setup keeps its fastest time and, if available, the
corresponding ghost. A faster time without a complete recording removes
the slower ghost. Equalling the time can restore a missing ghost. The
session still works if the folder is read-only.

The practice timer starts on.
During a trial **Alt+G** and **Timer & Ghost** in Options affect practice
alone. Switching back on restores the last practice ghost mode, initially
**Session best**. The first attempt can run with just the timer. Hiding
both leaves your attempt and session bests intact. The game remembers
the practice settings separately across retries and launches.

## Phase 4 — Ghost and replays

To try it before winning the game, go to **Alt+H → Speedrun → Practice
a level**. Finish a short level, open **Ghost** on its result and choose
**Race best**. The second attempt starts in the same setup with the first
run alongside. **Watch route** plays the attempt you just finished,
including the time you spent before any retries.

### Choose a recording

In **Best times** or **History**, click the gold **▶** beside a name.
The same player opens from **Watch replay** in the result, including
the victory screen. **Back** or **Esc** returns to the same row or
result with the page and filters intact. These controls appear only for
finishes with a local replay file. If it cannot be read, the score and
level times stay available.

Open **Ghost** next to the Speedrun title or on a recorded result
to race a recording or change the ghost settings. **G** is the shortcut
on these pages. **Watch route** opens the same player and returns here.
**Choose** lists recorded, ranked games, including those outside the
top five. The Speedrun **No loads** filter applies here. Open a partial
or assisted run from History to watch it.

Browsing a recording and watching it leave the current target alone.
To race the selected finish, change **Campaign** or choose **This run**
for practice. These choices remember the same target as Speedrun.
Setting a resumed run as the target clears the Speedrun **No loads**
filter. You can still use **Set target** to follow just the time of an
older game. A theoretical total has no single route to draw.

| Setting | Effect |
| --- | --- |
| Campaign → Off | Default. Hide the campaign ghost. The timer has its own switch. |
| Campaign → From start | Use the whole run's elapsed time. Start a new game to meet at the window, or continue an existing timed game at its current position. Partial clocks lack a common start. |
| Campaign → Each level | Meet at each entrance. Compare rooms within the level. The ordinary exit splits still compare total play time. |
| Practice ghost → Off | Default. Practice keeps its own timer and bests. |
| Practice ghost → Session best | Follow the best recorded attempt at the same level, life and scene settings. Choose the same entrance in level 7. A single level 6 trial follows the most recent exit used with this setup. |
| Practice ghost → Personal best | Follow your fastest matching attempt across launches. When practising level 6 alone, the faster recorded exit is used until you take an exit this session. |
| Practice ghost → This run | Follow the chosen victory from the level entrance, even if the campaign timer is hidden. Practising levels 6–7 together keeps the difference through the two levels. |
| Ghost lead | Show the picture 0, 1, 2, 3 or 5 seconds ahead. The default is 1 second so two identical starts separate. Every comparison uses the unshifted clock. |
| Colour and Opacity | Original uses the Prince's colours at 55% opacity by default. Ice and Gold tint the same pixels without an extra outline. Try 35, 45, 55, 65 or 75% over the rooftop preview. |

For Campaign, Practice ghost, Lead, Colour and Opacity, **left-click**
or **Enter** advances one choice. **Right-click** or **Shift+Enter**
goes back one choice. Left and Right also work here.

**Pick level** opens the practice
setup. For a recorded Hall run the setup knows the entrance to level 7.
It can show a target for that entrance, and the level 6 result can compare
against a matching exit. Times without a replay still need the paired
trial for a fair comparison. **Race best** retries immediately against
**Personal best** if selected, otherwise **Session best**. The campaign,
its recording and the previous pause state return when practice ends.
The complete practice replay is temporary. Its personal best ghost can
still be raced after a relaunch.

### When the two routes separate

The [ghost](../pop2/ghost_race.py) appears only on a matching level,
room and visit. The second visit to a room compares with the second
visit in the recording. A retry or load starts a new visit even in the
same room. Different entrances to level 7 stay separate. There is no
camera change or offscreen arrow. As the two Princes overlap, the ghost
fades and live characters, including the Shadow, keep their pixels.

For two seconds at a shared room entrance, the lower bar can show the
room number, current time and signed difference at that crossing. A
minus means ahead and a plus means behind. The comparison works even
when the recorded Prince has already left the room. A level split takes
priority. The start of level 8 gives both ruins routes a common time
again. Pausing, dying and opening menus hide the ghost. **F8** keeps
the clean picture. **Shift+F8** includes the visible interface.

### Watch route

The [viewer](../pop2/ghost_viewer.py) follows the recorded run while
your game stays paused. New recordings show the other actors, their
weapons, impacts and spells, and the moving scenery. The
[replay painter](../pop2/ghost_projection.py) draws them with the same
local artwork, layering and clipping as the game, including the port's
lava, torches, collapsing bridge and harbour. No enemy AI runs during
playback. Menus and untimed waits are outside the recording.

By default **Watch replay**, **Watch route** on a victory and **Watch both** play
the story from the first level through the epilogue. **Space** skips
the current cutscene. **Esc** or a click pauses and resumes the film.
It fills the game picture at normal speed, with its own sound. Both
race clocks stay still. Watching to the end or skipping returns to the
same tick, camera and speed. After the epilogue the player holds the
final time. During gameplay **Space** is Play/Pause again.

Press **C** in the player to turn the story on or off. You can
also open the star menu and choose **Cutscenes** beside **Markers**.
The game remembers the setting between sessions. Pressing **C** during
a film skips it and disables the following scenes, including the ending.
Turn the setting on again to see the next scene you reach. This leaves
the campaign, practice setup and standalone Cutscene Viewer unchanged.

In **Watch both**, only the solid Prince's story plays. A manual seek
goes straight to its destination. Rewind to just before a scene and
play through the transition to see it again. **Watch highlights**,
**Watch last death** and replays opened from practice results stay
focused on the action.

At **0.5×, 1×, 2× and 4×** you hear the music and game effects through
your current sound settings. Music, cries, footsteps and impacts
follow the replay speed while keeping their pitch. A change of speed
updates the music immediately and applies to effects as they start.
In **Watch both**, you hear the run you are following. **Swap** switches
its picture and sound together. Highlights use the same controls.

Drag the seek bar to hear the music and effects under the pointer,
even while paused. The sound follows a forward drag from **1× to 4×**
without changing pitch. Move faster and the picture still follows the
pointer while the audio skips ahead. Drag backwards to hear short
excerpts played forwards from successively earlier positions.

Hold the pointer still to let the sound fade. Release to stay paused
or resume at your chosen replay speed, without a burst of skipped
effects. Hovering, clicking without dragging and stepping one frame at
a time add no preview sound. Racing a ghost in a live game adds no sound.

The bottom strip keeps the controls between the two health meters.
The red bottles show the Prince's life and empty slots. The blue ones
show the opponent's remaining life, including half bottles. Above five
bottles that side switches to a single bottle and a count. The buttons
stay in place through damage, healing and changes of opponent.
In **Watch both**, the meters follow the solid Prince's camera.
Older recordings with no opponent meter show the Prince's life only.
This also applies to exported video. A visible guard alone cannot tell
us which opponent was selected or how much life it had left.

The level is abbreviated to **L1**, **L2** and so on. The elapsed time
keeps its hundredths. For runs of ten minutes or more the total shows
minutes and seconds. Hover at the end of the bar for the exact time.

**Alt+A** cycles **As recorded → On → Off** for Ambient Effects while
watching. The first mode follows changes made during the original run.
The choice follows **Swap**, previews and highlights until you close
the viewer. Each new replay starts in **As recorded**. Your gameplay
preference stays the same.

For new recordings, **As recorded** also follows the original motion
of the birds, torchlight, drips, wind and sand. Pausing holds the
picture. Seeking or playing at 4× still accounts for the intervening
effects. **On** can only approximate an interval played with effects
disabled or recorded before the game kept the visual seeds.

An older recording can still be watched or raced. Its solo view
approximates the motion of the ship, waves, lava and torches but has
no recorded enemies or sound. Loading an older slot with a matching
recording keeps that earlier stretch and records the rest with the new
detail. The hint on
**Watch route** describes the selected recording.

| Action | Controls |
| --- | --- |
| Play or pause the run | Space or the centre play button. Play again at the end to restart. |
| During a cutscene | Space or the right face button skips. Esc, a click or the lower face button pauses or resumes. |
| Show or skip story scenes | **C** or **H → Cutscenes**. Press **C** during a film to skip this one and the rest. |
| Preview | Hover over the bar to see the picture, level and time. This also works while paused. Move off the bar to dismiss it. |
| Seek | Click or drag the bar. Left and Right move five seconds. Home and End go to the ends. |
| Change room | Click the previous or next button beside Play, or turn the mouse wheel. |
| Change level | Page Up/Down or the shoulder buttons. In a one-level recording these change rooms. |
| Inspect one pose | Comma steps back and period steps forward. Both pause playback. |
| Change speed | Select the speed button to cycle through 1×, 2×, 4× and ½×. |
| Ambient Effects | Alt+A cycles through As recorded, On and Off, even while paused. |
| [Highlights and bookmarks](#phase-51--replay-highlights) | **H** or the star opens the list. **B** adds or removes a bookmark at the current picture. |
| Return | Esc, Back or the right face button. |

The speed button, the sync button in **Watch both** and the **Markers**
and **Cutscenes** settings in Highlights work in both directions.
Left-click or Enter advances. Right-click or Shift+Enter goes back.
From 1×, right-click once for ½×.
Two quick clicks on the same setting count as two steps.

### Local files and limits

The [recorder](../pop2/ghost_track.py) observes the displayed Prince
immediately before each billed update. Each packed pose lasts the same
five or six ticks as that update. [Scenery changes](../pop2/ghost_scenery.py)
store small indices into the local art. The [drawing code](../pop2/ghost_art.py)
adds the translucent image after the clean picture is ready. It never
registers a fighter, tests a plate, moves the camera or advances the
world or its random generator.

For **Watch route**, a [display snapshot](../pop2/ghost_capture.py)
also keeps the poses and room effects seen at that instant. An input
between two updates can start a new move or spend life on a spell
before the next time interval is charged. The snapshot keeps the
previously displayed picture separate from the input diagnostics.
The optional meter record comes from the same HUD draw, including
the opponent the game selected and the displayed life during a gate
crush. It uses three bytes plus a two-byte group header only when
the pose alone would be insufficient. The viewer never runs opponent
selection. Builds predating this group cannot read replays containing
it. The Hall results and progress saves remain independent of it.

Seeking restores the room directly. Where the original room cut left
holes in both layers, the viewer looks back through up to eight cuts
for the exposed scenery. **Watch last death** can consult the earlier
part of the same level for this scenery and its effects. The local
export worker gets a separate validated copy when needed. The extra
pictures, time and sounds stay outside the clip.

The player's physical row can extend below the camera during a
fatal fall. The pose and the scene packet both allow the same range
as a saved player, from −2 to 8. This also lets the reader reopen
earlier rooftop recordings with offscreen poses. Any scene packets
omitted by the earlier recorder are still missing.

The [ambient recorder](../pop2/ghost_air.py) keeps a visual seed and
the number of times the effects actually advanced. A retry starts a new
sequence. A held picture, pause or redraw consumes no extra steps. The
roof and beach also keep their persistent seeds, the order in which
rooms joined the simulation and the forced movement before timing
starts. The replay uses the original contacts, poses of bats crossing
rooms, torch phases and the small grains released by a ledge impact.
These observations account for work whose order can depend on the
time available to prepare the next room during play.

Each [reader](../pop2/ghost_projection.py) has independent effects.
On a seek it can resume at a room entry, advance just the wind across
previous visits or restore a recent [checkpoint](../pop2/ghost_air_cache.py).
The desert keeps its continuous strip of sand. Only the reader creates
the checkpoints, in memory. The file contains bounded numeric observations.
The game's movement, random decisions, sound events and scoring clocks
are independent of this reconstruction.

When the recording has scene data but effects were off, **On** can
reconstruct footsteps from the displayed pose and terrain. Missing
impact and shake events can change the dust and spray. **Off** also
silences recorded bat calls. Music and other game sounds keep their
own settings. Older recordings without the new observations retain
their approximate effects. Sections without scene data keep their
simple view.

The [bar preview](../pop2/ghost_preview.py) has its own silent
[picture reader](../pop2/ghost_pictures.py). It uses the same time as
a click and leaves playback and sound alone. While the pointer moves,
each picture keeps its own time until the next one is ready. If a
room cannot be drawn, the level and time are still available.

The window and Shift+F8 fit the original 510 × 365 picture directly
inside the preview border at the output resolution. The native menu
also has a 170 × 122 copy. The viewer keeps up to 12 pairs in memory
and releases them on exit. F8 still captures the game without menus.

The [sound track](../pop2/ghost_sound.py) stores numeric cues selected
by the game mixer, including loop renewals, releases and music offsets.
The viewer uses a separate set of mixer channels and the local sound
library. No screenshots, recorded audio samples, device identifiers or
resource paths are stored in the replay. A different soundtrack can
change the duration or arrangement of a piece.

The [story transitions](../pop2/ghost_story.py) use the existing level
entrances, restarts and poses. The [Cutscene Viewer](CUTSCENE_VIEWER.md)
plays the local scene programs on private channels without unlocking
chapters. This also works for older wins, including scenes skipped in
the original game. The run stores no footage or skip times. If a
program is unavailable the player reports it and continues the run.
Where available, the carpet and throne music carry into their scenes
at the recorded offset. The vision uses the recorded Prince's position
and facing.

The first warning follows the first restart of level 4, or its exit
if there was none. For later reminders the next level's recorded story
stage takes precedence at an exit. At a retry the viewer estimates the
stage from the entrance clock and the number of timed updates. Manual
changes to the countdown or missing diagnostics can affect that estimate.

At 1× the mixer plays the original samples. At the other speeds the
[replay audio player](../pop2/ghost_tempo.py) joins short, waveform-matched
sections using the same cuts on both stereo channels. At 4× it streams
two consecutive 2× passes. The music queues one block ahead and follows
the recording clock after a seek or change of speed. A private cache
holds up to 32 converted effects. A gate slam scales the silence before
impact separately from the impact itself. Continuous loops such as surf
and moving gates keep their original samples and follow recorded start,
hold and release events. The paused game's channels and samples stay
untouched.

The game records locally in memory even when the ghost is off. Confirming
a name writes the score first, then an optional
`replays/<victory ID>.p2r` beside the Hall files. Skipping the name
writes neither. A progress save can also have
`replays/<save filename>.p2r` beside the slot. Keep it with the save
to continue the recording. Loading a matching pair discards the branch
played after saving. Renaming a slot in the game keeps its recording.
Deleting the slot removes its companion when possible.

[Replay files](../pop2/ghost_files.py) have a bounded compressed format
with separate format and game revisions. The reader checks the owner,
level data, frame table, sizes and times. A missing, incompatible or
incomplete recording leaves the time and progress usable. There is no
way to reconstruct earlier poses from an old score. A track stops at
120,000 samples, 8,192 visits per level, 32,768 scenery changes or 2 MiB
of scenery. Version 4 adds up to 32 MiB of
[indexed display data](../pop2/ghost_stage.py) before compression,
with at most 8 KiB per picture and 262,144 sound events per recording.
The optional ambient groups use the same budgets. Builds predating
these tags cannot read a recording that contains them. This reader
accepts recordings made before the groups were added.
If that extra space fills, recording the race continues. A missing
display snapshot falls back to the solo view. Session bests share the
120,000-sample, 32 MiB display and 48 MiB practice budgets. Older pictures can expire
while their best times remain available.

For local diagnostics the track includes the build, entrance state,
available QuickDraw seeds, sampled gameplay buttons, loads, retries,
deaths on retry and the ruins branch. A state check is sampled every
60 updates and after a branch. The [level-one diagnostic](../tools/check_ghost_inputs.py)
uses a separate hidden session and only the initial conditions and
recorded controls to reproduce the rooftop escape. It reports the first
different tick. It needs the same build and an unassisted first level
without a retry or load. Button edges between updates and external
commands can be lost. Other levels use visual playback. Neither a
matching diagnostic nor a replay file proves how a score was achieved.

## Phase 5 — Watch both

Open a ranked finish in **Best times** or **History**. Choose **Level
times → Compare** and pick the fastest other run or a particular finish.
**Both recorded** means the Hall found a recording for each game. Choose
**Watch both** to start at zero, or select a level in the table to inspect
it. **Times only** covers missing recordings and **Sum of best**. A file
that fails validation leaves the times available.

### Watching two runs

The gold diamond identifies the solid Prince. **Run** is the finish you
opened, **Target** the one you picked to compare. Only the solid Prince's
recording supplies the camera, opponents, scenery and sound. The other
Prince uses the colour and opacity chosen in **Ghost** and has no training
head start. This works even with live racing and the timer switched off.

| Control | Effect |
| --- | --- |
| **Swap** or **X** | Change which Prince is solid and hear that recording. The bar and elapsed time follow this perspective. Speed and pause are kept. |
| Top right button or **S** | Change how the two clocks line up, keeping the solid Prince where he is. |
| **From start** | Compare at the same elapsed play time across the campaign. |
| **Each level** | Line up the two entrances to each level. A faster rival waits offscreen for the next level. |
| **At mark** | Available from a highlighted gain or loss. Line up that particular moment in both recordings. |
| **Back** | Return to the same selection without changing the race, clock, saves or history. |

**Together** means both Princes are on the same visit to the same room.
If the poses overlap, the ghost fades behind the solid Prince and other
actors. **Apart** means they have separated. **Other route** identifies
incompatible entrances. The clock keeps running and the second Prince
can reappear when the paths meet. If the other recording has finished,
swapping shows its end. Swap back while paused to return to the same
instant.

**Split** is the last measured gap for the current perspective and clock
alignment. A negative time means the solid Prince was ahead. A dash means
there is no comparable split yet. **Final** gives the overall difference
between the finishes. The [usual controls](#watch-route) still work.
Hover previews include the second Prince. Stepping advances to a change
in either recorded pose while together, including when one Prince is
fighting and the other is running.

### Where time changed

Select a level to see the two level times, the net result and the largest
individual gain and loss, when present. The table above this screen shows
cumulative time. A level can finish even after time was gained in one
place and lost elsewhere.

**Watch level** lines up the two level starts. **Watch time loss** and
**Watch time gain** take you up to three seconds before the displayed
time. The short coloured line above the bar marks the stretch. Playback
continues beyond it, so you can also see what happened next.

The [comparison](../pop2/ghost_comparison.py) measures changes in the gap
between common passages, including the entrance and exit. Interior points
must be the same numbered visit from the same previous room in the same
order. It skips ambiguous crossings and retry or load boundaries. Time
spent on a detour still counts. When the runs took different exits from
level 6, the analysis of either 6 or 7 uses their combined time. It keeps
the shared part of level 6 and measures the fork through the end of 7.

The cue skips matching opening movements of equal duration in the two
recordings. For example, if the Princes fight identically for ten seconds
and then one waits, playback starts near the wait. The amount is still
measured across the whole stretch. It cannot identify the precise cause
of the difference inside that stretch.

## Phase 5.1 — Replay highlights

Select **Watch highlights** on a recorded victory to play a short
selection immediately. During **Watch replay**, **Watch route** or
**Watch both**, choose the **gold star** beside the speed button or
press **H**. The player pauses while you browse. Hover over a row or
select it with the keyboard or controller to preview that moment.
Open it to pause there. **Back** returns to the point where you opened
the list, keeping the previous play or pause state.

Victory recordings also have a [Cutscenes switch](#watch-route) beside
**Markers**. It applies to full playback. Highlight clips always skip
the story.

### Reading the bar

**Markers Auto** shows symbols when you pause or move the pointer near
the bar. Select that button in the list to cycle through **Always**,
**Off** and **Auto**. The game remembers your choice. The star and the
list are available in all three modes.

Point at a symbol for the picture, reason, level and time. Click to
play at the selected speed, even when paused. Bookmarks and shared
comparison points start exactly there. Deaths include up to six seconds
of the action beforehand, manual restarts five, and level results and
the finish three. This lead-in stays within the level and starts after
any earlier story scene. The full replay continues from there.

A small dot and a count in the preview indicate nearby moments.
Click this group and choose a row to start playing. Back cancels the
choice. Open the list with the star or **H** to inspect a still picture.
The bar below the symbols still accepts clicks and drags anywhere.

| Symbol | What it marks |
| --- | --- |
| Gold star | A bookmark you added to this recording |
| Skull or curved arrow | The last recorded picture before a retry after death or a manual restart. The clock stops before the death animation. |
| Trophy | A new personal best for a level at the time of this victory |
| Green or red arrow | Time gained or lost from the current perspective |
| Chequered flag | The final time, with the last picture of the run |

Solo records use earlier ranked wins under the same name and respect
the **No loads** filter. The arrows show the biggest level gain and loss
against the player's previous fastest game. Levels 6 and 7 count together
because a score alone cannot identify the exit. In **Watch both**, arrows
use the [shared passages](#where-time-changed) for each level. The preview
and the selected moment line up both recordings **At mark**.

### Saving a moment

Pause on a picture and choose **Add bookmark** in the list, or press
**B** on the keyboard while watching. Choose **Bookmarks** to filter
the list. To remove one, open it and press **B** again or select
**Remove bookmark**. In a comparison, the bookmark belongs to the solid
Prince's recording. **Swap** shows the other recording's bookmarks.

Up to 128 [bookmarks](../pop2/ghost_bookmarks.py) fit in a separate
`replays/<victory ID>.bookmarks.json` beside each recording. Moving the
recording with this file keeps them together. A missing or unreadable
bookmark file leaves both the replay and its score available. Bookmarks
on a live run or a practice result last until you leave the viewer.
For lasting bookmarks, use **Save replay** and watch the saved copy.

### Watching the selection

**Watch highlights** shows its length at normal speed. The
[selection](../pop2/ghost_highlights.py) plays up to 18 clips of at most
nine seconds each, in order, including the finish or the end of the
recording. Close events can share footage. Quiet levels can show a sword, a life upgrade, a close
call or the exit. A first victory needs no previous score. The lower
clock always shows the original elapsed play time.

In **Watch both**, each gain or loss lines up at its own mark. Other
clips keep your clock alignment if the Princes meet in the lead-up or
at the moment itself. When they are apart, the player tries **Each
level** if it brings them together. **Full replay** restores the clock
alignment you had before the selection.

The arrows beside Play and the mouse wheel move between clips. **Full
replay** continues from the current picture. Seeking, stepping through
poses, swapping cameras or changing clock alignment also leaves the
selection. Changing bookmarks takes effect the next time you start the
selection. At the end, press Play to watch it again.

## Phase 6 — Sharing replays

Open **Hall of Fame → Replays** or press **R** on a Hall table.
**Mine** shows your recorded finishes. **Imported** holds shared runs
you have opened. **Unfinished** holds recordings you chose to keep
during play. **Favorites** brings stars from all three lists together.
Its Source column reads **Mine**, **Guest** or **Saved**, respectively.

### Replays before your first win

Once play begins, choose **Current run** at the top of the library
or press **C** on any library tab. You can leave both the timer and
the ghost off. The game stays paused while you watch.

| Action | What you get |
| --- | --- |
| **Watch current run** | Play from the first recorded moment up to the pause. The player stops at the end of the footage. |
| **Watch last level** | Watch the last level you completed, including its attempts, with the playback clock starting at zero. |
| **Watch last death** | See up to eight seconds of the latest attempt before death, followed by the impact. A short attempt starts at its own beginning. |
| **Save replay** | Keep the current recording in **Unfinished** and open its details. Rename it, star it, watch it or add bookmarks. |

**None yet** means there is no completed level or death to show.
Unavailable rows are skipped when moving the selection. During
practice the page follows that attempt, including both levels of
paired 6–7 practice. Leaving practice restores the campaign recording.

When a clip is available, the retry prompt shows **R to replay** beside
a small red and gold diamond. Point at the text to highlight it, then
click to watch the same clip as **Watch last death**. You can also press
**R** or the button shown for your controller (**LB** on Xbox, **L1** on
PlayStation or **L** on Nintendo). The clip skips films and stops on
the final picture. **Space** in the player pauses or resumes playback.
At the end, **Space to replay** starts the clip again. **Back**, **Esc**
or the right face button returns to the
same prompt. Press **Space** there to retry. Watching a death again
leaves the attempt count and the game clock alone.

The [current recording](../pop2/current_run.py) keeps the final
animation separately from timed gameplay. Waiting for the death music
or leaving the prompt open adds no footage. A replay saved at the
prompt can therefore run slightly longer than the race clock. After
retrying you can still review the last impact from **Current run**.
Earlier retries in the full run use the usual timed pictures. Revival
at the altar replaces the provisional impact when play resumes.

Loading a game restores the recording that goes with that save.
Without matching footage, **Partial run** shows only what was recorded
afterwards. A restored recording can show the moments before a retry
even when the untimed impact is unavailable. Starting a new game
replaces the in-memory recording. Choose **Save replay** first to
keep a copy. A bookmark on a live replay lasts for that viewing.

Each [unfinished replay](../pop2/unfinished.py) is a local snapshot
under `replays/unfinished/` with its own name, star and bookmarks.
Saving the same footage twice reopens the existing copy. A later
snapshot keeps the earlier one. Choose **Delete** and confirm to
remove a copy and its bookmarks. **Cancel** is selected first.
Unfinished recordings can be watched, trimmed into video and, where
playable points exist, used for practice. They stay separate from
progress saves, victories, career statistics, shareable victory files,
comparisons and ghost targets, including Ultimate.

### Practice from here

In the replay player, seek to a picture and press **P** or choose
**★ → Tools → Practice from here**. In **Watch last death**, you can
also click **P to practice** in the upper right. You take control
immediately, even from a paused replay. A jump or a fall that ends in a
ledge catch or a landing keeps the chosen picture.

During the uninterrupted fall into a fatal impact, **P before fall**
rewinds to roughly a second before the last grounded picture. This also
works across room changes and at the end of the clip. **Shift+P** starts
paused on the exact playable picture, even in midair. Press **Space**
when ready to play. The untimed impact itself
has no playable state. Other deaths keep the usual rewind at impact.

When all eight seconds were spent falling, the viewer can still use an
earlier foothold from that attempt. If the attempt itself started in
midair, **P for level** opens level practice. Choose **Start** to confirm
or **Back** to return to the same paused replay.

After dying, **Space** retries that point. **Alt+N** or
**F1 → End practice** returns to the suspended game, including the
original retry prompt if you came from there. A trial
from a replay cannot replace a full-level record or unlock a scene.
Its activity belongs to Practice in Statistics.

In **Watch both**, switch to the Prince you want to control first.
In full recordings the untimed death animation uses the last playable
picture before impact. Seek earlier for more time to react.
Held keys from the replay are released. You decide the next inputs.

[Playable points](../pop2/practice_points.py) use a private, compressed
`.practice` companion file beside new local recordings and save-slot
replays. The file is matched to the recording and capped at 48 MiB.
Points beyond the limit, old recordings, imports and incompatible
[world states](../pop2/practice_state.py) can still be watched and
trimmed. Sharing a replay never sends these states. Deleting a saved
unfinished recording also deletes its companion.

### Export clip

Press **E** during playback or open **★ → Tools → Export clip**.
The initial selection follows the highlight, short death or current
position. Adjust **Start** and **End** by dragging the handles. The
pictures show the first and last included frames. Select an endpoint
and use **Left/Right** for a frame, or **Page Up/Down** for a second.
**Reset** or **R** restores the suggestion. **Preview** or **Space**
plays the selection. **Back** returns to the original replay position.

Choose **Export** to open the MP4 settings. Cycle **Range** to choose
what goes into the video.

| Range | What gets saved |
| --- | --- |
| **Clip** | Your selection of up to 30 seconds of gameplay. |
| **Full run** | The entire recording open in the player, with gameplay only. |
| **Full + story** | The complete introduction, the recording and its story scenes. Victories also include the epilogue and closing credits. Available when the replay has a story break. |

**Watch last death** and **Watch last level** open just that excerpt.
Open **Watch current run** for everything recorded so far. Switching
back to **Clip** restores your trim. Each export starts on **Clip**.

**Full + story** follows the solid Prince's route, even with **Cutscenes**
off in the player. The movie starts with **The Young Lovers**, the title
screen and **The Palace Escape** as one uninterrupted sequence. After
the epilogue, a victory ends with all four credit pages. Unfinished runs
stop at the end of the recording. The demo never plays.

The menu counts the opening as one scene and the credits as one more
when included. It also shows an approximate file size. **Exports**
shows the movie duration once the worker has timed the scenes. The Hall
clock, splits and playback preferences stay unchanged.

When the recording has the necessary poses, **Full + story** also shows
the escape through the window, the ship sailing away, the Prince getting
up on the beach and the waits at the stairs. These moments are rebuilt
from the game and the recording. Random scenery can differ. Time spent
in menus, waiting for input or loading a level is outside the recording.

The main audio track sets the timing of scenes and exit music. **Effects only**
uses Macintosh timing and keeps voices and effects. All tracks follow
the same pictures. A shorter arrangement can end before the next cue,
and a longer one can be cut at the next scene change. Switching tracks
in a video player leaves the picture and duration unchanged. New MP4s
label the tracks by arrangement and mark the shared voice language as
English.

The [video](../pop2/clip_video.py) uses the active perspective, normal
speed, life meters and recorded sound effects. It leaves out the second
ghost, replay controls and desktop sound. Older replays may
lack enemy health or sound cues. Preview plays just the effects.

| Option | What to choose |
| --- | --- |
| Resolution | 2× (1024 × 768), 4× (2048 × 1536, default) or 6× (3072 × 2304). The filter renders at the chosen size. |
| Filter | **Original** by default. Choose CRT Macintosh, CRT Arcade, [CRT Aperture, CRT Royale](SLANG.md) or a custom preset you've applied in Display settings. |
| Ambient Effects | **As recorded** follows changes during the run. **On** adds available effects throughout gameplay. **Off** disables optional ambience. Also available in AVI. |
| Quality | Compact favours smaller files. High is the default for sharing. Both use 4:2:0. Maximum tries 4:4:4 to preserve fine coloured details, especially on CRT masks. |
| Encoder | Auto can choose the CPU over a slow GPU. GPU requests hardware with CPU fallback. CPU skips hardware encoding. Filters still need a working OpenGL driver. |
| Audio | **Macintosh** by default, or **Effects only** if the music is unavailable. Choose any available combination of Macintosh, DOS Sound Blaster, DOS Roland MT-32, DOS PC Speaker and Effects only. Every track includes game effects. |

Left-click or press **Enter** to cycle a setting. Right-click or
**Shift+Enter** goes back one choice. In **Audio**, select individual
tracks or **Select all**, then **Set main** beside the track that should
play first. **Only main** keeps just that track. **Done** returns to the
video settings. The game remembers the other MP4 preferences when you start
an export. It uses only audio installed locally. To add DOS arrangements,
see the Sound menu. A player such as mpv can switch between named
tracks. A service that processes your upload may keep only the first one.

**Ambient Effects** starts with the replay's current choice. Use **Alt+A**
while trimming, previewing or choosing export options to cycle it for this
video. **Back** from Export returns to the trim with both thumbnails and
**Preview** using that choice. Each queued video keeps its own setting.
Returning to the replay leaves its effects and the game's options unchanged.
**On** can only approximate effects missing from an older recording or a
stretch played with ambience disabled.

The video filter is independent of the screen filter. **Sharp** looks
like **Original** at these integer scales. For a custom shader, preview
and apply it in Display settings first. Only the presets still available
in that session appear in Export. The recording contains no shader or
local path. If a preset changes or disappears before encoding, the job
stops and leaves your previous video intact.

For general playback and uploads, start with **High**. The four CRT
filters suggest **Maximum** to preserve their fine pattern of colours.
Choosing a filter leaves **Quality** unchanged. Check **Exports** for the
actual colour format. Maximum prioritises 4:4:4 even if it takes a slower CPU
encoder. It may use VP9, which needs a compatible player. If no encoder
can write 4:4:4, it tries 4:2:0 at the highest quality setting. Size is
an estimate. Busy scenes, custom shaders and different encoders can
change it considerably.

The format at the top is automatic. **MP4** uses the small
[FFmpeg](CLIP_ENCODER.md) included in desktop downloads. In a source
checkout, MP4 uses an installed FFmpeg on the system path. If the game
cannot find FFmpeg, **Export** offers only the selected clip as **AVI**
with unfiltered 512 × 384 Motion JPEG and stereo PCM effects. This leaves
your MP4 preferences unchanged.
Neither format needs an internet connection. Only a shared victory
recording can be imported as a rival.

#### Exports in progress

Choose **Export** again and pick a destination. A separate process
renders one video at a time. Leave the menu to keep playing, change
levels or watch another replay. Revisiting or trimming a replay does
not change a queued video. Open **Hall → Replays → Exports** or
**Exports** in the video settings to see progress, the selected filter,
the encoder and colour format, and an estimate of the time left.
Use the arrows or **Page Up/Down**
for other jobs. **Pause** holds that job until you resume. **Cancel**
asks before discarding it. A brief notice appears when a job finishes.

**Play video** opens a saved file in your usual player. **Open folder**
shows its location. The list is for this game session. Videos remain in
their chosen folders after you leave. When you exit with work pending,
choose **Yes** to resume and finish all jobs in the background, **No**
to cancel them or **Cancel** to return to the game. Keep the computer
running and the game files in place until the videos are ready. The
exporter checks the destination again before replacing an older file.

### Sending and receiving a game

1. Select **Export** on a recorded victory or open its row in the
   library and choose **Export**. Pick a filename ending in `.p2r`
   outside the game's own replay folder.
2. Share that one file yourself. It includes the recording, original
   player name, date, clocks and level results. Local titles, favorites
   and personal bookmarks stay on your computer. The game has no upload
   step. The recipient needs a compatible installation and game assets.
3. On the other computer, choose **Replays → Import** and open the
   file. Its details appear immediately. Choose **Watch replay** or
   **Watch highlights**. Import works even before your first win.

Use **Export** on the source computer even if you have found a local
`.p2r` with the same extension. The private file beside a score or save
needs its owner. Only an export includes the result. Scores without
recordings and practice attempts kept in memory cannot be exported as
shareable `.p2r` victories.

### Racing a friend

In the imported recording, choose **Ghost**, then set **Campaign**
to **From start** or **Each level**. You can also use **Practice ghost
→ This run** and **Pick level**. As with your own recordings, the two
entrances to level 7 must match. **Alt+G** can hide and restore the
chosen ghost. To follow only the times, select **Speedrun → Target →
Imported** with the campaign ghost off.

Select **Compare**, choose a run and press **Watch both**. Picking
a level instead opens the gains and losses for that section. In a
mixed comparison the local player starts in front of the camera even
if you opened the guest first. A negative gap means you are ahead.
Use **Swap** or **X** to watch the other perspective. Browsing or
comparing leaves the live race settings alone.

The target, recording and comparison lists separate **Mine** and
**Imported** when both are available. Only full unassisted finishes
can supply a target. The **No loads** filter applies to guest times
as well. Partial and assisted recordings can still be watched in the
library. Importing never adds a score to History, Classic or Best times,
changes a best level or supplies a segment for Sum of best.
Choose **Community** inside [Ultimate](#ultimate-ghost) to include
compatible imports in that opponent. Removing a recording from the
library recalculates an active Community opponent.

### Organizing replays

| Action | Controls |
| --- | --- |
| Browse | Click a tab or press Left/Right. Use the wheel, Page Up/Down, shoulder buttons or page buttons to turn pages. |
| Watch immediately | Click **▶**. Selecting the name opens details. |
| Favorite | Click the star beside the name, choose **Favorite** in details or press **F** on a row or in details. Gold stars are saved. The star inside the player still opens highlights. |
| Rename locally | Choose **Rename** or press **N** in library details. Use the same text controls as for a victory. Save a blank name to restore the player name or the default level label. |
| Share | Press **E** or choose **Export** on the victory or in library details. File selection uses the operating system's file picker. |
| Remove a copy | Choose **Remove** on an imported replay and confirm. Cancel is selected first. The original shared file stays where it was. Removing the active target selects **Clock only**. |
| Delete an unfinished replay | Choose **Delete** in its details and confirm. Its bookmarks are deleted with it. |

### Storage and compatibility

The [portable format](../pop2/replay_files.py) wraps one validated
version 3 or 4 recording and at most 8 KiB of result data. It preserves
the original inputs, poses, drawing and sound cues. An older solo replay
still has the limits of that recording. The importer checks lengths,
the file digest, score association, frame table, level layouts and
per-level times before installing a copy. A digest can identify duplicate
files and accidental damage. It cannot certify who played or verify a run
for a leaderboard.

Copies live under `replays/imported/`. The identifier comes from
the contents, independent of the supplied filename and local victory
IDs. Reimporting the same file selects the existing copy and can repair
a damaged copy. [Local names and favorites](../pop2/replay_notes.py)
for recorded wins and imports live in `replays/library.json`. Bookmarks
use the separate import identifier as well. Removing a copy preserves these private notes
for a later reimport. A damaged notes file leaves playback available
and the game refuses to overwrite the unreadable file.

## Phase 6.1 — Local career statistics

The game now keeps a private career for each player folder. You can leave
the timer and ghost off, quit before winning or skip entering a Hall name.
Your play still counts. [Statistics](#phase-7--statistics) reads these
counters directly. Older saves, scores and recordings
continue to work. They cannot reconstruct past attempts or death locations.

The file is **`career.sqlite3`**, beside `hall_of_fame.json` in
`Saved Games/PoP2 Macintosh Native` or the game's `portable` folder.
Close the game before copying it to a new installation. Everyone using
that folder contributes to the same career. No names, controls, screenshots
or replay files go into it. Career data stays on this computer. Saves, Hall
results and shared `.p2r` files carry no career data.

### What counts

The [observer](../pop2/career.py) uses the same [active updates](#phase-1--elapsed-play-time)
as the campaign timer. Loading a save restores the run clock and keeps
all career totals. For example, play 20 seconds, save, play 10 more,
load and play another 5. The run now shows 25 seconds. The career gained
35 seconds, including the abandoned branch. Watching the replay or
racing a ghost adds nothing for the recorded Prince.

The [store](../pop2/career_store.py) groups `totals` by mode, level and
statistic. A missing counter means zero events. A missing minimum or
maximum means no observation yet. Times use 60 ticks per second. Dates
use Unix seconds. Keep extrema when combining rows.

| Counters | Meaning |
| --- | --- |
| `ticks`, `starts`, `min_tracked_at` | Active play, fresh runs reaching a playable update, and the earliest tracked start or resumption. A load adds no start. |
| `attempts`, `loads`, `warps` | An attempt starts on the first playable update of a level or after a retry, restart, load or map jump. Count successful loads and jumps separately. |
| `deaths`, `retries`, `restarts`, `revivals` | Registered deaths, retries after death, voluntary restarts and automatic temple revivals. |
| `clears`, `deathless_clears`, `max_streak` | Completed levels, clears with zero deaths on the run clock and longest consecutive such streak ending on this level. A death, load, warp or mode change breaks a streak. |
| `clear_ticks`, `min_clear_ticks`, `max_clear_ticks` | Sum, fastest and slowest level times at completion. Divide the sum by clears for the average. Like the Hall, these include retries and any saved prefix. Use `ticks` for actual time spent. |
| `wins`, `min_win_ticks`, `max_win_ticks`, `min_win_at`, `max_win_at` | Level 14 victories before the epilogue, fastest and slowest run times, first and last finish dates. Practice can clear the level without winning a campaign. |
| `jumps`, `strikes`, `blocks`, `parries`, `spells` | Actions started, with successful parries separate from block attempts. Holding a key does not count once per frame. |
| `defeated_*` | Direct takedowns by opponent type, including skeleton collapses, a flaming sword's last parry and the final spell. A revived opponent can fall again. Environmental casualties and debug commands give no credit. |
| `potion_1` through `potion_6`, `life_upgrades` | Consumed flasks by kind (health, life upgrade, slow fall, inversion, poison, Jinnee). Only an actual increase in capacity adds an upgrade. |
| `distance_mpx` | Estimated path length in thousandths of an unscaled scene pixel, sampled between playable poses. Correct for room transitions and discard discontinuities larger than two tiles horizontally or one row vertically. |

Use the mode at the time of each event. The run clock distinguishes
`campaign`, `partial`, `assisted` and `partial_assisted`. Enabling an
assist marks subsequent activity and the result, leaving earlier activity
in its original group. `practice` has independent attempts and never
restarts the suspended campaign. Menus, demos, cutscenes, replay playback,
save previews, imports and hidden analysis tools contribute no play.

### Death locations

For each registered death, the `deaths` table stores mode, level, cause,
native method (`-1` when absent), room, X and Y. Matching locations and
origins share a count. Native death methods alone can be ambiguous. Lava
and a scythe both use method 5, so the hazard supplies its own cause. Keep `unknown`
when no specific cause is available. The location is the Prince's
unscaled anchor at contact, before a death animation can move him.
Rooms are zero-based, X is relative to the room, and Y is the row floor
plus the current vertical offset. Keep coordinates outside the picture.

Falls, water, quicksand, spikes and lava also retain the last grounded
sample as `origin_room`, `origin_x` and `origin_y` when available.
`origin_room = -1` means no sample. The [map](#death-maps) can show either end
of a fall across rooms. Each death contributes just once. Sum `count`
across locations, including any off the visible map, to reconcile the
result with the matching mode and level in `totals`.

A death counts even if the player loads or quits at the prompt. In the
level 13 altar room the game waits for a retry, abandonment or revival.
Rejoining the body counts only a revival. The existing run clock still
counts a death on retry, so its total may differ from the career.

### Durability

SQLite schema 1 uses application ID `P2CS`. A background writer commits
totals and locations together at the start of play, every 15 active
seconds and on events including death, retry, save, load, pause and level
completion. Normal exit drains pending writes. A crash can lose unflushed
activity. Failed batches stay in memory for another attempt. If the
folder remains unwritable, new data cannot persist. The game leaves
unreadable, unrelated or newer databases alone.

## Phase 7 — Statistics

Open the Hall with **Alt+H** and choose **Statistics** between **Replays**
and **Speedrun**. The **T** shortcut opens it from any of the three Hall
tables and returns to the same selection when you leave. After a victory,
choose **Hall of Fame** to reach the tables. The red and gold theme stays until
you leave. During play the Hall uses the current level's theme.

Select **Wins** in the Career totals to open that mode's wins. **Back**
returns to the total. Choosing another tab resumes normal tab navigation.
Practice shows **Trials** in that position.

| Tab | What to look for |
| --- | --- |
| Career | Active play time, deaths, wins, starts, retries, restarts, loads, attempts, clears, deathless clears and the longest streak of deathless levels. **What counts** explains the current mode. **Tracked since** is the earliest start or resumption across the whole profile. |
| Levels | All 14 levels, with time spent and deaths. Switch **By level** to **By time** or **By deaths** to bring the costliest levels to the top left. Levels with no activity come last. Open one to see attempts, clears, the number and percentage cleared without dying, and fastest, average and slowest clear times. |
| Activity | Open **Enemies defeated** or **Potions used** to see counts by type. The other totals include jumps, life upgrades, revivals, combat and spells. Distance is an estimate in screen widths. **Attempts** separates retries after death, voluntary restarts, loads, map jumps and temple revivals. Choose **Activity** inside a level for the same breakdown on that level alone. |
| Wins | Tracked victories in this mode, the first and latest dates and the fastest and slowest times. Wins count even when you skip name entry. Practice can clear a level but cannot win the campaign. **Ranked wins** compares complete, unassisted finishes saved in the local Hall. |

Use Left and Right to switch tabs, Up and Down to select a control and
Enter to open it. The [usual Hall controls](#controls) also work. In
**Levels**, Page Up/Down, the mouse wheel or a controller shoulder button
switch columns. In a level's detail view those controls and Left/Right
step through levels in the chosen order. Home and End go to the first
and last. Back returns to the same level in the list.

When more than one mode has data, use the lower left button to cycle
through **Campaign**, **Assisted**, **Partial**, **Partial (help)** and
**Practice**. Only modes with data appear. Click or press Enter to go
forward, right-click or press Shift+Enter to go back. The sort button
works the same way. These choices only affect this visit to Statistics.
The [counting rules](#what-counts) explain how a run can contribute to
more than one mode.

### Reading the times

**Play time** uses hours, minutes and seconds. **Clear** and **finish**
times use minutes, seconds and hundredths. A level time includes retries
and any opening restored from a save. Career time counts each stretch
of actual play once. A dash means there is no measurement yet.

**Campaign wins** counts victories since the date shown, even if you
skipped name entry. Switching modes shows that mode’s own count.

**Ranked wins** uses the local [History](#reading-the-hall),
including results from before career tracking began.
It accepts complete, unassisted runs with a time on every level, with
or without a replay. Imported replays and Classic minutes do not qualify.

If the Hall has more than one name, select **All players** in the
lower left to see one player's results. The list shows how many runs
match each name and ignores differences in capitalization. Select
**All players** again to combine the results. **Ranked wins** and
**Progress** share the player selection and the **No loads** checkbox.
Both filters stay set until you leave Statistics. Changing them leaves
Best times and Speedrun alone.

With one qualifying win you see its name, date, time, deaths and loads.
With two or more, compare the latest time against the first and see
the best, average and slowest times. Up to five results, the summary
includes the fewest deaths. From six onwards it shows the average of
the latest five alongside the overall average. Averages use the original
ticks and keep fractional ticks until the final display.

For example, if you saved two ranked times before tracking began, then
won once more and skipped name entry, you’ll see **1 campaign win**
and **2 ranked wins**.

### Compatibility with 0.9 profiles

The [reader](../pop2/career_summary.py) opens the existing 0.9 profile
read-only, without creating or migrating a file. Opening Statistics
reads only the totals table. The [death report](../pop2/death_report.py)
reads cause counts on demand and positions for one selected level at a time.
The game queues the read behind earlier writes and includes any remaining
in-memory counters once. You can leave while it loads. If a previous
write failed, the figures can include activity still waiting to be saved.
If the database cannot be read, use **Try again** on Career. Recorded
wins remain available from the separate Hall history.

### Death maps

Open **Career → Deaths** to see levels in order of deaths. **Share**
gives each level's percentage of the current selection. Choose **All
causes** to see the breakdown, then select a cause to filter the list.
The map also opens directly from **Levels → a level → Deaths**.

Brighter spots mark more deaths. Hover over a spot to see its count
and leading cause. Click or press Enter for a close view of the room
and a breakdown at that spot. Click another spot in the same room to
inspect it. Left/Right, Page Up/Down, the mouse wheel and controller
shoulders step through spots by frequency, even across rooms. Home
returns to the busiest one. Back closes the close-up first.

Select **Practice** on the map or close-up to set up that level.
You can change life, scene skipping and, where available, the route.
**Back** restores the map, filter, origin or impact and selected spot.
Only **Start** begins a trial, at the beginning of the level. A death
marker holds a location and count, so it cannot resume play at that
instant. While a trial is already paused, finish or leave it before
starting another.

- **Origin** starts with the last known footing for falls and other
  recorded plunges. If the record has no usable starting point, it
  uses the position at death.
- **Impact** shows where the death registered. Switching views follows
  the largest group of deaths shared with the selected spot. Switch
  back to return to the same ledge, even if other ledges lead to that
  landing. An off-map impact has no matching marker.
- **Mapped** counts the deaths with a position on the visible map.
  Deaths outside the level picture or without coordinates still count
  in the totals. A location can have an **Unknown** cause.

The [pictures](../pop2/death_map.py) use the F3 layout and the level's
scenery. They show separate floors and group nearby points within each
tile. They do not reconstruct the exact state of moving traps or enemies.
The [career rules](#death-locations) still apply when you quit or reload
at a retry prompt. Only your local profile supplies these locations.

### Progress graphs

Open **Wins → Ranked wins → Progress** after your first ranked win.
Each point represents one completed game. The graph runs from your
first win on the left to your latest on the right. Switch between
**Finish time** and **Deaths**. Lower points mean faster finishes or
fewer deaths. A gold diamond marks the first result or a new low
among the runs on the graph.
A tie keeps the earlier record. Deaths here come from the run clock,
which counts a death when you retry.

Move the pointer across the line or use Left/Right to read a win's
name, date, exact time and deaths. The wheel, shoulder buttons and
Page Up/Down also work. Home and End go to the first and last win.
Long histories scroll in a window of 21 points with a fixed vertical
scale. The graph opens on your latest run. Select an earlier one to
compare it with your first win and see your average at that point.
For example, **Run 6 vs run 1** shows the change since your first win
and **Average of runs 2-6** covers the five wins ending with run 6.
Changing the player or toggling **No loads** renumbers the runs and
recalculates records, averages and comparisons in both views.

Click a point or the selected result above the graph, press Enter or
use the controller's lower face button to open the full result.
**Level times** offers **Compare** when there is another eligible run.
If you have the recording, you can watch it here too. **Back** retraces
these steps to the same point, graph window, metric and filter.
Use the **Finish time** or **Deaths** button to change the metric.
In the full result, **Overall rank** counts all local players.
**No-load rank** excludes resumed runs but still counts all players.
The personal comparison uses the name on the run and respects **No loads**.
Browsing leaves the Best times filter and your active race alone.

### Ultimate Ghost

Open **Speedrun → Ultimate** or press **U** on the Speedrun screen.
**Local** starts with all ranked wins in your local Hall. If more
than one name appears, choose **All players** in the lower left to
build a ghost from one player's runs. Both **Ghost** and **Best**
then use only that player's results. Choose **All players** again to
combine local runs.

**Community** includes all local players and compatible imported
recordings. A diamond marks an imported segment. Returning to
**Local** restores your selection. Both tabs work offline and
follow Speedrun's **No loads** filter. They leave the Hall rankings,
individual records and **Sum of best** unchanged.

| Column | Meaning |
| --- | --- |
| Source | The recording that supplies this segment, or the timed result if there is no replay. |
| Ghost | The fastest compatible recording the game can play for this segment. This is the pace you race. |
| Best | The fastest eligible time, including local finishes without usable recordings. |

Use the arrows, wheel or shoulder buttons to switch between the two
pages. Select a row to compare sources. **Watch from here** plays the
original recording from the start of the segment. Back returns to its
details. The [two routes through the ruins](#two-routes-through-the-ruins)
make levels 6–7 one segment. Both levels always come from the same run.

**Race** selects the displayed opponent, turns on the timer and restores
your last campaign ghost mode. You can change the mode, lead, colour
and opacity under **Ghost**. Choose **Ultimate** for the practice ghost
there to follow the same opponent in training. In level 7 the drawing
requires the same entrance. **Alt+G** still toggles the two displays.

For example, if the best time is 1:22.76 but the fastest playable
replay is 1:32.01, you race the ghost at 1:32.01. Select the row to
see both runs and the gap between them. With only
times available, **Use clock** follows the best possible pace without
a picture. When there are no eligible results, you can still use the
regular timer. Browsing, watching and switching sources leave your
current target in place until you choose Race or Use clock.

The game remembers the source and player you chose for the race.
If no runs match, the timer continues without a rival. The game checks
files again in the background after launch, a new finish or a Speedrun
filter change.
Until the target is ready the timer shows elapsed time. The
[opponent](../pop2/ultimate.py) has its own level start times and uses
the recorded poses and room visits. It cannot be saved as a victory or
exported as a new recording.

## Verification

With imported assets, run from the project root in PowerShell.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
.venv\Scripts\python.exe -m unittest -q tests.test_hall_history tests.test_hall_page tests.test_hall_integration
.venv\Scripts\python.exe -m unittest -q tests.test_replay_files tests.test_replay_library
.venv\Scripts\python.exe -m unittest -q tests.test_current_run tests.test_current_run_integration tests.test_unfinished
.venv\Scripts\python.exe -m unittest -q tests.test_career tests.test_career_store tests.test_career_integration tests.test_portable_mode
.venv\Scripts\python.exe -m unittest -q tests.test_career_summary tests.test_statistics_page tests.test_statistics_integration
.venv\Scripts\python.exe -m unittest -q tests.test_death_report tests.test_death_map tests.test_death_page tests.test_progress_page
.venv\Scripts\python.exe -m unittest -q tests.test_ultimate tests.test_ultimate_page tests.test_ultimate_integration
.venv\Scripts\python.exe -m unittest -q tests.test_speedrun tests.test_practice tests.test_audio.PolyphonicCueTests
.venv\Scripts\python.exe -m unittest -q tests.test_practice_points tests.test_practice_records tests.test_livesplit
.venv\Scripts\python.exe -m unittest -q tests.test_clips tests.test_clip_integration tests.test_video_export tests.test_video_jobs tests.test_clip_filters tests.test_clip_planes
.venv\Scripts\python.exe -m unittest -q tests.test_ghost_track tests.test_ghost_race tests.test_ghost_sound tests.test_ghost_tempo tests.test_ghost_comparison tests.test_ghost_highlights tests.test_ghost_story tests.test_ghost_integration
.venv\Scripts\python.exe -m unittest -q tests.test_preferences tests.test_game_menu tests.test_menu_theme tests.test_cutscene_viewer
.venv\Scripts\python.exe -m tools.check_ghost_inputs
.venv\Scripts\python.exe -m unittest -q tests.test_campaign_timer tests.test_story_runtime tests.test_save_slots tests.test_temple_altar tests.test_final_whole_route tests.test_happy_ending
```

The Phase 2.1 checks cover tab and row navigation, the selected run's
preview, the filter explanation, controller prompts and the return from
level times. Both the timed and minutes-only paths check that saving
leaves the introduction paused without scheduling a dismissal.

The Phase 3 checks cover comparison without changing a target, a new
record against the old target, clean captures, temporary player data,
restoring a suspended game and keeping the audio channels separate.
The practice tests drive both 6–7 routes and the throne vision in level 8.
Skipping that vision removes 3,758 presentation updates at 60 Hz. Both
paths record 8,216 ticks of play. A final-level test casts the spell in
practice and returns to the original game before the epilogue.

The [practice point tests](../tests/test_practice_points.py) compare the
selected cavern frame and the next seven poses with the original fall.
They retry, restore the paused campaign, check the last playable moment
of a saved impact and exercise the final shadow and detached body.
[Personal record tests](../tests/test_practice_records.py) reopen the
local store and check both level 6 exits, level 7 entrances and the pair.

The [clip tests](../tests/test_clips.py) trim across different frame rates,
compare the preview with the isolated effects mix and check the AVI index.
[Window tests](../tests/test_clip_integration.py) exercise both handles,
controller navigation, background export, closing with work pending and
an MP4 impact when FFmpeg and ffprobe are available. The [video tests](../tests/test_video_export.py)
cover soundtrack selection, timing and player metadata. The [story tests](../tests/test_clip_story.py)
check chapter timing, carried audio, narration, the last frame and encoder retries.
The [filter tests](../tests/test_clip_filters.py)
check selection and failure paths. The [pixel tests](../tests/test_clip_planes.py)
compare the encoder input to the offscreen display, including both mask
periods, black borders and both colour formats. See the [Slang checks](SLANG.md#developer-checks)
to include the two Windows presets. The [queue tests](../tests/test_video_jobs.py)
check cancellation, failed workers and changed destinations. The [LiveSplit tests](../tests/test_livesplit.py)
use a loopback server and a hidden game. Most level exits are supplied.
Level 9 uses movement and the horse leap, which enters its scene without
waiting for another timed update. In a separate local check, the official
[1.8.37](https://github.com/LiveSplit/LiveSplit/releases/tag/1.8.37) core
read the supplied file, accepted all 14 times through its TCP command
handler and returned the expected game time for every split. That check
used a private listener without the desktop application or a real race.

In the [early campaign replay](research/early-campaign-audit.md), the two
level 6 routes reached level 10 with **60 minutes left** in both cases.
The new timer distinguished them.

| Level 6 exit | 12 Hz steps | 10 Hz steps | Ticks | Elapsed |
| --- | ---: | ---: | ---: | ---: |
| Left | 12,321 | 1,753 | 72,123 | 20:02.05 |
| Right | 12,504 | 2,001 | 74,526 | 20:42.10 |

With the replay tools enabled, a local check saved each route to a
temporary slot and opened it again. All **28,579** timed pictures
restored the recorded level, room and world frame with a living Prince.
The compressed practice files took about 7 MiB per route. A loopback
test server received the nine matching splits on each route. The route
harness omitted sound. In 83 additional starts across the two routes
the paused playfield matched the replay pixel for pixel, including
small gaps that keep the previous room visible after a cut. That
backdrop comes from the local replay painter and stays in memory.

Separate [temple](../tests/test_temple_routes.py) and
[final level](../tests/test_final_whole_route.py) scripts reached their
exits and restored another **14,666** timed pictures. Each started
with 12 health points. The QuickDraw seed was 1 except at level 13,
where it was 1300601360.
Level 11 needed one extra `tapL` after sheathing in room 23, before
`hopcatchR`, to compensate for the duel ending farther right. The
checks cover these routes and recorded states. They do not compare
every pixel or predict the next player input.

An AVI export across the level 8–9 boundary, starting 778 ticks before
the split, held repeated pictures with empty video chunks. The clip
took about 61 MB instead of 298 MB for a full JPEG on every tick.
Windows Media Foundation returned the same 337 picture changes at
the same times. FFmpeg decoded the same 1,800 pictures at 60 Hz.

Compared with `cbe9e1a6`, all 65,593 sampled states matched, including
story time. The comparison used the scheduled guard tapes and the same
seeds on each build, with seed 42 for the manual challenge and 1617 at
level 10. This checks the recorded port states under the replay harness.
It does not establish wall-clock duration or Macintosh equivalence.

Repeating the same two early replays for Phase 3 against `a40f12cd`
also matched all 65,593 sampled states. The route harness supplied the
inputs and seeds and omitted live presentation and sound.

A separate interruption check opened the Hall at 22 points on each
route, including live play, exits and story scenes. Each pause lasted 16
simulated seconds. On the second pass each pause included ten practice
updates in level 4 or 14. After returning, all 32,581 left and 33,012 right
samples matched the corresponding pause-only pass through entry to level
10. The comparison included player and opponent states, story minutes
and elapsed ticks. It used zero-input frames to open the Hall.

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
Even different coordinates can give overlapping sprites. The implementation
uses a shorter default lead, fades on approach and compares shared rooms
even when the two pictures are apart.

### Phase 4 checks

The rooftop prototype played the supplied level 1 tape with seed 1.
The [input check](../tools/check_ghost_inputs.py) reproduced all 799
timed samples and 4,227 ticks. To try the first level of a particular
local recording, use `python -m tools.check_ghost_inputs --finish ID`
with its victory ID from History. The automated test also changes the
second state check and expects the first difference at sample 61.

In the hidden scene, a one-second lead on that same rooftop route
produced visible pixels on 533 of 799 timed pictures. This compares
the room area with the clean capture, excluding the lower bar. A
separate level 10 check covered 32 pictures with the ghost visible
around the real Shadow. The live actor pixels stayed unchanged.

Both early routes again matched all 65,593 state samples from the
Phase 3 build at `366854dd`. The two test campaigns continued through
level 14 with the Temple scripts and the palace route described above.
Both used 12 life on entry to levels 10–13 and seed 1 in the later
levels. The second game raced the first. They finished at 147,477 and
149,880 ticks. Both recordings survived confirmation and reopening,
and the viewer drew all 57,837 stored samples using a fresh renderer.
These are scripted test runs with supplied health, inputs and seeds.

With the left route as the reference and the right route as the
player, a one-second lead gave the following matches across the **whole
campaign**. Count a sample's duration when level, room, visit number and
ruins entrance all match. These percentages measure when a picture is
eligible, before fading, clipping or occlusion.

| Mode | Matching play time | First shared room after entering level 8 |
| --- | ---: | --- |
| From start | 26.71% | +0:40.05 |
| Each level | 78.79% | 0:00.00 |

Neither mode drew a rival on the other entrance to level 7. Both kept
the real cumulative +0:40.05 at the exit of 7. Results vary with the
route, lead and pace of each attempt.

### Phase 4.1 checks

The same two scripted routes ran with the game's audio decisions
enabled and a virtual cue clock. The level 8 vision lasted longer than
in the silent harness, so the input driver waited through it. The
timed poses, diagnostic checks, scenery changes and level times on
both routes matched the earlier recorder at `cf1d50a1` under the same
audio settings. The clock driver and supplied health make these test
fixtures, not competitive runs.

On the left route, the clean game area from the live session matched
the replay at all 28,703 timed samples with optional atmosphere off.
This compared the 510 × 365 room before the HUD, filters and ghost.
Another 7,660 out-of-order lookups, including room entries, matched the
saved frame checksums. The right route had optional atmosphere on.
The viewer drew all 29,134 samples without a live game or a change to
the global random state. This checks coverage, not pixel identity for
the procedural particles.

The [room tests](../tests/test_ghost_integration.py) exercise the
displayed shadow flame before a cast, live guards, torches, lava,
atmosphere contacts, missing art and storage limits. The
[sound tests](../tests/test_ghost_sound.py) cover mixing, seeking,
rate changes, loads and shortcuts. The [tempo tests](../tests/test_ghost_tempo.py)
check pitch, duration, stereo phase, the 4× stream against two offline
passes, silence before an impact, reuse of effects and continuity
across queued blocks at the SDL mixer output.
A real-time level 1 run separately exercised SDL
with a dummy output device. Both the live game and the replay produced
PCM and closing the viewer restored the paused game's mixer channels.
The recordings keep cue decisions, so the two waveforms need not match.

### Recorded Ambient Effects checks

Two local scripted playthroughs of levels 1–9 used different visual
seeds, room preparation between updates and imported artwork. Each
saved the live playfield and life bar checksums at 14,505 samples.
After a file round trip the unfiltered video frames matched both
checksums throughout each run. A further 1,125 seeks in the first
run matched, as did a separate 390-frame desert crossing and its
62 out-of-order lookups. At four points per level, switching to the
other run and back restored each primary picture. The asynchronous
preview matched the corresponding composited picture.

The [ambient tests](../tests/test_ghost_air.py) cover the opening
before the timed poses, a held image, changes to the effects setting,
room changes, a retry, independent readers and a seek from a checkpoint.
With QuickDraw seed 5 on level 1, the first guard pushes the idle
Prince off the roof. The test watches his entire fall through physical
row 6, checks the practice target, retries and reopens the recording.
The [death tests](../tests/test_practice_points.py) compare the
level-four fall with the live playfield through the untimed impact
animation, including the private worker handoff. These comparisons
use the port's own artwork before scaling, CRT filters and lossy video
encoding. They make no claim about other runs or older recordings.

### Phase 5 checks

The [timing tests](../tests/test_ghost_comparison.py) exercise mixed
five and six tick samples, ambiguous visits, detours, retries and loads,
unequal finishes, reversible swaps and stale preview jobs. The
[Hall tests](../tests/test_hall_page.py) use equal names with different
finish IDs and a damaged recording. The [window tests](../tests/test_ghost_integration.py)
also compare actual actor pixels and return from a dual replay to the
paused victory screen with the original race and files intact.

The [story tests](../tests/test_ghost_story.py) cover crossings at all
four speeds, branch and clock evidence, both cameras, the last frame
before a cut and the first sound after it. Window tests also exercise
skipping from pause, held Space, missing programs, film completion,
menu teardown and the final time.

Both Phase 4.1 test campaigns were played back as the primary recording.
All 57,837 primary samples rendered with their recorded actors. The
different entrances to level 7 never put a ghost on the other route.
The common part of level 6 ended at `11:13.76` in both runs. The lower
route gained `0:40.05` by the end of 7.

Two additional test fixtures replaced level 1 with fresh recordings of
the rooftop script, one with 15 extra exploration updates and one with
26 extra combat updates. The first lost 75 ticks, gained 156 and finished
the level 81 ticks ahead. The two cues appeared at `0:12.55` and
`0:43.60`. Both perspectives were checked against the packed samples at
every tick in all three clock modes. In a separate SDL check, ten changes
of camera selected the corresponding music, stopped the old sound and
returned the mixer channels on closing.


### Phase 5.1 checks

The [highlight tests](../tests/test_ghost_highlights.py) cover retries,
loads, past personal bests, both routes through the ruins, crowded
markers, simultaneous bookmark edits, damaged files and sound at cuts.
The [window tests](../tests/test_ghost_integration.py) exercise a hidden
victory screen with synthetic controller, mouse and keyboard input. They
check the preview against the full recorded picture, return to the same
paused result and leave the underlying clock and scores alone.

A local playback check used three scripted test campaigns with supplied
health and seeds. One recording included a death and a manual restart
before the ship. Its 41-minute, 59-second game yielded 17 clips totalling
2 minutes, 33 seconds. Across two solo selections and two comparisons
in both directions, the viewer rendered 11,330 camera samples in 97
clips. All 102 checked previews matched the pictures opened from them.
This checks playback of the recorded port states, including cuts and
different camera alignments.

### Phase 6 checks

The [file tests](../tests/test_replay_files.py) exchange recordings
between temporary profiles, including two copies with the same victory
ID. They check interrupted writes, a damaged copy, mismatched splits,
incompatible resources and an older solo recording. The
[library tests](../tests/test_replay_library.py) cover pagination,
overlapping edits, removal and unreadable notes. The
[hidden-window tests](../tests/test_ghost_integration.py) supply paths
in place of native dialogs and drive the game through import, a mixed
comparison, controller text entry, practice and a restarted campaign.

The three scripted Phase 5.1 recordings were exported and imported into
an empty test profile. The 87,246 recorded poses, display packets,
18,321 sound events and story cues matched. Four pictures per level
per game matched pixel for pixel across all 168 comparisons. The
receiving profile had no personal scores. In a separate rooftop test,
20 switches during each of **From start** and **Each level** with an
imported ghost preserved all 799 timed samples and the same 4,227 ticks.
These checks compare playback with the supplied recordings. They do
not establish the origin of a shared score.

### Replays during play

The [clip tests](../tests/test_current_run.py) check boundaries, room
changes, an impact at the recording limit, sound cues and highlights.
The [window tests](../tests/test_current_run_integration.py) exercise
keyboard, pointer and controller input in a hidden window. They follow
a fall across two rooms, keep its impact sound, revisit it after retry
and check the world, clock and random seed on return. They also pause
the tree scene after level 4, try both entrances in paired practice and
restore saves with and without their companion recording.

The [snapshot tests](../tests/test_unfinished.py) check duplicate saves,
independent edits, invalid data, write failures, deletion and isolation
from scores. In a separate temporary profile the previous build read
the original wins and imports after a snapshot was saved, renamed,
starred and bookmarked. The nine existing files kept their contents
and modification times throughout, including after deletion.

Two scripted campaigns through level 9 and individual level 10–14
routes matched the reference traces across 80,472 observed updates.
The checks opened **Watch current run** 42 times and **Watch last
level** 27 times. They also saved, reopened and removed 23 snapshots.
The last picture of each reopened replay matched the in-memory view.
These routes check the port against its earlier behaviour.

### Phase 6.1 checks

The [accounting tests](../tests/test_career.py) cover branching saves,
mode changes, death sites, room offsets, streaks and wins. The
[storage tests](../tests/test_career_store.py) check concurrent writers,
rollback, retries and incompatible files. The [window and route tests](../tests/test_career_integration.py)
exercise live controls, consumables, guard and hazard deaths, the altar,
practice, replay playback and a finish without a Hall entry.

For a reproducible map example, use the level 4 ledge in
`test_running_off_a_ledge_keeps_both_rooms_even_after_the_corpse_moves`.
With one life left, the Prince leaves room index 15 at (132, 346) and
lands in room index 16 at (181, 226). The body moves to X 187. In two
hidden game launches, quitting at the prompt then loading the same save
and repeating the fall produced one location with count two. The saved
opening contributed to career time once.

Both scripted routes from level 1 to the entrance of level 10 matched
the preceding port revision (`981cec86`) across 65,593 updates with fixed
seeds. Individual scripts for levels 10–14 matched another 14,879 samples. Career ticks
agreed with the active run clock on each level. These comparisons use
the port as the baseline and cover the supplied routes only.

### Phase 7 checks

The [summary tests](../tests/test_career_summary.py) check read-only
access, queued writes, failed writes, mode boundaries, empty and
incompatible files, result identity and chronology. The
[navigation tests](../tests/test_statistics_page.py) run without game
resources, including the selected tab indicator, button hit areas,
level sorting and independent filters. The
[window tests](../tests/test_statistics_integration.py) exercise a live
clock, a deliberately delayed read, controller and mouse input, victory
colours and damaged history in hidden windows with temporary player data.

The [location tests](../tests/test_death_report.py) reconcile cause
totals with queued, failed and live batches. The [map tests](../tests/test_death_map.py)
check the two level 4 rooms, omitted scenery, beach labels and the
game's random sequence. The [navigation tests](../tests/test_death_page.py)
cover the two ways in, filtering, following a spot across floors and
setting up practice. The window tests also cancel setup, simulate a
failed level load and confirm a trial before restoring the campaign.
The [chart tests](../tests/test_progress_page.py) include a first win,
ties, equal dates, missing matches and 63 wins on a scrolling graph.

The [Ultimate tests](../tests/test_ultimate.py) build temporary files,
including invalid, missing and imported recordings. They check the
selected source, level starts, branch, visits, splits, practice and
restored settings. The [menu tests](../tests/test_ultimate_page.py)
exercise cancellation and source switching. The
[hidden-window tests](../tests/test_ultimate_integration.py) open the
original recording at level 6, race the opponent, compare clean captures
and check the active target after importing and removing a replay. They
also follow a graph point through a replay and **Watch both** while an
Ultimate opponent is active.

The same fixed-seed routes used in [Phase 6.1](#phase-61-checks)
matched all 80,472 baseline samples with a Community opponent selected.
The check queried the timer and matching ghost pose on each playable
update, opening the map and progress views 42 times along the routes.
The alternative level 7 entrance suppressed the drawing for all 3,152
timed samples of that branch. These route checks exercise matching
and game state. The separate window tests cover drawing.
