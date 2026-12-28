"""Private export worker. No window, live mixer, input handling or campaign writes."""

from collections import deque
import errno
import json
import os
from pathlib import Path
import sys
from threading import Condition, Thread
import time

from pop2.clip_filters import FilterError
from pop2.clip_settings import Settings
from pop2.clip_video import Cancelled, Clip, StoryError
from pop2.game_session import GameResources
from pop2.ghost_files import FILE_LIMIT
from pop2.video_jobs import identity, thaw


class Changed(Exception):
    pass


class Renderer:
    def __init__(self):
        self.lock = Condition()
        self.pending = deque()
        self.closing = self.playing = False
        self.current = self.cancelled = None
        self.paused = set()
        self.resources = None

    def send(self, number, status, **info):
        with self.lock:
            if not self.closing:
                try:
                    print('video', json.dumps(dict(number=number, status=status, **info)), flush=True)
                except OSError:
                    pass

    def receive(self, message, data):
        number = message.get('number')
        with self.lock:
            op = message['op']
            if op == 'export':
                self.pending.append((message, data))
            elif op == 'cancel':
                if number == self.current:
                    self.cancelled = number
                else:
                    self.pending = deque(item for item in self.pending if item[0]['number'] != number)
                    self.paused.discard(number)
                    self.send(number, 'cancelled')
            elif op == 'pause':
                (self.paused.add if message['value'] else self.paused.discard)(number)
            elif op == 'playing':
                self.playing = message['value']
            self.lock.notify_all()

    def finish(self, keep):
        with self.lock:
            self.closing = True
            self.playing = False
            self.paused.clear()
            if not keep:
                self.pending.clear()
                self.cancelled = self.current
            self.lock.notify_all()

    def control(self, throttle=False):
        with self.lock:
            # Give the game extra headroom while it is actually drawing a run.
            if throttle and self.playing:
                self.lock.wait(.004)
            if self.current in self.paused:
                since = time.monotonic()
                self.lock.wait_for(lambda: self.current not in self.paused or self.current == self.cancelled)
                self.started += time.monotonic() - since
            if self.current == self.cancelled:
                raise Cancelled

    def report(self, name):
        # A retry starts at zero and must not inherit the failed device's ETA.
        self.encoder = name
        self.started = time.monotonic()
        self.updated = 0
        self.progress(0)

    def progress(self, fraction):
        self.control(throttle=0 < fraction < 1)
        now = time.monotonic()
        if now - self.updated >= .2:
            self.updated = now
            elapsed = now - self.started
            remaining = None
            if fraction > .005 and elapsed >= 2:
                remaining = max(1, round(elapsed * (1 - fraction) / fraction))
            self.send(self.current, 'working', percent=min(99, int(fraction * 100)),
                      encoder=self.encoder, remaining=remaining)

    def export(self, message, raw):
        path = Path(message['destination'])

        def unchanged():
            self.control()
            if identity(path) != message['identity']:
                raise Changed

        self.report('Preparing')
        unchanged()
        if self.resources is None:
            self.resources = GameResources.load()
        track = thaw(raw, message.get('history'), self.resources, self.control)
        clip = Clip(track, self.resources, message['start'], message['stop'], message['ambience'],
                    Settings.parse(message['settings']), message['full'], message.get('shader_path', ''),
                    message.get('story', ''))
        if path.suffix.lower() == '.avi':
            self.report('AVI')
        return clip.export(path, progress=self.progress, report=self.report, before_replace=unchanged,
                           on_duration=lambda total: self.send(self.current, 'working', total=total))

    def run(self):
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.pending or self.closing)
                if not self.pending:
                    return
                message, data = self.pending.popleft()
                self.current = message['number']
            try:
                missing = self.export(message, data)
            except Changed:
                self.send(self.current, 'conflict')
            except Cancelled:
                self.send(self.current, 'cancelled')
            except StoryError:
                self.send(self.current, 'story_failed')
            except FilterError as error:
                status = {'changed': 'shader_changed', 'missing': 'shader_changed',
                          'size': 'filter_size'}.get(str(error), 'filter_failed')
                self.send(self.current, status)
            except OSError as error:
                self.send(self.current, 'space' if error.errno == errno.ENOSPC else 'failed')
            except Exception:
                # This is the boundary of an isolated job. Any error here
                # (including a missing system library) must unblock the queue.
                self.send(self.current, 'failed')
            else:
                try:
                    size = Path(message['destination']).stat().st_size
                except OSError:
                    size = None  # The player may already have moved the file.
                self.send(self.current, 'partial' if missing else 'saved', percent=100, byte_count=size)
            finally:
                del data
                with self.lock:
                    self.paused.discard(self.current)
                    self.current = None


def main():
    stream = sys.stdin.buffer
    if sys.platform == 'win32':
        # This process owns the control channel. A Windows spawn can
        # otherwise try to initialise stdin from the same pipe while
        # readline below is waiting for the next game command. This hangs
        # the Slang child before it can even compile the first shader.
        # Clear only the Win32 default for children, leaving our Python
        # stream open. FFmpeg always has its own explicit stdin pipe.
        import ctypes

        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.SetStdHandle.argtypes = [ctypes.c_ulong, ctypes.c_void_p]
        if not kernel.SetStdHandle(-10, None):  # STD_INPUT_HANDLE
            raise ctypes.WinError(ctypes.get_last_error())
    if hasattr(os, 'nice'):
        try:
            os.nice(7)
        except OSError:
            pass
    worker = Renderer()
    thread = Thread(target=worker.run, name='Replay video')
    thread.start()
    keep = False
    try:
        # Only the parent sends commands. Never unpickle objects, import
        # replay code or accept FFmpeg arguments from a recording.
        while line := stream.readline(131072):
            message = json.loads(line)
            if message['op'] == 'finish':
                keep = bool(message['keep'])
                break
            if message['op'] == 'check':
                # The signed import interpreter lacks Tk. Check the game
                # interpreter and reader even before the first import.
                import tkinter
                from pop2.ghost_pictures import ReplayPictures

                painter = ReplayPictures
                if message.get('imported'):
                    # Projection loads the imported combat tables at import time.
                    from pop2.ghost_projection import Projection

                    painter = Projection
                worker.send(0, 'ready', painter=painter.__name__, tk=tkinter.TkVersion)
                continue
            size = message['size']
            if not 0 <= size <= (2 if message.get('history') else 1) * FILE_LIMIT:
                break
            data = stream.read(size)
            if len(data) != size:
                break
            worker.receive(message, data)
            del data
    finally:
        worker.finish(keep)
        thread.join()


if __name__ == '__main__':
    main()
