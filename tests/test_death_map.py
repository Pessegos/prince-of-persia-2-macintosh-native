"""Cross-check Hall locations against game scenery generated off-screen."""

from concurrent.futures import ThreadPoolExecutor
import random
import unittest
from unittest.mock import patch

from pop2.death_map import CLOSEUP, OVERVIEW, scenery
from pop2.death_report import DeathReport
from pop2.game_session import GameResources
from pop2.paths import ASSET_DIR


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
class DeathMapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = GameResources.load()

    def setUp(self):
        scenery.cache_clear()
        self.addCleanup(scenery.cache_clear)

    def test_scoped_randomness_and_separate_floors_across_the_level_four_cut(self):
        level = self.resources.level(4)
        before = random.getstate()
        with patch('random.seed', side_effect=AssertionError('Global seed modified')), \
                patch('random.randint', side_effect=AssertionError('Global sequence used')), \
                ThreadPoolExecutor(max_workers=1) as worker:
            art = worker.submit(scenery, level).result(timeout=30)
        self.assertEqual(random.getstate(), before)
        self.assertIs(scenery(level), art)
        self.assertEqual(art.overview.size, OVERVIEW)
        self.assertEqual(art.details[15].size, CLOSEUP)
        self.assertNotEqual(art.details[15].tobytes(), art.details[16].tobytes())
        report = DeathReport('campaign', 4)
        report.add(4, 'fall', 3, (16, 181, 226), (15, 132, 346))
        origin, = report.hotspots(art.rooms)
        impact, = report.hotspots(art.rooms, origins=False)
        self.assertEqual(art.rooms[15][3], art.rooms[16][1])
        self.assertLess(art.position(origin)[1], art.rooms[16][1])
        self.assertGreaterEqual(art.position(impact)[1], art.rooms[16][1])
        self.assertEqual(art.position(origin, close=True), (72, 191))
        self.assertEqual(art.position(impact, close=True), (100, 124))

    def test_desert_room_labels_are_not_indices_and_omissions_are_preserved(self):
        beach = scenery(self.resources.level(2))
        # F3 calls the middle beach room "Room 1". Its left neighbour is room ID 0.
        self.assertLess(beach.rooms[0][0], beach.rooms[1][0])
        self.assertLess(beach.rooms[1][0], beach.rooms[2][0])
        temple = scenery(self.resources.level(13))
        self.assertNotIn(13, temple.rooms)
        tower = scenery(self.resources.level(14))
        self.assertFalse({8, 9, 10} & set(tower.rooms))
        self.assertLessEqual(scenery.cache_info().currsize, 2)
