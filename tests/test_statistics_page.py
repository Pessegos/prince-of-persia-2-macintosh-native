"""Keyboard and pointer navigation, also on CI without game files."""

from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageColor

from pop2 import menu_theme
from pop2.career_store import Batch, write_batch
from pop2.game_menu import GameMenu
from pop2.hall_of_fame import Entry, HallOfFamePage, history_path, record_finish, save_hall
from pop2.hall_view import HallView, controls, draw_hall
from pop2.statistics_view import date_text, mean_time, played, timed
from tests.test_hall_history import finish


def example_profile(path):
    batch = Batch()
    for level, ticks, deaths in ((1, 1200, 0), (3, 7800, 8), (4, 8100, 1), (12, 8100, 12)):
        batch.add('campaign', level, 'ticks', ticks)
        batch.add('campaign', level, 'attempts', deaths + 1)
        batch.add('campaign', level, 'deaths', deaths)
    batch.add('campaign', 3, 'potion_2', 2)
    batch.add('campaign', 3, 'life_upgrades')
    batch.add('campaign', 3, 'defeated_skeleton', 12)
    batch.add('campaign', 3, 'clears', 3)
    batch.add('campaign', 3, 'deathless_clears', 2)
    batch.add('campaign', 3, 'clear_ticks', 7801)
    batch.add('campaign', 3, 'min_clear_ticks', 1303)
    batch.add('campaign', 3, 'max_clear_ticks', 3900)
    batch.add('practice', 14, 'ticks', 600)
    batch.add('assisted', 14, 'ticks', 300)
    batch.add('assisted', 14, 'warps', 1)
    if not write_batch(path, batch):
        raise RuntimeError('Could not write fixture')


class StatisticsPageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'hall.json'
        self.profile = self.path.with_name('career.sqlite3')

    def browse(self):
        self.hall = HallOfFamePage.browse(self.path)
        self.menu = GameMenu(page='hall', hall_page=self.hall)

    def press(self, *keys):
        for key in keys:
            action = self.menu.key(key, char=key if len(key) == 1 else '')
        return action

    def click(self, key, *, double=False):
        x, y, right, bottom = dict(controls(self.hall))[key]
        point = ((x + right) // 2, (y + bottom) // 2)
        self.assertEqual(self.menu.hit(*point), key)
        self.menu.hover(*point)
        return self.menu.click(*point, double=double)

    def test_timing_precision_and_out_of_range_dates(self):
        self.assertEqual(played(5), '< 1 sec')
        self.assertEqual(played(3600 * 60 * 105 + 61 * 60), '105:01:01')
        self.assertEqual(mean_time(7801, 3), '0:43.33')
        self.assertEqual(mean_time(11, 2), '0:00.09')
        self.assertEqual(mean_time(0, 0), '-')
        self.assertEqual(mean_time(None, 1), '-')
        self.assertEqual(timed({}, 'min_clear_ticks'), '-')
        self.assertEqual(timed({'min_clear_ticks': 1}, 'min_clear_ticks'), '0:00.01')
        self.assertEqual(date_text(2**62), '-')

    def test_selected_tab_keeps_its_underline_when_a_level_button_has_the_same_name(self):
        example_profile(self.profile)
        self.browse()
        self.press('t')
        self.addCleanup(menu_theme.use, menu_theme.current())
        menu_theme.use(menu_theme.PALACE)
        gold = ImageColor.getrgb(menu_theme.c('#f4d873'))
        viewport = Image.new('RGBA', (512, 384))
        # Exercise the actual panel and control painting without a game font.
        with patch.object(HallView, 'text', return_value=8):
            for tab in self.hall.stats.TABS:
                self.click(tab)
                frame = draw_hall(self.menu, viewport, None)
                left, _, _, bottom = dict(controls(self.hall))[tab]
                self.assertEqual(frame.getpixel((left + 6, bottom))[:3], gold, tab)

    def test_empty_classic_and_new_name_do_not_acquire_statistics(self):
        self.browse()
        self.press('Down')
        self.assertEqual(self.hall.focus, 'speedrun')
        self.press('Down', 'Return')
        self.assertEqual(self.hall.stats.tab, 'career')
        self.assertFalse(self.hall.stats.profile.rows)
        self.assertEqual(self.press('Escape'), 'changed')
        self.assertFalse(list(self.path.parent.iterdir()))
        save_hall([Entry('Before', 42)], self.path)
        before = self.path.read_bytes()
        self.browse()
        self.click('classic')
        self.click('statistics')
        self.click('wins')
        self.click('recorded')
        self.assertEqual(self.hall.stats.wins, [])
        self.press('Escape', 'Escape')
        self.assertEqual(self.hall.tab, 'classic')
        self.assertEqual(self.path.read_bytes(), before)
        self.assertFalse(self.profile.exists())
        self.menu.hall_page = page = HallOfFamePage.after_victory(20, self.path)
        self.press('t', 'T')
        self.assertIsNone(page.stats)
        self.assertEqual(page.draft, 'tT')

    def test_career_win_total_is_a_round_trip_and_trial_count_is_not_a_win(self):
        example_profile(self.profile)
        self.browse()
        self.press('t', 'Down', 'Down')
        stats = self.hall.stats
        self.assertEqual(stats.focus, 'career_wins')
        self.press('Return', 'Return')
        self.assertEqual((stats.tab, stats.detail), ('wins', 'recorded'))
        self.press('Escape', 'Escape')
        self.assertEqual((stats.tab, stats.focus), ('career', 'career_wins'))
        self.click('career_wins')
        self.click('mode')
        self.click('mode')
        self.click('back')
        self.assertEqual((stats.tab, stats.mode, stats.focus), ('career', 'practice', 'mode'))
        self.assertNotIn('career_wins', dict(controls(self.hall)))
        self.click('mode')
        self.click('career_wins')
        self.click('activity')
        self.click('wins')
        self.press('Escape')
        self.assertIsNone(self.hall.stats)

    def test_shortcut_preserves_history_row_and_independent_no_loads_filters(self):
        for i in range(10):
            record_finish(finish(str(i), day=i, assisted=i == 9, partial=i == 8, loads=i % 2), self.path)
        files = self.path.read_bytes(), history_path(self.path).read_bytes()
        self.browse()
        self.press('Up')
        self.assertEqual(self.hall.focus, 'speedrun')
        self.click('filter')
        self.press('Right', 'Next', 'Down')
        before = self.hall.tab, self.hall.page, self.hall.focus
        self.press('T', 'Left', 'Return')
        self.assertEqual(self.hall.stats.detail, 'recorded')
        self.assertEqual(len(self.hall.stats.wins), 8)
        self.click('no_loads')
        self.assertEqual(len(self.hall.stats.wins), 4)
        self.assertTrue(self.hall.uninterrupted)
        self.assertFalse(self.hall.speed.clock.uninterrupted)
        self.press('Escape', 'Escape')
        self.assertEqual((self.hall.tab, self.hall.page, self.hall.focus), before)
        self.assertEqual((self.path.read_bytes(), history_path(self.path).read_bytes()), files)
        self.assertFalse(self.profile.exists())

    def test_order_and_level_drilldown_keep_the_right_level_even_with_ties(self):
        example_profile(self.profile)
        before = self.profile.read_bytes()
        self.browse()
        self.press('t', 'Right')
        page = self.hall.stats
        self.assertEqual(page.focus, 1)
        self.press('Next')
        self.assertEqual(page.focus, 8)
        self.press('End')
        self.assertEqual(page.focus, 14)
        self.click('sort')
        self.assertEqual(page.levels[:4], [4, 12, 3, 1])
        self.click('sort', double=True)
        self.assertEqual(page.levels[:4], [12, 3, 4, 1])
        self.click(3)
        self.assertEqual(page.counts.deathless_percent, 66)
        self.assertEqual(page.level, 3)
        self.press('Left')
        self.assertEqual(page.level, 12)
        self.click('next')
        self.click('activity')
        self.click('potions')
        self.assertEqual((page.detail, page.level, page.counts.potions), ('potions', 3, 2))
        self.press('Escape')
        self.assertEqual((page.detail, page.focus), ('level_activity', 'potions'))
        self.click('opponents')
        self.assertEqual(page.counts.defeated, 12)
        self.press('Escape')
        self.click('attempts')
        self.assertEqual((page.detail, page.level, page.counts['attempts']), ('attempts', 3, 9))
        self.press('Escape', 'Escape', 'Escape')
        self.assertEqual((page.tab, page.order, page.focus), ('levels', 'deaths', 3))
        self.click('sort')
        self.menu.key('Return', backwards=True)
        self.assertEqual(page.order, 'deaths')
        self.assertIsNone(page.reverse_cycle('back'))
        self.assertEqual(self.profile.read_bytes(), before)

    def test_mode_cycle_is_local_and_reverse_and_double_click_are_safe(self):
        example_profile(self.profile)
        self.browse()
        self.click('statistics')
        page = self.hall.stats
        self.assertEqual(page.counts['ticks'], 25200)
        self.click('mode')
        self.assertEqual((page.mode, page.counts['ticks']), ('assisted', 300))
        self.click('mode', double=True)
        self.assertEqual((page.mode, page.counts['ticks']), ('practice', 600))
        self.menu.key('KP_Enter', backwards=True)
        self.assertEqual(page.mode, 'assisted')
        self.click('activity')
        self.click('mode', double=True)
        self.assertEqual(page.mode, 'assisted')
        self.click('attempts')
        self.assertEqual((page.level, page.counts['warps']), (None, 1))
        self.press('Escape')
        self.assertEqual(page.focus, 'attempts')
        page.reverse_cycle('mode')
        self.assertEqual(page.mode, 'campaign')
        self.click('back')
        self.assertIsNone(self.hall.stats)
        self.assertEqual(self.click('close', double=True), 'changed')
        self.hall.speed.practicing = True
        self.press('t')
        self.assertEqual(self.hall.stats.mode, 'practice')
        self.assertEqual(self.hall.stats.counts['wins'], 0)

    def test_visible_controls_match_every_keyboard_focus_and_all_four_corners(self):
        example_profile(self.profile)
        self.browse()
        self.press('t')
        page = self.hall.stats
        for key in (None, 'guide', 'back', 'levels', 3, 'activity', 'potions', 'back', 'opponents',
                    'back', 'back', 'back', 'activity', 'potions', 'back', 'attempts', 'back',
                    'wins', 'recorded'):
            if key is not None:
                self.click(key)
            boxes = dict(controls(self.hall))
            self.assertEqual(set(boxes), set(page.controls) | (set() if page.detail else set(page.TABS)))
            self.assertIn(page.focus, boxes)
            for name, (left, top, right, bottom) in boxes.items():
                for x in (left, right - 1):
                    for y in (top, bottom - 1):
                        self.assertEqual(self.menu.hit(x, y), name, (key, name, x, y))
            page.focus = 'back'
            visited = set()
            for _ in page.controls:
                self.press('Tab')
                visited.add(page.focus)
            self.assertEqual(visited, set(page.controls))

    def test_retry_after_replacing_a_damaged_profile_preserves_the_hall(self):
        self.profile.write_bytes(b'broken')
        record_finish(finish(), self.path)
        self.browse()
        self.click('statistics')
        page = self.hall.stats
        self.assertTrue(page.profile.error)
        self.assertEqual(self.profile.read_bytes(), b'broken')
        self.click('wins')
        self.click('recorded')
        self.assertEqual(len(page.wins), 1)
        self.click('back')
        self.click('career')
        self.profile.unlink()
        example_profile(self.profile)
        self.click('retry')
        self.assertFalse(page.profile.error)
        self.assertEqual(page.counts['attempts'], 25)

    def test_reading_does_not_hold_a_player_on_the_page(self):
        self.browse()
        request = Future()
        self.hall.career_store = Mock()
        self.hall.career_store.snapshot.return_value = request
        self.assertEqual(self.press('t'), 'read_statistics')
        self.assertEqual(self.hall.stats.controls, ['back'])
        self.assertFalse(self.hall.stats.ready())
        request.cancel()
        self.assertTrue(self.hall.stats.ready())
        self.assertIn('retry', self.hall.stats.controls)
        self.press('Escape')
        self.assertIsNone(self.hall.stats)
        self.hall.career_store.snapshot.side_effect = RuntimeError('Worker unavailable')
        self.press('t')
        self.assertTrue(self.hall.stats.profile.error)
        self.assertIn('retry', self.hall.stats.controls)
