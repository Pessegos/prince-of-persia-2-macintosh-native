import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pop2.asset_install import RECEIPT
from pop2.dos_audio import DosGame
from tools import import_receipt
from tools.import_receipt import ImportReceipt


class ImportReceiptTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.assets = self.root / 'assets'
        self.record = self.root / 'rendered' / RECEIPT
        self.record.parent.mkdir()
        (self.assets / 'audio').mkdir(parents=True)
        self.names = ['Prince.rsrc', 'audio/cue-40.wav']
        for name in self.names:
            (self.assets / name).write_bytes(name.encode())
        self.validate = patch('run_game.missing_assets', return_value=[])
        self.validate.start()
        self.addCleanup(self.validate.stop)
        self.store()

    def store(self, game=None):
        receipt = ImportReceipt(self.root, b'image', game)
        receipt.stage(self.assets, self.names)
        (self.root / RECEIPT).replace(self.record)

    def matches(self, image=b'image', game=None):
        return ImportReceipt(self.root, image, game).matches(Mock(), Mock())

    def test_only_the_imported_files_matter_and_the_complete_image_must_match(self):
        (self.assets / 'custom.wav').write_bytes(b'local audio')
        self.assertTrue(self.matches())
        self.assertFalse(self.matches(b'imAge'))
        with patch.object(import_receipt, 'FORMAT', -1):
            self.assertFalse(self.matches())
        with patch('run_game.missing_assets', return_value=['new requirement']):
            self.assertFalse(self.matches())

    def test_image_changed_during_extraction_is_not_recorded(self):
        receipt = ImportReceipt(self.root, b'image', None)
        image = self.root / 'game.hfs'
        image.write_bytes(b'image')
        self.assertTrue(receipt.unchanged(image, None))
        image.write_bytes(b'imAge')
        self.assertFalse(receipt.unchanged(image, None))

    def test_modified_bytes_even_with_same_size_and_time_and_missing_files_force_a_repair(self):
        track = self.assets / self.names[-1]
        old = track.stat()
        track.write_bytes(b'X' * old.st_size)
        os.utime(track, ns=(old.st_atime_ns, old.st_mtime_ns))
        self.assertFalse(self.matches())
        track.unlink()
        self.assertFalse(self.matches())

    def test_missing_damaged_or_incomplete_inventory_is_not_a_hit(self):
        data = json.loads(self.record.read_text())
        del data['files'][self.names[-1]]
        for value in (json.dumps(data), 'null', '[]', '{}', '{'):
            self.record.write_text(value)
            self.assertFalse(self.matches())
        self.record.unlink()
        self.assertFalse(self.matches())

    def test_even_a_consistently_hashed_inventory_cannot_read_outside_assets(self):
        receipt = ImportReceipt(self.root, b'image', None)
        outside = self.root / 'outside'
        outside.write_bytes(b'private')
        files = {'../outside': import_receipt._hash_file(outside)}
        data = dict(files=files, digest=import_receipt._digest(receipt.inputs, files))
        self.record.write_text(json.dumps(data))
        with patch.object(import_receipt, '_hash_file') as read:
            self.assertFalse(receipt.matches(Mock(), Mock()))
        read.assert_not_called()

    def test_adjacent_dos_data_and_a_newly_found_rom_set_invalidate_reuse(self):
        game = DosGame({'MIDISND.DAT': lambda: b'songs'}, 'test')
        with (patch.object(import_receipt.opl, 'available', return_value=False),
              patch.object(import_receipt.mt32, 'available', return_value=True),
              patch.object(import_receipt.mt32, 'library_path', return_value=self.assets / self.names[0]),
              patch.object(import_receipt.mt32, 'find_roms', return_value=None) as roms):
            self.store(game)
            self.assertTrue(self.matches(game=game))
            self.assertFalse(self.matches())
            with patch.dict(game.files, {'MIDISND.DAT': lambda: b'other'}):
                self.assertFalse(self.matches(game=game))
            roms.return_value = SimpleNamespace(control=(SimpleNamespace(data=b'control'),), pcm=())
            self.assertFalse(self.matches(game=game))

    def test_cd_receipt_from_before_the_scene_effects_fix_is_not_reused(self):
        game = DosGame({'IBMSND.DAT': lambda: b'speaker', 'NISIBM.DAT': lambda: b'scenes'}, 'test')
        name = 'audio/dos-speaker/manifest.json'
        self.names.append(name)
        path = self.assets / name
        path.parent.mkdir()
        path.write_text(json.dumps({'rendering': 4, 'scene_effects': {}}))
        with (patch.object(import_receipt.opl, 'available', return_value=False),
              patch.object(import_receipt.mt32, 'available', return_value=False)):
            with patch.dict(import_receipt.RENDERINGS, {'dos-speaker': 4}):
                self.store(game)
                self.assertTrue(self.matches(game=game))
            self.assertFalse(self.matches(game=game))

    def test_incomplete_optional_soundtrack_is_retried(self):
        receipt = ImportReceipt(self.root, b'image', None)
        receipt.inputs['versions'] = {'dos-sb': 5}
        path = self.assets / 'audio/dos-sb/manifest.json'
        path.parent.mkdir()
        for contents in (None, {'rendering': 4}, {'rendering': 5, 'failed': ['song']}):
            if contents:
                path.write_text(json.dumps(contents))
            receipt.stage(self.assets, self.names)
            self.assertFalse((self.root / RECEIPT).exists())
