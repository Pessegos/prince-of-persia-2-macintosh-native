"""An isolated GL context, with explicit frame numbers and synchronous readback."""

import ctypes as C
import logging
import sys
from threading import get_ident

import moderngl as gl

from pop2.display_gl import VERTEX

from .abi import API, Frame, Handle, Loader, Options, ShaderError, Texture

LOG = logging.getLogger(__name__)

# Preserve the preset's fragment coordinates. Flip only after it has finished.
DIB = """
#version 330
uniform sampler2D result;
out vec4 color;
void main() {
    ivec2 at = ivec2(gl_FragCoord.xy);
    at.y = textureSize(result, 0).y - at.y - 1;
    color = vec4(texelFetch(result, at, 0).bgr, 1.);
}
"""


def standalone_context():
    """Prefer current desktop GLSL for third-party passes, retaining the 3.3 floor.

    WGL may supply exactly the requested version. A 3.3 context hides newer
    operations such as textureGather and packHalf2x16 even on a recent card.
    """
    if sys.platform == 'linux':
        # A frozen worker can pair Ubuntu 22.04's libX11 with a much newer
        # host Mesa. Initialise Xlib threading before GLX opens the display.
        try:
            C.CDLL('libX11.so.6').XInitThreads()
        except OSError:
            LOG.debug('Xlib unavailable', exc_info=True)
    for version in ((410,) if sys.platform == 'darwin' else (460, 420, 400)):
        try:
            return gl.create_standalone_context(require=version)
        except Exception:  # glcontext raises provider-specific creation errors
            LOG.debug('OpenGL %s unavailable in shader worker', version, exc_info=True)
    return gl.create_standalone_context(require=330)


def _texture_storage(loader):
    """Allocate the levels needed by librashader's GL3 FBOs and lookup tables.

    Apple exposes core GL 4.1. glTexStorage2D only became core in 4.2.
    These textures are allocated once, with no pixel unpack buffer bound.
    The level cap keeps a one-level texture complete with a mipmap sampler.
    """
    integer = C.c_int32
    image = C.CFUNCTYPE(None, *([integer] * 8), C.c_void_p)(loader('glTexImage2D'))
    parameter = C.CFUNCTYPE(None, integer, integer, integer)(loader('glTexParameteri'))
    integer_formats = {
        0x8231, 0x8232, 0x8233, 0x8234, 0x8235, 0x8236,  # R
        0x8237, 0x8238, 0x8239, 0x823A, 0x823B, 0x823C,  # RG
        0x8D70, 0x8D76, 0x8D7C, 0x8D82, 0x8D88, 0x8D8E, 0x906F,  # RGBA
    }

    @C.CFUNCTYPE(None, integer, integer, integer, integer, integer)
    def allocate(target, levels, fmt, width, height):
        layout = 0x8D99 if fmt in integer_formats else 0x1908  # RGBA_INTEGER or RGBA
        for level in range(levels):
            image(target, level, fmt, width, height, 0, layout, 0x1401, None)
            width, height = max(1, width // 2), max(1, height // 2)
        parameter(target, 0x813D, levels - 1)  # GL_TEXTURE_MAX_LEVEL

    return allocate


class Chain:
    def __init__(self, runtime, preset, *, progressive=False):
        self.owner = get_ident()
        self.api = runtime
        self.handle = Handle()
        self.source = self.target = self.output = self.bitmap = None
        self.snapshot = preset
        self.ctx = standalone_context()
        try:
            with self.ctx:
                self._load(preset.preset)
                passes = C.c_uint32()
                runtime.check(runtime.count(self.handle, passes))
                if passes.value != len(preset.scales):
                    raise ShaderError('Incomplete filter chain')
                if progressive:
                    name = b'interlace_detect_toggle'
                    value = C.c_float()
                    runtime.check(runtime.set(self.handle, name, 0.0))
                    runtime.check(runtime.get(self.handle, name, value))
                    if value.value != 0:
                        raise ShaderError('Progressive override failed')
                self._check_gl()
                program = self.ctx.program(vertex_shader=VERTEX, fragment_shader=DIB)
                program['result'] = 0
                self.blit = self.ctx.vertex_array(program, [])
                self.default = self.ctx.detect_framebuffer(0)
                self.options = Frame(API, False, 1, 0, 1, 1, 0, 1, 0, 0, 200)
        except BaseException:
            self.close()
            raise

    def _load(self, path):
        preset = Handle()
        api = self.api
        loader = self.ctx.mglo._context.load_opengl_function
        # Some GL loaders return a non-null stub even for unsupported calls.
        # The driver stores the callback address for later resizes as well.
        storage = None
        if self.ctx.version_code < 420 and 'GL_ARB_texture_storage' not in self.ctx.extensions:
            self._allocate = _texture_storage(loader)
            storage = C.cast(self._allocate, Handle).value

        def resolve(name):
            if storage and name == b'glTexStorage2D':
                return storage
            return loader(name.decode('ascii')) or None

        callback = Loader(resolve)
        # Zero asks librashader to select the GLSL version of this context.
        opts = Options(API, 0, False, False, True)
        try:
            api.check(api.preset(str(path).encode('utf-8'), None, None, preset))
            api.check(api.create(preset, callback, opts, self.handle))
        finally:
            # create takes ownership and nulls the preset, even on a compile error.
            if preset:
                api.check(api.free_preset(preset))

    def _check_gl(self):
        error = self.ctx.error
        if error != 'GL_NO_ERROR':
            raise ShaderError(error)

    def _check_thread(self):
        if get_ident() != self.owner:
            raise ShaderError('Use and close the chain on its creator thread')

    def _resize(self, source_size, size):
        if self.source is None or self.source.size != source_size:
            if self.source is not None:
                self.source.release()
            self.source = self.ctx.texture(source_size, 4)
            # librashader binds mip-filtering samplers even at level zero.
            # An incomplete texture would sample as opaque black.
            self.source.build_mipmaps(0, 0)
        if self.target is None or self.target.size != size:
            if self.target is not None:
                # ModernGL restores its last bound FBO when allocating another.
                # Never leave it pointing at a deleted output on a resize.
                self.default.use()
                self.output.release()
                self.target.release()
                if self.bitmap:
                    self.bitmap.color_attachments[0].release()
                    self.bitmap.release()
                    self.bitmap = None
            self.target = self.ctx.texture(size, 4)
            self.target.build_mipmaps(0, 0)
            self.output = self.ctx.framebuffer(self.target)

    def render(self, rgba, size, number, destination, *, dib, video=None):
        self._check_thread()
        if not self.handle:
            raise ShaderError('Chain closed')
        source_size = (510, 384)
        self.snapshot.check_size(source_size, size)
        stride = (3 * size[0] + 3) & ~3 if dib else 4 * size[0]
        if destination.readonly or not destination.c_contiguous or destination.nbytes < stride * size[1]:
            raise ValueError('Insufficient space for the output')
        with self.ctx:
            self._resize(source_size, size)
            self._check_gl()
            self.source.write(rgba)
            self.api.check(self.api.frame(self.handle, number, Texture.from_gl(self.source),
                                          Texture.from_gl(self.target), None, None, self.options))
            self._check_gl()
            if video is not None:
                video.read(self.ctx, self.target, destination)
            elif dib:
                if self.bitmap is None:
                    self.bitmap = self.ctx.framebuffer(self.ctx.texture(size, 4))
                self.ctx.clear_samplers(0, 1)
                self.target.use(0)
                self.bitmap.use()
                self.blit.render(vertices=3)
                self.bitmap.read_into(destination, components=3, alignment=4)
            else:
                self.output.read_into(destination, components=4, alignment=4)
            self._check_gl()

    def close(self):
        self._check_thread()
        if self.ctx is None:
            return
        try:
            with self.ctx:
                if self.handle:
                    self.api.check(self.api.free(self.handle))
                if self.bitmap is not None:
                    self.bitmap.color_attachments[0].release()
                    self.bitmap.release()
                for obj in (self.output, self.target, self.source):
                    if obj is not None:
                        obj.release()
        finally:
            self.ctx.release()
            self.ctx = None
