"""Trace the abandoned body through lost footing, landing and scythe contact."""

import argparse
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest.mock import patch

from unicorn import UC_HOOK_CODE

from tools.probe_crossing_frame import KID, SLOTS, Snapshot, bank_records, place_kid
from tools.probe_final_shadow_fall import advance_chessboard_fall, sample, setup as setup_chessboard
from tools.probe_temple_player_shadow import expect
from tools.probe_temple_shadow_body_loss import windows_chessboard_approach
from tools.probe_temple_shadow_continuous import InputReplay, transform
from tools.probe_temple_shadow_followup import foreground


CHESSBOARD_SUPPORT = (13, 14, 15)  # Native room 4, beneath the settled body.


def body_slot(sim, level, view):
    for index, record in enumerate(bank_records(sim, level, view)):
        slot = SLOTS + index * 62
        if record[12] == 10 and sim.word(sim.A5 + slot + 8) == 0:
            return index, slot
    return None


def native_state(sim, level):
    kid = sample(sim)
    entry = body_slot(sim, level, kid['view'])
    body = None
    if entry is not None:
        index, slot = entry
        words = struct.unpack('>31h', sim.cpu.mem_read(sim.A5 + slot, 62))
        body = dict(slot=index, room=words[11], row=words[7], x=words[2] - 207, facing=words[1],
                    y=words[3], pose=words[5], alive=words[14], life=words[15], capacity=words[16])
    return dict(kid, facing=sim.word(sim.A5 + KID + 2), body=body)


def loose_floor(program, banks):
    replay = InputReplay.from_level(program, banks, 10, 12, 12)
    sim, level = replay.sim, replay.level
    place_kid(sim, 12, 2, 266, 0)
    replay.advance(count=3)
    slab = level + 11 * 60 + 21 * 2
    door = foreground(level, 19, 15)
    if (sim.word(slab), sim.word(door)) != (11, 0):
        raise AssertionError('Expected the original loose tile and closed stairs')
    transform(replay)
    falling = dict(frame=replay.frame - 1, **native_state(sim, level))
    expect(falling, frame=167, room=19, actor=1, life=4, capacity=4)
    expect(falling['body'], room=19, row=1, x=77, y=162, pose=105, life=4)
    if sim.word(slab) != 0:
        raise AssertionError('The loose floor did not release')
    replay.advance(count=5)
    landed = dict(frame=replay.frame - 1, **native_state(sim, level))
    expect(landed, frame=172, room=19, actor=1, life=4, capacity=4)
    expect(landed['body'], room=19, row=2, x=51, y=346, pose=185, life=0, capacity=4)
    replay.advance(count=15)
    standing = dict(frame=replay.frame - 1, **native_state(sim, level))
    expect(standing, frame=187, room=19, x=124, pose=15, actor=1, life=4)
    expect(standing['body'], x=51, pose=185, life=0, alive=6)
    for keys, frames in (('l', 6), ('', 8), ('d', 35)):
        replay.advance(keys, frames)
    reunited = replay.mark()
    expect(reunited, frame=236, room=19, row=2, x=38, actor=0, life=4, capacity=4,
           sequence=231, body=None)
    replay.advance(count=20)
    if sim.word(door) != 79:
        raise AssertionError('The slab did not open the stairs')
    return dict(falling=falling, landed=landed, standing=standing, reunited=reunited, stairs_phase=79)


def scythe(program, banks, abandon_body):
    replay = InputReplay.from_level(program, banks, 13, 12, 12)
    sim, level = replay.sim, replay.level
    place_kid(sim, 20, 1, 630, -1)
    if abandon_body:
        transform(replay)
        expect(replay.mark(), actor=1, life=4, body={'x': 433, 'pose': 185})
        index, slot = body_slot(sim, level, 20)
        sim.put(slot, 2, 441)
        record_x = level + 0x20e8 + 20 * 0xc0 + index * 38 + 2
        sim.cpu.mem_write(record_x, struct.pack('>h', 441))
    else:
        replay.advance(count=65)
        place_kid(sim, 20, 1, 441, 0)

    for cell in (13, 14):
        phase = foreground(level, 20, cell)
        sim.cpu.mem_write(phase, struct.pack('>H', (sim.word(phase) & ~31) | 2))
    seen = []

    def trace(_cpu, address, _size, _user):
        seen.append((hex(address), replay.word(-0x504e), replay.word(-0x504c),
                     replay.word(-0x5052) - 207))

    for address in (0x558fa, 0x55942):
        sim.cpu.hook_add(UC_HOOK_CODE, trace, begin=address, end=address)
    replay.advance()
    result = native_state(sim, level)
    if abandon_body:
        expect(result, room=20, x=423, actor=1, life=4, method=0)
        expect(result['body'], row=1, x=234, facing=0, pose=185, life=4)
        if seen != [('0x558fa', 0, 185, 234)]:
            raise AssertionError(seen)
    else:
        expect(result, room=20, x=234, facing=0, actor=0, life=0, method=5)
        if seen != [('0x558fa', 0, 15, 234), ('0x55942', 0, 15, 234)]:
            raise AssertionError(seen)
    return dict(result=result, contact=seen)


def native_support(directory):
    sim = setup_chessboard(directory, 433)
    level = sim.long(sim.A5 - 0x5014)
    for frame in range(92):
        advance_chessboard_fall(sim, frame)
    arrived = native_state(sim, level)
    expect(arrived, room=5, actor=1, life=4)
    expect(arrived['body'], room=5, row=1, x=-269, pose=185, life=4)

    split = Snapshot(sim)
    results = {}
    for support_removed in (False, True):
        split.restore(sim)
        if support_removed:
            for cell in CHESSBOARD_SUPPORT:
                tile = level + 3 * 60 + cell * 2
                if sim.word(tile) != 1:
                    raise AssertionError('Expected the original room-4 floor')
                sim.cpu.mem_write(tile, bytes(2))
        trace = {}
        for frame in range(92, 159):
            sim.write_word(-0x4fc4, 0)
            sim.tick(frame, (), horizontal=-1 if 122 <= frame <= 134 else 0)
            if frame in (121, 134, 135, 143, 158):
                trace[frame] = native_state(sim, level)
        expect(trace[121], room=5, life=4)
        expect(trace[121]['body'], row=1, x=-269, y=226, pose=185)
        expect(trace[134], room=4, actor=1, life=4)
        expect(trace[134]['body'], row=1, x=241, y=226, pose=185)
        if support_removed:
            expect(trace[135]['body'], row=2, x=241, y=231, pose=102, life=4)
            expect(trace[143]['body'], row=3, x=243, y=466, pose=185, life=0)
        else:
            expect(trace[143]['body'], row=1, x=241, y=226, pose=185, life=4)
        expect(trace[158], room=4, actor=1, life=4, capacity=4)
        results['removed' if support_removed else 'intact'] = trace
    return dict(arrived=arrived, **results)


def windows_support():
    from tools.audit_temple_routes import Harness, press

    harness = Harness(14, peaceful=False)
    try:
        harness.number = 14
        scene = harness.scene
        scene.jump_to_room(3, row=1, x=226, facing=1, redraw=False)
        player = scene.combat.player
        player.life = player.max_life = 12
        windows_chessboard_approach(harness)

        def state():
            body = scene.game.caverns.final_magic.body
            return dict(room=scene.room_id + 1, actor=scene.sequence_state.actor_type,
                        life=player.life, capacity=player.max_life, body_room=body.room + 1,
                        body_row=body.row, body_x=body.state.target_x,
                        body_pose=body.state.action, body_y=body.state.current_y)

        arrived = state()
        expect(arrived, room=5, actor=1, life=4, body_room=4, body_row=1, body_x=241, body_pose=185)
        level = bytearray(scene.level_map.level)
        for cell in CHESSBOARD_SUPPORT:
            if scene.level_map.tile(3, cell % 10, cell // 10).kind != 1:
                raise AssertionError('Expected the matching room-4 floor')
            struct.pack_into('>H', level, 3 * 60 + cell * 2, 0)
        scene.level_map.level = bytes(level)
        harness.tick(30)
        offscreen = state()
        if offscreen != arrived:
            raise AssertionError(offscreen)
        press(harness, 'L', True)
        for _ in range(45):
            harness.tick()
            if scene.room_id == 3:
                break
        press(harness, 'L', False)
        harness.tick(24)
        returned = state()
        # Windows stores the physical room. Native X 243 and projected
        # Y 466 in room 4 are the floor of room 3, at local Y 106.
        expect(returned, room=4, actor=1, life=4, capacity=4, body_room=3, body_row=0,
               body_x=243, body_pose=185, body_y=0)
        return dict(arrived=arrived, offscreen=offscreen, returned=returned)
    finally:
        harness.close()


def run(source, compare_windows):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    report = dict(loose_floor=loose_floor(program, banks),
                  scythe=dict(body=scythe(program, banks, True), human=scythe(program, banks, False)),
                  native_support=native_support(directory))
    if compare_windows:
        with TemporaryDirectory(prefix='pop2-shadow-support-') as user_data:
            with patch.dict(os.environ, POP2_USER_DATA=user_data, POP2_NO_GAMEPAD='1', SDL_AUDIODRIVER='dummy'):
                report['windows_support'] = windows_support()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    parser.add_argument('--compare-windows', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.compare_windows), indent=2))
