"""Measure what the spare-time work costs the frames and the keys while a level plays.

The game runs as it does for the player (Tk's own timers and idle queue, a
hidden window), with the Prince standing in the level's first room. Each run
records:

- every step of the next level's preparation (NextLevel.step), by the stretch of
  NextLevel.steps it ran (its line numbers) and how long it took;
- every frame callback: how late it ran after the deadline it was scheduled for;
- every spare-time call: how long it took and by how much it ran past the next
  frame's deadline;
- key events: a second thread posts WM_KEYDOWN/WM_KEYUP for unused keys (F13 to
  F24 in turn) to the game window at jittered intervals, and the time from the
  post to Tk's binding running is the key's delay: the delay a real key press sees
  before the game hears it and acts on it (at once, or on the next frame);
- a room next door and the next level walked into (--enter), timed with the
  frames that follow.

The game window is hidden, so presenting a frame costs less than in a large
window: --frame-load adds that much work to every frame.

Usage:
    python -m tools.spare_time_probe --level 1 --seconds 8 [--no-ambience]
        [--frame-load 30] [--enter] [--json out.json]
"""

import argparse
import ctypes
import json
import os
import random
import statistics
import sys
import tempfile
import threading
import time
import tkinter as tk
from unittest.mock import patch

WM_KEYDOWN, WM_KEYUP = 0x0100, 0x0101
VK_F13 = 0x7C


def percentile(values, fraction):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(round(fraction * (len(ordered) - 1))))]


def summary(values):
    if not values:
        return {'n': 0}
    return {'n': len(values), 'median': round(statistics.median(values), 2),
            'p95': round(percentile(values, 0.95), 2), 'max': round(max(values), 2)}


class KeyPoster(threading.Thread):
    """Posts F13 presses to a window from another thread, as the system would."""

    def __init__(self, hwnd, received, interval=(0.025, 0.06)):
        super().__init__(daemon=True)
        self.hwnd, self.interval, self.received = hwnd, interval, received
        self.sent = []
        self.stop = threading.Event()
        self.rng = random.Random(7)
        self.main = threading.main_thread().ident
        # What the main thread was doing while a key waited more than 15 ms.
        self.blocked = {}

    def sample(self):
        frame = sys._current_frames().get(self.main)
        where = []
        while frame is not None and len(where) < 4:
            name = frame.f_code.co_filename.replace('\\', '/')
            if '/pop2/' in name:
                where.append(f"{name.rsplit('/', 1)[-1]}:{frame.f_lineno} {frame.f_code.co_name}")
            frame = frame.f_back
        if not where:
            inner = sys._current_frames().get(self.main)
            where.append('outside pop2: ' + (f"{inner.f_code.co_filename.rsplit(chr(92), 1)[-1]}:{inner.f_lineno} "
                                              f"{inner.f_code.co_name}" if inner is not None else '?'))
        key = ' < '.join(where)
        self.blocked[key] = self.blocked.get(key, 0) + 1

    def run(self):
        post = ctypes.windll.user32.PostMessageW
        while not self.stop.is_set():
            # F13 to F24 in turn, so that a delivered key is matched to its own post
            # even when Tk drops one (a hidden window without focus may).
            key = len(self.sent) % 12
            self.sent.append(time.perf_counter())
            post(self.hwnd, WM_KEYDOWN, VK_F13 + key, 0x00640001)
            post(self.hwnd, WM_KEYUP, VK_F13 + key, 0xC0640001)
            until = time.perf_counter() + self.rng.uniform(*self.interval)
            while time.perf_counter() < until:
                time.sleep(0.002)
                waited = time.perf_counter() - self.sent[-1]
                # A key Tk dropped (a hidden window without focus may) is not waited for.
                if (not self.received or self.received[-1][1] < self.sent[-1]) and 0.015 < waited < 0.2:
                    self.sample()


def run_at_full_speed():
    """Windows throttles a process with no visible window (EcoQoS): its timers then
    fire late and the probe would measure that. The game's window is visible."""
    class Throttling(ctypes.Structure):
        _fields_ = [('version', ctypes.c_ulong), ('mask', ctypes.c_ulong), ('state', ctypes.c_ulong)]

    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    # ProcessPowerThrottling = 4; execution speed (1) and timer resolution (4) not throttled.
    state = Throttling(1, 1 | 4, 0)
    kernel.SetProcessInformation(ctypes.c_void_p(kernel.GetCurrentProcess()), 4,
                                 ctypes.byref(state), ctypes.sizeof(state))


def matched_keys(sent, received, started):
    """(when sent, delay in ms) of each delivered key: the latest post of that key
    before it was delivered."""
    keys = []
    for key, got in received:
        posts = [at for index, at in enumerate(sent) if index % 12 == key and at <= got]
        if posts:
            keys.append((posts[-1] - started, (got - posts[-1]) * 1000))
    return keys


def make_scene():
    from pop2.scene_prototype import ScenePrototype

    original_tk = tk.Tk

    def hidden_root():
        root = original_tk()
        root.withdraw()
        return root

    with patch('pop2.window_controls.tk.Tk', hidden_root):
        return ScenePrototype()


def run(level, seconds, ambience, keys=True, warmup=0.0, pads=True, frame_load=0.0, enter=False):
    from pop2 import gamepad, level_preparation

    run_at_full_speed()
    if pads:
        scene = make_scene()
    else:
        def no_sdl():
            raise OSError('controllers left out of this run')

        with patch.object(gamepad.SdlGamepads.__init__, '__defaults__', (no_sdl,)):
            scene = make_scene()
    root = scene.root
    # The hidden window can lose a focus it never showed; the player's game would not
    # pause for that.
    scene.pause_if_unfocused = lambda: None
    scene.cave_ambience_enabled = ambience
    scene.load_level(level)
    if getattr(scene, 'opening', None) is not None:
        scene.opening.active = False
    scene.next_level = None

    frames, spare, steps, received = [], [], [], []
    started = time.perf_counter()

    original_advance = scene.advance_animation

    def advance():
        deadline = scene.next_animation_at
        entry = time.perf_counter()
        original_advance()
        # A heavier frame, as presenting a large window costs (up to about 35 ms at
        # 3440x1440): busy, as drawing is.
        until = time.perf_counter() + frame_load / 1000
        while time.perf_counter() < until:
            pass
        frames.append((entry - started, (entry - deadline) * 1000, (time.perf_counter() - entry) * 1000))

    scene.advance_animation = advance

    original_spare = scene.use_spare_time

    def use_spare_time():
        deadline = scene.next_animation_at
        entry = time.perf_counter()
        count = len(steps)
        original_spare()
        end = time.perf_counter()
        spare.append((entry - started, (end - entry) * 1000, (end - deadline) * 1000, len(steps) > count))

    scene.use_spare_time = use_spare_time

    original_step = level_preparation.NextLevel.step

    def step(prepared):
        frame = getattr(prepared._steps, 'gi_frame', None)
        before = frame.f_lineno if frame is not None and frame.f_lasti >= 0 else 'start'
        entry = time.perf_counter()
        taken = original_step(prepared)
        duration = (time.perf_counter() - entry) * 1000
        frame = getattr(prepared._steps, 'gi_frame', None)
        after = frame.f_lineno if frame is not None else 'end'
        if taken:
            steps.append((entry - started, prepared.number, f'{before}->{after}', duration))
        return taken

    changes = []

    def change(kind, act):
        # The room change or level change, timed, and the frames that follow it.
        entry = time.perf_counter()
        act()
        changes.append((kind, entry - started, (time.perf_counter() - entry) * 1000, len(frames)))

    def next_room():
        terrain, room = scene.level_map, scene.room_id
        near = next((terrain.neighbor(room, way) for way in ('right', 'left')
                     if terrain.neighbor(room, way) is not None), None)
        if near is not None:
            change('room', lambda: scene.jump_to_room(near, 1, 200, 1))

    def next_level():
        change('level', lambda: scene.load_level(level + 1))
        if getattr(scene, 'opening', None) is not None:
            scene.opening.active = False

    if enter:
        # A room next door half way through, the next level a second before the end.
        root.after(int((warmup + seconds / 2) * 1000), next_room)
        root.after(int((warmup + seconds - 1) * 1000), next_level)

    poster = None
    for key in range(12):
        root.bind(f'<KeyPress-F{13 + key}>', lambda event, key=key: received.append((key, time.perf_counter())))
    with patch.object(level_preparation.NextLevel, 'step', step):
        if keys:
            poster = KeyPoster(root.winfo_id(), received)
            root.after(int(warmup * 1000), poster.start)
        root.after(int((warmup + seconds) * 1000), root.quit)
        root.mainloop()
    if poster is not None:
        poster.stop.set()
        poster.join()
        # Whatever was posted but not yet delivered is delivered now and counted.
        end = time.perf_counter() + 0.3
        while time.perf_counter() < end:
            root.update()
    prepared = scene.next_level
    result = {
        'frame_load': frame_load,
        'changes': [(kind, at, cost, [f[2] for f in frames[index:index + 3]]) for kind, at, cost, index in changes],
        'level': level, 'ambience': ambience, 'seconds': seconds,
        'prepared_done': bool(prepared is not None and prepared.done),
        'frames': frames, 'spare': spare, 'steps': steps,
        'keys': matched_keys(poster.sent if poster else [], received, started),
        'keys_sent': len(poster.sent) if poster else 0, 'keys_received': len(received),
        'blocked': dict(sorted((poster.blocked if poster else {}).items(), key=lambda item: -item[1])),
    }
    result['scene'] = scene
    return result


def report(result, out=sys.stdout):
    steps = result['steps']
    window = (steps[0][0], steps[-1][0] + steps[-1][3] / 1000 + 0.2) if steps else None

    def during(t):
        return window is not None and window[0] <= t <= window[1]

    print(f"level {result['level']} ambience={'on' if result['ambience'] else 'off'} "
          f"{result['seconds']} s; next level ready: {result['prepared_done']}", file=out)
    if steps:
        total = sum(step[3] for step in steps)
        print(f"  NextLevel({steps[0][1]}) steps: {len(steps)}, total {total:.1f} ms, "
              f"over {window[1] - window[0]:.2f} s", file=out)
        for _, _, stage, duration in steps:
            print(f"    {stage:>10}  {duration:6.1f} ms", file=out)
    frames = [f for f in result['frames'][2:] if f[0] <= result['seconds']]
    for label, chosen in (('during preparation', [f for f in frames if during(f[0])]),
                          ('otherwise', [f for f in frames if not during(f[0])])):
        late = [f[1] for f in chosen]
        if not late:
            continue
        print(f"  frames {label}: {len(late)}; lateness {summary(late)}; "
              f">5 ms {sum(v > 5 for v in late)}, >10 ms {sum(v > 10 for v in late)}, "
              f">20 ms {sum(v > 20 for v in late)}; frame work {summary([f[2] for f in chosen])}", file=out)
    for at, late, work in frames:
        if late > 5:
            before = [s for s in result['spare'] if s[0] <= at][-1:]
            cause = (f"after a spare-time call of {before[0][1]:.1f} ms"
                     f"{' (a preparation step)' if before[0][3] else ''}" if before else '')
            print(f"    frame at {at:.2f} s ran {late:.1f} ms late {cause}", file=out)
    ahead = [s[1] for s in result['spare'] if not s[3] and s[1] > 1]
    if ahead:
        print(f"  other spare-time work (rooms read ahead): {summary(ahead)}", file=out)
    for kind, at, cost, after in result.get('changes', ()):
        print(f"  {kind} change at {at:.2f} s: {cost:.1f} ms, then frames of "
              f"{', '.join(f'{work:.1f}' for work in after)} ms", file=out)
    overruns = [s[2] for s in result['spare'] if s[2] > 0]
    print(f"  spare-time calls: {len(result['spare'])}, past the frame deadline: {len(overruns)} "
          f"(by {summary(overruns)}); longest call {max((s[1] for s in result['spare']), default=0):.1f} ms",
          file=out)
    keys = result['keys']
    for label, chosen in (('during preparation', [k[1] for k in keys if during(k[0])]),
                          ('otherwise', [k[1] for k in keys if not during(k[0])])):
        if chosen:
            print(f"  key delay {label}: {summary(chosen)}; >10 ms {sum(v > 10 for v in chosen)}, "
                  f">20 ms {sum(v > 20 for v in chosen)}", file=out)
    gaps = [(a[0], b[0] - a[0]) for a, b in zip(result['frames'], result['frames'][1:]) if b[0] - a[0] > 0.15]
    for at, gap in gaps[:10]:
        print(f"    no frame for {gap * 1000:.0f} ms after {at:.2f} s", file=out)
    print(f"  frames in all: {len(result['frames'])}", file=out)
    for where, count in list(result['blocked'].items())[:8]:
        print(f"  a key waited while the game was in ({count} samples of 2 ms): {where}", file=out)
    if result['keys_sent'] != result['keys_received']:
        print(f"  keys sent {result['keys_sent']}, received {result['keys_received']}", file=out)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--level', type=int, default=1)
    parser.add_argument('--seconds', type=float, default=8)
    parser.add_argument('--no-ambience', action='store_true')
    parser.add_argument('--no-keys', action='store_true')
    parser.add_argument('--frame-load', type=float, default=0.0,
                        help='ms of extra work in every frame, as a large window costs to present')
    parser.add_argument('--enter', action='store_true',
                        help='walk into a room next door half way through, and into the next level near the end')
    parser.add_argument('--no-pads', action='store_true', help='leave the SDL controller thread out')
    parser.add_argument('--json')
    args = parser.parse_args(argv)
    os.environ.setdefault('POP2_USER_DATA', tempfile.mkdtemp(prefix='pop2-probe-'))
    result = run(args.level, args.seconds, not args.no_ambience, keys=not args.no_keys, pads=not args.no_pads,
                 frame_load=args.frame_load, enter=args.enter)
    result.pop('scene').root.destroy()
    report(result)
    if args.json:
        with open(args.json, 'w', encoding='utf-8') as file:
            json.dump(result, file)


if __name__ == '__main__':
    main()
