# OPL Emulator

`opl3.c`, `opl3.h` and `LICENSE` are unmodified Nuked OPL3 1.8 by Nuke.YKT,
commit `765ec962e473aeb767e4cba74ffdc8f588ffbfe8`:
https://github.com/nukeykt/Nuked-OPL3

`pop2_opl.c` is the port's batch interface: one call renders a whole song
from its register writes. It is distributed under the same licence, the GNU
Lesser General Public License, version 2.1 or later (`LICENSE`).

Source SHA-256:

- `opl3.c`: `59eb873fdb6d52bc7977a0fcbb97c1bae03dd71cc88e3acddbcc01b7121bfe03`
- `opl3.h`: `a84266b8d71a4929f15f573afbe407fd24310b77757d855835dacabf68763679`

`pop2opl.dll` is these sources built for 64-bit Windows with Zig 0.15.1
(`python -m tools.build_opl --windows`, after `pip install ziglang==0.15.1`).
The build is reproducible: `python -m tools.build_opl --check` rebuilds it on
any system and compares the bytes. Linux and macOS build `libpop2opl.so` or
`libpop2opl.dylib` from the same sources with the system C compiler
(`python -m tools.build_opl`); the launcher does it once by itself.

The library is a tool, not original game content. It plays the user's own DOS
music files through the original Sound Blaster driver while the game files are
imported (pop2.dos_audio); it is not used during play.
