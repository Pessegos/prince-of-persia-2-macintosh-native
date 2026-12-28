"""The moving parts of level 14's menu frames (menu_theme.frame_motion) and the
window's items that show them over a page (frame_motion_view)."""

import os
import tkinter as tk
import unittest
from types import SimpleNamespace
from unittest import mock

import numpy
from PIL import Image, ImageTk

from pop2 import menu_theme
from pop2.frame_motion_view import FrameMotionView, native_axes, part_picture, scaled_axes
from pop2.game_ui import VISIBLE_VIEWPORT, fit_viewport
from pop2.window_controls import nearest_axes, viewport_source


class Waits:
    """A random source that gives these waits in turn."""

    def __init__(self, *waits):
        self.waits = list(waits)

    def randint(self, low, high):
        wait = self.waits.pop(0)
        assert low <= wait <= high
        return wait


def noise(size, seed, clear=0.0):
    """A picture of random colours; ``clear``: the share of its pixels left transparent."""
    rng = numpy.random.default_rng(seed)
    pixels = rng.integers(0, 256, (size[1], size[0], 4), dtype=numpy.uint8)
    pixels[..., 3] = numpy.where(rng.random((size[1], size[0])) < clear, 0, 255)
    return Image.fromarray(pixels, 'RGBA')


class FrameMotionTests(unittest.TestCase):
    def test_composed_page_repaints_on_change_and_can_stop_during_the_tick(self):
        root, canvas = mock.Mock(), mock.Mock()
        view = FrameMotionView(root, canvas)
        motion = mock.Mock()
        motion.step.side_effect = [False, True, True]
        repaint = mock.Mock()
        axes = ((0, numpy.arange(5)), (0, numpy.arange(4)))
        view.show(motion, axes, repaint=repaint)
        view.tick()
        repaint.assert_not_called()
        view.tick()
        repaint.assert_called_once_with()
        self.assertFalse(view.items)
        self.assertIsNotNone(view.after_id)
        repaint.side_effect = view.hide
        view.tick()
        self.assertIsNone(view.after_id)
        self.assertIsNone(view.repaint)
        motion.parts.assert_not_called()
        self.assertEqual(root.after.call_count, 3)  # Initial tick and two reschedules.
        canvas.create_image.assert_not_called()

    def test_a_part_shows_each_frame_for_its_ticks_then_waits(self):
        small, large = Image.new('RGBA', (3, 3)), Image.new('RGBA', (5, 5))
        motion = menu_theme.FrameMotion([menu_theme._Cycle(10, 20, [(0, 0, small, 1), (-1, -1, large, 2)], 2,
                                                           (40, 79), Waits(40, 79))])
        seen = []
        for _tick in range(46):
            changed = motion.step()
            seen.append((changed, motion.parts()[0]))
        self.assertEqual(seen[:5], [(False, None), (True, (10, 20, small)), (True, (9, 19, large)),
                                    (False, (9, 19, large)), (True, None)])
        self.assertEqual(seen[5:44], [(False, None)] * 39)          # a wait of 40 ticks
        self.assertEqual(seen[44], (True, (10, 20, small)))

    def test_frames_without_moving_parts(self):
        for name in ('chess', 'spider', 'palace', 'escher-narrow', 'neutral'):
            self.assertIsNone(menu_theme.frame_motion(name, (388, 304)))

    def test_crystal_glints_come_and_go_in_their_places(self):
        if menu_theme._crystal_glints() is None:
            self.skipTest('the imported level 14 is not available')
        width, height = 388, 304
        motion = menu_theme.frame_motion('crystal', (width, height))
        self.assertIs(menu_theme.frame_motion('crystal', (width, height)), motion)   # it goes on as it was
        glints = menu_theme._crystal_glints()
        widths = [glints[record].width for record in menu_theme._CRYSTAL_GLINTS]
        self.assertEqual(widths, [11, 13, 15, 13, 11])          # each glint grows and shrinks
        shown = [[] for _part in motion.cycles]
        for tick in range(400):
            motion.step()
            for part, laid in enumerate(motion.parts()):
                if laid is not None:
                    x, y, picture = laid
                    shown[part].append((tick, x + picture.width // 2, y + picture.height // 2, picture.width))
        centres = [{(x, y) for _tick, x, y, _width in part} for part in shown]
        self.assertTrue(all(len(places) == 1 for places in centres))     # each in its own place
        places = [next(iter(places)) for places in centres]
        self.assertEqual([y for _x, y in places[:3]], [4, 4, 4])           # three along the top
        self.assertEqual(places[3][0], 4)                                    # one on each upright
        self.assertEqual(places[6][0], width - 11)
        self.assertEqual([y for _x, y in places[4:6]], [height - 11] * 2)   # two along the foot
        for part in shown:
            ticks = [tick for tick, *_rest in part]
            runs = [ticks[i:i + 5] for i in range(0, len(ticks), 5)]
            self.assertTrue(all(run == list(range(run[0], run[0] + 5)) for run in runs if len(run) == 5))
            self.assertEqual([width for *_rest, width in part[:5]], widths)
            for before, after in zip(runs, runs[1:]):
                self.assertTrue(40 < after[0] - before[-1] <= 80)            # a wait of 40-79 ticks

    def test_gargoyle_opens_its_mouth_over_the_face_at_rest(self):
        art = menu_theme._escher_art()
        if art is None:
            self.skipTest('the imported level 14 is not available')
        width, height = 400, 300
        picture = menu_theme._frame_picture('escher', (width, height))
        motion = menu_theme.frame_motion('escher', (width, height))
        figure, offset = art.figure
        face_x, top = (width - 22) // 2, menu_theme._ESCHER_LIFT + menu_theme._ESCHER_REACH
        face = numpy.asarray(figure)[:, -offset:-offset + 22, 3] > 0
        frames = []
        for _tick in range(200):
            motion.step()
            laid = motion.parts()[0]
            if laid is not None:
                frames.append(laid)
        self.assertGreater(len(frames), 10)
        records = {id(frame): record for record, frame in art.mouth.items()}
        first = [records[id(picture_)] for _x, _y, picture_ in frames[:10]]
        # Records 4, 3, 4, 5, 3, 4, 2, held 1, 2, 1, 2, 2, 1, 1 ticks.
        self.assertEqual(first, [4, 3, 3, 4, 5, 5, 3, 3, 4, 2])
        for x, y, mouth in frames:
            self.assertEqual((x, y), (face_x, top))
            # Only the face's own cells change: the head's outline stays the figure's.
            self.assertTrue(numpy.array_equal(numpy.asarray(mouth)[..., 3] > 0, face))
        rest = numpy.asarray(picture.crop((face_x, top, face_x + 22, top + figure.height)))
        shut = numpy.asarray(art.mouth[2])
        self.assertGreater((rest[face] == shut[face]).all(axis=1).mean(), 0.8)   # the mouth shut is nearly the face at rest


class FrameMotionLayingTests(unittest.TestCase):
    def test_composed_frame_clips_its_moving_parts_to_the_page_and_visible_raster(self):
        source = noise((30, 20), 8)
        saved = source.copy()
        glint = noise((12, 8), 9, clear=0.25)
        frame = ('example', (22, 16), (2, 1, 23, 16), (4, 1, 19, 13))
        parts = [None, (0, 0, glint), (13, 9, glint), (0, 22, glint)]
        motion = mock.Mock()
        motion.parts.return_value = parts
        visible = (1, 3, 25, 16)
        with mock.patch.object(menu_theme, 'frame_motion', return_value=motion):
            actual = viewport_source(source, visible, animated=frame)
        expected = source.copy()
        expected.alpha_composite(glint.crop((2, 0, 12, 8)), (4, 1))
        expected.alpha_composite(glint.crop((0, 0, 5, 4)), (15, 10))
        self.assertEqual(actual.tobytes(), expected.crop(visible).tobytes())
        self.assertEqual(source.tobytes(), saved.tobytes())
        self.assertEqual(viewport_source(source, visible).tobytes(), saved.crop(visible).tobytes())

    def test_a_part_over_a_page_of_the_game_s_size_is_laid_as_the_whole_page_is_enlarged(self):
        page = noise((512, 384), 1)
        whole = (64, 13, 447, 335)                  # where the frame picture lies on the page
        placed = ('crystal', (whole[2] - whole[0] + 1, whole[3] - whole[1] + 1), whole, menu_theme._LIMIT)
        part = noise((15, 19), 2, clear=0.4)
        for window in ((510, 384), (1020, 768), (1366, 768), (1920, 1080), (3440, 1440), (800, 900), (777, 613)):
            for x, y in ((40, 4), (-5, -9), (300, 290)):
                with self.subTest(window=window, part=(x, y)):
                    size, position = fit_viewport(*window)
                    visible = VISIBLE_VIEWPORT
                    columns, rows = nearest_axes((visible[2] - visible[0], visible[3] - visible[1]), size)
                    axes = native_axes(placed, size, position, visible, columns, rows)
                    laid = part_picture(part, x, y, *axes)
                    shown = page.crop(visible).resize(size, Image.Resampling.NEAREST)
                    shown.alpha_composite(laid[2], (laid[0] - position[0], laid[1] - position[1]))
                    with_part = page.copy()
                    with_part.alpha_composite(part, (whole[0] + x, whole[1] + y))
                    expected = with_part.crop(visible).resize(size, Image.Resampling.NEAREST)
                    self.assertTrue(numpy.array_equal(numpy.asarray(shown), numpy.asarray(expected)))

    def test_a_part_over_a_page_of_the_window_s_size_is_laid_as_its_frame_is_enlarged(self):
        frame = noise((383, 323), 3)
        part = noise((22, 17), 4, clear=0.5)
        for scaled, origin in (((1149, 969), (40, 12)), ((1436, 1211), (-3, 0)), ((1003, 846), (17, 9))):
            with self.subTest(scaled=scaled):
                page_size = (scaled[0] + 120, scaled[1] + 40)
                placed = ('escher', frame.size, origin, scaled, (0, 0, *page_size))
                columns, rows = nearest_axes(frame.size, scaled)
                axes = scaled_axes(placed, (7, 5), page_size, columns, rows)
                laid = part_picture(part, 180, 11, *axes)
                shown = frame.resize(scaled, Image.Resampling.NEAREST)
                shown.alpha_composite(laid[2], (laid[0] - 7 - origin[0], laid[1] - 5 - origin[1]))
                with_part = frame.copy()
                with_part.alpha_composite(part, (180, 11))
                expected = with_part.resize(scaled, Image.Resampling.NEAREST)
                self.assertTrue(numpy.array_equal(numpy.asarray(shown), numpy.asarray(expected)))
                # Past the frame's edge its pixels go on at the same size.
                beyond = part_picture(part, frame.width - 5, 11, *axes)
                ratio = scaled[0] / frame.width
                self.assertLessEqual(abs(beyond[2].width - part.width * ratio), 1)


class FrameMotionViewTests(unittest.TestCase):
    def setUp(self):
        self.root = tk.Tk()
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.canvas = tk.Canvas(self.root, width=1020, height=768)
        self.page = ImageTk.PhotoImage(Image.new('RGB', (1020, 768)), master=self.canvas)
        self.photo = self.canvas.create_image(0, 0, image=self.page, anchor='nw')

    def tick(self, view):
        self.root.after_cancel(view.after_id)
        view.tick()

    def test_parts_go_in_items_of_their_own_just_over_the_page(self):
        glint = noise((7, 9), 5, clear=0.3)
        motion = menu_theme.FrameMotion([menu_theme._Cycle(30, 4, [(0, 0, glint, 2)], 2, (40, 40), Waits(40))])
        whole = (64, 13, 447, 335)
        placed = ('crystal', (384, 323), whole, menu_theme._LIMIT)
        size, position = fit_viewport(1020, 768)
        axes = native_axes(placed, size, position, VISIBLE_VIEWPORT,
                           *nearest_axes((510, 384), size))
        held = self.canvas.create_image(0, 0, image=self.page, anchor='nw')   # a dragged picture, say
        view = FrameMotionView(self.root, self.canvas)
        view.show(motion, axes)
        self.assertEqual(self.canvas.find_all(), (self.photo, held))           # nothing shows yet
        self.tick(view)
        self.tick(view)
        item = self.canvas.find_all()[1]
        self.assertEqual(self.canvas.find_all(), (self.photo, item, held))
        x, y, picture = part_picture(glint, 30, 4, *axes)
        self.assertEqual(tuple(self.canvas.coords(item)), (x, y))
        shown = ImageTk.getimage(view.items[0][1])
        self.assertTrue(numpy.array_equal(numpy.asarray(shown), numpy.asarray(picture)))
        self.assertNotEqual(self.canvas.itemcget(item, 'state'), 'hidden')
        self.tick(view)
        self.tick(view)
        self.assertEqual(self.canvas.itemcget(item, 'state'), 'hidden')         # waiting again
        # Shown again over the same page, laid the same way: it goes on as it was.
        view.show(motion, axes)
        self.assertEqual(self.canvas.itemcget(item, 'state'), 'hidden')
        view.show(None, None)
        self.assertEqual(self.canvas.find_all(), (self.photo, held))
        self.assertIsNone(view.after_id)


class WindowFrameMotionTests(unittest.TestCase):
    """The game menu over the maze shows the gargoyle's mouth over its frame."""

    def setUp(self):
        if menu_theme._escher_art() is None:
            self.skipTest('the imported level 14 is not available')
        patcher = mock.patch.dict(os.environ, {'POP2_MENU_THEME': 'escher'})
        patcher.start()
        self.addCleanup(patcher.stop)
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        self.addCleanup(menu_theme.use, menu_theme.NEUTRAL)

    def press(self, key):
        event = SimpleNamespace(keysym=key, state=0)
        self.scene.dev_key_press(event)
        self.scene.dev_key_release(event)

    def test_an_animated_native_crt_menu_keeps_its_tk_layers(self):
        scene = self.scene
        self.addCleanup(scene.close_game_menu)
        scene.display_filter = 'crt_mac'
        with (mock.patch.object(scene.canvas, 'winfo_width', return_value=1366),
              mock.patch.object(scene.canvas, 'winfo_height', return_value=768),
              mock.patch.object(scene.canvas, 'winfo_ismapped', return_value=True)):
            self.press('F1')
            self.assertIsNone(scene.bitmap_presenter)
            self.assertIsNotNone(scene.image_ref)
            self.assertIsNotNone(scene.frame_motion_view.motion)
            self.assertIsNone(scene.frame_motion_view.repaint)

    def test_the_game_menu_over_the_maze_moves_the_gargoyle_s_mouth(self):
        scene = self.scene
        with mock.patch.object(scene.canvas, 'winfo_width', return_value=1366), \
                mock.patch.object(scene.canvas, 'winfo_height', return_value=768):
            self.press('F1')
            view = scene.frame_motion_view
            name, size, whole, _limit = scene.menu_frame
            self.assertEqual(name, 'escher')
            self.assertIs(view.motion, menu_theme.frame_motion(name, size))
            for _tick in range(40):
                self.root_tick(view)
                if view.items and view.items[0][2] is not None:
                    break
            item = view.items[0][0]
            self.assertEqual(scene.canvas.find_all()[:2], (scene.canvas.find_all()[0], item))
            # Over the face: the frame's top centre, in the window's pixels.
            fitted, position = fit_viewport(1366, 768)
            x, y = scene.canvas.coords(item)
            face = whole[0] + (size[0] - 22) // 2, whole[1] + menu_theme._ESCHER_LIFT + menu_theme._ESCHER_REACH
            self.assertAlmostEqual(x, position[0] + (face[0] - 1) * fitted[0] / 510, delta=fitted[0] / 510)
            self.assertAlmostEqual(y, position[1] + face[1] * fitted[1] / 384, delta=fitted[1] / 384)
            self.press('F1')                                # closed: the parts go with the page
            self.assertIsNone(view.motion)
            self.assertNotIn(item, scene.canvas.find_all())

    def root_tick(self, view):
        self.scene.root.after_cancel(view.after_id)
        view.tick()


if __name__ == '__main__':
    unittest.main()
