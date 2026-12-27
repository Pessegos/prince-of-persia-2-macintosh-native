"""No native library or player resources needed for dependency checks."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from pop2.slang.preset import snapshot


class PresetTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name) / 'collection'
        self.folder = self.root / 'crt'
        self.folder.mkdir(parents=True)
        self.shader = self.folder / 'example.slang'
        self.shader.write_text('#version 450\n')
        self.preset = self.folder / 'example.slangp'
        self.base = 'shaders = 1\nshader0 = example.slang\n'
        self.preset.write_text(self.base)

    def test_inheritance_includes_and_texture_resolve_from_their_own_files(self):
        child = self.root / 'variant.slangp'
        child.write_text('#reference "crt/example.slangp"\nGain = "1.5" # override\n')
        self.preset.write_text(self.base + 'textures = "Mask"\nMask = "../pattern.png"\nGain = 1\n')
        self.shader.write_text('#version 450\n#include "../shared.h" // common\n')
        (self.root / 'shared.h').write_text('const float sample_gain = 1.;\n')
        Image.new('RGB', (12, 4), 'red').save(self.root / 'pattern.png')
        with snapshot(self.root, child) as prepared:
            self.assertEqual(len(prepared.files), 5)
            self.assertEqual(prepared.textures, 1)
            text = prepared.preset.read_text()
            self.assertIn('Gain = "1.5"', text)
            self.assertNotIn('..', text)
            self.assertNotIn('..', next(prepared.preset.parent.glob('*.slang')).read_text())
            self.assertEqual(len(list(prepared.preset.parent.glob('*.png'))), 1)
        self.assertFalse(prepared.preset.exists())
        self.assertIn('../shared.h', self.shader.read_text())

    def test_cycles_and_optional_include_are_not_passed_to_the_native_parser(self):
        for directive in ('#include "cycle.h"', '#pragma include_optional "../maybe.h"'):
            with self.subTest(directive=directive):
                self.shader.write_text('#version 450\n' + directive)
                (self.folder / 'cycle.h').write_text('#include "cycle.h"')
                with self.assertRaises(ValueError), snapshot(self.root, self.preset):
                    self.fail()
        self.preset.write_text('#reference "example.slangp"\n')
        with self.assertRaisesRegex(ValueError, 'Cycle'), snapshot(self.root, self.preset):
            self.fail()

    def test_reject_outside_missing_absolute_special_or_wrong_type(self):
        outside = self.root.parent / 'other.slang'
        outside.write_text('#version 450')
        for name in ('../../other.slang', outside.as_posix(), 'missing.slang', 'x.dll',
                     'example.slang:other', '$PRESET$.slang', r'\\host\share\x.slang'):
            self.preset.write_text(f'shaders = 1\nshader0 = "{name}"\n')
            with self.subTest(name=name), self.assertRaises((ValueError, OSError)), \
                    snapshot(self.root, self.preset):
                self.fail()

    def test_reject_large_or_missing_textures(self):
        self.preset.write_text(self.base + 'textures = Mask\nMask = mask.png\n')
        with self.assertRaises(FileNotFoundError), snapshot(self.root, self.preset):
            self.fail()
        Image.new('L', (4097, 1)).save(self.folder / 'mask.png')
        with self.assertRaisesRegex(ValueError, 'size'), snapshot(self.root, self.preset):
            self.fail()

    def test_sizes_follow_the_previous_pass_and_scale_axes(self):
        self.preset.write_text(self.base.replace('= 1', '= 2') + 'shader1 = example.slang\n'
                               'scale_type0 = viewport\nscale0 = 0.5\n'
                               'scale_type_x1 = source\nscale_x1 = 3\n'
                               'scale_type_y1 = absolute\nscale_y1 = 240\n')
        with snapshot(self.root, self.preset) as prepared:
            prepared.check_size((510, 384), (1912, 1440))
            for size in ((2868, 2160), (0, 900), (4096, 4096)):
                with self.subTest(size=size), self.assertRaises(ValueError):
                    prepared.check_size((510, 384), size)

    def test_reject_ambiguous_or_unbounded_settings(self):
        Image.new('RGB', (1, 1)).save(self.folder / 'mask.png')
        for more in ('scale0 = nan', 'scale0 = 2\nscale_x0 = 3', 'shaders = 2',
                     'scale_type0 = absolute\nscale0 = 99999', 'textures = Missing',
                     'alias0 = abc/xyz', 'feedback_pass = 0', 'mipmap_input0 = true',
                     'shader1 = example.slang', 'filter_linear0 = wrong', 'float_framebuffer0 = yes',
                     'scale_type0 = absolute\nscale0 = 12.5', 'float_framebuffer0 = ""',
                     'parameters = "Gain;scale0"', 'parameters = "Gain;shaders"',
                     'parameters = "Gain;Mask"\ntextures = Mask\nMask = mask.png',
                     'parameters = "Brightness;../malformed"'):
            self.preset.write_text(self.base + more)
            with self.subTest(extra=more), self.assertRaises(ValueError), snapshot(self.root, self.preset):
                self.fail()

    def test_explicit_parameters_empty_alias_and_float_buffers_survive_staging(self):
        preset = (self.base.replace('= 1', '= 2') + 'shader1 = example.slang\n'
                  'parameters = "Gain;MaskType"\nGain = 1.25\nMaskType = 3\n'
                  'alias0 = ""\nfloat_framebuffer0 = true\n'
                  'scale_type0 = absolute\nscale0 = 1024.0\n'
                  'scale_type1 = original\nscale1 = 5\n')
        self.preset.write_text(preset)
        with snapshot(self.root, self.preset) as prepared:
            prepared.check_size((510, 384), (2868, 2160))
            text = prepared.preset.read_text()
            for setting in ('parameters = "Gain;MaskType"', 'alias0 = ""', 'float_framebuffer0 = "true"',
                            'scale0 = "1024.0"', 'scale_type1 = "original"'):
                self.assertIn(setting, text)

    def test_repeated_small_includes_cannot_bypass_the_expansion_limit(self):
        for i in range(18):
            child = f'#include "part{i + 1}.h"\n' if i < 17 else '// end'
            (self.folder / f'part{i}.h').write_text(child * 2)
        self.shader.write_text('#version 450\n#include "part0.h"\n')
        with self.assertRaisesRegex(ValueError, 'Expanded'), snapshot(self.root, self.preset):
            self.fail()

    def test_feedback_through_a_later_alias_is_history_even_in_a_shared_include(self):
        self.preset.write_text('shaders = 2\nshader0 = example.slang\nshader1 = example.slang\nalias1 = Glow\n')
        self.shader.write_text('#include "uniforms.h"\n')
        header = self.folder / 'uniforms.h'
        for name, history in [('Glow', False), ('GlowSize', False), ('GlowFeedback', True),
                              ('GlowFeedbackSize', True), ('OriginalHistory1', True)]:
            header.write_text(f'uniform sampler2D {name};\n')
            with self.subTest(name=name), snapshot(self.root, self.preset) as graph:
                self.assertEqual(graph.temporal, history)
