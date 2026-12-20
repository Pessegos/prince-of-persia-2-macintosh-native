"""Time alignment, practice isolation and visual priority without game files."""

import unittest
from unittest.mock import patch

from PIL import Image

from pop2.ghost_art import GhostArt, separation, tinted
from pop2.ghost_pose import LOADED
from pop2.ghost_race import Ghost, locate
from pop2.ghost_track import Track
from pop2.practice import PracticeLog, PracticeOptions
from pop2.preferences import Preferences, load_preferences
from pop2.render_opening import ROOM_HEIGHT, ROOM_ORIGIN_X, ROOM_WIDTH
from pop2.speedrun import Speedrun, Target
from tests.test_ghost_track import segment, pose, run_for
from tests.test_hall_history import finish


class GhostRaceTests(unittest.TestCase):
    def setUp(self):
        self.rival = Track()
        self.live = Track()

    def at(self, room, n=1, entry=1, **options):
        return locate(self.rival, self.live, run_for(self.live), n, room, entry, **options)

    def test_recorded_lead_only_moves_the_picture(self):
        segment(self.rival, 1, [pose(2)] * 4 + [pose(4, x=x) for x in range(120, 155)])
        segment(self.live, 1, [pose(2)] * 6 + [pose(4)])
        self.assertEqual(self.at(4), (pose(4, x=123), 10))
        self.assertEqual(self.at(4, lead=1), (pose(4, x=135), 10))
        self.assertEqual(self.at(4, lead=5), (None, 10))

    def test_rejoin_at_a_common_room_even_when_the_ghost_is_behind(self):
        segment(self.rival, 1, [pose(1), pose(3), pose(2), pose(4), pose(4)])
        live = segment(self.live, 1, [pose(1), pose(2)])
        self.assertEqual(self.at(2), (pose(2), -5))
        self.assertEqual(self.at(4), (None, -5))
        live.append(pose(4))
        self.assertEqual(self.at(4), (pose(4), -5))
        for _ in range(23):
            live.append(pose(4))
        self.assertEqual(self.at(4), (None, None))

    def test_different_visit_and_checkpoint_load_never_match_the_first_pass(self):
        segment(self.rival, 1, [pose(0), pose(1), pose(0), pose(0), pose(0)])
        live = segment(self.live, 1, [pose(0), pose(0)])
        self.assertEqual(self.at(0), (None, None))
        self.live.branch = LOADED
        self.assertEqual(self.at(0), (pose(0), 0))
        live.append(pose(0, flags=LOADED))
        self.live.branch = 0
        self.assertEqual(self.at(0), (pose(0), 0))
        self.assertEqual(self.at(1), (None, 10))

    def test_each_level_can_reset_without_splicing_either_ruins_route(self):
        segment(self.rival, 6, [pose(1)] * 5)
        segment(self.rival, 7, [pose(3), pose(4), pose(4), pose(5)], entry=2)
        segment(self.live, 6, [pose(1)])
        segment(self.live, 7, [pose(3)])
        self.assertEqual(self.at(4, 7, 1, sync=True), (None, None))
        self.live.levels[7].entry = 2
        self.assertEqual(self.at(4, 7, 2), (None, -20))
        self.assertEqual(self.at(4, 7, 2, paired=True, sync=True), (None, -20))
        self.assertEqual(self.at(4, 7, 2, sync=True), (pose(4), 0))
        self.assertEqual(self.at(4, 8), (None, None))

    def test_practice_best_is_specific_to_life_entry_and_scene_setting(self):
        log = PracticeLog()
        opts = PracticeOptions(7, entry=2)
        segment(self.rival, 7, [pose(3)], entry=2)
        game = unittest.mock.Mock(campaign=run_for(self.rival), ruins_entry=2)
        log.begin(opts, None).finish(game, log, 1, recording=self.rival)
        self.assertIs(log.recording_for(opts), self.rival)
        for other in (PracticeOptions(7), PracticeOptions(7, 2, skip=False), PracticeOptions(7, 2, life=6)):
            self.assertIsNone(log.recording_for(other))
        segment(self.live, 7, [pose(3)] * 5, entry=2)
        game.campaign = run_for(self.live)
        later = log.begin(opts, None).finish(game, log, 2, recording=self.live)
        self.assertIs(log.recording_for(opts), self.rival)
        self.assertIs(later.recording, self.live)
        expired = log.begin(opts, None).finish(game, log, 3, expired=True, recording=self.live)
        self.assertIsNone(expired.recording)

    def test_default_and_invalid_ghost_preferences(self):
        with patch('pop2.preferences._saved', return_value=dict(ghost_mode='race!',
                   ghost_last_mode='off', ghost_last_practice='level', practice_timer=1,
                   ghost_practice='target', ghost_lead=True, ghost_opacity=500, ghost_style='neon')):
            self.assertEqual(load_preferences(), Preferences())
        self.assertEqual(Ghost().choices(), dict(ghost_mode='off', ghost_practice='off',
                         ghost_last_mode='race', ghost_last_practice='best',
                         ghost_lead=1, ghost_style='original', ghost_opacity=55))

    def test_remember_existing_modes_across_a_restart_with_both_displays_off(self):
        # Old preferences did not have separate last-used modes.
        clock = Speedrun(enabled=True)
        settings = Preferences(ghost_mode='level', ghost_practice='run', ghost_opacity=65)
        ghost = Ghost.from_preferences(settings, clock, None)
        ghost.toggle(clock, practicing=False)
        self.assertEqual((clock.enabled, ghost.mode), (False, 'off'))
        self.assertEqual((clock.practice_timer, ghost.practice), (True, 'run'))
        ghost.toggle(clock, practicing=True)
        self.assertEqual((clock.practice_timer, ghost.practice), (False, 'off'))
        saved = Preferences(**clock.choices(), **ghost.choices())
        clock = Speedrun.from_preferences(saved)
        ghost = Ghost.from_preferences(saved, clock, None)
        self.assertFalse(clock.enabled or clock.practice_timer)
        ghost.toggle(clock, practicing=True)
        self.assertEqual((clock.enabled, ghost.mode), (False, 'off'))
        self.assertEqual((clock.practice_timer, ghost.practice), (True, 'run'))
        ghost.toggle(clock, practicing=False)
        self.assertEqual((clock.enabled, ghost.mode, ghost.opacity), (True, 'level', 65))

    def test_a_partial_display_turns_off_then_enables_both_for_the_current_context(self):
        clock = Speedrun()
        ghost = Ghost()
        ghost.set_mode('level')
        ghost.toggle(clock, practicing=False)
        self.assertFalse(clock.enabled)
        self.assertEqual(ghost.mode, 'off')
        ghost.toggle(clock, practicing=False)
        self.assertTrue(clock.enabled)
        self.assertEqual(ghost.mode, 'level')
        ghost.toggle(clock, practicing=True)
        self.assertFalse(clock.practice_timer)
        self.assertEqual(ghost.practice, 'off')
        ghost.toggle(clock, practicing=True)
        self.assertTrue(clock.practice_timer)
        self.assertEqual(ghost.practice, 'best')
        self.assertTrue(clock.enabled)
        self.assertEqual(ghost.mode, 'level')

    def test_loading_a_different_target_discards_the_in_flight_recording(self):
        first, second = finish(), finish('Player two', day=2)
        clock = Speedrun(enabled=True, target=Target.from_finish(first))
        ghost = Ghost(mode='race')
        with patch('pop2.ghost_race.LiveRead') as reader:
            ghost.bind(clock, None, background=True)
            job = reader.return_value
            job.done.return_value = False
            self.assertFalse(ghost.poll())
            self.assertIsNone(ghost.reference)
            clock.target = Target.from_finish(second)
            with patch('pop2.ghost_race.read_finish', return_value=self.rival):
                ghost.bind(clock, None)
            job.cancel.assert_called_once_with()
            job.track = self.live
            job.done.return_value = True
            self.assertFalse(ghost.poll())
            self.assertEqual(ghost.source, second.victory.id)
            self.assertIs(ghost.reference, self.rival)

    def test_unavailable_background_reader_keeps_the_chosen_time_and_timer(self):
        clock = Speedrun(enabled=True, target=Target.from_finish(finish()))
        ghost = Ghost(mode='level')
        with patch('pop2.ghost_race.LiveRead', side_effect=RuntimeError):
            ghost.bind(clock, None, background=True)
        self.assertIsNone(ghost.reference)
        self.assertIsNone(ghost.loading)
        self.assertEqual(ghost.source, clock.target.finish.victory.id)
        self.assertEqual((clock.enabled, ghost.mode), (True, 'level'))

    def test_selected_practice_run_compares_only_the_recorded_route_without_turning_on_the_timer(self):
        segment(self.rival, 6, [pose(4)] * 12)
        segment(self.rival, 7, [pose(5)] * 12, entry=2)
        clock = Speedrun(target=Target.from_finish(finish()))
        ghost = Ghost(practice='run', reference=self.rival)
        target = ghost.practice_target(clock)
        self.assertIsNone(PracticeOptions(7).reference(*target))
        self.assertEqual(PracticeOptions(7, entry=2).reference(*target), 60)
        self.assertEqual(PracticeOptions(6, paired=True).reference(*target), 120)
        self.assertIsNone(PracticeOptions(6).reference(*target))
        for route, expected in ((1, None), (2, 60)):
            log = PracticeLog()
            attempt = log.begin(PracticeOptions(6), *target)
            game = unittest.mock.Mock(campaign=run_for(self.rival), ruins_entry=route)
            self.assertEqual(attempt.finish(game, log, 1).target, expected)
        self.assertFalse(clock.enabled)
        clock.enabled = True
        ghost.practice = 'best'
        self.assertEqual(ghost.practice_target(clock), (None, None))
        ghost.practice = 'off'
        self.assertEqual(ghost.practice_target(clock), (clock.target, None))

    def test_six_remembers_the_exit_per_setup_and_never_races_a_superseded_best(self):
        log = PracticeLog()
        segment(self.rival, 6, [pose(3)] * 2)
        segment(self.live, 6, [pose(2)])
        left, right = PracticeOptions(6), PracticeOptions(6, life=6)
        for opts, route in ((left, 1), (right, 2)):
            game = unittest.mock.Mock(campaign=run_for(self.rival), ruins_entry=route)
            log.begin(opts, None).finish(game, log, 3, recording=self.rival)
        self.assertIs(log.recording_for(left), self.rival)
        self.assertIs(log.recording_for(right), self.rival)
        self.live.stopped = True
        game.campaign = run_for(self.live)
        log.begin(right, None).finish(game, log, 4, recording=self.live)
        self.assertEqual(log.best[right.category(2)], 5)
        self.assertIsNone(log.recording_for(right))
        self.assertIs(log.recording_for(left), self.rival)


class GhostArtTests(unittest.TestCase):
    def test_keep_the_original_sprite_and_no_added_rim_on_either_tint(self):
        sprite = Image.new('RGBA', (7, 7))
        sprite.paste((50, 20, 10, 255), (1, 1, 6, 6))
        self.assertIs(tinted(sprite, 'original'), sprite)
        for style in ('ice', 'gold'):
            colour = tinted(sprite, style)
            self.assertEqual(colour.getchannel('A').tobytes(), sprite.getchannel('A').tobytes())
            self.assertEqual(colour.getpixel((1, 2)), colour.getpixel((2, 2)))
            self.assertNotEqual(colour.getpixel((1, 2)), sprite.getpixel((1, 2)))

    def test_overlap_fades_and_live_actor_pixels_always_win_even_upside_down(self):
        player = (10, 20, 30, 60)
        self.assertEqual(separation(player, player), 0)
        self.assertLess(0, separation((25, 20, 45, 60), player))
        self.assertLess(separation((25, 20, 45, 60), player), 1)
        self.assertEqual(separation((10, 90, 30, 130), player), 1)
        layer = Image.new('RGBA', (ROOM_WIDTH, ROOM_HEIGHT))
        layer.paste((255, 0, 0, 150), (0, 0, ROOM_WIDTH, 10))
        actor = Image.new('RGBA', layer.size)
        actor.paste((0, 0, 0, 255), (3, 0, 4, 10))
        painter = GhostArt.__new__(GhostArt)
        painter.layer = lambda *args, **kwargs: layer
        for flipped, y in ((False, 0), (True, ROOM_HEIGHT - 1)):
            viewport = Image.new('RGBA', (512, 384), 'white')
            painter.overlay(viewport, None, None, None, player, [(None, actor)], 'ice', 55, flipped)
            painted = (255, 105, 105, 255)
            self.assertEqual(viewport.getpixel((ROOM_ORIGIN_X, y)), painted)
            self.assertEqual(viewport.getpixel((ROOM_ORIGIN_X + ROOM_WIDTH - 1, y)), painted)
            for x in (0, ROOM_ORIGIN_X + 3, 511):
                self.assertEqual(viewport.getpixel((x, y)), (255,) * 4)
