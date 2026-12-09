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
    location, and writing into the bundle breaks its signature. There the
    files go to Application Support, or, when RecompLauncher starts the app,
    to the data folder it gives each installed game (so removing the game
    in the launcher removes them too).
    """
    folder = Path(executable).resolve().parent
    if (sys.platform == 'darwin' and folder.name == 'MacOS' and folder.parent.name == 'Contents'
            and folder.parent.parent.suffix == '.app'):
        launcher_data = environ.get('RECOMPLAUNCHER_DATA') if environ.get('RECOMPLAUNCHER') == '1' else None
        if launcher_data:
            return Path(launcher_data)
        return Path.home() / 'Library' / 'Application Support' / 'PoP2Mac'
    return folder


PROJECT_DIR = (frozen_project_dir(sys.executable) if getattr(sys, 'frozen', False)
               else CODE_DIR.parent.parent if BUNDLED_WORKER else CODE_DIR)
ASSET_DIR = PROJECT_DIR / "assets"
OUTPUT_DIR = PROJECT_DIR / "rendered"
# POP2_USER_DATA redirects the player's saves and screenshot preferences (the
# test suite sets it so tests never touch the real ones).
USER_DATA_DIR = Path(os.environ["POP2_USER_DATA"]) if os.environ.get("POP2_USER_DATA") else None
