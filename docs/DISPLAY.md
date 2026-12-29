# Display settings

Open **F1 → Options → Display settings** or press **Alt+P** and choose
**Display settings**. The first launch uses **Original** with **Integer
scaling** off. Both choices are saved in the player's preferences.

Highlight a row to see its help above **Back**. In the filter list, the help
describes the highlighted filter before you apply it. Press **Esc** to keep
your previous choice.

| Filter | Appearance |
| --- | --- |
| Original | Nearest-neighbour scaling with hard pixel edges. |
| Sharp | Softens only boundaries that fall inside a display pixel. At a whole-number scale it looks identical to Original. |
| CRT Macintosh | Crisp sprite edges, fine scanlines and a subtle two-column phosphor pattern. |
| CRT Arcade | A wider beam, stronger scanlines, staggered phosphor slots and more glow around bright details. |

Both CRT filters are tuned for the Macintosh picture. They soften isolated
specks in stone and sand while keeping connected strokes such as the edge
of a sword. Scanlines adapt to the picture size. At smaller sizes they are
lighter so they interfere less with fine textures and moving highlights.

Use **Preview** to try combinations on the paused picture. Left and Right
cycle through the filters. Up or Down switches between fitting the window
and integer scaling. **Enter** applies both choices and **Esc** discards the
preview. The controls along the bottom also respond to clicks.
The comparison bar stays sharp and in the same position for every filter.

Press **Alt+Shift+F** to cycle filters while playing. Add **Ctrl** to go
backwards. In a preview the shortcut changes only the preview until you
press **Enter**.

On Windows, Linux and macOS, **External shader** lets you try the included
[CRT Aperture and CRT Royale](SLANG.md) or choose a compatible `.slangp`
file. **Alt+Shift+F** also cycles through up to two presets you've applied
in this session. It never opens a new file.

## Image size

Integer scaling uses the largest whole multiple of the visible 510 × 384
picture that fits, centred on black. The checkbox row shows the current
scale and picture size, excluding the borders. On a 1080p screen, switching
from 2.81× to 2× gives each game pixel a 2 × 2 square. The black borders
grow because the next whole step, 3×, needs 1152 pixels of height.
A window smaller than the picture still shows all of it.

| Screen | Fit | Integer scaling |
| --- | --- | --- |
| 1920 × 1080 | 1434 × 1080 | 1020 × 768 (2×) |
| 2560 × 1440 | 1912 × 1440 | 1530 × 1152 (3×) |
| 3840 × 2160 | 2868 × 2160 | 2550 × 1920 (5×) |

The filter applies to the game, movies and menus, including the F3 map,
Save/Load previews and Cutscene Viewer covers. In the F2 gallery only the
screenshots themselves and their thumbnails keep their original pixels.
This also applies while dragging a thumbnail. The surrounding frames,
text and controls use the selected filter.

Integer scaling is independent. Behind F2, F3, Save/Load and Cutscene
Viewer, the paused game keeps its size and position under the usual
dimming. These pages keep their own layout, including the extra space in
wide windows. Details drawn directly at screen resolution keep their
sharpness under the CRT pattern. Sharp leaves those 1:1 pixels unchanged.

## Screenshots

In **F2**, **Capture PNG** uses two independent options. **With menus**
includes the gallery in the picture. **With filter** applies the current
display filter to the PNG. Select just **With filter** to capture the game
with CRT and leave the gallery out. Both options are off by default.
The game remembers each choice the next time you play, along with your
PNG size and folder.

The keyboard shortcuts always work the same way, even with F2 open.
**F8** saves the clean game picture. **Shift+F8** includes the interface
and the selected filter. Pictures shown inside the gallery never receive
the filter a second time. When shrinking a CRT image, F2 blends neighbouring
colours to reduce stripes in the thumbnail and preview. Opening the gallery
leaves the stored PNGs untouched.

The PNG size comes from **Size** in F2. Integer scaling and the black
margins on your monitor have no effect on the file. A larger PNG shows
more of the CRT pattern. At the whole-number PNG scales, Sharp looks
the same as Original.

## Graphics support

The built-in CRT filters and fractional Sharp scaling use OpenGL 3.3. If the
graphics context is unavailable, the Display page shows a warning and
the game uses Original for the rest of the session. Integer scaling still
works. Restart the game to retry the graphics driver.

An external preset can require a newer version of OpenGL. If it fails
to load, the preview keeps your previous filter. See
[shader compatibility and troubleshooting](SLANG.md#troubleshooting).
