"""Transfer a preset's stationary grille and scanlines to 1:1 UI pixels.

The game and native menus pass through the complete chain. High-resolution
pages have independent hit boxes, clean photographs and small moving patches.
A second full pass would also distort or sample the already filtered backdrop.
"""

import numpy as np
from PIL import Image

from pop2.game_ui import VISIBLE_SIZE, fit_viewport

from .preset import dimensions


def screen_pattern(worker, height, number):
    """Measure a flat field once per size, without advancing the game clock."""
    size = fit_viewport(2 * height, height)[0]
    if size[0] < 96 or size[1] != height:
        return None
    dimensions(size)
    field = Image.new('RGBA', VISIBLE_SIZE, (152, 152, 152, 255))
    result = worker.render(field, size, number)
    # Sample whole repeats centred away from the tube border. The shelf can
    # move one pixel at a time, keeping just two or three horizontal phases.
    left = (size[0] // 2 - 48) // 6 * 6
    strip = np.asarray(result.crop((left, 0, left + 96, height)), dtype=np.float32)[:, :, :3]
    rows = strip.mean(axis=1, keepdims=True)
    pairs, triads = (strip.reshape(height, -1, p, 3).mean(axis=1) for p in (2, 3))
    pattern = max((pairs, triads), key=lambda pixels: np.mean((pixels - rows) ** 2))
    if np.mean((pattern - rows) ** 2) < 1:
        pattern = rows
    # Remove slow changes of exposure (curvature, vignette and colour cast).
    # Limit contrast on small text and preserve a flat pass as an identity.
    radius = max(3, round(height / VISIBLE_SIZE[1] * 2))
    padded = np.pad(rows, ((radius + 1, radius), (0, 0), (0, 0)), mode='reflect')
    total = padded.cumsum(axis=0)
    span = 2 * radius + 1
    level = (total[span:] - total[:-span]) / span
    delta = (pattern - level) / np.maximum(level, 64)
    if np.max(np.abs(delta)) < .01:
        return None
    return np.ascontiguousarray(1 + .55 * np.clip(delta, -.70, .70), dtype=np.float32)
