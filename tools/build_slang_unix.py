"""Build the native OpenGL-only librashader for Linux or macOS from the pinned sources."""

import argparse
from hashlib import sha256
from io import BytesIO
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from tools import build_slang as shaders

NAME = 'librashader.dylib' if sys.platform == 'darwin' else 'librashader.so'
RELATIVE = Path('vendor/librashader') / NAME
LIBRARY = shaders.ROOT / RELATIVE
PIN = LIBRARY.with_suffix(LIBRARY.suffix + '.sha256')
LIBC = 'libc-LICENSE-MIT.txt'
CARGO = ['--locked', '-p', 'librashader-capi', '--no-default-features', '--features', 'runtime-opengl']


def _check_crates(source, index):
    # The notice archive includes the Windows graph. The three Unix targets
    # use a subset of those dependencies plus the libc crate.
    tree = subprocess.check_output(['cargo', 'tree', *CARGO, '--offline', '--prefix', 'none',
                                    '--edges', 'normal,build', '--format', '{p}'], cwd=source, text=True)
    covered = {line.split(' | ')[0] for line in index.splitlines()}
    covered.add('libc-0.2.186')
    used = {name + '-' + version[1:] for name, version, *_ in map(str.split, tree.splitlines())
            if not name.startswith('librashader')}
    if used - covered:
        raise ValueError(f'Missing Slang notices: {sorted(used - covered)}')


def build():
    if sys.platform not in ('darwin', 'linux'):
        raise RuntimeError('Build this library on Linux or macOS')
    archive = shaders.VENDOR / 'Sources-and-notices.zip'
    data = shaders.checked(archive.read_bytes(), shaders.NOTICES_SHA256, archive.name)
    with tempfile.TemporaryDirectory(prefix='pop2-slang-') as tmp:
        with ZipFile(BytesIO(data)) as package:
            package.extractall(tmp)
            index = package.read('crates/INDEX.txt').decode()
        source = Path(tmp) / 'source/librashader-0.12.0'
        target = Path(tmp) / 'target'
        env = dict(os.environ, CARGO_PROFILE_RELEASE_STRIP='symbols')
        subprocess.run(['cargo', 'build', *CARGO, '--release', '--target-dir', str(target)],
                       cwd=source, env=env, check=True)
        _check_crates(source, index)
        binary = target / 'release' / ('liblibrashader_capi' + LIBRARY.suffix)
        if sys.platform == 'darwin':
            # Sign before pinning. Rewriting the install name or signing this file
            # again inside PyInstaller would change the bytes verified by workers.
            subprocess.run(['codesign', '--force', '--sign', '-', '--timestamp=none', str(binary)], check=True)
        digest = sha256(binary.read_bytes()).hexdigest()
        shutil.copy2(binary, LIBRARY)
        PIN.write_text(digest + '\n', encoding='ascii')
    print(NAME, digest, flush=True)


def prepare(work):
    """Freeze the independently built runtime's digest into the Python archive."""
    if not LIBRARY.is_file() or not PIN.is_file():
        raise RuntimeError('Build the Slang runtime first: python -m tools.build_slang_unix')
    digest = PIN.read_text('ascii').strip()
    shaders.validate_file(LIBRARY, digest)
    (work / 'pop2_slang_build.py').write_text(f'RUNTIME_SHA256 = {digest!r}\n', encoding='ascii')
    return dict(runtime='librashader 0.12.0', backend='OpenGL', library_sha256=digest,
                sources_sha256=shaders.NOTICES_SHA256, presets=list(shaders.PRESETS), revision=shaders.REVISION)


def checkout_presets():
    """Set up source play without writing into an existing shader collection."""
    collection = shaders.ROOT / shaders.PREFIX
    if collection.exists() or collection.is_symlink():
        shaders.validate_presets(shaders.ROOT)
        return
    collection.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=collection.parent) as tmp:
        staging = Path(tmp)
        shaders.install_presets(staging)
        shaders.validate_presets(staging)
        (staging / shaders.PREFIX).rename(collection)


def locations(directory, mac):
    if mac:
        return directory / 'Contents/Frameworks', directory / 'Contents/Resources'
    return directory / '_internal', directory


def install(directory, notices, *, mac):
    code, data = locations(directory, mac)
    target = code / RELATIVE
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(LIBRARY, target)
    shaders.install_presets(data)
    shaders.install_notices(notices)
    shutil.copy2(shaders.VENDOR / LIBC, notices / shaders.NOTICES / LIBC)
    if mac:
        # Seal the new resources without re-signing any nested code.
        subprocess.run(['codesign', '--force', '--sign', '-', '--timestamp=none', str(directory)], check=True)


def validate(directory, notices, digest, *, mac):
    code, data = locations(directory, mac)
    shaders.validate_file(code / RELATIVE, digest)
    shaders.validate_presets(data)
    shaders.validate_notices(notices)
    if (notices / shaders.NOTICES / LIBC).read_text('utf-8') != (shaders.VENDOR / LIBC).read_text('utf-8'):
        raise ValueError('Missing or changed Slang libc notice')
    if mac:
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(directory)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--with-presets', action='store_true',
                        help='Also install the two verified presets for source play in a fresh checkout')
    args = parser.parse_args()
    build()
    if args.with_presets:
        checkout_presets()
