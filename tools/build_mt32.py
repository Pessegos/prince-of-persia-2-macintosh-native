"""Build the MT-32 emulator library that renders the DOS Roland MT-32 music.

    python -m tools.build_mt32            this platform, with the C++ compiler ($CXX or c++)
    python -m tools.build_mt32 --windows  the vendored Windows DLL, with Zig (pip install ziglang==0.15.1)
    python -m tools.build_mt32 --check    rebuild the Windows DLL and compare it with the vendored one

The library is vendor/munt: upstream libmt32emu (Munt) and the port's small
batch interface, pop2_mt32.cpp. Windows uses the vendored pop2mt32.dll, which
Zig cross-builds byte for byte the same on any host. Linux and macOS build it
here in about a minute; it is only needed to import the DOS MT-32 music.
"""

import argparse
import os
from pathlib import Path
import shlex
import shutil
import sys
import tempfile

from tools.build_opl import ROOT, build, digest, require_zig

SOURCE = ROOT / 'vendor' / 'munt'
WINDOWS_LIBRARY = 'pop2mt32.dll'
FLAGS = ['-O2', '-std=c++11', '-fno-exceptions', '-fno-rtti']


def sources():
    """The files to compile, relative to vendor/munt, in a fixed order."""
    return ['pop2_mt32.cpp', *sorted(path.relative_to(SOURCE).as_posix()
                                     for path in (SOURCE / 'src').rglob('*.cpp'))]


def library_name(platform=sys.platform):
    if platform == 'win32':
        return WINDOWS_LIBRARY
    return 'libpop2mt32.dylib' if platform == 'darwin' else 'libpop2mt32.so'


def native_command(output):
    compiler = shlex.split(os.environ.get('CXX', 'c++'))
    if shutil.which(compiler[0]) is None:
        raise SystemExit(f'No C++ compiler ({compiler[0]}) was found. Install one (Debian/Ubuntu: '
                         'sudo apt install g++; macOS: xcode-select --install) or set CXX.')
    shared = ['-dynamiclib'] if sys.platform == 'darwin' else ['-shared', '-fPIC']
    return [*compiler, *FLAGS, '-fvisibility=hidden', *shared, '-o', str(output), *sources()]


def zig_command(output):
    require_zig()
    return [sys.executable, '-m', 'ziglang', 'c++', '-target', 'x86_64-windows-gnu', *FLAGS,
            '-shared', '-s', '-o', str(output), *sources()]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--windows', action='store_true', help='cross-build the vendored Windows DLL with Zig')
    group.add_argument('--check', action='store_true', help='verify the vendored Windows DLL')
    args = parser.parse_args(argv)
    if args.check:
        vendored = SOURCE / WINDOWS_LIBRARY
        with tempfile.TemporaryDirectory(prefix='pop2-mt32-check-') as scratch:
            rebuilt = build(zig_command, Path(scratch) / WINDOWS_LIBRARY, SOURCE, 'MT-32')
            if not vendored.is_file() or digest(rebuilt) != digest(vendored):
                print(f'{vendored} does not match its sources: rebuilt {digest(rebuilt)}', file=sys.stderr)
                return 1
        print(f'{vendored.name} matches its sources ({digest(vendored)})')
        return 0
    if args.windows:
        output = build(zig_command, SOURCE / WINDOWS_LIBRARY, SOURCE, 'MT-32')
    elif sys.platform == 'win32':
        raise SystemExit('Windows uses the vendored pop2mt32.dll (rebuild it with --windows).')
    else:
        output = build(native_command, SOURCE / library_name(), SOURCE, 'MT-32')
    print(f'Installed {output} ({digest(output)})')
    return 0


if __name__ == '__main__':
    sys.exit(main())
