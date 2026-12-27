"""The moving parts of a menu frame (menu_theme.FrameMotion) over the window.

Each part is shown in a small canvas item of its own over the page's photo and
moved on at the game's rate, twelve ticks a second, while the page stays as it
is: drawing the page again for a glint on its frame took a whole page's work
(tens of milliseconds at 3440x1440) for a few dozen pixels.

For an external shader that can bend the entire picture, the native page
includes its moving parts before filtering. The same clock requests a repaint
only on the ticks that change a part.

A part is laid on the window's pixels as the frame under it is: where the page
shows the frame picture's column c, its part shows its own column c too. The
window gives, for each axis, the frame picture's column or row under each of
the window's pixels where the frame's parts may show (native_axes, scaled_axes).
"""

import time

import numpy
from PIL import Image, ImageTk

from pop2.menu_theme import TICK


def native_axes(placed, size, position, visible, columns, rows):
    """For a page drawn at the game's resolution, enlarged to ``size`` at ``position``
    in the window from its ``visible`` box (left, top, right, bottom): each axis as
    (the window's first pixel, the frame picture's column or row under each pixel from
    there on), within the area the frame may cover. ``placed``: the frame as
    menu_theme.drawn_frame gives it; ``columns`` and ``rows``: the page's column and row
    each of the window's pixels shows (window_controls.nearest_axes)."""
    _name, _size, whole, limit = placed
    axes = []
    for axis, table in ((0, columns), (1, rows)):
        page = numpy.asarray(table, dtype=numpy.int64) + visible[axis]
        first, last = numpy.searchsorted(page, (limit[axis], limit[axis + 2] + 1))
        axes.append((position[axis] + int(first), page[first:last] - whole[axis]))
    return tuple(axes)


def scaled_axes(placed, position, page_size, columns, rows):
    """For a page drawn at the window's resolution, shown at ``position``: each axis as
    native_axes gives it. ``placed``: the frame as menu_theme.scaled_frame gives it;
    ``columns`` and ``rows``: the frame picture's column and row under each pixel of its
    enlargement (window_controls.nearest_axes). Beyond the enlarged frame the frame's
    pixels are taken to go on at the same size, for a part that reaches past its edge."""
    _name, native, origin, scaled, cover = placed
    axes = []
    for axis, table in ((0, columns), (1, rows)):
        start, stop = max(0, cover[axis]), min(page_size[axis], cover[axis + 2])
        pixels = numpy.arange(start, stop, dtype=numpy.int64) - origin[axis]
        ratio = native[axis] / scaled[axis]
        found = numpy.floor((pixels + 0.5) * ratio).astype(numpy.int64)
        after = pixels >= scaled[axis]
        found[after] = native[axis] + numpy.floor((pixels[after] - scaled[axis] + 0.5) * ratio).astype(numpy.int64)
        inside = (pixels >= 0) & ~after
        found[inside] = numpy.asarray(table, dtype=numpy.int64)[pixels[inside]]
        axes.append((position[axis] + start, found))
    return tuple(axes)


def part_picture(picture, x, y, columns, rows):
    """A part's ``picture``, laid at (x, y) on the frame picture, as the window shows it:
    (its first window pixel across and down, the picture enlarged), or None where none
    of it shows."""
    (left_pixel, across), (top_pixel, down) = columns, rows
    left, right = (int(edge) for edge in numpy.searchsorted(across, (x, x + picture.width)))
    top, bottom = (int(edge) for edge in numpy.searchsorted(down, (y, y + picture.height)))
    if left >= right or top >= bottom:
        return None
    pixels = numpy.asarray(picture.convert('RGBA'))
    shown = pixels.take(down[top:bottom] - y, 0).take(across[left:right] - x, 1)
    return left_pixel + left, top_pixel + top, Image.fromarray(numpy.ascontiguousarray(shown), 'RGBA')


def _same_axes(one, other):
    return (one is not None and other is not None
            and all(a[0] == b[0] and numpy.array_equal(a[1], b[1]) for a, b in zip(one, other)))


class FrameMotionView:
    """Shows one frame's moving parts over the window's photo and moves them on."""

    def __init__(self, root, canvas):
        self.root, self.canvas = root, canvas
        self.motion = self.axes = None
        self.display = self.repaint = None
        self.items = {}         # part -> [item, photo, (x, y, picture) shown]
        self.after_id = None
        self.due = None         # when the next tick is due (perf_counter)

    def show(self, motion, axes, display=None, *, repaint=None):
        """Track the parts laid by axes. A nonlinear filter draws them into
        the source page instead and only needs notification of a change."""
        if motion is None:
            self.hide()
            return
        if self.repaint != repaint:
            self.hide()
            self.repaint = repaint
        if motion is self.motion and _same_axes(axes, self.axes) and self.display == display:
            return
        self.display = display
        self.motion, self.axes = motion, axes
        for entry in self.items.values():
            entry[2] = None     # laid again where the parts are now
        if self.repaint is None:
            self.draw()
        if self.after_id is None:
            self.due = None
            self.schedule()

    def hide(self):
        if self.after_id is not None:
            try:
                self.root.after_cancel(self.after_id)
            except Exception:   # the window is going
                pass
            self.after_id = None
        for item, _photo, _shown in self.items.values():
            try:
                self.canvas.delete(item)
            except Exception:
                pass
        self.items.clear()
        self.motion = self.axes = self.display = self.repaint = None

    def schedule(self):
        now = time.perf_counter()
        if self.due is None or self.due < now - TICK:
            self.due = now      # late by more than a tick (a busy moment): start afresh
        self.due += TICK
        self.after_id = self.root.after(max(1, round((self.due - now) * 1000)), self.tick)

    def tick(self):
        self.after_id = None
        if self.motion is None:
            return
        if self.motion.step():
            if self.repaint is not None:
                self.repaint()
            else:
                self.draw()
        # A page redraw can stop the motion or schedule the next frame.
        if self.motion is not None and self.after_id is None:
            self.schedule()

    def draw(self):
        for index, part in enumerate(self.motion.parts()):
            entry = self.items.get(index)
            if part is not None and entry is not None and entry[2] is not None and entry[2][0] == part[0] \
                    and entry[2][1] == part[1] and entry[2][2] is part[2]:
                continue
            laid = None if part is None else part_picture(part[2], part[0], part[1], *self.axes)
            if laid is None:
                if entry is not None and entry[2] is not None:
                    self.canvas.itemconfigure(entry[0], state='hidden')
                    entry[2] = None
                continue
            x, y, picture = laid
            if self.display is not None:
                renderer, profile, (left, top), height = self.display
                alpha = picture.getchannel('A')
                picture = renderer.interface(picture, profile, (x - left, y - top), height)
                picture.putalpha(alpha)
            photo = ImageTk.PhotoImage(picture, master=self.canvas)
            if entry is None:
                item = self.canvas.create_image(x, y, image=photo, anchor='nw')
                # Just over the page's photo (the first item), under anything shown over it.
                self.canvas.tag_raise(item, self.canvas.find_all()[0])
                entry = self.items[index] = [item, photo, None]
            else:
                self.canvas.itemconfigure(entry[0], image=photo, state='normal')
                self.canvas.coords(entry[0], x, y)
                entry[1] = photo
            entry[2] = part
