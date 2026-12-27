"""Desert stones and exit controller recovered from CODE 18."""

from dataclasses import dataclass, field
import random

from pop2.control_mapping import RUN_STOP_SEQUENCE
from pop2.opponent_generation import character_column
from pop2.terrain import floor_contact_x


STANDING_POSES = {15, 109, 7, 46, 11, 12, 13, 14, 38, 44, 26, 158, 170, 171}


@dataclass
class Stone:
    phase: int = 0
    delay: int = 0
    direction: int = 1

    def sink(self):
        if not self.phase and not self.direction:
            return False
        self.delay = 0
        self.direction = -1
        return True

    def advance(self, delay_enabled=True):
        if self.delay:
            if delay_enabled:
                self.delay -= 1
        elif self.direction:
            if (self.direction > 0 and self.phase == 13
                    or self.direction < 0 and self.phase == 0):
                self.direction = 0
            else:
                self.phase += self.direction


@dataclass
class DesertState:
    symbol: int = field(default_factory=lambda: random.randint(0, 2))
    marked_stone: int = field(default_factory=lambda: random.randint(1, 5))
    stones: list = field(default_factory=lambda: [Stone(direction=0) for _ in range(6)])
    last_column: int = -1
    failed: bool = False
    counter: int = 0
    gate: int = 0
    visited_cave: bool = False
    room: int | None = None
    gate_active: bool = False
    music_started: bool = False
    palette_phase: int = 0
    palette_tick: int = 0

    # Transient between standing input and level_events, never part of a save.
    _ready_column = None

    def remember_footing(self, state, record):
        # A queued move can replace idle before the stones see it, or
        # leave the brake directly from its standing controls (50-52).
        braking = state.sequence_id == RUN_STOP_SEQUENCE and 50 <= state.action <= 52
        if self.room == 0 and (state.action == 15 or braking):
            self._ready_column = character_column(floor_contact_x(state.target_x, state.facing, record))

    def advance_palette(self, room):
        # DesertFunc 18:0180–01d8 reads the world clock even in the
        # chamber. Only a shore update rotates the three CLUT ranges.
        self.palette_tick = (self.palette_tick + 1) % 3
        if room != 0 and not self.palette_tick:
            self.palette_phase += 1

    def enter_room(self, room):
        # SetupDesert (18:043c) resets contact/failure on each room load.
        self.room = room
        self._ready_column = None
        self.last_column = -1
        self.failed = False
        if room == 0:
            self.visited_cave = True
            # KeepTime (2:512a) triggers only the stones in the loaded room.
            for stone in self.stones:
                if stone.phase == 0:
                    stone.delay = random.randint(21, 31)
                    stone.direction = 1

    def sink_stone(self, index, sounds):
        stone = self.stones[index]
        phase = stone.phase
        triggered = stone.sink()
        if triggered:
            if phase:
                sounds.append(53)
            # SinkDsrtStone (18:0cce) animates once before AnimTrobs.
            stone.advance()
        return triggered

    def fall_into_sand(self, column):
        # 18:0d06 sinks both the remembered stone and the current foot's stone.
        sounds = []
        for contact in (self.last_column, column):
            if 2 <= contact <= 7:
                self.sink_stone(contact - 2, sounds)
        return sounds

    def advance_gate(self, audio=None):
        if not self.gate_active:
            return False
        if self.exit_open:
            self.gate_active = False
            if audio is not None:
                audio.stop_sound(17)
            return False
        self.gate += 1
        return audio is None or not audio.sound_playing(55)

    def advance(self, room, state, record, alive=True, audio=None):
        sounds = []
        column, self._ready_column = self._ready_column, None
        if room != self.room:
            # The original room load follows AnimTrobs for the cut frame.
            self.enter_room(room)
            return sounds
        sequence = getattr(state, 'source_sequence_id', getattr(state, 'sequence_id', None))
        # DesertFunc checks standing contact and the puzzle solution.
        if room == 0 and alive:
            # The first braking foot can be on a stone between the last
            # running contact and the stop. Never fill gaps across jumps.
            foot = character_column(floor_contact_x(state.target_x, state.facing, record))
            braking = sequence == RUN_STOP_SEQUENCE and state.action == 53 and 2 <= foot <= 7
            if state.action in STANDING_POSES or braking:
                column = foot
            if column is not None and column != self.last_column:
                if 2 <= self.last_column <= 7:
                    triggered = self.sink_stone(self.last_column - 2, sounds)
                    if triggered and self.last_column == self.marked_stone + 2:
                        sounds.append(49)
                self.last_column = column
        if not self.gate_active and not self.gate and not self.failed:
            if self.last_column == self.marked_stone + 2:
                self.failed = True
            ready = not self.failed and all(
                (stone.phase != 0) if i == self.marked_stone and self.counter < 10
                else (i == self.marked_stone or stone.phase == 0)
                for i, stone in enumerate(self.stones))
            if ready:
                if self.counter >= 20:
                    self.gate_active = True
                    sounds.append(47)
                else:
                    if self.counter in (6, 9):
                        sounds.append(46 if self.counter == 6 else 55)
                    if self.counter == 10:
                        self.sink_stone(self.marked_stone, sounds)
                    self.counter += 1
            else:
                self.counter = 0
        delay_enabled = alive and sequence != 27
        finished_rise = False
        for stone in self.stones:
            if stone.phase == 0 and stone.delay == 0 and stone.direction == 1:
                sounds.append(52)
            finished_rise |= stone.direction == 1 and stone.phase == 13 and not stone.delay
            stone.advance(delay_enabled)
        # AnimDsrtStone 18:0a3c-0a56 starts song 50 when the last rise ends.
        if finished_rise and not any(stone.direction for stone in self.stones):
            if audio is None or not audio.song_playing(50):
                self.music_started = True
                sounds.append(50)
        return sounds

    @property
    def exit_open(self):
        return self.gate == 20
