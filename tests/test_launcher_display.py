"""Screen geometry without changing the desktop's actual mode or system DPI."""

from ctypes import wintypes
from unittest import TestCase
from unittest.mock import Mock, patch

from pop2.launcher.display import WorkArea, work_area


class LauncherDisplayTests(TestCase):
    def test_direct_game_fits_small_unix_displays_like_play_from_the_launcher(self):
        from pop2.window_controls import centered_window_geometry

        for system in ("linux", "darwin"):
            for w, h in [(800, 600), (1280, 720), (1280, 800), (480, 320)]:
                with self.subTest(system=system, resolution=(w, h)), patch("sys.platform", system):
                    root = Mock()
                    root.winfo_screenwidth.return_value = w
                    root.winfo_screenheight.return_value = h
                    size, geometry = work_area(root).fit(1020, 768)
                    self.assertEqual(centered_window_geometry(root, 1020, 768), geometry)
                    if size[1] < 384:
                        root.minsize.assert_called_once_with(*size)
                    else:
                        root.minsize.assert_not_called()
                    self.assertEqual(centered_window_geometry(root, 1020, 768, from_launcher=True),
                                     geometry)

    def test_direct_game_keeps_full_size_and_center_on_roomy_displays(self):
        from pop2.window_controls import centered_window_geometry

        root = Mock()
        root.winfo_screenwidth.return_value = 1920
        root.winfo_screenheight.return_value = 1080
        for system in ("linux", "darwin", "win32"):
            with self.subTest(system=system), patch("sys.platform", system):
                self.assertEqual(centered_window_geometry(root, 1020, 768), "1020x768+450+156")
        root.minsize.assert_not_called()

    def test_exact_desktop_scale_where_it_fits(self):
        for dpi, size in [(96, (960, 600)), (120, (1200, 750)), (144, (1440, 900)),
                          (168, (1680, 1050)), (192, (1920, 1200)), (240, (2400, 1500))]:
            with self.subTest(dpi=dpi):
                self.assertEqual(WorkArea(0, 0, 3840, 2000, dpi).fit()[0], size)

    def test_whole_frame_fits_small_wide_and_offset_monitors(self):
        for w, h in [(800, 600), (1024, 768), (1280, 720), (1366, 768),
                     (1920, 1080), (2560, 1440), (3440, 1440), (3840, 2160)]:
            for dpi in (96, 120, 144, 168, 192, 240):
                frame_w, frame_h = round(16 * dpi / 96), round(39 * dpi / 96)
                bar = round(48 * dpi / 96)
                for left, top, right, bottom in [(0, 0, w, h - bar), (-w, bar, 0, h),
                                                  (bar, -h, w, 0), (w, 0, 2*w - bar, h)]:
                    area = WorkArea(left, top, right, bottom, dpi, frame_w, frame_h)
                    for base in [(960, 600), (1020, 768)]:
                        with self.subTest(area=area, base=base):
                            (width, height), position = area.fit(*base)
                            _, x, y = position.split("+")
                            self.assertGreaterEqual(int(x), left)
                            self.assertGreaterEqual(int(y), top)
                            self.assertLessEqual(int(x) + width + frame_w, right)
                            self.assertLessEqual(int(y) + height + frame_h, bottom)
                            if base == (960, 600):
                                self.assertEqual(width * 5, height * 8)

    def test_uses_the_current_work_area_and_dpi_and_accounts_for_the_title_bar(self):
        display, root = Mock(), Mock()
        display.monitor_info.return_value.work = wintypes.RECT(-1920, 0, 0, 1008)
        display.user.GetDpiForWindow.return_value = 144

        def adjust(pointer, style, menu, ex_style, dpi):
            self.assertEqual(dpi, 144)
            rect = pointer._obj
            rect.left, rect.top, rect.right, rect.bottom = -12, -46, 12, 12
            return True

        display.user.AdjustWindowRectExForDpi.side_effect = adjust
        with (patch("pop2.launcher.display.sys.platform", "win32"),
              patch("pop2.launcher.display.windows_display_refresh", return_value=display)):
            self.assertEqual(work_area(root).fit(), ((1440, 900), "1440x900+-1692+25"))
            display.monitor_info.assert_called_once_with(root.winfo_id())
            display.monitor_info.side_effect = OSError
            root.winfo_screenwidth.return_value = 1280
            root.winfo_screenheight.return_value = 720
            self.assertEqual(work_area(root), WorkArea(0, 0, 1280, 672))

    def test_move_keeps_the_chosen_corner_and_clamps_only_overflow(self):
        area = WorkArea(-2560, 0, 0, 1344, 144, 24, 58)
        self.assertEqual(area.fit(origin=(-2040, 67))[1], "1440x900+-2040+67")
        self.assertEqual(area.fit(origin=(-1150, 750))[1], "1440x900+-1464+386")
