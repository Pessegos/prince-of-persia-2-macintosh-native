# External shaders on Windows x64

The game comes with four [built-in filters](DISPLAY.md). You can also use
local Slang presets with a compatible OpenGL driver. This is optional.
The game ships without the external runtime or third-party presets and
does not download them.

## Set up the menu

1. Close the game. Create a folder named `shaders` beside `PoP2Mac.exe`
   in a Windows build with this feature, or beside `run_game.py` in a
   source checkout.
2. Get `librashader-x86_64-windows-v0.12.0-optimized.zip` from the
   [librashader 0.12.0 release](https://github.com/SnowflakePowered/librashader/releases/tag/librashader-v0.12.0).
   Copy just `librashader.dll` into `shaders`.
3. For the two CRT shortcuts, put a complete local
   [Slang collection](https://github.com/libretro/slang-shaders) in
   `shaders/shaders_slang`. Rename the extracted folder if necessary.
   Keep the shared files, textures and subfolders together. The two
   `.slangp` files alone are insufficient.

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

Open **Alt+P → Display settings → External shader**. With the DLL alone,
**Choose file...** still lets you browse for a trusted local `.slangp`.
The two shortcuts say **Missing** until the corresponding files are
present at startup. **CRT Aperture** gives a fine mask. **CRT Royale**
adds a soft glow. Its shortcut disables interlace detection in memory for
this game's progressive picture. Choosing that file manually keeps the
preset's own settings. The game leaves the original files unchanged.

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
- If the runtime fails to load, check the exact archive above. The worker
  accepts only the 15,157,760-byte DLL with SHA-256
  `1890f647c7fbe52d4cc591526db24367caca284996855c4565c6003c7e46f8cc`
  and ABI 2 / API 5. The DLL imports D3DX9_43 and the x64 Visual C++
  runtime. Microsoft provides the [DirectX End-User Runtime](https://www.microsoft.com/en-us/download/details.aspx?id=35)
  and [Visual C++ Redistributable](https://learn.microsoft.com/en-us/cpp/windows/latest-supported-vc-redist).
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
```

Check both shortcut presets, a missing collection and a changed file.
Test **F8** and **Shift+F8**, the F2 photographs, the F3 map and the
file chooser in a visible build. Driver compatibility, monitor changes
and the native file chooser also need testing on the target machine.
