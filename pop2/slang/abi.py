"""Private bindings to librashader 0.12.0, ABI 2 / API 5, Windows x64 only."""

import ctypes as C
import hashlib
import sys
from pathlib import Path

DLL_SHA256 = '1890f647c7fbe52d4cc591526db24367caca284996855c4565c6003c7e46f8cc'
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


class Runtime:
    def __init__(self, path):
        if sys.platform != 'win32' or C.sizeof(Handle) != 8:
            raise ShaderError('Expected Windows x64')
        path = Path(path)
        if not path.is_absolute():
            raise ShaderError('Provide an absolute path to the runtime')
        self.path = path.resolve(strict=True)
        if self.path.name.lower() != 'librashader.dll' or self.path.stat().st_size != 15157760:
            raise ShaderError('Expected the x64 Windows DLL from the 0.12.0 optimized archive')
        if hashlib.sha256(self.path.read_bytes()).hexdigest() != DLL_SHA256:
            raise ShaderError('Unexpected librashader binary')
        # LOAD_LIBRARY_SEARCH_SYSTEM32 only. Never search PATH, CWD or the preset tree.
        lib = self.library = C.CDLL(str(self.path), winmode=0x800)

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
