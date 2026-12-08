#!/bin/sh
# Copy the drivers, the games and main.py to the board's root, then restart it into main.py.
#   tools/deploy.sh                 # everything
#   tools/deploy.sh knife_edge      # drivers, main.py and just this game, which then starts at power-up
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
if [ $# -gt 0 ]; then             # start the (first) game named, not the one in the repo's main.py
    tmp=$(mktemp)
    sed "s/^GAME = .*/GAME = \"$1\"/" main.py > "$tmp"
    python3 tools/pyb.py put "$tmp" main.py
    rm -f "$tmp"
fi
python3 tools/pyb.py exec "import machine; machine.reset()" 5 >/dev/null 2>&1 || true
echo "board restarted"
