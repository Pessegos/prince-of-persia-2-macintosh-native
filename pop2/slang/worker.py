"""Disposable OpenGL worker for a single local Slang preset.

The first complete frame is part of startup. Only the child loads native code.
Control messages use a bounded byte protocol, never unpickled responses.
"""

from contextlib import ExitStack, closing
from multiprocessing import get_context
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path
from struct import Struct
from tempfile import TemporaryDirectory
from threading import get_ident
from time import monotonic

from PIL import Image

from pop2.bitmap_presenter import DibFrame

from .abi import Runtime, ShaderError
from .preset import MAX_PIXELS, TemporalPreset, dimensions, snapshot

SOURCE = (510, 384)
OFFSET = SOURCE[0] * SOURCE[1] * 4
# A padded 24-bit row never exceeds the length of a 32-bit row.
CAPACITY = OFFSET + 4 * MAX_PIXELS
REQUEST = Struct('<HHI?')


def _serve(connection, name, staging, library, root, preset, progressive, expected, size, packing):
    with connection, closing(SharedMemory(name)) as shared, ExitStack() as lifetime:
        try:
            reason = 'preset'
            with snapshot(root, preset, parent=staging) as spec:
                if spec.temporal:
                    raise TemporalPreset('Temporal presets are excluded')
                reason = 'size'
                spec.check_size(SOURCE, size)
                if expected and spec.fingerprint != expected:
                    reason = 'changed'
                    raise ShaderError('Preset files changed since the last preview')
                reason = 'runtime'
                from .renderer import Chain
                runtime = Runtime(library)
                reason = 'compile'
                chain = Chain(runtime, spec, progressive=progressive)
                lifetime.callback(chain.close)

            reason = 'draw'
            rgba = lifetime.enter_context(shared.buf[:OFFSET])
            target = lifetime.enter_context(shared.buf[OFFSET:])
            video = None
            if packing:
                from pop2.clip_planes import VideoPlanes
                video = VideoPlanes(packing)
            chain.render(rgba, size, 0, target, dib=False, video=video)
            connection.send_bytes(b'ready ' + spec.fingerprint.encode('ascii'))
            while True:
                command = connection.recv_bytes(REQUEST.size)
                if not command:
                    return
                w, h, number, dib = REQUEST.unpack(command)
                chain.render(rgba, (w, h), number, target, dib=dib, video=video)
                connection.send_bytes(b'ok')
        except (BrokenPipeError, EOFError):
            return
        except Exception as exc:  # noqa: BLE001 - report the failed stage across the process boundary
            if isinstance(exc, FileNotFoundError) and reason == 'preset':
                reason = 'missing'
            elif isinstance(exc, TemporalPreset):
                reason = 'temporal'
            # Keep diagnostics in the probe, not the worker protocol or normal play.
            import os
            if os.environ.get('POP2_SLANG_DEBUG') == '1':
                import logging
                logging.getLogger(__name__).warning('Slang worker failed during %s: %s', reason, exc)
            connection.send_bytes(reason.encode('ascii'))


class Presenter:
    """Start asynchronously. Poll ready() while the last good mode is visible."""

    def __init__(self, library, root, preset, source, size, *, progressive=False, expected='', packing=None):
        dimensions(size)
        self.video_size = None
        if packing:
            from pop2.clip_planes import byte_count
            self.video_size = size
            self.video_bytes = byte_count(size, packing)
        library, root, preset = Path(library), Path(root), Path(preset)
        if not library.is_absolute() or library.resolve().is_relative_to(root.resolve()):
            raise ShaderError('runtime')
        self.owner = get_ident()
        self.fingerprint = ''
        self.borrowed = None
        self.started = monotonic()
        context = get_context('spawn')
        with ExitStack() as resources:
            # Even a native abort or cancellation during compilation leaves
            # cleanup of the staged files to the parent.
            self.staging = resources.enter_context(TemporaryDirectory(prefix='slang-worker-'))
            self.mapping = SharedMemory(create=True, size=CAPACITY)
            resources.callback(self.mapping.unlink)
            resources.callback(self.mapping.close)
            self._upload(source)
            self.pipe, child = context.Pipe()
            resources.enter_context(self.pipe)
            with child:
                args = (child, self.mapping.name, self.staging, library, root, preset,
                        progressive, expected, size, packing)
                self.process = context.Process(target=_serve, daemon=True, args=args)
                self.process.start()
            self.resources = resources.pop_all()

    def _thread(self):
        if self.owner != get_ident():
            raise ShaderError('Use this presenter on the owning thread')

    def _upload(self, source):
        if source.size != SOURCE:
            raise ValueError('Expected native raster')
        if source.mode != 'RGBA':
            source = source.convert('RGBA')
        self.mapping.buf[:OFFSET] = source.tobytes()

    def _reply(self):
        try:
            return self.pipe.recv_bytes(128)
        except (EOFError, OSError) as exc:
            raise ShaderError('lost') from exc

    def ready(self, *, timeout=30):
        self._thread()
        if self.process is None:
            raise ShaderError('lost')
        if not self.fingerprint:
            if not self.pipe.poll():
                if monotonic() - self.started > timeout:
                    raise ShaderError('timeout')
                return False
            reply = self._reply()
            if len(reply) != 70 or not reply.startswith(b'ready '):
                raise ShaderError(reply.decode('ascii', errors='replace'))
            self.fingerprint = reply[6:].decode('ascii')
        if not self.process.is_alive():
            raise ShaderError('lost')
        return True

    def _release_rows(self):
        if self.borrowed is not None:
            self.borrowed.release()
            self.borrowed = None

    def render(self, source, size, number, *, dib=False, timeout=1):
        """Return owned video planes, RGBA or BGR rows borrowed until the next render/close.

        CanvasBitmap.present copies borrowed DIB rows immediately on the same thread.
        """
        self._thread()
        dimensions(size)
        if self.video_size and (self.video_size != size or dib):
            raise ValueError('Cannot change a video stream mid-clip')
        if not self.ready():
            raise ShaderError('busy')
        self._release_rows()
        self._upload(source)
        w, h = size
        try:
            self.pipe.send_bytes(REQUEST.pack(w, h, number & 0xffffffff, dib))
            if not self.pipe.poll(timeout):
                raise ShaderError('timeout')
            if self._reply() != b'ok':
                raise ShaderError('draw')
        except (OSError, EOFError, ShaderError):
            # A late reply must never be treated as the next completed frame.
            self.close()
            raise
        if self.video_size:
            # The pipe can still be writing this picture when the next one arrives.
            with self.mapping.buf[OFFSET:OFFSET + self.video_bytes] as data:
                return data.tobytes()
        if dib:
            count = ((w * 3 + 3) & ~3) * h
            self.borrowed = self.mapping.buf[OFFSET:OFFSET + count].toreadonly()
            return DibFrame(size, self.borrowed)
        with self.mapping.buf[OFFSET:OFFSET + w*h*4] as view:
            image = Image.frombytes('RGBA', size, view)
        # Presets process the opaque game raster, never the UI's alpha mask.
        image.putalpha(255)
        return image

    def close(self, *, defer=None):
        """Detach immediately. An interactive caller may defer the final join."""
        self._thread()
        process = self.process
        if process is None:
            return
        self.process = None
        self._release_rows()

        def finish():
            try:
                if process.is_alive() and self.fingerprint:
                    try:
                        self.pipe.send_bytes(b'')
                    except OSError:
                        pass
                    process.join(.15)
                if process.is_alive():
                    process.terminate()
                process.join()
                process.close()
            finally:
                self.resources.close()

        if defer is None:
            finish()
        else:
            defer(finish)
