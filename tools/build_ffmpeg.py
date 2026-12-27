"""Build the standalone, offline MP4 encoder and its matching source download.

Only the packagers use this module. Nothing is fetched or compiled at play time.
"""

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'tools/build_ffmpeg.sh'
INSTRUCTIONS = ROOT / 'distribution/FFmpeg.txt'
FFMPEG = 'ffmpeg-9.1'
VPX = 'libvpx-1.17.0'
OPUS = 'opus-1.6.1'
NV = 'nv-codec-headers-n12.1.14.1'
VPL = 'libvpl-2.15.0'
# Original release archives. See docs/CLIP_ENCODER.md for provenance.
SOURCES = {
    f'{FFMPEG}.tar.xz': (
        '1a4d394ae63d190a526cd052eb4415c156b5c5e2df37efab41a7de0b8fde2433',
        'https://ffmpeg.org/releases/ffmpeg-9.1.tar.xz'),
    f'{VPX}.tar.gz': (
        '1020f184046187baa2985dbde38e0691f49c44088bca7a1842b0236c6081dc0a',
        'https://github.com/webmproject/libvpx/archive/refs/tags/v1.17.0.tar.gz'),
    f'{OPUS}.tar.gz': (
        '6ffcb593207be92584df15b32466ed64bbec99109f007c82205f0194572411a1',
        'https://ftp.osuosl.org/pub/xiph/releases/opus/opus-1.6.1.tar.gz',
        'https://downloads.xiph.org/releases/opus/opus-1.6.1.tar.gz'),
    'nv-codec-headers-12.1.14.1.tar.gz': (
        'f40c8a27417eb2688412da32985e382e811196311c4d103d1fcaafad2876cfc1',
        'https://codeload.github.com/FFmpeg/nv-codec-headers/tar.gz/refs/tags/n12.1.14.1'),
    # This package contains just the public headers and license. No drivers,
    # samples or binary SDKs from the full AMF distribution.
    'mingw-w64-x86_64-amf-headers-1.5.3-1-any.pkg.tar.zst': (
        '700a92396daeb47f7998382f27d08d099f3c1a3ffa06f52970a5f605be3daa7c',
        'https://repo.msys2.org/mingw/mingw64/mingw-w64-x86_64-amf-headers-1.5.3-1-any.pkg.tar.zst'),
    f'{VPL}.tar.gz': (
        '7218c3b8206b123204c3827ce0cf7c008d5c693c1f58ab461958d05fe6f847b3',
        'https://codeload.github.com/intel/libvpl/tar.gz/refs/tags/v2.15.0'),
}
NOTICES = ('COPYING.LGPLv2.1', 'LICENSE.md', 'CREDITS', 'additional-notices.txt',
           'libvpx/LICENSE', 'libvpx/PATENTS', 'libvpx/nalloc-LICENSE', 'opus/COPYING',
           'build_ffmpeg.sh', 'FFmpeg.txt', 'SOURCE.txt', 'gpu-headers.txt')
PROGRAM = 'ffmpeg.exe' if sys.platform == 'win32' else 'ffmpeg'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def sources(cache):
    cache.mkdir(parents=True, exist_ok=True)
    for name, (expected, *urls) in SOURCES.items():
        path = cache / name
        if not path.is_file():
            for url in urls:
                try:
                    with urlopen(url, timeout=90) as response:
                        data = response.read(20 * 1024 * 1024)
                    break
                except OSError:
                    if url == urls[-1]:
                        raise
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(f'Unexpected download for {name}')
            path.write_bytes(data)
        if digest(path) != expected:
            raise ValueError(f'Invalid cached encoder source: {name}')
        yield path


def source_archive(destination, archives, script=SCRIPT):
    """Same bytes on every platform, including Windows checkouts with CRLF."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    entries = {p.name: p.read_bytes() for p in archives}
    for path in (script, INSTRUCTIONS, ROOT / 'LICENSE'):
        entries[path.name] = path.read_bytes().replace(b'\r\n', b'\n')
    entries['SHA256SUMS'] = ''.join(f'{hashlib.sha256(data).hexdigest()}  {name}\n'
                                    for name, data in entries.items()).encode('ascii')
    with ZipFile(destination, 'w') as archive:
        for name, data in entries.items():
            entry = ZipInfo(f'FFmpeg-source/{name}')
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, data)


def check_source(game_archive, info):
    """Audit the sidecar next to a package without extracting or running it."""
    name = info['source']
    if Path(name).name != name or not name.endswith('-source.zip'):
        raise ValueError('Invalid FFmpeg source archive name')
    source = Path(game_archive).parent / 'source' / name
    if not source.is_file() or digest(source) != info['source_sha256']:
        raise ValueError(f'Missing or mismatched corresponding source: {name}')
    with ZipFile(source) as archive:
        for item, (expected, *_) in SOURCES.items():
            if hashlib.sha256(archive.read('FFmpeg-source/' + item)).hexdigest() != expected:
                raise ValueError(f'Wrong upstream source: {item}')
        if not archive.read('FFmpeg-source/build_ffmpeg.sh'):
            raise ValueError('Missing FFmpeg build script')


def inspect_encoder(binary):
    def output(option):
        return subprocess.check_output([str(binary), '-hide_banner', option], text=True,
                                       stderr=subprocess.STDOUT, timeout=30)

    version = output('-version')
    if (not version.startswith('ffmpeg version 9.1 ') or '--disable-network' not in version
            or any(flag in version for flag in ('--enable-gpl', '--enable-nonfree', '--enable-version3'))
            or 'GNU Lesser General Public' not in output('-L')):
        raise ValueError('Unexpected FFmpeg version, network or license configuration')
    protocols = {line.strip() for line in output('-protocols').splitlines() if line.startswith(' ')}
    if protocols != {'file', 'pipe'}:
        raise ValueError(f'Unexpected FFmpeg protocols: {protocols}')
    encoders = set(re.findall(r'^ [VAS]\S{5}\s+([\w-]+)', output('-encoders'), re.MULTILINE))
    required = {'libvpx-vp9', 'libopus'}
    if sys.platform in ('win32', 'linux'):
        required.update(('h264_nvenc', 'h264_amf'))
    if sys.platform == 'win32':
        required.update(('h264_mf', 'aac_mf', 'h264_qsv'))
    if sys.platform == 'darwin':
        required.update(('h264_videotoolbox', 'aac_at'))
    if encoders != required:
        raise ValueError(f'Unexpected FFmpeg encoders: {encoders}, expected {required}')
    return sorted(encoders)


def additional_notices(folder):
    """Keep the original permissive notices from the enabled FFmpeg code."""
    text = ['This software is based in part on the work of the Independent JPEG Group.']
    for name in ('libavcodec/jfdctfst.c', 'libavcodec/jfdctint_template.c', 'libavcodec/jrevdct.c',
                 'libavutil/adler32.c', 'libavutil/avsscanf.c', 'libavutil/fixed_dsp.c',
                 'libavutil/fixed_dsp.h', 'libavutil/mathematics.c', 'libavutil/uuid.c'):
        comments = re.findall(r'/\*.*?\*/', (folder / name).read_text(encoding='utf-8'), re.S)
        notices = [part for part in comments if re.search(
            'permission is (hereby )?granted|redistribution and use', part, re.I)]
        if not notices:
            raise ValueError(f'Check upstream notices in {name}')
        text.extend((name, *notices))
    return '\n\n'.join(text) + '\n'


def msys_root():
    return Path(os.environ.get('POP2_MSYS2') or 'C:/msys64')


def windows_environment(notices, env):
    root = msys_root()
    shell = root / 'usr/bin/bash.exe'
    flavor = next((name for name in ('ucrt64', 'mingw64') if (root / name / 'bin/gcc.exe').is_file()), None)
    if not shell.is_file() or not flavor:
        raise RuntimeError('Building FFmpeg needs MSYS2 with GCC. See docs/WINDOWS_BUILDS.md')
    tools = [root / flavor / 'bin', root / 'usr/bin']
    if not any((folder / 'nasm.exe').is_file() for folder in tools):
        # A local build environment can supply the assembler without
        # modifying the machine's MSYS2 install or inheriting all of PATH.
        scripts = Path(sys.executable).parent
        if sys.prefix == sys.base_prefix or not (scripts / 'nasm.exe').is_file():
            raise RuntimeError('Building FFmpeg needs NASM. See docs/WINDOWS_BUILDS.md')
        tools.append(scripts)
    env.update(MSYSTEM=flavor.upper(), CHERE_INVOKING='1',
               PATH=os.pathsep.join(map(str, tools)))
    licenses = root / flavor / 'share/licenses'
    for name in ('crt', 'libgcc', 'libstdc++', 'libwinpthread'):
        shutil.copytree(licenses / name, notices / 'mingw-w64' / name)
    return [str(shell), '--noprofile', '--norc']


def build(work, notices, archives):
    for path in archives:
        shutil.copyfile(path, work / path.name)
    shutil.copyfile(SCRIPT, notices / SCRIPT.name)
    shutil.copyfile(notices / SCRIPT.name, work / SCRIPT.name)
    env = dict(os.environ, JOBS=str(min(os.cpu_count() or 2, 8)), LC_ALL='C')
    shell = windows_environment(notices, env) if sys.platform == 'win32' else ['sh']
    subprocess.run([*shell, SCRIPT.name], env=env, cwd=work, check=True)
    binary = work / FFMPEG / PROGRAM
    contents = binary.read_bytes().lower()
    for path in {work, work.resolve(), ROOT}:
        if path.as_posix().lower().encode() in contents or str(path).lower().encode() in contents:
            raise ValueError('Build path leaked into FFmpeg')

    for name in ('COPYING.LGPLv2.1', 'LICENSE.md', 'CREDITS'):
        shutil.copyfile(work / FFMPEG / name, notices / name)
    (notices / 'additional-notices.txt').write_text(additional_notices(work / FFMPEG), encoding='utf-8')
    (notices / 'libvpx').mkdir()
    for name in ('LICENSE', 'PATENTS'):
        shutil.copyfile(work / VPX / name, notices / 'libvpx' / name)
    shutil.copyfile(work / VPX / 'third_party/nalloc/LICENSE', notices / 'libvpx/nalloc-LICENSE')
    (notices / 'opus').mkdir()
    shutil.copyfile(work / OPUS / 'COPYING', notices / 'opus/COPYING')
    licenses = []
    if sys.platform in ('win32', 'linux'):
        for header in sorted((work / NV / 'include/ffnvcodec').glob('*.h')):
            licenses.extend((header.name, header.read_text('utf-8').split('*/', 1)[0] + '*/'))
        licenses.append((work / 'mingw64/share/licenses/amf-headers/LICENSE').read_text('utf-8'))
    if sys.platform == 'win32':
        licenses.append((work / VPL / 'LICENSE').read_text('utf-8'))
    (notices / 'gpu-headers.txt').write_text(
        '\n'.join(licenses) if licenses else 'VideoToolbox is provided by macOS.\n', encoding='utf-8')
    return binary


@dataclass(frozen=True)
class Encoder:
    binary: Path
    notices: Path
    info: dict

    def install_notices(self, package):
        shutil.copytree(self.notices, package / 'licenses/FFmpeg')


def prepare(work, output, version):
    """Use only the pinned inputs, even when reusing the download cache."""
    archives = list(sources(ROOT / 'rendered/ffmpeg'))
    folder = work / 'clip-encoder'
    notices = folder / 'licenses'
    notices.mkdir(parents=True)
    binary = folder / PROGRAM
    archive = output / 'source' / f'FFmpeg-9.1-PoP2Mac-{version}-source.zip'
    # The upstream makefiles do not support spaces in the build directory.
    scratch = None
    if ' ' in tempfile.gettempdir():
        scratch = msys_root() / 'tmp' if sys.platform == 'win32' else Path('/tmp')
    with tempfile.TemporaryDirectory(prefix='pop2-ffmpeg-', dir=scratch) as name:
        stage = Path(name)
        shutil.copy2(build(stage, notices, archives), binary)
        encoders = inspect_encoder(binary)
        # Ship the exact copies used by this build, even if a different
        # checkout or a later edit changes the original build script.
        source_archive(archive, list(sources(stage)), notices / SCRIPT.name)
    checksum = digest(archive)
    info = dict(version='9.1', license='LGPL-2.1-or-later', encoders=encoders,
                built_sha256=digest(binary), source=archive.name, source_sha256=checksum)
    shutil.copyfile(INSTRUCTIONS, notices / INSTRUCTIONS.name)
    releases = 'https://github.com/Pessegos/prince-of-persia-2-macintosh-native/releases'
    if re.match(r'^v[0-9]', version):
        releases += f'/tag/{version}'
    (notices / 'SOURCE.txt').write_text(
        f'Get {archive.name} alongside the game in the same release or build artifact.\n'
        f'{releases}\nSHA-256  {checksum}\n\nSee FFmpeg.txt for licenses and rebuild instructions.\n',
        encoding='utf-8')
    print(f'Distribute {archive} alongside the game (SHA-256 {checksum}).', flush=True)
    return Encoder(binary, notices, info)


def validate(binary, package):
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise ValueError(f'Missing or non-executable bundled FFmpeg: {binary.name}')
    for name in NOTICES:
        path = package / 'licenses/FFmpeg' / name
        if not path.is_file() or not path.stat().st_size:
            raise ValueError(f'Missing FFmpeg notice: {name}')
