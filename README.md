# Round LCD games

Small MicroPython games for the Waveshare RP2040-Touch-LCD-1.28: a 240 x 240 round screen with a
6-axis motion sensor (QMI8658) on an RP2040. The games are played by tilting, turning and shaking
the board.

## Quick start: MacBook + Claude app

[![Watch: from box to playing (1 minute)](media/setup_with_mac.jpg)](media/setup_with_mac.mp4)

No Terminal needed.

1. Get a **Waveshare RP2040-Touch-LCD-1.28** and a USB-C cable that carries data (not charge-only).
2. Plug the board into your MacBook.
3. Install the [Claude desktop app](https://code.claude.com/docs/en/desktop-quickstart) and sign
   in. Click the **Code** tab (it needs a paid Claude plan; the Chat tab can't reach the board),
   choose **Local**, then **Open folder…** and make a new empty folder, such as `games`.
4. Paste this prompt:

```text
Clone https://github.com/GuanyiLi-Craig/round-lcd-games here, then follow .claude/skills/setup-board/SKILL.md in it to set up my Waveshare RP2040-Touch-LCD-1.28, which is plugged into this Mac. Deploy the games, start Knife Edge, and tell me how to play.
```

5. If Claude asks before running a command, allow it. On a new board it also asks to download MicroPython, then
   asks you to hold **BOOT**, press and release **RESET**, and let go of BOOT. At the end it asks
   whether the screen shows coloured rings and HELLO, then Knife Edge starts.

To play Gap Glider first, change the game's name in the prompt.

## Games

![Knife Edge promo](games/knife_edge/media/knife_edge_promo.gif)

![Gap Glider promo](games/gap_glider/media/gap_glider_promo.gif)

Full promo videos: [Knife Edge (MP4, 40 s)](games/knife_edge/media/knife_edge_promo.mp4) ·
[Gap Glider (MP4, 36 s)](games/gap_glider/media/gap_glider_promo.mp4)

| Game | How to play |
|---|---|
| [Gap Glider](games/gap_glider/) | Tilt to fly a bird through the gaps; it speeds up every 15 points. |
| [Knife Edge](games/knife_edge/) | Turn the board like a wheel to fly a jet through the slots in a spaceship's blast doors. |

## Set up in an existing clone

Open the folder in [Claude Code](https://claude.com/claude-code), plug in the board and ask
"set up my board". The `setup-board` skill (`.claude/skills/setup-board/`) finds the board,
flashes MicroPython if needed, copies the games, checks the screen and motion sensor with
`tools/check_board.py`, and starts a game.

By hand:

1. Flash MicroPython for the plain Raspberry Pi Pico (tested with v1.29.0, `RPI_PICO-20260824-v1.29.0.uf2`):
   hold BOOT, press RESET, and copy the `.uf2` to the RPI-RP2 drive.
2. With the board on USB, copy everything over and restart it:

```bash
tools/deploy.sh
```

`main.py` starts the game named in `GAME`. `tools/deploy.sh knife_edge` copies only that game (plus
the drivers and `main.py`) and makes it the one that starts. Set `PICO_PORT` if the board isn't the first `/dev/cu.usbmodem*`.

## Layout

| Path | What |
|---|---|
| `main.py` | runs at power-up: starts the game named in `GAME` |
| `games/<name>/*.py` | one game per folder (`<name>.py`, plus any helper files); copied to the board's root |
| `lib/gc9a01.py` | display driver (GC9A01, SPI1 at 62.5 MHz) |
| `lib/qmi8658.py` | motion sensor driver (I2C1, address 0x6B) |
| `lib/screen.py` | the display and the one 115 KB frame buffer, allocated before a game loads |
| `tools/pyb.py` | runs code and copies files over USB (MicroPython raw REPL, standard library only) |
| `tools/deploy.sh` | copies drivers, games and `main.py` to the board, then restarts it |
| `tools/check_board.py` | runs on the board: test screen, motion sensor readings, installed games |
| `tools/screenshot.py` | draws a frame on the board and saves its frame buffer as a PNG |
| `tools/sim/` | runs a game on a computer: fake display, motion sensor and clock (needs numpy) |
| `tools/promo/` | makes a promo video from a simulated game |

## Adding a game

Claude Code users: the project skill in `.claude/skills/round-lcd-tilt-game/` covers all of this,
plus how to filter the motion sensor's noisy data for steering
([motion-filtering.md](.claude/skills/round-lcd-tilt-game/references/motion-filtering.md)).


- Make `games/<name>/<name>.py` with a `main()` that runs the game. Don't start playing on import:
  `main.py` calls `main()`, and `tools/screenshot.py` imports the module to draw single frames.
- Draw into the shared frame buffer (`from screen import lcd, buf, fb`) and send it with `lcd.show(buf)`.
  Colours come from `gc9a01.rgb(r, g, b)`. Only the circle of radius 120 is visible, so keep text
  inside it.
- `lcd.show(buf, between, rows=40)` calls `between()` while the frame goes out (about 30 ms), so
  the motion sensor can be read without waiting for the screen.
- The screen has no working touch; use tilt and shakes. Sensor axes on this board: screen-up is the
  sensor's -X, screen-right is -Y, out of the screen is -Z.
- This unit's sensor reads about 2.4 deg/s on the gyro when still and about 1.13 g at rest, so
  measure both at start-up (see `_rest()` in Gap Glider).
- Keep saved data in `<name>_best.txt` or similar, so games don't overwrite each other's files.
- Add a row to the Games table above.

Screenshots without a camera, for checking a layout:

```bash
uv run --no-project --with pillow python tools/screenshot.py gap_glider "draw_scene(0, 0, []); draw_bird(0, 0); hud(7, 0, 1)" hud.png
```

## Simulator and promo videos

`tools/sim/board.py` stands in for the board (framebuf, display, motion sensor, `machine`, viper
pointers and a virtual clock), so a game's files run unchanged in desktop Python and every frame
they send is recorded. `tools/sim/gap_glider_play.py` and `tools/sim/knife_edge_play.py` play
each game with an autopilot that tilts or turns the simulated board. The promo videos are made
from those runs; drawn hands hold the board and move it exactly as the autopilot does:

```bash
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/gap_glider_promo.py
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/knife_edge_promo.py
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/setup_video.py
```

The first two write `games/<name>/media/<name>_promo.mp4` (1920 x 1080) and the GIF above; the
third writes the setup video in `media/`. The simulator
draws shapes close to, but not pixel-exact with, MicroPython's framebuf.

## Board notes

- Pins, from Waveshare's schematic: LCD DC GP8, CS GP9, CLK GP10, MOSI GP11, SDO GP12, RST GP13,
  backlight GP25; motion sensor and touch on I2C1 SDA GP6 / SCL GP7; touch INT GP21, RST GP22;
  battery ADC GP29.
- **GP12 (the panel's SDO line) must be driven high.** Left at the power-on pull-down, the panel
  ignores its whole init and stays black after a cold boot (only the backlight glows). The driver
  does this.
- MicroPython 1.29 clocks the SPI block at 48 MHz, which caps SPI at 24 MHz. The driver switches it
  to the 125 MHz system clock to get 62.5 MHz. Pass `GC9A01(fast_spi=False)` to skip that.
- A soft reset doesn't reset pins or clocks, so check display changes with a real power cycle.
