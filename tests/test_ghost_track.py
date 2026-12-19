"""Passive replay indexing and file compatibility without any game assets."""

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zlib

from pop2.campaign_timer import CampaignTimer, LevelStats, Victory
from pop2 import ghost_files as files
from pop2.ghost_pose import LOADED, RETRY, Pose
from pop2.ghost_scenery import Scenery, pack_room, unpack_room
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
