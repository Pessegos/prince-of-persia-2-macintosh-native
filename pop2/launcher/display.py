"""Fit the harbour and the game sharing its window to the active monitor."""

from contextlib import contextmanager
import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import sys
from tkinter import TclError

from pop2.display_refresh import windows_display_refresh


@contextmanager
def native_pixels():
    """Use physical pixels for this Tk session, including its borrowed game window."""
    previous = None
    if sys.platform == "win32":
        try:
            change = ctypes.WinDLL("user32").SetThreadDpiAwarenessContext
            change.argtypes = [ctypes.c_void_p]
            change.restype = ctypes.c_void_p
            previous = change(-4)  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        except (AttributeError, OSError):
            pass
    try:
        yield
    finally:
        if previous:
            change(previous)


@dataclass(frozen=True)
class WorkArea:
    left: int
    top: int
    right: int
    bottom: int
    dpi: int = 96
    frame_width: int = 16
    frame_height: int = 39

    def fit(self, width=960, height=600, *, origin=None):
        """Tk geometry specifies the inner size and the outer frame's position."""
        margin = round(4 * self.dpi / 96)
        available_w = self.right - self.left - self.frame_width
        available_h = self.bottom - self.top - self.frame_height
        if (width, height) == (960, 600):
            # Keep the entire 480 x 300 desktop, even on small displays.
            units = max(1, min(round(120 * self.dpi / 96),
                               (available_w - 2 * margin) // 8,
                               (available_h - 2 * margin) // 5))
            w, h = 8 * units, 5 * units
        else:
            scale = min(self.dpi / 96, (available_w - 2 * margin) / width,
                        (available_h - 2 * margin) / height)
            w, h = max(1, round(width * scale)), max(1, round(height * scale))
        if origin is None:
            x = self.left + max(0, (available_w - w) // 2)
            y = self.top + max(0, (available_h - h) // 2)
        else:
            # Keep the dragged position when moving between displays.
            x = max(self.left, min(origin[0], self.left + available_w - w))
            y = max(self.top, min(origin[1], self.top + available_h - h))
        # A leading '+' keeps negative coordinates absolute on left/top monitors.
        return (w, h), f"{w}x{h}+{x}+{y}"


def work_area(root):
    if sys.platform == "win32":
        try:
            display = windows_display_refresh()
            hwnd = root.winfo_id()
            info = display.monitor_info(hwnd)
            if info is not None:
                work = info.work
                if work.right > work.left and work.bottom > work.top:
                    return _windows_area(display.user, hwnd, work)
        except (OSError, RuntimeError, TclError):
            pass
    return WorkArea(0, 0, root.winfo_screenwidth(), max(1, root.winfo_screenheight() - 48))


def _windows_area(user, hwnd, rect):
    bounds = rect.left, rect.top, rect.right, rect.bottom
    try:
        user.GetDpiForWindow.argtypes = [wintypes.HWND]
        user.GetDpiForWindow.restype = wintypes.UINT
        dpi = user.GetDpiForWindow(hwnd) or 96
        adjust = user.AdjustWindowRectExForDpi
        adjust.argtypes = [ctypes.POINTER(wintypes.RECT), wintypes.DWORD, wintypes.BOOL,
                           wintypes.DWORD, wintypes.UINT]
        frame = wintypes.RECT()
        if adjust(ctypes.byref(frame), 0x00CF0000, False, 0, dpi):  # WS_OVERLAPPEDWINDOW
            return WorkArea(*bounds, dpi, frame.right - frame.left, frame.bottom - frame.top)
    except (AttributeError, OSError):
        pass
    return WorkArea(*bounds)
