"""Hall navigation and victory confirmation, using only temporary score files."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2 import ghost_files
from pop2.game_menu import GameMenu
from pop2.hall_history import Finish, read_history
from pop2.hall_of_fame import Entry, HallOfFamePage, ReplayRow, history_path, record_finish, save_hall
from pop2.hall_view import best_message, controls, date_label
from tests.test_hall_history import finish


class HallPageTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'hall.json'
        self.history = history_path(self.path)
        self.menu = GameMenu(page='hall')

    def win(self, item):
        self.menu.hall_page = HallOfFamePage.after_victory(
            item.victory.minutes, self.path, victory=item.victory)
        return self.menu.hall_page

    def browse(self):
        self.menu.hall_page = HallOfFamePage.browse(self.path)
        return self.menu.hall_page

    def press(self, *keys):
        for key in keys:
            action = self.menu.key(key, char=key if len(key) == 1 else '')
        return action

    def click(self, target):
        page = self.menu.hall_page
        boxes = dict(enumerate(self.menu.BUTTONS) if page.confirming else controls(page))
        x0, y0, x1, y1 = boxes[target]
        point = ((x0 + x1) // 2, (y0 + y1) // 2)
        self.assertEqual(self.menu.hit(*point), target)
        self.menu.hover(*point)
        return self.menu.click(*point)

    def test_browsing_a_legacy_only_hall_or_cancelling_a_new_name_never_writes(self):
        save_hall([Entry(name, 70) for name in 'ABCDE'], self.path)
        before = self.path.read_bytes()
        page = self.browse()
        self.assertEqual((page.tab, page.visible), ('best', []))
        self.press('Left')
        self.assertEqual(page.tab, 'classic')
        self.assertEqual(len(page.entries), 5)
        self.assertEqual(self.press('Escape'), 'hall_close')
        page = self.win(finish())
        self.press('Return')
        self.assertTrue(page.error)
        self.assertTrue(page.editing)
        self.press('K', 'i', 'd', 'Return', 'Escape')
        self.assertFalse(page.confirming)
        self.assertEqual(page.draft, 'Kid')
        self.assertEqual(self.press('Escape'), 'hall_close')
        self.assertEqual(self.click('skip'), 'hall_close')
        self.assertFalse(self.history.exists())
        self.assertEqual(before, self.path.read_bytes())

    def test_failure_retains_the_draft_and_retry_only_records_the_finish_once(self):
        original = finish()
        page = self.win(original)
        self.assertEqual(self.press('K', 'i', 'd', 'Return', 'Return'), 'hall_saved')
        with patch('pop2.hall_history.os.fsync', side_effect=OSError('full')):
            self.assertFalse(page.save())
        self.assertTrue(page.editing)
        self.assertTrue(page.error)
        self.assertFalse(self.path.exists())
        self.assertEqual(page.draft, 'Kid')
        self.assertEqual(self.press('Return', 'Return'), 'hall_saved')
        self.assertTrue(page.save())
        self.assertTrue(page.celebrating)
        self.assertEqual(page.detail, original)
        self.assertTrue(page.comparison.first)
        self.assertEqual(self.press('Return'), 'hall_close')
        again = self.win(original)
        self.assertTrue(again.saved)
        self.assertFalse(again.editing)
        self.assertEqual(again.detail, original)
        self.assertEqual(self.browse().history, [original])
        self.assertEqual(read_history(self.history), [original])

    def test_unavailable_history_is_visible_and_cannot_replace_existing_scores(self):
        save_hall([Entry('Previous', 75)], self.path)
        before = self.path.read_bytes()
        self.history.write_bytes(b'old?')
        page = self.browse()
        self.assertTrue(page.history_error)
        self.assertEqual(page.entries, [Entry('Previous', 75)])
        page = self.win(finish())
        self.assertTrue(page.history_error)
        self.press('A', 'Return', 'Return')
        self.assertFalse(page.save())
        self.assertEqual(self.history.read_bytes(), b'old?')
        self.assertEqual(self.path.read_bytes(), before)

    def test_dates_outside_the_system_localtime_range_still_display(self):
        row = dict(finish().to_record(), finished_at='1890-07-12T12:00:00+00:00')
        self.assertTrue(date_label(Finish.from_record(row)).endswith(' Jul 1890'))

    def test_reuse_name_or_replace_it_with_the_first_letter(self):
        record_finish(finish('Iris', 8300), self.path)
        page = self.win(finish('Iris', 6000))
        self.assertEqual(page.draft, 'Iris')
        self.assertTrue(page.selected_name)
        self.assertEqual(self.press('Return', 'Return'), 'hall_saved')
        self.assertTrue(page.save())
        self.assertEqual(page.comparison.previous_best, 8300)
        self.assertEqual(best_message(page.detail, page.comparison), ('Personal best!', 'Improved by 0:38.33'))
        page = self.win(finish())
        self.press('N', 'o', 'v', 'a', 'Home', 'Right', 'Delete', 'e')
        self.assertEqual(page.draft, 'Neva')
        self.press('Return', 'Left', 'Return')
        self.assertTrue(page.editing)
        self.assertEqual(self.click('save'), 'changed')
        self.assertEqual(self.click(1), 'hall_saved')
        self.assertTrue(page.save())
        self.assertEqual(read_history(self.history)[-1].name, 'Neva')

    def test_history_contains_every_result_and_remembers_the_selected_page(self):
        runs = [finish(str(i), 6000 + i, day=i, partial=i == 9, assisted=i == 8,
                       loads=int(i == 0)) for i in range(13)]
        for run in runs:
            record_finish(run, self.path)
        before = self.history.read_bytes(), self.path.read_bytes()
        page = self.browse()
        self.assertEqual(page.visible, runs[:5])
        self.click('filter')
        self.assertEqual(page.visible, runs[1:6])
        self.press('Right')
        self.assertEqual(page.tab, 'history')
        self.assertEqual(page.pages, 3)
        self.assertEqual(page.visible, runs[-1:-6:-1])
        self.click('next')
        self.press('Down', 'Return')
        self.assertEqual(page.detail, runs[6])
        self.assertFalse(page.turn_page(1))
        self.click('levels')
        self.assertTrue(page.levels)
        self.press('Escape', 'Escape')
        self.assertIsNone(page.detail)
        self.assertEqual((page.page, page.focus), (1, 1))
        self.press('End')
        self.assertEqual(page.visible, runs[2::-1])
        self.assertFalse(page.turn_page(1))
        self.press('Prior', 'Prior')
        self.assertEqual(page.page, 0)
        self.click(3)
        self.assertIsNone(page.comparison.rank)
        self.assertEqual(best_message(page.detail, page.comparison)[0], 'Partial')
        self.click('back')
        self.click('classic')
        self.assertEqual(self.click('close'), 'hall_close')
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes()), before)

    def test_three_tabs_fill_the_strip_and_horizontal_keys_still_wrap(self):
        page = self.browse()
        # Both ends of the strip belong to the outer tabs, even from History.
        for x, tab in ((58, 'best'), (454, 'classic')):
            self.click('history')
            self.assertEqual(self.menu.hit(x, 80), tab)
            self.menu.click(x, 80)
            self.assertEqual(page.tab, tab)
        self.press('Right')
        self.assertEqual(page.tab, 'best')
        self.press('Left')
        self.assertEqual(page.tab, 'classic')

    def test_play_marks_are_separate_from_details_without_adding_steps_between_rows(self):
        recorded, solo = finish('Same', day=1), finish('Same', 6100, day=2)
        for item in (recorded, solo):
            record_finish(item, self.path)
        page = self.browse()
        page.speed.ghost.ids.add(recorded.victory.id)
        for tab, index in (('best', 0), ('history', 1)):
            self.click(tab)
            boxes = dict(controls(page))
            mark = ReplayRow(index)
            self.assertNotIn(ReplayRow(1 - index), boxes)
            x, y, right, bottom = boxes[mark]
            self.assertGreaterEqual(right - x, 16)
            self.assertGreaterEqual(bottom - y, 16)
            for point in ((x, y), (right - 1, bottom - 1)):
                self.assertEqual(self.menu.hit(*point), mark)
            for column in (x - 1, right, 100, 355):
                self.assertEqual(self.menu.hit(column, y), index)
            self.assertEqual(self.menu.hit(x, boxes[1 - index][1] + 12), 1 - index)
            self.menu.hover(x, y)
            self.assertEqual(page.focused_row, index)
            self.press('Down' if index == 0 else 'Up')
            self.assertEqual(page.focus, 1 - index)
            self.menu.hover(x, y)
            self.menu.hover(-1, -1)
            self.assertEqual(page.focus, index)
            self.press('Return')
            self.assertEqual(page.detail, recorded)
            self.assertIn('replay', page.controls)
            self.assertIn('ghost', page.controls)
            self.click('back')
            self.click(1 - index)
            self.assertEqual(page.detail, solo)
            self.assertNotIn('replay', dict(controls(page)))
            self.assertNotIn('replay', page.controls)
            self.click('back')
        self.click('classic')
        self.assertNotIn(ReplayRow(0), dict(controls(page)))

    def recorded_comparison(self):
        from pop2.ghost_track import Track
        from tests.test_ghost_track import TestResources, pose, segment

        resources = TestResources()
        rows = [finish('Same', 840), finish('Same', 870, loads=1)]
        for row, first in zip(rows, (6, 4)):
            record_finish(row, self.path)
            track = Track()
            for n, stats in row.campaign.levels.items():
                frames = stats.ticks // 5
                opening = first if n == 14 else frames
                segment(track, n, [pose(1)] * opening + [pose(2)] * (frames - opening))
            self.assertTrue(ghost_files.save_finish(row, track, resources, self.path))
        page = self.browse()
        page.speed.ghost.resources = resources
        page.speed.clock.uninterrupted = True
        page.speed.clock.refresh(page.history)
        page.speed.ghost.settings.style = 'gold'
        page.speed.ghost.settings.lead = 5
        self.click(0)
        self.click('levels')
        self.click('compare')
        return page, rows

    def test_bookmarks_follow_the_camera_and_survive_reopening_a_finish_without_touching_scores(self):
        page, rows = self.recorded_comparison()
        speed = page.speed
        files = [self.path, self.history, *ghost_files.directory(self.path).glob('*.p2r')]
        before = [f.read_bytes() for f in files], speed.clock.target, speed.ghost.settings.choices()
        self.click('best')
        self.click('both')
        viewer = speed.ghost.viewer
        self.press('space', 'b', 'x')
        self.assertFalse(viewer.playing)
        self.assertEqual(viewer.highlights.bookmarks.points, ())
        self.assertEqual(viewer.highlights.bookmarks.path.stem, rows[1].victory.id + '.bookmarks')
        self.press('Right', 'h')
        self.click('bookmark')
        self.assertEqual(viewer.highlights.bookmarks.points, (300,))
        self.click('favorites')
        self.assertEqual([m.tick for m in viewer.panel.visible], [300])
        self.click(0)
        self.assertFalse(viewer.playing)
        self.press('x')
        self.assertEqual(viewer.highlights.bookmarks.points, (0,))
        self.press('Escape', 'Escape', 'Escape', 'Escape')
        self.assertEqual(page.detail, rows[0])
        self.click('highlights')
        viewer = speed.ghost.viewer
        self.assertTrue(viewer.reel and viewer.playing)
        self.assertEqual(viewer.highlights.bookmarks.points, (0,))
        self.click('highlights')
        self.assertFalse(viewer.playing)
        self.press('h')
        self.assertTrue(viewer.playing)
        self.click('full')
        self.assertIsNone(viewer.reel)
        self.press('b', 'Escape')
        self.assertEqual((speed.view, page.focus), ('', 'highlights'))
        self.click('replay')
        self.assertEqual(speed.ghost.viewer.highlights.bookmarks.points, ())
        self.press('Escape')
        self.assertEqual(before, ([f.read_bytes() for f in files], speed.clock.target, speed.ghost.settings.choices()))

    def test_auto_markers_respond_to_the_pointer_and_pause_and_remember_the_explicit_setting(self):
        from pop2.preferences import load_preferences

        pref = self.path.with_name('preferences.json')
        pref.write_text('{"replay_markers":"unknown","master_percent":62}')
        with patch('pop2.preferences.PREFERENCES_PATH', pref):
            page, _ = self.recorded_comparison()
            self.click('best')
            self.click('both')
            v = page.speed.ghost.viewer
            self.assertEqual(v.markers, 'auto')
            self.assertFalse(v.show_markers)
            self.menu.hover(233, 327)
            self.assertTrue(v.show_markers)
            self.menu.hover(233, 280)
            self.assertFalse(v.show_markers)
            self.press('space')
            self.assertTrue(v.show_markers)
            self.press('h')
            self.click('markers')
            self.assertEqual(load_preferences().replay_markers, 'always')
            self.press('Escape', 'space')
            self.assertTrue(v.playing and v.show_markers)
            self.press('h')
            self.click('markers')
            self.assertEqual(load_preferences().replay_markers, 'off')
            self.press('Escape', 'Escape', 'Return', 'space')
            v = page.speed.ghost.viewer
            self.assertFalse(v.playing or v.show_markers)
            self.assertEqual(v.markers, 'off')
            self.assertIsNone(self.menu.hit(v.highlights.pins[0].x, 353))
            self.click('highlights')
            self.click('markers')
            self.assertEqual(load_preferences().replay_markers, 'auto')
            self.assertEqual(load_preferences().master_percent, 62)
            self.press('Escape', 'Escape')

    def test_quick_presses_repeat_only_the_same_cycle_and_never_a_new_screen(self):
        page, _ = self.recorded_comparison()
        self.click('best')
        self.click('both')
        v = page.speed.ghost.viewer
        self.addCleanup(v.close)
        page.click('rate', double=True)
        self.assertEqual(v.rate, 1)
        self.click('rate')
        page.click('rate', double=True)
        self.assertEqual(v.rate, 4)
        page.click('sync', double=True)
        self.assertEqual(v.comparison.sync, 'race')
        self.click('highlights')
        previous = v.markers
        page.click('markers', double=True)
        self.assertEqual(v.markers, previous)
        self.click('back')
        page.click('back', double=True)
        self.assertEqual(page.speed.view, 'watch')
        self.press('Escape')

    def test_reverse_cycle_only_accepts_current_choices_in_the_frontmost_view(self):
        page, _ = self.recorded_comparison()
        self.click('best')
        self.click('both')
        speed = page.speed
        v = speed.ghost.viewer
        self.addCleanup(v.close)
        self.assertIsNone(speed.reverse_cycle('markers'))
        self.assertEqual(speed.reverse_cycle('rate'), 'changed')
        self.assertEqual(v.rate, .5)
        self.menu.key('Return', backwards=True)
        self.assertEqual(v.rate, 4)
        self.press('h')
        focus = speed.focus
        for key in ('rate', 'sync', 'back', 'bookmark', 0, None):
            self.assertIsNone(speed.reverse_cycle(key))
            self.assertEqual(speed.focus, focus)
        self.press('Escape')
        v.dragging = True
        self.assertIsNone(speed.reverse_cycle('rate'))
        self.assertTrue(v.dragging)
        self.assertEqual(v.rate, 4)
        self.press('Escape')

    def test_compare_two_by_id_and_return_to_the_same_analysis_without_changing_the_race(self):
        page, rows = self.recorded_comparison()
        speed = page.speed
        settings = speed.ghost.settings
        original = speed.clock.target, settings.choices(), self.history.read_bytes()

        def check_controls():
            self.assertCountEqual(speed.controls, dict(controls(page)))

        with patch.object(ghost_files, 'read_finish', wraps=ghost_files.read_finish) as read:
            self.click('best')
            check_controls()
            self.assertEqual(speed.focus, 'both')
            self.assertFalse(read.called)
            self.assertEqual(self.press('Return'), 'watch_route')
            v = speed.ghost.viewer
            self.assertEqual(read.call_count, 2)
            self.assertEqual([x.args[0] for x in read.call_args_list], rows)
            self.assertEqual((v.position, v.total, v.comparison.sync, v.comparison.style), (0, 840, 'race', 'gold'))
            check_controls()
            self.click('swap')
            self.assertEqual((v.position, v.total, v.comparison.swapped), (0, 870, True))
            self.press('space', 's', 'x')
            self.assertFalse(v.playing)
            self.assertEqual((v.total, v.comparison.sync), (840, 'level'))
            self.click('back')
            self.assertEqual((speed.view, speed.focus), ('splits', 'both'))
            self.press('Down')
            self.assertEqual(speed.focus, 1)
            self.press('Right')
            self.assertEqual(speed.focus, 8)
            check_controls()
            self.click(14)
            check_controls()
            self.assertEqual(speed.view, 'analysis')
            self.assertEqual((speed.highlights['loss'].change, speed.highlights['gain'].change), (10, -40))
            for key in ('gain', 'loss', 'watch_level'):
                self.assertEqual(self.click(key), 'watch_route')
                v = speed.ghost.viewer
                self.assertEqual(v.position, 780)
                self.assertEqual(v.comparison.sync, 'level' if key == 'watch_level' else 'mark')
                self.assertIs(v.comparison.highlight, speed.highlights.get(key))
                self.press('x', 'Escape')
                self.assertIsNone(v.preview.reader)
                self.assertEqual((speed.view, speed.focus), ('analysis', key))
            self.assertEqual(read.call_count, 2)
            self.press('Escape')
            self.assertEqual((speed.view, speed.page, speed.focus), ('splits', 1, 14))
            self.click(12)
            check_controls()
            self.assertEqual(speed.controls, ['watch_level', 'back'])
            self.press('Escape', 'Escape')
            self.assertIsNone(speed.pair)
            self.assertEqual((speed.view, speed.focus), ('targets', 'best'))
            self.press('Escape')
        self.assertTrue(page.levels and speed.clock.uninterrupted)
        self.assertEqual(page.focus, 'compare')
        self.assertIsNone(speed.ghost.selected)
        self.assertIsNone(settings.reference)
        self.assertIs(speed.clock.target, original[0])
        self.assertEqual((settings.choices(), self.history.read_bytes()), original[1:])

    def test_theoretical_missing_or_corrupt_recording_keeps_the_times_viewer(self):
        page, rows = self.recorded_comparison()
        speed = page.speed
        self.click('sum')
        self.assertEqual(speed.controls, ['first', 'second', 'back'])
        self.press('Escape')
        self.click(0)
        path = ghost_files.directory(self.path) / (rows[1].victory.id + '.p2r')
        path.write_bytes(b'bad data')
        self.assertEqual(self.click(1), 'changed')
        self.assertTrue(speed.error)
        self.assertEqual((speed.view, speed.focus), ('splits', 'back'))
        self.assertNotIn('both', dict(controls(page)))
        self.assertIsNone(speed.ghost.viewer)
        self.assertIsNone(speed.pair)
        self.click('second')
        self.assertEqual(speed.times[-1].difference, -30)
        self.press('Escape')
        self.click('best')
        self.assertNotIn('both', speed.controls)
        self.assertFalse(speed.error)
        self.assertEqual(path.read_bytes(), b'bad data')
        self.assertEqual(speed.ghost.ids, {rows[0].victory.id})

    def test_direct_play_reads_the_clicked_file_and_preserves_filters_page_and_target(self):
        from pop2.ghost_track import Track
        from tests.test_ghost_track import TestResources, pose, segment

        resources = TestResources()
        items = [finish('Same', 840 + 5 * i, day=i, partial=i == 2, assisted=i == 1, loads=int(i == 0))
                 for i in range(9)]
        for item in items:
            record_finish(item, self.path)
            track = Track()
            for level, stats in item.campaign.levels.items():
                segment(track, level, [pose(1)] * (stats.ticks // 5))
            self.assertTrue(ghost_files.save_finish(item, track, resources, self.path))
        page = self.browse()
        speed = page.speed
        speed.ghost.resources = resources
        speed.clock.uninterrupted = True
        speed.clock.refresh(page.history)
        target = speed.clock.target
        self.click('filter')
        self.assertEqual(page.visible[0], items[3])
        with patch.object(ghost_files, 'read_finish', wraps=ghost_files.read_finish) as read:
            self.menu.hover(*dict(controls(page))[ReplayRow(0)][:2])
            self.assertFalse(read.called)
            self.assertEqual(self.click(ReplayRow(0)), 'watch_route')
            read.assert_called_once_with(items[3], resources, self.path)
        self.assertEqual(speed.ghost.viewer.total, items[3].ticks)
        self.assertIsNone(page.detail)
        self.click('back')
        self.assertEqual((speed.view, page.tab, page.focus, page.filtered), ('', 'best', 0, True))
        self.press('Right', 'Next')
        for index in (1, 2, 3):
            item = items[3 - index]
            self.assertEqual(page.visible[index], item)
            self.assertEqual(self.click(ReplayRow(index)), 'watch_route')
            viewer = speed.ghost.viewer
            self.assertEqual(viewer.total, item.ticks)
            with patch.object(viewer, 'close') as close:
                self.press('Escape')
                close.assert_called_once()
            self.assertIsNone(speed.ghost.viewer)
            self.assertEqual((speed.view, page.tab, page.page, page.focus), ('', 'history', 1, index))
            self.click(index)
            self.assertEqual(self.click('replay'), 'watch_route')
            self.assertEqual(speed.ghost.viewer.total, item.ticks)
            self.click('back')
            self.assertEqual((speed.view, page.detail, page.focus), ('', item, 'replay'))
            self.press('Escape')
        self.assertTrue(speed.clock.uninterrupted and page.uninterrupted)
        self.assertIs(speed.clock.target, target)
        self.assertFalse(speed.clock.enabled)
        self.assertIsNone(speed.ghost.settings.reference)

    def test_damaged_recording_drops_only_its_play_controls_and_keeps_the_result(self):
        from tests.test_ghost_track import TestResources

        folder = ghost_files.directory(self.path)
        folder.mkdir(parents=True)
        for day in (1, 2):
            row = finish(day=day)
            record_finish(row, self.path)
            (folder / (row.victory.id + '.p2r')).write_bytes(b'damaged')
        before = self.history.read_bytes(), self.path.read_bytes()
        page = self.browse()
        page.speed.ghost.resources = TestResources()
        self.assertEqual(self.click(ReplayRow(0)), 'changed')
        self.assertEqual(page.replay_error, page.visible[0].victory.id)
        self.assertNotIn(ReplayRow(0), dict(controls(page)))
        self.assertIn(ReplayRow(1), dict(controls(page)))
        self.click(1)
        self.assertEqual(self.click('replay'), 'changed')
        self.assertEqual(page.detail, page.visible[1])
        self.assertNotIn('replay', page.controls)
        self.assertNotIn('highlights', page.controls)
        self.assertEqual(page.focus, 'back')
        self.assertFalse(page.speed.view)
        self.assertIsNone(page.speed.ghost.viewer)
        self.click('levels')
        self.assertTrue(page.levels)
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes()), before)

    def test_details_hint_opens_the_highlighted_row(self):
        for day in range(7):
            record_finish(finish(day=day), self.path)
        page = self.browse()
        self.click('classic')
        self.assertEqual(page.tab, 'classic')
        self.assertNotIn('details', dict(controls(page)))
        self.click('best')
        self.assertEqual(page.tab, 'best')
        self.press('Right', 'Next', 'Down')
        self.assertEqual((page.tab, page.page, page.focus), ('history', 1, 1))
        chosen = page.visible[1]
        left, top, right, bottom = dict(controls(page))['details']
        point = ((left + right) // 2, (top + bottom) // 2)
        self.menu.hover(*point)
        self.assertEqual(page.focus, 1)
        self.menu.click(*point)
        self.assertEqual(page.detail, chosen)
        self.assertTrue(set(page.TABS).isdisjoint(dict(controls(page))))
        self.press('Escape')
        self.assertEqual((page.tab, page.page, page.focus), ('history', 1, 1))
        self.click('best')
        self.click('filter')
        self.assertNotIn('details', dict(controls(page)))

    def test_minutes_only_continue_never_overlaps_the_filter_or_page_buttons(self):
        for day in range(6):
            record_finish(finish(day=day), self.path)
        self.menu.hall_page = page = HallOfFamePage.after_victory(20, self.path)
        self.assertEqual(self.press('K', 'Return', 'Return'), 'hall_saved')
        self.assertTrue(page.save())
        self.assertEqual(page.tab, 'classic')
        for tab in page.TABS:
            self.click(tab)
            boxes = dict(controls(page))
            for key, (x0, y0, x1, y1) in boxes.items():
                target = page.focus if key == 'details' else key
                for x in (x0, x1 - 1):
                    for y in (y0, y1 - 1):
                        self.assertEqual(self.menu.hit(x, y), target, (tab, key, x, y))
        self.assertEqual(self.click('close'), 'hall_close')

    def test_victory_links_to_its_own_row_even_outside_the_top_five(self):
        for i in range(5):
            record_finish(finish(str(i), day=i), self.path)
        for ticks, tab in [(9000, 'history'), (4000, 'best')]:
            page = self.win(finish('Kid', ticks, day=8))
            self.press('K', 'i', 'd', 'Return', 'Return')
            self.assertTrue(page.save())
            win = page.detail
            self.click('levels')
            self.click('back')
            self.assertTrue(page.celebrating)
            self.click('browse')
            self.assertEqual(page.tab, tab)
            self.assertEqual(page.visible[page.focus], win)
            self.press('Return')
            self.assertEqual(page.detail, win)
            self.assertFalse(page.celebrating)
            self.assertEqual(self.press('Escape', 'Escape'), 'hall_close')

    def test_selected_rank_and_personal_best_follow_the_uninterrupted_filter(self):
        resumed = finish('Kid', 5000, loads=1)
        first = finish('Kid', 8000, day=2)
        faster = finish('Kid', 7800, day=3)
        for result in (resumed, first, faster):
            record_finish(result, self.path)
        page = self.browse()
        self.click('filter')
        self.click(0)
        self.assertEqual(page.detail, faster)
        self.assertEqual((page.comparison.rank, page.comparison.previous_best), (1, 8000))
        self.click('back')
        self.click(1)
        self.assertEqual(page.detail, first)
        self.assertEqual(best_message(first, page.comparison, uninterrupted=page.filtered),
                         ('First win with no loads', ''))
        self.press('Escape', 'Right', 'Return')
        self.assertEqual(page.detail, faster)
        self.assertEqual((page.comparison.rank, page.comparison.previous_best), (2, 5000))
        self.assertFalse(page.filtered)
        self.assertEqual(best_message(faster, page.comparison), ('Personal best   1:23.33', '0:46.66 behind'))

    def test_clickable_letters_and_confirmation_use_the_drawn_targets(self):
        page = self.win(finish())
        self.click('letters')
        self.click(10)
        self.click('case')
        self.click(8)
        self.click(3)
        self.click('space')
        self.click(35)
        self.click('erase')
        self.click(26)
        self.assertEqual(page.draft, 'Kid 0')
        self.click('done')
        self.assertTrue(page.confirming)
        self.assertEqual(self.click(0), 'changed')
        self.assertTrue(page.editing)
        self.click('save')
        self.assertEqual(self.click(1), 'hall_saved')
        self.assertTrue(page.save())
        self.assertEqual(page.detail.name, 'Kid 0')

    def test_controller_directions_wrap_to_every_key_and_leave_the_grid(self):
        page = self.win(finish())
        self.press('Down', 'Return')
        self.assertTrue(page.keyboard)
        visited = set()
        for row in range(4):
            for _ in range(12 if row < 3 else 4):
                visited.add(page.focus)
                self.press('Right')
            self.press('Down')
        self.assertEqual(visited, {*range(36), *page.SPECIAL})
        self.press('Return', 'Escape')
        self.assertFalse(page.keyboard)
        self.assertTrue(page.editing)
        self.assertEqual(page.draft, 'A')
