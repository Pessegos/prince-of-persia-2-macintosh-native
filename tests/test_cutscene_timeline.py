"""Random access to a chapter must reproduce uninterrupted private playback."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from PIL import Image

from pop2.cutscene_bar import ChapterBar, Fade, LEFT, RIGHT, clock
from pop2.cutscene_covers import chapter_player, resume_chapter_audio
from pop2.cutscene_timeline import ChapterTimeline
from pop2.cutscenes import CHAPTERS
from pop2.intro import IntroAssets, IntroPlayer
from pop2.paths import ASSET_DIR


class TimelineTests(unittest.TestCase):
    def test_motion_extends_the_hold_and_reverses_either_fade_without_a_jump(self):
        fade = Fade(0.16, 0.28)
        self.assertEqual(fade.opacity(0), 0)
        fade.show(10, 2)
        self.assertEqual(fade.opacity(10), 0)
        fade.show(10.04, 2)
        self.assertAlmostEqual(fade.opacity(10.08), 0.5)
        self.assertEqual(fade.opacity(10.2), 1)
        self.assertFalse(fade.changing(11))
        self.assertAlmostEqual(fade.opacity(11.9), 0.5)
        fade.show(11.9, 2)
        self.assertAlmostEqual(fade.opacity(11.9), 0.5)
        self.assertGreater(fade.opacity(11.94), 0.5)
        self.assertEqual(fade.opacity(12), 1)
        self.assertEqual(fade.opacity(13.9), 0)
        self.assertFalse(fade.changing(13.9))
        fade.show(30)
        fade.hide(30.08)
        self.assertAlmostEqual(fade.opacity(30.08), 0.5)
        self.assertLess(fade.opacity(30.15), 0.5)
        self.assertEqual(fade.opacity(31), 0)

    def test_leaving_a_dimming_track_brings_back_only_the_strip(self):
        player = IntroPlayer(SimpleNamespace(program={'audio': {}, 'operations': [
            {'op': 'wait', 'args': [600]}]}))
        bar = ChapterBar(player)
        bar.move((120, 374), 10)
        self.assertAlmostEqual(bar.strip.opacity(11.93), 0.15625)
        bar.move((100, 100), 11.93)
        self.assertAlmostEqual(bar.card.opacity(11.93), bar.strip.opacity(11.93))
        self.assertLess(bar.card.opacity(11.95), bar.card.opacity(11.93))
        self.assertGreater(bar.strip.opacity(11.95), bar.strip.opacity(11.93))
        self.assertEqual(bar.card.opacity(12), 0)

    def test_time_labels_keep_whole_seconds_after_a_fractional_pointer_round_trip(self):
        self.assertEqual(clock(4.999999999999998), '0:05')
        self.assertEqual(clock(59.99999999999999), '1:00')
        self.assertEqual(clock(4.999), '0:04')

    def test_preview_forks_the_dissolve_and_clocks_and_cannot_replay_earlier_sounds(self):
        assets = SimpleNamespace(program={
            'audio': {'1': {'duration': 20}, '2': {'duration': 2}, '3': {'duration': 10}},
            'operations': [
                {'op': 'sound', 'args': [1, 0]}, {'op': 'sound', 'args': [2, 1]},
                {'op': 'fill', 'args': [3, [0, 0, 384, 512]]},
                {'op': 'dissolve', 'args': [240]}, {'op': 'sound', 'args': [3, 1]},
                {'op': 'wait_current', 'args': [1]}, {'op': 'stop', 'args': [0]},
                {'op': 'wait', 'args': [60]}]})
        audio = Mock(music_source='mac')
        live = IntroPlayer(assets, audio)
        audio.reset_mock()
        before = live.display.tobytes()
        timeline = ChapterTimeline(live)
        late = timeline.at(6)
        during = timeline.at(3)
        early = timeline.at(1)
        self.assertIsNone(early.audio)
        self.assertEqual(live.display.tobytes(), before)
        self.assertEqual(live.time, 0)
        self.assertEqual(live.transition[3][0], 0)
        live.advance(1)
        self.assertEqual(early.display.tobytes(), live.display.tobytes())
        self.assertNotEqual(during.display.tobytes(), live.display.tobytes())
        self.assertEqual(audio.mock_calls, [])
        resume_chapter_audio(during, audio)
        audio.play_intro.assert_called_once_with(1, 0, offset=3)
        audio.reset_mock()
        resume_chapter_audio(late, audio)
        self.assertEqual(audio.play_intro.call_count, 2)
        audio.play_intro.assert_any_call(1, 0, offset=6)
        audio.play_intro.assert_any_call(3, 1, offset=6 - late.playing[1][1])
        self.assertEqual(timeline.at(-1).time, 0)
        self.assertTrue(timeline.at(100).done)

    def test_selected_arrangement_sets_the_clock_even_when_read_silently(self):
        chapter = SimpleNamespace(key='voyage', program='ending.json')
        assets = SimpleNamespace(program={
            'audio': {'1': {'duration': 12}},
            'operations': [{'op': 'sound', 'args': [1, 0]}, {'op': 'wait_current', 'args': [0]}]})
        audio = Mock(music_source='dos-sb')
        audio.scene_metadata.return_value = {'1': {'duration': 9}}
        player = chapter_player(chapter, assets, timing_audio=audio)
        timeline = ChapterTimeline(player)
        self.assertEqual(timeline.source, 'dos-sb')
        self.assertEqual(timeline.duration, 9)
        self.assertEqual(timeline.at(8).playing[0], (1, 0, 9))
        audio.play_intro.assert_not_called()

    def test_hover_and_drag_use_the_same_chapter_clock_and_clip_both_ends(self):
        from tests.test_cutscene_viewer import CaptionFont

        assets = SimpleNamespace(program={
            'audio': {'1': {'duration': 16}},
            'operations': [{'op': 'sound', 'args': [1, 0]}, {'op': 'wait_current', 'args': [0]}]})
        player = IntroPlayer(assets)
        bar = ChapterBar(player)
        self.assertFalse(bar.visible(0, False))
        for x, elapsed in [(LEFT, 0), ((LEFT + RIGHT) / 2, 8), (RIGHT, 16)]:
            bar.move((x, 374), 10)
            self.assertEqual(bar.target(), elapsed)
            bar.preview()
            image = Image.new('RGBA', (512, 384), 'black')
            bar.draw(image, CaptionFont(), player, 10.5, False)
            (left, top, right, bottom), picture = image.info['replay_preview']
            self.assertTrue(0 < left < right < 510 and 0 < top < bottom < 365)
            self.assertEqual(picture.small.size, (right - left, bottom - top))
            self.assertEqual(player.time, 0)
        self.assertFalse(bar.visible(12, False))
        self.assertTrue(bar.visible(12, True))
        bar.dragging = True
        bar.move((-50, 180), 12)
        self.assertEqual(bar.target(), 0)
        bar.move((610, 180), 12)
        self.assertEqual(bar.target(), 16)
        self.assertTrue(bar.visible(16, False))


@unittest.skipUnless(all((ASSET_DIR / c.program).is_file() for c in CHAPTERS), 'Imported chapters required')
class ImportedTimelineTests(unittest.TestCase):
    def test_each_chapter_in_reverse_order_matches_its_forward_frames_and_active_cues(self):
        for chapter in CHAPTERS:
            with self.subTest(chapter=chapter.key):
                assets = IntroAssets(program_name=chapter.program)
                forward = chapter_player(chapter, assets, ambience=lambda: True)
                start = forward.time
                timeline = ChapterTimeline(forward)
                # Sample the boundary, long holds, active movement and the last transition.
                samples = sorted({0, 0.1, chapter.preview_seconds, timeline.duration * 0.6,
                                  timeline.duration - 0.025, timeline.duration})
                expected = []
                for elapsed in samples:
                    forward.advance(max(0, start + elapsed - forward.time))
                    expected.append((elapsed, forward.frame().tobytes(), forward.playing.copy(),
                                     forward.position, forward.done))
                self.assertTrue(forward.done)
                self.assertAlmostEqual(forward.time - start, timeline.duration)
                for elapsed, frame, playing, position, done in reversed(expected):
                    reader = timeline.at(elapsed)
                    self.assertAlmostEqual(timeline.elapsed(reader), elapsed)
                    self.assertEqual((reader.playing, reader.position, reader.done), (playing, position, done))
                    self.assertTrue(reader.frame().tobytes() == frame, (chapter.key, elapsed))
                    reader.advance(1200)
                    self.assertTrue(reader.done)
                    self.assertAlmostEqual(reader.time, forward.time)
