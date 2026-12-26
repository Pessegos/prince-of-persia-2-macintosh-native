"""Opt-in local LiveSplit TCP client. Gameplay never waits for the server."""

from collections import deque
from select import select
import socket
from threading import Condition, Thread

from pop2.campaign_timer import CAMPAIGN_LEVELS, TICKS_PER_SECOND


_PORT = 16834
_LAST = CAMPAIGN_LEVELS[-1]
_HINT = 'Start the TCP server in LiveSplit.'
_READY = 'Ready for a new run from level 1.'
_CHANGED = 'Timer changed. Sync stopped.'
_LAYOUT = 'Open a set of 14 splits in LiveSplit.'


def game_time(ticks):
    seconds, fraction = divmod(ticks, TICKS_PER_SECOND)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    # LiveSplit uses 100 ns units. Round the cumulative reading once.
    decimal = (fraction * 10_000_000 + TICKS_PER_SECOND // 2) // TICKS_PER_SECOND
    return f'{hours:02}:{minutes:02}:{seconds:02}.{decimal:07}'


class _Stopped(Exception):
    pass


class _Timer:
    """Use the line protocol supported by the built-in server in 1.8.37."""

    def __init__(self, sock, reader):
        self.socket = sock
        self.reader = reader
        self.attempt = None
        self.index = 0

    def send(self, *commands):
        self.socket.sendall(('\r\n'.join(commands) + '\r\n').encode('ascii'))

    def reply(self):
        line = self.reader.readline(80)
        if not line.endswith(b'\n'):
            raise OSError('LiveSplit disconnected')
        return line.strip().decode('ascii')

    def check(self, *, ending=False):
        self.send('getcurrenttimerphase', 'getattemptcount', 'getsplitindex')
        phase, attempt, index = self.reply(), self.reply(), self.reply()
        if not attempt.isdecimal() or self.attempt not in (None, attempt):
            raise _Stopped(_CHANGED)
        if ending:
            if phase != 'Ended':
                raise _Stopped(_LAYOUT)
        elif phase == 'Ended':
            raise _Stopped(_LAYOUT)
        elif phase != 'Running' or index != str(self.index):
            raise _Stopped(_CHANGED)
        self.attempt = attempt

    def wait_for_idle(self):
        self.send('getcurrenttimerphase')
        # LiveSplit 1.8 starts its reader before subscribing to messages. A
        # command sent just after connect can disappear. Retry only the query.
        # A numeric marker also drains a delayed first answer unambiguously.
        if not select([self.socket], [], [], 0.1)[0]:
            self.send('getattemptcount', 'getcurrenttimerphase')
            marker = self.reply()
            if marker == 'NotRunning':
                marker = self.reply()
            if not marker.isdecimal():
                raise _Stopped('Reset LiveSplit before a new run.')
        if self.reply() != 'NotRunning':
            raise _Stopped('Reset LiveSplit before a new run.')

    def start(self):
        self.send('starttimer')
        self.check()
        self.send('pausegametime', 'setgametime ' + game_time(0))

    def advance(self, ticks, split):
        # If someone reset, paused or split manually, leave their timer alone.
        self.check()
        command = 'setgametime ' + game_time(ticks)
        if split:
            self.send(command, 'split')
            self.index += 1
            self.check(ending=self.index == _LAST)
        else:
            self.send(command)


class _Feed:
    """One bounded mailbox per run. Coalesce ordinary poses, never a split."""

    def __init__(self, port, previous):
        self.port = port
        self.pending = deque()
        self.condition = Condition()
        self.status = 'Connecting to LiveSplit...'
        self.aborted = False
        self.thread = Thread(target=self._serve, args=(previous,), name='LiveSplit', daemon=True)
        self.thread.start()

    def post(self, ticks, split=False):
        with self.condition:
            if self.pending and not self.pending[-1][1]:
                self.pending.pop()
            self.pending.append((ticks, split))
            self.condition.notify()

    def abort(self):
        with self.condition:
            self.aborted = True
            self.condition.notify()

    def _serve(self, previous):
        try:
            if previous is not None:
                previous.join(timeout=1)
                if previous.is_alive():
                    raise _Stopped('Previous timer is still closing.')
            if self.aborted:
                return
            with socket.create_connection(('127.0.0.1', self.port), timeout=0.5) as conn:
                conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                with conn.makefile('rb') as reader:
                    self._stream(_Timer(conn, reader))
        except _Stopped as error:
            self.status = str(error)
        except (OSError, ValueError):
            self.status = 'LiveSplit server unavailable.'

    def _stream(self, timer):
        timer.wait_for_idle()
        if self.aborted:
            return
        timer.start()
        self.status = 'Sending game time to LiveSplit.'
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.aborted or self.pending)
                if self.aborted:
                    break
                ticks, split = self.pending.popleft()
            timer.advance(ticks, split)
            if timer.index == _LAST:
                self.status = 'All 14 splits sent.'
                return
        timer.check()
        timer.send('reset')


class LiveSplit:
    def __init__(self, enabled=False, *, port=_PORT):
        self.enabled = enabled
        self.port = port
        self.feed = None
        self.run = None
        self.through = 0

    @property
    def hint(self):
        if not self.enabled:
            return 'Send 14 splits on a new run.', _HINT
        status = self.feed.status if self.feed and not self.feed.aborted else _READY
        return status, _HINT if 'unavailable' in status else 'Use Game Time and 14 splits.'

    def toggle(self):
        self.enabled = not self.enabled
        if not self.enabled:
            self.stop()

    def stop(self):
        if self.run is not None:
            self.feed.abort()
        self.run = None

    def play(self, run, number, duration):
        if not self.enabled:
            return
        if run.assisted or run.partial or run.loads:
            self.stop()
            return
        ticks = run.total.ticks
        if run is not self.run:
            self.stop()
            if number != 1 or ticks != duration:
                return
            previous = self.feed.thread if self.feed else None
            try:
                self.feed = _Feed(self.port, previous)
            except RuntimeError:
                return
            self.run, self.through = run, 0
        if number != self.through + 1:
            self.stop()
            return
        self.feed.post(ticks)

    def complete(self, run, number):
        if run is not self.run or number != self.through + 1:
            return
        if run.assisted or run.partial or run.loads:
            self.stop()
            return
        self.through = number
        self.feed.post(run.total.ticks, split=True)
        if number == _LAST:
            # The next intro must never reset a completed time.
            self.run = None
