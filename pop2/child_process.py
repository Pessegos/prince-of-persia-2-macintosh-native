"""Launch the import/cache workers from source or a portable build."""

import os
import sys

from pop2.paths import PROJECT_DIR, BUNDLED


def runtime_command(*arguments):
    """Use the unmodified, PSF-signed interpreter included in the ZIP."""
    internal = PROJECT_DIR / '_internal'
    return [str(internal / 'python/python.exe'), '-I', '-B', '-u',
            str(internal / 'worker/worker_entry.py'), *map(str, arguments)]


WORKER_MODES = {'tools.extract_assets': '--import-assets', 'pop2.development_map': '--warm-map-cache',
                'pop2.asset_import': '--check-assets',
                'pop2.clip_worker': '--export-video',
                'tools.extract_dos_audio': '--prepare-dos-music'}


def worker_command(module, *arguments):
    if BUNDLED or getattr(sys, 'frozen', False):
        if getattr(sys, 'frozen', False) and (sys.platform != 'win32' or module == 'pop2.clip_worker'):
            # The replay painter needs the game libraries, including Tk imports
            # absent from Windows' signed import runtime. It opens no window.
            return [sys.executable, WORKER_MODES[module], *map(str, arguments)]
        return runtime_command(WORKER_MODES[module], *arguments)
    unbuffered = ['-u'] if module == 'tools.extract_assets' else []
    return [sys.executable, *unbuffered, '-m', module, *map(str, arguments)]


# NumPy's OpenBLAS commits about half a gigabyte per process for its thread
# buffers; the asset import runs some twenty processes and none does linear
# algebra.
SINGLE_THREAD_BLAS = {'OPENBLAS_NUM_THREADS': '1'}


def worker_environment():
    environment = os.environ.copy()
    if BUNDLED or getattr(sys, 'frozen', False):
        # The official interpreter and its native multiprocessing spawn do not
        # participate in PyInstaller's process/temporary-directory protocol.
        for name in tuple(environment):
            if name.startswith(('_PYI_', 'PYINSTALLER_')):
                del environment[name]
    return environment


def external_environment():
    """Run desktop utilities and FFmpeg with the host's shared libraries."""
    env = worker_environment()
    if getattr(sys, 'frozen', False) and sys.platform.startswith('linux'):
        original = env.pop('LD_LIBRARY_PATH_ORIG', None)
        if original is None:
            env.pop('LD_LIBRARY_PATH', None)
        else:
            env['LD_LIBRARY_PATH'] = original
    return env
