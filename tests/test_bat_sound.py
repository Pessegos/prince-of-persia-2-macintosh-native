import unittest

import numpy

from pop2.bat_sound import PEAK, SQUEAKS, bat_pcm, bat_samples


class BatSoundTests(unittest.TestCase):
    """The ruins' bat waking: two tiny squeaks, as quiet as the menu's click (the user,
    2026-11-27: a faint squeak, only if subtle)."""

    def test_two_quick_quiet_squeaks_the_same_every_time(self):
        rate = 48000
        samples = bat_samples(rate)
        self.assertLess(len(samples) / rate, 0.15)
        self.assertAlmostEqual(abs(samples).max(), PEAK)
        self.assertLessEqual(PEAK, 0.02)
        numpy.testing.assert_array_equal(samples, bat_samples(rate))
        # Heard in two bursts with a gap between them.
        loud = numpy.abs(samples) > PEAK * 0.2
        first_end = int((SQUEAKS[0][0] + SQUEAKS[0][3]) * rate) + int(0.006 * rate)
        second = int(SQUEAKS[1][0] * rate)
        self.assertTrue(loud[:first_end].any() and loud[second:].any())
        self.assertFalse(loud[first_end:second].any())

    def test_made_for_the_mixer(self):
        raw = bat_pcm(48000, 2)
        pairs = numpy.frombuffer(raw, dtype='<i2').reshape(-1, 2)
        self.assertEqual(len(pairs), len(bat_samples(48000)))
        numpy.testing.assert_array_equal(pairs[:, 0], pairs[:, 1])
        self.assertLessEqual(abs(pairs.astype(int)).max(), round(32767 * PEAK))


if __name__ == '__main__':
    unittest.main()
