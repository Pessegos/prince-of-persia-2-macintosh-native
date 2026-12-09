"""The real MIDI renderer on this machine, with a synthetic instrument.

Needs no original game files. Skipped where the renderer is not installed
(Linux/macOS before tools/build_smssynth.sh); Windows uses the vendored one.
"""

from pathlib import Path
import tempfile
import unittest

from tools.extract_audio import render_midi, renderer_executable
from tools.smoke_unix import peak, write_synthetic_song


@unittest.skipIf(renderer_executable() is None, 'MIDI renderer not installed (tools/build_smssynth.sh)')
class NativeRendererTests(unittest.TestCase):
    def test_a_synthetic_song_renders_to_audible_stereo_pcm(self):
        with tempfile.TemporaryDirectory() as name:
            directory = Path(name)
            duration = render_midi(directory, write_synthetic_song(directory), 'song.wav')
            self.assertGreater(duration, 0.9)
            self.assertLess(duration, 3.0)
            self.assertGreater(peak(directory / 'song.wav'), 500)
            self.assertEqual(sorted(path.name for path in directory.iterdir()),
                             ['instrument-0.wav', 'instruments.json', 'playback.mid', 'song.mid', 'song.wav'])


if __name__ == '__main__':
    unittest.main()
