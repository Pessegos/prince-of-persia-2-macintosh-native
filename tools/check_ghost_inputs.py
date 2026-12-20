"""Re-run the recorded level-one buttons in a hidden, independent game.

The visual viewer never calls this diagnostic. Button edges between samples,
pauses and external commands are not recoverable. A match is not proof of play.
"""

import argparse
from contextlib import closing
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pop2.campaign_timer import format_time
from pop2.ghost_files import game_build
from pop2.ghost_pose import BRANCH, Pose
from pop2.ghost_track import FRAME, Track
from pop2.paths import USER_DATA_DIR


def simulate(buttons, seed, *, start=None):
    """Replay the samples, never reading any expected positions or later seeds."""
    from pop2.enemy_profiles import QuickDrawRandom
    from tools import audit_temple_routes as audit
    from tools.replay_temple_human import KEY_BITS, SAMPLE_EDGE_ORDER

    with closing(audit.Harness(1, peaceful=False, draw=False)) as harness:
        scene = harness.scene
        scene.advance_animation_now = lambda: None
        scene.present_viewport = lambda: None
        scene.combat.rng = QuickDrawRandom(seed)
        scene.new_game()
        if start is not None:
            player = scene.combat.player
            player.life, player.max_life = start.life, start.capacity
            scene.game.runtime.footsteps.count = start.steps
        previous = 0
        scheduled = scene.current_animation_interval_ms() / 1000
        for mask in buttons:
            dt = scene.current_animation_interval_ms() / 1000
            for key in SAMPLE_EDGE_ORDER:
                if previous & ~mask & KEY_BITS[key]:
                    audit.press(harness, key, False)
            for key in SAMPLE_EDGE_ORDER:
                if mask & ~previous & KEY_BITS[key]:
                    audit.press(harness, key, True)
            harness.clock.now += dt - .101
            with patch.object(scene, 'scheduled_animation_interval', scheduled, create=True):
                harness.tick()
            scheduled = scene.current_animation_interval_ms() / 1000
            previous = mask
            if scene.level_complete or not scene.combat.player.alive:
                break
        return scene.recording, scene.level_complete


def check(track):
    if track.build is not None and (not track.build or track.build != game_build()):
        raise ValueError('Different game build. The visual replay is independent.')
    part = track.levels.get(1)
    if not part or part.entrance.assists or not 1 <= part.entrance.life <= part.entrance.capacity <= 12:
        raise ValueError('Needs an unassisted level-one start.')
    if not 0 < part.entrance.seed < 2147483647:
        raise ValueError('Missing initial game seed.')
    buttons = bytearray(part.opening)
    for fields in FRAME.iter_unpack(part.data):
        picture = Pose(*fields)
        if picture.flags & BRANCH:
            raise ValueError('Retries and loads are supported only in visual playback.')
        buttons.append(picture.inputs)
    expected = Track()
    expected.levels[1] = part
    observed, completed = simulate(buttons, part.entrance.seed, start=part.entrance)
    difference = expected.first_difference(observed)
    if difference is not None:
        return difference[1]
    return None if completed else part.ticks


def example():
    from tools.replay_early_campaign import read_tape

    path = Path(__file__).resolve().parents[1] / 'docs/research/early-campaign-tapes/level1-windows.rle'
    recorded, completed = simulate(read_tape(path, 50000), 1)
    if not completed or recorded.ticks != 4227:
        raise ValueError('The level-one fixture did not reach the ship on time.')
    return recorded


def load_recording(ident, hall):
    from pop2.game_session import GameResources
    from pop2.ghost_files import read_finish
    from pop2.hall_history import read_history
    from pop2.hall_of_fame import history_path

    row = next((f for f in read_history(history_path(hall)) if f.victory.id == ident), None)
    track = read_finish(row, GameResources.load(), hall) if row else None
    if not track:
        raise ValueError('Recording missing or incompatible.')
    return track


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--finish', help='Victory ID. Defaults to the included rooftop input tape.')
    args = parser.parse_args()
    # The player's Hall (POP2_USER_DATA, a portable folder or Saved Games), read before the scratch one.
    folder = USER_DATA_DIR or Path.home() / 'Saved Games' / 'PoP2 Macintosh Native'
    with TemporaryDirectory(prefix='pop2-check-ghost-') as scratch, patch.dict(
            os.environ, POP2_USER_DATA=scratch, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1',
            SDL_AUDIODRIVER='dummy'):
        try:
            track = load_recording(args.finish, folder / 'hall_of_fame.json') if args.finish else example()
            difference = check(track)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        if difference is not None:
            print(f'Level 1 first differs at tick {difference} ({format_time(difference)}).')
            return 1
        level = track.levels[1]
        print(f'Level 1 matched {len(level.ends)} samples and {level.ticks} ticks ({format_time(level.ticks)}).')
        print('Local diagnostic only. This does not verify a record.')
        return 0


if __name__ == '__main__':
    raise SystemExit(main())
