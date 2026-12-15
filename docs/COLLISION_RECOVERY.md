# Macintosh Rooftop Collision Recovery

The preserved Macintosh executable and resources are the behavioral reference.
This is the first playable terrain subset, not a complete collision engine.
The earlier animation-only mode and all Mini vMac packs are unchanged.

## Map And Coordinates

`pop2/terrain.py` reads tiles and room links directly from `LEVL:2000`:

- Tile kinds: room * 60, 30 big-endian words per room.
- Foreground/background modifiers: `0x780 + room * 120`.
- Room links: `0x2080 + room * 8`, left/right/up/down; native zero means no link.
- Start room/tile: `0x2198` / `0x219a`.

Native room numbers are one-based; runtime room indices are zero-based.
The opening is native room 4. Its left exit leads to room 2, then 3, then 1.
Tile lookup traverses vertical links before horizontal links, rather than
inventing solid walls at every viewport edge. Room scenery uses the same map
reader, original Rooftops assets and separate foreground layer.

`SetCharFloor`, CODE:4 `0x31fa`, gives row * 120 + 106. `GetRow` at `0x3afa`
uses signed division with truncation toward zero. Tile columns retain the
native `GetCharCol` conversion rather than simple sprite X / 51.

## Implemented Player Rules

- `GetFCharX`, CODE:4 `0x3a72`: the supporting foot is determined by the
  current FRAM offset and its lower six flag bits, with facing applied.
  Testing only the actor anchor makes gap jumps fail at the wrong position.
- `CheckFloor`, CODE:4 `0x35ba`: only FRAM flag `0x40` enables ground testing.
  Airborne jump poses must not fall merely because a gap is underneath them.
  Existing sequence-driven jump offsets remain unchanged on flat ground.
- `StartFall`, CODE:4 `0x4cbe`-`0x4d90`: supported ordinary run/jump/sword
  poses select their corresponding fall sequence and advance the floor row.
  New commands cannot cancel a fall.
- CODE:4 `0x4ca8`-`0x4cb2` clears the drawn-sword flag on fall entry, before
  those pose-specific branches. This lets a retreat off a ledge use the normal
  Shift catch controller; retaining sword mode incorrectly blocked the catch.
- The preparation at CODE:4 `0x4b16` now aligns ordinary falls using the old
  pose's supporting foot and cached column. It checks floor/wall cells ahead,
  behind and above, applies the source 17/34-pixel thresholds, and when needed
  lowers the anchor to the new row's Y=120*row before selecting the fall pose.
  This is the physical preparation, not the rendering/occlusion rule. It is
  not a sprite-wide wall clamp or a special opening-room offset.
- `Move`, CODE:4 `0x341a` / `0x3464`: gravity adds 6 per simulation frame,
  capped at 63; horizontal velocity applies in animation state 4.
- `Falling`, CODE:6 `0x00a6`, and `HitFloor`, `0x0280`: landing is checked
  in states 4/9. Speed below 50 selects soft landing (`17`, or `63` armed);
  50-62 selects hard landing `20` and one life of damage; 63 selects fatal
  landing `22`. Falling beyond absolute Y=730 without a lower room is fatal,
  except in the two harbor water rooms, where RoofWatchOpps owns the death delay.
- `GetLeftBarr` / `GetRightBarr`, CODE:4 `0x541a` / `0x547c`: the full-wall
  case uses the recovered DATA offsets. A swept body check prevents crossing
  the wall between frames, including horizontal drift during a fall. The
  supported low grounded bump uses `46`/`47`; unsupported/high contact uses
  `45`. Armed front/rear contact selects `64`/`65` respectively.
- `CutChar`, CODE:6 `0x4918`: supported horizontal exits use the cached
  facing-dependent bounds, including the sword extension, not the center.
  The [throne grille replay](research/throne-grille.md) corrected the omitted
  extension and first-draw contact history. A linked screen change
  rebases X by 510 without restarting the current animation or velocity.
  The native rectangle's right edge is exclusive; the sprite helper's right
  edge is inclusive and is converted before testing. Left-facing left exits
  use left<=-16; right-facing left exits use exclusive right<=-1. Using the
  opposite bounds caused a jump into room 5 to cut back into room 4 on the
  following pose. CODE:6 `0x4a26`-`0x4a62` also excludes poses 110-119,
  135-162, 166-168 and animation state 7 from horizontal cutting.
  Since the 2026-11-10 temple report, the port additionally admits the
  Prince's completed SEQS 57 retreat at ready pose 158/mode 1: host key
  repeat could otherwise restart it before native-eligible idle 170 and
  starve the camera until a wall interrupted the loop. This is an explicit
  port input accommodation, retaining the original facing/sword bounds;
  other protected poses, wound states and NPCs keep their existing rules.
  Downward coordinate transfer uses a 365-pixel clip and three tile rows.
  Full native vertical viewport-cut timing is not implemented yet.
  Falling exits now include CODE:6 `0x4dac`'s neighbor entry-tile check (pose
  102 uses row-1), and the downward-priority rule at `0x49ce`: at Y>=440 with
  a lower link, or Y>=440+sprite height without one, do not switch sideways
  into another room. A deliberate step after the warning can still fall and
  die in the opening room. Ordinary airborne exits and the right-hand secret
  room remain available; there is no blanket ban on room changes while falling.

Player Shift steps now use the ordinary subset of `GetBarrDistances`, CODE:4
`0x5eae`-`0x5ffa`: inspect the supporting foot's current tile and its immediate
neighbor, with linked-room lookup. Gap/loose/plate distances use `GetFCharDist`
at `0x3a92`; ordinary wall types use the body's barrier distance and the DATA
offsets. Tiles 23/24 keep their native asymmetric current/next-tile distances.
A gate is a barrier only while the gate collision 4:5b0e blocks, in every
environment (the desert's below phase 19), and a barrier 51 or more away
reports the clear 42 ([gate barriers](research/gate-barrier-distances.md)).
Clear floor returns 42 before `DoStepFwd` reserves four pixels, producing a
38-pixel step (SEQS:40 plus two pixels). The earlier isolated no-guard test
retains its previous 42-pixel step. NPC patrol bounds still use the older scan.

GenCtrl CODE:6 `0x11a0`-`0x11d6` also calls DoStepFwd without Shift: a fresh
forward press with barrier type 1 and distance strictly below 27 selects the
short step rather than run acceleration. Ordinary gaps do not use this branch.
The source Collide tail at 4:`0x64f6`-`0x6532` distinguishes front sword bump
64 from rear bump 65. Selecting 64 for both sides moved a retreating Prince
farther into the wall. After loading the response pose the port also checks
its new body bounds; this second sweep is an explicit safeguard until the
full native collision-buffer/GetCharEdges pipeline is translated.
PutSwordAway (6:2594) clears sword mode before its first pose, while the
Python sheath lock persists until completion. CheckCollide1 (4:551a/5586)
therefore ignores a rear barrier during grounded sheathing, instead of
aborting it as an armed rear bump. Armed contacts still check both sides;
the existing port sweep also keeps both sides during a fall. CheckBarr's
mode-7 exclusion (4:4e46) bypasses the wall sweep for a standing turn.
Changes in sprite width cannot replace that turn with a collision response.

The 23:31 recording exposed a separate host input-state error after wall
contact: clearing jump_started_for_press let releasing the already-used Up
key enqueue another jump through the short-tap fallback. A wall event now
keeps that consumed-press flag until release, while still clearing the
buffer and jump-repeat permission. Fall/death resets are unchanged. Tests
exercise both chord orders, both wall sides, four release timings, a held
chord and a genuinely fresh press after recovery. This lifecycle correction
does not change native collision poses or imply native key consumption is
fully translated.

`DoStepFwd`, CODE:6 `0x12fc`-`0x1324`, supplies the missing caution behavior:
insufficient clearance selects SEQS:44 once and clears the native caution
state. Its poses 121-126, 86 and 116-119 probe the edge and return to the
original X; the next explicit attempt selects SEQS:42 and can fall. Holding
the first press cannot automatically confirm that warning. Solid barriers do
not trigger the probe, except kinds 12/13 as in the native test. The warning
and distance rules are covered for loose/plate kinds, but dynamic floor/gate
events, type-4 gate openness and all special-level barriers remain unported.

At the opening's right gap, the idle supporting foot at actor X=411 gives
distance 21; a short step reaches X=428, leaving distance 4. This is farther
than the former geometric tile-edge stop at X=404. No new floor height offset
was added: the warning's original FRAM records supply their own -1 Y offsets.

Sword drawing and automatic turns also need terrain checks before selecting
their animation. DoKidEngarde (CODE:6 `0x1f04`-`0x2154`) reserves 56 pixels
when drawing toward an immediate obstruction (gap, wall, loose floor or
blocking gate), using `GetBarrDistances`: supporting-foot distance for gaps,
body/barrier distance for solid walls. With the cell behind obstructed too,
in the desert or in animation mode 4 it refuses the draw; see
[gate barrier distances](research/gate-barrier-distances.md). The turn routine at CODE:6
`0x26dc`-`0x276c` checks the next two tiles, reserves 84 pixels and applies
the original extra allowances for drawing pose 207 and hurt sequence 94.
These facing-relative adjustments happen before `SEQS:55` / `127`; the
resources' poses and offsets are unchanged. Previously, drawing then turning
immediately after the opening moved the Prince off the roof. Neither a
screen-wide clamp nor an exemption from falling is used to fix that case.

GenCtrl's ledge-release helper (6:1a84-1b7c) tests IsLandOnable on the
supporting-foot cell and the cell behind. Ordinary wall/floor combinations
select SEQS:11, with relative offsets -23 (current wall), -12 (floor behind),
+10 (floor underfoot), or zero (both floor). No landing support selects
SEQS:23, retaining the -23 adjustment when the current cell is a wall.
The normal animation tick consumes the first pose exactly once. When both
cells satisfy native IsSpace, DoJumpHang (6:1b7e-1bbc) previews AnimChar:
a next pose less than or equal to the current pose selects SEQS:99, otherwise
SEQS:23. The preview uses an isolated sequence state, without consuming
positions, callbacks, sounds or queued events. The original sequence data
then supplies each release's different horizontal offsets and velocity.
Wall/supported releases keep the existing SEQS:11/23 offsets; they do not
use the swing-phase selector.

Execution of the original release routine matches 86 swing/support cases
across both facings. Integrated cavern regressions follow the actual room
5-to-6 and 18-to-20 links (one-based labels): the ordinary initial descent
selects 99 and lands on the intermediate platform rather than falling past
it. Later releases can legitimately choose 23 at a different swing phase.
The rule is shared across rooms, not a room-specific landing correction.
Real-key scene regressions compare turns, drawing, post-retreat sheathing
and wall release against the original resource interpreter; tile decision
boundaries are checked in both facings.
Gate-specific and full wall-distance drawing branches remain unported.

## Actor Occlusion And Reinforcement Control

The old flattened foreground was pasted over every actor regardless of floor.
That erased parts of a sword-retreat fall with the previous row's parapet,
even after the fall preparation moved the Prince into the next row.
`pop2/render_opening.py` now retains each foreground piece's tile row and derives
actor masks from the same/lower rows; `pop2/scene_prototype.py` applies that mask
to each actor, sword and hit effect separately. The scenery image is unchanged.
Grounded actors retain parapet occlusion. Falling actors are not erased by an
upper row's ledge. CODE:23 `DrawRoofLedgeInBack` at `0x05a2` is the recovery
reference for floor-sensitive layering. This mask is a limited rooftop
representation: the full native DrawRoofFloor/ClipChar predicates and all
special-pose overlaps are not yet complete, so it is not certified pixel parity
for every fall, grab or climb.

Normal floor occlusion covers every overlapping floor piece, not just
DrawForeImg's two indexed cells. MarkPeelForeBufs 3:0428 calls
MarkBufsForRect 5:19f8 to mark the actor rectangle's foreground cells.
Restricting a wide attack pose to the supporting foot's two cells exposed
the forward foot through the next parapet. Near facade pieces cover the actor
rectangle; climbing retains its native partial-floor redraw.

For the Prince's controlled descent/climb, the user subsequently requested an
intentional [ledge occlusion improvement](research/ledge-occlusion-improvement.md).
Poses 135–144 in SEQS 68/10 now use the slab's full intersecting alpha below
the support line, preserving hands/feet on top and feet below its underside.
The original partial redraw remains the reference, not the visual target for
this explicit port exception; other actors and sequences retain their rules.

DrawRoofDecoration 23:`0x018e`-`0x0242` uses DATA tables at A5 cca8/ccea.
All eleven shape/offset/pass entries are now used, including decoration
modifiers in empty tiles. These supply the previously missing right-hand
cornices/corners. Pass-1 pieces belong to foreground; pass-5 pieces stay in
back. The full conditional redraw pipeline is still incomplete. Guard
bodies now pass their actual state/bounds/FRAM record into per-actor masking,
as the Prince already did. This does not certify exact corpse visibility
at a different death position; see the explicit pending item in
`RECOVERY_INDEX.md`.

The additional DrawRoofFloor helper at CODE:23 `0x0614`-`0x06c6` tests the
Prince's bounding rectangle against the roof-ledge SHAP rectangle. Modes
3/4/6 and actions 91/80/81/136 can suppress that ledge's foreground occlusion;
sequence 68 explicitly vetoes this exception. The renderer translates this
predicate for the Prince and his hit effect only. Actor bounds have inclusive
right/bottom coordinates; the image rectangle is exclusive. The room texture
and the remaining foreground pieces do not change.

The incoming guard's AutoCtrl must run even when no same-floor combat target
is eligible. Previously `choose_guard_action` returned before the unarmed
controller, leaving the run loop active after the Prince fell. CODE:4
`0x0674`-`0x06d0` checks the floor and selects braking sequence 101; the
player-death branch at `0x0766` does the same. The supported controller now
brakes when the player leaves the floor/room or dies and completes the return
to standing sequence 77. Target eligibility remains separate from updating
the NPC's own control state. The later pursuit implementation supplies a
rebased target in a visited neighboring room. A different floor selects braking
unless the guard's generator explicitly permits the player's alternate row.
See `AI_RECOVERY.md` for the supported NPC terrain paths.

## Supporting-Foot Wall Correction

CODE:4 `0x3982` is now translated for ordinary rooftop actors. CheckFloor
calls it when a grounded supporting foot enters a wall. Falling at CODE:6
`0x0156`-`0x0174` calls it before the floor-height comparison, except during
sequence 15. It uses the current foot's edge distance and the facing-neighbor
tile: subtract 51 if the distance is >=18 or the neighbor is a wall,
otherwise add 18, then apply that offset in the facing direction and reload
the supporting tile. Sequence mode 4 and actor type 11 bypass the correction.
The special level-6/room-3 exception is outside this rooftop subset.

Previously a stationary falling actor was never corrected by the swept body
test, and a wall under a grounded foot was treated as support. This missing
rule affected the walls beside the gap in native room 1 (prototype index 0,
the two tan buildings). Both sides now use the per-pose correction rather
than allowing a wall to become a landing floor. Body sweeps also distinguish
GetBarrCode's short-pose type-7 barrier and thin type-2 wall offsets.

## Native Ledge Controller

The default terrain scene now replaces the old experimental hold with these
ordinary native branches:

- StairClimbing, CODE:6 `0x0ece`: an empty tile behind a grounded Prince,
  a real supporting tile and supporting-foot distance >=11 select `SEQS:68`.
  Its pre-offset is `(distance - 38)` in the facing direction. The Prince
  backs down facing the building; Down alone initiates it.
- DoJumpUp, CODE:6 `0x1610`-`0x1bbe`: the upper current tile must be empty,
  and the upper forward tile must be a real floor rather than a wall. The
  `(distance - 21)` alignment selects `SEQS:24`, then 9/210.
- Catch, CODE:4 `0x37ca`-`0x3928`: a nonzero modifier (Shift or Ctrl held,
  4:37cc), vertical velocity <60 and relative
  Y in [-48, 3) permit the original 17-pixel look-behind tile check. A real
  ledge selects 15 and aligns using its first caught pose 80; an empty pair
  of cells can never hold the Prince. The original grip delay is 12 ticks.
  After the toward-ledge release selected as `SEQS:99`, `4:3882-3894`
  applies another seven facing-relative pixels before testing the tiles:
  the look-behind is 24, not 17. This uses the selected/source sequence,
  which remains 99 after the animation links into the generic fall loop 12.
  The away release 23 and ordinary falls retain the 17-pixel test.
- GenCtrl, CODE:6 `0x18e0`-`0x1998`: Up selects 10 after the grip delay,
  before testing Shift release. Otherwise hanging actions 87-99 fall through
  23 when Shift is released or sequence 210 sets mode 11. A wall under the
  supporting foot selects 25 only outside animation mode 6 (6:1926-1938).
  SEQS:25 sets mode 6 itself, so its six poses 92/93/93/92/92/91 finish once
  and -23 holds 91. The earlier every-tick restart at 92 missed this guard.
  A left-facing gate still reselects 25 independently of mode. Ordinary wall
  holds do not expire; free-air grip expiry comes from sequence 210, not a
  guessed number of seconds. Ship/other special-level exceptions remain unported.
  The October 5 19:20 comparison exposed this state-selection error; matched
  climb poses retain the same five-tick cadence. Tests check the entire
  settling action list before asserting the stable hold, including both
  catch directions, so they cannot validate only a wrong stationary pose.
- Sequence row opcodes -3/-4 update the actual terrain row. Native climb
  10/235 reaches the upper floor; descent 68 reaches the lower row. The
  controller protects the approach/climb poses while buffering inputs during
  the climb for the next legal standing boundary.

## Jump Contact With Guards

FrameAdv 2:6c64-6daa supplies the ordinary unarmed bump. The exclusion at
6c96 tests actor type (af b2), not animation mode (af ba). Both standing and
running jumps use animation mode 1 and must still reach the contact check.
The ordinary distance limit is 24; SEQS:4 also accepts distances below 63.
The native opposing-facing correction adds 21 for a target ahead. Responses
retain native SEQS:46/47, immediate first-frame loading and their X offsets.

The port additionally sweeps same-room forward jump displacement through
that native interval. SEQS:3's 49-pixel step can otherwise skip both sampled
contact positions. This is an explicit port safeguard, not a recovered native
swept-NPC routine. Contact stops at the interval before applying the existing
bump response. It does not apply to ordinary running, retreating, armed or
ineligible actors, and it never treats a room-coordinate rebase as movement.
Integration tests cover both jump types/facings with a stationary NPC and
the live guard AI; boundary tests preserve the native exclusions.

The building junction is native room 10 (runtime 9), lower row 1. At X=240,
facing left, Up alone reaches the real upper ledge and climbs to row 0.
The lower join remains a continuous floor after a running wall bump; its
foreground is not treated as a hole. Conditional native rooftop clipping
is still only partially translated, so this is not a claim of every-pixel
rendering parity at every approach pose.

The October 5 00:35 video exposed why an end-state-only junction test was
insufficient. Collide 4:5826-584c distinguishes empty support (GroundBump,
5868, SEQS:45) from a solid-floor response (589e). A low unarmed solid-floor
bump calls SetCharFloor, clears vertical velocity and selects SEQS:46 for
poses 24/25, 40-42 or 102-106; ordinary running uses SEQS:47. The earlier
port always chose 45 and marked a fall, temporarily dropping the Prince
below the continuous lower floor before landing. The regression now checks
every tick of a prolonged wall approach, not just the recovered final pose.
The current body sweep also accepts the actual previous frame's bounds;
translating the new sprite backwards by anchor movement misses collisions
when its width/anchor changes. This remains a port body sweep, not the full
native collision-buffer implementation. Tests cover a changed sprite with
both moving and stationary anchors, and Up-only climb after a wall bump.

The October 5 22:09 screen-5 comparison exposed an exclusive-edge error
in that sweep. GetColDetData (4:53b8-53ca) marks overlap only when the wall's
right edge is greater than the body's left, not equal. Touching that edge
now allows the source short-step poses 124/131 to complete instead of
interrupting them with SEQS:47 and its backward offset. Leftward correction
places the body at the exclusive wall edge without reserving an extra pixel.
GetBarrDistFromFace (4:65d8-65ea) also requires the exclusive body-right edge
for right-facing step clearance; the Pillow last column is converted once.
Real-input regressions cover both directions at clearances 5-26. Recorded
Macintosh poses confirm the screen-5 short-step endpoint X=233 and the
legitimate repeated-tap bump/return endpoints 245/233. No screen-specific
position target or extra step-distance adjustment was introduced.

The October 5 22:27 crouch comparison exposed a different controller error:
the standing Down path, StairClimbing 6:0f4e -> 1068 -> 108a, chooses SEQS:50,
not the running path's 26 (6:125a). Their source displacements are 16 and 26
pixels respectively. At the same screen-5 anchor, 50 reaches pose 109 before
a released crouch rises; 26 hit the wall before that low pose and flashed a
standing bump instead. GenCtrl 6:06b4/099a permits a follow-up on the first
109, so an extra hold frame must not delay release or repeated crouched
steps. The original controller fix retained the bump when lowering or
rising against a wall. The port now lets both movements finish as
described below.

#### Temple wall during a crouch rise

The level 11 room 3 wall is kind 20 in LEVL 2010, middle row, column 2.
Facing right at scene X 110, SEQS 50 reaches pose 109 at X 126. On
release, SEQS 49 moves to X 129 for pose 110. Its exclusive right edge
is 130. The wall starts at 127. Both the Macintosh response below and
Windows v0.7 (`38752c46`) replace that rise with SEQS 47, pose 50 at
X 110. From X 98 the first contact is pose 113, with correction -2 and
pose 50 at X 108. From X 80 the entire rise clears the wall.

The bounded Macintosh check used `NativeGatePassage` with the original
level header (environment 2, level 11), room links, unarmed live Kid,
native facing 0, Y 226, supplied per-pose coordinates (scene X + 207)
and continuous collision banks. LoadFrame 4:2a72, SetupSword 3:0ac8,
GetCharEdges 4:5cbc, CheckBarr 4:4e34 and CheckCollide1 4:54da ran
with supplied SHAP header sizes, SectRect, zero float and no moving
rocks. The recorded Collide call (-3, -1) was replayed separately in
`NativeThroneResponse` at 4:5738 with the sampled actor, SEQS 49 cursor
5 and ReadCell 4:27ee for (3, 1, 1). The 4:589e path selected SEQS 47
and ran AnimChar 4:2c0c and LoadFrame with supplied resource handles,
memory-manager services and Kid FRAM/AFRM 25001. This checks contact
and response only. Native keyboard scheduling, full FrameAdv and
rendering were outside the probe.

The port deliberately lets the grounded unarmed Prince complete
SEQS 50 (poses 107–109) against a solid wall. The wall stops the forward
lean on each pose. In the bounded Macintosh check, starting at X 111
produced a standing bump on pose 109 and starting at X 118 produced one
on 108. In the port both now reach pose 109 at X 126. Landing, running
crouches and moving barriers keep their existing responses.

On release, the Prince completes SEQS 49 (poses 110–119). The port spreads the
same 16-pixel retreat across the remaining poses, reserving the normal
eight-pixel step at 116 for early contacts. A held turn can start on
the next update after 119, as in free space. At X 110 that is six
updates later than after the original bump.
The floor beside the wall must be kind 1, 3, 5, 6 or 14. A broader
trial changed the fall anchor by one pixel at four loose slabs, including
level 11 room 13 where the slab breaks before pose 119.
The room 3 tests in `tests/test_temple_playtest.py` exercise repeated
crouches on both sides, early and late contact, and a held turn. The
room 13 test checks the original fall at X 463. A landing also enters
SEQS 49 through pose 109. Applying this change to SEQS 17 landings
caused both level 11 routes to die in room 29. The room 29 regression
keeps the standing bump at X 161 and both routes reach the exit again.

Hidden scene checks used 35 starting positions per side in room 3 with
short and held Down, held turn and a brief Up during recovery. All 144
no-contact traces matched v0.7. In 136 contact traces the rise replaced
the bump. A separate 20-update placement check at 143 in-room wall faces
in levels 10–13 compared with `1629f62f`. After the floor restriction,
73 traces matched throughout and 70 changed the rise. All finished at the
same pose, X, row, room, falling and death flags as the base. These fixed
placements with peaceful opponents do not establish campaign timing.

The lowering check added 104 v0.7 comparisons at X 111–123 and mirrored
positions. Every case now reaches pose 109 without crossing the wall.
Repeating the 143 placements five pixels closer gave the same 73 unchanged
traces and 70 matching endpoints. In room 3 a vertical jump from X 98
lands at X 114. With the jump request at tick 0, pressing Down at tick
23 used to replace pose 109 with pose 50 on tick 25, exposing the Prince
to the slab. Down on tick 23 or 24 now reaches the low hold in time.
Starting on tick 25 still costs one life. The damage check itself is
unchanged. In the 99 jump trials from X 91–101, two late inputs at X 100
and 101 previously escaped damage during the bump's mode 5. They now
get hit like the other late inputs.

#### Stationary crouches at solid walls across levels

The same rule now applies in every environment. Only the environment
check changed. SEQS 50 still has to reach pose 109 to arm SEQS 49, and
the corrected front edge must meet a type-20 wall beside stable floor.
A running crouch, landing, loose slab, gate or crevice still uses its
previous collision response.

On rooftop screen 5 at X 248, video 22.27.53.32 and Windows v0.7
(`38752c46`) show the bump after pose 111. The port now finishes
110-119 and stops at the same X 242. At the short-step stop X 233,
v0.7 bumped on the first lowering pose and ended at X 247. The full
crouch now reaches X 226 and rises to X 242. The left edge stays at
or beyond X 225 throughout. A held turn can start immediately after
119, as it does away from the wall.

Fixed-position checks compared tapped and held Down and turn inputs
against `70b7db5a` and v0.7. All 108 unobstructed crouches at a distance
of 40 pixels matched both builds. In 635 of 1,592 trials the new rule
replaced a bump on stable floor with the complete motion. The other
traces matched `70b7db5a`. This scan includes unused room data.

Separate hidden scenes exercised both directions at four distances in
each level with peaceful opponents. The three playable beach rooms have
no such wall beside plain floor, so the level 2 check supplied a wall
in memory. All 112 trials completed the crouch and rise without crossing
the wall.

`tests/test_game_ui.py` covers descending, grip expiry, release, upper-floor climb,
an actual gap jump/catch/climb, absence of a catch on flat floor, input
protection, the building junction and the upper generated guard's landing.
It also exercises native pause-font rendering, both frozen actors, AI-clock
resume, aspect-fit scaling, fullscreen state and the in-game development menu.

## State And Testing

The current room's guards and reinforcement points load from the original
level data. Revisits retain their state; screen transitions retain player life,
held input and the current movement sequence. Curtain/glass effects stay in
the opening room and do not replay on return. New Game resets the world and opening.

Initial guards also retain generator word +0x0c (palette variant). The native
palette resource rule, CODE:6 `0x4210`, is CTBL=749+variant: the opening guard
uses 750, while room 5's variant 3 uses 752, with a light turban and red-brown
clothes. Sprite cache keys include the variant, including on revisits.
The missing-room physics sentinel is no longer rendered as a wall. Rooms
without an upper neighbor extend their top-row background through the
five-pixel viewport margin; room 5 no longer gets a spurious wall strip.

`tests/test_terrain.py` covers native coordinates and links, foot offsets, floor
flags, gravity, landing thresholds/damage, wall sweeps, left/right transitions,
room persistence, empty-room combat, gap jumps, reset, and flat-ground
animation regressions. Integration tests use the real hidden Tk renderer,
including opening, both guard defeats, sheathing and continuing to room 2
through input commands rather than teleporting past the encounter. Sword
regressions include pressing only Ctrl after the opening, turns at both sides
of a gap, linked-floor clearance and a buffered attack after the turn.
Fall regressions also check the corner alignment thresholds, first-pose
entry-row exception, the 440+height boundary, continuing both deliberate
step and sword-retreat falls through death without a false room change,
resetting afterwards, and jumping into the secret room.
Further regressions check both facing-dependent viewport boundaries, excluded
poses, continued simulation after entering room 5 without a reverse cut,
actual falling-body pixels in the renderer, and an incoming guard finishing
its brake after a sword-retreat fall and player death.
`tests/test_rooftop_pursuit.py` checks both sides of the two-building gap, including
wall correction before the next floor is reached without any horizontal
velocity, and native NPC jump/transfer/landing behavior.

## Remaining Scope

The player running-jump entry now translates `DoRunJump`, CODE:6
`0x1c50`-`0x1d3a`: anchor look-ahead 13, two forward tile checks, Prince
reserve 48, adjustment range -31 through 14, and late-jump rejection. The
arc is unchanged. Integration coverage crosses both consecutive rooftop
gaps using run/Up inputs and climbs the building after running to its wall.

`DrawRoofFloor`, CODE:23 `0x04c4`-`0x0546`, limits the extended ledge's
foreground strip to 22 pixels, with native room exceptions of 20, 19 and
17. The full slope remains in the scenery. Masks combine alpha by union,
so a transparent ledge cannot erase another foreground piece.

Foreground pieces are retained separately by their native tile column. `IndexChar`,
CODE:4 `0x4558`-`0x45b8`, uses GetCharEdges' drawn bottom/left in mode 1
(4:5dfa/5e10), and the physical row/supporting foot in other modes.
Modes 2/3/4/6 and poses 135-148 then offset one cell behind
(DATA b46a=+1, b46c=-1). The rectangle's column uses 5:48b0, not GetCharCol's
additional supporting-foot offset; a drawn row of -1 maps to 3.
`DrawForeImg`, CODE:3 `0x2598`-`0x26bc`, redraws that cell and its left
neighbor. That index alone is not the whole foreground redraw pipeline:
MarkPeelForeBufs also handles rectangles across the actor. The Prince's body
and impact layer use indexed pieces plus the near facade's foreground wall
SHAPs. Poses 135-144 also use the ten
original `ComputeHalfRect` rectangles from DATA b4ba for partial floor
redraws (`DrawHalf`, CODE:3 `0x3480`), translated by the 51x120 cell origin,
without adding the scenery's five-pixel margin. Neither sprite offsets
nor building textures are moved to conceal the rendering error. Remaining
barrier, actor-order, partial-redraw and special-level branches are incomplete.

The October 5 climb comparison additionally shows the upper roof's near
ledge covering the head and arm at pose 140 while the body stays visible
against the long shaded side. The old mask omitted that ledge until the
physical floor counter advanced, then attempted to compensate by covering
all overlapping pieces. Those overlap-only branches are removed. The
climbed roof stays eligible before the pose-141 row transition, using only
the selected near face and native ledge strip; unrelated upper walls are
not added. The existing pose/mode ledge-behind veto and partial floor strips
remain. Real-render tests assert that opaque sprite head/arm pixels become
scenery pixels, but the pants/foot on the shaded side remain sprite pixels.
Comparison PNGs in the temporary diagnostic directory show the before,
updated render and the same native-video pose; video resampling prevents
claiming exact source-pixel parity from that capture alone.

The five newer October 5 videos disambiguate the perspective: when facing
right and catching the left face of the right-hand tan building (room 0)
or palace (room 2), the original hides the body behind that facade. The old
test claiming that the whole body should remain visible was incorrect and
has been replaced. The facade's foreground SHAP alpha remains eligible
across the actor rectangle, not just the two indexed columns. Hanging poses
80/81 and 87-99 also retain the intersecting upper parapet. The near face
remains eligible for climb poses 135-140 before the floor row changes.
The newer screen-3/4 comparison exposed an error at poses 141-148: relying
on the partial redraw alone leaked hands and legs over the flat near face.
The r4 mask keeps overlapping near-facade floor/corner SHAPs in front for
right-facing climb poses, including the descent's reverse row transition.
Left-facing shaded-side climbing and the standalone half-redraw fallback
retain their separate rules. Actual input-driven ascent/descent/reclimb
tests check every emitted pose in both recorded rooms. Shaded side
artwork is still background. This is a video-verified rooftop approximation
of the foreground pipeline, not a claim that every native draw branch is recovered.

The subsequent `screen 3.mp4` / `screen 4.mp4` recordings isolated a separate
pre-catch failure in airborne poses 102-106. The physics row changes to 2
while the drawn body still intersects row-1 parapet/corner foreground; the
old mask dropped those pieces until caught pose 80. The r5 renderer keeps
intersecting flat foreground SHAPs in front during airborne modes 3/4,
independently of Shift or whether Catch succeeds. This also covers the next
row change in an uncaught fall. RoofLedge side strips retain their existing
overlap/back predicate; background pieces never join the mask. The rule is
geometric and shared between actors, with no room ID, takeoff X, or pose-102
special case. Physics, animation sequences and timing are unchanged.
An input-driven pixel regression failed before this correction and now
covers screens 3/4 at three starting X positions with early/late/no Shift,
checking every frame through climb or death. The native renderer is still
only partly translated: this extension is based on the observed facade
ordering, not a claim of recovering all original clipping branches.

Releasing SEQS:24 before the hold returns to the lower continuous floor,
but its landing/foot alignment can leave a sprite edge overlapping a wall
barrier. The sweep now also rejects further inward motion from that
overlap; movement out remains legal. Four release timings followed by 70
held Shift-step frames each verify the junction stays solid.

Ordinary EnGarde's too-close branch (CODE:4 0x0a82-0x0b1a) runs only at
ready pose 171. An advancable cell in front requests advance, except while
the selected sequence is retreat 57/104; this identity survives AnimChar's
continuation to idle 227. Otherwise an advancable cell behind
permits retreat. No supported cell behind means no voluntary retreat.
After a selected combat turn 60, 0x0b1e-0x0c08 instead checks the rear cell,
positive opponent distance, FRAM foot distance <=25, strike-range shortfall
<=17 and the second rear cell before choosing retreat or advance. See
[AI_RECOVERY.md](AI_RECOVERY.md#close-spacing-after-retreats-and-turns).
DoOppInput (CODE:6 0x2c90-0x2ca0) loads the anchor column before this decision;
LoadFrame (CODE:4 0x2a7c) computes the FRAM foot column later for CheckFloor.
Those columns must not be conflated. Real-resource AI/physics tests keep a
nonattacking player close in front for 240 frames from both gap edges, with
no guard fall. Wounded/parried retreat and native tumble/fall paths remain
unchanged; guards are not made immune to falling by an invisible boundary.

Returning to a neighbor can also expose an offscreen reinforcement before
it has seen the Prince and acquired `pursuing=True`. Generator corridor
checks now count that living actor's projected position as well as active
pursuers, without resetting its ownership, sequence or countdown. Native
side/floor/wall eligibility and death still determine when another guard
may spawn; this is not a global one-guard cap.

F3 exposes traversal-order screens 1-10 and the right-hand secret, with
fixed supported entry positions. It no longer exposes native room IDs,
floor selection or arbitrary X coordinates. Pause centers the original
font's visible ink in the 19-pixel HUD band. The long sheath's directional
bank reaches the standing gate at poses 51-52 (GenCtrl 6:0c32); its pose 50
is mode 5, which discards taps made during the sheathe, so only held keys
act there (corrected 2026-10-30; the host slot used to keep the taps). The
short sheath retains all five poses before locomotion without an idle gap.
For a pending or held Forward, the long sheath also uses the earlier pose-48
transition to SEQS:43 (GenCtrl 6:062c/1014), like the standing turn.

### Catch After Releasing A Ledge

The `second ledge.mp4` report exposed the missing `4:3882-3894` branch above.
In level 3 room 22, dropping after the first catch could incorrectly select
another `SEQS:15` on the lower, offset ledge. With the original source-99
look-behind, the first catch is unchanged and the later fall reaches the
lower floor instead. This is a shared rule, not a room or level exception,
and a genuinely reachable ledge can still be caught after release 99.

Executing the original Catch routine through its admission branch matched
11,304 portable cases across six real rooms, two rows, both facings, three
source sequences and 157 X positions. The diagnostic stops before the
successful catch's animation/sound side effects: it checks admission,
trial-X arithmetic and restoration of X after rejection, not complete
native animation timing. Resource-free regressions also exercise four
environment kinds, different rooms, release history, valid post-release
catches, unchanged ordinary falls, and height/velocity limits. The real-room
regression follows the collapse, first grip, release, attempted second grip
and safe landing through the actual scene controller.

The `mac correct.mp4` / `port bug.mp4` comparison exposed a missing Catch
alignment branch (4:38da-3928). After SEQS:15 loads pose 80, its supporting
foot may cross into the upper floor tile. IsFloor(GetBlock at row-1) then
subtracts 51 from the alignment distance. The third screen's right-facing
standing-jump catch now settles at X=281 rather than X=332, while the
already-tested catches that do not cross that cell boundary are unchanged.
The source's additional left-facing rooftop room-19 adjustment is translated
too. The floor check happens after loading pose 80, not using the earlier
airborne pose or the post-alignment foot.

A buffered vertical jump at a running-cycle boundary must not enter
DoJumpUp using the running frame's foot offset. GenCtrl 6:11e4-1242 routes
running poses through braking or DoRunJump, not DoJumpUp. The host now
brakes before dispatching that queued vertical jump; a grounded wall bump
can replace the brake without losing its pending Up. The one-command host
buffer remains a partial translation, not a native latch implementation.
Regression tests compare the complete climb trajectory and rendered pose
140 against a settled approach across 18 rapid-input timings. No scenery
mask or wall coordinate is changed for this correction.

Ordinary flat deaths now apply the source's post-first-pose alignment
(6:5524-5558 and 6:04aa-055a). A foot already over space moves back 36;
the adjacent empty tile then aligns the corpse to native distance 32.
This applies the native supporting-foot correction; settled-body visibility
is a separate rule below. The r12 ordinary tumble selection also uses
generator LIFE bit 0x80, the registered dead-NPC
bank count/Rnd(3), overlapping settled corpses and facing/tile vetoes.
Mode 9 bypasses roof walls, floor landing and room cuts (2:65ee-6664), follows
the SEQS:185/207 trajectory with native gravity, and freezes at absolute
Y=730. Its ordinary ClipChar bypass is distinct from all ledge/facade masks.
The odd-slot flat corpse variant 195/228 is deterministic. Neither flat
corpse Y nor all corpse visibility is changed to imitate a screenshot.

The SEQS:85 alignment also applies to the Prince with his own frame record.
Settled Prince and guard rooftop corpses follow `IsCharNonViewable`
4:474c-477c, which suppresses dead poses outside native rooms 15/16/19. Death animation poses
remain visible. The former flat-guard visibility exception is removed. See
[REBIRTH_RECOVERY.md](REBIRTH_RECOVERY.md) for the death presentation rules.

Room cuts reuse one decoded rooftop atlas. Screen labels and F3 metadata no
longer build all supported rooms: the first label took about 1.4 seconds
before this change, versus about 2 ms afterwards on the development PC;
building an additional room fell from about 105 ms to about 3.5 ms. These
are local timings, not a hardware-independent performance guarantee.

### Jumping Under A Ceiling

DoJumpUp's ordinary fallback (6:1774-187c) does not always select SEQS:28.
After GetBarrDistances, a type-1 barrier less than six pixels away first
corrects X by `(distance - 10)` in the facing direction. The selector then
temporarily moves eight pixels forward and derives the supporting column
from the current FRAM foot offset. GetBlock reads that column one row above,
including the upper-room link when standing in physical row zero.

An empty cell uses SEQS:28; a solid ceiling uses SEQS:14. Both retain the
original preparatory poses 67-77, but the latter advances 13 pixels at pose
78, switches to mode 0 at 79, requests an upper-row shake and links directly
to SEQS:11. The former has four extra pose-79 frames and a -7/-4 Y excursion.
Using 28 unconditionally caused the prolonged head penetration shown in the
user's cavern entrance recording. The port now selects the original sequence
and retains the existing actor clipping, rather than imposing a height clamp.

The rooftop room-15 exception and the later temple room-7/8 selector branches
are retained from 6:1816-1864. Those temple branches use the cached pre-probe
column, not the temporary eight-pixel look-ahead column. This helper implements
the ordinary Prince branch; the special actor-1 moving-object test is separate.

Native execution of 6:1774 agreed on sequence choice and pre-offset in 5,376
cases across every defined room of levels 1-3, all physical rows, both facings,
eight X positions and two barrier results. The diagnostic supplies the already
recovered GetBarrDistances result and intercepts JumpSeq to record the selection;
foot conversion, above-cell lookup and the selector execute natively. Integrated
tests cover the entrance's one-frame pose 79, return to the same floor, final X
and other cavern ceilings. This is jump selection, not complete head collision
for horizontal jumps or blocked climbing destinations.

#### Ceiling contours during short vertical jumps

In native room 9 (port index 8), the left ceiling's visible outline extends
into the adjacent air cell. At middle-row starts X69 facing left and X62
facing right, native DoJumpUp 6:1600 chooses SEQS:14 with zero pre-offset
(supplied GetBarrDistances result and standing FRAM fields, JumpSeq
intercepted). For the right-facing pose 79, the drawn bounds fit inside the
air cell. ClipChar 4:4146 leaves the hands visible, and the cell redraw does
not cover the overlapping rock.

The approved port improvement applies only to the Prince's SEQS:14. The
room renderer takes the opaque pixels of structural roof, floor and wall
pieces in the row above, restricted to the strip between the jump apex
and the physical row boundary. Cavern, ruins and temple room variants
build cover from their current draw commands. The shore cave mouth and
crystal hall use their original custom drawing after playtesting rejected
the proposed contours for their opaque CUST backgrounds. Custom foreground
also covers the spider's near leg and the foreground pieces of the tower's
arches. The slot masks and full foreground still apply normally.

Hidden replays of the original two starts change 5 pixels in pose 78 to
the left and 59 in pose 79 to the right. Other replays cover caverns,
ruins and temples, with the rooftop beam, shore and crystal hall as
controls. The short jump retains its poses, sound and upper-row shake
request. The replays supply stand positions and normal Up input.

### Sequence And Physical Row In Barrier Checks

CheckBarr (4:4e46-4e60) clears its collision candidates and bypasses ordinary
barriers in mode 7 or selected SEQS:70/78. A5-0x502e is a selected sequence
ID, written by JumpSeq at 6:0032, NOT the previous pose. The earlier port
change mistakenly treated this field as a saved pose; that interpretation
and the extra old-action plumbing have been removed. Native execution of
the bypass predicate covers 330 mode/ID/level combinations; pure tests now
distinguish the selected sequence from the current pose and linked sequence.

The entrance's false pose-79 ceiling collision instead came from sweeping
the sprite through every vertically overlapped wall row. CheckBarr's current
floor-row buffer and CheckCollide1 (4:55fc-562e) inspect the physical row.
Shared physics now passes that row to the wall sweep, so the wide airborne
body is not treated as entering the ceiling's wall cell. CheckCollide1's
rear-barrier test is also restricted to drawn swords, including while falling.
The previous ceiling/floor-pixel regression remains intact without the
misinterpreted pose bypass or a room-specific mask. Complete native buffer
history, special barriers and controller interactions remain incomplete.

### Landing Beside A Gap And Downward Camera Cuts

HitFloor 6:02ba-0310 tests the forward cell before loading the landing pose.
For space or IsImpassable kinds 11/15/26/12/13/23/24, a native distance of
30 or less shifts X by `(distance - 32)` in the facing direction. Ordinary
walls and kinds 6/34 are not IsImpassable for this branch. Actors 7/8 and
current tiles 23/24 bypass it. Native execution matched the portable offset
in 600 cases: 50 tile kinds, six distances and both facings. Without this
alignment, the landing/get-up sequence carried the Prince beyond the narrow
lower platform in the user's entrance recording.

CutChar 6:49ce-4a22 chooses a downward camera cut at absolute Y >= 440,
independently of advancing the physical floor row. The player transition
at 6:48f2-4902 subtracts 360 and recomputes the row, unlike the NPC Cut's
365-unit rebase at 6:47b4. The host previously followed the lower link only
when stepping past another floor: it could land below the viewport and wait
an extra fall before switching screens. Player cuts now use their own
threshold, retain the known vetoes/missing-link behavior, and leave the NPC
row-based transition separate. Native threshold/rebase execution covers ten
heights including 439/440; regressions check coordinates, wall drift and the
complete entrance landing/recovery without queued input.

### Upward Camera Cuts During Climbing

CutChar 6:4994-49ca chooses the upper room when absolute actor Y is below
19, excluding modes 3/4/5, selected SEQS:70 and native level-5 room 3.
The player transition at 6:48da-48ea adds 360 and recomputes GetRow; it does
not use the sprite's top edge or wait for the climbing animation to finish.
The port formerly had no upward camera cut, and its protected ledge path
returned before any vertical camera checks. Held/climbing ledges now retain
their sequence-owned movement while allowing the shared player camera cuts.
NPC transitions and the existing sequence row opcodes remain unchanged.

Native execution matched upward selection and rebasing in 140 height/mode/
sequence cases. Regressions cover the strict 18/19 boundary, fall-mode and
selected-sequence vetoes, missing links, the level-5 exception and protected
physics. The imported cavern route climbs from zero-based room 2 to room 8
at pose 141 and finishes standing at Y 346, rather than disappearing above
the old viewport. Its fixture clears the loose floor already collapsed in
the reference recording; no room-specific camera trigger is introduced.

- The old Shift+Down hold exists only in the isolated `--no-guard` animation
  scene. The terrain scene uses the native ledge controller above. Full
  ceiling/head collision, blocked climb destinations and special-level grab
  exceptions still need recovery and reference-video comparison.
- Full native barrier types, wall-controller branches and sword-expanded
  viewport bounds are not implemented by the initial body/wall check.
  The swept body test is still not equivalent to the native current/previous
  collision buffers; the supporting-foot correction does not replace those.
- Floor-aware foreground masks are not a complete translation of native
  character clipping and conditional rooftop drawing passes.
- Ordinary NPC pursuit, gap jumps and falls are now supported on these
  rooftops, including the supported alternate-row drop. Full inactive-world
  simulation, other vertical pursuit, special actors
  and all native `CutOpponent` lifecycle branches remain out of scope.
- Harbor tiles 47/48, the departure counter, ship catch/climb and water deaths
  are implemented for the end of level 1. The full native moving-obstacle bank
  and conditional pillar redraw pipeline remain incomplete. Boarding emits
  the original level-transition request; the host currently shows completion
  instead of playing the ending movie or loading level 2. Audio is unimplemented.

See [HARBOR_RECOVERY.md](HARBOR_RECOVERY.md) for the source predicates, room
route, rendering scope and integrated harbor regressions.

### Upper Ledge Rear Probe

DoJumpUp 6:1684-16be has a second IsLedge test after the forward test:
space behind the upper supporting column, with floor immediately above the
Prince. The port formerly fell back to a low ceiling jump without testing
that edge. The level-3 room-17 button demonstrates it while facing left
under the right end of the plate.

DoJumpBack 6:16d8-1738 requires GetDist >=24. If the lower tile behind the
foot is space, DoJumpHigh 6:1748-1772 aligns by `(distance - 41)` and selects
SEQS:16. Otherwise it first backs up by `(distance - 51)`, reloads the foot
column, and applies 1bbe's ordinary grab alignment before SEQS:24. The
existing forward probe retains priority. Native IsLedge space/floor,
loose-floor phase and environment exclusions are retained for the new probe.

Executing original CODE:4/6 matched selection and X alignment for 666
eligible positions sampled every three pixels in valid rooms of levels 1-3.
This geometry comparison stubs the unrelated moving-obstacle proximity
lookup and frame loading; it is not a certification of every DoJumpUp branch.
Scene regressions climb the actual room-17 plate from both sides with Up,
including releasing Up once climbing, and verify the final supported floor.
No room-specific geometry or button activation change is introduced.

No replacement artwork or generic physics library changes the recovered
animation sequences. The prototype's 12 fps movement / 10 fps combat cadence
is unchanged.

### Ruins Cliff Exterior And Terminal Fall

GetUndefineCellId 4:2956-2988 returns air outside native room27 of level6
and native room16 of level9. Ordinary ruins boundaries still return wall20,
except the row above a Kid room without an upper link (4:2944-2954), which
is air. Since 2026-10-31 `LevelMap.undefined_cell` also has the temple
branch (level thirteen's chasm rooms 4 and 13 are air, 4:298a-29b4) and the
palace's (environment 6: air except walls beside rooms 7-8 above the floor
rows and room 3's bottom-row edges, 4:28ee-2942); rooftops stay air and the
desert/caverns walls. `tools/probe_cliff_void.py` compares 19,794 undefined
cells of LEVL 2000-2013 with the room's real upper link (formerly 8,800 in
levels 3-9 with the top-row branch forced off); the old rule differed in
3,082 of them (840 in the ruins).
The port previously used wall20 for both exteriors: the collision sweep pulled
the running jump backwards after the Prince left the cliff. Restoring those
air cells preserves the existing native sequences, gravity and velocities.

Move's non-rooftop terminal branch 4:374a-3786 calls DecLifePts(100), assigns
pose185, SetMode(3), Y730, zero vertical velocity and animation state1, with
no impact cue. Rooftop impacts retain their separate sound behavior. A silent
void death now carries an ephemeral no-impact event so the host keeps cue8
playing through its imported duration; real landings/lava/impacts still stop it.
No save fields, fall timer or replacement scream are introduced.

`tools.probe_cliff_void` executes the original undefined-cell helper for
8,800 undefined lookups reached through level3-9 links (ordinary top-row flag),
matching the port. Another63 Prince terminal-death calls match the native
assignments and recorded DecLifePts/SetMode arguments. Those two endpoints
are supplied, not executed; this is not a complete FrameAdv/CutChar or audio
waveform comparison. Scene regressions cover the actual level6 running jump,
forward arc, single scream, no floor impact and death audio waiting for the
full imported scream. Existing ordinary rooftop/landing tests remain required.

### The Kid's Collide Response

Collide 4:5738 (2026-10-31, static reading checked against Codex's native
reference probes `probe_temple_armed_collision`, `probe_temple_ground_bump`
and `probe_temple_ground_collision`, which execute these branches):

- A dead actor (ALIVE >= 0) or poses 242/243 return first. The signed
  correction is added to X; the cell in the push direction (two cells from
  selected sequence 75) decides support: IsSpace selects GroundBump 4:5868.
- GroundBump moves ten pixels back (AddCharX -10), then SEQS 45; animation
  state 4 only clears horizontal speed. The port selected 45 in place.
- 4:589e: an unarmed body 30 or more above the floor also takes GroundBump.
  SetCharFloor aligns Y; vertical speed 50 or more backs off 17 and keeps
  pose and speed (no bump). Otherwise speed is cleared.
- Armed: pushed forward (side = facing) is the rear bump 65, six forward,
  17 more from SEQS 55's pose 207; otherwise front bump 64, and from a strike
  pose (IsStrikingPos 6:5d60: 153/154/244/245) 25 forward first, unless the
  cached cell is a gate with low byte above 60 (no response at all). A rock
  edge (temple) overrides with 93 and disarms. 64 requests cue 10 unless the
  selected sequence becomes 56.
- Unarmed: prone poses 246-261 back off five with 121; with HP plus pending
  damage positive, 46 from 24/25, 40-42 or 102-106, else 47.

The port now applies these offsets on top of its swept correction. The
correction distance itself still comes from `wall_correction`, not from
CheckBarr's history banks (Codex's `temple-collision-*` probes), and the
cached cell behind the open-gate suppression is not reproduced. Those
remain part of the temple collision stage.

CheckCollide 4:5654 sends tile 12 (the ruins scythe) to 4:5c76: actors
1/7/8/11 and bodies at most 48 high pass; a taller body collides while
ScytheBladeExtended 5:5fa0 holds (phase 3-15). GetBarrCode gives barrier 6
(face +8, back -16). `wall_correction` had no scythe barrier, so the Prince
ran through a closed blade; it now stops at its edge. Tile 43 (temple only,
LEVL 2012) is IsWall but GetBarrCode 0, no CheckBarr barrier: noted for the
temple stage, not changed.
