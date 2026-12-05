import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools.replay_temple_human import compare


class HumanTempleComparisonTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.windows = Path(directory.name) / 'windows.json'
        self.mac = self.windows.with_name('palace-trace.txt')
        actor = dict(room=14, view=14, row=2, x=336, y=346, facing=0, pose=251,
                     actor=0, mode=0, sequence=95, life=6, capacity=12, checkpoint=1)
        starting = dict(actor, frame=-1, mask=0)
        windows_frames = [dict(actor, frame=i, mask=mask) for i, mask in enumerate((2, 9, 8, 0))]
        self.windows.write_text(json.dumps(dict(level=12, peaceful=False, start=starting,
                                                frames=windows_frames)), encoding='utf-8')
        self.native = {i: dict(actor, frame=i, mask=mask) for i, mask in ((4, 9), (5, 8), (6, 8))}
        native_trace = patch('tools.replay_temple_human.system7_trace', return_value=self.native)
        native_trace.start()
        self.addCleanup(native_trace.stop)

    def test_alignment_compares_the_requested_shared_samples(self):
        self.native[5]['x'] = 337
        crop = (2, 228, 226, 444, 356)
        with patch('tools.replay_temple_human.compare_masks', return_value=[]) as masks:
            result = compare(self.windows, self.mac, [crop], alignment=(1, 4, 2))
        self.assertEqual((result['compared_samples'], result['exact_samples']), (2, 1))
        self.assertEqual(result['first_difference']['fields'], ['x'])
        self.assertEqual((result['windows_end']['frame'], result['mac_end']['frame']), (2, 5))
        self.assertEqual(masks.call_args.args[-1], 3)

    def test_alignment_rejects_missing_or_different_inputs(self):
        for alignment, message in (
                ((1, 4, 4), 'cover the whole aligned segment'),
                ((1, 4, 3), 'Tape mismatch at update 3'),
                ((1, 4, 0), 'positive length')):
            with self.subTest(alignment=alignment):
                with self.assertRaisesRegex(ValueError, message):
                    compare(self.windows, self.mac, alignment=alignment)

    def test_alignment_checks_the_view_and_selected_sequence(self):
        self.native[5].update(view=15, sequence=90)
        result = compare(self.windows, self.mac, alignment=(1, 4, 2))
        self.assertEqual((result['compared_samples'], result['exact_samples']), (2, 1))
        self.assertEqual(result['first_difference']['fields'], ['view', 'sequence'])

    def test_alignment_rejects_a_crop_outside_the_segment(self):
        with self.assertRaisesRegex(ValueError, 'inside the aligned segment'):
            compare(self.windows, self.mac, [(3, 228, 226, 444, 356)], alignment=(1, 4, 2))
