# Human Temple replays

Levels 10–13 use the original level entrances and opponents. Each Windows run
starts at 12/12 with the player in human form. Level 13 includes its scripted
altar resurrection. The Windows input recorder captures the held arrows,
Shift and Ctrl at each real update. The System 7 observer feeds the same
mask to ReadKeyboard, records the original actor state, and optionally
captures playfields for the contact frames.

## Windows entry to stairs

| Level | Exit | Final HP | Checkpoint slot | Update |
| --- | --- | --- | --- | --- |
| 10 | Room 19 | 10/12 | None | 527 |
| 11 | Room 24 | 5/12 | 2 | 4557 |
| 12 | Room 7 | 2/12 | 1 | 4467 |
| 13 | Room 32, Flame mode 13 | 12/12 | 1 | 3446 |

Level 11 waits four updates before the room-13 catch. In room 23 it
chooses the closest Birdhead, turns to face arrivals from behind and
parries the visible attack preparation. An early running jump engages
the approaching Birdhead in room 26.
Each replay reaches SEQS 70 with the level exit in progress.

## Paired coverage

| Level | Complete Macintosh tape | What the same keys verify on Windows | Next comparison |
| --- | --- | --- | --- |
| 10 | Room 19 at 556 with 10/12 | All 558 actor samples agree, including entry, checkpoint state and exit. Paired crops cover the Birdhead, walls, catches and stairs. | Wider scenery RGB still differs in several crops. |
| 11 | Room 24 at 4862 with 5/12 | Both games complete one shared 4,863-update tape. It covers checkpoint 2, both Birdhead fights, the room-28 blades and ledge catch, the room-29 moving rock and the exit. Windows finishes with 4/12. | Earlier combat leaves different HP. The recovery at the second room-28 blade remains one update apart, with three differing Kid-mask pixels at the room-26 ledge approach. |
| 12 | Room 7 at 4547 with 6/12 | Both games complete one shared 4,548-update tape. It covers the checkpoint, both sword fights, the room-14 and room-6 Birdheads, the west crossing, the timed room-8 opener and the stairs. Windows finishes with 5/12. | Earlier combat leaves different HP. The final gate crossing is one update apart, with the same body masks after alignment. |
| 13 | Room 32 at 3054 with 12/12 after the altar | Both games complete one shared 3,055-update tape from the ordinary human entry. Paired coverage includes the room-19 gate and checkpoint, the room-32 and room-2 Birdheads, the room-13 jump, the altar and the final 23 stair samples. | Random combat choices, altar recovery timing and several scenery crops differ. |

## Shared inputs in the original

The level-10 Windows tape starts from the same natural stand in room 22.
The first 95 updates agree in room, row, X, Y, facing, pose, form, mode
and HP. At update 95 in room 11, both are at X 60, Y 346 with 12/12.
The original shows running pose 7, and the port shows brake pose 53.
Original GenCtrl `6:11e4–1274` reads the displayed pose before the next
AnimChar. The Windows cycle transition can load pose 7 and invoke the
grounded controls again in that same update. The first brake discrepancy
also appears in level 12 at update 28 and in the live level-11 trace
at update 22. The first observed level-13 difference is the extra
vertical-jump preparation at update 44.

The full Windows level-10 tape finishes from the original entrance in
Windows. In System 7 the same tape fails to clear the room-11 Birdhead
section and ends in room 22 with 6/12. The separate original FrameAdv
human replay defeats the Birdhead, follows the room-8 climb without the
voluntary transformation, releases the slab and asks for level 11 at
10/12. Its fight inputs do not yet reproduce that clear in System 7.

An adaptive System 7 run instead engages the room-11 Birdhead while
staying on the bottom floor. It clears the fight at update 108 at X 416
with 11/12, reaches the room-19 stairs and requests level 11 at update
556 with 10/12. The recorded keys are reproduced below. Sampling those
same keys once per Windows update matches the human actor and health
from the entry through update 186, including the duel. All 59 visible
Prince masks in the fight crops at 52–110 match; the wider RGB crops
still have differences. At update 187 both are at X 110 in room 8 after
the wall impact. The original shows pose 15 before the automatic forward
step at 188. Windows had skipped directly to pose 121. The corrected
port displays pose 15 first. It keeps the consumed Forward latch
after the step at X 119, as `6:11b8–11da` does, so a held
arrow leaves the Prince standing there. All 24 actor-aligned crops
at updates 182–205 have identical visible Kid masks. At 187 the
crop shows 271 Kid pixels behind the
wall foreground. The Kid is fully hidden at 192–205. Background RGB
differs across this span.

At 259 both start from the same shelf in room 8 after the vertical
jump ends in pose 85. The active clip is SEQS 11, with selection 0
retained. Before the correction, Windows showed a run at X 156 in
the update where Macintosh shows idle at X 153. Windows now displays
pose 15 at 259 and starts the run on the next update. Both traces
match through 327. The 18 crops from updates 254–271 have the same
visible Kid masks. At 259 both show 975 Kid pixels and the wider
crop has 24,445 RGB differences.
With modifiers and vertical requests
applied before horizontal key callbacks within each sample, the
Windows replay also reaches the room-19 stairs. The final Up is
held until stairs completion in both games. Applying Right before a
same-sample Shift+Up request instead produced a wrong jump in room 14
and a fatal Windows fall. The fixed-sample harness uses ordinary key
handlers and suppresses their extra immediate advances for the
purposes of the frame comparison.

For the same level-10 tape, 25 actor-aligned crops at updates 346–370
also have identical visible Kid masks on the hanging approach.
Fifteen of the crops contain visible Kid pixels, peaking at 1,711 on
update 361. The scenery RGB differs. On update 371, native CutChar
`6:4918–4c0e` sees exclusive right edge X 554 and cuts right while
pose 89 hangs at X 536. The original shows that pose at X 26 in
room 19. Windows holds the same pose at X 536 in room 13.
Windows now allows the human Temple cut while hanging and honours
the original two-update delay after drawing a new room
(`2:60e2–60e4`, `6:4382–438c`). Poses 91 and 90 still show in room
13 on updates 369 and 370. The nine visible masks in room 19
match through update 379, including 927 visible pixels on the cut.
Before the grip timer correction Windows showed one extra hanging
pose 92 before pulling up.

The original sets the ledge timer to 12 in Catch at `4:392e–3930`.
PlayerCtrl subtracts one from it at `4:3cc8–3cce` before checking
the current pose. In both room-13 catches this includes the first
update at pose 80. The traces show 12 → 11 on updates 317 and 369,
then 1 → 0 on 328 and 380 before `6:18f2` accepts pending Up.
Windows now starts counting on pose 80 for human Temple catches.
It matches 67 consecutive actor samples and visible Kid masks on
updates 316–382, including 86 pixels at the first pull-up and 835
at the second. The wider crops still have RGB differences. Both
reach the real stairs at 556 with 10/12.

On the approach to the stairs in room 19, GenCtrl reads the
displayed pose before AnimChar (`2:6354–6372`, `6:05fe–0618`).
After the hard landing, the Prince shows pose 15 at X 443 on update
500 before the automatic wall step (pose 121 at X 444 on 501).
When the Prince reverses during the step, he still faces right in
pose 15 at X 462 on update 509 and turns left in pose 45 at X 450
on 510. Windows now reproduces both idle frames. All 558 paired
observations from entry to the stair request agree on controls,
actor state, displayed room, selected sequence and checkpoint slot.
The 46 frame crops from 490–535 also agree on the visible Kid mask,
including 978 pixels at 500 and 220 at 509. The wider crops still
have RGB differences. The replay logs
the tape's held Up until the stairs finish even when the game
clears its internal controls.

For level 11 the separate FrameAdv replay in
[room 26's route bridge](level11-route-bridge.md) leaves from the level
entrance and asks for level 12 at update 4705 with 5/12. The routes use
different duel and alignment inputs. The live replay of the full
Windows tape captures checkpoint 2 in both games, at Macintosh
update 1150 and Windows update 1151. The original drops from room 13
back into room 6 and dies at the blade on update 1566. Windows stays
on the upper route to room 23 and exits through room 24. A shared
route adds four idle updates after the hop in room 17. Both then
show the same poses through the jump and catch in room 13 and enter
room 23 without losing more life. On the shared duel input they are
both at X 378 and 11/12 on update 1620. Their fight starts to diverge
at the subsequent exchanges, and the original falls to room 31 and
dies at update 1880 while Windows finishes. The alternate original
FrameAdv tape also reaches room 23 in System 7, where it loses the
live fight. An adaptive System 7 input run clears the fight at update
1916, X 293 with 6/12. Replaying its recorded inputs in a second
System 7 boot matches the Prince until update 1727, then the original
fight diverges and dies on the attempted exit from the room. A separate
adaptive run clears room 23 at update 1907 with 5/12, reaches room 26
using the FrameAdv route's remaining inputs, and dies in the second
fight at update 2634. A live policy for both fights then wins in
room 26 at update 2571 with 6/12. Its subsequent climb stays in
room 26 and misses the blade passage in room 28. It later dies in
room 23 at update 3713. Allowing 45 updates for the slab to fall
after the first jump in room 26 leads to the expected room-28
climb at update 2765, with 5/12. The replay then dies to the room-28
scythe at update 3037. Align the crawl and blade phase before the
next jump to continue toward the exit plate.

Extending the crawl to X 475 clears that scythe in System 7 and
reaches room 29 at update 3341. The top-floor tile 29:7 changes
foreground from `0050` to `0010` while the Prince recovers from
the landing at X 303. The recorded Right tap and runs of six or
eight updates keep him on that floor. Plate 29:4 changes foreground
from `004c` to `204c` on the hard landing at update 3342, before
the first attempt to move right. That plate triggers the rock.
A separate live trial hops from X 307. The slab completes another warning cycle, foreground
`0060`–`0063` then `0020`, and remains tile kind 11. The Prince
reaches X 370 before the wall contact backs him to X 355 at 3434.
He loses all health at update 3510, X 213, with death method 13.
In a supplied FrameAdv placement with the intact slab, eight Right
updates from X 303 let the route reach room 28 with 3/12 and open
the exit. The live route still needs to reach the lower floor and
the exit plate. A controlled repeat needs a drop or forced slab
release ahead of the sliding rock; warning-phase changes alone
leave the passage closed.

Starting the running jump from room 32 after four more Right
samples still brings the Prince to X 278 on the room-29 transition.
The plate is pressed on the landing and the Prince dies to the
rock at 3470 with the exit still closed. The alternate Shift+Down
descent reaches X 285 and also activates the plate on the landing.
It ends in a crush at 3518. The earlier bounded FrameAdv replay
also presses 29:4, at tape sample 3314, and creates a type-6 rock
at X 459. Its working moving-object record still has type 6 after
the next movement. By the end of sample 3315 the stored record has
type 357, outside the rock dispatcher. The harness leaves
the moving-object array pointer at `A5−0x4496` null. At the next
plate redraw, `5:494e–4958` writes a rectangle into the same
low-memory addresses as the rock record. Giving the bank a
separate 30-entry allocation prevents that alias. The old tape
then dies in the room-23 fight with method 3 before reaching the
rock. Use a fresh route with the intact object bank or a live guest
run to continue the comparison through the exit plate.
In a live observer of the object bank, the rock enters at X 459
and moves two pixels per update. It is still type 6 at the crush,
on update 3430, and stops at X 210.

The current hostile Windows route uses eleven Right updates before
its final Shift+Up. It reaches room 29 at update 3457, X 292,
pose 108. Plate 29:4 stays at `004c` and the rock bank is empty.
The slab releases at 3531 and the Prince presses exit plate 29:25
at 3580. The live Macintosh landing described above starts from a
different approach and depresses 29:4. Repeat the longer Windows
run-up in the Macintosh guest and compare the approach and landing
before assigning a difference to the plate controller.

A bounded original CODE probe used the intact moving-object bank.
It held Right+Shift from the same falling pose 106, just below the
room entry, and varied only the Prince's X before one update. At
the X 292 landing, HitFloor `6:0280` starts at X 283 and caches
column 4 before the advance. CheckPress `5:127e` uses that column
with the current landing pose 108 and calls PushPlate `5:240c`.
Tile 29:4 changes to `204c` and starts a type-6 rock. A landing
at X 296 still takes that branch. At X 297 the cached column is 5,
the plate remains `004c` and no rock is created. This run supplies
the donor position and moving-object array to the CPU harness and
does not establish an input route to those positions.

On the earlier Windows tape at update 3457, the falling frame also
resolves to column 4. Checking the advanced landing pose instead
put the supporting foot in column 5, which is an ordinary floor
tile. Windows now supplies the cached column when checking a plate
on a surviving hard human Temple landing. The same normal input
presses 29:4 at X 292 and starts the rock. Continuing the former
route in the preview led to a crush at update 3569, X 213, with
checkpoint 2 retained. The updated human route opens the slab
before the rock runs. The route that reunites with the body in
level 11 uses that descent after reunion and finishes with 2/4.
A 0–2 cautious-step and 1–27 run-up sweep from X 102 in the
original CPU harness found no living room-29 route that kept the
rock bank clear.
A second sweep varied the length of the initial Right hold from 1
to 26 updates, five jump or step requests of 1 or 4 updates, and
four subsequent holds. The living landings in room 29 were all at
X 271–291 with a type-6 rock active. In the Windows preview, pairs
of step, run, jump, crouch and descent inputs started at six delays
from the hard landing. None of those pairs got the Prince alive to
a lower floor or another room. Both sweeps use saved harness states
at the branch point; a fresh replay is still needed for a usable exit.
Allocating the bank just before the old recorded room-32 launch
also reproduces a live rock on an X 295 landing. That conditional
experiment inherits the earlier null-bank run. Starting instead
above room 20 in a supplied room-21 position reaches room 20 at
X 93 under held Left. The fall is fatal on the lower floor at
X 72. The tested run, catch and edge-descent inputs neither land
alive nor catch the lower shelf. Gate 20:20 would provide an
alternative approach from room 27 if it could be held open early.

The player's Macintosh level-11 video shows a successful human exit
and another way down from room 32. Around 296–300 seconds, the Prince
steps toward the right edge, turns left, hangs, releases and lands
softly in room 29. He turns right and runs over slab 29:7 while
the rock moves above the lower passage. He returns west past the
lower blade and takes the stairs before the level-12 entry near 354
seconds. The video gives the route and visible poses. It does not
supply the game updates or keyboard samples.

A staged original CPU replay at X 102 in room 32 reproduces the first
part using three Right+Shift taps with 12 idle updates after each, a
Left tap with eight idle updates, then ten Down updates. Releasing
Down reaches X 251, pose 107, in room 29 after six updates with no
life loss. The separately allocated moving-object bank already has
the type-6 rock at X 459. Tested immediate and delayed eastward
runs from this supplied landing failed to reach the lower floor
alive.

A live replay follows the earlier room-23 and room-26 fights and
room-28 blade approach, then supplies those descent keys from the
normal idle pose in room 32 at update 3277. At 3340 it reaches the
same X 251 and pose 107 with 5/12. Plate 29:4 changes to `204c`
and a type-6 object occupies X 459 in the same update. A Right tap
at 3356 turns the Prince and a new Right hold starts at 3367.
By 3380 the Prince has reached X 373 and the rock is at X 379.
The next update bumps him before he reaches the slab. The rock
crushes him at update 3466. The video shows him already falling
past that point as the rock enters the visible alcove. The timing
of the turn and the first running sample still needs a living
replay before changing the plate controller in the port.

In the next guest run, release Down for 14 updates from the hang,
then hold Right through the turn instead of pausing between the
turn and run. The same landing presses the plate on update 3384.
The Prince reaches X 394 at 3412, with the rock at X 403. The
next collision stops the run, even though the slab proceeds
through warning and release. The rock finishes the crush at
3510. A supplied-state sweep over separate turn and run timings
reaches X 399 with the rock at X 403, still on the top floor.
The later exit plate remains untested on this live descent.

Revisiting the earlier part of the player's video shows a first
visit to the upper-left alcove of room 29. The slab at the far
side of that room drops while the Prince jumps in the left
alcove. He climbs back to room 32 before lowering onto the
right-hand passage.

A bounded original CODE replay supplies the idle stance in room
32, row 2, X 46 and the separate bank of moving objects. Eight
Right updates reach the left alcove of room 29. The landing starts
the warning at `5:284e`, with foreground `0050`. The first
Shift+Up jump writes `0060` there and the warning advances
at `5:0e24`. With a second jump and time for the countdown,
29:7 reaches tile kind 0 and foreground `0003`, with plate
29:4 still at `004c`. A Left turn, climb, cautious Left step,
Right turn and second climb return to room 32, row 1, X 102.
From there the cautious descent again presses 29:4. This time,
the Prince can fall past the missing slab to X 416 on the bottom
floor with 4/12. The continuation presses 29:25, opens the
stairs, crawls under both lower blades, opens gate 26:19 with
rubble and requests level 12 from room 24 with 3/12. That
longer run still supplies the room-32 stance and bank, so the
complete live comparison is a separate check.

The first live run of this first-visit route reaches the starting
stance at update 3225, X 46 and 5/12. It continues through the
lower plate and the first lower blade and reaches room 28 alive
at update 3972. In this full replay the slabs at 28:22 and 28:23
are already gone from the earlier traversal, and gate 26:19 is
already at 255. The copied crawl walks off the lip at X 197,
before the staged approach to X 165. It ends in a fatal original
fall at update 4081, X 185, with checkpoint 2 retained. The
staged stairs proof starts with both slabs intact in this second
passage. The live route needs to hang from the remaining lip
before dropping into room 26.

The next live run starts this branch at 3251, again with 5/12.
Crawl left to X 259 at the west lip of room 28, release and turn
right. Hold Left+Shift+Down from X 243 to catch the room-26
ledge, then release to land at X 192, Y 226 with 4/12. Two small
right jumps bypass the closing plate and reach room 24 at 4174,
with checkpoint 2 retained. In this run the loose floor at 24:22
has already fallen. Holding Right reaches the bottom at X 129
and then falls into room 18 at 4216. A supplied-state replay with
24:22 removed crosses that gap from idle X 124 with a small right
jump. It lands at X 289 with 4/12. One Right sample and a release
settle X 369 inside the staircase's trigger range. Up then
requests level 12 with 4/12. The two right jumps into room 24 in
this probe supply the live run's defeated Birdhead, open gate and
spent opener in room 26. The next live run reaches the first-visit
stance at 3311 at 3/12. It catches the same room-26 ledge, makes
all three jumps, then presses Up in room 24 at 4302 from X 369.
The original requests level 12 at update 4324, X 321, Y 304,
SEQS 70, with 2/12 and checkpoint 2. This replay starts in the
original level entry with 12/12 and uses controls throughout.
The recorded inputs repeat all 4,326 actor and checkpoint samples
in a clean boot with the static observer.

Both games capture slot 2 on update 1150 during the room-6 climb,
at X 404, Y 226, pose 141 and 11/12. The two routes use the same
inputs at 1132–1161. All 30 paired actor samples and 30 Kid masks
agree. The wider crops still contain scenery differences. At the
capture update both masks contain 944 Kid pixels and 1,148 other
RGB pixels differ in the crop `(299, 114, 509, 238)`.

The Windows route reaches idle X 124 in the same room and row after
its two `hopR` moves, with the loose slab gone and checkpoint 2.
Apply the 58 Macintosh inputs at 4267–4324 from that stance. All 58
samples agree in position, pose, form, capacity, sequence and checkpoint,
including the whole exit. All 47 visible masks agree. Forty-five wider
crops have other RGB differences. Windows has 6/12 and the Macintosh
2/12. At 4285 both now show pose 15 after the jump, then start the run
from the buffered arrow on the next update. Earlier Windows playback
differed at 103 in room 1,
where a held cautious step replaced pose 15 after the wall stop.

Windows now defers the held cautious step from pose 52 and the
held Shift+Up from pose 132, SEQS 37. The same original tape
matches through 213 and all 120 Kid masks from 94–213.
Forty-eight crops have other RGB differences. At 214 in room 4,
Collide `2:639a` picks SEQS 46 and returns X 439, Y 339, pose 102.
Windows reaches the same state inside its collision pass. Its wider
response-pose sweep then moves X to 441 to keep clearance at the gate.
That safeguard stays active. Both replays return to idle at X 446
and align again at 223. The latest whole-tape check has another
continuous match at 1132–1654, including the checkpoint and the
approach to the room-23 Birdheads. At 1655 the same Up request
leaves the Macintosh Prince in pose 153, SEQS 75, while Windows
shows pose 167, SEQS 69. Windows loses this fight at 1799.

A separate Macintosh observer uses the same keys from entry pose
15. The Prince still matches the archived run around the parry,
though the Birdhead's wind-up differs between the two Macintosh
traces. In the observer, two `Rnd(5)` candle calls precede the
Birdhead's strike roll at 1652. It rolls 161 against 50 and
continues SEQS 60. At 1654 a defence roll precedes a strike roll
of 18 against 50, and the next update displays SEQS 58's first
strike pose. The two complete original routes with the same keys
also differ in random words from update 56. This distinction
matters when matching the opponent at the room-23 contact.

A second room-23 tape branches after update 1639. Both games clear
all four Birdheads and keep checkpoint 2 on these inputs. At 2397
both stand in room 23 facing right at Y 226. Windows stands at
X 261 with 8/12 and Macintosh at X 251 with 6/12. The two
right-side Birdheads survive longer on Macintosh, and the final
part of the tape finishes them without further injury on Windows.

To repeat the room-23 trial, keep the full level-11 tape below
through update 1639. Append these 465 samples at 1640–2104,
then hold no keys for 293 updates.

```text
1*1 2*3 0*1 32*1 0*3 32*1 0*1 32*1 0*1 32*1 1*14 4*1 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 1*7 0*2 4*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 1*7 32*1 0*1 32*1 0*1 32*1 0*1
32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 2*1
0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1
0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1
0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 2*1
0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1
0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 4*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1
0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1
0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 4*1 2*1 0*1 32*1 0*1 2*1
0*1 32*1 0*1 32*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 2*1 0*1
32*1 0*1 2*1 0*1 32*1 0*1 32*1 0*1 32*1 4*1 32*1 0*1 32*1 0*1 2*1 0*1 32*1
0*1 2*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 8*7 0*14 32*1 2*1 32*1 0*2
32*1 4*3 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 1*3 0*2 1*2 0*1 32*1 0*1 1*5
0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2
1*3 32*1 0*2 32*1 0*2 32*1 0*2 32*1 4*3 0*2 32*1 0*2 32*1 0*1 4*2 2*1 4*1
32*1 2*1 0*1 32*1 0*2 32*1 2*7 0*1 32*1 0*1 4*2 0*1 2*6 0*1 32*1 0*1 4*2
8*29 0*8
```

For the next climb, keep this tape through 2159, then use
`1*1 0*18` and continue with updates 1980 onward from the full
Macintosh tape. Both reach the room-25 ledge at 2258, X 456,
Y 346 and pose 141. The aligned Prince body masks at 2204–2235
match on 20 updates. The other 12 show the nearer Macintosh
Birdhead corpses covering the Prince's feet. At 2204 the body
mask differs by 101 pixels. Supplying the Macintosh corpse
positions for drawing only makes all 32 masks agree.

On the next level of room 25, both are at X 444 in pose 15 at
2302 with Shift and Up held after the climb. At 2303 the native
controller reads the consumed Shift word (+1) at `6:0c50`,
skips TryPickUp and starts a short vertical jump in SEQS 14.
Windows previously took the flask immediately. At 2322 the
fresh Shift word (−1) makes the original call TryPickUp before
the Right+Up chord. Windows now reproduces both decisions.
The standalone Windows route takes the flask with a fresh
Shift press after the climb and continues from its usual stance.

On the shared tape, use Shift alone at 2322–2325 before resuming
the same inputs. That avoids carrying different buffered
movement out of the drink. The actors agree from 2204 through
2652, apart from life. Both gain one point at the flask and
reach room 26 before the next Birdhead fight. The 38 flask
captures at 2298–2335 match on 35 Prince body masks where
tested against his opaque sprite. Differently placed flask
sparkles cover some of those pixels at 2322–2324.

Before the plate-noise correction, Windows interrupted the crouched recovery at X 381
with pose 50 at X 404. The Macintosh continues pose 110 at X 378
on 2653 and bumps at 2656. The trace at `2:6d1e` returns 29 on update
2653, outside the 24-pixel contact threshold. The same call on
2656 returns −1 and selects SEQS 47. On 2653 the Windows Birdhead
had already advanced to X 394, while the original is at X 370.
The earlier masks matched through 2648. On 2652 there were 183
visible body pixels on Windows and 364 on Macintosh.

A separate live trace shows the flag read by AutoCtrl `4:053a`.
At update 2646 the Prince presses closer 26:18, setting the flag
before AutoCtrl and keeping the Birdhead at X 353, pose 166,
SEQS 77. AnimCharTap `4:3156` sets the flag on update 2647.
On 2648 the flag is clear and DoEngarde produces X 370, pose 158,
SEQS 90. Windows now samples the new human
plate press before ordinary opponent controls. Its existing plate
phase still applies the tile and gate changes. The test samples
the three updates with the level's normal Birdhead and closer.

The production run matches 473 consecutive physical samples from
2204–2676 apart from life. At 2652 the same 364 body pixels remain
visible in both games. All 23 Prince body masks on 2645–2667 match,
including the shove and the draw. At 2677 the Windows opponent
hits while the original Prince stays in pose 151. Windows reaches
zero HP at 2866 on this shared tape. The standalone routes reach
the later contacts and stairs. A new counter tape clears room 26
on Windows with 9/12. Its first Macintosh trial already differed
at the earlier room-23 fight on update 1651, despite the identical
recorded inputs and initial seed. A further trial needs the same
room-26 entry state before comparing those counters.

A second boot with the exact observer binary and all 2,668 keys
from the successful prefix still reaches a different room-23
strike at 1651. The first random-word difference in that boot is at
56 in room 1, with the same keys and actor state. Both later boots
finish with the earlier room-26 state untested. A shared defense
candidate can start at update 1640 in room 23, where both games
have X 363, pose 163, SEQS 56 and 10/12. It can select the same
new inputs for both from there before returning to room 26.

A shared defense starts after update 1639 from X 362, Y 226,
pose 158, SEQS 75, 10/12 and checkpoint 2 on both games. All
16 actor samples from 1640–1655 agree. At 1656 the original
Prince is parried at X 362, pose 167, SEQS 69, while Windows
shows X 355, pose 153, SEQS 75. Both clear the Birdheads.
On 2016 the original stands armed at X 322 with 5/12 and
Windows at X 381 with 4/12. Both have pose 171, SEQS 75,
and checkpoint 2. A fresh Windows playback of the original's
captured keys reproduces the Windows result. To reproduce the
fighting inputs, use the level-11 archive through 1639 and
append these 377 samples:

```text
2*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1
0*3 1*1 0*2 32*1 0*1 4*4 32*1 4*3 32*1 0*1 32*1 1*1 0*3 1*1 32*1 0*1 32*1 0*1 32*1 0*1
32*1 0*1 4*4 0*3 4*3 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*2
1*1 0*3 1*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*2
1*1 0*3 1*1 0*1 32*1 0*1 4*2 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1
32*1 0*3 1*1 0*3 1*1 32*1 0*1 32*1 4*1 0*3 1*1 0*3 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1
32*1 0*1 32*1 0*1 32*1 0*1 1*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 1*1 0*3 1*1 4*3 32*1 0*1 32*1 0*1 32*1 4*1 0*2 1*1 0*2 32*1 0*1
32*1 4*3 0*3 1*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 2*1 0*1 32*1 0*1
32*1 0*3 2*1 0*2 4*1 2*1 0*1 4*1 0*1 2*1 32*1 0*2 2*1 0*3 2*1 32*1 0*1 32*1 2*1 0*3
2*1 0*1 4*3 32*1 0*1 32*1 0*1 32*1 0*2 2*1 0*3 4*2 0*2 2*1 0*2 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*2 1*1 0*3 1*1 4*3
32*1 0*1 32*1 0*1 1*1 0*3 1*1 4*3 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 1*1 0*3 1*1 0*2 32*1 0*1 32*1 0*31
```

Run east to the closed gate in room 13 to bring the two positions
together at X 207, then turn and drink from room 13 cell 11. Both
reach X 111 and gain one life point. Both then return west, climb
through room 25, drink from cell 19 there and approach room 26.
They match for all 615 physical, sequence, view and checkpoint
samples at 2127–2741. At 2741 the Prince is armed in pose 171,
SEQS 127, at X 358, Y 226 with checkpoint 2. The original has
7/12 and Windows has 6/12. To reproduce the approach append:

```text
8*10 0*14 2*72 0*14 1*9 0*16 16*3 0*45 1*28 0*16 22*3 18*14 16*4 20*24 0*13 20*34
0*14 20*34 0*3 16*4 18*13 16*4 20*24 0*13 20*34 0*3 20*34 0*17 20*34 0*15 18*12 0*1
2*20 0*12 1*20 21*3 17*14 16*4 20*24 0*9 1*5 5*3 1*14 0*2 32*1 4*2 32*1 0*1 32*1 0*1
32*1 0*1 1*1 2*2 0*1 32*1 0*1 32*1 0*1
```

At the room-13 gate and flask, 48 of the 51 visible Prince masks
at 2110–2160 agree, and nine wider RGB crops are identical. The
three mask differences are at 2152–2154 as the Prince reaches
for the flask. They affect 16, 24 and 35 body pixels. All 22
body masks from 2720–2741 agree through the closer and Birdhead
draw, and three wider RGB crops are identical.

On Ctrl at 2742, Windows shows pose 160 at X 359 and the original
shows pose 151 at X 358. The Windows counter tape clears room 26
at X 353, facing west with 6/12, and eventually reaches the room-24
stairs on 4531 with 4/12 and checkpoint 2. The same keys leave the
Macintosh Prince facing east at X 326 on 2816 with 7/12 and an
active Birdhead. The original loses the room-26 encounter and dies
after a fall into room 23 by 2880. The next paired defense starts
at the shared pose and position before the Ctrl at 2742.

A fresh System 7 boot that waits for the shared controller at
2742 misses that duel setup. With the same earlier tape, the Prince's
first difference is a hit at 1656 in room 23, pose 172 with 9/12.
The recorded live defense previously gave pose 167 with 10/12.
The new boot loses the earlier fight at 1847. An uninterrupted
paired run from room 23 can choose defense from both actor banks
and continue to the room-26 encounter in the same session.

The next live paired trial reaches update 1958 with both actors
alive. The original has crossed to room 13 at X −22 in hurt pose
174 with 3/12. Windows is at X 546 in room 23, pose 157 with 7/12.
The controller stops when their rooms differ. To pursue this input
branch, the controller needs to read and defend each actor in its
own room through the seam before applying the gate alignment.

A later native boot reproduces the original room-26 entry, with
X 358, pose 171, SEQS 127 and 7/12 at 2741. The first boot of
that observer gives random word 1652354189 at update 427. The
matched boot gives 1061382253 there and reproduces the earlier
room-23 victory. Both games then clear the room-26 Birdhead with
shared defense. At 2850 the original stands at X 412 with 7/12,
facing east. Windows stands at X 437 with 6/12, facing west.
They sheathe and run to the closed gate at X 513, then return to
X 374, Y 226, pose 15, SEQS 13, facing west with checkpoint 2.
Keep the earlier shared input through 2741 and append these
420 samples to reach the lower platform in room 28:

```text
32*1 0*3 4*3 0*4 32*1 0*15 32*1 0*1 32*1 0*4 32*1 0*1 4*2 0*15 32*1 0*4 2*1 0*3 2*1
0*3 2*1 0*5 4*2 32*1 0*7 2*1 0*5 32*1 0*20 8*11 0*18 2*65 0*14 1*12 0*18 1*5 21*3
17*14 16*4 20*24 0*9 20*34 0*24 20*34 0*22
```

On the next `22*3 18*14 16*4` chord, Windows buffers the
forward jump from the turn and takes off. The original shows
idle facing east at X 108 and remains on the west platform.
The subsequent vertical jumps leave the original in range of
the spikes. It dies on 3212 in pose 188, SEQS 54, with death
method 4. Both games take the jump if the turn is sampled separately.
Append this block after 3161 to jump from the west platform, advance,
then rise after the crouch:

```text
0*4 2*1 0*15 22*3 18*9 16*4 20*24 0*18 24*10 16*10
```

Both show pose 16 at X 112 on 3182, land at X 273 on 3200 and
reach X 328 in pose 119 on 3259. They agree for 97 consecutive
physical samples from 3163 through 3259, with life carried forward
from the earlier fights. All 53 frame crops from 3163–3215 have
identical visible Kid masks and tight RGB. The wider crops agree on
28 frames and have four differing pixels each on the other 25.

With Shift+Right still held, on 3260 the original displays pose 15
in SEQS 49 at X 328, then starts the cautious step in pose 121,
SEQS 44. GenCtrl reads the previously displayed pose before AnimChar
(`2:6354–6372`, `6:05fe–0618`). Windows used to dispatch the cautious
step while drawing the new idle pose. It now waits for the next update,
extending the contiguous physical match through 3269. At 3270 the
original shows pose 118 at X 328, while Windows is at X 309 in the
wall stop. On this branch the original is cut by the scythe on 3290.
A lower crossing keeps the Prince crouched past that blade. From 3260,
use `0*3 8*7 10*101 0*20`. Both replays pass the blade alive and
physically agree for 170 consecutive updates from 3163 through 3332.
All 71 visible Kid masks agree at 3260–3330. Tight RGB agrees on 70
frames and wider RGB on 68. At 3330 both show pose 261 with 497
visible Kid pixels. That crop still has 11 tight and 435 wider
other RGB differences. Native terrain and video capture use the real
level and actor bank with only entry setup and the keyboard supplied.

Windows crosses to room 27 one update earlier at 3349. The original
stops the last crawl sooner, at X 106 instead of X 129. Both reach
X 309, Y 346 in pose 67 at 3423. The next 214 physical samples match,
as do 182 from 4136–4317 through the lower room-29 blade and into room
20. The original holds on the west wall for two additional frames on
the fall into room 19. After both climb back into room 20, both reach
X 93 in the wall-stop pose 52 at 4395. With Shift+Left+Up held on 4396,
the original displays pose 15 at X 93. Windows used to jump in pose 16
from X 89. The preceding jump had already struck the wall in SEQS 47
and the original was still in animation mode 5. GenCtrl routes that
mode through `6:05ee–05fa` before AnimChar draws idle. Windows now
waits when the earlier jump used the held chord. On the following
sample both show pose 121 at X 92, SEQS 32. The wall-stop regression
requires idle at X 93 before that cautious movement. The wider trial
that also suppressed a chord still pending at the start of the bump
broke the earlier room-28 approach. The correction distinguishes the
jump that already took off from a request waiting on the wall step.

Before the wall-stop correction, the following 1,383 samples took
Windows to the stairs at 4773 with 4/12. The original trailed from
room 20 and was cut at 4610 on its second room-28 visit. Use the block
as written through 4414, with the replacement described below, to
reproduce the subsequent successful shared route:

```text
22*3 18*14 16*6 20*24 0*6 20*34 0*20 20*34 0*18 22*3 18*14 16*4 20*24 0*8 20*34 0*12 20*34 0*23
2*9 6*3 2*14 0*12 2*21 0*11 2*9 0*16 20*35 0*23 20*34 0*13 1*3 0*3 20*35 0*17 17*13 0*1
2*3 0*3 20*35 0*17 18*4 0*9 18*4 0*9 18*4 0*9 1*3 0*3 8*11 0*14 2*29 0*5 1*3 0*3
17*13 0*1 17*13 0*1 17*13 0*1 17*13 0*1 8*7 9*9 0*7 1*8 0*1 1*8 0*1 1*8 0*1 1*8
0*1 1*8 0*4 1*9 0*11 1*12 21*3 17*14 16*4 20*24 0*22 1*21 21*4 17*14 16*5 20*24 0*7 1*9
21*3 17*14 16*4 20*24 0*18 8*7 9*9 0*7 1*2 0*7 24*10 16*10 17*8 21*24 0*19 1*3 0*1 8*8
0*13 6*4 2*12 0*9 6*4 2*12 0*31 22*4 18*14 16*4 20*11 0*22
```

The full shared route takes a lower continuation from room 20.
Change sample 4396 from 21 to 17 and keep the inputs through 4414.
The next block supplies samples 4415–4733.

```text
0*3 8*7 9*240 0*16 2*1 0*8 17*3 25*21 0*20
```

Both get to X 234 in room 28 after crawling, turn to face east
and catch the room-26 ledge. At 4733 both stand at X 192, Y 226,
pose 15, SEQS 11, facing west. Append updates 4196–4324 from the
separate original tape in Reproduction. Both games request level 12
at update 4862 in room 24 at X 321, Y 304, pose 0 and SEQS 70.
The original has 5/12 and Windows has 4/12. Both retain checkpoint 2.
The run starts with 12/12 at the ordinary room-5 entry pose 50.
The fresh original observer verifies its boot against the earlier
room-23 and room-26 states and the room-20 impact at update 4395.
The entry setup and keys are supplied, with the original level,
combat, trap and checkpoint state used throughout.

This tape matches 1,421 of 4,864 samples including entry, or 3,464
when the inherited difference in HP is excluded. It matches 273
consecutive physical samples at 4382–4654 and 125 at 4679–4803.
Windows leaves the blade recovery a sample earlier on 4655. Both
settle at X 234 in room 28 before the turn on 4681. The 18 aligned
blade captures at 4640–4680 have identical body masks. The 23
other captures show different positions or poses at the same sample.
The ledge sequence at 4681–4734 matches 53 of 54 body masks and
wider crops. At 4702, three Kid pixels differ at viewport Y 338–339 as the Prince drops
past the floor. The original floor and actor draw rectangles at
that sample would isolate the cause. At 4706 the Kid is fully hidden in both games. All 22
visible masks from 4830 through the stairs agree. The tight RGB
matches on 16 of those 22 and wider RGB on four. Updates 4852–4862
show no Kid figure in either capture.

A fresh Windows route also finishes through the first visit.
Use the normal hostile route through the `runR20` that first
enters room 32, then use the following macros. Continue with
`leapcatchL11` just before `leapcatchLroom27`, through the
remaining stairs macros. This was replayed from the normal
entry with 12/12 and finishes at X 321 in room 24.
The same native input also reaches the bottom on Windows.
For the contact comparison, the Windows recording supplies
10 current life and capacity 12 at level entry. Its earlier duels
leave it at 5/12, matching the original at X 102 in room 32,
with checkpoint 2 taken, the slab already gone and the rock
still stopped. At 3554 the original displays idle at X 244 after
SEQS 47, then turns on the next Right sample. At 3574 Collide
`4:5738–5822` shifts X 404 to 401 with the released slab at cached
cell 29:7. It passes margin 12 to `10:2036`, which admits the
rock's left face at the cell's boundary. The original selects SEQS
47, which lands on pose 50 at X 385, Y 106. The same branch is
confirmed in the bounded replay from room 32, supplying its entry
stance and a separate moving-object bank. `5:1202` skips CheckFloor
on the three mode-5 bump poses. Windows now matches all 96 samples
from 3481–3576 through the contact and all 46 visible-Kid masks at
3531–3576, including the hidden silhouette at 3544. Nineteen of
those crops still differ in other RGB pixels. At 3577 the original
falls to X 401 and Windows falls to X 405. Both reach row 1 at
Y 125 in pose 102. The separate Windows sequence below crouches in
time for the lower blade.

```text
runR8 climb climb tapL climb stepL tapR climb
nudgeR nudgeR nudgeR tapL down runR28
tapL stepL stepL stepL stepL crawlL
creepL8 creepL8 creepL8 creepL8 creepL8 creepL8
```

On Windows the same sampled duel aligns through update 1649 with
the live original when the fight is started from the matched
room-13 crossing and its recorded random seed is supplied at that
boundary. The second Birdhead lands at X 253. The original
retains selected SEQS 186 while the active falling clip is 209, so
HitFloor `6:0376–038c` starts SEQS 187 at pose 220. The port now
matches this transition and the next pose 221 at X 261, replacing
pose 229 from SEQS 63. The first guard still chooses a different
attack at update 1652.

The Windows Shadow replay keeps the small flask, the first Birdhead
duel and then reunion at 4/4. The human climbs from below the
room-23 ledge instead of running past the new Birdheads and jumping
back. The run passes the room-26 fight and finishes at the room-24
stairs in human form with 1/4.

A separate level-13 FrameAdv run reached the altar in human form,
successfully revived and asked for level 14 at update 3606 with 4/4 in
Flame mode. It starts with 4/4, takes the crawl past the first blade and
supplies the altar's clock admission. The Windows comparison starts with
12/12. A paired level-13 replay requires the same life and clock
conditions in both games and a live replay of the altar inputs.
System 7 confirms the earliest pose difference on the Windows tape,
then stays below in room 20 and reaches the live scythe at update 238.
It selects pose 267 and dies. Windows is already above that path and
has moved into room 9. The next comparison takes the lower crawl in
both games to reach the blade from comparable positions.

The 288-sample tape below tries the lower crawl at 4/4. Both pass the
first blade at room 20 and return to pose 15, with the original at
X 145 and Windows at X 147. Movement under the blade differs by up
to several updates. For example, at 240 both are on the same row
with 4/4, but Macintosh uses pose 253 at X 233 while Windows uses
pose 247 at X 245. The masks from those two frames correspond to
different poses and positions. The next paired passage needs an
aligned approach to compare overlap at the blade itself.

### The level-13 wall impact in room 16

The lower crawl extension reaches the same standing position at
update 406 in room 16, row 1, X 338, facing left, with 3/4. The
same Right, Shift and Up reach X 472, Y 244, pose 102 at update 423.
On the next update, original Collide `2:639a` encounters the wall in
jump mode 3, with SEQS 18, pose 103, X 484 and Y 252. Its
GroundBump call at `4:582a` and correction at `4:5868` move the
actor to X 459 and prepare SEQS 45, showing pose 102 at Y 257.
Windows previously took the barrier correction to X 469 while
retaining pose 103 at Y 252 because its falling flag was set.

Windows now applies the jump collision response to this human Temple
state. The Flame and free-fall paths retain their existing handling.
Both actor traces now agree through update 426. All 14 crops from
updates 413–426 match in both visible Kid pixels and full RGB,
including the 1,317 visible Kid pixels at contact on update 424.
At 427 both show pose 105 and Y 312 but differ by two pixels in X.
The Macintosh still has horizontal velocity −2 from a fall in the
earlier room. HitFloor zeros vertical velocity at `6:0476–0478`
and retains horizontal velocity. Windows now preserves it after a
surviving hard landing in human form in the Temple and on entry to
that shaft bump. The same samples match X, Y, pose and HP through
update 511, then realign at 570 through 886. An additional 23 crops
match in both visible Kid pixels and full RGB at 427–449, including
the five visible pixels before the downward cut and 425 on the
landing in room 1. In room 18, at update 1096, the original keeps
running on a brief Right+Shift+Up and Windows starts a standing
jump. This is the documented first-running-pose chord allowance in
[intentional port extensions](../INPUT_RECOVERY.md). Omitting Up
on updates 1096–1098 allows both to run off the edge and reach
room 6 together at update 1105 with 1/4. The extended tape later
leaves the Prince on different floors at the room-10 climb.
System 7 dies at 1380 after dropping into room 17. Windows reaches
room 11 and dies at 1462 during its next drop.

The next tape inserts two Shift-only samples before the first Up
at 1117. Both then show idle at X 447 in room 6 on update 1118 and
select SEQS 24, pose 67, at X 462 on update 1119. They agree through
1222 in room 17. At 1223 Macintosh shows idle at X 166 after
landing from SEQS 3, while Windows begins the automatic step at
X 168, pose 121, one update early. Macintosh likewise shows idle
after SEQS 40 at 1236, before its next jump. The remaining inputs
take Macintosh through room 19 and into room 32 at update 1589,
with 1/4, and activate checkpoint 1. Windows lands on the lower
floor of room 19. Matching the terminal poses and the timed gate
approach is still needed before the room-32 duel can be paired.
Deferring both of these Windows transitions in a temporary build
matches the actor and selected sequence through update 1368. At
1369 the Windows Birdhead kills the Prince in room 10 while the
original survives the exchange. Those transition changes also
break earlier tested routes in levels 11–13. They need route and
guard checks before integration.

With inputs picked from live Birdhead poses, the Macintosh replay
clears the room-32 duel at update 1907, X 460, and enters room 2 at
2001 with 1/4. The first Birdhead in room 2 loses all life at 2136.
The next Birdhead enters the active bank at 2143. The first run
treated the interval between them as the end of the fight and
ran left into the next strike. It died at update 2176, X 227.
In a second run the Prince waited and defeated that Birdhead at
2233. Another appeared at 2243 and killed him at 2268, X 138,
during the leftward run. A defended advance then reaches room 28
at 2523 and room 13 at 2567, still at 1/4. The inherited jump
timing leads into the room-13 gap before the Up input comes.
That trial ends at 2592. The next approach starts the jump
near X 342 while the Prince is still running. In that run the
original crosses into room 29 at 2600 and enters the altar room
at 2636 with 1/4. The human Prince dies at 2653 with death
method 10. The altar restores 4/4 in Flame mode at 2899 and
returns control standing at X 405 on update 2904. A continuation
runs through the real stairs in room 32 at update 3151, X 168,
Y 184, 4/4, with checkpoint 1. The recorded keys repeat the
complete result in a second System 7 boot with the ordinary static
input observer. Both Macintosh traces match on all 3,153 samples
including entry. The same Windows tape ends at update 1469 in
room 18 with 0/4. The first pose difference remains at 44.
A third Macintosh boot with the same 3,152 captured keys and capacity
12 matches the Prince's poses and movement through 1906 while
retaining eight more points of life. The guest random words already
differ at 1826 and the Birdhead banks at 1830. At 1907 the 4/4-start
Prince shows X 470, pose 233, SEQS 92. The 12/12-start Prince shows
X 460, pose 158, SEQS 75. The latter dies in room 2 at 2611 before
the altar. To compare the route from 12/12, both runs still need a
viable shared fight through this divergence and the earlier Windows
room-20 wall response.
Matching the room-17 transitions in a temporary build exposes a
room-10 combat difference. The third Birdhead enters one update
earlier on Windows (1361 versus 1362). At 1363 the second Birdhead
chooses SEQS 57 at X 220 on Windows and SEQS 86 at X 217 on
Macintosh. Separately, the original shows pose 15 at X 262 on
update 44 after the forward jump (pose 33, SEQS 3), then starts
the vertical jump on 45 with Shift+Up still held. Deferring the
Windows request to the same update makes the opening match
through update 114. At 115 both
select pose 102, and original Collide moves X 14 to X 24. The
Windows response also reaches X 24 and then applies its wall
clearance to the wider response frame, moving to X 33. That
protection needs to stay in force while aligning the approach.

The two completed routes share the final stair animation in Flame
mode. Splice Macintosh 3124–3151 when the Windows route enters room
32 and shows brake pose 53, X 80 on Windows and X 119 on Macintosh.
The five approach samples retain this X difference. The next 23
samples agree in position, pose, facing, mode, sequence and checkpoint,
from the staircase snap to X 111 through the request to level 14.
All 12 visible Kid masks agree, and six of those crops have other
RGB differences. The Windows route has 12/12 and the Macintosh has
4/4. This verifies the actor at the exit with controlled inputs
from the braking pose after each game's route.

A short replay retains the wall clearance and realigns after the
contact. Use the complete Macintosh tape through update 121, then
append `0*18 8*20 9*42`. The live System 7 run and the corrected
Windows replay agree through 114 and again from
124 through 201. Both reach room 20 at 169 and finish at X 371,
Y 226, pose 109 with 4/4. The visible Kid masks on the initial
impact contain 1,367 pixels in each game, with 1,504 differing
positions due to the nine-pixel X difference. Of the 83 aligned
captures from 110–201, 78 masks match. The five differences are
updates 164–168, where X is negative before the left cut. For
example, at 164 Windows shows 918 Kid pixels and the Macintosh
904, with 92 differing positions in X 1–36. A second System 7
capture logs AddCharObj `3:0178–017c` calling ConvertX `4:33e6`.
At 163 it stores X 3 unchanged. At 164 it stores −3 from a
drawing point of −2. The five updates with negative drawing points
all subtract one before clipping to the viewport `(0,0,510,365)`.
Windows now uses this drawing conversion for the unarmed human
Prince in the Temple and retains his collision and clip bounds.
All 83 aligned visible masks from 110–201 agree after the change,
including the five negative-point updates. Sixty-two of the wider
crops still differ in RGB. The regression replays the original
input through 164 and checks the original 904-pixel mask and
the unchanged collision position.
The route tests wait slightly longer before the second Up in level
13's opening and level 10's stair approach. The 558-sample paired
level-10 tape still matches without any input changes. Without
the revised approach, the corrected build takes the earlier
3152-sample tape into a fatal blade contact in room 20 at 303.

Extending the 202-update tape with `9*80 0*22` and then the
complete original tape's updates 285–370 passes the room-20
blade and reaches room 9. GenCtrl sees pose 33 before AnimChar
displays pose 15 at update 325. Shift alone starts the cautious
step on 326. At 337 the actor finishes the step in pose 132,
SEQS 40. AnimChar displays 15 at 338 before the held Shift+Up
request starts the vertical jump at 339. Windows now observes
both standing updates for these held inputs. A fresh replay of
the changed game matches all 247 consecutive samples from
124 through 370 and all 45 visible masks at 313–357. Holds after
horizontal release are retimed at the level-11 climbs and return
from room 20, the level-12 genie return, and the level-13 room-17
climb. The exact level-10 tape still matches on all 558 samples.

At 371 both start pose 107 at X 401. Original EnGarde runs at
`2:6258` before the Prince moves. The opponent copy read by
`2:6c64` is a Birdhead at X 425, Y 216, pose 211, mode 1 and
alert 3. GetDist returns −24 at `2:6d1e`. The unarmed bump
starts SEQS 47 at X 427 with pose 50. Windows has the same
opponent position and pose at the bump call, with alert 1 from
before its previous move. Rechecking just this alert in the
preview reproduces the original bump. The next update tests the
native repeated bump while Windows takes its existing SEQS
46/47 gate. The available replay establishes this scheduling
difference and leaves the broader combat ordering for follow-up.

A defended entry avoids the repeated bump with ordinary inputs.
Keep the extended tape through 370, then use
`2*1 0*3` and repeat `32*1 0*1 4*1 0*1` eight times. A live
Macintosh replay and a Windows preview with original alert and
generation order agree on all 283 Prince samples from 124–406.
Both finish the segment at X 406, Y 226, pose 154 with 3/4.
The first Birdhead still diverges at 388. It advances in SEQS 86
at X 423 on Macintosh and retreats in SEQS 57 at X 426 in the
preview. The second Birdhead's entry agrees. Supplying the recorded
Macintosh random seed before the duel did not change that result.
Of the 37 drawn Prince masks, 20 match with those opponent states.

The current Windows build matches all 283 Prince samples on this
defended tape. A new capture matches all 37 Prince masks at updates
370–406. Twenty-nine of those crops have other RGB differences.

The following continuation after update 406 extends the exact
Prince comparison to 522, for 399 consecutive samples from
124 onward. Both Princes finish at X 406, Y 226, pose 154 and
3/4. The Windows Birdhead at X 511 is dead. Three Macintosh
Birdheads have 2 HP each, at X 614, 602 and 495. A new tape then
sheathes, turns left and tries to climb. Windows falls into room
16 and lands with 2/4. On Macintosh the Birdhead hits at 536,
X 399, and the subsequent fall into room 16 kills the Prince at 551.

The longer capture has 120 matching Prince body masks out of 123
at 400–522. The three differences at 446–448 affect 3, 2 and 13
body pixels while the right Birdhead's pose differs. The larger
comparisons at 504 and 522 also pick up similarly coloured pixels
outside the Prince's opaque shape, where the guards differ.

```powershell
@(0) + (@(32,0,0) * 13) + @(32,0,4,4,0,0) +
    (@(32,0,0) * 16) + @(32,0,4,4,0,0) + (@(32,0,0) * 5) + @(32)
```

After 522, the alternate `2*11 4*2 2*3 8*8 0*31` moves up to
X 425 on Macintosh before a parry and retreat. The Prince then
falls from the ledge and dies on impact in room 16 at update 548.
Windows stays up longer and dies at 577 during the fall. The
earlier shared crawl leaves room 9 via a surviving landing in
room 16. Extending that route needs a descent timed to catch the
intermediate footing before the Birdhead's hit.

A separate route returns to the lower crawl and avoids that fight.
Keep the 202-update wall recovery above, append `9*84 0*22`, and
resume the full native level-13 tape from its update 285. Replace
the three `21` samples at 1060–1062 on the combined tape with `5`
(Left+Up). Both run this tape from 4/4. The Prince survives the
descent through room 16, passes through rooms 6, 18 and 17, presses
the remote opener 10:10 and reaches the hanging position below
gate 19:11. The native and Windows actor, life, sequence, view and
checkpoint agree at 1078–1398 and 1402–1562. This includes the
closing gate approach through X 121, Y 346 and pose 91.

At update 1563 the original gate foreground is 51. It starts
SEQS 10, climbs and enters room 32 to take checkpoint 1. The
earlier Windows gate was already at 47, below the same climb
threshold of 48, and started SEQS 73. The extended trace shows
where one update was lost. The Prince leaves opener 10:10 on
the same update in both games. A Birdhead generated in room 11
crosses the plate offscreen in the following room's projection.
Its first and last presses are 1470 and 1476 in the original,
compared with 1469 and 1475 on the earlier port. Its poses and X
agree after allowing for the one-update offset.

CheckOppGenPts `2:6252` and `6:3a22–3a2a` use the stored row and
supporting column before the Prince moves. Windows now uses that
sample for the stationary generation point in level 13 room 11.
The actor and gate agree for both presses and the climb request.
Both start SEQS 10 at gate phase 51. All 19 visible Prince masks
match at 1550–1568. The wider crops differ in RGB.

At 1569 both show pose 141 at X 98, Y 226. The native gate test
sees two solid collision samples at column 1 and selects SEQS 50.
Windows formerly continued SEQS 10 and took the checkpoint at
1623, X 502. Admitting the gate response alone made the wall
sweep apply a second bump on update 1570. The admitted passage
now carries through the first crouch poses. At pose 109 the
original subtracts seven pixels using the collision right edge
X 120 (`4:5d56–5d6a`, `4:6202–62a6`). The drawing rectangle's
right edge is X 119. Windows now uses the collision edge for
this shove, reaching X 75 without moving the gate or adding
another bump. On update 1583 the held Shift+Up waits for pose
15 after SEQS 49, then starts the jump on 1584.

The peaceful route used by the Flame acquisition regression also
crosses this gate. It recovers at X 68 instead of X 110 and starts
the room-32 crossing directly. The old extra cautious step left
the Prince short of his footing at the room-13 jump. With the new
start he reaches the altar, wakes the Birdhead with three steps
and completes the existing Flame route.

With these changes, the two runs agree at all 273 actor samples
from 1402–1674, including checkpoint 1 on 1614, X 481, pose 49.
Windows dies in the subsequent fight on 1675 and Macintosh has
1/4 at 1699. With the old quarter-phase drawing, the 26 aligned
gate captures at 1550–1575 matched 19 visible body masks. The
seven differences were at 1569–1575, near the gate at X 102–107.
The opaque body test found 5, 25, 14, 5, 10, 5 and 3 pixels
affected, respectively. All seven gate foreground bytes are three
past a multiple of four. `DrawTempGateMovable 10:09d8–09f0`
halves that byte and clamps the displacement at 92 pixels. The
old drawing omitted one pixel of travel at those positions.

Both room drawing and actor repaints now use the native pixel
displacement for the Temple stone. Floor repaints also preserve
the exported dirty clip where it is tighter than the gate's own
row limit. All 26 visible body masks match in a new Windows run
of the same inputs. Twenty-four body rectangles are pixel-identical
in RGB. The other two differ by 7 and 9 pixels outside the body
at 1568 and 1569. Wider scenery crops still differ. The accompanying
command probe compares ten positions for each of the eight
applicable own-room gate repaints in the current export and finds
zero differences. It supplies drawing endpoints and clip traversal.

On a counter tape after 1669, Windows clears three Birdheads
and stays in room 32, X 382 with 1/4. The original shows pose
150 instead of 161 on 1674 after Ctrl, at the same X 442 and
SEQS 62. The front Windows Birdhead advances at 1660, six
updates earlier than its Macintosh counterpart. The original
uses the same advance threshold of 100 at `4:11f6`. Its six
draws from 1660 to 1665 exceed the threshold, and the draw of
62 at 1666 succeeds. A second Birdhead also spawns one update
earlier in Windows, at 1636. On 1674 the
Windows Birdhead is parried at X 403 in pose 167. The native
Birdhead is at X 356 in pose 171. The guard states already
differ when the Prince uses Ctrl. At 4/4 entry life the original
Prince dies at X 449 by 1958. Repeating the same inputs from
12/12 gives the same first pose difference at 1674, now with
9/12 in both games. At 1988 Windows stands at X 382 with 9/12.
The original is still armed at X 466 with 6/12 and has two
opponents to the west. A common continuation needs the two
remaining guards or a safe passage around them.

At update 1634 the first runner is at X 86 in pose 197. Its
stored foot column is still 0. `IsTimeToGenOpp 6:3f68–3f70`
reads that column from the active actor and keeps the entry blocked.
Windows previously used its anchor column 1 and started the repeat
countdown that update. Using the working foot for ordinary Temple
combat keeps the countdown at 2, then produces 1, 0 and the spawn
on 1637. Both now show the second runner at X −74 in pose 190 on
1640. The independent random advance of the first guard still
differs at 1660 on the same tape.

To repeat the 319 counter samples, keep the gate tape through
1669 and append the following masks:

```powershell
$stepAndStrike = @(1,0,32,0)
@(1,0,32,4,32,0,32,0,1,0,32,4,1,0,32,0,1,0,32,0,
  1,4,32,0,32,0,32,0,1,0,32,0,1,0,32,0,1,0,32,0,
  32,4,32,0,1,0,32,0,1,0,4,0,32,0,32,0,1,0,32,0,
  1,0,32,0,4,0,32,0,32,0,32,0) + ($stepAndStrike * 12) +
  @(1,0,32,4) + ($stepAndStrike * 24) + @(1,4,32,0) +
  ($stepAndStrike * 11) + @(1,0) + (@(8) * 7) + (@(0) * 42)
```

A second common defense clears room 32 in both games. Start from
12/12 and keep the gate tape through 1649. Both games show 9/12
when this fight starts. At 1665 the Windows Prince is parried at
X 401 in pose 167, SEQS 69. The original shows X 408, pose 153,
SEQS 75, with the same Ctrl sample. All 13 visible Prince masks
from 1650–1662 agree. Other pixels differ in all 13 crops. At
1920 each game has defeated three Birdheads and shows pose 171,
SEQS 75, Y 226 with checkpoint 1. Windows is at X 111 with 8/12.
Macintosh is at X 102 with 9/12. This tape reaches the same victory
through the following 271 inputs:

```text
0*2 1*1 0*3 1*1 0*3 1*1 0*2 32*1 0*1 32*1 4*1 32*1 0*1 32*1 0*2 1*1 0*2 32*1
4*3 0*1 1*1 0*2 4*2 32*1 0*2 1*1 0*3 1*1 0*3 32*1 0*1 32*1 4*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 1*1 0*3 32*1 0*1 32*1 0*1 1*1 0*3 1*1 0*3 1*1 0*3 1*1
32*1 0*1 4*2 32*1 0*1 32*1 0*1 32*1 0*1 32*1 1*1 0*2 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*2 1*1 0*1 4*3 32*1 0*1 32*1 4*3 0*1 1*1 0*3 32*1 4*3 1*1 0*3 1*1
0*2 32*1 4*3 0*1 1*1 0*3 1*1 0*1 32*1 0*1 4*2 32*1 0*1 32*1 0*3 1*1 0*3 32*1
0*1 32*1 0*1 1*1 0*3 1*1 0*2 32*1 0*1 32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1
32*1 4*3 32*1 1*1 0*3 1*1 0*1 32*1 0*1 32*1 4*1 0*2 1*1 0*3 1*1 0*2 32*1 0*1
32*1 0*2 1*1 0*3 1*1 0*2 32*1 0*1 32*1 0*2 1*1 0*3 1*1 0*2 32*1 0*1 32*1 0*2
1*1 0*3 1*1 0*1 32*1 0*1 32*1 0*1 32*1 0*30
```

Continue with the 1,134 samples below after 1920. The games hold
near the east wall in room 2 until the west reinforcement point
is spent and all nearby Birdheads are down. The Prince then runs
left with 7/12 at X 479 on Macintosh and 8/12 at X 447 on Windows.
The first trial jumped from X 377 and X 345. The original dropped
below the platform and died in the gap. This tape keeps Left for
two more updates, then adds Up when both actors have reached the
jump area. They enter pose 34 in SEQS 4 together at X 326 on 2372.
All 88 samples through 2459 agree in position, pose, view,
sequence, form and checkpoint. The inherited life difference
continues into the altar room.

Both Princes fall to the altar Birdhead, on 2499 in the original
and 2517 on Windows. The original death method is 10. The shared
idle input lets the altar restore 12/12 in Flame mode on 2651 on
Windows and 2736 in the original. These are elapsed gameplay
updates in the two capture setups. The Windows recorder uses
`audio=None` and reaches the death prompt and spawns the scripted
Shadow on 2530. The original shows the death message on 2615 and
spawns the Shadow on 2616. From spawn to recovery takes 121 updates
in the recorder and 120 in the original. Native death admission checks
effect and music completion at `4:3c60–3c9a` and `2:6838–685e`.
The prompt delay in audible Windows play needs synchronized audio.
Both resume pose 15, SEQS 231 with checkpoint 1 before movement
continues. Their five-pixel difference at recovery disappears on
the return to room 13. From 2872–2974 the actor records agree
including life. The two actors are 44 pixels apart while braking
before the stairs. At 3032 both snap to X 111 in pose 217, SEQS 70.
All 23 samples from there through the exit agree including life
and checkpoint. Both request level 14 on 3054 in room 32 at
X 168, Y 184, pose 0, with 12/12 and checkpoint 1. This full
tape was captured from the running original with shared inputs,
then independently replayed from entry on Windows and in a new
static System 7 boot. The two Macintosh runs agree on 3,049 of
3,056 samples including entry. Seven differ during the altar
recovery at 2735–2741. The exit and all preceding inputs repeat.

The second Macintosh run also captures the render at the late
jump, altar approach and stairs. All 27 visible Prince masks
at 2372–2398 agree, including the jump and room cut. Sixteen
wider RGB crops are identical. In the 24 altar approach samples
at 2436–2459, 22 visible masks agree. At 2456 and 2459 the
Birdhead's X and life agree, and its pose differs. The Prince's
body shows 2 and 24 different mask pixels at those overlaps.
Nineteen wider crops are identical. The Flame stair run matches
all 12 visible masks from 3032–3043. The Prince is hidden for
the remaining 11 updates through the exit. Nine Prince sprite
rectangles are pixel-identical and two wider crops are identical.

```text
8*1 1*28 0*12 32*1 0*21 4*2 32*1 0*1 32*1 0*2 4*3 0*13 4*2 32*1 0*1 32*1 0*2 4*3 0*6
4*2 0*9 32*1 0*1 32*1 4*1 0*7 32*1 0*1 32*1 0*12 32*1 0*1 32*1 0*13 32*1 0*1 32*1
0*20 4*2 32*1 0*13 32*1 0*1 32*1 0*27 32*1 0*1 32*1 0*11 32*1 0*1 32*1 0*25 4*2 32*1
0*13 32*1 0*1 32*1 0*22 32*1 0*1 32*1 0*11 32*1 0*1 32*1 0*9 8*1 1*117 5*3 1*62
0*306 17*3 0*16 2*14 6*3 2*14 0*12 2*23 22*3 18*12 20*18 0*12 2*87 22*3 18*14 16*4
20*24 0*4 2*14 0*9 4*1 0*22
```

A second live trace samples the close guard's direct EnGarde branch
at `4:0a82`–`4:0ac2`. It keeps working column 8 when the Birdhead
is in pose 171 at X 426 and checks the floor in cell 7. The
Windows anchor is column 7, so it checks the gap in cell 6.
The original branch did not reload the anchor at `6:2c90`. Windows
uses the supporting column for the front and back checks in this
direct close-spacing branch. Other guard decisions still use the
existing anchor rule. The regression uses the original room and
FRAM record, and checks X 423, pose 164 and selected SEQS 86.
The previous result was X 426, pose 160 and SEQS 57. Applying the
floor check with previewed combat order aligns both Birdheads'
positions, poses, facings, health and selected sequences through
370–406. All 37 Prince masks then agree. The combat order remains
experimental.

The floor check by itself changes the end of the Windows level-12
room-6 duel from X 254 to X 280. One cautious nudge after the run
past the west blade takes the Prince from X 83 to X 51 for the
existing descent into room 17. The adjusted Windows route still
reaches the stairs.

### The level-12 northern gate

System 7 and Windows both replay the opening through the room-9 Birdhead
and the northern gate preparation. The 1,585-update System 7 capture
crosses from room 5 to room 2. At 1545, the three upper gates in room 5
read 255, 204, 255 in both games. When the run stops, update 1560 again
shows pose 7 on Macintosh and pose 53 on Windows. The camera cuts to
room 2 one update later on Macintosh. Both reach the same X on the
subsequent turn. An additional live trace with the checkpoint pointer
enabled shows capture of checkpoint 2 on Windows update 1562 and
Macintosh update 1565.

An earlier headless FrameAdv run of the same input reported gate 2:9
closed and a bump at X 44 instead. The live System 7 run passes the gate.
The headless result is a reproducer for a harness difference and does
not justify changing the port's gate admission.

### The level-12 wall impact from room 1 to room 3

The original Windows tape reached the stairs on Windows and hit a fatal
fall on Macintosh at update 2248. In System 7 both players first reach
room 1, row 0, pose 40 at X 497, Y 100 on update 2155. The landing on
the next update explains the later difference in the run-up.

| Update | System 7 | Windows before the correction |
| --- | --- | --- |
| 2155 | Room 1, X 497, pose 40 | Room 1, X 497, pose 40 |
| 2156 | Room 3, X 6, pose 102 | Room 1, X 509, pose 102 |
| 2157 | Room 3, X 0, pose 107 | Room 1, X 503, pose 107 |
| 2158 | Room 3, X 4, pose 108 | Room 1, X 507, pose 108 |
| 2159 | Room 3, X −6, pose 50 | Room 1, X 514, pose 109 |

Original `2:6376` samples pose 41 at X 527. At `2:639e`, Collide has
selected SEQS 46 and the first pose is 102 at X 516, Y 99. At
`6:4918`, the original shape rectangle still has the exclusive right
edge X 527, which clears the room threshold X 525. `6:4c0e` returns the
right cut and rebases X 516 by 510. Windows had the same initial
collision and response X, but its secondary wall safeguard moved the
wider response to X 509 and CutChar received the displaced pre-impact
rectangle whose exclusive right edge was X 521.

For an unarmed human running-jump impact in the Temple, Windows now uses
the pre-impact rectangle for the horizontal cut and uses the original
response X if the linked cut succeeds. The existing extra wall correction
still applies when the cut does not happen. The port now matches the five
actor positions and poses in the table. At the end of the move the Prince
has returned to room 1 at X 501. One cautious Right step crosses at X 29
before the long jump and the Windows replay completes again. The Windows
route can still fight the flaming sword or pass it while it rises.

The seven captured frames 2153–2159 have identical visible Kid masks
in the two contact crops. These masks use the opaque colors of the
displayed Kid shape and include 1,285, 1,551, 1,521, 75, 8, 67, and
8 visible pixels, respectively. All RGB pixels in the crops agree from
2154 onward. The first crop has 1,015 differing scenery pixels on 2153.
The original redraw on 2156 includes front rectangle
`(left=0, top=5, right=29, bottom=91)` for piece 76 over the entry edge.

### The level-12 closing gate at room 3 cell 18

The corrected Windows tape now reaches room 3 in both games and
continues after the bump. Macintosh is one update behind during the
cautious step and has returned to pose 15 just as Windows begins
running. Both start the run from X 29. At the jump, the original is
still at X 149 while Windows has reached X 169 and a different running
pose. The original falls to room 19 and dies at update 2255. The next
replay added four idle ticks after the cautious step. Both reach the
middle shelf at X 473. On updates 2260–2262, the original gate at 3:18
closes through phases 172, 92 and 0. Windows has phases 171, 91 and 0
on the same updates. The original selects SEQS 50 with pose 117 still
shown and backs off from the shutter. Windows continues east through
its gate-passage history. This case needs a separate CheckGateForKid
comparison. The existing safeguard against a false front bump from a
gate the Prince has already passed stays in place.

The follow-up observer now records real CheckGateForKid banks. At
update 2261, room 3 column 8 has current and prior overlap words
both `00ff` with gate foreground `005c`. `4:616e` reports a block.
`4:619c` returns clearance 10, so `4:61b2` backs the Prince from
X 473 to X 458 and leaves SEQS 50 ready to animate. The next update
returns overlap `00f0` with `0000` foreground and no second
response. Windows now reproduces the soft response during an ordinary
landing with the horizontal anchor still under the active gate. It keeps
the port's admitted passage protection after the anchor has crossed and
the ordinary collision response for a true first crossing.

The Windows route waits four ticks after the cautious step, then holds
Down and Right through the landing to reach X 496 before standing.
It collects checkpoint 1 and exits through room 7 with 2/12. On the
same tape System 7 reaches the shelf at 11/12 but the gate closes
while the recovery pose still overlaps it. At update 2261 the original
responds with SEQS 50 after pose 114 at X 501 and moves to X 479.
The next update ejects it again after the gate reaches phase zero.
This landing has already cleared the gate's anchor and is covered
by the port's retained passage protection. The one-point phase
difference remains documented.

A second tape holds Right and Down for 20 updates during the
landing. Both versions make it through the shutter and capture
checkpoint 1. Macintosh stands in room 11 at X 18 on update 2278,
and Windows stands at X 32 on update 2280. The existing sword
approach starts the jump too far east from those positions. Both
reach X 124 and pose 102 on update 2290, then miss the upper
platform in room 7 and die at update 2301. In Windows, lowering back
towards room 3 and taking one cautious step left gives enough space
for the running jump; this version reaches the stairs at 4570
with 2/12. The System 7 prefix repeats the same repositioning. Both
stand at X 488 facing left before the jump, then first land on room
7's upper ledge at update 2383, X 331, with pose 108 and 10/12.
On the idle control both show the sword's attack consequences and
end at update 2528 on the lower floor, at X 280 with 5/12. With the
full duel tape both actors match from update 2345 through 2433.
Windows takes the first wound at 2434. At 2447 the same Up parries
in Windows while Macintosh takes another hit. The original reaches
the lower passage of room 7 alive with 2/12. The stairs at 7:23
is still closed on the last input, at update 4570. Matching the
flaming sword exchange and the exit-plate approach remains needed.

Removing three idle updates (2215–2217) before the room-3 running
jump still gets both games past the shutter. Both press the closer
at 2258, so the earlier jump does not remove the contact. All eight
Kid masks from 2251–2258 agree, six with identical crop RGB.
At 2258 the pose remains aligned while Macintosh selects SEQS 50.
The next update places Windows at X 512 and Macintosh at X 508.
This comparison retains the admitted passage safeguard.

Removing four idle updates (2214–2217) revealed another control
boundary. At 2213 both are X 29 with pose 132, SEQS 40. Macintosh
shows idle pose 15 at 2214 and starts the run at 2215. Windows
formerly started the run at 2214. With the idle restored, both
miss the shelf in this shorter run-up. The first later difference
is a ten-pixel shift at 2247 during the fall. The fourth skipped
update is therefore a control regression case rather than a viable
route through the gate.

An adaptive System 7 duel instead parries on its own observed
wind-up frames and defeats the sword at update 2530 with 7/12.
From there, the remaining Windows inputs reach the upper ledge in
room 14 and align again through the lower crawl. The next fight
differs near the blade, which kills the original Prince at update
2997. That run supplies a live approach for a separate comparison
of the room-14 fight.

### The level-12 crawl in room 14

After the adaptive Macintosh sword duel, Windows updates 3002–3022
pair with Macintosh updates 2850–2870. The keys, room, row, position,
pose, facing, health and checkpoint match on all 21 updates. The
lower scythe tiles 14:26 and 14:27 also match on every update, cycling
from phase 7 through 19 and from 0 back through 7. All 21 visible
Kid masks match. At Windows 3018 and Macintosh 2866 both masks show
1,079 pixels in the same position, with 3,000 RGB differences in
the wider crop. The Birdhead fight after this crawl still diverges.
In one trial the Prince crouched safely at X 336 until the observer
stopped. Pressing Up to rise there in the next trial led to the
blade cut at X 374 on Macintosh update 2885. A further trial held
Left+Down from update 2871. A Birdhead strike reduces the Prince
to 5/12 at X 304 on update 2878. The next update brings the cut
at X 308 with death method 5. Waiting until scythe phase 14 before
starting the crawl avoids that cut. The Birdhead still hits the
Prince at X 304 and continues attacking until his health reaches
zero at update 2957, X 275, in SEQS 85. Starting the duel earlier
at X 400 also leaves the Prince in the blade's range. The original
dies at X 408 on update 2846. A Right+Down retreat reaches X 451
before the duel, but the scythe still kills the Prince at X 472
on update 2874. Extending the retreat to X 522 takes him into
room 22 at 2864, still with 6/12, and leaves the room-14 duel
unfinished. Requesting the rise at X 483 also finishes the
crawl into room 22. The Birdhead follows, but settles offscreen
to the west. That approach needs a controlled re-entry into
room 14 or a fight inside room 22 before replaying the return.

In a live re-entry trial, hold Down for 25 updates after crossing
into room 22, then crawl west. The Prince returns to room 14 on
update 2893 at X 483, with 6/12. Keeping Left+Down reaches X 336
at 2940 with both blade tiles in phase 4. The Birdhead begins
its attack at 2948, hits at 2950 and kills the Prince at 3022,
X 258. In a separate replay, switching to Up at X 336 on update
2940 starts the rise (SEQS 124) at 2945. Its forward motion puts
the Prince at X 355 on update 2952, where the scythe reaches phase
16 and cuts him (method 5, pose 267). Holding crouch there instead
lets the Birdhead hit him at 2950 and the same phase cuts him
at X 334. Waiting eight more updates in room 22 shifts the
entire contact by eight updates without changing the blade phase.
Waiting in a crouch from the first east-side sample at X 411
changes the blade phase at the rise. Seven Down samples still
lead to a phase-16 cut at X 364 on 2952. Fifteen Down samples get
past phase 16 while crouched, but the rise retriggers the blade
and it cuts at phase 2 on 2961, X 355. The next comparison needs
a rise farther west or a fight moved clear of the blade's range.

Rising in room 22 and re-entering upright reaches room 14 at 2877
and draws both swords by 2890, with the Prince still at 6/12. Holding
Left fails to start the armed steps at X 477. Left pulses every four
updates move west, but phase 2 of the blade cuts at X 425 on 2899.

The successful crossing so far follows the player's video more
closely. After the first lower-floor return from room 22, hold
Left+Down continuously through the blade. This gets past it before
the Birdhead closes from the left. Release at X 264 (update 2848),
rise, and use the recorded Left, Ctrl and Up duel. The Birdhead is
defeated at 3058, X 148, with 2/12. The replay then reaches room 16
but jumps over the opener 16:23, depresses the closer 16:21 and
stops short of the west gate. A follow-up walks onto the opener
first and times the jump past the closer while the gate is open.

Windows reaches the matched lower room-14 entry using its keyboard
route. Its update 2924 pairs with Macintosh 2776 at X 501, Y 346,
pose 49, 6/12 and checkpoint 1. Splicing the identical Macintosh
samples there gives 83 consecutive matches through Windows 3006
and Macintosh 2858. All 83 visible Kid masks agree, and both
scythe tiles agree on every phase. With the next Left, Macintosh
is at X 281 in ready pose 170 (SEQS 55) while Windows has started
the armed step, X 282 (SEQS 56, pose 163). The Windows replay
ends at X 219 with 0/12. The Macintosh reaches X 197 with 2/12
at the corresponding sample, and then wins the duel.

The next live Macintosh replay walks onto plate 16:23 at update
3636, X 193. It waits at X 134 for the gate to reach phase 237,
then jumps over closer 16:21 and enters room 6 alive at update
3695, X 477, Y 346, with 2/12. Holding Left+Down through the
east blade loses the subsequent Birdhead encounter at update
3763, X 308, method 10. An earlier rise at X 315 instead
ends at update 3760, X 351, pose 267 and method 5 when the
scythe intersects the standing animation. A replay with earlier defense tests that crossing. Request Up when
the Birdhead shows poses 151–154 within 94 pixels, and request Ctrl
every fifth update in the ready range. This defeats the room-14
Birdhead at update 3059, X 225, with 5/12. The west opener is
pressed at 3641, X 220, and the jump begins at 3687, X 162, on
gate phase 237. On the lower floor of room 6, hold Left+Down until
X 292. The Prince has 4/12 there at update 3784 and defeats the
second Birdhead at 3906 with 3/12. The rest of the replay clears
the west blade, enters room 17 and drinks the small flask. The
copied climb approach starts too far east at X 363. Repeated
vertical jumps miss the shelf and the later input turns the Prince
back into room 6, where the scythe kills him at update 4299.
In the next live replay, run west to X 298 and let the Prince
stop before starting the opening climb. The shaft route reaches
room 10 at update 4291, X 342, with 4/12. The returning Prince
crosses the upper floor of room 8 and lands at X 394 with 3/12.
Gate 8:29 is already down to phase 183 after that hard landing
and reaches 0 as he approaches. At 4590 the room briefly changes
to 19 at X −12. The closed gate pushes him back to room 8. The
earlier 8:26 link was already gone after the first slab fall.
Its foreground changes from `006d` to `0000` at update 237
on the initial visit. The upper opener 8:4 provides the timed
return passage. A bounded original replay supplies rubble at
8:26, the open exit at 7:23 and the room-9 standing stance
at X 344. Sustained Right through room 8 presses 8:4 during
the run and reaches room 19 with its gate still at phase 215.
Release Right at X 170 in room 7, settle to X 203 and press
Up. The replay requests level 13 with 3/12. The live run confirms rubble
kind 14 at 8:26 on the return. From room 9, X 342 at update 4394,
hold Right through room 8 and the shaft landing without stopping or
jumping again. This presses 8:4 early in the run and costs one life
on the landing. The Prince reaches X 171 on the bottom floor of
room 7 at 4559. Release Right, settle at X 243 and press Up at
4572. The original requests level 13 at 4594 in room 7, X 219,
Y 304, pose 0, SEQS 70, with 3/12 and checkpoint 1. This was a live
System 7 replay from the level entry with 12/12 and no actor edits.

Windows reaches room 7 with 2/12, checkpoint 1 and pose 15 at X 203
when Right is released at the first lower-floor sample at or beyond
X 163 on its own route. The same 23 Macintosh samples starting with
Up agree in room, position, facing, pose, sequence, form, capacity
and checkpoint through the level-13 request. All 12 visible Kid
masks from 4572–4583 agree in the crop `(110, 245, 268, 359)`.
Updates 4584–4594 have no Kid shape. Ten visible samples still
have other RGB changes in the crop. The earlier stretch from room 9
is not aligned: Windows naturally arrives at X 344 with 3/12.
Supplying the Macintosh X and life there still starts a run at
the first held Right, where the original starts SEQS 3 in pose 16.

The same live capture records the control bank behind the first
room-14 fight divergence. DoEngarde `6:1e80` clears the four
directions and `6:1e84` writes 1 to Forward from the clear
routine's return value. The next held Left keeps Forward at 1
at GenCtrl `6:0560` and OnAlert `6:24bc` through the interval
from the sword draw to pose 171. The Windows draw path now preserves
that directional word on draw, through the draw update and through
Ctrl release. The regression stands at X 303 in room 14 and feeds
the recorded Ctrl then Left input through the ordinary key handlers.
It stays in SEQS 55 at X 281 on update 2865. Previously it advanced
to X 263 and selected SEQS 56. In the paired preview from the room
approach, all 90 Prince samples through Windows 3013 and Macintosh
2865 and all ten checked masks at Windows 3004–3013 agree. At the
next sample Windows takes a Birdhead strike while the Macintosh
Prince still holds pose 171. Guard scheduling remains open.

A clean guest replay of the captured 4,595 inputs reproduces all
4,596 reported samples, including entry and the request to level 13.
GenCtrl `6:11e4` brakes on pose 7, one update after
the wrap from pose 14, in the ordinary run and the linked run after
a jump. In room 8 the failed vertical jump displays pose 15 before
either a held Shift+Up request or a reverse arrow starts the next
sequence. At 454, a released Shift+Left chord previously selected
pose 1 at X 464 before Left released. The original remains in pose
15 at X 467. Both jump from X 463 on the next sample.
All 176 visible Kid masks agree in the opening capture at updates
26–201, covering the run stops in room 19 and vertical jump and
turn in room 8. Fifty-five crops have other RGB differences.

Deferring Shift release dispatch until the sample preserves both
stationary poses at 454 and 624. The second follows the short
cautious step in room 5 (SEQS 29). A sword request at 659 and a
Shift+Up at 1237 also wait until the wall stop displays idle.

The longer replay reaches the room-2 checkpoint with an
equivalent actor. On update 1563 both are X 485, pose 55, just after
the camera cut. Windows previously captured slot 2 immediately. The original
calls SaveRebirthPt at `2:6288`, before the cut at `2:6294`, and
checks the room left on that update. It captures slot 2 at 1565,
X 479, pose 49. Windows now checks the room left at that cut and
matches both the capture and the two preceding updates. On another
braking pose at 2102, the host now collects Forward and Up as one
request, starting SEQS 3 in pose 16 on 2103.
All 20 checkpoint crops at updates 1551–1570, including the cut and
the later capture, match in both the Kid mask and the full crop RGB.
At 2121 both display idle pose 15 after the forward jump (pose 33,
SEQS 3), then start the buffered run at 2122. The Windows route
harness lets that direction dispatch before declaring the Prince idle.

At 2179, after a vertical jump in room 1, the original CheckCollide1
at `2:639a` selects SEQS 47 at X 485, pose 50. The pre-impact
exclusive right edge still exceeds the cut threshold. CutChar at
`6:4918` shows room 3 with X −25, then `2:60e4` sets the cut
delay to two. The next two updates retain room 3 (poses 51 and 52)
before the reverse cut at 2182 (idle at X 485 in room 1).
Windows now uses the pre-impact edges for this cut and honours the
delay during the bump. All 14 actor samples and 14 visible-mask
comparisons from 2174 to 2187 agree. The Prince is fully hidden at
2179–2181. Ten wider crops have other RGB differences.

The paired entry now agrees through 2260. At 2261 the actor is
still at the same position and pose, with SEQS 79 selected on
Windows and SEQS 50 on Macintosh. This is the preserved gate
passage safeguard, which uses the cleared anchor at room 3 cell 18.
Position and pose differ on the following update.
On the current Windows build, the original tape reaches slot 1 and
survives all 4,595 inputs. Different sword hits send the Windows
Prince west through room 19 and into room 8. He ends at X 485 with
3/12 where the original takes the stairs from room 7 with 3/12.
The separate Windows route reaches the stairs. After the gate,
90 actor samples agree again at 2345–2434.
The dormant sword now checks for the Prince before he moves, as the
original does at `2:6242–624a`. Both games show the resting sword in
pose 213 at 2414 and wake it in pose 215 at 2415. The regression
starts one pose earlier in SEQS 20 and requires that exact transition.
The fight still differs at 2435, where the Windows sword reaches its
first contact three updates earlier on the ordinary harness seed.
In the live original, the check at `4:15dc` on update 2415 reads the
Prince's preceding pose 117 while the sword is in pose 213. The sword attempts a
strike with `Rnd(255)` at `4:137a` after the rise. At 2429 its
first ready pose 171 rolls 196 against a threshold of 60. At 2432
the roll of 38 selects SEQS 109. The guest also logs a candle draw
at `10:12c2` before the strike decision on each of those updates,
consuming the same random stream. The Windows candle animation has
its own random draws.

A diagnostic Windows replay uses the pre-movement wake and supplies
the original random words only at the sword's strike and hovering
draws (`4:137a`, `4:1d42`). The Prince's first two wounds now
land at 2438 and 2449 with matching X and poses. The sword's X and
pose agree across both strikes, with differences still present in
Y on some hovering frames. The supplied words isolate the effect of
random order and do not establish parity for the ordinary RNG path
or the rest of the duel.

A second diagnostic starts with the native random seed at update 2410
and lets candles and combat use that shared stream. The original advances
the sword's flicker counter in SetupSword at `2:651a`, again at
`2:65e6`, and for drawing at `3:0ef8`. At 2429 these calls change
piece 4 to pieces 20, 21 and 22 in order. SetupOpponent then displays
22 without a bob draw. The port's single flicker advance had displayed
piece 19 at that point and consumed an extra random draw.

Windows now samples the sword at both actor poses and at presentation
after contacts. The diagnostic with these SetupSword calls and the candle before
combat matches all 44 actor samples, 44 visible Prince masks and 44
visible sword masks at 2410–2453. The full sword crops also match.
The wider Prince crops differ in RGB on two updates. Extending shared
candle draws across the Temple in a separate trial changes combat in
levels 11–13 and breaks their existing Windows key tapes. The full
route comparison still needs to account for those draw counts.

The diagnostic continues through all six parries and the sword falls
on update 2528. A later landing in room 22 reaches X 82, pose 119,
SEQS 20 on update 2759. The original shows idle on 2760 with Left
held and turns on 2761. Windows now waits for idle on that transition.
The locally seeded replay matches 459 consecutive Prince samples
from 2410 to 2868. At 2869 the room-14 Birdhead hits on Windows while
Macintosh stays in pose 171. The diagnostic Windows run dies at 3002.

The live draw trace identifies an extra `Rnd(5)` at `5:2054–205e`
when the view cuts from room 7 to 12 at update 2568. The ordinary
candle update at `10:12c2–12c6` has already consumed its own draw.
Adding the cut's extra draw after the Windows update in the locally
seeded diagnostic matches the native generator through 2581, with
the next difference at 2582 while still in room 12. Both room-14
Birdheads have alert 3 at the same X 190, pose 158, SEQS 90 on 2857.
The first advance is 2858 on Windows and 2867 on Macintosh. One cut
draw alone does not align the fight. The remaining candle admissions
and the room-14 advance choice still require comparison.

A Windows-only alternative uses `swordpass` in place of `swordduel`,
omits the following `down`, and holds Right for 12 updates in place
of `runR20`. It reaches room 12 at X 83 with 10/12. The rest of the
Windows tape reaches the level-12 stairs at update 4269 with 4/12
and checkpoint 1. Its sword exchange starts later in the enemy's
rise than the shared tape. Grafting its sampled inputs at the
shared recovery in room 7 at updates 2418–2421 lets Windows pass
the sword at first, but the wrong guard timing leaves it armed
again on the room-12 cut. In a retimed trial, Up on 2464 parries at
2465 and Down sheathes at 2469. The next lunge still hits as the
Prince runs off the east edge, leaving him in room 12 with 9/12.
The recorded continuation then dies. The shared approach needs a
safe release from this second sword attack before the room-12 jump.

A separate paired tape defeats the sword before crossing. Keep the
archived Macintosh inputs through 2417 and append these 153 samples:

```text
32*1 0*14 4*1 0*2 4*1 0*19 4*1 0*1 4*2 0*1 4*1 0*9 4*1 0*1 4*2 0*1 4*1 0*13
4*1 0*1 4*1 0*6 4*1 0*1 4*1 0*5 4*1 0*1 4*1 0*6 4*1 0*1 4*1 0*5 4*1 0*1 4*1
0*8 4*1 0*1 4*1 0*2 4*2 0*7 4*1 0*21
```

During discovery both games exposed their previous samples and
accepted the same next key mask. This let one Up press cover each
game's own wind-up. The captured keys replay independently on Windows.
All 13 visible Prince masks match in the 2418–2430 crops. Ten crops
match exactly in RGB and the last three include different sword pixels.
Forty of the 153 full actor samples match. At 2434 the Windows Prince
turns left in pose 177 at X 372 while the original still faces right
in pose 150 at X 369. Both defeat the sword and finish at X 529, Y 106,
facing left in pose 171 with 10/12 and checkpoint 1. Windows retains
SEQS 57 and Macintosh retains SEQS 62. The next cut brings the resting
sword into room 12 and wakes it at the west edge in both games.

Continuing with `2*1 0*4 2*1 0*32` to back across the seam
keeps the sword drawn. At 2578 Windows draws room 12 at X 51
and Macintosh draws room 7 at X 561. Both show pose 158,
SEQS 57, at the same world location. The one-update offset uses
the port's documented completed-retreat allowance for held Backward.
The original cuts on pose 170 at 2579. All 12 aligned body masks
from 2571–2583 agree. The twelve wider crops have other RGB
differences. On an Up-only defense after the second wake, both
reach the east edge of the platform with 10/12. Their repeated
retreats carry them into the same fatal fall to room 22. At
2712 both show X 203, Y 346, pose 185 and 0/12. A counter after
a parry cancels this retreat. The separate Windows trial uses
Ctrl at pose 161 and clears the second sword with 10/12 while
remaining on the platform.

A paired trial also counterattacks at pose 161. Both defeat the
awakened sword before the gap. At 2808 both are on the top platform
in room 12, Y 106, facing left in pose 171, SEQS 66, with checkpoint
1. The original stands at X 60 with 8/12 and Windows at X 91 with
5/12. To repeat the trial, use the shared first duel through 2570
and append these 238 samples.

```text
2*1 0*4 2*1 0*32 4*1 0*1 32*1 0*9 4*1 0*1 32*1 0*2 4*2 0*17 4*1 0*1 32*1 0*6
4*2 0*1 32*1 0*6 4*2 0*1 32*1 4*2 0*1 2*1 0*4 4*2 0*12 4*1 0*1 32*1 0*5 4*2
0*15 4*1 0*1 32*1 0*7 4*1 0*1 32*1 4*2 0*6 4*1 0*1 32*1 4*2 0*19 4*1 0*1
32*1 4*2 0*12 4*1 0*1 32*1 0*29
```

Sheathe, take a cautious step west, turn east and make a running
jump to the lower platform. Both games reach X 422, Y 226 on
update 2888. They agree for 298 consecutive samples from 2859
through 3156 on physical state, sequence, view and checkpoint.
The inherited three-point life difference persists through the
descent, turn in room 22 and approach under the room-14 blade.
At 3158 the original is at X 308 in hurt pose 173 with 6/12,
and the Windows Prince is still crouched at X 304 in pose 251
with 4/12. At 3220 both have pose 161 and SEQS 62 after a parry,
three pixels apart. At 3360 both have defeated the Birdhead and
returned to pose 171, SEQS 75, with checkpoint 1. Windows is at
X 89 with 1/12 and the original is at X 92 with 3/12.

Append these 552 samples after 2808 to repeat that crossing and duel:

```text
8*10 0*9 17*3 0*10 2*2 0*7 2*9 6*3 2*14 0*13 2*3 0*13 1*12 5*3 1*14 0*13
1*12 0*19 2*6 0*49 1*6 0*14 8*7 9*9 0*4 8*6 9*8 0*1 8*6 9*8 0*1 8*6 9*8 0*1
8*6 9*8 0*1 8*10 0*1 8*6 9*8 0*1 4*4 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1
32*1 0*1 32*1 0*1 32*1 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*1 32*1 0*1 32*1 0*1
32*1 0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1 32*1 4*1 1*1 0*3 1*1 0*3 1*1
0*1 4*3 32*1 0*1 32*1 0*1 32*1 0*2 1*1 0*3 32*1 0*1 32*1 0*1 1*1 0*3 1*1 0*2
32*1 4*3 0*1 1*1 0*3 1*1 0*2 32*1 0*1 32*1 0*2 1*1 0*3 1*1 0*1 32*1 0*1 4*2
32*1 0*1 32*1 0*2 4*3 0*2 1*1 0*1 4*2 32*1 0*1 32*1 0*1 32*1 0*1 32*1 4*3
32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*3 1*1 0*3 1*1 0*2 4*7 0*2 1*1 0*3 4*2 32*1
0*1 32*1 0*1 32*1 0*1 1*1 0*3 1*1 0*3 1*1 0*1 32*1 0*1 32*1 4*1 0*15
```

This Windows tape can continue to room 6, X 316, crouched beneath
the east blade with 1/12 while the guard at X 239 starts pose 151.
Trials with a crouch, retreat or earlier draw did not clear the
fight at that life total. The next paired passage needs a defended
entry before the guard's wind-up or more life from the earlier
sword and Birdhead exchanges.

A separate Windows replay keeps that life by countering the first
flaming sword while staying west of the transfer threshold. It observes
both the attack pose and SEQS 109 before blocking. SEQS 103 can also show
pose 221. After the first parry, one westward step brings the Prince to
X 373 for the rest of the exchange. The sword falls in room 7 at X 355,
west of the transfer threshold at X 378. The Prince leaves with 10/12,
passes room 14 with 8/12 and room 6 with 7/12, and requests level 13 at
4248. The exit state is room 7, X 219, Y 304, pose 0, SEQS 70, checkpoint
1 and 6/12. For the Windows reproduction, keep the original tape through
2417 and append these 1,831 updates:

```text
32*1 0*14 4*1 0*6 1*1 0*11 4*1 0*1 32*1 0*22 4*1 0*1 32*1 0*14 4*1 0*1 32*1 0*23 4*1
0*1 32*1 0*7 4*1 0*1 32*1 0*10 4*1 0*1 32*1 0*23 8*10 0*9 2*16 0*11 2*9 6*3 2*14
0*13 2*3 0*13 1*12 5*3 1*14 0*13 1*12 0*19 2*6 0*49 1*6 0*14 8*7 9*9 0*4 8*6 9*8 0*1
8*6 9*8 0*1 8*6 9*8 0*1 8*6 9*8 0*1 8*10 0*1 8*6 9*8 0*1 4*4 32*1 0*1 32*1 0*1 32*1
4*3 1*1 0*3 1*1 0*3 1*1 0*2 32*1 4*3 32*1 1*1 0*3 1*1 0*1 32*1 0*1 32*1 4*1 0*2 1*1
0*3 1*1 0*3 4*3 32*1 0*1 32*1 0*2 1*1 0*3 1*1 0*3 4*2 32*1 0*1 1*1 0*3 1*1 0*3 1*1
0*3 1*1 32*1 0*1 32*1 1*1 0*3 1*1 0*3 32*1 0*1 32*1 4*1 0*29 8*10 0*9 1*20 0*12 1*14
21*3 17*14 16*4 20*24 0*3 1*20 5*3 1*14 0*1 1*24 0*15 8*6 9*8 0*8 8*6 9*8 0*1 8*6
9*8 0*1 8*6 9*8 0*5 1*1 0*3 1*1 0*3 1*1 0*3 32*1 0*3 1*1 0*3 1*1 0*152 8*11 0*8
17*13 0*1 17*13 0*1 8*7 9*9 0*7 1*20 0*7 17*3 0*6 24*10 16*10 17*8 21*24 0*17 22*4
18*14 16*4 20*24 0*15 20*35 0*17 20*34 0*10 20*35 0*21 2*12 22*3 18*14 16*4 20*24
0*13 20*35 0*19 2*12 22*3 18*14 16*4 20*24 0*58 2*9 0*11 2*21 0*11 2*21 0*11 22*4
18*14 16*4 20*11 0*22
```

A static System 7 boot from the same 12/12 entry plays all those
inputs through the first duel. At 2434 the original is at X 369,
pose 150, SEQS 62, and at 2567 it is still fighting at X 419 with
4/12. The Right run then takes the original into room 12 with the
sword active. The Prince drops to 0/12 on 2655 at X 62, Y 106
with checkpoint 1. This shortcut therefore remains a Windows route.
The paired passage needs a defense chosen from both swords' actual
wind-ups, or a crossing with enough health for the revival fight.

A shared defense holds the first fight in room 7, west of the
transfer threshold. Use the original tape through 2417. The
following 179 updates combine Up during the SEQS 109 wind-up,
Ctrl after the player's parry and short westward steps when both
fighters can take them. The original sword is down at X 355 and
the Windows sword at X 348, each in pose 213, SEQS 107, below
X 378. By 2596 both Princes stand armed in pose 171, SEQS 57,
with checkpoint 1. Macintosh has X 383 and 10/12. Windows has
X 373 and 7/12.

```text
32*1 0*14 4*1 0*2 4*1 0*11 1*1 0*5 4*1 0*1 32*1 0*8 4*2 32*1 0*7 4*1 0*1 32*1 0*6 4*2
0*1 32*1 0*9 4*1 0*1 32*1 0*7 4*1 0*1 32*1 0*9 1*1 0*9 4*1 0*1 4*2 0*7 4*1 0*1 32*1
4*2 0*9 4*1 0*1 32*1 0*8 4*1 0*1 32*1 0*9 1*1 0*5 4*1 0*13
```

The original and Windows leave the first sword behind. Their
initial ten-pixel difference disappears on the room-12 landing.
With Right held after the hard landing in room 22, both draw
pose 119 at X 82, Y 346 on update 2824. GenCtrl `6:05fe–0618`
reads that pose before AnimChar and skips the standing input
gate. The original shows pose 15, SEQS 20 on 2825 and starts
the run on 2826. Windows had started the run one update early.
That one update crosses a braking boundary, so the two stop at
X 348 and X 397 with the same keys. From X 348 the original
misses the first small flask. The following Right run stops
too early for the flask in room 18 as well.

Windows now waits through the hard-landing transition for both
plain horizontal directions. The original keys reproduce all
42 physical, sequence, view and checkpoint samples at 2823–2864,
including the stop at X 348. All 25 captured Prince masks at
2840–2864 agree. Nine tight sprite rectangles and five wider
RGB crops are identical. The regression checks the earlier turn
and the forward run. Before the fix the forward case displayed
X 85 and pose 1. The expected update displays X 82 and pose 15.

Add one Right sample before releasing at 2849 to take the longer
approach to the flask. Windows then drinks the small flasks at
22:28 and 18:22 and returns to room 14 with 8/12. It defeats that
Birdhead with 7/12, clears room 6 with 5/12 and requests level 13
on 4487 with 4/12 and checkpoint 1. Append these 1,891 samples to
the joint room-7 victory through 2596:

```text
8*10 0*9 2*16 0*11 2*9 6*3 2*14 0*13 2*3 0*13 1*12 5*3 1*14 0*13 1*12 0*19 2*6 0*47
2*26 0*16 16*3 0*46 2*13 0*16 16*3 0*46 1*60 0*16 9*45 32*1 0*1 32*1 0*1 32*1 0*1
32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 4*4 0*1 1*1 0*3 1*1 0*3 1*1 4*3 32*1 0*9 32*1 0*13 32*1 0*4
32*1 0*6 2*1 0*3 2*1 0*6 32*1 0*21 8*10 0*9 1*36 0*12 1*14 21*3 17*14 16*4 20*24 0*3
1*20 5*3 1*14 0*1 1*24 0*15 8*6 9*8 0*8 8*6 9*8 0*1 8*6 9*8 0*1 8*6 9*8 0*5 1*1 0*3
1*1 0*3 1*1 0*3 32*1 0*3 1*1 0*3 1*1 0*152 8*11 0*8 18*12 0*12 1*1 0*17 17*13 0*1
17*13 0*1 8*7 9*9 0*7 1*20 0*7 17*3 0*6 24*10 16*10 17*8 21*24 0*17 22*4 18*14 16*4
20*24 0*15 20*35 0*17 20*34 0*10 20*35 0*21 2*12 22*3 18*14 16*4 20*24 0*13 20*35
0*19 2*12 22*3 18*14 16*4 20*24 0*58 2*9 0*11 2*21 0*11 2*21 0*11 22*4 18*14 16*4
20*11 0*22
```

A fresh System 7 boot of this tape matches all 417 physical,
sequence, view and checkpoint samples at 2652–3068. Both drink
the room-22 flask and stand at X 430 on 2911. Both drink the
room-18 flask and stand at X 124 on 2969. They then reach room
14 at X 447, Y 346 in pose 15, with 11/12 in the original and
8/12 on Windows. The 36 captured Prince masks at the first flask,
2865–2900, all agree. Thirty-five of the wider crops are identical.

The next input sends Left and Down together. Original GenCtrl
sees both and selects SEQS 1, beginning the run at 3069. The
Windows recorder sends Down to its callback ahead of Left, so
pose 107, SEQS 50 appears immediately. The original starts its
running crouch on 3073 and the scythe kills it on 3076. To test
the crouch from equivalent input states, press Down alone before
adding Left. A Windows trial with seven Down samples, a revised
room-6 duel and a separate turn before the west blade requests
level 13 on 4361 with 5/12 and checkpoint 1.

The original replay of that input matches all 89 physical,
sequence, view and checkpoint samples at 3065–3153, including
the crouch and the first Birdhead hit. All 61 visible masks at
3065–3125 agree. The tight RGB crops are identical throughout
and 59 wider crops are identical. In the earlier room-18 flask
window at 2950–2990, all 41 visible Prince masks agree and one
wider RGB crop is identical.

At 3154 the Princes are at X 295. Macintosh takes the next hit
and shows pose 172, SEQS 74. Windows is still in pose 165, SEQS 56.
The shared tape gives the two sword fights different positions.
The original keeps 8/12 as it retreats east, then the blade cuts
it at X 337 on 3203 while Windows is at X 274 with 7/12. The next
paired trial begins at X 309, pose 164 before that first hit and
chooses the same defense from both actor banks.

That trial clears room 14 in both games. At 3351 both show pose
171, SEQS 75 and checkpoint 1. The original stands at X 253
with 9/12 and Windows at X 277 with 7/12. They realign on the
room-16 return and match on all 78 physical, sequence, view and
checkpoint samples from 3550–3627. The last sample is room 6,
X 326, Y 346, pose 255, SEQS 122. The next Up during the defense
starts the original rise while the blade is close. On 3635 the
original is rising at X 307 in SEQS 124 and Windows is hurt in
pose 172 at that X. The original is cut at X 345 on 3640 while
Windows is armed at X 312 with 6/12. A continuation can keep
crawling until both have cleared the blade's area before rising.
To reproduce the paired approach, keep the 1,891-sample
continuation through 3068 and then use these 559 samples:

```text
8*7 9*42 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1
0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 4*4 1*1 0*3 1*1 0*1 4*2 0*3 4*2 32*1 0*2 1*1
4*4 0*2 32*1 1*1 0*3 1*1 0*3 1*1 0*4 4*2 32*1 0*1 32*1 0*2 4*1 0*6 32*1 0*15 32*1
0*25 32*1 0*2 4*1 0*12 32*1 0*17 32*1 0*2 4*1 0*12 32*1 0*15 32*1 0*23 32*1 0*20 8*11
0*16 1*35 0*13 1*14 21*3 17*14 16*4 20*24 0*3 1*20 5*3 1*14 0*1 1*24 0*15 8*6 9*8 0*8
8*6 9*8 0*1 8*6 9*8 0*1 8*6 9*4
```

Holding Left+Down for eight more updates gets both beyond the
first cut attempt. Both draw during the ensuing fight. On 3686
the original faces east at X 259 with 7/12 and Windows faces
west at X 242 with 6/12. Both are in pose 171. Ctrl at 3687 then
puts the Windows weapon-facing rectangle over the west blade.
On 3690 the working pose is 154, with collision bounds
`(164, 292, 272, 348)` and supporting column 3. The lower blade
at 6:22 is in phase 17 (`00d1`) and cuts Windows. The original
stays alive facing east. To reproduce the approach before that
counter, append these 59 samples after 3627:

```text
9*8 4*3 0*1 1*1 0*3 4*2 32*1 0*1 1*1 0*2 4*3 0*2 1*1 0*3 1*1 0*3 4*4 0*1 32*1 0*2
1*1 0*6 32*1 0*7
```

Holding back Ctrl in that west-blade phase lets both survive the
next counters. Windows defeats its Birdhead. The original still has
one guard with four HP, just east of the Prince outside
counter range. After 3776 they are still alive at X 251 and X 242,
with 7/12 and 6/12 respectively. Waiting in stance without closing
on the eastern guard leaves both there through the observer's last
update at 5500. From 3687, use these opening counters and one Right
sample to close the gap, followed by the counter at 3786 and the
sheathing controls.

```text
0*6 32*1 0*2 4*1 0*83 2*1 0*5 32*1 0*23 8*11 0*11
```

The Right sample at 3780 advances the original to X 269 and backs
Windows to X 258. The next Ctrl hits the original Birdhead. The blow
pushes it into the east blade at X 349. At the start of 3793 the
original shows the Birdhead in pose 241, SEQS 190 with zero life.
Windows cleared its guard earlier. On 3831 both have finished
sheathing and show pose 15, SEQS 92. The original faces east at
X 262 with 7/12 and Windows faces west at X 265 with 6/12. A bare
Left to turn the original sends Windows running closer to the west
blade. With the former crouch timing Windows is cut at X 139 on
3886. Starting with Shift+Left, then Down before the crawl, keeps
the Windows actor alive. An independent Windows replay of that
continuation reaches room 7 at 4580 with 5/12 and checkpoint 1.

For the shared crossing, append the next 518 samples after 3831.
Shift+Left turns the original and advances Windows one cautious
step. Down followed by Left+Down keeps both below the west blade.
At 3950 both are alive in room 17. They return to the same X 284,
Y 346, pose 15, SEQS 33 at 3999 and climb east. The live original
received the recorded masks. The Windows comparison for this
segment uses a fresh replay of the full tape. The initial paired
host loop reset its previous-mask state at every update and left
released keys held on the Windows side.

```text
17*1 0*15 8*7 9*96 0*18 1*31 0*13 22*4 18*14 16*4 20*24 0*15 20*35 0*17 20*34 0*10 20*35
0*21 2*12 22*3 18*14 16*4 20*24 0*13 20*35 0*19
```

Both reach X 344 facing east on the top floor of room 9 at 4349,
with SEQS 11 selected. Windows displays pose 15, and the original
is one update behind in pose 85. The older passage jumps and stops
on room 8's upper floor. Its original 8:29 gate closes before the
return from the shaft. At 4530 the original briefly changes to
room 19, then the closed gate sends him back to room 8, where he
stops at X 485 with 6/12.

The shared route holds Right from that room-9 position to use the
timed opener during one continuous run. Use `2*162 0*13 4*23` after
4349. Windows presses 8:4 at 4387 and the original at 4388. Gate
8:29 is at phase 219 just before the crossing into room 19 on
Windows update 4452 and Macintosh update 4453. The Prince in both
runs reaches the staircase and requests level 13 on 4547 at X 219,
Y 304, pose 0 and SEQS 70 with checkpoint 1. The original has 6/12
and Windows 5/12. The full tape starts in the ordinary room-19
entry at 12/12 and pose 50. It matches 2,384 of 4,549 actor samples
including entry, or 3,060 when life is excluded. The clean original
boot repeats the earlier contact states and completes the same
4,548 masks used in the fresh Windows playback.

In the room-8 descent, Windows updates 4380–4419 align with the
original one update later. All 40 Kid masks agree, with 35 tight
RGB crops and 29 wider crops identical. The same offset aligns the
64 captures at 4431–4494 through the gate and corridor. All 64 Kid
masks agree, with 62 tight and 59 wider RGB crops identical. Both
settle at the same sample on 4523 and their physical and checkpoint
samples match through 4547. All 14 visible masks and tight RGB crops
agree on 4523–4536, with nine wider crops identical. Updates
4537–4547 show no Kid figure in either capture.

On the current Windows route the final run into room 6 reaches
X 459. Start the crawl there. The former extra Left input started
a run into the blade before the crouch. The new route still passes
the two room-6 blades and the fight before reaching the stairs.

## Immediate ready input in the Windows Temple

The original pose traces above include idle after some landings.
An earlier Windows build followed those traces. The port now
uses the sampled horizontal input at the first ready update in
two of those cases, at the user's request.

- Level 10, room 8. At X153 the failed vertical jump ends with
  pose 85. Held Right starts the run at X156 in pose 1 on the
  first ready update. The original draws idle at X153 first.
- Level 12, room 22. Hard landing pose 119 ends at X82.
  At the first ready update Left turns in pose 45 at X70 and
  Right runs in pose 1 at X85. The earlier alignment drew pose
  15 at X82 on that update.
- Level 10, room 19. Held Right starts the automatic wall step
  at X444 in pose 121 as the hard landing ends. Reversing
  after the step still shows idle at X462 before the turn.

The ordinary Windows input routes for levels 10 through 13
each take their stairs with opponents present.

## Level 11 room-23 health difference

The paired audio tape first differs in health on update 1676. Both
reach the room-23 duel at 10/12, both take a hit on 1665, and both
start 1676 at 9/12. On Macintosh the Prince attacks at native X600,
pose 154. The front Birdhead at X663 is within its reach at distance
84. The rear Birdhead at X525 marks the Prince's pending wound. The
Prince also marks the front Birdhead. CheckStab `6:50ec–50f6` clears
the Prince's wound while processing the wounded Birdhead, so the
Prince keeps 9/12. On Windows the same input produces an attack at
X576, at distance 59 from the front Birdhead and outside the 61–99
range. The rear Birdhead hits at distance 70, and Windows reaches 8/12.

A Windows control supplies the native actor snapshots immediately
before `CombatEncounter.resolve_contacts`. Native TestStrike
`6:581c`/`6:5856` calls `6:5896` with the attacker at `a5−0x5056`
and defender at `a5−0x5094`. The Windows control takes room, row,
X/Y, direction, pose, sword flag and HP from those snapshots and runs
contact resolution alone. The Prince keeps 9/12 and the front Birdhead
goes from two HP to one. Changing just the Prince's pose from 154 to
153 reverses the result, with the Prince losing one HP instead.

The RNG difference is already observable on 1652, before these wounds.
With the guest seed supplied at that update, two candle calls to
`Rnd(5)` precede the Birdhead's `Rnd(255)` at `4:137a`. The strike
draw is 161 against 50 at `4:1390`, so the Birdhead holds its attack.
Starting the Windows QuickDraw stream with the same word at the update
boundary gives the Birdhead the first draw, 9. Aligning the stream
immediately before the combat roll gives it 161 and the same decision.
The ordinary Windows tape uses the keyboard harness's seeded Python RNG.

For the bounded replay, use the level-11 shared tape through 1676,
`--pose 50 --seed-at 1652 579642951 --audio` on the guest observer
and the same entry on Windows. The guest probe observes the return
value of `Rnd` at `17:6e34` and the contact records described above.
Supply these guest combat rolls to `CombatEncounter._chance` by update
and call order. Run the normal Windows route until 1652 and evaluate
each supplied roll against the port's own threshold.

```text
1652 161    1653 124    1655 43 217   1656 24 232
1659 58     1660 10 93  1661 234 107  1662 187 17
1663 33     1665 134    1667 119      1668 125
1669 108    1670 167    1672 9        1673 144 154
1674 222 182           1675 253 121   1676 206
```

The port consumes all 27 rolls with no extra combat calls. All 25
samples from 1652–1676 agree for the Prince and active Birdheads on X,
pose, HP and selected sequence. The inputs and initial replay setup
are supplied as above. The controls compare combat decisions and the
first distinct wound with the native rolls supplied at their calls.

The 1676 HP gap closes at 1684. The one-point lead carried into the
later route starts at 1966, after both momentarily reach 5/12. On
Macintosh all four Birdheads are already dead. On Windows the fourth
is still attacking, lands pose 154 at distance 70 and drops the Prince
to 4/12. Later flask heals and damage retain the one-point difference
at the stairs. These are different fight histories under the same tape.

The focused combat, AI, guard-bank, frame-phase, Temple route and replay
comparison modules passed all 244 cases with `POP2_SHARED_DESKTOP=1`
and `POP2_RESEARCH_DIR` set to the preserved resource checkout.

### Advance pause during the remaining room-23 fight

Replaying the published seeded System 7 tape, the unsupplied Windows
control first changes the front guard's pose at 1653. The one-point difference
at the later stairs therefore describe different combat histories.
In the original, bank slot 3 enters at 1774, takes damage at 1823 and
1837, and dies at 1848. In the baseline Windows run it enters at 1819,
takes one hit at 1846 and keeps two HP through its attack at 1966.
The original's last survivor is slot 2, which dies instead at 1951.
The damage at 1966 follows those earlier differences in reinforcement
admission and combat.

With the first 27 rolls supplied on Windows, the next difference in
random call *admission* is at 1679, before the next different guard pose
at 1682. On native updates 1677 and 1679, a Ctrl request on the displayed
poses 154 and 156 enters OnAlert. CODE 6:2522–2528 writes 15 to the
shared advance pause before DoStrike 6:2780 refuses the pose. Ctrl and
the current animation remain unchanged by the refusal. The first
Birdhead reaches OpponentClose 4:11a8–11ac on 1679 with the pause at 14.
It bypasses the Rnd(255) call at 4:11e0. The pause at the first guard
is 14, 11, 8, 5, 2 and 0 at 1679–1684. Windows previously wrote the
pause when it selected a new attack sequence, so it called Rnd(255)
on all six updates and advanced at 1682 from X689 to X686 instead of
finishing its recoil at X689.

The port now refreshes the pause on the refused request and preserves
the pending modifier. After the change, the control skips the extra
advance rolls and the front Birdhead starts its next advance from X689
on 1684 with the matching roll of 137. The Windows hostile route now
times taps to its ready poses. It still reaches the room-24 stairs with
checkpoint 2 and still executes the hard-landing rock test.

Before the recovery fix below, the first remaining player-state
difference in this controlled replay was 1689. The original handles a
new Ctrl on pose 157 and shows the first pose of SEQS 75 while Windows
advanced the end of SEQS 94.

For the bounded native trace, use the level-11 route observer with
entry pose 50 and the existing seed supply at 1652. Record calls from
CODE 6:2524 and 2780, CODE 4:11a8, 11ac and 11dc, and the Rnd entry
at 17:6e06 through 1970. Record the input mask, actor slot, X, pose,
advance pause and Rnd call site. The initial pose, health, level and
seed described above are supplied. The remaining NPC decisions,
movement and contacts execute in the original guest. On Windows,
log `CombatEncounter._chance` and the bank after each update, and
repeat with the first 27 rolls supplied as the isolated control.

### Strike at the ready pose during recovery

The original reaches the armed branch of GenCtrl at `6:05de`
with mode 1 and displayed pose 157 on update 1689. SwordCtrl
calls OnAlert, which reaches DoStrike `6:2780`. The pose gate at
`6:279e` selects SEQS 75. Windows still had its recovery lock set
at that pose. It stepped SEQS 94 into guard pose 158 without
passing the new Ctrl through OnAlert. The current clip at pose 157
is SEQS 205, linked from SEQS 94, so clearing the lock alone still
leaves the request outside the ordinary guard admission.

The port now passes the fresh request through armed dispatch at that
mode-1 hurt pose. A successful strike ends recovery and advances
SEQS 75 on the same update. In the first-27-roll control, both show
pose 151 at X614/Y226 with 8/12 on 1689. The game regression uses
the original SEQS clip and tests the fresh Ctrl and neutral branches.

The independent original CPU probe runs GenCtrl `6:0560`, SwordCtrl
`6:2166`, OnAlert `6:24bc` and DoStrike `6:2780` with the LEVL2010
header and a supplied armed Prince in room 23 at X614/Y226, selected
SEQS 94, 8/12 HP. It supplies the input bank, target index, cell,
opponent state and distance (75), and records the JumpSeq request.
The probe excludes the world and contact passes. Among its 32 cases,
only mode-1 poses 157 and 158 with a fresh Ctrl select SEQS 75.
Mode 4, 5 and 9 controls refuse it.

| Replay from entry pose 50 | Later fight state | Last update |
| --- | --- | --- |
| Macintosh seed-aligned capture | 5/12 at 1966 and 2040 | 4862, room 24 stairs, checkpoint 2, 5/12, exit to level 12 |
| Windows with its own rolls | 5/12 at 1966, lethal hit at 2040 | 2040, room 23, X598/Y226, pose 179 |
| Windows with the first 27 combat rolls supplied | Reproduces 1689, takes a wound at 1691 | 1865, room 23, X576/Y226, pose 179 |
| Windows with draws supplied where available through 1970 | Prince room, X/Y, pose, selected sequence and HP agree through 1746 from 1689. At 1747 the port starts SEQS 56 while native still draws SEQS 75. Windows has 3/12 at 1966. | 1998, room 23, X620/Y226, pose 179 |
| Windows hostile route with its own inputs and rolls | Clears the fight and completes the hard-landing rock check | 4557, room 24 stairs, checkpoint 2, 5/12 |

For the extended control, instrument `CombatEncounter._chance`.
Between 1652 and 1970, substitute the same-update ordinal combat
roll where the guest log has one, retaining the natural game RNG
advance. The run substitutes 147 rolls. This measures sensitivity
to the draw stream after the controllers diverge. The calls after
the first matching segment can belong to different guards or decisions.
The original and Windows hostile route both finish at native X528/Y304
in pose 0 and selected SEQS 70. The unresolved shared-tape comparison
starts with the extra wound at 1691 in the first-27-roll control.

```powershell
.venv/Scripts/python.exe -m tools.probe_temple_hurt_recovery --source $recovery --output "$root/native-level11-hurt-recovery.json"
.venv/Scripts/python.exe -m tools.replay_temple_human replay 11 "$root/windows-level11-shared" "$root/mac11-seeded-fight/palace-trace.txt"
.venv/Scripts/python.exe -m tools.replay_temple_human record 11 "$root/windows-level11-hostile"
```

### Level 13 Birdhead waits at the room 13 gap

The December 9 Windows playtest leaves the Prince on the west
platform of native room 13. The Birdheads from the east generator
repeatedly jump into the gap. A hidden reproduction starts the
Prince at port X15/Y226. The first runner starts SEQS 100 at about
update 34, comes up short and starts SEQS 186. It drops into native
room 15, after which the generator admits another runner. The
generator starts with nine charges and the first fall leaves eight.

The first port fix braked on approach to the kind-11 loose slab.
With the slab intact, the runner stopped at X386, drew its sword
and backed up to X433. With the slab already gone and the Prince at
X65, the guard missed the braking condition entirely. All nine
Birdheads jumped and fell within 600 updates.

The port now checks the loose slab before committing to the jump.
From X425, starting the Prince's westward leap after five run updates
leaves the slab intact. The Birdhead aligns its normal SEQS 100 at X350,
sets off the slab itself, and brakes at X95 on the west platform with all
four life points. Starting the Prince's leap two updates later releases
the slab before the Birdhead can use it. A collapse triggered during the
guard's approach also rules out the jump, including the first update
while the slab still looks intact.

With the takeoff lost, the runner reaches solid column 6
on the east platform, brakes with SEQS 101 and faces west in pose 166.
It stays out of combat alert. At X15 the Prince can wait for 600 more
updates with the same guard at X342 and eight charges still in reserve.
If the Prince leaves for room 29 before the runner crosses, the runner
stays in room 13 and can resume its approach on re-entry.
Returning the Prince to the guard's side re-enables combat. Moving him
back across the gap lets the guard finish its attack, lower the sword
and turn back towards him. The hostile level 13 replay through the altar
and stairs still reaches the exit in room 32 at update 3446.

On the return jump to the east, the earlier guard held at X342 until
the Prince changed rows in pull-up pose 141. Body contact interrupted
the climb with SEQS 47. The guard now backs up during the approach jump,
leaving two tiles of space while the Prince hangs and pulls up. Normal
combat resumes once the Prince is standing. The regression runs left
across the loose slab, turns back in room 29, catches the exposed edge
and draws the sword on the platform with all three life points.

The hanging Prince's floor repaint also covered the feet of a guard
already drawn on top of that floor. The Temple renderer preserves the
earlier actor where the floor hides the Prince, including during the
pull-up. A second check puts the guard back over the Prince's hands for
the drawing alone and compares the boot pixels with each actor and the
bare stone rendered separately.

## Reproduction

Use the [Macintosh II / System 7 setup](final-level-preparation.md#reproduction),
a clean Mini vMac DX source tree and a private copy of the game disk.
Set the observer's entry pose to the pose in the Windows recorder's
`start` record. The level request, initial capacity and deterministic
random seeds are supplied. The original LEVL placement and game controllers
run in the guest.

The keyboard harness uses a seeded Python random generator for repeatable
Windows scripts. The guest seeds the original generator separately. A
Windows comparison with the port's QuickDraw generator also seeded at 1
still has different draw counts from the original. For example, on level
11 the original seed is already 282475249 at update 0 while the Windows
combat seed is 1. In that comparison the level-12 tape survives through
update 4594 and finishes in room 8 with 3/12. Its original counterpart
exits from room 7. The level-10 duel diverges at update 66 with this
generator. The paired results in this document use the keyboard harness's
seed unless a capture specifies another setup.

```powershell
$root = 'rendered/temple-human'
.venv/Scripts/python.exe -m tools.replay_temple_human record 10 "$root/windows-route-10" --capture 90 100
.venv/Scripts/python.exe -m tools.prepare_temple_route_observer 10 $emulatorSource "$root/observer10" --pose 15 --capture 90 100
make -C "$root/observer10" CC=gcc WINDRES=windres
# Put minivmac-dx.exe, the ROM, a private disk1.dsk and the recorded tape.txt in mac-route-10.
$capture = (Resolve-Path "$root/mac-route-10").Path
Start-Process -FilePath (Join-Path $capture 'minivmac-dx.exe') -WorkingDirectory $capture -WindowStyle Hidden -Wait
.venv/Scripts/python.exe -m tools.replay_temple_human compare "$root/windows-route-10/windows.json" "$root/mac-route-10/palace-trace.txt"
```

Level 12 takes `--pose 50 --capture 1535 1570` to reproduce the north-gate
samples, or `--capture 2153 2159` for the landing and camera cut. Set
`POP2_PALACE_FOREGROUND_TRACE=1` for the foreground redraw rectangles in
the captured span. The terrain trace includes the untouched actor
rectangle and the working actor after each collision call. Actor X and
horizontal bounds in the raw log include the native 207-pixel origin.

Record Windows with the same capture span to include the PNGs.
Append `--mask-crop 2156 0 12 30 111` to the comparison command to
compare the 75 visible Kid pixels on the crossing update. The other
frames use `380 12 510 111` for updates 2153–2155 and
`0 12 30 111` for updates 2157–2159.

For the room-14 evidence, the Windows recording used the prior
`c58d001` gameplay with the 20-update Right+Down landing, followed
by `descendhangL` and `stepL` before the sword approach. Use
`leapR5` as the approach inside the sword-duel script. The
Macintosh trace won the duel with its observed wind-up parries,
then resumed the Windows inputs at the start of the post-duel
crouch. Capture 3002–3022 on Windows and 2850–2870 on Macintosh.
With that archived pair, use:

```powershell
.venv/Scripts/python.exe -m tools.replay_temple_human compare "$root/windows-route-12-reposition-blade-capture/windows.json" "$root/system7-human-12-adaptive-guards/palace-trace.txt" --align 3002 2850 21 --mask-crop 3018 228 226 444 356
```

The alignment option requires the same key samples over the
specified span and uses the matching Macintosh update for each
mask crop. The main state comparison includes the camera room and
selected sequence. Coordinates for the other crops are X ± 108 horizontally
and 226–356 vertically, clipped at the left and right room edges.

Use `--through-death` when replaying the altar sequence. It keeps
sampling at zero HP so the script can revive the Prince and the
subsequent Flame inputs still reach the game.

The following 557 key samples reproduce the original level-10 duel
route. Prepare the observer for level 10 with `--pose 15 --capture 52 110`
and use these samples as its `tape.txt`. Each pair is a decimal mask and
its repeat count.

```powershell
$runs = @'
2*59 0*1 2*7 0*1 32*1 0*1 32*1 2*15 32*1 0*1 32*1 2*15
32*1 0*1 32*1 2*2 8*40 0*16 2*35 0*8 4*35 0*8 2*46 20*40
16*10 0*5 22*3 18*14 16*4 20*24 16*10 0*20 2*80 1*17 0*10 4*23
'@
$runs -split '\s+' | Where-Object { $_ } | ForEach-Object {
    $mask, $count = $_ -split '\*'
    @([int]$mask) * [int]$count
} | Set-Content "$root/mac-route-10/tape.txt" -Encoding ascii
.venv/Scripts/python.exe -m tools.replay_temple_human replay 10 "$root/windows-from-mac-10" "$root/mac-route-10/palace-trace.txt" --hold-final 30 --capture 52 110
```

For the hanging approach use the same tape with capture 346–385.
The actor-aligned crops use X − 100 to X + 105 and Y − 112 to
Y + 12, clipped to the 510 × 360 playfield. On the rightward cut at
371 use `--mask-crop 371 0 0 131 118`.

For the room-8 wall step, use the same tape and crop bounds with
capture 182–205 and `--mask-crop 187 10 234 215 358`.
For the room-8 vertical-jump ending, use capture 254–271 and
`--mask-crop 259 53 114 258 238`.
For the room-19 stair approach, use capture 490–535 and
`--mask-crop 500 343 114 510 238` and
`--mask-crop 509 362 114 510 238`.

The 4,325 captured level-11 inputs use the same expansion. Prepare
level 11 with `--pose 50 --health 12 --capture 4266 4324` for the
last gap and stairs. These samples include the opening fights and
both visits to room 29.

```text
1*21 0*10 1*6 21*3 17*14 16*4 20*24 0*11 21*4 17*14 16*4 20*25 0*8 21*4 17*14
16*4 20*25 0*8 21*4 17*14 16*4 20*25 0*8 1*3 0*1 8*8 0*11 2*3 0*3 20*35
0*17 1*3 0*3 4*4 0*15 2*3 0*3 20*35 0*17 5*4 1*12 0*9 2*6 22*3 18*14
16*4 20*25 0*12 2*12 22*3 18*14 16*4 20*24 0*4 20*35 0*19 20*34 0*18 22*4 18*14
16*4 20*25 0*6 1*15 21*3 17*14 16*4 20*24 0*15 20*35 0*19 20*34 0*20 20*34 0*22
1*3 0*13 17*13 0*1 2*6 6*3 2*14 0*9 1*12 5*3 1*9 21*3 17*15 21*26 0*5
21*4 17*14 16*4 20*24 0*12 1*3 0*13 2*3 0*3 20*35 0*19 20*34 0*20 20*34 0*20
20*34 0*20 20*34 0*18 22*4 18*14 16*4 20*24 0*11 1*6 21*3 17*14 16*4 20*24 0*11
1*6 0*10 1*19 0*3 1*16 32*1 0*2 32*1 0*2 32*1 0*2 32*1 0*2 32*1 2*3
0*2 2*2 0*1 32*1 0*2 32*1 0*2 32*1 0*1 4*2 0*2 32*1 2*3 0*2 32*1
0*2 32*1 2*3 1*4 0*1 32*1 0*2 2*1 1*8 32*1 0*2 32*1 0*2 32*1 0*1
4*2 0*2 32*1 0*2 32*1 0*2 1*8 0*1 32*1 0*2 32*1 0*1 1*6 0*1 32*1
0*2 32*1 0*2 32*1 0*2 1*4 0*2 32*1 0*1 4*2 0*2 32*1 0*2 32*1 1*15
0*2 32*1 4*2 32*1 1*6 4*2 32*1 0*2 32*1 0*2 32*1 0*2 1*3 32*1 0*2
32*1 0*2 32*1 1*7 0*1 32*1 0*2 32*1 0*1 4*2 0*2 32*1 0*2 32*1 0*2
1*8 0*1 32*1 0*1 4*2 1*12 4*2 32*1 1*1 0*1 32*1 0*1 1*3 0*1 32*1
0*1 4*2 0*2 1*4 4*2 32*1 0*2 32*1 0*1 4*2 0*2 32*1 0*2 32*1 0*2
1*8 0*1 32*1 0*2 1*3 32*1 0*2 32*1 0*2 32*1 8*47 0*8 17*12 0*4 22*3
18*14 16*4 20*24 0*13 20*34 0*14 20*34 0*3 22*3 18*14 16*4 20*24 0*13 20*34 0*3
20*34 0*17 20*34 0*15 18*12 0*1 2*20 0*12 1*20 21*3 17*14 16*4 20*24 0*9 1*5
5*3 1*14 0*2 32*1 4*2 32*1 0*1 32*1 0*1 32*1 0*1 1*1 2*2 0*1 32*1
0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 4*2 32*1 0*1 32*1
0*1 32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*1 2*14 32*1 0*1 32*1
2*15 32*1 0*1 32*1 2*15 32*1 0*1 32*1 2*8 0*1 32*1 4*3 32*1 0*1 32*1
0*1 32*1 0*1 32*1 2*2 0*1 32*1 2*2 0*1 32*1 0*1 32*1 0*1 32*1 0*1
32*1 4*3 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*8 8*40 0*8 1*11 21*3 17*14
16*4 20*24 0*9 20*19 0*45 20*34 0*22 22*3 18*14 16*4 20*24 0*5 10*67 0*3 10*1
0*1 6*3 2*12 0*10 2*5 0*12 22*3 18*14 16*4 20*24 0*2 20*34 0*17 22*3 18*14
16*4 20*24 0*10 20*34 0*1 20*34 0*11 2*11 6*3 2*14 0*12 2*20 0*12 2*8 0*17
20*34 0*2 20*34 0*1 1*2 0*7 20*34 0*18 17*12 0*1 2*2 0*7 20*34 0*18 18*1
0*12 18*1 0*12 18*1 0*12 1*1 0*8 8*10 0*14 2*29 0*6 1*2 0*7 17*12 0*1
17*12 0*1 17*12 0*1 17*12 0*1 9*100 0*13 1*11 21*3 17*14 16*4 20*24 0*1 1*20
21*3 17*14 16*4 20*24 0*3 1*8 21*3 17*14 16*4 20*24 0*19 8*6 9*8 0*15 1*2
0*14 9*80 0*15 2*1 0*8 25*21 0*6 6*3 2*12 0*10 6*3 2*12 0*4 2*27 6*3
2*12 0*4 2*1 0*15 4*23
```

The 4,595 captured level-12 inputs from the live route above expand
in the same way. Prepare a clean level-12 observer with `--pose 50
--health 12 --capture 4571 4594`. These are the observed input samples
through the level request. The recorded live run chose its combat
inputs from the observed actors.

```text
2*3 0*3 2*21 0*10 1*12 5*3 1*14 0*11 1*3 0*13 20*35 0*16 20*35 0*17 2*3
0*3 4*4 0*55 1*3 0*3 20*35 0*17 2*3 0*3 6*4 2*6 0*9 18*4 0*9 18*4
0*5 1*3 0*3 4*4 0*15 2*3 0*3 4*4 0*15 1*3 0*3 4*4 0*15 17*13 0*1
5*4 1*12 0*14 1*6 5*3 1*14 0*9 17*13 0*1 17*13 0*1 2*3 0*3 20*35 0*19
1*3 0*3 17*13 0*1 5*4 1*12 0*18 32*2 0*4 32*2 0*4 32*2 0*4 32*2 0*4
32*2 0*4 32*2 0*4 32*2 0*4 32*2 0*4 32*2 0*4 32*2 0*194 1*3 0*1 8*9
0*10 2*9 6*3 2*14 0*11 1*6 21*3 17*14 16*4 20*24 0*5 20*35 0*17 22*4 18*14
16*4 20*24 0*6 20*35 0*19 2*21 22*3 18*14 16*4 20*25 0*10 17*13 0*1 21*4 17*14
16*4 20*25 0*8 1*3 0*13 2*3 0*3 20*35 0*19 20*34 0*20 2*3 0*12 8*11 0*11
1*6 0*14 5*4 1*12 0*14 1*12 0*11 2*6 0*14 1*6 21*3 17*14 16*4 20*24 0*9
24*11 16*10 17*8 21*24 0*9 16*26 0*1 2*6 6*3 2*14 0*12 8*7 9*8 0*14 2*6
22*3 18*14 16*4 20*24 0*11 20*35 0*19 20*34 0*20 20*34 0*20 20*34 0*20 2*12 0*11
6*4 2*12 0*18 2*12 22*3 18*14 16*4 20*25 0*6 18*4 0*13 2*15 6*3 2*9 10*20
0*16 24*11 16*10 17*8 21*25 0*4 17*13 0*1 2*6 6*3 2*14 0*42 32*1 0*6 1*1
0*10 4*2 0*9 4*2 0*15 4*2 0*9 4*2 32*1 0*9 4*2 32*1 0*6 4*2 0*1
32*1 0*7 4*2 32*1 0*6 4*2 0*1 32*1 0*7 4*2 32*1 8*11 0*8 2*21 0*10
2*6 6*3 2*14 0*14 2*3 0*13 1*12 5*3 1*14 0*13 1*12 0*18 2*6 0*49 1*6
0*11 9*71 0*6 32*1 1*26 4*2 0*1 1*12 0*2 4*2 32*1 1*1 0*2 1*21 4*2
0*1 1*5 0*2 32*1 0*2 1*14 0*3 32*1 4*3 1*8 4*2 0*1 1*6 0*2 4*2
32*1 1*1 0*2 1*13 4*2 0*1 1*6 0*4 32*1 4*3 1*14 4*2 32*1 1*1 0*2
1*1 4*3 1*4 4*2 0*1 1*6 0*4 32*1 0*2 4*1 17*4 0*2 17*4 0*9 1*12
0*11 1*12 0*11 1*15 21*3 17*14 16*4 20*24 0*3 1*21 5*3 1*14 0*6 1*21 0*2
1*3 0*1 8*8 0*11 8*7 9*9 0*7 8*6 9*8 0*1 8*6 9*8 0*1 8*6 9*8
0*9 32*1 0*1 4*1 0*5 1*2 0*7 32*1 0*7 1*2 0*151 8*11 0*8 17*13 0*1
17*13 0*1 8*7 9*9 0*7 1*40 0*46 21*3 17*14 1*5 9*75 0*2 4*1 0*3 32*1
0*4 32*1 0*3 2*2 0*3 2*2 0*4 2*2 0*3 32*1 0*4 32*1 0*4 32*1 0*2
1*8 0*4 32*1 0*2 1*8 0*3 4*2 0*1 1*29 4*2 0*1 1*5 0*1 32*1 0*2
1*8 8*11 0*8 17*13 0*1 17*13 0*1 8*7 9*9 0*7 1*20 0*7 24*10 16*10 17*8
21*13 1*9 21*2 0*15 1*23 0*4 22*3 18*14 16*4 20*24 0*17 20*34 0*18 20*34 0*1
20*34 0*11 2*12 22*3 18*14 16*4 20*24 0*13 20*34 2*165 0*12 4*1 0*12 4*10
```

For the level-13 lower crawl use the same expansion with the following
counts. Prepare the guest for level 13 with `--pose 15 --health 4
--capture 195 280` and replay its trace on Windows with `--health 4`.

```text
1*8 0*12 22*3 18*14 16*4 20*24 0*3 8*6 9*8 0*11
1*14 21*3 17*14 16*4 20*24 0*12 1*5 5*2 8*5 9*100
0*12
```

For the room-16 impact, append the following samples to that tape and
change the capture range to 413–426 in both games.

```text
21*3 17*14 16*4 20*24 0*6 17*12 0*1 25*12 8*15 0*28
22*3 18*14 16*2
```

To capture through 449, append `16*1 20*22` and extend the same
capture range in both games.

Compare each frame from `max(0, X - 100)` to `min(510, X + 75)`
horizontally and from 120 to 340 vertically. At contact use
`--mask-crop 424 359 120 510 340`.

For the complete original level-13 run, use the standard observer
with `--pose 15 --health 4` and expand the following 3,152 samples
into its `tape.txt` as above. The guest runs the native altar and
clock with no supplied admission. The last update requests level 14
at 4/4. Use `replay 13` with `--health 4` to reproduce the remaining
Windows differences from this trace.

```text
1*8 0*12 22*3 18*14 16*4 20*24 0*3 8*6 9*8 0*11 1*14 21*3 17*14 16*4
20*24 0*12 1*5 5*2 8*5 9*100 0*12 21*3 17*14 16*4 20*24 0*6 17*12 0*1
25*12 8*15 0*28 22*3 18*14 16*4 20*24 0*20 1*5 0*15 24*10 16*10 17*8
21*24 0*27 4*3 0*16 8*6 9*8 0*121 1*20 0*121 1*5 5*3 1*14 0*16 20*34
0*28 20*34 0*18 5*3 1*12 0*4 21*3 17*14 16*4 20*24 0*9 2*5 18*17 16*6
20*24 0*10 20*34 0*18 22*3 18*14 16*4 20*24 0*2 20*34 0*17 20*34 0*22
21*3 17*14 16*4 20*24 0*5 1*2 0*14 1*25 5*3 1*14 0*1 20*22 0*11 1*9 21*3
17*14 16*2 20*37 0*14 1*5 0*11 32*1 0*57 32*1 0*1 32*1 0*15 32*1 0*1
32*1 0*15 32*1 0*1 32*1 0*27 32*1 0*1 32*1 0*11 32*1 0*1 32*1 0*15 32*1
0*1 32*1 0*9 32*1 0*1 32*1 0*9 32*1 0*1 32*1 0*17 32*1 0*1 32*1 0*33
32*1 0*1 32*1 0*9 32*1 0*1 32*1 0*1 32*1 0*1 32*1 0*9 32*1 0*1 32*1 0*11
32*1 0*1 32*1 0*1 32*1 0*9 32*1 0*1 32*1 0*9 32*1 0*1 4*2 0*3 8*40 0*8
1*44 0*11 32*1 0*1 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*5 32*1 0*1 32*1 0*15
32*1 0*1 32*1 0*15 32*1 0*1 32*1 0*19 32*1 0*1 32*1 0*5 1*1 0*11 32*1
0*1 32*1 0*15 32*1 0*1 32*1 0*7 1*1 0*7 32*1 0*1 32*1 0*1 1*1 0*3 1*1
0*3 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*3 1*1 0*5 32*1 0*1
32*1 0*7 1*1 0*7 32*1 0*1 32*1 0*15 32*1 0*1 32*1 0*3 1*1 0*3 1*1 0*3
1*1 0*3 1*1 0*45 32*1 0*1 32*1 0*9 32*1 0*1 4*2 0*8 32*1 0*1 32*1 0*21
32*1 0*1 32*1 0*13 32*1 0*1 32*1 0*29 32*1 0*1 32*1 0*11 32*1 0*1 32*1
0*23 32*1 0*1 32*1 0*11 32*1 0*1 32*1 0*29 32*1 0*1 32*1 0*11 32*1 0*1
32*1 0*3 1*1 0*3 8*1 1*87 5*3 1*19 5*3 1*36 0*264 2*14 6*3 2*14 0*12
2*23 22*3 18*12 20*18 0*12 2*87 22*3 18*14 16*4 20*24 0*4
```

The complete paired comparisons and the remaining checkpoints and
foreground masks are in progress.

The room-cut regression rejects the earlier build at room 1, X 509.
Its blocked-cut control retains that position. The 182 focused tests
passed. Shared-desktop discovery exercised 4,997 cases in sequential
groups, with 13 skips. One test reported that the regenerated recovery
catalog was missing the new index entry. After regeneration its
entire 350-case group passed.

The closing-gate regression rejects the previous no-contact result
at X 473. It also checks the open phase, a true first crossing and
the retained protection after the anchor clears. Shared-desktop
discovery exercised 4,998 cases with 13 skips and no failures.
The first four groups were repeated after the final change to the
gate sample and all passed again.

The Birdhead landing and room-16 wall regressions reject the previous
poses 229 and 103, respectively. The focused run exercised 274 tests
with one skip. Full shared-desktop discovery exercised 5,000 cases
in sequential groups with 13 skips and zero failures. The tests include
the four hostile Windows routes, the Shadow reunions and exits, the
level-13 Flame approach, and the level-14 palace and campaign routes.

The hanging cut and horizontal velocity checks reject the previous
room and speed. The new save round trip preserves the two-update
delay and uses zero for earlier snapshots. The 252 focused cases
passed. Full shared-desktop discovery exercised 5,003 cases with
13 skips and zero failures.

The room-8 wall-step regression rejects both earlier results:
the immediate transition to the step and the repeated step with
Forward still held. The 211 focused cases passed. Full
shared-desktop discovery exercised 5,007 cases in sequential
groups, with 4,994 passes, 13 skips and zero failures.

The room-8 vertical-jump regression rejects the earlier run at
X 156 in place of idle. The 212 focused cases passed. Full
shared-desktop discovery exercised 5,008 cases in sequential
groups, with 4,995 passes, 13 skips and zero failures.

The grip regression rejects the earlier timer value of 12 on
the first hanging update. The level-12 gate route uses a slightly
earlier Up after room 8 and still opens the three gates permanently.
The peaceful level-13 route shortens its approach to the gap in
room 13 and still reaches both the altar and the stairs. The 224
focused cases passed. Full shared-desktop discovery exercised
5,009 cases in sequential groups, with 4,996 passes, 13 skips
and zero failures.

The stair-approach regression fails independently when either
of its two idle frames is removed. Shared-desktop discovery
exercised 5,010 cases in sequential groups, with 4,997 passes,
13 skips and zero failures.

The forward-jump regression rejects the early pose 67 at update
44. After retiming the two affected routes, 85 focused cases
passed, including the Flame, voluntary Shadow and finale routes.
Shared-desktop discovery exercised 5,011 cases in sequential
groups, with 4,998 passes, 13 skips and zero failures.

The negative-drawing-point regression rejects the previous 918-pixel
Prince mask at update 164. The renderer keeps opening-scene actor
adapters compatible. After that compatibility correction, the complete
shared-desktop suite exercised 5,012 cases in sequential groups, with
4,999 passes, 13 skips and zero failures.

The two held-input assertions fail independently when the respective
standing update is removed. The retimed Windows routes and the Shadow,
Flame and finale paths passed 76 focused tests. Shared-desktop discovery
exercised 5,013 cases in sequential batches, with 5,000 passes,
13 skips and zero failures.

The close Birdhead regression rejects SEQS 57 at X 426 in place of
SEQS 86 at X 423. The focused run exercised 423 cases, with 422
passes and one skip. Shared-desktop discovery exercised 5,014
cases in sequential batches, with 5,001 passes, 13 skips and
zero failures.

The hard-landing regression rejects the old untouched plate at
X 292. The level-11 human continuation after reunion now reaches
the exit at 2/4 on the soft descent. The 223 focused tests pass,
including the Shadow, Flame and level-14 routes. Full shared-desktop
discovery exercised 5,015 cases in sequential batches, with
5,002 passes, 13 skips and zero failures.

The new stop and jump regressions reject the early turns and
jumps. The level-11 rock test rejects the immediate fall at X 391
and observes the original pose 50 at X 385 instead. The level-13
hostile route starts its room-11 jump three updates later and
continues through the Flame and level-14 handoff. The 290 focused
tests passed, including Shadow, Flame and the finale. Shared-desktop
discovery exercised all 5,018 cases in sequential batches, with
5,005 passes, 13 skips and zero failures.

The checkpoint regression follows the walking route into level 12's
room 2 and rejects slot 2 on both the crossing frame and pose 56.
The input regressions cover the wall-stop poses, cautious handoff,
and the Forward+Up chord while braking. The 137 focused tests
passed, including the Shadow and finale routes. Shared-desktop
discovery exercised all 5,022 cases in sequential batches, with
5,009 passes, 13 skips and zero failures.

The jump-recovery, vertical bump and draw-input regressions passed
with the Shadow, Flame and final-level routes in a 408-test focused
run. Shared-desktop discovery exercised 5,024 cases sequentially,
with 5,011 passes, 13 skips and zero failures.

The cautious-step, replay and sword-wake changes passed all 121
focused tests in the research checkout and 104 on primary. Full
shared-desktop discovery exercised 5,028 cases, with 5,015 passes,
13 skips and zero failures.

The sword-flicker and landing-turn regressions passed 123 focused
tests in the research checkout and 106 on primary. Shared-desktop
discovery exercised 5,030 cases, with 5,017 passes, 13 skips and
zero failures.

The Shift and flask regression checks both the held Shift after a
climb and the fresh Shift with Right and Up. The level-11 human
and Shadow-to-human tapes use a fresh press after climbing. The
Temple route, controls and potions selection passed 143 tests.
Another 104-test run covered the Shadow wall, Flame and final-level
regressions. Full shared-desktop discovery exercised 5,031 cases
with 5,018 passes, 13 skips and zero failures.

The plate-noise and stationary-generator regressions reject the
Birdhead's early draw in room 26 and early spawn in room 11. The
Shadow route retains its original steps through reunion and
uses a closer sword approach in the subsequent human duel.
The 393 focused cases passed. Shared-desktop discovery exercised
5,033 cases, with 5,020 passes, 13 skips and zero failures. The
complete level-10 tape still matches all 558 actor samples and
all 46 stair-approach masks.

The closing-gate regression rejects the earlier SEQS 10 at pose 141.
Drawing tests reject the one-pixel error at foreground positions 3,
15 and 27 and require the tighter floor-buffer clip. The focused run
exercised 493 cases with 492 passes and one skip. Full shared-desktop
discovery exercised all 5,035 cases in sequential batches, with
5,022 passes, 13 skips and zero failures. The level-10 tape was replayed
again with all 558 actor samples and 46 stair masks matching.

The reinforcement regression rejects the early countdown when the
anchor has cleared the generation column and the foot still occupies
it. The focused run exercised 316 cases with 315 passes and one skip.
Shared-desktop discovery exercised 5,036 cases, with 5,023 passes,
13 skips and zero failures. Separate Windows entries still reach
the stairs on all four Temple levels, including the Flame in level 13.

The hard-landing run correction passed 249 focused cases, including
the Shadow, Flame and final-level routes. Full shared-desktop discovery
exercised all 5,036 cases in sequential batches, with 5,023 passes,
13 skips and zero failures. A fresh Windows playback matches all
558 level-10 actor samples. The complete shared level-13 tape still
requests level 14 on update 3054 with 12/12 and checkpoint 1.

Combining the correction with the updated level-14 menus added ten
discovered cases. Full shared-desktop discovery then exercised 5,046
cases in sequential batches, with 5,033 passes, 13 skips and zero
failures.

The crouch-rise regression rejects the skipped idle on the held
cautious step in level 11. The ordinary room-28 descent and the
level-12 genie route retain their results after holding Right for
one more sample. The 250 focused cases passed across the Temple,
Shadow, Flame, level-14 and revival modules. The complete level-10
shared run still matches all 558 actor samples. The complete
level-13 shared run still exits on 3054 with 12/12 and checkpoint 1.
It also matches the crouch rise at update 535 in room 1.
Full shared-desktop discovery exercised 5,047 cases in sequential batches,
with 5,034 passes, 13 skips and zero failures. These runs include the
Shadow, Flame and final-level regressions.

The held-jump wall-stop regression rejects the original Windows result
of X 89 and pose 16 with a jump that had already struck the wall.
The ordinary and post-Shadow level-11 routes retain their exits. The
level-12 genie route retains the potion and gate assertions after the
wall-stop idle is allowed for. The 251 focused cases passed. Full
shared-desktop discovery exercised 5,048 cases in sequential batches,
with 5,035 passes, 13 skips and zero failures. The complete shared key
tapes for levels 10–13 were verified in Windows and the original.
The Shadow reunion and crush, Flame and level-14 regressions passed
within that test coverage.
