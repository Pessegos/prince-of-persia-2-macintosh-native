# Discord Rich Presence

The game starts in **Detailed** on first launch or when upgrading from a
version without a Discord setting. It keeps any saved choice, including
**Off**. If the file is unreadable or the saved mode is invalid, sharing stays off.

Open **F1 → Options → Misc → Discord Rich Presence**. Select a row with
the mouse, keyboard or controller. Escape dismisses the list without a
change. The status by Misc describes the connection when this row has focus.

| Mode | What the port sends |
| --- | --- |
| Off | Nothing. Switching off clears the port's activity and closes the connection. |
| Basic | The game, the running Prince against the Macintosh sky, elapsed session time and the two project links. |
| Detailed (default) | Also the area, level and current activity, with a picture of the area and a badge when applicable. |

Discord's own activity sharing settings still apply. The desktop app can
detect running games independently. Closing Discord leaves play unaffected.
Starting it later reconnects automatically. The clock measures the session
from the start of the game process, including pauses and retries.

Detailed shows the location as the player travels, including the harbor
and the desert. Level 2 stays on the beach, with a separate picture at
the cave entrance. Each level from 3 to 8 has its own picture. Level 9
shows the columns in the ruins and the dunes in the desert on foot.
The leap from the columns goes straight to the horse picture for
*The Statue Awakens*. Replaying that chapter shows the same picture
with the Cutscene Viewer label. In the Temple, the Prince looks up at
the statue in level 10, faces two guards in level 11 and parries the
flaming sword in level 12. In level 13 he reads the inscription.
Level 14 opens with the golden horse at the top of the Tower. The other
four pictures show the Prince facing the spider, running towards the
chess queen, meeting his double among the crystals and separating from
his shadow on the stairs. Each picture follows the room, so the stairs
show the separation even before it happens. The twelve chapters use the
same stills in the campaign and the Cutscene Viewer. Screens without
dedicated artwork use the same icon as Basic.

Detailed distinguishes live play from a demo, replay, gallery, menu,
pause, defeat or victory. Exploration starts with the
area picture alone. Once the first tree scene starts the story clock,
a small tree follows the eight stages shown in the campaign. During each
reminder the tree fills the picture, with a film badge and “Watching the
tree wither”. Pausing keeps the picture and changes the badge. When play
resumes the area picture returns with the small tree. The film and tree
badges show the remaining campaign time on hover during this sequence.
Time expiry has a ninth picture, a separate message and a skull.
The Cutscene Viewer includes the first tree scene as *The Mother's Warning*.
Its replay uses the same tree picture with the chapter title and no live timer.
A duel or pause shows its own badge. When play
resumes, the badge disappears or the current tree returns. The crown marks
level completion, the happy epilogue and the Hall of Fame. Very short
transitions can pass between updates.

The port sends fixed text and artwork references. It never includes a
screenshot, filename, save name, player name, keyboard input or folder.
The two links lead to the latest release and the project's GitHub page.
Discord shows buttons to other viewers. They can be absent on your own
profile.

## Setting up a build

The port includes its public application ID. Players can change the
sharing mode in Options. The
[Discord guide](https://docs.discord.com/developers/discord-social-sdk/development-guides/setting-rich-presence)
covers direct Rich Presence, image URLs and the two buttons.

1. The [Developer Portal](https://discord.com/developers/applications)
   controls the application name and icon. Basic and the default picture
   in Detailed use the public Discord image URL for the port icon.
   When replacing that icon, update `APP_ICON_HASH` in `pop2/presence.py`
   to match the new image URL and verify it on the profile.
   To rebuild the application icon after importing the Macintosh game,
   run `python -m tools.build_discord_icon`. The output is a 1024 × 1024 PNG
   in `rendered/discord-icon.png`. It combines the port's window icon with
   the level 1 sky. Keep this export local, outside the tracked artwork.
2. To test a different application, set `POP2_DISCORD_APP_ID` to its
   numeric **Application ID** from General Information. This overrides
   `APPLICATION_ID` in `pop2/discord_ipc.py`. Keep secrets and tokens out
   of the project. An empty or invalid override stops the connection and
   the menu says “Discord setup needed” when sharing is selected.
3. Before release, register the 22 PNGs from `rendered/discord-art/selected/`
   under **Rich Presence → Art Assets** in the application. Use the lowercase
   filename stems as the keys (`palace`, `harbor`, `beach`, `entrance`,
   `caverns_lava`, `caverns_flight`, `caverns_duel`, `ruins_ledge`,
   `ruins_head`, `ruins_sword`, `ruins_columns`, `desert_dunes`, `story_horse`,
   `temple_gaze`, `temple_pair`, `temple_parry`, `temple_inscription`,
   `tower_summit`, `tower_fangs`, `tower_queen`, `tower_mirror`, `tower_shadow`).
4. Register the 14 status icons from `rendered/discord-art/status/` in
   the same place. Keep the keys `pause`, `duel`, `skull`, `crown`, `film`,
   `gallery` and `tree0` through `tree7`. These files are copies of the
   active [status illustrations](discord/).
5. Register the 19 PNGs from `rendered/discord-art/story/` with their
   filename stems. These include ten chapter pictures and nine tree pictures
   from `story_tree1` through `story_tree9`. The warning reuses `story_tree1`
   and `story_horse` is already in the level set. The three sets total 55 assets.
   Upload only missing keys.
   After a rate limit, wait and reload the list before trying again.
   This is a one-time application setup. Players do not need the PNGs.
6. Check Basic and Detailed with a second account viewing the profile.
   Check the icons, tree tooltip, timer and both destinations. Try a paused
   replay, close and reopen Discord, switch back to Basic, then select Off.

## Local verification

After a Macintosh import, `python -m tools.build_discord_art` exports
1024 × 1024 PNGs for levels 1–14, status icons and story scenes to
`rendered/discord-art/`. The square chapter crops use the viewer's still
times except for the title, where the second title fits the square, and
the warning, which uses the existing first tree picture.
The lovers and the ship sit further left to leave space for the badge.
The ship keeps its original scale by reflecting 28 pixels of sky and
sea at the right edge. Each tree scene uses its own frame at 2.5 seconds.
These choices affect only the exported Discord images.

The palace domes and the ship under sail come from the same painting in
*The Voyage*. The other views come from the playable rooms. The action
shots reproduce the rooftop jump in Macintosh demo 250 and the running
leap from the pier to the stern in the port. The ship and waves use the
animation frames from that run. The `selected/` subfolder contains the
rooftop leap as `palace.png` and the push off the pier as `harbor.png`.
For level 2, a hidden replay of `level2-windows.rle` with desert seed 26
adds the Prince waking up (`beach.png`, before input) and the marked
doorway (`entrance.png`, update 162) to the same folder.

The Caverns use three independent replays. Level 3 shows the leap over
lava, level 4 the skeleton chase and level 5 the duel on the rope bridge.
The exporter fixes the torch and plank animation phases for these captures.
The bridge picture represents all of level 5. The small crossed swords
only appear during combat.

The Ruins show the Prince hanging from a ledge in level 6, facing a
flying head in level 7 and raising the sword in level 8. The replays
use the recorded guard timing. These pictures stay in place during
exploration, combat and pauses. The badge follows the current activity.

For level 9 the exporter plays `level9-windows-responsive.rle` up to
the horse scene. A second run branches after update 788, crosses the
statue room on foot and jumps over the fallen stone in the dunes.

The exporter stages Kid pose 298 from the Macintosh resources in front
of the level 10 statue and the level 13 inscription. It recreates the
617 × 617 Photoshop crop from the room and frieze, moving the Prince
170 pixels left to clear the badge before scaling the picture for Discord.
Levels 11 and 12 use hidden replays from `tools.replay_temple_human`.
The exporter fixes the candle animation behind the guards in level 11.
The pictures stay in place when the combat badge changes.

For the Tower, the exporter replays `flame-roof-shared.rle` up to inputs
31 and 1199 for the summit and crystals. The spell scene runs on its
own clock. The chessboard run branches after input 120 and holds Right
for eight updates. The spider view recreates the standing pose and fang
animation from the optional detour. The stairs use frame 51 of
`tools.replay_final_palace_visual`, with the shadow above the fleeing figure.

The `badges/` subfolder contains unused design studies for exploration.
These local files stay outside Git.
Running the tool does not upload images or change the live presence.

`python -m unittest -q tests.test_presence tests.test_discord_ipc` uses a
private temporary named pipe on Windows or a Unix socket on Linux and
macOS. It does not publish an activity. The level and opening smoke test
needs the local game import.

The game samples on the Tk thread every 750 ms while connected or waiting.
Two matching samples suppress short visits. A background thread handles
[Discord's IPC protocol](https://docs.discord.com/developers/topics/rpc),
including heartbeats, disconnects and retries. It keeps only the latest
activity and spaces ordinary updates at least five seconds apart. A switch
to Basic or Off bypasses that delay. An acknowledgement confirms receipt
by the client. Only the live profile check can confirm the public rendering.
