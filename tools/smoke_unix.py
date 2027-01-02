"""Smoke-test a Linux tar.gz or macOS ZIP outside the checkout, without game files.

    python -m tools.smoke_unix rendered/linux/PoP2Mac-dev-linux-x86_64.tar.gz

Extracts the archive to a temporary folder, exercises both desktop programs
and checks the import workers, native emulators, shaders and MIDI renderer.
"""

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import wave
from unittest.mock import patch

import mido
import numpy as np


def write_synthetic_song(directory):
    """A one-instrument bank (a sine tone) and a two-note MIDI file."""
    directory = Path(directory)
    rate = 22050
    tone = np.sin(2 * np.pi * 261.63 * np.arange(rate // 2) / rate)
    with wave.open(str(directory / 'instrument-0.wav'), 'wb') as writer:
        writer.setparams((1, 2, rate, 0, 'NONE', ''))
        writer.writeframes((tone * 12000).astype('<i2').tobytes())
    (directory / 'instruments.json').write_text(json.dumps({
        'sequence_type': 'MIDI', 'sequence_filename': '', 'allow_program_change': True,
        'instruments': [{'id': 0, 'regions': [{'key_low': 0, 'key_high': 127, 'base_note': 60,
                                               'filename': 'instrument-0.wav'}]}]}), encoding='ascii')
    song = mido.MidiFile(ticks_per_beat=480)
    song.tracks.append(mido.MidiTrack([
        mido.MetaMessage('set_tempo', tempo=500000),
        mido.Message('program_change', program=0),
        mido.Message('note_on', note=60, velocity=100, time=0),
        mido.Message('note_off', note=60, time=480),
        mido.Message('note_on', note=67, velocity=100, time=0),
        mido.Message('note_off', note=67, time=480),
    ]))
    song.save(directory / 'song.mid')
    return 'song.mid'


def peak(path):
    with wave.open(str(path)) as reader:
        if reader.getparams()[:3] != (2, 2, 48000):
            raise RuntimeError(f'Unexpected rendered format: {reader.getparams()}')
        return int(np.abs(np.frombuffer(reader.readframes(reader.getnframes()), dtype='<i2')).max())


def extract(archive, destination):
    archive = Path(archive)
    if archive.name.endswith('.tar.gz'):
        with tarfile.open(archive) as source:
            source.extractall(destination, filter='data')
        root = Path(destination) / 'PoP2Mac'
        return root, root / 'PoP2Mac', root / '_internal/vendor/smssynth'
    # ditto restores the app's symlinks and permissions (zipfile would not).
    subprocess.run(['ditto', '-x', '-k', str(archive), str(destination)], check=True)
    root = Path(destination) / 'PoP2Mac'
    app = root / 'PoP2Mac.app'
    return root, app / 'Contents/MacOS/PoP2Mac', app / 'Contents/Frameworks/vendor/smssynth'


def launcher_program(root, executable):
    """The program RecompLauncher would start: the manifest's first that exists."""
    manifest = json.loads((root / 'recomplauncher.json').read_text(encoding='utf-8'))
    for key in ('start', 'prepare'):
        found = next((name for name in manifest[key]['program'] if (root / name).exists()), None)
        expected = executable.parents[2] if executable.parent.name == 'MacOS' else executable
        if found is None or root / found != expected:
            raise RuntimeError(f'RecompLauncher would {key} {found!r}, not {expected.name}')
    return found


def prepare_without_image(executable):
    """--prepare with no image must refuse cleanly (exit 2), as the launcher expects."""
    result = subprocess.run([str(executable), '--prepare'], capture_output=True, text=True, timeout=120,
                            cwd=executable.parent, env={**os.environ, 'RECOMPLAUNCHER': '1'})
    if result.returncode != 2:
        raise RuntimeError(f'--prepare without --game exited {result.returncode}:\n{result.stdout}\n{result.stderr}')
    return result.returncode


def run(executable, *arguments):
    environment = {name: value for name, value in os.environ.items()
                   if not name.startswith(('PYTHON', 'VIRTUAL_ENV', 'POP2_SLANG_ROOT', 'POP2_SLANG_RUNTIME'))}
    # Leave room for an Intel Mac's software-only Royale compilation and
    # the subsequent full-frame checks. All other probes keep five minutes.
    deadline = 105 * 60 if sys.platform == 'darwin' and arguments == ('--smoke-shaders',) else 300
    result = subprocess.run([str(executable), *arguments], env=environment, capture_output=True,
                            text=True, timeout=deadline, cwd=Path(executable).parent)
    if result.returncode:
        raise RuntimeError(f'{arguments} failed ({result.returncode}):\n{result.stdout}\n{result.stderr}')
    return json.loads(result.stdout.strip().splitlines()[-1])


def check_portable(root, executable, launcher, mac):
    """Move the actual extracted programs and check their shared profile."""
    relative = launcher.relative_to(root)
    profile = root / 'portable'
    profile.mkdir()
    with patch.dict(os.environ):
        # HOME still points into this smoke run's private temporary folder.
        os.environ.pop('POP2_USER_DATA', None)
        first = run(executable, '--smoke-test')
    if not first['portable'] or not Path(first['project']).samefile(root):
        raise RuntimeError('Portable import did not use the game directory')
    settings = Path('portable/preferences.json')
    theme = json.loads((root / settings).read_text('utf-8'))['launcher_theme']
    moved = root.rename(root.with_name('Moved game - Pérsia'))
    # Validate the expected test location without overriding profile discovery.
    with patch.dict(os.environ, {'POP2_SMOKE_PORTABLE_ROOT': str(moved)}):
        os.environ.pop('POP2_USER_DATA', None)
        second = run(moved / relative, '--smoke-launcher')
    after = json.loads((moved / settings).read_text('utf-8'))['launcher_theme']
    if (not Path(second['project']).samefile(moved) or after != second['theme']
            or {theme, after} != {'day', 'night'}):
        raise RuntimeError('Portable launcher lost its installation or theme after moving')
    if mac:
        for app in ('PoP2Mac.app', 'PoP2 Launcher.app'):
            subprocess.run(['codesign', '--verify', '--deep', '--strict', str(moved / app)], check=True)
    return {'moved': True, 'shared_theme': True}


def smoke(archive):
    from tools import build_slang_unix, build_unix
    from tools.extract_audio import render_midi

    with (tempfile.TemporaryDirectory() as name,
          patch.dict(os.environ, {'HOME': name, 'POP2_USER_DATA': str(Path(name) / 'profile'),
                                  'SDL_AUDIODRIVER': 'dummy'})):
        os.environ.pop('RECOMPLAUNCHER', None)
        os.environ.pop('RECOMPLAUNCHER_DATA', None)
        root, executable, synth = extract(archive, name)
        mac = executable.parent.name == 'MacOS'
        info = json.loads((root / 'BUILD-INFO.json').read_text('utf-8'))
        build_slang_unix.validate(executable.parents[2] if mac else root, root,
                                  info['slang']['library_sha256'], mac=mac)
        report = {'archive': Path(archive).name}
        report['recomplauncher'] = {'program': launcher_program(root, executable),
                                    'prepare_without_image': prepare_without_image(executable)}
        report['smoke_test'] = run(executable, '--smoke-test')
        desktop = report['smoke_test']['desktop']
        if mac and not (desktop['option_shortcuts'] and desktop['lock_indicators']):
            raise RuntimeError(f'Mac keyboard services unavailable in the app: {desktop}')
        launcher = build_unix.validate_launcher(root, mac=mac)
        report['launcher'] = run(launcher, '--smoke-launcher')
        if (report['launcher']['page'] != 'home' or report['smoke_test']['launcher'] != 'import'
                or report['launcher']['project'] != report['smoke_test']['project']):
            raise RuntimeError('The two programs did not share the same installation')
        for program in (executable, launcher):
            missing = run(program, '--check-assets', str(root))
            if not isinstance(missing, list) or not any('Prince.rsrc' in item for item in missing):
                raise RuntimeError(f'Bad launcher validation response from {program.name}: {missing}')
        report['launcher']['background_validation'] = True
        report['shaders'] = run(executable, '--smoke-shaders')
        if (report['shaders'].get('abi') != [2, 5] or not report['shaders'].get('custom')
                or set(report['shaders'].get('rendered', {})) != {'aperture', 'royale'}):
            raise RuntimeError(f"Bundled Slang check failed: {report['shaders']}")
        report['worker_pool'] = run(executable, '--smoke-pool')
        report['native'] = run(executable, '--smoke-native')
        song = Path(name) / 'song'
        song.mkdir()
        duration = render_midi(song, write_synthetic_song(song), 'song.wav', synth)
        report['renderer'] = {'seconds': round(duration, 3), 'peak': peak(song / 'song.wav')}
        if not 0.9 < duration < 3 or report['renderer']['peak'] < 500:
            raise RuntimeError(f'Bundled MIDI renderer produced no usable audio: {report["renderer"]}')
        report['portable'] = check_portable(root, executable, launcher, mac)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    report = smoke(args.archive)
    text = json.dumps(report, indent=2)
    print(text)
    if args.report:
        args.report.write_text(text + '\n', encoding='utf-8')


if __name__ == '__main__':
    sys.exit(main())
