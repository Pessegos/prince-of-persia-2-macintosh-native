"""Build the OPL emulator library that renders the DOS Sound Blaster music.

    python -m tools.build_opl            this platform, with the C compiler ($CC or cc)
    python -m tools.build_opl --windows  the vendored Windows DLL, with Zig (pip install ziglang==0.15.1)
    python -m tools.build_opl --check    rebuild the Windows DLL and compare it with the vendored one

The library is vendor/nuked-opl3: upstream Nuked OPL3 (unmodified) and the
port's small batch interface, pop2_opl.c. Windows uses the vendored
pop2opl.dll, which Zig cross-builds byte for byte the same on any host. Linux
and macOS build it here in a second; it is only needed to import the DOS
music.
"""

import argparse
import hashlib
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'vendor' / 'nuked-opl3'
SOURCES = ('opl3.c', 'pop2_opl.c')
WINDOWS_LIBRARY = 'pop2opl.dll'
ZIG_VERSION = '0.15.1'


def library_name(platform=sys.platform):
    if platform == 'win32':
        return WINDOWS_LIBRARY
    return 'libpop2opl.dylib' if platform == 'darwin' else 'libpop2opl.so'


def native_command(output):
    compiler = shlex.split(os.environ.get('CC', 'cc'))
    if shutil.which(compiler[0]) is None:
        raise SystemExit(f'No C compiler ({compiler[0]}) was found. Install one (Debian/Ubuntu: '
                         'sudo apt install gcc; macOS: xcode-select --install) or set CC.')
    shared = ['-dynamiclib'] if sys.platform == 'darwin' else ['-shared', '-fPIC']
    return [*compiler, '-O2', '-std=c99', '-fvisibility=hidden', *shared, '-o', str(output),
            *SOURCES]


def require_zig():
    try:
        import ziglang  # noqa: F401
    except ImportError:
        raise SystemExit(f'Zig is needed for the Windows build: pip install ziglang=={ZIG_VERSION}')
    from importlib.metadata import version
    if version('ziglang') != ZIG_VERSION:
        raise SystemExit(f'The vendored DLL is built with Zig {ZIG_VERSION} '
                         f'(found {version("ziglang")}): pip install ziglang=={ZIG_VERSION}')


def zig_command(output):
    require_zig()
    return [sys.executable, '-m', 'ziglang', 'cc', '-target', 'x86_64-windows-gnu', '-O2',
            '-std=c99', '-shared', '-s', '-o', str(output), *SOURCES]


def build(command_for, output, source=SOURCE, what='OPL'):
    """Build into a scratch folder, then move only the library into place."""
    with tempfile.TemporaryDirectory(prefix='pop2-build-') as scratch:
        built = Path(scratch) / output.name
        # Zig keeps its cache beside the build; the sources stay untouched.
        environment = {**os.environ, 'ZIG_LOCAL_CACHE_DIR': str(Path(scratch) / 'cache'),
                       'ZIG_GLOBAL_CACHE_DIR': str(Path(scratch) / 'global-cache')}
        result = subprocess.run(command_for(built), cwd=source, env=environment)
        if result.returncode or not built.is_file():
            raise SystemExit(f'Building the {what} library failed.')
        temporary = output.with_name(output.name + '.tmp')
        shutil.copyfile(built, temporary)
        temporary.replace(output)
    return output


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--windows', action='store_true', help='cross-build the vendored Windows DLL with Zig')
    group.add_argument('--check', action='store_true', help='verify the vendored Windows DLL')
    args = parser.parse_args(argv)
    if args.check:
        vendored = SOURCE / WINDOWS_LIBRARY
        with tempfile.TemporaryDirectory(prefix='pop2-opl-check-') as scratch:
            rebuilt = build(zig_command, Path(scratch) / WINDOWS_LIBRARY)
            if not vendored.is_file() or digest(rebuilt) != digest(vendored):
                print(f'{vendored} does not match its sources: rebuilt {digest(rebuilt)}', file=sys.stderr)
                return 1
        print(f'{vendored.name} matches its sources ({digest(vendored)})')
        return 0
    if args.windows:
        output = build(zig_command, SOURCE / WINDOWS_LIBRARY)
    elif sys.platform == 'win32':
        raise SystemExit('Windows uses the vendored pop2opl.dll (rebuild it with --windows).')
    else:
        output = build(native_command, SOURCE / library_name())
    print(f'Installed {output} ({digest(output)})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
