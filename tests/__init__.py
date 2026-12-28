"""Runtime and setup regression tests.

Importing this package (unittest discovery does, before any test module)
points POP2_USER_DATA at a temporary directory, so no test reads or writes
the player's real saves or screenshot preferences; subprocesses inherit it.
See tests/desktop.py for the shared-desktop mode.
"""

import atexit
import os
from pathlib import Path
import shutil
import tempfile

# Tests must never read the player's real controller.
os.environ.setdefault("POP2_NO_GAMEPAD", "1")
# Layout tests check the neutral menu look whatever level their scene loads;
# tests/test_menu_theme.py covers the level themes.
os.environ.setdefault("POP2_MENU_THEME", "neutral")

if not os.environ.get("POP2_USER_DATA"):
    _user_data = tempfile.mkdtemp(prefix="pop2-test-user-data-")
    os.environ["POP2_USER_DATA"] = _user_data
    atexit.register(shutil.rmtree, _user_data, ignore_errors=True)


def load_tests(loader, suite, pattern):
    """Check the cached profile before discovery opens a single game fixture."""
    from pop2.paths import USER_DATA_DIR

    if USER_DATA_DIR != Path(os.environ["POP2_USER_DATA"]):
        raise RuntimeError("Game paths loaded before test isolation. Set POP2_USER_DATA to a fresh "
                           "temporary directory before starting discovery.")
    folder = Path(__file__).resolve().parent
    suite.addTests(loader.discover(str(folder), pattern=pattern or "test*.py", top_level_dir=str(folder.parent)))
    return suite
