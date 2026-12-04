"""Pair logical RGB captures and retain the first difference from each Flame replay passage."""

import argparse
from itertools import groupby
import json
from pathlib import Path
import struct

from PIL import Image, ImageChops

from pop2.intro import ScriptAnimation
from pop2.mac_resources import parse_resource_fork
from pop2.paths import ASSET_DIR
from tools.replay_final_palace_visual import MAC_VIEW
from tools.replay_flame_altar import PLAYFIELD


STAIR_RECT = (83, 92, 196, 226)


def native_trace(directory, kind):
    return [line.split() for line in (directory / 'palace-trace.txt').read_text().splitlines()
            if line.startswith(kind + ' ')]


def windows_trace(directory):
    return json.loads((directory / 'trace.json').read_text())


def game_identity(fields):
    actor = list(map(int, fields[fields.index('prince')+1:][:31]))
    return dict(room=int(fields[7]), x=actor[2], y=actor[3], pose=actor[5],
                facing='left' if actor[1] < 0 else 'right', life=actor[15],
                capacity=actor[16], mode=actor[26], mask=int(fields[3]))


def game_pairs(stage, mac, windows):
    native = {int(fields[1]): fields for fields in native_trace(mac, 'frame')}
    port = windows_trace(windows)
    if stage == 'return':
        index_by_frame = {row['frame']: row for row in port}
        samples = [(frame, index_by_frame[frame], None) for frame in range(-1, 400)]
        samples.extend((frame, index_by_frame[frame - 1], 'stair-mask') for frame in range(223, 235))
        samples.append((2000, port[-1], None))
    else:
        samples = [(1999, port[0], None)]
        samples.extend((frame, row, None) for frame, row in enumerate(
            (row for row in port if row['held'] is not None), 2000))
        if 3572 in native and port[-1]['room'] == 8 and game_identity(native[3572])['pose'] == 15:
            # One more no-key update settles the guest into the same pose.
            samples.append((3572, port[-1], 'palace-standing'))
    for frame, row, section in samples:
        fields = native.get(frame)
        if fields is None:
            continue
        a = game_identity(fields)
        if stage == 'return':
            b = {key: value for key, value in row['prince'].items() if key in a}
            if isinstance(b['facing'], int):
                b['facing'] = 'right' if b['facing'] else 'left'
            b.update(room=row['room'], mask=row['mask'])
            group = 'level14-entry' if frame == 2000 else f'temple-room-{a["room"]}'
            win_frame = row['frame']
        else:
            b = {key: value for key, value in row['kid'].items() if key in a}
            b.update(room=row['room'], mask=row['held'] or 0, life=row['hp'], capacity=row['max_hp'])
            group = f'roof-room-{a["room"]}'
            if frame >= 2180 and a["room"] == 5:
                group = 'room-5-after-climb'
            if frame >= 2536 and a["room"] not in (7, 8):
                group = f'roof-late-room-{a["room"]}'
            win_frame = row['index']
        yield section or group, frame, f'w{win_frame:04}.png', fields, row, a == b


def redraw_indices(fork_name, animation_id):
    fork = parse_resource_fork((ASSET_DIR / f'{fork_name}.rsrc').read_bytes())
    header = fork['ANI '][animation_id]['data']
    layers, script = struct.unpack_from('>2h', header, 8)
    animation = ScriptAnimation(fork['SCRP'][script]['data'], layers)
    index = 0
    while not animation.done:
        redraw = animation.step()
        if redraw and not animation.done:
            yield index
        index += 1


def animation_pairs(stage, mac, windows):
    guest = native_trace(mac, 'nis_frame')
    script = windows_trace(windows)
    specs = {'tower': ('TowerNIS', ((0x7302, 25021), (0x73f6, 25022), (0x7522, 25023))),
             'final_spell': ('Happy', ((0x094c, 31002),)),
             'ending': ('Happy', ((0x4570, 31001), (0x3dea, 30002), (0x40ae, 30004)))}
    resource, shots_spec = specs[stage]
    shots = [list(frames) for _, frames in groupby(guest, key=lambda fields: fields[-1])]
    if stage == 'final_spell':
        shots = shots[3:4]
    if len(shots) < len(shots_spec):
        raise ValueError(f'{stage} captured {len(shots)} animations for {len(shots_spec)} expected')
    if stage == 'ending':
        yield 'bedroom', 1000, 'initial.png', guest[0], {'palace_update': 195}, True
    for shot, (frames, (pc, animation)) in enumerate(zip(shots, shots_spec), 1):
        port = [sample for sample in script if sample['pc'] == pc]
        indices = list(redraw_indices(resource, animation))
        if stage == 'ending' and shot == 1:
            # The first bedroom copy precedes the Windows cutscene waits.
            frames = frames[1:]
            indices.pop()
        if stage == 'final_spell':
            # The draw-zero hold combines the first two script waits.
            indices = [max(0, index - 1) for index in indices]
        if len(frames) != len(indices):
            raise ValueError(f'{stage} animation {animation} has {len(frames)} captures '
                             f'for {len(indices)} redraws')
        name = f'{stage}-shot-{shot}'
        for fields, index in zip(frames, indices):
            row = port[index]
            yield name, int(fields[1]), row['image'], fields, {**row, 'script_step': index}, True


def pixel_count(image, bbox):
    return 0 if bbox is None else sum(pixel != (0, 0, 0) for pixel in image.crop(bbox).getdata())


def compare(stage, mac, windows, output):
    output.mkdir(parents=True, exist_ok=True)
    records = []
    first = set()
    gameplay = stage in ('return', 'roof')
    pairs = game_pairs(stage, mac, windows) if gameplay else animation_pairs(stage, mac, windows)
    for group, frame, win_name, guest, port, aligned in pairs:
        original = Image.open(mac / f'm{frame:04}.ppm').convert('RGB').crop(MAC_VIEW)
        rendered = Image.open(windows / win_name).convert('RGB')
        diff = ImageChops.difference(original, rendered)
        bounds = diff.getbbox()
        area = STAIR_RECT if group == 'stair-mask' else PLAYFIELD
        playfield_diff = diff.crop(area) if gameplay else diff
        playfield_bounds = playfield_diff.getbbox()
        record = dict(passage=group, native_update=frame, windows_image=win_name,
                      same_state_or_confirmed_timing=aligned, native_trace=' '.join(guest),
                      windows_trace=port, rgb_bounds=bounds, changed=pixel_count(diff,bounds),
                      playfield_bounds=playfield_bounds, playfield_changed=pixel_count(playfield_diff, playfield_bounds))
        records.append(record)
        differences = (('rgb', bounds is not None), ('playfield', playfield_bounds is not None),
                       ('state', gameplay and not aligned), ('matched-state-rgb', aligned and bounds is not None))
        for kind, differs in differences:
            key = (group, kind)
            if differs and key not in first:
                first.add(key)
                for label, image in (('mac', original), ('windows', rendered), ('rgb-diff', diff)):
                    image.save(output / f'{group}-{kind}-{frame:04}-{label}.png')
    (output / 'trace.json').write_text(json.dumps(records, indent=2), encoding='utf-8')
    for group in dict.fromkeys(record['passage'] for record in records):
        samples = [record for record in records if record['passage'] == group]
        aligned = [row for row in samples if row['same_state_or_confirmed_timing']]
        count = sum(row['changed'] == 0 for row in samples)
        area_count = sum(row['playfield_changed'] == 0 for row in samples)
        print(f'{group}: {count}/{len(samples)} exact RGB ({area_count} in comparison area), '
              f'{len(aligned)} matched states or timings')
    return records



def ending_interfaces(mac, windows, output):
    # These are state checkpoints. The two score UIs are deliberately different.
    points = ((3000, 'hall-name'), (3003, 'hall-confirm'), (3001, 'hall-saved'), (3002, 'intro-return'))
    for frame, name in points:
        original = Image.open(mac / f'm{frame:04}.ppm').convert('RGB').crop(MAC_VIEW)
        original.save(output / f'{name}-mac.png')
        rendered = Image.open(windows / f'{name}.png').convert('RGB')
        rendered.save(output / f'{name}-windows.png')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('return', 'roof', 'tower', 'final_spell', 'ending'))
    parser.add_argument('mac', type=Path)
    parser.add_argument('windows', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    compare(args.stage, args.mac, args.windows, args.output)
    if args.stage == 'ending':
        ending_interfaces(args.mac, args.windows, args.output)


if __name__ == '__main__':
    main()
