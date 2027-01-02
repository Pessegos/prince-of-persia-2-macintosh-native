"""Read the X11/XWayland display and keyboard without touching Tk's connection."""

import atexit
import ctypes as C
from functools import lru_cache
import os


@lru_cache(maxsize=1)
def _connection():
    if not os.environ.get('DISPLAY'):
        raise OSError('No X display')
    x = C.CDLL('libX11.so.6')
    x.XOpenDisplay.argtypes = [C.c_char_p]
    x.XOpenDisplay.restype = C.c_void_p
    x.XCloseDisplay.argtypes = [C.c_void_p]
    x.XDefaultRootWindow.argtypes = [C.c_void_p]
    x.XDefaultRootWindow.restype = C.c_ulong
    display = x.XOpenDisplay(None)
    if not display:
        raise OSError('Cannot open X display')
    # Both queries run on the Tk thread. Keep one connection for the polls
    # instead of opening a new socket on every scroll or keyboard update.
    atexit.register(x.XCloseDisplay, display)
    return x, display


@lru_cache(maxsize=1)
def _indicators():
    x, display = _connection()
    x.XInternAtom.argtypes = [C.c_void_p, C.c_char_p, C.c_int]
    x.XInternAtom.restype = C.c_ulong
    x.XkbGetNamedIndicator.argtypes = [
        C.c_void_p, C.c_ulong, C.POINTER(C.c_int), C.POINTER(C.c_int), C.c_void_p, C.c_void_p]
    x.XkbGetIndicatorState.argtypes = [C.c_void_p, C.c_uint, C.POINTER(C.c_uint)]
    masks = {}
    # XKB names, not an assumed order of the keyboard's LEDs.
    for light, name in (('NUM', b'Num Lock'), ('CAPS', b'Caps Lock'), ('SCRL', b'Scroll Lock')):
        atom = x.XInternAtom(display, name, 1)
        index = C.c_int()
        if atom and x.XkbGetNamedIndicator(display, atom, C.byref(index), None, None, None):
            if 0 <= index.value < 32:
                masks[light] = 1 << index.value
    return masks


def lock_lights():
    x, display = _connection()
    masks = _indicators()
    state = C.c_uint()
    if masks and x.XkbGetIndicatorState(display, 0x100, C.byref(state)) == 0:  # XkbUseCoreKbd
        return frozenset(name for name, mask in masks.items() if state.value & mask)
    return None


class Mode(C.Structure):
    # XRRModeInfo. XIDs, Time and mode flags are unsigned long.
    _fields_ = [('id', C.c_ulong), ('width', C.c_uint), ('height', C.c_uint),
                ('dot_clock', C.c_ulong), ('h_start', C.c_uint), ('h_end', C.c_uint),
                ('h_total', C.c_uint), ('h_skew', C.c_uint), ('v_start', C.c_uint),
                ('v_end', C.c_uint), ('v_total', C.c_uint), ('name', C.c_void_p),
                ('name_length', C.c_uint), ('flags', C.c_ulong)]

    def rate(self):
        if not self.h_total or not self.v_total:
            return 0
        hz = self.dot_clock / (self.h_total * self.v_total)
        if self.flags & 0x10:  # RR_Interlace
            hz *= 2
        if self.flags & 0x20:  # RR_DoubleScan
            hz /= 2
        return hz


class Resources(C.Structure):
    _fields_ = [('time', C.c_ulong), ('config_time', C.c_ulong),
                ('ncrtc', C.c_int), ('crtcs', C.POINTER(C.c_ulong)),
                ('noutput', C.c_int), ('outputs', C.c_void_p),
                ('nmode', C.c_int), ('modes', C.POINTER(Mode))]


class Crtc(C.Structure):
    # Only the prefix of the XRRCrtcInfo allocated by XRandR is read.
    _fields_ = [('time', C.c_ulong), ('x', C.c_int), ('y', C.c_int),
                ('width', C.c_uint), ('height', C.c_uint), ('mode', C.c_ulong)]


@lru_cache(maxsize=1)
def _randr():
    _, display = _connection()
    rr = C.CDLL('libXrandr.so.2')
    rr.XRRQueryVersion.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
    major, minor = C.c_int(), C.c_int()
    if (not rr.XRRQueryVersion(display, C.byref(major), C.byref(minor))
            or (major.value, minor.value) < (1, 3)):
        return None
    rr.XRRGetScreenResourcesCurrent.argtypes = [C.c_void_p, C.c_ulong]
    rr.XRRGetScreenResourcesCurrent.restype = C.POINTER(Resources)
    rr.XRRGetCrtcInfo.argtypes = [C.c_void_p, C.POINTER(Resources), C.c_ulong]
    rr.XRRGetCrtcInfo.restype = C.POINTER(Crtc)
    rr.XRRFreeCrtcInfo.argtypes = [C.POINTER(Crtc)]
    rr.XRRFreeCrtcInfo.restype = None
    rr.XRRFreeScreenResources.argtypes = [C.POINTER(Resources)]
    rr.XRRFreeScreenResources.restype = None
    return rr


def refresh_rate(root):
    """Choose the active mode covering the largest part of the window."""
    x, display = _connection()
    rr = _randr()
    if not rr:
        return 0
    left, top = root.winfo_rootx(), root.winfo_rooty()
    right, bottom = left + root.winfo_width(), top + root.winfo_height()
    resources = rr.XRRGetScreenResourcesCurrent(display, x.XDefaultRootWindow(display))
    if not resources:
        return 0
    try:
        screen = resources.contents
        largest = selected = 0
        for i in range(screen.ncrtc):
            info = rr.XRRGetCrtcInfo(display, resources, screen.crtcs[i])
            if not info:
                continue
            try:
                crtc = info.contents
                width = min(right, crtc.x + crtc.width) - max(left, crtc.x)
                height = min(bottom, crtc.y + crtc.height) - max(top, crtc.y)
                if crtc.mode and width > 0 and height > 0 and width * height > largest:
                    largest, selected = width * height, crtc.mode
            finally:
                rr.XRRFreeCrtcInfo(info)
        for i in range(screen.nmode):
            if screen.modes[i].id == selected:
                return screen.modes[i].rate()
        return 0
    finally:
        rr.XRRFreeScreenResources(resources)
