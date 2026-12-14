"""Playback of the original harbour artwork. All clocks are in seconds."""

from pathlib import Path
import random

import numpy as np
from PIL import Image

HALF_TURN = 160
TICK = 0.020
TIDE = 0.080
STAR_TICK = 0.040
NEAREST = Image.Resampling.NEAREST


def ease(value, start=0.0, end=1.0):
    t = min(1.0, max(0.0, (value - start) / (end - start)))
    return t * t * (3 - 2 * t)


class Orbit:
    """Travel forward at dawn and dusk. Only the first half can be undone."""

    def __init__(self, night):
        self.target = self.origin = int(night) * HALF_TURN
        self.started = 0.0

    @property
    def night(self):
        return self.target == HALF_TURN

    def position(self, now):
        delta = self.target - self.origin
        distance = min(abs(delta), (now - self.started) / TICK)
        return self.origin + (distance if delta >= 0 else -distance)

    def slot(self, now):
        return round(self.position(now)) % (2 * HALF_TURN)

    def switch(self, now):
        here = self.position(now)
        start = int(here // HALF_TURN) * HALF_TURN
        if here - start >= HALF_TURN / 2:
            return False
        self.origin = here % (2 * HALF_TURN)
        self.started = now
        # The endpoints 0 and 320 both show day. Use the one that is
        # reachable from our current half of the orbit.
        self.target = (
            (0 if self.origin < HALF_TURN else 2 * HALF_TURN)
            if self.night
            else HALF_TURN
        )
        return True


def packed(rgb):
    """Use one four-byte lookup per pixel, also compatible with Pillow."""
    rgba = np.full((*rgb.shape[:-1], 4), 255, "u1")
    rgba[..., :3] = rgb
    return rgba.view("u4")[..., 0]


class Paper:
    """A fixed drawing that can be recoloured without redrawing its typography."""

    def __init__(self, drawing, types):
        self._palette = None
        self.drawing = drawing
        self.types = types
        self.inks = None
        # Paper is either solid or clear. A one-bit mask copies pixels
        # without blending the whole screen on every tide tick.
        mask = Image.fromarray(drawing).point([255] * 255 + [0], "1")
        self.mask = mask.resize((960, 600), NEAREST)

    def _twilight_inks(self):
        # At twilight the stroke edges lead the face by a few ticks. Only
        # then do the four output pixels of a logical pixel differ.
        pixels = np.asarray(Image.fromarray(self.drawing).resize(self.mask.size, NEAREST))
        text = self.types[pixels]
        shadow = np.roll(text, (1, 1), (0, 1))
        highlight = np.roll(text, (-1, -1), (0, 1))
        inks = pixels.astype(np.intp)
        inks[highlight] += 512
        inks[shadow] = pixels[shadow].astype(np.intp) + 256
        return inks

    def draw(self, image, palette, switch):
        if self._palette is not palette:
            if np.array_equal(palette[:512], palette[256:]):
                pixels = palette[self.drawing].view("u1").reshape(300, 480, 4)
                self.layer = Image.fromarray(pixels).resize(self.mask.size, NEAREST)
                self.layer.paste(Image.fromarray(switch), (918, 6))
                self.inks = None
            else:
                if self.inks is None:
                    self.inks = self._twilight_inks()
                pixels = palette[self.inks].view("u1").reshape(600, 960, 4)
                pixels[6:32, 918:944, :3] = switch
                self.layer = Image.fromarray(pixels)
            self._palette = palette
        image.paste(self.layer, (0, 0), self.mask)


class Harbour:
    """Keep the tide running while the sky and paper change independently.

    harbour.npz contains the authored launcher art, including sparse edits
    for the 120 tide poses. Only decode one twilight sky at a time.
    """

    def __init__(self):
        data = self.data = np.load(
            Path(__file__).with_name("harbour.npz"), allow_pickle=False
        )
        self.palette = packed(data["palette"])
        self.first = data["harbour"].reshape(600, 960)
        self.ids = self.first.copy()
        self.frame = 0
        self._level = None
        self.offsets = data["offsets"]
        self.edits = data["changes"]
        self.glint = np.zeros(self.palette.shape[1], bool)
        self.glint[data["glints"]] = True
        self.shore = data["shore"]
        self.hulls = data["hulls"]
        self.travel = data["travel"]
        self.paper = tuple(packed(data["paper"]).reshape(len(self.travel) // 2 + 1, -1))
        self.types = data["type"]
        self.switch = data["switch"]
        self.portrait = data["portrait"]
        self.bands = [
            (int(y), int(width), speed, data[f"strip{i}"], data[f"air{i}"])
            for i, (y, width, speed) in enumerate(data["bands"])
        ]
        # The strips store a presence flag. Give visible pixels full alpha
        # once so the daytime pass can copy all four bytes together.
        for _, _, _, strip, _ in self.bands:
            strip[:, :, 3] = (strip[:, :, 3] != 0) * 255
        self.vx, self.vy, self.vk = (data[key] for key in ("vx", "vy", "vk"))
        self.level, self.veil, self.opacity = (
            data[key] for key in ("level", "veil", "opacity")
        )
        self.trails = [
            (int(x), int(y), data[f"trail{i}"])
            for i, (x, y) in enumerate(data["meteors"])
        ]
        self.meteor = None
        self.next_star = random.uniform(6, 12)

    def close(self):
        self.data.close()

    def shoot(self, seconds):
        self.meteor = (seconds, random.choice(self.trails))
        self.next_star = seconds + random.uniform(6, 12)

    def _tide(self, frame, level):
        # Keep one clean, coloured tide pose. Only the sparse edits change
        # between idle frames. Recolour from the IDs after a palette change
        # or a rewind, including a wrap from the last pose to the first.
        palette = self.palette[level]
        if frame < self.frame:
            self.ids[:] = self.first
            self.frame = 0
            self._level = None
        while self.frame < frame:
            left, right = self.offsets[self.frame : self.frame + 2]
            indices, values = self.edits[left:right].T
            self.ids.ravel()[indices] = values
            if self._level == level:
                self._pixels.ravel()[indices] = palette[values]
            self.frame += 1
        if self._level != level:
            self._pixels = palette[self.ids]
            self._level = level
        # Reflections, sky, clouds and UI must never enter the cached pose.
        return self._pixels.copy().view("u1").reshape(600, 960, 4)

    def _reflect(self, canvas, dx, strength):
        # Remove the old glints before projecting them. Clip against the
        # actual hull at this tide phase as well as against the shoreline.
        y, x = np.where(self.glint[self.ids[516:582, 422:470]])
        y += 516
        x += 422
        light = canvas[y, x]
        canvas[y, x] = canvas[y, 416]
        x += 2 * dx
        left, right = self.hulls[self.frame, y - 516].T
        wet = (x >= 2 * self.shore[y // 2 - 258]) & ((x < left) | (x >= right))
        p = y[wet], x[wet]
        canvas[p] = np.rint(canvas[p] * (1 - strength) + light[wet] * strength)

    def _sky(self, canvas, slot):
        sky = self.data[f"sky{slot}"]
        alpha = sky[:, :, 3]
        if np.any((alpha != 0) & (alpha != 255)):
            # The first and last few poses fade in/out. Preserve Pillow's
            # rounding and the opaque destination alpha of the harbour.
            overlay = Image.fromarray(sky).resize((960, 350), NEAREST)
            layer = Image.fromarray(canvas[:350])
            layer.paste(overlay, (0, 0), overlay)
            canvas[:350] = np.asarray(layer)
            canvas[:350, :, 3] = 255
        else:
            # Most poses are opaque cutouts. Copy a packed pixel into all
            # four positions of its 2x2 block without a full-size overlay.
            mask = alpha != 0
            source = sky.view("u4")[:, :, 0]
            target = canvas[:350].view("u4")[:, :, 0]
            for y in (0, 1):
                for x in (0, 1):
                    np.copyto(target[y::2, x::2], source, where=mask)

    def _clouds(self, canvas, seconds, u):
        if u < 0.51:
            for top, width, speed, strip, air in self.bands:
                start = int(seconds * speed + 0.5) % width
                view = strip[:, start : start + 960]
                mask = air & (view[:, :, 3] != 0)
                band = canvas[top : top + len(air)]
                if not u:
                    np.copyto(band.view("u4"), view.view("u4"), where=mask[:, :, None])
                    continue
                region = band[:, :, :3]
                dye = view[mask, :3]
                amber = np.minimum(
                    dye
                    @ [
                        [0.393, 0.349, 0.272],
                        [0.769, 0.686, 0.534],
                        [0.189, 0.168, 0.131],
                    ],
                    255,
                )
                tint = dye + (amber - dye) * ease(u, 0.06, 0.36)
                region[mask] = np.rint(
                    tint + (region[mask] - tint) * ease(u, 0.12, 0.51)
                )
        if u > 0.73:
            x = (self.vx + 464 - int(seconds * 6.25 + 0.5)) % 1200
            live = x < len(self.level)
            x, y, k = x[live], self.vy[live], self.vk[live]
            alpha = self.opacity[k, None] * ease(u, 0.73, 0.96)
            canvas[y, x, :3] = np.rint(
                canvas[y, x, :3] * (1 - alpha) + self.veil[k, self.level[x]] * alpha
            )

    def _star(self, image, seconds, night):
        if not night:
            self.meteor = None
            self.next_star = None
        elif self.next_star is None:
            self.next_star = seconds + random.uniform(6, 12)
        elif seconds >= self.next_star:
            self.shoot(seconds)
        if self.meteor:
            start, (x, y, frames) = self.meteor
            index = int((seconds - start) / STAR_TICK)
            if index >= len(frames):
                self.meteor = None
            else:
                sprite = Image.fromarray(frames[index])
                sprite = sprite.resize((2 * sprite.width, 2 * sprite.height), NEAREST)
                image.paste(sprite, (2 * x, 2 * y), sprite)

    def render(self, seconds, slot, drawing=None):
        fold = min(slot, len(self.travel) - slot)
        level = (fold + 1) // 2
        canvas = self._tide(int(seconds / TIDE) % len(self.offsets), level)
        dx, strength, *_ = self.travel[slot]
        if dx:
            self._reflect(canvas, int(dx), strength)
        if 0 < fold < HALF_TURN:
            self._sky(canvas, slot)
        self._clouds(canvas, seconds, level / 80)
        image = Image.fromarray(canvas)
        self._star(image, seconds, slot == HALF_TURN)
        if drawing is not None:
            drawing.draw(image, self.paper[fold], self.switch[fold])
        return image
