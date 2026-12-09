"""Prepare a local Python environment and launch the port."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


PROJECT = Path(__file__).resolve().parent
DEPENDENCY_CHECK = (
    "from importlib.metadata import version; from PIL import Image; import tkinter; "
    "import pygame.mixer, mido, numpy; "
    "v=tuple(int(p) for p in version('Pillow').split('.')[:2]); "
    "assert (10, 4) <= v < (13, 0); assert hasattr(Image, 'Resampling')"
)
# pygame 2.6.1 publishes wheels for CPython 3.10-3.13 only; elsewhere pip
# would try (and usually fail) to compile it.
NEWEST_PYTHON = (3, 13)


def venv_python(project):
    """The interpreter inside `project`/.venv on this operating system."""
    if sys.platform == "win32":
        return Path(project) / ".venv" / "Scripts" / "python.exe"
    return Path(project) / ".venv" / "bin" / "python"


def tk_help():
    if sys.platform == "win32":
        return "Python needs Tcl/Tk support. Enable it in the Python installer."
    if sys.platform == "darwin":
        return ("Python needs Tk support. Install Python from https://www.python.org/ "
                "or run: brew install python-tk@3.13")
    return ("Python needs Tk support. Install it with your package manager, for example: "
            "sudo apt install python3-tk python3-venv (Debian/Ubuntu), "
            "sudo dnf install python3-tkinter (Fedora) or sudo pacman -S tk (Arch).")


def renderer_ready(project):
    """The MIDI renderer is only needed to import the game files."""
    if sys.platform == "win32" or os.environ.get("POP2_SMSSYNTH") or shutil.which("smssynth"):
        return True
    return (Path(project) / "vendor" / "smssynth" / "smssynth").is_file()


def prepare_renderer(project):
    """Away from Windows, build the MIDI renderer once from upstream source."""
    project = Path(project)
    if renderer_ready(project) or (project / "assets" / "audio" / "manifest.json").is_file():
        return True
    script = project / "tools" / "build_smssynth.sh"
    if all(shutil.which(tool) for tool in ("git", "cmake", "c++")):
        print("Building the MIDI renderer from source (one time, a few minutes)...", flush=True)
        if subprocess.run(["sh", str(script)], cwd=project).returncode == 0 and renderer_ready(project):
            return True
    print("The MIDI renderer (smssynth) is not installed, so the game files cannot be "
          f"imported yet. Install git, cmake and a C++ compiler, then run: sh {script}\n"
          "Ready-made Linux and macOS builds already include it.", flush=True)
    return False


def prepare_opl(project):
    """Away from Windows, build the OPL emulator for the DOS music once (a
    second with a C compiler). Optional: without it the Macintosh music plays."""
    project = Path(project)
    library = project / "vendor" / "nuked-opl3" / (
        "libpop2opl.dylib" if sys.platform == "darwin" else "libpop2opl.so")
    if sys.platform == "win32" or library.is_file() or not (shutil.which("cc") or os.environ.get("CC")):
        return library.is_file() or sys.platform == "win32"
    result = subprocess.run([sys.executable, "-m", "tools.build_opl"], cwd=project,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0 and library.is_file()


def prepare_environment(project):
    project = Path(project)
    python = venv_python(project)
    if not python.is_file():
        print("Preparing a local Python environment...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(project / ".venv")], check=True)
    result = subprocess.run(
        [str(python), "-c", DEPENDENCY_CHECK],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if result.returncode:
        print("Installing dependencies (internet access required)...", flush=True)
        subprocess.run(
            [str(python), "-m", "pip", "install", "-r", str(project / "requirements.txt")],
            check=True,
        )
    return python


def main(argv=None):
    if sys.version_info < (3, 10):
        print("Python 3.10 or newer is required. Download it from https://www.python.org/.")
        return 1
    if sys.version_info[:2] > NEWEST_PYTHON and not venv_python(PROJECT).is_file():
        print(f"Python {sys.version_info[0]}.{sys.version_info[1]} is newer than the game's "
              "libraries support; use Python 3.10 to 3.13 if the installation fails.", flush=True)
    try:
        import tkinter  # noqa: F401
    except ImportError:
        print(tk_help())
        return 1
    try:
        python = prepare_environment(PROJECT)
        prepare_renderer(PROJECT)
        prepare_opl(PROJECT)
        return subprocess.call(
            [str(python), str(PROJECT / "run_game.py"),
             *(sys.argv[1:] if argv is None else argv)],
            cwd=PROJECT,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Setup failed: {error}")
        print("Check internet access and that this folder is writable, then try again.")
        if sys.platform.startswith("linux"):
            print("On Debian/Ubuntu, creating the environment also needs: sudo apt install python3-venv")
        return 1


if __name__ == "__main__":
    sys.exit(main())
