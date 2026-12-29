# CRT Aperture, CRT Royale and custom shaders

The Windows, Linux and macOS downloads include **CRT Aperture** and
**CRT Royale** alongside the four [built-in filters](DISPLAY.md). Open
**Alt+P → Display settings → External shader**, preview a preset and press
**Enter** to apply it. **Original** remains the default. Both presets work
offline with a compatible OpenGL driver. You don't need RetroArch.

Aperture gives a fine mask. Royale adds a soft glow. Its shortcut disables
interlace detection in memory for this game's progressive picture. Choosing
that file manually keeps the preset's own settings. The game leaves the
original files unchanged. Use **Choose file...** to try another trusted
local `.slangp`. The two included presets do not supply a general collection
of shared files for other shaders.

In a replay, press **E** and choose **Export → Filter**. Both shipped
shortcuts work without first changing your screen. The video renderer
also offers custom presets still prepared after you applied them in
Display settings. It checks the entire preset tree again in its own
worker. The shortcut keeps Royale in progressive mode. A manually
chosen file retains its own settings. For a close look at the mask,
choose **Maximum** and look for **4:4:4** in **Exports**. See the
[video controls](HALL_OF_FAME.md#export-clip) for player compatibility.

## File locations and source checkouts

Extract the full download. Keep your own presets and their dependencies
together in a separate folder. On macOS, editing files inside the app
can break its signature.

| Download | Library | Preset collection |
|---|---|---|
| [Windows x64](WINDOWS_BUILDS.md) | `shaders/librashader.dll` | `shaders/shaders_slang` beside the executable |
| [Linux x86_64](LINUX_MACOS_BUILDS.md) | `_internal/vendor/librashader/librashader.so` | `shaders/shaders_slang` beside the executable |
| [macOS, Apple silicon and Intel](LINUX_MACOS_BUILDS.md) | `Contents/Frameworks/vendor/librashader/librashader.dylib` | `Contents/Resources/shaders/shaders_slang` inside `PoP2Mac.app` |

For **source play on Windows**, copy the packaged `shaders` folder beside
`run_game.py`. For **source play on Linux or macOS**, follow the
[build prerequisites](LINUX_MACOS_BUILDS.md#building-locally) and run
this once in your Python environment from the repository root.

```sh
RUSTUP_TOOLCHAIN=1.101.0 python -m tools.build_slang_unix --with-presets
```

The helper builds the native library in `vendor/librashader`, records its
SHA-256 and installs both presets in `shaders/shaders_slang`. It checks an
existing collection without overwriting it. Omit `--with-presets` to build
only the runtime. **Choose file...** still works when either shortcut
shows **Missing**. The game itself never downloads files.

To reuse a collection, set `POP2_SLANG_ROOT` to the absolute path of the
folder containing `crt`. An independent `POP2_SLANG_RUNTIME` override can
point to an absolute library path outside the collection. It must match
the build's expected digest. See the [license guide](../vendor/librashader/README.md)
for sources, credits and notices.

## Try, apply and switch filters

- **Left/Right** cycle through the four built-ins, the current external
  selection if any, and the candidate. **Up/Down** change the scale.
  **Enter** commits what is visible. **Esc** drops the pending load or
  candidate. The same controls work with the mouse.
- **Alt+Shift+F** steps through Original, Sharp, CRT Macintosh, CRT Arcade
  and up to two already accepted presets. Add **Ctrl** to step backwards.
  Apply Aperture and then Royale to compare both without compiling again.
  The shortcut saves the choice without changing the scale or pause state.
  In a preview it works like the arrows, so **Esc** still cancels. Loading
  a preset, entering text or opening a dropdown suspends the shortcut.
- The shortcut never opens an untried file. After a restart only the saved
  external choice can rejoin the four built-ins. If an effect makes a menu
  unreadable, step forward to Original (at most two taps from an external
  preset). Close any dropdown or preview with **Esc** first.
- Applying an external preset saves its progressive flag and a digest of
  all its input files. The two verified shortcuts follow the game if you
  move it. Custom and edited presets keep their file paths. The built-in choice stays
  available for recovery. Confirming a built-in in **Filter** releases both
  external workers. A changed or missing file requires a new preview.
- The startup restore cannot replace a choice being edited. **Esc** on the
  loading indication in Display cancels automatic restoration and clears the
  saved external selection.

## Troubleshooting

- If **External shader** is absent, check the library location above and
  restart the game. The built-in filters work without the library.
- If the runtime fails to load, extract a fresh copy of the full download.
  The worker checks size, SHA-256 and ABI 2 / API 5 before use. Each Linux
  and macOS package contains the digest of its own native library. On
  Windows, the [two supported binaries](../pop2/slang/abi.py) are the supplied OpenGL
  build and the original [0.12.0 optimized Windows x64 DLL](https://github.com/SnowflakePowered/librashader/releases/tag/librashader-v0.12.0)
  for existing manual setups. Only the latter needs D3DX9_43 and the
  Visual C++ runtime.
- If one preset fails, check its shared files and try another. A failed
  preview leaves the previous choice in place. If a previously saved
  preset has changed, preview and confirm it again. The built-in filters
  stay available if a preset is unsupported.
- Use hardware acceleration for play. A Mac virtual machine with only
  the Apple Software Renderer can take minutes to compile Royale. The
  game times out and keeps the previous filter in that case.
- Use only files you trust. A separate process protects the game from
  many shader failures. It still runs under your account and uses your
  graphics driver.

## Rendering and supported presets

The menu only holds text and ephemeral selection keys. Each external chain
has a disposable child process, an OpenGL context on its owning thread,
a shared image buffer and a bounded control pipe. A candidate must load and
draw its first frame before the menu can preview it. Cancellation closes the
candidate and leaves the previous chain running. Two accepted workers can
stay ready. A third process may exist during preview or disposal. Only the
visible mode renders the game. Tk releases borrowed rows immediately, with
driver shutdown and temporary file cleanup completed in the background.
Exit waits for cleanup. A lost active worker returns the picture to the
built-in filter. The built-in renderer retains its own GL context and
availability state.

On Windows and Linux the worker tries desktop OpenGL 4.6, 4.2, 4.0 and 3.3.
On macOS it requests 4.1 then 3.3. Presets that need newer GLSL features
can fail to compile on older contexts. Each chain receives the unfiltered
510 × 384 game picture. Linux and macOS present the result as a Tk image.
Windows prepares its own GL programs before the animation clock starts
and uses a bitmap during gameplay, including while restoring a preset.
For external modes the worker fills padded BGR rows and
the presenter copies them into its bitmap before reusing the buffer. This
also covers native menus that need no independent overlay. Tk retains the
initial unmapped picture and full-resolution pages. Pausing, capturing and
resizing the same frame keep the frame counter fixed.

The complete chain processes native F1 menus, including Options and Display,
and the F3 tools. Moving glints and faces are composited before curvature.
F3 can have a separate layer when the game uses integer scaling. For the
built-in modes the paused background stays available so that a change in
focus needs only the changed parts of the tools layer.

The comparison bar is a fixed reference across all filters. Each preset
processes the complete game under it. The same unfiltered strip is then
drawn on top in the photo or Windows bitmap path. Names share a baseline
so that changing a preset cannot shift, defocus or tint the controls.

F2, Save/Load, F3 map and Cutscene Viewer use the same
separation as the built-in CRTs. Controls drawn at output resolution get a
stationary pattern derived from the preset. The worker renders a neutral
field once per cached height. The game measures its rows and two- or
three-column grille, bounds the contrast and applies it in screen coordinates.
This keeps text and hit boxes aligned while cards scroll. It approximates
the screen texture only. Effects without a measurable stationary pattern
can leave those controls unchanged. The full preset still draws the game.
Already filtered backdrops and F2 photographs have zero coverage. This
includes thumbnails, the large preview and a picture under the pointer.
F2 mixes neighbouring colours when reducing thumbnails. Fractional previews
of a strong two- or three-column grille suppress the repeating colour pattern
before resampling. Exact pixel views and clean native enlargements keep
nearest-neighbour sampling. The gallery reader prepares both the native
and visible previews. Changing a selection updates the picture, its caption
and the affected list cells. These operations never rewrite stored PNGs.

**F8** saves the clean game. **Shift+F8** includes the interface and effect.
During filtered play, Shift+F8 freezes a private RGB frame and
starts PNG compression on a worker. Tk writes the completed data and only
then confirms success. A second capture, window close or launcher handoff
finishes the pending file first. The two F2 switches apply independently
to **Capture PNG**. Direct capture calls and menu captures remain synchronous.

The loader accepts a subset of Slang presets with a single quoted parent,
relative includes, PNG textures, bounded scales and up to 16 passes. It uses
a private snapshot and checks the saved digest before loading native code on
restore. Inputs must stay within the collection, the nearest `shaders_slang`
ancestor or the selected file's directory. The loader excludes feedback and
history-dependent passes (including feedback through aliases), optional
includes, source mipmaps and HDR.

## Developer checks

On Linux and macOS, `sh tools/check_slang_unix.sh` builds the library and
exercises both shortcuts and a standalone preset without game files. On
Linux this requires a display with OpenGL, such as Xvfb with Mesa. For
the hidden-window checks after import, set the paths in the same shell.

```sh
export TEST_SLANG_RUNTIME="$(python -c 'from tools.build_slang_unix import LIBRARY; print(LIBRARY)')"
export TEST_SLANG_ROOT="$PWD/shaders/shaders_slang"
POP2_SHARED_DESKTOP=1 SDL_AUDIODRIVER=dummy python -m unittest -q tests.test_shader_session tests.test_clip_planes
```

### Windows

From a fresh shell with the two `TEST_SLANG_*` paths set, use the following
checks. Omitting these paths skips tests that need real local presets or a
runtime. The session tests use imported assets and hidden Tk windows.

```powershell
$env:TEST_SLANG_RUNTIME = (Resolve-Path 'shaders/librashader.dll').Path
$env:TEST_SLANG_ROOT = (Resolve-Path 'shaders/shaders_slang').Path
$env:POP2_SHARED_DESKTOP = '1'
$env:SDL_AUDIODRIVER = 'dummy'
.venv/Scripts/python.exe -m unittest -q tests.test_shader_menu tests.test_shader_session tests.test_slang_preset tests.test_slang_worker tests.test_display_filters tests.test_display_refresh tests.test_preferences tests.test_bitmap_presenter tests.test_frame_motion
.venv/Scripts/python.exe -m unittest -q tests.test_game_menu tests.test_menu_theme tests.test_screenshot_gallery tests.test_screenshots tests.test_window_controls
.venv/Scripts/python.exe -m unittest -q tests.test_clip_filters tests.test_clip_planes tests.test_clip_integration
```

Check both shortcut presets, a missing collection and a changed file.
Test **F8** and **Shift+F8**, the F2 photographs, the F3 map and the
file chooser in a visible build. Driver compatibility, monitor changes
and the native file chooser also need testing on the target machine.
