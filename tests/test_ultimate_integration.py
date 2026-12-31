"""Race, inspect and refresh real replay files over a hidden game window."""

from dataclasses import replace
import random
from threading import Event
from time import monotonic
import unittest
from unittest.mock import patch
from zlib import crc32

from pop2 import ghost_files, replay_files
from pop2.ghost_race import Ghost
from pop2.ghost_track import Track
from pop2.hall_history import Finish, read_history
from pop2.hall_of_fame import record_finish
from pop2.preferences import load_preferences
from pop2.speedrun import COMMUNITY, PERSONAL, Speedrun
from tests.test_ghost_track import pose, run_for
from tests.test_hall_history import finish
from tests.test_hall_integration import HallWindow


class UltimateWindowTests(HallWindow, unittest.TestCase):
    def result(self, name, lengths, *, entry=1, x=267, loads=0, guest=False):
        track = Track()
        resources = self.scene.resources
        for n in range(1, 15):
            route = entry if n == 7 else 1
            level = resources.level(n).with_ruins_entry(route)
            part = track.start_level(n, route, crc32(level.data))
            for _ in range(lengths.get(n, 40)):
                part.append(pose(0 if n == 1 else level.start_room, action=42, x=x, bottom=181, target_x=x))
                track.count += 1
        run = replace(run_for(track), loads=loads)
        win = Finish(name, replace(finish().victory, campaign=run))
        path = self.path.with_name('outside.json') if guest else self.path
        self.assertTrue(ghost_files.save_finish(win, track, resources, path))
        if guest:
            share = self.path.with_name('visitor.p2r')
            replay_files.export_replay(win, share, resources, path)
            return share
        record_finish(win, path)
        return win

    def wait(self, done):
        deadline = monotonic() + 8
        while not done() and monotonic() < deadline:
            self.scene.root.update()
        self.assertTrue(done())

    def preview(self):
        panel = self.scene.game_menu.hall_page.speed.ultimate
        self.wait(lambda: panel.pending is None)
        self.assertFalse(panel.error)
        return panel

    def test_inspect_and_watch_a_chart_win_while_racing_ultimate(self):
        scene = self.scene
        earlier = self.result('First', {1: 30})
        self.result('Second', {2: 25}, x=151)
        self.result('Resumed', {3: 20}, loads=1)
        scene.open_hall_of_fame()
        hall = scene.game_menu.hall_page
        self.click('speedrun')
        self.click('ultimate')
        plan = self.preview().plan
        self.click('race')
        self.pad('b')
        self.assertIs(scene.ghost.reference, plan)
        before = self.history.read_bytes(), self.path.read_bytes(), load_preferences(), scene.game.campaign.to_record()
        self.key('t')
        self.wait(lambda: hall.stats.pending is None)
        self.click('wins')
        self.click('recorded')
        self.click('no_loads')
        self.click('progress')
        self.click('metric')
        self.pad('dpleft', 'a')
        self.assertEqual(hall.detail, earlier)
        self.assertIn('Return to this win on the graph.', self.labels())
        self.click('replay')
        self.assertEqual(hall.speed.view, 'watch')
        self.assertTrue(hall.speed.ghost.viewer.playing)
        self.pad('b')
        self.assertEqual((hall.detail, hall.focus), (earlier, 'replay'))
        self.click('levels')
        self.click('compare')
        self.pad('a')
        self.click('both')
        self.assertEqual(hall.speed.view, 'watch')
        self.assertIsNotNone(hall.speed.ghost.viewer.comparison)
        self.pad('b', 'b', 'b', 'b', 'b')
        self.assertTrue(hall.stats.panel.deaths and hall.stats.uninterrupted)
        self.assertEqual(hall.stats.panel.index, 0)
        self.assertTrue({'2 completed runs', 'Run 1'} <= self.labels())
        self.assertIs(scene.ghost.reference, plan)
        self.assertFalse(scene.speedrun.uninterrupted)
        self.assertEqual(before, (self.history.read_bytes(), self.path.read_bytes(), load_preferences(),
                                  scene.game.campaign.to_record()))

    def test_watch_the_correct_source_and_race_without_changing_live_state_or_the_clean_picture(self):
        scene = self.scene
        a = self.result('First', {1: 30, 7: 35})
        b = self.result('Second', {2: 25, 6: 20, 7: 27}, entry=2, x=150)
        scene.jump_to_room(0, row=1, x=440, facing=0)
        scene.advance_animation()
        scene.render()
        before = scene.game.campaign.to_record(), scene.combat.world_frame, scene.room_id, scene.player_x
        states = random.getstate(), scene.combat.rng.getstate()
        clean = scene.screenshot_viewport.tobytes()
        files = self.history.read_bytes(), self.path.read_bytes(), load_preferences()
        self.key('h', 0x20000)
        self.click('speedrun')
        self.pad('dpup', 'dpup', 'a')
        panel = self.preview()
        speed = scene.game_menu.hall_page.speed
        self.assertEqual(panel.plan.segments[1].recording, a)
        self.assertEqual(panel.plan.segments[6].recording, b)
        self.pad('rightshoulder')
        self.assertEqual(speed.focus, 8)
        self.pad('leftshoulder')
        self.click(6)
        self.assertIn('Level 6 right exit   /   Level 7 upper entry', self.labels())
        self.click('watch')
        self.preview()
        self.assertEqual(speed.view, 'watch')
        viewer = speed.ghost.viewer
        self.assertTrue(viewer.playing)
        self.assertEqual(viewer.track.levels[7].entry, 2)
        self.assertEqual(viewer.track.section_at(viewer.position).number, 6)
        self.assertEqual(viewer.track.levels[6].pose_at(0).x, 150)
        self.pad('b')
        self.assertEqual((speed.view, speed.focus, panel.detail), ('ultimate', 'watch', 6))
        self.pad('b')
        self.assertEqual(speed.focus, 6)
        self.assertEqual(files, (self.history.read_bytes(), self.path.read_bytes(), load_preferences()))
        self.click('race')
        self.assertIs(scene.ghost.reference, panel.plan)
        self.assertTrue(scene.speedrun.enabled)
        self.assertEqual(load_preferences().speedrun_target, PERSONAL)
        self.click('ghost')
        self.assertIn('Personal Ultimate', self.labels())
        self.assertNotIn('watch', speed.controls)
        self.click('style')
        self.assertEqual(scene.ghost.style, 'ice')
        self.assertIs(scene.ghost.reference, panel.plan)
        self.pad('b', 'b', 'b')
        self.assertIsNone(scene.game_menu)
        self.assertTrue(scene.ghost.available(scene))
        scene.render()
        race = scene.native_viewport.tobytes()
        self.assertEqual(clean, scene.screenshot_viewport.tobytes())
        scene.ghost.set_mode('off')
        scene.render()
        self.assertNotEqual(race, scene.native_viewport.tobytes())
        self.assertEqual(before, (scene.game.campaign.to_record(), scene.combat.world_frame,
                                  scene.room_id, scene.player_x))
        self.assertEqual(states, (random.getstate(), scene.combat.rng.getstate()))
        self.assertEqual(read_history(self.history), [a, b])

    def test_new_and_removed_imports_refresh_the_chosen_community_without_changing_personal_records(self):
        local = self.result('Local', {2: 30})
        guest_path = self.result('Guest', {1: 20}, loads=1, guest=True)
        scene = self.scene
        self.key('h', 0x20000)
        hall = scene.game_menu.hall_page
        self.click('speedrun')
        self.key('u')
        self.preview()
        self.click(COMMUNITY)
        self.preview()
        self.click('race')
        self.assertEqual(scene.speedrun.target.ticks, local.ticks)
        self.click('back')
        self.click('replays')
        with patch('tkinter.filedialog.askopenfilename', return_value=str(guest_path)):
            self.click('import')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(scene.speedrun.choice, COMMUNITY)
        self.assertTrue(scene.ghost.reference.segments[1].recording.shared)
        self.assertEqual(scene.speedrun.target.ticks, local.ticks - 100)
        self.pad('b', 'b')
        self.click('speedrun')
        self.click('no_loads')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(scene.speedrun.target.ticks, local.ticks)
        self.assertEqual(scene.ghost.reference.segments[1].recording, local)
        self.click('no_loads')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertTrue(scene.ghost.reference.segments[1].recording.shared)
        self.click('back')
        self.click('replays')
        self.click('imported')
        self.click(0)
        self.click('remove')
        self.click('confirm')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(scene.speedrun.target.ticks, local.ticks)
        self.assertEqual(scene.ghost.reference.segments[1].recording, local)
        self.assertEqual(load_preferences().speedrun_target, COMMUNITY)
        self.assertFalse(replay_files.imported(self.path))
        self.assertEqual(hall.best, [local])
        self.assertEqual(read_history(self.history), [local])
        self.assertTrue(guest_path.exists())

    def test_personal_race_restores_the_selected_player_and_respects_no_loads(self):
        scene = self.scene
        self.result('Pess', {1: 15, 2: 16}, x=210)
        first = self.result('Mariana', {2: 30}, x=173)
        saved = self.result('Mariana', {1: 20}, x=140, loads=1)
        before = load_preferences()
        scene.open_hall_of_fame()
        self.click('speedrun')
        self.click('ultimate')
        self.preview()
        self.click('player')
        self.assertIn('Filter by player', self.labels())
        self.pad('dpdown', 'a')
        plan = self.preview().plan
        self.assertEqual((plan.player, plan.segments[1].recording), ('Mariana', saved))
        self.assertEqual(plan.segments[2].recording, first)
        self.assertEqual(before, load_preferences())
        self.click('race')
        self.assertIs(scene.ghost.reference, plan)
        self.assertEqual(scene.ghost.reference.levels[1].pose_at(0).x, 140)
        self.click('ultimate')
        self.assertEqual(self.preview().player, 'Mariana')
        self.click('player')
        self.click(2)
        self.assertEqual(self.preview().plan.player, 'Pess')
        self.click('back')
        self.assertIs(scene.ghost.reference, plan)
        self.assertIsNone(scene.game_menu.hall_page.speed.ultimate)
        self.pad('b', 'b')
        prefs = load_preferences()
        self.assertEqual(prefs.speedrun_ultimate_player, 'Mariana')
        scene.speedrun = clock = Speedrun.from_preferences(prefs)
        scene.ghost = Ghost.from_preferences(prefs, clock, scene.resources)
        scene.follow_pending_ghost()
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(scene.ghost.reference.segments[1].recording, saved)
        self.assertEqual(clock.target, plan.target)
        scene.open_hall_of_fame()
        self.click('speedrun')
        self.click('no_loads')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(clock.target.ticks, first.ticks)
        self.assertEqual(scene.ghost.reference.levels[1].pose_at(0).x, 173)
        self.assertEqual(load_preferences().speedrun_ultimate_player, 'Mariana')

    def test_slow_preview_does_not_replace_the_next_menu_or_a_restored_race(self):
        own = self.result('Local', {2: 30})
        scene = self.scene
        self.key('h', 0x20000)
        self.click('speedrun')
        self.click('ultimate')
        self.preview()
        self.click('race')
        self.pad('b', 'b')
        prefs = load_preferences()
        scene.speedrun = clock = Speedrun.from_preferences(prefs)
        scene.ghost = Ghost.from_preferences(prefs, clock, scene.resources)
        scene.follow_pending_ghost()
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(scene.ghost.source, PERSONAL)
        self.assertEqual(clock.target.ticks, own.ticks)
        release, reading = Event(), Event()
        self.addCleanup(release.set)
        original = ghost_files.read_finish

        def slow(*args, **kwargs):
            reading.set()
            release.wait(5)
            return original(*args, **kwargs)

        with patch.object(ghost_files, 'read_finish', side_effect=slow):
            self.key('h', 0x20000)
            self.click('speedrun')
            self.key('u')
            panel = scene.game_menu.hall_page.speed.ultimate
            request = panel.pending
            self.assertTrue(reading.wait(5))
            self.assertIn('Checking replays...', self.labels())
            self.key('Escape')
            self.click('bests')
            release.set()
            self.wait(request.done)
            with patch.object(scene, 'redraw_menu') as draw:
                scene.poll_ultimate(panel, request)
                draw.assert_not_called()
        self.assertTrue(request.cancelled.is_set())
        self.assertEqual(scene.game_menu.hall_page.speed.view, 'bests')
        self.assertIs(scene.ghost.reference, clock.ultimate)
        self.assertEqual(load_preferences(), prefs)

    def test_open_speedrun_with_a_hidden_saved_ultimate_then_ghost_during_verification(self):
        own = self.result('Own', {2: 30})
        scene = self.scene
        prefs = replace(load_preferences(), speedrun_target=PERSONAL, speedrun_timer=False, ghost_mode='off')
        scene.speedrun = clock = Speedrun.from_preferences(prefs)
        scene.ghost = Ghost.from_preferences(prefs, clock, scene.resources)
        self.assertIsNone(scene.ghost.loading)
        self.assertIsNone(clock.target)
        scene.open_hall_of_fame()
        speed = scene.game_menu.hall_page.speed
        release = Event()
        self.addCleanup(release.set)
        original = ghost_files.read_finish

        def delayed(*args, **kwargs):
            release.wait(5)
            return original(*args, **kwargs)

        with patch.object(ghost_files, 'read_finish', side_effect=delayed):
            self.click('speedrun')
            self.assertIn('Checking replays...', self.labels())
            self.click('ghost')
            self.assertEqual(speed.controls, ['back'])
            self.assertIn('Checking replays...', self.labels())
            release.set()
            self.wait(lambda: scene.ghost.loading is None)
        self.assertIn('Personal Ultimate', self.labels())
        self.assertIsNone(speed.ghost.selected)
        self.assertEqual(clock.target.ticks, own.ticks)
        self.assertIsNone(scene.ghost.reference)
        self.assertFalse(clock.enabled)
        self.assertEqual(scene.ghost.mode, 'off')
        self.pad('b')
        self.assertEqual(speed.view, 'home')
        self.click('no_loads')
        self.wait(lambda: scene.ghost.loading is None)
        self.assertEqual(clock.target.ticks, own.ticks)
        self.assertTrue(clock.ultimate.uninterrupted)
        self.assertIsNone(scene.ghost.reference)
        self.assertFalse(clock.enabled)
        self.click('ghost')
        self.click('practice_mode')
        self.click('practice_mode')
        self.click('train')
        self.click(7)
        self.assertIn('Ghost   /   Personal Ultimate', self.labels())
        self.click('entry')
        speed.focus = 'start'
        self.assertIn('Ghost needs the other entry.', self.labels())
        self.assertEqual(scene.ghost.mode, 'off')
        self.assertFalse(clock.enabled)
