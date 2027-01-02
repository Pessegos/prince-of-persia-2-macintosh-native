"""The harbour and the desktop entry points, including hidden Tk input."""

from pathlib import Path
from queue import Queue
from threading import Event
from time import monotonic, sleep
from types import SimpleNamespace
import tempfile
import tkinter as tk
import unittest
from unittest.mock import Mock, patch
import weakref

import numpy as np

from pop2 import app_window, packaged_app, preferences
from pop2.launcher import app, bed as score, panels, transfer
from pop2.launcher.desktop import Desktop, MUTE_STEP
from pop2.launcher.display import WorkArea
from pop2.launcher.harbour import Harbour, Orbit, Paper, HALF_TURN, TICK
from pop2.import_advice import PROBLEMS
from pop2.window_controls import WindowControls
import run_game


class StereoClip(bytearray):
    """Writable stereo PCM, like a decoded pygame Sound."""

    def get_length(self):
        return len(self) / (48000 * 4)


class HarbourTests(unittest.TestCase):
    def test_sky_animation_releases_the_atlas_file_before_import(self):
        # The next sky pose must not seek back to disk while the importer
        # is writing audio and scenery. Windows locks an open ZIP file.
        from pop2.launcher import harbour

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "harbour.npz"
            path.write_bytes(Path(harbour.__file__).with_name(path.name).read_bytes())
            with patch.object(harbour, "__file__", str(path.with_suffix(".py"))):
                art = Harbour()
            self.addCleanup(art.close)
            path.write_bytes(b"")
            self.assertEqual(art.render(0.5, 25).size, (960, 600))

    def test_twilight_keeps_the_overlapping_stroke_colours(self):
        drawing = np.zeros((300, 480), dtype=np.uint8)
        drawing[0:3, 0:3] = 241
        drawing[-1, -1] = 242
        paper = Paper(drawing, np.arange(256) >= 241)
        pixels = drawing.repeat(2, axis=0).repeat(2, axis=1).astype(np.intp)
        text = pixels >= 241
        expected = pixels + np.where(np.roll(text, (1, 1), (0, 1)), 256,
                                     np.where(np.roll(text, (-1, -1), (0, 1)), 512, 0))
        np.testing.assert_array_equal(paper._twilight_inks(), expected)

    def test_deadlines_stay_on_the_animation_clock_after_a_late_callback(self):
        desk = Desktop(False, "Preview")
        self.addCleanup(desk.close)
        self.assertAlmostEqual(desk.next_frame(0.081), 0.160)
        desk.orbit.switch(1)
        self.assertAlmostEqual(desk.next_frame(1.026), 1.040)
        self.assertAlmostEqual(desk.next_frame(1.043), 1.060)
        desk.orbit.switch(1.046)  # reverse at 2.3, the next centre is 1
        self.assertAlmostEqual(desk.next_frame(1.047), 1.072)
        desk.art.shoot(2.015)
        self.assertAlmostEqual(desk.next_frame(2.060), 2.095)
        desk.animate("shade", 2.061)
        self.assertAlmostEqual(desk.next_frame(2.088), 2.101)

    def test_closed_desktop_releases_the_art_without_waiting_for_cyclic_gc(self):
        desk = Desktop(True, "Preview")
        desk.render(0, "home", installed=True)
        art = weakref.ref(desk.art)
        desk.close()
        del desk
        self.assertIsNone(art())

    def test_music_button_changes_only_on_toggle_without_a_pressed_fill(self):
        desk = Desktop(True, "Preview")
        self.addCleanup(desk.close)

        def button(level):
            desk.render(0, "home", installed=True, music=level)
            x, y, r, b = desk.hits["mute"]
            return desk.paper.drawing[y:b + 1, x:r + 1].copy()

        on, off = button(50), button(0)
        self.assertFalse(np.array_equal(on, off))
        desk.lit = "mute"
        np.testing.assert_array_equal(button(50), on)
        np.testing.assert_array_equal(button(0), off)

    def test_scenery_clock_reverses_without_restarting_the_orbit_or_tide(self):
        desk = Desktop(False, "Preview")
        self.addCleanup(desk.close)
        desk.preferred = (22, 46)
        desk.folded = True
        desk.orbit.switch(0)

        def frame(t):
            return desk.render(t, "home", installed=True, music=50).tobytes()

        frame(0.5)
        box = desk.box
        desk.toggle_scene(0.5)
        self.assertAlmostEqual(desk.next_frame(0.523), 0.54)
        midway = frame(0.72)
        desk.toggle_scene(0.72)
        self.assertEqual(frame(0.72), midway)
        self.assertAlmostEqual(desk.next_frame(0.741), 0.76)
        frame(1.0)
        self.assertFalse(desk.scene.moving(1.0))
        self.assertEqual(desk.box, box)
        self.assertTrue(desk.folded)
        self.assertEqual(desk.slot, 50)

    def test_progress_reuses_only_the_static_controls(self):
        desk = Desktop(False, "Preview")
        self.addCleanup(desk.close)
        options = dict(installed=False, stage=1, expanded=True,
                       rows=transfer.states({"image": (1, 1), "scenery": (3, 10)}))
        for i in range(transfer.CYCLE):
            options.update(tick=i, pct=i * 4)
            desk.render(i * 0.08, "progress", **options)
            expected = panels.sheet("progress", desk.art.portrait, "Preview", **options)[0]
            solid = expected != panels.BLANK
            np.testing.assert_array_equal(desk.paper.drawing[solid], expected[solid])
        self.assertEqual(desk._sheet.cache_info().misses, 1)
        desk.folded = True
        desk.render(2, "progress", **options)
        title = desk.paper
        options.update(tick=0, pct=95)
        desk.render(2.1, "progress", **options)
        self.assertIs(desk.paper, title)
        desk.folded = False
        options.update(stage=transfer.DONE, pct=100)
        desk.render(2.2, "progress", **options)
        complete = desk.paper
        self.assertEqual(desk.default, "ready")
        options["tick"] = 1
        desk.render(2.3, "progress", **options)
        self.assertIs(desk.paper, complete)

    def test_sparse_tide_including_wrap_skips_and_recolour(self):
        art = Harbour()
        self.addCleanup(art.close)
        for frame, level in ((0, 0), (1, 0), (61, 0), (61, 2), (63, 2),
                             (119, 80), (0, 80), (73, 80), (42, 0), (42, 0)):
            ids = art.first.copy()
            for left, right in zip(art.offsets[:frame], art.offsets[1:frame + 1]):
                indices, values = art.edits[left:right].T
                ids.flat[indices] = values
            expected = art.palette[level][ids]
            canvas = art._tide(frame, level)
            np.testing.assert_array_equal(canvas.view("u4")[:, :, 0], expected)
            canvas.fill(0)  # overlays on the returned frame cannot leak into the next

    def test_reflection_leaves_no_streak_between_sun_and_moon(self):
        art = Harbour()
        self.addCleanup(art.close)
        for slot in (0, 76, 160, 240, 0):
            image = np.asarray(art.render(0, slot))
            tide = art._tide(0, art._level)
            if slot in (0, 160):
                np.testing.assert_array_equal(image[516:], tide[516:])
            else:
                # The resting streak must clear even when the visible
                # sliver at the horizon is outside the sky's input map.
                self.assertEqual(art.travel[slot, 1], 0)
                clear = tide[522:590, 470:518, 0].max()
                self.assertLessEqual(image[522:590, 422:470, 0].max(), clear)

    def test_reflection_reaches_the_far_ripples_first_and_leaves_them_last(self):
        art = Harbour()
        self.addCleanup(art.close)

        def gains(slot, center):
            image = np.asarray(art.render(0, slot))
            tide = art._tide(0, art._level)
            path = np.s_[518:590, center * 2 - 40:center * 2 + 42, :3]
            return np.maximum(0, image[path].astype(np.int16) - tide[path])

        # A sliver of sunlight in the pass precedes the sun's first
        # clickable pose. It should already be warm on the far water.
        for slot, x in ((76, 151), (85, 343), (225, 107), (240, 293)):
            with self.subTest(slot=slot):
                light = gains(slot, x)
                self.assertGreater(light[:30].sum(), 0)
                self.assertGreater(light[:30].sum(), 10 * light[40:].sum())
                red, _, blue = light.sum((0, 1))
                self.assertEqual(red > blue, slot in (76, 240))
        for slot, x in ((78, 151), (80, 344), (229, 104), (233, 293)):
            self.assertFalse(gains(slot, x).any())

    def test_sun_and_moon_light_different_crests_on_the_same_tide(self):
        art = Harbour()
        self.addCleanup(art.close)
        masks = {}
        for slot in (44, 55, 132, 205, 251):
            image = np.asarray(art.render(0, slot))
            tide = art._tide(0, art._level)
            center = 2 * int(art.travel[slot, 2])
            path = np.s_[518:590, center - 40:center + 40, :3]
            gain = image[path].astype(np.int16) - tide[path]
            red, _, blue = gain.sum(axis=(0, 1))
            self.assertGreater(max(red, blue), 0)
            self.assertEqual(red > blue, slot in (44, 55, 251))
            masks[slot] = (gain > 15).any(axis=2)
        # A translated copy would still line up once centred on the sun.
        self.assertGreater(np.count_nonzero(masks[44] ^ masks[55]), 100)

    def test_outer_glints_follow_the_painted_wave_crests(self):
        art = Harbour()
        self.addCleanup(art.close)
        for slot in (55, 132):  # Sun and moon, clear of the shore and hull.
            center = 2 * int(art.travel[slot, 2])
            # Sample the fringe outside the 22-pixel core at logical scale.
            edge = slice(center + 46, center + 68, 2)
            samples = []
            for seconds in (0, 0.81):
                image = np.asarray(art.render(seconds, slot))
                tide = art._tide(art.frame, art._level)
                path = np.s_[518:590:2, edge, :3]
                lit = (image[path].astype(np.int16) - tide[path] > 5).any(axis=2)
                self.assertTrue(lit.any())
                # Highlights land on the bright lip, not in the trough.
                wave = tide[518:592:2, edge, 1]
                self.assertTrue((wave[:-1][lit] > wave[1:][lit]).all())
                samples.append(lit)
            self.assertFalse(np.array_equal(*samples))

    def test_sun_keeps_a_bright_core_when_leaving_and_returning_to_rest(self):
        art = Harbour()
        self.addCleanup(art.close)
        # The hand-off used to fade both layers and dip below 215 green.
        for slot in (16, 17, 18, 302, 304):
            image = np.asarray(art.render(slot * TICK, slot))
            center = 2 * int(art.travel[slot, 2])
            self.assertGreater(image[518:590, center - 24:center + 24, 1].max(), 225)

    def test_moving_reflection_avoids_hull_bank_and_harbour_lights(self):
        art = Harbour()
        self.addCleanup(art.close)
        x = np.arange(960)
        for slot in (96, 108, 178, 216, 224):
            image = np.asarray(art.render(slot * TICK, slot))
            tide = art._tide(art.frame, art._level)
            left, right = art.hulls[art.frame].T
            hull = (x >= left[:, None]) & (x < right[:, None])
            bank = x < 2 * np.repeat(art.shore, 2)[:, None]
            water = tide[516:582]
            lamps = (water[:, :, 0] > water[:, :, 2]) & (water[:, :, 0] > 90)
            protected = hull | bank | lamps
            np.testing.assert_array_equal(image[516:582][protected], water[protected])

    def test_both_sky_paths_match_the_original_rgba_blend(self):
        from PIL import Image

        art = Harbour()
        self.addCleanup(art.close)
        for slot in (1, 32, 80, 159, 161, 240, 319):
            canvas = art._tide(35, 40)
            old = Image.fromarray(canvas).copy()
            sky = Image.fromarray(art.data[f"sky{slot}"]).resize((960, 350), Image.Resampling.NEAREST)
            old.paste(sky, (0, 0), sky)
            old.putalpha(255)
            art._sky(canvas, slot)
            np.testing.assert_array_equal(canvas, np.asarray(old))

    def test_cached_paper_matches_full_resolution_ink_and_transparent_edges(self):
        from PIL import Image

        art = Harbour()
        self.addCleanup(art.close)
        drawing = panels.desktop("File", "settings", True, False)[0]
        paper = Paper(drawing, art.types)
        pixels = drawing.repeat(2, 0).repeat(2, 1)
        text = art.types[pixels]
        shadow = np.roll(text, (1, 1), (0, 1))
        highlight = np.roll(text, (-1, -1), (0, 1))
        inks = pixels + np.where(shadow, 256, np.where(highlight, 512, 0))
        for fold in (0, 44, 45, 80, 131, 132, 160, 80, 0):
            palette, switch = art.paper[fold], art.switch[fold]
            layer = palette[inks].view("u1").reshape(600, 960, 4)
            layer[6:32, 918:944, :3] = switch
            layer[pixels == 255] = (1, 2, 3, 255)
            frame = Image.new("RGBA", (960, 600), (1, 2, 3, 255))
            paper.draw(frame, palette, switch)
            np.testing.assert_array_equal(np.asarray(frame), layer)
            if fold in (0, 160):
                self.assertIsNone(paper.inks)

    def test_orbit_continues_forward_and_only_reverses_before_halfway(self):
        for night in (False, True):
            with self.subTest(night=night):
                orbit = Orbit(night)
                start = HALF_TURN * night
                self.assertTrue(orbit.switch(0))
                self.assertEqual(orbit.slot(1), start + 50)
                self.assertTrue(orbit.switch(1))
                self.assertEqual(orbit.slot(1.2), start + 40)
                self.assertEqual(orbit.slot(2.1), start)
                self.assertTrue(orbit.switch(3))
                self.assertFalse(orbit.switch(3 + 81 * TICK))
                self.assertFalse(orbit.switch(6))
                self.assertEqual(orbit.slot(6.3), HALF_TURN - start)
                self.assertTrue(orbit.switch(7))
                self.assertEqual(orbit.slot(8), HALF_TURN - start + 50)
                self.assertEqual(orbit.slot(10.3), start)

    def test_exact_halfway_is_committed(self):
        orbit = Orbit(True)
        orbit.switch(0)
        self.assertFalse(orbit.switch(1.6))
        self.assertFalse(orbit.night)

    def test_real_parallel_stages_do_not_complete_one_another(self):
        states = transfer.states(
            {"image": (1, 1), "scenery": (42, 1000), "music": (1, 1), "scenes": (1, 3)}
        )
        self.assertEqual(
            states, ("done", "active", "done", "active", "pending", "pending")
        )
        self.assertEqual(transfer.details(states).shape, (80, 199))

    def test_both_arcs_and_paper_are_independent_of_tide_phase(self):
        desk = Desktop(False, "Preview")
        self.addCleanup(desk.close)
        for t in (0.0, 0.26, 0.81, 1.6, 2.1, 3.18, 3.2, 3.89, 4.8, 5.8, 6.38, 6.4):
            if t in (0.0, 3.2):
                desk.orbit.switch(t)
            frame = desk.render(t, "home", installed=True)
            self.assertEqual(frame.size, (960, 600))
            self.assertEqual(desk.hit(350, 80), "play")
            self.assertEqual(desk.hit(465, 8), "theme")
            self.assertEqual(desk.art.frame, int(t / 0.08) % 120)
        self.assertEqual(desk.slot, 0)
        self.assertEqual(desk.hit(222, 95), "theme")
        for t in (9.59, 9.61, 19.22, 170.0):
            desk.render(t, "home", installed=True)
        self.assertEqual(desk.art.frame, int(170 / 0.08) % 120)

    def test_all_messages_and_long_image_names_fit_the_desktop(self):
        portrait = np.full((32, 32), 255, np.uint8)
        for error in PROBLEMS.values():
            art, (_, _, r, b), _, _ = panels.sheet(
                "error", portrait, "", error=error, log=True
            )
            self.assertLess(b + 2, 300)
            self.assertTrue((art[:, r + 3 :] == 255).all())
        image = Path("a" * 230) / ("b" * 160 + ".hfs")
        art, box, hits, default = panels.sheet("setup", portrait, "", image=image)
        self.assertEqual(default, "use")
        self.assertTrue((art[:, box[2] + 3 :] == 255).all())
        self.assertTrue(panels.fit(image.name, 46, True).endswith(".hfs"))

    def test_two_executables_and_headless_commands(self):
        for system, name, args, expected in [
            ("win32", "PoP2Mac.exe", [], []),
            ("win32", "PoP2 Launcher.exe", [], ["--launcher"]),
            ("linux", "PoP2Mac", [], []),
            ("linux", "PoP2 Launcher", [], ["--launcher"]),
            ("linux", "PoP2 Launcher", ["--launcher"], ["--launcher"]),
            ("darwin", "PoP2Mac", [], []),
            ("darwin", "PoP2Mac", ["--launcher"], ["--launcher"]),
        ]:
            with (
                self.subTest(system=system, executable=name, args=args),
                patch.object(packaged_app.sys, "executable", name),
                patch.object(packaged_app.sys, "platform", system),
                patch("run_game.main") as main,
                patch("pop2.prepare_game.prepare", return_value=0) as prepare,
                patch("pop2.worker_app.main") as worker,
            ):
                packaged_app.main(args)
                main.assert_called_once_with(expected)
                packaged_app.main([*args, "--prepare", "--game=x.dsk"])
                prepare.assert_called_once_with(["--game=x.dsk"])
                packaged_app.main([*args, "--check-assets", "my install"])
                worker.assert_called_once_with(["--check-assets", "my install"])
                main.assert_called_once_with(expected)

    def test_x11_chooser_accepts_mixed_case_images(self):
        interp = tk.Tcl()
        with patch.object(app.sys, "platform", "linux"):
            (_, patterns), _ = app.image_filetypes()
        self.assertTrue(patterns.startswith("*.iso *.hfs"))
        for name in ("PRINCECD.ISO", "pop2.hfs", "Prince.HfV", "backup.DsK", "IMG.img", "Game.DMG"):
            self.assertTrue(any(interp.call("string", "match", pattern, name)
                                for pattern in patterns.split()), name)
        self.assertFalse(any(interp.call("string", "match", pattern, "game.zip")
                             for pattern in patterns.split()))

    def test_installed_game_bypasses_launcher_unless_requested(self):
        with (
            patch.object(run_game, "dependency_errors", return_value=[]),
            patch.object(run_game, "missing_assets", return_value=[]),
            patch.object(run_game, "setup_game") as setup,
            patch.object(run_game, "launch_game") as play,
            patch.object(app, "Launcher") as windows,
        ):
            run_game.main([])
            setup.assert_not_called()
            windows.assert_not_called()
            play.assert_called_once_with(False)
            first, second = Mock(), Mock()
            first.desk.preferred = (120, 45)
            root = first.run.return_value
            second.run.return_value = None
            windows.side_effect = [first, second]
            run_game.main(["--launcher"])
            self.assertEqual(play.call_count, 2)
            play.assert_called_with(False, root=root, return_to_launcher=True)
            windows.assert_called_with(
                run_game.PROJECT, (), root=root, returning=True, preferred=(120, 45)
            )

    def test_both_magic_cues_preserve_the_four_db_mix_and_get_the_score_lift(self):
        sound = app.Sounds(Path("."), preferences.Preferences(master_percent=50))
        # Measure the actual PCM of the same sweep before and after the lift.
        samples = np.sin(np.arange(24000) * 0.19) * 18000
        source = Mock()
        source.get_raw.return_value = samples.astype("<i2").repeat(2).tobytes()
        sound.mixer = Mock()
        sound.mixer.get_init.return_value = (48000, -16, 2)

        def render(key):
            out = Mock()
            sound.mixer.Sound.side_effect = [source, out]
            self.assertIs(sound._music(key), out)
            out.set_volume.assert_called_once_with(0.5)
            return np.frombuffer(sound.mixer.Sound.call_args.kwargs["buffer"], "<i2")

        for key in ("night", "day"):
            with patch("pop2.launcher.sounds.MUSIC_LIFT", 1.0):
                with patch.dict(sound.MUSIC, {key: (24, 0.08)}):
                    original = render(key)
                boosted = render(key)
            np.testing.assert_allclose(boosted, original * 10 ** (4 / 20), atol=1.3, rtol=0)
            self.assertGreater(np.max(np.abs(boosted)), 1000)
            np.testing.assert_allclose(render(key), boosted * 10 ** (5 / 20), atol=1.4, rtol=0)

    def test_magic_follows_loud_score_and_keeps_quiet_or_muted_balance(self):
        settings = preferences.Preferences(master_percent=50)
        sound = app.Sounds(Path("."), settings)
        sound.mixer = Mock()
        bed = app.Bed(sound, settings, False)
        bed.start -= 4
        bed.clip = bed.channel = bed.day_channel = Mock()
        bed.lift = score.SCORE_GAIN
        for key in ("night", "day"):
            sound.clips[key] = clip = Mock()
            for value, expected in ((100, 64), (75, 50), (50, 36), (0, 36), (100, 64)):
                bed.level = value
                bed.shown = bed._target(False)
                bed.paint(False)
                sound.last_magic = float("-inf")
                clip.reset_mock()
                sound.play(key)
                clip.set_volume.assert_called_once_with(expected / 128)
                clip.play.assert_called_once_with()
        bed.stop()
        self.assertEqual(sound.music_level, 0)

    def test_score_gets_one_shared_gain_with_headroom_and_no_clipping(self):
        mixer = Mock()
        for peak, expected in ((9000, 100 / 72), (27000, 32767 / 27000), (32768, 1.0)):
            with self.subTest(peak=peak):
                originals = (
                    np.array([-peak, peak - 1, 0, 1], "<i2"),
                    np.arange(-500, 500, dtype="<i2"),
                )
                mixer.Sound.side_effect = [StereoClip(p.tobytes()) for p in originals]
                pair, gain = score._decode(
                    mixer, score.MUSIC_DIR / "Harbour.flac", score.MUSIC_DIR / "Daylight.flac"
                )
                self.assertAlmostEqual(gain, expected)
                for clip, source in zip(pair, originals):
                    np.testing.assert_allclose(
                        np.frombuffer(clip, "<i2"), source * expected, atol=0.5, rtol=0
                    )

    def test_slider_reaches_previous_full_level_at_midpoint_and_five_db_at_max(self):
        prefs = preferences.Preferences()
        sound = app.Sounds(Path("."), prefs)
        sound.mixer = Mock()
        bed = app.Bed(sound, prefs, False)
        bed.start -= 4
        bed.clip, bed.channel, bed.day_channel = Mock(), Mock(), Mock()
        bed.lift = score.SCORE_GAIN
        self.assertEqual(bed.level, 50)
        bed.shown = bed._target(False)
        for daylight in (0, 1):
            bed.daylight = daylight
            channel = bed.day_channel if daylight else bed.channel
            levels = []
            for value in range(101):
                bed.level = value
                for _ in range(4):
                    bed.last -= 0.15
                    bed.paint(False)
                self.assertFalse(bed.fading(False))
                levels.append(channel.set_volume.call_args.args[0] * bed.lift)
            self.assertEqual(levels[0], 0)
            self.assertTrue(np.all(np.diff(levels) > 0))
            self.assertAlmostEqual(levels[50], 100 / 128)
            self.assertAlmostEqual(20 * np.log10(levels[100] / levels[50]), 5, places=2)
        for _ in range(8):
            bed.last -= 0.15
            bed.paint(True)
        self.assertEqual(bed.balance, (0, 0))
        self.assertTrue(bed.fading(False))

    def test_launcher_uses_the_bundled_pair_even_with_one_stray_preview(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            settings = preferences.Preferences()
            sound = app.Sounds(path, settings)
            (path / "Harbour.wav").touch()
            bed = app.Bed(sound, settings, False)
            self.assertTrue(bed.available)
            self.assertEqual(bed.night_path.name, "Harbour.flac")
            self.assertEqual(bed.day_path.name, "Daylight.flac")
            self.assertTrue((bed.night_path.parent / "CREDITS.txt").is_file())
            with patch("pop2.launcher.bed.MUSIC_DIR", path):
                (path / "Daylight.flac").touch()
                self.assertFalse(app.Bed(sound, settings, False).available)

    def test_background_tracks_start_once_and_follow_the_orbit(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)
            settings = preferences.Preferences()
            sound = app.Sounds(path, settings)
            sound.mixer = Mock()
            (path / "Harbour.wav").touch()
            (path / "Daylight.wav").touch()
            night, day = Mock(), Mock()
            sound.mixer.Sound.return_value.get_length.return_value = 108.0
            sound.mixer.Channel.side_effect = [night, day]
            bed = app.Bed(sound, settings, False)
            self.assertEqual(
                (bed.night_path, bed.day_path), (path / "Harbour.wav", path / "Daylight.wav")
            )
            bed.start -= 4
            bed.paint(False)
            bed.loading.result(timeout=5)
            orbit = Orbit(True)
            self.assertTrue(orbit.switch(0))
            for t, balance in ((0, (100, 0)), (3.3, (0, 100))):
                bed.follow(orbit, t)
                for _ in range(5):
                    bed.last -= 0.15
                    bed.paint(False)
                self.assertEqual(bed.balance, balance)
            night.play.assert_called_once_with(bed.clip, -1)
            day.play.assert_called_once_with(bed.day_clip, -1)
            self.assertEqual(bed.lift, 1.0)
            night.get_volume.return_value = 0
            day.get_volume.return_value = 100 / 128
            bed.fade()
            night.stop.assert_called_once()
            day.fadeout.assert_called_once_with(215)

    def test_deferred_music_follows_latest_theme_and_does_not_start_muted(self):
        settings = preferences.Preferences()
        sound = app.Sounds(Path("."), settings)
        sound.mixer = Mock()
        bed = app.Bed(sound, settings, False)
        gate = Event()
        self.addCleanup(bed.stop)
        self.addCleanup(gate.set)

        def delayed_sound(path):
            if not gate.wait(5):
                raise TimeoutError("Music decode blocked the UI")
            return StereoClip(192)

        sound.mixer.Sound.side_effect = delayed_sound
        bed.start -= 4
        bed.paint(False)
        pending = bed.loading
        self.assertFalse(pending.done())
        bed.follow(Orbit(False), 0)
        bed.paint(False)
        self.assertIs(bed.loading, pending)
        bed.level = 0
        gate.set()
        pending.result(timeout=5)
        bed.paint(False)
        sound.mixer.Channel.assert_not_called()
        bed.level = 50
        bed.last -= 0.15
        bed.paint(False)
        self.assertEqual(bed.balance[0], 0)
        self.assertGreater(bed.balance[1], 0)
        self.assertEqual(sound.mixer.Sound.call_count, 2)

    def test_missing_decoder_and_unequal_lengths_leave_the_launcher_usable(self):
        settings = preferences.Preferences()
        for error in (True, False):
            with self.subTest(error=error):
                sound = app.Sounds(Path("."), settings)
                sound.mixer = Mock()
                if error:
                    sound.mixer.Sound.side_effect = OSError("Decoder unavailable")
                else:
                    sound.mixer.Sound.side_effect = [StereoClip(432), StereoClip(428)]
                bed = app.Bed(sound, settings, False)
                bed.start -= 4
                bed.paint(False)
                bed.loading.exception(timeout=5)
                bed.paint(False)
                self.assertFalse(bed.available)
                self.assertIsNone(bed.loading)
                sound.mixer.Channel.assert_not_called()

    def test_entry_still_plays_the_whole_desert_stone_cue(self):
        sound = app.Sounds(
            Path("."), SimpleNamespace(launcher_sounds=True, master_percent=50)
        )
        sound.mixer = Mock()
        clip = sound._music("enter")
        sound.mixer.Sound.assert_called_once_with(str(sound.folder / "cue-46.wav"))
        clip.set_volume.assert_called_once_with(0.43 / 2)

    def test_return_keeps_both_channels_and_fades_before_the_eighth_note(self):
        sound = app.Sounds(
            Path("."), SimpleNamespace(launcher_sounds=True, master_percent=50)
        )
        sound.mixer = Mock()
        sound.mixer.get_init.return_value = (48000, -16, 2)
        source, shortened = Mock(), Mock()
        source.get_raw.return_value = np.tile(
            np.array([3200, -1600], dtype="<i2"), (48000, 1)
        ).tobytes()
        sound.mixer.Sound.side_effect = [source, shortened]
        clip = sound._music("return")
        self.assertEqual(
            sound.mixer.Sound.call_args_list[0].args,
            (str(sound.folder / "cue-47.wav"),),
        )
        self.assertIs(clip, shortened)
        pcm = np.frombuffer(
            sound.mixer.Sound.call_args.kwargs["buffer"], "<i2"
        ).reshape(-1, 2)
        self.assertEqual(pcm.shape, (44640, 2))  # 930 ms
        self.assertTrue((pcm[:39840] == (1000, -500)).all())  # 830 ms at audition gain
        np.testing.assert_array_equal(pcm[-2400], (500, -250))
        np.testing.assert_array_equal(pcm[-1], (0, 0))
        clip.set_volume.assert_called_once_with(0.5)

    def test_return_opens_from_black_and_restores_the_panel(self):
        desk = Desktop(True, "Preview")
        self.addCleanup(desk.close)
        desk.preferred = (130, 60)
        desk.animate("return", 0)

        def frame(t):
            return desk.render(t, "home", installed=True).convert("RGB")

        self.assertIsNone(frame(0).getbbox())
        self.assertIsNotNone(frame(0.35).getbbox())
        self.assertIsNone(desk.hit(230, 96))
        frame(0.75)
        self.assertEqual(desk.finish(0.9), "return")
        frame(0.9)
        self.assertEqual(desk.hit(230, 96), "play")


class HiddenLauncherTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(str(error))
        self.root.withdraw()
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        for p in (
            patch.object(preferences, "PREFERENCES_PATH", self.project / "prefs.json"),
            patch("pop2.launcher.bed.MUSIC_DIR", self.project / "missing"),
            patch.object(app, "system_theme", return_value="night"),
            patch.object(app.Sounds, "play"),
        ):
            p.start()
            self.addCleanup(p.stop)
        self.window = app.Launcher(self.project, root=self.root)
        self.desk = self.window.desk
        self.addCleanup(self.close)

    def close(self):
        if self.window is None:
            self.root.destroy()
            return
        self.window.task = None
        self.window.quit()
        self.window.run()

    def point(self, x, y):
        w, h = self.window.size
        return SimpleNamespace(
            x=round((x + 0.5) * w / 480), y=round((y + 0.5) * h / 300)
        )

    def click(self, x, y, double=False):
        event = self.point(x, y)
        (self.window.double if double else self.window.down)(event)
        self.window.up(event)

    def finish(self):
        self.desk.started -= 1.1
        self.window.repaint()

    def key(self, name, state=0):
        try:
            return self.window.key(SimpleNamespace(keysym=name, state=state))
        finally:
            self.window.keys.discard(name)

    def test_command_and_option_do_not_trigger_plain_launcher_keys(self):
        keys = SimpleNamespace(platform="darwin")
        with patch.object(app, "sys", keys), patch("pop2.window_controls.sys", keys):
            for modifier in (8, 16):
                self.assertIsNone(self.key('Tab', modifier))
                self.assertIsNone(self.key('t', modifier))
            self.assertEqual(self.key('Tab'), 'break')
            self.assertEqual(self.desk.focus, 'play')

    def test_tab_arrows_and_space_work_with_windows_num_lock(self):
        # A display poll during the key handler must still use the host OS.
        self.window.next_display_check = 0
        keys = SimpleNamespace(platform="win32")
        with patch.object(app, "sys", keys), patch("pop2.window_controls.sys", keys):
            self.assertEqual(self.key("Tab", 8), "break")
            self.assertEqual(self.desk.focus, "play")
            self.key("Right", 8)
            self.assertEqual(self.desk.focus, "files")
            self.key("Right", 8)
            self.key("Return", 8)
            self.assertEqual(self.window.page, "settings")
            self.key("Tab", 8)
            self.assertEqual(self.desk.focus, "day")
            self.key("Right", 8)
            self.assertEqual(self.desk.focus, "night")
            self.key("Tab", 9)
            self.assertEqual(self.desk.focus, "day")
            self.key("Up", 8)
            self.assertEqual(self.desk.focus, "theme")
            self.key("Escape", 8)
            self.assertEqual(self.window.page, "home")
            self.assertEqual(self.desk.focus, "settings")
            self.key("Tab", 0x10)
            self.key("Left", 4)
            self.assertEqual(self.desk.focus, "settings")

    def test_cancelled_menu_cannot_trigger_its_old_command(self):
        self.window.action("File")
        self.window.repaint()
        self.desk.focus = "quit"
        self.key("Escape")
        self.assertIsNone(self.desk.menu)
        self.key("Return")
        self.assertFalse(self.window.stopped)
        self.assertEqual(self.desk.menu, "File")
        self.assertEqual(self.desk.focus, "play")
        self.key("Right")
        self.assertEqual(self.desk.menu, "Help")
        self.assertEqual(self.desk.focus, "help")
        self.key("Down")
        self.key("space")
        self.assertEqual(self.window.page, "keys")
        self.key("Escape")
        self.assertEqual(self.window.page, "home")

    def test_keyboard_menu_skips_disabled_import_actions_and_separators(self):
        with patch.object(app, "Thread"):
            self.window.start(self.project / "game.hfs")
        self.window.repaint()
        for _ in range(12):
            self.key("Tab")
            if self.desk.focus == "File":
                break
        self.key("Down")
        self.assertEqual(self.desk.menu, "File")
        self.assertEqual(self.desk.focus, "settings")
        self.key("Up")
        self.assertEqual(self.desk.focus, "quit")
        self.key("Tab")
        self.assertEqual(self.desk.focus, "settings")
        self.key("Left")
        self.assertEqual(self.desk.menu, "dome")
        self.assertEqual(self.desk.focus, "about")
        self.key("Return")
        self.key("Escape")
        self.assertEqual(self.window.page, "progress")
        self.assertFalse(self.window.stopping)

    def enable_music_controls(self):
        # Simulate the controls without opening an audio device.
        self.window.bed.gain = 0
        self.window.bed.available = True

    def test_music_slider_saves_drag_and_pending_keyboard_choice_on_close(self):
        self.window.action("settings")
        self.window.repaint()
        self.assertNotIn("volume", self.desk.hits)
        self.assertNotIn("mute", self.desk.hits)
        self.enable_music_controls()
        self.window.repaint()
        box = self.desk.hits["volume"]
        self.assertEqual(self.window.bed.level, 50)
        self.click(panels.music_x(box, 23), (box[1] + box[3]) // 2)
        self.assertEqual(preferences.load_preferences().launcher_music_percent, 23)
        self.key("Right", 1)
        self.assertEqual(self.window.bed.level, 28)
        self.key("Home")
        self.window.quit()
        self.assertEqual(preferences.load_preferences().launcher_music_percent, 0)

    def test_music_waves_retrace_on_a_second_click_and_leave_the_bar_alone(self):
        self.enable_music_controls()

        on = np.asarray(self.window.frame(0).crop((856, 0, 900, 36)))
        # Only the 5x9 logical pixels to the right of the speaker may change.
        symbol = np.zeros(on.shape[:2], dtype=bool)
        symbol[10:28, 24:34] = True

        def mark(t):
            image = np.asarray(self.window.frame(t).crop((856, 0, 900, 36)))
            np.testing.assert_array_equal(image[~symbol], on[~symbol])
            return image[symbol].tobytes()

        with patch.object(self.window, "now", return_value=0):
            self.click(439, 9)
        self.assertEqual(self.window.bed.level, 0)
        self.assertAlmostEqual(self.desk.next_frame(0), MUTE_STEP)
        frames = [mark(i * MUTE_STEP) for i in range(len(panels.MUSIC_MARKS))]
        self.assertEqual(len(set(frames)), len(frames))
        self.assertEqual(frames[0], on[symbol].tobytes())
        self.assertEqual(frames[-1], mark(0.5))
        self.assertAlmostEqual(self.desk.next_frame(0.5), 0.56)

        with patch.object(self.window, "now", return_value=1):
            self.click(439, 9)
        self.assertEqual(self.window.bed.level, 50)
        self.assertEqual(mark(1 + MUTE_STEP), frames[-2])
        reverse_at = 1 + 2 * MUTE_STEP
        self.assertEqual(mark(reverse_at), frames[-3])
        with patch.object(self.window, "now", return_value=reverse_at):
            self.click(439, 9)
        self.assertEqual(mark(reverse_at), frames[-3])
        self.assertEqual(mark(reverse_at + MUTE_STEP), frames[-2])
        self.assertEqual(mark(reverse_at + 2 * MUTE_STEP), frames[-1])

    def test_bar_mute_restores_the_slider_without_ringing_or_changing_theme(self):
        self.enable_music_controls()
        self.window.action("settings")
        self.window.repaint()
        box = self.desk.hits["volume"]
        self.click(panels.music_x(box, 37), (box[1] + box[3]) // 2)
        self.key("Right")
        self.window.sound.play.reset_mock()
        self.assertEqual(self.desk.hit(449, 8), "mute")
        self.assertEqual(self.desk.hit(450, 8), "theme")
        self.click(439, 9)
        self.assertTrue(self.desk.orbit.night)
        self.assertTrue(self.window.sound.enabled)
        self.window.sound.play.assert_not_called()
        saved = preferences.load_preferences()
        self.assertEqual(saved.launcher_music_percent, 0)
        self.assertEqual(saved.launcher_music_resume_percent, 38)

        # A new window (also used after Play) starts muted and remembers 38%.
        self.close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = app.Launcher(self.project, root=self.root)
        self.desk = self.window.desk
        self.enable_music_controls()
        self.window.repaint()
        self.assertEqual(self.window.bed.level, 0)
        self.key("Tab", 1)
        self.assertEqual(self.desk.focus, "theme")
        self.key("Left")
        self.assertEqual(self.desk.focus, "mute")
        self.key("space")
        self.assertEqual(self.desk.focus, "mute")
        self.assertEqual(self.window.bed.level, 38)
        self.assertEqual(preferences.load_preferences().launcher_music_percent, 38)

    def test_bar_mute_on_collapsed_launcher_and_during_theme_transition(self):
        self.enable_music_controls()
        self.window.repaint()
        self.click(465, 9)
        self.assertFalse(self.desk.orbit.night)
        self.click(439, 9)
        self.assertEqual(self.window.bed.level, 0)
        self.assertFalse(self.desk.orbit.night)
        self.window.action("minimize")
        self.finish()
        self.assertTrue(self.desk.minimized)
        self.window.keyboard_menu("File")
        self.assertNotIn("mute", self.desk.controls())
        self.assertNotEqual(self.desk.default, "mute")
        self.click(439, 9)
        self.assertIsNone(self.desk.menu)
        self.assertTrue(self.desk.minimized)
        self.assertEqual(self.window.bed.level, 50)

    def test_keyboard_toggle_keeps_selection_and_held_enter_only_acts_once(self):
        self.window.action("settings")
        self.window.repaint()
        for _ in range(4):
            self.key("Tab")
        self.assertEqual(self.desk.focus, "sounds")
        self.key("space")
        self.assertFalse(self.window.sound.enabled)
        self.assertEqual(self.desk.focus, "sounds")
        self.key("Tab")
        event = SimpleNamespace(keysym="Return", state=0)
        self.window.key(event)
        self.window.key(event)
        self.assertEqual(self.window.page, "home")
        self.assertIsNone(self.desk.motion)

    def finish_import(self):
        deadline = monotonic() + 5
        while self.window.task and monotonic() < deadline:
            self.window.poll()
            if self.window.task:
                sleep(0.005)
        self.assertIsNone(self.window.task)
        self.window.repaint()

    def test_about_opens_the_port_repository_or_shows_its_url(self):
        repository = "https://github.com/Pessegos/prince-of-persia-2-macintosh-native"
        self.window.action("about")
        self.window.repaint()
        self.assertNotEqual(self.desk.hit(400, 142), "github")
        with patch.object(app.webbrowser, "open", return_value=True) as visit:
            self.click(426, 142)
            visit.assert_called_once_with(repository, new=2)
        with (
            patch.object(app.webbrowser, "open", return_value=False),
            patch.object(app.messagebox, "showinfo") as info,
        ):
            self.click(426, 142)
            info.assert_called_once_with("GitHub", f"Visit {repository}", parent=self.root)
        self.assertEqual(self.window.page, "about")

    def test_linux_bundle_opens_the_repo_with_the_desktops_libraries(self):
        repository = "https://github.com/Pessegos/prince-of-persia-2-macintosh-native"
        self.window.action("about")
        self.window.repaint()
        with (
            patch.object(app.sys, "platform", "linux"),
            patch.object(app.sys, "frozen", True, create=True),
            patch.dict("os.environ", {"LD_LIBRARY_PATH": "/game/_internal",
                                      "LD_LIBRARY_PATH_ORIG": "/desktop"}),
            patch.object(app.webbrowser, "open") as browser,
            patch("shutil.which", return_value="/usr/bin/xdg-open") as which,
            patch("pop2.desktop_files.subprocess.Popen") as launch,
        ):
            self.click(426, 142)
            browser.assert_not_called()
            self.assertEqual(launch.call_args.args[0], ["xdg-open", repository])
            self.assertEqual(launch.call_args.kwargs["env"]["LD_LIBRARY_PATH"], "/desktop")
            which.return_value = None
            self.click(426, 142)
            self.assertEqual(launch.call_args.args[0], ["gio", "open", repository])
            self.assertEqual(launch.call_args.kwargs["env"]["LD_LIBRARY_PATH"], "/desktop")
            launch.side_effect = FileNotFoundError()
            with patch.object(app.messagebox, "showinfo") as info:
                self.click(426, 142)
                info.assert_called_once_with("GitHub", f"Visit {repository}", parent=self.root)

    def test_same_window_survives_close_quit_and_alt_f4_without_live_game_hooks(self):
        root = self.root
        app_window.route_mac_quit(root)
        errors = []
        root.report_callback_exception = lambda _kind, error, _trace: errors.append(error)
        root.update_idletasks()  # Let Tk create the initial native frame while withdrawn.
        initial = root.winfo_id(), root.wm_frame(), root.bindtags()
        outside = root.after(60000, self.fail)
        try:
            for how in ("close", "quit", "alt-f4", "mac-quit"):
                with self.subTest(how=how):
                    self.window.play = True
                    self.window.quit()
                    self.assertIs(self.window.run(), root)
                    self.window = None
                    game = WindowControls()
                    # The window can lose focus during handoff. This fixture
                    # has no live ScenePrototype to clear its gameplay keys.
                    game.clear_keys = Mock()
                    game.presence = Mock()
                    game.ghost = SimpleNamespace(loading=Mock())
                    game.paused = True
                    game.fullscreen = False
                    game.game_menu = game.native_viewport = None
                    game.window_keys_down = set()
                    game.create_window("Game", root=root)
                    game.focus_out(SimpleNamespace(widget=root))
                    game.clear_keys.assert_called()
                    game.bitmap_presenter = presenter = Mock()
                    game_timer = root.after(60000, self.fail)
                    game.ghost_after_id = root.after(60000, self.fail)
                    if how == "close":
                        root.after_idle(
                            lambda: root.tk.call(root.protocol("WM_DELETE_WINDOW"))
                        )
                    elif how == "quit":
                        root.after_idle(game.apply_game_action, "quit")
                    elif how == "mac-quit":
                        root.after_idle(root.tk.call, "::tk::mac::Quit")
                    else:
                        event = SimpleNamespace(keysym="F4", state=0x20000, char="")
                        root.after_idle(game.key_press_unrouted, event)
                    timeout = Mock(side_effect=root.quit)
                    root.after(2000, timeout)
                    game.run_from_launcher()
                    self.assertEqual(errors, [])
                    timeout.assert_not_called()
                    game.presence.configure.assert_called_once_with()
                    game.ghost.loading.cancel.assert_called_once_with()
                    self.assertIsNone(game.ghost_after_id)
                    presenter.close.assert_called_once_with()
                    self.assertEqual(root.winfo_children(), [])
                    self.assertNotIn(game_timer, game._pending_timers())
                    self.assertIn(outside, game._pending_timers())
                    self.assertFalse(root.bind("<Option-Return>" if app.sys.platform == 'darwin' else "<Alt-Return>"))
                    self.assertFalse(root.bind_class("DevelopmentInput", "<KeyPress>"))
                    self.window = app.Launcher(self.project, root=root, returning=True)
                    self.assertEqual(
                        (root.winfo_id(), root.wm_frame(), root.bindtags()), initial
                    )
                    self.assertEqual(self.window.desk.motion, "return")
                    self.window.sound.play.assert_called_with("return")
        finally:
            root.after_cancel(outside)

    def test_theme_saved_on_accept_not_on_late_click(self):
        self.assertEqual(preferences.load_preferences().launcher_theme, "night")
        self.click(222, 44)
        self.assertEqual(preferences.load_preferences().launcher_theme, "day")
        self.desk.orbit.started -= 2
        self.click(465, 8)
        self.assertEqual(preferences.load_preferences().launcher_theme, "day")
        self.window.sound.play.assert_called_once_with("day")
        self.window.action("sounds")
        self.assertFalse(preferences.load_preferences().launcher_sounds)

    def test_scenery_button_hover_press_and_single_click_return(self):
        w, d = self.window, self.desk
        self.root.update_idletasks()
        original = (self.root.winfo_id(), w.canvas.winfo_id(), w.size)
        w.now = lambda: 1.0
        button = self.point(413, 9)

        def sprite(t):
            return w.frame(t).crop((800, 0, 852, 36)).tobytes()

        idle = sprite(1.0)
        w.move(button)
        hover = sprite(1.15)
        w.now = lambda: 1.2
        w.down(button)
        self.assertEqual(len({idle, hover, sprite(1.2)}), 3)
        w.up(button)
        w.now = lambda: 1.7
        self.assertTrue(d.scene.active)
        self.assertEqual(w.frame(1.7).tobytes(), d.art.render(1.7, HALF_TURN).tobytes())
        self.assertEqual(d.controls(), [])
        self.assertIsNone(d.hit(350, 80))
        self.assertFalse(self.root.attributes("-fullscreen"))
        self.assertEqual(str(self.root["cursor"]), "")
        self.key("Return")
        self.click(350, 80)  # Play is directly behind the sky.
        self.assertFalse(d.scene.active)
        w.now = lambda: 2.2
        w.repaint()
        self.click(350, 80, double=True)
        self.assertEqual(d.hit(350, 80), "play")
        self.assertIsNone(d.motion)
        self.assertFalse(w.play)
        self.assertEqual((self.root.winfo_id(), w.canvas.winfo_id(), w.size), original)

    def test_hidden_panel_does_not_cover_the_sky_and_a_moving_disc_can_be_clicked(self):
        w, d = self.window, self.desk
        d.preferred = (155, 23)
        w.now = lambda: 1.0
        w.repaint()
        self.assertNotEqual(d.hit(222, 44), "theme")
        self.key("F11")
        w.now = lambda: 1.5
        w.repaint()
        moon = self.point(222, 44)
        w.move(moon)
        self.assertEqual(str(self.root["cursor"]), "hand2")
        self.click(222, 44)
        self.assertFalse(d.orbit.night)
        w.now = lambda: 2.1
        w.repaint()
        self.assertEqual(str(self.root["cursor"]), "")
        _, _, x, y = d.art.travel[d.slot]
        point = self.point(x, y)
        w.down(point)
        w.now = lambda: 2.4
        w.repaint()
        self.assertIsNone(d.hit(x, y))
        w.up(point)
        self.assertTrue(d.orbit.night)  # First half reverses.
        w.now = lambda: 3.5
        w.repaint()
        self.key("t")
        w.now = lambda: 6.0
        w.repaint()
        self.click(*d.art.travel[d.slot, 2:])
        self.assertFalse(d.orbit.night)  # Late press continues towards day.
        w.now = lambda: 7.0
        w.repaint()
        self.click(222, 95)
        self.assertTrue(d.orbit.night)
        self.assertTrue(d.scene.active)
        self.key("Escape")
        self.assertFalse(d.scene.active)
        self.assertEqual(d.preferred, (155, 23))

    def test_scenery_from_a_moved_icon_preserves_its_position_and_mute(self):
        w, d = self.window, self.desk
        self.enable_music_controls()
        w.bed.level = 50
        d.icon_positions = {"launcher": [50, 90]}
        d.minimized = True
        w.now = lambda: 1.0
        w.repaint()
        box = d.hits["restore"]
        d.focus = "mute"
        self.key("Left")
        self.assertEqual(d.focus, "scenery")
        self.key("space")
        self.assertEqual(d.scene.source, box)
        w.now = lambda: 1.6
        w.repaint()
        w.down(self.point(222, 44))
        w.up(self.point(12, 180))  # Drag away from the moon to cancel.
        self.assertTrue(d.scene.active)
        self.assertTrue(d.orbit.night)
        self.click(439, 9)
        w.now = lambda: 2.2
        w.repaint()
        self.assertEqual(d.hits["restore"], box)
        self.assertEqual(w.bed.level, 50)

    def test_import_finishes_in_scenery_and_waits_to_show_the_ready_animation(self):
        w, d = self.window, self.desk
        w.now = lambda: 1.0
        with patch.object(app, "Thread"):
            w.start(self.project / "game.hfs")
        w.repaint()
        self.click(413, 9)
        w.messages.put(("complete", None))
        w.repaint()
        w.now = lambda: 3.0
        w.repaint()
        self.assertTrue(w.completed)
        self.assertTrue(d.scene.active)
        self.assertIsNone(d.motion)
        self.key("Escape")
        self.assertIsNone(d.motion)
        w.now = lambda: 3.6
        w.repaint()
        self.assertEqual(d.motion, "ready")
        self.finish()
        self.assertEqual(w.page, "home")

    def test_hover_changes_the_pointer_without_clearing_the_bitmap(self):
        canvas = self.window.canvas
        # A canvas configuration makes Tk paint its black background over
        # the Windows bitmap, even when the next animation tick is far away.
        with (patch.object(canvas, "configure", wraps=canvas.configure) as configure,
              patch("pop2.tk_pointer.refresh_pointer") as refresh):
            for x, y, cursor in (
                (45, 8, "hand2"), (81, 8, "hand2"), (100, 100, ""),
                (350, 49, "fleur"), (350, 80, "hand2"), (465, 8, "hand2"),
            ):
                self.window.move(self.point(x, y))
                configure.assert_not_called()
                self.assertEqual(str(canvas["cursor"]), "")
                self.assertEqual(str(self.root["cursor"]), cursor)
            self.assertEqual(refresh.call_count, 4)
            self.window.play = True
            self.window.quit()
            self.assertIs(self.window.run(), self.root)
            self.window = None
            self.assertEqual(str(self.root["cursor"]), "")

    def test_drag_outline_shade_and_finder_restore(self):
        self.window.down(self.point(350, 49))
        self.window.move(self.point(200, 100))
        self.window.up(self.point(200, 100))
        self.assertEqual(self.desk.box[:2], (97, 94))
        self.assertEqual(self.desk.hit(200, 130), "play")
        self.click(200, 100, double=True)
        self.finish()
        self.assertTrue(self.desk.folded)
        self.assertIsNone(self.desk.hit(200, 130))
        self.click(110, 100)
        self.finish()
        self.assertFalse(self.desk.folded)
        self.click(110, 100)
        self.finish()
        self.assertTrue(self.desk.minimized)
        self.click(446, 50)
        self.assertEqual(self.desk.motion, "restore")
        self.finish()
        self.assertFalse(self.desk.minimized)
        self.assertEqual(self.desk.box[:2], (97, 94))

    def test_dragged_desktop_icons_keep_separate_positions_and_restore_origins(self):
        self.desk.preferred = (92, 82)
        self.window.repaint()

        def minimize():
            self.window.action("minimize")
            self.finish()
            return self.desk.hits["restore"]

        def move_icon(start, end):
            self.window.sound.play.reset_mock()
            self.window.down(self.point(*start))
            original = self.desk.paper
            before = np.asarray(self.window.frame(0))
            self.window.move(self.point(*end))
            self.assertIs(self.desk.paper, original)
            self.assertEqual(self.desk.hit(*start), "restore")
            dragging = self.window.frame(0)
            self.assertFalse(np.array_equal(dragging, before))
            self.assertEqual(dragging.getchannel("A").getextrema(), (255, 255))
            self.window.up(self.point(*end))
            self.assertTrue(self.desk.minimized)
            self.assertIsNone(self.desk.motion)
            self.assertEqual(self.desk.hit(*end), "restore")
            self.assertNotEqual(self.desk.hit(*start), "restore")
            self.window.sound.play.assert_not_called()

        minimize()
        move_icon((446, 46), (280, 104))
        launcher = self.desk.hits["restore"]
        self.assertEqual(launcher[:2], (255, 86))
        self.click(280, 104)
        self.assertEqual(self.desk.motion, "restore")
        self.assertEqual(self.desk.source, (264, 88, 295, 119))
        self.finish()
        self.assertEqual(self.desk.box[:2], (92, 82))

        self.window.action("files")
        self.window.repaint()
        minimize()
        move_icon((440, 63), (162, 161))  # Grab the floppy by its caption.
        files = self.desk.hits["restore"]
        self.assertEqual(files[:2], (142, 126))
        self.key("Return")
        self.assertEqual(self.desk.source, (155, 131, 180, 153))
        self.finish()
        self.assertEqual(self.window.page, "files")

        self.close()
        self.root = tk.Tk()
        self.root.withdraw()
        self.window = app.Launcher(self.project, root=self.root)
        self.desk = self.window.desk
        self.assertEqual(minimize(), launcher)
        self.window.show("setup")
        self.window.repaint()
        self.assertEqual(minimize(), files)

    def test_icon_drag_cancel_jitter_and_off_desktop_drop(self):
        self.window.action("minimize")
        self.finish()
        original = self.desk.hits["restore"]
        for cancel in (lambda: self.key("Escape"), lambda: self.window.focus_out(None)):
            self.window.down(self.point(445, 45))
            self.window.move(self.point(150, 100))
            cancel()
            self.window.up(self.point(150, 100))
            self.assertEqual(self.desk.hits["restore"], original)
            self.assertIsNone(self.desk.target)
            self.assertIsNone(self.desk.motion)
            self.assertFalse(self.desk.selected)
            self.assertEqual(preferences.load_preferences().launcher_icon_positions, {})

        self.window.down(self.point(445, 45))
        self.window.move(self.point(320, 100))
        self.window.move(self.point(445, 45))
        self.window.up(self.point(445, 45))
        self.assertIsNone(self.desk.motion)
        self.assertEqual(self.desk.hits["restore"], original)

        # A quick release outside the canvas need not have a motion event.
        self.window.down(self.point(445, 45))
        self.window.up(self.point(-20, -40))
        self.assertEqual(self.desk.hits["restore"][:2], (2, 21))
        self.assertEqual(self.desk.hit(12, 8), "dome")
        self.window.down(self.point(27, 38))
        self.window.up(self.point(520, 380))
        self.assertEqual(self.desk.hits["restore"][2:], (477, 297))
        self.window.down(self.point(450, 267))
        self.window.move(self.point(451, 266))
        self.window.up(self.point(451, 266))
        self.assertEqual(self.desk.motion, "restore")

    def test_display_changes_keep_the_panel_and_sample_the_drawn_pixels(self):
        from PIL import Image

        self.desk.preferred = (92, 82)
        self.window.action("settings")
        for area in (WorkArea(0, 0, 800, 552), WorkArea(0, 0, 1366, 696, 144, 24, 58),
                     WorkArea(-2560, 0, 0, 1380, 120), WorkArea(0, 0, 3840, 2064, 192)):
            with self.subTest(area=area), patch.object(app, "work_area", return_value=area):
                self.window.next_display_check = 0
                self.window.repaint()
                w, h = area.fit()[0]
                self.assertEqual((self.window.photo.width(), self.window.photo.height()), (w, h))
                self.assertEqual(self.desk.box[:2], (92, 82))
                self.assertEqual(self.window.page, "settings")
                # Resize actual per-pixel labels as the final frame is resized.
                labels = np.arange(480 * 300, dtype=np.int32).reshape(300, 480)
                pixels = Image.fromarray(labels.repeat(2, 0).repeat(2, 1))
                resized = np.asarray(pixels.resize((w, h), Image.Resampling.NEAREST))
                for x in range(w):
                    self.assertEqual(self.window.coords(SimpleNamespace(x=x, y=0))[0], resized[0, x])
                for y in range(h):
                    self.assertEqual(self.window.coords(SimpleNamespace(x=0, y=y))[1], resized[y, 0] // 480)
                self.assertEqual(self.window.coords(SimpleNamespace(x=-1, y=h))[1], 300)
                l, t, r, b = self.desk.hits["sounds"]
                enabled = self.window.sound.enabled
                self.click((l + r) // 2, (t + b) // 2)
                self.assertNotEqual(self.window.sound.enabled, enabled)

    def test_bitmap_redraw_and_remapping_at_native_size(self):
        from PIL import Image

        area = WorkArea(0, 0, 2560, 1368, 144, 24, 58)
        with (patch.object(app.sys, "platform", "win32"),
              patch.object(app, "work_area", return_value=area) as current,
              patch.object(self.window.canvas, "winfo_ismapped", return_value=True) as mapped,
              patch("pop2.bitmap_presenter.CanvasBitmap") as presenter):
            self.window.next_display_check = 0
            self.window.repaint()
            bitmap = presenter.return_value
            self.assertEqual(bitmap.present.call_args.args[0].size, (1440, 900))
            frame = self.window.frame(0)
            self.window.present(frame)
            expected = frame.resize((1440, 900), Image.Resampling.NEAREST).convert("RGB")
            self.assertEqual(bitmap.present.call_args.args[0].tobytes(), expected.tobytes())
            self.window.expose(None)
            bitmap.redraw.assert_called_once()
            current.return_value = WorkArea(0, 0, 1920, 1032)
            mapped.return_value = False
            self.window.next_display_check = 0
            self.window.repaint()
            bitmap.close.assert_called_once()
            self.assertIsNone(self.window.bitmap)
            self.assertEqual(self.window.photo.width(), 960)
            mapped.return_value = True
            presenter.return_value = native = Mock()
            self.window.present(frame)
            native.present.assert_called_once_with(frame, (0, 0))
            self.assertIsNone(self.window.photo)
            self.window.expose(None)
            native.redraw.assert_called_once()
            current.return_value = area
            presenter.return_value = large = Mock()
            self.window.next_display_check = 0
            self.window.repaint()
            native.close.assert_called_once()
            self.assertEqual(large.present.call_args.args[0].size, (1440, 900))

    def test_shortcuts_leave_the_market_and_meteors_on_their_own_clocks(self):
        with patch.object(self.desk.art, "shoot") as shoot:
            for key in ("e", "m", "M", "E"):
                self.window.key(SimpleNamespace(keysym=key, state=0))
            shoot.assert_not_called()
            self.assertFalse(hasattr(self.desk.art, "still"))
            self.desk.art.next_star = 0
            self.window.repaint()
            shoot.assert_called_once()

    def test_marker_tracks_the_accepted_theme_even_when_reversing(self):
        self.click(335, 125)

        def marker(x):
            frame = self.window.frame(self.window.now())
            return frame.getpixel((2 * x + 22, 180)) != frame.getpixel(
                (2 * x + 36, 180)
            )

        self.assertEqual((marker(260), marker(362)), (False, True))
        self.click(300, 90)
        self.assertEqual((marker(260), marker(362)), (True, False))
        self.click(405, 90)
        self.assertEqual((marker(260), marker(362)), (False, True))

    def test_help_and_settings_remain_accessible_during_import(self):
        with (
            patch.object(app, "Thread"),
            patch.object(app, "preflight", return_value=None),
        ):
            self.window.start(self.project / "game.hfs")
        self.window.repaint()
        for x, page in ((14, "about"), (79, "keys"), (42, "settings")):
            self.click(x, 8)
            self.assertNotIn("play", self.desk.hits)
            self.assertNotIn("files", self.desk.hits)
            l, t, r, b = self.desk.hits[page]
            self.click((l + r) // 2, (t + b) // 2)
            self.assertEqual(self.window.page, page)
            self.window.messages.put(("step", ("image", 1, 1)))
            self.window.repaint()
            self.assertEqual(self.window.percent, 3)
            self.window.action("close")
            self.window.repaint()
            self.assertEqual(self.window.page, "progress")
            self.assertIn("stop", self.desk.hits)
        self.window.installed = False
        self.click(42, 8)
        self.assertNotIn("choose", self.desk.hits)
        self.assertIn("settings", self.desk.hits)

    def test_picker_error_and_back_preserve_existing_installation(self):
        self.click(282, 125)
        self.assertEqual(self.window.page, "files")
        with patch.object(
            app.filedialog,
            "askopenfilename",
            return_value=str(self.project / "gone.hfs"),
        ):
            self.click(411, 150)
        self.finish_import()
        self.assertEqual(self.window.page, "error")
        self.assertEqual(self.window.error, PROBLEMS["unreadable"])
        self.window.action("close")
        self.assertEqual(self.window.page, "files")
        self.window.action("close")
        self.assertEqual(self.window.page, "home")

    def test_stop_during_image_check_then_use_image_rechecks_the_file(self):
        self.window.installed = False
        image = self.project / "game.hfs"
        image.touch()
        checking, release = Event(), Event()

        def slow_check(path, project):
            checking.set()
            release.wait(3)

        with (
            patch.object(app, "preflight", side_effect=slow_check),
            patch.object(app, "import_files") as extract,
        ):
            try:
                self.window.start(image)
                self.assertTrue(checking.wait(2))
                self.window.repaint()
                self.assertIn("stop", self.desk.hits)
                self.click(420, 139)
            finally:
                release.set()
            self.finish_import()
            extract.assert_not_called()
        self.assertEqual(self.window.page, "setup")
        self.assertEqual(self.window.offered, image)
        self.assertEqual(self.desk.default, "use")
        self.assertEqual(preferences.load_preferences().game_image, "")

        # If the file changed on disk, don't offer a broken image or an old log.
        image.write_bytes(b"PK\x03\x04")
        (self.project / "rendered").mkdir(exist_ok=True)
        (self.project / "rendered/setup.log").write_text("previous attempt")
        with patch.object(app, "import_files") as extract:
            self.click(415, 217)
            self.finish_import()
            extract.assert_not_called()
        self.assertEqual(self.window.error, PROBLEMS["archive"])
        self.assertNotIn("log", self.desk.hits)
        self.window.action("close")
        self.window.repaint()
        self.assertEqual(self.desk.default, "choose")
        self.assertNotIn("use", self.desk.hits)

    def test_theme_sound_waits_for_the_first_verified_installation(self):
        w = self.window
        w.installed = False
        with patch.object(app, "Thread"):
            w.start(self.project / "game.hfs")
        for stage in (0, app.transfer.DONE - 1):
            w.stage = stage
            self.desk.orbit.started -= 4
            w.switch()
        w.sound.play.assert_not_called()
        w.messages.put(("complete", ""))
        w.poll()
        w.sound.play.assert_called_once_with("ready")
        self.desk.orbit.started -= 4
        w.switch()
        w.sound.play.assert_called_with("day")

    def test_reimport_keeps_installed_theme_sounds_and_uses_only_cached_clips_during_replacement(self):
        w = self.window
        with patch.object(app, "Thread"):
            w.start(self.project / "game.hfs")
        w.switch()
        w.sound.play.assert_called_once_with("day")
        w.stage = app.transfer.DONE - 1
        w.sound.clips["day"] = object()
        for _ in range(2):
            self.desk.orbit.started -= 4
            w.switch()
        self.assertEqual([call.args for call in w.sound.play.call_args_list], [("day",), ("day",)])

    def test_busy_theme_switches_save_once_on_completion_or_cancellation(self):
        w = self.window
        for outcome in ("cancelled", "complete"):
            image = self.project / "game.hfs"
            with patch.object(app, "Thread"), patch.object(app, "remember", wraps=app.remember) as save:
                w.start(image)
                self.assertTrue(w.task.background_checks)
                for _ in range(3):
                    self.desk.orbit.started -= 4
                    w.switch()
                save.assert_not_called()
                w.messages.put((outcome, ""))
                w.poll()
                save.assert_called_once()
                choices = preferences.load_preferences()
                self.assertEqual(choices.launcher_theme, "day" if outcome == "cancelled" else "night")
                self.assertEqual(choices.game_image, "" if outcome == "cancelled" else str(image.resolve()))

    def test_mac_quit_waits_for_import_cancellation(self):
        app_window.route_mac_quit(self.root)
        with patch.object(app, "Thread"):
            self.window.start(self.project / "game.hfs")
        self.root.tk.call("::tk::mac::Quit")
        self.assertTrue(self.window.task.cancelled.is_set())
        self.assertFalse(self.window.stopped)
        self.window.messages.put(("cancelled", ""))
        self.window.poll()
        self.assertTrue(self.window.stopped)
        self.assertIsNone(self.window.task)

    def test_active_import_can_be_cancelled_without_forgetting_settings(self):
        with (
            patch.object(app, "Thread"),
            patch.object(app, "preflight", return_value=None),
        ):
            self.window.start(self.project / "game.hfs")
        self.window.task = Mock()
        self.window.messages = Queue()
        self.window.messages.put(("step", ("image", 1, 1)))
        self.window.messages.put(("step", ("scenery", 40, 100)))
        self.window.messages.put(("step", ("music", 1, 1)))
        self.window.repaint()
        self.assertTrue(self.window.expanded)
        self.assertEqual(self.window.stage, 1)
        self.assertEqual(self.window.percent, 39)
        self.click(280, 139)
        self.assertFalse(self.window.expanded)
        self.click(420, 139)
        self.window.task.cancel.assert_called_once()
        self.window.messages.put(("cancelled", ""))
        self.window.repaint()
        self.assertEqual(self.window.page, "home")
        self.assertEqual(preferences.load_preferences().game_image, "")

    def test_locked_install_can_retry_but_pending_restore_cannot_play(self):
        for issue, playable in (("locked", True), ("restore", False)):
            with patch.object(app, "Thread"):
                self.window.start(self.project / "replacement.hfs")
            self.window.messages.put(("error", (issue, "file still open")))
            self.window.repaint()
            self.assertEqual(self.window.error, PROBLEMS[issue])
            self.assertEqual(self.window.installed, playable)
            self.assertEqual(self.desk.default, "retry" if playable else "quit")
            self.window.action("close")
            self.window.repaint()
            self.assertEqual(self.window.page, "files" if playable else "setup")
            self.assertEqual(preferences.load_preferences().game_image, "")

    def test_menu_and_folder_shortcuts(self):
        self.click(42, 8)
        self.assertEqual(self.desk.menu, "File")
        l, t, r, b = self.desk.hits["settings"]
        self.click((l + r) // 2, (t + b) // 2)
        self.assertEqual(self.window.page, "settings")
        self.click(427, 175)
        self.assertEqual(self.window.page, "home")
        with (
            patch.object(app, "open_file") as opened,
            patch("pop2.save_game.SAVE_DIRECTORY", self.project / "saves"),
        ):
            self.click(378, 125)
            opened.assert_called_once_with(self.project / "saves")
            self.assertTrue((self.project / "saves").is_dir())
