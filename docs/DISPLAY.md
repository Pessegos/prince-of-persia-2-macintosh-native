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
| CRT Macintosh | Fine scanlines, a subtle RGB grille and a small glow around highlights. |
| CRT Arcade | Stronger scanlines, a staggered phosphor pattern, more glow and richer colour. |

Use **Preview** to try combinations on the paused picture. Left and Right
cycle through the filters. Up or Down switches between fitting the window
and integer scaling. **Enter** applies both choices and **Esc** discards the
preview. The controls along the bottom also respond to clicks.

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

The settings apply to gameplay, movies and the native-size menus. The
save browser, screenshot gallery, cutscene browser and F3 tools keep their
own layouts.

**F8** saves the clean game picture. **Shift+F8** includes the interface
and renders the selected filter at the configured PNG size. A larger PNG
shows more of the CRT pattern. Neither shortcut adds the black margins.

The CRT filters and fractional Sharp scaling use OpenGL 3.3. If the
graphics context is unavailable, the Display page shows a warning and
the game uses Original for the rest of the session. Integer scaling still
works. Restart the game to retry the graphics driver.
