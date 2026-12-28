"""Replay, save and race in a real hidden scene with isolated player data."""

import random
from types import SimpleNamespace
import unittest
from unittest.mock import patch
from zlib import crc32

from pop2 import ghost_files
from pop2.campaign_timer import CampaignTimer, LevelStats
from pop2.ghost_pose import DIED, LOADED, RETRY
from pop2.ghost_race import Ghost
from pop2.ghost_track import FRAME, Track
from pop2.ghost_viewer import RouteViewer
from pop2.hall_history import read_history
from pop2.hall_of_fame import ReplayRow, record_finish
from pop2.level_transition import LevelExit
from pop2.paths import ASSET_DIR
from pop2.preferences import load_preferences
from pop2.render_opening import ROOM_HEIGHT, ROOM_ORIGIN_X, ROOM_WIDTH
from pop2.save_game import read_document, write_save
from pop2.speedrun import Speedrun
from tests.test_ghost_track import pose
from tests.test_hall_integration import HallWindow
from tests.test_hall_history import finish


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
class GhostInputTests(unittest.TestCase):
    def test_rooftop_air_retains_cast_at_window_and_dock_after_a_seek(self):
        from pop2.game_session import GameResources
        from pop2.ghost_projection import Projection
        from pop2.ghost_stage import AMBIENCE
        from tools.check_ghost_inputs import example

        # Older recordings can have the effects switch but no rooftop contacts.
        part = example().levels[1]
        projection = Projection(GameResources.load(), part)
        renderer = projection.level_renderer

        def picture(index):
            tick = part.ends[index] - 1
            groups = part.stage.at(index)
            player = groups['player'][0]
            groups['player'] = [(*player[:-1], player[-1] | AMBIENCE)]
            return projection.picture(index, part.pose_at(tick), groups, part.scenery.at(tick))

        first = picture(0)
        self.assertTrue(renderer.rooftop_world.burst)
        self.assertIsNotNone(renderer.rooftop_world.takeoff)
        self.assertTrue(projection.combat.guards)
        picture(1)
        self.assertEqual(renderer.rooftop_world.tick, len(part.opening) + 1)
        for i in range(len(part.ends) - 8, len(part.ends)):
            picture(i)
        self.assertTrue(projection.combat.guards)
        self.assertGreaterEqual(max(renderer.drawn_ambience.watch_ticks.values()), 5)
        self.assertEqual(first.tobytes(), picture(0).tobytes())

    def test_replay_opening_inputs_and_report_divergence_at_the_first_bad_check(self):
        from pop2.game_session import GameResources
        from tools.check_ghost_inputs import check, example

        resources = GameResources.load()
        tape = example()
        data = ghost_files.encode(tape, bytes(32), resources)
        replay = ghost_files.decode(data, bytes(32), resources)
        part = replay.levels[1]
        self.assertEqual((len(part.ends), part.ticks, part.entrance.seed), (799, 4227, 1))
        self.assertTrue(part.opening)
        self.assertIsNone(check(replay))
        tick = part.ends[59]
        sample = part.pose_at(tick)
        self.assertTrue(sample.check)
        FRAME.pack_into(part.data, 60 * FRAME.size, *sample._replace(check=sample.check ^ 1))
        self.assertEqual(check(replay), tick)
        FRAME.pack_into(part.data, 60 * FRAME.size, *sample._replace(flags=sample.flags | RETRY))
        with self.assertRaisesRegex(ValueError, 'Retries'):
            check(replay)
        replay.build ^= 1
        with self.assertRaisesRegex(ValueError, 'build'):
            check(replay)


class WatchRoomTests(HallWindow, unittest.TestCase):
    def setUp(self):
        super().setUp()
        self.scene.with_intro = False
        self.scene.cave_ambience_enabled = self.scene.peaceful = False

    def frame(self):
        return self.scene.screenshot_viewport.crop(
            (ROOM_ORIGIN_X, 0, ROOM_ORIGIN_X + ROOM_WIDTH, ROOM_HEIGHT)).tobytes()

    def reopen(self):
        scene = self.scene
        data = ghost_files.encode(scene.recording, bytes(32), scene.resources)
        replay = ghost_files.decode(data, bytes(32), scene.resources)
        self.assertIsNone(scene.recording.first_difference(replay))
        return RouteViewer(replay, scene.resources)

    def test_seek_to_live_guards_torch_and_port_lava_without_advancing_the_game(self):
        scene = self.scene
        scene.load_level(3)
        scene.recording = track = Track()
        expected = {}
        for room in (5, 9, 12):
            scene.jump_to_room(room, row=2, x=211, facing=0)
            for _ in range(3):
                scene.render()
                expected[track.ticks] = self.frame()
                track.record(scene, 5)
                for _ in range(6):
                    scene.game.caverns.lava.advance()
        viewer = self.reopen()
        stage = viewer.track.levels[3].stage
        self.assertEqual(len(stage.samples), 9)
        self.assertEqual(len(stage.at(0)['guard']), 2)
        self.assertTrue(stage.at(6)['torch'])
        self.assertNotEqual(stage.at(3).get('bubble'), stage.at(5).get('bubble'))
        before = (random.getstate(), scene.room_id, scene.combat.world_frame, self.frame())
        with patch.object(scene.combat, 'visible_guards', side_effect=AssertionError('live combat')):
            for tick in (40, 0, 20, 10, 25, 30, 5, 15, 35):
                viewer.seek(tick)
                self.assertEqual(viewer.picture()[0].tobytes(), expected[tick], f'tick {tick}')
                self.assertTrue(viewer.projection.game.caverns.lava.enhanced)
        self.assertEqual(before, (random.getstate(), scene.room_id, scene.combat.world_frame, self.frame()))
        # A pre-upgrade prefix has no actors but decorative lava still uses the port's bank.
        with patch.object(stage, 'at', return_value=None), patch('pop2.caverns.draw_cavern_lava') as lava:
            viewer.seek(15)
            viewer.picture()
            self.assertTrue(lava.call_args.args[2].lava.enhanced)

    def test_preview_reads_the_recorded_guard_room_independently_of_playback(self):
        from PIL import Image
        from pop2.ghost_preview import SIZE

        scene = self.scene
        scene.load_level(3)
        scene.recording = Track()
        for room in (12, 5):
            scene.jump_to_room(room, row=2, x=211, facing=0)
            scene.render()
            scene.recording.record(scene, 5)
        expected = Image.frombytes('RGBA', (ROOM_WIDTH, ROOM_HEIGHT), self.frame())
        viewer = self.reopen()
        self.addCleanup(viewer.close)
        picture = viewer.picture()
        before = (random.getstate(), scene.combat.world_frame, self.frame())
        self.assertEqual(picture[2], 12)
        viewer.hover(510)
        preview = viewer.preview
        preview.job.result(timeout=10)
        preview.poll()
        self.assertEqual((preview.shown.room, preview.shown.tick), (5, viewer.total))
        self.assertIsNot(preview.reader.projection, viewer.projection)
        thumbnail = preview.cache[preview.shown.sample]
        self.assertEqual(thumbnail.frame.tobytes(), expected.tobytes())
        self.assertEqual(thumbnail.small.tobytes(), expected.resize(SIZE, Image.Resampling.LANCZOS).tobytes())
        self.assertIs(viewer.picture(), picture)
        self.assertEqual(before, (random.getstate(), scene.combat.world_frame, self.frame()))

    def test_change_rival_poses_without_repainting_the_primary_room(self):
        from PIL import ImageChops
        from pop2.ghost_comparison import Comparison

        scene = self.scene
        scene.load_level(3)

        def capture(xs, duration):
            scene.recording = Track()
            for x in xs:
                scene.jump_to_room(5, row=2, x=x, facing=0)
                scene.render()
                scene.recording.record(scene, duration)
            return self.reopen().track

        a = capture([211, 211], 6)
        b = capture([211, 355, 410], 5)
        before = (random.getstate(), scene.room_id, scene.combat.world_frame, self.frame())
        v = RouteViewer(a, scene.resources, comparison=Comparison(a, b, style='ice'))
        self.addCleanup(v.close)
        with patch.object(v, 'primary', wraps=v.primary) as paint:
            original = v.picture()[0]
            self.assertTrue(v.projection.combat.guards)
            self.assertEqual(original.tobytes(), v.frame.tobytes())
            v.step(1)
            shown = v.picture()[0]
            self.assertEqual(paint.call_count, 1)
            self.assertEqual(v.position, 5)
            changed = ImageChops.difference(original, shown).convert('RGB')
            self.assertIsNotNone(changed.getbbox())
            for *_, actor in v.masks[-1]:
                self.assertIsNone(ImageChops.multiply(changed.convert('L'), actor.getchannel('A')).getbbox())
            self.assertEqual(original.tobytes(), v.frame.tobytes())
        v.hover(213)
        self.assertEqual(v.preview.target.tick, 5)
        v.preview.job.result(timeout=10)
        v.preview.poll()
        thumb = v.preview.cache[v.preview.shown.sample]
        self.assertEqual(thumb.frame.tobytes(), shown.tobytes())
        v.activate('swap')
        self.assertEqual(v.position, 5)
        self.assertNotEqual(v.picture()[0].tobytes(), shown.tobytes())
        v.activate('swap')
        self.assertEqual(v.picture()[0].tobytes(), shown.tobytes())
        self.assertEqual(before, (random.getstate(), scene.room_id, scene.combat.world_frame, self.frame()))

    def test_preview_and_seek_prime_matching_ruins_wind_and_desert_sand(self):
        from pop2.environments import environment_for

        scene = self.scene
        scene.cave_ambience_enabled = True
        scene.load_level(9)
        scene.recording = Track()
        expected = {}
        for room in (7, 14):
            scene.jump_to_room(room, row=2, x=211, facing=0)
            # A redraw alone no longer fabricates the first ambient tick.
            environment_for(scene).advance_ambience()
            scene.render()
            expected[room] = self.frame()
            scene.recording.record(scene, 5)
        viewer = self.reopen()
        self.addCleanup(viewer.close)
        for x, wind in ((1, 'ruins_wind'), (510, 'desert_wind')):
            viewer.hover(x)
            preview = viewer.preview
            preview.job.result(timeout=10)
            preview.poll()
            picture = preview.cache[preview.shown.sample]
            viewer.seek(viewer.seek_tick(x))
            frame = viewer.picture()[0]
            self.assertEqual(frame.tobytes(), picture.frame.tobytes())
            self.assertEqual(frame.tobytes(), expected[viewer.projection.room_id])
            for effect, stream in ((wind, 'rng'), ('ambience', 'bat_rng'), ('sky_bats', 'rng')):
                shown = getattr(getattr(viewer.projection.level_renderer, effect), stream)
                small = getattr(getattr(preview.reader.projection.level_renderer, effect), stream)
                self.assertIsNot(shown, small)
                self.assertEqual(shown.getstate(), small.getstate(), (wind, effect))

    def test_shadow_flame_uses_displayed_life_before_a_cast_spends_it(self):
        from pop2.final_magic import FinalMagic

        scene = self.scene
        scene.load_level(14)
        scene.jump_to_room(7, row=2, x=223, facing=0)
        scene.cave_ambience_enabled = True
        scene.recording = Track()
        scene.game.caverns.final_magic = FinalMagic(shadow=True, palette=2001)
        scene.combat.player.life = 4
        scene.sequence_state.actor_type = 1
        scene.render()
        shown = self.frame()
        scene.combat.player.life = 2
        scene.recording.record(scene, 5)
        scene.render()
        self.assertNotEqual(shown, self.frame())
        viewer = self.reopen()
        self.assertEqual(viewer.track.levels[14].pose_at(0).life, 2)
        # Four points drive the flame, but only three slots were visible.
        self.assertEqual(viewer.track.levels[14].stage.at(0)['meters'], [(3, 3, 0)])
        self.assertEqual(viewer.picture()[0].tobytes(), shown)
        self.assertIsNotNone(viewer.projection)

    def test_record_the_visible_meters_without_running_opponent_selection_twice(self):
        scene = self.scene
        scene.load_level(1)
        scene.jump_to_room(9, row=1, x=286, facing=0)
        scene.recording = track = Track()
        combat = scene.combat
        guard = combat.health_opponent()
        self.assertIsNotNone(guard)
        with patch.object(combat, 'health_opponent', wraps=combat.health_opponent) as choose:
            scene.render()
            guard.life = 0  # an input lands between display and billing
            track.record(scene, 5)
            choose.assert_called_once_with()
        head = SimpleNamespace(state=SimpleNamespace(actor_type=7), life=5)
        with patch.object(combat, 'health_opponent', return_value=head):
            scene.render()
            track.record(scene, 5)
            scene.peaceful = True
            scene.render()
            track.record(scene, 5)
        viewer = self.reopen()
        self.addCleanup(viewer.close)
        stage = viewer.track.levels[1].stage
        self.assertEqual(stage.at(0)['meters'], [(3, 3, 2)])
        self.assertEqual(stage.at(1)['meters'], [(3, 3, 5)])
        self.assertNotIn('meters', stage.at(2))
        self.assertNotIn('guard', stage.at(2))

    def test_replay_bottles_match_both_live_edges_including_blink_half_and_missing_history(self):
        scene = self.scene
        scene.load_level(1)
        scene.jump_to_room(9, row=1, x=286, facing=0)
        scene.recording = track = Track()
        left, right = (1, 366, 66, 384), (447, 366, 511, 384)
        expected = {}
        for i, (life, points) in enumerate(((5, 10), (1, 5), (1, 5), (0, 0))):
            scene.combat.player.life, scene.combat.player.max_life = life, 5
            scene.combat.world_frame = 10 + i
            head = SimpleNamespace(state=SimpleNamespace(actor_type=7), life=points)
            with patch.object(scene.combat, 'health_opponent', return_value=head):
                scene.render()
            expected[track.ticks] = [scene.screenshot_viewport.crop(box).tobytes() for box in (left, right)]
            track.record(scene, 5)
        self.assertNotEqual(expected[5][0], expected[10][0])
        v = self.reopen()
        self.addCleanup(v.close)
        v.markers = 'off'
        with patch.object(scene.combat, 'health_opponent', side_effect=AssertionError('live combat')):
            for tick in (15, 5, 0, 10, 5):
                v.seek(tick)
                image = v.draw(scene.ui_font, None)
                self.assertFalse(v.error)
                self.assertEqual([image.crop(box).tobytes() for box in (left, right)], expected[tick])
                # The floor at y=346 stays visible. The seek handle begins at y=359.
                self.assertEqual(image.crop((1, 320, 511, 359)).tobytes(),
                                 v.picture()[0].crop((0, 320, 510, 359)).tobytes())
            stage = v.track.levels[1].stage
            old = stage.at(0)
            del old['meters']
            for groups in (old, None):
                with patch.object(stage, 'at', return_value=groups):
                    v.seek(0 if groups else 10)
                    image = v.draw(scene.ui_font, None)
                    self.assertFalse(v.error)
                    self.assertEqual(image.crop(left).tobytes(), expected[v.tick][0])
                    self.assertIsNone(image.crop(right).convert('RGB').getbbox())

    def test_large_counts_fit_at_both_ends_and_follow_the_selected_camera(self):
        from pop2.ghost_comparison import Comparison
        from pop2.ghost_viewer import CONTROLS
        from pop2.speedrun_hud import timer_text

        scene = self.scene
        scene.load_level(1)
        scene.jump_to_room(9, row=1, x=286, facing=0)

        def capture(life, capacity, halves):
            scene.recording = Track()
            scene.combat.player.life, scene.combat.player.max_life = life, capacity
            head = SimpleNamespace(state=SimpleNamespace(actor_type=8), life=halves)
            with patch.object(scene.combat, 'health_opponent', return_value=head):
                scene.render()
            scene.recording.record(scene, 5)
            return self.reopen().track

        a = capture(12, 12, 24)
        b = capture(7, 12, 11)
        v = RouteViewer(a, scene.resources, comparison=Comparison(a, b))
        self.addCleanup(v.close)
        v.playing = False
        controls = None
        for player, enemy in (('12/12', '12'), ('7/12', '5.5'), ('12/12', '12')):
            with patch.object(scene.ui_font, 'text', wraps=scene.ui_font.text) as labels, \
                    patch('pop2.ghost_viewer.timer_text', wraps=timer_text) as times:
                image = v.draw(scene.ui_font, 'play')
            self.assertFalse(v.error)
            values = [call.args[0] for call in labels.call_args_list]
            self.assertIn(player, values)
            self.assertIn(enemy, values)
            self.assertIn('0:00.00/0:00.08', [call.args[1] for call in times.call_args_list])
            self.assertIsNone(image.crop((64, 366, 66, 384)).convert('RGB').getbbox())
            self.assertIsNone(image.crop((447, 366, 449, 384)).convert('RGB').getbbox())
            row = image.crop((CONTROLS['back'][0], 366, CONTROLS['highlights'][2] + 1, 384)).tobytes()
            if controls is None:
                controls = row
            self.assertEqual(row, controls)
            v.swap()

    def test_missing_optional_picture_and_full_stage_keep_the_race(self):
        scene = self.scene
        scene.jump_to_room(3, row=2, x=211, facing=0)
        scene.recording = track = Track()
        with patch('pop2.ghost_capture.capture', side_effect=KeyError('unavailable actor')):
            scene.render()
            track.record(scene, 5)
        scene.render()
        track.record(scene, 6)
        with patch('pop2.ghost_track.MAX_STAGE', track.stage_bytes):
            scene.render()
            track.record(scene, 5)
        self.assertFalse(track.stopped)
        self.assertTrue(track.stage_full)
        viewer = self.reopen()
        self.assertEqual(viewer.total, 16)
        self.assertEqual(list(viewer.track.levels[1].stage.samples), [1])
        self.assertEqual(viewer.picture()[1:], (1, 3))
        viewer.seek(5)
        with patch('pop2.ghost_projection.Projection.picture', side_effect=KeyError('unavailable art')):
            self.assertEqual(viewer.picture()[1:], (1, 3))
        self.assertIsNone(viewer.projection)

    def test_optional_air_reuses_contacts_without_reading_or_consuming_live_events(self):
        from pop2.cavern_ambience import Footing, tile_landing

        scene = self.scene
        scene.load_level(3)
        scene.jump_to_room(12, row=2, x=211, facing=0)
        scene.recording = Track()
        scene.cave_ambience_enabled = True
        foot = Footing(211, 207, 345, True, False, action=15)
        scene.level_renderer.advance_ambience(12, scene.level_map, foot, [tile_landing(24)], [(12, 'stamp', 2)])
        scene.game.caverns.loose.landed.append((12, 24))
        scene.render()
        scene.recording.record(scene, 5)
        viewer = self.reopen()
        before = random.getstate()
        viewer.picture()
        renderer = viewer.projection.level_renderer
        self.assertIsNot(renderer.ambience, scene.level_renderer.ambience)
        self.assertEqual(renderer.ambience_input, scene.level_renderer.ambience_input)
        self.assertEqual(scene.game.caverns.loose.landed, [(12, 24)])
        self.assertEqual(random.getstate(), before)
        # As recorded -> On already matches this scene. Avoid restarting
        # the particles or stepping the world again on this held pose.
        original = viewer.picture()
        viewer.cycle_ambience()
        self.assertIs(viewer.picture(), original)
        viewer.cycle_ambience()
        viewer.picture()
        self.assertFalse(viewer.projection.cave_ambience_enabled)
        viewer.cycle_ambience()
        viewer.picture()
        self.assertTrue(viewer.projection.cave_ambience_enabled)
        self.assertEqual(renderer.ambience_input, scene.level_renderer.ambience_input)
        self.assertEqual(scene.game.caverns.loose.landed, [(12, 24)])
        self.assertEqual(random.getstate(), before)

    def test_forced_beach_uses_the_pose_without_writing_contacts_into_the_recording(self):
        from pop2.environments import prince_footing

        scene = self.scene
        scene.load_level(2)
        scene.recording = Track()
        scene.render()
        expected = prince_footing(scene)
        scene.recording.record(scene, 5)
        viewer = self.reopen()
        self.addCleanup(viewer.close)
        viewer.playing = False
        original = viewer.picture()[0].tobytes()
        stage = viewer.track.levels[2].stage
        self.assertNotIn('footing', stage.at(0))
        before = bytes(stage.data)
        rng = random.getstate()
        viewer.cycle_ambience()
        forced = viewer.picture()[0].tobytes()
        self.assertIsNotNone(viewer.projection)
        self.assertTrue(viewer.projection.cave_ambience_enabled)
        self.assertNotEqual(forced, original)
        self.assertIsNotNone(expected)
        self.assertEqual(viewer.projection.level_renderer.ambience_input[1], expected)
        viewer.cycle_ambience()
        self.assertEqual(viewer.picture()[0].tobytes(), original)
        viewer.cycle_ambience()
        self.assertEqual(viewer.picture()[0].tobytes(), original)
        self.assertFalse(viewer.projection.cave_ambience_enabled)
        self.assertFalse(scene.cave_ambience_enabled)
        self.assertEqual(random.getstate(), rng)
        self.assertEqual(bytes(stage.data), before)


class GhostWindowTests(HallWindow, unittest.TestCase):
    def test_film_continues_the_recorded_song_and_keeps_standalone_chapter_timing(self):
        from unittest.mock import Mock

        from pop2.cutscene_covers import chapter_player
        from pop2.cutscenes import CHAPTER_BY_KEY
        from pop2.intro import IntroAssets

        for key, cue, offset in (('vision', 181, 55 / 60), ('carpet', 115, 175 / 60)):
            with self.subTest(key=key):
                chapter = CHAPTER_BY_KEY[key]
                assets = IntroAssets(program_name=chapter.program)
                audio = Mock()
                film = chapter_player(chapter, assets, audio, carry=(cue, offset))
                audio.play_intro.assert_called_once_with(cue, 0, offset=offset)
                self.assertEqual(film.carried_music[0][:2], (cue, -offset))
                gallery = chapter_player(chapter, assets)
                if key == 'vision':
                    self.assertFalse(gallery.carried_music)
                else:
                    self.assertEqual(gallery.carried_music[0][1], -gallery.sounds['115']['markers']['a'])

    def cross_scene(self, viewer, tick):
        """Drive the same scheduled callback as the window without a real-time wait."""
        scene = self.scene
        if viewer.pending:
            viewer.pending()
            viewer.pending = None
        viewer.playing = True
        viewer.seek(tick - 1)
        viewer.advance(0)
        with patch.object(scene.root, 'after') as schedule:
            scene.schedule_route_viewer(viewer)
            schedule.assert_called_once()
            _, refresh = schedule.call_args.args
        refresh()

    def test_story_skip_while_paused_returns_to_the_first_tick_and_ignores_space_repeat(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.click('rate')
        self.click('rate')
        start = viewer.track.levels[2].start
        backdrop = scene.screenshot_viewport
        original = scene.intro

        def state():
            return (original.time, original.position, scene.combat.world_frame, scene.game.story.minutes,
                    set(scene.cutscene_collection.seen), set(scene.cutscene_fresh), load_preferences(),
                    self.path.read_bytes(), self.history.read_bytes(), scene.game.campaign.to_record())

        before = state()
        self.cross_scene(viewer, start)
        film = scene.cutscene_replay
        self.assertEqual(film.chapter.key, 'voyage')
        self.assertFalse(viewer.playing)
        self.assertIsNotNone(scene.cutscene_after_id)
        film.player.advance(5)
        scene.render()
        self.assertEqual(scene.native_viewport.crop((1, 0, 511, 384)).convert('RGB').tobytes(),
                         film.player.frame().crop((0, 0, 510, 384)).convert('RGB').tobytes())
        self.key('Escape')
        self.assertTrue(film.paused)
        self.assertIsNone(scene.cutscene_after_id)
        self.assertIsNone(film.bar)
        self.key('Right')
        self.assertEqual(film.player.time, 5)
        self.assertIsNone(scene.pad_key('dpleft', 'replay'))
        self.key('a', 0x20000)
        self.assertTrue(film.player.ambience())
        with patch.object(scene, 'dev_pointer', return_value=(200, 200)):
            scene.dev_scroll(SimpleNamespace(delta=-120))
        self.assertEqual(viewer.position, start)
        event = SimpleNamespace(keysym='space', state=0, char=' ')
        scene.dev_key_press(event)
        scene.dev_key_press(event)
        scene.dev_key_release(event)
        self.assertIsNone(scene.cutscene_replay)
        self.assertIsNone(scene.cutscene_after_id)
        self.assertIs(scene.screenshot_viewport, backdrop)
        self.assertTrue(viewer.pending and viewer.playing and viewer.ambience)
        self.assertEqual((viewer.position, viewer.rate), (start, 4))
        self.assertEqual(viewer.picture()[1], 2)
        self.key('space')
        self.assertFalse(viewer.playing)
        self.assertIs(scene.intro, original)
        self.assertTrue(scene.paused and page.celebrating)
        self.assertEqual(state(), before)
        self.key('Escape')
        self.assertIsNone(viewer.pending)

    def test_holding_c_skips_a_paused_film_and_the_star_control_remembers_changes(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.click('rate')
        start = viewer.track.levels[2].start
        self.cross_scene(viewer, start)
        self.key('Escape')
        self.key('c', 4)
        self.assertTrue(scene.cutscene_replay.paused)
        self.assertTrue(viewer.cutscenes)
        event = SimpleNamespace(keysym='c', state=0, char='c')
        scene.dev_key_press(event)
        scene.dev_key_press(event)
        scene.dev_key_release(event)
        self.assertIsNone(scene.cutscene_replay)
        self.assertIsNone(scene.cutscene_after_id)
        self.assertTrue(viewer.pending and viewer.playing)
        self.assertEqual((viewer.position, viewer.rate), (start, 2))
        self.assertFalse(viewer.cutscenes)
        self.assertFalse(load_preferences().replay_cutscenes)
        self.key('Escape')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.assertFalse(viewer.cutscenes)
        self.key('space')
        self.key('h')
        self.click('cutscenes')
        self.assertTrue(viewer.cutscenes)
        self.secondary_click('cutscenes')
        self.assertFalse(viewer.cutscenes)
        self.key('Return', 1)
        self.assertTrue(viewer.cutscenes)
        self.key('c')
        self.assertFalse(viewer.cutscenes)
        self.assertEqual(viewer.markers, 'auto')
        self.key('h')
        scene.dev_key_press(event)
        scene.dev_key_press(event)
        scene.dev_key_release(event)
        self.assertTrue(viewer.cutscenes and load_preferences().replay_cutscenes)
        self.assertFalse(viewer.playing)
        self.assertEqual((viewer.position, viewer.rate), (0, 1))

    def test_cutscenes_finish_back_in_the_replay_and_the_epilogue_stays_at_the_end(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        original = scene.intro
        for at, expected in ((viewer.track.levels[4].start, 'discovery'), (viewer.total, 'happy')):
            self.cross_scene(viewer, at)
            self.assertEqual(scene.cutscene_replay.chapter.key, expected)
            scene.cancel_cutscene_tick()
            scene.cutscene_replay.player.advance(1200)
            self.assertTrue(scene.cutscene_replay.player.done)
            scene.advance_cutscene_replay()
            self.assertIsNone(scene.cutscene_replay)
            self.assertIs(scene.intro, original)
            self.assertEqual(page.speed.view, 'watch')
            self.assertEqual(viewer.position, at)
            self.assertEqual(viewer.playing, at != viewer.total)
            self.assertEqual(bool(viewer.pending), viewer.playing)
        self.key('space')
        self.assertEqual(viewer.position, 0)
        self.assertTrue(viewer.playing)
        self.key('Escape')
        self.assertTrue(page.celebrating)

    def test_controller_skip_returns_to_the_run_without_leaving_the_player(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        tick = viewer.track.levels[2].start
        self.cross_scene(viewer, tick)
        self.pad('a')
        self.assertTrue(scene.cutscene_replay.paused)
        self.pad('b')
        self.assertIsNone(scene.cutscene_replay)
        self.assertTrue(viewer.pending and viewer.playing)
        self.assertEqual((page.speed.view, viewer.position), ('watch', tick))
        self.pad('b')
        self.assertTrue(page.celebrating)
        self.assertIsNone(viewer.pending)

    def test_missing_or_damaged_film_never_strands_the_player_or_reopens_the_gallery(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        provider = scene.cutscene_preview_provider()
        provider.assets.clear()
        start = viewer.track.levels[2].start
        for fault in (patch('pop2.intro.IntroAssets', side_effect=OSError('Missing program')),
                      patch('pop2.intro.read_program', return_value=[])):
            with fault, self.assertLogs('pop2.cutscene_viewer', level='ERROR'):
                self.cross_scene(viewer, start)
            self.assertIsNone(scene.cutscene_replay)
            self.assertTrue(viewer.playing and viewer.pending)
            self.assertEqual((viewer.position, viewer.notice), (start, 'Cutscene unavailable'))
        self.cross_scene(viewer, start)
        film = scene.cutscene_replay
        with patch.object(film.player, 'advance', side_effect=ValueError('Broken scene')), \
                self.assertLogs('pop2.cutscene_viewer', level='ERROR'):
            scene.cancel_cutscene_tick()
            scene.advance_cutscene_replay()
        self.assertIsNone(scene.cutscene_replay)
        self.assertIsNone(scene.cutscene_after_id)
        self.assertTrue(viewer.playing and viewer.pending)
        self.assertEqual(viewer.position, start)
        self.assertEqual(page.speed.view, 'watch')
        self.cross_scene(viewer, start)
        self.assertIsNotNone(scene.cutscene_after_id)
        scene.close_game_menu()
        self.assertIsNone(scene.cutscene_replay)
        self.assertIsNone(scene.cutscene_after_id)
        self.assertFalse(viewer.pending or viewer.sound or viewer.preview.reader)

    def secondary_click(self, target, button=3):
        from pop2.hall_view import controls

        page = self.scene.game_menu.hall_page
        x0, y0, x1, y1 = dict(controls(page))[target]
        with patch.object(self.scene, 'dev_pointer', return_value=((x0 + x1) // 2, (y0 + y1) // 2)):
            self.scene.dev_click(SimpleNamespace(num=button))

    def run_and_win(self):
        scene = self.scene
        scene.recording = track = Track()
        scene.game.campaign = run = CampaignTimer()
        for n in range(1, 15):
            level = scene.resources.level(n).with_ruins_entry(1)
            part = track.start_level(n, 1, crc32(level.data))
            for i in range(30):
                part.append(pose(level.start_room, x=200 + i, target_x=200 + i))
                track.count += 1
            run.levels[n] = LevelStats(part.ticks)
        scene.game.story.minutes, scene.game.story.frames_remaining = 45, 193
        scene.new_game_plus()
        self.assertIs(scene.last_recording, track)
        self.assertIsNot(scene.recording, track)
        scene.open_hall_of_fame(45)
        self.key('e')
        return scene.game_menu.hall_page

    def share_victory(self):
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        path = self.path.parent / 'friend.p2r'
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)) as choose:
            self.click('export')
        self.assertTrue(path.is_file())
        self.assertTrue(choose.call_args.kwargs['initialfile'].endswith('.p2r'))
        self.assertTrue(page.celebrating and self.scene.paused)
        self.assertIn('Replay exported.', self.labels())
        self.click('browse')
        self.click('replays')
        with patch('tkinter.filedialog.askopenfilename', return_value=str(path)):
            self.click('import')
        self.assertFalse(page.library.failed)
        self.assertEqual(page.library.selected.to_record(), page.history[0].to_record())
        return page, path

    def test_shared_library_watch_compare_bookmark_and_return_without_writing_a_score(self):
        from pop2.ghost_bookmarks import Bookmarks
        from pop2.hall_view import row_name
        from pop2.replay_library import FavoriteRow

        page, path = self.share_victory()
        lib = page.library
        guest, own = lib.selected, page.history[0]
        before = self.history.read_bytes(), self.path.read_bytes(), path.read_bytes(), load_preferences()
        self.assertIn('Imported. Your scores are unchanged.', self.labels())
        self.click('rename')
        self.assertEqual(self.scene.input_context(), 'text')
        self.pad('a', 'a', 'dpright', 'a')
        self.assertTrue(page.keyboard)
        self.assertEqual(page.draft, 'AB')
        self.pad('start')
        self.assertEqual(lib.name(guest), 'AB')
        self.assertIn('Player    ' + own.name, self.labels())
        self.pad('b')
        self.click(FavoriteRow(0))
        self.click('favorites')
        self.click(ReplayRow(0))
        self.key('space')
        self.key('b')
        self.key('Escape')
        self.assertEqual((lib.view, lib.tab, page.focus), ('list', 'favorites', 0))
        self.assertTrue(Bookmarks(guest.ticks, guest).points)
        self.assertFalse(Bookmarks(own.ticks, own).points)
        self.click(0)
        self.click('levels')
        self.click('compare')
        self.click(0)
        self.assertEqual((page.speed.reviewing, page.speed.comparison.finish), (own, guest))
        with patch('pop2.hall_view.row_name', wraps=row_name) as names:
            self.scene.redraw_menu()
        self.assertEqual([call.args[1] for call in names.call_args_list], [own.name, 'AB'])
        self.click('both')
        self.key('space')
        self.key('x')
        self.assertTrue(page.speed.ghost.viewer.comparison.swapped)
        self.pad('b', 'b', 'b', 'b')
        self.assertEqual((lib.view, page.focus), ('detail', 'levels'))
        self.assertTrue(self.scene.paused)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), path.read_bytes(),
                                  load_preferences()))

    def test_imported_race_survives_restart_and_can_be_removed_without_a_substitute(self):
        from pop2.replay_files import imported

        scene = self.scene
        page, path = self.share_victory()
        guest = page.library.selected
        self.click('ghost')
        self.secondary_click('mode')
        self.assertEqual(scene.ghost.source, guest.key)
        self.assertEqual(scene.ghost.mode, 'level')
        self.assertEqual(load_preferences().speedrun_target, guest.key)
        scene.close_game_menu(resume=True)
        scene.load_level(5)
        self.key('g', 0x20000)
        self.assertFalse(scene.speedrun.enabled)
        prefs = load_preferences()
        scene.speedrun = clock = Speedrun.from_preferences(prefs)
        scene.ghost = ghost = Ghost.from_preferences(prefs, clock, scene.resources)
        self.assertIsNone(clock.target)
        self.key('g', 0x20000)
        self.assertEqual(clock.target.finish, guest)
        if ghost.loading:  # A short recording may be ready at the first poll.
            ghost.loading.thread.join(5)
            scene.cancel_ghost_poll()
            scene.follow_ghost(scene.audio_notice_text)
        self.assertEqual(ghost.source, guest.key)
        self.assertTrue(ghost.available(scene))
        scene.open_hall_of_fame()
        self.key('r')
        self.pad('dpright', 'a')
        self.click('remove')
        self.assertIn('Your timer will switch to Clock only.', self.labels())
        self.pad('b')
        self.assertEqual(imported(), [guest])
        self.click('remove')
        self.click('confirm')
        self.assertEqual(imported(), [])
        self.assertTrue(path.exists())
        self.assertTrue(clock.enabled)
        self.assertIsNone(clock.target)
        self.assertIsNone(ghost.reference)
        self.assertEqual(load_preferences().speedrun_target, 'clock')
        self.assertEqual(ghost_files.available(), {page.history[0].key})

    def test_imported_practice_uses_the_recorded_route_and_keeps_the_campaign_hidden(self):
        scene = self.scene
        page, _ = self.share_victory()
        self.click('ghost')
        self.secondary_click('practice_mode')
        self.assertEqual(scene.ghost.practice, 'run')
        self.assertFalse(scene.speedrun.enabled)
        self.assertEqual(scene.ghost.source, page.library.selected.key)
        self.click('train')
        self.click(7)
        self.assertEqual(page.speed.practice_times, [('Target', 150)])
        self.click('entry')
        self.assertEqual(page.speed.practice_times, [])
        self.click('entry')
        self.click('start')
        scene.advance_animation()
        self.assertTrue(scene.ghost.available(scene))
        self.key('g', 0x20000)
        self.assertIsNone(scene.ghost.track_for(scene))
        self.key('g', 0x20000)
        self.assertTrue(scene.ghost.available(scene))
        self.assertFalse(scene.speedrun.enabled)
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.advance_animation()
        self.assertEqual(scene.game_menu.hall_page.speed.result.target, 150)

    def test_cancelled_or_failed_file_picker_keeps_the_paused_game_and_focus(self):
        import tkinter as tk

        page, path = self.share_victory()
        before = self.history.read_bytes(), self.path.read_bytes(), path.read_bytes()
        with patch('tkinter.filedialog.asksaveasfilename', return_value=''):
            self.key('e')
        self.assertEqual((page.library.view, page.focus), ('detail', 'export'))
        self.click('back')
        with patch('tkinter.filedialog.askopenfilename', side_effect=tk.TclError):
            self.click('import')
        self.assertTrue(page.library.failed)
        self.assertFalse(self.scene.replay_dialog_active)
        self.assertTrue(self.scene.paused)
        with patch('tkinter.filedialog.askopenfilename', return_value=''):
            self.click('import')
        self.assertEqual((page.library.view, page.focus), ('list', 'import'))
        self.assertFalse(page.library.failed)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), path.read_bytes()))

    def test_play_marker_stays_centred_in_a_square_inside_the_larger_target(self):
        from PIL import Image, ImageChops
        from pop2.hall_view import replay_rect

        self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('browse')
        menu = self.scene.game_menu
        for tab in ('best', 'history'):
            self.click(tab)
            box = replay_rect(0, tab == 'history')
            x, y = box[:2]
            menu.hover(x - 1, y)
            self.scene.redraw_menu()
            idle = self.scene.native_viewport.crop(box).convert('RGB')
            self.assertEqual(menu.hit(x, y), ReplayRow(0))
            menu.hover(x, y)
            self.scene.redraw_menu()
            hovered = self.scene.native_viewport.crop(box).convert('RGB')
            plain = Image.new('RGB', idle.size, idle.getpixel((0, 0)))
            left, top, right, bottom = ImageChops.difference(hovered, plain).getbbox()
            self.assertEqual(right - left, bottom - top)
            self.assertLess(bottom - top, idle.height)
            inner = left + 1, top + 1, right - 1, bottom - 1
            for image in (idle, hovered):
                icon = image.crop(inner)
                background = Image.new('RGB', icon.size, icon.getpixel((0, 0)))
                x0, y0, x1, y1 = ImageChops.difference(icon, background).getbbox()
                self.assertEqual((x0 + x1, y0 + y1), icon.size)

    def test_reverse_ghost_choices_and_replay_buttons_without_activating_commands(self):
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        speed = page.speed
        self.secondary_click('replay')
        self.assertEqual(speed.view, '')
        self.click('ghost')
        for key, field, previous in (('style', 'style', 'gold'), ('opacity', 'opacity', 45),
                                     ('lead', 'lead', 0), ('mode', 'mode', 'level'),
                                     ('practice_mode', 'practice', 'run')):
            with self.subTest(key=key):
                initial = getattr(self.scene.ghost, field)
                self.secondary_click(key)
                self.assertEqual((speed.focus, getattr(self.scene.ghost, field)), (key, previous))
                self.key('Return', 1)
                self.assertNotEqual(getattr(self.scene.ghost, field), previous)
                self.key('Return')
                self.assertEqual(getattr(self.scene.ghost, field), previous)
                self.click(key)
                self.assertEqual(getattr(self.scene.ghost, field), initial)
        self.click('watch')
        self.key('space')
        v = speed.ghost.viewer
        self.addCleanup(v.close)
        tick = v.tick
        for key in ('back', 'seek', 'play', 'highlights', 'previous', 'next'):
            self.secondary_click(key)
        self.secondary_click('rate', button=2)
        self.assertEqual((speed.view, speed.focus, v.rate, v.tick), ('watch', 'play', 1, tick))
        self.assertFalse(v.playing or v.dragging or v.panel)
        self.secondary_click('rate')
        self.assertEqual((speed.focus, v.rate), ('rate', .5))
        self.key('Return', 1)
        self.assertEqual(v.rate, 4)
        self.key('KP_Enter', 1)
        self.assertEqual(v.rate, 2)
        self.key('Return')
        self.assertEqual(v.rate, 4)
        self.assertFalse(v.playing)
        self.assertEqual(v.tick, tick)
        self.click('highlights')
        self.secondary_click('bookmark')
        self.assertFalse(v.highlights.bookmarks.points)
        self.secondary_click('markers')
        self.assertEqual((v.markers, load_preferences().replay_markers), ('off', 'off'))
        self.key('Return', 1)
        self.assertEqual(v.markers, 'always')
        self.key('Return')
        self.click('markers')
        self.assertEqual((v.markers, load_preferences().replay_markers), ('auto', 'auto'))

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Imported game sounds required')
    def test_drag_auditions_both_private_channels_and_releases_without_unpausing(self):
        from contextlib import closing
        from unittest.mock import Mock

        from pop2.audio import AudioEngine, SURF_CUE
        from pop2.ghost_sound import MIXED, MUSIC, START
        from tests.mix_clock import MixClock

        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        self.key('space')
        viewer = page.speed.ghost.viewer
        self.assertFalse(viewer.playing)
        with patch.dict('os.environ', SDL_AUDIODRIVER='dummy'):
            engine = AudioEngine()
        self.addCleanup(engine.close)
        self.addCleanup(viewer.close)
        count = engine.playback.mixer.get_num_channels()
        viewer.track.levels[1].stage.sounds = [(0, ((MUSIC, 40, 0), (START, SURF_CUE, MIXED)))]
        viewer.listen(engine)
        bank = viewer.sound.engine.playback
        channels = {bus: Mock(wraps=bank.channels[bus]) for bus in ('music', 'effect')}

        def mouse(callback, x):
            with patch.object(scene, 'dev_pointer', return_value=(x, 361)):
                callback(SimpleNamespace(num=1, x=x, y=361, state=0x100))

        with patch.object(bank, 'channels', {**bank.channels, **channels}), closing(MixClock(keep_blocks=True)) as tap:
            mouse(scene.dev_click, 2)
            self.assertTrue(viewer.dragging)
            self.assertIsNone(viewer.sound.scrub)
            mouse(scene.dev_hover, 15)
            job = viewer.sound.scrub.pending
            self.assertIsNotNone(job)
            for channel in channels.values():
                channel.play.assert_called_once()
                self.assertTrue(any(channel.play.call_args.args[0].get_raw()))
            tap.wait(.03)
            self.assertTrue(any(block.any() for block in tap.blocks))
            mouse(scene.dev_release, 17)
            self.assertIsNone(viewer.sound.scrub)
            self.assertNotIn(job, scene.root.tk.call('after', 'info'))
            self.assertFalse(any(channel.get_busy() for channel in channels.values()))
            self.assertEqual((viewer.dragging, viewer.playing, viewer.position), (False, False, viewer.seek_tick(17)))
        self.key('space')
        mouse(scene.dev_click, 10)
        mouse(scene.dev_hover, 24)
        with patch.object(scene.root, 'focus_get', return_value=None), \
                patch('pop2.window_controls.window_is_foreground', return_value=False):
            scene.pause_if_unfocused()
        self.assertFalse(viewer.dragging or viewer.playing or viewer.sound.scrub)
        self.key('Escape')
        self.assertEqual(engine.playback.mixer.get_num_channels(), count)

    def test_paused_hover_updates_inside_the_bar_and_clears_on_leave_click_and_exit(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        # Drive one viewer timer at a time without pumping any other game's Tk events.
        timers = {}

        def after(delay, callback):
            token = object()
            timers[token] = callback
            return token

        clock = patch.multiple(scene.root, after=after, after_cancel=timers.pop)
        clock.start()
        self.addCleanup(clock.stop)
        self.click('replay')
        self.key('space')
        viewer = page.speed.ghost.viewer
        preview = viewer.preview
        initial = viewer.picture()

        def move(x, y=362):
            with patch.object(scene, 'dev_pointer', return_value=(x, y)):
                scene.dev_hover(SimpleNamespace(state=0))

        def settle():
            if preview.job:
                preview.job.result(timeout=10)
            self.assertEqual(len(timers), 1)
            timers.popitem()[1]()
            self.assertIsNone(viewer.pending)
            self.assertFalse(viewer.playing or preview.waiting or preview.dirty)
            self.assertEqual(preview.shown, preview.target)

        self.assertIsNone(preview.worker)
        for x, level in ((1, 1), (255.25, 7), (510.9, 14)):
            move(x, 365)
            settle()
            self.assertEqual(preview.shown.level, level)
            self.assertIsNotNone(preview.cache[preview.shown.sample])
            self.assertIs(viewer.picture(), initial)
            self.assertEqual(viewer.position, 0)
        with_preview = scene.native_viewport.tobytes()
        scene.dev_pointer_leave(None)
        self.assertIsNone(preview.target)
        self.assertNotEqual(scene.native_viewport.tobytes(), with_preview)
        move(255.25)
        move(255.25, 240)
        self.assertIsNone(preview.target)
        move(255.25)
        settle()
        tick = preview.shown.tick
        with patch.object(scene, 'dev_pointer', return_value=(255.25, 362)):
            scene.dev_click(SimpleNamespace(num=1))
            self.assertTrue(viewer.dragging)
            self.assertIsNone(preview.target)
            scene.dev_release(SimpleNamespace(num=1))
        self.assertEqual(viewer.tick, tick)
        move(1)
        self.assertTrue(viewer.pending)
        self.key('Escape')
        self.assertFalse(timers)
        self.assertFalse(viewer.pending or preview.target or preview.worker or preview.cache)
        self.assertEqual((page.speed.view, page.focus), ('', 'replay'))

    def test_highlights_from_victory_preserve_pause_focus_camera_and_the_full_preview(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences(), scene.combat.world_frame
        self.assertIn('Watch highlights', self.labels())
        self.pad('dpright', 'dpright', 'a')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.assertTrue(viewer.pending and viewer.playing and viewer.reel)
        self.assertEqual(len(viewer.reel.clips), 14)
        self.click('next')
        self.assertEqual(viewer.reel.index, 1)
        self.click('highlights')
        self.assertFalse(viewer.playing)
        self.assertIn('Add bookmark', self.labels())
        start = viewer.position
        self.pad('dpdown', 'a')
        self.assertIn('Remove bookmark', self.labels())
        self.assertEqual(viewer.highlights.bookmarks.points, (start,))
        self.pad('rightshoulder')
        self.assertEqual(viewer.panel.page, 1)
        self.key('End')
        self.assertEqual(viewer.panel.page, 2)
        self.key('Home')
        self.click('favorites')
        self.assertIn('All moments', self.labels())
        self.assertEqual(len(viewer.panel.visible), 1)
        self.pad('b')
        self.assertTrue(viewer.playing and viewer.reel)
        self.assertEqual(viewer.position, start)
        self.assertIsNone(viewer.panel)
        self.click('full')
        self.assertIsNone(viewer.reel)
        self.assertEqual(viewer.position, start)
        self.key('space')
        self.key('Right')
        self.key('h')
        self.click('favorites')
        self.pad('dpup')
        self.assertEqual(page.speed.focus, 0)
        preview = viewer.preview
        preview.job.result(timeout=10)
        preview.poll()
        scene.redraw_menu()
        rect, card = scene.native_viewport.info['replay_preview']
        self.assertEqual(card.frame.size, (ROOM_WIDTH, ROOM_HEIGHT))
        self.assertEqual(scene.native_viewport.crop((rect[0] + ROOM_ORIGIN_X, rect[1],
                                                    rect[2] + ROOM_ORIGIN_X, rect[3])).tobytes(),
                         card.small.tobytes())
        self.assertEqual(viewer.position, start + 300)
        self.pad('a')
        self.assertFalse(viewer.panel or viewer.playing)
        self.assertEqual(viewer.position, start)
        self.assertEqual(viewer.picture()[0].tobytes(), card.frame.tobytes())
        self.key('b')
        self.assertEqual(viewer.highlights.bookmarks.points, ())
        self.pad('b')
        self.assertIsNone(viewer.pending)
        self.assertTrue(page.celebrating and scene.paused)
        self.assertEqual(page.focus, 'highlights')
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(),
                                  load_preferences(), scene.combat.world_frame))

    def test_clicking_a_bookmark_plays_from_the_preview_even_from_pause_or_the_reel(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.key('space')
        viewer.seek(411)
        self.key('b')
        self.click('rate')
        pin = viewer.highlights.pins[0]
        self.assertEqual((pin.moment.tick, pin.count), (411, 1))
        for state in ('paused', 'playing', 'reel'):
            with self.subTest(state=state):
                if state == 'reel':
                    self.key('h')
                    self.click('reel')
                else:
                    viewer.seek(10)
                self.assertEqual(viewer.playing, state != 'paused')
                with patch.object(scene, 'dev_pointer', return_value=(pin.x, 353)):
                    scene.dev_hover(SimpleNamespace(state=0))
                    self.assertEqual(viewer.preview.target.tick, 411)
                    scene.dev_click(SimpleNamespace(num=1))
                    scene.dev_release(SimpleNamespace(num=1))
                self.assertEqual((viewer.position, viewer.rate, page.speed.focus), (411, 2, 'play'))
                self.assertTrue(viewer.playing and viewer.pending)
                self.assertFalse(viewer.selected or viewer.preview.target or viewer.dragging or viewer.reel)
                viewer.advance(10)
                viewer.advance(10.25)
                self.assertEqual(viewer.position, 441)
        self.key('space')
        self.assertFalse(viewer.playing)
        self.key('Escape')

    def test_hover_finish_and_clustered_bookmarks_leave_the_whole_seek_bar_usable(self):
        from pop2.speedrun_hud import timer_text

        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        self.key('space')
        self.key('b')
        self.key('period')
        self.key('b')
        group, finish = viewer.highlights.pins
        self.assertEqual(group.count, 2)
        self.assertEqual(viewer.highlights.bookmarks.points, (0, 5))
        for pin in (group, finish):
            with patch.object(scene, 'dev_pointer', return_value=(pin.x, 353)):
                self.assertEqual(scene.game_menu.hit(pin.x, 357), 'seek')
                self.assertEqual(scene.game_menu.hit(pin.x, 353), 'marker')
                scene.dev_hover(SimpleNamespace(state=0))
                preview = viewer.preview
                preview.job.result(timeout=10)
                preview.poll()
                with patch('pop2.ghost_viewer.timer_text', wraps=timer_text) as labels:
                    scene.redraw_menu()
                values = [call.args[1] for call in labels.call_args_list]
                self.assertIn(pin.caption, values)
                self.assertFalse(any('Room' in text for text in values))
                self.assertEqual(preview.shown.tick, pin.moment.tick)
                self.assertEqual(viewer.tick, 5 if pin == group else 0)
                scene.dev_click(SimpleNamespace(num=1))
            if pin == group:
                self.assertIs(viewer.panel.visible[page.speed.focus], pin.moment)
                self.assertEqual(viewer.panel.visible[1].tick, 5)
                self.pad('a')
                self.assertIsNone(viewer.panel)
                self.assertTrue(viewer.playing)
                self.assertEqual(viewer.position, 0)
        self.assertTrue(viewer.playing and viewer.pending)
        self.assertEqual(viewer.position, max(viewer.total - 180, viewer.track.levels[14].start))
        self.assertLess(viewer.position, viewer.total)
        self.key('Escape')

    def test_alt_a_while_paused_and_in_highlights_stays_inside_this_viewer(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        self.key('space')
        v = page.speed.ghost.viewer
        saved = load_preferences().cave_ambience
        active = scene.cave_ambience_enabled
        with patch('pop2.window_controls.remember') as save:
            for expected, label in ((True, 'On'), (False, 'Off'), (None, 'As recorded')):
                self.key('a', 0x20000)
                self.assertIs(v.ambience, expected)
                self.assertTrue(v.notice.endswith(label))
                self.assertFalse(v.playing)
                self.assertEqual(v.position, 0)
                self.assertIsNotNone(v.pending)
            self.key('h')
            self.key('a', 0x20000)
            self.assertIsNotNone(v.panel)
            self.assertIs(v.ambience, True)
            self.key('Escape')
            self.assertIs(v.ambience, True)
            self.assertIs(scene.cave_ambience_enabled, active)
            save.assert_not_called()
            self.assertIs(load_preferences().cave_ambience, saved)
            self.key('Escape')
            self.click('replay')
            self.assertIsNone(page.speed.ghost.viewer.ambience)
            self.key('Escape')
            self.key('a', 0x20000)
            save.assert_called_once_with(cave_ambience=not active)
            self.assertIs(scene.cave_ambience_enabled, not active)

    def test_paused_bookmark_feedback_clears_and_releases_the_single_viewer_timer(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        jobs = {}

        def after(delay, callback):
            token = object()
            jobs[token] = callback
            return token

        with patch.multiple(scene.root, after=after, after_cancel=jobs.pop):
            self.click('replay')
            self.key('space')
            viewer = page.speed.ghost.viewer
            jobs.popitem()[1]()
            self.assertFalse(jobs)
            self.key('b')
            self.assertIn('Bookmark added', viewer.notice)
            self.assertEqual(len(jobs), 1)
            viewer.notice_until = 0
            jobs.popitem()[1]()
            self.assertFalse(viewer.notice or viewer.playing or viewer.pending or jobs)
            self.assertEqual(viewer.tick, 0)
            self.key('b')
            self.key('Escape')
            self.assertFalse(viewer.pending or jobs)

    def test_seek_card_uses_the_full_picture_at_window_and_screenshot_scale(self):
        from PIL import Image, ImageChops, ImageTk
        from pop2.game_ui import VISIBLE_VIEWPORT
        from pop2.screenshots import ScreenshotSettings
        from pop2.speedrun_hud import timer_text

        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        self.key('space')
        viewer = page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        scene.display_filter = 'original'
        scene.screenshot_settings = ScreenshotSettings(self.path.parent, scale=3)

        def expected(size, frame, left):
            native = scene.native_viewport.crop(VISIBLE_VIEWPORT)
            result = native.resize(size, Image.Resampling.NEAREST)
            # Locate the border as a whole-page resize would, independently of
            # how the presenter rounds the edges of a partial update.
            mask = Image.new('L', native.size)
            mask.paste(255, (left, 209, left + 170, 331))
            box = mask.resize(size, Image.Resampling.NEAREST).getbbox()
            target = box[2] - box[0], box[3] - box[1]
            method = Image.Resampling.NEAREST if target[0] == ROOM_WIDTH else Image.Resampling.LANCZOS
            patch = frame.resize(target, method)
            self.assertNotEqual(patch.tobytes(), result.crop(box).tobytes())
            result.paste(patch, box)
            return result.convert('RGB')

        def photo():
            return ImageTk.getimage(scene.image_ref).convert('RGB')

        scene.integer_scaling = False
        with patch.object(scene.canvas, 'winfo_width', return_value=1440), \
                patch.object(scene.canvas, 'winfo_height', return_value=901):
            for x, left, level in ((1, 5, 1), (510, 335, 14)):
                viewer.hover(x)
                viewer.preview.job.result(timeout=10)
                viewer.preview.poll()
                frame = viewer.preview.reader.picture()[0]
                with patch('pop2.ghost_viewer.timer_text', wraps=timer_text) as labels:
                    scene.redraw_menu()
                values = [call.args[1] for call in labels.call_args_list]
                # The compact status strip abbreviates only the current level.
                self.assertEqual(values[:2], ['L1', f'Level {level}'])
                shown = photo()
                self.assertIsNone(ImageChops.difference(shown, expected(shown.size, frame, left)).getbbox())
            with patch.object(scene, 'show_screenshot_toast'):
                path = scene.capture_screenshot(include_ui=True)
            with Image.open(path) as png:
                self.assertEqual(png.size, (1530, 1152))
                self.assertIsNone(ImageChops.difference(png, expected(png.size, frame, left)).getbbox())
            with patch.object(scene, 'screenshot_toast', 'Saved', create=True):
                scene.redraw_menu()
                self.assertLess(ImageChops.difference(photo(), shown).getbbox()[3], shown.height // 2)
            viewer.hover(None)
            scene.redraw_menu()
            native = scene.native_viewport.crop(VISIBLE_VIEWPORT).convert('RGB')
            clean = native.resize(shown.size, Image.Resampling.NEAREST)
            self.assertIsNone(ImageChops.difference(photo(), clean).getbbox())
        self.key('Escape')

    def test_compare_from_victory_by_pad_and_mouse_with_unmodified_intro_and_race(self):
        scene = self.scene
        other = finish('Prior', 3000)
        record_finish(other, self.path)
        track = Track()
        for level, stats in other.campaign.levels.items():
            layout = scene.resources.level(level).with_ruins_entry(1)
            part = track.start_level(level, 1, crc32(layout.data))
            for _ in range(stats.ticks // 5):
                part.append(pose(layout.start_room, x=350, target_x=350))
                track.count += 1
        self.assertTrue(ghost_files.save_finish(other, track, scene.resources, self.path))
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        speed = page.speed
        intro, win = scene.intro, page.detail
        before = load_preferences(), self.history.read_bytes(), self.path.read_bytes(), scene.ghost.choices()
        self.click('levels')
        self.pad('dpleft', 'a', 'a')
        self.assertIn('Watch both', self.labels())
        self.pad('a')
        v = speed.ghost.viewer
        self.assertTrue(v.pending and v.playing)
        self.assertFalse(v.error)
        self.assertEqual(v.reading.status, 'Together')
        self.pad('a', 'dpup', 'dpup', 'a')
        self.assertFalse(v.playing)
        self.assertEqual(v.comparison.sync, 'level')
        self.pad('dpup', 'a')
        self.assertTrue(v.comparison.swapped)
        self.key('x')
        self.assertFalse(v.comparison.swapped)
        self.pad('b')
        self.assertIsNone(v.pending)
        self.assertEqual((speed.view, speed.focus), ('splits', 'both'))
        self.click(1)
        self.assertIn('Watch time loss', self.labels())
        self.click('loss')
        v = speed.ghost.viewer
        self.assertTrue(v.playing)
        self.assertEqual(v.comparison.highlight.change, 90)
        self.assertFalse(v.error)
        self.key('space')
        self.click('swap')
        self.assertEqual(v.comparison.highlight.change, -90)
        self.click('sync')
        self.assertEqual(v.comparison.sync, 'race')
        self.secondary_click('sync')
        self.assertEqual(v.comparison.sync, 'mark')
        self.key('Return', 1)
        self.assertEqual(v.comparison.sync, 'level')
        self.assertTrue(v.comparison.swapped)
        self.assertFalse(v.playing)
        self.pad('b', 'b')
        self.assertIsNone(v.preview.reader)
        self.assertEqual((speed.view, speed.focus), ('splits', 1))
        self.pad('b', 'b', 'b')
        self.assertTrue(page.celebrating and scene.paused)
        self.assertIs(scene.intro, intro)
        self.assertIs(page.detail, win)
        self.assertIsNone(speed.pair)
        self.assertIsNone(speed.ghost.viewer)
        self.assertEqual(before, (load_preferences(), self.history.read_bytes(), self.path.read_bytes(),
                                  scene.ghost.choices()))

    def test_watch_directly_then_return_to_the_paused_victory_table_or_details(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.assertTrue(page.celebrating and page.has_recording)
        self.assertIn('Watch replay', self.labels())
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences()
        intro, win = scene.intro, page.detail
        self.pad('dpright', 'a')
        self.assertEqual(page.speed.view, 'watch')
        self.assertTrue(page.speed.ghost.viewer.playing)
        self.pad('b')
        self.assertEqual((page.speed.view, page.focus), ('', 'replay'))
        self.assertTrue(page.celebrating and scene.paused)
        self.assertIs(page.detail, win)
        self.assertIs(scene.intro, intro)
        self.click('browse')
        timers = set(scene.root.tk.call('after', 'info'))
        self.click(ReplayRow(0))
        self.assertEqual(page.speed.view, 'watch')
        self.assertIsNone(page.detail)
        viewer = page.speed.ghost.viewer
        pending = set(scene.root.tk.call('after', 'info')) - timers
        self.assertTrue(pending and viewer.pending)
        self.key('Escape')
        self.assertFalse(viewer.pending)
        self.assertTrue(pending.isdisjoint(scene.root.tk.call('after', 'info')))
        self.assertEqual((page.speed.view, page.tab, page.focus), ('', 'best', 0))
        self.click(0)
        self.key('Tab')
        self.key('Return')
        self.assertEqual(page.speed.view, 'watch')
        self.click('back')
        self.assertEqual((page.speed.view, page.detail, page.focus), ('', win, 'replay'))
        self.assertTrue(scene.paused)
        self.assertIsNone(page.speed.ghost.viewer)
        self.assertFalse(scene.speedrun.enabled)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), load_preferences()))

    def test_confirm_then_replay_from_victory_and_race_from_the_result(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.assertFalse(ghost_files.available())
        self.key('Return')
        self.assertTrue(page.has_recording)
        row = read_history(self.history)[0]
        self.assertEqual(ghost_files.available(), {row.victory.id})
        self.assertIsNone(scene.last_recording.first_difference(ghost_files.read_finish(row, scene.resources)))
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences()
        intro = scene.intro
        self.click('ghost')
        speed = page.speed
        self.assertEqual(speed.ghost.selected, row)
        self.assertFalse(scene.speedrun.enabled)
        self.click('watch')
        viewer = speed.ghost.viewer
        self.assertEqual(speed.view, 'watch')
        self.key('space')
        self.assertFalse(viewer.playing)
        self.pad('rightshoulder')
        self.assertEqual(viewer.tick, 150)
        self.assertEqual(viewer.picture()[1], 2)
        self.key('Right')
        self.assertEqual(viewer.tick, 450)
        self.key('period')
        self.assertEqual(viewer.tick, 455)
        self.click('seek')
        self.assertAlmostEqual(viewer.tick, viewer.total / 2, delta=3)
        with patch.object(scene, 'dev_pointer', return_value=(128, 350)):
            scene.dev_hover(SimpleNamespace(state=0x100))
        self.assertAlmostEqual(viewer.tick, viewer.total / 4, delta=3)
        scene.dev_release(SimpleNamespace(num=1))
        self.assertFalse(viewer.dragging or viewer.playing)
        self.click('rate')
        self.assertEqual(viewer.rate, 2)
        self.key('Escape')
        self.pad('b')
        self.assertTrue(page.celebrating and scene.paused)
        self.assertIs(scene.intro, intro)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), load_preferences()))
        self.click('browse')
        self.click(0)
        self.key('g')
        self.assertEqual(speed.view, 'ghost')
        self.pad('a')
        self.assertEqual(scene.ghost.mode, 'race')
        self.assertEqual(scene.speedrun.target.finish, row)
        self.assertTrue(scene.speedrun.enabled)
        self.click('style')
        self.click('opacity')
        self.click('lead')
        prefs = load_preferences()
        restored = Ghost.from_preferences(prefs, Speedrun.from_preferences(prefs), scene.resources)
        self.assertEqual(restored.choices(), scene.ghost.choices())
        self.assertEqual((restored.style, restored.opacity, restored.lead), ('ice', 65, 2))
        self.assertIsNone(restored.reference.first_difference(scene.last_recording))
        self.assertEqual(before[:2], (self.history.read_bytes(), self.path.read_bytes()))

    def test_skip_missing_and_failed_storage_leave_scores_independent(self):
        self.run_and_win()
        self.key('Escape')
        self.assertFalse(self.history.exists())
        self.assertFalse(ghost_files.available())
        page = self.run_and_win()
        with patch('pop2.ghost_files.write', return_value=False):
            self.key('Return')
            self.key('Return')
        self.assertTrue(page.saved and page.speed.ghost.save_error)
        self.assertFalse(page.has_recording)
        self.assertNotIn('ghost', page.controls)
        self.assertEqual(read_history(self.history), [page.detail])
        self.click('levels')
        self.assertTrue(page.levels)

    def test_incomplete_track_after_an_old_save_explains_the_missing_replay(self):
        page = self.run_and_win()
        del self.scene.last_recording.levels[1]
        self.key('Return')
        self.key('Return')
        self.assertIn('Time saved. Replay unavailable.', self.labels())
        self.assertFalse(page.has_recording)
        self.assertEqual(read_history(self.history), [page.detail])

    def test_alt_g_before_opening_the_hall_and_options_share_one_live_switch(self):
        scene = self.scene
        scene.load_level(5)
        scene.advance_animation()
        original = scene.recording
        before = scene.game.campaign.to_record()
        self.key('g', 0x20004)
        self.assertFalse(scene.speedrun.enabled)
        event = SimpleNamespace(keysym='g', state=0x20000, char='g')
        scene.dev_key_press(event)
        scene.dev_key_press(event)
        scene.dev_key_release(event)
        self.assertTrue(scene.speedrun.enabled)
        self.assertEqual(scene.ghost.mode, 'race')
        self.assertIsNone(scene.ghost.track_for(scene))
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertEqual(scene.game.campaign.to_record(), before)
        self.assertTrue(load_preferences().speedrun_timer)
        self.assertIsNotNone(scene.audio_notice_text)
        self.key('F1')
        menu = scene.game_menu
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'options')
        self.key('Return')
        menu.focus = next(i for i, item in enumerate(menu.items) if item.action == 'timer_ghost')
        self.assertTrue(menu.items[menu.focus].checked)
        self.assertEqual(menu.timer_ghost_status, 'Timer only')
        self.pad('a')
        self.assertEqual(menu.page, 'options')
        self.assertFalse(menu.items[menu.focus].checked)
        self.assertEqual(menu.timer_ghost_status, 'Off')
        self.assertFalse(scene.speedrun.enabled or load_preferences().speedrun_timer)
        self.assertEqual(scene.ghost.mode, 'off')
        self.assertIsNone(scene.audio_notice_text)
        self.key('Escape')
        self.key('Escape')
        self.assertIsNone(scene.game_menu)
        scene.advance_animation()
        self.assertIs(scene.recording, original)
        self.assertGreater(original.ticks, 0)
        self.assertEqual(original.ticks, scene.game.campaign.total.ticks)
        self.assertNotEqual(scene.game.campaign.to_record(), before)
        self.assertFalse(self.history.exists())

    def test_alt_g_recalls_the_selected_mode_and_replay_after_a_restart(self):
        from threading import Event

        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('replay')
        self.key('g', 0x20000)
        self.assertFalse(scene.speedrun.enabled)
        self.key('Escape')
        self.click('ghost')
        self.secondary_click('mode')
        self.click('style')
        self.click('opacity')
        self.click('lead')
        self.assertEqual(scene.ghost.mode, 'level')
        target = page.detail.victory.id
        before = self.history.read_bytes(), self.path.read_bytes()
        scene.close_game_menu(resume=True)
        scene.load_level(5)
        self.key('g', 0x20000)
        self.assertFalse(scene.speedrun.enabled)
        self.assertEqual(scene.ghost.mode, 'off')
        self.assertEqual(scene.speedrun.choice, target)
        prefs = load_preferences()
        scene.speedrun = clock = Speedrun.from_preferences(prefs)
        scene.ghost = ghost = Ghost.from_preferences(prefs, clock, scene.resources)
        self.assertIsNone(clock.target)

        # Hold a real read in flight. Playing and toggling twice must neither
        # wait for the disk nor create another reader for the same recording.
        release = Event()
        read = ghost_files.read_finish

        def delayed(*args, **kwargs):
            if release.wait(5):
                return read(*args, **kwargs)

        with patch.object(ghost_files, 'read_finish', side_effect=delayed) as starts:
            try:
                self.key('g', 0x20000)
                pending = ghost.loading
                self.assertIsNotNone(pending)
                self.assertTrue(clock.enabled)
                self.assertIsNone(ghost.track_for(scene))
                self.assertIsNotNone(scene.ghost_after_id)
                self.key('g', 0x20000)
                self.assertFalse(clock.enabled)
                self.key('g', 0x20000)
                self.assertIs(ghost.loading, pending)
                for _ in range(20):
                    scene.advance_animation()
                ticks = scene.game.campaign.total.ticks
                self.assertGreater(ticks, 0)
                self.assertEqual(scene.recording.ticks, ticks)
            finally:
                release.set()
            pending.thread.join(5)
            self.assertFalse(pending.thread.is_alive())
            starts.assert_called_once()
        scene.cancel_ghost_poll()
        scene.follow_ghost(scene.audio_notice_text)
        self.assertIsNone(ghost.loading)
        self.assertIsNone(scene.ghost_after_id)
        self.assertEqual(scene.game.campaign.total.ticks, ticks)
        self.assertTrue(clock.enabled)
        self.assertEqual(clock.target.finish.victory.id, target)
        self.assertEqual((ghost.mode, ghost.style, ghost.opacity, ghost.lead), ('level', 'ice', 65, 2))
        self.assertIsNotNone(ghost.track_for(scene))
        self.assertIsNone(ghost.reference.first_difference(scene.last_recording))
        self.assertEqual((self.history.read_bytes(), self.path.read_bytes()), before)

    def test_practice_switch_hides_both_through_a_retry_without_touching_the_campaign(self):
        scene = self.scene
        self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('ghost')
        self.secondary_click('mode')
        self.secondary_click('practice_mode')
        clock, ghost = scene.speedrun, scene.ghost
        target, track = clock.target, ghost.reference
        self.assertIsNotNone(track)
        self.assertEqual((clock.enabled, ghost.mode, ghost.practice), (True, 'level', 'run'))
        campaign, original = scene.game, scene.recording
        self.click('train')
        self.click(5)
        self.click('start')
        scene.advance_animation()
        self.assertIs(ghost.track_for(scene), track)
        self.key('g', 0x20000)
        self.assertIsNone(ghost.track_for(scene))
        self.assertFalse(clock.practice_timer or load_preferences().practice_timer)
        self.assertTrue(clock.enabled)
        self.assertEqual((ghost.mode, ghost.practice), ('level', 'off'))
        self.key('r', 0x20000)
        scene.advance_animation()
        self.assertFalse(clock.practice_timer)
        self.assertIsNone(ghost.track_for(scene))
        self.assertEqual(scene.native_viewport.tobytes(), scene.screenshot_viewport.tobytes())
        self.key('p', 0x20000)
        menu = scene.game_menu
        self.assertTrue(menu.practicing)
        row = next(i for i, item in enumerate(menu.items) if item.action == 'timer_ghost')
        self.assertFalse(menu.items[row].checked)
        left, top, right, bottom = menu.row_rect(row)
        with patch.object(scene, 'dev_pointer', return_value=((left + right) // 2, (top + bottom) // 2)):
            scene.dev_click(SimpleNamespace(num=1))
            scene.dev_release(SimpleNamespace(num=1))
        self.assertTrue(menu.items[row].checked)
        self.assertEqual(menu.timer_ghost_status, 'Both on')
        self.assertTrue(clock.practice_timer)
        self.assertEqual(ghost.practice, 'run')
        self.assertIs(ghost.track_for(scene), track)
        self.key('Escape')
        scene.advance_animation()
        self.assertNotEqual(scene.native_viewport.tobytes(), scene.screenshot_viewport.tobytes())
        self.assertEqual(scene.game.campaign.total.ticks, scene.recording.ticks)
        self.assertGreater(scene.recording.ticks, 0)
        self.key('g', 0x20000)
        scene.leave_practice()
        self.assertIs(scene.game, campaign)
        self.assertIs(scene.recording, original)
        self.assertIs(ghost.track_for(scene), track)
        self.assertIs(clock.target, target)
        prefs = load_preferences()
        self.assertEqual((prefs.ghost_mode, prefs.ghost_practice, prefs.ghost_last_practice),
                         ('level', 'off', 'run'))
        self.assertTrue(prefs.speedrun_timer)
        self.assertFalse(prefs.practice_timer)

    def test_practice_target_without_a_campaign_clock_follows_the_selected_entrance(self):
        scene = self.scene
        page = self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('ghost')
        self.click('practice_mode')
        self.click('practice_mode')
        self.assertEqual(scene.ghost.practice, 'run')
        self.assertFalse(scene.speedrun.enabled)
        self.click('train')
        self.click(7)
        self.assertEqual(page.speed.practice_times, [('Target', 150)])
        self.click('entry')
        self.assertEqual(page.speed.practice_times, [])
        self.click('entry')
        self.click('start')
        scene.advance_animation()
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.advance_animation()
        self.assertEqual(scene.game_menu.hall_page.speed.result.target, 150)
        self.assertFalse(scene.speedrun.enabled)

    def test_options_distinguish_a_missing_practice_entrance_from_a_hidden_ghost(self):
        scene = self.scene
        self.run_and_win()
        self.key('Return')
        self.key('Return')
        self.click('ghost')
        self.secondary_click('practice_mode')
        self.click('train')
        self.click(7)
        self.click('entry')
        self.click('start')
        self.assertNotEqual(scene.game.ruins_entry, scene.ghost.reference.levels[7].entry)
        self.key('p', 0x20000)
        self.assertEqual(scene.game_menu.timer_ghost_status, 'Timer only')
        self.key('g', 0x20000)
        self.assertEqual(scene.game_menu.timer_ghost_status, 'Off')
        self.key('g', 0x20000)
        self.assertEqual(scene.game_menu.timer_ghost_status, 'Timer only')
        self.assertEqual(scene.ghost.practice, 'run')
        self.assertFalse(scene.speedrun.enabled)
        scene.leave_practice()

    def test_unavailable_file_cannot_replace_the_chosen_target(self):
        row = finish()
        record_finish(row, self.path)
        folder = ghost_files.directory()
        folder.mkdir(parents=True)
        (folder / (row.victory.id + '.p2r')).write_bytes(b'damaged')
        scene = self.scene
        scene.open_hall_of_fame()
        self.click(0)
        self.click('ghost')
        speed = scene.game_menu.hall_page.speed
        self.assertNotIn('mode', speed.controls)
        self.assertNotIn('watch', speed.controls)
        self.assertFalse(scene.speedrun.enabled)
        self.click('back')
        self.click('race')
        self.assertEqual(scene.speedrun.target.finish, row)
        scene.close_game_menu(resume=True)
        self.key('g', 0x20000)
        self.key('g', 0x20000)
        self.assertTrue(scene.speedrun.enabled)
        self.assertEqual(scene.speedrun.target.finish, row)
        self.assertEqual(scene.ghost.mode, 'race')
        self.assertIsNone(scene.ghost.track_for(scene))

    def test_race_practice_best_and_restore_suspended_recording(self):
        scene = self.scene
        scene.load_level(5)
        scene.advance_animation()
        original = scene.recording
        ticks = scene.game.campaign.total.ticks
        scene.open_hall_of_fame()
        self.click('speedrun')
        self.click('ghost')
        self.click('train')
        self.click('start')
        for _ in range(20):
            scene.advance_animation()
        trial = scene.recording
        scene.level_complete = True
        scene.game.exit = LevelExit(None, 0)
        scene.advance_animation()
        self.assertIs(scene.recording, original)
        self.assertEqual(original.ticks, ticks)
        self.click('ghost')
        self.assertIs(scene.game_menu.hall_page.speed.ghost.track, trial)
        self.click('train')
        self.assertIs(scene.ghost.track_for(scene), trial)
        self.assertIsNot(scene.recording, trial)
        self.key('g', 0x20000)
        self.assertIsNone(scene.ghost.track_for(scene))
        self.assertFalse(scene.speedrun.practice_timer)
        self.key('g', 0x20000)
        self.assertIs(scene.ghost.track_for(scene), trial)
        self.assertTrue(scene.speedrun.practice_timer)
        scene.advance_animation()
        scene.leave_practice()
        self.assertIs(scene.recording, original)
        self.assertEqual(original.ticks, ticks)
        self.assertFalse(scene.speedrun.enabled)
        self.assertFalse(self.history.exists())
        self.assertFalse(ghost_files.available())

    def test_restore_discards_the_abandoned_timeline_and_marks_the_checkpoint(self):
        scene = self.scene
        scene.load_level(5)
        for _ in range(10):
            scene.advance_animation()
        path = self.path.with_suffix('.pop2save')
        scene.save_game_to(path)
        self.assertTrue(ghost_files.slot_path(path).is_file())
        doc = read_document(path)
        doc['name'] = 'Renamed'
        write_save(path, doc)
        before = scene.recording.ticks
        scene.advance_animation()
        self.assertGreater(scene.recording.ticks, before)
        scene.load_game_from(path)
        self.assertEqual(scene.recording.ticks, before)
        self.assertEqual(scene.game.campaign.loads, 1)
        scene.advance_animation()
        self.assertTrue(scene.recording.levels[5].pose_at(before).flags & LOADED)
        scene.restart_level()
        # Entering five directly left the tree scene pending until a retry.
        self.assertIsNotNone(scene.intro)
        scene.advance_animation()
        self.assertEqual(scene.recording.ticks, before + 5)
        scene.finish_tree(skipped=True)
        scene.advance_animation()
        self.assertTrue(scene.recording.levels[5].pose_at(scene.recording.ticks - 1).flags & RETRY)
        self.assertTrue(scene.recording.matches(scene.game.campaign))
        ghost_files.forget_slot(path)
        scene.load_game_from(path)
        self.assertEqual(scene.game.campaign.total.ticks, before)
        scene.advance_animation()
        self.assertFalse(scene.recording.matches(scene.game.campaign))

    def test_fall_retry_and_tree_scene_keep_one_track_and_two_distinct_visits(self):
        from pop2.enemy_profiles import QuickDrawRandom

        scene = self.scene
        scene.load_level(4)
        scene.combat.rng = QuickDrawRandom(831266149)
        with patch.object(scene, 'render', lambda: None):
            for _ in range(16):
                scene.advance_animation()
            scene.horizontal_key(None, 1, True)
            for _ in range(120):
                scene.advance_animation()
                if scene.death.prompt_visible:
                    break
            scene.horizontal_key(None, 1, False)
            self.assertTrue(scene.death.prompt_visible)
            at = scene.recording.ticks
            self.key('space')
            self.assertIsNotNone(scene.intro)
            scene.advance_animation()
            self.assertEqual(scene.recording.ticks, at)
            scene.finish_intro()
            scene.advance_animation()
        data = ghost_files.encode(scene.recording, bytes(32), scene.resources)
        restored = ghost_files.decode(data, bytes(32), scene.resources)
        self.assertTrue(restored.matches(scene.game.campaign))
        part = restored.levels[4]
        self.assertEqual(part.pose_at(at).flags & (DIED | RETRY), DIED | RETRY)
        self.assertEqual(part.visit_at(at).number, 2)
        self.assertEqual(part.visit_at(at).tick, at)

    def test_ghost_changes_only_the_display_not_the_world_or_clean_capture(self):
        scene = self.scene
        scene.jump_to_room(0, row=1, x=440, facing=0)
        scene.advance_animation()
        scene.render()
        clean = scene.screenshot_viewport.tobytes()
        world = scene.combat.world_frame, scene.room_id, scene.player_x, scene.action
        states = random.getstate(), scene.combat.rng.getstate(), scene.game.campaign.to_record()
        track = Track()
        part = track.start_level(1, 1, crc32(scene.game.level.data))
        for _ in range(20):
            part.append(pose(0, action=42, x=267, bottom=181, target_x=267))
        scene.ghost = Ghost(mode='level', reference=track)
        with patch('pop2.ghost_art.GhostArt.layer', side_effect=KeyError('missing attachment')):
            scene.render()
            self.assertEqual(clean, scene.native_viewport.tobytes())
        scene.render()
        self.assertNotEqual(clean, scene.native_viewport.tobytes())
        self.assertEqual(clean, scene.screenshot_viewport.tobytes())
        self.assertEqual(world, (scene.combat.world_frame, scene.room_id, scene.player_x, scene.action))
        self.assertEqual(states, (random.getstate(), scene.combat.rng.getstate(), scene.game.campaign.to_record()))
        scene.ghost.mode = 'off'
        scene.render()
        self.assertEqual(clean, scene.native_viewport.tobytes())
