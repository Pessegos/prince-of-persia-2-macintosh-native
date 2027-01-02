"""Desktop preference detection without touching the actual system theme."""

import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.launcher import theme


class SystemThemeTests(unittest.TestCase):
    def test_mac_light_has_no_style_key(self):
        with patch.object(theme.sys, "platform", "darwin"), patch.object(theme, "_read") as read:
            read.return_value = "dark"
            self.assertEqual(theme.system_theme(), "night")
            read.assert_called_once_with("/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle")
            read.return_value = ""
            self.assertEqual(theme.system_theme(), "day")

    def test_portal_overrides_toolkit_settings(self):
        with (patch.object(theme.sys, "platform", "linux"),
              patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "test"}, clear=True),
              patch.object(theme, "_read") as read):
            for value, expected in [("1", "night"), ("2", "day")]:
                read.return_value = f"(<<uint32 {value}>>,)"
                self.assertEqual(theme.system_theme(), expected)
                self.assertEqual(read.call_args.args[-2:], ("org.freedesktop.appearance", "color-scheme"))
            self.assertEqual(read.call_count, 2)

    def test_gnome_and_older_gtk_without_a_portal_preference(self):
        with (patch.object(theme.sys, "platform", "linux"),
              patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "test"}, clear=True),
              patch.object(theme, "_read") as read):
            for scheme, gtk, expected in [
                ("prefer-light", "", "day"), ("prefer-dark", "", "night"),
                ("default", "adwaita-dark", "night"), ("", "adwaita", "day"),
            ]:
                read.side_effect = ["(<<uint32 0>>,)", scheme, gtk]
                self.assertEqual(theme.system_theme(), expected)

    def test_plasma_without_the_portal(self):
        with (TemporaryDirectory() as home,
              patch.object(theme.sys, "platform", "linux"),
              patch.dict(os.environ, {"XDG_CONFIG_HOME": home, "XDG_CURRENT_DESKTOP": "KDE"}, clear=True)):
            for name, expected in [("BreezeDark", "night"), ("BreezeLight", "day")]:
                (Path(home) / "kdeglobals").write_text(f"[General]\nColorScheme={name}\n")
                self.assertEqual(theme.system_theme(), expected)

    def test_no_desktop_or_stalled_utilities_are_safe(self):
        with (patch.object(theme.sys, "platform", "linux"),
              patch.dict(os.environ, {}, clear=True),
              patch.object(subprocess, "run") as call):
            call.side_effect = [FileNotFoundError(), subprocess.TimeoutExpired("gsettings", 0.4)]
            self.assertEqual(theme.system_theme(), "night")
            self.assertLess(call.call_args.kwargs["timeout"], 1)
            os.environ["GTK_THEME"] = "Adwaita:dark"
            self.assertEqual(theme.system_theme(), "night")
            self.assertEqual(call.call_count, 2)
