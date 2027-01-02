"""Small read-only queries for the native macOS desktop used by Aqua Tk."""

import ctypes as C
from functools import lru_cache
import threading


class Point(C.Structure):
    _fields_ = [('x', C.c_double), ('y', C.c_double)]


@lru_cache(maxsize=1)
def _graphics():
    cg = C.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cg.CGGetDisplaysWithPoint.argtypes = [Point, C.c_uint32, C.POINTER(C.c_uint32),
                                         C.POINTER(C.c_uint32)]
    cg.CGDisplayCopyDisplayMode.argtypes = [C.c_uint32]
    cg.CGDisplayCopyDisplayMode.restype = C.c_void_p
    cg.CGDisplayModeGetRefreshRate.argtypes = [C.c_void_p]
    cg.CGDisplayModeGetRefreshRate.restype = C.c_double
    cg.CGDisplayModeRelease.argtypes = [C.c_void_p]
    cg.CGDisplayModeRelease.restype = None
    return cg


@lru_cache(maxsize=1)
def _objc():
    lib = C.CDLL('/usr/lib/libobjc.A.dylib')
    lib.objc_getClass.argtypes = [C.c_char_p]
    lib.objc_getClass.restype = C.c_void_p
    lib.sel_registerName.argtypes = [C.c_char_p]
    lib.sel_registerName.restype = C.c_void_p
    lib.object_getClass.argtypes = [C.c_void_p]
    lib.object_getClass.restype = C.c_void_p
    lib.class_respondsToSelector.argtypes = [C.c_void_p, C.c_void_p]
    lib.class_respondsToSelector.restype = C.c_bool
    return lib


def _read(receiver, selector, result=C.c_ulong):
    """Zero-argument AppKit getters. Aqua has already loaded AppKit."""
    if not receiver or threading.current_thread() is not threading.main_thread():
        return None
    lib = _objc()
    sel = lib.sel_registerName(selector)
    if not lib.class_respondsToSelector(lib.object_getClass(receiver), sel):
        return None
    send = C.CFUNCTYPE(result, C.c_void_p, C.c_void_p)(('objc_msgSend', lib))
    return send(receiver, sel)


def lock_lights():
    flags = _read(_objc().objc_getClass(b'NSEvent'), b'modifierFlags')
    if flags is None:
        return None
    # The Mac keypad is numeric. AppKit only has a toggle for Caps Lock.
    return frozenset(('NUM', 'CAPS') if flags & (1 << 16) else ('NUM',))


def refresh_rate(root):
    """Use the selected mode. Adaptive displays may report no fixed rate."""
    cg = _graphics()
    point = Point(root.winfo_rootx() + root.winfo_width() / 2,
                  root.winfo_rooty() + root.winfo_height() / 2)
    display, count = C.c_uint32(), C.c_uint32()
    if cg.CGGetDisplaysWithPoint(point, 1, C.byref(display), C.byref(count)) == 0 and count.value:
        mode = cg.CGDisplayCopyDisplayMode(display.value)
        if mode:
            try:
                hz = cg.CGDisplayModeGetRefreshRate(mode)
                if hz > 0:
                    return hz
            finally:
                cg.CGDisplayModeRelease(mode)
    # mainScreen follows the key window, including on an external monitor.
    screen = _read(_objc().objc_getClass(b'NSScreen'), b'mainScreen', C.c_void_p)
    return _read(screen, b'maximumFramesPerSecond') or 0
