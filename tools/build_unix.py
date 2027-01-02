"""Build a Linux tar.gz or macOS app ZIP, without imported game files or user data.

    python -m tools.build_unix --version dev

Build the MIDI renderer and native Slang library first (see docs/LINUX_MACOS_BUILDS.md). Unlike the
Windows ZIP there is no separate signed import interpreter: the one PyInstaller
executable also runs the import and cache workers (pop2.child_process).
The macOS app is ad-hoc signed only, not notarized.
"""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import plistlib
import shutil
import subprocess
import sys
import tarfile
import tempfile

from tools import build_ffmpeg, build_slang, build_slang_unix
from tools.build_windows import (DEPENDENCIES, FORBIDDEN_SUFFIXES, LAUNCHER_MUSIC, ROOT, SUPPORT_FILES,
                                 build_info, copy_notices, validate_version)


RENDERER = ROOT / 'vendor/smssynth/smssynth'
LAUNCHER = 'PoP2 Launcher'
RENDERER_NOTICES = ('README.md', 'LICENSE-resource_dasm.txt')
OPL_LIBRARY = ROOT / 'vendor/nuked-opl3' / ('libpop2opl.dylib' if sys.platform == 'darwin' else 'libpop2opl.so')
OPL_NOTICES = ('README.md', 'LICENSE')
MT32_LIBRARY = ROOT / 'vendor/munt' / ('libpop2mt32.dylib' if sys.platform == 'darwin' else 'libpop2mt32.so')
MT32_NOTICES = ('README.md', 'COPYING.LESSER.txt', 'COPYING.txt', 'AUTHORS.txt')
HIDDEN_IMPORTS = ['pygame.mixer', 'mido', 'numpy', 'unicorn', 'tkinter', 'PIL.ImageTk', 'PIL._tkinter_finder', 'run_game',
                  'pop2.worker_app', 'pop2.preview_cache', 'pop2.development_map',
                  'tools.extract_assets', 'tools.workers',
                  # Unicorn loads this by name only when a DOS sound driver starts.
                  'unicorn.unicorn_py3.arch.intel', 'moderngl', 'glcontext', 'pop2_slang_build']


def target_name(version):
    machine = {'amd64': 'x86_64', 'aarch64': 'arm64'}.get(platform.machine().lower(),
                                                          platform.machine().lower())
    system = 'macos' if sys.platform == 'darwin' else 'linux'
    return f'PoP2Mac-{version}-{system}-{machine}'


def build_mac_launcher(game, destination):
    """Make a second Finder entry beside the game without duplicating its runtime."""
    app = destination / f'{LAUNCHER}.app'
    contents = app / 'Contents'
    binary = contents / 'MacOS' / LAUNCHER
    binary.parent.mkdir(parents=True)
    resources = contents / 'Resources'
    resources.mkdir()
    game_info = plistlib.loads((game / 'Contents/Info.plist').read_bytes())
    icon = Path(game_info['CFBundleIconFile']).name
    if not icon.endswith('.icns'):
        icon += '.icns'
    shutil.copy2(game / 'Contents/Resources' / icon, resources / icon)
    info = {
        'CFBundleName': LAUNCHER, 'CFBundleDisplayName': LAUNCHER,
        'CFBundleExecutable': LAUNCHER, 'CFBundlePackageType': 'APPL',
        'CFBundleIdentifier': game_info['CFBundleIdentifier'] + '.launcher',
        'CFBundleIconFile': icon, 'NSHighResolutionCapable': True,
        'CFBundleShortVersionString': game_info['CFBundleShortVersionString'],
        'CFBundleInfoDictionaryVersion': '6.0',
        'LSMinimumSystemVersion': game_info['LSMinimumSystemVersion'],
    }
    (contents / 'Info.plist').write_bytes(plistlib.dumps(info))
    subprocess.run(['xcrun', 'clang', '-Os', '-fobjc-arc', '-arch', platform.machine(),
                    '-mmacosx-version-min=' + info['LSMinimumSystemVersion'], '-framework', 'AppKit',
                    str(ROOT / 'distribution/macos_launcher.m'), '-o', str(binary)], check=True)
    subprocess.run(['codesign', '--force', '--sign', '-', '--timestamp=none', str(app)], check=True)


def validate_launcher(root, *, mac):
    """Check the desktop entry points after packaging and after extraction."""
    if mac:
        app = root / f'{LAUNCHER}.app'
        program = app / 'Contents/MacOS' / LAUNCHER
        data = root / 'PoP2Mac.app/Contents/Resources'
        subprocess.run(['codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    else:
        program = root / LAUNCHER
        data = root / '_internal'
    if not program.is_file() or program.is_symlink() or not program.stat().st_mode & 0o111:
        raise ValueError(f'Missing or non-executable launcher: {program.name}')
    for name in ('pop2/launcher/harbour.npz', *LAUNCHER_MUSIC):
        if not (data / name).is_file() or (data / name).read_bytes() != (ROOT / name).read_bytes():
            raise ValueError(f'Missing or changed launcher resource: {name}')
    return program


def validate_bundle(directory, executable, extras=None):
    mac = extras is not None
    code, data = build_slang_unix.locations(directory, mac)
    allowed = {data / build_slang.PREFIX / name for name in build_slang.FILES}
    for path in directory.rglob('*'):
        if path.is_relative_to(data / 'shaders'):
            if path.is_symlink() or (not path.is_dir() and path not in allowed):
                raise ValueError(f'Unexpected bundled shader: {path.name}')
            continue
        if not path.is_file() or path.is_symlink():
            continue
        relative = path.relative_to(directory)
        if (path.suffix.lower() in FORBIDDEN_SUFFIXES
                or any(part.lower() in ('assets', 'rendered', '.venv', 'saves', 'portable') for part in relative.parts)):
            raise ValueError(f'Private/imported data must not be distributed: {relative}')
        if path.suffix.lower() in ('.exe', '.dll'):
            raise ValueError(f'Windows binary in a Linux/macOS build: {relative}')
    renderers = [path for path in directory.rglob('vendor/smssynth/smssynth')
                 if path.is_file() and not path.is_symlink()]
    if not renderers:
        raise ValueError('The MIDI renderer is missing from the build')
    if not any(path.is_file() for path in directory.rglob(f'vendor/nuked-opl3/{OPL_LIBRARY.name}')):
        raise ValueError('The OPL emulator (DOS music) is missing from the build')
    if not any(path.is_file() for path in directory.rglob(f'vendor/munt/{MT32_LIBRARY.name}')):
        raise ValueError('The MT-32 emulator (DOS MT-32 music) is missing from the build')
    for path in (executable, *renderers):
        if not (path.is_file() and path.stat().st_mode & 0o111):
            raise ValueError(f'Missing or non-executable program: {path.relative_to(directory)}')
    build_ffmpeg.validate(code / 'vendor/ffmpeg/ffmpeg', extras or directory)
    info = json.loads(((extras or directory) / 'BUILD-INFO.json').read_text('utf-8'))
    build_slang_unix.validate(directory, extras or directory, info['slang']['library_sha256'], mac=mac)


def build(version, output):
    if sys.platform not in ('linux', 'darwin'):
        raise RuntimeError('Build Linux packages on Linux and macOS packages on macOS')
    if not (RENDERER.is_file() and RENDERER.stat().st_mode & 0o111):
        raise RuntimeError('Build the MIDI renderer first: sh tools/build_smssynth.sh')
    version = validate_version(version)
    # The OPL emulator builds in a second from vendor/nuked-opl3.
    subprocess.run([sys.executable, '-m', 'tools.build_opl'], cwd=ROOT, check=True)
    # The MT-32 emulator takes about a minute, from vendor/munt.
    subprocess.run([sys.executable, '-m', 'tools.build_mt32'], cwd=ROOT, check=True)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    work = Path(tempfile.mkdtemp(prefix='build-', dir=output))
    info = build_info(version)
    info['slang'] = build_slang_unix.prepare(work)
    encoder = build_ffmpeg.prepare(work, output, version)
    info['ffmpeg'] = encoder.info
    info['renderer_sha256'] = hashlib.sha256(RENDERER.read_bytes()).hexdigest()
    info['opl_sha256'] = hashlib.sha256(OPL_LIBRARY.read_bytes()).hexdigest()
    info['mt32_sha256'] = hashlib.sha256(MT32_LIBRARY.read_bytes()).hexdigest()
    info_file = work / 'build-info.json'
    info_file.write_text(json.dumps(info, indent=2) + '\n', encoding='utf-8')
    data = [(str(ROOT / name), str(Path(name).parent)) for name in (*SUPPORT_FILES, *LAUNCHER_MUSIC)]
    data.append((str(info_file), '.'))
    mac = sys.platform == 'darwin'
    spec = work / 'PoP2Mac.spec'
    spec.write_text(f'''
from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata
data = {data!r}
for name in {DEPENDENCIES!r}:
    data += copy_metadata(name, recursive=True)
binaries = collect_dynamic_libs('unicorn', search_patterns=['*.so', '*.so.*', '*.dylib']) + [({str(RENDERER)!r}, 'vendor/smssynth'), ({str(OPL_LIBRARY)!r}, 'vendor/nuked-opl3'), ({str(MT32_LIBRARY)!r}, 'vendor/munt')]
binaries.append(({str(encoder.binary)!r}, 'vendor/ffmpeg'))
a = Analysis([{str(ROOT / 'distribution/desktop_entry.py')!r}], pathex=[{str(ROOT)!r}, {str(work)!r}],
             datas=data, binaries=binaries, hiddenimports={HIDDEN_IMPORTS!r},
             excludes=['pytest', 'IPython'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='PoP2Mac', console=False, upx=False,
          icon={str(ROOT / 'pop2/icons/prince.png')!r})
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='PoP2Mac')
if {mac!r}:
    app = BUNDLE(coll, name='PoP2Mac.app', icon={str(ROOT / 'pop2/icons/prince.png')!r},
                 bundle_identifier='io.github.pessegos.pop2mac',
                 info_plist={{'CFBundleDisplayName': 'Prince of Persia 2',
                              'CFBundleShortVersionString': {version!r},
                              'NSHighResolutionCapable': True,
                              'LSMinimumSystemVersion': '13.3'}})
''', encoding='utf-8')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--distpath', str(work / 'dist'),
                    '--workpath', str(work / 'cache'), str(spec)], cwd=ROOT, check=True)
    folder = work / 'dist/PoP2Mac'
    extras = work / 'package'
    extras.mkdir()
    shutil.copy2(ROOT / 'LICENSE', extras / 'LICENSE')
    shutil.copy2(ROOT / 'distribution/README-unix.txt', extras / 'README.txt')
    shutil.copy2(ROOT / 'docs/PoP2-Mac.lss', extras / 'PoP2-Mac.lss')
    shutil.copy2(info_file, extras / 'BUILD-INFO.json')
    # RecompLauncher reads the manifest at the top of the release, beside the
    # program (the folder around everything is unwrapped).
    shutil.copy2(ROOT / 'distribution/recomplauncher.json', extras / 'recomplauncher.json')
    copy_notices(extras)
    encoder.install_notices(extras)
    renderer_notices = extras / 'licenses/smssynth'
    renderer_notices.mkdir(parents=True)
    for name in RENDERER_NOTICES:
        shutil.copy2(ROOT / 'vendor/smssynth' / name, renderer_notices / name)
    opl_notices = extras / 'licenses/nuked-opl3'
    opl_notices.mkdir(parents=True)
    for name in OPL_NOTICES:
        shutil.copy2(ROOT / 'vendor/nuked-opl3' / name, opl_notices / name)
    mt32_notices = extras / 'licenses/munt'
    mt32_notices.mkdir(parents=True)
    for name in MT32_NOTICES:
        shutil.copy2(ROOT / 'vendor/munt' / name, mt32_notices / name)
    name = target_name(version)
    app = work / 'dist/PoP2Mac.app' if mac else folder
    build_slang_unix.install(app, extras, mac=mac)
    if mac:
        validate_bundle(app, app / 'Contents/MacOS/PoP2Mac', extras)
        staging = work / 'zip/PoP2Mac'
        staging.mkdir(parents=True)
        # ditto keeps the app's symlinks, permissions and signature intact.
        subprocess.run(['ditto', str(app), str(staging / 'PoP2Mac.app')], check=True)
        build_mac_launcher(app, staging)
        validate_launcher(staging, mac=True)
        for item in extras.iterdir():
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, staging / item.name)
        archive = output / f'{name}.zip'
        archive.unlink(missing_ok=True)
        subprocess.run(['ditto', '-c', '-k', '--sequesterRsrc', '--keepParent', str(staging),
                        str(archive)], check=True)
        bundle = app
    else:
        for item in extras.iterdir():
            (shutil.copytree if item.is_dir() else shutil.copy2)(item, folder / item.name)
        shutil.copy2(ROOT / 'pop2/icons/prince.png', folder / 'PoP2Mac.png')
        # A symlink would be resolved by PyInstaller before sys.executable
        # is inspected. Both real programs share the same _internal folder.
        shutil.copy2(folder / 'PoP2Mac', folder / LAUNCHER)
        validate_launcher(folder, mac=False)
        validate_bundle(folder, folder / 'PoP2Mac')
        archive = output / f'{name}.tar.gz'
        with tarfile.open(archive, 'w:gz') as target:
            target.add(folder, arcname='PoP2Mac')
        bundle = folder
    checksum = hashlib.sha256(archive.read_bytes()).hexdigest()
    build_ffmpeg.check_source(archive, info['ffmpeg'])
    Path(f'{archive}.sha256').write_text(f'{checksum}  {archive.name}\n', encoding='ascii')
    print(json.dumps(dict(archive=str(archive), sha256=checksum, bundle=str(bundle))), flush=True)
    return archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', default='dev')
    parser.add_argument('--output', type=Path,
                        default=ROOT / 'rendered' / ('macos' if sys.platform == 'darwin' else 'linux'))
    args = parser.parse_args()
    build(args.version, args.output)


if __name__ == '__main__':
    main()
