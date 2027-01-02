"""SDL effect mixing with coalesced stone-mechanism voices."""

from collections import UserDict
from concurrent.futures import ThreadPoolExecutor
import io
import json
import logging
import math
import os
from pathlib import Path
import random
import struct
import time

import numpy as np

from pop2.paths import ASSET_DIR
from pop2 import ghost_sound
from pop2.audio_duck import PcmGateDuck
from pop2.audio_release import AmbientTail, PcmRelease, VictoryClock, seamless_loop
from pop2.audio_loop import (
    EffectLoop, PcmSustain, disarm_loop_bounds, fireball_loop_bounds,
    gate_loop_bounds, rock_loop_bounds, trapdoor_loop_bounds,
)
from pop2.ui_audio import HOVER_NOTES, menu_pcm
from pop2.bat_sound import bat_pcm
from pop2.fire_sound import fire_pcm
from pop2.mechanism_audio import GateVoice
from pop2.music_levels import RENDERINGS as BALANCED_RENDERINGS, SONG_DB
from pop2.music_transition import (
    HORSE_END_SECONDS, TEMPLE_FADE_IN, fade_pcm, horse_music_ending, temple_rise,
    DEATH_RELEASE, VICTORY_RELEASE, VICTORY_REST, victory_phrase_end,
)
from pop2.scene_music import CROSSFADE_MS, HorseEnding, crossfade_music, game_position, new_music_channel
from pop2.pc_speaker import DOS_PRIORITIES
from pop2.slide_rocks import MOVING_CUE as SLIDE_ROCK_CUE
from pop2.trapdoors import LOOP_CUE as TRAP_MOTION, OPEN_CUE as TRAP_OPEN
from pop2.final_magic import CAST_SONG, DISARM_SOUND, FIREBALL_SOUND, TRANSFORM_SONG
from pop2.final_music import ESCHER, music_release as final_music_release


GATE_SLAM_DELAY = 11 / 60
# Cavern stone gates use 17 (movement), 18 (stop) and 20 (slam); the iron
# gates elsewhere 272 (movement), 273/274 (open/stop) and 275 (slam), see
# PressurePlates.advance. Both movement sounds sustain a native loop.
GATE_LOOP_CUES = frozenset((17, 272))
GATE_SLAM_CUES = frozenset((20, 275))
GATE_PRIORITY = (20, 275, 17, 272, 18, 273, 274)
MECHANISM_CUES = frozenset(GATE_PRIORITY)
# The surf on level two's shore, asked for again whenever it is not sounding
# (DesertFunc 18:01ee-020a). Its resource loops the whole sample (frames
# 0-36396 of 36396, repeat count 65535): calcBlocks 20:37a8 makes that one
# block with both loop flags and resetLoop 20:467c repeats it for ever, so
# the waves follow one another with no gap until something stops them.
SURF_CUE = 51
SURF_RELEASE = .550
ROCK_RELEASE = .060
TRAP_RELEASE = .040
EFFECT_LOOPS = {
    SLIDE_ROCK_CUE: (rock_loop_bounds, ROCK_RELEASE),
    TRAP_MOTION: (trapdoor_loop_bounds, TRAP_RELEASE),
    DISARM_SOUND: (disarm_loop_bounds, .040),
    FIREBALL_SOUND: (fireball_loop_bounds, .060),
}
# Outgoing release and incoming attack, in seconds. Let the first combat
# beat through immediately, then ease back into exploration more gradually.
ENTER_COMBAT = (.300, .025)
LEAVE_COMBAT = (.350, .170)
# Exit and potion themes keep their own attacks, including any lead-in.
AMBIENT_RELEASE = (.300, 0)
RUINS_EXIT_SONG = 124
STAIR_SONGS = frozenset((32, RUINS_EXIT_SONG, 187))  # The ship also uses 32.
EXIT_SONGS = STAIR_SONGS | {46, 47, 115, 297}  # Desert puzzle solved, carpet flight, exit door opening.
POTION_SONGS = frozenset((24, 111, 176, 177, 244))  # Drink, float, invert, restore, genie.
# PlayerCtrl 4:3c02-3c24 waits for the sound playing to end before it counts
# a death on, unless that sound is the gates' movement or 192. In the mix of
# effects the surf also holds neither that wait nor the death's message: it
# goes on under the sounds that would cut it on the Macintosh's one channel.
UNAWAITED_CUES = frozenset((272, 17, SLIDE_ROCK_CUE))


def scene_sound_key(resource_id, kind):
    return f"scene-{kind}-{resource_id}"


# The music: the Macintosh songs, or the DOS release's Sound Blaster or
# Roland MT-32 arrangements prepared beside them (tools.extract_dos_audio),
# each in the folder of its name, or its PC speaker version, which plays the
# sound effects too, on one speaker (DOS_SPEAKER_MUSIC).
MAC_MUSIC, DOS_SB_MUSIC, DOS_MT32_MUSIC, DOS_SPEAKER_MUSIC = 'mac', 'dos-sb', 'dos-mt32', 'dos-speaker'
MUSIC_SOURCES = (MAC_MUSIC, DOS_SB_MUSIC, DOS_MT32_MUSIC, DOS_SPEAKER_MUSIC)
DOS_MUSIC_SOURCES = (DOS_SB_MUSIC, DOS_MT32_MUSIC, DOS_SPEAKER_MUSIC)
CREDITS_SONG = 10019
# The volume samples of the Sound page (play_volume_sample): the potion's
# melody, a sword clash; where the soundtrack has them silent (the PC
# speaker's clash), the next that sounds.
VOLUME_SAMPLES = {'music': (24,), 'sound': (10, 26, 7)}


def dos_music(directory, source=DOS_SB_MUSIC):
    """The manifest of the DOS music from `source` in `directory`, or None."""
    try:
        manifest = json.loads((Path(directory) / source / 'manifest.json').read_text(encoding='ascii'))
    except (OSError, ValueError):
        return None
    if not isinstance(manifest, dict) or manifest.get('schema') != 1 or not isinstance(manifest.get('cues'), dict):
        return None
    return manifest


def dos_music_entry(directory, dos, key, entry, source=DOS_SB_MUSIC):
    """Song `entry` (key `key` of the audio manifest) as the DOS music from
    `source` plays it: its file, length and cue points. None when it has no
    DOS version."""
    if dos is None or not isinstance(entry, dict) or entry.get('kind') != 'midi' or not entry.get('file'):
        return None
    if entry.get('source_archive') == 'NISMIDI.dat':
        found = dos.get('nis', {}).get(str(entry.get('resource_id')))
    else:
        found = dos['cues'].get(str(key))
    if not isinstance(found, dict) or not (Path(directory) / source / str(found.get('file'))).is_file():
        return None
    trim = None
    rendering = dos.get('rendering')
    # Speaker revision 5 only repaired cutscene effects. Keep the same
    # song levels while a revision 4 installation is being updated.
    if source == DOS_SPEAKER_MUSIC and rendering == 4:
        rendering = 5
    if not found.get('silent') and key in SONG_DB and rendering == BALANCED_RENDERINGS[source]:
        trim = SONG_DB[key][DOS_MUSIC_SOURCES.index(source)]
    return {**entry, 'file': f"{source}/{found['file']}", 'duration': found['duration'],
            'markers': dict(found.get('markers', {})), 'music_source': source,
            **({'music_db': trim} if trim else {}),
            **({'silent': True} if found.get('silent') else {})}


def speaker_effects(directory, dos, cues, scene_cues):
    """{key: entry} of the effects (and the intro's and cutscenes' sounds) as
    the PC speaker version in `dos` (its manifest) plays them, each with its
    Macintosh entry's rules (priority, mode)."""
    effects = {}
    if dos is None:
        return effects
    for section, table, convert in (('effects', cues, int), ('scene_effects', scene_cues, str)):
        found = dos.get(section)
        if not isinstance(found, dict):
            continue
        for key, entry in found.items():
            try:
                key = convert(key)
            except ValueError:
                continue
            mac = table.get(key)
            if (not isinstance(mac, dict) or mac.get('kind') != 'pcm' or not isinstance(entry, dict)
                    or not (Path(directory) / DOS_SPEAKER_MUSIC / str(entry.get('file'))).is_file()):
                continue
            effects[key] = {**mac, 'file': f"{DOS_SPEAKER_MUSIC}/{entry['file']}",
                            'duration': float(entry.get('duration', 0.0)), 'music_source': DOS_SPEAKER_MUSIC,
                            **({'silent': True} if entry.get('silent') else {}),
                            **({'absent': True} if entry.get('absent') else {}),
                            **({'speaker_loop': True} if entry.get('speaker_loop') else {}),
                            # The DOS game's own arbitration of its sounds.
                            **({'priority': DOS_PRIORITIES[key]}
                               if section == 'effects' and key in DOS_PRIORITIES else {})}
    return effects



# a5-0x4396: the altar burn (16) and the final level's magic death (17).
LATE_DEATH_CUES = {16: 250, 17: 263}
# A screenshot dropped on the lava burns with the port's own fire sound
# (pop2.fire_sound), made to follow the user's chosen recording. That recording
# itself (its source and licence unknown, so not distributed), put beside the
# imported audio as this file, still replaces it.
BURN_FILE = "menu-burn.wav"
# How far an ambient sound goes to the side it comes from: 1 is all the way.
AMBIENT_PAN = 0.6
# The user asked first for a little quieter than recorded (0.8), then 10% louder (0.88), then
# 20% louder twice, and once more (2026-11-27). The port's own sound is made at this volume;
# the user's recording is scaled.
BURN_VOLUME = 0.88 * 1.2 * 1.2 * 1.2
# The volumes of the menu's Volume and music page: 'master' (everything, menu
# sounds too), 'music' (every song) and 'sound' (the game's sounds), each a
# percentage from 0, silent, to VOLUME_LEVELS, as recorded.
VOLUME_LEVELS = 100
VOLUME_KINDS = ('master', 'music', 'sound')


def level_gain(level):
    """A volume level's gain. Square law: even steps to the ear (50% is -12 dB)."""
    return (max(0, min(VOLUME_LEVELS, int(level))) / VOLUME_LEVELS) ** 2


def _made_here(item):
    """A manifest entry that MixerPlayback.reload puts back as the playback
    made it when the game started: one of the game's own (Macintosh) effects,
    not a song nor another source's sound."""
    return item.get('kind') == 'pcm' and not item.get('music_source')


def at_volume(mixer, sound, volume):
    """``sound`` at ``volume``. A mixer sound's own volume stops at 1, so above
    that its 16-bit samples are scaled instead, never past full scale: a recording
    too loud for all of it is made only as loud as it goes without being cut off
    (the user's fire peaks near 11% of full scale)."""
    if volume <= 1 or abs(mixer.get_init()[1]) != 16:
        sound.set_volume(min(1, volume))
        return sound
    samples = np.frombuffer(sound.get_raw(), dtype='<i2').astype(float)
    peak = abs(samples).max(initial=0)
    gain = max(1.0, min(volume, 32767 / peak)) if peak else volume
    return mixer.Sound(buffer=np.clip(np.round(samples * gain), -32768, 32767).astype('<i2').tobytes())


def trim_song(samples, db):
    """Apply one constant trim to freshly decoded stereo PCM before sharing it.

    The menu, credits and both players take slices of PCM. A Sound's volume
    would be lost on each slice and cannot amplify a quiet arrangement.
    """
    gain = 10 ** (db / 20)
    if gain > 1:
        # A different ROM may render a stronger peak. Lower the entire trim
        # if necessary, leaving 1 dB of headroom without limiting individual notes.
        peak = max(int(samples.max(initial=0)), -int(samples.min(initial=0)))
        if peak:
            gain = max(1.0, min(gain, (32767 * 10 ** (-1 / 20)) / peak))
    # Limit temporary storage even for a long film on a live switch.
    for start in range(0, len(samples), 65536):
        block = samples[start:start + 65536]
        scaled = np.multiply(block, gain, dtype=np.float32)
        np.rint(scaled, out=scaled)
        block[:] = scaled


def _read_wave_ahead(path):
    """Warm the system file cache only. Never call SDL or retain samples here."""
    try:
        block = bytearray(256 * 1024)
        with path.open('rb', buffering=0) as source:
            # At most 8 MiB, even for an unexpectedly long local replacement.
            for _ in range(32):
                if not source.readinto(block):
                    break
    except (OSError, ValueError):
        # A soundtrack update may be replacing the folder. The normal
        # first-use load still decides which file to use and handles errors.
        pass


class _SoundFile:
    """Cues sharing a WAV in one soundtrack can share its first read too."""

    def __init__(self, path, music_db=0):
        self.path = path
        self.music_db = music_db
        self.sound = None


class _Sounds(UserDict):
    """Playback and the cutscene viewer look up sounds by cue. Only a
    lookup needs the samples. Listing or replacing cues never reads a WAV."""

    def __init__(self, mixer, directory, cues, unread):
        super().__init__()
        self.mixer = mixer
        self.mac_songs, self.mac_effects, self.silent = {}, {}, {}
        self.reader = self.reading = None
        self.discard_read_queue()
        for cue, item in cues.items():
            if not item.get('file'):
                continue
            path = directory / item['file']
            if item.get('kind') == 'midi':
                self.mac_songs[cue] = path
                if cue not in unread:
                    self.data[cue] = _SoundFile(path)
            elif cue not in unread:
                self.data[cue] = self._prepare(cue, mixer.Sound(str(path)))

    def discard_read_queue(self):
        self.read_bank = None
        self.read_queue = iter(())

    def read_ahead(self, bank):
        """One ambient file per idle turn at most, with no backlog on a slow drive."""
        if self.reading is not None and not self.reading.done():
            return
        if bank is not self.read_bank:
            self.read_bank = bank
            cues = (cue for first, count in zip(bank['starts'], bank['counts'])
                    for cue in range(first, first + count + 1))
            files = (self.data.get(cue) for cue in cues)
            self.read_queue = iter(dict.fromkeys(item for item in files if isinstance(item, _SoundFile)))
        for item in self.read_queue:
            if item.sound is not None:
                continue
            try:
                if self.reader is None:
                    self.reader = ThreadPoolExecutor(max_workers=1, thread_name_prefix='Ambient WAV')
                self.reading = self.reader.submit(_read_wave_ahead, item.path)
            except (OSError, RuntimeError):
                # Thread creation is optional. Leave this bank to normal playback.
                self.read_queue = iter(())
            break

    def _prepare(self, cue, sound, music_db=0):
        if cue == scene_sound_key(25006, 0):
            rate, _bits, channels = self.mixer.get_init()
            sound = self.mixer.Sound(buffer=horse_music_ending(sound.get_raw(), rate, channels))
        if music_db:
            trim_song(np.frombuffer(sound, dtype='<i2'), music_db)
        if cue in GATE_SLAM_CUES and cue not in self.silent:
            # Sample-clock delay, paused/cancelled with the effect channel.
            rate, bits, channels = self.mixer.get_init()
            silence = bytes(round(rate * GATE_SLAM_DELAY) * (abs(bits) // 8) * channels)
            return self.mixer.Sound(buffer=silence + sound.get_raw())
        return sound

    def alternate(self, cue, path, music_db=0):
        """Decode one viewer sound without replacing the campaign's cached copy."""
        return self._prepare(cue, self.mixer.Sound(str(path)), music_db)

    def __getitem__(self, cue):
        return self.load(cue, fallback=True)

    def load(self, cue, *, fallback):
        value = self.data[cue]
        if not isinstance(value, _SoundFile):
            return value
        try:
            if value.sound is None:
                value.sound = self._prepare(cue, self.mixer.Sound(str(value.path)), value.music_db)
        except FileNotFoundError:
            # A background preparation briefly removes the old DOS folder.
            # Use this cue's Macintosh version once and retry DOS next time.
            if cue in self.silent:
                # The speaker loops a quarter second of silence for these.
                rate, bits, channels = self.mixer.get_init()
                return self.mixer.Sound(buffer=bytes(round(rate / 4) * (abs(bits) // 8) * channels))
            if not fallback:
                # The Macintosh samples would be at the wrong playhead.
                return None
            if cue in self.mac_effects:
                return self.mac_effects[cue]
            path = self.mac_songs.get(cue)
            if path is None or path == value.path:
                raise
            return self._prepare(cue, self.mixer.Sound(str(path)))
        self.data[cue] = value.sound
        return value.sound


class MixerPlayback:
    def __init__(self, directory, cues, mix_mechanisms=False, split_mechanisms=False, unread=(),
                 *, channel_base=0):
        """`unread`: cues whose files are not read now, as another source's
        sounds take their place at once (reload)."""
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        from pygame import mixer

        self.mixer = mixer
        self.replay_effects = None
        # A practice session borrows the open device above every channel of
        # the paused game, including its dynamic effects and music tails.
        self.channel_base = channel_base
        if not channel_base:
            try:
                mixer.init(frequency=48000, size=-16, channels=2, buffer=512)
            except mixer.error as error:
                raise RuntimeError(f"Cannot open the sound device. Check your system's audio settings. {error}") from error
        mixer.set_num_channels(channel_base + (8 if split_mechanisms else 6))
        self.channels = {"effect": mixer.Channel(channel_base), "music": mixer.Channel(channel_base + 1)}
        self.music_channel_ids = {self.channels['music']: channel_base + 1}
        self.combat_spare = None
        self.ambient_tails = {}
        self.effect_channels = []
        self.effect_channel_ids = {}
        self.effects = {}
        self.fading_effects = set()
        self.effect_volume = 1.0
        self.gate_bus = "mechanism" if mix_mechanisms else "effect"
        self.effect_channel = channel_base + (5 if mix_mechanisms else 0)
        self.tail_channel = channel_base + 2
        if mix_mechanisms:
            self.channels["mechanism"] = mixer.Channel(self.effect_channel)
        self.gate_tail = mixer.Channel(self.tail_channel)
        self.closing_voice = None
        if split_mechanisms:
            self.channels['closing'] = mixer.Channel(channel_base + 6)
            self.closing_voice = GateVoice(mixer.Channel(channel_base + 7), channel_base + 6, channel_base + 7)
        rate, _bits, channels = mixer.get_init()
        # Hover notes have a channel of their own; the reveal run shares the click's.
        self.ui_channels = {'hover': mixer.Channel(channel_base + 3), 'click': mixer.Channel(channel_base + 4),
                            'reveal': mixer.Channel(channel_base + 4)}
        self.ui_volume = 1.0
        self.volume_sample_channel = None
        # A finished song ringing on while the next one plays (ring_out_music).
        self.music_tail = None
        self.horse_ending = None
        self.music_fade_in = 0
        self.ui_sounds = {kind: mixer.Sound(buffer=menu_pcm(kind, rate, channels)) for kind in ('click', 'reveal')}
        # One note for each step of the run that hovering plays, in turn.
        self.ui_hover_notes = tuple(mixer.Sound(buffer=menu_pcm('hover', rate, channels, variant))
                                    for variant in range(len(HOVER_NOTES)))
        self.ui_hover_step = 0
        self.directory = Path(directory)
        self.sounds = _Sounds(mixer, self.directory, cues, unread)
        self.victory_ends = {}
        self.victory_clock = None
        # The PC speaker version (AudioEngine): {cue: seconds} of the silent
        # songs and sounds, which play the silence of their file again and
        # again for that long; one sound at a time, a song first. The absent
        # ones (no speaker sound at all) play nothing and stop nothing.
        self.silent = self.sounds.silent
        self.absent = set()
        # The gates' movement loops on the speaker as in DOS (its sound's
        # loop flag), until another sound takes the speaker or the gate is
        # no longer heard for the Macintosh sound's length: (channel, cue,
        # deadline) of the one looping.
        self.speaker_loops = set()
        self.speaker_loop = None
        self.single_voice = False
        self.music_sounding = True
        # The screenshots page's burn, on the click's channel.
        burn = None
        burn_file = Path(directory) / BURN_FILE
        if burn_file.is_file():
            try:
                burn = mixer.Sound(file=io.BytesIO(burn_file.read_bytes()))   # the file is not kept open
                burn = at_volume(mixer, burn, BURN_VOLUME)
            except Exception:   # an unreadable file: the port's own sound instead
                burn = None
        if burn is None:
            burn = mixer.Sound(buffer=fire_pcm(rate, channels, BURN_VOLUME))
        self.ui_sounds['burn'] = burn
        self.ui_channels['burn'] = self.ui_channels['click']
        # The ambience's own sounds (the ruins' bat waking), at the effects' volume, on a
        # channel of their own.
        self.ambient_sounds = {'bat': mixer.Sound(buffer=bat_pcm(rate, channels))}
        self.speaker_ambient_sounds = {'bat': mixer.Sound(buffer=bat_pcm(rate, channels, speaker=True))}
        self.ambient_channel = None
        self.ambient_pan = (1.0, 1.0)
        self.gate_release = PcmRelease(mixer) if 17 in self.sounds and 18 in self.sounds else None
        self.gate_duck = (PcmGateDuck(mixer) if mix_mechanisms and 17 in self.sounds
                          and (split_mechanisms or 26 in self.sounds) else None)
        self.gate_sustains, self.gate_lifetimes = {}, {}
        if self.gate_release is not None:
            rate, _bits, channels = mixer.get_init()
            for cue in sorted(GATE_LOOP_CUES & self.sounds.keys()):
                original = self.sounds[cue]
                self.gate_lifetimes[cue] = max(1, round(original.get_length() * 1000))
                bounds = gate_loop_bounds(Path(directory) / cues[cue]['file'], cues[cue], rate)
                if bounds is not None:
                    self.gate_sustains[cue] = PcmSustain(
                        self.gate_release.library, original.get_raw(), channels, *bounds)
                else:
                    self.sounds[cue] = mixer.Sound(buffer=seamless_loop(
                        original.get_raw(), channels, rate * 12 // 1000))
        self.effect_loops = {}
        for cue, (loop_bounds, release) in EFFECT_LOOPS.items():
            if cue not in self.sounds:
                continue
            info = cues[cue]
            bounds = loop_bounds(self.directory / info['file'], info, rate)
            if bounds is not None:
                options = {}
                if cue == SLIDE_ROCK_CUE:
                    options['blend'] = round(rate * .002)
                elif cue == TRAP_MOTION:
                    # The longest opening lasts 16 game updates (up to 1.6 s).
                    options.update(opening=self.sounds.get(TRAP_OPEN), timeout_ms=2200)
                elif cue == DISARM_SOUND:
                    # SEQS 241 asks only once, 12 poses before the final sound.
                    options['timeout_ms'] = 1800
                loop = EffectLoop(mixer, self.sounds[cue], bounds, release, **options)
                self.effect_loops[cue] = loop
                self.ambient_tails[cue] = loop.tail
        # The effects as made here, for when another source's are put back.
        self.original_sounds = self.sounds.mac_effects
        self.original_sounds.update((cue, self.sounds[cue]) for cue in self.sounds if _made_here(cues[cue]))

    def reload(self, cues):
        """Replace cues without reading a whole soundtrack on the keypress.
        A song already playing stays on its channel. The game's own effects
        come back as they were made."""
        self.sounds.discard_read_queue()
        files = {}
        for cue, item in cues.items():
            self.victory_ends.pop(cue, None)
            self.silent.pop(cue, None)
            self.absent.discard(cue)
            self.speaker_loops.discard(cue)
            if item.get('absent'):
                self.absent.add(cue)
            if item.get('speaker_loop') and cue in GATE_LOOP_CUES:
                self.speaker_loops.add(cue)
            if _made_here(item) and cue in self.original_sounds:
                self.sounds[cue] = self.original_sounds[cue]
            elif item.get('file'):
                # Only share identical preparations. Two cues may point to
                # the same file with different trims or playback envelopes.
                db = item.get('music_db', 0)
                special = not item.get('silent') and (cue in GATE_SLAM_CUES or cue == scene_sound_key(25006, 0))
                key = item['file'], db, cue if special else None
                if key not in files:
                    files[key] = _SoundFile(self.directory / item['file'], db)
                self.sounds[cue] = files[key]
                if item.get('silent'):
                    self.silent[cue] = float(item.get('duration', 0.0))
            elif cue in self.sounds:
                del self.sounds[cue]

    def set_single_voice(self, single, *, fade=False):
        """One sound at a time, as on the PC speaker: a song that sounds
        silences the effects and keeps them silent until it ends; an effect
        takes the place of the one before."""
        self.single_voice = bool(single)
        self.speaker_loop = None
        if not fade:
            for bus in self.channels:
                if bus != 'music':
                    self.stop(bus)
            return
        # Retire the old voices immediately for arbitration, including death
        # and level-exit waits. Never trigger a second impact or gate event.
        self.effects.clear()
        for channel in self._speaker_effect_buses():
            if channel.get_busy() and channel.get_volume():
                channel.fadeout(CROSSFADE_MS)
                self.fading_effects.add(channel)
            else:
                channel.stop()

    def _end_effect_fade(self, channel):
        if channel in getattr(self, 'fading_effects', ()):
            self.fading_effects.remove(channel)
            channel.stop()
            channel.set_volume(self.effect_volume)

    def _speaker_effect_buses(self, keep=None):
        # A new beep wins the speaker immediately. The old bank's outgoing
        # channels have already left arbitration and can finish fading.
        fading = getattr(self, 'fading_effects', ())
        for channel in (*self.channels.values(), *self._gate_tails(), *self.effect_channels,
                        *self._ambient_channels()):
            if channel is not self.channels['music'] and channel is not keep and channel not in fading:
                yield channel

    def _song_sounds(self):
        ending = getattr(self, 'horse_ending', None)
        return ((self.music_sounding and self.channels['music'].get_busy())
                or (ending is not None and ending.busy()))

    def _gate_voice(self, bus):
        if bus == getattr(self, 'gate_bus', 'effect'):
            return self
        if bus == 'closing':
            return getattr(self, 'closing_voice', None)
        return None

    def _gate_tails(self):
        yield self.gate_tail
        if getattr(self, 'closing_voice', None) is not None:
            yield self.closing_voice.gate_tail

    def _gate_loop(self, channel):
        """The movement cue a busy channel is sustaining, if any."""
        if not channel.get_busy():
            return None
        sound = channel.get_sound()
        return next((cue for cue in GATE_LOOP_CUES if sound is self.sounds.get(cue)), None)

    def _speaker_loop_lifetime(self, cue):
        return getattr(self, 'gate_lifetimes', {}).get(cue, 1000) / 1000

    def expire_speaker_loop(self):
        """Stop the speaker's gate loop once the gate is no longer heard
        (AudioEngine.flush asks every frame)."""
        looping = getattr(self, 'speaker_loop', None)
        if looping is None:
            return
        channel, cue, deadline = looping
        if not channel.get_busy() or channel.get_sound() is not self.sounds.get(cue):
            self.speaker_loop = None
        elif time.monotonic() >= deadline:
            channel.stop()
            self.speaker_loop = None

    def sustain_gate(self, bus=None):
        if getattr(self, 'single_voice', False):
            self.expire_speaker_loop()
            if self.speaker_loop is not None:
                channel, cue, _deadline = self.speaker_loop
                self.speaker_loop = channel, cue, time.monotonic() + self._speaker_loop_lifetime(cue)
            return
        bus = bus or getattr(self, 'gate_bus', 'effect')
        voice = self._gate_voice(bus)
        cue = self._gate_loop(self.channels[bus])
        if self.gate_release is not None and cue is not None:
            # Renew only while the controller still requests movement. A lost
            # stop cue must not leave an infinite gate sound behind.
            self.gate_release.expire(voice.effect_channel, self.gate_lifetimes[cue])

    def release_gate(self, bus):
        voice = self._gate_voice(bus)
        if getattr(self, 'single_voice', False):
            self.channels[bus].stop()
        elif self.gate_release is not None:
            self._release_movement(voice)
        else:
            self.channels[bus].stop()

    def _release_movement(self, voice):
        if self.gate_duck is not None:
            self.gate_duck.release(voice.effect_channel)
        self.gate_release.start(voice.effect_channel)

    def _replay_effect(self, sound, tempo, cue=None):
        if self.replay_effects is None:
            from pop2.ghost_tempo import effect_cache

            self.replay_effects = effect_cache(self.mixer)
        delay = GATE_SLAM_DELAY if cue in GATE_SLAM_CUES else 0
        return self.replay_effects(sound, tempo, delay)

    def play(self, bus, cue, offset=0, *, fade_in=0, fade_out=0, tempo=1):
        if cue in getattr(self, 'absent', ()):
            return
        if bus == 'music':
            self.music_fade_in = fade_in
            tail = getattr(self, 'ambient_tails', {}).get('music')
            prepared = (cue == RUINS_EXIT_SONG and fade_out and tail is not None
                        and tail.channel is self.channels[bus])
            # A wall can release the cast and free the main channel
            # just before Escher returns on this very update.
            if prepared:
                tail.finish_hold()
            elif cue != ESCHER or self.channels[bus].get_busy():
                self._stop_ambient_tail('music')
            if not fade_in and getattr(self, 'horse_ending', None) is not None:
                self.horse_ending.stop()
        else:
            self._end_effect_fade(self.channels[bus])
        if cue in getattr(self, 'silent', {}):
            self._play_silence(bus, cue, offset, tempo)
            return
        if bus == 'music':
            self.music_sounding = True
        single = getattr(self, 'single_voice', False)
        if single:
            if bus == 'music':
                for channel in self._speaker_effect_buses():
                    channel.stop()
                self.effects.clear()
            elif self._song_sounds():
                return    # the song has the speaker
            else:
                for channel in self._speaker_effect_buses(keep=self.channels[bus]):
                    channel.stop()
                self.effects.clear()
        sound = self.sounds[cue]
        if bus == 'music' and tempo != 1:
            # Only the replay's private channel plays at a different tempo.
            # Keep the regular soundtrack selection and speaker arbitration.
            from pop2.ghost_tempo import MusicStream

            return MusicStream(self.mixer, self.channels[bus], sound, tempo, offset)
        # Loop processors use frame offsets and identify the original
        # sample by identity. The recording times their start and release.
        if tempo != 1 and cue not in GATE_LOOP_CUES and cue != SURF_CUE:
            sound = self._replay_effect(sound, tempo, cue)
        if single:
            channel = self.channels[bus]
            if cue in self.speaker_loops and not offset:
                channel.play(sound, loops=-1)
                self.speaker_loop = channel, cue, time.monotonic() + self._speaker_loop_lifetime(cue)
            else:
                channel.play(self._from(sound, offset) if offset else sound)
            return
        voice = self._gate_voice(bus)
        if bus == 'music' and offset < 0:
            # The next ambient phrase was selected during the last game
            # frame of a victory rest. Align it to the audio clock.
            rate, bits, channels = self.mixer.get_init()
            padding = round(-offset * rate) * channels * (abs(bits) // 8)
            sound = self.mixer.Sound(buffer=bytes(padding) + sound.get_raw())
        elif offset:
            rate, bits, channels = self.mixer.get_init()
            frame_size = abs(bits) // 8 * channels
            start = int(max(0, offset) * rate) * frame_size
            remaining = sound.get_raw()[start:]
            if not remaining:
                self.stop(bus)
                return
            sound = self.mixer.Sound(buffer=remaining)
        if bus == 'music' and fade_in:
            sound = self._music_attack(sound, fade_in)
        if bus == 'music' and fade_out and self.channels[bus].get_busy():
            self.release_music(fade_out, prepared=prepared, ruins_in=0 if cue == RUINS_EXIT_SONG else None)
        if (voice is not None and cue in MECHANISM_CUES - GATE_LOOP_CUES
                and self._gate_loop(self.channels[bus]) is not None):
            # Fade PCM samples, not SDL's stepped per-buffer channel volume.
            self._end_effect_fade(voice.gate_tail)
            voice.gate_tail.stop()
            voice.gate_tail.set_volume(self.channels[bus].get_volume())
            self._release_movement(voice)
            self.channels[bus], voice.gate_tail = voice.gate_tail, self.channels[bus]
            voice.effect_channel, voice.tail_channel = voice.tail_channel, voice.effect_channel
        elif voice is not None:
            voice.gate_tail.stop()
        if voice is not None and self.gate_release is not None:
            self.gate_release.cancel(voice.effect_channel)
        loop = (voice is not None and cue in GATE_LOOP_CUES and not offset
                and self.gate_release is not None)
        sustain = getattr(self, 'gate_sustains', {}).get(cue) if loop else None
        balance = voice is not None and cue == 17 and self.gate_duck is not None
        if sustain is not None or balance:
            # Register in processing order on the idle channel, before SDL
            # can mix even one block of unattenuated movement.
            self.channels[bus].stop()
            if sustain is not None:
                sustain.start(voice.effect_channel)
            if balance:
                self.gate_duck.watch(voice.effect_channel, 'gate')
        if loop:
            self.channels[bus].play(sound, loops=-1)
            self.sustain_gate(bus)
        elif cue == SURF_CUE and not offset:
            self.channels[bus].play(sound, loops=-1)
        else:
            self.channels[bus].play(sound)

    def _music_attack(self, sound, seconds):
        rate, bits, channels = self.mixer.get_init()
        incoming = self.mixer.Sound(buffer=memoryview(sound).cast('B'))
        size = round(rate * seconds) * channels * (abs(bits) // 8)
        head = memoryview(incoming).cast('B')[:size]
        head[:] = fade_pcm(head, rate, channels, into=seconds)
        return incoming

    def _from(self, sound, offset):
        rate, bits, channels = self.mixer.get_init()
        start = int(max(0, offset) * rate) * (abs(bits) // 8 * channels)
        return self.mixer.Sound(buffer=sound.get_raw()[start:] or bytes(abs(bits) // 8 * channels))

    def _play_silence(self, bus, cue, offset, tempo):
        """A silent song or sound: its file's silence again and again for its
        length, so the game counts it playing as long; an effect of none
        stops the one playing, as the speaker's empty sounds do."""
        channel = self.channels[bus]
        remaining = (self.silent[cue] - max(0, offset)) / tempo
        if bus == 'music':
            self.music_sounding = False
        elif getattr(self, 'single_voice', False):
            if self._song_sounds():
                return
            for other in self._speaker_effect_buses(keep=channel):
                # Empty effects still stop the previous game cue. A silent
                # footstep needs no speaker and must not cut a bat in half.
                if other is not self.ambient_channel:
                    other.stop()
            self.effects.clear()
        if remaining <= 0:
            channel.stop()
            return
        silence = self.sounds[cue]
        channel.play(silence, loops=max(1, math.ceil(remaining / max(silence.get_length(), 0.01))) - 1)

    def busy(self, bus):
        self.expire_speaker_loop()
        # LevelExit polls the music channel after regular game flushes stop.
        if bus == 'music' and getattr(self, 'ambient_tails', None):
            self.retire_ambient_tails()
        channel = self.channels[bus]
        return channel.get_busy() and channel not in getattr(self, 'fading_effects', ())

    def victory_end(self, cue, *, card):
        """Measure once per loaded arrangement, including its playback trim."""
        if cue not in self.victory_ends:
            sound = self.sounds.load(cue, fallback=False)
            if sound is None:
                return None
            rate, _, channels = self.mixer.get_init()
            self.victory_ends[cue] = victory_phrase_end(sound, rate, channels, card=card)
        return self.victory_ends[cue]

    def track_victory(self, offset):
        if self.victory_clock is None:
            self.victory_clock = VictoryClock(self.mixer)
        self.victory_clock.start(self.music_channel_ids[self.channels['music']], offset)
        return self.victory_clock

    def exploration_start(self, cue):
        """Time of the first nonzero frame of the exploration recording."""
        sound = self.sounds[cue]
        rate, _, channels = self.mixer.get_init()
        samples = np.frombuffer(sound, dtype='<i2')
        # Skip only digital silence. Keep a quiet attack, even at one LSB.
        first = int(np.argmax(samples != 0)) // channels if samples.size else 0
        return first / rate

    def release_music(self, seconds, *, prepared=False, ruins_in=None):
        """Free the current voice now, keeping its fade separate from hotkey switches."""
        if self.combat_spare is None:
            self.combat_spare = new_music_channel(self)
        old = self.channels['music']
        self.combat_spare.set_volume(old.get_volume())
        if not prepared:
            self._release_ambient('music', old, self.music_channel_ids[old], seconds, ruins_in=ruins_in)
        self.channels['music'], self.combat_spare = self.combat_spare, old

    def ring_out_music(self):
        """Move the song on the music channel to a channel of its own, where
        it plays to the end of its file, and free the music channel."""
        if self.music_tail is None:
            self.music_tail = new_music_channel(self)
        tail = self.music_tail
        tail.stop()
        tail.set_volume(self.channels['music'].get_volume())
        self.music_tail, self.channels['music'] = self.channels['music'], tail

    def retain_horse(self):
        if self.horse_ending is None:
            self.horse_ending = HorseEnding(self.mixer, self.music_channel_ids)
        self.horse_ending.take(self)

    def switch_song(self, cue, offset, gain, *, horse_position=None):
        if not self.channels['music'].get_busy():
            return False
        sound = self.sounds.load(cue, fallback=False)
        if sound is None:
            return False
        if offset < self.music_fade_in and cue not in self.silent:
            # Resume the incoming track's envelope at the new playhead.
            # The hotkey's shorter crossfade is applied on top of it.
            sound = self._music_attack(sound, self.music_fade_in)
        ending = self.horse_ending
        ride = None
        if horse_position is not None and ending is not None and ending.busy():
            ride = self.sounds.load(scene_sound_key(25006, 0), fallback=False)
        if not crossfade_music(self, sound, offset, gain, silent_duration=self.silent.get(cue)):
            return False
        if ride is not None:
            crossfade_music(ending, ride, horse_position, gain)
        self.music_sounding = cue not in self.silent
        return True

    def playing_effects(self):
        self.expire_speaker_loop()
        for cue, channel in tuple(self.effects.items()):
            if not channel.get_busy():
                del self.effects[cue]
            elif cue == TRAP_OPEN and TRAP_MOTION in self.effect_loops:
                # SDL already crossed the boundary, even between game updates.
                loop = self.effect_loops[TRAP_MOTION]
                index = self.effect_channel_ids[channel]
                if loop.positions.get(index, -1) >= loop.prefix_frames:
                    self.effects[TRAP_MOTION] = self.effects.pop(TRAP_OPEN)
        return tuple(self.effects)

    def play_effect(self, cue, *, tempo=1):
        self.playing_effects()
        if cue in self.effects:
            return
        if cue in getattr(self, 'silent', {}) or getattr(self, 'single_voice', False):
            self.play('effect', cue, tempo=tempo)   # the speaker's one sound
            return
        if cue == SURF_CUE:
            self._stop_ambient_tail('effect')
        loop = self.effect_loops.get(TRAP_MOTION if cue == TRAP_OPEN else cue)
        if loop is not None:
            if cue == TRAP_OPEN and (not loop.prefix_frames or TRAP_MOTION in self.effects):
                # Another panel opens over the shared motion. Play its clack alone.
                self.sustain_effect(TRAP_MOTION)
                loop = None
            elif cue == TRAP_MOTION and TRAP_OPEN in self.effects:
                return
            else:
                loop.tail.stop()
        channel = next((item for item in self.effect_channels if not item.get_busy()), None)
        if channel is None:
            index = self.mixer.get_num_channels()
            self.mixer.set_num_channels(index + 1)
            channel = self.mixer.Channel(index)
            self.effect_channels.append(channel)
            self.effect_channel_ids[channel] = index
        self._end_effect_fade(channel)
        channel.set_volume(self.effect_volume)
        if cue == 26 and self.gate_duck is not None:
            self.gate_duck.watch(self.effect_channel_ids[channel], 'impact')
        if loop is not None:
            index = self.effect_channel_ids[channel]
            loop.start(index, 0 if cue == TRAP_OPEN else loop.prefix_frames)
        if cue == SURF_CUE or loop is not None:
            channel.play(self.sounds[cue], loops=-1)
        else:
            sound = self.sounds[cue]
            channel.play(sound if tempo == 1 else self._replay_effect(sound, tempo, cue))
        self.effects[cue] = channel
        if loop is not None:
            loop.renew(index)

    def sustain_effect(self, cue):
        channel = self.effects.get(cue)
        if channel is not None and cue in self.effect_loops:
            self.effect_loops[cue].renew(self.effect_channel_ids[channel])

    def release_effect(self, cue):
        loop = self.effect_loops.get(cue)
        if loop is None:
            self.stop_effect(cue)
            return
        channel = self.effects.pop(cue, None)
        if cue == TRAP_MOTION and channel is None and TRAP_OPEN in self.effects:
            # A very early close also cancels the upcoming motion.
            if self.effect_channel_ids[self.effects[TRAP_OPEN]] in loop.positions:
                channel = self.effects.pop(TRAP_OPEN)
        if channel is not None:
            loop.tail.fade(channel, self.effect_channel_ids[channel], loop.release)

    def stop_effect(self, cue):
        channel = self.effects.pop(cue, None)
        if channel is not None:
            channel.stop()

    def release_surf(self):
        # DesertFunc requests the stop on every cave tick. Remove the loop
        # from arbitration on the first one and let the release run once.
        channel = self.effects.pop(SURF_CUE, None)
        if channel is not None:
            self._release_ambient('effect', channel, self.effect_channel_ids[channel], SURF_RELEASE)

    def prepare_ruins_exit(self, interval):
        channel = self.channels['music']
        tail = self.ambient_tails.get('music')
        if not channel.get_volume() or (tail is not None and tail.channel is not None):
            return
        self._release_ambient('music', channel, self.music_channel_ids[channel],
                              AMBIENT_RELEASE[0], ruins_in=interval)
        self.sounds.load(RUINS_EXIT_SONG, fallback=True)

    def _release_ambient(self, bus, channel, index, seconds, *, ruins_in=None):
        if bus not in self.ambient_tails:
            self.ambient_tails[bus] = AmbientTail(self.mixer)
        self.ambient_tails[bus].fade(channel, index, seconds, ruins_in=ruins_in)

    def _stop_ambient_tail(self, bus):
        tail = getattr(self, 'ambient_tails', {}).get(bus)
        if tail is not None:
            tail.stop()

    def retire_ambient_tails(self):
        for tail in self.ambient_tails.values():
            tail.retire()

    def play_ui(self, kind):
        # A new note replaces the one still ringing on its channel, as a string plucked again does.
        if kind == 'hover':
            sound = self.ui_hover_notes[self.ui_hover_step % len(self.ui_hover_notes)]
            self.ui_hover_step += 1
        elif kind in self.ui_sounds:
            sound = self.ui_sounds[kind]
        else:
            return   # a sound made from the game's resources that this installation lacks
        self.ui_channels[kind].play(sound)

    def stop_ui(self):
        self.stop_volume_sample()
        for channel in self.ui_channels.values():
            channel.stop()

    def play_volume_sample(self, kind, gain):
        # A short potion melody from the selected soundtrack, or one sword clash.
        # Keep the paused game channels, cue queues and song position intact.
        sample = (self.ui_hover_notes[0] if kind == 'master' else
                  next((self.sounds[cue] for cue in VOLUME_SAMPLES[kind]
                        if cue in self.sounds and cue not in getattr(self, 'silent', {})), None))
        if sample is None or not gain:
            self.stop_volume_sample()
            return
        if self.volume_sample_channel is None:
            index = self.mixer.get_num_channels()
            self.mixer.set_num_channels(index + 1)
            self.volume_sample_channel = self.mixer.Channel(index)
        channel = self.volume_sample_channel
        channel.set_volume(gain)
        if channel.get_sound() is not sample:
            channel.play(sample)

    def set_volume_sample_gain(self, gain):
        if self.volume_sample_channel is not None:
            self.volume_sample_channel.set_volume(gain)

    def stop_volume_sample(self):
        if self.volume_sample_channel is not None:
            self.volume_sample_channel.stop()

    def set_ui_volume(self, volume):
        """The menu sounds' volume (a channel keeps it from one sound to the next)."""
        self.ui_volume = volume
        for channel in self.ui_channels.values():
            channel.set_volume(volume)

    def stop(self, bus):
        self._stop_ambient_tail(bus)
        self.channels[bus].stop()
        if bus == 'music':
            self.music_fade_in = 0
            for channel in self._music_tails():
                channel.stop()
        if bus == 'effect':
            for channel in self._ambient_channels():
                channel.stop()
            for loop in getattr(self, 'effect_loops', {}).values():
                loop.tail.stop()
            for channel in tuple(getattr(self, 'fading_effects', ())):
                self._end_effect_fade(channel)
            for cue in tuple(self.effects):
                self.stop_effect(cue)
        voice = self._gate_voice(bus)
        if voice is not None:
            voice.gate_tail.stop()
            if self.gate_release is not None:
                self.gate_release.cancel(voice.effect_channel)
                self.gate_release.cancel(voice.tail_channel)

    def set_volume(self, bus, volume):
        self.channels[bus].set_volume(volume)
        if not volume:
            self._stop_ambient_tail(bus)
        if bus == 'music':
            ending = getattr(self, 'horse_ending', None)
            ride_channel = ending.channels['music'] if ending is not None else None
            for channel in self._music_tails():
                if not volume and channel is not ride_channel:
                    # A pending SDL fade-out would restore its starting gain.
                    channel.stop()
                channel.set_volume(volume)
        if bus == 'effect':
            self.effect_volume = volume
            self._apply_ambient_volume()
            if not volume:
                for loop in getattr(self, 'effect_loops', {}).values():
                    loop.tail.stop()
                for channel in tuple(getattr(self, 'fading_effects', ())):
                    self._end_effect_fade(channel)
            for channel in self.effect_channels:
                channel.set_volume(volume)
        voice = self._gate_voice(bus)
        if voice is not None:
            voice.gate_tail.set_volume(volume)
            if not volume:
                voice.gate_tail.stop()

    def play_ambient(self, kind, pan=0.0, *, tempo=1):
        """One of the ambience's sounds, from pan -1 (left) to 1 (right), gently."""
        sounds = self.ambient_sounds
        if self.single_voice:
            # A bat can replace another bat, never a song, gate or game cue.
            if self._song_sounds() or any(channel.get_busy() for channel in
                                          self._speaker_effect_buses(keep=self.ambient_channel)):
                return
            sounds = self.speaker_ambient_sounds
        if self.ambient_channel is None:
            index = self.mixer.get_num_channels()
            self.mixer.set_num_channels(index + 1)
            self.ambient_channel = self.mixer.Channel(index)
        else:
            # SDL removes panning when replacing a playing sound. End it
            # before setting the new sound's side and volume.
            self._end_effect_fade(self.ambient_channel)
            self.ambient_channel.stop()
        # Constant power, as loud in the middle as unpanned.
        angle = (max(-1.0, min(1.0, pan)) * AMBIENT_PAN + 1) * math.pi / 4
        self.ambient_pan = (min(1.0, math.cos(angle) * math.sqrt(2)),
                            min(1.0, math.sin(angle) * math.sqrt(2)))
        self._apply_ambient_volume()
        sound = sounds[kind]
        self.ambient_channel.play(sound if tempo == 1 else self._replay_effect(sound, tempo))

    def _apply_ambient_volume(self):
        # A paused squeak can outlive a change of master or effects volume.
        for channel in self._ambient_channels():
            left, right = self.ambient_pan
            channel.set_volume(self.effect_volume * left, self.effect_volume * right)

    def _ambient_channels(self):
        return () if getattr(self, 'ambient_channel', None) is None else (self.ambient_channel,)

    def _music_tails(self):
        if getattr(self, 'combat_spare', None) is not None:
            yield self.combat_spare
        if getattr(self, 'music_tail', None) is not None:
            yield self.music_tail
        ending = getattr(self, 'horse_ending', None)
        if ending is not None:
            yield ending.channels['music']
            if ending.music_tail is not None:
                yield ending.music_tail

    def pause(self, paused):
        for channel in (*self.channels.values(), *self._gate_tails(), *self.effect_channels,
                        *self._ambient_channels(), *self._music_tails()):
            (channel.pause if paused else channel.unpause)()

    def close(self):
        self.stop_ui()
        if self.sounds.reader is not None:
            self.sounds.reader.shutdown(wait=False, cancel_futures=True)
        self.replay_effects = None
        if self.victory_clock is not None:
            self.victory_clock.cancel(self.victory_clock.channel)
        for tail in self.ambient_tails.values():
            tail.stop()
        for channel in (*self.channels.values(), *self._gate_tails(), *self.effect_channels,
                        *self._ambient_channels(), *self._music_tails()):
            channel.stop()
        self.effects.clear()
        if self.gate_duck is not None:
            self.gate_duck.close()
        for sustain in getattr(self, 'gate_sustains', {}).values():
            sustain.close()
        for loop in getattr(self, 'effect_loops', {}).values():
            loop.close()
        if self.gate_release is not None:
            for bus in self.channels:
                voice = self._gate_voice(bus)
                if voice is not None:
                    self.gate_release.cancel(voice.effect_channel)
                    self.gate_release.cancel(voice.tail_channel)
        if self.channel_base:
            self.mixer.set_num_channels(self.channel_base)
        else:
            self.mixer.quit()


class AudioEngine:
    def __init__(self, directory=ASSET_DIR / "audio", playback=None, rng=None,
                 *, mix_mechanisms=True, mix_effects=None, split_mechanisms=None, music_source=MAC_MUSIC,
                 channel_base=0):
        directory = Path(directory)
        self.manifest = json.loads((directory / "manifest.json").read_text(encoding="ascii"))
        if self.manifest.get("schema") != 1:
            raise ValueError("Game audio needs to be imported again")
        self.cues = {int(key): value for key, value in self.manifest["cues"].items()}
        self.scene_cues = dict(self.manifest.get("scene_cues", {}))
        self.directory = directory
        # The Macintosh songs' entries, and their DOS versions when prepared;
        # its digitized sounds, and the PC speaker's in their place.
        self.mac_music = {key: entry for key, entry in (*self.cues.items(), *self.scene_cues.items())
                          if entry.get('kind') == 'midi' and entry.get('file')}
        self.mac_effects = {key: entry for key, entry in (*self.cues.items(), *self.scene_cues.items())
                            if entry.get('kind') == 'pcm' and entry.get('file')}
        self.dos_versions, self.speaker_effects = {}, {}
        self.music_source = MAC_MUSIC
        for source in DOS_MUSIC_SOURCES:
            self.read_dos_music(source)
        self.mix_mechanisms = mix_mechanisms
        self.mix_effects = mix_mechanisms if mix_effects is None else mix_effects
        self.split_mechanisms = (self.mix_mechanisms and self.mix_effects
                                 if split_mechanisms is None else
                                 bool(split_mechanisms and self.mix_mechanisms))
        self.gate_events = None
        self.pending_effects = {}
        self.stopped_effects = set()
        self.played = ghost_sound.Played()
        self.effect_buses = ("effect", "mechanism") if mix_mechanisms else ("effect",)
        if self.split_mechanisms:
            self.effect_buses += ('closing',)
        # Skip the Macintosh entries the chosen source replaces at once.
        start = music_source if self.music_source_available(music_source) else MAC_MUSIC
        replaced = frozenset(self.dos_versions.get(start, ())) if start != MAC_MUSIC else frozenset()
        self.playback = playback or MixerPlayback(
            directory, {**self.cues, **self.scene_cues}, mix_mechanisms=mix_mechanisms,
            split_mechanisms=self.split_mechanisms, unread=replaced, channel_base=channel_base)
        self.rng = rng or random.Random()
        self.current_effect = self.current_music = None
        self.pending_effect = None
        self._clear_pending_song()
        self.current_mechanism = self.pending_mechanism = None
        self.current_closing = self.pending_closing = None
        self.paused = False
        self.sound_enabled = self.music_enabled = True
        self.current_music_ambient = False
        self.current_music_group = None
        self.level_music = None
        self.room_song_scope = None
        self.room_song_requested = False
        self.last_ui_hover_at = float('-inf')
        self.music_fade_in_pending = False
        # A selection can change while paused, or the current piece may be
        # too near its end to switch. Keep the actual arrangement separately.
        self.playing_song = None
        self.scene_managed = False
        self.scene_timing = {}
        self.pending_music_switch = False
        self.speaker_effects_active = False
        # Seconds into the current song where the game counts it ended, or None.
        self.music_end = None
        self.victory_clock = None
        # Position in the ride corresponding to time zero of the first
        # temple song, while the two play together.
        self.horse_start = None
        self.volume_levels = dict.fromkeys(VOLUME_KINDS, VOLUME_LEVELS)
        # The playback made the Macintosh's sounds; then those of the source asked for.
        if music_source != MAC_MUSIC and self.music_source_available(music_source):
            self._play_music_from(music_source)

    @property
    def speaker(self):
        """The PC speaker version plays: songs and effects on one speaker."""
        return getattr(self, 'music_source', MAC_MUSIC) == DOS_SPEAKER_MUSIC

    def bus_volume(self, bus):
        """The volume a bus plays at: the master volume times its own (the
        music's, or the sounds' for every other bus), silent with sound off."""
        if not self.sound_enabled:
            return 0.0
        levels = getattr(self, 'volume_levels', {})
        own = levels.get('music' if bus == 'music' else 'sound', VOLUME_LEVELS)
        return level_gain(levels.get('master', VOLUME_LEVELS)) * level_gain(own)

    def set_volume_level(self, kind, level):
        """Set one of VOLUME_KINDS to a level (kept within 0..VOLUME_LEVELS); the level set."""
        level = max(0, min(VOLUME_LEVELS, int(level)))
        self.volume_levels[kind] = level
        self.apply_volumes()
        return level

    def practice_audio(self):
        """Create a private mixer bank for a single practice session."""
        mixer = getattr(self.playback, 'mixer', None)
        if mixer is None:
            return None
        base = mixer.get_num_channels()
        try:
            other = AudioEngine(self.directory, mix_mechanisms=self.mix_mechanisms, mix_effects=self.mix_effects,
                                split_mechanisms=self.split_mechanisms, music_source=self.music_source,
                                channel_base=base)
            other.copy_settings(self)
            return other
        except Exception:
            mixer.set_num_channels(base)
            raise

    def copy_settings(self, other):
        """Apply the player's changes while retaining this engine's own playheads."""
        self.volume_levels.update(other.volume_levels)
        self.set_sound_enabled(other.sound_enabled)
        self.set_music_enabled(other.music_enabled)
        if self.music_source != other.music_source:
            if other.music_source in DOS_MUSIC_SOURCES:
                self.read_dos_music(other.music_source)
            return self.set_music_source(other.music_source)
        return False

    def apply_volumes(self):
        # Keep the cue clock running while silent: death/retry waits on playback.
        for bus in (*getattr(self, 'effect_buses', ('effect',)), "music"):
            self.playback.set_volume(bus, self.bus_volume(bus))
        set_ui_volume = getattr(self.playback, 'set_ui_volume', None)
        if set_ui_volume is not None:
            set_ui_volume(level_gain(getattr(self, 'volume_levels', {}).get('master', VOLUME_LEVELS)))

    def read_dos_music(self, source):
        """Read the DOS music of `source` (DOS_MUSIC_SOURCES) from the audio
        folder, as when the game started or after it was prepared; True when
        it is available. Prepared again while it plays, its songs come from
        the new files (the Macintosh's, if none came)."""
        dos = dos_music(self.directory, source)
        self.dos_versions[source] = {
            key: found for key, entry in self.mac_music.items()
            if (found := dos_music_entry(self.directory, dos, key, entry, source)) is not None}
        if source == DOS_SPEAKER_MUSIC:
            self.speaker_effects = speaker_effects(self.directory, dos, getattr(self, 'mac_effects', {}),
                                                   getattr(self, 'mac_effects', {}))
        available = self.music_source_available(source)
        if source == getattr(self, 'music_source', None):
            self._play_music_from(source if available else MAC_MUSIC)
        return available

    def music_source_available(self, source):
        return source == MAC_MUSIC or bool(getattr(self, 'dos_versions', {}).get(source))

    def volume_sample_gain(self, kind):
        if kind == 'master':
            return level_gain(self.volume_levels['master'])
        return self.bus_volume('music' if kind == 'music' else 'effect')

    def adjust_volume_sample(self, kind):
        adjust = getattr(self.playback, 'set_volume_sample_gain', None)
        if adjust is not None:
            adjust(self.volume_sample_gain(kind))

    def play_volume_sample(self, kind):
        play = getattr(self.playback, 'play_volume_sample', None)
        if play is not None and self.sound_enabled:
            play(kind, self.volume_sample_gain(kind))

    def stop_volume_sample(self):
        stop = getattr(self.playback, 'stop_volume_sample', None)
        if stop is not None:
            stop()

    def soundtrack_entry(self, key, source):
        """Look up a specific arrangement without changing the paused game's sound bank."""
        if source == DOS_SPEAKER_MUSIC and key in self.speaker_effects:
            return self.speaker_effects[key]
        return self.dos_versions.get(source, {}).get(key) or self.mac_music.get(key) or self.mac_effects.get(key)

    def _use_music(self, source):
        """Point the songs' entries at `source`, and the sounds' at the PC
        speaker's when it is that; {key: entry} of those changed."""
        versions = self.dos_versions.get(source, {})
        effects = getattr(self, 'speaker_effects', {}) if source == DOS_SPEAKER_MUSIC else {}
        changed = {}
        for key, mac in (*self.mac_music.items(), *getattr(self, 'mac_effects', {}).items()):
            entry = versions.get(key, effects.get(key, mac))
            table = self.cues if isinstance(key, int) else self.scene_cues
            if table.get(key) is not entry:
                table[key] = changed[key] = entry
        self.music_source = source
        return changed

    def set_music_source(self, source):
        """Select a soundtrack, including the current song where possible."""
        if source == self.music_source or not self.music_source_available(source):
            return False
        self._play_music_from(source)
        return True

    def _play_music_from(self, source):
        switching = self.music_source != source
        changed = self._use_music(source)
        reload = getattr(self.playback, 'reload', None)
        if reload is not None:
            reload(changed)
        if self.scene_managed or not self.paused:
            self._switch_effects()
        if switching and self.playing_song and not self.scene_managed:
            self.pending_music_switch = self.paused
            if not self.paused:
                self._switch_game_song()

    def _switch_effects(self):
        """Only the speaker replaces the game's digitized effects."""
        if self.speaker == self.speaker_effects_active:
            return
        single = getattr(self.playback, 'set_single_voice', None)
        if single is not None:
            single(self.speaker, fade=not self.paused and not self.scene_managed)
        self.speaker_effects_active = self.speaker
        for bus in self.effect_buses:
            if single is None:
                self.playback.stop(bus)
            setattr(self, f'current_{bus}', None)
            setattr(self, f'pending_{bus}', None)
        self.pending_effects.clear()
        self.gate_events = None

    def _victory_return_ready(self):
        """The next regular update could miss the end of a shortened rest."""
        if (self.victory_clock is None or self.speaker or self.paused
                or self.music_end >= self.playing_song[1]['duration']):
            return False
        return self.music_end - self.victory_clock.elapsed() <= .100

    def _victory_entry(self, cue, entry):
        # Speaker victories have no excess rest. Its silent placeholders
        # keep sequencer time for hotkeys and never occupy the effects voice.
        if (cue not in VICTORY_RELEASE or entry.get('silent') or not entry.get('duration')
                or entry.get('music_source') == DOS_SPEAKER_MUSIC):
            return entry
        measure = getattr(self.playback, 'victory_end', None)
        if measure is not None:
            end = measure(cue, card=entry.get('music_source') in (DOS_SB_MUSIC, DOS_MT32_MUSIC))
            if isinstance(end, (int, float)):
                return {**entry, 'victory_end': min(end, entry['duration'])}
        return entry

    def _track_song(self, key, entry, offset, *, scene=False, horse_start=None):
        self.playing_song = key, entry
        self.horse_start = horse_start
        self.scene_managed = scene
        self.pending_music_switch = False
        self.music_clock = [None if self.paused else time.monotonic(), offset]
        self.music_end = (entry['duration'] if not scene and entry.get('music_source') in DOS_MUSIC_SOURCES
                          else None)
        self.victory_clock = None
        if not scene and 'victory_end' in entry:
            self.music_end = min(entry['duration'], entry['victory_end'] + VICTORY_REST)
            self.victory_clock = self.playback.track_victory(offset)

    def _switch_game_song(self):
        """Change only the recording and clock. Keep the game cue and all requests."""
        self.pending_music_switch = False
        key, old = self.playing_song
        new = self.cues.get(key) if isinstance(key, int) else self.scene_cues.get(key)
        switch = getattr(self.playback, 'switch_song', None)
        if not new or new.get('file') == old.get('file') or switch is None:
            return
        elapsed = self.music_elapsed()
        if elapsed is None or not old.get('duration') or not new.get('duration'):
            return
        if 'victory_end' in old and elapsed >= old['victory_end']:
            if self.speaker:
                # The old recording is already quiet. Keep its clock, but
                # let the speaker play effects during the remaining rest.
                self.playback.music_sounding = False
            return  # The selection applies to the next song.
        try:
            if 'exploration_start' in old and elapsed < old['exploration_start']:
                # The two recordings may have different silent lead-ins.
                # Preserve the remaining rest, not the position in silence.
                wait = old['exploration_start'] - elapsed
                first = self.playback.exploration_start(key)
                offset = first - wait
                self.playback.play('music', key, offset=offset)
                self._track_song(key, {**new, 'exploration_start': first}, offset)
                return
            new = self._victory_entry(key, new)
            offset = game_position(self.current_music, old, new, elapsed, scene=self.scene_timing.get(str(key)))
            if offset is None:
                return
            # The temple song maps between different tempos, but the
            # retained ride always follows the movie's absolute seconds.
            options = {}
            horse_start = None
            if self.horse_start is not None:
                position = self.horse_start + elapsed
                if position <= HORSE_END_SECONDS - CROSSFADE_MS / 1000:
                    options['horse_position'] = position
                    horse_start = position - offset
            if switch(key, offset, self.bus_volume('music'), **options):
                self._track_song(key, new, offset, horse_start=horse_start)
        except (OSError, RuntimeError, ValueError):
            logging.getLogger(__name__).exception("Could not switch game music %s to %s", key, self.music_source)

    def song_metadata(self, cue, *, source=None):
        """game_song's metadata of a song when it plays from another source
        than its MIDI file (the DOS music), else None."""
        entry = self.cues.get(cue) if source is None else self.soundtrack_entry(cue, source)
        if not entry or entry.get('music_source') not in DOS_MUSIC_SOURCES:
            return None
        return {"duration": entry["duration"], "markers": dict(entry["markers"]), "kind": 0}

    def begin_scene_music(self, sounds):
        """Hand the playhead to IntroPlayer, including carpet and throne songs.
        Keep the original marker map if a song carries back into gameplay."""
        self.scene_managed = True
        self.pending_music_switch = False
        self.scene_timing = sounds

    def scene_metadata(self, sounds, *, source=None):
        """A scene's {key: sound metadata}, with the length and cue points of
        the songs that play from another source (the DOS music)."""
        result = dict(sounds)
        for key, metadata in sounds.items():
            if not isinstance(metadata, dict) or metadata.get('kind') != 0:
                continue
            cue = int(key) if str(key).isdigit() else key
            entry = (self.soundtrack_entry(cue, source) if source is not None
                     else self.scene_cues.get(key) or self.cues.get(cue))
            if entry and entry.get('music_source') in DOS_MUSIC_SOURCES:
                result[key] = {**metadata, 'duration': entry['duration'], 'markers': dict(entry['markers'])}
        return result

    def switch_scene_song(self, resource_id, offset):
        key = scene_sound_key(resource_id, 0)
        cue = key if key in self.scene_cues else resource_id
        entry = self.scene_cues.get(key) or self.cues.get(cue)
        switch = getattr(self.playback, 'switch_song', None)
        if self.paused or self.current_music != resource_id or switch is None or not entry or entry.get('silent'):
            return False
        if not switch(cue, offset, self.bus_volume('music')):
            return False
        self._track_song(cue, entry, offset, scene=True)
        return True

    def play_ambient(self, kind, pan=0.0, *, tempo=1):
        """A sound of the optional ambience, such as the ruins' bat waking."""
        if not self.sound_enabled or self.paused:
            return
        play = getattr(self.playback, 'play_ambient', None)
        if play is not None:
            if tempo == 1:
                play(kind, pan)
            else:
                play(kind, pan, tempo=tempo)
            if kind == 'bat':
                self.played.pending.append((ghost_sound.BAT, 0, round(pan * 1000)))

    def play_ui(self, kind):
        if not self.sound_enabled:
            return
        now = time.perf_counter()
        if kind == 'hover':
            if now - self.last_ui_hover_at < 0.18:
                return
            self.last_ui_hover_at = now
        elif kind == 'click':
            self.last_ui_hover_at = now
        play = getattr(self.playback, 'play_ui', None)
        if play is not None:
            play(kind)

    def configure_level(self, level):
        self.level_music = {'bank': struct.unpack_from('>h', level, 0x2186)[0],
                            'groups': struct.unpack_from('>960h', level, 0x424a)}

    def read_music_ahead(self, following=None):
        """Give a cold disk a head start without selecting or decoding a song."""
        if self.paused or not self.music_enabled or not self.sound_enabled:
            return
        sounds = getattr(self.playback, 'sounds', None)
        if not self.level_music or not isinstance(sounds, _Sounds):
            return
        banks = self.manifest['ambient']
        bank = banks[self.level_music['bank']]
        # The beach has no ambient pool. Its spare time can cover the first
        # cave song too, once the next level's renderer is prepared.
        if not bank['starts'] and following is not None and 0 <= following < len(banks):
            bank = banks[following]
        sounds.read_ahead(bank)

    def available(self, cue):
        return cue in self.cues and bool(self.cues[cue].get("file"))

    def _music_handoff(self, transition):
        """Only interrupt a live song. Let an ended DOS song ring out naturally."""
        ring_out = getattr(self.playback, 'ring_out_music', None)
        if ring_out is not None and self._song_ringing():
            ring_out()
        elif (transition and self.mix_effects and not self.speaker
              and hasattr(self.playback, 'retire_ambient_tails') and self.playback.busy('music')):
            return transition
        return 0, 0

    def play_intro(self, resource_id, kind, offset=0):
        self._switch_effects()
        banked = scene_sound_key(resource_id, kind)
        cue = banked if banked in self.scene_cues else resource_id
        metadata = self.scene_cues.get(banked) if cue == banked else self.cues.get(cue)
        if not metadata or not metadata.get('file'):
            raise ValueError(f"Intro audio {resource_id} is missing; import the game again")
        bus = "music" if kind == 0 else "effect"
        fade_out = 0
        if kind == 0:
            if resource_id == 25004 and not offset and self.current_music_ambient:
                fade_out, _ = self._music_handoff(AMBIENT_RELEASE)
            self.music_fade_in_pending = False
            self.current_music = resource_id
            self.current_music_ambient = False
            self.current_music_group = None
            self._clear_pending_song()
        else:
            if self.mix_effects:
                self.pending_effects.clear()
                self.playback.stop('effect')
            if self.speaker and not metadata.get('absent'):
                # The cutscenes play their sounds past the game's
                # arbitration: on the one speaker the last asked for plays,
                # and the song stops (its time still runs).
                self.playback.stop('music')
            self.current_effect = resource_id
            self.pending_effect = None
        if offset:
            self.playback.play(bus, cue, offset=offset)
        elif fade_out:
            self.playback.play(bus, cue, fade_out=fade_out)
        else:
            self.playback.play(bus, cue)
        if kind == 0:
            # The credits scroll on their own timer. IntroPlayer owns all
            # other scene changes, including any outstanding marker waits.
            self._track_song(cue, metadata, offset, scene=cue != CREDITS_SONG)
        if self.paused:
            self.playback.pause(True)

    def carry_story_music(self, cue):
        """Keep a completed scene's theme and soften the following ambience."""
        if self.current_music != cue or not self._song_sounding():
            return False
        self.music_fade_in_pending = True
        return True

    def _overlap_horse(self):
        # PC Speaker has no audible temple theme. Leave the ride on
        # its single voice until it reaches the end of its own fade.
        return (self.music_fade_in_pending and self.current_music == 25006
                and not self.speaker and hasattr(self.playback, 'retain_horse'))

    def add_sound(self, cue, actor_type=0):
        # Distinct effects mix; repeated cues coalesce. Mechanisms and the
        # comparison mode retain AddSound 5:4d84: smaller priorities win.
        # The PC speaker has one sound: every effect takes that rule.
        if not self.available(cue) or (actor_type == 1 and cue in (0, 294, 295, 300)):
            return
        speaker = self.speaker
        if self.mix_effects and cue not in MECHANISM_CUES and not speaker:
            self.pending_effects[cue] = None
            return
        bus = "mechanism" if self.mix_mechanisms and cue in MECHANISM_CUES and not speaker else "effect"
        pending = getattr(self, f"pending_{bus}")
        if pending is None or self.cues[cue]["priority"] <= self.cues[pending]["priority"]:
            setattr(self, f"pending_{bus}", cue)

    def prepare_ruins_exit(self, interval):
        """Start the outgoing envelope only. The next update still owns song 124."""
        prepare = getattr(self.playback, 'prepare_ruins_exit', None)
        if (prepare is None or self.paused or self.speaker or not self.mix_effects
                or self.pending_song is not None or not self.available(RUINS_EXIT_SONG)
                or not (self.current_music_ambient or self.current_music == 297)):
            return
        elapsed = self.music_elapsed()
        if elapsed is None or (self.music_end is not None and elapsed + interval >= self.music_end):
            return  # A finished DOS song will keep its natural decay.
        prepare(interval)

    def add_song(self, cue, ambient=False, *, transition=None, death=False):
        # AddSong 5:4d58 retains the first request in the current game frame.
        if self.pending_song is None and self.available(cue):
            if transition is None and not ambient:
                # The desert success cue can interrupt the last stone's song.
                # Likewise stairs can be reached while OpenDoor is still playing.
                interrupts_ambient = cue in EXIT_SONGS or cue in POTION_SONGS or cue == TRANSFORM_SONG
                if ((self.current_music_ambient and interrupts_ambient)
                        or (self.current_music == 46 and cue == 47)
                        or (self.current_music == 297 and cue in STAIR_SONGS)):
                    transition = AMBIENT_RELEASE
            self.pending_song = cue
            self.pending_song_ambient = ambient
            self.pending_death_song = death
            self.pending_music_group = None
            self.pending_transition = transition

    def _clear_pending_song(self):
        self.pending_song = None
        self.pending_song_ambient = False
        self.pending_death_song = False
        self.pending_music_group = None
        self.pending_victory_return = False
        self.pending_transition = None

    def stop_song(self, cue):
        """PrinceResetSnd 5:5252 for a song: stop it if it is pending or playing."""
        if self.pending_song == cue:
            self._clear_pending_song()
        if self.current_music == cue:
            # Hitting a wall resets the cast even if no room song follows.
            self._stop_music(release=AMBIENT_RELEASE[0] if cue == CAST_SONG else 0)
            self.current_music = None
            self.current_music_ambient = False
            self.current_music_group = None

    def room_song(self, location, cue=None):
        """Request a theme once per room visit and stop it on departure."""
        scope = (location, cue)
        if self.room_song_scope != scope:
            previous = self.room_song_scope[1] if self.room_song_scope is not None else None
            if previous is not None:
                self.stop_song(previous)
            self.room_song_scope = scope
            self.room_song_requested = False
        if cue is not None and not self.room_song_requested and self.music_enabled:
            self.room_song_requested = True
            self.add_song(cue, ambient=True)

    def drain(self, state, audible=True, *, gate_events=None):
        attributed = self.split_mechanisms and gate_events is not None and not self.speaker
        if attributed:
            if self.gate_events is None:
                self.gate_events = []
            if audible:
                self.gate_events.extend(event for event in gate_events
                                        if event.cue not in self.stopped_effects)
        for cue in state.sound_events:
            # A landing can stop the scream before its queued frame is drained.
            if (audible and cue not in self.stopped_effects
                    and not (attributed and cue in MECHANISM_CUES)):
                self.add_sound(cue, state.actor_type)
        state.sound_events.clear()

    @property
    def effect_busy(self):
        mixed = (*self.pending_effects, *(self.playback.playing_effects() if self.mix_effects else ()))
        return (any(cue != SURF_CUE for cue in mixed) or bool(self.gate_events)
                or any(self._effect_busy(bus) for bus in self.effect_buses))

    def _effect_busy(self, bus):
        return getattr(self, f"pending_{bus}") is not None or self.playback.busy(bus)

    def sound_playing(self, cue):
        return (cue in self.pending_effects
                or any(event.cue == cue for event in self.gate_events or ())
                or self.mix_effects and cue in self.playback.playing_effects()
                or any(getattr(self, f"pending_{bus}") == cue or
                       (getattr(self, f"current_{bus}") == cue and self.playback.busy(bus))
                       for bus in self.effect_buses))

    def song_playing(self, cue):
        return (self.pending_song == cue or
                (self.current_music == cue and self._song_sounding()))

    @property
    def music_busy(self):
        return self.pending_song is not None or self._song_sounding()

    def _song_ringing(self):
        """The song on the music bus is past its end, still sounding.

        Victories with long final rests can give way to exploration while
        the file finishes. A DOS song otherwise ends at its sequencer's last
        interrupt, when the driver's reset stops its notes. What the file has
        after that is the sound dying away (an MT-32's release and reverb,
        up to two seconds); the game goes on meanwhile, and the next song
        starts over it, as on the card."""
        end = getattr(self, 'music_end', None)
        if end is None:
            return False
        elapsed = self.music_elapsed()
        return elapsed is not None and elapsed >= end

    def _song_sounding(self):
        """A song plays on the music bus and has not reached its end."""
        return self.playback.busy('music') and not self._song_ringing()

    def _stop_music(self, *, release=0):
        """Stop the song; past its end, it dies away on its own instead."""
        ring_out = getattr(self.playback, 'ring_out_music', None)
        if ring_out is not None and self._song_ringing():
            ring_out()
        elif (release and self.mix_effects and not self.speaker
              and hasattr(self.playback, 'release_music') and self.playback.busy('music')):
            self.playback.release_music(release)
        else:
            self.playback.stop('music')
        self.music_end = None
        self.victory_clock = None
        self.horse_start = None
        self.playing_song = None
        self.pending_music_switch = False

    def death_ready(self):
        if self.mix_effects and any(cue not in UNAWAITED_CUES and cue != SURF_CUE for cue in
                                    (*self.pending_effects, *self.playback.playing_effects())):
            return False
        return all(getattr(self, f"current_{bus}") in UNAWAITED_CUES
                   or not self._effect_busy(bus) for bus in self.effect_buses)

    def death_song(self, method):
        cues = self.manifest["death_cues"]
        # AddKidDeathSong 5:4afc indexes a5-0x4396. Older manifests stop at
        # method 15 or 16, so resolve the missing entries from the same table.
        self.add_song(cues[method] if method < len(cues) else LATE_DEATH_CUES[method], death=True)

    def stop_sound(self, cue):
        if cue == SURF_CUE:
            self.played.surf = False
        self.played.pending.append((ghost_sound.STOP, cue, 0))
        self.stopped_effects.add(cue)
        self.pending_effects.pop(cue, None)
        if self.mix_effects:
            if (cue == SURF_CUE and not self.speaker and self.song_playing(50)
                    and hasattr(self.playback, 'release_surf')):
                self.playback.release_surf()
            elif (cue in EFFECT_LOOPS and not self.speaker
                  and hasattr(self.playback, 'release_effect')):
                self.playback.release_effect(cue)
            else:
                self.playback.stop_effect(cue)
        for bus in self.effect_buses:
            if getattr(self, f"pending_{bus}") == cue:
                setattr(self, f"pending_{bus}", None)
            if getattr(self, f"current_{bus}") == cue:
                self.playback.stop(bus)
                setattr(self, f"current_{bus}", None)

    def flush(self):
        if self.paused:
            return
        retire = getattr(self.playback, 'retire_ambient_tails', None)
        if retire is not None:
            retire()
        expire = getattr(self.playback, 'expire_speaker_loop', None)
        if expire is not None:
            expire()
        if self.gate_events is not None:
            self._prepare_gate_events()
        if self.mix_effects:
            # An empty swing and its contact are one event, not two layers.
            if any(cue in self.pending_effects for cue in (10, 12, 31)):
                self.pending_effects.pop(11, None)
            # Debris landing on a shooter plate is one impact. Keep its break
            # sound instead of stacking the trap's launch transient over it.
            if 26 in self.pending_effects:
                self.pending_effects.pop(65, None)
            if TRAP_OPEN in self.pending_effects:
                self.pending_effects.pop(TRAP_MOTION, None)
            playing = set(self.playback.playing_effects())
            for cue in self.pending_effects:
                if cue in playing:
                    if cue in EFFECT_LOOPS and hasattr(self.playback, 'sustain_effect'):
                        self.playback.sustain_effect(cue)
                        self.played.pending.append((ghost_sound.HOLD, cue, ghost_sound.MIXED))
                        continue
                    # The original restarts sword clashes, debris impacts and
                    # desert stone rises before the preceding tail ends.
                    if cue not in (10, 26, 52) or self.cues[cue]["mode"] != 2:
                        continue
                    self.playback.stop_effect(cue)
                self.playback.play_effect(cue)
                self.played.pending.append((ghost_sound.START, cue, ghost_sound.MIXED))
                if cue == SURF_CUE:
                    self.played.surf = True
            self.pending_effects.clear()
        for bus in self.effect_buses:
            cue = getattr(self, f"pending_{bus}")
            setattr(self, f"pending_{bus}", None)
            if cue is None:
                continue
            current = getattr(self, f"current_{bus}")
            interrupt = not self.playback.busy(bus) or current is None
            if current is not None and not interrupt:
                rule = self.cues[current]
                interrupt = ((rule["mode"] == 2 or (rule["mode"] == 1 and cue != current))
                             and self.cues[cue]["priority"] <= rule["priority"])
            if interrupt:
                self.playback.play(bus, cue)
                self.played.pending.append((ghost_sound.START, cue, ghost_sound.BUSES.index(bus)))
                setattr(self, f"current_{bus}", cue)
            elif cue == current and cue in GATE_LOOP_CUES:
                sustain = getattr(self.playback, "sustain_gate", None)
                if sustain is not None:
                    sustain(bus) if bus == 'closing' else sustain()
                    self.played.pending.append((ghost_sound.HOLD, cue, ghost_sound.BUSES.index(bus)))
        if self.pending_song is not None:
            fade_in = 0
            horse_start = None
            if self.music_fade_in_pending and self.pending_song_ambient:
                fade_in = TEMPLE_FADE_IN
                elapsed = self.music_elapsed()
                if self._overlap_horse() and elapsed is not None:
                    self.playback.retain_horse()
                    horse_start = elapsed
                    fade_in = temple_rise(elapsed, self.music_source)
            offset = 0.0
            entry = self._victory_entry(self.pending_song, self.cues.get(self.pending_song) or {})
            if self.pending_victory_return and self._victory_return_ready():
                first = self.playback.exploration_start(self.pending_song)
                entry = {**entry, 'exploration_start': first}
                offset = first - max(0, self.music_end - self.victory_clock.elapsed())
                self.playback.ring_out_music()
                fade_out = attack = 0
            else:
                transition = self.pending_transition
                source = entry.get('music_source', MAC_MUSIC)
                if self.current_music_ambient and self.pending_death_song:
                    release = DEATH_RELEASE.get(self.pending_song, {}).get(source, AMBIENT_RELEASE[0])
                    transition = (release, 0)
                elif (self.current_music_ambient and not self.pending_song_ambient
                        and self.pending_song in VICTORY_RELEASE):
                    transition = (VICTORY_RELEASE[self.pending_song].get(source, 0), 0)
                elif transition is None:
                    release = final_music_release(self.current_music, self.pending_song, source)
                    if release:
                        transition = (release, 0)
                fade_out, attack = self._music_handoff(None if fade_in else transition)
            fade_in = fade_in or attack
            self.current_music = self.pending_song
            self.current_music_ambient = self.pending_song_ambient
            self.current_music_group = self.pending_music_group
            self._clear_pending_song()
            if offset:
                self.playback.play('music', self.current_music, offset=offset)
            elif fade_out:
                self.playback.play('music', self.current_music, fade_in=fade_in, fade_out=fade_out)
            elif fade_in:
                self.playback.play('music', self.current_music, fade_in=fade_in)
            else:
                self.playback.play("music", self.current_music)
            self.music_fade_in_pending = False
            self.scene_timing = {}
            self._track_song(self.current_music, entry, offset, horse_start=horse_start)
        self.stopped_effects.clear()
        self.played.finish()

    def _prepare_gate_events(self):
        # Keep the native cue list untouched. Attribute before coalescing so
        # one gate's stop cannot discard another gate's movement in this tick.
        sources = {}
        for event in self.gate_events:
            previous = sources.get(event.source)
            if previous is None or previous.cue not in GATE_SLAM_CUES:
                sources[event.source] = event
        self.gate_events = None
        for bus, opening in (('mechanism', True), ('closing', False)):
            cues = {event.cue for event in sources.values() if event.opening == opening}
            cue = next((item for item in GATE_PRIORITY if item in cues), None)
            setattr(self, f'pending_{bus}', cue)
            # The stone gate asks every frame, so a silent frame ends it. A
            # rising iron gate asks only every other frame (5:43d4); its loop
            # ends with 273/274 or, if those are lost, the sustain's expiry.
            if cue is None and getattr(self, f'current_{bus}') == 17:
                if self.playback.busy(bus):
                    self.played.pending.append((ghost_sound.RELEASE, 0, ghost_sound.BUSES.index(bus)))
                    release = getattr(self.playback, 'release_gate', None)
                    if release is not None:
                        release(bus)
                    else:
                        self.playback.stop(bus)
                setattr(self, f'current_{bus}', None)

    def ambient(self, room, row, column, fighting=False, alive=True, special=None,
                *, special_when_idle=False, combat_pending=False):
        if not self.music_enabled or not alive or self.pending_song is not None:
            return
        level = self.level_music or self.manifest["level_one"]
        bank = self.manifest["ambient"][level["bank"]]
        combat = bank['combat_group']
        # PlayAmbient 5:4fd0-4ff4 disables combat selection for bank 5.
        fighting = bool(fighting and combat >= 0)
        # A natural dismount starts the first room theme under the ride.
        overlap = self._overlap_horse() and not fighting and not self.paused
        transition = None
        # Gameplay updates can be 100 ms apart. Queue only ordinary
        # exploration in that last interval, with the remaining silence on
        # its own channel. Combat and scripted cues keep their priority.
        returning = not (fighting or combat_pending or special_when_idle) and self._victory_return_ready()
        if self._song_sounding() and not overlap and not returning:
            # 5:553c-56be arbitrates before SpecialMusic or the LEVL cell
            # lookup. An active scripted cue has no ordinary ambient group.
            current = self.current_music_group
            if (not self.current_music_ambient or current is None or combat < 0
                    or fighting == (current >= combat)
                    or (not fighting and combat_pending)):
                return
            # Only a change of combat state can interrupt a live ambient
            # group here. This includes the bridge's special fight theme.
            transition = ENTER_COMBAT if fighting else LEAVE_COMBAT
        if special is not None and (fighting or special_when_idle):
            # 5:50f4 marks a SpecialMusic result with the same group sentinel
            # as AddSong's UpdateAmbient (5:571c).
            self.add_song(special, ambient=True, transition=transition)
            return
        group = (combat if fighting else
                 level["groups"][room * 30 + row * 10 + column]
                 if 0 <= room < 32 and 0 <= row < 3 and 0 <= column < 10 else 0)
        if not 0 <= group < len(bank["starts"]):
            return
        first, count = bank["starts"][group], bank["counts"][group]
        # Rnd 17:6e06 is inclusive. PlayAmbient 5:50c2 skips a repeat by
        # advancing one song, wrapping at the last index rather than rerolling.
        cue = first + self.rng.randrange(count + 1)
        if cue == self.current_music:
            cue = first if cue == first + count else cue + 1
        self.add_song(cue, ambient=True, transition=transition)
        if self.pending_song == cue:
            self.pending_music_group = group
            self.pending_victory_return = returning

    def set_sound_enabled(self, enabled):
        self.sound_enabled = bool(enabled)
        if not self.sound_enabled:
            stop = getattr(self.playback, 'stop_ui', None)
            if stop is not None:
                stop()
        self.apply_volumes()

    def set_music_enabled(self, enabled):
        self.music_enabled = bool(enabled)
        if not self.music_enabled:
            if self.pending_song_ambient:
                self._clear_pending_song()
            if self.current_music_ambient:
                self.playback.stop("music")
                self.horse_start = None
                self.playing_song = None
                self.pending_music_switch = False
                self.current_music = None
                self.current_music_ambient = False

    def pause(self, paused):
        clock = getattr(self, 'music_clock', None)
        if clock is not None and paused != self.paused:
            # [start of the running span, seconds played before it]
            if paused:
                clock[1] += time.monotonic() - clock[0]
                clock[0] = None
            else:
                clock[0] = time.monotonic()
        self.paused = paused
        self.playback.pause(paused)
        if not paused:
            self._switch_effects()
            if self.pending_music_switch and not self.scene_managed:
                self._switch_game_song()

    def music_elapsed(self):
        """Seconds the current game song has played, or None."""
        clock = getattr(self, 'music_clock', None)
        if clock is None or not self.playback.busy("music"):
            return None
        if self.victory_clock is not None:
            return self.victory_clock.elapsed()
        return clock[1] + (time.monotonic() - clock[0] if clock[0] is not None else 0)

    def reset(self, keep_music=False):
        """Stop every sound; with `keep_music`, the playing song continues."""
        self.played = ghost_sound.Played()
        self.scene_managed = False
        self.room_song_scope = None
        self.room_song_requested = False
        for bus in self.effect_buses:
            self.playback.stop(bus)
        if not keep_music:
            self._stop_music()
            self.scene_timing = {}
            self.current_music = None
            self.music_fade_in_pending = False
            self.current_music_ambient = False
            self.current_music_group = None
        self.current_effect = None
        self.pending_effect = None
        self.current_mechanism = self.pending_mechanism = None
        self.current_closing = self.pending_closing = None
        self.gate_events = None
        self.pending_effects.clear()
        self.stopped_effects.clear()
        self._clear_pending_song()

    def close(self):
        self.reset()
        self.playback.close()
