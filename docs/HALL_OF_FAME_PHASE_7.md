# Hall of Fame, Phase 7 — Player statistics

**Status.** The 0.9 implementation includes the local career totals and
death locations from [Phase 6.1](HALL_OF_FAME.md#phase-61--local-career-statistics),
[Statistics](HALL_OF_FAME.md#phase-7--statistics),
[death maps](HALL_OF_FAME.md#death-maps), [progress graphs](HALL_OF_FAME.md#progress-graphs)
and [Ultimate Ghost](HALL_OF_FAME.md#ultimate-ghost). All use the existing
save, career database and replay formats.

Start with the questions a player can ask after just a few attempts.
Where do I keep dying? Which level costs me the most time? How much
faster have I become since my first win?

| Step | What the player gets |
| --- | --- |
| 7.0 | Career, Levels, Activity and Wins from the player's local profile and recorded finishes. |
| 7.1 | A death heatmap, a breakdown by cause and graphs of personal progress. |
| 7.2 | Ultimate Ghost, a rival assembled from the quickest compatible recorded segments. |

## 7 — Career and levels

**Statistics** sits between Replays and Speedrun in the Hall header.
Best times, History and Classic retain their three tabs. The four views
inside Statistics use the level theme or the red and gold victory theme.
The **Wins** total in Career opens Wins directly. The Hall's existing
hint lines explain available actions as the selection changes.

| View | Questions and measures |
| --- | --- |
| Career | Active play time, starts, victories, attempts, deaths, restarts, retries, loads and longest streak of levels cleared without dying. |
| Levels | Time spent on each level, attempts, deaths, clears, percentage of clears with no deaths, best, average and slowest clear times. Compare levels by time spent or deaths. |
| Activity | Opponents and potions by kind, upgrades, distance, jumps, strikes, blocks, parries, spells and an attempt breakdown. Available across a mode or within one level. |
| Wins | First and latest tracked win dates, fastest and slowest tracked finishes. Recorded wins compares the first and latest eligible times, including older results. |

### Sources

- [Timed local finishes](../pop2/hall_history.py) have a victory ID,
  name, date and [campaign counters](../pop2/campaign_timer.py) for
  ticks, deaths and restarts by level. They can supply a history of
  victories, even if the replay is missing. Classic minutes alone
  cannot supply an elapsed time.
- Label that history **Recorded wins**. It misses abandoned attempts
  and two wins can share the same saved opening. Show **Tracked since**
  using the earliest `min_tracked_at` in the local career. Read `ticks`
  for play time. Never add Hall clocks to it. A recorded win may predate
  tracking and a tracked win may have no Hall entry.
- Use the Hall's full, unassisted runs for comparable records. Show
  how many results each average includes. Career totals belong to a
  player folder and may span several Hall names. Separate practice,
  assisted and partial play using the modes in `career.sqlite3`.

## 7.1 — Where did I die?

Open **Career → Deaths**, choose a level and see its miniature with the
most frequent death sites highlighted. The **Deaths** button in a level
opens its map directly. Pick a hotspot with the mouse,
keyboard or controller to see the room close up, the exact count and
the leading causes. Use the actual scenery to identify the spot.
The view omits room numbers. **Practice** opens setup for the selected
level. Back keeps the same view and marker. The trial starts at the
level entrance only after confirmation.

For example, imagine **12 deaths on level 4, 9 mapped**. The brightest
ledge accounts for five. Select it to see four falls and one guard
death. Filter by falls and the ledge now shows four. The three deaths
without a usable position still belong in the level total.

- **All causes** opens counts and percentages for falls, guards,
  spikes, blades, lava and other causes. Selecting one filters the list
  or map. Unknown causes and missing coordinates are independent.
- The [map renderer](../pop2/death_map.py) uses the [F3 layout](../pop2/development_map.py),
  including its room omissions, with its own random sequence. Brightness
  measures frequency. Each occupied tile has one marker at the weighted
  centre of the contributing positions. Floors remain separate.
- **Origin** uses the last recorded footing when available and falls
  back to the impact. **Impact** uses the point of death. Each death
  contributes at most once in either view. Switching views follows the
  point with the most shared deaths. No location comes from a split
  time or the last visible [replay pose](../pop2/ghost_track.py).
- Use [recorded locations](HALL_OF_FAME.md#death-locations). Career
  keeps deaths even when the player quits or loads at the prompt. The
  [run timer](HALL_OF_FAME.md#phase-1--elapsed-play-time) counts deaths
  on retry. Manual restarts and automatic temple revivals are separate.

### Progress over time

**Wins → Recorded wins → Progress** graphs finish times and deaths
in chronological order. Each new record gets a gold diamond. The
[chart](../pop2/progress_page.py) retains up to 21 points on screen
and computes records over the entire filtered history. With more than
one local name, **All players** lets you pick a player. Recorded wins
and Progress share that selection and the **No loads** filter. The cursor
shows both exact values for a selected win. The graph opens on the latest
win. Each selection after the first compares that run with the first
and averages up to five eligible wins ending at the selection. Open a point
to see that win's times, watch an available replay or compare runs.
Back returns to the same graph selection.

## 7.2 — Ultimate Ghost

**Speedrun → Ultimate** turns the idea behind [Sum of best](HALL_OF_FAME.md#speedrun)
into an opponent. **Personal** can use one player's ranked wins or all
local players. **Community** combines all local players with compatible
imported recordings. Both respect **No loads**. The
menu shows source, fastest replay and best possible time for each
segment. **Watch from here** opens the original replay. **Race** selects
the displayed opponent. Neither composite earns a Hall place, changes a
personal record or becomes a shareable replay.

The [builder](../pop2/ultimate.py) checks likely winners first. It
keeps levels 6 and 7 together from one run under the
[route rule](HALL_OF_FAME.md#two-routes-through-the-ruins). Ties prefer
local recordings. A missing local replay leaves its time eligible in
**Best**. A guest needs a verified recording for either column. The
comparison follows the fastest compatible **Replay**, falling back to
the clock where there is no picture. Each chosen section keeps its
relative pose and visit times and gets a new cumulative start.

The [verification notes](HALL_OF_FAME.md#phase-7-checks) cover the
level 4 fall, chart navigation and the active race across both routes.

## After phase 7

The [replay tools](HALL_OF_FAME.md#practice-from-here) now let you
practise a recorded situation and [save a video](HALL_OF_FAME.md#export-clip).
[Practice](HALL_OF_FAME.md#practice-a-level) keeps personal records and
ghosts across launches. [LiveSplit](HALL_OF_FAME.md#livesplit) is optional.

## Ideas to revisit separately

Future **Achievements** could reuse the same counters. Revisit
Challenges alongside them to avoid duplicating goals such as a
damage-free clear, a pacifist run or beating a time limit. Other ideas
include tracking wins, losses and time gaps against friends' ghosts.
An online leaderboard with downloadable rivals
would need its own hosting and verification plan.
The local heatmap and Ultimate Ghost can both work offline.
