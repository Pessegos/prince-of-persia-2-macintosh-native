import unittest

from tools.compare_replay_audio import Start, pair_starts, sample_span


class CompareReplayAudioTests(unittest.TestCase):
    def test_alignment_preserves_simultaneous_effects_and_duplicate_starts(self):
        guest = [Start(6, 100, 'effect', 9782), Start(7, 150, 'effect', 9759)]
        windows = [Start(7, 400, 'effect', 9782), Start(8, 500, 'effect', 9759),
                   Start(8, 500, 'effect', 10029), Start(8, 500, 'effect', 10029)]
        result = pair_starts(guest, windows, 6, 7, 2)
        self.assertEqual(result['shared_starts'], {'effect': 2})
        self.assertEqual(result['differing_updates'], [
            dict(mac_frame=7, windows_frame=8, mac_only=[],
                 windows_only=[('effect', 10029), ('effect', 10029)])])

    def test_sample_span_uses_the_next_update_boundary_and_requires_complete_markers(self):
        updates = {0: 0, 1: 98, 2: 205}
        self.assertEqual(sample_span(updates, 0, 2, 300), (0, 205))
        self.assertEqual(sample_span(updates, 1, 2, 300), (98, 300))
        with self.assertRaisesRegex(ValueError, 'does not cover'):
            sample_span({0: 0, 2: 205}, 0, 3, 300)
        with self.assertRaisesRegex(ValueError, 'outside'):
            sample_span(updates, 0, 2, 150)
