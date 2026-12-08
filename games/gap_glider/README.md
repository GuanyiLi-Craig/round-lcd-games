# Gap Glider

A tilt-controlled side-scroller: fly a little bird through the gaps.

![Gap Glider promo](media/gap_glider_promo.gif)

[Full promo video (MP4)](media/gap_glider_promo.mp4), made from a simulated game with
`tools/promo/gap_glider_promo.py`.

The bird stays in the middle; blocks scroll in from the right and tilting the board slides the
world up or down past it. Tip the top edge up to climb, down to sink; don't touch the spiky
ceiling or the ground. The 3-2-1 countdown starts the tilt afresh and takes how you hold the board in its last 1.5 s as level, so the bird starts centred.
A crash blows the bird up and shows the score; shake the board hard (3 strong strokes within 1.6 s) for
a BOOM and the next round (RESET also works). Left lying still on the score screen, the screen dims after 20 s and goes into power-saving mode (backlight and display off) after 60 s; pick the board up to wake it. Best score is stored in `gap_glider_best.txt` on the board. The screen on
this board has no touch: the touch controller never answered on I2C or its interrupt pin.

The bird's height follows the tilt directly: hold an angle and it stays at that height;
`MAX_TILT` (16 degrees) from level takes it to the ceiling or the ground. The countdown screen's
ring turns orange and says "hold still..." while the board is moving, since that is when it
measures level and the gyro's offset. While playing, the dot on the left edge shows how high you
are between ceiling and ground (red near either).

Steering blends the gyro (smooth) with the accelerometer (keeps it from drifting); the
accelerometer alone jitters by about 2 degrees per reading when the board is held upright.
At start-up the game measures the gyro's resting offset (about 2.4 deg/s on this unit) and the
accelerometer's resting reading (about 1.13 g rather than 1 g), so the two agree. Tuning constants
(`MAX_TILT`, `FOLLOW`, levels, gap size, scroll speed, `INVERT`) are at the top of `gap_glider.py`.

Levels: every 15 points the game moves up a level (level 2 at 15, level 3 at 30, ...): it scrolls
20 px/s faster and the gaps get 6 px narrower, with a blinking "LEVEL n" banner. Level 5 (60
points, 150 px/s, 62 px gaps) is the top; after that the speed stays put and only the score
counts up. The current level is shown under the score ("MAX" at level 5).

Each opening moves 28-70 px (`MIN_SHIFT`-`DRIFT`) up or down from the last one, and turns back
near the ceiling or floor, so two openings in a row are never at the same height.

## Run it

```bash
tools/deploy.sh gap_glider
```

with `GAME = "gap_glider"` in `main.py`.
