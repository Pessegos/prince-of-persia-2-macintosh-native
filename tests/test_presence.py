import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as Record
import unittest
from unittest.mock import Mock, patch

from pop2 import presence
from pop2.hall_of_fame import HallOfFamePage, record_finish
from pop2.paths import ASSET_DIR
from pop2.rebirth import DeathState
from pop2.story_progress import StoryProgress


def live_scene():
    game = Record(level=Record(number=1), story=StoryProgress(), room_id=0,
                  combat=None, death=DeathState(), complete=False)
    return Record(game=game, root=Mock(), discord_presence='off',
                  game_menu=None, dev_menu=None, copy_challenge=None, demo=None,
                  paused=False, cutscene_replay=None, intro=None, attract_stage=None)


class ApplicationIconTests(unittest.TestCase):
    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in ('Prince.rsrc', 'Rooftops.rsrc')),
                         'Imported level 1 resources required')
    def test_icon_keeps_the_macintosh_sky_and_fits_a_circle(self):
        import numpy as np
        from PIL import Image
        from pop2.render_opening import rooftop_scene_data
        from tools.build_discord_icon import build_discord_icon

        with TemporaryDirectory() as folder:
            path = build_discord_icon(Path(folder) / 'icon.png')
            with Image.open(path) as image:
                self.assertEqual((image.format, image.mode, image.size), ('PNG', 'RGB', (1024, 1024)))
                pixels = np.asarray(image)

        # Compare with the raw strips. The middle tile covers the upper
        # eight rows of the lowest tile in the room's back-to-front draw.
        _, shapes, _ = rooftop_scene_data()
        strip = np.vstack([np.asarray(shapes[3501]), np.asarray(shapes[3502]), np.asarray(shapes[3503])[8:19]])
        sky = np.tile(strip[:, :, :3], (1, 6, 1))[:, :256]
        y, x = np.where((pixels != sky.repeat(4, axis=0).repeat(4, axis=1)).any(axis=2))
        self.assertEqual((x.min(), y.min(), x.max(), y.max()), (144, 144, 879, 879))
        self.assertLess(np.hypot(abs(x - 511.5) + .5, abs(y - 511.5) + .5).max(), 512)


@unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                         ('Prince.rsrc', 'Rooftops.rsrc', 'NIS.rsrc', 'Title.rsrc', 'ending.json')),
                     'Imported rooftop and voyage assets required')
class LevelOneArtTests(unittest.TestCase):
    def test_voyage_painting_matches_the_chapter_before_the_caption(self):
        from pop2.cutscene_covers import chapter_player
        from pop2.cutscenes import CHAPTERS
        from pop2.intro import IntroAssets
        from tools.build_discord_art import voyage

        chapter = next(c for c in CHAPTERS if c.key == 'voyage')
        player = chapter_player(chapter, IntroAssets(program_name=chapter.program))
        player.advance(4.5)
        self.assertEqual(voyage().tobytes(), player.frame().crop((64, 62, 448, 292)).tobytes())

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Kid.rsrc', 'Guard.rsrc', 'attract.json')), 'Imported demo required')
    def test_jump_matches_recorded_demo_including_roof_clipping(self):
        from pop2.attract import read_attract
        from pop2.game_session import GameResources
        from pop2.playback_preview import PlaybackPreviews
        from tools.build_discord_art import action_pictures

        recording = read_attract(ASSET_DIR / 'attract.json')
        pictures = {name: (frame, crop) for key, name, frame, crop in action_pictures() if key == 'palace'}
        for name, index in (('takeoff', 407), ('leap', 408), ('close', 408), ('descent', 409)):
            with self.subTest(picture=name):
                # Give the cover renderer just one frame so it cannot advance the demo.
                demo = {'frames': [recording['frames'][index]]}
                preview = PlaybackPreviews(GameResources.load(), (), demo, 'test')
                reference = preview.room_snapshot(Record(stage='demo', index=0))
                frame, (x, y, side) = pictures[name]
                rect = x, y, x + side, y + side
                self.assertEqual(frame.crop(rect).convert('RGB').tobytes(), reference.crop(rect).tobytes())

    @unittest.skipUnless((ASSET_DIR / 'Kid.rsrc').is_file(), 'Imported Prince sprites required')
    def test_exports_keep_the_native_pixels_and_the_ship(self):
        from PIL import Image
        from pop2.render_opening import rooftop_scene_data
        from tools.build_discord_art import build_pictures, level_one_pictures

        with TemporaryDirectory() as folder:
            paths = set(build_pictures(Path(folder)))
            for area, name in (('palace', 'leap'), ('harbor', 'push')):
                selected = Path(folder) / 'selected' / f'{area}.png'
                paths.remove(selected)
                self.assertEqual(selected.read_bytes(), (Path(folder) / area / f'{name}.png').read_bytes())
            self.assertEqual({p.parent.name for p in paths}, {'palace', 'harbor'})
            for key, name, frame, (x, y, side) in level_one_pictures():
                with self.subTest(key=key, picture=name):
                    path = Path(folder) / key / f'{name}.png'
                    paths.remove(path)
                    self.assertTrue(0 <= x <= frame.width - side and 0 <= y <= frame.height - side)
                    original = frame.crop((x, y, x + side, y + side)).convert('RGB')
                    with Image.open(path) as image:
                        self.assertEqual((image.format, image.mode, image.size), ('PNG', 'RGB', (1024, 1024)))
                        native = image.resize(original.size, Image.Resampling.NEAREST)
                        self.assertEqual(native.tobytes(), original.tobytes())
            self.assertFalse(paths)
            # The hull and the cabin window come from different animation passes.
            _, shapes, _ = rooftop_scene_data()
            with Image.open(Path(folder) / 'harbor' / 'ship.png') as ship:
                native = ship.resize((360, 360), Image.Resampling.NEAREST)
                self.assertEqual(native.getpixel((168, 186)), shapes[3622].getpixel((168, 186))[:3])
                self.assertEqual(native.getpixel((90, 180)), shapes[3623].getpixel((18, 16))[:3])

    @unittest.skipUnless((ASSET_DIR / 'Kid.rsrc').is_file(), 'Imported Prince sprites required')
    def test_badge_candidates_preserve_the_symbols_inside_the_gold_rim(self):
        from PIL import Image
        from tools.build_discord_art import badge_pictures, build_badges

        with TemporaryDirectory() as folder:
            paths = {path.stem: path for path in build_badges(Path(folder))}
            self.assertEqual(set(paths), {'life', 'flame', 'play'})
            for key, sprite, scale, background in badge_pictures():
                with self.subTest(key=key), Image.open(paths[key]) as badge:
                    self.assertEqual((badge.format, badge.size), ('PNG', (1024, 1024)))
                    self.assertEqual(badge.getpixel((512, 16)), (254, 213, 132))
                    x = (1024 - sprite.width * scale) // 2
                    y = (1024 - sprite.height * scale) // 2
                    symbol = badge.crop((x, y, 1024 - x, 1024 - y))
                    original = Image.new('RGB', sprite.size, background)
                    original.paste(sprite, (0, 0), sprite)
                    self.assertEqual(symbol.resize(sprite.size, Image.Resampling.NEAREST).tobytes(),
                                     original.tobytes())


@unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                         ('Prince.rsrc', 'Kid.rsrc', 'Guard.rsrc', 'Desert.rsrc', 'Rooftops.rsrc')),
                     'Imported beach and player resources required')
class BeachArtTests(unittest.TestCase):
    @patch('pop2.discord_ipc.DiscordIPC')
    def test_selected_pictures_match_the_two_gameplay_frames_offline(self, client):
        from PIL import Image
        from tools.build_discord_art import build_beach_pictures
        from tools.replay_early_campaign import record

        with TemporaryDirectory() as folder:
            selected = Path(folder) / 'selected'
            # Keep the replay's screenshots for a direct, native-resolution comparison.
            frames = {}

            def capture(destination, *args, **kwargs):
                report = record(destination, *args, **kwargs)
                for step in (-1, 162):
                    with Image.open(destination / f'w{step:04d}.png') as frame:
                        frames[step] = frame.convert('RGB')
                return report

            with patch('tools.replay_early_campaign.record', capture):
                paths = build_beach_pictures(Path(folder))
            client.assert_not_called()
            self.assertEqual(set(paths), {selected / 'beach.png', selected / 'entrance.png'})
            for name, step, box in [('beach', -1, (135, 83, 382, 330)), ('entrance', 162, (1, 7, 278, 284))]:
                with self.subTest(name=name), Image.open(selected / f'{name}.png') as image:
                    self.assertEqual((image.format, image.mode, image.size), ('PNG', 'RGB', (1024, 1024)))
                    expected = frames[step].crop(box)
                    self.assertEqual(image.resize(expected.size, Image.Resampling.NEAREST).tobytes(),
                                     expected.tobytes())


class ReplayArtTests(unittest.TestCase):
    def check_selected(self, build, expected, subfolder='selected'):
        from hashlib import sha256
        from PIL import Image

        # Native RGB from the approved previews, independent of PNG compression.
        with TemporaryDirectory() as folder, patch('pop2.discord_ipc.DiscordIPC') as client:
            paths = list(build(Path(folder)))
            client.assert_not_called()
            self.assertEqual(paths, [Path(folder) / subfolder / f'{key}.png' for key in expected])
            for path in paths:
                side, digest = expected[path.stem]
                with self.subTest(picture=path.stem), Image.open(path) as image:
                    self.assertEqual((image.format, image.mode, image.size), ('PNG', 'RGB', (1024, 1024)))
                    native = image.resize((side, side), Image.Resampling.NEAREST)
                    self.assertEqual(sha256(native.tobytes()).hexdigest(), digest)

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('NIS.rsrc', 'NISTree.rsrc', 'Kid.rsrc', 'Prince.rsrc', 'Final.rsrc',
                              *(c.program for c in presence.CHAPTERS), *(f'tree-{i}.json' for i in range(1, 10)))),
                         'Imported cutscenes and tree reminders required')
    def test_story_exports_keep_the_native_frames_and_leave_the_existing_horse_alone(self):
        from tools.build_discord_art import build_story_pictures

        self.check_selected(build_story_pictures, {
            'story_opening': (230, 'deb9c5584b63181ff853a138b2b5c5c88186b97be055db147f5e1d44ce2b703f'),
            'story_opening_titles': (384, '84092cde722057171a38eb470f39ed06340b9eefb983802d3017562e2c13e761'),
            'story_opening_story': (230, 'b647429801d38c66489538698d395534277a8cac6d6d598b6f09ff142afef92a'),
            'story_voyage': (230, 'c812714e4a3fbeec25279ec721cb60c4fa7961ade460107a23b0670fae9118f5'),
            'story_discovery': (230, 'f497d10adb4e008986b6818a404ccf2033694f819cdce9f8d5299ccc2e3f6a89'),
            'story_carpet': (232, 'ea8056c0e5a237aadd8ee06653ce53c0eda6050cba8d893dd4b27fdd98275bde'),
            'story_vision': (236, '7109de1807296b5e44e9f5379e3b754360015363da017797edb34810bc2bbf76'),
            'story_tower': (218, '718b9a6b5f583be83f5a43fdeb09b8026b5a7ea10b943c09cd496a3ea8d22c03'),
            'story_spell': (384, '5f43cd3ee41938b401d5aecee7f8054649b5769e0f8508fefe18d5331b2bfe28'),
            'story_happy': (274, '3a84c0513290236fa8f2e737b2d31607646c2a62cf49811199118b4df822ae77'),
            'story_tree1': (230, '4cefebebf1666675df9f0bc3a6bbfd9b12369b5a3f20bc40f90493d66c5981c3'),
            'story_tree2': (230, '3d44146b25a4107caac500f297216b66c757d9c5d78439c1246b9e272516b7f3'),
            'story_tree3': (230, 'd70042c50ffe0eb52728f8537e77b79c1effcd264eb659c4f9096abcce1bcbff'),
            'story_tree4': (230, '9768b041ca8654aa6b3cf69e0a6e92329909cd0972387225329798968615f537'),
            'story_tree5': (230, '89416b67766f935b69c15d57371e1dbb051b74535c70a32647bcf22bc463165e'),
            'story_tree6': (230, '1d0b0ae64cea5b1c85c46867e188e67b3f7a33aa3e0cce287fc01cfb63a6bc85'),
            'story_tree7': (230, 'daa9e5b7d4d8bce350a8d2bf665988d1b58d633ed836c73e82985ee9a5788131'),
            'story_tree8': (230, 'fcf00795813f00f4beccdda5cc849f4ecde563ee7898dcb8060fe1a3b3649d44'),
            'story_tree9': (230, '91e69f1d814721d8735fb271a23ebe026bd34936245fec33c163f1008ead3259'),
        }, subfolder='story')

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Prince.rsrc', 'Kid.rsrc', 'Rooftops.rsrc', 'Caverns.rsrc', 'Skeleton.rsrc')),
                         'Imported cavern, player and skeleton resources required')
    def test_selected_cavern_frames_include_the_approved_torch_and_bridge_phases(self):
        from tools.build_discord_art import build_cavern_pictures

        self.check_selected(build_cavern_pictures, {
            'caverns_lava': (161, 'db1bd94023b60e4c6b67e50f0513199c39b9c982714ea76d97cdd74aa07d5fcf'),
            'caverns_flight': (180, 'f96b8145593a57908c9184ff85ad815a7f0814d4910b74443d8339fa5e154377'),
            'caverns_duel': (197, '22defe7ae2458d9c9cbc403474a386a9c2c184efcc5322a40dfe3b31c34f2183'),
        })

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Prince.rsrc', 'Kid.rsrc', 'Rooftops.rsrc', 'Ruins.rsrc', 'Head.rsrc',
                              'ruins_level6.json', 'ruins_level7.json', 'ruins_level8.json', 'throne.json')),
                         'Imported ruins, player and throne scene required')
    def test_selected_ruins_frames_include_the_ledge_flying_head_and_sword(self):
        from tools.build_discord_art import build_ruins_pictures

        self.check_selected(build_ruins_pictures, {
            'ruins_ledge': (212, '00b0b558dd0028f45124e93a0677ccb984d1c735ff4a974bd722f63c4c43522d'),
            'ruins_head': (193, '6c74dd6cc32e41eac79c723b6ce4b1f74f4f795f09ca6a028a57a1e103e74531'),
            'ruins_sword': (151, '239322ee8df21009b568ff51397a461269f05265624a2cbf725c69c3e515238d'),
        })

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Prince.rsrc', 'Kid.rsrc', 'Rooftops.rsrc', 'Ruins.rsrc', 'Head.rsrc',
                              'ruins_level9.json', 'Horse.rsrc', 'temple.json')),
                         'Imported level 9 and horse scene required')
    def test_selected_level_nine_pictures_match_both_routes_and_the_ride(self):
        from tools.build_discord_art import build_level_nine_pictures

        self.check_selected(build_level_nine_pictures, {
            'ruins_columns': (175, '7737fe35bb5d1fdc61c7fb3dbfd0cc04d69053edc35220aea58239718b334d18'),
            'story_horse': (205, '5eb76dbc21e822a1e5fcb606139dbf7cb3325b5897e18367385119a7ac2dc5c3'),
            'desert_dunes': (220, 'd760c79809c4729ce64c937091db281c2bb8b821eeb8f0d60820639d5db4fd92'),
        })

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Prince.rsrc', 'Kid.rsrc', 'Rooftops.rsrc', 'Temple.rsrc', 'Birdhead.rsrc',
                              'FlameSword.rsrc', 'temple_level10.json', 'temple_level11.json',
                              'temple_level12.json', 'temple_level13.json')),
                         'Imported Temple, player and opponent resources required')
    def test_selected_temple_frames_match_both_encounters_and_both_upward_glances(self):
        from tools.build_discord_art import build_temple_pictures

        self.check_selected(build_temple_pictures, {
            'temple_gaze': (235, '1202335c0c0ae136801611578f659d38f76228b6b6590fdb181b04550d5c0a78'),
            'temple_pair': (270, '5be91027ecc6c370c6b531ad4d1a158c22ac2d328d781beb64068a741428b029'),
            'temple_parry': (142, '5570e6e175a97ebaca85b733a82a93d79e63cb915655cf4184fd70d7655a9e1f'),
            'temple_inscription': (617, '2a7f52f9abca9fb7c26fe8c73197eecb8cd97cea3a42146286f94df7a5a1c04c'),
        })

    @unittest.skipUnless(all((ASSET_DIR / name).is_file() for name in
                             ('Prince.rsrc', 'Kid.rsrc', 'Rooftops.rsrc', 'Final.rsrc',
                              'final_level14.json', 'final_spell.json', 'NIS.rsrc')),
                         'Imported Tower, player and spell scene required')
    def test_selected_tower_frames_match_all_five_areas(self):
        from tools.build_discord_art import build_tower_pictures

        self.check_selected(build_tower_pictures, {
            'tower_summit': (270, '56c5af2f5d1cc83aa8079b0c8552bc22e6bf2fe2d476136ce16be192c6981987'),
            'tower_fangs': (208, '8fde49f9b7ff7ae4eac32114a824f1455be3408912349ef9d6c6a5d5d4ff7d6b'),
            'tower_queen': (322, 'cda0f4b1820e590ce9061abf90aee1138fe70656e4b4b413acf5670fed32a5b7'),
            'tower_mirror': (144, 'fddf6aca9c4fe243716972ecfe3c0afa95303f03aa2434114953491c560927c9'),
            'tower_shadow': (261, '08232b983899eca50d2d38999a3255b22e11f93875962535fbf93b0ede90ea20'),
        })


class CardTests(unittest.TestCase):
    def setUp(self):
        self.scene = live_scene()
        self.game = self.scene.game

    def test_basic_and_unregistered_covers_use_the_port_icon(self):
        from pop2.discord_ipc import APPLICATION_ID

        icon = (f'https://cdn.discordapp.com/app-icons/{APPLICATION_ID}/'
                '214e6020cd737e7eda0fd4a164927e03.png?size=1024')
        basic = presence.activity('basic', None, 123)
        self.assertEqual(basic['assets'], {'large_image': icon, 'large_text': 'Macintosh Native'})
        self.scene.game_menu = Record(page='options')
        menu = presence.activity('detailed', presence.scene_card(self.scene), 123)
        self.assertEqual(menu['assets']['large_image'], icon)
        self.assertEqual(menu['assets']['small_image'], 'pause')
        self.assertEqual(presence.large_image('unknown'), icon)

    def test_status_export_matches_all_small_image_keys(self):
        from tools.build_discord_art import build_status_icons

        keys = {'duel', 'pause', 'gallery', 'skull', 'film', 'crown', *(f'tree{i}' for i in range(8))}
        self.assertFalse(keys & presence.APP_ART)
        sources = Path(__file__).resolve().parents[1] / 'docs' / 'discord'
        with TemporaryDirectory() as folder:
            paths = list(build_status_icons(Path(folder)))
            self.assertCountEqual([path.name for path in paths], [f'{key}.png' for key in keys])
            for path in paths:
                self.assertEqual(path.read_bytes(), (sources / path.name).read_bytes())
                card = presence.Card('Story', 'Paused', 'cover', path.stem)
                self.assertEqual(presence.activity('detailed', card, 123)['assets']['small_image'], path.stem)

    def test_application_keys_and_public_picture_inventory(self):
        from PIL import Image

        covers = {presence.area(level, room)[2] for level in range(1, 15) for room in range(32)}
        badges = {'duel', 'pause', 'gallery', 'skull', 'film', 'crown'}
        self.assertEqual(presence.APP_ART, {'palace', 'harbor', 'beach', 'entrance',
                                           'caverns_lava', 'caverns_flight', 'caverns_duel',
                                           'ruins_ledge', 'ruins_head', 'ruins_sword', 'ruins_columns',
                                           'desert_dunes', 'story_horse', 'temple_gaze', 'temple_pair',
                                           'temple_parry', 'temple_inscription', 'tower_summit', 'tower_fangs',
                                           'tower_queen', 'tower_mirror', 'tower_shadow',
                                           'story_opening', 'story_opening_titles', 'story_opening_story',
                                           'story_voyage', 'story_discovery', 'story_carpet', 'story_vision',
                                           'story_tower', 'story_spell', 'story_happy',
                                           *(f'story_tree{i}' for i in range(1, 10))})
        self.assertLessEqual(presence.APP_ART, covers | set(presence.CHAPTER_ART.values())
                             | set(presence.TREE_ART.values()))
        # Original studies remain in the gallery.
        pictures = (covers - presence.APP_ART) | badges | {f'tree{stage}' for stage in range(8)}
        pictures |= {'cover', 'turban', 'palace', 'harbor', 'beach', 'caverns', 'ruins', 'desert', 'temple',
                     'web', 'chess', 'crystals', 'stairs'}
        directory = Path(__file__).resolve().parents[1] / 'docs' / 'discord'
        self.assertEqual(pictures, {path.stem for path in directory.glob('*.png')})
        for key in pictures:
            with self.subTest(picture=key), Image.open(directory / f'{key}.png') as picture:
                self.assertEqual(picture.size, (1024, 1024))
                picture.verify()

    def test_all_levels_and_changes_within_levels(self):
        for level, cover in enumerate(('palace', 'beach', 'caverns_lava', 'caverns_flight', 'caverns_duel',
                                       'ruins_ledge', 'ruins_head', 'ruins_sword', 'ruins_columns',
                                       'temple_gaze', 'temple_pair', 'temple_parry', 'temple_inscription',
                                       'tower_summit'), 1):
            self.game.level.number = level
            self.game.room_id = 1 if level == 2 else 0
            card = presence.scene_card(self.scene)
            self.assertTrue(card.details.startswith(f'Level {level} - '))
            self.assertEqual(card.picture, cover)
        for level, room, picture in [(1, 14, 'harbor'), (2, 0, 'entrance'), (9, 15, 'desert_dunes')]:
            self.assertEqual(presence.area(level, room)[2], picture)

    def test_tower_art_tracks_all_ten_rooms_without_revealing_the_pursuit_in_text(self):
        self.game.level.number = 14
        self.game.story.select_scene(4, 5)
        self.game.story.select_scene(13, 14)
        player = Record(sword_drawn=False, row=1)
        foe = Record(row=1, alive=True, death_registered=False, state=Record(actor_type=6))
        self.game.combat = Record(player=player, guard=foe)
        for room, key in enumerate(('tower_summit', 'tower_summit', 'tower_fangs', 'tower_queen', 'tower_queen',
                                    'tower_mirror', 'tower_shadow', 'tower_shadow', 'tower_fangs', 'tower_shadow')):
            self.game.room_id = foe.room = room
            for paused, drawn, badge, state in ((False, False, 'tree0', 'Exploring the tower'),
                                               (False, True, 'duel', 'In combat'),
                                               (True, True, 'pause', 'Game paused')):
                with self.subTest(room=room, badge=badge):
                    self.scene.paused, player.sword_drawn = paused, drawn
                    card = presence.scene_card(self.scene)
                    self.assertEqual((card.details, card.state, card.badge), ('Level 14 - The Tower', state, badge))
                    self.assertEqual(presence.activity('detailed', card, 123)['assets']['large_image'], key)

    def test_tree_reminders_are_distinct_from_the_viewer_and_the_other_story_programs(self):
        self.game.level.number = 4
        self.scene.attract_stage = 'tree'
        self.scene.intro = Record(program_kind=None)
        for variant in range(1, 9):
            self.scene.tree_variant = variant
            self.game.story.minutes = 75 if variant == 1 else 72 - 9 * (variant - 1)
            self.assertEqual(self.game.story.select_scene(4, 4), 19 + variant)
            self.scene.paused = False
            card = presence.scene_card(self.scene)
            self.assertEqual((card.details, card.state), ('Story', 'Watching the tree wither'))
            assets = presence.activity('detailed', card, 123)['assets']
            self.assertEqual(assets['large_image'], f'story_tree{variant}')
            self.assertEqual((assets['small_image'], assets['small_text']), ('film', self.game.story.message_text()))
            self.scene.paused = True
            paused = presence.scene_card(self.scene)
            self.assertEqual((paused.state, paused.badge, paused.hint), ('Paused', 'pause', ''))
            self.assertEqual(paused.picture, card.picture)
            self.scene.paused = False
            self.scene.intro = None
            play = presence.activity('detailed', presence.scene_card(self.scene), 123)['assets']
            self.assertEqual((play['large_image'], play['small_image']), ('caverns_flight', f'tree{variant - 1}'))
            self.scene.intro = Record(program_kind=None)
        self.scene.paused = False
        self.game.story.minutes = 1
        self.assertEqual(presence.scene_card(self.scene).hint, 'Last minute')
        self.scene.tree_variant = None
        for kind, title in [('carpet', 'The Magic Carpet'), ('throne', "The Mother's Vision"),
                            ('temple', 'The Statue Awakens'), ('tower', 'The Flight Home'),
                            ('final_spell', 'The Final Battle')]:
            self.scene.intro.program_kind = kind
            card = presence.scene_card(self.scene)
            self.assertEqual((card.state, card.badge), (f'Watching {title}', 'film'))

    def test_time_expiry_is_not_a_tree_reminder(self):
        self.scene.intro = Record(program_kind=None)
        self.scene.attract_stage, self.scene.tree_variant = 'tree', 9
        card = presence.scene_card(self.scene)
        self.assertEqual((card.details, card.picture, card.badge), ('Time has expired', 'story_tree9', 'skull'))
        self.assertEqual(presence.large_image(card.picture), 'story_tree9')

    def test_exploration_before_first_tree_sends_only_the_area_picture(self):
        for level, room, picture in ((1, 0, 'palace'), (1, 18, 'harbor'), (2, 1, 'beach'),
                                     (2, 2, 'beach'), (2, 0, 'entrance'),
                                     (3, 0, 'caverns_lava'), (4, 0, 'caverns_flight')):
            with self.subTest(level=level, room=room):
                self.game.level.number, self.game.room_id = level, room
                card = presence.scene_card(self.scene)
                self.assertEqual((card.badge, card.hint), ('', ''))
                payload = presence.activity('detailed', card, 123)
                self.assertEqual(payload['assets'], {'large_image': picture, 'large_text': 'Macintosh Native'})
                self.assertTrue(payload['details'].startswith(f'Level {level} - '))
                self.assertTrue(payload['state'])

    def test_cave_entrance_belongs_to_the_beach_even_when_paused(self):
        self.game.level.number = 2
        self.assertEqual(presence.scene_card(self.scene),
                         presence.Card('Level 2 - The Beach', 'At the cave entrance', 'entrance'))
        self.scene.paused = True
        paused = presence.activity('detailed', presence.scene_card(self.scene), 123)
        self.assertEqual(paused['assets']['large_image'], 'entrance')
        self.assertEqual(paused['assets']['small_image'], 'pause')
        self.scene.paused = False
        self.game.room_id = 1
        self.assertEqual(presence.scene_card(self.scene),
                         presence.Card('Level 2 - The Beach', 'Exploring the shore', 'beach'))

    def test_level_pictures_are_independent_of_the_status_badge(self):
        player = Record(sword_drawn=False, row=1)
        foe = Record(room=0, row=1, alive=True, death_registered=False, state=Record())
        self.game.combat = Record(player=player, guard=foe)
        for level, picture, name, actor in (
            (3, 'caverns_lava', 'The Caverns', 4),
            (4, 'caverns_flight', 'The Caverns', 4),
            (5, 'caverns_duel', 'The Caverns', 4),
            (6, 'ruins_ledge', 'The Ruins', 7),
            (7, 'ruins_head', 'The Ruins', 7),
            (8, 'ruins_sword', 'The Ruins', 7),
            (10, 'temple_gaze', 'The Temple', 2),
            (11, 'temple_pair', 'The Temple', 2),
            (12, 'temple_parry', 'The Temple', 10),
            (13, 'temple_inscription', 'The Temple', 2),
        ):
            foe.state.actor_type = actor
            self.game.level.number = level
            self.game.story.select_scene(level - 1, level)
            normal = 'tree0' if level >= 5 else ''
            for room in range(32):
                self.assertEqual(presence.area(level, room)[2], picture)
            for paused, drawn, badge in [(False, False, normal), (False, True, 'duel'),
                                         (True, True, 'pause'), (False, False, normal)]:
                with self.subTest(level=level, badge=badge):
                    self.scene.paused, player.sword_drawn = paused, drawn
                    payload = presence.activity('detailed', presence.scene_card(self.scene), 123)
                    self.assertEqual(payload['details'], f'Level {level} - {name}')
                    self.assertEqual(payload['assets']['large_image'], picture)
                    self.assertEqual(payload['assets'].get('small_image'), badge or None)
                    if name == 'The Temple' and badge == 'duel':
                        expected = 'Facing a flaming sword' if level == 12 else 'Fighting a guard'
                        self.assertEqual(payload['state'], expected)

    def test_level_nine_on_foot_tracks_the_horse_statue_dunes_and_return(self):
        self.game.level.number = 9
        self.game.story.select_scene(4, 5)
        for room in (7, 1, 10, 11, 12, 13, 14, 15, 1, 7):
            self.game.room_id = room
            name, key = ('The Ruins', 'ruins_columns') if room == 7 else ('The Desert', 'desert_dunes')
            for paused in (False, True):
                self.scene.paused = paused
                card = presence.scene_card(self.scene)
                self.assertEqual(card.details, f'Level 9 - {name}')
                self.assertEqual(card.badge, 'pause' if paused else 'tree0')
                self.assertEqual(presence.activity('detailed', card, 123)['assets']['large_image'], key)

    def test_horse_leap_and_replay_use_the_ride_picture_only_for_that_chapter(self):
        self.game.level.number, self.game.room_id = 9, 7
        self.assertEqual(presence.scene_card(self.scene).picture, 'ruins_columns')
        self.scene.attract_stage = 'tree'
        self.scene.intro = Record(program_kind='temple')
        for viewer in (False, True):
            for paused in (False, True):
                self.scene.paused = paused
                self.scene.cutscene_replay = Record(chapter=Record(key='horse'), paused=paused) if viewer else None
                card = presence.scene_card(self.scene)
                self.assertEqual(card.details, 'Cutscene Viewer' if viewer else 'Story')
                self.assertEqual(card.state, 'Paused' if paused else 'Watching The Statue Awakens')
                self.assertEqual(card.badge, 'pause' if paused else 'film')
                self.assertEqual(presence.activity('detailed', card, 123)['assets']['large_image'], 'story_horse')
                self.assertEqual(presence.activity('basic', card, 123)['assets']['large_image'],
                                 presence.large_image('cover'))
        self.scene.cutscene_replay.chapter.key = 'tower'
        self.assertEqual(presence.scene_card(self.scene).picture, 'story_tower')
        self.scene.cutscene_replay = self.scene.intro = self.scene.attract_stage = None
        self.game.level.number = 10
        self.assertEqual(presence.scene_card(self.scene).picture, 'temple_gaze')

    def test_viewer_and_campaign_share_chapter_pictures_even_when_paused(self):
        stages = {'voyage': 'ending', 'discovery': 'discovery'}
        for chapter in presence.CHAPTERS:
            for paused in (False, True):
                with self.subTest(key=chapter.key, paused=paused):
                    self.scene.paused = paused
                    self.scene.tree_variant = 1 if chapter.key == 'tree1' else None
                    self.scene.cutscene_replay = Record(chapter=chapter, paused=paused)
                    replay = presence.scene_card(self.scene)
                    self.assertEqual(replay.badge, 'pause' if paused else 'film')
                    if chapter.key == 'tree1' and not paused:
                        self.assertEqual(replay.state, "Watching The Mother's Warning")
                    self.scene.cutscene_replay = None
                    if chapter.key.startswith('opening'):
                        self.scene.attract_stage = 'intro'
                        self.scene.intro = Record(program_kind=None, operations=[
                            {'op': 'title'}, {'op': 'fill'}, {'op': 'sound', 'args': [0, 0]},
                            {'op': 'text', 'args': [0, 1]}], position={
                                'opening': 0, 'opening_titles': 1, 'opening_story': 2}[chapter.key])
                    else:
                        stage = stages.get(chapter.key, 'tree')
                        self.scene.attract_stage = stage
                        self.scene.intro = Record(program_kind=chapter.program.removesuffix('.json')
                                                  if stage == 'tree' else None)
                    for card in (replay, presence.scene_card(self.scene)):
                        self.assertEqual(presence.activity('detailed', card, 123)['assets']['large_image'],
                                         f'story_{chapter.key}')
                        self.assertEqual(presence.activity('basic', card, 123), presence.activity('basic', None, 123))

    def test_tree_shows_campaign_stage_and_no_running_seconds(self):
        self.game.story.select_scene(4, 5)
        for phase in range(8):
            self.game.story.tree_stage = phase
            self.game.story.minutes = 75 - phase * 9
            card = presence.scene_card(self.scene)
            self.assertEqual(card.badge, f'tree{phase}')
            self.assertEqual(card.hint, self.game.story.message_text())
        self.game.story.minutes = 1
        self.assertEqual(presence.scene_card(self.scene).hint, 'Last minute')

    def test_crown_for_completion_and_browsing_the_hall_of_fame(self):
        self.game.complete = True
        card = presence.scene_card(self.scene)
        self.assertEqual((card.state, card.badge), ('Level complete', 'crown'))
        self.game.complete = False
        self.scene.game_menu = Record(page='hall', hall_page=None)
        card = presence.scene_card(self.scene)
        self.assertEqual((card.details, card.badge), ('Viewing the Hall of Fame', 'crown'))

    def test_a_film_inside_a_run_keeps_the_hall_card_without_disclosing_the_chapter(self):
        for from_victory in (False, True):
            self.scene.game_menu = Record(page='hall', hall_page=Record(from_victory=from_victory))
            self.scene.cutscene_replay = None
            hall = presence.scene_card(self.scene)
            for paused in (False, True):
                self.scene.cutscene_replay = Record(chapter=Record(key='vision'), route=object(), paused=paused)
                self.assertEqual(presence.scene_card(self.scene), hall)

    def test_only_live_combat_and_registered_death(self):
        target = Record(room=0, row=1, alive=True, death_registered=False, state=Record(actor_type=4))
        self.game.combat = Record(player=Record(sword_drawn=True, row=1), guard=target)
        self.assertEqual(presence.scene_card(self.scene).state, 'Fighting a skeleton')
        target.death_registered = True
        self.assertNotEqual(presence.scene_card(self.scene).badge, 'duel')
        self.game.death.begin(4)
        self.assertEqual(presence.scene_card(self.scene).badge, 'skull')
        self.game.death.counter = 7
        self.assertEqual(presence.scene_card(self.scene).state, 'Waiting to try again')
        self.scene.paused = True
        self.assertEqual(presence.scene_card(self.scene).badge, 'pause')

    def test_the_presence_does_not_initialize_ruins_rooms(self):
        ruins = Mock()
        ruins.living.return_value = []
        self.game.combat = Record(player=Record(sword_drawn=True), guard=None, ruins=ruins)
        presence.scene_card(self.scene)
        ruins.living.assert_called_once_with(0)
        ruins.load_room.assert_not_called()

    def test_replay_precedes_its_paused_menu_and_uses_only_known_chapters(self):
        self.scene.paused = True
        self.scene.game_menu = Record(page='cutscenes')
        self.assertEqual(presence.scene_card(self.scene).details, 'Cutscene Viewer')
        replay = self.scene.cutscene_replay = Record(chapter=Record(key='opening_story'), paused=False)
        self.assertEqual(presence.scene_card(self.scene).state, 'Watching The Palace Escape')
        replay.paused = True
        self.assertEqual(presence.scene_card(self.scene).badge, 'pause')
        replay.paused = False
        replay.chapter.key = 'PRIVATE'
        self.assertNotIn('PRIVATE', repr(presence.scene_card(self.scene)))

    def test_demo_title_story_ending_and_victory_are_distinct(self):
        self.scene.demo = object()
        self.assertEqual(presence.scene_card(self.scene).details, 'Demo')
        self.scene.demo = None
        self.scene.intro = Record(program_kind=None, operations=[
            {'op': 'title'}, {'op': 'fill'}, {'op': 'sound', 'args': [0, 0]}, {'op': 'text', 'args': [0, 1]}],
            position=1)
        self.scene.attract_stage = 'intro'
        self.assertEqual(presence.scene_card(self.scene).details, 'Title screen')
        self.scene.attract_stage = 'ending'
        self.assertEqual(presence.scene_card(self.scene).state, 'Watching The Voyage')
        self.scene.intro.program_kind = 'happy'
        self.assertEqual(presence.scene_card(self.scene).badge, 'crown')
        self.assertEqual(presence.scene_card(self.scene).picture, 'story_happy')
        self.assertEqual(presence.large_image('story_happy'), 'story_happy')
        self.scene.game_menu = Record(page='hall', hall_page=HallOfFamePage(position=0, draft='PRIVATE'))
        self.assertEqual(presence.scene_card(self.scene).badge, 'crown')
        self.assertEqual(presence.scene_card(self.scene).picture, 'epilogue')

    def test_returning_to_a_saved_victory_is_distinct_from_browsing_the_same_result(self):
        from tests.test_hall_history import finish

        result = finish('PRIVATE')
        with TemporaryDirectory() as folder:
            path = Path(folder) / 'hall.json'
            record_finish(result, path)
            page = HallOfFamePage.after_victory(result.victory.minutes, path, victory=result.victory)
            self.assertIsNone(page.position)
            self.assertTrue(page.celebrating)
            self.scene.game_menu = Record(page='hall', hall_page=page)
            card = presence.scene_card(self.scene)
            self.assertEqual((card.details, card.badge), ('The Princess is saved!', 'crown'))
            self.assertNotIn('PRIVATE', repr(card))
            page = self.scene.game_menu.hall_page = HallOfFamePage.browse(path)
            page.open_detail(page.history[0])
            self.assertEqual(presence.scene_card(self.scene).details, 'Viewing the Hall of Fame')

    def test_public_payload_has_no_personal_data(self):
        for page in [*presence.MENU_STATES, 'PRIVATE']:
            self.scene.game_menu = Record(page=page, hall_page=None, name='PRIVATE', screenshot_folder='PRIVATE')
            payload = presence.activity('detailed', presence.scene_card(self.scene), 123)
            self.assertNotIn('PRIVATE', json.dumps(payload))
            self.assertEqual(payload['timestamps'], {'start': 123})
            self.assertEqual([link['label'] for link in payload['buttons']], ['Download & Play', 'View on GitHub'])
        basic = presence.activity('basic', presence.scene_card(self.scene), 123)
        self.assertEqual(set(basic), {'assets', 'buttons', 'type', 'timestamps'})
        self.assertEqual(set(basic['assets']), {'large_image', 'large_text'})
        self.assertIsNone(presence.activity('off', None, 123))
        self.assertIsNone(presence.activity('unknown', None, 123))


class LifecycleTests(unittest.TestCase):
    @patch('pop2.discord_ipc.DiscordIPC')
    @patch('pop2.discord_ipc.application_id', return_value='123456789012345678')
    def test_only_running_the_game_starts_default_sharing(self, get_id, driver):
        from pop2.game_menu import GameMenu
        from pop2.preferences import Preferences
        from pop2.window_controls import WindowControls

        scene = live_scene()
        scene.discord_presence = Preferences().discord_presence
        self.assertEqual(scene.discord_presence, 'detailed')
        self.assertEqual(GameMenu(page='options').discord_presence, scene.discord_presence)
        scene.presence = presence.Presence(scene)
        self.addCleanup(scene.presence.stop)
        scene.exit_game = Mock()
        get_id.assert_not_called()
        scene.root.after.assert_not_called()
        WindowControls.run(scene)
        scene.root.protocol.assert_called_once_with('WM_DELETE_WINDOW', scene.exit_game)
        scene.exit_game.assert_not_called()
        scene.root.mainloop.assert_called_once_with()
        driver.return_value.start.assert_called_once()
        card = driver.return_value.start.call_args.args[0]
        self.assertEqual(card['details'], 'Level 1 - The Palace')
        self.assertEqual(card['assets']['large_image'], 'palace')

    @patch('pop2.discord_ipc.DiscordIPC')
    def test_leaving_pause_and_combat_restores_the_current_exploration_badge(self, driver):
        scene = live_scene()
        scene.discord_presence = 'detailed'
        scene.game.level.number = 4
        player = Record(sword_drawn=False, row=1)
        target = Record(room=0, row=1, alive=True, death_registered=False, state=Record(actor_type=4))
        scene.game.combat = Record(player=player, guard=target)
        with patch('pop2.discord_ipc.application_id', return_value='123456789012345678'):
            instance = presence.Presence(scene)
            instance.configure()
        self.addCleanup(instance.stop)

        def check(badge, text):
            instance.sample()
            instance.sample()
            assets = driver.return_value.latest['assets']
            self.assertEqual(assets['large_image'], 'caverns_flight')
            if badge:
                self.assertEqual(assets['small_image'], badge)
                self.assertEqual(assets['small_text'], text)
            else:
                self.assertNotIn('small_image', assets)
                self.assertNotIn('small_text', assets)

        # A level-four restart can start the clock without changing rooms.
        for started in (False, True):
            if started:
                scene.game.story.select_scene(4, 4)
                check('tree0', '75 Minutes Left')
            normal = ('tree0', '75 Minutes Left') if started else ('', '')
            scene.paused = True
            check('pause', 'Game paused')
            scene.paused = False
            check(*normal)
            player.sword_drawn = True
            check('duel', 'Fighting a skeleton')
            player.sword_drawn = False
            check(*normal)

    @patch('pop2.discord_ipc.DiscordIPC')
    @patch('pop2.discord_ipc.application_id', return_value='123456789012345678')
    def test_off_coalescing_privacy_and_teardown(self, get_id, driver):
        scene = live_scene()
        instance = presence.Presence(scene)
        instance.configure()
        scene.root.after.assert_not_called()
        get_id.assert_not_called()
        scene.discord_presence = 'basic'
        with patch.object(presence, 'scene_card', side_effect=AssertionError('Basic read game data')):
            instance.configure()
            instance.sample()
        client = driver.return_value
        basic = client.start.call_args.args[0]
        self.assertNotIn('details', basic)
        scene.discord_presence = 'detailed'
        instance.configure()
        self.assertIn('Level 1', client.latest['details'])
        scene.game_menu = Record(page='screenshots')
        instance.sample()
        self.assertIn('Level 1', client.latest['details'])
        instance.sample()
        self.assertEqual(client.latest['details'], 'Browsing screenshots')
        # Idle samples leave the same object in place. A reconnect still
        # needs it even when the player has been in this gallery for minutes.
        published = client.latest
        instance.sample()
        self.assertIs(client.latest, published)
        scene.discord_presence = 'basic'
        instance.configure()
        self.assertEqual(client.latest, basic)
        scene.discord_presence = 'off'
        instance.configure()
        client.stop.assert_called_once()
        scene.root.after_cancel.assert_called_once()
        self.assertIsNone(instance.client)
        scene.discord_presence = 'detailed'
        instance.configure()
        instance.on_destroy(Record(widget=object()))
        self.assertIsNotNone(instance.client)
        instance.on_destroy(Record(widget=scene.root))
        self.assertIsNone(instance.client)

    @unittest.skipUnless((ASSET_DIR / 'Prince.rsrc').is_file(), 'Imported game resources required')
    def test_real_levels_and_opening(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        scene = self.scene
        for number in range(1, 15):
            if number > 1:
                scene.load_level(number)
            card = presence.scene_card(scene)
            self.assertIn(f'Level {number} - ', card.details)
        scene.start_intro()
        self.assertIn(presence.scene_card(scene).details, ('Story', 'Title screen'))
