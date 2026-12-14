"""Native ordinary-opponent generation points, for the supported rooftop row."""

from dataclasses import dataclass
import struct

from pop2.coordinates import character_column_parts, native_room, scene_x
from pop2.harbor import DOCK_GUARD_COUNT, DOCK_ROW, SHIP_ROOM

# CODE:3 IsWall / IsObstacle / IsEmpty; ordinary rooftop actors only.
WALL_TILES = frozenset((20, 2, 7, 25, 43))
OBSTACLE_TILES = frozenset((11, 15, 26, 12, 13, 24))
EMPTY_TILES = frozenset((0, 9, 27, 47, 49))


def character_column(scene_x):
    return character_column_parts(scene_x)[0]


def opponent_record_in_bounds(column, row):
    # GetCellI 4:29d8 accepts row -1, encoded as -(column + 1).
    return 0 <= column < 10 and -1 <= row < 3


def opponent_row_cell(row):
    # GetRowOffset 4:322a-325a: negative rows end at -1, -11, -21.
    return row * 10 + (9 if row < 0 else 0)


def opponent_record_cell(column, row):
    # GetCellI 4:29d8-2a22; 30 selects UpdateOppInfo's Cut branch.
    if not opponent_record_in_bounds(column, row):
        return 30
    return -(column + 1) if row == -1 else opponent_row_cell(row) + column


def cut_opponent_position(terrain, room, row, column, x, y):
    """Cut 6:472a-485c; return (room, row, column, x, absolute_y), or None."""
    seen = set()
    while not (0 <= column < 10 and 0 <= row < 3):
        if terrain is None or (room, column, row) in seen:
            return None
        seen.add((room, column, row))
        missing_vertical = False
        if row < 0 or row >= 3:
            upward = row < 0
            neighbor = terrain.neighbor(room, 'up' if upward else 'down')
            if neighbor is None:
                missing_vertical = True
            else:
                room = neighbor
                row += 3 if upward else -3
                # Cut normalizes stored records by 365, unlike the 360-pixel
                # TransferOppInfo/Cut path used by a following live actor.
                y += 365 if upward else -365
        if column < 0 or column >= 10:
            leftward = column < 0
            neighbor = terrain.neighbor(room, 'left' if leftward else 'right')
            if neighbor is None:
                return None
            room = neighbor
            column += 10 if leftward else -10
            x += 510 if leftward else -510
        elif missing_vertical:
            return None
    return room, row, column, x, y


def tile_kind(level, room, column, row):
    while not 0 <= column < 10 or not 0 <= row < 3:
        if row < 0:
            link, row = 4, row + 3
        elif row >= 3:
            link, row = 6, row - 3
        elif column < 0:
            link, column = 0, column + 10
        else:
            link, column = 2, column - 10
        room = struct.unpack_from(">H", level, 0x2080 + room * 8 + link)[0] - 1
        if room < 0:
            return 20
    return struct.unpack_from(">H", level, room * 60 + (row * 10 + column) * 2)[0]


def first_wall_column(level, room, column, row, direction):
    # CODE:5 0x2198; IsWall at CODE:3 0x4ef2.
    while True:
        column += direction
        if tile_kind(level, room, column, row) in WALL_TILES:
            return column
        if column < -1 or column > 10:
            return column


@dataclass
class OpponentGenerationPoint:
    room: int
    index: int
    skill: int
    row: int
    column: int
    countdown: int
    repeat_wait: int
    alternate_row: int
    remaining: int
    max_between: int
    flags: int
    life_word: int

    @classmethod
    def from_level(cls, level, room):
        start = 0x3986 + native_room(room) * 0x44
        count, skill = struct.unpack_from(">2h", level, start)
        if not 0 <= count <= 3 or not 0 <= skill < 12:
            raise ValueError("Invalid ordinary-opponent generation header")
        points = []
        for index in range(count):
            fields = struct.unpack_from(">10h", level, start + 8 + index * 20)
            if not 0 <= fields[3] < 10:
                raise ValueError("Invalid generation column")
            points.append(cls(room, index, skill, fields[2], fields[3],
                              fields[4], fields[5], fields[7], fields[8],
                              fields[1], fields[6], fields[9]))
        return points

    @property
    def x(self):
        from pop2.enemy_profiles import ENEMY_DATA

        return scene_x(ENEMY_DATA["generation_native_x"][self.column])

    @property
    def facing(self):
        return int(self.column <= 5)

    @property
    def life(self):
        # GenerateOpponent 0x3bb8-0x3bc4; unlike InitOpps, no default of 3.
        return self.life_word & 15

    @property
    def tumble_enabled(self):
        # IsOppGenPtWithTumbleOn, CODE:6 0x40b6: packed LIFE, not flags.
        return bool(self.life_word & 0x80)

    def active(self, row, column):
        # IsActiveOppGenPt 6:3daa checks the row, cached foot column and quota.
        return (self.remaining != 0 and row in (self.row, self.alternate_row)
                and abs(self.column - column) > 2)

    def eligible(self, player, guards, frame, level, *, player_column=None, guard_column=None):
        # IsTimeToGenOpp 6:3e0a. DIVU/SWAP/TST.L at 6:3e56 also retains
        # the quotient, so only a zero 16-bit counter fails.
        if (not player.alive or player.state.actor_type == 1
                or player.room != self.room or len(guards) >= 5 or frame & 0xffff == 0):
            return False
        if player_column is None:
            player_column = character_column(player.state.target_x)
        if not self.active(player.row, player_column):
            return False
        wall = first_wall_column(level, self.room, self.column, self.row,
                                 1 if self.column < 5 else -1)
        # The port's ship escape keeps its staged dock guards. In that room
        # preserve the approach's existing spacing while a runner is offscreen.
        ship_approach = self.room == SHIP_ROOM and struct.unpack_from(">h", level, 0x2186)[0] == 5
        between = 0
        for guard in guards:
            if not guard.alive or abs(guard.row - player.row) > 1:
                continue
            if not (self.column < player_column and guard.state.target_x < player.state.target_x
                    or self.column > player_column and guard.state.target_x > player.state.target_x):
                continue
            if min(self.column, player_column) <= wall <= max(self.column, player_column):
                continue
            between += 1
            if between >= self.max_between:
                return False
            occupied_column = (character_column(guard.state.target_x) if guard_column is None
                               else guard_column(guard))
            if self.column < player_column:
                blocks_entry = occupied_column <= self.column
            elif ship_approach:
                blocks_entry = occupied_column < self.column
            else:
                # In the normal right corridor 6:3f72–3f80 rejects a
                # preceding guard at or beyond the right point.
                blocks_entry = occupied_column >= self.column
            if blocks_entry:
                return False
        return True

    def advance(self, player, guards, frame, level, *, player_column=None, guard_column=None):
        if not self.eligible(player, guards, frame, level, player_column=player_column,
                             guard_column=guard_column):
            return False
        return self._count_down()

    def advance_dock(self, player, guards):
        # After the catch the Prince hangs below the generator's row.
        # Keep its quota and cadence, but let the remaining pursuers enter
        # behind the last runner, a full running cycle (SEQS 208) apart.
        if (not player.alive or player.state.actor_type == 1 or player.room != SHIP_ROOM
                or self.row != DOCK_ROW or not self.remaining):
            return False
        runners = [g for g in guards if g.alive and g.row == DOCK_ROW]
        if len(runners) >= DOCK_GUARD_COUNT:
            return False
        if not self.countdown and any(self.x - g.state.target_x < 87 for g in runners):
            return False
        return self._count_down()

    def _count_down(self):
        # CheckOppGenPts 0x3a48-0x3a68 only counts eligible world frames.
        if self.countdown:
            self.countdown -= 1
            return False
        self.countdown = self.repeat_wait
        self.remaining -= 1
        return True
