"""Replay a mixed Shadow Man completion and Temple item/body cases in original CODE.

Output comes from the preserved Macintosh program under the headless FrameAdv
harness. The level-10 route supplies entry health and keyboard axes, then uses
continuous input through the original exit request. Potions and the full-room
bank comparison use separately documented fixtures.
"""

import argparse
import json
from pathlib import Path

from unicorn import UC_HOOK_CODE

from tools.probe_crossing_frame import KID, SLOTS, Snapshot, append_record, bank_records, place_kid
from tools.probe_final_shadow_fall import sample
from tools.probe_temple_player_shadow import TEMPLE, expect, read_actor, setup, turn
from tools.probe_temple_shadow_followup import foreground, revive_at_altar


class InputReplay:
    def __init__(self, sim, level, *, frame=100):
        self.sim, self.level = sim, level
        self.frame = frame
        self.keys = ''
        self.views = []
        self.sim.cpu.hook_add(UC_HOOK_CODE, self.modifier, begin=0x255d2, end=0x255d2)

    @classmethod
    def from_level(cls, program, banks, number, life, capacity):
        return cls(*setup(program, banks, number, life, capacity))

    def modifier(self, _cpu, _address, _size, _user):
        if 's' in self.keys:
            self.sim.write_word(-0x3494, -1)  # Macintosh Shift axis.

    def advance(self, keys='', count=1):
        self.keys = keys
        self.sim.down = 'd' in keys
        axis = 1 if 'r' in keys else -1 if 'l' in keys else 0
        buttons = tuple(key for char, key in (('u', 'up'), ('a', 'ctrl')) if char in keys)
        for _ in range(count):
            self.sim.advance(self.frame, axis, buttons)
            self.frame += 1
            view = self.sim.word(self.sim.A5 - 0x4fc2)
            if not self.views or self.views[-1] != view:
                self.views.append(view)

    def mark(self):
        return dict(frame=self.frame - 1, **read_actor(self.sim, self.level))

    def word(self, offset):
        return self.sim.word(self.sim.A5 + offset)


def transform(replay):
    opposite = 1 if replay.word(KID + 2) == -1 else -1
    for frame in range(65):
        axis = opposite * (-1) ** ((frame + 3) // 6) if 2 <= frame <= 44 else 0
        replay.advance('r' if axis > 0 else 'l' if axis < 0 else '')


def first_birdhead(replay):
    replay.advance('r', 35)
    expect(replay.mark(), room=11, row=2, x=88, actor=0, life=12, opponents=1)
    for tick in range(160):
        kid = sample(replay.sim)
        if not kid['life'] or kid['room'] != 11:
            raise AssertionError(kid)
        if not replay.word(SLOTS + 30):
            return
        distance = replay.word(SLOTS + 4) - 207 - kid['x']
        if not replay.word(KID + 26):
            keys = 'a' if kid['pose'] == 15 else 'r'
        elif replay.word(SLOTS + 10) == 152:
            keys = 'u'
        elif abs(distance) > 70:
            keys = 'r' if distance > 0 else 'l'
        else:
            keys = 'a' if tick % 2 == 0 else ''
        replay.advance(keys)
    raise AssertionError('The first Birdhead is still alive')


def complete_level10(program, banks):
    replay = InputReplay.from_level(program, banks, 10, 12, 12)
    sim, level = replay.sim, replay.level
    turn(sim, level, alternate=False)  # 100 idle frames at the original entry.
    start = replay.mark()
    expect(start, room=22, actor=0, life=12, capacity=12)
    first_birdhead(replay)
    fought = replay.mark()
    expect(fought, frame=250, room=11, actor=0, life=11)
    replay.advance('d', 40)
    replay.advance('', 8)
    expect(replay.mark(), pose=15, room=11, x=456)
    transform(replay)
    shadow = replay.mark()
    expect(shadow, room=11, actor=1, life=3, capacity=4, body={'x': 446, 'pose': 185})

    for keys, frames in (('r', 6), ('l', 11)):
        replay.advance(keys, frames)
    away = replay.mark()
    expect(away, room=8, actor=1, body={'x': -64, 'pose': 185})
    replay.advance('', 14)
    replay.advance('d', 10)
    reunion = replay.mark()
    expect(reunion, room=11, actor=0, life=3, capacity=4, body=None)

    # Climb in room 8, then grab the lower ledge on the jump across room 14.
    for keys, frames in (('', 8), ('r', 35), ('', 8), ('u', 35), ('', 8),
                         ('r', 46), ('us', 40), ('s', 10), ('', 5)):
        replay.advance(keys, frames)
    ledge = replay.mark()
    expect(ledge, room=14, row=2, x=343, pose=15, life=3)

    # Jump and climb into room 12. Its loose slab then opens the exit below.
    for keys, frames in (('rus', 3), ('rs', 14), ('s', 4), ('us', 24), ('s', 10), ('', 20)):
        replay.advance(keys, frames)
    before_slab = replay.mark()
    expect(before_slab, room=12, row=2, x=50, pose=15, life=3)
    slab = level + 11 * 60 + 21 * 2
    door = level + 0x780 + 18 * 120 + 15 * 4
    if sim.word(slab) != 11 or sim.word(door) != 0:
        raise AssertionError('Expected the intact slab and closed exit')
    replay.advance('r', 80)
    replay.advance('l', 17)
    replay.advance('', 10)
    at_exit = replay.mark()
    expect(at_exit, room=19, row=1, actor=0, life=2, capacity=4)
    if sim.word(slab) != 0 or sim.word(door) & 255 != 79:
        raise AssertionError('The original loose floor did not open the exit')
    for _ in range(45):
        replay.advance('u')
        if replay.word(-0x4f92) == 11:
            break
    else:
        raise AssertionError('The exit stairs did not request level 11')
    finished = replay.mark()
    expect(finished, frame=804, room=19, actor=0, life=2, capacity=4, sequence=70)
    return dict(start=start, fought=fought, shadow=shadow, away=away, reunion=reunion,
                ledge=ledge, before_slab=before_slab, at_exit=at_exit, finished=finished,
                primary_views=replay.views, next_level=11)


def potion_cases(program, banks):
    fixtures = ((10, 17, 2, 1, 3, 4), (10, 32, 16, 2, 5, 5), (11, 15, 24, 5, 1, 4),
                (12, 23, 24, 6, 2, 4), (13, 18, 4, 3, 2, 4))
    result = []
    for number, room, cell, kind, human_life, human_capacity in fixtures:
        for actor in (0, 1):
            replay = InputReplay.from_level(program, banks, number, 2, 4)
            sim, level = replay.sim, replay.level
            row, col = divmod(cell, 10)
            place_kid(sim, room, row, 207 + 51 * col + 27, 0)
            sim.put(KID, 4, actor)
            tile = level + (room - 1) * 60 + 2 * cell
            foreground = level + 0x780 + (room - 1) * 120 + 4 * cell
            if sim.word(tile) != 10 or (sim.word(foreground) >> 5) & 7 != kind:
                raise AssertionError((number, room, cell, kind))
            trace = {}
            for i in range(50):
                replay.advance('s')
                if i in (3, 9, 19, 49):
                    trace[i + 100] = dict(state=replay.mark(), tile=sim.word(tile),
                                          holding=replay.word(-0x346e), floating=replay.word(-0x4fa6))
            expect(trace[103], holding=kind, tile=1)
            expect(trace[149]['state'], actor=actor, life=(2 if actor and kind != 1 else human_life),
                   capacity=4 if actor else human_capacity)
            expect(trace[149], holding=kind if actor and kind != 1 else 0, tile=1)
            expect(trace[109]['state'], sequence=111 if kind == 6 and not actor else 78)
            expect(trace[119], floating=228 if kind == 3 and not actor else 0)
            result.append(dict(level=number, room=room, cell=cell, kind=kind, actor=actor, trace=trace))
    return result


def discarded_genie(program, banks):
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    sim, level = replay.sim, replay.level
    place_kid(sim, 23, 2, 438, 0)
    turn(sim, level)
    replay.advance('s', 50)
    drank = replay.mark()
    expect(drank, actor=1, life=4, pose=15, opponents=0)
    replay.advance('d', 15)
    replay.advance('', 25)
    rejoined = replay.mark()
    expect(rejoined, actor=0, life=4, pose=15, opponents=0, body=None)
    if sim.word(level + 22 * 60 + 48) != 1 or replay.word(-0x346e) != 6:
        raise AssertionError('Expected the discarded flask and untouched effect word')
    return dict(drank=drank, rejoined=rejoined, potion_word=6)


def level13_blade_approach(replay):
    turn(replay.sim, replay.level, alternate=False)
    for keys, frames in (('l', 8), ('', 12), ('rus', 3), ('rs', 14), ('s', 4), ('us', 24), ('', 3),
                         ('d', 6), ('dl', 8), ('', 11), ('l', 14), ('lus', 3), ('ls', 14), ('s', 4),
                         ('us', 24), ('', 12), ('l', 5), ('lu', 3), ('l', 14), ('', 11)):
        replay.advance(keys, frames)
    expect(replay.mark(), frame=296, room=20, row=1, x=423, actor=0, life=12)


def hazards(program, banks):
    results = {'scythe': {}, 'spikes': {}}
    for kind, health in ((0, 4), (1, 12)):
        form = 'shadow' if kind else 'human'
        replay = InputReplay.from_level(program, banks, 13, 12, 12)
        level13_blade_approach(replay)
        cells = (13, 14)
        if tuple(replay.sim.word(replay.level + 19 * 60 + cell * 2) for cell in cells) != (12, 13):
            raise AssertionError('Expected the original room-20 scythe')
        if kind:
            transform(replay)
        else:
            replay.advance('', 65)
        expect(replay.mark(), actor=kind, x=423, pose=15,
               life=4 if kind else 12, capacity=4 if kind else 12)
        if any(replay.sim.word(foreground(replay.level, 20, cell)) & 31 for cell in cells):
            raise AssertionError('Expected the original scythe at rest')
        replay.advance('l', 19)
        phases = [replay.sim.word(foreground(replay.level, 20, cell)) & 31 for cell in cells]
        if phases != [2, 2]:
            raise AssertionError(phases)
        contact = replay.mark()
        expect(contact, room=20, x=234, life=4 if kind else 0, method=0 if kind else 5)
        results['scythe'][form] = dict(phases=phases, contact=contact)
        if kind:
            for keys, frames in (('l', 1), ('lu', 3), ('l', 14)):
                replay.advance(keys, frames)
            across = replay.mark()
            expect(across, frame=398, room=9, x=427, life=4, body={'x': 943, 'pose': 185})
            split = Snapshot(replay.sim)
            split_frame, split_views = replay.frame, replay.views.copy()
            replay.advance('', 30)
            beyond_blade = replay.mark()
            expect(beyond_blade, room=16, pose=15, life=4, body={'x': 943, 'pose': 185})

            split.restore(replay.sim)
            replay.frame, replay.views = split_frame, split_views
            for keys, frames in (('r', 53), ('', 15), ('d', 35)):
                replay.advance(keys, frames)
            reunited = replay.mark()
            expect(reunited, frame=501, room=20, row=1, x=446, life=4, actor=0, body=None, sequence=231)
            results['scythe'][form].update(across=across, beyond_blade=beyond_blade, reunited=reunited)
        else:
            expect(contact, sequence=113)

        replay = InputReplay.from_level(program, banks, 10, health, health)
        place_kid(replay.sim, 13, 2, 630, -1)
        if kind:
            transform(replay)
        else:
            replay.advance('', 65)
        expect(replay.mark(), actor=kind, x=423, pose=15, life=4, capacity=4)
        if replay.sim.word(replay.level + 12 * 60 + 26 * 2) != 2:
            raise AssertionError('Expected the original room-13 wall spikes')
        tile = foreground(replay.level, 13, 26)
        replay.sim.cpu.mem_write(tile, bytes(2))  # Start both at untriggered spikes.
        replay.advance('l', 5)
        contact = replay.mark()
        expect(contact, room=13, x=396, life=4 if kind else 0,
               method=0 if kind else 4, sequence=1 if kind else 51)
        phase = replay.sim.word(tile)
        if phase != (143 if kind else 240):
            raise AssertionError(phase)
        results['spikes'][form] = dict(phase=phase, contact=contact)
    return results


def body_capacity(program, banks):
    human = InputReplay.from_level(program, banks, 10, 12, 12)
    turn(human.sim, human.level, alternate=False)
    human.advance('r', 35)
    template, = bank_records(human.sim, human.level, 11)  # Original generator's output.
    results = []
    for count in (4, 5):
        replay = InputReplay.from_level(program, banks, 10, 12, 12)
        sim, level = replay.sim, replay.level
        turn(sim, level)
        for index in range(count):
            record = list(template)
            record[1] = 440 + 35 * index
            if not append_record(sim, level, 11, record):
                raise AssertionError((count, index))
        replay.advance('r', 34)
        arrival = replay.mark()
        expect(arrival, room=11, actor=1, opponents=count,
               body={'x': -297, 'pose': 185} if count == 4 else None)
        if bank_records(sim, level, 22):
            raise AssertionError('Source bank retained the body')
        for _ in range(90):
            replay.advance('l')
            actor = sample(sim)
            if actor['room'] == 22 and actor['x'] <= 270:
                break
        replay.advance('', 16)
        returned = replay.mark()
        expect(returned, room=22, actor=1, body={'x': 213, 'pose': 185} if count == 4 else None)
        replay.advance('d', 15)
        reunion = replay.mark()
        expect(reunion, room=22, actor=int(count == 5), life=4, capacity=4, body=None)
        results.append(dict(destination_opponents=count, arrival=arrival, returned=returned, reunion=reunion))
    return results


def weapon_controls(replay):
    replay.advance('a', 12)
    drawn = replay.mark()
    expect(drawn, actor=1, sequence=55, life=4, capacity=4)
    if replay.word(KID + 26) != 1:
        raise AssertionError('The Shadow did not draw the sword')
    replay.advance('d', 40)
    rejoined = replay.mark()
    expect(rejoined, actor=0, sequence=231, life=4, capacity=4, body=None)
    if replay.word(KID + 26) != 0:
        raise AssertionError('The Prince is still armed after reunion')
    return dict(drawn=drawn, rejoined=rejoined, mode=replay.word(KID + 52))


def exit_after_flame_reunion(replay):
    # Cross the altar chasm, then start the next jump inside room 13.
    for keys, frames in (('r', 11), ('ru', 3), ('r', 14), ('', 12)):
        replay.advance(keys, frames)
    expect(replay.mark(), room=29, x=345, pose=15, life=4)
    for keys, frames in (('r', 23), ('rus', 3), ('rs', 12), ('s', 18)):
        replay.advance(keys, frames)
    across_gap = replay.mark()
    expect(across_gap, room=13, x=394, pose=15, life=4)

    # Pass the Birdheads on the way east and catch the ledge to the stairs.
    for keys, frames in (('r', 8), ('', 12), ('r', 20), ('ru', 3), ('r', 14), ('', 12)):
        replay.advance(keys, frames)
    expect(replay.mark(), room=2, x=70, pose=15, life=4)
    for keys, frames in (('r', 20), ('rus', 3), ('rs', 14), ('s', 4), ('us', 24), ('', 4)):
        replay.advance(keys, frames)
    finished = replay.mark()
    expect(finished, frame=520, room=32, actor=0, life=4, capacity=4, sequence=70)
    if replay.word(KID + 52) != 13 or replay.word(-0x4f92) != 14:
        raise AssertionError('The exit stairs did not request level 14 with the Flame')
    return dict(across_gap=across_gap, finished=finished, primary_views=replay.views, next_level=14)


def temple_weapon_controls(program, banks):
    result = {}
    for number in TEMPLE:
        replay = InputReplay.from_level(program, banks, number, 12, 12)
        turn(replay.sim, replay.level)
        result[number] = weapon_controls(replay)
    sim, level, _ = revive_at_altar(program, banks)
    replay = InputReplay(sim, level, frame=170)
    palettes = []

    def record_palette(cpu, _address, _size, _user):
        stack = cpu.reg_read(sim.registers[0])
        palettes.append((sim.word(stack + 4), sim.word(stack + 6)))

    sim.cpu.hook_add(UC_HOOK_CODE, record_palette, begin=0x3508a, end=0x3508a)
    expect(replay.mark(), actor=0, pose=15, life=12)
    transform(replay)
    expect(replay.mark(), actor=1, life=4, capacity=4)
    if replay.word(KID + 52) != 13 or (2001, 48) not in palettes:
        raise AssertionError((replay.mark(), palettes))
    with_flame = weapon_controls(replay)
    expect(with_flame, mode=13)
    result['13 with the Flame'] = dict(palettes=palettes, **with_flame,
                                      exit=exit_after_flame_reunion(replay))
    return result


def run(source):
    directory = source / 'resource_forks'
    executable = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead')}
    return dict(level10=complete_level10(executable, banks), potions=potion_cases(executable, banks),
                discarded_genie=discarded_genie(executable, banks), hazards=hazards(executable, banks),
                body_capacity=body_capacity(executable, banks),
                weapon_controls=temple_weapon_controls(executable, banks))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    args = parser.parse_args()
    print(json.dumps(run(args.source), indent=2))
