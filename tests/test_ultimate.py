"""Race-only composites built from actual private and exchanged files."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2 import ghost_files, replay_files
from pop2.campaign_timer import CampaignTimer
from pop2.ghost_race import locate
from pop2.ghost_track import Track
from pop2.hall_history import Finish, ranking
from pop2.hall_of_fame import record_finish
from pop2.speedrun import COMMUNITY, PERSONAL, Records
from pop2.ultimate import SEGMENTS, UltimateRead, assemble
from tests.test_ghost_track import TestResources, pose, run_for, segment
from tests.test_hall_history import finish


class Library:
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'one' / 'hall.json'
        self.outside = self.path.parent.parent / 'two' / 'hall.json'
        self.resources = TestResources()
        self.history, self.guests = [], []

    def result(self, name, lengths=None, *, x=111, entry=1, share=False, save=True, **flags):
        track = Track()
        for level in range(1, 15):
            count = (lengths or {}).get(level, 6)
            segment(track, level, [pose(level, x=x)] * count, entry if level == 7 else 1)
        run = replace(run_for(track), **flags)
        victory = replace(finish().victory, campaign=run)
        result = Finish(name, victory)
        path = self.outside if share else self.path
        if save:
            self.assertTrue(ghost_files.save_finish(result, track, self.resources, path))
        if share:
            file = self.outside.with_name('shared.p2r')
            replay_files.export_replay(result, file, self.resources, path)
            result, _ = replay_files.import_replay(file, self.resources, self.path)
            self.guests.append(result)
        else:
            record_finish(result, self.path)
            self.history.append(result)
        return result

    def records(self, *, no_loads=False):
        return Records(self.history, imports=self.guests, uninterrupted=no_loads)

    def private(self, finish):
        return ghost_files.directory(self.path) / (finish.key + '.p2r')

    def files(self):
        return {f: f.read_bytes() for f in self.path.parent.rglob('*') if f.is_file()}


class UltimateTests(Library, unittest.TestCase):
    def test_pair_is_a_single_route_and_sections_change_only_at_level_boundaries(self):
        a = self.result('Left', {1: 2, 6: 5, 7: 2}, x=115)
        b = self.result('Right', {2: 3, 6: 1, 7: 5}, x=231, entry=2)
        before = self.files()
        records = self.records()
        plan = assemble(records, self.resources, self.path)
        self.assertEqual(list(plan.segments), list(SEGMENTS))
        self.assertEqual(plan.theoretical, records.theoretical)
        self.assertEqual(plan.target, records.theoretical)
        self.assertIsNone(plan.target.finish)
        self.assertIsNone(plan.target.split(6))
        self.assertEqual(plan.segments[1].recording, a)
        self.assertEqual(plan.segments[2].recording, b)
        self.assertEqual(plan.segments[6].recording, b)
        self.assertEqual(plan.segments[6].recorded, 30)
        self.assertEqual((plan.levels[6].ticks, plan.levels[7].ticks, plan.levels[7].entry), (5, 25, 2))
        self.assertNotEqual(plan.segments[6].recorded, records.best[6] + records.best[7])
        self.assertEqual(plan.levels[2].start, 10)
        self.assertEqual(ghost_files.read_finish(b, self.resources, self.path).levels[2].start, 30)
        live = Track()
        for level in range(1, 15):
            part = plan.levels[level]
            self.assertEqual(part.start, live.ticks)
            run = run_for(live)
            saved = run.to_record()
            actual = locate(plan, live, run, level, level, 2)
            self.assertEqual(actual.pose.x, 115 if plan.segments[6 if level == 7 else level].recording == a else 231)
            self.assertEqual(run.to_record(), saved)
            if level == 7:
                self.assertEqual(locate(plan, live, run, 7, 7, 1), (None, None))
            segment(live, level, [pose(level)] * (part.ticks // 5), part.entry)
        self.assertEqual((live.ticks, self.files()), (plan.target.ticks, before))
        self.assertEqual(ranking(self.history), records.runs)
        self.assertNotIsInstance(plan, Track)

    def test_corrupt_missing_and_mismatched_clips_do_not_erase_the_faster_clock(self):
        self.result('Times only', {1: 1}, save=False)
        broken = self.result('Broken', {2: 1})
        wrong = self.result('Wrong owner', {3: 1})
        real = self.result('Next fastest', {1: 3, 2: 4, 3: 5})
        self.private(broken).write_bytes(b'bad')
        self.private(wrong).write_bytes(self.private(real).read_bytes())
        before = self.files()
        plan = assemble(self.records(), self.resources, self.path)
        self.assertEqual(plan.theoretical, self.records().theoretical)
        self.assertEqual(plan.target.ticks, real.ticks)
        self.assertEqual(plan.segments[1].best, 5)
        self.assertTrue(all(s.recording == real for s in plan.segments.values()))
        self.assertEqual(plan.levels[4].start, 60)
        self.assertEqual(self.files(), before)
        self.private(real).unlink()
        plan = assemble(self.records(), self.resources, self.path)
        self.assertEqual(plan.target, plan.theoretical)
        self.assertTrue(plan.target.ticks)
        self.assertFalse(plan.levels)
        self.assertTrue(all(s.recorded is None for s in plan.segments.values()))

    def test_personal_only_and_community_respect_eligibility_filters_and_ties(self):
        local = self.result('Own')
        resumed = self.result('Resumed', {3: 2}, loads=1)
        self.result('Assisted', {1: 1}, assisted=True)
        self.result('Partial', {2: 1}, partial=True)
        self.result('Visitor', {1: 1, 6: 1}, share=True, assisted=True)
        visitor = self.result('Guest', {2: 2, 6: 1, 7: 4}, share=True, entry=2)
        guest_load = self.result('Resumed guest', {4: 1}, share=True, loads=1)
        baseline = self.records()
        with patch.object(replay_files, 'read_import', side_effect=AssertionError('Unexpected guest')):
            personal = assemble(baseline, self.resources, self.path)
        self.assertEqual(personal.segments[3].recording, resumed)
        self.assertEqual(personal.target, baseline.theoretical)
        community = assemble(baseline, self.resources, self.path, COMMUNITY)
        self.assertEqual(community.segments[1].recording, resumed)
        self.assertEqual(community.segments[2].recording, visitor)
        self.assertEqual(community.segments[4].recording, guest_load)
        self.assertEqual(community.segments[6].recording, visitor)
        self.assertEqual(community.levels[7].entry, 2)
        strict = assemble(self.records(no_loads=True), self.resources, self.path, COMMUNITY)
        self.assertEqual(strict.segments[1].recording, local)
        self.assertEqual(strict.segments[3].recording, local)
        self.assertEqual(strict.segments[4].recording, local)
        self.assertEqual(strict.segments[6].recording, visitor)
        self.assertTrue(strict.uninterrupted)
        self.assertEqual(baseline.theoretical, self.records().theoretical)
        self.assertEqual(baseline.best[2], 30)
        self.assertEqual(baseline.pair, 60)

    def test_visitor_requires_an_intact_import_even_when_calculating_theoretical_time(self):
        visitor = self.result('Guest only', {2: 2}, share=True)
        records = self.records()
        self.assertIsNone(assemble(records, self.resources, self.path).target)
        plan = assemble(records, self.resources, self.path, COMMUNITY)
        self.assertEqual(plan.target.ticks, visitor.ticks)
        self.assertEqual(plan.theoretical.ticks, visitor.ticks)
        replay_files.remove_import(visitor, self.path)
        empty = assemble(records, self.resources, self.path, COMMUNITY)
        self.assertIsNone(empty.target)
        self.assertIsNone(empty.theoretical)
        self.assertFalse(empty.levels or empty.segments)
        self.assertFalse(self.path.exists())

    def test_decode_only_distinct_winners_and_strip_their_playback_payloads(self):
        for i in range(9):
            self.result(str(i), {1: 7 + i, 2: 8 + i})
        a = self.result('A', {1: 1})
        b = self.result('B', {2: 1})
        tracks = {}
        read = ghost_files.read_finish

        def decode(finish, *args, **kwargs):
            track = tracks[finish.key] = read(finish, *args, **kwargs)
            for section in track.levels.values():
                section.stage.data.extend(b'stage')
            return track

        with patch.object(ghost_files, 'read_finish', side_effect=decode) as calls:
            plan = assemble(self.records(), self.resources, self.path)
        self.assertEqual(calls.call_count, 2)
        self.assertEqual(set(tracks), {a.key, b.key})
        self.assertFalse(any(section.stage.data for section in plan.levels.values()))
        self.assertEqual(tracks[b.key].levels[2].start, 30)
        self.assertEqual(plan.levels[2].start, 5)
        self.assertIsNot(tracks[b.key].levels[2], plan.levels[2])

    def test_background_read_only_scans_guests_for_community_and_never_publishes_a_cancelled_result(self):
        a = self.result('A')
        with patch.object(replay_files, 'imported', side_effect=AssertionError('Unexpected scan')):
            read = UltimateRead(PERSONAL, False, self.resources, self.path)
            read.future.result(timeout=5)
        self.assertTrue(read.done())
        self.assertEqual(read.checked, 1)
        self.assertEqual(read.result().target.ticks, a.ticks)
        read.cancel()
        self.assertIsNone(read.result())
        self.assertEqual(locate(read.future.result(), Track(), CampaignTimer(), 1, 3, 1), (None, None))
