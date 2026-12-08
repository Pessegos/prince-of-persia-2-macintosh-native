"""Stone shedding from the visible lip of a cave shelf or ruins slab."""
from dataclasses import dataclass, field
import random

import numpy
from PIL import Image, ImageChops, ImageOps

from pop2.opponent_generation import EMPTY_TILES, WALL_TILES, character_column
from pop2.terrain import TILE_HEIGHT, floor_y


# Lava cells and the wooden bridge cannot shed fragments of stone.
NON_ROCK = EMPTY_TILES | WALL_TILES | {23, 24, 44}


def contact_kind(scene, last, feet):
    if last is None or scene.ledge_climbing:
        return None
    state = scene.sequence_state
    if scene.ledge_hanging:
        if state.source_sequence_id == 15 and state.action == 80 and not last.on_floor:
            return 'catch'
        return None
    if feet is None or abs(feet.x - last.x) > 40:
        return None
    if last.falling and feet.on_floor and feet.sequence in (17, 20, 63):
        return 'land'
    if feet.sequence != last.sequence or feet.action != last.action + 1:
        return None
    pose = feet.sequence, feet.action
    if pose in ((3, 23), (4, 39), (14, 77), (28, 77)):
        return 'push'
    if pose in ((3, 26), (4, 44), (11, 82)):
        return 'land'
    return None


def visible_contact(scene, art, hand):
    """Opaque pixels of the contact pose after the room's character clips and floor redraw."""
    from pop2.caverns import cavern_clip_top, floor_redraw_cells, ruins_clip_right

    state = scene.sequence_state
    sprite = scene.player_sprite(state.action)
    if sprite is None:
        return None
    bounds = scene.player_bounds()
    left, top, _, bottom = bounds
    start, end = (0, min(sprite.height, 10)) if hand else (max(0, sprite.height - 3), sprite.height)
    row = scene.terrain_motion.row
    clip_y = cavern_clip_top(scene.level_map, scene.room_id, row, state, bounds)
    x0, y0 = max(0, left), max(0, top + start, clip_y)
    x1, y1 = min(art.foreground.width, left + sprite.width), min(art.foreground.height, top + end)
    if state.level_kind == 4:
        clip_x = ruins_clip_right(scene.level_map, scene.room_id, row, state, bounds)
        if clip_x is not None:
            x1 = min(x1, clip_x)
    if x0 >= x1 or y0 >= y1:
        return None
    band = sprite.crop((0, start, sprite.width, end)).getchannel('A')
    if state.facing:
        band = ImageOps.mirror(band)
    band = band.crop((x0 - left, y0 - top - start, x1 - left, y1 - top - start))
    rect = (x0, y0, x1, y1)
    cover = art.actor_mask(row, bottom, state, bounds, scene.frames[state.action]).crop(rect)
    cover = ImageChops.lighter(cover, art.foreground.crop(rect).getchannel('A'))
    if art.floor_redraw and any(cell in art.floor_redraw for cell in floor_redraw_cells(state, bounds)):
        repaint = Image.new('RGBA', art.foreground.size)
        art.draw_actor_floor_foreground(repaint, state, bounds)
        cover = ImageChops.lighter(cover, repaint.crop(rect).getchannel('A'))
    ys, xs = numpy.nonzero(ImageChops.subtract(band, cover))
    return (xs + x0, ys + y0) if xs.size else None


def exposed_stone(art, row, x, y):
    """The floor art can be overpainted by a custom room's back scenery."""
    if art.foreground.getpixel((x, y))[3]:
        return False
    behind = art.background.getpixel((x, y))
    for piece_row, sprite, (left, top), *_ in reversed(art.stone_floor_pieces):
        if piece_row == row and left <= x < left + sprite.width and top <= y < top + sprite.height:
            ink = sprite.getpixel((x - left, y - top))
            if ink[3]:
                return ink == behind
    return False


def touched_rim(scene, art, kind):
    """The exposed stone pixel closest to the fingers or sole, at the actor's depth."""
    hand = kind == 'catch'
    row = scene.terrain_motion.row - int(hand)
    if row not in range(3) or not art.stone_floor_pieces:
        return None
    contact = visible_contact(scene, art, hand)
    if contact is None:
        return None
    xs, ys = contact
    floor = floor_y(row)
    profile = art.grit_floor[row]
    band_y = (row + 1) * TILE_HEIGHT + 5 - len(profile)
    lo, hi = max(0, int(xs.min()) - 3), min(profile.shape[1], int(xs.max()) + 4)
    hand_side = -1 if scene.sequence_state.facing else 1
    best = None
    for y in range(max(int(ys.min()) - 1, floor - 4), min(int(ys.max()) + 1, floor + 4) + 1):
        line = profile[y - band_y, lo:hi] != 0
        for split in numpy.flatnonzero(line[:-1] != line[1:]):
            side = 1 if line[split] else -1
            if hand and side != hand_side:
                continue
            x = lo + int(split) + int(side == -1)
            dx, dy = abs(xs - x), abs(ys - y)
            near = (dx <= 2) & (dy <= 1)
            if not near.any() or not exposed_stone(art, row, x, y):
                continue
            solid = scene.level_map.tile(scene.room_id, character_column(x - side * 16), row)
            space = scene.level_map.tile(scene.room_id, character_column(x + side * 16), row)
            if solid.room is None or solid.kind in NON_ROCK or space.kind not in EMPTY_TILES:
                continue
            score = int((dx + dy)[near].min()), abs(y - floor)
            if best is None or score < best[0]:
                best = score, (x, y, side)
    return best[1] if best is not None else None


# Release tick, horizontal drift, initial lift, turning chip. A boot pulling
# away loosens fines. A loaded heel can roll one chip over the broken face.
PUSH = ((0, .74, .36, 0), (2, .54, .12, 0))
LAND = ((0, .92, .37, 1), (2, .65, .21, 0))
BREAKS = (
    ((0, 1.40, .78, 2), (1, .83, .32, 0), (3, 1.16, .48, 0), (4, .70, .20, 0)),
    ((0, 1.43, 1.18, 1), (2, .95, .38, 1), (3, 1.18, .42, 0), (4, .70, .25, 0)),
    ((0, 1.21, .46, 0), (1, .84, .25, 0), (3, 1.01, .35, 0), (4, 1.12, .48, 2)),
)


@dataclass
class LedgeBreak:
    x: int
    y: int
    side: int
    grains: tuple
    age: int = 0

    def pixels(self):
        for delay, drift, lift, chip, life in self.grains:
            t = self.age - delay
            if not 0 <= t < life:
                continue
            x = self.x + self.side * round(drift * (t - .45 * max(0, t - 4)))
            y = self.y + round(.23 * t * t - lift * t)
            yield x, y, 2 if t < life - 2 else 1
            if not chip and delay == 0 and t < 4:
                yield x - self.side, y + 1, 1
            if chip and t < life - 3:
                yield x - self.side, y + int(t // 3 % 2 == 0), 3 if t < 5 else 2
                if chip == 2 or (delay == 0 and 1 <= t < 4):
                    yield x, y + 1, 1
                if chip == 2 and 1 <= t < 5:
                    yield x + self.side, y, 2


@dataclass
class LedgeGrit:
    breaks: list = field(default_factory=list)
    running_jump: bool = False
    rng: random.Random = field(default_factory=lambda: random.Random(0))
    variants: list = field(default_factory=list)
    last_variant: int | None = None

    def advance(self):
        for event in self.breaks:
            event.age += 1
        self.breaks = [e for e in self.breaks if any(e.age < delay + life for delay, _, _, _, life in e.grains)]

    def loosen(self, rim, kind, sandstone):
        heavy = kind == 'catch' and self.running_jump
        if heavy:
            if not self.variants:
                self.variants = list(range(len(BREAKS)))
            self.last_variant = self.rng.choice([v for v in self.variants if v != self.last_variant])
            self.variants.remove(self.last_variant)
            pieces = BREAKS[self.last_variant]
        else:
            pieces = LAND if kind == 'land' else PUSH
        grains = []
        for delay, speed, lift, chip in pieces:
            # The sandstone frays into finer grains. Cave stone keeps a dark
            # facet on its larger chip and drops a little closer to the wall.
            life = self.rng.randint(9, 12) if heavy else self.rng.randint(7, 9)
            grains.append((delay, speed * self.rng.uniform(.90, 1.12) * (1.14 if sandstone else 1),
                           lift * self.rng.uniform(.90, 1.12), min(chip, 1) if sandstone else chip, life))
        self.breaks.append(LedgeBreak(*rim, tuple(grains)))
