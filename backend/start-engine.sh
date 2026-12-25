#!/bin/sh
set -eu

if [ "${1:-}" != display-ready ]; then exec python3 graphics.py; fi
rm -f /ipc/engine.sock
python3 bridge.py &
python3 display.py &
python3 artwork.py &
exec python3 -m uvicorn worker:app --uds /ipc/engine.sock --no-access-log
