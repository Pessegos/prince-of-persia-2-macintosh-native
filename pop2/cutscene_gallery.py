"""A device-resolution story shelf with continuous horizontal scrolling."""

import math
import random
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from pop2 import menu_theme
from pop2.bitmap_labels import crisp
from pop2.cutscenes import CHAPTERS, chapter_available
from pop2.menu_theme import c
from pop2.menu_animation import spring_step


@dataclass
class CutsceneGallery:
    collection: object
    preview: object
    index: int = 0
    focus: int = 0
    hovered: int | None = None
    error: str = ''
    chapters: tuple = CHAPTERS
    scroll: float = 0
    scroll_target: float = 0
    scroll_velocity: float = 0
    bounce: float = 0
    edge_target: float = 0
    drag: tuple | None = None
    dragged: bool = False
    last_clicked: int | None = None
    developer: bool = False
    text_cache: dict = field(default_factory=dict, repr=False)
    image_cache: dict = field(default_factory=dict, repr=False)
    background_cache: tuple | None = field(default=None, repr=False)
    grid_cache: tuple | None = field(default=None, repr=False)
    # A shelf drawn last may be drawn over where the selection moved; a copy that shares it
    # (a capture's) draws its own instead.
    grid_in_place: bool = field(default=True, repr=False)
    # The ground without its message, where that lies: (all else it shows, box, pixels);
    # and, when the ground was drawn again only there, (the key of the ground it came from, box).
    ground_band: tuple | None = field(default=None, repr=False)
    ground_redrawn: tuple | None = field(default=None, repr=False)
    card_cache: dict = field(default_factory=dict, repr=False)
    layout_size: tuple | None = field(default=None, repr=False)
    # Chapters unlocked since the viewer was last open, as index -> seconds
    # into their reveal (negative while it waits to start).
    reveal: dict = field(default_factory=dict, repr=False)
    # Set when a reveal begins to resolve; the scene plays its sound and clears it.
    reveal_cue: bool = field(default=False, repr=False)
    # What the cached grid shows of each reveal, and the cards redrawn since a presenter last asked.
    reveal_drawn: dict = field(default_factory=dict, repr=False)
    reveal_patches: dict = field(default_factory=dict, repr=False)
    # What the frames of a reveal share (each card's two faces, its cover), dropped when the reveals end.
    reveal_cache: dict = field(default_factory=dict, repr=False)

    PANEL = (8, 10, 504, 363)
    STRIP = (20, 61, 492, 334)
    TRACK = (24, 342, 488, 348)
    PREVIOUS = (8, 175, 20, 211)
    NEXT = (492, 175, 504, 211)
    PITCH = 160
    CARD_WIDTH = 150
    CARD_HEIGHT = 104.125
    COLUMNS = 3
    ROWS = 2
    GRID_PADDING = 48
    BOUNCE_LIMIT = 40
    # A locked chapter shows its own cover as a few large dark blocks: its
    # colours, nothing that can be recognised. Unlocking refines the blocks
    # through these stages until the cover is whole, like a console's mosaic
    # fade. The whole reveal moves in whole frames, REVEAL_RATE a second, one
    # stage a frame, with nothing blended between them: an old game's
    # animation. Eight stages at nine a second looked choppy; dissolving them
    # at the display's rate, and then twenty whole frames a second, looked too
    # smooth for this game.
    VEIL_COLUMNS = 16
    VEIL_DEPTH = .6
    REVEAL_COLUMNS = (18, 20, 23, 26, 30, 34, 39, 44, 51, 58, 66, 76, 87, 100, 115, 130)
    REVEAL_RATE = 15
    REVEAL_STEP = 1 / REVEAL_RATE   # seconds from one stage to the next
    REVEAL_DELAY = .6
    # Share of the veil's stages over which "Chapter N" dissolves into the title:
    # all of them, so the title and the cover come into focus together.
    TITLE_DISSOLVE = (0, 1)
    # Once the cover is whole its border glows: bright, then cooling to the
    # accent colour, at its ordinary thickness. Meanwhile a band of light
    # crosses the cover. Times in seconds.
    REVEAL_GLOW = 1.6
    GLOW_IN = .3        # from the card's own border up to bright
    GLOW_HOLD = .2
    GLOW_COOL = .75     # and back down to the accent colour
    GLOW_SWEEP = .9

    def layout(self, size, *, visible=False):
        """Uniform UI scale; extra width changes layout rather than stretching it."""
        logical_width = size[0] * 384 / size[1] + (2 if visible else 0)
        theme = menu_theme.current()
        if self.layout_size == (logical_width, theme.name):
            return
        scroll, target = self.scroll / self.PITCH, self.scroll_target / self.PITCH
        # The caches may come from the viewer's last opening (their keys name the
        # sizes and theme they were drawn for): a new viewer keeps them.
        relaid = self.layout_size is not None
        self.layout_size = logical_width, theme.name
        # A theme's frame stands outside the panel: leave it room at the sides
        # and below, where the plain page only has a thin outline.
        if theme.frame:
            # A frame too deep for the room above the panel is drawn narrower (fitted).
            wide = theme.frame_width + 2
            framed = menu_theme.fitted((wide, 10, logical_width - wide, 368), True, (0, 0, logical_width, 383), theme)
            edge = max(8, framed.frame_width + 2)
        else:
            edge = 8
        self.PANEL = (edge, 10, logical_width - edge, 368 if theme.frame else 363)
        self.STRIP = (edge + 12, 61, logical_width - edge - 12, 334)
        self.TRACK = (edge + 16, 342, logical_width - edge - 16, 348)
        self.PREVIOUS = (edge, 175, edge + 12, 211)
        self.NEXT = (logical_width - edge - 12, 175, logical_width - edge, 211)
        available = self.STRIP[2] - self.STRIP[0] - 2
        row_height = (self.STRIP[3] - self.STRIP[1] - 12) / self.ROWS
        maximum_width = (row_height - 22) * 16 / 9 + 4
        self.COLUMNS = max(3, int((available + 10) // (maximum_width + 10)))
        self.CARD_WIDTH = min(maximum_width, (available - (self.COLUMNS - 1) * 10) / self.COLUMNS)
        self.CARD_HEIGHT = (self.CARD_WIDTH - 4) * 9 / 16 + 22
        self.PITCH = (available - self.CARD_WIDTH) / (self.COLUMNS - 1)
        self.scroll = max(0, min(self.max_scroll, scroll * self.PITCH))
        self.scroll_target = max(0, min(self.max_scroll, target * self.PITCH))
        self.scroll_velocity = self.bounce = self.edge_target = 0
        self.drag = None
        self.dragged = False
        self.hovered = None
        self.last_clicked = None
        if relaid:
            # A new viewer keeps the page's ground and shelf it was given (their keys name
            # what they were drawn for); a viewer laid out again lets them go.
            self.background_cache = self.grid_cache = None
            self.card_cache.clear()
            self.image_cache.clear()

    @classmethod
    def cell(cls, index):
        # Fill down each column, then continue to the right. A continuous
        # grid stays dense even between the first six and the last chapters.
        return divmod(index, cls.ROWS)

    @property
    def chapter(self):
        return self.chapters[self.index]

    @property
    def unlocked(self):
        return self.chapter_unlocked(self.index)

    def chapter_unlocked(self, index):
        return self.developer or self.chapters[index].key in self.collection.seen

    @property
    def max_scroll(self):
        columns = max((self.cell(i)[0] + 1 for i in range(len(self.chapters))), default=0)
        return max(0, (columns - self.COLUMNS) * self.PITCH)

    @property
    def first(self):
        return max(0, int(self.scroll // self.PITCH))

    @property
    def visible(self):
        return tuple(i for i in range(len(self.chapters))
                     if self.card_rect(i)[2] > self.STRIP[0] and self.card_rect(i)[0] < self.STRIP[2])

    def card_rect(self, index, *, offset=None):
        column, row = self.cell(index)
        x = self.STRIP[0] + 1 + column * self.PITCH - (self.display_scroll if offset is None else offset)
        grid_height = self.ROWS * self.CARD_HEIGHT + 10 * (self.ROWS - 1)
        y = (self.STRIP[1] + self.STRIP[3] - grid_height) / 2 + row * (self.CARD_HEIGHT + 10)
        return x, y, x + self.CARD_WIDTH, y + self.CARD_HEIGHT

    @staticmethod
    def contains(rect, x, y):
        return rect[0] <= x < rect[2] and rect[1] <= y < rect[3]

    def move(self, delta):
        self.last_clicked = None
        self.edge_target = 0
        self.index = max(0, min(len(self.chapters) - 1, self.index + delta))
        left = self.cell(self.index)[0] * self.PITCH
        self.scroll_target = max(left - (self.COLUMNS - 1) * self.PITCH, min(self.scroll_target, left))
        self.scroll_target = max(0, min(self.max_scroll, self.scroll_target))
        self.focus = 0
        self.error = ''
        return 'changed'

    def wheel(self, steps):
        self.last_clicked = None
        self.edge_target = 0
        # Scrolling moves the shelf, not the selected chapter. Preserve partial
        # wheel deltas from touchpads rather than snapping to cards/pages.
        desired = self.scroll_target + steps * self.PITCH * .55
        self.scroll_target = max(0, min(self.max_scroll, desired))
        if self.max_scroll and desired != self.scroll_target:
            direction = 1 if desired > self.max_scroll else -1
            self.edge_target = direction * min(28, abs(steps) * 24)
            if abs(self.display_scroll - self.scroll_target) < .5:
                self.scroll_velocity = direction * max(110, direction * self.scroll_velocity)

    @property
    def display_scroll(self):
        return self.scroll + self.bounce

    @property
    def reveal_stages(self):
        """Dissolves from the locked veil to the whole cover."""
        return len(self.REVEAL_COLUMNS) + 1

    @property
    def reveal_seconds(self):
        return self.reveal_stages * self.REVEAL_STEP + self.REVEAL_GLOW

    def reveal_frame(self, index):
        """None for a settled card, -1 while its reveal waits, then the whole frame it has reached."""
        elapsed = self.reveal.get(index)
        if elapsed is None:
            return None
        return -1 if elapsed < 0 else int(elapsed * self.REVEAL_RATE + 1e-6)

    def reveal_stage(self, index):
        """None for a settled card; else how far its cover has resolved, 0 (veiled) to reveal_stages (whole)."""
        frame = self.reveal_frame(index)
        return None if frame is None else max(0, min(self.reveal_stages, frame))

    def reveal_glow(self, index):
        """Seconds since the cover became whole, in whole frames; None before that and for a settled card."""
        frame = self.reveal_frame(index)
        if frame is None or frame < self.reveal_stages:
            return None
        return (frame - self.reveal_stages) / self.REVEAL_RATE

    def select_latest(self):
        """Open on the story's furthest unlocked chapter, in view; the first
        one when none is (or every one is, for developer access)."""
        if self.developer:
            return
        self.index = max((index for index in range(len(self.chapters)) if self.chapter_unlocked(index)),
                         default=0)
        self.move(0)
        self.scroll = self.scroll_target

    def begin_reveal(self, indices):
        """Show these newly unlocked chapters resolving out of their veil, the first one selected."""
        indices = sorted(index for index in indices if self.chapter_unlocked(index))
        if not indices:
            return
        self.reveal = {index: -self.REVEAL_DELAY - order * .35 for order, index in enumerate(indices)}
        self.index = indices[0]
        self.move(0)
        self.scroll = self.scroll_target

    def advance(self, seconds):
        # Several chapters revealed together share one sound: the first to start asks for it.
        started = any(elapsed >= 0 for elapsed in self.reveal.values())
        for index in tuple(self.reveal):
            waiting = self.reveal[index] < 0
            self.reveal[index] += seconds
            if waiting and self.reveal[index] >= 0 and not started:
                self.reveal_cue = started = True
            if self.reveal[index] >= self.reveal_seconds:
                del self.reveal[index]
        return self.advance_scroll(seconds) or bool(self.reveal)

    def advance_scroll(self, seconds):
        if self.drag is not None:
            return False
        # A single position and velocity carry the shelf through the edge.
        # Waiting for a clamped scroll to settle before a second kick felt late.
        frequency = 14 if self.edge_target else 10 if self.bounce else 24
        position, self.scroll_velocity = spring_step(
            self.display_scroll, self.scroll_velocity, self.scroll_target + self.edge_target,
            seconds, frequency=frequency)
        if (self.edge_target and
                (position - self.scroll_target) / self.edge_target >= .6):
            self.edge_target = 0
        bounded = max(-self.BOUNCE_LIMIT, min(self.max_scroll + self.BOUNCE_LIMIT, position))
        if bounded != position:
            self.scroll_velocity = 0
        if not self.edge_target and abs(bounded - self.scroll_target) < .02 and abs(self.scroll_velocity) < .5:
            bounded, self.scroll_velocity = self.scroll_target, 0
        self.scroll = max(0, min(self.max_scroll, bounded))
        self.bounce = bounded - self.scroll
        return bool(bounded != self.scroll_target or self.scroll_velocity or self.edge_target)

    def begin_drag(self, x, y):
        if not self.contains(self.STRIP, x, y):
            return False
        self.drag = (x, self.display_scroll)
        self.dragged = False
        self.scroll_target = self.scroll
        self.scroll_velocity = self.edge_target = 0
        return True

    def move_drag(self, x):
        if self.drag is None:
            return False
        start, scroll = self.drag
        if abs(x - start) > 2:
            self.dragged = True
        if self.dragged:
            self.last_clicked = None
            desired = scroll + start - x
            self.scroll = self.scroll_target = max(0, min(self.max_scroll, desired))
            excess = desired - self.scroll
            self.bounce = excess * .4 / (1 + abs(excess) / (2.5 * self.BOUNCE_LIMIT)) if self.max_scroll else 0
        return self.dragged

    def end_drag(self, x, y):
        if self.drag is None:
            return 'changed'
        self.move_drag(x)
        dragged = self.dragged
        self.drag = None
        self.dragged = False
        return 'changed' if dragged else self.click(x, y)

    def activate(self):
        return 'cutscene_play' if self.unlocked else 'changed'

    def double_click(self, x, y):
        # One click already plays a card; a second press is only another click.
        return self.click(x, y)

    def key(self, key, backwards=False, char='', control=False):
        if key == 'Escape':
            return 'cutscene_back'
        if self.developer and key.lower() == 'r':
            # Dev Tools only: show the selected chapter being revealed again.
            # It changes nothing in the collection.
            self.reveal = {self.index: -self.REVEAL_DELAY}
            return 'changed'
        if key in ('Left', 'Right', 'Up', 'Down'):
            column, row = self.cell(self.index)
            column += (key == 'Right') - (key == 'Left')
            row += (key == 'Down') - (key == 'Up')
            target = next((i for i in range(len(self.chapters)) if self.cell(i) == (column, row)), self.index)
            return self.move(target - self.index)
        if key == 'Home':
            return self.move(-len(self.chapters))
        if key == 'End':
            return self.move(len(self.chapters))
        if key == 'Tab':
            return self.move(-1 if backwards else 1)
        elif key in ('Return', 'KP_Enter', 'space'):
            return self.activate()
        return 'changed'

    def hit(self, x, y):
        for code, rect in ((3, self.PREVIOUS), (4, self.NEXT), (5, self.TRACK)):
            if self.contains(rect, x, y):
                return code
        if self.contains(self.STRIP, x, y):
            return next((100 + index for index in self.visible
                         if self.contains(self.card_rect(index), x, y)), None)
        return None

    def hover(self, x, y):
        target = self.hit(x, y)
        changed = target != self.hovered
        self.hovered = target
        return changed

    def click(self, x, y):
        target = self.hit(x, y)
        if target is None:
            self.last_clicked = None
            return 'changed'
        if target >= 100:
            # One click selects the card and plays it; a locked one is only selected.
            self.index = target - 100
            self.last_clicked = self.index
            self.focus = 0
            self.error = ''
            return self.activate()
        if target in (3, 4):
            self.wheel(-1 if target == 3 else 1)
            return 'changed'
        if target == 5:
            self.last_clicked = None
            self.edge_target = 0
            fraction = (x - self.TRACK[0]) / (self.TRACK[2] - self.TRACK[0])
            self.scroll_target = max(0, min(self.max_scroll, fraction * self.max_scroll))
            return 'changed'
        self.focus = target
        return self.activate()

    def caption(self, image, font, value, rect, color, scale, sx, sy, *, wrap=False, origin=(0, 0)):
        def glyph(value):
            key = id(font), value, color
            if key not in self.text_cache:
                self.text_cache[key] = font.text(value, color)
            return self.text_cache[key]

        lines, line = [], ''
        for word in value.split():
            candidate = f'{line} {word}'.strip()
            if wrap and line and glyph(candidate).width * scale > rect[2] - rect[0] - 4:
                lines.append(line)
                line = word
            else:
                line = candidate
        if line:
            lines.append(line)
        if not lines:
            return
        raw = [glyph(line) for line in lines]
        fit_x = (rect[2] - rect[0] - 4) / max(g.width for g in raw)
        fit_y = (rect[3] - rect[1] - 2) / (len(raw) * font.height)
        scale = min(scale, fit_x, fit_y)
        # Whole window pixels per font pixel where that is near and still fits (crisp).
        scale_x = crisp(scale, sx, fit_x)
        scale_y = crisp(scale, sy, fit_y) if scale_x != scale else scale
        if scale_y == scale:
            scale_x = scale
        height = font.height * scale_y
        y = (rect[1] + rect[3] - len(raw) * height) / 2
        for line, g in zip(lines, raw):
            key = id(font), line, color, round(scale_x * sx, 4), round(scale_y * sy, 4)
            if key not in self.text_cache:
                self.text_cache[key] = g.resize((max(1, round(g.width * scale_x * sx)),
                    max(1, round(g.height * scale_y * sy))), Image.Resampling.NEAREST)
            g = self.text_cache[key]
            x = round((rect[0] + rect[2]) / 2 * sx - g.width / 2)
            image.alpha_composite(g, (x - origin[0], round(y * sy) - origin[1]))
            y += height

    def card_image(self, index, font, sx, sy):
        """The card as an RGB picture, opaque everywhere."""
        chapter = self.chapters[index]
        selected = self.index == index
        unlocked = self.chapter_unlocked(index)
        size = round(self.CARD_WIDTH * sx), round(self.CARD_HEIGHT * sy)
        # A card in the middle of its reveal changes on every frame and is not kept.
        elapsed = self.reveal.get(index) if unlocked else None
        key = index, id(font), size, selected, unlocked, menu_theme.current().name, round(sx, 4), round(sy, 4)
        if elapsed is None and key in self.card_cache:
            return self.card_cache[key]
        stroke = max(1, round(min(sx, sy)))
        thumb_bottom = 2 + (self.CARD_WIDTH - 4) * 9 / 16
        thumb_rect = (2, 2, self.CARD_WIDTH - 2, thumb_bottom)
        thumb = tuple(round(value * (sx if i % 2 == 0 else sy)) for i, value in enumerate(thumb_rect))
        cover = None
        if chapter_available(chapter):
            try:
                thumb_size = thumb[2] - thumb[0], thumb[3] - thumb[1]
                image_key = index, thumb_size
                if image_key not in self.image_cache:
                    frame = self.preview(index)
                    self.image_cache[image_key] = ImageOps.fit(frame.convert('RGBA'), thumb_size,
                        method=Image.Resampling.LANCZOS if thumb_size[0] < frame.width else Image.Resampling.NEAREST)
                cover = self.image_cache[image_key]
            except (OSError, ValueError, KeyError, RuntimeError):
                cover = None
        stage = self.reveal_stage(index) if unlocked else None
        veiled = not unlocked or (stage is not None and stage < self.reveal_stages)
        # A locked chapter never shows its title. During a reveal "Chapter N" dissolves
        # into the title, block by block, while the cover resolves.
        progress = self.title_dissolve(stage) if unlocked else 0
        # Each frame of a reveal starts from a copy of the card without its cover
        # or border, drawn once: at 1440p drawing whole cards in RGBA, with their
        # captions, spent most of the time the page had for a frame.
        image = self.card_face(key, font, sx, sy, cover is None, progress >= 1, elapsed is not None).copy()
        if cover is None:
            pass   # its face already shows why
        elif veiled:
            # Locked, or resolving after being unlocked: blocks of the cover's own colours.
            image.paste(self.veil(index, cover, stage or 0), thumb[:2])
        else:
            image.paste(self.opaque_cover(index, cover, elapsed is not None), thumb[:2])
        if 0 < progress < 1:
            # The captions lie below the cover: only there does the title replace "Chapter N".
            box = 0, thumb[3], *size
            image.paste(self.card_face(key, font, sx, sy, cover is None, True, True).crop(box), box[:2],
                        self.dissolve_mask(index, progress, size, top=thumb[3]))
        draw = ImageDraw.Draw(image)
        outline = c('#f4d873') if selected else c('#626262')
        glow = self.reveal_glow(index) if unlocked else None
        if glow is not None:
            bright, accent, rest = (tuple(int(c(colour)[i:i + 2], 16) for i in (1, 3, 5))
                                    for colour in ('#eeeeee', '#f4d873', outline))
            lit = self.GLOW_IN + self.GLOW_HOLD
            if glow < self.GLOW_IN:
                # It brightens as it dims: a fade in, not a sudden white border.
                rise = (glow * self.REVEAL_RATE + 1) / (self.GLOW_IN * self.REVEAL_RATE + 1)
                outline = tuple(round(a + (b - a) * rise) for a, b in zip(rest, bright))
            else:
                cool = max(0, min(1, (glow - lit) / self.GLOW_COOL))
                fade = max(0, min(1, (glow - lit - self.GLOW_COOL) / max(.01, self.REVEAL_GLOW - lit - self.GLOW_COOL)))
                shade = tuple(round(a + (b - a) * cool) for a, b in zip(bright, accent))
                outline = tuple(round(a + (b - a) * fade) for a, b in zip(shade, rest))   # back to the card's own border
            if glow < self.GLOW_SWEEP and cover is not None:
                # A band of light crosses the cover from left to right, leaning like a
                # reflection on glass, with a thin second one behind it. Hard-edged.
                wide, tall = cover.size
                lean = tall * .6
                head = -wide * .25 + (wide * 1.5 + lean) * glow / self.GLOW_SWEEP
                shine = Image.new('L', cover.size, 0)
                pen = ImageDraw.Draw(shine)
                for offset, breadth in ((0, wide * .16), (wide * .23, wide * .04)):
                    right, left = head - offset, head - offset - breadth
                    pen.polygon(((left, 0), (right, 0), (right - lean, tall), (left - lean, tall)), fill=90)
                if lit_box := shine.getbbox():
                    image.paste(bright, (thumb[0] + lit_box[0], thumb[1] + lit_box[1],
                                         thumb[0] + lit_box[2], thumb[1] + lit_box[3]), shine.crop(lit_box))
        # Last, so that neither the picture nor the title's band lies over the border.
        draw.rectangle((0, 0, size[0] - 1, size[1] - 1), outline=outline, width=stroke * (2 if selected else 1))
        if elapsed is None:
            self.card_cache[key] = image
        return image

    def card_face(self, key, font, sx, sy, plain, named, keep):
        """A card without its cover or border: its background, the title's band and
        either caption, "Chapter N" or the title (named). A plain card, without a
        cover, shows why instead. keep holds it for the frames of a reveal."""
        face_key = *key, plain, named
        if face_key in self.reveal_cache:
            return self.reveal_cache[face_key]
        index, _font, size, selected, unlocked = key[:5]
        image = Image.new('RGBA', size, c('#252525'))
        draw = ImageDraw.Draw(image)
        stroke = max(1, round(min(sx, sy)))
        thumb_bottom = 2 + (self.CARD_WIDTH - 4) * 9 / 16
        thumb_rect = (2, 2, self.CARD_WIDTH - 2, thumb_bottom)
        if plain:
            if unlocked:
                self.caption(image, font, 'Unavailable', thumb_rect, c('#999999'), .7, sx, sy)
            else:
                draw.rectangle(tuple(round(value * (sx if i % 2 == 0 else sy)) for i, value in enumerate(thumb_rect)),
                               fill=c('#101010'))
        band = c('#493c25') if selected else c('#252525')
        draw.rectangle((stroke, round((thumb_bottom + 1) * sy), size[0] - stroke - 1, size[1] - stroke - 1), fill=band)
        caption_rect = (2, thumb_bottom + 1, self.CARD_WIDTH - 2, self.CARD_HEIGHT - 1)
        if named:
            self.caption(image, font, self.chapters[index].title, caption_rect,
                         c('#f4d873') if selected else c('#eeeeee'), .72, sx, sy)
        else:
            self.caption(image, font, f'Chapter {index + 1}', caption_rect,
                         c('#f4d873') if selected else c('#999999'), .72, sx, sy)
        image = image.convert('RGB')
        if keep:
            self.reveal_cache[face_key] = image
        return image

    def opaque_cover(self, index, cover, keep):
        """The cover as the card shows it, laid on the card's own background."""
        key = index, cover.size, 'opaque'
        if key in self.reveal_cache:
            return self.reveal_cache[key]
        image = Image.alpha_composite(Image.new('RGBA', cover.size, c('#252525')), cover).convert('RGB')
        if keep:
            self.reveal_cache[key] = image
        return image

    def title_dissolve(self, stage):
        """How much of the title has replaced "Chapter N": 0 to 1, in whole reveal frames."""
        if stage is None:
            return 1
        first, last = self.TITLE_DISSOLVE
        start, end = first * self.reveal_stages, last * self.reveal_stages
        return max(0.0, min(1.0, (stage - start) / (end - start)))

    def dissolve_mask(self, index, progress, size, *, top=0):
        """Which pixels already show the title, the way the game's story text dissolves
        (DrawDisolveData 15:31ba, pop2.intro.dissolve_words): the card is cut into groups
        of four page pixels a row, taken in a shuffled order; the first pass copies one
        pair of each group (alternately the left and the right pair), the second pass
        their other pair in the same order. Hard-edged, nothing blended. The mask
        covers the card's rows from top down."""
        # Each pixel's turn, scaled to the card once for all the frames of a reveal.
        key = index, 'dissolve', size, top
        if key not in self.reveal_cache:
            rank = Image.fromarray(self.dissolve_rank(index), 'I')
            width, height = rank.size
            rank = rank.resize((round(width * size[0] / self.CARD_WIDTH), round(height * size[1] / self.CARD_HEIGHT)),
                               Image.Resampling.NEAREST).crop((0, top, *size))
            self.reveal_cache[key] = np.asarray(rank), width * height
        rank, count = self.reveal_cache[key]
        shown = rank < int(progress * count / 2 + 1e-6)   # pairs copied so far, of two per group
        return Image.fromarray(np.where(shown, 255, 0).astype(np.uint8), 'L')

    def dissolve_rank(self, index):
        """When each of a card's page pixels takes the title's, in its dissolve."""
        width = max(4, math.ceil(self.CARD_WIDTH / 4) * 4)
        height = max(1, math.ceil(self.CARD_HEIGHT))
        key = index, 'dissolve', width, height
        if key not in self.image_cache:
            columns = width // 4
            count = columns * height
            order = list(range(count))
            random.Random(index).shuffle(order)
            groups = np.asarray(order, dtype=np.intp)
            first = np.arange(count) % 2          # which pair of its group the first pass copies
            rank = np.empty((height, width), dtype=np.int32)
            rows, lefts = groups // columns, groups % columns * 4
            for pair, when in ((first, np.arange(count)), (1 - first, count + np.arange(count))):
                for half in (0, 1):
                    rank[rows, lefts + pair * 2 + half] = when
            self.image_cache[key] = rank
        return self.image_cache[key]

    def veil(self, index, cover, stage):
        """The cover at one stage of its veil: 0 as a locked chapter shows it, reveal_stages whole."""
        # Only the locked veil is kept: a reveal shows each later stage once, and
        # keeping them all filled the cache until it dropped every cover.
        key = index, cover.size, 'veil', stage, menu_theme.current().name
        if key in self.image_cache:
            return self.image_cache[key]
        if stage >= self.reveal_stages:
            picture = cover.convert('RGB')
        else:
            columns = (self.VEIL_COLUMNS, *self.REVEAL_COLUMNS)[stage]
            rgb = index, cover.size, 'rgb'
            if rgb in self.reveal_cache:
                source = self.reveal_cache[rgb]
            else:
                source = cover.convert('RGB')
                if stage:   # a reveal's: its other stages need it too
                    self.reveal_cache[rgb] = source
            blocks = source.resize(
                (columns, max(1, round(columns * cover.height / cover.width))), Image.Resampling.BOX)
            depth = self.VEIL_DEPTH * (1 - stage / self.reveal_stages)
            blocks = Image.blend(blocks, Image.new('RGB', blocks.size, c('#101010')), depth)
            picture = blocks.resize(cover.size, Image.Resampling.NEAREST)
        if stage == 0:
            self.image_cache[key] = picture
        return picture

    def refresh_reveal(self, font, sx, sy):
        """Redraw the cards whose reveal has moved on, straight into the cached grid.

        Only those cards are drawn, not the shelf, and only when a reveal has
        reached its next frame; a card out of sight waits until it scrolls into
        view or settles. Each redrawn card is also kept in ``reveal_patches``, as
        (x, y, picture, moving) in the grid's pixels, for a presenter that holds a
        copy of the grid (the retained Tk photo) to bring up to date. moving is
        true while the card has further frames to show.
        """
        if self.grid_cache is None:
            return
        grid = self.grid_cache[1]
        for index in set(self.reveal) | set(self.reveal_drawn):
            elapsed = self.reveal_frame(index)
            if index in self.reveal_drawn and self.reveal_drawn[index] == elapsed:
                continue
            shown = self.card_rect(index)
            if elapsed is not None and not (shown[2] > self.STRIP[0] and shown[0] < self.STRIP[2]):
                continue   # out of sight: drawn once it scrolls into view, or settles
            rect = self.card_rect(index, offset=0)
            position = (round((rect[0] - self.STRIP[0] + self.GRID_PADDING) * sx), round((rect[1] - self.STRIP[1]) * sy))
            card = self.card_image(index, font, sx, sy)
            grid.paste(card, position)
            self.reveal_patches[index] = (*position, card, elapsed is not None)
            if elapsed is None:
                del self.reveal_drawn[index]
            else:
                self.reveal_drawn[index] = elapsed
        if not self.reveal and not self.reveal_drawn:
            self.reveal_cache.clear()

    def take_reveal_patches(self):
        patches, self.reveal_patches = tuple(self.reveal_patches.values()), {}
        return patches

    def hover_border(self, scale):
        """Grid-relative pixels, shared by captures and the retained Tk overlay."""
        index = self.hovered - 100 if self.hovered is not None else -1
        if not 0 <= index < len(self.chapters) or index == self.index:
            return None
        rect = self.card_rect(index, offset=0)
        x = round((rect[0] - self.STRIP[0] + self.GRID_PADDING) * scale)
        y = round((rect[1] - self.STRIP[1]) * scale)
        width, height = round(self.CARD_WIDTH * scale), round(self.CARD_HEIGHT * scale)
        stroke = max(1, round(scale))
        return ((x, y, x + width, y + stroke), (x, y + height - stroke, x + width, y + height),
                (x, y, x + stroke, y + height), (x + width - stroke, y, x + width, y + height))

    def framed(self, size):
        """The framed panel as draw lays it on a visible picture of this size: (its
        rectangle, the page's point to the picture's pixel, how far its frame may
        reach), for menu_theme.scaled_frame."""
        scale = size[1] / 384

        def point(x, y):
            return round((x - 1) * scale), round(y * scale)

        return tuple(round(value) for value in self.PANEL), point, (1, 0, math.floor(size[0] / scale), 383)

    def prepare(self, viewport, font, *, visible=False, background_key=None):
        """Bring the page's ground and its shelf of cards up to date for ``viewport``, as
        draw() lays them; gives back the scale. When only the selected chapter has moved,
        the shelf drawn last is drawn over where it changed, the card reached and the one
        left (listed in ``reveal_patches`` for a presenter's copy of the shelf), and the
        ground only where its message lies (``ground_redrawn``): at 3440x1440, drawing them
        whole and showing them took about 80 ms of each step."""
        self.layout(viewport.size, visible=visible)
        sx = sy = viewport.height / 384
        ox = int(visible)
        stroke = max(1, round(min(sx, sy)))

        def point(x, y):
            return round((x - ox) * sx), round(y * sy)

        def bounds(rect):
            return *point(*rect[:2]), *point(*rect[2:])

        # The moving region and static frame are composed once per UI state.
        # Animation only crops/pastes the cached grid and updates its scrollbar;
        # there is no font drawing, asset IO or thumbnail resampling per frame.
        theme = menu_theme.current()
        key = (viewport.size, visible, background_key or id(viewport), id(font), self.unlocked, self.developer,
               self.focus, self.hovered if self.hovered in (1, 2) else None, self.error, self.collection.error,
               theme.name)
        if self.background_cache is None or self.background_cache[0] != key:
            message = self.error or self.collection.error or (
                'Continue the story to unlock this chapter.' if not self.unlocked else '')
            colour = c('#ff9b9b') if self.error else c('#999999')
            line = (self.TRACK[0] - ox, 350, self.TRACK[2] - ox, 362)
            # All the ground shows but its message, which lies within box.
            plain_key = key[:4] + key[5:8] + key[10:]
            box = (max(0, math.floor(line[0] * sx) - 1), max(0, math.floor(line[1] * sy) - 1),
                   min(viewport.width, math.ceil(line[2] * sx) + 1),
                   min(viewport.height, math.ceil(line[3] * sy) + 1))
            kept, band = self.background_cache, self.ground_band
            if kept is not None and band is not None and band[0] == plain_key and band[1] == box:
                # The same ground with another message: only its line is drawn again.
                part = band[2].copy()
                self.caption(part, font, message, line, colour, .45, sx, sy, origin=box[:2])
                image = kept[1].copy()
                image.paste(part.convert('RGB'), box[:2])
                self.ground_redrawn = kept[0], box
                self.background_cache = key, image
            else:
                # As alpha_composite lays black over it, in less than half the time (dimmed).
                base = menu_theme.dimmed(viewport if viewport.mode == 'RGBA' else viewport.convert('RGBA'),
                                         max(145, theme.dim) if theme.frame else 145)
                draw = ImageDraw.Draw(base)
                limit = (ox, 0, math.floor(viewport.width / sx) + ox - 1, 383)
                if not menu_theme.panel_scaled(base, tuple(round(value) for value in self.PANEL), point, limit):
                    draw.rectangle(bounds(self.PANEL), fill=c('#181818'), outline=c('#8c7954'), width=stroke)
                title = 'Cutscene Viewer - Dev Tools' if self.developer else 'Cutscene Viewer'
                self.caption(base, font, title,
                             (self.STRIP[0] - ox, 19, self.STRIP[2] - ox, 51), c('#f4d873'), 1, sx, sy)
                self.ground_band = plain_key, box, base.crop(box)
                self.caption(base, font, message, line, colour, .45, sx, sy)
                self.ground_redrawn = None
                self.background_cache = key, base.convert('RGB')
        region = bounds(self.STRIP)
        width, height = region[2] - region[0], region[3] - region[1]
        grid_key = (viewport.size, visible, id(font), self.index,
                    tuple(sorted(self.collection.seen)), self.chapters, self.developer, theme.name)
        kept = self.grid_cache
        if (kept is not None and kept[0] != grid_key and self.grid_in_place and not self.reveal
                and not self.reveal_drawn and kept[0][:3] + kept[0][4:] == grid_key[:3] + grid_key[4:]):
            # Only the selection moved: the card it reached and the one it left are drawn over.
            grid = kept[1]
            for index in sorted({kept[0][3], self.index}):
                if not 0 <= index < len(self.chapters):
                    continue
                rect = self.card_rect(index, offset=0)
                position = (round((rect[0] - self.STRIP[0] + self.GRID_PADDING) * sx),
                            round((rect[1] - self.STRIP[1]) * sy))
                card = self.card_image(index, font, sx, sy)
                grid.paste(card, position)
                self.reveal_patches[index] = (*position, card, False)
            self.grid_cache = grid_key, grid
        elif kept is None or kept[0] != grid_key:
            grid = Image.new('RGB', (width + round((self.max_scroll + 2 * self.GRID_PADDING) * sx), height), c('#181818'))
            for index in range(len(self.chapters)):
                rect = self.card_rect(index, offset=0)
                card = self.card_image(index, font, sx, sy)
                grid.paste(card, (round((rect[0] - self.STRIP[0] + self.GRID_PADDING) * sx),
                                  round((rect[1] - self.STRIP[1]) * sy)))
            self.grid_cache = grid_key, grid
            self.reveal_drawn, self.reveal_patches = {index: self.reveal_frame(index) for index in self.reveal}, {}
        else:
            self.refresh_reveal(font, sx, sy)
        if len(self.text_cache) > 600:
            self.text_cache.clear()
        if len(self.image_cache) > 60:
            self.image_cache.clear()
        if len(self.card_cache) > 90:
            self.card_cache.clear()
        return sx, sy

    def draw(self, viewport, font, *, visible=False, background_key=None):
        sx, sy = self.prepare(viewport, font, visible=visible, background_key=background_key)
        ox = int(visible)
        region = (round((self.STRIP[0] - ox) * sx), round(self.STRIP[1] * sy),
                  round((self.STRIP[2] - ox) * sx), round(self.STRIP[3] * sy))
        width, height = region[2] - region[0], region[3] - region[1]
        image = self.background_cache[1].copy()
        left = round(self.display_scroll * sx) + round(self.GRID_PADDING * sx)
        strip = self.grid_cache[1].crop((left, 0, left + width, height))
        if border := self.hover_border(sx):
            draw = ImageDraw.Draw(strip)
            for x1, y1, x2, y2 in border:
                draw.rectangle((x1 - left, y1, x2 - left - 1, y2 - 1), fill=c('#c6b58c'))
        image.paste(strip, region[:2])
        self.draw_scroll_controls(image, sx, sy, ox=ox)
        return image

    def draw_scroll_controls(self, image, sx, sy, *, ox=0, origin=(0, 0)):
        """Also draw directly into small retained-photo patches during motion."""
        def point(x, y):
            return round((x - ox) * sx) - origin[0], round(y * sy) - origin[1]

        def bounds(rect):
            return *point(*rect[:2]), *point(*rect[2:])

        draw = ImageDraw.Draw(image)
        stroke = max(1, round(min(sx, sy)))
        for rect, direction, enabled in ((self.PREVIOUS, -1, self.scroll_target > 0),
                                         (self.NEXT, 1, self.scroll_target < self.max_scroll)):
            x, y = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
            draw.line((point(x - direction * 2, y - 5), point(x + direction * 2, y),
                       point(x - direction * 2, y + 5)), fill=c('#f4d873') if enabled else c('#505050'), width=stroke)
        draw.rectangle(bounds(self.TRACK), fill=c('#282828'))
        track_width = self.TRACK[2] - self.TRACK[0]
        fraction = self.STRIP[2] - self.STRIP[0]
        thumb_width = track_width * fraction / (fraction + self.max_scroll)
        start = self.TRACK[0] + (track_width - thumb_width) * (self.scroll / self.max_scroll if self.max_scroll else 0)
        draw.rectangle(bounds((start, self.TRACK[1] + 1, start + thumb_width, self.TRACK[3] - 1)), fill=c('#999076'))
