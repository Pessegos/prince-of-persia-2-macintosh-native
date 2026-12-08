"""Visible stone contacts in the optional cave and ruins ambience."""

from types import SimpleNamespace
import unittest

from PIL import Image

from pop2.ledge_grit import BREAKS, LedgeGrit, exposed_stone


class LedgeGritTests(unittest.TestCase):
    def test_strong_catches_cycle_without_light_contacts_using_up_a_pattern(self):
        for sandstone in (False, True):
            grit = LedgeGrit()
            seen = []
            for _ in range(9):
                grit.running_jump = True
                grit.loosen((42, 106, -1), 'catch', sandstone)
                seen.append(grit.last_variant)
                self.assertEqual(len(grit.breaks[-1].grains), 4)
                for kind in ('push', 'land', 'catch'):
                    grit.running_jump = False
                    grit.loosen((42, 106, 1), kind, sandstone)
                    self.assertEqual(len(grit.breaks[-1].grains), 2)
                    self.assertEqual(grit.last_variant, seen[-1])
                for _ in range(18):
                    grit.advance()
                self.assertFalse(grit.breaks)
            for i in range(0, 9, 3):
                self.assertEqual(set(seen[i:i + 3]), set(range(len(BREAKS))))
            self.assertTrue(all(a != b for a, b in zip(seen, seen[1:])))

    def test_stone_hidden_by_a_back_painting_or_a_front_object_has_no_visible_lip(self):
        ink = (117, 83, 76, 255)
        tile = Image.new('RGBA', (9, 5), ink)
        background = Image.new('RGBA', (16, 16))
        background.paste(tile, (4, 6))
        art = SimpleNamespace(stone_floor_pieces=((1, tile, (4, 6)),), background=background,
                              foreground=Image.new('RGBA', background.size))
        self.assertTrue(exposed_stone(art, 1, 12, 8))
        self.assertFalse(exposed_stone(art, 0, 12, 8))
        art.foreground.putpixel((12, 8), ink)
        self.assertFalse(exposed_stone(art, 1, 12, 8))
        art.foreground.putpixel((12, 8), (0, 0, 0, 0))
        art.background.putpixel((12, 8), (56, 44, 44, 255))
        self.assertFalse(exposed_stone(art, 1, 12, 8))
