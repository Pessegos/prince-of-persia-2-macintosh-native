"""Statistics in the paused game and victory Hall, using hidden windows."""

from threading import Event
from time import monotonic
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2 import menu_theme
from pop2.career import Career, profile_path
from pop2.hall_of_fame import record_finish
from pop2.hall_view import controls
from pop2.preferences import load_preferences
from tests.test_death_report import examples
from tests.test_hall_history import finish
from tests.test_hall_integration import HallWindow
from tests.test_statistics_page import example_profile


class StatisticsWindowTests(HallWindow, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.scene.career = Career()
        self.addCleanup(self.scene.career.close)

    def wait_for_statistics(self):
        stats = self.scene.game_menu.hall_page.stats
        deadline = monotonic() + 5
        while stats.pending is not None and monotonic() < deadline:
            self.scene.root.update()
        self.assertIsNone(stats.pending)
        return stats

    def test_live_play_and_pause_do_not_change_the_clock_or_count_an_attempt_twice(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(14, row=0, x=277, facing=0)
        RooftopSceneTests.tick(self, 7)
        clock = scene.game.campaign
        before = clock.to_record(), load_preferences()
        self.assertGreater(clock.total.ticks, 0)
        self.key('h', 0x20000)
        self.key('t')
        stats = self.wait_for_statistics()
        self.assertTrue(scene.paused)
        self.assertEqual(stats.counts['ticks'], clock.total.ticks)
        self.assertEqual(stats.counts['attempts'], 1)
        self.assertIn('Play time', self.labels())
        self.pad('dpright', 'rightshoulder', 'a', 'dpleft')
        self.assertEqual((stats.detail, stats.level), ('level', 7))
        self.assertIn('No attempts yet', self.labels())
        self.pad('b', 'b')
        self.assertIsNone(scene.game_menu.hall_page.stats)
        self.click('statistics')
        self.assertEqual(self.wait_for_statistics().counts, stats.counts)
        RooftopSceneTests.tick(self, 3)
        self.pad('b', 'b')
        self.assertIsNone(scene.game_menu)
        self.assertEqual(before, (clock.to_record(), load_preferences()))

    def test_pending_read_can_be_left_without_changing_the_reopened_hall(self):
        scene = self.scene
        release = Event()
        self.addCleanup(release.set)
        scene.career.store.worker.submit(release.wait, 15)
        self.key('h', 0x20000)
        self.key('t')
        first = scene.game_menu.hall_page.stats
        self.assertFalse(first.pending.done())
        self.assertIn('Reading statistics...', self.labels())
        self.key('Escape')
        self.key('Escape')
        self.assertIsNone(scene.game_menu)
        example_profile(profile_path())
        self.key('h', 0x20000)
        self.click('statistics')
        self.click('levels')
        release.set()
        current = self.wait_for_statistics()
        self.assertIsNot(first, current)
        self.assertEqual((current.tab, current.focus), ('levels', 1))
        self.assertEqual(current.counts['ticks'], 25200)
        self.assertTrue(first.pending.done())
        with patch.object(scene, 'redraw_menu') as redraw:
            scene.poll_statistics(first)
            redraw.assert_not_called()

    def test_practice_defaults_to_the_trial_and_can_inspect_the_suspended_campaign(self):
        from pop2.practice import PracticeOptions
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.jump_to_room(14, row=0, x=277, facing=0)
        RooftopSceneTests.tick(self, 3)
        campaign = scene.game.campaign
        original = campaign.to_record()
        scene.open_hall_of_fame()
        scene.start_practice(PracticeOptions.at_level(2))
        for _ in range(100):
            if not scene.game.entry_active:
                break
            RooftopSceneTests.tick(self)
        scene.jump_to_room(0, x=90)
        RooftopSceneTests.tick(self, 7)
        trial = scene.game.campaign.to_record()
        self.key('h', 0x20000)
        self.key('t')
        stats = self.wait_for_statistics()
        self.assertEqual(stats.mode, 'practice')
        self.assertEqual(stats.counts['ticks'], trial['levels']['2']['ticks'])
        self.click('mode')
        self.assertEqual(stats.mode, 'campaign')
        self.assertEqual(stats.counts['ticks'], original['levels']['1']['ticks'])
        self.pad('b', 'b')
        self.assertIsNotNone(scene.practice)
        self.assertEqual(scene.game.campaign.to_record(), trial)
        scene.leave_practice()
        self.assertEqual(scene.game.campaign.to_record(), original)

    def test_map_reads_pending_events_and_controller_switches_the_real_rooms(self):
        scene = self.scene
        before = scene.game.campaign.to_record(), load_preferences()
        self.key('h', 0x20000)
        # Opening the Hall pauses and flushes activity. Inject this delta
        # after that boundary to test a genuinely in-memory snapshot.
        scene.career.store.batch = examples()
        self.click('statistics')
        stats = self.wait_for_statistics()
        self.click('deaths')
        self.wait_for_statistics()
        self.pad('a')
        self.wait_for_statistics()
        self.assertIn('12 deaths    /    9 mapped', self.labels())
        panel = stats.panel
        self.assertEqual(panel.selected.room, 15)
        self.pad('rightshoulder', 'leftshoulder', 'a')
        self.assertEqual(panel.screen, 'close')
        self.assertTrue({'At this spot', '5', 'Falls', '4', 'Guards', '1'} <= self.labels())
        self.click('origin')
        self.assertEqual((stats.origins, panel.selected.room), (False, 16))
        self.assertNotIn('Guards', self.labels())
        selection = panel.selected, panel.return_spot
        self.click('practice')
        self.assertIn('Level practice', self.labels())
        self.assertIsNone(scene.practice)
        self.assertTrue(scene.paused)
        self.pad('b')
        self.assertIs(scene.game_menu.hall_page.stats, stats)
        self.assertEqual((stats.focus, stats.origins, panel.screen), ('practice', False, 'close'))
        self.assertEqual((panel.selected, panel.return_spot), selection)
        self.click('origin')
        self.assertEqual(panel.selected.room, 15)
        self.pad('b', 'b', 'b', 'b', 'b')
        self.assertIsNone(scene.game_menu)
        self.assertEqual(before, (scene.game.campaign.to_record(), load_preferences()))
        self.assertFalse(profile_path().exists())

    def test_practice_from_a_filtered_map_requires_start_and_keeps_the_campaign(self):
        from pop2.practice import PracticeOptions

        scene = self.scene
        game = scene.game
        before = game.campaign.to_record(), load_preferences()
        last = scene.practice_log.last = PracticeOptions.at_level(12, skip=False)
        self.key('h', 0x20000)
        scene.career.store.batch = examples()
        hall = scene.game_menu.hall_page
        self.key('t')
        stats = self.wait_for_statistics()
        self.click('levels')
        self.click(4)
        self.click('deaths')
        self.wait_for_statistics()
        self.click('cause')
        self.click('fall')
        self.click('practice')
        expected = PracticeOptions.at_level(4, skip=False)
        self.assertIsNone(hall.stats)
        self.assertEqual((hall.speed.options, hall.speed.focus), (expected, 4))
        self.assertIs(scene.practice_log.last, last)
        self.click('more')
        self.click('back')
        self.assertEqual((stats.focus, stats.panel.cause), ('practice', 'fall'))
        self.assertEqual(scene.practice_log.attempts, {})
        self.assertEqual(before, (game.campaign.to_record(), load_preferences()))
        self.pad('a', 'a')
        self.assertEqual(hall.speed.focus, 'start')
        self.assertIs(scene.game, game)
        self.assertIsNone(scene.practice)
        with patch.object(scene, 'prepare_practice', side_effect=ValueError('Bad asset')):
            self.click('start')
        self.assertTrue(scene.paused)
        self.assertIsNone(scene.practice)
        self.assertIn('Could not start this level.', self.labels())
        self.pad('b')
        self.assertEqual(stats.panel.cause, 'fall')
        self.pad('a', 'a', 'a')
        self.assertEqual(scene.practice.options, expected)
        self.assertEqual(scene.game.level.number, 4)
        self.assertEqual(scene.practice_log.attempts, {expected: 1})
        self.assertIsNone(scene.game_menu)
        scene.leave_practice()
        self.assertIs(scene.game, game)
        self.assertEqual(before, (game.campaign.to_record(), load_preferences()))

    def test_fall_recorded_by_the_game_survives_quitting_at_the_prompt_and_reopening_the_map(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        with patch.object(scene, 'render'):
            RooftopSceneTests.tick(self)
            scene.horizontal_key(None, 1, True)
            for _ in range(120):
                RooftopSceneTests.tick(self)
                if scene.death.prompt_visible:
                    break
        self.assertTrue(scene.death.prompt_visible)
        self.assertEqual(scene.game.campaign.total.deaths, 0)
        scene.career.close()
        before = profile_path().read_bytes()
        scene.career = Career()
        self.addCleanup(scene.career.close)
        scene.new_game()
        scene.open_hall_of_fame()
        self.key('t')
        stats = self.wait_for_statistics()
        self.click('levels')
        self.click(4)
        self.click('deaths')
        self.wait_for_statistics()
        self.assertIn('1 death    /    1 mapped', self.labels())
        self.key('Return')
        for expected in ((15, 132, 346), (16, 181, 226), (15, 132, 346)):
            spot = stats.panel.selected
            self.assertEqual((spot.room, spot.x, spot.y), expected)
            self.assertEqual(spot.counts, {'fall': 1})
            self.click('origin')
        self.assertEqual(profile_path().read_bytes(), before)

    def test_cancel_map_and_reopen_another_level_before_the_callback(self):
        scene = self.scene
        scene.career.store.batch = examples()
        self.key('h', 0x20000)
        self.key('t')
        stats = self.wait_for_statistics()
        self.click('deaths')
        self.wait_for_statistics()
        release = Event()
        self.addCleanup(release.set)
        scene.career.store.worker.submit(release.wait, 15)
        self.click(4)
        abandoned = stats.pending
        self.assertIn('Preparing the map...', self.labels())
        self.key('Escape')
        self.assertEqual((stats.panel.screen, stats.focus), ('levels', 4))
        self.click(13)
        self.assertIsNot(stats.pending, abandoned)
        with patch.object(scene.root, 'after') as schedule:
            scene.poll_statistics(stats, True, abandoned)
            schedule.assert_not_called()
        release.set()
        self.wait_for_statistics()
        self.assertEqual((stats.panel.level, stats.panel.total), (13, 2))
        self.assertIn('No positions on the visible map.', self.labels())

    def test_mouse_reverse_and_keyboard_reverse_only_change_the_display(self):
        example_profile(profile_path())
        before = profile_path().read_bytes()
        scene = self.scene
        self.key('h', 0x20000)
        self.pad('dpdown', 'dpdown', 'a')
        stats = self.wait_for_statistics()
        self.click('activity')
        hall = scene.game_menu.hall_page
        x, y, right, bottom = dict(controls(hall))['mode']
        with patch.object(scene, 'dev_pointer', return_value=((x + right) // 2, (y + bottom) // 2)):
            scene.dev_click(SimpleNamespace(num=3))
        self.assertEqual(stats.mode, 'practice')
        self.key('Return', 1)
        self.assertEqual(stats.mode, 'assisted')
        self.click('attempts')
        self.assertIn('Map jumps', self.labels())
        self.pad('b', 'b', 'b')
        self.assertIsNone(scene.practice)
        self.assertFalse(scene.game.campaign.assisted)
        self.assertEqual(profile_path().read_bytes(), before)

    def test_victory_statistics_keep_the_victory_theme_and_wait_for_the_player(self):
        record_finish(finish(ticks=6900), self.path)
        hall = self.win()
        self.key('K')
        self.key('Return')
        self.key('Return')
        self.click('browse')
        self.click('statistics')
        stats = self.wait_for_statistics()
        self.assertEqual(self.scene.menu_frame[0], 'temple')
        self.pad('dpleft', 'a')
        self.assertEqual(stats.detail, 'recorded')
        self.assertIn('Ranked wins', self.labels())
        self.assertEqual(len(stats.wins), 2)
        self.pad('b', 'b')
        self.assertIsNone(hall.stats)
        self.assertTrue(self.scene.paused)
        self.assertEqual(self.scene.menu_frame[0], 'temple')
        self.pad('b')
        self.assertEqual(menu_theme.current().name, 'palace')
        self.assertIsNone(self.scene.game_menu)

    def test_history_error_leaves_career_available_and_both_files_untouched(self):
        example_profile(profile_path())
        self.history.write_bytes(b'broken')
        before = profile_path().read_bytes()
        self.scene.open_hall_of_fame()
        self.key('t')
        stats = self.wait_for_statistics()
        self.assertEqual(stats.counts['ticks'], 25200)
        self.click('wins')
        self.click('recorded')
        self.assertIn('History unavailable', self.labels())
        self.pad('b', 'b')
        self.click('replays')
        self.assertIn('History unavailable', self.labels())
        self.assertNotIn('No recordings yet', self.labels())
        self.assertEqual((self.history.read_bytes(), profile_path().read_bytes()), (b'broken', before))

    def test_recorded_player_filter_survives_progress_and_details_without_writing_history(self):
        first = finish('Pess', ticks=7200, day=1)
        other = finish('Mariana', ticks=6480, day=2)
        last = finish('Pess', ticks=6000, day=3)
        for row in (first, other, last):
            record_finish(row, self.path)
        self.scene.open_hall_of_fame()
        self.key('t')
        stats = self.wait_for_statistics()
        self.click('wins')
        self.click('recorded')
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences()
        self.click('player')
        self.assertTrue({'Filter by player', 'Pess', 'Mariana', 'All players'} <= self.labels())
        self.pad('dpdown', 'a')
        self.assertTrue({'Recorded wins', '1:50.00', '0:20.00 faster than the first win'} <= self.labels())
        self.click('progress')
        self.assertTrue({'2 completed runs', '0:20.00 faster'} <= self.labels())
        self.pad('dpleft', 'a')
        self.assertEqual(self.scene.game_menu.hall_page.detail, first)
        self.pad('b')
        self.assertEqual((stats.panel.wins, stats.panel.index), ([first, last], 0))
        self.click('player')
        self.pad('dpdown', 'a')
        self.assertEqual(stats.panel.wins, [other])
        self.assertTrue({'1 completed run', '1:48.00'} <= self.labels())
        self.pad('b')
        self.assertTrue({'Recorded wins', 'First ranked win', 'Mariana', '1:48.00'} <= self.labels())
        self.click('progress')
        self.click('player')
        self.key('Home')
        self.key('Return')
        self.assertTrue({'3 completed runs', 'Run 2'} <= self.labels())
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), load_preferences()))

    def test_older_wins_still_show_progress_without_a_career_or_replays(self):
        for day in (5, 1, 0, 4, 3, 2):
            record_finish(finish(ticks=7200 - day * 60, day=day, loads=int(day > 0)), self.path)
        self.scene.open_hall_of_fame()
        self.key('t')
        self.wait_for_statistics()
        self.assertIn('No play tracked yet', self.labels())
        self.pad('dpleft', 'a')
        self.assertTrue({'Last 5 average', '1:57.00', '0:05.00 faster than the first win'} <= self.labels())
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences()
        self.click('progress')
        self.assertTrue({'6 completed runs', 'Run 6', '1:55.00', '0:05.00 faster', '1:57.00'} <= self.labels())
        self.pad('dpleft', 'leftshoulder')
        self.assertTrue({'Run 4', '1:57.00', 'Run 4 vs run 1', '0:03.00 faster', '1:58.50'} <= self.labels())
        self.pad('a')
        self.assertTrue({'Level times', '1:57.00'} <= self.labels())
        self.pad('b')
        self.assertIn('Run 4', self.labels())
        self.click('metric')
        self.assertIn('Same count', self.labels())
        self.key('Home')
        self.assertTrue({'6 completed runs', 'Run 1', '2:00.00'} <= self.labels())
        self.click('no_loads')
        self.assertTrue({'1 completed run', 'Run 1'} <= self.labels())
        self.pad('b')
        self.assertTrue({'First ranked win', '2:00.00', 'Kid'} <= self.labels())
        self.assertFalse(profile_path().exists())
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes(), load_preferences()), before)
