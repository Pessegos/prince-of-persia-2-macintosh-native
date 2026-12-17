import unittest
import unittest.mock

from pop2.environments import environment_for
from pop2.paths import ASSET_DIR


class AltarRuleTests(unittest.TestCase):
    def test_the_flare_counts_down_then_returns_to_the_ordinary_cycle(self):
        # 10:2cc2 with bit 0x80: low bits down to 0x80, then 0 (record 2).
        # DrawTempSacredFlame draws a5-0x2b7c[counter & 0x7f]. Before, a
        # flare counter was treated as an ordinary one (record 0x85 + 2).
        from pop2.caverns import FLARE, advance_flame, flame_record

        counters = [FLARE]
        for _ in range(6):
            counters.append(advance_flame(counters[-1]))
        self.assertEqual(counters, [0x85, 0x84, 0x83, 0x82, 0x81, 0x80, 0])
        self.assertEqual([flame_record(counter) for counter in counters], [14, 16, 16, 15, 14, 14, 2])
        self.assertEqual(advance_flame(11), 0)
        self.assertEqual(flame_record(11), 13)

    def test_the_altar_burns_at_347_and_plays_its_song_up_to_375(self):
        from pop2.temple_altar import altar_event

        self.assertEqual(altar_event(13, 3, 1, 347, 2, False), 'burn')
        self.assertEqual(altar_event(13, 3, 1, 348, 2, False), 'song')
        self.assertIsNone(altar_event(13, 3, 1, 348, 2, True))
        self.assertEqual(altar_event(13, 3, 1, 375, 1, False), 'song')
        self.assertIsNone(altar_event(13, 3, 1, 376, 2, False))
        # Another row, room or level, or the burn already selected.
        self.assertIsNone(altar_event(13, 3, 2, 300, 2, False))
        self.assertIsNone(altar_event(13, 4, 1, 300, 2, False))
        self.assertIsNone(altar_event(12, 3, 1, 300, 2, False))
        self.assertIsNone(altar_event(13, 3, 1, 300, 230, False))

    def test_opcode_minus_24_flashes_and_restores_the_palette(self):
        # AnimChar 4:2fb0. Before, SEQS 230/232 raised an unsupported opcode.
        from pop2.sequence_runtime import SequenceRuntime, SequenceState

        sequences = {230: (-7, 1, -21, 0, -24, 1, 225, 50, 51, -24, 0, -5, 4, 306, -23),
                     244: (-24, 1, 225, 153, -1, 244)}
        runtime = SequenceRuntime(sequences, SequenceState(230, actor_type=0, level_kind=2))
        self.assertEqual(runtime.next_frame().action, 50)
        self.assertEqual(runtime.state.sequence_events, [(-24, (225,))])
        runtime.state.sequence_events.clear()
        self.assertEqual(runtime.next_frame().action, 51)
        self.assertEqual(runtime.next_frame().action, 306)
        self.assertEqual(runtime.state.sequence_events, [(-24, ())])
        final = SequenceRuntime(sequences, SequenceState(244, actor_type=0, level_kind=6))
        final.next_frame()
        self.assertEqual(final.state.sequence_events, [(-24, (209,))])

    @unittest.skipUnless((ASSET_DIR / 'Kid.rsrc').exists(), 'requires imported Kid.rsrc')
    def test_the_flash_whitens_the_whole_room_but_not_the_frame_around_it(self):
        # SetPaletteToColorIdx 3:4fbc sets entries 1-254. No scenery or
        # character image uses entry 255, so the original's room turns
        # completely white (the user's level-13 capture). Before, the port
        # kept every black pixel of the room, a 1-bit outline of the scene.
        from PIL import Image

        from pop2.caverns import flash_viewport

        viewport = Image.new('RGBA', (8, 6), (0, 0, 0, 255))
        viewport.putpixel((2, 1), (200, 40, 10, 255))
        viewport.putpixel((3, 2), (255, 255, 255, 255))
        flashed = flash_viewport(viewport, 225, (1, 0, 7, 4))
        room = [flashed.getpixel((x, y)) for x in range(1, 7) for y in range(4)]
        self.assertEqual(set(room), {(255, 255, 255, 255)})
        # Around the room (the HUD row, the side columns) black is entry 255.
        self.assertEqual(flashed.getpixel((0, 1)), (0, 0, 0, 255))
        self.assertEqual(flashed.getpixel((3, 5)), (0, 0, 0, 255))
        # Without a room box, as for the HUD's text, black still stays.
        self.assertEqual(flash_viewport(viewport, 225).getpixel((4, 1)), (0, 0, 0, 255))

    def test_the_burn_death_song_is_the_seventeenth_entry(self):
        # AddKidDeathSong 5:4afc reads a5-0x4396[16] = 250 for method 16.
        from pop2.audio import AudioEngine

        engine = AudioEngine.__new__(AudioEngine)
        engine.manifest = {'death_cues': [38] * 16}
        engine.add_song = unittest.mock.Mock()
        engine.death_song(16)
        engine.death_song(3)
        self.assertEqual(engine.add_song.call_args_list, [
            unittest.mock.call(250, death=True),
            unittest.mock.call(38, death=True),
        ])


class ShadowRuleTests(unittest.TestCase):
    def setUp(self):
        from pop2.sequence_runtime import SequenceState

        self.state = SequenceState(15, action=15, actor_type=1)
        self.steps = []

    def control(self, column, kid_x=600, kid_facing=0, step_result=44):
        from pop2.temple_shadow import auto_ctrl

        def step(distance):
            self.steps.append(distance)
            return step_result

        def run_jump():
            self.steps.append('run jump')

        return auto_ctrl(self.state, column, kid_x, kid_facing, step, run_jump)

    def test_the_shadow_rises_only_from_an_unburned_death_right_of_the_flame(self):
        # 10:2af0-2b0e: pose 185, X > 375, row 1, mode != 12, a5-0x4fd4 = 1.
        from pop2.temple_shadow import shadow_rises

        self.assertTrue(shadow_rises(1, 376, 185, 0, 1))
        self.assertFalse(shadow_rises(1, 375, 185, 0, 1))
        self.assertFalse(shadow_rises(2, 600, 185, 0, 1))
        self.assertFalse(shadow_rises(1, 600, 184, 0, 1))
        self.assertFalse(shadow_rises(1, 600, 185, 12, 1))
        # Before the death message (0) and once risen (-1).
        self.assertFalse(shadow_rises(1, 600, 185, 0, 0))
        self.assertFalse(shadow_rises(1, 600, 185, 0, -1))

    def test_facing_left_it_runs_steps_and_jumps_toward_the_flame(self):
        # 10:2860-28a0: column >= 8 runs (SEQS 1); 6-7 DoStepFwd(0), and its
        # warning step (SEQS 44) becomes the standing jump (SEQS 3).
        self.assertEqual(self.control(9), (1, None))
        self.assertEqual(self.control(7), (3, None))
        self.assertEqual(self.control(6, step_result=31), (None, None))
        self.assertEqual(self.steps, [0, 0])
        # Running poses at column >= 6 try DoRunJump(4).
        self.state.action = 9
        self.assertEqual(self.control(7), (None, None))
        self.assertEqual(self.steps[-1], 'run jump')

    def test_at_the_flame_it_takes_it_then_turns_with_song_251(self):
        from pop2.temple_shadow import IMBUED_MODE, TAKE_FLAME_SEQUENCE

        self.assertEqual(self.control(2), (TAKE_FLAME_SEQUENCE, None))
        self.state.selected_sequence_id = TAKE_FLAME_SEQUENCE
        self.assertEqual(self.control(2), (5, 'turn'))
        self.state.selected_sequence_id, self.state.sequence_mode = 5, IMBUED_MODE
        self.assertEqual(self.control(2), (5, 'turn'))
        # Facing right without the flame it only turns back (10:28d4).
        self.state.facing, self.state.sequence_mode = 1, 0
        self.assertEqual(self.control(2), (5, None))

    def test_with_the_flame_it_jumps_back_and_lies_down_on_the_body(self):
        from pop2.coordinates import scene_x
        from pop2.temple_shadow import IMBUED_MODE

        self.state.facing, self.state.sequence_mode = 1, IMBUED_MODE
        # 10:2942-2958: the warning step becomes the long jump (SEQS 247).
        self.assertEqual(self.control(2), (247, None))
        # 10:28e2-293e: d = Kid X - (X - 10), +12 * a5-0x4b94[facing] when
        # both face the same way; d > 4 steps DoStepFwd(d).
        self.state.target_x = scene_x(550)
        self.assertEqual(self.control(7, kid_x=600, kid_facing=0), (None, None))
        self.assertEqual(self.steps[-1], 60)
        self.assertEqual(self.control(7, kid_x=600, kid_facing=1), (None, None))
        self.assertEqual(self.steps[-1], 48)
        # d <= 4: AddCharX(d), then SEQS 71 (same facing) or a turn.
        self.state.target_x = scene_x(606)
        self.assertEqual(self.control(7, kid_x=600, kid_facing=0), (5, None))
        self.assertEqual(self.state.target_x, scene_x(610))
        self.state.facing = 0
        self.assertEqual(self.control(7), (71, None))

    def test_pose_events(self):
        from pop2.temple_shadow import IMBUED_MODE

        for pose, event in ((103, 'catch'), (106, 'catch'), (91, 'hang'), (154, 'flare'),
                            (153, None), (185, None)):
            self.state.action = pose
            self.assertEqual(self.control(2), (None, event), pose)
        self.state.sequence_mode = IMBUED_MODE
        self.state.action = 153
        self.assertEqual(self.control(2), (None, 'palette'))
        self.state.action = 185
        self.assertEqual(self.control(7), (None, 'merge'))
        # 10:2a36: pose 44 -> SEQS 13 and AddCharX(-12) (facing left: +12).
        self.state.action, x = 44, self.state.target_x
        self.assertEqual(self.control(2), (13, None))
        self.assertEqual(self.state.target_x, x + 12)

    def test_the_flame_cycles_nine_shapes_and_the_shadow_has_footsteps(self):
        # SetupShadowFlame 4:2650; AnimCharTap callback 1 for any actor type.
        # Before, a type-1 footstep raised an unsupported opcode.
        from pop2.sequence_runtime import SequenceRuntime, SequenceState
        from pop2.temple_shadow import flame_shape

        self.assertEqual([flame_shape(frame) for frame in (0, 8, 9, 13)], [4102, 4110, 4102, 4106])
        runtime = SequenceRuntime({1: (-15, 1, 5, -1, 1)}, SequenceState(1, actor_type=1, level_kind=2))
        runtime.next_frame()
        self.assertEqual(runtime.state.sound_events, [0x127])

    def test_the_shadow_is_saved(self):
        from pop2.cavern_state import CavernState
        from pop2.save_game import _pack, _unpack
        from pop2.sequence_runtime import SequenceState
        from pop2.temple_shadow import TempleShadow
        from pop2.terrain import TerrainMotion

        shadow = TempleShadow(SequenceState(231, action=185, actor_type=1), TerrainMotion(3, 1),
                              True, 4077)
        self.assertEqual(_unpack(_pack(shadow), None, None), shadow)
        fields = _pack(CavernState())['fields']
        self.assertIn('shadow', fields)
        self.assertIn('altar', fields)


@unittest.skipUnless((ASSET_DIR / 'temple_level13.json').is_file()
                     and (ASSET_DIR / 'Temple.rsrc').is_file(), 'Imported level-13 scenery required')
class AltarSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.setUp(self)

    def tick(self, count=1):
        from tests.test_terrain import RooftopSceneTests

        RooftopSceneTests.tick(self, count)

    def test_walking_into_the_flame_burns_the_prince(self):
        from pop2.coordinates import native_x, scene_x
        from pop2.temple_altar import BURN_DEATH_METHOD, BURN_SEQUENCE

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=scene_x(352), facing=0)
        self.assertEqual(scene.room_id, 3)
        flashes, poses = [], []
        for _ in range(40):
            if scene.sequence_state.selected_sequence_id == BURN_SEQUENCE:
                break
            scene.sequence_state.target_x = scene.sequence_state.current_x = scene_x(346)
            scene.player_x = scene.sequence_state.target_x
            self.tick()
        self.assertEqual(scene.sequence_state.selected_sequence_id, BURN_SEQUENCE)
        self.assertEqual(native_x(scene.sequence_state.target_x), 335)
        self.assertFalse(scene.combat.player.alive)
        self.assertEqual(scene.death.method, BURN_DEATH_METHOD)
        self.assertTrue(scene.game.caverns.flame & 0x80)
        flames = []
        for _ in range(30):
            self.tick()
            flashes.append(getattr(scene, 'palette_flash', None))
            poses.append(scene.sequence_state.action)
            if 306 <= scene.action <= 315:
                # SetupFlame 10:2fbe: AFRM type 4 draws SHAP 4092 + index.
                flames.append(scene.sword_sprite() is not None)
        # SEQS 230: white flash over poses 50/51, burning 306-315, then 185.
        self.assertIn(225, flashes)
        self.assertIsNone(flashes[-1])
        self.assertIn(306, poses)
        self.assertTrue(flames and all(flames))
        self.assertEqual(poses[-1], 185)
        self.assertEqual(scene.sequence_state.sequence_mode, 12)

    def test_the_shadow_takes_the_flame_and_revives_the_prince(self):
        from pop2.coordinates import native_x, scene_x
        from pop2.temple_shadow import FLAME_PALETTE, IMBUED_MODE, TAKE_FLAME_SEQUENCE

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=scene_x(600), facing=0)
        state, caverns = scene.sequence_state, scene.game.caverns
        # A death right of the chasm (SEQS 213 lays the Prince at pose 185).
        scene.combat.player.life = 0
        scene.terrain_motion.dead = True
        state.select(213)
        scene.death.begin(1)
        before = scene.game.campaign.total
        sequences, rows, flares, palettes = set(), set(), set(), set()
        risen = None
        for frame in range(300):
            self.tick()
            shadow = caverns.shadow
            if shadow is None:
                if risen is not None:
                    break
                continue
            if risen is None:
                # 10:2b32 after KeepTime's message: a5-0x4fd4 = -1.
                risen = frame
                self.assertTrue(scene.death.prompt_visible)
                self.assertEqual(caverns.altar, -1)
                self.assertEqual(shadow.state.actor_type, 1)
            sequences.add(shadow.state.selected_sequence_id)
            rows.add(shadow.motion.row)
            flares.add(bool(caverns.flame & 0x80))
            palettes.add(shadow.palette)
            if frame % 25 == 0:
                scene.render()
        self.assertIsNotNone(risen)
        self.assertIsNone(caverns.shadow)
        # The standing jump falls short of the altar: the catch and climb
        # (SEQS 15/10), the flame (232), the long jump back (247), lying down (71).
        self.assertTrue({3, 15, 10, TAKE_FLAME_SEQUENCE, 5, 247, 71} <= sequences, sequences)
        self.assertIn(2, rows)
        self.assertIn(True, flares)
        self.assertIn(FLAME_PALETTE, palettes)
        # 10:27d8: the Prince rises (SEQS 231) alive, imbued, the message gone.
        self.assertEqual(state.selected_sequence_id, 231)
        self.assertEqual(state.sequence_mode, IMBUED_MODE)
        self.assertFalse(scene.terrain_motion.dead)
        self.assertEqual(scene.combat.player.life, scene.combat.player.max_life)
        self.assertFalse(scene.death.prompt_visible)
        self.assertEqual(native_x(state.target_x), 599)
        scene.render()
        # A registered death, the prompt and the automatic double are all
        # one attempt. Timing resumes with the Prince's next update.
        self.assertEqual(scene.game.campaign.total, before)
        self.tick()
        self.assertGreater(scene.game.campaign.total.ticks, before.ticks)

    def imbued_scene(self, x=480):
        from pop2.temple_shadow import IMBUED_MODE

        scene = self.scene
        scene.load_level(13)
        scene.peaceful = False
        scene.jump_to_room(3, row=1, x=x, facing=0)
        guard = scene.combat.active_guards()[0]
        scene.sequence_state.sequence_mode = IMBUED_MODE
        return scene, guard

    def test_an_armed_opponent_bows_to_the_flame_and_stays_bowed(self):
        # AutoCtrl 6:4ffa: mode 13 replaces EnGarde by 4:07fe, SEQS 110. Before,
        # the opponent fought on and killed the revived Prince.
        from pop2.combat import select_sequence

        scene, guard = self.imbued_scene(x=420)
        guard.state.facing = 1
        guard.sword_drawn = True
        guard.alert_mode = 3
        select_sequence(guard, 90)
        life = scene.combat.player.life
        self.tick(40)
        self.assertEqual(guard.selected_sequence, 110)
        self.assertEqual(guard.state.action, 240)
        self.assertEqual(scene.combat.player.life, life)

    def test_the_bow_keeps_clear_of_an_edge(self):
        # 4:0800-0822: under 68 pixels from a barrier, AddCharX(distance - 68).
        from pop2.mac_input import StepBoundary

        scene, guard = self.imbued_scene()
        combat, x = scene.combat, guard.state.target_x
        for boundary, expected in ((StepBoundary(20, 1), x - 48), (StepBoundary(42, 2), x)):
            guard.state.target_x = guard.state.current_x = x
            guard.state.facing = 1
            with unittest.mock.patch.object(type(combat.terrain), 'step_boundary',
                                            return_value=boundary):
                combat._bow_guard(guard)
            self.assertEqual(guard.state.target_x, expected)
        self.assertEqual(guard.selected_sequence, 110)

    def test_a_climb_does_not_take_the_flame_from_the_prince(self):
        # AnimChar 4:2d7e clears only the selected ID. SEQS 235 ends with that
        # opcode, and before it cleared mode 13 too.
        from pop2.temple_shadow import IMBUED_MODE

        scene, _guard = self.imbued_scene()
        state = scene.sequence_state
        state.select(235)
        for _ in range(30):
            scene.sequence_runtime.next_frame()
            if state.selected_sequence_id == 0:
                break
        self.assertEqual(state.selected_sequence_id, 0)
        self.assertEqual(state.sequence_mode, IMBUED_MODE)

    def test_room_13_sends_opponents_over_any_gap_until_the_flame(self):
        # 4:0902-091e: wider than four columns, only in native room 13.
        from types import SimpleNamespace

        scene, guard = self.imbued_scene()
        combat = scene.combat
        guard.room, guard.generation_flags, guard.alternate_row = 12, 1, None
        guard.state.action = 196
        tile = lambda _room, column, _row: SimpleNamespace(
            kind=0 if column < guard.state.target_x // 51 else 1, foreground=0, column=column)
        guard.state.facing = 0
        with unittest.mock.patch.object(combat, 'terrain', SimpleNamespace(tile=tile)):
            combat._choose_guard_jump(guard)
            self.assertEqual(guard.selected_sequence, 101)
            scene.sequence_state.sequence_mode = 0
            guard.state.action = 196
            combat._choose_guard_jump(guard)
            self.assertEqual(guard.selected_sequence, 100)

    def test_the_flame_burns_behind_the_shadow(self):
        # SortObjTable 3:3b62 draws object type 14 (priority 200) before the
        # shadow (127). Before, the flame was pasted over it.
        from PIL import Image, ImageChops

        from pop2.temple_shadow import IMBUED_MODE

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=480, facing=0)
        environment = environment_for(scene)
        environment.raise_shadow()
        shadow = scene.game.caverns.shadow
        blank = Image.new('RGBA', (510, 365))

        def render_shadow():
            return scene.draw_objects(blank, environment.extra_actors(blank.size), (),
                                      environment.effect_objects(blank.size))

        plain = render_shadow()
        shadow.state.sequence_mode = IMBUED_MODE
        burning = render_shadow()
        self.assertIsNotNone(ImageChops.subtract(burning.getchannel('A'), plain.getchannel('A')).getbbox())
        self.assertTrue(all(burned == original for original, burned in
                            zip(plain.getdata(), burning.getdata()) if original[3]))

    def test_a_flare_is_drawn_over_the_characters_and_the_ordinary_flame_behind(self):
        # DrawTempSacredFlame 10:2dbe-2dce adds a flare's record with pass 1,
        # to the front table dumped after the objects: the tongue covers the
        # shadow (the user's capture of the original). Before, the port drew
        # every flame record in the scenery, behind the characters.
        from PIL import Image

        from pop2.caverns import FLARE

        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=480, facing=0)
        environment = environment_for(scene)
        caverns = scene.game.caverns
        blank = Image.new('RGBA', (510, 365))
        caverns.flame = 3
        self.assertIsNotNone(environment.scenery_layer(blank, scene.terrain_motion).getbbox())
        self.assertIsNone(environment.after_actors(blank, None).getbbox())
        caverns.flame = FLARE
        self.assertIsNone(environment.scenery_layer(blank, scene.terrain_motion).getbbox())
        front = environment.after_actors(blank, None)
        # SHAP 4089 reaches Y 208. The rim covers its last opaque rows.
        self.assertEqual(front.getbbox()[3], 206)
        self.assertLessEqual(front.getbbox()[0], 60)

    def test_the_door_opens_in_silence_from_the_altar(self):
        # 5:1f72-1f7e: no OpenDoor song on level 13. 5:162c/1656: no door
        # cues while the Prince is in native room 4.
        scene = self.scene
        scene.load_level(13)
        scene.jump_to_room(3, row=1, x=480, facing=0)
        terrain, plates = scene.level_map, scene.game.caverns.plates
        motion, state = scene.terrain_motion, scene.sequence_state
        plates.push(terrain, terrain.tile(3, 2, 1))
        self.assertNotIn(297, plates.songs)
        heard = []
        for _ in range(90):
            heard.extend(plates.advance(terrain, state, motion, scene.frames[state.action]))
            heard.extend(event.cue for event in plates.gate_sounds)
        self.assertEqual(terrain.tile(31, 2, 1).foreground & 255, 79)
        self.assertFalse({17, 18} & set(heard), heard)

    def test_the_same_door_is_heard_from_another_room(self):
        from types import SimpleNamespace

        scene = self.scene
        scene.load_level(13)
        terrain, plates = scene.level_map, scene.game.caverns.plates
        plates.add((31, 12), 1)
        cues = plates.advance(terrain, scene.sequence_state, SimpleNamespace(room=30, row=1),
                              scene.frames[scene.sequence_state.action])
        self.assertIn(17, cues)

    def test_with_the_birdhead_killed_only_a_restart_brings_it_back(self):
        # The user's report of the original: killing the altar birdhead
        # leaves the burn as the only death, which raises no shadow (mode
        # 12), so the level cannot be finished; a restart is the way back.
        from pop2.coordinates import scene_x

        scene = self.scene
        scene.load_level(13)
        scene.peaceful = False
        scene.jump_to_room(3, row=1, x=scene_x(600), facing=0)
        self.tick(2)
        combat = scene.combat
        (guard,) = combat.active_guards()
        combat._hurt('guard', guard, combat.player)
        self.tick(60)
        self.assertFalse(guard.alive)
        for _ in range(80):
            if not combat.player.alive:
                break
            scene.sequence_state.target_x = scene.sequence_state.current_x = scene_x(346)
            scene.player_x = scene.sequence_state.target_x
            self.tick()
        self.tick(200)
        self.assertFalse(combat.player.alive)
        self.assertEqual(scene.sequence_state.sequence_mode, 12)
        self.assertIsNone(scene.game.caverns.shadow)
        self.assertTrue(scene.restart_after_death())
        scene.jump_to_room(3, row=1, x=scene_x(600), facing=0)
        self.tick(2)
        self.assertEqual([(guard.alive, guard.row) for guard in scene.combat.active_guards()],
                         [(True, 1)])
        self.assertEqual(scene.game.caverns.altar, 0)

    def test_restarting_clears_the_altar(self):
        scene = self.scene
        scene.load_level(13)
        scene.game.caverns.altar = -1
        scene.restart_level_now(redraw=False)
        self.assertEqual(scene.game.caverns.altar, 0)
        self.assertIsNone(scene.game.caverns.shadow)


@unittest.skipUnless((ASSET_DIR / 'temple_level13.json').exists(), 'Imported level 13 required')
class AltarFramebufferTests(unittest.TestCase):
    def test_the_altar_flare_and_shadow_match_system_7(self):
        from hashlib import sha256

        from tools.replay_flame_altar import PLAYFIELD, NATIVE_OFFSET, replay

        # Native captures during the acquisition, the turn with the Flame,
        # the two short flare frames and the restored ordinary backdrop.
        expected = {
            199: 'b0908f98f18cf9330e919288ad96c2904c0139d482534963288f17914f72aaf3',
            202: '99171ff65823ed3bfc44e8b29414cf94ff413f966c8a8f39f7a81da1df0019d8',
            203: '0037860edbf41338100f5112ff4a1e5c93322344d18d9628762dbd491f5ecdf5',
            204: 'bcd2940a3045615aff2b0f15d3034b6d48c08e5db23eebcf6829a4456885ee11',
            205: 'cfb7e96dfb3007f9cf3605d8105bea7df4b63b795a9c904b486cd1cdd3f2252a',
            206: 'a121d8bab36269b067c2d87a58764a019d734c82b5740c360482601c41ae1575',
            207: '28aa1e6d39711e0e9d088aeef80cc8f9eccb67f539aa64d177c7f869b2178bbb',
            252: '8e199dde1267aebdd9cdd3a3f9fdeeac912a5fa3302c17034f94efd9cf7e2692',
        }
        captured = {}

        def observe(frame, image):
            native_frame = frame + NATIVE_OFFSET
            if native_frame in expected:
                captured[native_frame] = sha256(image.crop(PLAYFIELD).convert('RGB').tobytes()).hexdigest()

        samples = replay(observe=observe)
        for native_frame, digest in expected.items():
            with self.subTest(native_frame=native_frame):
                self.assertEqual(captured[native_frame], digest)
        prince = samples[-1]['prince']
        self.assertEqual((prince['actor'], prince['mode'], prince['life']), (0, 13, 12))


if __name__ == '__main__':
    unittest.main()
