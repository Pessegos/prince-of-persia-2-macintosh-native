"""A retained Tk viewport: move cached artwork instead of copying its pixels."""

import tkinter as tk
from types import SimpleNamespace

from PIL import ImageDraw, ImageTk

from pop2.display_filters import interface_period
from pop2.menu_theme import c


class CrtShelf:
    """Cache the distinct horizontal alignments of the grille across the width
    of the shelf, so a scroll moves a Tk image even at 4K. Prepare offscreen
    columns in small steps and refresh changed cards only as needed."""

    def __init__(self, canvas, renderer, profile, grid, top, height):
        self.canvas, self.renderer, self.profile = canvas, renderer, profile
        self.grid, self.top, self.height = grid, top, height
        self.photos = {}
        self.pending = None
        self.hover = None
        self.step = max(1, 400_000 // grid.height)  # bound work per Tk callback
        if profile.startswith('slang:'):
            pattern = renderer.pattern(profile, height)
            self.period = 1 if pattern is None else pattern.shape[1]
        else:
            self.period = interface_period(profile)
        self.missing = {(p, x) for p in range(self.period) for x in range(0, grid.width, self.step)}
        self.changes = [set() for _ in range(self.period)]

    def close(self):
        if self.pending is not None:
            self.canvas.after_cancel(self.pending)
        for _, holder in self.photos.values():
            holder.destroy()
        self.photos.clear()

    def pixels(self, phase, box, border=None):
        part = self.grid.crop(box)
        if border:
            draw = ImageDraw.Draw(part)
            for x1, y1, x2, y2 in border:
                draw.rectangle((x1 - box[0], y1 - box[1], x2 - box[0] - 1, y2 - box[1] - 1),
                               fill=c('#c6b58c'))
        return self.renderer.interface(part, self.profile, (box[0] + phase, self.top + box[1]), self.height)

    def fill(self, phase, x):
        from pop2.window_controls import photo_holder, put_patch

        if phase not in self.photos:
            photo = ImageTk.PhotoImage('RGB', self.grid.size, master=self.canvas)
            self.photos[phase] = photo, photo_holder(self.canvas, photo)
        box = (x, 0, min(self.grid.width, x + self.step), self.grid.height)
        put_patch(self.photos[phase][0], self.pixels(phase, box), x, 0)
        self.missing.remove((phase, x))

    def prepare(self):
        self.pending = None
        if self.missing:
            self.fill(*next(iter(self.missing)))
            if self.missing:
                self.pending = self.canvas.after(1, self.prepare)

    def photo(self, strip, box, offset, patches, border):
        from pop2.window_controls import put_patch

        phase = (box[0] - offset) % self.period
        # Cover the visible area first, then prepare the rest between events.
        end = min(self.grid.width, offset + box[2] - box[0])
        for x in range(max(0, offset // self.step * self.step), end, self.step):
            if (phase, x) in self.missing:
                self.fill(phase, x)
        if self.pending is None and self.missing:
            self.pending = self.canvas.after(1, self.prepare)
        photo = self.photos[phase][0]
        for x, y, card, _ in patches:
            for dirty in self.changes:
                dirty.add((x, y, x + card.width, y + card.height))
        for rect in self.changes[phase]:
            put_patch(photo, self.pixels(phase, rect), *rect[:2])
        self.changes[phase].clear()
        if self.hover != (phase, border) or patches:
            strip.clear_overlays()
            if border:
                rect = (*border[0][:2], *border[1][2:])
                strip.overlay(rect[:2], self.pixels(phase, rect, border))
            self.hover = phase, border
        return photo


class CutsceneStrip:
    def __init__(self, scene):
        self.scene = scene
        self.canvas = tk.Canvas(scene.canvas, bg=c('#181818'), borderwidth=0,
                                highlightthickness=0, takefocus=0)
        self.canvas.bindtags(('DevelopmentInput', *self.canvas.bindtags()))
        self.item = self.canvas.create_image(0, 0, anchor='nw', tags='content')
        self.borders = tuple(self.canvas.create_rectangle(0, 0, 0, 0, width=0,
                            fill=c('#c6b58c'), state='hidden', tags='content') for _ in range(4))
        self.border = None
        self.region = None
        self.photo = None
        self.offset = None
        self.shown = False
        self.overlays = {}   # grid position -> (canvas item, its photo)
        self.crt = None
        for sequence, callback in (
                ('<Button-1>', scene.dev_click), ('<Double-Button-1>', scene.dev_double_click),
                ('<ButtonRelease-1>', scene.dev_release), ('<Motion>', scene.dev_hover),
                ('<B1-Motion>', scene.dev_hover), ('<MouseWheel>', scene.mouse_wheel),
                ('<Button-4>', scene.dev_scroll), ('<Button-5>', scene.dev_scroll)):
            self.canvas.bind(sequence, self.forward(callback))
        self.canvas.bind('<Leave>', self.leave)

    def forward(self, callback):
        def dispatch(event):
            values = vars(event).copy()
            values['x'] += self.region[0]
            values['y'] += self.region[1]
            return callback(SimpleNamespace(**values))
        return dispatch

    def leave(self, event):
        # An implicit button grab must continue a drag outside this viewport.
        if not event.state & 0x100:
            return self.scene.dev_pointer_leave(event)

    def show(self, region, photo, offset):
        if photo is not self.photo:
            self.canvas.itemconfigure(self.item, image=photo)
            self.photo = photo
        if offset != self.offset:
            self.canvas.move('content', (self.offset or 0) - offset, 0)
            self.offset = offset
        if region != self.region or not self.shown:
            self.canvas.place(x=region[0], y=region[1], width=region[2] - region[0],
                              height=region[3] - region[1])
            self.region = region
            self.shown = True

    def highlight(self, border):
        if border == self.border:
            return
        self.border = border
        for item, rect in zip(self.borders, border or (None,) * 4):
            self.canvas.itemconfigure(item, state='normal' if rect is not None else 'hidden')
            if rect is not None:
                x1, y1, x2, y2 = rect
                self.canvas.coords(item, x1 - self.offset, y1, x2 - self.offset, y2)

    def overlay(self, position, picture):
        """Show a card that changes on every frame of its reveal in a photo of its own,
        over the strip's. Tk rescans the whole of a photo whenever a part of it
        changes: copying each frame into the wide strip cost several times more."""
        entry = self.overlays.get(position)
        if entry is not None and (entry[1].width(), entry[1].height()) == picture.size:
            entry[1].paste(picture)
            return
        self.drop_overlay(position)
        photo = ImageTk.PhotoImage(picture, master=self.canvas)
        item = self.canvas.create_image(position[0] - (self.offset or 0), position[1], anchor='nw',
                                        image=photo, tags='content')
        self.canvas.tag_lower(item, self.borders[0])   # under the hover border
        self.overlays[position] = item, photo

    def drop_overlay(self, position):
        entry = self.overlays.pop(position, None)
        if entry is not None:
            self.canvas.delete(entry[0])

    def clear_overlays(self):
        for position in tuple(self.overlays):
            self.drop_overlay(position)

    def hide(self):
        if self.shown:
            self.canvas.place_forget()
            self.shown = False

    def drop_crt(self):
        if self.crt is not None:
            self.crt.close()
            self.crt = None
            self.clear_overlays()

    def close(self):
        self.drop_crt()
        self.canvas.destroy()
