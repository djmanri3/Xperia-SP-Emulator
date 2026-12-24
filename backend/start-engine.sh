#!/bin/sh
set -eu

export DISPLAY=:9
Xvfb "$DISPLAY" -screen 0 1100x1600x24 -nolisten tcp &
rm -f /ipc/engine.sock
python3 bridge.py &
python3 display.py &
python3 artwork.py &
exec python3 -m uvicorn worker:app --uds /ipc/engine.sock --no-access-log
