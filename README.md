<p align="center">
  <img src="docs/github readme/pop2-mac-banner.png"
       alt="Prince of Persia 2 Macintosh"
       width="1200">
  </p>
<br/>
<br/>


I'm working on a native reimplementation of the Macintosh version of *Prince of Persia 2: The Shadow & the Flame*. It runs on Windows, Linux and macOS and uses the original game's graphics, animations, levels and sounds.

The gameplay is being rebuilt in Python for now, with the help of Codex. To understand how the original game works, Codex is reverse-engineering the Macintosh executable and I'm doing a ton of side-by-side playtesting, comparing both versions and fixing differences as I find them.

I'm trying to stay as close to the original as possible, while still making some changes and improvements where they make sense.

<br/>

## Download & Play

Download the build for your system under **Assets** on the [latest release page](https://github.com/Pessegos/prince-of-persia-2-macintosh-native/releases/latest). No Python installation is required.

- **Windows** — Extract the `windows-x64` ZIP and run `PoP2Mac.exe`.
- **Linux** and **[Steam Deck](docs/LINUX_MACOS_BUILDS.md#steam-deck)** — Extract the `linux-x86_64.tar.gz` archive and run `PoP2Mac`.
- **macOS 13.3 or later** — Choose the `macos-arm64` ZIP for Apple silicon or `macos-x86_64` for Intel. Unzip it, move `PoP2Mac.app` to Applications and open it. [First launch on macOS](docs/LINUX_MACOS_BUILDS.md#macos)

On first launch, select **one** disk image. You don't need to mount it.

- **Macintosh + DOS (recommended)** — [`PRINCECD.ISO` (29.3 MB)](https://drive.google.com/file/d/1U5DZwSU4iS0_TsDeK4L2lkkdLI8YZNru/view) from the **Prince of Persia CD Collection**. On [PopUW](https://popuw.com/download2.html), look for **DOS and Macintosh 1 & 2**.
- **Macintosh only** — [`pop2.hfs` (17 MB)](https://www.popot.org/get_the_games/software/pop2.hfs) from [PoPOT](https://www.popot.org/get_the_games.php?game=2_Mac).

The port normally prepares the game files just once. If an import is interrupted, reopen the game so it can restore your previous files.

<details>
<summary>DOS soundtracks and Roland MT-32 ROMs</summary>

The Macintosh soundtrack is the default. The CD Collection automatically adds **Sound Blaster** and **PC Speaker**. If you started with `pop2.hfs`, you can [add the DOS music later](#soundtracks).

For **Roland MT-32**, you'll also need the [control ROM][mt32-control] and [PCM ROM][mt32-pcm]. Click **Download raw file** on each page. For automatic setup, save both files in the folder for your system before importing the CD.

- **Windows, Linux and Steam Deck** — Create a folder called `mt32-roms` next to `PoP2Mac.exe` or `PoP2Mac`.
- **macOS** — Create the folder `~/Library/Application Support/PoP2Mac/mt32-roms`.

To switch soundtracks, go to **F1 → Options → Sound settings → Soundtrack**. If you've already imported the CD, just select **Roland MT-32** and choose your ROM folder if prompted.

</details>

The port accepts `.hfs`, `.hfv`, `.dsk`, `.img`, `.iso` and uncompressed `.dmg` files containing the original Macintosh HFS volume. A DOS-only CD won't work for the first launch.

The port doesn't include or automatically download the game files or Roland ROMs. Links to independent archives don't grant permission to redistribute their files.

[mt32-control]: https://github.com/Abdess/retrobios/blob/main/bios/Roland/mt32-roms/ctrl_mt32_2_07.rom
[mt32-pcm]: https://github.com/Abdess/retrobios/blob/main/bios/Roland/mt32-roms/pcm_mt32.rom

<br/>

## Contents

- [Download & Play](#download--play)
- [Gameplay Status](#gameplay-status)
- [Features & Improvements](#features--improvements)
  - [Game Menu (F1)](#game-menu-f1)
  - [Port & Themes](#port--themes)
  - [Save & Load](#save--load)
  - [Controls](#controls)
  - [Hall of Fame](#hall-of-fame)
  - [Cutscene Viewer](#cutscene-viewer)
  - [Screenshot Gallery (F2)](#screenshot-gallery-f2)
  - [Developer Tools (F3)](#developer-tools-f3)
  - [Ambient Effects](#ambient-effects)
  - [Lava Overhaul](#lava-overhaul)
  - [Wall Impact Animation](#wall-impact-animation)
  - [Ledge Masking](#ledge-masking)
  - [Soundtracks](#soundtracks)
  - [Improved Sound Effects](#improved-sound-effects)
  - [Potion Colors](#potion-colors)
  - [Game Artwork](#game-artwork)
  - [Stone Gates](#stone-gates)
  - [Gate Sounds](#gate-sounds)
- [Other Quality of Life Improvements](#other-quality-of-life-improvements)
- [Running from Source](#running-from-source)
- [Default Controls](#default-controls)
- [Development](#development)
- [License](#license)

<br/>

## Gameplay Status

All levels are playable from start to finish.

<br/>

# Features & Improvements

## Game Menu (F1)

The original Macintosh version uses the system menu bar for its File and Game options. In this port, I put those commands in an in-game menu you can open with **F1**.

It brings together the game commands, saves, controls, Cutscene Viewer and Hall of Fame. Settings have their own Options page, so everything in the main menu fits without scrolling.

### Original Macintosh

<p>
  <img src="docs/github readme/macintosh-file.png" alt="Original Macintosh File menu" width="350">
  <img src="docs/github readme/macintosh-game.png" alt="Original Macintosh Game menu" width="350">
</p>

<br/>

### Port & Themes

I wanted the menus to feel like part of the game itself, so I gave them different pixel art themes inspired by each area, from the palace and desert to the caverns, ruins and temple. The frames, textures and colours change depending on where you are, and the themes carry over to the other menus too.

<img src="docs/github readme/menus/menu-themes.gif" alt="The F1 menu in its palace, desert, cavern, ruins and temple themes" width="700">

<details>
<summary>Show final-level menu themes — spoilers</summary>

The menu theme changes with the room.

<img src="docs/github readme/menus/menu-themes-final.gif" alt="The F1 menu cycles through four themes from the final level." width="700">

</details>

<br/>

## Save & Load

The F1 menu includes a Save & Load system with named saves, previews, and options to rename, overwrite or delete them. Saves can be dragged to change their order (or moved with Ctrl+Up/Down), and double-clicking one loads it.

Saving follows the original game's checkpoint system. Loading a save takes you back to the beginning of the level or the last activated checkpoint, and the preview shows exactly where you'll resume.

In widescreen windows, the page makes room for a larger preview, with the save's name and details beside it.

<img src="docs/github readme/menus/save-load-preview.gif" alt="Creating and renaming a save, dragging it down the list, double-clicking to load it and returning to a palace checkpoint" width="850">

<br/>

## Controls

Keys and controller buttons can be changed through the F1 menu (or Alt+K).

Each action can have up to two keys, and controllers work both in-game and throughout the menus. I've tested it with an Xbox controller, but PlayStation controllers should work too, although I haven't tested them myself.

I tried to make the controller designs fit the game's pixel art style, taking inspiration from the palace in Level 1, with different designs depending on which controller is connected. For the keyboard, I went with a classic 90s look.<br/>
I'm pretty happy with how they turned out!

The keyboard and controller drawings respond as you use them.

### Keyboard & Controllers

<img src="docs/github readme/menus/controls.gif" alt="The Controls menu reacts to input from a keyboard, an Xbox controller, and a DualSense." width="700">

### Changing Keys and Buttons

<p>
  <img src="docs/github readme/menus/controls-remap-keys.png" alt="Changing keyboard keys" width="350">
  <img src="docs/github readme/menus/controls-remap-buttons.png" alt="Changing controller buttons" width="350">
</p>

<br/>

## Hall of Fame

Pess and Mariana both finished with 40 minutes left on the clock. In the original Macintosh Hall of Fame, that would have been a tie. The new timer puts Pess **18.96 seconds** ahead.

I kept the original rankings under **Classic** and added a timer that starts as soon as you take control of the Prince. Menus, pauses and cutscenes don't count. Press **Alt+H** to see your best times.

<p>
  <a href="docs/github%20readme/menus/hall-best.png?raw=true" title="Best times · 2040 × 1536"><img src="docs/github readme/menus/hall-best.png" alt="Pess leads with 41:40.60, followed by Mariana with 41:59.56. Both finished with 40 minutes left." width="415"></a>
  <a href="docs/github%20readme/menus/hall-progress.png?raw=true" title="Progress · 2040 × 1536"><img src="docs/github readme/menus/hall-progress.png" alt="Progress filtered to Pess, whose time improved from 56:47.66 to 41:40.60 over nine completed runs. Gold diamonds mark personal bests." width="415"></a>
</p>

If you share a computer, pick a name in **Statistics → Wins → Ranked wins** to see just that player's results. The graph above shows how Pess went from 56:47.66 to 41:40.60 over nine runs.

The death map shows where you keep dying. Click a spot for a closer look. You can even trace a fall back through several rooms to the ledge where you lost your footing.

<p>
  <a href="docs/github%20readme/menus/hall-map.png?raw=true" title="Death map · 2040 × 1536"><img src="docs/github readme/menus/hall-map.png" alt="Death map of the caverns with a spot selected in the lower left" width="415"></a>
  <a href="docs/github%20readme/menus/hall-spot.png?raw=true" title="Death details · 2040 × 1536"><img src="docs/github readme/menus/hall-spot.png" alt="A closer look at the same spot, where the Prince fell into the lava twice" width="415"></a>
</p>

### Speedrunning and ghosts

In **Speedrun**, you can race your own best time or a friend's ghost. To swap `.p2r` files, use **Export** and **Import** in **Replays**.

**Ultimate** builds a single ghost from the fastest recorded sections of different runs. Pick a name under **Local** to race one player's best segments. **Community** combines all local players with imported replays.

<p>
  <a href="docs/github%20readme/menus/hall-players.png?raw=true" title="Filter by player · 2040 × 1536"><img src="docs/github readme/menus/hall-players.png" alt="Mariana selected in a Hall with five players and 20 completed runs." width="415"></a>
  <a href="docs/github%20readme/menus/hall-personal.png?raw=true" title="Local Ultimate · 2040 × 1536"><img src="docs/github readme/menus/hall-personal.png" alt="Mariana's Ultimate Ghost, with the fastest available replay and best time for each section." width="415"></a>
</p>

Choose **Level times → Compare** to see where you gained or lost the most time. **Watch both** plays the runs together and lets you switch which Prince the camera follows.

<img src="docs/github readme/menus/hall-watch-both.gif" alt="Two recordings of the palace escape play together, with the second Prince shown as a ghost" width="700">

**Alt+G** shows or hides the timer and ghost together. The game also supports automatic splits with [LiveSplit](docs/HALL_OF_FAME.md#livesplit).

### Replays and practice

Click **▶** beside a name to watch the replay or choose **Watch highlights** for a shorter version. You can even watch or save an unfinished game under **Replays → Current run**.

Here I let go of Shift too early. I press **R** at the retry prompt to replay the fall, then **P** to take control just before the jump.

<img src="docs/github readme/menus/hall-practice.gif" alt="Replaying a missed jump in the caverns and taking control in practice to catch the ledge and climb up" width="700">

You can also practice a whole level and race your best attempt. **Alt+N** takes you back to your game, right where you left it.

### Video export

Press **E** during a replay to trim a clip of up to 30 seconds. Choose **Full + story** to export an entire playthrough as an MP4, from the opening cutscene to the closing credits.

<img src="docs/github readme/menus/hall-video.gif" alt="Trimming a rooftop jump to 3.25 seconds, previewing the jump and opening the video export settings" width="700">

[Watch this jump with the CRT Macintosh filter (MP4, 1.4 MB)](docs/github%20readme/menus/hall-rooftops.mp4?raw=true)

You can keep playing while the video exports. If you include both the Macintosh and DOS soundtracks, you can switch between them in your video player.

<br/>

## Cutscene Viewer

The Cutscene Viewer lets you revisit the story through a gallery of illustrated chapter covers. The opening chapters are available from the start, and the rest unlock as you reach them in the game. The collection is kept with each save.

New chapters reveal their covers and titles in a pixelated animation, with a brief glint across the picture. I picked the scene and crop for each cover to give every chapter its own little illustration.

Click a chapter to watch it, or browse with the keyboard or controller. Replaying a cutscene leaves your current game where it was.

Cutscenes can also be paused and resumed at any time with Esc, whether you're replaying them here or watching them during the game.

<img src="docs/github readme/menus/cutscene-reveal.gif" alt="Cutscene Viewer at the level 1 harbor: the introduction's three chapters reveal their covers and titles one after another, The Palace Escape plays and pauses, and the shelf scrolls to the later chapters, still under their veils" width="850">

<br/>

## Screenshot Gallery (F2)

The F2 menu lets you browse and manage your screenshots directly in-game, with previews, resolution and folder options. In widescreen windows, it shows four columns of thumbnails and a larger preview.

You can even delete screenshots by tossing them into the lava, Minecraft style. The picture falls into the pool and burns away as it sinks, with a fire sound to go with it.

Pressing F8 takes a clean PNG screenshot without menus or overlays, while Shift+F8 captures the screen as it appears, including menus and paused scenes. A small notification appears whenever a screenshot is saved.

<img src="docs/github readme/menus/screenshots-burn.gif" alt="Taking a screenshot with F8, browsing the widescreen Screenshot Gallery, capturing it with its menus and tossing that picture into the lava, where it burns away" width="850">

<br/>

## Developer Tools (F3)

The F3 Developer Tools menu was originally made to help me with playtesting during development, rather than as a feature for players.

But I think it turned out so well that I might include it in the final release as an optional feature, hidden behind a cheat mode like the original Macintosh one: hold down the 1, 2 and 3 keys while the game starts, and you get the message "You are worthy of the powers of Jaffar!".

### Game Map

An interactive map that allows browsing through levels and teleporting directly to individual rooms, without having to play through the entire level. In widescreen windows, the map stretches to fill the extra width, and the temple levels now show their opponents and moving scenery too.

<img src="docs/github readme/menus/developer-map.gif" alt="Developer Tools - Game Map: browsing rooms and teleporting through the caverns, the ruins and the palace, with the menus in each level's theme" width="700">

### Cutscene Viewer

The developer version of the Cutscene Viewer makes every chapter already available for testing, without changing the collection in the current game.

<br/>

## Ambient Effects

Ambient Effects are off by default. Turn them on with Alt+A or from Options in the F1 menu. The setting is saved between sessions.

### Beach (Level 2)

Waves wet the sand, sunlight glints on the water, crabs move along the shore, and gulls land on the driftwood. The Prince leaves footprints that gradually fill in.

<p align="center">
  <img src="docs/github readme/beach-ambience-shore.gif" alt="The Prince walks along the same stretch of beach twice. With Ambient Effects on, he leaves footprints in the sand." width="700">
</p><br/>

### Caverns (Levels 3-5)

Torches and lava give off a flickering glow with a little heat haze, and ash and dust float through the air. Watch the drops falling from the stalactites. They splash on the ground, turn to steam in the lava and even bounce off the Prince's turban.
<br/>
<p align="center">
  <img src="docs/github readme/cave-ambience-preview.gif" alt="Ambient Effects off and on in Level 4. Water splashes on the Prince's turban and the floor, and steams as it hits the lava." width="700">
</p><br/>

The Prince kicks up dust when he runs or lands. You can also see it rise along the bottom of doors and gates as they slam shut.
<br/>
<p align="center">
  <img src="docs/github readme/cave-ambience-action.gif" alt="The Level 4 entrance closes and the Prince runs to the left, first with Ambient Effects off and then with dust rising from the doorway and his footsteps." width="700">
</p>
<br/>

### Ruins (Levels 6-9)

The ruins have effects of their own. Under the open sky the stars twinkle, the odd shooting star streaks past, wind blows through and bats fly by in the distance.

<p align="center">
  <img src="docs/github readme/ruins-ambience-sky.gif" alt="Ambient effects off for two seconds, then on, as wind blows past the Level 7 columns, a shooting star crosses the sky and a distant bat flies by" width="700">
</p><br/>

Inside, sand trickles from cracks in the ceiling and bounces off the Prince. In some of the darker rooms, running or jumping under a sleeping bat wakes it up.
<br/>
<p align="center">
  <img src="docs/github readme/ruins-ambience-inside.gif" alt="Ambient Effects off and on. A jump in Level 7 wakes a bat and dislodges sand." width="700">
</p><br/>

In the level 9 desert, the wind blows sand across the dunes, dust devils wander about and the Prince leaves footprints behind.
<br/>
<p align="center">
  <img src="docs/github readme/ruins-ambience-desert.gif" alt="Ambient effects off and on in the Level 9 desert as the Prince runs across the sand, with a dust devil on the dunes" width="700">
</p><br/>

<br/>

## Lava Overhaul

The lava in the original Macintosh release looks pretty botched, especially around the upper edges. I've checked several playthroughs, including one reportedly recorded on real hardware, and they all have the same issue.

I honestly think something went wrong with the rendering and somehow made it into the final release. Reconstructing the lava from the original Macintosh assets produces something that looks much closer to what I believe was intended, but even then, it still looks a bit plain and out of place compared to the rest of the game.

So I decided to take it a step further and give the lava a proper overhaul, with more detailed edges and depth, taking some inspiration from the DOS version.

The animation also required some careful masking to prevent overlapping, and I fixed a brief pause in the original animation loop.

<p align="center">
<img src="docs/github readme/lava-macintosh-reconstructed-dos-port.gif" alt="Comparison of the original Macintosh lava, reconstructed Macintosh lava, DOS lava and overhauled lava" width="800">
</p>

<br/>

## Wall Impact Animation

Something that always looked a bit odd to me in the Macintosh version is how the Prince reacts when he hits a wall at the end of a running jump. In this example from Level 4, he seems to stand in mid-air for a split second before falling.

So I put together a few new animation frames using parts of the original sprites. His foot now catches on the edge of the rock and he tries to regain his balance before slipping and falling backwards.

The timing is exactly the same as in the original. He even grabs the ledge in the room below on the very same frame.

<p align="center">
  <a href="docs/github%20readme/wall-impact-macintosh-port.gif">
    <img src="docs/github readme/wall-impact-macintosh-port.gif" alt="Level 4 at normal speed, Macintosh on the left and port on the right. The Prince loses his footing after a running jump and catches the ledge below." width="850">
  </a>
</p>

<br/>

## Ledge Masking

In the Macintosh version, parts of the Prince's body can show through the stone while climbing up or lowering himself from a ledge. I improved the masking in both animations to make the movement around the ledge look more natural.

<br/>
<p align="center">
<img src="docs/github readme/ledge-masking-before-after.gif" alt="Before and after comparison of the Prince descending and climbing a ledge, with improved masking around the stone">

<img src="docs/github readme/ledge-left-fall-ruins-before-after.gif" alt="Before and after comparison of the Prince falling off a ledge to the left, with the rear leg masked by the diagonal floor edge">
</p>

*Slowed down for comparison.*

<br/>

## Soundtracks

The Macintosh soundtrack is still the default, but you can also hear the game as it sounded on a DOS PC with a Sound Blaster, a Roland MT-32 or just the PC speaker.

Go to **F1 → Options → Sound settings → Soundtrack** and select the one you want, even if it's greyed out. You can also adjust the music and game sounds separately or turn off menu sounds.

<p><img src="docs/github readme/menus/soundtracks.gif" alt="Opening Sound settings from the F1 menu, lowering the music volume and switching from Macintosh to Roland MT-32" width="700"></p>

You can switch soundtracks in the middle of a song, even during cutscenes. I added a 150 ms crossfade so one version blends smoothly into the next. Press **Alt+Shift+M** to cycle through them or **Alt+Ctrl+Shift+M** to go back.

I also worked on the music transitions throughout the game. The background music now fades smoothly into combat, victory themes, potion melodies and level transitions. I also shortened some of the awkward silences after winning a fight.

Interestingly, the Macintosh version has two additional rooftop melodies (RoofC and RoofD) that aren't in the DOS version.

FluffyQuack had already adapted both of these tracks for his own port of the DOS version. I thought it was such a neat idea that I decided to do the same here, with my own arrangements for Sound Blaster and Roland MT-32.

Here's RoofC on the first screen of Level 1, switching from Macintosh to Sound Blaster, then to Roland MT-32 and back to Macintosh. The game handles the transitions in real time.

<div align="center"><video controls width="850" src="https://github.com/user-attachments/assets/f48bb6ad-439b-47c7-a2bb-6bb37f05c7ed"></video></div>

I left PC Speaker out of this comparison because it has no music on the rooftops. It's the only option that changes the sound effects too. Even the gates beep as they open and close, and the speaker can only play one sound at a time.

<details>
<summary>How to add the DOS music and set up Roland MT-32</summary>

If you started with the **Prince of Persia CD Collection** (`PRINCECD.ISO`), **Sound Blaster** and **PC Speaker** are ready to use. Otherwise, select a greyed-out soundtrack marked **Choose DOS game...**.

- **Choose folder...** — Select your Prince of Persia 2 DOS folder or the DOSBox folder containing it.
- **Choose file...** — Select `PRINCECD.ISO`, a ZIP of the DOS game or a file in the game folder, such as `PRINCE.EXE` or `MIDISND.DAT`. You can use [`PoP2.zip` from PoPOT](https://www.popot.org/get_the_games.php?game=2) without unpacking it.

You can also use **Choose file...** to open the `PRINCE2/PRINCE1` archive on the CD. Select **All files** if you don't see it.

The **Roland MT-32** emulator is built in, but the CD doesn't include the two ROMs. If you already use DOSBox Staging or DOSBox-X, the port automatically checks their usual `mt32-roms` folders.

1. If you need the ROMs, open [`ctrl_mt32_2_07.rom`][mt32-control] and [`pcm_mt32.rom`][mt32-pcm] on RetroBIOS. Click **Download raw file** on each page and save both files in the same folder.
2. If you see **Find ROMs...** next to **Roland MT-32**, select it to search again. Choose your ROM folder if prompted. The port remembers the folder and prepares the music in the background.

</details>

<br/>

## Improved Sound Effects

The Macintosh version plays one sound effect at a time. In the port, different effects can overlap unless you're using PC Speaker.

I also adjusted how certain sounds blend together, so that louder effects don't drown out the others, and smoothed out several sound loops and abrupt cutoffs.

Listen to the pressure plate at the start of this Level 4 comparison. In the port, you can hear the full click as the gate opens. A little later, you can hear the skeletons rattling as the gate closes.

<br/>

<table>
  <tr>
    <th width="50%">Macintosh</th>
    <th width="50%">Port</th>
  </tr>
  <tr>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/9d0cd65e-20e7-4138-a1e0-38e2f7418d8d"></video></td>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/4b82128e-c92a-434c-bc1c-4cacdf9c8a3e"></video></td>
  </tr>
</table>

<br/>

## Potion Colors

Potions keep their Macintosh colors by default. Choose **DOS** under **F1 → Options → Potion colors** to give poison potions blue bubbles and healing potions red ones.

<img src="docs/github readme/potion-colors.gif" alt="Potion colors in Level 4 with Macintosh and DOS settings. Each pair shows poison on the left and a healing potion on the right." width="700">

<br/>

## Game Artwork

### Desert Artwork

In the original Macintosh version, the Room 2 artwork in Level 2 sits 20 pixels lower than Room 1, so the horizon, water and hills don't line up. This looks especially odd in the Game Map, and would also cause problems if I ever wanted to experiment with wider aspect ratios.

So I moved the artwork up and retouched the sand, rocks, water and sky gradient to make the two screens connect naturally.</br>The trees had to be cut down a bit for the greater good.

<p align="center">
  <img src="docs/github readme/desert-artwork/desert-artwork.gif" alt="Macintosh and Port comparisons of Room 1 and 2 from Level 2" height="772">
</p>
<br/>

### Cavern Artwork

Cavern artwork has been touched up across levels 3-5 to soften harsh column shadows and blend abrupt joins between walls and floors. This also includes the floor edges around column bases and dart traps, and the rectangular outlines around cavern doorways.

Here are a few examples:

<p align="center">
  <img src="docs/github readme/cavern-artwork/cavern-artwork-preview.gif" alt="Macintosh and Port comparisons of column shadows, wall and floor joins, floor edges around column bases and traps, and wall shading" width="690">
</p>

<h3 align="center">
  <a href="docs/CAVERN_ARTWORK_COMPARISONS.md">View artwork comparisons →</a>
</h3>

### Ruins Artwork

In Level 8, room 3, you could see the background through a small gap between a pressure plate and the wall beneath it. I replaced it with a subtle shadow that disappears when the Prince steps on the plate.

I also touched up a few rough edges around the pillars throughout the ruins.

<p align="center">
  <img src="docs/github readme/ruins-pressure-plate.gif" alt="Level 8, room 3. Macintosh and Port artwork with the pressure plate raised on the left and pressed on the right." width="690">
</p>

<br/>

## Stone Gates

The stone gate closing animation in the Macintosh version looks pretty rough, especially when crushing the Prince. The DOS version handles this much better, with a nice bouncing effect when the gate slams shut, so I recreated its closing animation frame by frame for the port and adjusted the timing of the original slam sound to match.

<br/>
<p align="center">
<img src="docs/github readme/stone-gate-macintosh-dos-port.gif" alt="Stone gate closing animation comparison between Macintosh, DOS and the port" >
</p>
<br/>

## Gate Sounds

I smoothed out the gate opening sound for every type. It now plays continuously and fades out gently when the gate stops.

<br/>

<table>
  <tr>
    <th width="50%">Original</th>
    <th width="50%">Corrected</th>
  </tr>
  <tr>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/c515ea65-b26d-4a24-9eb8-73df7e1dc63d"></video></td>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/59302ec2-5b36-4cfc-97b2-ac47dafdd015"></video></td>
  </tr>
  <tr>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/b9b49599-d2ff-4411-9f2a-811f425bf877"></video></td>
    <td valign="top"><video controls width="100%" src="https://github.com/user-attachments/assets/7bdcae83-9034-4c46-8428-6ba3882bb9c0"></video></td>
  </tr>
</table>

<br/>

## Other Quality of Life Improvements

- The original Macintosh copy protection can be disabled.
- Window resizing and fullscreen scaling preserve the original aspect ratio without stretching the image.
- The game automatically pauses when switching to another window and stays paused until manually resumed.
- Confirmation before starting a new game, to prevent accidental progress loss.
- Clouds keep moving during cutscene fades, like the DOS version does.
- The level 1 screen 7-8 drop landing animation is no longer interrupted, matching the DOS version.
- As the Prince boards the ship in Level 1, the guards race to the end of the dock. They stop one by one and watch him sail away.
- The game prepares nearby rooms, the next level and some cutscenes between frames to cut down on loading pauses.
- A quick tap of the attack button during a block is enough to queue a counterattack.
- In the caverns, a closing gate won't force the Prince to crouch if only his trailing foot is still underneath it.
- On the Macintosh, the skeleton can walk right through you after the short jump by the lava in Level 5, room 23. I preferred how DOS handled it, so you can now fight face to face as soon as you land.
- The Prince can now crouch and stand back up against a solid wall without bumping into it.

<br/>

## Running from Source

I recommend **Python 3.13 with Tcl/Tk**. Python 3.10–3.12 also work. The [ready-made builds](#download--play) don't require Python.

Download or clone the repository. On **Windows**, run `Launch.cmd` from the project folder. It will create a local Python environment and install the required dependencies automatically.

After setup, you can also start the game directly.

```powershell
.\.venv\Scripts\python.exe run_game.py
```

On first launch, choose one of the disk images listed under [Download & Play](#download--play).

### Linux, Steam Deck & macOS

Run `./Launch.sh` from the project folder. On macOS you can also double-click `Launch.command`. On Linux, you'll usually need the `python3`, `python3-tk` and `python3-venv` packages.

On first launch, the script builds the [MIDI renderer](https://github.com/fuzziqersoftware/resource_dasm) used to import the Macintosh music. This takes a few minutes and requires `git`, `cmake` and a C++ compiler.

The launcher automatically builds the Sound Blaster emulator with a C compiler and the Roland MT-32 emulator with a C++ compiler. If you already play from source, run `./Launch.sh` once after updating.

The ready-made builds include both emulators. You'll still need the [DOS game files](#soundtracks) for both and the two ROMs for Roland.

After setup, you can also start the game with `.venv/bin/python run_game.py`.

To build the packages yourself, see the [Linux and macOS build instructions](docs/LINUX_MACOS_BUILDS.md#building-locally) or the [GitHub Actions workflow](.github/workflows/linux-macos-build.yml).

<br/>

## Default Controls

| Key                    | Controller        | Action                                           |
| ---------------------- | ----------------- | ------------------------------------------------ |
| Left / Right           | D-pad, left stick | Run, turn or move in sword mode                  |
| Up                     | A, up             | Jump, climb or block with the sword              |
| Down                   | B, down           | Crouch, descend or sheath the sword              |
| Shift + Direction      | RB/RT + direction | Careful step or manual turn with the sword drawn |
| Shift                  | RB, RT            | Hold onto ledges                                 |
| Ctrl                   | X                 | Draw the sword or attack                         |
| Space                  | Y                 | Show the time left / skip supported cutscenes    |
| Esc                    | View              | Pause the game                                   |
| F1                     | Menu              | Game Menu                                        |
| Alt + N                |                   | New game or end practice                         |
| Alt + H                |                   | Hall of Fame                                     |
| Alt + G                |                   | Toggle the timer and ghost                       |
| Alt + P                |                   | Options                                          |
| Alt + K                |                   | Controls                                         |
| Alt + C                |                   | Cutscene Viewer                                  |
| Alt + A                |                   | Toggle Ambient Effects                           |
| Alt + T                |                   | Mute or unmute all audio                         |
| Alt + M                |                   | Toggle ambient music                             |
| Alt + Shift + M        |                   | Next available soundtrack                        |
| Alt + Ctrl + Shift + M |                   | Previous available soundtrack                    |
| Alt + Enter            |                   | Toggle fullscreen                                |
| F2                     |                   | Screenshot Gallery                               |
| F3                     |                   | Developer Tools                                  |
| F8                     |                   | Take a clean screenshot                          |
| Shift + F8             |                   | Take a screenshot including menus and overlays   |

These are the defaults. Keys and controller buttons can be changed in F1 > Controls. PlayStation and Nintendo controllers use the same positions (for example, A is Cross on PlayStation).

The F1 menu also includes the rest of the shortcuts for starting or restarting a game, saving and loading, the Hall of Fame and version info. Audio, fullscreen and the other settings are in F1 > Options.

### Replay shortcuts

| Key | Action |
| --- | --- |
| Space | Pause or resume the replay, or skip a cutscene |
| Esc | Leave the replay, or pause and resume a cutscene |
| Left / Right | Jump back or forward five seconds |
| Home / End | Jump to the start or end of the replay |
| Mouse wheel | Change rooms or move between highlights |
| Comma / Period | Step back or forward one frame |
| Page Up / Page Down | Change levels, or rooms in a single-level replay |
| C | Show or skip cutscenes |
| Alt + A | Cycle Ambient Effects between As recorded, On and Off |
| H | Open highlights |
| B | Add or remove a bookmark |
| P | Take over your own replay, rewinding before a fatal fall |
| Shift + P | Start practice paused on the exact frame, when available |
| E | Choose a clip or the full replay to export as a video |
| X | Swap perspectives in **Watch both** |
| S | Change how the two runs line up in **Watch both** |

<br/>

## Development

Most of the game code is in `pop2/`, while `tools/` contains the asset extraction and reverse-engineering utilities. I've also kept a lot of the research and technical notes in [`docs/`](docs/).

To run the tests after setting up the project:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests -t . -q
```

Some tests require the original Macintosh game files to have been imported first.

For more details, there's the [reverse-engineering index](docs/RECOVERY_INDEX.md), [enemy AI research](docs/AI_RECOVERY.md), and [Windows build instructions](docs/WINDOWS_BUILDS.md).

<br/>

## License

Newly written port code is licensed under [MIT](LICENSE). Original game content
is not covered by that license. See [third-party notices](THIRD_PARTY_NOTICES.md)
for the scope and dependency licenses.
