"""The level-14 palace tape and RGB samples captured from System 7."""

from contextlib import closing
from hashlib import sha256
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from pop2.paths import ASSET_DIR
from tests.test_final_whole_route import INSTALLED


# Crops use the 512x384 logical picture, including the one-pixel side margin.
# Full frames at the flame boundaries, burn cut and first image of NIS 11.
PICTURES = {
    1: ((98, 249, 103, 274), '4daf4c03930b475a0229fcedf27550a053930c27488d8a6717eba5f84704a88f'),  # gargoyle edge spanning two cells
    44: ((326, 10, 398, 115), 'a59eaac422eb4d8599645e67f0cf323207a093bde13231e906a4db7d55411fae'),
    48: ((326, 10, 398, 115), '54b12a6a30ab95c8cd0ac3b418e5ee931ffd1461ad54e014c8a3117e3b59fcb4'),
    120: ((431, 126, 456, 225), '0f4f7496bb191cb04db45594ad571e273d8762e305c208acd2617bd55ab23384'),
    122: ((1, 245, 80, 347), 'd8d1ca4af8ccecb9cb15c38d9e08aea59da38e94f02e06ba38cc8d96afee700d'),
    142: ((235, 130, 320, 219), 'd987de3eb2522e40c740b70778c0856fc4af97079e5bbf0cf4f18b2aa6b14a95'),
    146: ((0, 0, 512, 384), 'cf68773ea45e9bba170420e53276ec9821d0661e2be6d68e2075dc79bef1839b'),  # stair just above the floor repaint
    171: ((0, 0, 512, 384), '33d255c956a5d1d616498bf8edc053cd86f9d9d3dbc078575fbb98ec16fa9af0'),  # held casting flame over its owner
    173: ((143, 273, 173, 309), 'e587006db7b26b33abce8fcfb4dae964517311ba12a1fbda4c681fd4acaf3704'),
    177: ((65, 266, 96, 312), 'f2490086d9dca2c71c295f1a277296fdc9a3ce88462a65fa1bbd66a15cb028a9'),
    183: ((0, 0, 512, 384), '5d26897b355fa55573e2dd1742f617a97b2c90e7d871af4d56bf4d2f5dfad5c9'),
    184: ((351, 260, 425, 340), '6bab743192d9cd53d712c7609f212e66d0f6c5eb6f922198c8d835b49ba90400'),
    187: ((0, 0, 512, 384), '376c8adb0036888bd73ed798256e93b8bd2307a529baa8e353ce7cd96171a428'),
    188: ((0, 0, 512, 384), '0e36222bf8793236cc2b3a53403a543d1b40030602487eca1655ad53497a2b1b'),  # detached burn flame under the crystal
    189: ((0, 0, 512, 384), '8ffa2f4f7fa891cf8eaca61aa66dbf7e9d8cbbba659329235455c7d0314b4440'),
    190: ((0, 0, 512, 384), 'f5196de6ed9f11a81f5471a7aef82a56971a7fd9dc232e004daccb4cce4f7d8a'),
    195: ((0, 0, 512, 384), 'c7a032e5200a5ba975b5f0bd56a9199058fc43f037067d65afaf97bd0f063efd'),
}


@unittest.skipUnless(INSTALLED and (ASSET_DIR / 'happy.json').is_file(), 'Imported Macintosh ending required')
class PalaceFramebufferTests(unittest.TestCase):
    def test_jaffars_footsteps_remain_audible_while_kid_is_a_shadow(self):
        from pop2.audio import AudioEngine
        from tools.audit_temple_routes import Harness
        from tools.replay_final_palace_visual import replay_scene

        playback = Mock()
        playback.busy.return_value = False
        playback.playing_effects.return_value = ()
        effects = []

        def update(frame, _level, *, interval):
            playback.play_effect.side_effect = lambda cue: effects.append((frame, cue))

        with TemporaryDirectory() as user_data, patch.dict('os.environ', POP2_USER_DATA=user_data), \
                closing(Harness(14, peaceful=False)) as harness:
            harness.scene.audio = AudioEngine(playback=playback)
            samples = replay_scene(harness, None, None, sound=SimpleNamespace(update=update))

        footsteps = [frame for frame, cue in effects if 115 <= frame <= 135 and cue in (294, 295)]
        self.assertEqual(footsteps, [116, 120, 127, 129, 133, 135])
        self.assertTrue(all(samples[frame + 1]['prince']['actor_type'] == 1 for frame in footsteps))

    def test_palace_tape_matches_the_original_update_and_picture_samples(self):
        from tools.replay_final_palace_visual import replay

        pictures = {}

        def observe(frame, image):
            if frame in PICTURES:
                box, _digest = PICTURES[frame]
                pictures[frame] = sha256(image.crop(box).convert('RGB').tobytes()).hexdigest()

        result = {sample['frame']: sample for sample in replay(observe=observe)}
        with self.subTest('transformation and body'):
            self.assertEqual((result[43]['prince']['actor_type'], result[44]['prince']['actor_type']), (0, 1))
            self.assertEqual((result[44]['body']['pose'], result[48]['body']['pose']), (180, 185))
            self.assertEqual((result[48]['prince']['hp'], result[48]['prince']['capacity']), (4, 4))
        with self.subTest('Jaffar jumps from the live side-room bank'):
            guard = result[164]['jaffar']
            self.assertEqual((guard['x'], guard['y'], guard['room'], guard['pose']), (360, 346, 7, 67))
        with self.subTest('the newly thrown projectile keeps its first pose and location'):
            self.assertIsNone(result[172]['fire'])
            fire = result[173]['fire']
            self.assertEqual((fire['x'], fire['speed'], fire['frame']), (158, -12, 2))
        with self.subTest('impact and new view share one update'):
            impact = result[183]
            self.assertEqual((result[182]['view'], impact['view'], impact['jaffar']['pose']), (8, 7, 51))
            self.assertTrue(impact['fire']['burst'])
            self.assertEqual(impact['scenery']['1'], 0x402b)
            self.assertEqual(impact['gargoyles'], {'13': 0x1100, '14': 0x1041})
            self.assertEqual(result[195]['nis'], 'happy')
        for frame, (_box, expected) in PICTURES.items():
            with self.subTest(frame=frame):
                self.assertEqual(pictures.get(frame), expected)
