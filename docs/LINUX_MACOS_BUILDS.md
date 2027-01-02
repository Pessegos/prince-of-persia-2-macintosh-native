# Linux, Steam Deck and macOS

The game itself is the same Python code on every system. Windows-only
behaviour (GDI fullscreen presenter, XInput names, window messages) is
already behind `sys.platform` checks and falls back to the portable Tk path.

## Launcher

The launcher opens automatically for the first import. After that, `PoP2Mac`
starts the game directly. Open `PoP2 Launcher` to see the menu every time and
return to it in the same window when you quit playing. Both programs share
the game files, settings and saves. From source, run `./Launch.sh --launcher`.

The launcher uses the desktop appearance the first time and remembers your
choice afterwards. **Use System Theme** in Settings reads it again. The two
music mixes, artwork and credits are included in the download and work before
you import a disk image.

## What differs from Windows

- **MIDI renderer.** Windows uses the vendored `vendor/smssynth/smssynth.exe`
  (resource_dasm v2026-09-03). Linux and macOS build the same upstream release,
  with phosg at the revision of that day, using `tools/build_smssynth.sh`, which
  installs `vendor/smssynth/smssynth` (ignored by git). `POP2_SMSSYNTH` or an
  `smssynth` on `PATH` are also accepted. The renderer is only used to import
  the game files. Rendered songs match the Windows renders sample for sample,
  apart from a rare ±1 rounding step in 16-bit PCM.
- **External shaders.** Each download includes a native OpenGL build of
  librashader and the same [two CRT presets](SLANG.md) as Windows. The
  Linux executable reads the presets from `shaders/` beside it. Both Mac
  builds keep them inside the signed app. For source play, see the
  [optional setup](SLANG.md#file-locations-and-source-checkouts).
- **Controllers.** pygame's Linux wheel renames its SDL2 copy, so
  `pop2.gamepad` finds the library pygame already loaded (`/proc/self/maps`)
  instead of a second system SDL.
- **Launchers.** `Launch.sh` (and `Launch.command`, a Finder double-click
  wrapper on macOS) prefer Python 3.13 to 3.10 with Tk, as `Launch.cmd` does
  on Windows through `py`; both keep `.venv` only when one of those made it.
  `bootstrap.py` uses `.venv/bin/python`, makes `.venv` again with a
  supported Python when a newer one made it and its libraries never
  installed, and builds the renderer when the game files still need
  importing. It also builds the Sound Blaster and Roland MT-32 emulators
  if missing, using the C and C++ compilers respectively. Run the launcher
  again after updating an existing checkout. See [DOS music](DOS_AUDIO.md)
  for the game files and Roland ROMs.
- **Packaged builds.** On Linux the two executables share `_internal`. On macOS
  the small Finder companion runs the game with `--launcher`. The same
  PyInstaller runtime handles background import, validation, the map cache
  and DOS music preparation on both systems.

## Building locally

The package builder also compiles a small [FFmpeg helper](CLIP_ENCODER.md).
In addition to the renderer toolchain it needs pkg-config, Perl, tar, xz and
gzip. Linux x64 also needs NASM and zstd. On macOS, install pkg-config if missing. The first build fetches
verified upstream sources. The Slang build uses Rust 1.101.0 via rustup,
Cargo and a C++ compiler. Players do not need any of these tools.

```sh
python3.12 -m venv rendered/build-venv
rendered/build-venv/bin/python -m pip install -r requirements-build.txt
sh tools/build_smssynth.sh
rustup toolchain install 1.101.0 --profile minimal
RUSTUP_TOOLCHAIN=1.101.0 rendered/build-venv/bin/python -m tools.build_slang_unix
rendered/build-venv/bin/python -m tools.build_unix --version dev
rendered/build-venv/bin/python -m tools.smoke_unix rendered/linux/PoP2Mac-dev-linux-x86_64.tar.gz
```

(`rendered/macos/PoP2Mac-dev-macos-<arch>.zip` on macOS. On Linux the smoke
test needs a display with OpenGL. Use `xvfb-run -a` with Mesa on a headless
machine.) The shader check first loads a standalone `.slangp` outside the
package and verifies every output pixel. It then renders a synthetic
picture through each bundled preset. Look for `shaders.custom` and two
distinct hashes under `shaders.rendered` in the smoke report.

The same check opens both programs with a temporary profile, verifies the
import screen, both music channels, theme switching and the background
file check. It then moves the extracted game with a portable profile and
checks that the launcher can still read and update the theme. On macOS
it verifies both app signatures again after the move.

The hosted Mac runners use Apple's software renderer. Compiling Royale
on the CPU can take many minutes. Only the offline package check allows
this extra time. It exercises both presets at native size, resizes and
checks the picture again at 511 × 385. Run the 4K stress test on a Mac
with GPU acceleration when checking hardware performance.

The `Linux and macOS builds` workflow does the same for Linux x86_64 (built on
Ubuntu 22.04, renderer built in the manylinux_2_28 image, so glibc 2.35 or
newer is needed), macOS arm64 and macOS Intel, then tests each archive outside
the checkout. Tags and pull requests that touch packaging run both platforms.
Manual runs default to both and can target just Linux or macOS with the
`platform` input. Each artifact includes the same corresponding-source ZIP under
`source/`. [Publish one copy](CLIP_ENCODER.md#release-checklist) with the
game downloads for that version.

## Steam Deck

Use the Linux build. In Desktop Mode, extract it (for example to
`~/Games/PoP2Mac`), then in Steam choose *Games > Add a Non-Steam Game to My
Library > Browse* and pick `PoP2Mac`. Keep the original disk image somewhere
easy to reach (for example `~/Downloads`) for the first-launch import, which is
easiest to do in Desktop Mode. In Gaming Mode, Steam Input presents the Deck's
controls as an Xbox-style controller, which the game already supports; if no
layout is picked, choose a gamepad template. The game's Tk window opens at the
Deck's 1280x800; Alt + Enter (or the F1 menu) toggles fullscreen.
To start at the menu every time, add `--launcher` to the launch options for
`PoP2Mac`, or add `PoP2 Launcher` to your library as a separate entry.

## macOS

Use **Option** for the game's **Alt** shortcuts, including **Option+Return**
for fullscreen and **Option+Shift+F** to cycle filters. In text fields,
Option still types special characters and **Command+V** pastes text.

The builds need macOS 13.3 (Ventura) or newer: the renderer uses C++
`std::format`, whose floating-point support arrived in that release. There
are separate Apple silicon (arm64) and Intel (x86_64) ZIPs.

Move `PoP2Mac.app` and `PoP2 Launcher.app` together into Applications
or use a dedicated folder for [portable mode](#portable-mode).
Keep them side by side and update both from the same ZIP. The launcher
looks for the game in its own folder. The game also works on its own.

Both apps are ad-hoc signed and have no Apple notarization. macOS may ask
you to approve each one separately. If you trust the download, follow
[Apple's first-open guidance](https://support.apple.com/en-us/102445).

By default, the game keeps imported files and diagnostics in
`~/Library/Application Support/PoP2Mac` and your saves and settings in
`~/Saved Games/PoP2 Macintosh Native`.

## Portable mode

Keep the game in a writable folder of its own. Before you play, create a
folder named `portable` beside `PoP2Mac` on Linux or Steam Deck, or beside
both apps on macOS. Leave the contents of the signed apps alone.
**F1 → Options** shows **Portable mode** beside **Misc**.

The game stores saves, settings, replays, Hall of Fame and statistics in
`portable`. Screenshots go there by default too. To keep your previous progress,
close the game and copy the contents of `~/Saved Games/PoP2 Macintosh Native`
into the new folder before the first launch.

Move the whole game folder together, including `assets` and `rendered` next
to `portable`. On Mac, switching to portable mode can prompt you to import
your game again. An installation managed by RecompLauncher on Mac continues
to use the game data folder it supplies.

## RecompLauncher

Every build ships the same `distribution/recomplauncher.json` beside the
program: at the top of the Linux folder, and beside `PoP2Mac.app` in the macOS
ZIP (the launcher unwraps the one `PoP2Mac/` folder around everything, as for
Windows). `start` and `prepare` list `PoP2Mac.exe`, `PoP2Mac.app` and
`PoP2Mac`; the launcher runs the first that exists, so each system finds its
own program. The player picks the disk image (the `game` input) and the
launcher runs `--prepare --game=IMAGE` before the first Play. The launcher
picks each player's file by the system and processor words in the release
names (`windows-x64`, `linux-x86_64`, `macos-arm64`, `macos-x86_64`), so keep
them; the guide does not say whether Linux prefers the native tarball to the
Windows ZIP under Proton, but both carry the same manifest.

`system` asks for glibc 2.35 (the Ubuntu 22.04 build) and macOS 13.3, the
same floors as above. The Linux build keeps writing beside the program, as on
Windows: the launcher's updates replace only the files a release ships, and
`assets/` and `rendered/` are never shipped. The macOS app, which cannot write
into itself, uses the launcher's data folder (`RECOMPLAUNCHER_DATA`,
`{data}`) when the launcher starts it, so its logs are under `{data}/rendered`.
`tools.smoke_unix` checks that the manifest is in each archive, that it starts
that archive's program, and that `--prepare` without an image exits 2.
RecompLauncher on macOS is new, so this path is not yet tried on a real Mac.

## Verified so far

- Linux (Ubuntu 24.04, X11 under Xvfb): the full test suite with imported game
  files, a complete import from the Macintosh disk image, the packaged build's
  import (including cancelling it), all 14 levels drawn, and the intro running.
- On Ubuntu under Xvfb with Openbox, quitting a fullscreen or maximized game
  returns to the same launcher window. A separate import check also covers
  cancellation while the MIDI renderer is running.
- On macOS, CI tests both Intel and Apple silicon without the original game
  files. Playing the game with an imported image still needs a hands-on check.
- Steam Deck: not yet tested on the device.
