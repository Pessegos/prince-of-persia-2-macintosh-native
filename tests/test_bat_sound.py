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

    def test_speaker_plays_two_three_note_chirps_at_72_ticks_per_second(self):
        # The chosen take B. The last note lasts twice as long in the second chirp.
        pitches = (2400, 3200, 2600, 2600) + (0,) * 7 + (2200, 3000, 2400, 2400, 2400, 2400)
        for rate in (44100, 48000):
            with self.subTest(rate=rate):
                samples = bat_samples(rate, speaker=True)
                whistle = bat_samples(rate)
                self.assertLess(len(samples) / rate, .3)
                self.assertLess(abs(samples).max(), .031)  # Includes the switch-on transient.
                self.assertTrue(0.7 < numpy.linalg.norm(samples) / numpy.linalg.norm(whistle) < 1)
                for tick, hz in enumerate(pitches + (0,)):
                    # Measure inside each tick, away from the speaker's switching transient.
                    part = samples[round((tick + .1) * rate / 72):round((tick + .9) * rate / 72)]
                    level = numpy.sqrt(numpy.mean(part ** 2))
                    if not hz:
                        self.assertLess(level, .003)
                        continue
                    self.assertAlmostEqual(level, .014, delta=.001)
                    spectrum = abs(numpy.fft.rfft(part * numpy.hanning(len(part)), n=rate))
                    fundamental = spectrum.argmax()  # 1 Hz bins
                    self.assertAlmostEqual(fundamental, hz, delta=12)
                    self.assertAlmostEqual(spectrum[3 * fundamental] / spectrum.max(), 1 / 3, delta=.03)


if __name__ == '__main__':
    unittest.main()
