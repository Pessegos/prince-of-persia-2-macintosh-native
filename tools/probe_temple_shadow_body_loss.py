"""Compare a Shadow fall with and without a free destination opponent slot."""

import argparse
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from unicorn import UC_HOOK_CODE

from tools.probe_crossing_frame import KID, append_record, bank_records, place_kid
from tools.probe_final_shadow_fall import (
    advance_chessboard_fall, sample, save_chessboard_checkpoint, setup as setup_chessboard,
)
from tools.probe_temple_player_shadow import NativeTempleShadow, expect, read_actor, setup, turn
from tools.probe_temple_shadow_followup import placed_actor


def altar_bank_setup(program, banks, occupants, checkpointed, *, simulation=NativeTempleShadow):
    sim, level = setup(program, banks, 13, 12, 12, simulation=simulation)
    sim.write_word(-0x4f98, 12)  # Entry capacity read by SetKidDefaults.
    if checkpointed:
        placed_actor(sim, 32, 19, 0)
        sim.advance(0)
    checkpoint = sim.long(sim.A5 - 0x5018)
    if bool(checkpoint) != checkpointed or checkpoint and sim.word(checkpoint + 0x44) != 12:
        raise AssertionError('The fixture started with the wrong checkpoint')

    resident, = bank_records(sim, level, 4)
    for index in range(occupants - 1):
        record = list(resident)
        record[0:2] = 10 + index % 3, 228 + 24 * index
        if not append_record(sim, level, 4, record):
            raise AssertionError('The supplied opponents do not fit in the original room')
    place_kid(sim, 29, 1, 383, 0)
    start = turn(sim, level)[99]
    expect(start, room=29, actor=1, life=4, capacity=4, body={'x': 166, 'pose': 185})
    return sim, level, checkpoint


def altar_bank_fall(program, banks, occupants, checkpointed):
    sim, level, checkpoint = altar_bank_setup(program, banks, occupants, checkpointed)
    lookup = {}

    def trace_lookup(cpu, _address, _size, _user):
        index = cpu.reg_read(sim.registers[1]) & 0xffff  # D0 from GetKidIdxAsOpp.
        lookup.update(index=index, view=sim.word(sim.A5 - 0x4fc2),
                      count=len(bank_records(sim, level, 4)))

    def trace_load(_cpu, _address, _size, _user):
        lookup.update(loaded_type=sim.word(sim.A5 - 0x504e),
                      loaded_room=sim.word(sim.A5 - 0x5040),
                      loaded_native_x=sim.word(sim.A5 - 0x5052))

    sim.cpu.hook_add(UC_HOOK_CODE, trace_lookup, begin=0x42362, end=0x42362)
    sim.cpu.hook_add(UC_HOOK_CODE, trace_load, begin=0x4236a, end=0x4236a)
    trace = {}
    for frame in range(100, 149):
        sim.advance(frame, -1)
        if frame in (122, 148):
            trace[frame] = read_actor(sim, level)
        elif frame == 144:
            trace[frame] = sample(sim)  # The Kid is now in room 0. View is still room 4.
        if frame == 122 and bank_records(sim, level, 29):
            raise AssertionError('The source bank still has the body')

    body_lost = occupants == 5
    expect(trace[122], room=4, view=4, actor=1, x=487, life=4, opponents=occupants,
           body=None if body_lost else {'x': 676, 'pose': 185})
    expect(trace[144], room=0, view=4, actor=1, life=0, method=3)
    expect(lookup, index=occupants - 1, view=4, count=occupants - int(body_lost),
           loaded_type=2 if body_lost else 0, loaded_room=4,
           loaded_native_x=275 if body_lost else 883)
    expect(trace[148], actor=2 if body_lost else 0, room=4 if body_lost else 29,
           life=0, capacity=4, x=128 if body_lost else 166,
           sequence=230 if body_lost else 213)
    if sim.long(sim.A5 - 0x5018) != checkpoint:
        raise AssertionError('The fall changed the checkpoint')
    return sim, level, dict(occupants=occupants, checkpoint=checkpointed, trace=trace, lookup=lookup)


def native_trial(program, banks, occupants, checkpointed):
    sim, _, report = altar_bank_fall(program, banks, occupants, checkpointed)
    sim.call(2, 0x1922)
    sim.call(2, 0x5cf4)
    retry = dict(sample(sim), turns=sim.word(sim.A5 - 0x5004),
                 sequence=sim.word(sim.A5 + KID + 40))
    room = 32 if checkpointed else 3
    expect(retry, room=room, view_request=room, actor=0, life=12, capacity=12, turns=0)
    return dict(report, retry=retry)


def chessboard_occupants(resident, count):
    for index in range(count):
        record = list(resident)
        record[0:3] = 4, 425 + 4 * index, 0
        record[7] = index
        yield record


def native_chessboard(directory, occupants):
    sim = setup_chessboard(directory, 433)
    level = sim.long(sim.A5 - 0x5014)
    resident, = bank_records(sim, level, 10)
    for record in chessboard_occupants(resident, occupants):
        if not append_record(sim, level, 5, record):
            raise AssertionError('The fixture did not fit in the original chessboard bank')
    trace = {}
    for frame in range(150):
        advance_chessboard_fall(sim, frame)
        if frame == 0:
            checkpoint = save_chessboard_checkpoint(sim)
        if frame in (91, 140, 141, 149):
            trace[frame] = read_actor(sim, level)
    body_lost = occupants == 5
    expect(trace[91], room=5, actor=1, life=4, opponents=occupants,
           body=None if body_lost else {'x': -269, 'pose': 185})
    expect(trace[140], room=5, actor=1, row=11, life=4)
    expect(trace[141], room=5 if body_lost else 4, actor=int(body_lost),
           x=414 if body_lost else 241, pose=185, life=0, capacity=4, method=3)
    expect(trace[149], room=5 if body_lost else 11, actor=int(body_lost), life=0)
    if sim.long(sim.A5 - 0x5018) != checkpoint:
        raise AssertionError('The chessboard fall changed the checkpoint')
    sim.call(2, 0x1922)
    sim.call(2, 0x5cf4)
    retry = sample(sim)
    expect(retry, room=4, view_request=4, actor=0, life=12, capacity=12)
    return dict(occupants=occupants, trace=trace, retry=retry)


def windows_chessboard_approach(harness):
    from tools.audit_temple_routes import MACROS, play, settle

    scene = harness.scene
    for frame in range(43):
        scene.held_directions[:] = [(-1, 1)[((frame + 5) // 6) % 2]]
        harness.tick()
    scene.held_directions.clear()
    harness.tick(8)
    expect(dict(actor=scene.sequence_state.actor_type, life=scene.combat.player.life,
                capacity=scene.combat.player.max_life), actor=1, life=4, capacity=4)
    for move in ('runR5', 'hopR'):
        play(harness, MACROS[move])
        if not settle(harness):
            raise AssertionError('The chessboard approach did not settle')


def windows_chessboard(occupants):
    from tools.audit_temple_routes import Harness, press

    harness = Harness(14, peaceful=False)
    try:
        harness.number = 14
        scene = harness.scene
        scene.jump_to_room(3, row=1, x=226, facing=1, redraw=False)
        combat = scene.combat
        player = combat.player
        player.life = player.max_life = 12
        checkpoint = scene.capture_rebirth_checkpoint(scene.checkpoints[0])

        # Supply the same room-5 records as the native chessboard comparison.
        level = bytearray(combat.level)
        bank = 0x20e6 + 5 * 0xc0
        if struct.unpack_from('>H', level, bank)[0] or 4 in combat.room_encounters:
            raise AssertionError('Expected an empty, unvisited chessboard bank')
        resident = struct.unpack_from('>19h', level, 0x20e8 + 10 * 0xc0)
        struct.pack_into('>H', level, bank, occupants)
        for index, record in enumerate(chessboard_occupants(resident, occupants)):
            struct.pack_into('>19h', level, bank + 2 + index * 38, *record)
        combat.level = bytes(level)
        combat._load_room(4)

        def state():
            player = scene.combat.player
            magic = getattr(scene.game.caverns, 'final_magic', None)
            return dict(room=scene.room_id + 1, row=scene.terrain_motion.row, x=scene.player_x,
                        actor=scene.sequence_state.actor_type, pose=scene.action, life=player.life,
                        capacity=player.max_life, method=scene.death.method,
                        body_room=magic.body.room + 1 if magic and magic.body else None,
                        opponents=len(scene.combat.guards))

        windows_chessboard_approach(harness)
        arrival = state()
        expect(arrival, room=5, actor=1, body_room=4, opponents=occupants)
        press(harness, 'R', True)
        for _ in range(90):
            harness.tick()
            if not player.alive:
                break
        press(harness, 'R', False)
        death = state()
        expect(death, room=4, row=1, x=241, actor=0, pose=185, life=0, method=3, body_room=None)
        if scene.checkpoint is not checkpoint:
            raise AssertionError('The Windows body return changed the checkpoint')
        for _ in range(24):
            harness.tick()
            if scene.room_id == 10:
                break
        defeat = state()
        expect(defeat, room=11, actor=0, life=0)
        retry_key = SimpleNamespace(keysym='space', state=0, char=' ')
        scene.dev_key_press(retry_key)
        scene.dev_key_release(retry_key)
        retry = state()
        expect(retry, room=4, actor=0, life=12, capacity=12, body_room=None)
        return dict(occupants=occupants, arrival=arrival, death=death, defeat=defeat, retry=retry)
    finally:
        harness.close()


def run(source, compare_windows):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    report = dict(temple=[native_trial(program, banks, occupants, checkpoint)
                         for occupants in (4, 5) for checkpoint in (False, True)],
                  final=[native_chessboard(directory, occupants) for occupants in (4, 5)])
    if compare_windows:
        with TemporaryDirectory(prefix='pop2-shadow-body-') as user_data:
            with patch.dict(os.environ, POP2_USER_DATA=user_data, POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy'):
                report['windows_final'] = [windows_chessboard(occupants) for occupants in (4, 5)]
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    parser.add_argument('--compare-windows', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.compare_windows), indent=2))
