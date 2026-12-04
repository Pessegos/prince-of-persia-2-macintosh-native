"""Replay the level-13 altar in a hidden Windows scene and compare its RGB capture."""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageChops

from pop2.coordinates import native_x, scene_x
from pop2.enemy_profiles import QuickDrawRandom
from pop2.terrain import floor_y
from tools.audit_temple_routes import Harness
from tools.replay_final_palace_visual import MAC_VIEW

# The native and Windows Shadow reach SEQS 232 pose 154 at these updates.
# The Windows fixture stages the aftermath of the fight seen in the guest.
NATIVE_OFFSET = 128
PLAYFIELD = (0, 0, 512, 365)
FIRST, LAST = 197, 217


def actor(state, row):
    return dict(x=native_x(state.target_x), y=floor_y(row) + state.current_y, row=row,
                facing='right' if state.facing else 'left', pose=state.action,
                sequence=state.sequence_id, selected=state.selected_sequence_id,
                cursor=state.cursor, mode=state.sequence_mode, actor=state.actor_type)


def replay(output=None, *, observe=None):
    """Use empty held keys from the staged death through the real altar merge."""
    with TemporaryDirectory(prefix='pop2-flame-altar-') as user_data, patch.dict('os.environ', POP2_USER_DATA=user_data):
        harness = Harness(13, peaceful=False, draw=True)
        try:
            return replay_scene(harness, output, observe)
        finally:
            harness.close()


def replay_scene(harness, output, observe):
    scene = harness.scene
    scene.present_viewport = lambda: None
    # SEQS 213 moves one pixel left, leaving the corpse at native X 560.
    scene.jump_to_room(3, row=1, x=scene_x(561), facing=0, redraw=False)
    scene.combat.player.life, scene.combat.player.max_life = 0, 12
    scene.terrain_motion.dead = True
    scene.sequence_state.select(213)
    scene.death.begin(10)
    guard = scene.combat.active_guards()[0]
    guard.state.target_x = guard.state.current_x = scene_x(597)
    scene.combat.rng = QuickDrawRandom(1)
    scene.combat.world_frame = NATIVE_OFFSET
    caverns = scene.game.caverns
    caverns.flame = 8
    trace = []
    scene.render()
    for frame in range(-1, 175):
        if frame >= 0:
            harness.tick()
        shadow = caverns.shadow
        kid = actor(scene.sequence_state, scene.terrain_motion.row)
        kid.update(life=scene.combat.player.life, capacity=scene.combat.player.max_life)
        sample = dict(frame=frame, room=scene.room_id + 1, keys=[], prince=kid, altar=caverns.altar,
                      flame=caverns.flame, display=scene.combat.world_frame, rng=scene.combat.rng.seed,
                      prompt=scene.death.prompt_visible,
                      shadow=None if shadow is None else actor(shadow.state, shadow.motion.row),
                      opponents=[{**actor(guard.state, guard.row), 'life': guard.life}
                                 for guard in scene.combat.visible_guards()])
        trace.append(sample)
        if observe is not None:
            observe(frame, scene.screenshot_viewport)
        if output is not None:
            scene.screenshot_viewport.save(output / f'w{frame:04}.png')
    return trace


def compare(mac, windows, output):
    """Record both complete pictures and exact differences for the altar segment."""
    native = {int(line.split()[1]): line for line in (mac / 'palace-trace.txt').read_text().splitlines()
              if line.startswith('frame ')}
    port = {sample['frame']: sample for sample in json.loads((windows / 'trace.json').read_text())}
    samples = []
    for frame in range(FIRST, LAST + 1):
        win_frame = frame - NATIVE_OFFSET
        original = Image.open(mac / f'm{frame:04}.ppm').convert('RGB').crop(MAC_VIEW)
        rendered = Image.open(windows / f'w{win_frame:04}.png').convert('RGB')
        diff = ImageChops.difference(original, rendered)
        altar_diff = diff.crop(PLAYFIELD)
        samples.append(dict(frame=frame, native=native[frame], windows=port[win_frame], bounds=diff.getbbox(),
                            playfield_pixels=sum(pixel != (0, 0, 0) for pixel in altar_diff.getdata())))
        for name, image in (('mac', original), ('windows', rendered), ('rgb-diff', diff)):
            image.save(output / f'{frame:04}-{name}.png')
    (output / 'trace.json').write_text(json.dumps(samples, indent=2), encoding='utf-8')
    return samples


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('tape').add_argument('output', type=Path)
    commands.add_parser('windows').add_argument('output', type=Path)
    comparison = commands.add_parser('compare')
    comparison.add_argument('mac', type=Path)
    comparison.add_argument('windows', type=Path)
    comparison.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'tape':
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text('1\n' * 6 + '0\n' * 319, encoding='ascii')
        return
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == 'windows':
        (args.output / 'trace.json').write_text(json.dumps(replay(args.output), indent=2), encoding='utf-8')
    else:
        samples = compare(args.mac, args.windows, args.output)
        exact = sum(sample['playfield_pixels'] == 0 for sample in samples)
        print(f'{exact}/{len(samples)} exact in the full playfield')


if __name__ == '__main__':
    main()
