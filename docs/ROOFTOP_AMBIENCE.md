# Rooftop ambience (level 1)

Level 1 uses the same Ambient effects switch as the caves, ruins and
beach. Toggle it under Display or press `Alt+A`. These visual additions
belong to the port. The original Macintosh drawing and timing remain
available with the switch off.

## Route

- **Palace** (room 3). The Prince breaks through the window. Five or six
  doves scatter, a loose shard drops and a guard draws the curtain aside.
- **White rooftops**. Clouds move across the original sky. Gusts disturb
  exposed plaster. The lattice windows stay still and the roofs stay
  clear of extra birds.
- **Market** (room 14). The awning, red fringe and hanging goods respond
  to the breeze. The kitten rests on the heavy blue rug. The shoreline
  continues behind the stalls.
- **Harbour** (rooms 15 and 18). The swell breaks against the posts and
  hull. A gull crosses the approach and a fish occasionally breaks the
  surface. The guards watch the ship leave.

## Timing and layout

`Rooftops.level_events` and `Rooftops.exit_scenery` advance the effects
during play and departure. The scripted opening has its own update.
All three use the game clock. Painting a frame leaves that clock alone.
The effects use independent random streams and sample visible poses,
foot contacts and ship position.

`level_layout` walks room links from the start room at (0, 0). Each room
joins a single `RooftopWorld` when read. `LevelRenderer.read_rooftops_ahead`
also prepares nearby rooms during spare time. Clouds and the flock move
in world coordinates. Death, Alt+R and New Game reset the world while
keeping the level seed. A new attempt can vary the flight and footsteps.


## Reading a room

The rooftop sky uses the painting's eight blues (`SKY_RAMP`), darkest at the top and
dithered between bands; the palace's tiles and lattices have blues of their own
and are not sky. A perch is a flat top at least nine columns long with nothing
painted for twelve rows above it (merlons, parapets, the balcony rail), or a
finial's tip standing three rows over its sides. Tops in the five rows at the top
of a room belong to the room above. Each perch records the floor row whose
scenery stands in front of the characters there, so a bird on the near rail is
drawn again over the Prince.

The start room's window is the opening the Prince crashes out of: the dark of the
room behind (luminance under 48) and the resting curtain (SHAP 3596) hanging in
it, read from the background, with the room's dark colour row by row. The sides of
the opening and the sill place the guard. The balcony's sloping right edge, below
the window, has six tips close together for the escape's doves (`EDGE_SPOTS`, seven
columns apart, the first painted row under row 150 of each).

## The window escape

Five or six doves leave the sloping balcony edge during the escape.
The ten patterns in `pop2/palace_doves.py` vary the order of takeoff,
climb and wingbeats. The inner birds clear the falling glass on a steeper
arc. Each bird accelerates as it levels out, with a small lift on the
downstroke. The beak stays in the same place in all six flight poses.
A fresh attempt after the window advances the shuffle. Each group of
ten uses every pattern once. Its first three exclude the last three
of the previous group. Redrawing, reading ahead and changing rooms
do not reshuffle the flight or move the guard's cue.

On frame zero the hanging cloth is still in place. Two small chips cross the
Prince's trailing forearm and vest (`near_glass`). The original glass and
wood stay behind him. On the first update the cloth is already lifting.
The top eleven rows stay pinned under the arch while the free corner rolls
back on itself. From update 18 a smaller fold travels down to the hem.
The escape stops advancing at 20, so the last sway uses the window's time
since the crash. It gives way to the guard or wind as soon as either takes
over, and ends after update 32 at the latest.

`rooftop_curtain.png` holds just the edits to the native curtain drawing
on updates 1 through 32. Read four 78 by 72 cells per row, left to right,
starting at room position (264, 40). Preserve palette indices when editing.
Index 0 keeps the native pixel, index 1 reveals the background under the
cloth, and the other inks paint the fold. Each update starts with the
original curtain for that tick, so no change accumulates across redraws.
With Ambient effects off the original drawing order and timing apply.

Once he is up, and while the guard is not at the window, the curtain stirs every three
to five and a half seconds (in play the guard comes first, so it stirs once he has left
the window), a gust or, two times in five, a breath half as strong. A gust gathers its
lower rows in from their left against the window's side, the hem by four columns, in a
third of a second; over the next half second they swing back out past where they hang,
half as far, into the dark of the opening, then in a little again and still
(`CURTAIN_GUST`, eased between: slow at each turn). The top of it hangs still, and the
stir runs down it as a ripple, the further down the more and the later, the hem five
ticks after the first row (`stir_shifts`); a gust is over in two and a quarter seconds.
It is the game's resting curtain (SHAP 3596) with the cloth of its lower rows squeezed
into fewer columns or spread into more, both ends of each row kept, the folds by its free
left edge bunching and spreading the most and those by the window's side hardly at all
(`stirred_curtain`), rather than the rows sliding across; the right end of the cloth and
a pixel of the window's beyond it stay where they are. Where its left edge leaves, the
room's dark of that row is drawn rather than the curtain painted in the room's background,
a clean wedge under a lifting hem. Swinging out, a row goes no further than the opening's
side, nor more than a column further than the row under it: the hem on the sill stays,
the cloth above it bellies out. That picture reaches two columns further left than the
game's. `LevelRenderer.draw_window` places it at the matching offset.

The original curtain sequence ends on update 14. The Prince gets up on update 20.
Six to fourteen updates later, a palace guard (Guard.rsrc FRAM, SHPL and
CTBL 750) comes running to the window. In a
quarter of a second he runs in from behind its left side, ten columns, slowing a
little as he gets there, past the dark between the wall and the curtain. His hand takes
the curtain a tick before he is there, reaching forward with his arm up (his picture of
action 172), and yanks it part of the way aside as he comes, in half a second. It goes
as cloth: the row his hand holds (72% of the way down) first, quickest at first and
slowing as it gathers, over a third of a second, the rows above it up to a tick after,
the rows below it up to two ticks after, the hem last, swinging a pixel past where it
comes to hang and back (`curtain_shares`).
Each row gathers against its own right end, to 72% of its width at the end (at least
four pixels), its folds squeezed together, a gap in the cloth filled with the cloth
beside it. He lets go as the hem settles and stands back in the room watching the
Prince, with the head and face of his drawing it on the upright body of his standing
picture (action 200), its shoulder down and its arm hanging (`under_head`).
He stands at the curtain's edge, the front of his face a column short of it when he
faces right (two columns in from the window's left side when he faces left), so the
wall and the curtain hide most of him: a little of his turban, face and body shows. His
feet are 31 rows below the sill: the bottom of the window, where it is still wide, comes
to his belt. Drawing the curtain, once there, his face is where it will be. He faces the Prince's
way. A quarter of a second after the Prince passes the window's middle by twenty columns
he turns, stepping over to the other side of the window to look out that way: over a
quarter of a second his head goes there a third of the way a tick, his picture turning
round on the middle tick, the back of his head showing by the wall or the curtain on the
way, as it would (`advance_turn`). He stays
while the Prince is in the room; when the Prince has left it, the window is as it was,
the curtain hanging and stirring again. `LevelRenderer.draw_window` draws
him behind the curtain. His colours are darkened to
80% (each the nearest colour of the rooftops' palette), and he is drawn only inside the
window's frame. He is drawn at 85% of the game's size (`GUARD_SIZE`), losing in each
stretch of rows (and of columns) the one most like the one before it in the picture of
his drawing the curtain, the same for both pictures (`kept_lines`), so that his outline
and his belt stay. He comes once, at the escape.

The broken lattice stays attached to the arch, the left edge and the
sill. The central red bar and brown crosspieces follow the other palace
windows. Keep the guard's face clear and leave the light curtain visible
to the right of the central bar. `LATTICE_BARS` gives the endpoints and
`LATTICE_PANES` the surviving glass. `clear_glass` mixes 60% glass colour
with 40% of the room or guard behind it, then maps the result to the
rooftop palette. Each of three corners catches the sun every 40 to 100
ticks. The glint lasts three ticks, with a single white centre frame.

The Macintosh glass shapes (SHAP 3597 onwards) show a cloud of debris
at `GLASS_POSITIONS`. A large shard travels 30 pixels right and 62 down
between frames 4 and 5, so its original drawing ends above the floor.
`glass_ground` reads the floor, corner and slope from the room's skyline.
`falling_glass` uses frames 4 and 5 to calculate the impacts once per
crash. A one-tick glint and a few small chips follow the original motion.
Fine fragments drift down the wall. The slope hides pieces beyond the
corner. The effect has its own random stream and leaves the floor clear.

A separate sliver hangs under the left pane with the same transparency
as the glass above it. On update 14 it comes loose. A cream highlight catches the light as it turns, then it
bounces once and disappears. This detail uses no random numbers.

As soon as the curtain clears, the guard watches the Prince. He lowers
his gaze as the Prince approaches the window and raises it as he moves
away. The two angles use the existing profile, dropping the turban clasp
one or two pixels and tucking the jaw back one pixel at the lower angle.
An eight-pixel margin keeps him from nodding with small changes of footing.
His arm, the curtain pull and the timing of his turns are unchanged.

The current opening draws frame zero before the first update. The optional
continuation of frames 4 and 5 starts on updates 5 and 6 respectively. This
keeps the first impact off the source frame, where the shard is still in the
air. A projected impact beyond the last column of level floor produces
no flash or spray. The falling bits can still skip over the edge.

With ambience off, the next SHAP sets the original clipping rectangle.
It cuts the bar short and hides panes entirely on frames 5 and 9.
With ambience on, `flying_glass` takes the turning pieces from the
current SHAP before clipping and places them on the same twelve frames.
The bar flies out above the doves. Two panes fall behind the sloping
parapet in succession, and two small chips reach the floor at the foot
of the tower. The actor and foreground masks still apply. The optional
cloth edits apply after the original partial redraw.

## Pigeons and doves

Only the escape flock is active on the rooftops. `ROOM_BIRDS` is false.
The optional perch logic below supports both doves and grey pigeons.
Standing white doves are about eleven pixels wide and seven high. A
perched bird can turn, peck, shuffle along or settle on the ledge. A
sitting bird takes a little longer to lift off.

What frightens them, in columns of the room (and within 110 rows):

| What | Reach |
| --- | --- |
| him standing still or stepping carefully (Shift) | 16 |
| him walking, climbing or hanging | 28 |
| him running or in the air | 72 |
| a hard landing of his | 120 |
| a guard running | 56 |
| a sword fight | 150 |

A bird going up takes those beside it in its room with it (within 48
columns and 30 rows), so a flock bursts up together, within three ticks of each
other. Most land on a perch in the room next door, away from him (or over his
head when there is none that way); about a third of the pigeons and three
quarters of the doves leave the roofs for good. They fly at seven to eight and a
half pixels a tick, beating in bursts of two to five wing beats between glides,
and flare to land. Far birds are seen only against the sky; birds by a perch fly
in front of the scenery.

## Kites

The level leaves this effect disabled (`KITES = 0`).
With `KITES` at 2, two kites circle high over the roofs as dark specks of two shades, banked where
their circle turns, in the top rows (18 to 72). A circle
takes 17 to 28 seconds; after half a minute or a minute a kite glides on to circle
somewhere else, within reach of the Prince so that he sees them. Places are
chosen over the open sky of the rooms read so far, rather than behind a wall.

## Clouds

The palace, open roofs and harbour share optional cloud artwork. The
first four cells of `pop2/rooftop_clouds.png` are original cloud studies made
with ImageGen and reduced to the display's pixel grid. The last three are low,
hand-drawn banks. Each 32-row cell uses index zero for open sky and indices 1 through 6
for increasing amounts of the pale stone colour over the local sky blue. The
pixel clusters stay fixed within each drawing as it moves.

Over the rooftops the high clouds rise into the light on the left. The lower banks have smaller
silhouettes and fainter highlights. They move one pixel to the right in ten
game ticks, while the higher clouds travel one pixel in four. Each group has
positions in the level map and a seed shared across room visits. Both wrap
outside the accessible rooms. The room's sky mask keeps the clouds behind
towers, rails and the window. A level restart recreates the initial skyline.

At sea the long, thin drawing and the three low banks pick up more of the
local sky colour. The higher wisps travel one pixel every 14 game ticks
and the low banks every 18. The ship, pier and market share one strip of
sky anchored at the ship room. It keeps drifting while the rooms are out
of view.

The original sky repeats a 51-pixel strip of dots across the harbour.
With ambience on, eight closely spaced blues span the same colours at
the top and horizon. Each room has a fixed pattern of single pixels
between neighbouring tones. The clouds pick up their local shade from
that pattern. Only the three original sky blues above the horizon can
change, after drawing the cliffs, sail and ropes.

## White rooftops

The tower keeps its original blue grilles. Both gaps before the market
retain their open sky. In rooms 0, 9, 10 and 11 a breeze occasionally
carries two or three grains of loose plaster to the right with the clouds.
Each gust takes 15 game ticks. The leading grain skips once and rolls
to a stop. The grains use the same stone colours as a crumbling edge.

The wind picks a flat, exposed stretch of the painted rim between finials
from the perches already read for the birds. Only open sky above that
stretch can change. Room cuts and redraws follow the same world clock.
The timing and location vary with the ambience seed, independently of
the Prince, guards and the random streams for landings and birds.

## Landings and grit

A hard landing (down out of a fall, or a jump at least six pixels high: `hard_landing`,
its hardness by his falling speed, 12 to 33; a teleport or a respawn counts for none)
knocks something loose only where his feet are seen and the floor is one that would:

- **The harbour's docks** (room indices 15 and 18, row 1) shed two chips
  on a standing jump, three on a short forward jump and four on a running
  jump. A hard fall can dislodge six. The splinters follow the visible sole
  on poses 82, 26 and 44 respectively. Only the effect uses this timing.
  Most of the wood trails the moving heel. A three-pixel sliver turns as
  it rises, showing a lighter cut face against the weathered grey-brown
  grain. It can skip once and slides briefly. Smaller flakes settle on
  first contact. The effect ends at the edge of the pier by the ship.
- **The market pavement** (room index 14, row 1) uses four stone colours from
  Rooftops CTBL 3501. A standing jump dislodges a few grains as the sole comes
  down flat. In the street replay the game sets the grounded flag on frame 81,
  one tick before the visible contact on frame 82. A running jump scuffs the
  stone behind the shoe. A fall off the raised masonry pushes a short roll of
  powder out behind the heel and a smaller one ahead. The outer lip lifts and
  breaks apart within eight ticks. The drawings stay at the landing spot as
  the Prince moves on. Fall speed and jump height determine the effect. The
  change in body position at contact gives its direction.
- **The palace roofs** have clean paving. Only the exposed lip sheds plaster.

The scenery in front of his floor hides whatever it knocked loose.

The effects use short, opaque shapes and dithered edges from the rooftop
palette, like the glass and splashes. A light landing leaves the surface
clear. Harder contacts throw up dust on stone or splinters on wood.

The particles start on the painted stone. On the roofs, the first opaque
pixel beyond the foreground strip of the ledge SHAP gives the crest at the
Prince's depth. The shop's painted corner is at (225, 104). A visible finger
or sole pixel must meet the corner within two pixels. The two-pixel reach
accounts for the painted rim sitting above the shop's standing baseline.

Catching a ledge after a running jump pulls away a broad flake, a split
sliver or a little grit followed by a crumb. These three breaks cycle in
shuffled order across rooms. The game can switch to a free fall between the
running jump and the catch. A shorter airborne catch releases only fine
grit. Climbing up and lowering himself by hand leave the plaster quiet.

The toe sheds a couple of grains on its last push from the lip. The first
boot to land on the lip rolls a small crumb and a grain over the edge.
These cues follow the soles in the jump drawings. In the standing jump,
for example, the boot is already within a pixel of the roof on pose 26,
four ticks before the grounded flag returns. Both effects stay at the
original point on the cornice as the Prince moves on.
The roofs use three warm stone shades from Rooftops CTBL 3500
and the shop uses the market stone from CTBL 3501.

Each pixel falls behind the Prince and uses the foreground mask of the ledge
it came from, even after he climbs to another floor. The shaded sides and
distant buildings can show through behind the grains. A catch concealed by a
near facade leaves its painting intact. The dock and the ship shed no plaster.

### Running through the market and harbour

The Prince's sole comes down flat on pose 10 after pose 9 in the running
cycle (sequence 201). On the street and planks each such contact has a
one-in-four chance to brush a few grains behind the heel or flip one chip
off the board. A successful scuff leaves the next cycle quiet, including
across a room cut. The boot must stay planted while the body advances.
Walking, edging forward, braking and changing rooms cannot trigger it.
Jump landings still use the full impact effect.

A retry changes the running pattern independently of the landing, guard
and opening seeds. A redraw does not advance it. The Prince and a pursuer
can both disturb the ground on opposite sides of the street, but routine
scuffs stay at least one tile away from another active impact.

### Pursuing guards

The optional effect reads living guards separately from the Prince. Each
projected guard keeps the identity of its terrain motion across changes in
drawing order. The room forgets a missing guard immediately. First sightings,
screen cuts, repeated drawings and large position changes cause no impact.
The masks use the bottom three rows of the actual guard body, mirrored with
the sprite and shifted to the depth of his lane by the ship.

In sequence 100, pose 207 is the last toe on the ground and 212 the first
landing. A boot touching an exposed lip uses the same plaster as the Prince.
A jump landing on a flat surface uses the height of pose 210 (23 pixels).
When a jump becomes a fall, the preceding vertical speed gives the impact
on recovery in sequence 187 or 63. Guard effects have their own random
stream and never set the Prince's landing flag.

The pursuit crosses the market and pier at a run. One planted heel
(194 to 195 in sequence 208) can brush up a short scuff or one chip of
wood. The group shares a twelve-tick gap between scuffs. A landing can
still disturb the floor in that interval. Guards use at most half the
room's landing budget.

### Watching the ship leave

After the Prince catches the ship, each pursuer who comes to rest on
the dock starts his own animation on the first frame of pose 166. The
front guard relaxes his wrist and lets the point of the sword drop.
The next leans towards the departing ship and straightens a little.
The last takes a deep breath, then two shallower ones. Each pose follows
the guard's stopping place, even when the pursuers swap bank slots.

These are optional drawings in the guard's own layer. They reuse the
standing sprite and two sword drawings from the level. The feet, depth,
braking, combat pose and timing of the departure stay unchanged. A redraw
does not advance the gesture. Losing sight of a guard clears his clock.

## Persian kitten

With ambience enabled the kitten is always on the blue market rug.
It breathes quietly until the Prince arrives from above. Its reaction
uses its own draw from the attempt and level seed. It raises its head
and follows the descent (60%), peeks without lifting its chin (25%)
or just flicks one ear at the impact (15%). The pose follows visible
height and ground contact. If he waits upstairs the kitten settles
again on its own. The drawing in `pop2/market_cat.py` uses the market
palette, after the actors, without changing collision or movement.

## Market breeze

Short gusts pass through the free ends of the red rug and then the
three scallops of the striped awning. The fringe leans up to two pixels
in uneven bunches below the woven border. The deeper tips turn up into
the shade. The thick blue rug stays folded under the kitten throughout
the cycle.

The four goods on the low rope swing from fixed knots, with different
delays and up to two pixels of travel. Their moving silhouettes uncover
the painted wall and replace the same part of the foreground mask for
actors passing behind them. The optional drawing in `pop2/market_breeze.py`
uses the rooftop tick for all three gusts in an 83-tick cycle.

## Wind during the departure

The optional pass in `pop2/harbor_rigging.py` reads the rolled sail and
lines from SHAP 3622. With the sail tied, only the shaded lower lip
of each fold tucks in by a pixel. The slack loop lifts by at most one
pixel and returns to rest without overshooting. The taut stay bows
slightly in the same gust. The spar, knots and rail stay fixed on the
ship. A vacated pixel reveals the sky and any passing cloud there.

The poses use the existing departure step. Repainting, pausing and leaving
the screen do not start a separate animation or affect boarding.
`tests/test_harbor_rigging.py` covers the fastenings, continuity of the
loop, clipping, redrawing and switching the effect off.

## A gull and fish at the pier

Only the open pier (room 15) has these visitors. A gull glides down
towards the water, banks clear of the cliffs and beats its wings to
climb away. The sky mask keeps the bird off the rock. Between the two
pairs of piles, a small silver fish clears the surface for a second.
The tail turns over the crest of the jump. A few drops and a broken
ring outlast the dive. Both the fish and the small ripples use the
open-water mask behind the actors.

The first crossing from the market takes about 44 ticks at a run.
The gull is already in flight at the cut, with at least one full wingbeat
visible on the way across. The starting point varies by attempt. If a
fish jumps during the crossing, the gull glides while the fish is in the
air. The jump and its ripples keep their original timing.

The 444-tick cycle still has one flight and two jumps. Reading the room
ahead does not start the flight. Its clock keeps running off screen on
later visits. Starting directly on the pier keeps the original random
phase. The market, ship, water entries, sound and pursuit are unchanged.

## Water below the pier

With ambience enabled, rooms 14, 15 and 18 share a field of small crests
on the rooftop clock. Their spacing, size and travel depend on depth.
A room edge cuts through the same wave on both sides. The sea mask checks
the painted colours inside the shoreline and market openings, since the
rug uses some of those colours too. The moving hull covers the field and
leaves a short wake as it departs. A bright lip at the stern trails into
two broken lines. The crests change their reach, location and glint between
waves, while the water is flat. A redraw at the same tick repeats the same
picture.

The cliff painting in room 15 (SHAP 3621) includes the old blue and green
streaks below the rocks. Two stepped waterlines keep the point between
the inlet and the sea intact. Within the water, the clear tile at the
left supplies the missing blue. The light and shadow of the cliffs give
the reflections their tones. Short bands drift by up to two pixels and
fade sooner under the more distant slopes. At the point, the reflection
tapers along the slope with a short glint below the sunlit edge. The
water behind the point stays shaded. Open-water crests pass over both.

In the market (room 14), the same bands continue across the room cut.
The custom painting has its own shoreline. The foreground mask keeps
the leaning post in front of the reflections. The water stops at the
stepped edges of the barrels and quay. A clean patch on the left gives
the two blues beneath the old streaks. Keep the brightest strokes short
under the wide sunlit face just beyond the post.

In SHAP 4351 the sunlit face repeats an eight-pixel strip across a
vertical cut. With ambience on, short strokes of the existing rock
colours carry the grey shadow across the join and taper the bright
ridge into the water. The reflection samples that same drawing. The
strokes stay behind the foreground and leave the room cache intact.
Switching ambience off restores the original cliff and water.

The last piece of the stern contains both timber and water. At two pixels
per ship step, the original drawing alternates between SHAP 3624 and 3626.
The optional pass keeps the connected foot of 3624 in ship coordinates.
Small bands of shadow break along its contour and drift on the rooftop
clock. During departure, three small crests form along the side, following
the same waterline column by column. Each breaks into two patches of foam
in the shadow, short of the separate curl at the tip of the wake. The pass
ends as the last column goes off screen. Switching ambience off shows the
original drawings. Departure and boarding are unchanged.

Each pair of supports has its own phase. A swell reaches the back timber
first, runs up one side of the foot and drains into a widening ripple.
Eight to twelve game ticks later it reaches the nearer timber. Across
nine swells, two break into foam on each timber. Only one breaks on both.
The pale lip splits into patches that drift apart as the wave drains.
All this follows the game clock (normally 12 ticks per second on the pier).

The original strip cycles through four drawings. At the rear it starts
one row below the post. At the front it starts on the final row of
timber (y=342). With ambience enabled, the near strip includes the
steady rim so the four waves cannot flash through its edge. The grey
corners in the last five rows of the timber take on the colour of the
water. Short blue strokes follow the curve and separate the post from
its reflection. Two pixels on the right of the near post fall outside
the reflection strip. The first five water rows beneath it keep more of
the reflected grain in shadow. Wash and splashes still cross this line.

Small patches of olive green cling to the timber at the waterline and
up to two pixels above it. Each pair of posts has a different pattern.
The shaded post has reversed clusters with fainter highlights. They stay
fixed to the wood while the wave runs past. The broken blue line remains
visible beneath them.

Each post reflects its own wood and moss. Read the still room once
and mirror each column vertically about the curved rim
used by the wash. This keeps the highlights on the same side of each
post and leaves moving actors and foam out of the source. The darkest
outlines take on the blue of the stern shadow. Farther from the foot,
the colour shifts towards open water. Short bands of this image move on
the rooftop clock, with wider gaps towards the tip. Switching ambience
off restores all four unmodified drawings.

The returning arc bends the grain by one to three pixels. The two sides
of the arc shift in opposite directions and let a sliver of the painted
sea show through. The gap narrows from the ends. Each reflection goes
into its own layer before the wash. The near one goes in front of the
actors and behind the original entry splash. This leaves departure, the
catch window and splash triggers unchanged.

## Reflected light on the pier

Two small patches of reflected light move around each post with the
incoming wash. The light stays within fourteen pixels of the curved
rim and fades as the crest drains. Three steps of blue-green light
preserve the grain. The darkest red takes at most one step and the
black cuts stay dark. The effect checks the visible wood before drawing.
The hull retains its painted shading above the moving reflection.

## Water entry

The six original splash drawings remain in front. From age 4 to 19 a
pair of broken arcs spreads beneath them. After the last shape, the
high spray falls into small patches of foam that lose their highlights
before the last ripples fade. The draw uses the existing age and position
of each water entry. A tumble is 27 pixels lower and passes in front
of the post. An ordinary fall stays behind it. The original sound,
submersion and retry clocks do not depend on these extra pixels.

## Drawing order

The guard appears behind the cloth. Scenery and foreground follow.
The ambient layer draws clouds, broken glass, splinters, dust and grit.
The original flying glass precedes the actors. Near birds and two chips
at impact appear in front of the actors.

## Hall of Fame playback

The [recorder](../pop2/ghost_air.py) saves the roof seed, attempt and
dove take, the order in which rooms joined the world, the window
sequence and the guard contacts observed by the live renderer.
Each step uses a local guard number. A linked run can use a different
sequence for contact than for the displayed pose. The player reads the
contact mask from its own artwork. The forced window escape supplies
the first steps even when playback starts at the first timed pose.

The viewer, thumbnail and movie worker each have a private rooftop
world. Seeking never counts a new attempt. `Projection.rooftop_air`
uses the saved poses and dock stops to approximate earlier recordings
without these observations. It also continues the scenery during the
extra ship departure frames in **Full + story**.

## Tests

`tests/test_ghost_air.py` compares the live escape with the story
opening and seeks across the start of the timed run.
`tests/test_ghost_integration.py` checks the flock, dock gestures and a
seek back to the start. `tests/test_harbor_wildlife.py` covers the gull
and fish. `tests/test_harbor_rigging.py` covers the tied sail and ropes.

`tests/test_harbor_water.py` checks the shoreline, room cuts, stern wake,
support positions, wash, the source and orientation of the reflected
grain, the return arc in both layers, stern motion, splash order and
switching the effects off.

`tests/test_rooftop_ambience.py` covers the sprites, reading the rooms and the
window, the flock (fright, careful steps, flying on, staying away), the escape's
doves, the curtain and the guard, the window's glass and the crash's glass coming
down, the sky, the landings and the grit, and the level
itself when its resources are imported. `tests/test_ambience_speed.py`
(`RooftopSeamTests`) checks the two foreground chips, the moving hem after
the Prince stands and the doves on the first frame. It also checks room
preparation, level restarts and the absence of ambient reads when the
option is off.
