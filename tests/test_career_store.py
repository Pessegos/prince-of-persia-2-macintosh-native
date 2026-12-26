"""Profile safety and durability, without a game, display or assets."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from pop2.career_store import APPLICATION, SCHEMA, Batch, CareerStore, Site, write_batch


SITE = Site('campaign', 3, 'fall', 3, 5, 177, 226, 1, 150, 346)


def sample(ticks):
    batch = Batch()
    batch.add('campaign', 3, 'ticks', ticks)
    batch.add('campaign', 3, 'min_clear_ticks', ticks)
    batch.add('campaign', 3, 'max_clear_ticks', ticks)
    batch.add('campaign', 3, 'deaths')
    batch.deaths[SITE] += 1
    return batch


class StoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'Príncipe' / 'career.sqlite3'

    def verify(self, *values):
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('PRAGMA integrity_check').fetchone(), ('ok',))
            self.assertEqual(db.execute('PRAGMA application_id').fetchone(), (APPLICATION,))
            self.assertEqual(db.execute('PRAGMA user_version').fetchone(), (SCHEMA,))
            self.assertEqual(dict(db.execute('SELECT stat,value FROM totals')), dict(
                ticks=sum(values), min_clear_ticks=min(values), max_clear_ticks=max(values),
                deaths=len(values)))
            self.assertEqual(list(db.execute('SELECT * FROM deaths')), [(*SITE, len(values))])

    def test_idle_does_not_create_files(self):
        store = CareerStore(self.path)
        store.flush()
        store.close()
        self.assertFalse(self.path.parent.exists())

    def test_batches_merge_across_launches_and_writers(self):
        values = [5, 20, 7, 8, 10, 4]
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(lambda n: write_batch(self.path, sample(n)), values))
        self.assertTrue(all(results))
        self.verify(*values)

    def test_busy_or_failed_disk_never_blocks_play_or_loses_a_delta_on_retry(self):
        started = threading.Event()
        release = threading.Event()
        seen = []

        def blocked(_path, batch):
            seen.append(batch)
            if len(seen) > 1:
                return write_batch(self.path, batch)
            started.set()
            release.wait(5)
            return False

        store = CareerStore(self.path)
        with patch('pop2.career_store.write_batch', side_effect=blocked):
            store.batch.merge(sample(6))
            store.flush()
            self.assertTrue(started.wait(5))
            for value in (10, 7):
                store.batch.merge(sample(value))
                store.flush()
            release.set()
            store.worker.submit(lambda: None).result(timeout=5)
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[0], sample(6))
        self.verify(6, 10, 7)
        store.close()
        store.close()
        self.verify(6, 10, 7)

    def test_failed_second_table_rolls_back_totals(self):
        self.assertTrue(write_batch(self.path, sample(5)))
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('''CREATE TRIGGER reject BEFORE INSERT ON deaths
                          BEGIN SELECT RAISE(ABORT, 'no'); END''')
        self.assertFalse(write_batch(self.path, sample(30)))
        self.verify(5)

    def test_damaged_foreign_and_future_profiles_are_preserved(self):
        self.path.parent.mkdir()
        self.path.write_bytes(b'broken profile')
        self.assertFalse(write_batch(self.path, sample(9)))
        self.assertEqual(self.path.read_bytes(), b'broken profile')
        self.path.unlink()
        with closing(sqlite3.connect(self.path)) as db:
            db.execute('CREATE TABLE other (data TEXT)')
        for sql in ('', 'PRAGMA user_version = 2', 'PRAGMA application_id = 123'):
            with closing(sqlite3.connect(self.path)) as db:
                db.execute(sql)
            before = self.path.read_bytes()
            self.assertFalse(write_batch(self.path, sample(9)))
            self.assertEqual(self.path.read_bytes(), before)

    def test_unavailable_directory_recovers_on_a_later_flush(self):
        self.path.parent.touch()
        store = CareerStore(self.path)
        store.batch.merge(sample(12))
        store.flush()
        store.worker.submit(lambda: None).result(timeout=5)
        self.path.parent.unlink()
        store.batch.merge(sample(4))
        store.flush()
        store.close()
        self.verify(12, 4)
