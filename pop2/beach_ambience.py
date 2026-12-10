"""Level two's beach, as part of the optional ambient effects (a port addition: the
original draws none of it). Read from each room's own painting, drawn in the palette's
own colours, moved once a game tick. Its random numbers come from a private generator,
so turning it on cannot change the game.

The surf: along every edge of the water on the sand, waves come in and run up the sand a
few pixels and back. Each shows first as a broken line of shallow water running in over
the lagoon, then as a film of water up the sand with a line of foam at its front; going
back, it leaves a broken lace of foam where it reached, for a few ticks, and the sand it
covered wet and darker, the wet edge then going back towards the water a pixel at a time.
Waves run further up the sand near the foot of the screen than at the horizon.

Glints: the sun glinting on the open water, short dashes that brighten and go in a
few ticks, longer near the foot of the screen, paler on the deep sea.

The sun: off the top right corner, out of sight; the sky lightens about it down the
painter's own sky ramp, dithered, with a few rays brightening and dimming, and the
leaves it falls on are lighter.

Gulls: now and then one, two or three gulls far off over the sea, crossing the sky
or wheeling over the shore a while first, white with dark wingtips, flapping in
bursts and gliding, seen only against the sky.

A crab: it lives in a hole in the dry sand above the waves, digs its way out throwing
sand, comes out eyes first, stands, scuttles sideways along the shore leaving tiny
tracks, and runs back into its hole when the Prince comes near; the sand fills the hole
a while after.

A fish: now and then it leaps out of the lagoon in an arc, as big as it is near, with
drops thrown up where it leaves the water and comes back, and rings spreading from there.

A gull resting: now and then a gull flies in and comes down on the wood (the planks,
the raft, the big log), stands a while and flies off, at once if the Prince comes near;
as big as its place in the picture makes it, flying as standing; over the Prince when
its wood is nearer than he is.

A lizard: by the cave it lives in the crevices of the boulders, peeps out, basks on their
lit tops doing push-ups now and then, darts along and runs in when the Prince comes near.

Footprints: where his foot comes down on the sand, staying a while before the sand
slides back in.

The breeze: now and then a gust crosses the beach, and the tips of the palms' fronds and
the tops of the grass lean a pixel with it as it reaches them.

The rooms are one place: each room's effects keep going while the Prince is in another,
and the gulls, the resting gull and the breeze go from room to room.
"""

from dataclasses import dataclass, field, replace
import math
import random

import numpy
from PIL import Image

from pop2.stepwise import completed

BEACH_LEVELS = frozenset({2})
WIDTH, HEIGHT = 510, 365
# The rooms of a beach side by side, left to right (port indices): by the cave, where he
# wakes, and the far shore with the log. Its effects keep going in the rooms he is not in,
# and the gulls, the resting gull and the breeze go from one to the next.
BEACH_STRIPS = {2: (0, 1, 2)}

# -- reading a painting -------------------------------------------------------------------
# An edge of the water: this many pixels of sand on one side of it and of water on the
# other, down a column.
EDGE_RUN = 3
EDGE_GAP = 2           # pixels of the painted edge between them, at most
# Columns whose edges are this many rows apart, or less, belong to one shore.
SHORE_JOIN = 3
SHORE_GAP = 2          # columns an edge may miss and stay one shore
SHORTEST_SHORE = 12    # columns
# How far up the sand a wave may run, by how far down the picture its edge lies: a
# pixel at the horizon, NEAR_REACH at the foot of the screen.
HORIZON_Y, NEAR_Y = 110, 360
FAR_REACH, NEAR_REACH = 1.0, 7.0
# Pixels clear of the native animations (the planks and the rock in the water).
ANIMATION_MARGIN = 3

# -- the waves ------------------------------------------------------------------------------
TICKS_BETWEEN_WAVES = (34, 76)
FIRST_WAVE = (2, 30)
WAVE_STRENGTH = (0.55, 1.0)
# A wave's ticks: coming in over the water, running up the sand (longer for a longer
# reach), at its top, and back.
SWELL_TICKS = (6, 9)
RISE_TICKS = (7, 12)
HOLD_TICKS = (1, 3)
FALL_TICKS = (14, 22)
# The front's lobes along the shore: two waves of these lengths (columns) mixed.
LOBE_LENGTHS = ((24, 44), (60, 110))
LOBE_DEPTH = 0.45
# A wave meets the shore at a slant: it comes to one end first and runs along the
# shore this many columns a tick, a few ticks more or less in places.
SLANT_SPEED = (18, 45)
SLANT_WOBBLE = 3
# Coming in: a broken line of shallow water, at first this many reaches out from the
# edge; only where a wave runs up at least SWELL_REACH pixels.
SWELL_OUT = 2.0
SWELL_REACH = 3.0
SWELL_DASHES = (4, 14)     # columns of a piece of it
SWELL_BREAKS = (1, 4)      # columns between two pieces
# He finds the sand wet in places, up to this share of what a wave may cover, drying.
WET_START = 0.7

# Shallow water: the film of a wave over the sand, and its line coming in.
SHALLOW = (1, 168, 172)
# A wave shows on the sand, a pixel at least, while this high.
SHOWS_FROM = 0.25
# Foam: the crest is white with a few pale pixels, two deep where the waves are big; as
# the wave goes back its front keeps only some, pale; where it reached, a broken lace
# stays a few ticks.
FOAM = (253, 253, 253)
FOAM_PALE = (124, 208, 191)
FOAM_FADED = (103, 201, 195)
CREST_PALE = 0.22
THICK_REACH = 4.5          # pixels a full wave runs up, for foam two pixels deep
THICK_FOAM = 0.5           # share of its columns
BACK_FOAM = 0.35
LACE_PIECES = (1, 6)       # columns of a piece of lace
LACE_BREAKS = (2, 7)       # columns between two pieces
LACE_TICKS = (4, 12)       # a piece, a tick more or less a column
LACE_PALE = 6              # last ticks of a lace pixel, pale foam, the last LACE_FADES faded
LACE_FADES = 3
# Wet sand: as dark as the wave left it for a while, then its edge goes back towards
# the water a pixel at a time, the edge pixel a shade lighter. The ticks change slowly
# along the shore (columns), a tick or two more or less a wave.
WET_DARKER = 0.12
DRYING_DARKER = 0.06
WET_TURN = 6               # degrees of hue a wet shade may differ from the dry sand
WET_HOLD = (10, 24)
DRY_STEP = (6, 12)         # ticks a pixel
DRY_LENGTHS = ((8, 20), (30, 60))
WET_JITTER = 2

# -- glints of the sun on the water ---------------------------------------------------------
# Open water: water this many rows above and below, and a pixel either side.
OPEN_ROWS = 2
GLINT_RATE = 0.125         # new glints a tick, for every thousand pixels of open water
DEEP_GLINTS = 2.0          # times as many on the deep sea (each pixel is more sea, far off)
# A glint: a short dash along the water, a pixel at the horizon and up to GLINT_LONGEST
# near the foot of the screen, brightening and dimming over its steps, each GLINT_HOLD
# ticks (the user found one tick a step too quick: as many glints at once, half as often).
GLINT_LONGEST = 3
GLINT_STEPS = ((0, 2, 0), (0, 1, 2, 0), (0, 1, 2, 1, 0), (1, 2, 0))   # 0 dim, 1 bright, 2 its middle at its brightest
GLINT_HOLD = 2
# Its colours (dim, bright, brightest) on the turquoise lagoon and on the deep sea.
LAGOON_GLINT = ((3, 175, 172), (69, 214, 214), FOAM)
DEEP_GLINT = ((1, 125, 140), (79, 192, 199), (124, 208, 191))
DEEP_GREEN = 120           # water at most this green is the deep sea

# -- gulls far off over the sea -------------------------------------------------------------
# The first come 2-6 s after the Prince comes to the beach, then a flight every 15-35 s
# while none is over the room he is in: one, two or three crossing the sky, or one or two
# wheeling over the shore a while first. They fly on over the rooms next door and go
# GULL_OFF pixels past either end of the beach.
FIRST_GULLS = (24, 72)
GULL_OFF = 12
TICKS_BETWEEN_GULLS = (180, 420)
GULLS_A_FLIGHT = ((1, 0.5), (2, 0.35), (3, 0.15))
WHEELING = 0.35            # share of the flights that wheel first
WHEEL_TICKS = (180, 360)
WHEEL_WIDTH, WHEEL_DEPTH = (26, 52), (5, 11)   # pixels across and up and down
WHEEL_TURN = (0.035, 0.06)                     # radians a tick
WHEEL_DRIFT = 0.15                             # pixels a tick
# A flight keeps loosely together: each gull behind the first and above or below it.
GULL_BEHIND, GULL_ABOVE = (10, 40), (-10, 10)
# Rows with this many pixels of sky make the sky a gull flies in, inside this margin
# above and below; a sky must be this tall to have gulls.
GULL_SKY_ROW, GULL_MARGIN, GULL_LEAST_SKY = 60, (8, 12), 30
# A gull's pixels: white wings with dark tips, drawn only on the sky (so it passes behind
# the dunes and the mountains).
GULL_INKS = dict(W=FOAM, G=(127, 127, 127))
GULL_BOB = (1.0, 2.5)      # pixels up and down as it flies
GULL_BOB_TICKS = (40, 80)
# Its wingbeat: up, level, down, level, a tick each; beats in bursts, glides between.
GULL_BEATS = (3, 6)
GULL_GLIDE = (14, 40)

# -- a crab on the shore -------------------------------------------------------------------
# It lives in a hole in the dry sand above the waves, this many pixels further up the
# sand than a full wave runs, and goes about along the shore no further than CRAB_RANGE
# from it. A second crab, on another stretch, now and then.
CRAB_HOME = (3, 9)
CRAB_RANGE = 70
SECOND_CRAB = 0.4
# Out of its hole: it stands (now and then twitching a claw), then scuttles sideways a
# pixel a tick, a little up or down the sand at times. The Prince moving within
# CRAB_NEAR pixels of it, or coming within CRAB_TOO_NEAR, alarms it: it raises its
# claws, runs to its hole two pixels a tick and goes in. It peeps out, eyes first, once
# he is CRAB_CLEAR away, or once he has stood still CRAB_CALM ticks not too near.
CRAB_STAND = (12, 60)
CRAB_SCUTTLE = (6, 30)
CRAB_TWITCH = 0.04
CRAB_DRIFT = 0.12
CRAB_NEAR, CRAB_TOO_NEAR, CRAB_CLEAR = 60, 24, 80
CRAB_CALM = 36
CRAB_ALARM = 3
CRAB_HIDE = (60, 200)
CRAB_PEEP = (10, 30)
CRAB_FIRST = (6, 40)
# It starts under the sand, and digs its way out (CRAB_DIG ticks), throwing damp sand out
# of its hole to either side, where it heaps; it climbs out a row a tick and, when it runs
# home, goes down the same way. Once it is in, the hole stays open a while, then the sand
# fills it a step at a time, and it digs out again the next time.
CRAB_DIG = (12, 20)
CRAB_CLIMB = 3                  # ticks climbing out or going in, a row each
CRAB_HOLE_OPEN = (240, 480)
CRAB_FILL_STEP = 36             # ticks a step of the hole filling in
CRAB_HOLE_STEPS = 3             # open, half filled, a dent; then none
GRAIN_TICKS = (3, 5)            # ticks a grain is in the air
GRAIN_HIGH = (1.5, 4.0)         # pixels it goes up
GRAIN_ACROSS = (0.4, 1.2)       # pixels a tick it goes out
DIG_GRAINS = 0.5                # the share of its ticks digging it throws two grains, not one
# Its heaps either side, as its hole opens: (dx, dy, shade) from the middle of the hole.
CRAB_HEAPS = ((-3, 0, 2), (2, 0, 2), (-4, 0, 2), (3, 0, 2), (-3, -1, 'lit'))
# Walking it leaves tiny tracks (the user, 2026-12-02): a dent a pixel big every other
# column it goes, on its feet row and the row below by turns (its legs either side), as
# dark as the far wall of a footprint; whole CRAB_TRACK_HOLD ticks, then a shade lighter
# every CRAB_TRACK_FADE ticks, and gone, much sooner than the Prince's prints (the user,
# again: they could go sooner). It keeps its last CRAB_TRACKS_KEPT.
CRAB_TRACK_HOLD, CRAB_TRACK_FADE, CRAB_TRACKS_KEPT = 24, 6, 48
CRAB_TRACK_SHADES = ('deep', 'mid', 'pale')
# Its inks: shell, lit shell, claws, legs and eyes; and how much darker than the sand
# its shadow and its hole are.
CRAB_INKS = dict(R=(214, 80, 2), L=(240, 144, 50), C=(173, 71, 1), D=(114, 44, 2), E=(80, 20, 0))
CRAB_SHADOW, CRAB_HOLE, CRAB_HOLE_LIP = 0.16, 0.38, 0.2

# -- a fish leaping in the lagoon -------------------------------------------------------------
# Now and then a fish leaps out of the lagoon (not the far sea, and only this far down the
# picture), in an arc over the water, as big as it is near: drops thrown up where it
# leaves the water and where it comes back, and rings spreading from there.
FISH_FIRST = (120, 360)
FISH_EVERY = (300, 600)
FISH_NEAREST_Y = 200
# By the share of the way from the horizon to the foot of the screen it leaps at, at
# least: its size, its ticks in the air, how high (pixels) and how far across it goes.
FISH_SIZES = ((0.75, 'big', (8, 10), (14, 20), (16, 24)),
              (0.55, 'medium', (7, 9), (9, 13), (10, 16)),
              (0.0, 'small', (6, 8), (5, 8), (6, 10)))
FISH_INKS = dict(B=(81, 110, 107), b=(111, 136, 138), S=(215, 229, 195), W=FOAM, E=(45, 48, 39))
FISH_DROPS = dict(big=6, medium=4, small=2)        # drops of each splash
DROP_TICKS = (3, 5)
DROP_HIGH = dict(big=(2.0, 5.0), medium=(1.5, 3.5), small=(1.0, 2.0))
RING_TICKS = 6
RING_GROW = dict(big=1.8, medium=1.4, small=1.2)   # pixels a tick a ring widens
RING_FLAT, RING_DEEPEST = 0.3, 2      # a ring's height, of its width, and at most
RING_COLOURS = (FOAM_PALE, LAGOON_GLINT[1], LAGOON_GLINT[0])   # spreading, then fading

# -- a gull that comes down to rest on the wood -----------------------------------------------
# Perches: flat tops of the wood on the beach (the planks, the raft, the big log), found
# in the painting: a run of columns at least PERCH_RUN wide whose wood has open air
# PERCH_CLEAR rows above it, between rows PERCH_TOP and PERCH_BOTTOM. A gull is as tall
# as the wood's place in the picture makes it: PERCH_TALL pixels standing on wood that
# rests on the row of the Prince's feet (PERCH_FEET_ROW), nothing at the horizon; it is
# drawn in the size nearest that.
PERCH_RUN, PERCH_CLEAR, PERCH_TOP, PERCH_BOTTOM = 6, 12, 140, 300
PERCH_TALL, PERCH_FEET_ROW = 17, 226
# Now and then a gull flies in to one of them, anywhere on the beach (a perch in the room
# he is in PERCH_HERE times as likely), stands a while (turning about, resting on its
# belly at times) and flies off; the Prince moving within PERCH_ALARM pixels of it, or
# coming within PERCH_TOO_NEAR, sends it off at once, and none comes while he is that
# near. It flies in from PERCH_FROM pixels off, out of sight of his room.
PERCH_FIRST = (36, 120)
PERCH_STAY = (240, 600)
PERCH_AWAY = (360, 900)
PERCH_ALARM, PERCH_TOO_NEAR = 80, 40
PERCH_HERE = 3
PERCH_FROM = (240, 400)
PERCH_SPEED = (3.5, 5.5)    # pixels a tick flying in, on the whole way
PERCH_EASE = 1.6            # how it slows coming down (1: not at all)
PERCH_TURN, PERCH_REST, PERCH_REST_TICKS = 0.012, 0.004, (40, 120)
PERCH_INKS = dict(W=FOAM, w=(233, 218, 201), G=(144, 140, 135), g=(127, 127, 127), K=(45, 48, 39),
                  Y=(240, 195, 90), y=(205, 140, 61), R=(214, 80, 2), k=(45, 48, 39), L=(240, 155, 136))

# -- a lizard on the boulders by the cave -------------------------------------------------------
# Its ledges: the lit tops of the boulders behind the Prince by the cave (room 0), picked
# by hand from the painting, whose dithering defeats a reading. Each is a line through
# (x, feet row) points, with the crevice it lives in past one end (-1 its left, 1 its right).
LIZARD_LEDGES = {
    (2, 0): (
        (((229, 67), (231, 66), (232, 65), (243, 65), (244, 66), (245, 67)), -1),
        (((214, 96), (219, 96), (226, 98), (232, 99), (238, 100)), -1),
        (((272, 103), (277, 102), (283, 103), (290, 104)), -1),
    ),
}
LIZARD_LENGTH = 9
LIZARD_OUT_AT_FIRST = 0.6       # the share of visits it is already out, basking
LIZARD_FIRST = (24, 96)         # ticks before it peeps out, when it is not
LIZARD_PEEP = (8, 24)           # ticks its head shows before it comes out
LIZARD_STAY = (300, 720)        # ticks out before it goes in of itself
LIZARD_IN = (120, 360)          # ticks in before it comes out again
LIZARD_FREEZE = (24, 96)        # ticks still between darts
LIZARD_DART = (3, 12)           # pixels a dart goes
LIZARD_SPEED, LIZARD_FLEE = 2, 3      # pixels a tick
LIZARD_BOB, LIZARD_BOBS = 0.012, (2, 4)   # the chance a still tick starts push-ups; how many
LIZARD_TURN = 0.006
# The Prince moving within LIZARD_NEAR columns of it, or coming within LIZARD_TOO_NEAR,
# sends it in; it comes out again once he is LIZARD_CLEAR away or has stood still
# LIZARD_CALM ticks not too near.
LIZARD_NEAR, LIZARD_TOO_NEAR = 48, 20
LIZARD_CLEAR, LIZARD_CALM = 90, 48
LIZARD_INKS = dict(H=(240, 144, 50), h=(173, 71, 1), B=(240, 195, 90), b=(205, 140, 61), T=(175, 113, 45),
                   t=(141, 116, 73), D=(145, 98, 43), L=(107, 70, 20))

# -- footprints in the dry sand ------------------------------------------------------------------
# Where the Prince's foot comes down on the sand it leaves a print, a little hollow drawn
# in the painter's own shades of the sand (those of the dunes' shadows): its far wall in
# shadow, its floor a shade lighter, and the sand it pushed up at its near edge lit, each
# print a row nearer than the one before, as one foot and then the other. With no wind
# here they stay PRINT_HOLD ticks whole, then the loose sand slides back in, the hollow
# shallower and shorter every PRINT_FADE ticks until it is gone. A new print only where
# his foot has moved on PRINT_APART pixels from the last; the newest PRINTS_KEPT stay.
# The user found 8 to 15 seconds whole too long: 4 to 7.5.
PRINT_WIDTH = (6, 8)
PRINT_HOLD, PRINT_FADE, PRINT_APART = (48, 90), 16, 6
PRINTS_KEPT = 40
# The shades, as changes of the sand's value: on the painter's ramp of the sand, of its hue
# within PRINT_TURN degrees and no greyer (the first round's shades, picked as the wet
# sand's are, came out grey; the user was not convinced). 'lit' is the next lighter.
PRINT_SHADES = dict(deep=-0.15, mid=-0.07, pale=-0.045, lit=0.0)
PRINT_TURN = 8
# Each stage of a print, whole then filling in: rows from the far one (the row above his
# floor) of (shade, columns in from each end).
PRINT_STAGES = (
    (('deep', 1), ('mid', 0), ('lit', 1)),
    (('mid', 1), ('pale', 0)),
    (('pale', 1), ('pale', 2)),
)
# The quicksand by the cave (the room the game sinks him in, its desert scenery kind 6):
# where its four painted colours are QUICKSAND_SHARE of the pixels in a window this big
# about a pixel. No print is made within PRINT_CLEAR columns of it.
QUICKSAND_KIND = 6
QUICKSAND = ((238, 194, 119), (233, 180, 113), (242, 205, 141), (236, 188, 134))
QUICKSAND_WINDOW, QUICKSAND_SHARE = (31, 13), 0.45
PRINT_CLEAR = 8

# -- the quicksand taking him ---------------------------------------------------------------------
# When the game sinks him in the quicksand by the cave (SEQS:27), the game cuts him off
# at a straight line (ClipChar 18:0026, row SINK_SURFACE) with a sprinkle of sand about
# him. With the ambience the sprinkle gives way to the sand churned up about him, in a
# few of the quicksand's own colours (SINK_INKS: the painting's dither of four would not
# show it): a lumpy mound of sand round his body where it goes in, seen from a little
# above: over the cut it covers him up to SINK_HIGH rows (lumpy, boiling a little as
# SINK_CHURN columns a tick change) and slopes down SINK_SPREAD columns past him either
# side; below it its front bulges out to SINK_LIP rows in the middle, a row more or less
# here and there, with a clod lit or in shadow in about SINK_CLODS of its columns. Its
# top is in the light (not on its slope away from the sun, on the left) and its foot in
# shadow, so nowhere is there a straight line. Damp sand is thrown up as he falls in (SINK_SPLASH
# grains) and as he struggles (SINK_GRAINS a tick). Once he is under (the game's frame
# SINK_GONE) the sand closes over him: a last few grains, the mound goes down a row every
# SINK_SETTLE ticks, and the hollow he left (SINK_HOLLOW_WIDTH wide, its far wall and
# middle in shadow, its near lip lit) stays SINK_HOLLOW ticks and fills in a stage every
# PRINT_FADE ticks, as a footprint does.
SINK_SEQUENCE, SINK_GONE, SINK_SURFACE = 27, 185, 240
SINK_ROWS, SINK_SPREAD, SINK_HIGH, SINK_LIP, SINK_CHURN, SINK_CLODS = 6, 4, (2, 4), 3, 2, 0.3
SINK_SPLASH, SINK_CLOSE, SINK_GRAINS = 8, 4, 0.6
SINK_SPLASH_HIGH = (3.0, 7.0)
SINK_SETTLE, SINK_HOLLOW, SINK_HOLLOW_WIDTH = 4, 24, (10, 16)
SINK_INKS = dict(lit=(242, 205, 141), sand=(238, 194, 119), pale=(233, 180, 113), mid=(233, 175, 94),
                 deep=(213, 160, 86), wet=(205, 140, 61))
# Each stage of the hollow, whole then filling in: (row below the cut, ink, share of its
# width) from its far wall to its near lip.
SINK_HOLLOW_STAGES = (
    ((-1, 'deep', 0.6), (0, 'mid', 1.0), (0, 'deep', 0.5), (1, 'lit', 0.8)),
    ((-1, 'mid', 0.4), (0, 'pale', 0.9), (0, 'mid', 0.4), (1, 'lit', 0.5)),
    ((0, 'pale', 0.5),),
)

# -- the palms and the grass in the breeze ----------------------------------------------------------
# Foliage: the painting's saturated greens (green over red and blue by these, red low).
# Now and then a gust comes over, crossing the room from one side, and as it reaches
# each frond of the palms (a sector of the crown, PALM_SECTORS about it) and each few
# blades of the grass (GRASS_BLADES columns), they bend with it, one after the other as
# it crosses them: the tips most, BREEZE_BENDS pixels, less nearer the crown or the foot
# (with one, beyond BREEZE_FROM of the way out), none within PALM_STILL pixels of the crown or the
# lower GRASS_STILL of a tuft. A frond bends a pixel at a time up to fully, stays so for
# BREEZE_PEAK ticks, comes back a pixel at a time, stays upright for BREEZE_BACK ticks and
# again while the gust lasts; then it settles a pixel a tick. Between gusts a
# frond now and then flutters a pixel for FLUTTER_TICKS (FLUTTER a tick, a plant).
FOLIAGE_GREEN, FOLIAGE_RED = (28, 25), 110
# The crowns the palms' fronds hang from, by the cave, picked by hand from the painting.
PALM_CROWNS = {(2, 0): ((195, 10), (347, 7), (433, 7))}
PALM_STILL, PALM_REACH, PALM_LOWEST = 22, 75, 58
PALM_SECTORS, GRASS_BLADES = 10, 6
GRASS_STILL = 0.5               # the share of a tuft's height, from its foot, that does not move
GRASS_GAP, GRASS_LEAST = 6, 40  # columns between tufts; pixels of green to be one
GRASS_TALLEST, GRASS_WIDEST = 30, 80    # bigger is moss scattered over rocks, not a tuft
BREEZE_FIRST = (12, 60)
BREEZE_EVERY = (96, 240)        # ticks between gusts
BREEZE_TICKS = (30, 72)         # how long one blows on a frond
BREEZE_SPEED = 24               # pixels a tick a gust crosses the room
BREEZE_BENDS, BREEZE_PEAK, BREEZE_BACK = 1, (2, 6), (1, 3)   # subtler, the user asked (rounds 7, 8)
BREEZE_FROM = 0.375             # how far out along a frond (0 still, 1 the tip) it starts to bend
FLUTTER, FLUTTER_TICKS = 0.012, (2, 4)

# -- the sun's light in the corner of the sky ---------------------------------------------
# The sun is just off the top right corner, out of sight, and being far off it is there
# in every room. Around it the sky lightens, as places further down the painter's own sky
# ramp, dithered as the sky is: SUN_STEPS places at the sun, less further off, none from
# SUN_REACH, never past the ramp's lightest blue, so the sun itself never shows (the user,
# 2026-12-02: the rays as they were, only not the sun, and on the right; the paintings'
# light is not the same from rock to palm). The sky as light already, low down, stays as
# it is. A few rays cross the glow, each brightening and dimming slowly on its own.
SKY_RAMP = ((12, 60, 221), (25, 75, 225), (38, 90, 229), (51, 105, 232), (64, 120, 236), (76, 135, 240),
            (89, 150, 244), (102, 165, 248), (115, 180, 252), (128, 195, 255))
SUN_AT = (WIDTH + 16, -24)
SUN_STEPS, SUN_REACH, SUN_FALL = 12.5, 300, 2.2
# (angle from the top of the screen, leftwards, radians; strength) of each ray.
SUN_RAYS = ((0.20, 1.0), (0.45, 0.8), (0.72, 1.0), (1.0, 0.7), (1.25, 0.9))
SUN_RAY_WIDTH, SUN_RAY_REACH, SUN_RAY_STEPS = 0.04, 380, 1.7
SUN_RAY_TICKS = (60, 110)       # ticks a ray takes to brighten, dim and brighten again
SUN_RAY_LEVELS = 12             # how finely a ray's brightness is kept
# The light passes through the leaves of the palms and the grass (the user, 2026-12-02):
# each leaf it falls on goes LEAF_LIFT shades a place of light lighter (dithered, at most
# LEAF_MOST), up its own greens or a little yellower, as sunlit leaves are. What the
# breeze moves is lit afresh each frame, as it is then; LEAF_CLEAR pixels about the
# leaves with it, the sky the breeze fills in behind them.
LEAF_LIFT, LEAF_MOST, LEAF_CLEAR = 0.3, 2, 2
LEAF_YELLOWER, LEAF_TURN, LEAF_SATURATION = 30, 8, 0.85
BAYER = numpy.array([[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]) / 16 + 1 / 32


@dataclass(frozen=True, eq=False)
class SunReading:
    """A room's sky about the sun: what is always lighter, each ray's pixels, and the
    leaves it falls on (lit each frame, as they are then)."""

    still: tuple                # (xs, ys, colours) the glow without its rays
    rays: tuple                 # per ray: (xs, ys, painted place, glow, weight, dither)
    leaves: 'SunLeaves | None' = None
    lit: dict = field(default_factory=dict)   # {(ray, level): its pixels}, as asked for

    def pixels(self, pulses):
        """The glow, its rays as bright as pulses (one level each) say."""
        parts = [self.still] if len(self.still[0]) else []
        for index, level in enumerate(pulses):
            key = index, level
            if key not in self.lit:
                self.lit[key] = self.ray(index, level)
            if self.lit[key] is not None:
                parts.append(self.lit[key])
        return parts

    def ray(self, index, level):
        """(xs, ys, colours) of a ray as bright as level, or None if it shows nowhere."""
        xs, ys, place, glow, weight, dither = self.rays[index]
        light = glow + weight * level / SUN_RAY_LEVELS
        light = numpy.floor(light) + (light - numpy.floor(light) > dither)
        light = numpy.maximum(place, numpy.minimum(light.astype(int), len(SKY_RAMP) - 1))
        changed = light != place
        if not changed.any():
            return None
        return xs[changed], ys[changed], numpy.asarray(SKY_RAMP)[light[changed]]


@dataclass(frozen=True, eq=False)
class SunLeaves:
    """The sun's light over the leaves and what the breeze moves about them: their
    pixels, the light there (glow, the ray each is in, -1 for none, and its weight at its
    brightest) and, for each colour found there (kinds, packed), its place on the sky
    ramp (-1 if none) and its leaf shades, lighter and lighter (itself if it is no leaf).
    painted is each pixel's kind as painted; leaning, for each plant, {(part, bend, way):
    (its pixels the bend changes, their kinds then)}. What stays as painted is worked out once (the
    pixels out of the rays) or once a ray's level; only what a leaning plant changes is
    lit afresh."""

    xs: numpy.ndarray
    ys: numpy.ndarray
    glow: numpy.ndarray
    ray: numpy.ndarray
    weight: numpy.ndarray
    dither: numpy.ndarray
    kinds: numpy.ndarray
    places: numpy.ndarray
    shades: numpy.ndarray       # [kind, lift, RGB]
    painted: numpy.ndarray
    leaning: tuple
    lit: dict = field(default_factory=dict)   # {None: out of the rays, (ray, level): in it}

    def colours(self, which, kinds, light):
        """The colours of pixels which (indices), of kinds, in light."""
        dither = self.dither[which]
        place = self.places[kinds]
        steps = numpy.floor(light) + (light - numpy.floor(light) > dither)
        lifted = light * LEAF_LIFT
        lift = numpy.minimum(numpy.floor(lifted) + (lifted - numpy.floor(lifted) > dither), LEAF_MOST).astype(int)
        colours = self.shades[kinds, numpy.where(place < 0, lift, 0)]
        sky = (place >= 0) & (steps > place)
        colours[sky] = numpy.asarray(SKY_RAMP)[numpy.minimum(steps[sky], len(SKY_RAMP) - 1).astype(int)]
        return colours

    def part(self, which, light):
        """(xs, ys, colours) of pixels which as painted, in light, where they change."""
        kinds = self.painted[which]
        colours = self.colours(which, kinds, light)
        changed = (colours != self.shades[kinds, 0]).any(axis=1)
        return self.xs[which][changed], self.ys[which][changed], colours[changed]

    def parts(self, pulses):
        """What the light changes of the leaves as painted, the rays as bright as pulses."""
        if None not in self.lit:
            which = numpy.nonzero(self.ray < 0)[0]
            self.lit[None] = self.part(which, self.glow[which])
        parts = [self.lit[None]]
        for index, level in enumerate(pulses):
            key = index, level
            if key not in self.lit:
                which = numpy.nonzero(self.ray == index)[0]
                self.lit[key] = self.part(which, self.glow[which] + self.weight[which] * (level / SUN_RAY_LEVELS))
            parts.append(self.lit[key])
        return parts

    def light(self, pixels, pulses, plants=()):
        """Lights pixels ([y, x, RGB...], in place) where the leaves are, plants leaning as
        they lean now."""
        put(pixels, self.parts(pulses))
        levels = numpy.asarray(tuple(pulses) + (0,)) / SUN_RAY_LEVELS
        for plant, leaning in zip(plants, self.leaning):
            bent = [leaning[key] for key in plant.active() if key in leaning]
            if not bent:
                continue
            which, kinds = bent[0] if len(bent) == 1 else (numpy.concatenate(parts) for parts in zip(*bent))
            light = self.glow[which] + self.weight[which] * levels[self.ray[which]]
            pixels[self.ys[which], self.xs[which], :3] = self.colours(which, kinds, light)


def lighter_leaf(colour, colours):
    """The next lighter of colours ([n, RGB]) of about colour's hue or a little yellower and
    as saturated, as a sunlit leaf; None if there is none."""
    (hue, saturation, value), = hsv([colour])
    h, sat, v = hsv(colours).T
    turn = (h - hue) * 360
    turn = (turn + 180) % 360 - 180
    allowed = (v > value + 0.02) & (turn >= -LEAF_YELLOWER) & (turn <= LEAF_TURN) & (sat >= saturation * LEAF_SATURATION)
    if not allowed.any():
        return None
    score = numpy.where(allowed, (v - value) + numpy.abs(turn) / 600, numpy.inf)
    return tuple(int(c) for c in numpy.asarray(colours)[score.argmin()])


def sun_light(xs, ys):
    """The glow, each ray's weight at its brightest and the angle off it, at pixels."""
    distance = numpy.hypot(xs - SUN_AT[0], ys - SUN_AT[1])
    angle = numpy.arctan2(ys - SUN_AT[1], SUN_AT[0] - xs)
    glow = SUN_STEPS * numpy.clip(1 - distance / SUN_REACH, 0, 1) ** SUN_FALL
    reach = numpy.clip(1 - distance / SUN_RAY_REACH, 0, 1)
    weights = tuple(SUN_RAY_STEPS * strength * numpy.clip(1 - numpy.abs(angle - at) / SUN_RAY_WIDTH, 0, 1) * reach
                    for at, strength in SUN_RAYS)
    return distance, glow, weights


def read_leaves(rgb, leaves, ramp, plants=()):
    """The SunLeaves of the pixels leaves ([y, x]) and plants about them, or None if the
    sun reaches none."""
    ys, xs = numpy.nonzero(leaves)
    distance, glow, weights = sun_light(xs, ys)
    near = distance < SUN_RAY_REACH
    if not near.any():
        return None
    ys, xs, glow = ys[near], xs[near], glow[near]
    ray = numpy.full(len(xs), -1)
    weight = numpy.zeros(len(xs))
    for index, weights_of in enumerate(weights):
        mine = (weights_of[near] > 0) & (ray < 0)
        ray[mine], weight[mine] = index, weights_of[near][mine]
    at = numpy.full(leaves.shape, -1)
    at[ys, xs] = numpy.arange(len(xs))
    # Each plant's pixels its lean changes, in the light, and their colours then.
    changes = []
    for plant in plants:
        mine = {}
        for key, (cxs, cys, colours) in plant.changes.items():
            which = at[cys, cxs]
            mine[key] = (which[which >= 0], colours[which >= 0])
        changes.append(mine)
    found = [pack(rgb[ys, xs])] + [pack(colours) for mine in changes for _which, colours in mine.values()]
    kinds = numpy.unique(numpy.concatenate(found))
    colours = unpack(kinds)
    foliage = foliage_mask(colours[numpy.newaxis])[0]
    places = numpy.full(len(kinds), -1)
    for index, colour in enumerate(ramp):
        places[(colours == colour).all(axis=1)] = index
    greens = unpack(numpy.unique(pack(rgb[foliage_mask(rgb)])))
    shades = numpy.repeat(colours[:, numpy.newaxis], LEAF_MOST + 1, axis=1)
    for index in numpy.nonzero(foliage & (places < 0))[0]:
        colour = tuple(int(c) for c in colours[index])
        for lift in range(1, LEAF_MOST + 1):
            colour = lighter_leaf(colour, greens) or colour
            shades[index, lift] = colour
    leaning = tuple({key: (which, numpy.searchsorted(kinds, pack(colours))) for key, (which, colours) in mine.items()}
                    for mine in changes)
    return SunLeaves(xs, ys, glow, ray, weight, BAYER[ys % 4, xs % 4], kinds, places, shades,
                     numpy.searchsorted(kinds, pack(rgb[ys, xs])), leaning)


def read_sun(rgb, sky, keep_out=None, leaves=None, plants=()):
    """The sun's glow over a room's painted sky (rgb, sky), clear of keep_out, and over
    leaves ([y, x]: the leaves and what the breeze moves about them, plants, lit as they
    are each frame); None when none of it shows."""
    ramp = numpy.asarray(SKY_RAMP)
    clear = keep_out if leaves is None else leaves if keep_out is None else keep_out | leaves
    ys, xs = numpy.nonzero(sky)
    if clear is not None:
        kept = ~clear[ys, xs]
        ys, xs = ys[kept], xs[kept]
    distance, glow, weights = sun_light(xs, ys)
    near = distance < SUN_RAY_REACH
    ys, xs, glow = ys[near], xs[near], glow[near]
    weights = tuple(weight[near] for weight in weights)
    # Each pixel's place on the ramp; colours off it are left alone.
    place = numpy.full(len(xs), -1)
    colours = rgb[ys, xs].astype(int)
    for index, colour in enumerate(ramp):
        place[(colours == colour).all(axis=1)] = index
    on = place >= 0
    ys, xs, glow, place = ys[on], xs[on], glow[on], place[on]
    weights = tuple(weight[on] for weight in weights)
    lit_leaves = None
    if leaves is not None:
        lit_leaves = read_leaves(rgb, leaves & ~keep_out if keep_out is not None else leaves, ramp, plants)
    if not len(xs) and lit_leaves is None:
        return None
    dither = BAYER[ys % 4, xs % 4]
    in_ray = numpy.zeros(len(xs), dtype=bool)
    rays = []
    for weight in weights:
        mine = (weight > 0) & ~in_ray
        in_ray |= mine
        rays.append((xs[mine], ys[mine], place[mine], glow[mine], weight[mine], dither[mine]))
    still = ~in_ray
    light = numpy.floor(glow) + (glow - numpy.floor(glow) > dither)
    light = numpy.maximum(place, numpy.minimum(light.astype(int), len(SKY_RAMP) - 1))
    changed = still & (light != place)
    return SunReading((xs[changed], ys[changed], ramp[light[changed]]), tuple(rays), lit_leaves)


def ray_pulses(tick, rays):
    """Each ray's brightness on a tick, a level of SUN_RAY_LEVELS (rays: (ticks, phase))."""
    return tuple(int(round(SUN_RAY_LEVELS * (0.55 + 0.45 * math.sin(2 * math.pi * tick / ticks + phase))))
                 for ticks, phase in rays)


def water_mask(rgb):
    """[y, x] of the painting's sea and lagoon (deep blue to turquoise; not the sky)."""
    r, g, b = (rgb[..., channel].astype(numpy.int16) for channel in range(3))
    return (r <= 50) & (b >= g - 6) & (b >= 60) & (b <= 200) & (g <= 230)


def sand_mask(rgb):
    """[y, x] of the painting's sand, lit and in shadow."""
    r, g, b = (rgb[..., channel].astype(numpy.int16) for channel in range(3))
    return (r >= 200) & (g >= 150) & (b >= 80) & (r - b >= 55) & (r > g)


def reach_at(y):
    """How many pixels a full wave runs up the sand at an edge on row y."""
    share = min(1.0, max(0.0, (y - HORIZON_Y) / (NEAR_Y - HORIZON_Y)))
    return FAR_REACH + (NEAR_REACH - FAR_REACH) * share


def pack(rgb):
    """[...] of [..., RGB] as whole numbers, one a colour."""
    rgb = numpy.asarray(rgb).astype(numpy.int64)
    return (rgb[..., 0] << 16) | (rgb[..., 1] << 8) | rgb[..., 2]


def unpack(packed):
    """[..., RGB] of colours packed by pack."""
    packed = numpy.asarray(packed)
    return numpy.stack([packed >> 16, (packed >> 8) & 255, packed & 255], axis=-1)


def hsv(colours):
    """[n, 3] hue (0 to 1), saturation and value of colours ([n, RGB])."""
    rgb = numpy.asarray(colours, dtype=float).reshape(-1, 3) / 255
    high, low = rgb.max(axis=1), rgb.min(axis=1)
    span = numpy.where(high > low, high - low, 1)
    r, g, b = rgb.T
    hue = numpy.where(high == r, (g - b) / span, numpy.where(high == g, 2 + (b - r) / span, 4 + (r - g) / span))
    hue = numpy.where(high > low, (hue / 6) % 1, 0)
    return numpy.stack([hue, numpy.where(high > 0, (high - low) / numpy.where(high > 0, high, 1), 0), high], axis=1)


def ramp_shade(behind, change, colours):
    """The colour of colours on the painter's ramp of behind (its hue within PRINT_TURN
    degrees) nearest behind's value changed by change, darker and no greyer; or for a
    change of 0, the next lighter, no more saturated. None if there is none."""
    colours = numpy.asarray(colours).reshape(-1, 3)
    (hue, saturation, value), = hsv([behind])
    h, s, v = hsv(colours).T
    turn = numpy.minimum(abs(h - hue), 1 - abs(h - hue)) * 360
    sums = colours.sum(axis=1)
    if change < 0:
        allowed = (sums < sum(behind)) & (turn <= PRINT_TURN) & (s >= saturation * 0.95) & (s <= saturation + 0.2)
        score = abs(v - value * (1 + change)) + turn / 1000
    else:
        allowed = (sums > sum(behind)) & (turn <= PRINT_TURN) & (s <= saturation)
        score = sums - sum(behind) + turn / 1000
    if not allowed.any():
        return None
    return tuple(int(c) for c in colours[numpy.argmin(numpy.where(allowed, score, numpy.inf))])


def window_share(mask, width, height):
    """[y, x] the share of mask in the window this big about each pixel."""
    counted = numpy.pad(mask.astype(numpy.int32), ((height // 2 + 1, height // 2), (width // 2 + 1, width // 2)))
    counted = counted.cumsum(axis=0).cumsum(axis=1)
    rows, columns = mask.shape
    total = (counted[height:height + rows, width:width + columns] - counted[:rows, width:width + columns]
             - counted[height:height + rows, :columns] + counted[:rows, :columns])
    return total / (width * height)


def quicksand_mask(rgb):
    """[y, x] of the painted quicksand: where its colours are most of the pixels about."""
    painted = numpy.zeros(rgb.shape[:2], dtype=bool)
    for colour in QUICKSAND:
        painted |= (rgb == colour).all(axis=2)
    return window_share(painted, *QUICKSAND_WINDOW) >= QUICKSAND_SHARE


def darker(behind, amount, colours):
    """The colour of colours ([n, RGB]) nearest behind made amount darker: of its hue,
    near enough, about as saturated (wet sand is not more orange), and darker than it."""
    colours = numpy.asarray(colours).reshape(-1, 3)
    (hue, saturation, value), = hsv([behind])
    h, s, v = hsv(colours).T
    turn = numpy.minimum(abs(h - hue), 1 - abs(h - hue)) * 360
    allowed = (colours.sum(axis=1) < sum(behind)) & (turn <= WET_TURN) & (s >= saturation * 0.9)
    if not allowed.any():
        return tuple(int(v) for v in behind)
    score = ((v - value * (1 - amount)) / 0.03) ** 2 + (turn / 4) ** 2 + ((s - saturation) / 0.05) ** 2
    best = numpy.argmin(numpy.where(allowed, score, numpy.inf))
    return tuple(int(v) for v in colours[best])


@dataclass(frozen=True, eq=False)
class Shore:
    """One edge of the water on the sand. For each of its columns: the sand pixel that
    touches the water (y), and how many pixels of sand follow it away from the water
    (room, at most what a wave there can reach). step: +1 when the sand lies below the
    water, -1 above it."""

    xs: numpy.ndarray
    ys: numpy.ndarray
    step: int
    reach: numpy.ndarray       # float: a full wave's run up the sand
    room: numpy.ndarray        # int: sand pixels it may cover
    gap: numpy.ndarray         # int: pixels of painted edge between the sand and the water
    film: numpy.ndarray        # [column, RGB] of a wave's water over the sand
    sea: numpy.ndarray         # [column, d] open water d pixels out beyond the edge
    sand: numpy.ndarray        # [column, k, RGB] of the sand k pixels from the edge
    wet: numpy.ndarray         # [column, k, RGB] of that sand wet
    drying: numpy.ndarray      # [column, k, RGB] of that sand drying

    @property
    def depth(self):
        return self.sand.shape[1]

    def pixel_rows(self):
        """[column, k] of the row of the sand pixel k from the edge."""
        return self.ys[:, None] + self.step * numpy.arange(self.depth)[None, :]

    def sea_rows(self):
        """[column, d] of the row of the water d pixels out beyond the edge."""
        return self.ys[:, None] - self.step * (self.gap[:, None] + 1 + numpy.arange(self.sea.shape[1])[None, :])


def edge_points(sand, water):
    """(x, y, step, gap) of every edge of the water on the sand, down the columns: y the
    sand pixel nearest the water, gap the pixels between them (the painter often drew the
    edge itself in a shade of its own)."""
    height = sand.shape[0]
    run, found = EDGE_RUN, {}
    for gap in range(EDGE_GAP + 1):
        span = height - 2 * run - gap + 1
        if span <= 0:
            continue
        # Sand above, water below (step -1: away from the water is up), and the other way.
        sand_above = numpy.ones((span, sand.shape[1]), dtype=bool)
        water_above = numpy.ones_like(sand_above)
        for offset in range(run):
            far = run + gap + offset
            sand_above &= sand[offset:offset + span] & water[far:far + span]
            water_above &= water[offset:offset + span] & sand[far:far + span]
        # The painted edge between them is neither (or a gap of one would also be found
        # a pixel up the sand of a direct edge).
        for offset in range(gap):
            between = ~sand[run + offset:run + offset + span] & ~water[run + offset:run + offset + span]
            sand_above &= between
            water_above &= between
        for y, x in zip(*numpy.nonzero(sand_above)):
            found.setdefault((int(x), int(y) + run - 1, -1), gap)
        for y, x in zip(*numpy.nonzero(water_above)):
            found.setdefault((int(x), int(y) + run + gap, 1), gap)
    return [(x, y, step, gap) for (x, y, step), gap in found.items()]


def join_shores(points):
    """The points along one shore each, left to right: (step, [(x, y, gap)])."""
    shores = []
    for step in (-1, 1):
        open_shores = []
        for x, y, gap in sorted((x, y, gap) for x, y, kind, gap in points if kind == step):
            near = [shore for shore in open_shores
                    if 0 <= x - shore[-1][0] <= SHORE_GAP + 1 and abs(y - shore[-1][1]) <= SHORE_JOIN]
            if any(shore[-1][0] == x for shore in near):
                continue   # one edge a column a shore
            if near:
                min(near, key=lambda shore: abs(y - shore[-1][1])).append((x, y, gap))
            else:
                open_shores.append([(x, y, gap)])
        shores.extend((step, shore) for shore in open_shores if len(shore) >= SHORTEST_SHORE)
    return shores


def read_shores(rgb, keep_out=None, palette=None, sand=None, water=None):
    """The shores of a painting ([y, x, RGB]), clear of keep_out ([y, x], or None);
    palette is its colours ([n, RGB]), sand and water its masks, if known."""
    sand = sand_mask(rgb) if sand is None else sand.copy()
    water = water_mask(rgb) if water is None else water.copy()
    if keep_out is not None:
        sand &= ~keep_out
        water &= ~keep_out
    # Wet sand in the painting's own sand colours.
    palette = unpack(numpy.unique(pack(rgb))) if palette is None else palette
    colours = palette[sand_mask(palette[None])[0]]

    def shaded(painted, amount):
        """[..., RGB] of painted ([..., RGB]) made amount darker, colour by colour."""
        kinds, which = numpy.unique(pack(painted), return_inverse=True)
        shades = numpy.array([darker(tuple(int(v) for v in colour), amount, colours) for colour in unpack(kinds)])
        return shades[which.reshape(painted.shape[:-1])]

    height = rgb.shape[0]
    shores = []
    for step, points in join_shores(edge_points(sand, water)):
        xs = numpy.array([x for x, _y, _gap in points])
        ys = numpy.array([y for _x, y, _gap in points])
        gaps = numpy.array([gap for _x, _y, gap in points])
        reach = numpy.array([reach_at(y) for y in ys])
        depth = int(math.ceil(reach.max()))
        rows = ys[:, None] + step * numpy.arange(depth)[None, :]
        inside = (rows >= 0) & (rows < height)
        clipped = rows.clip(0, height - 1)
        on_sand = sand[clipped, xs[:, None]] & inside
        # Only as far as the sand goes on unbroken from the edge (a plank stops a wave).
        room = numpy.minimum(numpy.cumprod(on_sand, axis=1).sum(axis=1), numpy.ceil(reach).astype(int))
        # The water out beyond the edge, as far as a wave's line comes in from.
        out = int(math.ceil(SWELL_OUT * reach.max())) + 1
        sea_rows = ys[:, None] - step * (gaps[:, None] + 1 + numpy.arange(out)[None, :])
        sea = (sea_rows >= 0) & (sea_rows < height) & water[sea_rows.clip(0, height - 1), xs[:, None]]
        painted = rgb[clipped, xs[:, None]].astype(int)
        wet, drying = shaded(painted, WET_DARKER), shaded(painted, DRYING_DARKER)
        # A wave's water over the sand: where the painter drew the water's edge in a pale
        # shade of its own (towards the horizon), that shade, as if the edge came up the
        # sand; elsewhere shallow water.
        edge = rgb[(ys - step).clip(0, height - 1), xs].astype(int)
        film = numpy.where((gaps > 0)[:, None], edge, numpy.array(SHALLOW))
        shores.append(Shore(xs, ys, step, reach, room, gaps, film, sea, painted, wet, drying))
    return tuple(shores)


def animation_boxes(scene):
    """[y, x] of where the room's native animations draw (the planks and the rock in the
    water), with a margin: no wave there."""
    keep_out = numpy.zeros((HEIGHT, WIDTH), dtype=bool)
    if scene is None:
        return keep_out
    first = scene.first_shape
    for record in scene.records:
        index, bottom, x, draw_pass = record[:4]
        if draw_pass != 11 or scene.kind == 6:
            continue
        sprite = scene.shapes.get(first + index)
        if sprite is None:
            continue
        left, top = x - ANIMATION_MARGIN, bottom - sprite.height - ANIMATION_MARGIN
        right, foot = x + sprite.width + ANIMATION_MARGIN, bottom + ANIMATION_MARGIN
        keep_out[max(0, top):max(0, foot), max(0, left):max(0, right)] = True
    return keep_out


@dataclass(frozen=True, eq=False)
class BeachAir:
    """What the effects need to know about one room of the beach."""

    shores: tuple = ()
    open_water: numpy.ndarray | None = None   # [y, x] where a glint may be
    deep: numpy.ndarray | None = None         # [y, x] the deep sea, not the lagoon
    sky: numpy.ndarray | None = None          # [y, x] where a gull shows
    gull_band: tuple | None = None            # (top, bottom) rows gulls fly in
    sand: numpy.ndarray | None = None         # [y, x] sand clear of the animations
    rgb: numpy.ndarray | None = None          # [y, x, RGB] the painting
    warm: numpy.ndarray | None = None         # [n, RGB] its sand and other warm colours
    shades: dict = field(default_factory=dict)   # {(sand colour, which): shade}, as asked for

    perches: tuple = ()                      # (x, feet row, row its wood rests on): where a gull may rest
    ledges: tuple = ()                       # Ledge, ...: where the lizard may bask
    plants: tuple = ()                       # Plant, ...: what leans in the breeze
    quicksand: numpy.ndarray | None = None   # [y, x] the painted quicksand, in the room that has it
    sun: SunReading | None = None            # the sun's light on its sky and leaves

    def shade(self, x, y, which):
        """A sand pixel's colour in a crab's shadow (0), hole (1) or hole's lip (2), or in
        a footprint (which a name of PRINT_SHADES); None off the sand or with no such shade."""
        if self.sand is None or not (0 <= x < WIDTH and 0 <= y < HEIGHT) or not self.sand[y, x]:
            return None
        key = (*(int(value) for value in self.rgb[y, x]), which)
        if key not in self.shades:
            if which in PRINT_SHADES:
                self.shades[key] = ramp_shade(key[:3], PRINT_SHADES[which], self.warm)
            else:
                self.shades[key] = darker(key[:3], (CRAB_SHADOW, CRAB_HOLE, CRAB_HOLE_LIP)[which], self.warm)
        return self.shades[key]

    def off_quicksand(self, x, y):
        """Whether a print may be made here: PRINT_CLEAR columns or more from the quicksand."""
        if self.quicksand is None or not 0 <= y < HEIGHT:
            return True
        return not self.quicksand[y, max(0, x - PRINT_CLEAR):x + PRINT_CLEAR + 1].any()

    @property
    def glint_points(self):
        """(ys, xs) of the open water."""
        if self.open_water is None:
            return numpy.zeros(0, dtype=int), numpy.zeros(0, dtype=int)
        return numpy.nonzero(self.open_water)


def sky_mask(rgb):
    """[y, x] of the painting's sky (blue, bluer than green: not the turquoise water)."""
    r, g, b = (rgb[..., channel].astype(numpy.int16) for channel in range(3))
    return (b >= 200) & (b > r + 60) & (b > g + 30)


def sky_band(sky):
    """(top, bottom) rows a gull may fly in, or None if the sky is too small."""
    rows = numpy.nonzero(sky.sum(axis=1) >= GULL_SKY_ROW)[0]
    if not len(rows):
        return None
    top, bottom = int(rows[0]) + GULL_MARGIN[0], int(rows[-1]) - GULL_MARGIN[1]
    return (top, bottom) if bottom - top >= GULL_LEAST_SKY else None


def open_water(rgb, keep_out=None, water=None):
    """[y, x] of water with water around it: OPEN_ROWS rows above and below, a pixel
    either side, clear of keep_out (water: its water mask, if known)."""
    water = water_mask(rgb) if water is None else water.copy()
    if keep_out is not None:
        water &= ~keep_out
    inside = water.copy()
    for shift in range(1, OPEN_ROWS + 1):
        inside[shift:] &= water[:-shift]
        inside[:-shift] &= water[shift:]
        inside[:shift] = inside[-shift:] = False
    inside[:, 1:] &= water[:, :-1]
    inside[:, :-1] &= water[:, 1:]
    return inside


def beach_air(level_number, room, art, terrain=None, raised=None, scene=None):
    """Read one room: art is its drawing (background and foreground), scene its
    DesertScene for where the native animations draw."""
    return completed(reading_beach_air(level_number, room, art, terrain, raised, scene))


def reading_beach_air(level_number, room, art, terrain=None, raised=None, scene=None):
    """beach_air a part at a time: it yields between its parts (none above about 20
    ms) and returns the room's air, so that a room read in the frames' spare time
    holds up no frame or key for the 40 to 70 ms of the whole."""
    picture = Image.alpha_composite(art.background, art.foreground).convert('RGB')
    rgb = numpy.asarray(picture)
    keep_out = animation_boxes(scene)
    sky, sand, water = sky_mask(rgb), sand_mask(rgb), water_mask(rgb)
    palette = unpack(numpy.unique(pack(rgb)))
    yield
    shores = read_shores(rgb, keep_out, palette, sand, water)
    # Gulls come down to rest only by the lagoons (not by the cave).
    lagoon = any(shore.reach.max() >= SWELL_REACH for shore in shores)
    yield
    # The leaves and what the breeze moves about them are lit as they are each frame.
    plants = find_plants(rgb, level_number, room)
    leaves = grown(foliage_mask(rgb), LEAF_CLEAR)
    still, deep, band = open_water(rgb, keep_out, water), rgb[..., 1] <= DEEP_GREEN, sky_band(sky)
    warm = warm_colours(palette)
    perches = find_perches(rgb, sand, keep_out) if lagoon else ()
    ledges = lizard_ledges(level_number, room)
    yield
    quicksand = None
    if getattr(scene, 'kind', None) == QUICKSAND_KIND:
        quicksand = quicksand_mask(rgb)
        yield
    sun = read_sun(rgb, sky, keep_out, leaves if leaves.any() else None, plants)
    return BeachAir(shores, still, deep, sky, band, sand & ~keep_out, rgb, warm, perches=perches,
                    ledges=ledges, plants=plants, quicksand=quicksand, sun=sun)


def grown(mask, pixels):
    """mask grown this many pixels every way."""
    grown = mask.copy()
    for _ in range(pixels):
        step = grown.copy()
        step[1:] |= grown[:-1]
        step[:-1] |= grown[1:]
        step[:, 1:] |= grown[:, :-1]
        step[:, :-1] |= grown[:, 1:]
        grown = step
    return grown


def find_perches(rgb, sand, keep_out):
    """((x, feet row, base), ...): the middle of each flat top of wood, where a gull may
    stand (its feet on the row above the wood), and the row the wood rests on (through
    the native animations: the raft's planks)."""
    r, g, b = (rgb[..., channel].astype(numpy.int16) for channel in range(3))
    wood = (r > b + 40) & ~sand & (r + g + b < 560) & ~keep_out
    solid = wood | keep_out
    height, width = wood.shape
    # The first wood down each column with six of its eight pixels from there wood and no
    # wood in the PERCH_CLEAR rows above it.
    counted = numpy.vstack([numpy.zeros((1, width), dtype=numpy.int32), numpy.cumsum(wood, axis=0, dtype=numpy.int32)])
    rows = numpy.arange(height)
    below = counted[numpy.minimum(rows + 8, height)] - counted[rows]
    above = counted[rows] - counted[numpy.maximum(rows - PERCH_CLEAR, 0)]
    top = wood & (below >= 6) & (above == 0)
    top[:PERCH_TOP], top[height - 8:] = False, False
    tops = numpy.where(top.any(axis=0), top.argmax(axis=0), -1)
    perches, start = [], None
    for x in range(width + 1):
        joined = x < width and tops[x] >= 0 and (start is None or abs(int(tops[x]) - int(tops[x - 1])) <= 1)
        if joined:
            start = x if start is None else start
            continue
        if start is not None and x - start >= PERCH_RUN:
            run = range(start + 2, x - 2)
            # The flattest place of it, nearest its middle.
            middle = min(run, key=lambda c: (abs(int(tops[c + 2]) - int(tops[c - 2])), abs(c - (start + x) / 2)))
            top = int(tops[middle - 1:middle + 2].min())
            if 12 <= middle < width - 12 and top <= PERCH_BOTTOM:
                base = top
                while base < height - 1 and solid[base:base + 6, middle].any():
                    base += 1
                perches.append((middle, top - 1, base))
        start = x if x < width and tops[x] >= 0 else None
    return tuple(perches)


def warm_colours(every):
    """[n, RGB] of the sand and other warm colours (darker shades of sand) of a palette."""
    return every[sand_mask(every[None])[0] | ((every[:, 0] > every[:, 2] + 40) & (every.sum(axis=1) < 500))]


def wander(count, rng, lengths):
    """[column] 0 to 1, changing smoothly along a shore: waves of these lengths mixed."""
    position = numpy.arange(count)
    mix = numpy.zeros(count)
    for low, high in lengths:
        mix += numpy.sin(position * 2 * math.pi / rng.uniform(low, high) + rng.uniform(0, 2 * math.pi))
    return (mix / len(lengths) + 1) / 2


def broken_line(count, rng, pieces, breaks):
    """[column] the piece of a broken line there (0, 1, ...), or -1 between pieces."""
    line = numpy.full(count, -1)
    x, piece = -rng.randint(0, pieces[1]), 0
    while x < count:
        length = rng.randint(*pieces)
        line[max(0, x):max(0, x + length)] = piece
        x += length + rng.randint(*breaks)
        piece += 1
    return line


@dataclass(eq=False)
class Wave:
    born: int                   # its first tick coming in, where it comes first
    swell: int
    rise: int
    hold: int
    fall: int
    strength: float
    delay: numpy.ndarray        # [column] ticks it comes there after born
    lobes: numpy.ndarray        # [column] share of the reach, 1 - LOBE_DEPTH to 1
    swell_line: numpy.ndarray   # [column] whether its line coming in is drawn there
    crest_pale: numpy.ndarray   # [column] whether its crest pixel there is pale
    thick: numpy.ndarray        # [column] whether its foam there is two pixels deep
    back_foam: numpy.ndarray    # [column] whether foam stays at its front going back
    lace: numpy.ndarray         # [column] ticks its lace stays there once it goes back, or 0
    jitter: numpy.ndarray       # [column] ticks more or less the sand it wets stays wet

    def __post_init__(self):
        top = self.rise + self.hold
        self.end = self.born + int(self.delay.max()) + self.swell + top + self.fall
        # How far up the sand it is, 0 to 1, by its ticks on the sand there.
        age = numpy.arange(top + self.fall)
        self.profile = numpy.where(age < self.rise, numpy.sin(numpy.pi / 2 * (age + 1) / self.rise),
                                   numpy.where(age < top, 1.0, numpy.cos(numpy.pi / 2 * (age - top + 1) / self.fall)))
        self.arrives = self.born + self.swell + self.delay   # [column] its first tick on the sand there

    def on_sand(self, tick):
        """[column] its ticks on the sand there (negative: still coming in)."""
        return tick - self.arrives

    def coming(self, tick):
        """[column] how far it has come in over the water, 0 to 1, or NaN."""
        age = self.on_sand(tick) + self.swell
        inside = (age >= 0) & (age < self.swell)
        return numpy.where(inside, (age + 1) / max(1, self.swell), numpy.nan)

    def height(self, tick, age=None):
        """[column] how far up the sand it is, 0 to 1 (age: its on_sand, if known)."""
        age = self.on_sand(tick) if age is None else age
        inside = (age >= 0) & (age < len(self.profile))
        return numpy.where(inside, self.profile[numpy.clip(age, 0, len(self.profile) - 1)], 0.0)

    def going_back(self, tick):
        """[column] whether it is going back there."""
        return self.on_sand(tick) >= self.rise + self.hold

    def peaked(self, tick):
        """[column] whether this is its first tick going back there."""
        return self.on_sand(tick) == self.rise + self.hold


def new_wave(shore, born, rng, noise):
    count = len(shore.xs)
    swell = rng.randint(*SWELL_TICKS) if shore.reach.max() >= SWELL_REACH else 0
    lobes = 1 - LOBE_DEPTH * (1 - wander(count, rng, LOBE_LENGTHS))
    # From one end or the other, a little unevenly.
    along = numpy.arange(count) if rng.random() < 0.5 else numpy.arange(count)[::-1]
    delay = along / rng.uniform(*SLANT_SPEED) + SLANT_WOBBLE * wander(count, rng, LOBE_LENGTHS)
    delay = numpy.rint(delay - delay.min()).astype(int)
    chance = noise.random((3, count))
    pieces = broken_line(count, rng, LACE_PIECES, LACE_BREAKS)
    ticks = noise.integers(LACE_TICKS[0], LACE_TICKS[1] + 1, pieces.max() + 2)[pieces + 1]
    lace = numpy.where(pieces >= 0, ticks + noise.integers(-1, 2, count), 0)
    jitter = noise.integers(-WET_JITTER, WET_JITTER + 1, count)
    wave = Wave(born, swell, rng.randint(*RISE_TICKS), rng.randint(*HOLD_TICKS), rng.randint(*FALL_TICKS),
                rng.uniform(*WAVE_STRENGTH), delay, lobes,
                broken_line(count, rng, SWELL_DASHES, SWELL_BREAKS) >= 0,
                chance[0] < CREST_PALE, (chance[2] < THICK_FOAM) & (shore.reach >= THICK_REACH),
                chance[1] < BACK_FOAM, lace, jitter)
    # How far it runs up the sand at its height, and where it leaves its lace.
    wave.full = shore.reach * wave.strength * wave.lobes
    wave.peak = numpy.minimum(numpy.rint(wave.full).astype(int), shore.room)
    wave.laced = (wave.peak > 1) & (wave.lace > 0)
    return wave


@dataclass(eq=False)
class Surf:
    """The waves of one shore, and the sand they left wet."""

    shore: Shore
    rng: random.Random
    waves: list = field(default_factory=list)
    wait: int = 0
    covered: numpy.ndarray | None = None   # [column] sand pixels the water covers now
    leader: numpy.ndarray | None = None    # [column] index in waves of the wave there, or -1
    wet: numpy.ndarray | None = None       # [column] sand pixels from the edge still wet
    dry_next: numpy.ndarray | None = None  # [column] tick the wet edge goes back a pixel
    drying: numpy.ndarray | None = None    # [column] whether the wet edge is going back
    # [column, k] tick a lace pixel goes (0: none).
    lace_until: numpy.ndarray | None = None

    def __post_init__(self):
        count, depth = len(self.shore.xs), self.shore.depth
        # Where each of its sand pixels is: [column, k] from the edge.
        self.rows = self.shore.pixel_rows()
        self.columns = numpy.broadcast_to(self.shore.xs[:, None], self.rows.shape)
        self.ks = numpy.arange(depth)[None, :]
        self.noise = numpy.random.default_rng(self.rng.getrandbits(32))
        self.covered = numpy.zeros(count, dtype=int)
        self.leader = numpy.full(count, -1)
        self.wet = numpy.zeros(count, dtype=int)
        self.dry_next = numpy.zeros(count, dtype=int)
        self.drying = numpy.zeros(count, dtype=bool)
        self.lace_until = numpy.zeros((count, depth), dtype=int)
        low, high = WET_HOLD
        self.hold = numpy.rint(low + (high - low) * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        low, high = DRY_STEP
        self.dry_step = numpy.rint(low + (high - low) * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        self.jitter = numpy.zeros(count, dtype=int)
        self.wait = self.rng.randint(*FIRST_WAVE)
        # As the last waves left it.
        start = numpy.rint(WET_START * self.shore.room * wander(count, self.rng, DRY_LENGTHS)).astype(int)
        self.wet = numpy.minimum(start, self.shore.room)
        self.drying = self.wet > 0
        self.dry_next = self.noise.integers(1, DRY_STEP[1] + 1, count)

    def advance(self, tick):
        shore = self.shore
        self.wait -= 1
        if self.wait <= 0:
            self.waves.append(new_wave(shore, tick, self.rng, self.noise))
            self.wait = self.rng.randint(*TICKS_BETWEEN_WAVES)
        self.waves = [wave for wave in self.waves if wave.end > tick]
        count = len(shore.xs)
        covered, leader = numpy.zeros(count, dtype=int), numpy.full(count, -1)
        rising = numpy.zeros(count, dtype=bool)
        for index, wave in enumerate(self.waves):
            if wave.born == tick:
                self.jitter = wave.jitter
            age = tick - wave.arrives
            if not (age >= 0).any():
                continue    # not on the sand anywhere yet
            height = wave.height(tick, age)
            up = numpy.rint(wave.full * height).astype(int)
            up = numpy.minimum(numpy.where(height >= SHOWS_FROM, numpy.maximum(up, 1), up), shore.room)
            ahead = up > covered
            if ahead.any():
                covered[ahead], leader[ahead] = up[ahead], index
                rising[ahead] = age[ahead] < wave.rise + wave.hold
            columns = numpy.nonzero((age == wave.rise + wave.hold) & wave.laced)[0]
            if len(columns):
                self.lace_until[columns, wave.peak[columns] - 1] = tick + wave.lace[columns]
        self.covered, self.leader = covered, leader
        # The sand under the water is wet, and stays so a while after; then its wet edge
        # goes back towards the water.
        under = covered >= self.wet
        self.wet[under] = covered[under]
        self.dry_next[under] = tick + numpy.maximum(1, self.hold[under] + self.jitter[under])
        self.drying[under] = False
        going = ~under & (tick >= self.dry_next)
        self.wet[going] -= 1
        self.dry_next[going] = tick + self.dry_step[going]
        self.drying[going] = True
        # A wave coming up the sand takes the lace of the last.
        if rising.any():
            self.lace_until[(self.ks < covered[:, None]) & rising[:, None]] = 0

    def pixels(self, tick):
        """(xs, ys, [n, RGB]) of what to draw, in order."""
        shore = self.shore
        k, covered = self.ks, self.covered
        parts = []
        # Wet sand, its edge a shade lighter while it goes back.
        wet = (k >= covered[:, None]) & (k < self.wet[:, None])
        if wet.any():
            columns, ks = numpy.nonzero(wet)
            edge = (ks == self.wet[columns] - 1) & self.drying[columns]
            colours = numpy.where(edge[:, None], shore.drying[columns, ks], shore.wet[columns, ks])
            parts.append((shore.xs[columns], self.rows[columns, ks], colours))
        # The water's film over the sand, foam at its front.
        film = k < covered[:, None]
        if film.any():
            columns, ks = numpy.nonzero(film)
            colours = shore.film[columns].astype(int)
            front, has_front, has_second = self.foam(tick)
            at_front = has_front[columns] & (ks == covered[columns] - 1)
            colours[at_front] = front[columns[at_front]]
            colours[has_second[columns] & (ks == covered[columns] - 2)] = FOAM_PALE
            parts.append((shore.xs[columns], self.rows[columns, ks], colours))
        # Lace where a wave reached, left on the sand as the water goes back.
        lace = self.lace_until > tick
        if lace.any():
            columns, ks = numpy.nonzero(lace)
            left = (self.lace_until[columns, ks] - tick)[:, None]
            colours = numpy.where(left <= LACE_FADES, FOAM_FADED, numpy.where(left <= LACE_PALE, FOAM_PALE, FOAM))
            parts.append((shore.xs[columns], self.rows[columns, ks], colours))
        # Waves coming in over the water.
        sea_rows = None
        for wave in self.waves:
            share = wave.coming(tick)
            coming = ~numpy.isnan(share)
            if not coming.any():
                continue
            if sea_rows is None:
                sea_rows = shore.sea_rows()
            out = SWELL_OUT * shore.reach * wave.strength * wave.lobes * (1 - numpy.nan_to_num(share))
            out = numpy.rint(out).astype(int).clip(0, shore.sea.shape[1] - 1)
            columns = numpy.arange(len(shore.xs))
            drawn = coming & wave.swell_line & (shore.reach >= SWELL_REACH) & shore.sea[columns, out]
            if drawn.any():
                parts.append((shore.xs[drawn], sea_rows[columns[drawn], out[drawn]],
                              numpy.broadcast_to(numpy.array(SHALLOW), (int(drawn.sum()), 3))))
        return parts

    def foam(self, tick):
        """The foam at the front of each column's water: ([column, RGB] of its front
        pixel, [column] whether there is one, [column] whether the one behind it is
        foam too)."""
        count = len(self.covered)
        front = numpy.zeros((count, 3), dtype=int)
        has_front, has_second = numpy.zeros(count, dtype=bool), numpy.zeros(count, dtype=bool)
        columns = numpy.nonzero(self.covered > 0)[0]
        for index, wave in enumerate(self.waves):
            mine = columns[self.leader[columns] == index]
            if not len(mine):
                continue
            back = wave.going_back(tick)[mine]
            kept = mine[back & wave.back_foam[mine]]
            front[kept] = numpy.where(wave.crest_pale[kept, None], FOAM_FADED, FOAM_PALE)
            up = mine[~back]
            front[up] = numpy.where(wave.crest_pale[up, None], FOAM_PALE, FOAM)
            has_front[kept] = has_front[up] = True
            has_second[up[wave.thick[up] & (self.covered[up] >= 3)]] = True
        return front, has_front, has_second


@dataclass(frozen=True)
class Glint:
    x: int
    y: int
    length: int
    born: int
    steps: tuple
    colours: tuple

    @property
    def end(self):
        return self.born + len(self.steps) * GLINT_HOLD

    def step(self, tick):
        return self.steps[(tick - self.born) // GLINT_HOLD]

    def pixels(self, tick, open_water):
        """[(x, y, colour)] of it on a tick, on open water only."""
        step = self.step(tick)
        middle = self.x + (self.length - 1) // 2
        drawn = []
        for x in range(self.x, self.x + self.length):
            if 0 <= x < WIDTH and open_water[self.y, x]:
                shade = step if x == middle else min(step, 1)
                drawn.append((x, self.y, self.colours[shade]))
        return drawn


@dataclass(eq=False)
class Glints:
    """The sun glinting on a room's water."""

    air: BeachAir
    rng: random.Random
    glints: list = field(default_factory=list)

    def __post_init__(self):
        self.noise = numpy.random.default_rng(self.rng.getrandbits(32))
        self.ys, self.xs = self.air.glint_points
        # Each pixel's chance, the deep sea's DEEP_GLINTS times the lagoon's.
        weight = numpy.where(self.air.deep[self.ys, self.xs], DEEP_GLINTS, 1.0) if len(self.xs) else numpy.ones(0)
        self.rate = GLINT_RATE * weight.sum() / 1000
        self.chances = numpy.cumsum(weight) / weight.sum() if len(self.xs) else weight

    def advance(self, tick):
        self.glints = [glint for glint in self.glints if glint.end > tick]
        if not len(self.xs):
            return
        for _ in range(self.noise.poisson(self.rate)):
            index = min(int(numpy.searchsorted(self.chances, self.noise.random())), len(self.xs) - 1)
            y, x = int(self.ys[index]), int(self.xs[index])
            share = min(1.0, max(0.0, (y - HORIZON_Y) / (NEAR_Y - HORIZON_Y)))
            length = 1 + int(self.noise.random() * GLINT_LONGEST * share)
            colours = DEEP_GLINT if self.air.deep[y, x] else LAGOON_GLINT
            self.glints.append(Glint(x - (length - 1) // 2, y, min(length, GLINT_LONGEST), tick,
                                     GLINT_STEPS[int(self.noise.integers(len(GLINT_STEPS)))], colours))

    def pixels(self, tick):
        drawn = [pixel for glint in self.glints if glint.born <= tick < glint.end
                 for pixel in glint.pixels(tick, self.air.open_water)]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def gull_sprite(*rows):
    """((dx, dy, ink letter), ...) of a picture of rows of letters from its body, the
    middle of its last row."""
    bottom, middle = len(rows) - 1, len(rows[0]) // 2
    return tuple((x - middle, y - bottom, letter) for y, row in enumerate(rows)
                 for x, letter in enumerate(row) if letter != '.')


# Wings up, level, down, and gliding with its wrists up and its tips down; far off,
# five pixels across, nearer seven.
FAR_GULL = dict(
    up=gull_sprite('G...G',
                   '.WWW.'),
    level=gull_sprite('GWWWG'),
    down=gull_sprite('.WWW.',
                     'G...G'),
    glide=gull_sprite('.W.W.',
                      'G.W.G'),
)
NEAR_GULL = dict(
    up=gull_sprite('G.....G',
                   '.W...W.',
                   '..WWW..'),
    level=gull_sprite('GWWWWWG'),
    down=gull_sprite('..WWW..',
                     '.W...W.',
                     'G.....G'),
    glide=gull_sprite('.WW.WW.',
                      'G..W..G'),
)
WINGBEAT = ('up', 'level', 'down', 'level')
# Near ones fly in the upper share of the sky, far ones lower, nearer the horizon; and
# how fast (pixels a tick) each crosses.
GULL_KINDS = ((NEAR_GULL, (0.0, 0.45), (1.3, 2.0), 0.35), (FAR_GULL, (0.35, 1.0), (0.8, 1.3), 0.65))


@dataclass(eq=False)
class Gull:
    sprite: dict
    x: float
    y: float
    way: int                    # +1 flying right, -1 left
    speed: float
    bob: float
    bob_ticks: int
    phase: float
    wheel_until: int = 0        # tick it stops wheeling, or 0
    centre: float = 0.0
    width: float = 0.0
    depth: float = 0.0
    turn: float = 0.0
    beats: int = 0              # ticks of wingbeats left, or of gliding when negative
    age: int = 0

    def advance(self, tick, rng):
        self.age += 1
        if self.wheel_until and tick < self.wheel_until:
            self.phase += self.turn
            self.centre += WHEEL_DRIFT * self.way
            self.x = self.centre + self.width * math.cos(self.phase)
        else:
            if self.wheel_until:
                # Off the way it is going round, from the height it is at.
                height = self.height()
                self.way = 1 if -math.sin(self.phase) * self.turn > 0 else -1
                self.wheel_until = 0
                self.y = height - self.bob * math.sin(2 * math.pi * self.age / self.bob_ticks)
            self.x += self.speed * self.way
        if self.beats > 0:
            self.beats -= 1
            if self.beats == 0:
                self.beats = -rng.randint(*GULL_GLIDE)
        elif self.beats < 0:
            self.beats += 1
            if self.beats == 0:
                self.beats = len(WINGBEAT) * rng.randint(*GULL_BEATS)

    def height(self):
        if self.wheel_until:
            return self.y + self.depth * math.sin(self.phase)
        return self.y + self.bob * math.sin(2 * math.pi * self.age / self.bob_ticks)

    def pose(self):
        if self.beats > 0:
            return WINGBEAT[self.beats % len(WINGBEAT)]
        return 'glide'

    def pixels(self, sky, origin=0):
        """Its pixels on the sky of the room that starts at origin."""
        x, y = int(round(self.x)) - origin, int(round(self.height()))
        drawn = []
        for dx, dy, ink in self.sprite[self.pose()]:
            px, py = x + dx, y + dy
            if 0 <= px < WIDTH and 0 <= py < HEIGHT and sky[py, px]:
                drawn.append((px, py, GULL_INKS[ink]))
        return drawn


def gull_flight(band, tick, rng, origin=0):
    """A flight of gulls coming in at a side of the room that starts at origin, flying
    across, or wheeling over it first."""
    count = rng.choices([n for n, _w in GULLS_A_FLIGHT], [w for _n, w in GULLS_A_FLIGHT])[0]
    sprite, share, speed, _weight = rng.choices(GULL_KINDS, [kind[3] for kind in GULL_KINDS])[0]
    top, bottom = band
    way = rng.choice((-1, 1))
    y = top + (bottom - top) * rng.uniform(*share)
    wheeling = rng.random() < WHEELING
    count = min(count, 2) if wheeling else count
    pace = rng.uniform(*speed)
    gulls = []
    for index in range(count):
        behind = rng.uniform(*GULL_BEHIND) * index
        gull = Gull(sprite, origin + ((-8 - behind) if way > 0 else (WIDTH + 8 + behind)),
                    max(top, min(bottom, y + (rng.uniform(*GULL_ABOVE) if index else 0))),
                    way, pace * rng.uniform(0.92, 1.08), rng.uniform(*GULL_BOB), rng.randint(*GULL_BOB_TICKS),
                    rng.uniform(0, 2 * math.pi), beats=len(WINGBEAT) * rng.randint(*GULL_BEATS))
        if wheeling:
            # Round over the shore somewhere in the middle of the room, a pair together
            # on the one round, across it from each other; the second leaves a little later.
            first = gulls[0] if index else None
            gull.wheel_until = (first.wheel_until + rng.randint(10, 40) if first
                                else tick + rng.randint(*WHEEL_TICKS))
            if first:
                gull.width, gull.depth, gull.centre, gull.turn = first.width, first.depth, first.centre, first.turn
                gull.phase, gull.y = first.phase + math.pi, first.y
            else:
                gull.width, gull.depth = rng.uniform(*WHEEL_WIDTH), rng.uniform(*WHEEL_DEPTH)
                gull.centre = origin + rng.uniform(0.25, 0.75) * WIDTH
                gull.turn = rng.uniform(*WHEEL_TURN) * way
            gull.x = gull.centre + gull.width * math.cos(gull.phase)
            gull.beats = -rng.randint(*GULL_GLIDE)
        gulls.append(gull)
    return gulls


@dataclass(eq=False)
class Gulls:
    """The gulls over the beach's sky, in places across it (the room k of its rooms runs
    from k * WIDTH; extent is how wide it is)."""

    rng: random.Random
    extent: int = WIDTH
    gulls: list = field(default_factory=list)
    wait: int = 0

    def __post_init__(self):
        self.wait = self.rng.randint(*FIRST_GULLS)

    def advance(self, tick, air, origin=0):
        """One tick: the gulls fly on until they are past an end of the beach, and a flight
        comes in at a side of the room he is in (air, starting at origin) after the wait,
        which runs while none is over it."""
        for gull in self.gulls:
            gull.advance(tick, self.rng)
        self.gulls = [gull for gull in self.gulls if gull.wheel_until
                      or (gull.x >= -GULL_OFF if gull.way < 0 else gull.x <= self.extent + GULL_OFF)]
        if air.gull_band is None or any(origin - GULL_OFF <= gull.x <= origin + WIDTH + GULL_OFF
                                        for gull in self.gulls):
            return
        self.wait -= 1
        if self.wait <= 0:
            self.wait = self.rng.randint(*TICKS_BETWEEN_GULLS)
            self.gulls.extend(gull_flight(air.gull_band, tick, self.rng, origin))

    def pixels(self, air, origin=0):
        """What shows of them on the sky of the room (air) that starts at origin."""
        drawn = [pixel for gull in self.gulls for pixel in gull.pixels(air.sky, origin)]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def crab_sprite(*rows):
    """((dx, dy, ink letter), ...) of a picture of rows of letters from the middle of its
    last row (where its legs stand)."""
    bottom, middle = len(rows) - 1, len(rows[0]) // 2
    return tuple((x - middle, y - bottom, letter) for y, row in enumerate(rows)
                 for x, letter in enumerate(row) if letter != '.')


# Seen from the front: eyes on stalks, its shell lit on top, claws at its sides, legs.
CRAB_POSES = dict(
    stand=crab_sprite('.E...E.',
                      '.LLLLL.',
                      'CRRRRRC',
                      'D.D.D.D'),
    step=crab_sprite('.E...E.',
                     '.LLLLL.',
                     'CRRRRRC',
                     '.D.D.D.'),
    claws=crab_sprite('C.E.E.C',
                      'CLLLLLC',
                      '.RRRRR.',
                      'D.D.D.D'),
    peep=crab_sprite('.E...E.'),
)


@dataclass(frozen=True)
class Grain:
    """A grain of sand thrown up: from x on row y, back down on that row."""

    x: float
    y: int
    born: int
    ticks: int
    across: float               # pixels a tick
    high: float
    colour: tuple

    def at(self, tick):
        """(x, y) on a tick, or None once it is down."""
        age = tick - self.born
        if not 0 <= age < self.ticks:
            return None
        share = (age + 1) / self.ticks
        return int(round(self.x + self.across * (age + 1))), int(round(self.y - 4 * self.high * share * (1 - share)))


@dataclass(eq=False)
class Crab:
    """A crab of a shore: where its hole is, where it is (a column of the shore and how
    far up the sand from the edge) and what it is doing."""

    shore: Shore
    home: int                   # column of its hole
    home_up: int                # pixels up the sand of its hole
    column: int = 0
    up: int = 0
    # buried (no hole), dig, hidden (in its open hole), peep, climb, stand, scuttle,
    # alarm, flee, dive
    state: str = 'buried'
    until: int = 0              # tick its state ends
    way: int = 1
    step: bool = False
    twitch: int = 0
    began: int = 0              # tick its state began
    hole: float = 0.0           # how open its hole is, 0 to CRAB_HOLE_STEPS
    fills: int = 0              # tick its open hole starts filling, or 0
    grains: list = field(default_factory=list)
    tracks: list = field(default_factory=list)   # (x, y, tick made) of its tracks
    strides: int = 0            # columns it has gone, for its tracks

    def __post_init__(self):
        self.column, self.up = self.home, self.home_up

    def at(self, column=None, up=None):
        """(x, y) of a place on its shore (by default its own)."""
        column = self.column if column is None else column
        up = self.up if up is None else up
        return int(self.shore.xs[column]), int(self.shore.ys[column] + self.shore.step * up)

    def distance(self, footing):
        x, y = self.at()
        return math.hypot(footing.x - x, footing.floor - y)

    def near(self, footing, still):
        """Whether the Prince alarms it: moving near it, or too near."""
        if footing is None:
            return False
        distance = self.distance(footing)
        return distance < CRAB_TOO_NEAR or (distance < CRAB_NEAR and not still)

    def clear(self, footing, still):
        """Whether it dares come out: the Prince far off, or still a while not too near."""
        if footing is None:
            return True
        distance = self.distance(footing)
        return distance >= CRAB_CLEAR or (still >= CRAB_CALM and distance >= CRAB_TOO_NEAR)

    def can_stand(self, air, column, up):
        if not 0 <= column < len(self.shore.xs) or abs(column - self.home) > CRAB_RANGE:
            return False
        if up <= self.shore.room[column]:
            return False
        x, y = self.at(column, up)
        return all(air.shade(x + dx, y, 0) is not None for dx in (-3, 0, 3))

    def become(self, state, tick, until=0):
        self.state, self.began, self.until = state, tick, until

    def throw(self, air, tick, rng, count, high=GRAIN_HIGH):
        """count grains of damp sand out of its hole, either way: as dark as its hole or
        its lip."""
        hx, hy = self.at(self.home, self.home_up)
        for _ in range(count):
            way = rng.choice((-1, 1))
            colour = air.shade(hx + way, hy, rng.choice((1, 2)))
            if colour is not None:
                self.grains.append(Grain(hx + way * 1.5, hy, tick, rng.randint(*GRAIN_TICKS),
                                         way * rng.uniform(*GRAIN_ACROSS), rng.uniform(*high), colour))

    def tread(self, tick):
        """A track where it stands, every other column it goes."""
        self.strides += 1
        if self.strides % 2:
            return
        x, y = self.at()
        self.tracks.append((x, y + (self.strides // 2) % 2, tick))
        del self.tracks[:-CRAB_TRACKS_KEPT]

    def advance(self, tick, air, footing, rng, still=0):
        """One tick; still is how many ticks the Prince has not moved."""
        self.grains = [grain for grain in self.grains if grain.born + grain.ticks > tick]
        if self.tracks and self.tracks[0][2] + CRAB_TRACK_HOLD + len(CRAB_TRACK_SHADES) * CRAB_TRACK_FADE <= tick:
            self.tracks = [track for track in self.tracks
                           if track[2] + CRAB_TRACK_HOLD + len(CRAB_TRACK_SHADES) * CRAB_TRACK_FADE > tick]
        state = self.state
        if self.twitch:
            self.twitch -= 1
        if state == 'buried':
            if tick >= self.until and self.clear(footing, still):
                self.become('dig', tick, tick + rng.randint(*CRAB_DIG))
            return
        if state == 'dig':
            share = (tick - self.began + 1) / max(1, self.until - self.began)
            self.hole = max(self.hole, min(CRAB_HOLE_STEPS, 1 + share * (CRAB_HOLE_STEPS - 1)))
            self.throw(air, tick, rng, 1 + (rng.random() < DIG_GRAINS))
            if self.near(footing, still):
                # It stops, its hole half dug, and keeps in it.
                self.become('hidden', tick, tick + rng.randint(*CRAB_HIDE))
                self.fills = tick + rng.randint(*CRAB_HOLE_OPEN)
            elif tick >= self.until:
                self.hole = CRAB_HOLE_STEPS
                self.become('peep', tick, tick + rng.randint(*CRAB_PEEP))
            return
        if state == 'hidden':
            if self.fills and tick >= self.fills:
                # The sand slides into the open hole a step at a time; then it is buried.
                self.hole = max(0.0, CRAB_HOLE_STEPS - (tick - self.fills) // CRAB_FILL_STEP - 1)
                if self.hole <= 0:
                    self.hole, self.fills = 0.0, 0
                    self.become('buried', tick, tick + rng.randint(*CRAB_HIDE))
                    return
            if tick >= self.until and self.clear(footing, still):
                if self.hole >= CRAB_HOLE_STEPS:
                    self.become('peep', tick, tick + rng.randint(*CRAB_PEEP))
                else:
                    # Its hole has half filled: it digs it open again.
                    self.become('dig', tick, tick + rng.randint(*CRAB_DIG) // 2)
                self.fills = 0
            return
        if state in ('stand', 'scuttle', 'peep', 'climb') and self.near(footing, still):
            if state in ('peep', 'climb'):
                self.become('hidden', tick, tick + rng.randint(*CRAB_HIDE))
                self.fills = tick + rng.randint(*CRAB_HOLE_OPEN)
            else:
                self.become('alarm', tick, tick + CRAB_ALARM)
            return
        if state == 'peep':
            if tick >= self.until:
                self.become('climb', tick, tick + CRAB_CLIMB)
        elif state == 'climb':
            if rng.random() < 0.6:
                self.throw(air, tick, rng, 1, (0.8, 1.6))
            if tick >= self.until:
                self.become('stand', tick, tick + rng.randint(*CRAB_STAND))
        elif state == 'dive':
            if tick == self.began:
                self.throw(air, tick, rng, rng.randint(2, 3), (1.0, 2.5))
            if tick >= self.until:
                self.become('hidden', tick, tick + rng.randint(*CRAB_HIDE))
                self.fills = tick + rng.randint(*CRAB_HOLE_OPEN)
        elif state == 'alarm':
            if tick >= self.until:
                self.state = 'flee'
        elif state == 'flee':
            for _ in range(2):
                if self.column != self.home:
                    self.column += 1 if self.home > self.column else -1
                    self.tread(tick)
                elif self.up != self.home_up:
                    self.up += 1 if self.home_up > self.up else -1
            self.step = not self.step
            if (self.column, self.up) == (self.home, self.home_up):
                self.become('dive', tick, tick + CRAB_CLIMB - 1)
        elif state == 'stand':
            if not self.twitch and rng.random() < CRAB_TWITCH:
                self.twitch = rng.randint(1, 3)
            if tick >= self.until:
                self.become('scuttle', tick, tick + rng.randint(*CRAB_SCUTTLE))
                self.way = rng.choice((-1, 1))
        elif state == 'scuttle':
            up = self.up + (rng.choice((-1, 1)) if rng.random() < CRAB_DRIFT else 0)
            if not self.can_stand(air, self.column + self.way, up):
                up = self.up
            if not self.can_stand(air, self.column + self.way, up):
                self.way = -self.way
            else:
                self.column, self.up = self.column + self.way, up
                self.step = not self.step
                self.tread(tick)
            if tick >= self.until:
                self.become('stand', tick, tick + rng.randint(*CRAB_STAND))

    def pose(self):
        if self.state == 'peep':
            return 'peep'
        if self.state == 'alarm' or (self.state == 'stand' and self.twitch):
            return 'claws'
        if self.state in ('scuttle', 'flee') and self.step:
            return 'step'
        return 'stand'

    def sunk(self, tick):
        """Rows of it still under the sand, climbing out or going in."""
        if self.state == 'climb':
            return max(0, CRAB_CLIMB - 1 - (tick - self.began))
        if self.state == 'dive':
            return min(CRAB_CLIMB - 1, tick - self.began + 1)
        return 0

    def pixels(self, air, tick=0):
        """[(x, y, colour)]: its tracks, its hole and the sand it heaped, the grains in the
        air, its shadow and itself."""
        drawn = []
        for x, y, made in self.tracks:
            stage = max(0, tick - made - CRAB_TRACK_HOLD) // CRAB_TRACK_FADE
            if stage < len(CRAB_TRACK_SHADES):
                colour = air.shade(x, y, CRAB_TRACK_SHADES[stage])
                if colour is not None:
                    drawn.append((x, y, colour))
        hx, hy = self.at(self.home, self.home_up)
        hole = int(math.ceil(self.hole))
        if hole:
            # Open: the lip darker, then two pixels darker still; half filled one; a dent.
            dark = {3: (-1, 0), 2: (0,), 1: ()}[min(3, hole)]
            for dx in (-2, -1, 0, 1):
                which = 1 if dx in dark else 2
                if hole == 1 and dx in (-2, 1):
                    continue
                colour = air.shade(hx + dx, hy, which)
                if colour is not None:
                    drawn.append((hx + dx, hy, colour))
            # The damp sand it threw out heaped either side, its top in the light.
            for dx, dy, which in CRAB_HEAPS[:hole + (hole == 3) * 2]:
                colour = air.shade(hx + dx, hy + dy, which)
                if colour is not None:
                    drawn.append((hx + dx, hy + dy, colour))
        for grain in self.grains:
            spot = grain.at(tick)
            if spot is not None and 0 <= spot[0] < WIDTH and 0 <= spot[1] < HEIGHT:
                drawn.append((*spot, grain.colour))
        if self.state in ('buried', 'dig', 'hidden'):
            return drawn
        x, y = self.at()
        sunk = self.sunk(tick)
        if self.state == 'peep':
            x, y = hx, hy - 1   # its eyes just out of the hole
        elif not sunk:
            for dx in range(-2, 3):
                colour = air.shade(x + dx, y + 1, 0)
                if colour is not None:
                    drawn.append((x + dx, y + 1, colour))
        for dx, dy, ink in CRAB_POSES[self.pose()]:
            px, py = x + dx, y + dy + sunk
            # Under the sand it does not show.
            if 0 <= px < WIDTH and 0 <= py < HEIGHT and (not sunk or py <= hy):
                drawn.append((px, py, CRAB_INKS[ink]))
        return drawn


def place_crabs(air, rng):
    """The crabs of a room: one in the dry sand of its longest shore that has room for
    it, now and then a second on another stretch."""
    crabs = []
    shores = sorted((shore for shore in air.shores if shore.reach.max() >= SWELL_REACH),
                    key=lambda shore: -len(shore.xs))
    wanted = 1 + (rng.random() < SECOND_CRAB)
    for shore in shores:
        for _attempt in range(40):
            if len(crabs) >= wanted:
                return crabs
            column = rng.randrange(len(shore.xs))
            if any(crab.shore is shore and abs(crab.home - column) < 2 * CRAB_RANGE for crab in crabs):
                continue
            crab = Crab(shore, column, int(shore.room[column]) + rng.randint(*CRAB_HOME))
            if crab.can_stand(air, column, crab.home_up):
                crabs.append(crab)
    return crabs


@dataclass(eq=False)
class Crabs:
    air: BeachAir
    rng: random.Random
    crabs: list = field(default_factory=list)
    last: tuple | None = None   # where the Prince was last tick
    still: int = 0              # ticks he has not moved

    def __post_init__(self):
        self.crabs = place_crabs(self.air, self.rng)
        for crab in self.crabs:
            crab.until = self.rng.randint(*CRAB_FIRST)

    def advance(self, tick, footing):
        where = None if footing is None else (footing.x, footing.floor, footing.height, footing.action)
        self.still = self.still + 1 if where is not None and where == self.last else 0
        self.last = where
        for crab in self.crabs:
            crab.advance(tick, self.air, footing, self.rng, self.still)

    def pixels(self, tick):
        drawn = [pixel for crab in self.crabs for pixel in crab.pixels(self.air, tick)]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def fish_sprite(*rows):
    """((dx, dy, ink letter), ...) of a picture of rows of letters facing right, from its
    middle."""
    width = max(len(row) for row in rows)
    middle, centre = width // 2, len(rows) // 2
    return tuple((x - middle, y - centre, letter) for y, row in enumerate(rows)
                 for x, letter in enumerate(row) if letter != '.')


# Facing right, its tail at the left: its back dark, its sides silver, its belly white;
# nose up as it climbs, level, nose down as it dives.
FISH_POSES = {
    'big': dict(
        climb=fish_sprite('.........BW',
                          '.......BBBE',
                          '.....BBBSSS',
                          '...BBBSSSW.',
                          'B.BBSSSWW..',
                          'BBbSSWW....',
                          'B..........'),
        level=fish_sprite('B....BBBB...',
                          'BB.BBBBBBBB.',
                          '.BbSSSSSSSEW',
                          'BB.SWWWWWS..',
                          'B...........'),
        dive=fish_sprite('B..........',
                         'BBbBB......',
                         'B.BBBBB....',
                         '...SSBBBB..',
                         '....SWSSBB.',
                         '......WSSE.',
                         '........WSW'),
    ),
    'medium': dict(
        climb=fish_sprite('......BE',
                          '....BBSS',
                          '..BBSSW.',
                          'BbSSW...',
                          'B.......'),
        level=fish_sprite('B..BBBB..',
                          '.BbSSSSEW',
                          'B..SWWW..'),
        dive=fish_sprite('B.......',
                         'BbBB....',
                         '..SBBB..',
                         '...WSSE.',
                         '.....WSW'),
    ),
    'small': dict(
        climb=fish_sprite('...BE',
                          '.BSS.',
                          'BS...'),
        level=fish_sprite('B.BBE',
                          '.BSSW'),
        dive=fish_sprite('BS...',
                         '.BSS.',
                         '...SE'),
    ),
}


def fish_size(y):
    """(size, ticks, high, across) ranges of a leap from row y."""
    share = min(1.0, max(0.0, (y - HORIZON_Y) / (NEAR_Y - HORIZON_Y)))
    return next(kind[1:] for kind in FISH_SIZES if share >= kind[0])


@dataclass(frozen=True)
class Drop:
    x: float
    y: int                      # the water it leaps from and falls back to
    born: int
    ticks: int
    across: float               # pixels a tick
    high: float

    def at(self, tick):
        """(x, y) on a tick, or None once it is back in the water."""
        age = tick - self.born
        if not 0 <= age < self.ticks:
            return None
        share = (age + 1) / self.ticks
        return int(round(self.x + self.across * (age + 1))), int(round(self.y - 4 * self.high * share * (1 - share)))


def splash(x, y, born, size, rng):
    """The drops thrown up where a fish leaves the water or comes back into it."""
    low, high = DROP_HIGH[size]
    return [Drop(x + rng.uniform(-1, 1), y, born, rng.randint(*DROP_TICKS), rng.uniform(-0.9, 0.9),
                 rng.uniform(low, high)) for _ in range(FISH_DROPS[size])]


@dataclass(eq=False)
class Leap:
    x: int
    y: int
    way: int
    born: int
    ticks: int
    high: float
    across: int
    size: str = 'small'
    drops: tuple = ()

    @property
    def end(self):
        return self.born + self.ticks + max(RING_TICKS, DROP_TICKS[1]) + 1

    def pixels(self, tick, open_water):
        age = tick - self.born
        drawn = []

        def put(x, y, colour):
            if 0 <= x < WIDTH and 0 <= y < HEIGHT and open_water[y, x]:
                drawn.append((x, y, colour))

        ends = []
        if age == 0:
            ends.append(self.x)
        if age == self.ticks:
            ends.append(self.x + self.way * self.across)
        wide = 2 if self.size == 'big' else 1
        for x in ends:
            for dx in range(1, wide + 1):
                put(x - dx, self.y, FOAM)
                put(x + dx, self.y, FOAM)
            put(x, self.y - 1, FOAM_PALE)
            put(x, self.y, FOAM_PALE)
        if 0 < age < self.ticks:
            share = age / self.ticks
            x = int(round(self.x + self.way * self.across * share))
            y = int(round(self.y - 4 * self.high * share * (1 - share)))
            pose = 'climb' if share < 0.36 else 'dive' if share > 0.64 else 'level'
            for dx, dy, ink in FISH_POSES[self.size][pose]:
                px, py = x + dx * self.way, y + dy
                # Under the water's face it does not show: it comes out and goes back in.
                if 0 <= px < WIDTH and 0 <= py <= self.y and py < HEIGHT:
                    drawn.append((px, py, FISH_INKS[ink]))
        for drop in self.drops:
            spot = drop.at(tick)
            if spot is not None and 0 <= spot[0] < WIDTH and 0 <= spot[1] < HEIGHT:
                last = tick - drop.born == drop.ticks - 1
                drawn.append((*spot, FOAM_PALE if last else FOAM))
        since = age - self.ticks
        if 0 < since <= RING_TICKS:
            # A ring spreading on the water, wider than tall, fading.
            cx = self.x + self.way * self.across
            across = 1.5 + RING_GROW[self.size] * since
            deep = min(RING_DEEPEST, max(1.0, RING_FLAT * across))
            colour = RING_COLOURS[min(len(RING_COLOURS) - 1, (since - 1) * len(RING_COLOURS) // RING_TICKS)]
            # Round it, broken as it fades.
            points = dict.fromkeys((int(round(cx + across * math.cos(angle))), int(round(self.y + deep * math.sin(angle))))
                                   for angle in numpy.linspace(0, 2 * math.pi, 8 + 4 * since, endpoint=False))
            for index, (x, y) in enumerate(points):
                if since <= RING_TICKS - 2 or index % 2 == 0:
                    put(x, y, colour)
        return drawn


@dataclass(eq=False)
class Fish:
    """A fish leaping in a room's lagoon now and then."""

    air: BeachAir
    rng: random.Random
    leaps: list = field(default_factory=list)
    wait: int = 0

    def __post_init__(self):
        self.wait = self.rng.randint(*FISH_FIRST)
        ys, xs = self.air.glint_points
        lagoon = (ys >= FISH_NEAREST_Y) & ~self.air.deep[ys, xs] if len(xs) else numpy.zeros(0, dtype=bool)
        self.ys, self.xs = ys[lagoon], xs[lagoon]

    def advance(self, tick):
        self.leaps = [leap for leap in self.leaps if leap.end > tick]
        if not len(self.xs):
            return
        self.wait -= 1
        if self.wait > 0:
            return
        self.wait = self.rng.randint(*FISH_EVERY)
        rng = self.rng
        for _attempt in range(20):
            index = rng.randrange(len(self.xs))
            x, y = int(self.xs[index]), int(self.ys[index])
            size, ticks, high, across = fish_size(y)
            way, across = rng.choice((-1, 1)), rng.randint(*across)
            end = x + way * across
            if 0 <= end < WIDTH and self.air.open_water[y, end]:
                ticks = rng.randint(*ticks)
                drops = splash(x, y, tick, size, rng) + splash(end, y, tick + ticks, size, rng)
                self.leaps.append(Leap(x, y, way, tick, ticks, rng.uniform(*high), across, size, tuple(drops)))
                return

    def pixels(self, tick):
        drawn = [pixel for leap in self.leaps for pixel in leap.pixels(tick, self.air.open_water)]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def perch_sprite(*rows, below=0):
    """((dx, dy, ink letter), ...) of a picture of rows of letters facing right, from the
    middle of its feet's row: its last, or this many rows above its last (a wing down)."""
    bottom, middle = len(rows) - 1 - below, len(rows[0]) // 2
    return tuple((x - middle, y - bottom, letter) for y, row in enumerate(rows)
                 for x, letter in enumerate(row) if letter != '.')


# Standing, resting on its belly, landing (wings up, legs down) and flying (wings up,
# level, down), seen from the side facing right, in three sizes: the big one with a red
# spot on its bill and a darker tip. Flying, its wing is as big as the bird and its body
# where it is standing (the last rows of a flight picture are its legs' room), so that
# it neither shrinks nor drops as it takes off.
PERCH_GULLS = {
    'big': dict(
        stand=perch_sprite('...........WWW.....',
                           '..........WWWWW....',
                           '..........WWWWkW...',
                           '..........WWWWWWYYY',
                           '...........WWWW.Ry.',
                           '...........wWWW....',
                           '.......GGGGGWWWW...',
                           '.....GGGGGGGGWWWW..',
                           '....GGGGGGGGGGWWWW.',
                           '...KGGGGGGGGGgWWWW.',
                           '..KKKgGGGGGGgWWWWw.',
                           '.KKWKKggggggWWWWw..',
                           'KKK...wwWWWWWWww...',
                           '.......wwwwwww.....',
                           '.........L.L.......',
                           '.........L.L.......',
                           '........LL.LL......'),
        land=perch_sprite('.KK..............KK.',
                          '..KG............GK..',
                          '...GG..........GG...',
                          '....GGG......GGG....',
                          '.....GGGG..GGGWWW...',
                          '......GGGGGGWWWWkW..',
                          '.......WWWWWWWWWWYYY',
                          '......wWWWWWWWWW.Ry.',
                          '.......wwWWWWWww....',
                          '.........L..L.......',
                          '........LL..LL......'),
        up=perch_sprite('.KK....................',
                        '.KKK...................',
                        '..KWGg.................',
                        '..KGGGg................',
                        '...GGGGg...............',
                        '...WGGGGg..............',
                        '....WGGGGg.............',
                        '.....WGGGGg............',
                        '......WGGGGg...........',
                        '.......WGGGGg..WWW.....',
                        '........WGGGGgWWWWW....',
                        '.W.......GGGGWWWWkW....',
                        '.WWWWWWGGGGGWWWWWWWYYY.',
                        '..WWWWWWWWWWWWWWWWW.Ry.',
                        '...wwWWWWWWWWWWWWw.....',
                        '......wwwwwwwwwww......',
                        '.......................',
                        '.......................',
                        '.......................'),
        level=perch_sprite('KK.....................',
                           '.KKGG..................',
                           '..WWGGGGg..............',
                           '....WWGGGGGg...........',
                           '......WWGGGGGg.WWW.....',
                           '........WWGGGgWWWWW....',
                           '.W.......GGGGWWWWkW....',
                           '.WWWWWWGGGGGWWWWWWWYYY.',
                           '..WWWWWWWWWWWWWWWWW.Ry.',
                           '...wwWWWWWWWWWWWWw.....',
                           '......wwwwwwwwwww......',
                           '.......................',
                           '.......................',
                           '.......................'),
        down=perch_sprite('...............WWW.....',
                          '..............WWWWW....',
                          '.W.......GGGGWWWWkW....',
                          '.WWWWWWGGGGGWWWWWWWYYY.',
                          '..WWWWWGGGGGGWWWWW.Ry..',
                          '...wwWGGGGGGGWWWw......',
                          '.....wGGGGGGGwww.......',
                          '......GGGGGG...........',
                          '.....WGGGGG............',
                          '.....WGGGG.............',
                          '.....KKGG..............',
                          '....KKK................',
                          '....KK.................', below=3),
    ),
    'medium': dict(
        stand=perch_sprite('.......WW..',
                           '......WWWW.',
                           '......WWkYY',
                           '.......WW..',
                           '.....wWWW..',
                           '..GGGGGWWW.',
                           '.GGGGGGGWWw',
                           'KKGGGGGGWw.',
                           '.KKgGGwww..',
                           '......L.L..'),
        land=perch_sprite('..K....K...',
                          '...G..G....',
                          '....GG..WW.',
                          '...WWWWWWkY',
                          '....wWWW...',
                          '.....L.L...'),
        up=perch_sprite('...KK..........',
                        '...KWG.........',
                        '....WGGg.......',
                        '.....WGGg......',
                        '......WGGg.WW..',
                        '.W.....GGgWWWkY',
                        '.WWWWWWGGWWWWYY',
                        '..wwWWWWWWWWw..',
                        '....wwwwwww....',
                        '...............'),
        level=perch_sprite('..KKG..........',
                           '...WWGGGg......',
                           '.....WWGGg.WW..',
                           '.W.....GGgWWWkY',
                           '.WWWWWWGGWWWWYY',
                           '..wwWWWWWWWWw..',
                           '....wwwwwww....',
                           '...............'),
        down=perch_sprite('...........WW..',
                          '.W.....GG.WWWkY',
                          '.WWWWWWGGWWWWYY',
                          '..wwWGGGGWWWw..',
                          '....wGGGGww....',
                          '....WGGG.......',
                          '...KKG.........',
                          '...K...........', below=2),
    ),
    'small': dict(
        stand=perch_sprite('.....WW.',
                           '....WWkY',
                           '....wWW.',
                           '.GGGWWW.',
                           'KGGGGWw.',
                           '.KGGww..',
                           '....L.L.'),
        land=perch_sprite('.K...K..',
                          '..G.G.W.',
                          '..WWWWkY',
                          '...wWW..',
                          '...L.L..'),
        up=perch_sprite('.KK.......',
                        '..KG......',
                        '...WGg....',
                        '....WGgWW.',
                        '.W...GWWkY',
                        '..WWWWWWY.',
                        '...wwww...',
                        '..........'),
        level=perch_sprite('.KKG......',
                           '...WGGgWW.',
                           '.W...GWWkY',
                           '..WWWWWWY.',
                           '...wwww...',
                           '..........'),
        down=perch_sprite('.......WW.',
                          '.W...GWWkY',
                          '..WWWGGWY.',
                          '...wGGww..',
                          '...WGG....',
                          '..KK......', below=1),
    ),
}
for _gull in PERCH_GULLS.values():
    # Resting on its belly: standing, its legs folded under it.
    _legs = {dy for _dx, dy, ink in _gull['stand'] if ink == 'L'}
    _legs -= {dy for _dx, dy, ink in _gull['stand'] if ink != 'L'}
    _gull['rest'] = tuple((dx, dy + len(_legs), ink) for dx, dy, ink in _gull['stand'] if ink != 'L')
# How tall each stands.
PERCH_SIZES = {size: 1 - min(dy for _dx, dy, _ink in gull['stand']) for size, gull in PERCH_GULLS.items()}
PERCH_BEAT = ('up', 'level', 'down', 'level')


def perch_size(base):
    """The size of a gull on wood resting on row base: the one nearest its height there."""
    tall = PERCH_TALL * (base - HORIZON_Y) / (PERCH_FEET_ROW - HORIZON_Y)
    return min(PERCH_SIZES, key=lambda size: abs(PERCH_SIZES[size] - tall))


@dataclass(eq=False)
class PerchGull:
    """A gull that comes down to rest on a perch of the beach now and then, in places
    across it (perches: (x, feet row, base) of each, x across the beach)."""

    rng: random.Random
    perches: list = field(default_factory=list)
    extent: int = WIDTH
    state: str = 'away'         # away, coming, standing, leaving
    until: int = 0
    perch: tuple | None = None
    x: float = 0.0
    y: float = 0.0
    start: tuple = (0.0, 0.0)
    born: int = 0
    flight: int = 0
    facing: int = 1
    resting: int = 0
    speed: tuple = (0.0, 0.0)
    beat: int = 0

    def __post_init__(self):
        self.until = self.rng.randint(*PERCH_FIRST)

    def size(self):
        return perch_size(self.perch[2])

    def alarmed(self, footing, still):
        if footing is None or self.perch is None:
            return False
        distance = math.hypot(footing.x - self.perch[0], footing.floor - self.perch[1])
        return distance < PERCH_TOO_NEAR or (distance < PERCH_ALARM and not still)

    def choose(self, origin):
        """A perch, those in the room he is in (from origin) likelier."""
        weights = [PERCH_HERE if origin <= x < origin + WIDTH else 1 for x, _feet, _base in self.perches]
        return self.rng.choices(self.perches, weights)[0]

    def advance(self, tick, footing, still=0, origin=0):
        """One tick; footing is the Prince's, across the beach, origin where his room starts."""
        rng = self.rng
        if self.state == 'away':
            if tick < self.until or not self.perches:
                return
            perch = self.perch = self.choose(origin)
            if self.alarmed(footing, still):
                self.perch, self.until = None, tick + 24
                return
            # From a way off, and from out of sight of his room if that would be in it.
            way = rng.choice((-1, 1))
            x = perch[0] - way * rng.uniform(*PERCH_FROM)
            if origin - 14 < x < origin + WIDTH + 14:
                x = origin - 14.0 if way > 0 else origin + WIDTH + 14.0
            self.start = (x, max(8.0, perch[1] - rng.uniform(50, 90)))
            self.x, self.y = self.start
            self.flight = max(24, round(abs(perch[0] - x) / rng.uniform(*PERCH_SPEED)))
            self.state, self.born, self.facing = 'coming', tick, way
            return
        self.beat += 1
        if self.state == 'coming':
            share = min(1.0, (tick - self.born) / self.flight)
            ease = 1 - (1 - share) ** PERCH_EASE
            self.x = self.start[0] + (self.perch[0] - self.start[0]) * ease
            self.y = self.start[1] + (self.perch[1] - self.start[1]) * ease
            if share >= 1:
                self.state, self.until, self.resting = 'standing', tick + rng.randint(*PERCH_STAY), 0
            elif self.alarmed(footing, still):
                self.leave()
            return
        if self.state == 'standing':
            if self.alarmed(footing, still) or tick >= self.until:
                self.leave()
                return
            if self.resting:
                self.resting -= 1
            elif rng.random() < PERCH_REST:
                self.resting = rng.randint(*PERCH_REST_TICKS)
            elif rng.random() < PERCH_TURN:
                self.facing = -self.facing
            return
        if self.state == 'leaving':
            vx, vy = self.speed
            self.x, self.y = self.x + vx, self.y + vy
            self.speed = (vx * 1.06, max(-3.0, vy * 1.04))
            if not (-20 <= self.x <= self.extent + 20) or self.y < -20:
                self.state, self.until, self.perch = 'away', tick + rng.randint(*PERCH_AWAY), None

    def leave(self):
        way = self.facing if self.rng.random() < 0.7 else -self.facing
        self.state, self.facing, self.speed, self.resting, self.beat = 'leaving', way, (1.5 * way, -1.6), 0, 0

    def pose(self, tick):
        if self.state == 'standing':
            return 'rest' if self.resting else 'stand'
        if self.state == 'coming' and self.flight - (tick - self.born) <= 4:
            return 'land'
        if self.state == 'leaving' and self.beat <= 2:
            return 'land'
        if self.state == 'coming' and 0.35 < (tick - self.born) / self.flight < 0.6:
            return 'level'   # a glide on the way in
        return PERCH_BEAT[self.beat % len(PERCH_BEAT)]

    def pixels(self, tick, origin=0):
        """Its pixels in the room that starts at origin."""
        if self.state == 'away' or self.perch is None:
            return []
        sprite = PERCH_GULLS[self.size()][self.pose(tick)]
        x, y = int(round(self.x)) - origin, int(round(self.y))
        drawn = [(x + dx * self.facing, y + dy, PERCH_INKS[ink]) for dx, dy, ink in sprite
                 if 0 <= x + dx * self.facing < WIDTH and 0 <= y + dy < HEIGHT]
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def lizard_sprite(*rows):
    """((dx, dy, ink letter), ...) of a picture of rows of letters facing right, from its
    snout (the last column) on the row of its feet (the last row)."""
    bottom, front = len(rows) - 1, len(rows[0]) - 1
    return tuple((x - front, y - bottom, letter) for y, row in enumerate(rows)
                 for x, letter in enumerate(row) if letter != '.')


# Seen from the side facing right: an orange head raised, an ochre back with a darker
# spot over dark legs (so it shows against the dark crevices and the lit rock alike),
# the tail's tip on the rock; a push-up (its front legs straight); running low,
# its legs changing step.
LIZARD_POSES = dict(
    stand=lizard_sprite('.......H.',
                        '..TBBbBHh',
                        'ttTLDDL..'),
    up=lizard_sprite('.......H.',
                     '......BHh',
                     '..TBBbL..',
                     'ttTLDDL..'),
    run=lizard_sprite('.TTBBbBHh',
                      't..L...L.'),
    run2=lizard_sprite('.TTBBbBHh',
                       't...L.L..'),
)


@dataclass(eq=False)
class Ledge:
    """Where the lizard may be: a feet row for each of its columns, and a crevice past one
    end."""

    xs: numpy.ndarray
    rows: numpy.ndarray
    inward: int                 # the end its crevice is past: -1 its left, 1 its right

    @classmethod
    def through(cls, points, inward):
        xs = numpy.arange(points[0][0], points[-1][0] + 1)
        rows = numpy.rint(numpy.interp(xs, [x for x, _y in points], [y for _x, y in points])).astype(int)
        return cls(xs, rows, inward)

    @property
    def hole(self):
        """The first column inside its crevice."""
        return int(self.xs[0]) - 1 if self.inward < 0 else int(self.xs[-1]) + 1

    def shows(self, x):
        return int(self.xs[0]) <= x <= int(self.xs[-1])

    def row(self, x):
        return int(self.rows[min(max(x - int(self.xs[0]), 0), len(self.xs) - 1)])

    def span(self, facing):
        """(lo, hi): the columns its snout may take with all of it on the ledge, facing so."""
        first, last, back = int(self.xs[0]), int(self.xs[-1]), LIZARD_LENGTH - 1
        return (first + back, last) if facing > 0 else (first, last - back)


def lizard_ledges(level_number, room):
    return tuple(Ledge.through(points, inward) for points, inward in LIZARD_LEDGES.get((level_number, room), ()))


@dataclass(eq=False)
class Lizard:
    """A lizard living in the crevices of the boulders: it peeps out, basks on a ledge
    doing push-ups now and then, darts along it and goes in, at once if the Prince comes
    near."""

    ledges: tuple
    rng: random.Random
    state: str = 'in'           # in, peep, out, home
    ledge: Ledge | None = None
    x: int = 0                  # its snout's column
    facing: int = 1
    until: int = 0              # when being in, peeping or being out ends
    target: int | None = None   # where a dart goes
    still_until: int = 0
    bobs: int = 0               # push-up ticks left
    speed: int = LIZARD_SPEED
    step: int = 0               # running ticks, for its legs

    def __post_init__(self):
        rng = self.rng
        if self.ledges and rng.random() < LIZARD_OUT_AT_FIRST:
            self.ledge, self.facing = rng.choice(self.ledges), rng.choice((-1, 1))
            self.x = rng.randint(*self.ledge.span(self.facing))
            self.state, self.until = 'out', rng.randint(*LIZARD_STAY)
            self.still_until = rng.randint(*LIZARD_FREEZE)
        else:
            self.until = rng.randint(*LIZARD_FIRST)

    @staticmethod
    def distance(footing, x):
        return abs(footing.x - x)

    def alarmed(self, footing, still):
        if footing is None or self.ledge is None:
            return False
        distance = self.distance(footing, self.x)
        return distance < LIZARD_TOO_NEAR or (distance < LIZARD_NEAR and not still)

    @classmethod
    def calm(cls, ledge, footing, still):
        if footing is None:
            return True
        distance = min(cls.distance(footing, int(ledge.xs[0])), cls.distance(footing, int(ledge.xs[-1])))
        if ledge.shows(int(footing.x)):
            distance = 0
        return distance >= LIZARD_CLEAR or (still >= LIZARD_CALM and distance >= LIZARD_TOO_NEAR)

    def turn(self):
        """About, its body where it was: its snout where its tail was."""
        self.x -= (LIZARD_LENGTH - 1) * self.facing
        self.facing = -self.facing

    def go_home(self, speed):
        if self.facing != self.ledge.inward:
            self.turn()
        self.state, self.speed, self.target, self.bobs = 'home', speed, None, 0

    def dart(self, tick):
        rng = self.rng
        way = rng.choice((-1, 1))
        if way != self.facing:
            self.turn()
        lo, hi = self.ledge.span(self.facing)
        target = min(hi, max(lo, self.x + way * rng.randint(*LIZARD_DART)))
        if target == self.x:
            self.still_until = tick + rng.randint(*LIZARD_FREEZE)
        else:
            self.target, self.speed = target, LIZARD_SPEED

    def advance(self, tick, footing=None, still=0):
        """One tick; still is how many ticks the Prince has not moved."""
        rng = self.rng
        if self.state == 'in':
            if tick < self.until or not self.ledges:
                return
            ledge = rng.choice(self.ledges)
            if not self.calm(ledge, footing, still):
                self.until = tick + 24
                return
            self.ledge, self.facing = ledge, -ledge.inward
            self.x = ledge.hole + 2 * self.facing       # its head out of the crevice
            self.state, self.until = 'peep', tick + rng.randint(*LIZARD_PEEP)
            return
        if self.state == 'peep':
            if self.alarmed(footing, still):
                self.state, self.until = 'in', tick + rng.randint(*LIZARD_IN) // 2
            elif tick >= self.until:
                self.state, self.until = 'out', tick + rng.randint(*LIZARD_STAY)
                lo, hi = self.ledge.span(self.facing)
                reach = rng.randint(0, LIZARD_DART[1])
                self.target, self.speed = (min(hi, lo + reach) if self.facing > 0 else max(lo, hi - reach)), LIZARD_SPEED
            return
        if self.state == 'out':
            if self.alarmed(footing, still):
                self.go_home(LIZARD_FLEE)
            elif self.target is not None:
                move = max(-self.speed, min(self.speed, self.target - self.x))
                self.x, self.step = self.x + move, self.step + 1
                if self.x == self.target:
                    self.target, self.still_until = None, tick + rng.randint(*LIZARD_FREEZE)
                return
            elif self.bobs:
                self.bobs -= 1
                return
            elif tick >= self.until:
                self.go_home(LIZARD_SPEED)
            elif tick >= self.still_until:
                self.dart(tick)
                return
            elif rng.random() < LIZARD_BOB:
                self.bobs = 4 * rng.randint(*LIZARD_BOBS)
                return
            elif rng.random() < LIZARD_TURN:
                self.turn()
                return
            else:
                return
        # Home: running into its crevice until its tail is in.
        self.x, self.step = self.x + self.ledge.inward * self.speed, self.step + 1
        tail = self.x - (LIZARD_LENGTH - 1) * self.facing
        if (tail - self.ledge.hole) * self.ledge.inward >= 0:
            self.state, self.until = 'in', tick + rng.randint(*LIZARD_IN)

    def pose(self):
        if self.state == 'home' or (self.state == 'out' and self.target is not None):
            return 'run' if self.step % 2 else 'run2'
        if self.bobs and self.bobs % 4 >= 2:
            return 'up'
        return 'stand'

    def pixels(self):
        if self.state == 'in' or self.ledge is None:
            return []
        drawn = []
        for dx, dy, ink in LIZARD_POSES[self.pose()]:
            x = self.x + dx * self.facing
            if self.ledge.shows(x) and 0 <= x < WIDTH:
                y = self.ledge.row(x) + dy
                if 0 <= y < HEIGHT:
                    drawn.append((x, y, LIZARD_INKS[ink]))
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


@dataclass
class Footprint:
    """A print of his foot in the sand: its middle, his floor's row, how wide, when it was
    made, how long it stays whole and whether it is a row nearer (the other foot)."""

    x: int
    y: int
    width: int
    born: int
    hold: int
    lower: bool = False

    def stage(self, tick):
        """Its stage of PRINT_STAGES this tick; past them, gone."""
        age = tick - self.born
        return 0 if age < self.hold else 1 + (age - self.hold) // PRINT_FADE

    def rows(self, tick):
        """((row, shade, columns), ...) of the hollow this tick; none once gone."""
        stage = self.stage(tick)
        if stage >= len(PRINT_STAGES):
            return ()
        left, top = self.x - self.width // 2, self.y - 1 + self.lower
        return tuple((top + k, shade, range(left + inset, left + self.width - inset))
                     for k, (shade, inset) in enumerate(PRINT_STAGES[stage]))


@dataclass(eq=False)
class Footprints:
    air: BeachAir
    rng: random.Random
    prints: list = field(default_factory=list)
    last: int | None = None     # the column of the last print

    def advance(self, tick, footing):
        if footing is None:
            self.last = None
        elif footing.on_floor:
            foot, floor = int(footing.foot), footing.floor
            if ((self.last is None or abs(foot - self.last) >= PRINT_APART)
                    and self.air.shade(foot, floor, 'mid') is not None and self.air.off_quicksand(foot, floor)):
                self.last = foot
                lower = not self.prints[-1].lower if self.prints else False
                self.prints.append(Footprint(foot, floor, self.rng.randint(*PRINT_WIDTH), tick,
                                             self.rng.randint(*PRINT_HOLD), lower))
                del self.prints[:-PRINTS_KEPT]
        self.prints = [footprint for footprint in self.prints if footprint.stage(tick) < len(PRINT_STAGES)]

    def pixels(self, tick):
        drawn = []
        for footprint in self.prints:
            for row, shade, columns in footprint.rows(tick):
                for x in columns:
                    colour = self.air.shade(x, row, shade)
                    if colour is not None:
                        drawn.append((x, row, colour))
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


@dataclass(eq=False)
class Sinking:
    """The quicksand about him while the game sinks him, and after: when he fell in and
    went under (ticks), the collar's height at each column ({column: rows}), the columns
    of his body at the cut and of the collar as last drawn, the grains in the air, the
    hollow he left, and the rows just over the cut as drawn before the characters."""

    rng: random.Random
    began: int | None = None
    gone: int | None = None
    heights: dict = field(default_factory=dict)
    lumps: dict = field(default_factory=dict)       # {column: (rows more below, clod)}
    runs: tuple = ()
    span: tuple | None = None
    grains: list = field(default_factory=list)
    hollow: Footprint | None = None
    under: numpy.ndarray | None = None
    tick: int = 0
    lip: int = SINK_LIP

    @property
    def active(self):
        return self.began is not None

    def advance(self, tick, footing):
        self.tick = tick
        sinking = footing is not None and footing.sequence == SINK_SEQUENCE
        if not sinking:
            return
        rng = self.rng
        if self.began is None:
            self.began = tick
            x = int(footing.x)
            self.throw(tick, [(x - 6, -1), (x + 6, 1)], SINK_SPLASH, SINK_SPLASH_HIGH)
        if footing.action == SINK_GONE and self.gone is None:
            self.gone = tick
            if self.span is not None:
                left, right = self.span
                middle = (left + right) // 2
                self.throw(tick, [(middle - 2, -1), (middle + 2, 1)], SINK_CLOSE, GRAIN_HIGH)
                width = max(SINK_HOLLOW_WIDTH[0], min(SINK_HOLLOW_WIDTH[1], right - left - 2 * SINK_SPREAD))
                self.hollow = Footprint(middle, SINK_SURFACE, width, tick, SINK_HOLLOW)
        self.grains = [grain for grain in self.grains if grain.born + grain.ticks > tick]
        if self.gone is None:
            if self.span is not None:
                for _ in range(SINK_CHURN):
                    column = rng.randint(*self.span)
                    height = self.heights.get(column, rng.randint(*SINK_HIGH)) + rng.choice((-1, 1))
                    self.heights[column] = min(max(height, SINK_HIGH[0]), SINK_HIGH[1])
                    self.lumps.pop(rng.randint(*self.span), None)
            if self.runs and rng.random() < SINK_GRAINS:
                left, right = rng.choice(self.runs)
                self.throw(tick, [(left - 1, -1), (right + 1, 1)], 1, GRAIN_HIGH)
        elif (tick - self.gone) % SINK_SETTLE == SINK_SETTLE - 1:
            self.heights = {column: height - 1 for column, height in self.heights.items() if height > 1}
            self.lip = max(0, self.lip - 1)

    def throw(self, tick, ends, count, high):
        """count grains from ends ((column, way out), ...) over the cut."""
        rng = self.rng
        for _ in range(count):
            x, way = rng.choice(ends)
            self.grains.append(Grain(x, SINK_SURFACE - 1, tick, rng.randint(*GRAIN_TICKS),
                                     way * rng.uniform(*GRAIN_ACROSS) * 1.5, rng.uniform(*high),
                                     SINK_INKS[rng.choice(('wet', 'deep', 'deep', 'lit'))]))

    def pixels_under(self, tick):
        """The hollow he left, under the characters."""
        hollow = self.hollow
        if hollow is None or hollow.stage(tick) >= len(SINK_HOLLOW_STAGES):
            return []
        drawn = []
        for row, ink, share in SINK_HOLLOW_STAGES[hollow.stage(tick)]:
            half = hollow.width * share / 2
            for x in range(int(math.ceil(hollow.x - half)), int(hollow.x + half) + 1):
                if 0 <= x < WIDTH:
                    drawn.append((x, SINK_SURFACE + row, SINK_INKS[ink]))
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]

    def pixels_over(self, band):
        """The collar and the grains over the characters; band the rows just over the cut
        as they are drawn with the characters."""
        if self.under is None or self.under.shape != band.shape:
            return []
        top = SINK_SURFACE - SINK_ROWS
        if self.gone is None:
            body = (band[..., :3] != self.under[..., :3]).any(axis=2).any(axis=0)
            columns = numpy.nonzero(body)[0]
            if len(columns):
                breaks = numpy.nonzero(numpy.diff(columns) > 2)[0]
                self.runs = tuple(zip(columns[numpy.r_[0, breaks + 1]].tolist(), columns[numpy.r_[breaks, -1]].tolist()))
                self.span = (max(0, self.runs[0][0] - SINK_SPREAD), min(WIDTH - 1, self.runs[-1][1] + SINK_SPREAD))
        if self.span is None:
            return []
        drawn = []
        left, right = self.span
        middle, half = (left + right) / 2, (right - left) / 2 + 0.5
        for column in range(left, right + 1):
            outside = min(max(0, start - column, column - end) for start, end in self.runs)
            if column not in self.heights:
                self.heights[column] = self.rng.randint(*SINK_HIGH) if self.gone is None else 0
            up = min(self.heights[column], SINK_SPREAD + 1 - outside, SINK_ROWS)
            across = (column - middle) / half
            if column not in self.lumps:
                rng = self.rng
                self.lumps[column] = (rng.choice((-1, 0, 0, 1)),
                                      rng.choice(('lit', 'pale')) if rng.random() < SINK_CLODS else None)
            more, clod = self.lumps[column]
            down = int(round(self.lip * max(0.0, 1 - across * across)))
            down = max(0, down + more) if down else 0
            rows = range(SINK_SURFACE - max(up, 0), SINK_SURFACE + down + (up <= 0 and down > 0))
            if not len(rows):
                continue
            # Its top in the light, but on its slope away from the sun (on the left); its
            # foot in shadow, darkest in front of him.
            shaded = outside and column < self.runs[0][0]
            for index, row in enumerate(rows):
                ink = clod if clod is not None and index == len(rows) // 2 and len(rows) > 2 else 'sand'
                if row == rows[-1] and len(rows) > 1:
                    ink = 'deep' if abs(across) < 0.45 and down >= SINK_LIP else 'mid'
                elif row == rows[0]:
                    ink = 'sand' if shaded else 'lit'
                drawn.append((column, row, SINK_INKS[ink]))
        for grain in self.grains:
            spot = grain.at(self.tick)
            if spot is not None and 0 <= spot[0] < WIDTH and top - 12 <= spot[1] < SINK_SURFACE:
                drawn.append((*spot, grain.colour))
        if not drawn:
            return []
        xs, ys, colours = zip(*drawn)
        return [(numpy.array(xs), numpy.array(ys), numpy.array(colours))]


def foliage_mask(rgb):
    r, g, b = (rgb[..., channel].astype(numpy.int16) for channel in range(3))
    return (g >= r + FOLIAGE_GREEN[0]) & (g >= b + FOLIAGE_GREEN[1]) & (r < FOLIAGE_RED)


@dataclass(eq=False)
class Plant:
    """A palm's crown or a tuft of grass: where it is across the room, its parts (fronds
    or blades: the x across the room of each), the pixels that change when a part bends
    so far either way, and how far each is bent now, the way the last gust blew."""

    x: int
    changes: dict               # {(part, bend, way): (xs, ys, colours)}
    parts: tuple | None = None  # x of each part (by default one, where it is)
    way: int = 1
    bends: list = field(default_factory=list)
    until: list = field(default_factory=list)
    rising: list = field(default_factory=list)

    def __post_init__(self):
        if self.parts is None:
            self.parts = (self.x,)
        count = len(self.parts)
        self.bends, self.until, self.rising = [0] * count, [0] * count, [True] * count

    @property
    def lean(self):
        """The way it leans now, or 0."""
        return self.way if any(self.bends) else 0

    def active(self):
        """The keys of changes of its parts bent now."""
        return [(part, bend, self.way) for part, bend in enumerate(self.bends) if bend]


def leaning(rgb, foliage, zone, x, top, bottom, share=None, parts=None):
    """A Plant whose zone (between rows top and bottom) bends: share [y, x] how much of
    a bend each pixel takes (0 to 1, by default all of it), parts [y, x] the part (frond
    or blades) it bends with (by default one). Each pixel takes the one as far upwind of
    it as it bends, where either is foliage, so the leaves move and the sky fills in
    behind them; a pixel a leaf moves into goes with that leaf's part, so a frond's tip
    goes with it past the edge of its part."""
    filled = numpy.nonzero(zone[top:bottom].any(axis=0))[0]
    left = max(0, int(filled[0]) - BREEZE_BENDS) if len(filled) else 0
    right = int(filled[-1]) + BREEZE_BENDS + 1 if len(filled) else 1
    rows, columns = slice(top, bottom), slice(left, right)
    rgb, foliage, zone = rgb[rows, columns], foliage[rows, columns], zone[rows, columns]
    share = numpy.ones(zone.shape) if share is None else share[rows, columns]
    parts = numpy.zeros(zone.shape, dtype=int) if parts is None else parts[rows, columns]
    height, width = zone.shape
    ys_all, xs_all = numpy.mgrid[0:height, 0:width]
    found = []
    for bend in range(1, BREEZE_BENDS + 1):
        shift = numpy.where(zone, numpy.floor(share * bend + 1 - BREEZE_FROM).astype(int), 0)
        for way in (-1, 1):
            sx = numpy.clip(xs_all - way * shift, 0, width - 1)
            source = rgb[ys_all, sx]
            moved = zone & (shift > 0) & (foliage | foliage[ys_all, sx]) & (source != rgb).any(axis=2)
            ys, xs = numpy.nonzero(moved)
            owner = numpy.where(foliage[ys, sx[ys, xs]], parts[ys, sx[ys, xs]], parts[ys, xs])
            found.append((bend, way, xs + left, ys, source[ys, xs], owner))
    named = numpy.unique(numpy.concatenate([owner for *_, owner in found]))
    changes, columns = {}, [[] for _ in named]
    for bend, way, xs, ys, colours, owner in found:
        for part, name in enumerate(named):
            mine = owner == name
            changes[part, bend, way] = (xs[mine], ys[mine] + top, colours[mine])
            columns[part].append(xs[mine])
    return Plant(int(x), changes, tuple(int(numpy.concatenate(c).mean()) for c in columns) or None)


def find_plants(rgb, level_number, room):
    """The palms by the cave (their crowns picked by hand) and the tufts of grass on the
    dunes elsewhere."""
    foliage = foliage_mask(rgb)
    height, width = foliage.shape
    plants = []
    crowns = PALM_CROWNS.get((level_number, room), ())
    if crowns:
        rows, columns = numpy.mgrid[0:PALM_LOWEST, 0:width]
        distances = numpy.stack([numpy.hypot(columns - x, rows - y) for x, y in crowns])
        nearest = distances.argmin(axis=0)
        for index, (x, y) in enumerate(crowns):
            mine = numpy.zeros_like(foliage)
            mine[:PALM_LOWEST] = (nearest == index) & (distances[index] < PALM_REACH)
            zone = mine.copy()
            zone[:PALM_LOWEST] &= distances[index] >= PALM_STILL
            # The tips bend most; each frond, a sector about the crown, on its own.
            share = numpy.zeros(foliage.shape)
            share[:PALM_LOWEST] = numpy.clip((distances[index] - PALM_STILL) / (PALM_REACH - PALM_STILL), 0, 1)
            parts = numpy.zeros(foliage.shape, dtype=int)
            angle = numpy.arctan2(rows - y, columns - x) % (2 * math.pi)
            parts[:PALM_LOWEST] = (angle / (2 * math.pi) * PALM_SECTORS).astype(int) % PALM_SECTORS
            if (foliage & zone).any():
                plants.append(leaning(rgb, foliage & mine, zone, x, 0, PALM_LOWEST, share, parts))
        return tuple(plants)
    filled = numpy.nonzero(foliage.any(axis=0))[0]
    if not len(filled):
        return ()
    breaks = numpy.nonzero(numpy.diff(filled) > GRASS_GAP)[0]
    rows, columns = numpy.ogrid[0:height, 0:width]
    for first, last in zip(numpy.r_[filled[0], filled[breaks + 1]], numpy.r_[filled[breaks], filled[-1]]):
        tuft = numpy.zeros_like(foliage)
        tuft[:, first:last + 1] = foliage[:, first:last + 1]
        ys = numpy.nonzero(tuft.any(axis=1))[0]
        top, foot = int(ys[0]), int(ys[-1])
        if tuft.sum() < GRASS_LEAST or foot - top > GRASS_TALLEST or last - first > GRASS_WIDEST:
            continue
        zone = numpy.zeros_like(tuft)
        still = int(foot - (foot - top) * GRASS_STILL)
        zone[max(0, top - 1):still + 1, max(0, first - 2):last + 3] = True
        # The tops bend most; a few blades at a time, each on its own.
        share = numpy.broadcast_to(numpy.clip((still + 1 - rows) / max(1, still + 1 - top), 0, 1), (height, width))
        parts = numpy.broadcast_to(numpy.clip((columns - first + 2) // GRASS_BLADES, 0, None), (height, width))
        plants.append(leaning(rgb, tuft, zone, (first + last) // 2, max(0, top - 1), foot + 1, share, parts))
    return tuple(plants)


@dataclass(eq=False)
class Breeze:
    """The gusts over the beach, crossing it from one end (the same all the while), and
    the plants they lean: (origin of its room, Plant) for each, extent how wide it is."""

    rng: random.Random
    plants: list = field(default_factory=list)
    extent: int = WIDTH
    way: int = 1                # the way it blows
    gust: int | None = None     # when the last gust came in at the windward end
    length: int = 0
    next: int = 0

    def __post_init__(self):
        self.way = self.rng.choice((-1, 1))
        self.next = self.rng.randint(*BREEZE_FIRST)

    def join(self, plants, origin=0):
        """The plants of a room that starts at origin."""
        self.plants.extend((origin, plant) for plant in plants)

    def advance(self, tick):
        if not self.plants:
            return
        rng = self.rng
        if tick >= self.next:
            self.gust, self.length = tick, rng.randint(*BREEZE_TICKS)
            self.next = tick + self.length + rng.randint(*BREEZE_EVERY)
        for origin, plant in self.plants:
            calm = True
            for part, at in enumerate(plant.parts):
                x = origin + at
                reaches = None if self.gust is None else self.gust + (x if self.way > 0 else self.extent - x) / BREEZE_SPEED
                if reaches is not None and reaches <= tick < reaches + self.length:
                    calm = False
                    plant.way = self.way
                    self.blow(plant, part, tick)
                elif plant.bends[part] and tick >= plant.until[part]:
                    # It settles a pixel a tick.
                    plant.bends[part] -= 1
                    plant.until[part], plant.rising[part] = tick + 1, True
            if calm and rng.random() < FLUTTER:
                part = rng.randrange(len(plant.parts))
                if not plant.bends[part]:
                    plant.way = self.way
                    plant.bends[part], plant.until[part] = 1, tick + rng.randint(*FLUTTER_TICKS)

    def blow(self, plant, part, tick):
        """A tick of a gust on a part: it bends a pixel, fully, back a pixel, upright."""
        if tick < plant.until[part]:
            return
        if plant.rising[part]:
            # (A fluttering frond may be bent already.)
            plant.bends[part] = min(plant.bends[part] + 1, BREEZE_BENDS)
            if plant.bends[part] >= BREEZE_BENDS:
                plant.rising[part], plant.until[part] = False, tick + self.rng.randint(*BREEZE_PEAK)
            else:
                plant.until[part] = tick + 1
        else:
            plant.bends[part] -= 1
            if plant.bends[part] <= 0:
                plant.bends[part], plant.rising[part] = 0, True
                plant.until[part] = tick + self.rng.randint(*BREEZE_BACK)
            else:
                plant.until[part] = tick + 1

    def pixels(self, origin=0):
        """The changes of the plants bending in the room that starts at origin."""
        return [plant.changes[key] for start, plant in self.plants if start == origin
                for key in plant.active() if len(plant.changes[key][0])]


@dataclass(eq=False)
class BeachAmbience:
    """One room of the beach: its own surf, glints, crabs, fish, lizard and footprints,
    and the beach it is part of (world), whose gulls, resting gull and breeze go from
    room to room. On its own it is a beach of one room."""

    room: int
    air: BeachAir
    rng: random.Random = field(default_factory=random.Random)
    world: 'BeachWorld | None' = None
    surf: list = field(default_factory=list)
    glints: Glints | None = None
    crabs: Crabs | None = None
    fish: Fish | None = None
    lizard: Lizard | None = None
    footprints: Footprints | None = None
    sinking: Sinking | None = None
    sounds: list = field(default_factory=list)
    tick: int = 0
    floor: int | None = None    # the Prince's floor row when he was last here
    front: list = field(default_factory=list)   # drawn again over the characters

    def __post_init__(self):
        self.surf = [Surf(shore, random.Random(self.rng.random())) for shore in self.air.shores]
        self.glints = Glints(self.air, random.Random(self.rng.random()))
        self.crabs = Crabs(self.air, random.Random(self.rng.random()))
        self.fish = Fish(self.air, random.Random(self.rng.random()))
        self.lizard = Lizard(self.air.ledges, random.Random(self.rng.random()))
        self.footprints = Footprints(self.air, random.Random(self.rng.random()))
        if self.air.quicksand is not None:
            self.sinking = Sinking(random.Random(self.rng.random()))
        if self.world is None:
            self.world = BeachWorld((self.room,), random.Random(self.rng.random()))
        self.world.join(self)

    @property
    def gulls(self):
        return self.world.gulls

    @property
    def perched(self):
        return self.world.perched

    @property
    def breeze(self):
        return self.world.breeze

    @property
    def origin(self):
        return self.world.origin(self.room)

    def see_gates(self, art):
        """Nothing on the beach watches the gates."""

    def advance(self, terrain=None, footing=None, thuds=(), shakes=()):
        """One game tick of the whole beach, the Prince in this room."""
        self.world.advance(self.room, footing)

    def step(self, footing):
        """One tick of the room's own effects; footing None while he is elsewhere."""
        self.tick += 1
        if footing is not None:
            self.floor = footing.floor
        for surf in self.surf:
            surf.advance(self.tick)
        self.glints.advance(self.tick)
        self.crabs.advance(self.tick, footing)
        self.fish.advance(self.tick)
        self.lizard.advance(self.tick, footing, self.crabs.still)
        self.footprints.advance(self.tick, footing)
        if self.sinking is not None:
            self.sinking.advance(self.tick, footing)

    def draw(self, frame):
        world, origin, sun = self.world, self.origin, self.air.sun
        pulses = ray_pulses(world.tick, world.sun_rays)
        parts = [] if sun is None else sun.pixels(pulses)
        parts += world.breeze.pixels(origin)
        pixels = None
        if sun is not None and sun.leaves is not None:
            # The leaves lit as the breeze has them now, before anything goes over them.
            pixels = numpy.array(frame)
            put(pixels, parts)
            sun.leaves.light(pixels, pulses, self.air.plants)
            parts = []
        parts += self.footprints.pixels(self.tick)
        parts += [part for surf in self.surf for part in surf.pixels(self.tick)]
        parts += self.glints.pixels(self.tick)
        parts += self.fish.pixels(self.tick)
        parts += world.gulls.pixels(self.air, origin)
        parts += self.crabs.pixels(self.tick)
        gull = world.perched.pixels(world.tick, origin)
        parts += gull
        # The resting gull coming to, on or leaving wood nearer than the Prince (its base
        # lower on the screen than his floor, as the raft and the big log) goes over him:
        # over_actors draws it again once the characters are drawn.
        perch = world.perched.perch
        self.front = gull if gull and self.floor is not None and perch[2] > self.floor else []
        parts += self.lizard.pixels()
        sinking = self.sinking if self.sinking is not None and self.sinking.active else None
        if sinking is not None:
            parts += sinking.pixels_under(self.tick)
        if pixels is None:
            if sinking is None:
                return painted(frame, parts)
            pixels = numpy.array(frame)
        put(pixels, parts)
        if sinking is not None:
            # The rows just over the cut before he is drawn, to find him in them after.
            sinking.under = pixels[SINK_SURFACE - SINK_ROWS:SINK_SURFACE].copy()
        return Image.fromarray(pixels, frame.mode)

    def over_actors(self, frame, player_bounds=None):
        """What is nearer than the Prince, drawn over the characters (once a draw): the
        resting gull on nearer wood, and the quicksand about him."""
        front, self.front = self.front, []
        sinking = self.sinking if self.sinking is not None and self.sinking.active else None
        if sinking is not None and sinking.under is not None:
            pixels = numpy.array(frame)
            put(pixels, sinking.pixels_over(pixels[SINK_SURFACE - SINK_ROWS:SINK_SURFACE]) + front)
            sinking.under = None
            return Image.fromarray(pixels, frame.mode)
        return painted(frame, front)

    @property
    def takes_the_sinking(self):
        """Whether it draws the quicksand about him in place of the game's sprinkle."""
        return self.sinking is not None


def painted(frame, parts):
    """frame with parts ((xs, ys, colours), ...) put in."""
    if not parts:
        return frame
    pixels = numpy.array(frame)
    put(pixels, parts)
    return Image.fromarray(pixels, frame.mode)


def put(pixels, parts):
    """parts ((xs, ys, colours), ...) put in pixels ([y, x, RGB...])."""
    for xs, ys, colours in parts:
        pixels[ys, xs, :3] = colours


@dataclass(eq=False)
class BeachWorld:
    """A beach's rooms side by side as one place (strip: its rooms, left to right): each
    room's own effects keep going while the Prince is in another, and the far gulls, the
    resting gull and the breeze move across all of it, in places across the beach (the
    room k of the strip runs from k * WIDTH). A room joins it once it has been read."""

    strip: tuple
    rng: random.Random = field(default_factory=random.Random)
    rooms: dict = field(default_factory=dict)        # {room: BeachAmbience}
    gulls: Gulls | None = None
    perched: PerchGull | None = None
    breeze: Breeze | None = None
    tick: int = 0

    def __post_init__(self):
        extent = len(self.strip) * WIDTH
        # The sun's rays, the same sun over every room.
        self.sun_rays = tuple((self.rng.randint(*SUN_RAY_TICKS), self.rng.uniform(0, 2 * math.pi)) for _ in SUN_RAYS)
        self.gulls = Gulls(random.Random(self.rng.random()), extent)
        self.perched = PerchGull(random.Random(self.rng.random()), extent=extent)
        self.breeze = Breeze(random.Random(self.rng.random()), extent=extent)

    def origin(self, room):
        return self.strip.index(room) * WIDTH

    def enter(self, room, air):
        """The room's ambience as he left it, or, the first time, a new one read from air."""
        if room not in self.rooms:
            BeachAmbience(room, air, random.Random(self.rng.random()), self)
        return self.rooms[room]

    def join(self, ambience):
        origin = self.origin(ambience.room)
        self.rooms[ambience.room] = ambience
        self.perched.perches.extend((origin + x, feet, base) for x, feet, base in ambience.air.perches)
        self.breeze.join(ambience.air.plants, origin)

    def advance(self, room, footing):
        """One tick: every room's own effects (only his own seeing him), then the gulls,
        the resting gull and the breeze over the whole beach."""
        self.tick += 1
        for ambience in self.rooms.values():
            ambience.step(footing if ambience.room == room else None)
        here, origin = self.rooms[room], self.origin(room)
        if footing is not None and origin:
            footing = replace(footing, x=footing.x + origin, foot=footing.foot + origin)
        self.gulls.advance(self.tick, here.air, origin)
        self.perched.advance(self.tick, footing, here.crabs.still, origin)
        self.breeze.advance(self.tick)
