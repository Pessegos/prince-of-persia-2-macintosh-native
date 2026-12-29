"""Private bindings to the verified librashader 0.12.0, ABI 2 / API 5."""

import ctypes as C
import hashlib
import sys
from pathlib import Path

from . import default_paths

# Release builds ship the OpenGL-only DLL. Existing source installations
# may keep using the upstream optimized Windows archive.
OPENGL_SIZE = 11656704
OPENGL_SHA256 = 'fb313f54e824c76803426269937cc88aa2c67ce9ca7cc9bb3a9db5d42e227673'
UPSTREAM_SHA256 = '1890f647c7fbe52d4cc591526db24367caca284996855c4565c6003c7e46f8cc'
RUNTIMES = {OPENGL_SIZE: OPENGL_SHA256, 15157760: UPSTREAM_SHA256}
API = 5
GL_RGBA8 = 0x8058
Handle = C.c_void_p
Ref = C.POINTER(Handle)
Loader = C.CFUNCTYPE(Handle, C.c_char_p)


class Options(C.Structure):
    _fields_ = [('version', C.c_size_t), ('glsl', C.c_uint16), ('dsa', C.c_bool),
                ('no_mipmaps', C.c_bool), ('disable_cache', C.c_bool)]


class Texture(C.Structure):
    _fields_ = [(name, C.c_uint32) for name in ('handle', 'format', 'width', 'height')]

    @classmethod
    def from_gl(cls, texture):
        return cls(texture.glo, GL_RGBA8, *texture.size)


class Frame(C.Structure):
    _fields_ = [('version', C.c_size_t), ('clear_history', C.c_bool),
                ('direction', C.c_int32), ('rotation', C.c_uint32),
                ('total', C.c_uint32), ('current', C.c_uint32),
                ('aspect', C.c_float), ('fps', C.c_float), ('delta', C.c_uint32),
                ('space', C.c_uint32), ('nits', C.c_float), ('gamut', C.c_uint32),
                ('gyro', C.c_float * 3), ('accel', C.c_float * 3), ('rest', C.c_float * 3)]


class ShaderError(RuntimeError):
    pass


def _unix_digest(library):
    # Never read the pin from a shader, preferences or an override location.
    # Packaged builds freeze the digest into the executable's Python archive.
    if getattr(sys, 'frozen', False):
        from pop2_slang_build import RUNTIME_SHA256
        return RUNTIME_SHA256
    return library.with_suffix(library.suffix + '.sha256').read_text('ascii').strip()


class Runtime:
    def __init__(self, path):
        defaults = default_paths()
        if not defaults or C.sizeof(Handle) != 8:
            raise ShaderError('Expected a supported 64-bit platform')
        path = Path(path)
        if not path.is_absolute():
            raise ShaderError('Provide an absolute path to the runtime')
        self.path = path.resolve(strict=True)
        windows = sys.platform == 'win32'
        if self.path.name.lower() != defaults[0].name:
            raise ShaderError('Unexpected librashader filename')
        expected = RUNTIMES.get(self.path.stat().st_size) if windows else _unix_digest(defaults[0])
        if not expected or self.path.stat().st_size > 64 * 1024**2:
            raise ShaderError('Expected a supported librashader 0.12.0 library')
        if hashlib.sha256(self.path.read_bytes()).hexdigest() != expected:
            raise ShaderError('Unexpected librashader binary')
        # LOAD_LIBRARY_SEARCH_SYSTEM32 on Windows. Local symbols on Unix.
        lib = self.library = (C.CDLL(str(self.path), winmode=0x800) if windows
                              else C.CDLL(str(self.path), mode=C.RTLD_LOCAL))

        def bind(name, result, *args):
            routine = getattr(lib, 'libra_' + name)
            routine.restype, routine.argtypes = result, args
            return routine

        self.abi = bind('instance_abi_version', C.c_size_t)()
        self.api = bind('instance_api_version', C.c_size_t)()
        if (self.abi, self.api) != (2, API):
            raise ShaderError(f'Unsupported ABI/API {self.abi}/{self.api}')
        self.write = bind('error_write', C.c_int32, Handle, Ref)
        self.release_string = bind('error_free_string', C.c_int32, Ref)
        self.release_error = bind('error_free', C.c_int32, Ref)
        self.preset = bind('preset_create_with_options', Handle, C.c_char_p, Handle, Handle, Ref)
        self.free_preset = bind('preset_free', Handle, Ref)
        self.create = bind('gl_filter_chain_create', Handle, Ref, Loader, C.POINTER(Options), Ref)
        self.frame = bind('gl_filter_chain_frame', Handle, Ref, C.c_size_t, Texture, Texture,
                          Handle, Handle, C.POINTER(Frame))
        self.free = bind('gl_filter_chain_free', Handle, Ref)
        self.set = bind('gl_filter_chain_set_param', Handle, Ref, C.c_char_p, C.c_float)
        self.get = bind('gl_filter_chain_get_param', Handle, Ref, C.c_char_p, C.POINTER(C.c_float))
        self.count = bind('gl_filter_chain_get_active_pass_count', Handle, Ref, C.POINTER(C.c_uint32))

    def check(self, error):
        if not error:
            return
        ref, msg = Handle(error), Handle()
        try:
            if self.write(ref, C.byref(msg)) or not msg:
                raise ShaderError('Unknown librashader error')
            raise ShaderError(C.string_at(msg).decode('utf-8', errors='replace')[:2000])
        finally:
            if msg:
                self.release_string(C.byref(msg))
            self.release_error(C.byref(ref))
