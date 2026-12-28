# Windows portable builds

These packages are development builds. Public alphas can be released while
input handling, enemy AI and later levels are still being completed; release
notes must describe the current playable scope and known limitations.
Preparing a package does not automatically publish it. Releases should group
meaningful playable improvements, rather than follow every commit or
research-only temple module.

## Build locally

Use 64-bit Windows and Python 3.12 in a separate build environment. The source
launcher continues to support Python 3.10+, but Python 3.10.0 has a bytecode
inspection bug that breaks PyInstaller analysis. Do not patch the user's
global Python installation to work around it.

For the [replay encoder](CLIP_ENCODER.md), install MSYS2 on the build PC.
In its UCRT64 shell run

```sh
pacman -S --needed mingw-w64-ucrt-x86_64-{gcc,pkgconf,nasm,cmake,ninja} diffutils make perl tar gzip xz zstd
```

An existing MINGW64 environment with the equivalent packages also works.
Set `POP2_MSYS2` to the MSYS2 root when it is outside `C:\msys64`.
If NASM is missing in an existing MSYS2 install, the build also accepts
`nasm.exe` beside Python in the build virtual environment's `Scripts`
directory. This tool is only used to assemble the x64 encoder.
Players need neither MSYS2 nor a separate FFmpeg installation.

```powershell
py -3.12 -m venv rendered/build-venv
rendered/build-venv/Scripts/python.exe -m pip install -r requirements-build.txt
rendered/build-venv/Scripts/python.exe -m tools.prepare_windows_runtime
rendered/build-venv/Scripts/python.exe -m tools.build_windows --version dev
```

The ZIP and SHA-256 checksum are written to `rendered/windows/`. Unique build
directories preserve diagnostics and never overwrite a previously imported
installation. Build dependencies are pinned separately from source development.
`BUILD-INFO.json` records the commit, dirty status, source digest, interpreter,
packager and runtime dependency versions. A public release should use a clean,
checked commit; local dirty builds are identified as such.

The game uses Python 3.12 and PyInstaller's stock CFG-enabled, one-folder
launcher. The import/cache helpers use the unmodified official Python 3.13.17
embeddable distribution from python.org, with pinned CPython 3.13 wheels in
`requirements-import.txt`. This interpreter needs no custom import bootloader.
Preparation checks the official archive's pinned SHA-256 and the valid Python
Software Foundation Authenticode signatures on both interpreters and their
Python DLLs. The runtime manifest records every file checksum; packaging checks
them again. The executable names and signed bytes are preserved.

Packaging trims a private copy of the wheel dependencies: static linker
libraries, tests, examples, documentation and C headers are omitted. Package
metadata and license notices are retained, as are all files from the official
interpreter. The prepared runtime cache is unchanged. The distributed manifest
records the trimming policy/count and hashes of every retained file; both
signature checks and the full packaged import must still pass.

The Windows packager copies the reviewed [OpenGL-only DLL](../vendor/librashader/README.md).
It fetches a [fixed list of files](../distribution/slang-files.json) from a
pinned libretro revision into `rendered/slang`. All cache hits and staged
files must match their SHA-256 digests. Both dependency graphs are resolved
before packaging and after extraction. Local shader settings and personal
collections are ignored. The editable presets and original notices are in
`shaders/shaders_slang`. Library sources and dependency notices travel
inside the game ZIP in `licenses/Slang/`. No Rust toolchain is needed to
package or play.

The package contains `PoP2Mac.exe`, `PoP2 Launcher.exe`, `_internal`, instructions
and license notices. Both executables share the same installation. After
importing the game, use `PoP2Mac.exe` to play directly or `PoP2 Launcher.exe`
to return to the launcher when you quit the game.

The launcher plays two synchronized, lossless mixes of *Ecos* on first
launch and after import. They share a single volume control. Both mixes
and their [credits](../pop2/launcher/music/CREDITS.txt) are bundled once
in `_internal/pop2/launcher/music/`. No audio decoder download is required.

There are no custom `PoP2Mac-tools.exe`/`PoP2Mac-worker.exe`
executables. The game starts `_internal/python/python.exe` without a console;
pool children use the official signed `pythonw.exe`. `_internal/worker` contains
the ordinary application modules and a fixed portable-root marker. Isolated
mode and the runtime's `_pth` exclude the user's Python installation and
environment; pip is not shipped and no runtime download is needed to play.
The importer and cache warmup use explicit helper modes and native Windows
multiprocessing. Original game files, imported audio,
disk images, saves and user settings are excluded and the output is audited.

`recomplauncher.json` (from `distribution/`) sits beside `PoP2Mac.exe` for
[RecompLauncher](https://recomplauncher.com/sdk): the player picks a disk
image there, the launcher runs `PoP2Mac.exe --prepare --game=IMAGE` (a
windowless import into the same `assets/`, printing `progress <0-1> <text>`
lines; exit 0 ready, 1 unusable image, 2 no `--game`) and Play starts
`PoP2Mac.exe` as usual. Keep its paths in step with the saves folder and
`rendered/`; `tests.test_prepare_game` checks them. Release assets keep
`windows-x64` in their names so the launcher picks them; it installs the
latest full release and treats prereleases as betas. The Linux and macOS
builds ship the same manifest; see [LINUX_MACOS_BUILDS.md](LINUX_MACOS_BUILDS.md#recomplauncher).

Bundled support art and the MIDI renderer live under `_internal`. Imported
assets, diagnostics and the default user data live beside the executables in
`assets/` and `rendered/`. Extract the ZIP to a writable folder. Source-mode
paths and the `POP2_USER_DATA` override keep their previous behavior.

Saves, preferences and the Hall of Fame are in `Saved Games/PoP2 Macintosh
Native` unless the player creates a `portable` folder beside `PoP2Mac.exe`
(or in a source checkout). Then that folder holds them, laid out like Saved
Games, plus the screenshot settings and default screenshot folder
(`pop2.paths.user_data_dir`; `POP2_USER_DATA` still comes first). Files and
folders the player chooses inside the game folder (disk image, MT-32 ROMs,
screenshot folder) are then stored relative to it (`pop2.paths.stored`), so
the folder can change drive letter or PC. The bundle audit rejects any
`portable` folder, and `recomplauncher.json` lists it as a second save
location for backups and as the Saves button's folder when it exists.

## Verify the ZIP

```powershell
rendered/build-venv/Scripts/python.exe -m tools.smoke_windows rendered/windows/PoP2Mac-dev-windows-x64.zip --report rendered/windows-smoke.json
```

This extracts to a temporary folder containing spaces, removes Python and
dependency directories from PATH and checks the launcher, signed runtime, native libraries,
hidden Tk startup, bundled support art, multiprocessing and a native M68k
callback/stop. It also writes temporary MP4 clips and reports which encoders
worked. No imported game data is needed for those checks.
The shader probe ignores local shader overrides, loads the DLL and checks
its ABI. Where OpenGL is available it renders both effects through the
frozen worker and checks distinct output. Hosted runners without desktop
OpenGL report the unavailable context. Add `--require-shaders` for the
release check on a graphics-equipped Windows PC to require both renders.

This does not prove compatibility with every Windows machine; test the release
on another PC or clean Windows VM as well.

For a local original-image integration check, add `--image PATH_TO_IMAGE.hfs`.
That runs the actual hidden first-run UI through cancellation and full import,
validates the resulting installation, renders the intro and levels 1-14, and
checks the return to the launcher. It also warms the map cache and runs the
`--prepare --game=IMAGE` import, checks its progress lines and verifies that
the second import reused the installed files. All generated files and user
data stay inside the disposable test directory. Never upload the disk image
or the imported installation as build artifacts.

`--reference-assets PATH` optionally compares the imported JSON exports with
a local source import. `--defender` records active real-time protection before
and after the test, queries applicable path exclusions, requests a custom scan
and checks for detections belonging to this disposable bundle. An exclusion
query denied to a non-administrator is explicitly reported as unavailable,
never treated as verified. The standalone `tools.check_windows_defender` also
offers `--require-exclusions` for an elevated verification. These checks do not
alter Defender settings or add exclusions. Keep the report's limitations when
describing results; a clean scan on one PC does not guarantee every Defender
version or cloud heuristic will accept a future build.

This packaging replaces the custom import bootloaders used in the first two
alphas after the [first-run Defender report](https://github.com/Pessegos/prince-of-persia-2-macintosh-native/issues/4).
The detection was reported during asset generation rather than ordinary play.
The signed runtime removes that custom-bootloader execution path; it is a
mitigation with functional/scan evidence, not a universal antivirus guarantee.

Do not enable `faulthandler` in the packaged entry. Unicorn 2.1.4 uses Windows
vectored exception handling for demand paging; Python's fault handler can
intercept those handled exceptions and disrupt initialization during import.
The compatibility issues are documented by
[PyInstaller](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html)
and [Unicorn](https://github.com/unicorn-engine/unicorn/issues/2264).
Normal Python exceptions still go to the application/import logs.

## GitHub builds and releases

Keep the [queued notes for the next release](NEXT_RELEASE.md) with the current
game update when preparing its release notes.

The **Windows portable build** workflow runs manually from Actions, or for a
`v*` tag. It builds and checks a ZIP without original game files, then uploads
the ZIP, checksum, encoder source ZIP and smoke report as an Actions artifact. It does not run for
every ordinary commit and does not publish a release or request write access.

When a milestone is ready:

1. Test the exact clean commit, including the packaged first-run import locally.
2. Create the version tag and let the workflow build/check that commit.
3. Download the artifact and playtest that ZIP. Actions' outer artifact ZIP
   contains the actual portable ZIP, its checksum and a `source/` folder.
4. Create a draft GitHub prerelease and attach the portable ZIP. Also attach
   **one** [matching FFmpeg source ZIP](CLIP_ENCODER.md#release-checklist)
   from `source/` alongside the game packages. Write notes
   describing playable changes and known limitations. GitHub shows each
   asset's SHA-256 digest, so the `.sha256` file is not attached (from v0.5);
   use it to check that the downloaded ZIP is the build that was tested.
5. Publish after review. Keep prior releases available and use a new version
   for a hotfix, rather than silently replacing an existing release's ZIP.

Full source code remains available normally. No reply to an issue, version tag
or public release is created merely by running the build workflow.
