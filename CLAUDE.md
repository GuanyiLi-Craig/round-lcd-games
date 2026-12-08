# Round LCD games: notes for Claude

MicroPython games for the Waveshare RP2040-Touch-LCD-1.28 (240 x 240 round GC9A01 screen, QMI8658
motion sensor, plain RP2040, MicroPython 1.29). Played by tilting, turning and shaking the board.

## Skills

- `.claude/skills/setup-board/`: a new owner's board, from plugging in to playing.
- `.claude/skills/round-lcd-tilt-game/`: making a game, including how to filter the motion sensor
  (`references/motion-filtering.md`). Read it before writing or changing game code.

## Layout

- `games/<name>/<name>.py` (plus helpers such as `knife_edge_scene.py`) and a README per game;
  the board gets every file in its root.
- `lib/`: `gc9a01.py` (display, with `sleep()`/`wake()`), `qmi8658.py` (sensor), `screen.py`
  (the frame buffer and a 4.6 KB `scratch` buffer, both allocated before a game loads, and `Idle`,
  the dim-then-power-saving logic for screens that wait for the player).
- `main.py`: starts `GAME`, logs any error to `error_log.txt` on the board, then restarts.
  The repo's copy says `gap_glider`; the board's copy may name another game. Leave that as it is.
- `tools/`: `pyb.py` (run code / copy files over USB, standard library only), `deploy.sh`,
  `check_board.py`, `screenshot.py`, `sim/` (desktop simulator), `promo/` (promo videos).

## Working with the board

```bash
python3 tools/pyb.py put games/knife_edge/knife_edge.py knife_edge.py   # copy one file
tools/deploy.sh knife_edge                                             # drivers, main.py, that game; restarts
python3 tools/pyb.py run tools/check_board.py 40                       # ends with RESULT: OK / FAIL
python3 tools/pyb.py exec "import screen, knife_edge; knife_edge.main()" 15   # run a game, see tracebacks
uv run --no-project --with pillow python tools/screenshot.py knife_edge "<draw calls>" out.png
```

- `pyb.py` soft-resets first, so a freshly copied module is what gets imported.
- After a `machine.reset()` the USB port disappears for a moment; retry instead of assuming a fault.
- There's no camera on this board. Check screens with `tools/screenshot.py` (reads the board's frame
  buffer) or the simulator.

## Rules learned the hard way

- **Import `screen` before a game.** The 115 KB frame buffer needs one free block, and compiling a
  big game first fragments the heap (`MemoryError ... allocating 115200 bytes`). Never allocate a
  second frame buffer. A game file must compile in the ~108 KB left: past ~25 KB of source, split it.
- **No buffers of more than a few hundred bytes once a game is loaded.** By then the heap is in
  small pieces: allocating 2.3 KB for each new score crashed Knife Edge before the 20th door, and
  even 4.6 KB failed at import. Allocate such buffers in `lib/screen.py` (`screen.scratch`) and reuse them.
- **No hardware floating point.** Floats cost ~20 us and allocate. Use integer fixed point and
  `@micropython.viper` for per-row or per-point maths; precompute colours and tables at import.
- framebuf's C fills (~73 ns/pixel) beat viper pixel loops (~270 ns/pixel): viper works out the
  spans, framebuf fills them.
- Only radius ~121 from the centre is visible (round glass). Don't draw beyond it.
- Time drawing on the board (`time.ticks_us`), not in the simulator. Knife Edge plays at about
  63 ms a frame; keep new detail within a few ms of that.
- Motion: measure gyro offset and resting gravity at start-up (this unit reads ~1.12 g and a few
  deg/s at rest). Re-level during each countdown. Axes: screen-up -X, screen-right -Y, out -Z.
  Turning the board clockwise reads +Z on the gyro.

## Simulator and promos

- Needs numpy and Pillow: `uv run --no-project --with numpy --with pillow ...`.
- `tools/sim/board.py` fakes the board modules (viper becomes a no-op decorator, `ptr16`/`ptr32`
  become numpy views). If a game uses a new MicroPython feature, add it to the fake.
- Promo videos: `tools/promo/<name>_promo.py` (also needs `imageio-ffmpeg`). Shared backdrop,
  device, hands and captions are in `gap_glider_promo.py`. Look at extracted frames before committing.
- `tools/promo/setup_video.py` makes the setup video. Its `PROMPT` and the README's prompt must
  stay identical, and both must match what the setup-board skill does.

## Conventions

- Tuning constants at the top of a game file, one comment each.
- Save files carry the game's name (`<name>_best.txt`).
- New game: add it to the games table in `README.md`, and to the Windows copy list in the
  setup-board skill.
- In shell commands, quote heredocs (`<<'EOF'`): backticks in unquoted ones run as commands.
- Don't add build steps or tools (mpy-cross, etc.) without asking; the setup must stay one command.
