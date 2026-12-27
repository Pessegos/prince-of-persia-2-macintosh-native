"""Interaction with the standalone film strip in a withdrawn game window."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageTk

from pop2.cutscene_bar import LEFT, RIGHT
from pop2.cutscene_covers import chapter_player
from pop2.cutscenes import CHAPTER_BY_KEY, OPENING_KEYS
from pop2.game_ui import VISIBLE_VIEWPORT, fit_viewport
from pop2.paths import ASSET_DIR


@unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported introduction required')
class ChapterBarTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)
        scene = self.scene
        scene.cutscene_collection.unlock(*OPENING_KEYS)
        scene.open_game_menu()
        scene.apply_game_action('cutscenes')
        self.size = (1530, 768)
        for name, value in zip(('winfo_width', 'winfo_height'), self.size):
            patcher = patch.object(scene.canvas, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self):
        toast = getattr(self.scene, 'screenshot_toast_after_id', None)
        if toast is not None:
            self.scene.root.after_cancel(toast)

    def play(self, key='opening_story'):
        self.scene.play_chapter(CHAPTER_BY_KEY[key])
        replay = self.scene.cutscene_replay
        replay.started_at -= 1
        return replay

    def event(self, x, y=374, held=False):
        size, (left, top) = fit_viewport(*self.size, integer=self.scene.integer_scaling)
        return SimpleNamespace(x=left + (x - 1) * size[0] / 510, y=top + y * size[1] / 384,
                               num=1, state=0x100 if held else 0)

    def key(self, key):
        event = SimpleNamespace(keysym=key, state=0)
        self.scene.dev_key_press(event)
        self.scene.dev_key_release(event)

    def paint_pointer(self):
        # Service just the viewer's pending paint request, without flushing
        # callbacks from other hidden test windows on the same thread.
        self.assertIsNotNone(self.scene.cutscene_after_id)
        self.scene.cancel_cutscene_tick()
        self.scene.refresh_cutscene_bar()

    def prepare_audio(self):
        from pop2.audio import AudioEngine

        with patch.dict('os.environ', {'SDL_AUDIODRIVER': 'dummy'}):
            self.scene.audio = AudioEngine()
        self.addCleanup(self.scene.audio.close)
        self.addCleanup(self.scene.stop_cutscene_replay, False)

    def test_motion_and_pause_reveal_the_bar_and_idle_restores_the_clean_frame(self):
        scene = self.scene
        replay = self.play()
        replay.player.advance(8)
        scene.render()
        clean = scene.screenshot_viewport.tobytes()
        self.assertTrue(scene.native_viewport.tobytes() == clean)
        with patch('pop2.cutscene_viewer.time.perf_counter', return_value=10) as now:
            scene.dev_hover(self.event(240, 240))
            scene.render()
            self.assertTrue(scene.native_viewport.tobytes() == clean)
            now.return_value = 10.08
            scene.render()
            half = scene.native_viewport.copy()
            now.return_value = 10.2
            scene.render()
            full = scene.native_viewport
            self.assertEqual(full.getpixel((340, 374))[:3], (98, 98, 98))
            expected = Image.blend(scene.screenshot_viewport, full, 0.5)
            self.assertTrue(half.tobytes() == expected.tobytes())
            # The film's red frame remains visible through the strip.
            red = scene.screenshot_viewport.getpixel((340, 367))[0]
            self.assertTrue(red / 2 < full.getpixel((340, 367))[0] < red)
            now.return_value = 11.86
            scene.render()
            self.assertTrue(scene.native_viewport.tobytes() == half.tobytes())
            now.return_value = 11.99
            scene.render()
            self.assertTrue(scene.native_viewport.tobytes() != clean)
            now.return_value = 12
            scene.render()
            self.assertTrue(scene.native_viewport.tobytes() == clean)
            self.key('Escape')
            self.assertTrue(replay.paused)
            self.assertNotEqual(scene.root.cget('cursor'), 'none')
            now.return_value = 100
            scene.render()
            self.assertEqual(scene.native_viewport.getpixel((340, 374))[:3], (98, 98, 98))
            self.assertTrue(scene.screenshot_viewport.tobytes() == clean)
            self.assertIsNone(scene.cutscene_after_id)
        scene.stop_cutscene_replay()
        self.assertEqual(str(scene.root.cget('cursor')), '')

    def test_preview_is_silent_preserves_captions_and_scales_from_the_original_picture(self):
        from pop2.screenshots import ScreenshotSettings

        scene = self.scene
        replay = self.play()
        replay.player.advance(8)
        scene.pause_cutscene_replay(True)
        player = replay.player
        playing = player.playing.copy()
        at = player.time
        before = scene.native_viewport.copy()
        clean = scene.screenshot_viewport.crop(VISIBLE_VIEWPORT).convert('RGB')
        with patch.object(replay.audio, 'play_intro') as sound, \
                patch.object(replay.bar, 'preview', wraps=replay.bar.preview) as preview, \
                patch('pop2.cutscene_viewer.time.perf_counter', return_value=10) as now:
            for x in (LEFT, RIGHT, 128, 232):
                scene.dev_hover(self.event(x))
            self.paint_pointer()
            self.assertIn('replay_preview_fade', scene.native_viewport.info)
            now.return_value += 0.15
            self.paint_pointer()
            self.assertIsNone(scene.cutscene_after_id)
            self.assertNotIn('replay_preview_fade', scene.native_viewport.info)
            preview.assert_called_once()
            sound.assert_not_called()
        self.assertIs(player, replay.player)
        self.assertEqual((at, playing), (player.time, player.playing))
        area = (1, 313, 511, 365)
        self.assertTrue(before.crop(area).tobytes() == scene.native_viewport.crop(area).tobytes())
        box, picture = scene.native_viewport.info['replay_preview']
        expected = chapter_player(replay.chapter, player.assets)
        expected.advance(replay.bar.timeline.duration * (232 - LEFT) / (RIGHT - LEFT))
        self.assertTrue(picture.frame.tobytes() == expected.frame().crop((0, 0, 510, 384)).convert('RGB').tobytes())
        shown = ImageTk.getimage(scene.image_ref)
        detail = shown.crop(tuple(v * 2 for v in box))
        self.assertTrue(detail.convert('RGB').tobytes() == picture.fit(detail.size).tobytes())
        with TemporaryDirectory() as directory:
            scene.screenshot_settings = ScreenshotSettings(Path(directory), 3)
            with Image.open(scene.capture_screenshot(include_ui=True)) as capture:
                detail = capture.crop(tuple(v * 3 for v in box))
                self.assertTrue(detail.convert('RGB').tobytes() == picture.fit(detail.size).convert('RGB').tobytes())
            with Image.open(scene.capture_screenshot()) as capture:
                self.assertTrue(capture.convert('RGB').tobytes() ==
                                clean.resize(capture.size, Image.Resampling.NEAREST).tobytes())
        with patch('pop2.cutscene_viewer.time.perf_counter', return_value=12) as now:
            scene.dev_pointer_leave(None)
            now.return_value += 0.07
            self.paint_pointer()
            self.assertAlmostEqual(scene.native_viewport.info['replay_preview_fade'][0], 0.5)
            now.return_value += 0.08
            self.paint_pointer()
        self.assertNotIn('replay_preview', scene.native_viewport.info)
        self.assertIsNone(scene.cutscene_after_id)

    def test_drag_tracks_the_picture_and_resumes_only_if_previously_playing(self):
        scene = self.scene
        replay = self.play()
        scene.dev_hover(self.event(120))
        scene.render()
        self.assertIn('replay_preview', scene.native_viewport.info)
        with patch.object(replay.audio, 'play_intro') as sound:
            scene.dev_click(self.event(120))
            self.assertTrue(replay.dragging)
            self.assertNotIn('replay_preview', scene.native_viewport.info)
            scene.dev_hover(self.event(390, 105, True))
            self.paint_pointer()
            self.assertAlmostEqual(replay.timeline().elapsed(replay.player),
                                   replay.timeline().duration * (390 - LEFT) / (RIGHT - LEFT))
            self.assertIsNone(scene.cutscene_after_id)
            sound.assert_not_called()
            scene.dev_release(self.event(80))
            self.assertTrue(sound.called)
            self.assertFalse(replay.dragging or replay.paused)
            self.assertIsNotNone(scene.cutscene_after_id)
            scene.pause_cutscene_replay(True)
            sound.reset_mock()
            scene.dev_click(self.event(100))
            scene.dev_hover(self.event(420, held=True))
            with patch('pop2.cutscene_viewer.time.perf_counter', return_value=20) as now:
                scene.dev_release(self.event(LEFT))
                now.return_value += 0.15
                self.paint_pointer()
            self.assertTrue(replay.paused)
            self.assertAlmostEqual(replay.timeline().elapsed(replay.player), 0)
            self.assertIsNone(scene.cutscene_after_id)
            sound.assert_not_called()
            self.key('Escape')
            sound.assert_called_once_with(25012, 0, offset=0)

    def test_partial_preview_blends_on_the_same_pixels_as_the_film_at_fractional_zoom(self):
        from pop2.screenshots import ScreenshotSettings
        from pop2.window_controls import nearest_axes, nearest_box

        scene = self.scene
        replay = self.play()
        replay.player.advance(8)
        scene.pause_cutscene_replay(True)
        self.size = 1920, 1080
        scene.integer_scaling = False
        with patch.object(scene.canvas, 'winfo_width', return_value=1920), \
                patch.object(scene.canvas, 'winfo_height', return_value=1080), \
                patch('pop2.cutscene_viewer.time.perf_counter', return_value=30) as now:
            scene.render()
            clean = ImageTk.getimage(scene.image_ref).convert('RGB')
            native = scene.native_viewport.crop(VISIBLE_VIEWPORT).convert('RGB')
            scene.dev_hover(self.event(214))
            self.paint_pointer()
            self.assertTrue(ImageTk.getimage(scene.image_ref).convert('RGB').tobytes() == clean.tobytes())
            box, picture = scene.native_viewport.info['replay_preview']
            window_box = nearest_box(*nearest_axes(native.size, clean.size), *box)
            now.return_value = 30.05
            self.paint_pointer()
            shown = ImageTk.getimage(scene.image_ref).convert('RGB').crop(window_box)
            expected = Image.blend(clean.crop(window_box), picture.fit(shown.size), 0.5)
            self.assertTrue(shown.tobytes() == expected.tobytes())
            with TemporaryDirectory() as directory:
                scene.screenshot_settings = ScreenshotSettings(Path(directory), 3)
                with Image.open(scene.capture_screenshot(include_ui=True)) as capture:
                    area = tuple(edge * 3 for edge in box)
                    shown = capture.convert('RGB').crop(area)
                    base = native.resize(capture.size, Image.Resampling.NEAREST).crop(area)
                    self.assertTrue(shown.tobytes() == Image.blend(base, picture.fit(shown.size), 0.5).tobytes())
            now.return_value = 30.12
            self.paint_pointer()
            shown = ImageTk.getimage(scene.image_ref).convert('RGB').crop(window_box)
            self.assertTrue(shown.tobytes() == picture.fit(shown.size).tobytes())
            self.assertIsNone(scene.cutscene_after_id)

    def test_pointer_can_reverse_the_paused_preview_fade_without_restarting_the_film(self):
        scene = self.scene
        replay = self.play()
        scene.pause_cutscene_replay(True)
        original_time = replay.player.time
        with patch('pop2.cutscene_viewer.time.perf_counter', return_value=10) as now, \
                patch.object(replay.audio, 'play_intro') as play:
            scene.dev_hover(self.event(120))
            now.return_value = 10.2
            self.paint_pointer()
            self.assertIsNone(scene.cutscene_after_id)
            scene.dev_hover(self.event(240, 100))
            now.return_value = 10.27
            self.paint_pointer()
            halfway = scene.native_viewport.tobytes()
            scene.dev_hover(self.event(120))
            self.paint_pointer()
            self.assertTrue(scene.native_viewport.tobytes() == halfway)
            now.return_value += 0.02
            scene.dev_hover(self.event(350))
            self.paint_pointer()
            self.assertGreater(scene.native_viewport.info['replay_preview_fade'][0], 0.5)
            self.assertEqual(replay.player.time, original_time)
            play.assert_not_called()
            pending = scene.cutscene_after_id
            self.assertIsNotNone(pending)
            self.key('space')
            self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
            self.assertIsNone(scene.cutscene_after_id)

    def test_arrow_keys_and_pad_seek_in_chapter_seconds_without_touching_the_campaign(self):
        from pop2.save_game import capture_snapshot

        scene = self.scene
        snapshot = capture_snapshot(scene.game)
        collection = scene.cutscene_collection.seen.copy()
        replay = self.play()
        start = replay.player.time
        self.assertGreater(start, 60)
        self.key('Right')
        self.assertAlmostEqual(replay.player.time, start + 5)
        self.assertFalse(replay.paused)
        self.key('Escape')
        for direction, elapsed in [('dpright', 10), ('stickleft', 5), ('dpleft', 0), ('dpleft', 0)]:
            scene.process_pad_input({direction})
            scene.process_pad_input(set())
            self.assertAlmostEqual(replay.player.time, start + elapsed)
            self.assertTrue(replay.paused)
        scene.dev_click(self.event(RIGHT))
        scene.dev_release(self.event(RIGHT))
        self.assertTrue(replay.player.done)
        self.key('Left')
        self.assertAlmostEqual(replay.player.time, start + replay.timeline().duration - 5)
        self.key('space')
        self.assertIsNone(scene.cutscene_replay)
        self.assertEqual(scene.cutscene_collection.seen, collection)
        self.assertEqual(snapshot, capture_snapshot(scene.game))

    def test_focus_loss_during_drag_cannot_restart_a_film_or_leave_a_callback(self):
        scene = self.scene
        replay = self.play()
        scene.dev_hover(self.event(240))
        scene.dev_click(self.event(240))
        scene.dev_hover(self.event(390, held=True))
        self.assertTrue(replay.dragging)
        scene.pause_if_unfocused()
        scene.dev_release(self.event(390))
        self.assertTrue(replay.paused)
        self.assertFalse(replay.dragging)
        self.assertAlmostEqual(replay.timeline().elapsed(replay.player),
                               replay.timeline().duration * (390 - LEFT) / (RIGHT - LEFT))
        self.assertIsNone(scene.cutscene_after_id)
        scene.dev_hover(self.event(170))
        pending = scene.cutscene_after_id
        self.assertIsNotNone(pending)
        self.key('space')
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
        self.assertIsNone(scene.cutscene_after_id)

    def test_drag_clamps_in_the_gutters_but_no_click_there_can_start_one(self):
        scene = self.scene
        replay = self.play()
        scene.pause_cutscene_replay(True)
        left, right = self.event(-25), self.event(570)
        for point in (left, right):
            scene.dev_click(point)
            self.assertFalse(replay.dragging)
            self.assertTrue(replay.paused)
        scene.dev_click(self.event(260))
        scene.dev_release(right)
        self.assertTrue(replay.player.done)
        scene.dev_click(self.event(260))
        scene.dev_hover(self.event(-25, held=True))
        scene.dev_hover(self.event(300))  # button released outside the window
        self.assertFalse(replay.dragging)
        self.assertAlmostEqual(replay.timeline().elapsed(replay.player), 0)
        self.assertIsNone(scene.cutscene_after_id)

    def test_preview_error_leaves_the_paused_chapter_available_for_a_seek(self):
        scene = self.scene
        replay = self.play()
        scene.pause_cutscene_replay(True)
        scene.dev_hover(self.event(162))
        with patch.object(replay.bar, 'preview', side_effect=ValueError('bad thumbnail')), \
                self.assertLogs('pop2.cutscene_viewer', level='ERROR'):
            self.paint_pointer()
        self.assertIs(scene.cutscene_replay, replay)
        self.assertNotIn('replay_preview', scene.native_viewport.info)
        self.key('Right')
        self.assertAlmostEqual(replay.timeline().elapsed(replay.player), 5)

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Prepared sounds required')
    def test_drag_previews_both_private_channels_and_resumes_at_the_exact_sample(self):
        from contextlib import closing

        from tests.mix_clock import MixClock

        scene = self.scene
        self.prepare_audio()
        backend = scene.audio.playback
        count = backend.mixer.get_num_channels()
        campaign = backend.mixer.Sound(buffer=bytes(48000 * 4 * 3))
        backend.channels['music'].play(campaign)
        backend.pause(True)
        replay = self.play('opening')
        audio = replay.audio
        channels = audio.channels
        scene.pause_cutscene_replay(True)
        # At fourteen seconds the first sentence plays over the opening music.
        x = LEFT + 14 * (RIGHT - LEFT) / replay.timeline().duration
        scene.dev_hover(self.event(x))
        self.paint_pointer()
        self.assertIsNone(audio.scrub)
        # A first block only lasts about 43 ms. Check what reached the
        # real channels even if a slow redraw outlasts that block.
        playing = {bus: Mock(wraps=channel) for bus, channel in channels.items()}
        with patch.object(audio, 'channels', playing), closing(MixClock(keep_blocks=True)) as tap:
            scene.dev_click(self.event(100))
            self.assertFalse(any(channel.get_busy() for channel in channels.values()))
            scene.dev_hover(self.event(x, held=True))
            self.paint_pointer()
            for channel in playing.values():
                channel.play.assert_called_once()
                self.assertTrue(any(channel.play.call_args.args[0].get_raw()))
            self.assertEqual(audio.scrub.motion.speed, 4)
            pending = audio.scrub.pending
            self.assertIsNotNone(pending)
            tap.wait(0.03)
            self.assertTrue(any(block.any() for block in tap.blocks))
        scene.dev_release(self.event(x))
        self.assertIsNone(audio.scrub)
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
        self.assertFalse(any(channel.get_busy() for channel in channels.values()))
        self.assertTrue(replay.paused)
        self.key('Escape')
        self.assert_opening_offsets(replay)
        # A playing chapter resumes at the release point, even when it
        # differs from the last preview sound and a paint is pending.
        scene.dev_click(self.event(100))
        scene.dev_hover(self.event(x + 2, held=True))
        self.paint_pointer()
        pending = audio.scrub.pending
        scene.dev_hover(self.event(x + 3, held=True))
        scene.dev_release(self.event(x + 1))
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
        self.assertFalse(replay.paused)
        self.assertAlmostEqual(replay.timeline().elapsed(replay.player), replay.bar.seconds_at(x + 1))
        self.assert_opening_offsets(replay)
        self.key('Left')
        self.assertTrue(channels['music'].get_busy())
        self.assertFalse(channels['effect'].get_busy())
        scene.stop_cutscene_replay()
        self.assertEqual(backend.mixer.get_num_channels(), count)
        self.assertIs(backend.channels['music'].get_sound(), campaign)

    def assert_opening_offsets(self, replay):
        audio = replay.audio
        rate, bits, outputs = audio.mixer.get_init()
        for kind, bus in enumerate(('music', 'effect')):
            cue, began, duration = replay.player.playing[kind]
            self.assertEqual(cue, (25010, 27001)[kind])
            elapsed = replay.player.time - began
            self.assertTrue(0 < elapsed < duration)
            sample = audio.sample(audio.sample_key(cue, kind))
            offset = int(elapsed * rate) * (abs(bits) // 8) * outputs
            self.assertTrue(audio.channels[bus].get_sound().get_raw() == sample.get_raw()[offset:])
            self.assertIsNone(audio.channels[bus].get_queue())

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Prepared sounds required')
    def test_drag_respects_mute_and_close_cancels_the_sound_callback(self):
        scene = self.scene
        self.prepare_audio()
        for enabled, master in ((False, 10), (True, 0), (True, 10)):
            scene.sound_enabled = enabled
            scene.audio.set_volume_level('master', master)
            replay = self.play('opening')
            scene.pause_cutscene_replay(True)
            scene.dev_click(self.event(100))
            scene.dev_hover(self.event(120, held=True))
            self.paint_pointer()
            if enabled and master:
                pending = replay.audio.scrub.pending
                self.assertIsNotNone(pending)
            else:
                self.assertIsNone(replay.audio.scrub)
                self.assertFalse(any(c.get_busy() for c in replay.audio.channels.values()))
            self.key('space')
            self.assertIsNone(scene.cutscene_replay)
            self.assertIsNone(replay.audio.scrub)
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))

    @unittest.skipUnless((ASSET_DIR / 'audio/dos-sb/manifest.json').is_file(), 'Alternative soundtrack required')
    def test_switch_mid_drag_replaces_the_bank_and_focus_loss_stops_the_new_sound(self):
        scene = self.scene
        self.prepare_audio()
        replay = self.play()
        scene.dev_hover(self.event(80))
        scene.dev_click(self.event(80))
        scene.dev_hover(self.event(140, held=True))
        self.paint_pointer()
        old = replay.audio.scrub
        pending = old.pending
        self.assertIsNotNone(pending)
        with patch('pop2.window_controls.remember'):
            self.assertTrue(scene.change_music_source('dos-sb'))
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
        self.assertFalse(any(c.get_busy() for c in replay.audio.channels.values()))
        scene.dev_hover(self.event(150, held=True))
        self.paint_pointer()
        new = replay.audio.scrub
        self.assertIsNot(new, old)
        self.assertEqual(new.sound.timeline.source, 'dos-sb')
        self.assertAlmostEqual(new.motion.samples[0][1], replay.bar.seconds_at(140))
        pending = new.pending
        self.assertIsNotNone(pending)
        scene.pause_if_unfocused()
        self.assertTrue(replay.paused)
        self.assertFalse(replay.dragging)
        self.assertIsNone(replay.audio.scrub)
        self.assertNotIn(pending, scene.root.tk.call('after', 'info'))
        self.assertFalse(any(c.get_busy() for c in replay.audio.channels.values()))

    @unittest.skipUnless((ASSET_DIR / 'audio/dos-sb/manifest.json').is_file(), 'Alternative soundtrack required')
    def test_changed_soundtrack_retimes_a_paused_seek_and_discards_the_old_preview(self):
        scene = self.scene
        self.prepare_audio()
        replay = self.play()
        scene.pause_cutscene_replay(True)
        scene.dev_click(self.event(82))
        scene.dev_release(self.event(82))
        old = replay.bar.picture
        previous = replay.timeline()
        with patch('pop2.window_controls.remember'):
            self.assertTrue(scene.change_music_source('dos-sb'))
        self.assertTrue(replay.paused)
        self.assertEqual(replay.timeline().source, 'dos-sb')
        self.assertIsNot(replay.bar.picture, old)
        self.assertNotEqual(previous.duration, replay.timeline().duration)
        self.assertFalse(any(channel.get_busy() for channel in replay.audio.channels.values()))
        self.key('Escape')
        self.assertEqual(replay.player.music_source, 'dos-sb')
        self.assertTrue(replay.audio.channels['music'].get_busy())
        self.assertEqual(scene.audio.music_source, 'mac')
