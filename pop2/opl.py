"""The OPL2 FM synthesizer of an AdLib or Sound Blaster card (Nuked OPL3).

vendor/nuked-opl3 holds the emulator and its build (tools/build_opl.py):
the vendored DLL on Windows, a library built from the same source on Linux
and macOS. It is used while importing the DOS music, never during play.
"""

import ctypes
import os
from pathlib import Path
import sys

import numpy as np

LIBRARY_DIR = Path(__file__).resolve().parents[1] / 'vendor' / 'nuked-opl3'
LIBRARY_NAME = ('pop2opl.dll' if sys.platform == 'win32' else
                'libpop2opl.dylib' if sys.platform == 'darwin' else 'libpop2opl.so')
INTERFACE = 1
_library = None


class OplUnavailable(RuntimeError):
    pass


def library_path():
    """The emulator library, or None. POP2_OPL names another copy."""
    candidates = [LIBRARY_DIR / LIBRARY_NAME]
    if os.environ.get('POP2_OPL'):
        candidates.insert(0, Path(os.environ['POP2_OPL']))
    return next((path for path in candidates if path.is_file()), None)


def load():
    global _library
    if _library is not None:
        return _library
    path = library_path()
    if path is None:
        hint = '' if sys.platform == 'win32' else '; build it with: python -m tools.build_opl'
        raise OplUnavailable(f'The OPL emulator is missing (vendor/nuked-opl3/{LIBRARY_NAME}){hint}')
    try:
        library = ctypes.CDLL(str(path))
    except OSError as error:
        raise OplUnavailable(f'The OPL emulator cannot be loaded: {error}') from error
    library.pop2_opl_version.restype = ctypes.c_int
    if library.pop2_opl_version() != INTERFACE:
        raise OplUnavailable(f'{path} is a different build; rebuild it with: python -m tools.build_opl')
    library.pop2_opl_render.restype = ctypes.c_int
    library.pop2_opl_render.argtypes = (
        ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32,
        ctypes.c_void_p, ctypes.c_uint32)
    _library = library
    return library


def available():
    try:
        load()
    except OplUnavailable:
        return False
    return True


def render(writes, frames, rate):
    """`frames` stereo frames (int16, shape (frames, 2)) of an OPL chip that
    receives `writes`, (frame, register, value) in ascending frames, each
    before that frame is generated."""
    library = load()
    times = np.ascontiguousarray([write[0] for write in writes], dtype=np.uint32)
    registers = np.ascontiguousarray([write[1] for write in writes], dtype=np.uint16)
    values = np.ascontiguousarray([write[2] for write in writes], dtype=np.uint8)
    if len(times) and (np.any(np.diff(times.astype(np.int64)) < 0)):
        raise ValueError('OPL writes must be in time order')
    output = np.zeros((frames, 2), dtype=np.int16)
    pointer = lambda array: array.ctypes.data if array.size else None
    if library.pop2_opl_render(rate, pointer(times), pointer(registers), pointer(values), len(times),
                               output.ctypes.data, frames):
        raise MemoryError('The OPL emulator ran out of memory')
    return output
