"""Replay library navigation, storage and failure cases with synthetic recordings."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2 import ghost_files, replay_files, unfinished
from pop2.current_run import CurrentRun
from pop2.ghost_pose import DIED, RETRY
from pop2.ghost_track import Track
from pop2.hall_history import Finish, read_history
from pop2.hall_of_fame import HallOfFamePage, ReplayRow, history_path, record_finish
from pop2.hall_view import controls, hit
from pop2.replay_library import FavoriteRow
from pop2.replay_notes import Note, change_note, read_notes
from tests.test_ghost_track import TestResources, pose, run_for, segment
from tests.test_hall_history import finish


class LibraryTests(unittest.TestCase):
    def setUp(self):
        root = TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / 'hall.json'
        self.share = Path(root.name) / 'race.p2r'
        self.folder = ghost_files.directory(self.path)
        self.resources = TestResources()
        self.track = Track()
        for n in range(1, 15):
            segment(self.track, n, [pose(2), pose(3)])
        self.open()

    def open(self):
        self.hall = HallOfFamePage.browse(self.path)
        self.hall.speed.ghost.resources = self.resources
        self.lib = self.hall.library

    def create(self, name='Player', day=1, **options):
        campaign = replace(run_for(self.track), **options)
        row = Finish(name, replace(finish(day=day).victory, campaign=campaign))
        record_finish(row, self.path)
        self.assertTrue(ghost_files.save_finish(row, self.track, self.resources, self.path))
        return row

    def click(self, key, *, double=False):
        box = dict(controls(self.hall))[key]
        x, y = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        self.assertEqual(hit(self.hall, (), x, y), key)
        self.hall.hover(key, x=x, y=y)
        return self.hall.click(key, double=double, x=x)

    def test_empty_profile_can_import_watch_and_race_without_creating_a_score(self):
        self.assertIn('replays', self.hall.controls)
        self.hall.key('r')
        self.assertEqual(self.hall.focus, 'import')
        for _ in range(3):
            self.hall.key('End')
            self.hall.key('Right')
            self.assertEqual(self.hall.focus, 'import')
            self.assertEqual(self.hall.key('Return'), 'replay_import')
        visitor = Finish('Visitor', replace(finish().victory, campaign=run_for(self.track)))
        other = self.path.parent / 'other' / 'board.json'
        ghost_files.save_finish(visitor, self.track, self.resources, other)
        replay_files.export_replay(visitor, self.share, self.resources, other)
        self.lib.receive(self.hall, self.share)
        guest = self.lib.selected
        self.assertEqual(self.lib.tab, 'imported')
        self.assertNotIn('compare', self.hall.controls)
        self.assertEqual(self.click('highlights'), 'watch_route')
        self.hall.key('Escape')
        self.assertEqual(self.hall.focus, 'highlights')
        self.click('levels')
        self.assertEqual(self.hall.controls, ['back'])
        self.click('back')
        self.click('ghost')
        self.assertEqual(self.click('mode'), 'speedrun_update')
        self.assertEqual(self.hall.speed.clock.choice, guest.key)
        self.assertTrue(self.hall.speed.clock.enabled)
        self.assertEqual(self.hall.speed.ghost.settings.source, guest.key)
        self.click('back')
        self.assertEqual((self.hall.focus, self.lib.view), ('ghost', 'detail'))
        self.assertFalse(self.hall.history or self.hall.entries or self.path.exists())
        self.assertFalse(history_path(self.path).exists())
        self.open()
        self.click('replays')
        self.assertEqual((self.lib.tab, self.lib.visible), ('imported', [guest]))

    def pause(self):
        track = Track()
        segment(track, 1, [pose(2), pose(3), pose(3, flags=RETRY | DIED), pose(1)])
        segment(track, 2, [pose(4), pose(4, duration=6)])
        self.lib.current = CurrentRun.paused(track, run_for(track), 1)
        self.hall.key('r')

    def test_watch_the_active_run_last_completed_level_and_last_death_with_no_win(self):
        self.pause()
        self.assertEqual(self.hall.focus, 'current')
        self.hall.key('Return')
        self.assertEqual(self.lib.view, 'current')
        self.assertEqual(self.hall.controls, ['watch_current', 'last_level', 'last_death', 'save_replay', 'back'])
        for key, levels, ticks, marker in (('watch_current', [1, 2], 31, 'recording'),
                                            ('last_level', [1], 20, 'end'), ('last_death', [1], 10, 'death')):
            with self.subTest(key=key):
                self.assertEqual(self.click(key), 'watch_route')
                viewer = self.hall.speed.ghost.viewer
                self.assertEqual(list(viewer.track.levels), levels)
                self.assertEqual(viewer.total, ticks)
                self.assertEqual(viewer.highlights.events[-1].kind, marker)
                self.assertTrue(viewer.playing)
                viewer.jump(1, levels=True)
                viewer.seek(ticks + 100)
                self.assertEqual(viewer.position, ticks)
                self.assertFalse(viewer.playing)
                viewer.seek(-100)
                self.assertEqual(viewer.position, 0)
                self.hall.key('b')
                self.assertEqual(viewer.highlights.bookmarks.points, (0,))
                self.click('back')
                self.assertEqual((self.lib.view, self.hall.focus), ('current', key))
        self.click('back')
        self.assertEqual((self.lib.view, self.hall.focus), ('list', 'current'))
        self.hall.key('c')
        self.assertEqual(self.lib.view, 'current')
        self.assertFalse(self.history_exists())
        self.assertFalse(self.folder.exists())

    def history_exists(self):
        return self.path.exists() or history_path(self.path).exists()

    def test_only_the_library_reads_all_unfinished_headers_and_picks_up_new_snapshots(self):
        live = CurrentRun.paused(self.track, run_for(self.track), 13)
        first, _ = unfinished.save(live, self.resources, self.path)
        self.track.levels[14].append(pose(2))
        self.track.count += 1
        second, _ = unfinished.save(CurrentRun.paused(self.track, run_for(self.track), 13),
                                    self.resources, self.path)
        with patch.object(unfinished, '_header', wraps=unfinished._header) as header:
            self.open()
            self.assertTrue(self.lib.saved)
            self.assertEqual(header.call_count, 1)
            self.click('replays')
            self.assertCountEqual(self.lib.rows, [first, second])
            self.assertEqual(header.call_count, 3)
        self.click('back')
        unfinished.remove(first, self.path)
        self.click('replays')
        self.assertEqual(self.lib.rows, [second])

    def test_unfinished_replay_returns_to_favorites_and_never_appears_as_a_score_or_target(self):
        self.pause()
        self.click('current')
        self.click('save_replay')
        self.assertEqual((self.lib.tab, self.lib.view), ('unfinished', 'detail'))
        self.assertEqual(self.hall.controls, ['rename', 'favorite', 'replay', 'highlights', 'remove', 'back'])
        self.assertFalse(self.hall.can_compare)
        self.assertEqual(self.hall.key('e'), 'changed')
        self.assertEqual(self.hall.key('g'), 'changed')
        self.assertFalse(self.hall.speed.view)
        self.click('rename')
        self.hall.key('x', 'The fall')
        self.click('save')
        self.click('favorite')
        info = self.lib.selected
        self.assertEqual(self.lib.note(info), Note('The fall', True))
        self.click('replay')
        self.hall.key('b')
        self.hall.key('Escape')
        self.assertFalse(self.history_exists())
        self.open()
        self.click('replays')
        self.assertNotIn('current', self.hall.controls)
        self.assertEqual(self.lib.tab, 'unfinished')
        self.assertFalse(self.hall.speed.ghost.ids)
        self.assertFalse(self.hall.history or self.hall.best or self.hall.speed.imports)
        self.click('favorites')
        self.assertEqual(self.lib.visible, [info])
        self.assertEqual(self.lib.name(self.lib.visible[0]), 'The fall')
        self.click(ReplayRow(0))
        viewer = self.hall.speed.ghost.viewer
        self.assertEqual(viewer.highlights.bookmarks.points, (0,))
        self.assertEqual(viewer.highlights.events[-1].kind, 'recording')
        self.hall.key('Escape')
        self.click(0)
        self.click('highlights')
        self.assertTrue(self.hall.speed.ghost.viewer.reel)
        self.hall.key('Escape')
        self.click('remove')
        self.assertEqual(self.hall.focus, 'cancel')
        self.hall.key('Return')
        self.assertEqual(unfinished.saved(self.path), [info])
        self.click('remove')
        self.click('confirm', double=True)
        self.assertEqual(self.lib.view, 'remove')
        self.assertEqual(unfinished.saved(self.path), [info])
        self.hall.key('Escape')
        self.click('remove')
        self.click('confirm')
        self.assertFalse(unfinished.saved(self.path))
        self.assertFalse(self.lib.rows)
        self.assertFalse(self.history_exists())

    def test_empty_actions_are_not_focusable_and_a_save_failure_is_recoverable(self):
        track = Track()
        segment(track, 1, [pose(0)])
        self.lib.current = CurrentRun.paused(track, run_for(track), 0)
        self.click('replays')
        self.click('current')
        self.assertEqual(self.hall.controls, ['watch_current', 'save_replay', 'back'])
        self.assertEqual(set(dict(controls(self.hall))), set(self.hall.controls))
        self.hall.key('Down')
        self.assertEqual(self.hall.focus, 'save_replay')
        with patch.object(ghost_files, 'write_bytes', side_effect=PermissionError):
            self.hall.key('Return')
        self.assertTrue(self.lib.failed)
        self.assertEqual(self.lib.view, 'current')
        self.hall.key('Return')
        self.assertEqual(self.lib.view, 'detail')
        self.assertFalse(self.lib.failed)
        info = self.lib.selected
        self.click('back')
        self.click('current')
        self.click('save_replay')
        self.assertEqual(self.lib.selected, info)
        self.assertIn('Already', self.lib.notice)
        unfinished.path_for(info.key, self.path).unlink()
        self.click('replay')
        self.assertTrue(self.lib.failed)
        self.assertFalse(self.hall.speed.view)
        self.click('remove')
        self.click('confirm')
        self.assertTrue(self.lib.failed)
        self.assertEqual(self.lib.view, 'detail')
        self.assertFalse(self.history_exists())

    def test_only_recorded_wins_and_their_own_names_are_shared(self):
        original = self.create('André')
        record_finish(finish('Time only'), self.path)
        self.open()
        self.click('replays')
        self.assertEqual(self.lib.visible, [original])
        self.click(0)
        self.hall.key('n')
        self.assertTrue(self.hall.editing and self.hall.selected_name)
        self.hall.key('a', 'My <local>\n title')
        self.assertEqual(self.hall.draft, 'My local title')
        self.hall.key('Return')
        self.hall.key('f')
        self.assertEqual(self.lib.note(original), Note('My local title', True))
        self.assertEqual(self.hall.key('e'), 'replay_export')
        self.lib.send(self.hall, self.share)
        self.assertFalse(self.lib.failed)
        self.assertNotIn(b'local title', self.share.read_bytes())
        self.click('back')
        self.lib.receive(self.hall, self.share)
        guest = self.lib.selected
        self.assertEqual(guest.name, original.name)
        self.assertEqual(self.lib.note(guest), Note())
        self.click('favorite')
        self.click('rename')
        self.hall.key('x', 'Guest')
        self.click('save')
        self.click('back')
        self.lib.receive(self.hall, self.share)
        self.assertIn('Already', self.lib.notice)
        self.assertEqual(self.lib.note(guest), Note('Guest', True))
        self.open()
        self.click('replays')
        self.click('favorites')
        self.assertEqual({self.lib.name(row) for row in self.lib.visible}, {'Guest', 'My local title'})
        self.assertEqual(read_history(history_path(self.path))[0], original)
        self.assertEqual(len(self.hall.history), 2)

    def test_favorite_and_play_hit_boxes_do_not_open_details_or_move_the_board(self):
        rows = [self.create(str(i), i) for i in range(7)]
        self.open()
        self.click('history')
        self.click('next')
        self.click('replays')
        self.assertEqual(self.lib.pages, 2)
        for i in range(5):
            self.click(FavoriteRow(i))
        self.assertTrue(self.hall.turn_page(1))
        self.hall.key('f')
        self.assertEqual(self.click(ReplayRow(1)), 'watch_route')
        self.hall.key('Escape')
        self.assertEqual((self.lib.page, self.hall.focus, self.lib.view), (1, 1, 'list'))
        self.assertEqual(self.lib.visible[1], rows[0])
        self.click('favorites')
        self.assertEqual(self.lib.pages, 2)
        self.hall.key('End')
        self.click(FavoriteRow(0))
        self.assertEqual((self.lib.page, self.lib.pages, self.hall.focus), (0, 1, 4))
        self.click(4)
        self.click('favorite')
        self.click('back')
        self.assertEqual(len(self.lib.rows), 4)
        self.assertEqual(self.hall.focus, 3)
        self.click('back')
        self.assertEqual((self.hall.tab, self.hall.page, self.hall.focus), ('history', 1, 'replays'))

    def test_rename_escape_letters_empty_title_and_write_failure_leave_the_result_alone(self):
        original = self.create()
        self.open()
        self.click('replays')
        self.click(0)
        self.assertNotIn('remove', self.hall.controls)
        self.click('rename')
        self.click('letters')
        self.click(1)
        self.click('case')
        self.click(2)
        self.assertEqual(self.hall.draft, 'Bc')
        self.hall.key('Escape')
        self.assertFalse(self.hall.keyboard)
        with patch('pop2.replay_notes.write_json', side_effect=OSError):
            self.click('save')
        self.assertTrue(self.hall.error and self.hall.editing)
        self.assertEqual(self.hall.draft, 'Bc')
        self.click('save')
        self.assertEqual(self.lib.name(original), 'Bc')
        self.click('rename')
        self.hall.key('x', 'Unused')
        self.hall.key('Escape')
        self.assertEqual(self.lib.name(original), 'Bc')
        self.click('rename')
        self.hall.key('Delete')
        self.hall.key('Return')
        self.assertEqual(self.lib.name(original), 'Player')
        self.assertEqual(read_notes(self.path), {})
        self.assertEqual(read_history(history_path(self.path)), [original])

    def test_two_windows_preserve_unrelated_changes_and_newer_metadata(self):
        row = self.create()
        self.open()
        self.click('replays')
        change_note(row, self.path, title='Second window')
        self.click(FavoriteRow(0))
        self.assertEqual(read_notes(self.path)[row.key], Note('Second window', True))
        notes = self.folder / 'library.json'
        for data in (b'?', b'{"schema":123,"notes":{}}', b'{"schema":1,"notes":{"bad":{}}}'):
            notes.write_bytes(data)
            self.open()
            self.click('replays')
            self.assertTrue(self.lib.notes_error)
            self.click(FavoriteRow(0))
            self.assertTrue(self.lib.failed)
            self.assertEqual(notes.read_bytes(), data)
            self.assertEqual(self.click(ReplayRow(0)), 'watch_route')
            self.hall.key('Escape')

    def test_cancel_and_double_click_do_not_remove_anything_and_confirm_keeps_the_source(self):
        row = self.create()
        self.open()
        self.click(0)
        self.assertEqual(self.click('export'), 'replay_export')
        self.lib.send(self.hall, self.share)
        self.click('back')
        self.click('replays')
        self.lib.receive(self.hall, self.share)
        guest = self.lib.selected
        self.click('favorite')
        self.click('ghost')
        self.click('mode')
        self.click('back')
        self.click('remove')
        self.assertEqual(self.hall.focus, 'cancel')
        self.hall.key('Return')
        self.assertEqual(self.lib.view, 'detail')
        self.click('remove')
        self.click('confirm', double=True)
        self.assertEqual(replay_files.imported(self.path), [guest])
        self.assertEqual(self.click('confirm'), 'speedrun_update')
        self.assertEqual((self.hall.speed.clock.choice, self.hall.speed.clock.target), ('clock', None))
        self.assertTrue(self.share.exists())
        self.assertEqual(ghost_files.available(self.path), {row.key})
        self.assertEqual(self.lib.rows, [])
        self.lib.receive(self.hall, self.share)
        self.assertTrue(self.lib.note(guest).favorite)

    def test_damaged_and_local_files_get_feedback_without_mutating_the_library(self):
        row = self.create('..\\bad:/name')
        suggested = replay_files.suggested_name(row)
        self.assertEqual(Path(suggested).name, suggested)
        self.assertFalse(set('<>:"/\\|?*') & set(suggested))
        self.open()
        self.click('replays')
        private = self.folder / (row.key + '.p2r')
        self.lib.receive(self.hall, private)
        self.assertTrue(self.lib.failed)
        self.assertIn('Export', self.lib.notice)
        self.share.write_bytes(b'wrong')
        self.lib.receive(self.hall, self.share)
        self.assertTrue(self.lib.failed)
        self.assertEqual(self.lib.rows, [row])
        self.assertFalse(self.hall.speed.imports)
        private.unlink()
        self.assertEqual(self.click(ReplayRow(0)), 'changed')
        self.assertTrue(self.lib.failed)
        self.assertEqual(self.hall.visible, [row])

    def test_assisted_recording_can_be_watched_but_not_selected_for_racing(self):
        self.create(assisted=True)
        self.create()
        self.open()
        self.click('replays')
        self.click(next(i for i, f in enumerate(self.lib.visible) if not f.ranked))
        self.assertNotIn('ghost', self.hall.controls)
        self.assertNotIn('compare', self.hall.controls)
        self.lib.send(self.hall, self.share)
        self.click('back')
        self.lib.receive(self.hall, self.share)
        self.assertNotIn('ghost', dict(controls(self.hall)))
        self.assertNotIn('compare', dict(controls(self.hall)))
        self.assertEqual(self.click('replay'), 'watch_route')
        self.hall.key('Escape')
        self.click('back')
        self.click('back')
        self.click('speedrun')
        self.click('target')
        self.assertNotIn('imported', self.hall.controls)
