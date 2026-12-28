"""Opt-in local Slang presets. Native libraries run only in the Windows worker."""

import os
import sys
from pathlib import Path
from sysconfig import get_platform


PRESETS = {'shader_aperture': ('crt-aperture.slangp', 'CRT Aperture'),
           'shader_royale': ('crt-royale.slangp', 'CRT Royale')}
# Complete graphs validated again when building the distribution. Only
# these exact versions may be exported without a prior Display preview.
SHIPPED = {
    'shader_aperture': '9fd95fb5b057b87806c9499fb97b72e08bc2470c7b2cdb66a38537196f8fb240',
    'shader_royale': 'a95e1611f5d7d69a102ea070af7644349b180968c3f6d014cebccb2d0e26ed74',
}


def preset_root(root, path):
    """Same collection boundary in Display and in a detached video worker."""
    if root and path.is_relative_to(root):
        return root
    return next((p for p in path.parents if p.name.lower() == 'shaders_slang'), path.parent)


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
    # Root unittest discovery imports this package before tests can set
    # POP2_USER_DATA. Resolve project and profile paths only when needed.
    from pop2.paths import BUNDLED_WORKER, PROJECT_DIR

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
