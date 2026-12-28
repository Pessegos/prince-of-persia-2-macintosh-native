"""Playback of the original harbour artwork. All clocks are in seconds."""

from io import BytesIO
from math import tau
from pathlib import Path
import random

import numpy as np
from PIL import Image

HALF_TURN = 160
TICK = 0.020
TIDE = 0.080
STAR_TICK = 0.040
NEAREST = Image.Resampling.NEAREST

# Crest lines in the painted reflection, in logical pixels from the water
# mask's top edge. Leave dark gaps and more space between the near waves.
CRESTS = np.array([1, 3, 5, 7, 9, 10, 12, 14, 16, 18, 20, 23, 24, 27, 29, 32, 36])[:, None]
ACROSS = np.arange(-22, 23)
# The weaker glints spread beyond the central band and follow the tide.
RADIUS = 33
OFFSETS = np.arange(-RADIUS, RADIUS + 1)
ROWS = np.arange(1, 37)[:, None]
DEPTH = ROWS / 36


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


def glints(center, low, phase):
    """Light the facets of the tide under the moving disc at pixel-art scale."""
    row = CRESTS
    depth = row / row.max()
    x = center + ACROSS
    # Sample the two swells in harbour coordinates. A crest catches the
    # light and lets it go in place as the reflection passes over it.
    sway = (1 + depth) * (
        1.7 * np.sin(4.25 * row + 2 * phase + 0.079 * x)
        + 1.2 * np.sin(1.72 * row - 3 * phase + 0.14 * x)
    )
    slope = (
        0.59
        + 0.33 * np.cos(x * (0.54 - 0.25 * depth) + 2.1 * row + np.sin(3 * phase + row))
        + 0.16 * np.sin(0.7 * x - 2.37 * row + np.sin(2 * phase - row))
    )
    # Spread towards the viewer. At a low angle the brighter part of the
    # path reaches farther across the bay, towards the opposite bank.
    width = (3.2 + 8 * depth) * (1 + 0.5 * low)
    beam = np.exp(-((ACROSS + sway) / width) ** 2)
    falloff = 0.26 + 0.76 * np.exp(-((row - 16 + 6 * low) / 14) ** 2)
    light = np.clip((slope * beam - 0.16) * 1.56, 0, 1) * falloff
    return np.rint(light * 10) / 10


def ripples(center, low, phase, surface):
    """Return lit positions, colour weights and opacity for one tide pose."""
    # A bright ridge catches light on the side facing the viewer. Exclude
    # samples next to non-water pixels so hulls cannot create false crests.
    back, here, front = surface[:-2], surface[1:-1], surface[2:]
    crest = here - (0.76 * front + 0.24 * back)
    peak = np.clip((crest - 2) / 18, 0, 1)
    peak[(back < 0) | (here < 0) | (front < 0)] = 0

    x = center + OFFSETS
    shift = np.sin(0.32 * x + 3.2 * ROWS + 2 * phase)
    sparkle = np.cos(0.54 * x - 2.4 * ROWS + 3 * phase)
    width = (12 + 15 * DEPTH) * (0.96 + 0.46 * low)
    ambient = peak * (0.69 + 0.19 * shift + 0.12 * sparkle) * np.exp(-(OFFSETS / width) ** 2)
    fringe = np.maximum(0, ambient - 0.10) * (0.56 + 0.31 * low)

    core = np.zeros_like(peak)
    core[CRESTS - 1, ACROSS + RADIUS] = glints(center, low, phase)
    scatter = np.maximum(0.16, 0.86 + 0.18 * shift + 0.27 * sparkle + 0.37 * peak)
    weight = np.minimum(1, core * scatter)
    alpha = np.minimum(1, np.maximum(weight * 1.25, fringe))
    alpha = np.rint(alpha * 16) / 16
    i, j = np.nonzero(alpha)
    light = np.maximum(weight, 0.78 * fringe)
    return i + 1, x[j], light[i, j, None], alpha[i, j, None]


def reflection_pose(travel, slot):
    """Match the four crossings of the painted skyline, in either direction."""
    dx, strength, center, _ = travel[slot]
    moon = 80 <= slot < 233
    # At sunrise the first sliver is already in the mountain pass while
    # the pointer map is still following the hidden moon.
    if 233 <= slot < 241:
        dx, _, center, _ = travel[241]
    # Each pair gives the dark and fully lit poses. Let the last tips
    # linger while the disc sets behind the tower or the palace dome.
    for dark, full in ((78, 54), (80, 104), (229, 205), (233, 258)):
        if min(dark, full) <= slot <= max(dark, full):
            strength = (slot - dark) / (full - dark)
            if dark > full:
                strength **= 0.67 if moon else 0.84
            break
    return int(dx), strength, int(center), moon


def horizon_light(row, x, light, center, rising, moon, phase, strength):
    """Expose the distant crests first, then spread towards the viewer."""
    depth = DEPTH[row - 1]
    radius = np.minimum(1, abs(x[:, None] - center) / (10 + 16 * depth))
    if moon:
        # Count from the first exposed water below the hull at moonrise
        # and the point of land at moonset.
        blocked = 0.27 if rising else 0.14
        depth = np.maximum(0, (depth - blocked) / (1 - blocked))
    start = 0.50 * depth**1.18 + 0.12 * radius + 0.046 * (1 - light)
    start += 0.038 * np.sin(2.84 * row[:, None] + 0.13 * x[:, None] + 2 * phase)
    # Even the faintest edge must reach full light before hand-off.
    start = np.clip(start, 0, 0.598)
    onset = np.clip((strength - start) / (0.52 - 0.21 * start), 0, 1)
    return onset * onset * (3 - 2 * onset)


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
        text = Image.fromarray(self.types[self.drawing]).resize(self.mask.size, NEAREST)
        text = np.asarray(text)
        shadow = np.roll(text, (1, 1), (0, 1))
        highlight = np.roll(text, (-1, -1), (0, 1))
        inks = pixels.astype(np.intp)
        # Add in place. Where both outlines meet the shadow replaces the
        # highlight, so its value is based on the original drawing.
        np.add(inks, 512, out=inks, where=highlight)
        np.add(pixels, 256, out=inks, where=shadow, dtype=np.intp)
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
        # A file-backed NPZ seeks on every sky pose. Keep the 3.5 MiB
        # compressed atlas in memory while the importer is busy on disk.
        atlas = Path(__file__).with_name("harbour.npz").read_bytes()
        data = self.data = np.load(BytesIO(atlas), allow_pickle=False)
        rgb = data["palette"]
        self.palette = packed(rgb)
        self.first = data["harbour"].reshape(600, 960)
        # Index the changing palette without converting all 960x600 indices
        # again for each new colour of the sunset.
        self.ids = self.first.astype(np.intp)
        self.frame = 0
        self._level = None
        self.offsets = data["offsets"]
        self.edits = data["changes"]
        self.glint = np.zeros(self.palette.shape[1], bool)
        self.glint[data["glints"]] = True
        # The atlas tags only bright centres. The dim tips of the painted
        # streak share a turquoise ink with ordinary waves elsewhere.
        self.glint |= np.all(rgb[0] == (54, 159, 186), axis=1)
        # Amber window reflections are identifiable in the night palette,
        # even when the current sunset colours are close to the water's.
        self.lamplight = rgb[-1, :, 0] > rgb[-1, :, 1]
        # The daylight water inks have increasing green values. Use that
        # fixed scale for wave height even when the palette changes at dusk.
        day = rgb[0]
        self.surface = day[:, 1].astype(np.int16)
        self.surface[(day[:, 0] > 54) | (day[:, 2] < 103)] = -1
        self.shore = data["shore"]
        self.hulls = data["hulls"]
        self.travel = data["travel"]
        self.reflections = tuple(reflection_pose(self.travel, i) for i in range(len(self.travel)))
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

    def _reflect(self, canvas, dx, strength, center, moon):
        # Uncover the resting position with a neighbouring strip of the
        # same tide. Keep its painted highlights for the hand-off at rest.
        y, x = np.where(self.glint[self.ids[518:590, 422:470]])
        y += 518
        x += 422
        blend = ease(abs(dx), 0, 36 if moon else 24)
        if blend < 1:
            painted = canvas[y, x, :3]
        canvas[y, x] = canvas[y, x + 48]
        if not strength:
            return
        if blend < 1:
            x += 2 * dx
            wet = ~self.lamplight[self.ids[y, x]]
            y, x, painted = y[wet], x[wet], painted[wet]
            extra = np.maximum(0, painted.astype(float) - canvas[y, x, :3])

        self._project(canvas, center, dx, moon, strength, blend)
        if blend < 1:
            # Add the painted contribution after projection. Cross-fading
            # over the old light twice would dim the overlap near rest.
            combined = canvas[y, x, :3] + extra * (1 - blend) ** 0.92
            canvas[y, x, :3] = np.rint(np.minimum(255, combined))

    def _project(self, canvas, center, dx, moon, strength, blend):
        # The sun and moon trace arcs of 71 and 122 pixels respectively.
        low = (dx / (122 if moon else 71)) ** 2
        phase = tau * self.frame / len(self.hulls)
        # Sample one logical pixel above and below the path as well.
        left, right = 2 * (center - RADIUS), 2 * (center + RADIUS + 1)
        surface = self.surface[self.ids[516:592:2, left:right:2]]
        row, x, light, alpha = ripples(center, low, phase, surface)
        if moon:
            edge, core = (88, 134, 209), (200, 221, 255)
            alpha *= 0.54
        else:
            warm = ease(self._level, 3, 29)
            edge = (90 + 165 * warm, 190 - 52 * warm, 212 - 133 * warm)
            core = (255, 255 - 22 * warm, 225 - 73 * warm)
        bright = np.clip(light * 1.36 - 0.19, 0, 1)
        tint = edge * (1 - bright) + core * bright
        if strength < 1:
            reveal = horizon_light(row, x, light, center, dx > 0, moon, phase, strength)
            # A brief glint on the facets facing the light. Keep the
            # same waves and colours at the fully lit end of the ramp.
            flash = 4 * reveal * (1 - reveal) * light
            alpha *= reveal
            alpha += flash * (0.65 - alpha) * (0.58 if moon else 0.78)
            glow = 1 - ease(strength, 0.12, 0.80)
            if moon:
                tint += glow * (np.array([25, 20, 0]) * bright)
            else:
                tint -= glow * np.array([0, 31, 43])

        # The rolling hull can mask half a logical pixel. Its last mask
        # row and the last shore row are open water, also true below them.
        y = 2 * row[:, None] + [0, 0, 1, 1]
        x = 2 * x[:, None] + [0, 1, 0, 1]
        hull = self.hulls[self.frame]
        left, right = hull[np.minimum(y, len(hull) - 1)].transpose(2, 0, 1)
        bank = 2 * self.shore[np.minimum(row, len(self.shore) - 1)]
        wet = (x >= bank[:, None]) & ((x < left) | (x >= right))
        water = canvas[516 + y, x, :3]
        # Leave the warm harbour lights and brighter wake intact.
        wet &= ~self.lamplight[self.ids[516 + y, x]]
        gain = np.maximum(0, tint[:, None, :] - water)
        canvas[516 + y, x, :3] = water + np.rint(gain * (alpha * wet)[:, :, None] * blend**0.92)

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
        dx, strength, center, moon = self.reflections[slot]
        if dx:
            self._reflect(canvas, dx, strength, center, moon)
        if 0 < fold < HALF_TURN:
            self._sky(canvas, slot)
        self._clouds(canvas, seconds, level / 80)
        image = Image.fromarray(canvas)
        self._star(image, seconds, slot == HALF_TURN)
        if drawing is not None:
            drawing.draw(image, self.paper[fold], self.switch[fold])
        return image
