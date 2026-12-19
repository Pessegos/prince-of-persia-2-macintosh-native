"""Level 14 keyboard replays from the roof to NIS 11, with opponents on."""

import os
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pop2.paths import ASSET_DIR

INSTALLED = all((ASSET_DIR / name).is_file() for name in ('Final.rsrc', 'final_level14.json'))

COPY_ROOM, LEFT_PALACE, RIGHT_PALACE = 5, 6, 7
RECOVERY_ROOM = 2
ROOF_ROUTE = ('crawlL', 'descendL', 'stepL')
CHESSBOARD_ROUTE = ('leapR5', 'runR5', 'runR5', 'hopcatchR')
CRYSTAL_ROUTE = ('runR5', 'climb', 'tapR', 'crystal-stab', 'sheathe', 'hopcatchR',
                 'crystal-drawstab', 'sheathe', 'runR5', 'tapL', 'runL5',
                 'crystal-drawstab', 'sheathe', 'tapL', 'climb', 'climb', 'climb')
LEFT_PALACE_ROUTE = ('hopR', 'hopcatchL', 'hopcatchR', 'stepL', 'stepL', 'hopL')
RIGHT_PALACE_ROUTE = ('leapR5', 'stepR', 'stepR', 'hopR')
KEYBOARD_ROUTE = ROOF_ROUTE + CHESSBOARD_ROUTE + CRYSTAL_ROUTE + LEFT_PALACE_ROUTE
RECOVERY_DESCENT = ('stepR', 'descendR', 'tapL', 'down', 'runR11', 'runR5', 'tapL')
RECOVERY_CLIMB = ('down', 'stepL', 'stepL', 'stepL', 'tapR', 'long-climb', 'tapL', 'climb',
                  'stepL', 'tapR', 'long-climb', 'stepR', 'stepR')


def climb_keys(ticks):
    return [(('shift', 'up'), (), ticks), ((), ('shift', 'up'), 1)]

# Historical explorer reports address snapshots by move number and name.
ROUTE = ('crawlL', 'descendL', 'stepL', 'leapR5', 'runL5', 'leapcatchR20', 'tapR',
         'stab', 'sheathe', 'descendR', 'drawstab', 'sheathe', 'thirdcopy',
         'stepL', 'climb', 'climb', 'hopR', 'hopcatchL', 'hopcatchR', 'stepL', 'stepL', 'hopL')


def keys(text):
    """One tick per character: press, one tick released ('.' waits)."""
    script = []
    for character in text:
        key = {'c': 'ctrl', 'd': 'down', '.': None}[character]
        script += [((key,), (), 1), ((), (key,), 1)] if key else [((), (), 2)]
    return script


def crystal_macros():
    # Let the struck copy and the remaining copy's shimmer finish.
    wait = [((), (), 20)]
    return {'crystal-stab': keys('c....c....') + wait,
            'crystal-drawstab': keys('c..........c..........') + wait,
            'sheathe': keys('d.....')}


def third_copy(harness):
    """Reproduce the supplied hit in snapshots of the historical explorer route."""
    combat = harness.scene.combat
    for figure in [guard for guard in combat.room_encounters[COPY_ROOM][0] if guard.row == 2]:
        combat._hurt('guard', figure, combat.player)
    harness.tick(60)


def settle_after_spell(audit):
    """The route tool's settle, which also waits out the spell scene and
    sheathes the sword SEQS 55 leaves drawn (9:05ec)."""
    original = audit.settle

    def settle(harness, limit=audit.REST_TIMEOUT):
        scene = harness.scene
        spell = False
        for _ in range(400):
            if scene.intro is None:
                break
            spell = True
            harness.tick()
        else:
            return False
        if spell and scene.sword_drawn and scene.combat.player.alive:
            for tick in range(60):
                audit.press(harness, 'down', tick % 4 == 0)
                harness.tick()
                if not scene.sword_drawn and scene._is_resting():
                    break
            audit.press(harness, 'down', False)
        return original(harness, limit)

    return settle


@unittest.skipUnless(INSTALLED, 'Imported Macintosh final level required')
class WholeRouteTests(unittest.TestCase):
    def test_released_forward_jump_chains_at_the_first_ready_update(self):
        from tools import audit_temple_routes as audit
        from tools.replay_early_campaign import read_tape
        from tools.replay_flame_campaign import replay_roof_keys

        harness = audit.Harness(14, peaceful=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.jump_to_room(RIGHT_PALACE, 0, 271 - 207, 1)
        path = Path(__file__).resolve().parents[1] / 'docs/research/flame-roof-shared.rle'
        tape = read_tape(path, 1685)[1640:1660]
        replay_roof_keys(harness, tape[:-3])
        self.assertEqual((scene.sequence_state.action, scene.player_x + 207), (32, 439))
        observed = []
        for mask in tape[-3:]:
            replay_roof_keys(harness, [mask])
            observed.append((scene.sequence_state.action, scene.player_x + 207))
        self.assertEqual(observed, [(33, 438), (16, 440), (17, 443)])

    def test_from_the_roof_to_the_happy_ending(self):
        from tools import audit_temple_routes as audit

        harness = audit.Harness(14, peaceful=False)
        self.addCleanup(harness.close)
        player = harness.scene.combat.player
        player.life = player.max_life = 12
        self.play_final_level(harness)

    def play_final_level(self, harness):
        from tools import audit_temple_routes as audit

        harness.number = 14
        self.assertTrue(audit.settle(harness, 300))
        self.play_moves(harness, ROOF_ROUTE)
        self.assertEqual(harness.scene.room_id, 3)
        self.play_to_palace(harness)
        self.finish_in_palace(harness)

    def play_moves(self, harness, names):
        from tools import audit_temple_routes as audit

        settle = settle_after_spell(audit)
        macros = {**audit.MACROS, **crystal_macros(), 'long-climb': climb_keys(55)}
        seen = []
        scene, combat = harness.scene, harness.scene.combat
        for name in names:
            audit.play(harness, macros[name])
            audit.release_all(harness)
            settle(harness)
            self.assertTrue(combat.player.alive, (name, harness.player()))
            self.assertFalse(harness.goal(), name)
            bank = combat.room_encounters.get(COPY_ROOM, ([], []))[0]
            seen.append((name, scene.room_id, [figure.guard_record.cell for figure in bank]))
        return seen

    def play_to_palace(self, harness, first_crystal_approach='tapR'):
        # Strike the two upper copies, then approach the bottom one from the right.
        route = (CHESSBOARD_ROUTE + CRYSTAL_ROUTE[:2] + (first_crystal_approach,)
                 + CRYSTAL_ROUTE[3:] + LEFT_PALACE_ROUTE)
        seen = self.play_moves(harness, route)
        self.assertEqual([(room, cells) for name, room, cells in seen if name.startswith('crystal-')],
                         [(COPY_ROOM, [25, 7, 14]), (COPY_ROOM, [25, 14]), (COPY_ROOM, [])])
        info = harness.player()
        self.assertEqual((info['room'], info['row']), (LEFT_PALACE, 0))

    def cast_in_palace(self, harness):
        from tools import audit_temple_routes as audit

        scene, combat = harness.scene, harness.scene.combat
        # The last copy left room 6 as the palace's Jaffar.
        self.assertEqual(combat.room_encounters[COPY_ROOM][0], [])
        jaffar, = combat.room_encounters[RIGHT_PALACE][0]
        self.assertEqual((jaffar.row, jaffar.final_path), (0, True))

        # Jump into room 8 and onto the upper landing, then leave the body.
        for name in RIGHT_PALACE_ROUTE:
            audit.play(harness, audit.MACROS[name])
            self.assertTrue(audit.settle(harness), name)
        self.assertEqual((scene.room_id, combat.player.row), (RIGHT_PALACE, 0))
        player = combat.player
        life, capacity = player.life, player.max_life
        self.assertGreaterEqual(life, 11)
        magic = None
        for _ in range(60):
            magic = scene.game.caverns.final_magic
            if magic is not None and magic.shadow:
                break
            key = 'L' if scene.sequence_state.facing else 'R'
            audit.press(harness, key, True)
            harness.tick()
            audit.press(harness, key, False)
        self.assertTrue(magic.shadow)
        self.assertEqual((player.life, player.max_life), (life - 5, capacity - 5))
        self.assertIsNotNone(magic.body)
        self.assertEqual((magic.body.room, magic.body.row), (RIGHT_PALACE, 0))
        shadow_start = scene.game.campaign.total.ticks
        harness.tick(50)
        self.assertGreaterEqual(scene.game.campaign.total.ticks - shadow_start, 50 * 5)
        self.assertFalse(magic.body.settling)
        self.assertEqual((player.life, player.max_life), (life - 8, capacity - 8))
        self.assertEqual((jaffar.room, jaffar.row, jaffar.final_info.prev), (RIGHT_PALACE, 2, 1))

        # The shadow follows down the right ledges. Jaffar flees across the
        # lower jump and the shadow's fire follows him into the left room.
        for name in ('runR5', 'runL20'):
            audit.play(harness, audit.MACROS[name])
            self.assertTrue(audit.settle(harness), name)
        self.assertEqual((scene.room_id, combat.player.row, scene.sequence_state.facing),
                         (RIGHT_PALACE, 2, 0))
        self.assertEqual((jaffar.room, jaffar.row), (LEFT_PALACE, 2))
        audit.press(harness, 'ctrl', True)
        harness.tick(2)
        audit.press(harness, 'ctrl', False)
        self.assertEqual(scene.sequence_state.selected_sequence_id, 242)
        return jaffar, player, life, capacity

    def finish_in_palace(self, harness):
        jaffar, player, life, capacity = self.cast_in_palace(harness)
        scene = harness.scene
        finished = None
        for _ in range(800 if scene.audio is not None else 120):
            before = scene.game.campaign.total.ticks
            harness.tick()
            if scene.level_complete and finished is None:
                finished = scene.game.campaign.total.ticks
                self.assertIn(finished - before, (5, 6))
            if scene.intro is not None:
                break
            if scene.game.exit is not None and scene.audio is not None:
                time.sleep(0.025)
        self.assertFalse(jaffar.alive)
        self.assertEqual((player.life, player.max_life), (life - 10, capacity - 8))
        self.assertEqual(jaffar.state.selected_sequence_id, 230)
        self.assertEqual(getattr(scene.intro, 'program_kind', None), 'happy')
        self.assertEqual(scene.game.campaign.total.ticks, finished)

    def test_practice_runs_the_same_final_cast_and_stops_before_the_epilogue(self):
        from pop2.practice import PracticeOptions
        from tools import audit_temple_routes as audit

        harness = audit.Harness(1, peaceful=False, draw=False)
        self.addCleanup(harness.close)
        scene = harness.scene
        original = scene.game
        scene.open_hall_of_fame()
        scene.start_practice(PracticeOptions.at_level(14))
        scene.combat.rng = Random(1)
        harness.number = 14
        self.assertTrue(audit.settle(harness, 300))
        self.play_moves(harness, ROOF_ROUTE[:-1])
        # Release the last step when the spell starts. The full route
        # releases it during the scene, which practice skips on the next tick.
        audit.press(harness, 'shift', True)
        audit.press(harness, 'L', True)
        for _ in range(12):
            harness.tick()
            if scene.intro is not None:
                break
        self.assertIsNotNone(scene.intro)
        audit.release_all(harness)
        self.assertTrue(settle_after_spell(audit)(harness))
        self.play_to_palace(harness)
        jaffar, player, life, capacity = self.cast_in_palace(harness)
        for _ in range(120):
            harness.tick()
            if scene.practice is None:
                break
        self.assertFalse(jaffar.alive)
        self.assertEqual((player.life, player.max_life), (life - 10, capacity - 8))
        self.assertEqual(jaffar.state.selected_sequence_id, 230)
        self.assertIs(scene.game, original)
        self.assertIsNone(scene.last_victory)
        self.assertIsNone(scene.intro)
        self.assertFalse(scene.game_menu.hall_page.editing)
        self.assertEqual(scene.game_menu.hall_page.speed.result.stats.ticks, 9442)

    def test_from_the_roof_via_room_three_life_enhancement_to_victory(self):
        from pop2.potions import potion_kind
        from tests.test_temple_shadow_routes import duel
        from tools import audit_temple_routes as audit

        harness = audit.Harness(14, peaceful=False)
        self.addCleanup(harness.close)
        harness.number = 14
        scene, combat = harness.scene, harness.scene.combat
        player = combat.player
        # Carry the Flame and ten hearts from the preceding level.
        scene.sequence_state.sequence_mode = 13
        player.life = player.max_life = 10
        combat.rng = Random(16)
        self.assertTrue(audit.settle(harness, 300))
        self.assertEqual((scene.room_id, player.row), (0, 1))
        flasks = scene.game.caverns.potions.tiles
        self.assertNotIn((RECOVERY_ROOM, 26), flasks)

        self.play_moves(harness, ROOF_ROUTE + RECOVERY_DESCENT)
        self.assertEqual((scene.room_id, player.row), (RECOVERY_ROOM, 2))
        lower, = [copy for copy in combat.active_guards() if copy.row == 2 and copy.alive]
        self.assertEqual(lower.state.actor_type, 2)
        # Tap on ready poses so refused swings do not hold the copy back.
        duel(harness, ready_attacks=True)
        self.assertFalse(lower.alive)
        harness.tick(10)
        kind, foreground = flasks[RECOVERY_ROOM, 26]
        self.assertEqual((kind, potion_kind(foreground)), (10, 2))
        self.play_moves(harness, ('down', 'stepL'))
        self.assertEqual((player.life, player.max_life), (9, 10))
        self.play_moves(harness, ('drink',))
        self.assertEqual((player.life, player.max_life), (11, 11))
        self.assertEqual(flasks[RECOVERY_ROOM, 26], (1, 0))

        self.play_moves(harness, ('runL11', 'runL5', 'tapR'))
        # Continue from the second hang, where the copy on the middle floor attacks.
        audit.play(harness, climb_keys(54))
        self.assertTrue(scene.ledge_hanging)
        self.assertEqual((scene.room_id, player.row), (RECOVERY_ROOM, 1))
        upper, = [copy for copy in combat.active_guards() if copy.row == 1 and copy.alive]
        duel(harness, ready_attacks=True)
        self.assertFalse(upper.alive)
        self.assertEqual((player.life, player.max_life), (9, 11))
        self.play_moves(harness, RECOVERY_CLIMB)
        self.assertEqual((scene.room_id, player.row), (3, 1))

        # This seed's first crystal copy faces right. Strike from a step away.
        self.play_to_palace(harness, first_crystal_approach='stepR')
        # The lower flask was picked up on the climb. The upper one restores
        # the last lost heart before the jump to Jaffar's side of the palace.
        self.assertEqual((player.life, player.max_life), (10, 11))
        self.play_moves(harness, ('runL5', 'drink', 'runR8', 'stepR'))
        self.assertEqual((player.life, player.max_life), (11, 11))
        self.finish_in_palace(harness)

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                            ('tower.json', 'final_spell.json', 'happy.json', 'intro.json', 'audio/manifest.json')),
                         'Imported campaign scenes and audio required')
    def test_from_the_temple_exit_through_victory_and_back_to_the_introduction(self):
        from pop2.audio import AudioEngine
        from pop2.hall_history import read_history
        from pop2.hall_of_fame import Entry, history_path, load_hall, save_hall
        from tests.test_temple_routes import LEVEL_13_HOSTILE, blades_exported
        from tools import audit_temple_routes as audit

        if not blades_exported(13):
            self.skipTest('Imported Temple assets required for the level-13 approach')
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        hall_file = Path(directory.name) / 'hall.json'
        env = patch.dict(os.environ, SDL_AUDIODRIVER='dummy')
        env.start()
        self.addCleanup(env.stop)
        hall_path = patch('pop2.hall_of_fame.HALL_PATH', hall_file)
        hall_path.start()
        self.addCleanup(hall_path.stop)
        save_hall([Entry('Previous', 50), Entry('Last', 4)], hall_file)

        reached, _, harness = audit.replay(13, LEVEL_13_HOSTILE[:-1], draw=False,
                                           peaceful=False, life=12)
        self.addCleanup(harness.close)
        scene = harness.scene
        scene.with_intro = True  # The normal launcher enables the presentation.
        # Scene updates and window pause transitions use one gameplay clock.
        window_clock = patch('pop2.window_controls.time', harness.clock)
        window_clock.start()
        self.addCleanup(window_clock.stop)
        self.assertFalse(reached)
        self.assertEqual(scene.sequence_state.sequence_mode, 13)
        # A campaign entering this approach can be wounded and have a
        # partially used clock. Stage those fields at the start of the test.
        scene.combat.player.life = 11
        story = scene.game.story
        story.minutes, story.tree_stage = 37, 3
        scene.audio = audio = AudioEngine()
        self.addCleanup(audio.close)
        self.assertIsNotNone(audio.playback)
        audio.configure_level(scene.game.level.data)
        audit.play(harness, audit.MACROS[LEVEL_13_HOSTILE[-1]])
        audit.release_all(harness)

        for _ in range(30):
            harness.tick()
            if scene.game.exit is not None:
                break
        self.assertIsNotNone(scene.game.exit)
        self.assertEqual((scene.room_id + 1, scene.sequence_state.source_sequence_id,
                          scene.sequence_state.sequence_mode), (32, 70, 13))
        self.assertEqual((scene.combat.player.life, scene.combat.player.max_life), (11, 12))
        self.assertEqual((scene.game.exit.song, audio.current_music, audio.music_busy), (187, 187, True))
        exit_clock = story.minutes, story.frames_remaining
        campaign = scene.game.campaign
        temple_time = campaign.total.ticks
        self.assertGreater(temple_time, 0)
        request = scene.game.exit
        harness.tick()
        self.assertIs(scene.game.exit, request)
        self.assertIsNone(scene.intro)
        deadline = time.monotonic() + 30
        while scene.intro is None and time.monotonic() < deadline:
            time.sleep(0.025)
            harness.tick()
        self.assertEqual(getattr(scene.intro, 'program_kind', None), 'tower')
        for _ in range(400):
            harness.tick()
            if scene.game.level.number == 14:
                break
        self.assertEqual(scene.game.level.number, 14)
        self.assertIs(scene.game.story, story)
        self.assertEqual((story.minutes, story.frames_remaining), exit_clock)
        self.assertIs(scene.game.campaign, campaign)
        self.assertEqual(campaign.total.ticks, temple_time)
        self.assertEqual((scene.sequence_state.actor_type, scene.sequence_state.sequence_mode,
                          scene.combat.player.life, scene.combat.player.max_life), (0, 13, 12, 12))
        scene.combat.rng = Random(1)

        self.play_final_level(harness)
        self.assertGreater(story.minutes, 0)
        finish_time = campaign.total.ticks
        self.assertGreater(finish_time, temple_time)
        self.assertEqual(campaign.levels[14].ticks, finish_time - temple_time)
        minutes = story.minutes
        for _ in range(1200):
            harness.tick()
            if scene.game_menu is not None:
                break
        self.assertEqual(getattr(scene.game_menu, 'page', None), 'hall')
        # The route runs without drawing. Restore the actual renderer for
        # the name field, confirmation and result over the waiting intro.
        scene.render = harness.real_render
        scene.render()
        self.assertEqual(scene.menu_frame[0], 'temple')
        self.assertIs(scene.last_victory.campaign, campaign)
        self.assertEqual(scene.last_victory.campaign.total.ticks, finish_time)
        self.assertEqual((scene.last_victory.minutes, scene.last_victory.frames_remaining),
                         (minutes, story.frames_remaining))
        self.assertEqual(scene.game.campaign.total.ticks, 0)
        page = scene.game_menu.hall_page
        self.assertEqual(page.rows()[1], ('', minutes, True))
        self.assertEqual(scene.input_context(), 'text')

        def tap(keysym, char):
            key = SimpleNamespace(keysym=keysym, char=char, state=0)
            scene.dev_key_press(key)
            scene.dev_key_release(key)

        for char in 'Kid':
            tap(char, char)
        tap('Return', '\r')
        self.assertTrue(page.confirming)
        tap('Return', '\r')
        self.assertEqual(load_hall(hall_file), [Entry('Previous', 50), Entry('Kid', minutes), Entry('Last', 4)])
        recorded, = read_history(history_path(hall_file))
        self.assertEqual(recorded.name, 'Kid')
        self.assertEqual(recorded.victory, scene.last_victory)
        self.assertEqual(recorded.ticks, finish_time)
        self.assertFalse(recorded.ranked)  # This route starts in the temple.
        self.assertEqual(page.detail, recorded)
        self.assertEqual(scene.menu_frame[0], 'temple')
        tap('Return', '\r')
        self.assertIsNone(scene.game_menu)
        self.assertFalse(scene.paused)
        self.assertEqual((scene.game.level.number, scene.attract_stage), (1, 'intro'))
        self.assertEqual(scene.game.story.minutes, 75)
        self.assertIn('happy', scene.cutscene_collection.seen)
        self.assertIsNotNone(scene.intro)
        intro_time = scene.intro.time
        harness.tick()
        self.assertGreater(scene.intro.time, intro_time)


if __name__ == '__main__':
    unittest.main()
