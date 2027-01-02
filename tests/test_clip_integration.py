"""Exercise the clip panel with actual local pictures and synthetic input."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import ImageChops

from pop2.clip_video import Clip, clean_frame, encoder
from pop2.ghost_pictures import ReplayPictures
from pop2.paths import ASSET_DIR
from tests.test_hall_integration import HallWindow


class ClipWindowTests(HallWindow, unittest.TestCase):
    def wait_for_exports(self):
        scene = self.scene
        deadline = time.monotonic() + 25
        channel = scene.video_exports.channel
        while scene.video_exports.pending and time.monotonic() < deadline:
            time.sleep(.025)
            if scene.video_timer:
                scene.root.after_cancel(scene.video_timer)
            scene.poll_video_exports()
        self.assertFalse(scene.video_exports.pending)
        if channel:
            self.assertEqual(channel.process.wait(timeout=10), 0)

    def open(self):
        from tests.test_terrain import RooftopSceneTests

        scene = self.scene
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        RooftopSceneTests.tick(self)
        scene.horizontal_key(None, 1, True)
        RooftopSceneTests.tick(self, 38)
        self.key('r')
        page = scene.game_menu.hall_page.speed
        viewer = page.ghost.viewer
        self.addCleanup(viewer.close)
        viewer.seek(23)
        scene.redraw_menu()
        return page, viewer

    def test_drag_preview_both_handles_and_cancel_return_to_the_same_position(self):
        page, viewer = self.open()
        self.key('space')
        self.key('e')
        panel = viewer.panel
        self.assertEqual((panel.start, panel.stop), (0, viewer.total))
        for preview in panel.previews.values():
            if preview.job:
                preview.job.result(timeout=10)
        panel.poll(page)
        self.scene.redraw_menu()
        from pop2.window_controls import VISIBLE_VIEWPORT, paste_replay_previews

        source = self.scene.native_viewport.crop(VISIBLE_VIEWPORT)
        enlarged = source.resize((1530, 1152))
        with patch.object(self.scene, 'display_filter', 'original'):
            patches = paste_replay_previews(self.scene, source, enlarged)
        for key, (picture, x, y) in zip(('replay_preview', 'replay_preview_end'), patches):
            rect, thumbnail = source.info[key]
            self.assertEqual(picture.size, (510, 366))
            self.assertEqual((x, y), (3 * rect[0], 3 * rect[1]))
            actual = enlarged.crop(tuple(3 * edge for edge in rect))
            expected = thumbnail.fit(picture.size)
            self.assertEqual(actual.tobytes(), expected.tobytes())
        self.assertIn('Export clip', self.labels())
        for begin, end, edge in ((48, 152, 'start'), (464, 360, 'stop')):
            event = SimpleNamespace(num=1, state=0x100)
            with patch.object(self.scene, 'dev_pointer', return_value=(begin, 243)):
                self.scene.dev_click(event)
            self.assertTrue(viewer.dragging)
            with patch.object(self.scene, 'dev_pointer', return_value=(end, 243)):
                self.scene.dev_hover(event)
            self.scene.dev_release(event)
            self.assertFalse(viewer.dragging)
            self.assertEqual(panel.edge, edge)
        self.assertEqual((panel.start, panel.stop), (viewer.total // 4, round(viewer.total * .75)))
        self.click('preview_clip')
        self.assertTrue(panel.play)
        self.assertFalse(viewer.playing)
        self.key('Escape')
        self.assertIsNone(panel.play)
        self.click('reset_trim')
        self.assertEqual((panel.start, panel.stop), (0, viewer.total))
        self.click('save_clip')
        self.assertIn('Export video', self.labels())
        with patch('tkinter.filedialog.asksaveasfilename', return_value=''):
            self.click('save_video')
        self.assertFalse(self.scene.video_exports.jobs)
        self.key('Escape')
        self.assertIs(viewer.panel, panel)
        self.key('Escape')
        self.assertIsNone(viewer.panel)
        self.assertFalse(viewer.playing)
        self.assertEqual(viewer.position, 23)
        self.key('Escape')
        self.assertTrue(self.scene.death.prompt_visible)

    def test_held_handle_finishes_loading_before_release_and_escape_cancels_the_drag(self):
        page, viewer = self.open()
        self.key('e')
        panel = viewer.panel
        for preview in panel.previews.values():
            if preview.job:
                preview.job.result(timeout=10)
        panel.poll(page)
        self.scene.redraw_menu()
        if viewer.pending:
            viewer.pending()
            viewer.pending = None
        panel.drag(48, begin=True)
        with patch.object(self.scene.root, 'after') as schedule:
            with patch.object(self.scene, 'dev_pointer', return_value=(137, 243)):
                self.scene.dev_hover(SimpleNamespace(num=1, state=0x100))
            callback = next(call.args[1] for call in schedule.call_args_list
                            if getattr(call.args[1], '__name__', '') == 'next_picture')
        preview = panel.previews['start']
        if preview.job:
            preview.job.result(timeout=10)
        callback()
        self.assertTrue(viewer.dragging)
        self.assertEqual(preview.shown.tick, panel.start)
        self.assertIsNotNone(preview.cache[preview.shown.sample])
        self.key('Escape')
        self.assertFalse(viewer.dragging)
        self.assertIsNone(viewer.panel)
        self.assertTrue(viewer.playing)

    def test_slow_initial_render_does_not_consume_the_preview(self):
        page, viewer = self.open()
        self.key('e')
        panel = viewer.panel
        panel.start_preview(page)
        self.assertIsNone(panel.play.started)
        self.assertTrue(panel.poll(page))
        self.assertEqual(panel.play.reader.tick, panel.start)
        self.scene.redraw_menu()
        with patch('pop2.clip_menu.time.perf_counter', return_value=panel.play.started + .25):
            self.assertTrue(panel.poll(page))
        self.assertEqual(panel.play.reader.tick, panel.start + 15)
        with patch('pop2.clip_menu.time.perf_counter', return_value=panel.play.started + viewer.total / 60 + 1):
            self.assertTrue(panel.poll(page))
        self.assertIsNone(panel.play)
        self.assertEqual(page.focus, 'preview_clip')
        self.assertEqual(viewer.position, 23)

    def test_controller_only_tools_and_export_without_ffmpeg(self):
        page, viewer = self.open()
        self.click('highlights')
        self.pad('dpdown', 'dpdown', 'a', 'dpdown', 'a')
        panel = viewer.panel
        self.assertEqual(page.focus, 'preview_clip')
        self.pad('dpdown', 'dpdown', 'dpdown', 'dpright')
        self.assertEqual((page.focus, panel.start), ('start', 5))
        self.pad('dpdown', 'dpleft')
        self.assertEqual(panel.stop, viewer.total - 5)
        self.pad('dpdown', 'dpdown', 'dpdown')
        self.assertEqual(page.focus, 'save_clip')
        path = self.path.with_name('clip.avi')
        with patch('pop2.video_menu.encoder', return_value=None), \
                patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)) as choose:
            self.pad('a', 'a')
        self.assertEqual(choose.call_args.kwargs['defaultextension'], '.avi')
        self.wait_for_exports()
        self.assertIn('Play video', self.labels())
        self.assertIn('Saved', self.labels())
        self.assertIsNone(self.scene.screenshot_toast)
        self.assertIsNone(self.scene.screenshot_toast_after_id)
        with path.open('rb') as stream:
            self.assertEqual(stream.read(4), b'RIFF')
        self.pad('b', 'b', 'b', 'b', 'b')
        self.assertIsNone(viewer.panel)
        self.assertTrue(viewer.playing)
        self.assertEqual(viewer.position, 23)

    def test_cancel_during_export_and_reject_nonvideo_destination(self):
        page, viewer = self.open()
        self.key('e')
        with patch('pop2.video_menu.encoder', return_value=None):
            self.click('save_clip')
        panel = viewer.panel
        path = self.path.with_suffix('.sav')
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
            self.click('save_video')
        self.assertFalse(path.exists())
        self.assertFalse(self.scene.video_exports.jobs)
        path = path.with_suffix('.avi')
        path.write_bytes(b'earlier export')
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
            self.click('save_video')
        self.click('pause_video')
        self.assertIn('Resume', self.labels())
        self.click('cancel_video')
        self.assertEqual(page.focus, 'keep')
        self.key('Escape')
        self.assertTrue(panel.videos.job.paused)
        self.click('cancel_video')
        self.click('discard')
        self.wait_for_exports()
        self.assertEqual(panel.videos.job.label, 'Cancelled')
        self.assertIsNone(self.scene.screenshot_toast)
        self.assertEqual(path.read_bytes(), b'earlier export')
        self.assertIs(viewer.panel, panel)

    def test_options_keep_primary_choose_full_and_restore_the_exact_trim(self):
        from pop2.clip_settings import LABELS, Settings

        page, viewer = self.open()
        self.key('e')
        trim = viewer.panel
        trim.set_edge('start', 10)
        trim.set_edge('stop', viewer.total - 5)
        with patch('pop2.video_menu.encoder', return_value='ffmpeg'), \
                patch('pop2.video_menu.installed_sources', return_value=tuple(LABELS)):
            self.click('save_clip')
        panel = viewer.panel
        self.assertEqual((panel.start, panel.stop), (10, viewer.total - 5))
        self.assertTrue({'MP4', 'Macintosh'} <= self.labels())
        self.assertEqual(panel.settings.tracks, ('mac',))
        self.assertNotIn('format', panel.controls)
        self.assertNotIn('format', panel.cycles)
        self.click('range')
        self.assertEqual((panel.start, panel.stop), (0, viewer.total))
        self.assertNotIn('format', panel.controls)
        original_size = panel.estimated_size
        with patch('pop2.video_menu.Footage.recording', side_effect=AssertionError('Rescanned the same range')):
            self.click('scale')
            self.assertEqual(panel.settings.scale, 6)
            self.assertGreater(panel.estimated_size, original_size)
            self.key('Return', flags=1)
            self.assertEqual(panel.settings.scale, 4)
            self.assertEqual(panel.estimated_size, original_size)
        self.click('quality')
        self.key('Left')
        self.click('encoder')
        self.click('audio')
        self.click('all_tracks')
        self.click('main_dos-mt32')
        self.assertEqual(panel.settings.tracks[0], 'dos-mt32')
        self.click('solo')
        self.click('dos-mt32')
        self.assertEqual(panel.settings.tracks, ('dos-mt32',))
        self.click('main_mac')
        self.key('Escape')
        self.assertEqual(panel.settings, Settings(4, 'High', 'CPU', ('mac', 'dos-mt32')))
        self.assertEqual(page.focus, 'audio')
        self.click('range')
        self.assertFalse(panel.full)
        self.assertNotIn('format', panel.controls)
        self.assertIn('audio', panel.controls)
        self.key('Escape')
        self.assertIs(viewer.panel, trim)
        self.assertEqual((trim.start, trim.stop), (10, viewer.total - 5))
        self.assertEqual(Settings.read(self.path), Settings())  # no export yet
        with patch('pop2.video_menu.encoder', return_value='ffmpeg'), \
                patch('pop2.video_menu.installed_sources', return_value=tuple(LABELS)):
            self.click('save_clip')
            self.assertEqual(viewer.panel.settings, panel.settings)

    def test_export_format_follows_ffmpeg_and_only_accepts_its_own_extension(self):
        from pop2.clip_settings import Settings

        _, viewer = self.open()
        self.key('e')
        for binary, suffix, other in (('ffmpeg', '.mp4', '.avi'), (None, '.avi', '.mp4')):
            with patch('pop2.video_menu.encoder', return_value=binary), \
                    patch('pop2.video_menu.installed_sources', return_value=('effects',)):
                self.click('save_clip')
            panel = viewer.panel
            self.assertNotIn('format', panel.controls)
            self.assertNotIn('format', panel.cycles)
            self.assertIn(suffix[1:].upper(), self.labels())
            self.assertEqual(panel.settings.tracks, ('effects',))
            if binary:
                self.assertIn('Effects only', self.labels())
            else:
                self.assertIn('FFmpeg unavailable. Saving as AVI.', self.labels())
                self.assertEqual(set(panel.controls), {'ambience', 'back', 'exports', 'save_video'})
            wrong = self.path.with_suffix(other)
            with patch('tkinter.filedialog.asksaveasfilename', return_value=str(wrong)) as choose:
                self.click('save_video')
            self.assertEqual(choose.call_args.kwargs['defaultextension'], suffix)
            expected = '*' + suffix
            if sys.platform.startswith('linux'):
                expected += ' *.[mM][pP]4' if binary else ' *.[aA][vV][iI]'
            self.assertEqual([mask for _, mask in choose.call_args.kwargs['filetypes']], [expected])
            self.assertIn(f'Choose a file ending in {suffix}', self.labels())
            self.assertFalse(self.scene.video_exports.jobs)
            self.key('Escape')
        self.assertEqual(Settings.read(self.path).tracks, ('mac',))

    def test_story_range_follows_the_open_perspective_not_the_cutscene_switch(self):
        from pop2.cutscenes import CHAPTER_BY_KEY
        from pop2.speedrun_hud import timer_text
        from pop2.video_menu import estimate

        page, viewer = self.open()
        viewer.cutscenes = False
        self.key('e')
        trim = viewer.panel
        trim.set_edge('start', 10)
        trim.set_edge('stop', viewer.total - 5)
        for ending, ambience in ((False, True), (True, False)):
            cues = [(5, CHAPTER_BY_KEY['tower'])]
            if ending:
                cues.append((viewer.total, CHAPTER_BY_KEY['happy']))
            viewer.stories[viewer.track] = cues
            with patch('pop2.video_menu.encoder', return_value='ffmpeg'):
                self.click('save_clip')
            panel = viewer.panel
            self.click('range')
            self.assertTrue(panel.full)
            self.assertFalse(panel.story)
            gameplay = panel.estimated_size
            self.assertIn(estimate(gameplay), self.labels())
            self.click('range')
            self.assertNotIn('format', panel.controls)
            self.assertEqual((panel.start, panel.stop), (0, viewer.total))
            with patch('pop2.video_menu.timer_text', wraps=timer_text) as text:
                labels = self.labels()
            movie = panel.estimated_size
            self.assertGreater(movie, gameplay)
            self.assertIn(estimate(movie), labels)
            label = '4 scenes' if ending else '2 scenes'
            self.assertEqual(text.call_args.args[1], 'Full + story    ' + label)
            self.assertIn('Intro, story, ending and credits.' if ending else 'Intro and scenes reached so far.',
                          labels)
            self.assertEqual([chapter.key for chapter in panel.chapters],
                             ['intro', 'tower', 'happy', 'credits'] if ending else ['intro', 'tower'])
            self.assertEqual(viewer.stories[viewer.track], cues)
            self.click('range')
            self.assertEqual((panel.start, panel.stop), (10, viewer.total - 5))
            self.assertNotIn(estimate(movie), self.labels())
            self.key('Return', flags=1)
            self.click('ambience')
            with patch.object(panel.videos.queue, 'submit') as submit, patch.object(panel, 'show_exports'):
                self.assertTrue(panel.export(page, self.path.with_name('story.mp4')))
            clip = submit.call_args.args[0]
            self.assertEqual(clip.story, 'victory' if ending else 'run')
            self.assertIs(clip.ambience, ambience)
            self.assertIsNone(viewer.ambience)
            self.assertFalse(viewer.cutscenes)
            self.key('Escape')
            self.assertIs(viewer.panel, trim)
        viewer.stories.clear()
        with patch('pop2.video_menu.encoder', return_value='ffmpeg'):
            self.click('save_clip')
        self.click('range')
        self.click('range')
        self.assertFalse(viewer.panel.full)
        self.assertNotIn('format', viewer.panel.controls)

    def test_video_filter_cycles_independently_of_display_and_avi(self):
        from pop2.clip_settings import Settings

        page, viewer = self.open()
        self.key('e')
        with patch.object(self.scene, 'display_filter', 'crt_arcade'), \
                patch('pop2.video_menu.encoder', return_value='ffmpeg'):
            self.click('save_clip')
            panel = viewer.panel
            self.assertEqual(panel.settings.filter, 'original')
            self.assertTrue({'Filter', 'Original'} <= self.labels())
            self.click('filter')
            self.assertIn('CRT Macintosh', self.labels())
            self.key('Return', flags=1)
            self.assertEqual(panel.settings.filter, 'original')
            self.pad('dpright', 'dpright')
            self.assertEqual(panel.settings.filter, 'crt_arcade')
            self.key('Left')
            self.assertEqual(panel.settings.filter, 'crt_mac')
            self.key('Escape')
            with patch('pop2.video_menu.encoder', return_value=None):
                self.click('save_clip')
            self.assertNotIn('filter', viewer.panel.controls)
            self.assertTrue({'AVI', '512 x 384'} <= self.labels())
            self.key('Escape')
            self.click('save_clip')
            self.assertIn('MP4', self.labels())
            self.assertEqual(viewer.panel.settings.filter, 'crt_mac')
            self.assertEqual(self.scene.display_filter, 'crt_arcade')
        self.assertEqual(Settings.read(self.path), Settings())

    def test_video_ambience_is_local_to_the_trim_and_each_queued_video(self):
        page, viewer = self.open()
        active = self.scene.cave_ambience_enabled
        self.key('a', 0x20000)
        self.assertIs(viewer.ambience, True)
        self.key('e')
        trim = viewer.panel
        with patch('pop2.video_menu.encoder', return_value='ffmpeg'):
            self.click('save_clip')
        panel = viewer.panel
        self.assertTrue({'Ambient Effects', 'On'} <= self.labels())
        boxes = panel.controls
        self.assertLess(boxes['filter'][3], boxes['ambience'][1])
        self.assertLess(boxes['ambience'][3], boxes['quality'][1])
        self.assertLess(boxes['audio'][3], 256)
        with patch.object(self.scene, 'dev_pointer', return_value=(240, boxes['ambience'][1] + 8)):
            self.scene.dev_click(SimpleNamespace(num=3))
        self.assertIn('As recorded', self.labels())
        self.key('Return', flags=1)
        self.assertIn('Off', self.labels())
        self.assertIs(trim.ambience, False)
        with patch.object(panel.videos.queue, 'submit') as submit, patch.object(panel, 'show_exports'):
            self.click('range')
            self.assertTrue(panel.export(page, self.path.with_name('run.mp4')))
            self.click('range')
            self.click('ambience')
            self.assertIsNone(trim.ambience)
            self.assertTrue(panel.export(page, self.path.with_name('cut.mp4')))
            self.pad('dpright')
            self.assertIs(trim.ambience, True)
            self.key('Escape')
            with patch('pop2.video_menu.encoder', return_value=None):
                self.click('save_clip')
            panel = viewer.panel
            self.assertTrue({'AVI', 'Ambient Effects', 'On'} <= self.labels())
            self.key('a', 0x20000)
            self.assertIn('Off', self.labels())
            with patch.object(panel, 'show_exports'):
                self.assertTrue(panel.export(page, self.path.with_name('cut.avi')))
        clips = [call.args[0] for call in submit.call_args_list]
        self.assertEqual([(c.full, c.ambience) for c in clips], [(True, False), (False, None), (False, False)])
        self.key('Escape')
        self.assertIs(viewer.panel, trim)
        self.assertIs(trim.ambience, False)
        with patch('pop2.video_menu.encoder', return_value=None):
            self.click('save_clip')
        self.assertTrue({'AVI', 'Off'} <= self.labels())
        self.key('Escape')
        self.key('Escape')
        self.assertIs(viewer.ambience, True)
        self.assertIs(self.scene.cave_ambience_enabled, active)
        self.key('e')
        self.assertIs(viewer.panel.ambience, True)

    def test_clip_ambience_invalidates_both_endpoints_and_restarts_the_same_preview_tick(self):
        page, viewer = self.open()
        self.key('e')
        trim = viewer.panel
        before = {key: preview.reader for key, preview in trim.previews.items()}
        self.click('save_clip')
        self.click('ambience')
        self.key('Escape')
        for preview in trim.previews.values():
            # Finish any outstanding request from the previous mode, then the new one.
            for _ in range(2):
                if preview.job:
                    preview.job.result(timeout=10)
                trim.poll(page)
        for key, tick in (('start', trim.start), ('stop', trim.stop - 1)):
            preview = trim.previews[key]
            self.assertIsNot(before[key], preview.reader)
            self.assertIs(preview.reader.ambience, True)
            self.assertEqual(preview.shown.tick, tick)
            expected = ReplayPictures(trim.track, viewer.resources, ambience=True)
            expected.position = tick
            self.assertEqual(preview.cache[preview.shown.sample].frame.tobytes(), expected.picture()[0].tobytes())
        with patch.object(viewer, 'sound'), patch('pop2.clip_menu.preview_sound') as mix:
            self.click('preview_clip')
            self.assertIs(mix.call_args.args[-1], True)
            trim.play.reader.position = 15
            self.key('a', 0x20000)
            self.assertIs(trim.play.reader.ambience, False)
            self.assertEqual(viewer.notice, 'Ambient Effects   Off')
            self.assertEqual(trim.play.first, 15)
            self.assertEqual(mix.call_args.args[1:3], (15, trim.stop))
            self.assertIs(mix.call_args.args[-1], False)
            mix.return_value.stop.assert_called_once()
            self.key('Escape')
        self.assertIs(viewer.panel, trim)
        self.key('Escape')
        self.assertIsNone(viewer.ambience)
        self.assertFalse(viewer.notice)
        self.assertEqual(viewer.position, 23)

    def test_video_hints_explain_crt_colour_without_changing_the_preset(self):
        from pop2.clip_settings import Settings

        page, viewer = self.open()
        self.key('e')
        with patch('pop2.video_menu.encoder', return_value='ffmpeg'):
            self.click('save_clip')
        panel = viewer.panel
        panel.filters.update(shader_aperture=('CRT Aperture', ''), shader_royale=('CRT Royale', ''))
        custom = 'slang:' + 'a' * 64
        panel.filters[custom] = ('Custom', '')
        crts = ('crt_mac', 'crt_arcade', 'shader_aperture', 'shader_royale')
        for key in crts:
            with self.subTest(key=key):
                self.click('filter')
                self.assertEqual((panel.settings.filter, panel.settings.quality), (key, 'High'))
                self.assertTrue(any('Maximum' in s and 'CRT colours' in s for s in self.labels()))
        self.key('Right')
        self.assertIn('Your shader from Display settings.', self.labels())
        self.key('Right')
        self.assertIn('Clean pixels. Sharp looks the same here.', self.labels())
        self.click('quality')
        self.assertIn('Best fidelity. Subtle gains over High.', self.labels())
        self.key('Down')
        self.assertEqual(page.focus, 'encoder')
        self.assertIn('Tries 4:4:4 first, even on the CPU.', self.labels())
        for key in (*crts, custom):
            with self.subTest(maximum=key):
                self.click('filter')
                if key in crts:
                    self.assertTrue(any('4:4:4' in s for s in self.labels()))
                    self.assertFalse(any('Try Maximum' in s for s in self.labels()))
                self.key('Down')
                self.key('Down')
                self.assertEqual(page.focus, 'quality')
                self.assertEqual((panel.settings.filter, panel.settings.quality), (key, 'Maximum'))
                hint = ('Recommended for fine CRT colours.' if key in crts
                        else 'Preserves fine colour detail.')
                self.assertIn(hint, self.labels())
        self.click('quality')
        self.assertIn('Smaller files. May take longer.', self.labels())
        self.click('filter')
        self.click('filter')
        self.assertTrue(any('Try Maximum' in s for s in self.labels()))
        self.assertEqual(panel.settings.quality, 'Compact')
        self.click('quality')
        self.assertIn('Recommended for sharing and YouTube.', self.labels())
        self.assertEqual(Settings.read(self.path), Settings())

    @unittest.skipUnless(os.getenv('TEST_SLANG_RUNTIME') and os.getenv('TEST_SLANG_ROOT') and encoder()
                         and shutil.which('ffprobe'), 'Supply the local Slang runtime, presets and FFmpeg')
    def test_royale_444_job_keeps_filter_after_leaving_and_resuming_the_game(self):
        from pop2.clip_settings import Settings
        from pop2.slang import installation
        from pop2.slang.session import enable

        scene = self.scene
        with patch.dict(os.environ, POP2_SLANG_RUNTIME=os.environ['TEST_SLANG_RUNTIME'],
                        POP2_SLANG_ROOT=os.environ['TEST_SLANG_ROOT']):
            # The scene was created before the test selected its preset tree.
            scene.shader_installation = installation()
            enable(scene, {})
            self.addCleanup(scene.shaders.close)
            page, viewer = self.open()
            self.key('e')
            self.click('save_clip')
            self.click('filter')
            self.key('Left')
            self.key('Left')
            self.assertIn('CRT Royale', self.labels())
            self.click('quality')
            self.click('scale')
            self.key('Right')
            self.click('encoder')
            path = self.path.with_name('royale.mp4')
            with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
                self.click('save_video')
            saved = Settings.read(self.path)
            self.assertEqual(saved, Settings(2, 'Maximum', 'CPU', filter='shader_royale'))
            job = viewer.panel.videos.job
            self.assertEqual(job.filter_name, 'CRT Royale')
            self.click('pause_video')
            for _ in range(4):
                self.key('Escape')
            self.assertTrue(scene.death.prompt_visible)
            self.assertIsNone(scene.shaders.active)
            scene.video_exports.pause(job)
            self.key('space')
            self.wait_for_exports()
            self.assertTrue(job.saved, job.label)
            self.assertIn('4:4:4', job.encoder)
            stream = json.loads(subprocess.check_output(
                ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)], timeout=25))['streams'][0]
            self.assertEqual((stream['width'], stream['height'], stream['pix_fmt']), (1024, 768, 'yuv444p'))
            self.assertEqual(stream['color_space'], 'bt709')
            self.assertEqual(stream['color_range'], 'tv')
            scene.open_hall_of_fame()
            self.click('replays')
            self.click('exports')
            self.assertTrue({'CRT Royale', job.encoder} <= self.labels())

    @unittest.skipUnless(os.getenv('TEST_SLANG_RUNTIME') and encoder(), 'Supply a local Slang runtime and FFmpeg')
    def test_custom_filter_rechecks_dependencies_before_encoding_and_keeps_the_queue_alive(self):
        from pop2.clip_settings import Settings
        from pop2.slang.preset import snapshot
        from tests.test_slang_worker import PASS, SHADER

        _, viewer = self.open()
        folder = self.path.parent / 'Custom CRT'
        folder.mkdir()
        preset = folder / 'Custom.slangp'
        preset.write_text(PASS, encoding='utf-8')
        shader = folder / 'pass.slang'
        shader.write_text(SHADER, encoding='utf-8')
        with snapshot(folder, preset) as spec:
            accepted = spec.fingerprint
        options = Settings(2, 'High', 'CPU', filter='slang:' + accepted)
        clip = Clip(viewer.track, viewer.resources, 0, 20, settings=options, shader_path=str(preset))
        queue = self.scene.video_exports
        target = folder / 'old.mp4'
        target.write_bytes(b'keep this video')
        with patch.dict(os.environ, POP2_SLANG_RUNTIME=os.environ['TEST_SLANG_RUNTIME']):
            shader.write_text(SHADER + '\n// changed\n', encoding='utf-8')
            changed = queue.submit(clip, target)
            # A second, still matching preset can use the same local approval.
            copy = folder / 'second'
            copy.mkdir()
            shutil.copyfile(preset, copy / preset.name)
            (copy / shader.name).write_text(SHADER, encoding='utf-8')
            valid = Clip(viewer.track, viewer.resources, 0, 20, settings=options, shader_path=str(copy / preset.name))
            ok = queue.submit(valid, folder / 'new.mp4')
            self.wait_for_exports()
            self.assertEqual(changed.status, 'shader_changed')
            self.assertEqual(target.read_bytes(), b'keep this video')
            self.assertTrue(ok.saved, ok.label)
            self.assertIn('4:2:0', ok.encoder)
            shader.unlink()
            missing = queue.submit(clip, target)
            self.wait_for_exports()
            self.assertEqual(missing.status, 'shader_changed')
            self.assertEqual(target.read_bytes(), b'keep this video')
            self.assertFalse(list(folder.glob('.pop2-clip-*')))

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Imported game audio required')
    @unittest.skipUnless(encoder() and shutil.which('ffprobe'), 'MP4 encoder and probe required')
    def test_full_mp4_uses_the_main_track_and_the_entire_open_replay(self):
        from pop2.clip_settings import Settings

        page, viewer = self.open()
        self.key('e')
        trim = viewer.panel
        trim.set_edge('start', 10)
        trim.set_edge('stop', viewer.total - 5)
        self.click('save_clip')
        self.click('range')
        self.click('scale')
        self.click('scale')
        self.click('encoder')
        self.click('audio')
        self.assertEqual(page.focus, 'mac')
        self.click('effects')
        self.click('back')
        path = self.path.with_name('uma corrida.mp4')
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
            self.click('save_video')
        self.assertEqual(viewer.panel.section, 'exports')
        self.assertEqual(Settings.read(self.path), Settings(2, 'High', 'CPU', ('mac', 'effects')))
        self.wait_for_exports()
        self.assertTrue(viewer.panel.videos.job.saved)
        streams = json.loads(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_streams', '-of', 'json', str(path)], timeout=25))['streams']
        self.assertEqual([s['tags']['handler_name'] for s in streams[1:]], ['Macintosh', 'Effects only'])
        self.assertEqual([s['disposition']['default'] for s in streams[1:]], [1, 0])
        self.assertEqual(streams[0]['width'], 1024)
        for stream in streams:
            self.assertAlmostEqual(float(stream['duration']), viewer.total / 60, delta=.002)
        self.key('Escape')
        self.key('Escape')
        self.assertIs(viewer.panel, trim)
        self.assertEqual((trim.start, trim.stop), (10, viewer.total - 5))

    def test_leave_replay_reopen_in_library_and_resume_while_playing(self):
        scene = self.scene
        page, viewer = self.open()
        self.key('e')
        with patch('pop2.video_menu.encoder', return_value=None):
            self.click('save_clip')
        path = self.path.with_name('clipe de teste.avi')
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
            self.click('save_video')
        self.click('pause_video')
        job = viewer.panel.videos.job
        for _ in range(4):
            self.key('Escape')
        self.assertTrue(scene.death.prompt_visible)
        self.assertIsNone(scene.game_menu)
        self.assertTrue(job.paused)
        scene.open_hall_of_fame()
        self.click('replays')
        self.click('exports')
        self.assertIs(scene.game_menu.hall_page.library.videos.job, job)
        self.assertIn('Resume', self.labels())
        self.click('pause_video')
        for _ in range(3):
            self.key('Escape')
        self.assertIsNone(scene.game_menu)
        self.key('space')
        self.wait_for_exports()
        self.assertTrue(job.saved)
        self.assertTrue(path.is_file())
        self.assertEqual(job.byte_count, path.stat().st_size)
        self.assertEqual(scene.screenshot_toast, 'Video saved')
        timer = scene.screenshot_toast_after_id
        scene.open_hall_of_fame()
        self.click('replays')
        self.assertEqual(scene.screenshot_toast, 'Video saved')
        self.click('exports')
        self.assertIsNone(scene.screenshot_toast)
        self.assertNotIn(timer, scene._pending_timers())
        with patch('pop2.video_history.open_video') as play:
            self.click('play_video')
            play.assert_called_once_with(path)
        with patch('pop2.screenshot_gallery.open_capture_folder') as folder:
            self.click('folder')
            folder.assert_called_once_with(path.parent)
        self.key('Escape')
        self.assertIsNone(scene.screenshot_toast)

    def test_exports_dismisses_only_the_result_on_screen(self):
        from pop2.video_jobs import Job

        scene = self.scene
        self.open()
        self.key('e')
        self.click('save_clip')
        queue = scene.video_exports
        # A destination can be reused. Even in the same poll these are separate results.
        path = self.path.with_suffix('.mp4')
        older = Job(1, path, 60, 4, 'failed')
        newer = Job(2, path, 60, 4, 'saved', 100)
        queue.jobs[:] = [newer, older]
        self.click('exports')
        with patch.object(queue, 'poll', return_value=[older, newer]):
            scene.poll_video_exports()
        self.assertIn('Saved', self.labels())
        self.assertEqual(scene.screenshot_toast, 'Video export failed')
        self.click('older')
        self.assertIn('Export failed', self.labels())
        self.assertIsNone(scene.screenshot_toast)
        self.click('newer')
        self.assertIsNone(scene.screenshot_toast)
        scene.show_screenshot_toast('test.png')
        self.click('older')
        self.assertEqual(scene.screenshot_toast, 'Saved screenshot as test.png')

    def test_return_to_launcher_releases_the_video_saved_notice(self):
        scene = self.scene
        scene.show_toast('Video export cancelled')
        first = scene.screenshot_toast_after_id
        scene.clear_screenshot_toast()
        self.assertNotIn(first, scene._pending_timers())
        scene.show_toast('Video saved')
        timer = scene.screenshot_toast_after_id
        self.assertIn(timer, scene._pending_timers())
        with patch.object(scene, 'run', side_effect=scene.exit_game):
            scene.run_from_launcher()
        self.assertTrue(scene.root.winfo_exists())
        self.assertIsNone(scene.screenshot_toast_after_id)
        self.assertNotIn(timer, scene._pending_timers())

    def test_exit_prompt_can_return_to_the_game_then_finish_a_paused_job(self):
        scene = self.scene
        self.open()
        self.key('e')
        with patch('pop2.video_menu.encoder', return_value=None):
            self.click('save_clip')
        path = self.path.with_suffix('.avi')
        with patch('tkinter.filedialog.asksaveasfilename', return_value=str(path)):
            self.click('save_video')
        self.click('pause_video')
        queue = scene.video_exports
        channel = queue.channel
        with patch('tkinter.messagebox.askyesnocancel', side_effect=[None, True]), \
                patch.object(scene.root, 'destroy') as leave:
            scene.exit_game()
            leave.assert_not_called()
            self.assertTrue(queue.pending[0].paused)
            scene.exit_game()
            leave.assert_called_once_with()
        self.assertIsNone(queue.channel)
        self.assertEqual(channel.process.wait(timeout=20), 0)
        self.assertTrue(path.is_file())

    def test_uncovered_picture_and_real_health_strip(self):
        page, viewer = self.open()
        reader = ReplayPictures(viewer.track, viewer.resources)
        frame = clean_frame(reader, 20)
        self.assertEqual(frame.size, (512, 384))
        field = frame.crop((1, 0, 511, 365))
        self.assertIsNone(ImageChops.difference(field, reader.result[0].convert('RGB')).getbbox())
        self.assertIsNotNone(frame.crop((0, 365, 65, 384)).getbbox())
        self.assertIsNone(frame.crop((65, 365, 447, 384)).getbbox())

    def test_full_story_keeps_both_live_meters_after_the_recording_round_trip(self):
        from pop2 import ghost_files
        from pop2.clip_passages import expand
        from pop2.ghost_track import Track

        scene = self.scene
        scene.load_level(1)
        scene.jump_to_room(9, row=1, x=286, facing=0)
        scene.recording = track = Track()
        scene.combat.player.max_life = 12
        scene.combat.player.life = 1
        boxes = ((0, 365, 151, 384), (361, 365, 512, 384))
        expected = {}
        for i, opponent in enumerate((scene.combat.health_opponent(),
                                      SimpleNamespace(state=SimpleNamespace(actor_type=7), life=5),
                                      SimpleNamespace(state=SimpleNamespace(actor_type=2), life=12), None)):
            scene.combat.world_frame = i
            with patch.object(scene.combat, 'health_opponent', return_value=opponent):
                scene.render()
            image = scene.screenshot_viewport.convert('RGB')
            self.assertEqual(bool(image.crop(boxes[1]).getbbox()), i != 3)
            expected[track.ticks] = [image.crop(box).tobytes() for box in boxes]
            track.record(scene, 5)
        raw = ghost_files.encode(track, bytes(32), scene.resources)
        recorded = ghost_files.decode(raw, bytes(32), scene.resources)
        clip = Clip(recorded, scene.resources, 0, recorded.ticks, full=True, story='run')
        movie = expand(clip, None, None)
        reader = ReplayPictures(movie.track, movie.resources)
        for tick in (15, 5, 10, 0):
            image = clean_frame(reader, tick)
            self.assertEqual([image.crop(box).tobytes() for box in boxes], expected[tick])

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Imported game audio required')
    def test_clip_bank_covers_the_playable_digitised_effects_and_omits_songs(self):
        from pop2.audio import AudioEngine
        from pop2.clip_audio import Effects

        engine = AudioEngine(playback=object())
        bank = Effects(engine.directory)
        cues = [cue for cue in engine.mac_effects if type(cue) is int]
        self.assertIn(23, cues)
        self.assertIn(281, cues)
        for cue in cues:
            sample = bank.get(cue)
            self.assertIsNotNone(sample, cue)
            if sample.loop:
                first, last = sample.loop
                self.assertTrue(0 <= first < last <= len(sample.frames), cue)
        self.assertFalse(bank.missing)
        with patch('pop2.clip_audio.wave.open', side_effect=AssertionError('unexpected song')):
            for cue in engine.mac_music:
                if type(cue) is int:
                    self.assertIsNone(bank.get(cue))

    @unittest.skipUnless((ASSET_DIR / 'audio/manifest.json').is_file(), 'Imported game audio required')
    @unittest.skipUnless(encoder() and shutil.which('ffprobe'), 'MP4 encoder and probe required')
    def test_mp4_has_game_ticks_and_an_effect_at_the_impact(self):
        from pop2.audio import AudioEngine
        from pop2.clip_audio import SAMPLES
        from pop2.ghost_sound import MIXED, START
        from tests.test_audio import TimedPlayback
        from tests.test_rebirth import RebirthSceneTests

        scene = self.scene
        scene.audio = AudioEngine(playback=object())
        scene.audio.playback = TimedPlayback(scene.audio.cues)
        scene.load_level(4)
        scene.jump_to_room(15, row=2, x=85, facing=1)
        scene.combat.player.life = 1
        RebirthSceneTests.tick(self)
        scene.horizontal_key(None, 1, True)
        for _ in range(250):
            if scene.death.prompt_visible:
                break
            RebirthSceneTests.tick(self)
        self.key('r')
        viewer = scene.game_menu.hall_page.speed.ghost.viewer
        self.addCleanup(viewer.close)
        path = Path(self.path).with_name('impact.mp4')
        self.assertFalse(Clip(viewer.track, scene.resources, 0, viewer.total).export(path))
        details = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries',
                                           'stream=codec_name,duration', '-of', 'csv=p=0', str(path)],
                                          text=True, timeout=20)
        streams = dict(line.split(',') for line in details.splitlines() if ',' in line)
        self.assertEqual(set(streams), {'h264', 'aac'})
        for length in streams.values():
            self.assertAlmostEqual(float(length), viewer.total / 60, delta=.002)
        samples = subprocess.check_output([encoder(), '-loglevel', 'error', '-i', str(path), '-f', 's16le',
                                           '-ac', '1', '-ar', '44100', '-'], timeout=20)
        # The pose can settle in silence for more than half a second after
        # impact. Check the actual impact interval, not the end of the file.
        part = viewer.track.levels[4]
        index = next(i for i, events in part.stage.sounds if (START, 13, MIXED) in events)
        first = part.ends[index - 1] * SAMPLES * 2
        impact = samples[first:first + SAMPLES * 12]
        self.assertGreater(max(abs(i) for i in memoryview(impact).cast('h')), 100)
