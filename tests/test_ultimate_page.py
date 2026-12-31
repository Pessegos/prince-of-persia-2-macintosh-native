"""Controller-equivalent navigation and synthetic mouse input without game art."""

from threading import Event
import unittest
from unittest.mock import patch

from PIL import Image

from pop2 import ghost_files
from pop2.game_menu import GameMenu
from pop2.hall_of_fame import HallOfFamePage
from pop2.hall_view import HallView, controls, draw_hall
from pop2.speedrun import COMMUNITY, PERSONAL
from tests.test_ultimate import Library


class UltimatePageTests(Library, unittest.TestCase):
    def open(self):
        self.hall = HallOfFamePage.browse(self.path)
        self.menu = GameMenu(page='hall', hall_page=self.hall)
        self.speed = self.hall.speed
        self.clock = self.speed.clock
        self.ghost = self.speed.ghost.settings
        self.speed.ghost.resources = self.resources
        self.click('speedrun')
        self.addCleanup(self.menu.stop_route_viewer)

    def labels(self):
        with patch.object(HallView, 'text', return_value=8) as text:
            draw_hall(self.menu, Image.new('RGBA', (512, 384)), None)
        return {str(call.args[0]) for call in text.call_args_list}

    def check_controls(self):
        boxes = dict(controls(self.hall))
        self.assertEqual(set(self.speed.controls), boxes.keys())
        self.assertIn(self.speed.focus, boxes)
        for key, (x, y, r, b) in boxes.items():
            for point in ((x, y), (r - 1, b - 1), (r - 1, y), (x, b - 1)):
                self.assertEqual(self.menu.hit(*point), key, point)

    def click(self, key, *, wait=True):
        x, y, r, b = dict(controls(self.hall))[key]
        point = ((x + r) // 2, (y + b) // 2)
        self.assertEqual(self.menu.hit(*point), key)
        self.menu.hover(*point)
        action = self.menu.click(*point)
        if wait and action == 'read_ultimate':
            action = self.ready()
        if action in ('changed', 'speedrun_update'):
            self.check_controls()
        return action

    def ready(self):
        panel = self.speed.ultimate
        request = panel.pending
        self.check_controls()
        self.labels()
        if isinstance(request, ghost_files.LiveRead):
            request.thread.join(5)
        else:
            request.future.result(timeout=5)
        self.assertTrue(request.done())
        return panel.ready(self.speed)

    def test_ghost_pace_is_explained_when_the_best_time_has_no_replay(self):
        self.result('Mariana', {1: 2}, save=False)
        self.result('Mariana', {1: 4})
        self.result('Pess', {1: 6})
        self.open()
        self.click('ultimate')
        self.assertTrue({'Local', 'Community', 'Local only', 'Ghost', 'Best',
                         'No playable replay for the best time.'} <= self.labels())
        self.click('player')
        picker = self.speed.ultimate.picker
        self.click(next(i for i, win in enumerate(picker.players, 1) if win.name == 'Mariana'))
        self.assertIn('1 player', self.labels())
        self.click(1)
        self.assertTrue({'Fastest replay', 'Best time', 'Ghost is 0:00.16 slower than best.'} <= self.labels())
        self.click('back')
        self.speed.focus = COMMUNITY
        self.assertIn('All local players plus imported replays.', self.labels())
        self.click(COMMUNITY)
        self.assertIn('+ Imports', self.labels())
        self.click(PERSONAL)
        self.assertIn('1 player', self.labels())
        self.click('race')
        self.assertEqual(self.clock.ultimate.player, 'Mariana')
        self.assertEqual(self.clock.target.elapsed[0], 20)

    def test_preview_including_an_import_does_not_change_the_race_or_decode_local_files_twice(self):
        mine = self.result('Own')
        visitor = self.result('Guest', {2: 2, 6: 4, 7: 3}, share=True, entry=2)
        self.open()
        old = self.clock.target, self.clock.choices(), self.ghost.choices(), self.files()
        self.assertEqual(self.hall.key('u'), 'read_ultimate')
        self.ready()
        panel = self.speed.ultimate
        personal = panel.plan
        self.assertEqual((self.speed.focus, panel.source), (1, PERSONAL))
        self.assertIn('Own', self.labels())
        self.assertEqual(personal.levels[3].start, 60)
        with patch.object(ghost_files, 'read_finish', wraps=ghost_files.read_finish) as read:
            self.click(COMMUNITY)
            self.assertEqual([call.args[0] for call in read.call_args_list], [visitor])
            community = panel.plan
            self.assertEqual(community.segments[1].recording, mine)
            self.assertEqual(community.segments[2].recording, visitor)
            self.assertEqual(community.levels[3].start, 40)
            self.click(PERSONAL)
            self.assertIs(personal, panel.plan)
            self.assertEqual(personal.levels[3].start, 60)
            self.click(COMMUNITY)
            self.assertIs(community, panel.plan)
            self.assertEqual(read.call_count, 1)
        self.click(6)
        self.assertTrue({'Levels 6 and 7', 'Level 6 right exit   /   Level 7 upper entry',
                         'Watch from here'} <= self.labels())
        with patch.object(self.speed.ghost, 'watch', return_value='watch_route') as watch:
            self.assertEqual(self.click('watch'), 'watch_route')
        self.assertEqual(watch.call_args.kwargs['finish'], visitor)
        self.assertEqual(watch.call_args.kwargs['start'], sum(visitor.campaign.levels[n].ticks for n in range(1, 6)))
        self.assertEqual(self.speed.focus, 'watch')
        self.hall.key('Escape')
        self.assertEqual(self.speed.focus, 6)
        self.hall.key('Escape')
        self.assertEqual((self.speed.view, self.speed.focus), ('home', 'ultimate'))
        self.assertEqual((self.clock.target, self.clock.choices(), self.ghost.choices(), self.files()), old)

    def test_keyboard_sheets_details_and_explicit_race_keep_the_last_ghost_mode(self):
        self.result('Local', {2: 1})
        self.result('Visitor', {1: 2}, share=True)
        self.open()
        self.ghost.last_mode = 'level'
        self.ghost.style, self.ghost.opacity, self.ghost.lead = 'ice', 65, 3
        self.click('ultimate')
        panel = self.speed.ultimate
        self.hall.key('Right')
        self.assertEqual((panel.sheet, self.speed.focus), (1, 8))
        self.check_controls()
        self.hall.key('End')
        self.hall.key('Return')
        self.assertEqual(panel.detail, 14)
        self.assertIn('Level 14', self.labels())
        self.hall.key('Right')
        self.assertEqual((panel.detail, panel.sheet), (1, 0))
        self.assertTrue(self.hall.turn_page(-1))
        self.assertEqual(panel.detail, 14)
        self.hall.key('Escape')
        self.assertEqual((panel.sheet, self.speed.focus), (1, 14))
        self.click('prev')
        self.hall.key('Up')
        self.assertEqual(self.speed.focus, COMMUNITY)
        self.assertEqual(self.hall.key('Return'), 'read_ultimate')
        self.ready()
        self.assertEqual(panel.source, COMMUNITY)
        self.assertFalse(self.clock.enabled)
        self.assertEqual(self.click('race'), 'speedrun_update')
        self.ghost.bind(self.clock, self.resources, self.path)
        self.assertIsNone(self.speed.ultimate)
        self.assertEqual(self.speed.view, 'home')
        self.assertTrue(self.clock.enabled)
        self.assertEqual(self.clock.choice, COMMUNITY)
        self.assertIs(self.ghost.reference, self.clock.ultimate)
        self.assertEqual((self.ghost.mode, self.ghost.style, self.ghost.opacity, self.ghost.lead),
                         ('level', 'ice', 65, 3))
        self.assertIn('Community Ultimate', self.labels())
        self.click('splits')
        self.assertIn('Community Ultimate', self.labels())
        self.click('back')
        self.click('target')
        self.click('sum')
        self.ghost.bind(self.clock, self.resources, self.path)
        self.assertIsNone(self.ghost.reference)
        self.assertIsNone(self.clock.ultimate)
        self.assertEqual(self.clock.target, self.records().theoretical)

    def test_name_picker_combines_only_local_wins_and_leaves_community_and_race_alone(self):
        mine = self.result('Pess', {1: 1})
        other = self.result('Mariana', {2: 1})
        guest = self.result('Pess', {3: 1}, share=True)
        self.result('Cheat', assisted=True)
        self.open()
        before = self.clock.choices(), self.files()
        self.click('ultimate')
        panel = self.speed.ultimate
        combined = panel.plan
        self.click('player')
        self.assertEqual(panel.picker.counts, {'mariana': 1, 'pess': 1})
        self.hall.key('End')
        self.hall.key('Escape')
        self.assertIs(panel.plan, combined)
        self.assertEqual(self.speed.focus, 'player')
        self.click('player')
        self.click(1)
        filtered = panel.plan
        self.assertEqual(filtered.player, 'Mariana')
        self.assertTrue(all(row.recording == other for row in filtered.segments.values()))
        self.click(COMMUNITY)
        self.assertNotIn('player', self.speed.controls)
        self.assertEqual(panel.plan.segments[1].recording, mine)
        self.assertEqual(panel.plan.segments[3].recording, guest)
        self.click(PERSONAL)
        self.assertIs(panel.plan, filtered)
        self.click('player')
        self.click(0)
        self.assertIs(panel.plan, combined)
        self.click('back')
        self.assertEqual(before, (self.clock.choices(), self.files()))

    def test_filter_stays_usable_for_no_matches_times_only_and_a_second_page_of_names(self):
        alone = self.result('Mariana', loads=1, save=False)
        for i in range(7):
            self.result(f'P{i}', {1: 2})
        self.open()
        self.click('no_loads')
        self.click('ultimate')
        self.click('player')
        self.click('next')
        self.assertIn('Player 8 of 8', self.labels())
        self.click('previous')
        self.hall.key('End')
        self.assertEqual(self.speed.focus, 8)
        self.click(8)
        self.assertIn('No wins without loads', self.labels())
        self.assertNotIn('race', self.speed.controls)
        self.click('player')
        self.assertEqual(self.speed.focus, 8)
        self.click(0)
        self.assertIn('race', self.speed.controls)
        self.click('back')
        self.click('no_loads')
        self.click('ultimate')
        self.click('player')
        self.click('next')
        self.click(8)
        self.assertIn('Use clock', self.labels())
        self.assertEqual(self.click('race'), 'speedrun_update')
        self.assertEqual(self.clock.target.ticks, alone.ticks)
        self.assertEqual((self.clock.ultimate_player, self.ghost.mode), ('Mariana', 'off'))
        self.assertIn('Ultimate - Mariana', self.labels())
        self.click('ultimate')
        self.assertEqual(self.speed.ultimate.plan.player, 'Mariana')

    def test_no_loads_does_not_promise_runs_before_the_first_ranked_win(self):
        self.result('Assisted', assisted=True, loads=1)
        self.open()
        self.click('no_loads')
        for key in ('target', 'bests', 'ultimate', 'ghost'):
            self.click(key)
            with patch('pop2.ghost_view.preview', side_effect=OSError):
                labels = self.labels()
            self.assertFalse(any('Clear No loads' in line or 'No matching' in line for line in labels), labels)
            self.click('back')

    def test_a_filtered_guest_can_race_but_cannot_supply_a_personal_best(self):
        self.result('Visitor', share=True, loads=1)
        self.open()
        self.click('no_loads')
        self.click('target')
        self.assertIn('Clear No loads to see resumed runs.', self.labels())
        self.click('back')
        self.click('bests')
        self.assertIn('No ranked times yet', self.labels())
        self.click('back')
        self.click('ghost')
        with patch('pop2.ghost_view.preview', side_effect=OSError):
            self.assertIn('No matching recordings', self.labels())
        self.click('back')
        self.click('ultimate')
        self.assertIn('No ranked wins yet', self.labels())
        self.click(COMMUNITY)
        self.assertIn('Clear No loads in Speedrun.', self.labels())
        self.click('back')
        self.click('no_loads')
        self.click('ghost')
        self.assertEqual(self.speed.ghost.selected.name, 'Visitor')
        self.assertFalse(self.speed.ghost.filtered_recordings)

    def test_no_history_no_loads_and_clock_only(self):
        self.result('Only time', save=False, loads=1)
        self.open()
        self.click('no_loads')
        self.click('ultimate')
        self.assertNotIn('race', self.speed.controls)
        self.assertNotIn('player', self.speed.controls)
        self.assertFalse(self.hall.turn_page(1))
        self.assertIn('No matching times', self.labels())
        self.click('back')
        self.click('no_loads')
        self.click('ultimate')
        self.assertIn('Use clock', self.labels())
        self.click(1)
        self.assertNotIn('watch', self.speed.controls)
        self.assertIn('No compatible recording', self.labels())
        self.click('back')
        self.click('race')
        self.assertTrue(self.clock.enabled)
        self.assertEqual(self.ghost.mode, 'off')
        self.assertEqual(self.clock.target, self.records().theoretical)
        self.assertIn('Times only', self.labels())

    def test_gone_recording_is_rechecked_before_enabling_a_clock_only_race(self):
        result = self.result('Only')
        self.open()
        self.click('ultimate')
        self.click(2)
        self.private(result).unlink()
        self.click('watch')
        self.assertIn('Replay unavailable. Check again.', self.labels())
        self.click('retry')
        self.assertIn('Use clock', self.labels())
        self.assertFalse(self.speed.ultimate.plan.levels)
        self.assertFalse(self.clock.enabled)

    def test_only_the_replay_can_identify_the_route_when_a_time_only_finish_is_faster(self):
        self.result('No picture', {6: 2, 7: 1}, save=False)
        self.result('Recorded', {6: 2, 7: 2}, entry=1)
        self.open()
        self.click('ultimate')
        self.click(6)
        self.assertTrue({'No picture', 'Recorded', 'Level 6 left exit   /   Level 7 lower entry'} <= self.labels())

    def test_cancel_a_slow_read_when_leaving_or_switching_tabs(self):
        self.result('Slow')
        self.open()
        release, reading = Event(), Event()
        original = ghost_files.read_finish

        def slow(*args, **kwargs):
            reading.set()
            release.wait(5)
            return original(*args, **kwargs)

        with patch.object(ghost_files, 'read_finish', side_effect=slow):
            self.click('ultimate', wait=False)
            first = self.speed.ultimate.pending
            self.addCleanup(first.future.result, timeout=5)
            self.addCleanup(release.set)
            self.assertTrue(reading.wait(5))
            self.click(PERSONAL, wait=False)
            self.hall.key('Return')
            self.assertIs(self.speed.ultimate.pending, first)
            self.assertFalse(first.cancelled.is_set())
            self.click(COMMUNITY, wait=False)
            second = self.speed.ultimate.pending
            self.assertTrue(first.cancelled.is_set())
            self.menu.show_page('menu')
            self.assertTrue(second.cancelled.is_set())
            release.set()
            first.future.result(timeout=5)
        self.assertIsNone(first.result())
        self.assertIsNone(self.menu.hall_page)
        self.assertFalse(self.clock.enabled)
