"""Window-independent level loading and mutable gameplay state."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from pop2.animation_data import parse_aframe_records, parse_frame_records, sequence_words
from pop2.campaign_timer import CampaignTimer
from pop2.control_mapping import IDLE_SEQUENCE, LANDING_LEDGE_STEP_SEQUENCE
from pop2.desert_state import DesertState
from pop2.cavern_state import CavernState
from pop2.harbor import Harbor
from pop2.level_data import LevelDefinition
from pop2.level_transition import LevelExit
from pop2.opening_animation import GLASS_POSITIONS, OpeningEscape
from pop2.rebirth import DeathState, RebirthSnapshot
from pop2.render_opening import load_resource_file
from pop2.sequence_runtime import FootstepClock, SequenceRuntime, SequenceState
from pop2.story_progress import StoryProgress
from pop2.terrain import LevelMap, RooftopPhysics, TerrainMotion

if TYPE_CHECKING:
    from pop2.combat import CombatEncounter


# Retain this sequence for saves made mid-step in the earlier crouch experiment.
LANDING_LEDGE_STEP_WORDS = (
    -7, 1,
    -5, 10, 110,
    -5, 10, 111,
    -5, 10, 112,
    -5, 9, 108,
    -5, 7, -1, 117,
)


@dataclass(frozen=True)
class GameResources:
    prince: dict
    kid: dict
    sequences: dict
    frames: tuple
    attachment_frames: tuple
    first_shape_id: int

    @classmethod
    def load(cls):
        prince = load_resource_file("Prince.rsrc")
        kid = load_resource_file("Kid.rsrc")
        sequences = {key: sequence_words(value["data"]) for key, value in prince["SEQS"].items()}
        sequences[LANDING_LEDGE_STEP_SEQUENCE] = LANDING_LEDGE_STEP_WORDS
        return cls(prince, kid, sequences,
                   parse_frame_records(kid["FRAM"][25001]["data"]),
                   parse_aframe_records(kid["AFRM"][25001]["data"]),
                   int.from_bytes(kid["SHPL"][25001]["data"][:2], "big"))

    def level(self, number):
        return LevelDefinition.read(self.prince, number)


def level_sword_type(number):
    # 3:61ec-623a: a fresh level six has no sword, seven and eight type 2.
    return -1 if number == 6 else 2 if number in (7, 8) else 1


@dataclass
class GameSession:
    level: LevelDefinition | None = None
    runtime: SequenceRuntime | None = None
    level_map: LevelMap | None = None
    physics: RooftopPhysics | None = None
    motion: TerrainMotion | None = None
    combat: "CombatEncounter | None" = None
    opening: OpeningEscape | None = None
    harbor: Harbor | None = None
    room_id: int = 0
    checkpoint: RebirthSnapshot | None = None
    death: DeathState = field(default_factory=DeathState)
    complete: bool = False
    exit: LevelExit | None = None
    # Campaign clock and tree stage; carried across level loads by the host.
    story: StoryProgress = field(default_factory=StoryProgress)
    desert: DesertState | None = None
    caverns: CavernState | None = None
    # a5-0x500a: the level's sword type, -1 for none; picking a sword sets it.
    sword_type: int = 1
    # a5-0x500c: where level six was left (2: column >= 6), choosing level
    # seven's entrance.
    ruins_entry: int = 1
    campaign: CampaignTimer = field(default_factory=CampaignTimer)

    @property
    def entry_active(self):
        return (self.level is not None and self.runtime is not None and self.level.kind == 1
                and self.runtime.state.sequence_id == self.level.entry_sequence)

    @classmethod
    def load(cls, resources, number=1, terrain_enabled=True, encounter_factory=None, ruins_entry=1,
             *, footsteps=None):
        level = resources.level(number).with_ruins_entry(ruins_entry)
        # Validate entry support before constructing any mutable world state.
        level.entry_sequence
        state = SequenceState(IDLE_SEQUENCE, action=15, current_x=level.start_x,
                              target_x=level.start_x, facing=level.facing,
                              actor_type=0, level_kind=level.kind)
        runtime = SequenceRuntime(resources.sequences, state,
                                  footsteps=FootstepClock() if footsteps is None else footsteps)
        terrain = LevelMap(level.data) if terrain_enabled else None
        combat = None
        if terrain_enabled:
            if encounter_factory is None:
                from pop2.combat import CombatEncounter

                encounter_factory = CombatEncounter
            combat = encounter_factory(runtime, resources.sequences, None,
                                       level.right_platform_edge(), level=level.data)
        session = cls(level, runtime, terrain,
                      RooftopPhysics(terrain, resources.frames) if terrain is not None else None,
                      combat=combat, ruins_entry=ruins_entry)
        session.campaign.partial = number != 1
        if combat is not None:
            combat.terrain = terrain
            combat.player_frames = resources.frames
        session.restart()
        return session

    def restart(self):
        level, state = self.level, self.runtime.state
        self.checkpoint = None
        self.death = DeathState()
        self.complete = False
        self.exit = None
        if level.kind == 1:
            # RestartGame 2:5bca keeps the puzzle words. SetupDesert
            # 18:0462 rerolls only after a full level load clears the symbol.
            # The live beach capture also retains the chamber's palette on Space.
            desert = self.desert
            self.desert = (DesertState() if desert is None else DesertState(
                desert.symbol, desert.marked_stone, palette_phase=desert.palette_phase,
                palette_tick=desert.palette_tick))
        else:
            self.desert = None
        previous = getattr(self, 'caverns', None)
        self.caverns = CavernState() if level.native_scenery else None
        if previous is not None and self.caverns is not None:
            # SetTensionLevel's a5-0x36a2/-0x36a0 survive RestartGame (2:5b66
            # reloads the level and clears only the bridge, 2:6e38); the
            # next-level opcode -16 (4:2f5a) resets them with a new session.
            self.caverns.bridge.tension_level = previous.bridge.tension_level
            self.caverns.bridge.tension = previous.bridge.tension
            # Nor the upside-down world (a5-0x4fa8, written only by 2:59f6,
            # saves and checkpoint rebirth 2:19b4).
            self.caverns.potions.flip_timer = previous.potions.flip_timer
        if self.level_map is not None:
            self.level_map.desert = self.desert
            self.level_map.caverns = self.caverns
            if self.caverns is not None:
                self.caverns.potions.configure(self.level_map)
        self.room_id = level.start_room
        if self.desert is not None:
            self.desert.enter_room(self.room_id)
        self.harbor = Harbor() if level.kind == 5 else None
        self.sword_type = level_sword_type(level.number)
        fresh = SequenceState(IDLE_SEQUENCE, action=15, current_x=level.start_x,
                              target_x=level.start_x, facing=level.facing,
                              actor_type=0, level_kind=level.kind)
        state.__dict__.update(fresh.__dict__)
        if self.combat is not None:
            self.combat.reset()
            self.arm_prince()
            self.motion = TerrainMotion(self.room_id, level.start_row)
            self.combat.player.terrain_motion = self.motion
            self.combat.player.room, self.combat.player.row = self.room_id, level.start_row
        if level.window_escape:
            self.opening = OpeningEscape(self.runtime, level.start_tile)
        else:
            self.opening = None
            state.select(level.entry_sequence)
            self.runtime.next_frame()

    def arm_prince(self):
        # InitKid 2:5eaa-5eba: a5-0x503c is -1 (no sword) when a5-0x500a is.
        self.combat.player.sword_lost = self.sword_type == -1

    @property
    def active_shadow(self):
        magic = getattr(self.caverns, 'final_magic', None)
        return (magic is not None and magic.shadow and magic.body is not None
                and self.runtime.state.actor_type == 1 and self.combat.player.alive)

    def place(self, room, row, x, facing, reset_guards=True, preserve_checkpoint=False, *, preserve_shadow=False):
        if (self.level_map is None or not 0 <= room < 32 or not 0 <= row < 3
                or not 0 <= x < 510 or facing not in (0, 1)):
            raise ValueError("Invalid level, room or standing position")
        shadow = preserve_shadow and self.active_shadow
        life = self.combat.player.life
        self.death = DeathState()
        if not preserve_checkpoint and not shadow:
            self.checkpoint = None
        self.harbor = Harbor() if self.level.kind == 5 else None
        self.complete = False
        self.exit = None
        self.desert = DesertState() if self.level.kind == 1 else None
        if self.desert is not None:
            self.desert.enter_room(room)
        self.level_map.desert = self.desert
        if self.caverns is not None:
            self.caverns.crush.reset()
            magic = getattr(self.caverns, 'final_magic', None)
            if magic is not None:
                magic.burn_view = None
                magic.rock_crush_body = None
        if self.opening is not None:
            self.opening.active = False
            self.opening.tick = len(GLASS_POSITIONS)
            self.opening.phase = "done"
        state = self.runtime.state
        fresh = SequenceState(IDLE_SEQUENCE, action=15, current_x=x, target_x=x,
                              facing=facing, actor_type=int(shadow), level_kind=self.level.kind,
                              sequence_mode=13 if shadow and state.sequence_mode == 13 else 0)
        state.__dict__.update(fresh.__dict__)
        self.room_id = room
        self.motion = TerrainMotion(room, row)
        if reset_guards:
            max_life = self.combat.player.max_life
            self.combat.reset()
            self.arm_prince()
            self.combat.player.max_life = max_life
        self.combat.player.terrain_motion = self.motion
        self.combat.rooftop_escape = False
        self.combat.enter_room(room, row)
        if self.harbor is not None:
            self.harbor.enter_room(room, 15)
        self.combat.player.life = life if shadow else self.combat.player.max_life
        self.combat.player.sword_drawn = False
        self.combat.player.targetable = True
        self.combat.player.recovering = False

    def consume_completion(self):
        event = (-16, ())
        if self.complete or self.runtime is None or event not in self.runtime.state.sequence_events:
            return False
        self.runtime.state.sequence_events.remove(event)
        self.complete = True
        return True
