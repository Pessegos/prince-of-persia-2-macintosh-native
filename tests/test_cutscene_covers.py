import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from pop2.cutscene_covers import COVER_SHOTS, COVER_SIZE, ChapterPreviews, selected_cover
from pop2.cutscenes import CHAPTERS
from pop2.paths import ASSET_DIR
from pop2.playback_navigation import PlaybackPart


class CoverCompositionTests(unittest.TestCase):
    def test_the_updated_title_fills_the_sixteen_nine_card(self):
        player = Mock()
        player.frame.return_value = Image.new('RGB', (512, 384), '#ff8844')
        cover = selected_cover(player, 'opening_titles')
        self.assertEqual(cover.size, COVER_SIZE)
        self.assertEqual(cover.getpixel((0, 0)), (255, 136, 68))
        self.assertEqual(cover.getpixel((1023, 575)), (255, 136, 68))


class CoverWarmupTests(unittest.TestCase):
    """After an update or an import, the viewer's first opening drew every cover (about
    2.5 s at 3440x1440): the process the game launches beside itself draws them first."""

    def test_a_cache_miss_during_menu_read_ahead_never_runs_a_film(self):
        from pop2.cutscene_covers import read_cached_covers

        with TemporaryDirectory() as directory:
            directory = Path(directory)
            (directory / CHAPTERS[0].program).write_text('{}')
            with patch.object(ChapterPreviews, 'snapshot', side_effect=AssertionError('replayed a film')):
                provider, complete = read_cached_covers('launch', directory)
            self.assertFalse(complete)
            self.assertEqual(provider.frames, {})
            self.assertFalse((directory / '.developer-cache').exists())

    def test_the_launch_process_draws_the_covers_the_viewer_then_reads(self):
        from pop2.cutscene_covers import cover_provider, warm_cutscene_covers

        with TemporaryDirectory() as directory:
            directory = Path(directory)
            for chapter in CHAPTERS[:-1]:   # the epilogue is not imported
                (directory / chapter.program).write_text('{}')

            def snapshot(_provider, index, players=None):
                return Image.new('RGB', COVER_SIZE, (index, 40, 80))

            with patch.object(ChapterPreviews, 'snapshot', side_effect=snapshot, autospec=True) as drawn:
                warm_cutscene_covers(directory, fingerprint='launch')
            self.assertEqual([call.args[1] for call in drawn.call_args_list], list(range(len(CHAPTERS) - 1)))
            viewer = cover_provider('launch', directory=directory)
            with patch.object(viewer, 'snapshot', side_effect=AssertionError('drawn on opening')):
                for index in range(len(CHAPTERS) - 1):
                    self.assertEqual(viewer.group((index,))[index].getpixel((0, 0)), (index, 40, 80))
            self.assertFalse((directory / '.developer-cache' / f'cutscene-covers-v1-{len(CHAPTERS) - 1}.zip')
                             .exists())

    def test_f1_never_waits_for_a_slow_read_or_restarts_it_when_f3_opens(self):
        from threading import Event, get_ident
        from types import SimpleNamespace
        from pop2.cutscene_covers import cover_provider
        from pop2.menu_warmup import cover_steps

        scene = SimpleNamespace(warming_previews=True, resources=object())
        ready = Event()
        main = get_ident()
        provider = cover_provider('test')

        def read(_fingerprint):
            self.assertNotEqual(get_ident(), main)
            self.assertTrue(ready.wait(5))
            return provider, True

        with patch('pop2.cutscene_covers.read_cached_covers', side_effect=read) as loading:
            first = cover_steps(scene)
            try:
                self.assertGreater(next(first), 0)
                first.close()
                second = cover_steps(scene)
                self.assertGreater(next(second), 0)
                self.assertFalse(hasattr(scene, '_cutscene_previews'))
            finally:
                ready.set()
            scene.cover_read.result(timeout=5)
            with self.assertRaises(StopIteration) as done:
                next(second)
            self.assertTrue(done.exception.value)
            loading.assert_called_once()
            self.assertIs(scene._cutscene_previews, provider)
            self.assertIs(provider.resources, scene.resources)
            self.assertEqual(scene.development_preview_fingerprint, 'test')

    def test_the_launch_process_keeps_ownership_of_missing_covers(self):
        from concurrent.futures import Future
        from types import SimpleNamespace
        from pop2.cutscene_covers import cover_provider
        from pop2.menu_warmup import card_steps

        scene = SimpleNamespace(warming_previews=True, cover_read=Future())
        scene.cover_read.set_result((cover_provider('stale'), False))
        viewer = Mock()
        self.assertEqual(list(card_steps(scene, viewer, (1000, 750), None)), [])
        self.assertIsNone(scene.cover_read)
        self.assertFalse(hasattr(scene, '_cutscene_previews'))
        viewer.card_image.assert_not_called()

    def test_the_covers_come_before_the_maps_and_do_not_stop_them(self):
        from pop2.preview_cache import warm_preview_caches

        order = Mock()
        with patch('pop2.cutscene_covers.warm_cutscene_covers', order.covers),                 patch('pop2.development_map.warm_development_maps', order.maps):
            warm_preview_caches()
            order.covers.side_effect = RuntimeError('no covers')
            warm_preview_caches()
        self.assertEqual([name for name, _args, _kwargs in order.mock_calls],
                         ['covers', 'maps', 'covers', 'maps'])
        with patch('pop2.preview_cache.warm_preview_caches') as warm:
            from pop2.worker_app import main

            main(['--warm-map-cache'])
        warm.assert_called_once_with()

    def test_the_launch_process_draws_without_tk(self):
        # The release runs it with the signed official Python, which has no Tk: the
        # covers were drawn by the viewer's module, which needs it.
        import subprocess
        import sys

        from pop2.paths import PROJECT_DIR

        # The covers' own drawing (snapshot) loads these modules as it goes.
        script = '\n'.join((
            "import sys, tempfile, pathlib",
            "from unittest.mock import patch",
            "sys.modules['tkinter'] = sys.modules['_tkinter'] = None",
            "import pop2.worker_app, pop2.intro, pop2.carpet, pop2.caverns, pop2.ruins_ambience",
            "from PIL import Image",
            "from pop2.cutscene_covers import ChapterPreviews, warm_cutscene_covers",
            "with tempfile.TemporaryDirectory() as directory:",
            "    (pathlib.Path(directory) / 'intro.json').write_text('{}')",
            "    with patch.object(ChapterPreviews, 'snapshot', return_value=Image.new('RGB', (1024, 576))):",
            "        warm_cutscene_covers(pathlib.Path(directory), fingerprint='no tk')",
            "    assert (pathlib.Path(directory) / '.developer-cache/cutscene-covers-v1-0.zip').is_file()",
        ))
        subprocess.run([sys.executable, '-c', script], cwd=PROJECT_DIR, check=True, capture_output=True)


@unittest.skipUnless(all((ASSET_DIR / c.program).is_file() for c in CHAPTERS),
                     'Imported story programs required')
class ImportedSelectedCoverTests(unittest.TestCase):
    def test_covers_match_the_users_chosen_crops(self):
        # RGB hashes of the chosen PNGs (including the exported tree crop) fitted into 1024x576,
        # without an additional crop. No game artwork is stored in tests.
        expected = {
            'opening': '8c2a1c8e0451f0a255ce330f96ccaa47f60733a31fb28d19e01dbe51bb60cf54',
            'opening_titles': '6f9d1cb45cc6f096ce6dad91f81a7f8b747187e374c6dfa5e237c91559d66139',
            'opening_story': 'cb521138e947aaa4091bf525709d52767154d94bbcd366007cbc21874ebe6beb',
            'voyage': '47838e11ac0e73ad3398ff816e1c262ef4cf36f1db23112b85501976bc66d7bb',
            'discovery': '7a809b06ca73a7b7b2651915364c5b583260068df2b3af3c34bbc5bc57351df4',
            'tree1': '05ca1b97b4bd30b554efcfa9b31e7a6ee855d94998d74a33960182da5eae53c3',
            'carpet': 'dd0640e6b4bc449f69d4fa8671f23e453c312d107f33dd596f0e13d79e30cda6',
            'vision': '1e9d3b5622f8ab3ef2e6cef761bee08f3aa38fe5cefd607c257d9f2595762c13',
            'horse': '819555f6e2869d00d8e056c8561de5d499d47695d7d14f08999cb3f5fd9190b0',
            'tower': 'f367390ae6137ab0551769108e4f15146cbd07581789af9eb7fae9fd2bb24748',
            'spell': 'e385a0476ffa1fae58770c53f245585f07ff7d16848d6722bcc4b28b15d864ea',
            'happy': '0526bdcfd3a3fc12c8db28256896f90378d23bae6dcb6a1d0fb108605c8d3c68',
        }
        self.assertEqual(set(COVER_SHOTS), {c.key for c in CHAPTERS})
        provider = ChapterPreviews(None, (), None, 'unused')
        for index, chapter in enumerate(CHAPTERS):
            with self.subTest(chapter=chapter.key):
                cover = provider.snapshot(index)
                self.assertEqual(cover.size, COVER_SIZE)
                self.assertEqual(hashlib.sha256(cover.tobytes()).hexdigest(), expected[chapter.key])

    def test_selected_cover_cache_is_reused_by_a_new_provider(self):
        from pop2.intro import IntroAssets

        parts = tuple(PlaybackPart(c.title, c.program.removesuffix('.json'),
                                  round(c.preview_seconds * 1000)) for c in CHAPTERS)
        with TemporaryDirectory() as directory:
            first = ChapterPreviews(None, parts, None, 'selected-cover-test', Path(directory))
            first.assets['intro'] = IntroAssets(program_name='intro.json')
            expected = first.group((0,))[0]
            second = ChapterPreviews(None, parts, None, 'selected-cover-test', Path(directory))
            with patch.object(second, 'snapshot', side_effect=AssertionError('Warm cover was rebuilt')):
                actual = second.group((0,))[0]
            self.assertEqual(actual.tobytes(), expected.tobytes())
