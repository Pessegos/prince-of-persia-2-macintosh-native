"""Independent CPU reference for the display study and OpenGL rendering tests."""

import math
import unittest
from functools import lru_cache
from unittest.mock import patch

import numpy as np
from PIL import Image

from pop2.display_filters import DisplayRenderer, TUBES


@lru_cache(maxsize=8)
def _axis(n, length, sigma):
    """Source samples and their weights, including the footprint of one output pixel."""
    step = n / length
    z = (np.arange(length) + .5) * step - .5
    if sigma:
        cells = np.floor(z).astype(int) + np.arange(-1, 3)[:, None]
        weights = np.exp(-.5 * (cells - z)**2 / (sigma**2 + step**2 / 12))
        weights /= weights.sum(axis=0)
    else:
        # Sharp only mixes where a display pixel actually straddles a source edge.
        left = np.floor(z).astype(int)
        cells = np.stack((left, left + 1))
        right = np.clip(.5 + (z - left - .5) / step, 0, 1)
        weights = np.stack((1 - right, right))
    return tuple(zip(cells.clip(0, n - 1), weights.astype('f')[:, :, None]))


def _diffuse(light, step):
    for axis in (0, 1):
        i = np.arange(light.shape[axis])
        light = (light.take(i - step, axis, mode='clip') + 2 * light
                 + light.take(i + step, axis, mode='clip')) * .25
    return light


def _radiance(rgb, scatter):
    rgb = (rgb / 255)**1.85
    light = rgb * np.maximum(0, (rgb.max(axis=2, keepdims=True) - .32) / .68)
    near = _diffuse(_diffuse(light, 1), 1)
    far = _diffuse(_diffuse(near, 2), 4)
    return rgb + scatter * (.69 * near + .31 * far) * (1 - rgb)


def software_filter(source, size, profile):
    """Separable reference independent of the GLSL implementation."""
    w, h = size
    tube = TUBES.get(profile)
    sx, sy = tube[:2] if tube else (0, 0)
    rgb = np.asarray(source, dtype='f')[:, :, :3]
    if tube:
        _, _, lines, mask, scatter, saturation = tube
        rgb = _radiance(rgb, scatter)
        pitch = math.pi * source.height / h
        amp = -lines * math.sin(pitch) / pitch
        arcade = profile == 'crt_arcade'
        grille = np.eye(3, dtype='f') * 1.5 - .5
        columns = np.arange(w) % 3
    rows = sum(rgb[:, cells] * weight for cells, weight in _axis(source.width, w, sx))
    vertical = _axis(source.height, h, sy)
    result = np.empty((h, w, 4), dtype='uint8')
    result[:, :, 3] = 255
    for first in range(0, h, 64):
        band = slice(first, first + 64)
        pixels = sum(rows[cells[band]] * weight[band, None] for cells, weight in vertical)
        if tube:
            y = np.arange(first, min(h, first + 64))[:, None, None]
            phase = (amp * np.cos((y + .5) * 2 * pitch)).astype('f')
            pixels **= 1 / 1.85
            lum = .23 * pixels[:, :, :1] + .69 * pixels[:, :, 1:2] + .08 * pixels[:, :, 2:]
            intensity = lum * lum
            pixels = (pixels - lum) * saturation + lum
            pixels *= 1 + phase * (1 - .66 * intensity)
            pattern = grille[columns]
            if arcade:
                pattern = grille[(columns + (y[:, :, 0] // 3) % 2) % 3]
                pixels *= np.where(y % 3 == 2, .963, 1.0185).astype('f')
            pixels *= 1 + mask * (1 - .56 * intensity) * pattern
            pixels *= 255
        result[band, :, :3] = np.rint(pixels).clip(0, 255)
    return Image.fromarray(result)


class FilterTests(unittest.TestCase):
    def setUp(self):
        self.renderer = DisplayRenderer()
        self.addCleanup(self.renderer.close)
        data = np.random.default_rng(42).integers(0, 256, (48, 64, 4), dtype='uint8')
        data[:, :, 3] = 255
        self.image = Image.fromarray(data)

    def test_original_and_whole_sharp_use_no_context(self):
        for profile, size in [('original', (180, 135)), ('sharp', (320, 240))]:
            expected = self.image.resize(size, Image.Resampling.NEAREST)
            self.assertEqual(self.renderer.render(self.image, size, profile).tobytes(), expected.tobytes())
            self.assertIsNone(self.renderer.gpu)

    def test_failed_driver_is_not_retried_each_frame(self):
        with patch('pop2.display_gl.FilterContext', side_effect=RuntimeError('driver')) as create:
            with self.assertLogs('pop2.display_filters', level='WARNING'):
                for profile in ('crt_mac', 'sharp', 'crt_arcade'):
                    result = self.renderer.render(self.image, (180, 135), profile)
                    self.assertEqual(result.tobytes(), self.image.resize(
                        result.size, Image.Resampling.NEAREST).tobytes())
            create.assert_called_once()
            self.assertTrue(self.renderer.unavailable)

    def test_interface_uses_page_coordinates_and_respects_coverage_without_resampling(self):
        from pop2.display_gl import gl
        try:
            context = gl.create_standalone_context(require=330)
        except Exception as exc:
            self.skipTest(f'No OpenGL 3.3 context: {exc}')
        context.release()
        page = self.image.copy()
        page.paste((72, 131, 203, 0), (11, 5, 37, 21))
        box = (7, 3, 54, 40)
        for profile in ('crt_mac', 'crt_arcade'):
            whole = self.renderer.interface(page, profile, (0, 0), 901)
            part = self.renderer.interface(page.crop(box), profile, box[:2], 901)
            self.assertFalse(self.renderer.unavailable)
            self.assertEqual(whole.crop(box).tobytes(), part.tobytes())
            self.assertEqual(whole.crop((11, 5, 37, 21)).getcolors(), [(26 * 16, (72, 131, 203, 255))])
            self.assertNotEqual(whole.crop((0, 0, 10, 48)).tobytes(), page.crop((0, 0, 10, 48)).tobytes())
        self.assertIs(self.renderer.interface(self.image, 'sharp', (0, 0), 901), self.image)

    def test_gpu_matches_reference_through_resize_and_profile_changes(self):
        from pop2.display_gl import gl
        try:
            context = gl.create_standalone_context(require=330)
        except Exception as exc:
            self.skipTest(f'No OpenGL 3.3 context: {exc}')
        context.release()
        before = self.image.tobytes()
        for size in [(180, 135), (192, 144), (360, 270), (179, 133)]:
            for profile in ('sharp', 'crt_mac', 'crt_arcade'):
                with self.subTest(size=size, profile=profile):
                    frame = self.renderer.render(self.image, size, profile)
                    self.assertFalse(self.renderer.unavailable)
                    expected = software_filter(self.image, size, profile)
                    # The GPU stores intermediate light levels at half precision.
                    np.testing.assert_allclose(np.asarray(frame), np.asarray(expected), atol=1)
                    if profile == 'sharp' and size == (192, 144):
                        continue  # remains nearest even on Windows
                    bitmap = self.renderer.render(self.image, size, profile, dib=True)
                    stride = (3 * size[0] + 3) & ~3
                    decoded = Image.frombytes('RGB', size, bitmap.pixels, 'raw', 'BGR', stride, -1)
                    self.assertEqual(decoded.tobytes(), frame.convert('RGB').tobytes())
        self.assertEqual(self.image.tobytes(), before)
