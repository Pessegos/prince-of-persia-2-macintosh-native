"""Exercise the actual local line protocol without a desktop timer."""

from pathlib import Path
import socket
from threading import Event, Thread
import unittest
from unittest.mock import patch
from xml.etree import ElementTree

from pop2.campaign_timer import CampaignTimer
from pop2.livesplit import LiveSplit, game_time
from tests.test_hall_integration import HallWindow


class Server:
    def __init__(self, case, *, phase='NotRunning', count=14):
        self.socket = socket.socket()
        self.socket.bind(('127.0.0.1', 0))
        self.socket.listen()
        case.addCleanup(self.socket.close)
        self.port = self.socket.getsockname()[1]
        self.commands = []
        self.splits = []
        self.received = Event()
        self.phase, self.count = phase, count
        self.attempt = 1
        self.time = None
        self.worker = Thread(target=self.run, daemon=True)
        self.worker.start()

    def run(self):
        with self.socket.accept()[0] as conn, conn.makefile('rb') as lines:
            for raw in lines:
                command = raw.strip().decode()
                self.commands.append(command)
                if command.startswith('get'):
                    value = {'getcurrenttimerphase': self.phase, 'getsplitindex': len(self.splits),
                             'getattemptcount': self.attempt}[command]
                    conn.sendall(f'{value}\r\n'.encode())
                elif command == 'starttimer':
                    self.phase = 'Running'
                    self.attempt += 1
                elif command.startswith('setgametime '):
                    self.time = command.split()[1]
                    if self.time != game_time(0):
                        self.received.set()
                elif command == 'split':
                    self.splits.append(self.time)
                    if len(self.splits) == self.count:
                        self.phase = 'Ended'
                elif command == 'reset':
                    self.phase = 'NotRunning'


def advance(link, run, n=1, ms=83):
    link.play(run, n, run.advance(n, ms))


class LiveSplitTests(unittest.TestCase):
    def setUp(self):
        self.run_clock = CampaignTimer()

    def connect(self, **kw):
        self.server = Server(self, **kw)
        self.link = LiveSplit(True, port=self.server.port)
        self.addCleanup(self.link.stop)
        advance(self.link, self.run_clock)

    def done(self):
        self.link.feed.thread.join(3)
        self.server.worker.join(3)
        self.assertFalse(self.link.feed.thread.is_alive())
        self.assertFalse(self.server.worker.is_alive())

    def test_exact_fractions_and_template(self):
        self.assertEqual(game_time(5), '00:00:00.0833333')
        self.assertEqual(game_time(10), '00:00:00.1666667')
        self.assertEqual(game_time(219660), '01:01:01.0000000')
        xml = ElementTree.parse(Path(__file__).parents[1] / 'docs' / 'PoP2-Mac.lss')
        self.assertEqual([el.text for el in xml.findall('Segments/Segment/Name')],
                         [f'Level {n}' for n in range(1, 15)])

    def test_only_on_a_new_unassisted_run(self):
        with patch('pop2.livesplit._Feed') as worker:
            link = LiveSplit()
            advance(link, self.run_clock)
            link.toggle()
            advance(link, self.run_clock)
            advance(link, CampaignTimer(loads=1))
            advance(link, CampaignTimer(partial=True))
            advance(link, CampaignTimer(assisted=True))
            advance(link, CampaignTimer(), 2)
            worker.assert_not_called()

    def test_cumulative_time_and_each_exit_once_while_frames_are_coalesced(self):
        self.connect()
        run = self.run_clock
        expected = []
        for n in range(1, 15):
            for _ in range(20):
                advance(self.link, run, n, 100)
            run.restart(n, died=True)
            advance(self.link, run, n)
            expected.append(game_time(run.total.ticks))
            self.link.complete(run, n)
            self.link.complete(run, n)
        self.link.stop()
        self.done()
        self.assertEqual(self.server.splits, expected)
        self.assertEqual(self.server.commands.count('starttimer'), 1)
        self.assertEqual(self.server.commands.count('pausegametime'), 1)
        self.assertNotIn('reset', self.server.commands)
        self.assertEqual(self.server.phase, 'Ended')

    def test_an_existing_timer_receives_only_a_query(self):
        self.connect(phase='Running')
        self.done()
        self.assertEqual(self.server.commands, ['getcurrenttimerphase'])
        self.assertIn('Reset', self.link.hint[0])

    def test_a_manual_restart_even_on_the_same_segment_breaks_ownership(self):
        self.connect()
        self.assertTrue(self.server.received.wait(3))
        self.server.attempt += 1
        self.link.stop()
        self.done()
        self.assertNotIn('reset', self.server.commands)

    def test_an_interrupted_owned_run_resets_on_disable(self):
        self.connect()
        self.assertTrue(self.server.received.wait(3))
        self.link.toggle()
        self.done()
        self.assertEqual(self.server.commands[-1], 'reset')
        self.assertFalse(self.link.enabled)

    def test_a_short_layout_ends_without_reset_or_restarting(self):
        self.connect(count=1)
        self.link.complete(self.run_clock, 1)
        self.done()
        self.assertIn('14 splits', self.link.hint[0])
        self.assertEqual(self.server.commands.count('split'), 1)
        self.assertNotIn('reset', self.server.commands)

    def test_connection_failure_never_blocks_or_retries_a_partial_game(self):
        with patch('pop2.livesplit.socket.create_connection', side_effect=OSError) as connect:
            link = LiveSplit(True)
            advance(link, self.run_clock)
            link.feed.thread.join(3)
            advance(link, self.run_clock)
            self.assertIn('unavailable', link.hint[0])
            connect.assert_called_once_with(('127.0.0.1', 16834), timeout=0.5)


class LiveSplitGameTests(HallWindow, unittest.TestCase):
    def test_independent_toggle_and_beach_handoff(self):
        scene = self.scene
        self.key('h', 0x20000)
        self.click('speedrun')
        self.key('Right')
        self.assertEqual(scene.game_menu.hall_page.speed.focus, 'livesplit')
        with patch('pop2.window_controls.remember') as save:
            self.key('Return')
            save.assert_called_once_with(livesplit=True)
        self.assertFalse(scene.speedrun.enabled)
        self.assertTrue(scene.livesplit.enabled)
        self.key('Escape')
        self.key('Escape')
        scene.load_level(2)
        with patch.object(scene.livesplit, 'complete') as complete:
            scene.load_level(3)
            complete.assert_called_once_with(scene.game.campaign, 2)
