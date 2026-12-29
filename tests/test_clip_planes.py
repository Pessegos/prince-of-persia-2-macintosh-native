"""Check video bytes against the displayed pixels before lossy encoding."""

from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import numpy as np
from PIL import Image

from pop2.clip_planes import VideoPlanes, byte_count, packed_size
from pop2.display_filters import TUBES
from pop2.game_ui import VISIBLE_SIZE
from pop2.slang import SHIPPED


SIZE = (1020, 768)
DLL = os.getenv('TEST_SLANG_RUNTIME')
ROOT = os.getenv('TEST_SLANG_ROOT')


class VideoPlaneTests(unittest.TestCase):
    def setUp(self):
        y, x = np.indices(VISIBLE_SIZE[::-1])
        self.source = Image.fromarray(np.stack([x * 3, y, (x ^ y) * 9], axis=2).astype('u1'))

    def test_bounds_and_byte_counts(self):
        for scale in (2, 4, 6):
            size = 510 * scale, 384 * scale
            self.assertEqual(byte_count(size, 'I444'), 512 * 384 * scale**2 * 3)
            self.assertEqual(byte_count(size, 'I420'), 512 * 384 * scale**2 * 3 // 2)
            for mode in ('I420', 'I444'):
                w, h = packed_size(size, mode)
                self.assertEqual(w * h * 4, byte_count(size, mode))
                self.assertLessEqual(w, 512 * scale)
                self.assertLessEqual(h, 384 * scale)
        for size in ((512, 384), (1024, 768), (4080, 3072)):
            with self.assertRaises(ValueError):
                byte_count(size, 'I444')
        with self.assertRaises(ValueError):
            byte_count(SIZE, 'arbitrary')

    def check_bytes(self, pixels, raw, packing):
        self.assertEqual(len(raw), byte_count(SIZE, packing))
        r, g, b = np.asarray(pixels, dtype='f')[:, :, :3].transpose(2, 0, 1)
        y = .2126 * r + .7152 * g + .0722 * b
        data = np.frombuffer(raw, dtype='u1')
        for i, v in enumerate([16 + (219/255)*y, 128 + (224/255/1.8556)*(b-y), 128 + (224/255/1.5748)*(r-y)]):
            border = 2
            if i and packing == 'I420':
                # Average over three columns, then over each 2x2 square.
                a = np.pad(v, ((0, 0), (1, 1)), mode='edge')
                v = (a[:, :-2] + a[:, 1:-1] + a[:, 2:]) / 3
                v = v.reshape(384, 2, 510, 2).mean(axis=(1, 3))
                border = 1
            ref = np.pad(v, ((0, 0), (border, border)), constant_values=128 if i else 16)
            plane, data = data[:ref.size].reshape(ref.shape), data[ref.size:]
            with self.subTest(packing=packing, plane=('Y', 'Cb', 'Cr')[i]):
                error = abs(ref - plane)
                row, col = np.unravel_index(error.argmax(), error.shape)
                step = 2 // border
                x, y0 = (col - border) * step, row * step
                samples = np.asarray(pixels)[y0:y0 + step, max(0, x-1):x + step + 1, :3]
                self.assertLess(float(error[row, col]), .51,
                                f'{np.count_nonzero(error >= .51)} samples, max at ({col}, {row}): '
                                f'code {plane[row, col]}, expected {ref[row, col]}, RGB {samples.tolist()}')
        self.assertFalse(data.size)

    def context(self):
        from pop2.display_gl import gl

        try:
            return gl.create_standalone_context(require=330)
        except Exception as exc:
            self.skipTest(f'No OpenGL 3.3 context: {exc}')

    def test_420_preserves_brightness_without_false_colour_on_two_and_three_column_masks(self):
        ctx = self.context()
        self.addCleanup(ctx.release)
        video = VideoPlanes('I420')
        # A triad of RGB phosphors averages to neutral grey. Merely
        # averaging pairs would leave a repeating red/green/blue fringe.
        with ctx:
            for mask in (((255, 0, 0), (0, 255, 255)), ((255, 0, 0), (0, 255, 0), (0, 0, 255))):
                row = np.tile(np.array(mask, dtype='u1'), (SIZE[0] // len(mask), 1))
                texture = ctx.texture(SIZE, 3, row.tobytes() * SIZE[1])
                raw = video.read(ctx, texture)
                texture.release()
                y = np.frombuffer(raw, 'u1', 1024 * 768).reshape(768, 1024)
                uv = np.frombuffer(raw, 'u1', offset=y.size).reshape(2, 384, 512)
                self.assertEqual(len(np.unique(y[:, 2:-2])), len(mask))
                self.assertTrue(np.all(uv[:, :, 2:-2] == 128))

    def test_both_crts_keep_luma_colour_order_and_black_margins(self):
        from pop2.display_gl import FilterContext

        self.context().release()
        class Capture(VideoPlanes):
            def read(self, ctx, source):
                self.before = source.read()
                return super().read(ctx, source)

        # On Apple GL even two contexts' first CRT draws can differ by
        # one code. Check every conversion against its own input, including
        # the very first one. Use the independent display for the next draw.
        following = self.source.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        with closing(FilterContext(VISIBLE_SIZE)) as display, closing(FilterContext(VISIBLE_SIZE)) as renderer:
            for name, scatter in TUBES.items():
                args = SIZE, scatter, name == 'crt_arcade'
                for packing in ('I420', 'I444'):
                    display.render(self.source, *args)
                    video = Capture(packing)
                    raw = renderer.render(self.source, *args, video=video)
                    ref = Image.frombytes('RGBA', SIZE, video.before)
                    with renderer.ctx:
                        rgba = renderer.output.read(components=4, alignment=4)
                    with self.subTest(crt=name, source='video'):
                        self.check_bytes(ref, raw, packing)
                    with self.subTest(crt=name, packing=packing, source='unchanged'):
                        np.testing.assert_array_equal(np.frombuffer(rgba, 'u1'), np.frombuffer(video.before, 'u1'))
                    with self.subTest(crt=name, packing=packing, source='after'):
                        np.testing.assert_array_equal(np.asarray(renderer.render(following, *args)),
                                                      np.asarray(display.render(following, *args)))

    def test_video_conversion_from_known_texture_without_display_passes(self):
        ctx = self.context()
        self.addCleanup(ctx.release)
        rgba = np.random.default_rng(42).integers(0, 256, SIZE[::-1] + (4,), dtype='u1')
        with ctx:
            texture = ctx.texture(SIZE, 4, rgba.tobytes())
            for mode in ('I420', 'I444'):
                self.check_bytes(rgba, VideoPlanes(mode).read(ctx, texture), mode)

    def test_rounding_at_half_codes_and_saturated_colours(self):
        # In exact BT.709 the first three swatches contain Y=161.49999294,
        # Cb=136.49999281 and Cr=124.49999651 respectively. Drivers rounding
        # those to a half before the final conversion move them up one code.
        swatches = [
            ((1, 217, 194), (161, 140, 34)),
            ((0, 67, 71), (62, 136, 98)),
            ((0, 1, 77), (21, 161, 124)),
            ((0, 0, 255), (32, 240, 118)),
            ((255, 255, 0), (219, 16, 138)),
            ((255, 0, 0), (63, 102, 240)),
            ((0, 255, 255), (188, 154, 16)),
            ((255, 255, 255), (235, 128, 128)),
        ]
        ctx = self.context()
        self.addCleanup(ctx.release)
        rows = np.repeat(np.array([rgb for rgb, _ in swatches], dtype='u1'), SIZE[1] // len(swatches), axis=0)
        with ctx:
            texture = ctx.texture(SIZE, 3, np.repeat(rows, SIZE[0], axis=0).tobytes())
            for mode in ('I444', 'I420'):
                data = np.frombuffer(VideoPlanes(mode).read(ctx, texture), 'u1')
                for i in range(3):
                    div = 2 if i and mode == 'I420' else 1
                    w, h = 1024 // div, 768 // div
                    plane, data = data[:w*h].reshape(h, w), data[w*h:]
                    expected = np.repeat([yuv[i] for _, yuv in swatches], h // len(swatches))
                    np.testing.assert_array_equal(plane[:, w//2], expected)

    @unittest.skipUnless(DLL, 'Set TEST_SLANG_RUNTIME for a standalone preset')
    def test_external_file_reaches_both_video_formats(self):
        from pop2.slang.preset import snapshot
        from pop2.slang.worker import Presenter
        from tests.test_slang_worker import PASS, SHADER, ready

        with TemporaryDirectory(prefix='Video preset ') as directory:
            root = Path(directory)
            path = root / 'Custom.slangp'
            path.write_text(PASS, encoding='ascii')
            (root / 'pass.slang').write_text(SHADER, encoding='ascii')
            with snapshot(root, path) as preset:
                digest = preset.fingerprint
            ref = self.source.resize(SIZE, Image.Resampling.NEAREST)
            for packing in ('I420', 'I444'):
                with closing(Presenter(DLL, root, path, self.source, SIZE, packing=packing, expected=digest)) as video:
                    ready(video)
                    result = video.render(self.source, SIZE, 1, timeout=5)
                self.check_bytes(ref, result, packing)

    @unittest.skipUnless(DLL and ROOT, 'Set TEST_SLANG_RUNTIME and TEST_SLANG_ROOT for real shader checks')
    def test_bundled_presets_keep_the_same_frame_and_own_their_video_bytes(self):
        from pop2.slang.worker import Presenter
        from tests.test_slang_worker import ready

        for name in ('aperture', 'royale'):
            path = Path(ROOT) / 'crt' / f'crt-{name}.slangp'
            args = DLL, ROOT, path, self.source, SIZE
            with closing(Presenter(*args, progressive=name == 'royale')) as display:
                ready(display)
                ref = display.render(self.source, SIZE, 17)
            for packing in ('I420', 'I444'):
                with closing(Presenter(*args, progressive=name == 'royale', packing=packing,
                                       expected=SHIPPED['shader_' + name])) as video:
                    ready(video)
                    raw = video.render(self.source, SIZE, 17)
                    video.render(Image.new('RGB', VISIBLE_SIZE), SIZE, 18)
                    with self.assertRaises(ValueError):
                        video.render(self.source, (2040, 1536), 19)
                self.check_bytes(ref, raw, packing)
