"""Replay held keys from Windows New Game with optional RGB and PCM capture."""

import argparse
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch


def player_state(scene, frame, mask):
    from pop2.render_opening import OPENING_FLOOR_Y
    from pop2.terrain import floor_y
    from tools.replay_temple_human import window_state

    state = window_state(scene, frame, mask)
    if scene._opening_active():
        state['y'] = OPENING_FLOOR_Y + scene.sequence_state.current_y
    state.update(level=scene.game.level.number, complete=scene.level_complete,
                 story=scene.attract_stage, story_position=getattr(scene.intro, 'position', None),
                 rng=getattr(scene.combat.rng, 'seed', None))
    state['opponents'] = [
        dict(room=guard.room + 1, row=guard.row, x=guard.state.target_x,
             y=floor_y(guard.row) + guard.state.current_y, pose=guard.state.action,
             facing=guard.state.facing, life=guard.life, actor=guard.state.actor_type)
        for guard in scene.combat.active_guards()
    ]
    if scene.harbor is not None:
        state['ship'] = scene.harbor.ship_frame
    return state


def read_tape(path, limit):
    """Read decimal masks and optional mask*count runs."""
    updates = []
    for token in path.read_text(encoding='ascii').split():
        bits, separator, count = token.partition('*')
        mask, repeats = int(bits), int(count) if separator else 1
        if not 0 <= mask <= 63 or repeats <= 0:
            raise ValueError(f'Invalid key mask or repeat count {token!r}')
        updates.extend([mask] * min(repeats, limit - len(updates)))
    if not updates:
        raise ValueError('The tape must contain at least one key mask')
    return updates


def record(destination, tape, *, capture=(), audio=False, seed=1, until=2):
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pop2-campaign-replay-') as user_data, patch.dict(
            os.environ, POP2_USER_DATA=user_data, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1'), \
            ExitStack() as stack:
        from pop2.enemy_profiles import QuickDrawRandom
        from tools.audit_temple_routes import Harness, press
        from tools.replay_audio import capture_replay_audio
        from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

        harness = stack.enter_context(closing(Harness(1, peaceful=False, draw=bool(capture))))
        scene = harness.scene
        scene.cave_ambience_enabled = False
        scene.advance_animation_now = lambda: None
        scene.present_viewport = lambda: None
        scene.combat.rng = QuickDrawRandom(seed)
        sound = stack.enter_context(capture_replay_audio(scene, destination)) if audio else None
        if sound is not None:
            sound.update(-1, 1)
        scene.new_game()
        start = player_state(scene, -1, 0)
        if any(first == 0 for first, _ in capture):
            scene.screenshot_viewport.save(destination / 'w-001.png')
        updates = []
        previous = 0
        for frame, mask in enumerate(tape):
            interval = scene.current_animation_interval_ms() / 1000
            if sound is not None:
                sound.update(frame, scene.game.level.number, interval=interval)
            for key in SAMPLE_EDGE_ORDER:
                if (previous & ~mask) & KEY_BITS[key]:
                    press(harness, key, False)
            for key in SAMPLE_EDGE_ORDER:
                if (mask & ~previous) & KEY_BITS[key]:
                    press(harness, key, True)
            harness.clock.now += interval - .101
            harness.tick()
            updates.append(player_state(scene, frame, mask))
            if any(first <= frame <= last for first, last in capture):
                scene.screenshot_viewport.save(destination / f'w{frame:04}.png')
            if scene.game.level.number >= until:
                if capture:
                    scene.screenshot_viewport.save(destination / f'entry-{until:02}.png')
                break
            previous = 0 if scene.level_complete or scene.intro is not None else mask
    (destination / 'tape.txt').write_text(''.join(f"{row['mask']}\n" for row in updates), encoding='ascii')
    report = dict(start=start, frames=updates)
    (destination / 'windows.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--tape', type=Path, required=True, help='decimal masks or mask*count runs')
    parser.add_argument('--capture', type=int, nargs=2, action='append', default=(), metavar=('FIRST', 'LAST'))
    parser.add_argument('--audio', action='store_true', help='capture paced SDL mixer audio')
    parser.add_argument('--seed', type=int, default=1, help='Windows gameplay RNG seed')
    parser.add_argument('--updates', type=int, default=16000, help='maximum number of updates')
    args = parser.parse_args()
    if not 0 < args.updates <= 16000 or not 0 < args.seed < 2**31 - 1:
        parser.error('use 1–16000 updates and a positive QuickDraw seed below 2147483647')
    if any(not 0 <= first <= last < args.updates for first, last in args.capture):
        parser.error('capture ranges must be ascending and inside the update limit')
    try:
        tape = read_tape(args.tape, args.updates)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = record(args.output, tape, capture=args.capture, audio=args.audio, seed=args.seed)
    last = report['frames'][-1]
    print(f"Level {last['level']}, room {last['room']}, pose {last['pose']}, "
          f"life {last['life']}/{last['capacity']} after {last['frame'] + 1} updates")


if __name__ == '__main__':
    main()
