# Round LCD games

Pocket games for the **Waveshare RP2040-Touch-LCD-1.28**, a 1.28-inch round screen with a motion
sensor. No buttons, no joystick: you play by tilting, turning and shaking the board. Written in
MicroPython.

## From box to playing

![Setting up the board with a MacBook and the Claude app](media/setup_with_mac.gif)

[Watch in full quality (MP4, 1 minute)](media/setup_with_mac.mp4)

### What you need

- A [Waveshare RP2040-Touch-LCD-1.28](https://www.waveshare.com/wiki/RP2040-Touch-LCD-1.28)
- A USB-C cable that carries data (many only charge)
- A MacBook with the [Claude desktop app](https://code.claude.com/docs/en/desktop-quickstart)
  and a paid Claude plan

### Set it up

1. Plug the board into your MacBook.
2. In the Claude app, click the **Code** tab (the Chat tab can't reach the board). Choose
   **Local**, then **Open folder…** and make a new empty folder, such as `games`.
3. Paste this prompt:

   ```text
   Clone https://github.com/GuanyiLi-Craig/round-lcd-games here, then follow .claude/skills/setup-board/SKILL.md in it to set up my Waveshare RP2040-Touch-LCD-1.28, which is plugged into this Mac. Deploy the games, start Knife Edge, and tell me how to play.
   ```

4. If Claude asks before running a command, allow it.
5. **New board only:** say yes to the MicroPython download, then hold **BOOT**, press and release
   **RESET**, and let go of BOOT.
6. Claude shows a test screen and asks whether you see coloured rings and HELLO. Then the game
   starts.

To start with Gap Glider, change the game's name in the prompt.

## The games

### Knife Edge

Fly a jet down the inside of a spaceship. Turn the board like a steering wheel so the wings fit
through the slot in each blast door. Faster every 10 doors; from level 3 the slots spin.

![Knife Edge](games/knife_edge/media/knife_edge_promo.gif)

[Video (MP4, 40 s)](games/knife_edge/media/knife_edge_promo.mp4) ·
[How to play and how it works](games/knife_edge/)

### Gap Glider

Tilt to fly a bird through the gaps: tip the top edge up to climb, down to dive. Faster every 15
points, with tighter gaps.

![Gap Glider](games/gap_glider/media/gap_glider_promo.gif)

[Video (MP4, 36 s)](games/gap_glider/media/gap_glider_promo.mp4) ·
[How to play and how it works](games/gap_glider/)

### In both

- Hold the board how you like during the 3-2-1 countdown: that becomes level.
- After a crash, shake it hard (3 strong strokes) to play again. RESET also restarts.
- Left still on the score screen, it dims after 20 s and turns the screen off after 60 s. Pick it
  up to wake it.
- Best scores are saved on the board.

## Switching games and doing it by hand

In a clone of this repo you can simply ask Claude: "switch to Gap Glider" or "set up my board".

Without Claude (macOS or Linux, with `python3`):

1. If the board doesn't run MicroPython yet, download the Raspberry Pi Pico build (tested:
   [v1.29.0](https://micropython.org/download/RPI_PICO/)), hold BOOT, press RESET, let go of BOOT,
   and copy the `.uf2` file to the RPI-RP2 drive.
2. Copy the games over, either all of them (starts the one named in `main.py`):

   ```bash
   tools/deploy.sh
   ```

   or just one, which then starts:

   ```bash
   tools/deploy.sh knife_edge
   ```

3. Check the screen and motion sensor:

   ```bash
   python3 tools/pyb.py run tools/check_board.py 40
   ```

Set `PICO_PORT` if the board isn't the first `/dev/cu.usbmodem*` or `/dev/ttyACM*`. On Windows,
use `mpremote` (see [the setup skill](.claude/skills/setup-board/SKILL.md)).

If a game stops with a **GAME ERROR** screen, it restarts by itself and the details are in
`error_log.txt` on the board.

## Make your own game

With Claude, open the repo and describe the game. The
[tilt-game skill](.claude/skills/round-lcd-tilt-game/SKILL.md) tells it how to build one, and
[motion filtering](.claude/skills/round-lcd-tilt-game/references/motion-filtering.md) explains how
to turn the noisy sensor readings into steering that feels right.

The essentials:

- Put it in `games/<name>/<name>.py` with a `main()`; don't start playing on import.
- Draw into the shared frame buffer (`from screen import lcd, buf, fb`) and send it with
  `lcd.show(buf)`. Colours come from `gc9a01.rgb(r, g, b)`. Only a circle of radius 120 shows.
- Touch doesn't work on this screen: use tilt and shakes.
- Memory is tight and there's no hardware floating point. See [CLAUDE.md](CLAUDE.md) for the rules
  learned the hard way.

## What's in the repo

| Path | What |
|---|---|
| `games/<name>/` | one folder per game, with its README |
| `lib/` | display and motion sensor drivers, and the shared frame buffer (`screen.py`) |
| `main.py` | runs at power-up and starts the game named in `GAME` |
| `tools/pyb.py` | runs code and copies files over USB (standard library only) |
| `tools/deploy.sh` | copies everything to the board and restarts it |
| `tools/check_board.py` | test screen, sensor readings and installed games |
| `tools/screenshot.py` | saves what the board has drawn as a PNG |
| `tools/sim/` | runs a game on a computer with a fake screen and sensor |
| `tools/promo/` | makes the videos |
| `.claude/skills/` | instructions Claude follows for setup and for building games |

### Screenshots and videos

These need [uv](https://docs.astral.sh/uv/). To save a screenshot from the board:

```bash
uv run --no-project --with pillow python tools/screenshot.py gap_glider "draw_scene(0, 0, []); draw_bird(0, 0); hud(7, 0, 1)" hud.png
```

The videos are made on a computer: the real game code runs in the simulator, an autopilot moves
the board, and drawn hands move with it.

```bash
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/knife_edge_promo.py
```

```bash
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/gap_glider_promo.py
```

```bash
uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python tools/promo/setup_video.py
```

## Board notes

- Pins, from Waveshare's schematic: LCD DC GP8, CS GP9, CLK GP10, MOSI GP11, SDO GP12, RST GP13,
  backlight GP25; motion sensor and touch on I2C1 SDA GP6 / SCL GP7; touch INT GP21, RST GP22;
  battery ADC GP29.
- **GP12 (the panel's SDO line) must be driven high.** Left at the power-on pull-down, the panel
  ignores its setup and stays black after a cold boot. The driver does this.
- MicroPython 1.29 caps SPI at 24 MHz; the driver switches the SPI clock source to get 62.5 MHz.
  `GC9A01(fast_spi=False)` skips that.
- A soft reset doesn't reset pins or clocks, so check display changes with a real power cycle.
- Sensor axes: screen-up is the sensor's -X, screen-right -Y, out of the screen -Z. At rest this
  unit reads about 1.12 g and a few deg/s on the gyro, so the games measure both at start-up.

## License

[MIT](LICENSE)
