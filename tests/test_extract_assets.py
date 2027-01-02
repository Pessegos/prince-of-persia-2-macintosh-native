from concurrent.futures import ThreadPoolExecutor
import gc
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pop2.import_advice import ImageProblem
import tools.extract_assets as extract_assets
from tools.extract_caverns import LEVEL_MESSAGE, PREPARING_MESSAGE, SAVING_MESSAGE
from tools.extract_slots import COMBINATIONS_MESSAGE, ROOMS_MESSAGE
from tests.test_mac_resources import hfs_image


class AssetImportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # A previous scene test may have left a Tk interpreter in a cycle.
        # Collect it on the owner thread before starting the helper pool.
        gc.collect()

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)
        self.image = self.directory / "game.hfs"
        self.image.write_bytes(b"synthetic disk")
        self.output = self.directory / "assets"
        self.forks = {name: name.encode("ascii") for name in extract_assets.RESOURCE_FILES}
        self.forks["Prince of Persia 2"] = b"synthetic application"
        self.profiles = {"schema": 1, "profiles": [{"skill": 0}]}
        # The demo and scene helpers run in threads here, so the patched
        # recoveries below apply to them (the import uses processes).
        helpers = patch.object(extract_assets, "_helper_pool", lambda: ThreadPoolExecutor(4))
        helpers.start()
        self.addCleanup(helpers.stop)
        audio = patch.object(extract_assets, "extract_audio")
        self.audio = audio.start()
        self.addCleanup(audio.stop)
        intro = patch.object(extract_assets, "extract_intro")
        self.intro = intro.start()
        self.intro.side_effect = lambda _image, _program, _nis, directory, _progress, *, shared_audio: (
            directory / "intro.json").write_bytes(b"prepared intro")
        self.addCleanup(intro.stop)
        ending = patch.object(extract_assets, "extract_ending")
        self.ending = ending.start()
        self.ending.side_effect = lambda _image, _program, _nis, directory, _progress, *, shared_audio: (
            directory / "ending.json").write_bytes(b"prepared voyage")
        self.addCleanup(ending.stop)
        discovery = patch.object(extract_assets, 'extract_discovery')
        self.discovery = discovery.start()
        self.discovery.side_effect = lambda _image, _program, _nis, directory, _progress, *, shared_audio: (
            directory / 'discovery.json').write_bytes(b'prepared discovery')
        self.addCleanup(discovery.stop)
        trees = patch.object(extract_assets, 'extract_trees')
        self.trees = trees.start()

        def write_trees(_image, _program, _nis, _tree, directory, _progress, *, shared_audio):
            for variant in extract_assets.TREE_VARIANTS:
                (directory / f'tree-{variant}.json').write_bytes(b'prepared tree')
        self.trees.side_effect = write_trees
        self.addCleanup(trees.stop)
        carpet = patch.object(extract_assets, 'extract_carpet')
        self.carpet = carpet.start()
        self.carpet.side_effect = lambda _image, _program, _nis, _files, directory, _progress, *, shared_audio: (
            directory / 'carpet.json').write_bytes(b'prepared carpet')
        self.addCleanup(carpet.stop)
        throne = patch.object(extract_assets, 'extract_throne')
        self.throne = throne.start()
        self.throne.side_effect = lambda _image, _program, _nis, _files, directory, _progress, *, shared_audio: (
            directory / 'throne.json').write_bytes(b'prepared throne')
        self.addCleanup(throne.stop)
        temple = patch.object(extract_assets, 'extract_temple')
        self.temple = temple.start()
        self.temple.side_effect = lambda _image, _program, _nis, _files, directory, _progress, *, shared_audio: (
            directory / 'temple.json').write_bytes(b'prepared temple')
        self.addCleanup(temple.stop)
        tower = patch.object(extract_assets, 'extract_tower')
        self.tower = tower.start()
        self.tower.side_effect = lambda _image, _program, _nis, _files, directory, _progress, *, shared_audio: (
            directory / 'tower.json').write_bytes(b'prepared tower')
        self.addCleanup(tower.stop)
        spell = patch.object(extract_assets, 'extract_final_spell')
        self.spell = spell.start()
        self.spell.side_effect = lambda _image, _program, _nis, _happy, directory, _progress, *, shared_audio: (
            directory / 'final_spell.json').write_bytes(b'prepared spell')
        self.addCleanup(spell.stop)
        happy = patch.object(extract_assets, 'extract_happy')
        self.happy = happy.start()
        self.happy.side_effect = lambda _image, _program, _nis, _happy, directory, _progress, *, shared_audio: (
            directory / 'happy.json').write_bytes(b'prepared happy ending')
        self.addCleanup(happy.stop)
        caverns = patch.object(extract_assets, "extract_cavern_levels")
        self.caverns = caverns.start()

        def write_caverns(_program, sceneries, _prince, directory, _progress, workers):
            self.assertGreaterEqual(workers, 1)
            for number in sceneries:
                (directory / extract_assets.scenery_name(number)).write_bytes(b"prepared cavern entrance")
        self.caverns.side_effect = write_caverns
        self.addCleanup(caverns.stop)
        attract = patch.object(extract_assets, "extract_attract")
        self.attract = attract.start()
        self.attract.side_effect = lambda _program, _resources, directory, _progress: (
            directory / "attract.json").write_bytes(b"prepared attract cycle")
        self.addCleanup(attract.stop)
        credits_music = patch.object(extract_assets, "extract_credits_music")
        credits_music.start()
        self.addCleanup(credits_music.stop)

    def fork(self, _image, name, file_type="rsrc"):
        self.assertEqual(file_type, "APPL" if name == "Prince of Persia 2" else "rsrc")
        return self.forks[name]

    def resource_types(self, data):
        return dict.fromkeys(extract_assets.REQUIRED_RESOURCES[data.decode("ascii")])

    def test_import_creates_all_resources_and_enemy_data_without_saving_the_application(self):
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles) as profiles,
        ):
            files = extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(set(files), {*extract_assets.RESOURCE_FILES, "enemy_profiles.json", "intro.json",
                                     "ending.json", "discovery.json", "attract.json",
                                     "caverns_entry.json", "caverns_level4.json", "caverns_level5.json",
                                     "ruins_level6.json", "ruins_level7.json", "ruins_level8.json", "ruins_level9.json",
                                     *(f"temple_level{n}.json" for n in (10, 11, 12, 13)),
                                     "final_level14.json",
                                     "carpet.json", "throne.json", "temple.json", "tower.json",
                                     "final_spell.json", "happy.json",
                                     *(f"tree-{n}.json" for n in extract_assets.TREE_VARIANTS)})
        self.assertEqual({p.name for p in self.output.iterdir()}, set(files))
        for name in extract_assets.RESOURCE_FILES:
            self.assertEqual((self.output / name).read_bytes(), self.forks[name])
        self.assertEqual(json.loads((self.output / "enemy_profiles.json").read_bytes()),
                         self.profiles)
        profiles.assert_called_once_with(self.forks["Prince of Persia 2"],
                                         self.forks["Prince.rsrc"])
        # Levels six and seven are drawn from Ruins.rsrc, not Caverns.rsrc.
        self.caverns.assert_called_once()
        self.assertEqual(self.caverns.call_args.args[1],
                         {3: self.forks['Caverns.rsrc'], 4: self.forks['Caverns.rsrc'],
                          5: self.forks['Caverns.rsrc'], 6: self.forks['Ruins.rsrc'],
                          7: self.forks['Ruins.rsrc'], 8: self.forks['Ruins.rsrc'],
                          9: self.forks['Ruins.rsrc'],
                          # Temple levels also search Kid.rsrc (level 13's CUST 4077).
                          **{n: (self.forks['Temple.rsrc'], self.forks['Kid.rsrc'])
                             for n in (10, 11, 12, 13)},
                          14: self.forks['Final.rsrc']})

    def test_level_four_scenery_failure_preserves_installed_resources(self):
        self.output.mkdir()
        original = self.output / 'Prince.rsrc'
        original.write_bytes(b'existing game')
        self.caverns.side_effect = ValueError('Unsupported level-four scenery')
        with (patch.object(extract_assets, 'get_resource_fork', side_effect=self.fork),
              patch.object(extract_assets, 'parse_resource_fork', side_effect=self.resource_types),
              patch.object(extract_assets, 'extract_bytes', return_value=self.profiles),
              self.assertRaisesRegex(ValueError, 'Unsupported level-four scenery')):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(original.read_bytes(), b'existing game')
        self.assertEqual(list(self.output.iterdir()), [original])

    def test_invalid_image_is_rejected_before_creating_output(self):
        self.image.write_bytes(b"not HFS")
        with self.assertRaisesRegex(ValueError, "not a supported Macintosh PoP2"):
            extract_assets.extract_assets(self.image, self.output)
        self.assertFalse(self.output.exists())

    def test_incomplete_resources_do_not_replace_existing_files(self):
        self.output.mkdir()
        old = self.output / "Prince.rsrc"
        old.write_bytes(b"existing game")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", return_value={}),
            self.assertRaisesRegex(ValueError, "missing resources"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(old.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [old])

    def test_unavailable_application_does_not_write_a_partial_installation(self):
        def fork(image, name, kind="rsrc"):
            if kind == "APPL":
                raise FileNotFoundError("Missing application")
            return self.fork(image, name, kind)

        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            self.assertRaisesRegex(ValueError, "Missing application"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertFalse(self.output.exists())

    def test_bad_enemy_data_is_reported_as_an_unsupported_image(self):
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", side_effect=KeyError("DATA")),
            self.assertRaisesRegex(ValueError, "not a supported Macintosh PoP2"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertFalse(self.output.exists())

    def test_rejected_images_name_their_problem_for_the_game_files_window(self):
        def kind():
            with self.assertRaises(ImageProblem) as raised:
                extract_assets.extract_assets(self.image, self.output)
            self.assertIn('not a supported Macintosh PoP2', str(raised.exception))
            return raised.exception.kind

        self.image.write_bytes(b"not HFS")
        self.assertEqual(kind(), 'not_mac')
        self.image.write_bytes(b'PK\x03\x04' + bytes(4000))
        self.assertEqual(kind(), 'archive')
        # The real volume reader: a disk without the game, then one with
        # only some of its files.
        image = hfs_image()
        name = image.index(b'Prince.rsrc')
        image[name:name + 11] = b'Readme.text'
        self.image.write_bytes(bytes(image))
        self.assertEqual(kind(), 'no_game')
        self.image.write_bytes(bytes(hfs_image()))
        self.assertEqual(kind(), 'unsupported')
        with (patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
              patch.object(extract_assets, "parse_resource_fork", return_value={})):
            self.assertEqual(kind(), 'unsupported')
        with (patch.object(extract_assets, "get_resource_fork", side_effect=ValueError('Cyclic HFS catalog')),
              patch.object(extract_assets, 'image_format')):
            self.assertEqual(kind(), 'damaged')
        self.assertFalse(self.output.exists())

    def test_only_a_verified_installation_can_skip_staging_space_and_extraction(self):
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            patch.object(extract_assets, 'insufficient_space', return_value=True),
            patch('tools.import_receipt.ImportReceipt.matches', return_value=True) as matches,
        ):
            self.assertIsNone(extract_assets.extract_assets(self.image, self.output, reuse_from=self.directory))
            matches.return_value = False
            with self.assertRaises(ImageProblem) as failure:
                extract_assets.extract_assets(self.image, self.output, reuse_from=self.directory)
            self.assertEqual(failure.exception.kind, 'no_space')
        self.caverns.assert_not_called()
        self.audio.assert_not_called()

    def test_stages_are_reported_in_the_order_the_window_lists_them(self):
        steps = []
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
        ):
            extract_assets.extract_assets(self.image, self.output,
                                          steps=lambda *step: steps.append(step))
        scenes = len(extract_assets.SCENES)
        self.assertEqual(steps[:4], [('image', 1, 1), ('scenery', 0, 1000), ('music', 0, 1), ('music', 1, 1)])
        self.assertEqual(steps[4:], [('scenes', 0, scenes), *(('scenes', n, scenes) for n in range(1, scenes + 1)),
                                     ('demo', 0, 1), ('demo', 1, 1)])
        # The cavern export reports through the scenery's progress.
        self.assertIsInstance(self.caverns.call_args.args[4], extract_assets.SceneryProgress)

    def hybrid_import(self):
        from threading import Event
        from pop2.dos_audio import DosGame
        from tests.test_dos_audio import dat
        from tests.test_pc_speaker import STUB, speaker_sound

        banks = {
            'MIDISND.DAT': dat({}),
            'IBMSND.DAT': dat({('snd', 10049): STUB, ('snd', 10010): speaker_sound((440, 3))}),
            'NISIBM.DAT': dat({('snd', 10049): speaker_sound((550, 4)),
                               ('snd', 10545): speaker_sound((660, 5))}),
        }
        game = DosGame({k: (lambda b=v: b) for k, v in banks.items()}, 'test')
        started = Event()

        def audio(_image, _program, _prince, directory, _progress):
            directory.mkdir()
            (directory / 'manifest.json').write_text(json.dumps({
                'cues': {'300': {'kind': 'pcm', 'file': 'cue-300.wav'}}}))

        def songs(_image, manifest):
            self.assertEqual(list(manifest['cues']), ['300'])
            started.set()
            return {}

        def intro(_image, _program, _nis, directory, _progress, *, shared_audio):
            self.assertTrue(started.wait(5), 'music should start alongside the scenes')
            (directory / 'intro.json').write_bytes(b'intro')
            (directory / 'audio/manifest.json').write_text(json.dumps({'cues': {
                '9788': dict(kind='pcm', file='intro.wav', resource_id=9788, source_archive='DigiSnd.dat'),
                '27001': dict(kind='pcm', file='voice.wav', resource_id=27001, source_archive='NISDIGI.dat',
                              duration=2.75)}}))

        self.audio.side_effect = audio
        self.intro.side_effect = intro
        with (patch.object(extract_assets, 'get_resource_fork', side_effect=self.fork),
              patch.object(extract_assets, 'parse_resource_fork', side_effect=self.resource_types),
              patch.object(extract_assets, 'extract_bytes', return_value=self.profiles),
              patch.object(extract_assets, '_dos_game', return_value=game),
              patch('tools.extract_dos_audio.mac_songs_from_image', side_effect=songs)):
            return extract_assets.extract_assets(self.image, self.output)

    def test_first_cd_import_maps_speaker_effects_from_the_first_and_last_scenes(self):
        def happy(_image, _program, _nis, _happy, directory, _progress, *, shared_audio):
            (directory / 'happy.json').write_bytes(b'ending')
            (directory / 'audio/manifest.json').write_text(json.dumps({'scene_cues': {
                'scene-1-10050': dict(kind='pcm', file='final.wav', resource_id=10050, source_archive='NISDIGI.dat'),
                'scene-1-10052': dict(kind='pcm', file='effect.wav', resource_id=10052, source_archive='DigiSnd.dat'),
                'scene-1-26005': dict(kind='pcm', file='voice.wav', resource_id=26005, source_archive='NISDIGI.dat',
                                      duration=1.25)}}))

        self.happy.side_effect = happy
        files = self.hybrid_import()
        speaker = json.loads(files['audio/dos-speaker/manifest.json'])
        self.assertEqual(speaker['effects']['9788']['file'], 'nis-effect-10049.wav')
        self.assertEqual(speaker['scene_effects']['scene-1-10050']['file'], 'nis-effect-10545.wav')
        self.assertEqual(speaker['scene_effects']['scene-1-10052'], speaker['effects']['300'])
        for entry, duration in ((speaker['effects']['27001'], 2.75),
                                (speaker['scene_effects']['scene-1-26005'], 1.25)):
            self.assertEqual(entry, dict(file='silence.wav', silent=True, absent=True, duration=duration))
        for section in ('effects', 'scene_effects'):
            for entry in speaker[section].values():
                self.assertTrue(files['audio/dos-speaker/' + entry['file']].startswith(b'RIFF'))

    def test_failed_cd_scene_releases_the_speaker_worker_without_installing(self):
        self.happy.side_effect = ValueError('incomplete ending')
        with self.assertRaisesRegex(ValueError, 'incomplete ending'):
            self.hybrid_import()
        self.assertEqual(list(self.output.iterdir()), [])

    def test_hybrid_cd_progress_follows_all_versions_and_finishes_after_the_demo(self):
        from threading import Event
        from pop2.launcher.transfer import states
        from pop2.setup_game import GameSetup

        # Use the same progress calculation as the game-files window
        # without touching Tk on a worker thread.
        setup = GameSetup.__new__(GameSetup)
        setup.stages = {}
        demo_done = Event()
        events = []

        def step(key, done, total):
            setup.stages[key] = (done, total)
            rows = tuple(setup.stage_state(name) for name in ('music', 'scenes', 'demo'))
            events.append((key, setup.overall(), rows, states(setup.stages)[2:5]))
            if key == 'demo' and done == total:
                demo_done.set()

        def prepare(_game, _directory, *, steps, stages, parallel, **_kwargs):
            self.assertTrue(parallel)
            stages({'dos-sb': 1, 'dos-mt32': 1})
            self.assertTrue(demo_done.wait(5))
            steps('dos-sb', 1, 2)
            steps('dos-mt32', 1, 3)
            steps('dos-sb', 2, 2)
            steps('dos-mt32', 3, 3)
            return {}, {}

        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            patch.object(extract_assets, "_dos_game", return_value=object()),
            patch.object(extract_assets, "prepare_all", side_effect=prepare),
        ):
            extract_assets.extract_assets(self.image, self.output, steps=step)
        rows, launcher_rows = [entry[2:] for entry in events if entry[0] == 'demo'][-1]
        self.assertEqual(rows, ('running', 'done', 'done'))
        self.assertEqual(events[-1][2], ('done', 'done', 'done'))
        self.assertEqual(launcher_rows, ('active', 'done', 'done'))
        self.assertEqual(events[-1][3], ('done', 'done', 'done'))
        self.assertEqual(events[-1][0], 'dos_music')
        shares = [share for _, share, *_ in events]
        self.assertEqual(shares, sorted(shares))
        self.assertGreater(len({share for key, share, *_ in events if key == 'dos_music'}), 3)

    def test_missing_optional_music_finishes_its_progress_without_blocking_import(self):
        messages, steps = [], []
        with patch.object(extract_assets, 'prepare_all', side_effect=ValueError('bad bank')):
            extract_assets._dos_music(object(), b'', self.output, {}, messages.append,
                                      lambda *step: steps.append(step), workers=2)
        self.assertIn('bad bank', messages[-1])
        self.assertEqual(steps[-1], ('dos_music', 1000, 1000))

    def test_staging_failure_preserves_the_existing_installation(self):
        self.output.mkdir()
        original = self.output / "Prince.rsrc"
        original.write_bytes(b"existing game")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            patch.object(Path, "write_bytes", side_effect=OSError("Disk full")),
            self.assertRaisesRegex(OSError, "Disk full"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(original.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [original])

    def test_audio_failure_preserves_installed_resources_and_removes_staging(self):
        self.output.mkdir()
        original = self.output / "Prince.rsrc"
        original.write_bytes(b"existing game")
        self.audio.side_effect = ValueError("MIDI rendering failed")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            self.assertRaisesRegex(ValueError, "MIDI rendering failed"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(original.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [original])

    def test_voyage_failure_preserves_installed_resources(self):
        self.output.mkdir()
        original = self.output / "Prince.rsrc"
        original.write_bytes(b"existing game")
        self.ending.side_effect = ValueError("Unsupported voyage coordinator")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            self.assertRaisesRegex(ValueError, "Unsupported voyage coordinator"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(original.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [original])

    def test_prepared_audio_is_committed_with_the_other_resources(self):
        def audio(_image, _program, _prince, directory, _progress):
            directory.mkdir()
            (directory / "manifest.json").write_bytes(b"{}")
            (directory / "cue-40.wav").write_bytes(b"prepared song")

        self.audio.side_effect = audio
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
        ):
            files = extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(files["audio/cue-40.wav"], b"prepared song")
        self.assertEqual((self.output / "audio" / "cue-40.wav").read_bytes(), b"prepared song")
        self.assertFalse(list(self.output.glob(".import-*")))

    def test_existing_audio_directory_preserves_unrelated_tracks(self):
        def audio(_image, _program, _prince, directory, _progress):
            directory.mkdir()
            (directory / "cue-40.wav").write_bytes(b"prepared song")

        self.audio.side_effect = audio
        folder = self.output / 'audio'
        folder.mkdir(parents=True)
        (folder / 'extra.wav').write_bytes(b'local')
        (folder / 'cue-40.wav').write_bytes(b'old')
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual((folder / 'cue-40.wav').read_bytes(), b'prepared song')
        self.assertEqual((folder / 'extra.wav').read_bytes(), b'local')

    def test_intro_failure_preserves_existing_installation(self):
        self.output.mkdir()
        old = self.output / "Prince.rsrc"
        old.write_bytes(b"existing game")
        self.intro.side_effect = ValueError("Unsupported opening coordinator")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            self.assertRaisesRegex(ValueError, "Unsupported opening coordinator"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(old.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [old])

    def test_demo_failure_preserves_existing_installation(self):
        self.output.mkdir()
        old = self.output / "Prince.rsrc"
        old.write_bytes(b"existing game")
        self.attract.side_effect = ValueError("Invalid recorded demo")
        with (
            patch.object(extract_assets, "get_resource_fork", side_effect=self.fork),
            patch.object(extract_assets, "parse_resource_fork", side_effect=self.resource_types),
            patch.object(extract_assets, "extract_bytes", return_value=self.profiles),
            self.assertRaisesRegex(ValueError, "Invalid recorded demo"),
        ):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(old.read_bytes(), b"existing game")
        self.assertEqual(list(self.output.iterdir()), [old])

    def test_discovery_failure_preserves_existing_installation(self):
        self.output.mkdir()
        old = self.output / 'Prince.rsrc'
        old.write_bytes(b'existing game')
        self.discovery.side_effect = ValueError('Unsupported scene animation callback or flags')
        with (patch.object(extract_assets, 'get_resource_fork', side_effect=self.fork),
              patch.object(extract_assets, 'parse_resource_fork', side_effect=self.resource_types),
              patch.object(extract_assets, 'extract_bytes', return_value=self.profiles),
              self.assertRaisesRegex(ValueError, 'Unsupported scene animation')):
            extract_assets.extract_assets(self.image, self.output)
        self.assertEqual(old.read_bytes(), b'existing game')
        self.assertEqual(list(self.output.iterdir()), [old])


if __name__ == "__main__":
    unittest.main()


class SceneMergeTests(unittest.TestCase):
    def test_scenes_merge_in_serial_order_without_their_shared_audio(self):
        base = {"songs": {"1": {"file": "cue-1.mid"}}, "volume": 3}
        with tempfile.TemporaryDirectory() as directory:
            staging = Path(directory)
            (staging / "audio").mkdir()
            (staging / "audio/manifest.json").write_text(json.dumps(base), encoding="ascii")
            (staging / "audio/cue-1.mid").write_bytes(b"song")
            first = extract_assets._scene_directory(staging, "first")
            second = extract_assets._scene_directory(staging, "second")
            self.assertFalse((first / "audio/cue-1.mid").exists())
            (first / "audio/manifest.json").write_text(json.dumps(
                {"songs": {"1": {"file": "cue-1.mid"}, "7": {"file": "a.wav"}}, "volume": 3,
                 "intro": {"x": 1}}), encoding="ascii")
            (first / "audio/a.wav").write_bytes(b"a")
            (first / "first.json").write_bytes(b"{}")
            (second / "audio/manifest.json").write_text(json.dumps(
                {"songs": {"1": {"file": "cue-1.mid"}, "2": {"file": "b.wav"}}, "volume": 4,
                 "intro": {"y": 2}}), encoding="ascii")
            (second / "audio/b.wav").write_bytes(b"b")
            manifest = json.loads(json.dumps(base))
            extract_assets._merge_scene(staging, first, manifest, base)
            extract_assets._merge_scene(staging, second, manifest, base)
            self.assertEqual(manifest, {"songs": {"1": {"file": "cue-1.mid"}, "7": {"file": "a.wav"},
                                                  "2": {"file": "b.wav"}},
                                        "volume": 4, "intro": {"x": 1, "y": 2}})
            self.assertEqual(list(manifest["songs"]), ["1", "7", "2"])
            self.assertEqual((staging / "audio/a.wav").read_bytes(), b"a")
            self.assertEqual((staging / "audio/b.wav").read_bytes(), b"b")
            self.assertEqual((staging / "first.json").read_bytes(), b"{}")
            self.assertEqual((staging / "audio/cue-1.mid").read_bytes(), b"song")


class StageProgressTests(unittest.TestCase):
    def test_complete_recheck_keeps_scenery_progress_monotonic(self):
        values = []
        track = extract_assets.SceneryProgress(lambda msg: None, lambda key, n, total: values.append(n), 1)
        track(LEVEL_MESSAGE.format(number=3))
        for _attempt in range(2):
            track(ROOMS_MESSAGE.format(done=1, total=100))
            track(ROOMS_MESSAGE.format(done=100, total=100))
            track(COMBINATIONS_MESSAGE.format(done=10, total=10))
        track(SAVING_MESSAGE)
        self.assertEqual(values, sorted(set(values)))
        self.assertEqual(values[-1], 1000)

    def test_parallel_scenery_progress_follows_the_cavern_messages_to_the_end(self):
        messages, steps = [], []
        scenery = extract_assets.SceneryProgress(messages.append, lambda *step: steps.append(step), 12)
        sequence = [LEVEL_MESSAGE.format(number=number) for number in range(3, 15)]
        sequence += [ROOMS_MESSAGE.format(done=done, total=381) for done in range(1, 382, 20)]
        sequence += [ROOMS_MESSAGE.format(done=381, total=381)]
        sequence += [COMBINATIONS_MESSAGE.format(done=done, total=5299) for done in range(513, 5300, 400)]
        sequence += [COMBINATIONS_MESSAGE.format(done=5299, total=5299), 'Cavern entrance animation...']
        sequence += [SAVING_MESSAGE] * 12
        values = []
        for message in sequence:
            scenery(message)
            values.append(steps[-1][1])
        self.assertEqual(messages, sequence)
        self.assertEqual(values, sorted(values))
        self.assertEqual(steps[-1], ('scenery', 1000, 1000))
        # The twelve levels' rooms are 15%, the dependency renders half.
        self.assertEqual(values[11], 150)
        self.assertEqual(values[len(sequence) - 12 - len(range(513, 5300, 400)) - 3], 650)
        # Unchanged values are not repeated.
        self.assertEqual(len(steps), len(set(steps)))

    def test_serial_scenery_progress_counts_prepared_and_saved_levels(self):
        steps = []
        scenery = extract_assets.SceneryProgress(lambda _text: None, lambda *step: steps.append(step), 2,
                                                 parallel=False)
        for message in (PREPARING_MESSAGE.format(number=3), 'Cavern scenery: room 1/32',
                        PREPARING_MESSAGE.format(number=4), SAVING_MESSAGE, SAVING_MESSAGE):
            scenery(message)
        self.assertEqual([value for _stage, value, _total in steps], [0, 150, 650, 1000])

    def test_music_progress_reads_the_song_count(self):
        messages, steps = [], []
        song = extract_assets._music_progress(messages.append, lambda *step: steps.append(step))
        song('Preparing music: FallKill.mmf  (1/70)')
        song('Preparing music: RoofA (2/70)')
        self.assertEqual(steps, [('music', 1, 70), ('music', 2, 70)])
        self.assertEqual(len(messages), 2)
