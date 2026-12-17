"""Local Discord RPC only. No account login, SDK, network API or saved tokens.

One background thread owns the pipe and its event loop. The UI replaces one
immutable-by-convention activity, never queues stale history for reconnection.
"""

import asyncio
import json
import os
from pathlib import Path
import struct
import sys
import threading
import time

# Public client ID assigned to the port in Discord's Developer Portal.
APPLICATION_ID = '1582911501537116182'
HEADER = struct.Struct('<II')
HANDSHAKE, FRAME, CLOSE, PING, PONG = range(5)
TIMEOUT = 5
UPDATE_INTERVAL = 5
RETRY = 12


def application_id():
    value = os.environ.get('POP2_DISCORD_APP_ID', APPLICATION_ID).strip()
    return value if value.isascii() and value.isdigit() and 16 <= len(value) <= 20 else ''


def endpoints():
    if sys.platform == 'win32':
        for index in range(10):
            yield rf'\\?\pipe\discord-ipc-{index}'
        return
    folders = [os.environ.get(name) for name in ('XDG_RUNTIME_DIR', 'TMPDIR', 'TMP', 'TEMP')]
    for folder in dict.fromkeys([*folders, '/tmp']):
        if not folder or not os.path.isabs(folder):
            continue
        for directory in ('', 'app/com.discordapp.Discord', 'snap.discord'):
            for index in range(10):
                path = Path(folder, directory, f'discord-ipc-{index}')
                try:
                    if path.is_socket() and path.stat().st_uid == os.getuid():
                        yield str(path)
                except OSError:
                    continue


async def open_endpoint(address):
    if sys.platform != 'win32':
        return await asyncio.open_unix_connection(address)
    loop = asyncio.get_running_loop()
    reader = asyncio.StreamReader()
    protocol = asyncio.StreamReaderProtocol(reader)
    transport, _ = await loop.create_pipe_connection(lambda: protocol, address)
    return reader, asyncio.StreamWriter(transport, protocol, reader, loop)


async def connect():
    for address in endpoints():
        try:
            return await asyncio.wait_for(open_endpoint(address), 0.4)
        except (OSError, asyncio.TimeoutError):
            continue
    raise ConnectionError('Discord unavailable')


async def write_frame(writer, opcode, data):
    raw = json.dumps(data, separators=(',', ':')).encode('utf-8')
    writer.write(HEADER.pack(opcode, len(raw)) + raw)
    await asyncio.wait_for(writer.drain(), TIMEOUT)


async def read_frame(reader):
    opcode, length = HEADER.unpack(await reader.readexactly(HEADER.size))
    if length > 1024 * 1024 or opcode == CLOSE:
        raise ConnectionError('Discord closed the pipe or sent an invalid frame')
    data = json.loads(await reader.readexactly(length))
    if not isinstance(data, dict):
        raise ValueError('Invalid Discord message')
    return opcode, data


async def receive(reader, writer):
    while True:
        opcode, data = await read_frame(reader)
        if opcode == PING:
            await write_frame(writer, PONG, data)
        elif opcode == FRAME:
            if data.get('evt') == 'ERROR':
                raise ValueError('Discord rejected the activity')
            return data


async def publish(writer, activity):
    nonce = str(time.monotonic_ns())
    await write_frame(writer, FRAME, {'cmd': 'SET_ACTIVITY', 'nonce': nonce,
                                      'args': {'pid': os.getpid(), 'activity': activity}})
    return nonce


class DiscordIPC:
    def __init__(self, client_id):
        self.client_id = client_id
        self.status = 'Waiting for Discord'
        self.latest = None
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self.run, name='Discord Rich Presence', daemon=True)

    def start(self, activity):
        self.latest = activity
        self.thread.start()

    def stop(self):
        self.closed.set()
        self.latest = None

    def run(self):
        asyncio.run(self.retry())

    async def retry(self):
        while not self.closed.is_set():
            try:
                reader, writer = await connect()
                try:
                    if not self.closed.is_set():
                        await self.session(reader, writer)
                finally:
                    writer.close()
                    await asyncio.wait_for(writer.wait_closed(), 1)
            except ValueError:
                self.status = 'Discord rejected update'
            except (OSError, EOFError, asyncio.TimeoutError):
                self.status = 'Waiting for Discord'
            if not self.closed.is_set():
                # This is the pipe's dedicated thread, never the game or Tk.
                self.closed.wait(RETRY)

    async def session(self, reader, writer):
        await write_frame(writer, HANDSHAKE, {'v': 1, 'client_id': self.client_id})
        hello = await asyncio.wait_for(receive(reader, writer), TIMEOUT)
        if hello.get('evt') != 'READY':
            raise ValueError('Discord handshake failed')
        sent = pending = None
        last = 0
        message = asyncio.create_task(receive(reader, writer))
        try:
            while not self.closed.is_set():
                now = time.monotonic()
                # Downgrading to Basic must promptly remove the previous detail.
                current = self.latest
                basic = sent is not None and current is not None and 'details' in sent and 'details' not in current
                if pending and now - last > TIMEOUT:
                    raise ConnectionError('Discord did not acknowledge the update')
                if current is not None and current != sent and (
                        sent is None or basic or (not pending and now - last >= UPDATE_INTERVAL)):
                    pending = await publish(writer, current)
                    sent, last = current, now
                done, _ = await asyncio.wait([message], timeout=0.2)
                if done:
                    reply = message.result()
                    if pending and reply.get('nonce') == pending:
                        self.status = 'Connected to Discord'
                        pending = None
                    message = asyncio.create_task(receive(reader, writer))
            if sent is not None:
                await publish(writer, None)
        finally:
            message.cancel()
            await asyncio.gather(message, return_exceptions=True)
