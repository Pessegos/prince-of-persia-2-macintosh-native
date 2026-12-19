"""Prepare a local Python environment and launch the port."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


PROJECT = Path(__file__).resolve().parent
DEPENDENCY_CHECK = (
    "from importlib.metadata import version; from PIL import Image; import tkinter; "
    "import pygame.mixer, mido, numpy, moderngl, glcontext; "
    "v=tuple(int(p) for p in version('Pillow').split('.')[:2]); "
    "assert (10, 4) <= v < (13, 0); assert hasattr(Image, 'Resampling')"
)
# pygame 2.6.1 publishes wheels for CPython 3.10-3.13 only; elsewhere pip
# would try (and usually fail) to compile it. Launch.cmd and Launch.sh look
# for these versions first.
OLDEST_PYTHON = (3, 10)
NEWEST_PYTHON = (3, 13)


def venv_python(project):
    """The interpreter inside `project`/.venv on this operating system."""
    if sys.platform == "win32":
        return Path(project) / ".venv" / "Scripts" / "python.exe"
    return Path(project) / ".venv" / "bin" / "python"


def supported(version):
    """A Python the game's libraries publish ready-made packages for."""
    return OLDEST_PYTHON <= tuple(version[:2]) <= NEWEST_PYTHON


def environment_version(project):
    """(major, minor) of the Python that made `project`/.venv, read from its
    pyvenv.cfg; None when that is unknown."""
    try:
        config = (Path(project) / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    for line in config.splitlines():
        key, _, value = line.partition("=")
        if key.strip() in ("version", "version_info"):
            try:
                major, minor = value.strip().split(".")[:2]
                return int(major), int(minor)
            except ValueError:
                return None
    return None


def version_text(version):
    return ".".join(str(part) for part in version[:2])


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


def prepare_mt32(project):
    """Build Munt once for DOS music imports, even on an existing installation."""
    if sys.platform == "win32":
        return True
    from tools.build_mt32 import library_name

    project = Path(project)
    library = project / "vendor" / "munt" / library_name(sys.platform)
    if library.is_file():
        return True
    if not os.environ.get("CXX") and not shutil.which("c++"):
        return False
    print("Building the Roland MT-32 emulator (one time, about a minute)...", flush=True)
    try:
        result = subprocess.run([sys.executable, "-m", "tools.build_mt32"], cwd=project,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode == 0 and library.is_file():
            return True
    except OSError:
        pass
    print("Continuing without Roland MT-32 support. To see the build error, "
          "run .venv/bin/python -m tools.build_mt32.", flush=True)
    return False


def prepare_environment(project):
    project = Path(project)
    python = venv_python(project)
    ready = python.is_file() and subprocess.run(
        [str(python), "-c", DEPENDENCY_CHECK],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0
    made_with = environment_version(project)
    if (python.is_file() and not ready and made_with and not supported(made_with)
            and supported(sys.version_info)
            and Path(sys.prefix).resolve() != (project / ".venv").resolve()):
        # Made by a Python too new for the libraries (Launch.cmd once took
        # the newest), so they never installed: made again with this one.
        print(f"Preparing the local Python environment again with Python "
              f"{version_text(sys.version_info)}...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", "--clear", str(project / ".venv")], check=True)
    if not python.is_file():
        print("Preparing a local Python environment...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(project / ".venv")], check=True)
    if not ready:
        print("Installing dependencies (internet access required)...", flush=True)
        subprocess.run(
            [str(python), "-m", "pip", "install", "-r", str(project / "requirements.txt")],
            check=True,
        )
    return python


def main(argv=None):
    if sys.version_info < OLDEST_PYTHON:
        print("Python 3.10 or newer is required. Download it from https://www.python.org/.")
        return 1
    if sys.version_info[:2] > NEWEST_PYTHON and not venv_python(PROJECT).is_file():
        print(f"Python {version_text(sys.version_info)} is newer than the game's "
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
        prepare_mt32(PROJECT)
        return subprocess.call(
            [str(python), str(PROJECT / "run_game.py"),
             *(sys.argv[1:] if argv is None else argv)],
            cwd=PROJECT,
        )
    except (OSError, subprocess.CalledProcessError) as error:
        print(f"Setup failed: {error}")
        made_with = environment_version(PROJECT) or sys.version_info
        if not supported(made_with):
            print(f"The game's libraries have no ready-made packages for Python "
                  f"{version_text(made_with)}. Install Python {version_text(NEWEST_PYTHON)} "
                  "from https://www.python.org/, then launch again.")
        else:
            print("Check internet access and that this folder is writable, then try again.")
        if sys.platform.startswith("linux"):
            print("On Debian/Ubuntu, creating the environment also needs: sudo apt install python3-venv")
        return 1


if __name__ == "__main__":
    sys.exit(main())
