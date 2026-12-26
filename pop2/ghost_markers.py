"""Small, individually shaped markers above the normal replay seek target."""

from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING

from PIL import Image, ImageFilter

if TYPE_CHECKING:
    from pop2.ghost_highlights import Moment


@dataclass(frozen=True)
class Pin:
    x: int
    moment: 'Moment'
    count: int

    @property
    def caption(self):
        caption = self.moment.label
        if self.count > 1:
            caption += f'  +{self.count - 1}'
        return caption


def pins(moments, total):
    """Make room for adjacent icons. Group dense events, keeping bookmarks first."""
    result = []
    for moment in moments:
        at = min(505, 1 + round(509 * moment.elapsed / total))
        x = max(6, at, result[-1].x + 10 if result else 0)
        if result and (x > 505 or x - at > 6):
            prev = result[-1]
            lead = moment if moment.kind == 'bookmark' and prev.moment.kind != 'bookmark' else prev.moment
            result[-1] = Pin(prev.x, lead, prev.count + 1)
        else:
            result.append(Pin(x, moment, 1))
    return tuple(result)


# Distinct outlines stay legible in greyscale and at the native resolution.
ART = {
    'end': ('...#...', '..###..', '.#####.', '#######', '.#####.', '..###..', '...#...'),
    'death': ('..###..', '.#####.', '#######', '#..#..#', '#######', '.#.#.#.', '.#.#.#.'),
    'retry': ('..###..', '.#...#.', '#.#...#', '###...#', '......#', '.#...#.', '..###..'),
    'best': ('.#####.', '#######', '#.###.#', '.#####.', '...#...', '..###..', '.#####.'),
    'gain': ('...#...', '..###..', '.#####.', '#######', '..###..', '..###..', '..###..'),
    'loss': ('..###..', '..###..', '..###..', '#######', '.#####.', '..###..', '...#...'),
    'bookmark': ('...#...', '...#...', '#######', '.#####.', '..###..', '.##.##.', '.#...#.'),
    'finish': ('###..##', '###..##', '#..##..', '#..##..', '###..##', '#......', '#......'),
    'star': ('......#......', '.....###.....', '.....###.....', '....#####....', '#############',
             '.###########.', '..#########..', '...#######...', '...#######...', '..####.####..',
             '..##.....##..', '.#.........#.'),
}

INK = {'bookmark': (255, 215, 83, 255), 'death': (255, 137, 130, 255),
       'retry': (146, 207, 255, 255), 'best': (255, 178, 80, 255),
       'gain': (131, 247, 151, 255), 'loss': (255, 128, 120, 255), 'finish': (255, 255, 223, 255),
       'end': (255, 215, 83, 255), 'recording': (255, 215, 83, 255)}


@lru_cache(maxsize=32)
def symbol(kind, active=False):
    rows = ART.get(kind, ART['end'])
    mask = Image.new('L', (len(rows[0]) + 2, len(rows) + 2))
    for y, row in enumerate(rows):
        for x, pixel in enumerate(row):
            if pixel == '#':
                mask.putpixel((x + 1, y + 1), 255)
    border = mask.filter(ImageFilter.MaxFilter(3))
    icon = Image.new('RGBA', mask.size)
    icon.paste((255, 255, 238, 255) if active else (0, 0, 0, 255), mask=border)
    icon.paste(INK.get(kind, INK['bookmark']), mask=mask)
    return icon


def draw_pins(image, draw, marks, hovered):
    for pin in marks:
        m = pin.moment
        image.alpha_composite(symbol(m.kind, pin == hovered), (pin.x - 4, 348))
        if pin.count > 1:
            draw.rectangle((pin.x + 2, 347, pin.x + 5, 350), fill='black')
            draw.rectangle((pin.x + 3, 348, pin.x + 4, 349), fill=INK[m.kind])
