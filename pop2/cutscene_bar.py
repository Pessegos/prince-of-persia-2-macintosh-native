"""The standalone viewer's controls in the fitted 510 x 384 film viewport."""

import math

from PIL import Image, ImageDraw

from pop2.cutscene_timeline import ChapterTimeline
from pop2.ghost_preview import Thumbnail
from pop2.menu_theme import c
from pop2.speedrun_hud import timer_text


GOLD, WHITE = c('#f4d873'), c('#eeeeee')
LEFT, RIGHT = 56, 455
TOP = 365
PREVIEW = 144, 108
ABOVE_CAPTIONS = 120, 90
HIDE_DELAY = 2


def clock(seconds):
    # Subtracting the chapter origin or mapping through the pointer can
    # put a whole second a few ulps below its mark. Match the film clock.
    minutes, rest = divmod(int(seconds + 1e-9), 60)
    return f'{minutes}:{rest:02}'


class ChapterBar:
    def __init__(self, player):
        self.timeline = ChapterTimeline(player)
        # The throne's dialogue panel is at the top. In the narrated chapters
        # leave the two lines below the picture clear, even under the pointer.
        captions = player.program_kind != 'throne' and any(
            item['op'] == 'text' and item['args'][1] for item in player.operations[player.position:])
        self.size, self.bottom = (ABOVE_CAPTIONS, 311) if captions else (PREVIEW, 360)
        self.until = 0
        self.dragging = False
        self.pointer = None
        self.picture = None

    def visible(self, now, paused):
        return paused or self.dragging or now < self.until

    @staticmethod
    def hit(point):
        return point is not None and TOP <= point[1] < 384 and LEFT - 5 <= point[0] <= RIGHT + 5

    def move(self, point, now):
        self.until = now + HIDE_DELAY
        x = None
        if self.hit(point) or self.dragging and point is not None:
            x = max(LEFT, min(RIGHT, point[0]))
        if x == self.pointer:
            return False
        self.pointer = x
        self.picture = None
        return True

    def target(self):
        return (self.pointer - LEFT) * self.timeline.duration / (RIGHT - LEFT)

    def preview(self):
        """One read per displayed pointer position, never per playback tick."""
        reader = self.timeline.at(self.target())
        # Both resizes can skip alpha premultiplication on opaque film frames.
        frame = reader.frame().crop((0, 0, 510, 384)).convert('RGB')
        self.picture = Thumbnail(frame, self.size)

    def draw(self, image, font, player):
        # Leave the story captions above the status strip untouched.
        image.alpha_composite(Image.new('RGBA', (510, 384 - TOP), (0, 0, 0, 216)), (1, TOP))
        draw = ImageDraw.Draw(image)
        elapsed, total = self.timeline.elapsed(player), self.timeline.duration
        x = LEFT + round((RIGHT - LEFT) * elapsed / total)
        draw.rectangle((LEFT, 373, RIGHT, 376), fill=c('#626262'))
        draw.rectangle((LEFT, 373, x, 376), fill=GOLD)
        draw.rectangle((x - 1, 371, x + 1, 378), fill=WHITE)
        end = math.ceil(total)
        image.alpha_composite(timer_text(font, clock(end if player.done else elapsed), GOLD), (7, 369))
        image.alpha_composite(timer_text(font, clock(end), WHITE), (465, 369))
        if self.pointer is None or self.dragging:
            return
        width, height = self.size
        tip = round(self.pointer)
        left = max(6, min(tip - width // 2, 506 - width))
        bottom = self.bottom
        top = bottom - height - 19
        right = left + width
        draw.rectangle((left - 3, top - 3, right + 2, bottom + 1), fill='black')
        draw.rectangle((left - 2, top - 2, right + 1, bottom), fill=c('#171717'), outline=GOLD)
        image.paste(self.picture.small, (left, top))
        # The window and Shift+F8 can fit the original frame inside the enlarged card.
        image.info['replay_preview'] = (left - 1, top, right - 1, top + height), self.picture
        at = end if self.pointer == RIGHT else self.target()
        label = timer_text(font, clock(at), GOLD)
        image.alpha_composite(label, (left + (width - label.width) // 2, bottom - 15))
        y = 365 if bottom < 360 else 360
        draw.polygon(((tip - 5, y), (tip + 5, y), (tip, y + 7)), fill='black')
        draw.polygon(((tip - 4, y), (tip + 4, y), (tip, y + 5)), fill=GOLD)
