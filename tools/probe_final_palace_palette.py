"""Compare the original and Windows palace palettes during the Shadow turns."""

import argparse
import json
from pathlib import Path

from pop2.environments import environment_for
from pop2.mac_resources import parse_resource_fork
from tools.audit_temple_routes import Harness
from tools.probe_crossing_frame import KID
from tools.probe_final_palace_turns import FRAMES, NativePalace, native_setup, port_setup


PALETTE_CALL = 0x3508a
SHADOW_BASE = 48
HUMAN_PALETTE = 25006


class NativePalette(NativePalace):
    @classmethod
    def hook_ranges(cls, resources):
        return super().hook_ranges(resources) + [(PALETTE_CALL, PALETTE_CALL)]

    def hook(self, cpu, address, size, user):
        if address == PALETTE_CALL:
            stack = cpu.reg_read(self.registers[0])
            self.combat_calls.append(dict(routine='PoPSetPalette', caller=hex(self.long(stack)),
                                          table=self.word(stack + 4), start=self.word(stack + 6)))
        super().hook(cpu, address, size, user)


def compare(program, banks, life, mode, output):
    port = Harness(14, peaceful=False, draw=True)
    scene = port.scene
    draw = scene.render
    try:
        port_setup(port, 8, life)
        sim, _, _ = native_setup(program, banks, 8, life, scene.sequence_state, simulation=NativePalette)
        # The comparison starts on the upper landing with matching campaign state.
        # The window/roof approach can clear mode 13 when releasing an edge.
        sim.put(KID, 26, mode)
        scene.sequence_state.sequence_mode = mode
        environment = environment_for(scene)
        direction = 1 if scene.sequence_state.facing else -1
        palette = None
        trace = []
        for frame in range(FRAMES):
            horizontal = direction * (-1, 1)[((frame + 3) // 6) % 2] if 2 <= frame <= 44 else 0
            scene.held_directions[:] = [horizontal] if horizontal else []
            sim.tick(frame, (), horizontal=horizontal)
            port.tick()
            changes = [event for event in sim.combat_calls
                       if event['routine'] == 'PoPSetPalette' and event['start'] == SHADOW_BASE]
            if changes:
                palette = changes[-1]['table']
            native = dict(
                room=sim.word(sim.A5 + KID + 22), pose=sim.word(sim.A5 + KID + 10),
                actor=sim.word(sim.A5 + KID + 8), life=sim.word(sim.A5 + KID + 30),
                capacity=sim.word(sim.A5 + KID + 32), mode=sim.word(sim.A5 + KID + 52),
                palette=palette if sim.word(sim.A5 + KID + 54) == SHADOW_BASE else HUMAN_PALETTE)
            player, state = scene.combat.player, scene.sequence_state
            windows = dict(room=scene.room_id + 1, pose=state.action, actor=state.actor_type,
                           life=player.life, capacity=player.max_life,
                           mode=state.sequence_mode, palette=environment.player_palette() or HUMAN_PALETTE)
            trace.append(dict(frame=frame, native=native, windows=windows,
                              native_palette_calls=changes, windows_flame=environment.player_flame()))
            if frame in (0, 22, 44, 55, 70):
                draw()
                scene.screenshot_viewport.save(output / f'windows-{life}-mode-{mode}-frame-{frame}.png')

        original = parse_resource_fork(banks['Kid'])
        tables = {number: original['CTBL'][number]['data'] for number in (2000, 2001, 4077, HUMAN_PALETTE)}
        if any(data != scene.kid['CTBL'][number]['data'] for number, data in tables.items()):
            raise ValueError('Imported Kid palettes differ from the preserved Macintosh tables')
        return trace
    finally:
        port.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('--output', type=Path, required=True, help='Directory for the screenshots and trace')
    args = parser.parse_args()
    program = (args.source / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (args.source / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Guard', 'Final')}
    banks.update(Skeleton=banks['Guard'], Caverns=banks['Final'])
    args.output.mkdir(parents=True, exist_ok=True)
    traces = {f'{life}-mode-{mode}': compare(program, banks, life, mode, args.output)
              for life, mode in ((12, 13), (10, 13), (10, 0))}
    report = json.dumps(traces, indent=2) + '\n'
    (args.output / 'palette-trace.json').write_text(report, encoding='utf-8')
    differences = {name: [tick['frame'] for tick in trace if tick['native'] != tick['windows']]
                   for name, trace in traces.items()}
    print(json.dumps(differences, indent=2))
    if any(differences.values()):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
