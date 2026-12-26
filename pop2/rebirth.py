"""Checkpoint records and ordinary death/retry bookkeeping."""

from copy import deepcopy
from dataclasses import dataclass
import struct

from pop2.cavern_state import CavernState
from pop2.coordinates import port_room
from pop2.opponent_generation import character_column
from pop2.opponent_records import PRINCE_DEAD_POSES as DEAD_POSES


@dataclass(frozen=True)
class Checkpoint:
    slot: int
    room: int
    tile: int

    @property
    def row(self):
        return self.tile // 10

    @property
    def x(self):
        # SetKidDefaults 2:5d56-5d6a: tile anchor +22 before facing adjustment.
        return self.tile % 10 * 51 + 22

    def spawn_x(self, facing):
        # A restore supplies -10 to AddCharX (2:5d72-5d7e -> 4:2bae).
        return self.x - 10 if facing else self.x + 10

    def matches(self, room, row, contact_x, animation_state, alive,
                level_number=1, story_flag=0, *, supporting_column=None):
        # SaveRebirthPt 2:6b46 rejects ordinary falling and dead actors.
        # Its level8 room9 gate reads the sword word (2:6bae-6bb4), not
        # merely a generic story-completed boolean.
        column = character_column(contact_x) if supporting_column is None else supporting_column
        return (alive and animation_state != 4 and self.room == room
                and self.tile == row * 10 + column
                and not (level_number == 8 and room == 8 and story_flag != 1))


def level_checkpoints(level):
    records = struct.unpack_from(">4h", level, 0x39a6)
    return tuple(Checkpoint(slot + 1, port_room(room), tile)
                 for slot, (room, tile) in enumerate(zip(records[::2], records[1::2]))
                 if 1 <= room <= 32 and 0 <= tile < 30)


@dataclass
class RebirthSnapshot:
    checkpoint: Checkpoint
    facing: int
    max_life: int
    room_encounters: dict
    # Ruins heads and serpents per room (opponent sets 5/6); None elsewhere.
    ruins_rooms: dict | None = None
    caverns: CavernState | None = None

    @classmethod
    def capture(cls, checkpoint, combat):
        memo = {id(combat.sequences): combat.sequences}
        world = deepcopy(combat.room_encounters, memo)
        ruins = getattr(combat, 'ruins', None)
        rooms = deepcopy(ruins.rooms, memo) if ruins is not None else None
        caverns = deepcopy(getattr(getattr(combat, 'terrain', None), 'caverns', None))
        if caverns is not None:
            # The magic (turns, shadow, body, fire) is the Kid's, not
            # the world's: SetKidDefaults clears the turn count at every
            # level start and rebirth (2:5e56), so a checkpoint never keeps it.
            vars(caverns).pop('final_magic', None)
        return cls(checkpoint, combat.player.state.facing, combat.player.max_life, world,
                   ruins_rooms=rooms, caverns=caverns)

    def restore_world(self, combat):
        combat.reset()
        memo = {id(combat.sequences): combat.sequences}
        combat.room_encounters = deepcopy(self.room_encounters, memo)
        ruins = getattr(combat, 'ruins', None)
        if ruins is not None and self.ruins_rooms is not None:
            # Killed heads stay dead; the living restart at rest on entry.
            ruins.rooms = deepcopy(self.ruins_rooms, memo)
        if hasattr(combat, 'bind_opponent_footsteps'):
            combat.bind_opponent_footsteps()
        if ruins is not None and self.ruins_rooms is not None:
            ruins.load_room(combat, combat.player.room)
        combat.player.max_life = combat.player.life = self.max_life
        current = getattr(getattr(combat, 'terrain', None), 'caverns', None)
        if current is not None and self.caverns is not None:
            restored = deepcopy(self.caverns)
            vars(restored).pop('final_magic', None)
            if 'final_magic' in vars(current):
                current.final_magic = None
            # These globals deliberately survive native rebirth; mechanisms do not.
            restored.bridge.tension_level, restored.bridge.tension = current.bridge.tension_level, current.bridge.tension
            restored.potions.flip_timer = current.potions.flip_timer
            restored.potions.float_timer = 0
            for queue in (restored.plates.triggered, restored.plates.slams, restored.plates.slam_sounds, restored.plates.shut,
                          restored.plates.songs, restored.plates.stopped_sounds, restored.plates.gate_sounds,
                          restored.potions.songs,
                          restored.bridge.songs, restored.loose.plate_events, restored.loose.shake_events, restored.loose.landed):
                queue.clear()
            # Preserve the shared identity held by GameSession and LevelMap.
            current.__dict__.update(restored.__dict__)


@dataclass
class DeathState:
    counter: int = -1
    method: int = 0
    prompt_visible: bool = False
    music_method: int | None = None

    def begin(self, method, *, scene=None, cause='unknown', point=None):
        if self.counter < 0:
            self.counter = 0
            self.method = method
            # One registration, before a death animation or room cut moves
            # the body. Several hazards share the same native music method.
            if getattr(scene, 'career', None) is not None:
                scene.career.died(scene, cause, method, point)

    @property
    def can_restart(self):
        # ReadKeyboard 2:47e6 tests the copied death counter >6.
        return self.counter > 6

    def advance(self, action, interval, audio=None, dead_pose=False):
        if self.counter < 0 or action not in DEAD_POSES and not dead_pose:
            return
        if audio is not None and not audio.death_ready():
            return
        if self.counter < 6:
            self.counter += 1
        elif self.counter == 6:
            if audio is not None:
                audio.death_song(self.method if self.music_method is None else self.music_method)
            self.counter = 7
        elif self.counter == 7:
            finished = audio is None or (not audio.music_busy and not audio.effect_busy)
            if finished:
                self.prompt_visible = True
                self.counter = 8
