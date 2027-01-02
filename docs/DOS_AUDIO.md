# DOS music (Sound Blaster, Roland MT-32 and PC Speaker)

In **Options**, choose **Sound settings**. The **Soundtrack** row under
**Playback** selects **Macintosh** (the default), **Sound Blaster**, the DOS
release's FM arrangement as an AdLib or Sound Blaster card played it,
**Roland MT-32**, the DOS release's arrangement for Roland's MT-32 sound
module, or **PC Speaker**, the DOS release on a PC without a sound card:
its songs and its sound effects as beeps of the PC's own speaker (see The
PC speaker version). Click the row or press Return to open the list,
then select a source with the mouse or with Up, Down and Return. Escape
closes the list. The choice is saved with the other preferences. During
play the current song changes arrangement with a 150 ms crossfade. While
paused, choose a version and resume to hear the last selection.

**Alt+Shift+M** changes the soundtrack anywhere in the game, menus included:
each press takes the next prepared one, in the list's order, and names it
in the status strip (**Music: Sound Blaster**); **Alt+Ctrl+Shift+M**
goes the other way. With only the Macintosh music prepared it names that.
Alt+M stays the original game's Ambient Music command.
The Sound page names the key beside its Playback heading while the
Soundtrack row is chosen and another soundtrack is prepared.

During gameplay the switch keeps the same ambient, room, combat, story
or end-of-level theme. It also works during the credits. A song queued
for the next game frame keeps its place. If either recording has less
than 150 ms left, the current one finishes and the selection applies to
the next song. A finished song's reverb cannot restart it.

The three level-exit themes use matching notes to line up the melody
across different introductions and endings. The level waits for the new
version to finish, excluding the DOS card's release and reverb. The carpet
and the flight to the tower keep their musical markers across level
changes. The three [enemy victory songs](AUDIO_RECOVERY.md#returning-to-exploration-after-an-enemy-victory)
follow their played phrases, excluding long final rests. Switching
between cards keeps the sequencer position. During the final rest the
selection applies to the next song. Other unmarked game songs use
relative progress.

On a natural arrival in level 10, the shortened horse theme finishes
alongside the first room song. The Macintosh room song fades in over one
second. The Sound Blaster and MT-32 versions take 1.25 seconds to leave
room for the later accent in the ride. Changing soundtrack during this
overlap switches both recordings at their own positions. PC Speaker has
no audible room theme here, so the ride finishes on its own. Skipping
the scene still starts the level immediately.

On PC Speaker, a silent game song keeps time and leaves the speaker free
for effects. Switch back to hear the rest of the same song. Only PC Speaker
changes the game's effects. When entering or leaving it, the old effects
fade away over 150 ms and new events use the selected sounds immediately.
An impact already heard does not play a second time.

In campaign cutscenes and the Cutscene Viewer, each press uses the same
150 ms crossfade. The label appears for two seconds without a menu sound.
**Next music** means the current song will finish in its original version
and the next one will use the selection.

Switching to PC Speaker silences speech. Switch back to Macintosh, Sound
Blaster or Roland MT-32 during a line to hear the rest of it in sync with
the scene, even if the music change has to wait. If the film is paused,
speech resumes with the picture.

The player matches progress between the same two musical markers, including
the lead-in and ending. It updates any wait for a marker or the end of the
song while leaving the picture, dialogue and independent timers in place.
For unmarked songs the player matches relative progress only if the longer
version is at most a third longer. The horse ride uses the same shortened
19-second ending in every version. A different composition, missing markers,
a silent replacement or too little time left for a fade defers the switch.

Until a DOS version is prepared, it appears dimmed in the list. Point to it
or highlight it with the arrow keys to see what it needs:

- **Choose DOS game...**: the music is made from the player's own copy of
  the DOS game (below).
- **Find ROMs...** (Roland MT-32 only) checks for the module's ROMs when
  the port already has the DOS files.
- **Needs the OPL emulator** or **Needs the MT-32 emulator**: this build
  lacks the emulator's library (see Tests and builds).

Importing the Prince of Persia CD Collection image in the game-files window
prepares every version with no extra step, the MT-32 one when its ROMs are
where the import looks for them (see What is needed).

### Adding the DOS music later

Select **Choose DOS game...** to choose how to locate your copy.

- **Choose folder...** opens the system's folder picker. Select the installed
  game folder or a DOSBox folder containing it. The game looks for
  `MIDISND.DAT` there and up to three folders below it.
- **Choose file...** accepts a ZIP of the game, the CD Collection image
  (`PRINCECD.ISO`), the CD's DOS installer archive or any file in the game's
  folder, such as `PRINCE.EXE` or `MIDISND.DAT`.
- **Back** or Escape returns to the highlighted soundtrack.

Both dialogs open beside the Macintosh game last imported. Cancelling or
choosing a location without DOS music leaves the soundtrack as it was.
For an invalid selection, the line beside **Playback** says **No DOS music
in that folder** or **No DOS music in that file**.

Otherwise every version is prepared in the background: the Sound Blaster
music, then the MT-32 music when its ROMs are found (about 15 seconds each
on eight cores), then the PC speaker's (about two seconds). When **Roland MT-32** was selected and its ROMs are
not where they are looked for, the folder dialog asks for their folder
first. Without them the port can still prepare Sound Blaster and PC Speaker.
The line says **No MT-32 ROMs there** (a folder without usable ROMs) or **No MT-32 ROMs found**
(the dialog cancelled).

While the music is prepared:

- the **Soundtrack** row shows a bar and a percentage;
- the line beside **Playback** says **Preparing DOS music...**;
- the music playing goes on, and the page can be left;
- when it is done the soundtrack changes to the version selected, and the
  line says **DOS music ready**, or **Sound Blaster music ready**,
  **Roland MT-32 music ready** or **PC Speaker music ready** when only that
  version was made.

If nothing is made, the line says **DOS music not prepared** and the reason
is written to the game's error output. When only the other version was made,
the line says why the one selected was not:

- **No Sound Blaster driver** or **No MT-32 driver**: the DOS game lacks its
  driver (see What is needed);
- **No PC speaker sounds**: the DOS game lacks `IBMSND.DAT`;
- **Sound Blaster not prepared**, **MT-32 music not prepared** or **PC
  Speaker not prepared**: its songs failed, and the reason is written to the
  game's error output.

DOS files kept by a version of the port without the PC speaker lack its
sounds: **PC Speaker** shows **Choose DOS game...** until the DOS game is
chosen once more, which also keeps `IBMSND.DAT` and `NISIBM.DAT`. A PC
speaker version prepared before its cutscenes beeped (with only
`IBMSND.DAT` kept) offers **Update...** beside it, which asks for the DOS
game the same way.

### Adding the MT-32 ROMs later

Put both your control and PCM ROMs in a folder named `mt32-roms` next
to the game's `assets` folder. On Windows this is beside `PoP2Mac.exe`.
On Linux it is beside the game executable. The macOS app normally uses
`~/Library/Application Support/PoP2Mac/mt32-roms`. In [portable mode](LINUX_MACOS_BUILDS.md#portable-mode),
put `mt32-roms` beside the two Mac apps. If RecompLauncher
supplies a separate game data folder on macOS, use that folder instead.

Select **Roland MT-32** in the soundtrack list.
**Find ROMs...** checks the same folders as the initial import, even
if you added the files while the game was running. If it cannot find a
matching pair, choose the folder containing both files when prompted.
The port prepares the music in the background. This takes about 15 seconds
on eight cores.

- the **Soundtrack** row shows a bar and a percentage;
- the line beside **Playback** says **Preparing MT-32 music...**;
- the music playing goes on, and the page can be left;
- when it is done the soundtrack changes to **Roland MT-32** and the line says
  **Roland MT-32 music ready**.

A folder with no ROMs the emulator can use leaves the soundtrack as it was and
says **No MT-32 ROMs there**. If the preparation fails, the line says
**MT-32 music not prepared** and the reason is written to the game's error
output. The game remembers a folder you choose manually for later imports.

This uses the DOS files that the import and **Choose DOS game...** keep for
it, in `assets/audio/dos-files` (about 600 KB: `MIDISND.DAT`, `NISMIDI.DAT`,
the two drivers, the FM bank and the setup song). A game imported before
those files were kept offers **Choose DOS game...** instead.

### Music an older version prepared

PC speaker revision 5 includes the opening and cutscene effects on the
first import of a hybrid CD. When the game finds revision 4 and its two
original speaker banks, it updates those effects in the background. This
preserves songs imported directly from the CD, including 25016, which
has no separate Macintosh MIDI file in the installed game. The two
revisions use identical song recordings and share the same playback
levels before and after the repair.

When a newer version of the port makes the DOS music differently (see The
port's arrangements), the music an older one prepared is prepared again
when the game starts, from the kept DOS files, the MT-32 music when its
ROMs are found. The old songs play until the new ones are ready:

- the **Soundtrack** row shows a bar and a percentage;
- the line beside **Playback** says **Updating DOS music...**, then **DOS
  music updated**; if it fails, **DOS music not updated**, and the reason is
  written to the game's error output.

Music still left from an older version shows what it needs beside the
soundtrack playing, when it is highlighted in the list:

- **Update**: prepare it again from the kept files, as at the start;
- **Update...**: the MT-32 ROMs are no longer where they were found, and the
  folder dialog asks for them; or the game was imported before the DOS files
  were kept, and the menu asks for the DOS game, as **Choose DOS
  game...** does.

## Volumes

**Options** (Alt+P) opens with **Volume** selected. Left and Right move
to the next multiple of 5%, Shift with an arrow moves 1%, and Home and End
set 0% and 100%. Click the track or drag the jewel for any percentage.

**Sound settings** opens the **Sound** page. Its **Master** slider and the
first **Volume** row in Options share the same setting. **Music** covers
ambient, story and cutscene music. **Game sounds** controls the effects.
With **Menu sounds** enabled, pressing the mouse button on either slider
starts its preview at the chosen volume. Music plays a short phrase from
the selected soundtrack and Game sounds plays a sword clash. Each new click
restarts the preview. Dragging adjusts its volume as it plays. Once the
preview ends, the slider stays silent until the next click. With the keyboard,
the sword clash plays on key release. The game stays paused during these samples.

**Mute all** (Alt+T) silences everything and preserves the chosen levels.
**Ambient music** (Alt+M) controls the ambient tracks alone. Settings are
saved as percentages and apply to the Cutscene Viewer too. At 100% the
Macintosh songs play at their original levels. Each alternate version
uses the corresponding Macintosh song as its loudness reference. The
sliders then apply the same square law to every version (50% is a quarter
of the amplitude, or about -12 dB).

### Matching song levels

The mixer applies a single gain to each arrangement when it first loads
the song. The gain stays constant from the first note to the last. A quiet
passage stays quiet and the difference between a soft theme and a loud
one follows the Macintosh score. Individual phrases can still sound
different as the instruments, timing and dynamics of each performance vary.

The level follows the song through the Music preview, seeks, live changes,
cutscenes, the viewer and credits. The balance leaves speech, effects and
silent PC Speaker songs alone. It works with existing prepared files.
The levels quoted in the rendering notes below describe the files before
this playback adjustment.

The table in `pop2/music_levels.py` covers 203 Macintosh songs. It has
202 Sound Blaster gains, 202 MT-32 gains and 70 PC Speaker gains. It applies
to the listed rendering versions. Older preparations keep their original
levels until updated. The MT-32 calibration uses the 2.07 module. Other
ROMs and the module's timing variations can give slightly different levels.
If a boost would take a sample above −1 dBFS, the mixer reduces the boost
for the entire song, leaving the shape of the peaks intact.

To recalibrate after a rendering change, prepare all four versions and
run `python -m tools.music_balance` to compare the gains. Add `--write`
to regenerate the table. Only this developer command needs FFmpeg.
It measures integrated loudness with the EBU R128 meter at 48 kHz,
duplicating the speaker's mono channel as SDL does and using the shortened
horse ending. It pads clips shorter than 400 ms in the meter only, then
checks the gain against the adjusted samples. No WAV files change.

Except with **PC Speaker**, only the music changes. The DOS release's digitised sound effects
(DIGISND.DAT, 8-bit at 11000 Hz against the Macintosh's 11025 Hz) are the
Macintosh recordings: 77 of its 85 samples have byte-identical sample data in
DigiSnd.dat and one more is the same recording, trimmed by three samples. The
other seven have no byte match there (four of them have another header type,
0x81) and were not compared further. The game's own sounds stay as they are.

No DOS file or ROM is part of this repository or of a release. The music is
made from the player's own copy of the DOS game (and for the MT-32 the
player's own ROMs) while the game files are imported, like the Macintosh
music, or later from the Sound page for the MT-32. The DOS files kept for
that stay in the player's own `assets` folder.

## What is needed

The DOS game's music files, from version 1.0 or 1.01:

| File | Contents |
|------|----------|
| `MIDISND.DAT` | the in-game songs |
| `NISMIDI.DAT` | the cutscene songs |
| `SNDDRVRS/MSB_PRO.DRV` (or `MSBLAST.DRV`, `MADLIB.DRV`) | Broderbund's Sound Blaster/AdLib driver |
| `SNDDRVRS/PRESET33.DEF` | the FM instrument bank for that driver |
| `SNDDRVRS/MMPU401.DRV` | Broderbund's MPU-401 driver (MT-32 only) |
| `SNDDRVRS/PRESET40.DEF` | the MT-32 setup song (MT-32 only) |
| `IBMSND.DAT` | the PC speaker's songs and sound effects (PC Speaker only) |
| `NISIBM.DAT` | the PC speaker's cutscene songs and sounds (PC Speaker only) |

An installed game that was set up for Sound Blaster or AdLib may hold the
same driver and bank as `MIDI.DRV` and `PRESETS.DEF`; one set up for an
MT-32 holds the MPU-401 driver and the setup song under those names. Either
works for its own version.

For the MT-32, the module's control ROM and PCM ROM as well, which only the
player can supply. libmt32emu recognises them by their contents, whatever
their names, whole or as two halves: an MT-32 (control ROM 1.04 to 2.07), or
a CM-32L or LAPC-I, which plays the same songs with a few different sounds.
The 2.0x MT-32 firmware is preferred when several are present (the games of
1993 were made for the later units, which take SysEx faster); then the
CM-32L family, then the 1.0x units.

These sources are recognised:

- **The Prince of Persia CD Collection image** (`PRINCECD.ISO`). It holds the
  Macintosh game and the DOS installer archive, so importing the ISO in the
  game-files window prepares the Sound Blaster music with no extra step,
  and the MT-32 music too when its ROMs are where the import looks for them
  (below).
- **A DOS game folder**, e.g. an installed copy or a DOSBox folder, or any
  file in it.
- **A ZIP of that folder.** A ZIP holding the CD's installer archive works
  too.
- **The CD's DOS installer archive** on its own.

The Sound page's **Choose DOS game...** takes any of them. From the command
line, after the Macintosh game has been imported:

```powershell
.venv\Scripts\python.exe -m tools.extract_dos_audio "D:\Games\PRINCE2"
```

(`python -m tools.extract_dos_audio PATH` on Linux and macOS; `--audio`
names another imported audio folder.) Add `--mt32` for the MT-32 version, or
`--mt32 FOLDER` to name the ROMs' folder, or `--speaker` for the PC speaker
version. `--all` does what **Choose DOS
game...** does: it keeps the DOS files and prepares every version, the MT-32
one with the ROMs in `--roms FOLDER` or, without it, where they are looked
for. Without a folder the ROMs are looked for in `POP2_MT32_ROMS`, in the
folder last chosen on the Sound page, in `mt32-roms` next to the game's
`assets` folder, then in the folders DOSBox Staging and DOSBox-X use
(`%LOCALAPPDATA%\DOSBox\mt32-roms`
on Windows, `~/Library/Application Support/DOSBox/mt32-roms` on macOS,
`~/.config/dosbox/mt32-roms` on Linux, and the same under `DOSBox-X` or
`dosbox-x`). The game-files window's import looks in the same places.

The result is `assets/audio/dos-sb/` (or `assets/audio/dos-mt32/`): one WAV
per song (48 kHz, 16-bit stereo, the same format as the Macintosh music) and
a manifest. With the CD Collection each takes about 500 MB, about the same
as the Macintosh music. The Sound page prepares one version at a time.
The hybrid CD importer can prepare the available versions concurrently
alongside the level scenery. Sound Blaster and MT-32 share a limited
number of worker processes. Each process runs one emulated driver at a
time because callbacks into Python for every byte contend across threads.
The longest songs start first. Workers write each WAV directly to the
staging folder and return only timing and display data. The music row
includes all selected versions until preparation ends.
The PC speaker version, `assets/audio/dos-speaker/`, is 48 kHz 16-bit mono,
about 80 MB.

Changing the soundtrack updates the list of files. A live switch reads
only the new version of the active song. The mixer loads each song and each
PC speaker sound on first use and reuses it until replaced. Cues that
use the same file, including the silent speaker songs, share that read.
The original effects stay ready for the switch back. The outgoing
song keeps its own samples while it fades. If the
replacement file disappears during a live switch, the old song plays on.
If the game asks for a file just as an update replaces the DOS folder,
it uses the Macintosh version for that play and tries DOS again next time.
Silent speaker cues stay silent.

Between game updates, a background reader gives the operating system a
chance to cache the current level's ambient WAV files. The beach has no
ambient song pool, so it can start on the first cavern's files once its
renderer is ready. Only one file is read at a time, up to 8 MiB per file.
Pausing, muting sound or ambient music, and preparing a DOS soundtrack
suspend new reads. Changing the soundtrack discards the old queue.

The reader never picks a song, decodes samples or calls the mixer. A
request always goes through the normal playback path, even if the file
was replaced or the background read has yet to finish.

## How the songs are made

The songs are rendered once, at import, so playing one costs nothing more
than the Macintosh music and starts with the same cue.

1. **Sequencer.** `pop2.dos_audio.perform` replays a song the way
   `PRINCE.EXE` 1.0/1.01 does. The timer interrupt runs 240 times a second
   and every track keeps a signed 16.16 counter, advanced by the tempo's
   ticks per interrupt, computed with the same three truncating divisions as
   the game. The game's variable-length number reader, its handling of the
   first delta, the end of track 0 ending the song, and Broderbund's
   `00 00 34` SysEx commands (mute, unmute, remap and block channels for the
   FM device, 33) are reproduced. Each song tells the FM version which
   parts to leave out, usually the MT-32's drums on channel 9; it plays its
   own parts on channels 0 and 10 to 15 and, in most songs, those on 1 to 8.
2. **Tempo.** The game reads a tempo change (`FF 51`) with its two low bytes
   swapped, and only from track 0. This is in the original code and is kept,
   because it is how the DOS release sounds: some songs are shorter than
   their Macintosh versions (the rooftop song is 21.04 s against 24.51 s).
3. **Driver.** The calls reach the original `MSB_PRO.DRV` code, run in
   Unicorn's 16-bit mode with its presets and volume set up as the game does.
   Its port writes to 0x388/0x389 are recorded, each where the card receives
   it. The driver waits after every write, in loops its function 1 sizes
   against the timer (a thirtieth of a timer period after the address, a
   sixtieth after the data): on a 386 or 486 a register reaches the chip
   every 211 µs and a note's 13 registers take 2.7 ms. The notes of one
   interrupt start one after another, and work still going when the next
   interrupt comes delays that one's. Before, all the writes of an interrupt
   reached the chip at one instant: a voice released and keyed again by the
   same interrupt was never seen released, and its new note had no attack
   (4.3% of the notes, in 69 of the 206 songs; 407 notes of the bridge
   fight's song). Parts a song doubles on two voices now start a little
   apart, as on a card, and at some pitches partly cancel. A real PC whose
   driver work outlasts two timer periods also loses ticks; here the songs
   keep their clock.
4. **Synthesis.** Nuked OPL3 (`vendor/nuked-opl3`), cycle-accurate, plays
   the writes in OPL2 mode. The song ends with the driver's own reset, then
   up to half a second of decay, trimmed below -60 dBFS and faded over 5 ms.
5. **Output.** The chip's output is not centred on zero: its half and
   quarter sine waveforms are positive only, and in some songs the offset is
   most of the signal. A card's output is AC-coupled and passes none of it,
   so the songs go through a first-order 5 Hz high-pass (30 Hz loses 0.1 dB).
   Without it, a song the game stops in the middle drops from the offset to
   silence: a click.
6. **Level.** The FM output is scaled by 0.25. That keeps the balance of
   the FM music against the digitised effects of a Sound Blaster card in
   DOSBox. The median song is about 4.5 dB quieter than its Macintosh
   version (loudness of the sounding parts); the loudest peak is at -15 dBFS.

## The MT-32 version

The songs are the same files: the FM version plays channels 0 and 10 to 15,
the MT-32 version the parts on channels 1 to 9 (the MT-32's eight parts and
its rhythm part), each by the custom SysEx commands addressed to its device
type (40 for the MT-32, `SETUP.CFG`'s type for "Roland MT-32/LAPC-1/CM-32L").

1. **Setup.** For a type of 40 or more, `PRINCE.EXE` (1:4016) starts the
   driver, sets its volume, then plays `PRESETS.DEF` (the installed copy of
   `PRESET40.DEF`) as a song through the same sequencer, and waits for its
   end (1:4105 to 1:4152); the patch-bank call the FM driver gets is not
   made. The song is 92 SysEx messages (about 20 KB) that set up the
   module's timbres and patches, and shows two messages on its display:
   "The saga continues.." and then "<<<<<<Beware!!>>>>>>". This start is the
   same before every song: it goes through the driver once, and the driver
   is put back as it left it before each song (the same bytes as a new
   driver through the whole start, checked for every song of 1.0).
2. **Driver.** `MMPU401.DRV`, run in Unicorn like the FM driver. Function 1
   resets the MPU-401 (`FF`), sets its UART mode (`3F`) and takes its
   interrupt; after that every byte written to its data port (330h) goes
   out on the MIDI cable as it is. Channel messages are sent with their MIDI
   length; `F0` sends `F0` and the message, `F7` the bytes alone. Function 4
   (the reset at a song's start and end) sends every channel All Notes Off
   and a centred pitch bend; function 5 sets every channel's volume to eight
   times the game's 0 to 15 (120 at full volume).
3. **Synthesis.** Munt's libmt32emu (`vendor/munt`) plays those bytes at the
   interrupts that sent them, and makes them take the time the cable takes
   (31250 baud), SysEx included. Each song is rendered on a module that has
   just played the setup, a second after the setup has crossed the cable,
   as when the game starts; what the module sounded before the song is not
   kept. Munt renders in floats with its accurate analogue output stage, at
   48 kHz. Like a real unit, whose timer does not always fire on time, it
   varies its pitch envelopes' timing a little at random (`TVP.cpp`, with
   the C library's `rand()`), so two preparations of a song differ slightly,
   as two plays on a real unit do.
4. **Output.** The same 5 Hz high-pass as the FM version, then a gain of
   0.35 (-9 dB): at full scale the median song is about 9 dB louder than its
   Macintosh version (loudness of the sounding parts) and a few would clip.
   With it the median song is at the Macintosh level and the loudest peak at
   -7.6 dBFS (MT-32 2.07). The song ends with the driver's reset; its notes'
   release and the module's reverb are kept for up to two seconds, trimmed
   below -60 dBFS and faded over 5 ms.
5. **Playing.** The game counts a song as ended at its manifest `duration`
   (the sequencer's last interrupt), not at the end of its file. The engine
   treats the song as finished from that point:
   - the next song, such as the rooftops' next ambient song, starts at once;
   - anything waiting for the song's end goes on (death, a level's exit
     song).

   The rest of the file dies away on a channel of its own under the next
   song, just as a module's reverb rings on after the driver's reset. A song
   stopped past its end dies away the same way. Before, the engine waited
   for the end of the file, which left up to two seconds of fading reverb
   between songs. The Macintosh songs still play to the end of their files.
   For enemy victories the next ambient song may start during a long
   final rest, with the old file finishing on the other channel.

The manifest records the control ROM used (`module`) and the setup's last
display message (`display`).

## The PC speaker version

Without a sound card the DOS game plays `IBMSND.DAT` on the PC's speaker:
one square wave, one sound at a time, songs and effects alike, and in the
cutscenes `NISIBM.DAT`. Each resource has the number of the song
(`MIDISND.DAT`, `NISMIDI.DAT`) or the digitised effect (`DIGISND.DAT`,
`NISDIGI.DAT`) it stands for.

- In the game, only 43 of the 175 Macintosh songs have a speaker song
  (deaths, potions, the carpet flight, the thrones, a few level starts):
  the ambient music is silent. 55 of the effects beep.
- In the cutscenes and the intro every song beeps but the final battle's
  (31030). Two effects come from `NISIBM.DAT`, the intro's spell (10049,
  silent in the game) and the happy ending's (10545). The carpet scene
  also reuses effect 10010 from `IBMSND.DAT`. The narrator's voice is silent.

**Format.** After the DAT's kind byte (0, or 0x80 for a sound that loops)
a word gives the timer rate (72 interrupts a second for the songs; 120 to
300 for the effects), then entries of a word and a byte: a frequency from
19 Hz up, the speaker on at that pitch for the byte's number of interrupts
(0 is 256); 0, the speaker off for that long; 1, the vibrato of the next
notes; 2, a cue point (a character, as in the MIDI songs); 3 to 18, the end
(always `12 00`).

**Recovered player** (PRINCE.EXE 1.0 load-module offsets; 1.1 has the same
code 0x108 bytes earlier). The play routine (0x14aa4) sets PIT channel 0 to
`0x1234DC // rate` (0x19110) and the interrupt routine (0x14b15) counts each
entry down (0x14b20). At zero it reads the next (0x14b7d): a note programs
channel 2 to `0x1234DC // frequency` and turns the speaker on through port
0x61 (0x14b97); a rest turns it off; a cue point and the vibrato take no
time. The first entry plays at once. Between entries the vibrato sweeps the
divisor (0x14b51) by steps worked out at the note (0x14bb0): a triangle of
4 x vibrato interrupts, a 64th of the divisor from top to bottom. A new
speaker sound stops the one before. In the real files the vibrato is
always 3.

**Rendering.** `pop2/pc_speaker.py` runs the same steps interrupt by
interrupt, follows the 8254's square wave (mode 3) edge by edge (the gate's
rise restarts the count; a new count takes over at the end of a
half-cycle), samples the speaker's level band-limited and passes it
through a 60 Hz first-order high-pass for the cone's return to rest. Each
step of the square wave goes through a 20 kHz low-pass (a Kaiser-windowed
sinc, 16 samples each side), so the harmonics past what 48 kHz holds do not
fold back as tones the speaker never made: averaging the level over each
sample left such tones about 25 to 45 dB down, and the fastest notes (up
to 66 kHz, in the noisy effects such as the intro's spell) whistled. A
looping sound starts again in the interrupt that reads its end (1.0
0x14be2, 1.1 0x14ad8), the speaker left on. The gates' movement, which the
port plays again and again, has for file one pass with no tail, as it
sounds once the sound repeats: a rest at the end starts the wave again
each pass, but the gates' rumble (10007) holds its last note over the
restart, and each pass starts at another point of the wave (never twice
the same in hundreds of passes); its file is the pass, of the first 64,
whose next pass starts most nearly as it does, so that its repeat moves
an edge by under a millisecond rather than up to half a cycle. The other
looping sounds (the throne room's song, the splash 56, cue 192) play once
with every version, so theirs is their first pass, as before. The
PC speaker played songs and effects alike loud; here the songs stand at
the Sound Blaster songs' loudness and the effects at the Macintosh
effects', so the **Music** and **Game sounds** volumes keep their balance.
The 294 resources of both files take about four seconds.

**Silent songs keep their time.** A silent song plays silence for as long
as the DOS song lasts in the sequencer, with its cue points, so scenes, the
carpet flight and a level's exit wait as they do with the other versions.
A speaker song lacking one of the Macintosh song's cue points has it where
it falls in the DOS song, in proportion between the cue points both have
(`derived_markers`). Each cutscene plays the speaker song of its own number,
even the first tree cutscene (26011), whose DOS song differs from the
Macintosh one: it is timed against the Macintosh song. A silent in-game
effect lasts nothing and stops the effect before it, as the speaker's empty
sounds do; a sound the speaker has none of (`absent`, such as the
narrator's voice) plays nothing and stops nothing.

**Effects.** The table from Macintosh cue to DOS effect
(`pc_speaker.SPEAKER_EFFECTS`) was found by sample data: the Macintosh
`DigiSnd.dat` sound 9752 + cue is byte for byte the start of the DOS one.
Cues 33, 51 and 192, compressed in DOS, were matched by their loop starts,
272 (the stone gate) by the samples' likeness (0.98), 34 by its length
(13152 samples, which a compressed DOS sound gives after its header), and
36 is the one left, 10049. The intro plays cue 36's sound (Macintosh 9788),
so its spell beeps from `NISIBM.DAT`. The cutscenes look for a sound in
`NISIBM.DAT` first, then in `IBMSND.DAT` (the carpet scene's cue 300). The
happy ending's sound is matched by its length too (63586 samples,
`pc_speaker.CUTSCENE_EFFECTS`).

**The ruins' bat.** This optional sound belongs to the port. On PC Speaker
the bat plays two three-note chirps with a longer last note in the second.
The DOS speaker model runs at 72 ticks per second with seven ticks of rest
between chirps. Audible songs and effects take priority over the bat.
Silent footsteps leave the chirps alone. The other soundtracks keep the
original whistles. All four place the sound on the bat's side of the room.
No new import is needed.

**One speaker.** In the game a song that beeps has the speaker: effects
are silent until it ends. This is the DOS game's own rule: its arbitration
of the effects (1.0 0xe504, 1.1 0xe462, the Macintosh's AddSound) lets none
through while the current song (1.0 `[0x864]`) plays, when the game has no
other sound device. Otherwise each effect takes the place of the one
before, under the same priority and mode rules: no mixing and no separate
mechanism channel. Those rules are the DOS game's own table (DS:0xd5c;
1.0 load module 0x43b8c, 1.1 0x3bb9c; mode and priority for each DOS
sound): 79 of the 82 sounds have the Macintosh's, and the speaker version
takes the other three's (`pc_speaker.DOS_PRIORITIES`): the stone gate's
slam (20) at 105 rather than 80, and cues 33 and 34 at 1 and 2 rather than
2 and 1. The cutscenes play their sounds without that
arbitration, so there a sound that beeps stops the song (the intro's
spell); the port keeps the scene's timing. The gates' movement sounds
(cues 17 and 272) are marked as looping in `IBMSND.DAT` and loop on the
speaker until another sound takes it; as with the Macintosh sounds, a
gate no longer heard for the length of its Macintosh sound is stopped.
A silent song leaves the speaker to the effects. The Sound page's sword-clash sample takes the next effect that
beeps when the clash is silent.

## Matching the Macintosh songs

The Macintosh music came from the DOS General MIDI arrangement, and each
song keeps its track name. Every Macintosh song is matched by that name;
cutscene songs share their resource numbers with `NISMIDI.DAT` and are
checked by name too. With the CD Collection, 202 of the 203 Macintosh songs
have a DOS version. The cutscene song 26011 has a different arrangement in
DOS (`treeck1` on the Macintosh, `oldtragic` in DOS) and stays the Macintosh
one.

Scenes and the carpet flight follow the songs' cue points. The DOS songs
carry their own; where a DOS song lacks one (the carpet song 115 and
cutscene song 25004), it is placed at the Macintosh point's tick through the
DOS song's tempo map, and listed under `derived_markers` in the manifest.

The MT-32 and PC speaker versions match the same songs the same way.

## The port's arrangements

A port exception: two DOS songs are replaced by the port's own DOS
arrangements of the Macintosh songs they stand for (`pop2.dos_arrangements`),
in both versions. The manifest marks them `port_arrangement`.

- **RoofC and RoofD** (cues 42 and 43, `MIDISND.DAT` 10248 and 10249). The
  Macintosh has four rooftop songs for level 1, the DOS release two: its
  roofc is the first half of roofa and the second half of roofb, its roofd
  the first half of roofb and the second half of roofa, melodies included.
  The Macintosh RoofC and RoofD have the same accompaniment halves but
  melodies of their own (programs 0 and 7). Those melodies replace the DOS
  ones on channels 1 and 2, which both versions play, written as roofa and
  roofb carry the Macintosh RoofA and RoofB melodies: each note with its
  octave above (a chord already in octaves stays as it is), as long as 0.9
  of the time to the next onset and at most 216 ticks, the velocities scaled
  to their leads' mean (86) without passing 120, and onsets within 10 ticks
  of a sixteenth on it. The other parts stay as they are.

The DOS killhead (10147, after a head is killed) is a note for note copy of
snakkill, the music when a serpent kills the prince, where the Macintosh
KillHead is a song of its own. It stays the DOS original, the user's choice
(2026-12-12): an arrangement of KillHead in snakkill's style, with a bass
reconstructed for it, was tried and left out.

The DOS tempo quirk applies to the arrangements as to the other songs. Each
version's manifest records the `rendering` it was made with
(`pop2.dos_music_preparation.RENDERINGS`): 5 for the Sound Blaster (2, the
offset removed; 3, the writes in turn; 4, the arrangements with KillHead; 5,
the DOS killhead again) and 3 for the MT-32 (2, the arrangements with
KillHead; 3, the DOS killhead again). Music with an older number is prepared
again (see Music an older version prepared).

## Not done yet

- **Tandy** (`TANDYSND.DAT`): the CD Collection's copy also has songs for
  the Tandy sound chip, with drivers for it and for the IBM PS/1; version
  1.1 has neither. General MIDI is not missing: both copies offer it
  (device 41, `PRESET41.DEF`) from the same `MIDISND.DAT`, and the
  Macintosh music came from that arrangement.

## Tests and builds

`tests/test_music_balance.py` checks the gain table, peak protection,
aliasing between songs that share a WAV, version changes, the Music
preview, live changes and viewer seeks with synthetic recordings.

`tests/test_dos_audio.py` covers the archive readers, the sequencer quirks,
the driver calls, the OPL renderer, the matching and the Soundtrack row with
synthetic data. With `POP2_DOS_GAME` naming a DOS source it also checks the
real files. `tests/test_mt32_music.py` covers the MPU-401 driver, the setup's
timing, the choice of ROMs, the third soundtrack and its row; with
`POP2_DOS_GAME` it checks the real driver's setup, and with `POP2_MT32_ROMS`
naming a ROM folder it also renders a song, and prepares one from kept files
with the worker's command line. `tests/test_dos_music_preparation.py` covers
the Sound page's preparation, including the DOS game read from a folder,
a ZIP or a file in the folder, the kept files, the worker and its progress,
the menu's entries and the window's dialogs, and the music an older version
prepared; with both variables it zips the real game and prepares a song in
both versions from it. `tests/test_dos_arrangements.py` covers the port's
arrangements with synthetic songs; with `POP2_DOS_GAME` and the imported
Macintosh audio it checks the real ones. `tests/test_pc_speaker.py` covers
the speaker player, its square wave and rendering, the preparation and the
one-voice playback with synthetic sounds; with `POP2_DOS_GAME` it renders
every real resource, and with the imported audio too it checks the effects
table against the samples.

Windows uses the vendored `pop2opl.dll`, a reproducible Zig build
(`python -m tools.build_opl --check`, run by CI). Linux and macOS build the
library with the system C compiler (`python -m tools.build_opl`); the
launcher and the release builds do it by themselves. Without the library the
import goes on with the Macintosh music only.

Windows ships `pop2mt32.dll` (`python -m tools.build_mt32 --check` verifies
it in CI). Linux and macOS release builds also include the MT-32 emulator.
When running from source on either system, `./Launch.sh` builds it once
with the C++ compiler (`CXX` or `c++`). This takes about a minute. If the
build fails, run `.venv/bin/python -m tools.build_mt32` to see the compiler
output. Without the library or the ROMs the import continues without
MT-32 music.
