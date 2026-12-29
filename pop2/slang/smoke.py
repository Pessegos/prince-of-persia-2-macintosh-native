"""Fresh-install probe run by the dedicated --smoke-shaders process."""

from contextlib import closing
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep

from PIL import Image, ImageChops, ImageStat

from . import SHIPPED, default_paths, installation, preset_root
from .abi import Runtime
from .renderer import standalone_context
from .worker import Presenter, SOURCE


def _external_file(library, root, picture):
    """Test a local file outside the bundle with a known, exact RGB result."""
    with TemporaryDirectory(prefix='Custom CRT ') as folder:
        path = Path(folder) / 'Channel swap.slangp'
        path.write_text('shaders = 1\nshader0 = swap.slang\nfilter_linear0 = false\n', encoding='ascii')
        (path.parent / 'swap.slang').write_text("""#version 450
layout(std140, set=0, binding=0) uniform Globals { mat4 MVP; } g;
#pragma stage vertex
layout(location=0) in vec4 Position;
layout(location=1) in vec2 TexCoord;
layout(location=0) out vec2 uv;
void main() { gl_Position = g.MVP * Position; uv = TexCoord; }
#pragma stage fragment
layout(location=0) in vec2 uv;
layout(location=0) out vec4 pixel;
layout(set=0, binding=2) uniform sampler2D Source;
void main() { pixel = texture(Source, uv).bgra; }
""", encoding='ascii')
        with closing(Presenter(library, preset_root(root, path), path, picture, SOURCE)) as worker:
            while not worker.ready():
                sleep(.005)
            frame = worker.render(picture, SOURCE, 1, timeout=10)
        red, green, blue, alpha = picture.split()
        if frame.tobytes() != Image.merge('RGBA', (blue, green, red, alpha)).tobytes():
            raise RuntimeError('Unexpected pixels from a standalone shader file')
        return sha256(frame.tobytes()).hexdigest()


def smoke_shaders():
    library, root = default_paths()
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
    report['renderer'] = context.info['GL_RENDERER']
    context.release()
    picture = Image.new('RGBA', SOURCE, (110, 55, 17, 255))
    picture.paste((20, 160, 50, 255), (255, 95, 384, 215))
    report['custom'] = _external_file(library, root, picture)
    # Hosted Macs have no GPU. Apple's CPU GL compiler took over eight
    # minutes on the first Royale draw. Only this offline probe may wait
    # that long. The game retains its normal startup and frame deadlines.
    software = report['renderer'] == 'Apple Software Renderer'
    size = (511, 385) if software else (1195, 900)
    report['size'] = size
    for name in ('aperture', 'royale'):
        preset = root / 'crt' / f'crt-{name}.slangp'
        with closing(Presenter(library, root, preset, picture, size, progressive=name == 'royale',
                               expected=SHIPPED['shader_' + name])) as worker:
            while not worker.ready(timeout=1800 if software else 30):
                sleep(.1 if software else .005)
            frame = worker.render(picture, size, 1, timeout=120 if software else 10).convert('RGB')
            if not any(low != high for low, high in frame.getextrema()):
                raise RuntimeError(f'Empty output from {name}')
            if software:
                # Exercise resize and return to an odd viewport in the same
                # process. CPU GL interpolates ties differently on redraw.
                other = worker.render(picture, SOURCE, 1, timeout=120)
                again = worker.render(picture, size, 1, timeout=120).convert('RGB')
                error = ImageStat.Stat(ImageChops.difference(frame, again))
                if (other.size != SOURCE or not any(a != b for a, b in other.getextrema())
                        or max(error.mean) > 1):
                    raise RuntimeError(f'Unexpected resized output from {name}')
            report['rendered'][name] = sha256(frame.tobytes()).hexdigest()
    if len(set(report['rendered'].values())) != 2:
        raise RuntimeError('Expected distinct output from the two CRT shaders')
    return report
