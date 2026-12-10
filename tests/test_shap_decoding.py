"""SHAP shapes decoded through an ink table are the pixels they were one by one.

decode_shap looked each pixel's colour up in a Python list for Pillow's putdata;
readying a level in the frames' spare time decodes dozens of shapes, and that
loop was most of it. The table must give the very same image.
"""

import struct
import unittest

from PIL import Image

from pop2.paths import ASSET_DIR
from pop2.render_opening import decode_ctbl, decode_shap, decompress_rows, load_resource_file, unpack_shape_lz


def decode_as_before(data, palette):
    if struct.unpack_from(">H", data, 0)[0] & 0x0400:
        data = unpack_shape_lz(data)
    flags, row_stride, width, height = struct.unpack_from(">HhhH", data, 0)
    pixels, compression = data[12:], (flags & 0x0F00) >> 8
    if compression & 0x01:
        pixels = decompress_rows(pixels, height, width)
    elif compression == 0 and len(pixels) == row_stride * height:
        pixels = b"".join(pixels[row * row_stride:row * row_stride + width] for row in range(height))
    else:
        raise ValueError("Unsupported SHAP")
    if len(pixels) != width * height:
        raise ValueError("Wrong SHAP size")
    image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    image.putdata([palette.get(index, (255, 0, 255, 255)) if index else (0, 0, 0, 0) for index in pixels])
    return image


RESOURCE_FILES = sorted(path.name for path in ASSET_DIR.glob('*.rsrc')) if ASSET_DIR.is_dir() else []


@unittest.skipUnless(RESOURCE_FILES, 'Imported game resources required')
class ShapeDecodingTests(unittest.TestCase):
    def test_every_shape_is_decoded_as_before(self):
        checked = 0
        for name in RESOURCE_FILES:
            resources = load_resource_file(name)
            palettes = [decode_ctbl(item['data']) for item in list(resources.get('CTBL', {}).values())[:2]]
            if not palettes:
                continue
            # A palette with holes (magenta), half transparent and plain RGB colours.
            sparse = {index: colour for index, colour in palettes[0].items() if index % 3}
            sparse.update({index: colour[:3] for index, colour in list(sparse.items())[::5]})
            sparse.update({index: (*colour[:3], 128) for index, colour in list(sparse.items())[1::7]})
            for shape_id, item in resources.get('SHAP', {}).items():
                for palette in (*palettes, sparse):
                    try:
                        before = decode_as_before(item['data'], palette)
                    except ValueError:
                        with self.assertRaises(ValueError):
                            decode_shap(item['data'], palette)
                        continue
                    after = decode_shap(item['data'], palette)
                    self.assertEqual((after.mode, after.size), (before.mode, before.size), (name, shape_id))
                    self.assertEqual(after.tobytes(), before.tobytes(), (name, shape_id))
                    checked += 1
        self.assertGreater(checked, 1000)


if __name__ == '__main__':
    unittest.main()
