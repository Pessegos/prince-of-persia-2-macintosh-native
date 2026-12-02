"""Trace the original palace impact through CutChar and its draw dispatch.

The last copy transfers through the usual native setup. The approaching
fire and Jaffar's position are supplied to isolate the hit frame. The
opponent is in the view's active bank, with X rebased on a side shot.
Executes FrameAdv 2:6224 and its paired draw dispatch 2:674c. The full
redraw, incremental rendering routines and audio device entry points of
2:674c are supplied endpoints. This checks which room is sent to drawing.
"""

import argparse
import json
from pathlib import Path
import struct
from types import SimpleNamespace

from tools.probe_crossing_frame import KID, SLOTS
from tools.probe_final_palace_turns import NativePalace, native_setup
from tools.probe_final_room3_duel import actor_native


TRACE = {
    0x925d6: 'impact_return', 0x9052a: 'burn_cut', 0x25344: 'prep_cut',
    0x2606e: 'full_redraw', 0x3072e: 'incremental_draw',
}


class NativeBurnView(NativePalace):
    DEVICE_CALLS = NativePalace.DEVICE_CALLS | {
        (2, 0x606e), (3, 0x072e), (3, 0x324e), (3, 0x3330), (3, 0x44f0),
        (5, 0x5122), (5, 0x4f92),
    }

    def __init__(self, program, banks):
        self.burn_events = []
        super().__init__(program, banks)

    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [(address, address) for address in TRACE
                                                if divmod(address, 0x10000) not in cls.DEVICE_CALLS]

    def hook(self, cpu, address, size, user):
        if address in TRACE:
            self.burn_events.append(dict(
                stage=TRACE[address], view=self.word(self.A5 - 0x4fc2),
                request=self.word(self.A5 - 0x4fc4)))
        super().hook(cpu, address, size, user)


def run_case(program, banks, source, target, x, row, *, miss=False):
    player_x, facing = (239, 0) if source == 7 else (367, 1)
    checkpoint = SimpleNamespace(current_x=player_x, facing=facing, source_sequence_id=2)
    sim, _, _ = native_setup(program, banks, source, 2, checkpoint, simulation=NativeBurnView)
    sim.put(KID, 4, 1)  # The Shadow has already thrown the supplied fire.
    speed = -15 if source > target else 15
    jaffar_x = x + 207 + 510 * (target - source)
    for field, value in ((1, 0 if speed < 0 else -1), (2, jaffar_x),
                         (3, 106 + 120 * row), (7, row)):
        sim.put(SLOTS, field, value)
    fire = sim.allocate(bytes(16 * 30))
    sim.write_long(-0x4496, fire)
    sim.write_word(-0x4490, 1)
    # ReadKeyboard's supplied raw axes leave its normal clear to the fixture.
    sim.write_word(-0x4fc4, 0)
    sim.write_word(-0x5246, 0)
    sim.burn_events.clear()
    fire_x = x - speed - (39 if speed > 0 else -39)
    fire_row = (row + 1) % 3 if miss else row
    sim.cpu.mem_write(fire, struct.pack('>8h', fire_x, 51 + 120 * fire_row,
                                       target, 0, speed, 12, fire_row, 1))
    sim.tick(0, ())
    jaffar = actor_native(sim, SLOTS)
    kid = actor_native(sim, KID)
    sim.call(2, 0x674c)
    if sim.failure:
        raise RuntimeError(sim.failure)
    frame = next(event for event in sim.burn_events
                 if event['stage'] in ('full_redraw', 'incremental_draw'))
    view = source if miss else target
    changed = view != source
    expected_x = player_x + 510 * (source - view)
    if (frame['stage'], frame['view'], kid['x']) != (
            'full_redraw' if changed else 'incremental_draw', view, expected_x):
        raise AssertionError((source, target, miss, kid, sim.burn_events))
    if not miss and (jaffar['pose'], jaffar['selected'], jaffar['hp']) != (51 if changed else 50, 230, 0):
        raise AssertionError((source, target, jaffar))
    if miss and jaffar['hp'] != 3:
        raise AssertionError((source, target, jaffar))
    return dict(player=kid, jaffar=jaffar, events=sim.burn_events)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    program = (args.source / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (args.source / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks.update(Skeleton=banks['Guard'], Caverns=banks['Final'])
    cases = {(8, 7): (376, 2), (7, 8): (66, 0), (7, 7): (350, 0), (8, 8): (350, 0)}
    result = {f'{source}->{target}': run_case(program, banks, source, target, *params)
              for (source, target), params in cases.items()}
    result['miss'] = run_case(program, banks, 8, 7, *cases[8, 7], miss=True)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
