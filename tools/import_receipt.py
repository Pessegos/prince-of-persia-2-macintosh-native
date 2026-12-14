"""Verify an existing installation under the importer's exclusive lock.

The worker records only relative names and checksums. The parent publishes
the receipt after committing the files. A missed or interrupted update is
harmless because the next check hashes every listed file again.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path

from pop2 import dos_audio, mt32, opl
from pop2.asset_install import RECEIPT, asset_path
from pop2.dos_music_preparation import CUTSCENE_SPEAKER_SOUNDS, RENDERINGS, SPEAKER_SOUNDS
from pop2.paths import CODE_DIR
from tools.extract_audio import renderer_executable


# Bump for changes to source-checkout exports. Packaged builds also carry
# their own identity, and each DOS renderer has a separate revision.
FORMAT = 1


def _hash_file(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _inputs(image_digest, game):
    build = CODE_DIR / 'build-info.json'
    renderer = renderer_executable()
    inputs = dict(format=FORMAT, image=image_digest,
                  build=_hash_file(build) if build.is_file() else None,
                  synth=_hash_file(renderer) if renderer else None)
    versions = {}
    if game is not None:
        # A Mac-only image may also have DOS files beside it. Only read
        # the banks and drivers the importer itself uses.
        names = ('MIDISND.DAT', 'NISMIDI.DAT', SPEAKER_SOUNDS, CUTSCENE_SPEAKER_SOUNDS,
                 'MIDI.DRV', 'PRESETS.DEF', *('SNDDRVRS/' + name for name in (
                     *dos_audio.FM_DRIVERS, *dos_audio.MIDI_DRIVERS,
                     dos_audio.FM_PRESETS, dos_audio.MT32_PRESETS)))
        inputs['dos'] = {name: hashlib.sha256(game.read(name)).hexdigest()
                         for name in names if game.has(name)}
        if game.has(SPEAKER_SOUNDS):
            versions['dos-speaker'] = RENDERINGS['dos-speaker']
        if opl.available():
            versions['dos-sb'] = RENDERINGS['dos-sb']
            inputs['opl'] = _hash_file(opl.library_path())
        roms = mt32.find_roms(*mt32.rom_folders()) if mt32.available() else None
        if roms:
            versions['dos-mt32'] = RENDERINGS['dos-mt32']
            inputs['mt32'] = _hash_file(mt32.library_path())
            inputs['roms'] = [hashlib.sha256(rom.data).hexdigest() for rom in (*roms.control, *roms.pcm)]
    inputs['versions'] = versions
    return inputs


def _digest(inputs, files):
    # Bind the complete inventory to its source, including files that are
    # optional at game startup. A truncated list must not pass verification.
    data = json.dumps([inputs, files], sort_keys=True).encode('ascii')
    return hashlib.sha256(data).hexdigest()


class ImportReceipt:
    def __init__(self, project, image, game):
        self.project = Path(project)
        try:
            self.inputs = _inputs(hashlib.sha256(image).hexdigest(), game)
        except (OSError, RuntimeError, ValueError):
            self.inputs = None

    def unchanged(self, image_path, game):
        # Scene workers reopen the disk and DOS synthesis reads the ROMs
        # later. Don't record a mixed import if inputs changed meanwhile.
        try:
            return self.inputs is not None and self.inputs == _inputs(_hash_file(image_path), game)
        except (OSError, RuntimeError, ValueError):
            return False

    def matches(self, progress, steps):
        from run_game import missing_assets

        if self.inputs is None:
            return False
        try:
            path = self.project / 'rendered' / RECEIPT
            data = json.loads(path.read_text(encoding='ascii'))
            files = data['files']
            if (not isinstance(files, dict) or not files
                    or data['digest'] != _digest(self.inputs, files)):
                return False
            progress('Checking installed files...')
            assets = (self.project / 'assets').resolve()
            for index, (name, expected) in enumerate(files.items()):
                file = assets / asset_path(name, assets)
                if not file.is_file() or _hash_file(file) != expected:
                    return False
                if index and index % 32 == 0:
                    steps('image', index, len(files))
            return not missing_assets(self.project)
        except (KeyError, OSError, RuntimeError, TypeError, ValueError):
            return False

    def stage(self, directory, names):
        """A temporary receipt beside the staged assets. Never cache a
        partial optional soundtrack, so a later import can retry it."""
        if self.inputs is None:
            return
        try:
            for version, revision in self.inputs['versions'].items():
                manifest = directory / 'audio' / version / 'manifest.json'
                audio = json.loads(manifest.read_text(encoding='ascii'))
                if audio['rendering'] != revision or audio.get('failed'):
                    return
            # The newly written audio is still in the filesystem cache.
            # Hash in bounded parallel streams before publishing anything.
            ordered = sorted(names)
            with ThreadPoolExecutor(max_workers=4) as pool:
                files = dict(zip(ordered, pool.map(_hash_file, (directory / name for name in ordered))))
            data = dict(files=files, digest=_digest(self.inputs, files))
            draft = directory.parent / (RECEIPT + '.tmp')
            draft.write_text(json.dumps(data), encoding='ascii')
            draft.replace(directory.parent / RECEIPT)
        except (KeyError, OSError, TypeError, ValueError):
            # The receipt is optional. Normal asset validation still runs.
            return
