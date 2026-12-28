# Beach ambience (level 2)

An optional port effect, not a recovered behavior: the original beach has no
surf, gulls, crabs, lizards or breeze. `pop2/beach_ambience.py` draws it while Ambient effects
(Options page, under Display; Alt+A) is on, the same switch as the caves' and the
ruins' ambience. It reads each of the three rooms from its own painting, draws
only colours of the beach's palette (CTBL 3500) or of the painting, moves once
per game tick and uses a private random generator, so it cannot change the game.
`Desert.level_events` advances it, and so does each tick of the Prince getting up
(the level's entry, `GameSession.entry_active`); `LevelRenderer.ambient_layer` draws
it behind the actors.

The user chose the ideas on 2026-12-02, in this order: the surf, sun glints on
the water, far gulls, a crab (and perhaps other small animals), wet footprints
washed by the foam, and palms swaying. Each is reviewed in motion before the next.

## One place

The user, reviewing the first round: the effects must behave as if all the rooms
were one, as in the ruins. The beach's three rooms side by side (port rooms 0, 1
and 2: by the cave, where he wakes, the far shore with the log; `BEACH_STRIPS`) are
one `BeachWorld`, kept by the renderer for the level. A room joins it once it has
been read (ahead of his coming, in the game's spare time: see Seams) and keeps its
own effects from then on: going back,
its waves, crabs, lizard and footprints are as time has left them, not new. Every
tick all the rooms read go on, his footing given only to his own, which costs about
a quarter of a millisecond a room. The far gulls, the resting gull and the breeze
belong to the beach rather than a room, in places across it (room k of the strip
runs from k * 510): a flight flies on over the room next door, the gull may come
down in another room and still be there when he walks in, and a gust crosses all
three rooms one after the other.

## Reading a room

A shore is an edge between the painting's sand and its water, found down each
column: three pixels of sand on one side, three of water on the other, and at
most two pixels of a painted edge between them. Towards the horizon the painter
drew that edge in pale shades of its own; the shore is the sand pixel nearest the
water, never a pixel further up the sand. Columns whose edges lie within three
rows join one shore.

A full wave runs one pixel up the sand at the horizon (row 110) and seven at the
foot of the screen, and stops where the sand stops. The native animations (the
planks and the rock in the water, drawing pass 11) are kept clear with a three
pixel margin, sand and water both.

Room 1 (port index) is the shore where the Prince starts: the lagoon in front and
the far sea either side. Room 2 is the far shore: its lagoon and the far beach.
Room 0, by the cave in the great rock, has only the far lagoon, one or two pixels
deep.

## The surf

Each wave first comes in over the water as a broken line of shallow water, where
waves reach three pixels or more. It meets the shore at a slant, coming to one end
first and running along it, and runs up the sand as a film with a line of foam at
its front: white, a few pixels pale, two deep on part of the bigger waves. Going
back it keeps a little pale foam at its front and leaves a broken lace of foam
where it reached, white, then pale, then faded.

The sand it covered is wet: as dark as the wave left it for 10 to 24 ticks, then
its wet edge goes back towards the water a pixel every 6 to 12 ticks, the edge
pixel a shade lighter. Both vary slowly along the shore. The wet shade is the
painting's sand colour nearest a darker one of the same hue and saturation; the
nearest by value alone was the painter's grey-green edge shade and looked like
dirt. Towards the horizon, a wave's film is that pale painted edge coming up the
sand rather than shallow water.

## Glints

The sun glints on the open water: water with water two rows above and below it and
a pixel either side, clear of the animations. About 0.125 glints start a tick for
every thousand pixels of it, twice that on the deep sea, since a far pixel is more
sea. A glint is a dash along the water, one pixel at the horizon and up to three
near the foot of the screen. Over three to five steps of two ticks each it goes from
dim to bright, its middle pixel at its brightest, and back. The second round had a
step a tick and twice as many starting; the user (and a second viewer) found the
water too quick, most of all on the far shore: as many glints show at once now, each
half as fast. On the lagoon it is the painting's own
sparkle turquoise, a brighter turquoise and white; on the deep sea, three steps
paler than the water rather than white.

## The sun in the corner

The sun is just off the top right corner of the screen (at 526, -24), out of sight.
Being so far off, it is in the same corner in every room. Around it the sky lightens,
as places further down the painter's own sky ramp, the ten blues from (12, 60, 221) at
the top to (128, 195, 255) at the horizon: 12.5 places at the sun, falling off as the
2.2 power of the distance, none from 300 pixels, and never past that lightest blue, so
the sun itself never shows. A pixel takes the lighter of its own place and the glow's,
so the sky already as light low down stays as painted. Fractions are dithered with a 4
by 4 ordered pattern, as the painted sky's own bands are. Five rays cross the glow (at
0.2 to 1.25 radians below the top edge, leftwards, 0.04 wide, out to 380 pixels, up to
1.7 places more), each brightening and dimming on its own over 5 to 9 seconds, the same
sun over every room. Only colours on the ramp change in the sky.

The light passes through the leaves (the palms by the cave, the grass on the dunes): a
leaf in it goes 0.3 of a shade lighter for each place of light there, dithered, at
most two shades, up its own greens or a little yellower and as saturated, as sunlit
leaves look; so the palms' crowns are lit on the side toward the sun. The leaves and
the two pixels about them, the sky the breeze fills in behind them, are lit as they are
each frame: what stays as painted is worked out once (out of the rays) or once for a
ray's brightness, and only what a leaning plant changes is lit afresh.

The user asked whether a sun's glow in a corner would look good. The first try, off the
top left corner, they liked for its rays but wanted it on the right (the paintings'
light is not the same from rock to palm) and without the sun itself: the white about
the corner. A second try with only the rays and nothing between them looked too sharp,
and they asked for the first one's rays back, only not the sun, and for the light to
pass through the palms.

## Gulls

One to three distant gulls are already flying above the dunes on the first frame
of the beach. The Prince's room gets the opening flight even if the neighbouring
rooms were read first. Once the sky over his room is clear, another flight
comes in from the side after 15 to 35 seconds. The gulls fly on over the next
room until they pass an end of the beach.

About a third of the flights wheel over the shore for 15 to 30 seconds before
flying on. Later flights approach the turn from outside the picture. A pair
comes in from opposite sides, one joining the top of the oval and the other
the bottom. Each flies off in the direction it was turning. A gull is five pixels across
low in the sky, seven higher up: white wings with dark grey tips, beating up,
level, down, level a tick each in bursts of three to six beats, gliding with its
wrists up and its tips down between them. It is drawn only on the painting's sky,
so it passes behind the dunes, the grass and the mountains. The sky is blue and
bluer than green, which keeps the turquoise water out of it.

## The crab

A crab lives in a hole in the dry sand of the longest shore, three to nine pixels
further up the sand than a full wave runs, and now and then a second on another
stretch. Its open hole is a small dash of two darker shades of the sand there. It
starts under the sand, and the user found the hole appearing all at once too sudden:
it digs its way out for one to one and a half seconds, throwing a grain or two of damp
sand a tick out of the hole to either side (a pixel as dark as the hole or its lip,
in an arc up to four pixels high, landing two to six out), the hole opening from a
dent to half open to open and the damp sand heaping either side of it. Then it peeps
out eyes first and climbs out a row a tick, three ticks, under the sand nothing of it
showing; then it stands (now and then twitching a claw) and scuttles sideways
along the shore a pixel a tick, a little up or down the sand at times, never more
than 70 columns from its hole and never where the waves run. Seen from the front
it is seven pixels across: eyes on stalks, an orange shell lit on top, darker claws
at its sides and legs that change step as it goes, with a shadow under it.

The Prince moving within 60 pixels of it, or coming within 24, alarms it: it raises
its claws for three ticks, runs home two pixels a tick and goes down the same way it
came up, with a puff of grains. It dares out again once he is 80 pixels away, or once
he has stood still three seconds not too near, out of its open hole without digging.
Its hole stays open 20 to 40 seconds once it is in, then the sand fills it, half
filled, a dent and gone, three seconds a step; the next time it digs out again.

Walking, it leaves tiny tracks, as the user asked: a dent a pixel big every other
column it goes, on its feet row and the row below by turns (its legs either side), as
dark as the far wall of a footprint. Each stays whole two seconds, then a shade
lighter every half second, twice, and is gone, much sooner than the Prince's prints, as
the user asked; it keeps its last 48. In room 1 he walks well above the lagoon's shore, so the crab there is only
alarmed when he passes close above it; in room 2 the shore lies behind him.

## A fish

Every 25 to 50 seconds a fish leaps out of the lagoon: open water that is not the
far sea, from row 200 down (rooms 1 and 2). The second round's fish was three pixels
long and the user could see it only knowing where to look; now it is as big as it is
near. In the lowest quarter of the picture (three quarters of the way from the
horizon, row 297, down) it is twelve pixels long and flies eight to ten ticks in an
arc 14 to 20 pixels high and 16 to 24 across; from row 247 nine pixels, seven to nine
ticks, 9 to 13 high and 10 to 16 across; further off five pixels, six to eight ticks,
5 to 8 high. Its back is dark, its sides silver, its belly white, nose up as it climbs,
level, nose down as it dives, and under the water's face nothing of it shows. Where it
leaves the water and where it comes back a splash of foam is thrown up, six drops near,
four or two further off, each in an arc of three to five ticks; from where it comes back
a flat ring of lighter water spreads for six ticks, wider the nearer it is, broken as it
fades.

## A gull resting

By the lagoons (rooms 1 and 2) a single gull chooses between the plank
on the dune, the wreck, the log and the rocks of the far shore. Each
perch is a flat top of warm, dark pixels at least six columns wide with
twelve rows of air above it, between rows 140 and 300. Perches in the
current room get three times the weight of others. The first visit
starts after 3 to 10 seconds. The next starts 30 to 75 seconds after
the previous gull leaves the beach.

The gull starts outside the current room. Its flight time depends on
distance and a mean speed of 3.5 to 5.5 pixels per game tick. Separate
curves for forward travel and descent give it a shallow approach and a
flare over the wood. Each complete stroke uses seven game ticks. The
bird extends its feet and plants them on the wood. Over four ticks the
far wing slips behind the neck and the near wing folds back to the tail.
The drawings in `pop2/beach_gull.py` share a foot anchor. The eye on
the largest gull moves at most two rows per tick as it settles.

During a stay of 20 to 50 seconds it can glance down, preen its wing,
turn in steps or rest on its belly. Drawing the poses consumes no random
numbers. An approaching Prince sends it off away from him. An alarm
during descent leads directly into a climb in the direction of flight.
A natural departure usually follows the direction it faces. Horizontal
speed levels off at 5.8 pixels per tick and the climb eases into a glide.
The distant flocks have their own drawings and timing.

It is as big as its place in the picture makes it: 17 pixels tall standing on wood
that rests on the row of the Prince's feet (a gull a fifth of a man), nothing at the
horizon, drawn in the nearest of three sizes, 17, 10 or 7 pixels tall (19, 11 and 8
across). The user found the first round's gull, 11 across in front of him and 8
behind, too small. So the plank on the dune behind him has the small gull, the far
shore's rock the middle one, and the wreck and the log in front of him the big one,
which has a red spot on its bill and a darker tip as a herring gull does. White with
a mid-grey back, a dark tail, a yellow bill and pink legs, all the beach's own
colours. The Prince moving within 80 pixels of it, or coming within 40, sends it
off at once, and none comes down while he is that near.

Coming to wood nearer than the Prince (whose base, where it rests on the sand, is
lower on the screen than his floor: the wreck and the big log), on it and leaving it,
the gull is drawn over him: the user saw it fly in behind him to the log in front of
him. It is drawn with the rest of the ambience and then again once the characters
are drawn (`BeachAmbience.over_actors`, from the desert's `after_actors`), so a frame
drawn without the characters still has it. Wood behind him, as the plank on the dune,
keeps it behind him.

## A lizard

By the cave (room 0) a lizard lives in the crevices of the pile of boulders behind
the Prince, and basks on three lit boulder tops: the highest, against the mountains,
the big round one in the middle and the low one on the right, against the dunes.
Their tops are picked by hand from the painting, as lines through a few points, since
its dithering defeats a reading; each has the crevice it lives in past one end.

Six times in ten it is already out when the Prince comes in; otherwise it peeps out
of a crevice, its head only, for a second or two, then comes out. On its ledge it
lies still for two to eight seconds at a time, now and then doing two to four
push-ups (its front legs straight, head up, a tick of the four each way), turning
about or darting a few pixels along, two a tick. After 25 to 60 seconds it goes back
in, and comes out on one of the ledges 10 to 30 seconds later. Seen from the side,
nine pixels long: an orange head raised, an ochre back with a darker spot, a brown
belly flat on the warm rock and a tail tapering to its tip; running, its belly up and
its legs changing step. The ochre shows against the dark crevices behind the middle
boulder's top, and its belly and legs against the lit rock.

The Prince moving within 48 columns of it, or coming within 20, sends it running in,
three pixels a tick; it peeps out again once he is 90 columns from a ledge, or once he
has stood still four seconds not too near.

## Footprints

Where the Prince's foot comes down on the painting's sand it leaves a print: a little
hollow six to eight pixels long, its far wall in shadow on the row above his floor (a
pixel shorter at each end), its floor a shade lighter on his floor's row, and the sand it
pushed up at its near edge lit on the row below. Each print is a row nearer than the one
before, as one foot and then the other. Its shades are the painter's own of the sand,
those of the dunes' shadows and the lit sand: on the plain sand (216, 171, 113), (236,
188, 134) and (254, 232, 175). They are picked on the sand's ramp, of its hue within
eight degrees and no greyer, nearest in value; the first round picked them as the wet
sand's are, which on this sand gave grey-browns that looked like dashes of dirt, and the
user was not convinced.

With no wind on the beach a print stays 4 to 7.5 seconds whole (the user found the
8 to 15 of round 2 too long), then the loose sand slides back in: every sixteen ticks
the hollow is shallower and shorter (its far wall
the floor's shade, its floor paler, no lip; then a faint pale smudge), and then it is
gone. The newest forty stay. A new print needs a planted foot at least six pixels
from the last. Both the beach and the level 9 desert use `footprint_contact`.
It checks the floor and the foot flag with the same corrections as the dust.
As he jumps from a stand, the supporting foot moves through the air before the
game raises his body above the floor. Those frames leave no prints. A running
jump has one further exception. On pose 36 the support coordinate has moved
ahead of the planted boot from poses 34 and 35. The next print waits for the
other boot on 37. The same boot stays down through 39, and he lands on 44.

He walks well up the sand from the waves in
all three rooms, so the foam never reaches his prints and nothing washes them.

None is made on the quicksand by the cave (the user: never there), nor within eight
columns of it. The quicksand is read only in the room the game sinks him in (its desert
scenery is kind 6): wherever its four painted colours, (238, 194, 119), (233, 180, 113),
(242, 205, 141) and (236, 188, 134), are 45 per cent of the pixels in the 31 by 13 window
about a pixel. Plain sand is a twentieth of the patch and most of the rest of the room,
and the two colours it shares with the dunes' shadows are too few there; on his floor the
patch runs from about column 136 to 439.

## The quicksand taking him

The game sinks him in the quicksand by the cave with SEQS:27: ClipChar 18:0026 cuts every
desert character off at row 240, and SetupSand 18:057a draws a sprinkle of sand about
him (CUST 4/5, one then the other). The user found it a straight line with him going
into it and a little sand coming out, and asked for something better, with the
ambience only. Without the ambience the game's own stays as it was.

With it, the sprinkle gives way to the sand churned up about him (`Sinking`). The rows
just over the cut are kept as the ambience drew them before the characters, so his body
is found in them once he is drawn, and about it goes a lumpy mound of sand seen from a
little above. Over the cut it covers him two to four rows, lumpy, and boils a little as
two columns a tick change. It slopes down four columns past him either side. Below the
cut its front bulges out to three rows in the middle, a row more or less here and
there, with a clod lit or in shadow in about a third of its columns. Its top is in the
light, except on its slope away from the sun on the left, and its foot is in shadow,
darkest in front of him, so nowhere is there a straight line. It is drawn in six of the
quicksand's own colours, all in the room's palette: the painting's dither of four
colours, shaded pixel by pixel, would not show it.

Damp sand is thrown up as he falls in (eight grains) and as he struggles. Once he is
under (the game's frame 185) the sand closes over him. A last four grains are thrown,
the mound goes down a row every four ticks, and the hollow he left (10 to 16 columns,
its far wall and middle in shadow, its near lip lit) stays two seconds and fills in as
a footprint does. The game's clip, sequence and death are untouched.

## The palms and the grass in the breeze

Every 8 to 20 seconds a gust comes over, crossing the beach from one end (the same
end all the while) at 24 pixels a tick, room after room, and blows on each frond for
2.5 to 6 seconds as it reaches it. A palm's crown by the cave bends frond by frond: ten
sectors about the crown, each reached by the gust as it crosses it, so the wind
ripples through the crown from its windward side. A frond bends a pixel, stays so for
two to six ticks, comes back upright for one to three, and again until the gust has
passed. Only the frond beyond three eighths of the way out bends (`BREEZE_FROM`); the
rest of it and the 22 pixels about the crown stay still. The grass on the dunes of room
1 bends the same way, a few blades (six columns) at a time, only its upper part. Between gusts a frond now and then flutters a pixel for a
fraction of a second, about once in seven seconds a plant.

Foliage is the painting's saturated greens; a pixel that bends takes the one as far
upwind of it as it bends, wherever either is foliage, so the leaves move and the sky,
the mountains or the sand fill in behind them, all from the painting. A pixel a leaf
moves into goes with that leaf's frond, so a tip goes with it past the edge of its
sector. The crowns are picked by hand; the tufts are found as clumps of green no taller
than 30 rows and no wider than 80 columns, which leaves out the moss on the far shore's
rocks and log.

Until round 6 the whole outer crown leaned a pixel at once, more than a thousand pixels
jumping in one frame; the user asked whether the wind could be better. Round 6 bent
the fronds one by one, two pixels at the tips and one nearer the crown; the user found
it interesting but wanted it subtler, so in round 7 a frond bends only a pixel
(`BREEZE_BENDS`, which can bend more if raised), its outer half only: at most about
300 pixels change in a frame instead of 1,100. That was too subtle, so round 8 is
between the two: still a pixel, from three eighths of the way out, about 290 pixels
changing in a frame of a gust where round 6 had 420 and round 7 120. This is still a
proposal.

## Seams

The user: dying in one room and starting again in another, the effects were off
while the Prince got up and then came on all at once; none of this may show. Now:

- The level's entry (the Prince lying on the sand and getting up, seven ticks) is
  played without the world phases, so the ambience is moved there too.
- A restart (dying, or Alt+R) goes back in time with the level, as the user asked:
  going on as before made him look immortal. `LevelRenderer.restart_ambience` drops
  the `BeachWorld`, and the next is made from the seed the first began with, so the
  beach is as it was when the level began, its rooms joining it again from their
  readings in the spare time.
- `LevelRenderer.ambient_layer` uses the prepared room reading on the first frame
  and on a restart. A direct start in level two reads the room then, so the waves
  and gulls are there before he begins to get up.
- In the game's spare time (`ScenePrototype.use_spare_time`) the beach's other rooms
  are readied a step at a time, the nearest first: the room's drawing (the game's own,
  which helps without the ambience too), then its reading, a part at a time
  (`reading_beach_air`), then it joins the beach. A first walk into a room took up to
  56 ms in one frame; now about 7.
- Level one readies level two (`pop2.level_preparation.NextLevel`): its renderer with
  the room he wakes in drawn and read, so that the level's first frame has the waves.
- Those steps run on the thread that draws the frames and hears the keys. Read in one
  go, a room held up a key for 40 to 70 ms and could make the next frame late; in its
  parts (the colours and masks, the shores, the plants and perches, the quicksand, the
  sun) no step is above about 20 ms (2026-12-10, `python -m tools.spare_time_probe`).

## Cost

Walking into a room for the first time, the sand is already wet in places, as the
last waves left it, without playing the beach ahead. Reading a room costs 40 to 70 ms
once per room (2026-12-10), in parts in the spare time. A tick of all three rooms costs about half a
millisecond, and drawing one, the sun and the leaves it lights with it, under one. The surf was made
faster without changing a pixel of it (the same output, checked tick by tick): each
wave keeps its height by age and its run up the sand, waves not yet on the sand are
passed over, and its pixels are worked out only where they are, which took about a
third off its moving and a sixth off its drawing.

`tests/test_beach_ambience.py` covers the reading, the waves, the animals and the integration
(the level-two tests need the imported desert resources).
