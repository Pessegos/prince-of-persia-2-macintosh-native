"""Opaque Windows bitmap presentation for high-refresh fullscreen scenes."""

from typing import NamedTuple

from PIL import ImageWin


class DibFrame(NamedTuple):
    """Bottom-up BGR bytes with each scanline padded to a multiple of four."""
    size: tuple[int, int]
    pixels: bytes | memoryview


class CanvasBitmap:
    def __init__(self, canvas):
        self.canvas = canvas
        self.bitmap = None
        self.position = (0, 0)
        self.after_id = None

    def present(self, frame, position):
        if self.bitmap is None or self.bitmap.size != frame.size:
            self.bitmap = ImageWin.Dib("RGB", frame.size)
        if isinstance(frame, DibFrame):
            self.bitmap.frombytes(frame.pixels)
        else:
            self.bitmap.paste(frame)
        self.position = position
        self.redraw()

    def redraw(self):
        if self.bitmap is not None and self.after_id is None:
            # Paint after Tk clears exposed/resized canvas areas, without a
            # nested event loop or an extra full-resolution Tk photo upload.
            self.after_id = self.canvas.after_idle(self.paint)

    def paint(self):
        self.after_id = None
        if self.bitmap is None:
            return
        x, y = self.position
        width, height = self.bitmap.size
        hwnd = self.canvas.winfo_id()
        dc = self.bitmap.image.getdc(hwnd)
        try:
            self.bitmap.draw(dc, (x, y, x + width, y + height))
        finally:
            self.bitmap.image.releasedc(hwnd, dc)

    def close(self):
        if self.after_id is not None:
            self.canvas.after_cancel(self.after_id)
            self.after_id = None
        self.bitmap = None
