# Knife Edge

Turn the board like a steering wheel to fly a jet through the slots in blast doors.

You fly a jet down a long sci-fi tunnel, seen from behind: ribs and warning lamps rush past and
round blast doors come at you out of the distance. Each door has one narrow slot at some angle:
turn the board until the wings line up with it. Bars on the rim
show the next slot's angle long before the wall is close, and turn green (with the slot's
outline) when the wings fit; the small white ticks show where your wing tips point. Touch a wall
and you crash. Shake the board for a BOOM and the next round.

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

## Speed

The walls are drawn row by row with the slot cut out, so you see the walls behind through it. In
plain MicroPython that took 145 ms for a close wall (no hardware floating point on the RP2040);
`_wall_rows` is a viper function working in fixed point that fills each row with two `hline`s,
which brings a whole frame to about 57 ms (17 fps). The tunnel's colours are worked out once at
start-up, and the jet and the rim marks are turned with integer maths in viper (`_rotate`).

## Run it

```bash
tools/deploy.sh knife_edge
```

with `GAME = "knife_edge"` in `main.py`. In the simulator: `tools/sim/knife_edge_play.py`.
