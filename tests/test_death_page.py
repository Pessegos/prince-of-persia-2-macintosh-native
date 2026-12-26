"""Heatmap navigation without the game resources or a desktop."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image

from pop2.career_store import Site, write_batch
from pop2.death_map import CLOSEUP, OVERVIEW, Scenery
from pop2.death_page import MAP_X, MAP_Y, ROOM_X, ROOM_Y
from pop2.game_menu import GameMenu
from pop2.hall_of_fame import HallOfFamePage
from pop2.hall_view import HallView, controls, draw_hall
from pop2.practice import PracticeOptions
from tests.test_death_report import examples


def blank_map(number):
    rooms = {15: (10, 0, 208, 175), 16: (208, 0, 406, 175)}
    return Scenery(Image.new('RGB', OVERVIEW), rooms, {i: Image.new('RGB', CLOSEUP) for i in rooms})


class DeathPageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'hall.json'
        self.profile = self.path.with_name('career.sqlite3')
        self.pictures = patch('pop2.death_page.scenery', side_effect=blank_map)
        self.draw = self.pictures.start()
        self.addCleanup(self.pictures.stop)

    def start(self, batch=None):
        self.assertTrue(write_batch(self.profile, batch or examples()))
        self.before = self.profile.read_bytes()
        self.hall = HallOfFamePage.browse(self.path)
        self.hall.speed.ghost.resources = SimpleNamespace(level=lambda number: number)
        self.menu = GameMenu(page='hall', hall_page=self.hall)
        self.hall.key('t')
        self.stats = self.hall.stats
        self.addCleanup(self.check_unchanged)

    def check_unchanged(self):
        self.assertEqual(self.profile.read_bytes(), self.before)
        self.assertFalse(self.path.exists())

    def test_setup_shortcut_preserves_settings_for_the_selected_level_only(self):
        self.start()
        speed = self.hall.speed
        speed.log.last = PracticeOptions(6, paired=True, life=8, skip=False)
        self.click('deaths')
        self.assertNotIn('practice', self.stats.controls)
        for n in (6, 7, 14):
            self.click(n)
            self.assertIn('practice', self.stats.controls)
            self.assertEqual(self.hall.click('practice'), 'changed')
            self.assertEqual(speed.options, PracticeOptions(6, life=8, skip=False) if n == 6 else
                             PracticeOptions.at_level(n, skip=False))
            self.assertEqual(self.hall.key('Escape'), 'changed')
            self.assertEqual((self.stats.panel.level, self.stats.focus), (n, 'practice'))
            self.click('back')
        self.assertTrue(speed.log.last.paired)
        self.assertEqual(speed.log.attempts, {})

    def test_a_paused_trial_cannot_open_another_trial_from_any_map(self):
        self.start()
        self.hall.speed.practicing = True
        self.click('deaths')
        self.click(4)
        self.assertNotIn('practice', dict(controls(self.hall)))
        self.hall.key('Return')
        self.assertEqual(self.stats.panel.screen, 'close')
        self.assertNotIn('practice', self.stats.controls)

    def click(self, key, *, double=False):
        x, y, right, bottom = dict(controls(self.hall))[key]
        point = ((x + right) // 2, (y + bottom) // 2)
        self.assertEqual(self.menu.hit(*point), key)
        self.menu.hover(*point)
        self.finish(self.menu.click(*point, double=double))

    def finish(self, action):
        if action == 'read_statistics':
            self.assertEqual(self.stats.controls, ['back'])
            self.stats.pending.result(timeout=5)
            self.assertTrue(self.stats.ready())
        self.assertIn(self.stats.focus, self.stats.controls)
        self.assertTrue(set(self.stats.controls) <= dict(controls(self.hall)).keys())
        self.labels()

    def labels(self):
        with patch.object(HallView, 'text', return_value=8) as text:
            draw_hall(self.menu, Image.new('RGBA', (512, 384)), None)
        return {str(call.args[0]) for call in text.call_args_list}

    def test_from_career_to_the_ledge_and_back_to_the_same_level_and_filter(self):
        self.start()
        self.click('deaths')
        panel = self.stats.panel
        self.assertEqual((self.stats.focus, panel.total), (4, 14))
        self.click('cause')
        self.assertTrue({'50%', 'Falls', 'All levels    /    14 deaths'} <= self.labels())
        self.click('all')
        self.draw.assert_not_called()
        self.finish(self.hall.key('Return'))
        self.draw.assert_called_once_with(4)
        self.assertIn('12 deaths    /    9 mapped', self.labels())
        self.assertEqual((panel.selected.room, panel.selected.total), (15, 5))
        self.assertTrue(self.stats.origins)
        self.assertIsNone(self.menu.hit(MAP_X, MAP_Y))
        self.menu.click(MAP_X, MAP_Y)
        self.assertEqual(panel.screen, 'map')
        x, y = panel.art.position(panel.selected)
        self.menu.click(x + MAP_X, y + MAP_Y)
        self.assertEqual(panel.screen, 'close')
        self.assertTrue({'At this spot', '5', 'Falls', '4', 'Guards', '1'} <= self.labels())
        self.click('origin')
        self.assertFalse(self.stats.origins)
        self.assertEqual((panel.screen, panel.selected.room, panel.selected.total), ('close', 16, 4))
        self.click('origin', double=True)
        self.assertEqual(panel.selected.total, 5)
        self.click('cause')
        self.click('fall')
        self.assertEqual((panel.screen, panel.total, panel.selected.total), ('map', 7, 4))
        self.assertIn('7 deaths    /    4 mapped', self.labels())
        self.hall.key('Escape')
        self.assertEqual((panel.screen, self.stats.focus, panel.cause), ('levels', 4, None))
        self.hall.key('Escape')
        self.assertEqual((self.stats.detail, self.stats.focus), ('', 'deaths'))

    def test_follow_a_minor_spot_on_toggle_even_if_unrelated_sites_are_hotter(self):
        self.start()
        self.click('levels')
        self.click(4)
        self.click('deaths')
        panel = self.stats.panel
        self.hall.key('End')
        self.assertEqual(panel.selected.counts, {'scythe': 2})
        self.hall.key('Return')
        self.assertEqual(panel.screen, 'close')
        x, y = panel.art.position(panel.spots[1], True)
        self.assertTrue(self.menu.hover(x + ROOM_X, y + ROOM_Y))
        self.assertEqual(panel.selected.counts, {'lava': 2})
        self.stats.reverse_cycle('origin')
        self.assertEqual(panel.selected.counts, {'lava': 2})
        self.hall.key('Return', backwards=True)
        self.assertTrue(self.stats.origins)
        self.assertEqual(panel.selected.counts, {'lava': 2})
        self.hall.key('Left')
        self.assertEqual(panel.selected.total, 5)
        self.hall.key('Escape')
        self.hall.key('Escape')
        self.assertEqual((self.stats.detail, self.stats.level, self.stats.focus), ('level', 4, 'deaths'))
        self.hall.key('Escape')
        self.assertEqual(self.stats.focus, 4)

    def test_global_cause_is_removable_on_a_level_with_no_matching_deaths(self):
        self.start()
        self.click('deaths')
        self.click('cause')
        self.click('fall')
        self.click(13)
        self.assertIn('No matching deaths on this level.', self.labels())
        self.assertNotIn('spot', self.stats.controls)
        self.click('cause')
        self.assertEqual(self.stats.focus, 'fall')
        self.click('all')
        self.assertIn('No positions on the visible map.', self.labels())
        self.assertEqual(self.stats.panel.total, 2)
        self.click('back')
        self.assertEqual((self.stats.focus, self.stats.panel.cause), (13, 'fall'))
        self.hall.key('Home')
        self.assertEqual(self.stats.focus, 4)
        self.hall.key('Right')
        self.assertEqual(self.stats.focus, self.stats.panel.levels[7])

    def test_return_from_a_shared_landing_keeps_the_chosen_ledge(self):
        batch = examples()
        batch.add('campaign', 4, 'deaths')
        batch.deaths[Site('campaign', 4, 'fall', 3, 16, 181, 226, 15, 254, 226)] = 1
        self.start(batch)
        for key in ('deaths', 4, 'cause', 'fall'):
            self.click(key)
        panel = self.stats.panel
        self.hall.key('End')
        self.hall.key('Return')
        self.assertEqual((panel.selected.x, panel.selected.total), (254, 1))
        self.click('origin')
        self.assertEqual((panel.selected.x, panel.selected.total), (181, 5))
        self.click('origin')
        self.assertEqual((panel.selected.x, panel.selected.total), (254, 1))
        self.click('origin')
        self.hall.key('Home')  # A new selection starts a new pair.
        self.click('origin')
        self.assertEqual((panel.selected.x, panel.selected.total), (132, 4))

    def test_an_unmapped_impact_does_not_point_at_an_unrelated_landing(self):
        batch = examples()
        batch.add('campaign', 4, 'deaths')
        batch.deaths[Site('campaign', 4, 'fall', 3, 16, 165, 720, 15, 254, 226)] = 1
        self.start(batch)
        for key in ('deaths', 4, 'cause', 'fall'):
            self.click(key)
        panel = self.stats.panel
        self.hall.key('End')
        self.hall.key('Return')
        self.click('origin')
        self.assertIn('No linked impact on this map.', self.labels())
        self.assertEqual(panel.screen, 'map')
        self.click('origin')
        self.assertEqual((panel.screen, panel.selected.x), ('close', 254))
        self.click('origin')
        self.hall.key('Right')
        self.assertEqual(panel.selected.x, 181)
        self.assertNotIn('No linked impact on this map.', self.labels())
        self.click('origin')
        self.assertEqual((panel.screen, panel.selected.x), ('map', 132))

    def test_practice_filter_and_no_artwork_still_expose_causes(self):
        self.start()
        self.draw.side_effect = OSError
        self.click('mode')
        self.click('mode')
        self.assertEqual(self.stats.mode, 'practice')
        self.click('deaths')
        self.click(4)
        self.assertIn('Scenery unavailable', self.labels())
        self.click('cause')
        self.assertTrue({'Unknown', '5', '100%'} <= self.labels())
        self.hall.key('Escape')
        self.assertEqual(self.stats.focus, 'cause')

    def test_paged_causes_with_keys_and_pointer(self):
        batch = examples()
        for kind in ('water', 'poison', 'spikes', 'dart', 'skeleton'):
            batch.add('campaign', 4, 'deaths', 1)
            batch.deaths[Site('campaign', 4, kind, 3, 15, 135, 106)] += 1
        self.start(batch)
        self.click('deaths')
        self.click('cause')
        self.assertIn('Page 1 of 2', self.labels())
        self.click('next')
        self.assertIn('Page 2 of 2', self.labels())
        self.click('previous')
        self.hall.key('End')
        self.assertEqual(self.stats.focus, 'water')
        self.hall.key('Return')
        self.assertEqual(self.stats.panel.cause, 'water')
        self.assertEqual(self.stats.panel.total, 1)
        self.click('cause')
        self.assertEqual(self.stats.focus, 'water')
        self.hall.key('Home')
        self.assertEqual(self.stats.focus, 'all')
