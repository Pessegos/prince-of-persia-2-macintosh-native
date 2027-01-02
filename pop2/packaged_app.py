"""Portable executable dispatch and diagnostics (no gameplay rule changes)."""

import json
from pathlib import Path
import sys


def smoke_clip(directory, *, imported):
    """Encode two synthetic frames and a click using only the packaged helper."""
    from dataclasses import replace
    import subprocess

    from pop2.child_process import SINGLE_THREAD_BLAS, worker_command, worker_environment
    from pop2.clip_audio import SAMPLES
    from pop2.clip_mp4 import encode
    from pop2.clip_profiles import cpu_profiles
    from pop2.clip_settings import Settings
    from pop2.clip_video import encoder
    from pop2.paths import CODE_DIR

    binary = encoder()
    if not binary or Path(binary).parent != CODE_DIR / 'vendor/ffmpeg':
        raise RuntimeError('The packaged clip encoder is unavailable')
    request = json.dumps(dict(op='check', imported=imported)) + '\n'
    child = subprocess.run(worker_command('pop2.clip_worker'), cwd=CODE_DIR, timeout=30,
                           input=request.encode('ascii'), capture_output=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                           env={**worker_environment(), **SINGLE_THREAD_BLAS, 'PYGAME_HIDE_SUPPORT_PROMPT': '1'})
    expected = 'Projection' if imported else 'ReplayPictures'
    reports = [json.loads(line[6:]) for line in child.stdout.splitlines() if line.startswith(b'video ')]
    if child.returncode or not any(r.get('painter') == expected and r.get('tk') for r in reports):
        error = child.stderr.decode('utf-8', 'replace')[-2000:]
        raise RuntimeError(f'The video worker cannot load {expected} or communicate with the game. {error}')
    sound = b'\x00\x40' * 16 + bytes(6 * SAMPLES * 4 - 32)
    frames = [(bytes(colour) * 512 * 384, 6, (sound, sound)) for colour in ((120, 0, 0), (0, 215, 255))]
    settings = Settings(scale=2, tracks=('effects', 'mac'))
    report = {}
    profiles = ('videotoolbox', 'vp9') if sys.platform == 'darwin' else cpu_profiles()
    for profile in profiles:
        path = Path(directory) / f'{profile}.mp4'
        if not encode(binary, path, settings, profile, (12, 2, 6), frames):
            if profile == 'vp9':
                raise RuntimeError('Portable MP4 encoding failed')
            report[profile] = 'unavailable'
            continue
        data = path.read_bytes()
        codecs = (b'vp09', b'Opus') if profile == 'vp9' else (b'avc1', b'mp4a')
        if (data[4:8] != b'ftyp' or data.count(b'\xa9nam') < 2
                or not all(tag in data for tag in (b'moov', b'mdat', *codecs))):
            raise RuntimeError(f'Incomplete {profile} MP4')
        report[profile] = len(data)
    # Check the final-size filter pipe even on builders without OpenGL.
    # The bundled VP9 encoder must accept strict 4:4:4 as well as 4:2:0.
    pixels = 1024 * 768
    for packing, quality in (('I420', 'High'), ('I444', 'Maximum')):
        options = replace(settings, filter='crt_mac', quality=quality)
        path = Path(directory) / f'{packing}.mp4'
        chroma = pixels if packing == 'I444' else pixels // 4
        planes = [(bytes([y]) * pixels + bytes([u]) * chroma + bytes([v]) * chroma, 6, (sound, sound))
                  for y, u, v in ((40, 100, 140), (150, 128, 112))]
        if not encode(binary, path, options, 'vp9', (12, 2, 6), planes, full_colour=packing == 'I444'):
            raise RuntimeError(f'Portable MP4 encoding failed for {packing}')
        report[packing] = path.stat().st_size
    return report


def smoke_test():
    """Exercise bundled libraries/support art, then gameplay when imported."""
    from tempfile import TemporaryDirectory
    import tkinter as tk
    from PIL import Image
    from pop2.career_store import Batch, write_batch
    from pop2.paths import PORTABLE, PROJECT_DIR
    from pop2.app_window import ICON_DIR
    import run_game

    errors = run_game.dependency_errors()
    if errors:
        raise RuntimeError('\n'.join(errors))
    missing = run_game.missing_assets()
    with TemporaryDirectory() as folder:
        clip = smoke_clip(folder, imported=not missing)
        batch = Batch()
        batch.add('campaign', 1, 'ticks', 5)
        if not write_batch(Path(folder) / 'career.sqlite3', batch):
            raise RuntimeError('Bundled career storage is unavailable')
    support = Path(__file__).parent
    for name in ('cavern_retouch.png', 'desert_retouch.png', 'save_quill.png', 'screenshot_lava.png'):
        with Image.open(support / name) as image:
            image.load()
    for name in ('cavern_retouch.json', 'desert_retouch.json', 'lava_recess.json'):
        json.loads((support / name).read_text())
    if not (ICON_DIR / 'prince.ico').is_file() or not (ICON_DIR / 'prince.png').is_file():
        raise RuntimeError('Bundled application icon is missing')
    root = tk.Tk()
    root.withdraw()
    levels = []
    audio = None
    try:
        from pop2.launcher.app import Launcher
        from pop2.controls_page import lock_lights
        from pop2.display_refresh import window_refresh_rate

        desktop = dict(refresh_hz=window_refresh_rate(root), lock_indicators=lock_lights() is not None)
        if sys.platform == 'darwin':
            from pop2.mac_keyboard import shortcut_letter
            desktop['option_shortcuts'] = any(shortcut_letter(v) for v in range(51))

        launcher = Launcher(PROJECT_DIR, missing, root=root)
        if missing:
            try:
                # Check the frozen SDL decoder and the packaged pair
                # before importing anything from the game disk.
                bed = launcher.bed
                if bed.loading is not None:
                    bed.loading.result(timeout=10)
                bed.start = 0
                bed.paint(False)
                if (not all(c is not None and c.get_busy() for c in (bed.channel, bed.day_channel))
                        or bed.clip.get_length() != 108):
                    raise RuntimeError('Fresh launcher could not play both music mixes')
            finally:
                launcher.quit()
                launcher.run()
                root = None
            if launcher.page != 'setup':
                raise RuntimeError('Fresh launcher did not offer import')
        else:
            window_id = root.winfo_id()
            root.after_idle(launcher.action, 'play')
            timeout = root.after(10000, launcher.quit)
            if launcher.run() is not root:
                raise RuntimeError('Play Game did not transfer its window')
            root.after_cancel(timeout)
        if not missing:
            from pop2.audio import AudioEngine
            from pop2.scene_prototype import ScenePrototype
            audio = AudioEngine()
            scene = ScenePrototype(peaceful=True, audio=audio, with_intro=True, root=root)
            root.after(300, root.quit)
            root.mainloop()
            if scene.native_viewport.getbbox() is None:
                raise RuntimeError('Initial scene is blank')
            from pop2.caverns import scenery_available

            last = 15 if scenery_available(14) else 14
            for number in range(1, last):
                scene.load_level(number)
                scene.render()
                if scene.native_viewport.getbbox() is None:
                    raise RuntimeError(f'Level {number} is blank')
                levels.append(number)
            # The hidden smoke run must never advertise a game on Discord.
            scene.discord_presence = 'off'
            root.after(0, scene.exit_game)
            scene.run_from_launcher()
            audio.close()
            audio = None
            if scene.presence.scene is not None or scene.career is not None:
                raise RuntimeError('Game session still active on return to launcher')
            if root.winfo_id() != window_id or root.winfo_children():
                raise RuntimeError('Game did not release its launcher window')
            harbour = Launcher(PROJECT_DIR, root=root, returning=True)
            root.after(1100, harbour.quit)
            harbour.run()
            root = None  # Quitting the launcher owns final destruction.
            if harbour.page != 'home' or harbour.desk.motion:
                raise RuntimeError('Game did not return to the launcher')
    finally:
        if audio is not None:
            audio.close()
        if root is not None:
            root.destroy()
    print(json.dumps(dict(dependencies=True, support_art=True, tk=True, levels=levels, mp4=clip,
                          launcher='import' if missing else 'play-and-return',
                          project=str(PROJECT_DIR), portable=PORTABLE, desktop=desktop)), flush=True)


def smoke_launcher_entry():
    """Exercise the persistent program even on a machine without game files."""
    import os

    from pop2.app_window import create_root
    from pop2.launcher.app import Launcher
    from pop2.launcher.harbour import HALF_TURN, TICK
    from pop2.paths import PORTABLE, PROJECT_DIR
    from pop2.preferences import load_preferences

    expected = os.environ.get('POP2_SMOKE_PORTABLE_ROOT')
    if not os.environ.get('POP2_USER_DATA') and not (PORTABLE and expected and PROJECT_DIR.samefile(expected)):
        raise RuntimeError('Test the launcher with a temporary POP2_USER_DATA directory')
    root = create_root()
    root.withdraw()
    launcher = Launcher(PROJECT_DIR, root=root, returning=True)
    initial = launcher.desk.orbit.night
    close = '::tk::mac::Quit' if root.tk.call('tk', 'windowingsystem') == 'aqua' else launcher.close_command
    root.after(1100, launcher.action, 'theme')
    root.after(1900 + round(HALF_TURN * TICK * 1000), root.tk.call, close)
    launcher.run()
    theme = 'day' if initial else 'night'
    if (launcher.page != 'home' or launcher.desk.motion or launcher.desk.orbit.night == initial
            or load_preferences().launcher_theme != theme or not launcher.bed.available
            or launcher.desk.slot != (0 if initial else HALF_TURN)
            or launcher.bed.daylight != float(initial)):
        raise RuntimeError('Persistent launcher failed to return or change theme')
    print(json.dumps(dict(page=launcher.page, theme=theme, project=str(PROJECT_DIR))), flush=True)


def smoke_launcher_import(image):
    """Cancel during scenery recovery, then use the same window and image."""
    import tkinter as tk
    from time import monotonic
    from pop2.launcher.app import Launcher
    from pop2.paths import PROJECT_DIR
    from pop2.preferences import load_preferences

    root = tk.Tk()
    root.withdraw()
    launcher = Launcher(PROJECT_DIR, ['Prince.rsrc'], root=root)
    previous = load_preferences().game_image
    started = monotonic()
    launcher.start(Path(image))
    task = launcher.task
    cancelled = False
    times = {}

    def watch():
        nonlocal cancelled, started, task
        if launcher.page == 'error' or monotonic() - started > 420:
            launcher.quit()
            return
        if not cancelled and launcher.stages.get('scenery', (0,))[0]:
            launcher.action('stop')
            cancelled = True
        if not launcher.task and launcher.page == 'setup':
            if (not cancelled or times or task.process is not None
                    or any((PROJECT_DIR / 'assets').iterdir())
                    or load_preferences().game_image != previous
                    or launcher.offered != Path(image) or launcher.desk.default != 'use'):
                launcher.quit()
                return
            times['cancel'] = round(monotonic() - started, 2)
            started = monotonic()
            launcher.action('use')
            task = launcher.task
        if not launcher.task and launcher.page == 'home':
            launcher.quit()
        else:
            root.after(50, watch)

    root.after(50, watch)
    launcher.run()
    if 'cancel' not in times:
        raise RuntimeError(f'Frozen launcher did not cancel cleanly: {launcher.status}')
    if (not task or task.process is not None or not launcher.completed or launcher.page != 'home'
            or load_preferences().game_image != str(Path(image).resolve())):
        raise RuntimeError(f'Frozen launcher import failed: {launcher.status}')
    times['complete'] = round(monotonic() - started, 2)
    print(json.dumps(dict(import_seconds=times)), flush=True)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    # The Finder companion passes this flag. The other desktops use the
    # program's filename. Neither should turn helper commands into UI launches.
    launcher = Path(sys.executable).stem.casefold() == 'pop2 launcher'
    if argv[:1] == ['--launcher']:
        launcher = True
        argv = argv[1:]
    if argv == ['--export-video']:
        if sys.stdin is None or sys.stdout is None:
            return
        try:
            from pop2.clip_worker import main as export

            export()
        except Exception:
            # A PyInstaller error dialog can leave the queue waiting forever.
            # The game detects a closed pipe and the package test reads stderr.
            if sys.stderr is not None:
                import traceback

                traceback.print_exc()
            raise SystemExit(1) from None
        return
    from pop2.paths import OUTPUT_DIR

    if getattr(sys, 'frozen', False) and sys.platform == 'darwin':
        # A regular installation uses Application Support. Portable games
        # keep diagnostics beside the two apps, outside both signed bundles.
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    # Windowed builds have no stdio. Keep actual diagnostics beside the game.
    if sys.stdout is None or sys.stderr is None:
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        stream = (OUTPUT_DIR / 'game.log').open('a', encoding='utf-8', buffering=1)
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream
    else:
        sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

    if argv[:1] in (['--import-assets'], ['--check-assets'], ['--warm-map-cache'], ['--prepare-dos-music'], ['--smoke-pool'],
                    ['--smoke-native']):
        if getattr(sys, 'frozen', False) and sys.platform == 'win32':
            import subprocess
            from pop2.child_process import runtime_command, worker_environment

            subprocess.run(runtime_command(*argv), env=worker_environment(), check=True,
                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        else:
            from pop2.worker_app import main as worker

            worker(argv)
    elif argv[:1] == ['--prepare']:
        # A launcher's windowless import (pop2.prepare_game); without it the
        # game starts and offers its own game-files window as before.
        from pop2.prepare_game import prepare

        code = prepare(argv[1:])
        if code:
            raise SystemExit(code)
    elif argv == ['--smoke-shaders']:
        from pop2.slang.smoke import smoke_shaders

        print(json.dumps(smoke_shaders()), flush=True)
    elif argv == ['--smoke-test']:
        smoke_test()
    elif launcher and argv == ['--smoke-launcher']:
        smoke_launcher_entry()
    elif len(argv) == 2 and argv[0] == '--smoke-import':
        smoke_launcher_import(argv[1])
    else:
        import run_game
        if launcher and '--launcher' not in argv:
            argv = ['--launcher', *argv]
        try:
            run_game.main(argv)
        except (Exception, SystemExit) as error:
            if isinstance(error, SystemExit) and not error.code:
                return
            import traceback
            traceback.print_exc()
            if Path(sys.executable).stem.casefold() in ('pop2mac', 'pop2 launcher') and sys.platform == 'win32':
                import ctypes
                ctypes.windll.user32.MessageBoxW(None, f'{error}\n\nDetails: {OUTPUT_DIR / "game.log"}',
                                                'Prince of Persia 2', 0x10)
            raise
