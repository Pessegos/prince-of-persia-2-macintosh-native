"""Full + story owns a private clock, even on runs missing the latest state."""

from dataclasses import replace
from itertools import repeat
import json
from pathlib import Path
import random
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import wave

import numpy as np

from pop2.clip_audio import RATE, SAMPLES
from pop2.clip_mix import Mix
from pop2.clip_passages import expand
from pop2.clip_scene_audio import SceneAudio
from pop2.clip_video import Clip, spans
from pop2.ghost_pose import Entrance, LOADED
from pop2.ghost_sound import AMBIENT, MIXED, MUSIC, SILENCE, START
from pop2.ghost_stage import MAX_STAGE
from pop2.ghost_story import story_cues
from pop2.ghost_track import Track
from pop2.harbor import SHIP_ROOM
from pop2.paths import ASSET_DIR
from tests.test_ghost_track import pose, segment


def display(frame, **groups):
    return dict(player=[(frame.sequence, frame.action, frame.target_x, frame.current_y, 0,
                         frame.animation_state, 0, 0, 0, frame.action, frame.target_x,
                         frame.room, frame.row, 0, -1, 0)], **groups)


def cue_clock(seconds=6.945, source='mac'):
    entry = dict(duration=seconds, playback_duration=seconds)
    return SimpleNamespace(tracks=(source,), song_entry=Mock(return_value=entry))


def boarding(track, *, guards=(), song=True):
    frames = [pose(SHIP_ROOM, action=a, sequence=59, target_x=-26, world_frame=100 + i)
              for i, a in enumerate((149, 118, 119))]
    part = segment(track, 1, frames)
    for i, frame in enumerate(frames):
        groups = display(frame, roof=[(56 + i, i, 8, 0)], guard=guards)
        if not i and song:
            groups['sound'] = [(START, 295, MIXED), (MUSIC, 32, 0)]
        part.stage.append(i, groups, MAX_STAGE)
    return part


class Passages(unittest.TestCase):
    def setUp(self):
        self.track = Track()

    def clip(self, resources=None, story='run'):
        return Clip(self.track, resources, 0, self.track.ticks, full=True, story=story)

    def test_ship_moves_until_the_end_of_the_song_without_billing_the_hall(self):
        original = boarding(self.track)
        segment(self.track, 2, [pose(1)])
        clip = self.clip()
        song = cue_clock()
        movie = expand(clip, song, None)
        song.song_entry.assert_called_once_with(32, 'mac')
        sea = movie.track.levels[1]
        # At boarding, 15 ticks of music have already played. Like
        # LevelExit.advance, test the bus on each of the next 81 updates.
        self.assertEqual((sea.ticks, len(sea.ends), movie.stop), (420, 84, 425))
        self.assertEqual(sea.stage.at(3)['roof'], [(59, 3, 8, 0)])
        self.assertEqual(sea.stage.at(83)['roof'][0][0], 99)
        self.assertNotEqual(sea.stage.at(82)['roof'], sea.stage.at(83)['roof'])
        self.assertEqual(sea.stage.at(3)['player'][0][1], 0)
        self.assertEqual(sea.pose_at(419).world_frame, 103)
        self.assertEqual([at for at, _ in story_cues(movie.track)], [420])
        self.assertEqual(list(spans(movie.track, 0, movie.stop, full=True))[-1], (420, 5))
        self.assertEqual((clip.stop, clip.track.ticks, original.ticks), (20, 20, 15))
        self.assertEqual(original.stage.at(2)['roof'], [(58, 2, 8, 0)])
        self.assertEqual([at for at, _ in story_cues(clip.track)], [15])

    def test_effects_only_uses_mac_timing_and_an_alternate_uses_its_own_length(self):
        boarding(self.track, song=False)  # Fall back to the boarding pose.
        segment(self.track, 2, [pose(1)])
        for source, expected in [('effects', 420), ('dos-speaker', 205)]:
            with self.subTest(source=source):
                clock = cue_clock(source=source)
                if source != 'effects':
                    clock.song_entry.return_value.update(music_source=source, duration=3.347)
                movie = expand(self.clip(), clock, None)
                self.assertEqual(movie.track.levels[2].start, expected)
                clock.song_entry.assert_called_once_with(32, 'mac' if source == 'effects' else source)

    def test_no_extra_hold_on_a_partial_level_a_branch_or_bad_metadata(self):
        boarding(self.track)
        self.assertEqual(expand(self.clip(), cue_clock(), None).stop, 15)
        segment(self.track, 2, [pose(1)])
        for seconds in (0, -1, float('inf'), 10000):
            self.assertEqual(expand(self.clip(), cue_clock(seconds), None).stop, 20)
        track = Track()
        part = boarding(track)
        end = part.pose_at(14)._replace(flags=LOADED)
        part.append(end)
        part.stage.append(3, display(end, roof=[(58, 3, 8, 0)]), MAX_STAGE)
        segment(track, 2, [pose(1)])
        self.assertEqual(expand(replace(self.clip(), track=track, stop=25), cue_clock(), None).stop, 25)

    def test_stair_tap_and_song_finish_even_at_a_direct_level_change(self):
        frames = [pose(15, sequence=70, action=a) for a in (225, 0, 0)]
        part = segment(self.track, 6, frames)
        part.stage.append(0, display(frames[0], sound=[(MUSIC, 124, 55)]), MAX_STAGE)
        part.stage.append(1, display(frames[1], sound=[(START, 294, MIXED)]), MAX_STAGE)
        part.stage.append(2, display(frames[2]), MAX_STAGE)
        segment(self.track, 7, [pose(4)], entry=2)
        with patch('pop2.clip_passages._stairwell', return_value=repeat({})):
            movie = expand(self.clip(), cue_clock(18.43), None)
        self.assertEqual(movie.track.levels[7].start, 15 + 208 * 5)
        self.assertEqual(movie.track.levels[7].entry, 2)
        self.assertEqual(movie.track.levels[6].stage.sounds[-1], (3, [(START, 295, MIXED)]))
        self.assertEqual(len(part.stage.sounds), 2)

    def test_carpet_and_tower_have_a_final_update_but_the_horse_is_immediate(self):
        ride = pose(2, sequence=128, action=295)
        carpet = segment(self.track, 5, [ride])
        carpet.stage.append(0, display(ride, carpet=[(30, 0)]), MAX_STAGE)
        segment(self.track, 6, [pose(2)])
        segment(self.track, 9, [pose(7)])
        segment(self.track, 10, [pose(4)])
        last = pose(6)
        tower = segment(self.track, 14, [last])
        guard = (230, 315, 300, 0, 1, 1, 6, 0, 0, 2, 0, -32768, -32768, 0, 1)
        tower.stage.append(0, display(last, guard=[guard], potion=[(6, 1, 33)]), MAX_STAGE)
        partial = expand(self.clip(), cue_clock(), None)
        full = expand(self.clip(story='victory'), cue_clock(), None)
        self.assertEqual((partial.stop, full.stop), (30, 35))
        self.assertEqual(full.track.levels[5].stage.at(1)['carpet'], [(31, 0)])
        self.assertEqual(full.track.levels[9].ticks, 5)
        settled = full.track.levels[14].stage.at(1)
        self.assertEqual(settled['guard'][0][1:8], (185, 300, 0, 1, 1, 6, 12))
        self.assertEqual(settled['potion'], [(6, 1, 34)])
        self.assertEqual(tower.stage.at(0)['guard'], [guard])

    @unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
    def test_window_dock_and_beach_use_local_animation_and_retain_the_original_stage(self):
        from pop2.game_session import GameResources

        resources = GameResources.load()
        first = pose(3, sequence=49, action=15, target_x=411, inputs=32)
        frames = [first, pose(SHIP_ROOM, action=149, sequence=59),
                  pose(SHIP_ROOM, action=118, sequence=59), pose(SHIP_ROOM, action=119, sequence=59)]
        roof = segment(self.track, 1, frames)
        roof.entrance = Entrance(seed=1)
        roof.opening = bytes(20)
        roof.stage.append(0, display(first, roof=[(0, 0, 8, 0)], sound=[(AMBIENT, 41, 106)]), MAX_STAGE)
        roof.stage.append(1, display(frames[1], roof=[(56, 0, 8, 0)],
                                    sound=[(START, 295, MIXED), (MUSIC, 32, 0)]), MAX_STAGE)
        # Arrival rank determines where the last pursuer brakes.
        cast = [(101, 166, x, 0, 0, 1, 2, 0, 0, 1, depth, -32768, -32768, 0, 1)
                for x, depth in ((326, -7), (299, 0))]
        cast.append((84, 197, 373, 0, 0, 1, 2, 0, 0, 1, -2, -32768, -32768, 0, 1))
        roof.stage.append(3, display(frames[-1], guard=cast, roof=[(58, 2, 8, 0)]), MAX_STAGE)
        idle = pose(1, sequence=124, target_x=247)
        beach = segment(self.track, 2, [idle])
        beach.opening = bytes(8)
        beach.stage.append(0, display(idle, desert=[(2, 2, 0, 2, 0, 0, 0, 0, 0, 0)],
                                     sound=[(START, 51, MIXED)]), MAX_STAGE)
        movie = expand(self.clip(resources), cue_clock(), None)
        dock, shore = movie.track.levels.values()
        self.assertEqual((dock.ticks, shore.ticks), (525, 45))
        self.assertEqual(dock.stage.at(0)['player'][0][1], 43)
        self.assertEqual(dock.stage.at(20), roof.stage.at(0))
        self.assertEqual(dock.stage.sounds[0], (0, [(AMBIENT, 41, 0)]))
        self.assertEqual(dock.stage.sounds[-1], (24, [(START, 294, MIXED)]))
        self.assertEqual([dock.stage.at(i)['guard'][2][1] for i in (24, 25, 26, 27, 104)],
                         [198, 199, 200, 201, 166])
        self.assertEqual([shore.pose_at(5 * i).action for i in range(8)], list(range(256, 264)))
        self.assertEqual(shore.stage.at(2)['desert'][0][:2], (2, 2))
        self.assertEqual(shore.stage.sounds, [(1, [(START, 51, MIXED)])])
        self.assertEqual(shore.stage.at(8), beach.stage.at(0))
        self.assertEqual(roof.stage.at(3)['guard'], cast)
        # A saved diagnostic or imported run may use the full unsigned
        # field for an unknown seed. Movement can still be reconstructed.
        for seed in (0, 0xffffffff):
            with self.subTest(seed=seed):
                roof.entrance = Entrance(seed=seed)
                fallback = expand(self.clip(resources), cue_clock(), None).track.levels[1]
                self.assertEqual(fallback.ticks, dock.ticks)
                self.assertEqual(fallback.stage.before, dock.stage.before)
                self.assertEqual(roof.entrance.seed, seed)
        beach.opening = bytes(4)
        self.assertEqual(expand(self.clip(resources), cue_clock(), None).track.levels[2].ticks, 5)

    @unittest.skipUnless((ASSET_DIR / 'intro.json').is_file(), 'Imported game resources required')
    def test_flasks_and_candles_keep_animating_and_retries_are_repeatable(self):
        from pop2.game_session import GameResources

        resources = GameResources.load()
        for level, room in ((4, 21), (10, 18)):
            stairs = pose(room, sequence=70, action=0)
            part = segment(self.track, level, [stairs])
            song = 32 if level == 4 else 187
            part.stage.append(0, display(stairs, potion=[(21, 28, 547)], sound=[(MUSIC, song, 65)]), MAX_STAGE)
            segment(self.track, level + 1, [pose(1)])
        old = random.getstate()
        first = expand(self.clip(resources), cue_clock(), None)
        other = expand(self.clip(resources), cue_clock(), None)
        self.assertEqual(old, random.getstate())
        flasks = first.track.levels[4].stage
        self.assertEqual(flasks.at(1)['potion'], [(21, 28, 548)])
        lights = first.track.levels[10].stage
        self.assertNotEqual(lights.at(1)['torch'], lights.at(2)['torch'])
        self.assertEqual(lights.at(1), other.track.levels[10].stage.at(1))


class ScoreContinuity(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.track = Track()
        self.part = segment(self.track, 8, [pose(3, duration=20), pose(3, duration=20)])
        # A non-periodic test signal makes a one-sample discontinuity observable.
        self.signal = np.random.default_rng(42).integers(-10000, 10000, RATE, dtype='<i2')
        with wave.open(str(self.root / 'test.wav'), 'wb') as sound:
            sound.setparams((1, 2, RATE, 0, 'NONE', ''))
            sound.writeframes(self.signal.tobytes())
        song = dict(file='test.wav', kind='midi')
        (self.root / 'manifest.json').write_text(json.dumps(dict(
            cues={'182': song, '115': song}, scene_cues={'scene-0-25006': song, 'scene-0-25009': song})))
        self.audio = SceneAudio(self.mixer())

    def mixer(self, carries=()):
        return Mix(self.track, ('mac', 'effects'), directory=self.root, cuts=(0,), carries=carries)

    def test_fractional_scene_ends_and_silence_markers_do_not_cut_the_waking_song(self):
        self.part.stage.sounds = [(0, [(SILENCE, 0, 0)])]
        timeline = SimpleNamespace(duration=.157, cues={0: [(182, .01234, .157)], 1: []})
        carry = self.audio.handoff(SimpleNamespace(key='vision'), timeline, 10)
        before, effects = self.audio.window(timeline.cues, 0, 10)
        mix = self.mixer([(0, *carry)])
        after, dry = mix.window(0, 20)
        mono = np.frombuffer(bytes(before) + bytes(after), '<i2')[::2]
        first = round(.01234 * RATE)
        expected = (self.signal[:30 * SAMPLES - first].astype('f') * .7).astype('<i2')
        np.testing.assert_array_equal(mono[first:], expected)
        self.assertFalse(any(effects) or any(dry))
        self.assertFalse(any(self.mixer().window(0, 20)[0]))
        self.assertEqual(after[7 * SAMPLES * 4:], mix.window(7, 20)[0])

    def test_a_real_new_song_wins_over_the_film_but_an_inherited_offset_is_refined(self):
        self.part.stage.sounds = [(0, [(MUSIC, 115, 2)])]
        refined, _ = self.mixer([(0, 115, 1234)]).window(0, 1)
        self.assertEqual(np.frombuffer(refined, '<i2')[0], int(self.signal[1234] * .7))
        self.part.stage.sounds = [(0, [(MUSIC, 115, 0)])]
        fresh = self.mixer([(0, 182, 5678)]).window(0, 1)
        self.assertEqual(fresh, self.mixer().window(0, 1))

    def test_flight_and_ride_use_the_local_scene_bank_and_horse_fades_once(self):
        for key, cue in (('horse', 25006), ('tower', 25009)):
            timeline = SimpleNamespace(duration=.5, cues={0: [(cue, 0, .5)], 1: []})
            carry = self.audio.handoff(SimpleNamespace(key=key), timeline, 30)
            self.assertEqual(carry, (f'scene-0-{cue}', RATE // 2))
            mix = self.mixer([(0, *carry)])
            joined = bytes(self.audio.window(timeline.cues, 0, 30)[0]) + bytes(mix.window(0, 30)[0])
            whole = self.audio.window({0: [(cue, 0, 1)], 1: []}, 0, 60)[0]
            self.assertEqual(joined, bytes(whole))
            self.assertFalse(mix.missing)
            last = np.frombuffer(joined, '<i2')[-1]
            self.assertEqual(last == 0, key == 'horse')

    def test_no_carry_when_the_chapter_stops_the_cue_or_changes_song(self):
        for key, cue, end in [('horse', 25006, .4), ('voyage', 25009, .5), ('tower', 182, .5)]:
            timeline = SimpleNamespace(duration=.5, cues={0: [(cue, 0, end)], 1: []})
            self.assertIsNone(self.audio.handoff(SimpleNamespace(key=key), timeline, 30))
