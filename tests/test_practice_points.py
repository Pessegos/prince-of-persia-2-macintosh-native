"""Resume the picture seen in a replay, retaining the actual paused campaign."""

from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from PIL import ImageChops

from pop2 import ghost_files, practice_points, unfinished
from pop2.current_run import CurrentRun
from pop2.ghost_track import Track
from pop2.level_transition import LevelExit
from pop2.paths import ASSET_DIR
from pop2.practice_points import companion, select
from tests.test_ghost_track import TestResources, pose, run_for, segment
from tests.test_hall_integration import HallWindow


class PointFilesTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.slot = Path(directory.name) / 'slot'
        self.track = Track()
        self.part = segment(self.track, 4, [pose(2)] * 70)
        for i in range(70):
            if i != 5:
                self.part.points.append(i, str(i).encode())
        self.run = run_for(self.track)
        self.resources = TestResources()

    def test_only_local_copies_have_points_and_reloading_can_extend_an_incomplete_block(self):
        data = ghost_files.encode(self.track, bytes(32), self.resources)
        self.assertIsNone(select(ghost_files.decode(data, bytes(32), self.resources), 0))
        self.assertTrue(ghost_files.save_slot(self.slot, {}, self.track, self.run, self.resources))
        loaded = ghost_files.restore_slot(self.slot, {}, self.run, self.resources)
        for tick in (0, 159, 160, 320, 349, 350):
            self.assertEqual(select(loaded, tick).raw, str(min(69, tick // 5)).encode())
        self.assertIsNone(select(loaded, 25))
        level = loaded.levels[4]
        level.append(pose(3))
        level.points.append(70, b'new')
        loaded.count += 1
        self.assertTrue(ghost_files.save_slot(self.slot, {}, loaded, run_for(loaded), self.resources))
        again = ghost_files.restore_slot(self.slot, {}, run_for(loaded), self.resources)
        self.assertEqual(select(again, 350).raw, b'new')
        self.assertEqual(select(again, 345).raw, b'69')
        ghost_files.forget_slot(self.slot)
        self.assertFalse(companion(ghost_files.slot_path(self.slot)).exists())

    def test_missing_damaged_or_unrelated_companion_never_breaks_the_movie(self):
        self.assertTrue(ghost_files.save_slot(self.slot, {}, self.track, self.run, self.resources))
        path = companion(ghost_files.slot_path(self.slot))
        raw = path.read_bytes()
        for change in (None, raw[:-1], raw[:8] + bytes(32) + raw[40:], b'broken'):
            if change is not None:
                path.write_bytes(change)
            else:
                path.unlink()
            loaded = ghost_files.restore_slot(self.slot, {}, self.run, self.resources)
            self.assertEqual(loaded.ticks, self.track.ticks)
            self.assertIsNone(select(loaded, 0))

    def test_an_impact_never_uses_the_next_attempts_private_state(self):
        from pop2.current_run import death_clip
        from pop2.ghost_track import Death

        extra = Track()
        segment(extra, 4, [pose(4, life=0)] * 4)
        clip = death_clip(self.track, Death(4, 140, extra))
        # Frames 28..31 in the shared point store belong to the retry.
        self.assertEqual(select(clip, 140).raw, b'27')
        self.assertEqual(select(clip, clip.ticks).raw, b'27')

    def test_death_targets_only_use_available_frames_of_this_clip(self):
        from pop2.current_run import death_clip
        from pop2.ghost_track import Death

        clip = death_clip(self.track, Death(4, 350))
        part = clip.levels[4]
        part.points.blocks[0] = b'broken'
        targets = practice_points.death_targets(clip)
        self.assertNotIn(31, targets)
        self.assertEqual(targets[32].tick, 160)
        self.assertEqual(targets[69].tick, 345)
        self.assertIn(targets[70].tick, range(160, 345))
        part.points = practice_points.Points()
        self.assertEqual(practice_points.death_targets(clip), {})

    def test_only_the_last_fall_rewinds_and_a_short_clip_can_reach_earlier_in_the_same_attempt(self):
        from pop2.current_run import death_clip
        from pop2.ghost_pose import RETRY
        from pop2.ghost_stage import FALLING, ON_LEDGE, MAX_STAGE
        from pop2.ghost_track import Death

        def watch(flags, restart=-1):
            track = Track()
            part = segment(track, 4, [pose(2, current_y=0, flags=RETRY if i == restart else 0)
                                      for i in range(len(flags))])
            for i, bits in enumerate(flags):
                part.stage.append(i, {'player': [(0,) * 15 + (bits,)]}, MAX_STAGE)
                part.points.append(i, str(i).encode())
            clip = death_clip(track, Death(4, track.ticks))
            return clip, practice_points.death_targets(clip)

        # A catch, climb and second jump separate the first drop from the fatal one.
        clip, targets = watch([0] * 4 + [FALLING] * 5 + [ON_LEDGE] * 3 + [0] * 18 + [FALLING] * 8)
        self.assertEqual(targets[7].tick, 35)
        self.assertEqual(targets[10].tick, 50)
        self.assertEqual(targets[29].tick, 145)
        self.assertEqual(targets[30].tick, 85)
        self.assertEqual(targets[37], targets[clip.count])
        flags = [0] * 20 + [FALLING] * 100
        clip, targets = watch(flags)
        self.assertEqual(clip.ticks, 480)
        self.assertEqual(targets[0].point(clip).raw, b'7')
        self.assertEqual(targets[clip.count], targets[0])
        clip, targets = watch(flags, restart=20)
        self.assertTrue(targets[0].level_start)
        self.assertIsNone(targets[0].point(clip))

    def test_an_expansion_limit_and_invalid_compressed_data_are_local_failures(self):
        import zlib

        for data in (b'bad', zlib.compress(b'a' * (practice_points.BLOCK_LIMIT + 50))):
            self.part.points.blocks[0] = data
            self.assertIsNone(select(self.track, 0))
            self.assertEqual(select(self.track, 160).raw, b'32')

    def test_select_uses_local_frames_and_returns_the_full_run_clock_after_a_split(self):
        second = segment(self.track, 5, [pose(4, duration=6), pose(5), pose(7)])
        for i, raw in enumerate((b'entry', b'next', b'last')):
            second.points.append(i, raw)
        run = run_for(self.track)
        self.assertTrue(ghost_files.save_slot(self.slot, {}, self.track, run, self.resources))
        loaded = ghost_files.restore_slot(self.slot, {}, run, self.resources)
        for track in (self.track, loaded):
            self.assertEqual(select(track, 349).number, 4)
            for tick, raw, start in ((350, b'entry', 350), (355, b'entry', 350),
                                     (356, b'next', 356), (366, b'last', 361)):
                point = select(track, tick)
                self.assertEqual((point.raw, point.number, point.tick), (raw, 5, start))
            last = CurrentRun.paused(track, run, 5).last_level()
            self.assertEqual(select(last, 7).raw, b'next')
            self.assertEqual(select(last, 7).tick, 6)

    def test_limit_keeps_earlier_playable_blocks_and_the_entire_visual_track(self):
        size = practice_points.HEADER.size + practice_points.BLOCK.size + len(self.part.points.blocks[0])
        with patch.object(practice_points, 'LIMIT', size):
            self.assertTrue(ghost_files.save_slot(self.slot, {}, self.track, self.run, self.resources))
            loaded = ghost_files.restore_slot(self.slot, {}, self.run, self.resources)
            self.assertEqual(loaded.ticks, self.track.ticks)
            self.assertEqual(select(loaded, 155).raw, b'31')
            self.assertIsNone(select(loaded, 160))


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
class TemplePointTests(unittest.TestCase):
    def test_guard_dropping_from_above_keeps_its_room_offset(self):
        from pop2.enemy_profiles import QuickDrawRandom
        from pop2.practice_state import restore_point
        from tests.test_temple_routes import LEVEL_13_HOSTILE
        from tools.audit_temple_routes import Harness, MACROS, play, release_all, settle

        h = Harness(13, draw=False, peaceful=False)
        self.addCleanup(h.close)
        h.number = 13
        scene = h.scene
        scene.combat.rng = QuickDrawRandom(1300601360)
        scene.combat.player.life = scene.combat.player.max_life = 12
        track = scene.recording = Track()
        self.assertTrue(settle(h, 300))
        for move in LEVEL_13_HOSTILE[:6]:
            play(h, MACROS[move])
            release_all(h)
            settle(h)
        # Entering room 16 from above gives the guard row -3, then -2.
        # The original room record still holds GetRowOffset(-3) in both.
        part = track.levels[13]
        rows = set()
        for end in part.ends:
            if part.pose_at(end - 1).room != 15:
                continue
            game, _ = restore_point(select(track, end - 1), scene.resources)
            for guard in game.combat.guards:
                if guard.guard_record and guard.guard_record.cell == -21:
                    rows.add(guard.row)
        self.assertTrue({-3, -2} <= rows, rows)


class PracticePointWindowTests(HallWindow, unittest.TestCase):
    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def fall(self, wait=0):
        scene = self.scene
        scene.advance_animation_now = lambda: None
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        self.tick(wait + 1)
        scene.horizontal_key(None, 1, True)
        self.tick(38)
        self.assertTrue(scene.death.prompt_visible)
        return scene

    def viewer(self, tick):
        self.key('r')
        scene = self.scene
        viewer = scene.game_menu.hall_page.speed.ghost.viewer
        viewer.seek(tick)
        scene.redraw_menu()
        return viewer

    def missed_jump(self):
        # The opening run of level four. Release Shift too early to catch
        # the ledge. Wait at the start so the clip also crosses a block
        # boundary and has a nonzero offset in the campaign's point store.
        scene = self.scene
        scene.advance_animation_now = lambda: None
        scene.load_level(4)
        self.tick(65)
        scene.horizontal_key(None, 1, True)
        self.tick(3)
        scene.horizontal_key(None, 1, False)
        self.tick(13)
        scene.horizontal_key(None, 1, True)
        self.tick(21)
        scene.set_key_state('shift', True)
        scene.set_key_state('up', True)
        self.tick(2)
        scene.set_key_state('shift', False)
        scene.set_key_state('up', False)
        scene.horizontal_key(None, 1, False)
        self.tick(60)
        self.assertTrue(scene.death.prompt_visible)
        return scene

    def test_watch_last_death_keeps_the_selected_room_but_lets_you_redo_the_missed_jump_at_the_end(self):
        scene = self.missed_jump()
        game, recording = scene.game, scene.recording
        before = game.campaign.to_record()
        viewer = self.viewer(0)
        part = viewer.track.levels[4]
        self.assertGreater(part.point_offset, 0)
        self.assertEqual([v.room + 1 for v in part.visits], [1, 2, 4, 6, 10, 23, 22])
        self.assertIn('practice_here', viewer.controls)
        # Shift-P remains exact. The click and ordinary P now rewind even
        # while the last fall is still traversing rooms.
        exact = part.visits[-2].tick
        viewer.seek(exact)
        scene.redraw_menu()
        self.assertLess(viewer.practice_target().tick, part.visits[1].tick)
        self.key('P', 1)
        self.assertTrue(scene.paused and scene.terrain_motion.falling)
        self.assertEqual((scene.practice.point.tick, scene.room_id + 1), (exact, 23))
        self.key('n', 0x20000)

        viewer = self.viewer(exact)
        self.click('practice_here')
        self.assertFalse(scene.paused or scene.terrain_motion.falling)
        retry = scene.practice.point.tick
        self.key('n', 0x20000)
        viewer = self.viewer(part.ends[part.impact - 1])
        self.assertEqual(viewer.practice_target().tick, retry)
        target = viewer.practice_target().tick
        self.assertLess(target, part.visits[1].tick)
        self.key('End')
        self.assertEqual(viewer.practice_target().tick, target)
        self.key('space')
        self.assertEqual(viewer.position, 0)
        self.assertTrue(viewer.playing)
        self.key('End')
        self.key('p')
        self.assertEqual(scene.practice.point.tick, target)
        self.assertFalse(scene.paused or scene.terrain_motion.falling)
        # Allow half a second to react before taking over the run.
        self.tick(6)
        scene.horizontal_key(None, 1, True)
        self.tick(6)
        scene.set_key_state('shift', True)
        scene.set_key_state('up', True)
        self.tick(3)
        scene.set_key_state('up', False)
        self.tick(16)
        self.assertTrue(scene.ledge_hanging and scene.combat.player.alive)
        self.key('n', 0x20000)
        self.assertIs(scene.game, game)
        self.assertIs(scene.recording, recording)
        self.assertEqual(game.campaign.to_record(), before)
        self.assertTrue(scene.retry_replay_visible)

    def test_takeover_advances_after_one_normal_interval_without_replaying_held_keys(self):
        scene = self.fall(wait=70)  # Keep the five-second seek before the fatal fall.
        viewer = self.viewer(0)
        scene.deliver_key('Right', True)
        if not viewer.playing:
            self.key('space')
        self.assertTrue(viewer.playing)
        selected = viewer.tick
        # Exercise the real deadline calculation without running Tk's event loop.
        schedule = type(scene).schedule_next_animation.__get__(scene)
        with patch.object(scene, 'schedule_next_animation', schedule), \
                patch('pop2.scene_prototype.time.perf_counter', return_value=self.now):
            self.key('p')
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertEqual(scene.practice.point.tick, selected)
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        self.assertAlmostEqual(scene.next_animation_at - self.now, scene.current_animation_interval_ms() / 1000)
        scene.root.after_cancel(scene.animation_after_id)
        scene.animation_after_id = None
        scene.deliver_key('Right', True)  # auto-repeat from seeking
        self.assertFalse(scene.held_directions)
        self.tick()
        self.assertGreater(scene.game.campaign.total.ticks, 0)
        scene.deliver_key('Right', False)
        scene.deliver_key('Right', True)
        self.assertTrue(scene.held_directions)
        scene.deliver_key('Right', False)

    def test_a_second_death_when_even_the_first_frame_was_in_the_air_offers_level_setup(self):
        scene = self.fall()
        campaign = scene.game
        self.viewer(50)
        self.key('P', 1)
        self.assertTrue(scene.terrain_motion.falling)
        self.key('space')
        self.tick(38)
        self.assertTrue(scene.death.prompt_visible)
        training = scene.game
        viewer = self.viewer(5)
        self.assertTrue(viewer.practice_target().level_start)
        self.key('p')
        page = scene.game_menu.hall_page.speed
        self.assertEqual((page.view, page.options.level), ('practice', 4))
        self.assertIs(scene.game, training)
        self.click('back')
        self.assertEqual(page.view, 'watch')
        self.assertIs(page.ghost.viewer, viewer)
        self.assertEqual(viewer.position, 5)
        self.assertFalse(viewer.playing)
        self.click('practice_here')
        self.click('start')
        self.assertIsNone(scene.game_menu)
        self.assertIsNone(scene.practice.point)
        self.assertEqual(scene.game.level.number, 4)
        self.assertIsNot(scene.game, training)
        self.key('n', 0x20000)
        self.assertTrue(scene.death.prompt_visible)
        self.assertIs(scene.game, campaign)

    def test_last_death_tools_and_shortcut_agree_and_an_old_clip_offers_no_button(self):
        scene = self.fall()
        viewer = self.viewer(scene.recording.ticks)
        tick = viewer.practice_target().tick
        self.key('h')
        self.click('tools')
        self.assertEqual(viewer.panel.point.tick, tick)
        self.assertIn('Before the fall', self.labels())
        self.click('practice_here')
        self.assertEqual(scene.practice.point.tick, tick)
        self.key('n', 0x20000)
        scene.recording.levels[4].points = practice_points.Points()
        viewer = self.viewer(0)
        self.assertNotIn('practice_here', viewer.controls)
        self.key('End')
        self.assertNotIn('practice_here', viewer.controls)
        self.key('p')
        self.assertIsNone(scene.practice)
        self.assertIn('No practice data', viewer.notice)
        self.key('Escape')
        self.assertTrue(scene.retry_replay_visible)

    def test_death_prompts_follow_playback_and_leave_room_for_both_meters(self):
        from pop2.speedrun_hud import practice_prompt, timer_text

        scene = self.fall()
        viewer = self.viewer(0)

        def prompts():
            with patch('pop2.ghost_viewer.timer_text', wraps=timer_text) as text:
                scene.redraw_menu()
            return {call.args[1] for call in text.call_args_list}

        start = prompts()
        self.assertIn('P to practice', start)
        self.assertNotIn('Space to replay', start)
        viewer.seek(50)
        left, top, right, bottom = viewer.controls['practice_here']
        with patch.object(scene, 'dev_pointer', return_value=((left + right) // 2, (top + bottom) // 2)):
            scene.dev_hover(None)
        self.assertTrue({'P before fall', 'Shift-P exact'} <= prompts())
        self.key('End')
        self.assertTrue({'P before fall', 'Space to replay'} <= prompts())
        self.assertNotIn('Shift-P exact', prompts())
        with patch('pop2.speedrun_hud.timer_text', wraps=timer_text) as text:
            self.click('practice_here')
        prompt = 'Space to play   /   Alt-N to return'
        self.assertFalse(scene.paused)
        self.assertNotIn(prompt, [call.args[1] for call in text.call_args_list])
        with patch('pop2.speedrun_hud.timer_text', wraps=timer_text) as text:
            scene.set_paused(True)
        self.assertIn(prompt, [call.args[1] for call in text.call_args_list])
        self.assertEqual(scene.practice.point.tick, viewer.practice_target().tick)
        for capacity, halves in ((3, 0), (12, 0), (3, 23), (12, 24)):
            label, x = practice_prompt(512, scene.ui_font, 'Space', scene.hud_text_color, (1, capacity, halves))
            self.assertGreaterEqual(x, 8 + 12 * capacity)
            self.assertLessEqual(x + label.width, 504 - 12 * ((halves + 1) // 2))
        self.key('n', 0x20000)

    def test_p_rewinds_in_the_middle_of_the_fall_but_tools_can_still_start_the_exact_picture(self):
        scene = self.fall()
        viewer = self.viewer(50)
        self.key('p')
        self.assertFalse(scene.paused)
        self.assertEqual(scene.practice.point.tick, 0)
        self.assertFalse(scene.terrain_motion.falling)
        self.key('n', 0x20000)
        viewer = self.viewer(50)
        self.key('h')
        self.click('tools')
        self.assertEqual(viewer.panel.point.tick, 0)
        self.assertTrue(any('Shift-P exact' in label for label in self.labels()))
        self.key('P', 1)
        self.assertTrue(scene.paused and scene.terrain_motion.falling)
        self.assertEqual(scene.practice.point.tick, 50)
        self.key('n', 0x20000)

    def test_death_excerpt_and_its_private_export_match_every_playfield_including_impact(self):
        from zlib import crc32

        from pop2.clip_video import Clip
        from pop2.ghost_pictures import ReplayPictures
        from pop2.render_opening import ROOM_HEIGHT, ROOM_ORIGIN_X, ROOM_WIDTH
        from pop2.video_jobs import freeze, thaw

        scene = self.scene
        scene.cave_ambience_enabled = True
        timed, impact = [], []
        record = Track.record

        def watch(track, game, duration, *, continuation=False):
            if game is scene and game.game.level.number == 4:
                # The displayed picture belongs to the previous completed
                # update. Compare before the HUD, menus or controller hints.
                field = game.screenshot_viewport.crop((ROOM_ORIGIN_X, 0, ROOM_ORIGIN_X + ROOM_WIDTH, ROOM_HEIGHT))
                (impact if continuation else timed).append(crc32(field.tobytes()))
            record(track, game, duration, continuation=continuation)

        with patch.object(Track, 'record', watch):
            self.missed_jump()
        viewer = self.viewer(0)
        part = viewer.track.levels[4]
        self.assertGreater(part.point_offset, 0)
        self.assertTrue(impact)
        wanted = timed[part.point_offset:] + impact
        self.assertEqual(len(wanted), len(part.ends))
        raw, history = freeze(Clip(viewer.track, scene.resources, 0, part.ticks))
        self.assertTrue(history)
        with self.assertRaisesRegex(ValueError, 'Invalid replay history'):
            thaw(raw, (len(raw), *history[1:]), scene.resources, None)
        frozen = thaw(raw, history, scene.resources, None)
        # A forced-off video can still show the underlay of a room cut.
        quiet, lead = freeze(Clip(viewer.track, scene.resources, 0, part.ticks, ambience=False))
        self.assertEqual((quiet, lead), (raw, history))
        self.assertEqual(frozen.ticks, viewer.track.ticks)
        self.assertEqual(frozen.levels[4].stage.sounds, part.stage.sounds)
        for reader in (viewer, ReplayPictures(frozen, scene.resources)):
            for i, end in enumerate(part.ends):
                reader.position = end - 1
                self.assertEqual(crc32(reader.picture()[0].tobytes()), wanted[i], i)
        self.key('Escape')
        self.assertTrue(scene.retry_replay_visible)

    def test_death_reuses_cave_art_but_owns_its_drawings_and_ambience(self):
        from pop2.ghost_pictures import ReplayPictures
        from pop2.ghost_scenery import unpack_room

        self.scene.cave_ambience_enabled = True
        scene = self.missed_jump()
        live = scene.level_renderer
        frames, air = dict(live.cavern_frames), dict(live.ambience_air)
        viewer = self.viewer(0)
        part = viewer.track.levels[4]
        replay = viewer.projection.level_renderer
        self.assertIsNot(replay, live)
        self.assertIsNot(replay.ambience, live.ambience)
        cold = ReplayPictures(viewer.track, scene.resources)
        self.assertIn(unpack_room(part.scenery.at(0)), frames)
        for visit in part.visits:
            key = unpack_room(part.scenery.at(visit.tick))
            # Stepping on a plate evicts the original backdrop. Rebuild
            # that version instead of borrowing the room's final state.
            if key in frames:
                self.assertTrue(replay.cavern_frames.get(key) is frames[key], visit)
            self.assertTrue(replay.ambience_air.get(visit.room) is air[visit.room], visit)
            viewer.seek(visit.tick)
            cold.position = visit.tick
            self.assertTrue(viewer.picture()[0].tobytes() == cold.picture()[0].tobytes(), visit)
        # The approach is in the first room of the attempt. Its art is
        # already decoded and it cannot have a preceding room underneath.
        scene.redraw_menu()
        key = unpack_room(part.scenery.at(viewer.practice_target().tick))
        art = replay.cavern_frames[key]
        with patch('pop2.ghost_tools.ReplayPictures', side_effect=AssertionError('Unnecessary seek')):
            self.key('p')
        practice = scene.level_renderer
        self.assertIs(practice.rooms[scene.room_id], art)
        self.assertIsNot(practice.cavern_frames, replay.cavern_frames)
        self.assertIsNot(practice.ambience_air, replay.ambience_air)
        light = replay.ambience_air[scene.room_id]
        self.assertIs(practice.ambience_air[scene.room_id], light)
        self.tick()
        self.assertIs(practice.ambience.air, light)
        self.assertIsNot(practice.ambience, replay.ambience)
        self.assertIsNot(practice.ambience, live.ambience)
        replay.cavern_frames.clear()
        replay.ambience_air.clear()
        self.assertIs(practice.cavern_frames[key], art)
        self.key('n', 0x20000)
        self.assertIs(scene.level_renderer, live)
        self.assertEqual(live.cavern_frames, frames)
        self.assertEqual(live.ambience_air, air)
        self.assertTrue(scene.retry_replay_visible)

    def test_watch_last_death_from_current_run_cannot_start_the_following_attempt(self):
        scene = self.missed_jump()
        death = CurrentRun.paused(scene.recording, scene.game.campaign, 3).last_death()
        target = practice_points.death_targets(death)[death.count].tick
        expected = select(death, target)
        self.key('space')
        scene.finish_intro()
        self.tick(30)
        campaign = scene.game
        before = campaign.campaign.to_record()
        self.key('h', 0x20000)
        self.key('r')
        self.key('c')
        self.click('last_death')
        self.key('End')
        self.click('practice_here')
        self.assertFalse(scene.paused)
        self.assertEqual(scene.practice.point, expected)
        self.key('n', 0x20000)
        self.assertIs(scene.game, campaign)
        self.assertEqual(campaign.campaign.to_record(), before)
        self.assertFalse(scene.death.prompt_visible)

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Imported game sounds required')
    def test_practice_keeps_the_private_replay_mixer_through_the_level_four_plate_fall(self):
        from pop2.audio import AudioEngine
        from tests.test_audio import TimedPlayback
        from tests.test_rebirth import RebirthSceneTests

        scene = self.scene
        scene.advance_animation_now = lambda: None
        scene.audio = AudioEngine(playback=object())
        scene.audio.playback = TimedPlayback(scene.audio.cues)
        scene.load_level(4)
        scene.jump_to_room(1, row=2, x=279, facing=0)
        RebirthSceneTests.tick(self)
        scene.horizontal_key(None, -1, True)
        for _ in range(260):
            RebirthSceneTests.tick(self)
            if scene.death.prompt_visible:
                break
        self.assertTrue(scene.death.prompt_visible)
        part = scene.recording.levels[4]
        self.assertEqual([v.room + 1 for v in part.visits], [2, 4, 6, 10, 23, 22])
        # Use the actual mixer for the hand-off. A fake device cannot
        # detect channels that vanished when the replay closed.
        with patch.dict('os.environ', SDL_AUDIODRIVER='dummy'):
            engine = scene.audio = AudioEngine()
        self.addCleanup(engine.close)
        mixer = engine.playback.mixer
        base = mixer.get_num_channels()
        viewer = self.viewer(part.visits[-1].tick)
        self.addCleanup(viewer.close)
        self.addCleanup(lambda: scene.leave_practice() if scene.practice else None)
        self.assertIsNotNone(viewer.sound)
        self.assertGreater(mixer.get_num_channels(), base)
        with patch.object(viewer.sound, 'stop', side_effect=RuntimeError('Unavailable')):
            self.key('P', 1)
        self.assertIsNone(scene.practice)
        self.assertIsNotNone(viewer.sound)
        self.assertIn('unavailable', viewer.notice)
        bank = viewer.sound.engine
        with patch.object(engine, 'practice_audio', side_effect=AssertionError('Rebuilt replay mixer')):
            self.key('P', 1)
        self.assertIsNone(viewer.sound)
        self.assertIs(scene.audio, bank)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.audio.playback.channel_base, base)
        self.assertGreater(mixer.get_num_channels(), scene.audio.playback.effect_channel)
        self.key('space')
        self.tick(8)
        self.assertEqual(scene.room_id, 21)
        self.assertFalse(scene.paused or scene.combat.player.alive)
        self.key('n', 0x20000)
        self.assertIs(scene.audio, engine)
        self.assertEqual(mixer.get_num_channels(), base)

        viewer = self.viewer(0)
        self.addCleanup(viewer.close)
        if viewer.playing:
            self.key('space')
        bank = viewer.sound.engine
        self.assertTrue(bank.paused)
        self.key('p')
        self.assertIs(scene.audio, bank)
        self.assertFalse(scene.paused or bank.paused)
        self.assertIsNone(viewer.sound)
        self.tick(2)
        self.key('n', 0x20000)
        self.assertIs(scene.audio, engine)
        self.assertEqual(mixer.get_num_channels(), base)
        self.assertTrue(scene.retry_replay_visible)

    def test_star_shortcuts_follow_the_highlighted_thumbnail_and_restore_focus(self):
        scene = self.fall(120)
        viewer = self.viewer(55)
        viewer.bookmark()
        viewer.seek(380)
        scene.redraw_menu()
        self.key('h')
        page = scene.game_menu.hall_page.speed
        stars = viewer.panel
        index = next(i for i, m in enumerate(stars.visible) if m.kind == 'bookmark')
        stars.focus(page, index)
        self.assertEqual(viewer.preview.target.tick, 55)
        self.key('e')
        self.assertEqual(viewer.panel.start, 0)
        self.assertEqual(viewer.panel.stop, min(viewer.total, 540))
        self.key('Escape')
        self.assertIs(viewer.panel, stars)
        self.assertEqual((page.focus, viewer.tick, viewer.preview.target.tick), (index, 380, 55))
        self.key('p')
        self.assertFalse(scene.paused)
        self.assertEqual(scene.practice.point.tick, 55)
        scene.set_paused(True)
        self.pad('a')
        self.assertFalse(scene.paused)

    def test_selected_falling_picture_and_following_frames_retry_and_exact_campaign_return(self):
        scene = self.fall()
        game, recording = scene.game, scene.recording
        before = game.campaign.to_record()
        viewer = self.viewer(50)
        image = viewer.result[0]
        self.key('P', 1)
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.paused)
        self.assertEqual(scene.practice.point.tick, 50)
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        self.assertFalse(scene.can_save_game())
        self.assertIsNone(scene.ghost.track_for(scene))
        frame = scene.native_viewport.crop((1, 0, 511, 365))
        self.assertIsNone(ImageChops.difference(frame.convert('RGB'), image.convert('RGB')).getbbox())
        self.key('space')
        scene.horizontal_key(None, 1, True)
        self.tick(38)
        self.assertTrue(scene.death.prompt_visible)
        for tick in range(0, 35, 5):
            expected = recording.levels[4].pose_at(50 + tick)
            actual = scene.recording.levels[4].pose_at(tick)
            self.assertEqual(expected._replace(check=0), actual._replace(check=0))
        first = scene.game
        self.key('space')
        self.assertFalse(scene.paused)
        self.assertIsNot(first, scene.game)
        self.assertEqual(scene.practice.number, 2)
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        self.assertEqual(scene.action, recording.levels[4].pose_at(50).action)
        self.key('n', 0x20000)
        self.assertIs(scene.game, game)
        self.assertIs(scene.recording, recording)
        self.assertEqual(scene.game.campaign.to_record(), before)
        self.assertTrue(scene.death.prompt_visible)
        self.assertFalse(scene.paused or scene.practice)

    def test_menu_short_clip_rebases_and_partial_finish_never_sets_a_best(self):
        scene = self.fall(120)
        viewer = self.viewer(15)
        self.assertGreater(viewer.track.levels[4].point_offset, 0)
        self.key('h')
        self.click('tools')
        self.assertIn('Practice from here', self.labels())
        self.assertIn('Play now. Alt-N to return.', self.labels())
        self.pad('b')
        self.assertEqual(scene.game_menu.hall_page.speed.focus, 'tools')
        self.click('tools')
        self.pad('a')
        self.assertFalse(scene.paused)
        self.tick(2)
        self.assertGreater(scene.game.campaign.total.ticks, 0)
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.advance_animation()
        self.assertFalse(scene.practice_log.attempts or scene.practice_log.best or scene.practice_log.personal)
        self.assertFalse(scene.practice_log.records.path.exists())
        self.assertFalse(self.history.exists())
        self.assertIn('Partial practice leaves bests unchanged.', self.labels())
        self.click('retry')
        self.assertEqual(scene.practice.point.tick, 15)
        self.assertTrue(scene.paused)

    def test_saved_impact_is_watchable_after_rename_and_deletion_cleans_up(self):
        scene = self.fall()
        current = CurrentRun.paused(scene.recording, scene.game.campaign, 3)
        info, created = unfinished.save(current, scene.resources, self.path)
        self.assertTrue(created)
        path = companion(unfinished.path_for(info.key, self.path))
        self.assertTrue(path.exists())
        updated = unfinished.change_note(info, self.path, favorite=True)
        track = unfinished.read(updated, scene.resources, self.path)
        self.assertIsNotNone(track.point_source)
        point = select(track, track.ticks)
        self.assertEqual(point.tick, scene.recording.ticks - 5)
        self.assertEqual(point.room, 16)
        self.assertIsNone(track.point_source)
        self.assertTrue(unfinished.remove(updated, self.path))
        self.assertFalse(path.exists())

    def test_cave_cut_keeps_the_previous_rooms_scenery_on_pause_and_retry(self):
        from pop2.ghost_tools import playable_picture
        from pop2.ghost_viewer import RouteViewer

        scene = self.scene
        scene.load_level(4)
        track = scene.recording = Track()
        for room in (25, 26):
            scene.jump_to_room(room, row=2, x=130, facing=1)
            scene.render()
            track.record(scene, 5)
        viewer = RouteViewer(track, scene.resources)
        self.addCleanup(viewer.close)
        viewer.seek(5)
        expected = viewer.picture()[0].convert('RGB')
        shown = playable_picture(viewer, 5)
        self.assertIsNotNone(shown.underlay)
        # A highlighted picture can be ahead of the paused viewer.
        viewer.seek(0)
        viewer.picture()
        point = playable_picture(viewer, 5)
        self.assertEqual(viewer.tick, 0)
        self.assertEqual(point.underlay.tobytes(), shown.underlay.tobytes())
        scene.open_hall_of_fame()
        scene.start_practice(point=point)
        self.assertTrue(scene.paused)
        for retry in (False, True):
            if retry:
                scene.restart_level()
            frame = scene.native_viewport.crop((1, 0, 511, 365)).convert('RGB')
            self.assertIsNone(ImageChops.difference(frame, expected).getbbox())

    def test_first_scythe_trigger_restarts_before_either_half_moves_or_sounds(self):
        from pop2.practice_points import Point
        from pop2.practice_state import capture_point, restore_point
        from pop2.save_game import SaveGameError
        from pop2.scythes import START_SOUND

        scene = self.scene
        scene.load_level(6)
        scene.jump_to_room(18, row=2, x=346, facing=1)
        trap = scene.game.caverns.scythes
        state = scene.sequence_state
        self.assertTrue(trap.trigger(scene.level_map, scene.terrain_motion, state,
                                     scene.frames[state.action], supporting_column=6))
        self.assertEqual(trap.active, {(18, 26)})
        self.assertFalse(trap.foreground)
        point = Point(capture_point(scene), 6, 0, 18, scene.combat.world_frame)
        game, _ = restore_point(point, scene.resources)
        copy = game.caverns.scythes
        self.assertEqual(copy, trap)
        self.assertEqual(copy.advance(game.level_map), (START_SOUND,))
        self.assertEqual(copy.foreground, {(18, 26): 1, (18, 25): 1})
        self.assertFalse(trap.foreground)
        # A left half is not a valid new activation.
        trap.active = {(18, 25)}
        with self.assertRaises(SaveGameError):
            restore_point(replace(point, raw=capture_point(scene)), scene.resources)

    def test_unused_room_life_word_does_not_replace_a_guards_real_life(self):
        from pop2.practice_points import Point
        from pop2.practice_state import capture_point, restore_point
        from pop2.save_game import SaveGameError

        scene = self.scene
        for level, room, life, unused in ((11, 25, 5, 90), (14, 16, 105, 117)):
            with self.subTest(level=level):
                scene.load_level(level)
                scene.jump_to_room(room, row=1, x=67, facing=1)
                point = Point(capture_point(scene), level, 0, room, scene.combat.world_frame)
                game, _ = restore_point(point, scene.resources)
                guard = game.combat.guards[0]
                self.assertEqual((guard.life, guard.max_life), (life, life))
                self.assertEqual((guard.guard_record.cursor, guard.guard_record.life), (0, unused))
                # With a live cursor the same value would become real life.
                scene.combat.guards[0].guard_record.cursor = 1
                with self.assertRaises(SaveGameError):
                    restore_point(replace(point, raw=capture_point(scene)), scene.resources)

    def test_playable_shadow_retains_the_detached_body_and_fireball(self):
        from dataclasses import replace
        from pop2.final_magic import Body, FinalMagic, Fireball
        from pop2.practice_state import restore_point

        scene = self.scene
        scene.load_level(14)
        scene.jump_to_room(7, row=2, x=223, facing=0)
        scene.recording = Track()
        body = Body(replace(scene.sequence_state), replace(scene.terrain_motion))
        magic = FinalMagic(shadow=True, palette=2001, body=body, fireball=Fireball(7, 380, 50, 0, 27))
        scene.game.caverns.final_magic = magic
        scene.combat.player.life = scene.combat.player.max_life = 4
        scene.sequence_state.actor_type = 1
        scene.render()
        scene.combat.player.life = 2
        scene.recording.record(scene, 5)
        game, _ = restore_point(select(scene.recording, 0), scene.resources)
        self.assertEqual(game.combat.player.life, 4)
        self.assertEqual(game.runtime.state.actor_type, 1)
        self.assertEqual(game.caverns.final_magic, magic)
        self.assertIsNot(game.caverns.final_magic.body, body)

    def test_failed_restore_and_old_watch_only_recordings_keep_the_original_viewer(self):
        scene = self.fall()
        game = scene.game
        viewer = self.viewer(20)
        bad = replace(select(viewer.track, 20), raw=b'{}')
        with patch('pop2.practice_points.select', return_value=bad):
            self.key('p')
        self.assertIs(scene.game, game)
        self.assertIsNone(scene.practice)
        self.assertIn('unavailable', viewer.notice)
        viewer.track.levels[4].points = practice_points.Points()
        self.key('p')
        self.assertIn('No practice data', viewer.notice)
        self.key('h')
        self.click('tools')
        self.assertNotIn('practice_here', viewer.controls)
        self.assertIn('export_clip', viewer.controls)
        self.key('Escape')
        self.key('Escape')
        self.key('Escape')
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.death.prompt_visible)
