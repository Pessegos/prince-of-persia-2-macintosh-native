"""Replay held keys from Windows New Game with optional RGB and PCM capture."""

import argparse
from contextlib import ExitStack, closing
from itertools import chain, repeat
import json
import os
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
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
                 rng=getattr(scene.combat.rng, 'seed', None), death_method=scene.death.method,
                 sword_type=scene.game.sword_type, sword_drawn=scene.sword_drawn,
                 footstep_count=scene.sequence_runtime.footsteps.count)
    opponents = scene.combat.active_guards()
    if scene.combat.ruins is not None:
        opponents.extend(scene.combat.ruins.living(scene.combat.player.room))
    state['opponents'] = [
        dict(room=actor.room + 1, row=actor.row, x=actor.state.target_x,
             y=floor_y(actor.row) + actor.state.current_y, pose=actor.state.action,
             facing=actor.state.facing, life=actor.life, actor=actor.state.actor_type)
        for actor in opponents
    ]
    if scene.harbor is not None:
        state['ship'] = scene.harbor.ship_frame
    if scene.game.desert is not None:
        desert = scene.game.desert
        state['desert'] = dict(symbol=desert.symbol, marked=desert.marked_stone,
                               phases=[stone.phase for stone in desert.stones],
                               contact=desert.last_column, gate=desert.gate, failed=desert.failed,
                               palette_phase=desert.palette_phase, palette_tick=desert.palette_tick)
    if scene.game.caverns is not None:
        cave = scene.game.caverns
        state['darts'] = len(cave.plates.darts.projectiles)
        if cave.entry_frames:
            state['entry_door'] = dict(room=cave.entry_room + 1, cell=cave.entry_cell,
                                       phase=cave.entry_frames[cave.entry_frame][0])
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


def record(destination, tapes, *, capture=(), audio=False, seed=1, desert_seed=None,
           answer_manual=False, retry=None, save_restore=None, start_level=1, horse_leap=False,
           level_seeds=None, clock_after_keys=False, clock_levels=(), scheduled_guards=False,
           initial_footsteps=0):
    if horse_leap:
        start_level = 9
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pop2-campaign-replay-') as user_data, patch.dict(
            os.environ, POP2_USER_DATA=user_data, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1'), \
            ExitStack() as stack:
        from pop2.enemy_profiles import QuickDrawRandom
        from tools.audit_temple_routes import Harness, press
        from tools.replay_audio import capture_replay_audio
        from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

        checkpoint_save = Path(user_data) / 'trial.json'
        side_trials = []
        if desert_seed is not None:
            stack.enter_context(patch('pop2.desert_state.random', Random(desert_seed)))
        harness = stack.enter_context(closing(Harness(start_level, peaceful=False, draw=bool(capture))))
        scene = harness.scene
        scene.cave_ambience_enabled = False
        scene.copy_protection_enabled = answer_manual
        scene.advance_animation_now = lambda: None
        scene.present_viewport = lambda: None
        scene.combat.rng = QuickDrawRandom(seed)
        # Harness constructed a provisional scene before the recorded initialization.
        scene.sequence_runtime.footsteps.count = initial_footsteps
        sound = stack.enter_context(capture_replay_audio(scene, destination)) if audio else None
        if sound is not None:
            sound.update(-1, start_level)
        if start_level == 1:
            scene.new_game()
        else:
            scene.load_level(start_level)
            scene.combat.rng = QuickDrawRandom(seed)
        if horse_leap:
            scene.jump_to_room(7, 0, 183, 0)
        level_seeds = level_seeds or {}
        if start_level in level_seeds:
            scene.combat.rng = QuickDrawRandom(level_seeds[start_level])
        start = player_state(scene, -1, 0)
        if any(first == 0 for first, _ in capture):
            scene.screenshot_viewport.save(destination / 'w-001.png')
        updates = []
        manual = []
        scheduled_interval = scene.current_animation_interval_ms() / 1000
        for level, tape in enumerate(tapes, start=start_level):
            previous = 0
            pace_after_keys = clock_after_keys or level in clock_levels
            # The gameplay tape ends at the doorway. Leave time for the
            # manual dialog's fade in, click and fade out.
            samples = chain(tape, repeat(0, 120)) if level == 2 and answer_manual else tape
            for frame_in_level, mask in enumerate(samples):
                frame = len(updates)
                interval = scene.current_animation_interval_ms() / 1000
                if sound is not None and not pace_after_keys:
                    sound.update(frame, level, interval=interval)
                for key in SAMPLE_EDGE_ORDER:
                    if (previous & ~mask) & KEY_BITS[key]:
                        press(harness, key, False)
                for key in SAMPLE_EDGE_ORDER:
                    if (mask & ~previous) & KEY_BITS[key]:
                        press(harness, key, True)
                if pace_after_keys:
                    interval = scene.current_animation_interval_ms() / 1000
                    if sound is not None:
                        sound.update(frame, level, interval=interval)
                harness.clock.now += interval - .101
                if scheduled_guards:
                    with patch.object(scene, 'scheduled_animation_interval', scheduled_interval, create=True):
                        harness.tick()
                    scheduled_interval = scene.current_animation_interval_ms() / 1000
                else:
                    harness.tick()
                next_level = scene.game.level.number
                if next_level != level and next_level in level_seeds:
                    scene.combat.rng = QuickDrawRandom(level_seeds[next_level])
                state = player_state(scene, frame, mask)
                state['level_update'] = frame_in_level
                updates.append(state)
                point = level, frame_in_level
                reset = False
                if point == retry:
                    if scene.combat.player.alive:
                        raise RuntimeError(f'Retry trial reached {point} with a live Prince')
                    space = SimpleNamespace(keysym='space', state=0)
                    scene.dev_key_press(space)
                    scene.dev_key_release(space)
                    if not scene.combat.player.alive:
                        raise RuntimeError(f'Space did not restart the game at {point}')
                    side_trials.append(dict(action='retry', state=player_state(scene, frame, 0)))
                    reset = True
                if save_restore is not None:
                    saved_level, save_at, restore_at = save_restore
                    if point == (saved_level, save_at):
                        scene.save_game_to(checkpoint_save)
                        side_trials.append(dict(action='save', state=state))
                    if point == (saved_level, restore_at):
                        scene.load_game_from(checkpoint_save)
                        side_trials.append(dict(action='load', state=player_state(scene, frame, 0)))
                        reset = True
                if any(first <= frame <= last for first, last in capture):
                    scene.screenshot_viewport.save(destination / f'w{frame:04}.png')
                challenge = scene.copy_challenge
                if answer_manual and challenge is not None and challenge.input_ready and not challenge.accepted:
                    page, symbol = challenge.answers[challenge.challenge]
                    left, top, right, bottom = challenge.rectangle(symbol)
                    center = ((left + right) // 2, (top + bottom) // 2)
                    click = SimpleNamespace(num=1, x=center[0], y=center[1])
                    with patch.object(scene, 'dev_pointer', return_value=center):
                        scene.dev_click(click)
                        scene.dev_release(click)
                    manual.append(dict(frame=frame, page=page, symbol=symbol, accepted=challenge.accepted))
                if scene.game.level.number != level:
                    if capture:
                        scene.screenshot_viewport.save(destination / f"entry-{state['level']:02}.png")
                    break
                previous = 0 if reset or scene.level_complete or scene.intro is not None else mask
            if scene.game.level.number != level + 1:
                break
    (destination / 'tape.txt').write_text(''.join(f"{row['mask']}\n" for row in updates), encoding='ascii')
    report = dict(start=start, frames=updates, manual=manual, side_trials=side_trials)
    (destination / 'windows.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    parser.add_argument('--tape', type=Path, action='append', required=True,
                        help='decimal masks or mask*count runs, one tape per level from New Game')
    parser.add_argument('--stage-level', type=int, choices=range(3, 10), default=1,
                        help='start a bounded probe at this level initializer')
    parser.add_argument('--horse-leap', action='store_true',
                        help='stage the short level-9 leap and capture the passage into level 10')
    parser.add_argument('--capture', type=int, nargs=2, action='append', metavar=('FIRST', 'LAST'))
    parser.add_argument('--audio', action='store_true', help='capture paced SDL mixer audio')
    parser.add_argument('--seed', type=int, default=1, help='Windows gameplay RNG seed')
    parser.add_argument('--initial-footsteps', type=int, default=0,
                        help='application step counter before the recorded level initialization')
    parser.add_argument('--level-seed', type=int, nargs=2, action='append', metavar=('LEVEL', 'SEED'),
                        help='restore a captured gameplay RNG at a level entrance')
    parser.add_argument('--clock-after-keys', type=int, nargs='?', const=0, action='append', metavar='LEVEL',
                        help='pace ticks after key changes for LEVEL, or for all tapes without LEVEL')
    parser.add_argument('--scheduled-guards', action='store_true',
                        help='give opponents the interval carried by the preceding scheduled callback')
    parser.add_argument('--desert-seed', type=int, help='seed the independent desert puzzle generator')
    parser.add_argument('--answer-manual', action='store_true', help='enable and answer the level-2 manual challenge')
    parser.add_argument('--retry', type=int, nargs=2, metavar=('LEVEL', 'UPDATE'),
                        help='press Space after this zero-based update for a death trial')
    parser.add_argument('--save-restore', type=int, nargs=3, metavar=('LEVEL', 'SAVE', 'RESTORE'),
                        help='save and load after these zero-based updates in the same level')
    parser.add_argument('--updates', type=int, default=16000, help='maximum updates per level')
    args = parser.parse_args()
    capture = args.capture or ()
    start_level = 9 if args.horse_leap else args.stage_level
    supplied_levels = range(start_level, start_level + len(args.tape))
    if not 0 < args.updates <= 16000 or not 0 < args.seed < 2**31 - 1:
        parser.error('use 1–16000 updates and a positive QuickDraw seed below 2147483647')
    if not 0 <= args.initial_footsteps <= 0xFFFF:
        parser.error('use an initial footstep count between 0 and 65535')
    level_seeds = dict(args.level_seed or ())
    if len(level_seeds) != len(args.level_seed or ()) or any(
        level not in supplied_levels or not 0 < seed < 2**31 - 1
        for level, seed in level_seeds.items()
    ):
        parser.error('each level seed needs a different supplied level and a valid QuickDraw seed')
    clock_levels = args.clock_after_keys or ()
    if any(level and level not in supplied_levels for level in clock_levels):
        parser.error('each clock selection needs a supplied level')
    if any(not 0 <= first <= last < args.updates * len(args.tape) for first, last in capture):
        parser.error('capture ranges must be ascending and inside the combined update limit')
    if args.retry is not None and not (args.retry[0] in supplied_levels and 0 <= args.retry[1] < args.updates):
        parser.error('retry needs a supplied level and an update within that tape')
    if args.save_restore is not None and not (args.save_restore[0] in supplied_levels
            and 0 <= args.save_restore[1] < args.save_restore[2] < args.updates):
        parser.error('save and restore need a supplied level and ascending updates within that tape')
    try:
        tapes = [read_tape(path, args.updates) for path in args.tape]
    except (OSError, ValueError) as error:
        parser.error(str(error))
    report = record(args.output, tapes, capture=capture, audio=args.audio, seed=args.seed,
                    desert_seed=args.desert_seed, answer_manual=args.answer_manual,
                    retry=tuple(args.retry) if args.retry is not None else None,
                    save_restore=args.save_restore, start_level=start_level, horse_leap=args.horse_leap,
                    level_seeds=level_seeds, clock_after_keys=0 in clock_levels, clock_levels=clock_levels,
                    scheduled_guards=args.scheduled_guards, initial_footsteps=args.initial_footsteps)
    last = report['frames'][-1]
    print(f"Level {last['level']}, room {last['room']}, pose {last['pose']}, "
          f"life {last['life']}/{last['capacity']} after {last['frame'] + 1} updates")


if __name__ == '__main__':
    main()
