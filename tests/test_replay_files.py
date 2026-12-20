"""Exchanging recordings across independent profiles, without original assets."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
import zlib

from pop2 import ghost_files as files, replay_files as replay
from pop2.ghost_bookmarks import Bookmarks
from pop2.ghost_highlights import Highlights
from pop2.ghost_stage import LENGTH
from pop2.ghost_track import Track
from pop2.hall_history import Finish, ranking
from pop2.hall_of_fame import record_finish
from tests.test_ghost_track import TestResources, pose, run_for, segment
from tests.test_hall_history import finish


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / 'one' / 'hall.json'
        self.dest = root / 'two' / 'hall.json'
        self.file = root / 'holiday.p2r'
        self.resources = TestResources()
        self.track = Track()
        for n in range(1, 15):
            segment(self.track, n, [pose(2), pose(3, duration=6, flags=1)], 2 if n == 7 else 1)
        self.win = Finish('André', replace(finish().victory, campaign=run_for(self.track)))
        self.assertTrue(files.save_finish(self.win, self.track, self.resources, self.source))
        self.private = files.directory(self.source) / (self.win.key + '.p2r')

    def export(self):
        replay.export_replay(self.win, self.file, self.resources, self.source)
        return self.file.read_bytes()

    def receive(self):
        return replay.import_replay(self.file, self.resources, self.dest)

    def test_round_trip_with_two_profiles_and_no_history(self):
        marks = Bookmarks(self.win.ticks, self.win, self.source)
        self.assertTrue(marks.change(17))
        before = self.export()
        self.assertEqual(self.private.read_bytes(), before[-self.private.stat().st_size:])
        self.assertNotIn(str(self.source.parent).encode(), before)
        self.assertNotIn(b'bookmarks', before)
        guest, added = self.receive()
        self.assertTrue(added)
        self.assertEqual(guest.to_record(), self.win.to_record())
        self.assertNotEqual(guest.key, self.win.key)
        self.assertEqual(replay.imported(self.dest), [guest])
        self.assertEqual(replay.lookup(guest.key, self.dest), guest)
        self.assertEqual(files.available(self.dest), set())
        self.assertFalse(self.dest.exists())
        self.assertEqual(self.receive(), (guest, False))
        self.file.unlink()
        self.private.unlink()
        track = files.read_finish(guest, self.resources, self.dest)
        self.assertIsNone(self.track.first_difference(track))
        self.assertEqual(track.levels[7].entry, 2)
        self.assertEqual(Bookmarks(guest.ticks, guest, self.dest).points, ())
        replay.export_replay(guest, self.file, self.resources, self.dest)
        self.assertEqual(self.file.read_bytes(), before)
        replay.remove_import(guest, self.dest)
        self.assertIsNone(replay.lookup(guest.key, self.dest))
        self.assertEqual(self.file.read_bytes(), before)

    def test_even_an_identical_victory_cannot_write_into_personal_files_or_highlights(self):
        self.export()
        self.dest = self.source
        record_finish(self.win, self.dest)
        original = self.private.read_bytes()
        local = Bookmarks(self.win.ticks, self.win, self.dest)
        self.assertTrue(local.change(1))
        guest, _ = self.receive()
        self.assertEqual(ranking([guest, self.win]), [self.win])
        with self.assertRaises(ValueError):
            record_finish(guest, self.dest)
        self.assertFalse(files.save_finish(guest, self.track, self.resources, self.dest))
        with self.assertRaises(ValueError):
            replay.remove_import(self.win, self.dest)
        timeline = Highlights(self.track, guest, history=[finish(self.win.name)], hall=self.dest)
        self.assertFalse(any(m.kind in ('gain', 'best') for m in timeline.events))
        self.assertTrue(timeline.bookmarks.change(2))
        self.assertEqual(self.receive(), (guest, False))
        self.assertEqual(Bookmarks(guest.ticks, guest, self.dest).points, (2,))
        self.assertEqual(local.read(), (1,))
        self.assertEqual(self.private.read_bytes(), original)
        replay.remove_import(guest, self.dest)
        self.assertTrue(self.private.exists())

    def test_old_solo_recording_is_not_upgraded_or_lost(self):
        track = Track()
        segment(track, 4, [pose(2)])
        self.win = Finish('Solo', replace(self.win.victory, campaign=run_for(track)))
        key = files.owner(self.win.to_record())
        data = zlib.decompress(files.encode(track, key, self.resources))
        old = zlib.compress(files.SOLO + data[len(files.MAGIC):-LENGTH.size])
        self.private.write_bytes(old)
        self.assertTrue(self.export().endswith(old))
        guest, _ = self.receive()
        self.assertTrue(guest.partial)
        self.assertFalse(guest.ranked)
        self.assertIsNone(track.first_difference(files.read_finish(guest, self.resources, self.dest)))

    def test_truncation_trailing_bytes_corruption_and_private_file_are_rejected(self):
        data = self.export()
        for raw in (data[:4], data[:-1], data + b'x', b'?' + data[1:], self.private.read_bytes(),
                    data.replace(b'Andr', b'Othr'), data[:-10] + b'0123456789'):
            with self.subTest(length=len(raw)), self.assertRaises(files.FILE_ERRORS):
                self.file.write_bytes(raw)
                self.receive()
        self.assertFalse(self.dest.parent.exists())

    def test_valid_digest_does_not_replace_validation_of_result_or_recording(self):
        def packet(result, raw):
            header = replay.HEADER.pack(replay.MAGIC, len(result), len(raw), replay._digest(result, raw))
            return header + result + raw

        result = replay._result(self.win)
        raw = self.private.read_bytes()
        different = replace(self.win, victory=replace(self.win.victory, campaign=finish().campaign))
        wrong_clock = files.encode(self.track, files.owner(different.to_record()), self.resources)
        for bad in (packet(b'{"name":"Other",' + result[1:], raw),
                    packet(result + b' ', raw), packet(b'[' * 5000, raw),
                    packet(b'!' * (replay.MAX_RESULT + 1), raw),
                    packet(result, wrong_clock), packet(replay._result(different), wrong_clock),
                    packet(result, raw + b'new'), packet(result, b'missing'),
                    replay.HEADER.pack(replay.MAGIC, len(result), files.FILE_LIMIT + 1, bytes(32))):
            with self.assertRaises(files.FILE_ERRORS):
                self.file.write_bytes(bad)
                self.receive()
        self.export()
        self.resources.kid = {'FRAM': {25001: {'data': b'different'}}}
        with self.assertRaises(ValueError):
            self.receive()
        self.assertFalse(self.dest.parent.exists())

    def test_failure_leaves_the_previous_export_and_private_files_untouched(self):
        data = self.export()
        original = self.private.read_bytes()
        with patch.object(Path, 'replace', side_effect=OSError):
            with self.assertRaises(OSError):
                self.export()
            with self.assertRaises(OSError):
                self.receive()
        self.assertEqual(replay.imported(self.dest), [])
        self.assertFalse(list(self.file.parent.rglob('.pop2-ghost-*')))
        for target in (self.private, self.source, self.source.parent / 'exports' / '..' / 'replays' / 'foo.p2r'):
            with self.assertRaises(replay.ProtectedPath):
                replay.export_replay(self.win, target, self.resources, self.source)
        self.assertEqual(original, self.private.read_bytes())
        self.private.write_bytes(b'incomplete')
        with self.assertRaises(files.FILE_ERRORS):
            self.export()
        self.assertEqual(data, self.file.read_bytes())

    def test_damaged_copy_cannot_replace_another_and_reimport_repairs_it(self):
        self.export()
        guest, _ = self.receive()
        path = replay._path(guest.key, self.dest)
        with patch.object(files, 'decode', side_effect=AssertionError):
            self.assertEqual(replay.imported(self.dest), [guest])
        bad = replace(guest, shared='../' + self.win.key)
        self.assertIsNone(files.read_finish(bad, self.resources, self.dest))
        self.assertIsNone(replay.lookup(bad.key, self.dest))
        with self.assertRaises(ValueError):
            Bookmarks(bad.ticks, bad, self.dest)
        with self.assertRaises(ValueError):
            replay.remove_import(bad, self.dest)
        path.write_bytes(path.read_bytes()[:-1])
        self.assertEqual(replay.imported(self.dest), [])
        self.assertIsNone(files.read_finish(guest, self.resources, self.dest))
        self.assertEqual(self.receive(), (guest, True))
        self.assertIsNotNone(files.read_finish(guest, self.resources, self.dest))
