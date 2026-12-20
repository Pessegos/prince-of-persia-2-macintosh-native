"""Passive replay markers, personal bests and bookmarks, without game files."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from pop2.ghost_bookmarks import Bookmarks, FILE_LIMIT, MAX_BOOKMARKS
from pop2.ghost_comparison import Comparison
from pop2.ghost_highlights import CLIP_TICKS, MAX_CLIPS, Highlights, Moment, montage
from pop2.ghost_markers import pins
from pop2.ghost_pose import DIED, HIDDEN, LOADED, RETRY, SECOND_SWORD, SHADOW
from pop2.ghost_track import Track
from tests.test_ghost_track import pose, segment
from tests.test_hall_history import finish


def course(row):
    track = Track()
    for n, part in row.campaign.levels.items():
        segment(track, n, [pose(1)] * (part.ticks // 5))
    return track


class BookmarkTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hall = Path(folder.name) / 'hall.json'
        self.row = finish()

    def open(self):
        return Bookmarks(self.row.ticks, self.row, self.hall)

    def test_exact_points_per_victory_opening_writes_nothing_and_two_writers_keep_both_edits(self):
        a, b = self.open(), self.open()
        self.assertFalse(a.path.parent.exists())
        self.assertTrue(a.change(5901))
        self.assertTrue(b.change(5))
        self.assertEqual(self.open().points, (5, 5901))
        a.change(5901)
        self.assertEqual(self.open().points, (5,))
        b.change(5901)  # Both asked to remove it. Never add it back.
        self.assertEqual(self.open().points, (5,))
        self.assertEqual(Bookmarks(self.row.ticks, finish(), self.hall).points, ())
        self.assertFalse(self.hall.exists())
        self.assertFalse(list(a.path.parent.glob('*.p2r')))
        self.assertFalse(list(a.path.parent.glob('.pop2-hall-*')))

    def test_bad_future_mismatched_and_excessive_bookmarks_survive_playback_and_edits(self):
        a = self.open()
        a.change(300)
        good = json.loads(a.path.read_text())
        changes = [dict(schema=True), dict(schema=2), dict(id='wrong'), dict(total=10),
                   dict(other=0), dict(points=True), dict(points=[0.0]), dict(points=[True]),
                   dict(points=[-1]), dict(points=[a.total]), dict(points=[1, 0]),
                   dict(points=[5, 5]), dict(points=list(range(MAX_BOOKMARKS + 1)))]
        for raw in [b'\xff', b'[', b'x' * (FILE_LIMIT + 1),
                    *(json.dumps({**good, **c}).encode() for c in changes)]:
            a.path.write_bytes(raw)
            b = self.open()
            self.assertTrue(b.error)
            self.assertEqual(b.points, ())
            self.assertFalse(b.change(0))
            self.assertEqual(a.path.read_bytes(), raw)

    def test_failed_write_preserves_points_and_limit_allows_removal(self):
        a = self.open()
        a.change(52)
        with patch('pop2.ghost_bookmarks.write_json', side_effect=OSError):
            self.assertFalse(a.change(44))
        self.assertTrue(a.error)
        self.assertEqual(a.points, (52,))
        self.assertEqual(self.open().points, (52,))
        a.path.write_text(json.dumps({**json.loads(a.path.read_text()), 'points': list(range(MAX_BOOKMARKS))}))
        self.assertFalse(a.change(MAX_BOOKMARKS))
        self.assertTrue(a.change(52))
        self.assertTrue(a.change(MAX_BOOKMARKS))
        self.assertFalse(a.error)
        self.assertEqual(a.points, self.open().points)

    def test_practice_only_in_memory_and_strict_bounds(self):
        a = Bookmarks(10)
        self.assertTrue(a.change(0))
        self.assertTrue(a.change(9))
        self.assertEqual(a.points, (0, 9))
        for bad in (-1, 10, True, 0.1):
            with self.assertRaises(ValueError):
                a.change(bad)
        self.assertIsNone(a.path)
        self.assertEqual(Bookmarks(10).points, ())


class HighlightTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.hall = Path(folder.name) / 'hall.json'

    def test_pins_respect_the_viewport_and_the_finish_is_not_attached_to_a_distant_marker(self):
        events = [Moment(0, 1, 'death'), Moment(1, 1, 'bookmark'), Moment(2, 1, 'retry'),
                  Moment(900, 2, 'best'), Moment(2000, 3, 'finish')]
        left, middle, right = pins(events, 2000)
        self.assertEqual((left.x, left.moment, left.caption), (6, events[1], 'Bookmark  +2'))
        self.assertEqual((middle.moment, middle.count), (events[3], 1))
        self.assertEqual((right.x, right.moment), (505, events[4]))
        dense = pins([Moment(i, 1, 'death') for i in range(5000)], 5000)
        self.assertTrue(all(b.x - a.x >= 10 for a, b in zip(dense, dense[1:])))
        self.assertEqual(sum(m.count for m in dense), 5000)

    def test_death_and_manual_retry_use_last_playable_tick_not_load_or_health(self):
        a = Track()
        segment(a, 2, [pose(1, life=0), pose(1, 6), pose(1, flags=RETRY | DIED), pose(2, flags=LOADED),
                       pose(3), pose(3, flags=RETRY)])
        segment(a, 3, [pose(1, flags=RETRY), pose(2)])
        data = Highlights(a)
        self.assertEqual([(m.level, m.tick, m.kind) for m in data.moments],
                         [(2, 10, 'death'), (2, 25, 'retry'), (3, 31, 'retry'), (3, 41, 'finish')])

    def test_personal_records_and_largest_changes_use_only_this_players_prior_ranked_times(self):
        earlier = finish('JOÃO')
        earlier.campaign.levels[3].ticks = 45
        earlier.campaign.levels[4].ticks = 50
        earlier.campaign.levels[6].ticks = 95
        earlier.campaign.levels[7].ticks = 25  # The pair ties, no individual best.
        earlier.campaign.levels[8].ticks = 85
        recent = finish('João')
        later = finish('João', 900)
        history = [finish('Other', 800), finish('João', 800, assisted=True),
                   finish('João', 800, partial=True), earlier, recent, later]
        data = Highlights(course(recent), recent, history=history, hall=self.hall)
        self.assertEqual([(m.level, m.kind, m.amount) for m in data.moments],
                         [(3, 'loss', 15), (8, 'best', 60), (8, 'gain', 25), (14, 'finish', 0)])
        self.assertEqual(data.moments[0].tick, 179)
        self.assertEqual(data.moments[1].label, 'New best 0:01.00')
        self.assertFalse(self.hall.exists())

    def test_no_loads_continuous_pair_and_first_win(self):
        a, b = finish(loads=1), finish()
        a.campaign.levels[6].ticks += 50
        for row, filtered in ((a, False), (b, True)):
            data = Highlights(course(row), row, history=[a, b], hall=self.hall, uninterrupted=filtered)
            self.assertEqual(data.moments, (Moment(row.ticks, 14, 'finish'),))
        data = Highlights(course(b), b, history=[a, b], hall=self.hall)
        best, gain, _ = data.moments
        self.assertEqual((best.levels, best.tick, best.amount), ('6-7', 419, 120))
        self.assertEqual((gain.levels, gain.amount, gain.kind), ('6-7', 50, 'gain'))

    def test_both_perspectives_reuse_trimmed_gain_and_loss_stretches_and_pair_the_fork_once(self):
        a, b = Track(), Track()
        segment(a, 6, [pose(1), pose(1, action=2), pose(1), pose(2)])
        segment(b, 6, [pose(1), pose(1), pose(2)])
        segment(a, 7, [pose(1)])
        segment(b, 7, [pose(1), pose(2), pose(3)], entry=2)
        pair = Comparison(a, b)
        for p in (pair, pair.swap()):
            marks = Highlights(p.run, pair=p).moments[:-1]
            self.assertEqual(len(marks), 2)
            self.assertEqual(set(m.span for m in marks), set(p.cue(s) for s in p.analyse(6).highlights))
            self.assertEqual(marks[0].tick, 5)
            self.assertTrue(all(m.paired for m in marks))
            self.assertEqual([m.kind for m in marks], ['gain', 'loss'] if p.swapped else ['loss', 'gain'])

    def test_first_clean_run_has_a_short_chronological_reel_not_fourteen_false_personal_bests(self):
        row = finish()
        for level in row.campaign.levels.values():
            level.ticks = 2000
        data = Highlights(course(row), row, history=[row], hall=self.hall)
        self.assertEqual(len(data.clips), 14)
        self.assertEqual(len(data.moments), 1)
        for i, clip in enumerate(data.clips, 1):
            self.assertEqual((clip.start, clip.stop), (i * 2000 - CLIP_TICKS, i * 2000))
        self.assertEqual(data.clips[-1].moment.kind, 'finish')

    def test_quiet_levels_show_recorded_pickups_and_close_calls_but_not_across_loads(self):
        a = Track()
        segment(a, 1, [pose(1), pose(1, life=1)])
        segment(a, 2, [pose(1), pose(1, flags=LOADED | SECOND_SWORD, sequence=91, life=1)])
        segment(a, 3, [pose(1), pose(1, life=1), pose(1, sequence=91, flags=SECOND_SWORD)])
        segment(a, 4, [pose(1), pose(1, sequence=78, life=4, capacity=4)])
        segment(a, 5, [pose(1), pose(1, flags=SHADOW, life=1)])
        segment(a, 6, [pose(1, flags=HIDDEN), pose(1, life=1)])
        segment(a, 7, [pose(1), pose(1, sequence=91), pose(1, sequence=78)])
        segment(a, 8, [pose(1), pose(1, life=1)])
        segment(a, 9, [pose(1), pose(1, life=1)])
        segment(a, 10, [pose(1), pose(1, life=1)])
        data = Highlights(a)
        self.assertEqual([c.moment.kind for c in data.clips],
                         ['danger', 'end', 'sword', 'life', 'end', 'end', 'end', 'danger', 'end', 'finish'])
        self.assertEqual([m.kind for m in data.moments], ['finish'])
        self.assertEqual(data.clips[2].moment.tick, a.levels[3].start + 10)
        with patch('pop2.ghost_highlights.chapter', side_effect=AssertionError):
            self.assertTrue(data.toggle(1))
            self.assertEqual(data.clips[0].moment.kind, 'bookmark')
            self.assertTrue(data.toggle(1))
            self.assertEqual(data.clips[0].moment.kind, 'danger')

    def test_trim_a_short_overlap_and_reserve_space_for_other_levels_after_repeated_deaths(self):
        a = Track()
        segment(a, 1, [pose(1)] * 6000)
        segment(a, 2, [pose(1)] * 200)
        segment(a, 3, [pose(1)] * 200)
        events = [Moment(300, 1, 'gain', 55), Moment(891, 1, 'bookmark')]
        events.extend(Moment(t, 1, 'death') for t in range(1800, 29800, 700))
        events.append(Moment(a.ticks, 3, 'finish'))
        clips = montage(a, events)
        self.assertEqual(len(clips), MAX_CLIPS)
        self.assertEqual([c.moment for c in clips[:2]], events[:2])
        self.assertEqual(clips[0].stop, clips[1].start)
        self.assertEqual([c.moment.kind for c in clips[-2:]], ['end', 'finish'])
        self.assertTrue(all(left.stop <= right.start for left, right in zip(clips, clips[1:])))

    def test_dense_retries_cannot_exclude_the_finish_or_repeat_footage(self):
        a = Track()
        segment(a, 1, [pose(1)] * 16000)
        events = [Moment(t, 1, 'death') for t in range(0, a.ticks, 120)]
        events.extend([Moment(a.ticks - 640, 1, 'bookmark'), Moment(22006, 1, 'bookmark'),
                       Moment(13800, 1, 'loss', 12), Moment(a.ticks - 1, 1, 'finish')])
        clips = montage(a, events)
        self.assertEqual(len(clips), MAX_CLIPS)
        self.assertTrue(all(c.start <= c.moment.tick < c.stop for c in clips))
        self.assertTrue(all(left.stop <= right.start for left, right in zip(clips, clips[1:])))
        self.assertEqual(clips[-1].stop, a.ticks)
        self.assertEqual({c.moment.kind for c in clips}, {'death', 'bookmark', 'loss', 'finish'})
        self.assertLessEqual(sum(c.stop - c.start for c in clips), 180 * 60)


class HighlightPlayerTests(unittest.TestCase):
    def viewer(self, *, compare=False):
        from pop2.ghost_viewer import RouteViewer

        a, b = Track(), Track()
        segment(a, 1, [pose(1)] * 125 + [pose(2)] * 210)
        segment(b, 1, [pose(1)] * 120 + [pose(2)] * 220)
        for t in (a, b):
            segment(t, 2, [pose(1)] * 200)
        v = RouteViewer(a, None, comparison=Comparison(a, b) if compare else None)
        self.addCleanup(v.close)
        return v

    def test_exits_hold_the_last_picture_with_the_official_split_then_resume_in_the_next_level(self):
        v = self.viewer()
        part = v.track.levels[1]
        for kind in ('end', 'best', 'gain', 'loss'):
            mark = Moment(part.ticks - 1, 1, kind)
            self.assertEqual(mark.elapsed, part.ticks)
            v.show_moment(mark)
            self.assertEqual((v.elapsed, v.tick), (part.ticks, part.ticks - 1))
            self.assertIs(v.track.section_at(v.tick), part)
            v.activate('play')
            self.assertTrue(v.playing)
            self.assertEqual((v.elapsed, v.tick), (part.ticks, part.ticks))
            self.assertEqual(v.track.section_at(v.tick).number, 2)
        v.show_moment(v.highlights.moments[-1])
        self.assertEqual((v.position, v.elapsed), (v.total, v.total))
        v.activate('play')
        self.assertTrue(v.playing)
        self.assertEqual((v.position, v.elapsed), (0, 0))

    def test_timeline_plays_the_action_before_a_retry_split_or_finish_at_the_selected_speed(self):
        view = self.viewer()
        view.rate = 2
        part = view.track.levels[2]
        for kind, lead in (('death', 360), ('retry', 300), ('best', 180), ('gain', 180),
                           ('loss', 180), ('bookmark', 0), ('finish', 180)):
            with self.subTest(kind=kind):
                mark = Moment(view.total if kind == 'finish' else view.total - 1, 2, kind)
                view.show_moment(mark)
                self.assertEqual(view.position, mark.tick)
                self.assertFalse(view.playing)
                view.show_moment(mark, play=True)
                self.assertEqual(view.position, mark.tick - lead)
                self.assertEqual(view.rate, 2)
                self.assertTrue(view.playing)
                self.assertIsNone(view.selected)
        view.show_moment(Moment(part.start + 9, 2, 'death'), play=True)
        self.assertEqual(view.position, part.start)

    def test_automatic_seeks_skip_unheard_cues_and_finish_without_a_live_timer(self):
        from unittest.mock import Mock, call
        from pop2.ghost_sound import MIXED, START, Soundtrack

        view = self.viewer()
        first, last = view.track.levels.values()
        first.stage.sounds = [(227, ((START, 1, MIXED),)), (330, ((START, 2, MIXED),))]
        last.stage.sounds = [(10, ((START, 3, MIXED),)), (92, ((START, 4, MIXED),))]
        engine = Mock(speaker=False)
        view.sound = Soundtrack(view.track, engine)
        view.watch_highlights()
        self.assertEqual(view.tick, first.ticks - CLIP_TICKS)
        view.advance(10)
        view.advance(19)
        self.assertEqual(view.reel.index, 1)
        self.assertEqual(view.tick, view.total - CLIP_TICKS)
        self.assertEqual(engine.playback.play_effect.call_args_list, [call(1), call(4)])
        engine.reset.assert_called_once_with()
        view.advance(28)
        self.assertFalse(view.playing)
        self.assertEqual(view.position, view.total)
        view.activate('play')
        self.assertEqual((view.reel.index, view.playing), (0, True))
        self.assertEqual(view.tick, first.ticks - CLIP_TICKS)
        view.activate('next')
        self.assertEqual(view.reel.index, 1)
        view.activate('next')
        self.assertEqual(view.position, view.total)
        view.activate('previous')
        self.assertEqual(view.tick, view.total - CLIP_TICKS)
        self.assertFalse(view.playing)

    def test_pause_resume_speed_bookmark_and_manual_scrubbing(self):
        v = self.viewer()
        v.watch_highlights()
        v.advance(1)
        v.activate('play')
        v.advance(25)
        self.assertEqual(v.tick, v.reel.clip.start)
        v.activate('rate')
        v.activate('play')
        v.advance(26)
        v.advance(27)
        self.assertEqual(v.tick, v.reel.clip.start + 120)
        original = v.reel.clips
        v.highlights.toggle(v.tick)
        self.assertIs(v.reel.clips, original)
        v.activate('seek', x=18)
        self.assertEqual(v.tick, v.seek_tick(18))
        self.assertTrue(v.dragging)
        self.assertIsNone(v.reel)

    def test_neighbouring_bookmarks_with_the_same_caption_never_share_stale_pictures(self):
        from concurrent.futures import Future

        v = self.viewer()
        for tick in (300, 360, 420):
            v.highlights.toggle(tick)
        a, b, c = v.highlights.pins[:3]
        preview = v.preview
        with patch('pop2.ghost_preview.ThreadPoolExecutor') as pool:
            pool.return_value.submit.side_effect = lambda *args: Future()
            v.hover(a.x, marker=True)
            preview.job.set_result(object())
            preview.poll()
            self.assertEqual(preview.shown.tick, 300)
            v.hover(b.x, marker=True)
            self.assertIsNone(preview.shown)
            previous = preview.job
            v.hover(c.x, marker=True)
            previous.set_result(object())
            preview.poll()
            self.assertIsNone(preview.shown)
            self.assertEqual(preview.target.tick, 420)
            preview.job.set_result(object())
            preview.poll()
            self.assertEqual(preview.shown.tick, 420)
            self.assertEqual(pool.call_count, 1)

    def test_preview_and_selected_gain_use_the_same_alignment_without_moving_the_playing_run(self):
        from PIL import Image

        v = self.viewer(compare=True)
        initial = v.comparison
        gain = next(p for p in v.highlights.pins if p.moment.kind == 'gain')
        with patch('pop2.ghost_preview.thumbnail', return_value=Image.new('RGB', (1, 1))):
            v.hover(gain.x, marker=True)
            shown = v.preview.reader.comparison
            self.assertEqual((shown.sync, shown.highlight), ('mark', gain.moment.span))
            self.assertEqual(v.preview.target.caption, gain.caption)
            self.assertEqual(v.preview.target.tick, gain.moment.tick)
            self.assertEqual((v.comparison, v.position, v.playing), (initial, 0, True))
            v.hover(gain.x)
            self.assertIs(v.preview.reader.comparison, initial)
            self.assertEqual(v.preview.target.caption, '')
            v.watch_highlights()
            v.show_moment(gain.moment)
            self.assertEqual(v.comparison, shown)
            self.assertEqual(v.position, gain.moment.tick)
            self.assertFalse(v.reel or v.playing or v.preview.target)
            v.activate('rate')
            v.watch_highlights()
            v.show_moment(gain.moment, play=True)
            self.assertEqual(v.comparison, shown)
            self.assertTrue(v.playing)
            self.assertFalse(v.selected or v.reel or v.preview.target)
            self.assertEqual(v.position, gain.moment.tick)
            v.advance(10)
            v.advance(10.25)
            self.assertEqual(v.elapsed, gain.moment.tick + 30)

    def test_only_realign_a_separated_clip_when_level_starts_can_reunite_the_pair(self):
        from contextlib import closing
        from pop2.ghost_viewer import RouteViewer

        a, b = Track(), Track()
        segment(a, 1, [pose(1)] * 100)
        segment(b, 1, [pose(1)] * 400)
        for track in (a, b):
            segment(track, 2, [pose(1)] * 180)
        pair = Comparison(a, b)
        with closing(RouteViewer(a, None, comparison=pair)) as v:
            v.watch_highlights()
            v.activate('next')
            self.assertEqual(v.comparison.sync, 'level')
            self.assertEqual(v.comparison.position(a.levels[2], v.position), v.position + 1500)
            self.assertEqual(v.position, v.reel.clip.start)
            self.assertIs(v.preview.reader.comparison, v.comparison)
            v.activate('full')
            self.assertIs(v.comparison, pair)
            self.assertIs(v.preview.reader.comparison, pair)

    def test_comparison_aligns_the_moment_and_marks_follow_the_correct_camera(self):
        v = self.viewer(compare=True)
        a = v.comparison
        v.watch_highlights()
        self.assertEqual(v.comparison.sync, 'mark')
        self.assertIs(v.comparison.highlight, v.reel.clip.moment.span)
        self.assertIs(v.preview.reader.comparison, v.comparison)
        v.activate('next')
        self.assertEqual((v.reel.clip.moment.kind, v.comparison.sync), ('gain', 'mark'))
        self.assertEqual(v.comparison.highlight.start, (1670, 1645))
        v.activate('next')
        self.assertIs(v.comparison, a)
        v.activate('previous')
        v.seek(100)
        self.assertIs(v.comparison, a)
        self.assertIsNone(v.reel)
        v.highlights.toggle(100)
        v.watch_highlights()
        v.activate('swap')
        self.assertIsNone(v.reel)
        self.assertTrue(v.comparison.swapped)
        self.assertEqual(v.highlights.bookmarks.points, ())
        v.activate('swap')
        self.assertEqual(v.highlights.bookmarks.points, (100,))
