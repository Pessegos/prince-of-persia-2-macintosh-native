"""Compare standing and eight rapid turns in native rooms 7 and 8.

Runs native FrameAdv alongside the hidden port loop. Both start from a
controlled palace setup with Jaffar at his upper-right position. Inputs
are sampled at the simulation boundary, excluding host event dispatch.
The JSON retains divergences for investigation, including ones after
the first differing actor state. No pixels or playback are compared.
"""

import argparse
from dataclasses import astuple
import hashlib
import json
from pathlib import Path

from tools.audit_temple_routes import Harness
from tools.probe_crossing_frame import (
    KID, SLOTS, append_record, bank_records, place_kid, start_level,
)
from tools.probe_final_room3_duel import (
    NativeDuel, TracedRandom, actor_native, actor_port, install_sword_shapes,
)


SEED = 1
START_X = {7: 210, 8: 260}
FRAMES = 72
WATCH = {0x60e8e: 'StairClimbing', 0x60006: 'SetSeq', 0x42206: 'LeaveBody'}


class NativePalace(NativeDuel):
    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [(address, address) for address in WATCH]

    def hook(self, cpu, address, size, user):
        if address in WATCH:
            stack = cpu.reg_read(self.registers[0])
            self.combat_calls.append(dict(routine=WATCH[address], caller=hex(self.long(stack)),
                                          actor=self.word(self.A5 - 0x504e),
                                          argument=self.word(stack + 4)
                                          if WATCH[address] == 'SetSeq' else None))
        super().hook(cpu, address, size, user)


def native_setup(program, banks, room, life):
    sim = NativePalace(program, banks)
    level = start_level(sim, 14)
    install_sword_shapes(sim)
    header = tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x21a4))
    copies = bank_records(sim, level, 6)
    if header != (6, 14, 0) or any(bank_records(sim, level, r) for r in (7, 8)) or len(copies) != 4:
        raise ValueError('Expected the preserved level-14 palace and four room-6 copies')
    record = list(next(copy for copy in copies if copy[0] == 14))
    # Idle at position 0 after the room-6 handoff. A fresh cursor loads
    # the record's default life and facing through original InitOpps.
    record[0:2] = 7, 622
    record[17] = 106
    append_record(sim, level, 8, record)
    for offset, value in ((-0x4ffe, 0), (-0x43b6, 0), (-0x4f92, 14), (-0x4fd2, 14)):
        sim.write_word(offset, value)
    place_kid(sim, room, 0, START_X[room] + 207, 0)
    sim.put(KID, 15, life)
    sim.put(KID, 16, life)
    sim.write_long(-0x18fc, SEED)
    return sim, level


def port_setup(port, room, life):
    scene = port.scene
    scene.render = lambda: None
    scene.jump_to_room(5, row=2, x=420, facing=0, redraw=False)
    combat = scene.combat
    copies = list(combat.room_encounters[5][0])
    for copy in copies:
        if copy.guard_record.cell != 14:
            combat._hurt('guard', copy, combat.player)
    port.tick(30)
    jaffar, = combat.room_encounters[7][0]
    scene.jump_to_room(room - 1, row=0, x=START_X[room], facing=1, reset_guards=False, redraw=False)
    combat.player.life = combat.player.max_life = life
    combat.rng = TracedRandom(SEED)
    return jaffar


def native_actor(sim, offset):
    actor = actor_native(sim, offset)
    # Native InitOpps can keep a side actor in the view's active bank.
    # Compare X in the coordinate system of the left palace room.
    actor['x'] += (sim.word(sim.A5 + offset + 22) - 7) * 510
    return actor


def port_actor(actor):
    state = actor_port(actor)
    state['x'] += (actor.room - 6) * 510
    return state


def run_case(program, banks, room, life, turn):
    sim, level = native_setup(program, banks, room, life)
    port = Harness(14, peaceful=False, draw=True)
    try:
        jaffar = port_setup(port, room, life)
        scene = port.scene
        trace = []
        for frame in range(FRAMES):
            # The first turn starts at 2, the next seven at 8, 14, …, 44.
            horizontal = 0
            if turn and 2 <= frame <= 44:
                horizontal = (-1, 1)[((frame + 3) // 6) % 2]
            scene.held_directions[:] = [horizontal] if horizontal else []
            sim.tick(frame, (), horizontal=horizontal)
            port.tick()
            record, = (record for r in (7, 8) for record in bank_records(sim, level, r)
                       if record[12] == 3)
            native = dict(prince=native_actor(sim, KID), jaffar=native_actor(sim, SLOTS + record[7] * 62),
                          path=record[14:17], view=sim.word(sim.A5 - 0x4fc2))
            candidate = dict(prince=port_actor(scene.combat.player), jaffar=port_actor(jaffar),
                             path=astuple(jaffar.final_info), view=scene.room_id + 1)
            trace.append(dict(frame=frame, horizontal=horizontal, native=native, port=candidate,
                              native_calls=list(sim.combat_calls), native_sounds=list(sim.sounds),
                              native_rng=list(sim.draws), port_rng=list(scene.combat.rng.draws)))
            scene.combat.rng.draws.clear()
    finally:
        port.close()
    if trace[0]['native'] != trace[0]['port']:
        raise ValueError(f'Palace setup drifted: {trace[0]}')
    return trace


def summarize(trace):
    fields = ('prince', 'jaffar', 'path', 'view')
    first = {field: next((tick['frame'] for tick in trace
                          if tick['native'][field] != tick['port'][field]), None)
             for field in fields}
    first['rng'] = next((tick['frame'] for tick in trace
                         if tick['native_rng'] != tick['port_rng']), None)
    return first


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = (args.source / 'Prince of Persia 2.bin').read_bytes()
    source_banks = {name: (args.source / f'{name}.rsrc.bin').read_bytes()
                    for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks = dict(source_banks, Skeleton=source_banks['Guard'], Caverns=source_banks['Final'])
    cases = {f'room_{room}_standing': (room, 12, False) for room in START_X}
    cases.update({f'room_{room}_turns_{life}_hp': (room, life, True)
                  for room in START_X for life in (8, 10, 11, 12)})
    traces = {name: run_case(program, banks, *parameters) for name, parameters in cases.items()}
    summary = {name: summarize(trace) for name, trace in traces.items()}
    digests = {name: hashlib.sha256(data).hexdigest()
               for name, data in dict(source_banks, program=program).items()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dict(source_sha256=digests, seed=SEED, first_difference=summary,
                                          traces=traces), indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
