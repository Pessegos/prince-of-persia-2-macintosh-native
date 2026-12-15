"""Run first-use recovery outside Tk and publish only a completed import."""

from collections import deque
import json
from pathlib import Path
import subprocess
import sys
from threading import Event

from pop2.asset_install import RECEIPT, installation, publish
from pop2.paths import PROJECT_DIR
from pop2.process_job import terminate_tree
from pop2.child_process import SINGLE_THREAD_BLAS, worker_command, worker_environment


# The stages the import reports (tools.extract_assets, then the installation
# by AssetImport), as listed by the game-files window, with their shares of
# its progress bar: drawing the level scenery takes most of an import.
STAGES = (
    ('image', 'Reading the game image', 3),
    ('scenery', 'Drawing the level scenery', 70),
    ('music', 'Preparing the music and sounds', 8),
    ('scenes', 'Preparing the cutscenes', 12),
    ('demo', 'Preparing the demo and credits', 3),
    ('install', 'Installing the files', 4),
)

# A hybrid CD adds a second music job alongside the scenery. Keep the
# same six rows in every UI, but move some of the scenery share to audio.
WEIGHTS = {key: weight for key, _label, weight in STAGES}
CD_MUSIC = 34
CD_WEIGHTS = {**WEIGHTS, 'scenery': WEIGHTS['scenery'] - CD_MUSIC, 'music': WEIGHTS['music'] + CD_MUSIC}


def stage_progress(stages, key):
    """(done, total) for one visible row, including optional CD tracks."""
    done, total = stages.get(key, (0, 0))
    if key == 'music' and 'dos_music' in stages:
        extra, count = stages['dos_music']
        # Use a common denominator so rounding cannot tick the row early.
        count, total = count or 1, total or 1
        return (WEIGHTS['music'] * done * count + CD_MUSIC * extra * total,
                CD_WEIGHTS['music'] * total * count)
    return done, total


def overall(stages):
    """The import's progress, 0-100, from `stages` ({stage: (done, total)})
    weighted by their STAGES shares."""
    share = 0.0
    weights = CD_WEIGHTS if 'dos_music' in stages else WEIGHTS
    for key, weight in weights.items():
        done, total = stage_progress(stages, key)
        share += weight * (min(done, total) / total if total else 0.0)
    return 100 * share / sum(weights.values())


class ImportCancelled(Exception):
    pass


class ImportFailed(ValueError):
    """The recovery process stopped; `kind` is its import_advice kind and
    `log` the file holding its output."""

    def __init__(self, kind, message, log):
        super().__init__(message)
        self.kind, self.log = kind, log


class AssetImport:
    def __init__(self, project):
        self.project = Path(project)
        self.cancelled = Event()
        self.process = None

    def cancel(self):
        self.cancelled.set()
        process = self.process
        if process is not None and process.poll() is None:
            try:
                # Worker pools and MIDI renderers end with the recovery.
                terminate_tree(process)
            except OSError:
                if process.poll() is None:
                    raise

    def check_cancelled(self):
        if self.cancelled.is_set():
            raise ImportCancelled()

    def run(self, image_path, progress=lambda _text: None, steps=lambda _stage, _done, _total: None):
        """Import `image_path`. `progress(text)` receives the recovery's
        messages and `steps(stage, done, total)` its stages (see
        tools.extract_assets), ending with 'install' as files are installed."""
        self.check_cancelled()
        log = self.project / 'rendered' / 'setup.log'
        with installation(self.project) as work:
            staging = work / 'assets'
            verified = False
            command = worker_command('tools.extract_assets', Path(image_path).resolve(),
                                     '--output', staging.resolve(), '--progress-json',
                                     '--reuse-from', self.project.resolve())
            options = {'creationflags': subprocess.CREATE_NO_WINDOW} if sys.platform == 'win32' else {}
            with log.open('w', encoding='utf-8') as output:
                output.write(f'Python: {sys.version}\n')
                output.flush()
                with subprocess.Popen(command, cwd=PROJECT_DIR, stdout=subprocess.PIPE,
                                      stderr=subprocess.STDOUT, text=True, encoding='utf-8',
                                      errors='replace', env={**SINGLE_THREAD_BLAS, **worker_environment()},
                                      **options) as process:
                    self.process = process
                    errors = deque(maxlen=12)
                    kind, reported = 'failed', None
                    try:
                        if self.cancelled.is_set():
                            self.cancel()
                        for line in process.stdout:
                            output.write(line)
                            output.flush()
                            try:
                                event = json.loads(line)
                            except ValueError:
                                errors.append(line.rstrip())
                            else:
                                if not isinstance(event, dict):
                                    continue
                                if event.get('event') == 'progress':
                                    progress(event['message'])
                                elif event.get('event') == 'step':
                                    steps(event['stage'], event['done'], event['total'])
                                elif event.get('event') == 'verified':
                                    verified = True
                                elif event.get('event') == 'error':
                                    kind, reported = event.get('kind', kind), event.get('message')
                        code = process.wait()
                    finally:
                        if process.poll() is None:
                            terminate_tree(process)
                            process.wait()
                        self.process = None
                self.check_cancelled()
                if code:
                    detail = reported or next((line for line in reversed(errors) if line.strip()),
                                              'Recovery failed.')
                    raise ImportFailed(kind, f'{detail}\nDetails: {log}', log)
            if verified:
                progress('Verified installed game files.')
                self.check_cancelled()
                for stage, *_ in STAGES:
                    steps(stage, 1, 1)
                return
            self.check_cancelled()
            progress('Installing prepared game files...')
            self.check_cancelled()
            from run_game import missing_assets

            def validate(project):
                missing = missing_assets(project)
                if missing:
                    detail = 'Incomplete import: ' + ', '.join(missing)
                    with log.open('a', encoding='utf-8') as output:
                        print(detail, file=output)
                    raise ImportFailed('failed', detail, log)

            try:
                validate(work)
                publish(work, steps, self.check_cancelled, lambda: validate(self.project))
            except OSError as error:
                # The worker log would otherwise end with a successful export
                # even if Windows refused to replace a file afterwards.
                try:
                    with log.open('a', encoding='utf-8') as output:
                        print(f'Installation failed: {error}', file=output)
                except OSError:
                    pass
                raise
            # A cancellation or failed validation leaves the old receipt
            # with the old installation. Losing this hint only costs time.
            try:
                (work / RECEIPT).replace(log.parent / RECEIPT)
            except OSError:
                pass
