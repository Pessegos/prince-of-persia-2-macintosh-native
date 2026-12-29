"""Offscreen tests for an explicitly supplied local Slang runtime and collection."""

import os
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from functools import lru_cache, partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageWin

from pop2.slang.abi import Runtime, ShaderError
from pop2.slang.worker import Presenter

DLL = os.getenv('TEST_SLANG_RUNTIME')
ROOT = os.getenv('TEST_SLANG_ROOT')
PASS = """shaders = 1
shader0 = pass.slang
filter_linear0 = false
scale_type0 = viewport
"""
SHADER = """#version 450
layout(std140, set=0, binding=0) uniform Globals { mat4 MVP; } g;
#pragma stage vertex
layout(location=0) in vec4 Position;
layout(location=1) in vec2 TexCoord;
layout(location=0) out vec2 uv;
void main() {
    gl_Position = g.MVP * Position;
    uv = TexCoord;
}
#pragma stage fragment
layout(location=0) in vec2 uv;
layout(location=0) out vec4 pixel;
layout(set=0, binding=2) uniform sampler2D Source;
void main() { pixel = texture(Source, uv); }
"""


def picture():
    rgb = np.random.default_rng(42).integers(0, 256, (384, 510, 3), np.uint8)
    return Image.fromarray(rgb).convert('RGBA')


def ready(worker):
    while not worker.ready():
        time.sleep(.005)


@lru_cache(maxsize=1)
def apple_software():
    if sys.platform != 'darwin':
        return False
    from pop2.slang.renderer import standalone_context

    ctx = standalone_context()
    try:
        return ctx.info['GL_RENDERER'] == 'Apple Software Renderer'
    finally:
        ctx.release()


def read_bitmap(result):
    stride = (result.size[0] * 3 + 3) & ~3
    if sys.platform != 'win32':
        return Image.frombytes('RGB', result.size, bytes(result.pixels), 'raw', 'BGR', stride, -1)
    bitmap = ImageWin.Dib('RGB', result.size)
    bitmap.frombytes(result.pixels)
    return Image.frombytes('RGB', result.size, bitmap.tobytes(), 'raw', 'BGR', stride, -1)


class RuntimeTests(unittest.TestCase):
    def test_shader_context_uses_newer_glsl_or_falls_back_to_the_game_minimum(self):
        from pop2.slang.renderer import standalone_context

        with patch('pop2.slang.renderer.sys.platform', 'linux'), \
                patch('pop2.slang.renderer.gl.create_standalone_context') as create:
            context = object()
            create.side_effect = [OSError('unsupported')] * 3 + [context]
            self.assertIs(standalone_context(), context)
            self.assertEqual([attempt.kwargs['require'] for attempt in create.call_args_list],
                             [460, 420, 400, 330])
            create.reset_mock()
            create.side_effect = [context]
            self.assertIs(standalone_context(), context)
            create.assert_called_once_with(require=460)
        with patch('pop2.slang.renderer.sys.platform', 'darwin'), \
                patch('pop2.slang.renderer.gl.create_standalone_context') as create:
            standalone_context()
            create.assert_called_once_with(require=410)

    def test_explicit_pinned_runtime_outside_the_collection(self):
        with TemporaryDirectory() as temp, patch('pop2.slang.abi.C.CDLL') as load:
            root = Path(temp)
            fake = root / 'librashader.dll'
            fake.write_bytes(b'wrong')
            with self.assertRaises(ShaderError):
                Presenter(fake, root, root/'x.slangp', picture(), (510, 384))
            for path in (fake, fake.name, root/'missing.dll'):
                with self.assertRaises((OSError, ShaderError)):
                    Runtime(path)
            load.assert_not_called()


@unittest.skipUnless(DLL, 'set TEST_SLANG_RUNTIME to the verified native library')
class WorkerTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.shader = self.root / 'pass.slang'
        self.shader.write_text(SHADER)
        self.preset = self.root / 'test.slangp'
        self.preset.write_text(PASS)
        self.image = picture()
        self.args = DLL, self.root, self.preset, self.image, self.image.size

    def test_render_rgba_bgr_padding_borrowing_lifetime_and_owner(self):
        if apple_software():
            # Apple CPU GL rounded sample coordinates by up to 0.0021 of
            # a texel at 1434 x 1080 and chose different ties on redraw.
            # Address pixels explicitly so both readback paths still have
            # to agree byte for byte, even at fractional scales.
            self.shader.write_text(SHADER.replace('mat4 MVP;', 'mat4 MVP; vec4 OutputSize;')
                                   .replace('pixel = texture(Source, uv);', """
                ivec2 at = (2 * ivec2(gl_FragCoord.xy) + 1) * textureSize(Source, 0);
                pixel = texelFetch(Source, at / (2 * ivec2(g.OutputSize.xy)), 0);
            """))
        with closing(Presenter(*self.args)) as worker:
            ready(worker)
            self.assertEqual(list(Path(worker.staging).iterdir()), [])
            self.assertEqual(len(worker.fingerprint), 64)
            self.shader.unlink()
            with ThreadPoolExecutor(1) as pool:
                for method in (worker.ready, worker.close):
                    with self.assertRaisesRegex(ShaderError, 'thread'):
                        pool.submit(method).result()
            first = worker.render(self.image, self.image.size, 0)
            for size in (self.image.size, (1020, 768), (1195, 900), (1021, 769), (1434, 1080)):
                with self.subTest(size=size):
                    actual = worker.render(self.image, size, 1)
                    frame = worker.render(self.image, size, 1, dib=True)
                    self.assertTrue(read_bitmap(frame).tobytes() == actual.convert('RGB').tobytes())
                    # Either neighbour is legal exactly on a texel boundary.
                    def axes(src, dst):
                        pos = (2 * np.arange(dst) + 1) * src
                        return ((pos - 1) // (2 * dst), pos // (2 * dst))

                    left, right = axes(self.image.width, size[0])
                    top, bottom = axes(self.image.height, size[1])
                    src, pixels = np.asarray(self.image), np.asarray(actual)
                    invalid = np.ones(pixels.shape[:2], dtype=bool)
                    for y in (top, bottom):
                        for x in (left, right):
                            invalid &= np.any(pixels != src[y[:, None], x], axis=2)
                    self.assertFalse(invalid.any())
        self.assertTrue(first.tobytes() == self.image.tobytes())
        with self.assertRaises(ValueError):
            frame.pixels.tobytes()
        self.assertFalse(Path(worker.staging).exists())
        worker.close()

    def test_deferred_close_returns_the_rows_before_waiting_for_driver_shutdown(self):
        worker = Presenter(*self.args)
        pending = []
        try:
            ready(worker)
            rows = worker.render(self.image, self.image.size, 4, dib=True).pixels
            worker.close(defer=pending.append)
            self.assertIsNone(worker.process)
            self.assertEqual(len(pending), 1)
            with self.assertRaises(ValueError):
                len(rows)
            with self.assertRaises(ShaderError):
                worker.ready()
            worker.close(defer=pending.append)
            self.assertEqual(len(pending), 1)
            with ThreadPoolExecutor(1) as pool:
                pool.submit(pending.pop()).result(timeout=5)
            self.assertFalse(Path(worker.staging).exists())
        finally:
            worker.close()
            for callback in pending:
                callback()

    def test_cancel_during_startup_removes_even_partial_files(self):
        worker = Presenter(*self.args)
        (Path(worker.staging) / 'partial').write_text(PASS)
        worker.close()
        self.assertFalse(Path(worker.staging).exists())
        with self.assertRaises(ShaderError):
            worker.ready()

    def test_unsupported_feedback_and_history_stop_at_the_staging_boundary(self):
        for extra, source in [('feedback_pass = 0', SHADER), ('', SHADER + '// OriginalHistory1')]:
            self.preset.write_text(PASS + extra)
            self.shader.write_text(source)
            # Even a missing library must not be reached in these cases.
            with (self.subTest(extra=extra), closing(Presenter(
                    self.root.parent / 'missing.dll', *self.args[1:])) as worker,
                  self.assertRaisesRegex(ShaderError, 'temporal')):
                ready(worker)

    def test_automatic_reload_checks_the_sources_before_compiling(self):
        with closing(Presenter(*self.args)) as worker:
            ready(worker)
            digest = worker.fingerprint
        with closing(Presenter(*self.args, expected=digest)) as worker:
            ready(worker)
        self.shader.write_text(SHADER.replace('texture(Source, uv)', 'unknownColour'))
        for expected, reason in [(digest, 'changed'), ('', 'compile')]:
            with closing(Presenter(*self.args, expected=expected)) as worker, \
                    self.assertRaisesRegex(ShaderError, reason):
                ready(worker)
        self.shader.unlink()
        with closing(Presenter(*self.args)) as worker, self.assertRaisesRegex(ShaderError, 'missing'):
            ready(worker)

    def test_native_abort_and_stale_reply_do_not_reach_a_new_process(self):
        with closing(Presenter(*self.args)) as worker:
            ready(worker)
            worker.process.terminate()
            worker.process.join(3)
            with self.assertRaises(ShaderError):
                worker.render(self.image, self.image.size, 1)
        with closing(Presenter(*self.args)) as worker:
            ready(worker)
            with (patch.object(worker.pipe, 'poll', return_value=False) as poll,
                  self.assertRaisesRegex(ShaderError, 'timeout')):
                worker.render(self.image, self.image.size, 1)
            poll.assert_called_once_with(1)
            self.assertIsNone(worker.process)
        with closing(Presenter(*self.args)) as restarted:
            ready(restarted)
            self.assertTrue(restarted.render(self.image, self.image.size, 0).tobytes() == self.image.tobytes())

    @unittest.skipUnless(ROOT, 'set TEST_SLANG_ROOT for the local CRT presets')
    def test_aperture_and_progressive_royale_at_odd_width_resize_and_pause(self):
        if apple_software():
            self.skipTest('4K stress test needs GPU acceleration on macOS. The extracted app tests both presets.')
        for name in ('aperture', 'royale'):
            preset = Path(ROOT) / 'crt' / f'crt-{name}.slangp'
            with self.subTest(name=name), closing(Presenter(
                    DLL, ROOT, preset, self.image, (1195, 900), progressive=name == 'royale')) as worker:
                ready(worker)
                # Forced llvmpipe can take over a second to draw Royale at
                # 2160p. This checks pixels after resizing, including padding.
                render = worker.render
                if sys.platform == 'linux' and os.getenv('LIBGL_ALWAYS_SOFTWARE') == '1':
                    render = partial(render, timeout=10)
                first = render(self.image, (1195, 900), 0).convert('RGB').tobytes()
                for n, size in enumerate(((1195, 900), (2868, 2160), (1021, 769), (1434, 1080))):
                    before = render(self.image, size, n)
                    dib = render(self.image, size, n + 1, dib=True)
                    self.assertTrue(before.convert('RGB').tobytes() == read_bitmap(dib).tobytes())
                    render(Image.new('RGB', self.image.size), size, n + 1)
                    again = render(self.image, (1195, 900), n + 1).convert('RGB')
                    self.assertTrue(first == again.tobytes())
