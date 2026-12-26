"""Spatial counts from the existing career database, without artwork."""

from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.career_store import Batch, CareerStore, Site, write_batch
from pop2.career_summary import read_profile
from pop2.death_report import DeathReport, by_frequency, read_deaths


FALL = Site('campaign', 4, 'fall', 3, 16, 181, 226, 15, 132, 346)


def examples():
    batch = Batch()
    for site, count in (
            (FALL, 4), (Site('campaign', 4, 'guard', 14, 15, 137, 346), 1),
            (Site('campaign', 4, 'scythe', 5, 15, 132, 226), 2),
            (Site('campaign', 4, 'lava', 5, 15, 135, 106), 2),
            (Site('campaign', 4, 'fall', 3, 9, -1, 740), 3),
            (Site('campaign', 13, 'rock', 13, 13, 1, 1), 2),
            (Site('assisted', 4, 'fall', 3, 16, 181, 226), 7),
            (Site('practice', 4, 'unknown', -1, 16, 181, 226), 5)):
        batch.add(site.mode, site.level, 'deaths', count)
        batch.deaths[site] += count
    return batch


class DeathReportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'data #1' / 'career.sqlite3'

    def test_select_one_level_by_mode_and_do_not_mix_floors_or_double_count_origins(self):
        self.assertTrue(write_batch(self.path, examples()))
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        report = read_deaths(self.path, 'campaign', 4)
        report.reconcile(read_profile(self.path))
        self.assertFalse(report.error)
        self.assertEqual(report.totals, {'fall': 7, 'guard': 1, 'scythe': 2, 'lava': 2})
        self.assertEqual(by_frequency(report.totals), ['fall', 'scythe', 'lava', 'guard'])
        rooms = {15, 16}
        origin = report.hotspots(rooms)
        impact = report.hotspots(rooms, origins=False)
        self.assertEqual([(s.room, s.x, s.y, s.total) for s in origin],
                         [(15, 133, 346, 5), (15, 135, 106, 2), (15, 132, 226, 2)])
        self.assertEqual((impact[0].room, impact[0].x, impact[0].y), (16, 181, 226))
        self.assertEqual(sum(s.total for s in impact), 9)
        self.assertEqual(sum(s.total for s in origin), 9)
        self.assertEqual(origin[0].counts, {'guard': 1, 'fall': 4})
        falls, = report.hotspots(rooms, cause='fall')
        self.assertEqual((falls.room, falls.x, falls.y, falls.total), (15, 132, 346, 4))
        self.assertFalse(report.hotspots({15}, cause='fall', origins=False))
        self.assertEqual(read_deaths(self.path, 'practice', 4).totals, {'unknown': 5})
        self.assertEqual(read_deaths(self.path, 'assisted', 4).totals, {'fall': 7})
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mtime_ns), before)

    def test_career_uses_a_grouped_query_without_coordinates_and_accounts_for_missing_sites(self):
        batch = examples()
        batch.add('campaign', 4, 'deaths', 2)
        self.assertTrue(write_batch(self.path, batch))
        statements = []
        open_db = sqlite3.connect

        def traced(*args, **kwargs):
            self.assertTrue(args[0].endswith('?mode=ro'))
            db = open_db(*args, **kwargs)
            db.set_trace_callback(statements.append)
            return db

        with patch.object(sqlite3, 'connect', side_effect=traced):
            report = read_deaths(self.path, 'campaign')
        self.assertFalse(report.bins)
        queries = [q.lower() for q in statements if 'from deaths' in q.lower()]
        self.assertEqual(len(queries), 1)
        self.assertIn('group by level, cause', queries[0])
        self.assertNotIn('room', queries[0])
        report.reconcile(read_profile(self.path))
        self.assertEqual(report.totals.total(), 16)
        self.assertEqual(report.counts[4]['unknown'], 2)
        self.assertEqual(report.counts[4]['lava'], 2)
        self.assertEqual(report.counts[4]['scythe'], 2)
        self.assertEqual(report.counts[13]['rock'], 2)
        hidden = read_deaths(self.path, 'campaign', 13)
        self.assertFalse(hidden.hotspots({0, 1, 2}))
        self.assertEqual(hidden.totals['rock'], 2)

    def test_unknown_causes_and_out_of_bounds_or_absent_origins_remain_truthful(self):
        report = DeathReport('campaign', 1)
        report.add(1, 'new_type', 9, (1, 0, 0), (0, -3, 720))
        report.add(1, 'head_7', 1, (0, 509, 359))
        report.add(1, 'head_8', 2, (0, 509, 359))
        report.add(1, 'fall', 3, (1, 510, 360), (0, 109, 106))
        self.assertEqual(report.totals, Counter(unknown=9, head=3, fall=3))
        self.assertEqual(sum(s.total for s in report.hotspots([0, 1])), 15)
        self.assertEqual(sum(s.total for s in report.hotspots([0, 1], origins=False)), 12)

    def test_failed_flush_and_live_activity_are_counted_once_before_and_after_retry(self):
        store = CareerStore(self.path)
        self.addCleanup(store.close)
        store.batch = examples()
        store.flush()
        self.assertEqual(store.death_snapshot('campaign', 4).result(timeout=5).totals['fall'], 7)
        with patch('pop2.career_store.write_batch', return_value=False):
            store.batch.add('campaign', 4, 'deaths')
            store.batch.deaths[FALL] += 1
            store.flush()
            store.batch.add('campaign', 4, 'deaths', 2)
            store.batch.deaths[FALL] += 2
            profile = store.snapshot().result(timeout=5)
            self.assertTrue(profile.unsaved)
            for level in (None, 4):
                pending = store.death_snapshot('campaign', level).result(timeout=5)
                pending.reconcile(profile)
                self.assertFalse(pending.error)
                self.assertEqual(pending.totals['fall'], 10)
            self.assertEqual(read_deaths(self.path, 'campaign', 4).totals['fall'], 7)
        store.flush()
        resolved = store.death_snapshot('campaign', 4).result(timeout=5)
        self.assertEqual(resolved.bins, pending.bins)
        self.assertEqual(resolved.totals['fall'], 10)

    def test_incomplete_or_corrupt_data_never_creates_a_fictitious_point_or_writes(self):
        self.assertFalse(read_deaths(self.path, 'campaign').totals)
        self.assertFalse(self.path.parent.exists())
        for sql in ('UPDATE deaths SET count=-1', 'UPDATE deaths SET x="bad"', 'PRAGMA user_version=9',
                    'DROP TABLE deaths; CREATE VIEW deaths AS SELECT 1'):
            self.assertTrue(write_batch(self.path, examples()))
            with closing(sqlite3.connect(self.path)) as db:
                db.executescript(sql)
            before = self.path.read_bytes()
            report = read_deaths(self.path, 'campaign', 4)
            self.assertTrue(report.error)
            self.assertFalse(report.bins)
            self.assertEqual(self.path.read_bytes(), before)
            self.path.unlink()

    def test_second_writer_does_not_change_the_denominator_under_the_open_page(self):
        self.assertTrue(write_batch(self.path, examples()))
        profile = read_profile(self.path)
        self.assertTrue(write_batch(self.path, examples()))
        report = read_deaths(self.path, 'campaign', 4)
        report.reconcile(profile)
        self.assertIn('Reopen', report.error)

    def test_a_valid_site_cannot_hide_a_broken_count_for_the_same_cause(self):
        self.assertTrue(write_batch(self.path, examples()))
        for value in (0, -1, 'bad'):
            with self.subTest(value=value):
                with closing(sqlite3.connect(self.path)) as db, db:
                    db.execute("UPDATE deaths SET count=? WHERE mode='campaign' AND room=9", (value,))
                before = self.path.read_bytes()
                for level in (None, 4):
                    report = read_deaths(self.path, 'campaign', level)
                    self.assertTrue(report.error)
                    self.assertFalse(report.totals)
                self.assertEqual(read_deaths(self.path, 'practice').totals, {'unknown': 5})
                self.assertEqual(self.path.read_bytes(), before)
