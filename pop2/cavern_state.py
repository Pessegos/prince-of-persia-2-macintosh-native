"""Recovered cavern state, independent of the window and original executable."""

from dataclasses import dataclass, field
import random

from pop2.bridge import Bridge
from pop2.carpet import Carpet
from pop2.final_magic import Body
from pop2.loose_floors import LooseFloors
from pop2.lava import Lava
from pop2.pressure_plates import PressurePlates
from pop2.potions import Potions
from pop2.wall_spikes import WallSpikes
from pop2.gate_crush import GateCrush
from pop2.mechanism_audio import GateSound
from pop2.scythes import Scythes
from pop2.slide_rocks import SlideRocks
from pop2.temple_shadow import TempleShadow
from pop2.trapdoors import TrapDoors


@dataclass
class CavernState:
    entry_room: int | None = None
    entry_cell: int | None = None
    entry_frames: tuple = ()
    entry_frame: int = 0
    # A room cut starts the closure after this tick's object animation. This
    # sub-frame presentation guard is deliberately absent from saves.
    entry_pending: bool = False
    torches: dict = field(default_factory=dict)
    loose: LooseFloors = field(default_factory=LooseFloors)
    lava: Lava = field(default_factory=Lava)
    plates: PressurePlates = field(default_factory=PressurePlates)
    potions: Potions = field(default_factory=Potions)
    spikes: WallSpikes = field(default_factory=WallSpikes)
    crush: GateCrush = field(default_factory=GateCrush)
    bridge: Bridge = field(default_factory=Bridge)
    carpet: Carpet = field(default_factory=Carpet)
    scythes: Scythes = field(default_factory=Scythes)
    # The temple's sliding rocks (MOB type 6).
    rocks: SlideRocks = field(default_factory=SlideRocks)
    # CutToKidRoom restores the player from this slot but the opponent record
    # still draws the original body until the level is restarted.
    rock_crush_body: Body | None = None
    trapdoors: TrapDoors = field(default_factory=TrapDoors)
    # a5-0x4818 in level 13's flame room (CUST 4075): 10:2cc2's counter.
    flame: int = 0
    # Level 14's moving scenery (pop2.final_scenery): (room, cell) -> the
    # cell's foreground word, cached drawing words for the other rooms'
    # scenery, and the room whose trobs KeepTime last set up. Room 6's
    # restored crystal sprites draw from the current foreground word.
    final_scenery: dict = field(default_factory=dict)
    final_scenery_drawn: dict = field(default_factory=dict)
    final_scenery_room: int | None = None
    # a5-0x4ff2: level 14's native room 8 has been visited (FinlWatchOpps
    # 9:06e6), so native room 7 plays Escher too.
    final_escher: bool = False
    # a5-0x4fd4: 1 once KeepTime shows the death message there, -1 once the
    # shadow (type 1, 10:2b32) has risen.
    altar: int = 0
    shadow: TempleShadow | None = None
    # Level 12's genie (type 12, 4:1d7e), while he runs.
    jinnee: object = None
    # Level seven entered by its upper door (alternate entry export).
    alternate_entry: bool = False
    # a5-0x5008: the level-four relief countdown; -1 idle, -2 already used.
    phew_countdown: int = -1
    # Level eight's throne room (native room 9): a5-0x4ff4, the vision is
    # over (not floor-item consumption); a5-0x4ff6, SeeThron (179) already played.
    throne_done: bool = False
    throne_seen: bool = False

    @property
    def throne_sword_collected(self):
        # The vision flag and physical item consumption are separate. The
        # latter already persists in Potions.tiles; no extra saved flag.
        return self.throne_done and self.potions.tiles.get((8, 25), (22, 0))[0] == 1

    def configure_lava(self, metadata, enhanced=True):
        self.lava = Lava(metadata, enhanced=enhanced)

    def configure_torches(self, metadata):
        self.torches.clear()
        for records in metadata.values():
            for record in records:
                key = record['room'], record['cell']
                if key not in self.torches:
                    # TriggerTorch 5:2050-2072: Rnd(8) in the caverns,
                    # Rnd(5) in the temple. Keep the port's upper flags.
                    last = record.get('frame_count', 9) - 1
                    self.torches[key] = (record['foreground'] & 0xfff0) | random.randint(0, last)

    def advance_torches(self, records):
        for key, record in {(r['room'], r['cell']): r for r in records}.items():
            # Older temple checkpoints predate live candles. Their restored
            # phase bank is empty; initialize a visible candle on first use.
            value = self.torches.get(key, record.get('foreground', 0))
            previous = value & 15
            count = record.get('frame_count', 9)
            phase = random.randint(0, count - 1)
            # CaveGetTorchFrame 8:3b4e / TempGetTorchFrame 10:12b6:
            # adjacent phase if Rnd repeats, wrapping at nine / six.
            if phase == previous:
                phase = (phase + 1) % count
            self.torches[key] = (value & 0xfff0) | phase

    def configure_level_entry(self, program, game):
        # Level seven's upper door when level six was left at column >= 6.
        alternate = program.get('alternate_entry') if game.ruins_entry == 2 else None
        self.alternate_entry = alternate is not None
        self.configure_entry(alternate or program.get('entry_exit'), game.level.start_room)

    def configure_entry(self, metadata, start_room=None):
        self.entry_pending = False
        if metadata is None:
            return
        self.entry_room, self.entry_cell = metadata['room'], metadata['cell']
        self.entry_frames = tuple((frame['phase'], tuple(frame['sounds'])) for frame in metadata['frames'])
        # FirstFrame only animates a door in the room the level starts in;
        # level six's room-3 door waits, shut, for the cliff exit.
        self.entry_frame = (0 if start_room is None or start_room == self.entry_room
                            else len(self.entry_frames) - 1)

    def start_entry(self):
        self.entry_frame = 0
        self.entry_pending = True

    def foreground(self, room, cell, value):
        if (room, cell) in self.potions.tiles:
            kind, value = self.potions.tiles[room, cell]
            if kind == 10:
                # A flask written during play (9:00e2) bubbles like the rest.
                value = self.potions.phases.get((room, cell), value)
            changed = self.loose.tiles.get((room, cell))
            if changed is None or changed[0] in (10, 22):
                return value
        else:
            value = self.potions.phases.get((room, cell), value)
        value = self.plates.foreground.get((room, cell), value)
        value = self.spikes.foreground.get((room, cell), value)
        if (room, cell) in self.scythes.foreground:
            value = (value & 0xff00) | self.scythes.foreground[room, cell]
        if (room, cell) in self.loose.tiles:
            kind, foreground = self.loose.tiles[room, cell]
            if kind in (12, 13) and (room, cell) in self.scythes.foreground:
                # Rubble marks the trap but cannot pin its animation to
                # the impact phase stored by MakeRubble.
                foreground = (foreground & 0xff00) | self.scythes.foreground[room, cell]
            # ATM Torch (5:1446-1498) goes on writing the frame into the cell's
            # foreground whatever its kind, so a torch on rubble (32) burns on.
            if kind in (19, 32) and (room, cell) in self.torches:
                foreground = (foreground & 0xfff0) | (self.torches[room, cell] & 15)
            return self.plates.foreground.get((room, cell), foreground)
        if (room, cell) == (self.entry_room, self.entry_cell) and self.entry_frames:
            return (value & 0xff00) | self.entry_frames[self.entry_frame][0]
        if (room, cell) in self.torches:
            return self.torches[room, cell]
        return value

    def advance(self):
        if self.entry_pending:
            self.entry_pending = False
            return ()
        if self.entry_frame + 1 >= len(self.entry_frames):
            return ()
        self.entry_frame += 1
        sounds = self.entry_frames[self.entry_frame][1]
        # ATMExit 5:15da emits the entry door's final slam. Like plate-driven
        # exits, it needs a source/direction for the port's split audio mixer.
        self.plates.gate_sounds.extend(GateSound(cue, False, (self.entry_room, self.entry_cell))
                                      for cue in sounds if cue in (17, 18, 20))
        if 20 in sounds:
            self.plates.shut.append(((self.entry_room, self.entry_cell), True))
        return sounds
