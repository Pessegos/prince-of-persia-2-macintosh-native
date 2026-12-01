"""Level 14 from its first room to the happy ending, with real keys.

One hidden run with the opponents on: the descent to the spell (NIS 5),
room 4 en garde, the false Princes of native room 6, the climb into the
palace, eight turns into the shadow, a pursuit and NIS 11. The Prince
strikes three copies. The fourth shimmers away and becomes the palace's
Jaffar (9:19fa).
"""

import unittest
from unittest.mock import patch

from pop2.paths import ASSET_DIR

INSTALLED = all((ASSET_DIR / name).is_file() for name in ('Final.rsrc', 'final_level14.json'))

COPY_ROOM, LEFT_PALACE, RIGHT_PALACE = 5, 6, 7
CRYSTAL_ROUTE = ('runR5', 'climb', 'tapR', 'crystal-stab', 'sheathe', 'hopcatchR',
                 'crystal-drawstab', 'sheathe', 'runR5', 'tapL', 'runL5',
                 'crystal-drawstab', 'sheathe', 'tapL', 'climb', 'climb', 'climb')
LEFT_PALACE_ROUTE = ('hopR', 'hopcatchL', 'hopcatchR', 'stepL', 'stepL', 'hopL')
RIGHT_PALACE_ROUTE = ('leapR5', 'stepR', 'stepR', 'hopR')
KEYBOARD_ROUTE = (('crawlL', 'descendL', 'stepL', 'leapR5', 'runR5', 'runR5', 'hopcatchR')
                  + CRYSTAL_ROUTE + LEFT_PALACE_ROUTE)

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
    def test_from_the_roof_to_the_happy_ending(self):
        from tools import audit_temple_routes as audit

        seen = []

        def log(harness, name, moment):
            scene = harness.scene
            if moment == 'end':
                bank = scene.combat.room_encounters.get(COPY_ROOM, ([], []))[0]
                seen.append((name, scene.room_id, [figure.guard_record.cell for figure in bank]))

        with patch.object(audit, 'settle', settle_after_spell(audit)), \
                patch.dict(audit.MACROS, crystal_macros()):
            reached, trace, harness = audit.replay(14, KEYBOARD_ROUTE, draw=False, peaceful=False,
                                                   life=12, log=log)
        self.addCleanup(harness.close)
        self.assertFalse(reached)
        self.assertEqual(len(trace), len(KEYBOARD_ROUTE), trace)
        self.assertTrue(all(step[-1] for step in trace), trace)
        scene, combat = harness.scene, harness.scene.combat
        # Return from the spell into room 4, then strike the two upper
        # copies and approach the bottom one from the right.
        self.assertEqual(seen[KEYBOARD_ROUTE.index('stepL')][1], 3)
        self.assertEqual([(room, cells) for name, room, cells in seen if name.startswith('crystal-')],
                         [(COPY_ROOM, [25, 7, 14]), (COPY_ROOM, [25, 14]), (COPY_ROOM, [])])
        # The last one left room 6 as the palace's Jaffar.
        self.assertEqual(combat.room_encounters[COPY_ROOM][0], [])
        jaffar, = combat.room_encounters[RIGHT_PALACE][0]
        self.assertEqual((jaffar.row, jaffar.final_path), (0, True))
        info = harness.player()
        self.assertEqual((info['room'], info['row']), (LEFT_PALACE, 0))

        # Jump into room 8 and onto the upper landing, then leave the body.
        for name in RIGHT_PALACE_ROUTE:
            audit.play(harness, audit.MACROS[name])
            self.assertTrue(audit.settle(harness), name)
        self.assertEqual((scene.room_id, combat.player.row), (RIGHT_PALACE, 0))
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
        harness.tick(50)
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
        for _ in range(120):
            harness.tick()
            if scene.intro is not None:
                break
        self.assertFalse(jaffar.alive)
        self.assertEqual(jaffar.state.selected_sequence_id, 230)
        self.assertEqual(getattr(scene.intro, 'program_kind', None), 'happy')


if __name__ == '__main__':
    unittest.main()
