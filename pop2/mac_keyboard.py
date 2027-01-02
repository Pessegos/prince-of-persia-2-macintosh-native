"""Translate the Option shortcuts delivered by Aqua Tk, using the active layout."""

from copy import copy
import ctypes as C
from functools import lru_cache


@lru_cache(maxsize=1)
def _carbon():
    carbon = C.CDLL('/System/Library/Frameworks/Carbon.framework/Carbon')
    carbon.TISCopyCurrentASCIICapableKeyboardLayoutInputSource.restype = C.c_void_p
    carbon.TISGetInputSourceProperty.argtypes = [C.c_void_p, C.c_void_p]
    carbon.TISGetInputSourceProperty.restype = C.c_void_p
    carbon.CFDataGetBytePtr.argtypes = [C.c_void_p]
    carbon.CFDataGetBytePtr.restype = C.c_void_p
    carbon.CFRelease.argtypes = [C.c_void_p]
    carbon.CFRelease.restype = None
    carbon.LMGetKbdType.restype = C.c_uint8
    carbon.UCKeyTranslate.argtypes = [
        C.c_void_p, C.c_uint16, C.c_uint16, C.c_uint32, C.c_uint32, C.c_uint32,
        C.POINTER(C.c_uint32), C.c_uint32, C.POINTER(C.c_uint32), C.POINTER(C.c_uint16)]
    return carbon, C.c_void_p.in_dll(carbon, 'kTISPropertyUnicodeKeyLayoutData')


def shortcut_letter(virtual):
    """Ask the current layout what this key types without Option or Shift."""
    try:
        carbon, prop = _carbon()
        # A non-Latin input method can still use the layout for ASCII shortcuts.
        source = carbon.TISCopyCurrentASCIICapableKeyboardLayoutInputSource()
        if not source:
            return None
        try:
            data = carbon.TISGetInputSourceProperty(source, prop)
            layout = data and carbon.CFDataGetBytePtr(data)
            if not layout:
                return None
            chars = (C.c_uint16 * 4)()
            dead, count = C.c_uint32(), C.c_uint32()
            # kUCKeyActionDown, no modifiers, kUCKeyTranslateNoDeadKeysMask.
            status = carbon.UCKeyTranslate(layout, virtual, 0, 0, carbon.LMGetKbdType(), 1,
                                           C.byref(dead), len(chars), C.byref(count), chars)
            if status == 0 and count.value == 1:
                letter = chr(chars[0])
                if letter.isascii() and letter.isalpha():
                    return letter.lower()
        finally:
            carbon.CFRelease(source)
    except (AttributeError, OSError, ValueError):
        pass
    return None


def aqua_event(event, held, *, pressed, text=False):
    """Match key-up even when a modifier or the open menu changed first."""
    event = copy(event)
    # Mod4 is Fn here. In particular a Mac keyboard can require Fn for F8.
    event.state = getattr(event, 'state', 0)
    if event.keysym.startswith('F') and event.keysym[1:].isdigit():
        event.state &= ~0x40
    if pressed and event.state & 8:
        if not text or event.keysym.lower() not in ('a', 'c', 'v', 'x'):
            return None  # Command belongs to the system.
        # Native editing shortcuts have the same meaning as Ctrl in the menus.
        event.state = (event.state & ~8) | 4
    code = getattr(event, 'keycode', None)
    # Aqua Tk's MacKeycode puts the virtual key in the top byte. The rest
    # can change between down and up (the character and the modifier index).
    virtual = (code >> 24) & 255 if isinstance(code, int) and code else 255
    if virtual in held:
        event.keysym, event.keycode = held[virtual]
        if not pressed:
            del held[virtual]
    elif pressed and virtual < 128:
        if not text and event.state & 0x10 and virtual <= 50:
            event.keysym = shortcut_letter(virtual) or event.keysym
        held[virtual] = event.keysym, code
    return event
