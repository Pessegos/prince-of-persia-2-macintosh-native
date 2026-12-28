"""Check video bytes against the displayed pixels before lossy encoding."""

from contextlib import closing
import os
from pathlib import Path
import unittest

import numpy as np
from PIL import Image

from pop2.clip_planes import VideoPlanes, byte_count
from pop2.display_filters import TUBES
from pop2.game_ui import VISIBLE_SIZE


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
            self.assertLess(float(np.max(abs(ref - plane))), .51)
        self.assertFalse(data.size)

    def test_both_crts_keep_luma_colour_order_and_black_margins(self):
        from pop2.display_gl import FilterContext, gl

        try:
            context = gl.create_standalone_context(require=330)
        except Exception as exc:
            self.skipTest(f'No OpenGL 3.3 context: {exc}')
        context.release()
        with closing(FilterContext(VISIBLE_SIZE)) as renderer:
            for name, scatter in TUBES.items():
                args = self.source, SIZE, scatter, name == 'crt_arcade'
                ref = renderer.render(*args)
                for packing in ('I420', 'I444'):
                    video = VideoPlanes(packing)
                    self.check_bytes(ref, renderer.render(*args, video=video), packing)
                    self.assertEqual(renderer.render(*args).tobytes(), ref.tobytes())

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
                with closing(Presenter(*args, progressive=name == 'royale', packing=packing)) as video:
                    ready(video)
                    raw = video.render(self.source, SIZE, 17)
                    video.render(Image.new('RGB', VISIBLE_SIZE), SIZE, 18)
                    with self.assertRaises(ValueError):
                        video.render(self.source, (2040, 1536), 19)
                self.check_bytes(ref, raw, packing)
