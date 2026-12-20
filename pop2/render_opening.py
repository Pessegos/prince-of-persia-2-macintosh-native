from dataclasses import dataclass, field
from functools import lru_cache
import struct

import numpy
from PIL import Image, ImageChops, ImageDraw, ImageFont

from pop2.coordinates import native_x
from pop2.animation_data import parse_frame_records, shape_id_for_action
from pop2.mac_resources import parse_resource_fork
from pop2.paths import ASSET_DIR, OUTPUT_DIR
from pop2.rebirth import DEAD_POSES
from pop2.terrain import LevelMap, character_column, character_row, floor_contact_x, floor_y
from pop2.harbor import HARBOR_ROOMS, SHIP_ROOM


TILE_WIDTH = 51
TILE_HEIGHT = 120
ROOM_WIDTH = TILE_WIDTH * 10
# Original DATA/A5:b4b2 contains row bottoms 125, 245, 365; b014 clips at 365.
SCENERY_Y_OFFSET = 5
ROOM_HEIGHT = TILE_HEIGHT * 3 + SCENERY_Y_OFFSET
VIEWPORT_WIDTH = 512
VIEWPORT_HEIGHT = 384
ROOM_ORIGIN_X = (VIEWPORT_WIDTH - ROOM_WIDTH) // 2
# CODE:4, 0x31fa places the Prince at row * 120 + 106 (not the scenery anchor).
OPENING_FLOOR_Y = TILE_HEIGHT + 106

# DrawRoofBackWall (CODE:23, 0x0090) uses DATA/A5:cc4a before the wall SHAP.
ROOF_BACKGROUND_FILL = (
    0, 0, 0, 0, 0, 3, 2, 0, 0, 1, 0, 0, 2, 0, 0, 0,
    0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 0,
    2, 1, 0, 0, 0, 0, 0, 0, 0, 0, 3, 2, 0, 3, 2,
)
# DrawRoofGlass (0x0c84), DATA/A5:cd00 and cd1e.
ROOF_GLASS_FRAMES = (8, 4, 3, 2, 1, 5, 6, 7, 6, 5, 0, 1, 2, 3)
ROOF_GLASS_OFFSETS = (
    (19, -15), (19, -15), (14, -13), (10, -14), (10, -16),
    (19, -15), (19, -16), (19, -16), (11, -18),
)
# AnimRoofGlass 23:0c48 translates the A5-0x33be rectangle by cell (5, 0)
# before MarkBufsForRect 5:19f8. The first draw survives outside this area.
CURTAIN_REDRAW_RECT = (5 * TILE_WIDTH + 10, 40, 5 * TILE_WIDTH + 86, 112)
# DrawRoofDecoration 23:018e, expanded DATA/A5 cca8 and ccea.
# (SHAP index, X, bottom-Y offset, native drawing pass).
ROOF_DECORATIONS = (
    (59, 47, -56, 1), (60, 0, 0, 5), (61, 48, -7, 5),
    (62, 0, -42, 5), (63, 35, -88, 1), (64, 47, -85, 1),
    (65, 45, -18, 1), (66, 46, -12, 1), (67, 46, -21, 1),
    (68, 48, 0, 1), (121, 38, -88, 5),
)
# ComputeHalfRect 3:3694-36f0, DATA b4ba: QuickDraw top/left/bottom/right
# for poses 135-144, translated by the drawn cell's 51x120 origin.
CLIMB_FOREGROUND_RECTS = (
    (109, 0, 120, 26), (109, 0, 120, 25), (109, 0, 120, 26),
    (109, 0, 120, 31), (109, 0, 120, 24), (109, 0, 120, 25),
    (109, 0, 120, 30), (112, 0, 120, 22), (112, 0, 120, 20),
    (112, 0, 120, 20),
)


def draw_opening_curtain(frame, sprites, index, *, resting=None):
    def paste_sprite(target, cel, origin_x=0, origin_y=0):
        # The wind or guard can move the resting cloth. Keep the original
        # sprites and partial redraw throughout the window escape.
        sprite, extra = resting if resting is not None and index == initial else (sprites[cel], 0)
        dx, dy = ROOF_GLASS_OFFSETS[cel]
        x = 5 * TILE_WIDTH + dx - origin_x - extra
        y = TILE_HEIGHT + SCENERY_Y_OFFSET + dy - sprite.height - origin_y
        target.paste(sprite, (x, y), sprite)

    initial = ROOF_GLASS_FRAMES[0]
    if index == initial:
        paste_sprite(frame, initial)
        return
    dirty = frame.crop(CURTAIN_REDRAW_RECT)
    paste_sprite(frame, initial)
    origin = CURTAIN_REDRAW_RECT[:2]
    paste_sprite(dirty, index, *origin)
    frame.paste(dirty, origin)


def add_alpha(mask, alpha, x, y):
    rect = (x, y, x + alpha.width, y + alpha.height)
    mask.paste(ImageChops.lighter(mask.crop(rect), alpha), (x, y))


def add_ceiling_cover(covers, row, alpha, x, y):
    # Between the highest SEQS:14 pose and the top of its physical row.
    top = max(0, row * TILE_HEIGHT - 18)
    bottom = row * TILE_HEIGHT + SCENERY_Y_OFFSET
    above, below = max(y, top), min(y + alpha.height, bottom)
    left, right = max(0, x), min(ROOM_WIDTH, x + alpha.width)
    if row not in range(3) or above >= below or left >= right:
        return
    part = alpha.crop((left - x, above - y, right - x, below - y))
    if part.getbbox() is None:
        return
    if row not in covers:
        covers[row] = Image.new('L', (ROOM_WIDTH, bottom - top)), top
    add_alpha(covers[row][0], part, left, above - top)


@dataclass(frozen=True)
class RoofForeground:
    row: int
    column: int
    kind: int
    x: int
    y: int
    alpha: Image.Image
    decoration: bool = False
    floor_redraw: bool = False


def actor_foreground_column(state, record, bounds=None):
    # IndexChar 4:4558 / GetCharEdges 4:5e10: mode 1 indexes the drawn
    # rectangle; other modes index the supporting foot. 5:48b0 subtracts 4
    # from native X (scene X + 207) before its signed division by 51.
    if state.animation_state == 1 and bounds is not None:
        native_left = native_x(bounds[0])
        numerator = native_left - 4
        quotient = abs(numerator) // TILE_WIDTH * (-1 if numerator < 0 else 1)
        column = max(0, quotient - 4 - int(native_left < 0))
    else:
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
    if 135 <= state.action < 149 or state.animation_state in (2, 3, 4, 6):
        column += -1 if state.facing else 1
    return column


@dataclass(frozen=True)
class RoofLedge:
    row: int
    x: int
    y: int
    alpha: Image.Image

    def add_to(self, mask, width):
        alpha = self.alpha.crop((0, 0, width, self.alpha.height))
        add_alpha(mask, alpha, self.x, self.y)

    def behind_actor(self, state, bounds):
        # DrawRoofFloor 23:0614-06c6 tests the ledge rectangle against the
        # character rectangle during climbing/falling and these hang poses.
        if state is None or bounds is None or state.sequence_id == 68:
            return False
        if state.animation_state not in (3, 4, 6) and state.action not in (91, 80, 81, 136):
            return False
        left, top, right, bottom = bounds
        return (left < self.x + self.alpha.width and right >= self.x
                and top < self.y + self.alpha.height and bottom >= self.y)


def roof_ledge_width(room_id, row, actor_row, actor_bottom):
    # DrawRoofFloor, CODE:23 0x04c4-0x0546. Only this strip is foreground;
    # the rest of the sloping side remains scenery behind the character.
    if room_id == 3:
        return 20
    if room_id in (0, 2):
        return 19
    if room_id in (9, 10) and (row != actor_row or actor_bottom > row * TILE_HEIGHT + 109):
        return 17
    return 22


def native_buffer_cells(bounds):
    """Cells marked by MarkBufsForRect (CODE:5, 0x19f8)."""
    left, top, right, bottom = bounds
    if top >= bottom or left >= right:
        return ()

    def cell_row(y):
        return -1 if y < 5 else min(2, (y - 5) // TILE_HEIGHT)

    def cell_column(x):
        if x <= 50:
            return 0
        if x >= 460:
            return 9
        return x // TILE_WIDTH

    first_row, last_row = cell_row(top), cell_row(bottom)
    first_column, last_column = cell_column(left), cell_column(right)
    return tuple((column, row)
                 for row in range(first_row, last_row + 1)
                 for column in range(first_column, last_column + 1))


def ledge_surface_clip(state, bounds):
    """Approved port improvement: keep the climbing Prince behind the stone.

    The original pose-dependent half rectangles expose pixels inside the
    slab. Preserve the support line (hands/feet on top) and use the actual
    floor alpha below it, including transparent corners and the underside.
    The drawn top stays on the climbed row across SEQS:10/68's row change.
    """
    if (bounds is None or getattr(state, 'actor_type', None) != 0
            or getattr(state, 'source_sequence_id', None) not in (10, 68)
            or not 135 <= state.action <= 144):
        return None
    row = character_row(bounds[1])
    return row, (bounds[0], floor_y(row) + 1, bounds[2] + 1, bounds[3] + 1)


@dataclass(frozen=True)
class OpeningRoom:
    background: Image.Image
    foreground: Image.Image
    actor_occlusion: dict[int, Image.Image]
    ledges: tuple[RoofLedge, ...]
    pieces: tuple[RoofForeground, ...]
    room_id: int
    level_kind: int = 5
    actor_cell_occlusion: dict[tuple[int, int], tuple[Image.Image, tuple[int, int]]] | None = None
    ceiling_covers: dict[int, tuple[Image.Image, int]] | None = field(default=None, kw_only=True)

    def flattened(self):
        return Image.alpha_composite(self.background, self.foreground)

    def short_jump_ceiling(self, row, state):
        if (self.ceiling_covers and getattr(state, 'actor_type', None) == 0
                and getattr(state, 'source_sequence_id', None) == 14):
            return self.ceiling_covers.get(row)
        return None

    def actor_mask(self, row, bottom=None, state=None, bounds=None, record=None, attachment=None):
        mask = self._actor_mask(row, bottom, state, bounds, record, attachment)
        ceiling = self.short_jump_ceiling(row, state)
        if ceiling is not None:
            cover, top = ceiling
            if bounds is None or (bounds[1] < top + cover.height and bounds[3] >= top):
                mask = mask.copy()
                add_alpha(mask, cover, 0, top)
        return mask

    def _actor_mask(self, row, bottom, state, bounds, record, attachment=None):
        if self.level_kind != 5:
            if bounds is None:
                return self.actor_occlusion[max(-1, min(4, row))]
            if self.actor_cell_occlusion is not None:
                mask = Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT))
                cells = dict.fromkeys(native_buffer_cells(bounds))
                if attachment is not None and getattr(state, 'animation_state', None) != 9:
                    # The sword marks the cells of its own rectangle
                    # (3:0e74-0e80, MarkBufsForRect 5:19f8) except in mode 9
                    # (3:0e6c); the flask always does (3:0ed6-0ee2). Their
                    # front pieces then cover it, as the body's cells cover
                    # the body.
                    cells.update(dict.fromkeys(native_buffer_cells(attachment)))
                for cell in cells:
                    positioned = self.actor_cell_occlusion.get(cell)
                    if positioned is not None:
                        cell_mask, (x, y) = positioned
                        rect = (x, y, x + cell_mask.width, y + cell_mask.height)
                        current = mask.crop(rect)
                        mask.paste(ImageChops.lighter(current, cell_mask), (x, y))
                return mask
            first_row = max(-1, min(2, character_row(bounds[1])))
            last_row = max(-1, min(2, character_row(bounds[3])))
            mask = self.actor_occlusion[first_row].copy()
            for actor_row in range(first_row + 1, last_row + 1):
                mask = ImageChops.lighter(mask, self.actor_occlusion[actor_row])
            return mask
        actor_type = getattr(state, "actor_type", None)
        dead_poses = (185, 228) if actor_type == 2 else DEAD_POSES
        if (state is not None and actor_type in (0, 2)
                and getattr(state, "level_kind", None) == 5
                and state.action in dead_poses and self.room_id not in (14, 15, 18)):
            # IsCharNonViewable 4:474c-477c suppresses settled roof corpses;
            # IsDeadPos includes guard variant 228 (4:4846-485c). Native
            # rooms 15/16/19 keep the descent/water drawing path.
            return Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT), 255)
        if (state is not None and getattr(state, "actor_type", None) == 2
                and getattr(state, "level_kind", None) == 5
                and state.animation_state == 9 and self.room_id not in (15, 18)):
            # ClipChar 4:4210-422c skips ordinary roof clipping for tumbles.
            return Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT), 0)
        row = max(-1, min(4, row))
        if state is None and (bottom is None or self.room_id not in (9, 10)):
            return self.actor_occlusion[row]
        if bottom is None:
            bottom = bounds[3] if bounds is not None else row * TILE_HEIGHT + 106
        mask = Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT), 0)
        column = (actor_foreground_column(state, record, bounds)
                  if state is not None and record is not None else None)
        indexed_row = row
        if state is not None and state.animation_state == 1 and bounds is not None:
            indexed_row = character_row(bounds[3])
            if indexed_row == -1:
                indexed_row = 3
        climbing = state is not None and 135 <= state.action < 149
        hanging = state is not None and (state.action in (80, 81) or 87 <= state.action < 100)
        airborne = (state is not None and state.animation_state in (3, 4)
                    and not climbing and not hanging)
        # SEQS:10 advances the physical floor at pose 141, while the drawn
        # body still overlaps the lower row. Keep the climbed roof's near
        # face/ledge in front until the climb clears it, not its entire side.
        roof_row = row - int(climbing and state.action < 141 or hanging)
        surface = ledge_surface_clip(state, bounds)
        for piece in self.pieces:
            # Full foreground SHAPs can overlap a body outside the two indexed
            # cells. Climbing keeps its separate partial-redraw exception.
            indexed = column is None or piece.column in (column - 1, column)
            overlaps = (bounds is not None and bounds[0] < piece.x + piece.alpha.width
                        and bounds[2] >= piece.x and bounds[1] < piece.y + piece.alpha.height
                        and bounds[3] >= piece.y)
            if piece.floor_redraw:
                # DrawHalf 3:3480 requests pass 2 with ComputeHalfRect's clip;
                # DrawRoofFloor 23:04c4 further limits it to the near 22 pixels.
                # The complete plank SHAP belongs to background pass 5.
                rect = None
                if indexed and piece.row == roof_row and climbing and state.action < 145:
                    top, left, bottom_edge, right = CLIMB_FOREGROUND_RECTS[state.action - 135]
                    rect = (piece.column * TILE_WIDTH + left, piece.row * TILE_HEIGHT + top,
                            piece.column * TILE_WIDTH + min(right, 22),
                            piece.row * TILE_HEIGHT + bottom_edge)
                if rect is not None:
                    alpha = piece.alpha.crop((rect[0] - piece.x, rect[1] - piece.y,
                                              rect[2] - piece.x, rect[3] - piece.y))
                    add_alpha(mask, alpha, rect[0], rect[1])
                if surface is not None and piece.row == surface[0]:
                    left, top, right, bottom_edge = surface[1]
                    alpha = piece.alpha.crop((left - piece.x, top - piece.y,
                                              right - piece.x, bottom_edge - piece.y))
                    add_alpha(mask, alpha, left, top)
                continue
            # Fall physics advances the supporting row before the sprite
            # clears the upper facade. Keep intersecting near-face SHAPs in
            # front throughout the fall, not only once Catch selects pose 80.
            # Sloping sides are RoofLedges and retain their own back/strip rule.
            airborne_foreground = airborne and overlaps
            pillar_foreground = piece.kind == 47 and overlaps
            # Catching the left edge faces the flat near facade, not the
            # shaded side. Keep its complete foreground through SEQS:10's
            # row change; DrawHalf alone exposes hands/feet at poses 141-148.
            near_facade_climb = column is not None and climbing and state.facing and overlaps
            climbed_roof = ((piece.kind == 1 or piece.decoration) and piece.row == roof_row
                            and (climbing and (indexed or state.action < 141 and overlaps)
                                 or near_facade_climb
                                 or hanging and overlaps))
            above_foreground = overlaps and not climbing and not hanging
            if piece.row < row and not (climbed_roof or airborne_foreground or pillar_foreground
                                        or above_foreground):
                continue
            if (column is None or indexed and piece.row >= indexed_row or climbed_roof or airborne_foreground
                    or pillar_foreground or piece.kind == 20 or piece.decoration
                    or piece.kind == 1 and not climbing):
                # Foreground wall SHAPs remain in front across the whole
                # actor rectangle, including a right-facing catch. Their
                # shaded side is background, not part of this alpha mask.
                add_alpha(mask, piece.alpha, piece.x, piece.y)
            elif piece.kind == 1 and piece.row == row and 135 <= state.action < 145:
                top, left, bottom_edge, right = CLIMB_FOREGROUND_RECTS[state.action - 135]
                rect = (piece.column * TILE_WIDTH + left, row * TILE_HEIGHT + top,
                        piece.column * TILE_WIDTH + right, row * TILE_HEIGHT + bottom_edge)
                alpha = piece.alpha.crop((rect[0] - piece.x, rect[1] - piece.y,
                                          rect[2] - piece.x, rect[3] - piece.y))
                add_alpha(mask, alpha, rect[0], rect[1])
        for ledge in self.ledges:
            width = roof_ledge_width(self.room_id, ledge.row, row, bottom)
            if ledge.row >= roof_row and not ledge.behind_actor(state, bounds):
                ledge.add_to(mask, width)
            if surface is not None and ledge.row == surface[0]:
                left, top, right, bottom_edge = surface[1]
                # The rest of a rooftop ledge is its shaded side, behind a
                # Prince outside the building. Promote only its near strip.
                right = min(right, ledge.x + width)
                if left < right:
                    alpha = ledge.alpha.crop((left - ledge.x, top - ledge.y,
                                              right - ledge.x, bottom_edge - ledge.y))
                    add_alpha(mask, alpha, left, top)
        border_cover = getattr(self, 'border_cover', None)
        if border_cover is not None:
            # MarkTop 5:16f2 marks the border cells the body reaches.
            # RedrawTopFast 3:1f4e queues their foreground for the front
            # table. Its back passes draw before the characters.
            mask = ImageChops.lighter(mask, border_cover)
        return mask


@dataclass(frozen=True)
class RooftopRoom(OpeningRoom):
    # Foreground redrawn in the 0–5 strip (`actor_mask`);
    # None in a room without one (CUST or customized).
    border_cover: Image.Image | None = None


def character_sprite_top(bottom_y, height):
    # AddMid (CODE:3, 0x0302-0x030c) treats character bottom Y as inclusive.
    return bottom_y - height + 1


def u16(data, offset):
    return struct.unpack_from(">H", data, offset)[0]


def s16(data, offset):
    return struct.unpack_from(">h", data, offset)[0]


@lru_cache(maxsize=8)
def load_resource_file(name):
    return parse_resource_fork((ASSET_DIR / name).read_bytes())


def decode_ctbl(data):
    count = u16(data, 0)
    colors = {}
    for i in range(count):
        offset = 2 + i * 4
        red, green, blue, index = data[offset:offset + 4]
        colors[index] = (red, green, blue, 255)
    return colors


def kid_palette_for_level(resources, level_kind):
    # SetKidPalette (CODE 3:5f1c) selects CTBL 25000 + environment kind.
    if not 1 <= level_kind < 7:
        raise ValueError("Unsupported Prince palette environment")
    return decode_ctbl(resources["CTBL"][25000 + level_kind]["data"])


def decompress_rows(data, height, row_bytes):
    output = bytearray()
    offset = 0
    for _ in range(height):
        encoded_size = u16(data, offset)
        offset += 2
        end = offset + encoded_size
        row = bytearray()
        while offset < end:
            token = data[offset]
            offset += 1
            if token & 0x80:
                count = (token & 0x7F) + 1
                row.extend([data[offset]] * count)
                offset += 1
            else:
                count = token + 1
                row.extend(data[offset:offset + count])
                offset += count
        if len(row) != row_bytes:
            raise ValueError(f"SHAP row decoded to {len(row)} bytes, expected {row_bytes}")
        output.extend(row)
    return bytes(output)


def unpack_shape_lz(data):
    """UnpackShapeLZ 17:359e -> UnpackLZ 17:3aa8-3c74 (flag 0x0400).

    The long at +12 is the unpacked size, header included; LZSS data
    follows at +16: a 1,024-byte ring (958 zeroed, writing from 958), flag
    bytes read low bit first, a literal per set bit, else two bytes giving
    a 10-bit ring position and length (first byte >> 2) + 3. The header's
    flags then keep only 0xf100 (17:5fb2)."""
    size = struct.unpack_from(">I", data, 12)[0]
    if not 12 <= size <= 0x100000:
        raise ValueError("Invalid packed SHAP size")
    ring, position = bytearray(1024), 958
    output, cursor, flags = bytearray(), 16, 0
    while len(output) < size - 12:
        flags >>= 1
        if not flags & 0x100:
            if cursor >= len(data):
                break
            flags = data[cursor] | 0xff00
            cursor += 1
        if flags & 1:
            if cursor >= len(data):
                break
            value = data[cursor]
            cursor += 1
            output.append(value)
            ring[position] = value
            position = (position + 1) & 0x3ff
            continue
        if cursor + 1 >= len(data):
            break
        first, second = data[cursor], data[cursor + 1]
        cursor += 2
        start = ((first << 8) | second) & 0x3ff
        for offset in range((first >> 2) + 3):
            value = ring[(start + offset) & 0x3ff]
            output.append(value)
            ring[position] = value
            position = (position + 1) & 0x3ff
            if len(output) >= size - 12:
                break
    if len(output) != size - 12:
        raise ValueError("Truncated packed SHAP")
    header = bytearray(data[:12])
    struct.pack_into(">H", header, 0, struct.unpack_from(">H", header, 0)[0] & 0xf100)
    return bytes(header + output)


def decode_shap(data, palette):
    if struct.unpack_from(">H", data, 0)[0] & 0x0400:
        data = unpack_shape_lz(data)
    flags, row_stride, width, height = struct.unpack_from(">HhhH", data, 0)
    compression = (flags & 0x0F00) >> 8
    pixels = data[12:]

    if compression & 0x01:
        pixels = decompress_rows(pixels, height, width)
    elif compression == 0:
        if len(pixels) != row_stride * height:
            raise ValueError("Uncompressed SHAP data does not match its row stride")
        pixels = b"".join(
            pixels[row * row_stride:row * row_stride + width]
            for row in range(height)
        )
    else:
        raise ValueError(f"Unsupported SHAP compression flags: {flags:#06x}")

    if len(pixels) != width * height:
        raise ValueError(f"SHAP data size {len(pixels)} does not match {width}x{height}")

    if not width or not height:
        return Image.new("RGBA", (width, height), (0, 0, 0, 0))
    # Each ink through a 256-entry table: the same pixels as a colour looked up one by
    # one (index 0 clear, an ink the palette lacks magenta), in a fraction of the time.
    # Readying a level decodes dozens of shapes in the frames' spare time.
    inks = numpy.frombuffer(shap_inks(palette), dtype=numpy.uint8).reshape(256, 4)
    return Image.frombytes("RGBA", (width, height), inks[numpy.frombuffer(pixels, dtype=numpy.uint8)].tobytes())


def shap_inks(palette):
    """The RGBA of every SHAP ink under palette, 4 bytes each."""
    table = bytearray(1024)
    for index in range(1, 256):
        # An RGB colour is opaque, as Pillow's putdata took it.
        table[index * 4:index * 4 + 4] = bytes((*palette.get(index, (255, 0, 255, 255)), 255)[:4])
    return table


def load_shapes(resources, ctbl_id_for_shape):
    palettes = {rid: decode_ctbl(item["data"]) for rid, item in resources["CTBL"].items()}
    shapes = {}
    for shape_id, item in resources.get("SHAP", {}).items():
        palette_id = ctbl_id_for_shape(shape_id)
        if palette_id in palettes:
            try:
                shapes[shape_id] = decode_shap(item["data"], palettes[palette_id])
            except ValueError:
                pass
    return shapes


def make_kid_contact_sheet():
    resources = load_resource_file("Kid.rsrc")
    shape_ids = sorted(resources.get("SHAP", {}))
    palette_ids = sorted(resources.get("CTBL", {}))
    if not shape_ids or not palette_ids:
        raise ValueError("Kid.rsrc has no SHAP or CTBL resources")

    font = ImageFont.load_default()
    cell_width, cell_height, columns = 90, 74, 16
    rows = (len(shape_ids) + columns - 1) // columns

    preview_palettes = [palette_id for palette_id in (25001, 2000) if palette_id in resources["CTBL"]]
    for palette_id in preview_palettes:
        palette_data = resources["CTBL"].get(palette_id)
        if palette_data is None:
            continue
        palette = decode_ctbl(palette_data["data"])
        sheet = Image.new("RGB", (columns * cell_width, rows * cell_height), (34, 36, 40))
        draw = ImageDraw.Draw(sheet)
        for index, shape_id in enumerate(shape_ids):
            try:
                sprite = decode_shap(resources["SHAP"][shape_id]["data"], palette)
            except ValueError:
                continue
            x = (index % columns) * cell_width
            y = (index // columns) * cell_height
            sheet.paste(sprite, (x + (cell_width - sprite.width) // 2, y + 3), sprite)
            draw.text((x + 2, y + 57), str(shape_id), fill=(230, 230, 230), font=font)
        path = OUTPUT_DIR / f"kid_sprites_ctbl_{palette_id}.png"
        sheet.save(path)
        print(f"Wrote {path.name}: {len(shape_ids)} SHAP frames, CTBL {palette_id}")

    palette = decode_ctbl(resources["CTBL"][25001]["data"])
    focus_ids = [shape_id for shape_id in range(25002, 25082) if shape_id in resources["SHAP"]]
    columns, cell_width, cell_height = 10, 92, 100
    rows = (len(focus_ids) + columns - 1) // columns
    focus = Image.new("RGB", (columns * cell_width, rows * cell_height), (34, 36, 40))
    draw = ImageDraw.Draw(focus)
    font = ImageFont.load_default()
    for index, shape_id in enumerate(focus_ids):
        sprite = decode_shap(resources["SHAP"][shape_id]["data"], palette)
        sprite = sprite.resize((sprite.width * 2, sprite.height * 2), Image.Resampling.NEAREST)
        x = (index % columns) * cell_width
        y = (index // columns) * cell_height
        focus.paste(sprite, (x + (cell_width - sprite.width) // 2, y + 2), sprite)
        draw.text((x + 2, y + 77), str(shape_id), fill=(235, 235, 235), font=font)
    focus.save(OUTPUT_DIR / "kid_sprites_focus.png")


@lru_cache(maxsize=14)
def rooftop_scene_data(level_resource_id=2000):
    level_resources = load_resource_file("Prince.rsrc")
    level = level_resources["LEVL"][level_resource_id]["data"]
    level_map = LevelMap(level)
    level_kind = u16(level, 0x2186)
    if level_kind != 5:
        raise ValueError(f"Expected Rooftops level kind 5, got {level_kind}")

    rooftop_resources = load_resource_file("Rooftops.rsrc")
    shapes = load_shapes(rooftop_resources, lambda shape_id: 3500 if shape_id <= 3608 else 3501)
    piece_data = rooftop_resources["PIEC"][3500]["data"]
    pieces = [struct.unpack_from(">10h", piece_data, offset) for offset in range(0, len(piece_data), 20)]
    return level_map, shapes, pieces


def build_opening_room(include_curtain=True, room_id=None, level_resource_id=2000):
    # Decode the read-only level atlas once, not during every screen cut.
    level_map, shapes, pieces = rooftop_scene_data(level_resource_id)
    if room_id is None:
        room_id = level_map.start_room

    layers = [Image.new("RGBA", (ROOM_WIDTH, ROOM_HEIGHT), (0, 0, 0, 0)) for _ in range(4)]
    ledges = []
    foreground_pieces = []
    border = Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT), 0)
    ceilings = {}

    # CUST records own the full background and foreground of native room 15.
    custom = load_resource_file("Rooftops.rsrc").get("CUST", {}).get(3975 + (room_id + 1) * 25)
    if custom is not None:
        data = custom["data"]
        first_shape = u16(data, 2)
        for offset in range(30, len(data), 32):
            index, bottom, x, draw_pass = struct.unpack_from(">4h", data, offset)
            shape = shapes[first_shape + index]
            layer = 3 if draw_pass == 1 else 0
            layers[layer].paste(shape, (x, bottom - shape.height), shape)
            if layer == 3:
                foreground_pieces.append(RoofForeground(1, 0, 1, x, bottom - shape.height,
                                                        shape.getchannel("A")))

    def tile_info(x, y):
        tile = level_map.tile(room_id, x, y)
        return tile.kind, tile.foreground, tile.background

    def draw_shape(layer_index, shape_id, tile_x, tile_y, dx=0, dy=0, ledge=False,
                   decoration=False, floor_redraw=False, clip_width=None):
        shape = shapes.get(shape_id)
        if shape is None:
            raise ValueError(f"Missing/unsupported rooftop SHAP:{shape_id}")
        if clip_width is not None:
            shape = shape.crop((0, 0, clip_width, shape.height))
        anchor_x = tile_x * TILE_WIDTH + dx
        anchor_y = (tile_y + 1) * TILE_HEIGHT + SCENERY_Y_OFFSET + dy
        layers[layer_index].paste(shape, (anchor_x, anchor_y - shape.height), shape)
        if ledge or floor_redraw or (layer_index == 3 and not decoration
                                     and tile_info(tile_x, tile_y)[0] in (1, 20)):
            add_ceiling_cover(ceilings, tile_y + 1, shape.getchannel("A"),
                              anchor_x, anchor_y - shape.height)
        if layer_index == 3 and tile_y <= 0 and anchor_y - shape.height < SCENERY_Y_OFFSET:
            add_alpha(border, shape.getchannel("A"), anchor_x, anchor_y - shape.height)
        if layer_index == 3 or floor_redraw:
            if ledge:
                ledges.append(RoofLedge(tile_y, anchor_x, anchor_y - shape.height,
                                        shape.getchannel("A")))
            else:
                foreground_pieces.append(RoofForeground(tile_y, tile_x, tile_info(tile_x, tile_y)[0],
                                                       anchor_x, anchor_y - shape.height,
                                                       shape.getchannel("A"), decoration, floor_redraw))

    def draw_background(tile_x, tile_y, background):
        background_type = background & 0x3F
        if background_type:
            piece = pieces[0x24]
            harbor_tile = level_map.tile(room_id, tile_x, tile_y).room in HARBOR_ROOMS
            fill = 0 if harbor_tile else ROOF_BACKGROUND_FILL[background_type]
            if fill:
                draw_shape(0, 3500 + fill, tile_x, tile_y, piece[2], piece[3])
            draw_shape(0, 3500 + background_type + (108 if harbor_tile else 0),
                       tile_x, tile_y, piece[2], piece[3])

    def draw_room_tile(tile_x, tile_y):
        tile_type, foreground, background = tile_info(tile_x, tile_y)
        if foreground & 0xc000:
            return
        harbor_tile = level_map.tile(room_id, tile_x, tile_y).room in HARBOR_ROOMS
        if tile_type in (0x00, 0x31):
            draw_background(tile_x, tile_y, background)
            if tile_type == 0x31 and include_curtain:
                glass_frame = ROOF_GLASS_FRAMES[foreground] if foreground < 14 else 8
                dx, dy = ROOF_GLASS_OFFSETS[glass_frame]
                draw_shape(1, 3500 + 0x58 + glass_frame, tile_x, tile_y, dx, dy)
        elif tile_type == 0x01:
            piece = pieces[0x01]
            draw_background(tile_x, tile_y, background)
            if harbor_tile:
                # DrawRoofFloor 23:0288/032a/046c: far cap in back;
                # near cap in front; planks in back with partial edge redraws.
                draw_shape(1, 3612, tile_x, tile_y, 0, piece[6], floor_redraw=True)
                if tile_info(tile_x - 1, tile_y)[0] in (0x00, 0x09, 0x1B, 0x2F, 0x31):
                    # DrawFloorBuf 3:37ca-38d4 / DrawRoofFloor 23:04c4:
                    # the exposed 22-pixel near face stays in front of actors.
                    # Its SHAP alpha starts below the walkable surface.
                    draw_shape(3, 3612, tile_x, tile_y, 0, piece[6], clip_width=22)
                if foreground & 15:
                    draw_shape(1, 3614, tile_x, tile_y, piece[2], piece[3])
                    draw_shape(3, 3613, tile_x, tile_y, piece[8], piece[9])
            else:
                draw_shape(3, 3500 + (foreground & 0x000F) + 0x33, tile_x, tile_y, piece[8], piece[9])
            if not harbor_tile and tile_x < 9 and tile_info(tile_x + 1, tile_y)[0] in (0x00, 0x09, 0x1B, 0x2F, 0x31):
                draw_shape(3, 3500 + min((foreground & 0x000F) + 0x2F, 0x32),
                           tile_x + 1, tile_y, 0, piece[6], ledge=True)
        elif tile_type == 0x14:
            if room_id != 0x0E:
                piece = pieces[0x24]
                draw_shape(3, 3500 + (foreground & 0x001F) + 0x45, tile_x, tile_y,
                           piece[8], piece[9])
        elif tile_type == 47:
            draw_background(tile_x, tile_y, background)
            piece = pieces[47]
            draw_shape(1, 3616, tile_x, tile_y, piece[2], piece[3])
            draw_shape(3, 3615, tile_x, tile_y, piece[8], piece[9])
        elif tile_type == 48:
            draw_background(tile_x, tile_y, background)
        else:
            raise ValueError(f"Opening room has unimplemented tile type {tile_type:#x}")
        decoration_id = (foreground >> 8) & 15
        if decoration_id:
            if decoration_id > len(ROOF_DECORATIONS):
                raise ValueError(f"Unimplemented rooftop decoration {decoration_id}")
            shape, dx, dy, draw_pass = ROOF_DECORATIONS[decoration_id - 1]
            draw_shape(3 if draw_pass == 1 else 1, 3500 + shape, tile_x, tile_y,
                       dx, dy, decoration=True)
            if decoration_id == 2:
                # DrawRoofDecoration 23:021a-023e: the second decoration's
                # front pass draws the first one's piece (SHAP 3559, the
                # 4-pixel edge at X 47) in front as well.
                shape, dx, dy, _pass = ROOF_DECORATIONS[0]
                draw_shape(3, 3500 + shape, tile_x, tile_y, dx, dy, decoration=True)

    # Neighbor rows can overlap the top/bottom five pixels of the room clip.
    tile_rows = range(3, -2, -1) if custom is None else ()
    for tile_y in tile_rows:
        for tile_x in range(-1, 10):
            if level_map.tile(room_id, tile_x, tile_y).room is None:
                # Undefined cells have no scenery. Where there
                # is no upper room, extend the top row's background pattern
                # through the five-pixel viewport margin, without foreground.
                if tile_y == -1 and 0 <= tile_x < 10:
                    bg_type = tile_info(tile_x, 0)[2] & 0x3f
                    if bg_type:
                        strip = shapes[3500 + bg_type + (108 if room_id in HARBOR_ROOMS else 0)].crop(
                            (0, 0, TILE_WIDTH, SCENERY_Y_OFFSET))
                        layers[0].paste(strip, (tile_x * TILE_WIDTH, 0), strip)
                continue
            draw_room_tile(tile_x, tile_y)

    background = Image.new("RGBA", (ROOM_WIDTH, ROOM_HEIGHT), (0, 0, 0, 255))
    for layer in layers[:3]:
        background = Image.alpha_composite(background, layer)
    # Keep the floor ownership of foreground pieces. The native rooftop draw
    # passes distinguish a ledge in back (23:05a2) from the actor's foreground;
    # one flattened overlay incorrectly cuts a lower-floor falling sprite.
    occlusion = {}
    for row in range(-1, 5):
        mask = Image.new("L", (ROOM_WIDTH, ROOM_HEIGHT), 0)
        for piece in foreground_pieces:
            if piece.row >= row and not piece.floor_redraw:
                add_alpha(mask, piece.alpha, piece.x, piece.y)
        for ledge in ledges:
            if ledge.row >= row:
                width = roof_ledge_width(room_id, ledge.row, ledge.row,
                                        ledge.row * TILE_HEIGHT + 106)
                ledge.add_to(mask, width)
        occlusion[row] = mask
    # A customized room (a foreground word with 0xc000, IsCustomizedRoom
    # 3:1310) has no border row (3:32c8-32cc).
    border.paste(0, (0, SCENERY_Y_OFFSET, ROOM_WIDTH, ROOM_HEIGHT))
    customized = any(level_map.tile(room_id, cell % 10, cell // 10).foreground & 0xc000
                     for cell in range(30))
    return RooftopRoom(background, layers[3], occlusion,
                       tuple(ledges), tuple(foreground_pieces), room_id,
                       border_cover=None if custom is not None or customized else border,
                       ceiling_covers=ceilings)


def draw_harbor(frame, room_id, harbor, front=False, level_resource_id=2000, *,
                near_wash=(), near_reflections=(), ripples=()):
    if room_id not in HARBOR_ROOMS:
        return frame
    level_map, shapes, pieces = rooftop_scene_data(level_resource_id)
    layer = Image.new("RGBA", frame.size)
    splash_occlusion = Image.new("L", frame.size) if front and harbor.water else None

    def shape(index, x, bottom, clip=None, occlusion=None):
        sprite = shapes[3500 + index]
        top = bottom - sprite.height
        if clip is not None:
            left, y, right, end = (max(x, clip[0]), max(top, clip[1]),
                                   min(x + sprite.width, clip[2]), min(bottom, clip[3]))
            if left >= right or y >= end:
                return
            sprite = sprite.crop((left - x, y - top, right - x, end - top))
            x, top = left, y
        if occlusion is not None:
            sprite = sprite.copy()
            mask = occlusion.crop((x, top, x + sprite.width, top + sprite.height))
            sprite.putalpha(ImageChops.multiply(sprite.getchannel("A"), ImageChops.invert(mask)))
        layer.alpha_composite(sprite, (x, top))
    if room_id == SHIP_ROOM and harbor.ship_frame <= 98:
        x = harbor.ship_x
        if front:
            shape(123, x + 72, 125 + pieces[48][6])
        else:
            shape(122, x, 125 + pieces[48][3])
            shape(124 + ((-x) & 3), x, 125 + pieces[48][9])
    for row in range(3):
        for column in range(10):
            tile = level_map.tile(room_id, column, row)
            if tile.kind != 47:
                continue
            phase = (tile.foreground + harbor.wave_frame) & 3
            x, y = column * TILE_WIDTH, row * TILE_HEIGHT
            # DrawRoofPillar: DATA cc32/cc3a, offset by ComputeOffsetCellRect.
            if front:
                if splash_occlusion is not None:
                    post = shapes[3615]
                    add_alpha(splash_occlusion, post.getchannel("A"),
                              x + pieces[47][8],
                              (row + 1) * TILE_HEIGHT + SCENERY_Y_OFFSET + pieces[47][9] - post.height)
                bottom = (row + 1) * TILE_HEIGHT + 5 + pieces[46][6]
                wave_top = bottom - shapes[3617 + phase].height
                # The wave's upper rim completes the near post's submerged
                # foot; clipping it to the reflection strip severs that rim.
                shape(117 + phase, column * TILE_WIDTH + pieces[46][5], bottom,
                      (x + 13, min(y + 104, wave_top), x + 43, y + 196))
            else:
                index = 119 + phase
                shape(index - 4 if index > 120 else index,
                      column * TILE_WIDTH + 52, (row + 1) * TILE_HEIGHT + 5 + 13,
                      (x + 52, y + 75, x + 82, y + 167))
    if front:
        # The reflected timber sits under the lip of the wave. Keep
        # the original entry splash on top of both.
        for x, y, patch in near_reflections:
            layer.paste(Image.fromarray(patch), (x, y))
        for x, y, colour in near_wash:
            layer.putpixel((x, y), (*colour, 255))
        # Rings obey the same post order as the six original impact
        # shapes. Draw them first so the bright jets always stay intact.
        for x, y, tumble, colour in ripples:
            if 0 <= x < layer.width and 0 <= y < layer.height:
                if tumble or splash_occlusion is None or not splash_occlusion.getpixel((x, y)):
                    layer.putpixel((x, y), (*colour, 255))
        offsets = (5, 4, 5, 7, 1, 0)
        for entry in harbor.water.values():
            if entry.room == room_id and entry.age < 6:
                index = 128 + entry.age
                sprite = shapes[3500 + index]
                # DrawPillarInBack 23:0f96 only moves the near pillar behind
                # a tumble splash. Ordinary splashes stay behind the pillar.
                shape(index, entry.x - sprite.width // 2,
                      331 + offsets[entry.age] + (27 if entry.tumble else 0),
                      occlusion=None if entry.tumble else splash_occlusion)
    return Image.alpha_composite(frame, layer)


def make_opening_room():
    room_image = build_opening_room().flattened()
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUTPUT_DIR / "opening_room.png"
    room_image.save(path)
    print(f"Wrote {path.name}: Level 1 opening room, {ROOM_WIDTH}x{ROOM_HEIGHT}")
    return room_image


def make_scene_preview(room):
    level_resources = load_resource_file("Prince.rsrc")
    level = level_resources["LEVL"][2000]["data"]
    start_tile = u16(level, 0x219A)
    player_x = (start_tile % 10) * TILE_WIDTH + 14

    kid = load_resource_file("Kid.rsrc")
    palette = kid_palette_for_level(kid, u16(level, 0x2186))
    first_shape_id, _shape_count = struct.unpack_from(">HH", kid["SHPL"][25001]["data"], 0)
    frames = parse_frame_records(kid["FRAM"][25001]["data"])
    player_shape_id = shape_id_for_action(frames, first_shape_id, action=15)
    player = decode_shap(kid["SHAP"][player_shape_id]["data"], palette)
    scene = room.background.copy()
    record = frames[15]
    player_y = character_sprite_top(OPENING_FLOOR_Y + record.offset_y, player.height)
    scene.paste(player, (player_x - record.offset_x, player_y), player)
    scene = Image.alpha_composite(scene, room.foreground)
    path = OUTPUT_DIR / "opening_scene_preview.png"
    scene.save(path)
    print(f"Wrote {path.name}: authentic opening room with the initial Prince sprite")


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    room = build_opening_room()
    room.flattened().save(OUTPUT_DIR / "opening_room.png")
    make_scene_preview(room)
    make_kid_contact_sheet()


if __name__ == "__main__":
    main()
