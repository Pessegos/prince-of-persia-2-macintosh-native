"""LEVL rooftop geometry and the recovered ordinary-character fall rules."""

from dataclasses import dataclass
from math import ceil
import struct

from pop2.bridge import BRIDGE_LEVEL, BRIDGE_ROOM, bridge_tension
from pop2.coordinates import NATIVE_X_ORIGIN, character_column_parts, native_x, scene_x
from pop2.crevices import CREVICE_TILE
from pop2.opponent_generation import character_column, EMPTY_TILES, WALL_TILES
from pop2.mac_input import StepBoundary, StepPlan, plan_cautious_step
from pop2.harbor import SHIP_CLIMB_SEQUENCE, SHIP_ROOM, WATER_ROOMS


TILE_WIDTH = 51
TILE_HEIGHT = 120
ROOM_WIDTH = 510
ROOM_HEIGHT = 365
FLOOR_OFFSET = 106
GRAVITY = 6
MAX_FALL_SPEED = 63
VOID_DEATH_Y = 730
# Prone poses: lying down (SEQS 125), idle (251) and crawling (SEQS 122/123).
PRONE_FRAMES = (246, 261)
# IsStrikingPos 6:5d60 for the Kid.
KID_STRIKE_POSES = frozenset((153, 154, 244, 245))
DOWN_CUT_Y = 440
# Idle width18 - anchor4, plus SEQS:13's final one-pixel backward step.
RUN_STOP_GATE_REAR_REACH = 15
# Rear reach of each stride (head, upper half), both including the
# supporting foot. The shoulders start below the first 16 sprite rows.
RUN_GATE_HEAD_HEIGHT = 16
RUN_GATE_REAR_REACH = {
    7: (23, 23), 8: (9, 23), 9: (10, 23), 10: (10, 19),
    11: (24, 24), 12: (15, 27), 13: (11, 24), 14: (9, 19),
}
# Last grounded running-jump strides. Require the upper half and support
# foot to be past the stone even when the gate is still high.
RUN_JUMP_GATE_REAR_REACH = {37: 47, 38: 28, 39: 38}
# First vertical jump pose (67), before the arms swing back: width 20 - anchor 4.
VERTICAL_JUMP_GATE_REAR_REACH = 16
# Leftmost sprite X with no opaque pixels on the closed CUST 4000 door.
# These four left-facing poses reach past the planted foot during a turn
# or step. The door slides three pixels left per opening phase.
DESERT_DOOR_POSE_LEFT = {47: 84, 48: 86, 49: 80, 124: 86}


def floor_y(row):
    # SetCharFloor, CODE:4 0x31fa.
    return row * TILE_HEIGHT + FLOOR_OFFSET


def falling_catch_scheduled(state):
    # CheckFloor 5:1202-127a: mode 3 calls Catch only at poses 102-106.
    # In particular, a release's mode-3 pose 81 must finish before catching.
    return (state.animation_state == 4
            or state.animation_state == 3 and 102 <= state.action <= 106
            or state.animation_state == 9 and state.vertical_velocity != 0)


def character_row(y):
    # GetRow, CODE:4 0x3afa: DIVS truncates towards zero.
    value = y - 5
    return (abs(value) // TILE_HEIGHT * (-1 if value < 0 else 1)
            - int(value <= 0))


def floor_contact_x(x, facing, record):
    # GetFCharX, CODE:4 0x3a72, then GetCharCol 0x3ad6. FRAM's lower
    # six flag bits locate the supporting foot, not the sprite's anchor.
    offset = record.offset_x - (record.aux & 0x3f)
    return x + offset * (1 if facing else -1)


def floor_edge_distance(contact_x, facing):
    # GetDist1 (4:3aa0) uses GetCharCol's signed DIVS remainder (5:48b0).
    remainder = character_column_parts(contact_x)[1]
    return 50 - remainder if facing else remainder


def stone_gate_blocks(foreground, bounds, state=None):
    # Gate collision 4:5b0e-5ba2 uses the viewport-clipped body rectangle
    # and quarter-phase steps, not a fixed open/closed threshold.
    actor = state.actor_type if state is not None else 0
    if actor == 1 or (state is not None and state.source_sequence_id == 68):
        return False
    height = max(0, min(365, bounds[3] + 1) - max(0, bounds[1]))
    height += {7: 46, 8: 33}.get(actor, 0)
    return ((foreground & 255) >> 2) * 2 + 11 < height + 13


def run_gate_rear_reach(state, foreground, bounds):
    if state.source_sequence_id == 13:
        return RUN_STOP_GATE_REAR_REACH
    if state.action not in RUN_GATE_REAR_REACH:
        return None
    # A high gate can catch the head while the wider back still fits below.
    head, body = RUN_GATE_REAR_REACH[state.action]
    left, top, right, bottom = bounds
    below_head = (left, top + RUN_GATE_HEAD_HEIGHT, right, bottom)
    return body if stone_gate_blocks(foreground, below_head) else head


@dataclass(frozen=True)
class Tile:
    kind: int
    foreground: int = 0
    background: int = 0
    room: int | None = None
    column: int = 0
    row: int = 0


# GetLeftBarr/GetRightBarr: DATA c9e0/c9f2 offsets by barrier code.
BARRIER_OFFSETS = {1: (40, 0), 2: (0, 50), 3: (-22, -22), 4: (3, 0), 5: (18, 0),
                   6: (8, 16), 8: (16, 24)}


class LevelMap:
    def throne_gate(self, room, tile):
        """GetBarrCode 4:532e-5346: a gate in level eight's room 9 (the
        throne) is barrier type 8, solid whatever its state."""
        return (tile.kind == 4 and room == 8
                and struct.unpack_from('>H', self.level, 0x218a)[0] == 8
                and struct.unpack_from('>H', self.level, 0x2186)[0] == 4)

    def __init__(self, level):
        self.level = level
        self.start_room = struct.unpack_from(">H", level, 0x2198)[0] - 1
        self.start_tile = struct.unpack_from(">H", level, 0x219a)[0]
        self.desert = None
        self.caverns = None

    def neighbor(self, room, direction):
        offset = {"left": 0, "right": 2, "up": 4, "down": 6}[direction]
        value = struct.unpack_from(">H", self.level, 0x2080 + room * 8 + offset)[0]
        return value - 1 if value else None

    def allows_down_cut(self, room, actor_type=0):
        # CutChar 6:4c90-4cd2 vetoes these native rooms before following
        # their lower LEVL links. NPCs use Cut (6:472a), without this veto.
        # Room IDs here are zero-based.
        kind = struct.unpack_from(">H", self.level, 0x2186)[0]
        if actor_type not in (0, None) and not (actor_type == 1 and kind in (2, 6)):
            return True
        blocked = {5: (10,), 6: (2, 4)}
        if room in blocked.get(kind, ()):
            return False
        return not self.chasm(room)

    def chasm(self, room):
        # 6:4cd2-4d66: level 5 room 10 (the bridge chasm) and level 13 rooms
        # 4/13 refuse the cut, kill the Prince (DecLifePts(100)) and move him
        # to room 0, where no floor below the room can stop his fall.
        number = struct.unpack_from(">H", self.level, 0x218a)[0]
        return room in {5: (9,), 13: (3, 12)}.get(number, ())

    def bridge_grab_reach(self, room):
        level, tension = bridge_tension(self)
        return (room == BRIDGE_ROOM and level == 3 and tension >= 40
                and struct.unpack_from(">H", self.level, 0x218a)[0] == BRIDGE_LEVEL)

    def tile(self, room, column, row):
        # Same vertical-before-horizontal link traversal as GetBlock/Cut.
        origin, wanted = room, (column, row)
        while not 0 <= column < 10 or not 0 <= row < 3:
            if row < 0:
                direction, row = "up", row + 3
            elif row >= 3:
                direction, row = "down", row - 3
            elif column < 0:
                direction, column = "left", column + 10
            else:
                direction, column = "right", column - 10
            room = self.neighbor(room, direction)
            if room is None:
                return Tile(self.undefined_cell(origin, *wanted))
        index = row * 10 + column
        kind = struct.unpack_from(">H", self.level, room * 60 + index * 2)[0]
        fg, bg = struct.unpack_from(">2H", self.level, 0x780 + room * 120 + index * 4)
        if self.caverns is not None:
            kind = self.caverns.potions.tiles.get((room, index), (kind, fg))[0]
            changed = self.caverns.loose.tiles.get((room, index))
            # A consumed item can subsequently be struck by a slab. An old
            # item decoration edit must not resurrect the collected object.
            if changed is not None and (changed[0] not in (10, 22)
                                        or (room, index) not in self.caverns.potions.tiles):
                kind = changed[0]
            fg = self.caverns.foreground(room, index, fg)
            kind, fg = self.caverns.bridge.tile(room, index, kind, fg)
        if kind == 4 and self.desert is not None:
            # The exit's five low bits hold its phase (18:067c writes 1-20).
            fg = (fg & 0xffe0) | self.desert.gate
        elif kind == 30 and self.desert is not None and room == 0 and row == 1 and 2 <= column <= 7:
            stone = self.desert.stones[column - 2]
            fg = (fg & 0xfe00) | stone.phase | (stone.delay << 4)
        return Tile(kind, fg, bg, room, column, row)

    def barrier_x(self, room, column):
        """Scene X of a cell's barrier anchor (column table + 22), rebased to
        ``room`` the way ReadCell 4:26e2-27d6 and AdjustRoom 4:56e6 do.

        A cell past an edge without a neighbour reads as room 0 at the wrapped
        column; AdjustRoom then matches room 0 against the first missing link
        of a5-0x4fc0/-0x4fb4 (left, down-left: -510) or -0x4fbe/-0x4fb2
        (right, down-right: +510), as 3:1ab0 fills them.
        """
        current = room
        while current is not None and not 0 <= column < 10:
            side = 'left' if column < 0 else 'right'
            linked = self.neighbor(current, side)
            if linked is None:
                current, column = None, column % 10
            else:
                current, column = linked, column + (10 if column < 0 else -10)
        x = column * TILE_WIDTH + 22
        if current == room:
            return x
        left, right, down = (self.neighbor(room, side) for side in ('left', 'right', 'down'))

        def below(side, beside):
            if down is not None:
                return self.neighbor(down, side)
            return self.neighbor(beside, 'down') if beside is not None else None

        if current in (left, below('left', left)):
            return x - ROOM_WIDTH
        if current in (right, below('right', right)):
            return x + ROOM_WIDTH
        return x

    def undefined_cell(self, room, column, row):
        """GetUndefineCellId 4:28b6-29b8 for a cell past a missing link.

        ReadCell passes its original column and row; the room tests read the
        Kid room a5-0x4fc2, taken here as the room the lookup started from.
        """
        environment = struct.unpack_from(">H", self.level, 0x2186)[0]
        number = struct.unpack_from(">H", self.level, 0x218a)[0]
        if environment == 5:
            return 0  # Rooftop void.
        if environment == 6:
            # 4:28ee-2942: native rooms 7-8 are walled above the floor rows;
            # room 3's left/right edge on the bottom row.
            if room in (6, 7):
                return 20 if row < 3 else 0
            return 20 if room == 2 and (column < 0 or column == 9) and row == 2 else 0
        if environment == 4:
            # 4:2944-2988: the row above a room without an upper link, the
            # level-six cliff and the level-nine outside room are air.
            if row == -1 and self.neighbor(room, "up") is None:
                return 0
            return 0 if (number, room) in ((6, 26), (9, 15)) else 20
        if environment == 2:
            # 4:298a-29b4: level thirteen's chasm rooms 4 and 13.
            return 0 if number == 13 and room in (3, 12) else 20
        return 20

    def gate_collides(self, tile, bounds, state=None):
        # Gate collision 4:5b0e has no environment table: the desert's
        # (LEVL 0x2186 = 1) blocks below phase 19 whatever the body; every
        # other gate compares the clipped body height with its position.
        if struct.unpack_from('>H', self.level, 0x2186)[0] == 1:
            return tile.foreground & 0x1f < 19
        return stone_gate_blocks(tile.foreground, bounds, state)

    def desert_door_lip(self, room, row, *, standing=False):
        """Outer rock at boot height while it projects past the gate's X72 face."""
        if self.desert is not None and room == 0 and row == 1:
            # CUST 4000, record 2 ends at X85 on the sand. DrawDsrtExit
            # slides the door three pixels left per opening phase. Steps
            # and vertical jumps can come a pixel closer than the braking
            # foot. Use the same face when planning and checking each pose.
            edge = (84 if standing else 85) - 3 * self.desert.gate
            if edge > 72:
                return edge
        return None

    def desert_door_draw_x(self, room, row, action, x):
        """Keep the reaching boot clear without moving the supporting foot."""
        if self.desert is not None and room == 0 and row == 1 and self.desert.gate < 19:
            limit = DESERT_DOOR_POSE_LEFT.get(action)
            if limit is not None:
                return max(x, limit - 3 * self.desert.gate)
        return x

    def supports(self, room, column, row):
        tile = self.tile(room, column, row)
        return tile.room is not None and tile.kind not in EMPTY_TILES

    def step_clearance(self, room, row, x, direction):
        # Existing NPC patrol bounds; player caution uses step_boundary below.
        column = character_column(x)
        for distance in range(0, 12):
            col = column + direction * distance
            tile = self.tile(room, col, row)
            if tile.room is None or tile.kind in EMPTY_TILES | WALL_TILES:
                edge = col * TILE_WIDTH if direction > 0 else (col + 1) * TILE_WIDTH
                return max(0, (edge - x) * direction)
        return ROOM_WIDTH

    def run_jump_offset(self, room, row, state):
        # DoRunJump (6:1c50-1d3a) aligns takeoff to the next obstruction.
        # A late Prince jump is rejected; it does not acquire extra range.
        direction = 1 if state.facing else -1
        look = state.target_x + 13 * direction
        column = character_column(look)
        clear = 0
        for ahead in (1, 2):
            tile = self.tile(room, column + direction * ahead, row)
            blocked = (tile.kind in WALL_TILES | EMPTY_TILES
                       or tile.kind in {15, 26, 12, 13}
                       or (tile.kind == 4 and (tile.foreground & 255) < 104))
            if blocked:
                break
            clear += 1
        if clear == 2:
            return 0
        reserve = 48 if state.actor_type == 0 else 75
        adjustment = floor_edge_distance(look, state.facing) + clear * TILE_WIDTH - reserve
        if not -31 <= adjustment < 15:
            if adjustment < 0 and state.actor_type == 0:
                return None
            adjustment = -13
        return (13 + adjustment) * direction

    def player_step_boundary(self, room, row, state, record, bounds, *, cautious=False):
        """Allow room for the foot of the beach door when moving towards it."""
        boundary = self.step_boundary(room, row, state, record, bounds, cautious=cautious)
        if self.desert is not None and not state.facing:
            # The rock projects into the next cell. Even a step from the
            # first stone can reach it before the usual two-cell scan sees it.
            lip = self.desert_door_lip(room, row, standing=True)
            if lip is not None and bounds[0] - lip < boundary.clearance:
                return StepBoundary(max(0, bounds[0] - lip), 1, 4)
        return boundary

    def plan_player_step(self, room, row, state, record, bounds, cautious):
        boundary = self.player_step_boundary(room, row, state, record, bounds, cautious=True)
        step, cautious = plan_cautious_step(boundary, cautious)
        if (self.desert is not None and room == 0 and row == 1 and not state.facing
                and state.target_x == 122 and not step.pre_offset and step.sequence_id in range(30, 43)):
            # At the last safe X, pose 121 shifts support from X124 to X125
            # on the first stone. Take three pixels up front and shorten
            # the step by the same amount so the foot stays on the shore.
            step = StepPlan(step.sequence_id - 1, 3)
        return step, cautious

    def step_boundary(self, room, row, state, record, bounds, *, cautious=False, column=None):
        # GetBarrDistances (4:5eae): inspect the supporting foot's tile and
        # its immediate neighbor, not a geometric edge or a whole-room scan.
        # The cells come from the column word a5-0x504a (``column`` when an
        # AddCharX has moved X since LoadFrame); the edge distance from X.
        contact = floor_contact_x(state.target_x, state.facing, record)
        if column is None:
            column = character_column(contact)
        direction = 1 if state.facing else -1
        current = self.tile(room, column, row)
        ahead = self.tile(room, column + direction, row)
        distance = floor_edge_distance(contact, state.facing)
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        for col, tile in ((column, current), (column + direction, ahead)):
            # GetBarrierType/DistToBarrier; c944 enables type 3 for tile 2.
            # GetBarrDistFromFace 4:6562 measures a gate only when 4:5b0e
            # blocks; GetBarrCode 4:531c gives 5 in the caverns, 8 at the
            # throne, else 1.
            gate = tile.kind == 4 and self.gate_collides(tile, bounds, state)
            throne_gate = gate and self.throne_gate(room, tile)
            stone_gate = gate and environment == 3
            # Tile 43 is IsWall with GetBarrCode 0: no barrier (level 13).
            if tile.kind in (WALL_TILES - {43}) | {12} or gate:
                barrier = (5 if stone_gate else 8 if throne_gate else 1 if gate else 6 if tile.kind == 12 else
                           3 if cautious and tile.kind == 2 and (tile.foreground & 255) < 3 else 4)
                # DATA a5-0x3620/-0x360e by barrier type.
                left_offset = {1: 40, 3: -22, 4: 3, 5: 18, 6: 8, 8: 16}[barrier]
                right_offset = {1: 0, 3: -22, 4: 0, 5: 0, 6: 16, 8: 24}[barrier]
                # GetCharEdges / QuickDraw uses an exclusive right edge;
                # Pillow's last sprite column is inclusive.
                barrier_distance = (col * TILE_WIDTH + 22 + left_offset - (bounds[2] + 1)
                                    if state.facing else
                                    bounds[0] - (col * TILE_WIDTH + 72 - right_offset))
                if barrier_distance >= 0:
                    # 4:5fe8: a barrier 51 or more away is reported as the
                    # ordinary clear 42.
                    if barrier_distance < 51:
                        return StepBoundary(barrier_distance, 1, tile.kind)
                    return StepBoundary(42, 2, tile.kind)
            if tile.kind in (23, 24):
                # 4:5fa2/5fc6 use opposite offsets inside/approaching the tile.
                if (tile.kind == 24 and not state.facing) or (tile.kind == 23 and state.facing):
                    same_column = col == column
                    if tile.kind == 24:
                        distance += -17 if same_column else 34
                    else:
                        distance += -33 if same_column else 18
                    return StepBoundary(distance, tile_kind=tile.kind)
                return StepBoundary(42, 2, tile.kind)
        kind = ahead.kind
        if kind in EMPTY_TILES | {11, 15, 26, 12, 13, 30}:
            return StepBoundary(distance, tile_kind=kind)
        if kind in (2, 6, 22, 34) and distance:
            return StepBoundary(distance - 1, tile_kind=kind)
        # Ordinary clear floor returns 42 before DoStepFwd reserves four.
        return StepBoundary(42, 2, kind)

    def standing_turn_offset(self, room, row, state, record, bounds):
        # Standing Backward 6:10f6-1154 reserves foot space before a gate
        # the gate collision 4:5b0e blocks, before SEQS:5 changes facing:
        # 11 pixels in the caverns, none at the throne (-100), else 6.
        direction = 1 if state.facing else -1
        contact = floor_contact_x(state.target_x, state.facing, record)
        ahead = self.tile(room, character_column(contact) + direction, row)
        if ahead.kind != 4 or not self.gate_collides(ahead, bounds, state):
            return 0
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        if environment != 3 and self.throne_gate(room, ahead):
            return 0
        reserve = 11 if environment == 3 else 6
        return min(0, floor_edge_distance(contact, state.facing) - reserve) * direction

    def combat_turn_offset(self, room, row, state, record, bounds=None):
        # DoTurn, CODE:6 0x26dc-0x276c. A gate cell is a barrier only when
        # the gate collision 4:5b0e blocks the current body (0x26f6/0x2720),
        # in every environment; the desert's (LEVL 0x2186 = 1) blocks below
        # phase 19 of its five low foreground bits, whatever the body.
        contact_x = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact_x)
        direction = 1 if state.facing else -1
        allowance = None
        for ahead in (1, 2):
            tile = self.tile(room, column + direction * ahead, row)
            kind = tile.kind
            gate = kind == 4 and bounds is not None and self.gate_collides(tile, bounds, state)
            if kind in EMPTY_TILES | WALL_TILES or gate:
                allowance = (ahead - 1) * TILE_WIDTH
                break
        if allowance is None:
            return 0
        if state.source_sequence_id == 94:
            allowance += 22
        elif state.action == 207:
            allowance += TILE_WIDTH
        distance = floor_edge_distance(contact_x, state.facing) + allowance
        return min(0, distance - 84)

    def slide_rock_edge(self, room, row, state, bounds):
        """GetSlideRockX 5:21f6 for Collide (temple only, else 0): the
        sliding rock's barrier edge in port ``room``/row, native X."""
        if struct.unpack_from('>H', self.level, 0x2186)[0] != 2 or self.caverns is None:
            return 0
        # The frame width (a5-0x3570): ShapeBounds' image width + 1.
        width = bounds[2] - bounds[0] + 2
        return self.caverns.rocks.barrier_edge(self.level, room + 1, row, native_x(state.target_x),
                                               state.facing, width)

    def slide_rock_near_spikes(self, tile, facing, width):
        """SlideRockNearSpikes 10:1fa8 for wall spikes ``tile`` (temple only):
        a rock in the next cell, or two cells past that one. ReadCell leaves
        its cell in the cache, so the second query starts from the first."""
        if struct.unpack_from('>H', self.level, 0x2186)[0] != 2 or self.caverns is None:
            return False
        cell = tile
        for step in (1, 2):
            cell = self.tile(cell.room, cell.column + step, cell.row)
            if cell.room is None:
                return False
            if self.caverns.rocks.in_cell(self.level, cell.room + 1, cell.column, cell.row,
                                          facing, width):
                return True
        return False

    def combat_draw_offset(self, room, row, state, record, bounds):
        """DoKidEngarde 6:1f04-2126 for the Kid: the facing-relative offset
        before SEQS 55, or None when the draw is refused."""
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        number = struct.unpack_from('>H', self.level, 0x218a)[0]
        if (246 <= state.action <= 261 or environment == 1
                or number == 14 and room in (0, 1)):
            return None

        def obstruction(tile):
            # Not IsFloor 3:4da6, loose floor, or a gate 4:5b0e blocks.
            return (tile.kind in EMPTY_TILES | WALL_TILES or tile.kind == 11
                    or tile.kind == 4 and self.gate_collides(tile, bounds, state))

        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        direction = 1 if state.facing else -1
        x = native_x(state.target_x)
        # 6:1fba-1ffa: the temple's sliding rock (GetSlideRockX 5:21f6)
        # counts only within one column of the Kid's.
        edge = self.slide_rock_edge(room, row, state, bounds)
        if edge and abs(character_column(edge - NATIVE_X_ORIGIN) - column) > 1:
            edge = 0
        # Ahead: facing right up to the edge, facing left from it.
        ahead = edge and (x <= edge if state.facing else x >= edge)
        here = self.tile(room, column, row)
        if state.facing and here.kind == 4 and self.gate_collides(here, bounds, state):
            # 6:1ffc-201c: facing right inside a blocking gate's cell.
            extra = -51
        elif ahead:
            # 6:2048-2070: measure from the rock (GetDist 4:3a92).
            extra = abs(edge - x) - floor_edge_distance(contact, state.facing)
            extra = (-3 if extra == -1 else extra) - 6
            if extra == -1:
                return 0
        elif obstruction(self.tile(room, column + direction, row)):
            extra = 0
        else:
            return 0
        # 6:20a8-20fa: refused when the cell behind is obstructed too, the
        # rock is behind, or a5-0x5022 (SEQS -21, sequence_mode) is 4; else
        # 56 pixels are reserved (GetBarrDistances).
        if (obstruction(self.tile(room, column - direction, row))
                or edge and not (x <= edge if state.facing else x >= edge)
                or state.sequence_mode == 4):
            return None
        return min(0, self.step_boundary(room, row, state, record, bounds).clearance + extra - 56)

    def enemy_collide(self, room, row, state, record, bounds, *, alive=True, armed=True):
        """EnemyCollide 4:62b0 for an ordinary opponent (the heads add 7:0b6e).

        FrameAdv 2:65f6 calls it after Move, instead of the Kid's CheckBarr/
        Collide. Returns (dx, sequence) or None; the caller selects the
        sequence and advances one frame (6:0006, 4:2c0c, 4:2a72).
        """
        # 4:62e2-631e: animation state 1, native ALIVE, armed, not SEQS 58.
        if (state.animation_state != 1 or not alive or not armed
                or state.source_sequence_id == 58 or state.actor_type == 11):
            return None
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        direction = 1 if state.facing else -1

        def barrier(tile):
            # IsWall 3:4ef2, or a gate that 4:5b0e blocks.
            return tile.kind in WALL_TILES or tile.kind == 4 and self.gate_collides(tile, bounds, state)

        # CurrentCell 4:35a6, then GetCellsInFront 4:39fc.
        for col in (column, column + direction):
            tile = self.tile(room, col, row)
            if barrier(tile):
                break
        else:
            return None
        left, top, right, bottom = bounds
        height, width = bottom - top + 1, right + 1 - left
        # CheckCollide 4:5654: a crevice passes a body at most 34 high
        # unless both low bits are set (4:5ade).
        if tile.kind == CREVICE_TILE and height <= 34 and tile.foreground & 3 != 3:
            return None
        # GetBarrCode 4:52bc (caution word clear) and DATA a5-0x3620/-0x360e.
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        if tile.kind == 4:
            code = (5 if environment == 3 else 8 if room == 8
                    and struct.unpack_from('>H', self.level, 0x218a)[0] == 8 else 1)
        elif tile.kind == 7:
            code = 4 if height > 34 else 2
        else:
            code = 4 if tile.kind in (2, 20, 25) else 0
        face_offset = (0, 40, 0, -22, 3, 18, 8, 0, 16)[code]
        back_offset = (0, 0, 50, -22, 0, 0, 16, 0, 24)[code]
        cell_x = self.barrier_x(room, col)
        near_side = cell_x + face_offset - (right + 1)
        far_side = left - (cell_x + 50 - back_offset)
        # GetBarrDistFromFace 4:6562 / GetBarrDistFromBack 4:6610.
        to_face = -1 if not code else near_side if state.facing else far_side
        to_back = 200 if not code else far_side if state.facing else near_side
        nearest = to_face if abs(to_face) < abs(to_back) else to_back
        wall = tile.kind in WALL_TILES
        if abs(nearest) < 5:
            # 4:6416-6472: at least five pixels out, away from a wall face.
            if nearest:
                nearest = -5 if nearest < 0 else 5
            else:
                nearest = 5 if (to_face or to_back) >= 0 else -5
            if wall and nearest < 0 and abs(to_face) < 5:
                nearest = -nearest
        if not -width <= nearest < 5:
            return None
        # 4:64a8-6532: pushed out (AddCharX); SEQS 64 out of a gate, else 65.
        if tile.kind == 4 and nearest > 0 or wall and nearest < 0 and nearest == to_face:
            nearest = -nearest
        return -nearest * direction, 64 if nearest >= 0 and tile.kind == 4 else 65

    def gate_for_opp(self, room, row, state, record, bounds, *, alive=True):
        """CheckGateForOpp 4:5ffc-60e2 and 4:6202-62ae: the horizontal push
        out of a gate that blocks an opponent, or None.

        FrameAdv 2:65fa calls it after EnemyCollide. ``room`` is also the
        Kid room (the opponents' bank); ``bounds`` are the clipped edges.
        """
        if not alive or state.actor_type == 12:
            return None
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        direction = 1 if state.facing else -1
        # CurrentCell 4:35a6, GetCellBehind 4:3a48, GetCellsInFront 4:39fc.
        for col in (column, column - direction, column + direction):
            tile = self.tile(room, col, row)
            if tile.kind == 4:
                break
        else:
            return None
        current, cell = room, col
        while current is not None and not 0 <= cell < 10:
            linked = self.neighbor(current, 'left' if cell < 0 else 'right')
            current, cell = (None, cell % 10) if linked is None else (
                linked, cell + (10 if cell < 0 else -10))
        number = struct.unpack_from('>H', self.level, 0x218a)[0]
        # 4:602e-6042: level eight's room 9 gate; 4:6050: the gate collision.
        if current == 8 and number == 8 or not self.gate_collides(tile, bounds, state):
            return None
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        code = 5 if environment == 3 else 1
        face_offset = (0, 40, 0, -22, 3, 18, 8, 0, 16)[code]
        back_offset = (0, 0, 50, -22, 0, 0, 16, 0, 24)[code]
        # GetLeftBarr/GetRightBarr 4:541a/547c, rebased to the Kid room only
        # for its left or right neighbour (4:609a-60cc).
        x = cell * TILE_WIDTH + 22
        if current != room:
            if current is not None and current == self.neighbor(room, 'left'):
                x -= ROOM_WIDTH
            elif current is not None and current == self.neighbor(room, 'right'):
                x += ROOM_WIDTH
            else:
                return None
        left, _top, right, _bottom = bounds
        if not (x + face_offset < right + 1 and x + 50 - back_offset > left):
            return None
        # 4:6202-62ae: the nearer of |GetBarrDistFromFace| and |...FromBack|.
        cell_x = self.barrier_x(room, col)
        near_side = cell_x + face_offset - (right + 1)
        far_side = left - (cell_x + 50 - back_offset)
        to_face = abs(near_side if state.facing else far_side)
        to_back = abs(far_side if state.facing else near_side)
        if to_face < to_back:
            push = -(to_face + 3) - (8 if state.actor_type == 4 else 0)
        else:
            push = to_back
        return push * direction

    def align_fall(self, room, row, state, record):
        # CODE:4 4b16 runs after advancing the floor row, before the fall pose.
        # The source keeps the old supporting column until LoadFrame (4:2a72).
        # StartFall 4:4ca8-4cb2 clears armed first, so GetSwordLength is zero.
        direction = 1 if state.facing else -1
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        current_above = self.tile(room, column, row - 1).kind
        ahead_above = self.tile(room, column + direction, row - 1).kind
        behind_above = self.tile(room, column - direction, row - 1).kind
        if (self.tile(room, column + direction, row).kind in WALL_TILES
                or current_above not in EMPTY_TILES or ahead_above not in EMPTY_TILES):
            distance = floor_edge_distance(contact, state.facing)
            if distance <= 17:
                dx = (distance - 20) * direction
                state.target_x += dx
                contact += dx
        if (self.tile(room, column - direction, row).kind in WALL_TILES
                or current_above not in EMPTY_TILES or behind_above not in EMPTY_TILES):
            distance = floor_edge_distance(contact, state.facing)
            if distance >= 34:
                state.target_x += (distance - 31) * direction
        if current_above not in EMPTY_TILES or ahead_above not in EMPTY_TILES:
            state.current_y = max(state.current_y, -FLOOR_OFFSET)
        state.current_x = state.target_x

    def ledge(self, room, row, x, facing):
        direction = 1 if facing else -1
        column = character_column(x)
        for col in range(column - 1, column + 2):
            if (self.supports(room, col, row)
                    and self.tile(room, col, row).kind not in WALL_TILES
                    and self.tile(room, col + direction, row).kind in EMPTY_TILES):
                edge = (col + 1) * TILE_WIDTH if direction > 0 else col * TILE_WIDTH
                if edge - 12 <= x <= edge + 8:
                    return edge
        return None

    def down_ledge_step(self, room, row, state, record):
        # StairClimbing 6:0e9a-0ecc advances the standing foot into space
        # before AnimChar and CheckFloor, without selecting a crouch clip.
        contact = floor_contact_x(state.target_x, state.facing, record)
        direction = 1 if state.facing else -1
        if floor_edge_distance(contact, state.facing) < 5:
            ahead = self.tile(room, character_column(contact) + direction, row)
            if ahead.kind in EMPTY_TILES:
                return 15 * direction
        return 0

    def descend_ledge(self, room, row, state, record):
        # StairClimbing 6:0ece-0f46: empty behind, floor under the foot,
        # distance >=11. The Prince backs down while facing the building.
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        direction = 1 if state.facing else -1
        current = self.tile(room, column, row)
        behind = self.tile(room, column - direction, row)
        distance = floor_edge_distance(contact, state.facing)
        if (behind.room is not None and behind.kind in EMPTY_TILES
                and current.kind not in EMPTY_TILES | WALL_TILES
                and distance >= 11):
            return (distance - 38) * direction
        return None

    def upper_ledge(self, room, row, state, record):
        # DoJumpUp 6:1610-1682 / 1bbe: current upper tile must be empty
        # and its forward neighbor must offer a real ledge.
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        direction = 1 if state.facing else -1
        above = self.tile(room, column, row - 1)
        ahead = self.tile(room, column + direction, row - 1)
        if self.jump_up_ledge(room, row, state, above, ahead):
            return (floor_edge_distance(contact, state.facing) - 21) * direction
        return None

    def jump_up_ledge(self, room, row, state, space, ledge):
        """IsLedge 4:3f44 as DoJumpUp 6:1670/16b0 calls it (a gate counts as
        open there, 6:1620). In the temple a space with bit 0x80 (an open trap
        door, 10:25aa) offers no ledge; every other space does. A sliding
        rock's face within 51 pixels refuses both ledges (6:162c-165c)."""
        if (space.room is None or ledge.room is None or space.kind not in EMPTY_TILES
                or ledge.kind in EMPTY_TILES | WALL_TILES
                or ledge.kind in (11, 15) and ledge.foreground & 15):
            return False
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        if environment == 2:
            edge = self.caverns.rocks.edge(room + 1, row) if self.caverns is not None else 0
            if space.foreground & 128 or edge and abs(edge - native_x(state.target_x)) <= 51:
                return False
        return not (environment == 5 and room == 14 and row != 0)

    def back_ledge_jump(self, room, row, state, record):
        # DoJumpUp 6:1684-16be tests space BEHIND the upper foot when
        # the forward test failed. DoJumpBack/High then align SEQS:24/16.
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        direction = 1 if state.facing else -1
        space = self.tile(room, column - direction, row - 1)
        ledge = self.tile(room, column, row - 1)
        if not self.jump_up_ledge(room, row, state, space, ledge):
            return None
        distance = floor_edge_distance(contact, state.facing)
        if distance < 24:
            return None
        if self.tile(room, column - direction, row).kind in EMPTY_TILES:
            return 16, (distance - 41) * direction
        backward = (distance - 51) * direction
        aligned = floor_edge_distance(contact + backward, state.facing)
        if aligned == 51:
            aligned = 0
        return 24, backward + (aligned - 21) * direction

    def exit_door(self, room, row, state, record):
        # Up handler 6:0e36: current, behind, then ahead; not the entry room.
        if room == self.start_room or state.actor_type != 0:
            return None
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        direction = 1 if state.facing else -1
        for col in (column, column - direction, column + direction):
            tile = self.tile(room, col, row)
            if tile.kind == 17:
                return tile if tile.foreground & 255 >= 79 else None
        return None

    def vertical_jump(self, room, row, state, record, bounds):
        # DoJumpUp's ordinary fallback (6:1774-187c) tests the supporting
        # foot eight pixels forward before choosing low SEQS:14 / high 28.
        direction = 1 if state.facing else -1
        boundary = self.player_step_boundary(room, row, state, record, bounds)
        offset = ((boundary.clearance - 10) * direction
                  if boundary.clearance < 6 and boundary.barrier_type == 1 else 0)
        contact = floor_contact_x(state.target_x + offset + 8 * direction, state.facing, record)
        column = character_column(contact)
        if self.tile(room, column, row - 1).kind in EMPTY_TILES:
            return 28, offset
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        # These exceptions are in the native selector, not port-specific
        # protections. Keep the rooftop boat and later temple branches.
        if environment == 5 and room == 14:
            return 28, offset
        cached_column = character_column(floor_contact_x(state.target_x, state.facing, record))
        if environment == 6 and room == 6 and (row != 2 or cached_column not in (2, 6)):
            return 28, offset
        if environment == 6 and room == 7 and (row != 2 or 0 <= cached_column <= 4):
            return 28, offset
        return 14, offset

    def nearby_gate(self, room, row, state, record, *, behind_first=False):
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        direction = 1 if state.facing else -1
        for offset in ((0, -1, 1) if behind_first else (0, 1, -1)):
            col = column + offset * direction
            tile = self.tile(room, col, row)
            if tile.kind == 4:
                return tile, col
        return None

    def gate_blocks_rise(self, room, row, state, record):
        # GateBarrToStandUp 4:5baa-5c56 tests an anchor band, not body height.
        if state.level_kind not in (3, 4):
            return False
        gate = self.nearby_gate(room, row, state, record)
        if gate is None:
            return False
        tile, column = gate
        if self.throne_gate(room, tile):
            return False
        anchor = state.target_x - 10 * (1 if state.facing else -1) - 22
        return (0 < tile.foreground & 255 < 184
                and column * TILE_WIDTH + 19 <= anchor <= column * TILE_WIDTH + 57)

    def wall_supported_hang(self, room, row, state, record):
        # GenCtrl 6:1920-1968 uses GetBlock under the supporting foot.
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        tile = self.tile(room, column, row)
        # 6:1926 bypasses IsWall in mode 6: SEQS:25 must finish its six
        # settling poses and hold 91 at -23, rather than restarting at 92.
        return ((state.animation_state != 6 and tile.kind in WALL_TILES)
                or (tile.kind == 4 and not state.facing))

    def climb_sequence(self, room, row, state, record):
        # GenCtrl 6:19d4-1a50 uses the upper supporting tile, not a body
        # overlap. A low gate selects the failed climb (73), then SEQS:11.
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        tile = self.tile(room, column, row - 1)
        threshold = 30 if state.level_kind == 3 and not state.facing else 12
        if (tile.kind == 4 and state.actor_type != 1
                and (tile.foreground & 255) >> 2 < threshold
                and (not state.facing or state.level_kind == 3)):
            return 73
        return 10

    def release_ledge(self, room, row, state, record, *, next_action=None):
        # GenCtrl's release helper (6:1a84-1b7c), ordinary rooftop tiles.
        # A floor behind the hanging foot uses SEQS:11, not a free fall.
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        direction = 1 if state.facing else -1
        current = self.tile(room, column, row).kind
        behind = self.tile(room, column - direction, row).kind
        if current in EMPTY_TILES and behind in EMPTY_TILES:
            # DoJumpHang 6:1b7e previews AnimChar: the same/decreasing pose
            # releases toward the ledge (99), an increasing pose away (23).
            return (99 if next_action is not None and next_action <= state.action else 23), 0
        non_floor = EMPTY_TILES | WALL_TILES
        non_landable = non_floor | {11, 15, 26, 12, 13, 23, 24, 6, 34}
        current_floor, behind_floor = current not in non_landable, behind not in non_landable
        if not current_floor and not behind_floor:
            if behind not in non_floor and current in WALL_TILES:
                behind_floor = True
            elif current not in non_floor and behind in WALL_TILES:
                current_floor = True
        if current in WALL_TILES:
            return (11 if behind_floor else 23), -23 * direction
        if behind_floor and not current_floor:
            return 11, -12 * direction
        if current_floor and not behind_floor:
            return 11, 10 * direction
        return (11 if current_floor and behind_floor else 23), 0

    def forced_opponent_tumble(self, room, row, state, record, *, supporting_column=None):
        # DoOppTumbleSeq 4:0160-0198: rooftop rooms 16/19, or an empty
        # tile BEHIND a left-facing guard (GetCellsBehind, 4:3a48).
        column = (character_column(floor_contact_x(state.target_x, state.facing, record))
                  if supporting_column is None else supporting_column)
        direction = 1 if state.facing else -1
        return room in (15, 18) or (not state.facing and
                                   self.tile(room, column - direction, row).kind in EMPTY_TILES)

    def opponent_death_gate_x(self, room, row, state, column):
        # CheckStab 6:55da-5636 checks the cell east of a dying left-facing
        # opponent's cached foot, then the foot cell. A gate at any phase
        # supplies an anchor 31 pixels to its left.
        if not state.facing:
            for gate in (column + 1, column):
                if self.tile(room, gate, row).kind == 4:
                    return self.barrier_x(room, gate) - 31
        return None

    def align_flat_death(self, room, row, state, record):
        # CheckStab 6:5524-5558 and corpse alignment 6:04aa-055a, after
        # the first SEQS:85 pose has loaded its own supporting foot.
        direction = 1 if state.facing else -1
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        if self.tile(room, column, row).kind in EMPTY_TILES | {11, 15, 26}:
            state.target_x -= 36 * direction
            contact = floor_contact_x(state.target_x, state.facing, record)
            column = character_column(contact)
        distance = floor_edge_distance(contact, state.facing)
        neighbor = column + (direction if distance < 32 else -direction)
        # 6:04d8-050c: IsSpace or IsMobFloor (loose floors 11/15/26).
        if distance != 32 and self.tile(room, neighbor, row).kind in EMPTY_TILES | {11, 15, 26}:
            state.target_x += (distance - 32) * direction
        state.current_x = state.target_x

    def landing_offset(self, room, row, state, record, *, crouch_drop=False):
        # HitFloor 6:02ba-0310 reserves native distance 32 before loading
        # the landing pose when the forward cell cannot receive a landing.
        if state.actor_type in (7, 8):
            return 0
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        floor = self.tile(room, column, row)
        if floor.kind in (23, 24):
            return 0
        direction = 1 if state.facing else -1
        ahead = self.tile(room, column + direction, row)
        impassable = {11, 15, 26, 12, 13, 23, 24}
        distance = floor_edge_distance(contact, state.facing)
        if distance > 30 or ahead.kind not in EMPTY_TILES | impassable:
            return 0
        # The DOS clips land closer to the edge before the first low step.
        # Back up only as far as 20 pixels from the edge while chaining a
        # drop. The original landing and crouch step still check the floor.
        clearance = (20 if crouch_drop and floor.kind == 1
                     and ahead.kind in EMPTY_TILES and ahead.room == floor.room else 32)
        return min(0, distance - clearance) * direction

    def fatal_hit_fall_offset(self, room, row, state, record, supporting_column=None):
        # CheckStab 6:5428-54b2 tests the struck pose before loading death.
        # A supported foot can still tip backward over an adjacent empty cell.
        if state.actor_type in (6, 7, 8, 11):
            return None
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = (character_column(contact) if supporting_column is None else supporting_column)
        distance = floor_edge_distance(contact, state.facing)
        if self.tile(room, column, row).kind in EMPTY_TILES:
            return distance - 12
        direction = 1 if state.facing else -1
        if (self.tile(room, column - direction, row).kind in EMPTY_TILES
                and distance >= 6):
            return distance - 12 - TILE_WIDTH
        return None

    def catch_ledge(self, room, row, state, record, harbor=None):
        # Falling 6:011e-0132 / Catch 4:37ca: velocity <60 and feet within
        # [-48,+3) of the lower floor in Falling modes 4/9 (6:011e-0120).
        # Mode3 calls Catch directly; retain its existing upper boundary.
        # Catch 4:3882-3894 extends the
        # 17-pixel look-behind by seven after the toward-ledge release (99).
        if (state.vertical_velocity >= 60 or not -48 <= state.current_y <= 3
                or state.current_y == 3 and state.animation_state in (4, 9)):
            return False
        direction = 1 if state.facing else -1
        trial_x = state.target_x - 17 * direction
        if not state.facing and self.bridge_grab_reach(room):
            # Catch 4:382c-3880: once fatal falls in level five's room 10
            # raise tension level 3 to 40, a left-facing catch tests 25
            # pixels further ahead, except from the room's first three columns.
            reach = trial_x + 25 * direction
            if character_column(floor_contact_x(reach, state.facing, record)) > 2:
                trial_x = reach
        if state.source_sequence_id == 99:
            trial_x -= 7 * direction
        column = character_column(floor_contact_x(trial_x, state.facing, record))
        above = self.tile(room, column, row - 1)
        ahead = self.tile(room, column + direction, row - 1)
        temple = struct.unpack_from('>H', self.level, 0x2186)[0] == 2
        ordinary = (above.room is not None and ahead.room is not None
                    and above.kind in EMPTY_TILES and ahead.kind not in EMPTY_TILES | WALL_TILES
                    # IsLedge 4:3f58-3f6e: the temple's open trap door (space
                    # with bit 0x80, 10:25aa) offers no grip; he just falls.
                    and not (temple and above.foreground & 128)
                    # IsLedge 4:3fa4-3fc0: a shut gate has no left-facing grip.
                    and not (ahead.kind == 4 and not state.facing and not ahead.foreground & 255))
        ship = harbor is not None and harbor.can_grab_ship(room, row, trial_x)
        if not ordinary and not ship:
            return False
        state.target_x = trial_x
        state.current_x = trial_x
        state.current_y = 0
        state.horizontal_velocity = state.vertical_velocity = 0
        return True

    def align_catch(self, room, row, state, record):
        # Catch 4:38da-3928 reloads FRAM after pose 80. Its foot can now
        # cross into the roof tile, requiring the native one-cell correction.
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        offset = floor_edge_distance(contact, state.facing) + 12
        if self.tile(room, column, row - 1).kind not in EMPTY_TILES | WALL_TILES:
            offset -= TILE_WIDTH
        if not state.facing and state.level_kind == 5 and room == 18:
            offset -= 42
        state.target_x += offset * (1 if state.facing else -1)
        state.current_x = state.target_x
        return column

    def align_wall(self, room, row, state, record):
        # CheckFloor -> CODE:4 3982: put the supporting foot out of a wall.
        contact = floor_contact_x(state.target_x, state.facing, record)
        column = character_column(contact)
        tile = self.tile(room, column, row)
        if (tile.room is None or tile.kind not in WALL_TILES
                or state.sequence_mode == 4 or state.actor_type == 11
                or tile.kind == CREVICE_TILE and PRONE_FRAMES[0] <= state.action <= PRONE_FRAMES[1]):
            # 4:35e6-35fa and 4:5830-5842: a prone body may lie in a crevice.
            return tile
        direction = 1 if state.facing else -1
        distance = floor_edge_distance(contact, state.facing)
        ahead = self.tile(room, column + direction, row)
        offset = distance - 51 if distance >= 18 or ahead.kind in WALL_TILES else distance + 18
        state.target_x += offset * direction
        state.current_x = state.target_x
        return self.tile(room, character_column(floor_contact_x(
            state.target_x, state.facing, record)), row)

    def rock_correction(self, room, new_x, bounds, old_bounds, facing, row, state):
        """A sliding rock's side in CheckBarr 4:4e34/CheckCollide1 4:54da:
        (side, X corrected by Collide's argument), or None."""
        if (row is None or state is None or self.caverns is None
                or struct.unpack_from('>H', self.level, 0x2186)[0] != 2):
            return None
        rocks = self.caverns.rocks
        here = rocks.record(room + 1, row)
        if here is None or state.sequence_mode == 4:
            # 4:4e6e-4e86: a pinned Prince gets no collision banks at all.
            return None
        # 4:54dc-54fa: no decision in these states and poses.
        if state.animation_state in (2, 6) or 135 <= state.action < 145:
            return None
        left, top, right, bottom = bounds
        width = right + 1 - left
        hit = rocks.contact(self.level, room + 1, row, (native_x(left), native_x(right + 1)),
                            (native_x(old_bounds[0]), native_x(old_bounds[2] + 1)),
                            state.facing, width)
        if hit is None:
            return None
        side, face, edge = hit
        # 4:5586-5596, 4:551e-552a: unarmed, the side behind the body is free.
        if facing == (0 if side == -1 else 1):
            return None
        column = character_column(scene_x(face))
        tile = self.tile(room, column, row)
        height = bottom - top + 1
        # CheckCollide 4:5654: the cell under the face can still admit him.
        if (tile.kind == 10
                or tile.kind == CREVICE_TILE and height <= 34 and tile.foreground & 3 != 3
                or tile.kind == 4 and not stone_gate_blocks(tile.foreground, bounds, state)
                or tile.kind == 12 and not (height > 48 and 3 <= tile.foreground & 0x1f <= 15)):
            return None
        # 4:541a/547c: a barrier in that cell wins over the rock's own face.
        barrier = {2: 4, 20: 4, 25: 4, 4: 1, 12: 6,
                   CREVICE_TILE: 2 if height <= 34 else 4}.get(tile.kind)
        if barrier is not None:
            left_offset, right_offset = BARRIER_OFFSETS[barrier]
            cell = column * TILE_WIDTH
            edge = native_x(cell + 22 + left_offset if side == -1
                            else cell + 72 - right_offset)
        return side, new_x + scene_x(edge) - (right + 1 if side == -1 else left)

    def gate_passage_history(self, room, row, bounds, old_bounds, previous, state, armed=False):
        """Retain admission through an open gate until the body clears it.

        A closing gate must not turn a pose change into a new front crossing.
        Cold overlaps with an already closed gate still need port recovery.
        """
        if armed or state.actor_type not in (0, None):
            return ()
        environment = struct.unpack_from('>H', self.level, 0x2186)[0]
        if environment not in (2, 4):
            return ()
        retained = set()
        for column in range(-2, 12):
            tile = self.tile(room, column, row)
            if tile.kind != 4 or tile.room is None or self.throne_gate(tile.room, tile):
                continue
            left, right = column * TILE_WIDTH + 62, column * TILE_WIDTH + 72
            overlapping = [body for body in (bounds, old_bounds or bounds)
                           if body[0] < right and left < body[2] + 1]
            key = tile.room, tile.row * 10 + tile.column
            # Inspect physical clearance, not SEQS68's contact exemption.
            if overlapping and (key in previous or (
                    bounds in overlapping and not stone_gate_blocks(tile.foreground, bounds))):
                retained.add(key)
        return tuple(sorted(retained))

    def at_floor_wall(self, room, row, edge, facing):
        """Match a corrected front edge to a type-20 wall beside a floor."""
        left_offset, right_offset = BARRIER_OFFSETS[4]
        origin = edge - (22 + left_offset if facing else 72 - right_offset)
        column, remainder = divmod(origin, TILE_WIDTH)
        if remainder or self.tile(room, column, row).kind != 20:
            return False
        floor = self.tile(room, column - 1 if facing else column + 1, row)
        # Plain floor, pillars, plates and rubble. A loose slab can give
        # way before the rise finishes and needs the original fall pose.
        return floor.room is not None and floor.kind in (1, 3, 5, 6, 14)

    def wall_correction(self, room, old_x, new_x, bounds, old_bounds=None, facing=None,
                        physical_row=None, state=None, *, gate_passages=()):
        left, top, right, bottom = bounds
        delta = new_x - old_x
        if old_bounds is None:
            old_bounds = (left - delta, top, right - delta, bottom)
        rock = self.rock_correction(room, new_x, bounds, old_bounds, facing, physical_row, state)
        wall = self.tile_correction(room, delta, new_x, bounds, old_bounds, facing,
                                    physical_row, state, gate_passages=gate_passages)
        if rock is None:
            return wall
        # CheckBarr 4:4f7a-4fc4 keeps the smallest column of a side, and
        # CheckCollide1 4:54fc lets the left faces decide before the right.
        side, rock = rock
        if wall == new_x or side == -1 and wall > new_x:
            return rock
        return wall if side == 0 and wall < new_x else min(wall, rock)

    def tile_correction(self, room, delta, new_x, bounds, old_bounds, facing, physical_row, state,
                        *, solid_only=False, gate_passages=()):
        left, top, right, bottom = bounds
        old_left, _, old_right, _ = old_bounds
        if not delta and (old_left, old_right) == (left, right):
            return new_x
        corrected = new_x
        # CheckBarr's current-row buffer and CheckCollide1 (4:55fc-562e)
        # use the physical floor row, not every row overlapped by the art.
        rows = (range(character_row(top), character_row(bottom) + 1)
                if physical_row is None else (physical_row,))
        for row in rows:
            # A drawn sword can delay CutChar until the body is two cells
            # beyond the camera edge. Keep those linked-room barriers in
            # the sweep, notably the throne grille during armed retreat.
            for col in range(-2, 12):
                tile = self.tile(room, col, row)
                if solid_only and tile.kind not in WALL_TILES:
                    continue
                # CheckCollide 4:5688 asks 4:5b0e: the exit passes at phase 19.
                desert_exit = (tile.kind == 4 and self.desert is not None
                               and self.gate_collides(tile, bounds, state))
                stone_gate = (tile.kind == 4 and struct.unpack_from('>H', self.level, 0x2186)[0] == 3
                              and (state is None or state.actor_type != 11)
                              and stone_gate_blocks(tile.foreground, bounds, state))
                throne_gate = self.throne_gate(room, tile)
                # The temple's gates (environment 2) take the same type-1
                # barrier and 4:5b0e admission as the ruins' (CheckCollide1
                # 4:54da with the temple sweep 4:536a).
                ruins_gate = (tile.kind == 4 and not throne_gate
                              and struct.unpack_from('>H', self.level, 0x2186)[0] in (2, 4)
                              and (state is None or state.actor_type != 11)
                              and stone_gate_blocks(tile.foreground, bounds, state))
                # CheckCollide 4:5674/5c76: an extended scythe (ScytheBlade-
                # Extended 5:5fa0, phase 3-15) stops a body taller than 48;
                # actors 1/7/8/11 pass. GetBarrCode gives it barrier 6.
                scythe = (tile.kind == 12 and 3 <= tile.foreground & 0x1f <= 15
                          and bottom - top + 1 > 48
                          and (state is None or state.actor_type not in (1, 7, 8, 11)))
                if scythe and state is not None and state.actor_type == 2 and state.level_kind == 2:
                    # FrameAdv 2:65f6 uses EnemyCollide for temple guards,
                    # which never admits a scythe. Keep wall/gate safeguards,
                    # but do not turn wounds/turns into bumps out of the trap.
                    scythe = False
                if (tile.kind not in WALL_TILES and not desert_exit and not stone_gate
                        and not ruins_gate and not throne_gate and not scythe):
                    continue
                if tile.kind == 43:
                    # IsWall, but GetBarrCode gives it no barrier (4:536a).
                    continue
                if (tile.kind == CREVICE_TILE and bottom - top + 1 <= 34 and tile.foreground & 3 != 3
                        and (state is None or state.actor_type not in (7, 8))):
                    # CheckCollide 4:5ade-5b0a: a body at most 34 pixels high
                    # passes an open crevice; only the heads still collide.
                    continue
                # GetLeftBarr/GetRightBarr, code 4, DATA c9e0/c9f2[barrier].
                barrier = (5 if stone_gate else 1 if desert_exit or ruins_gate else 8 if throne_gate else
                           6 if scythe else 2 if tile.kind == 7 and bottom - top + 1 <= 34 else 4)
                # Tile 2's extended barrier (type 3) exists only while
                # DoStepFwd queries clearance with c944 set, not in Collide.
                left_offset, right_offset = BARRIER_OFFSETS[barrier]
                wall_left = col * TILE_WIDTH + 22 + left_offset
                wall_right = col * TILE_WIDTH + 72 - right_offset
                if desert_exit and col == 0:
                    standing = state is not None and (state.source_sequence_id in (14, 28)
                                                      or 29 <= state.source_sequence_id <= 42)
                    lip = self.desert_door_lip(room, row, standing=standing)
                    if lip is not None:
                        if state is not None and state.source_sequence_id in (1, 200, 201, 202):
                            # The running arm can pass above the base. Only
                            # reserve the six pixels the braking toe reaches
                            # in pose 53, so pose 7 can plant on the shore.
                            lip -= max(0, new_x - 6 - left)
                        wall_right = max(wall_right, lip)
                # CheckBarr 4:4f8a-4fb4 only raises a gate side collision
                # when that edge's mask changes. Already underneath it,
                # leave crouching/crushing to CheckGateForKid instead.
                native_gate = ((desert_exit or ruins_gate) and state is not None and state.actor_type in (0, None)
                               and (state.source_sequence_id in (14, 28)
                                    or ruins_gate and facing is not None
                                    and ((tile.room, tile.row * 10 + tile.column) in gate_passages
                                         or state.source_sequence_id == 1
                                         and struct.unpack_from('>H', self.level, 0x2186)[0] == 2)))
                # CheckBarr 4:4f8a-4fb4 compares side-overlap bits with the
                # previous sample. Widening beneath an already-overlapped
                # gate is not a fresh contact during the unarmed jump. A
                # gate that admitted the body before closing must not create
                # a front collision from its trailing arm or stopping pose.
                # Cold overlaps retain the port's recovery below.
                if stone_gate or native_gate:
                    if facing != 0 and old_right + 1 <= wall_left < right + 1:
                        corrected = min(corrected, new_x + wall_left - right - 1)
                    elif facing != 1 and left < wall_right <= old_left:
                        corrected = max(corrected, new_x + wall_right - left)
                    continue
                # A landing/foot alignment may already overlap the barrier.
                # Keep outward recovery legal, but do not require a clean
                # previous edge before stopping further inward movement.
                if facing != 0 and right > old_right and old_left < wall_left <= right:
                    corrected = min(corrected, new_x + wall_left - right - 1)
                # GetColDetData 4:53c4 uses wall_right > char_left.
                # Equal edges are touching, not a wall collision.
                elif facing != 1 and left < old_left and left < wall_right < old_right:
                    corrected = max(corrected, new_x + wall_right - left)
        return corrected


@dataclass
class TerrainMotion:
    room: int
    row: int
    falling: bool = False
    dead: bool = False
    smooth_landing: bool = False
    scream_played: bool = False
    hit_fall: bool = False
    sinking: bool = False
    lava_landing: bool = False
    gate_contact_bounds: tuple[int, int, tuple[int, int, int, int], tuple[int, int, int, int]] | None = None
    # The native working actor entered room zero below the visible room.
    # Keep camera-space Y here; Cut has rebased the native Y by -360.
    void_fall: bool = False
    # Resolved (room, cell) identities admitted before a gate closes.
    # Per actor, retained through a pose/room change and optional in old saves.
    gate_passages: tuple[tuple[int, int], ...] = ()
    # CheckPress and the rooftop hard-landing checkpoint see the incoming foot.
    landing_pressure: tuple[int, int] | None = None
    # Used by a soft landing after the room has already cut down.
    fall_crossed_down: bool = False
    temple_hanging_cut_delay: int = 0
    # None outside a stationary crouch. Zero arms its rise, then
    # positive values count pixels of the standing bump still to travel.
    rise_backoff: int | None = None


@dataclass(frozen=True)
class TerrainEvent:
    kind: str
    damage: int = 0
    death_method: int | None = None
    impact: bool = True


class RooftopPhysics:
    def __init__(self, level_map, frames=None):
        self.map = level_map
        self.frames = frames
        # The Prince's held horizontal input (-1 left, 1 right), set by the host.
        self.held_direction = 0

    @staticmethod
    def select(runtime, sequence):
        runtime.state.select(sequence)
        runtime.next_frame()

    @staticmethod
    def back_off_during_rise(motion, state, x):
        # Spend SEQS 47's 16-pixel retreat over the remaining SEQS 49
        # poses. Reserve the usual eight-pixel step back on pose 116.
        remaining = motion.rise_backoff
        if state.action < 116:
            step = ceil((remaining - 8) / (116 - state.action))
        elif state.action == 116:
            step = remaining
        else:
            step = ceil(remaining / (120 - state.action))
        motion.rise_backoff -= step
        return x - step if state.facing else x + step

    def cut_horizontal(self, motion, state, bounds):
        if motion.void_fall:
            return False
        left, _top, right, _bottom = bounds
        if motion.falling:
            # CutChar (6:49ce) handles leaving below the viewport BEFORE X.
            # With no lower link it waits until Y >= 440 + sprite height.
            height = _bottom - _top + 1
            margin = height if self.map.neighbor(motion.room, "down") is None else 0
            if floor_y(motion.row) + state.current_y >= DOWN_CUT_Y + margin:
                return False
        # CODE:6 4a26-4a62 excludes these poses before testing either side.
        action = state.action
        # Host repeat can restart SEQS 57 at its final ready pose 158 before
        # reaching native cut-eligible idle 170. Let this completed Prince
        # retreat cut too, so repeated Backward cannot starve the camera.
        # This is a port input accommodation; the native bounds stay below.
        completed_retreat = (action == 158 and state.source_sequence_id == 57
                             and state.animation_state == 1 and state.actor_type == 0)
        if (110 <= action <= 119 or (135 <= action < 163 and not completed_retreat)
                or 166 <= action < 169 or state.animation_state == 7):
            return False
        # CutChar, CODE:6 0x4a72/0x4aee/0x4b6c/0x4bc6, scene X = native X - 207.
        # ca8e is LEFT and ca8c is the exclusive RIGHT edge, not vice versa.
        right += 1
        direction = None
        if (left <= -16 if not state.facing else right <= -1):
            direction = "left"
        elif (left >= 510 if not state.facing else right >= 525):
            direction = "right"
        if direction is None:
            return False
        # DesertFunc, rather than CutChar, owns the cave exit and the
        # far-right shore. Their extra LEVL rooms are not camera targets.
        if state.level_kind == 1 and ((motion.room == 0 and direction == "left")
                                     or (motion.room == 2 and direction == "right")):
            return False
        # CutChar 6:4c26-4c48 keeps native room 15 visible on its right exit.
        # RoofMakeWaterTestRect handles the offscreen death separately.
        if direction == "right" and motion.room == 14 and state.level_kind == 5:
            return False
        # CutChar 6:4c50-4c6c: in the final tower (environment 6) native
        # room 3 refuses its right exit, so the Prince never reaches room 9
        # and bumps against its wall column from room 3's view.
        if direction == "right" and motion.room == 2 and state.level_kind == 6:
            return False
        room = self.map.neighbor(motion.room, direction)
        if room is None:
            return False
        if motion.falling:
            # CODE:6 4dac checks the neighbor's entry tile; pose 102 uses row-1.
            row = motion.row - int(state.action == 102)
            if 0 <= row < 3:
                tile = self.map.tile(room, 0 if direction == "right" else 9, row)
                if tile.kind in WALL_TILES and tile.kind != 7:
                    return False
        dx = ROOM_WIDTH if direction == "left" else -ROOM_WIDTH
        state.current_x += dx
        state.target_x += dx
        motion.room = room
        return True

    def horse_leap(self, motion, state, bounds):
        """CutChar 6:4a68-4ad6: leaving level nine's native room 8 (port 7)
        to the left on its top row in running-jump pose 41 ends the level
        (a5-0x4f92 + 1) instead of cutting; CheckPlayNIS(9, 10) shows NIS 2."""
        if (motion.void_fall or motion.falling or state.facing or state.action != 41
                or state.actor_type not in (0, None) or state.animation_state == 7):
            return False
        level_number = struct.unpack_from('>H', self.map.level, 0x218a)[0]
        # -0x3572 (drawn left, native X) <= 191 is scene X <= -16.
        return level_number == 9 and motion.room == 7 and motion.row == 0 and bounds[0] <= -16

    def cut_up(self, motion, state):
        if motion.void_fall:
            return False
        # CutChar 6:4994-49ca tests the floor-relative actor Y, not the
        # sprite top. Falling modes 3/4/5 must not select an upper room.
        absolute_y = floor_y(motion.row) + state.current_y
        level_number = struct.unpack_from('>H', self.map.level, 0x218a)[0]
        if (absolute_y >= 19 or state.animation_state in (3, 4, 5)
                or state.source_sequence_id == 70
                or (level_number == 5 and motion.room == 2)):
            return False
        room = self.map.neighbor(motion.room, "up")
        if room is None:
            return False
        motion.room = room
        # Player Cut 6:48da-48ea adds 360 and recomputes GetRow.
        absolute_y += 3 * TILE_HEIGHT
        motion.row = character_row(absolute_y)
        state.current_y = absolute_y - floor_y(motion.row)
        return True

    def cut_down(self, motion, state, bounds=None):
        # CutChar 6:49ce-4a22 selects down at Y >= 440; the player
        # rebase at 6:48f2 subtracts 360, unlike the NPC Cut's 365.
        absolute_y = floor_y(motion.row) + state.current_y
        if (motion.void_fall or absolute_y < DOWN_CUT_Y or state.source_sequence_id == 70
                or not self.map.allows_down_cut(motion.room, state.actor_type)):
            return False
        room = self.map.neighbor(motion.room, "down")
        if room is None:
            # CutChar6:49ee-4a02 waits for the body to leave, then Cut
            # 6:4890/48f2 enters native room0 and subtracts360 even without
            # a lower room. Rooftop/water deaths have their own Move path.
            height = bounds[3] - bounds[1] + 1 if bounds is not None else 0
            if (motion.falling and state.level_kind != 5
                    and absolute_y >= DOWN_CUT_Y + height):
                motion.void_fall = True
            return False
        motion.fall_crossed_down = motion.falling
        motion.smooth_landing = (motion.room == 11 and room == 14
                                 and state.actor_type == 0 and state.level_kind == 5)
        motion.room = room
        absolute_y -= 3 * TILE_HEIGHT
        motion.row = character_row(absolute_y)
        state.current_y = absolute_y - floor_y(motion.row)
        return True

    def start_fall(self, motion, runtime, sword_drawn=False):
        motion.fall_crossed_down = False
        state = runtime.state
        contact = (floor_contact_x(state.target_x, state.facing, self.frames[state.action])
                   if self.frames is not None else state.target_x)
        # Retain the cause across SEQS links into the shared free-fall loop.
        motion.hit_fall = state.source_sequence_id in (74, 94, 183)
        if self.falls_back(motion, state, sword_drawn):
            # StartFall 4:4cb6 skips the pose table (and its +24) for SEQS:198.
            sequence = 198
        else:
            # StartFall, CODE:4 0x4cbe-0x4d90, ordinary unarmed rooftop subset.
            sequence = {9: 7, 13: 19, 26: 18, 44: 21}.get(state.action, 7)
            if state.action == 81:
                state.current_y += 24
            elif 81 < state.action < 86:
                sequence = 19
            elif 150 <= state.action < 180:
                if state.actor_type == 2:
                    sequence = 83 if state.source_sequence_id in (86, 67, 108, 94) else 82
                else:
                    sequence = 95 if state.action == 153 or state.source_sequence_id in (56, 94) else 81
            elif state.actor_type == 2 and state.sequence_id == 100:
                sequence = 186
        motion.row += 1
        state.current_y -= TILE_HEIGHT
        if self.frames is not None:
            self.map.align_fall(motion.room, motion.row, state, self.frames[state.action])
        if state.level_kind == 1:
            # StartFall 4:4d94-4db2: desert falls select SEQS:27, method 8.
            motion.sinking = True
            motion.falling = False
            motion.hit_fall = False
            if self.map.desert is not None:
                cues = self.map.desert.fall_into_sand(character_column(contact))
                state.sound_events.extend(cues)
            self.select(runtime, 27)
            return
        if (state.actor_type in (0, None) and self.floating()
                and state.source_sequence_id != 228):
            # StartFall 4:4db4-4dc8: a floating Prince falls with SEQS:228.
            sequence = 228
        motion.falling = True
        self.select(runtime, sequence)

    def bridge_room(self, motion, state):
        return (state.actor_type in (0, None) and motion.room == BRIDGE_ROOM
                and struct.unpack_from('>H', self.map.level, 0x218a)[0] == BRIDGE_LEVEL)

    def falls_back(self, motion, state, sword_drawn):
        # StartFall 4:4c4a-4ca4, level five's room 10 only: holding the
        # direction behind the Prince (a5-0x3488, left, when facing right;
        # -0x3486 when facing left) turns him back with SEQS:198, as does a
        # drawn sword facing right once fatal falls raise tension 3 to 20.
        if not self.bridge_room(motion, state):
            return False
        if self.held_direction == (-1 if state.facing else 1):
            return True
        level, tension = bridge_tension(self.map)
        return bool(level == 3 and tension >= 20 and sword_drawn and state.facing)

    def fatal_fall(self, motion, state):
        # SetKidDeathMethod(3) 4:31b4-31d6: a fatal fall while level five's
        # room 10 is on screen adds 5 to tension level 3.
        caverns = getattr(self.map, 'caverns', None)
        if caverns is not None and self.bridge_room(motion, state):
            caverns.bridge.set_tension(3, 5)

    def floating(self):
        caverns = getattr(self.map, 'caverns', None)
        return caverns is not None and caverns.potions.floating

    def rock_supports_tile(self, tile, state, bounds, *, margin=25):
        caverns = getattr(self.map, 'caverns', None)
        if (caverns is None or tile.room is None or bounds is None or state.level_kind != 2
                or state.actor_type != 0 or state.sequence_mode == 13):
            return False
        width = bounds[2] - bounds[0] + 2
        return caverns.rocks.in_cell(self.map.level, tile.room + 1, tile.column, tile.row,
                                    state.facing, width, margin=margin)

    def check_floor(self, motion, runtime, frame_flags, frame_record, sword_drawn=False, *, bounds=None):
        # CheckFloor 4:35ba tests FRAM bit 0x40, including late climb poses.
        if not frame_flags & 0x40:
            return False
        state = runtime.state
        # The caller (5:1240-124c) admits only pose 109 in mode 5.
        # Wait for the crouch rise to return to standing mode before testing
        # the floor under its temporary forward lean.
        if state.animation_state == 5 and 110 <= state.action <= 116:
            return False
        if (state.animation_state == 5 and 50 <= state.action <= 52 and state.level_kind in (2, 3)
                and state.actor_type == 0 and state.sequence_mode != 13):
            return False
        # CheckFloor 4:3638 / RoofClimbingIntoShip 23:12ba: the ship is
        # moving scenery, not a supporting tile in the level map.
        if (state.level_kind == 5 and motion.room == SHIP_ROOM
                and state.source_sequence_id == SHIP_CLIMB_SEQUENCE):
            return False
        contact = (floor_contact_x(state.target_x, state.facing, frame_record)
                   if frame_record is not None else state.target_x)
        tile = self.map.tile(motion.room, character_column(contact), motion.row)
        if frame_record is not None and tile.kind in WALL_TILES:
            tile = self.map.align_wall(motion.room, motion.row, state, frame_record)
        if tile.kind in EMPTY_TILES or (tile.kind == 30 and (tile.foreground & 15) < 2):
            # CheckFloor 4:3640 queries SlideRockInCell with margin 25.
            if self.rock_supports_tile(tile, state, bounds):
                return False
            self.start_fall(motion, runtime, sword_drawn)
            return True
        return False

    def check_gate(self, motion, runtime, bounds, old_bounds, record, alive, sword_drawn,
                   contact_bounds=None, invulnerable=False, *, old_x=None):
        state = runtime.state
        # A Temple Prince still underneath a closing gate as he rises
        # from a landing receives the separate CheckGateForKid response.
        # Preserve the port's admitted passage once the anchor clears.
        temple_human = state.level_kind == 2 and state.sequence_mode != 13 and not sword_drawn
        temple_landing = (temple_human and state.source_sequence_id == 49
                          and 110 <= state.action <= 119)
        temple_climb = temple_human and state.source_sequence_id == 10 and state.action == 141
        temple_crouch = (temple_human and state.source_sequence_id == 50 and state.action == 109
                         and bool(motion.gate_passages))
        temple_gate_contact = temple_landing or temple_climb or temple_crouch
        if (not alive or state.actor_type not in (0, None)
                or (state.level_kind not in (3, 4) and not temple_gate_contact)
                or state.source_sequence_id == 118 or record is None):
            return None
        # CheckBarr 4:4e46/4fce skips the ordinary collision-buffer update
        # during mode 7. CheckGateForKid still reads the last two masks.
        # A turning arm must not create contact that the standing body lacked.
        context = (motion.room, motion.row)
        if temple_gate_contact:
            # This bounded Temple path is not a continuous collision-bank
            # cache. Always use the immediately preceding body sample.
            current_bounds = bounds if contact_bounds is None else contact_bounds[0]
            contact_bounds = (current_bounds, old_bounds or bounds)
        elif state.animation_state == 7:
            cached = motion.gate_contact_bounds
            if cached is None or cached[:2] != context:
                cached = (*context, old_bounds or bounds, old_bounds or bounds)
                motion.gate_contact_bounds = cached
            contact_bounds = cached[2:]
        else:
            contact_bounds = contact_bounds or (bounds, old_bounds or bounds)
            motion.gate_contact_bounds = (*context, *contact_bounds)
        gate = self.map.nearby_gate(motion.room, motion.row, state, record, behind_first=True)
        if gate is None:
            return None
        tile, column = gate
        # 4:6124-6138 checks ReadCell's resolved room, not the actor's room.
        # The throne bars can still be read across the room21 -> room9 link
        # after a rear sword bump; they must not force a sheathing crouch.
        if self.map.throne_gate(tile.room if tile.room is not None else motion.room, tile):
            return None
        left = column * TILE_WIDTH + (40 if state.level_kind == 3 else 62)
        right = column * TILE_WIDTH + 72
        # Limit the Temple soft response to active contact during the
        # recovery. A landing already past the gate keeps its passage.
        if temple_landing and (not tile.foreground or not left <= state.target_x < right):
            return None
        key = tile.room, tile.row * 10 + tile.column
        if ((temple_climb and not (tile.foreground & 255))
                or (temple_crouch and key not in motion.gate_passages)):
            return None
        # CheckGateForKid 4:613c-616e requires both CheckBarr masks to be
        # 0xff: overlap on the previous frame as well as this one.
        if (not all(body[0] < right and left < body[2] + 1
                    for body in contact_bounds)
                or not stone_gate_blocks(tile.foreground, bounds, state)):
            return None
        grounded_cavern = (state.level_kind == 3 and not sword_drawn
                           and not motion.falling and state.current_y == 0)
        if grounded_cavern:
            clearance = state.target_x - right if state.facing else left - state.target_x
            reach = None
            if state.source_sequence_id == 4:
                reach = RUN_JUMP_GATE_REAR_REACH.get(state.action)
            elif state.source_sequence_id in (14, 28) and 71 <= state.action <= 74:
                # The arm swing may overlap if the entire takeoff pose fits.
                reach = VERTICAL_JUMP_GATE_REAR_REACH
            elif state.source_sequence_id in (1, 13, 43, 200, 201, 202):
                # A run out of a standing turn keeps 43 selected as it links into 1.
                rear_overlap = right - bounds[0] if state.facing else bounds[2] + 1 - left
                if 0 < rear_overlap <= 4:
                    return None
                reach = run_gate_rear_reach(state, tile.foreground, bounds)
            if reach is not None and clearance >= reach:
                return None
        if state.action != 109 and tile.foreground and not sword_drawn:
            if state.source_sequence_id == 50:
                return None
            # JumpSeq here does not run AnimChar until the next update.
            distance = self.map.step_boundary(motion.room, motion.row, state, record, bounds).clearance
            if distance < 25:
                state.target_x += (distance - 25) * (1 if state.facing else -1)
            # Takeoff alignment and crouch backoff can compound. If they
            # would pull the runner back under a gate already behind him,
            # keep the crouch on the last grounded position.
            if (grounded_cavern and state.source_sequence_id == 4 and 34 <= state.action <= 39
                    and old_x is not None
                    and (state.target_x < right <= old_x if state.facing else old_x <= left < state.target_x)):
                state.target_x = old_x
            # Interrupting a jump skips its remaining relative Y steps.
            # SEQS 50 and the rise never lower the feet back to the floor.
            if not motion.falling and state.sequence_id in (3, 4, 28) and state.current_y < 0:
                state.current_y = 0
            state.select(50)
            if temple_climb:
                # The crouch already owns the response. Retain the passage
                # through its first poses so the wall sweep cannot bump him again.
                motion.gate_passages = tuple(sorted({*motion.gate_passages, key}))
            state.current_x = state.target_x
            motion.falling = False
            return TerrainEvent("gate")
        if state.level_kind == 3 and tile.foreground & 255 and not sword_drawn and not invulnerable:
            # CrushedByGate 6:2ac8 chooses SEQS:118 and removes 100 life.
            state.select(118)
            motion.dead, motion.falling = True, False
            return TerrainEvent("death", death_method=0)
        # A crouching Prince, a fully closed gate or an armed contact can
        # reach the ejection to the nearer side.
        # In the Temple crouch, 4:5d56–5d6a supplies the collision edge
        # one pixel beyond the tight drawing rectangle to 4:6202.
        right_edge = bounds[2] + (2 if temple_crouch else 1)
        front = left - right_edge if state.facing else bounds[0] - right
        back = bounds[0] - right if state.facing else left - right_edge
        offset = -(abs(front) + 3) if abs(front) < abs(back) else abs(back)
        state.target_x += offset * (1 if state.facing else -1)
        state.current_x = state.target_x
        return TerrainEvent("gate")

    def advance(self, motion, runtime, old_x, bounds, sword_drawn=False, protected=False,
                frame_flags=0x40, frame_record=None, bounds_for_state=None, cut_enabled=True,
                alive=True, old_bounds=None, catch_ledge=None, collision_bounds_for_state=None,
                invulnerable=False, native_alive=None, barriers=True, crouch_held=False,
                tumble_below_floor=False):
        state = runtime.state
        # A landing (SEQS 17) also passes through pose 109 and SEQS 49.
        # Only a completed SEQS 50 crouch can start the wall recovery.
        grounded_prince = (state.actor_type == 0 and state.sequence_mode != 13 and not sword_drawn
                           and not motion.falling and state.current_y == 0 and alive
                           and barriers and not protected and not motion.void_fall)
        lowering = grounded_prince and state.source_sequence_id == 50 and 107 <= state.action <= 109
        rising = (grounded_prince and motion.rise_backoff is not None
                  and state.source_sequence_id == 49 and 110 <= state.action <= 119)
        if lowering and state.action == 109:
            motion.rise_backoff = 0
        elif not rising:
            motion.rise_backoff = None
        elif motion.rise_backoff:
            # Replace the forward lean before sampling barriers and gates.
            x = self.back_off_during_rise(motion, state, old_x)
            dx = x - state.target_x
            state.current_x = state.target_x = x
            bounds = (bounds[0] + dx, bounds[1], bounds[2] + dx, bounds[3])
        # The transformed Kid still uses CutChar, including its vertical cuts.
        shadow = state.actor_type == 1 and state.level_kind in (2, 6) and cut_enabled
        player_room_cuts = state.actor_type in (0, None) or shadow
        ruins_player = state.level_kind == 4 and state.actor_type == 0
        recent_temple_cut = motion.temple_hanging_cut_delay > 0
        if recent_temple_cut:
            motion.temple_hanging_cut_delay -= 1
        motion.landing_pressure = None
        if motion.dead:
            motion.gate_passages = ()
            return ()

        if protected:
            motion.gate_passages = self.map.gate_passage_history(
                motion.room, motion.row, bounds, old_bounds, motion.gate_passages,
                state, sword_drawn)
            # Hanging poses have no floor flag. Late climb poses do, and a
            # disappearing slab must interrupt them before their idle link.
            if frame_record is not None:
                frame_flags = frame_record.aux
            if self.check_floor(motion, runtime, frame_flags, frame_record, sword_drawn):
                return (TerrainEvent("fall"),)
            gate = self.check_gate(motion, runtime, bounds, old_bounds, frame_record, alive, sword_drawn,
                                   invulnerable=invulnerable)
            if gate is not None:
                return (gate,)
            if cut_enabled and player_room_cuts:
                # CutAllOpponents 6:4382 waits two updates after drawing
                # a room. The Temple Prince can then cut while hanging.
                hanging_cut = (not recent_temple_cut and state.level_kind == 2
                               and state.actor_type == 0 and state.sequence_mode != 13
                               and state.animation_state == 2)
                if self.cut_up(motion, state):
                    return (TerrainEvent("room"),)
                if hanging_cut:
                    edges = collision_bounds_for_state() if collision_bounds_for_state else bounds
                    if self.cut_horizontal(motion, state, edges):
                        return (TerrainEvent("room"),)
                if self.cut_down(motion, state, bounds):
                    return (TerrainEvent("room"),)
            return ()
        if motion.sinking:
            motion.gate_passages = ()
            # SEQS:27 owns every displacement; ordinary gravity must not run.
            if state.action == 185:
                motion.sinking = False
                motion.dead = True
                return (TerrainEvent("death", death_method=8),)
            return ()
        if not motion.falling:
            motion.scream_played = False
            motion.fall_crossed_down = False
        landing_recovery = state.sequence_id in (17, 20, 117, 212, 49)
        if not motion.falling and not landing_recovery:
            motion.smooth_landing = False
        events = []
        if state.actor_type == 2 and state.level_kind in (2, 5) and state.animation_state == 9:
            # FrameAdv 2:65ee-6664 skips floors, barriers and room cuts.
            rooftop = state.level_kind == 5
            floating = not rooftop and self.floating()
            acceleration, max_speed = (2, 8) if floating else (GRAVITY, MAX_FALL_SPEED)
            if floating or state.vertical_velocity < max_speed:
                state.vertical_velocity = min(max_speed, state.vertical_velocity + acceleration)
            absolute_y = floor_y(motion.row) + state.current_y
            if absolute_y < 3650:  # MoveChar 4:3466 guards the Y addition.
                absolute_y += state.vertical_velocity
            void_limited = rooftop or tumble_below_floor
            y = min(absolute_y, VOID_DEATH_Y) if void_limited else absolute_y
            if not tumble_below_floor:
                # A linked room allows MoveChar to keep falling in place.
                # Store depth beyond the offscreen row in the Y offset so
                # the actor's row stays in the ordinary saved-state range.
                motion.row = character_row(min(y, VOID_DEATH_Y))
            state.current_y = y - floor_y(motion.row)
            state.current_x = state.target_x
            motion.falling = True
            if void_limited and absolute_y > VOID_DEATH_Y:
                state.vertical_velocity = 0
                state.animation_state = 1
                if rooftop and motion.room in WATER_ROOMS:
                    # Move 4:36ae-36ec leaves the harbor death to RoofWatchOpps.
                    return ()
                state.action = 185
                motion.dead = True
                if rooftop:
                    # Keep the rooftop void-death presentation. In the temple,
                    # 4:374a-3776 sets the pose directly with no sound request.
                    state.horizontal_velocity = 0
                    state.selected_sequence_id = 22
                    state.sequence_id, state.cursor = 22, len(runtime.sequences[22]) - 1
                    state.sound_events.append(7)
                return (TerrainEvent("death"),)
            return ()
        if motion.falling:
            before_x, before_y = state.target_x, state.current_y
            # Move, CODE:4 0x341a/0x3464: add gravity once per simulation frame.
            floating = self.floating()
            if state.animation_state in (4, 9):
                if floating:
                    # 4:342c-3444: the global float timer slows every faller.
                    state.vertical_velocity = min(8, state.vertical_velocity + 2)
                elif state.vertical_velocity < MAX_FALL_SPEED:
                    state.vertical_velocity = min(MAX_FALL_SPEED, state.vertical_velocity + GRAVITY)
                if state.animation_state == 4:
                    # 4:34b2-34ca halves the floating Prince's horizontal step.
                    step = (state.horizontal_velocity >> 1 if floating and state.actor_type in (0, None)
                            else state.horizontal_velocity)
                    state.target_x += step * (1 if state.facing else -1)
            state.current_y += state.vertical_velocity
            # NPC FrameAdv 2:65da/65de runs Move before CheckFloor 2:65fe
            # -> Falling 6:00ae-00f2. Test the updated velocity: using the
            # previous one delays room 9's scream until the impact cancels it.
            if (state.actor_type == 2 and 59 <= state.vertical_velocity <= 63
                    and not motion.scream_played):
                motion.scream_played = True
                state.sound_events.append(30)
                # Falling 6:00ee-00f0 writes 64 after Move. Gravity keeps it
                # on later steps (4:3446-344e).
                state.vertical_velocity = 64
            if bounds_for_state is not None:
                bounds = bounds_for_state()
            else:
                dx, dy = state.target_x - before_x, state.current_y - before_y
                bounds = (bounds[0] + dx, bounds[1] + dy, bounds[2] + dx, bounds[3] + dy)
        # CheckBarr (4:4e46-4e60) bypasses selected SEQS:70/78, not
        # previous poses. JumpSeq writes this ID to A5-0x502e (6:0032).
        # CheckCollide1 (4:551a/5586) checks a rear barrier only with the sword drawn.
        collision_facing = None if sword_drawn else state.facing
        collision_bounds = (collision_bounds_for_state() if collision_bounds_for_state is not None
                            else bounds)
        jump_cut_bounds = None
        response_wall_shift = 0
        motion.gate_passages = self.map.gate_passage_history(
            motion.room, motion.row, collision_bounds, old_bounds, motion.gate_passages,
            state, sword_drawn)
        # CheckBarr samples before Collide displaces/reloads the actor.
        # Its previous bank is the previous sample, not the corrected pose.
        cached = motion.gate_contact_bounds
        gate_contact = (collision_bounds,
                        cached[2] if cached is not None and cached[:2] == (motion.room, motion.row)
                        else old_bounds or collision_bounds)
        # DoKidEngarde reserves room before the first SEQS55 pose. CheckBarr
        # compares with the preceding frame's bank, before that displacement;
        # bounds sampled after the reservation can already be beyond a gate.
        wall_old_bounds = (gate_contact[1] if state.level_kind in (3, 4)
                           and state.source_sequence_id == 55 and state.action == 207
                           else old_bounds)
        # FrameAdv 2:65f6: an armed opponent in animation state 1 meets
        # barriers only through EnemyCollide 4:62b0, not CheckBarr/Collide.
        # Other opponent states keep the port's swept wall correction.
        native_alive = alive if native_alive is None else native_alive
        enemy_record = self.frames.get(state.action) if isinstance(self.frames, dict) else None
        enemy = (state.actor_type not in (0, 1, None, 7, 8) and enemy_record is not None
                 and not motion.void_fall and state.animation_state == 1 and sword_drawn
                 and native_alive)
        if enemy:
            response = self.map.enemy_collide(motion.room, motion.row, state, enemy_record,
                                              collision_bounds, alive=native_alive,
                                              armed=sword_drawn)
            if response is not None:
                state.target_x += response[0]
                state.current_x = state.target_x
                # JumpSeq 6:0006, AnimChar 4:2c0c and LoadFrame 4:2a72.
                self.select(runtime, response[1])
                if bounds_for_state is not None:
                    bounds = bounds_for_state()
                else:
                    bounds = (bounds[0] + response[0], bounds[1], bounds[2] + response[0], bounds[3])
                collision_bounds = (collision_bounds_for_state()
                                    if collision_bounds_for_state is not None else bounds)
                events.append(TerrainEvent("wall"))
        if (state.actor_type not in (0, 1, None, 7, 8) and enemy_record is not None
                and not motion.void_fall and native_alive):
            # CheckGateForOpp 4:5ffc (FrameAdv 2:65fa): out of a blocking gate.
            push = self.map.gate_for_opp(motion.room, motion.row, state, enemy_record,
                                         collision_bounds, alive=native_alive)
            if push:
                state.target_x += push
                state.current_x = state.target_x
                bounds = (bounds[0] + push, bounds[1], bounds[2] + push, bounds[3])
                collision_bounds = (collision_bounds[0] + push, collision_bounds[1],
                                    collision_bounds[2] + push, collision_bounds[3])
        # Collide 4:5740-5746 returns before displacement or bump selection
        # for a dead actor. A death pose must never become a live wall bump.
        # barriers=False: an opponent whose only native wall contact is
        # EnemyCollide, while that routine exits for him (unarmed), meets no
        # wall at all; the port's swept correction is not applied to him.
        corrected = (state.target_x if not barriers or enemy or motion.void_fall or not alive
                     or state.animation_state == 7
                     or state.source_sequence_id in (70, 78) else
                     self.map.wall_correction(motion.room, old_x, state.target_x,
                                              collision_bounds, wall_old_bounds, collision_facing,
                                              physical_row=motion.row, state=state,
                                              gate_passages=motion.gate_passages))
        if corrected != state.target_x:
            cavern_prince = state.level_kind == 3 and state.actor_type == 0 and not sword_drawn
            vertical_jump_response = (wall_old_bounds is not None and state.actor_type in (0, None)
                                      and not sword_drawn and state.source_sequence_id in (14, 28))
            if vertical_jump_response:
                # A wider pose can meet a gate in front while a wall touches
                # the preceding body behind. Do not push that body through
                # the rear wall to make the wider pose fit; still play Collide's
                # response even when the safe displacement is zero.
                shift = corrected - old_x
                translated = (wall_old_bounds[0] + shift, wall_old_bounds[1],
                              wall_old_bounds[2] + shift, wall_old_bounds[3])
                corrected = self.map.tile_correction(
                    motion.room, shift, corrected, translated, wall_old_bounds,
                    None, motion.row, state, solid_only=True)
            if (motion.falling and state.level_kind in (3, 4) and state.actor_type == 0
                    and state.animation_state == 4 and not sword_drawn):
                record = self.frames[state.action] if self.frames is not None else frame_record
                if record is not None:
                    foot = floor_contact_x(corrected, state.facing, record)
                    if not self.map.supports(motion.room, character_column(foot), motion.row):
                        # GroundBump 4:5868-5884 backs a falling Prince away
                        # from the wall without interrupting the fall pose.
                        backoff = -10 if state.facing else 10
                        dx = corrected - state.target_x
                        left, top, right, bottom = collision_bounds
                        corrected_bounds = left + dx, top, right + dx, bottom
                        backoff_bounds = left + dx + backoff, top, right + dx + backoff, bottom
                        corrected = self.map.wall_correction(
                            motion.room, corrected, corrected + backoff, backoff_bounds, corrected_bounds,
                            1 - state.facing, physical_row=motion.row, state=state,
                            gate_passages=motion.gate_passages)
            # At a solid wall, clamp the forward lean but let SEQS 50
            # reach the low hold. Only the rise needs the bump's retreat.
            edge = (collision_bounds[2] + 1 if state.facing else collision_bounds[0])
            wall_crouch = (lowering or rising) and self.map.at_floor_wall(
                motion.room, motion.row, edge + corrected - state.target_x, state.facing)
            if not wall_crouch:
                motion.rise_backoff = None
            elif rising:
                motion.rise_backoff = 16
                corrected = self.back_off_during_rise(motion, state, corrected)
            delta = corrected - state.target_x
            state.current_x = state.target_x = corrected
            bounds = (bounds[0] + delta, bounds[1], bounds[2] + delta, bounds[3])
            collision_bounds = (collision_bounds[0] + delta, collision_bounds[1],
                                collision_bounds[2] + delta, collision_bounds[3])
            # DOS-style recovery for the screen 7 -> 8 drop: retain barrier
            # correction, but do not replace the crouch/rise with GroundBump.
            # Collide 4:582a calls GroundBump while these jump descents are
            # still in mode 3, before they reach the free-fall mode.
            falling_jump_bump = (state.actor_type == 0 and state.animation_state == 3
                                 and state.sequence_mode != 13
                                 and (state.level_kind, state.source_sequence_id) in ((2, 18), (3, 21)))
            incoming_speed = state.horizontal_velocity
            if not falling_jump_bump:
                state.horizontal_velocity = 0
            if ((not motion.falling or falling_jump_bump) and not wall_crouch
                    and not (motion.smooth_landing and landing_recovery)):
                record = self.frames[state.action] if self.frames is not None else frame_record
                contact = (floor_contact_x(corrected, state.facing, record)
                           if record is not None else corrected)
                supported = self.map.supports(motion.room, character_column(contact), motion.row)
                if not supported and state.level_kind == 2 and record is not None:
                    # Collide 4:5810 tests the rock in the cached space cell
                    # with margin 12 before choosing the bump response.
                    incoming_foot = floor_contact_x(corrected - delta, state.facing, record)
                    tile = self.map.tile(motion.room, character_column(incoming_foot), motion.row)
                    if tile.kind in EMPTY_TILES:
                        supported = self.rock_supports_tile(tile, state, collision_bounds, margin=12)
                # Collide 4:5826-584c / 589e: a low bump over solid floor
                # stays on that floor. GroundBump (45) is the empty/high case.
                # Opponents bump as armed characters: HitFloor arms them on
                # landing (6:038c) and their FRAM has no Prince bump poses 50-52.
                # (Natively Collide is the Kid's alone, FrameAdv 2:639a; this
                # opponent bump is the port's safeguard.) HitFloor 6:036a-0374
                # leaves the Kid-like actors 1 and 6 unarmed. The final level's
                # Jaffar skips this correction (barriers=False).
                armed = sword_drawn or state.actor_type not in (0, None, 1, 6)
                direction = 1 if state.facing else -1
                if supported and (armed or state.current_y > -30) and state.vertical_velocity >= 50:
                    # Collide 4:58e4-58fe: SetCharFloor, then a fast body backs
                    # off 17 pixels and keeps its pose and vertical speed.
                    state.current_y = 0
                    state.target_x -= 17 * direction
                    state.current_x = state.target_x
                elif supported and (armed or state.current_y > -30):
                    action = state.action
                    state.current_y = state.vertical_velocity = 0
                    sequence = ((64 if delta * direction < 0 else 65) if armed else
                                46 if action in (24, 25) or 40 <= action < 43
                                or 102 <= action <= 106 else 47)
                    if (not armed and ((40 <= action < 43 and not vertical_jump_response)
                                       or (vertical_jump_response and action == 76))
                            and state.level_kind == 2 and state.actor_type == 0
                            and state.sequence_mode != 13):
                        # The Temple running or vertical jump selects SEQS 46/47.
                        # CutChar 6:4922 uses the pre-impact ShapeBounds, even
                        # after Collide 4:589e has reloaded the Prince's pose.
                        jump_cut_bounds = gate_contact[0]
                    if armed:
                        # Collide 4:592a-5998 (AddCharX 4:2bae): the rear bump
                        # moves 6 forward (17 more from SEQS 55's pose 207); a
                        # front bump from a strike pose (IsStrikingPos 6:5d60)
                        # moves 25 forward before SEQS 64's backward slice.
                        if sequence == 65:
                            shift = 6 + (17 if state.source_sequence_id == 55 and action == 207 else 0)
                        else:
                            shift = 25 if state.actor_type in (0, None) and action in KID_STRIKE_POSES else 0
                        state.target_x += shift * direction
                        state.current_x = state.target_x
                        # 4:5998-59b4: left of the temple's sliding rock
                        # (GetSlideRockX), the bump disarms instead (SEQS 93).
                        edge = (self.map.slide_rock_edge(motion.room, motion.row, state, collision_bounds)
                                if state.actor_type in (0, None) else 0)
                        if edge and native_x(state.target_x) < edge:
                            sequence = 93
                            events.append(TerrainEvent("disarm"))
                    if not armed and PRONE_FRAMES[0] <= action <= PRONE_FRAMES[1]:
                        # Collide 4:59b6-59dc: a prone body backs off 5 pixels
                        # and stays down (SEQS 121), not a standing bump.
                        sequence = 121
                        state.target_x -= 5 * direction
                        state.current_x = state.target_x
                    self.select(runtime, sequence)
                    if (sequence == 47 and state.level_kind == 1 and not state.facing
                            and collision_bounds[0] == self.map.desert_door_lip(
                                motion.room, motion.row, standing=vertical_jump_response)):
                        # The wider door plus SEQS 47's 16-pixel retreat can
                        # leave no room to turn. A turn from X117 puts the
                        # foot at X125, on the first (possibly sunken) stone.
                        state.current_x = state.target_x = min(state.target_x, 116)
                    # Collide 4:5a3c-5a54 requests metal contact only for SEQS:64.
                    if sequence == 64:
                        state.sound_events.append(10)
                else:
                    # GroundBump 4:5868: ten pixels back, then SEQS 45
                    # (animation state 4 only stops drifting).
                    state.target_x -= 10 * direction
                    state.current_x = state.target_x
                    if state.animation_state == 4:
                        state.horizontal_velocity = 0
                    else:
                        # 4:5886 selects SEQS 45 without stopping drift.
                        if cavern_prince:
                            state.horizontal_velocity = incoming_speed
                        self.select(runtime, 45)
                        motion.falling = True
                if bounds_for_state is not None:
                    previous_bounds = collision_bounds
                    bounds = bounds_for_state()
                    if not motion.falling:
                        # Collide reloads the response pose. Its wider body
                        # must not undo the barrier correction just applied.
                        response_x = state.target_x
                        corrected = self.map.wall_correction(
                            motion.room, response_x, response_x,
                            collision_bounds_for_state() if collision_bounds_for_state is not None else bounds,
                            previous_bounds,
                            collision_facing, physical_row=motion.row, state=state)
                        if corrected != response_x:
                            shift = corrected - response_x
                            response_wall_shift = shift if not vertical_jump_response else 0
                            state.current_x = state.target_x = corrected
                            bounds = (bounds[0] + shift, bounds[1],
                                      bounds[2] + shift, bounds[3])
                if vertical_jump_response:
                    # SEQS47's first pose moves another 16 pixels backwards.
                    # Constrain the complete response, not just Collide's
                    # first displacement, before CheckFloor can align its
                    # supporting foot through the opposing wall.
                    shift = state.target_x - old_x
                    translated = (wall_old_bounds[0] + shift, wall_old_bounds[1],
                                  wall_old_bounds[2] + shift, wall_old_bounds[3])
                    corrected = self.map.tile_correction(
                        motion.room, shift, state.target_x, translated, wall_old_bounds,
                        None, motion.row, state, solid_only=True)
                    if corrected != state.target_x:
                        shift = corrected - state.target_x
                        state.current_x = state.target_x = corrected
                        if bounds_for_state is not None:
                            bounds = bounds_for_state()
                        else:
                            bounds = (bounds[0] + shift, bounds[1], bounds[2] + shift, bounds[3])
                        collision_bounds = (collision_bounds_for_state() if collision_bounds_for_state is not None
                                            else bounds)
            events.append(TerrainEvent("wall"))
        elif (state.animation_state == 4 and state.actor_type in (0, None) and alive
                and self.floating()):
            # CheckBarr 4:50b2-514e: with no barrier, a floating body whose top
            # is more than 8 pixels into the row above, under a non-space
            # cell, steps back 6 pixels, stops drifting and restarts SEQS:229.
            top = floor_y(motion.row) + state.current_y - (collision_bounds[3] - collision_bounds[1])
            above = self.map.tile(motion.room, character_column(state.target_x), motion.row - 1)
            if motion.row * TILE_HEIGHT - 8 > top and above.kind not in EMPTY_TILES:
                state.target_x -= 6 if state.facing else -6
                state.current_x = state.target_x
                state.horizontal_velocity = 0
                self.select(runtime, 229)
        record = self.frames[state.action] if self.frames is not None else frame_record
        gate = (None if motion.void_fall else self.check_gate(
            motion, runtime, collision_bounds, old_bounds, record, alive,
            sword_drawn, contact_bounds=gate_contact, invulnerable=invulnerable, old_x=old_x))
        if gate is not None:
            events.append(gate)
            return tuple(events)
        # CutAllOpponents 6:4382 waits two updates after drawing the linked room.
        # Keep that view through the vertical bump's recovery poses 51 and 52.
        hold_bump_view = (recent_temple_cut and state.level_kind == 2 and state.actor_type == 0
                          and state.sequence_mode != 13 and state.action in (51, 52)
                          and state.source_sequence_id == 47)
        if (cut_enabled and player_room_cuts
                and self.cut_up(motion, state)):
            events.append(TerrainEvent("room"))
        elif cut_enabled and self.horse_leap(motion, state, bounds):
            events.append(TerrainEvent("next_level"))
        elif (cut_enabled and not hold_bump_view
              and self.cut_horizontal(motion, state, jump_cut_bounds or collision_bounds)):
            # CutChar6:4922-492a reads ShapeBounds' cached edges, which
            # already include GetCharEdges4:5e6e's sword-facing extension.
            if jump_cut_bounds is not None:
                # After the linked-room cut, keep the original impact X.
                # The wider-pose wall safeguard still applies to an impact
                # that stays in the room.
                state.target_x -= response_wall_shift
                state.current_x = state.target_x
            events.append(TerrainEvent("room"))
        defer_down_cut = motion.falling and player_room_cuts
        if (cut_enabled and not defer_down_cut and player_room_cuts
                and self.cut_down(motion, state, bounds)):
            events.append(TerrainEvent("room"))

        def finish():
            # Native Cut precedes the NEXT Move (2:6294/637e). Preserve the
            # host's existing camera timing, but finish Falling in the old
            # room before Cut recomputes GetRow for the following tick.
            was_void = motion.void_fall
            if cut_enabled and defer_down_cut and self.cut_down(motion, state, bounds):
                events.append(TerrainEvent("room"))
            if motion.void_fall and ruins_player and not invulnerable:
                # CutAllOpponents 6:4402–4432 registers the death when
                # Cut enters room 0. Continue moving below the old camera.
                state.action = 185
                if not was_void and alive:
                    if not motion.scream_played:
                        state.sound_events.append(8)
                        motion.scream_played = True
                    events.append(TerrainEvent("death", death_method=3, impact=False))
            return tuple(events)

        if self.frames is not None:
            frame_record = self.frames[state.action]
        if frame_record is not None:
            frame_flags = frame_record.aux
        if not motion.falling:
            if self.check_floor(motion, runtime, frame_flags, frame_record, sword_drawn, bounds=collision_bounds):
                events.append(TerrainEvent("fall"))
            return tuple(events)

        # Falling 6:00ae-00d2 runs after Move and queues the Prince's scream
        # when this update first reaches 59. AddKidScream 5:4b5a keeps the
        # harbor exclusions. Only the guard branch writes a new velocity.
        if state.actor_type == 0 and state.vertical_velocity >= 59 and not motion.scream_played:
            motion.scream_played = True
            if state.level_kind != 5 or motion.room not in (14, 15, 18):
                state.sound_events.append(8)

        # FrameAdv 2:6372-63a6 runs AnimChar/Move before Falling/Catch.
        # Catch must see this frame's displacement before the floor row advances.
        if catch_ledge is not None and catch_ledge():
            motion.fall_crossed_down = False
            return finish()

        # Below a chasm the Prince is in room 0 (CutChar 6:4d64): its cells
        # are not the linked room's, so nothing aligns or lands him.
        below_chasm = motion.void_fall or (player_room_cuts and motion.row >= 3
                                         and self.map.chasm(motion.room))
        # Falling 6:0156-0174 corrects the foot before comparing its height
        # with the next floor, not only after it has reached that floor.
        if frame_record is not None and state.sequence_id != 15 and not below_chasm:
            self.map.align_wall(motion.room, motion.row, state, frame_record)

        absolute_y = floor_y(motion.row) + state.current_y
        void_limit = VOID_DEATH_Y + (3 * TILE_HEIGHT if motion.void_fall else 0)
        allows_down_cut = self.map.allows_down_cut(motion.room, state.actor_type)
        # 4:3788-37c8 keeps Falling active in the final rooms where CutChar
        # refuses the down link. Move's void-death path starts at row 11.
        offscreen = not (shadow and state.level_kind == 6 and not allows_down_cut) or motion.row >= 11
        if (offscreen and absolute_y > void_limit
                and (not allows_down_cut or self.map.neighbor(motion.room, "down") is None)):
            state.current_y = void_limit - floor_y(motion.row)
            if state.level_kind == 5 and motion.room in WATER_ROOMS and not invulnerable:
                state.vertical_velocity = 0
                state.animation_state = 1
                return tuple(events)
            state.vertical_velocity = state.horizontal_velocity = 0
            motion.dead = True
            if not invulnerable:
                self.fatal_fall(motion, state)
            x = state.target_x
            self.select(runtime, 22)
            if motion.void_fall and ruins_player:
                # Move 4:374a–3776 sets the terminal pose at the current X.
                state.current_x = state.target_x = x
            # Move 4:36a2-3738 supplies the rooftop impact; its non-rooftop
            # void branch 4:374a-3786 is silent. There is no floor to end a
            # scream here, even though the actor has reached its death state.
            impact = state.level_kind == 5
            if impact:
                state.sound_events.append(7)
            events.append(TerrainEvent("death", death_method=3 if shadow else None, impact=impact))
            return finish()

        if state.animation_state not in (4, 9) or below_chasm:
            return finish()
        while absolute_y > floor_y(motion.row):
            contact_x = (floor_contact_x(state.target_x, state.facing, frame_record)
                         if frame_record is not None else state.target_x)
            column = character_column(contact_x)
            tile = self.map.tile(motion.room, column, motion.row)
            if frame_record is not None and tile.kind in WALL_TILES:
                tile = self.map.align_wall(motion.room, motion.row, state, frame_record)
            if tile.room is not None and tile.kind not in EMPTY_TILES | WALL_TILES:
                velocity = state.vertical_velocity
                if (tile.kind in (23, 24) and self.map.caverns is not None
                        and state.actor_type in (0, 4, None) and not invulnerable):
                    # HitFloor 6:02aa-02b8/0326-0344 dispatches lava before
                    # impact damage, preserving the airborne death variant.
                    state.current_y = 0
                    motion.lava_landing = True
                    events.append(TerrainEvent('lava'))
                    break
                if tile.kind in (11, 15, 26) and self.map.caverns is not None and velocity:
                    # Falling 6:01ee-0260: strike the slab (or open the temple's
                    # trap door, 6:0210), halve velocity and remain airborne
                    # at the native slab-contact position.
                    loose = self.map.caverns.loose
                    state.sound_events.extend(
                        loose.break_shelf(self.map, tile, motion.room) if tile.kind == 15 else
                        self.map.caverns.trapdoors.trigger(self.map, tile, column) if tile.kind == 26
                        else loose.trigger(tile, force=velocity))
                    state.vertical_velocity //= 2
                    # 6:0248-025c uses DATA row bottom (125+120*row),
                    # minus13, not SetCharFloor's106+120*row. Thus the
                    # working actor is six pixels below his standing Y.
                    state.current_y = 6
                    # Falling 6:0224 bypasses the damage call for type 1
                    # while the impact still releases the floor.
                    if (not invulnerable and state.actor_type != 1
                            and (velocity >= 63 or state.actor_type == 2)):
                        events.append(TerrainEvent('damage', 100))
                    break
                # HitFloor 6:0348-0356 sends a live type-1 Shadow down
                # the safe landing path at any speed. Types 1 and 6
                # use the unarmed sequence on safe impacts (6:036a-0374).
                npc = state.actor_type not in (0, None)
                hard_impact = velocity >= 50 and state.actor_type != 1
                fatal = not alive or hard_impact and not invulnerable and (npc or velocity >= 63)
                # HitFloor 6:0376 reads the selected entry sequence even
                # after its falling track links from SEQS 186 to SEQS 209.
                sequence = (22 if fatal else 20 if hard_impact
                            else 187 if state.actor_type == 2 and state.source_sequence_id == 186
                            else 63 if (sword_drawn or npc) and state.actor_type not in (1, 6)
                            else 17)
                temple_hard_landing = (hard_impact and not fatal and state.level_kind == 2
                                       and state.actor_type == 0 and state.sequence_mode != 13)
                rooftop_hard_landing = hard_impact and not fatal and state.level_kind == 5 and not npc
                if (state.actor_type == 2 or temple_hard_landing
                        or rooftop_hard_landing) and frame_record is not None:
                    supporting_column = character_column(floor_contact_x(
                        state.target_x, state.facing, frame_record))
                    motion.landing_pressure = supporting_column, state.action
                if frame_record is not None:
                    cut_on_impact = (cut_enabled and motion.row >= 3
                                     and tile.room == self.map.neighbor(motion.room, "down")
                                     and self.map.allows_down_cut(motion.room, state.actor_type))
                    crouch_drop = (sequence == 17 and not npc and crouch_held
                                   and self.held_direction == (1 if state.facing else -1)
                                   and (motion.fall_crossed_down or cut_on_impact))
                    state.target_x += self.map.landing_offset(
                        motion.room, motion.row, state, frame_record, crouch_drop=crouch_drop)
                state.current_y = 0
                state.vertical_velocity = 0
                # HitFloor 6:0476 only clears vertical speed. Retain the
                # horizontal word for cavern soft landings and surviving
                # human Temple hard landings.
                cavern_soft_landing = sequence == 17 and state.level_kind == 3 and state.actor_type == 0
                if not (cavern_soft_landing or temple_hard_landing):
                    state.horizontal_velocity = 0
                motion.falling = False
                motion.dead = fatal
                if fatal:
                    self.fatal_fall(motion, state)
                self.select(runtime, sequence)
                # HitFloor 6:039c/03fe/0436 distinguishes safe, hurt and fatal impacts.
                state.sound_events.append(7 if fatal else 13 if hard_impact
                                          else 61 if state.actor_type == 4 else 296)
                if state.actor_type == 0 and state.level_kind == 2:
                    # HitFloor 6:048a-0492: an audible Prince landing sets
                    # the same movement/noise flag AutoCtrl 4:053a reads.
                    state.callback_flag = 1
                events.append(TerrainEvent("death" if motion.dead else "land",
                                           int(hard_impact and not invulnerable and not fatal)))
                break
            motion.row += 1
            state.current_y -= TILE_HEIGHT
            if motion.row >= 3:
                if player_room_cuts:
                    # The player's camera cut has its own Y threshold.
                    # Advancing a physical floor row must not change it.
                    break
                room = (self.map.neighbor(motion.room, "down")
                        if self.map.allows_down_cut(motion.room, state.actor_type) else None)
                if room is not None:
                    # CutOpponent 6:42dc-433a leaves a falling actor active
                    # when a lower room exists. Keep its floor-relative Y
                    # across the port's early room transfer (three tile rows).
                    motion.room = room
                    motion.row -= 3
                    absolute_y -= 3 * TILE_HEIGHT
                    events.append(TerrainEvent("room"))
                else:
                    break
        state.current_x = state.target_x
        return finish()
