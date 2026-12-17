"""Rank, compare and store timed finishes without original game resources."""

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.campaign_timer import CampaignTimer, LevelStats, Victory
from pop2.hall_history import Comparison, Finish, compare, ranking, read_history, recent, updating
from pop2.hall_of_fame import Entry, history_path, load_hall, record_finish, save_hall


def finish(name='Kid', ticks=6000, *, minutes=57, day=1, **flags):
    levels = {number: LevelStats(60) for number in range(1, 14)}
    levels[14] = LevelStats(ticks - 780, 2, 1)
    win = Victory(CampaignTimer(levels, **flags), minutes, 326,
                  finished_at=datetime(2026, 11, 1, tzinfo=timezone.utc) + timedelta(days=day))
    return Finish(name, win)


class RankingTests(unittest.TestCase):
    def test_exact_ticks_beat_minutes_and_newer_wins_ties_even_with_equal_dates(self):
        slow = finish('Slow', 6001, minutes=75)
        old = finish('Old', 6000, day=1)
        new = finish('New', 6000, day=2)
        newest = finish('Latest', 6000, day=2)
        runs = [new, slow, old, newest]
        self.assertEqual(ranking(runs), [newest, new, old, slow])
        self.assertEqual(recent(runs), [newest, new, old, slow])
        self.assertEqual(runs, [new, slow, old, newest])

    def test_resumed_runs_are_ranked_but_the_filter_only_keeps_uninterrupted_ones(self):
        full = finish(ticks=7000)
        saved = finish(loads=3)
        missing = finish()
        del missing.campaign.levels[3]
        empty = finish()
        empty.campaign.levels[8].ticks = 0
        runs = [full, saved, finish(assisted=True), finish(partial=True), missing, empty]
        self.assertEqual(ranking(runs), [saved, full])
        self.assertEqual(ranking(runs, uninterrupted=True), [full])
        self.assertEqual(compare(full, [saved, full], uninterrupted=True), Comparison(False, None, 1))
        self.assertEqual(compare(saved, runs, uninterrupted=True), Comparison(False, None, None))
        self.assertTrue(all(not item.ranked for item in runs[2:]))
        self.assertEqual(len(recent(runs)), 6)

    def test_exact_personal_best_is_by_player_and_uses_only_earlier_ranked_times(self):
        other = finish('Someone', 5000)
        first = finish('João', 6100)
        assisted = finish('JOÃO', 1000, assisted=True)
        faster = finish('Joa\u0303o', 6000, loads=1)
        equal = finish('João', 6000)
        slower = finish('JOÃO', 6150)
        history = [other, first, assisted, faster, equal, slower]
        self.assertEqual(compare(first, history), Comparison(True, None, 4))
        self.assertEqual(compare(assisted, history), Comparison(False, None, None))
        self.assertEqual(compare(faster, history), Comparison(False, 6100, 3))
        self.assertEqual(compare(equal, history), Comparison(False, 6000, 2))
        self.assertEqual(compare(slower, history), Comparison(False, 6000, 5))


class HistoryFileTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.classic = Path(directory.name) / 'hall_of_fame.json'
        self.history = history_path(self.classic)

    def test_sixth_is_retained_and_the_two_rankings_are_independent(self):
        runs = [finish(str(index), 6000 + index) for index in range(6)]
        for item in runs:
            record_finish(item, self.classic)
        history = read_history(self.history)
        self.assertEqual(history, runs)
        self.assertEqual(ranking(history)[:5], runs[:5])
        self.assertEqual(compare(runs[5], history).rank, 6)
        self.assertEqual(load_hall(self.classic), [Entry(str(i), 57) for i in range(5, 0, -1)])

    def test_history_does_not_invent_elapsed_times_for_legacy_rows(self):
        save_hall([Entry('Previous', 75)], self.classic)
        before = self.classic.read_bytes()
        self.assertEqual(read_history(self.history), [])
        self.assertFalse(self.history.exists())
        self.assertEqual(before, self.classic.read_bytes())
        item = finish('Céu', partial=True, assisted=True, loads=4)
        history, saved, entries = record_finish(item, self.classic)
        self.assertEqual(entries, [Entry('Previous', 75), Entry('Céu', 57)])
        self.assertEqual(history, [item])
        self.assertEqual(ranking(history), [])
        item.campaign.levels[14].ticks = 0
        self.assertEqual(saved.ticks, 6000)
        self.assertEqual(read_history(self.history), [saved])

    def test_a_victory_can_only_be_named_once_and_a_later_one_can_match_exactly(self):
        first = finish()
        second = finish()
        record_finish(first, self.classic)
        record_finish(second, self.classic)
        before = self.history.read_bytes(), self.classic.read_bytes()
        rows, result, table = record_finish(Finish('Other', first.victory), self.classic)
        self.assertEqual(result, first)
        self.assertEqual(rows, [first, second])
        self.assertEqual(len(table), 2)
        self.assertEqual((self.history.read_bytes(), self.classic.read_bytes()), before)

    def test_failure_before_history_commit_preserves_both_files_and_allows_retry(self):
        original, candidate = finish(), finish('Second')
        record_finish(original, self.classic)
        before = self.history.read_bytes(), self.classic.read_bytes()
        for target in ('pop2.hall_history.os.fsync', 'pathlib.Path.replace'):
            with self.subTest(target=target), patch(target, side_effect=OSError('full')):
                with self.assertRaises(OSError):
                    record_finish(candidate, self.classic)
                self.assertEqual((self.history.read_bytes(), self.classic.read_bytes()), before)
                self.assertFalse(list(self.history.parent.glob('.pop2-hall-*')))
        record_finish(candidate, self.classic)
        self.assertEqual(read_history(self.history), [original, candidate])

    def test_classic_failure_is_reported_without_losing_the_timed_result(self):
        save_hall([Entry('Old', 50)], self.classic)
        before = self.classic.read_bytes()
        win = finish()
        with patch('pop2.hall_of_fame.save_hall', side_effect=PermissionError()):
            history, saved, entries = record_finish(win, self.classic)
        self.assertIsNone(entries)
        self.assertEqual(history, [saved])
        self.assertEqual(read_history(self.history), [win])
        self.assertEqual(self.classic.read_bytes(), before)
        self.classic.write_text('broken', encoding='utf-8')
        self.assertIsNone(record_finish(finish(), self.classic)[2])
        self.assertEqual(self.classic.read_text(), 'broken')

    def test_bad_history_is_never_discarded_on_the_next_finish(self):
        item = finish()
        row = item.to_record()
        bad = [dict(row, id=''), dict(row, minutes=True), dict(row, minutes=0),
               dict(row, frames_remaining=720), dict(row, finished_at='2026-03-01'),
               dict(row, finished_at='0002-01-01T04:30:00+05:00'),
               dict(row, finished_at=None), dict(row, name=''), dict(row, name='Bad>'),
               dict(row, campaign=dict(row['campaign'], loads=True)), dict(row, unknown=5)]
        payloads = [b'{', b'\xff', b'[]', b'{"schema": 2, "finishes": []}',
                    b'{"schema": true, "finishes": []}', b'[' * 5000]
        payloads.extend(json.dumps(dict(schema=1, finishes=rows)).encode()
                        for rows in [[row, row], *([entry] for entry in bad)])
        for index, blob in enumerate(payloads):
            with self.subTest(index=index):
                self.history.write_bytes(blob)
                with self.assertRaises(ValueError):
                    record_finish(item, self.classic)
                self.assertEqual(self.history.read_bytes(), blob)
                self.assertFalse(self.classic.exists())

    def test_another_writer_is_never_overwritten(self):
        with updating(self.history):
            with self.assertRaises(OSError):
                record_finish(finish(), self.classic)
        self.assertFalse(self.history.exists())
        self.assertEqual(record_finish(finish(), self.classic)[1].name, 'Kid')
