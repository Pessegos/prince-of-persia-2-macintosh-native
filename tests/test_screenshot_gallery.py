import math
import os
from pathlib import Path
import random
import sys
from tempfile import TemporaryDirectory
from threading import Event, get_ident
import time
import traceback
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image, ImageOps

from pop2 import menu_theme, screenshot_gallery
from pop2.screenshot_gallery import EMBER, GalleryReads, ScreenshotGallery, burn, lava_rock, rim_shades, open_capture_folder, read_capture, scan_captures
from pop2.screenshots import ScreenshotSettings


class ScreenshotGalleryTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.galleries = []
        # Pictures and listings are kept between pages; each test starts without them.
        for cache in (screenshot_gallery.SHARED_READS, screenshot_gallery.LAST_SCANS):
            cache.clear()
            self.addCleanup(cache.clear)

    def gallery(self, folder=None):
        gallery = ScreenshotGallery(folder or self.folder)
        self.galleries.append(gallery)
        self.addCleanup(gallery.close)
        # A picture still being read (a confirmation reads ahead the one it will show)
        # would keep Windows from removing the folder after the test.
        self.addCleanup(self.drain, gallery)
        self.drain(gallery)
        return gallery

    def drain(self, gallery):
        deadline = time.monotonic() + 5
        while gallery.reads.pending:
            gallery.poll()
            if gallery.reads.pending and time.monotonic() >= deadline:
                self.fail(self.read_timeout(gallery.reads))
            time.sleep(0.001)
        gallery.poll()

    @staticmethod
    def read_timeout(reads):
        def queued(queue, key_index):
            with queue.mutex:
                return [item[key_index] for item in queue.queue]

        queues = (f'jobs={queued(reads.jobs, 2)!r}, thumbs={queued(reads.thumbs, 2)!r}, '
                  f'results={queued(reads.results, 0)!r}')
        frames = sys._current_frames()
        workers = []
        for worker in (reads.thread, *reads.thumb_threads):
            if worker is None:
                continue
            frame = frames.get(worker.ident)
            job = None
            cursor = frame
            while cursor is not None:
                if cursor.f_code is GalleryReads.work.__code__:
                    job = cursor.f_locals.get('key')
                    break
                cursor = cursor.f_back
            stack = ''.join(traceback.format_stack(frame, limit=8)) if frame else ''
            workers.append(f'{worker.name} #{worker.ident} alive={worker.is_alive()}, last job={job!r}\n{stack}')

        return '\n'.join((f'Gallery reads did not finish. Pending={reads.pending!r}; {queues}', *workers))

    def png(self, name='capture.png', color='red', size=(510, 384)):
        path = self.folder / name
        Image.new('RGB', size, color).save(path)
        return path

    @staticmethod
    def font():
        return SimpleNamespace(glyphs=dict.fromkeys(range(256)),
            text=lambda value, color='#eeeeee': Image.new('RGBA', (max(1, len(value)) * 8, 12), color))

    def test_scanning_is_newest_first_png_only_and_never_creates_a_folder(self):
        first = self.png('one.png')
        second = self.png('two.PNG')
        (self.folder / 'ignore.txt').write_text('Not a PNG')
        entries = scan_captures(self.folder)
        self.assertEqual({entry.path for entry in entries}, {first, second})
        self.assertEqual([entry.modified for entry in entries], sorted((item.modified for item in entries), reverse=True))
        missing = self.folder / 'missing'
        gallery = self.gallery(missing)
        self.assertEqual(gallery.entries, ())
        self.assertFalse(missing.exists())

    def test_reading_png_preserves_pixels_and_rejects_corrupt_or_oversized_files(self):
        path = self.png()
        entry, = scan_captures(self.folder)
        image, size = read_capture(entry)
        self.assertEqual(size, (510, 384))
        self.assertEqual(image.getpixel((100, 100)), (255, 0, 0))
        path.write_text('broken')
        with self.assertRaises(OSError):
            read_capture(entry)

    def test_reopening_the_page_shows_its_pictures_without_reading_them_again(self):
        # Each opening used to start with an empty page and read every PNG again.
        self.png('one.png', 'red')
        self.png('two.png', 'blue')
        source, font = Image.new('RGBA', (512, 384)), self.font()
        first = self.gallery()
        first.draw(source, font)
        self.drain(first)
        expected = first.draw(source, font).tobytes()
        first.close()
        with patch('pop2.screenshot_gallery.read_capture', side_effect=AssertionError('read again')):
            again = ScreenshotGallery(self.folder)
            self.addCleanup(again.close)
            self.assertEqual([entry.path.name for entry in again.entries],
                             [entry.path.name for entry in first.entries])   # before the folder is read again
            self.assertEqual(again.draw(source, font).tobytes(), expected)   # the first picture is already whole
            self.assertTrue(all(key in again.reads.cache for key in again.reads.wanted))
            self.drain(again)
            self.assertEqual(again.draw(source, font).tobytes(), expected)
        # A file that changes is read afresh.
        time.sleep(0.01)
        self.png('one.png', 'green', (512, 384))
        fresh = self.gallery()
        fresh.draw(source, font)
        self.drain(fresh)
        entry = next(entry for entry in fresh.entries if entry.path.name == 'one.png')
        self.assertEqual(fresh.reads.cache[fresh.image_key(entry, True)].value[1], (512, 384))

    def test_worker_runs_off_main_thread_and_close_does_not_wait_for_tk(self):
        reads = GalleryReads()
        self.addCleanup(reads.close)
        key = ('test', 1)
        reads.request(key, get_ident)
        deadline = time.monotonic() + 5
        while key not in reads.cache and time.monotonic() < deadline:
            reads.poll()
            time.sleep(0.001)
        self.assertNotEqual(reads.cache[key].value, get_ident())
        reads.close()
        self.assertIsNone(reads.request(('test', 2), lambda: self.fail('Closed worker ran a task')))

    def test_timeout_diagnostic_distinguishes_active_and_queued_reads(self):
        reads = GalleryReads()
        self.addCleanup(reads.close)
        started, release = Event(), Event()
        self.addCleanup(release.set)

        def wait_for_release():
            started.set()
            release.wait()

        reads.request(('image', 1), wait_for_release)
        self.assertTrue(started.wait(5))
        reads.request(('image', 2), lambda: None)
        diagnosis = self.read_timeout(reads)
        self.assertIn("jobs=[('image', 2)]", diagnosis)
        self.assertIn("alive=True, last job=('image', 1)", diagnosis)
        self.assertIn('wait_for_release', diagnosis)

    def test_hover_has_no_filesystem_reads_and_drawing_reuses_decoded_images(self):
        self.png()
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384), 'blue'), self.font()
        with patch('pop2.screenshot_gallery.read_capture', wraps=read_capture) as decode:
            gallery.draw(source, font)
            self.drain(gallery)
            ready = gallery.draw(source, font)
            self.assertEqual(decode.call_count, 2)
            with patch('pop2.screenshot_gallery.os.scandir', side_effect=AssertionError('Hover read disk')):
                for index in range(20):
                    gallery.hover(90, 55)
                    gallery.hover(130, 350)
                    gallery.draw(source, font)
            self.assertEqual(decode.call_count, 2)
        self.assertEqual(ready.size, source.size)
        self.assertEqual(source.getpixel((0, 0)), (0, 0, 255, 255))

    def test_filter_and_menu_checkboxes_are_independent_with_mouse_and_keyboard(self):
        gallery = self.gallery()
        self.assertFalse(gallery.include_ui or gallery.include_filter)
        gallery.focus = 3
        gallery.key('Tab')
        self.assertEqual(gallery.focus, 4)
        gallery.key('Tab')
        self.assertEqual(gallery.focus, 5)
        before = gallery.surface_state
        gallery.key('space')
        self.assertNotEqual(before, gallery.surface_state)
        self.assertEqual((gallery.include_ui, gallery.include_filter), (False, True))
        gallery.key('Tab', backwards=True)
        gallery.key('Return')
        self.assertEqual((gallery.include_ui, gallery.include_filter), (True, True))
        gallery.click(*gallery.INCLUDE_FILTER[:2])
        self.assertEqual((gallery.include_ui, gallery.include_filter), (True, False))
        gallery.click(*gallery.INCLUDE_UI[:2])
        self.assertEqual((gallery.include_ui, gallery.include_filter), (False, False))

    def test_gallery_navigation_scroll_is_smooth_and_does_not_delete_on_selection(self):
        for i in range(12):
            self.png(f'{i}.png', size=(20, 20))
        gallery = self.gallery()
        gallery.key('Next')
        self.assertEqual(gallery.selected, 6)
        gallery.key('Next')
        self.assertEqual(gallery.scroll, 0)
        gallery.animate(1 / 60)
        self.assertGreater(gallery.scroll, 0)
        self.assertLess(gallery.scroll, gallery.scroll_target)
        for _ in range(120):
            gallery.animate(1 / 60)
        self.assertAlmostEqual(gallery.scroll, gallery.scroll_target)
        self.assertEqual(len(list(self.folder.glob('*.png'))), 12)
        gallery.key('Delete')
        self.assertTrue(gallery.deleting)
        self.assertEqual(gallery.focus, 60)
        gallery.key('Return')
        self.assertFalse(gallery.deleting)
        self.assertEqual(len(list(self.folder.glob('*.png'))), 12)

    def test_delete_requires_confirmation_and_refuses_a_changed_file(self):
        path = self.png()
        gallery = self.gallery()
        gallery.key('Delete')
        gallery.key('Right')
        self.assertEqual(gallery.key('Return'), 'gallery_delete')
        path.write_text('Changed after the library opened')
        gallery.delete_capture()
        self.drain(gallery)
        self.assertTrue(path.exists())
        self.assertIn('Could not delete', gallery.error)
        gallery.key('Delete')
        gallery.delete_capture()
        self.drain(gallery)
        self.assertFalse(path.exists())

    def test_folder_picker_cancel_never_changes_destination_or_creates_paths(self):
        gallery = self.gallery()
        gallery.choose_folder()
        gallery.draft = str(self.folder / 'new' / 'nested')
        gallery.key('Escape')
        self.assertEqual(gallery.folder, self.folder)
        self.assertFalse(gallery.choosing)
        self.assertFalse((self.folder / 'new').exists())

    def test_confirmation_keeps_its_target_if_a_new_capture_arrives(self):
        original = self.png('original.png')
        gallery = self.gallery()
        gallery.key('Delete')
        new = self.png('new.png', color='blue')
        gallery.refresh(new)
        self.drain(gallery)
        self.assertEqual(gallery.entry.path, new)
        self.assertEqual(gallery.delete_target.path, original)
        gallery.delete_capture()
        self.drain(gallery)
        self.assertFalse(original.exists())
        self.assertTrue(new.exists())

    def test_thumbnail_queue_cannot_block_folder_or_delete_commands(self):
        reads = GalleryReads()
        self.addCleanup(reads.close)
        reads.thread = object()
        reads.pending.update(('image', i) for i in range(12))
        reads.request(('image', 13), lambda: None)
        self.assertNotIn(('image', 13), reads.pending)
        reads.request(('commit', 1), lambda: None, -20)
        self.assertIn(('commit', 1), reads.pending)

    def test_folder_scrollbar_never_navigates_or_scrolls_on_hover(self):
        for i in range(20):
            (self.folder / f'Folder {i:02}').mkdir()
        gallery = self.gallery()
        gallery.choose_folder()
        self.drain(gallery)
        gallery.hover(445, 275)
        self.assertEqual(gallery.folder_offset, 0)
        gallery.click(445, 275)
        self.assertGreater(gallery.folder_offset, 0)
        self.assertEqual(gallery.browsing, self.folder)
        gallery.wheel(-100)
        self.assertEqual(gallery.folder_offset, 0)

    def test_modal_cache_matches_fresh_draw_after_path_edits_and_folder_updates(self):
        self.png()
        gallery = self.gallery()
        gallery.choose_folder()
        self.drain(gallery)
        font, source = self.font(), Image.new('RGBA', (1434, 1080), '#0d1117')
        gallery.draw(source, font, visible=True)
        self.drain(gallery)
        gallery.draw(source, font, visible=True)
        gallery.edit_text('x', 'another folder')
        cached = gallery.draw(source, font, visible=True)
        gallery.modal_cache.clear()
        fresh = gallery.draw(source, font, visible=True)
        self.assertEqual(cached.tobytes(), fresh.tobytes())

    def test_explicit_folder_confirmation_creates_and_remembers_destination(self):
        gallery = self.gallery()
        gallery.include_ui = gallery.include_filter = True
        gallery.choose_folder()
        destination = self.folder / 'new' / 'screenshots'
        gallery.draft = str(destination)
        gallery.focus = 46
        self.assertEqual(gallery.activate(), 'gallery_folder')
        with patch.object(ScreenshotSettings, 'save', autospec=True) as save:
            gallery.commit_folder()
            self.drain(gallery)
        save.assert_called_once_with(ScreenshotSettings(destination.resolve(), gallery.scale, True, True))
        self.assertTrue(destination.is_dir())
        self.assertEqual(gallery.folder, destination.resolve())
        self.assertEqual(gallery.committed_folder, destination.resolve())
        self.assertFalse(gallery.choosing)

    def test_folder_failure_keeps_original_destination_and_inline_error(self):
        gallery = self.gallery()
        gallery.choose_folder()
        gallery.draft = str(self.folder / 'another')
        with patch.object(ScreenshotSettings, 'save', side_effect=PermissionError()):
            gallery.commit_folder()
            self.drain(gallery)
        self.assertEqual(gallery.folder, self.folder)
        self.assertTrue(gallery.choosing)
        self.assertIn('Could not use', gallery.folder_error)

    def test_folder_navigation_and_path_editing_include_selection_and_spaces(self):
        child = self.folder / 'My Screenshots'
        child.mkdir()
        gallery = self.gallery()
        gallery.choose_folder()
        self.drain(gallery)
        self.assertEqual(gallery.folders, (child,))
        gallery.focus = 1000
        gallery.activate()
        self.drain(gallery)
        self.assertEqual(gallery.browsing, child)
        gallery.focus = 40
        gallery.key('a', control=True)
        gallery.edit_text('', 'another folder')
        self.assertEqual(gallery.path_value(), child / 'another folder')
        gallery.focus = 43
        gallery.activate()
        self.assertEqual(gallery.browsing, self.folder)

    def test_controls_and_images_render_at_native_and_high_window_resolutions(self):
        self.png(size=(510, 384))
        gallery = self.gallery()
        font = self.font()
        gallery.draw(Image.new('RGBA', (512, 384)), font)
        self.drain(gallery)
        for visible, size in ((False, (512, 384)), (True, (1434, 1080)), (True, (800, 602)),
                              (True, (1920, 1080)), (True, (3440, 1440))):
            for state in ('library', 'folders', 'delete'):
                with self.subTest(size=size, state=state):
                    gallery.choosing = state == 'folders'
                    gallery.deleting = state == 'delete'
                    frame = gallery.draw(Image.new('RGBA', size), font, visible=visible)
                    self.assertEqual(frame.size, size)
                    self.assertLessEqual(len(gallery.text_cache), 256)
                    self.assertLessEqual(len(gallery.image_cache), 48)

    def test_wide_windows_get_a_wider_page_with_a_larger_picture(self):
        layout = ScreenshotGallery.wide_layout
        self.assertEqual(layout(1434, 1080), (0, 0.0))               # 4:3 keeps the classic page
        self.assertEqual(layout(1920, 1200), (0, 0.0))               # 16:10 is not wide enough
        self.assertEqual(layout(1024, 768, 512), (0, 0.0))
        self.assertEqual(layout(1920, 1080)[0], 172)
        spread, shift = layout(2560, 1080)                           # wider windows centre the 16:9 page
        self.assertEqual(spread, 172)
        self.assertAlmostEqual(2 * shift + 510 + spread, 2560 * 384 / 1080)

        picture = Image.frombytes('RGB', (510, 384), random.Random(7).randbytes(510 * 384 * 3))
        picture.save(self.folder / 'capture.png')
        gallery = self.gallery()
        classic = ScreenshotGallery
        self.assertEqual((gallery.PANEL, gallery.PREVIEW, gallery.DELETE, gallery.FOOTER, gallery.OPEN_FOLDER,
                          gallery.INCLUDE_UI, gallery.INCLUDE_FILTER, gallery.REFRESH),
                         (classic.PANEL, classic.PREVIEW, classic.DELETE, classic.FOOTER, classic.OPEN_FOLDER,
                          classic.INCLUDE_UI, classic.INCLUDE_FILTER, classic.REFRESH))
        self.addCleanup(menu_theme.use, menu_theme.current())
        menu_theme.use(menu_theme.NEUTRAL)
        font = self.font()
        for size in ((1920, 1080), (2560, 1080)):
            with self.subTest(size=size):
                gallery.deleting = False
                source = Image.new('RGBA', size, '#0d1117')
                gallery.draw(source, font, visible=True)
                self.drain(gallery)
                frame = gallery.draw(source, font, visible=True)
                left, top, right, bottom = gallery.PREVIEW
                self.assertGreater(right - left, 272)                # larger than the classic picture
                self.assertGreater(bottom - top, 188)
                self.assertLessEqual(bottom, gallery.LIST[3])
                self.assertAlmostEqual((right - left - 2) / (bottom - top - 2), 510 / 384, delta=0.05)
                # Twice the columns of thumbnails, and a list as much taller as the page.
                self.assertEqual(gallery.COLUMNS, 4)
                self.assertEqual(gallery.LIST[2] - gallery.LIST[0], 4 * 76)
                self.assertEqual(gallery.row_rect(3)[0], gallery.LIST[0] + 3 * 76)
                self.assertLess(gallery.LIST[2], left)
                self.assertEqual(gallery.PANEL[3] - ScreenshotGallery.PANEL[3], gallery.LIST[3] - ScreenshotGallery.LIST[3])
                # The capture's own pixels, enlarged without smoothing.
                inner = gallery.pixel_rect((left + 1, top + 1, right - 1, bottom - 1), size)
                fitted = ImageOps.contain(picture, (inner[2] - inner[0], inner[3] - inner[1]),
                                          method=Image.Resampling.NEAREST)
                x = inner[0] + (inner[2] - inner[0] - fitted.width) // 2
                y = inner[1] + (inner[3] - inner[1] - fitted.height) // 2
                self.assertEqual(frame.crop((x, y, x + fitted.width, y + fitted.height)).convert('RGB').tobytes(),
                                 fitted.tobytes())
                # Not stretched: one unit is as wide as it is tall.
                panel = gallery.pixel_rect(gallery.PANEL, size)
                self.assertAlmostEqual(panel[2] - panel[0], (472 + gallery.spread) * size[1] / 384, delta=1)
                self.assertEqual(frame.getpixel(panel[:2]), (133, 133, 133, 255))
                self.assertGreaterEqual(panel[0], 0)
                self.assertLess(panel[2], size[0])
                # The details and the delete button stay under the picture; the actions at the right edge.
                self.assertGreaterEqual(gallery.DELETE[1], bottom)
                self.assertLess(gallery.DELETE[3], gallery.FOOTER[0][1])
                self.assertEqual(gallery.DELETE[2], gallery.right)
                self.assertEqual(gallery.FOOTER[2][2], gallery.right)
                self.assertEqual(gallery.REFRESH[2], gallery.right)
                for index, rect in ((12, gallery.FOOTER[2]), (18, gallery.OPEN_FOLDER), (13, gallery.DELETE),
                                    (15, gallery.REFRESH), (4, gallery.INCLUDE_UI), (5, gallery.INCLUDE_FILTER),
                                    (10, gallery.FOOTER[0])):
                    self.assertEqual(gallery.hit(rect[0] + 2, rect[1] + 2), index)
                    self.assertEqual(gallery.hit(rect[2] - 2, rect[3] - 2), index)
                self.assertEqual(gallery.hit(40, 95), 100)
                # The dialogs are centred on the wide page and answer there.
                gallery.confirm_delete()
                confirmed = gallery.draw(source, font, visible=True)
                cancel, delete = gallery.CONFIRM_BUTTONS
                shift = gallery.dialog_shift
                self.assertEqual(shift, gallery.spread // 2)
                self.assertEqual(gallery.hit(cancel[0] + shift + 2, cancel[1] + 2), 60)
                self.assertEqual(gallery.hit(delete[2] + shift - 2, delete[1] + 2), 61)
                self.assertIsNone(gallery.hit(cancel[0] + 2, cancel[1] + 2))
                dialog = gallery.pixel_rect((80 + shift, 121, 432 + shift, 270), size)
                self.assertEqual(confirmed.getpixel(dialog[:2]), (133, 133, 133, 255))
                self.assertAlmostEqual(dialog[0] + dialog[2], panel[0] + panel[2], delta=2)

    def test_a_dropped_picture_burns_from_its_foot_without_blending(self):
        sprite = Image.new('RGBA', (60, 45), (0, 0, 255, 255))
        self.assertIs(burn(sprite, 0, 0, 3)[0], sprite)                  # not alight yet
        gone = []
        for step, burnt in enumerate((0.2, 0.5, 0.8, 1)):
            picture, sparks = burn(sprite, burnt, step, 3)
            alpha = picture.getchannel('A')
            self.assertEqual(set(alpha.getdata()) - {0, 255}, set())      # nothing fades: pixels are there or not
            gone.append(sum(1 for value in alpha.getdata() if not value))
            self.assertTrue(sparks)
            if burnt < 1:
                box = alpha.getbbox()
                self.assertEqual(box[1], 0)                               # the top is still there
                edge = {picture.getpixel((x, box[3] - 1))[:3] for x in range(60)
                        if alpha.getpixel((x, box[3] - 1))}
                self.assertIn(EMBER[0], edge)                             # the lowest row left is burning
                if burnt < 0.5:
                    self.assertEqual(picture.getpixel((30, 0)), (0, 0, 255, 255))   # the rest is still the picture
        self.assertEqual(gone, sorted(gone))
        self.assertEqual(gone[-1], 60 * 45)                               # burnt away entirely
        self.assertEqual(sprite.getpixel((30, 44)), (0, 0, 255, 255))     # the cached picture is untouched

    def test_the_lava_sits_in_a_rim_of_rock(self):
        pool = Image.new('L', (60, 40))
        pool.paste(255, (15, 12, 45, 24))
        shades = rim_shades('#001831')                                    # the palace page's background
        self.assertEqual(shades[0], (81, 58, 43))                         # its top lit by the lava
        self.assertTrue(shades[0][0] > shades[1][0] > 0)
        self.assertTrue(all(a <= b for shade in shades[2:] for a, b in zip(shade, (0, 24, 49))))   # the front darker
        rock = lava_rock(pool, shades)
        self.assertEqual(rock.size, pool.size)
        box = rock.getbbox()
        self.assertTrue(box[0] < 15 and box[1] < 12 and box[2] > 45 and box[3] > 26)   # all round, deeper in front
        self.assertGreater(box[3] - 24, 12 - box[1])
        colours = {pixel[:3] for pixel in rock.getdata() if pixel[3]}
        self.assertLessEqual(colours, set(shades))                        # a few hard shades, no outline
        self.assertEqual({pixel[3] for pixel in rock.getdata()}, {0, 255})

    def test_fixed_grid_hit_testing_and_navigation_keep_selection_visible(self):
        for i in range(40):
            self.png(f'{i}.png', size=(20, 20))
        gallery = self.gallery()
        self.assertEqual(gallery.COLUMNS, 2)
        self.assertEqual(gallery.hit(40, 95), 100)
        self.assertEqual(gallery.hit(120, 95), 101)
        self.assertEqual(gallery.hit(40, 160), 102)
        gallery.selected = 29
        gallery.ensure_visible(immediate=True)
        self.assertLessEqual(len(gallery.visible_indices), 12)
        self.assertIsNone(gallery.hit(250, 30))
        self.assertIsNone(gallery.hit(280, 30))
        self.assertEqual(gallery.selected, 29)
        self.assertLess(gallery.row_rect(29)[1], gallery.LIST[3])
        self.assertGreaterEqual(gallery.row_rect(29)[1], gallery.LIST[1])
        self.assertLessEqual(gallery.scroll, gallery.max_scroll)

    def test_scroll_surface_cache_matches_full_redraw_at_each_resolution(self):
        for i in range(16):
            self.png(f'{i}.png', color=(i * 15, 100, 200), size=(51, 38))
        gallery = self.gallery()
        font = self.font()
        for size, visible in (((512, 384), False), ((1434, 1080), True), ((1920, 1080), True)):
            source = Image.new('RGBA', size, '#0d1117')
            for offset in (0, 24, 108, 380, 12):
                gallery.scroll = min(offset, gallery.max_scroll)
                gallery.draw(source, font, visible=visible)
                self.drain(gallery)
                cached = gallery.draw(source, font, visible=visible)
                gallery.surface_cache.clear()
                fresh = gallery.draw(source, font, visible=visible)
                self.assertEqual(cached.tobytes(), fresh.tobytes(), (size, offset))

    def test_visible_thumbnails_do_not_thrash_the_preview_cache(self):
        for i in range(12):
            self.png(f'{i}.png', size=(51, 38))
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        with patch('pop2.screenshot_gallery.read_capture', wraps=read_capture) as decode:
            for _ in range(4):
                gallery.draw(source, font)
                self.drain(gallery)
            initial = decode.call_count
            self.assertGreater(initial, 6)
            for _ in range(3):
                gallery.scroll = gallery.max_scroll
                gallery.draw(source, font)
                self.drain(gallery)
                gallery.scroll = 0
                gallery.draw(source, font)
                self.drain(gallery)
            self.assertEqual(decode.call_count, 13)

    def test_thumbnail_decode_keeps_original_dimensions_and_fitted_previews_have_no_black_frame(self):
        self.png(size=(2040, 1536))
        entry, = scan_captures(self.folder)
        image, dimensions = read_capture(entry, (510, 384))
        self.assertEqual(image.size, (510, 384))
        self.assertEqual(dimensions, (2040, 1536))
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        gallery.draw(source, font)
        self.drain(gallery)
        frame = gallery.draw(source, font)
        self.assertEqual(frame.getpixel((203, 190)), (24, 24, 24, 255))
        self.assertEqual(frame.getpixel((324, 190)), (255, 0, 0, 255))

    def test_gallery_reduces_the_whole_rgb_grille_without_selecting_one_phosphor(self):
        # A three-pixel grille at the default capture scale used to make
        # every thumbnail green, and the large preview had coloured beats.
        path = self.folder / 'grille.png'
        row = bytes((255, 30, 30, 30, 255, 30, 30, 30, 255)) * 510
        original = Image.frombytes('RGB', (1530, 1152), row * 1152)
        original.save(path)
        before = path.read_bytes()
        entry, = scan_captures(self.folder)
        small, size = read_capture(entry, (510, 384))
        self.assertEqual(size, original.size)
        self.assertEqual(small.size, (510, 384))
        big, _ = read_capture(entry)
        for raw, bounds in ((small, (204, 144)), (big, (810, 558)), (big, (1087, 802)),
                            (big, (1350, 994)), (big, (1632, 1204))):
            with self.subTest(bounds=bounds):
                image = screenshot_gallery.fit_capture(raw, bounds)
                middle = image.crop((8, 8, image.width - 8, image.height - 8))
                for low, high in middle.getextrema():
                    self.assertGreaterEqual(low, 103)
                    self.assertLessEqual(high, 107)
        self.assertEqual(screenshot_gallery.fit_capture(big, big.size).tobytes(), original.tobytes())
        self.assertEqual(path.read_bytes(), before)
        # A two-column mask (and a different scale) needs a different
        # averaging kernel. The fractional result is neutral as well.
        pair = bytes((210, 0, 210, 0, 210, 0)) * 510
        image = Image.frombytes('RGB', (1020, 768), pair * 768)
        for bounds in ((810, 558), (1087, 802)):
            fitted = screenshot_gallery.fit_capture(image, bounds)
            middle = fitted.crop((8, 8, fitted.width - 8, fitted.height - 8))
            for low, high in middle.getextrema():
                self.assertGreaterEqual(low, 103)
                self.assertLessEqual(high, 107)

    def test_clean_native_enlargements_stay_pixel_sharp_at_fractional_sizes(self):
        frame = Image.frombytes('RGB', (510, 384), random.Random(72).randbytes(510 * 384 * 3))
        for k in (1, 2, 3, 4):
            large = frame.resize((510 * k, 384 * k), Image.Resampling.NEAREST)
            for bounds in ((1087, 802), (810, 558)):
                expected = ImageOps.contain(large, bounds, Image.Resampling.NEAREST)
                fitted = screenshot_gallery.fit_capture(large, bounds)
                self.assertEqual(fitted.tobytes(), expected.tobytes(), (k, bounds))
            if k > 1:
                self.assertTrue(screenshot_gallery.clean_enlargement(large))
                large.putpixel((0, 0), (1, 2, 3))
                self.assertFalse(screenshot_gallery.clean_enlargement(large))

    def test_preview_reader_prepares_the_native_and_visible_sizes_even_when_native_draws_first(self):
        self.png(size=(1530, 1152))
        gallery = self.gallery()
        gallery.prepare_preview_size((3440, 1440))
        target = gallery.preview_bounds
        thumb_target = gallery.thumb_bounds
        native = Image.new('RGBA', (512, 384))
        font = self.font()
        gallery.draw(native, font)
        self.drain(gallery)
        saved = gallery.reads.cache[gallery.image_key(gallery.entry)].value
        self.assertEqual(set(saved.fitted), {gallery.NATIVE_PREVIEW, target})
        small = gallery.reads.cache[gallery.image_key(gallery.entry, True)].value
        self.assertEqual(set(small.fitted), {gallery.NATIVE_THUMB, thumb_target})
        for size, picture in small.fitted.items():
            self.assertEqual(picture.tobytes(), screenshot_gallery.fit_capture(small.image, size).tobytes())
        with patch.object(screenshot_gallery, 'fit_capture', wraps=screenshot_gallery.fit_capture) as fitted:
            gallery.draw(native, font)
            gallery.draw(Image.new('RGBA', (3440, 1440)), font, visible=True)
        fitted.assert_not_called()

    def test_image_cache_budgets_and_obsolete_jobs(self):
        reads = GalleryReads()
        self.addCleanup(reads.close)
        for kind, count, quota in (('thumb', 80, 64), ('image', 5, 3)):
            for i in range(count):
                reads.results.put(((kind, i), SimpleNamespace(value=i, error='')))
            reads.poll()
            self.assertEqual(sum(key[0] == kind for key in reads.cache), quota)
        reads.wanted = frozenset()
        reads.request(('thumb', 'obsolete'), lambda: self.fail('Obsolete image decoded'))
        deadline = time.monotonic() + 5
        while reads.pending and time.monotonic() < deadline:
            reads.poll()
            time.sleep(0.001)
        self.assertFalse(reads.pending)
        self.assertNotIn(('thumb', 'obsolete'), reads.cache)

    def test_footer_label_alignment_in_classic_and_wide_layouts(self):
        self.addCleanup(menu_theme.use, menu_theme.current())
        menu_theme.use(menu_theme.NEUTRAL)
        gallery, font = self.gallery(), self.font()
        for size in ((510, 384), (1280, 720), (2560, 1440)):
            with self.subTest(size=size):
                frame = gallery.draw(Image.new('RGBA', size), font, visible=True)
                for rect in (*gallery.FOOTER, gallery.OPEN_FOLDER):
                    left, top, right, bottom = gallery.pixel_rect(rect, size)
                    interior = frame.crop((left + 1, top + 1, right, bottom))
                    ink = interior.convert('L').point(lambda value: 255 if value > 220 else 0).getbbox()
                    self.assertIsNotNone(ink)
                    self.assertAlmostEqual(ink[0] + ink[2], interior.width, delta=2)
                    offset = 0.5 if rect == gallery.FOOTER[0] else 1
                    center_y = round(((rect[1] + rect[3]) / 2 + offset) * size[1] / 384)
                    self.assertEqual(top + 1 + (ink[1] + ink[3]) // 2, center_y)

    def test_open_folder_is_explicit_async_and_does_not_change_destination(self):
        gallery = self.gallery()
        caller = get_ident()
        calls = []
        with patch('pop2.screenshot_gallery.open_capture_folder',
                   side_effect=lambda folder: calls.append((folder, get_ident()))), \
                patch.object(ScreenshotSettings, 'save') as save:
            gallery.hover(280, 310)
            self.assertEqual(calls, [])
            gallery.click(280, 310)
            self.drain(gallery)
            self.assertEqual(calls[0][0], self.folder)
            self.assertNotEqual(calls[0][1], caller)
            save.assert_not_called()
        self.assertEqual(gallery.folder, self.folder)
        self.assertEqual(gallery.status, 'Folder opened')
        with patch('pop2.screenshot_gallery.open_capture_folder', side_effect=OSError()):
            gallery.click(280, 310)
            self.drain(gallery)
        self.assertIn('Could not open', gallery.error)

    def test_lava_icon_replaces_placeholder_and_keeps_confirmation_safety(self):
        path = self.png()
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        frames = (Image.new('RGBA', (36, 10), '#ff8000'), Image.new('RGBA', (36, 10), '#ffff00'))
        with patch('pop2.screenshot_gallery.lava_delete_frames', return_value=frames):
            gallery.draw(source, font)
            self.drain(gallery)
            frame = gallery.draw(source, font)
        self.assertEqual(frame.getpixel((453, 286)), (255, 128, 0, 255))
        state = gallery.surface_state
        self.assertTrue(gallery.animation_running)
        self.assertTrue(gallery.animate(1 / 12))
        self.assertEqual(gallery.surface_state, state)
        frame = gallery.draw(source, font)
        self.assertEqual(frame.getpixel((453, 286)), (255, 255, 0, 255))
        self.assertLessEqual(len(gallery.icon_cache), 3)
        gallery.hover(453, 286)
        self.assertTrue(path.exists())
        gallery.click(453, 286)
        self.assertTrue(gallery.deleting)
        self.assertFalse(gallery.animation_running)
        self.assertFalse(gallery.animate(1))
        self.assertEqual(gallery.focus, 60)
        self.assertEqual(gallery.delete_target.path, path)
        gallery.key('Return')
        self.assertTrue(path.exists())

    def test_explorer_accepts_unicode_paths_and_never_creates_missing_folders(self):
        folder = self.folder / 'Grava\u00e7\u00f5es de Ecr\u00e3'
        with patch('pop2.screenshot_gallery.sys.platform', 'win32'), \
                patch('pop2.screenshot_gallery.os.startfile', create=True) as start:
            with self.assertRaises(NotADirectoryError):
                open_capture_folder(folder)
            self.assertFalse(folder.exists())
            start.assert_not_called()
            folder.mkdir()
            open_capture_folder(folder)
            start.assert_called_once_with(str(folder))

    def test_lava_frames_use_native_offsets_and_repeat_without_an_extra_hold(self):
        from pop2.lava import LavaPool
        from pop2.screenshot_gallery import lava_delete_frames
        from tests.test_lava import synthetic_tables

        pool = LavaPool(synthetic_tables(), enhanced=True)
        resources = {'SHAP': {shape: {'data': b'fake'} for shape in range(3616, 3622)}}
        records = []
        drawings = pool.drawings
        def record():
            result = drawings()
            records.append(result)
            return result
        lava_delete_frames.cache_clear()
        self.addCleanup(lava_delete_frames.cache_clear)
        with patch('pop2.caverns.cavern_assets', return_value=({'lava': pool.tables}, resources, {}, {})), \
                patch('pop2.lava.LavaPool', return_value=pool), \
                patch.object(pool, 'drawings', side_effect=record), \
                patch('pop2.render_opening.decode_shap', return_value=Image.new('RGBA', (5, 5), '#ff8000')):
            frames = lava_delete_frames()
        self.assertEqual(len(frames), 22)
        self.assertEqual(len({frame.size for frame in frames}), 1)
        for phase in range(22):
            pool.advance()
            self.assertEqual(drawings(), records[phase])
        self.assertIn((3616, 63, -12, False), records[0])

    def test_lava_stays_visible_and_animated_before_first_capture_and_after_last_delete(self):
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        frames = (Image.new('RGBA', (36, 10), '#ff8000'), Image.new('RGBA', (36, 10), '#ffff00'))
        with patch('pop2.screenshot_gallery.lava_delete_frames', return_value=frames):
            gallery.draw(source, font)
            self.drain(gallery)
        self.assertEqual(gallery.entries, ())
        self.assertTrue(gallery.animation_running)
        self.assertEqual(gallery.draw(source, font).getpixel((453, 286)), (255, 128, 0, 255))
        gallery.animate(1 / 12)
        self.assertEqual(gallery.draw(source, font).getpixel((453, 286)), (255, 255, 0, 255))
        gallery.click(453, 286)
        self.assertFalse(gallery.deleting)
        self.assertIsNone(gallery.delete_key)
        path = self.png()
        gallery.refresh(path)
        self.drain(gallery)
        gallery.click(453, 286)
        gallery.delete_capture()
        self.drain(gallery)
        self.assertFalse(path.exists())
        self.assertEqual(gallery.entries, ())
        self.assertTrue(gallery.animation_running)
        gallery.animate(1 / 12)
        self.assertEqual(gallery.draw(source, font).getpixel((453, 286)), (255, 128, 0, 255))

    def test_drag_threshold_cancel_and_drop_elsewhere_never_delete(self):
        path = self.png()
        gallery = self.gallery()
        self.assertTrue(gallery.begin_drag(70, 100))
        self.assertFalse(gallery.move_drag(72, 100))
        gallery.release_drag(72, 100)
        self.assertFalse(gallery.deleting)
        self.assertTrue(gallery.begin_drag(70, 100))
        self.assertTrue(gallery.move_drag(300, 200))
        gallery.release_drag(300, 200)
        self.assertFalse(gallery.deleting)
        self.assertTrue(path.exists())
        gallery.begin_drag(70, 100)
        gallery.move_drag(453, 286)
        self.assertEqual(gallery.key('Escape'), 'changed')
        self.assertFalse(gallery.overlay_active)
        self.assertIsNone(gallery.drag_target)
        self.assertFalse(gallery.deleting)
        self.assertFalse(gallery.begin_drag(250, 150))

    def test_held_and_sinking_pictures_are_in_front_of_the_far_lava_and_go_under_its_near_half(self):
        self.png(color='blue')
        gallery = self.gallery()
        font = self.font()
        with patch('pop2.screenshot_gallery.lava_delete_frames',
                   return_value=(Image.new('RGBA', (36, 10), '#ff8000'),)):
            gallery.draw(Image.new('RGBA', (512, 384)), font)
            self.drain(gallery)
        for size, visible in (((512, 384), False), ((1434, 1080), True), ((1920, 1080), True)):
            gallery.burn_seconds = None
            source = Image.new('RGBA', size)
            gallery.draw(source, font, visible=visible)   # lays the page out for this picture
            # The lava's middle: (453, 286) on the classic page, at the wide page's right edge.
            x, y = gallery.DELETE[0] + 21, gallery.DELETE[1] + 12
            gallery.begin_drag(70, 100)
            gallery.move_drag(x, y)
            if visible:
                pixel = gallery.pixel_rect((x, y, x, y), size)[:2]
            else:
                pixel = x, y
            self.assertEqual(gallery.draw(source, font, visible=visible).getpixel(pixel), (0, 0, 255, 255))
            self.assertEqual(gallery.draw(source, font, visible=visible).getpixel(pixel), (0, 0, 255, 255))
            gallery.cancel_drag()
            gallery.burn_seconds = gallery.BURN_SECONDS / 2   # sinking into the lava, alight
            gallery.burn_image = gallery.reads.cache[gallery.image_key(gallery.entry, True)].value[0]
            gallery.burn_target = gallery.entry

            def at(unit_y):
                return gallery.pixel_rect((x, unit_y, x, unit_y), size)[:2] if visible else (x, unit_y)
            frame = gallery.draw(source, font, visible=visible)
            entry = gallery.DELETE[1] + gallery.BURN_ENTRY
            self.assertEqual(frame.getpixel(at(entry + 2)), (255, 128, 0, 255))   # the near lava, in front
            far = frame.getpixel(at(entry - 6))                                  # the far lava, behind it
            self.assertNotEqual(far, (255, 128, 0, 255))
            self.assertIn(far[:3], {(0, 0, 255), (0, 0, 85), *EMBER})              # the picture, charred or alight

    def test_darkening_through_a_table_matches_compositing_black_over_the_page(self):
        # The page under a dialog, and the game's picture under the page, are darkened by
        # a table when opaque: compositing took 25 ms at 3440x1440.
        random.seed(5)
        opaque = Image.effect_noise((300, 200), 90).convert('RGB').convert('RGBA')
        opaque.paste((250, 20, 140, 255), (40, 30, 120, 90))
        clear = opaque.copy()
        clear.putalpha(Image.effect_noise((300, 200), 90))   # alpha of every level
        for image in (opaque, clear):
            for alpha in (150, 140, 96, 1, 255):   # the pages', the saves dialog's, others
                expected = Image.alpha_composite(image, Image.new('RGBA', image.size, (0, 0, 0, alpha)))
                self.assertEqual(menu_theme.dimmed(image, alpha).tobytes(), expected.tobytes(), alpha)

    def test_confirmed_deletion_lists_at_once_and_reads_ahead_the_next_picture(self):
        # The page was drawn again for the deletion, for the folder's listing, then for the next
        # picture once it was read, all while the dropped picture burned.
        paths = [self.png(f'{index}.png', ('red', 'green', 'blue')[index]) for index in range(3)]
        for index, path in enumerate(paths):   # written in the same instant, they could share a time
            os.utime(path, ns=(1_700_000_000_000_000_000 + index * 10**9,) * 2)
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        gallery.draw(source, font)
        self.drain(gallery)
        newest = gallery.entries[0]
        self.assertEqual(newest.path, paths[2])
        following = gallery.entries[1]
        self.assertIsNone(gallery.reads.cache.get(gallery.image_key(following)))
        gallery.confirm_delete(newest)
        key = gallery.image_key(following)
        self.assertTrue(key in gallery.reads.pending or key in gallery.reads.cache)
        self.assertIn(key, gallery.reads.wanted)
        revision = gallery.art_revision
        self.drain(gallery)
        gallery.draw(source, font)
        self.assertEqual(gallery.art_revision, revision)   # the page under the dialog does not show it
        self.assertIsNotNone(gallery.reads.cache.get(key))
        gallery.delete_capture()
        deadline = time.monotonic() + 5
        while gallery.deleting and time.monotonic() < deadline:
            gallery.poll()
            time.sleep(0.001)
        self.assertFalse(paths[2].exists())
        listed = gallery.entries
        self.assertEqual([entry.path for entry in listed], [paths[1], paths[0]])
        self.assertEqual(gallery.entry, following)
        self.drain(gallery)   # the folder's own listing brings nothing new
        self.assertIs(gallery.entries, listed)
        self.assertEqual(gallery.entry, following)

    def test_a_page_s_first_frame_is_its_later_ones_in_every_theme(self):
        # The spider's fur was laid over the delete button's ground in the first frame
        # only: every later one draws the button over the sign.
        self.png()
        gallery = self.gallery()
        source, font = Image.new('RGBA', (1434, 1080), '#0d1117'), self.font()
        self.addCleanup(menu_theme.use, None)
        for theme in menu_theme.THEMES.values():
            menu_theme.use(theme)
            with self.subTest(theme=theme.name):
                gallery.draw(source, font, visible=True)
                self.drain(gallery)
                gallery.surface_cache.clear()
                first = gallery.draw(source, font, visible=True).tobytes()
                self.assertEqual(gallery.draw(source, font, visible=True).tobytes(), first)

    def test_a_burning_picture_moves_36_times_a_second_and_its_fire_on_the_game_s_steps(self):
        # In the game's steps alone the picture's fall to the lava was five places; at the
        # window's rate (60) it was too fluid beside the game. Three frames to each step.
        self.assertEqual(ScreenshotGallery.BURN_FPS, 36)
        self.png()
        gallery = self.gallery()
        gallery.burn_seconds, gallery.burn_target = 0.0, gallery.entry
        gallery.burn_image = Image.effect_noise((40, 30), 60).convert('RGBA')
        frames = []
        while gallery.burn_seconds is not None and len(frames) < 100:
            frames.append(gallery.animate(1 / 60))
        self.assertFalse(gallery.animation_running)   # no lava frames in this test
        self.assertEqual(sum(frames), 36)             # the 35 after the first and the burn's end
        source, font = Image.new('RGBA', (1434, 1080)), self.font()
        drawn = {}
        # Two moments in one frame, then the next frames, of two of the fire's steps.
        for seconds in (0.0835, 0.11, 0.14, 0.50, 0.53):
            gallery.burn_seconds, gallery.burn_image = seconds, Image.effect_noise((40, 30), 60).convert('RGBA')
            gallery.draw(source, font, visible=True)
            page = gallery.draw(source, font, visible=True)
            drawn[seconds] = gallery.held_rect, page.crop(gallery.held_rect).tobytes()
        gallery.burn_seconds = None
        self.assertEqual([math.floor(seconds * 12) for seconds in drawn], [1, 1, 1, 6, 6])
        self.assertEqual(drawn[0.0835], drawn[0.11])          # the same frame
        self.assertNotEqual(drawn[0.11][0], drawn[0.14][0])   # falling within one of the fire's steps
        self.assertNotEqual(drawn[0.50][0], drawn[0.53][0])   # and sinking

    def test_a_burn_s_clock_starts_with_its_first_frame(self):
        # The frame that closes the confirmation is the page's costliest; counting the time it
        # took to show cut the picture's first place above the lava to a glimpse.
        self.png()
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        gallery.draw(source, font)
        self.drain(gallery)
        gallery.begin_drag(70, 100)
        gallery.move_drag(453, 286)
        gallery.release_drag(453, 286)
        gallery.delete_capture()
        self.drain(gallery)
        self.assertEqual(gallery.burn_seconds, 0)
        self.assertTrue(gallery.animate(0.2))         # the time before its first frame does not count
        self.assertEqual(gallery.burn_seconds, 0)
        self.assertEqual(gallery.next_change(), 0)    # that frame is drawn at once
        gallery.draw(source, font, visible=True)
        gallery.animate(0.2)                          # nor more than a frame of the time it took
        self.assertAlmostEqual(gallery.burn_seconds, 1 / 60)
        gallery.animate(0.05)                         # then the burn keeps the clock
        self.assertAlmostEqual(gallery.burn_seconds, 1 / 60 + 0.05)
        # The window next looks at the burn's next frame, or at the lava's if sooner.
        fps = gallery.BURN_FPS
        self.assertTrue(0 < gallery.next_change() <= (math.floor(gallery.burn_seconds * fps) + 1) / fps
                        - gallery.burn_seconds + 1e-9)

    def test_dropping_confirms_original_capture_and_burns_only_after_success(self):
        original = self.png('original.png')
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        gallery.draw(source, font)
        self.drain(gallery)
        gallery.begin_drag(70, 100)
        gallery.move_drag(453, 286)
        gallery.release_drag(453, 286)
        self.assertTrue(gallery.deleting)
        self.assertEqual(gallery.focus, 60)
        self.assertTrue(original.exists())
        self.assertIsNone(gallery.burn_seconds)
        new = self.png('new.png', 'blue')
        gallery.refresh(new)
        self.drain(gallery)
        self.assertEqual(gallery.entry.path, new)
        self.assertEqual(gallery.delete_target.path, original)
        gallery.focus = 61
        self.assertEqual(gallery.activate(), 'gallery_delete')
        gallery.delete_capture()
        self.drain(gallery)
        self.assertFalse(original.exists())
        self.assertTrue(new.exists())
        self.assertEqual(gallery.burn_seconds, 0)
        self.assertEqual(gallery.burn_target.path, original)
        self.assertEqual(gallery.burn_image.getpixel((0, 0)), (255, 0, 0))
        for size, visible in (((512, 384), False), ((1434, 1080), True), ((1920, 1080), True)):
            canvas = Image.new('RGBA', size)
            cached = gallery.draw(canvas, font, visible=visible)
            gallery.surface_cache.clear()
            self.assertEqual(cached.tobytes(), gallery.draw(canvas, font, visible=visible).tobytes())
        # The fire's sound is asked for once, six video frames before the picture alights.
        steps = []
        while gallery.burn_seconds is not None and gallery.burn_seconds < gallery.BURN_LANDING + 0.2:
            gallery.animate(1 / 60)
            steps.append(gallery.burn_cue)
            if gallery.burn_cue:
                landing = gallery.burn_seconds
                gallery.burn_cue = False
        self.assertEqual(steps.count(True), 1)
        alight = next(n / 12 for n in range(13) if gallery.burn_landed(n / 12))
        self.assertAlmostEqual(landing, alight - 0.1, delta=1 / 60 + 1e-6)
        self.assertFalse(gallery.burn_landed(landing))   # not yet on the step it lands
        gallery.animate(gallery.BURN_SECONDS + 0.01)
        self.assertIsNone(gallery.burn_seconds)
        self.assertFalse(gallery.burn_cue)
        self.assertFalse(gallery.overlay_active)

    def test_drop_cancel_and_changed_file_do_not_start_burning(self):
        path = self.png()
        gallery = self.gallery()
        for fail in (False, True):
            gallery.begin_drag(70, 100)
            gallery.move_drag(453, 286)
            gallery.release_drag(453, 286)
            if fail:
                path.write_text('Changed after drag started')
                gallery.delete_capture()
                self.drain(gallery)
                self.assertIn('Could not delete', gallery.error)
            else:
                gallery.key('Return')
                self.assertFalse(gallery.delete_from_drop)
            self.assertTrue(path.exists())
            self.assertIsNone(gallery.burn_seconds)

    def test_lava_control_is_borderless_and_highlight_clears_after_pointer_leaves(self):
        self.png()
        gallery = self.gallery()
        source, font = Image.new('RGBA', (512, 384)), self.font()
        frames = (Image.new('RGBA', (36, 10), '#ff8000'),)
        with patch('pop2.screenshot_gallery.lava_delete_frames', return_value=frames):
            gallery.draw(source, font)
            self.drain(gallery)
        idle = gallery.draw(source, font)
        self.assertEqual(idle.getpixel((432, 274)), (24, 24, 24, 255))
        gallery.hover(453, 286)
        hovered = gallery.draw(source, font)
        self.assertEqual(hovered.getpixel((432, 274)), (43, 29, 27, 255))
        gallery.hover(-1, -1)
        self.assertEqual(gallery.focus, 13)
        self.assertEqual(gallery.draw(source, font).getpixel((432, 274)), (24, 24, 24, 255))
        gallery.focus = 100
        gallery.key('Tab')
        self.assertEqual(gallery.focus, 13)
        self.assertEqual(gallery.draw(source, font).getpixel((432, 274)), (43, 29, 27, 255))
        gallery.click(453, 286)
        self.assertTrue(gallery.deleting)
        self.assertEqual(gallery.focus, 60)


if __name__ == '__main__':
    unittest.main()
