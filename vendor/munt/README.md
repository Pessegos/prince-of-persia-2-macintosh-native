# MT-32 Emulator

`src/` is libmt32emu from [Munt](https://github.com/munt/munt) 2.8.4, tag
`munt_2_8_4`, commit `f5b968c4faf180c7e687346a4e0ad426eee5f2af`: the files
of upstream `mt32emu/src` used by the synthesizer, unmodified. Left out are
the C interface (`c_interface/`), the resamplers (`srchelper/`,
`SampleRateConverter.*`), the version tagging (`VersionTagging.*`), the
umbrella header `mt32emu.h`, the build templates and the tests. `src/config.h`
is the port's: upstream generates it from `config.h.in` with CMake.
`AUTHORS.txt`, `COPYING.txt` and `COPYING.LESSER.txt` are upstream's (the last
without its trailing blank line).

`pop2_mt32.cpp` is the port's batch interface: one call identifies a ROM
image, another renders a whole song from the MIDI bytes it receives, at the
48 kHz of the emulator's accurate analogue output. Both are distributed under
libmt32emu's licence, the GNU Lesser General Public License, version 2.1 or
later (`COPYING.LESSER.txt`).

`pop2mt32.dll` is these sources built for 64-bit Windows with Zig 0.15.1
(`python -m tools.build_mt32 --windows`, after `pip install ziglang==0.15.1`).
The build is reproducible: `python -m tools.build_mt32 --check` rebuilds it
on any system and compares the bytes. Linux and macOS build `libpop2mt32.so`
or `libpop2mt32.dylib` from the same sources with the system C++ compiler
(`python -m tools.build_mt32`, about a minute).

The emulator needs Roland's MT-32 (or CM-32L/LAPC-I) control and PCM ROMs.
They are not part of this repository or of a release, and never will be: the
player supplies their own. The library is a tool, not original game content.
It plays the user's own DOS music files through the original MPU-401 driver
while the game files are imported (pop2.dos_audio); it is not used during
play.
