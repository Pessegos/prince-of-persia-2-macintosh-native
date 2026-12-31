"""Untimed Hall chapters in MP4s, using synthetic frames and local PCM fixtures."""

from dataclasses import replace
from functools import partial
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np
from PIL import Image

from pop2.clip_audio import RATE, SAMPLES
from pop2.clip_mix import Mix
from pop2.clip_mp4 import export_mp4
from pop2.clip_scene_audio import SceneAudio
from pop2.clip_settings import Settings
from pop2.clip_story import CREDITS, INTRO, Scene, _player, _spans, movie_cues, prepare
from pop2.clip_video import Cancelled, Clip, StoryError, spans
from pop2.ghost_sound import MUSIC, START
from pop2.ghost_track import Track
from tests.test_ghost_track import TestResources, pose, segment


class Player:
    """A two-picture fade with a non-zero chapter origin."""

    time = 7
    revision = 0

    def advance(self, seconds):
        self.time += seconds
        self.revision = int(self.time >= 7 + 2 / 60 - 1e-9)

    def frame(self):
        image = Image.new('RGBA', (512, 384), (0, 20 + self.revision, 0, 255))
        image.putpixel((510, 0), (255, 0, 0, 255))
        return image


class ClosingPages(Player):
    time = 0
    done = False
    assets = SimpleNamespace(program=dict(song=10019, fade_ticks=1))

    def advance(self, seconds):
        self.time += seconds
        self.done = self.time >= 2 / 60 - 1e-9
        self.revision = int(self.done)


def player_for(chapter, options, audio):
    return ClosingPages() if chapter == CREDITS else Player()


class StoryExport(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / 'story.mp4'
        self.track = Track()
        segment(self.track, 13, [pose(2)])
        segment(self.track, 14, [pose(3, 6)])
        self.clip = Clip(self.track, TestResources(), 0, 11, full=True, story='victory')
        self.frames = list(spans(self.track, 0, 11, full=True))
        self.mix = Mix(self.track, ('effects',), directory=self.root)

    def test_partial_level_14_has_no_ending_and_clip_cannot_request_a_scene(self):
        with patch('pop2.clip_story.Scene.prepare', side_effect=lambda r, c, _: (r.position, c.key)):
            partial = replace(self.clip, story='run')
            self.assertEqual(prepare(partial, self.frames, self.mix, None), [(0, 'intro'), (5, 'tower')])
            self.assertEqual(prepare(self.clip, self.frames, self.mix, None),
                             [(0, 'intro'), (5, 'tower'), (11, 'happy'), (11, 'credits')])
            self.assertEqual(movie_cues([]), [])
            with self.assertRaises(StoryError):
                prepare(partial, [(0, 11)], self.mix, None)
        with patch('pop2.clip_video.encoder', return_value='helper'):
            for clip in (replace(self.clip, full=False), replace(self.clip, stop=10),
                         replace(self.clip, story='other.json')):
                with self.assertRaises(ValueError):
                    clip.export(self.path)
            with self.assertRaises(ValueError):
                self.clip.export(self.path.with_suffix('.avi'))

    def test_held_picture_has_bounded_packets_and_covers_the_final_fraction(self):
        self.assertEqual(list(_spans(Player(), 2.101)), [(0, 2), (2, 60), (62, 60), (122, 5)])

    def test_opening_uses_the_continuous_program_without_a_gameplay_pose_or_chapter_seek(self):
        audio = SceneAudio(self.mix)
        with patch('pop2.clip_story.IntroAssets') as assets, patch('pop2.clip_story.IntroPlayer') as intro:
            self.assertIs(_player(INTRO, {}, audio), intro.return_value)
        assets.assert_called_once_with(program_name='intro.json')
        intro.assert_called_once_with(assets.return_value, timing_audio=audio)

    def test_credits_run_all_four_pages_to_black_on_their_own_clock(self):
        from pop2.attract import CreditsPlayer

        program = dict(song=10019, hold_ticks=12, fade_ticks=3, dissolve_ticks=5)
        assets = SimpleNamespace(program=program, palette=[(v, v, v) for v in range(256)],
                                 pages=[Image.new('L', (512, 384), v) for v in (25, 50, 75, 100)])
        audio = SceneAudio(self.mix)
        with patch('pop2.attract.read_attract', return_value={}) as read, \
                patch('pop2.attract.CreditsAssets', return_value=assets):
            scene = Scene.prepare(SimpleNamespace(position=11), CREDITS, audio)
            self.assertEqual(read.call_args.args[0].name, 'attract.json')
            self.assertEqual(scene.cues[0], [(10019, 0, 69 / 60)])
            self.assertEqual(scene.ticks, 70)
            pages = set()
            clock = CreditsPlayer(assets)
            for frame, duration, sound in scene.pictures(audio):
                pages.add(clock.page_index)
                self.assertEqual(frame.getpixel((30, 30)), clock.frame().getpixel((29, 30))[:3])
                self.assertEqual(sound[0], bytes(duration * SAMPLES * 4))
                clock.advance(duration / 60)
            self.assertEqual(pages, {0, 1, 2, 3})
            self.assertIsNone(frame.getbbox())
            self.assertTrue(clock.done)

    def test_unavailable_credits_fail_the_movie_before_encoding(self):
        with patch('pop2.attract.read_attract', side_effect=FileNotFoundError):
            with self.assertRaisesRegex(StoryError, 'credits'):
                Scene.prepare(SimpleNamespace(position=11), CREDITS, SceneAudio(self.mix))

    def test_fallback_restarts_both_clocks_and_keeps_cuts_and_final_packet(self):
        attempts, totals, progress = [], [], []
        self.credits_song()
        soundtracks = []

        def encode(binary, path, settings, profile, sizes, pictures, **kwargs):
            self.assertEqual(sizes, (35, 10, 1))
            seen = []
            sound = bytearray()
            for frame, duration, audio in pictures:
                self.assertEqual(len(audio), 1)
                self.assertEqual(len(audio[0]), duration * SAMPLES * 4)
                sound.extend(audio[0])
                self.assertEqual(frame[510 * 3 + 1], frame[4])
                self.assertEqual(frame[511 * 3:512 * 3], bytes(3))
                seen.append((frame[4], duration))
            attempts.append(seen)
            soundtracks.append(sound)
            return len(attempts) == 2

        def game(reader, tick):
            image = Image.new('RGB', (512, 384))
            image.paste((0, tick + 10, 0), (1, 0, 511, 384))
            return image

        with patch('pop2.clip_story._player', side_effect=player_for), \
                patch('pop2.clip_mp4.Mix', partial(Mix, directory=self.root)), \
                patch('pop2.clip_story.ChapterTimeline') as timeline, \
                patch('pop2.clip_video.clean_frame', side_effect=game), \
                patch('pop2.clip_mp4.candidates', return_value=('x264', 'vp9')), \
                patch('pop2.clip_mp4.encode', side_effect=encode):
            timeline.return_value.duration = 7 / 60
            timeline.return_value.cues = {0: [], 1: []}
            self.assertFalse(export_mp4(self.clip, 'helper', self.path, self.frames, self.clip.settings,
                                        progress.append, None, on_duration=totals.append))
        self.assertEqual(totals, [35])
        self.assertEqual(attempts, [[(20, 2), (21, 5), (10, 5), (20, 2), (21, 5), (15, 6),
                                     (20, 2), (21, 5), (20, 2), (21, 1)]] * 2)
        # ClosingPages plays two ticks of music. The final black frame is silent.
        pcm = np.frombuffer(soundtracks[0], '<i2').reshape(35, SAMPLES * 2)
        self.assertEqual(np.flatnonzero(pcm.any(axis=1)).tolist(), [32, 33])
        self.assertEqual(soundtracks[0], soundtracks[1])
        self.assertEqual(progress[-10:], [t / 35 for t in (0, 2, 7, 12, 14, 19, 25, 27, 32, 34)])
        self.assertEqual(self.track.ticks, 11)

    def test_bad_import_and_cancel_during_story_scan_keep_the_old_video(self):
        self.path.write_bytes(b'old')
        with patch('pop2.clip_video.encoder', return_value='helper'), \
                patch('pop2.clip_story.IntroAssets', side_effect=FileNotFoundError), \
                patch('pop2.clip_mp4.encode') as encoder:
            with self.assertRaises(StoryError):
                self.clip.export(self.path)
            with self.assertRaises(Cancelled):
                self.clip.export(self.path, progress=Mock(side_effect=Cancelled))
        encoder.assert_not_called()
        self.assertEqual(list(self.root.iterdir()), [self.path])
        self.assertEqual(self.path.read_bytes(), b'old')

    def test_real_muxer_times_include_film_without_moving_a_gameplay_tick(self):
        # The pixel and PCM tests also run on hosts without FFmpeg.
        import shutil
        import subprocess
        from pop2.clip_video import encoder

        if not (encoder() and shutil.which('ffprobe')):
            self.skipTest('MP4 encoder and probe required')
        self.credits_song()
        with patch('pop2.clip_story._player', side_effect=player_for), \
                patch('pop2.clip_mp4.Mix', partial(Mix, directory=self.root)), \
                patch('pop2.clip_story.ChapterTimeline') as timeline, \
                patch('pop2.clip_video.clean_frame', return_value=Image.new('RGB', (512, 384))):
            timeline.return_value.duration = 7 / 60
            timeline.return_value.cues = {0: [], 1: []}
            opts = Settings(scale=2, encoder='CPU', tracks=('mac', 'effects'))
            self.assertFalse(replace(self.clip, settings=opts).export(self.path))
        data = json.loads(subprocess.check_output(
            ['ffprobe', '-v', 'error', '-show_entries', 'stream=duration:packet=pts,duration,stream_index',
             '-of', 'json', str(self.path)], timeout=25))
        self.assertEqual(len(data['streams']), 3)
        for stream in data['streams']:
            self.assertAlmostEqual(float(stream['duration']), 35 / 60, delta=.002)
        self.assertEqual([(p['pts'], p['duration']) for p in data['packets'] if not p['stream_index']],
                         [(0, 2000), (2000, 5000), (7000, 5000), (12000, 2000), (14000, 5000),
                          (19000, 6000), (25000, 2000), (27000, 5000), (32000, 2000), (34000, 1000)])

    def sample(self, name, value):
        path = self.root / name
        path.parent.mkdir(exist_ok=True)
        with wave.open(str(path), 'wb') as sound:
            sound.setparams((1, 2, RATE, 0, 'NONE', ''))
            sound.writeframes(np.full(RATE, value, dtype='<i2').tobytes())

    def credits_song(self, value=1000):
        self.sample('song.wav', value)
        song = dict(file='song.wav', kind='midi')
        cue = str(ClosingPages.assets.program['song'])
        (self.root / 'manifest.json').write_text(json.dumps(dict(cues={cue: song})))

    def test_end_music_fades_across_windows_and_stays_out_of_effects(self):
        self.credits_song(10000)
        audio = SceneAudio(Mix(self.track, ('mac', 'effects'), directory=self.root))
        cues = {0: [(10019, 0, .75)], 1: []}
        music, silent = audio.window(cues, 0, 60, fade_out=.5)
        self.assertEqual(bytes(music), bytes(audio.window(cues, 0, 30, fade_out=.5)[0]) +
                         bytes(audio.window(cues, 30, 60, fade_out=.5)[0]))
        self.assertFalse(any(silent))
        samples = np.frombuffer(music, '<i2')[::2]
        self.assertEqual(samples[0], 7000)
        self.assertAlmostEqual(samples[RATE // 2], 3500, delta=1)
        self.assertFalse(samples[3 * RATE // 4 - 1:].any())

    def test_voice_and_music_with_same_number_use_separate_banks_and_an_inherited_offset(self):
        self.sample('voice.wav', 1000)
        self.sample('music.wav', 2000)
        self.sample('dos-sb/music.wav', 3000)
        song = dict(kind='midi', file='music.wav', source_archive='NISMIDI.dat', resource_id=9)
        effect = dict(kind='pcm', file='voice.wav')
        (self.root / 'manifest.json').write_text(json.dumps(
            dict(cues={}, scene_cues={'scene-0-9': song, 'scene-1-9': effect})))
        alt = dict(file='music.wav', duration=1, markers={'a': .25})
        (self.root / 'dos-sb/manifest.json').write_text(json.dumps(dict(schema=1, cues={}, nis={'9': alt})))
        mix = Mix(self.track, ('dos-sb', 'mac', 'effects'), directory=self.root)
        audio = SceneAudio(mix)
        meta = audio.scene_metadata({'scene-0-9': dict(kind=0, duration=2, markers={})})
        self.assertEqual(meta['scene-0-9'], dict(kind=0, duration=1, markers={'a': .25}))
        cues = {0: [(9, -.75, .5)], 1: [(9, .125, .375)]}
        whole = audio.window(cues, 0, 30)
        for i, levels in enumerate(((2100, 2800, 700, 0), (1400, 2100, 700, 0), (0, 1000, 1000, 0))):
            self.assertEqual(whole[i], bytes(audio.window(cues, 0, 11)[i]) + bytes(audio.window(cues, 11, 30)[i]))
            samples = np.frombuffer(whole[i], '<i2').reshape(-1, 2)
            # At 44.1 kHz the two voice boundaries fall halfway between samples.
            for region, expected in zip(np.split(samples, [5512, 11025, 16538]), levels):
                self.assertTrue((region == expected).all())
        self.assertFalse(mix.missing)
        mix.bank.scene_cues['scene-1-9'] = song
        self.assertFalse(any(audio.window(cues, 0, 30)[-1]))
        self.assertTrue(mix.missing)

    def test_cut_retires_old_music_and_effects_but_keeps_new_events_at_that_tick(self):
        self.sample('song.wav', 2000)
        self.sample('effect.wav', 1000)
        cues = {'11': dict(file='song.wav', kind='midi'), '12': dict(file='effect.wav', kind='pcm')}
        (self.root / 'manifest.json').write_text(json.dumps(dict(cues=cues)))
        track = Track()
        part = segment(track, 8, [pose(2)] * 4)
        part.stage.sounds = [(0, [(MUSIC, 11, 0), (START, 12, 0)]), (3, [(MUSIC, 11, 0)])]
        mix = Mix(track, ('mac', 'effects'), directory=self.root, cuts=(5, 15))
        music, sound = mix.window(0, 20)
        self.assertTrue(any(sound[:5 * SAMPLES * 4]))
        self.assertFalse(any(sound[5 * SAMPLES * 4:]))
        self.assertFalse(any(music[5 * SAMPLES * 4:15 * SAMPLES * 4]))
        self.assertTrue(any(music[15 * SAMPLES * 4:]))
        self.assertEqual(mix.window(8, 20)[0], music[8 * SAMPLES * 4:])
