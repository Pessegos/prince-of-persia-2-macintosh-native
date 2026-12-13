#!/bin/sh
# Linux, Steam Deck (Desktop Mode) and macOS equivalent of Launch.cmd.
cd "$(dirname "$0")" || exit 1
# The game's libraries publish ready-made packages for Python 3.10 to 3.13
# (NEWEST_PYTHON in bootstrap.py). Keep the local environment when it was
# made with one of them; otherwise prefer one of them with Tk (bootstrap.py
# explains how to add Tk, and makes the environment again if it cannot work).
if [ -x .venv/bin/python ] &&
    .venv/bin/python -c 'import sys; sys.exit(not (3, 10) <= sys.version_info[:2] <= (3, 13))' 2>/dev/null; then
    exec .venv/bin/python bootstrap.py "$@"
fi
CANDIDATES="python3.13 python3.12 python3.11 python3.10 python3"
for check in 'import tkinter' 'pass'; do
    for candidate in $CANDIDATES; do
        if command -v "$candidate" >/dev/null 2>&1 &&
            "$candidate" -c "import sys; assert sys.version_info >= (3, 10); $check" 2>/dev/null; then
            exec "$candidate" bootstrap.py "$@"
        fi
    done
done
echo "Python 3.10 or newer is required (3.13 recommended)."
echo "Linux: install python3, python3-tk and python3-venv with your package manager."
echo "macOS: download Python from https://www.python.org/."
exit 1
