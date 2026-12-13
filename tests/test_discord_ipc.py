"""Talk to a private, temporary pipe. Never connect to a real Discord client."""

import asyncio
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

from pop2 import discord_ipc as ipc


class SettingsTests(unittest.TestCase):
    def test_only_a_public_numeric_id_is_accepted(self):
        for value in ('', 'discord', '1', '12345678901234567.hello', '1' * 24, '９' * 18):
            with patch.dict(os.environ, POP2_DISCORD_APP_ID=value):
                self.assertEqual(ipc.application_id(), '')
        with patch.dict(os.environ, POP2_DISCORD_APP_ID=' 123456789012345678 '):
            self.assertEqual(ipc.application_id(), '123456789012345678')

    def test_windows_endpoints(self):
        with patch.object(ipc.sys, 'platform', 'win32'):
            self.assertEqual(list(ipc.endpoints()), [rf'\\?\pipe\discord-ipc-{i}' for i in range(10)])

    @unittest.skipIf(sys.platform == 'win32', 'Unix socket paths')
    def test_unix_discovery_ignores_regular_files_and_finds_sandboxed_socket(self):
        import socket

        with tempfile.TemporaryDirectory(dir='/tmp') as folder:
            (Path(folder) / 'discord-ipc-0').touch()
            nested = Path(folder) / 'app' / 'com.discordapp.Discord' / 'discord-ipc-4'
            nested.parent.mkdir(parents=True)
            with socket.socket(socket.AF_UNIX) as server, patch.dict(os.environ, XDG_RUNTIME_DIR=folder):
                server.bind(str(nested))
                self.assertEqual(next(ipc.endpoints()), str(nested))


class WireTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.incoming = asyncio.Queue()
        self.writers = []
        loop = asyncio.get_running_loop()

        def accepted(reader, writer):
            self.writers.append(writer)
            self.incoming.put_nowait((reader, writer))

        if sys.platform == 'win32':
            self.address = rf'\\?\pipe\pop2-presence-test-{uuid.uuid4().hex}'
            servers = await loop.start_serving_pipe(
                lambda: asyncio.StreamReaderProtocol(asyncio.StreamReader(), accepted), self.address)
            for server in servers:
                self.addCleanup(server.close)
        else:
            directory = tempfile.TemporaryDirectory()
            self.addCleanup(directory.cleanup)
            self.address = str(Path(directory.name) / 'discord-ipc-7')
            server = await asyncio.start_unix_server(accepted, self.address)
            self.addCleanup(server.close)

        for name, value in (('endpoints', lambda: [self.address]), ('RETRY', 0.1)):
            patcher = patch.object(ipc, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.client = ipc.DiscordIPC('123456789012345678')

    async def asyncTearDown(self):
        self.client.stop()
        for writer in self.writers:
            writer.close()
        if self.client.thread.ident is not None:
            await asyncio.to_thread(self.client.thread.join, 3)
            self.assertFalse(self.client.thread.is_alive())

    async def packet(self):
        op, size = struct.unpack('<II', await asyncio.wait_for(self.reader.readexactly(8), 3))
        data = json.loads(await asyncio.wait_for(self.reader.readexactly(size), 3))
        return op, data

    async def send(self, op, data):
        raw = json.dumps(data).encode()
        # A partial header and a separate body must still make a single frame.
        header = struct.pack('<II', op, len(raw))
        for piece in (header[:4], header[4:], raw):
            self.writer.write(piece)
            await self.writer.drain()
            await asyncio.sleep(.01)

    async def handshake(self):
        self.reader, self.writer = await asyncio.wait_for(self.incoming.get(), 4)
        self.assertEqual(await self.packet(), (0, {'v': 1, 'client_id': self.client.client_id}))
        await self.send(3, {'challenge': 15})
        self.assertEqual(await self.packet(), (4, {'challenge': 15}))
        await self.send(1, {'cmd': 'DISPATCH', 'evt': 'READY'})

    async def check_update(self, expected):
        opcode, payload = await self.packet()
        self.assertEqual((opcode, payload['cmd']), (1, 'SET_ACTIVITY'))
        self.assertEqual(payload['args'], {'pid': os.getpid(), 'activity': expected})
        if expected is not None:
            await self.send(1, {'cmd': 'SET_ACTIVITY', 'nonce': payload['nonce']})

    async def test_real_transport_partial_reads_privacy_clear_and_reconnect(self):
        detailed = {'details': 'Level 1', 'type': 0}
        basic = {'type': 0}
        self.client.start(detailed)
        await self.handshake()
        await self.check_update(detailed)
        self.client.latest = {'details': 'Too brief to publish'}
        await asyncio.sleep(.25)
        self.client.latest = basic
        await self.check_update(basic)
        # A restarted Discord sees only the latest privacy setting.
        self.writer.close()
        await self.handshake()
        await self.check_update(basic)
        await asyncio.sleep(.1)
        self.assertEqual(self.client.status, 'Connected to Discord')
        self.client.stop()
        await self.check_update(None)

    async def test_bad_reply_does_not_stop_reconnection(self):
        self.client.start({'type': 0})
        await self.handshake()
        await self.packet()
        await self.send(1, {'evt': 'ERROR', 'data': {'message': 'Invalid client'}})
        await self.handshake()
        await self.check_update({'type': 0})
        self.client.stop()
        await self.check_update(None)

    async def test_start_disconnected_and_publish_only_latest_on_launch(self):
        with patch.object(ipc, 'endpoints', return_value=[]) as missing:
            self.client.start({'details': 'Old'})
            for _ in range(100):
                if missing.called:
                    break
                await asyncio.sleep(.01)
            self.assertTrue(missing.called)
            self.client.latest = {'details': 'Now'}
        await self.handshake()
        await self.check_update({'details': 'Now'})
        self.client.stop()
        await self.check_update(None)

    async def test_reject_oversized_frame_before_reading_the_body(self):
        stream = asyncio.StreamReader()
        stream.feed_data(struct.pack('<II', 1, 0xffffffff))
        with self.assertRaises(ConnectionError):
            await ipc.read_frame(stream)
