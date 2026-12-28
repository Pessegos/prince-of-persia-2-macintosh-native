"""Opaque Windows bitmap presentation for high-refresh fullscreen scenes."""

from typing import NamedTuple

from PIL import Image, ImageWin


class DibFrame(NamedTuple):
    """Bottom-up BGR bytes with each scanline padded to a multiple of four."""
    size: tuple[int, int]
    pixels: bytes | memoryview


def _uncovered(old, new):
    """Parts of the last painted rectangle outside its replacement."""
    left, top, right, bottom = old
    x0, y0 = max(left, new[0]), max(top, new[1])
    x1, y1 = min(right, new[2]), min(bottom, new[3])
    if x0 >= x1 or y0 >= y1:
        yield old
        return
    if top < y0:
        yield left, top, right, y0
    if y1 < bottom:
        yield left, y1, right, bottom
    if left < x0:
        yield left, y0, x0, y1
    if x1 < right:
        yield x1, y0, right, y1


class CanvasBitmap:
    def __init__(self, canvas):
        self.canvas = canvas
        self.bitmap = None
        self.position = (0, 0)
        self._painted_box = None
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
        if self.bitmap is not None:
            self._paint(self.bitmap.size, self.position, draw_frame=True)

    def _paint(self, size, position, *, draw_frame):
        x, y = position
        width, height = size
        box = x, y, x + width, y + height
        # Tk can't invalidate a direct Windows draw. Multiple frames may
        # arrive before idle, so track the last one actually drawn.
        margins = ()
        if self._painted_box is not None and self._painted_box != box:
            margins = tuple(_uncovered(self._painted_box, box))
        if not draw_frame and not margins:
            return
        hwnd = self.canvas.winfo_id()
        dc = self.bitmap.image.getdc(hwnd)
        try:
            if margins:
                black = ImageWin.Dib(Image.new("RGB", (1, 1)))
                for margin in margins:
                    black.draw(dc, margin)
            if draw_frame:
                self.bitmap.draw(dc, box)
                self._painted_box = box
        finally:
            self.bitmap.image.releasedc(hwnd, dc)

    def close(self, *, next_viewport=None):
        """Clear exposed margins on handoff to Tk. Leave a closing window alone."""
        if self.after_id is not None:
            self.canvas.after_cancel(self.after_id)
            self.after_id = None
        if next_viewport is not None and self._painted_box is not None:
            self._paint(*next_viewport, draw_frame=False)
        self.bitmap = None
        self._painted_box = None
