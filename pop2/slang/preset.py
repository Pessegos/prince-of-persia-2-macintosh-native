"""Copy a small, deliberately restricted Slang dependency graph for a trusted local preset.

Only generated filenames reach the native parser. Resolve references relative
to the file defining each key, including shared headers above the CRT folder.
This is input validation, not a sandbox for running untrusted GPU programs.
"""

import hashlib
import json
import math
import re
from contextlib import contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory

from PIL import Image

IDENT = r'[A-Za-z_][A-Za-z_0-9]*'
KEY = re.compile(rf'({IDENT})\s*=\s*(?:"([^"]*)"|([^"#]+?))\s*(?:#.*)?')
REFERENCE = re.compile(r'#reference\s+"([^"]+)"\s*(?:(?:#|//).*)?')
INCLUDE = re.compile(r'\s*#\s*include\s+"([^"]+)"\s*(?://.*)?')
NUMBER = re.compile(r'[-+]?(?:[0-9]+\.?[0-9]*|\.[0-9]+)(?:[Ee][-+]?[0-9]+)?')
LIMIT = 4096
MAX_PIXELS = 4096 * 2304


class TemporalPreset(ValueError):
    """This backend cannot reliably clear frame history on a scene change."""


def dimensions(size):
    if (len(size) != 2 or any(type(n) is not int or not 1 <= n <= LIMIT for n in size)
            or math.prod(size) > MAX_PIXELS):
        raise ValueError(f'Unsupported image size {size}')


@dataclass(frozen=True)
class Snapshot:
    preset: Path
    files: dict
    scales: tuple
    textures: int
    temporal: bool

    @property
    def fingerprint(self):
        # Automatic reuse requires the entire tree the player last previewed.
        manifest = json.dumps(self.files, sort_keys=True, separators=(',', ':'))
        return hashlib.sha256(manifest.encode('ascii')).hexdigest()

    def check_size(self, source, viewport):
        dimensions(source)
        dimensions(viewport)
        pixels = 0
        previous = source
        for axes in self.scales:
            size = []
            for axis, (kind, factor) in enumerate(axes):
                basis = {'absolute': 1, 'source': previous[axis], 'viewport': viewport[axis],
                         'original': source[axis]}[kind]
                size.append(max(1, math.ceil(basis * factor)))
            dimensions(size)
            pixels += math.prod(size)
            if pixels > 64_000_000:
                raise ValueError('Combined pass sizes exceed the preset budget')
            previous = size


class _Builder:
    def __init__(self, root, folder):
        self.root = root.resolve(strict=True)
        self.folder = folder
        self.files = {}
        self.generated = {}
        self.paths = {}
        self.temporal = False
        self.feedback_names = ()
        self.expanded_bytes = self.texture_pixels = self.references = 0

    def path(self, parent, value):
        name = PureWindowsPath(value)
        if (name.anchor or any(c in value for c in ':$%\0')
                or any(p != '..' and p.endswith((' ', '.')) for p in name.parts)):
            raise ValueError(f'Expected a relative resource name: {value}')
        return parent.joinpath(*name.parts)

    def visit(self, path, stack, suffixes):
        if path not in self.paths:
            self.paths[path] = path.resolve(strict=True)
        path = self.paths[path]
        if not path.is_relative_to(self.root) or path.suffix.lower() not in suffixes:
            raise ValueError(f'Resource outside tree or wrong file type: {path.name}')
        if path in stack or len(stack) >= 24:
            raise ValueError(f'Cycle or excessive nesting at {path.name}')
        if path not in self.files:
            if not path.is_file() or len(self.files) >= 128 or path.stat().st_size > 8 * 1024**2:
                raise ValueError('Resource limit exceeded')
            data = path.read_bytes()
            self.files[path] = data
            if sum(map(len, self.files.values())) > 32 * 1024**2:
                raise ValueError('Preset exceeds 32 MiB')
        return path, self.files[path]

    def read_preset(self, path, stack=()):
        path, data = self.visit(path, stack, {'.slangp'})
        self.references += 1
        if self.references > 16 or len(data) > 65536:
            raise ValueError('Preset or reference limit exceeded')
        values = {}
        inherited = {}
        if b'\0' in data:
            raise ValueError('NUL in preset')
        for raw in data.decode('utf-8-sig').splitlines():
            line = raw.strip()
            if line.startswith('#reference'):
                match = REFERENCE.fullmatch(line)
                if not match or inherited:
                    raise ValueError('Expected one quoted parent preset')
                parent = self.path(path.parent, match[1])
                inherited = self.read_preset(parent, (*stack, path))
            elif line and not line.startswith(('#', '//')):
                match = KEY.fullmatch(line)
                if not match or match[1] in values:
                    raise ValueError(f'Invalid or repeated assignment: {line[:64]}')
                value = match[2] if match[2] is not None else match[3]
                if not value and not re.fullmatch(r'alias[0-9]+', match[1]):
                    raise ValueError(f'Empty value for {match[1]}')
                values[match[1]] = (value, path.parent)
        return inherited | values

    def shader(self, path, stack=()):
        path, data = self.visit(path, stack, {'.h', '.inc', '.glsl'} if stack else {'.slang'})
        # Repeated includes are common across passes. Still charge their full
        # transitive cost and depth each time a previously staged file is used.
        if path in self.generated:
            name, cost, depth = self.generated[path]
            if len(stack) + depth > 24 or self.expanded_bytes + cost > 16 * 1024**2:
                raise ValueError('Expanded shader dependencies exceed the preset budget')
            self.expanded_bytes += cost
            return name, depth
        before = self.expanded_bytes
        depth = 1
        self.expanded_bytes += len(data) + 128
        if self.expanded_bytes > 16 * 1024**2:
            raise ValueError('Expanded shader sources exceed 16 MiB')
        if (re.search(rb'OriginalHistory|PassFeedback|Feedback[0-9]', data)
                or any(name in data for name in self.feedback_names)):
            self.temporal = True
        lines = []
        for line in data.decode('utf-8-sig').splitlines():
            if match := INCLUDE.fullmatch(line):
                target, child_depth = self.shader(self.path(path.parent, match[1]), (*stack, path))
                depth = max(depth, child_depth + 1)
                line = f'#include "{target}"'
            elif re.match(r'\s*#\s*(?:include|pragma\s+include)', line) or '\0' in line:
                raise ValueError('Unsupported include directive')
            lines.append(line)
        name = f's{len(self.generated)}{path.suffix}'
        (self.folder / name).write_text('\n'.join(lines) + '\n', encoding='utf-8')
        self.generated[path] = name, self.expanded_bytes - before, depth
        return name, depth

    def texture(self, path, index):
        path, data = self.visit(path, (), {'.png'})
        with Image.open(BytesIO(data), formats=['PNG']) as image:
            dimensions(image.size)
            self.texture_pixels += math.prod(image.size)
            if self.texture_pixels > 16_777_216:
                raise ValueError('Combined texture limit exceeded')
            image.verify()
        name = f't{index}.png'
        (self.folder / name).write_bytes(data)
        return name

    def build(self, preset):
        values = self.read_preset(preset)
        settings = {k: v for k, (v, _) in values.items()}
        if 'feedback_pass' in settings:
            raise TemporalPreset('Feedback is not supported')
        count = int(settings.get('shaders', 0))
        if not 1 <= count <= 16 or str(count) != settings.get('shaders'):
            raise ValueError('Expected 1 to 16 shader passes')
        # A pass may sample a later pass's previous frame via its alias.
        # Collect every alias before walking even the first include.
        self.feedback_names = tuple((name + 'Feedback').encode() for i in range(count)
                                    if (name := settings.get(f'alias{i}')))
        names = settings['textures'].split(';') if 'textures' in settings else []
        if len(set(names)) != len(names) or len(names) > 16:
            raise ValueError('Invalid texture list')
        bool_keys = set()
        wrap_keys = set()
        handled = {'shaders', 'textures', 'parameters'}
        scales = []

        def resource(key):
            if key not in values:
                raise ValueError(f'Missing {key}')
            value, directory = values[key]
            handled.add(key)
            return self.path(directory, value)

        for i in range(count):
            key = f'shader{i}'
            settings[key], _ = self.shader(resource(key))
            bool_keys.update(f'{k}{i}' for k in ('filter_linear', 'mipmap_input', 'srgb_framebuffer',
                                                 'float_framebuffer'))
            wrap_keys.add(f'wrap_mode{i}')
            alias = f'alias{i}'
            if alias in settings:
                if settings[alias] and not re.fullmatch(IDENT, settings[alias]):
                    raise ValueError(f'Invalid {alias}')
                handled.add(alias)
            axes = []
            for axis in ('_x', '_y'):
                pair = []
                for key, default in [('scale_type', 'source'), ('scale', '1')]:
                    general, specific = f'{key}{i}', f'{key}{axis}{i}'
                    if general in settings and specific in settings:
                        raise ValueError('Ambiguous axis scale')
                    pair.append(settings.get(general, settings.get(specific, default)))
                    handled.update((general, specific))
                kind, text = pair
                if kind not in ('absolute', 'viewport', 'source', 'original') or not NUMBER.fullmatch(text):
                    raise ValueError(f'Unsupported scale on pass {i}')
                factor = float(text)
                if not .001 <= factor <= (LIMIT if kind == 'absolute' else 8):
                    raise ValueError(f'Invalid scale on pass {i}')
                if kind == 'absolute' and not re.fullmatch(r'[0-9]+(?:\.0+)?', text):
                    raise ValueError('Expected integer dimensions')
                axes.append((kind, factor))
            scales.append(tuple(axes))
        if settings.get('mipmap_input0') == 'true':
            raise ValueError('The game supplies only source level zero')
        for i, name in enumerate(names):
            if not re.fullmatch(IDENT, name) or name in handled | bool_keys | wrap_keys:
                raise ValueError('Invalid texture name')
            settings[name] = self.texture(resource(name), i)
            bool_keys.update((name + '_linear', name + '_mipmap'))
            wrap_keys.add(name + '_wrap_mode')
        # librashader resolves declared parameters before most pass settings.
        # A declaration must never turn a scale or texture into a parameter.
        if 'parameters' in settings:
            declared = [v.strip() for v in settings['parameters'].split(';')]
            if (len(declared) > 1024 or any(not re.fullmatch(IDENT, v) for v in declared)
                    or not set(declared).isdisjoint(handled | bool_keys | wrap_keys)):
                raise ValueError('Invalid parameter declaration')
        for key in settings.keys() - handled:
            value = settings[key]
            if key in bool_keys:
                valid = value in ('true', 'false')
            elif key in wrap_keys:
                valid = value in ('repeat', 'clamp_to_border', 'clamp_to_edge', 'mirrored_repeat')
            else:
                valid = (not key.startswith(('shader', 'scale', 'texture', 'alias', 'feedback_pass'))
                         and NUMBER.fullmatch(value) and abs(float(value)) <= 65536)
            if not valid:
                raise ValueError(f'Unsupported preset setting: {key}')
        target = self.folder / 'trial.slangp'
        target.write_text(''.join(f'{k} = "{v}"\n' for k, v in settings.items()), encoding='utf-8')
        hashes = {p.relative_to(self.root).as_posix(): hashlib.sha256(b).hexdigest()
                  for p, b in self.files.items()}
        return Snapshot(target, hashes, tuple(scales), len(names), self.temporal)


@contextmanager
def snapshot(root, preset, *, parent=None):
    """Keep the original tree read-only and use a private, bounded snapshot."""
    with TemporaryDirectory(prefix='slang-', dir=parent) as tmp:
        yield _Builder(Path(root), Path(tmp)).build(Path(preset))
