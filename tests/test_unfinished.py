"""Private unfinished recordings cannot install results, saves or ghost targets."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2 import ghost_files, replay_files, unfinished
from pop2.current_run import CurrentRun
from pop2.ghost_bookmarks import Bookmarks
from pop2.ghost_track import Death, Track
from pop2.hall_of_fame import HallOfFamePage, history_path
from pop2.replay_notes import Note
from tests.test_ghost_track import TestResources, pose, run_for, segment


class UnfinishedTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hall = Path(folder.name) / 'hall.json'
        self.resources = TestResources()
        self.track = Track()
        self.part = segment(self.track, 1, [pose(2), pose(3)])

    def save(self, *, practice=False):
        live = CurrentRun.paused(self.track, run_for(self.track), 0, practice=practice)
        return unfinished.save(live, self.resources, self.hall)

    def test_round_trip_has_no_result_and_cannot_be_imported_or_raced(self):
        self.assertFalse(unfinished.saved(self.hall))
        self.assertFalse(self.hall.parent.joinpath('replays').exists())
        info, new = self.save()
        self.assertTrue(new)
        self.assertEqual(info.name, 'Level 1')
        self.assertEqual((info.first, info.last, info.ticks), (1, 1, 10))
        self.assertFalse(info.ranked)
        path = unfinished.path_for(info.key, self.hall)
        with patch.object(ghost_files, 'decode', side_effect=AssertionError('Decoded on browse')):
            self.assertEqual(unfinished.saved(self.hall), [info])
        self.assertIsNone(self.track.first_difference(unfinished.read(info, self.resources, self.hall)))
        with self.assertRaises(ValueError):
            replay_files.import_replay(path, self.resources, self.hall)
        self.assertEqual(ghost_files.available(self.hall), set())
        self.assertEqual(replay_files.imported(self.hall), [])
        self.assertIsNone(replay_files.lookup(info.key, self.hall))
        page = HallOfFamePage.browse(self.hall)
        self.assertFalse(page.history or page.speed.ghost.ids or page.speed.imports or page.best)
        self.assertFalse(self.hall.exists() or history_path(self.hall).exists())

    def test_repeated_save_reuses_snapshot_without_losing_names_favorites_or_bookmarks(self):
        info, _ = self.save()
        bookmarks = Bookmarks(info.ticks, info, self.hall)
        self.assertTrue(bookmarks.change(6))
        unfinished.change_note(info, self.hall, title='Queda 1')
        # A second window kept its old label and is now editing only the star.
        starred = unfinished.change_note(info, self.hall, favorite=True)
        self.assertEqual(starred.note, Note('Queda 1', True))
        same, new = self.save()
        self.assertFalse(new)
        self.assertEqual(same.note, starred.note)
        self.assertEqual(same.saved_at, info.saved_at)
        self.assertEqual(Bookmarks(info.ticks, info, self.hall).points, (6,))
        self.assertFalse((ghost_files.directory(self.hall) / 'library.json').exists())
        self.part.append(pose(4, duration=6))
        self.track.count += 1
        other, new = self.save()
        self.assertTrue(new)
        self.assertNotEqual(info.key, other.key)
        self.assertEqual(len(unfinished.saved(self.hall)), 2)
        self.assertEqual(unfinished.read(info, self.resources, self.hall).count, 2)
        self.assertEqual(unfinished.read(other, self.resources, self.hall).count, 3)
        self.assertFalse(Bookmarks(other.ticks, other, self.hall).points)
        self.assertTrue(unfinished.remove(info, self.hall))
        self.assertFalse(bookmarks.change(7))
        self.assertFalse(bookmarks.path.exists())
        self.assertEqual(unfinished.saved(self.hall), [other])

    def test_identical_practice_and_campaign_remain_separate_and_include_an_impact(self):
        extra = Track()
        segment(extra, 1, [pose(3, life=0)])
        self.track.dying = Death(1, self.part.ticks, extra)
        campaign, _ = self.save()
        practice, new = self.save(practice=True)
        self.assertTrue(new)
        self.assertNotEqual(practice.key, campaign.key)
        self.assertEqual(practice.name, 'Practice 1')
        self.assertEqual((practice.ticks, practice.ending), (15, 'impact'))
        self.assertFalse(campaign.practice)
        for info in (practice, campaign):
            self.assertEqual(unfinished.read(info, self.resources, self.hall).levels[1].pose_at(14).life, 0)
        self.assertEqual(self.track.ticks, 10)

    def test_one_damaged_file_or_mismatched_label_does_not_affect_another(self):
        first, _ = self.save()
        other, _ = self.save(practice=True)
        path = unfinished.path_for(first.key, self.hall)
        original = path.read_bytes()
        header = unfinished.HEADER
        fields = header.unpack_from(original)
        for raw in (b'', original[:-1], original + b'!', b'X' + original[1:],
                    original.replace(b'"ticks":10', b'"ticks":-1'),
                    original.replace(b'"title":""', b'"title":{}'),
                    header.pack(fields[0], unfinished.MAX_INFO + 1, *fields[2:]) + original[header.size:],
                    header.pack(*fields[:2], ghost_files.FILE_LIMIT + 1, fields[3]) + original[header.size:]):
            path.write_bytes(raw)
            self.assertEqual(unfinished.saved(self.hall), [other])
        # Plausible header but a damaged frame stream. Validate on selection.
        path.write_bytes(original[:-1] + bytes([original[-1] ^ 1]))
        self.assertEqual(len(unfinished.saved(self.hall)), 2)
        with self.assertRaises(ValueError):
            unfinished.read(first, self.resources, self.hall)
        with self.assertRaises(ValueError):
            self.save()
        self.assertIsNone(self.track.first_difference(unfinished.read(other, self.resources, self.hall)))
        path.write_bytes(original)
        with self.assertRaises(ValueError):
            unfinished.remove(replace(first, key='../bad'), self.hall)
        with self.assertRaises(ValueError):
            unfinished.remove(replace(first, saved_at=other.saved_at, ticks=11), self.hall)
        self.assertEqual(path.read_bytes(), original)

    def test_invalid_notes_build_and_failed_replacement_leave_videos_and_clock_intact(self):
        info, _ = self.save()
        path = unfinished.path_for(info.key, self.hall)
        original = path.read_bytes()
        with self.assertRaises(ValueError):
            unfinished.change_note(info, self.hall, title='Long' * 12)
        with self.assertRaises(ValueError):
            unfinished.change_note(info, self.hall, title='bad\nname')
        with self.assertRaises(ValueError):
            unfinished.read(info, type('Old', (), {'kid': {'FRAM': {25001: {'data': b'other'}}}}), self.hall)
        with patch.object(Path, 'replace', side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                unfinished.change_note(info, self.hall, title='Never written')
            with self.assertRaises(PermissionError):
                self.save(practice=True)
        self.assertEqual(unfinished.saved(self.hall), [info])
        self.assertEqual(path.read_bytes(), original)
        self.assertFalse(list(path.parent.glob('.pop2-ghost-*')))
        self.assertEqual((self.track.count, self.track.ticks), (2, 10))
