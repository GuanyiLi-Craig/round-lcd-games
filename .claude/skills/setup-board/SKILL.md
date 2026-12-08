---
name: setup-board
description: First-time setup for someone who just bought a Waveshare RP2040-Touch-LCD-1.28 and cloned this repo - find the board over USB, flash MicroPython if it isn't there, copy the drivers and games, pick the game that starts at power-up, check the screen and motion sensor, and explain how to play. Use when the user says they're new, just got the board, wants to "set up", "install", "flash", "get it running", "play", switch games, or when the board isn't found or shows a black screen.
---

# Set up the board and start playing

Goal: from "I plugged it in" to playing, with the user doing as little as possible. The only
steps that need their hands are pressing buttons on the board (once, to flash MicroPython) and
looking at the screen. Do everything else yourself, one step at a time, and say in a line what
you're doing. Don't ask the user to type commands.

Work from the repo root. Commands below are for macOS and Linux; for Windows see the end.

## 0. A brand-new Mac

Cloning and the tools need `git` and `python3`. Check with `git --version; python3 --version`.
If either is missing, run `xcode-select --install` and ask the user to click **Install** in the
window macOS opens (a few minutes), then carry on. Nothing else needs installing.

## 1. Find the board

```bash
ls /dev/cu.usbmodem* /dev/ttyACM* 2>/dev/null          # serial port: MicroPython (or other firmware) is running
ls -d /Volumes/RPI-RP2 /media/*/RPI-RP2 /run/media/*/RPI-RP2 2>/dev/null   # USB drive: the board is in BOOTSEL mode
```

- **A serial port** → go to step 2.
- **An RPI-RP2 drive** → it's waiting for firmware: go to step 3.
- **Neither** → ask the user to check the cable is a data cable (many USB-C cables only charge)
  and plug it straight into the computer, not a hub. A new board from Waveshare usually runs a
  demo that shows on screen but has no serial port: that also means step 3.
- **Linux, port exists but "permission denied"** → the user must run
  `sudo usermod -aG dialout $USER` and log out and in (tell them; it needs their password).

If there are several ports, try each with `PICO_PORT=<port>` in front of the commands below.

## 2. Is it running MicroPython?

```bash
python3 tools/pyb.py exec "import sys; print(sys.implementation)" 10
```

- Prints `(name='micropython', version=(1, 29, ...` (or newer) → skip to step 4.
- Times out or prints garbage → it's other firmware (Waveshare's demo or something else): step 3.
- "Resource busy" → another program has the port open (Thonny, a serial monitor, an IDE plugin).
  Ask the user to close it.

## 3. Flash MicroPython (the one manual step)

1. Tell the user what you're about to download and get a yes: MicroPython v1.29.0 for the
   Raspberry Pi Pico, about 650 KB, from micropython.org (the RP2040 on this board is the same
   chip as the Pico, and that build is the one this repo is tested on):
   `https://micropython.org/resources/firmware/RPI_PICO-20260824-v1.29.0.uf2`
2. Download it into a new empty folder outside the repo, e.g.
   `mkdir -p /tmp/rp2-firmware && curl -fL -o /tmp/rp2-firmware/micropython.uf2 <url>`.
   Check the file is over 500 KB.
3. Ask the user to put the board in BOOTSEL mode: **hold the BOOT button, press and release
   RESET, then let go of BOOT.** (Both buttons are on the back edge of the board.) A drive
   called RPI-RP2 appears. Wait for it by checking every couple of seconds (up to a minute)
   with the `ls -d ...RPI-RP2` line from step 1.
   - The factory demo firmware may ignore a software reset into BOOTSEL; the buttons always work.
4. Copy the firmware onto the drive: `cp /tmp/rp2-firmware/micropython.uf2 /Volumes/RPI-RP2/`
   (or the Linux mount point). The drive disappears and the board restarts into MicroPython. An
   "ejected improperly" warning on macOS is normal.
5. Wait a few seconds, then repeat steps 1 and 2: a serial port must appear and answer.

## 4. Copy the drivers and games, choose the game

```bash
tools/deploy.sh            # drivers, every game in games/, and main.py; then restarts the board
```

The game that starts at power-up is `GAME` in `main.py` (`gap_glider` by default). If the user
named a game, use it; otherwise list the games from the table in `README.md` with one line each
and ask. To start a different one, name it (this deploys it and makes it the one that starts):

```bash
tools/deploy.sh knife_edge
```

## 5. Check everything works

```bash
python3 tools/pyb.py run tools/check_board.py 40
```

It draws a test screen and prints the firmware, the motion sensor's readings, the games on the
board and which one starts. It ends with `RESULT: OK` or `RESULT: FAIL ...`.

- Ask the user one question: "Do you see coloured rings and HELLO on the screen?"
- **Screen black but the backlight glows** → the panel ignored its setup: the driver in `lib/`
  must hold GP12 high. Make sure `lib/gc9a01.py` from this repo is the one on the board (deploy
  again), then ask the user to unplug and replug the board (a real power cycle; a soft reset
  doesn't reset the pins).
- **Motion sensor FAIL / not found** → wrong board variant (this repo is for the
  RP2040-Touch-LCD-1.28, which has the QMI8658 at I2C address 0x6B on GP6/GP7).
- **Gravity far from 1 g, or a big gyro offset while still** → ask the user to lay the board
  flat and still and run the check again before suspecting the hardware. Offsets of a few
  deg/s and 1.0-1.15 g are normal for this sensor; the games measure and correct them.

Then restart into the game (`machine.reset()` as above, or ask the user to press RESET).

## 6. Teach the user to play

Keep it to a few lines for the game they picked, from its README in `games/<name>/`:
- Hold the board the way it's comfortable during the 3-2-1 countdown; that becomes "level".
- Gap Glider: tip the top edge up to climb, down to dive. Knife Edge: hold it up facing you and
  turn it like a steering wheel to line the wings up with the slot.
- After a crash, shake it hard (3 strong strokes) for the next round. RESET also restarts.
- Left still on the score screen it dims after 20 s and goes into power-saving mode after 60 s
  (screen off). Picking it up wakes it.
- Power: any USB port or a USB power bank. The board has a battery connector too.

## Windows

`tools/pyb.py` and `tools/deploy.sh` need macOS or Linux (or WSL with USB passthrough). On
plain Windows use mpremote (the official MicroPython tool) through uv; the board is a COM port:

```bash
uv run --with mpremote mpremote devs                                   # find the COM port
uv run --with mpremote mpremote connect COM5 cp lib/gc9a01.py lib/qmi8658.py lib/screen.py games/gap_glider/gap_glider.py games/knife_edge/knife_edge.py games/knife_edge/knife_edge_scene.py main.py :
uv run --with mpremote mpremote connect COM5 run tools/check_board.py
uv run --with mpremote mpremote connect COM5 reset
```

The RPI-RP2 drive in step 3 shows up as a normal drive letter; copy the .uf2 onto it.

## Done when

- `RESULT: OK` from the check, the user confirmed the test screen, the board restarted into the
  chosen game, and the user knows how to play and how to restart. Tell them which game starts at
  power-up and that you can switch it or add more games later.
