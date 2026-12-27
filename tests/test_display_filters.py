"""Exercise OpenGL presentation, independent reference images and CRT invariants."""

import unittest
from functools import lru_cache
from unittest.mock import patch

import numpy as np
from PIL import Image

from pop2.cutscene_strip import CrtShelf
from pop2.display_filters import DisplayRenderer
from tests.crt_reference import render_crt


PROFILES = ('crt_mac', 'crt_arcade')


@lru_cache(maxsize=8)
def _axis(n, length):
    """Source samples and their weights, including the footprint of one output pixel."""
    step = n / length
    z = (np.arange(length) + .5) * step - .5
    # Sharp only mixes where a display pixel actually straddles a source edge.
    left = np.floor(z).astype(int)
    cells = np.stack((left, left + 1))
    right = np.clip(.5 + (z - left - .5) / step, 0, 1)
    weights = np.stack((1 - right, right))
    return tuple(zip(cells.clip(0, n - 1), weights.astype('f')[:, :, None]))


def software_filter(source, size, profile):
    """CPU reference independent of the GLSL implementation."""
    if profile in PROFILES:
        return render_crt(source, size, profile)
    w, h = size
    rgb = np.asarray(source, dtype='f')[:, :, :3]
    rows = sum(rgb[:, cells] * weight for cells, weight in _axis(source.width, w))
    pixels = sum(rows[cells] * weight[:, None] for cells, weight in _axis(source.height, h))
    return Image.fromarray(np.rint(pixels).clip(0, 255).astype('uint8')).convert('RGBA')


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
        for size in [(180, 135), (192, 144), (360, 270), (179, 133), (127, 95), (128, 96), (150, 113)]:
            for profile in ('sharp', 'crt_mac', 'crt_arcade'):
                with self.subTest(size=size, profile=profile):
                    frame = self.renderer.render(self.image, size, profile)
                    self.assertFalse(self.renderer.unavailable)
                    expected = software_filter(self.image, size, profile)
                    # The GPU stores intermediate light levels at half precision.
                    np.testing.assert_allclose(np.asarray(frame), np.asarray(expected), atol=1)
                    if profile == 'sharp' and size in ((128, 96), (192, 144)):
                        continue  # remains nearest even on Windows
                    bitmap = self.renderer.render(self.image, size, profile, dib=True)
                    stride = (3 * size[0] + 3) & ~3
                    decoded = Image.frombytes('RGB', size, bitmap.pixels, 'raw', 'BGR', stride, -1)
                    self.assertEqual(decoded.tobytes(), frame.convert('RGB').tobytes())
        self.assertEqual(self.image.tobytes(), before)


class CrtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            import moderngl
            ctx = moderngl.create_standalone_context(require=330)
        except Exception as exc:
            raise unittest.SkipTest(f'OpenGL 3.3 required: {exc}') from exc
        ctx.release()
        cls.renderer = DisplayRenderer()
        cls.addClassCleanup(cls.renderer.close)

    def draw(self, image, size, name, **options):
        got = self.renderer.render(image, size, name, **options)
        self.assertFalse(self.renderer.unavailable)
        return got

    def test_transition_across_double_size_does_not_drop_the_scanlines(self):
        image = Image.new('RGB', (510, 384), (152, 152, 152))
        for name in PROFILES:
            depth = []
            for h in (764, 767, 768, 769, 772, 800):
                rgb = np.asarray(self.draw(image, (510*h//384, h), name))[:, :120, :3]
                rows = rgb.mean(axis=(1, 2))
                # The contrast curve raises mid-grey slightly more on Arcade.
                target = 152.2 if name == 'crt_mac' else 153.3
                self.assertAlmostEqual(rows.mean(), target, delta=.65)
                depth.append(abs((rows[:h//2*2:2] - rows[1::2]).mean()))
            self.assertGreater(min(depth), 14, (name, depth))
            self.assertLess(max(depth)-min(depth), 4, (name, depth))

    def test_translating_fine_highlights_at_fractional_scaling(self):
        # Independent frames. Integrate the spot and halo in approximately
        # linear display light. A moving point should not blink at 900p.
        lut = ((np.arange(256)/255)**2.2)[:, None] * [.23, .69, .08]
        for name in PROFILES:
            samples = []
            for n in range(24):
                raster = Image.new('RGB', (510, 384))
                raster.putpixel((200, 125+n), (255, 255, 255))
                raster.putpixel((200+n, 80), (255, 255, 255))
                a = np.asarray(self.draw(raster, (1195, 900), name))
                samples.append([sum(lut[roi[..., j], j].sum() for j in range(3))
                                for roi in (a[240:390, 430:510], a[150:230, 430:560])])
            swing = np.ptp(samples, axis=0)/np.mean(samples, axis=0)
            self.assertTrue((swing < .04).all(), (name, swing))

    def test_first_draw_can_be_a_ui_patch(self):
        renderer = DisplayRenderer()
        self.addCleanup(renderer.close)
        tile = Image.new("RGBA", (16, 11), (127, 148, 181, 255))
        rendered = renderer.interface(tile, 'crt_mac', (12, 4), 1080)
        self.assertFalse(renderer.unavailable)
        self.assertNotEqual(tile.tobytes(), rendered.tobytes())
        self.assertEqual(rendered.tobytes(), renderer.interface(tile, 'crt_mac', (14, 4), 1080).tobytes())

    def test_page_coverage_scroll_and_partial_redraw(self):
        grid = np.random.default_rng(42).integers(0, 256, (57, 270, 4), dtype=np.uint8)
        grid[:, 75:80, 3] = 0
        image = Image.fromarray(grid)
        for profile in PROFILES:
            shelf = CrtShelf(None, self.renderer, profile, image, 13, 1440)
            self.assertEqual(shelf.period, 2 if profile == 'crt_mac' else 3)
            for x in range(13):
                box = (26+x, 3, 122+x, 51)
                phase = (9-box[0]) % shelf.period
                actual = shelf.pixels(phase, box)
                expected = self.renderer.interface(image.crop(box), profile, (9, 16), 1440)
                self.assertEqual(actual.tobytes(), expected.tobytes())
                np.testing.assert_array_equal(np.asarray(actual)[:, 75-box[0]:80-box[0], :3],
                                              grid[3:51, 75:80, :3])
            self.assertFalse(self.renderer.unavailable)
            shelf.close()

    def test_dib_channel_order_odd_stride_and_no_history(self):
        rng = np.random.default_rng(613)
        image = Image.fromarray(rng.integers(0, 256, (384, 510, 3), dtype=np.uint8))
        for profile in PROFILES:
            size = (1021, 769)
            ref = self.draw(image, size, profile)
            other = Image.new('RGB', (736, 384), 'black')  # a wider F3 map
            black = self.draw(other, (1511, 789), profile)
            self.assertEqual(black.getcolors(), [(1511*789, (0, 0, 0, 255))])
            bitmap = self.draw(image, size, profile, dib=True)
            result = Image.frombytes('RGB', size, bitmap.pixels, 'raw', 'BGR', 3064, -1)
            self.assertEqual(result.tobytes(), ref.convert('RGB').tobytes())

    def test_900p_preserves_single_pixel_stripes(self):
        # Average down each column so scanlines cannot inflate edge contrast.
        stripes = np.tile(np.array([20, 220], dtype=np.uint8), (384, 255))
        src = Image.fromarray(stripes).convert('RGB')
        for profile, minimum in zip(PROFILES, (75, 60)):
            frame = self.draw(src, (1195, 900), profile)
            columns = np.asarray(frame)[..., :3].mean(axis=0) @ [.23, .69, .08]
            self.assertGreater(np.abs(np.diff(columns)).mean(), minimum, profile)

    def test_flat_sand_hue_and_scanlines(self):
        # Integrate complete screen periods. A clipped red channel turned
        # pale sand green, especially when seen alongside the unfiltered sea.
        src = Image.new('RGB', (510, 384), (254, 222, 165))
        for profile in PROFILES:
            targets = (.021, .0533) if profile == 'crt_mac' else (.0305, .072)
            for h, target in zip((900, 1440), targets):
                with self.subTest(profile=profile, height=h):
                    frame = self.draw(src, (510*h//384, h), profile)
                    rgb = np.asarray(frame)[:, 120:492, :3].mean(axis=1)
                    rows = rgb @ [.2126, .7152, .0722]
                    self.assertAlmostEqual(rows.std() / rows.mean(), target, delta=.002)
                    r, g, b = rgb.mean(axis=0)
                    self.assertAlmostEqual(r-g, 32, delta=2)
                    self.assertAlmostEqual(g-b, 57, delta=2)

    def test_isolated_stone_flecks_are_softer_than_diagonal_strokes(self):
        pixels = np.full((64, 64, 3), (112, 78, 70), dtype=np.uint8)
        pixels[20, 20] += 36
        for n in range(-6, 7):
            pixels[44+n, 44+n] += 36
        for profile in PROFILES:
            frame = self.draw(Image.fromarray(pixels), (192, 192), profile)
            luma = np.asarray(frame)[..., :3].reshape(64, 3, 64, 3, 3).mean(axis=(1, 3)) @ [.23, .69, .08]
            base = luma[8:16, 8:16].mean()
            fleck = luma[20, 20] - base
            stroke = luma[44, 44] - base
            self.assertGreater(fleck, 7, profile)
            self.assertLess(fleck, .75*stroke, profile)
            self.assertGreater(stroke, 20, profile)

    def test_colour_patches_and_light_steps(self):
        # 3x lets us integrate over native pixels instead of measuring the
        # scanlines as image contrast. Staggered grille periods fit each ROI.
        patches = np.zeros((384, 510, 3), dtype=np.uint8)
        patches[:96, :240] = (68, 104, 255)
        patches[:96, 240:] = (82, 27, 19)
        patches[96:192, :240] = (160, 12, 52)
        patches[96:192, 1:240:2] = (219, 58, 43)
        patches[96:192, 240:] = (37, 89, 116)
        patches[96:192, 241::2] = (241, 228, 166)
        for i, value in enumerate((0, 4, 12, 80, 192, 244, 250, 255)):
            patches[192:, 60*i:60*(i+1)] = value
        src = Image.fromarray(patches)
        for profile in PROFILES:
            with self.subTest(profile=profile):
                img = self.draw(src, (1530, 1152), profile)
                cells = np.asarray(img)[..., :3].reshape(384, 3, 510, 3, 3).mean(axis=(1, 3))
                sky = cells[18:75, 24:204].mean(axis=(0, 1))
                self.assertGreater(sky[2], 243)
                np.testing.assert_allclose(sky[:2], [68, 104], atol=2)
                shadow = cells[18:75, 260:500].mean(axis=(0, 1))
                # The final 20% contrast mix deepens this red shadow while
                # keeping the near-black steps below distinct.
                target = [79, 26, 18] if profile == 'crt_mac' else [80, 26, 18]
                np.testing.assert_allclose(shadow, target, atol=1)
                luma = cells[105:184, 18:210] @ [.2126, .7152, .0722]
                contrast = luma.std() / luma.mean()
                self.assertGreater(contrast, .270 if profile == 'crt_mac' else .206)
                self.assertLess(contrast, .33)
                span = np.ptp(cells[105:184, 264:486], axis=2).mean()
                self.assertGreater(span, 63 if profile == 'crt_mac' else 46)
                steps = [cells[252:312, x+18:x+42].mean() for x in range(0, 480, 60)]
                self.assertEqual(steps[0], 0)
                self.assertTrue((np.diff(steps) > .75).all(), steps)
                self.assertLess(steps[-1], 255)

    def test_original_matches_sharp_at_integer_scale(self):
        tile = Image.fromarray(np.random.default_rng(42).integers(0, 256, (32, 48, 3), dtype=np.uint8))
        ref = self.draw(tile, (144, 96), 'original')
        self.assertEqual(ref.tobytes(), self.draw(tile, (144, 96), 'sharp').tobytes())

    def test_bright_stroke_does_not_pulse_at_800p(self):
        # A one-pixel-high white stroke on black. At this scale an unbounded
        # palette correction increased its temporal swing to 3% on Arcade.
        for profile in PROFILES:
            energy = []
            for n in range(24):
                tile = np.zeros((96, 96, 3), np.uint8)
                tile[30+n, 42:51] = 240
                frame = self.draw(Image.fromarray(tile), (200, 200), profile)
                rgb = np.asarray(frame)[..., :3].astype(float) / 255.
                energy.append(np.sum((rgb ** 2.2) @ [.23, .69, .08]))
            self.assertLess(np.ptp(energy) / np.mean(energy), .025, profile)
