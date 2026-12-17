# F3 Level Map

F3 opens a compact, tabless Developer Tools panel with Open map, Cutscene Viewer,
side-by-side Peaceful and God mode checkboxes, and Resume. No level selectors or room dropdowns occupy this
entry panel. Open map enters a separate full-viewport workspace. Cutscene Viewer
opens the chapter viewer in its Dev Tools mode, where every chapter is unlocked.
During attract playback only Cutscene Viewer and Resume are offered.
These are host development tools, not recovered Macintosh features.

The panel also shows [elapsed play time](HALL_OF_FAME.md)
for the run and this level, plus total deaths and restarts. Opening the
map is neutral. Jumping with it or enabling either cheat marks the run as
assisted. After a victory, F3 during attract playback shows the last finish.

## Playtest Cheats

God mode is independent of Peaceful mode: opponents keep their AI and sword
contacts retain normal nonfatal hit reactions, but the Prince loses no life.
Projectiles, falling slabs, wall spikes, lava and landing impacts cannot kill
him. Closing gates eject instead of crushing. A bottomless fall (including
water/sand failure) returns to the current room's safe F3 entry with the same
life, rather than leaving an unplayable actor outside the world.

While God mode is enabled, an unmodified K press during unpaused gameplay kills
opponents currently in the displayed room. Dormant skeletons are disabled too;
collapsed skeletons cannot reawaken until the level/world resets. Other rooms,
future generated opponents and the Prince are untouched. Key repeat, menus,
cutscenes and Ctrl/Alt chords cannot trigger the command.

God mode also enables `+` and `-` to add or remove one minute from the story
countdown after it has started, up to 300 minutes. `Alt+Shift+T` adds one health
point: it heals the Prince up to the current capacity, then increases the
capacity by one when it is full, up to 12. These commands work during unpaused
gameplay; the minute keys
repeat while held. They are ignored before the level-four clock starts. `Alt+T`
remains the sound toggle.

An added heart is removed by `Alt+R` when restarting at the level opening.
Reaching a checkpoint records the current capacity, so those hearts remain on
retries from that checkpoint; hearts added after it are lost when retrying there.

Both toggles last for the session, including restarts, loads and level changes;
they are not written into saves or settings. God mode neither heals an injured
Prince nor revives an already-dead one; `Alt+Shift+T` is the separate health
cheat. F3 remains directly available for development; no startup 1+2+3
cheat-unlock gate is implemented here.

## Source And State

`pop2/development_map.py` follows the actual LEVL room links. Each room covers
510 by 360 physical pixels: three 120-pixel rows, without HUD or viewport
overdraw. Shared rounded edges keep neighboring thumbnails stitched and their
hit regions consistent. The level-three map includes all 32 rooms. Levels 1
and 2 retain their existing supported teleport destinations and route labels.
The Screen/Room wording is a host convention, not an original visible menu:
level-one screen numbers follow the supported route, level two has hand-labelled
destinations, and level-three Room N uses the original zero-based LEVL room ID + 1.

Maps are regenerated from current `LevelRenderer` scenery, not loaded from an
old `level3-clean-map.png`. Private cavern/harbor/desert states supply stationary
torches, lava, flasks and the closed desert stone door with six settled, raised
puzzle stones. The desert preview uses a fixed symbol and marked stone without
calling the randomized live-room initializer. Separate original desert room
pictures retain their native horizon/perspective seams. Retained scenery uses
the same deterministic route as the clean map exporter. Setup preserves the global RNG; no live actor,
gate, potion, animation clock or room buffer is borrowed or advanced.

The temple shows its candles, flasks and the altar's sacred flame in their
resting states. Original opponent records and artwork are included at their
initial positions and poses, including birdheads and the resting flaming sword.
Skeletons remain bones, including inert decorative piles; they are
not awakened for the map. Actor-aware masks and cavern foreground redraws use
the current room implementation, including overlap fixes. No AI ticks run.

## Interaction And Presentation

The map workspace removes the tools heading, tabs and floating panel frame,
and covers the full 510x384 viewport including the health/status strip. The
compact tools hub remains centered over the playfield, excluding that strip.
Its top bar contains a back arrow, a single level selector, and previous/next
level arrows with pointer tooltips. Back returns to the compact tools without
teleporting or resuming; the selected destination is retained. The map's lower
command strip contains Return to [room], Go and Resume. Peaceful mode remains
only in the tools hub. Return is disabled until a room has been recorded for
the selected level. Restart Level (including the death restart) records the
room before resetting; opening F3 while dead also records the death room. Each
level retains its own last room for this session. Return uses the ordinary
safe-entry teleport, not a save-state restore, and preserves the prior pause.

The actual current room has a cyan outline, shown only for the live level.
Persistent mint Start and coral End borders and badges identify the native
entry and every usable exit, independently of hover/current-room selection.
These secondary references use 62% text opacity, 85/255 border opacity and
130/255 dark-label background opacity, without label outlines. Current, hover
and keyboard-selection borders take priority over landmark borders.
Hover labels include Start/End where applicable. Level 3 marks Room 1 as Start
and Rooms 13 and 30 as End; the kind-17 entrance door is excluded, matching
the native exit handler. Level 1 ends at the ship (Room 10). Level 2 shows
no Start or End markers: its three open-shore rooms read as one picture
(user decision, 2026-11-15); it still ends through the stone chamber's door.
Levels 1 and 2 label their rooms Room 1, Room 2, ... in route order (level 1's
hidden room is Room 11), like the later levels' Room labels; their numbers are
not native room IDs.
Level 13 marks only Room 32 as End. Room 28 remains selectable.
Keyboard destination selection is white only after arrow-key navigation; opening
the map, changing levels or moving the mouse clears that pending marker. It does
not move the current-room marker to a different room/level. Hovering brightens only the room
under the pointer and shows a gold outline and transient room label. Blank
map space is not selectable; leaving the map clears the hover. Clicking a room
uses the existing safe F3 entry path and restores the prior pause state.

With map focus, arrows select spatially rather than by numeric room order;
Enter activates the destination. Tab moves only between visible controls.
Escape closes the level dropdown first, then returns from the map to tools,
then closes F3 on a new press. Held Enter cannot skip Open map and teleport;
held Escape cannot dismiss both pages. Playback also returns to tools on Back
or Escape, retaining the selected part; a further Escape closes F3.

The native menu buffer retains the pixel-art font. At presentation time,
the map is composed directly at the actual fitted window resolution from
the original 510x360 room images, rather than enlarging the tiny native menu
thumbnail. Room hit regions stay in native viewport coordinates. Hover
outlines/tooltips scale with the map. The rooms themselves (not the
overview picture's fixed margins) are uniformly fitted and centred inside the
workspace, preserving room aspect ratios and inverse pointer mapping.

A window wider than 4:3 (for example 1920x1080) gets a map page as wide as
itself: one unit stays as wide as it is tall, so the page has more units
across (682 at 16:9) instead of being stretched. It keeps the classic
arrangement: the back arrow and Return at the left, the level selector and its
arrows centred, Go and Resume at the right edge, every control at its own size,
and the map area between the toolbar and the footer as wide as the page. The
map grows into that width (at 1920x1080 the level 3 map went from 1376 to
1856 pixels across); an ultrawide window is limited by the map's height
instead. The compact tools hub stays the classic centred panel, and the
level map closes back to it fitted as before. 4:3 and taller windows keep
the classic 510-unit page. The level popup and toolbar tooltips are restored above the detailed
map without changing the rest of the presented frame.

Map creation in the game waits for Open map, not F3 itself, with no
bundled image-file dependency. A disposable local archive in
`assets/.developer-cache/level-N.zip` retains the lossless RGB room sources and
overview between launches. A content fingerprint of imported resources/programs
and Python rendering code rejects stale artwork after updates. Invalid or
missing archives rebuild normally; write failures do not prevent use of the map.
Only the first build after import or a relevant update needs full rendering;
the low-priority process started at launch rebuilds stale maps of levels 1-9,
after the Cutscene Viewer's covers (`warm_preview_caches`).
Native room frames and the compact overview are reused. A bounded two-size
memory cache retains both the native menu image and the HD
map, avoiding eviction/reconstruction as the two presentations alternate.

Pointer changes redraw the developer overlay over the frozen clean game image,
without rendering scenery, actors or animation layers again. At unchanged
display size the existing Tk photo is retained; only its changed pixel region
is uploaded, including removal of the previous highlight/label. Resize rebuilds
the presentation, while closing F3 releases the retained display frame. There
is no loss of map resolution or change to gameplay timing. A local profiled
32-room sweep at a fitted 1912x1440 display dropped from approximately 133 ms to
22 ms per changed hover; this is a host measurement, not a cross-PC guarantee.
F8 still captures the clean game, not the developer overlay.

## Export And Verification

`python -m tools.render_cavern_map` regenerates `rendered/level3-clean-map.png`
at 5610x2160, without labels or actors. `--enemies` writes the separate
`rendered/level3-map-with-enemies.png`, preserving the clean version.
`--output` and `--labels` remain available.

`tests/test_development_map.py` covers topology, all selectable rooms, spatial
keys, nested page/back/Escape navigation, key-repeat protection, uniform fit,
hover/click/gaps, popup/tooltip priority, lazy caching, RNG and live-world
isolation, all native entry/exit landmarks, persistent native/HD badges and
cached marker metadata, settled desert puzzle scenery, original bone poses,
actor-only pixel differences, native-source high-resolution presentation,
alternating native/HD cache reuse, tabless
tools/playback navigation and actual safe F3 teleport. Real Tk photo tests at
four viewport sizes compare partial hover updates byte-for-byte against full
redraws, including tooltips, blank-space/leave cleanup and unchanged live state.
Existing menu, cavern map/export, screenshot and attract tests remain part of
verification.
