"""Ordinary-guard combat recovered from Macintosh CODE 4/6."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from functools import partial
import struct

from pop2.enemy_profiles import (
    ADVANCE_CHANCE, BLOCK_CHANCE, PARRY_BLOCK_CHANCE, COUNTER_CHANCE,
    STRIKE_CHANCE, HIT_PAUSE, QuickDrawRandom,
)
from pop2.coordinates import NATIVE_X_ORIGIN, TILE_WIDTH, native_room, scene_x
from pop2.bridge import (BRIDGE_LEVEL, BRIDGE_ROOM, bridge_checked, bridge_column,
                         bridge_engage, bridge_gate_open, bridge_tension)
from pop2.enemy_alerts import alert_path_mode
from pop2.harbor import DOCK_GUARD_POSITIONS, DOCK_ROW, DOCK_RUN_INS, SHIP_ROOM
from pop2.opponent_records import GuardRoomRecord, corpse_sequence, is_dead_pose, removed_on_room_save
from pop2.skeleton import exit_guarded
from pop2.sword_controls import ruins_turn_ready
from pop2.flame_sword import (
    ADVANCE_SEQUENCE as FLAME_ADVANCE, DEATH_METHOD as FLAME_DEATH_METHOD,
    GLIDE_SEQUENCE as FLAME_GLIDE, PARRY_WINDOW as FLAME_PARRY_WINDOW,
    STRIKE_POSE as FLAME_STRIKE_POSE, STRIKE_SEQUENCE as FLAME_STRIKE,
    STRIKING_POSES as FLAME_STRIKING_POSES, STRIKE_RANGE,
)
from pop2.final_jaffars import (
    APPEAR_SEQUENCE, DROP_ALIVE, SKILL as COPY_SKILL, FLASK_TILE, SHIMMER_SOUND, VANISH_SEQUENCE,
    dead_copy_step, drop_foreground, next_jaffar_spawn,
)
from pop2.opponent_selection import nearest_opponent
from pop2.sequence_runtime import SequenceRuntime, SequenceState
from pop2.control_mapping import IDLE_SEQUENCE
from pop2.opponent_generation import (
    OpponentGenerationPoint, character_column, cut_opponent_position, opponent_record_in_bounds,
    opponent_record_cell, opponent_row_cell,
    WALL_TILES, OBSTACLE_TILES, EMPTY_TILES,
)
from pop2.terrain import (
    LevelMap, RooftopPhysics, TerrainMotion, TILE_HEIGHT, VOID_DEATH_Y, character_row,
    floor_contact_x, floor_edge_distance, floor_y,
)


GUARD_POSES = {158, 170, 171}
STRIKE_POSES = {153, 154}
BLOCK_POSES = {150, 161}


def striking_poses(state):
    """IsStrikingPos 6:5d60: the poses in which a strike can be parried."""
    return FLAME_STRIKING_POSES if state.actor_type == 10 else STRIKE_POSES


def strike_pose(state):
    """IsTheStrikePos 6:5e42: the pose that lands (or sounds) the strike."""
    return FLAME_STRIKE_POSE if state.actor_type == 10 else 154
PLAYER_COMBAT_TURN_SEQUENCE = 127
# CheckStab, CODE:6 0x523e-0x5268; these are sequence IDs, not poses.
FATAL_STAB_SEQUENCES = frozenset((10, 16, 28, 14))


def advancable_tile(tile, actor_type):
    # IsAdvancableId 6:5eca-5f54. The AI gate threshold is distinct from
    # body collision, which uses the current sprite's actual height.
    if tile.kind in WALL_TILES or tile.kind == 4 and tile.foreground & 255 < 104:
        return False
    if actor_type == 10:
        return True
    return (tile.kind not in OBSTACLE_TILES
            and (actor_type in (7, 8) or tile.kind not in EMPTY_TILES))


def moving_fight_pose(action):
    return 1 <= action <= 14 or 49 <= action <= 56 or 34 <= action <= 44


def visible_side_opponent(x, side):
    # CheckSideRoomsForVisibleOpps 6:2f4e: native X includes the 207 origin.
    return x > 378 if side == 'left' else x < 124


def _native_alive(guard):
    # Native ALIVE as used by GetOppIdxClosestToKid, not HP.
    if guard.skeleton is not None:
        return guard.alive or guard.skeleton.native_alive
    return guard.alive if guard.native_alive is None else guard.native_alive


def opponent_follows_cut(guard, direction, count, *, in_destination=False, bridge_room=False,
                         kid_row=None):
    # CutAllOpponents 6:4476-4626 for ordinary guards, skeletons and the
    # flaming sword (only the running-pose test 44f2-4500 is types 2/4).
    state = guard.state
    running = (186 <= state.action <= 201 and guard.generation_flags != 0
               or 202 <= state.action <= 212 and guard.generation_flags == 1)
    # 6:4510-4540: level five's bridge rooms (row not 0) always carry them.
    if running or in_destination or bridge_room:
        return True
    native_alive = guard.alive if guard.native_alive is None else guard.native_alive
    if guard.skeleton is not None:
        native_alive = guard.alive or guard.skeleton.native_alive
    if not native_alive or not guard.sword_drawn or count >= 5:
        return False
    # 6:46a8-46be: an engaged type 10 follows only on the Kid's row.
    if state.actor_type == 10 and kid_row is not None and guard.row != kid_row:
        return False
    if direction == 'left':
        return state.target_x < 124
    if direction == 'right':
        return state.target_x >= 385
    return guard.row < 0 if direction == 'up' else guard.row >= 3


def temple_actor(raw_kind):
    """6:2bca-2c12 for opponent set 7: raw kinds other than 1/3/9/10 are
    kind 7, and DATA maps 1/3/7/9/10 to actors 10/6/2/12/0. The birdheads
    (raw 7) are ordinary type-2 opponents with Birdhead.rsrc's artwork."""
    kind = raw_kind if raw_kind in (1, 3, 9, 10) else 7
    return {1: 10, 3: 6, 7: 2, 9: 12, 10: 0}[kind]


def bump_opponent(actor_type, pose, sequence):
    """FrameAdv 2:6cb4-6d0a: the opponents a Prince can bump into. Actors
    6, 7, 8 and 11 never stop him; 12 not in poses 179-235, 4 not in pose
    206 and 2 not in SEQS 110 (the others do in that SEQS too)."""
    if actor_type in (6, 7, 8, 11):
        return False
    if actor_type == 12 and 179 <= pose <= 235:
        return False
    if actor_type == 4 and pose == 206:
        return False
    return not (actor_type == 2 and sequence == 110)


@dataclass(frozen=True)
class GuardSpawn:
    room: int
    row: int
    x: int
    facing: int
    skill: int
    sequence_id: int
    life: int
    palette_variant: int = 1
    generation_flags: int = 0
    alternate_row: int | None = None
    actor_type: int = 2
    skeleton_words: tuple = ()
    guard_words: tuple = ()

    @classmethod
    def from_level(cls, level, room):
        spawns = cls.all_from_level(level, room)
        if len(spawns) != 1:
            raise ValueError("This encounter needs exactly one ordinary guard")
        return spawns[0]

    @classmethod
    def all_from_level(cls, level, room):
        # CODE:6 GetGen/SetOppMaxLifePts: one-based room, 38-byte generator.
        opponent_type = struct.unpack_from(">h", level, 0x21A4)[0]
        level_kind = struct.unpack_from('>h', level, 0x2186)[0]
        if opponent_type == -1:
            return []
        offset = 0x20E6 + native_room(room) * 0xC0
        count = struct.unpack_from(">H", level, offset)[0]
        if opponent_type not in (0, 2, 7):
            if count == 0:
                return []
            raise ValueError("Special opponent types are not implemented here")
        if not 0 <= count <= 5:
            raise ValueError("Invalid initial ordinary-guard count")
        spawns = []
        for index in range(count):
            fields = struct.unpack_from(">19h", level, offset + 2 + index * 38)
            skill = fields[3]
            if not 0 <= skill < len(ADVANCE_CHANCE):
                raise ValueError(f"Unsupported guard skill {skill}")
            actor_type = 4 if opponent_type == 2 else 2
            if level_kind == 6 and fields[12] == 3:
                # InitOpps 6:2bca-2c0e preserves raw kind 3 for set 0;
                # original a5-0x5280[3] maps it to the Kid-like actor 6.
                actor_type = 6
            if opponent_type == 7:
                # 6:2bca: the temple's raw kinds 1/3/9/10 become actors
                # 10/6/12/0; only level 12's flaming sword (raw 1) is ported.
                actor_type = temple_actor(fields[12])
                if actor_type not in (2, 10):
                    continue
            spawns.append(cls(room, fields[0] // 10, scene_x(fields[1]),
                              int(fields[2] == 0), skill, fields[4], fields[13] or 3,
                              fields[6] or 1, fields[10], fields[16],
                              actor_type,
                              tuple(fields) if opponent_type == 2 else (),
                              tuple(fields) if opponent_type in (0, 7) else ()))
        return spawns


@dataclass
class Fighter:
    runtime: SequenceRuntime
    life: int
    max_life: int
    room: int
    row: int
    sword_drawn: bool = False
    targetable: bool = True
    recovering: bool = False
    contact_consumed: bool = False
    alert_mode: int = 0
    skill: int = 0
    entry_x: int | None = None
    selected_sequence: int | None = None
    generation_flags: int = 0
    palette_variant: int = 1
    terrain_motion: TerrainMotion | None = None
    pursuing: bool = False
    alternate_row: int | None = None
    death_registered: bool = False
    # Ordinary NPC PlayerCtrl's native ALIVE count, separate from HP/bool ALIVE.
    death_song_frames: int = -1
    death_song_pending: bool = False
    skeleton: object | None = None
    bank_room: int | None = None
    bank_slot: int = 0
    guard_record: GuardRoomRecord | None = None
    native_alive: bool | None = None
    # a5-0x503c == -1: the Prince has no sword to draw.
    sword_lost: bool = False
    # Ruins heads and serpents: their generator-record state (RuinsMind).
    ruins: object | None = None
    # Level twelve's flaming sword (actor type 10).
    flame_sword: object | None = None
    # CODE 9 room-3 copy (9:03c8), an ordinary skill-5 guard in Jaffar's
    # colours; `final_alive` is its ALIVE word after the drop (9:00e2).
    final_jaffar: bool = False
    final_alive: int | None = None
    # Final tower raw-kind-3 actors: Jaffar disguised as the Prince (type 6).
    final_clone: bool = False
    # The last room-6 figure, moved to the palace by 9:19fa (path 9:16fe).
    final_path: bool = False
    # 9:16fe's opponent-record path fields (+0x1c mode, +0x1e/+0x20).
    final_info: object | None = None
    # DoStepFwd's warning flag (+0x18) for the Kid routines it runs.
    final_cautious: bool = True

    @property
    def state(self):
        return self.runtime.state

    @property
    def alive(self):
        return self.life > 0

    @property
    def controls_locked(self):
        return self.recovering or not self.alive


@dataclass(frozen=True)
class CombatEvent:
    kind: str
    actor: str
    death_method: int | None = None
    # None keeps the host's ordinary hit/parry sound; 0 is silent.
    sound: int | None = None
    # Actor type of the opponent in a lethal exchange. A final parry
    # defeats a flaming sword even though the event is still a parry.
    fatal_opponent: int | None = None


# Native rooms 7 and 8. The final Jaffar acts only while he is in the
# Prince's active opponent list: in the Prince's room (or a visible side
# slot). Running out of it, CutOpponent 6:424c -> UpdateOppInfo 6:30b0
# moves his record to the other room's bank and drops him from the list,
# so he waits there, mid-move, until the Prince comes (the video's Prince
# crosses room 7's upper floor unharmed while he stands in room 8). The
# port lets a burning Jaffar (SEQS 230) finish there, so that a fire that
# crossed the border still ends the game.
PALACE_ROOMS = (6, 7)
# Native room 3: the Jaffar copies' room (FinlWatchOpps 9:0874).
FINAL_COPY_ROOM = 2
# Native room 6, the false Princes' room.
FALSE_PRINCE_ROOM = 5
# KeepTime 2:4fd0: tile kinds that add an animated object (trob).
TROB_KINDS = (FLASK_TILE, 28, 29, 31, 40, 43)


class _FinalKid:
    """The Kid control routines that 9:16fe calls on the Jaffar's record,
    over the port's terrain helpers (port facing: 1 right)."""

    def __init__(self, encounter, figure, frames, bank_view):
        self.encounter, self.figure, self.frames = encounter, figure, frames
        self.terrain = encounter.terrain
        self.bank_view = bank_view

    @property
    def state(self):
        return self.figure.state

    def _record(self):
        return self.frames[self.state.action]

    def _bounds(self):
        return self.encounter.guard_art.bounds(self.state, floor_y(self.figure.row))

    def _move(self, offset):
        self.state.target_x += offset
        self.state.current_x = self.state.target_x

    def select(self, sequence):
        select_sequence(self.figure, sequence)

    def step(self, distance):
        # DoStepFwd 6:1276; 0 measures GetBarrDistances (4:5eae).
        from pop2.mac_input import StepBoundary, plan_cautious_step

        figure = self.figure
        boundary = (StepBoundary(distance) if distance else self.terrain.step_boundary(
            figure.room, figure.row, self.state, self._record(), self._bounds(), cautious=True))
        plan, figure.final_cautious = plan_cautious_step(boundary, figure.final_cautious)
        self._move(plan.pre_offset if self.state.facing else -plan.pre_offset)
        if plan.sequence_id is not None:
            self.select(plan.sequence_id)

    def forward(self):
        # 6:11a0: within 27 pixels of a solid barrier, DoStepFwd(0);
        # otherwise SEQS 1, the start of the run.
        figure = self.figure
        boundary = self.terrain.step_boundary(figure.room, figure.row, self.state,
                                              self._record(), self._bounds())
        if boundary.barrier_type == 1 and boundary.clearance < 27:
            self.step(0)
        else:
            self.select(1)

    def stand_jump(self):
        # 6:15ea: JumpSeq(3).
        self.select(3)

    def jump_up(self):
        # DoJumpUp 6:1600: a ledge ahead (SEQS 24), behind (24/16), or the
        # vertical jump (28/14).
        # DoJumpUp 6:1600 runs on the live record in the Prince's bank.
        # Rebasing to Jaffar's physical room can turn GetDist1's signed
        # remainder positive and move the jump one tile short.
        figure, record = self.bank_view, self._record()
        state = figure.state
        offset = self.terrain.upper_ledge(figure.room, figure.row, state, record)
        if offset is not None:
            sequence = 24
        else:
            back = self.terrain.back_ledge_jump(figure.room, figure.row, state, record)
            if back is not None:
                sequence, offset = back
            else:
                bounds = self.encounter.guard_art.bounds(state, floor_y(figure.row))
                sequence, offset = self.terrain.vertical_jump(
                    figure.room, figure.row, state, record, bounds)
        self._move(offset)
        self.select(sequence)

    def climb(self):
        # 6:1998: SEQS 10 (73 below a low gate).
        self.select(self.terrain.climb_sequence(self.figure.room, self.figure.row,
                                                self.state, self._record()))

    def release(self):
        # 6:1a84: drop from the hang.
        figure = self.figure
        sequence, offset = self.terrain.release_ledge(
            figure.room, figure.row, self.state, self._record(),
            next_action=figure.runtime.peek_frame().action)
        self._move(offset)
        if figure.terrain_motion is not None:
            figure.terrain_motion.falling = sequence in (23, 99)
        self.select(sequence)

    def run_jump(self):
        # DoRunJump(4) 6:1c14 from run poses 7-14.
        if not 7 <= self.state.action <= 14:
            return
        offset = self.terrain.run_jump_offset(self.figure.room, self.figure.row,
                                              replace(self.state, actor_type=0))
        if offset is not None:
            self._move(offset)
            self.select(4)

    def descend(self):
        # StairClimbing 6:0e8e: lower himself over the edge behind (SEQS 68).
        offset = self.terrain.descend_ledge(self.figure.room, self.figure.row,
                                            self.state, self._record())
        if offset is not None:
            self._move(offset)
            self.select(68)

    def add_x(self, distance):
        # AddCharX 4:2bae: forward along the facing.
        self._move(distance if self.state.facing else -distance)
        return self.state.target_x


@dataclass(frozen=True)
class GuardIntent:
    advance: bool = False
    retreat: bool = False
    block: bool = False
    strike: bool = False


def opponent_distance(attacker, defender):
    # CODE:4 0x49ee: facing anchor correction, not sprite-box overlap.
    if attacker.room != defender.room or attacker.row != defender.row:
        return 999
    distance = defender.state.target_x - attacker.state.target_x
    if not attacker.state.facing:
        distance = -distance
    if distance >= 0 and attacker.state.facing != defender.state.facing:
        distance += 21
    return distance


def strike_range(attacker, defender):
    # CODE:6 0x5b38, ordinary guards (actor type 2), no special-level actors.
    if attacker.state.actor_type == 10:
        # 6:5c58: the flaming sword's own reach.
        return STRIKE_RANGE
    opposed = attacker.state.facing != defender.state.facing
    if attacker.state.actor_type == 6 or (attacker.state.actor_type in (0, 1)
                                          and defender.state.actor_type == 6):
        # 6:5bd2-5c06 and 6:5cd4-5cec: Jaffar's false Princes (type 6) are
        # struck, and strike, at close range: 16..79, or 16..86 when the
        # Prince faces a copy.
        return 16, (86 if opposed and attacker.state.actor_type != 6 else 79)
    if attacker.state.actor_type in (0, 1):
        low, high = 61, 99
        # 0x5c18 tests engagement, unlike the NPC branch's sword-flag test.
        if defender.alert_mode == 0:
            low += 22
            high += 22
            if not opposed:
                low -= 37
                high -= 22
        return low, high + (3 if defender.state.actor_type == 4 else 0)
    if opposed:
        return (61 if defender.sword_drawn else 35), 99
    return (45, 85) if defender.sword_drawn else (42, 83)


def contact_allowed(attacker, defender):
    # TestStrike 6:5896–593a checks geometry and actor types before
    # considering damage, parries or the contact's sound.
    return (
        attacker.alive and defender.alive
        and attacker.sword_drawn
        and attacker.targetable and defender.targetable
        and attacker.room == defender.room and attacker.row == defender.row
        and abs(attacker.state.current_y - defender.state.current_y) < 15
        and defender.state.animation_state != 8
        and defender.state.actor_type not in (1, 10)
        and not (attacker.state.actor_type == 1 and defender.state.actor_type == 0)
    )


def actor_frame_index(state):
    # LoadFrame 4:2a8e: the ruins family has its own remap.
    if state.actor_type in (7, 8, 11):
        from pop2.ruins_actors import frame_index
        return frame_index(state.actor_type, state.action)
    return guard_frame_index(state.action)


def guard_frame_index(action):
    # CODE:4 0x2b0e, LoadFrame for actor type 2.
    if 102 <= action <= 106:
        return action - 149 + 70
    return action - 149


def select_sequence(fighter, sequence_id, offset=0):
    fighter.selected_sequence = sequence_id
    state = fighter.state
    state.target_x += offset if state.facing else -offset
    state.current_x = state.target_x
    state.select(sequence_id)


# Selected by the Prince's mode 13 (SEQS 232 and the merge, 10:27d8).
IMBUED_MODE = 13
BOW_SEQUENCE = 110


class CombatEncounter:
    def __init__(self, player_runtime, sequences, spawn, platform_edge, rng=None, level=None):
        self.player_runtime = player_runtime
        self.sequences = sequences
        self.spawn = spawn
        self.platform_edge = platform_edge
        self.rng = rng if rng is not None else QuickDrawRandom()
        self.level = level
        self.level_kind = player_runtime.state.level_kind
        # Opponent sets 5/6 (ruins heads and serpents) live outside the
        # ordinary guard bank; the tension they read survives restarts.
        self.ruins = None
        if level is not None and struct.unpack_from(">h", level, 0x21a4)[0] in (5, 6):
            from pop2.ruins_ai import RuinsCreatures
            self.ruins = RuinsCreatures()
        self.reset()

    def reset(self):
        # Final-path results for the host: Prince events and AddSong cues.
        self.final_events = []
        self.final_songs = []
        # 9:00e2 flasks left by room-3 copies: (room, cell, foreground).
        self.final_drops = []
        # The FRAM record LoadFrame (4:2a72) last loaded before a room entry's
        # InitOpps; None means the Prince's current frame.
        self.entry_frame = None
        self.ruins_meter_entry_frame = None
        if self.ruins is not None:
            self.ruins.cut_meter_head = None
        if self.spawn is None:
            if self.level is None:
                raise ValueError("An encounter without an initial guard needs LEVL data")
            room = struct.unpack_from(">H", self.level, 0x2198)[0] - 1
            row = struct.unpack_from(">H", self.level, 0x219a)[0] // 10
            self.player = Fighter(self.player_runtime, 3, 3, room, row)
            self.room_encounters = {}
            self._load_room(room)
            self.guards, self.generation_points = self.room_encounters[room]
            self.guard = self.guards[0] if self.guards else None
        else:
            self._reset_initial_guard()
        self.world_frame = 0
        self._flame_wake_frame = -1
        self.songs = []
        self.sound_stops = set()
        # a5-0x5010: the automatic sword turn starts enabled (2:5e5c); each
        # voluntary turn toggles it (SwordCtrl 6:2344-2350).
        self.automatic_turn = True
        self.parry_timer = 0
        self.advance_pause = 0
        self.attack_pause = 0
        self.last_guard_at = None
        self.rooftop_escape = False
        if self.spawn is None:
            self._take_visible_side_records(self.player.room)
            self._select_opponent_bank(self.player.room)
            self._restore_opponent_records()
            self._settle_entered_heaps()
        if getattr(self, 'ruins', None) is not None:
            self.ruins.rooms, self.ruins.banked = {}, None
            self.ruins.load_room(self, self.player.room)

    def bind_opponent_footsteps(self):
        footsteps = self.player.runtime.footsteps
        for actors, _ in self.room_encounters.values():
            for actor in actors:
                actor.runtime.footsteps = footsteps
        ruins = getattr(self, 'ruins', None)
        if ruins is not None:
            for actors in ruins.rooms.values():
                for actor in actors:
                    actor.runtime.footsteps = footsteps

    def opponent_runtime(self, state):
        return SequenceRuntime(self.sequences, state, footsteps=self.player.runtime.footsteps)

    def _reset_initial_guard(self):
        self.player = Fighter(self.player_runtime, 3, 3,
                              self.spawn.room, self.spawn.row)
        state = SequenceState(
            sequence_id=self.spawn.sequence_id, current_x=self.spawn.x,
            target_x=self.spawn.x, facing=self.spawn.facing,
            actor_type=2, level_kind=self.level_kind,
        )
        self.guard = Fighter(self.opponent_runtime(state),
                             self.spawn.life, self.spawn.life,
                             self.spawn.room, self.spawn.row, skill=self.spawn.skill,
                             selected_sequence=self.spawn.sequence_id,
                             palette_variant=self.spawn.palette_variant,
                             generation_flags=self.spawn.generation_flags,
                             alternate_row=self.spawn.alternate_row)
        self.guard.runtime.next_frame()
        self.guard.guard_record = GuardRoomRecord(
            self.spawn.sequence_id, 0, self.spawn.life, False,
            self.spawn.row * 10, pending=False)
        self.guards = [self.guard]
        self.generation_points = (OpponentGenerationPoint.from_level(self.level, self.spawn.room)
                                  if self.level is not None else [])
        self.room_encounters = {self.spawn.room: (self.guards, self.generation_points)}

    def _load_room(self, room):
        if self.level is None:
            raise ValueError("Room changes require LEVL data")
        if room not in self.room_encounters:
            if struct.unpack_from(">h", self.level, 0x21a4)[0] not in (0, 2, 7):
                self.room_encounters[room] = ([], [])
                return
            guards = []
            for slot, spawn in enumerate(GuardSpawn.all_from_level(self.level, room)):
                state = SequenceState(spawn.sequence_id, current_x=spawn.x,
                                      target_x=spawn.x, facing=spawn.facing,
                                      actor_type=spawn.actor_type, level_kind=self.level_kind)
                fighter = Fighter(self.opponent_runtime(state),
                                  spawn.life, spawn.life, room, spawn.row,
                                  skill=spawn.skill, selected_sequence=spawn.sequence_id,
                                  palette_variant=spawn.palette_variant,
                                  generation_flags=spawn.generation_flags,
                                  alternate_row=spawn.alternate_row)
                fighter.final_clone = spawn.actor_type == 6
                fighter.runtime.next_frame()
                if spawn.skeleton_words:
                    from pop2.skeleton import Skeleton
                    fighter.skeleton = Skeleton.from_spawn(spawn)
                    fighter.skeleton.initialize(fighter, slot)
                elif spawn.actor_type == 10:
                    from pop2.flame_sword import FlameSword
                    fighter.flame_sword = FlameSword()
                    fighter.flame_sword.initialize(self, fighter)
                else:
                    words = spawn.guard_words
                    fighter.guard_record = (GuardRoomRecord(
                        words[4], words[5], words[9], bool(words[8]), words[0], words[14])
                        if words else GuardRoomRecord(spawn.sequence_id, 0, spawn.life, False, spawn.row * 10))
                guards.append(fighter)
            # GenerateOpponent 6:3be0 types a new opponent by DATA a5-0x5280
            # [set]: actor 2 for sets 0 and 7 (the temple's birdheads).
            points = (OpponentGenerationPoint.from_level(self.level, room)
                      if struct.unpack_from(">h", self.level, 0x21a4)[0] in (0, 7) else [])
            self.room_encounters[room] = (guards, points)

    def enter_room(self, room, row, *, crossing=False):
        """Keep the Prince and the visited room's NPC/generator objects intact."""
        previous_room = self.player.room
        self.ruins_meter_entry_frame = self.world_frame if crossing and room != previous_room else None
        previous_active = self.active_guards()
        self.entry_frame = self._last_loaded_opponent_frame(previous_active) if previous_room != room else None
        room_records = []
        if previous_room != room:
            for actor in previous_active:
                if actor.state.actor_type in (2, 4, 10) and not actor.final_jaffar:
                    view = self._project_fighter(actor, previous_room)
                    if view is not None:
                        room_records.append((actor, view))
        self._load_room(room)
        if getattr(self, 'ruins', None) is not None and previous_room != room:
            self.ruins.load_room(self, room, from_room=previous_room)
        self.player.room, self.player.row = room, row
        self.guards, self.generation_points = self.room_encounters[room]
        terrain = getattr(self, "terrain", None)
        direction = next((side for side in ('left', 'right', 'up', 'down')
                          if terrain is not None and previous_room != room
                          and terrain.neighbor(previous_room, side) == room), None)
        if direction is not None:
            for guard in previous_active:
                view = self._project_fighter(guard, previous_room)
                if (view is None or guard.room == room or guard.state.actor_type not in (2, 4, 10)
                        or guard.final_jaffar
                        or removed_on_room_save(guard)
                        or len(self.guards) >= 5):
                    continue
                # The east runner still has a chasm to cross. Keep him in
                # room 13 instead of resuming his run in room 29's bank.
                if (direction == 'left' and self._at_temple_east_ledge(view)
                        and view.selected_sequence != 100):
                    continue
                if opponent_follows_cut(view, direction, len(self.guards),
                                        in_destination=self._position_room(guard) == room,
                                        bridge_room=self._bridge_fight_room(view),
                                        kid_row=row):
                    self._carry_opponent(guard, room, previous_room, direction)
        for actor, view in room_records:
            if removed_on_room_save(actor):
                self.room_encounters[actor.room][0].remove(actor)
                continue
            if actor.room != room:
                self._store_opponent_record(actor, view)
            else:
                self._capture_opponent_record(actor, restart_living=False, cell=opponent_row_cell(actor.row))
        if previous_room != room:
            self._take_visible_side_records(room)
        self._select_opponent_bank(room)
        art = getattr(self, 'guard_art', None)
        if hasattr(art, 'select_room'):
            # InitOpps -> CheckLoadedOppSet 3:5278 loads the room's set.
            art.select_room(self.guards)
        self._restore_opponent_records()
        self._settle_entered_heaps()
        if self.ruins is not None:
            # PrepCut 2:53d8–53e2 selects from the rebuilt destination bank.
            head = self.ruins_opponent() if self.ruins_meter_entry_frame is not None else None
            self.ruins.cut_meter_head = head if head is not None and head.state.actor_type in (7, 8) else None
        if self.level_kind == 6 and room == FALSE_PRINCE_ROOM and previous_room != room:
            # PrepCut runs KeepTime (2:5374) before InitOpps (2:5394):
            # the crystals draw their waits before the copies draw facings.
            caverns = getattr(terrain, 'caverns', None)
            if caverns is not None:
                from pop2.final_scenery import prepare_room

                prepare_room(caverns, terrain, room, self.rng)
            # CheckSideRoomsForVisibleOpps 6:2b7e -> 6:3972, actor 6 in
            # native room 6 (6:39a2-39c8): each figure faces Rnd(1) - 1 on
            # entry, native -1 (left, port 0) or 0 (right, port 1).
            for actor in self.guards:
                if actor.state.actor_type == 6:
                    actor.state.facing = self.rng.randrange(2)
        self.guard = self._nearest_guard() or next(iter(self.active_guards()), None)

    def _take_visible_side_records(self, room):
        """CheckSideRoomsForVisibleOpps 6:2f4e-308a, first in InitOpps 2b7e:
        every record of the left neighbour with native X > 585 (0x249), or of
        the right one below 331 (0x14b), moves into the entered room (AddOpp
        358e, RemoveOpp 3462), X rebased by 510. The routine tests no actor
        type, life or pose: guards, skeletons and the flaming sword alike
        become records of the Kid's room. The palace's kind-3 exception
        (6:2fe8-300a) is handled by _select_opponent_bank, which keeps
        Jaffar's physical room separate from the active record's room.
        Native AddOpp drops a sixth record; the port leaves it in its room."""
        terrain = getattr(self, 'terrain', None)
        if terrain is None:
            return
        for side, offset in (('left', -510), ('right', 510)):
            source = terrain.neighbor(room, side)
            if source is None or source == room:
                continue
            if source not in self.room_encounters:
                # Native records exist from the level's start; the port builds
                # a room's on first need, so only when one would be visible.
                if (self._opponent_set() not in (0, 2, 7)
                        or not any(visible_side_opponent(spawn.x, side)
                                   for spawn in GuardSpawn.all_from_level(self.level, source))):
                    continue
                self._load_room(source)
            for actor in tuple(self.room_encounters[source][0]):
                if (len(self.guards) >= 5 or actor.final_jaffar or actor.final_path
                        or actor.state.actor_type not in (2, 4, 10)
                        or not visible_side_opponent(actor.state.target_x, side)):
                    continue
                self.room_encounters[source][0].remove(actor)
                actor.room = room
                actor.state.target_x += offset
                actor.state.current_x += offset
                # Like a carried actor (TransferOppInfo), it stands off the
                # room's floor until it walks in; no cut sends it back.
                x = actor.state.target_x
                actor.entry_x = x if not 0 <= x < 510 else None
                if actor.terrain_motion is not None:
                    actor.terrain_motion.room = room
                self.guards.append(actor)

    def _restore_opponent_records(self):
        for actor in self.active_guards():
            if actor.flame_sword is not None:
                restored = actor.flame_sword.restore_pending(self, actor)
                living = actor.flame_sword.native_alive
            elif actor.skeleton is not None:
                restored = actor.skeleton.restore_room(actor, actor.bank_slot)
                living = actor.skeleton.native_alive
            else:
                restored = actor.guard_record is not None and actor.guard_record.restore(
                    actor, actor.bank_slot, self._opponent_set())
                living = actor.native_alive
            if restored and living:
                self.player.state.callback_flag = 0
                self.advance_pause = self.attack_pause = 0

    def _settle_entered_heaps(self):
        """InitOpps 6:2cd4-2cee: each zero-cursor skeleton record of the
        Kid's room goes through SkelAddOpponent 4:198a when he enters it,
        after 2f4e has brought in the side rooms' visible records, so the
        edge settle (4:19f0) measures the X the record has then, with the
        Prince's frame of that entry. A room the port builds earlier (a
        side room, a debris check) is not settled until it is entered."""
        for actor in self.guards:
            if actor.skeleton is not None and actor.skeleton.settle_pending:
                actor.skeleton.settle_heap(self, actor)

    def _last_loaded_opponent_frame(self, actors):
        """The frame record LoadFrame left loaded when PrepCut (2:629a/62da)
        reaches InitOpps. The opponent pass 2:648c follows the Prince's
        (whose last LoadFrame is 2:6386, after his SEQS step) and loads each
        opponent of the room being left in slot order, again after its
        AnimChar (2:6512, 2:65e2); nothing in TestStrike, CheckStab, AddSFX,
        CheckAlert, the environment hook, ChangeMeters, CutAllOpponents or
        PrepCut before 2:5394 reloads one on an ordinary crossing. So the
        last such opponent's frame, from the set loaded for that room,
        stands; with none it is the Prince's. The port steps those
        opponents before the entry as FrameAdv does
        (ScenePrototype.finish_room_entry), so their poses are this frame's.
        Known difference: on level 5's bridge the environment hook
        (8:0252/063e) reloads slot 0 after the pass; the port runs that hook
        before the entry too (ScenePrototype.room_left_view) but does not
        record its load here. Executed natively over
        5,914 crossings (tools/probe_crossing_frame.py), it changes no heap
        settle. Only actors 2/4/10 are resolved (the only ones beside
        skeleton heaps); another last actor leaves the Prince's."""
        art = getattr(self, 'guard_art', None)
        if not actors or art is None or actors[-1].state.actor_type not in (2, 4, 10):
            return None
        frames = art.frames
        index = actor_frame_index(actors[-1].state)
        return frames[index] if 0 <= index < len(frames) else None

    def _opponent_set(self):
        return struct.unpack_from(">h", self.level, 0x21a4)[0] if self.level is not None else 0

    def crush_offscreen(self, blocks):
        """MakeRubble 5:3602-362c: debris outside the loaded room meets the
        saved records. ContactOppInfo 5:377e tests them; CrushOppInfo 6:2aa2
        leaves SEQS 22 at cursor 0, played on entering the room. Skeletons
        (set 2) are not killed this way, and the ruins have their own path."""
        if self._opponent_set() not in (0, 7):
            return
        from pop2.loose_floors import floor_hits_record

        active = self.active_guards()
        for block in blocks:
            if block.room is None or block.room == self.player.room:
                continue
            self._load_room(block.room)
            for guard in self.room_encounters[block.room][0]:
                if (guard.alive and guard.state.actor_type == 2 and guard.flame_sword is None
                        and not any(guard is other for other in active)
                        and floor_hits_record(block, guard.row, guard.state.target_x)):
                    guard.life = 0
                    guard.guard_record = GuardRoomRecord(
                        22, 0, 0, False, guard.row * 10 if guard.guard_record is None
                        else guard.guard_record.cell)

    def _capture_opponent_record(self, actor, *, restart_living, cell=None, update_height=True):
        if actor.flame_sword is not None:
            actor.flame_sword.store_room(actor, restart_living=restart_living)
        elif actor.skeleton is not None:
            actor.skeleton.store_room(actor, restart_living=restart_living, cell=cell)
        else:
            actor.guard_record = GuardRoomRecord.capture(
                actor, restart_living=restart_living, cell=cell, update_height=update_height,
                opponent_set=self._opponent_set())

    def _position_room(self, guard):
        # IsCharInKidRoom 6:46ca uses the cached supporting cell, not the
        # visible sprite's edge. Work on coordinates without moving the actor.
        terrain = getattr(self, 'terrain', None)
        art = getattr(self, 'guard_art', None)
        x = guard.state.target_x
        if art is not None:
            record = (art.record(guard.state) if guard.state.actor_type == 6
                      else art.frames[guard_frame_index(guard.state.action)])
            x = floor_contact_x(x, guard.state.facing, record)
        position = cut_opponent_position(terrain, guard.room, guard.row, character_column(x),
                                         guard.state.target_x, floor_y(guard.row) + guard.state.current_y)
        return position[0] if position is not None else None

    def _store_opponent_record(self, actor, view):
        # UpdateOppInfo 6:3186-3268 stores a non-following actor through
        # Cut, retaining its cursor rather than restarting a living record.
        column = self._supporting_column(view)
        inside = opponent_record_in_bounds(column, view.row)
        position = (view.room, view.row, column, view.state.target_x,
                    floor_y(view.row) + view.state.current_y)
        if not inside:
            position = cut_opponent_position(getattr(self, 'terrain', None), *position)
        source = self.room_encounters[actor.room][0]
        if position is None:
            source.remove(actor)
            return False
        room, row, _column, x, y = position
        self._load_room(room)
        destination = self.room_encounters[room][0]
        if destination is not source:
            # Preserve the existing port safeguard against a full bank losing
            # an actor. Native AddOpp can discard its incoming room record.
            if len(destination) >= 5:
                self._capture_opponent_record(actor, restart_living=False, update_height=False)
                return True
            source.remove(actor)
            destination.append(actor)
        actor.room, actor.row = room, row
        actor.state.target_x = actor.state.current_x = x
        actor.state.current_y = y - floor_y(row)
        if actor.terrain_motion is not None:
            actor.terrain_motion.room, actor.terrain_motion.row = room, row
        cell = opponent_record_cell(column, row) if inside else opponent_row_cell(row)
        self._capture_opponent_record(actor, restart_living=inside, cell=cell, update_height=inside)
        return True

    def _carry_opponent(self, guard, room, previous_room, direction):
        # TransferOppInfo preserves the current pose/cursor and world position.
        state = guard.state
        offset = self._room_offset(guard.room, previous_room)
        offset += 510 if direction == 'left' else -510 if direction == 'right' else 0
        state.current_x += offset
        state.target_x += offset
        if direction in ('up', 'down'):
            y = floor_y(guard.row) + state.current_y + (360 if direction == 'up' else -360)
            guard.row = character_row(y)
            state.current_y = y - floor_y(guard.row)
        self.room_encounters[guard.room][0].remove(guard)
        guard.room = room
        guard.entry_x = state.target_x if not 0 <= state.target_x < 510 else None
        if guard.terrain_motion is not None:
            guard.terrain_motion.room, guard.terrain_motion.row = room, guard.row
        self.guards.append(guard)

    def _select_opponent_bank(self, room):
        # InitOpps numbers the Kid room's records first. Visible side records
        # of types 2/4/10 were already moved into it (6:2f4e); the side view
        # below remains for others, older saves and fixtures that place an
        # actor beside the room without entering it.
        terrain = getattr(self, 'terrain', None)
        for side in ('left', 'right'):
            neighbor = terrain.neighbor(room, side) if terrain is not None else None
            if (neighbor is not None and neighbor not in self.room_encounters
                    and struct.unpack_from(">h", self.level, 0x21A4)[0] in (0, 2)
                    and any(visible_side_opponent(spawn.x, side)
                            for spawn in GuardSpawn.all_from_level(self.level, neighbor))):
                self._load_room(neighbor)
        for actors, _points in self.room_encounters.values():
            for actor in actors:
                actor.bank_room = None
        count = len(self.guards)
        for index, actor in enumerate(self.guards):
            actor.bank_room, actor.bank_slot = room, index
        for side in ('left', 'right'):
            neighbor = terrain.neighbor(room, side) if terrain is not None else None
            for actor in self.room_encounters.get(neighbor, ([], []))[0]:
                # Environment 6 admits kind 3 from the other palace room
                # even when it fails the side-room X test (6:2fe8-300a).
                palace_jaffar = (self.level_kind == 6 and actor.final_path
                                 and room in PALACE_ROOMS and neighbor in PALACE_ROOMS)
                if count < 5 and (palace_jaffar or visible_side_opponent(actor.state.target_x, side)):
                    actor.bank_room = room
                    actor.bank_slot = count
                    count += 1

    def active_guards(self):
        terrain = getattr(self, "terrain", None)
        if terrain is None:
            return list(self.guards)
        # The palace admits Jaffar from its other room regardless of X.
        # This also resumes an older save made with an unset bank_room.
        palace = self.level_kind == 6 and self.player.room in PALACE_ROOMS
        active = [guard for room, (guards, _points) in self.room_encounters.items()
                for guard in guards
                if room == self.player.room or guard.bank_room == self.player.room
                or palace and guard.final_path and room in PALACE_ROOMS]
        return sorted(active, key=lambda guard: guard.bank_slot)

    def _room_offset(self, source, destination):
        if source == destination:
            return 0
        terrain = getattr(self, "terrain", None)
        if terrain is not None:
            if terrain.neighbor(destination, "left") == source:
                return -510
            if terrain.neighbor(destination, "right") == source:
                return 510
            pending, visited = [(destination, 0)], {destination}
            for room, offset in pending:
                for direction, delta in (("left", -510), ("right", 510)):
                    neighbor = terrain.neighbor(room, direction)
                    if neighbor == source:
                        return offset + delta
                    if neighbor in self.room_encounters and neighbor not in visited:
                        visited.add(neighbor)
                        pending.append((neighbor, offset + delta))
        return None

    def _project_fighter(self, fighter, room):
        offset = self._room_offset(fighter.room, room)
        if offset is None:
            return None
        if offset == 0:
            return fighter
        state = replace(fighter.state, current_x=fighter.state.current_x + offset,
                        target_x=fighter.state.target_x + offset)
        return replace(fighter, room=room, runtime=SequenceRuntime(self.sequences, state))

    def visible_ruins(self):
        ruins = getattr(self, 'ruins', None)
        if ruins is None:
            return []
        if self.player.room not in ruins.rooms:
            # A restored save starts in a room the ruins host has not loaded.
            ruins.load_room(self, self.player.room)
        return ruins.living(self.player.room)

    def visible_guards(self):
        return [view for guard in self.active_guards()
                if (view := self._project_fighter(guard, self.player.room)) is not None]

    def health_opponent(self):
        # DrawOppMeter selects from the active NPC bank, including side-room
        # actors. Keep HUD selection separate from the sword-control target.
        candidates = []
        for guard in self.active_guards():
            if not guard.alive:
                continue
            offset = self._room_offset(guard.room, self.player.room)
            if offset in (-510, 0, 510):
                candidates.append((guard, self._project_fighter(guard, self.player.room)))
        selected = nearest_opponent(self.player, [view for _guard, view in candidates])
        guard = next((guard for guard, view in candidates if view is selected), None)
        # 3:4b64-4b76: actors 10 (the flaming sword), 11 and 0 have no meter;
        # the selected one clears it (4c9a) rather than passing to another.
        if guard is not None and guard.state.actor_type in (0, 10, 11):
            return None
        # 3:4b7a-4ba8: no meter for a skeleton fighting on level five's bridge.
        if guard is not None and guard.state.actor_type == 4 and self._bridge_fight_room(guard):
            return None
        ruins = getattr(self, 'ruins', None)
        if guard is None and ruins is not None:
            # The meter pass 2:546e reads the slot selected by PrepCut
            # even on later updates when that head has not yet been alerted.
            entry_head = ruins.cut_meter_head
            if (entry_head is not None and entry_head.alive and entry_head.room == self.player.room
                    and not entry_head.ruins.removed and entry_head.ruins.mode != 2):
                return entry_head
            if self.ruins_meter_entry_frame == self.world_frame:
                return None
            # Away from a cut, HeadGetAngry enables the ordinary meter.
            heads = [actor for actor in self.visible_ruins()
                     if actor.alive and actor.state.actor_type in (7, 8)
                     and actor.ruins.alert == 3 and actor.ruins.mode != 2]
            return nearest_opponent(self.player, heads)
        return guard

    def ruins_opponent(self):
        """The Prince's nearest living head or serpent (6:36f2), or None."""
        actors = [actor for actor in self.visible_ruins() if actor.alive]
        return nearest_opponent(self.player, actors) if actors else None

    def opponent_to_fight(self, *, native_alive=False):
        # OppToFight 6:2392-2492, used by PlayAmbient/TimeForNewAmbient.
        # Alert 1 (separated by a gap) qualifies too; sword reach is irrelevant.
        player = self.player
        if (self.rooftop_escape or not player.alive or player.state.actor_type == 1
                or player.state.sequence_mode == 13
                or player.state.animation_state in (3, 4)
                or player.state.action in (185, 242, 243, 266, 271)):
            return False
        bank = (self.guards if native_alive and getattr(self, '_local_opponent_bank', False)
                else self.active_guards())
        if any((_native_alive(guard) if native_alive else guard.alive) and guard.alert_mode > 0
               and guard.state.actor_type != 11 for guard in bank):
            return True
        # Ruins heads count by their -0x5024 state (3 angry, 1 fleeing);
        # serpents (type 11) never do.
        return any(actor.alive and actor.ruins.alert > 0 and actor.state.actor_type != 11
                   for actor in self.visible_ruins())

    def crossing_offset(self, old_room, room):
        """(dx, drow) that put a Kid rebased into `room` back in `old_room`'s
        terms, as before CutChar 6:4918 (X -/+510, Y +/-360 = 3 rows)."""
        terrain = getattr(self, 'terrain', None)
        if terrain is None or room == old_room:
            return 0, 0
        if terrain.neighbor(old_room, 'left') == room:
            return -510, 0
        if terrain.neighbor(old_room, 'right') == room:
            return 510, 0
        if terrain.neighbor(old_room, 'down') == room:
            return 0, 3
        if terrain.neighbor(old_room, 'up') == room:
            return 0, -3
        return 0, 0

    @contextmanager
    def leaving_room(self, room):
        """The frame that crosses into `room` before its cut: the opponent
        pass, TestStrike/CheckStab and CheckAlert of FrameAdv 2:626c-628c
        still see the room being left, with the Kid where his step left
        him, outside it; CutChar (CutAllOpponents 6:4394) rebases him only
        afterwards (X -/+510 at 6:489a/48ba, Y +/-360 at 6:48da/48f2). The
        port's terrain has already rebased him into `room`, so this shows
        his X or row in the old room's terms until the entry, and keeps
        whatever the pass did to him (moves, hits) when it gives them back."""
        player = self.player
        dx, drow = self.crossing_offset(player.room, room)
        state = player.state
        state.target_x += dx
        state.current_x += dx
        player.row += drow
        try:
            yield
        finally:
            state.target_x -= dx
            state.current_x -= dx
            player.row -= drow

    @contextmanager
    def _local_opponents(self, guard):
        # Side-room actors use a rebased coordinate view, never a teleport or
        # a replacement NPC. Restore the ownership lists even on an error.
        player, guards = self.player, self.guards
        local_bank = getattr(self, '_local_opponent_bank', False)
        active = self.active_guards()
        try:
            self._true_player = player
            self.player = self._project_fighter(player, guard.room) or player
            self.guards = [view for other in active
                           if (view := self._project_fighter(other, guard.room)) is not None]
            self._local_opponent_bank = True
            yield
        finally:
            # AnimCharTap's movement/noise flag is global, including views
            # rebased into a side room. Ordinary AutoCtrl consumes it.
            player.state.callback_flag = self.player.state.callback_flag
            self.player, self.guards = player, guards
            self._local_opponent_bank = local_bank

    def _chance(self, table, guard=None):
        # Rnd(255) includes 255; even a table entry of 255 can fail.
        return self.rng.randrange(256) < table[(guard or self.guard).skill]

    def notify_player_sequence(self, sequence_id):
        # CODE:6 0x2522/0x25ae: these timers belong to the encounter, not poses.
        if sequence_id in (75, 66):
            self.advance_pause = 15
        elif sequence_id in (92, 93):
            self.attack_pause = 9

    def decide_guard_intent(self, guard=None):
        """EnGarde's ordinary, single-opponent, supported-rooftop branches."""
        guard, player = guard or self.guard, self.player
        state, other = guard.state, player.state
        distance = opponent_distance(guard, player)
        low, high = strike_range(guard, player)
        if state.action < 150 or state.action == 166:
            return GuardIntent()
        if distance >= 39 and 102 <= other.action < 118 and other.animation_state == 5:
            return GuardIntent()
        bridge = self._bridge_fight_room(guard)
        if bridge and distance < high + 18 and self._bridge_engage(guard):
            # EnGarde 4:0a30-0a7e: a bridge skeleton allowed to press advances.
            return GuardIntent(advance=True)
        if distance < low:
            # EnGarde reads JumpSeq's selected ID (-0x502e), not the current
            # AnimChar resource. Retreat/turn history survives links to 227.
            if state.action != 171:
                return GuardIntent()
            if self.level is not None:
                if state.source_sequence_id == 60:
                    return self._turned_guard_close_intent(guard, distance, low)
                floor_clear = self._guard_floor_clear
                if self.level_kind == 2 and state.actor_type == 2 and guard.sword_drawn:
                    # Direct EnGarde 4:0a82-0adc uses the working foot column
                    # for the front and back checks before DoOppInput.
                    floor_clear = partial(floor_clear, column=self._supporting_column(guard))
                if state.source_sequence_id not in (57, 104) and floor_clear(guard, 1, 1):
                    return GuardIntent(advance=True)
                # EnGarde 4:0ae2-0b16: away from its bridge end it holds.
                return GuardIntent(retreat=floor_clear(guard, -1, 1)
                                   and not self._bridge_holds(guard))
            return GuardIntent(retreat=True)
        if distance >= high + 18:
            if self.attack_pause:
                return GuardIntent()
            # CODE:4 0x0c2a: attacks against an approaching run or jump need
            # neither a normal in-range check nor a probability-table roll.
            if state.facing != other.facing:
                if 7 <= other.action < 15:
                    return GuardIntent(strike=distance < 150)
                if 34 <= other.action < 44:
                    return GuardIntent(strike=distance < 186)
            return self._pursuit_intent(guard)
        if not player.sword_drawn or state.facing == other.facing:
            # InRange 0x048a: an unarmed/back-facing opponent is handled
            # directly, without consulting the normal strike table.
            if self.attack_pause:
                return GuardIntent()
            # InRange 4:04be-04e8: no advance away from the bridge end.
            return GuardIntent(strike=distance < high,
                               advance=distance >= high and not self._bridge_holds(guard))
        if distance >= high or bridge and self._bridge_engage(guard):
            # GenFight 4:1036-1056 hands a pressing bridge skeleton to OpponentClose.
            return self._close_intent(guard)
        # Defence and Strike both write inputs. GenCtrl then gives an attack
        # input priority over block, even if that attack pose cannot execute it.
        block = False
        # Defence 4:1206: the flaming sword never blocks.
        if other.action in (152, 153, 162) and state.actor_type != 10:
            table = PARRY_BLOCK_CHANCE if self.parry_timer else BLOCK_CHANCE
            block = self._chance(table, guard)
        strike = False
        if not self.attack_pause and other.action not in (169, 151):
            table = COUNTER_CHANCE if state.action in BLOCK_POSES else STRIKE_CHANCE
            strike = self._chance(table, guard)
        return GuardIntent(block=block, strike=strike)

    def _bridge_fight_room(self, guard):
        # roof_fight_room: level 5, rooms 7/10/12, row not 0 (4:0a30-0a58).
        level = getattr(self, 'level', None)
        return (level is not None and guard.row != 0
                and bridge_checked(struct.unpack_from('>H', level, 0x218a)[0], guard.room))

    def _bridge_near_end(self, guard):
        # 8:04a2: bridge column < 3 facing right, > 3 facing left.
        column = bridge_column(guard.room, self._supporting_column(guard))
        return column < 3 if guard.state.facing else column > 3

    def _kid_behind_bridge_gate(self):
        # 8:0424: room 7's gate open and the Prince at bridge column < 2.
        player = getattr(self, '_true_player', None) or self.player
        return (bridge_gate_open(getattr(self, 'terrain', None))
                and bridge_column(player.room, self._supporting_column(player)) < 2)

    def _bridge_engage(self, fighter, opponent=None, view=None):
        """8:02ae: may the bridge skeleton (or, for the automatic sword turn,
        the Prince) press forward against its opponent? `view` is the
        opponent in the fighter's coordinates; by default the Prince."""
        if opponent is None:
            opponent = getattr(self, '_true_player', None) or self.player
            view = self.player
        terrain = getattr(self, 'terrain', None)
        return bridge_engage(
            fighter.room, self._supporting_column(fighter), bool(fighter.state.facing),
            fighter.state.target_x, opponent.room, self._supporting_column(opponent),
            (view or opponent).state.target_x, opponent.sword_drawn,
            bridge_gate_open(terrain), *bridge_tension(terrain))

    def _bridge_holds(self, guard):
        return self._bridge_fight_room(guard) and not self._bridge_near_end(guard)

    def _turned_guard_close_intent(self, guard, distance, low):
        # EnGarde 4:0b1e-0c08: prefer space behind after a combat turn,
        # subject to the supporting-foot distance and the second rear cell.
        if (distance > 0 and self._guard_floor_clear(guard, -1, 1)
                and (self._guard_front_edge_distance(guard) <= 25
                     or low - distance <= 17 or self._guard_floor_clear(guard, -1, 2))):
            return GuardIntent(retreat=True)
        return GuardIntent(advance=self._guard_floor_clear(guard, 1, 1)
                           and not self._bridge_holds(guard))

    def _guard_front_edge_distance(self, guard):
        state = guard.state
        art = getattr(self, "guard_art", None)
        record = art.frames[guard_frame_index(state.action)] if art is not None else None
        contact = (floor_contact_x(state.target_x, state.facing, record)
                   if record is not None else state.target_x)
        return floor_edge_distance(contact, state.facing)

    def _close_intent(self, guard=None):
        guard = guard or self.guard
        if self._bridge_fight_room(guard) and self._bridge_engage(guard):
            # OpponentClose 4:1128-1154: a pressing bridge skeleton advances.
            return GuardIntent(advance=True)
        # OpponentClose 0x11a2: profile zero ignores the 15-frame advance pause.
        if guard.skill and self.advance_pause:
            return GuardIntent()
        if self._bridge_holds(guard):
            # OpponentClose 4:11b8-11da: no advance away from the bridge end.
            return GuardIntent()
        return GuardIntent(advance=self._chance(ADVANCE_CHANCE, guard))

    def _pursuit_intent(self, guard):
        # EnGarde 4:0c14/0fb8: both empty cells veto pursuit, not every
        # non-advancable cell. Collision and AutoCtrl handle the next obstacle.
        if self.level is not None:
            column = character_column(guard.state.target_x)
            direction = 1 if guard.state.facing else -1
            bridge = self._bridge_fight_room(guard)
            if all(self._guard_tile(guard, column + n * direction).kind
                   in EMPTY_TILES for n in (1, 2)):
                # 4:0fb8-0fd8: a pressing bridge skeleton does not back off.
                if bridge and self._bridge_engage(guard):
                    return GuardIntent()
                return GuardIntent(retreat=True)
            other = self.player.state
            moving = moving_fight_pose(other.action)
            if (guard.generation_flags and moving and guard.state.facing == other.facing
                    and other.animation_state != 7 and not bridge):
                self._resume_guard_run(guard)
                return GuardIntent()
        return self._close_intent(guard)

    def apply_guard_intent(self, intent, guard=None):
        """Original ordinary-NPC DoStrike/DoBlock/DoAdvance/DoRetreat gates."""
        guard = guard or self.guard
        state = guard.state
        if state.animation_state >= 2:
            return
        if intent.strike:
            if state.action in (157, 158, 170, 171, 165):
                # DoStrike 6:27bc-27e4: the flaming sword lunges with SEQS 109.
                select_sequence(guard, FLAME_STRIKE if state.actor_type == 10 else 58)
            elif state.action in BLOCK_POSES:
                select_sequence(guard, 66)
            return
        # CODE:6 0x24da: a parried block without a counter cancels into retreat.
        if state.action == 161:
            select_sequence(guard, 57)
            return
        if intent.block:
            if state.action in (158, 170, 171, 168, 165):
                # NPCs retreat at >=74; only pose 152 enables close SEQS:246.
                if opponent_distance(guard, self.player) >= 74:
                    if state.action in GUARD_POSES:
                        select_sequence(guard, 57)
                elif self.player.state.action == 152:
                    select_sequence(guard, 246)
            elif state.action == 167:
                select_sequence(guard, 61)
            return
        if state.action in GUARD_POSES:
            if intent.advance:
                # 6:1e1c: the flaming sword glides 13 pixels (SEQS 108).
                select_sequence(guard, FLAME_ADVANCE if state.actor_type == 10 else 86)
            elif intent.retreat:
                select_sequence(guard, 57)

    def choose_player_turn(self, frame_record=None, bounds=None):
        player, target = self.player, self.guard
        state = player.state
        ruins = getattr(self, 'ruins', None)
        if target is None and player.recovering and state.source_sequence_id == 94:
            # A head's bite can arm the Prince. SwordCtrl 6:2174-21fa
            # uses the ruins bank when the hurt track reaches mode 1.
            target = self.ruins_opponent()
        elif (target is None and ruins is not None and state.action in (156, 213)
              and ruins.has_retained_head_wound(player.room)):
            # SwordCtrl takes the ready strike or turn pose against the
            # next target while the defeated head still leaves the room.
            target = self.ruins_opponent()
        guard = self._project_fighter(target, player.room) if target is not None else None
        if (guard is None or not player.alive or not guard.alive
                or not player.sword_drawn or not player.targetable
                or not guard.targetable or not self._distance_routing(target)
                or state.animation_state >= 2
                or player.room != guard.room or player.row != guard.row):
            return False
        # CODE:6 0x2258-0x22ea: -15..330 stays in ordinary sword control.
        # A farther target behind selects the Prince's turn at 0x2770,
        # unless a voluntary turn switched it off (6:22a6, a5-0x5010 = 0),
        # the opponent is of type 6 (6:22ac) or, in level five's bridge
        # rooms off row 0, the Prince may press forward himself (6:22b4-22e4,
        # 8:02ae for the Prince against his opponent): OnAlert runs instead.
        if (opponent_distance(player, guard) >= -15 or not getattr(self, 'automatic_turn', True)
                or guard.state.actor_type == 6
                or self._bridge_fight_room(player)
                and self._bridge_engage(player, target, guard)):
            return False
        terrain = getattr(self, "terrain", None)
        offset = (terrain.combat_turn_offset(player.room, player.row, state, frame_record, bounds)
                  if terrain is not None and frame_record is not None else 0)
        select_sequence(player, PLAYER_COMBAT_TURN_SEQUENCE, offset=offset)
        return True

    def player_distance_routed(self):
        """SwordCtrl 6:2236-2274: does the distance routing claim this frame?

        It runs on a loose floor or shelf (CurrentCell 4:35a6 kinds 11/15) or
        against an opponent at alert 2 or more, and claims the frame (OnAlert
        or the turn) unless the opponent is farther ahead than 330. Otherwise
        SwordCtrl's last step runs: a pending Down calls PutSwordAway with no
        pose gate (6:2368-2386), anything else goes to OnAlert."""
        player, guard = self.player, self.guard
        if guard is None or not self._distance_routing(guard):
            return False
        view = self._project_fighter(guard, player.room)
        return view is not None and opponent_distance(player, view) < 331

    def _distance_routing(self, guard):
        # SwordCtrl 6:2236-224e: the Prince's own cell is a loose floor or
        # shelf (CurrentCell 4:35a6 kinds 11/15), or the opponent is at
        # alert 2 or more.
        player = self.player
        terrain = getattr(self, 'terrain', None)
        cell = (self._guard_tile(player, self._supporting_column(player)).kind
                if terrain is not None or self.level is not None else 0)
        if guard is None:
            return False
        ruins = getattr(guard, 'ruins', None)
        return cell in (11, 15) or (ruins.alert if ruins is not None else guard.alert_mode) >= 2

    def choose_voluntary_turn(self, frame_record=None, bounds=None):
        # SwordCtrl 6:22f2-2366: fresh Backward with Shift turns through the
        # same DoTurn (6:2638 -> 26b8), toggles the automatic-turn flag
        # a5-0x5010 (6:2344-2350) and stores the nearest native-ALIVE
        # candidate on the new side (6:2354-2362), or none.
        player = self.player
        state = player.state
        if (not player.alive or not player.sword_drawn or not player.targetable
                or state.animation_state >= 2):
            return False
        terrain = getattr(self, "terrain", None)
        offset = (terrain.combat_turn_offset(player.room, player.row, state, frame_record, bounds)
                  if terrain is not None and frame_record is not None else 0)
        select_sequence(player, PLAYER_COMBAT_TURN_SEQUENCE, offset=offset)
        self.automatic_turn = not getattr(self, 'automatic_turn', True)
        target = self._nearest_guard(-1 if state.facing else 1)
        if target is not None:
            self.guard = target
        else:
            self.target_cache = None
        return True

    def choose_player_bump(self, old_x=None):
        # FrameAdv 2:6c64-6daa interrupts unarmed overlap with an engaged,
        # opposing, grounded ordinary NPC. Running jumps reserve 63 pixels.
        player, guard = self.player, self.guard
        guard = self._project_fighter(guard, player.room) if guard is not None else None
        state = player.state
        if (guard is None or not player.alive or not guard.alive
                or not player.targetable or player.sword_drawn
                or state.actor_type == 1
                or guard.alert_mode < 2 or guard.state.animation_state >= 2
                or player.room != guard.room or player.row != guard.row
                or state.facing == guard.state.facing or state.vertical_velocity >= 59
                or not bump_opponent(guard.state.actor_type, guard.state.action,
                                     guard.selected_sequence)
                or player.controls_locked or state.sequence_id in (46, 47)):
            return False
        distance = abs(opponent_distance(player, guard))
        if distance > 24 and (state.sequence_id != 4 or distance >= 63):
            if old_x is None or state.sequence_id not in (3, 4):
                return False
            direction = 1 if state.facing else -1
            if (state.target_x - old_x) * direction <= 0:
                return False
            # Native distance adds 21 ahead of an opposing NPC. Preserve
            # that contact interval, but sweep a port frame's displacement:
            # SEQS:3 can advance 49 pixels and skip the whole interval.
            near, far = (41, -62) if state.sequence_id == 4 else (3, -24)
            start = (guard.state.target_x - old_x) * direction
            end = (guard.state.target_x - state.target_x) * direction
            if end > near or start < far:
                return False
            state.target_x = guard.state.target_x - min(near, start) * direction
        state.current_y = 0
        state.horizontal_velocity = state.vertical_velocity = 0
        if 246 <= state.action <= 261:
            state.target_x += -10 if state.facing else 10
        else:
            airborne = (state.action in (24, 25) or 40 <= state.action < 43
                        or 102 <= state.action <= 106)
            select_sequence(player, 46 if airborne else 47)
            player.runtime.next_frame()
            state.target_x += (10 if airborne else -10) * (1 if state.facing else -1)
        state.current_x = state.target_x
        return True

    def _advance_guard_death_song(self, guard):
        if guard.state.actor_type != 2:
            return
        # PlayerCtrl 4:3d24-3d70: register at zero, then count six NPC calls
        # while +0x18 is pending. Keep native_alive's bool meaning separate.
        if guard.death_song_frames < 0:
            guard.death_song_frames = 0
        elif guard.death_song_frames < 6:
            if guard.death_song_pending:
                guard.death_song_frames += 1
        elif guard.death_song_pending:
            guard.death_song_pending = False
            # AddOppSong 5:4c2c/4c9e-4cd4 and GetOppGenPtOnRow 6:3d28:
            # consume the flag even when combat/reinforcements suppress it.
            column = self._supporting_column(self.player)
            points = self.room_encounters.get(guard.room, ([], []))[1]
            reinforcements = any(point.remaining != 0
                                 and guard.row in (point.row, point.alternate_row)
                                 and abs(point.column - column) > 2 for point in points)
            if (self.level_kind != 5 and not self.opponent_to_fight(native_alive=True)
                    and not reinforcements):
                self.songs.append(189)

    def choose_guard_action(self, guard=None):
        guard, player = guard or self.guard, self.player
        state = guard.state
        if not guard.alive:
            # PlayerCtrl 4:3d64-3d6c registers zero HP before AutoCtrl,
            # including a reload whose visible pose initially sets ALIVE=-1.
            guard.death_registered = True
            guard.native_alive = False
            self._advance_guard_death_song(guard)
            if guard.final_jaffar and self.level_kind == 6:
                self._final_jaffar_dead(guard)
            if guard.skeleton is not None:
                guard.skeleton.native_alive = False
                if guard.skeleton.phase in ('active', 'rising'):
                    guard.skeleton.phase = 'collapsing'
        if guard.skeleton is not None and guard.skeleton.control(self, guard):
            return
        if guard.flame_sword is not None and guard.flame_sword.control(guard):
            return
        if not guard.alive:
            return
        if state.actor_type == 2:
            # Ordinary living GenCtrl arms the pending-cue word (6:0982-098a).
            guard.death_song_pending = True
            guard.death_song_frames = -1
        if self._returning_to_temple_ledge(guard):
            # Make room before the grab. The Prince changes logical rows in
            # the middle of the pull-up, while he still needs the landing.
            guard.alert_mode = 0
            if not guard.sword_drawn and state.action == 166:
                self._draw_guard_sword(guard)
            elif (guard.sword_drawn and not state.facing
                  and state.target_x - player.state.target_x < 2 * TILE_WIDTH
                  and self._guard_floor_clear(guard, -1, 1)):
                self.apply_guard_intent(GuardIntent(retreat=True), guard)
            elif not guard.sword_drawn and state.action in (192, 196):
                self._brake_guard(guard, 0)
            return
        if self.rooftop_escape or self._temple_gap_separates(guard):
            guard.alert_mode = 0
            guard.pursuing = False
            if (self.rooftop_escape and guard.room == SHIP_ROOM and guard.row == DOCK_ROW
                    and not guard.sword_drawn):
                self._watch_ship_departure(guard)
                return
            # In the Temple, the loose slab can still support a westbound
            # jump until its collapse starts.
            if not self.rooftop_escape and self._cross_intact_temple_slab(guard):
                return
            if guard.sword_drawn and state.action in GUARD_POSES and state.animation_state < 2:
                guard.sword_drawn = False
                select_sequence(guard, 77)
            elif (not self.rooftop_escape and not guard.sword_drawn and not state.facing
                  and 187 <= state.action <= 199 and guard.selected_sequence != 100
                  and state.target_x <= 7 * TILE_WIDTH):
                # A runner resuming after a camera cut can reach the braking
                # line between strides 192 and 196. Do not wait another stride.
                self._brake_guard(guard, 0)
            elif (not guard.sword_drawn and state.action in (192, 196, 212)
                  and guard.selected_sequence != 101
                  and (self.rooftop_escape or state.facing or self._supporting_column(guard) <= 6)):
                self._brake_guard(guard, 0)
            elif not self.rooftop_escape and state.action == 166 and state.facing:
                select_sequence(guard, 80)
            elif (not self.rooftop_escape and state.action == 166
                  and self._supporting_column(guard) > 6):
                self._resume_guard_run(guard)
            return
        if self.level is not None and not guard.sword_drawn:
            if guard.flame_sword is not None:
                return  # Its unarmed AutoCtrl paths are not recovered.
            self._choose_unarmed_guard_action(guard)
            bank = (self.guards if getattr(self, '_local_opponent_bank', False)
                    else self.active_guards())
            if bank and guard is bank[-1]:
                self.player.state.callback_flag = 0
            return
        # AutoCtrl 6:4ffa: EnGarde runs only until the Prince carries the
        # flame. After that an armed opponent bows, and stays bowed.
        if self._prince_imbued():
            if guard.selected_sequence != BOW_SEQUENCE and guard.flame_sword is None:
                self._bow_guard(guard)
            return
        if not player.alive:
            guard.alert_mode = 0
            if (state.actor_type != 4 and state.action in GUARD_POSES
                    and state.animation_state < 2):
                # EnGarde 4:09c0-09e2 -> OnAlert 6:2536-254c ->
                # 6:2592/25ee: lower the sword only at a ready pose
                # (6:25d4: the flaming sword glides on, SEQS 90).
                guard.sword_drawn = False
                select_sequence(guard, FLAME_GLIDE if state.actor_type == 10 else 77)
            return
        if guard.room != player.room or guard.row != player.row:
            return
        if state.action == 166 and state.sequence_id == 77:
            guard.sword_drawn = True
            # CODE:6 0x3ce0-0x3cf2: drawn sword and alert/engaged mode 3.
            guard.alert_mode = 3
            select_sequence(guard, 90)
            return
        if self.level is not None and guard.alert_mode in (1, 2):
            self._choose_waiting_guard_action(guard)
            return
        if guard.alert_mode != 3:
            return
        # SwordCtrl 6:22b4-22e4: a pressing bridge skeleton keeps its EnGarde
        # inputs instead of turning to a Prince behind it.
        if (opponent_distance(guard, player) < -15
                and not (self._bridge_fight_room(guard) and self._bridge_engage(guard))):
            # SwordCtrl 6:2206/22e6/26a8 permits ordinary-NPC turns in
            # modes 0/1, not just pose 171. SEQS:60 performs the facing flip.
            # 6:2690-26a6: type 10 cannot turn during its floor/rise poses.
            if (state.animation_state < 2
                    and not (state.actor_type == 10 and 213 <= state.action <= 217)):
                select_sequence(guard, 60)
            return
        self.apply_guard_intent(self.decide_guard_intent(guard), guard)

    def _nearest_guard(self, side=None):
        if getattr(self, '_local_opponent_bank', False):
            return nearest_opponent(self.player, self.guards, side)
        candidates = [(actor, view) for actor in self.active_guards()
                      if (view := self._project_fighter(actor, self.player.room)) is not None]
        selected = nearest_opponent(self.player, [view for _actor, view in candidates], side)
        return next((actor for actor, view in candidates if view is selected), None)

    @property
    def guard(self):
        # Effective Prince opponent for this frame (the native Opp record).
        return self.__dict__.get('_effective_guard')

    @guard.setter
    def guard(self, actor):
        # Explicit assignments (setup, room change, save load) set both the
        # persistent Prince target (native +0x3a) and the effective opponent.
        self._effective_guard = actor
        self.target_cache = actor

    def _sword_control_selects(self):
        # GenCtrl 6:056c-05e6 reaches SwordCtrl only for a living Prince with
        # sword state 1, outside animation modes 4/5/9.
        player = self.player
        return (player.alive and player.sword_drawn
                and player.state.animation_state not in (4, 5, 9))

    def refresh_target(self):
        # The native Prince target (+0x3a) persists. Its writers here:
        # removal from the active bank (2:66e8-672e) and the GenCtrl dead
        # branch for a registered death (6:0762-077c) both store the nearest
        # native-ALIVE actor; SwordCtrl 6:2174-21fa keeps a target with
        # positive HP regardless of facing, otherwise stores a found nearest.
        # The effective opponent is SwordCtrl's while it runs, else FrameAdv
        # Main 2:62f8-633e: an opposing-facing target is kept even if dead.
        # Physical source-room ownership is not active-bank membership.
        active = self.active_guards()
        cache = getattr(self, 'target_cache', None)
        if cache is not None and (not any(actor is cache for actor in active)
                                  or not _native_alive(cache)):
            cache = self._nearest_guard()
        if self._sword_control_selects():
            if cache is None or not cache.alive:
                cache = self._nearest_guard() or cache
            effective = cache if cache is not None and cache.alive else None
        elif cache is not None and cache.state.facing != self.player.state.facing:
            effective = cache
        else:
            effective = self._nearest_guard()
        self.target_cache = cache
        self._effective_guard = effective or next(iter(active), None)

    def update_guard_alerts(self):
        self.wake_skeletons()
        for guard in self.active_guards():
            with self._local_opponents(guard):
                self._update_guard_alert(guard)

    def wake_skeletons(self):
        for guard in self.active_guards():
            if guard.skeleton is not None:
                with self._local_opponents(guard):
                    guard.skeleton.try_wake(self, guard)
        if self._flame_wake_frame != self.world_frame:
            self.wake_flame_swords()

    def wake_flame_swords(self):
        # 4:14f0–151e / 13b6 scan the Kid room. A visible sword at a
        # neighbour's edge is moved into his room on entry (6:2f4e).
        for guard in self.active_guards():
            if guard.flame_sword is not None and guard.room == self.player.room:
                with self._local_opponents(guard):
                    guard.flame_sword.try_wake(self, guard)

    def prepare_flame_sword_wake(self, now, interval_seconds):
        # FrameAdv 2:6242–624a calls 4:14c6 before the Kid moves. The
        # wake test reads the preceding pose, including landing recovery.
        if self._guard_step_due(now, interval_seconds) and self._flame_wake_frame != self.world_frame:
            self._flame_wake_frame = self.world_frame
            self.wake_flame_swords()

    def shake_bones(self, room, row):
        for guard in self.active_guards():
            if guard.skeleton is None or guard.row != row:
                continue
            offset = self._room_offset(guard.room, room)
            if (offset == 0 or offset in (-510, 510)
                    and visible_side_opponent(guard.state.target_x,
                                              'left' if offset < 0 else 'right')):
                guard.skeleton.shake(guard)

    def _update_guard_alert(self, guard):
        # CODE:2 0x6e7e: nearest living enemy on either side can engage (3).
        # Other enemies wait (2); a wall blocks sight, a gap limits pursuit (1).
        primary = (self._nearest_guard(-1), self._nearest_guard(1))
        if (self.rooftop_escape or self._temple_gap_separates(guard)
                or self._returning_to_temple_ledge(guard)
                or not guard.alive or not self.player.alive or guard.room != self.player.room
                or guard.row != self.player.row
                or self.player.state.action == 0 or 217 <= self.player.state.action < 226
                or self.player.state.actor_type == 1):
            guard.alert_mode = 0
            return
        guard.alert_mode = alert_path_mode(
            lambda column: self._guard_tile(guard, column),
            self._supporting_column(guard), self._supporting_column(self.player), self.level_kind,
            floating=guard.state.actor_type == 10)
        if guard.alert_mode == 3 and not any(g is guard for g in primary):
            guard.alert_mode = 2
        if guard.alert_mode:
            guard.pursuing = True

    def _at_temple_east_ledge(self, guard):
        # Native room 13, middle row: columns 2-4 are open, 5 is loose,
        # and 6 is solid. Keep the Birdhead watching only from the east.
        return (guard.room == 12 and guard.row == 1
                and guard.state.actor_type == 2 and guard.state.level_kind == 2
                and self.level is not None and struct.unpack_from('>H', self.level, 0x218a)[0] == 13
                and not self._prince_imbued() and guard.state.target_x >= 5 * TILE_WIDTH)

    def _temple_gap_separates(self, guard):
        return (guard.room == self.player.room and self._at_temple_east_ledge(guard)
                and self._supporting_column(self.player) < 5)

    def _cross_intact_temple_slab(self, guard):
        state = guard.state
        if (state.facing or guard.sword_drawn or guard.generation_flags < 1
                or not self.player.alive or self.player.row != guard.row
                or self._supporting_column(self.player) > 1
                or not (state.action == 166 or 187 <= state.action <= 199)):
            return False
        slab = self._guard_tile(guard, 5)
        if slab.kind != 11:
            return False
        caverns = getattr(getattr(self, 'terrain', None), 'caverns', None)
        # A warning shake settles. A triggered collapse loses its support,
        # even on its first tick before the visible crack phase advances.
        key = slab.room, slab.row * 10 + slab.column
        triggered = caverns is not None and key in caverns.loose.active
        if not slab.foreground & 0x40 and (triggered or slab.foreground & 15):
            return False
        # SEQS 100 runs west across the slab before lifting off. From X350
        # its landing/brake puts the supporting foot on the west platform.
        takeoff = 350
        alignment = state.target_x - takeoff
        if alignment < -12:
            return False
        if alignment <= 16:
            select_sequence(guard, 100, offset=alignment)
        elif state.action == 166:
            self._resume_guard_run(guard)
        return True

    def _returning_to_temple_ledge(self, guard):
        player = self.player
        state = player.state
        if not (guard.room == player.room and self._at_temple_east_ledge(guard) and player.alive and state.facing
                and player.row in (1, 2) and 4 * TILE_WIDTH <= state.target_x < 7 * TILE_WIDTH):
            return False
        if state.source_sequence_id in (3, 4):
            return player.row == 1 and state.target_x < 6 * TILE_WIDTH
        return state.source_sequence_id in (7, 10, 12, 15, 21)

    def _supporting_column(self, fighter):
        # EnGarde 2:6f76-6f9c scans the stored supporting columns, not anchors.
        state = fighter.state
        art = getattr(self, "guard_art", None)
        frames = getattr(self, "player_frames", None)
        if state.actor_type in (2, 4, 10):
            record = art.frames[guard_frame_index(state.action)] if art is not None else None
        else:
            record = frames[state.action] if frames is not None else None
        contact = (floor_contact_x(state.target_x, state.facing, record)
                   if record is not None else state.target_x)
        return character_column(contact)

    def _running_to_ship(self, guard):
        # The Prince drops a row just before catching the hull. Let the
        # distant runners continue until the catch, leaving a gap for
        # the leader instead of stopping him at the screen boundary.
        state, prince = guard.state, self.player.state
        if (self.level_kind != 5 or guard.room != SHIP_ROOM or guard.row != DOCK_ROW
                or state.facing or state.target_x <= 8 * TILE_WIDTH
                or self.player.row != 2 or not 102 <= prince.action <= 106
                or prince.target_x >= 2 * TILE_WIDTH):
            return False
        return not any(g.alive and g.row == DOCK_ROW
                       and 0 < state.target_x - g.state.target_x < 2 * TILE_WIDTH
                       for g in self.guards)

    def _dock_guard_rank(self, guard):
        # A carried pursuer can be behind a newly generated runner. Use
        # their actual order on the dock, breaking ties by bank slot.
        state = guard.state
        return sum(other.alive and other.row == DOCK_ROW
                   and (other.state.target_x, other.bank_slot) < (state.target_x, guard.bank_slot)
                   for other in self.guards)

    def dock_guard_position(self, guard):
        ahead = self._dock_guard_rank(guard)
        if ahead >= len(DOCK_GUARD_POSITIONS):
            return 510, 0  # Keep any surplus pursuers at the room entrance.
        return DOCK_GUARD_POSITIONS[ahead]

    def _watch_ship_departure(self, guard):
        state = guard.state
        # A runner carried from the previous roof can still be hundreds of
        # pixels offscreen and block the next entry until gameplay freezes.
        # Pose 189 reaches 19 pixels left of the anchor. Leave even a
        # partially visible runner in stride at the 510-pixel boundary.
        if (guard.entry_x is not None and state.target_x >= 530
                and not state.facing and 186 <= state.action <= 199):
            rank = self._dock_guard_rank(guard)
            if rank < len(DOCK_RUN_INS):
                entry, sequence = DOCK_RUN_INS[rank]
                if state.target_x > entry:
                    guard.entry_x = state.target_x = entry
                    select_sequence(guard, sequence)
                    return
        stop, _ = self.dock_guard_position(guard)
        if state.action == 166:
            if state.facing:
                select_sequence(guard, 80)
            elif state.target_x >= stop + 28:  # First stride of SEQS 84.
                self._resume_guard_run(guard)
        elif 186 <= state.action <= 199 or state.action == 212:
            # Shorten the last stride on entry to SEQS 101. The braking
            # poses then stay planted, even if a runner arrived too close.
            if state.facing or guard.runtime.peek_frame().target_x < stop:
                if not state.facing:
                    state.target_x = min(state.target_x, stop)
                self._brake_guard(guard, 0)

    def finish_dock_arrivals(self):
        # The exit holds gameplay. Only finish runs and brakes already
        # underway on the flat dock, without new opponents or contacts.
        for guard in self.guards:
            state = guard.state
            if (guard.alive and guard.room == SHIP_ROOM and guard.row == DOCK_ROW
                    and not guard.sword_drawn and 186 <= state.action <= 201):
                self._watch_ship_departure(guard)
                guard.runtime.next_frame()
                state.current_x = state.target_x
                state.sound_events.clear()

    def _choose_unarmed_guard_action(self, guard):
        state, other = guard.state, self.player.state
        if guard.generation_flags >= 1 and state.action in (192, 196):
            self._choose_guard_jump(guard)
            return
        if state.action == 166:
            if not self.player.alive:
                return
            distance = opponent_distance(guard, self.player)
            # AutoCtrl 4:04fc and GenCtrl 4:4996; the step/noise flag can
            # request a turn but never overrides the close-behind draw.
            if guard.row == self.player.row and -27 <= distance < 0:
                draw = guard.alert_mode >= 2
            elif (other.callback_flag
                  or guard.alert_mode == 3 and distance < 0 and guard.selected_sequence != 77):
                if distance < -6:
                    select_sequence(guard, 80)
                return
            else:
                draw = 0 <= distance <= 663 and guard.alert_mode != 0
            if draw:
                self._draw_guard_sword(guard)
            return
        # CODE:4 057c tests odd running poses and the final jump pose 212.
        if not (194 <= state.action <= 199 and state.action & 1 or state.action == 212):
            return
        distance = abs(state.target_x - other.target_x)
        moving = moving_fight_pose(other.action)
        if moving:
            distance += 51 if state.facing == other.facing else -51
        elif not self.player.sword_drawn:
            distance += 51
        nearest = self._nearest_guard(-1 if state.facing else 1)
        crowd_distance = (127 if nearest is guard else
                          abs(state.target_x - nearest.state.target_x) if nearest else 0)
        direction = 1 if state.facing else -1
        # GetCellsInFront 4:39fc and the passing test 4:0606-0618 read the
        # column words (supporting foot), not the anchors.
        column = self._supporting_column(guard)
        front = self._guard_tile(guard, column + direction)
        target_row = (guard.room == self.player.room
                      and self.player.row in (guard.row, guard.alternate_row))
        if not target_row or not advancable_tile(front, state.actor_type):
            if not target_row and self._running_to_ship(guard) and advancable_tile(front, state.actor_type):
                return
            # AutoCtrl 4:0696-06d4 lets jump-capable runners reach their
            # takeoff poses, but never run into a low gate to do so.
            if (target_row and guard.generation_flags >= 1
                    and self._guard_front_edge_distance(guard) >= 39
                    and front.kind != 4):
                return
            self._brake_guard(guard, 0)
            return
        same_direction_run = moving and state.facing == other.facing and other.animation_state != 7
        # CODE:4 0x071e-0x0722 bypasses the spacing brake at >=102 while
        # chasing a same-facing run, but still checks passing/death below.
        spacing_brake = (not (same_direction_run and distance >= 102)
                         and (crowd_distance <= 126 or distance <= 178))
        player_column = self._supporting_column(self.player)
        passed_player = column > player_column if state.facing else column < player_column
        if (guard.row == self.player.row and spacing_brake) or passed_player:
            self._brake_guard(guard, 2)
        elif not self.player.alive or other.sequence_mode == 13:
            self._brake_guard(guard, 0)
        elif guard.skeleton is not None and exit_guarded(self, guard) and distance <= 127:
            # AutoCtrl 4:0780-0798: in the exit-guarded rooms a runner within
            # 127 pixels lunges straight into SEQS:87 with its sword drawn.
            select_sequence(guard, 87)
            guard.sword_drawn = True

    def _draw_guard_sword(self, guard):
        # GenCtrl 4:4996-49d4 for pose 166: eight pixels forward when the cell
        # behind (GetCellBehind 4:3a48, column word) is not advancable, then
        # DoEngarde 6:1e78. Its GetBarrDistances 4:5eae still reads the
        # column word and edges from before that AddCharX, but the new X.
        state = guard.state
        direction = 1 if state.facing else -1
        art = getattr(self, 'guard_art', None)
        terrain = getattr(self, 'terrain', None)
        column = self._supporting_column(guard)
        bounds = art.bounds(state, floor_y(guard.row)) if art is not None else None
        rear = self._guard_tile(guard, column - direction)
        if not advancable_tile(rear, state.actor_type):
            state.target_x += 8 * direction
            state.current_x = state.target_x
        guard.sword_drawn = True
        clearance = 0
        if art is not None and terrain is not None:
            record = art.frames[guard_frame_index(state.action)]
            clearance = terrain.step_boundary(guard.room, guard.row, state, record, bounds,
                                              column=column).clearance
        # DoEngarde 6:1ebe-1eda reserves eighteen pixels.
        if 0 < clearance < 18:
            state.target_x += (clearance - 18) * direction
            state.current_x = state.target_x
        select_sequence(guard, 90)

    def _prince_imbued(self):
        player = getattr(self, '_true_player', None) or self.player
        return player.state.sequence_mode == IMBUED_MODE

    def _bow_guard(self, guard):
        # 4:07fe: step back from a barrier closer than 68 pixels, then SEQS 110.
        # A level whose header byte 0x2196 is clear has no bow (6:500c).
        if self.level is None or not self.level[0x2196]:
            return
        state = guard.state
        art, terrain = getattr(self, 'guard_art', None), getattr(self, 'terrain', None)
        if art is not None and terrain is not None:
            record = art.frames[guard_frame_index(state.action)]
            boundary = terrain.step_boundary(guard.room, guard.row, state, record,
                                             art.bounds(state, floor_y(guard.row)))
            if boundary.clearance < 68 and boundary.barrier_type != 2:
                direction = 1 if state.facing else -1
                state.target_x += (boundary.clearance - 68) * direction
                state.current_x = state.target_x
        select_sequence(guard, BOW_SEQUENCE)

    def _brake_guard(self, guard, alert_mode):
        state = guard.state
        guard.alert_mode = alert_mode
        select_sequence(guard, 101)
        # AutoCtrl 4:07ae-07d6: the last jump pose gets a forward 12-pixel
        # correction if the cell behind (GetCellBehind 4:3a48, column word)
        # cannot support the braking pose.
        column = self._supporting_column(guard)
        direction = 1 if state.facing else -1
        rear = self._guard_tile(guard, column - direction)
        if state.action == 212 and not advancable_tile(rear, state.actor_type):
            state.target_x += 12 * direction
            state.current_x = state.target_x

    def _choose_guard_jump(self, guard):
        # AutoCtrl 4:0834 and DoRunJump 6:1c14, ordinary rooftop gaps.
        art = getattr(self, "guard_art", None)
        if art is None:
            return
        state = guard.state
        record = art.frames[guard_frame_index(state.action)]
        contact = floor_contact_x(state.target_x, state.facing, record)
        column, direction = character_column(contact), 1 if state.facing else -1
        kind = lambda n: self.terrain.tile(guard.room, column + direction * n, guard.row).kind
        if kind(3) not in EMPTY_TILES:
            return
        first = next(n for n in (1, 2, 3) if kind(n) in EMPTY_TILES)
        if (state.level_kind == 2 and guard.room == 12 and guard.row == 1 and direction < 0
                and kind(first - 1) == 11
                and struct.unpack_from('>H', self.level, 0x218a)[0] == 13):
            # The ordinary takeoff alignment falls short here. The aligned
            # pursuit across an intact slab is handled before ordinary AutoCtrl.
            self._brake_guard(guard, 2)
            return
        width = 1
        while width <= 4 and kind(first + width) in EMPTY_TILES:
            width += 1
        allowed = width < 4 or (width == 4 and self.rng.randrange(guard.generation_flags) == 0)
        # 4:0902-091e: level 13's native room 13 sends them over any gap,
        # until the Prince carries the flame.
        if not allowed and guard.room == 12 and not self._prince_imbued():
            allowed = struct.unpack_from('>H', self.level, 0x218a)[0] == 13
        # 4:093a-0948 permits a wider drop when +0x20 names another row.
        allowed |= guard.alternate_row is not None and guard.alternate_row != guard.row
        if not allowed:
            guard.alert_mode = 2
            select_sequence(guard, 101)
            return
        # Scan the 13-pixel look-ahead anchor; reserve 75 pixels for the NPC
        # takeoff (the Prince's equivalent reserves 48).
        look = state.target_x + 13 * direction
        col = character_column(look)
        clear = 0
        for n in range(1, 3):
            tile = self.terrain.tile(guard.room, col + direction * n, guard.row)
            if not advancable_tile(tile, state.actor_type) and tile.kind != 11:
                break
            clear += 1
        if clear < 2:
            adjustment = floor_edge_distance(look, state.facing) + clear * 51 - 75
            if not -31 <= adjustment < 15:
                adjustment = -13
            state.target_x += (13 + adjustment) * direction
            state.current_x = state.target_x
        select_sequence(guard, 100)

    def _choose_waiting_guard_action(self, guard):
        # WaitingEngarde 0x0c7e, ordinary first-rooftop unobstructed floor.
        front = self._nearest_guard(-1 if guard.state.facing else 1)
        if front is None:
            front = self._nearest_guard()
        if front is None:
            return
        if front is guard:
            # WaitingEngarde 4:0e94-0f0e: the nearest waiting opponent
            # backs away from an obstacle/gap/low gate if the rear is safe.
            if self.level is not None:
                distance = abs(self.player.state.target_x - guard.state.target_x)
                direction = 1 if guard.state.facing else -1
                column = character_column(guard.state.target_x)
                tile = self._guard_tile(guard, column + direction * (1 if distance < 51 else 2))
                if (tile.kind in OBSTACLE_TILES | EMPTY_TILES | {23}
                        or tile.kind == 4 and tile.foreground & 255 < 104):
                    if self._guard_floor_clear(guard, -1, 1):
                        self.apply_guard_intent(GuardIntent(retreat=True), guard)
            return
        distance = abs(front.state.target_x - guard.state.target_x)
        # GenFight 0x0f28 includes later NPC records, even corpses.
        index = next(i for i, g in enumerate(self.guards) if g is guard)
        clearance = 102 + 36 * sum(abs(g.state.target_x - guard.state.target_x) < 36
                                   for g in self.guards[index + 1:])
        close = (distance <= clearance + 24
                 and (front.state.facing != guard.state.facing or front.selected_sequence != 84))
        other = self.player.state
        moving = moving_fight_pose(other.action)
        same_direction_run = (moving and guard.state.facing == other.facing
                              and other.animation_state != 7)
        if close:
            passed_player = (guard.state.target_x < other.target_x if other.facing else
                             guard.state.target_x > other.target_x)
            if (same_direction_run and passed_player and guard.generation_flags
                    and self._guard_floor_clear(guard, 1, 3)):
                self._resume_guard_run(guard)
                return
            if distance < clearance and self._guard_floor_clear(guard, -1, 1):
                self.apply_guard_intent(GuardIntent(retreat=True), guard)
        elif guard.selected_sequence != 84 and self._guard_floor_clear(guard, 1, 3):
            if (guard.generation_flags and (same_direction_run
                    or front.selected_sequence == 84 and front.state.facing == guard.state.facing)):
                self._resume_guard_run(guard)
            else:
                self.apply_guard_intent(GuardIntent(advance=True), guard)

    def _resume_guard_run(self, guard):
        # CODE:4 0x011e does not run across alert-mode-1 obstacles.
        if guard.alert_mode != 1:
            select_sequence(guard, 102 if guard.state.actor_type == 4 else 84)
            guard.sword_drawn = False
            guard.alert_mode = 0

    def _guard_floor_clear(self, guard, direction, count, *, column=None):
        # DoOppInput 6:2c90-2ca0 normally indexes the anchor before GenCtrl.
        if column is None:
            column = character_column(guard.state.target_x)
        step = direction if guard.state.facing else -direction
        return all(advancable_tile(self._guard_tile(guard, column + step * n),
                                  guard.state.actor_type)
                   for n in range(1, count + 1))

    def _guard_tile(self, guard, column):
        terrain = getattr(self, 'terrain', None)
        if terrain is None:
            terrain = LevelMap(self.level)
        return terrain.tile(guard.room, column, guard.row)

    def has_jump_capable_runner_across_gap(self):
        player = self.player
        return any(guard.room == player.room and guard.row == player.row
                   and guard.alive and not guard.sword_drawn and guard.generation_flags >= 1
                   and guard.alert_mode == 1
                   and 186 <= guard.state.action <= 199 for guard in self.guards)

    def _uses_previous_generation_foot(self, point, climbing):
        if point.flags >= 1:
            return climbing
        state = self.player.state
        # 2:6252 and 6:3a22–3a2a read the stored Kid row and column before
        # movement. In level 13 room 11 this controls the Birdhead that
        # crosses the edge of opener 10:10 for the room-19 gate.
        return (point.flags == -1 and point.room == 10 and self.level_kind == 2
                and struct.unpack_from('>H', self.level, 0x218a)[0] == 13
                and state.actor_type == 0 and state.sequence_mode != 13)

    def generation_player_snapshot(self, *, climbing):
        if not any(point.remaining and self._uses_previous_generation_foot(point, climbing)
                   for point in self.generation_points):
            return None
        player = self.player
        state = replace(player.state)
        return replace(player, runtime=SequenceRuntime(self.sequences, state))

    def generate_opponents(self, generation_player=None):
        if self.level_kind == 6 and self.player.room == FINAL_COPY_ROOM:
            self._generate_final_jaffar()
            return
        # Count living NPCs in the generator's corridor, including offscreen
        # reinforcements that have not entered their owner room or seen Kid yet.
        blockers = list(self.guards)
        blockers.extend(view for guard in self.active_guards()
                        if guard.room != self.player.room and guard.alive
                        and (view := self._project_fighter(guard, self.player.room)) is not None)
        climb_changed_row = generation_player is not None and generation_player.row != self.player.row
        state = self.player.state
        # IsTimeToGenOpp 6:3f68–3f7e reads the preceding actor's foot
        # column. The room-32 Birdhead still occupies the generator's tile
        # for one update after its anchor has crossed the boundary.
        guard_column = (self._supporting_column if self.level_kind == 2
                        and state.actor_type == 0 and state.sequence_mode != 13 else None)
        for point in self.generation_points:
            sample_before_move = (generation_player is not None
                                  and self._uses_previous_generation_foot(point, climb_changed_row))
            player = generation_player if sample_before_move else self.player
            column = self._supporting_column(player)
            # CheckOppGenPts 6:3a2a selects the first active point through
            # GetOppGenPtOnRow 6:3d28 before checking its corridor and timer.
            if self.rooftop_escape and point.room == SHIP_ROOM:
                if len(self.active_guards()) >= 5 or not point.advance_dock(player, blockers):
                    break
            elif not point.active(player.row, column):
                continue
            elif not point.advance(player, blockers, self.world_frame, self.level,
                                   player_column=column, guard_column=guard_column):
                break
            armed = abs(point.column - column) <= 3 and point.life >= 6
            state = SequenceState(90 if armed else 84, current_x=point.x,
                                  target_x=point.x, facing=point.facing,
                                  actor_type=2, level_kind=self.level_kind)
            guard = Fighter(self.opponent_runtime(state), point.life, point.life,
                            point.room, point.row, sword_drawn=armed, skill=point.skill,
                            alert_mode=3 if armed else 0, entry_x=point.x,
                            selected_sequence=state.sequence_id, generation_flags=point.flags,
                            alternate_row=point.alternate_row, death_song_pending=True)
            guard.runtime.next_frame()
            guard.guard_record = GuardRoomRecord(
                state.sequence_id, 0, point.life, armed, point.row * 10, pending=False)
            guard.native_alive = True
            guard.bank_room, guard.bank_slot = self.player.room, len(self.active_guards())
            self.guards.append(guard)
            break
        self.refresh_target()

    def _generate_final_jaffar(self):
        # FinlWatchOpps 9:0874 supplies the room-3 record count. 9:03c8
        # increments that count before writing the new record.
        first = self.guards[0] if self.guards else None
        spawn = next_jaffar_spawn(
            len(self.guards), first.state.source_sequence_id if first else 0,
            first.row if first else 0, self.player.row, self.rng)
        if spawn is None:
            return
        x = scene_x(spawn.native_x)
        state = SequenceState(APPEAR_SEQUENCE, current_x=x, target_x=x,
                              facing=1 if spawn.facing_right else 0,
                              actor_type=2, level_kind=6)
        actor = Fighter(self.opponent_runtime(state), spawn.life,
                        spawn.life, self.player.room, spawn.row, skill=COPY_SKILL,
                        selected_sequence=APPEAR_SEQUENCE, palette_variant=3,
                        final_jaffar=True, native_alive=True,
                        # 9:04d6: the pending-cue word starts armed.
                        death_song_pending=True)
        actor.runtime.rng = self.rng
        actor.runtime.next_frame()
        # 9:04f2: AddSound(0xf3) as the copy appears.
        state.sound_events.append(SHIMMER_SOUND)
        actor.guard_record = GuardRoomRecord(APPEAR_SEQUENCE, 0, spawn.life, False,
                                             spawn.cell, pending=False)
        actor.bank_room, actor.bank_slot = self.player.room, len(self.guards)
        self.guards.append(actor)
        self.refresh_target()

    def _final_jaffar_dead(self, guard):
        """FinlCheckDeadOpp 9:00e2, run by GenCtrl 6:07b8-07d6 for a dead
        type-2 copy in native room 3 of environment 6. Until PlayerCtrl's
        count (death_song_frames) reaches 6 the native ALIVE word is that
        count; `final_alive` carries it from then on."""
        if guard.room != FINAL_COPY_ROOM:
            return
        alive = guard.final_alive
        if alive is None:
            alive = guard.death_song_frames
            if alive < DROP_ALIVE:
                return
        column = self._supporting_column(guard)
        tile = None
        terrain = getattr(self, 'terrain', None)
        if alive == DROP_ALIVE and terrain is not None:
            tile = terrain.tile(guard.room, column, guard.row)
        step = dead_copy_step(
            alive, guard.death_song_pending, guard.state.selected_sequence_id,
            tile.kind if tile is not None and tile.room is not None else 0,
            self._final_room_objects(guard.room), guard.row, column, self.rng)
        if step.drop:
            self.final_drops.append((guard.room, step.cell, drop_foreground(step.drop)))
        if step.vanish:
            select_sequence(guard, VANISH_SEQUENCE)
            guard.state.sound_events.append(SHIMMER_SOUND)
            if self.guard is guard:
                self.guard = None
        guard.final_alive = step.alive

    def _final_jaffar_removed(self, guard):
        """SEQS 239's -17: RemoveChar 4:48f8 takes the copy out of the
        room-3 bank, so FinlCheckGenOpp may bring another."""
        events = guard.state.sequence_events
        if not any(event[0] == -17 for event in events):
            return False
        events[:] = [event for event in events if event[0] != -17]
        bank = self.room_encounters.get(guard.room, ([], []))[0]
        if guard in bank:
            bank.remove(guard)
        for slot, other in enumerate(bank):
            other.bank_slot = slot
        if self.guard is guard:
            self.guard = None
        if guard.state.sound_events:
            self.player.state.sound_events.extend(guard.state.sound_events)
            guard.state.sound_events.clear()
        self.refresh_target()
        return True

    def _final_room_objects(self, room):
        """a5-0x43e6, the animated objects (trobs) of the room on screen.
        KeepTime 2:4fd0 adds one for each flask (TriggerFlask 5:1ce8), each
        cell of kinds 28/29/31/40/43 (5:20a0) and, in native rooms 6-8,
        each crystal or gargoyle cell (foreground 0x1000, 9:2068/233a);
        room 3's spider is kind 40. Neighbour edge cells are left out."""
        terrain = getattr(self, 'terrain', None)
        if terrain is None:
            return 0
        room = self.player.room
        count = 0
        for cell in range(30):
            tile = terrain.tile(room, cell % 10, cell // 10)
            if tile.kind in TROB_KINDS or (room in (5, 6, 7) and tile.foreground & 0x1000):
                count += 1
        return count

    def advance_guard(self):
        terrain = getattr(self, "terrain", None)
        if self.level_kind == 6 and self.player.room not in PALACE_ROOMS:
            self._relocate_final_jaffar()
        for guard in self.active_guards():
            if guard.state.actor_type == 6 and self.level_kind == 6:
                self._advance_final_figure(guard)
                continue
            if guard.state.actor_type == 6:
                # These scripted actors need CODE 9's path/copy controller.
                guard.runtime.next_frame()
                continue
            old_x = guard.state.target_x
            art = getattr(self, "guard_art", None)
            old_bounds = (art.collision_bounds(guard.state, floor_y(guard.row), guard.sword_drawn)
                          if art is not None else None)
            below_floor = (terrain is not None
                           and floor_y(guard.row) + guard.state.current_y > 484
                           and terrain.neighbor(guard.room, "down") is None)
            if (below_floor and guard.state.level_kind == 2
                    and guard.state.selected_sequence_id == 185):
                # FrameAdv 2:64f2-650e jumps straight to Move (2:6686)
                # below the temple floor. Keep the last pose/row until the
                # body reaches the void limit, then leave it there.
                if guard.state.animation_state == 9:
                    self._advance_guard_terrain(guard, old_x, old_bounds, tumble_below_floor=True)
                continue
            # Each remaining AutoCtrl call decrements the shared timers,
            # including calls for corpses, before that NPC's decision.
            if not below_floor:
                # FrameAdv 2:651a samples the sword before AutoCtrl.
                self._sample_flame_sword_piece(guard)
                self.parry_timer = max(0, self.parry_timer - 1)
                self.advance_pause = max(0, self.advance_pause - 1)
                self.attack_pause = max(0, self.attack_pause - 1)
                with self._local_opponents(guard):
                    self.choose_guard_action(guard)
            steps = guard.state.callback_counter
            if guard.final_jaffar:
                guard.runtime.rng = self.rng
            guard.runtime.next_frame()
            if guard.flame_sword is not None and self._physics_admitted(guard):
                # FrameAdv 2:65e6 samples the sword again after AnimChar and Move.
                self._sample_flame_sword_piece(guard)
            if guard.final_jaffar and self._final_jaffar_removed(guard):
                continue
            if guard.skeleton is not None:
                guard.skeleton.after_frame(guard)
                if (guard.state.callback_counter != steps
                        and guard.state.source_sequence_id == 216
                        and exit_guarded(self, guard)):
                    # AnimCharTap 4:311e-314a: each running footstep in the
                    # exit-guarded rooms adds twice the bank slot (AddCharX).
                    boost = 2 * guard.bank_slot
                    guard.state.target_x += boost if guard.state.facing else -boost
            self._select_guard_corpse_pose(guard)
            # Allow native offscreen entry; each room has its own floor extent.
            entry = guard.entry_x or 0
            low, high = min(0, entry), max(self.platform_edge, entry)
            if (terrain is not None and getattr(self, "guard_art", None) is not None
                    and guard.flame_sword is None):
                self._advance_guard_terrain(guard, old_x, old_bounds)
            else:
                # CheckFloor 4:35ca skips the floating sword; its barrier
                # collisions without a body shape are not recovered, so it
                # stays within its room's floor extent.
                guard.state.target_x = max(low, min(high, guard.state.target_x))
            guard.state.current_x = guard.state.target_x
            if 0 <= guard.state.target_x < 510:
                guard.entry_x = None
            if guard.recovering and guard.state.sequence_id == 227:
                guard.recovering = False
        # FrameAdv 2:6740-6742 clears this frame's noise even when the
        # bank ends with a corpse or an armed guard (or is empty).
        self.player.state.callback_flag = 0

    def remove_tumbled_guards(self):
        """CutOpponent 6:424c after PrepCut (2:62a8), for temple tumbles."""
        if self.level_kind != 2 or getattr(self, 'terrain', None) is None:
            return
        bank = self.active_guards()
        previous_count = len(bank)
        slot = 0
        while slot < len(bank):
            guard = bank[slot]
            state = guard.state
            if (state.actor_type == 2 and state.source_sequence_id == 185
                    and floor_y(guard.row) + state.current_y >= VOID_DEATH_Y
                    and self._position_room(guard) is None):
                # UpdateOppInfo 6:3186/3268 removes a record whose Cut has
                # no destination. The next slot shifts down before 6:4362
                # advances the index, so it is checked on the next pass.
                self.room_encounters[guard.room][0].remove(guard)
                guard.bank_room = None
                bank.pop(slot)
            slot += 1
        if len(bank) != previous_count:
            for slot, guard in enumerate(bank):
                guard.bank_slot = slot
            self.refresh_target()

    def final_prince_view(self):
        from pop2.final_tower import PrinceView

        player = self.player
        counter = getattr(self, 'player_death_counter', -1)
        alive = -1 if player.alive else max(0, counter if counter is not None else 0)
        state = player.state
        return PrinceView(alive, state.selected_sequence_id, state.actor_type or 0,
                          state.action, state.animation_state, state.facing,
                          player.room, player.row, state.target_x)

    def _advance_final_figure(self, figure):
        """One opponent frame of a type-6 figure: AutoCtrl 6:4efe -> 9:08e8
        (9:1526 in native room 6), then AnimChar. SEQS 196/240 end in -17,
        RemoveChar 4:48f8."""
        from pop2.final_tower import COPY_ROOM, SHIMMER_SONG, copy_control

        state = figure.state
        # 9:08e8 chooses by the record's room, not by the figure: a palace
        # Jaffar fallen into native room 6 runs the copies' controller.
        if figure.final_path and figure.room != COPY_ROOM:
            self._advance_final_path(figure)
            return
        if figure.room == COPY_ROOM:
            frames = getattr(self, 'player_frames', None)
            count = len(self.room_encounters.get(figure.room, ([], []))[0])
            if frames is not None:
                decision = copy_control(figure, self.final_prince_view(), count, frames)
                if decision.turn:
                    state.facing = 1 - state.facing
                if decision.x_offset:
                    state.target_x += decision.x_offset if state.facing else -decision.x_offset
                    state.current_x = state.target_x
                if decision.sword_drawn is not None:
                    figure.sword_drawn = decision.sword_drawn
                if decision.sound is not None:
                    state.sound_events.append(decision.sound)
                if decision.sequence is not None:
                    select_sequence(figure, decision.sequence)
        figure.runtime.rng = self.rng
        figure.runtime.next_frame()
        state.current_x = state.target_x
        if any(event[0] == -17 for event in state.sequence_events):
            state.sequence_events.clear()
            self._remove_final_figure(figure)
        else:
            state.sequence_events.clear()
        # AnimCharTap 4:3166-317e sends SEQS 240's JafPoof to AddSong.
        # SEQS 196's dissolve (260) can play alongside it on the effects bus.
        for cue in state.sound_events:
            if cue == SHIMMER_SONG:
                self.final_songs.append(cue)
            else:
                self.player.state.sound_events.append(cue)
        state.sound_events.clear()

    def _final_view(self, fighter, record):
        from pop2.final_path import Figure

        state = fighter.state
        column = character_column(floor_contact_x(state.target_x, state.facing, record))
        return Figure(state.action, state.selected_sequence_id, 0 if state.facing else -1,
                      state.target_x + NATIVE_X_ORIGIN, column, fighter.row, fighter.room + 1,
                      fighter.life, -1 if fighter.sword_lost else 1 if fighter.sword_drawn else 0,
                      state.actor_type or 0, state.sequence_mode)

    def _advance_final_path(self, figure):
        """AutoCtrl 9:16fe for the final Jaffar, then AnimChar, the Kid's
        terrain rules with separate room coordinates for the active bank."""
        from pop2.final_magic import BURN_SEQUENCE
        from pop2.final_path import Controller, PathInfo
        from pop2.final_tower import FATAL_DAMAGE

        frames = getattr(self, 'player_frames', None)
        state = figure.state
        # A fatal fireball locks the palace view until SEQS 230 completes.
        # Keep the burn poses advancing without letting the chase select a
        # stop or a floor check replace the burn with a fall.
        burning = state.selected_sequence_id == BURN_SEQUENCE
        has_terrain = frames is not None and getattr(self, 'terrain', None) is not None
        if figure.final_info is None:
            figure.final_info = PathInfo()
        old_x = state.target_x
        if has_terrain and not burning:
            player = self.player
            prince = replace(self._final_view(player, frames[player.state.action]),
                             turns=getattr(self, 'final_turns', 0))
            # The active record stays in the Kid's bank until the view
            # changes. Path columns, raw X comparisons and distance all
            # read that record; terrain controls use the physical room.
            view = self._project_fighter(figure, player.room)
            jaffar = self._final_view(view, frames[state.action])
            kid = _FinalKid(self, figure, frames, view)
            for event in Controller(jaffar, prince, figure.final_info, frames, kid).run():
                if event[0] == 'sound':
                    state.sound_events.append(event[1])
                elif event[0] == 'kill' and player.alive and not getattr(self, 'god_mode', False):
                    # 9:14c8: the Prince takes SEQS 71, sound 12, 100 points
                    # (DecLifePts 4:34f2) and death method 17 (4:3196).
                    player.life = max(0, player.life - FATAL_DAMAGE)
                    player.sword_drawn = False
                    select_sequence(player, 71)
                    player.runtime.next_frame()
                    self.final_events.append(CombatEvent('death', 'player', 17, fatal_opponent=6))
                elif event[0] == 'dissolve':
                    # 9:177e-17bc: his drawn sword is taken: SEQS 241,
                    # AddSong 264 and armed -1.
                    player.sword_drawn = False
                    player.sword_lost = True
                    select_sequence(player, event[1])
                    self.final_songs.append(event[2])
                    self.final_events.append(CombatEvent('disarm', 'player', sound=0))
        figure.runtime.rng = self.rng
        figure.runtime.next_frame()
        state.current_x = state.target_x
        state.sequence_events.clear()
        if has_terrain and not burning:
            self._final_path_terrain(figure, frames, old_x)

    def _final_path_terrain(self, figure, frames, old_x):
        from pop2.final_path import LEDGE_SEQUENCES

        state = figure.state
        if state.engine_counter:
            # SEQS -3/-4 change the floor row.
            figure.row += state.engine_counter
            state.current_y -= state.engine_counter * TILE_HEIGHT
            state.engine_counter = 0
        if figure.terrain_motion is None:
            figure.terrain_motion = TerrainMotion(figure.room, figure.row)
        motion = figure.terrain_motion
        motion.room, motion.row = figure.room, figure.row
        if not hasattr(self, 'final_physics'):
            self.final_physics = RooftopPhysics(self.terrain, frames)
        bounds = lambda view=None: self.guard_art.bounds(
            state if view is None else view, floor_y(motion.row))
        self.final_physics.advance(
            motion, figure.runtime, old_x, bounds(), frame_record=frames[state.action],
            bounds_for_state=bounds, cut_enabled=False,
            protected=state.sequence_id in LEDGE_SEQUENCES,
            # FrameAdv's opponent pass (2:65da-6602) gives him no Collide:
            # its only wall contact, EnemyCollide 4:62b0, exits at 4:6310
            # unless armed (a5-0x503c == 1), and 9:16fe never arms him.
            barriers=False)
        state.current_x = state.target_x
        figure.row = motion.row
        # Normalize physical coordinates for terrain and rendering.
        # A fall through native room 7's bottom gaps leads to room 6,
        # where 9:08e8 runs the copies' controller.
        # The row word is GetRow 4:3afa of Y, not the floor a fall lands on.
        native_row = character_row(floor_y(figure.row) + state.current_y)
        for side, delta, rows in (('left', 510, 0), ('right', -510, 0),
                                  ('down', 0, -3), ('up', 0, 3)):
            outside = {'left': state.target_x < 0, 'right': state.target_x >= 510,
                       'down': native_row > 2, 'up': native_row < 0}[side]
            neighbor = self.terrain.neighbor(figure.room, side) if outside else None
            if neighbor is not None:
                if neighbor not in self.room_encounters:
                    self._load_room(neighbor)
                palace_crossing = figure.room in PALACE_ROOMS and neighbor in PALACE_ROOMS
                self.room_encounters[figure.room][0].remove(figure)
                self.room_encounters[neighbor][0].append(figure)
                figure.room = motion.room = neighbor
                figure.row = motion.row = figure.row + rows
                state.target_x += delta
                state.current_x = state.target_x
                # CutOpponent 6:429c-42a2 skips the live record at Y < 730.
                # A sideways jump keeps advancing in the original bank.
                if not palace_crossing and neighbor != self.player.room:
                    figure.bank_room = None
                if self.guard is figure:
                    self.guard = None
                break

    def _relocate_final_jaffar(self):
        """JaffarUpdateOppInfo 9:185a: away from the palace, a Jaffar
        travelling to a position is put there at once, standing (SEQS 2).

        SetSpecialOppInfo 6:3432-343e calls it for every type-6 record it
        saves, whatever its room. 9:185a never writes the room word: a
        Jaffar fallen into native room 6 is placed at the position's cell
        and X in room 6 itself, and there 9:1526 sends the last figure back
        to the palace (SEQS 240, 9:19fa)."""
        from pop2.final_path import POSITIONS
        from pop2.final_tower import COPY_ROOM

        for room in (*PALACE_ROOMS, COPY_ROOM):
            for figure in tuple(self.room_encounters.get(room, ([], []))[0]):
                info = figure.final_info
                if not figure.final_path or info is None or info.pos == info.prev:
                    continue
                info.prev = info.pos
                target = POSITIONS[info.pos]
                destination = (room if room not in PALACE_ROOMS else
                               PALACE_ROOMS[1] if target.column >= 10 else PALACE_ROOMS[0])
                # 9:18ca-18d2: X + 10, which lies inside the arrival window
                # HoneIn 9:0dac tests in the target room's coordinates. (The
                # 18d6 room-8 adjustment applies to the record's own room.)
                x = target.x1 + 10
                if destination != room:
                    if destination not in self.room_encounters:
                        self._load_room(destination)
                    self.room_encounters[room][0].remove(figure)
                    self.room_encounters[destination][0].append(figure)
                figure.room, figure.row = destination, target.row
                state = figure.state
                state.target_x = state.current_x = x - NATIVE_X_ORIGIN
                state.current_y = 0
                state.facing = 1 if target.facing == 0 else 0
                if figure.terrain_motion is not None:
                    figure.terrain_motion = TerrainMotion(destination, target.row)
                select_sequence(figure, 2)
                figure.runtime.next_frame()

    def _remove_final_figure(self, figure):
        """RemoveChar 4:48f8. In native room 6 of environment 6, the last
        figure (selected SEQS 240) leaving while the Prince lives is not
        removed: 9:19fa moves it to the palace as the final Jaffar."""
        from pop2.final_tower import COPY_ROOM, SHIMMER_SEQUENCE

        guards = self.room_encounters.get(figure.room, ([], []))[0]
        if figure in guards:
            guards.remove(figure)
        if (figure.room == COPY_ROOM and figure.state.selected_sequence_id == SHIMMER_SEQUENCE
                and self.player.alive):
            self._transfer_final_jaffar(figure)
        if self.guard is figure:
            self.guard = None
        self.refresh_target()

    def _transfer_final_jaffar(self, figure):
        """9:19fa: column 17, row -3 and native X 1132 from room 6 are native
        room 8 (up to 7, right to 8), column 7, row 0, X 622, with the
        facing of path position 0 (a5-0x2a02: -1, left); SEQS 2."""
        from pop2.final_tower import FINAL_ROOM, FINAL_START_X

        if FINAL_ROOM not in self.room_encounters:
            self._load_room(FINAL_ROOM)
        state = figure.state
        figure.room, figure.row = FINAL_ROOM, 0
        state.target_x = state.current_x = FINAL_START_X
        state.current_y = 0
        state.facing = 0
        figure.sword_drawn = False
        figure.targetable = True
        figure.final_path = True
        from pop2.final_path import PathInfo

        # The LEVL record's +0x1c/+0x1e/+0x20 words are zero for all four
        # room-6 records; 9:19fa clears +0x22 only, and UpdateOppInfo's cut
        # (6:3208-3216) carries the words over, so a palace Jaffar sent back
        # from room 6 keeps his path state.
        if figure.final_info is None:
            figure.final_info = PathInfo()
        select_sequence(figure, 2)
        figure.runtime.next_frame()
        figure.bank_room = None
        self.room_encounters[FINAL_ROOM][0].append(figure)

    def _flame_sword_piece(self, guard):
        art = getattr(self, 'guard_art', None)
        state = guard.state
        if art is None or state.action == 0:
            return -1
        record = art.frames[guard_frame_index(state.action)]
        return art.attachments[record.afrm_index][1]

    def _sample_flame_sword_piece(self, guard):
        flame = guard.flame_sword
        if flame is not None:
            flame.setup_piece(self._flame_sword_piece(guard))

    def _present_flame_swords(self):
        # SetupOpponent 3:0ef8 and 0f3e use the pose left by the strike pass.
        for guard in self.active_guards():
            flame = guard.flame_sword
            if flame is None or guard.room != self.player.room:
                continue
            piece = self._flame_sword_piece(guard)
            if piece < 0:
                flame.piece = None
            else:
                flame.present(guard, piece, self.rng)

    def _physics_admitted(self, guard):
        # FrameAdv 2:6550-65d6: Move, the terrain checks, EnemyCollide and
        # CheckGateForOpp run for an opponent with native X 54..869 in the
        # Kid room's frame (Y <= 730 or a room below); outside it only on
        # levels 11/13 above Y 730, level five's bridge rooms 7/10/12 off
        # row 0, or the palace rooms 7-8. AnimChar still moves it.
        terrain, level = getattr(self, 'terrain', None), getattr(self, 'level', None)
        if terrain is None or level is None:
            return True
        offset = self._room_offset(guard.room, self.player.room)
        x = guard.state.target_x + (offset or 0) + NATIVE_X_ORIGIN
        y = floor_y(guard.row) + guard.state.current_y
        if 54 <= x <= 869 and (y <= 730 or terrain.neighbor(guard.room, 'down') is not None):
            return True
        number = struct.unpack_from('>H', level, 0x218a)[0]
        environment = struct.unpack_from('>H', level, 0x2186)[0]
        if number in (11, 13) and y < 730:
            return True
        if guard.row != 0 and number == 5 and guard.room in (6, 9, 11):
            return True
        return guard.room in (6, 7) and environment == 6

    def _advance_guard_terrain(self, guard, old_x, old_bounds=None, *, tumble_below_floor=False):
        if guard.skeleton is not None and guard.skeleton.phase == 'lava':
            return
        if not tumble_below_floor and not self._physics_admitted(guard):
            return
        if guard.terrain_motion is None:
            guard.terrain_motion = TerrainMotion(guard.room, guard.row)
        motion = guard.terrain_motion
        motion.room, motion.row = guard.room, guard.row
        old_room = guard.room
        if not hasattr(self, "guard_physics"):
            # The flaming sword has no terrain physics (CheckFloor 4:35ca).
            # LoadFrame 4:2b0e: Birdhead.rsrc's 108 frames reach pose 256
            # (SEQS 190, a hurt birdhead's landing); the port stopped at 254.
            source = getattr(self.guard_art, 'default', self.guard_art).frames
            frames = {action: source[guard_frame_index(action)]
                      for action in (*range(149, 257), *range(102, 107))
                      if guard_frame_index(action) < len(source)}
            self.guard_physics = RooftopPhysics(self.terrain, frames)
        bounds = lambda: self.guard_art.bounds(guard.state, floor_y(motion.row))
        collision_bounds = lambda: self.guard_art.collision_bounds(
            guard.state, floor_y(motion.row), guard.sword_drawn)
        # FrameAdv 2:65da–6674 leaves a stationary heap in its room when
        # only the edge of its shaking sprite crosses the room boundary.
        parked_heap = (guard.skeleton is not None and guard.skeleton.phase == 'dormant'
                       and not motion.falling and old_x == guard.state.target_x)
        events = self.guard_physics.advance(
            motion, guard.runtime, old_x, bounds(), sword_drawn=guard.sword_drawn,
            bounds_for_state=bounds, cut_enabled=guard.entry_x is None and not parked_heap, alive=guard.alive,
            old_bounds=old_bounds, collision_bounds_for_state=collision_bounds,
            native_alive=_native_alive(guard), tumble_below_floor=tumble_below_floor)
        guard.room, guard.row = motion.room, motion.row
        if (guard.state.actor_type == 2 and motion.scream_played
                and any(event.kind in ('land', 'lava', 'damage')
                        or event.kind == 'death' and event.impact for event in events)):
            # Native impact FX replace cue 30. Preserve that stop with mixing,
            # including a slab impact which leaves the body falling onward.
            self.sound_stops.add(30)
            if not motion.falling:
                motion.scream_played = False
        guard.targetable = not motion.falling and not motion.dead
        for event in events:
            if event.kind == "fall" and guard.state.level_kind == 2:
                # StartFall 4:4ca8-4cb2 clears armed before spike checks.
                # The Prince already consumes this event in the scene.
                guard.sword_drawn = False
            elif event.kind == "death":
                guard.life = 0
                if guard.skeleton is not None and not motion.falling:
                    guard.skeleton.collapse(guard, landing=True, encounter=self)
                    guard.runtime.next_frame()
                    motion.dead = False
            elif event.kind == "land":
                guard.life = max(0, guard.life - event.damage)
                guard.sword_drawn = True
        level = getattr(self, "level", None)
        if (guard.room != old_room and motion.falling and level is not None
                and bridge_checked(struct.unpack_from('>H', level, 0x218a)[0], old_room)
                and self.terrain.neighbor(old_room, "down") == guard.room):
            # IsBrgGateOpen 8:035e-0392: an opponent falling out of the bridge
            # rooms' bottom is removed (RemoveChar) instead of carried below.
            self.room_encounters[old_room][0].remove(guard)
            return
        if guard.room != old_room:
            # TransferOppInfo keeps the actor's life, palette and sequence.
            self._load_room(guard.room)
            self.room_encounters[old_room][0].remove(guard)
            self.room_encounters[guard.room][0].append(guard)

    def _select_guard_corpse_pose(self, guard):
        if guard.state.actor_type == 4 or guard.state.action != 185 or self.level is None:
            return
        # GetOppDeadSeq 4:0074-010a / FrameAdv 2:6544: the corpse variant
        # follows the bank slot, not a random choice.
        guards = self.room_encounters[guard.room][0]
        index = (guard.bank_slot if guard.bank_room == self.player.room else
                 next(i for i, other in enumerate(guards) if other is guard))
        corpse = corpse_sequence(self._opponent_set(), guard.state.level_kind, index)
        if corpse is not None:
            select_sequence(guard, corpse)
            guard.runtime.next_frame()
        # 4:009c-00a4 also advances the ALIVE count, even in slot zero
        # with no variant. The audio counter only needs the gate at six.
        if guard.state.actor_type == 2 and 0 <= guard.death_song_frames < 6:
            guard.death_song_frames += 1

    def _opponent_tumble(self, target, *, supporting_column=None):
        terrain, art = getattr(self, "terrain", None), getattr(self, "guard_art", None)
        if terrain is None or art is None:
            return False
        # Native imported records belong to the current bank and are already
        # rebased. The port retains physical ownership, so use read-only views.
        room = self.player.room
        view = self._project_fighter(target, room)
        if view is None:
            return False
        state = view.state
        record = (art.record(state) if state.actor_type == 6
                  else art.frames[guard_frame_index(state.action)])
        if supporting_column is not None:
            supporting_column += (state.target_x - target.state.target_x) // TILE_WIDTH
        if state.level_kind == 5 and terrain.forced_opponent_tumble(
                room, target.row, state, record, supporting_column=supporting_column):
            return True
        if self.level is None:
            return False
        points = self.generation_points
        guards = [view for other in self.active_guards() if other is not target
                  if (view := self._project_fighter(other, room)) is not None]
        if not any(point.tumble_enabled for point in points):
            return False
        # DoOppTumbleSeq 4:03f4 counts the bank's death-state word at
        # +0x1c, not life or slot occupancy. Rnd(3) includes zero and three.
        dead_count = sum(other.death_registered for other in guards)
        candidate = self.rng.randrange(4) <= dead_count
        column = (character_column(floor_contact_x(state.target_x, state.facing, record))
                  if supporting_column is None else supporting_column)
        if not candidate and dead_count:
            candidate = any(
                other.row == target.row
                and is_dead_pose(other.state.actor_type, self._opponent_set(), other.state.action)
                and character_column(floor_contact_x(
                    other.state.target_x, other.state.facing,
                    art.frames[guard_frame_index(other.state.action)])) == column
                for other in guards
            )
        if not candidate or state.facing == self.player.state.facing:
            return False
        direction = 1 if state.facing else -1
        return (terrain.tile(room, column, target.row).kind not in (3, 8, 4)
                and terrain.tile(room, column - direction, target.row).kind not in (3, 8))

    def _hurt(self, name, target, attacker):
        protected = name == 'player' and getattr(self, 'god_mode', False)
        if name == 'guard' and target.state.actor_type == 4 and self._bridge_fight_room(target):
            # DecLifePts 4:34f2-350e: on level five's bridge rooms a skeleton
            # takes no damage; only the falling bridge defeats it.
            protected = True
        fatal_sequence = not protected and target.state.sequence_id in FATAL_STAB_SEQUENCES
        # CheckStab 6:52b8-52ca: a hit by or on a type-6 figure costs 100.
        final_figure = self.level_kind == 6 and 6 in (target.state.actor_type,
                                                       attacker.state.actor_type)
        if not protected:
            target.life = 0 if fatal_sequence or final_figure else max(0, target.life - 1)
        if target.state.actor_type == 2:
            # CheckStab 6:556c-556e arms the pending cue on a sword hit.
            target.death_song_pending = True
        if target.state.actor_type == 0 and not fatal_sequence:
            # CODE:6 0x53f8-0x5406 arms the Prince without replaying SEQS:55,
            # writing 1 over a lost sword's -1 as well.
            target.sword_drawn = True
            target.sword_lost = False
            target.state.callback_flag = 1
        target.contact_consumed = True
        target.recovering = target.alive
        if name == "guard":
            # CODE:6 0x513e-0x5152 uses the struck generator's skill.
            self.attack_pause = HIT_PAUSE[target.skill]
        terrain = getattr(self, "terrain", None)
        record = None
        if name == "guard" and getattr(self, "guard_art", None) is not None:
            record = (self.guard_art.record(target.state) if target.state.actor_type == 6
                      else self.guard_art.frames[guard_frame_index(target.state.action)])
        elif name == "player" and getattr(self, "player_frames", None) is not None:
            record = self.player_frames[target.state.action]
        column = (character_column(floor_contact_x(target.state.target_x, target.state.facing, record))
                  if record is not None else None)
        if (not fatal_sequence and target.state.actor_type == 2
                and target.state.facing != attacker.state.facing):
            # CheckStab 6:52ec-5302 displaces even a fatal NPC hit. GetBlock
            # still uses the cached supporting column from before this move.
            target.state.target_x += -10 if target.state.facing else 10
        fall_offset = (terrain.fatal_hit_fall_offset(
                       target.room, target.row, target.state, record, column)
                       if not target.alive and not fatal_sequence
                       and terrain is not None and record is not None else None)
        if not target.alive and final_figure and target.state.actor_type == 6:
            # CheckStab's kill routine 6:55ca-55d6: SEQS 196, the dissolve.
            from pop2.final_tower import DISSOLVE_SEQUENCE

            target.targetable = False
            target.sword_drawn = False
            select_sequence(target, DISSOLVE_SEQUENCE)
            target.runtime.next_frame()
            target.state.current_x = target.state.target_x
            return CombatEvent("death", name, fatal_opponent=target.state.actor_type)
        if not target.alive and final_figure and name == "player":
            # 6:56a6-56ae: Jaffar's other idle figures shimmer away.
            from pop2.final_tower import SHIMMER_SEQUENCE, shimmer_others

            for figure in shimmer_others(self.room_encounters.get(attacker.room, ([], []))[0],
                                         attacker):
                select_sequence(figure, SHIMMER_SEQUENCE)
        if not target.alive:
            sequence, offset = 85, -17 if target.state.actor_type == 2 else 0
            tumble_column = None
            if (fall_offset is None and name == 'guard' and target.skeleton is None
                    and terrain is not None and column is not None):
                gate_x = terrain.opponent_death_gate_x(target.room, target.row,
                                                       target.state, column)
                if gate_x is not None:
                    target.state.target_x = gate_x
                    # The gate adjustment changes X without reloading the foot cell.
                    tumble_column = column
            if fall_offset is not None:
                sequence, offset = 81, fall_offset
            elif name == "guard" and self._opponent_tumble(target, supporting_column=tumble_column):
                # CheckStab 6:56ba-56d4 selects the native tumble, not 85.
                sequence, offset = 185, -12
            if target.skeleton is not None and fall_offset is None:
                target.skeleton.collapse(target, encounter=self, column=column)
                target.runtime.next_frame()
                return CombatEvent("death", name, fatal_opponent=target.state.actor_type)
        elif target.state.facing == attacker.state.facing:
            sequence, offset = 94, 0
        else:
            sequence = 74 if target.state.actor_type == 0 else 183
            offset = 0
        if sequence == 81:
            target.row += 1
            target.state.current_y -= TILE_HEIGHT
            if target.terrain_motion is None:
                target.terrain_motion = TerrainMotion(target.room, target.row)
            target.terrain_motion.row = target.row
            target.terrain_motion.falling = True
            target.terrain_motion.hit_fall = True
            target.targetable = False
        else:
            # SetCharFloor/clear fall velocity, CODE:6 0x5478-0x547e.
            target.state.current_y = 0
            target.state.vertical_velocity = 0
        if sequence == 185:
            # Mode 9 passes in front of the roof, not onto the next floor.
            if target.terrain_motion is None:
                target.terrain_motion = TerrainMotion(target.room, target.row)
            target.terrain_motion.row = target.row
            target.terrain_motion.falling = True
            target.terrain_motion.hit_fall = True
            target.targetable = False
        select_sequence(target, sequence, offset)
        target.runtime.next_frame()
        if sequence == 85 and getattr(self, "terrain", None) is not None:
            record = None
            if name == "guard" and getattr(self, "guard_art", None) is not None:
                record = (self.guard_art.record(target.state) if target.state.actor_type == 6
                          else self.guard_art.frames[guard_frame_index(target.state.action)])
            elif name == "player" and getattr(self, "player_frames", None) is not None:
                record = self.player_frames[target.state.action]
            if record is not None:
                self.terrain.align_flat_death(target.room, target.row, target.state, record)
        target.state.current_x = target.state.target_x
        death_method = None
        if name == "player" and not target.alive:
            # CheckStab 6:540a-54b2: only a direct kill reaches 6:5752.
            # A wound (74/94) or a fall over the edge (81) skips it.
            caverns = getattr(terrain, 'caverns', None)
            if (fall_offset is None and attacker.state.actor_type == 4
                    and target.room == BRIDGE_ROOM and caverns is not None
                    and self.level is not None
                    and struct.unpack_from('>H', self.level, 0x218a)[0] == BRIDGE_LEVEL):
                caverns.bridge.set_tension(2, 5)
            # CheckStab 6:5704-5748: a type-2 guard selects GardKill (14)
            # where LEVL 21a4 is 0 and BirdKill (10) elsewhere, the temple's
            # bird-headed guards (6:5738-5746); not skeleton method 2.
            # 6:570e: a type-6 killer selects method 17 (6:574e).
            death_method = ((14 if self._opponent_set() == 0 else 10) if attacker.state.actor_type == 2 else
                            FLAME_DEATH_METHOD if attacker.state.actor_type == 10 else
                            17 if attacker.state.actor_type == 6 else 2)
        opponent = attacker if name == "player" else target
        return CombatEvent("hit" if target.alive else "death", name, death_method,
                           fatal_opponent=None if target.alive else opponent.state.actor_type)

    def kill_room_enemies(self, room):
        """Host playtest command, including dormant skeletons in this room only."""
        actors = self.room_encounters.get(room, ((), ()))[0]
        for actor in tuple(actors):
            if actor.room != room:
                continue
            if actor.flame_sword is not None:
                # CheckCheatKeys 2:4c4a-4c70: SetSkelTimer(480) and SEQS 107.
                if actor.alive:
                    actor.flame_sword.fall(actor)
                    actor.flame_sword.song_pending = False
                    actor.runtime.next_frame()
                continue
            if actor.alive:
                if actor.state.actor_type == 2:
                    # CheckCheatKeys 2:4c1c-4caa selects SEQS 85 directly.
                    # CheckStab's tumble roll can pitch an offscreen
                    # reinforcement through the floor of the next room.
                    actor.life = 0
                    actor.recovering = False
                    select_sequence(actor, 85)
                    actor.runtime.next_frame()
                else:
                    actor.life = 1
                    self._hurt('guard', actor, self.player)
                actor.state.sound_events.append(59 if actor.state.level_kind == 3 else 31)
            if actor.skeleton is not None:
                actor.skeleton.marker = -1
                actor.skeleton.timer = 0
        if self.ruins is not None:
            if room not in self.ruins.rooms:
                self.ruins.load_room(self, room)
            for actor in self.ruins.actors(room):
                if actor.room != room or not actor.alive:
                    continue
                actor.life = 0
                self.ruins.kill(actor, self)
                self.ruins.set_floor(actor)
                actor.state.vertical_velocity = 0
                actor.runtime.next_frame()
                actor.state.sound_events.append(130 if actor.state.actor_type in (7, 8) else 127)
        self.refresh_target()

    def resolve_contacts(self):
        events, hits = [], {}
        # CODE:6 0x581c/0x5856 tests NPC contact first, then Prince contact;
        # both wound marks are collected before CheckStab changes hurt poses.
        guards = self.active_guards()
        pairs = [("guard", g, "player", self.player, "player") for g in guards]
        pairs.extend(("player", self.player, "guard", g, index)
                     for index, g in enumerate(guards))
        for fighter in (self.player, *guards):
            if fighter.state.action not in striking_poses(fighter.state):
                fighter.contact_consumed = False
        consumed = {id(f): f.contact_consumed for f in (self.player, *guards)}
        for name, attacker, target_name, defender, target_id in pairs:
            if attacker.state.action not in striking_poses(attacker.state) or consumed[id(attacker)]:
                continue
            # AI and drawing already rebase side-room actors. Use the same
            # geometry for contact, but apply wounds/parries to real actors.
            view = self._project_fighter(defender, attacker.room)
            if view is None or not contact_allowed(attacker, view):
                continue
            distance = opponent_distance(attacker, view)
            flame = attacker.flame_sword
            low, high = FLAME_PARRY_WINDOW if flame is not None else (61, 99)
            if (attacker.state.facing != defender.state.facing
                    and low <= distance <= high
                    and defender.sword_drawn and defender.state.action in BLOCK_POSES):
                # CODE:6 0x5a3c: blocked attacker SEQS:69, defender action 161.
                # 6:5a74: a parried flaming sword loses a life instead.
                attacker.contact_consumed = True
                if flame is not None:
                    flame.parried(attacker)
                else:
                    # 6:5a84-5a9e: in a set-7 level (the temple) a parried
                    # Prince or birdhead first steps 13 forward (AddCharX
                    # 4:2bae), then JumpSeq 69 and AnimChar.
                    step = 13 if self._opponent_set() == 7 else 0
                    select_sequence(attacker, 69, step)
                    attacker.runtime.next_frame()
                    attacker.state.current_x = attacker.state.target_x
                defender.state.action = 161
                if name == "guard":
                    self.parry_timer = 4
                else:
                    # TestStrike 6:5a48: a blocked Prince targets the blocker.
                    self.target_cache = defender
                # TestStrike 6:5ac6-5adc: with the defender now at 161 the
                # strike sound 11 is skipped unless the defender is a type
                # 7/8 actor. The clash itself is AddSFX's sound 10 for the
                # attacker's pose 167 (scene advance_audio). A parried flaming
                # sword has no TestStrike sound either (its 239 is the miss).
                sound = 11 if defender.state.actor_type in (7, 8) else 0
                fallen = attacker.state.actor_type if flame is not None and not attacker.alive else None
                events.append(CombatEvent("parry", target_name, sound=sound, fatal_opponent=fallen))
            elif attacker.state.action == strike_pose(attacker.state):
                attacker.contact_consumed = True
                low, high = strike_range(attacker, defender)
                if low <= distance <= high:
                    hits.setdefault(target_id, (target_name, defender, attacker))
                    if name == "player":
                        # TestStrike 6:5a06: the last struck slot becomes the
                        # Prince target, before CheckStab applies the wound.
                        self.target_cache = defender
        # CheckStab 0x50ec-0x50f6 clears the Prince's pending wound when an
        # NPC is wounded in the same cycle, including a fatal NPC hit.
        if any(key != "player" for key in hits):
            hits.pop("player", None)
        events.extend(self._hurt(*hit) for hit in hits.values())
        if getattr(self, 'ruins', None) is not None:
            events.extend(self.ruins.resolve(self))
        self.refresh_target()
        return events

    def _guard_step_due(self, now, interval_seconds):
        # Key events can advance the Prince immediately, but not speed up AI.
        # Tk rounds to whole milliseconds; preserve phase rather than missing
        # every other tick when an 83 ms callback is just short of 83.333 ms.
        return self.last_guard_at is None or now - self.last_guard_at >= interval_seconds - 0.002

    def step(self, now, interval_seconds, generation_player=None):
        advance = self._guard_step_due(now, interval_seconds)
        final_copy_room = self.level_kind == 6 and self.player.room == FINAL_COPY_ROOM
        if advance:
            if not final_copy_room:
                self.generate_opponents(generation_player)
            if self.level is not None:
                self.update_guard_alerts()
            self.advance_guard()
            if getattr(self, 'ruins', None) is not None:
                self.ruins.advance(self)
            self.world_frame += 1
            if self.last_guard_at is None or now - self.last_guard_at >= interval_seconds * 2:
                self.last_guard_at = now
            else:
                self.last_guard_at += interval_seconds
        events = self.resolve_contacts()
        if advance:
            self._present_flame_swords()
        if advance and final_copy_room:
            # FrameAdv 2:628c/62d0 calls FinlWatchOpps after the opponent pass.
            # The constructor has already advanced SEQS 238 to its first pose.
            self._generate_final_jaffar()
        final = getattr(self, 'final_events', None)
        if final:
            events[:0] = final
            final.clear()
        return events

    def advance_player_recovery(self):
        player = self.player
        player.runtime.next_frame()
        state = player.state
        # A wall bump may replace the selected crush sequence52 during its
        # rise. Both that bump and the original recovery finish at idle2;
        # the host lock must end there even when the selected ID is now47.
        # A ruins bite can also turn into SEQS 127. Its link to SEQS 245
        # displays guard pose 171, which DoRetreat 6:1d9c already accepts.
        if player.recovering and (state.sequence_id in (227, IDLE_SEQUENCE) or ruins_turn_ready(state)):
            player.recovering = False
