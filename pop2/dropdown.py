"""The menus' open selectors, in native pixels."""

from dataclasses import dataclass

from PIL import Image, ImageColor

from pop2.menu_theme import c


def selector_arrow(draw, rect, focused, opened, *, upwards=False):
    """Point towards the list when closed, back towards the field when open."""
    _, top, right, bottom = rect
    x, y = right - 10, (top + bottom) // 2 + 1
    dy = -3 if opened != upwards else 3
    draw.polygon(((x - 5, y - dy), (x + 5, y - dy), (x, y + dy)),
                 fill=c("#f4d873") if focused or opened else c("#eeeeee"), outline=c("#0c0c0c"))


@dataclass(frozen=True)
class Dropdown:
    """The field and list share a right edge. Either can extend further to the left."""

    field: tuple
    count: int
    height: int = 20
    upwards: bool = False
    list_left: int | None = None

    SHADOW = 3

    @property
    def box(self):
        """Outer outline, inclusive like the field drawn by Pillow."""
        left, top, right, bottom = self.field
        if self.list_left is not None:
            left = self.list_left
        extent = self.height * self.count + 3
        y = top - extent if self.upwards else bottom
        return left, y, right, y + extent

    def row(self, index):
        """The highlighted and clickable pixels, upper bounds exclusive."""
        left, top, right, _ = self.box
        y = top + 2 + index * self.height
        return left + 2, y, right - 1, y + self.height

    def hit(self, x, y):
        left, top, right, _ = self.row(0)
        if left <= x < right and top <= y < top + self.height * self.count:
            return int((y - top) // self.height)
        return None

    def label_position(self, index):
        """Allow for a tick and centre the ten-pixel capitals in the row."""
        left, top, _, _ = self.row(index)
        return left + 17, top + (self.height - 10) // 2

    def dim(self, image, rect):
        """Keep the other controls visible behind the list, but inactive."""
        left, top, right, bottom = rect
        _, start, _, end = self.box
        if top < end and start < bottom:
            tint = ImageColor.getrgb(c("#181818"))
            shade = tuple(round(v * 0.85) for v in tint) + (132,)
            image.alpha_composite(Image.new("RGBA", (right - left + 1, bottom - top + 1), shade),
                                  (left, top))

    def draw(self, draw, active, selected=None):
        """The highlight follows the pointer or keys. The tick stays on the saved value."""
        gold = c("#f4d873")
        left, top, right, bottom = self.box
        d = self.SHADOW
        draw.rectangle((left + d, top + d, right + d, bottom if self.upwards else bottom + d),
                       fill=c("#0c0c0c"))
        draw.rectangle(self.field, outline=gold)
        draw.rectangle(self.box, fill=c("#1c1c1c"), outline=gold)
        if 0 <= active < self.count:
            x, y, end, low = self.row(active)
            draw.rectangle((x, y, end - 1, low - 1), fill=c("#303030"))
        if selected is not None and 0 <= selected < self.count:
            x, y = left + 5, self.label_position(selected)[1]
            draw.line(((x, y + 5), (x + 2, y + 8), (x + 7, y + 1)), fill=gold, width=2)
