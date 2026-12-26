"""Compatibility with the 0.9 counters and isolation from Hall history."""

from contextlib import closing
from dataclasses import replace
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import threading
import unittest
from unittest.mock import patch

from pop2.career_store import Batch, CareerStore, Site, write_batch
from pop2.career_summary import read_profile, recorded_wins
from tests.test_hall_history import finish


class SummaryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'Príncipe #1 100%' / 'career.sqlite3'

    def test_new_folder_is_empty_and_never_created_by_the_reader(self):
        profile = read_profile(self.path)
        self.assertFalse(profile.modes or profile.since or profile.error)
        self.assertEqual(profile.counts('campaign')['wins'], 0)
        self.assertIsNone(profile.counts('campaign', 3).deathless_percent)
        self.assertFalse(self.path.parent.exists())

    def test_totals_minima_and_maxima_filter_modes_and_never_read_heatmap(self):
        batch = Batch()
        for number in range(1, 15):
            for name, value in {'ticks': 100 * number, 'clears': 2, 'deathless_clears': 1,
                                'max_streak': number, 'min_clear_ticks': 10 * number,
                                'max_clear_ticks': 50 * number, 'defeated_guard': number,
                                'potion_2': 1, 'life_upgrades': int(number < 10)}.items():
                batch.add('campaign', number, name, value)
        for mode, ticks in (('practice', 2000), ('partial', 100), ('partial_assisted', 50), ('assisted', 10)):
            batch.add(mode, 3, 'ticks', ticks)
        batch.add('practice', 3, 'min_tracked_at', 200)
        batch.add('campaign', 1, 'min_tracked_at', 240)
        batch.add('campaign', 3, 'potion_5', 1)
        batch.add('campaign', 12, 'defeated_flame_sword', 4)
        batch.add('campaign', 14, 'wins')
        self.assertTrue(write_batch(self.path, batch))
        before = self.path.read_bytes(), self.path.stat().st_mtime_ns
        queries = []
        connect = sqlite3.connect

        def trace(*args, **kwargs):
            self.assertTrue(kwargs['uri'])
            self.assertTrue(args[0].endswith('?mode=ro'))
            db = connect(*args, **kwargs)
            db.set_trace_callback(queries.append)
            return db

        with patch.object(sqlite3, 'connect', side_effect=trace):
            profile = read_profile(self.path)
        self.assertFalse(profile.error or profile.unsaved)
        self.assertEqual((self.path.read_bytes(), self.path.stat().st_mtime_ns), before)
        self.assertFalse(any('deaths' in sql.lower() for sql in queries))
        self.assertEqual(profile.since, 200)
        c = profile.counts('campaign')
        self.assertEqual((c['ticks'], c['wins'], c['clears'], c['max_streak']), (10500, 1, 28, 14))
        self.assertEqual((c['min_clear_ticks'], c['max_clear_ticks']), (10, 700))
        self.assertEqual((c.deathless_percent, c.defeated, c.potions, c['life_upgrades']), (50, 109, 15, 9))
        self.assertEqual(profile.counts('campaign', 3).potions, 2)
        self.assertEqual(profile.counts('campaign', 12).defeated, 16)
        self.assertEqual([profile.counts(mode)['ticks'] for mode in profile.modes], [10500, 10, 100, 50, 2000])

    def test_unknown_damaged_or_malformed_file_is_left_alone(self):
        self.path.parent.mkdir()
        for command in ('PRAGMA application_id = 17', 'PRAGMA user_version = 2',
                        'UPDATE totals SET value = -1', 'UPDATE totals SET level = 99',
                        'UPDATE totals SET value = "oops"', 'DROP TABLE totals',
                        'DROP TABLE totals; CREATE VIEW totals AS SELECT 1'):
            with self.subTest(command=command):
                batch = Batch()
                batch.add('campaign', 1, 'ticks', 5)
                self.assertTrue(write_batch(self.path, batch))
                with closing(sqlite3.connect(self.path)) as db:
                    db.executescript(command)
                before = self.path.read_bytes()
                failed = read_profile(self.path)
                self.assertTrue(failed.error)
                self.assertFalse(failed.rows)
                self.assertEqual(before, self.path.read_bytes())
                self.path.unlink()
        self.path.write_bytes(b'broken')
        self.assertTrue(read_profile(self.path).error)
        self.assertEqual(self.path.read_bytes(), b'broken')

    def test_open_mid_write_combines_disk_queue_and_live_once_without_flushing(self):
        started, release = threading.Event(), threading.Event()
        store = CareerStore(self.path)
        self.addCleanup(store.close)
        self.addCleanup(release.set)

        def delayed(*args):
            started.set()
            release.wait(5)
            return write_batch(*args)

        with patch('pop2.career_store.write_batch', side_effect=delayed) as writer:
            store.batch.add('campaign', 1, 'ticks', 5)
            store.flush()
            self.assertTrue(started.wait(5))
            store.batch.add('campaign', 1, 'ticks', 6)
            store.batch.add('campaign', 1, 'deaths')
            store.batch.deaths[Site('campaign', 1, 'guard', 14, 3, 10, 53)] = 1
            store.flush()
            store.batch.add('campaign', 1, 'ticks', 5)
            request = store.snapshot()
            self.assertFalse(request.done())
            release.set()
            counts = request.result(timeout=5).counts('campaign')
            self.assertEqual((counts['ticks'], counts['deaths']), (16, 1))
            self.assertEqual(store.snapshot().result(timeout=5).counts('campaign'), counts)
            self.assertEqual(writer.call_count, 2)
        self.assertEqual(read_profile(self.path).counts('campaign')['ticks'], 11)
        store.close()
        self.assertEqual(read_profile(self.path).counts('campaign'), counts)

    def test_failed_flush_remains_visible_without_mutating_the_retry(self):
        store = CareerStore(self.path)
        self.addCleanup(store.close)
        store.batch.add('campaign', 1, 'ticks', 5)
        store.batch.add('campaign', 1, 'min_clear_ticks', 5)
        store.flush()
        store.worker.submit(lambda: None).result(timeout=5)
        with patch('pop2.career_store.write_batch', return_value=False):
            store.batch.add('campaign', 1, 'ticks', 10)
            store.batch.add('campaign', 1, 'min_clear_ticks', 10)
            store.flush()
            store.batch.add('campaign', 1, 'ticks', 6)
            report = store.snapshot().result(timeout=5)
            self.assertTrue(report.unsaved)
            self.assertEqual(report.counts('campaign'), {'ticks': 21, 'min_clear_ticks': 5})
            self.assertEqual(read_profile(self.path).counts('campaign')['ticks'], 5)
        store.close()
        self.assertEqual(read_profile(self.path).rows, report.rows)

    def test_named_wins_are_separate_and_tied_dates_keep_recording_order(self):
        one = finish('One', ticks=7600, day=1, loads=1)
        two = finish('Two', ticks=8100, day=1, loads=2)
        last = finish('One', ticks=7000, day=2)
        guest = replace(one, shared='imported')
        rows = [guest, last, one, finish(assisted=True), two, finish(partial=True), one,
                replace(finish(), shared='other')]
        self.assertEqual(recorded_wins(rows), [one, two, last])
        self.assertEqual(recorded_wins(rows, uninterrupted=True), [last])
        self.assertEqual(recorded_wins([guest]), [])
        self.assertFalse(read_profile(self.path).rows)
