"""File chooser filters and opening an item in the desktop's default app."""

import os
import shutil
import subprocess
import sys

from pop2.child_process import external_environment


def file_filter(label, patterns):
    """Keep Tk's short filter label readable while matching case on X11."""
    if sys.platform.startswith('linux'):
        # X11 globs are case-sensitive. Keep the simple extensions first
        # for Tk's menu label and its default extension on save dialogs.
        folded = ''.join(f'[{c}{c.upper()}]' if c.isalpha() else c for c in patterns)
        patterns = f'{patterns} {folded}'
    return label, patterns


def open_file(path):
    """Open a local path or URL without exporting the game's private libraries."""
    if sys.platform == 'win32':
        os.startfile(str(path))
        return
    if sys.platform == 'darwin':
        command = ['open']
    elif shutil.which('xdg-open'):
        command = ['xdg-open']
    else:
        command = ['gio', 'open']
    subprocess.Popen([*command, str(path)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, env=external_environment())
