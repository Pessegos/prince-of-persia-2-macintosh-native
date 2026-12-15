# CD image import verification

Verified on 2026-11-12 following [Crinkem's report in issue 9](https://github.com/Pessegos/prince-of-persia-2-macintosh-native/issues/9).
The report describes importing an original Prince of Persia CD Collection
through ISO creation followed by an HFSExplorer volume export.

## Direct ISO check

An archived hybrid PC/Mac CD Collection image linked from
[PoPUW's CD Collection listing](https://www.popuw.com/download2.html) was
checked independently of the reporter's physical disc:

- Size: 29,329,408 bytes.
- SHA-256: `6934420aee86190804fe97c8d1fd0d9b2993f560c85225e73459ab24229842f7`.
- ISO 9660 primary volume descriptor at sector 16 (2,048-byte sectors).
- HFS volume starts at byte 47,616; its master directory block is at 48,640.
- Macintosh application `vers:1` identifies version 1.0.
- All 25 required resource files and the application resource fork were read
  directly with the existing HFS reader. Every resource payload matches the
  project's preserved recovery reference. Whole resource-fork files differ,
  so this is not a claim of byte-identical files or identical metadata.
- Full `tools.extract_assets` completed successfully into an isolated output
  directory, including scenery, animation, enemy profiles and audio
  (574 audio files, 454,974,261 bytes).

No HFS reader change was needed. The setup window now lists `.iso` and `.dmg`
alongside the existing extensions. For this CD image, selecting the ISO after
step 4 of the issue guide avoids the HFSExplorer conversion entirely.

## Validation and limits

Focused tests cover raw/wrapped HFS, a synthetic hybrid ISO at this volume
offset, ISO without HFS rejection, selection/import of ISO and DMG, extraction,
the worker process and Windows distribution. Dependency, Ruff, recovery
catalogue and whitespace checks also pass.

The full extraction can be repeated without replacing installed assets:

```powershell
.venv\Scripts\python.exe -m tools.extract_assets YOUR_CD.iso --output rendered\cd-import-check
```

This verifies one archived mastering, not every physical CD edition. No live
game, emulator or packaged EXE was launched. The tests use synthetic data;
the CD image and generated assets are ignored local files and are not shipped.
Compressed DMG, ISO-only DOS media and raw 2,352-byte CD sector dumps are not
supported formats. A different failing disc should first be checked for its
HFS partition offset, catalog extents and complete Macintosh resource set.

## First import

The parallel scenery export checks the decoded Macintosh resource payloads
before using a shorter drawing pass. The CD and the standalone HFS can have
different resource maps with the same payloads. For the verified set, each
single change first redraws the passes that read the affected cells at rest.
The exporter tries combinations for slots that changed individually.

Some combinations could be invisible in all single changes. To guard
against this, the entire resulting slot export must match the SHA-256 of
the complete export, including the order of drawing commands. Unknown inputs
take the complete path directly. A result mismatch repeats the complete
pass before installation. The serial export remains independent.

To recheck the reference after an exporter change, run
`tools.extract_slots._parallel_slot_rooms` with `sparse=False` on all
level contexts (3 through 14). Compare the result directly with the
`sparse=True` result and check all generated scenery files. The reference
digest uses `json.dumps(rooms, sort_keys=True).encode('ascii')`. Never
derive a reference from the short pass alone.

Scene workers read the game songs and instruments in place. Each keeps a
private manifest, MIDI files and WAV outputs, with a distinct prefix for
temporary synthesizer files. The worker moves a new audio directory as a
unit into staging. Installation still validates, journals and publishes
the files individually so cancellation and rollback preserve existing data.

## Cancelling and recovering an import

The game-files window and `--prepare` share one import lock. They check
the new files in a temporary directory before replacing anything. If you
cancel or a file is locked during replacement, the installer restores
the previous files. A second import must wait for the first to finish.

If the process stops during replacement, reopen the game. It checks for
an unfinished installation before checking the game files. If recovery
is blocked, close other copies of the game, leave the `assets` folder
intact and try again. The installer keeps the backups until recovery
succeeds.

## Repeat imports

The game-files window and `--prepare` keep a local `rendered/import-receipt.json`
after a successful installation. It contains relative file names and SHA-256
checksums. Verification covers the disk contents, the packaged build, the
renderer and any DOS audio sources and selected MT-32 ROMs. The worker also
checks every file it prepared and runs the normal game-file validation.
It leaves unrelated files alone.

The first import with this feature prepares the files in full. An absent
or invalid receipt, changed inputs or damaged files trigger a fresh staged
import. Removing just the receipt requests a full rebuild on the next import.
Normal game startup does not scan the installation for checksums.
When changing export compatibility in source checkouts, bump `FORMAT` in
`tools/import_receipt.py`. The standalone `tools.extract_assets` command
above always runs the full extraction.
