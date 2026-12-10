# DOS music (Sound Blaster)

In **Options**, choose **Sound settings**. The **Soundtrack** row under
**Playback** selects **Macintosh** (the default) or
**Sound Blaster**, the DOS release's FM arrangement as an AdLib or Sound
Blaster card played it. Click the row or press Return to open the list,
then select a source with the mouse or with Up, Down and Return. Escape
closes the list. Until the DOS music files are imported, Sound Blaster
appears dimmed in the list. Point to it or highlight it with the arrow
keys to see which files it needs. The choice is saved with the
other preferences and applies at once. Ambient music stops and its next
song plays in the new version. A scene or story song that is already playing
finishes as it started.

## Volumes

**Options** (Alt+P) opens with **Volume** selected. Left and Right move
to the next multiple of 5%, Shift with an arrow moves 1%, and Home and End
set 0% and 100%. Click the track or drag the jewel for any percentage.

**Sound settings** opens the **Sound** page. Its **Master** slider and the
first **Volume** row in Options share the same setting. **Music** covers
ambient, story and cutscene music. **Game sounds** controls the effects.
With **Menu sounds** enabled, adjusting Music plays a short phrase from
the selected soundtrack. Releasing a Game sounds adjustment plays one
sword clash at the new level. The game stays paused during these samples.

**Mute all** (Alt+T) silences everything and preserves the chosen levels.
**Ambient music** (Alt+M) controls the ambient tracks alone. Settings are
saved as percentages and apply to the Cutscene Viewer too. At the default
100% each recording plays at its original level. The gain follows a square
law (50% is a quarter of the amplitude, or about -12 dB).

Only the music changes. The DOS release's digitised sound effects
(DIGISND.DAT, 8-bit at 11000 Hz against the Macintosh's 11025 Hz) are the
Macintosh recordings: 77 of its 85 samples have byte-identical sample data in
DigiSnd.dat and one more is the same recording, trimmed by three samples. The
other seven have no byte match there (four of them have another header type,
0x81) and were not compared further. The game's own sounds stay as they are.

No DOS file is part of this repository or of a release. The music is made
from the player's own copy of the DOS game while the game files are
imported, like the Macintosh music.

## What is needed

The DOS game's music files, from version 1.0 or 1.01:

| File | Contents |
|------|----------|
| `MIDISND.DAT` | the in-game songs |
| `NISMIDI.DAT` | the cutscene songs |
| `SNDDRVRS/MSB_PRO.DRV` (or `MSBLAST.DRV`, `MADLIB.DRV`) | Broderbund's Sound Blaster/AdLib driver |
| `SNDDRVRS/PRESET33.DEF` | the FM instrument bank for that driver |

An installed game that was set up for Sound Blaster or AdLib may hold the
same driver and bank as `MIDI.DRV` and `PRESETS.DEF`; those work too.

Three sources are recognised:

- **The Prince of Persia CD Collection image** (`PRINCECD.ISO`). It holds the
  Macintosh game and the DOS installer archive, so importing the ISO in the
  game-files window prepares both musics with no extra step.
- **A DOS game folder**, e.g. an installed copy or a DOSBox folder.
- **The CD's DOS installer archive** on its own.

For a folder or an archive, after the Macintosh game has been imported:

```powershell
.venv\Scripts\python.exe -m tools.extract_dos_audio "D:\Games\PRINCE2"
```

(`python -m tools.extract_dos_audio PATH` on Linux and macOS; `--audio`
names another imported audio folder.) The ISO works here as well.

The result is `assets/audio/dos-sb/`: one WAV per song (48 kHz, 16-bit
stereo, the same format as the Macintosh music) and a manifest. With the CD
Collection it takes about 480 MB, about the same as the Macintosh music, and
is rendered in under half a minute on eight cores. Only the chosen music is
loaded into memory.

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
   FM device, 33) are reproduced. The FM version mutes channels 1 to 9 (the
   MT-32 parts) and plays its own parts on channels 0 and 10 to 15.
2. **Tempo.** The game reads a tempo change (`FF 51`) with its two low bytes
   swapped, and only from track 0. This is in the original code and is kept,
   because it is how the DOS release sounds: some songs are shorter than
   their Macintosh versions (the rooftop song is 21.04 s against 24.51 s).
3. **Driver.** The calls reach the original `MSB_PRO.DRV` code, run in
   Unicorn's 16-bit mode with its presets and volume set up as the game does.
   Its port writes to 0x388/0x389 are recorded with their interrupt times.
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
   DOSBox. The median song is about 4 dB quieter than its Macintosh version
   (loudness of the sounding parts); the loudest peak is at -14.5 dBFS.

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

## Not done yet

- **Roland MT-32.** The same songs with the MT-32 parts need an MT-32
  emulator (Munt) and Roland's control and PCM ROMs, which cannot be shipped
  and must come from the player.
- **General MIDI** (`TANDYSND.DAT`), which version 1.1 dropped.
- Choosing a DOS folder from the game-files window; for now a folder needs
  the command above.

## Tests and builds

`tests/test_dos_audio.py` covers the archive readers, the sequencer quirks,
the driver calls, the OPL renderer, the matching and the Soundtrack row with
synthetic data. With `POP2_DOS_GAME` naming a DOS source it also checks the
real files.

Windows uses the vendored `pop2opl.dll`, a reproducible Zig build
(`python -m tools.build_opl --check`, run by CI). Linux and macOS build the
library with the system C compiler (`python -m tools.build_opl`); the
launcher and the release builds do it by themselves. Without the library the
import goes on with the Macintosh music only.
