"""Compare contact from an already awake level-12 sword in both actor types."""

import argparse
import json
from pathlib import Path

from tools.probe_crossing_frame import KID, SLOTS, place_kid
from tools.probe_temple_player_shadow import expect
from tools.probe_temple_shadow_continuous import InputReplay
from tools.probe_temple_shadow_followup import install_fixture_opponent_bank


def native_sample(replay):
    kid = replay.mark()
    return dict(room=kid['room'], row=kid['row'], x=kid['x'],
                kid_type=kid['actor'], kid_pose=kid['pose'], kid_life=kid['life'],
                sword_type=replay.word(SLOTS + 8), sword_pose=replay.word(SLOTS + 10),
                sword_life=replay.word(SLOTS + 30), sword_armed=bool(replay.word(SLOTS + 26)))


def native_trial(program, banks, kind):
    replay = InputReplay.from_level(program, banks, 12, 12, 12)
    install_fixture_opponent_bank(replay.sim, 'FlameSword', banks['FlameSword'])
    place_kid(replay.sim, 7, 0, 492, 0)
    replay.advance(count=25)
    before = native_sample(replay)
    expect(before, room=7, row=0, x=285, kid_type=0, kid_pose=15, kid_life=12,
           sword_type=10, sword_pose=223, sword_life=6, sword_armed=True)
    replay.sim.put(KID, 4, kind)
    replay.advance()
    contact = native_sample(replay)
    expect(contact, sword_pose=224, sword_life=6, kid_type=kind,
           kid_pose=15 if kind else 172, kid_life=12 if kind else 11)
    replay.advance(count=11)
    later = native_sample(replay)
    if kind:
        expect(later, sword_pose=171, sword_life=6, sword_armed=False, kid_life=12)
    return dict(before=before, contact=contact, eleven_updates_later=later)


def windows_trial(kind):
    from tools.audit_temple_routes import Harness, settle

    harness = Harness(12, draw=False, peaceful=False)
    try:
        harness.number = 12
        settle(harness, 300)
        scene = harness.scene
        scene.jump_to_room(6, 0, 285, 1, redraw=False)
        scene.combat.player.life = scene.combat.player.max_life = 12
        sword, = scene.combat.guards

        def sample():
            kid = harness.player()
            return dict(room=kid['room'] + 1, row=kid['row'], x=kid['x'],
                        kid_type=scene.sequence_state.actor_type, kid_pose=kid['action'],
                        kid_life=kid['life'], sword_type=sword.state.actor_type,
                        sword_pose=sword.state.action, sword_life=sword.life,
                        sword_armed=sword.sword_drawn)

        for _ in range(90):
            if sword.state.action == 223:
                break
            harness.tick()
        before = sample()
        expect(before, room=7, row=0, x=285, kid_type=0, kid_pose=15, kid_life=12,
               sword_type=10, sword_pose=223, sword_life=6, sword_armed=True)
        scene.sequence_state.actor_type = kind
        harness.tick()
        contact = sample()
        expect(contact, sword_pose=224, sword_life=6, kid_type=kind)
        expect(contact, kid_pose=15 if kind else 172, kid_life=12 if kind else 11)
        harness.tick(11)
        return dict(before=before, contact=contact, eleven_updates_later=sample())
    finally:
        harness.close()


def run(source, compare_windows):
    directory = source / 'resource_forks'
    program = (directory / 'Prince of Persia 2.bin').read_bytes()
    banks = {name: (directory / f'{name}.rsrc.bin').read_bytes()
             for name in ('Prince', 'Kid', 'Temple', 'Birdhead', 'FlameSword')}
    forms = ('human', 'shadow')
    report = dict(native={form: native_trial(program, banks, kind)
                          for kind, form in enumerate(forms)})
    if compare_windows:
        report['windows'] = {form: windows_trial(kind) for kind, form in enumerate(forms)}
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=Path('../PoP2-Mac-Code-Recovery'))
    parser.add_argument('--compare-windows', action='store_true')
    args = parser.parse_args()
    print(json.dumps(run(args.source, args.compare_windows), indent=2))
