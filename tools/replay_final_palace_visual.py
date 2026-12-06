"""Replay the level-14 palace tape or compare its final 512-by-384 images.

Windows starts with the real room-6 transfer and then uses ordinary key
handlers. The native input is the same held-key tape, sampled by ReadKeyboard
in System 7. See docs/research/final-level-preparation.md for the guest setup.
"""

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageChops

from pop2.enemy_profiles import QuickDrawRandom
from tools.audit_temple_routes import Harness, press
from tools.probe_final_palace_turns import port_setup
from tools.probe_final_room3_duel import actor_port

KEYS = ('L', 'R', 'up', 'down', 'shift', 'ctrl')
RUNS = ((0, 2), (1, 2), (2, 6), (1, 6), (2, 6), (1, 6), (2, 6), (1, 6),
        (2, 6), (0, 50), (2, 6), (0, 18), (1, 21), (0, 21), (32, 3), (0, 32))
TAPE = tuple(mask for mask, count in RUNS for _ in range(count))
# Horizontal and vertical margins of the Mac II 640x400 framebuffer.
MAC_VIEW = (64, 8, 576, 392)


def keys(mask):
    return [key for bit, key in enumerate(KEYS) if mask & (1 << bit)]


def replay(output=None, *, observe=None):
    with TemporaryDirectory(prefix='pop2-palace-') as user_data, patch.dict('os.environ', POP2_USER_DATA=user_data):
        harness = Harness(14, peaceful=False, draw=output is not None or observe is not None)
        try:
            return replay_scene(harness, output, observe)
        finally:
            harness.close()


def replay_scene(harness, output, observe, *, sound=None):
    scene = harness.scene
    jaffar, _ = port_setup(harness, 8, 12)
    scene.sequence_state.sequence_mode = 13
    scene.combat.rng = QuickDrawRandom(1)
    # The two palace approaches leave different phases. Use the room-8
    # words observed in the guest after PrepCut, before either replay ticks.
    caverns = scene.game.caverns
    caverns.potions.phases.update({(7, 18): 0x402e, (7, 28): 0x402a})
    # The Windows approach drinks room 7's lower flask. Restore the
    # original starting tile for the tracked palace segment.
    caverns.potions.tiles.pop((6, 24), None)
    gargoyles = {(7, 22): 0x1012, (7, 26): 0x10a3}
    caverns.final_scenery.update(gargoyles)
    caverns.final_scenery_drawn.update(gargoyles)
    # The guest counts the preceding room-4 update before the palace cut.
    scene.combat.world_frame = 1
    if output is not None or observe is not None:
        scene.render = harness.real_render
        scene.present_viewport = lambda: None
    update = scene.advance_animation
    mask = 0
    trace = []

    def sample():
        frame = len(trace) - 1
        magic = scene.game.caverns.final_magic
        body, ball = magic.body, magic.fireball
        trace.append(dict(
            frame=frame, mask=mask, keys=keys(mask), view=scene.room_id+1,
            prince=actor_port(scene.combat.player), mode=scene.sequence_state.sequence_mode,
            jaffar={**actor_port(jaffar), 'room': jaffar.room+1},
            body=None if body is None else dict(pose=body.state.action, x=body.state.current_x, room=body.room+1),
            fire=None if ball is None else vars(ball).copy(),
            rng=scene.combat.rng.seed, display_counter=scene.combat.world_frame,
            scenery={str(cell): scene.level_map.tile(scene.room_id, cell % 10, cell // 10).foreground
                     for cell in ((18, 22, 26, 28) if scene.room_id == 7 else (1, 13, 14, 24))},
            gargoyles={str(cell): word for (room, cell), word in caverns.final_scenery.items()
                       if room == scene.room_id},
            nis=getattr(scene.intro, 'program_kind', None)))
        if observe is not None:
            observe(frame, scene.screenshot_viewport)
        if output is not None:
            scene.screenshot_viewport.save(output / f'w{frame:04}.png')

    def update_and_sample():
        if sound is not None:
            sound.update(len(trace) - 1, scene.game.level.number,
                         interval=scene.current_animation_interval_ms() / 1000)
        update()
        sample()

    scene.render()
    sample()
    scene.advance_animation = update_and_sample
    for target in TAPE:
        if scene.intro is not None:
            break
        before = len(trace)
        # Put each input at its update boundary. A fresh key can call
        # advance_animation_now; that call counts as this update.
        harness.clock.now += 0.101
        held, fresh = keys(mask), keys(target)
        mask = target
        for key in held:
            if key not in fresh:
                press(harness, key, False)
        for key in fresh:
            if key not in held:
                press(harness, key, True)
        if len(trace) == before:
            scene.advance_animation()
        if len(trace) != before + 1:
            raise RuntimeError(f'Input generated extra updates at {before-1}')
    return trace


def compare(mac, windows, output):
    """Keep every pair and its RGB difference, plus a per-update manifest."""
    native = {}
    nis_after = None
    for line in (mac / 'palace-trace.txt').read_text(encoding='ascii').splitlines():
        fields = line.split()
        if line.startswith('frame '):
            frame, mask = int(fields[1]), int(fields[3])
            if frame in native:
                raise ValueError(f'Duplicate native update {frame}')
            native[frame] = (mask, line)
        elif line.startswith('nis=11 after='):
            nis_after = int(line.partition('after=')[2])
    samples = json.loads((windows / 'trace.json').read_text(encoding='utf-8'))
    if not samples or samples[-1]['nis'] != 'happy':
        raise ValueError('Windows replay stopped before NIS 11')
    if nis_after is None or list(native) != list(range(-1, nis_after + 1)):
        raise ValueError('Native updates are missing or out of order')
    if [sample['frame'] for sample in samples] != list(range(-1, nis_after + 1)):
        raise ValueError(f'NIS 11 boundaries differ: Windows {samples[-1]["frame"]}, native {nis_after}')
    result = []
    for sample in samples:
        frame = sample['frame']
        mask, state = native[frame]
        if mask != sample['mask']:
            raise ValueError(f'Different tape at {frame}: {mask} and {sample["mask"]}')
        if sample['nis'] == 'happy':
            # The guest exit-request update retains the previous gameplay
            # image and then presents NIS 11. Save both comparisons.
            hold = save_pair(mac, windows, output, frame, frame - 1, f'{frame:04}-hold')
            result.append(dict(frame=frame, keys=sample['keys'], native=state, windows=samples[-2],
                               native_frame=frame, **hold))
            native_frame = 1000
        else:
            native_frame = frame
        pair = save_pair(mac, windows, output, native_frame, frame, f'{frame:04}')
        result.append(dict(frame=frame, keys=sample['keys'], native=state, windows=sample,
                           native_frame=native_frame, **pair))
    return result


def save_pair(mac, windows, output, native_frame, frame, name):
    with Image.open(mac / f'm{native_frame:04}.ppm') as fb, Image.open(windows / f'w{frame:04}.png') as pic:
        if fb.size != (640, 400) or pic.size != (512, 384):
            raise ValueError(f'Unexpected dimensions at update {frame}: {fb.size}, {pic.size}')
        original = fb.crop(MAC_VIEW)
        port = pic.convert('RGB')
    diff = ImageChops.difference(original, port)
    changed = int(np.count_nonzero(np.any(np.asarray(diff), axis=2)))
    original.save(output / f'{name}-mac.png')
    port.save(output / f'{name}-windows.png')
    diff.save(output / f'{name}-rgb-diff.png')
    return dict(changed=changed, bounds=diff.getbbox())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    tape = commands.add_parser('tape')
    tape.add_argument('output', type=Path)
    windows = commands.add_parser('windows')
    windows.add_argument('output', type=Path)
    paired = commands.add_parser('compare')
    paired.add_argument('mac', type=Path)
    paired.add_argument('windows', type=Path)
    paired.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.command == 'tape':
        args.output.write_text(''.join(f'{mask}\n' for mask in TAPE), encoding='ascii')
        return
    args.output.mkdir(parents=True, exist_ok=True)
    if args.command == 'windows':
        trace = replay(args.output)
    else:
        trace = compare(args.mac, args.windows, args.output)
    (args.output / 'trace.json').write_text(json.dumps(trace, indent=2) + '\n', encoding='utf-8')
    print(f'{len(trace)} samples: {trace[0]["frame"]} to {trace[-1]["frame"]}')


if __name__ == '__main__':
    main()
