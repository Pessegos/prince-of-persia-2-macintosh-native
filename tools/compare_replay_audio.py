"""Pair System 7 and Windows cue starts and extract the matching PCM intervals."""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import json
from pathlib import Path
import wave

import numpy as np


@dataclass(frozen=True)
class Start:
    frame: int
    sample: int
    bus: str
    resource: int


def system7_events(path, level):
    updates, starts = {}, []
    for line in path.read_text(encoding='ascii').splitlines():
        if not line.startswith('audio '):
            continue
        _, current_level, frame, _, sample, event, bus, value, item = line.split()
        if int(current_level) != level:
            continue
        frame, sample = int(frame), int(sample)
        if event == 'update':
            if frame in updates:
                raise ValueError(f'The guest updated frame {frame} twice')
            updates[frame] = sample
        elif event == 'start':
            if int(value) < 0:
                raise ValueError(f'No resource identifier for guest sound item {item} at frame {frame}')
            starts.append(Start(frame, sample, bus, int(value)))
    return updates, starts


def windows_events(path, level):
    report = json.loads(path.read_text(encoding='utf-8'))
    updates, starts = {}, []
    current_level = level
    for row in report['events']:
        frame, sample, event, args = (row[key] for key in ('frame', 'sample', 'event', 'args'))
        if event == 'update':
            current_level = args[0]
            if current_level == level:
                if frame in updates:
                    raise ValueError(f'Windows updated frame {frame} twice')
                updates[frame] = sample
        elif current_level == level and event in ('mixer.play', 'mixer.play_effect'):
            bus, cue = ('effect', args[0]) if event == 'mixer.play_effect' else args[:2]
            resource = cue + 0x2618 if isinstance(cue, int) else int(cue.rsplit('-', 1)[1])
            starts.append(Start(frame, sample, 'music' if bus == 'music' else 'effect', resource))
    return updates, starts


def pair_starts(mac, windows, mac_first, win_first, length):
    def by_frame(starts, first):
        grouped = defaultdict(Counter)
        for start in starts:
            if first <= start.frame < first + length:
                grouped[start.frame - first][(start.bus, start.resource)] += 1
        return grouped

    native, port = by_frame(mac, mac_first), by_frame(windows, win_first)
    differences, shared = [], Counter()
    for offset in sorted(native.keys() | port.keys()):
        mac_cues, win_cues = native[offset], port[offset]
        shared.update(bus for bus, _ in (mac_cues & win_cues).elements())
        if mac_cues != win_cues:
            differences.append(dict(mac_frame=mac_first + offset, windows_frame=win_first + offset,
                                    mac_only=list((mac_cues - win_cues).elements()),
                                    windows_only=list((win_cues - mac_cues).elements())))
    return dict(shared_starts=shared, differing_updates=differences)


def write_pcm(path, data, rate, width, channels):
    with wave.open(str(path), 'wb') as output:
        output.setparams((channels, width, rate, 0, 'NONE', 'not compressed'))
        output.writeframes(data)
    dtype, silence = (np.uint8, 128) if width == 1 else ('<i2', 0)
    samples = np.frombuffer(data, dtype=dtype).astype(np.int32) - silence
    return dict(rate=rate, channels=channels, seconds=len(samples) / channels / rate,
                peak=int(np.abs(samples).max(initial=0)), nonzero=int(np.count_nonzero(samples)))


def sample_span(updates, first, length, available):
    if not all(frame in updates for frame in range(first, first + length)):
        raise ValueError('The recording does not cover every update in the requested interval')
    start = updates[first]
    stop = updates.get(first + length, available)
    if not 0 <= start < stop <= available:
        raise ValueError('The marked sample interval is outside the PCM capture')
    return start, stop


def compare(native, windows, destination, level, mac_first, win_first, length):
    if length <= 0:
        raise ValueError('A comparison interval must have a positive length')
    mac_updates, mac_starts = system7_events(native / 'palace-trace.txt', level)
    win_updates, win_starts = windows_events(windows / 'windows-audio.json', level)
    rate, width = map(int, (native / 'mac-audio-format.txt').read_text(encoding='ascii').split())
    if width not in (1, 2):
        raise ValueError(f'Unsupported guest sample width {width}')
    destination.mkdir(parents=True, exist_ok=True)
    with (native / 'mac-audio.pcm').open('rb') as pcm:
        first, stop = sample_span(mac_updates, mac_first, length, pcm.seek(0, 2) // width)
        pcm.seek(first * width)
        data = pcm.read((stop - first) * width)
        if width == 2:
            data = (np.frombuffer(data, dtype='<u2') ^ np.uint16(0x8000)).tobytes()
        mac_wave = write_pcm(destination / 'mac.wav', data, rate, width, 1)
    with wave.open(str(windows / 'windows-audio.wav'), 'rb') as pcm:
        first, stop = sample_span(win_updates, win_first, length, pcm.getnframes())
        pcm.setpos(first)
        win_wave = write_pcm(destination / 'windows.wav', pcm.readframes(stop - first),
                             pcm.getframerate(), pcm.getsampwidth(), pcm.getnchannels())
    report = pair_starts(mac_starts, win_starts, mac_first, win_first, length)
    report.update(level=level, mac_first=mac_first, windows_first=win_first,
                  updates=length, mac_pcm=mac_wave, windows_pcm=win_wave)
    (destination / 'comparison.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('level', type=int, choices=range(10, 15))
    parser.add_argument('mac', type=Path)
    parser.add_argument('windows', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('mac_first', type=int)
    parser.add_argument('windows_first', type=int)
    parser.add_argument('updates', type=int)
    args = parser.parse_args()
    result = compare(args.mac, args.windows, args.output, args.level,
                     args.mac_first, args.windows_first, args.updates)
    print(json.dumps({key: value for key, value in result.items() if key != 'differing_updates'}, indent=2))
    print(f"Differing updates: {len(result['differing_updates'])}")


if __name__ == '__main__':
    main()
