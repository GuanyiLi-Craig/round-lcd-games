#!/bin/sh
# Copy the drivers, the games and main.py to the board's root, then restart it into main.py.
#   tools/deploy.sh                 # everything
#   tools/deploy.sh gap_glider      # drivers, main.py and just this game
# Set PICO_PORT if the board isn't the first /dev/cu.usbmodem*.
set -e
cd "$(dirname "$0")/.."
if [ $# -gt 0 ]; then
    games=""
    for g in "$@"; do games="$games $(ls games/$g/*.py)"; done
else
    games=$(ls games/*/*.py)
fi
for f in lib/*.py $games main.py; do
    python3 tools/pyb.py put "$f" "$(basename "$f")"
done
python3 tools/pyb.py exec "import machine; machine.reset()" 5 >/dev/null 2>&1 || true
echo "board restarted"
