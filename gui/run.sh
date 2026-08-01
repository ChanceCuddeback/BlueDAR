#!/bin/bash
# Launcher used by the desktop autostart entry and by manual/SSH runs.
# Args are passed straight through to main.py, e.g. ./run.sh --mode release
cd "$(dirname "$0")"

# When launched from the desktop session (autostart) DISPLAY/XAUTHORITY are
# already set correctly. When launched from a bare SSH session they aren't,
# so fall back to the running X server on :0 and its current auth cookie.
if [ -z "$DISPLAY" ]; then
    export DISPLAY=:0
fi
if [ -z "$XAUTHORITY" ]; then
    export XAUTHORITY="$(ls -t /tmp/serverauth.* 2>/dev/null | head -1)"
fi

source .venv/bin/activate
exec python3 main.py "$@"
