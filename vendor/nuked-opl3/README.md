# OPL Emulator

`opl3.c` and `opl3.h` are based on Nuked OPL3 1.8 by Nuke.YKT,
commit `765ec962e473aeb767e4cba74ffdc8f588ffbfe8`:
https://github.com/nukeykt/Nuked-OPL3

`pop2_opl.c` is the port's batch interface: one call renders a whole song
from its register writes. It is distributed under the same licence, the GNU
Lesser General Public License, version 2.1 or later (`LICENSE`).

On 2026-12-14 the port added a per-chip flag and a fast path for batches
that begin at reset and never write an upper-bank register. The nine idle
channels remain silent. Their 18 noise clock steps are still applied for
every chip sample, using two groups of nine shifts. The lower bank keeps
the original channel delay, envelopes, rhythm, mixing and resampling.
Any upper-bank write selects full OPL3 processing for the entire batch.

Upstream SHA-256 (LF line endings)

- `opl3.c`: `59eb873fdb6d52bc7977a0fcbb97c1bae03dd71cc88e3acddbcc01b7121bfe03`
- `opl3.h`: `a84266b8d71a4929f15f573afbe407fd24310b77757d855835dacabf68763679`

Port SHA-256 (LF line endings)

- `opl3.c`: `2e6e1af22f683e37d88bb082c350fd73d9ecb331c9cf8ad68851b4534abcfb02`
- `opl3.h`: `8e2863187b8a3ed34cbab787fe2cb3bd56c3ff8fcd7c5acc2667e6332ea4fafd`

`pop2opl.dll` is these sources built for 64-bit Windows with Zig 0.15.1
(`python -m tools.build_opl --windows`, after `pip install ziglang==0.15.1`).
The build is reproducible: `python -m tools.build_opl --check` rebuilds it on
any system and compares the bytes. Linux and macOS build `libpop2opl.so` or
`libpop2opl.dylib` from the same sources with the system C compiler
(`python -m tools.build_opl`); the launcher does it once by itself.

The library is a tool, not original game content. It plays the user's own DOS
music files through the original Sound Blaster driver while the game files are
imported (pop2.dos_audio); it is not used during play.
