"""Replay held keys from Windows New Game with optional RGB and PCM capture."""

import argparse
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
from random import Random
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
    if scene.game.desert is not None:
        desert = scene.game.desert
        state['desert'] = dict(symbol=desert.symbol, marked=desert.marked_stone,
                               phases=[stone.phase for stone in desert.stones],
                               contact=desert.last_column, gate=desert.gate, failed=desert.failed)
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


def record(destination, tapes, *, capture=(), audio=False, seed=1, desert_seed=None):
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pop2-campaign-replay-') as user_data, patch.dict(
            os.environ, POP2_USER_DATA=user_data, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1'), \
            ExitStack() as stack:
        from pop2.enemy_profiles import QuickDrawRandom
        from tools.audit_temple_routes import Harness, press
        from tools.replay_audio import capture_replay_audio
        from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

        if desert_seed is not None:
            stack.enter_context(patch('pop2.desert_state.random', Random(desert_seed)))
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
        for level, tape in enumerate(tapes, start=1):
            previous = 0
            for frame_in_level, mask in enumerate(tape):
                frame = len(updates)
                interval = scene.current_animation_interval_ms() / 1000
                if sound is not None:
                    sound.update(frame, level, interval=interval)
                for key in SAMPLE_EDGE_ORDER:
                    if (previous & ~mask) & KEY_BITS[key]:
                        press(harness, key, False)
                for key in SAMPLE_EDGE_ORDER:
                    if (mask & ~previous) & KEY_BITS[key]:
                        press(harness, key, True)
                harness.clock.now += interval - .101
                harness.tick()
                state = player_state(scene, frame, mask)
                state['level_update'] = frame_in_level
                updates.append(state)
                if any(first <= frame <= last for first, last in capture):
                    scene.screenshot_viewport.save(destination / f'w{frame:04}.png')
                if scene.game.level.number != level:
                    if capture:
                        scene.screenshot_viewport.save(destination / f"entry-{state['level']:02}.png")
                    break
                previous = 0 if scene.level_complete or scene.intro is not None else mask
            if scene.game.level.number != level + 1:
                break
    (destination / 'tape.txt').write_text(''.join(f"{row['mask']}\n" for row in updates), encoding='ascii')
    report = dict(start=start, frames=updates)
    (destination / 'windows.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--tape', type=Path, action='append', required=True,
                        help='decimal masks or mask*count runs, one tape per level from New Game')
    parser.add_argument('--capture', type=int, nargs=2, action='append', metavar=('FIRST', 'LAST'))
    parser.add_argument('--audio', action='store_true', help='capture paced SDL mixer audio')
    parser.add_argument('--seed', type=int, default=1, help='Windows gameplay RNG seed')
    parser.add_argument('--desert-seed', type=int, help='seed the independent desert puzzle generator')
    parser.add_argument('--updates', type=int, default=16000, help='maximum updates per level')
    args = parser.parse_args()
    capture = args.capture or ()
    if not 0 < args.updates <= 16000 or not 0 < args.seed < 2**31 - 1:
        parser.error('use 1–16000 updates and a positive QuickDraw seed below 2147483647')
    if any(not 0 <= first <= last < args.updates * len(args.tape) for first, last in capture):
        parser.error('capture ranges must be ascending and inside the combined update limit')
    try:
        tapes = [read_tape(path, args.updates) for path in args.tape]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = record(args.output, tapes, capture=capture, audio=args.audio, seed=args.seed,
                    desert_seed=args.desert_seed)
    last = report['frames'][-1]
    print(f"Level {last['level']}, room {last['room']}, pose {last['pose']}, "
          f"life {last['life']}/{last['capacity']} after {last['frame'] + 1} updates")


if __name__ == '__main__':
    main()
