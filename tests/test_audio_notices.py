"""Transient audio feedback uses the pause HUD without changing game state."""

from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from PIL import Image, ImageChops

from pop2.render_opening import ROOM_HEIGHT, VIEWPORT_HEIGHT, VIEWPORT_WIDTH
from pop2.window_controls import WindowControls


class AudioNoticeTimerTests(unittest.TestCase):
    def host(self):
        host = WindowControls()
        host.root = Mock()
        host.ui_font = Mock()
        host.ui_font.text.return_value = Image.new('RGBA', (96, 16), (253, 255, 168, 255))
        host.hud_text_color = (253, 255, 168, 255)
        host.audio_notice_after_id = None
        host.render = Mock()
        return host

    def test_toggle_labels_use_hud_colour_and_two_second_timer(self):
        for action, enabled, message in (
                ('sound', False, 'Sounds Off'), ('sound', True, 'Sounds On'),
                ('music', False, 'Ambient Music Off'), ('music', True, 'Ambient Music On'),
                ('ambience', False, 'Ambient Effects Off'), ('ambience', True, 'Ambient Effects On')):
            with self.subTest(message=message):
                host = self.host()
                host.show_audio_notice(action, enabled)
                host.ui_font.text.assert_any_call(message, host.hud_text_color)
                self.assertEqual(host.audio_notice_text.tobytes(), host.ui_font.text.return_value.tobytes())
                host.root.after.assert_called_once_with(2000, host.clear_audio_notice)
                host.render.assert_called_once_with()

    def test_new_toggle_replaces_and_retimes_previous_notice(self):
        host = self.host()
        host.root.after.return_value = 'timer-one'
        host.show_audio_notice('sound', False)
        host.root.after.return_value = 'timer-two'
        host.show_audio_notice('music', True)
        host.root.after_cancel.assert_called_once_with('timer-one')
        self.assertEqual(host.audio_notice_after_id, 'timer-two')

    def test_timeout_clears_only_notice_and_redraws(self):
        host = self.host()
        host.paused = True
        host.clear_audio_notice()
        self.assertIsNone(host.audio_notice_text)
        self.assertIsNone(host.audio_notice_after_id)
        self.assertTrue(host.paused)
        host.render.assert_called_once_with()

    def test_destroy_cancels_timer_only_for_root(self):
        host = self.host()
        host.audio_notice_after_id = 'timer-one'
        host.cancel_audio_notice(SimpleNamespace(widget=object()))
        host.root.after_cancel.assert_not_called()
        host.cancel_audio_notice(SimpleNamespace(widget=host.root))
        host.root.after_cancel.assert_called_once_with('timer-one')
        self.assertIsNone(host.audio_notice_after_id)


class AudioNoticeSceneTests(unittest.TestCase):
    def setUp(self):
        from tests.test_terrain import RooftopSceneTests
        RooftopSceneTests.setUp(self)
        self.scene.jump_to_screen('Room 5')

    def press(self, key):
        event = SimpleNamespace(keysym=key, state=0x20000)
        result = self.scene.dev_key_press(event)
        self.scene.dev_key_release(event)
        return result

    def test_shortcuts_draw_exact_pause_style_and_restore_paused_or_running_hud(self):
        scene = self.scene
        scene.audio = Mock()
        for paused in (False, True):
            scene.set_paused(paused)
            scene.render()
            before = scene.native_viewport.copy()
            position = scene.player_x, scene.action, scene.combat.world_frame
            for key, action, label in (('t', 'sound', 'Sounds'), ('m', 'music', 'Ambient Music')):
                for enabled in (False, True):
                    with self.subTest(paused=paused, action=action, enabled=enabled):
                        self.assertEqual(self.press(key), 'break')
                        text = scene.ui_font.text(f"{label} {'On' if enabled else 'Off'}", scene.hud_text_color)
                        width = max(scene.ui_font.text(f'{label} On').width,
                                    scene.ui_font.text(f'{label} Off').width)
                        aligned = Image.new('RGBA', (width, text.height))
                        aligned.paste(text, (0, 0))
                        self.assertEqual(scene.audio_notice_text.tobytes(), aligned.tobytes())
                        ink = scene.pause_text.getbbox()
                        y = ROOM_HEIGHT + (VIEWPORT_HEIGHT - ROOM_HEIGHT - (ink[3] - ink[1])) // 2 - ink[1]
                        expected = scene.screenshot_viewport.copy()
                        expected.paste(aligned, ((VIEWPORT_WIDTH - aligned.width) // 2, y), aligned)
                        self.assertEqual(scene.native_viewport.tobytes(), expected.tobytes())
                        self.assertEqual(scene.paused, paused)
                        self.assertEqual(position, (scene.player_x, scene.action, scene.combat.world_frame))
                        getattr(scene.audio, f'set_{action}_enabled').assert_called_with(enabled)
                        scene.root.after_cancel(scene.audio_notice_after_id)
                        scene.clear_audio_notice()
                        self.assertEqual(scene.native_viewport.tobytes(), before.tobytes())

    def test_repeated_key_does_not_toggle_again_or_restart_notice_timer(self):
        scene = self.scene
        event = SimpleNamespace(keysym='t', state=0x20000)
        scene.dev_key_press(event)
        timer = scene.audio_notice_after_id
        text = scene.audio_notice_text
        scene.dev_key_press(event)
        self.assertIs(scene.audio_notice_text, text)
        self.assertEqual(scene.audio_notice_after_id, timer)
        self.assertFalse(scene.sound_enabled)
        scene.dev_key_release(event)

    def soundtracks(self, *available):
        audio = self.scene.audio = Mock(music_source='mac', directory=None)   # no DOS files kept
        audio.music_source_available.side_effect = lambda source: source in available
        audio.set_music_source.side_effect = lambda source: setattr(audio, 'music_source', source) or True
        return audio

    def press_soundtrack_key(self, repeat=False, state=0x20001):   # Alt+Shift+M
        event = SimpleNamespace(keysym='M', state=state)
        with patch('pop2.window_controls.remember') as remembered:
            result = self.scene.dev_key_press(event)
            if repeat:
                self.assertEqual(self.scene.dev_key_press(event), 'break')
        self.scene.dev_key_release(event)
        self.assertEqual(result, 'break')
        return remembered

    def notice(self, text):
        return self.scene.ui_font.text(text, self.scene.hud_text_color).tobytes()

    def test_alt_shift_m_takes_the_next_soundtrack(self):
        scene = self.scene
        audio = self.soundtracks('mac', 'dos-sb', 'dos-mt32')
        for source, label in (('dos-sb', 'Sound Blaster'), ('dos-mt32', 'Roland MT-32'), ('mac', 'Macintosh')):
            with self.subTest(source=source):
                remembered = self.press_soundtrack_key(repeat=True)   # held: once
                self.assertEqual(audio.music_source, source)
                audio.set_music_source.assert_called_once_with(source)
                remembered.assert_called_once_with(music_source=source)
                self.assertEqual(scene.audio_notice_text.tobytes(), self.notice(f'Music: {label}'))
                audio.set_music_source.reset_mock()
        # Not Alt+M: the ambient music stays on.
        self.assertTrue(scene.music_enabled)
        audio.set_music_enabled.assert_not_called()

    def test_alt_ctrl_shift_m_takes_the_one_before(self):
        scene = self.scene
        audio = self.soundtracks('mac', 'dos-sb', 'dos-mt32', 'dos-speaker')
        for source, label in (('dos-speaker', 'PC Speaker'), ('dos-mt32', 'Roland MT-32'),
                              ('dos-sb', 'Sound Blaster'), ('mac', 'Macintosh')):
            with self.subTest(source=source):
                remembered = self.press_soundtrack_key(repeat=True, state=0x20005)   # held: once
                self.assertEqual(audio.music_source, source)
                audio.set_music_source.assert_called_once_with(source)
                remembered.assert_called_once_with(music_source=source)
                self.assertEqual(scene.audio_notice_text.tobytes(), self.notice(f'Music: {label}'))
                audio.set_music_source.reset_mock()
        # Back and forth.
        self.press_soundtrack_key()
        self.assertEqual(audio.music_source, 'dos-sb')
        self.press_soundtrack_key(state=0x20005)
        self.assertEqual(audio.music_source, 'mac')

    def test_alt_shift_m_skips_what_is_not_prepared_and_names_a_lone_one(self):
        audio = self.soundtracks('mac', 'dos-mt32')
        self.press_soundtrack_key()
        self.assertEqual(audio.music_source, 'dos-mt32')
        audio = self.soundtracks('mac')
        remembered = self.press_soundtrack_key()
        audio.set_music_source.assert_not_called()
        remembered.assert_not_called()
        self.assertEqual(self.scene.audio_notice_text.tobytes(), self.notice('Music: Macintosh'))

    def test_alt_shift_m_over_the_sound_page(self):
        scene = self.scene
        audio = self.soundtracks('mac', 'dos-sb')
        scene.open_game_menu()
        scene.game_menu.page = 'sound'
        self.press_soundtrack_key()
        self.assertEqual(audio.music_source, 'dos-sb')
        self.assertEqual(scene.game_menu.page, 'sound')
        self.assertEqual(scene.game_menu.music_source, 'dos-sb')   # its Soundtrack row says so
        scene.close_game_menu(resume=True)

    def test_menu_checkmarks_update_and_notice_never_covers_menu(self):
        scene = self.scene
        scene.open_game_menu()
        scene.apply_game_action('music')
        self.assertFalse(scene.game_menu.music)
        expected = scene.game_menu.draw(scene.screenshot_viewport.copy(), scene.ui_font)
        self.assertIsNone(ImageChops.difference(scene.native_viewport.convert('RGB'), expected.convert('RGB')).getbbox())
        scene.close_game_menu(resume=True)
        self.assertIsNotNone(scene.audio_notice_text)

    def test_notice_does_not_enter_clean_screenshots(self):
        scene = self.scene
        scene.render()
        clean = scene.screenshot_viewport.copy()
        self.press('t')
        self.assertEqual(scene.screenshot_viewport.tobytes(), clean.tobytes())
        self.assertNotEqual(scene.native_viewport.tobytes(), clean.tobytes())

    def test_level_complete_message_does_not_overlap_notice_and_returns_after_timeout(self):
        scene = self.scene
        scene.level_complete = True
        self.assertIsNone(scene.game.exit)
        scene.render()
        before = scene.native_viewport.copy()
        self.press('m')
        text = scene.audio_notice_text
        ink = scene.pause_text.getbbox()
        y = ROOM_HEIGHT + (VIEWPORT_HEIGHT - ROOM_HEIGHT - (ink[3] - ink[1])) // 2 - ink[1]
        expected = scene.screenshot_viewport.copy()
        expected.paste(text, ((VIEWPORT_WIDTH - text.width) // 2, y), text)
        self.assertEqual(scene.native_viewport.tobytes(), expected.tobytes())
        scene.root.after_cancel(scene.audio_notice_after_id)
        scene.clear_audio_notice()
        self.assertEqual(scene.native_viewport.tobytes(), before.tobytes())

    def test_on_off_keep_label_and_state_origins_fixed_on_pause_baseline(self):
        scene = self.scene
        ink = scene.pause_text.getbbox()
        pause_y = ROOM_HEIGHT + (VIEWPORT_HEIGHT - ROOM_HEIGHT - (ink[3] - ink[1])) // 2 - ink[1]
        for action, label in (('sound', 'Sounds'), ('music', 'Ambient Music'), ('ambience', 'Ambient Effects')):
            frames, sizes = [], []
            prefix = scene.ui_font.text(label + ' ', scene.hud_text_color)
            state_width = max(scene.ui_font.text('On').width, scene.ui_font.text('Off').width)
            width = prefix.width + state_width
            x = (VIEWPORT_WIDTH - width) // 2
            for enabled in (False, True):
                scene.show_audio_notice(action, enabled)
                sizes.append(scene.audio_notice_text.size)
                state = scene.ui_font.text('On' if enabled else 'Off', scene.hud_text_color)
                expected = scene.screenshot_viewport.copy()
                expected.paste(prefix, (x, pause_y), prefix)
                expected.paste(state, (x + prefix.width, pause_y), state)
                self.assertEqual(scene.native_viewport.tobytes(), expected.tobytes())
                frames.append(scene.native_viewport.crop((x, pause_y, x + prefix.width, pause_y + prefix.height)))
            self.assertEqual(sizes[0], sizes[1])
            self.assertEqual(frames[0].tobytes(), frames[1].tobytes())


if __name__ == '__main__':
    unittest.main()
