"""Compare the room-3 guard duel and shimmer on original FrameAdv and the port.

Run from the repository root as python -m tools.probe_final_room3_duel.
The source directory is the preserved Macintosh resource_forks directory.
"""

import argparse
import hashlib
import json
from pathlib import Path
import struct

import tests  # noqa: F401 - isolate saves and disable the physical controller
from pop2.enemy_profiles import QuickDrawRandom
from pop2.terrain import floor_y
from tools.audit_temple_routes import Harness, press
from tools.probe_crossing_frame import KID, SLOTS, NativeCrossing, bank_records, place_kid, start_level


ROOM = 3
BIRTH_FRAMES = 13
DUEL_FRAMES = 32
BIRTH_SEED = 1
DUEL_SEED = 23
DISTANCE = 70
HELD_UP_FRAME = 21
READ_KEYBOARD = 0x255d2
RANDOM = 0x116e06
REMOVE_CHAR = 0x448f8
COMBAT_ENTRIES = {0x43e3a: "ClearControls", 0x62780: "DoStrike", 0x6282a: "DoBlock"}
SAVED_UP = -0x348e


class NativeDuel(NativeCrossing):
    axes = (0, 0, 0)

    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [(address, address) for address in COMBAT_ENTRIES]

    def __init__(self, program, banks):
        self.draws = []
        self.combat_calls = []
        super().__init__(program, banks)

    def hook(self, cpu, address, size, user):
        a7, d0, _ = self.registers
        if entry := COMBAT_ENTRIES.get(address):
            self.combat_calls.append(dict(
                routine=entry, caller=hex(self.long(cpu.reg_read(a7))),
                slot=self.word(self.A5 - 0x5056), pose=self.word(self.A5 - 0x504c)))
        stop = self.word(cpu.reg_read(a7) + 4) + 1 if address == RANDOM else None
        super().hook(cpu, address, size, user)
        if address == READ_KEYBOARD:
            for field, value in zip((-0x3498, -0x3496, -0x3494), self.axes):
                self.write_word(field, value)
        if stop is not None:
            self.draws.append((stop, cpu.reg_read(d0)))

    def tick(self, frame, keys, *, horizontal=0):
        self.axes = (horizontal, -1 if "up" in keys else 0, -2 if "ctrl" in keys else 0)
        self.draws.clear()
        self.combat_calls.clear()
        self.sounds.clear()
        self.events.clear()
        self.write_word(-0x4fee, 1)
        self.write_word(-0x349a, frame)
        self.call(2, 0x68c0)  # ResetFrameVars
        self.call(2, 0x6224)  # FrameAdv
        if self.failure:
            raise RuntimeError(self.failure)


class TracedRandom(QuickDrawRandom):
    def __init__(self, seed):
        super().__init__(seed)
        self.draws = []

    def randrange(self, stop):
        value = super().randrange(stop)
        self.draws.append((stop, value))
        return value


def install_sword_shapes(sim):
    first, count = struct.unpack(">2H", sim.banks["Prince"]["SHPL"][1000]["data"])
    table = bytearray(8 + (count + 1) * 10)
    for index in range(count):
        handle = sim.resource("SHAP", first + index, "Prince")
        struct.pack_into(">I", table, 14 + index * 10, handle)
    sim.write_long(-0x4a98, sim.allocate(table))


def actor_native(sim, offset):
    values = struct.unpack(">31h", sim.cpu.mem_read(sim.A5 + offset, 62))
    return dict(pose=values[5], sequence=values[19], selected=values[20],
                x=values[2] - 207, y=values[3], facing="left" if values[1] else "right",
                row=values[7], action_mode=values[8], armed=bool(values[13]),
                hp=values[15], capacity=values[16], actor_type=values[4])


def actor_port(actor):
    state = actor.state
    return dict(pose=state.action, sequence=state.sequence_id, selected=state.source_sequence_id,
                x=state.current_x, y=floor_y(actor.row) + state.current_y,
                facing="right" if state.facing else "left", row=actor.row,
                action_mode=state.animation_state, armed=actor.sword_drawn,
                hp=actor.life, capacity=actor.max_life, actor_type=state.actor_type)


def sample(sim, level, scene):
    return dict(
        native=dict(prince=actor_native(sim, KID), guard=actor_native(sim, SLOTS),
                    guard_count=len(bank_records(sim, level, ROOM))),
        port=dict(prince=actor_port(scene.combat.player), guard=actor_port(scene.combat.guards[0]),
                  guard_count=len(scene.combat.guards)),
    )


def tick(sim, level, port, frame, keys):
    scene = port.scene
    scene.combat.rng.draws.clear()
    sim.tick(frame, keys)
    port.tick()
    return dict(keys=sorted(keys), **sample(sim, level, scene),
                native_rng=list(sim.draws), port_rng=list(scene.combat.rng.draws),
                native_calls=list(sim.combat_calls), native_sounds=list(sim.sounds),
                native_up=sim.word(sim.A5 + SAVED_UP), port_up=scene.armed_input_bank().up)


def start_room_three(program, banks):
    sim = NativeDuel(program, banks)
    level = start_level(sim, 14)
    install_sword_shapes(sim)
    if tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x21a4)) != (6, 14, 0):
        raise ValueError("Expected LEVL 2013, level kind 6 and opponent set 0")
    sim.write_word(-0x4ffe, 0)  # leave playback mode and read raw keyboard axes
    sim.write_word(-0x43b6, 0)
    sim.write_word(-0x4f92, 14)
    sim.write_word(-0x4fd2, 14)
    place_kid(sim, ROOM, 1, 200 + 207, 0)
    sim.write_long(-0x18fc, BIRTH_SEED)
    return sim, level


def run_case(program, banks, up_frames, ctrl_frames, *, distance=DISTANCE, seed=DUEL_SEED,
             frames=DUEL_FRAMES):
    sim, level = start_room_three(program, banks)

    # Use the normal hidden scene loop. Keep the actual room images available
    # to the room loader and suppress painting each sampled frame.
    port = Harness(14, peaceful=False, draw=True)
    try:
        scene = port.scene
        scene.render = lambda: None
        scene.jump_to_room(ROOM - 1, row=1, x=200, facing=1, redraw=False)
        scene.combat.rng = TracedRandom(BIRTH_SEED)
        birth = [dict(frame=frame, **tick(sim, level, port, frame, ()))
                 for frame in range(BIRTH_FRAMES)]

        # Move only the Prince to the guard's floor without reloading the guard
        # bank. The first guard runs its own controller from its natural spawn.
        x = birth[-1]["native"]["guard"]["x"] - distance
        for field, value in ((2, x + 207), (3, 346), (7, 2), (15, 8), (16, 8)):
            sim.put(KID, field, value)
        scene.jump_to_room(ROOM - 1, row=2, x=x, facing=1, reset_guards=False, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 8
        initial = sample(sim, level, scene)
        if initial["native"] != initial["port"] or initial["native"]["guard_count"] != 1:
            raise ValueError(f"Duel fixture drifted: {initial}")

        # Background animations can draw separately during the birth phase.
        # Start the duel with equal seeds and log all requests from this point.
        sim.write_long(-0x18fc, seed)
        scene.combat.rng = TracedRandom(seed)
        # Supply initial Ctrl as held hardware at the frame boundary. The Tk
        # Ctrl event can advance the first draw pose immediately between ticks.
        scene.ctrl_held = True
        keys = {"ctrl"}
        duel = [dict(frame=0, **tick(sim, level, port, BIRTH_FRAMES, keys))]
        input_frames = {"up": up_frames, "ctrl": ctrl_frames}
        for frame in range(1, frames):
            active = {key for key, held_frames in input_frames.items() if frame in held_frames}
            for key in sorted(keys ^ active):
                press(port, key, key in active)
            keys = active
            duel.append(dict(frame=frame, **tick(sim, level, port, BIRTH_FRAMES + frame, keys)))
    finally:
        port.close()
    return dict(birth=birth, initial=initial, duel=duel, distance=distance, duel_seed=seed)


def disappearance(program, banks):
    """Set both naturally generated copies to 0 HP at the same standing pose.

    Keep the Prince on the upper floor and watch the original RemoveChar
    instruction and the port's removal of the same copy from its bank.
    """
    from unicorn import UC_HOOK_CODE

    sim, level = start_room_three(program, banks)
    port = Harness(14, peaceful=False)
    try:
        scene = port.scene
        scene.jump_to_room(ROOM - 1, row=1, x=200, facing=1, redraw=False)
        scene.combat.rng = TracedRandom(BIRTH_SEED)
        for frame in range(BIRTH_FRAMES):
            tick(sim, level, port, frame, ())
        initial = sample(sim, level, scene)
        if initial['native'] != initial['port'] or initial['native']['guard_count'] != 1:
            raise ValueError(f'Shimmer fixture drifted: {initial}')
        copy, = scene.combat.guards
        sim.put(SLOTS, 15, 0)
        copy.life = 0
        native_removed, port_removed = None, None

        def watch_removal(_cpu, _address, _size, _user):
            nonlocal native_removed
            native_removed = update

        sim.cpu.hook_add(UC_HOOK_CODE, watch_removal, begin=REMOVE_CHAR, end=REMOVE_CHAR)
        native, windows = [], []
        for update in range(120):
            if native_removed is None:
                sim.tick(BIRTH_FRAMES + update, ())
                actor = actor_native(sim, SLOTS)
                if native_removed is None and actor['selected'] == 239:
                    native.append((update, actor['pose']))
            if port_removed is None:
                port.tick()
                if all(guard is not copy for guard in scene.combat.guards):
                    port_removed = update
                elif copy.state.source_sequence_id == 239:
                    windows.append((update, copy.state.action))
            if native_removed is not None and port_removed is not None:
                break
        return dict(initial=initial, native=native, port=windows,
                    native_removed=native_removed, port_removed=port_removed)
    finally:
        port.close()


def summarize(trace):
    birth, duel = trace["birth"], trace["duel"]
    return dict(
        matching_birth=sum(frame["native"] == frame["port"] for frame in birth),
        matching_duel=sum(frame["native"] == frame["port"] for frame in duel),
        first_actor_difference=next((frame["frame"] for frame in duel
                                     if frame["native"] != frame["port"]), None),
        first_rng_difference=next((frame["frame"] for frame in duel
                                   if frame["native_rng"] != frame["port_rng"]), None),
        first_up_difference=next((frame["frame"] for frame in duel
                                  if frame["native_up"] != frame["port_up"]), None),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    program = (args.source / "Prince of Persia 2.bin").read_bytes()
    source_banks = {name: (args.source / f"{name}.rsrc.bin").read_bytes()
                    for name in ("Prince", "Kid", "Guard", "Final")}
    # The crossing harness names slots 3 and 4 for the caverns. This level
    # uses ordinary Guard frame tables in slot 3 and Final art in slot 4.
    banks = dict(source_banks, Skeleton=source_banks["Guard"], Caverns=source_banks["Final"])
    cases = {
        "control": dict(up_frames={12}, ctrl_frames={14, 24}),
        "up_after_turn": dict(up_frames={12, HELD_UP_FRAME}, ctrl_frames={14, 24}),
        "counter_released_through_turn": dict(up_frames=range(12, 16), ctrl_frames={14}, distance=75),
        "counter_held_through_turn": dict(up_frames=range(12, 23), ctrl_frames={14}, distance=75),
        "counter_released_during_strike": dict(up_frames=range(12, 16), ctrl_frames={14}, distance=75, seed=25),
        "counter_held_through_strike": dict(up_frames=range(12, 23), ctrl_frames={14}, distance=75, seed=25),
        "parry_counter_released": dict(up_frames={12, 24, 25, 26}, ctrl_frames={14, 26}, frames=37),
        "parry_counter_held": dict(up_frames={12, 24, 25, 26, 27}, ctrl_frames={14, 26}, frames=37),
    }
    traces = {name: run_case(program, banks, **case) for name, case in cases.items()}
    summary = {name: summarize(trace) for name, trace in traces.items()}
    removal = disappearance(program, banks)
    summary['disappearance'] = dict(native_frames=len(removal['native']), port_frames=len(removal['port']),
                                    matching_frames=bool(removal['native']) and removal['native'] == removal['port'],
                                    native_removed=removal['native_removed'], port_removed=removal['port_removed'])
    digests = {name: hashlib.sha256(data).hexdigest() for name, data in source_banks.items()}
    result = dict(source_sha256={"program": hashlib.sha256(program).hexdigest(), **digests},
                  birth_seed=BIRTH_SEED, summary=summary, traces=traces, disappearance=removal)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
