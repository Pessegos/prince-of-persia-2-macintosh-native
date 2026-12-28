# CRT Aperture, CRT Royale and custom shaders on Windows x64

The Windows ZIP includes **CRT Aperture** and **CRT Royale** alongside
the four [built-in filters](DISPLAY.md). Extract the entire ZIP and open
**Alt+P → Display settings → External shader**. Select a filter, preview it
and press **Enter** to apply. Original remains the default. You need a
compatible OpenGL driver. The game works offline without RetroArch, a
separate shader download or a legacy DirectX installer.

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

Keep the supplied `shaders` folder next to `PoP2Mac.exe`. The Windows
[build](WINDOWS_BUILDS.md) supplies the exact dependencies of both
shortcuts, including their shared headers and mask textures. The preset
sources, credits, library sources and supporting notices are described in
[the license guide](../vendor/librashader/README.md).

For source play, copy the packaged `shaders` folder beside `run_game.py`,
or point the environment variables below at an existing installation.
The repository includes the OpenGL DLL in `vendor/librashader`. The two
presets are fetched and verified at Windows packaging time only. The game
never downloads files. The expected layout is

```text
shaders/
  librashader.dll
  shaders_slang/
    crt/
      crt-aperture.slangp
      crt-royale.slangp
      ...
    ...
```

Without the collection, the DLL still enables the file chooser. A shortcut
shows **Missing** if its preset is absent at startup.

To reuse an existing installation, set `POP2_SLANG_ROOT` to the absolute
path of the folder containing `crt`. You can also set `POP2_SLANG_RUNTIME`
to the absolute path of the DLL. These overrides are independent. Keep the
library outside the preset collection. The game uses its own folder by
default, even if a shortcut starts it from elsewhere.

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
- Applying an external preset stores its path, progressive flag and a digest
  of the complete set of staged input files. The saved built-in choice stays
  available for recovery. Confirming a built-in in **Filter** releases both
  external workers. A changed or missing file requires a new preview.
- The startup restore cannot replace a choice being edited. **Esc** on the
  loading indication in Display cancels automatic restoration and clears the
  saved external selection.

## Troubleshooting

- If **External shader** is absent, check that the game is running on
  64-bit x86 Windows and that the DLL is in the location above. Restart
  after adding the files. Removing the DLL and restarting leaves the
  built-ins available.
- If the runtime fails to load, extract a fresh copy of the complete ZIP.
  The worker checks size, SHA-256 and ABI 2 / API 5 before use. The
  [two supported binaries](../pop2/slang/abi.py) are the supplied OpenGL
  build and the original [0.12.0 optimized Windows x64 DLL](https://github.com/SnowflakePowered/librashader/releases/tag/librashader-v0.12.0)
  for existing manual setups. Only the latter needs D3DX9_43 and the
  Visual C++ runtime.
- If one preset fails, check its shared files and try another. A failed
  preview leaves the previous choice in place. If a previously saved
  preset has changed, preview and confirm it again. The built-in filters
  stay available if a preset is unsupported.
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

The worker tries desktop OpenGL 4.6, 4.2, 4.0 and 3.3, using the GLSL version
of the context it actually acquired. The game supplies its unfiltered 510 ×
384 raster once. With a local runtime installed, the game prepares its
own GL programs before the animation clock starts. Once mapped, Windows
gameplay uses a bitmap even
during restoration. For external modes the worker fills padded BGR rows and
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

From a fresh shell with the two `TEST_SLANG_*` paths set, use the following
checks. Omitting these paths skips tests that need real local presets or a
runtime. The session tests use imported assets and hidden Tk windows.

```powershell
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
