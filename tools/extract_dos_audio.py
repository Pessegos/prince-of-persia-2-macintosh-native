"""Prepare the DOS release's Sound Blaster and MT-32 music beside the Macintosh audio.

    python -m tools.extract_dos_audio PATH [--audio assets/audio] [--mt32 [ROMS]]

PATH is the DOS game: its folder (an installation, or a copy of the CD's
PRINCE2 folder), a CD image that holds it (the Prince of Persia CD
Collection's PRINCECD.ISO also holds the Macintosh game) or the CD's
installer archive (PRINCE2/PRINCE1). The Macintosh game must be imported
first: each Macintosh song is matched with the DOS arrangement of the same
name. The Sound Blaster music goes to assets/audio/dos-sb with its own
manifest; the Macintosh files are not changed. With --mt32 the Roland MT-32
music goes to assets/audio/dos-mt32 instead: it needs the MT-32's control and
PCM ROMs, from the folder ROMS or, without one, from POP2_MT32_ROMS or the
folders DOSBox looks in (mt32-roms). See docs/DOS_AUDIO.md.
"""

import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import wave

from pop2 import dos_audio, mt32, opl
from pop2.audio_formats import mohawk_resources
from pop2.mac_resources import get_data_fork
from pop2.paths import ASSET_DIR

DOS_FOLDER = 'dos-sb'
MT32_FOLDER = 'dos-mt32'
SCHEMA = 1
# Raised when renders change; the manifest records it. 2: no DC offset.
RENDERING = 2
MT32_RENDERING = 1
CREDITS_SONG = 10019      # MIDISnd 10019 (the credits; cue 267's resource)
FIRST_SONG = 9752         # MIDISnd resource of cue 0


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


def write_wav(path, pcm, rate=dos_audio.SAMPLE_RATE):
    temporary = Path(path).with_suffix('.tmp')
    with wave.open(str(temporary), 'wb') as writer:
        writer.setparams((2, 2, rate, 0, 'NONE', ''))
        writer.writeframes(pcm.astype('<i2').tobytes())
    temporary.replace(path)


def extract_dos_audio(source, directory=ASSET_DIR / 'audio', *, image=None, manifest=None,
                      progress=lambda _text: None, workers=None, roms=None):
    """Render the DOS music for the songs of the Macintosh audio in
    `directory` (its `manifest`; the songs from `image` when given, else from
    its MIDI files): the Sound Blaster version into `directory`/dos-sb, or
    with `roms` (a pop2.mt32.RomSet) the MT-32 version into
    `directory`/dos-mt32. Returns its manifest."""
    directory = Path(directory)
    if manifest is None:
        manifest = json.loads((directory / 'manifest.json').read_text(encoding='ascii'))
    folder = DOS_FOLDER if roms is None else MT32_FOLDER
    # Say at once when the emulator is missing.
    opl.load() if roms is None else mt32.load()
    game = source if isinstance(source, dos_audio.DosGame) else dos_audio.open_dos_game(source)
    driver, presets = dos_audio.fm_files(game) if roms is None else dos_audio.mt32_files(game)
    banks = {}
    for archive in ('MIDISND.DAT', 'NISMIDI.DAT'):
        data = game.read(archive)
        if data is None:
            if archive == 'MIDISND.DAT':
                raise dos_audio.DosFilesMissing('The DOS files lack MIDISND.DAT')
            continue
        banks[archive] = dos_audio.songs(dos_audio.dat_resources(data))
    names = {}
    for archive, bank in banks.items():
        for resource_id, song in sorted(bank.items()):
            names.setdefault(dos_audio.track_name(song), (archive, resource_id))
    mac = (mac_songs_from_image(image, manifest) if image is not None
           else mac_songs_from_folder(directory, manifest))
    # Each Macintosh song: the DOS song of its name (a cutscene's first under
    # its own number), and its cue points by tick.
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
    renders = sorted({found for found, *_rest in plan.values()})
    staging = directory / f'.{folder}-new'
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    files, results, failed, displays = {}, {}, [], []

    def render(found):
        archive, resource_id = found
        if roms is None:
            return dos_audio.render_song(banks[archive][resource_id], driver, presets)
        song, display = dos_audio.render_mt32_song(banks[archive][resource_id], driver, presets, roms)
        displays.append(display)
        return song

    try:
        with ThreadPoolExecutor(workers or min(8, os.cpu_count() or 1)) as pool:
            futures = {found: pool.submit(render, found) for found in renders}
            for index, found in enumerate(renders, 1):
                archive, resource_id = found
                try:
                    song = futures[found].result()
                except (ValueError, RuntimeError, mt32.Mt32Unavailable) as error:
                    failed.append(f'{archive} {resource_id}: {error}')
                    continue
                stem = f"{'nis' if archive == 'NISMIDI.DAT' else 'song'}-{resource_id}"
                files[found] = f'{stem}.wav'
                write_wav(staging / files[found], song.pcm)
                results[found] = song
                version = 'DOS' if roms is None else 'MT-32'
                progress(f'Preparing the {version} music: {dos_audio.track_name(banks[archive][resource_id])} '
                         f'({index}/{len(renders)})')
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
            if derived:
                entry['derived_markers'] = sorted(derived)
            dos[section][key] = entry
        dos['unmatched'] = [f'{section} {key}' for section, key in unmatched]
        if failed:
            dos['failed'] = failed
        (staging / 'manifest.json').write_text(json.dumps(dos, indent=2) + '\n', encoding='ascii')
        target = directory / folder
        if target.exists():
            shutil.rmtree(target)
        staging.replace(target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return dos


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('source', type=Path, help='the DOS game folder, CD image or installer archive')
    parser.add_argument('--audio', type=Path, default=ASSET_DIR / 'audio',
                        help='the imported audio folder (default: assets/audio)')
    parser.add_argument('--mt32', nargs='?', const='', metavar='ROMS',
                        help='prepare the Roland MT-32 music instead, with the ROMs in this folder '
                             '(default: POP2_MT32_ROMS, then DOSBox\'s mt32-roms folders)')
    args = parser.parse_args(argv)
    if not (args.audio / 'manifest.json').is_file():
        parser.exit(1, 'Import the Macintosh game first (its audio manifest is missing).\n')
    roms = None
    try:
        if args.mt32 is not None:
            folders = [Path(args.mt32)] if args.mt32 else mt32.rom_folders()
            roms = mt32.find_roms(*folders)
            if roms is None:
                parser.exit(1, 'No MT-32 control and PCM ROMs were found in '
                               f"{', '.join(str(folder) for folder in folders)}.\n")
            print(f'MT-32 ROMs: {roms.model} with {roms.pcm[0].name}')
        dos = extract_dos_audio(args.source, args.audio, progress=print, roms=roms)
    except (OSError, ValueError, opl.OplUnavailable, mt32.Mt32Unavailable) as error:
        parser.exit(1, f'The DOS music was not prepared: {error}\n')
    print(f"Prepared {len(dos['cues'])} songs and {len(dos['nis'])} cutscene songs "
          f"in {args.audio / (DOS_FOLDER if roms is None else MT32_FOLDER)}")
    for item in dos.get('failed', ()):
        print(f'Not prepared: {item}', file=sys.stderr)
    return 0


if __name__ == '__main__':
    sys.exit(main())
