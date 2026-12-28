import base64
from io import BytesIO
import json
import os
from pathlib import Path
import random
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image

from pop2.game_session import GameSession
from pop2.rebirth import RebirthSnapshot
from pop2.save_game import (SaveGameError, capture, decode_preview, encode_preview,
                           read_save, write_save)
from pop2.save_slots import (ORDER_FILE, SaveBrowser, SaveSlot, list_slots, read_order, read_slot,
                             rename_quill, write_order)
from tests.test_game_session import EmptyEncounter, resources


class SaveEncounter(EmptyEncounter):
    def reset(self):
        super().reset()
        self.player.alive = True
        self.player.runtime = self.runtime


class ProgressSaveTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / 'slot-01.pop2save'
        self.resources = resources()
        native_load = GameSession.load

        def load(source, number):
            return native_load(source, number, encounter_factory=SaveEncounter)

        self.load = load
        mocked = patch('pop2.save_game.GameSession.load', side_effect=load)
        mocked.start()
        self.addCleanup(mocked.stop)

    def test_progress_restarts_level_with_full_entry_life_and_fresh_motion(self):
        game = self.load(self.resources, 1)
        game.place(18, 2, 450, 0)
        game.runtime.state.current_y = -60
        game.combat.player.max_life, game.combat.player.life = 5, 1
        value = capture(game, {'run_active': True}, True)
        self.assertNotIn('state', value)
        self.assertNotIn('controls', value)
        write_save(self.path, value)
        before = random.getstate()
        restored, metadata = read_save(self.path, self.resources)
        self.assertEqual(random.getstate(), before)
        self.assertEqual(restored.room_id, restored.level.start_room)
        entry = self.load(self.resources, 1).runtime.state
        self.assertEqual(restored.runtime.state.target_x, entry.target_x)
        self.assertEqual((restored.combat.player.life, restored.combat.player.max_life), (5, 5))
        self.assertEqual(restored.runtime.state.current_y, entry.current_y)
        self.assertIs(restored.runtime, restored.combat.player.runtime)
        self.assertTrue(metadata['copy_verified'])

    def test_checkpoint_is_reanchored_and_repeated_retry_snapshot_stays_independent(self):
        game = self.load(self.resources, 1)
        point = game.level.checkpoints[0]
        game.checkpoint = RebirthSnapshot.capture(point, game.combat)
        game.combat.player.max_life = 6
        game.place(21, 2, 480, 0, preserve_checkpoint=True)
        write_save(self.path, capture(game))
        restored, _ = read_save(self.path, self.resources)
        self.assertEqual((restored.room_id, restored.motion.row, restored.runtime.state.target_x),
                         (point.room, point.row, point.spawn_x(game.checkpoint.facing)))
        self.assertEqual(restored.combat.player.max_life, 3)
        self.assertEqual(restored.checkpoint.checkpoint, point)
        self.assertIsNot(restored.checkpoint.room_encounters, restored.combat.room_encounters)

    def test_no_checkpoint_level_always_uses_its_entry(self):
        game = self.load(self.resources, 2)
        game.place(18, 1, 480, 1)
        write_save(self.path, capture(game))
        restored, _ = read_save(self.path, self.resources)
        self.assertIsNone(restored.checkpoint)
        self.assertEqual(restored.room_id, restored.level.start_room)

    def test_wrong_originals_invalid_checkpoint_and_progress_are_rejected(self):
        original = capture(self.load(self.resources, 1))
        for field, value in (('level_sha256', 'wrong'), ('version', 999),
                             ('resume', {'checkpoint': 4, 'max_life': 3}),
                             ('resume', {'checkpoint': None, 'max_life': True}),
                             ('copy_verified', 1), ('preview', 'invalid base64'),
                             ('name', ''), ('name', 'x' * 49), ('name', 'bad\nname'),
                             ('preview_at_resume', 'yes')):
            with self.subTest(field=field, value=value):
                data = dict(original, **{field: value})
                write_save(self.path, data)
                before = random.getstate()
                with self.assertRaises(SaveGameError):
                    read_save(self.path, self.resources)
                self.assertEqual(random.getstate(), before)

    def test_cutscene_field_roundtrips_and_rejects_invalid_values(self):
        game = self.load(self.resources, 1)
        original = capture(game)
        self.assertNotIn('cutscenes', original)
        write_save(self.path, original)
        _restored, metadata = read_save(self.path, self.resources)
        self.assertTrue(metadata['cutscenes_legacy'])

        chapters = ['opening', 'opening_titles', 'opening_story', 'voyage']
        write_save(self.path, dict(original, cutscenes=chapters))
        _restored, metadata = read_save(self.path, self.resources)
        self.assertFalse(metadata['cutscenes_legacy'])
        self.assertEqual(metadata['cutscenes'], chapters)
        for invalid in (None, 'voyage', [1], ['unknown'], ['voyage', 'voyage'], ['opening'] * 20):
            with self.subTest(invalid=invalid):
                write_save(self.path, dict(original, cutscenes=invalid))
                with self.assertRaises(SaveGameError):
                    read_save(self.path, self.resources)

    def test_campaign_is_optional_and_rejects_invalid_statistics(self):
        game = self.load(self.resources, 1)
        game.campaign.advance(1, 1000 / 12)
        document = capture(game)
        write_save(self.path, document)
        self.assertEqual(read_save(self.path, self.resources)[0].campaign, game.campaign)
        data = document.pop('campaign')
        write_save(self.path, document)
        legacy, _ = read_save(self.path, self.resources)
        self.assertTrue(legacy.campaign.partial)
        self.assertEqual(legacy.campaign.total.ticks, 0)
        row = data['levels']['1']
        invalid = [None, {}, dict(data, loads=True), dict(data, partial=1),
                   dict(data, assisted='no'), dict(data, levels=[]), dict(data, levels={'15': row})]
        for bad in ([], {}, dict(row, ticks=-1), dict(row, ticks=1.5), dict(row, ticks=2**53),
                    dict(row, deaths=True), dict(row, restarts=-1), dict(row, extra=5)):
            invalid.append(dict(data, levels={'1': bad}))
        for campaign in invalid:
            with self.subTest(campaign=campaign):
                write_save(self.path, dict(document, campaign=campaign))
                with self.assertRaises(SaveGameError):
                    read_save(self.path, self.resources)

    def test_thumbnail_has_bounded_dimensions_and_does_not_contain_hud(self):
        frame = Image.new('RGBA', (512, 384), 'red')
        frame.paste('blue', (1, 365, 511, 384))
        preview = decode_preview(encode_preview(frame))
        self.assertEqual(preview.size, (510, 365))
        self.assertEqual(preview.getcolors(), [(510 * 365, (255, 0, 0))])

    def test_preview_preserves_every_original_scene_pixel_and_legacy_previews_still_load(self):
        frame = Image.frombytes('RGB', (512, 384), random.Random(17).randbytes(512 * 384 * 3))
        expected = frame.crop((1, 0, 511, 365))
        preview = decode_preview(encode_preview(frame))
        self.assertEqual(preview.tobytes(), expected.tobytes())
        legacy = expected.resize((224, 160), Image.Resampling.NEAREST)
        output = BytesIO()
        legacy.save(output, format='PNG')
        decoded = decode_preview(base64.b64encode(output.getvalue()).decode('ascii'))
        self.assertEqual(decoded.size, (224, 160))
        self.assertEqual(decoded.tobytes(), legacy.tobytes())

    def test_preview_decoder_rejects_unbounded_or_unexpected_image_dimensions(self):
        for size in ((510, 384), (1020, 730), (223, 160), (0x1000, 1)):
            with self.subTest(size=size):
                output = BytesIO()
                Image.new('RGB', size).save(output, format='PNG')
                with self.assertRaises(SaveGameError):
                    decode_preview(base64.b64encode(output.getvalue()).decode('ascii'))
        with self.assertRaises(SaveGameError):
            decode_preview('A' * (1024 * 1024 + 1))


class SaveBrowserTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.folder = Path(self.directory.name)
        self.slots = list_slots(self.folder)

    def test_empty_directory_has_no_placeholder_slots_and_one_new_save_action(self):
        self.assertEqual(self.slots, ())
        self.assertEqual(len(SaveBrowser(self.slots, 'save').items), 0)
        self.assertEqual(SaveBrowser(self.slots, 'save').hit(350, 340), 29)
        self.assertFalse(SaveBrowser(self.slots).primary_enabled)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_selection_is_not_an_accidental_load_and_keyboard_scrolls_without_pages(self):
        slots = tuple(SaveSlot(self.folder / str(i), f'Journey {i}', True) for i in range(20))
        menu = SaveBrowser(slots)
        rect = menu.row_rect(2)
        self.assertEqual(menu.click(rect[0] + 2, rect[1] + 2), 'changed')
        self.assertEqual(menu.selected, 2)
        self.assertEqual(menu.key('Return'), 'changed')
        self.assertEqual(menu.confirmation, 'load')
        menu.key('Escape')
        menu.selected = 0
        menu.key('Up')
        self.assertEqual(menu.selected, 0)
        menu.key('Next')
        self.assertEqual(menu.selected, 5)
        self.assertGreater(menu.scroll_target, 0)
        self.assertEqual(menu.scroll, 0)
        menu.animate(1 / 60)
        self.assertGreater(menu.scroll, 0)
        self.assertLess(menu.scroll, menu.scroll_target)

    def test_load_empty_disabled_and_overwrite_delete_load_require_confirmation(self):
        menu = SaveBrowser(self.slots)
        self.assertFalse(menu.primary_enabled)
        self.assertEqual(menu.key('Return'), 'changed')
        path = self.folder / 'slot-01.pop2save'
        path.write_text(json.dumps({'format': 'pop2-macintosh-native-save', 'version': 2, 'level': 3,
                                   'resume': {'checkpoint': None, 'max_life': 4}}))
        menu.slots = list_slots(self.folder)
        for action in ('load', 'save', 'delete'):
            menu.mode = 'save' if action == 'save' else 'load'
            menu.selected = 0
            menu.focus = 26 if action == 'delete' else 27
            self.assertEqual(menu.activate(), 'changed')
            self.assertEqual(menu.confirmation, action)
            self.assertEqual(menu.focus, 30)
            self.assertEqual(menu.key('Return'), 'changed')
            self.assertIsNone(menu.confirmation)
            menu.focus = 26 if action == 'delete' else 27
            menu.activate()
            menu.key('Right')
            self.assertEqual(menu.key('Return'), 'slot_' + action)
            menu.key('Escape')

    def test_enter_confirms_clicked_save_after_pointer_leaves_row(self):
        slots = tuple(SaveSlot(self.folder / str(i), str(i), True) for i in range(20))
        for mode in ('load', 'save'):
            for key, target in (('Return', 24), ('KP_Enter', 100), ('Return', 26)):
                with self.subTest(mode=mode, key=key, target=target):
                    menu = SaveBrowser(slots, mode)
                    x, y, _, _ = menu.row_rect(1)
                    menu.click(x + 5, y + 5)
                    left, top, _, _ = menu.footer_rects[1]
                    point = {24: (menu.LIST[2] - 1, y + 5),
                             100: (x + 5, y + 5 - menu.ROW_HEIGHT),
                             26: (left + 5, top + 5)}[target]
                    menu.hover(*point)
                    self.assertEqual(menu.hovered, target)
                    menu.hover(-1, -1)
                    self.assertEqual(menu.key(key), 'changed')
                    self.assertEqual(menu.confirmation, mode)
                    self.assertIs(menu.entry, slots[1])
                    self.assertEqual(menu.focus, 30)

    def test_double_click_loads_only_a_valid_save_clicked_twice_without_dragging(self):
        slots = (
            SaveSlot(self.folder / 'first.pop2save', 'First', True),
            SaveSlot(self.folder / 'second.pop2save', 'Second', True),
            SaveSlot(self.folder / 'broken.pop2save', 'Broken', True, error='Save unavailable'),
        )
        menu = SaveBrowser(slots)

        def press(row, *, double=False):
            left, top, _, _ = menu.row_rect(row)
            point = left + 20, top + 10
            menu.begin_move(*point, double=double)
            menu.click(*point)
            return point

        self.assertIsNone(menu.end_move(press(0)))
        self.assertIsNone(menu.end_move(press(1, double=True)))
        x, y = press(1, double=True)
        menu.move_held(x, y + menu.ROW_HEIGHT)
        self.assertEqual(menu.end_move((x, y + menu.ROW_HEIGHT)), 'slot_move')
        self.assertIsNone(menu.end_move(press(2, double=True)))
        self.assertEqual(menu.end_move(press(2, double=True)), 'slot_load')
        self.assertIsNone(menu.end_move(press(1)))
        self.assertIsNone(menu.end_move(press(1, double=True)))
        menu.switch('save')
        self.assertIsNone(menu.end_move(press(0)))
        self.assertIsNone(menu.end_move(press(0, double=True)))
        self.assertIsNone(menu.confirmation)

    def test_legacy_files_and_corrupt_files_remain_visible_and_can_be_deleted(self):
        (self.folder / 'my old save.pop2save').write_text(json.dumps({
            'format': 'pop2-macintosh-native-save', 'version': 1, 'level': 1}))
        (self.folder / 'broken.pop2save').write_text('corrupt')
        slots = list_slots(self.folder)
        self.assertEqual(len(slots), 2)
        self.assertTrue(any(slot.resume == 'Legacy save' for slot in slots))
        broken = next(i for i, slot in enumerate(slots) if slot.error)
        menu = SaveBrowser(slots)
        menu.selected = broken
        self.assertFalse(menu.primary_enabled)
        menu.key('Delete')
        self.assertEqual(menu.confirmation, 'delete')

    def test_hover_never_changes_selected_slot_or_performs_file_io(self):
        menu = SaveBrowser(tuple(SaveSlot(self.folder / str(i), str(i), True) for i in range(8)))
        rect = menu.row_rect(4)
        with patch('pop2.save_slots.read_document', side_effect=AssertionError('hover IO')):
            self.assertTrue(menu.hover(rect[0] + 2, rect[1] + 2))
        self.assertEqual(menu.selected, 0)
        self.assertEqual(menu.focus, 104)

    def test_load_tab_selects_most_recent_valid_save_when_current_slot_is_empty(self):
        document = {'format': 'pop2-macintosh-native-save', 'version': 2, 'level': 3,
                    'resume': {'checkpoint': None, 'max_life': 3}}
        for index, modified in ((0, 1000), (1, 2000)):
            path = self.folder / f'save-{index}.pop2save'
            path.write_text(json.dumps(document))
            os.utime(path, (modified, modified))
        menu = SaveBrowser(list_slots(self.folder), 'save', selected=2)
        menu.switch('load')
        self.assertEqual(menu.selected, 0)
        self.assertEqual(menu.entry.path.name, 'save-1.pop2save')

    def test_new_save_requires_a_name_and_cancel_never_creates_files(self):
        menu = SaveBrowser((), 'save')
        menu.key('Return')
        self.assertEqual(menu.editing, 'create')
        menu.key('a', control=True)
        menu.key('x', char='Adventure')
        self.assertEqual(menu.draft, 'Adventure')
        menu.key('Left')
        menu.key('BackSpace', char='\b')
        self.assertEqual(menu.draft, 'Adventue')
        menu.key('Delete', char='\x7f')
        self.assertEqual(menu.draft, 'Adventu')
        menu.key('a', control=True)
        menu.key('x', char='  ')
        self.assertEqual(menu.key('Return'), 'changed')
        menu.key('Escape')
        self.assertIsNone(menu.editing)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_new_save_action_opens_name_editor_on_single_click(self):
        menu = SaveBrowser((), 'save')
        left, top, _right, _bottom = menu.FOOTER[3]
        menu.click(left + 3, top + 3)
        self.assertEqual(menu.editing, 'create')

    def test_entire_name_strip_renames_in_both_modes_without_loading_or_saving(self):
        slot = SaveSlot(self.folder / 'journey.pop2save', 'My journey', True)
        for mode in ('save', 'load'):
            for point in ((238, 273), (258, 280), (470, 291)):
                with self.subTest(mode=mode, point=point):
                    menu = SaveBrowser((slot,), mode)
                    self.assertEqual(menu.hit(*point), 25)
                    self.assertEqual(menu.click(*point), 'changed')
                    self.assertEqual(menu.editing, 'rename')
                    self.assertEqual(menu.draft, slot.name)
                    self.assertIsNone(menu.confirmation)
                    self.assertEqual(menu.focus, 32)
                    self.assertEqual(list(self.folder.iterdir()), [])

    def test_rename_is_keyboard_accessible_but_unavailable_for_empty_or_broken_saves(self):
        slot = SaveSlot(self.folder / 'journey.pop2save', 'My journey', True)
        menu = SaveBrowser((slot,))
        menu.key('Tab')
        self.assertEqual(menu.focus, 25)
        menu.key('Return')
        self.assertEqual(menu.editing, 'rename')
        menu.key('Escape')
        self.assertIsNone(menu.editing)
        for entries in ((), (SaveSlot(slot.path, 'Broken', True, error='Save unavailable'),)):
            menu = SaveBrowser(entries)
            self.assertIsNone(menu.hit(258, 280))
            menu.key('Tab')
            self.assertNotEqual(menu.focus, 25)
            menu.focus = 25
            menu.activate()
            self.assertIsNone(menu.editing)

    def test_quill_is_pixel_sharp_and_loaded_once_across_hover_and_resize(self):
        rename_quill.cache_clear()
        self.addCleanup(rename_quill.cache_clear)
        with patch('pop2.save_slots.Image.open', wraps=Image.open) as read:
            feather = rename_quill()
            self.assertGreater(feather.width, 100)
            self.assertGreater(feather.height, 100)
            self.assertEqual(set(feather.getchannel('A').tobytes()), {0, 255})
            font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=lambda value, color:
                Image.new('RGBA', (max(1, len(value)) * 7, 11), color))
            menu = SaveBrowser((SaveSlot(self.folder / 'save', 'My journey', True),))
            for size in ((512, 384), (1020, 768), (1434, 1080)):
                frame = Image.new('RGBA', size, '#0d1117')
                menu.draw(frame, font)
                menu.hover(258, 280)
                menu.draw(frame, font)
                icon = next(reversed(menu.icon_cache.values()))
                scale = min(16 / feather.width, 20 / feather.height)
                expected = feather.resize((round(feather.width * scale * size[0] / 512),
                                           round(feather.height * scale * size[1] / 384)),
                                          Image.Resampling.NEAREST)
                self.assertEqual(icon.tobytes(), expected.tobytes())
                menu.hover(-1, -1)
                menu.draw(frame, font)
            read.assert_called_once()
            self.assertEqual(len(menu.icon_cache), 3)

    def test_rename_hover_tooltip_clears_and_cached_frames_match_full_redraw(self):
        words = []
        def glyphs(value, color):
            words.append(value)
            return Image.new('RGBA', (max(1, len(value)) * 7, 11), color)

        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=glyphs)
        menu = SaveBrowser((SaveSlot(self.folder / 'save', 'My journey', True),))
        frame = Image.new('RGBA', (1020, 768), '#0d1117')
        menu.draw(frame, font, visible=True)
        self.assertTrue(menu.hover(258, 280))
        hover = menu.draw(frame, font, visible=True)
        self.assertIn('Rename save', words)
        self.assertFalse(menu.hover(260, 280))
        self.assertEqual(menu.draw(frame, font, visible=True).tobytes(), hover.tobytes())
        self.assertTrue(menu.hover(-1, -1))
        cleared = menu.draw(frame, font, visible=True)
        self.assertNotEqual(cleared.tobytes(), hover.tobytes())
        menu.list_base_cache.clear()
        self.assertEqual(cleared.tobytes(), menu.draw(frame, font, visible=True).tobytes())

    def test_cancel_button_keeps_its_meaning_with_enter_and_space(self):
        for key in ('Return', 'space'):
            with self.subTest(key=key):
                menu = SaveBrowser((), 'save')
                menu.edit_name('create')
                menu.key('Tab')
                self.assertEqual(menu.focus, 30)
                self.assertEqual(menu.key(key), 'changed')
                self.assertIsNone(menu.editing)

    def test_name_input_limits_length_and_hover_does_not_steal_keyboard_focus(self):
        menu = SaveBrowser((), 'save')
        menu.edit_name('create')
        menu.key('x', char='A' * 100)
        self.assertEqual(len(menu.draft), 48)
        menu.hover(300, 230)
        self.assertEqual(menu.focus, 32)
        menu.key('a', control=True)
        menu.key('x', char='My\njourney\t')
        self.assertEqual(menu.draft, 'Myjourney')
        self.assertEqual(menu.key('Return'), 'slot_create')

    def test_wheel_is_smooth_bounded_and_does_not_select_or_write_saves(self):
        menu = SaveBrowser(tuple(SaveSlot(self.folder / str(i), str(i), True) for i in range(30)))
        self.assertTrue(menu.wheel(3))
        self.assertEqual(menu.selected, 0)
        self.assertEqual(menu.scroll, 0)
        for _ in range(120):
            menu.animate(1 / 60)
        self.assertEqual(menu.scroll, menu.scroll_target)
        menu.wheel(10000)
        self.assertEqual(menu.scroll_target, menu.max_scroll)
        menu.wheel(-10000)
        self.assertEqual(menu.scroll_target, 0)
        menu.edit_name('rename')
        self.assertFalse(menu.wheel(1))

    def test_scroll_motion_is_frame_rate_independent_and_starts_gently(self):
        entries = tuple(SaveSlot(self.folder / str(i), str(i), True) for i in range(30))
        slow, fast = SaveBrowser(entries), SaveBrowser(entries)
        slow.wheel(3)
        fast.wheel(3)
        slow.animate(1 / 60)
        self.assertLess(slow.scroll, slow.scroll_target * 0.1)
        for _ in range(29):
            slow.animate(1 / 60)
        for _ in range(120):
            fast.animate(1 / 240)
        self.assertAlmostEqual(slow.scroll, fast.scroll, places=8)
        self.assertAlmostEqual(slow.scroll_velocity, fast.scroll_velocity, places=8)

    def test_preview_and_font_work_are_cached_across_dialog_typing(self):
        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=Mock(side_effect=lambda value, color:
            Image.new('RGBA', (max(1, len(value)) * 7, 11), color)))
        provider = Mock(return_value=Image.new('RGB', (510, 365), 'blue'))
        current = SaveSlot(self.folder, 'Current', document={'test': True})
        browser = SaveBrowser((), 'save', current=current, preview_provider=provider)
        source = Image.new('RGBA', (1536, 1152), '#0d1117')
        browser.draw(source, font, background_key=1)
        provider.assert_called_once()
        calls = font.text.call_count
        browser.draw(source, font, background_key=1)
        self.assertEqual(font.text.call_count, calls)
        browser.edit_name('create')
        browser.draw(source, font, background_key=1)
        browser.edit_text('x', 'Another name')
        browser.draw(source, font, background_key=1)
        provider.assert_called_once()
        self.assertEqual(len(browser.modal_cache), 1)
        self.assertLessEqual(len(browser.text_cache), 256)

    def test_old_instant_resume_preview_is_not_trusted_after_entry_preview_update(self):
        path = self.folder / 'old.pop2save'
        path.write_text(json.dumps({'format': 'pop2-macintosh-native-save', 'version': 2,
            'level': 3, 'preview_at_resume': True, 'preview': encode_preview(Image.new('RGB', (512, 384), 'red')),
            'resume': {'checkpoint': None, 'max_life': 3}}))
        self.assertIsNone(list_slots(self.folder)[0].preview)

    def test_cached_scroll_frames_match_full_redraws_at_multiple_sizes(self):
        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=lambda value, color:
            Image.new('RGBA', (max(1, len(value)) * 7, 11), color))
        entries = tuple(SaveSlot(self.folder / str(i), f'Save {i}', True, level=i % 3 + 1,
                                date='20 Oct 2026  12:00') for i in range(20))
        browser = SaveBrowser(entries)
        for size in ((512, 384), (1434, 1080)):
            source = Image.new('RGBA', size, '#0d1117')
            browser.draw(source, font)
            for scroll in (17.3, 114.5, browser.max_scroll, 0):
                with self.subTest(size=size, scroll=scroll):
                    browser.scroll = scroll
                    cached = browser.draw(source, font)
                    browser.list_base_cache.clear()
                    full = browser.draw(source, font)
                    self.assertEqual(cached.tobytes(), full.tobytes())

    def test_pages_sharing_a_ground_draw_what_each_draws_by_itself(self):
        # The saves pages a menu opens, and F1's warm-up, share the ground over its picture.
        from pop2 import menu_theme

        self.addCleanup(menu_theme.use, menu_theme.current())
        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=lambda value, color:
            Image.new('RGBA', (max(1, len(value)) * 7, 11), color))
        entries = tuple(SaveSlot(self.folder / str(i), f'Save {i}', True, level=i % 3 + 1,
                                date='20 Oct 2026  12:00') for i in range(4))
        for theme in (menu_theme.NEUTRAL, menu_theme.PALACE, menu_theme.SPIDER):
            menu_theme.use(theme)
            for size in ((1434, 1080), (3440, 1440)):
                source = Image.radial_gradient('L').resize(size).convert('RGBA')
                grounds = {}
                SaveBrowser((), ground_cache=grounds).draw(source, font, visible=True, background_key=7)
                self.assertEqual(len(grounds), 1)
                for mode, confirmation in (('save', None), ('load', None), ('load', 'load'), ('save', 'delete')):
                    with self.subTest(theme=theme.name, size=size, mode=mode, confirmation=confirmation):
                        shared = SaveBrowser(entries, mode, 1, ground_cache=grounds)
                        alone = SaveBrowser(entries, mode, 1)
                        shared.confirmation = alone.confirmation = confirmation
                        with patch('pop2.menu_theme.dimmed', wraps=menu_theme.dimmed) as darkened:
                            page = shared.draw(source, font, visible=True, background_key=7, in_place=True)
                        # Only a dialog darkens the page under it.
                        self.assertEqual(darkened.call_count, int(confirmation is not None))
                        expected = alone.draw(source, font, visible=True, background_key=7, in_place=True)
                        self.assertEqual(page.tobytes(), expected.tobytes())
                self.assertEqual(len(grounds), 1)

    def test_wide_page_two_line_name_keeps_quill_highlight_and_tip_clear_of_the_details(self):
        # The tip used to sit under the name, over the save's first detail line,
        # and the highlight stopped above the second line's underline.
        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=lambda value, color:
            Image.new('RGBA', (max(1, len(value)) * 14, 11), color))
        slot = SaveSlot(self.folder / 'a', 'Level 12 - Checkpoint', True, level=12,
                        date='12 Nov 2026  19:20', resume='Checkpoint', capacity=12)
        size = (1920, 1080)
        spread, shift = SaveBrowser.wide_layout(*size)
        browser = SaveBrowser((slot,), 'load', spread=spread, shift=shift)
        browser.focus = browser.hovered = 25
        source = Image.new('RGBA', size, '#000000')
        browser.draw(source, font)
        self.assertEqual(browser.name_rows, 2)
        x, y = browser.DETAILS
        self.assertEqual(browser.RENAME, (x, y, browser.right, y + 33))
        drawn = []
        with patch('pop2.save_slots.ImageDraw.ImageDraw.rectangle', autospec=True,
                   side_effect=lambda draw, rect, **kw: drawn.append(rect)):
            browser.list_base_cache.clear()
            browser.draw(source, font)
        sy = size[1] / 384
        # The tip sits under the two-line name; the details start below it.
        preview_left = round((browser.PREVIEW[0] + shift) * sy)
        tip_bottom = (y + 26 + 11 + 17) * sy
        # The details stand in the column's lower corner, level with the preview's foot.
        below = browser.PREVIEW[3] - 37
        self.assertGreaterEqual(below, y + 11 + browser.DETAIL_GAP)
        self.assertLess(tip_bottom, below * sy)
        overlapping = [rect for rect in drawn if rect[0] > preview_left
                       and any(rect[1] < (below + row) * sy < rect[3] for row in range(0, 38, 2))]
        self.assertEqual(overlapping, [])
        self.assertTrue(any(abs(rect[1] - (y + 37) * sy) <= 1 for rect in drawn))

    def test_clear_actions_current_marker_and_complete_wrapped_name(self):
        words = []
        def glyphs(value, color):
            words.append(value)
            return Image.new('RGBA', (max(1, len(value)) * 10, 11), color)

        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=glyphs)
        name = 'Beyond the gate and into the lower caverns'
        slot = SaveSlot(self.folder / 'journey.pop2save', name, True, level=3,
                        resume='Checkpoint', date='20 Oct 2026  12:00')
        browser = SaveBrowser((slot,), 'save', active_path=slot.path)
        source = Image.new('RGBA', (512, 384), '#0d1117')
        marked = browser.draw(source, font)
        self.assertIn('Overwrite', words)
        self.assertIn('New save', words)
        self.assertNotIn('Save game', words)
        self.assertIn('Current', words)
        self.assertIn('Resumes at checkpoint', words)
        self.assertIn('Beyond the gate and', words)
        self.assertIn('into the lower caverns', words)
        browser.active_path = None
        unmarked = browser.draw(source, font)
        browser.list_base_cache.clear()
        full = browser.draw(source, font)
        self.assertEqual(unmarked.tobytes(), full.tobytes())
        self.assertNotEqual(marked.tobytes(), unmarked.tobytes())

    def test_late_preload_cannot_replace_the_save_already_read_by_a_click(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event

        path = self.folder / 'concurrent.pop2save'
        path.write_text('old')
        started, release = Event(), Event()

        def delayed(file, _name):
            slot = SaveSlot(file, file.read_text(), exists=True)
            if slot.name == 'old':
                started.set()
                self.assertTrue(release.wait(5))
            return slot

        with patch('pop2.save_slots.read_slot', side_effect=delayed), ThreadPoolExecutor(1) as pool:
            loading = pool.submit(list_slots, self.folder)
            try:
                self.assertTrue(started.wait(5))
                path.write_text('changed')
                clicked, = list_slots(self.folder)
                self.assertEqual(clicked.name, 'changed')
            finally:
                release.set()
            self.assertEqual(loading.result()[0].name, 'old')
            self.assertIs(list_slots(self.folder)[0], clicked)

    def test_listing_again_reads_only_saves_that_changed(self):
        # Opening the saves page used to parse every save and decode its preview each time.
        def write(path, name):
            path.write_text(json.dumps({'format': 'pop2-macintosh-native-save', 'version': 2,
                'level': 3, 'name': name, 'resume': {'checkpoint': None, 'max_life': 3}}))

        first, second = self.folder / 'a.pop2save', self.folder / 'b.pop2save'
        write(first, 'First')
        write(second, 'Second')
        listed = list_slots(self.folder)
        with patch('pop2.save_slots.read_slot', side_effect=AssertionError('read again')):
            self.assertEqual(list_slots(self.folder), listed)
        write(second, 'Second, renamed')
        os.utime(second, ns=(second.stat().st_atime_ns, second.stat().st_mtime_ns + 10_000_000))
        with patch('pop2.save_slots.read_slot', wraps=read_slot) as reads:
            names = {slot.name for slot in list_slots(self.folder)}
        self.assertEqual(names, {'First', 'Second, renamed'})
        self.assertEqual([call.args[0] for call in reads.call_args_list], [second])
        second.unlink()
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['First'])

    def write_saves(self, *names):
        for index, name in enumerate(names):
            path = self.folder / f'{name}.pop2save'
            path.write_text(json.dumps({'format': 'pop2-macintosh-native-save', 'version': 2,
                'level': 3, 'name': name, 'resume': {'checkpoint': None, 'max_life': 3}}))
            os.utime(path, (1000 + index, 1000 + index))

    def test_arranged_order_is_kept_and_newer_saves_come_first(self):
        self.write_saves('a', 'b', 'c')
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['c', 'b', 'a'])
        write_order(tuple(SaveSlot(self.folder / f'{name}.pop2save', name) for name in 'acb'), self.folder)
        self.assertEqual(read_order(self.folder), ['a.pop2save', 'c.pop2save', 'b.pop2save'])
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['a', 'c', 'b'])
        self.write_saves('a', 'b', 'c', 'd')   # saved again: each keeps its place; the new one is on top
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['d', 'a', 'c', 'b'])
        (self.folder / 'c.pop2save').unlink()
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['d', 'a', 'b'])
        self.assertEqual(sorted(path.name for path in self.folder.iterdir()),
                         ['a.pop2save', 'b.pop2save', 'd.pop2save', ORDER_FILE])

    def test_damaged_order_file_only_loses_the_arrangement(self):
        self.write_saves('a', 'b')
        for content in ('corrupt', '{"a.pop2save": 1}', '[3, null]'):
            with self.subTest(content=content):
                (self.folder / ORDER_FILE).write_text(content)
                self.assertEqual(read_order(self.folder), [])
                self.assertEqual([slot.name for slot in list_slots(self.folder)], ['b', 'a'])
        # Only plain save names count: b is placed, a is not, so it is on top.
        (self.folder / ORDER_FILE).write_text('["../x.pop2save", 3, "b.pop2save", "c.txt"]')
        self.assertEqual(read_order(self.folder), ['b.pop2save'])
        self.assertEqual([slot.name for slot in list_slots(self.folder)], ['a', 'b'])

    def test_dragging_a_save_moves_it_and_a_click_does_not(self):
        slots = tuple(SaveSlot(self.folder / f'{i}.pop2save', f'Save {i}', True) for i in range(8))
        menu = SaveBrowser(slots)
        rect = menu.row_rect(1)
        x, y = rect[0] + 20, rect[1] + 10
        menu.click(x, y)
        self.assertTrue(menu.begin_move(x, y))
        self.assertFalse(menu.move_held(x, y + menu.MOVE_FROM - 1))
        self.assertIsNone(menu.end_move())   # a click: nothing moved
        self.assertIs(menu.slots, slots)
        menu.begin_move(x, y)
        self.assertTrue(menu.move_held(x, y + 2 * menu.ROW_HEIGHT + 5))
        self.assertEqual(menu.drop, 3)
        self.assertEqual([menu.shown(place) for place in range(8)], [0, 2, 3, 1, 4, 5, 6, 7])
        self.assertEqual(menu.end_move(), 'slot_move')
        self.assertEqual([slot.name for slot in menu.slots],
                         ['Save 0', 'Save 2', 'Save 3', 'Save 1', 'Save 4', 'Save 5', 'Save 6', 'Save 7'])
        self.assertEqual((menu.selected, menu.focus), (3, 103))
        self.assertEqual(list(self.folder.iterdir()), [])   # the window writes the order
        menu.begin_move(x, menu.row_rect(3)[1] + 10)   # back where it was: no move
        menu.move_held(x, menu.row_rect(3)[1] + 30)
        self.assertEqual(menu.end_move(), 'changed')
        menu.begin_move(x, menu.row_rect(3)[1] + 10)   # far above the list: to the top
        menu.move_held(x, -500)
        self.assertEqual(menu.drop, 0)
        self.assertEqual(menu.end_move(), 'slot_move')
        self.assertEqual(menu.slots[0].name, 'Save 1')

    def test_ctrl_arrows_move_the_selected_save(self):
        slots = tuple(SaveSlot(self.folder / f'{i}.pop2save', f'Save {i}', True) for i in range(3))
        menu = SaveBrowser(slots)
        self.assertEqual(menu.key('Up', control=True), 'changed')
        self.assertIs(menu.slots, slots)
        self.assertEqual(menu.key('Down', control=True), 'slot_move')
        self.assertEqual([slot.name for slot in menu.slots], ['Save 1', 'Save 0', 'Save 2'])
        self.assertEqual(menu.selected, 1)
        menu.key('Down', control=True)
        self.assertEqual(menu.key('Down', control=True), 'changed')
        self.assertEqual(menu.selected, 2)

    def test_a_save_held_at_the_list_foot_scrolls_it(self):
        slots = tuple(SaveSlot(self.folder / f'{i}.pop2save', f'Save {i}', True) for i in range(20))
        menu = SaveBrowser(slots)
        rect = menu.row_rect(0)
        menu.begin_move(rect[0] + 20, rect[1] + 10)
        menu.move_held(rect[0] + 20, menu.LIST[3] - 2)
        drop = menu.drop
        self.assertGreater(menu.edge_pull, 0)
        for _ in range(200):
            if not menu.animate(1 / 60):
                break
        self.assertEqual(menu.scroll, menu.max_scroll)
        self.assertEqual(menu.drop, 19)
        self.assertGreater(menu.drop, drop)
        self.assertEqual(menu.edge_pull, 0)
        self.assertEqual(menu.end_move(), 'slot_move')
        self.assertEqual(menu.slots[-1].name, 'Save 0')

    def test_frames_drawn_in_place_while_dragging_match_full_redraws(self):
        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=lambda value, color:
            Image.new('RGBA', (max(1, len(value)) * 7, 11), color))
        entries = tuple(SaveSlot(self.folder / str(i), f'Save {i}', True, level=i % 3 + 1,
                                date='20 Oct 2026  12:00') for i in range(12))
        for size in ((512, 384), (1434, 1080), (2560, 1080)):
            browser = SaveBrowser(entries)
            source = Image.new('RGBA', size, '#0d1117')
            browser.draw(source, font, in_place=True)
            rect = browser.row_rect(1)
            browser.click(rect[0] + 20, rect[1] + 10)
            browser.draw(source, font, in_place=True)
            browser.begin_move(rect[0] + 20, rect[1] + 10)
            for y in (rect[1] + 12, rect[1] + 40, rect[1] + 97, browser.LIST[3] - 3, rect[1] + 10):
                with self.subTest(size=size, y=y):
                    browser.move_held(rect[0] + 20, y)
                    browser.animate(1 / 30)
                    kept = browser.draw(source, font, in_place=True).copy()
                    fresh = SaveBrowser(entries, selected=browser.selected, focus=browser.focus)
                    for name in ('held', 'held_from', 'grip', 'held_y', 'moving', 'scroll', 'scroll_target'):
                        setattr(fresh, name, getattr(browser, name))
                    self.assertEqual(kept.tobytes(), fresh.draw(source, font).tobytes())
            browser.end_move()
            kept = browser.draw(source, font, in_place=True).copy()
            fresh = SaveBrowser(browser.slots, selected=browser.selected, focus=browser.focus,
                                scroll=browser.scroll, scroll_target=browser.scroll_target)
            self.assertEqual(kept.tobytes(), fresh.draw(source, font).tobytes())

    def test_another_save_selected_is_drawn_over_the_page_shown_as_drawn_afresh(self):
        # An arrow held, Page Up/Down or a click selects another save: the page shown is drawn
        # over where that changes it (the rows it left and reached, the preview and details,
        # the footer). It was drawn anew, and the window compared it whole: about 40 ms a step
        # at 3440x1440. A preview that looks the same is not drawn again.
        from pop2 import menu_theme

        self.addCleanup(menu_theme.use, menu_theme.current())

        def glyphs(value, color):
            image = Image.new('RGBA', (max(1, len(value)) * 7, 11))
            for x in range(0, image.width, 2):
                image.paste(color, (x, 0, x + 1, 11))
            return image

        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=glyphs)
        rng = random.Random(23)
        shared = Image.new('RGB', (510, 365), '#336699')
        pictures = [Image.frombytes('RGB', (510, 365), rng.randbytes(510 * 365 * 3)) for _ in range(3)]
        entries = []
        for index in range(12):
            # 1 and 2 show the same picture, 3 a copy of it; 4 has none, 7 cannot be read and
            # 9 is not saved yet (saving, its details are the game's).
            entries.append(SaveSlot(
                self.folder / f'{index}.pop2save',
                'A journey with a name long enough for two lines' if index in (0, 5) else f'Save {index}',
                index != 9, level=None if index in (7, 9) else index + 1,
                resume='Checkpoint' if index % 2 else 'Level start', capacity=index if index % 3 else None,
                date='20 Oct 2026  12:00', error='Save unavailable' if index == 7 else '',
                preview=(shared if index in (1, 2) else shared.copy() if index == 3
                         else None if index in (4, 7, 9) else pictures[index % 3])))
        current = SaveSlot(self.folder / 'new.pop2save', 'Level 2 - Start', level=2, resume='Level start',
                           capacity=4, preview=pictures[1])
        for theme, size in ((menu_theme.NEUTRAL, (1024, 768)), (menu_theme.THEMES['ruins'], (1920, 1080)),
                            (menu_theme.SPIDER, (3440, 1440)), (menu_theme.PALACE, (1434, 1080))):
            menu_theme.use(theme)
            source = Image.radial_gradient('L').resize(size).convert('RGBA')
            for mode in ('load', 'save'):
                browser = SaveBrowser(tuple(entries), mode, current=current, active_path=entries[6].path,
                                      ground_cache={})

                def draw():
                    page = browser.draw(source, font, visible=True, background_key=7, in_place=True)
                    redrawn = browser.redrawn
                    caches = browser.list_base_cache, browser.kept_pages
                    browser.list_base_cache, browser.kept_pages = {}, {}
                    try:
                        fresh = browser.draw(source, font, visible=True, background_key=7)
                    finally:
                        browser.list_base_cache, browser.kept_pages = caches
                    self.assertEqual(page.tobytes(), fresh.tobytes(), label)
                    return page, redrawn

                label = theme.name, size, mode, 'opened'
                page, _ = draw()
                for step in range(24):
                    choice = rng.random()
                    if choice < 0.55:
                        action = rng.choice(('Down', 'Down', 'Up', 'Up', 'Next', 'Prior'))
                        browser.key(action)
                    elif choice < 0.65:
                        action = 'Tab'
                        browser.key(action)
                    elif choice < 0.75:
                        action = 'name'   # the Rename highlight and tip, kept while the arrows select
                        left, top, right, bottom = browser.RENAME
                        browser.hover((left + right) / 2, (top + bottom) / 2)
                    elif choice < 0.85:
                        row = rng.randrange(len(entries))
                        action = 'click', row
                        left, top, right, bottom = browser.row_rect(row)
                        browser.click(left + 20, max(top, browser.LIST[1]) + 2)
                        browser.editing = None   # a save not made yet opens the name's dialog
                        browser.focus = 100 + browser.selected
                    else:
                        action = 'away'
                        browser.hover(-1, -1)
                    if rng.random() < 0.5:
                        browser.animate(rng.choice((1 / 60, 1 / 8)))   # selected while the list scrolls
                    label = theme.name, size, mode, step, action, browser.selected
                    shown, redrawn = draw()
                    self.assertIs(shown, page, label)
                    self.assertIsNotNone(redrawn, label)
                    for box, _before in redrawn:
                        self.assertLess((box[2] - box[0]) * (box[3] - box[1]) * 3, size[0] * size[1], label)
                # The same picture, by itself or a copy of it, is not drawn again; another is.
                browser.hover(-1, -1)
                browser.selected, browser.focus = 1, 101
                browser.ensure_visible(immediate=True)
                draw()
                left, top, right, bottom = browser.pixel_rect(browser.PREVIEW, size)
                pictured = left, top, right + 1, bottom + 1
                for selected, again in ((2, False), (3, False), (4, True), (5, True)):
                    browser.key('Down')
                    label = theme.name, size, mode, 'preview', selected
                    self.assertEqual(browser.selected, selected)
                    _, redrawn = draw()
                    self.assertEqual(pictured in [box for box, _before in redrawn], again, label)

    def test_names_come_from_metadata_and_do_not_change_file_paths(self):
        path = self.folder / 'slot-01.pop2save'
        path.write_text(json.dumps({'format': 'pop2-macintosh-native-save', 'version': 2,
            'level': 3, 'name': 'Caverns - second try', 'resume': {'checkpoint': None, 'max_life': 3}}))
        slot, = list_slots(self.folder)
        self.assertEqual(slot.name, 'Caverns - second try')
        self.assertEqual(slot.path, path)
        self.assertIsNone(slot.preview)

    def test_browser_renders_source_pixels_and_controls_directly_at_output_resolution(self):
        def glyphs(value, color):
            image = Image.new('RGBA', (len(value) * 7, 11))
            for x in range(0, image.width, 2):
                image.paste(color, (x, 0, x + 1, 11))
            return image

        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)), text=glyphs)
        preview = Image.frombytes('RGB', (510, 365), random.Random(31).randbytes(510 * 365 * 3))
        current = SaveSlot(self.folder / 'new.pop2save', 'New save', level=1, resume='Level start', preview=preview)
        browser = SaveBrowser(self.slots, 'save', current=current)
        for visible, size in ((False, (512, 384)), (False, (1536, 1152)),
                              (True, (1434, 1080)), (True, (1020, 768))):
            with self.subTest(visible=visible, size=size):
                source = Image.new('RGBA', size, '#0d1117')
                before = source.tobytes()
                frame = browser.draw(source, font, visible=visible)
                self.assertEqual(source.tobytes(), before)
                sx, sy = size[0] / (510 if visible else 512), size[1] / 384
                left, top, right, bottom = browser.PREVIEW
                rect = (round((left + 1 - visible) * sx), round((top + 1) * sy),
                        round((right - 1 - visible) * sx), round((bottom - 1) * sy))
                expected = preview.resize((rect[2] - rect[0], rect[3] - rect[1]), Image.Resampling.NEAREST)
                self.assertEqual(frame.crop(rect).convert('RGB').tobytes(), expected.tobytes())
                self.assertEqual(frame.getpixel((round((28 - visible) * sx), round(16 * sy))),
                                 (133, 133, 133, 255))
                browser.confirmation = 'save'
                confirmed = browser.draw(source, font, visible=visible)
                self.assertEqual(confirmed.getpixel((round((80 - visible) * sx), round(121 * sy))),
                                 (133, 133, 133, 255))
                browser.confirmation = None

    def test_wide_windows_get_a_wider_page_with_a_larger_preview(self):
        layout = SaveBrowser.wide_layout
        self.assertEqual(layout(1434, 1080), (0, 0.0))               # 4:3 keeps the classic page
        self.assertEqual(layout(1920, 1200), (0, 0.0))               # 16:10 is not wide enough
        self.assertEqual(layout(1024, 768, 512), (0, 0.0))
        spread, shift = layout(1920, 1080)
        self.assertEqual(spread, 172 + 2 * SaveBrowser.WIDE_PAD)    # as wide as the screenshots page
        from pop2.screenshot_gallery import ScreenshotGallery
        shots = ScreenshotGallery.__new__(ScreenshotGallery)
        shots.lay_out(*ScreenshotGallery.wide_layout(1920, 1080))
        saves = SaveBrowser(())
        saves.spread, saves.shift = spread, shift
        page = saves.pixel_rect(saves.PANEL, (1920, 1080))
        self.assertEqual(page[0::2], shots.pixel_rect(shots.PANEL, (1920, 1080))[0::2])   # the same sides
        self.assertAlmostEqual(shift, 1 / 3 - SaveBrowser.WIDE_PAD)
        spread, shift = layout(2560, 1080)                           # the panel stops growing and is centred
        self.assertEqual(spread, SaveBrowser.WIDE_LIMIT + 2 * SaveBrowser.WIDE_PAD)
        self.assertAlmostEqual(2 * shift + 510 + spread, 2560 * 384 / 1080)

        classic = SaveBrowser(self.slots)
        self.assertEqual((classic.PANEL, classic.LIST, classic.PREVIEW, classic.RENAME),
                         ((28, 16, 484, 368), (40, 99, 228, 321), (238, 99, 472, 267), (238, 270, 472, 292)))
        self.assertEqual(classic.FOOTER, ((40, 328, 108, 356), (116, 328, 196, 356),
                                          (204, 328, 324, 356), (332, 328, 472, 356)))
        # Load game used to stretch from 204 to the edge; it now stands alone at the right, as on the wide page.
        self.assertEqual(classic.footer_rects[2], (332, 328, 472, 356))
        self.assertEqual(classic.hit(250, 340), None)
        self.assertEqual((classic.NAME_FIELD, classic.CONFIRM),
                         ((100, 166, 412, 199), ((100, 222, 246, 252), (258, 222, 412, 252))))

        font = SimpleNamespace(glyphs=dict.fromkeys(range(128)),
                               text=lambda value, color: Image.new('RGBA', (len(value) * 7, 11), color))
        preview = Image.frombytes('RGB', (510, 365), random.Random(31).randbytes(510 * 365 * 3))
        slots = tuple(SaveSlot(self.folder / str(i), f'Journey {i}', True, level=1, preview=preview)
                      for i in range(3))
        for size in ((1920, 1080), (2560, 1080)):
            with self.subTest(size=size):
                browser = SaveBrowser(slots)
                frame = browser.draw(Image.new('RGBA', size, '#0d1117'), font, visible=True)
                left, top, right, bottom = browser.PREVIEW
                self.assertGreater(right - left, 270)                # larger than the classic 234
                self.assertLessEqual(bottom, browser.LIST[3])
                self.assertEqual(bottom, browser.row_rect(4)[3])     # level with the fifth row's foot
                self.assertAlmostEqual((right - left - 2) / (bottom - top - 2), 510 / 365, delta=0.01)
                self.assertGreater(browser.DETAILS[0], right)        # the details stand beside it
                self.assertEqual(browser.right - browser.DETAILS[0], 124)
                rect = browser.pixel_rect((left + 1, top + 1, right - 1, bottom - 1), size)
                expected = preview.resize((rect[2] - rect[0], rect[3] - rect[1]), Image.Resampling.NEAREST)
                self.assertEqual(frame.crop(rect).convert('RGB').tobytes(), expected.tobytes())
                # Not stretched: one unit is as wide as it is tall.
                panel = browser.pixel_rect(browser.PANEL, size)
                self.assertAlmostEqual(panel[2] - panel[0], (456 + browser.spread) * size[1] / 384, delta=1)
                self.assertEqual(frame.getpixel(panel[:2]), (133, 133, 133, 255))
                self.assertGreaterEqual(panel[0], 0)
                self.assertLess(panel[2], size[0])
                # Controls answer where they are drawn.
                footer = browser.footer_rects
                self.assertEqual(footer[-1][2], browser.right)
                self.assertEqual(footer[-1][2] - footer[-1][0], 140)   # not stretched across the page
                # 21:9 only adds a little room for long names in the list, then centres the page.
                growth = 50 if size[0] == 2560 else 0
                self.assertEqual(browser.PANEL[2] - browser.PANEL[0], 456 + 188 + growth)
                self.assertEqual(browser.LIST[2] - browser.LIST[0], 188 + growth)
                self.assertEqual(browser.PREVIEW[0], browser.LIST[2] + 10)
                self.assertEqual(browser.hit(footer[-1][2] - 2, 340), 27)
                self.assertEqual(browser.hit(browser.row_rect(1)[2] - 2, browser.row_rect(1)[1] + 2), 101)
                self.assertEqual(browser.hit(browser.DETAILS[0] + 5, browser.DETAILS[1] + 5), 25)
                browser.confirmation, browser.focus = 'delete', 30
                confirmed = browser.draw(Image.new('RGBA', size, '#0d1117'), font, visible=True)
                dialog = browser.pixel_rect(browser.DIALOG, size)
                self.assertEqual(confirmed.getpixel(dialog[:2]), (133, 133, 133, 255))
                self.assertAlmostEqual(dialog[0] + dialog[2], panel[0] + panel[2], delta=1)   # centred on the panel
                cancel = browser.CONFIRM[0]
                self.assertEqual(browser.hit(cancel[0] + 2, cancel[1] + 2), 30)


if __name__ == '__main__':
    unittest.main()
