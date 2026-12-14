"""Prepare the DOS release's Sound Blaster, MT-32 and PC speaker music beside the Macintosh audio.

    python -m tools.extract_dos_audio PATH [--audio assets/audio]
                                      [--mt32 [ROMS] | --speaker | --all [--roms ROMS] | --update]
                                      [--progress-json]

PATH is the DOS game: its folder (an installation, or a copy of the CD's
PRINCE2 folder), a ZIP of that folder, a CD image that holds it (the Prince
of Persia CD Collection's PRINCECD.ISO also holds the Macintosh game), the
CD's installer archive (PRINCE2/PRINCE1) or any file in the game's folder.
The Macintosh game must be imported first: each Macintosh song is matched
with the DOS arrangement of the same name. The Sound Blaster music goes to
assets/audio/dos-sb with its own manifest; the Macintosh files are not
changed. With --mt32 the Roland MT-32 music goes to assets/audio/dos-mt32
instead: it needs the MT-32's control and PCM ROMs, from the folder ROMS or,
without one, from POP2_MT32_ROMS, the folder last chosen on the Sound page or
the folders DOSBox looks in (mt32-roms). With --speaker the PC speaker's
songs and sound effects go to assets/audio/dos-speaker (pop2.pc_speaker).
With --all (the Sound page's "Choose DOS game..."), the DOS files are kept
(assets/audio/dos-files, see keep_dos_files) and every version is prepared,
the MT-32's when its ROMs are found. PATH may also be those kept files. With
--update (the game's start), the versions an older port prepared are
prepared again from PATH, the kept files. See docs/DOS_AUDIO.md.
"""

import argparse
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor, as_completed
from contextlib import ExitStack
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import wave

import numpy as np

from pop2 import dos_arrangements, dos_audio, mt32, opl, pc_speaker
from pop2.audio import GATE_LOOP_CUES, dos_music
from pop2.audio_formats import mohawk_resources
from pop2.mac_resources import get_data_fork
# The DOS files the music is made from, kept so that the Sound page can
# prepare the MT-32 music later with the player's ROMs (about 650 KB).
from pop2.dos_music_preparation import (CUTSCENE_SPEAKER_SOUNDS, DOS_FILES_FOLDER, RENDERINGS, SPEAKER_SOUNDS,
                                        outdated_versions, updatable_versions)
from pop2.paths import ASSET_DIR
from tools.workers import watch_parent

DOS_FOLDER = 'dos-sb'
MT32_FOLDER = 'dos-mt32'
SPEAKER_FOLDER = 'dos-speaker'
VERSIONS = (DOS_FOLDER, MT32_FOLDER, SPEAKER_FOLDER)
SCHEMA = 1
RENDERING, MT32_RENDERING = RENDERINGS[DOS_FOLDER], RENDERINGS[MT32_FOLDER]
SPEAKER_RENDERING = RENDERINGS[SPEAKER_FOLDER]
# What a silent song or effect of the PC speaker version plays: this
# silence, again and again for as long as it lasts (pop2.audio).
SILENCE_FILE = 'silence.wav'
SILENCE_SECONDS = 0.25
CREDITS_SONG = 10019      # MIDISnd 10019 (the credits; cue 267's resource)
FIRST_SONG = 9752         # MIDISnd resource of cue 0
# The shares of --all's progress. The CD importer aims to have both
# synthesizers finish together by assigning extra workers to the MT-32.
STAGE_WEIGHTS = {DOS_FOLDER: 1.0, MT32_FOLDER: 1.0, SPEAKER_FOLDER: 0.1}


def mac_songs_from_image(image, manifest):
    """{key: Macintosh MIDI} of the songs to match, from the disk image:
    ('cues', cue) for the prepared game songs and the credits, ('nis', id)
    for every cutscene song."""
    midi = mohawk_resources(get_data_fork(image, 'MIDISnd.dat'))['MIDI']
    songs = {}
    for key, entry in manifest['cues'].items():
        resource = FIRST_SONG + int(key) if key.isdigit() and int(key) < 1000 else None
        if entry.get('kind') == 'midi' and entry.get('file') and resource in midi:
            songs['cues', key] = midi[resource]
    if CREDITS_SONG in midi:
        songs['cues', str(CREDITS_SONG)] = midi[CREDITS_SONG]
    for resource_id, data in mohawk_resources(get_data_fork(image, 'NISMIDI.dat'))['MIDI'].items():
        songs['nis', str(resource_id)] = data
    return songs


def mac_songs_from_folder(directory, manifest):
    """The same from an installed game: every prepared song's MIDI file
    lies beside its WAV (cue-40.mid, scene-0-25010.mid)."""
    songs = {}
    for section in ('cues', 'scene_cues'):
        for key, entry in manifest.get(section, {}).items():
            if entry.get('kind') != 'midi' or not entry.get('file'):
                continue
            source = Path(directory) / Path(entry['file']).with_suffix('.mid')
            if not source.is_file():
                continue
            if entry.get('source_archive') == 'NISMIDI.dat':
                songs['nis', str(entry['resource_id'])] = source.read_bytes()
            else:
                songs['cues', key] = source.read_bytes()
    return songs


def marker_ticks(song):
    """{cue point text: tick} of a MIDI file (the first of each text)."""
    ticks = {}
    for track in dos_audio.midi_tracks(song)[2]:
        tick, status, position = 0, 0, 0
        while position < len(track):
            delta, position = dos_audio.read_number(track, position)
            tick += delta
            byte = track[position]
            if byte == 0xff:
                kind = track[position + 1]
                length, position = dos_audio.read_number(track, position + 2)
                if kind == 0x07:
                    text = track[position:position + length].decode('latin-1').strip()
                    ticks[text] = min(tick, ticks.get(text, tick))
                elif kind == 0x2f:
                    break
                position += length
            elif byte >= 0xf0:
                length, position = dos_audio.read_number(track, position + 1)
                position += length
            else:
                if byte & 0x80:
                    status, position = byte, position + 1
                position += 1 if status & 0xf0 in (0xc0, 0xd0) else 2
    return ticks


def keep_dos_files(game, directory):
    """Copy the files the music is made from out of `game` (a DosGame) to
    `directory`/dos-files, laid out as a game folder that open_dos_game reads:
    the song archives and the PC speaker's sounds, and the FM driver and
    bank and the MPU-401 driver and setup song that the game has. Any copy
    kept before is replaced. Returns the folder, or None when the game has
    no song archive, or neither driver's files nor the speaker's sounds."""
    drivers = {}
    for files, (driver_name, presets_name) in ((dos_audio.fm_files, (dos_audio.FM_DRIVERS[0], dos_audio.FM_PRESETS)),
                                              (dos_audio.mt32_files, (dos_audio.MIDI_DRIVERS[0],
                                                                      dos_audio.MT32_PRESETS))):
        try:
            driver, presets = files(game)
        except ValueError:
            continue
        drivers[f'SNDDRVRS/{driver_name}'], drivers[f'SNDDRVRS/{presets_name}'] = driver, presets
    songs = {name: game.read(name) for name in ('MIDISND.DAT', 'NISMIDI.DAT', SPEAKER_SOUNDS,
                                                CUTSCENE_SPEAKER_SOUNDS)}
    if songs['MIDISND.DAT'] is None or not drivers and songs[SPEAKER_SOUNDS] is None:
        return None
    folder = Path(directory) / DOS_FILES_FOLDER
    staging = folder.with_name(f'.{DOS_FILES_FOLDER}-new')
    shutil.rmtree(staging, ignore_errors=True)
    try:
        for name, data in {**{name: data for name, data in songs.items() if data is not None}, **drivers}.items():
            path = staging / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        if folder.exists():
            shutil.rmtree(folder)
        staging.replace(folder)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return folder


def song_banks(game):
    """{archive: {resource: song}} of the DOS game's MIDISND.DAT and, when
    it has it, NISMIDI.DAT."""
    banks = {}
    for archive in ('MIDISND.DAT', 'NISMIDI.DAT'):
        data = game.read(archive)
        if data is None:
            if archive == 'MIDISND.DAT':
                raise dos_audio.DosFilesMissing('The DOS files lack MIDISND.DAT')
            continue
        banks[archive] = dos_audio.songs(dos_audio.dat_resources(data))
    return banks


def match_songs(banks, mac):
    """Each Macintosh song of `mac` ({key: MIDI}) with the DOS song of its
    name (a cutscene's first under its own number) and its cue points by
    tick: ({key: ((archive, resource), name, {text: tick}, division)},
    [keys without one])."""
    names = {}
    for archive, bank in banks.items():
        for resource_id, song in sorted(bank.items()):
            names.setdefault(dos_audio.track_name(song), (archive, resource_id))
    plan, unmatched = {}, []
    for key, data in sorted(mac.items()):
        try:
            name = dos_audio.track_name(data)
            markers = marker_ticks(data)
            division = dos_audio.midi_tracks(data)[1]
        except (ValueError, IndexError):
            unmatched.append(key)
            continue
        found = None
        if key[0] == 'nis' and int(key[1]) in banks.get('NISMIDI.DAT', {}):
            candidate = ('NISMIDI.DAT', int(key[1]))
            if dos_audio.track_name(banks['NISMIDI.DAT'][candidate[1]]) == name:
                found = candidate
        found = found or names.get(name)
        if found is None or not name:
            unmatched.append(key)
            continue
        plan[key] = (found, name, markers, division)
    return plan, unmatched


def speaker_sounds(game):
    """{archive: {resource: sound}} of the PC speaker's sounds: IBMSND.DAT
    (the game's), and NISIBM.DAT (the cutscenes') when the game has it;
    DosFilesMissing without the first."""
    banks = {}
    for archive in (SPEAKER_SOUNDS, CUTSCENE_SPEAKER_SOUNDS):
        data = game.read(archive)
        if data is None:
            if archive == SPEAKER_SOUNDS:
                raise dos_audio.DosFilesMissing(f'the DOS files lack {SPEAKER_SOUNDS} (the PC speaker sounds)')
            continue
        banks[archive] = {resource_id: body for (tag, resource_id), body in dos_audio.dat_resources(data).items()
                          if tag == 'snd'}
    return banks


def prepare_all(source, directory=ASSET_DIR / 'audio', *, rom_folders=None, progress=lambda _text: None,
                stages=lambda _weights: None, steps=lambda _stage, _done, _total: None,
                versions=VERSIONS, keep=True, parallel=False, scene_manifest=None, update=False, **options):
    """What the Sound page's "Choose DOS game..." asks of `source` (a DosGame
    or a path open_dos_game reads): its DOS files kept, the Sound Blaster
    music, the MT-32 music when ROMs are found in `rom_folders` (by default
    pop2.mt32.rom_folders()) and the PC speaker's. `stages({version: weight})` names the
    versions it will prepare; `steps(version, done, total)` follows each.
    At startup `update` prepares only the requested `versions` from the
    kept files, reusing compatible speaker songs. The hybrid CD import sets `parallel` to
    share a CPU budget across versions and supplies `scene_manifest()` for
    the speaker's effects. Other options go to extract_dos_audio.
    Returns ({version: manifest}, {version: why it was not prepared});
    ValueError when none was."""
    game = source if isinstance(source, dos_audio.DosGame) else dos_audio.open_dos_game(source)
    if keep:
        keep_dos_files(game, directory)
    skipped, plan = {}, {}
    for version, files, library in ((DOS_FOLDER, dos_audio.fm_files, opl), (MT32_FOLDER, dos_audio.mt32_files, mt32),
                                    (SPEAKER_FOLDER, speaker_sounds, None)):
        if version not in versions:
            continue
        try:
            files(game)
        except ValueError as error:
            skipped[version] = str(error)
            continue
        if library is not None and not library.available():
            skipped[version] = 'the emulator is missing'
            continue
        plan[version] = None
    if MT32_FOLDER in plan:
        roms = mt32.find_roms(*(mt32.rom_folders() if rom_folders is None else rom_folders))
        if roms is None:
            skipped[MT32_FOLDER] = 'no MT-32 ROMs were found'
            del plan[MT32_FOLDER]
        else:
            plan[MT32_FOLDER] = roms
            progress(f'MT-32 ROMs: {roms.model} with {roms.pcm[0].name}')
    stages({version: STAGE_WEIGHTS[version] for version in plan})
    budget = min(10, options.get('workers') or os.cpu_count() or 1)
    parallel = parallel and budget > 1

    def prepare(version):
        follow = lambda done, total: steps(version, done, total)
        if version == SPEAKER_FOLDER:
            return extract_speaker_audio(game, directory, progress=progress, steps=follow,
                                         scene_manifest=scene_manifest, update=update, **options)
        settings = options.copy()
        if parallel:
            count = min(8, budget)
            if DOS_FOLDER in plan and MT32_FOLDER in plan:
                # With the game's nine-channel FM path the MT-32 takes
                # about 1.5 times as much CPU per soundtrack.
                fm = round(2 * budget / 5)
                count = fm if version == DOS_FOLDER else budget - fm
            settings.update(processes=True, workers=count)
        return extract_dos_audio(game, directory, progress=progress, roms=plan[version], steps=follow, **settings)

    prepared = {}
    with ExitStack() as stack:
        jobs = {}
        if parallel and len(plan) > 1:
            pool = stack.enter_context(ThreadPoolExecutor(len(plan)))
            jobs = {version: pool.submit(prepare, version) for version in plan}
        for version in plan:
            try:
                prepared[version] = jobs[version].result() if jobs else prepare(version)
            except (OSError, ValueError, RuntimeError) as error:
                skipped[version] = str(error)
    if not prepared:
        raise ValueError('; '.join(f'{version}: {why}' for version, why in skipped.items()) or 'nothing to prepare')
    return prepared, skipped


def write_wav(path, pcm, rate=dos_audio.SAMPLE_RATE):
    """16-bit PCM of `pcm`, frames by channels."""
    temporary = Path(path).with_suffix('.tmp')
    with wave.open(str(temporary), 'wb') as writer:
        writer.setparams((pcm.shape[1], 2, rate, 0, 'NONE', ''))
        writer.writeframes(np.asarray(pcm, dtype='<i2').ravel())
    temporary.replace(path)


def _render_song(data, path, instruments):
    """Write one song in its worker. Only timing and display data travel back."""
    driver, presets, roms = instruments
    if roms is None:
        song, display = dos_audio.render_song(data, driver, presets), None
    else:
        song, display = dos_audio.render_mt32_song(data, driver, presets, roms)
    write_wav(path, song.pcm)
    return replace(song, pcm=None, performance=replace(song.performance, calls=[])), display


def extract_dos_audio(source, directory=ASSET_DIR / 'audio', *, image=None, manifest=None,
                      progress=lambda _text: None, workers=None, roms=None, processes=False,
                      steps=lambda _done, _total: None):
    """Render the DOS music for the songs of the Macintosh audio in
    `directory` (its `manifest`; the songs from `image` when given, else from
    its MIDI files): the Sound Blaster version into `directory`/dos-sb, or
    with `roms` (a pop2.mt32.RomSet) the MT-32 version into
    `directory`/dos-mt32. `steps(done, total)` follows the rendering, each
    song counted by what is rendered of it (in the sequencer's interrupts):
    the longest start first, so a count of songs would crawl, then race.
    Returns its manifest."""
    directory = Path(directory)
    if manifest is None:
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='ascii'))
    folder = DOS_FOLDER if roms is None else MT32_FOLDER
    # Say at once when the emulator is missing.
    opl.load() if roms is None else mt32.load()
    game = source if isinstance(source, dos_audio.DosGame) else dos_audio.open_dos_game(source)
    driver, presets = dos_audio.fm_files(game) if roms is None else dos_audio.mt32_files(game)
    banks = song_banks(game)
    mac = (mac_songs_from_image(image, manifest) if image is not None
           else mac_songs_from_folder(directory, manifest))
    # The port's own arrangements (pop2.dos_arrangements) in place of the
    # DOS songs they replace, where the Macintosh song they take is here.
    arranged = set()
    for resource_id, (cue, _arrangement) in dos_arrangements.ARRANGEMENTS.items():
        dos_song, mac_song = banks['MIDISND.DAT'].get(resource_id), mac.get(('cues', str(cue)))
        if dos_song is None or mac_song is None:
            continue
        try:
            banks['MIDISND.DAT'][resource_id] = dos_arrangements.arranged(resource_id, dos_song, mac_song)
        except (ValueError, IndexError, EOFError, OSError) as error:
            progress(f'Kept the DOS song MIDISND.DAT {resource_id}: {error}')
        else:
            arranged.add(('MIDISND.DAT', resource_id))
    plan, unmatched = match_songs(banks, mac)
    renders = sorted({found for found, *_rest in plan.values()})
    names = {found: f"{'nis' if found[0] == 'NISMIDI.DAT' else 'song'}-{found[1]}.wav" for found in renders}
    staging = directory / f'.{folder}-new'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    files, results, failed, displays = {}, {}, {}, []

    device = dos_audio.FM_DEVICE if roms is None else dos_audio.MT32_DEVICE

    def length(found):
        try:
            return dos_audio.perform(banks[found[0]][found[1]], device).end
        except (ValueError, RuntimeError):
            return 0                  # its render says what is wrong

    # What is rendered of a song beside the song itself: its tail, and for
    # the MT-32 the game's start before it.
    lead, tail = 0, dos_audio.TAIL_SECONDS
    if roms is not None:
        tail = dos_audio.MT32_TAIL_SECONDS
        try:
            lead = dos_audio.mt32_song_start(driver, dos_audio.setup_song(presets))
        except (ValueError, RuntimeError):
            pass                      # each song's render says what is wrong
    work = {found: lead + length(found) + round(tail * dos_audio.TIMER_RATE) for found in renders}
    total = sum(work.values())
    try:
        steps(0, total)
        done = 0
        instruments = driver, presets, roms
        count = workers or min(8, os.cpu_count() or 1)
        # Driver callbacks serialize in one interpreter. Independent processes
        # each have a driver lock, and write directly into the staging area.
        with (ProcessPoolExecutor(count, initializer=watch_parent) if processes
              else ThreadPoolExecutor(count)) as pool:
            # The longest songs first: started last, one of them kept the
            # other threads waiting for it at the end.
            futures = {pool.submit(_render_song, banks[found[0]][found[1]], staging / names[found],
                                   instruments): found
                       for found in sorted(renders, key=work.get, reverse=True)}
            try:
                for index, future in enumerate(as_completed(futures), 1):
                    found = archive, resource_id = futures[future]
                    try:
                        results[found], display = future.result()
                        if display is not None:
                            displays.append(display)
                    except (ValueError, RuntimeError, mt32.Mt32Unavailable) as error:
                        failed[found] = f'{archive} {resource_id}: {error}'
                    else:
                        files[found] = names[found]
                        version = 'DOS' if roms is None else 'MT-32'
                        progress(f'Preparing the {version} music: '
                                 f'{dos_audio.track_name(banks[archive][resource_id])} ({index}/{len(renders)})')
                    done += work[found]
                    steps(done, total)
            except BaseException:
                for future in futures:
                    future.cancel()       # the songs not started yet
                raise
        dos = {'schema': SCHEMA, 'rendering': RENDERING, 'device': 'Sound Blaster (OPL2)',
               'source': {'origin': game.origin,
                          'midisnd_sha256': hashlib.sha256(game.read('MIDISND.DAT')).hexdigest()},
               'cues': {}, 'nis': {}}
        if roms is not None:
            dos.update(rendering=MT32_RENDERING, device='Roland MT-32', module=roms.model)
            if displays:
                # What the setup showed on the module's display.
                dos['display'] = max(sorted(set(displays)), key=displays.count)
        for (section, key), (found, name, mac_markers, division) in sorted(plan.items()):
            song = results.get(found)
            if song is None:
                continue
            dos_division = dos_audio.midi_tracks(banks[found[0]][found[1]])[1]
            markers = dict(song.markers)
            derived = []
            for text, tick in mac_markers.items():
                if text not in markers:
                    # A cue point the DOS arrangement lacks: the same beat in it.
                    markers[text] = song.performance.seconds_at(tick * dos_division // division)
                    derived.append(text)
            entry = {'file': files[found], 'duration': song.duration, 'markers': markers,
                     'name': name, 'dos_resource': f'{found[0]} {found[1]}'}
            if found in arranged:
                entry['port_arrangement'] = True
            if derived:
                entry['derived_markers'] = sorted(derived)
            dos[section][key] = entry
        dos['unmatched'] = [f'{section} {key}' for section, key in unmatched]
        if failed:
            dos['failed'] = [failed[found] for found in sorted(failed)]
        (staging / 'manifest.json').write_text(json.dumps(dos, indent=2) + '\n', encoding='ascii')
        target = directory / folder
        if target.exists():
            shutil.rmtree(target)
        staging.replace(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return dos


def mac_song_timing(data):
    """(seconds, {cue point text: seconds}) of a Macintosh song, as the
    game times it from its MIDI file (pop2.intro.game_song)."""
    import io

    import mido

    midi = mido.MidiFile(file=io.BytesIO(data))
    elapsed, markers = 0.0, {}
    for event in midi:
        elapsed += event.time
        if event.type == 'cue_marker':
            markers.setdefault(event.text.strip(), elapsed)
    return elapsed, markers


def dos_song_timing(song, mac_markers, division):
    """(seconds, {cue point text: seconds}, [derived texts]) of a DOS song as
    its sequencer plays it, with the cue points of the Macintosh song it
    lacks put on the same beats (as for the Sound Blaster version)."""
    performance = dos_audio.perform(song, dos_audio.FM_DEVICE)
    markers = {}
    for interrupt, text in performance.markers:
        markers.setdefault(text, interrupt / dos_audio.TIMER_RATE)
    derived = []
    dos_division = dos_audio.midi_tracks(song)[1]
    for text, tick in mac_markers.items():
        if text not in markers:
            markers[text] = performance.seconds_at(tick * dos_division // division)
            derived.append(text)
    return performance.end / dos_audio.TIMER_RATE, markers, derived


def _speaker_scene_effects(manifest, dos, effect):
    """Map both forms of digitized scene audio, including timed silence.
    Look in NISIBM.DAT before falling back to IBMSND.DAT."""
    for section, target in (('cues', 'effects'), ('scene_cues', 'scene_effects')):
        for key, entry in manifest.get(section, {}).items():
            if entry.get('kind') != 'pcm' or not entry.get('file') or not entry.get('source_archive'):
                continue
            resource_id = entry.get('resource_id')
            if not isinstance(resource_id, int):
                dos_id = None
            elif entry['source_archive'].lower() == 'digisnd.dat':
                dos_id = pc_speaker.SPEAKER_EFFECTS.get(resource_id - pc_speaker.MAC_EFFECT_BASE)
            else:
                dos_id = pc_speaker.CUTSCENE_EFFECTS.get(resource_id)
            dos[target][key] = effect(dos_id, (CUTSCENE_SPEAKER_SOUNDS, SPEAKER_SOUNDS),
                                      float(entry.get('duration', 0.0)))


def extract_speaker_audio(source, directory=ASSET_DIR / 'audio', *, image=None, manifest=None,
                          scene_manifest=None, update=False,
                          progress=lambda _text: None, steps=lambda _done, _total: None, **_options):
    """The PC speaker version into `directory`/dos-speaker: each song and
    sound effect of the Macintosh audio in `directory` (its `manifest`; the
    songs from `image` when given, else from its MIDI files) as the speaker
    plays the sound of the same number: IBMSND.DAT's in the game, NISIBM.DAT's
    in the cutscenes (pop2.pc_speaker). Where that sound is silent the entry
    is silent: a song for as long as it lasts in the DOS sequencer (or on
    the Macintosh, without a DOS song), so that scenes keep their pace; an
    effect for no time at all, as the speaker's empty sound. Where there is
    no such sound the entry is also `absent`: the speaker plays nothing, and
    the sound before plays on. Silent scene entries keep the original
    duration. Returns its manifest."""
    directory = Path(directory)
    if manifest is None:
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='ascii'))
    game = source if isinstance(source, dos_audio.DosGame) else dos_audio.open_dos_game(source)
    sounds = speaker_sounds(game)
    hashes = {f"{archive.split('.')[0].lower()}_sha256": hashlib.sha256(game.read(archive)).hexdigest()
              for archive in sounds}
    target = directory / SPEAKER_FOLDER
    staging = directory / f'.{SPEAKER_FOLDER}-new'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    rendered = {}
    names = {(SPEAKER_SOUNDS, 'song'): 'song', (SPEAKER_SOUNDS, 'effect'): 'effect',
             (CUTSCENE_SPEAKER_SOUNDS, 'song'): 'nis', (CUTSCENE_SPEAKER_SOUNDS, 'effect'): 'nis-effect'}

    def played(resource_id, kind, archives, repeated=False):
        """(archive, resource, file, render without samples) of the first of
        `archives` holding the sound (`repeated`, played again and again);
        file None when it is silent; None when none holds it."""
        for archive in archives:
            body = sounds.get(archive, {}).get(resource_id)
            if body is None:
                continue
            try:
                if not pc_speaker.read(body).sounding:
                    return archive, resource_id, None, None
            except ValueError:
                return archive, resource_id, None, None
            key = archive, kind, resource_id, repeated
            if key not in rendered:
                level = pc_speaker.SONG_LEVEL if kind == 'song' else pc_speaker.EFFECT_LEVEL
                sound = pc_speaker.render(body, level=level, repeated=repeated)
                name = f'{names[archive, kind]}-{resource_id}{"-loop" if repeated else ""}.wav'
                write_wav(staging / name, sound.pcm)
                rendered[key] = (name, replace(sound, pcm=None))
            return (archive, resource_id, *rendered[key])
        return None

    def silent(duration, markers=None, absent=False):
        return {'file': SILENCE_FILE, 'silent': True, 'duration': duration,
                **({'markers': markers} if markers is not None else {}), **({'absent': True} if absent else {})}

    def song(found, duration, markers):
        """The entry of a speaker song (`found`, from played) in place of a
        song of `duration` seconds and `markers`."""
        archive, resource_id, file, speaker = found
        own = dict(speaker.cues)
        # A cue point the speaker's song lacks: where it falls in the other
        # song, between the cue points both have (and their starts and ends)
        # in proportion.
        derived = [text for text in markers if text not in own]
        if derived:
            anchors = [(0.0, 0.0)]
            for other, mine in sorted((markers[text], own[text]) for text in markers if text in own):
                if other >= anchors[-1][0] and mine >= anchors[-1][1]:
                    anchors.append((other, mine))
            if duration > anchors[-1][0] and speaker.duration >= anchors[-1][1]:
                anchors.append((duration, speaker.duration))
            others, mine = zip(*anchors)
            for text in derived:
                own[text] = min(speaker.duration, float(np.interp(markers[text], others, mine)))
        entry = {'file': file, 'duration': speaker.duration, 'markers': own,
                 'dos_resource': f'{archive} {resource_id}'}
        return entry, derived

    def song_sound(section, key, found):
        """What the speaker plays for a Macintosh song: a cutscene's song is
        NISIBM.DAT's of its number, whatever the DOS cutscene's song is
        named; another, the speaker version of the DOS song matched."""
        if section == 'nis':
            return played(int(key), 'song', (CUTSCENE_SPEAKER_SOUNDS,))
        if found is None:
            return None
        return played(found[1], 'song', (SPEAKER_SOUNDS if found[0] == 'MIDISND.DAT' else CUTSCENE_SPEAKER_SOUNDS,))

    def effect(resource_id, archives, duration, repeated=False):
        """The entry of the speaker's sound `resource_id`, from the first
        of `archives` holding it, in place of an effect of `duration`
        seconds (a silent one lasts that long, an absent one too);
        `repeated`, one the port plays again and again (the gates'
        movement), when the DOS sound loops too."""
        sound = played(resource_id, 'effect', archives, repeated) if resource_id is not None else None
        if sound is None:
            return silent(duration, absent=True)
        archive, _resource, file, speaker = sound
        if file is None:
            return silent(duration)
        return {'file': file, 'duration': speaker.duration, 'dos_resource': f'{archive} {resource_id}',
                **({'speaker_loop': True} if repeated and speaker.loops else {})}

    try:
        # Revision 4 already has the right waveforms. A CD can include
        # songs with no installed MIDI (25016), so a full rebuild from the
        # folder would lose them. Publish the new manifest last so an
        # interrupted repair can simply retry on the next launch.
        old = dos_music(directory, SPEAKER_FOLDER) if update and SPEAKER_RENDERING == 5 else None
        if (old and old.get('rendering') == 4 and isinstance(old.get('source'), dict)
                and all(old['source'].get(k) == v for k, v in hashes.items())
                and isinstance(old.get('effects'), dict) and isinstance(old.get('scene_effects'), dict)
                and (target / SILENCE_FILE).is_file()):
            steps(0, 1)
            _speaker_scene_effects(manifest, old, effect)
            old['rendering'] = SPEAKER_RENDERING
            for path in staging.glob('*.wav'):
                installed = target / path.name
                if not installed.is_file() or installed.read_bytes() != path.read_bytes():
                    path.replace(installed)
            draft = staging / 'manifest.json'
            draft.write_text(json.dumps(old, indent=2) + '\n', encoding='ascii')
            draft.replace(target / draft.name)
            steps(1, 1)
            return old

        banks = song_banks(game)
        mac = (mac_songs_from_image(image, manifest) if image is not None
               else mac_songs_from_folder(directory, manifest))
        plan, unmatched = match_songs(banks, mac)
        write_wav(staging / SILENCE_FILE, np.zeros((round(SILENCE_SECONDS * dos_audio.SAMPLE_RATE), 1), np.int16))
        effects = [(key, entry) for key, entry in manifest['cues'].items()
                   if entry.get('kind') == 'pcm' and entry.get('file') and not entry.get('source_archive')]
        total, done = len(plan) + len(effects), 0
        steps(0, total)
        dos = {'schema': SCHEMA, 'rendering': SPEAKER_RENDERING, 'device': 'PC speaker',
               'source': {'origin': game.origin, **hashes},
               'cues': {}, 'nis': {}, 'effects': {}, 'scene_effects': {}}
        for (section, key), (found, name, mac_markers, division) in sorted(plan.items()):
            duration, markers, derived = dos_song_timing(banks[found[0]][found[1]], mac_markers, division)
            sound = song_sound(section, key, found)
            if sound is None or sound[2] is None:
                entry = {**silent(duration, markers), 'name': name, 'dos_resource': f'{found[0]} {found[1]}'}
            else:
                entry, derived = song(sound, duration, markers)
                entry['name'] = name
            if derived:
                entry['derived_markers'] = sorted(derived)
            dos[section][key] = entry
            done += 1
            steps(done, total)
        for section, key in unmatched:
            try:
                duration, markers = mac_song_timing(mac[section, key])
            except (ValueError, OSError, EOFError, KeyError, IndexError):
                continue
            # Its own cutscene's speaker song, timed against the Macintosh one.
            sound = song_sound(section, key, None)
            if sound is None or sound[2] is None:
                dos[section][key] = silent(duration, markers)
            else:
                entry, derived = song(sound, duration, markers)
                dos[section][key] = {**entry, **({'derived_markers': sorted(derived)} if derived else {})}

        for key, entry in effects:
            dos['effects'][key] = effect(pc_speaker.SPEAKER_EFFECTS.get(int(key)) if key.isdigit() else None,
                                         (SPEAKER_SOUNDS,), 0.0, key.isdigit() and int(key) in GATE_LOOP_CUES)
            done += 1
            steps(done, total)
        _speaker_scene_effects(scene_manifest() if scene_manifest is not None else manifest, dos, effect)
        progress(f'Prepared the PC speaker version: {len(rendered)} sounds')
        dos['unmatched'] = [f'{section} {key}' for section, key in unmatched]
        (staging / 'manifest.json').write_text(json.dumps(dos, indent=2) + '\n', encoding='ascii')
        if target.exists():
            shutil.rmtree(target)
        staging.replace(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return dos


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path,
                        help='the DOS game: its folder, a ZIP of it, a CD image, its installer archive '
                             'or a file in its folder')
    parser.add_argument('--audio', type=Path, default=ASSET_DIR / 'audio',
                        help='the imported audio folder (default: assets/audio)')
    parser.add_argument('--mt32', nargs='?', const='', metavar='ROMS',
                        help='prepare the Roland MT-32 music instead, with the ROMs in this folder '
                             '(default: POP2_MT32_ROMS, the folder chosen on the Sound page, '
                             'mt32-roms beside the game assets, then DOSBox\'s mt32-roms folders)')
    parser.add_argument('--speaker', action='store_true',
                        help='prepare the PC speaker version instead (its songs and sound effects)')
    parser.add_argument('--all', action='store_true',
                        help='keep the DOS files and prepare every version (the Sound page\'s "Choose DOS game...")')
    parser.add_argument('--roms', metavar='ROMS',
                        help='with --all, the folder of the MT-32 ROMs (default: as for --mt32)')
    parser.add_argument('--update', action='store_true',
                        help='prepare again from the kept DOS files the versions an older port prepared '
                             '(the game\'s start)')
    parser.add_argument('--progress-json', action='store_true',
                        help='report progress as JSON lines (for the game\'s Sound page)')
    args = parser.parse_args(argv)

    def report(**event):
        print(json.dumps(event), flush=True)

    def fail(message):
        if args.progress_json:
            report(event='error', message=message)
        parser.exit(1, message + '\n')

    progress = (lambda text: report(event='progress', message=text)) if args.progress_json else print
    steps = ((lambda done, total: report(event='step', done=done, total=total)) if args.progress_json
             else lambda _done, _total: None)
    if not (args.audio / 'manifest.json').is_file():
        fail('Import the Macintosh game first (its audio manifest is missing).')
    if args.all or args.update:
        if args.mt32 is not None or args.speaker:
            fail('--all and --update prepare the MT-32 and PC speaker versions too: name the ROMs with --roms.')
        versions = VERSIONS
        if args.update:
            # The PC speaker's from files kept with its cutscenes' sounds
            # only: otherwise the DOS game is asked for (the Sound page).
            versions = tuple(version for version in outdated_versions(args.audio)
                             if version != SPEAKER_FOLDER or version in updatable_versions(args.audio))
        if not versions:
            if args.progress_json:
                report(event='done', prepared=[], skipped={})
            else:
                print('The DOS music is up to date.')
            return 0
        try:
            prepared, skipped = prepare_all(
                args.source, args.audio, rom_folders=[Path(args.roms)] if args.roms else None, progress=progress,
                stages=lambda weights: args.progress_json and report(event='stages', stages=weights),
                steps=lambda version, done, total: args.progress_json and report(
                    event='step', stage=version, done=done, total=total),
                versions=versions, keep=not args.update, update=args.update)
        except dos_audio.DosFilesMissing as error:
            fail(str(error))
        except (OSError, ValueError) as error:
            fail(f'The DOS music was not prepared: {error}')
        if args.progress_json:
            report(event='done', prepared=list(prepared), skipped=skipped)
        else:
            for version, dos in prepared.items():
                print(f"Prepared {len(dos['cues'])} songs and {len(dos['nis'])} cutscene songs in "
                      f'{args.audio / version}')
            for version, why in skipped.items():
                print(f'Not prepared: {version} ({why})', file=sys.stderr)
        return 0
    if args.speaker:
        try:
            dos = extract_speaker_audio(args.source, args.audio, progress=progress, steps=steps)
        except (OSError, ValueError) as error:
            fail(f'The PC speaker version was not prepared: {error}')
        if args.progress_json:
            report(event='done', prepared=[SPEAKER_FOLDER], songs=len(dos['cues']), cutscene_songs=len(dos['nis']),
                   failed=0)
        else:
            print(f"Prepared {len(dos['cues'])} songs and {len(dos['effects'])} effects in "
                  f'{args.audio / SPEAKER_FOLDER}')
        return 0
    roms = None
    try:
        if args.mt32 is not None:
            folders = [Path(args.mt32)] if args.mt32 else mt32.rom_folders()
            roms = mt32.find_roms(*folders)
            if roms is None:
                fail('No MT-32 control and PCM ROMs were found in '
                     f"{', '.join(str(folder) for folder in folders)}.")
            progress(f'MT-32 ROMs: {roms.model} with {roms.pcm[0].name}')
        dos = extract_dos_audio(args.source, args.audio, progress=progress, roms=roms, steps=steps)
    except (OSError, ValueError, opl.OplUnavailable, mt32.Mt32Unavailable) as error:
        fail(f'The DOS music was not prepared: {error}')
    if args.progress_json:
        report(event='done', prepared=[DOS_FOLDER if roms is None else MT32_FOLDER], songs=len(dos['cues']),
               cutscene_songs=len(dos['nis']), failed=len(dos.get('failed', ())))
        return 0
    print(f"Prepared {len(dos['cues'])} songs and {len(dos['nis'])} cutscene songs "
          f"in {args.audio / (DOS_FOLDER if roms is None else MT32_FOLDER)}")
    for item in dos.get('failed', ()):
        print(f'Not prepared: {item}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
