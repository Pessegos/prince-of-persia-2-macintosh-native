"""Race-only composites built from actual private and exchanged files."""

from dataclasses import replace
import gc
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2 import ghost_files, replay_files
from pop2.campaign_timer import CampaignTimer
from pop2.ghost_race import Ghost, locate
from pop2.ghost_track import Track
from pop2.hall_history import Finish, ranking
from pop2.hall_of_fame import HallOfFamePage, history_path, record_finish
from pop2.practice import PracticeOptions
from pop2.preferences import Preferences
from pop2.speedrun import COMMUNITY, PERSONAL, Records, Speedrun
from pop2.ultimate import SEGMENTS, UltimateRead, assemble
from tests.test_ghost_track import TestResources, pose, run_for, segment
from tests.test_hall_history import finish


class Library:
    @classmethod
    def setUpClass(cls):
        # A previous hidden Tk scene can still be waiting for collection
        # when UltimateRead starts assembling a route in the background.
        gc.collect()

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
    def test_selected_player_scopes_both_columns_including_the_paired_ruins(self):
        slow = self.result('PESS', {1: 5, 6: 4, 7: 3})
        fast = self.result('Pess', {1: 2, 6: 2, 7: 4}, entry=2)
        clock_only = self.result('pess', {1: 1}, save=False)
        other = self.result('Mariana', {2: 1, 6: 1, 7: 1})
        self.result('Pess', {3: 1}, share=True)
        records = self.records()
        with patch.object(ghost_files, 'read_finish', wraps=ghost_files.read_finish) as read:
            plan = assemble(records, self.resources, self.path, player='Pess')
        self.assertTrue(all(call.args[0] in (slow, fast) for call in read.call_args_list))
        self.assertEqual(plan.segments[1].fastest, clock_only)
        self.assertEqual(plan.segments[1].recording, fast)
        self.assertEqual(plan.segments[6].recording, fast)
        self.assertEqual((plan.levels[6].ticks, plan.levels[7].ticks, plan.levels[7].entry), (10, 20, 2))
        self.assertTrue(all(row.fastest.player == 'pess' and row.recording.player == 'pess'
                            for row in plan.segments.values()))
        self.assertEqual(plan.theoretical, Records([slow, fast, clock_only]).theoretical)
        self.assertEqual(plan.target, Records([slow, fast]).theoretical)
        self.assertIn(other, records.runs)
        with self.assertRaises(ValueError):
            assemble(records, self.resources, self.path, COMMUNITY, personal=plan)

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


class ActiveUltimateTests(Library, unittest.TestCase):
    def restore(self, **kw):
        prefs = Preferences(**(dict(speedrun_timer=True, speedrun_target=PERSONAL, ghost_mode='level') | kw))
        with patch('pop2.hall_of_fame.HALL_PATH', self.path):
            self.clock = Speedrun.from_preferences(prefs)
            self.ghost = Ghost.from_preferences(prefs, self.clock, self.resources)
            if self.ghost.loading:
                self.ready()

    def ready(self):
        self.ghost.loading.future.result(timeout=5)
        self.assertTrue(self.ghost.poll(self.clock))
        self.assertIsNone(self.ghost.loading)

    def test_restore_name_matches_equivalent_spelling_and_never_borrows_a_faster_run(self):
        win = self.result('Joa\u0303o', loads=1)
        self.result('Mariana', {1: 2})
        self.restore(speedrun_ultimate_player='JOÃO')
        self.assertEqual(self.clock.target.ticks, win.ticks)
        self.assertEqual(self.clock.ultimate.segments[1].recording, win)
        self.assertEqual(self.clock.choices()['speedrun_ultimate_player'], 'JOÃO')
        self.clock.uninterrupted = True
        self.clock.refresh(self.history)
        self.ghost.bind(self.clock, self.resources, self.path)
        self.ready()
        self.assertIsNone(self.clock.target)
        self.assertIsNone(self.ghost.reference)
        self.assertEqual(self.clock.ultimate.player, 'JOÃO')
        self.restore(speedrun_ultimate_player='Missing')
        self.assertIsNone(self.clock.target)
        self.assertIsNone(self.ghost.reference)
        self.clock.select(self.records(), 'best')
        self.assertEqual(self.clock.choices()['speedrun_ultimate_player'], '')

    def test_restore_filters_and_alt_g_only_save_the_source_and_preferences(self):
        local = self.result('Own')
        self.result('Loaded', {3: 1}, loads=1)
        guest = self.result('Visitor', {2: 3}, share=True)
        before = self.files()
        self.restore(speedrun_target=COMMUNITY, speedrun_no_loads=True, ghost_opacity=75, ghost_style='gold')
        clock, ghost = self.clock, self.ghost
        self.assertEqual(ghost.source, COMMUNITY)
        self.assertEqual(clock.ultimate.segments[2].recording, guest)
        self.assertEqual(clock.ultimate.segments[3].recording, local)
        self.assertIs(clock.ultimate, ghost.reference)
        self.assertIs(clock.target, ghost.reference.target)
        self.assertEqual(clock.choices(), dict(speedrun_timer=True, speedrun_target=COMMUNITY,
                                                speedrun_ultimate_player='',
                                                speedrun_no_loads=True, practice_timer=True))
        old = clock.target
        self.assertFalse(ghost.toggle(clock, practicing=False))
        self.assertTrue(ghost.toggle(clock, practicing=False))
        ghost.bind(clock, self.resources, self.path, background=True)
        self.assertIsNone(ghost.loading)
        self.assertIs(clock.target, old)
        self.assertEqual((ghost.mode, ghost.style, ghost.opacity), ('level', 'gold', 75))
        self.assertEqual(self.files(), before)

    def test_pending_personal_read_is_reused_only_for_the_same_player(self):
        self.result('Pess', {1: 1})
        mariana = self.result('Mariana', {2: 1})
        self.restore(speedrun_timer=False, ghost_mode='off', speedrun_ultimate_player='Pess')
        clock, ghost = self.clock, self.ghost
        ghost.toggle(clock, practicing=False)
        ghost.bind(clock, self.resources, self.path, background=True)
        first = ghost.loading
        ghost.bind(clock, self.resources, self.path, background=True)
        self.assertIs(ghost.loading, first)
        clock.ultimate_player = 'Mariana'
        ghost.bind(clock, self.resources, self.path, background=True)
        self.assertTrue(first.cancelled.is_set())
        self.ready()
        self.assertEqual(clock.ultimate.player, 'Mariana')
        self.assertEqual(ghost.reference.segments[1].recording, mariana)
        # A completed read can also be superseded before its main-thread poll.
        clock.refresh(self.history)
        ghost.bind(clock, self.resources, self.path, background=True)
        clock.ultimate_player = 'Pess'
        self.ready()
        self.assertIsNone(clock.ultimate)
        self.assertIsNone(ghost.reference)

    def test_hidden_source_is_idle_and_new_target_wins_a_race_with_pending_read(self):
        a = self.result('A')
        self.restore(speedrun_timer=False, ghost_mode='off')
        clock, ghost = self.clock, self.ghost
        self.assertIsNone(clock.ultimate)
        self.assertIsNone(ghost.loading)
        ghost.toggle(clock, practicing=False)
        clock.ensure_target()
        ghost.bind(clock, self.resources, self.path, background=True)
        first = ghost.loading
        ghost.bind(clock, self.resources, self.path, background=True)
        self.assertIs(ghost.loading, first)
        clock.select(self.records(), a.key)
        ghost.bind(clock, self.resources, self.path)
        self.assertTrue(first.cancelled.is_set())
        self.assertIsNone(clock.ultimate)
        self.assertEqual(ghost.source, a.key)
        self.assertEqual(clock.target.finish, a)
        self.assertFalse(ghost.poll(clock))

    def test_community_can_restore_an_import_even_if_local_history_is_unreadable(self):
        self.result('Own')
        guest = self.result('Guest', {3: 2}, share=True)
        history_path(self.path).write_bytes(b'{"schema":999}')
        before = self.files()
        hall = HallOfFamePage.browse(self.path)
        self.assertTrue(hall.history_error)
        records = Records(hall.history, imports=hall.speed.imports)
        preview = assemble(records, self.resources, self.path, COMMUNITY)
        self.assertEqual(preview.segments[3].recording, guest)
        self.restore(speedrun_target=COMMUNITY)
        self.assertEqual(self.clock.target, preview.target)
        self.assertIsNotNone(self.ghost.reference)
        self.restore(speedrun_target=PERSONAL)
        self.assertIsNone(self.clock.target)
        self.assertIsNone(self.ghost.reference)
        self.assertEqual(self.files(), before)

    def test_clock_only_still_uses_recorded_pace_and_absent_recordings_use_local_times(self):
        self.result('Fast', {1: 1}, save=False)
        replay = self.result('Recorded')
        self.restore(ghost_mode='off')
        self.assertEqual(self.clock.target.ticks, replay.ticks)
        self.assertIsNone(self.ghost.reference)
        self.private(replay).unlink()
        self.restore()
        self.assertEqual(self.clock.target.ticks, self.records().theoretical.ticks)
        self.assertIsNone(self.ghost.reference)
        self.assertFalse(self.clock.ultimate.levels)

    def test_ghost_settings_and_practice_use_the_same_verified_branch(self):
        self.result('Branch', {6: 4, 7: 3}, entry=2)
        self.restore()
        speed = HallOfFamePage.browse(self.path).speed
        speed.clock, speed.ghost.settings = self.clock, self.ghost
        speed.ghost.resources = self.resources
        target = self.clock.target
        speed.open(self.history)
        speed.ghost.open(speed)
        self.assertTrue(speed.ghost.active(speed.clock))
        self.assertNotIn('watch', speed.controls)
        self.assertIn('mode', speed.controls)
        for key in ('style', 'opacity', 'practice_mode', 'practice_mode'):
            speed.focus = key
            self.assertEqual(speed.activate(), 'speedrun_update')
            self.ghost.bind(self.clock, self.resources, self.path)
        self.assertIs(self.clock.target, target)
        self.assertEqual((self.ghost.mode, self.ghost.practice), ('level', 'run'))
        trial = self.ghost.practice_target(self.clock)
        self.assertEqual(PracticeOptions(6, paired=True).reference(*trial), 35)
        self.assertIsNone(PracticeOptions(6).reference(*trial, exit_taken=1))
        self.assertEqual(PracticeOptions(6).reference(*trial, exit_taken=2), 20)
        self.assertIsNone(PracticeOptions(7).reference(*trial))
        self.assertEqual(PracticeOptions(7, entry=2).reference(*trial), 15)
        speed.back()
        speed.focus = 'no_loads'
        self.assertEqual(speed.activate(), 'speedrun_update')
        self.assertIsNone(self.clock.target)
        self.ghost.bind(self.clock, self.resources, self.path)
        self.ready()
        self.assertTrue(self.clock.ultimate.uninterrupted)
        self.assertIs(self.ghost.reference, self.clock.ultimate)
