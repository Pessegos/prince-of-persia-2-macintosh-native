"""Career accounting without a display or imported game assets."""

from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace as Record
import unittest
from unittest.mock import patch

from pop2.campaign_timer import CampaignTimer, LevelStats
from pop2.career import Career
from pop2.rebirth import DeathState


def totals(path):
    with closing(sqlite3.connect(path)) as db:
        return {(mode, level, stat): value for mode, level, stat, value in db.execute('SELECT * FROM totals')}


def sites(path):
    with closing(sqlite3.connect(path)) as db:
        return list(db.execute('SELECT * FROM deaths ORDER BY level, cause'))


class CareerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'career.sqlite3'
        self.stats = Career(self.path)
        self.addCleanup(self.stats.close)
        self.scene = Record(
            career=self.stats, game=Record(campaign=CampaignTimer(), level=Record(number=1),
                                           story=Record(minutes=30)),
            combat=Record(crossing_offset=lambda old, new: (0, 0) if old == new else
                          (510, 0) if (old, new) == (0, 1) else (0, 3)),
            practice=None, death=DeathState(), room_id=0,
            terrain_motion=Record(room=0, row=0, falling=False, dead=False, sinking=False),
            sequence_state=Record(target_x=499, current_y=0))

    def play(self, level, ticks=5):
        self.scene.game.level.number = level
        billed = self.scene.game.campaign.advance(level, ticks * 1000 / 60)
        self.stats.play(self.scene, billed)

    def test_periodic_save_uses_play_time_and_exit_includes_the_last_update(self):
        store = self.stats.store
        self.play(1)
        store.worker.submit(lambda: None).result(timeout=5)
        self.assertEqual(totals(self.path)['campaign', 1, 'ticks'], 5)
        for _ in range(90):
            self.play(1)
        for _ in range(75):
            self.play(1, 6)
        store.worker.submit(lambda: None).result(timeout=5)
        self.assertEqual(totals(self.path)['campaign', 1, 'ticks'], 905)
        self.play(1)
        self.stats.close()
        self.assertEqual(totals(self.path)['campaign', 1, 'ticks'], 910)

    def test_load_does_not_duplicate_a_saved_prefix_or_undo_a_death(self):
        s = self.scene
        self.play(1)
        saved = s.game.campaign.to_record()
        self.play(1, 6)
        s.death.begin(14, scene=s, cause='guard')
        s.death.begin(0, scene=s)
        for _ in range(2):
            s.game.campaign = CampaignTimer.from_record(saved)
            s.game.campaign.loads += 1
            self.stats.loaded(s)
            self.play(1)
        self.stats.close()
        t = totals(self.path)
        self.assertEqual(t['campaign', 1, 'ticks'], 21)
        self.assertEqual(t['campaign', 1, 'starts'], 1)
        self.assertEqual(t['campaign', 1, 'loads'], 2)
        self.assertEqual(t['campaign', 1, 'attempts'], 3)
        self.assertEqual(t['campaign', 1, 'deaths'], 1)
        self.assertNotIn(('campaign', 1, 'retries'), t)
        self.assertEqual(s.game.campaign.total, LevelStats(10))

    def test_an_independent_practice_run_and_assists_cannot_inflate_clean_records(self):
        s = self.scene
        self.play(1)
        campaign = s.game.campaign
        s.practice = object()
        s.game.campaign = CampaignTimer(partial=True)
        self.play(14, 6)
        self.stats.clear(s)
        self.stats.end(practice=True)
        s.practice = None
        s.game.campaign = campaign
        self.play(1)
        self.stats.clear(s)
        s.game.campaign.assisted = True
        self.play(2)
        self.stats.clear(s)
        s.game.campaign = CampaignTimer(partial=True, loads=1)
        self.stats.loaded(s)
        self.play(4)
        self.stats.close()
        t = totals(self.path)
        self.assertEqual(t['campaign', 1, 'attempts'], 1)
        self.assertEqual(t['campaign', 1, 'ticks'], 10)
        self.assertEqual(t['practice', 14, 'ticks'], 6)
        self.assertEqual(t['practice', 14, 'clears'], 1)
        self.assertEqual(t['assisted', 2, 'max_streak'], 1)
        self.assertEqual(t['partial', 4, 'ticks'], 5)
        self.assertFalse(any(stat == 'wins' for _, _, stat in t))

    def test_distance_rebases_both_room_axes_and_never_charges_a_warp_or_retry(self):
        s, motion = self.scene, self.scene.terrain_motion
        self.play(1)
        motion.room = 1
        s.sequence_state.target_x = 1
        self.play(1)  # 499 -> 511
        motion.row = 2
        s.sequence_state.current_y = 100
        self.play(1)  # discontinuity, not a physical step
        motion.room = 2
        motion.row = 0
        s.sequence_state.current_y = 0
        self.play(1)  # 446 -> 466
        self.stats.warped(s)
        s.sequence_state.target_x = 12
        self.play(1)
        self.stats.restart(s, died=False)
        s.sequence_state.target_x = 53
        self.play(1)
        s.combat.crossing_offset = lambda old, new: (0, 0)
        motion.room = 10
        s.sequence_state.target_x = 83
        self.play(1)  # unrelated rooms with nearby local coordinates
        self.stats.close()
        self.assertEqual(totals(self.path)['campaign', 1, 'distance_mpx'], 32000)

    def test_map_jump_on_a_partial_clock_keeps_earlier_activity_separate(self):
        s = self.scene
        s.game.campaign.partial = True
        self.play(4)
        s.game.campaign.assisted = True
        self.stats.warped(s)
        self.play(4, 6)
        self.stats.clear(s)
        self.stats.close()
        t = totals(self.path)
        self.assertEqual(t['partial', 4, 'ticks'], 5)
        self.assertEqual(t['partial_assisted', 4, 'ticks'], 6)
        self.assertEqual(t['partial_assisted', 4, 'clear_ticks'], 11)
        self.assertEqual(t['partial_assisted', 4, 'warps'], 1)
        self.assertNotIn(('partial', 4, 'clears'), t)

    def test_fall_keeps_origin_and_unclipped_final_coordinates_only_once(self):
        s = self.scene
        self.play(1)
        s.terrain_motion.falling = True
        s.terrain_motion.room = s.room_id = 2
        s.sequence_state.target_x = -5
        s.sequence_state.current_y = 630
        self.play(1)
        s.death.begin(3, scene=s, cause='fall')
        s.death.begin(0, scene=s)
        s.terrain_motion.room = 10
        self.stats.close()
        self.assertEqual(sites(self.path), [('campaign', 1, 'fall', 3, 2, -5, 736, 0, 499, 106, 1)])

    def test_altar_revival_is_distinct_from_quitting_at_the_altar(self):
        s = self.scene
        s.room_id = s.terrain_motion.room = 3
        self.play(13)
        s.death.begin(10, scene=s, cause='bird_guard')
        self.stats.revived(s)
        s.death = DeathState()
        self.play(13)
        s.death.begin(16, scene=s, cause='altar')
        self.stats.close()
        t = totals(self.path)
        self.assertEqual((t['campaign', 13, 'revivals'], t['campaign', 13, 'deaths']), (1, 1))
        self.assertEqual([site[2] for site in sites(self.path)], ['altar'])

    def test_changing_assists_at_the_altar_does_not_preempt_revival(self):
        s = self.scene
        s.room_id = s.terrain_motion.room = 3
        self.play(13)
        s.death.begin(10, scene=s, cause='bird_guard')
        s.game.campaign.assisted = True
        self.stats.revived(s)
        self.stats.close()
        self.assertEqual(sites(self.path), [])
        self.assertEqual(totals(self.path)['assisted', 13, 'revivals'], 1)

    def test_deathless_streak_and_final_results_are_counted_once_before_the_name_dialog(self):
        s = self.scene
        with patch('pop2.career.time', return_value=12345):
            for level in range(1, 15):
                self.play(level)
                if level == 5:
                    s.death.begin(3, scene=s, cause='fall')
                    self.stats.restart(s, died=True)
                    s.game.campaign.restart(level, died=True)
                    s.death = DeathState()
                    self.play(level, 6)
                self.stats.clear(s)
                self.stats.clear(s)
        self.stats.close()
        t = totals(self.path)
        self.assertEqual(t['campaign', 4, 'max_streak'], 4)
        self.assertNotIn(('campaign', 5, 'deathless_clears'), t)
        self.assertEqual(t['campaign', 5, 'attempts'], 2)
        self.assertEqual(t['campaign', 5, 'clear_ticks'], 11)
        self.assertEqual(t['campaign', 14, 'max_streak'], 9)
        self.assertEqual(t['campaign', 14, 'min_win_ticks'], 76)
        self.assertEqual(t['campaign', 14, 'min_win_at'], 12345)
        self.assertEqual(t['campaign', 14, 'wins'], 1)
        self.assertEqual(sum(v for (_, _, k), v in t.items() if k == 'clears'), 14)
