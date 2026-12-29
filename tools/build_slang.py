"""Stage the two source-form CRT presets, their notices and the Windows runtime."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
from urllib.request import urlopen

from pop2 import slang
from pop2.slang.abi import OPENGL_SHA256
from pop2.slang.preset import snapshot


ROOT = Path(__file__).resolve().parents[1]
VENDOR = ROOT / 'vendor/librashader'
REVISION = '16d0b66f03744185bdeb674e068f7702047942e6'
UPSTREAM = f'https://raw.githubusercontent.com/libretro/slang-shaders/{REVISION}/'
MANIFEST = ROOT / 'distribution/slang-files.json'
FILES = json.loads(MANIFEST.read_text('utf-8'))
NOTICES_SHA256 = 'c288441f668d54379cf940ae901cdde2c782faa5ff6ee85e1e197ad8a2c1f64a'
PREFIX = 'shaders/shaders_slang/'
DLL = 'shaders/librashader.dll'
NOTICES = 'licenses/Slang'
CREDITS = ('crt/shaders/crt-royale/LICENSE.TXT', 'crt/shaders/crt-royale/README.TXT')
PRESETS = ('crt/crt-aperture.slangp', 'crt/crt-royale.slangp')


def allowed(name):
    return name == DLL or (name.startswith(PREFIX) and name[len(PREFIX):] in FILES)


def checked(data, expected, name):
    if sha256(data).hexdigest() != expected:
        raise ValueError(f'Unexpected Slang file: {name}')
    return data


def fetch(cache, name):
    """The build cache is never a source of additional archive entries."""
    path = cache / name
    if path.is_file():
        return checked(path.read_bytes(), FILES[name], name)
    for attempt in range(3):
        try:
            with urlopen(UPSTREAM + name, timeout=60) as response:
                data = checked(response.read(2 * 1024 * 1024), FILES[name], name)
            break
        except OSError:
            if attempt == 2:
                raise
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return data


def install_presets(bundle):
    cache = ROOT / 'rendered/slang' / REVISION
    with ThreadPoolExecutor(max_workers=4) as pool:
        for name, data in zip(FILES, pool.map(lambda key: fetch(cache, key), FILES)):
            target = bundle / PREFIX / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)


def install_notices(bundle):
    notices = bundle / NOTICES
    notices.mkdir(parents=True)
    (notices / 'README.md').write_bytes((VENDOR / 'README.md').read_bytes())
    (notices / MANIFEST.name).write_bytes(MANIFEST.read_bytes())
    archive = 'Sources-and-notices.zip'
    (notices / archive).write_bytes(checked((VENDOR / archive).read_bytes(), NOTICES_SHA256, archive))


def install(bundle):
    install_presets(bundle)
    (bundle / DLL).write_bytes(checked((VENDOR / 'librashader.dll').read_bytes(), OPENGL_SHA256, DLL))
    install_notices(bundle)
    return dict(runtime='librashader 0.12.0', backend='OpenGL', dll_sha256=OPENGL_SHA256,
                sources_sha256=NOTICES_SHA256, presets=list(PRESETS), revision=REVISION)


def validate_file(path, expected):
    if path.is_symlink() or not path.is_file():
        raise ValueError(f'Missing Slang file: {path.name}')
    checked(path.read_bytes(), expected, path.name)


def validate(bundle):
    validate_file(bundle / DLL, OPENGL_SHA256)
    validate_notices(bundle)
    validate_presets(bundle)


def validate_notices(bundle):
    validate_file(bundle / NOTICES / 'Sources-and-notices.zip', NOTICES_SHA256)
    for source in (VENDOR / 'README.md', MANIFEST):
        path = bundle / NOTICES / source.name
        if not path.is_file() or path.read_text('utf-8') != source.read_text('utf-8'):
            raise ValueError(f'Missing or changed Slang notice: {source.name}')


def validate_presets(bundle):
    for name, checksum in FILES.items():
        validate_file(bundle / PREFIX / name, checksum)
    # A preset change must neither break the graph nor silently ship unused content.
    root = bundle / PREFIX
    used = set(CREDITS)
    approved = {'crt/' + file: slang.SHIPPED[key] for key, (file, _) in slang.PRESETS.items()}
    for preset in PRESETS:
        with snapshot(root, root / preset) as spec:
            if approved.get(preset) != spec.fingerprint:
                raise ValueError(f'Video export cannot verify the shipped shader: {preset}')
            used.update(spec.files)
    if used != set(FILES):
        raise ValueError('Slang manifest differs from the two preset dependency graphs')
