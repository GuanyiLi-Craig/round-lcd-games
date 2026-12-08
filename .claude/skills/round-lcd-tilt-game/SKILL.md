---
name: round-lcd-tilt-game
description: Build a new motion-controlled game for the Waveshare RP2040-Touch-LCD-1.28 (240x240 round GC9A01 screen + QMI8658 accelerometer/gyro, MicroPython) in this repo - tilt steering, shake buttons, round-screen layout, deploying, screenshots, the desktop simulator and promo videos. Use when adding or changing a game under games/, when motion input feels noisy, laggy, drifting or "sometimes doesn't respond", or when making a video of a game.
---

# Tilt games for the round LCD board

Gap Glider (`games/gap_glider/gap_glider.py`) is the worked example of everything here; copy from
it rather than starting blank. Read `references/motion-filtering.md` before writing any input
code: raw sensor values are too noisy and biased to steer with directly.

## The board, in facts that matter

- 240 x 240 RGB565 screen, but only the circle of radius 120 around (120, 120) is visible. A
  full frame takes about 30 ms to send (SPI at 62.5 MHz), so ~30 fps at best.
- No working touch. Inputs are tilt (accelerometer + gyro) and shakes. There's a RESET button.
- Sensor axes vs the screen (measured): screen-up = sensor **-X**, screen-right = **-Y**, out of
  the screen = **-Z**. Raw units: accel 8192 counts/g (±4 g), gyro 32 counts per deg/s (±1024).
- This unit's sensor is biased: the gyro reads about 2.4 deg/s on Y when still, and the
  accelerometer reads about 1.13 g at rest. Measure both at start-up; never hard-code them.
- One sensor read over I2C takes about 0.66 ms.
- **No hardware floating point.** Every float operation is a slow software call plus a memory
  allocation (~20 us). A per-row loop over the screen in plain Python costs 0.5 ms a row: a
  full-screen effect took 145 ms in Knife Edge. Move such loops into `@micropython.viper`
  functions using integers (fixed point, e.g. x 256) and let `fb.hline`/`fill_rect` do the
  filling (see `_wall_rows` in Knife Edge: 145 ms down to 9 ms). Time each drawing step on the
  board before optimising; the simulator can't tell you this.
- MicroPython 1.29 on a plain RP2040: ~220 KB RAM free. One 240 x 240 frame buffer is 115 KB, so
  keep exactly one (`lib/screen.py`), allocate it once, and avoid creating objects per frame in
  hot loops.
- **Memory order matters.** The board compiles a whole .py file at once. Compile a big game first
  and its bytecode is spread over the heap, leaving no 115 KB block for the buffer
  (`MemoryError ... allocating 115200 bytes`). So `main.py` imports `screen` before the game, and
  a game file must still compile in the ~108 KB left after the buffer: past about 25 KB of source,
  split it (Knife Edge keeps its drawing in `knife_edge_scene.py`).
- Once a game is running, don't allocate buffers bigger than a few hundred bytes: the heap is in
  small pieces, and a 2.3 KB image made for each new score crashed Knife Edge mid-run. Reuse
  `screen.scratch` (4.6 KB, allocated before the game loads) or add a buffer to `lib/screen.py`.
- framebuf's C fills (`fill`, `ellipse`, `hline`, `fill_rect`) run at about 73 ns a pixel; a viper
  loop writing pixels through `ptr16` is about 270 ns. Use viper for the maths (spans, rotation)
  and hand big areas to framebuf.
- The screen is round: nothing past radius ~121 from the centre shows, so skip drawing it.

## Repo conventions

- One game per folder: `games/<name>/<name>.py` (plus helper files such as
  `<name>_scene.py`), and `games/<name>/README.md`. The board gets them in its root.
- The module defines `main()` and does **not** start playing on import (end the file with
  `if __name__ == "__main__": main()`). `main.py` calls `main()`; the screenshot tool and the
  simulator import the module to call its drawing functions.
- Draw into the shared frame buffer: `from screen import lcd, buf, fb` (never allocate your own).
- Colours via `gc9a01.rgb(r, g, b)` (it byte-swaps for the panel; don't build RGB565 by hand).
- Save files with the game's name in them (`<name>_best.txt`) so games don't clobber each other.
- Tuning constants (speeds, angles, thresholds) go at the top of the file with a comment each.
- Add the game to the table in the top-level `README.md`.

## Game loop skeleton

```python
from screen import lcd, buf, fb          # main.py imports screen first, so the buffer fits
imu = QMI8658(I2C(1, scl=Pin(7), sda=Pin(6), freq=400_000))

def main():
    while True:
        t_prev = time.ticks_us()
        while True:                       # one round
            now = time.ticks_us()
            dt = min(time.ticks_diff(now, t_prev) / 1e6, 0.05)   # clamp: a GC pause mustn't teleport things
            t_prev = now
            sample()                      # update the filtered tilt (see the reference)
            ...update world with dt...
            ...draw into fb...
            lcd.show(buf, sample, rows=40)   # sample() runs between 40-row strips, ~every 5 ms
```

- Always pass `sample` as the `between` callback of `lcd.show`: the frame takes 30 ms, and the
  gyro must be integrated often or fast turns are lost.
- Move things by speed x `dt`, never per frame, so the game plays the same at any frame rate.
- For screens that change only in a band (a blinking hint, a gauge), redraw that band and send
  only those rows: `lcd.show(buf, y0=..., y1=...)` (full width is much faster than a narrow window).

## Designing the controls

- **Position control beats speed control for tilt.** Map tilt angle to where the thing *is*
  (`target = tilt / MAX_TILT * range`, then ease towards it), not to how fast it moves. With speed
  control a 1 degree error in the "level" angle makes it drift forever, and players read that as
  "up/down sometimes doesn't work". Gap Glider uses 16 degrees for the full range.
- Take "level" from how the player holds the board during a 3-2-1 countdown: restart the
  filtered angle from the accelerometer when the countdown begins (the crash and the restart
  shake leave it off), then average it over the countdown's last 1.5 s so the player starts
  centred. Show whether they're steady (see the reference) and use only the
  steady moments to measure the gyro offset.
- Ease towards the target with `x += (target - x) * min(1, dt * FOLLOW)` (FOLLOW ~ 10-15 per
  second). That removes remaining jitter without feeling laggy.
- Use shakes for "buttons" (restart, confirm): several strong strokes within a short window, so a
  bump or the crash itself doesn't trigger it. Ignore the first ~0.8 s after the screen appears.
  The games use 3 strokes over 1.1 g within 1.6 s; 4 strokes over 1.6 g was too hard for the owner.
- Any screen that waits for the player must save power: feed the movement reading to
  `screen.Idle` (dims after 20 s still, then power-saving mode: backlight and panel off, poll the
  sensor every `SLEEP_POLL_MS`). When `update()` returns True the screen just woke: reset any
  shake counting so the wake-up movement doesn't count.
- Difficulty in steps (levels) reads better than a smooth ramp; announce each level on screen and
  ease into the new speed over about a second. Cap it.
- Random layouts: enforce a minimum change between consecutive items and bounce off the limits
  instead of clamping, or items pile up at the limit (clamping made a third of Gap Glider's gaps
  the same height as the one before).

## Designing for the round screen

- Anything outside radius ~112 is cut off or hard to read. A line of text at height y from the
  centre can be at most `2 * sqrt(112**2 - y**2)` px wide; the 8 x 8 font is 8 px per character
  (scaled text is 8 x scale).
- Rectangles look wrong on a circle: use round panels (`fb.ellipse(..., True)`), rounded pills
  for badges, rings of dots for progress (see `rim_dots`, `progress_ring`, `pill`, `bezel` in Gap
  Glider) and gauges along the rim.
- A thin ring at radius 118-119 (`bezel()`) makes the edge look intentional.
- Big score at the top in a pill; transient banners just below the centre.
- Keep the 8 x 8 font at scale 1 for small print, 2-5 for headings; draw a dark pill behind text
  that sits over moving scenery.

## Checking your work

1. Deploy: `tools/deploy.sh <name>` (set `GAME = "<name>"` in `main.py` to start it at power-up).
2. Errors: `python3 tools/pyb.py exec "import screen, <name>; <name>.main()" 15` runs the
   deployed game for 15 s and prints any traceback (a timeout at the end just means it was still
   running). Import `screen` first, as `main.py` does, or a big game may not find room for the
   frame buffer.
3. Look at a screen without a camera:
   `uv run --no-project --with pillow python tools/screenshot.py <name> "<calls to your drawing functions>" out.png`
   then read the PNG. Check every screen this way, especially text near the edge.
4. Check the sensor numbers on the board (noise, offset, drift at rest) with a small script run
   by `pyb.py run`; see the reference for what good looks like.
5. A soft reset doesn't reset pins or clocks; confirm display changes with a real power cycle.

## Simulator and promo video

- `tools/sim/board.py` replaces `framebuf`, `machine`, `time`, `gc9a01` and `qmi8658` so a game
  file runs unchanged in desktop Python (needs numpy) with a virtual clock. `Pose` is the
  simulated hand: set `pose.target` (degrees the top edge is raised) and it follows with a short
  lag and a little tremor; `pose.shake = (from_us, until_us)` shakes it.
- For a new game, copy `tools/sim/gap_glider_play.py`: wrap the game's phase functions to know
  what's on screen, read game state from the drawing calls (e.g. wrap `hud`), steer with an
  autopilot, and stop by raising an exception from `board.display.on_frame`. Run it inside a temp
  directory so save files don't land in the repo.
- `tools/promo/gap_glider_promo.py` turns a run into a captioned 1080p MP4 plus a README GIF
  (`uv run --no-project --with numpy --with pillow --with imageio-ffmpeg python ...`). Cut the run
  into segments (sim start, sim end, speed, caption); keep each segment's start after the previous
  one's end, and check stills (`ffmpeg -ss T -i video.mp4 -frames:v 1 still.png`) before
  publishing.
- The simulator's shapes are close to MicroPython's framebuf but not pixel-exact. Final layout
  checks belong on the board (`tools/screenshot.py`).
