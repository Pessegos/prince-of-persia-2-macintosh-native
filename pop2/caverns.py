"""Portable drawing commands for the recovered cavern levels."""

import json
import struct
from dataclasses import dataclass
from functools import cached_property, lru_cache
from itertools import product
from pathlib import Path

import numpy
from PIL import Image, ImageChops, ImageOps

from pop2.coordinates import column_left
from pop2.paths import ASSET_DIR
from pop2.cavern_retouch import (
    fill_pillar_corner, retouched_door_sprite, retouched_room_commands, retouched_sprite, ruins_wall_tops,
)
from pop2.opponent_generation import EMPTY_TILES, character_column
from pop2.render_opening import (OpeningRoom, add_ceiling_cover, decode_ctbl, decode_shap,
                                 load_resource_file, ledge_surface_clip, native_buffer_cells)
from pop2.terrain import LevelMap, character_row, floor_contact_x


def drawn_actor_columns(bounds, facing):
    left, _, right, _ = bounds
    return (max(0, character_column(left + (21 if facing else 22))),
            min(9, character_column(right + (23 if facing else 24))))


def floor_redraw_cells(state, bounds):
    # QuickFloor 2:69b6-6ac4; the right-facing climb uses MarkHalf instead.
    if state.facing and 135 <= state.action <= 144:
        return ()
    top_row, bottom_row = character_row(min(365, bounds[1])), character_row(bounds[3])
    if bottom_row == -1:
        bottom_row = 3
    mode = state.animation_state
    if (mode not in (2, 3, 4, 6) and not (mode == 5 and top_row != bottom_row)
            and state.action not in (79, 81)):
        return ()
    rows = []
    if min(365, bounds[3] + 1) > bottom_row * 120 + 106:
        rows.append(bottom_row)
    if top_row != bottom_row:
        rows.append(top_row)
    first, last = drawn_actor_columns(bounds, state.facing)
    return tuple((column, row) for row in rows if 0 <= row < 3
                 for column in range(first, last + 1))


def loose_contact_floor_cell(terrain, loose, room, row, state, record):
    """User-approved leg reveal at the temple running-jump's first slab impact."""
    if (terrain is None or loose is None or record is None or row not in range(3)
            or state.level_kind != 2 or state.actor_type != 0
            or state.source_sequence_id != 21 or state.action != 106
            or state.animation_state != 4 or state.current_y != 6):
        return None
    column = character_column(floor_contact_x(state.target_x, state.facing, record))
    tile = terrain.tile(room, column, row)
    key = room, row * 10 + column
    if (tile.room == room and tile.kind == 11 and tile.foreground & 0x4f == 11
            and loose.active.get(key, 0) > 1):
        return column, row
    return None


def falling_floor_redraw_cells(x, y, height=43):
    # Cave loose MOB: 5:3128-32e0 marks the next column at the bottom
    # and, if different, at the top of its 43-unit bounding rectangle.
    column = x // 51 + 1
    bottom, top = character_row(y), character_row(y - height)
    rows = (bottom,) if top == bottom else (bottom, top)
    return tuple((column, row) for row in rows if 0 <= column < 10 and -1 <= row < 3)


@dataclass(frozen=True)
class CavernRoom(OpeningRoom):
    climb_redraw: dict | None = None
    floor_redraw: dict | None = None
    retained_mask: Image.Image | None = None
    gate_occlusion: dict | None = None
    custom_occlusion: Image.Image | None = None
    torch_occlusion: dict | None = None
    exit_foreground: tuple = ()
    platform_contours: dict | None = None
    stone_floor_pieces: tuple = ()

    @cached_property
    def grit_floor(self):
        from pop2.ruins_ambience import grit_floor_profile

        return grit_floor_profile(self.stone_floor_pieces)

    def actor_mask(self, row, bottom=None, state=None, bounds=None, record=None, peel=None,
                   attachment=None, *, exit_draw_y=None):
        """`peel`, when given, is the frame's `gate_clips`: the stones the
        original draws over every character inside each clip. `attachment`
        is the rectangle of the sword or flask drawn in the same layer."""
        mask = super().actor_mask(row, bottom, state, bounds, record, attachment)
        if self.custom_occlusion is not None:
            # Global front items: DrawCustomRoomImgs 3:239e-23b2 repeats
            # CUST for every dirty cell; DrawHorse 3:23f0-2414 adds the
            # arrival statue to plane 1 independently of the actor's cell.
            mask = ImageChops.lighter(mask, self.custom_occlusion)
        kind = getattr(state, 'level_kind', None)
        if (self.exit_foreground and kind in (2, 3, 4) and state.actor_type == 0
                and 217 <= state.action <= 226 and
                (kind != 3 or (state.current_y if exit_draw_y is None else exit_draw_y) < -24)):
            # Clip the Prince to the doorway contour, preserving the
            # previously drawn actors and scenery under his layer.
            mask = mask.copy()
            for sprite, (x, y) in self.exit_foreground:
                rect = (x, y, x + sprite.width, y + sprite.height)
                mask.paste(ImageChops.lighter(mask.crop(rect), sprite.getchannel('A')), (x, y))
        # Ruins back-layer slabs must not mask reaching/gripping hands.
        # QuickFloor's native repaint commands supply their foreground below.
        # CheckGateInFore 3:2722-2762/2860 peels the movable gate over
        # actors in its own/preceding column, except hanging modes 2/6.
        if not self.gate_occlusion or state is None:
            return mask
        crushed = (record is not None and state.source_sequence_id == 118
                   and 264 <= state.action <= 266)
        if peel is not None and not crushed:
            mask = mask.copy()
            for cell, clip in peel.items():
                cover, (x, y) = self.gate_occlusion[cell]
                rect = (x, y, x + cover.width, y + cover.height)
                if clip is not None:
                    inner = (max(rect[0], clip[0]), max(rect[1], clip[1]),
                             min(rect[2], clip[2]), min(rect[3], clip[3]))
                    if inner[0] >= inner[2] or inner[1] >= inner[3]:
                        continue
                    cover = cover.crop((inner[0] - x, inner[1] - y, inner[2] - x, inner[3] - y))
                    rect = inner
                mask.paste(ImageChops.lighter(mask.crop(rect), cover), rect[:2])
            return mask
        if record is None or state.actor_type == 11 or state.animation_state in (2, 6):
            return mask
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        mask = mask.copy()
        for cover, (x, y) in self.gate_peel(column, row, crushed):
            rect = (x, y, x + cover.width, y + cover.height)
            mask.paste(ImageChops.lighter(mask.crop(rect), cover), (x, y))
        return mask

    def dirty_custom_foreground(self, bounds):
        """CUST alpha within the dirty rectangles merged per cell (5:48e8)."""
        mask = Image.new('L', self.custom_occlusion.size)
        cells = {}
        for left, top, right, bottom in bounds:
            if left >= right or top >= bottom:
                continue
            for column, row in native_buffer_cells((left, top, right + 1, bottom + 1)):
                if row < 0:  # Customized rooms have no upper room strip.
                    continue
                cell = column, row
                cell_left = column * 51
                cell_top = dirty_cell_top(row, customized=True)
                x, y = max(left, cell_left), max(top, cell_top)
                end_x, end_y = min(right + 1, cell_left + 51), min(bottom + 1, (row + 1) * 120 + 5)
                if x < end_x and y < end_y:
                    if cell in cells:
                        old_left, old_top, old_right, old_bottom = cells[cell]
                        x, y = min(x, old_left), min(y, old_top)
                        end_x, end_y = max(end_x, old_right), max(end_y, old_bottom)
                    cells[cell] = x, y, end_x, end_y
        for rect in cells.values():
            mask.paste(self.custom_occlusion.crop(rect), rect[:2])
        return mask

    def gate_clips(self, kid, opponents):
        """CheckGateInFore 3:26e4 for one frame: {gate tile: clip}, the
        stone drawn over everything inside the clip (None: the whole cell
        right of the tile, which the cover already is).

        `kid` is (column, row, mode, crushed, rect) or None, `opponents` the
        room's slots in order as (type, column, row, mode, rect); rects are
        (left, top, right, bottom). For each gate the Kid is tested first
        (3:2722-2762): same row, the gate's column or the one before, not
        modes 2/6; his object rectangle clips the stone (GetObjTableType(2,
        0), 3:2852-285e). Only when he does not match, the first opponent
        slot that does (type 11 skipped, 3:27c8-283a); its clip comes from
        GetObjTableType(3, type) with the type word of the NEXT slot (a3 has
        already moved on, 3:2832-2848). AddCharObj 3:0130 files an opponent
        under kind 2 for types 0, 1 and 6 and 3 otherwise (3:0b08-0b18), and
        number = its type for 1, 6, 7, 8 and 10, else 2 (3:0f10-0f44). No
        object found clips to the whole cell. A slot past the room's count is
        taken as empty. A crushed Kid (actions 264-266) takes 3:2922 and no
        stone is drawn over anyone."""
        clips = {}
        if not self.gate_occlusion or (kid is not None and kid[3]):
            return clips

        def matches(column, row, mode, gate):
            return row == gate[1] and column in (gate[0], gate[0] - 1) and mode not in (2, 6)

        objects = [(2 if kind in (0, 1, 6) else 3, kind if kind in (1, 6, 7, 8, 10) else 2, rect)
                   for kind, _column, _row, _mode, rect in opponents]
        for gate in self.gate_occlusion:
            if kid is not None and matches(kid[0], kid[1], kid[2], gate):
                clips[gate] = kid[4]
                continue
            for slot, (kind, column, row, mode, _rect) in enumerate(opponents):
                if kind == 11 or not matches(column, row, mode, gate):
                    continue
                following = opponents[slot + 1][0] if slot + 1 < len(opponents) else None
                # Without an object the stone keeps the cell's own clip,
                # which starts at the row's top (row * 120 + 5).
                clips[gate] = next((rect for object_kind, number, rect in objects
                                    if object_kind == 3 and number == following),
                                   (0, gate[1] * 120 + 5, 510, 365))
                break
        return clips

    def gate_peel(self, column, row, crushed=False):
        """The positioned gate covers CheckGateInFore peels over a character
        whose column and row are these (modes 2/6 and type 11 excluded by
        the caller)."""
        if not self.gate_occlusion:
            return ()
        cells = ((column, row), (column + 1, row))
        if crushed:
            # The flattened body's foot moves past the gate in one facing.
            # Keep the actual overlapping stone in front throughout the crush.
            cells = tuple(cell for cell in self.gate_occlusion if cell[1] == row)
        return tuple(self.gate_occlusion[cell] for cell in cells if cell in self.gate_occlusion)

    def contact_floor_mask(self, mask, cell):
        # The one-frame leg reveal must also reach the earlier actor-alpha
        # mask: a neighbouring stone base can overlap the struck slab.
        # Remove only the slab's real silhouette, retaining the statue above.
        positioned = None
        # QuickFloor's half repaint stops at the tile boundary; the visible
        # slab contour extends into the next cell, where the toe was cut.
        for sprite, position in (self.platform_contours or {}).get(cell, ()):
            positioned = merge_positioned_mask(positioned, sprite.getchannel('A'), position)
        if positioned is None:
            return mask
        cover, (x, y) = positioned
        rect = (x, y, x + cover.width, y + cover.height)
        result = mask.copy()
        result.paste(ImageChops.subtract(mask.crop(rect), cover), (x, y))
        return result

    def draw_actor_foreground(self, frame, state, bounds, floor_exclusion=None):
        frame = self.draw_actor_floor_foreground(frame, state, bounds, floor_exclusion)
        return self.draw_walkoff_tip(frame, state, bounds)

    def draw_walkoff_tip(self, frame, state, bounds):
        if (not self.platform_contours or bounds is None or state.actor_type != 0
                or state.level_kind not in (2, 4) or state.source_sequence_id != 7
                or state.action != 102 or state.animation_state != 3 or state.facing != 0):
            return frame
        # User's first-frame correction: hide the rear tip along the real
        # diagonal, retaining the original half repaint in all other frames.
        row = character_row(bounds[1])
        records = [record for cell in native_buffer_cells(bounds) if cell[1] == row
                   for record in self.platform_contours.get(cell, ())]
        return self.draw_floor_records(frame, records,
            (max(0, bounds[0]), max(0, bounds[1]), min(510, bounds[2] + 1), min(365, bounds[3] + 1)))

    def draw_actor_floor_foreground(self, frame, state, bounds, floor_exclusion=None):
        surface = ledge_surface_clip(state, bounds)
        if surface is not None and self.floor_redraw is not None:
            # Intentional improvement over ComputeHalfRect: the support line
            # stays visible, but the whole intersecting slab hides the body
            # below it in both directions, during descent as well as ascent.
            row, clip = surface
            records = [record for column, cell_row in native_buffer_cells(bounds)
                       if cell_row == row
                       for record in self.floor_redraw.get((column, row), ())]
            if records:
                return self.draw_floor_records(frame, records, clip)
            # Custom bridge planks have only a half repaint in the export.
            # Keep it when there is no complete slab to promote.
        # QuickFloor 2:69b6-69e2 marks DrawHalf only for right-facing
        # poses 135-144, using the drawn left column and top row.
        clip = None
        if self.climb_redraw and state.facing and 135 <= state.action <= 144:
            column, _ = drawn_actor_columns(bounds, state.facing)
            row = character_row(min(365, bounds[1]))
            records = self.climb_redraw.get((state.action, column, row), ())
        elif self.floor_redraw:
            records = [record for cell in floor_redraw_cells(state, bounds)
                       if cell != floor_exclusion
                       for record in self.floor_redraw.get(cell, ())]
            clip = (max(0, bounds[0] + int(bool(state.facing))), max(0, bounds[1]),
                    min(510, bounds[2] + 1), min(365, bounds[3] + 1))
        else:
            return frame
        return self.draw_floor_records(frame, records, clip)

    def draw_falling_foreground(self, frame, x, y, size=(87, 43)):
        width, height = size
        records = [record for cell in falling_floor_redraw_cells(x, y, height)
                   for record in (self.floor_redraw or {}).get(cell, ())]
        # Caller includes the raster footprint as well as ComputeMobRect's
        # logical box (5:32f6); bottom Y+1 remains exclusive.
        return self.draw_floor_records(frame, records, (x, y - height, x + width, y + 1))

    def draw_floor_records(self, frame, records, clip):
        for sprite, position in records:
            if clip is not None:
                x, y = position
                left, top = max(x, clip[0]), max(y, clip[1])
                right, bottom = min(x + sprite.width, clip[2]), min(y + sprite.height, clip[3])
                if left >= right or top >= bottom:
                    continue
                sprite = sprite.crop((left - x, top - y, right - x, bottom - y))
                position = (left, top)
            frame.paste(sprite, position, sprite)
            # RedrawCell emits DrawHalf before DrawForeImg. Keep ordinary
            # foreground pillars in front of the repainted floor strip.
            x, y = position
            cover = self.foreground.crop((x, y, x + sprite.width, y + sprite.height))
            frame.paste(cover, position, cover)
        return frame


def cavern_exit_clip(terrain, room, row, state, record):
    # ClipChar4:416a-420c uses a distinct DATA rectangle per environment.
    # Only its top/right replace the actor clip: temple13/80,
    # caves17/71, ruins11/76.
    if state.actor_type != 0 or not 217 <= state.action <= 226 or state.current_y >= -24:
        return None
    environment = struct.unpack_from('>H', terrain.level, 0x2186)[0]
    rect = {2: (13, -51, 364, 80), 3: (17, 0, 364, 71), 4: (11, -51, 364, 76)}.get(environment)
    if rect is None:
        return None
    column = character_column(floor_contact_x(state.target_x, state.facing, record))
    column += int(terrain.tile(room, column, row).kind == 16)
    top, left = max(0, row * 120 + rect[0]), max(0, column * 51 + rect[1])
    bottom, right = min(365, row * 120 + rect[2]), min(510, column * 51 + rect[3])
    return (top, right) if top < bottom and left < right else None


def cavern_clip_top(terrain, room, row, state, bounds):
    """ClipChar 4:4230-43de, shared by caverns and ruins (kinds 3/4)."""
    if state.animation_state == 9 or state.actor_type in (7, 8):
        return 0
    # Entry/exit poses use a separate environment rectangle at 4:416a-420c.
    # Do not apply the ordinary-body branch to those poses.
    if state.actor_type == 0 and 217 <= state.action <= 226:
        return 0
    left, top, right, bottom = bounds
    boundary = row * 120 + 5
    char_top = min(365, top)
    if row != 0 and (bottom <= boundary or char_top <= boundary - 28):
        return 0
    if top - 1 >= boundary:
        return 0
    level_number = struct.unpack_from('>H', terrain.level, 0x218a)[0]
    environment = struct.unpack_from('>H', terrain.level, 0x2186)[0]
    # 4:431e-436c: no top clip in native rooms 16 of level 9, 27 of level
    # 6, 3 and 6 of the final environment (6) and 1 of level 14.
    if ((room == 15 and level_number == 9) or (room == 26 and level_number == 6)
            or (room in (2, 5) and environment == 6) or (room == 0 and level_number == 14)):
        return 0
    if not (state.facing and 87 <= state.action <= 99):
        # GetCharEdges 4:5d20-5e52 expands width by one before GetCharCol.
        # character_column accepts foot-space X; drawn-space X is 21/22
        # pixels further right, depending on the mirrored sprite anchor.
        first, last = drawn_actor_columns(bounds, state.facing)
        top_row = character_row(char_top)
        first_tile = terrain.tile(room, first, top_row)
        if clip_cell_kind(terrain, room, first, top_row, first_tile) in EMPTY_TILES:
            return 0
        if first_tile.room == 0 and level_number == 14:
            return 0
        # 4:42a2-42c4: in the final environment the cell's native rooms 7
        # and 8 take no top clip either, except during SEQS 14 (the jump up).
        if (first_tile.room in (6, 7) and environment == 6
                and getattr(state, 'source_sequence_id', None) != 14):
            return 0
        if not (state.animation_state == 0 and state.action in (79, 81)):
            if clip_cell_kind(terrain, room, last, top_row) in EMPTY_TILES:
                return 0
    return boundary


def ruins_clip_right(terrain, room, row, state, bounds):
    """The right edge ClipChar's ruins leaf 7:3576 (4:4408, environment 4)
    gives a character, or None. Column = GetColumn 5:48b0 of GetCharEdges'
    right edge (a5-0x3566, working X, exclusive); when ReadCell 4:27ee finds
    a wall (IsWall 3:4ef2) there in the character's row (a5-0x5048) and in
    the drawn top row (a5-0x34a0), that one not kind 7 and in his own room,
    the clip ends at that column's left edge (7:35b0-35f2). ClipChar skips
    the leaf for mode 9 and the exit's stair poses (4:416a-420c, 4:4210).
    The second part (7:35f6-3696) is for types 7 and 8 only, not modelled."""
    if state.animation_state == 9:
        return None
    if (state.actor_type == 0 and 217 <= state.action <= 226
            and getattr(state, 'current_y', 0) < -24):
        return None  # The stair rectangle's branch, as cavern_exit_clip.
    working = bounds[2] + 1 + 207
    column = (working - 4) // 51 - 4
    if clip_cell_kind(terrain, room, column, row) not in RUINS_CLIP_WALLS:
        return None
    top_row = character_row(min(365, bounds[1]))
    tile = terrain.tile(room, column, top_row)
    kind = clip_cell_kind(terrain, room, column, top_row, tile)
    if kind not in RUINS_CLIP_WALLS or kind == 7 or tile.room != room:
        return None
    return tile.column * 51


# IsWall 3:4ef2.
RUINS_CLIP_WALLS = (20, 2, 7, 25, 43)


def clip_cell_kind(terrain, room, column, row, tile=None):
    """The cell kind ReadCell 4:27ee gives ClipChar: a cell whose room is
    past the level's room count (LEVL 0x2180, 4:2844-2852) reads as
    GetUndefineCellId 4:28b6 gives it, like one past a missing link."""
    tile = tile if tile is not None else terrain.tile(room, column, row)
    if tile.room is not None and tile.room + 1 > struct.unpack_from('>H', terrain.level, 0x2180)[0]:
        return terrain.undefined_cell(room, column, row)
    return tile.kind


# Levels whose scenery is the original renderer's export, by LEVL environment:
# Native scenery by LEVL environment: caverns (3), ruins (4), temple (2)
# and the final tower (6). The final battle's moving scenery is still open.
SCENERY_LEVELS = {3: (3, 4, 5), 4: (6, 7, 8, 9), 2: (10, 11, 12, 13), 6: (14,)}
RUINS_LEVELS = SCENERY_LEVELS[4]
TEMPLE_LEVELS = SCENERY_LEVELS[2]
FINAL_LEVELS = SCENERY_LEVELS[6]
# Masked structural back pieces: floors and the side faces of solid walls.
# Opaque fills, far walls, columns, and moving doors are separate pieces.
CAVERN_CEILINGS = frozenset((*range(3525, 3529), *range(3550, 3558), 3568, 3614, 4226, 4227, 4228))
# DrawRuinFloor's surfaces, lips, stairs and the floor attached to pillar/gate bases.
RUINS_FLOOR_SHAPES = frozenset((*range(3514, 3519), 3520, 3521, 3523, 3531, 3535, 3536,
                               3537, 3541, 3543, 3544, 3548, 3549, 3552, 3553, 3554, 3576))
# The broken slab a fallen loose floor leaves on the floor below (tile kind 14):
# its back and its front, which only ever comes with it.
RUINS_DEBRIS_SHAPES = frozenset((3519, 3522))
RUINS_CEILINGS = frozenset((*range(3514, 3518), 3520, 3521, 3523, 3525, 3526, 3552, 3553, 3554, 3576))
TEMPLE_CEILINGS = frozenset((3521, 3528, 3541, 3542, 3543, 3544))
# DrawCaveTorch 8:2ae8 and DrawTempTorch 10:1196-11cc, library 4.
TEMPLE_TORCH_SHAPES = range(3596, 3602)
# CUST room enter hooks loading a CTBL over the room palette (S03_508A):
# level five's carpet room (CheckCarpetImg 8:0d30, CTBL 3501 at 64), level
# six's start room (CUST kind 22, 7:37a6, CTBL 3502 at 64) and level eight's
# throne room (kind 34, 7:3864, Ruins CTBL 3501 at 48).
ROOM_PALETTES = {(5, 2): 3501, (6, 26): 3502, (8, 8): 3501}
# Final.rsrc names these CTBLs Chess/Spider, Crystal/Escher and Princess.
# CODE 9 loads them at 9:1a90, 1d84 and 00c6 respectively. The Macintosh
# room screenshots identify the retained rooms 9/10 with their source scenes.
ROOM_PALETTES.update({(14, room): 3501 for room in (2, 3, 4, 8)})
ROOM_PALETTES.update({(14, room): 3502 for room in (5, 6, 7, 9)})
ROOM_PALETTES[14, 10] = 3503


def scenery_name(level_number):
    if level_number == 3:
        return 'caverns_entry.json'
    kind = ('final' if level_number in FINAL_LEVELS else 'ruins' if level_number in RUINS_LEVELS
            else 'temple' if level_number in TEMPLE_LEVELS else 'caverns')
    return f"{kind}_level{level_number}.json"


# The room whose exit closes behind the Prince as he enters. Level six's
# cliff exit (S07_373E, called from CutChar 6:4d7c-4d92) brings him out of
# native room 3's door instead of its start room.
ENTRY_ROOMS = {6: 2}


def entry_room(level_number, start_room):
    return ENTRY_ROOMS.get(level_number, start_room)


def scenery_available(level_number):
    # Imports before level six's support lack the ruins files.
    return ((ASSET_DIR / scenery_name(level_number)).is_file()
            and (ASSET_DIR / scenery_resource(level_number)).is_file())


def scenery_resource(level_number):
    if level_number in FINAL_LEVELS:
        return 'Final.rsrc'
    if level_number in TEMPLE_LEVELS:
        return 'Temple.rsrc'
    return 'Ruins.rsrc' if level_number in RUINS_LEVELS else 'Caverns.rsrc'


def custom_foreground_records(resources, room_id):
    custom = resources.get('CUST', {}).get(4000 + room_id * 25)
    if custom is None:
        return frozenset()
    data = custom['data']
    if len(data) < 30:
        raise ValueError('Truncated custom scenery header')
    first = struct.unpack_from('>H', data, 2)[0]
    count = struct.unpack_from('>H', data, 28)[0]
    if len(data) < 30 + count * 32:
        raise ValueError('Truncated custom scenery records')
    records = set()
    for offset in range(30, 30 + count * 32, 32):
        index, bottom, x, draw_pass, mode, hidden = struct.unpack_from('>6h', data, offset)
        if draw_pass == 1 and hidden != -1:
            records.add((first + index, x, bottom, mode))
    return frozenset(records)


def customized_room(level, room_id):
    """IsCustomizedRoom 3:1310: one of the room's 30 foreground words has 0xc000.

    Room setup keeps it at a5-0x4fb0 (3:1c3c-1c46), with or without a CUST
    record (LoadCustomRoomData 3:1378 locks one when it exists)."""
    return any(struct.unpack_from('>H', level, 0x780 + room_id * 120 + cell * 4)[0] & 0xc000
               for cell in range(30))


def dirty_cell_top(row, customized):
    """The top of ComputeClipRect 5:0162's clip for a dirty cell of `row`.

    Rows start at row * 120 + 5 below the five-pixel border row (-1, the
    room above's last row, 0-5). A customized room has no border row
    (RedrawCellFast 3:1cb0-1cb4 and the dirty pass 3:32c8-32cc skip it),
    and its first row's clip reaches the top instead (5:01ba-01c4)."""
    if row == 0 and customized:
        return 0
    return max(0, row * 120 + 5)


_CUSTOMIZED_ROOMS = {}


def customized_rooms(level_number):
    """The rooms of a scenery level for which `customized_room` holds."""
    if not (ASSET_DIR / 'Prince.rsrc').is_file():
        return frozenset()
    if level_number not in _CUSTOMIZED_ROOMS:
        from pop2.level_data import LevelDefinition

        level = LevelDefinition.read(load_resource_file('Prince.rsrc'), level_number).data
        _CUSTOMIZED_ROOMS[level_number] = frozenset(room for room in range(32) if customized_room(level, room))
    return _CUSTOMIZED_ROOMS[level_number]


_WALL_REDRAWS = {}


def temple_wall_redraws(level_number):
    """{(room, column, row, shape)}: a temple wall cell that, redrawn alone,
    draws the two-column front face of the wall on its left.

    The kind-20 drawer's front pass (10:03a4-0402) takes shape 22 + (fg & 3).
    For fg & 3 of 2 or 3 a clean cut (A5-4832 set) draws nothing there, as
    the left cell's shape 22/23 already spans both columns; a dirty cell
    (RedrawCell 3:1d3a, A5-4832 clear) draws shape 20 + (fg & 3) 51 pixels
    left, clipped to itself. The export keeps the clean cut's commands only.
    """
    if level_number not in TEMPLE_LEVELS or not (ASSET_DIR / 'Prince.rsrc').is_file():
        return frozenset()
    if level_number not in _WALL_REDRAWS:
        from pop2.level_data import LevelDefinition

        terrain = LevelMap(LevelDefinition.read(load_resource_file('Prince.rsrc'), level_number).data)
        customized = customized_rooms(level_number)

        def tiles(room):
            for row, column in product(range(3), range(10)):
                yield column, row, terrain.tile(room, column, row), room
            above = terrain.neighbor(room, 'up')
            if above is not None and room not in customized:
                # The border row (RedrawTopFast 3:1f4e) is the upper room's last row.
                for column in range(10):
                    yield column, -1, terrain.tile(above, column, 2), above

        _WALL_REDRAWS[level_number] = frozenset(
            (room, column, row, 3520 + (tile.foreground & 3))
            for room in range(32) for column, row, tile, owner in tiles(room)
            if tile.room == owner and tile.kind == 20 and tile.foreground & 3 in (2, 3))
    return _WALL_REDRAWS[level_number]


def cavern_assets(level_number=3):
    if type(level_number) is not int or level_number not in (3, 4, 5, *RUINS_LEVELS, *TEMPLE_LEVELS,
                                                             *FINAL_LEVELS):
        raise ValueError(f'Unsupported cavern scenery level {level_number}')
    return _cavern_assets(level_number)


def room_assets(level_number, room_id):
    """cavern_assets with the palette of the room on screen.

    Room 3 of level five is a CUST kind-0 room; its enter hook CheckCarpetImg
    (8:0d30, table a5-0x4c2e) loads CTBL 3501 over entries 64-183.
    The final tower switches among its four original CTBLs by scene.
    """
    program, resources, palette, shapes = cavern_assets(level_number)
    if (level_number, room_id) not in ROOM_PALETTES:
        return program, resources, palette, shapes
    return program, resources, *_custom_room_palette(level_number, room_id)


@lru_cache(maxsize=2)
def _custom_room_palette(level_number, room_id):
    _program, resources, palette, _shapes = cavern_assets(level_number)
    palette = dict(palette)
    palette.update(decode_ctbl(resources['CTBL'][ROOM_PALETTES[level_number, room_id]]['data']))
    return palette, {}


@lru_cache(maxsize=3)
def _cavern_assets(level_number):
    program = json.loads((ASSET_DIR / scenery_name(level_number)).read_text(encoding='ascii'))
    if program.get('level') != level_number:
        raise ValueError('Cavern scenery belongs to a different level')
    resources = load_resource_file(scenery_resource(level_number))
    if level_number in TEMPLE_LEVELS and not any(program.get('torches', {}).values()):
        # Existing temple imports already contain all candle commands. Recover
        # their animation records in memory; no asset reimport is needed.
        from pop2.level_data import LevelDefinition

        terrain = LevelMap(LevelDefinition.read(load_resource_file('Prince.rsrc'), level_number).data)
        program['torches'] = {room: temple_torch_records(commands, terrain, int(room), resources)
                              for room, commands in program['rooms'].items()}
    return program, resources, decode_ctbl(resources['CTBL'][3500]['data']), {}


def temple_torch_records(commands, terrain, room_id, resources):
    """DrawTempTorch's admitted flame clips, keyed by their source cell.

    10:11ac copies the PIEC offset at 0x186. A flame may extend into the
    next drawing slot, whose column is therefore not its logical source.
    """
    offset_x = struct.unpack_from('>h', resources['PIEC'][3500]['data'], 0x186)[0]
    records = []
    for command in commands:
        if command[7] != 4 or command[1] not in TEMPLE_TORCH_SHAPES:
            continue
        column, remainder = divmod(command[2] - offset_x, 51)
        if remainder:
            continue
        tile = terrain.tile(room_id, column, command[5])
        if tile.kind == 19:
            records.append({'room': tile.room, 'cell': tile.row * 10 + tile.column,
                            'foreground': tile.foreground, 'command': command,
                            'first_shape': TEMPLE_TORCH_SHAPES.start,
                            'frame_count': len(TEMPLE_TORCH_SHAPES)})
    return records


def room_indices(level_number, room_id):
    """The exported room as palette indices (back, then front pieces),
    for a scene that draws a game room (DrawRoomFromNIS 2:03d4).

    Only the scenery set (library 4) is drawn: items and torches are
    animated by the game, not part of the static picture."""
    from pop2.intro import indexed_shape

    program, resources, _palette, _shapes = cavern_assets(level_number)
    layers = {name: Image.new('LA', (510, 365)) for name in ('back', 'front')}
    shapes = {}
    for command in program['rooms'][str(room_id)]:
        layer, index, _x, _bottom, flags = command[:5]
        library = command[7] if len(command) >= 8 else 4
        if library not in (4, 5):
            continue
        if (library, index, flags) not in shapes:
            source = resources if library == 4 else load_resource_file('Kid.rsrc')
            shape = indexed_shape(source['SHAP'][index]['data'], allow_trailing=True)
            # Transfer mode 0 copies index zero too; mode 16 masks it.
            mask = Image.new('L', shape.size, 255) if flags == 0 else shape.point([0] + [255] * 255)
            shapes[library, index, flags] = Image.merge('LA', (shape, mask))
        clipped = clipped_sprite(shapes[library, index, flags], command)
        if clipped is not None:
            sprite, position = clipped
            layers[layer].paste(sprite, position, sprite.getchannel('A'))
    picture = layers['back'].getchannel('L')
    picture.paste(layers['front'].getchannel('L'), (0, 0), layers['front'].getchannel('A'))
    return picture


def room_palette(level_number, palette_id=3500):
    """The scenery file's CTBL as {index: (r, g, b)}."""
    _program, resources, _palette, _shapes = cavern_assets(level_number)
    return {index: tuple(color[:3]) for index, color in
            decode_ctbl(resources['CTBL'][palette_id]['data']).items()}


def draw_slide_rocks(frame, room_id, rocks, terrain, *, level_number=10, front=None):
    """The temple's sliding rocks in the room (DrawMob 10:1788 pieces,
    clipped to ComputeMobRect's rectangle). ``front`` selects the pieces
    DrawObjs puts behind (False) or over (True) the characters; None draws
    them all."""
    from pop2.slide_rocks import in_front_of_characters, object_shape

    objects = [item for item in rocks.objects(terrain, room_id + 1)
               if front is None or in_front_of_characters(item[0]) == front]
    if not objects:
        return frame

    _program, resources, palette, shapes = room_assets(level_number, room_id)
    frame = frame.copy()
    for kind, x, y, phase, (top, left, bottom, right) in objects:
        sprite = cavern_command_sprite(['back', object_shape(kind, phase), x, y, 16],
                                       resources, palette, shapes)
        sprite_top = y - sprite.height
        clip = (max(left, x, 0), max(top, sprite_top, 0),
                min(right, x + sprite.width, frame.width), min(bottom, y, frame.height))
        if clip[0] < clip[2] and clip[1] < clip[3]:
            piece = sprite.crop((clip[0] - x, clip[1] - sprite_top, clip[2] - x, clip[3] - sprite_top))
            frame.paste(piece, clip[:2], piece)
    return frame


def trapdoor_drawing_commands(index, x, bottom):
    """DrawObjTrapDoor 10:26ea, with AddMid's inclusive-Y conversion applied.

    The flat pose has a masked top and a copied front lip, like a floor.
    Its moving-object X already includes ATMTrapDoor's animation offset.
    """
    if index == 3528:
        return (['back', 3528, x + 1, bottom, 16],
                ['back', 3529, x, bottom, 0])
    return (['back', index, x, bottom, 16],)


def trapdoor_floor_redraw_cells(clip):
    """ATMTrapDoor 10:24a2's extra MarkFloor rect, then 5:19f8's cells."""
    left, top, right, bottom = clip
    left += 25
    if left >= right or top >= bottom:
        return ()
    first, last = (max(0, min(9, value // 51)) for value in (left, right))
    above, below = (max(-1, min(2, (value - 5) // 120)) for value in (top, bottom))
    return tuple((column, row) for row in range(above, below + 1)
                 for column in range(first, last + 1))


def draw_trapdoors(frame, room_id, objects, terrain, *, level_number=10, art=None):
    """ATMTrapDoor 10:225c's opening door: the animation piece at its
    offset, within ComputeMobRect's rectangle (height + 1 up, at least to
    the cell's X + 77 across). With room art, replay the marked floor buffers
    over the panels: back-plane floor tops also occlude the rotating piece.
    """
    # ATMTrapDoor 10:2274-22da projects neighbouring MOBs into this view.
    # In particular, a bottom-row panel above can swing below the top edge.
    offsets = {room_id: 0}
    for direction, offset in (('up', -364), ('down', 364)):
        neighbor = terrain.neighbor(room_id, direction)
        if neighbor is not None:
            offsets.setdefault(neighbor, offset)
    objects = [(index, x, y + offsets[room], origin)
               for room, index, x, y, origin in objects if room in offsets]
    if not objects:
        return frame
    _program, resources, palette, shapes = room_assets(level_number, room_id)
    frame = frame.copy()
    floor_cells = set()
    for index, x, y, origin in objects:
        sprite = cavern_command_sprite(['back', index, x, y, 16], resources, palette, shapes)
        right = x + max(sprite.width + 1, origin + 77 - x)
        clip = (max(x, 0), max(y - sprite.height - 1, 0), min(right, frame.width), min(y + 1, frame.height))
        floor_cells.update(trapdoor_floor_redraw_cells(clip))
        for command in trapdoor_drawing_commands(index, x, y):
            sprite = cavern_command_sprite(command, resources, palette, shapes)
            px, bottom = command[2:4]
            top = bottom - sprite.height
            left, above = max(px, clip[0]), max(top, clip[1])
            end_x, end_y = min(px + sprite.width, clip[2]), min(bottom, clip[3])
            if left < end_x and above < end_y:
                piece = sprite.crop((left - px, above - top, end_x - px, end_y - top))
                frame.paste(piece, (left, above), piece)
    if art is not None:
        records = [record for cell in sorted(floor_cells, key=lambda cell: (-cell[1], cell[0]))
                   for record in (art.floor_redraw or {}).get(cell, ())]
        art.draw_floor_records(frame, records, None)
    return frame


def flask_shape(data, palette, draw_mode):
    flags, stride, width, height = struct.unpack_from('>HhhH', data)
    if flags & 0xf000 != 0x9000:
        return decode_shap(data, palette)
    if stride <= 0 or not 0 < width <= stride * 8 or height <= 0:
        raise ValueError('Invalid monochrome flask dimensions')
    pixels = bytearray()
    cursor, expected = 12, stride * height
    if flags & 0x0200:
        # hGetNShapeItem 17:5f78-5fa0: whole-bitmap RLE, not color row RLE.
        while len(pixels) < expected:
            if cursor >= len(data):
                raise ValueError('Truncated monochrome flask')
            token = data[cursor]
            cursor += 1
            if token & 128:
                if cursor >= len(data):
                    raise ValueError('Truncated monochrome repeat')
                pixels.extend([data[cursor]] * ((token & 127) + 3))
                cursor += 1
            else:
                if token == 0 or cursor + token > len(data):
                    raise ValueError('Invalid monochrome literal')
                pixels.extend(data[cursor:cursor + token])
                cursor += token
        if len(pixels) != expected:
            raise ValueError('Monochrome flask exceeds its dimensions')
    else:
        pixels.extend(data[12:12 + expected])
        if len(pixels) != expected:
            raise ValueError('Truncated monochrome flask')
    image = Image.new('RGBA', (width, height))
    color = palette[draw_mode]
    image.putdata([color if pixels[y * stride + x // 8] & (128 >> (x % 8)) else (0, 0, 0, 0)
                   for y in range(height) for x in range(width)])
    return image


@lru_cache(maxsize=1)
def flask_assets():
    resources = load_resource_file('Prince.rsrc')
    # LoadFlaskSet 3:564c relocates CTBL:3000 to index 224.
    # RemapCTBL 17:6a78 starts at 224, not 224 + the original first index (1).
    palette = {223 + index: color for index, color in decode_ctbl(resources['CTBL'][3000]['data']).items()}
    return resources, palette


def cavern_flask_instances(program, room_id, terrain):
    placed = set()
    for command in program['rooms'][str(room_id)]:
        if len(command) < 10 or command[7] != 1 or command[1] not in (3001, 3002):
            continue
        placed.add((command[8], command[9]))
        tile = terrain.tile(room_id, command[8], command[9])
        if tile.room is not None and tile.kind == 10:
            yield command, tile
    # Flasks written during play (the final tower's room-3 drops, 9:00e2)
    # have no static command: place them like the imported ones.
    state = getattr(terrain, 'caverns', None)
    if state is None:
        return
    for (room, cell), (kind, _value) in sorted(state.potions.tiles.items()):
        column, row = cell % 10, cell // 10
        if room != room_id or kind != 10 or (column, row) in placed:
            continue
        tile = terrain.tile(room_id, column, row)
        if tile.room is not None and tile.kind == 10:
            yield flask_command(column, row), tile


def flask_command(column, row):
    """A library-1 flask's front command: shape 3001 with its bottom at the
    floor line (row * 120 + 110), 29 pixels into the cell."""
    x, y = column * 51 + 29, row * 120 + 110
    return ['front', 3001, x, y, 16, row, [y - 16, x, y, x + 12], 1, column, row]


FLAME_LEVEL, FLAME_ROOM, FLAME_CUSTOM = 13, 3, 4075
# DATA a5-0x2b7c: the CUST 4075 records of a flare (counter bit 0x80).
FLARE_RECORDS = (14, 14, 15, 16, 16, 14)
# 10:29f8/2ab4: the flame cell's foreground (native room 4, cell 11) set to
# a five-step flare.
FLARE = 0x85


def flash_viewport(image, index, room=None):
    """SetPaletteToColorIdx 3:4fbc: entries 1-254 take colour `index`;
    entry 0 (white) and 255 (black) keep theirs. The port's frames hold
    colours, not indices: pure white and black pixels stand for 0 and 255.
    Index 225 is the flame's white (Kid CTBL 4077, stored at 224-239).

    `room`, a (left, top, right, bottom) box, is the scenery area: no
    scenery or character image uses index 255 (every SHAP of the temple,
    final, Kid and opponent files), so its black pixels are other entries
    and take the colour too. The original's flash leaves the whole room
    white (level 13 room 4); only the area around it stays black."""
    import numpy

    kid = load_resource_file('Kid.rsrc')
    color = decode_ctbl(kid['CTBL'][4077]['data']).get(index)
    if color is None:
        return image
    pixels = numpy.array(image.convert('RGBA'))
    rgb = pixels[..., :3]
    white = numpy.all(rgb == 255, axis=-1)
    kept = numpy.all(rgb == 0, axis=-1) | white
    if room is not None:
        left, top, right, bottom = room
        kept[top:bottom, left:right] = white[top:bottom, left:right]
    pixels[~kept, :3] = color[:3]
    return Image.fromarray(pixels, 'RGBA')


def advance_flame(counter):
    """AnimTrob 5:0d0a's tile-43 case 10:2cc2: 0..11, then 0 again; a flare
    (bit 0x80) counts its low four bits down to 0x80, then returns to 0."""
    if counter & 0x80:
        return 0 if not counter & 15 else counter - 1
    return counter + 1 if counter < 11 else 0


def flame_record(counter):
    """DrawTempSacredFlame 10:2d5a: a flare draws a5-0x2b7c[counter & 0x7f],
    otherwise CUST 4075 record counter + 2."""
    return FLARE_RECORDS[counter & 0x7f] if counter & 0x80 else counter + 2


def draw_temple_flame(frame, room_id, counter, *, level_number=FLAME_LEVEL, cover=None):
    """DrawTempSacredFlame 10:2d5a: the CUST 4075 record of `flame_record`
    (SHAP 4077 + record - 2, Kid.rsrc), at the record's X and bottom. A
    flare record is drawn with pass 1 after the actors. The ordinary flame
    uses pass 11 behind them."""
    if (level_number, room_id) != (FLAME_LEVEL, FLAME_ROOM):
        return frame
    import struct

    _program, resources, palette, shapes = room_assets(level_number, room_id)
    custom = resources.get('CUST', {}).get(FLAME_CUSTOM)
    if custom is None:
        return frame
    data = custom['data']
    record = flame_record(counter)
    shape_index, bottom, x, _pass, mode = struct.unpack_from('>5h', data, 30 + record * 32)
    shape = struct.unpack_from('>H', data, 2)[0] + shape_index
    sprite = cavern_command_sprite(['back', shape, x, bottom, mode, 0, [], 5], resources, palette, shapes)
    top = bottom - sprite.height
    alpha = sprite.getchannel('A')
    if cover is not None and record == FLARE_RECORDS[0]:
        # The short flare's edge is painted under the static altar rim.
        front = cover.crop((x, top, x + sprite.width, bottom)).getchannel('A')
        alpha = ImageChops.multiply(alpha, ImageChops.invert(front))
    frame = frame.copy()
    frame.paste(sprite, (x, top), alpha)
    return frame


# The exported room 3 draws DrawFinlSpider's resting fangs (CUST 4050
# records 3 and 7); records 3-10 are their frames (SHAP 4053-4060).
FINAL_MOVING_SHAPES = {2: range(4053, 4061)}


def draw_final_scenery(frame, room_id, state, *, level_number=14, front=False, terrain=None):
    """Level 14's fangs, face, crystal glints and gargoyle faces
    (pop2.final_scenery): their CUST records, moved as the drawing hooks
    move them. Pass 1 is a front image; passes 0 and 11 are back ones.
    A room not yet entered (a map preview) draws its trob cells from the
    level's own words, `terrain` being its LevelMap."""
    from pop2.final_scenery import CRYSTAL_ROOM, GARGOYLE_ROOMS, TROB_KINDS, scenery_images

    # DrawBFItem 3:2f70-2f82 backs up the pixels under each crystal star.
    # Peel 3:05cc restores them before the next frame. Compose the crystals
    # from their current words even when an old save contains a stale star.
    words_attr = 'final_scenery' if room_id == CRYSTAL_ROOM else 'final_scenery_drawn'
    drawn = {cell: word for (room, cell), word in getattr(state, words_attr, {}).items()
             if room == room_id}
    if not drawn and terrain is not None and room_id in TROB_KINDS:
        tiles = {cell: terrain.tile(room_id, cell % 10, cell // 10) for cell in range(30)}
        drawn = {cell: tile.foreground for cell, tile in tiles.items()
                 if tile.kind == TROB_KINDS[room_id]}
    words = sorted(drawn.items())
    if not words:
        return frame
    _program, resources, palette, shapes = room_assets(level_number, room_id)
    custom = resources.get('CUST', {}).get(4000 + room_id * 25)
    if custom is None:
        return frame
    data = custom['data']
    first, count = struct.unpack_from('>H', data, 2)[0], struct.unpack_from('>H', data, 28)[0]
    for cell, word in words:
        for image in scenery_images(room_id, word):
            if (image.draw_pass == 1) != front or not 0 <= image.record < count:
                continue
            shape_index, bottom, x, _pass, mode = struct.unpack_from('>5h', data, 30 + image.record * 32)
            x = image.x if image.x is not None else x + image.dx
            bottom = image.bottom if image.bottom is not None else bottom + image.dy
            command = ['back', first + shape_index, x, bottom, mode, 0, [], 4]
            sprite = cavern_command_sprite(command, resources, palette, shapes)
            if room_id == CRYSTAL_ROOM or room_id in GARGOYLE_ROOMS:
                # The crystal and gargoyle drawers call DrawCustomRoomImg
                # (9:202c/22fa), which intersects the SHAP with the current
                # cell at 3:246c-2486. A gargoyle's resting CUST can cross it.
                row, column = divmod(cell, 10)
                command[6] = (dirty_cell_top(row, customized=True), column_left(column),
                              dirty_cell_top(row + 1, customized=True), column_left(column + 1))
                clipped = clipped_sprite(sprite, command)
                if clipped is not None:
                    sprite, position = clipped
                    frame.paste(sprite, position, sprite)
                continue
            frame.paste(sprite, (x, bottom - sprite.height), sprite)
    return frame


@lru_cache(maxsize=64)
def later_front_cover(level_number, room_id, index):
    """The alpha of the front pieces the room's front pass draws after its
    command `index` (an item), as (mask, (x, y)) or None. The port draws
    items over the finished scenery; the original's front pass draws them in
    command order, so a later piece covers them (level 14 room 7's flask
    under 3 px of SHAP 4179)."""
    program, resources, palette, shapes = cavern_assets(level_number)
    commands = program['rooms'][str(room_id)]
    cover = None
    for command in commands[index + 1:]:
        library = command[7] if len(command) >= 8 else 4
        if command[0] != 'front' or library in (0, 1, 5):
            continue
        clipped = clipped_sprite(cavern_command_sprite(command, resources, palette, shapes), command)
        if clipped is not None:
            sprite, position = clipped
            cover = merge_positioned_mask(cover, sprite.getchannel('A'), position)
    return cover


def covered_item(sprite, position, cover):
    """`sprite` at `position` with the pixels under `cover` removed."""
    if cover is None:
        return sprite
    mask, (x, y) = cover
    layer = Image.new('L', sprite.size)
    layer.paste(mask, (x - position[0], y - position[1]))
    if layer.getbbox() is None:
        return sprite
    sprite = sprite.copy()
    sprite.putalpha(ImageChops.multiply(sprite.getchannel('A'), ImageChops.invert(layer)))
    return sprite


# Port preference. Two extra inks for healing bubbles, past the Mac table's
# last entry. Poison reuses the Mac blues. Neither changes the bottle itself.
_DOS_REDS = {239: (222, 29, 34, 255), 240: (255, 108, 93, 255)}


def flask_ink(kind, potion_colors):
    if kind in (1, 2):
        return 239 if potion_colors == 'dos' else 233
    if kind == 5:
        return 233 if potion_colors == 'dos' else 237
    return 235


def draw_cavern_flasks(frame, room_id, state, terrain, *, level_number=3, potion_colors='mac'):
    program, resources, palette, shapes = cavern_assets(level_number)
    terrain.caverns = state
    commands = program['rooms'][str(room_id)]
    for command, tile in cavern_flask_instances(program, room_id, terrain):
        index = next((position for position, other in enumerate(commands) if other is command), None)
        if index is None and (level_number, room_id) == (14, 2):
            # Room 3's drops draw before both CUST fronts (3:26c6).
            index = -1
        cover = later_front_cover(level_number, room_id, index) if index is not None else None
        value = tile.foreground
        kind, phase = (value >> 5) & 7, value & 31
        large = 2 <= kind < 5
        body = list(command)
        body[1] = 3002 if large else 3001
        sprite = cavern_command_sprite(body, resources, palette, shapes)
        position = (body[2], body[3] - sprite.height)
        sprite = covered_item(sprite, position, cover)
        frame.paste(sprite, position, sprite)
        # DrawFlask 3:46fc draws two monochrome layers, mirrored in the
        # second half of the cycle, with a quiet interval at phases 10-13/24-27.
        if not kind or phase in range(10, 14) or phase >= 24:
            continue
        ink = flask_ink(kind, potion_colors)
        mirrored = phase >= 14
        phase -= 14 if mirrored else 0
        x = body[2] - 4
        bottom = body[3] - (22 if large else 18)
        for shape, color in ((3003 + phase, ink), (3013 + phase, ink + 1)):
            bubble = cavern_command_sprite(['front', shape, x, bottom, color, 0, [], 1],
                                            resources, palette, shapes)
            if mirrored:
                bubble = ImageOps.mirror(bubble)
            bubble = covered_item(bubble, (x, bottom - bubble.height), cover)
            frame.paste(bubble, (x, bottom - bubble.height), bubble)
    return frame


def draw_sword_items(frame, room_id, state, terrain, *, level_number=6):
    # Sword items (tile 22, library 0, a front command) leave the scenery
    # once picked up.
    program, resources, palette, shapes = cavern_assets(level_number)
    terrain.caverns = state
    for index, command in enumerate(program['rooms'][str(room_id)]):
        if len(command) < 10 or command[7] != 0:
            continue
        tile = terrain.tile(room_id, command[8], command[9])
        if tile.room is None or tile.kind != 22:
            continue
        clipped = clipped_sprite(cavern_command_sprite(command, resources, palette, shapes), command)
        if clipped is not None:
            sprite, position = clipped
            sprite = covered_item(sprite, position, later_front_cover(level_number, room_id, index))
            frame.paste(sprite, position, sprite)
    return frame


def clipped_sprite(sprite, command):
    x, bottom = command[2:4]
    if len(command) >= 7:
        top, left, end_y, right = command[6]
        rect = (max(0, left - x), max(0, top - (bottom - sprite.height)),
                min(sprite.width, right - x), min(sprite.height, end_y - (bottom - sprite.height)))
        if rect[0] >= rect[2] or rect[1] >= rect[3]:
            return None
        x, bottom = x + rect[0], bottom - sprite.height + rect[3]
        sprite = sprite.crop(rect)
    return sprite, (x, bottom - sprite.height)


def clip_cell_masks(cell_masks, customized=False):
    """Each playfield cell hides a character only inside itself.

    A marked cell's redraw (RedrawCell 3:1f04-1f30 -> DrawForeImg 3:2598)
    is clipped to the cell by ComputeClipRect 5:0162 (row * 120 + 5,
    column * 51, 120 by 51), so a piece reaching 5-7 pixels into the next
    column never repaints over a character there. The border row -1 is
    the upper room's last row, which MarkTop 5:16f2 marks and RedrawTopFast
    3:1f4e repaints, back and front pieces, clipped to its 0-5 strip. A
    customized room has none (`dirty_cell_top`): its row 0 reaches the
    top instead. Cells outside the room's columns are kept.
    """
    clipped = {}
    for cell, (mask, (x, y)) in cell_masks.items():
        column, row = cell
        if row == -1 and customized:
            continue
        if 0 <= column < 10 and -1 <= row < 3:
            top = dirty_cell_top(row, customized)
            left, right, bottom = column * 51, (column + 1) * 51, (row + 1) * 120 + 5
            box = (max(0, left - x), max(0, top - y),
                   min(mask.width, right - x), min(mask.height, bottom - y))
            if box[0] >= box[2] or box[1] >= box[3]:
                continue
            part = mask.crop(box)
            inner = part.getbbox()
            if inner is None:
                continue
            mask = part.crop(inner)
            x, y = x + box[0] + inner[0], y + box[1] + inner[1]
        clipped[cell] = mask, (x, y)
    return clipped


def merge_positioned_mask(existing, source, position):
    box = source.getbbox()
    if box is None:
        return existing
    x, y = position[0] + box[0], position[1] + box[1]
    source = source.crop(box)
    if existing is None:
        return source, (x, y)

    previous, previous_position = existing
    left, top = min(x, previous_position[0]), min(y, previous_position[1])
    right = max(x + source.width, previous_position[0] + previous.width)
    bottom = max(y + source.height, previous_position[1] + previous.height)
    combined = Image.new('L', (right - left, bottom - top))
    combined.paste(previous, (previous_position[0] - left, previous_position[1] - top))
    added = Image.new('L', combined.size)
    added.paste(source, (x - left, y - top))
    return ImageChops.lighter(combined, added), (left, top)


def draw_cavern_torches(frame, room_id, state, *, level_number=3, occlusion=None):
    program, resources, palette, shapes = room_assets(level_number, room_id)
    for record in program.get('torches', {}).get(str(room_id), ()):
        tile = state.loose.tiles.get((record['room'], record['cell']))
        # MakeRubble (5:2dcc-2e08) turns a torch cell struck by a falling floor into
        # kind 32 and keeps its foreground: the native room still draws the torch there.
        if tile is not None and tile[0] not in (19, 32):
            continue
        value = state.foreground(record['room'], record['cell'], record['foreground'])
        index = record.get('first_shape', 3581) + (value & 15)
        if index not in shapes:
            shapes[index] = decode_shap(resources['SHAP'][index]['data'], palette)
        clipped = clipped_sprite(shapes[index], record['command'])
        if clipped is not None:
            sprite, position = clipped
            if occlusion is not None:
                visible = occlusion.get(tuple(record['command'][2:4]))
                if visible is None:
                    continue
                x, y = position
                sprite = sprite.copy()
                sprite.putalpha(ImageChops.multiply(sprite.getchannel('A'), visible.crop(
                    (x, y, x + sprite.width, y + sprite.height))))
            frame.paste(sprite, position, sprite)
    return frame


def recessed_lava_surface(palette):
    """Port-authored shallow cavity, indexed into the imported cavern palette."""
    artwork = json.loads(Path(__file__).with_name('lava_recess.json').read_text(encoding='ascii'))
    sprite = Image.new('RGBA', tuple(artwork['size']))
    for y, (left, row) in enumerate(artwork['rows']):
        for offset in range(0, len(row), 2):
            index = row[offset:offset + 2]
            if index != '--':
                sprite.putpixel((left + offset // 2, y), palette[int(index, 16)])
    return sprite


def lava_planes(surface):
    """([y, x] liquid lava, [y, x] crust, [y, x] alpha) of an RGBA recessed lava surface."""
    pixels = numpy.asarray(surface.convert('RGBA'))
    red, green, blue, alpha = (pixels[..., channel] for channel in range(4))
    liquid = (alpha != 0) & (red == 255) & (blue == 0)
    crust = (red == 127) & (green == 0) & (blue == 0) & (alpha == 255)
    return liquid, crust, alpha != 0


def column_span(present):
    """([x] first y, [x] last y, [x] any) of each column's present pixels."""
    height = present.shape[0]
    return present.argmax(axis=0), height - 1 - present[::-1].argmax(axis=0), present.any(axis=0)


def mask_image(mask):
    return Image.fromarray(numpy.where(mask, 255, 0).astype(numpy.uint8), 'L')


def recessed_lava_foreground_mask(surface):
    """Protect inset rock, near-side floor and crust embedded in the liquid."""
    liquid, crust, _ = lava_planes(surface)
    molten = liquid | crust
    rows = numpy.arange(surface.height)[:, None]
    first_molten, _, any_molten = column_span(molten)
    first_liquid, last_liquid, any_liquid = column_span(liquid)
    # The rear crust stays behind rising bubbles; only crust with liquid both
    # above and below belongs to an inset contour.
    inset_crust = crust & any_liquid & (first_liquid < rows) & (rows < last_liquid)
    return mask_image(any_molten & (rows > first_molten) & (~molten | inset_crust))


def recessed_lava_liquid_mask(surface):
    return mask_image(lava_planes(surface)[0])


def recessed_lava_inset_mask(surface):
    """Keep embedded stone/crust in front of even the raised particles."""
    liquid, _, opaque = lava_planes(surface)
    rows = numpy.arange(surface.height)[:, None]
    first, last, any_liquid = column_span(liquid)
    return mask_image(any_liquid & (rows > first) & (rows < last) & opaque & ~liquid)


# Upper seed bands identify raised bodies in the native SHAPs. Follow their
# four-connected pixels, leaving the separate contact waves on the surface.
# These seeds are port presentation metadata, not Macintosh logic.
LAVA_AIR_ROWS = {3619: 4, 3620: 3, 3621: 3, 3625: 8, 3626: 5,
                 3632: 9, 3633: 7, 3634: 6, 3635: 5,
                 3639: 3, 3640: 2, 3641: 2, 3642: 2}


def split_lava_bubble(sprite, shape):
    surface, airborne = sprite.copy(), Image.new('RGBA', sprite.size)
    rows = min(sprite.height, LAVA_AIR_ROWS.get(shape, 0))
    pending = [(x, y) for y in range(rows) for x in range(sprite.width)
               if sprite.getpixel((x, y))[3]]
    visited = set()
    while pending:
        x, y = pending.pop()
        if not (0 <= x < sprite.width and 0 <= y < sprite.height) or (x, y) in visited:
            continue
        visited.add((x, y))
        pixel = sprite.getpixel((x, y))
        if not pixel[3]:
            continue
        airborne.putpixel((x, y), pixel)
        surface.putpixel((x, y), (0, 0, 0, 0))
        pending.extend(((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)))
    return surface, airborne


def draw_cavern_lava(frame, room_id, state, *, level_number=3):
    program, resources, palette, shapes = room_assets(level_number, room_id)
    for record in program.get('lava', {}).get('rooms', {}).get(str(room_id), ()):
        pool = state.lava.pools.get((record['room'], record['cell']))
        if pool is None:
            continue
        foreground = inset_foreground = None
        airborne = []
        if pool.enhanced:
            if ('recessed', 3614) not in shapes:
                shapes['recessed', 3614] = recessed_lava_surface(palette)
            base = shapes['recessed', 3614]
            if ('recessed-liquid', 3614) not in shapes:
                shapes['recessed-liquid', 3614] = recessed_lava_liquid_mask(base)
            liquid = shapes['recessed-liquid', 3614]
            base_dx, base_dy = pool.tables['piece_offsets']
            liquid_x, liquid_y = record['x'] + base_dx, record['bottom'] + base_dy - base.height
        for shape, dx, dy, mirrored in pool.drawings():
            key = ('recessed', shape) if pool.enhanced and shape == 3614 else shape
            if key not in shapes:
                shapes[key] = (recessed_lava_surface(palette) if key != shape else
                               decode_shap(resources['SHAP'][shape]['data'], palette))
            sprite = shapes[key]
            if mirrored:
                sprite = ImageOps.mirror(sprite)
            position = record['x'] + dx, record['bottom'] + dy - sprite.height
            if pool.enhanced and 3616 <= shape <= 3645:
                effect_key = ('recessed-effect', shape)
                if effect_key not in shapes:
                    shapes[effect_key] = split_lava_bubble(sprite, shape)
                surface, raised = shapes[effect_key]
                x, y = position[0] - liquid_x, position[1] - liquid_y
                clip = liquid.crop((x, y, x + sprite.width, y + sprite.height))
                sprite = surface.copy()
                sprite.putalpha(ImageChops.multiply(surface.getchannel('A'), clip))
                if raised.getbbox() is not None:
                    airborne.append((raised, position))
            frame.paste(sprite, position, sprite)
            if key != shape:
                mask_key = ('recessed-front', shape)
                if mask_key not in shapes:
                    shapes[mask_key] = recessed_lava_foreground_mask(sprite)
                inset_key = ('recessed-inset', shape)
                if inset_key not in shapes:
                    shapes[inset_key] = recessed_lava_inset_mask(sprite)
                x, y = position
                snapshot = frame.crop((x, y, x + sprite.width, y + sprite.height))
                foreground = (snapshot, position, shapes[mask_key])
                inset_foreground = (snapshot, position, shapes[inset_key])
        if foreground is not None:
            # Restore solid contours, never the liquid or rear rim.
            frame.paste(*foreground)
        for sprite, position in airborne:
            frame.paste(sprite, position, sprite)
        if inset_foreground is not None and airborne:
            # Raised drops may cross the rear rim, never the near-side rock.
            frame.paste(*foreground)
            frame.paste(*inset_foreground)
    return frame


def cavern_scene_signature(program, room_id, state):
    metadata = program.get('loose_floors', {})
    cells = metadata.get('rooms', {}).get(str(room_id), {}).get('cells', ())
    indices = []
    for room, cell in cells:
        choices = metadata['cells'][f'{room}:{cell}']
        kind, foreground = state.loose.tiles.get((room, cell), choices[0])
        if choices[0][0] == 11:
            shifts = metadata['shifts']
            second = None
            if isinstance(shifts[0], list):
                # Ruins: one shake table per column parity (7:2bd6), each with
                # two images: phase 1's, and the other one, exported last
                # (older exports have only phase 1's).
                shifts = shifts[cell % 10 & 1]
                if choices[-1][0] == 11 and len(choices) > 3:
                    second = len(choices) - 1
            shift = shifts[foreground & 15]
            # A struck cell (one more choice, 3) keeps the floor below it.
            struck = len(choices) == (5 if second is not None else 4)
            if kind != 11:
                index = 3 if struck and (room, cell) not in state.loose.cleared else 2
            elif second is not None and shift in (1, 2) and shift != shifts[1]:
                index = second
            else:
                index = int(bool(shift))
        elif choices[0][0] in (12, 13):
            # MakeRubble's saved trap foreground also contains the live
            # AnimScythe phase/blood flags. Only bit0x20 selects the static
            # debris drawing; cavern_scythe_signature owns the moving blade.
            index = int(bool(foreground & 0x20))
        elif choices[0][0] in (10, 22) and kind == 1:
            # A taken pickup leaves its ordinary floor. A falling slab may
            # then clear that floor's decoration into loose.tiles. The base
            # item slot has the same floor drawing; items animate separately.
            index = 0
        else:
            index = next(i for i, value in enumerate(choices) if value[0] == kind and
                         (choices[0][0] != choices[1][0]
                          or value[1] & 0xf0ff == foreground & 0xf0ff))
        indices.append(str(index))
    return ''.join(indices)


def mob_front_cover(art, mob):
    """The front scenery the original repaints over a falling slab: its MOB
    rectangle (ComputeMobRect 5:32f6) marks the cells it covers (ATMLoose
    5:3128-32e8 -> MarkMobRedraw 5:33fa -> MarkFRedraw 5:1990), and each
    marked cell's front redraw is clipped to the cell and that rectangle
    (the per-cell clip store 5:48e8). So a piece reaching in from a cell the
    slab does not cover, or past the rectangle, stays behind it. Without
    per-cell masks (older exports) the whole foreground covers it."""
    if getattr(art, 'actor_cell_occlusion', None) is None:
        return art.foreground.getchannel('A')
    cover = Image.new('L', art.foreground.size)
    clip = Image.new('L', art.foreground.size)
    clip.paste(255, mob)
    for cell in native_buffer_cells(mob):
        positioned = art.actor_cell_occlusion.get(cell)
        if positioned is not None:
            mask, (x, y) = positioned
            rect = (x, y, x + mask.width, y + mask.height)
            cover.paste(ImageChops.lighter(cover.crop(rect), mask), (x, y))
    return ImageChops.multiply(cover, clip)


def draw_cavern_falling(frame, room_id, state, level, art, *, level_number=3, drawn=None):
    """The falling slabs (MOBs) of this room and the ones above and below.

    ``drawn``, when a list, receives each slab's (MOB type, X, Y, rectangle
    of its pieces) in this room's coordinates, for its place in DrawObjs'
    order among the characters (pop2.object_order).
    """
    from pop2.terrain import LevelMap

    _program, resources, palette, shapes = room_assets(level_number, room_id)
    terrain = LevelMap(level)
    redraw = []
    for block in state.loose.falling:
        if block.room == room_id:
            y = block.y
        elif block.room == terrain.neighbor(room_id, 'up') and block.room is not None:
            y = block.y - 364
        elif block.room == terrain.neighbor(room_id, 'down') and block.room is not None:
            y = block.y + 364
        else:
            continue
        # DrawObjLoose 3:412c-41aa: the caverns' DrawObjCaveLoose (8:2bb4)
        # draws the upper lip and stone body; the ruins draw pieces 14 and 18,
        # the temple pieces 28 and 29 (3:4168), at the slab's own bottom.
        pieces = (((3514, y), (3518, y)) if level_number in RUINS_LEVELS
                  else ((3528, y), (3529, y)) if level_number in TEMPLE_LEVELS
                  else ((3557, y - 18), (3604, y)))
        width, height = block.size
        front = mob_front_cover(art, (block.x, y - height, block.x + width, y + 1))
        area = None
        for index, bottom in pieces:
            sprite = cavern_command_sprite(['back', index, block.x, bottom, 16],
                                            resources, palette, shapes)
            # DrawForeImg is independent of DrawFloorBuf. A statue/pillar
            # can have no floor record, but still occludes the moving slab.
            # Mask the slab to preserve live lighting on the foreground.
            # AddImgObj3:0302-030c stores top = bottom - height + 1.
            # Unlike static room commands, a MOB's bottom is inclusive.
            rect = (block.x, bottom - sprite.height + 1, block.x + sprite.width, bottom + 1)
            area = rect if area is None else (min(area[0], rect[0]), min(area[1], rect[1]),
                                              max(area[2], rect[2]), max(area[3], rect[3]))
            cover = front.crop(rect)
            sprite = sprite.copy()
            sprite.putalpha(ImageChops.multiply(sprite.getchannel('A'), ImageChops.invert(cover)))
            frame.paste(sprite, rect[:2], sprite)
            # The host paints complete SHAPs. Include any raster pixels
            # beyond the logical MOB box in the neighbouring-floor repaint.
            width = max(width, sprite.width)
            height = max(height, y - bottom + sprite.height)
        redraw.append((block.x, y, (width, height)))
        if drawn is not None and area is not None:
            drawn.append((getattr(block, 'mob_type', 0), block.x, y, area))
    for x, y, size in redraw:
        art.draw_falling_foreground(frame, x, y, size)
    return frame


def draw_cavern_spikes(frame, room_id, state, terrain, front=False, *, level_number=3):
    _program, resources, palette, shapes = room_assets(level_number, room_id)
    for command in state.spikes.drawing_commands(terrain, room_id, front, temple=level_number >= 10):
        sprite = cavern_command_sprite(command, resources, palette, shapes)
        frame.paste(sprite, (command[2], command[3] - sprite.height + 1), sprite)
    return frame


def draw_cavern_darts(frame, room_id, state, *, level_number=3):
    _program, resources, palette, shapes = room_assets(level_number, room_id)
    for dart in state.plates.darts.projectiles:
        # 8:2e1a emits a type-2 object only in the current room and while
        # flying. DrawObj passes one-based shape 94. AddMid stores slot 93,
        # but SHPL:3500 starts at 3501, so the resource is SHAP:3594.
        if dart.room != room_id or dart.dy in (-3, -1):
            continue
        sprite = cavern_command_sprite(['back', 3594, dart.x, dart.y, 16],
                                        resources, palette, shapes)
        frame.paste(sprite, (dart.x, dart.y - sprite.height + 1), sprite)
    return frame


def draw_bridge_planks(frame, room_id, state, *, level_number=3):
    from pop2.bridge import BRIDGE_LEVEL, BRIDGE_ROOM

    # ATMBrgFloor 8:0a5a-0a6e draws plank mobs only in level five's room 10.
    if level_number != BRIDGE_LEVEL or room_id != BRIDGE_ROOM:
        return frame
    _program, resources, palette, shapes = cavern_assets(level_number)
    for record, x, bottom in state.bridge.plank_drawings():
        # Room 10's CUST records 3-9 hold SHAP 4226-4232 (base 4225 + record - 2).
        sprite = cavern_command_sprite(['back', 4223 + record, x, bottom, 16], resources, palette, shapes)
        frame.paste(sprite, (x, bottom - sprite.height), sprite)
    return frame


@lru_cache(maxsize=1)
@lru_cache(maxsize=1)
def carpet_base_palette():
    # CheckCarpetImg 8:0d30 loads CTBL 25303 over entries 32-46. Entries
    # 16-31 hold the cavern Prince palette (Kid CTBL 25003) one bank up, as
    # an emulator capture of the unused carpet confirms pixel for pixel.
    palette = {index + 15: color for index, color in
               decode_ctbl(load_resource_file('Kid.rsrc')['CTBL'][25003]['data']).items()}
    palette.update(decode_ctbl(load_resource_file('Caverns.rsrc')['CTBL'][25303]['data']))
    return palette


def blood_component(start, target, step):
    # ComputeBloodRGB 8:0df6: start + (target - start) / 8 * step, with the
    # signed division truncating towards zero, on 16-bit colour words.
    difference = target - start
    eighth = abs(difference) // 8 * (1 if difference >= 0 else -1)
    return start + eighth * step


def carpet_palette(blood=0):
    palette = carpet_base_palette()
    if blood:
        # DrawObjCarpet 8:10ba-11a2: from the fifth drawing after a crash,
        # entries 46 and 45 fade towards dark red (0x7272 / 0x4bc2, no green
        # or blue) for seven frames, from their colours at the first step.
        palette = dict(palette)
        for index, red in ((46, 0x7272), (45, 0x4bc2)):
            r, g, b, a = palette[index]
            palette[index] = (blood_component(r * 257, red, blood) >> 8,
                              blood_component(g * 257, 0, blood) >> 8,
                              blood_component(b * 257, 0, blood) >> 8, a)
    return palette


def carpet_sprite(shape, resources, shapes, blood=0):
    key = ('carpet', shape, blood)
    if key not in shapes:
        shapes[key] = decode_shap(resources['SHAP'][shape]['data'], carpet_palette(blood))
    return shapes[key]


def draw_carpet(frame, room_id, state, prince=None, *, level_number=3):
    """DrawCarpet 8:0e48 (unused carpet) or SetupCarpet 8:12b6 (ridden).

    `prince` is (x, y, facing, action) for the Prince in this room.
    """
    from pop2.carpet import RIDE_FRAME, STATIC_BOTTOM, STATIC_SHAPE, STATIC_X, carpet_room

    if not carpet_room(level_number, room_id):
        return frame
    _program, resources, _palette, shapes = cavern_assets(level_number)
    carpet = state.carpet
    if not carpet.counter:
        sprite = carpet_sprite(STATIC_SHAPE, resources, shapes)
        frame.paste(sprite, (STATIC_X, STATIC_BOTTOM - sprite.height), sprite)
    elif prince is not None and prince[3] == RIDE_FRAME:
        shape, x, bottom = carpet.drawing(prince[0], prince[1], prince[2])
        sprite = carpet_sprite(shape, resources, shapes, carpet.blood_step())
        frame.paste(sprite, (x, bottom - sprite.height), sprite)
    return frame


# Level nine's native room 2 (port room 1): the rearing horse. DoCleanCut
# (2:608e) sets a5-0x4832 while the room is drawn; the back plane then adds
# Prince SHAP 25360 (3:23e4-2418, GetHorsePtInPlane 3:4584-459a, DrawHorse
# 3:4608) at the point a5-0x4af6, mirrored in level nine (3:46a0-46b6) and
# masked, in Prince CTBL 25360 at entry 1 (3:1004-1022).
HORSE_ROOM = (9, 1)
HORSE_TOP_LEFT = (252, 40)
# GetHorsePtInPlane 3:45a0-45e8 gives the two arrival statues in plane 1.
ARRIVAL_HORSE_POSITIONS = {(10, 21): (74, 198), (14, 0): (141, 78)}


@lru_cache(maxsize=3)
def horse_sprite(level_number=9):
    resources = load_resource_file('Prince.rsrc')
    # Room palette selection in CODE 3 loads 25360, 25361 and 25363 at entry 1.
    palette_id = {9: 25360, 10: 25361, 14: 25363}[level_number]
    palette = decode_ctbl(resources['CTBL'][palette_id]['data'])
    sprite = decode_shap(resources['SHAP'][25360]['data'], palette)
    return ImageOps.mirror(sprite) if level_number == 9 else sprite


def cavern_command_sprite(command, resources, palette, shapes):
    library = command[7] if len(command) >= 8 else 4
    index, flags = command[1], command[4]
    key = (library, index, flags) if library in (1, 5) or flags == 0 else index
    if key not in shapes:
        if library == 1:
            source, colors = flask_assets()
            if flags in _DOS_REDS:
                colors = _DOS_REDS
            shapes[key] = flask_shape(source['SHAP'][index]['data'], colors, flags)
        elif library == 4:
            shapes[key] = decode_shap(resources['SHAP'][index]['data'], palette)
            if flags == 0:
                # Native transfer mode 0 copies zero/black too; mode 16 masks it.
                shapes[key].putalpha(255)
        elif library == 5:
            # A CUST image from Kid.rsrc: level 13's flame (room 4, SHAP
            # 4077-4091). Its local inks 1-15 take Kid CTBL 4077, which the
            # file numbers 224-239 (hypothesis: by colour, as CopyBits does).
            kid = load_resource_file('Kid.rsrc')
            flame = decode_ctbl(kid['CTBL'][4077]['data'])
            colors = {ink: flame[entry] for ink, entry in enumerate(sorted(flame), 1)}
            shapes[key] = decode_shap(kid['SHAP'][index]['data'], colors)
            if flags == 0:
                shapes[key].putalpha(255)
        elif library == 0:
            # A sword item (tile 22): the sword set (SHPL 1000), drawn with
            # the ruins' sword colours (Prince CTBL 1004 at entry 239).
            source = load_resource_file('Prince.rsrc')
            colors = {239 + entry: color for entry, color in
                      decode_ctbl(source['CTBL'][1004]['data']).items()}
            shapes[key] = decode_shap(source['SHAP'][index]['data'], colors)
        else:
            raise ValueError(f'Unsupported cavern shape library {library}')
    return shapes[key]


def pressure_draw_phase(kind, foreground, *, temple=False):
    if kind == 4:
        # DrawTempGateMovable 10:09d8â€“09f0 halves the foreground byte.
        # The cavern and ruins drawers retain their two-pixel increments.
        return min(foreground & 255, 184) // (2 if temple else 4)
    if kind == 17:
        return min(foreground & 255, 79)
    if kind in (27, 33):
        return foreground & 7
    return int(bool(foreground & 0x2000))


def cavern_pressure_signature(program, room_id, state):
    records = program.get('pressure_plates', {}).get('rooms', {}).get(str(room_id), ())
    temple = program.get('level') in TEMPLE_LEVELS
    phases = []
    for record in records:
        value = state.plates.foreground.get((record['room'], record['cell']), record['foreground'])
        if record['kind'] == 4:
            presentation = state.crush.gate_phase((record['room'], record['cell']))
            if presentation is not None:
                value = (value & 0xff00) | presentation
        phases.append(pressure_draw_phase(record['kind'], value, temple=temple))
    return tuple(phases)


def cavern_gates_up(program, room_id, phases):
    """A room's pressure phases with each of its gates at the top."""
    records = program.get('pressure_plates', {}).get('rooms', {}).get(str(room_id), ())
    raised = pressure_draw_phase(4, 184, temple=program.get('level') in TEMPLE_LEVELS)
    return tuple(raised if record['kind'] == 4 else phase for record, phase in zip(records, phases))


# Row clip of a moving door's SHAP relative to its row's top: the export
# shows the ruins gate (3542) clipped 19 pixels above it and their exit
# (3547) 10 above, against the caverns' 31 and 1 below. The temple gate
# also uses row*120-19 (DrawTempGateMovable10:09ac-09b8) and its exit
# (3583) row*120-10 (DrawTempExitMovable 10:06c6-06d2).
DOOR_CLIP_TOP = {3562: -31, 3563: -31, 3566: 1, 3542: -19, 3547: -10, 3576: -19, 3583: -10}
# The temple exit stops 77 pixels up (10:06f6-0708, min(phase, 0x4d)).
EXIT_TRAVEL = {3583: 77}


def temple_plate_repaint(live, entry):
    # RedrawPlate 5:0f38 uses DATA (95,0,126,91). The plate's own cell
    # repaints the new position. In the next cell, the part of SHAP 3541
    # above that rectangle still comes from the clean room draw.
    top, left, bottom, right = live[6]
    entry_top, entry_left, entry_bottom, entry_right = entry[6]
    next_column = (live[2] // 51 + 1) * 51
    dirty_top = live[5] * 120 + 95
    if next_column >= right or min(top, entry_top) >= dirty_top:
        return [live]

    pieces = []
    if top < dirty_top and left < next_column:
        pieces.append([*live[:6], [top, left, min(bottom, dirty_top), next_column], *live[7:]])
    if entry_top < dirty_top and max(entry_left, next_column) < entry_right:
        pieces.append([*entry[:6], [entry_top, max(entry_left, next_column),
                                   min(entry_bottom, dirty_top), entry_right], *entry[7:]])
    if max(top, dirty_top) < bottom:
        pieces.append([*live[:6], [max(top, dirty_top), left, bottom, right], *live[7:]])
    return pieces


def pressure_drawing_commands(commands, records, phases, resources, *, plate_entry_phases=()):
    overrides = {tuple(key): (record, phase) for record, phase in zip(records, phases)
                 for key in record['commands']}
    # Ruins and Temple plates store the toggled commands for each changed slot.
    toggled = {tuple(key): command for record in records
               for key, command in zip(record['commands'], record.get('toggled', ()))}
    plate_entry = {tuple(key): phase for record, phase in zip(records, plate_entry_phases)
                   if record['kind'] == 5 for key in record['commands']}
    # DrawHalf/DrawFloorBuf repeat back-layer gates in the front pass too.
    # Their pressure binding comes from the room's back pass, but the repaint
    # must use the same live height rather than the imported initial position.
    # DrawHalf also reuses the plate's drawing slot.
    for key, item in tuple(overrides.items()):
        if item[0]['kind'] in (4, 5, 6, 34):
            overrides[('front', *key[1:])] = item
    result = []
    for source in commands:
        key = (source[0], 3554 if source[1] == 3555 else source[1], *source[7:10])
        if 3591 <= source[1] <= 3593:
            key = (source[0], 3591, *source[7:10])
        if source[1] in (4052, 4053, 4064):
            key = (source[0], 4051, *source[7:10])
        # A slot drawing one SHAP twice keys each command by its X and tile
        # row too (tools/extract_pressure_plates.keyed_commands).
        if key + (source[2], source[5]) in overrides:
            key = key + (source[2], source[5])
        item = overrides.get(key)
        if item is None:
            result.append(source)
            continue
        record, phase = item
        command = list(source)
        if 'toggled' in record:
            initial = int(bool(record['foreground'] & 0x2000))
            if phase != initial:
                stored = toggled.get(key) or toggled[('back', *key[1:])]
                command = [source[0], *stored[1:]]
            if key in plate_entry and phase != plate_entry[key]:
                if source[0] == 'back' and source[1] == 3541:
                    entry = source if plate_entry[key] == initial else toggled[key]
                    result.extend(temple_plate_repaint(command, entry))
                    continue
                if source[0] == 'front' and source[1] == 3543:
                    # The next row redraws its own foreground at Y245. The
                    # translated lip still belongs to the plate's cell.
                    top, left, bottom, right = command[6]
                    bottom = min(bottom, (command[5] + 1) * 120 + 5)
                    if top >= bottom:
                        continue
                    command[6] = [top, left, bottom, right]
            result.append(command)
            continue
        if record['kind'] == 27:
            # DrawCaveBars 8:15c0 draws CUST record (phase + 1); a native redraw
            # of each phase only changes this SHAP.
            command[1] = (4051, 4052, 4053, 4064)[min(phase, 3)]
        elif record['kind'] == 33:
            # DrawCaveDart's DATA table at A5-2f3e. All three mouth
            # shapes share the PIEC anchor, but have different dimensions.
            command[1] = (3591, 3593, 3592, 3591, 3591, 3591, 3591)[phase]
            width, height = struct.unpack_from('>hH', resources['SHAP'][command[1]]['data'], 4)
            command[6] = [max(0, command[3] - height), max(0, command[2]),
                          min(365, command[3]), min(510, command[2] + width)]
        elif record['kind'] in (4, 17):
            # Keep the native row clip and the SHAP's bottom alignment.
            exit_door = record['kind'] == 17
            temple_gate = command[1] == 3576
            initial = pressure_draw_phase(record['kind'], record['foreground'], temple=temple_gate)
            travel = EXIT_TRAVEL.get(command[1])
            if exit_door and travel is not None:
                command[3] -= min(phase, travel) - min(initial, travel)
            else:
                command[3] -= (1 if exit_door or temple_gate else 2) * (phase - initial)
            height = struct.unpack_from('>H', resources['SHAP'][command[1]]['data'], 6)[0]
            clip = list(command[6])
            row_top = max(0, command[5] * 120 + DOOR_CLIP_TOP.get(command[1], 1 if exit_door else -31))
            clip[0] = max(row_top, command[3] - height)
            if temple_gate and command[0] == 'front' and source[6][0] > max(row_top, source[3] - height):
                # DrawFloorBuf and DrawHalf can impose a tighter dirty clip.
                clip[0] = max(clip[0], source[6][0])
            clip[2] = min(365, command[3])
            if command[1] == 3562 and phase != initial:
                # GetCells/ComputeClipRect repaints this cell from row*120+5.
                # Keep its clean-cut cap fixed instead of lifting the stone
                # over the upper floor/pillar foot when rebuilding the room.
                boundary = source[9] * 120 + 5
                cap = list(source)
                cap[6] = [*source[6][:2], min(source[6][2], boundary), source[6][3]]
                if cap[6][0] < cap[6][2]:
                    result.append(cap)
                clip[0] = max(clip[0], boundary)
            if clip[0] >= clip[2]:
                continue
            command[6] = clip
        else:
            command[1] = 3554 + phase
        result.append(command)
    return result


def delta_commands(base, items):
    """Rebuild a command list stored as base slices ([start, stop]) and commands."""
    result = []
    for item in items:
        if isinstance(item[0], int):
            result.extend(base[item[0]:item[1]])
        else:
            result.append(item)
    return result


def loose_variant(program, room_id, loose_key, scythe_states=(), plank_states=(), redrawn=frozenset()):
    """A loose-floor variant, expanding the ruins' delta-encoded form."""
    metadata = program.get('loose_floors', {})
    if metadata.get('schema') == 2:
        return slot_variant(metadata, metadata.get('rooms', {}).get(str(room_id)), loose_key,
                            scythe_states, plank_states, redrawn)
    room = program.get('loose_floors', {}).get('rooms', {}).get(str(room_id), {})
    variant = room.get('variants', {}).get(loose_key)
    if variant is None or not room.get('delta'):
        return variant
    entry = program.get('entry_exit')
    climb = program.get('climb_redraw', {}).get(str(room_id), {})
    decoded = {'commands': delta_commands(program['rooms'][str(room_id)], variant['commands']),
               'floor_redraw': delta_commands(program['floor_redraw'][str(room_id)],
                                              variant['floor_redraw']),
               'climb_redraw': {action: delta_commands(climb.get(action, []), items)
                                for action, items in variant['climb_redraw'].items()}}
    if 'entry_frames' in variant:
        decoded['entry_frames'] = [delta_commands(frame['commands'], items)
                                   for frame, items in zip(entry['frames'], variant['entry_frames'])]
    return decoded


def cavern_scythe_signature(program, room_id, state):
    """For each scythe drawn in the room, the exported patch of its state.

    With per-slot drawing (loose-floor schema 2) the scythes are slot units:
    ('slots', state indices) instead of patch indices.
    """
    slots = program.get('loose_floors', {})
    room = slots.get('rooms', {}).get(str(room_id)) if slots.get('schema') == 2 else None
    if room is not None and 'scythes' in room:
        from pop2.scythes import SCYTHE_STATES

        # MakeRubble marks a struck scythe with bit0x20. It is not
        # an animation/blood phase; the exported blade states omit that bit.
        return ('slots', tuple(SCYTHE_STATES.index(state.scythes.foreground.get(tuple(key), 0) & 0xdf)
                               for key in room['scythes']))
    if slots.get('scythe_units'):
        return ()  # No scythe is drawn in this room.
    metadata = program.get('scythes', {})
    signature = []
    for entry in metadata.get('rooms', {}).get(str(room_id), ()):
        key = tuple(metadata['scythes'][entry['scythe']][:2])
        patch = entry['states'].get(str(state.scythes.foreground.get(key, 0) & 0xdf))
        signature.append(-1 if patch is None else patch)
    return tuple(signature)


def with_scythe(commands, patch):
    """Apply an exported scythe patch: drop its commands, insert after anchors."""
    result = list(commands)
    for command in patch['remove']:
        if command in result:
            result.remove(command)
    for anchor, inserted in patch['insert']:
        if anchor is None:
            index = 0
        elif anchor in result:
            index = result.index(anchor) + 1
        else:
            index = len(result)
        result[index:index] = inserted
    return result


def with_plank_wobble(commands, wobble, resources):
    # OffsetBrgFloorY 8:0772-07b6 draws a wobbling plank with CUST record
    # 3 + nibble: SHAP 4227/4228, its bottom one/two pixels lower.
    wobble = dict(wobble)
    result = []
    for command in commands:
        nibble = (wobble.get(command[8]) if command[1] == 4226 and len(command) >= 10
                  and command[9] == 1 else None)
        if nibble:
            command = list(command)
            command[1] += nibble
            command[3] += nibble
            width, height = struct.unpack_from('>hH', resources['SHAP'][command[1]]['data'], 4)
            command[6] = [command[3] - height, command[2], command[3], command[2] + width]
        result.append(command)
    return result


def loose_keys(program, room_id):
    """Every loose-floor signature a room can take (crevice runs move together)."""
    from itertools import product

    metadata = program.get('loose_floors', {})
    room = metadata.get('rooms', {}).get(str(room_id))
    if room is None:
        return ()
    if metadata.get('schema') != 2:
        return tuple(room.get('variants', {}))
    keys = []
    for states in product(*(range(count) for count in room['counts'][:len(room['units'])])):
        digits = ['0'] * len(room['cells'])
        for group, state in zip(room['units'], states):
            for index in group:
                digits[index] = str(state)
        keys.append(''.join(digits))
    return tuple(key for key in keys if set(key) != {'0'})


def slot_variant(metadata, room, loose_key, scythe_states=(), plank_states=(), redrawn=frozenset()):
    """A room's lists for loose-cell and scythe states, composed from slots.

    `scythe_states` are indices into SCYTHE_STATES, one per room['scythes'].
    `redrawn` holds crevice cells revealed while the room was displayed: the
    original repaints only their cells over the screen (RedrawCell 3:1d3a in
    per-cell mode), so those runs keep the covered drawing plus that redraw
    until the room is entered again. Returns None at rest, like the
    whole-room variants it replaces.
    """
    from pop2.slot_drawing import clip_climbing, compose_list

    if room is None:
        return None
    loose = [int(loose_key[group[0]]) for group in room['units']] if loose_key else [0] * len(room['units'])
    scythes = list(scythe_states) or [0] * len(room.get('scythes', ()))
    planks = list(plank_states) or [0] * len(room.get('planks', ()))
    incremental = [unit for unit in room.get('crevices', ())
                   if str(unit) in room.get('redraws', {}) and loose[unit]
                   and any(tuple(room['cells'][index]) in redrawn for index in room['units'][unit])]
    if not any(loose) and not any(scythes) and not any(planks):
        return None
    loose = loose + scythes + planks
    lists = room['lists']

    def climbing(states):
        climb = metadata['climb']
        if climb['source'] is None:
            return {action: compose_list(lists[f'climb:{action}'], states) for action in climb['rects']}
        source = compose_list(lists['climb_source'], states)
        return {action: (compose_list(lists['climb_141'], states) if action == '141'
                         else clip_climbing(source, rect)) for action, rect in climb['rects'].items()}

    states = loose + [0] if room['door'] else loose
    covered = [0 if unit in incremental else state for unit, state in enumerate(states)]
    commands = compose_list(lists['commands'], covered)
    redraw_start = len(commands)
    for unit in incremental:
        commands = commands + room['redraws'][str(unit)]
    variant = {'commands': commands, 'redraw_start': redraw_start,
               'floor_redraw': compose_list(lists['floor_redraw'], states),
               'climb_redraw': climbing(states)}
    if room['door']:
        variant['entry_frames'] = [compose_list(lists['commands'], loose + [frame])
                                   for frame in range(room['counts'][-1])]
    return variant


def without_fallen_planks(commands, fallen):
    # Native room-10 redraws with the emptied bridge cells (8:0c3e-0c54) only
    # omit those cells' CUST plank (SHAP 4226), in every collapse stage.
    return [command for command in commands
            if not (command[1] == 4226 and len(command) >= 10
                    and command[9] == 1 and command[8] in fallen)]


def ruins_closing_stairs(commands, cell, resources):
    # DrawRuinExitMovable 7:265a–2690 draws the dark stair image while the
    # closing trob is active. The entry export supplies only the door word,
    # so insert the missing back command ahead of the moving leaf.
    row, column = divmod(cell, 10)
    shape, dx, dy = struct.unpack_from('>3h', resources['PIEC'][3500]['data'], 0x156)
    shape += 3500
    width, height = struct.unpack_from('>2H', resources['SHAP'][shape]['data'], 4)
    x, bottom = column * 51 + dx, (row + 1) * 120 + 5 + dy
    for index, leaf in enumerate(commands):
        if leaf[:2] == ['back', 3547] and leaf[7:10] == [4, column, row]:
            stairs = ['back', shape, x, bottom, leaf[4], row,
                      [bottom - height, x, bottom, x + width], 4, column, row]
            return [*commands[:index], stairs, *commands[index:]]
    return commands


def cavern_room(room_id=0, entry_frame=0, animated=False, loose_key='', pressure_key=(), retouched=False,
                *, level_number=3, bridge_fallen=frozenset(), scythe_patch=(), bridge_wobble=frozenset(),
                alternate_entry=False, redrawn=frozenset(), plate_entry_phases=()):
    program, resources, palette, shapes = room_assets(level_number, room_id)

    def scenery_sprite(command):
        sprite = cavern_command_sprite(command, resources, palette, shapes)
        if retouched:
            sprite = retouched_door_sprite(level_number, room_id, command, sprite)
        return retouched_sprite(room_id, command, sprite, level_number=level_number) if retouched else sprite

    if (program.get('version') in (2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17)
            and program.get('level') == level_number):
        commands = program['rooms'][str(room_id)]
        if level_number == 14 and room_id in (8, 9):
            # Native rooms 9 and 10 have no CUST background of their own.
            # The Macintosh screenshots show the retained views of rooms 3
            # and 8, respectively; room 10 adds its own foreground item.
            source_room = 2 if room_id == 8 else 7
            commands = [*program['rooms'][str(source_room)], *commands]
    elif (program.get('version'), program.get('level'), program.get('room')) == (1, level_number, room_id):
        commands = program['commands']
    else:
        raise ValueError('Unsupported cavern drawing export')
    entry = program.get('entry_exit')
    scythe_states = scythe_patch[1] if scythe_patch[:1] == ('slots',) else ()
    if scythe_states:
        scythe_patch = ()
    slot_room = (program.get('loose_floors', {}).get('rooms', {}).get(str(room_id), {})
                 if program.get('loose_floors', {}).get('plank_units') else {})
    plank_states = ()
    if slot_room.get('planks'):
        # Bridge planks are slot units: fallen (3) or wobbling (1/2).
        wobble = dict(bridge_wobble)
        plank_states = tuple(3 if cell % 10 in bridge_fallen else wobble.get(cell % 10, 0)
                             for _room, cell in slot_room['planks'])
        bridge_fallen, bridge_wobble = frozenset(), frozenset()
    variant = loose_variant(program, room_id, loose_key, scythe_states, plank_states, redrawn)
    if variant is not None:
        commands = variant['commands']
    alternate = program.get('alternate_entry') if alternate_entry else None
    if alternate is not None and room_id == alternate['room']:
        # Level seven's upper entrance has no loose-floor variants.
        entry = alternate
        variant = None
    if entry is not None and room_id == entry['room']:
        # With the other entrance in use, this door stays shut (2:5eda).
        frame = len(entry['frames']) - 1 if alternate is not None and entry is not alternate else entry_frame
        door = entry['frames'][frame]
        commands = variant['entry_frames'][frame] if variant is not None else door['commands']
        if level_number in RUINS_LEVELS and door['phase']:
            commands = ruins_closing_stairs(commands, entry['cell'], resources)
    records = program.get('pressure_plates', {}).get('rooms', {}).get(str(room_id), ())
    if pressure_key:
        commands = pressure_drawing_commands(commands, records, pressure_key, resources,
                                             plate_entry_phases=plate_entry_phases)
    if bridge_fallen:
        commands = without_fallen_planks(commands, bridge_fallen)
    if bridge_wobble:
        commands = with_plank_wobble(commands, bridge_wobble, resources)
    # One exported patch per scythe drawn in the room (-1 at rest).
    patches = [entry['patches'][index] for entry, index
               in zip(program.get('scythes', {}).get('rooms', {}).get(str(room_id), ()), scythe_patch)
               if index >= 0]
    for patch in patches:
        commands = with_scythe(commands, patch['commands'])
    if retouched:
        commands = retouched_room_commands(level_number, room_id, commands)
    wall_tops = ruins_wall_tops(commands) if retouched and level_number in RUINS_LEVELS else set()
    gate_cells = {tuple(key[3:5]) for record in records if record['kind'] == 4
                  for key in record['commands']}
    background = Image.new('RGBA', (510, 365))
    foreground = Image.new('RGBA', background.size)
    for top, left, bottom, right, colour in program.get('fills', {}).get(str(room_id), ()):
        # Final room 1: 9:1a4c fills the complete drawing rect through
        # PoPFillRect before its CUST shapes are composited.
        background.paste(palette[colour], (left, top, right, bottom))
    masks = {row: Image.new('L', background.size) for row in range(-1, 5)}
    cell_masks = {} if program.get('version') >= 6 else None
    wall_redraws = temple_wall_redraws(level_number) if cell_masks is not None else frozenset()
    gate_masks = {}
    custom_records = custom_foreground_records(resources, room_id)
    custom_mask = Image.new('L', background.size) if custom_records else None
    torch_occlusion = {} if animated and level_number in TEMPLE_LEVELS else None
    exit_foreground = []
    # The moving stone each environment's movable-gate drawer (a5-0x4ab2)
    # draws again in front: DrawCaveGateMovable 8:1f40, DrawRuinGateMovable
    # 7:2ac2, DrawTempGateMovable 10:0976.
    # The cave and ruins stone hangs in the column right of its tile, the
    # temple's on the tile's right edge (x = column * 51 + 50).
    gate_shape, stone_column = ((3563, 1) if level_number in SCENERY_LEVELS[3] else
                                (3542, 1) if level_number in RUINS_LEVELS else
                                (3576, 0) if level_number in TEMPLE_LEVELS else (None, 0))
    exit_shape = (3565 if level_number in SCENERY_LEVELS[3] else
                  3545 if level_number in RUINS_LEVELS else
                  3579 if level_number in TEMPLE_LEVELS else None)
    platform_contours = {}
    stone_floor_pieces = []
    ceilings = {}
    ceiling_shapes = (CAVERN_CEILINGS if level_number in SCENERY_LEVELS[3] else
                      RUINS_CEILINGS if level_number in RUINS_LEVELS else
                      TEMPLE_CEILINGS if level_number in TEMPLE_LEVELS else ())
    # A crevice reveal's redraw paints over the displayed screen: its back
    # pieces also cover the earlier front pieces (slot_variant `redrawn`).
    redraw_start = variant.get('redraw_start', len(commands)) if variant is not None else len(commands)
    customized = room_id in customized_rooms(level_number)
    for position_index, command in enumerate(commands):
        layer, index, _, _, _, row = command[:6]
        if customized and row == -1:
            continue  # No border row (3:1cb0-1cb4); earlier imports drew one.
        library = command[7] if len(command) >= 8 else 4
        if animated and library in (0, 1, 5):
            continue  # Items and the temple flame animate separately.
        if (animated and level_number in FINAL_LEVELS and library == 4
                and index in FINAL_MOVING_SHAPES.get(room_id, ())):
            continue  # Room 3's spider fangs are drawn from their trob word.
        # These IDs animate torches only in Caverns.rsrc. Ruins.rsrc uses
        # the same numbers for tunnel fronts and floor decorations/cracks.
        if (animated and level_number in SCENERY_LEVELS[3] and program.get('version') >= 4
                and library == 4 and 3581 <= index <= 3589):
            continue
        if (animated and layer == 'front' and library == 4 and index == 3548
                and level_number in TEMPLE_LEVELS and len(command) >= 10):
            column, cell_row = command[8:10]
            if (room_id, cell_row * 10 + column) in redrawn:
                # RedrawLoose 5:0f90 and RedrawCell 3:1d3a intersect the
                # cracking lip with its dirty cell rather than the room.
                top, left, bottom, right = command[6]
                command = [*command[:6], [top, left, bottom, min(right, column_left(column + 1))], *command[7:]]
        clipped = clipped_sprite(scenery_sprite(command), command)
        if clipped is None:
            continue
        sprite, position = clipped
        if library == 4 and 0 <= row < 3:
            if level_number in RUINS_LEVELS and index in RUINS_FLOOR_SHAPES | RUINS_DEBRIS_SHAPES:
                stone_floor_pieces.append((row, sprite, position, index in RUINS_DEBRIS_SHAPES))
            elif level_number in SCENERY_LEVELS[3] and layer == 'back' and index in CAVERN_CEILINGS:
                stone_floor_pieces.append((row, sprite, position))
        destination = background if layer == 'back' else foreground
        if wall_tops and layer == 'back' and library == 4 and index == 3531 and command[4] == 16:
            fill_pillar_corner(background, wall_tops, command, sprite, position)
        if (retouched and level_number in RUINS_LEVELS and layer == 'back' and library == 4
                and index in (3552, 3553) and command[4] == 16):
            # Ruins plates start two pixels left of ordinary slabs. Paint
            # the stone underneath at the slab offset so the distant wall
            # cannot show through the right bevel (8:3 after the shelf falls).
            # Stop at the row boundary even when the plate drops one pixel.
            x, y = position
            height = min(sprite.height, (row + 1) * 120 + 5 - y)
            if height > 0:
                stone = sprite.crop((0, 0, sprite.width, height))
                background.paste(stone, (x + 2, y), stone)
        destination.paste(sprite, position, sprite)
        if layer == 'back' and library == 4 and index == exit_shape:
            if index == 3545:
                # The promoted ruins record comes from the moving-door
                # drawer's row*120-10 clip (7:273e-274a), not pass 5's
                # additional full-height background copy.
                top = max(position[1], command[5] * 120 - 10)
                cover = sprite.crop((0, top - position[1], sprite.width, sprite.height))
                exit_foreground.append((cover, (position[0], top)))
            elif index == 3579:
                # RedrawExit 5:0eac takes the Temple rectangle from DATA.
                # PIEC puts this SHAP 11 pixels left of the exit's column.
                door_x, door_y = command[2] + 11, row * 120
                top, left, bottom, right = command[6]
                redraw_rect = (max(top, door_y - 10), max(left, door_x + 10),
                               min(bottom, door_y + 97), min(right, door_x + 80))
                promotion = clipped_sprite(scenery_sprite(command), [*command[:6], redraw_rect])
                if promotion is not None:
                    exit_foreground.append(promotion)
            else:
                exit_foreground.append((sprite, position))
        if (layer == 'back' and library == 4
                and (index == 3528 and level_number in TEMPLE_LEVELS
                     or 3514 <= index <= 3517 and level_number in RUINS_LEVELS)):
            platform_contours.setdefault(tuple(command[8:10]), []).append((sprite, position))
        if layer == 'back' and torch_occlusion is not None:
            # The temple's 47x42 candle frames include opaque wall and
            # holder pixels. Later back pieces may cover them too. Keep
            # the native drawing order when replacing a candle live.
            alpha = sprite.getchannel('A')
            for visible in torch_occlusion.values():
                visible.paste(0, position, alpha)
            if library == 4 and index in TEMPLE_TORCH_SHAPES:
                key = tuple(command[2:4])
                if key not in torch_occlusion:
                    torch_occlusion[key] = Image.new('L', background.size)
                torch_occlusion[key].paste(alpha, position)
        if layer == 'back' and position_index >= redraw_start:
            covered = Image.new('L', background.size)
            covered.paste(sprite.getchannel('A'), position)
            uncovered = ImageChops.invert(covered)
            foreground.putalpha(ImageChops.multiply(foreground.getchannel('A'), uncovered))
            masks = {mask_row: ImageChops.multiply(mask, uncovered) for mask_row, mask in masks.items()}
            if cell_masks is not None:
                # RedrawCell's new back pixels erase the old foreground in
                # both the displayed image AND the actor's per-cell masks.
                # A revealed tunnel must not retain its former solid wall.
                for key, (cover, (x, y)) in tuple(cell_masks.items()):
                    cover = ImageChops.multiply(cover, uncovered.crop(
                        (x, y, x + cover.width, y + cover.height)))
                    if cover.getbbox() is None:
                        del cell_masks[key]
                    else:
                        cell_masks[key] = cover, (x, y)
            if custom_mask is not None:
                custom_mask = ImageChops.multiply(custom_mask, uncovered)
            for alpha, top in ceilings.values():
                alpha.paste(ImageChops.multiply(alpha, uncovered.crop(
                    (0, top, alpha.width, top + alpha.height))))
        if layer == 'back' and library == 4 and command[4] == 16 and index in ceiling_shapes:
            add_ceiling_cover(ceilings, row + 1, sprite.getchannel('A'), *position)
        cell = tuple(command[8:10])
        if (level_number, room_id, layer, library, index) == (8, 8, 'back', 4, 4206):
            # DrawRuinGateMovable7:2b22-2b4a ->7:383a temporarily promotes
            # throne CUST record6 to the front pass. Also cover its outside
            # column: the sheathe's supporting foot moves to9 while its arm
            # still overlaps these same bars. Keep the existing row/mode
            # exclusions and exact alpha, without changing ordinary gates.
            for column in (8, 9):
                gate_masks[(column, 2)] = merge_positioned_mask(
                    gate_masks.get((column, 2)), sprite.getchannel('A'), position)
        if layer == 'back' and library == 4 and index == gate_shape and cell in gate_cells:
            # DrawCaveGate anchors the stone one column right of its tile.
            # The repaint caller may be a different cell, even on another row.
            # CheckGateInFore tests the gate's tile, not that repaint caller.
            gate_cell = (command[2] // 51 - stone_column, command[5])
            # It draws the stone only in the redraw of the cell right of the
            # tile (its left tile a5-0x49d6 is the gate, 3:2706-270e),
            # clipped to that cell; the temple's clip starts one pixel to its
            # left (3:2892-28a0). A gate in the last column has no such cell.
            # SectRect(object rect, clip, clip) 3:28c2-28d8 keeps the cell's
            # rows too: the stone above the row's top is not drawn again.
            left = (gate_cell[0] + 1) * 51 - (level_number in TEMPLE_LEVELS)
            top = dirty_cell_top(gate_cell[1], customized) - position[1]
            bottom = (gate_cell[1] + 1) * 120 + 5 - position[1]
            alpha = sprite.getchannel('A').copy()
            alpha.paste(0, (0, 0, max(0, min(sprite.width, left - position[0])), sprite.height))
            alpha.paste(0, (max(0, (gate_cell[0] + 2) * 51 - position[0]), 0, sprite.width, sprite.height))
            alpha.paste(0, (0, 0, sprite.width, max(0, min(sprite.height, top))))
            alpha.paste(0, (0, max(0, min(sprite.height, bottom)), sprite.width, sprite.height))
            if 0 <= gate_cell[0] + 1 < 10 and alpha.getbbox() is not None:
                gate_masks[gate_cell] = merge_positioned_mask(gate_masks.get(gate_cell), alpha, position)
        if layer == 'front':
            mask = Image.new('L', background.size)
            mask.paste(sprite.getchannel('A'), position)
            if library == 4 and (index, command[2], command[3], command[4]) in custom_records:
                custom_mask = ImageChops.lighter(custom_mask, mask)
            if row in masks:
                masks[row] = ImageChops.lighter(masks[row], mask)
            if cell_masks is not None and len(command) >= 10:
                cell = (command[8], command[9])
                cells = [cell]
                if (library == 4 and command[2] == cell[0] * 51
                        and (room_id, cell[0] + 1, cell[1], index) in wall_redraws):
                    # The right column's dirty redraw repeats this face.
                    cells.append((cell[0] + 1, cell[1]))
                for cell in cells:
                    merged = merge_positioned_mask(cell_masks.get(cell), sprite.getchannel('A'), position)
                    if merged is not None:
                        cell_masks[cell] = merged
    # RedrawTopFast queues the border's back pieces before DrawObjs. Use
    # the live front commands above, including changes to the upper room.
    if cell_masks is not None:
        cell_masks = clip_cell_masks(cell_masks, customized)
    if (level_number, room_id) == HORSE_ROOM:
        # Drawn after the room's back pieces (3:23ca-23e2), before the front.
        sprite = horse_sprite()
        background.paste(sprite, HORSE_TOP_LEFT, sprite)
    elif (level_number, room_id) in ARRIVAL_HORSE_POSITIONS:
        # Arrival scenes leave the statue in the playable room's front plane.
        position = ARRIVAL_HORSE_POSITIONS[level_number, room_id]
        sprite = horse_sprite(level_number)
        if level_number == 14:
            # The tower parapet overlaps the statue's rear hooves.
            x, y = position
            parapet = foreground.crop((x, y, x + sprite.width, y + sprite.height))
            foreground.paste(Image.alpha_composite(sprite, parapet), position)
        else:
            foreground.paste(sprite, position, sprite)
        horse_mask = Image.new('L', background.size)
        horse_mask.paste(sprite.getchannel('A'), position)
        custom_mask = (ImageChops.lighter(custom_mask, horse_mask)
                       if custom_mask is not None else horse_mask)
    redraw = {}
    climb_commands = (variant['climb_redraw'] if variant is not None else
                      program.get('climb_redraw', {}).get(str(room_id), {}))
    for action, redraw_commands in climb_commands.items():
        if pressure_key:
            redraw_commands = pressure_drawing_commands(redraw_commands, records, pressure_key, resources)
        if bridge_fallen:
            redraw_commands = without_fallen_planks(redraw_commands, bridge_fallen)
        if bridge_wobble:
            redraw_commands = with_plank_wobble(redraw_commands, bridge_wobble, resources)
        for command in redraw_commands:
            if animated and len(command) >= 8 and command[7] == 1:
                continue
            clipped = clipped_sprite(scenery_sprite(command), command)
            if clipped is not None:
                cell = (int(action), command[8], command[9])
                redraw.setdefault(cell, []).append(clipped)
    floors = {}
    floor_commands = (variant['floor_redraw'] if variant is not None else
                      program.get('floor_redraw', {}).get(str(room_id), ()))
    if pressure_key:
        floor_commands = pressure_drawing_commands(floor_commands, records, pressure_key, resources)
    if bridge_fallen:
        floor_commands = without_fallen_planks(floor_commands, bridge_fallen)
    if bridge_wobble:
        floor_commands = with_plank_wobble(floor_commands, bridge_wobble, resources)
    for patch in patches:
        floor_commands = with_scythe(floor_commands, patch['floor_redraw'])
    for command in floor_commands:
        if animated and len(command) >= 8 and command[7] == 1:
            continue
        clipped = clipped_sprite(scenery_sprite(command), command)
        if clipped is not None:
            floors.setdefault(tuple(command[8:10]), []).append(clipped)
    retained = ImageChops.invert(ImageChops.lighter(
        background.getchannel('A'), foreground.getchannel('A')))
    background = Image.alpha_composite(Image.new('RGBA', background.size, 'black'), background)
    visible_contours = {}
    for cell, records in platform_contours.items():
        for sprite, (x, y) in records:
            rect = (x, y, x + sprite.width, y + sprite.height)
            cover = Image.alpha_composite(background.crop(rect), foreground.crop(rect))
            cover.putalpha(sprite.getchannel('A'))
            visible_contours.setdefault(cell, []).append((cover, (x, y)))
    return CavernRoom(background, foreground, masks, (), (), room_id, 3, cell_masks,
                      redraw, floors, retained, gate_masks, custom_mask, torch_occlusion, tuple(exit_foreground),
                      visible_contours or None, tuple(stone_floor_pieces), ceiling_covers=ceilings)
