# Beach ambience (level 2)

An optional port effect, not a recovered behavior: the original beach has no
surf, gulls, crabs, lizards or breeze. `pop2/beach_ambience.py` draws it while Ambient effects
(Options page, under Display; Alt+A) is on, the same switch as the caves' and the
ruins' ambience. It reads each of the three rooms from its own painting, draws
only colours of the beach's palette (CTBL 3500) or of the painting, moves once
per game tick and uses a private random generator, so it cannot change the game.
`Desert.level_events` advances it; `LevelRenderer.ambient_layer` draws it behind
the actors.

The user chose the ideas on 2026-12-02, in this order: the surf, sun glints on
the water, far gulls, a crab (and perhaps other small animals), wet footprints
washed by the foam, and palms swaying. Each is reviewed in motion before the next.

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
a pixel either side, clear of the animations. About 0.25 glints start a tick for
every thousand pixels of it, twice that on the deep sea, since a far pixel is more
sea. A glint is a dash along the water, one pixel at the horizon and up to three
near the foot of the screen. Over three to five ticks it goes from dim to bright,
its middle pixel at its brightest, and back. On the lagoon it is the painting's own
sparkle turquoise, a brighter turquoise and white; on the deep sea, three steps
paler than the water rather than white.

## Gulls

Far off over the sea, gulls: the first 2 to 6 seconds after the Prince comes in,
then a flight every 15 to 35 seconds, of one, two or three (the ruins' far bats
taught that a rarer flight goes unseen). About a third of the flights wheel over
the shore for 15 to 30 seconds first, a pair on the one round across from each
other, then fly off the way they were going round. A gull is five pixels across
low in the sky, seven higher up: white wings with dark grey tips, beating up,
level, down, level a tick each in bursts of three to six beats, gliding with its
wrists up and its tips down between them. It is drawn only on the painting's sky,
so it passes behind the dunes, the grass and the mountains. The sky is blue and
bluer than green, which keeps the turquoise water out of it.

## The crab

A crab lives in a hole in the dry sand of the longest shore, three to nine pixels
further up the sand than a full wave runs, and now and then a second on another
stretch. Its hole is a small dash of two darker shades of the sand there. It peeps
out eyes first, then stands (now and then twitching a claw) and scuttles sideways
along the shore a pixel a tick, a little up or down the sand at times, never more
than 70 columns from its hole and never where the waves run. Seen from the front
it is seven pixels across: eyes on stalks, an orange shell lit on top, darker claws
at its sides and legs that change step as it goes, with a shadow under it.

The Prince moving within 60 pixels of it, or coming within 24, alarms it: it raises
its claws for three ticks, runs home two pixels a tick and goes in. It dares out
again once he is 80 pixels away, or once he has stood still three seconds not too
near. In room 1 he walks well above the lagoon's shore, so the crab there is only
alarmed when he passes close above it; in room 2 the shore lies behind him.

## A fish

Every 25 to 50 seconds a fish leaps out of the lagoon: open water that is not the
far sea, from row 200 down. It flies six to nine ticks in an arc four to eight
pixels high at the foot of the screen (less further off) and six to twelve across,
three pixels long, its back dark, tilted as it climbs, levels and dives. A splash
of foam marks where it leaves the water and where it comes back, and from there a
flat ring of lighter water spreads for six ticks, broken as it fades.

## A gull resting

By the lagoons (rooms 1 and 2, not by the cave) a gull now and then comes down to
rest on the painting's wood: the plank on the dune, the wreck's timbers, the log
and the rocks of the far shore. A perch is a flat top at least six columns wide of
warm, darker-than-sand colour with twelve rows of open air above it, between rows
140 and 300, its gull's feet on the row above its middle. Its first gull comes 3 to
10 seconds after the Prince does, flies in from either side over 45 to 70 ticks,
gliding part of the way, slowing as it comes down and landing wings up and legs
down for four ticks. It stands 20 to 50 seconds, turning about now and then and at
times sitting on its belly for a few seconds, then takes off the way it faces (now
and then the other) and flies off climbing. The next comes 30 to 75 seconds later.

On wood that rests in front of the Prince's feet (its foot lower on the screen than
his) it is the nearer gull, eleven pixels across standing; behind him, eight. White
with a mid-grey back, a dark tail, a yellow bill and pink legs, all the beach's
own colours. The Prince moving within 80 pixels of it, or coming within 40, sends
it off at once, and none comes down while he is that near.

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

Where the Prince's foot comes down on the painting's sand it leaves a print, as on
level 9's dunes: six to eight pixels long, two rows darker than the sand, the far row
darker and a pixel shorter at each end. With no wind on the beach a print stays 8 to
15 seconds whole, then the loose sand slides back in from its ends, a pixel each end
every eight ticks; the newest forty stay. A new print only where his foot has moved on
six pixels from the last, so standing still leaves one. He walks well up the sand from
the waves in all three rooms, so the foam never reaches his prints and nothing washes
them.

## The palms and the grass in the breeze

Every 8 to 20 seconds a gust comes over, crossing the room from one side (the same
side all the while the Prince is in the room) at 24 pixels a tick, and blows on each
plant for 2.5 to 6 seconds as it reaches it. Leaning, the tips of the three palms'
fronds by the cave (beyond 22 pixels from the crown they hang from) and the upper half
of each tuft of grass on the dunes of room 1 move a pixel with the wind: three to nine
ticks over, one to three back, again and again until the gust has passed. Foliage is
the painting's saturated greens; a pixel that leans takes the one a pixel upwind of
it wherever either is foliage, so the leaves move and the sky, the mountains or the
sand fill in behind them, all from the painting. The crowns are picked by hand; the
tufts are found as clumps of green no taller than 30 rows and no wider than 80
columns, which leaves out the moss on the far shore's rocks and log.

## Cost

Walking in, the sand is already wet in places, as the last waves left it, without
playing the beach ahead. Reading a room costs about 20 ms once per room; a tick
costs about a millisecond.

`tests/test_beach_ambience.py` covers the reading, the waves, the animals and the integration
(the level-two tests need the imported desert resources).
