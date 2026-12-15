import unittest

import numpy

from pop2.bat_sound import CHIRPS, PEAK, bat_pcm, bat_samples


class BatSoundTests(unittest.TestCase):
    """The ruins' bat waking: two tiny squeaks, as quiet as the menu's click (the user,
    2026-11-27: a faint squeak, only if subtle)."""

    def test_two_quick_quiet_chirps_the_same_every_time(self):
        rate = 48000
        samples = bat_samples(rate)
        self.assertLess(len(samples) / rate, 0.3)
        self.assertAlmostEqual(abs(samples).max(), PEAK)
        self.assertLessEqual(PEAK, 0.03)
        numpy.testing.assert_array_equal(samples, bat_samples(rate))
        # Heard in two chirps with a gap between them.
        loud = numpy.abs(samples) > PEAK * 0.1
        first_end = int((CHIRPS[0][0] + CHIRPS[0][1][-1][0] / 1000) * rate)
        second = int(CHIRPS[1][0] * rate)
        self.assertTrue(loud[:first_end].any() and loud[second:].any())
        self.assertFalse(loud[first_end:second].any())

    def test_a_high_whistle_near_six_kilohertz_with_its_octave_nine_db_below(self):
        """As measured from the recording the user chose, over the first chirp's steady part."""
        rate = 44100
        part = bat_samples(rate)[int(0.04 * rate):int(0.075 * rate)]
        spectrum = abs(numpy.fft.rfft(part * numpy.hanning(len(part))))
        frequencies = numpy.fft.rfftfreq(len(part), 1 / rate)
        self.assertAlmostEqual(frequencies[spectrum.argmax()], 6340, delta=120)
        octave = spectrum[(frequencies > 11000) & (frequencies < 14000)].max()
        self.assertAlmostEqual(20 * numpy.log10(octave / spectrum.max()), -9, delta=1.5)

    def test_made_for_the_mixer(self):
        raw = bat_pcm(48000, 2)
        pairs = numpy.frombuffer(raw, dtype='<i2').reshape(-1, 2)
        self.assertEqual(len(pairs), len(bat_samples(48000)))
        numpy.testing.assert_array_equal(pairs[:, 0], pairs[:, 1])
        self.assertLessEqual(abs(pairs.astype(int)).max(), round(32767 * PEAK))

    def test_speaker_follows_both_chirps_an_octave_down_with_a_quiet_square_wave(self):
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                samples = bat_samples(rate, speaker=True)
                whistle = bat_samples(rate)
                self.assertEqual(len(samples), len(whistle))
                self.assertLess(abs(samples).max(), PEAK)
                self.assertTrue(0.7 < numpy.linalg.norm(samples) / numpy.linalg.norm(whistle) < 1)
                self.assertFalse(samples[round(.113 * rate):round(.156 * rate)].any())
                for (start, _, _), hz in zip(CHIRPS, (3170, 2860)):
                    part = samples[round((start + .04) * rate):round((start + .075) * rate)]
                    spectrum = abs(numpy.fft.rfft(part * numpy.hanning(len(part))))
                    frequencies = numpy.fft.rfftfreq(len(part), 1 / rate)
                    self.assertAlmostEqual(frequencies[spectrum.argmax()], hz, delta=90)
                    third = spectrum[abs(frequencies - hz * 3) < 200].max()
                    self.assertGreater(third, 0.1 * spectrum.max())


if __name__ == '__main__':
    unittest.main()
