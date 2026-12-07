import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch
import wave

import numpy as np

from pop2.audio import AudioEngine
from pop2.audio_formats import digitized_sound, mohawk_resources
from pop2.mac_resources import get_data_fork
from pop2.paths import ASSET_DIR
from tests.slow import slow_test
from tests.test_audio import TimedPlayback
import tests.test_terrain as terrain_tests


@unittest.skipUnless((ASSET_DIR / "audio" / "manifest.json").is_file(),
                     "Original audio has not been imported")
class ImportedAudioTests(unittest.TestCase):
    def test_level_four_exit_and_original_bone_sequence_share_no_effect_channel(self):
        from pop2.game_session import GameResources, GameSession
        from pop2.sequence_runtime import SequenceRuntime, SequenceState

        resources = GameResources.load()
        game = GameSession.load(resources, 4)
        door = game.level_map.tile(21, 4, 2)
        self.assertEqual((door.kind, door.foreground & 255), (17, 0))
        plates = game.caverns.plates
        plates.add((21, 24), 1)
        bones = SequenceRuntime(resources.sequences, SequenceState(
            112, actor_type=4, level_kind=3))
        bone_cues = []
        with patch.dict(os.environ, {'SDL_AUDIODRIVER': 'dummy'}):
            audio = AudioEngine()
            try:
                time.sleep(.02)
                with patch.object(audio.playback, 'play', wraps=audio.playback.play) as played, \
                        patch.object(audio.playback, 'play_effect',
                                     wraps=audio.playback.play_effect) as effects:
                    for step in range(79):
                        for cue in plates.advance(game.level_map):
                            audio.add_sound(cue)
                        bones.next_frame()
                        bone_cues.extend(bones.state.sound_events)
                        audio.drain(bones.state)
                        audio.flush()
                        if step < 78:
                            self.assertIs(audio.playback.channels['mechanism'].get_sound(),
                                          audio.playback.sounds[17])
                            self.assertTrue(audio.playback.busy('mechanism'))
                    self.assertEqual(played.call_args_list.count(call('mechanism', 17)), 1)
                    self.assertEqual(played.call_args_list.count(call('mechanism', 18)), 1)
                    self.assertTrue(any(item.args[0] in (60, 61) for item in effects.call_args_list))
                self.assertTrue({60, 61}.intersection(bone_cues))
                self.assertEqual(game.level_map.tile(21, 4, 2).foreground & 255, 79)
            finally:
                audio.close()

    def test_level_three_environment_combat_and_death_cues_are_prepared(self):
        audio = AudioEngine(playback=object())
        self.assertEqual(audio.manifest['ambient'][3],
                         {'starts': [73, 89, 105], 'counts': [15, 15, 3], 'combat_group': 2})
        required = (*range(73, 109), 24, 62, 63, 71, 279, 285, 297,
                    7, 8, 9, 10, 11, 12, 13, 14, 17, 18, 20, 23, 26, 27, 28, 29,
                    59, 60, 61, 65, 66, 67, 68, 69, 70, 281, 282, 284, 294, 295, 296, 300)
        self.assertTrue(all(audio.available(cue) for cue in required))

    def test_temple_room_groups_and_combat_can_play_their_last_native_pool_song(self):
        from pop2.game_session import GameResources
        from tools.extract_audio import TEMPLE_SONGS

        audio = AudioEngine(playback=Mock())
        audio.playback.busy.return_value = False
        audio.playback.playing_effects.return_value = ()
        self.assertTrue(all(audio.available(cue) for cue in TEMPLE_SONGS))
        self.assertTrue(all((ASSET_DIR / 'audio' / audio.cues[cue]['file']).is_file()
                            for cue in TEMPLE_SONGS))
        self.assertEqual(audio.manifest['ambient'][2],
                         {'starts': [200, 216, 232], 'counts': [15, 15, 3], 'combat_group': 2})
        audio.rng = SimpleNamespace(randrange=lambda stop: stop - 1)
        resources = GameResources.load()
        for level in range(10, 14):
            audio.configure_level(resources.level(level).data)
            for group, expected in ((0, 215), (1, 231), (2, 235)):
                with self.subTest(level=level, group=group):
                    cell = audio.level_music['groups'].index(0 if group == 2 else group)
                    room, cell = divmod(cell, 30)
                    row, column = divmod(cell, 10)
                    audio.reset()
                    audio.ambient(room, row, column, fighting=group == 2)
                    audio.flush()
                    self.assertEqual(audio.current_music, expected)
                    audio.playback.play.assert_called_with('music', expected)

    def test_level_ten_arrival_requests_temple_music_through_the_real_environment(self):
        terrain_tests.RooftopSceneTests.setUp(self)
        scene = self.scene
        scene.audio = AudioEngine(playback=Mock())
        scene.audio.playback.busy.return_value = False
        scene.audio.playback.playing_effects.return_value = ()
        scene.enter_next_level(10)
        scene.advance_audio()
        self.assertIn(scene.audio.current_music, range(200, 232))
        self.assertTrue(scene.audio.current_music_ambient)
        scene.audio.playback.play.assert_called_with('music', scene.audio.current_music)

    @slow_test("a full import from the original disk image (about 80 s)")
    def test_fresh_import_and_launcher_work_without_sibling_research_folders(self):
        project = Path(__file__).resolve().parents[1]
        image = project.parent / "pop2.hfs"
        if not image.is_file():
            self.skipTest("Original disk image is unavailable")
        with tempfile.TemporaryDirectory() as directory:
            fresh = Path(directory)
            for name in ("pop2", "tools", "vendor"):
                shutil.copytree(project / name, fresh / name,
                                ignore=shutil.ignore_patterns("__pycache__"))
            shutil.copy2(project / "run_game.py", fresh / "run_game.py")
            env = os.environ.copy()
            env.pop("PYTHONPATH", None)
            env["SDL_AUDIODRIVER"] = "dummy"
            setup_script = """
from pathlib import Path
import sys
from time import monotonic
import tkinter as tk
from unittest.mock import patch
from pop2.setup_game import GameSetup

for cancel in (True, False):
    root = tk.Tk()
    root.withdraw()
    with patch('pop2.setup_game.tk.Tk', return_value=root):
        setup = GameSetup(Path.cwd())
    messages = []
    beats = []
    started = monotonic()
    cancelling = False

    def progress(*_args):
        global cancelling
        text = setup.status.get()
        messages.append(text)
        if cancel and text.startswith('Cavern scenery:') and not cancelling:
            cancelling = True
            root.after_idle(setup.close)

    def heartbeat():
        beats.append(monotonic())
        root.after(50, heartbeat)

    setup.status.trace_add('write', progress)
    root.after(0, heartbeat)
    root.after(0, setup.choose)
    with patch('pop2.setup_game.filedialog.askopenfilename', return_value=sys.argv[1]):
        completed = setup.run()
    assert completed == (not cancel), messages[-12:]
    assert setup.task.process is None
    assert not list(Path('assets').glob('.setup-*'))
    assert not list(Path('assets').glob('.import-*'))
    gap = max(b - a for a, b in zip(beats, beats[1:]))
    assert gap < 2, gap
    if cancel:
        assert cancelling
        assert not list(Path('assets').iterdir())
    else:
        assert 'Cavern scenery: level 3' in messages
        assert 'Cavern scenery: level 7' in messages
        assert any(text.startswith('Cavern floor slots:') for text in messages)
    print(f'GUI import: cancel={cancel}, elapsed={monotonic()-started:.1f}s, '
          f'maximum UI heartbeat gap={gap:.3f}s', flush=True)
    # The patch's mock (a reference cycle) keeps this root. Free it here: a
    # collection run by the next import's thread would delete the Tcl
    # interpreter from the wrong thread and end the process (Tcl_AsyncDelete).
    import gc
    gc.collect()
"""
            for index, arguments in enumerate((
                ["-c", setup_script, str(image)],
                ["run_game.py", "--check"],
                ["-c", "from unittest.mock import patch; import tkinter as tk; "
                 "from pop2.audio import AudioEngine; from pop2.scene_prototype import ScenePrototype; "
                 "root=tk.Tk(); root.withdraw(); audio=AudioEngine(); "
                 "context=patch('pop2.window_controls.tk.Tk', return_value=root); context.start(); "
                 "scene=ScenePrototype(peaceful=True, audio=audio); "
                 "assert audio.effect_busy and audio.music_busy; "
                 "root.after(300, root.quit); root.mainloop(); "
                 "assert scene.native_viewport.getbbox() is not None; "
                 "audio.close(); root.destroy(); context.stop()"],
                ["-c", "from unittest.mock import patch; import tkinter as tk; "
                 "from pop2.audio import AudioEngine; from pop2.scene_prototype import ScenePrototype; "
                 "root=tk.Tk(); root.withdraw(); audio=AudioEngine(); "
                 "context=patch('pop2.window_controls.tk.Tk', return_value=root); context.start(); "
                 "scene=ScenePrototype(peaceful=True, audio=audio, with_intro=True); "
                 "assert scene.intro is not None and audio.music_busy; "
                 "root.after(300, root.quit); root.mainloop(); "
                 "assert scene.intro.time > 0 and scene.native_viewport.getbbox() is not None; "
                 "scene.set_paused(True); before=scene.intro.time; scene.advance_animation(); "
                 "assert scene.intro.time == before and audio.paused; scene.set_paused(False); "
                 "scene.finish_intro(); assert scene.opening.active and audio.effect_busy; "
                 "audio.close(); root.destroy(); context.stop()"],
            )):
                # Native scenery export can exceed two minutes on slower hosts.
                timeout = 900 if index == 0 else 120
                result = subprocess.run([sys.executable, *arguments], cwd=fresh, env=env,
                                        capture_output=True, text=True, timeout=timeout)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                if index == 0:
                    print(result.stdout, end='')
            self.assertTrue((fresh / "assets" / "audio" / "cue-43.wav").is_file())
            self.assertFalse((fresh / "assets" / "Prince of Persia 2").exists())
            for name in ('caverns_entry.json', 'caverns_level4.json', 'attract.json', 'intro.json',
                         'ending.json', 'enemy_profiles.json'):
                with self.subTest(export=name):
                    expected = json.loads((project / 'assets' / name).read_text())
                    actual = json.loads((fresh / 'assets' / name).read_text())
                    self.assertEqual(actual, expected)

    def test_all_prepared_cues_are_nonempty_pcm_with_headroom(self):
        audio = AudioEngine(playback=object())
        for cue, item in audio.cues.items():
            if not item.get("file"):
                continue
            with self.subTest(cue=cue), wave.open(str(ASSET_DIR / "audio" / item["file"])) as reader:
                self.assertEqual(reader.getsampwidth(), 2)
                self.assertGreater(reader.getframerate(), 0)
                samples = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
                self.assertGreater(len(samples), 0)
                self.assertGreater(np.abs(samples.astype(np.int32)).max(), 0)
                self.assertLess(np.abs(samples.astype(np.int32)).max(), 32767)
                if item["kind"] == "midi":
                    duration = len(samples) / reader.getnchannels() / reader.getframerate()
                    self.assertAlmostEqual(duration, item["playback_duration"])
                    self.assertLessEqual(abs(duration - item["duration"]), 0.5)

    def test_rooftop_pool_and_native_death_mapping_are_imported(self):
        audio = AudioEngine(playback=object())
        self.assertEqual(audio.manifest["ambient"][5],
                         {"starts": [40], "counts": [3], "combat_group": -1})
        self.assertEqual([audio.cues[cue]["name"].strip() for cue in range(40, 44)],
                         ["RoofA.mmf", "RoofB.mmf", "RoofC.mmf", "RoofD.mmf"])
        self.assertEqual(audio.manifest["death_cues"][14:16], [38, 39])

    def test_digital_samples_are_the_original_waveform_not_filtered(self):
        image_path = Path(__file__).resolve().parents[2] / "pop2.hfs"
        if not image_path.is_file():
            self.skipTest("Original disk image is unavailable")
        image = image_path.read_bytes()
        archives = {name: mohawk_resources(get_data_fork(image, name))["snd "]
                    for name in ("DigiSnd.dat", "NISDIGI.dat")}
        audio = AudioEngine(playback=object())
        for cue, item in audio.cues.items():
            if item["kind"] != "pcm" or not item.get("file"):
                continue
            with self.subTest(cue=cue):
                archive = archives[item.get("source_archive", "DigiSnd.dat")]
                source = digitized_sound(archive[item.get("resource_id", 9752 + cue)])
                with wave.open(str(ASSET_DIR / "audio" / item["file"])) as reader:
                    actual = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
                    expected = (np.frombuffer(source.pcm, dtype=np.uint8).astype(np.int16) - 128) * 64
                    np.testing.assert_array_equal(actual, expected)
                    self.assertEqual((reader.getframerate(), reader.getnchannels()),
                                     (source.rate, source.channels))


@unittest.skipUnless((ASSET_DIR / "audio" / "manifest.json").is_file(),
                     "Original audio has not been imported")
class SceneAudioTests(unittest.TestCase):
    def setUp(self):
        terrain_tests.RooftopSceneTests.setUp(self)
        self.scene.audio = AudioEngine(playback=object())
        self.backend = TimedPlayback(self.scene.audio.cues)
        self.scene.audio.playback = Mock(wraps=self.backend)
        self.scene.peaceful = True

    def tick(self, count=1):
        for _ in range(count):
            interval = self.scene.current_animation_interval_ms() / 1000
            self.now += interval
            self.backend.advance(interval)
            with patch("pop2.scene_prototype.time.perf_counter", return_value=self.now):
                self.scene.advance_animation()

    def effects(self):
        return [item.args[0] if item[0] == 'play_effect' else item.args[1]
                for item in self.scene.audio.playback.mock_calls
                if item[0] == 'play_effect' or
                item[0] == 'play' and item.args[0] in ('effect', 'mechanism', 'closing')]

    def test_skeleton_meter_stays_above_while_music_returns_across_the_gap(self):
        from pop2.combat import select_sequence

        scene = self.scene
        scene.load_level(3)
        scene.render = Mock()
        scene.jump_to_room(14, row=2, x=300, facing=1)
        actor = scene.combat.guards[0]
        actor.skeleton.phase = 'active'
        actor.life = actor.max_life
        actor.sword_drawn = actor.targetable = True
        select_sequence(actor, 227)
        actor.runtime.next_frame()
        actor.state.target_x = actor.state.current_x = 473
        actor.state.facing = 1
        scene.peaceful = False
        scene.jump_to_room(16, row=2, x=350, facing=1, reset_guards=False)
        self.tick()
        self.assertEqual(actor.alert_mode, 1)
        self.assertEqual(scene.audio.current_music_group, 2)

        scene.jump_to_room(16, row=1, x=145, facing=1, reset_guards=False)
        self.tick()
        self.assertEqual(actor.alert_mode, 0)
        self.assertIn(scene.audio.current_music_group, (0, 1))
        self.assertIs(scene.combat.health_opponent(), actor)

        scene.jump_to_room(16, row=2, x=350, facing=1, reset_guards=False)
        scene.start_sequence(4)
        self.tick()
        self.assertEqual(scene.sequence_state.animation_state, 1)
        self.assertEqual(actor.alert_mode, 1)
        self.assertEqual(scene.audio.current_music_group, 2)
        self.assertIs(scene.combat.health_opponent(), actor)

    def test_gap_combat_music_can_interrupt_exploration_but_not_a_foreground_song(self):
        scene = self.scene
        scene.load_level(3)
        scene.jump_to_room(10, row=2, x=300, facing=1)
        scene.peaceful = False
        actor = scene.combat.guards[0]
        actor.life = actor.max_life
        actor.alert_mode = 1
        scene.audio.add_song(24)
        scene.audio.flush()
        scene.advance_audio()
        self.assertEqual(scene.audio.current_music, 24)
        self.assertFalse(scene.audio.current_music_ambient)
        self.backend.advance(scene.audio.cues[24]['duration'] + 1)
        scene.advance_audio()
        self.assertEqual(scene.audio.current_music_group, 2)
        scene.peaceful = True
        scene.advance_audio()
        self.assertIn(scene.audio.current_music_group, (0, 1))
        scene.peaceful = False
        scene.advance_audio()
        self.assertEqual(scene.audio.current_music_group, 2)

    def test_room_23_gate_closing_on_hanging_fingers_plays_ouch_without_damage(self):
        scene = self.scene
        scene.load_level(3)
        scene.render = Mock()
        for phase, position in ((1, 4), (4, 40)):
            with self.subTest(phase=phase):
                scene.jump_to_room(22, row=0, x=410, facing=0)
                plates = scene.game.caverns.plates
                plates.foreground[22, 1] = 0x200 | 184
                scene.horizontal_key(None, -1, True)
                self.tick(6)
                scene.up_key(None)
                scene.shift_held = True
                for _ in range(25):
                    self.tick()
                    if scene.native_ledge:
                        break
                self.assertTrue(scene.native_ledge)
                scene.set_key_state('up', False)
                scene.horizontal_key(None, -1, False)
                self.tick(14)
                self.assertEqual(scene.action, 91)
                scene.audio.reset()
                scene.audio.playback.reset_mock()
                life = scene.combat.player.life
                plates.foreground[22, 1] = 0x200 | position
                plates.active[22, 1] = phase
                self.tick()
                # Independent mechanism audio retains the stop/slam beside ouch.
                expected = [29, 18 if phase == 1 else 20]
                self.assertEqual(self.effects(), expected)
                self.assertEqual(plates.foreground[22, 1], 0x200)
                self.tick(12)
                self.assertEqual(self.effects(), expected)
                self.assertEqual(scene.combat.player.life, life)
                self.assertTrue(scene.ledge_hanging)

    def test_room_23_crush_slam_plays_once_at_the_flattening_frame(self):
        scene = self.scene
        scene.load_level(3)
        scene.render = Mock()
        scene.jump_to_room(22, row=0, x=121, facing=0)
        plates = scene.game.caverns.plates
        plates.foreground[22, 1] = 0x200 | 144
        plates.active[22, 1] = 0
        for _ in range(30):
            self.tick()
            if scene.sequence_state.sequence_mode == 3:
                break
        self.assertEqual(scene.sequence_state.sequence_mode, 3)
        previous_slams = self.effects().count(20)
        self.tick()
        self.assertEqual(scene.action, 265)
        self.assertEqual(self.effects()[-1], 20)
        self.tick(15)
        self.assertEqual(self.effects().count(20), previous_slams + 1)
        self.assertEqual(plates.foreground[22, 1] & 255, 48)

    def test_window_escape_plays_glass_and_landing_without_buffered_events(self):
        self.scene.audio.add_sound = Mock(wraps=self.scene.audio.add_sound)
        self.scene.restart_opening()
        self.assertIn(36, self.effects())
        self.tick(25)
        self.scene.audio.add_sound.assert_any_call(296, 0)
        # Footsteps can coexist with glass, but must not restart or replace it.
        self.assertEqual(self.effects().count(36), 1)
        self.assertIn(296, self.effects())
        self.assertFalse(self.scene.sequence_state.sound_events)

    def test_running_uses_sequence_footsteps_and_pause_freezes_both_buses(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=400, facing=0)
        scene.horizontal_key(None, -1, True)
        self.tick(12)
        self.assertTrue({294, 295}.intersection(self.effects()))
        scene.set_paused(True)
        before = self.backend.remaining.copy()
        self.tick(30)
        self.assertEqual(self.backend.remaining, before)
        scene.set_paused(False)
        self.tick()
        self.assertNotEqual(self.backend.remaining, before)

    def test_focus_loss_pauses_simulation_and_both_buses_until_explicit_resume(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=400, facing=0)
        scene.dev_key_press(SimpleNamespace(keysym="Left", state=0))
        scene.horizontal_key(None, -1, True)
        self.tick(12)
        scene.sequence_state.sound_events.append(14)
        scene.advance_audio()
        with patch.object(scene.root, "after_idle", return_value="focus-pause"):
            scene.focus_out(SimpleNamespace(widget=scene.root))
        with patch.object(scene.root, "focus_get", return_value=None):
            scene.pause_if_unfocused()
        self.assertTrue(scene.paused)
        self.assertTrue(scene.audio.paused)
        self.assertFalse(scene.window_keys_down)
        self.assertFalse(scene.held_directions)
        before_audio = self.backend.remaining.copy()
        before_frame = scene.sequence_state.__dict__.copy()
        self.tick(30)
        self.assertEqual(self.backend.remaining, before_audio)
        self.assertEqual(scene.sequence_state.__dict__, before_frame)
        with patch.object(scene.root, "focus_get", return_value=scene.canvas):
            scene.pause_if_unfocused()
        self.assertTrue(scene.paused)
        scene.dev_key_press(SimpleNamespace(keysym="a", char="a", state=0))
        self.assertFalse(scene.paused)
        self.assertFalse(scene.audio.paused)

    def test_drawing_sword_plays_once_at_the_start_of_the_action(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=300, facing=0)
        scene.start_sword_action("sword_draw")
        self.assertEqual(self.effects(), [14])
        self.tick(10)
        self.assertEqual(self.effects(), [14])

    def test_empty_sword_attack_sounds_at_the_strike_pose_not_the_windup(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=300, facing=0)
        scene.sword_drawn = True
        scene.start_sword_action("sword_attack")
        self.assertEqual(scene.sequence_state.action, 151)
        self.assertEqual(self.effects(), [])
        self.tick(2)
        self.assertEqual(scene.sequence_state.action, 153)
        self.assertEqual(self.effects(), [])
        self.tick()
        self.assertEqual(scene.sequence_state.action, 154)
        self.assertEqual(self.effects(), [11])
        self.tick(5)
        self.assertEqual(self.effects(), [11])

    def test_attack_after_block_uses_the_same_strike_sound_and_block_alone_is_silent(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=300, facing=0)
        scene.sword_drawn = True
        scene.start_sword_action("sword_block")
        self.tick(12)
        self.assertEqual(self.effects(), [])
        scene.start_sword_action("sword_attack", sequence_id=66)
        self.assertEqual(scene.sequence_state.action, 162)
        self.tick(2)
        self.assertEqual(scene.sequence_state.action, 153)
        self.assertEqual(self.effects(), [])
        self.tick()
        self.assertEqual(scene.sequence_state.action, 154)
        self.assertEqual(self.effects(), [11])

    def test_sword_contacts_keep_priority_over_the_empty_swing_sound(self):
        scene = self.scene
        for cue in (10, 12, 31):
            with self.subTest(cue=cue):
                scene.jump_to_room(1, row=1, x=300, facing=0)
                scene.sequence_state.action = 154
                scene.sequence_state.sound_events.append(cue)
                scene.advance_audio()
                self.assertEqual(self.effects()[-1], cue)
                self.assertNotIn(11, self.effects())

    def test_guard_swing_needs_a_valid_target_and_is_drained_in_peaceful_mode(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=400, facing=0)
        guard = scene.combat.guard
        guard.sword_drawn = True
        guard.state.action = 154
        guard.state.animation_state = 1
        scene.combat.player.targetable = True
        scene.advance_audio()
        self.assertEqual(self.effects(), [])
        self.assertFalse(guard.state.sound_events)
        scene.peaceful = False
        scene.combat.player.targetable = False
        scene.advance_audio()
        self.assertEqual(self.effects(), [])
        scene.combat.player.targetable = True
        scene.advance_audio()
        self.assertEqual(self.effects(), [11])

    def test_fatal_ground_impact_stops_the_scream_and_plays_the_death_impact(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=300, facing=0)
        scene.audio.add_sound(8)
        scene.audio.flush()
        scene.physics.select(scene.sequence_runtime, 12)
        scene.sequence_state.current_y = -1
        scene.sequence_state.vertical_velocity = 63
        scene.terrain_motion.falling = True
        scene.advance_terrain(scene.player_x)
        scene.advance_audio()
        self.assertFalse(scene.combat.player.alive)
        self.assertEqual(self.effects(), [8, 7])
        scene.audio.playback.stop.assert_any_call("effect")
        self.assertFalse(scene.sequence_state.sound_events)

    def test_surviving_a_hard_landing_uses_the_hurt_impact_not_the_death_sound(self):
        scene = self.scene
        scene.jump_to_room(1, row=1, x=300, facing=0)
        scene.physics.select(scene.sequence_runtime, 12)
        scene.sequence_state.current_y = -1
        scene.sequence_state.vertical_velocity = 50
        scene.terrain_motion.falling = True
        scene.advance_terrain(scene.player_x)
        scene.advance_audio()
        self.assertEqual(scene.combat.player.life, 2)
        self.assertEqual(self.effects(), [13])

    def test_warp_stops_existing_effects_and_catch_plays_the_native_cue(self):
        scene = self.scene
        scene.restart_opening()
        scene.jump_to_room(1, row=1, x=400, facing=0)
        self.assertEqual(self.backend.remaining["effect"], 0)
        scene._begin_native_ledge(15)
        self.assertIn(9, self.effects())
        scene.audio.playback.stop.assert_any_call("music")

    def test_long_fall_screams_once_except_in_the_original_harbor_rooms(self):
        scene = self.scene
        for room, row, expected in ((3, 1, True), (14, 0, False), (15, 2, False), (18, 2, False)):
            with self.subTest(room=room):
                scene.jump_to_room(room, row=row, x=300, facing=0)
                scene.physics.select(scene.sequence_runtime, 23)
                scene.sequence_state.current_y = -200
                scene.sequence_state.vertical_velocity = 59
                scene.terrain_motion.falling = True
                scene.sequence_state.sound_events.clear()
                scene.advance_terrain(scene.player_x)
                self.assertEqual(8 in scene.sequence_state.sound_events, expected)
                scene.sequence_state.sound_events.clear()
                scene.advance_terrain(scene.player_x)
                self.assertNotIn(8, scene.sequence_state.sound_events)

    def test_prince_screams_on_the_update_gravity_reaches_the_threshold(self):
        scene = self.scene
        scene.load_level(7)
        scene.jump_to_room(9, row=1, x=195, facing=1)
        scene.physics.select(scene.sequence_runtime, 21)
        state = scene.sequence_state
        state.action = 106
        state.animation_state = 4
        state.current_y = -64
        state.vertical_velocity = 54
        scene.terrain_motion.falling = True

        scene.advance_terrain(scene.player_x)
        self.assertTrue(scene.terrain_motion.falling)
        self.assertEqual(state.vertical_velocity, 60)
        scene.advance_audio()
        self.assertEqual(self.effects(), [8])
