# Hall of Fame, Phase 7 — Player statistics

**Planning note.** The [Hall guide](HALL_OF_FAME.md) covers the game
through Phase 6. The release idea is to keep that Hall in 0.9 and revisit
statistics for 1.0. Release targets, screen layouts and counting rules
are open for review.

Start with the questions a player can ask after just a few attempts.
Where do I keep dying? Which level costs me the most time? How much
faster have I become since my first win?

| Step | What the player gets |
| --- | --- |
| 7 | Career and level statistics. Start collecting causes and positions immediately so the heatmap has data when it arrives. |
| 7.1 | A death heatmap, a breakdown by cause and graphs of personal progress. |
| 7.2 | Ultimate Ghost, a rival assembled from the quickest compatible recorded segments. |

## 7 — Career and levels

Try a **Statistics** entry inside the Hall. Keep Best times, History and
Classic in place. Sketch the entry and the four views before choosing
the layout. Check them at 4:3 in the current level theme and in the
red and gold victory theme.

| View | Questions and measures |
| --- | --- |
| Career | Active play time, campaigns started and completed, deaths, restarts, longest streak of levels cleared without dying, first and latest win dates, fastest and slowest finishes. |
| Levels | Time spent on each level, attempts, deaths, clears, percentage of clears with no deaths, best, average and slowest clear times. Compare levels by time spent or deaths. |
| Deaths | What killed me most often? Where did it happen? Select a cause to see its distribution on the map. |
| Progress | How have my finish times and deaths per completed game changed? Which runs set a personal best? |

Other career counters worth exploring are enemies defeated, potions
drunk, life upgrades collected, distance travelled, jumps, sword strikes
and parries. Add each when the game can identify it reliably. For
example, a held button should count once per action and a room change
should never add a screen's width to distance travelled.

### What we can already show

- [Timed local finishes](../pop2/hall_history.py) have a victory ID,
  name, date and [campaign counters](../pop2/campaign_timer.py) for
  ticks, deaths and restarts by level. They can supply a history of
  victories, even if the replay is missing. Classic minutes alone
  cannot supply an elapsed time.
- Label that history **Recorded wins**. It misses abandoned attempts
  and two wins can share the same saved opening. Summing their clocks
  would count that opening twice. For actual career totals, count new
  live play once and show when tracking began. A load restores the run
  clock without undoing or re-adding past career activity.
- Use the Hall's full, unassisted runs for comparable records. Show
  how many results each average includes. Decide whether to group by
  local profile or Hall name. A player can play for hours before
  entering a name. Keep practice separate and exclude demos, replay
  playback, ghosts and imports from personal totals.

## 7.1 — Where did I die?

Open **Deaths**, choose a level and see its miniature with the most
frequent death sites highlighted. Pick a hotspot with the mouse,
keyboard or controller to see the room close up, the exact count and
the leading causes. Use the actual scenery to identify the spot.
Leave room numbers out of the player view.

For example, imagine **12 deaths on level 4, 9 mapped**. The brightest
ledge accounts for five. Select it to see four falls and one guard
death. Filter by falls and the ledge now shows four. The three deaths
without a usable position still belong in the level total.

- Show counts and percentages for falls, guards, spikes, blades, lava
  and other known causes. Keep unknown causes visible. A known location
  can still be useful when the cause is unknown, and vice versa.
- Reuse the [F3 map layout](../pop2/development_map.py) as a read-only
  view. Respect omitted rooms. Store the level, room and local position
  independently of window size. Keep separate floors distinct and use
  counts as well as colour. Explain that brightness measures frequency.
- For a fall across rooms, try marking the last ledge the player left.
  Compare that with marking the fatal landing before choosing a rule.
  Plot each death once. Never infer a precise location from a split
  time or the last visible [replay pose](../pop2/ghost_track.py).
- Capture the location and cause before the world resets. The current
  [timer](HALL_OF_FAME.md#phase-1--elapsed-play-time) counts a death
  on retry. A manual restart and an automatic temple revival are
  different events. Decide how Career handles quitting or loading at
  the death prompt without changing existing Hall results.

### Progress over time

Try compact pixel-art graphs of finish times and deaths in chronological
order. Mark personal records, show the average of the last five eligible
wins and compare the latest time with the first. Let players read exact
values for a selected win. With one win, show the baseline. With none,
let the player explore deaths and time spent already tracked.

## 7.2 — Ultimate Ghost

Turn [Sum of best](HALL_OF_FAME.md#speedrun) into an opponent.
**Personal Ultimate** uses eligible local replays. An optional
**Community Ultimate** adds compatible recordings the player imported.
Show the source run and time for each segment. Neither composite earns
a Hall place or changes personal records.

Follow the [existing route rule](HALL_OF_FAME.md#two-routes-through-the-ruins).
Take levels 6 and 7 together from the same run. Respect **No loads**.
At each boundary, switch the ghost only and leave the live game alone.
If the fastest result has no playable recording, show the fastest
available recorded time separately from the theoretical best. Fall
back to the clock where no segment is available.

## First task when work resumes

1. Build a read-only summary from a few local test finishes. Check an
   empty Hall, a Classic entry, a repeat victory ID, a shared save,
   an assisted win and an imported replay. Verify which numbers can
   be shown before the first new game.
2. Prototype one death on a recognisable ledge. Follow it through
   the retry prompt, a reload and a relaunch. Check that the heatmap
   and totals agree, including a fall into another room, a manual
   restart and a temple revival.
3. Review the mock-ups and counting rules before committing to a
   layout or storage format. Keep statistics local, separate from
   shared `.p2r` files. Old saves and replays should remain usable.

## Ideas to revisit separately

Future **Achievements** could reuse the same counters. Revisit
Challenges alongside them to avoid duplicating goals such as a
damage-free clear, a pacifist run or beating a time limit. Other ideas
include tracking wins, losses and time gaps against friends' ghosts,
keeping practice records and ghosts between sessions, and optional
LiveSplit support. An online leaderboard with downloadable rivals
would need its own hosting and verification plan.
The local heatmap and Ultimate Ghost can both work offline.
