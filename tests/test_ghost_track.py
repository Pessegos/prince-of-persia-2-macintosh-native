"""Passive replay indexing and file compatibility without any game assets."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

from pop2.campaign_timer import CampaignTimer, LevelStats, Victory
from pop2 import ghost_files as files
from pop2.ghost_pose import LOADED, RETRY, Pose
from pop2.ghost_scenery import Scenery, pack_room, unpack_room
from pop2.ghost_sound import MIXED, START
from pop2.ghost_stage import GROUP, LENGTH, MAX_STAGE, PACKET, Stage, TAGS
from pop2.ghost_track import Track
from pop2.hall_history import Finish


def pose(room, duration=5, **changes):
    base = Pose(duration, room, 1, 15, 102, 240, 104, -2, 0, 1, 0, 0, 0, 3, 3, 987)
    return base._replace(**changes)


def segment(track, n, poses, entry=1):
    part = track.start_level(n, entry, zlib.crc32(bytes([n, entry])))
    for frame in poses:
        part.append(frame)
        track.count += 1
    return part


def run_for(track):
    return CampaignTimer({n: LevelStats(p.ticks) for n, p in track.levels.items()})


class TestResources:
    frames = range(500)
    kid = {'FRAM': {25001: {'data': b'frames'}}}

    def level(self, number):
        return SimpleNamespace(with_ruins_entry=lambda entry: SimpleNamespace(data=bytes([number, entry])))


class StageTests(unittest.TestCase):
    player = (1, 15, 102, -2, 0, 0, 0, 0, 0, 15, 102, 3, 1, 0, -1, 0)
    key = bytes(32)

    def setUp(self):
        self.track = Track()
        self.part = segment(self.track, 1, [pose(3), pose(3), pose(3)])
        self.resources = TestResources()

    def test_seek_over_an_old_prefix_to_an_independent_picture_and_cue(self):
        groups = {'player': [self.player], 'roof': [(8, 1, 8, 0)],
                  'sound': [(START, 31, MIXED)]}
        self.part.stage.append(1, groups, MAX_STAGE)
        self.part.stage.append(2, {'player': [self.player]}, MAX_STAGE)
        replay = files.decode(files.encode(self.track, self.key, self.resources), self.key, self.resources)
        stage = replay.levels[1].stage
        self.assertEqual(replay.stage_bytes, len(self.part.stage.data))
        self.assertEqual(replay.cue_count, 1)
        self.assertEqual(stage.sounds, [(1, ((START, 31, MIXED),))])
        self.assertEqual(stage.at(2), {'player': [self.player]})
        self.assertIsNone(stage.at(0))
        self.assertEqual(stage.at(1), groups)
        self.assertIsNone(self.track.first_difference(replay))

    def test_read_a_real_version_three_section_without_a_stage_length(self):
        data = zlib.decompress(files.encode(self.track, self.key, self.resources))
        old = files.SOLO + data[len(files.MAGIC):-LENGTH.size]
        replay = files.decode(zlib.compress(old), self.key, self.resources)
        self.assertIsNone(self.track.first_difference(replay))
        part = replay.levels[1]
        self.assertIsNone(part.stage.at(0))
        self.assertFalse(part.stage.sounds)
        part.append(pose(4, flags=LOADED))
        replay.count += 1
        part.stage.append(3, {'player': [self.player]}, MAX_STAGE)
        extended = files.decode(files.encode(replay, self.key, self.resources), self.key, self.resources)
        self.assertIsNone(extended.levels[1].stage.at(2))
        self.assertEqual(extended.levels[1].stage.at(3)['player'], [self.player])

    def test_optional_displayed_health_is_bounded_and_independent_at_each_seek(self):
        stage = self.part.stage
        for i, meters in enumerate(((12, 12, 240), (1, 3, 5), (0, 0, 0))):
            stage.append(i, {'player': [self.player], 'meters': [meters]}, MAX_STAGE)
        replay = files.decode(files.encode(self.track, self.key, self.resources), self.key, self.resources)
        saved = replay.levels[1].stage
        self.assertEqual(saved.at(2)['meters'], [(0, 0, 0)])
        self.assertEqual(saved.at(0)['meters'], [(12, 12, 240)])
        self.assertEqual(saved.at(1)['meters'], [(1, 3, 5)])
        self.assertIsNone(self.track.first_difference(replay))
        data = bytearray()
        stage.write(data)
        for invalid in ((12, 11, 0), (1, 13, 0), (0, 0, 1), (3, 3, 241)):
            with self.subTest(invalid=invalid):
                with self.assertRaisesRegex(ValueError, 'health'):
                    Stage().append(0, {'player': [self.player], 'meters': [invalid]}, MAX_STAGE)
                data[-3:] = bytes(invalid)
                with self.assertRaisesRegex(ValueError, 'health'):
                    Stage().read(data, 0, 3, MAX_STAGE)
        with self.assertRaises(ValueError):
            Stage().append(0, {'player': [self.player], 'meters': [(1, 1, 0)] * 2}, MAX_STAGE)

    def test_watch_hint_describes_what_is_in_this_recording(self):
        from pop2.ghost_page import GhostPage
        from pop2.ghost_view import hint

        view = SimpleNamespace(page=SimpleNamespace(ghost=GhostPage(track=self.track), focus='watch'))
        self.assertIn('Prince only', hint(view)[0])
        self.track.stage_bytes = 40
        self.assertIn('no sound', hint(view)[0])
        self.assertIn('Gameplay', hint(view)[0])
        self.assertIn('skips a cutscene', hint(view)[1])
        self.assertIn('C toggles', hint(view)[1])
        self.track.cue_count = 1
        for rate in ('0.5x', '1x', '2x', '4x'):
            self.assertIn(rate, hint(view)[0])
        view.page.ghost.origin = 'result'
        self.assertNotIn('cutscene', hint(view)[1])
        self.assertNotIn('C toggles', hint(view)[1])
        self.assertIn('Space pauses', hint(view)[1])

    def test_visual_reset_and_repeat_are_indexed_from_the_actual_packets(self):
        track = Track()
        part = segment(track, 7, [pose(3)] * 8)
        # A jump in a file's clock can never request billions of updates.
        for i, (seed, tick, room) in enumerate(((101, 0, 3), (101, 1, 3), (101, 1, 3),
                                                (101, 0xffffffff, 3), (101, 2, 4), (202, 0, None),
                                                (202, 1, 4), (202, 2, 3))):
            groups = dict(player=[self.player], air=[(seed, tick)])
            if room is not None:
                groups['ruins_air'] = [(room, 2, False)]
            part.stage.append(i, groups, MAX_STAGE)
        encoded = files.encode(track, self.key, self.resources)
        restored = files.decode(encoded, self.key, self.resources).levels[7]
        for stage in (part.stage, restored.stage):
            self.assertEqual(list(stage.air_starts), [0, 5])
            self.assertEqual(stage.air_start(4), 0)
            self.assertEqual(stage.air_start(5), 5)
            self.assertEqual(stage.wind.entry(0, 4), 4)
            self.assertEqual(stage.wind.entry(5, 6), 6)
            self.assertEqual([v.updates for v in stage.wind.visits], [2, 1, 1, 1])
        self.assertEqual(restored.ticks, part.ticks)

    def test_physical_rows_extend_below_the_camera_and_stay_bounded_in_both_streams(self):
        for row in (-3, -2, 4, 5, 6, 8, 9):
            with self.subTest(row=row):
                track = Track()
                part = segment(track, 1, [pose(3, row=row)])
                player = (*self.player[:12], row, *self.player[13:])
                if row in (-3, 9):
                    with self.assertRaisesRegex(ValueError, 'Invalid replay position'):
                        part.stage.append(0, {'player': [player]}, MAX_STAGE)
                    raw = files.encode(track, self.key, self.resources)
                    with self.assertRaisesRegex(ValueError, 'Invalid replay pose'):
                        files.decode(raw, self.key, self.resources)
                    continue
                part.stage.append(0, {'player': [player]}, MAX_STAGE)
                raw = files.encode(track, self.key, self.resources)
                restored = files.decode(raw, self.key, self.resources).levels[1]
                self.assertEqual(restored.pose_at(0).row, row)
                self.assertEqual(restored.stage.at(0)['player'], [player])

    def test_invalid_visual_inputs_are_rejected_on_write_and_on_import(self):
        from pop2.ghost_stage import TABLE, pack

        for name, row in (('outdoors', (float('nan'), 0, 0)), ('outdoors', (float('inf'), 0, 0)),
                          ('flock', (0, 255, 0, 0, 0, False)), ('ruins_air', (35, 1, False)),
                          ('ruins_air', (3, 5, True)), ('chips', (1, 2, 1, 4, 1, float('nan'), 0, 8))):
            with self.subTest(name=name, row=row):
                with self.assertRaises(ValueError):
                    pack({'player': [self.player], name: [row]})
                tag = TAGS[name]
                packet = pack({'player': [self.player]}) + GROUP.pack(tag, 1) + TABLE[tag][1].pack(*row)
                data = PACKET.pack(0, len(packet)) + packet
                with self.assertRaises(ValueError):
                    Stage().read(LENGTH.pack(len(data)) + data, 0, 1, MAX_STAGE)

    def test_solo_ship_uses_the_room_entrance_even_after_a_seek(self):
        from pop2.ghost_viewer import RouteViewer
        from pop2.harbor import SHIP_ROOM

        track = Track()
        part = segment(track, 1, [pose(15, world_frame=100), pose(SHIP_ROOM, action=37, world_frame=101),
                                  pose(SHIP_ROOM, action=80, world_frame=131)])
        view = RouteViewer(track, self.resources)
        view.seek(10)
        ship = view.solo_harbor(part, part.pose_at(10))
        self.assertEqual((ship.ship_frame, ship.wave_frame), (36, 2))
        view.seek(5)
        self.assertEqual(view.solo_harbor(part, part.pose_at(5)).ship_frame, 6)

    def test_limits_and_malformed_packets_never_allocate_partial_frames(self):
        stage = self.part.stage
        self.assertFalse(stage.append(0, {'player': [self.player]}, 1))
        self.assertFalse(stage.samples or stage.data or stage.offsets)
        stage.append(0, {'player': [self.player], 'sound': [(START, 10, MIXED)]}, MAX_STAGE)
        data = bytearray()
        stage.write(data)
        start = LENGTH.size
        packet = data[start:]
        payload = packet[PACKET.size:]
        size = len(packet)

        def prefixed(body):
            return LENGTH.pack(len(body)) + body

        def packed(groups):
            return prefixed(PACKET.pack(0, len(groups)) + groups)

        for bad in (b'', data[:-1], prefixed(packet + packet), prefixed(packet[:3]),
                    prefixed(PACKET.pack(3, len(payload)) + payload),
                    packed(payload + payload), packed(payload[:-1]), packed(payload + bytes([255, 1])),
                    packed(GROUP.pack(TAGS['flame'], 1) + bytes(2)),
                    packed(payload[:-4] + bytes([255] * 4))):
            with self.subTest(length=len(bad)), self.assertRaises(ValueError):
                Stage().read(bad, 0, 3, MAX_STAGE)
        with self.assertRaises(ValueError):
            Stage().read(data, 0, 3, size - 1)
        with self.assertRaises(ValueError):
            Stage().read(data, 0, 3, MAX_STAGE, cues=0)
        with self.assertRaises(ValueError):
            Stage().append(0, {'player': [self.player], 'rock': [(1, 0, 1, 0, 1, 6, 1, -1)]}, MAX_STAGE)


class TrackTests(unittest.TestCase):
    def setUp(self):
        self.track = Track()
        self.a = segment(self.track, 6, [pose(5), pose(5, 6), pose(9), pose(5), pose(5, flags=RETRY)])
        self.b = segment(self.track, 7, [pose(3, seed=45, check=33)], entry=2)
        self.run = run_for(self.track)
        self.resources = TestResources()
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'hall.json'

    def test_intervals_are_half_open_in_both_simulation_rates(self):
        self.assertEqual(self.track.ticks, 31)
        self.assertEqual([self.a.pose_at(t) for t in (0, 4, 5, 10, 11)],
                         [pose(5), pose(5), pose(5, 6), pose(5, 6), pose(9)])
        self.assertEqual(self.b.start, 26)
        self.assertIsNone(self.a.pose_at(26))
        self.assertIsNone(self.a.visit_at(-1))
        self.assertIs(self.track.section_at(25), self.a)
        self.assertIs(self.track.section_at(26), self.b)
        self.assertIsNone(self.track.section_at(31))

    def test_missing_entrance_metadata_does_not_disable_visual_recording_or_play(self):
        from pop2.ghost_pose import Entrance

        track = Track()
        scene = SimpleNamespace(game=SimpleNamespace(level=SimpleNamespace(number=1)), combat=True)
        track.prepare(scene)
        part = segment(track, 1, [pose(1)])
        self.assertEqual(part.entrance, Entrance())
        self.assertTrue(track.matches(run_for(track)))
        track.record(scene, 5)
        self.assertTrue(track.stopped)
        self.assertFalse(track.matches(run_for(track)))

    def test_each_crossing_and_restart_is_a_distinct_visit(self):
        self.assertEqual(self.a.visits, [(5, 1, 0), (9, 1, 11), (5, 2, 16), (5, 3, 21)])
        self.assertEqual(self.a.time_for(self.a.visit_at(18)), 16)
        self.assertEqual(self.a.current(5), (5, 3, 21))
        self.assertEqual(self.a.current(9), (9, 2, 26))
        self.assertIsNone(self.a.time_for(self.a.current(5, True)))

    def test_round_trip_and_first_differing_observation(self):
        data = files.encode(self.track, bytes(32), self.resources)
        restored = files.decode(data, bytes(32), self.resources)
        self.assertIsNone(self.track.first_difference(restored))
        self.assertEqual(restored.levels[6].visits, self.a.visits)
        self.assertTrue(restored.matches(self.run))
        self.assertEqual(restored.levels[7].pose_at(0), pose(3, seed=45, check=33))
        for field in ('check', 'inputs', 'seed', 'x', 'world_frame'):
            other = Track()
            segment(other, 6, [pose(5), pose(5, 6), pose(9, **{field: 2})])
            self.assertEqual(self.track.first_difference(other), (6, 11))
        restored.levels[7].entry = 1
        self.assertEqual(self.track.first_difference(restored), (7, 0))

    def test_a_live_read_can_yield_or_stop_without_publishing_a_partial_track(self):
        track = Track()
        part = segment(track, 1, [pose(5)] * 512)
        key = (5, 1, '01', (0, 27), frozenset((1, 5)), ('slots', (1, 3)),
               frozenset(((2, 1),)), True, (0, 28), frozenset(((5, 24),)))
        for i in range(128):
            part.stage.append(i, {'player': [StageTests.player]}, MAX_STAGE)
            part.scenery.ticks.append(i * 5)
            part.scenery.values.append(pack_room(key))
        path = self.path.with_suffix('.p2r')
        self.assertTrue(files.write(path, track, bytes(32), self.resources))
        checkpoint = Mock()
        args = path, bytes(32), run_for(track), self.resources
        restored = files.read(*args, cooperate=checkpoint)
        self.assertIsNone(track.first_difference(restored))
        self.assertEqual(checkpoint.call_count, 3)
        checkpoint.side_effect = [None, None, InterruptedError]
        self.assertIsNone(files.read(*args, cooperate=checkpoint))
        self.assertIsNone(track.first_difference(files.read(*args)))

    def test_seek_directly_to_a_broken_floor_and_recover_its_original_clipping(self):
        key = (5, 1, '01', (0, 27), frozenset((1, 5)), ('slots', (1, 3)),
               frozenset(((2, 1),)), True, (0, 28), frozenset(((5, 24),)))
        broken = (5, 1, '21', *key[3:])
        scene = SimpleNamespace(room_id=5, game=SimpleNamespace(caverns=True),
                                level_renderer=unittest.mock.Mock())
        scene.level_renderer.room_key.side_effect = [key, key, broken]
        scenery = self.a.scenery
        self.assertGreater(scenery.observe(scene, 0), 0)
        self.assertEqual(scenery.observe(scene, 5), 0)
        self.assertGreater(scenery.observe(scene, 16), 0)
        restored = files.decode(files.encode(self.track, bytes(32), self.resources), bytes(32), self.resources)
        saved = restored.levels[6].scenery
        self.assertEqual(len(saved.ticks), 2)
        self.assertEqual(unpack_room(saved.at(17)), broken)
        self.assertEqual(unpack_room(saved.at(5)), key)
        self.assertIsNone(self.track.first_difference(restored))
        saved.values[1] = saved.values[0]
        self.assertEqual(self.track.first_difference(restored), (6, 16))
        self.assertIsNone(Scenery().at(0))
        with self.assertRaises(ValueError):
            unpack_room(pack_room(key)[:-2])
        with self.assertRaises(ValueError):
            unpack_room(pack_room((32, *key[1:])))

    def test_replay_transport_pause_step_seek_and_end(self):
        from pop2.ghost_viewer import RouteViewer

        view = RouteViewer(self.track, self.resources)
        view.advance(30)
        view.advance(30.125)
        self.assertEqual(view.tick, 7)
        view.activate('play')
        view.advance(32)
        self.assertFalse(view.playing)
        self.assertEqual(view.tick, 7)
        view.step(1)
        self.assertEqual(view.tick, 11)
        view.step(-1)
        self.assertEqual(view.tick, 5)
        view.jump(1)
        self.assertEqual(view.tick, 11)
        view.jump(1, levels=True)
        self.assertEqual(view.tick, 26)
        view.step(-1)
        self.assertEqual(view.tick, 21)
        view.activate('rate')
        view.activate('play')
        view.advance(35)
        view.advance(36)
        self.assertFalse(view.playing)
        self.assertEqual(view.position, view.total)
        self.assertEqual(view.tick, self.track.ticks - 1)
        view.activate('play')
        self.assertEqual(view.tick, 0)
        self.assertTrue(view.playing)

    def test_bar_preview_uses_the_click_time_and_caches_poses_not_pixels(self):
        from concurrent.futures import Future
        from pop2.ghost_viewer import RouteViewer

        view = RouteViewer(self.track, self.resources)
        self.addCleanup(view.close)
        preview = view.preview
        view.advance(10)
        view.advance(10.15)
        playing = view.position, view.playing, view.rate, view.last
        view.sound = Mock()
        with patch('pop2.ghost_preview.ThreadPoolExecutor') as pool, patch('pop2.ghost_preview.CACHE_SIZE', 2):
            submit = pool.return_value.submit
            submit.side_effect = lambda *args: Future()
            for x, tick, level, room in ((1, 0, 6, 5), (181.9, 11, 6, 9), (428, 26, 7, 3), (510.9, 31, 7, 3)):
                self.assertTrue(view.hover(x))
                self.assertEqual(preview.target[1:4], (tick, level, room))
                self.assertEqual(view.seek_tick(x), tick)
                self.assertFalse(view.hover(x))
                if preview.waiting:
                    preview.job.set_result(object())
                    preview.poll()
                self.assertEqual(preview.shown, preview.target)
                self.assertLessEqual(len(preview.cache), 2)
            # The entire second level is one stored picture, including the endpoint.
            self.assertEqual(submit.call_count, 3)
            self.assertEqual((view.position, view.playing, view.rate, view.last), playing)
            self.assertFalse(view.sound.mock_calls)
            view.activate('seek', x=510.9)
            view.sound.stop.assert_called_once_with()
            self.assertIsNone(preview.target)
            self.assertEqual((view.position, view.tick, view.playing), (31, 30, False))
            self.assertFalse(view.hover(1))

    def test_bar_sweep_bounds_work_and_ignores_late_results_after_leave(self):
        from concurrent.futures import Future
        from pop2.ghost_viewer import RouteViewer

        view = RouteViewer(self.track, self.resources)
        self.addCleanup(view.close)
        preview = view.preview
        with patch('pop2.ghost_preview.ThreadPoolExecutor') as pool:
            submit = pool.return_value.submit
            submit.side_effect = lambda *args: Future()
            view.hover(72)
            first = preview.target
            for x in range(73, 100):
                view.hover(x)
            self.assertEqual(submit.call_count, 1)
            preview.job.set_result(object())
            preview.poll()
            self.assertEqual(preview.shown, first)
            self.assertEqual(submit.call_count, 2)
            self.assertEqual(submit.call_args.args[-1], view.seek_tick(99))
            view.hover(None)
            preview.job.set_result(object())
            preview.poll()
            self.assertFalse(preview.shown or preview.waiting or preview.dirty)
            view.hover(240)
            view.hover(498)
            preview.job.set_result(object())
            preview.poll()
            self.assertIsNone(preview.shown)
            self.assertTrue(preview.waiting)
            preview.job.set_exception(OSError('room unavailable'))
            preview.poll()
            self.assertIsNone(preview.cache[preview.target.sample])
            self.assertFalse(preview.waiting or view.error)
            self.assertTrue(view.playing)
            view.close()
            pool.return_value.shutdown.assert_called_once_with(wait=False, cancel_futures=True)

    def test_previous_moves_between_visits_while_the_viewer_keeps_playing(self):
        from pop2.ghost_viewer import RouteViewer

        view = RouteViewer(self.track, self.resources)
        view.seek(24)
        for expected in (16, 11, 0, 0):
            view.activate('previous')
            self.assertEqual(view.tick, expected)
            view.advance(10)
            view.advance(10.04)
            self.assertTrue(view.playing)
        view.seek(view.total)
        view.jump(-1)
        self.assertEqual(view.tick, 26)
        view.jump(-1, levels=True)
        self.assertEqual(view.tick, 0)

    def test_missing_changed_and_incompatible_files_do_not_change_a_score(self):
        row = Finish('A', Victory(self.run, 15, 20))
        self.assertFalse(files.available(self.path))
        self.assertFalse(files.directory(self.path).exists())
        self.assertIsNone(files.read_finish(row, self.resources, self.path))
        self.assertTrue(files.save_finish(row, self.track, self.resources, self.path))
        self.assertEqual(files.available(self.path), {row.victory.id})
        path = files.directory(self.path) / (row.victory.id + '.p2r')
        data = path.read_bytes()
        self.assertIsNotNone(files.read_finish(row, self.resources, self.path))
        with patch.object(self.resources, 'level', side_effect=IndexError):
            self.assertIsNone(files.read_finish(row, self.resources, self.path))
        with patch.object(files, 'GAME_REVISION', 99):
            self.assertIsNone(files.read_finish(row, self.resources, self.path))
        self.b.layout += 1
        invalid = files.encode(self.track, files.owner(row.to_record()), self.resources)
        for bad in (b'', data[1:], data + b'!', data[:-1], zlib.compress(bytes(files.LIMIT + 1)), invalid):
            path.write_bytes(bad)
            self.assertIsNone(files.read_finish(row, self.resources, self.path))
        self.assertEqual(row.ticks, 31)
        path.write_bytes(data)
        row.campaign.levels[6].ticks += 1
        self.assertIsNone(files.read_finish(row, self.resources, self.path))
        self.assertFalse(files.save_finish(row, self.track, self.resources, self.path))
        self.assertEqual(path.read_bytes(), data)

    def test_slot_rename_is_safe_but_stale_or_unwritten_progress_cannot_attach(self):
        doc = {'campaign': self.run.to_record(), 'name': 'Start', 'resume': {'max_life': 3}}
        path = self.path.with_suffix('.pop2save')
        self.assertTrue(files.save_slot(path, doc, self.track, self.run, self.resources))
        doc.update(name='Renamed', preview='other')
        restored = files.restore_slot(path, doc, self.run, self.resources)
        self.assertEqual(restored.branch, LOADED)
        self.assertIsNone(self.track.first_difference(restored))
        doc['resume']['max_life'] = 4
        with patch.object(Path, 'replace', side_effect=OSError):
            self.assertFalse(files.save_slot(path, doc, self.track, self.run, self.resources))
        self.assertEqual(list(files.directory(path).iterdir()), [files.slot_path(path)])
        self.assertFalse(files.restore_slot(path, doc, self.run, self.resources).count)
        files.forget_slot(path)
        self.assertFalse(files.slot_path(path).exists())

    def test_invalid_room_input_pose_and_duration_are_rejected(self):
        for frame in (pose(32), pose(0, inputs=65), pose(0, action=999), pose(0, 0)):
            test = Track()
            segment(test, 1, [frame])
            with self.assertRaises(ValueError):
                files.decode(files.encode(test, bytes(32), self.resources), bytes(32), self.resources)
        with self.assertRaises(ValueError):
            self.track.start_level(6, 1, 0)
        with self.assertRaises(ValueError):
            self.track.start_level(8, 2, 0)
