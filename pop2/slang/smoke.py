"""Fresh-install probe run by the dedicated --smoke-shaders process."""

from contextlib import closing
from hashlib import sha256
from time import sleep

from PIL import Image

from pop2.paths import PROJECT_DIR
from . import installation
from .abi import Runtime
from .renderer import standalone_context
from .worker import Presenter, SOURCE


def smoke_shaders():
    folder = PROJECT_DIR / 'shaders'
    library, root = folder / 'librashader.dll', folder / 'shaders_slang'
    if installation() != (library, root):
        raise RuntimeError('Expected the bundled Slang installation')
    runtime = Runtime(library)
    report = dict(abi=[runtime.abi, runtime.api], rendered={})
    # Hosted runners may only provide Microsoft OpenGL 1.1. Never skip
    # library loading, and never suppress a failure after context creation.
    try:
        context = standalone_context()
    except Exception as error:
        return dict(report, unavailable=type(error).__name__)
    report['gl'] = context.version_code
    context.release()
    picture = Image.new('RGBA', SOURCE, (110, 55, 17, 255))
    picture.paste((20, 160, 50, 255), (255, 95, 384, 215))
    size = 1195, 900
    for name in ('aperture', 'royale'):
        preset = root / 'crt' / f'crt-{name}.slangp'
        with closing(Presenter(library, root, preset, picture, size, progressive=name == 'royale')) as worker:
            while not worker.ready():
                sleep(.005)
            frame = worker.render(picture, size, 1, timeout=10).convert('RGB')
            if not any(low != high for low, high in frame.getextrema()):
                raise RuntimeError(f'Empty output from {name}')
            report['rendered'][name] = sha256(frame.tobytes()).hexdigest()
    if len(set(report['rendered'].values())) != 2:
        raise RuntimeError('Expected distinct output from the two CRT shaders')
    return report
