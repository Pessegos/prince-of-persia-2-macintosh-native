"""Validate the local installation and launch the rooftop prototype."""

import argparse
from importlib import import_module
import json
import os
import sys

from pop2.paths import PROJECT_DIR
from pop2.music_cues import TEMPLE_SONGS

PROJECT = PROJECT_DIR
REQUIRED_ASSETS = (
    "Prince.rsrc",
    "Kid.rsrc",
    "Guard.rsrc",
    "Skeleton.rsrc",
    "Rooftops.rsrc",
    "NIS.rsrc",
    "Title.rsrc",
    "Desert.rsrc",
    "Caverns.rsrc",
    "Ruins.rsrc",
    "Head.rsrc",
    "TNIS1.rsrc",
    "TNIS2.rsrc",
    "TNIS3.rsrc",
    "TowerNIS.rsrc",
    "Final.rsrc",
    "Happy.rsrc",
    "caverns_entry.json",
    "caverns_level4.json",
    "caverns_level5.json",
    "ruins_level6.json",
    "ruins_level7.json",
    "intro.json",
    "ending.json",
    "discovery.json",
    "carpet.json",
    "tower.json",
    "final_spell.json",
    "final_level14.json",
    *(f"tree-{variant}.json" for variant in range(1, 10)),
    "NISTree.rsrc",
    "attract.json",
    "enemy_profiles.json",
    "audio/manifest.json",
)


def dependency_errors(project=PROJECT):
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    errors = []
    install_command = f'"{sys.executable}" -m pip install -r "{project / "requirements.txt"}"'
    if sys.version_info < (3, 10):
        errors.append("Python 3.10 or newer is required.")
    try:
        from PIL import Image

        if not hasattr(Image, "Resampling"):
            errors.append(f"Update Pillow: {install_command}")
    except ImportError:
        errors.append(f"Install Pillow: {install_command}")
    try:
        import_module("tkinter")
    except ImportError:
        errors.append(
            "Python needs Tk support. On Windows, include Tcl/Tk in the Python installer."
        )
    # Pygame can load NumPy before the explicit dependency check. On
    # Windows the launcher and game share that first OpenBLAS instance.
    # Neither needs a pool of large per-thread work buffers. Honour an
    # explicit setting and don't pass our default on to other programs.
    set_threads = sys.platform == "win32" and "OPENBLAS_NUM_THREADS" not in os.environ
    if set_threads:
        os.environ["OPENBLAS_NUM_THREADS"] = "1"
    try:
        for name in ("pygame.mixer", "mido", "numpy", "unicorn"):
            try:
                import_module(name)
            except ImportError:
                errors.append(f"Install game dependencies: {install_command}")
                break
    finally:
        if set_threads:
            del os.environ["OPENBLAS_NUM_THREADS"]
    return errors


def missing_assets(project=PROJECT):
    missing = [
        name for name in REQUIRED_ASSETS if not (project / "assets" / name).is_file()
    ]
    manifest_path = project / "assets" / "audio" / "manifest.json"
    if manifest_path.is_file():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="ascii"))
            if manifest["schema"] != 1 or not isinstance(manifest["cues"], dict):
                raise ValueError("Unsupported audio schema")
            for item in (*manifest["cues"].values(), *manifest.get('scene_cues', {}).values()):
                if item.get("file") and not (manifest_path.parent / item["file"]).is_file():
                    missing.append("audio/" + item["file"])
            if not manifest["cues"].get("32", {}).get("file"):
                missing.append("audio/manifest.json (needs voyage music)")
            if any(not manifest["cues"].get(str(cue), {}).get("file")
                   for cue in (46, 47, 48, 49, 50)):
                missing.append("audio/manifest.json (needs desert music)")
            if not manifest["cues"].get("297", {}).get("file"):
                missing.append("audio/manifest.json (needs exit-door music)")
            if not manifest["cues"].get("24", {}).get("file"):
                missing.append("audio/manifest.json (needs potion music)")
            if any(not manifest["cues"].get(str(cue), {}).get("file")
                   for cue in (62, 63, 71, 279, 285, *range(73, 109))):
                missing.append("audio/manifest.json (needs cavern ambience and death music)")
            if any(not manifest["cues"].get(str(cue), {}).get("file")
                   for cue in (111, 112, 114, 115, 116, 119, 120, 121)):
                missing.append("audio/manifest.json (needs level-four and level-five music)")
            if (project / 'assets/Temple.rsrc').is_file():
                if any(not manifest['cues'].get(str(cue), {}).get('file') for cue in TEMPLE_SONGS):
                    missing.append('audio/manifest.json (needs temple music)')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            missing.append("audio/manifest.json (needs reimport)")
    for name in ("intro.json", "ending.json", "discovery.json", "carpet.json",
                 "throne.json", "temple.json", "tower.json", "final_spell.json", "happy.json",
                 *(f"tree-{variant}.json" for variant in range(1, 10))):
        scene_path = project / "assets" / name
        if scene_path.is_file():
            from pop2.intro import read_program

            try:
                scene = read_program(scene_path)
                if manifest_path.is_file():
                    audio = json.loads(manifest_path.read_text(encoding="ascii"))
                    cues = {**audio["cues"], **audio.get('scene_cues', {})}
                    if any(not cues.get(key, {}).get("file") for key in scene["audio"]):
                        raise ValueError("Scene audio is incomplete")
            except (OSError, ValueError, KeyError, TypeError, AttributeError):
                missing.append(name + " (needs reimport)")
    for number, name, label in ((3, 'caverns_entry.json', 'three'), (4, 'caverns_level4.json', 'four'),
                                (5, 'caverns_level5.json', 'five'), (6, 'ruins_level6.json', 'six'),
                                (7, 'ruins_level7.json', 'seven'), (8, 'ruins_level8.json', 'eight'),
                                (9, 'ruins_level9.json', 'nine')):
        cavern_path = project / 'assets' / name
        if not cavern_path.is_file():
            continue
        try:
            cavern = json.loads(cavern_path.read_text(encoding='ascii'))
            # Version 16 stores loose floors, scythes and bridge planks as
            # per-slot drawing (schema 2); 17 adds immediate type15 floors.
            # Caverns accept earlier compatible exports; ruins need type15.
            if (cavern.get('version') not in ((17,) if number >= 6 else (15, 16, 17))
                    or cavern.get('level') != number
                    or set(cavern['rooms']) != {str(room) for room in range(32)}):
                raise ValueError('Full cavern scenery needs reimport')
            plates = cavern['pressure_plates']
            if plates.get('schema') != 1 or set(plates['rooms']) != {str(room) for room in range(32)}:
                raise ValueError('Pressure-plate scenery needs reimport')
            if number >= 6 and cavern['scythes'].get('schema') != 1:
                raise ValueError('Scythe scenery needs reimport')
            if number == 7:
                alternate = cavern['alternate_entry']
                if (alternate['room'], alternate['cell']) != (3, 25) or not alternate['frames']:
                    raise ValueError('Upper entrance scenery needs reimport')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            missing.append(f'{name} (needs full level-{label} scenery)')
    for number in (10, 11, 12, 13):
        name = f'temple_level{number}.json'
        cavern_path = project / 'assets' / name
        if not cavern_path.is_file():
            continue
        try:
            cavern = json.loads(cavern_path.read_text(encoding='ascii'))
            # An earlier export lacks the blades, so its traps would never run.
            if cavern['scythes'].get('schema') != 1:
                raise ValueError('Scythe scenery needs reimport')
            # Before 2026-11-16 a loose floor kept only phase 1's shake image.
            if not cavern['loose_floors'].get('shake_pairs'):
                missing.append(f'{name} (needs the second loose-floor shake)')
            # Before 2026-11-27 a room without a lower link left its bottom
            # strip undrawn instead of the native wall (GetBelowAry 5:03bc).
            elif not cavern.get('cell_readers'):
                missing.append(f'{name} (needs the native bottom strip)')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            missing.append(f'{name} (needs the temple blades)')
    final_path = project / 'assets' / 'final_level14.json'
    if final_path.is_file():
        try:
            final = json.loads(final_path.read_text(encoding='ascii'))
            if (final.get('version') != 16 or final.get('level') != 14
                    or set(final['rooms']) != {str(room) for room in range(32)}
                    or final['pressure_plates'].get('schema') != 1):
                raise ValueError('Final tower scenery needs reimport')
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            missing.append('final_level14.json (needs reimport)')
    attract_path = project / "assets" / "attract.json"
    if attract_path.is_file():
        from pop2.attract import read_attract

        try:
            attract = read_attract(attract_path)
            if manifest_path.is_file():
                cues = json.loads(manifest_path.read_text(encoding="ascii"))["cues"]
                if not cues.get(str(attract["credits"]["song"]), {}).get("file"):
                    raise ValueError("Credits music is incomplete")
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            missing.append("attract.json (needs reimport)")
    return missing


def installation_errors(project=PROJECT, missing=None):
    errors = dependency_errors(project)
    missing = missing_assets(project) if missing is None else missing
    if missing:
        errors.append("Missing files in assets/: " + ", ".join(missing))
        errors.append(
            "Run Launch.cmd to import the game files, or use: "
            "python -m tools.extract_assets PATH_TO_IMAGE.hfs"
        )
    return errors


def launch_game(peaceful, root=None, *, return_to_launcher=False):
    from pop2.audio import AudioEngine
    from pop2.scene_prototype import ScenePrototype

    from pop2.development_map import start_map_warmup

    # The Cutscene Viewer's covers and the F3 maps are cached on disk; refresh stale
    # ones beside the game.
    warming_previews = start_map_warmup() is not None
    from pop2.preferences import load_preferences

    audio = AudioEngine(music_source=load_preferences().music_source)
    try:
        scene = ScenePrototype(peaceful=peaceful, audio=audio, with_intro=True, root=root)
        scene.warming_previews = warming_previews
        # DOS music an older version prepared is prepared again beside the game.
        scene.update_dos_music()
        if return_to_launcher:
            scene.run_from_launcher()
        else:
            scene.run()
    finally:
        audio.close()


def setup_game(project, missing=()):
    """Return a live launcher root on Play, True for legacy setup, or false on quit."""
    if sys.platform == 'win32':
        from pop2.launcher.app import Launcher

        return Launcher(project, missing).run()
    from pop2.setup_game import setup_game as import_game_files

    return import_game_files(project, missing)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", action="store_true",
                        help="Show the harbour launcher even when the game is installed")
    parser.add_argument(
        "--peaceful", action="store_true", help="Disable guards for terrain testing"
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Check dependencies and asset files without opening a window",
    )
    parser.add_argument(
        "--check-dependencies", action="store_true",
        help="Check Python dependencies without requiring original game files",
    )
    args = parser.parse_args(argv)
    if not args.check_dependencies:
        from pop2.asset_install import recover_installation
        from pop2.import_advice import os_problem, problem

        try:
            recover_installation(PROJECT)
        except OSError as error:
            issue = problem(os_problem(error))
            parser.exit(1, f"{issue.title} {issue.advice}\n")
    errors = installation_errors() if args.check else dependency_errors()
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    if args.check or args.check_dependencies:
        print("Dependencies are present." if args.check_dependencies
              else "Dependencies and asset files are present.")
        return
    # Validating the assets parses every cavern export; do it once when complete.
    missing = missing_assets()
    if sys.platform == 'win32' and (args.launcher or missing):
        from pop2.launcher.display import native_pixels

        with native_pixels():
            return _start(args, parser, missing)
    return _start(args, parser, missing)


def _start(args, parser, missing):
    if args.launcher:
        from pop2.launcher.app import run_sessions

        try:
            run_sessions(PROJECT, missing, lambda root: launch_game(
                args.peaceful, root=root, return_to_launcher=True))
        except RuntimeError as error:
            parser.exit(1, f"Could not start the game: {error}\n")
        return
    root = None
    if missing:
        result = setup_game(PROJECT, missing)
        if not result:
            return
        if result is not True:
            root = result
        missing = None
    errors = installation_errors(missing=missing)
    if errors:
        parser.exit(1, "\n".join(errors) + "\n")
    try:
        if root is None:
            launch_game(args.peaceful)
        else:
            launch_game(args.peaceful, root=root)
    except RuntimeError as error:
        parser.exit(1, f"Could not start the game: {error}\n")


if __name__ == "__main__":
    main()
