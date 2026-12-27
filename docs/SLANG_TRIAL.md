# Local Slang trial for Display settings

This branch enables external presets in a Windows x64 source session. A normal
launch keeps the four modes in [Display settings](DISPLAY.md) and starts with
Original on a new profile. No runtime, shader or original game resource ships
in this branch. Leave the feature out of packaged builds pending playtesting
and a review of third-party distribution terms.

## Reproduce with a private player profile

Use an asset-ready worktree with its own virtual environment. Supply a trusted
local collection and the optimized Windows x64 `librashader.dll` from
[0.12.0](https://github.com/SnowflakePowered/librashader/releases/tag/librashader-v0.12.0).
The two preset shortcuts expect `crt/crt-aperture.slangp` and
`crt/crt-royale.slangp` inside that collection. Place the library outside the
collection. The worker checks its size, SHA-256, ABI 2 and API 5 and restricts
implicit DLL lookup to System32. The tested build also needs D3DX9_43.

In a temporary PowerShell session, with `TEST_SLANG_RUNTIME` and
`TEST_SLANG_ROOT` set to the absolute DLL and collection paths respectively,
the following launches a fresh campaign. Use a separate profile on each
worktree. The example disables Discord presence for the new profile.

```powershell
$p = '.venv/Scripts/python.exe'
$env:POP2_USER_DATA = Join-Path $env:TEMP ([guid]::NewGuid().ToString())
$env:POP2_SLANG_RUNTIME = $env:TEST_SLANG_RUNTIME
$env:POP2_SLANG_ROOT = $env:TEST_SLANG_ROOT
& $p -c "from pop2.preferences import remember; remember(discord_presence='off')"
& $p run_game.py
```

Open **Alt+P → Display settings → External shader**. Use **Choose file...**
for a trusted local `.slangp`. The two shortcuts are conveniences. Only the
Royale shortcut sets `interlace_detect_toggle` to zero, in memory. Loading
that file manually retains its own parameters. **Fine mask** and **Soft
glow** describe the look of Aperture and Royale. The menu keeps the trusted
file reminder in context. This remains a local trial.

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

## Rendering and failure boundaries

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
384 raster once. The opt-in trial prepares the game's own GL programs before
the animation clock starts. Once mapped, Windows gameplay uses a bitmap even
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
During filtered play in the trial, Shift+F8 freezes a private RGB frame and
starts PNG compression on a worker. Tk writes the completed data and only
then confirms success. A second capture, window close or launcher handoff
finishes the pending file first. The two F2 switches apply independently
to **Capture PNG**. Direct capture calls and menu captures remain synchronous.

Moving between the map toolbar and footer updates separate rectangles.
Changes over the map still use its HD layer and damage information. A
separate level 14 stall traced to loading the spell even in Original.
The existing spare-time reader now prepares its images while playing the
level. An early arrival finishes the read at the original trigger.

The loader accepts a subset of Slang presets with a single quoted parent,
relative includes, PNG textures, bounded scales and up to 16 passes. It uses
a private snapshot and checks the saved digest before loading native code on
restore. Inputs must stay within the collection, the nearest `shaders_slang`
ancestor or the selected file's directory. The trial excludes feedback and
history-dependent passes (including feedback through aliases), optional
includes, source mipmaps and HDR.
Process isolation limits the impact of an abort. Shader code still runs
under the player's account and reaches the graphics driver. Use only trusted
files.

## Checks and outstanding work

From a fresh shell with the two `TEST_SLANG_*` paths set, use the following
checks. Omitting these paths skips tests that need real local presets or a
runtime. The session tests use imported assets and hidden Tk windows.

```powershell
$env:POP2_SHARED_DESKTOP = '1'
$env:SDL_AUDIODRIVER = 'dummy'
.venv/Scripts/python.exe -m unittest -q tests.test_shader_menu tests.test_shader_session tests.test_slang_preset tests.test_slang_worker tests.test_display_filters tests.test_display_refresh tests.test_preferences tests.test_bitmap_presenter tests.test_frame_motion
.venv/Scripts/python.exe -m unittest -q tests.test_game_menu tests.test_menu_theme tests.test_screenshot_gallery tests.test_screenshots tests.test_window_controls
```

The trial checked the two shortcuts against 280 earlier renders over four
resolutions and 35 frames, including a duel. The four built-ins matched the
approved output in 40 scenes in both RGB and Windows bitmap form. In a
separate local exercise, 75 CRT presets and four others opened and produced
28 distinct duel frames each. This is coverage of one collection and driver.
Presets using the frame counter can change appearance on alternating frames.

Separate checks exercised application, cancellation, reloading, failed
replacements, worker loss, both capture shortcuts, gallery controls, F3 and
room changes. The two shortcuts passed the frame-cost guard with samples
from levels 1–14 at 1080p. Checks used hidden Tk windows and a private GDI
memory target. Still check a visible game session, focus during the native
file chooser, monitor changes, other drivers and clean installations before
considering publication.
