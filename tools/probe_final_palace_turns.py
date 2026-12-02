"""Compare standing and eight rapid turns in native rooms 7 and 8.

Runs native FrameAdv alongside the hidden port loop after both execute
the last copy's transfer from room 6. The original supplies the start
after the other three copies have died. The port plays in from room 5.
Turn inputs are supplied at the simulation boundary.
The JSON retains divergences for investigation, including ones after
the first differing actor state. No pixels or playback are compared.
"""

import argparse
from dataclasses import astuple
import hashlib
import json
from pathlib import Path
import struct

from tests.test_final_whole_route import (
    CRYSTAL_ROUTE, LEFT_PALACE_ROUTE, RIGHT_PALACE_ROUTE, crystal_macros,
)
from tools.audit_temple_routes import Harness, MACROS, play, settle
from tools.probe_crossing_frame import (
    KID, SLOTS, append_record, bank_records, place_kid, start_level,
)
from tools.probe_final_room3_duel import (
    NativeDuel, TracedRandom, actor_native, actor_port, install_sword_shapes,
)


SEED = 1
FRAMES = 72
WATCH = {0x60e8e: 'StairClimbing', 0x60006: 'SetSeq', 0x42206: 'LeaveBody',
         0x919fa: 'TransferLastCopy'}
BEHIND_FLOOR_RESULT = 0x60ed8


class NativePalace(NativeDuel):
    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [
            (address, address) for address in (*WATCH, BEHIND_FLOOR_RESULT)]

    def hook(self, cpu, address, size, user):
        if address in WATCH:
            stack = cpu.reg_read(self.registers[0])
            self.combat_calls.append(dict(routine=WATCH[address], caller=hex(self.long(stack)),
                                          actor=self.word(self.A5 - 0x504e),
                                          argument=self.word(stack + 4)
                                          if WATCH[address] == 'SetSeq' else None))
        if address == BEHIND_FLOOR_RESULT:
            self.combat_calls.append(dict(routine='StairClimbingBehindFloor',
                                          actor=self.word(self.A5 - 0x504e),
                                          column=self.word(self.A5 - 0x34a8),
                                          room=self.word(self.A5 - 0x34aa),
                                          floor=cpu.reg_read(self.registers[1]) & 0xffff))
        super().hook(cpu, address, size, user)


def native_setup(program, banks, room, life, player_state, *, bad_facing=False, simulation=NativePalace):
    sim = simulation(program, banks)
    level = start_level(sim, 14)
    install_sword_shapes(sim)
    header = tuple(sim.word(level + off) for off in (0x2186, 0x218a, 0x21a4))
    copies = bank_records(sim, level, 6)
    if header != (6, 14, 0) or any(bank_records(sim, level, r) for r in (7, 8)) or len(copies) != 4:
        raise ValueError('Expected the preserved level-14 palace and four room-6 copies')
    for offset, value in ((-0x4ffe, 0), (-0x43b6, 0), (-0x4f92, 14), (-0x4fd2, 14)):
        sim.write_word(offset, value)
    record = next(copy for copy in copies if copy[0] == 14)
    # Supply the earlier losses as a one-record bank. Run normal InitOpps
    # and FrameAdv for the original shimmer, removal and transfer.
    room6_count = level + 0x20e6 + 6 * 0xc0
    sim.cpu.mem_write(room6_count, b'\0\0')
    append_record(sim, level, 6, record)
    place_kid(sim, 6, 2, 540, 0)
    sim.write_long(-0x18fc, SEED)
    transfer = []
    for frame in range(60):
        sim.tick(frame, ())
        room6 = bank_records(sim, level, 6)
        room8 = bank_records(sim, level, 8)
        transfer.append(dict(frame=frame, room6=room6, room8=room8,
                             actor=actor_native(sim, SLOTS), calls=list(sim.combat_calls)))
        if room8:
            break
    if (room6 or len(room8) != 1
            or not any(call['routine'] == 'TransferLastCopy' for call in sim.combat_calls)):
        raise ValueError(f'Native last-copy transfer did not complete: {transfer[-1]}')
    transferred, = room8
    if (transferred[1:3], transferred[4:6], transferred[9], transferred[12:17]) != (
            (622, -1), (2, 3), 3, (3, 3, 0, 0, 0)):
        raise ValueError(f'Unexpected transferred record: {transferred}')
    if bad_facing:
        # Negative control for the old fixture. This is the only changed
        # word in the record produced by the real transfer.
        room8_facing = level + 0x20e6 + 8 * 0xc0 + 2 + 4
        sim.cpu.mem_write(room8_facing, struct.pack('>h', 255))
    place_kid(sim, room, 0, player_state.current_x + 207, 0 if player_state.facing else -1)
    sim.put(KID, 20, player_state.source_sequence_id)
    sim.put(KID, 15, life)
    sim.put(KID, 16, life)
    sim.write_long(-0x18fc, SEED)
    return sim, level, transfer


def port_setup(port, room, life):
    scene = port.scene
    scene.render = lambda: None
    combat = scene.combat
    port.number = 14
    scene.jump_to_room(4, row=1, x=460, facing=1, redraw=False)
    combat.player.life = combat.player.max_life = life
    moves = CRYSTAL_ROUTE + LEFT_PALACE_ROUTE + (RIGHT_PALACE_ROUTE if room == 8 else ())
    macros = {**MACROS, **crystal_macros()}
    route = []
    for move in moves:
        play(port, macros[move])
        if not move.startswith('crystal-') and not settle(port):
            raise ValueError(f'Port approach did not settle on {move}: {port.player()}')
        route.append(dict(move=move, player=port.player(), remaining=[
            actor.guard_record.cell for actor in combat.room_encounters.get(5, ([], []))[0]]))
    jaffar, = combat.room_encounters[7][0]
    if (scene.room_id, combat.player.row, combat.player.life, jaffar.state.current_x,
            jaffar.state.selected_sequence_id, astuple(jaffar.final_info)) != (
            room - 1, 0, life, 415, 2, (0, 0, 0)):
        raise ValueError(f'Port approach drifted: {route[-1]}')
    combat.rng = TracedRandom(SEED)
    return jaffar, route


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


def run_case(program, banks, room, life, turn, *, bad_facing=False, current_count=False):
    port = Harness(14, peaceful=False, draw=True)
    try:
        jaffar, route = port_setup(port, room, life)
        scene = port.scene
        sim, level, transfer = native_setup(
            program, banks, room, life, scene.sequence_state, bad_facing=bad_facing)
        if current_count:
            combat = scene.combat
            advance_path = combat._advance_final_path

            def sample_current_count(figure):
                combat.final_turns = scene.game.caverns.final_magic.turns
                advance_path(figure)

            combat._advance_final_path = sample_current_count
        direction = 1 if scene.sequence_state.facing else -1
        trace = []
        for frame in range(FRAMES):
            # The first turn starts at 2, the next seven at 8, 14, …, 44.
            horizontal = 0
            if turn and 2 <= frame <= 44:
                horizontal = direction * (-1, 1)[((frame + 3) // 6) % 2]
            scene.held_directions[:] = [horizontal] if horizontal else []
            sim.tick(frame, (), horizontal=horizontal)
            port.tick()
            records = [record for r in (7, 8) for record in bank_records(sim, level, r)]
            record, = (record for record in records if record[12] == 3)
            slot = SLOTS + record[7] * 62
            native = dict(prince=native_actor(sim, KID), jaffar=native_actor(sim, slot),
                          path=record[14:17], view=sim.word(sim.A5 - 0x4fc2))
            candidate = dict(prince=port_actor(scene.combat.player), jaffar=port_actor(jaffar),
                             path=astuple(jaffar.final_info), view=scene.room_id + 1)
            body_slot = next((rec[7] for rec in records if rec[12] == 10), None)
            native_body = None if body_slot is None else sim.word(sim.A5 + SLOTS + body_slot * 62 + 10)
            magic = scene.game.caverns.final_magic
            trace.append(dict(frame=frame, horizontal=horizontal, native=native, port=candidate,
                              native_jaffar_facing_word=sim.word(sim.A5 + slot + 2),
                              body_pose=dict(native=native_body,
                                             port=None if magic.body is None else magic.body.state.action),
                              turns=dict(native=sim.word(sim.A5 - 0x5004), port=magic.turns,
                                         port_controller=scene.combat.final_turns),
                              native_calls=list(sim.combat_calls), native_sounds=list(sim.sounds),
                              native_rng=list(sim.draws), port_rng=list(scene.combat.rng.draws)))
            scene.combat.rng.draws.clear()
    finally:
        port.close()
    if trace[0]['native'] != trace[0]['port']:
        raise ValueError(f'Palace setup drifted: {trace[0]}')
    if trace[0]['native_jaffar_facing_word'] != (255 if bad_facing else -1):
        raise ValueError(f'Unexpected initial facing word: {trace[0]}')
    return dict(native_transfer=transfer, port_approach=route, turns=trace)


def summarize(trace):
    fields = ('prince', 'jaffar', 'path', 'view')
    first = {field: next((tick['frame'] for tick in trace
                          if tick['native'][field] != tick['port'][field]), None)
             for field in fields}
    first['rng'] = next((tick['frame'] for tick in trace
                         if tick['native_rng'] != tick['port_rng']), None)
    first['body_pose'] = next((tick['frame'] for tick in trace
                               if tick['body_pose']['native'] != tick['body_pose']['port']), None)
    return first


def verify_facing_control(traces):
    """Keep the one-word control meaningful as the port or harness evolves."""
    for name in ('room_7_turns_12_hp', 'room_8_turns_12_hp', 'room_8_bad_facing_control'):
        turn = traces[name]['turns'][20]
        expected = (7, 0, 50) if name.endswith('_control') else (8, 1, 68)
        floor, = (call for call in turn['native_calls']
                  if call['routine'] == 'StairClimbingBehindFloor' and call['actor'] == 6)
        actual = (floor['column'], floor['floor'], turn['native']['jaffar']['selected'])
        if actual != expected:
            raise ValueError(f'Native descent control drifted in {name}: {actual}, expected {expected}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    program = (args.source / 'Prince of Persia 2.bin').read_bytes()
    source_banks = {name: (args.source / f'{name}.rsrc.bin').read_bytes()
                    for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks = dict(source_banks, Skeleton=source_banks['Guard'], Caverns=source_banks['Final'])
    cases = {f'room_{room}_standing': (room, 12, False) for room in (7, 8)}
    cases.update({f'room_{room}_turns_{life}_hp': (room, life, True)
                  for room in (7, 8) for life in (8, 10, 11, 12)})
    traces = {name: run_case(program, banks, *parameters) for name, parameters in cases.items()}
    traces['room_8_bad_facing_control'] = run_case(program, banks, 8, 12, True, bad_facing=True)
    traces['room_8_current_count_control'] = run_case(program, banks, 8, 12, True, current_count=True)
    verify_facing_control(traces)
    summary = {name: summarize(case['turns']) for name, case in traces.items()}
    digests = {name: hashlib.sha256(data).hexdigest()
               for name, data in dict(source_banks, program=program).items()}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(dict(source_sha256=digests, seed=SEED, first_difference=summary,
                                          traces=traces), indent=2) + '\n', encoding='utf-8')
    print(json.dumps(summary, indent=2))


if __name__ == '__main__':
    main()
