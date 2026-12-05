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
| 10 | Room 19 | 10/12 | None | 521 |
| 11 | Room 24 | 5/12 | 2 | 4235 |
| 12 | Room 7 | 2/12 | 1 | 4472 |
| 13 | Room 32, Flame mode 13 | 12/12 | 1 | 3431 |

Level 11 uses keyboard-driven duels against the room-23 Birdheads and the
approaching room-26 guard. The replay holds a short Left after sheathing
in room 23 and uses an early running jump to engage the Birdhead in room 26.
Each replay reaches SEQS 70 with the level exit in progress.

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
the wall impact. Macintosh shows pose 15, and Windows skips directly to
the next cautious step, pose 121. The tape then takes different
positions through rooms 8 and 14 and falls fatally in room 13 on
Windows at update 371. The actual held-key replay uses the ordinary
Windows key handlers and one advance per recorded sample. Running the
host's immediate extra advances on key callbacks loses the fight in
room 11 and cannot be used as a one-to-one update comparison.

For level 11 the separate FrameAdv replay in
[room 26's route bridge](level11-route-bridge.md) leaves from the level
entrance and asks for level 12 at update 4705 with 5/12. The routes use
different duel and alignment inputs. The complete live System 7 comparison
is in progress. Both games capture checkpoint 2 on that tape, at
Macintosh update 1150 and Windows update 1151.

A separate level-13 FrameAdv run reached the altar in human form,
successfully revived and asked for level 14 at update 3606 with 4/4 in
Flame mode. It starts with 4/4, takes the crawl past the first blade and
supplies the altar's clock admission. The Windows comparison starts with
12/12. A paired level-13 replay requires the same life and clock
conditions in both games and a live replay of the altar inputs.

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

## Reproduction

Use the [Macintosh II / System 7 setup](final-level-preparation.md#reproduction),
a clean Mini vMac DX source tree and a private copy of the game disk.
Set the observer's entry pose to the pose in the Windows recorder's
`start` record. The level request, initial capacity and deterministic
random seeds are supplied. The original LEVL placement and game controllers
run in the guest.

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
.venv/Scripts/python.exe -m tools.replay_temple_human replay 10 "$root/windows-from-mac-10" "$root/mac-route-10/palace-trace.txt" --capture 52 110
```

The complete paired comparisons and the remaining checkpoints and
foreground masks are in progress.

The room-cut regression rejects the earlier build at room 1, X 509.
Its blocked-cut control retains that position. The 182 focused tests
passed. Shared-desktop discovery exercised 4,997 cases in sequential
groups, with 13 skips. One test reported that the regenerated recovery
catalog was missing the new index entry. After regeneration its
entire 350-case group passed.
