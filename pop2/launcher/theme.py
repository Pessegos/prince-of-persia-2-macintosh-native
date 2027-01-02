"""Read the desktop appearance on first launch or on Use System Theme."""

import os
from pathlib import Path
import re
import subprocess
import sys

from pop2.child_process import external_environment


def _read(*command):
    """A missing utility or a stalled portal must never prevent startup."""
    try:
        result = subprocess.run(
            command, env=external_environment(), stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", errors="replace", timeout=0.4,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip().strip("'").casefold() if result.returncode == 0 else ""


def _linux_theme():
    # Older portals have Read but not ReadOne. Read wraps the uint32 in a
    # variant. A value of zero means the desktop expressed no preference.
    if os.environ.get("DBUS_SESSION_BUS_ADDRESS"):
        answer = _read(
            "gdbus", "call", "--session", "--dest", "org.freedesktop.portal.Desktop",
            "--object-path", "/org/freedesktop/portal/desktop",
            "--method", "org.freedesktop.portal.Settings.Read",
            "org.freedesktop.appearance", "color-scheme",
        )
        value = re.search(r"\buint32\s+([12])\b", answer)
        if value:
            return "night" if value[1] == "1" else "day"

    # Plasma (including Steam Deck desktop mode) can lack the portal or
    # gdbus. Avoid reading GNOME's default over an explicit KDE preference.
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").casefold().split(":")
    if "kde" in desktop or "plasma" in desktop:
        config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        try:
            for line in (config / "kdeglobals").read_text("utf-8", errors="replace").splitlines():
                if line.startswith("ColorScheme="):
                    return "night" if "dark" in line.casefold() else "day"
        except OSError:
            pass

    gtk = os.environ.get("GTK_THEME", "").casefold()
    if gtk:
        return "night" if "dark" in gtk else "day"
    settings = ("gsettings", "get", "org.gnome.desktop.interface")
    scheme = _read(*settings, "color-scheme")
    if scheme in ("prefer-dark", "prefer-light"):
        return "night" if scheme == "prefer-dark" else "day"
    gtk = _read(*settings, "gtk-theme")
    if gtk:
        return "night" if "dark" in gtk else "day"
    return "day" if scheme == "default" else "night"


def system_theme():
    if sys.platform == "darwin":
        # macOS removes AppleInterfaceStyle when Light is active.
        return "night" if _read("/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle") == "dark" else "day"
    if sys.platform.startswith("linux"):
        return _linux_theme()
    if sys.platform == "win32":
        import winreg

        try:
            path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return "day" if winreg.QueryValueEx(key, "AppsUseLightTheme")[0] else "night"
        except OSError:
            pass
    return "night"
