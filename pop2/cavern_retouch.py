"""Approved local scenery variants, leaving imported native resources intact."""

from functools import lru_cache
import hashlib
import json
from pathlib import Path

from PIL import Image


def ruins_wall_tops(commands):
    """Wall sides exposed beside a floor, including after a shelf falls."""
    sides, slabs = set(), set()
    for c in commands:
        if c[0] != 'back' or c[4] != 16 or (len(c) >= 8 and c[7] != 4):
            continue
        if c[1] in (3525, 3526, 3576):
            sides.add((c[2], c[3] - 120))
        elif 3514 <= c[1] <= 3517:
            slabs.add((c[2] - 2, c[3]))
    return sides - slabs


def fill_pillar_corner(background, wall_tops, command, sprite, position):
    # SHAP 3531 lacks one pixel at (86, 96) that all four plain slabs
    # have. Continue the bevel only where it meets a side, never over air.
    left, bottom = command[2:4]
    if (left + 49, bottom) not in wall_tops:
        return
    x, y = left + 86, bottom - 24
    u, v = x - position[0], y - position[1]
    if 0 < u < sprite.width and 0 <= v < sprite.height:
        background.putpixel((x, y), sprite.getpixel((u - 1, v)))


def back_ruins_plate(background, wall_tops, command, source, clipped, palette):
    """Paint behind the moving plate so its own contour closes the joint."""
    sprite, (x, y) = clipped
    bottom = (command[5] + 1) * 120 + 5
    # Keep the upper room's projecting edge within the five-row strip.
    end = min(y + sprite.height, bottom)
    if end <= y:
        return
    if (command[2] + 51, bottom) not in wall_tops:
        # Plates start two pixels left of ordinary slabs. Continue the
        # stone across the small notch where two horizontal slabs meet.
        stone = sprite.crop((0, 0, sprite.width, end - y))
        background.paste(stone, (x + 2, y), stone)
        return

    # Only the bottom 25 rows meet the wall. Leave the air above it
    # visible beside the tip, even when the plate drops.
    y = max(y, bottom - 25)
    if end <= y:
        return
    # Anchor the bevel to the wall across both room clips.
    origin = bottom - source.height
    bevel = source.crop((0, y - origin, source.width, end - origin))
    if command[3] > bottom:
        # Pressed flush. Only pinholes between the two bevels remain.
        background.paste(palette[65], (x + 2, y), bevel)
    else:
        # A soft stone shadow, darker next to the plate.
        background.paste(palette[67], (x + 2, y), bevel)
        background.paste(palette[75], (x + 1, y), bevel)


def retouched_room_commands(level, room, commands):
    """Room-local continuations made from the existing native drawing pieces."""
    if (level, room) == (8, 4):
        # Approved room5 cleanup: the bottom of an offscreen upper-row
        # column leaves a24-pixel beige triangle in the top-left corner.
        # Expose the existing wall behind this one exact native placement.
        return [command for command in commands if command !=
                ['back', 3525, 0, 5, 16, -1, [0, 0, 5, 40], 4, 0, -1]]
    if (level, room) == (6, 14):
        if any(command[:6] == ['back', 3506, 40, 340, 0, 2] for command in commands):
            # Fill the unpainted strip; otherwise DoCleanCut retains the
            # previous room there. Continue the same102-pixel sky repeat.
            return commands + [['back', 3506, -62, 340, 0, 2,
                                [0, 0, 335, 40], 4, 0, 2]]
        return commands
    if (level, room) != (6, 1):
        return commands
    walls = [command for command in commands if command[:6] in (
        ['front', 3527, 408, 365, 16, 2], ['front', 3527, 459, 365, 16, 2])
        and len(command) >= 10 and command[7] == 4]
    if {command[2] for command in walls} != {408, 459}:
        return commands
    extension = []
    for command in walls:
        for row in (-1, 0, 1):
            bottom = 125 + row * 120
            x = command[2]
            extension.append(['front', 3527, x, bottom, 16, row,
                              [max(0, bottom - 120), x, bottom, x + 51], 4, x // 51, row])
    return commands + extension


@lru_cache(maxsize=1)
def _retouch_bundle():
    path = Path(__file__)
    data = json.loads(path.with_suffix('.json').read_text(encoding='ascii'))
    if data['schema'] != 1:
        raise ValueError('Unsupported cavern retouch schema')
    with Image.open(path.with_suffix('.png')) as image:
        atlas = image.convert('RGBA')
    return data, atlas


@lru_cache(maxsize=3)
def retouch_assets(level_number=3):
    data, atlas = _retouch_bundle()
    return {(r['room'], r['shape'], r['x'], r['bottom'], r['mode']):
            (r, atlas.crop(r['atlas_rect'])) for r in data['records']
            if r.get('level', 3) == level_number}


@lru_cache(maxsize=1)
def door_retouch_assets():
    data, atlas = _retouch_bundle()
    return {(r['level'], r['room'], r['shape'], r['x'], r['bottom'], r['mode']):
            (r, atlas.crop(r['atlas_rect'])) for r in data.get('doors', ())}


def _apply_retouch(record, replacement, source):
    # Changed exports must never inherit artwork baked for a different source.
    if (list(source.size) != record['size'] or
            hashlib.sha256(source.tobytes()).hexdigest() != record['source_sha256']):
        return source
    result = source.copy()
    result.paste(replacement, tuple(record['source_rect'][:2]))
    return result


def retouched_door_sprite(level, room, command, source):
    if (level not in (3, 4, 5) or len(command) < 8 or command[7] != 4
            or command[1] != 3564 or command[4] != 16):
        return source
    key = (level, room, command[1], command[2], command[3], command[4])
    item = door_retouch_assets().get(key)
    return _apply_retouch(*item, source) if item is not None else source


def retouched_sprite(room, command, source, *, level_number=3):
    approved = (room in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 18, 20, 21, 23, 24, 25, 26, 27, 29, 30, 31) if level_number == 3
                else room in (0, 1, 2, 4, 5, 6, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28) if level_number == 4
                else level_number == 5 and room in (0, 1, 3, 4, 5, 6, 7, 8, 10, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 24))
    if not approved or len(command) < 8 or command[7] != 4:
        return source
    key = (room, command[1], command[2], command[3], command[4])
    item = retouch_assets(level_number).get(key)
    if item is None:
        return source
    return _apply_retouch(*item, source)
