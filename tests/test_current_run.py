"""Short bounded views of an active campaign without game resources."""

from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.campaign_timer import CampaignTimer
from pop2.current_run import CurrentRun, death_clip, latest_death
from pop2.ghost_files import decode, encode
from pop2.ghost_pose import DIED, LOADED, RETRY
from pop2.ghost_scenery import pack_room
from pop2.ghost_sound import AMBIENT, MIXED, START
from pop2.ghost_stage import MAX_STAGE
from pop2.ghost_track import Death, Track
from tests import test_ghost_track
from tests.test_ghost_track import TestResources, pose, run_for, segment


class CurrentTests(unittest.TestCase):
    def setUp(self):
        self.track = Track()
        self.part = segment(self.track, 1, [pose(2), pose(3)])

    def test_incomplete_or_expired_capture_never_claims_a_completed_level(self):
        self.assertIsNone(CurrentRun.paused(Track(), CampaignTimer(), 0))
        run = run_for(self.track)
        live = CurrentRun.paused(self.track, run, 0)
        self.assertIsNone(live.last_level())
        self.assertIsNone(live.last_death())
        self.assertIs(live.replay, self.track)
        self.assertFalse(live.missing_start)
        run.advance(1, 100)
        partial = CurrentRun.paused(self.track, run, 1)
        self.assertTrue(partial.missing_start)
        self.assertIsNone(partial.last_level())
        self.assertIs(partial.replay, self.track)
        self.track.stopped = True
        self.assertIsNone(CurrentRun.paused(self.track, run, 1))

    def test_last_completed_level_uses_its_own_clock_including_both_attempts(self):
        part = segment(self.track, 7, [pose(5), pose(6, duration=6, flags=RETRY), pose(4)], entry=2)
        segment(self.track, 8, [pose(3)])
        view = CurrentRun.paused(self.track, run_for(self.track), 7)
        clip = view.last_level()
        self.assertEqual(list(clip.levels), [7])
        self.assertEqual((clip.count, clip.ticks, clip.levels[7].entry), (3, 16, 2))
        self.assertEqual(clip.section_at(0).pose_at(5).room, 6)
        self.assertIsNone(clip.section_at(16))
        self.assertIsNone(view.death)
        self.assertEqual((part.start, self.track.ticks), (10, 31))
        self.assertIs(clip.levels[7].data, part.data)

    def test_short_death_excludes_other_attempts_and_following_load(self):
        part = segment(self.track, 2, [pose(1), pose(1, flags=RETRY | DIED), pose(2, flags=LOADED),
                                       pose(3, duration=6), pose(3, flags=RETRY | DIED),
                                       pose(4, flags=LOADED), pose(2, flags=RETRY)])
        # Like a restored sidecar, no untimed pictures are available.
        saved = encode(self.track, bytes(32), TestResources())
        track = decode(saved, bytes(32), TestResources())
        clip = CurrentRun.paused(track, run_for(track), 1).last_death()
        self.assertEqual((clip.ticks, clip.count), (11, 2))
        self.assertEqual(clip.levels[2].pose_at(0), pose(2))
        self.assertEqual(clip.levels[2].pose_at(10), pose(3, duration=6))
        self.assertEqual(part.pose_at(10).flags, LOADED)
        self.assertIsNone(latest_death(clip))

    def test_eight_seconds_keep_the_current_drawing_meters_music_and_exact_cues(self):
        part = segment(self.track, 3, [pose(7)] * 110)
        rooms = [pack_room((7, i, '', (), (), (), (), False, (), ())) for i in (0, 1)]
        part.scenery.ticks.extend((0, 200))
        part.scenery.values.extend(rooms)
        for i in range(110):
            groups = {'player': [test_ghost_track.StageTests.player], 'meters': [(2, 4, 5)]}
            if i == 1:
                groups['sound'] = [(AMBIENT, 99, 10), (START, 48, MIXED)]
            if i == 16:
                groups['sound'] = [(START, 40, MIXED)]
            part.stage.append(i, groups, MAX_STAGE)
        clip = death_clip(self.track, Death(3, part.ticks))
        self.assertEqual((clip.count, clip.ticks), (96, 480))
        cut = clip.levels[3]
        self.assertEqual(list(cut.scenery.ticks), [0, 130])
        self.assertEqual(cut.scenery.values, rooms)
        self.assertEqual(cut.stage.at(0)['meters'], [(2, 4, 5)])
        self.assertEqual(cut.stage.sounds, [(0, ((AMBIENT, 99, 75),)), (2, ((START, 40, MIXED),))])
        self.assertNotIn('sound', part.stage.at(14))
        loaded = decode(encode(clip, bytes(32), TestResources()), bytes(32), TestResources())
        self.assertIsNone(clip.first_difference(loaded))
        self.assertEqual(loaded.stage_bytes, clip.stage_bytes)
        self.assertEqual(loaded.scenery_bytes, clip.scenery_bytes)

    def test_impact_never_appears_in_the_race_or_updates_the_saved_result(self):
        run = run_for(self.track)
        before = encode(self.track, bytes(32), TestResources())
        extra = Track()
        segment(extra, 1, [pose(4, life=0)] * 7)
        self.track.dying = Death(1, self.part.ticks, extra)
        view = CurrentRun.paused(self.track, run, 0)
        for clip in (view.replay, view.last_death()):
            self.assertEqual((clip.ticks, clip.count), (45, 9))
            self.assertEqual(clip.levels[1].pose_at(44).life, 0)
        self.assertIs(view.replay, view.replay)
        self.assertEqual(before, encode(self.track, bytes(32), TestResources()))
        self.assertTrue(self.track.matches(run))
        self.assertEqual(run.total.deaths, 0)

    def test_an_impact_at_the_end_survives_more_retries_than_the_highlights_can_fit(self):
        from pop2.ghost_highlights import Highlights, MAX_CLIPS

        attempt = [pose(2, flags=RETRY | DIED)] + [pose(2)] * 124
        segment(self.track, 2, [pose(2)] * 125 + attempt * (MAX_CLIPS + 5))
        reel = Highlights(self.track, ending='impact')
        self.assertEqual(len(reel.clips), MAX_CLIPS)
        self.assertEqual(reel.clips[-1].stop, self.track.ticks)
        self.assertEqual(reel.clips[-1].moment, reel.events[-1])

    def test_recording_at_capacity_still_has_the_immediate_death_clip(self):
        extra = Track()
        segment(extra, 1, [pose(4, life=0)])
        self.track.dying = Death(1, self.part.ticks, extra)
        with patch('pop2.current_run.MAX_FRAMES', self.track.count):
            live = CurrentRun.paused(self.track, run_for(self.track), 0)
            self.assertIs(live.replay, self.track)
        self.assertEqual(live.last_death().ticks, 15)
        self.assertEqual(self.track.ticks, 10)

    def test_carry_never_drops_the_first_picture_to_make_room_for_music(self):
        part = segment(self.track, 3, [pose(7)] * 97)
        player = {'player': [test_ghost_track.StageTests.player]}
        part.stage.append(0, dict(player, sound=[(AMBIENT, 99, 10)]), MAX_STAGE)
        part.stage.append(1, player, MAX_STAGE)
        from pop2.ghost_stage import pack

        with patch('pop2.ghost_stage.MAX_PACKET', len(pack(player))):
            clip = death_clip(self.track, Death(3, part.ticks))
        self.assertEqual(clip.levels[3].stage.at(0), player)

    def test_wait_is_bounded_and_only_a_retry_commits_a_death(self):
        scene = SimpleNamespace(game=SimpleNamespace(level=SimpleNamespace(number=1, data=b'level'), caverns=None),
                                death=SimpleNamespace(can_restart=False))
        with patch('pop2.ghost_track.sample', return_value=pose(3)), patch.object(Track, 'record_stage'):
            for _ in range(1000):
                self.track.record_death(scene, 1000 / 12)
            self.assertEqual(self.track.dying.extra.ticks, 240)
            self.track.record(scene, 5)  # altar revival
            self.assertIsNone(latest_death(self.track))
            self.track.record_death(scene, 1000 / 12)
            previous = latest_death(self.track)
            self.track.branch = RETRY | DIED
            self.track.record(scene, 5)
            self.assertIs(latest_death(self.track), previous)
            self.track.record_death(scene, 1000 / 12)
            self.assertIsNot(latest_death(self.track), previous)
            self.track.record(scene, 5)
            self.assertIs(latest_death(self.track), previous)
            scene.death.can_restart = True
            self.track.record_death(scene, 1000 / 12)
            self.assertIsNone(self.track.dying)

    def test_reentering_a_level_clears_a_previous_exit(self):
        self.track.completed = 1
        self.assertEqual(CurrentRun.paused(self.track, run_for(self.track), 0).completed, 1)
        scene = SimpleNamespace(game=SimpleNamespace(level=SimpleNamespace(number=1), caverns=None))
        with patch('pop2.ghost_track.sample', return_value=pose(3)), patch.object(Track, 'record_stage'):
            self.track.record(scene, 5)
        self.assertIsNone(CurrentRun.paused(self.track, run_for(self.track), 0).completed)

    def test_clip_controls_highlights_and_films_never_invent_a_victory(self):
        from pop2.ghost_markers import INK
        from pop2.speedrun_page import SpeedrunPage

        page = SpeedrunPage()
        segment(self.track, 14, [pose(1), pose(3, sequence=55)])
        cases = [('recording', 'Replay end'), ('end', 'Level 14 end'), ('death', 'Death')]
        for ending, label in cases:
            with self.subTest(ending=ending):
                self.assertEqual(page.ghost.watch(page, self.track, ending=ending), 'watch_route')
                viewer = page.ghost.viewer
                timeline = viewer.highlights
                self.assertIsNone(timeline.bookmarks.path)
                self.assertTrue(timeline.clips)
                self.assertEqual(timeline.events[-1].elapsed, self.track.ticks)
                self.assertEqual(timeline.events[-1].label, label)
                self.assertIn(ending, INK)
                if ending == 'death':
                    self.assertFalse(viewer.stories)
                else:
                    self.assertEqual([film.key for _, film in viewer.stories[self.track]], ['spell'])
                viewer.watch_highlights()
                viewer.select_clip(len(timeline.clips))
                self.assertFalse(viewer.playing)
                self.assertEqual(viewer.position, viewer.total)
                self.assertEqual(page.back(), 'changed')
