# Desert Recovery

Level 2 uses the original LEVL resource and Desert.rsrc CUST/SHAP/CTBL data.
The shore's planks advance through six animation steps, two per image
(Anim/DrawDsrtPlanks, CODE:18 0808-08b4).

The stone chamber's painting is lifted 20 pixels to meet the shore. This is
an approved port artwork exception, not native behaviour. See
[Desert artwork](DESERT_ARTWORK.md).

## Stones And Exit

`DesertState` implements the CODE:18 desert controller independently of the
window. KeepTime (CODE:2 512a-5136) triggers the loaded room's stones through
TriggerStone (18:0d90-0dd2), which chooses an inclusive Rnd(10) + 21 delay.
The 21-31 frames start on entering the stone room, not on arriving at the beach.
Once triggered, stone animations continue offscreen; delayed rises wait while
the Prince is dead or uses sequence 27 (18:0a82-0a9e).

Stones have the original 0-13 phases. The port supplements the original
standing-pose checks for [quick moves](#quick-moves-across-the-stones).
SinkDsrtStone (18:0cce) advances a departing stone immediately, before the normal
AnimTrobs frame. Stepping on the marked stone fails the puzzle; jumping over it
does not. SetupDesert (18:043c-0448) clears contact and failure on room entry.
Returning to the stone room schedules a fresh delayed rise for stones at phase 0.

Keeping only the marked stone raised starts the original counter and cues 46,
55 and 53, then arms the exit with song 47 (18:0050-0166, 07ca–07fa).
The first of the gate's twenty animation steps runs on the following gameplay
update. Effect 17 waits for cue 55 to finish and stops after phase 20
(18:067c-0706). The phase lives in the exit cell's five low foreground bits.
The gate collision 4:5b0e lets the body through from phase 19. DesertFunc's
exit check (18:02f8-0332) then ends the level as soon as the Kid's X in native
room 1 is left of the origin (native X < 207), whatever the phase: the port
waited for phase 20 (`exit_open`) until 2026-10-31. DoRunJump's gate test (low byte below 104)
always obstructs a running jump, open or not
([gate barriers](research/gate-barrier-distances.md)). DrawDsrtExit (18:074c-0788) shifts the door and its wall symbol
three pixels **left** per phase, at unchanged heights, on background pass 11.
The foreground cliff stays fixed. RedrawStone (18:0aa8-0b36) shows the small
marked-stone symbol at phase 9 and its raised version only above that phase.
DrawCustomRoomImg (3:2476–2486) intersects each rising stone with
its tile redraw bounds. In the chamber they end at Y245, excluding
the bottom dots of SHAP 4009 and 4012. The port applies the same
clip when compositing the moving stones over the floor.

The three symbol variants use the same puzzle controller. SetupDesert chooses
Rnd(2) for the symbol and Rnd(4) + 1 for the marked stone (18:046a-0484).
All fifteen combinations were compared with execution of CODE:18, including
the complete opening sequence. Failure song 49 is requested on leaving the
marked stone, after SinkDsrtStone succeeds (18:02c4-02e2), not on initial contact.

A controller audit compared 3,540 updates across thirty routes covering all
three symbols, all five marked-stone choices, and both stepping on and jumping
over the marked stone. It compared stone phases, failure state, solution
counter, gate position and puzzle cues with initial random rise delays copied
between simulations. Drawing bookkeeping and ambient music were excluded.
The later [campaign replay](research/early-campaign-audit.md#beach-palette-and-stone-chamber)
also checks the order of the activation song and the first visible gate movement.

CheckFloor (4:3616-3628) treats tile 30 as unsupported below phase 2.
The live stone phases must therefore feed terrain queries, not just rendering.
StartFall (4:4d94-4db2) selects SEQS:27 and death method 8 for desert falls,
calling 18:0d06 to sink both the remembered and current foot-contact stones.
SEQS:27 supplies all sinking displacements without ordinary fall gravity.
SetupSand (18:051e-0666) uses CUST 4/5 at bottom 243, centered on the actor,
and the sand surface conceals the submerged body. ClipChar 4:4146 calls
18:0026 for every desert character: its clip ends at Y 240 (bottom =
min(bottom, 240)), sinking or not, so the peel alone fills rows 240-242.
`tools.probe_actor_cover --level 2` runs the original GetCharEdges,
QuickFloor, ClipChar and MarkBufsForRect for the Prince's frames of every
room and draws the cells they mark; the port's covers and clip match them,
the sand peel (not drawn natively) excluded.

The importer prepares original MIDI cues 46-50, including failure and quicksand
death songs. AnimDsrtStone (18:0a3c-0a56) starts song 50 when the last rise ends.
DesertFunc (18:01ee-0278) keeps waves until song 50 plays; subsequent background
requests require a living actor outside mode 7, no playing song or active stone,
and inclusive Rnd(30) == 0. Shores permit those requests only after the first
desert music request. Music disabled in the port suppresses this ambient song.

The closed entrance uses the desert barrier branch in GetBarrCode (4:532e).
The desert controller owns the outer shore boundaries rather than following
dummy room links. Space retry resets the stones and gate and keeps the selected
symbol and marked stone. File load resets the selection and chooses again on
chamber entry. F3 placement resets the puzzle. The manual option applies after
the puzzle exit.

### Quick moves across the stones

DesertFunc calls the contact check at CODE 18:01e6 before checking the
solution at 01ea. In native room 1, 18:0290-02f2 compares the supporting
column with the previous one. Only the poses accepted by 18:03b2-0422
can sink the previous stone and replace that column.

The Windows controls can take a jump from the brake (SEQS 13, poses
50-52) or replace pose 15 after landing or stepping. The port keeps the
supporting column before the next command adjusts X. The usual stone
update consumes it once if the new pose supplies no contact. The port
also counts the first foot of the brake (pose 53) on a stone. From X452
facing left, the last running contact, braking foot and stop are in
columns 7, 6 and 5. Skipping 6 used to leave its stone up. These are
port choices. The controller never fills in columns crossed in the air.

In the Windows campaign replay with desert seed 20, shorten the two
neutral waits after the eight Left samples and the jump in
[`level2-windows.rle`](research/early-campaign-tapes/level2-windows.rle)
from 40 to 5 and 35 to 16. The old port left columns 5 and 2 up in
addition to the marked column 4. The quick route now registers 5 and 2
on level updates 113 and 131, reaches gate phase 20 on 189 and enters
level 3. The unchanged tape still reaches phase 20 on 244.

### Keeping the Prince's feet on the sand

The Windows port allows for the wide base of the stone door in native
room 1. Its closed right edge at boot height is X85 (CUST 4000, record 2).
The original type-1 barrier ends at X72. The port uses X85 for running
and forward jumps. Steps and vertical jumps use X84 so the Prince can
stand one pixel closer. Each face moves left three pixels per opening
phase until it reaches X72 (phase 4 for steps, phase 5 for running).
The [native distance query](research/gate-barrier-distances.md) and
the phase-19 passage check are unchanged.

On the run, the port checks the base with the six-pixel reach of the
braking foot while the upper body still meets the original barrier.
Otherwise the outstretched arm would replace pose 7 at X91 with a bump
and delay the last stone by three updates on the quick route above.

From X119 facing left, two short Left presses stop at X92 with the toe
at X89. A fresh Left or Shift+Left uses the usual SEQS:42 wall step
and SEQS:47 recoil to X104. Holding Left through the recoil returns
the Prince to X92 and waits for the door to open. Up queued during
the recoil clears the rock. These inputs match the Windows v0.7 pose
timing relative to the stop. The test compares the resting sprite
with the door's opaque pixels.

On the approach (pose 124) and the turn back toward the door (poses
47..49), the boot or upper body extends beyond the planted foot.
The port moves only the painted sprite just clear of the door in
those poses. The collision bounds, foot contact and recorded positions
stay unchanged. The live ghost uses the same adjustment.

While the gate opens, a step can select SEQS:38. After pose 121 the
sequence links to SEQS:211 for poses 122..132. The port keeps the
pending directions across this link so a tapped Up or Right still
starts a jump or turn when the step ends.

At X122, the last safe start for a step toward the door, pose 121
would shift the supporting foot from X124 to X125 on the first stone.
If the step would start without an offset, it takes three pixels up
front and uses the next shorter sequence to reach the same spot.

The port limits the SEQS:47 retreat from this rock to X116. Without
that limit, a forward jump against the door from X119 ends at X122.
Turning around there puts the Prince in quicksand if the first stone
has sunk. X116 is the last safe start for a turn. At X117 the turning
foot reaches X125 on pose 48, in the first stone's column.

### Turning and jumping beside the closed door

The original playtest recording crossed behind the closed door while
facing away from it. From X119 facing left on native room 1's middle
row, two short Left inputs used to settle at X80. Right turned the Prince
to X89, and Up selected SEQS:28. On pose 72 his collision edges are
60..95. Pose 73 widens them to 58..96. The port's overlap recovery treated
the right edge's growth as a fresh approach to the gate's left face at
X62, pushing the Prince to X38 with the first bump pose.

The original LoadFrame 4:2a72, SetupSword 3:0ac8, GetCharEdges 4:5cbc,
CheckBarr 4:4e34 and CheckCollide1 4:54da request no bump for the warm
pose-15, 67..79 traces at phases 0, 18 and 19. The probe supplies each
pose, SEQS:28 X offsets, the room and gate word, empty MOB bank and zero
float timer. It uses original frame records and SHAP header sizes, a
QuickDraw rectangle stand-in and a recording stub for Collide. A control
from X100 to X75 facing left calls Collide(+2, front) at phases 0 and 18
and passes at phase 19.

The port uses its existing edge-crossing admission for the desert gate
during the Prince's SEQS:14/28. The replay completes the jump on the
shore from the new X92 stop (turn to X101) at phase 0 and the X80 stop
at phase 18. It also checks the old X80 start at phase 0. Holding Left
through the opening starts the run on phase 19 and reaches level 3.

## Manual Challenge

The original COPY:8005 resource supplies nineteen page/symbol pairs.
TEXT:8005, SHAP:8005-8014, CTBL:8000 and NFNT:24878 supply the prompt,
symbols, colors and font. CODE:02 also contains the native PlayNIS 100,
CopyProtectionDialog and symbol drawing/selection routines. The port uses
those resources in its modal renderer. The original `TextInRect 17:285a`
measures the breaking space on the first line and uses the font's
ascent, descent and leading to set the baseline interval. The paired
Open Game captures verify the full prompt raster.

When the application still needs verification, it asks for the manual
on crossing the opened stone-room exit into level 3 or on opening a
valid save. Clicking a symbol selects it. The world stops while the
dialog is open. F1 can disable this challenge, which is enabled by
default. A correct answer verifies the application session.

DialogFadeIn (2:0746, flags at 0774) and DialogFadeOut (2:07da, flags at 07ee)
pass 0x40001 to the palette fade routines 17:0ab6/0d0e: 4 percent per Macintosh
tick, reaching the endpoint after 25 ticks (about 0.416 seconds). The port uses
these discrete brightness steps on a 60 Hz presentation loop, freezing the
world and mouse selection during the fade. The dialog fades in once and fades
out after acceptance or final failure; changing the page after an intermediate
wrong answer does not restart a fade (CopyProtectionDialog, 2:1a36-1b84).
Level 3 loads only after the accepted dialog reaches black.

After three wrong answers the port restarts level 2. This is a port policy,
not a claim to reproduce the original failure alert and exit path.

## Cavern Boundary

Import runs the original drawing routines for all 32 level-3 rooms and stores
their commands in `caverns_entry.json`. Runtime uses those commands and
Caverns.rsrc directly, without executing the Macintosh program.
The rooms are available as scenery previews; animated cavern objects and
special enemies remain future work. See [Cavern recovery](CAVERN_RECOVERY.md).
DesertFunc (CODE:18 0334-0392) queues splash cue 56 in native room 3 at X >=
0x30B, with a Rnd(20) gate while that cue is not playing. The far-right shore
stays in view past the viewport, so the native threshold is not room-local.
Other far-shore interactions remain unrecovered.

`tests/test_desert.py` covers room-entry delays, reentry, stone phases, contact,
failure, opening cues and rendering, a solution using gameplay controls, manual
answers, modal input, the F1 toggle, exit collision and loading level 3.
