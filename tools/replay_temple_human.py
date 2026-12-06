"""Record Windows Temple input and compare it with a System 7 observation."""

import argparse
from contextlib import ExitStack, closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PIL import Image, ImageChops

from pop2.animation_data import shape_id_for_action
from pop2.combat import select_sequence
from pop2.game_session import GameResources
from pop2.render_opening import decode_shap, kid_palette_for_level
from pop2.terrain import floor_y
from tests.test_temple_routes import LEVEL_10_HOSTILE, LEVEL_11_HOSTILE, LEVEL_12_VIDEO, LEVEL_13_HOSTILE, ROUTES
from tools.audit_temple_routes import Harness, MACROS, play, press, release_all, settle
from tools.replay_final_palace_visual import MAC_VIEW
from tools.replay_audio import capture_replay_audio


KEY_FIELDS = ('L', 'R', 'up', 'down', 'shift', 'ctrl')
KEY_BITS = {key: 1 << bit for bit, key in enumerate(KEY_FIELDS)}
# Apply modifiers and vertical requests before horizontal key callbacks
# choose the movement. A System 7 sample has no order within its bit mask.
SAMPLE_EDGE_ORDER = ('shift', 'ctrl', 'up', 'down', 'L', 'R')
STATE_FIELDS = ('room', 'view', 'row', 'x', 'y', 'facing', 'pose', 'actor',
                'mode', 'sequence', 'life', 'capacity')


def window_state(scene, frame, mask):
    state, motion = scene.sequence_state, scene.terrain_motion
    player, point = scene.combat.player, scene.checkpoint
    return dict(frame=frame, mask=mask, room=motion.room + 1, view=scene.room_id + 1, row=motion.row,
                x=state.target_x, y=floor_y(motion.row) + state.current_y, facing=state.facing,
                pose=state.action, actor=state.actor_type, mode=state.sequence_mode,
                life=player.life, capacity=player.max_life, sequence=state.source_sequence_id,
                checkpoint=None if point is None else point.checkpoint.slot,
                exit=scene.game.exit is not None)


def mask_for(scene):
    held = scene.held_directions
    words = (-1 in held, 1 in held, scene.up_held, scene.down_held, scene.shift_held, scene.ctrl_held)
    return sum(int(value) << bit for bit, value in enumerate(words))


def play_tape(harness, tape, *, through_death=False):
    scene = harness.scene
    # ReadKeyboard supplies one sample per original update. Key callbacks
    # still set requests, but the tape itself owns the update clock.
    scene.advance_animation_now = lambda: None
    previous = 0
    for mask in tape:
        for key in SAMPLE_EDGE_ORDER:
            if (previous & ~mask) & KEY_BITS[key]:
                press(harness, key, False)
        for key in SAMPLE_EDGE_ORDER:
            if (mask & ~previous) & KEY_BITS[key]:
                press(harness, key, True)
        harness.tick()
        if harness.goal() or (not through_death and not scene.combat.player.alive):
            break
        previous = mask


def record(level, destination, life=12, peaceful=False, capture=None, tape=None, entry_pose=None,
           *, through_death=False, audio=False):
    route = {10: LEVEL_10_HOSTILE, 11: ROUTES[11] if peaceful else LEVEL_11_HOSTILE,
             12: LEVEL_12_VIDEO, 13: LEVEL_13_HOSTILE}[level]
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pop2-temple-route-') as user_data, patch.dict(
            'os.environ', POP2_USER_DATA=user_data, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1'), \
            closing(Harness(level, peaceful=peaceful, draw=capture is not None)) as harness, \
            ExitStack() as stack:
        scene = harness.scene
        harness.number = level
        scene.combat.player.life = scene.combat.player.max_life = life
        if not settle(harness, 300):
            raise RuntimeError('The level entry did not settle')
        if entry_pose is not None:
            for _ in range(60):
                if scene.sequence_state.action == entry_pose:
                    break
                harness.tick()
            else:
                raise RuntimeError(f'The Windows entry did not reach pose {entry_pose}')
        scene.present_viewport = lambda: None
        sound = stack.enter_context(capture_replay_audio(scene, destination)) if audio else None
        start = window_state(scene, -1, 0)
        updates = []
        advance = scene.advance_animation

        def observe():
            frame = len(updates)
            # Stairs may clear the game's controls while the tape still holds Up.
            mask = mask_for(scene) if tape is None else tape[frame]
            if sound is not None:
                sound.update(frame, level, interval=scene.current_animation_interval_ms() / 1000)
            advance()
            updates.append(window_state(scene, frame, mask))
            if capture is not None and capture[0] <= frame <= capture[1]:
                scene.screenshot_viewport.save(destination / f'w{frame:04}.png')

        scene.advance_animation = observe
        markers = []
        if tape is None:
            for name in route:
                start_frame = len(updates)
                play(harness, MACROS[name])
                release_all(harness)
                settle(harness)
                markers.append(dict(name=name, first=start_frame, last=len(updates) - 1))
                if harness.goal() or not scene.combat.player.alive:
                    break
        else:
            play_tape(harness, tape, through_death=through_death)
    (destination / 'tape.txt').write_text(''.join(f"{row['mask']}\n" for row in updates), encoding='ascii')
    report = dict(level=level, peaceful=peaceful, keys=KEY_FIELDS, start=start,
                  frames=updates, macros=markers)
    (destination / 'windows.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def system7_trace(path):
    updates = {}
    for line in path.read_text(encoding='ascii').splitlines():
        if not line.startswith('frame '):
            continue
        header, actor = line.split(' prince ', 1)
        fields = header.split()
        frame, mask = int(fields[1]), int(fields[3])
        words = list(map(int, actor.split()[:31]))
        updates[frame] = dict(frame=frame, mask=mask, room=words[11], row=words[7],
                              x=words[2] - 207, y=words[3], facing=int(words[1] == 0),
                              pose=words[5], actor=words[4], mode=words[26], life=words[15],
                              capacity=words[16], sequence=words[20],
                              view=int(fields[7]), next_level=int(fields[15]))
        checkpoint = next((value for value in fields if value.startswith('checkpoint=')), None)
        if checkpoint is not None:
            updates[frame]['checkpoint'] = int(checkpoint.partition('=')[2]) or None
    if -1 not in updates or 0 not in updates:
        raise ValueError('The System 7 observer did not reach the replay entry')
    return updates


def record_birdhead_fall(destination):
    """Follow the ordinary Windows hit reaction across the room-10 down edge."""
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix='pop2-birdhead-fall-') as user_data, patch.dict(
            'os.environ', POP2_USER_DATA=user_data, POP2_SHARED_DESKTOP='1', POP2_NO_GAMEPAD='1'), \
            closing(Harness(10, peaceful=False, draw=True)) as harness:
        scene = harness.scene
        scene.jump_to_room(9, row=1, x=289, facing=0)
        scene.present_viewport = lambda: None
        guard = scene.combat.active_guards()[0]
        guard.sword_drawn = True
        select_sequence(guard, 90)
        guard.runtime.next_frame()
        guard.state.target_x = guard.state.current_x = 219
        guard.state.facing = 1
        scene.combat._hurt('guard', guard, scene.combat.player)
        frames = []
        with capture_replay_audio(scene, destination) as sound:
            for frame in range(30):
                sound.update(frame, 10, interval=scene.current_animation_interval_ms() / 1000)
                harness.tick()
                frames.append(dict(window_state(scene, frame, 0), guard_room=guard.room + 1,
                                   guard_life=guard.life, guard_pose=guard.state.action))
        if (scene.room_id, guard.room, guard.life) != (9, 22, 0):
            raise RuntimeError('The fixture did not land the Birdhead in room 23 with the camera above')
    (destination / 'guard-fall.json').write_text(json.dumps(frames, indent=2) + '\n', encoding='utf-8')


def compare_masks(windows, mac, port, native, crops, mac_offset=0):
    resources = GameResources.load()
    palette = kid_palette_for_level(resources.kid, 2)
    samples = []
    for frame, left, top, right, bottom in crops:
        mac_frame = frame + mac_offset
        win_state, mac_state = port['frames'][frame], native[mac_frame]
        if any(win_state[key] != mac_state[key] for key in ('room', 'view', 'x', 'y', 'pose', 'facing', 'actor')):
            raise ValueError(f'The actors are not aligned at update {frame}')
        if win_state['actor'] != 0:
            raise ValueError(f'Update {frame} does not show the human Prince')
        shape = shape_id_for_action(resources.frames, resources.first_shape_id, win_state['pose'])
        sprite = decode_shap(resources.kid['SHAP'][shape]['data'], palette)
        colors = {pixel[:3] for pixel in sprite.getdata() if pixel[3]}
        box = left, top, right, bottom
        with Image.open(windows.parent / f'w{frame:04}.png') as win, \
                Image.open(mac.parent / f'm{mac_frame:04}.ppm') as guest:
            a, b = win.convert('RGB').crop(box), guest.crop(MAC_VIEW).crop(box)
        win_mask = bytes(pixel in colors for pixel in a.getdata())
        mac_mask = bytes(pixel in colors for pixel in b.getdata())
        samples.append(dict(frame=frame, crop=box, windows_pixels=sum(win_mask), mac_pixels=sum(mac_mask),
                            mask_difference=sum(p != q for p, q in zip(win_mask, mac_mask)),
                            rgb_difference=sum(any(pixel) for pixel in ImageChops.difference(a, b).getdata())))
        if mac_offset:
            samples[-1]['mac_frame'] = mac_frame
    return samples


def compare(windows, mac, crops=(), *, alignment=None):
    port = json.loads(windows.read_text(encoding='utf-8'))
    native = system7_trace(mac)
    first = None
    samples = 0
    exact = 0
    frames = (port['start'], *port['frames'])
    mac_offset = 0
    windows_end, mac_end = port['frames'][-1], native[max(native)]
    if alignment is not None:
        win_first, mac_first, count = alignment
        if win_first < 0 or mac_first < 0 or count < 1:
            raise ValueError('Aligned segments need nonnegative start updates and a positive length')
        mac_offset = mac_first - win_first
        win_last, mac_last = win_first + count - 1, mac_first + count - 1
        segment = port['frames'][win_first:win_last + 1]
        if (len(segment) != count
                or any(a['frame'] != win_first + i for i, a in enumerate(segment))
                or any(frame not in native for frame in range(mac_first, mac_last + 1))):
            raise ValueError('Both traces must cover the whole aligned segment')
        if any(not win_first <= frame <= win_last for frame, *_ in crops or ()):
            raise ValueError('Mask crops must be inside the aligned segment')
        frames = segment
        windows_end, mac_end = frames[-1], native[mac_last]
    for a in frames:
        b = native.get(a['frame'] + mac_offset)
        if b is None:
            break
        if a['mask'] != b['mask']:
            raise ValueError(f"Tape mismatch at update {a['frame']}")
        fields = [key for key in STATE_FIELDS if a[key] != b[key]]
        if 'checkpoint' in b and a['checkpoint'] != b['checkpoint']:
            fields.append('checkpoint')
        samples += 1
        exact += not fields
        if fields and first is None:
            first = dict(frame=a['frame'], fields=fields, windows=a, mac=b)
    result = dict(level=port['level'], peaceful_windows=port['peaceful'],
                  compared_samples=samples, exact_samples=exact, first_difference=first,
                  windows_end=windows_end, mac_end=mac_end)
    if alignment is not None:
        result['alignment'] = dict(windows_first=win_first, mac_first=mac_first, count=count)
    if crops:
        result['mask_samples'] = compare_masks(windows, mac, port, native, crops, mac_offset)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest='mode', required=True)
    writer = modes.add_parser('record', help='record the Windows key tape')
    replayer = modes.add_parser('replay', help='replay the key samples from a System 7 trace on Windows')
    for command in (writer, replayer):
        command.add_argument('level', type=int, choices=range(10, 14))
        command.add_argument('output', type=Path)
        command.add_argument('--health', type=int, choices=range(1, 13), default=12)
        command.add_argument('--capture', type=int, nargs=2, metavar=('FIRST', 'LAST'))
        command.add_argument('--audio', action='store_true', help='record real-time SDL audio and cue events')
    writer.add_argument('--peaceful', action='store_true')
    replayer.add_argument('native_trace', type=Path)
    replayer.add_argument('--hold-final', type=int, default=0, metavar='UPDATES',
                          help='keep holding the final sample after the native trace stops')
    replayer.add_argument('--neutral-at', type=int, nargs=2, metavar=('UPDATE', 'COUNT'),
                          help='insert a neutral wait before continuing the shared movement samples')
    replayer.add_argument('--through-death', action='store_true',
                          help='keep playing samples after zero HP, including the level-13 altar revival')
    fall = modes.add_parser('birdhead-fall', help='record the staged room-10 fall with real SDL audio')
    fall.add_argument('output', type=Path)
    comparison = modes.add_parser('compare', help='compare frame state from the same tape')
    comparison.add_argument('windows', type=Path)
    comparison.add_argument('mac', type=Path)
    comparison.add_argument('--align', type=int, nargs=3,
                            metavar=('WINDOWS_FIRST', 'MAC_FIRST', 'UPDATES'),
                            help='compare a shared-input segment that starts at different updates')
    comparison.add_argument('--mask-crop', action='append', type=int, nargs=5,
                            metavar=('FRAME', 'LEFT', 'TOP', 'RIGHT', 'BOTTOM'),
                            help='compare visible Kid palette pixels in a crop without other actors')
    args = parser.parse_args()
    if args.mode == 'birdhead-fall':
        record_birdhead_fall(args.output)
        return
    if args.mode in ('record', 'replay'):
        tape = None
        entry_pose = None
        if args.mode == 'replay':
            native = system7_trace(args.native_trace)
            entry = native[-1]
            if entry['next_level'] != args.level or entry['life'] != args.health or entry['capacity'] != args.health:
                replayer.error('The trace must start at the requested level with the requested life and capacity')
            if args.hold_final < 0:
                replayer.error('--hold-final must be nonnegative')
            tape = [native[i]['mask'] for i in range(max(native) + 1)]
            if args.neutral_at is not None:
                update, count = args.neutral_at
                if not 0 <= update <= len(tape) or count < 0:
                    replayer.error('--neutral-at requires an update in the tape and a nonnegative count')
                tape[update:update] = [0] * count
            tape.extend([tape[-1]] * args.hold_final)
            entry_pose = entry['pose']
        report = record(args.level, args.output, args.health, getattr(args, 'peaceful', False),
                        args.capture, tape, entry_pose, through_death=getattr(args, 'through_death', False),
                        audio=args.audio)
        result = dict(start=report['start'], end=report['frames'][-1])
    else:
        result = compare(args.windows, args.mac, args.mask_crop, alignment=args.align)
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
