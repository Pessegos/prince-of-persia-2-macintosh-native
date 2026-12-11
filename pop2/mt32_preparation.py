"""Prepare the MT-32 music from the Sound page, while the game runs.

The import keeps the DOS files the MT-32 music is made from
(tools.extract_dos_audio.keep_dos_files). With the folder of the player's
ROMs, a worker process renders it into the audio folder (about a minute),
at a low priority, and reports each song; the game reads its progress
without waiting for it.
"""

import json
from pathlib import Path
import subprocess
import sys
from threading import Thread

from pop2.child_process import worker_command, worker_environment
from pop2.paths import PROJECT_DIR

DOS_FILES_FOLDER = 'dos-files'


def kept_dos_files(audio_directory):
    """The DOS files an import kept beside the audio, or None."""
    folder = Path(audio_directory) / DOS_FILES_FOLDER
    return folder if (folder / 'MIDISND.DAT').is_file() else None


def preparable(audio_directory):
    """The MT-32 music can be prepared here: the DOS files were kept and the emulator is present."""
    from pop2 import mt32

    return kept_dos_files(audio_directory) is not None and mt32.available()


class Mt32Preparation:
    """One run of the worker: `done` of `total` songs; when `finished`,
    `error` is None or what went wrong."""

    def __init__(self, audio_directory, rom_folder, command=None):
        self.audio_directory = Path(audio_directory)
        self.rom_folder = Path(rom_folder)
        self.command = command or worker_command(
            'tools.extract_dos_audio', kept_dos_files(audio_directory), '--audio', self.audio_directory,
            '--mt32', self.rom_folder, '--progress-json')
        self.done, self.total = 0, 0
        self.finished, self.error = False, None
        self.process = None
        self.thread = None

    @property
    def fraction(self):
        return min(1.0, self.done / self.total) if self.total else 0.0

    def start(self):
        options = {}
        if sys.platform == 'win32':
            options['creationflags'] = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
        try:
            self.process = subprocess.Popen(
                self.command, cwd=PROJECT_DIR, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT, text=True, encoding='utf-8', errors='replace',
                env={'OPENBLAS_NUM_THREADS': '1', **worker_environment()}, **options)
        except OSError as error:
            self.error, self.finished = str(error), True
            return self
        self.thread = Thread(target=self._follow, name='mt32-preparation', daemon=True)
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
            if event.get('event') == 'step':
                self.total, self.done = int(event.get('total', 0)), int(event.get('done', 0))
            elif event.get('event') == 'error':
                reported = str(event.get('message', ''))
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
