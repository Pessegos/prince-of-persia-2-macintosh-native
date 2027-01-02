import ctypes
import os
import sys
import unittest
from unittest.mock import Mock, patch

from pop2.display_refresh import (DisplayMode, MonitorInfo, WindowsDisplayRefresh,
                                  valid_refresh_rate, window_monitor_size, window_refresh_rate)


class DisplayRefreshTests(unittest.TestCase):
    def test_linux_uses_the_largest_overlap_and_releases_native_results(self):
        from pop2.x11_desktop import Crtc, Mode, Resources

        root = Mock()
        root.winfo_rootx.return_value, root.winfo_rooty.return_value = -700, 50
        root.winfo_width.return_value, root.winfo_height.return_value = 960, 600
        screens = {11: Crtc(0, -1920, 0, 1920, 1080, 71), 12: Crtc(0, 0, 0, 2560, 1440, 72)}
        ids = (ctypes.c_ulong * 2)(*screens)
        modes = (Mode * 2)(Mode(id=72, dot_clock=144000000, h_total=1000, v_total=1000),
                           Mode(id=71, dot_clock=59940000, h_total=1000, v_total=1000))
        resources = Resources(ncrtc=2, crtcs=ids, nmode=2, modes=modes)
        rr = Mock()
        rr.XRRGetScreenResourcesCurrent.return_value = ctypes.pointer(resources)
        rr.XRRGetCrtcInfo.side_effect = lambda _d, _r, crtc: ctypes.pointer(screens[crtc])
        with (patch('sys.platform', 'linux'), patch('pop2.x11_desktop._randr', return_value=rr),
              patch('pop2.x11_desktop._connection', return_value=(Mock(), 5))):
            self.assertAlmostEqual(window_refresh_rate(root), 59.94)
            root.winfo_rootx.return_value = -70
            self.assertEqual(window_refresh_rate(root), 144)
            self.assertEqual(rr.XRRFreeCrtcInfo.call_count, 4)
            self.assertEqual(rr.XRRFreeScreenResources.call_count, 2)
            rr.XRRGetCrtcInfo.side_effect = OSError
            self.assertEqual(window_refresh_rate(root), 60)
            self.assertEqual(rr.XRRFreeScreenResources.call_count, 3)
            rr.XRRGetScreenResourcesCurrent.return_value = None
            self.assertEqual(window_refresh_rate(root), 60)

    def test_linux_mode_flags_and_missing_timings(self):
        from pop2.x11_desktop import Mode

        mode = Mode(dot_clock=60000000, h_total=1000, v_total=1000)
        mode.flags = 0x10
        self.assertEqual(mode.rate(), 120)
        mode.flags = 0x20
        self.assertEqual(mode.rate(), 30)
        mode.v_total = 0
        self.assertEqual(valid_refresh_rate(mode.rate()), 60)

    def test_mac_follows_the_selected_mode_or_adaptive_screen_and_releases_it(self):
        root = Mock()
        root.winfo_rootx.return_value, root.winfo_rooty.return_value = 1550, 80
        root.winfo_width.return_value, root.winfo_height.return_value = 960, 600

        def choose(point, _limit, display, count):
            self.assertEqual((point.x, point.y), (2030, 380))
            display._obj.value, count._obj.value = 22, 1
            return 0

        cg = Mock()
        cg.CGGetDisplaysWithPoint.side_effect = choose
        cg.CGDisplayCopyDisplayMode.return_value = 45
        cg.CGDisplayModeGetRefreshRate.return_value = 75
        with (patch('sys.platform', 'darwin'), patch('pop2.mac_desktop._graphics', return_value=cg),
              patch('pop2.mac_desktop._objc'), patch('pop2.mac_desktop._read') as read):
            self.assertEqual(window_refresh_rate(root), 75)
            cg.CGDisplayCopyDisplayMode.assert_called_once_with(22)
            cg.CGDisplayModeRelease.assert_called_once_with(45)
            read.assert_not_called()
            cg.CGDisplayModeGetRefreshRate.return_value = 0
            read.side_effect = (87, 120)
            self.assertEqual(window_refresh_rate(root), 120)
            read.assert_called_with(87, b'maximumFramesPerSecond')
            self.assertEqual(cg.CGDisplayModeRelease.call_count, 2)
            read.side_effect = OSError
            self.assertEqual(window_refresh_rate(root), 60)

    @unittest.skipUnless(sys.platform == 'darwin' or sys.platform == 'linux' and os.environ.get('DISPLAY'),
                         'Requires an Aqua or X11 desktop')
    def test_live_unix_queries_with_a_hidden_tk_window(self):
        import tkinter as tk

        from pop2 import mac_desktop, x11_desktop

        root = tk.Tk()
        self.addCleanup(root.destroy)
        root.withdraw()
        root.update_idletasks()
        api = mac_desktop if sys.platform == 'darwin' else x11_desktop
        # A virtual monitor can have no dot clock, hence the 60 Hz fallback.
        self.assertEqual(window_refresh_rate(root), valid_refresh_rate(api.refresh_rate(root)))
        self.assertIsInstance(api.lock_lights(), frozenset)

    def test_current_mode_comes_from_the_windows_monitor_containing_the_window(self):
        user = Mock()
        user.GetAncestor.return_value = 0x123456789
        user.MonitorFromWindow.return_value = 0x234567891

        def monitor(_handle, pointer):
            self.assertEqual(pointer._obj.size, ctypes.sizeof(MonitorInfo))
            pointer._obj.device = r'\\.\DISPLAY2'
            return 1

        def settings(device, mode, pointer):
            self.assertEqual(device, r'\\.\DISPLAY2')
            self.assertEqual(mode, 0xffffffff)
            self.assertEqual(pointer._obj.size, ctypes.sizeof(DisplayMode))
            pointer._obj.frequency = 240
            return 1

        user.GetMonitorInfoW.side_effect = monitor
        user.EnumDisplaySettingsW.side_effect = settings
        query = WindowsDisplayRefresh(user)
        self.assertEqual(query.rate(0x345678912), 240)
        user.GetAncestor.assert_called_once_with(0x345678912, 2)
        user.MonitorFromWindow.assert_called_once_with(0x123456789, 2)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows ABI sizes')
    def test_native_structures_match_the_windows_unicode_display_abi(self):
        self.assertEqual(ctypes.sizeof(MonitorInfo), 104)
        self.assertEqual(ctypes.sizeof(DisplayMode), 220)
        self.assertEqual(DisplayMode.frequency.offset, 184)

    def test_missing_monitor_or_mode_uses_a_safe_rate(self):
        user = Mock()
        user.GetAncestor.return_value = 17
        user.MonitorFromWindow.return_value = 0
        self.assertEqual(WindowsDisplayRefresh(user).rate(17), 60)
        user.EnumDisplaySettingsW.assert_not_called()
        user.MonitorFromWindow.return_value = 25
        user.GetMonitorInfoW.return_value = 0
        self.assertEqual(WindowsDisplayRefresh(user).rate(17), 60)
        user.GetMonitorInfoW.return_value = 1
        user.EnumDisplaySettingsW.return_value = 0
        self.assertEqual(WindowsDisplayRefresh(user).rate(17), 60)

    def test_default_driver_values_and_invalid_rates_do_not_create_unbounded_timers(self):
        for value in (0, 1, -1, float('nan'), float('inf'), 1001):
            self.assertEqual(valid_refresh_rate(value), 60)
        for value in (59.94, 120, 144, 240, 480):
            self.assertEqual(valid_refresh_rate(value), value)

    def test_non_windows_and_api_failure_do_not_prevent_opening_the_menu(self):
        root = Mock()
        with patch('pop2.display_refresh.sys.platform', 'other'):
            self.assertEqual(window_refresh_rate(root), 60)
            root.winfo_id.assert_not_called()
        with patch('pop2.display_refresh.sys.platform', 'win32'), \
                patch('pop2.display_refresh.windows_display_refresh', side_effect=OSError):
            self.assertEqual(window_refresh_rate(root), 60)

    def test_a_fullscreen_window_s_size_is_its_monitor_s(self):
        user = Mock()
        user.GetAncestor.return_value = 0x123
        user.MonitorFromWindow.return_value = 0x456

        def monitor(_handle, pointer):
            self.assertEqual(pointer._obj.size, ctypes.sizeof(MonitorInfo))
            rect = pointer._obj.monitor
            rect.left, rect.top, rect.right, rect.bottom = -1920, -200, 1520, 1240   # left of the main one
            return 1

        user.GetMonitorInfoW.side_effect = monitor
        self.assertEqual(WindowsDisplayRefresh(user).monitor_size(0x789), (3440, 1440))
        user.MonitorFromWindow.assert_called_once_with(0x123, 2)
        user.GetMonitorInfoW.side_effect = None
        user.GetMonitorInfoW.return_value = 0
        self.assertIsNone(WindowsDisplayRefresh(user).monitor_size(0x789))
        user.MonitorFromWindow.return_value = 0
        self.assertIsNone(WindowsDisplayRefresh(user).monitor_size(0x789))
        root = Mock()
        with patch('pop2.display_refresh.sys.platform', 'other'):
            self.assertIsNone(window_monitor_size(root))
            root.winfo_id.assert_not_called()
        with patch('pop2.display_refresh.sys.platform', 'win32'),                 patch('pop2.display_refresh.windows_display_refresh', side_effect=OSError):
            self.assertIsNone(window_monitor_size(root))
