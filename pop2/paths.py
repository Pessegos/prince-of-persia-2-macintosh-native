"""Local project directories, independent of the working directory."""

import os
from pathlib import Path
import sys


CODE_DIR = Path(__file__).resolve().parent.parent
# The signed interpreter runs ordinary source modules under _internal/worker.
# Its build marker fixes paths without inheriting PYTHONPATH or a user setting.
BUNDLED_WORKER = (CODE_DIR / 'portable-worker.json').is_file()
BUNDLED = bool(getattr(sys, 'frozen', False) or BUNDLED_WORKER)


def frozen_project_dir(executable, environ=os.environ):
    """Where a packaged build keeps imported files, saves and settings.

    Beside the executable (a portable folder), except inside a macOS app
    bundle: Gatekeeper may run a downloaded app from a read-only, randomized
    location, and writing into the bundle breaks its signature. Use the
    directory containing the app only when the player opts in by creating
    a portable folder there. Otherwise use Application Support. An explicit
    per-game directory from RecompLauncher takes precedence.
    """
    folder = Path(executable).resolve().parent
    if (sys.platform == 'darwin' and folder.name == 'MacOS' and folder.parent.name == 'Contents'
            and folder.parent.parent.suffix == '.app'):
        launcher_data = environ.get('RECOMPLAUNCHER_DATA') if environ.get('RECOMPLAUNCHER') == '1' else None
        if launcher_data:
            return Path(launcher_data)
        beside_app = folder.parents[2]
        if (beside_app / 'portable').is_dir():
            return beside_app
        return Path.home() / 'Library' / 'Application Support' / 'PoP2Mac'
    return folder


PROJECT_DIR = (frozen_project_dir(sys.executable) if getattr(sys, 'frozen', False)
               else CODE_DIR.parent.parent if BUNDLED_WORKER else CODE_DIR)
ASSET_DIR = PROJECT_DIR / "assets"
OUTPUT_DIR = PROJECT_DIR / "rendered"


def user_data_dir(project_dir, environ=os.environ):
    """The folder for the player's saves, settings, Hall of Fame and screenshot
    preferences, or None for the home folder's Saved Games.

    POP2_USER_DATA comes first (the test suite sets it so tests never touch
    the real ones). Otherwise a `portable` folder the player made in the
    game's folder holds them, so they move with the game to another drive or
    PC. On a Mac the portable folder belongs beside the two apps.
    """
    if environ.get("POP2_USER_DATA"):
        return Path(environ["POP2_USER_DATA"])
    portable = project_dir / "portable"
    return portable if portable.is_dir() else None


USER_DATA_DIR = user_data_dir(PROJECT_DIR)
PORTABLE = USER_DATA_DIR == PROJECT_DIR / "portable"


def stored(path):
    """A file or folder the player chose, as the settings keep it. A portable
    game keeps one inside its folder relative to that folder, so the settings
    still find it after the folder moves to another drive letter or PC."""
    if PORTABLE and str(path):
        try:
            return Path(path).resolve().relative_to(PROJECT_DIR.resolve()).as_posix()
        except (OSError, ValueError):
            pass
    return str(path)


def restored(text):
    """The path `stored` kept. Only a portable game reads relative ones from
    its folder; elsewhere they stay as they are."""
    path = Path(text)
    return PROJECT_DIR / path if PORTABLE and not path.is_absolute() else path
