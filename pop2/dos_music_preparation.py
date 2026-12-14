"""Prepare the DOS music from the Sound page, while the game runs.

Two ways in, both run by a worker process (tools.extract_dos_audio) at a
low priority that reports each song; the game reads its progress without
waiting for it:

- "Choose DOS game...": the player's DOS game (a ZIP, a CD image or its
  folder) gives every version (Sound Blaster, MT-32 when its ROMs are found,
  PC speaker), and its DOS files are kept (about 650 KB);
- "Find ROMs...": the MT-32 version from those kept files, with the ROMs
  found automatically or in the folder the player chose.

A version an older port prepared (RENDERINGS) is prepared again from the
kept files when the game starts, the MT-32's when its ROMs are found; the
Sound page offers what it needs otherwise.
"""

import json
from pathlib import Path
import subprocess
import sys
from threading import Thread

from pop2.child_process import SINGLE_THREAD_BLAS, worker_command, worker_environment
from pop2.paths import PROJECT_DIR

DOS_FILES_FOLDER = 'dos-files'
FM_DRIVER = 'SNDDRVRS/MSB_PRO.DRV'
MT32_DRIVER = 'SNDDRVRS/MMPU401.DRV'
SPEAKER_SOUNDS = 'IBMSND.DAT'
CUTSCENE_SPEAKER_SOUNDS = 'NISIBM.DAT'
# Raised when the prepared music changes: each version's manifest records the
# number it was prepared with. Sound Blaster: 2, no DC offset; 3, the chip
# receives the driver's writes in turn; 4, the port's arrangements
# (pop2.dos_arrangements); 5, the DOS killhead again. MT-32: 2, the port's
# arrangements; 3, the DOS killhead again. PC speaker: 2, the cutscenes'
# songs and sounds (NISIBM.DAT); 3, sampled band-limited, and the looping
# sounds marked; 4, only the gates' movement as a repeating pass;
# 5, include the intro and cutscene effects on a hybrid CD's first import.
RENDERINGS = {'dos-sb': 5, 'dos-mt32': 3, 'dos-speaker': 5}


def kept_dos_files(audio_directory):
    """The DOS files kept beside the audio, or None."""
    folder = Path(audio_directory) / DOS_FILES_FOLDER
    return folder if (folder / 'MIDISND.DAT').is_file() else None


def mt32_preparable(audio_directory):
    """The MT-32 music can be made from the kept files: they hold its driver
    and the emulator is present."""
    from pop2 import mt32

    kept = kept_dos_files(audio_directory)
    return kept is not None and (kept / MT32_DRIVER).is_file() and mt32.available()


def outdated_versions(audio_directory):
    """The DOS versions in `audio_directory` prepared with an older rendering
    than RENDERINGS (a newer one is left alone)."""
    outdated = []
    for version, rendering in RENDERINGS.items():
        try:
            manifest = json.loads((Path(audio_directory) / version / 'manifest.json').read_text(encoding='ascii'))
        except (OSError, ValueError):
            continue
        if not isinstance(manifest, dict) or not isinstance(manifest.get('cues'), dict):
            continue
        prepared = manifest.get('rendering')
        if not isinstance(prepared, int) or prepared < rendering:
            outdated.append(version)
    return tuple(outdated)


def updatable_versions(audio_directory):
    """The outdated versions the game can prepare again by itself: from the
    kept DOS files with their driver and emulator, the MT-32's with ROMs
    where pop2.mt32.rom_folders looks, the PC speaker's with both its sound
    files (a port before its cutscenes kept only IBMSND.DAT)."""
    from pop2 import mt32, opl

    kept = kept_dos_files(audio_directory)
    if kept is None:
        return ()
    versions = []
    for version in outdated_versions(audio_directory):
        if version == 'dos-sb' and (kept / FM_DRIVER).is_file() and opl.available():
            versions.append(version)
        elif (version == 'dos-mt32' and (kept / MT32_DRIVER).is_file() and mt32.available()
              and mt32.find_roms(*mt32.rom_folders()) is not None):
            versions.append(version)
        elif (version == 'dos-speaker' and (kept / SPEAKER_SOUNDS).is_file()
              and (kept / CUTSCENE_SPEAKER_SOUNDS).is_file()):
            versions.append(version)
    return tuple(versions)


def dos_game_versions():
    """The DOS versions a DOS game chosen on the Sound page can give here:
    those whose emulator is present, and the PC speaker's, which needs none."""
    from pop2 import mt32, opl

    return (*(version for version, library in (('dos-sb', opl), ('dos-mt32', mt32)) if library.available()),
            'dos-speaker')


class DosMusicPreparation:
    """One run of the worker. While it runs, `fraction` is how far it has
    gone; when `finished`, `error` is None or what went wrong, and
    `prepared` the versions it made."""

    def __init__(self, command):
        self.command = command
        self.weights = {}       # {version: share}, from --all's stages
        self.progress = {}      # {version or None: (done, total)}
        self.prepared, self.skipped = (), {}
        self.finished, self.error = False, None
        self.process = None
        self.thread = None

    @classmethod
    def from_dos_game(cls, audio_directory, source, rom_folder=None):
        """Both versions from the player's DOS game; the MT-32's with the ROMs in
        `rom_folder`, or without one where pop2.mt32.rom_folders looks."""
        roms = ('--roms', Path(rom_folder)) if rom_folder else ()
        return cls(worker_command('tools.extract_dos_audio', Path(source), '--audio', Path(audio_directory),
                                  '--all', *roms, '--progress-json'))

    @classmethod
    def update(cls, audio_directory):
        """The outdated versions (outdated_versions) again from the kept DOS
        files, the MT-32's with the ROMs found where pop2.mt32.rom_folders looks."""
        return cls(worker_command('tools.extract_dos_audio', kept_dos_files(audio_directory),
                                  '--audio', Path(audio_directory), '--update', '--progress-json'))

    @classmethod
    def mt32_from_kept_files(cls, audio_directory, rom_folder=None):
        """Use the kept DOS files and either a chosen folder or the usual ROM locations."""
        roms = (Path(rom_folder),) if rom_folder is not None else ()
        return cls(worker_command('tools.extract_dos_audio', kept_dos_files(audio_directory),
                                  '--audio', Path(audio_directory), '--mt32', *roms, '--progress-json'))

    @property
    def fraction(self):
        def share(done, total):
            return min(1.0, done / total) if total else 0.0

        if not self.weights:
            return share(*self.progress.get(None, (0, 0)))
        whole = sum(self.weights.values())
        return sum(weight * share(*self.progress.get(version, (0, 0)))
                   for version, weight in self.weights.items()) / whole if whole else 0.0

    def start(self):
        options = {}
        if sys.platform == 'win32':
            options['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        try:
            self.process = subprocess.Popen(
                self.command, cwd=PROJECT_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                env={**SINGLE_THREAD_BLAS, **worker_environment()}, **options)
        except OSError as error:
            self.error, self.finished = str(error), True
            return self
        self.thread = Thread(target=self._follow, name='dos-music-preparation', daemon=True)
        self.thread.start()
        return self

    def _follow(self):
        reported, last = None, ''
        for line in self.process.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                last = line.strip() or last
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get('event')
            if kind == 'stages' and isinstance(event.get('stages'), dict):
                self.weights = {str(version): float(weight) for version, weight in event['stages'].items()}
            elif kind == 'step':
                self.progress[event.get('stage')] = (int(event.get('done', 0)), int(event.get('total', 0)))
            elif kind == 'error':
                reported = str(event.get('message', ''))
            elif kind == 'done':
                self.prepared = tuple(event.get('prepared', ()))
                self.skipped = dict(event.get('skipped', {}))
        self.process.stdout.close()
        code = self.process.wait()
        if code:
            self.error = reported or last or f'The worker stopped (exit code {code})'
        self.finished = True

    def cancel(self):
        process = self.process
        if process is not None and process.poll() is None:
            from pop2.process_job import terminate_tree

            try:
                terminate_tree(process)
            except OSError:
                pass
