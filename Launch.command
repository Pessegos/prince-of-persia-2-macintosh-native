#!/bin/sh
# macOS: double-click in Finder to run Launch.sh in Terminal.
exec "$(dirname "$0")/Launch.sh" "$@"
