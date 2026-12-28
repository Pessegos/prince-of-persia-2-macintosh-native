"""Recreate the notices and corresponding source after an OpenGL build. See README.md."""

import argparse
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import tarfile
import tomllib
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED


LOCK = 'dcec8cd616d9572ff347127fd4026f23ee2a8d881ec02027e733675e106a2661'
NOTICE = re.compile(r'(?i)^(copying|licen[cs]e|notice|copyright|unlicense|authors|patents)')
MPL = {'smartstring-1.0.1', 'persy-1.7.1'}


def collect(source, registry, rust, mingw, output):
    lock = (source / 'Cargo.lock').read_bytes()
    if sha256(lock).hexdigest() != LOCK:
        raise ValueError('Expected the upstream 0.12.0 Cargo.lock')
    checksums = {p['name'] + '-' + p['version']: p['checksum']
                 for p in tomllib.loads(lock.decode())['package'] if 'checksum' in p}
    tree = subprocess.check_output([
        'cargo', 'tree', '--locked', '--offline', '--prefix', 'none', '--edges', 'normal,build',
        '--format', '{p}', '-p', 'librashader-capi', '--no-default-features', '--features', 'runtime-opengl'
    ], cwd=source, text=True)
    names = {line.split()[0] + '-' + line.split()[1][1:] for line in tree.splitlines()}
    crates = names.intersection(checksums)
    if len(crates) != 131 or len(names) != 141 or not MPL <= crates:
        raise ValueError('Review the changed target dependency graph')

    files = {}
    index = []
    for name in sorted(crates):
        package = registry / (name + '.crate')
        if sha256(package.read_bytes()).hexdigest() != checksums[name]:
            raise ValueError(name)
        with tarfile.open(package) as archive:
            meta = tomllib.loads(archive.extractfile(f'{name}/Cargo.toml').read().decode())['package']
            license_id = meta['license']
            if ('MPL' in license_id) != (name in MPL):
                raise ValueError(name)
            index.append(f"{name} | {license_id} | https://crates.io/crates/{meta['name']}/{meta['version']}")
            if name in MPL:
                files['source/' + package.name] = package.read_bytes()
            # Keep bundled native notices, including glslang and SPIRV-Cross,
            # Unicode data and the WHATWG BSD terms, alongside crate licenses.
            copyrights = set()
            for item in archive:
                if not item.isfile():
                    continue
                path = Path(item.name)
                if (NOTICE.match(path.name) or 'LICENSES' in path.parts) and not path.name.endswith('.cfg'):
                    files['crates/' + item.name] = archive.extractfile(item).read()
                if '/native/' in item.name and path.suffix in ('.h', '.hpp', '.c', '.cpp', '.y'):
                    for line in archive.extractfile(item).read().decode('utf-8', 'replace').splitlines():
                        text = line.lstrip(' /*\t')
                        if re.match(r'(?i)^copyright\s+(\(c\)|[0-9])', text):
                            copyrights.add(text.rstrip(' /*\t'))
            if copyrights:
                files[f'crates/{name}/native-copyrights.txt'] = '\n'.join(sorted(copyrights)).encode()
    files['crates/INDEX.txt'] = ('\n'.join(index) + '\n').encode()
    # This MIT-only crate declares its license in Cargo.toml without a separate file.
    files['crates/vec_extract_if_polyfill-0.1.0/MIT.txt'] = (
        b'vec_extract_if_polyfill 0.1.0 - chyyran and contributors\n'
        b'https://github.com/chyyran/vec_extract_if_polyfill/tree/11267b12cc4ec3350026bd496654eb17746eaed6\n\n'
        + (rust / 'rust/licenses/MIT.txt').read_bytes().replace(
            b'<year> <copyright holders>', b'2024 chyyran and contributors'))
    for name in ('rust/COPYRIGHT-library.html', 'COPYING.RUNTIME', 'COPYING3'):
        files['runtime/' + name] = (rust / name).read_bytes()
    for path in (rust / 'rust/licenses').glob('*.txt'):
        files['runtime/rust/licenses/' + path.name] = path.read_bytes()
    for name in ('crt/COPYING', 'crt/COPYING.MinGW-w64-runtime.txt', 'crt/COPYING.MinGW-w64.txt',
                 'libwinpthread/COPYING'):
        files['runtime/mingw-w64/' + name] = (mingw / name).read_bytes()

    # Retain the workspace manifests and Rust sources for the locked build,
    # including build scripts. No test media or example shaders.
    prefix = 'source/librashader-0.12.0/'
    for name in ('Cargo.toml', 'Cargo.lock', 'LICENSE.md', 'LICENSE-GPL.md', 'README.md', '.cargo/config.toml'):
        files[prefix + name] = (source / name).read_bytes()
    for folder in [*source.glob('librashader*'), source / 'xtask', source / 'include']:
        for path in folder.rglob('*'):
            if path.is_file() and path.suffix in ('.rs', '.toml', '.h', '.md'):
                files[prefix + path.relative_to(source).as_posix()] = path.read_bytes()
    with ZipFile(output, 'w') as archive:
        for name, data in sorted(files.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)
    print(sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('source', 'registry', 'rust', 'mingw', 'output'):
        parser.add_argument(key, type=Path)
    collect(**vars(parser.parse_args()))
