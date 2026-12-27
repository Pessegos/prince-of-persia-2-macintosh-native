"""The standalone viewer's controls in the fitted 510 x 384 film viewport."""

from dataclasses import dataclass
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


@dataclass
class Fade:
    """Reversible fades timed by the pointer clock, independent of film time."""

    rise: float
    fall: float
    start: float = -math.inf
    until: float = -math.inf

    def level(self, now):
        return max(0, min(1, (now - self.start) / self.rise, (self.until - now) / self.fall))

    def opacity(self, now):
        t = self.level(now)
        return t * t * (3 - 2 * t)

    def changing(self, now):
        return now < self.until and (now < self.start + self.rise or now >= self.until - self.fall)

    def show(self, now, duration=math.inf, *, instant=False):
        # Extending the hold must never restart an entrance. During an exit,
        # turn back from the exact level we have already reached.
        if instant:
            self.start = -math.inf
        elif now >= self.until - self.fall:
            self.start = now - self.level(now) * self.rise
        self.until = now + duration

    def hide(self, now, limit=1):
        self.until = now + min(limit, self.level(now)) * self.fall


def clock(seconds):
    # Subtracting the chapter origin or mapping through the pointer can
    # put a whole second a few ulps below its mark. Match the film clock.
    minutes, rest = divmod(int(seconds + 1e-9), 60)
    return f'{minutes}:{rest:02}'


def stamp(image, label, x, y):
    # Keep the digits legible over the title's white clouds and the gold frame.
    image.paste((20, 16, 16, 255), (x + 1, y + 1, x + 1 + label.width, y + 1 + label.height), label)
    image.alpha_composite(label, (x, y))


class ChapterBar:
    def __init__(self, player):
        self.timeline = ChapterTimeline(player)
        # The throne's dialogue panel is at the top. In the narrated chapters
        # leave the two lines below the picture clear, even under the pointer.
        captions = player.program_kind != 'throne' and any(
            item['op'] == 'text' and item['args'][1] for item in player.operations[player.position:])
        self.size, self.bottom = (ABOVE_CAPTIONS, 311) if captions else (PREVIEW, 360)
        self.strip = Fade(0.16, 0.28)
        self.card = Fade(0.10, 0.14)
        self.dragging = False
        self.pointer = None
        self.picture = None
        self.picture_x = None

    def visible(self, now, paused):
        return paused or self.dragging or now < self.strip.until

    def animating(self, now):
        return self.pointer is not None or self.picture is not None or self.strip.changing(now)

    def hold(self, now):
        # Both pause and drag give direct control. Stay at full strength on release.
        self.strip.show(now, HIDE_DELAY, instant=True)

    def clear_preview(self):
        self.pointer = self.picture = self.picture_x = None
        self.card.until = -math.inf

    @staticmethod
    def hit(point):
        return point is not None and TOP <= point[1] < 384 and LEFT - 5 <= point[0] <= RIGHT + 5

    def move(self, point, now, *, paused=False):
        x = None
        if self.hit(point) or self.dragging and point is not None:
            x = max(LEFT, min(RIGHT, point[0]))
        if self.dragging:
            self.picture = None
            self.card.until = now
        elif x is not None:
            self.card.show(now)
        elif self.pointer is not None:
            # Leaving the track wakes the strip. Don't light the thumbnail
            # up again if the two were already fading away together.
            self.card.hide(now, 1 if paused else self.strip.level(now))
        self.strip.show(now, HIDE_DELAY)
        if x == self.pointer:
            return False
        self.pointer = x
        if x is not None:
            self.picture = None
        return True

    def seconds_at(self, x):
        return (x - LEFT) * self.timeline.duration / (RIGHT - LEFT)

    def target(self):
        return self.seconds_at(self.pointer)

    def preview(self):
        """One read per displayed pointer position, never per playback tick."""
        reader = self.timeline.at(self.target())
        # Both resizes can skip alpha premultiplication on opaque film frames.
        frame = reader.frame().crop((0, 0, 510, 384)).convert('RGB')
        self.picture = Thumbnail(frame, self.size)
        self.picture_x = self.pointer

    def draw(self, image, font, player, now, paused):
        alpha = 1 if paused or self.dragging else self.strip.opacity(now)
        bounds = (1, TOP, 511, 384)
        if alpha < 1:
            base = image.crop(bounds)
        # Leave the story captions above the status strip untouched.
        image.alpha_composite(Image.new('RGBA', (510, 384 - TOP), (44, 42, 44, 122)), (1, TOP))
        draw = ImageDraw.Draw(image)
        elapsed, total = self.timeline.elapsed(player), self.timeline.duration
        x = LEFT + round((RIGHT - LEFT) * elapsed / total)
        draw.rectangle((LEFT - 1, 372, RIGHT + 1, 377), outline=c('#252525'))
        draw.rectangle((LEFT, 373, RIGHT, 376), fill=c('#626262'))
        draw.rectangle((LEFT, 373, x, 376), fill=GOLD)
        draw.rectangle((x - 1, 371, x + 1, 378), fill=WHITE)
        end = math.ceil(total)
        stamp(image, timer_text(font, clock(end if player.done else elapsed), GOLD), 7, 369)
        stamp(image, timer_text(font, clock(end), WHITE), 465, 369)
        if alpha < 1:
            image.paste(Image.blend(base, image.crop(bounds), alpha), bounds)
        if self.picture is None or self.dragging:
            return
        if self.pointer is None and now >= self.card.until:
            self.clear_preview()
            return
        self.draw_preview(image, font, min(alpha, self.card.opacity(now)))

    def draw_preview(self, image, font, opacity):
        width, height = self.size
        tip = round(self.picture_x)
        left = max(6, min(tip - width // 2, 506 - width))
        bottom = self.bottom
        top = bottom - height - 19
        right = left + width
        y = TOP if bottom < 360 else 360
        bounds = left - 3, top - 3, right + 3, y + 8
        if opacity < 1:
            base = image.crop(bounds)
            image.info['replay_preview_fade'] = opacity, image.crop((left, top, right, top + height))
        draw = ImageDraw.Draw(image)
        draw.rectangle((left - 3, top - 3, right + 2, bottom + 1), outline=c('#181818'))
        image.alpha_composite(Image.new('RGBA', (width + 4, bottom - top + 3), (44, 42, 44, 174)),
                              (left - 2, top - 2))
        draw.rectangle((left - 2, top - 2, right + 1, bottom), outline=GOLD)
        image.paste(self.picture.small, (left, top))
        at = math.ceil(self.timeline.duration) if self.picture_x == RIGHT else self.seconds_at(self.picture_x)
        label = timer_text(font, clock(at), GOLD)
        stamp(image, label, left + (width - label.width) // 2, bottom - 15)
        draw.polygon(((tip - 5, y), (tip + 5, y), (tip, y + 7)), fill='black')
        draw.polygon(((tip - 4, y), (tip + 4, y), (tip, y + 5)), fill=GOLD)
        if opacity < 1:
            image.paste(Image.blend(base, image.crop(bounds), opacity), bounds)
        image.info['replay_preview'] = (left - 1, top, right - 1, top + height), self.picture
