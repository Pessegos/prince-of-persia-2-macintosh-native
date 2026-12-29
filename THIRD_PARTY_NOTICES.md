# Third-Party Notices

## License Scope

The [MIT license](LICENSE) applies to newly written contributions to the port:
implementation, tools, tests and documentation. Contributors license only
material they have the right to license. It does not relicense original game
content or third-party software.

## Launcher Music

The Windows launcher plays two mixes of *Ecos*. The
[music credits](pop2/launcher/music/CREDITS.txt) identify the musical
reference, instrument recordings, changes and licenses. The same credits
ship alongside both FLAC files in the Windows ZIP.

## Original Game Content

The reference for this project is the Macintosh release of Prince of Persia 2.
Original game content remains the property of its respective rights holders.
This includes:

- `assets/Prince.rsrc`, `assets/Kid.rsrc`, `assets/Guard.rsrc` and
  `assets/Rooftops.rsrc`, `assets/NIS.rsrc` and `assets/Title.rsrc`.
- `assets/enemy_profiles.json`, which contains extracted game data.
- `assets/intro.json`, which contains recovered original scene instructions.
- `assets/audio/`, including original samples, instruments, MIDI and rendered music.
- Original artwork, fonts, animation sequences, level data, and other game
  tables, including extracted data embedded in code or tests.
- Original artwork visible in the port screenshots in `docs/screenshots/`;
  these images are not covered by the port's MIT license.
- Any original executable, ROM, disk image, audio, movie or disassembly used
  during research or produced by extraction tools.

Resource names, routine addresses and recovery notes document the reference
material used in development; they do not establish ownership of that material.
No permission to redistribute original game content has been established for
this project. Its presence in a local installation does not grant that
permission, and the MIT license is not a substitute for it.

## Dependencies

Python dependencies are installed separately. Their licenses are independent
of this project's MIT license:

- [Python](https://docs.python.org/3/license.html): Python Software Foundation
  License Version 2, with additional notices for incorporated software.
- [Tcl/Tk](https://www.tcl-lang.org/software/tcltk/license.html): Tcl/Tk license.
- [Pillow](https://pillow.readthedocs.io/en/stable/about.html#license): MIT-CMU
  license; binary wheels include additional third-party notices.
- [pygame](https://www.pygame.org/docs/LGPL.html): LGPL; wheels include SDL
  and its dependency notices. Used for audio playback, not game logic.
- [mido](https://github.com/mido/mido/blob/main/LICENSE): MIT; MIDI parsing.
- [NumPy](https://numpy.org/doc/stable/license.html): BSD; binary wheels include
  notices for incorporated libraries.
- [ModernGL](https://github.com/moderngl/moderngl) and
  [glcontext](https://github.com/moderngl/glcontext) provide OpenGL display
  filters under the MIT license.
- [Unicorn](https://github.com/unicorn-engine/unicorn/blob/2.1.4/COPYING):
  GPLv2 core, BSD Python bindings. Installed separately and used only during
  extraction (the intro, and the DOS Sound Blaster driver for the optional DOS
  music), not gameplay playback.
- [Ruff](https://github.com/astral-sh/ruff/blob/main/LICENSE): MIT license;
  development tool only.

Distributions that bundle dependencies must retain their applicable license
texts and notices, including those supplied with binary packages.

## External display filters

The [OpenGL runtime and its sources](vendor/librashader/README.md) include
librashader 0.12.0 (Ronny Chan and contributors), Persy and SmartString
under the Mozilla Public License 2.0. The archive beside the DLL in this
repository contains the corresponding sources, dependency index and
notices, including the native C++ libraries and runtime exceptions.

The Windows, Linux and macOS builds fetch only the [listed source files](distribution/slang-files.json)
from [libretro/slang-shaders](https://github.com/libretro/slang-shaders/tree/16d0b66f03744185bdeb674e068f7702047942e6).
CRT Aperture by EasyMode declares GPL without a version. CRT Royale by
TroggleMonkey uses GPL 2 or later with MIT-licensed helpers. The original
notices, GPL text and editable sources are in `shaders/shaders_slang`, inside
`PoP2Mac.app/Contents/Resources` on macOS and beside the executable elsewhere.
Each download includes attribution, corresponding library sources and build
instructions in `licenses/Slang`. The Linux and macOS builds also include
the MIT notice for the Rust libc crate.

## Replay clip export

Desktop downloads run a standalone [FFmpeg](https://ffmpeg.org/) 9.1
program, copyright © 2000–2026 the FFmpeg developers, licensed under the
[GNU Lesser General Public License, version 2.1 or later](https://opensource.org/license/lgpl-2-1).
FFmpeg is a trademark of Fabrice Bellard. This build includes
[libvpx](https://www.webmproject.org/license/software/) 1.17.0 and
[Opus](https://opus-codec.org/license/) 1.6.1 under three-clause BSD licenses.
The port uses standard command-line inputs and does not link to these
libraries. Windows and macOS can supply their own H.264 and AAC encoders.
The Windows and Linux helpers use [NV Codec headers](https://github.com/FFmpeg/nv-codec-headers)
and [AMD AMF headers](https://github.com/GPUOpen-LibrariesAndSDKs/AMF).
The Windows helper includes the [Intel VPL dispatcher](https://github.com/intel/libvpl).
See the MIT notices in `licenses/FFmpeg/gpu-headers.txt`. GPU drivers stay
on the user's system.

See `licenses/FFmpeg/` in each distribution for the notices and the
corresponding-source download. Keep the matching source ZIP and build
instructions available [with the binaries](docs/CLIP_ENCODER.md#release-checklist).
The project's automatic GitHub source snapshots do not contain the
upstream archives.

## Bundled Import Tool

`vendor/smssynth/` contains the unmodified Windows MIDI renderer from
[resource_dasm](https://github.com/fuzziqersoftware/resource_dasm), with its MIT
license, and the LLVM libc++/libunwind runtime DLLs with their notices. See the
directory's README for release provenance and executable checksum. This tool
does not contain the game's sounds or instruments; it renders the user's
imported files locally during setup.

`vendor/nuked-opl3/` contains [Nuked OPL3](https://github.com/nukeykt/Nuked-OPL3),
an OPL2/OPL3 FM synthesizer emulator under the GNU Lesser General Public
License 2.1 or later, with the port's OPL2 batch optimization and interface
under the same license, their sources and a Windows DLL built from them (see
the directory's README). It renders the user's own DOS music files locally
during setup and contains none of the game's music.

`vendor/munt/` contains libmt32emu from [Munt](https://github.com/munt/munt),
a Roland MT-32 emulator, unmodified, under the GNU Lesser General Public
License 2.1 or later, with the port's small batch interface under the same
license, their sources and a Windows DLL built from them (reproducibly; see
the directory's README). It renders the user's own DOS music files locally
during setup with the user's own MT-32 ROMs; it contains no ROM and none of
the game's music.
