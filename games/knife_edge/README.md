# Knife Edge

Turn the board like a steering wheel to fly a jet through the slots in blast doors.

![Knife Edge promo](media/knife_edge_promo.gif)

[Full promo video (MP4)](media/knife_edge_promo.mp4), made from a simulated game with
`tools/promo/knife_edge_promo.py`.

You fly a jet down the inside of a huge spaceship, seen from behind: banded hull plating, ribs
with warning lamps and vents, and glowing conduits with light pulses racing along them rush past,
while round blast doors (bevelled rims, hazard chevrons, bolts) come at you out of the distance. Each door has one narrow slot at some angle:
turn the board until the wings line up with it. Bars on the rim
show the next slot's angle long before the wall is close, and turn green (with the slot's
outline) when the wings fit; the small white ticks show where your wing tips point. Touch a wall
and you crash. Shake the board hard (4 strong strokes within 1.6 s) for a BOOM and the next round.
Left lying still on the score screen, the screen dims after 20 s and goes into power-saving mode (backlight and display off) after 60 s; pick the board up to wake it.

- Hold the board up, facing you. Lying flat it can't tell which way it's turned ("hold it up").
- The 3-2-1 countdown starts the angle afresh and takes how you hold the board in its last
  1.5 s as level, so the plane starts level.
- The plane turns 1.6 times as far as the board (`ROLL_GAIN`), so a 50 degree turn of the wrists
  tips the wings 80 degrees. Flip the direction with `INVERT`.
- Levels: every 10 walls the walls come faster and the slots get tighter (the wings may be off
  by 18 degrees at level 1, 10 at level 5). From level 3 the slots spin as they come. Level 5 is
  the top; after that only the score counts.
- Best score: `knife_edge_best.txt` on the board.

## How the turn is measured

With the board held up, gravity's pull across the screen gives the turn (`atan2(ay, -ax)`); the
gyro's Z axis gives the same turn smoothly but drifts. The game integrates the gyro and lets the
accelerometer pull it back, trusting it less as the board lies flatter. See the motion filtering
notes in `.claude/skills/round-lcd-tilt-game/references/motion-filtering.md`.

## Files

- `knife_edge.py`: input, game rules, screens.
- `knife_edge_scene.py`: the tunnel, the doors and the jet. It's a separate file so each one
  compiles in the memory left once the 115 KB frame buffer exists (`lib/screen.py` allocates that
  first; `main.py` imports it before the game).

## Speed

A frame takes about 63 ms in play (median; 16 fps), the flat-coloured tunnel before it took 59.

- The doors are drawn row by row with the slot cut out, so you see the doors behind through it.
  In plain MicroPython that took 145 ms for a close door (no hardware floating point on the
  RP2040); `_wall_rows` is a viper function in fixed point that fills each row with two `hline`s.
- The hazard stripe is one viper scan-fill (`_hazard_fill`); its slopes are worked out once per
  edge, not per row.
- All faded colours (16 fog steps per colour) are worked out at start-up, and the ribs' sizes use
  integer maths: a few float operations per rib cost 3 ms a frame.
- Nothing is drawn beyond radius 121 (`VIS`): the glass is round, so the corners never show.
- framebuf's own fills are about 4 times faster per pixel than a viper loop writing pixels, so
  large areas are left to `fill`, `ellipse` and `hline`.

## Run it

```bash
tools/deploy.sh knife_edge
```

with `GAME = "knife_edge"` in `main.py`. In the simulator: `tools/sim/knife_edge_play.py`.
