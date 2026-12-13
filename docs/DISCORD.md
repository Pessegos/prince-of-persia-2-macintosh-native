# Discord Rich Presence

Open **F1 → Options → Misc → Discord Rich Presence**. Select a row with
the mouse, keyboard or controller. Escape dismisses the list without a
change. The status by Misc describes the connection when this row has focus.

| Mode | What the port sends |
| --- | --- |
| Off (default) | Nothing. Switching off clears the port's activity and closes the connection. |
| Basic | The game, its cover, elapsed session time and the two project links. |
| Detailed | Also the area, level and current activity, with a matching picture and badge. |

Discord's own activity sharing settings still apply. The desktop app can
detect running games independently. Closing Discord leaves play unaffected.
Starting it later reconnects automatically. The clock measures the session
from the start of the game process, including pauses and retries.

Detailed shows the location as the player travels, including the harbor
and the desert. It distinguishes live play from a demo, replay, gallery,
menu, pause, defeat or victory. Once the first tree scene starts the story
clock, the badge follows the eight tree stages shown in the campaign.
Point at the tree for the remaining campaign time. During a duel, pause
or other special event the event badge takes its place.

The port sends fixed text and artwork references. It never includes a
screenshot, filename, save name, player name, keyboard input or folder.
The two links lead to the latest release and the project's GitHub page.
Discord shows buttons to other viewers. They can be absent on your own
profile.

## Setting up a build

The port needs one public application ID for all players. The
[Discord guide](https://docs.discord.com/developers/discord-social-sdk/development-guides/setting-rich-presence)
covers direct Rich Presence, image URLs and the two buttons.

1. In the [Developer Portal](https://discord.com/developers/applications),
   create the application for the port. The display name comes from this
   registration. Use [the cover](discord/cover.png) for the application icon.
2. Copy the numeric **Application ID** from General Information. A local
   build can read it from `POP2_DISCORD_APP_ID`. For distribution, set
   `APPLICATION_ID` in `pop2/discord_ipc.py` to that public number as a
   string. Keep secrets and tokens out of the project. Without a valid ID
   the menu says “Discord setup needed” and no pipe is opened.
3. Before release, make sure the PNGs in [discord](discord/) are available
   at the public URLs in `pop2/presence.py`. The client uses those URLs
   directly. The images are original pixel art for the port. No imported
   game files need to be uploaded or included in the build.
4. Check Basic and Detailed with a second account viewing the profile.
   Check the icons, tree tooltip, timer and both destinations. Try a paused
   replay, close and reopen Discord, switch back to Basic, then select Off.

## Local verification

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
