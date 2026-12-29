"""Opt-in local Slang presets. Only the isolated renderer loads the runtime."""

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


def default_paths():
    """Keep installed code and presets independent of the player's writable data."""
    # Root unittest discovery imports this package before tests can set
    # POP2_USER_DATA. Resolve project and profile paths only when needed.
    from pop2.paths import BUNDLED, BUNDLED_WORKER, CODE_DIR, PROJECT_DIR

    if BUNDLED_WORKER or sys.maxsize <= 2**32:
        return None
    code, data = CODE_DIR, PROJECT_DIR
    if sys.platform == 'win32' and get_platform() == 'win-amd64':
        library = data / 'shaders/librashader.dll'
    elif sys.platform in ('linux', 'darwin'):
        mac = sys.platform == 'darwin'
        if mac and BUNDLED:
            # The entire .app may move. Neither location is Application Support.
            contents = Path(sys.executable).resolve().parent.parent
            code, data = contents / 'Frameworks', contents / 'Resources'
        library = code / 'vendor/librashader' / ('librashader.dylib' if mac else 'librashader.so')
    else:
        return None
    return library, data / 'shaders/shaders_slang'


def installation():
    """Use only the packaged paths or explicit absolute overrides."""
    defaults = default_paths()
    if not defaults:
        return None
    library = Path(os.getenv('POP2_SLANG_RUNTIME') or defaults[0])
    root = Path(os.getenv('POP2_SLANG_ROOT') or defaults[1])
    # Presence unlocks the picker. Only the worker verifies and loads the binary.
    if not present(library):
        return None
    try:
        if local_path(root) and root.is_dir():
            return library, root
    except (OSError, ValueError):
        pass
    return library, None
