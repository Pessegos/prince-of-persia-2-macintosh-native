"""Opt-in local Slang presets. Native libraries run only in the Windows worker."""

import os
import sys
from pathlib import Path
from sysconfig import get_platform

from pop2.paths import BUNDLED_WORKER, PROJECT_DIR


def local_path(path):
    return (path.is_absolute() and not path.drive.startswith('\\\\')
            and '\0' not in str(path) and '..' not in path.parts)


def present(path):
    """A missing or inaccessible optional file should never prevent startup."""
    try:
        return local_path(path) and path.is_file()
    except (OSError, ValueError):
        return False


def installation():
    """Look beside the game or at explicit absolute paths, never in the working directory."""
    if sys.platform != 'win32' or BUNDLED_WORKER or get_platform() != 'win-amd64':
        return None
    folder = PROJECT_DIR / 'shaders'
    library = Path(os.getenv('POP2_SLANG_RUNTIME') or folder / 'librashader.dll')
    root = Path(os.getenv('POP2_SLANG_ROOT') or folder / 'shaders_slang')
    # Presence unlocks the picker. Only the worker verifies and loads the binary.
    if not present(library):
        return None
    try:
        if local_path(root) and root.is_dir():
            return library, root
    except (OSError, ValueError):
        pass
    return library, None
