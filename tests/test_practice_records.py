"""Private bests survive a relaunch without becoming Hall results."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.ghost_race import Ghost
from pop2.ghost_track import Track
from pop2.practice import PracticeLog, PracticeOptions
from tests.test_ghost_track import TestResources, pose, run_for, segment


class PracticeRecordsTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hall = Path(folder.name) / 'hall.json'
        self.options = PracticeOptions()
        self.log = self.open()

    def open(self):
        return PracticeLog.local(TestResources(), self.hall)

    def finish(self, count, opts=None, *, exit=1, expired=False, incomplete=False):
        opts = opts or self.options
        track = Track()
        for level in range(opts.level, opts.last + 1):
            segment(track, level, [pose(4)] * count, entry=(exit if opts.paired else opts.entry)
                    if level == 7 else 1)
        game = SimpleNamespace(ruins_entry=exit, campaign=run_for(track))
        track.stopped = incomplete
        return self.log.begin(opts, None).finish(game, self.log, 1, expired=expired, recording=track)

    def test_relaunch_resets_only_the_session_and_both_ghosts_are_playable(self):
        opts = self.options
        self.assertFalse(self.log.records.path.exists())
        self.finish(10)
        self.log = self.open()
        self.assertFalse(self.log.best)
        self.assertFalse(self.log.tracks)
        self.assertEqual(self.log.personal, {opts: 50})
        result = self.finish(20)
        self.assertEqual(result.previous_personal, 50)
        self.assertIsNone(result.previous)
        scene = SimpleNamespace(practice=SimpleNamespace(options=opts), practice_log=self.log)
        ghost = Ghost(practice='personal')
        race = ghost.track_for(scene)
        self.assertEqual(race.ticks, 50)
        self.assertIs(ghost.track_for(scene), race)
        ghost.set_mode('best', practicing=True)
        self.assertEqual(ghost.track_for(scene).ticks, 100)
        self.finish(8)
        self.assertEqual(self.log.recording_for(opts, personal=True).ticks, 40)
        self.assertFalse(self.hall.exists())

    def test_routes_life_scenes_and_paired_attempts(self):
        six = PracticeOptions(6)
        pair = replace(six, paired=True)
        self.finish(4, six, exit=2)
        self.finish(8, six)
        self.finish(5, pair)
        self.finish(3, pair, exit=2)
        self.finish(4, PracticeOptions(7, entry=2))
        self.log = self.open()
        self.assertEqual(self.log.personal[six], 40)
        self.assertEqual(self.log.personal[six.category(2)], 20)
        self.assertEqual(self.log.recording_for(six, personal=True).ticks, 20)
        self.assertEqual(self.log.recording_for(pair, personal=True).levels[7].start, 15)
        self.assertEqual(self.log.personal[pair], 30)
        for option in (replace(six, life=6), replace(six, skip=False), PracticeOptions(7)):
            self.assertNotIn(option, self.log.personal)
            self.assertIsNone(self.log.recording_for(option, personal=True))
        self.finish(10, six)
        self.assertEqual(self.log.recording_for(six, personal=True).ticks, 40)

    def test_expiry_ties_incomplete_and_bad_recordings(self):
        self.finish(4, expired=True)
        self.assertFalse(self.log.records.path.exists())
        self.finish(6)
        self.finish(3, incomplete=True)
        self.log = self.open()
        self.assertEqual(self.log.personal[self.options], 15)
        self.assertIsNone(self.log.recording_for(self.options, personal=True))
        self.finish(3)
        self.finish(3, incomplete=True)
        self.assertEqual(self.open().recording_for(self.options, personal=True).ticks, 15)
        with self.log.records.connect() as db, db:
            db.execute("UPDATE records SET ghost=x'0001'")
        self.log = self.open()
        self.assertIsNone(self.log.recording_for(self.options, personal=True))
        self.assertEqual(self.log.personal[self.options], 15)

    def test_another_window_cannot_overwrite_a_faster_time(self):
        first = self.log
        self.finish(9)
        self.log = self.open()
        self.finish(2)
        self.log = first
        self.finish(3)
        self.assertEqual(first.personal[self.options], 10)
        self.assertEqual(self.open().recording_for(self.options, personal=True).ticks, 10)

    def test_session_memory_limit_includes_unsealed_points_but_keeps_both_times(self):
        first = self.finish(10)
        first.recording.levels[1].points.append(0, b'first')
        other = replace(self.options, life=6)
        with patch('pop2.practice.POINT_LIMIT', 4):
            self.finish(9, other)
        self.assertEqual(self.log.best, {self.options: 50, other: 45})
        self.assertEqual(list(self.log.tracks), [other])
        self.assertEqual(self.log.recording_for(self.options, personal=True).ticks, 50)

    def test_unavailable_records_keep_the_session_race(self):
        path = self.log.records.path
        path.parent.mkdir()
        path.write_bytes(b'damaged')
        self.log = self.open()
        self.assertFalse(self.finish(3).saved)
        self.assertEqual(self.log.recording_for(self.options).ticks, 15)
        self.assertFalse(self.log.personal)
        self.assertEqual(path.read_bytes(), b'damaged')
