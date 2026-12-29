"""Unix Slang packaging contracts with local fixtures and no game files."""

import hashlib
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.slang import abi
from tools import build_slang as shaders
from tools import build_slang_unix as native


def sha(data):
    return hashlib.sha256(data).hexdigest()


class NativePackageTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.library = self.root / native.RELATIVE
        self.library.parent.mkdir(parents=True)
        self.library.write_bytes(b'local OpenGL runtime')
        self.pin = self.library.with_suffix(self.library.suffix + '.sha256')
        self.digest = sha(self.library.read_bytes())
        self.pin.write_text(self.digest + '\n', encoding='ascii')
        for mock in (patch.object(native, 'LIBRARY', self.library), patch.object(native, 'PIN', self.pin),
                     patch.object(shaders, 'ROOT', self.root), patch.object(shaders, 'urlopen', side_effect=AssertionError)):
            mock.start()
            self.addCleanup(mock.stop)

    def test_build_verifies_the_generated_pin_before_freezing_it(self):
        record = native.prepare(self.root)
        self.assertEqual(record['library_sha256'], self.digest)
        self.assertEqual((self.root / 'pop2_slang_build.py').read_text('ascii'),
                         f'RUNTIME_SHA256 = {self.digest!r}\n')
        self.library.write_bytes(b'other library')
        with self.assertRaisesRegex(ValueError, 'Unexpected Slang'):
            native.prepare(self.root)
        self.pin.unlink()
        with self.assertRaisesRegex(RuntimeError, 'build_slang_unix'):
            native.prepare(self.root)

    def test_no_override_can_supply_its_own_pin(self):
        other = self.root / 'overrides' / self.library.name
        other.parent.mkdir()
        other.write_bytes(b'other library')
        other_pin = other.with_suffix(other.suffix + '.sha256')
        other_pin.write_text(sha(other.read_bytes()), encoding='ascii')
        with patch.object(abi.sys, 'platform', 'linux'), patch.object(abi, 'default_paths', return_value=(self.library, None)), \
                patch.object(abi.C, 'CDLL') as load:
            with self.assertRaisesRegex(abi.ShaderError, 'Unexpected librashader binary'):
                abi.Runtime(other)
            self.pin.write_text(other_pin.read_text('ascii'), encoding='ascii')
            frozen = SimpleNamespace(RUNTIME_SHA256=self.digest)
            with patch.object(abi.sys, 'frozen', True, create=True), patch.dict('sys.modules', pop2_slang_build=frozen):
                with self.assertRaisesRegex(abi.ShaderError, 'Unexpected librashader binary'):
                    abi.Runtime(other)
            load.assert_not_called()

    def test_checkout_and_packages_use_only_the_two_verified_graphs(self):
        cache = self.root / 'rendered/slang' / shaders.REVISION
        files = {name: b'notice' for name in shaders.CREDITS}
        files.update({name: b'shaders = 1\nshader0 = pass.slang\n' for name in shaders.PRESETS})
        files['crt/pass.slang'] = b'#version 450\n'
        for name, data in files.items():
            (cache / name).parent.mkdir(parents=True, exist_ok=True)
            (cache / name).write_bytes(data)
        fingerprints = {}
        for tag, (name, _) in shaders.slang.PRESETS.items():
            with shaders.snapshot(cache, cache / 'crt' / name) as graph:
                fingerprints[tag] = graph.fingerprint
        with patch.object(shaders, 'FILES', {name: sha(data) for name, data in files.items()}), \
                patch.dict(shaders.slang.SHIPPED, fingerprints):
            native.checkout_presets()
            user = self.root / shaders.PREFIX
            (user / 'extra.slangp').write_bytes(b'private')
            native.checkout_presets()
            (user / 'crt/pass.slang').write_bytes(b'edited')
            with self.assertRaisesRegex(ValueError, 'Unexpected Slang'):
                native.checkout_presets()
            self.assertEqual((user / 'crt/pass.slang').read_bytes(), b'edited')
            for mac in (False, True):
                with self.subTest(mac=mac), patch.object(native.subprocess, 'run') as command:
                    root = self.root / ('Mac package' if mac else 'Linux package')
                    directory = root / 'Moved game.app' if mac else root
                    native.install(directory, root, mac=mac)
                    native.validate(directory, root, self.digest, mac=mac)
                    code, data = native.locations(directory, mac)
                    self.assertFalse((data / shaders.PREFIX / 'extra.slangp').exists())
                    if mac:
                        self.assertEqual(command.call_count, 2)
                        self.assertIn('--verify', command.call_args.args[0])
                    else:
                        command.assert_not_called()
                    for path in (root / shaders.NOTICES / native.LIBC, code / native.RELATIVE,
                                 data / shaders.PREFIX / 'crt/pass.slang'):
                        original = path.read_bytes()
                        path.write_bytes(b'changed')
                        with self.assertRaisesRegex(ValueError, 'Slang'):
                            native.validate(directory, root, self.digest, mac=mac)
                        path.write_bytes(original)
