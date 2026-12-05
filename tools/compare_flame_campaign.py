"""Pair logical RGB captures and retain the first difference from each Flame replay passage."""

import argparse
from hashlib import sha256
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
        corridor_join = (windows / 'corridor-join.json').is_file()
        samples = [(frame, index_by_frame[frame - int(corridor_join and frame >= 123)], None)
                   for frame in range(-1, 400)]
        if not corridor_join:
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
        if gameplay and aligned and port.get('prince_bounds'):
            left, top, right, bottom = port['prince_bounds']
            bounds_in_view = (max(0, left + 1), max(0, top), min(512, right + 2), min(365, bottom + 1))
            if bounds_in_view[0] < bounds_in_view[2] and bounds_in_view[1] < bounds_in_view[3]:
                region = diff.crop(bounds_in_view)
                record['prince_bounds'] = bounds_in_view
                record['prince_bounds_changed'] = pixel_count(region, region.getbbox())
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


def compare_ending_timeline(mac, windows, output):
    output.mkdir(parents=True, exist_ok=True)
    records = windows_trace(windows)
    native = {int(fields[1]): fields for fields in native_trace(mac, 'palette_copy')}
    # Native palette updates are collected after ShowColors. Limit each
    # search to the corresponding fade's operation and its initial picture.
    fades = (
        ('bedroom-fade', 0x459c, False),
        ('princess-reveal', 0x3d76, True),
        ('first-panel-fade', 0x3eb0, False),
        ('second-panel-reveal', 0x3ee2, True),
        ('third-panel-fade', 0x3f7c, False),
        ('epilogue-reveal', 0x411a, True),
        ('epilogue-fade', 0x40ca, False),
    )
    native_fades = []
    for _, rows in groupby(native.values(), key=lambda fields: fields[5]):
        group = list(rows)
        percent = [int(fields[-1].split('=')[1]) for fields in group]
        # FadeInColors starts at zero and FadeOutColors at 100. The guest
        # can skip intermediate percentages when its VBL clock runs ahead.
        if percent[0] in (0, 100) and min(percent) >= 0 and max(percent) <= 100 and min(percent) != max(percent):
            native_fades.append(group)
    if len(native_fades) != len(fades):
        raise ValueError(f'Expected {len(fades)} native fades, found {len(native_fades)}')
    manifest = []

    def pair(passage, frame, trace, candidates):
        original = Image.open(mac / f'm{frame:04}.ppm').convert('RGB').crop(MAC_VIEW)
        digest = sha256(original.tobytes()).hexdigest()
        match = next((sample for sample in candidates if sample['sha256'] == digest), None)
        manifest.append(dict(passage=passage, native_update=frame, native_trace=' '.join(trace),
                             windows=match))
        if match is None and not any(item['passage'] == passage and item['windows'] is None
                                     for item in manifest[:-1]):
            original.save(output / f'{passage}-{frame:04}-mac.png')
            position = min(len(candidates) - 1, sum(row['passage'] == passage for row in manifest) - 1)
            example = Image.open(windows / candidates[position]['image']).convert('RGB')
            example.save(output / f'{passage}-{frame:04}-windows.png')
            ImageChops.difference(original, example).save(output / f'{passage}-{frame:04}-rgb-diff.png')
        return match

    for (passage, pc, brightens), updates in zip(fades, native_fades):
        percents = [int(fields[-1].split('=')[1]) for fields in updates]
        if percents != sorted(percents, reverse=not brightens):
            raise ValueError(f'Unexpected direction of native palette updates for {passage}')
        indices = [i for i, row in enumerate(records) if row['pc'] == pc and row['operation'] == 'fade']
        if not indices:
            raise ValueError(f'No Windows palette updates for {passage}')
        candidates = records[max(0, indices[0] - 1):indices[-1] + 1]
        for fields in updates:
            match = pair(passage, int(fields[1]), fields, candidates)
            if match is not None:
                # The windows scene can hold an unchanged visible palette.
                candidates = candidates[candidates.index(match):]
    panels = {int(fields[1]): fields for fields in native_trace(mac, 'narrative_panel')}
    for panel, pc in enumerate((0x3e48, 0x3f30, 0x3f50), 1):
        chosen = [sample for sample in records if sample['pc'] == pc and sample['operation'] == 'text']
        if len(chosen) != 1:
            raise ValueError(f'Expected one composed Windows picture for panel {panel}')
        pair(f'panel-{panel}', 5000 + panel, panels[panel], chosen)

    # Check for exact counterparts in the remaining pre-Hall hardware
    # transitions as well. These include palette writes before the next
    # buffered frame, and are kept distinct from the aligned fade groups.
    shown = {row['native_update'] for row in manifest}
    for frame, fields in sorted(native.items()):
        if frame not in shown:
            pair('other-palette-writes', frame, fields, records)
    for passage in dict.fromkeys(row['passage'] for row in manifest):
        samples = [row for row in manifest if row['passage'] == passage]
        equal = sum(row['windows'] is not None for row in samples)
        print(f'{passage}: {equal}/{len(samples)} exact RGB')
    (output / 'trace.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=('return', 'roof', 'tower', 'final_spell', 'ending', 'ending-timeline'))
    parser.add_argument('mac', type=Path)
    parser.add_argument('windows', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    if args.stage == 'ending-timeline':
        compare_ending_timeline(args.mac, args.windows, args.output)
        return
    compare(args.stage, args.mac, args.windows, args.output)
    if args.stage == 'ending':
        ending_interfaces(args.mac, args.windows, args.output)


if __name__ == '__main__':
    main()
