"""One movable System 7 panel over the harbour. Coordinates are logical pixels."""

from functools import lru_cache, partial
from math import ceil, cos, floor, pi, sqrt

import numpy as np
from PIL import Image, ImageDraw

from . import panels, scenery, transfer, widgets
from .harbour import Harbour, Paper, Orbit, TICK, TIDE, STAR_TICK, NEAREST, ease

HOME = panels.LEFT, panels.TOP, panels.RIGHT, panels.BOTTOM
MENU_BAR = ("dome", "File", "Help")
BAR_CONTROLS = (*MENU_BAR, "scenery", "mute", "theme")
MUTE_STEP = 2 * TICK
MUTE_DURATION = (len(panels.MUSIC_MARKS) - 1) * MUTE_STEP
DURATIONS = {
    "minimize": 12,
    "restore": 12,
    "shade": 12,
    "ready": 27,
    "play": 49,
    "return": 42,
}


def contains(box, x, y):
    l, t, r, b = box
    return l <= x <= r and t <= y <= b


def shift(box, dx, dy):
    l, t, r, b = box
    return l + dx, t + dy, r + dx, b + dy


def position(box, preferred, *, inset=0):
    x, y, r, b = box
    if preferred:
        left, top = preferred
        x1 = max(inset, min(477 - (r - x), left))
        y1 = max(widgets.BAR + 1 + inset, min(297 - (b - y), top))
        return shift(box, x1 - x, y1 - y)
    return box


def outline(image, box, dotted=False, *, contrast=False):
    draw = ImageDraw.Draw(image)
    x, y, r, b = box
    if dotted:
        if contrast:
            draw.rectangle((2 * x, 2 * y, 2 * r + 1, 2 * b + 1), outline="#10142a", width=2)
        points = [(a, h) for a in range(x, r + 1, 2) for h in (y, b)]
        points.extend((a, h) for a in (x, r) for h in range(y + 2, b, 2))
        for a, h in points:
            draw.rectangle((2 * a, 2 * h, 2 * a + 1, 2 * h + 1), fill="#fff5d6")
    else:
        draw.rectangle((2 * x, 2 * y, 2 * r + 1, 2 * b + 1), outline="#fff5d6", width=2)


def icon_outline(tile, caption):
    """Stipple the silhouette, leaving the disk's shutter and paper clear."""
    ink = widgets.I
    mask = ~np.isin(tile, (panels.BLANK, ink["shut"], ink["label"], ink["label_ln"]))
    mask[caption + 1 : caption + 10, 1:-2] = False
    y, x = np.indices(tile.shape)
    rgba = np.zeros((*tile.shape, 4), dtype=np.uint8)
    rgba[mask] = (16, 20, 42, 255)
    rgba[mask & ((x + y) % 2 == 0)] = (255, 245, 214, 255)
    rgba[mask & (y < caption), 3] = 195
    h, w = tile.shape
    return Image.fromarray(rgba).resize((2 * w, 2 * h), NEAREST)


def trail(image, window, icon, tick, inward):
    for k in range(max(tick - 2, 0), min(tick + 1, 11)):
        t = (k if inward else 10 - k) / 10
        u = t * (1.55 - 0.55 * t)
        box = [
            round(a + (b - a) * (t if j % 2 else u))
            for j, (a, b) in enumerate(zip(window, icon))
        ]
        outline(image, box)


def gate(image, tick):
    """Iris in to the last light in the palace. Leave a black frame for the intro."""
    scale = (1 - ease((tick - 12) / 37)) ** 1.65
    cx, cy = 109 + round(131 * scale**1.35), 193 - round(43 * scale)
    radius = 260 * scale
    mask = Image.new("RGBA", (480, 300), "#050611" if tick < 48 else "black")
    draw = ImageDraw.Draw(mask)

    def arch(r, ink):
        spring = cy - 0.55 * r
        for y in range(max(0, ceil(spring - 1.4 * r)), min(299, floor(cy + r)) + 1):
            height = max(0, spring - y)
            half = floor(sqrt(max(0, (1.48 * r) ** 2 - height**2)) - 0.48 * r)
            if half >= 0:
                draw.line((cx - half, y, cx + half, y), fill=ink)

    if radius > 4:
        for extra, ink in (
            (5, "#222845"),
            (4, "#0c1025"),
            (2, "#b57639"),
            (1, "#ffdb85"),
        ):
            arch(radius + extra, ink)
    if radius >= 0.5:
        arch(radius, (0, 0, 0, 0))
    overlay = mask.resize(image.size, NEAREST)
    image.paste(overlay, (0, 0), overlay)


class Desktop:
    def __init__(self, night, version):
        self.art = Harbour()
        self.orbit = Orbit(night)
        self.scene = scenery.Scenery()
        self.preferred = None
        self.icon_positions = {}
        self.menu = None
        self.lit = None
        self.focus = None
        self.selected = False
        self.minimized = False
        self.folded = False
        self.motion = None
        self._mute_end = 0.0
        self.target = None
        self.box = HOME
        self.hits = {}
        self.default = None
        self.slot = self.orbit.slot(0)
        self._key = None
        self._desk = lru_cache(maxsize=3)(panels.desktop)
        # A cached bound method would keep this whole desktop (including
        # the harbour arrays) alive after Play until cyclic GC runs.
        sheet = partial(panels.sheet, portrait=self.art.portrait, version=version)
        self._sheet = lru_cache(maxsize=2)(sheet)

    def close(self):
        self.art.close()
        self._sheet.cache_clear()
        self._desk.cache_clear()

    def hit(self, x, y):
        if self.motion:
            return None
        if self.scene.active:
            return self.sky_hit(x, y)
        for action, box in self.hits.items():
            if contains(box, x, y):
                return action
        if self.menu:
            return "dismiss"
        if not self.minimized and contains(self.box, x, y):
            return None
        return self.sky_hit(x, y)

    def sky_hit(self, x, y):
        _, _, cx, cy = self.art.travel[self.slot]
        if cy >= 0 and (x - cx) ** 2 + (y - cy) ** 2 <= 14**2:
            return "theme"
        return None

    def toggle_scene(self, now):
        source = self.icon_bounds if self.minimized else self.box
        self.scene.toggle(now, source)
        self.focus = self.lit = self.menu = self.target = None
        self.selected = False
        self._key = None

    def reset(self):
        self.motion = self.menu = self.focus = self.lit = self.target = None
        self.minimized = self.folded = self.selected = False

    def controls(self):
        """Only visible targets, in panel order followed by the menu bar."""
        if self.scene.active:
            return []
        rows = [
            k for k in self.hits if k not in BAR_CONTROLS and k not in ("title", "minimize")
        ]
        if self.menu:
            return rows
        rows.sort(key=lambda k: (self.hits[k][1], self.hits[k][0]))
        if "minimize" in self.hits:
            rows.append("minimize")
        return rows + [k for k in BAR_CONTROLS if k in self.hits]

    def animate(self, name, now):
        self.menu = self.focus = self.lit = self.target = None
        self.motion = name
        self.started = now
        self.source = self.icon if self.minimized else self.box

    def step(self, now):
        return int((now - self.started) / TICK) if self.motion else 0

    def animate_mute(self, now):
        # A second click retraces just the part already played. Keep this
        # independent of panel motion so the controls stay responsive.
        remaining = max(0.0, self._mute_end - now)
        self._mute_end = now + MUTE_DURATION - remaining

    def _mute_steps_left(self, now):
        remaining = min(MUTE_DURATION, max(0.0, self._mute_end - now))
        return round(remaining / MUTE_STEP)

    def next_frame(self, now):
        """Aim at the original animation clock even after a late callback."""
        return self.scene.deadline(now, self._animation_deadline(now))

    def _animation_deadline(self, now):
        if self.motion:
            return self.started + (self.step(now) + 1) * TICK
        position = self.orbit.position(now)
        if position != self.orbit.target:
            # Orbit.slot rounds to the nearest pose. Aim at the centre of
            # the next one, including when a second click reverses the arc.
            direction = 1 if position < self.orbit.target else -1
            return now + abs(round(position) + direction - position) * TICK
        if self.art.meteor:
            start = self.art.meteor[0]
            return start + (int((now - start) / STAR_TICK) + 1) * STAR_TICK
        tide = (int(now / TIDE) + 1) * TIDE
        steps = self._mute_steps_left(now)
        if steps:
            return min(tide, self._mute_end - (steps - 1) * MUTE_STEP)
        return tide

    def finish(self, now):
        """Return the completed animation to the controller once."""
        name = self.motion
        if not name or self.step(now) < DURATIONS[name]:
            return None
        self.motion = None
        if name == "shade":
            self.folded = not self.folded
        if name in ("minimize", "restore"):
            self.minimized = name == "minimize"
            self.selected = False
        return name

    def _icon(self, c, files):
        self.icon_name = "files" if files else "launcher"
        name = "Game Files" if files else "Launcher"
        half = (widgets.pf.width(widgets.pf.SMALL, name) + 1) // 2 + 2
        cx = min(446, 472 - half)
        y = 30 if files else 37
        # Position the whole tile, including the caption and its hit margin.
        box = (cx - half, 28, cx + half, 28 + y + 11)
        bounds = position(box, self.icon_positions.get(self.icon_name), inset=2)
        self.icon_bounds = bounds  # Include the caption even if a menu owns the hits.
        left, top, right, bottom = bounds
        tile = np.full((y + 12, 2 * half + 1), panels.BLANK, np.uint8)
        if files:
            panels.icon(tile, "files", half - 10, 7)
            self.icon = shift((-13, 5, 12, 27), left + half, top)
        else:
            tile[2:34, half - 16 : half + 16] = self.art.portrait
            self.icon = shift((-16, 2, 15, 33), left + half, top)
        tile[y : y + 11, :2 * half] = panels.PEN["y" if self.selected else "w"]
        widgets.text(tile, half, y + 2, name, "ink", anchor="c")
        np.copyto(c[top : bottom + 1, left : right + 1], tile, where=tile != panels.BLANK)
        if self.selected:
            self.drag_outline = icon_outline(tile, y)
        if not self.menu:
            self.hits["restore"] = bounds

    def icon_target(self):
        return position(self.hits["restore"], self.target, inset=2)[:2]

    def _panel(self, c, sheet, tick):
        art, box, hits, default = sheet
        x, y, r, b = box
        fold = 12 if self.folded else 0
        if self.motion == "shade":
            fold = abs(fold - tick)
        cut = round((b - y - 13) * (0.5 - 0.5 * cos(pi * fold / 12)))
        self.box = position((x, y, r, b - cut), self.preferred)
        left, top, right, bottom = self.box
        pixels = art[y : b + 3, x : r + 3]
        if cut:
            pixels = np.vstack((pixels[:13], pixels[13 + cut :]))
        region = c[top : bottom + 3, left : right + 3]
        np.copyto(region, pixels, where=pixels != panels.BLANK)
        if not self.menu:
            self.hits["minimize"] = (left, top, left + 21, top + 12)
            self.hits["title"] = (left + 22, top, right, top + 12)
            if not fold:
                self.default = default
                self.hits.update(
                    {k: shift(v, left - x, top - y) for k, v in hits.items()}
                )
            else:
                self.default = "shade"

    def _paper(self, page, tick, options, mute_steps, pose):
        options = options.copy()
        busy = options.pop("busy", False)
        base, hits, drop = self._desk(
            self.menu,
            (self.lit or self.focus) if self.menu else None,
            options["installed"],
            busy or page == "progress",
        )
        c = base.copy()
        self.hits = hits.copy()
        music = options.get("music")
        if music is not None:
            self.hits["mute"] = panels.music_button(c, music == 0, mute_steps)
        scenery.button(c, pose)
        if not self.menu:
            self.hits["scenery"] = scenery.BOUNDS
        self.default = None
        if self.motion == "ready":
            x, y, *_ = self.source
            folder = transfer.transfer(transfer.CYCLE, panels.PEN)[12:36, 127:160]
            left, top = x + 151, y + 30
            self.icon = (left, top, left + 32, top + 23)
            region = c[top : top + 24, left : left + 33]
            np.copyto(region, folder, where=folder != panels.I["face"])
        elif self.motion in ("play", "return"):
            # Keep the desktop visible behind the moving outline.
            pass
        elif self.minimized or self.motion in ("minimize", "restore"):
            self._icon(c, page in ("setup", "files", "progress", "error"))
            self.default = "restore"
        else:
            lit = None if self.menu else self.lit
            if page == "progress":
                # The disk moves every tide tick. Keep the title, details
                # and buttons until a stage, disclosure or hover changes.
                frame = options.pop("tick", 0)
                pct = options.pop("pct", 0)
                template, *controls = self._sheet(page, lit=lit, tick=None, **options)
                panel = template.copy()
                panels.progress_activity(panel, options.get("stage", 0), pct, frame)
                sheet = (panel, *controls)
            else:
                sheet = self._sheet(page, lit=lit, **options)
            self._panel(c, sheet, tick)
        if drop:
            x, y, r, b = drop
            c[y : b + 1, x : r + 1] = base[y : b + 1, x : r + 1]
            self.default = next(
                (k for k in hits if k not in BAR_CONTROLS), None
            )
        return Paper(c, self.art.types)

    def _scene_transition(self, seconds, page, options, mute_steps, phase):
        # Draw one harbour pose. The window itself is visible only during
        # the first two ticks, then just its outlines travel to the button.
        image = self.art.render(seconds, self.slot)
        fold = min(self.slot, len(self.art.travel) - self.slot)
        inks = self.art.paper[fold], self.art.switch[fold]
        base = self._desk(None, None, options["installed"], False)[0].copy()
        if options.get("music") is not None:
            panels.music_button(base, options["music"] == 0, mute_steps)
        scenery.button(base, phase)
        layer = image.copy()
        Paper(base, self.art.types).draw(layer, *inks)
        window = self._paper(page, 0, options, mute_steps, phase) if phase < 3 else None
        return self.scene.draw(image, layer, phase, window, inks)

    def render(self, seconds, page, **options):
        self.slot = self.orbit.slot(seconds)
        phase = round(self.scene.phase(seconds))
        if phase == scenery.LENGTH:
            return self.art.render(seconds, self.slot)
        tick = self.step(seconds)
        mute_steps = self._mute_steps_left(seconds)
        if page == "settings":
            options["night"] = self.orbit.night
        elif page == "progress":
            if self.minimized or (self.folded and not self.motion) or self.motion == "ready":
                # No animated status is visible in the icon or title bar.
                options.pop("pct", None)
                options.pop("tick", None)
            elif options.get("stage") == transfer.DONE:
                options["tick"] = transfer.CYCLE
        if phase:
            return self._scene_transition(seconds, page, options, mute_steps, phase)
        pose = 0
        if self.lit == "scenery" or self.scene.active:
            pose = -5
        elif not self.menu and not self.motion:
            pose = -round(self.scene.hover_phase(seconds))
        key = (
            page,
            self.menu,
            self.focus if self.menu else None,
            self.lit,
            self.preferred,
            self.icon_positions,
            self.minimized,
            self.selected,
            self.folded,
            self.motion,
            tick if self.motion == "shade" else 0,
            mute_steps,
            pose,
            options,
        )
        if key != self._key:
            self.paper = self._paper(page, tick, options, mute_steps, pose)
            self._key = key
        image = self.art.render(seconds, self.slot, self.paper)
        if self.motion == "play":
            if tick < 12:
                trail(image, (0, 0, 479, 299), self.source, tick, False)
            else:
                gate(image, tick)
        elif self.motion == "return":
            # Open from the same palace door, then bring the panel back
            # to its last position. Keep the sea and sky running forward.
            opening = DURATIONS["return"] - 12
            if tick < opening:
                gate(image, 48 - round(36 * tick / opening))
            else:
                trail(
                    image,
                    (0, 0, 479, 299),
                    position(HOME, self.preferred),
                    tick - opening,
                    True,
                )
        elif self.motion == "ready":
            if tick < 12:
                trail(image, self.source, self.icon, tick, True)
            if tick >= 15:
                trail(
                    image, position(HOME, self.preferred), self.icon, tick - 15, False
                )
        elif self.motion in ("minimize", "restore"):
            trail(image, self.box, self.icon, tick, self.motion == "minimize")
        elif self.target and self.minimized:
            x, y = self.icon_target()
            image.alpha_composite(self.drag_outline, (2 * x, 2 * y))
        elif self.target:
            outline(image, position(self.box, self.target), True)
        elif not self.menu and self.focus in self.hits:
            outline(image, self.hits[self.focus], True, contrast=True)
        return image
